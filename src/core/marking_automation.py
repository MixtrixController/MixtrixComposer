"""
Timeline-to-Marking Automation Utilities for MixTrix Composer:
- Sequential fit & loop pattern across active markers
- Multi-point slice/split clips at every marking timestamp (preserving video/animation offset continuity)
- Fill marker intervals with selected clip pattern(s)
- Magnetic snap clip starts/ends to nearest markings
"""

import os
import random
import uuid
import numpy as np
from typing import List, Tuple, Optional, Dict, Any
from .project import TrisukaProject, TrackModel, TimelineClipModel, MarkerModel
from .path_utils import get_resource_path


def get_sorted_marker_times(
    project: TrisukaProject,
    include_zero_if_absent: bool = False,
    min_gap: float = 0.03,
) -> List[float]:
    """Returns deduplicated, sorted marker timestamps >= 0.0."""
    raw = sorted(max(0.0, float(m.time_sec)) for m in project.markers)
    cleaned: List[float] = []
    for t in raw:
        if not cleaned or (t - cleaned[-1]) >= min_gap:
            cleaned.append(round(t, 3))
    if include_zero_if_absent and cleaned and cleaned[0] > 0.15:
        cleaned.insert(0, 0.0)
    return cleaned


def apply_beat_markers_to_project(
    project: TrisukaProject,
    timestamps: List[float],
    replace: bool = True,
    label_prefix: str = "Beat",
    color: str = "#00e5ff",
) -> int:
    """Applies generated beat timestamps cleanly with a single Undo snapshot."""
    project.push_undo_state()
    if replace:
        project.markers.clear()

    existing = [float(m.time_sec) for m in project.markers]
    added = 0
    for idx, t in enumerate(sorted(max(0.0, float(ts)) for ts in timestamps)):
        if any(abs(ex - t) < 0.06 for ex in existing):
            continue
        m_num = len(project.markers) + 1
        project.markers.append(
            MarkerModel(time_sec=round(t, 3), label=f"{label_prefix} {m_num}", color=color)
        )
        existing.append(t)
        added += 1

    project.markers.sort(key=lambda m: m.time_sec)
    project.is_modified = True
    return added


def fit_clips_to_markers(
    tracks: List[TrackModel],
    marker_times: List[float],
    loop_pattern: bool = True,
    start_from_zero: bool = False,
) -> int:
    """
    Aligns each clip sequentially into consecutive marking intervals [M[i], M[i+1]].
    If loop_pattern=True and there are more intervals than clips, repeats clips cyclically
    across all remaining markings.
    """
    if len(marker_times) < 2 and not (start_from_zero and len(marker_times) == 1 and marker_times[0] > 0.1):
        return 0

    pts = list(marker_times)
    if start_from_zero and pts[0] > 0.15:
        pts.insert(0, 0.0)

    intervals: List[Tuple[float, float]] = [
        (pts[i], pts[i + 1]) for i in range(len(pts) - 1) if (pts[i + 1] - pts[i]) >= 0.08
    ]
    if not intervals:
        return 0

    total_updated = 0
    for track in tracks:
        if not track.clips:
            continue
        orig_clips = sorted(track.clips, key=lambda c: (c.start_time, c.id))
        templates = [TimelineClipModel.from_dict(c.to_dict()) for c in orig_clips]
        n_intervals = len(intervals)
        new_clips: List[TimelineClipModel] = []

        if loop_pattern:
            for idx, (s_t, e_t) in enumerate(intervals):
                if idx < len(orig_clips):
                    c = orig_clips[idx]
                else:
                    c = TimelineClipModel.from_dict(templates[idx % len(templates)].to_dict())
                    c.id = str(uuid.uuid4())[:8]
                c.start_time = round(s_t, 3)
                c.duration = round(max(0.08, e_t - s_t), 3)
                c.offset_time = 0.0
                new_clips.append(c)
                total_updated += 1
        else:
            count = min(len(orig_clips), n_intervals)
            for idx in range(count):
                s_t, e_t = intervals[idx]
                c = orig_clips[idx]
                c.start_time = round(s_t, 3)
                c.duration = round(max(0.08, e_t - s_t), 3)
                new_clips.append(c)
                total_updated += 1
            # Place remaining clips sequentially after the last marker interval
            tail_t = intervals[-1][1]
            for idx in range(count, len(orig_clips)):
                c = orig_clips[idx]
                c.start_time = round(tail_t, 3)
                tail_t += c.duration
                new_clips.append(c)

        track.clips = new_clips
        track.clips.sort(key=lambda c: c.start_time)

    return total_updated


def slice_clips_at_markers(tracks: List[TrackModel], marker_times: List[float]) -> int:
    """
    Slices/cuts any clip spanning across marker timestamps into independent clips
    while preserving offset_time continuity for video/GIF/effect playback.
    """
    if not marker_times:
        return 0

    pts = sorted(marker_times)
    slices_created = 0

    for track in tracks:
        if not track.clips:
            continue
        new_clips: List[TimelineClipModel] = []
        for clip in sorted(track.clips, key=lambda c: c.start_time):
            c_start = clip.start_time
            c_end = clip.end_time
            orig_offset = getattr(clip, "offset_time", 0.0)
            cuts = [m for m in pts if (c_start + 0.05) < m < (c_end - 0.05)]
            if not cuts:
                new_clips.append(clip)
                continue

            boundaries = [c_start] + cuts + [c_end]
            clip.duration = round(boundaries[1] - boundaries[0], 3)
            new_clips.append(clip)

            for i in range(1, len(boundaries) - 1):
                seg_start = boundaries[i]
                seg_end = boundaries[i + 1]
                if seg_end - seg_start < 0.05:
                    continue
                seg = TimelineClipModel.from_dict(clip.to_dict())
                seg.id = str(uuid.uuid4())[:8]
                seg.start_time = round(seg_start, 3)
                seg.duration = round(seg_end - seg_start, 3)
                seg.offset_time = round(orig_offset + (seg_start - c_start), 3)
                new_clips.append(seg)
                slices_created += 1

        track.clips = sorted(new_clips, key=lambda c: c.start_time)

    return slices_created


def _commit_disjoint_clip_batch(track: TrackModel, batch_clips: List[TimelineClipModel]) -> None:
    """
    Inserts sorted disjoint clips onto track in O(M + N log N) instead of O(N^2) per-clip overlap passes.
    """
    if not batch_clips:
        return

    if track.clips:
        # Merge contiguous batch intervals into minimal covered spans to trim prior clips once
        spans: List[List[float]] = []
        for bc in batch_clips:
            if not spans or bc.start_time > spans[-1][1] + 0.015:
                spans.append([bc.start_time, bc.end_time])
            else:
                spans[-1][1] = max(spans[-1][1], bc.end_time)

        surviving: List[TimelineClipModel] = []
        for old_c in track.clips:
            o_s, o_e = old_c.start_time, old_c.end_time
            if not any(s_s < o_e and s_e > o_s for s_s, s_e in spans):
                surviving.append(old_c)
                continue
            # Fragment old_c around overlapping spans using uncovered sub-intervals
            rem_pieces: List[Tuple[float, float]] = [(o_s, o_e)]
            for s_s, s_e in spans:
                next_pieces: List[Tuple[float, float]] = []
                for p_s, p_e in rem_pieces:
                    if s_e <= p_s or s_s >= p_e:
                        next_pieces.append((p_s, p_e))
                    else:
                        if s_s - p_s >= 0.1:
                            next_pieces.append((p_s, s_s))
                        if p_e - s_e >= 0.1:
                            next_pieces.append((s_e, p_e))
                rem_pieces = next_pieces
            orig_off = getattr(old_c, "offset_time", 0.0)
            for idx_p, (p_s, p_e) in enumerate(rem_pieces):
                piece = old_c if idx_p == 0 else TimelineClipModel.from_dict(old_c.to_dict())
                if idx_p > 0:
                    piece.id = str(uuid.uuid4())[:8]
                piece.start_time = round(p_s, 3)
                piece.duration = round(p_e - p_s, 3)
                piece.offset_time = round(orig_off + (p_s - o_s), 3)
                surviving.append(piece)
        track.clips = surviving

    track.clips.extend(batch_clips)
    track.clips.sort(key=lambda c: c.start_time)


def fill_markers_with_clips(
    tracks: List[TrackModel],
    template_clips: List[TimelineClipModel],
    marker_times: List[float],
    start_from_zero: bool = False,
) -> int:
    """
    Duplicates template clip(s) (cycling A -> B -> ... if >1 selected) into every
    marking interval [M[i], M[i+1]] across the target track(s).
    """
    if not template_clips:
        return 0

    pts = list(marker_times)
    if start_from_zero and pts and pts[0] > 0.15:
        pts.insert(0, 0.0)
    if len(pts) < 2:
        return 0

    intervals = [(pts[i], pts[i + 1]) for i in range(len(pts) - 1) if (pts[i + 1] - pts[i]) >= 0.08]
    if not intervals:
        return 0

    templates = sorted(template_clips, key=lambda c: c.start_time)
    template_dicts = [c.to_dict() for c in templates]
    placed = 0

    for track in tracks:
        batch_clips: List[TimelineClipModel] = []
        for idx, (s_t, e_t) in enumerate(intervals):
            cloned = TimelineClipModel.from_dict(template_dicts[idx % len(template_dicts)])
            cloned.id = str(uuid.uuid4())[:8]
            cloned.start_time = round(s_t, 3)
            cloned.duration = round(e_t - s_t, 3)
            cloned.offset_time = 0.0
            batch_clips.append(cloned)
        _commit_disjoint_clip_batch(track, batch_clips)
        placed += len(batch_clips)

    return placed


def snap_clips_to_markers(
    tracks: List[TrackModel],
    marker_times: List[float],
    max_snap_sec: float = 5.0,
    snap_end_to_next: bool = False,
) -> int:
    """Snaps clip start times (and optionally duration to the following marker)."""
    if not marker_times:
        return 0

    pts = sorted(marker_times)
    snapped = 0

    for track in tracks:
        if not track.clips:
            continue
        ordered = sorted(track.clips, key=lambda c: c.start_time)
        for idx, clip in enumerate(ordered):
            nearest_i = min(range(len(pts)), key=lambda i: abs(pts[i] - clip.start_time))
            nearest_t = pts[nearest_i]
            if abs(nearest_t - clip.start_time) <= max_snap_sec:
                clip.start_time = round(nearest_t, 3)
                if snap_end_to_next and nearest_i + 1 < len(pts):
                    clip.duration = round(max(0.08, pts[nearest_i + 1] - nearest_t), 3)
                snapped += 1

        # Keep clips cleanly non-overlapping (trim previous end if it crosses next start)
        ordered.sort(key=lambda c: c.start_time)
        for i in range(len(ordered) - 1):
            cur = ordered[i]
            nxt = ordered[i + 1]
            if cur.end_time > nxt.start_time + 0.01:
                cur.duration = round(max(0.08, nxt.start_time - cur.start_time), 3)
        track.clips = ordered

    return snapped


_HIGH_KEYWORDS = (
    "shock", "explode", "burst", "fire", "laser", "strobe", "strobo",
    "flash", "spark", "thunder", "fast", "matrix", "turbo", "boom", "lightning"
)
_LOW_KEYWORDS = (
    "wave", "soft", "glow", "ocean", "float", "fade", "nebula", "aurora",
    "calm", "jelly", "smooth", "dream", "slow", "breath", "silk", "gradient"
)

_THEME_PALETTES: Dict[str, Dict[str, List[Tuple[Tuple[int, int, int], Tuple[int, int, int]]]]] = {
    "auto_energy": {
        "high": [
            ((255, 45, 85), (255, 200, 0)),
            ((255, 0, 128), (0, 229, 255)),
            ((255, 90, 0), (255, 255, 255)),
            ((213, 0, 249), (0, 255, 170)),
        ],
        "medium": [
            ((0, 229, 255), (213, 0, 249)),
            ((0, 230, 118), (0, 176, 255)),
            ((255, 145, 0), (213, 0, 249)),
            ((0, 255, 220), (120, 80, 255)),
        ],
        "low": [
            ((0, 140, 255), (120, 40, 255)),
            ((0, 229, 255), (0, 180, 140)),
            ((90, 100, 255), (180, 70, 255)),
        ],
    },
    "cyber_neon": {
        "all": [
            ((0, 229, 255), (213, 0, 249)),
            ((0, 255, 200), (160, 0, 255)),
            ((255, 0, 140), (0, 190, 255)),
        ],
    },
    "fire_gold": {
        "all": [
            ((255, 40, 0), (255, 210, 0)),
            ((255, 110, 0), (255, 255, 140)),
            ((220, 0, 60), (255, 150, 0)),
        ],
    },
    "ocean_aurora": {
        "all": [
            ((0, 160, 255), (0, 255, 170)),
            ((0, 229, 255), (60, 80, 255)),
            ((20, 200, 180), (130, 90, 255)),
        ],
    },
    "emerald_matrix": {
        "all": [
            ((0, 230, 118), (0, 229, 255)),
            ((110, 255, 40), (0, 180, 90)),
            ((0, 255, 160), (180, 255, 0)),
        ],
    },
}


def list_available_animation_pool(
    include_procedural: bool = True,
    include_bin_gif: bool = True,
) -> Dict[str, List[Dict[str, Any]]]:
    """
    Returns available animations grouped into musical energy tiers ('high', 'medium', 'low').
    Each item is {'title': str, 'asset_type': str, 'asset_path': str}.
    """
    pool: Dict[str, List[Dict[str, Any]]] = {"high": [], "medium": [], "low": []}

    if include_procedural:
        procedural_specs = {
            "high": [
                ("Shockwave", "procedural", "anim_shockwave"),
                ("Explode", "procedural", "anim_explode"),
                ("Running Flash", "procedural", "running_flash"),
                ("Running Dots", "procedural", "running_dots"),
                ("Kembang Api (Fireworks)", "procedural", "anim_fireworks"),
                ("Equalizer Bounce", "procedural", "anim_equalizer"),
            ],
            "medium": [
                ("Expanding Rings", "procedural", "expanding_rings"),
                ("Running Pulse", "procedural", "running_pulse"),
                ("Running Rainbow", "procedural", "running_rainbow"),
                ("Butterfly (Kupu-kupu)", "procedural", "anim_butterfly"),
                ("Kaleido Vortex", "procedural", "anim_kaleidoscope"),
                ("Laser Spiral DNA", "procedural", "anim_spiral_dna"),
            ],
            "low": [
                ("Ubur-ubur (Jellyfish)", "procedural", "anim_jellyfish"),
                ("Plasma Wave", "procedural", "plasma_wave"),
                ("Aurora Prisma Flow", "procedural", "anim_aurora"),
                ("Hujan Meteor", "procedural", "anim_meteor_rain"),
                ("Gradient", "procedural", "gradient"),
            ],
        }
        for tier, entries in procedural_specs.items():
            for title, atype, apath in entries:
                pool[tier].append({"title": title, "asset_type": atype, "asset_path": apath})

    if include_bin_gif:
        anim_dir = get_resource_path("assets/animations")
        if os.path.isdir(anim_dir):
            files = sorted(
                f for f in os.listdir(anim_dir)
                if f.lower().endswith((".bin", ".gif"))
            )
            for idx, fname in enumerate(files):
                full_path = os.path.join(anim_dir, fname)
                low_name = fname.lower()
                title = os.path.splitext(fname)[0].replace("-", " ")
                entry = {"title": title, "asset_type": "animation", "asset_path": full_path}
                if any(kw in low_name for kw in _HIGH_KEYWORDS):
                    pool["high"].append(entry)
                elif any(kw in low_name for kw in _LOW_KEYWORDS):
                    pool["low"].append(entry)
                else:
                    # Distribute unlabeled .bin/.gif cleanly across medium/high/low
                    bucket = ("medium", "high", "low", "medium")[idx % 4]
                    pool[bucket].append(entry)

    # Guarantee non-empty fallback across tiers whenever at least 1 animation exists
    combined = pool["high"] + pool["medium"] + pool["low"]
    if combined:
        for tier in ("high", "medium", "low"):
            if not pool[tier]:
                pool[tier] = list(combined)
    return pool


def _get_song_peak_profile(
    audio_mgr=None,
    fallback_peaks: Optional[np.ndarray] = None,
    fallback_duration: float = 0.0,
) -> Dict[str, Any]:
    """Resolves active waveform, bass, transient arrays and global percentile refs once."""
    wf = np.zeros(0, dtype=np.float32)
    bass = np.zeros(0, dtype=np.float32)
    trans = np.zeros(0, dtype=np.float32)
    dur = 0.0
    bpm = 120.0

    if audio_mgr is not None:
        raw_wf = getattr(audio_mgr, "waveform_peaks", None)
        if raw_wf is not None and len(raw_wf) > 4:
            wf = np.asarray(raw_wf, dtype=np.float32)
            raw_bass = getattr(audio_mgr, "bass_peaks", None)
            raw_trans = getattr(audio_mgr, "transient_peaks", None)
            bass = np.asarray(raw_bass, dtype=np.float32) if raw_bass is not None and len(raw_bass) == len(wf) else wf
            trans = np.asarray(raw_trans, dtype=np.float32) if raw_trans is not None and len(raw_trans) == len(wf) else wf
            dur = float(getattr(audio_mgr, "duration_sec", 0.0) or 0.0)
            bpm = float(getattr(audio_mgr, "estimated_bpm", 120.0) or 120.0)

    if len(wf) <= 4 and fallback_peaks is not None and len(fallback_peaks) > 4:
        wf = np.asarray(fallback_peaks, dtype=np.float32)
        bass = wf
        trans = np.abs(np.diff(wf, prepend=wf[0])).astype(np.float32)
        tmx = float(np.max(trans)) if len(trans) > 0 else 1.0
        if tmx > 1e-5:
            trans = trans / tmx
        dur = float(fallback_duration or 0.0)

    if len(wf) > 4:
        p15 = float(np.percentile(wf, 15))
        p88 = float(np.percentile(wf, 88))
    else:
        p15, p88 = 0.1, 0.9

    return {
        "wf": wf,
        "bass": bass,
        "trans": trans,
        "dur": max(0.1, dur),
        "bpm": max(75.0, min(175.0, bpm)),
        "p15": p15,
        "p88": max(p15 + 0.08, p88),
    }


def analyze_interval_music_features(
    s_t: float,
    e_t: float,
    audio_mgr=None,
    fallback_peaks: Optional[np.ndarray] = None,
    fallback_duration: float = 0.0,
    audio_offset: float = 0.0,
    _profile: Optional[Dict[str, Any]] = None,
) -> Dict[str, float]:
    """
    Computes normalized energy, bass, transient intensity (0.0..1.0) and BPM
    for a timeline interval [s_t, e_t] relative to the song's overall dynamic range.
    """
    prof = _profile or _get_song_peak_profile(audio_mgr, fallback_peaks, fallback_duration)
    wf = prof["wf"]
    dur = prof["dur"]
    bpm = prof["bpm"]

    if len(wf) <= 4 or dur <= 0.1:
        return {"energy": 0.52, "bass": 0.50, "transient": 0.50, "bpm": bpm}

    rel_s = max(0.0, float(s_t) - float(audio_offset))
    rel_e = max(rel_s + 0.02, float(e_t) - float(audio_offset))
    n = len(wf)
    i0 = max(0, min(n - 1, int((rel_s / dur) * n)))
    i1 = max(i0 + 1, min(n, int(np.ceil((rel_e / dur) * n))))

    seg_wf = wf[i0:i1]
    seg_bass = prof["bass"][i0:i1]
    seg_trans = prof["trans"][i0:i1]

    raw_val = 0.65 * float(np.mean(seg_wf)) + 0.35 * float(np.max(seg_wf))
    energy = float(np.clip((raw_val - prof["p15"]) / max(1e-4, prof["p88"] - prof["p15"]), 0.0, 1.0))
    bass = float(np.clip(0.6 * float(np.mean(seg_bass)) + 0.4 * float(np.max(seg_bass)), 0.0, 1.0))
    transient = float(np.clip(0.55 * float(np.mean(seg_trans)) + 0.45 * float(np.max(seg_trans)), 0.0, 1.0))

    # Measure energy slope (2nd half vs 1st half) to detect Build-Up / Riser sections
    if len(seg_wf) >= 4:
        mid = len(seg_wf) // 2
        e1 = float(np.mean(seg_wf[:mid]))
        e2 = float(np.mean(seg_wf[mid:]))
        energy_slope = float(np.clip((e2 - e1) / max(1e-4, prof["p88"] - prof["p15"]), -1.0, 1.0))
    else:
        energy_slope = 0.0

    # BPM-locked flash / strobe frequency recommendation (musical 1/8th or 1/16th note)
    beat_hz = max(1.0, bpm / 60.0)
    if (bass >= 0.66 and energy >= 0.66) or (energy >= 0.78):
        vibe = "drop"
        rec_flash_hz = round(float(np.clip(beat_hz * (4.0 if transient >= 0.62 else 2.0), 4.0, 16.0)), 1)
    elif energy_slope >= 0.16 and (transient >= 0.48 or energy >= 0.40):
        vibe = "buildup"
        rec_flash_hz = round(float(np.clip(beat_hz * 4.0, 5.0, 14.0)), 1)
    elif energy >= 0.34 or bass >= 0.45:
        vibe = "groove"
        rec_flash_hz = round(float(np.clip(beat_hz * 2.0, 3.0, 8.0)), 1)
    else:
        vibe = "calm"
        rec_flash_hz = round(float(np.clip(beat_hz, 1.5, 4.0)), 1)

    return {
        "energy": energy,
        "bass": bass,
        "transient": transient,
        "bpm": bpm,
        "energy_slope": energy_slope,
        "vibe": vibe,
        "flash_hz": rec_flash_hz,
    }


def analyze_song_summary(
    audio_mgr=None,
    fallback_peaks: Optional[np.ndarray] = None,
    fallback_duration: float = 0.0,
) -> Dict[str, Any]:
    """Returns a concise live musical analysis summary (BPM, vibe, recommended Flash/Strobe Hz)."""
    prof = _get_song_peak_profile(audio_mgr, fallback_peaks, fallback_duration)
    wf = prof["wf"]
    bpm = float(prof["bpm"])
    beat_hz = bpm / 60.0
    hz_8th = round(float(np.clip(beat_hz * 2.0, 2.5, 10.0)), 1)
    hz_16th = round(float(np.clip(beat_hz * 4.0, 5.0, 18.0)), 1)

    if len(wf) <= 4 or prof["dur"] <= 0.5:
        return {
            "has_audio": False,
            "bpm": bpm,
            "vibe_label": "Belum ada audio dimuat",
            "flash_hz_8th": hz_8th,
            "flash_hz_16th": hz_16th,
            "summary": "Muat file audio (MP3/WAV) atau MP4 agar AI bisa mendengar musik & mencocokkan materi + Flash Hz otomatis.",
        }

    avg_e = float(np.mean(wf))
    avg_b = float(np.mean(prof["bass"]))
    if bpm >= 124 and avg_b >= 0.42:
        vibe_label = "Energetic EDM / Drop"
        rec_mat = f"Drop: Flash/Strobe {hz_16th} Hz + Shockwave/Explode • Groove: Rainbow/Dots"
    elif bpm >= 105:
        vibe_label = "Upbeat Pop / Dance Groove"
        rec_mat = f"Drop: Flash/Strobe {hz_8th} Hz + Fireworks • Groove: Kaleidoscope/Plasma"
    else:
        vibe_label = "Melodic / Cinematic Slow"
        rec_mat = f"Puncak: Pulse/Flash {hz_8th} Hz • Tenang: Aurora/Jellyfish + Auto Fade"

    return {
        "has_audio": True,
        "bpm": bpm,
        "vibe_label": vibe_label,
        "flash_hz_8th": hz_8th,
        "flash_hz_16th": hz_16th,
        "summary": f"Terdeteksi {bpm:.0f} BPM ({vibe_label}) — {rec_mat}",
    }


def _pick_theme_colors(
    color_theme: str,
    tier: str,
    rng: random.Random,
    asset_type: str,
) -> Tuple[bool, Tuple[int, int, int], Tuple[int, int, int]]:
    if color_theme == "original":
        c1, c2 = rng.choice(_THEME_PALETTES["auto_energy"][tier])
        return (False if asset_type == "animation" else False), c1, c2

    theme_dict = _THEME_PALETTES.get(color_theme, _THEME_PALETTES["auto_energy"])
    choices = theme_dict.get(tier) or theme_dict.get("all") or _THEME_PALETTES["auto_energy"]["medium"]
    c1, c2 = rng.choice(choices)
    # Apply recolor on both procedural & .bin/.gif clips when user selects a styled/auto theme
    return True, c1, c2


def generate_music_synced_random_clips(
    tracks: List[TrackModel],
    marker_times: List[float],
    audio_mgr=None,
    fallback_peaks: Optional[np.ndarray] = None,
    fallback_duration: float = 0.0,
    audio_offset: float = 0.0,
    smart_music_sync: bool = True,
    include_procedural: bool = True,
    include_bin_gif: bool = True,
    color_theme: str = "auto_energy",
    step_markers: int = 1,
    start_from_zero: bool = True,
    clear_existing: bool = True,
    sync_across_tracks: bool = False,
    seed: Optional[int] = None,
) -> int:
    """
    Populates marking intervals with random animations.
    When smart_music_sync=True, chooses energy-appropriate animations (drops/high/medium/low),
    matches animation speed & brightness to music BPM/energy, and adapts interval pacing.
    """
    if not tracks or not marker_times:
        return 0

    pool = list_available_animation_pool(
        include_procedural=include_procedural,
        include_bin_gif=include_bin_gif,
    )
    all_choices = pool["high"] + pool["medium"] + pool["low"]
    if not all_choices:
        return 0

    pts = sorted(max(0.0, round(float(t), 3)) for t in marker_times)
    if start_from_zero and pts and pts[0] > 0.15:
        pts.insert(0, 0.0)
    if len(pts) < 2:
        return 0

    prof = _get_song_peak_profile(audio_mgr, fallback_peaks, fallback_duration)

    # Build target intervals [s_t, e_t] according to step_markers (0 = adaptive music pacing)
    intervals: List[Tuple[float, float, Dict[str, float]]] = []
    i = 0
    while i < len(pts) - 1:
        feat_single = analyze_interval_music_features(
            pts[i], pts[i + 1], audio_mgr, fallback_peaks, fallback_duration, audio_offset, _profile=prof
        )
        if step_markers == 0 and smart_music_sync:
            energy = feat_single["energy"]
            bass = feat_single["bass"]
            if energy >= 0.66 or bass >= 0.72:
                step = 1
            elif energy >= 0.34:
                step = 2
            else:
                step = 3
            next_i = min(len(pts) - 1, i + step)
            # Keep adaptive merged interval <= 6.0s so visual stays lively
            while next_i > i + 1 and (pts[next_i] - pts[i]) > 6.0:
                next_i -= 1
        else:
            step = max(1, int(step_markers))
            next_i = min(len(pts) - 1, i + step)

        s_t, e_t = pts[i], pts[next_i]
        if (e_t - s_t) >= 0.08:
            feat = (
                feat_single
                if next_i == i + 1
                else analyze_interval_music_features(
                    s_t, e_t, audio_mgr, fallback_peaks, fallback_duration, audio_offset, _profile=prof
                )
            )
            intervals.append((s_t, e_t, feat))
        i = next_i

    if not intervals:
        return 0

    # --- Music Silence Blackout & Fade-Out / Fade-In Trimming ---
    # 1. If the last marker ends while audio is still fading out before the end of the track,
    #    append an outro interval so the lights fade out smoothly with the music!
    wf_arr = prof.get("wf", np.zeros(0, dtype=np.float32))
    wf_dur = float(prof.get("dur", 0.0))
    if smart_music_sync and len(wf_arr) > 20 and wf_dur > 0.5:
        n_wf = len(wf_arr)
        sec_per_bin = wf_dur / float(n_wf)
        SILENCE_TH = 0.045

        if intervals:
            last_end = intervals[-1][1]
            rem_start = max(0.0, last_end - audio_offset)
            if rem_start < wf_dur - 0.5:
                r0 = max(0, min(n_wf - 1, int((rem_start / wf_dur) * n_wf)))
                tail_seg = wf_arr[r0:]
                active_tail = np.where(tail_seg >= SILENCE_TH)[0]
                if len(active_tail) >= 3:
                    outro_end = round(audio_offset + rem_start + (int(active_tail[-1]) + 1) * sec_per_bin + 0.2, 3)
                    if outro_end - last_end >= 0.4:
                        outro_feat = analyze_interval_music_features(
                            last_end, outro_end, audio_mgr, fallback_peaks, fallback_duration, audio_offset, _profile=prof
                        )
                        intervals.append((last_end, outro_end, outro_feat))

        # 2. Split any interval across internal silence holes (>= 0.80s of silence)
        #    and trim leading/trailing silence so silent sections become clean LED BLACKOUTS,
        #    while clips leading into silence or fading music automatically FADE OUT smoothly!
        min_hole_bins = max(4, int(round(0.80 / max(1e-5, sec_per_bin))))
        cleaned_intervals: List[Tuple[float, float, Dict[str, Any]]] = []
        for s_t, e_t, feat in intervals:
            rel_s = max(0.0, s_t - audio_offset)
            rel_e = max(rel_s + 0.02, min(e_t - audio_offset, wf_dur))
            if rel_s >= wf_dur - 0.05:
                continue
            i0 = max(0, min(n_wf - 1, int((rel_s / wf_dur) * n_wf)))
            i1 = max(i0 + 1, min(n_wf, int(np.ceil((rel_e / wf_dur) * n_wf))))
            seg = wf_arr[i0:i1]
            if len(seg) == 0:
                continue

            # Whole interval is silent -> BLACKOUT
            if float(np.mean(seg)) < 0.032 and float(np.percentile(seg, 90)) < 0.065:
                continue

            # Find audible islands separated by silence holes >= 0.80s
            is_silent = seg < SILENCE_TH
            islands: List[Tuple[int, int, bool, bool]] = []  # (a0, a1, sil_before, sil_after)
            idx_p = 0
            L = len(seg)
            while idx_p < L:
                while idx_p < L and is_silent[idx_p]:
                    idx_p += 1
                if idx_p >= L:
                    break
                a0 = idx_p
                a1 = idx_p
                while idx_p < L:
                    if not is_silent[idx_p]:
                        a1 = idx_p
                        idx_p += 1
                    else:
                        # Measure consecutive silent run
                        run_start = idx_p
                        while idx_p < L and is_silent[idx_p]:
                            idx_p += 1
                        if (idx_p - run_start) >= min_hole_bins or idx_p >= L:
                            break
                sil_before = (a0 * sec_per_bin) >= 0.35
                sil_after = ((L - 1 - a1) * sec_per_bin) >= 0.40 or (idx_p < L)
                islands.append((a0, a1, sil_before, sil_after))

            for a0, a1, sil_before, sil_after in islands:
                new_s = round(s_t + (a0 * sec_per_bin if sil_before else 0.0), 3)
                if sil_after:
                    new_e = round(min(s_t + (a1 + 1) * sec_per_bin + 0.25, audio_offset + wf_dur), 3)
                else:
                    new_e = round(min(e_t, audio_offset + wf_dur), 3)
                if new_e - new_s < 0.15:
                    continue

                sub = seg[a0 : a1 + 1]
                need_fade_in = sil_before
                need_fade_out = sil_after
                fade_in_sec = min(0.8, max(0.25, (new_e - new_s) * 0.25)) if sil_before else 0.0
                fade_out_sec = min(2.2, max(0.65, (new_e - new_s) * 0.45)) if sil_after else 0.0

                # Check energy drop/rise inside this audible island
                if len(sub) >= 6:
                    q = max(1, len(sub) // 3)
                    head_m = float(np.mean(sub[:q]))
                    tail_m = float(np.mean(sub[-q:]))
                    if head_m > 0.08 and tail_m < head_m * 0.50:
                        need_fade_out = True
                        fade_out_sec = max(fade_out_sec, min(2.0, max(0.55, (new_e - new_s) * 0.50)))
                    elif tail_m > 0.12 and head_m < tail_m * 0.40:
                        need_fade_in = True
                        fade_in_sec = max(fade_in_sec, min(1.0, max(0.30, (new_e - new_s) * 0.30)))

                # Look ahead: if audio immediately AFTER new_e is silent, force smooth Fade Out!
                la0 = max(0, min(n_wf - 1, int(((new_e - audio_offset) / wf_dur) * n_wf)))
                la1 = max(la0 + 1, min(n_wf, int((((new_e - audio_offset) + 0.8) / wf_dur) * n_wf)))
                if la1 > la0 and float(np.mean(wf_arr[la0:la1])) < 0.045:
                    need_fade_out = True
                    fade_out_sec = max(fade_out_sec, min(2.2, max(0.65, (new_e - new_s) * 0.55)))

                f_sub = analyze_interval_music_features(
                    new_s, new_e, audio_mgr, fallback_peaks, fallback_duration, audio_offset, _profile=prof
                )
                f_sub["need_fade_in"] = need_fade_in
                f_sub["need_fade_out"] = need_fade_out
                f_sub["fade_in_sec"] = round(fade_in_sec, 2)
                f_sub["fade_out_sec"] = round(fade_out_sec, 2)
                cleaned_intervals.append((new_s, new_e, f_sub))
        intervals = cleaned_intervals

    if not intervals:
        return 0

    rng = random.Random(seed)
    total_placed = 0

    # Pre-plan sequence once if syncing identically across tracks
    master_plan: Optional[List[Dict[str, Any]]] = None
    for t_idx, track in enumerate(tracks):
        if clear_existing:
            track.clips.clear()

        def _clip_from_spec(s: Dict[str, Any]) -> TimelineClipModel:
            c = TimelineClipModel(
                title=s["title"],
                asset_type=s["asset_type"],
                asset_path=s["asset_path"],
                start_time=s["start_time"],
                duration=s["duration"],
            )
            c.speed = s["speed"]
            c.brightness = s["brightness"]
            c.recolor_enabled = s["recolor_enabled"]
            c.color1 = s["color1"]
            c.color2 = s["color2"]
            c.transition_type = s["transition_type"]
            c.strobe_enabled = bool(s.get("strobe_enabled", False))
            c.strobe_hz = float(s.get("strobe_hz", 8.0))
            c.audio_reactive = bool(s.get("audio_reactive", False))
            c.audio_reactive_strength = float(s.get("audio_reactive_strength", 0.65))
            c.auto_fade_enabled = bool(s.get("auto_fade_enabled", False))
            c.fade_in_dur = float(s.get("fade_in_dur", 0.35))
            c.fade_out_dur = float(s.get("fade_out_dur", 0.35))
            return c

        if sync_across_tracks and master_plan is not None:
            batch = [_clip_from_spec(item_spec) for item_spec in master_plan]
            _commit_disjoint_clip_batch(track, batch)
            total_placed += len(batch)
            continue

        track_plan: List[Dict[str, Any]] = []
        batch_clips: List[TimelineClipModel] = []
        last_path = None

        for s_t, e_t, feat in intervals:
            dur = round(max(0.08, e_t - s_t), 3)
            energy = feat["energy"]
            bass = feat["bass"]
            transient = feat["transient"]
            bpm = feat["bpm"]
            vibe = feat.get("vibe", "groove")
            rec_flash_hz = float(feat.get("flash_hz", max(4.0, round((bpm / 60.0) * 2.0, 1))))

            strobe_on = False
            strobe_hz = rec_flash_hz
            audio_reac = False
            audio_reac_str = 0.65
            auto_fade = bool(feat.get("need_fade_in", False) or feat.get("need_fade_out", False))
            fade_in_sec = float(feat.get("fade_in_sec", 0.0)) if feat.get("need_fade_in", False) else 0.0
            fade_out_sec = float(feat.get("fade_out_sec", 0.0)) if feat.get("need_fade_out", False) else 0.0

            if smart_music_sync:
                score = 0.55 * energy + 0.28 * bass + 0.17 * transient
                if vibe == "drop" or score >= 0.66 or (dur <= 0.45 and score >= 0.48):
                    tier = "high"
                    # Match high-energy drops with punchy Flash/Shockwave/Explode + BPM-locked Strobe Hz!
                    tier_pool = pool.get("high") or all_choices
                    flash_cands = [c for c in tier_pool if any(k in c["asset_path"].lower() for k in ("flash", "shock", "explode", "firework", "equalizer"))]
                    use_pool = flash_cands if (flash_cands and (bass >= 0.38 or energy >= 0.78) and rng.random() < 0.70) else tier_pool
                    filtered = [c for c in use_pool if c["asset_path"] != last_path] or use_pool
                    picked = rng.choice(filtered)
                    strobe_on = bool((vibe == "drop" or bass >= 0.42 or transient >= 0.45) and energy >= 0.72 and "flash" not in picked["asset_path"].lower())
                    strobe_hz = rec_flash_hz
                    audio_reac = True
                    audio_reac_str = 0.85
                elif vibe == "buildup":
                    tier = "high"
                    tier_pool = pool.get("high") or pool.get("medium") or all_choices
                    rise_cands = [c for c in tier_pool if any(k in c["asset_path"].lower() for k in ("ring", "dots", "pulse", "flash", "spiral"))]
                    use_pool = rise_cands or tier_pool
                    filtered = [c for c in use_pool if c["asset_path"] != last_path] or use_pool
                    picked = rng.choice(filtered)
                    strobe_on = bool(transient >= 0.58 and "flash" not in picked["asset_path"].lower())
                    strobe_hz = rec_flash_hz
                    audio_reac = True
                    audio_reac_str = 0.75
                elif vibe == "groove" or score >= 0.34:
                    tier = "medium"
                    tier_pool = pool.get("medium") or all_choices
                    filtered = [c for c in tier_pool if c["asset_path"] != last_path] or tier_pool
                    picked = rng.choice(filtered)
                    audio_reac = True
                    audio_reac_str = 0.60
                else:
                    tier = "low"
                    tier_pool = pool.get("low") or all_choices
                    filtered = [c for c in tier_pool if c["asset_path"] != last_path] or tier_pool
                    picked = rng.choice(filtered)
                    if dur >= 1.2 and not auto_fade:
                        auto_fade = True
                        fade_in_sec = 0.35
                        fade_out_sec = 0.45

                # If fading out into silence/breakdown, disable harsh strobe so fade-out feels smooth!
                if feat.get("need_fade_out", False):
                    strobe_on = False

                # If the picked clip IS procedural 'flash', align its speed directly to musical flash_hz!
                if "flash" in picked["asset_path"].lower():
                    speed = round(float(np.clip(rec_flash_hz / 2.5, 0.8, 4.5)), 2)
                else:
                    speed = round(float(np.clip((bpm / 120.0) * (0.75 + 1.65 * energy), 0.5, 3.5)), 2)
                brightness = round(float(np.clip(0.84 + 0.16 * energy, 0.80, 1.0)), 2)
                trans_type = "crossfade" if (tier == "low" and dur >= 1.6) else None
            else:
                tier = rng.choice(("high", "medium", "low"))
                filtered = [c for c in all_choices if c["asset_path"] != last_path] or all_choices
                picked = rng.choice(filtered)
                speed = 1.0
                brightness = 1.0
                trans_type = None

            last_path = picked["asset_path"]
            recolor, c1, c2 = _pick_theme_colors(color_theme, tier, rng, picked["asset_type"])
            if any(k in last_path.lower() for k in ("flash", "dots", "pulse")):
                c2 = (0, 0, 0)

            spec = {
                "title": picked["title"],
                "asset_type": picked["asset_type"],
                "asset_path": picked["asset_path"],
                "start_time": round(s_t, 3),
                "duration": dur,
                "speed": speed,
                "brightness": brightness,
                "recolor_enabled": recolor,
                "color1": c1,
                "color2": c2,
                "transition_type": trans_type,
                "strobe_enabled": strobe_on,
                "strobe_hz": strobe_hz,
                "audio_reactive": audio_reac,
                "audio_reactive_strength": audio_reac_str,
                "auto_fade_enabled": auto_fade,
                "fade_in_dur": round(fade_in_sec, 2),
                "fade_out_dur": round(fade_out_sec, 2),
            }
            track_plan.append(spec)
            batch_clips.append(_clip_from_spec(spec))

        _commit_disjoint_clip_batch(track, batch_clips)
        total_placed += len(batch_clips)

        if sync_across_tracks and t_idx == 0:
            master_plan = track_plan

    return total_placed
