"""
Zero-Popup Unified Master Canvas Studio (Konsep A + B + C):
- Konsep A: `MasterCanvasTrackWidget` — sticky '☂ PAYUNG — MASTER CANVAS' group row on main Timeline
  enabling direct Drag & Drop, Move, Edge Resize, Slice, Motion Keyframe Diamonds, & Context Menu.
- Konsep B: `InlineCanvasStagePanel` — interactive Split 2D Canvas Mapper + Live 3D Stage directly inside
  the main Stage viewport, synced 1:1 with the single main audio engine and Stage Blocking track.
- Konsep C: 1-Click WOW Motion engine (`auto_fit`, `slow_zoom`, `sweep`, `kaleido_spin`, `beat_pulse`)
  generating smooth keyframed `media_keyframes` across all Payung tracks instantaneously.
"""

import os
import time
import copy
import json
import math
import uuid
import cv2
import numpy as np
from typing import Optional, List, Dict, Any, Tuple

from PySide6.QtWidgets import (
    QWidget, QVBoxLayout, QHBoxLayout, QGridLayout, QFrame, QLabel, QPushButton,
    QSplitter, QMenu, QMessageBox, QDialog, QProgressBar, QApplication,
    QSlider, QFileDialog, QSizePolicy
)
from PySide6.QtCore import Qt, Signal, QRectF, QPointF, QPoint, QSize, QTimer, QSettings
from PySide6.QtGui import QPainter, QColor, QPen, QFont, QLinearGradient, QPolygonF

from ..core.device_config import DeviceType, is_umbrella_device
from ..core.project import TimelineClipModel
from ..core.frame_processor import FrameProcessor
from ..core.pro_license import is_owner_pro_enabled
from .vector_icons import make_ui_icon, make_vector_pixmap


CANVAS_ENGINE_VER: int = 357


# =========================================================================
# KONSEP A & C: MASTER CANVAS GROUP & 1-CLICK WOW MOTION HELPERS
# =========================================================================

def get_group_target_type(grp_or_meta: Any, fallback_tracks: Optional[List[Any]] = None) -> str:
    """Returns `'all'`, `'costume'`, or `'umbrella'` for a Master Canvas group or metadata dict."""
    tracks_ref = fallback_tracks
    if tracks_ref is None and isinstance(grp_or_meta, dict) and "clips" in grp_or_meta:
        tracks_ref = [t for t, _c in (grp_or_meta.get("clips") or [])]
    dtypes = {getattr(trk, "device_type", None) for trk in (tracks_ref or [])}
    if DeviceType.COSTUME in dtypes and any(is_umbrella_device(d) for d in dtypes):
        return "all"
    meta = (grp_or_meta.get("meta") if isinstance(grp_or_meta, dict) and "meta" in grp_or_meta else grp_or_meta) or {}
    if isinstance(meta, dict):
        tg = str(meta.get("target_group") or "").strip().lower()
        if tg in ("all", "costume", "umbrella"):
            if not dtypes:
                return tg
            if tg == "custom":
                return "costume" if DeviceType.COSTUME in dtypes else "umbrella"
            return tg
    if DeviceType.COSTUME in dtypes:
        return "costume"
    return "umbrella"


def collect_master_canvas_groups(project, target_group: Optional[str] = None) -> List[Dict[str, Any]]:
    """Groups all `[CANVAS]` clips across `project.tracks` by `canvas_group_id` sorted by `start_time`."""
    raw_groups: Dict[str, Dict[str, Any]] = {}
    tracks = getattr(project, "tracks", None) or []
    for trk in tracks:
        for clip in (getattr(trk, "clips", None) or []):
            title_s = str(getattr(clip, "title", "") or "")
            if not title_s.startswith("[CANVAS]"):
                continue
            c_meta = getattr(clip, "canvas_meta", None)
            if isinstance(c_meta, dict) and c_meta.get("canvas_group_id"):
                gid = str(c_meta["canvas_group_id"])
            else:
                gid = f"leg_{title_s}_{round(float(clip.start_time), 2)}"
            grp = raw_groups.get(gid)
            if grp is None:
                clean_title = title_s[len("[CANVAS]"):].strip() if title_s.startswith("[CANVAS]") else title_s
                grp = {
                    "gid": gid,
                    "title": clean_title or "Canvas",
                    "raw_title": title_s,
                    "start_time": float(clip.start_time),
                    "end_time": float(clip.end_time),
                    "clips": [],
                    "lead_clip": clip,
                    "meta": dict(c_meta) if isinstance(c_meta, dict) else {},
                }
                raw_groups[gid] = grp
            else:
                grp["start_time"] = min(grp["start_time"], float(clip.start_time))
                grp["end_time"] = max(grp["end_time"], float(clip.end_time))
                if float(clip.start_time) < float(grp["lead_clip"].start_time):
                    grp["lead_clip"] = clip
                if not grp["meta"] and isinstance(c_meta, dict):
                    grp["meta"] = dict(c_meta)
            grp["clips"].append((trk, clip))

    groups = list(raw_groups.values())
    for g in groups:
        g["duration"] = max(0.1, round(g["end_time"] - g["start_time"], 3))
        g["target_group"] = get_group_target_type(g["meta"], [t for t, _c in g["clips"]])
    if target_group is not None:
        tg_want = str(target_group).strip().lower()
        groups = [g for g in groups if g["target_group"] == tg_want]
    groups.sort(key=lambda g: (g["start_time"], g["gid"]))
    return groups


def find_active_canvas_group(
    project,
    playhead_time: float,
    selected_clip: Optional[TimelineClipModel] = None,
    target_group: Optional[str] = None,
) -> Optional[Dict[str, Any]]:
    """Finds the active `[CANVAS]` group from `selected_clip` or covering `playhead_time`."""
    tg_want = str(target_group).strip().lower() if target_group is not None else None
    groups = collect_master_canvas_groups(project, target_group=tg_want)
    t_now = float(playhead_time)
    if selected_clip is not None and str(getattr(selected_clip, "title", "") or "").startswith("[CANVAS]"):
        for g in groups:
            if any(c is selected_clip for _t, c in g["clips"]):
                return g
    for g in groups:
        if g["start_time"] - 0.02 <= t_now <= g["end_time"] + 0.02:
            return g
    # In preview "all" mode, fall back to any single-device Canvas group covering playhead/selection
    if tg_want == "all":
        all_groups = collect_master_canvas_groups(project, target_group=None)
        if selected_clip is not None and str(getattr(selected_clip, "title", "") or "").startswith("[CANVAS]"):
            for g in all_groups:
                if any(c is selected_clip for _t, c in g["clips"]):
                    return g
        for g in all_groups:
            if g["start_time"] - 0.02 <= t_now <= g["end_time"] + 0.02:
                return g
    return None


def probe_media_natural_duration(asset_type: str, asset_path: str, fallback: float = 6.0) -> float:
    """Probes natural video/GIF duration cleanly, clamped to [1.0 .. 300.0]."""
    fb = max(1.0, min(300.0, float(fallback or 6.0)))
    if not asset_path or not os.path.exists(asset_path):
        return fb
    ext = os.path.splitext(asset_path)[1].lower()
    if asset_type == "video" or ext in (".mp4", ".avi", ".mov", ".webm", ".mkv"):
        if ext == ".gif":
            try:
                from PIL import Image
                im = Image.open(asset_path)
                n_frames = getattr(im, "n_frames", 1) or 1
                ms = im.info.get("duration", 40) or 40
                return max(1.0, min(300.0, round((n_frames * ms) / 1000.0, 2)))
            except Exception:
                return fb
        try:
            cap = cv2.VideoCapture(asset_path)
            if cap.isOpened():
                fps = float(cap.get(cv2.CAP_PROP_FPS) or 25.0)
                cnt = float(cap.get(cv2.CAP_PROP_FRAME_COUNT) or 0.0)
                cap.release()
                if fps > 1.0 and cnt > 1.0:
                    return max(1.0, min(300.0, round(cnt / fps, 2)))
            else:
                cap.release()
        except Exception:
            pass
    return fb


def get_available_master_canvas_lanes(project) -> List[str]:
    """Returns valid Master Canvas lane keys (`umbrella`, `costume`, `all`) based strictly on existing tracks."""
    tracks = getattr(project, "tracks", None) or []
    has_umb = any(is_umbrella_device(t.device_type) for t in tracks)
    has_cost = any(t.device_type == DeviceType.COSTUME for t in tracks)
    if has_umb and has_cost:
        return ["umbrella", "costume", "all"]
    if has_cost:
        return ["costume"]
    if has_umb:
        return ["umbrella"]
    return []


def create_master_canvas_group(
    project,
    asset_data: Dict[str, Any],
    start_time: float,
    force_duration: Optional[float] = None,
    target_group: Optional[str] = None,
) -> Optional[Dict[str, Any]]:
    """
    Creates synchronized `[CANVAS]` clips across existing tracks of `target_group` (`'umbrella'`, `'costume'`, or `'all'`).
    Never auto-generates missing device tracks: returns None cleanly if no matching device track exists in timeline.
    """
    from ..core.blocking import BlockingFormationClip
    from .v34_dialogs import resync_canvas_clips_with_blocking, eval_canvas_media_transform_at

    avail_lanes = get_available_master_canvas_lanes(project)
    if not avail_lanes:
        return None

    tg = str(target_group or "").strip().lower()
    if tg not in avail_lanes:
        tg = avail_lanes[0]

    if tg == "all":
        want_dtypes = (DeviceType.UMBRELLA, DeviceType.UMBRELLA_V1, DeviceType.COSTUME)
    elif tg == "costume":
        want_dtypes = (DeviceType.COSTUME,)
    else:
        want_dtypes = (DeviceType.UMBRELLA, DeviceType.UMBRELLA_V1)

    all_t = getattr(project, "tracks", None) or []
    if not any(t.device_type in want_dtypes for t in all_t):
        return None

    start_time = max(0.0, round(float(start_time), 3))
    if not getattr(project, "blocking_formations", None):
        tids = [t.id for t in project.tracks]
        fm0 = BlockingFormationClip(
            name="Linear Row",
            start_time=0.0,
            duration=2.0,
            transition_dur=0.8,
            preset="line",
        )
        umb_only = [t for t in project.tracks if is_umbrella_device(t.device_type)]
        cost_only = [t for t in project.tracks if t.device_type == DeviceType.COSTUME]
        for idx, tr in enumerate(umb_only):
            x_v = round((idx - (len(umb_only) - 1) * 0.5) * 1.45, 2)
            fm0.set_pos(tr.id, x_v, 0.0, 1.8, delay=0.0, facing="front")
        for idx, tr in enumerate(cost_only):
            x_v = round((idx - (len(cost_only) - 1) * 0.5) * 1.40, 2)
            fm0.set_pos(tr.id, x_v, -0.9, 0.90, delay=0.0, facing="front")
        project.blocking_formations = [fm0]

    project.push_undo_state()

    atype = str(asset_data.get("asset_type", "image") or "image")
    apath = str(asset_data.get("asset_path", "") or "")
    raw_ttl = str(asset_data.get("title", "") or (os.path.splitext(os.path.basename(apath))[0] if apath else "Media"))
    clean_ttl = raw_ttl[len("[CANVAS]"):].strip() if raw_ttl.startswith("[CANVAS]") else raw_ttl.strip()
    if not clean_ttl:
        clean_ttl = "Canvas"
    clip_title = f"[CANVAS] {clean_ttl}"

    if apath.lower().endswith((".mp4", ".avi", ".mov", ".webm", ".mkv", ".gif")) and atype != "animation":
        atype = "video"

    default_dur_fb = 1.5 if atype == "transition" else 6.0
    dur = (
        max(0.25, float(force_duration))
        if force_duration is not None
        else probe_media_natural_duration(atype, apath, float(asset_data.get("duration", default_dur_fb) or default_dur_fb))
    )
    dur = round(dur, 3)

    # Smart Transition Snap on Drop: straddle clip seams for Crossfade, snap to start/end for Fade In / Fade Out!
    if atype == "transition" and force_duration is None:
        existing_grps = [
            eg for eg in collect_master_canvas_groups(project, target_group=tg)
            if getattr(eg.get("lead_clip"), "asset_type", "") != "transition"
        ]
        ap_low = apath.lower()
        if "fade_in" in ap_low and existing_grps:
            near_st = min(existing_grps, key=lambda eg: abs(float(eg["start_time"]) - start_time))
            if abs(float(near_st["start_time"]) - start_time) <= 1.25:
                start_time = round(float(near_st["start_time"]), 3)
        elif "fade_out" in ap_low and existing_grps:
            near_ed = min(existing_grps, key=lambda eg: abs(float(eg["end_time"]) - start_time))
            if abs(float(near_ed["end_time"]) - start_time) <= 1.65:
                start_time = max(0.0, round(float(near_ed["end_time"]) - dur, 3))
        elif existing_grps:
            seam_cands = []
            for eg in existing_grps:
                seam_cands.append(float(eg["end_time"]))
                seam_cands.append(float(eg["start_time"]))
            best_seam = min(seam_cands, key=lambda s_t: abs(s_t - start_time))
            if abs(best_seam - start_time) <= 1.35:
                start_time = max(0.0, round(best_seam - dur * 0.5, 3))

    gid = uuid.uuid4().hex[:10]
    src_mode = "procedural" if atype in ("procedural", "transition") else ("anim_bin" if atype == "animation" else "file")
    preset_c = asset_data.get("preset_clip") if isinstance(asset_data.get("preset_clip"), dict) else {}

    saved_meta: Dict[str, Any] = {
        "canvas_group_id": gid,
        "canvas_group_start": start_time,
        "target_group": tg,
        "source_mode": src_mode,
        "media_path": apath,
        "giant_text": str(preset_c.get("text_content", clean_ttl) or clean_ttl),
        "canvas_anim": "none",
        "giant_color": "rainbow",
        "layout_mode": "stage_blocking",
        "live_blocking_sync": True,
        "scale_x": 100,
        "scale_y": 100,
        "offset_x": 0,
        "offset_y": 0,
        "rotation": 0,
        "bg_peek": 26,
        "mirror_h": False,
        "canvas_magnet": True,
        "duration": dur,
        "trim_in_sec": 0.0,
        "trim_out_sec": dur,
        "preview_w": 620,
        "preview_h": 340,
        "media_keyframes": [],
        "media_interp_mode": "smooth",
        "kf_custom_deltas": {},
        "wow_preset": "none",
        "pulse_enabled": False,
        "pulse_hz": 2.0,
        "canvas_engine_ver": CANVAS_ENGINE_VER,
    }

    targets = [t for t in project.tracks if t.device_type in want_dtypes and not getattr(t, "locked", False)]
    if not targets:
        return None

    created_clips: List[TimelineClipModel] = []
    for trk in targets:
        trk.project = project
        clip = TimelineClipModel(
            title=clip_title,
            asset_type=atype,
            asset_path=apath,
            start_time=start_time,
            duration=dur,
        )
        if preset_c:
            for attr in ("color1", "color2", "speed", "recolor_enabled", "hue_shift", "saturation", "brightness", "gamma"):
                if attr in preset_c:
                    setattr(clip, attr, preset_c[attr])
        clip.offset_time = 0.0
        clip.canvas_crop = None if atype == "transition" else [0.0, 0.0, 1.0, 1.0]
        clip.canvas_mirror = False
        clip.canvas_rotation = 0.0
        clip.canvas_meta = copy.deepcopy(saved_meta)
        trk.add_clip(clip)
        trk.resolve_clip_overlaps(clip)
        created_clips.append(clip)

    resync_canvas_clips_with_blocking(project)
    if atype == "video" and apath and os.path.exists(apath):
        try:
            FrameProcessor.prewarm_video_cache(apath, max_frames=1200, start_sec=0.0)
        except Exception:
            pass

    project.sync_end_range_after_edit()
    project.is_modified = True
    return {
        "gid": gid,
        "title": clean_ttl,
        "raw_title": clip_title,
        "start_time": start_time,
        "end_time": start_time + dur,
        "duration": dur,
        "clips": list(zip(targets, created_clips)),
        "lead_clip": created_clips[0],
        "meta": copy.deepcopy(saved_meta),
    }


def _find_group_entry(project, gid: str) -> Optional[Dict[str, Any]]:
    for g in collect_master_canvas_groups(project):
        if g["gid"] == gid:
            return g
    return None


def sync_new_track_into_master_canvas(project, new_track) -> int:
    """Clones matching-group `[CANVAS]` Master Canvas groups onto a newly added track so `+ New Device` stays in sync."""
    if project is None or new_track is None:
        return 0
    if new_track.device_type not in (DeviceType.UMBRELLA, DeviceType.UMBRELLA_V1, DeviceType.COSTUME):
        return 0
    from .v34_dialogs import resync_canvas_clips_with_blocking, _DYN_CANVAS_BOUNDS_CACHE
    tg_want = "costume" if new_track.device_type == DeviceType.COSTUME else "umbrella"
    groups = collect_master_canvas_groups(project, target_group=tg_want) + collect_master_canvas_groups(project, target_group="all")
    if not groups:
        return 0
    added = 0
    new_track.project = project
    existing_gids = {
        str(c.canvas_meta.get("canvas_group_id"))
        for c in (getattr(new_track, "clips", None) or [])
        if isinstance(getattr(c, "canvas_meta", None), dict) and c.canvas_meta.get("canvas_group_id")
    }
    for grp in groups:
        if grp["gid"] in existing_gids:
            continue
        if (grp.get("meta") or {}).get("custom_unit_lock", False):
            continue
        lead = grp.get("lead_clip")
        if lead is None:
            continue
        cloned = TimelineClipModel.from_dict(lead.to_dict())
        cloned.id = uuid.uuid4().hex[:8]
        cloned.canvas_meta = copy.deepcopy(getattr(lead, "canvas_meta", None) or {})
        new_track.add_clip(cloned)
        new_track.resolve_clip_overlaps(cloned)
        added += 1
    if added > 0:
        project._blocking_rev = getattr(project, "_blocking_rev", 0) + 1
        _DYN_CANVAS_BOUNDS_CACHE.clear()
        resync_canvas_clips_with_blocking(project)
        project.is_modified = True
    return added


def format_canvas_target_badge(project, grp: Dict[str, Any]) -> str:
    """Builds concise inline clip target badge (`P1-6 ▾`, `K1-4 ▾`, `All (10) ▾`, `P1,3+K ▾`)."""
    all_tracks = [t for t in (getattr(project, "tracks", None) or []) if t.device_type in (DeviceType.UMBRELLA, DeviceType.UMBRELLA_V1, DeviceType.COSTUME)]
    u_all = [t for t in all_tracks if is_umbrella_device(t.device_type)]
    k_all = [t for t in all_tracks if t.device_type == DeviceType.COSTUME]
    u_idx = {t.id: i + 1 for i, t in enumerate(u_all)}
    k_idx = {t.id: i + 1 for i, t in enumerate(k_all)}

    grp_trks = [t for t, _c in (grp.get("clips") or [])]
    u_sel = sorted(u_idx[t.id] for t in grp_trks if t.id in u_idx)
    k_sel = sorted(k_idx[t.id] for t in grp_trks if t.id in k_idx)

    if u_all and k_all and len(u_sel) == len(u_all) and len(k_sel) == len(k_all):
        return f"All ({len(u_sel) + len(k_sel)}) ▾"
    if u_all and len(u_sel) == len(u_all) and not k_sel:
        return f"P1-{len(u_all)} ▾" if len(u_all) > 1 else "P1 ▾"
    if k_all and len(k_sel) == len(k_all) and not u_sel:
        return f"K1-{len(k_all)} ▾" if len(k_all) > 1 else "K1 ▾"

    parts = []
    if u_sel:
        parts.append("P" + ",".join(str(x) for x in u_sel[:3]) + ("…" if len(u_sel) > 3 else ""))
    if k_sel:
        parts.append("K" + ",".join(str(x) for x in k_sel[:3]) + ("…" if len(k_sel) > 3 else ""))
    return ("+".join(parts) if parts else "0 unit") + " ▾"


def set_master_canvas_group_targets(project, gid: str, target_track_ids: List[str], push_undo: bool = True) -> bool:
    """Applies per-unit checklist target selection to Master Canvas group `gid` cleanly."""
    from .v34_dialogs import resync_canvas_clips_with_blocking, _DYN_CANVAS_BOUNDS_CACHE
    grp = _find_group_entry(project, gid)
    if grp is None:
        return False
    valid_tracks = [
        t for t in (getattr(project, "tracks", None) or [])
        if t.device_type in (DeviceType.UMBRELLA, DeviceType.UMBRELLA_V1, DeviceType.COSTUME) and t.id in set(target_track_ids or [])
    ]
    if not valid_tracks:
        return False
    if push_undo:
        project.push_undo_state()

    lead = grp["lead_clip"]
    all_u = {t.id for t in project.tracks if is_umbrella_device(t.device_type)}
    all_k = {t.id for t in project.tracks if t.device_type == DeviceType.COSTUME}
    sel_ids = {t.id for t in valid_tracks}
    has_u = any(is_umbrella_device(t.device_type) for t in valid_tracks)
    has_k = any(t.device_type == DeviceType.COSTUME for t in valid_tracks)
    new_tg = "all" if (has_u and has_k) else ("costume" if has_k else "umbrella")
    is_full = (sel_ids == all_u and not all_u == set()) or (sel_ids == all_k and not all_k == set()) or (sel_ids == (all_u | all_k))

    new_meta = copy.deepcopy(grp.get("meta") or getattr(lead, "canvas_meta", None) or {})
    new_meta["target_group"] = new_tg
    new_meta["target_units"] = [t.id for t in valid_tracks] if not is_full else []
    new_meta["custom_unit_lock"] = not is_full
    new_meta["canvas_engine_ver"] = CANVAS_ENGINE_VER

    cur_by_tid = {t.id: (t, c) for t, c in (grp.get("clips") or [])}
    # Remove unchecked tracks
    for tid, (trk_obj, clip_obj) in cur_by_tid.items():
        if tid not in sel_ids and clip_obj in trk_obj.clips:
            trk_obj.clips.remove(clip_obj)

    # Update existing & clone onto newly checked tracks
    for trk_obj in valid_tracks:
        trk_obj.project = project
        pair = cur_by_tid.get(trk_obj.id)
        if pair is not None:
            pair[1].canvas_meta = copy.deepcopy(new_meta)
        else:
            cloned = TimelineClipModel.from_dict(lead.to_dict())
            cloned.id = uuid.uuid4().hex[:8]
            cloned.start_time = float(grp["start_time"])
            cloned.duration = float(grp["duration"])
            cloned.canvas_meta = copy.deepcopy(new_meta)
            trk_obj.add_clip(cloned)
            trk_obj.resolve_clip_overlaps(cloned)

    project._blocking_rev = getattr(project, "_blocking_rev", 0) + 1
    _DYN_CANVAS_BOUNDS_CACHE.clear()
    resync_canvas_clips_with_blocking(project)
    project.sync_end_range_after_edit()
    project.is_modified = True
    return True


def sync_meta_to_group(project, gid: str, updater_fn) -> bool:
    """Applies `updater_fn(meta_dict, g_start, g_dur)` and mirrors changes across every clip in `gid`."""
    from .v34_dialogs import resync_canvas_clips_with_blocking, _DYN_CANVAS_BOUNDS_CACHE
    grp = _find_group_entry(project, gid)
    if grp is None:
        return False
    meta = copy.deepcopy(grp["meta"] or {})
    meta.setdefault("canvas_group_id", gid)
    meta.setdefault("canvas_group_start", round(grp["start_time"], 3))
    meta["canvas_engine_ver"] = CANVAS_ENGINE_VER
    updater_fn(meta, grp["start_time"], grp["duration"])

    mir_h = bool(meta.get("mirror_h", False))
    rot_base = float(meta.get("rotation", 0.0) or 0.0)
    for _trk, clip in grp["clips"]:
        clip.canvas_meta = copy.deepcopy(meta)
        clip.canvas_mirror = mir_h
        clip.canvas_rotation = rot_base

    _DYN_CANVAS_BOUNDS_CACHE.clear()
    resync_canvas_clips_with_blocking(project)
    project.is_modified = True
    return True


def move_master_canvas_group_target(project, gid: str, new_target_group: str, resolve_overlaps: bool = True) -> bool:
    """Moves Master Canvas group `gid` across device lanes (`umbrella` <-> `costume` <-> `all`) while keeping timing & media intact."""
    from .v34_dialogs import resync_canvas_clips_with_blocking, _DYN_CANVAS_BOUNDS_CACHE
    grp = _find_group_entry(project, gid)
    if grp is None:
        return False
    avail = get_available_master_canvas_lanes(project)
    new_tg = str(new_target_group or "").strip().lower()
    if new_tg not in avail:
        return False
    if new_tg == "all":
        want_dtypes = (DeviceType.UMBRELLA, DeviceType.UMBRELLA_V1, DeviceType.COSTUME)
    elif new_tg == "costume":
        want_dtypes = (DeviceType.COSTUME,)
    else:
        want_dtypes = (DeviceType.UMBRELLA, DeviceType.UMBRELLA_V1)

    target_tracks = [
        t for t in (getattr(project, "tracks", None) or [])
        if t.device_type in want_dtypes and not getattr(t, "locked", False)
    ]
    if not target_tracks:
        return False

    lead = grp["lead_clip"]
    cur_start = float(grp["start_time"])
    cur_dur = float(grp["duration"])
    cur_offset = float(getattr(lead, "offset_time", 0.0))
    new_meta = copy.deepcopy(grp.get("meta") or getattr(lead, "canvas_meta", None) or {})
    new_meta["canvas_group_id"] = gid
    new_meta["canvas_group_start"] = round(cur_start, 3)
    new_meta["duration"] = round(cur_dur, 3)
    new_meta["target_group"] = new_tg
    new_meta["target_units"] = []
    new_meta["custom_unit_lock"] = False
    new_meta["canvas_engine_ver"] = CANVAS_ENGINE_VER

    mir_h = bool(new_meta.get("mirror_h", getattr(lead, "canvas_mirror", False)))
    rot_base = float(new_meta.get("rotation", getattr(lead, "canvas_rotation", 0.0)) or 0.0)

    target_ids = {t.id for t in target_tracks}
    cur_by_tid = {t.id: (t, c) for t, c in (grp.get("clips") or [])}

    for tid, (trk_obj, clip_obj) in cur_by_tid.items():
        if tid not in target_ids and clip_obj in trk_obj.clips:
            trk_obj.clips.remove(clip_obj)

    moved_clips: List[TimelineClipModel] = []
    for trk_obj in target_tracks:
        trk_obj.project = project
        pair = cur_by_tid.get(trk_obj.id)
        if pair is not None:
            clip_obj = pair[1]
            clip_obj.start_time = round(cur_start, 3)
            clip_obj.duration = round(cur_dur, 3)
            clip_obj.offset_time = cur_offset
            clip_obj.canvas_meta = copy.deepcopy(new_meta)
            clip_obj.canvas_mirror = mir_h
            clip_obj.canvas_rotation = rot_base
        else:
            clip_obj = TimelineClipModel.from_dict(lead.to_dict())
            clip_obj.id = uuid.uuid4().hex[:8]
            clip_obj.start_time = round(cur_start, 3)
            clip_obj.duration = round(cur_dur, 3)
            clip_obj.offset_time = cur_offset
            clip_obj.canvas_meta = copy.deepcopy(new_meta)
            clip_obj.canvas_mirror = mir_h
            clip_obj.canvas_rotation = rot_base
            trk_obj.add_clip(clip_obj, auto_trim=resolve_overlaps)
        if resolve_overlaps:
            trk_obj.resolve_clip_overlaps(clip_obj)
        moved_clips.append(clip_obj)

    project._blocking_rev = getattr(project, "_blocking_rev", 0) + 1
    _DYN_CANVAS_BOUNDS_CACHE.clear()
    resync_canvas_clips_with_blocking(project)
    project.sync_end_range_after_edit()
    project.is_modified = True
    return len(moved_clips) > 0


def compute_auto_fit_xform(project, start_t: float, end_t: float, target_group: Optional[str] = None) -> Tuple[int, int, int, int]:
    """Computes clean framing `(scale_x_pct, scale_y_pct, offset_x_pct, offset_y_pct)` around active Canvas group cluster."""
    from ..core.blocking import StageBlockingEngine
    from .v34_dialogs import CANVAS_R_PHYS, CANVAS_FLOOR_LINE_NY
    all_tracks = getattr(project, "tracks", None) or []
    tg = str(target_group or "").strip().lower()
    if tg == "costume":
        tracks = [t for t in all_tracks if t.device_type == DeviceType.COSTUME] or all_tracks
    elif tg == "umbrella":
        tracks = [t for t in all_tracks if is_umbrella_device(t.device_type)] or all_tracks
    elif tg == "all":
        tracks = [t for t in all_tracks if t.device_type in (DeviceType.UMBRELLA, DeviceType.UMBRELLA_V1, DeviceType.COSTUME)] or all_tracks
    else:
        tracks = all_tracks
    formations = getattr(project, "blocking_formations", None) or []
    if not tracks:
        return (100, 100, 0, 0)
    tids = [t.id for t in tracks]
    sample_ts = [float(start_t), 0.5 * (float(start_t) + float(end_t)), float(end_t)]
    all_x, all_y, all_z = [], [], []
    for st in sample_ts:
        pm = StageBlockingEngine.sample_positions_at(formations, tids, st)
        for i, tid in enumerate(tids):
            xyz = pm.get(tid, (float(i) * 1.4, 0.0, 1.8, math.pi * 0.5))
            all_x.append(float(xyz[0]))
            all_y.append(float(xyz[1]))
            all_z.append(float(xyz[2]))
    if not all_x:
        return (100, 100, 0, 0)
    all_v = [-(all_z[k] + all_y[k] * 0.55) for k in range(len(all_x))]
    R_PHYS = CANVAS_R_PHYS
    cx_m, floor_line_ny = 0.0, CANVAS_FLOOR_LINE_NY
    max_dx = max(abs(x - cx_m) for x in all_x)
    max_top_m = max((-v) + R_PHYS for v in all_v)
    phys_w = max(9.2, 2.0 * max_dx + 2.0 * R_PHYS + 0.50)
    phys_h = max(3.6, max_top_m + 0.30)
    cw_eff, ch_eff = 604.0, 324.0
    ppm = min((cw_eff * 0.90) / phys_w, (ch_eff * 0.91) / phys_h)

    min_nx = min(0.50 + ((x - R_PHYS) * ppm) / cw_eff for x in all_x)
    max_nx = max(0.50 + ((x + R_PHYS) * ppm) / cw_eff for x in all_x)
    min_ny = min(floor_line_ny + ((v - R_PHYS) * ppm) / ch_eff for v in all_v)
    max_ny = max(floor_line_ny + ((v + R_PHYS) * ppm) / ch_eff for v in all_v)

    span_x = max(0.20, max_nx - min_nx)
    span_y = max(0.20, max_ny - min_ny)
    target_sc = int(round(max(55.0, min(220.0, max(span_x, span_y) * 108.0))))
    off_x = int(round(max(-40.0, min(40.0, (0.5 * (min_nx + max_nx) - 0.50) * 100.0))))
    off_y = int(round(max(-40.0, min(40.0, (0.5 * (min_ny + max_ny) - 0.50) * 100.0))))
    return (target_sc, target_sc, off_x, off_y)


def apply_wow_motion_preset(project, gid: str, preset_key: str) -> bool:
    """Generates smooth keyframed 1-Click WOW Motion (`auto_fit`, `slow_zoom`, `sweep`, `kaleido_spin`, `beat_pulse`, `clear`)."""
    grp = _find_group_entry(project, gid)
    if grp is None:
        return False
    project.push_undo_state()
    key = str(preset_key or "clear").lower()
    g_start = grp["start_time"]
    dur = max(0.4, grp["duration"])

    def _upd(meta: Dict[str, Any], _st: float, _dur: float):
        meta["media_interp_mode"] = "smooth"
        if key == "auto_fit":
            meta["wow_preset"] = "auto_fit"
            meta["pulse_enabled"] = False
            sx, sy, ox, oy = compute_auto_fit_xform(project, g_start, g_start + dur, target_group=grp.get("target_group"))
            meta["scale_x"], meta["scale_y"] = sx, sy
            meta["offset_x"], meta["offset_y"] = ox, oy
            meta["rotation"] = 0
            meta["media_keyframes"] = []
        elif key == "slow_zoom":
            meta["wow_preset"] = "slow_zoom"
            meta["pulse_enabled"] = False
            meta["scale_x"], meta["scale_y"] = 100, 100
            meta["offset_x"], meta["offset_y"] = 0, 0
            meta["rotation"] = 0
            meta["media_keyframes"] = [
                {"id": uuid.uuid4().hex[:8], "rel_t": 0.0, "scale_x": 100, "scale_y": 100, "offset_x": 0, "offset_y": 0, "rotation": 0},
                {"id": uuid.uuid4().hex[:8], "rel_t": round(dur, 3), "scale_x": 148, "scale_y": 148, "offset_x": 0, "offset_y": 0, "rotation": 0},
            ]
        elif key == "sweep":
            meta["wow_preset"] = "sweep"
            meta["pulse_enabled"] = False
            meta["scale_x"], meta["scale_y"] = 145, 145
            meta["offset_x"], meta["offset_y"] = -24, 0
            meta["rotation"] = 0
            meta["media_keyframes"] = [
                {"id": uuid.uuid4().hex[:8], "rel_t": 0.0, "scale_x": 145, "scale_y": 145, "offset_x": -24, "offset_y": 0, "rotation": 0},
                {"id": uuid.uuid4().hex[:8], "rel_t": round(dur * 0.5, 3), "scale_x": 145, "scale_y": 145, "offset_x": 24, "offset_y": 0, "rotation": 0},
                {"id": uuid.uuid4().hex[:8], "rel_t": round(dur, 3), "scale_x": 145, "scale_y": 145, "offset_x": -24, "offset_y": 0, "rotation": 0},
            ]
        elif key == "kaleido_spin":
            meta["wow_preset"] = "kaleido_spin"
            meta["pulse_enabled"] = False
            meta["scale_x"], meta["scale_y"] = 135, 135
            meta["offset_x"], meta["offset_y"] = 0, 0
            meta["rotation"] = 0
            meta["media_keyframes"] = [
                {"id": uuid.uuid4().hex[:8], "rel_t": 0.0, "scale_x": 135, "scale_y": 135, "offset_x": 0, "offset_y": 0, "rotation": 0},
                {"id": uuid.uuid4().hex[:8], "rel_t": round(dur, 3), "scale_x": 135, "scale_y": 135, "offset_x": 0, "offset_y": 0, "rotation": 360},
            ]
        elif key == "beat_pulse":
            was_on = bool(meta.get("pulse_enabled", False)) or str(meta.get("wow_preset", "") or "").lower() == "beat_pulse"
            if was_on:
                meta["pulse_enabled"] = False
                meta["wow_preset"] = "none"
            else:
                meta["pulse_enabled"] = True
                meta["wow_preset"] = "beat_pulse"
                meta["pulse_hz"] = max(0.2, min(8.0, float(meta.get("pulse_hz", 2.0) or 2.0)))
        else:
            meta["wow_preset"] = "none"
            meta["pulse_enabled"] = False
            meta["scale_x"], meta["scale_y"] = 100, 100
            meta["offset_x"], meta["offset_y"] = 0, 0
            meta["rotation"] = 0
            meta["media_keyframes"] = []

    return sync_meta_to_group(project, gid, _upd)



def apply_canvas_pulse_settings(project, gid: str, enabled: bool, pulse_hz: float) -> bool:
    """Updates continuous adjustable Pulse Zoom speed/toggle cleanly across the `[CANVAS]` group."""
    hz_val = max(0.2, min(8.0, round(float(pulse_hz), 2)))

    def _upd(meta: Dict[str, Any], _st: float, _dur: float):
        meta["pulse_enabled"] = bool(enabled)
        meta["pulse_hz"] = hz_val
        if enabled:
            meta["wow_preset"] = "beat_pulse"
        elif str(meta.get("wow_preset", "") or "").lower() == "beat_pulse":
            meta["wow_preset"] = "none"

    return sync_meta_to_group(project, gid, _upd)



def needs_legacy_canvas_conversion(project) -> bool:
    """Returns True if any `[CANVAS]` clip in `project` lacks v3.5.7 Master Canvas normalization."""
    for trk in (getattr(project, "tracks", None) or []):
        for clip in (getattr(trk, "clips", None) or []):
            if str(getattr(clip, "title", "") or "").startswith("[CANVAS]"):
                meta = getattr(clip, "canvas_meta", None)
                if not isinstance(meta, dict):
                    return True
                try:
                    ver = int(meta.get("canvas_engine_ver", 0) or 0)
                except Exception:
                    ver = 0
                if ver < CANVAS_ENGINE_VER or not meta.get("canvas_group_id"):
                    return True
    return False


class LegacyCanvasConvertDialog(QDialog):
    """Frameless obsidian loading popup while converting & pre-rendering legacy `[CANVAS]` projects."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setWindowTitle("Converting Project")
        self.setWindowFlags(Qt.WindowType.Dialog | Qt.WindowType.FramelessWindowHint)
        self.setModal(True)
        self.setFixedSize(430, 152)
        self.setStyleSheet("""
            QDialog {
                background-color: #090e1c;
                border: 1px solid #38bdf8;
                border-radius: 12px;
            }
            QLabel { background: transparent; border: none; color: #e2e8f0; }
            QProgressBar {
                background-color: #111930;
                border: 1px solid #233554;
                border-radius: 6px;
                height: 12px;
                text-align: center;
                color: transparent;
            }
            QProgressBar::chunk {
                background: qlineargradient(x1:0,y1:0,x2:1,y2:0, stop:0 #06b6d4, stop:0.6 #7c3aed, stop:1 #e040fb);
                border-radius: 5px;
            }
        """)

        lay = QVBoxLayout(self)
        lay.setContentsMargins(18, 16, 18, 16)
        lay.setSpacing(8)

        hdr = QHBoxLayout()
        lbl_t = QLabel("✦ CONVERTING PROJECT", self)
        lbl_t.setStyleSheet("color: #38bdf8; font-weight: 800; font-size: 12px; letter-spacing: 0.6px;")
        hdr.addWidget(lbl_t)
        hdr.addStretch()
        self.lbl_pct = QLabel("0%", self)
        self.lbl_pct.setStyleSheet("color: #f0abfc; font-weight: 800; font-family: Consolas, monospace; font-size: 11px;")
        hdr.addWidget(self.lbl_pct)
        lay.addLayout(hdr)

        lbl_sub = QLabel("Memproses ulang & mengoptimalkan Master Canvas agar berjalan lancar tanpa lag...", self)
        lbl_sub.setWordWrap(True)
        lbl_sub.setStyleSheet("color: #94a3b8; font-size: 10.5px;")
        lay.addWidget(lbl_sub)

        self.bar = QProgressBar(self)
        self.bar.setRange(0, 100)
        self.bar.setValue(0)
        lay.addWidget(self.bar)

        self.lbl_step = QLabel("Menyiapkan komponen Canvas...", self)
        self.lbl_step.setStyleSheet("color: #7dd3fc; font-size: 10px; font-weight: 600;")
        lay.addWidget(self.lbl_step)

    def set_progress(self, pct: int, step_text: str):
        p = max(0, min(100, int(pct)))
        self.bar.setValue(p)
        self.lbl_pct.setText(f"{p}%")
        self.lbl_step.setText(str(step_text))
        QApplication.processEvents()


def convert_and_precache_legacy_canvas_project(project, parent=None, show_dialog: bool = True) -> int:
    """
    Upgrades legacy `[CANVAS]` clips to v3.5.7 Master Canvas groups, re-renders 1:1 bottom-floor `canvas_crop`,
    and pre-decodes Canvas media frames into RAM so older projects play smoothly even on low-spec laptops.
    """
    from ..core.blocking import BlockingFormationClip
    from .v34_dialogs import resync_canvas_clips_with_blocking, _DYN_CANVAS_BOUNDS_CACHE

    tracks = list(getattr(project, "tracks", None) or [])
    legacy_clips = [
        (trk, clip)
        for trk in tracks
        for clip in (getattr(trk, "clips", None) or [])
        if str(getattr(clip, "title", "") or "").startswith("[CANVAS]")
    ]
    if not legacy_clips or not needs_legacy_canvas_conversion(project):
        return 0

    is_offscreen = os.environ.get("QT_QPA_PLATFORM", "").lower() in ("offscreen", "minimal")
    dlg: Optional[LegacyCanvasConvertDialog] = None
    if show_dialog and not is_offscreen:
        try:
            dlg = LegacyCanvasConvertDialog(parent)
            dlg.show()
            dlg.set_progress(6, "Menyatukan grup & metadata Master Canvas...")
        except Exception:
            dlg = None

    def _step(pct: int, msg: str):
        if dlg is not None:
            dlg.set_progress(pct, msg)

    try:
        # Phase 1: Normalize blocking formations + Master Canvas group metadata
        if not getattr(project, "blocking_formations", None) and tracks:
            max_end = max([float(c.end_time) for _t, c in legacy_clips] or [10.0])
            fm0 = BlockingFormationClip(
                name="Linear Row",
                start_time=0.0,
                duration=max(10.0, max_end + 2.0),
                transition_dur=1.0,
                preset="line",
            )
            n_t = len(tracks)
            for idx, trk in enumerate(tracks):
                fm0.set_pos(trk.id, round((idx - (n_t - 1) * 0.5) * 1.45, 2), 0.0, 1.8, delay=0.0, facing="front")
            project.blocking_formations = [fm0]

        grouped: Dict[str, List[Tuple[Any, TimelineClipModel]]] = {}
        for trk, clip in legacy_clips:
            c_meta = getattr(clip, "canvas_meta", None)
            if isinstance(c_meta, dict) and c_meta.get("canvas_group_id"):
                bucket = f"gid:{c_meta['canvas_group_id']}"
            else:
                bucket = f"leg:{clip.title}|{round(float(clip.start_time), 2)}|{round(float(clip.duration), 2)}"
            grouped.setdefault(bucket, []).append((trk, clip))

        for bucket, items in grouped.items():
            # Unify duplicate per-clip .mtcp bundled asset paths (assets/{cid}_{fname}) -> 1 shared path!
            canon_path = None
            canon_size = None
            for _t, c in items:
                ap = str(getattr(c, "asset_path", "") or "")
                if ap and os.path.exists(ap):
                    try:
                        canon_path = ap
                        canon_size = os.path.getsize(ap)
                        break
                    except Exception:
                        pass
            if canon_path and canon_size is not None:
                for _t, c in items:
                    ap = str(getattr(c, "asset_path", "") or "")
                    if ap and ap != canon_path and os.path.exists(ap):
                        try:
                            if os.path.getsize(ap) == canon_size:
                                c.asset_path = canon_path
                        except Exception:
                            pass

            existing_gid = None
            lead_meta: Dict[str, Any] = {}
            for _t, c in items:
                cm = getattr(c, "canvas_meta", None)
                if isinstance(cm, dict) and cm:
                    if not lead_meta:
                        lead_meta = copy.deepcopy(cm)
                    if cm.get("canvas_group_id") and not existing_gid:
                        existing_gid = str(cm["canvas_group_id"])
            gid = existing_gid or uuid.uuid4().hex[:10]
            g_start = round(min(float(c.start_time) for _t, c in items), 3)
            g_end = max(float(c.end_time) for _t, c in items)
            g_dur = max(0.25, round(g_end - g_start, 3))

            lead_meta["canvas_group_id"] = gid
            lead_meta["canvas_group_start"] = g_start
            lead_meta.setdefault("layout_mode", "stage_blocking")
            lead_meta.setdefault("live_blocking_sync", True)
            lead_meta.setdefault("scale_x", 100)
            lead_meta.setdefault("scale_y", 100)
            lead_meta.setdefault("offset_x", 0)
            lead_meta.setdefault("offset_y", 0)
            lead_meta.setdefault("rotation", int(round(float(getattr(items[0][1], "canvas_rotation", 0.0) or 0.0))))
            lead_meta.setdefault("mirror_h", bool(getattr(items[0][1], "canvas_mirror", False)))
            lead_meta.setdefault("media_interp_mode", "smooth")
            lead_meta.setdefault("kf_custom_deltas", {})
            lead_meta["preview_w"] = 620
            lead_meta["preview_h"] = 340
            lead_meta["duration"] = g_dur
            lead_meta.setdefault("pulse_hz", 2.0)
            if str(lead_meta.get("wow_preset", "") or "").lower() == "beat_pulse":
                lead_meta["pulse_enabled"] = True
                lead_meta["media_keyframes"] = []
            else:
                lead_meta.setdefault("pulse_enabled", False)
            lead_meta["canvas_engine_ver"] = CANVAS_ENGINE_VER

            for _t, c in items:
                cm_c = copy.deepcopy(lead_meta)
                if isinstance(getattr(c, "canvas_meta", None), dict) and c.canvas_meta.get("media_keyframes"):
                    if str(cm_c.get("wow_preset", "")).lower() != "beat_pulse":
                        cm_c["media_keyframes"] = copy.deepcopy(c.canvas_meta["media_keyframes"])
                c.canvas_meta = cm_c

        _step(26, "Merender ulang pemetaan 1:1 Stage 3D...")

        # Phase 2: Re-compute 1:1 bottom-floor crops against Stage Blocking
        _DYN_CANVAS_BOUNDS_CACHE.clear()
        resync_canvas_clips_with_blocking(project)
        _step(42, "Mengoptimalkan cache materi Canvas...")

        # Phase 3: Warm unique Canvas media assets directly into FrameProcessor RAM cache
        unique_assets: Dict[Tuple[str, str], TimelineClipModel] = {}
        for _t, c in legacy_clips:
            ap = str(getattr(c, "asset_path", "") or "")
            at = str(getattr(c, "asset_type", "") or "")
            if ap and os.path.exists(ap):
                k_a = (at, os.path.normcase(os.path.abspath(ap)))
                if k_a not in unique_assets:
                    unique_assets[k_a] = c

        items_list = list(unique_assets.items())
        total_assets = max(1, len(items_list))
        for a_idx, ((at, _ap_norm), c) in enumerate(items_list):
            base_pct = 42 + int((a_idx / total_assets) * 54)
            base_end_pct = 42 + int(((a_idx + 1) / total_assets) * 54)
            apath = c.asset_path
            ext = os.path.splitext(apath)[1].lower()
            _step(base_pct, f"Memproses {os.path.basename(apath)}...")

            if at == "video" and ext not in (".gif",):
                cap = None
                try:
                    FrameProcessor._prewarm_cancel.add(apath)
                    cap = cv2.VideoCapture(apath)
                    if cap.isOpened():
                        fps = float(cap.get(cv2.CAP_PROP_FPS) or 25.0)
                        n_frames = int(cap.get(cv2.CAP_PROP_FRAME_COUNT) or 0)
                        if n_frames > 0:
                            FrameProcessor._video_meta[apath] = {"fps": fps, "frames": n_frames}
                        t_off = max(0.0, float(getattr(c, "offset_time", 0.0) or 0.0))
                        spd = max(0.05, float(getattr(c, "speed", 1.0) or 1.0))
                        win_sec = max(1.0, float(getattr(c, "duration", 6.0) or 6.0) * spd)
                        start_idx = max(0, int(t_off * fps + 0.5))
                        want_frames = min(int(win_sec * fps + 12), max(45, int(FrameProcessor._VIDEO_LRU_MAX * 0.70)))
                        end_idx = min(n_frames, start_idx + want_frames) if n_frames > 0 else (start_idx + want_frames)
                        if start_idx > 0 and n_frames > 0 and start_idx < n_frames:
                            cap.set(cv2.CAP_PROP_POS_FRAMES, start_idx)
                        span_f = max(1, end_idx - start_idx)
                        for step_i, f_idx in enumerate(range(start_idx, end_idx)):
                            key = (apath, f_idx)
                            with FrameProcessor._video_lru_lock:
                                already = key in FrameProcessor._video_frame_lru
                            if not already:
                                ret, bgr = cap.read()
                                if not ret or bgr is None:
                                    break
                                rgb = FrameProcessor._fast_downscale_bgr_to_rgb(bgr)
                                FrameProcessor._store_video_lru(apath, f_idx, rgb)
                            else:
                                # Keep sequential read aligned cleanly
                                cap.grab()
                            if (step_i % 12) == 11:
                                cur_p = base_pct + int((step_i / span_f) * max(1, base_end_pct - base_pct))
                                _step(cur_p, f"Memproses {os.path.basename(apath)} ({step_i + 1}/{span_f} frame)...")
                except Exception:
                    pass
                finally:
                    FrameProcessor._prewarm_cancel.discard(apath)
                    if cap is not None:
                        try:
                            cap.release()
                        except Exception:
                            pass
            else:
                try:
                    FrameProcessor.sample_clip_visual(c, 0.0)
                except Exception:
                    pass

        _step(100, "Selesai! Project siap dijalankan.")
        project.is_modified = True
        return len(legacy_clips)
    finally:
        if dlg is not None:
            try:
                dlg.close()
                dlg.deleteLater()
                QApplication.processEvents()
            except Exception:
                pass


def apply_live_canvas_pan_zoom_rot(
    project,
    gid: str,
    playhead_time: float,
    scale_x: Optional[int] = None,
    scale_y: Optional[int] = None,
    offset_x: Optional[int] = None,
    offset_y: Optional[int] = None,
    rotation: Optional[int] = None,
    mirror_h: Optional[bool] = None,
    force_keyframe: bool = False,
) -> bool:
    """Updates transform at `playhead_time` cleanly across the entire `[CANVAS]` group (auto-keyframing when keyframes exist or `force_keyframe=True`)."""
    from .v34_dialogs import eval_canvas_media_transform_at

    def _upd(meta: Dict[str, Any], g_start: float, g_dur: float):
        rel_t = round(max(0.0, min(max(0.2, g_dur), float(playhead_time) - float(g_start))), 3)
        if mirror_h is not None:
            meta["mirror_h"] = bool(mirror_h)

        kfs = list(meta.get("media_keyframes") or [])
        cur_sx_f, cur_sy_f, cur_ox_f, cur_oy_f, cur_rot_d = eval_canvas_media_transform_at(meta, rel_t)
        new_vals = {
            "scale_x": int(scale_x) if scale_x is not None else int(round(cur_sx_f * 100.0)),
            "scale_y": int(scale_y) if scale_y is not None else int(round(cur_sy_f * 100.0)),
            "offset_x": int(offset_x) if offset_x is not None else int(round(cur_ox_f * 100.0)),
            "offset_y": int(offset_y) if offset_y is not None else int(round(cur_oy_f * 100.0)),
            "rotation": int(rotation) if rotation is not None else int(round(cur_rot_d)),
        }

        if force_keyframe or kfs:
            if not kfs and rel_t > 0.12:
                kfs.append({
                    "id": uuid.uuid4().hex[:8],
                    "rel_t": 0.0,
                    "scale_x": int(meta.get("scale_x", 100)),
                    "scale_y": int(meta.get("scale_y", 100)),
                    "offset_x": int(meta.get("offset_x", 0)),
                    "offset_y": int(meta.get("offset_y", 0)),
                    "rotation": int(meta.get("rotation", 0)),
                })
            near = next((mk for mk in kfs if abs(float(mk.get("rel_t", 0.0)) - rel_t) <= 0.08), None)
            if near is not None:
                near.update(new_vals)
            else:
                entry = {"id": uuid.uuid4().hex[:8], "rel_t": rel_t}
                entry.update(new_vals)
                kfs.append(entry)
                kfs.sort(key=lambda m: float(m.get("rel_t", 0.0)))
            meta["media_keyframes"] = kfs
            if abs(rel_t) <= 0.08:
                meta.update(new_vals)
        else:
            meta.update(new_vals)

    return sync_meta_to_group(project, gid, _upd)



def center_stage_rig_at_playhead(
    project,
    t_now: Optional[float] = None,
    push_undo: bool = True,
    target_device_type: Optional[DeviceType] = None,
) -> bool:
    """Centers active Stage Blocking formation symmetrically around X=0, Y=0 (scoped when `target_device_type` is set)."""
    if project is None or not getattr(project, "tracks", None):
        return False
    from ..core.blocking import BlockingFormationClip, StageBlockingEngine
    from .v34_dialogs import resync_canvas_clips_with_blocking, _DYN_CANVAS_BOUNDS_CACHE

    if push_undo:
        project.push_undo_state()
    t_eval = float(getattr(project, "playhead_time", 0.0) if t_now is None else t_now)
    forms = sorted(getattr(project, "blocking_formations", None) or [], key=lambda f: f.start_time)
    fm = next((f for f in forms if f.start_time - 0.05 <= t_eval <= f.end_time + 0.05), None)
    all_tids = [t.id for t in project.tracks]
    tids = [
        t.id for t in project.tracks
        if (is_umbrella_device(t.device_type) if is_umbrella_device(target_device_type) else t.device_type == target_device_type)
    ] if target_device_type is not None else list(all_tids)
    if not tids:
        tids = list(all_tids)
    if fm is None:
        sampled = StageBlockingEngine.sample_positions_at(forms, all_tids, t_eval) if forms else {}
        next_f = next((f for f in forms if f.start_time > t_eval + 0.05), None)
        dur_new = min(2.0, max(0.5, round(next_f.start_time - t_eval - 0.05, 2))) if next_f is not None else 2.0
        pos_init = {
            tid: {
                "x": round(float(sampled.get(tid, (0.0, 0.0, 1.8, math.pi * 0.5))[0]), 2),
                "y": round(float(sampled.get(tid, (0.0, 0.0, 1.8, math.pi * 0.5))[1]), 2),
                "z": round(float(sampled.get(tid, (0.0, 0.0, 1.8, math.pi * 0.5))[2]), 2),
                "delay": 0.0,
                "facing": "front",
            }
            for tid in all_tids
        }
        fm = BlockingFormationClip(
            name="Center Rig",
            start_time=round(max(0.0, t_eval), 3),
            duration=dur_new,
            transition_dur=0.6,
            preset="custom",
            positions=pos_init,
        )
        project.blocking_formations.append(fm)
        project.blocking_formations.sort(key=lambda f: f.start_time)

    xs = [float(fm.get_pos(tid).get("x", 0.0)) for tid in tids]
    ys = [float(fm.get_pos(tid).get("y", 0.0)) for tid in tids]
    dx = -0.5 * (min(xs) + max(xs)) if xs else 0.0
    dy = -0.5 * (min(ys) + max(ys)) if ys else 0.0
    for tid in tids:
        old_d = fm.get_pos(tid)
        nx = max(-5.8, min(5.8, round(float(old_d.get("x", 0.0)) + dx, 2)))
        ny = max(-4.0, min(4.0, round(float(old_d.get("y", 0.0)) + dy, 2)))
        nz = float(old_d.get("z", 1.8))
        fm.set_pos(tid, nx, ny, nz, delay=float(old_d.get("delay", 0.0)), facing=str(old_d.get("facing", "front")))

    project._blocking_rev = getattr(project, "_blocking_rev", 0) + 1
    _DYN_CANVAS_BOUNDS_CACHE.clear()
    resync_canvas_clips_with_blocking(project)
    project.is_modified = True
    return True


def clone_master_canvas_group(
    project,
    gid: str,
    target_start: Optional[float] = None,
    push_undo: bool = True,
    resolve_overlaps: bool = True,
) -> Optional[Dict[str, Any]]:
    """Duplicates an entire Master Canvas group `[CANVAS]` across all member tracks cleanly."""
    from .v34_dialogs import resync_canvas_clips_with_blocking, _DYN_CANVAS_BOUNDS_CACHE

    grp = _find_group_entry(project, gid)
    if grp is None or not grp.get("clips"):
        return None
    if push_undo:
        project.push_undo_state()
    new_st = round(max(0.0, float(grp["end_time"] if target_start is None else target_start)), 3)
    new_gid = uuid.uuid4().hex[:10]
    new_clips = []
    for trk, clip in grp["clips"]:
        cloned = TimelineClipModel.from_dict(clip.to_dict())
        cloned.id = uuid.uuid4().hex[:8]
        cloned.start_time = new_st
        cloned.canvas_meta = copy.deepcopy(getattr(clip, "canvas_meta", None) or {})
        cloned.canvas_meta["canvas_group_id"] = new_gid
        cloned.canvas_meta["canvas_group_start"] = new_st
        cloned.canvas_meta["canvas_engine_ver"] = CANVAS_ENGINE_VER
        trk.add_clip(cloned)
        if resolve_overlaps:
            trk.resolve_clip_overlaps(cloned)
        new_clips.append((trk, cloned))

    _DYN_CANVAS_BOUNDS_CACHE.clear()
    resync_canvas_clips_with_blocking(project)
    project.sync_end_range_after_edit()
    project.is_modified = True
    return _find_group_entry(project, new_gid) or {
        "gid": new_gid,
        "start_time": new_st,
        "end_time": new_st + grp["duration"],
        "duration": grp["duration"],
        "clips": new_clips,
        "lead_clip": new_clips[0][1],
        "meta": copy.deepcopy(new_clips[0][1].canvas_meta),
    }


def swap_master_canvas_visual(project, gid: str, new_path: str, push_undo: bool = True) -> bool:
    """Swaps video/image/animation source file on a Master Canvas group while preserving all transforms, keyframes & timing."""
    from .v34_dialogs import resync_canvas_clips_with_blocking, _DYN_CANVAS_BOUNDS_CACHE

    grp = _find_group_entry(project, gid)
    clean_path = str(new_path or "").strip()
    if grp is None or not clean_path:
        return False
    if push_undo:
        project.push_undo_state()

    ext = os.path.splitext(clean_path)[1].lower()
    if ext in (".mp4", ".avi", ".mov", ".webm", ".mkv", ".gif"):
        atype = "video"
    elif ext == ".bin":
        atype = "animation"
    else:
        atype = "image"
    clean_ttl = os.path.splitext(os.path.basename(clean_path))[0].strip() or "Canvas"
    new_title = f"[CANVAS] {clean_ttl}"

    for _trk, clip in grp["clips"]:
        clip.asset_path = clean_path
        clip.asset_type = atype
        clip.title = new_title

    if atype == "video" and os.path.exists(clean_path):
        try:
            FrameProcessor.prewarm_video_cache(clean_path, max_frames=1200, start_sec=0.0)
        except Exception:
            pass

    _DYN_CANVAS_BOUNDS_CACHE.clear()
    resync_canvas_clips_with_blocking(project)
    project.is_modified = True
    return True


def jump_canvas_motion_keyframe(project, gid: str, direction: int, curr_t: float) -> Optional[float]:
    """Returns previous/next motion keyframe timestamp (or group start/end anchors) around `curr_t`."""
    grp = _find_group_entry(project, gid)
    if grp is None:
        return None
    kfs = list((grp.get("meta") or {}).get("media_keyframes") or [])
    dur_g = max(0.1, float(grp.get("duration", 0.1)))
    pts = sorted({
        round(grp["start_time"] + float(mk.get("rel_t", 0.0)), 3)
        for mk in kfs
        if -0.01 <= float(mk.get("rel_t", 0.0)) <= dur_g + 0.01
    })
    if not pts:
        pts = [round(grp["start_time"], 3), round(grp["end_time"], 3)]
    cur = float(curr_t)
    if int(direction) < 0:
        prev_pts = [t for t in pts if t < cur - 0.03]
        return prev_pts[-1] if prev_pts else pts[0]
    next_pts = [t for t in pts if t > cur + 0.03]
    return next_pts[0] if next_pts else pts[-1]


def delete_canvas_motion_keyframe(project, gid: str, kf_id: Optional[str] = None, push_undo: bool = True) -> bool:
    """Removes a single keyframe diamond (or clears all motion keyframes when `kf_id` is None) on `gid`."""
    grp = _find_group_entry(project, gid)
    if grp is None:
        return False
    if push_undo:
        project.push_undo_state()

    def _upd(meta: Dict[str, Any], _st: float, _dur: float):
        if kf_id is None:
            meta["media_keyframes"] = []
            if str(meta.get("wow_preset", "")).lower() not in ("auto_fit", "beat_pulse", "none", ""):
                meta["wow_preset"] = "none"
        else:
            kfs = [mk for mk in (meta.get("media_keyframes") or []) if str(mk.get("id")) != str(kf_id)]
            meta["media_keyframes"] = kfs

    return sync_meta_to_group(project, gid, _upd)


def upsert_canvas_motion_keyframe_dict(
    project, gid: str, playhead_time: float, kf_values: Dict[str, Any], push_undo: bool = True
) -> Optional[str]:
    """Pastes or upserts a copied keyframe transform (`scale_x/scale_y/offset_x/offset_y/rotation`) at `playhead_time`."""
    grp = _find_group_entry(project, gid)
    if grp is None or not isinstance(kf_values, dict):
        return None
    if push_undo:
        project.push_undo_state()
    new_kf_id = uuid.uuid4().hex[:8]
    out_id: List[str] = [new_kf_id]

    def _upd(meta: Dict[str, Any], g_start: float, g_dur: float):
        rel_t = round(max(0.0, min(max(0.2, g_dur), float(playhead_time) - float(g_start))), 3)
        kfs = list(meta.get("media_keyframes") or [])
        if not kfs and rel_t > 0.12:
            kfs.append({
                "id": uuid.uuid4().hex[:8],
                "rel_t": 0.0,
                "scale_x": int(meta.get("scale_x", 100)),
                "scale_y": int(meta.get("scale_y", 100)),
                "offset_x": int(meta.get("offset_x", 0)),
                "offset_y": int(meta.get("offset_y", 0)),
                "rotation": int(meta.get("rotation", 0)),
            })
        vals = {
            "scale_x": int(kf_values.get("scale_x", 100)),
            "scale_y": int(kf_values.get("scale_y", 100)),
            "offset_x": int(kf_values.get("offset_x", 0)),
            "offset_y": int(kf_values.get("offset_y", 0)),
            "rotation": int(kf_values.get("rotation", 0)),
        }
        near = next((mk for mk in kfs if abs(float(mk.get("rel_t", 0.0)) - rel_t) <= 0.08), None)
        if near is not None:
            near.update(vals)
            out_id[0] = str(near.get("id") or new_kf_id)
        else:
            entry = {"id": new_kf_id, "rel_t": rel_t}
            entry.update(vals)
            kfs.append(entry)
            kfs.sort(key=lambda m: float(m.get("rel_t", 0.0)))
        meta["media_keyframes"] = kfs
        if abs(rel_t) <= 0.08:
            meta.update(vals)

    sync_meta_to_group(project, gid, _upd)
    return out_id[0]


# =========================================================================
# KONSEP A: MASTER CANVAS TIMELINE GROUP TRACK WIDGET
# =========================================================================

class CanvasTargetChecklistPopover(QFrame):
    """Floating inline per-clip target unit checklist (`Payung` / `Kostum` / `All` + P1..Pn, K1..Kn)."""

    targets_applied = Signal(list)  # Emits List[track_id]

    def __init__(self, project, grp: Dict[str, Any], parent=None):
        super().__init__(parent, Qt.WindowType.Popup | Qt.WindowType.FramelessWindowHint)
        self.project = project
        self.grp = grp
        self.setObjectName("canvasTargetPopover")
        self.setStyleSheet("""
            QFrame#canvasTargetPopover {
                background-color: #0b1326;
                border: 1.5px solid #38bdf8;
                border-radius: 8px;
            }
            QPushButton.presetBtn {
                background-color: #13203b; color: #e2e8f0;
                border: 1px solid #2b426d; border-radius: 4px;
                padding: 3px 8px; font-size: 10px; font-weight: 700;
            }
            QPushButton.presetBtn:hover { border-color: #38bdf8; background-color: #1a2d52; }
            QPushButton.unitBtn {
                background-color: #0f172a; color: #64748b;
                border: 1px solid #27354f; border-radius: 4px;
                padding: 3px 6px; font-family: 'JetBrains Mono', monospace; font-size: 10px; font-weight: 700;
            }
            QPushButton.unitBtn[dtype="umbrella"]:checked {
                background-color: rgba(6, 182, 212, 0.30); color: #e0f2fe; border-color: #38bdf8;
            }
            QPushButton.unitBtn[dtype="costume"]:checked {
                background-color: rgba(245, 158, 11, 0.30); color: #fef3c7; border-color: #fbbf24;
            }
        """)

        lay = QVBoxLayout(self)
        lay.setContentsMargins(10, 8, 10, 8)
        lay.setSpacing(6)

        hdr = QHBoxLayout()
        hdr.setSpacing(6)
        lbl_t = QLabel(f"Target: {grp.get('title', 'Canvas')[:22]}", self)
        lbl_t.setStyleSheet("color: #fde68a; font-size: 11px; font-weight: 700; border: none; background: transparent;")
        hdr.addWidget(lbl_t, 1)
        btn_x = QPushButton("✕", self)
        btn_x.setFixedSize(18, 18)
        btn_x.setCursor(Qt.CursorShape.PointingHandCursor)
        btn_x.setStyleSheet("QPushButton { background: transparent; color: #94a3b8; border: none; font-weight: bold; } QPushButton:hover { color: #ffffff; }")
        btn_x.clicked.connect(self.close)
        hdr.addWidget(btn_x)
        lay.addLayout(hdr)

        # Quick preset row
        p_row = QHBoxLayout()
        p_row.setSpacing(4)
        for p_key, p_lbl in [("umbrella", "Payung"), ("costume", "Kostum"), ("all", "All Device")]:
            b = QPushButton(p_lbl, self)
            b.setProperty("class", "presetBtn")
            b.setCursor(Qt.CursorShape.PointingHandCursor)
            b.clicked.connect(lambda _=False, pk=p_key: self._apply_preset(pk))
            p_row.addWidget(b)
        lay.addLayout(p_row)

        # Unit grid (P1..Pn, K1..Kn)
        u_tracks = [t for t in (getattr(project, "tracks", None) or []) if is_umbrella_device(t.device_type)]
        k_tracks = [t for t in (getattr(project, "tracks", None) or []) if t.device_type == DeviceType.COSTUME]
        cur_ids = {t.id for t, _c in (grp.get("clips") or [])}
        self._unit_btns: List[Tuple[Any, QPushButton]] = []

        grid = QGridLayout()
        grid.setSpacing(4)
        items = [(t, f"P{i+1}", "umbrella") for i, t in enumerate(u_tracks)] + [(t, f"K{i+1}", "costume") for i, t in enumerate(k_tracks)]
        cols = min(5, max(2, len(items)))
        for idx, (trk, short_nm, dtype_s) in enumerate(items):
            ub = QPushButton(short_nm, self)
            ub.setProperty("class", "unitBtn")
            ub.setProperty("dtype", dtype_s)
            ub.setCheckable(True)
            ub.setChecked(trk.id in cur_ids)
            ub.setToolTip(trk.name)
            ub.setCursor(Qt.CursorShape.PointingHandCursor)
            ub.clicked.connect(self._on_unit_toggled)
            grid.addWidget(ub, idx // cols, idx % cols)
            self._unit_btns.append((trk, ub))
        lay.addLayout(grid)

        lbl_hint = QLabel("Centang bebas unit mana saja (minimal 1 unit)", self)
        lbl_hint.setStyleSheet("color: #64748b; font-size: 9.5px; border: none; background: transparent;")
        lay.addWidget(lbl_hint)

    def _emit_current(self):
        chosen = [t.id for t, b in self._unit_btns if b.isChecked()]
        if not chosen:
            return
        self.targets_applied.emit(chosen)

    def _on_unit_toggled(self):
        chosen = [t.id for t, b in self._unit_btns if b.isChecked()]
        if not chosen:
            sender = self.sender()
            if isinstance(sender, QPushButton):
                sender.setChecked(True)
            return
        self._emit_current()

    def _apply_preset(self, preset_key: str):
        want_any = False
        for t, b in self._unit_btns:
            if preset_key == "umbrella":
                chk = is_umbrella_device(t.device_type)
            elif preset_key == "costume":
                chk = (t.device_type == DeviceType.COSTUME)
            else:
                chk = True
            b.setChecked(chk)
            want_any = want_any or chk
        if want_any:
            self._emit_current()
            self.close()


class MasterCanvasTrackWidget(QWidget):
    """Sticky DAW row `MASTER CANVAS` with switchable `[Payung]`/`[Kostum]` group pills, Drag & Drop, Trim, & Keyframe shortcuts."""

    group_selected = Signal(object)   # Emits lead TimelineClipModel or None
    canvas_modified = Signal()
    canvas_dropped = Signal(object)   # Emits lead TimelineClipModel so MainWindow activates Canvas view
    playhead_jump_requested = Signal(float)
    collapse_toggled = Signal(bool)   # True = collapse active group's unit lanes beneath Master Canvas
    target_group_changed = Signal(str)  # "umbrella" | "costume"

    def __init__(self, project, ruler, parent=None):
        super().__init__(parent)
        self.project = project
        self.ruler = ruler
        self.magnet_enabled: bool = True
        self.tracks_collapsed: bool = False
        self.active_target_group: str = "umbrella"
        self.setFixedHeight(26)
        self.setAcceptDrops(True)
        self.setMouseTracking(True)
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)

        self.selected_gid: Optional[str] = None
        self.selected_gids: set = set()
        self.selected_kf_id: Optional[str] = None
        self._rb_pending: bool = False
        self._rb_active: bool = False
        self._rb_press_pt = QPointF()
        self._rb_origin_global = QPoint()
        self._rb_clear_on_start: bool = True
        self._multi_drag_orig_starts: Dict[str, float] = {}
        self._drag_mode: Optional[str] = None   # "move", "left", "right", "kf"
        self._drag_gid: Optional[str] = None
        self._drag_kf_id: Optional[str] = None
        self._drag_grab_dt: float = 0.0
        self._drag_edge_grab_dt: float = 0.0
        self._drag_orig_start: float = 0.0
        self._drag_orig_dur: float = 0.0
        self._drag_orig_offsets: Dict[str, float] = {}
        self._drag_orig_kfs: Dict[str, List[Dict[str, Any]]] = {}
        self._drag_press_px: float = 0.0
        self._hud_mouse_x: float = 0.0
        self._ctrl_drag_pending: bool = False
        self._ctrl_drag_cloned: bool = False
        self._hover_drop_t: Optional[float] = None
        self._hover_drop_dur: float = 5.0
        self._hover_drop_lane: int = 0
        self._snap_guide_time: Optional[float] = None
        self._collapse_btn_rect: QRectF = QRectF()
        self._group_dd_rect: QRectF = QRectF()
        self._tab_umb_rect: QRectF = QRectF()
        self._tab_cost_rect: QRectF = QRectF()
        self._clip_badge_rects: Dict[str, QRectF] = {}

        self._font_hdr = QFont("Inter", 7.8, QFont.Weight.Bold)
        self._font_sub = QFont("Inter", 6.8)
        self._font_clip = QFont("Inter", 7.5, QFont.Weight.Bold)
        self._font_badge = QFont("JetBrains Mono", 6.5, QFont.Weight.Bold)

    def _active_lane_keys(self, groups: Optional[List[Dict[str, Any]]] = None) -> List[str]:
        """Shows ONLY lanes valid for existing device tracks in timeline (and only occupied lanes when idle)."""
        avail = get_available_master_canvas_lanes(self.project)
        if not avail:
            return []
        if self._hover_drop_t is not None or self._drag_mode == "move":
            return avail
        if groups is None:
            groups = collect_master_canvas_groups(self.project, target_group=None)
        used = {str(g.get("target_group") or "umbrella").lower() for g in (groups or [])}
        lanes = [k for k in avail if k in used]
        if not lanes:
            cur = str(getattr(self, "active_target_group", avail[0]) or avail[0]).lower()
            lanes = [cur if cur in avail else avail[0]]
        return lanes

    def sync_dynamic_height(self, groups: Optional[List[Dict[str, Any]]] = None) -> int:
        n_lanes = len(self._active_lane_keys(groups))
        target_h = 26 if n_lanes <= 1 else (39 if n_lanes == 2 else 52)
        if self.height() != target_h:
            self.setFixedHeight(target_h)
        return target_h

    @staticmethod
    def _lane_y_bounds(lane_idx: int, n_lanes: int = 3) -> Tuple[float, float]:
        if n_lanes <= 1:
            return (3.0, 23.0)
        if n_lanes == 2:
            return (2.0, 18.5) if lane_idx == 0 else (20.5, 37.0)
        if lane_idx == 1:
            return (18.5, 33.5)
        if lane_idx == 2:
            return (35.0, 50.0)
        return (2.0, 17.0)

    def _lane_from_y(self, y: float) -> Tuple[int, str]:
        lanes = self._active_lane_keys()
        if not lanes:
            return (0, "umbrella")
        n_lanes = len(lanes)
        if n_lanes <= 1:
            return (0, lanes[0])
        if n_lanes == 2:
            idx = 0 if y < 19.5 else 1
            return (idx, lanes[idx])
        idx = 0 if y < 18.0 else (1 if y < 34.5 else 2)
        return (idx, lanes[idx])

    def _open_target_badge_popover(self, gid: str, badge_rect: QRectF):
        grp = _find_group_entry(self.project, gid)
        if grp is None:
            return
        pop = CanvasTargetChecklistPopover(self.project, grp, parent=self)
        def _on_targets_changed(track_ids: List[str], _gid=gid):
            if set_master_canvas_group_targets(self.project, _gid, track_ids, push_undo=True):
                updated_grp = _find_group_entry(self.project, _gid)
                if updated_grp is not None:
                    self._select_group_in_timeline(updated_grp)
                tv = self.parent()
                if tv is not None and hasattr(tv, "refresh_tracks"):
                    tv.refresh_tracks()
                win = self.window()
                if win and hasattr(win, "_update_undo_redo_ui"):
                    win._update_undo_redo_ui()
                self.canvas_modified.emit()
                self.update()
        pop.targets_applied.connect(_on_targets_changed)
        g_pt = self.mapToGlobal(QPoint(int(max(float(getattr(self.ruler, "header_width", 180)), badge_rect.left() - 60)), int(badge_rect.bottom() + 4)))
        pop.move(g_pt)
        pop.show()

    def set_active_target_group(self, group_key: str, emit_signal: bool = False):
        raw_tg = str(group_key or "umbrella").strip().lower()
        tg = raw_tg if raw_tg in ("all", "costume", "umbrella") else "umbrella"
        if tg != self.active_target_group:
            self.active_target_group = tg
            self.selected_gid = None
            self.selected_kf_id = None
            self.update()
        if emit_signal:
            self.target_group_changed.emit(tg)

    def _open_target_group_dropdown(self, global_pos):
        """Opens single dropdown menu strictly matching existing device types (`Payung`, `Kostum`, `All`)."""
        tracks = getattr(self.project, "tracks", None) or []
        n_umb = sum(1 for t in tracks if is_umbrella_device(t.device_type))
        n_cost = sum(1 for t in tracks if t.device_type == DeviceType.COSTUME)
        if n_umb <= 0 and n_cost <= 0:
            return
        cur_tg = str(getattr(self, "active_target_group", "umbrella") or "umbrella").lower()
        menu = QMenu(self)
        act_umb = None
        act_cost = None
        act_all = None
        if n_umb > 0:
            act_umb = menu.addAction(f"Payung LED ({n_umb} unit)")
            act_umb.setCheckable(True)
            act_umb.setChecked(cur_tg == "umbrella")
        if n_cost > 0:
            act_cost = menu.addAction(f"Kostum LED ({n_cost} unit)")
            act_cost.setCheckable(True)
            act_cost.setChecked(cur_tg == "costume")
        if n_umb > 0 and n_cost > 0:
            menu.addSeparator()
            act_all = menu.addAction(f"All — Payung + Kostum ({n_umb + n_cost} unit)")
            act_all.setCheckable(True)
            act_all.setChecked(cur_tg == "all")
        chosen = menu.exec(global_pos)
        if chosen is not None and chosen is act_umb:
            self.set_active_target_group("umbrella", emit_signal=True)
        elif chosen is not None and chosen is act_cost:
            self.set_active_target_group("costume", emit_signal=True)
        elif chosen is not None and chosen is act_all:
            self.set_active_target_group("all", emit_signal=True)

    def _snap_time(self, raw_t: float, exclude_gid: Optional[str] = None, snap_px: float = 12.0) -> Tuple[float, bool]:
        raw_t = max(0.0, float(raw_t))
        if not self.magnet_enabled:
            return raw_t, False
        pps = max(1.0, float(getattr(self.ruler, "pixels_per_second", 40.0)))
        tol = snap_px / pps
        cands = [0.0, float(getattr(self.project, "playhead_time", 0.0)), float(getattr(self.project, "start_range", 0.0)), float(getattr(self.project, "end_range", 30.0))]
        for m in (getattr(self.project, "markers", None) or []):
            cands.append(float(m.time_sec))
        for fm in (getattr(self.project, "blocking_formations", None) or []):
            cands.append(float(fm.start_time))
            cands.append(float(fm.end_time))
        for g in collect_master_canvas_groups(self.project, target_group=None):
            if exclude_gid and g["gid"] == exclude_gid:
                continue
            cands.append(g["start_time"])
            cands.append(g["end_time"])

        best_t = raw_t
        best_d = tol + 1e-6
        snapped = False
        for c in cands:
            d = abs(raw_t - c)
            if d <= tol and d < best_d:
                best_d = d
                best_t = max(0.0, c)
                snapped = True
        return best_t, snapped

    def paintEvent(self, event):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        hw = int(getattr(self.ruler, "header_width", 180))
        w = self.width()
        h = self.height()

        # Track groove background
        p.fillRect(0, 0, w, h, QColor("#070b15"))
        p.setPen(QPen(QColor("#1a2744"), 1.0))
        p.drawLine(hw, h - 1, w, h - 1)

        tg_cur = str(getattr(self, "active_target_group", "umbrella") or "umbrella").lower()
        if tg_cur not in ("all", "costume", "umbrella"):
            tg_cur = "umbrella"
        groups = collect_master_canvas_groups(self.project, target_group=None)
        active_lanes = self._active_lane_keys(groups)
        n_lanes = len(active_lanes)
        h_sync = self.sync_dynamic_height(groups)
        if h != h_sync:
            h = h_sync
        self._clip_badge_rects = {}
        if n_lanes == 0:
            p.end()
            return
        tv = self.parent()
        sel_clips = set(getattr(tv, "selected_clips", None) or [])

        p.save()
        p.setClipRect(QRectF(float(hw), 0.0, max(1.0, float(w - hw)), float(h)))
        lane_style_map = {
            "umbrella": ("Payung", QColor(6, 182, 212, 16), QColor(125, 211, 252, 85)),
            "costume": ("Kostum", QColor(245, 158, 11, 16), QColor(251, 191, 36, 85)),
            "all": ("All (Payung+Kostum)", QColor(147, 51, 234, 16), QColor(232, 121, 249, 85)),
        }
        for l_idx, l_key in enumerate(active_lanes):
            l_lbl, l_bg, l_fg = lane_style_map[l_key]
            ly0, ly1 = self._lane_y_bounds(l_idx, n_lanes)
            p.fillRect(QRectF(float(hw), ly0, max(1.0, float(w - hw)), ly1 - ly0), l_bg)
            if l_idx < n_lanes - 1:
                p.setPen(QPen(QColor(30, 41, 59, 175), 1.0))
                p.drawLine(QPointF(float(hw), ly1 + 0.8), QPointF(float(w), ly1 + 0.8))
            has_any_in_lane = any(g.get("target_group") == l_key for g in groups)
            if not has_any_in_lane:
                p.setFont(self._font_sub)
                p.setPen(l_fg)
                ico_px = make_vector_pixmap("plus", 11, l_fg.name())
                p.drawPixmap(int(hw + 10), int(ly0 + (ly1 - ly0 - 11) * 0.5), ico_px)
                p.drawText(QRectF(float(hw + 25), ly0, max(80.0, float(w - hw - 32)), ly1 - ly0), Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignLeft, f"Drop Media or Transition — Canvas {l_lbl}")

        for g in groups:
            x0 = self.ruler.time_to_x(g["start_time"])
            x1 = self.ruler.time_to_x(g["end_time"])
            if x1 < hw or x0 > w:
                continue
            g_tg = g.get("target_group", "umbrella")
            l_idx = active_lanes.index(g_tg) if g_tg in active_lanes else 0
            ly0, ly1 = self._lane_y_bounds(l_idx, n_lanes)
            cw = max(8.0, x1 - x0)
            is_sel = (self.selected_gid == g["gid"]) or (g["gid"] in getattr(self, "selected_gids", set())) or any(c in sel_clips for _t, c in g["clips"])
            cr = QRectF(x0, ly0, cw, ly1 - ly0)
            lead_c = g.get("lead_clip")
            is_trans = (getattr(lead_c, "asset_type", "") == "transition")
            trans_kind_low = str(getattr(lead_c, "asset_path", "") or "").lower() if is_trans else ""

            grad = QLinearGradient(x0, ly0, x1, ly0)
            if is_trans:
                grad.setColorAt(0.0, QColor(15, 23, 42, 238 if is_sel else 210))
                grad.setColorAt(0.50, QColor(88, 28, 135, 238 if is_sel else 205))
                grad.setColorAt(1.0, QColor(8, 145, 178, 238 if is_sel else 210))
                border_c = QColor("#ffffff") if is_sel else QColor("#f0abfc")
            elif g_tg == "costume":
                grad.setColorAt(0.0, QColor(217, 119, 6, 225 if is_sel else 170))
                grad.setColorAt(0.55, QColor(245, 158, 11, 225 if is_sel else 175))
                grad.setColorAt(1.0, QColor(234, 88, 12, 225 if is_sel else 170))
                border_c = QColor("#ffffff") if is_sel else QColor("#fbbf24")
            elif g_tg == "all":
                grad.setColorAt(0.0, QColor(8, 145, 178, 225 if is_sel else 170))
                grad.setColorAt(0.50, QColor(147, 51, 234, 225 if is_sel else 175))
                grad.setColorAt(1.0, QColor(217, 119, 6, 225 if is_sel else 170))
                border_c = QColor("#ffffff") if is_sel else QColor("#e879f9")
            else:
                grad.setColorAt(0.0, QColor(6, 182, 212, 220 if is_sel else 165))
                grad.setColorAt(0.55, QColor(124, 58, 237, 220 if is_sel else 170))
                grad.setColorAt(1.0, QColor(217, 70, 239, 220 if is_sel else 165))
                border_c = QColor("#ffffff") if is_sel else QColor("#38bdf8")
            p.setBrush(grad)
            p.setPen(QPen(border_c, 1.5 if is_sel else 1.1))
            p.drawRoundedRect(cr, 3.5, 3.5)

            # Vector Transition Curves OR Auto-Fade Corner Ramps inside Master Canvas clip bar
            if is_trans and cw >= 16.0:
                p.save()
                p.setClipRect(cr.adjusted(1.0, 1.0, -1.0, -1.0))
                if "fade_in" in trans_kind_low:
                    p.setPen(QPen(QColor(56, 246, 255, 185), 1.4))
                    p.drawLine(QPointF(x0 + 2.0, ly1 - 2.0), QPointF(x1 - 2.0, ly0 + 2.0))
                elif "fade_out" in trans_kind_low:
                    p.setPen(QPen(QColor(244, 114, 182, 185), 1.4))
                    p.drawLine(QPointF(x0 + 2.0, ly0 + 2.0), QPointF(x1 - 2.0, ly1 - 2.0))
                else:
                    p.setPen(QPen(QColor(56, 246, 255, 155), 1.3))
                    p.drawLine(QPointF(x0 + 2.0, ly1 - 2.0), QPointF(x1 - 2.0, ly0 + 2.0))
                    p.setPen(QPen(QColor(240, 171, 252, 155), 1.3))
                    p.drawLine(QPointF(x0 + 2.0, ly0 + 2.0), QPointF(x1 - 2.0, ly1 - 2.0))
                p.restore()
            elif not is_trans and getattr(lead_c, "auto_fade_enabled", False) and cw >= 20.0:
                fin_d = max(0.0, float(getattr(lead_c, "fade_in_dur", 0.5)))
                fout_d = max(0.0, float(getattr(lead_c, "fade_out_dur", 0.5)))
                p.save()
                p.setClipRect(cr.adjusted(1.0, 1.0, -1.0, -1.0))
                p.setPen(QPen(QColor(224, 242, 254, 175), 1.3))
                if fin_d > 0.01:
                    fx_in = min(x1 - 2.0, self.ruler.time_to_x(g["start_time"] + fin_d))
                    p.drawLine(QPointF(x0 + 1.0, ly1 - 1.5), QPointF(fx_in, ly0 + 1.5))
                if fout_d > 0.01:
                    fx_out = max(x0 + 2.0, self.ruler.time_to_x(g["end_time"] - fout_d))
                    p.drawLine(QPointF(fx_out, ly0 + 1.5), QPointF(x1 - 1.0, ly1 - 1.5))
                p.restore()

            # Left / Right resize grips
            if cw >= 14.0:
                p.setPen(Qt.PenStyle.NoPen)
                p.setBrush(QColor(224, 242, 254, 195))
                p.drawRoundedRect(QRectF(x0 + 1.5, ly0 + 2.5, 2.0, (ly1 - ly0) - 5.0), 1.0, 1.0)
                p.drawRoundedRect(QRectF(x1 - 3.5, ly0 + 2.5, 2.0, (ly1 - ly0) - 5.0), 1.0, 1.0)

            # Inline clickable Target Badge Pill (`P1-6 ▾`, `K1-4 ▾`, `All (10) ▾`, `P1,3,5 ▾`)
            badge_w = 0.0
            if cw >= 54.0:
                b_txt = format_canvas_target_badge(self.project, g)
                p.setFont(self._font_badge)
                bw_raw = float(p.fontMetrics().horizontalAdvance(b_txt) + 10)
                badge_w = min(max(36.0, bw_raw), max(36.0, cw * 0.45))
                br = QRectF(x1 - badge_w - 5.0, ly0 + 2.0, badge_w, (ly1 - ly0) - 4.0)
                self._clip_badge_rects[g["gid"]] = br
                p.setBrush(QColor(5, 10, 22, 225))
                p.setPen(QPen(border_c, 0.9))
                p.drawRoundedRect(br, 3.0, 3.0)
                p.setPen(QColor("#e0f2fe") if g_tg == "umbrella" else (QColor("#fef3c7") if g_tg == "costume" else QColor("#fae8ff")))
                p.drawText(br, Qt.AlignmentFlag.AlignCenter, b_txt)

            # Label & Vector Transition Icon
            if cw >= 28.0:
                left_pad = 6.0
                if is_trans and cw >= 36.0:
                    ico_k = "fade_in" if "fade_in" in trans_kind_low else ("fade_out" if "fade_out" in trans_kind_low else "crossfade")
                    t_px = make_vector_pixmap(ico_k, 12, "#f0abfc")
                    p.drawPixmap(int(x0 + 5.0), int(ly0 + (ly1 - ly0 - 12.0) * 0.5), t_px)
                    left_pad = 20.0
                p.setFont(self._font_clip)
                p.setPen(QColor("#f8fafc"))
                right_pad = (badge_w + 9.0) if badge_w > 0 else 5.0
                txt_rect = cr.adjusted(left_pad, 0.0, -right_pad, 0.0)
                if txt_rect.width() >= 8.0:
                    p.drawText(
                        txt_rect,
                        Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignLeft,
                        p.fontMetrics().elidedText(g["title"], Qt.TextElideMode.ElideRight, max(8, int(txt_rect.width()))),
                    )

            # Motion keyframe diamonds along bottom edge of clip's sub-lane
            mkfs = (g["meta"] or {}).get("media_keyframes") or []
            if mkfs:
                ky = ly1 - 3.2
                dur_g = max(0.1, float(g.get("duration", 0.1)))
                for mk in mkfs:
                    rt = float(mk.get("rel_t", 0.0))
                    if not (-0.01 <= rt <= dur_g + 0.01):
                        continue
                    kx = self.ruler.time_to_x(g["start_time"] + rt)
                    if x0 - 4.0 <= kx <= x1 + 4.0:
                        is_act_k = (
                            (self._drag_mode == "kf" and self._drag_kf_id == mk.get("id"))
                            or (self.selected_kf_id is not None and str(mk.get("id")) == str(self.selected_kf_id))
                        )
                        rd = 4.2 if is_act_k else 3.0
                        dia = QPolygonF([QPointF(kx, ky - rd), QPointF(kx + rd, ky), QPointF(kx, ky + rd), QPointF(kx - rd, ky)])
                        p.setBrush(QColor("#fde047") if is_act_k else QColor("#c084fc"))
                        p.setPen(QPen(QColor("#ffffff") if is_act_k else QColor("#3b0764"), 1.3 if is_act_k else 0.85))
                        p.drawPolygon(dia)

        # Drop preview ghost strictly inside hovered sub-lane
        if self._hover_drop_t is not None:
            gy0, gy1 = self._lane_y_bounds(int(getattr(self, "_hover_drop_lane", 0)), n_lanes)
            dx0 = self.ruler.time_to_x(self._hover_drop_t)
            dx1 = self.ruler.time_to_x(self._hover_drop_t + self._hover_drop_dur)
            p.setBrush(QColor(0, 229, 255, 78))
            p.setPen(QPen(QColor("#38f6ff"), 1.6, Qt.PenStyle.DashLine))
            p.drawRoundedRect(QRectF(dx0, gy0, max(16.0, dx1 - dx0), gy1 - gy0), 4.0, 4.0)

        if self._snap_guide_time is not None:
            sx = self.ruler.time_to_x(self._snap_guide_time)
            p.setPen(QPen(QColor("#00e5ff"), 1.4, Qt.PenStyle.DashLine))
            p.drawLine(QPointF(sx, 0.0), QPointF(sx, float(h)))

        # Floating Time HUD Pill during timeline drag / trim / keyframe slide
        if self._drag_mode and self._drag_gid:
            drag_grp = next((gr for gr in groups if gr["gid"] == self._drag_gid), None)
            if drag_grp is not None:
                if self._drag_mode == "kf" and self._drag_kf_id:
                    k_hit = next((mk for mk in ((drag_grp.get("meta") or {}).get("media_keyframes") or []) if str(mk.get("id")) == self._drag_kf_id), None)
                    t_abs = drag_grp["start_time"] + float(k_hit.get("rel_t", 0.0)) if k_hit else drag_grp["start_time"]
                    hud_txt = f"KF @ {t_abs:.2f}s"
                    hx_ref = self.ruler.time_to_x(t_abs)
                else:
                    hud_txt = f"{drag_grp['start_time']:.2f}s → {drag_grp['end_time']:.2f}s ({drag_grp['duration']:.2f}s)"
                    hx_ref = self.ruler.time_to_x(drag_grp["end_time"] if self._drag_mode == "right" else drag_grp["start_time"])
                p.setFont(self._font_sub)
                tw_h = float(p.fontMetrics().horizontalAdvance(hud_txt) + 14)
                hx_p = max(float(hw) + 4.0, min(float(w) - tw_h - 6.0, hx_ref + 8.0))
                hrect = QRectF(hx_p, 2.0, tw_h, 16.0)
                p.setBrush(QColor(7, 13, 28, 240))
                p.setPen(QPen(QColor("#38bdf8"), 1.1))
                p.drawRoundedRect(hrect, 4.5, 4.5)
                p.setPen(QColor("#e0f2fe"))
                p.drawText(hrect, Qt.AlignmentFlag.AlignCenter, hud_txt)
        p.restore()

        # Left Sticky Header Card (Drawn last so clips cleanly scroll beneath it)
        hdr_grad = QLinearGradient(0.0, 0.0, float(hw), 0.0)
        hdr_grad.setColorAt(0.0, QColor("#0b142a"))
        hdr_grad.setColorAt(1.0, QColor("#181033"))
        p.setBrush(hdr_grad)
        p.setPen(QPen(QColor("#7c3aed"), 1.0))
        p.drawRect(QRectF(0.0, 0.0, float(hw), float(h - 1)))

        self._collapse_btn_rect = QRectF()
        self._tab_umb_rect = QRectF()
        self._tab_cost_rect = QRectF()
        self._group_dd_rect = QRectF()

        p.setFont(self._font_hdr)
        hdr_c = QColor("#e879f9") if "all" in active_lanes else (QColor("#7dd3fc") if "umbrella" in active_lanes else QColor("#fde68a"))
        p.setPen(hdr_c)
        if n_lanes == 1:
            p.drawText(QRectF(8.0, 0.0, float(hw - 14), float(h)), Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignLeft, "MASTER CANVAS")
        else:
            p.drawText(QRectF(8.0, 2.0, float(hw - 14), 14.0), Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignLeft, "MASTER CANVAS")
            short_names = {"umbrella": "Payung", "costume": "Kostum", "all": "All"}
            p.setFont(self._font_sub)
            p.setPen(QColor("#a5b4fc"))
            p.drawText(QRectF(8.0, 17.0, float(hw - 14), float(h - 19)), Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignLeft, " • ".join(short_names[k] for k in active_lanes))
        p.end()

    def _hit_test(self, x: float, y: float) -> Tuple[Optional[str], Optional[Dict[str, Any]], Optional[Dict[str, Any]]]:
        """Returns `(kind, group_dict, kf_dict_or_None)` for `x, y` across active sub-lanes."""
        hw = float(getattr(self.ruler, "header_width", 180))
        if x < hw:
            return (None, None, None)
        groups = collect_master_canvas_groups(self.project, target_group=None)
        active_lanes = self._active_lane_keys(groups)
        n_lanes = len(active_lanes)
        pt = QPointF(x, y)
        for g in groups:
            g_tg = g.get("target_group", "umbrella")
            l_idx = active_lanes.index(g_tg) if g_tg in active_lanes else 0
            ly0, ly1 = self._lane_y_bounds(l_idx, n_lanes)
            if not (ly0 - 2.0 <= y <= ly1 + 2.0):
                continue
            br = self._clip_badge_rects.get(g["gid"])
            if br is not None and br.contains(pt):
                return ("badge", g, None)
            x0 = self.ruler.time_to_x(g["start_time"])
            x1 = self.ruler.time_to_x(g["end_time"])
            dur_g = max(0.1, float(g.get("duration", 0.1)))
            for mk in (g["meta"] or {}).get("media_keyframes") or []:
                rt_k = float(mk.get("rel_t", 0.0))
                if not (-0.01 <= rt_k <= dur_g + 0.01):
                    continue
                kx = self.ruler.time_to_x(g["start_time"] + rt_k)
                if abs(x - kx) <= 7.0 and y >= ly1 - 8.0:
                    return ("kf", g, mk)
            if x0 - 5.0 <= x <= x1 + 5.0:
                if abs(x - x1) <= 7.0 and (x1 - x0) >= 12.0:
                    return ("right", g, None)
                if abs(x - x0) <= 7.0 and (x1 - x0) >= 16.0:
                    return ("left", g, None)
                return ("move", g, None)
        return (None, None, None)

    def _find_timeline_view(self):
        tv = self.parent()
        while tv is not None and not hasattr(tv, "selected_clips"):
            tv = tv.parent()
        return tv

    def _select_group_in_timeline(self, g: Optional[Dict[str, Any]], additive: bool = False):
        tv = self._find_timeline_view()
        if g is None:
            if not additive:
                self.selected_gid = None
                self.selected_gids.clear()
                if tv is not None:
                    tv.selected_clips = []
                    if hasattr(tv, "update_all_lanes"):
                        tv.update_all_lanes()
            self.group_selected.emit(None)
            self.update()
            return
        gid = g["gid"]
        if additive:
            if gid in self.selected_gids and len(self.selected_gids) > 1:
                self.selected_gids.discard(gid)
                self.selected_gid = next(iter(self.selected_gids), None)
            else:
                self.selected_gids.add(gid)
                self.selected_gid = gid
        else:
            if gid not in self.selected_gids:
                self.selected_gids = {gid}
            self.selected_gid = gid
        if tv is not None:
            all_grps = collect_master_canvas_groups(self.project, target_group=None)
            sel_c = []
            for cg in all_grps:
                if cg["gid"] in self.selected_gids:
                    for _t, c in cg["clips"]:
                        if c not in sel_c:
                            sel_c.append(c)
            tv.selected_clips = sel_c
            bt = getattr(tv, "blocking_track", None)
            if bt is not None and (getattr(bt, "selected_formation", None) is not None or getattr(bt, "selected_formations", None)):
                bt.set_selected_formation(None)
            if hasattr(tv, "update_all_lanes"):
                tv.update_all_lanes()
        self.group_selected.emit(g["lead_clip"])
        self.update()

    def dragEnterEvent(self, event):
        md = event.mimeData()
        avail = get_available_master_canvas_lanes(self.project)
        if avail and (md.hasFormat("application/x-trisuka-asset") or md.hasUrls()):
            pos = event.position() if hasattr(event, "position") else event.pos()
            raw_t = max(0.0, self.ruler.x_to_time(float(pos.x())))
            st_t, _ = self._snap_time(raw_t)
            self._hover_drop_t = st_t
            self._hover_drop_dur = 5.0
            if md.hasFormat("application/x-trisuka-asset"):
                try:
                    _ad = json.loads(bytes(md.data("application/x-trisuka-asset")).decode("utf-8"))
                    if str(_ad.get("asset_type") or "") == "transition":
                        self._hover_drop_dur = float(_ad.get("duration") or 1.5)
                except Exception:
                    pass
            self.sync_dynamic_height()
            l_idx, _tg = self._lane_from_y(float(pos.y()))
            self._hover_drop_lane = l_idx
            self.update()
            event.acceptProposedAction()
            return
        event.ignore()

    def dragMoveEvent(self, event):
        md = event.mimeData()
        if md.hasFormat("application/x-trisuka-asset") or md.hasUrls():
            pos = event.position() if hasattr(event, "position") else event.pos()
            raw_t = max(0.0, self.ruler.x_to_time(float(pos.x())))
            st_t, snapped = self._snap_time(raw_t)
            l_idx, _tg = self._lane_from_y(float(pos.y()))
            self._hover_drop_lane = l_idx
            self._hover_drop_t = st_t
            self._snap_guide_time = st_t if snapped else None
            self.update()
            event.acceptProposedAction()
            return
        event.ignore()

    def dragLeaveEvent(self, event):
        self._hover_drop_t = None
        self._snap_guide_time = None
        self.sync_dynamic_height()
        self.update()
        super().dragLeaveEvent(event)

    def dropEvent(self, event):
        pos = event.position() if hasattr(event, "position") else event.pos()
        _l_idx, drop_tg = self._lane_from_y(float(pos.y()))
        self._hover_drop_t = None
        self._snap_guide_time = None
        raw_t = max(0.0, self.ruler.x_to_time(float(pos.x())))
        drop_t, _ = self._snap_time(raw_t)

        asset_data = None
        md = event.mimeData()
        if md.hasFormat("application/x-trisuka-asset"):
            try:
                asset_data = json.loads(bytes(md.data("application/x-trisuka-asset")).decode("utf-8"))
            except Exception:
                asset_data = None
        elif md.hasUrls():
            urls = md.urls()
            if urls:
                lp = urls[0].toLocalFile()
                ext = os.path.splitext(lp)[1].lower()
                atype = "video" if ext in (".mp4", ".avi", ".mov", ".webm", ".mkv", ".gif") else ("animation" if ext == ".bin" else "image")
                asset_data = {"title": os.path.splitext(os.path.basename(lp))[0], "asset_type": atype, "asset_path": lp, "duration": 6.0}

        if asset_data:
            grp = create_master_canvas_group(self.project, asset_data, drop_t, target_group=drop_tg)
            if grp is not None:
                event.acceptProposedAction()
                self.set_active_target_group(drop_tg, emit_signal=True)
                self._select_group_in_timeline(grp)
                self.sync_dynamic_height()
                tv = self.parent()
                if tv is not None and hasattr(tv, "refresh_tracks"):
                    tv.refresh_tracks()
                self.canvas_modified.emit()
                self.canvas_dropped.emit(grp["lead_clip"])
                self.update()
                return
        self.sync_dynamic_height()
        self.update()
        event.ignore()

    def mousePressEvent(self, event):
        if event.button() == Qt.MouseButton.LeftButton:
            pt = event.position()
            hw = float(getattr(self.ruler, "header_width", 180))
            if pt.x() < hw:
                if self._collapse_btn_rect.contains(pt):
                    self.tracks_collapsed = not self.tracks_collapsed
                    self.collapse_toggled.emit(self.tracks_collapsed)
                    self.update()
                    event.accept()
                    return
                if self._group_dd_rect.contains(pt):
                    self._open_target_group_dropdown(event.globalPosition().toPoint())
                    event.accept()
                    return
                return
            kind, grp, kf = self._hit_test(pt.x(), pt.y())
            if kind == "badge" and grp is not None:
                self._select_group_in_timeline(grp)
                b_rect = self._clip_badge_rects.get(grp["gid"], QRectF(pt.x(), pt.y(), 60.0, 16.0))
                self._open_target_badge_popover(grp["gid"], b_rect)
                event.accept()
                return
            if kind is not None and grp is not None:
                is_shift_sel = bool(event.modifiers() & Qt.KeyboardModifier.ShiftModifier)
                grp_tg = grp.get("target_group", "umbrella")
                if grp_tg != self.active_target_group:
                    self.active_target_group = grp_tg
                    self.target_group_changed.emit(grp_tg)
                if not is_shift_sel and grp["gid"] not in self.selected_gids:
                    self.selected_gids = {grp["gid"]}
                self._select_group_in_timeline(grp, additive=is_shift_sel)
                self.project.push_undo_state()
                win_u = self.window()
                if win_u and hasattr(win_u, "_update_undo_redo_ui"):
                    win_u._update_undo_redo_ui()
                self._drag_mode = kind
                self._drag_gid = grp["gid"]
                self._drag_kf_id = str(kf.get("id")) if isinstance(kf, dict) else None
                self.selected_kf_id = self._drag_kf_id if kind == "kf" else None
                if kind == "kf" and isinstance(kf, dict):
                    kf_abs = round(grp["start_time"] + float(kf.get("rel_t", 0.0)), 3)
                    self.playhead_jump_requested.emit(kf_abs)
                t_clk = self.ruler.x_to_time(pt.x())
                self._drag_grab_dt = max(0.0, t_clk - grp["start_time"])
                self._drag_edge_grab_dt = (t_clk - grp["start_time"]) if kind == "left" else ((t_clk - grp["end_time"]) if kind == "right" else 0.0)
                self._drag_orig_start = grp["start_time"]
                self._drag_orig_dur = grp["duration"]
                all_grps_mv = collect_master_canvas_groups(self.project, target_group=None)
                self._multi_drag_orig_starts = {
                    cg["gid"]: float(cg["start_time"])
                    for cg in all_grps_mv
                    if cg["gid"] in self.selected_gids
                }
                self._drag_orig_offsets = {cl.id: float(getattr(cl, "offset_time", 0.0)) for _t, cl in grp["clips"]}
                self._drag_orig_kfs = {
                    cl.id: copy.deepcopy((getattr(cl, "canvas_meta", None) or {}).get("media_keyframes") or [])
                    for _t, cl in grp["clips"]
                }
                self._drag_press_px = float(pt.x())
                self._ctrl_drag_pending = (kind == "move" and bool(event.modifiers() & Qt.KeyboardModifier.ControlModifier))
                self._ctrl_drag_cloned = False
                self.setCursor(Qt.CursorShape.SizeHorCursor if kind != "move" else Qt.CursorShape.ClosedHandCursor)
                event.accept()
                return
            # Click / drag empty space -> rubberband marquee selection OR click-scrub playhead!
            self.setFocus()
            is_mod_add = bool(event.modifiers() & (Qt.KeyboardModifier.ControlModifier | Qt.KeyboardModifier.ShiftModifier))
            self._rb_pending = True
            self._rb_active = False
            self._rb_press_pt = QPointF(pt.x(), pt.y())
            self._rb_origin_global = event.globalPosition().toPoint()
            self._rb_clear_on_start = (not is_mod_add)
            event.accept()
            return
        super().mousePressEvent(event)

    def mouseMoveEvent(self, event):
        pt = event.position()
        if (self._rb_pending or self._rb_active) and (event.buttons() & Qt.MouseButton.LeftButton):
            tv = self._find_timeline_view()
            if self._rb_pending and math.hypot(pt.x() - self._rb_press_pt.x(), pt.y() - self._rb_press_pt.y()) >= 4.0:
                self._rb_pending = False
                self._rb_active = True
                if tv is not None and hasattr(tv, "start_rubberband"):
                    tv.start_rubberband(self._rb_origin_global, clear_selection=self._rb_clear_on_start, target="canvas")
            if self._rb_active and tv is not None and hasattr(tv, "update_rubberband"):
                tv.update_rubberband(event.globalPosition().toPoint())
                event.accept()
                return

        if self._drag_mode and self._drag_gid:
            if self._ctrl_drag_pending and not self._ctrl_drag_cloned and abs(float(pt.x()) - self._drag_press_px) >= 5.0:
                cloned = clone_master_canvas_group(self.project, self._drag_gid, target_start=self._drag_orig_start, push_undo=False, resolve_overlaps=False)
                if cloned is not None:
                    self._drag_gid = cloned["gid"]
                    self.selected_gid = cloned["gid"]
                    self._ctrl_drag_cloned = True
                    self.setCursor(Qt.CursorShape.DragCopyCursor)
                    tv = self.parent()
                    if tv is not None:
                        if hasattr(tv, "selected_clips"):
                            tv.selected_clips = [c for _t, c in cloned["clips"]]
                        if hasattr(tv, "refresh_tracks"):
                            tv.refresh_tracks()
            grp = _find_group_entry(self.project, self._drag_gid)
            if grp is None:
                return
            t_cur = self.ruler.x_to_time(pt.x())
            if self._drag_mode == "kf" and self._drag_kf_id:
                rel_new = round(max(0.0, min(grp["duration"], t_cur - grp["start_time"])), 3)
                def _upd_kf(meta, _st, _dur):
                    kfs = list(meta.get("media_keyframes") or [])
                    for mk in kfs:
                        if str(mk.get("id")) == self._drag_kf_id:
                            mk["rel_t"] = rel_new
                            break
                    kfs.sort(key=lambda m: float(m.get("rel_t", 0.0)))
                    meta["media_keyframes"] = kfs
                sync_meta_to_group(self.project, self._drag_gid, _upd_kf)
            elif self._drag_mode == "right":
                raw_end = max(self._drag_orig_start + 0.25, t_cur - self._drag_edge_grab_dt)
                end_snap, snapped = self._snap_time(raw_end, exclude_gid=self._drag_gid)
                new_dur = round(max(0.25, end_snap - self._drag_orig_start), 3)
                self._snap_guide_time = end_snap if snapped else None
                for _trk, clip in grp["clips"]:
                    clip.start_time = round(self._drag_orig_start, 3)
                    clip.duration = new_dur
                    if isinstance(clip.canvas_meta, dict):
                        clip.canvas_meta["canvas_group_start"] = clip.start_time
                        clip.canvas_meta["duration"] = new_dur
                        clip.canvas_meta["trim_out_sec"] = round(float(getattr(clip, "offset_time", 0.0)) + new_dur, 3)
            elif self._drag_mode == "left":
                orig_end = self._drag_orig_start + self._drag_orig_dur
                raw_st = max(0.0, min(orig_end - 0.25, t_cur - self._drag_edge_grab_dt))
                st_snap, snapped = self._snap_time(raw_st, exclude_gid=self._drag_gid)
                st_snap = max(0.0, min(orig_end - 0.25, st_snap))
                shift_orig = st_snap - self._drag_orig_start
                new_dur = round(max(0.25, orig_end - st_snap), 3)
                self._snap_guide_time = st_snap if snapped else None
                for _trk, clip in grp["clips"]:
                    clip.start_time = round(st_snap, 3)
                    clip.duration = new_dur
                    spd = max(0.05, float(getattr(clip, "speed", 1.0)))
                    t_scale = spd if getattr(clip, "asset_type", "") in ("video", "animation") else 1.0
                    orig_off = float(self._drag_orig_offsets.get(clip.id, getattr(clip, "offset_time", 0.0)))
                    clip.offset_time = round(max(0.0, orig_off + shift_orig * t_scale), 4)
                    if isinstance(clip.canvas_meta, dict):
                        clip.canvas_meta.setdefault("media_origin_start", self._drag_orig_start)
                        clip.canvas_meta["canvas_group_start"] = clip.start_time
                        clip.canvas_meta["duration"] = new_dur
                        orig_kfs = self._drag_orig_kfs.get(clip.id) or []
                        if orig_kfs:
                            new_kfs = []
                            for mk in orig_kfs:
                                rk = copy.deepcopy(mk)
                                rk["rel_t"] = round(float(mk.get("rel_t", 0.0)) - shift_orig, 4)
                                new_kfs.append(rk)
                            clip.canvas_meta["media_keyframes"] = new_kfs
            elif self._drag_mode == "move":
                raw_st = max(0.0, t_cur - self._drag_grab_dt)
                new_st, snapped = self._snap_time(raw_st, exclude_gid=self._drag_gid)
                delta_mv = new_st - self._drag_orig_start
                if len(self._multi_drag_orig_starts) > 1 and self._drag_gid in self._multi_drag_orig_starts:
                    min_orig = min(self._multi_drag_orig_starts.values())
                    if min_orig + delta_mv < 0.0:
                        delta_mv = -min_orig
                        new_st = self._drag_orig_start + delta_mv
                    self._snap_guide_time = new_st if snapped else None
                    for sg_id, orig_s in self._multi_drag_orig_starts.items():
                        s_grp = _find_group_entry(self.project, sg_id)
                        if s_grp is None:
                            continue
                        tgt_s = round(max(0.0, orig_s + delta_mv), 3)
                        d_s = tgt_s - orig_s
                        for _trk, clip in s_grp["clips"]:
                            clip.start_time = tgt_s
                            if isinstance(clip.canvas_meta, dict):
                                clip.canvas_meta["canvas_group_start"] = tgt_s
                                if "media_origin_start" in clip.canvas_meta:
                                    clip.canvas_meta["media_origin_start"] = round(float(clip.canvas_meta["media_origin_start"]) + d_s, 3)
                else:
                    self._snap_guide_time = new_st if snapped else None
                    for _trk, clip in grp["clips"]:
                        clip.start_time = round(new_st, 3)
                        if isinstance(clip.canvas_meta, dict):
                            clip.canvas_meta["canvas_group_start"] = round(new_st, 3)
                            if "media_origin_start" in clip.canvas_meta:
                                clip.canvas_meta["media_origin_start"] = round(float(clip.canvas_meta["media_origin_start"]) + delta_mv, 3)

                # Opsi B: Dragging bar vertically across active sub-lanes moves Master Canvas group between devices
                _mv_idx, hover_tg = self._lane_from_y(float(pt.y()))
                avail_lanes = get_available_master_canvas_lanes(self.project)
                if hover_tg in avail_lanes and hover_tg != grp.get("target_group"):
                    if move_master_canvas_group_target(self.project, self._drag_gid, hover_tg, resolve_overlaps=False):
                        moved_grp = _find_group_entry(self.project, self._drag_gid)
                        tv_mv = self.parent()
                        if tv_mv is not None and moved_grp is not None and hasattr(tv_mv, "selected_clips"):
                            tv_mv.selected_clips = [c for _t, c in moved_grp["clips"]]
                        self.set_active_target_group(hover_tg, emit_signal=True)
                        self._select_group_in_timeline(moved_grp)

            tv = self.parent()
            if tv is not None and hasattr(tv, "update_all_lanes"):
                tv.update_all_lanes(content_only=True)
            self.update()
            self.canvas_modified.emit()
            event.accept()
            return

        kind, _grp, _kf = self._hit_test(pt.x(), pt.y())
        if kind in ("left", "right", "kf"):
            self.setCursor(Qt.CursorShape.SizeHorCursor)
        elif kind == "move":
            self.setCursor(Qt.CursorShape.OpenHandCursor)
        else:
            self.unsetCursor()
        super().mouseMoveEvent(event)

    def mouseReleaseEvent(self, event):
        if self._rb_active or self._rb_pending:
            was_active = self._rb_active
            pt = event.position()
            self._rb_active = False
            self._rb_pending = False
            tv = self._find_timeline_view()
            if was_active:
                if tv is not None and hasattr(tv, "finish_rubberband"):
                    tv.finish_rubberband()
            else:
                self.selected_kf_id = None
                self._select_group_in_timeline(None)
                t_new = max(0.0, self.ruler.x_to_time(pt.x()))
                self.ruler.playhead_moved.emit(t_new)
            event.accept()
            return

        if self._drag_mode:
            if self._drag_gid:
                moved_ids = list(self._multi_drag_orig_starts.keys()) if (self._drag_mode == "move" and len(self._multi_drag_orig_starts) > 1) else [self._drag_gid]
                for mg_id in moved_ids:
                    grp = _find_group_entry(self.project, mg_id)
                    if grp is not None:
                        for trk, clip in grp["clips"]:
                            trk.resolve_clip_overlaps(clip)
                from .v34_dialogs import resync_canvas_clips_with_blocking
                resync_canvas_clips_with_blocking(self.project)
            self._drag_mode = None
            self._drag_gid = None
            self._drag_kf_id = None
            self._multi_drag_orig_starts.clear()
            self._ctrl_drag_pending = False
            self._ctrl_drag_cloned = False
            self._snap_guide_time = None
            self.project.sync_end_range_after_edit()
            self.project.is_modified = True
            self.unsetCursor()
            self.update()
            tv = self.parent()
            if tv is not None and hasattr(tv, "refresh_tracks"):
                tv.refresh_tracks()
            self.canvas_modified.emit()
        super().mouseReleaseEvent(event)

    def delete_group(self, gid: str, push_undo: bool = True) -> bool:
        grp = _find_group_entry(self.project, gid)
        if grp is None:
            return False
        if push_undo:
            self.project.push_undo_state()
        for trk, clip in grp["clips"]:
            if clip in trk.clips:
                trk.clips.remove(clip)
        if self.selected_gid == gid:
            self.selected_gid = None
            self.selected_kf_id = None
        tv = self.parent()
        if tv is not None and hasattr(tv, "selected_clips"):
            tv.selected_clips = [c for c in tv.selected_clips if c not in {cl for _t, cl in grp["clips"]}]
            tv.refresh_tracks()
        self.project.sync_end_range_after_edit()
        self.project.is_modified = True
        self.group_selected.emit(None)
        self.canvas_modified.emit()
        self.update()
        return True

    def slice_group_at_time(self, gid: str, t_split: float, push_undo: bool = True) -> bool:
        from .v34_dialogs import _eval_base_media_xform_at, resync_canvas_clips_with_blocking, _DYN_CANVAS_BOUNDS_CACHE
        grp = _find_group_entry(self.project, gid)
        if grp is None:
            return False
        if not (grp["start_time"] + 0.05 < t_split < grp["end_time"] - 0.05):
            return False
        if push_undo:
            self.project.push_undo_state()
        split_offset = round(float(t_split) - grp["start_time"], 3)
        right_gid = uuid.uuid4().hex[:10]
        right_lead = None

        orig_meta = grp.get("meta") or {}
        sx_m, sy_m, ox_m, oy_m, rot_m = _eval_base_media_xform_at(orig_meta, split_offset)
        bnd_vals = {
            "scale_x": int(round(sx_m * 100.0)),
            "scale_y": int(round(sy_m * 100.0)),
            "offset_x": int(round(ox_m * 100.0)),
            "offset_y": int(round(oy_m * 100.0)),
            "rotation": int(round(rot_m)),
        }
        orig_kfs = list(orig_meta.get("media_keyframes") or [])
        left_kfs, right_kfs = [], []
        if orig_kfs:
            left_kfs = [copy.deepcopy(k) for k in orig_kfs]
            right_kfs = []
            for k in orig_kfs:
                rk = copy.deepcopy(k)
                rk["id"] = uuid.uuid4().hex[:8]
                rk["rel_t"] = round(float(k.get("rel_t", 0.0)) - split_offset, 4)
                right_kfs.append(rk)

        orig_origin = float(orig_meta.get("media_origin_start", grp["start_time"]))
        for trk, clip in grp["clips"]:
            orig_dur = float(clip.duration)
            clip.duration = round(split_offset, 3)
            if isinstance(clip.canvas_meta, dict):
                clip.canvas_meta["media_origin_start"] = orig_origin
                clip.canvas_meta["duration"] = clip.duration
                clip.canvas_meta["media_keyframes"] = copy.deepcopy(left_kfs)
            rc = TimelineClipModel.from_dict(clip.to_dict())
            rc.id = uuid.uuid4().hex[:8]
            rc.start_time = round(float(t_split), 3)
            rc.duration = round(max(0.1, orig_dur - split_offset), 3)
            spd = max(0.05, float(getattr(clip, "speed", 1.0)))
            t_scale = spd if getattr(clip, "asset_type", "") in ("video", "animation") else 1.0
            rc.offset_time = float(getattr(clip, "offset_time", 0.0)) + split_offset * t_scale
            if isinstance(rc.canvas_meta, dict):
                rc.canvas_meta["canvas_group_id"] = right_gid
                rc.canvas_meta["canvas_group_start"] = rc.start_time
                rc.canvas_meta["media_origin_start"] = orig_origin
                rc.canvas_meta["duration"] = rc.duration
                rc.canvas_meta["media_keyframes"] = copy.deepcopy(right_kfs)
                if not right_kfs:
                    rc.canvas_meta.update(bnd_vals)
            trk.clips.append(rc)
            if right_lead is None:
                right_lead = rc

        _DYN_CANVAS_BOUNDS_CACHE.clear()
        resync_canvas_clips_with_blocking(self.project)
        tv = self.parent()
        if tv is not None and hasattr(tv, "refresh_tracks"):
            tv.refresh_tracks()
        self.project.sync_end_range_after_edit()
        self.project.is_modified = True
        self.canvas_modified.emit()
        if right_lead is not None:
            self.selected_gid = right_gid
            self.group_selected.emit(right_lead)
        self.update()
        return True

    def crop_group_right_at_time(self, gid: str, t_crop: float, push_undo: bool = True) -> bool:
        """Trims the right end of an entire Master Canvas group (`[CANVAS]` header + all tracks) at `t_crop` (Shortcut: W)."""
        from .v34_dialogs import resync_canvas_clips_with_blocking, _DYN_CANVAS_BOUNDS_CACHE
        grp = _find_group_entry(self.project, gid)
        if grp is None or not (grp["start_time"] + 0.05 < t_crop < grp["end_time"] - 0.02):
            return False
        if push_undo:
            self.project.push_undo_state()
        new_dur = round(max(0.1, float(t_crop) - grp["start_time"]), 3)
        for _trk, clip in grp["clips"]:
            clip.duration = new_dur
            if isinstance(clip.canvas_meta, dict):
                clip.canvas_meta["duration"] = new_dur
        _DYN_CANVAS_BOUNDS_CACHE.clear()
        resync_canvas_clips_with_blocking(self.project)
        tv = self.parent()
        if tv is not None and hasattr(tv, "refresh_tracks"):
            tv.refresh_tracks()
        self.project.sync_end_range_after_edit()
        self.project.is_modified = True
        self.canvas_modified.emit()
        self.update()
        return True

    def crop_group_left_at_time(self, gid: str, t_crop: float, push_undo: bool = True) -> bool:
        """Trims the left start of an entire Master Canvas group (`[CANVAS]` header + all tracks) at `t_crop` (Shortcut: Q)."""
        from .v34_dialogs import _eval_base_media_xform_at, resync_canvas_clips_with_blocking, _DYN_CANVAS_BOUNDS_CACHE
        grp = _find_group_entry(self.project, gid)
        if grp is None or not (grp["start_time"] + 0.02 < t_crop < grp["end_time"] - 0.05):
            return False
        if push_undo:
            self.project.push_undo_state()
        shift = round(float(t_crop) - grp["start_time"], 3)
        new_dur = round(max(0.1, grp["duration"] - shift), 3)
        new_st = round(float(t_crop), 3)
        orig_meta = grp.get("meta") or {}
        sx_m, sy_m, ox_m, oy_m, rot_m = _eval_base_media_xform_at(orig_meta, shift)
        orig_kfs = list(orig_meta.get("media_keyframes") or [])
        shifted_kfs = []
        if orig_kfs:
            for k in orig_kfs:
                rk = copy.deepcopy(k)
                rk["rel_t"] = round(float(k.get("rel_t", 0.0)) - shift, 4)
                shifted_kfs.append(rk)
        orig_origin = float(orig_meta.get("media_origin_start", grp["start_time"]))
        for _trk, clip in grp["clips"]:
            clip.start_time = new_st
            clip.duration = new_dur
            spd = max(0.05, float(getattr(clip, "speed", 1.0)))
            t_scale = spd if getattr(clip, "asset_type", "") in ("video", "animation") else 1.0
            clip.offset_time = float(getattr(clip, "offset_time", 0.0)) + shift * t_scale
            if isinstance(clip.canvas_meta, dict):
                clip.canvas_meta["canvas_group_start"] = new_st
                clip.canvas_meta["media_origin_start"] = orig_origin
                clip.canvas_meta["duration"] = new_dur
                clip.canvas_meta["media_keyframes"] = copy.deepcopy(shifted_kfs)
        _DYN_CANVAS_BOUNDS_CACHE.clear()
        resync_canvas_clips_with_blocking(self.project)
        tv = self.parent()
        if tv is not None and hasattr(tv, "refresh_tracks"):
            tv.refresh_tracks()
        self.project.sync_end_range_after_edit()
        self.project.is_modified = True
        self.canvas_modified.emit()
        self.update()
        return True

    def beat_split_group(self, gid: str) -> int:
        """Splits a Master Canvas group automatically at all beat/cue markers inside its span (right-to-left)."""
        grp = _find_group_entry(self.project, gid)
        if grp is None:
            return 0
        m_times = sorted(
            {
                round(float(m.time_sec), 3)
                for m in (getattr(self.project, "markers", None) or [])
                if grp["start_time"] + 0.08 < float(m.time_sec) < grp["end_time"] - 0.08
            },
            reverse=True,
        )
        if not m_times:
            return 0
        self.project.push_undo_state()
        cuts = 0
        for mt in m_times:
            if self.slice_group_at_time(gid, mt, push_undo=False):
                cuts += 1
        return cuts

    def _prompt_swap_visual_for_group(self, gid: str) -> bool:
        from ..core.path_utils import get_last_dialog_dir, remember_dialog_dir
        path, _ = QFileDialog.getOpenFileName(
            self,
            "Swap Visual Master Canvas",
            get_last_dialog_dir("media"),
            "Media Files (*.mp4 *.mov *.avi *.webm *.mkv *.gif *.png *.jpg *.jpeg *.webp *.bmp *.bin);;All Files (*)",
        )
        if not path:
            return False
        remember_dialog_dir(path, "media")
        if swap_master_canvas_visual(self.project, gid, path, push_undo=True):
            tv = self.parent()
            if tv is not None and hasattr(tv, "refresh_tracks"):
                tv.refresh_tracks()
            grp = _find_group_entry(self.project, gid)
            win = self.window()
            if win and hasattr(win, "inspector") and grp:
                win.inspector.set_clip(grp["lead_clip"])
            self.canvas_modified.emit()
            self.update()
            return True
        return False

    def contextMenuEvent(self, event):
        kind, grp, kf = self._hit_test(event.position().x(), event.position().y())
        if grp is None:
            return
        self._select_group_in_timeline(grp)
        gid = grp["gid"]
        t_cur = self.ruler.x_to_time(event.position().x())
        t_ph = float(getattr(self.project, "playhead_time", t_cur))
        win = self.window()
        menu = QMenu(self)

        if kind == "kf" and isinstance(kf, dict):
            self.selected_kf_id = str(kf.get("id"))
            kf_t = round(grp["start_time"] + float(kf.get("rel_t", 0.0)), 3)
            act_jump = menu.addAction(make_ui_icon("target", 13, "#38bdf8"), f"Jump to Keyframe ({kf_t:.2f}s)")
            act_copy_kf = menu.addAction(make_ui_icon("clone", 13, "#38bdf8"), "Copy Keyframe (Ctrl+C)")
            act_paste_kf = None
            if win is not None and isinstance(getattr(win, "_clipboard_canvas_kf", None), dict):
                act_paste_kf = menu.addAction(make_ui_icon("plus", 13, "#c084fc"), "Paste Keyframe at Playhead (Ctrl+V)")
            menu.addSeparator()
            act_del_kf = menu.addAction(make_ui_icon("trash", 13, "#f87171"), "Delete Keyframe (Del)")
            act_clr_kf = menu.addAction(make_ui_icon("trash", 13, "#fb923c"), "Clear All Keyframes")
            chosen = menu.exec(event.globalPos())
            if chosen is act_jump:
                self.playhead_jump_requested.emit(kf_t)
            elif chosen is act_copy_kf and win is not None:
                win.copy_selection()
            elif act_paste_kf is not None and chosen is act_paste_kf and win is not None:
                win.paste_selection()
            elif chosen is act_del_kf:
                delete_canvas_motion_keyframe(self.project, gid, kf_id=str(kf.get("id")), push_undo=True)
                self.selected_kf_id = None
                if win and hasattr(win, "_update_undo_redo_ui"):
                    win._update_undo_redo_ui()
                self.canvas_modified.emit()
                self.update()
            elif chosen is act_clr_kf:
                delete_canvas_motion_keyframe(self.project, gid, kf_id=None, push_undo=True)
                self.selected_kf_id = None
                if win and hasattr(win, "_update_undo_redo_ui"):
                    win._update_undo_redo_ui()
                self.canvas_modified.emit()
                self.update()
            return

        m_fx = menu.addMenu(make_ui_icon("bolt", 13, "#c084fc"), "Motion FX")
        act_fit = m_fx.addAction(make_ui_icon("target", 13, "#38bdf8"), "Stage Fit")
        act_zoom = m_fx.addAction(make_ui_icon("plus", 13, "#a855f7"), "Cinema Zoom")
        act_sweep = m_fx.addAction(make_ui_icon("swap", 13, "#38bdf8"), "Horizon Pan")
        act_spin = m_fx.addAction(make_ui_icon("reset", 13, "#c084fc"), "Vortex 360°")
        act_pulse = m_fx.addAction(make_ui_icon("bolt", 13, "#fbbf24"), "Pulse Zoom")
        m_fx.addSeparator()
        act_reset_fx = m_fx.addAction(make_ui_icon("reset", 13, "#94a3b8"), "Reset Motion")

        m_ctr = menu.addMenu(make_ui_icon("target", 13, "#38bdf8"), "Auto Center")
        act_ctr_vis = m_ctr.addAction(make_ui_icon("grid", 13, "#38bdf8"), "Center Visual")
        act_ctr_rig = m_ctr.addAction(make_ui_icon("target", 13, "#c084fc"), "Center Stage Rig")
        act_ctr_both = m_ctr.addAction(make_ui_icon("bolt", 13, "#fbbf24"), "Center Both")

        menu.addSeparator()
        split_t = t_ph if (grp["start_time"] + 0.05 < t_ph < grp["end_time"] - 0.05) else t_cur
        act_split = menu.addAction(make_ui_icon("scissors", 13, "#38bdf8"), "Split Layer (S)")
        act_split.setEnabled(grp["start_time"] + 0.05 < split_t < grp["end_time"] - 0.05)

        n_beats = sum(
            1 for m in (getattr(self.project, "markers", None) or [])
            if grp["start_time"] + 0.08 < float(m.time_sec) < grp["end_time"] - 0.08
        )
        act_beat_split = menu.addAction(make_ui_icon("bolt", 13, "#fbbf24"), f"Beat Split ({n_beats} Markings)" if n_beats else "Beat Split (Follow Markings)")
        act_beat_split.setEnabled(n_beats > 0)

        trim_t = t_ph if (grp["start_time"] < t_ph < grp["end_time"]) else t_cur
        act_trim_l = menu.addAction(make_ui_icon("trim_l", 13, "#cbd5e1"), "Trim Start (Q)")
        act_trim_l.setEnabled(grp["start_time"] + 0.02 < trim_t < grp["end_time"] - 0.05)
        act_trim_r = menu.addAction(make_ui_icon("trim_r", 13, "#cbd5e1"), "Trim End (W)")
        act_trim_r.setEnabled(grp["start_time"] + 0.05 < trim_t < grp["end_time"] - 0.02)

        menu.addSeparator()
        act_clone = menu.addAction(make_ui_icon("clone", 13, "#38bdf8"), "Clone Layer (Ctrl+D)")
        act_swap = menu.addAction(make_ui_icon("swap", 13, "#a855f7"), "Swap Visual...")
        menu.addSeparator()
        act_del = menu.addAction(make_ui_icon("trash", 13, "#f87171"), "Delete Layer (Del)")

        chosen = menu.exec(event.globalPos())
        if chosen in (act_fit, act_pulse, act_sweep, act_spin, act_zoom, act_reset_fx):
            kmap = {
                act_fit: "auto_fit",
                act_pulse: "beat_pulse",
                act_sweep: "sweep",
                act_spin: "kaleido_spin",
                act_zoom: "slow_zoom",
                act_reset_fx: "clear",
            }
            apply_wow_motion_preset(self.project, gid, kmap[chosen])
            if win and hasattr(win, "inspector"):
                win.inspector.set_clip(grp["lead_clip"])
            self.canvas_modified.emit()
            self.update()
        elif chosen is act_ctr_vis:
            self.project.push_undo_state()
            apply_live_canvas_pan_zoom_rot(self.project, gid, t_ph, scale_x=100, scale_y=100, offset_x=0, offset_y=0, rotation=0)
            self.canvas_modified.emit()
        elif chosen is act_ctr_rig:
            if center_stage_rig_at_playhead(self.project, t_ph, push_undo=True):
                if win and hasattr(win, "_on_inline_canvas_blocking_edited"):
                    win._on_inline_canvas_blocking_edited()
        elif chosen is act_ctr_both:
            self.project.push_undo_state()
            apply_live_canvas_pan_zoom_rot(self.project, gid, t_ph, scale_x=100, scale_y=100, offset_x=0, offset_y=0, rotation=0)
            center_stage_rig_at_playhead(self.project, t_ph, push_undo=False)
            if win and hasattr(win, "_on_inline_canvas_blocking_edited"):
                win._on_inline_canvas_blocking_edited()
            self.canvas_modified.emit()
        elif chosen is act_split:
            self.slice_group_at_time(gid, split_t)
        elif chosen is act_beat_split:
            self.beat_split_group(gid)
        elif chosen is act_trim_l:
            self.crop_group_left_at_time(gid, trim_t)
        elif chosen is act_trim_r:
            self.crop_group_right_at_time(gid, trim_t)
        elif chosen is act_clone:
            cloned = clone_master_canvas_group(self.project, gid, target_start=grp["end_time"], push_undo=True)
            if cloned is not None:
                self._select_group_in_timeline(cloned)
                tv = self.parent()
                if tv is not None and hasattr(tv, "refresh_tracks"):
                    tv.refresh_tracks()
                self.canvas_modified.emit()
                self.update()
        elif chosen is act_swap:
            self._prompt_swap_visual_for_group(gid)
        elif chosen is act_del:
            self.delete_group(gid)

    def keyPressEvent(self, event):
        mods = event.modifiers()
        is_ctrl = bool(mods & Qt.KeyboardModifier.ControlModifier)
        is_shift = bool(mods & Qt.KeyboardModifier.ShiftModifier)
        k = event.key()
        t_ph = float(getattr(self.project, "playhead_time", 0.0))
        win = self.window()
        if not is_ctrl:
            if k in (Qt.Key.Key_Delete, Qt.Key.Key_Backspace) and (self.selected_gid or self.selected_gids):
                if self.selected_kf_id and self.selected_gid:
                    delete_canvas_motion_keyframe(self.project, self.selected_gid, kf_id=self.selected_kf_id, push_undo=True)
                    self.selected_kf_id = None
                    if win and hasattr(win, "_update_undo_redo_ui"):
                        win._update_undo_redo_ui()
                    self.canvas_modified.emit()
                    self.update()
                else:
                    del_ids = list(self.selected_gids) if self.selected_gids else ([self.selected_gid] if self.selected_gid else [])
                    if del_ids:
                        self.project.push_undo_state()
                        for d_gid in del_ids:
                            self.delete_group(d_gid, push_undo=False)
                        self.selected_gids.clear()
                        if win and hasattr(win, "_update_undo_redo_ui"):
                            win._update_undo_redo_ui()
                event.accept()
                return
            elif k == Qt.Key.Key_S and self.selected_gid:
                if self.slice_group_at_time(self.selected_gid, t_ph):
                    event.accept()
                    return
            elif k == Qt.Key.Key_W and self.selected_gid:
                if self.crop_group_right_at_time(self.selected_gid, t_ph):
                    event.accept()
                    return
            elif k == Qt.Key.Key_Q and self.selected_gid:
                if self.crop_group_left_at_time(self.selected_gid, t_ph):
                    event.accept()
                    return
        elif k == Qt.Key.Key_A and win and hasattr(win, "select_all"):
            win.select_all()
            event.accept()
            return
        elif k == Qt.Key.Key_C and win and hasattr(win, "copy_selection"):
            win.copy_selection()
            event.accept()
            return
        elif k == Qt.Key.Key_V and win and hasattr(win, "paste_selection"):
            win.paste_selection()
            event.accept()
            return
        elif k == Qt.Key.Key_Z and win:
            if is_shift and hasattr(win, "redo"):
                win.redo()
            elif hasattr(win, "undo"):
                win.undo()
            event.accept()
            return
        elif k == Qt.Key.Key_Y and win and hasattr(win, "redo"):
            win.redo()
            event.accept()
            return
        elif k == Qt.Key.Key_D and self.selected_gid:
            grp = _find_group_entry(self.project, self.selected_gid)
            if grp is not None:
                cloned = clone_master_canvas_group(self.project, self.selected_gid, target_start=grp["end_time"], push_undo=True)
                if cloned is not None:
                    self._select_group_in_timeline(cloned)
                    tv = self.parent()
                    if tv is not None and hasattr(tv, "refresh_tracks"):
                        tv.refresh_tracks()
                    self.canvas_modified.emit()
                    self.update()
                event.accept()
                return
        super().keyPressEvent(event)


# =========================================================================
# KONSEP B: INLINE SPLIT 2D CANVAS MAPPER + LIVE 3D STAGE VIEWPORT
# =========================================================================

class InlineCanvasStagePanel(QFrame):
    """Unified Split Viewport inside MainWindow Stage: Left = Interactive 2D Canvas Mapper, Right = Live 3D Stage."""

    canvas_edited = Signal()
    blocking_edited = Signal()
    add_blocking_preset_requested = Signal(str)
    save_blocking_preset_requested = Signal()
    playhead_jump_requested = Signal(float)
    canvas_group_tab_changed = Signal(str)
    group_filter_changed = Signal(str)

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setObjectName("inlineCanvasStagePanel")
        self.setStyleSheet("QFrame#inlineCanvasStagePanel { background-color: #060a14; border: none; }")
        self._project_ref = None
        self._active_gid: Optional[str] = None
        self.active_canvas_group: str = "umbrella"
        self.active_stage_filter: str = "all"
        self._previewing_library_asset: bool = False
        self._last_src_key: Optional[tuple] = None
        self._last_src_rgb: Optional[np.ndarray] = None
        self._last_3d_pos_sig: Optional[tuple] = None
        self._last_mapper_sig: Optional[tuple] = None
        try:
            _bd_init = max(0, min(85, int(QSettings("Mixtrix", "Composer").value("canvas/backdrop_opacity_pct", 30))))
        except Exception:
            _bd_init = 30
        self._backdrop_opacity: float = float(_bd_init) / 100.0

        self.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Ignored)

        lay = QVBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(0)

        self.split_view = QSplitter(Qt.Orientation.Horizontal, self)
        self.split_view.setHandleWidth(4)
        self.split_view.setStyleSheet("QSplitter::handle { background-color: #1c2946; } QSplitter::handle:hover { background-color: #38bdf8; }")

        # Left Pane: 2D Canvas Mapper + Clean Non-Overlapping Quick Toolbar above Mapper
        self.left_mapper_card = QFrame(self.split_view)
        self.left_mapper_card.setObjectName("inlineMapperCard")
        self.left_mapper_card.setStyleSheet("QFrame#inlineMapperCard { background-color: #070c18; border: none; }")
        lm_lay = QVBoxLayout(self.left_mapper_card)
        lm_lay.setContentsMargins(4, 44, 4, 4)
        lm_lay.setSpacing(4)

        self.mini_bar = QFrame(self.left_mapper_card)
        self.mini_bar.setObjectName("inlineCanvasMiniBar")
        self.mini_bar.setFixedHeight(54)
        self.mini_bar.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Fixed)
        self.mini_bar.setStyleSheet("""
            QFrame#inlineCanvasMiniBar {
                background-color: #0b1222;
                border: 1px solid rgba(56, 189, 248, 0.35);
                border-radius: 8px;
            }
            QPushButton {
                background: transparent; color: #cbd7ec; border: 1px solid transparent;
                border-radius: 6px; padding: 2px 6px; font-size: 9.2px; font-weight: 700;
            }
            QPushButton:hover { background-color: rgba(56, 189, 248, 0.16); color: #ffffff; border-color: #38bdf8; }
            QPushButton:checked { background-color: rgba(124, 77, 255, 0.32); color: #ffffff; border-color: #a855f7; }
            QSlider::groove:horizontal {
                background: #182542; height: 4px; border-radius: 2px;
            }
            QSlider::sub-page:horizontal {
                background: qlineargradient(x1:0,y1:0,x2:1,y2:0, stop:0 #06b6d4, stop:1 #a855f7); border-radius: 2px;
            }
            QSlider::handle:horizontal {
                background: #38bdf8; border: 1px solid #ffffff; width: 10px; height: 10px;
                margin: -3px 0; border-radius: 5px;
            }
        """)
        mb_vbox = QVBoxLayout(self.mini_bar)
        mb_vbox.setContentsMargins(5, 3, 5, 3)
        mb_vbox.setSpacing(2)

        mb_lay = QHBoxLayout()
        mb_lay.setContentsMargins(0, 0, 0, 0)
        mb_lay.setSpacing(3)

        self.btn_grp_canvas_dd = QPushButton("Payung", self.mini_bar)
        self.btn_grp_canvas_dd.setCheckable(True)
        self.btn_grp_canvas_dd.setChecked(True)
        self.btn_grp_canvas_dd.setToolTip("Pilih grup Canvas Mapper (Payung / Kostum LED)")
        self.btn_grp_canvas_dd.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btn_grp_canvas_dd.setStyleSheet("""
            QPushButton { padding: 2px 11px 2px 6px; }
            QPushButton::menu-indicator { subcontrol-origin: padding; subcontrol-position: right center; right: 2px; width: 6px; }
        """)
        menu_c_grp = QMenu(self.btn_grp_canvas_dd)
        self.act_canvas_grp_umb = menu_c_grp.addAction("Payung LED")
        self.act_canvas_grp_umb.setCheckable(True)
        self.act_canvas_grp_umb.setChecked(True)
        self.act_canvas_grp_umb.triggered.connect(lambda: self.set_active_canvas_group("umbrella", emit_signal=True))
        self.act_canvas_grp_cost = menu_c_grp.addAction("Kostum LED")
        self.act_canvas_grp_cost.setCheckable(True)
        self.act_canvas_grp_cost.triggered.connect(lambda: self.set_active_canvas_group("costume", emit_signal=True))
        self.btn_grp_canvas_dd.setMenu(menu_c_grp)
        mb_lay.addWidget(self.btn_grp_canvas_dd)

        self.btn_canvas_all = QPushButton("All", self.mini_bar)
        self.btn_canvas_all.setCheckable(True)
        self.btn_canvas_all.setChecked(False)
        self.btn_canvas_all.setToolTip("Canvas Semua Device sekaligus (Payung + Kostum LED)")
        self.btn_canvas_all.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btn_canvas_all.clicked.connect(lambda: self.set_active_canvas_group("all", emit_signal=True))
        mb_lay.addWidget(self.btn_canvas_all)

        self.btn_fit = QPushButton("Fit", self.mini_bar)
        self.btn_fit.setIcon(make_ui_icon("target", 12, "#38bdf8"))
        self.btn_fit.setIconSize(QSize(12, 12))
        self.btn_fit.setToolTip("Stage Fit — Paskan skala media ke seluruh unit")
        self.btn_fit.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btn_fit.clicked.connect(self._on_quick_auto_fit)
        mb_lay.addWidget(self.btn_fit)

        self.btn_auto_center = QPushButton("Ctr", self.mini_bar)
        self.btn_auto_center.setIcon(make_ui_icon("target", 12, "#7dd3fc"))
        self.btn_auto_center.setIconSize(QSize(12, 12))
        self.btn_auto_center.setToolTip("Center — Tengahkan Visual Media atau Formasi Stage Rig secara otomatis")
        self.btn_auto_center.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btn_auto_center.setStyleSheet("""
            QPushButton { padding: 2px 10px 2px 4px; }
            QPushButton::menu-indicator { subcontrol-origin: padding; subcontrol-position: right center; right: 2px; width: 6px; }
        """)
        menu_c2d = QMenu(self.btn_auto_center)
        act_c_vis = menu_c2d.addAction(make_ui_icon("grid", 12, "#38bdf8"), "Center Visual (Reset Pan/Zoom)")
        act_c_vis.triggered.connect(lambda: self._on_auto_center_action("visual"))
        act_c_rig = menu_c2d.addAction(make_ui_icon("target", 12, "#c084fc"), "Center Stage Rig (X=0, Y=0)")
        act_c_rig.triggered.connect(lambda: self._on_auto_center_action("rig"))
        act_c_both = menu_c2d.addAction(make_ui_icon("bolt", 12, "#fbbf24"), "Center Both")
        act_c_both.triggered.connect(lambda: self._on_auto_center_action("both"))
        self.btn_auto_center.setMenu(menu_c2d)
        mb_lay.addWidget(self.btn_auto_center)

        self.btn_magnet = QPushButton("", self.mini_bar)
        self.btn_magnet.setIcon(make_ui_icon("magnet", 12, "#cbd5e1"))
        self.btn_magnet.setIconSize(QSize(12, 12))
        self.btn_magnet.setFixedSize(22, 22)
        self.btn_magnet.setCheckable(True)
        self.btn_magnet.setChecked(True)
        self.btn_magnet.setToolTip("Snap — Magnetic Stage Alignment")
        self.btn_magnet.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btn_magnet.toggled.connect(lambda c: setattr(self.mapper, "magnet_enabled", bool(c)))
        mb_lay.addWidget(self.btn_magnet)

        self.btn_grid = QPushButton("", self.mini_bar)
        self.btn_grid.setIcon(make_ui_icon("grid", 12, "#93c5fd"))
        self.btn_grid.setIconSize(QSize(12, 12))
        self.btn_grid.setFixedSize(22, 22)
        self.btn_grid.setCheckable(True)
        self.btn_grid.setChecked(True)
        self.btn_grid.setToolTip("Grid — Tampilkan Grid Panggung (Center + Kiri/Kanan/Atas/Bawah)")
        self.btn_grid.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btn_grid.toggled.connect(self._on_toggle_grid)
        mb_lay.addWidget(self.btn_grid)

        self.btn_mirror = QPushButton("", self.mini_bar)
        self.btn_mirror.setIcon(make_ui_icon("mirror", 12, "#cbd5e1"))
        self.btn_mirror.setIconSize(QSize(12, 12))
        self.btn_mirror.setFixedSize(22, 22)
        self.btn_mirror.setCheckable(True)
        self.btn_mirror.setToolTip("Mirror — Balik Horizontal Visual Canvas")
        self.btn_mirror.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btn_mirror.toggled.connect(self._on_quick_mirror)
        mb_lay.addWidget(self.btn_mirror)

        self.btn_lock_rig = QPushButton("Rig", self.mini_bar)
        self.btn_lock_rig.setIcon(make_ui_icon("lock", 11, "#fbbf24"))
        self.btn_lock_rig.setIconSize(QSize(11, 11))
        self.btn_lock_rig.setCheckable(True)
        self.btn_lock_rig.setChecked(True)
        self.btn_lock_rig.setToolTip("Lock Rig — Kunci posisi unit Payung/Kostum agar fokus edit Media (Tahan Shift+Drag jika ingin menggeser unit)")
        self.btn_lock_rig.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btn_lock_rig.setStyleSheet("""
            QPushButton { padding: 2px 6px; color: #cbd5e1; border-radius: 6px; font-size: 9px; font-weight: 700; }
            QPushButton:checked { background-color: rgba(245, 158, 11, 0.20); color: #fde68a; border: 1px solid rgba(251, 191, 36, 0.55); }
            QPushButton:hover { border-color: #38bdf8; color: #ffffff; }
        """)
        self.btn_lock_rig.toggled.connect(self._on_toggle_lock_rig)
        mb_lay.addWidget(self.btn_lock_rig)

        mb_lay.addStretch()
        mb_vbox.addLayout(mb_lay)

        row_div = QFrame(self.mini_bar)
        row_div.setFixedHeight(1)
        row_div.setStyleSheet("background-color: rgba(56, 189, 248, 0.14); border: none;")
        mb_vbox.addWidget(row_div)

        # Row 2: Keyframe Transport + Viewport Camera Zoom & Backdrop Dimmer (balanced width, zero clip)
        mb_row2 = QHBoxLayout()
        mb_row2.setContentsMargins(2, 0, 2, 0)
        mb_row2.setSpacing(4)

        self.btn_prev_kf = QPushButton("", self.mini_bar)
        self.btn_prev_kf.setIcon(make_ui_icon("chevron_left", 11, "#cbd5e1"))
        self.btn_prev_kf.setIconSize(QSize(11, 11))
        self.btn_prev_kf.setFixedWidth(20)
        self.btn_prev_kf.setToolTip("Lompat ke Keyframe sebelumnya")
        self.btn_prev_kf.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btn_prev_kf.clicked.connect(lambda: self._on_jump_kf(-1))
        mb_row2.addWidget(self.btn_prev_kf)

        self.btn_lock_kf = QPushButton("+ KF", self.mini_bar)
        self.btn_lock_kf.setIcon(make_ui_icon("diamond_kf", 11, "#e879f9"))
        self.btn_lock_kf.setIconSize(QSize(11, 11))
        self.btn_lock_kf.setToolTip("Lock Current Canvas Transform as Keyframe at Playhead")
        self.btn_lock_kf.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btn_lock_kf.clicked.connect(self._on_quick_lock_kf)
        mb_row2.addWidget(self.btn_lock_kf)

        self.btn_del_kf = QPushButton("", self.mini_bar)
        self.btn_del_kf.setIcon(make_ui_icon("trash", 11, "#f87171"))
        self.btn_del_kf.setIconSize(QSize(11, 11))
        self.btn_del_kf.setFixedWidth(22)
        self.btn_del_kf.setToolTip("Hapus Keyframe Canvas yang dipilih atau pada Playhead (Del)")
        self.btn_del_kf.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btn_del_kf.clicked.connect(self._on_quick_del_kf)
        mb_row2.addWidget(self.btn_del_kf)

        self.btn_next_kf = QPushButton("", self.mini_bar)
        self.btn_next_kf.setIcon(make_ui_icon("chevron_right", 11, "#cbd5e1"))
        self.btn_next_kf.setIconSize(QSize(11, 11))
        self.btn_next_kf.setFixedWidth(20)
        self.btn_next_kf.setToolTip("Lompat ke Keyframe berikutnya")
        self.btn_next_kf.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btn_next_kf.clicked.connect(lambda: self._on_jump_kf(1))
        mb_row2.addWidget(self.btn_next_kf)

        mb_row2.addStretch()

        self.lbl_view_zoom_icon = QLabel("", self.mini_bar)
        self.lbl_view_zoom_icon.setPixmap(make_vector_pixmap("zoom_in", 12, "#38bdf8"))
        self.lbl_view_zoom_icon.setStyleSheet("background: transparent; border: none;")
        self.lbl_view_zoom_icon.setToolTip("Canvas Preview Zoom (Ctrl + Scroll untuk Zoom, Klik Tengah / Space+Drag untuk Pan)")
        mb_row2.addWidget(self.lbl_view_zoom_icon)

        self.slider_view_zoom = QSlider(Qt.Orientation.Horizontal, self.mini_bar)
        self.slider_view_zoom.setRange(50, 400)
        self.slider_view_zoom.setFixedWidth(74)
        self.slider_view_zoom.setValue(100)
        self.slider_view_zoom.setToolTip("Preview Viewport Zoom: 100% (Ctrl + Scroll / Klik Tengah untuk Pan)")
        self.slider_view_zoom.valueChanged.connect(self._on_view_zoom_slider_changed)
        mb_row2.addWidget(self.slider_view_zoom)

        self.btn_view_zoom_pct = QPushButton("100%", self.mini_bar)
        self.btn_view_zoom_pct.setFixedWidth(38)
        self.btn_view_zoom_pct.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btn_view_zoom_pct.setToolTip("Klik untuk Reset Zoom & Pan tampilan Canvas ke 100%")
        self.btn_view_zoom_pct.setStyleSheet("""
            QPushButton {
                background-color: rgba(15, 23, 42, 200); color: #7dd3fc;
                border: 1px solid rgba(56, 189, 248, 0.35); border-radius: 5px;
                padding: 1px 4px; font-size: 9px; font-weight: 700;
            }
            QPushButton:hover { background-color: rgba(56, 189, 248, 0.22); color: #ffffff; border-color: #38bdf8; }
        """)
        self.btn_view_zoom_pct.clicked.connect(self._on_reset_view_zoom_clicked)
        mb_row2.addWidget(self.btn_view_zoom_pct)

        sep_v = QFrame(self.mini_bar)
        sep_v.setFixedSize(1, 14)
        sep_v.setStyleSheet("background-color: rgba(100, 116, 139, 0.45); border: none;")
        mb_row2.addWidget(sep_v)

        self.lbl_backdrop_icon = QLabel("", self.mini_bar)
        self.lbl_backdrop_icon.setPixmap(make_vector_pixmap("sun", 12, "#fbbf24"))
        self.lbl_backdrop_icon.setStyleSheet("background: transparent; border: none;")
        self.lbl_backdrop_icon.setToolTip("Backdrop Dimmer — Terang/Redupkan latar video/gambar di preview Canvas")
        mb_row2.addWidget(self.lbl_backdrop_icon)

        self.slider_backdrop = QSlider(Qt.Orientation.Horizontal, self.mini_bar)
        self.slider_backdrop.setRange(0, 85)
        self.slider_backdrop.setFixedWidth(52)
        self.slider_backdrop.setValue(_bd_init)
        self.slider_backdrop.setToolTip(f"Backdrop Dimmer: {_bd_init}% (tidak memengaruhi output LED)")
        self.slider_backdrop.valueChanged.connect(self._on_backdrop_slider_changed)
        mb_row2.addWidget(self.slider_backdrop)

        mb_vbox.addLayout(mb_row2)
        lm_lay.addWidget(self.mini_bar)

        from .v34_dialogs import _CanvasMapPreviewWidget
        self.mapper = _CanvasMapPreviewWidget(["Payung 1"], self.left_mapper_card)
        self.mapper.setMinimumSize(200, 150)
        self.mapper.fixed_aspect = 604.0 / 324.0
        self.mapper.bg_peek_opacity = self._backdrop_opacity
        self.mapper.can_drag_devices = True
        self.mapper.rig_locked = True
        self.mapper.on_drag_started = self._on_mapper_drag_started
        self.mapper.on_positions_dragged = self._on_mapper_positions_dragged
        self.mapper.on_media_pan_zoom = self._on_mapper_media_pan_zoom
        self.mapper.on_media_scale_set = self._on_mapper_media_scale_set
        self.mapper.on_media_offset_set = self._on_mapper_media_offset_set
        self.mapper.on_media_rotation_set = self._on_mapper_media_rotation_set
        self.mapper.on_view_zoom_changed = self._on_mapper_view_zoom_changed
        self.mapper.on_ghost_group_clicked = self._on_mapper_ghost_clicked
        lm_lay.addWidget(self.mapper, 1)

        # Right Pane: Live 3D Stage + Quick Blocking Preset Toolbar
        self.right_3d_card = QFrame(self.split_view)
        self.right_3d_card.setObjectName("inlineLive3DCard")
        self.right_3d_card.setStyleSheet("QFrame#inlineLive3DCard { background-color: #060913; border: none; }")
        r3_lay = QVBoxLayout(self.right_3d_card)
        r3_lay.setContentsMargins(4, 44, 4, 4)
        r3_lay.setSpacing(4)

        self.mini_3d_bar = QFrame(self.right_3d_card)
        self.mini_3d_bar.setObjectName("inline3DMiniBar")
        self.mini_3d_bar.setFixedHeight(28)
        self.mini_3d_bar.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Fixed)
        self.mini_3d_bar.setStyleSheet("""
            QFrame#inline3DMiniBar {
                background-color: #0b1222;
                border: 1px solid rgba(56, 189, 248, 0.35);
                border-radius: 8px;
            }
            QPushButton {
                background: transparent; color: #cbd7ec; border: 1px solid transparent;
                border-radius: 6px; padding: 2px 5px; font-size: 9.2px; font-weight: 700;
            }
            QPushButton:hover { background-color: rgba(56, 189, 248, 0.16); color: #ffffff; border-color: #38bdf8; }
            QPushButton:checked { background-color: rgba(124, 77, 255, 0.32); color: #ffffff; border-color: #a855f7; }
        """)
        m3_lay = QHBoxLayout(self.mini_3d_bar)
        m3_lay.setContentsMargins(4, 2, 4, 2)
        m3_lay.setSpacing(3)

        self.btn_add_blocking_3d = QPushButton("+ Blocking", self.mini_3d_bar)
        self.btn_add_blocking_3d.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btn_add_blocking_3d.setToolTip("Tambah atau ganti formasi Stage Blocking dari Preset Bawaan maupun Custom Preset")
        self.btn_add_blocking_3d.setStyleSheet("""
            QPushButton {
                background: qlineargradient(x1:0, y1:0, x2:1, y2:0, stop:0 #5b3fd6, stop:1 #9b30ff);
                color: #ffffff; border: 1px solid #ffd740; border-radius: 6px;
                padding: 2px 16px 2px 7px; font-size: 9.2px; font-weight: 800;
            }
            QPushButton::menu-indicator {
                subcontrol-origin: padding; subcontrol-position: right center; right: 4px; width: 7px;
            }
            QPushButton:hover { border-color: #ffffff; }
        """)
        self.menu_blocking_3d = QMenu(self)
        self.menu_blocking_3d.aboutToShow.connect(self._rebuild_blocking_3d_menu)
        self._rebuild_blocking_3d_menu()
        self.btn_add_blocking_3d.setMenu(self.menu_blocking_3d)
        m3_lay.addWidget(self.btn_add_blocking_3d)

        self.btn_save_blocking_3d = QPushButton("Save", self.mini_3d_bar)
        self.btn_save_blocking_3d.setIcon(make_ui_icon("star", 12, "#fbbf24"))
        self.btn_save_blocking_3d.setIconSize(QSize(12, 12))
        self.btn_save_blocking_3d.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btn_save_blocking_3d.setToolTip("Simpan formasi Blocking 3D saat ini ke daftar Preset")
        self.btn_save_blocking_3d.clicked.connect(self.save_blocking_preset_requested.emit)
        m3_lay.addWidget(self.btn_save_blocking_3d)

        self.btn_3d_labels = QPushButton("Labels", self.mini_3d_bar)
        self.btn_3d_labels.setCheckable(True)
        self.btn_3d_labels.setChecked(False)
        self.btn_3d_labels.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btn_3d_labels.setToolTip("Tampilkan / sembunyikan nama unit di preview 3D")
        self.btn_3d_labels.toggled.connect(self._on_toggle_live_3d_labels)
        m3_lay.addWidget(self.btn_3d_labels)

        self.btn_3d_flt_all = QPushButton("All", self.mini_3d_bar)
        self.btn_3d_flt_all.setCheckable(True)
        self.btn_3d_flt_all.setChecked(True)
        self.btn_3d_flt_all.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btn_3d_flt_all.setToolTip("Edit & tampilkan semua device di panggung")
        self.btn_3d_flt_all.clicked.connect(lambda: self.set_stage_group_filter("all", emit_signal=True))
        m3_lay.addWidget(self.btn_3d_flt_all)

        self.btn_3d_flt_dropdown = QPushButton("Grup", self.mini_3d_bar)
        self.btn_3d_flt_dropdown.setCheckable(True)
        self.btn_3d_flt_dropdown.setChecked(False)
        self.btn_3d_flt_dropdown.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btn_3d_flt_dropdown.setToolTip("Pilih fokus grup spesifik (Payung / Kostum) pada Live 3D")
        self.btn_3d_flt_dropdown.setStyleSheet("""
            QPushButton { padding: 2px 12px 2px 6px; }
            QPushButton::menu-indicator { subcontrol-origin: padding; subcontrol-position: right center; right: 2px; width: 6px; }
        """)
        menu_3d_flt = QMenu(self.btn_3d_flt_dropdown)
        self.act_3d_flt_umb = menu_3d_flt.addAction("Payung LED")
        self.act_3d_flt_umb.setCheckable(True)
        self.act_3d_flt_umb.triggered.connect(lambda: self.set_stage_group_filter("umbrella", emit_signal=True))
        self.act_3d_flt_cost = menu_3d_flt.addAction("Kostum LED")
        self.act_3d_flt_cost.setCheckable(True)
        self.act_3d_flt_cost.triggered.connect(lambda: self.set_stage_group_filter("costume", emit_signal=True))
        self.btn_3d_flt_dropdown.setMenu(menu_3d_flt)
        m3_lay.addWidget(self.btn_3d_flt_dropdown)

        m3_lay.addStretch()

        self.btn_auto_center_3d = QPushButton("Center", self.mini_3d_bar)
        self.btn_auto_center_3d.setIcon(make_ui_icon("target", 12, "#93c5fd"))
        self.btn_auto_center_3d.setIconSize(QSize(12, 12))
        self.btn_auto_center_3d.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btn_auto_center_3d.setToolTip("Fokus kamera 3D ke formasi aktif atau tengahkan Stage Rig (X=0, Y=0)")
        self.btn_auto_center_3d.setStyleSheet("""
            QPushButton {
                background-color: rgba(15, 23, 42, 220); color: #93c5fd;
                border: 1px solid #26395e; border-radius: 6px; padding: 2px 13px 2px 8px;
                font-size: 9.5px; font-weight: 700;
            }
            QPushButton::menu-indicator { subcontrol-origin: padding; subcontrol-position: right center; right: 3px; width: 6px; }
            QPushButton:hover { border-color: #38bdf8; color: #ffffff; }
        """)
        menu_3d_ctr = QMenu(self.btn_auto_center_3d)
        act_fcam = menu_3d_ctr.addAction(make_ui_icon("camera", 12, "#38bdf8"), "Focus 3D Camera")
        act_fcam.triggered.connect(lambda: (setattr(self.live_3d, "_user_orbited_cam", False), self.live_3d.auto_frame_front_stack()))
        act_frig = menu_3d_ctr.addAction(make_ui_icon("target", 12, "#c084fc"), "Center Stage Rig (X=0, Y=0)")
        act_frig.triggered.connect(lambda: self._on_auto_center_action("rig"))
        act_fres = menu_3d_ctr.addAction(make_ui_icon("reset", 12, "#cbd5e1"), "Reset Front View")
        act_fres.triggered.connect(self._reset_live_3d_cam)
        self.btn_auto_center_3d.setMenu(menu_3d_ctr)
        self.btn_reset_3d_cam = self.btn_auto_center_3d
        m3_lay.addWidget(self.btn_auto_center_3d)
        r3_lay.addWidget(self.mini_3d_bar)

        from .stage_3d_view import Stage3DCanvas
        self.live_3d = Stage3DCanvas(self.right_3d_card)
        self.live_3d.show_labels = False
        self.live_3d.show_hud_hint = False
        self.live_3d.set_camera_preset("front")
        self.live_3d.device_drag_started.connect(self._on_mapper_drag_started)
        self.live_3d.device_position_edited.connect(self._on_live_3d_pos_edited)
        self.live_3d.multi_positions_edited.connect(self._on_live_3d_multi_edited)
        r3_lay.addWidget(self.live_3d, 1)

        self.split_view.addWidget(self.left_mapper_card)
        self.split_view.addWidget(self.right_3d_card)
        self.split_view.setSizes([520, 520])
        lay.addWidget(self.split_view, 1)

    def _rebuild_blocking_3d_menu(self):
        from .stage_3d_view import populate_blocking_presets_menu
        from ..core.blocking import CustomBlockingPresetManager
        populate_blocking_presets_menu(
            self.menu_blocking_3d,
            self,
            on_apply_key=self.add_blocking_preset_requested.emit,
            on_save_clicked=self.save_blocking_preset_requested.emit,
            on_delete_id=CustomBlockingPresetManager.delete_preset,
        )

    def _on_toggle_grid(self, checked: bool):
        self.mapper.show_grid = bool(checked)
        self.mapper.update()

    def _on_toggle_lock_rig(self, checked: bool):
        self.mapper.rig_locked = bool(checked)
        self.btn_lock_rig.setIcon(make_ui_icon("lock" if checked else "unlock", 11, "#fbbf24" if checked else "#7dd3fc"))
        self.mapper._ov_cache_key = None
        self.mapper.update()

    def _on_view_zoom_slider_changed(self, pct: int):
        val = max(50, min(400, int(pct)))
        self.btn_view_zoom_pct.setText(f"{val}%")
        self.slider_view_zoom.setToolTip(f"Preview Viewport Zoom: {val}% (Ctrl + Scroll / Klik Tengah untuk Pan)")
        self.mapper.set_view_zoom(float(val) / 100.0, anchor_pt=None, emit_cb=False)

    def _on_mapper_view_zoom_changed(self, pct: int):
        val = max(50, min(400, int(pct)))
        self.slider_view_zoom.blockSignals(True)
        self.slider_view_zoom.setValue(val)
        self.slider_view_zoom.blockSignals(False)
        self.btn_view_zoom_pct.setText(f"{val}%")
        self.slider_view_zoom.setToolTip(f"Preview Viewport Zoom: {val}% (Ctrl + Scroll / Klik Tengah untuk Pan)")

    def _on_reset_view_zoom_clicked(self):
        self.mapper.reset_view_camera(emit_cb=True)

    def _on_mapper_media_rotation_set(self, rot_deg: int):
        proj = self._project_ref
        if proj is None or not self._active_gid:
            if self._previewing_library_asset:
                self.mapper.rotation_deg = float(max(-180, min(180, int(rot_deg))))
                self.mapper._xform_cache_key = None
                self.canvas_edited.emit()
            return
        apply_live_canvas_pan_zoom_rot(
            proj, self._active_gid, proj.playhead_time,
            rotation=max(-180, min(180, int(rot_deg))),
        )
        win = self.window()
        if win and hasattr(win, "inspector") and hasattr(win.inspector, "slider_canvas_rot"):
            win.inspector.slider_canvas_rot.blockSignals(True)
            win.inspector.slider_canvas_rot.setValue(int(rot_deg))
            if hasattr(win.inspector, "lbl_canvas_rot"):
                win.inspector.lbl_canvas_rot.setText(f"{int(rot_deg)}°")
            win.inspector.slider_canvas_rot.blockSignals(False)
        self.canvas_edited.emit()

    @staticmethod
    def _compact_blocking_dur_at(forms: list, t_now: float, default_dur: float = 2.0) -> float:
        next_f = next((f for f in forms if f.start_time > t_now + 0.05), None)
        if next_f is not None:
            return min(default_dur, max(0.5, round(next_f.start_time - t_now - 0.05, 2)))
        return default_dur

    def _on_toggle_live_3d_labels(self, checked: bool):
        self.live_3d.show_labels = bool(checked)
        self.live_3d.update()

    def _on_live_3d_pos_edited(self, track_id: str, x: float, y: float, z: float):
        self._on_live_3d_multi_edited({track_id: (x, y, z)})

    def _on_live_3d_multi_edited(self, updates: dict):
        proj = self._project_ref
        if proj is None or not getattr(proj, "tracks", None) or not updates:
            return
        from ..core.blocking import BlockingFormationClip
        from .v34_dialogs import resync_canvas_clips_with_blocking, _DYN_CANVAS_BOUNDS_CACHE
        t_now = float(getattr(proj, "playhead_time", 0.0))
        forms = sorted(getattr(proj, "blocking_formations", None) or [], key=lambda f: f.start_time)
        fm = next((f for f in forms if f.start_time - 0.05 <= t_now <= f.end_time + 0.05), None)
        if fm is None:
            dur_new = self._compact_blocking_dur_at(forms, t_now, default_dur=2.0)
            fm = BlockingFormationClip(name="Canvas Block", start_time=round(t_now, 3), duration=dur_new, transition_dur=0.6, preset="custom")
            proj.blocking_formations.append(fm)
            proj.blocking_formations.sort(key=lambda f: f.start_time)
        for tid, coords in updates.items():
            old_d = fm.get_pos(tid)
            fm.set_pos(
                tid,
                float(coords[0]),
                float(coords[1]),
                float(coords[2]),
                delay=float(old_d.get("delay", 0.0)),
                facing=str(old_d.get("facing", "front")),
            )
        proj._blocking_rev = getattr(proj, "_blocking_rev", 0) + 1
        _DYN_CANVAS_BOUNDS_CACHE.clear()
        resync_canvas_clips_with_blocking(proj)
        proj.is_modified = True
        self.blocking_edited.emit()

    def _reposition_overlays(self):
        return

    def resizeEvent(self, event):
        super().resizeEvent(event)
        self._reposition_overlays()

    def _reset_live_3d_cam(self):
        setattr(self.live_3d, "_user_orbited_cam", False)
        self.live_3d.set_camera_preset("front")

    def set_split_3d_enabled(self, enabled: bool):
        self.right_3d_card.setVisible(bool(enabled))
        w = max(200, self.width())
        self.split_view.setSizes([w // 2, w - w // 2] if enabled else [w, 0])
        QTimer.singleShot(0, self._reposition_overlays)

    def _on_mapper_drag_started(self):
        if self._project_ref is not None:
            self._project_ref.push_undo_state()
            win = self.window()
            if win and hasattr(win, "_update_undo_redo_ui"):
                win._update_undo_redo_ui()

    def sync_available_device_groups(self, project) -> None:
        """Shows Payung / Kostum / All Master Canvas options strictly matching device types present on timeline."""
        avail = get_available_master_canvas_lanes(project)
        has_umb = ("umbrella" in avail)
        has_cost = ("costume" in avail)
        has_both = ("all" in avail)
        if hasattr(self, "act_canvas_grp_umb"):
            self.act_canvas_grp_umb.setVisible(has_umb or (not has_umb and not has_cost))
            self.act_canvas_grp_umb.setEnabled(has_umb)
        if hasattr(self, "act_canvas_grp_cost"):
            self.act_canvas_grp_cost.setVisible(has_cost or (not has_umb and not has_cost))
            self.act_canvas_grp_cost.setEnabled(has_cost)
        if hasattr(self, "btn_canvas_all"):
            self.btn_canvas_all.setVisible(has_both)
        if avail and getattr(self, "active_canvas_group", "umbrella") not in avail:
            self.set_active_canvas_group(avail[0], emit_signal=True)

    def set_active_canvas_group(self, group_key: str, emit_signal: bool = False):
        raw_tg = str(group_key or "umbrella").strip().lower()
        tg = raw_tg if raw_tg in ("all", "costume", "umbrella") else "umbrella"
        self.active_canvas_group = tg
        if hasattr(self, "btn_grp_canvas_dd"):
            self.btn_grp_canvas_dd.setText("Kostum" if tg == "costume" else ("Payung" if tg == "umbrella" else "Device"))
            self.btn_grp_canvas_dd.setChecked(tg != "all")
        if hasattr(self, "btn_canvas_all"):
            self.btn_canvas_all.setChecked(tg == "all")
        if hasattr(self, "act_canvas_grp_umb"):
            self.act_canvas_grp_umb.setChecked(tg == "umbrella")
        if hasattr(self, "act_canvas_grp_cost"):
            self.act_canvas_grp_cost.setChecked(tg == "costume")
        if emit_signal:
            self.canvas_group_tab_changed.emit(tg)

    def set_stage_group_filter(self, group_key: str, emit_signal: bool = False):
        gf = str(group_key or "all").lower()
        if gf not in ("all", "umbrella", "costume"):
            gf = "all"
        self.active_stage_filter = gf
        if hasattr(self, "btn_3d_flt_all"):
            self.btn_3d_flt_all.setChecked(gf == "all")
        if hasattr(self, "btn_3d_flt_dropdown"):
            self.btn_3d_flt_dropdown.setChecked(gf != "all")
            self.btn_3d_flt_dropdown.setText("Payung" if gf == "umbrella" else ("Kostum" if gf == "costume" else "Grup"))
        if hasattr(self, "act_3d_flt_umb"):
            self.act_3d_flt_umb.setChecked(gf == "umbrella")
        if hasattr(self, "act_3d_flt_cost"):
            self.act_3d_flt_cost.setChecked(gf == "costume")
        self.live_3d.set_group_filter(gf)
        if emit_signal:
            self.group_filter_changed.emit(gf)

    def _on_mapper_ghost_clicked(self, group_key: str):
        """Switches 2D Mapper focus directly when user clicks a ghosted other-group zone (Ide 4)."""
        self.set_active_canvas_group(group_key, emit_signal=True)
        proj = self._project_ref
        if proj is not None:
            t_now = float(getattr(proj, "playhead_time", 0.0))
            grp = find_active_canvas_group(proj, t_now, target_group=group_key)
            win = self.window()
            mct = getattr(getattr(win, "timeline_view", None), "master_canvas_track", None) if win else None
            if mct is not None and grp is not None:
                mct._select_group_in_timeline(grp)

    def _get_mapper_group_tracks(self, project, active_grp: Optional[Dict[str, Any]] = None) -> List[Any]:
        tracks = list(getattr(project, "tracks", None) or [])
        if not tracks:
            return []
        if active_grp is not None:
            t_units = (active_grp.get("meta") or {}).get("target_units") or []
            if t_units:
                u_set = set(t_units)
                sub_u = [t for t in tracks if t.id in u_set]
                if sub_u:
                    return sub_u
        if self.active_canvas_group == "all":
            sub = [t for t in tracks if t.device_type in (DeviceType.UMBRELLA, DeviceType.UMBRELLA_V1, DeviceType.COSTUME)]
            return sub or tracks
        if self.active_canvas_group == "costume":
            return [t for t in tracks if t.device_type == DeviceType.COSTUME]
        return [t for t in tracks if is_umbrella_device(t.device_type)]

    def _on_mapper_positions_dragged(self, norm_pts: List[Tuple[float, float]], dragged_idx: int):
        proj = self._project_ref
        if proj is None or not getattr(proj, "tracks", None):
            return
        from ..core.blocking import BlockingFormationClip
        from .v34_dialogs import resync_canvas_clips_with_blocking, compute_canvas_group_bounds, _DYN_CANVAS_BOUNDS_CACHE
        t_now = float(getattr(proj, "playhead_time", 0.0))
        forms = sorted(getattr(proj, "blocking_formations", None) or [], key=lambda f: f.start_time)
        fm = next((f for f in forms if f.start_time - 0.05 <= t_now <= f.end_time + 0.05), None)
        if fm is None:
            dur_new = self._compact_blocking_dur_at(forms, t_now, default_dur=2.0)
            fm = BlockingFormationClip(name="Canvas Block", start_time=round(t_now, 3), duration=dur_new, transition_dur=0.6, preset="custom")
            proj.blocking_formations.append(fm)
            proj.blocking_formations.sort(key=lambda f: f.start_time)

        grp = find_active_canvas_group(proj, t_now, target_group=self.active_canvas_group)
        t_origin = grp["start_time"] if grp else 0.0
        t_end = grp["end_time"] if grp else max(10.0, t_now + 4.0)
        gid = grp["gid"] if grp else "_preview"
        cw_c, ch_c = 604.0, 324.0
        ppm, _bnr, floor_line_ny, _fny = compute_canvas_group_bounds(
            proj, gid, t_origin, t_end, cw_c, ch_c, target_group=self.active_canvas_group
        )
        cx_m = 0.0
        grp_tracks = self._get_mapper_group_tracks(proj)
        for i, trk in enumerate(grp_tracks):
            if i >= len(norm_pts):
                continue
            if 0 <= dragged_idx and i != dragged_idx and trk.id in fm.positions:
                continue
            z_floor_min = 0.85 if trk.device_type == DeviceType.COSTUME else 0.72
            nx, ny = norm_pts[i]
            x_m = round(max(-5.8, min(5.8, cx_m + ((nx - 0.50) * cw_c) / max(1e-4, ppm))), 2)
            v_m = ((ny - floor_line_ny) * ch_c) / max(1e-4, ppm)
            old_y = float(fm.get_pos(trk.id).get("y", 0.0))
            z_m = round(max(z_floor_min, min(7.5, -v_m - old_y * 0.55)), 2)
            fm.set_pos(trk.id, x_m, round(old_y, 2), z_m, delay=0.0, facing="front")
            proj_vv = -(z_m + old_y * 0.55)
            proj_nx = max(0.04, min(0.96, 0.50 + ((x_m - cx_m) * ppm) / cw_c))
            proj_ny = max(0.06, min(0.95, floor_line_ny + (proj_vv * ppm) / ch_c))
            norm_pts[i] = (proj_nx, proj_ny)
            if i < len(self.mapper.norm_positions):
                self.mapper.norm_positions[i] = (proj_nx, proj_ny)
        proj._blocking_rev = getattr(proj, "_blocking_rev", 0) + 1
        _DYN_CANVAS_BOUNDS_CACHE.clear()
        resync_canvas_clips_with_blocking(proj)
        proj.is_modified = True
        self.blocking_edited.emit()

    def _on_mapper_media_pan_zoom(self, dx_pct: float, dy_pct: float, dscale_pct: int, drad_pct: int):
        proj = self._project_ref
        if proj is None or not self._active_gid:
            if self._previewing_library_asset:
                sx_n = max(0.05, min(10.0, float(self.mapper.scale_x) + dscale_pct / 100.0))
                sy_n = max(0.05, min(10.0, float(self.mapper.scale_y) + dscale_pct / 100.0))
                self.mapper.scale_x = sx_n
                self.mapper.scale_y = sy_n
                self.mapper.offset_x = max(-2.0, min(2.0, float(self.mapper.offset_x) + dx_pct / 100.0))
                self.mapper.offset_y = max(-2.0, min(2.0, float(self.mapper.offset_y) + dy_pct / 100.0))
                self.canvas_edited.emit()
            return
        from .v34_dialogs import eval_canvas_media_transform_at
        grp = _find_group_entry(proj, self._active_gid)
        if grp is None:
            return
        now_u = time.perf_counter()
        if now_u - float(getattr(self, "_last_wheel_undo_ts", 0.0)) > 0.65:
            proj.push_undo_state()
            self._last_wheel_undo_ts = now_u
            win_u = self.window()
            if win_u and hasattr(win_u, "_update_undo_redo_ui"):
                win_u._update_undo_redo_ui()
        rel_t = max(0.0, float(proj.playhead_time) - grp["start_time"])
        sx_f, sy_f, ox_f, oy_f, rot_d = eval_canvas_media_transform_at(grp["meta"], rel_t)
        new_sx = max(5, min(1000, int(round(sx_f * 100.0 + dscale_pct))))
        new_sy = max(5, min(1000, int(round(sy_f * 100.0 + dscale_pct))))
        new_ox = max(-200, min(200, int(round(ox_f * 100.0 + dx_pct))))
        new_oy = max(-200, min(200, int(round(oy_f * 100.0 + dy_pct))))
        apply_live_canvas_pan_zoom_rot(
            proj, self._active_gid, proj.playhead_time,
            scale_x=new_sx, scale_y=new_sy, offset_x=new_ox, offset_y=new_oy, rotation=int(round(rot_d)),
        )
        self.canvas_edited.emit()

    def _on_mapper_media_scale_set(self, sx_pct: int, sy_pct: int):
        proj = self._project_ref
        if proj is None or not self._active_gid:
            if self._previewing_library_asset:
                self.mapper.scale_x = max(0.05, min(10.0, float(sx_pct) / 100.0))
                self.mapper.scale_y = max(0.05, min(10.0, float(sy_pct) / 100.0))
                self.canvas_edited.emit()
            return
        apply_live_canvas_pan_zoom_rot(
            proj, self._active_gid, proj.playhead_time,
            scale_x=max(5, min(1000, int(sx_pct))),
            scale_y=max(5, min(1000, int(sy_pct))),
        )
        self.canvas_edited.emit()

    def _on_mapper_media_offset_set(self, ox_pct: int, oy_pct: int):
        proj = self._project_ref
        if proj is None or not self._active_gid:
            if self._previewing_library_asset:
                self.mapper.offset_x = max(-2.0, min(2.0, float(ox_pct) / 100.0))
                self.mapper.offset_y = max(-2.0, min(2.0, float(oy_pct) / 100.0))
                self.canvas_edited.emit()
            return
        apply_live_canvas_pan_zoom_rot(
            proj, self._active_gid, proj.playhead_time,
            offset_x=max(-200, min(200, int(ox_pct))),
            offset_y=max(-200, min(200, int(oy_pct))),
        )
        self.canvas_edited.emit()

    def _on_backdrop_slider_changed(self, val: int):
        v = max(0, min(85, int(val)))
        self._backdrop_opacity = float(v) / 100.0
        self.slider_backdrop.setToolTip(f"Backdrop Dimmer: {v}% (tidak memengaruhi output LED)")
        try:
            QSettings("Mixtrix", "Composer").setValue("canvas/backdrop_opacity_pct", v)
        except Exception:
            pass
        self.mapper.bg_peek_opacity = self._backdrop_opacity
        self.mapper.update()

    def _on_auto_center_action(self, mode: str):
        proj = self._project_ref
        if proj is None:
            return
        tgt_dtype = (
            DeviceType.COSTUME
            if self.active_stage_filter == "costume"
            else (DeviceType.UMBRELLA if self.active_stage_filter == "umbrella" else None)
        )
        if mode in ("visual", "both") and not self._active_gid and self._previewing_library_asset:
            self.reset_library_preview_transform()
            if mode == "both":
                center_stage_rig_at_playhead(proj, proj.playhead_time, push_undo=True, target_device_type=tgt_dtype)
                self.blocking_edited.emit()
                self._reset_live_3d_cam()
            self.canvas_edited.emit()
            return
        if mode in ("visual", "both") and self._active_gid:
            proj.push_undo_state()
            apply_live_canvas_pan_zoom_rot(
                proj, self._active_gid, proj.playhead_time,
                scale_x=100, scale_y=100, offset_x=0, offset_y=0, rotation=0,
            )
            if mode == "both":
                center_stage_rig_at_playhead(proj, proj.playhead_time, push_undo=False, target_device_type=tgt_dtype)
                self.blocking_edited.emit()
                self._reset_live_3d_cam()
            self.canvas_edited.emit()
            return
        if mode == "rig":
            if center_stage_rig_at_playhead(proj, proj.playhead_time, push_undo=True, target_device_type=tgt_dtype):
                self._reset_live_3d_cam()
                self.blocking_edited.emit()

    def _on_jump_kf(self, direction: int):
        proj = self._project_ref
        if proj is None or not self._active_gid:
            return
        t_dst = jump_canvas_motion_keyframe(proj, self._active_gid, direction, proj.playhead_time)
        if t_dst is not None:
            self.playhead_jump_requested.emit(float(t_dst))

    def _on_quick_auto_fit(self):
        if self._project_ref and self._active_gid:
            apply_wow_motion_preset(self._project_ref, self._active_gid, "auto_fit")
            self.canvas_edited.emit()
        elif self._previewing_library_asset:
            self.reset_library_preview_transform()
            self.canvas_edited.emit()

    def _on_quick_mirror(self, checked: bool):
        if self._project_ref and self._active_gid:
            self._project_ref.push_undo_state()
            apply_live_canvas_pan_zoom_rot(self._project_ref, self._active_gid, self._project_ref.playhead_time, mirror_h=checked)
            win_u = self.window()
            if win_u and hasattr(win_u, "_update_undo_redo_ui"):
                win_u._update_undo_redo_ui()
            self.canvas_edited.emit()
        elif self._previewing_library_asset:
            self.mapper.mirror_h = bool(checked)
            self.canvas_edited.emit()

    def reset_library_preview_transform(self):
        """Resets 2D Canvas Mapper transform to neutral 100% centered state for library asset pre-preview."""
        self.mapper.scale_x = 1.0
        self.mapper.scale_y = 1.0
        self.mapper.offset_x = 0.0
        self.mapper.offset_y = 0.0
        self.mapper.rotation_deg = 0.0
        self.mapper.mirror_h = False
        if hasattr(self, "btn_mirror") and self.btn_mirror.isChecked():
            self.btn_mirror.blockSignals(True)
            self.btn_mirror.setChecked(False)
            self.btn_mirror.blockSignals(False)

    @staticmethod
    def _extract_spatial_crop(src_rgb: np.ndarray, crop_box: List[float], out_size: int = 96) -> np.ndarray:
        """Samples a normalized [x0, y0, x1, y1] rectangle from src_rgb with black out-of-bounds padding."""
        if src_rgb is None or src_rgb.size == 0:
            return np.zeros((out_size, out_size, 3), dtype=np.uint8)
        sh, sw = src_rgb.shape[:2]
        x0, y0, x1, y1 = [float(v) for v in crop_box]
        span_x = max(1e-4, x1 - x0)
        span_y = max(1e-4, y1 - y0)
        ix0, iy0 = int(math.floor(x0 * sw)), int(math.floor(y0 * sh))
        ix1, iy1 = int(math.ceil(x1 * sw)), int(math.ceil(y1 * sh))
        vx0, vy0 = max(0, ix0), max(0, iy0)
        vx1, vy1 = min(sw, ix1), min(sh, iy1)
        if vx1 <= vx0 or vy1 <= vy0:
            return np.zeros((out_size, out_size, 3), dtype=np.uint8)
        sub = src_rgb[vy0:vy1, vx0:vx1]
        if ix0 >= 0 and iy0 >= 0 and ix1 <= sw and iy1 <= sh:
            return cv2.resize(sub, (out_size, out_size), interpolation=cv2.INTER_LINEAR)
        canvas = np.zeros((out_size, out_size, 3), dtype=np.uint8)
        dx0 = max(0, min(out_size - 1, int(round(((vx0 / float(sw)) - x0) / span_x * out_size))))
        dy0 = max(0, min(out_size - 1, int(round(((vy0 / float(sh)) - y0) / span_y * out_size))))
        dx1 = max(dx0 + 1, min(out_size, int(round(((vx1 / float(sw)) - x0) / span_x * out_size))))
        dy1 = max(dy0 + 1, min(out_size, int(round(((vy1 / float(sh)) - y0) / span_y * out_size))))
        canvas[dy0:dy1, dx0:dx1] = cv2.resize(sub, (dx1 - dx0, dy1 - dy0), interpolation=cv2.INTER_LINEAR)
        return canvas

    def preview_library_asset(
        self,
        project,
        clip_title: str,
        img_rgb: np.ndarray,
        pos_map: Dict[str, Tuple[float, float, float, float]],
        curr_t: float,
        elapsed: float = 0.0,
        preview_gamma: float = 1.0,
        brightness_val: float = 1.0,
        lw_mode: str = "Orbit",
    ) -> List[Dict[str, Any]]:
        """Previews any Asset Library item live across both the 2D Spatial Canvas Mapper and Split 3D Stage."""
        from ..core.project import TrackModel
        from .v34_dialogs import compute_canvas_group_bounds
        self._project_ref = project
        self._previewing_library_asset = True
        self._active_gid = None

        all_tracks = list(getattr(project, "tracks", None) or [])
        mapper_tracks = self._get_mapper_group_tracks(project)
        if not mapper_tracks:
            if self.active_canvas_group == "all":
                mapper_tracks = [
                    TrackModel("Payung V1 1", DeviceType.UMBRELLA_V1),
                    TrackModel("Kostum 1", DeviceType.COSTUME),
                ]
            else:
                fallback_dt = DeviceType.COSTUME if self.active_canvas_group == "costume" else DeviceType.UMBRELLA_V1
                fallback_nm = "Kostum 1" if fallback_dt == DeviceType.COSTUME else "Payung 1"
                mapper_tracks = [TrackModel(fallback_nm, fallback_dt)]
        tracks = all_tracks or mapper_tracks
        t_names = [t.name for t in mapper_tracks]
        t_types = [
            "costume" if t.device_type == DeviceType.COSTUME else (
                "leviwand" if t.device_type == DeviceType.LEVIWAND else (
                    "umbrella_v1" if t.device_type == DeviceType.UMBRELLA_V1 else "umbrella"
                )
            )
            for t in mapper_tracks
        ]
        if self.mapper.track_names != t_names or self.mapper.track_types != t_types:
            self.mapper.track_names = t_names
            self.mapper.track_types = t_types
            self.mapper.active_devices = [True] * len(t_names)

        cw_c, ch_c = 604.0, 324.0
        ppm, base_nr, floor_line_ny, floor_ny = compute_canvas_group_bounds(
            project, "_lib_preview", 0.0, max(10.0, float(curr_t) + 4.0), cw_c, ch_c, target_group=self.active_canvas_group
        )
        pts = []
        for idx, trk in enumerate(mapper_tracks):
            xv, yv, zv, _ = pos_map.get(trk.id, (float(idx) * 1.4, 0.0, 1.8, math.pi * 0.5))
            vv = -(zv + yv * 0.55)
            nx = max(0.04, min(0.96, 0.50 + (xv * ppm) / cw_c))
            ny = max(0.06, min(0.95, floor_line_ny + (vv * ppm) / ch_c))
            pts.append((nx, ny))
        self.mapper.floor_line_norm_y = floor_line_ny
        self.mapper.floor_norm_y = floor_ny
        self.mapper.base_norm_radius = base_nr
        self.mapper.norm_positions = pts

        self.mapper._set_rgb_frame(img_rgb, is_bgr=False)
        self.mapper.bg_peek_opacity = self._backdrop_opacity
        self.mapper.blocking_badge = ("", "")

        src_rgb = self.mapper._get_transformed_rgb()
        if src_rgb is None:
            src_rgb = img_rgb
        crops = self.mapper.get_crops()
        pov_extract_mode = "spin" if lw_mode in ("Spinning", "Spin") else "orbit"
        mapper_idx_by_id = {t.id: i for i, t in enumerate(mapper_tracks)}

        tracks_render_data: List[Dict[str, Any]] = []
        for idx, trk in enumerate(tracks):
            m_i = mapper_idx_by_id.get(trk.id)
            crop_box = crops[m_i] if (m_i is not None and m_i < len(crops)) else [0.0, 0.0, 1.0, 1.0]
            patch_rgb = self._extract_spatial_crop(src_rgb, crop_box) if m_i is not None else np.zeros((32, 32, 3), dtype=np.uint8)
            led_colors = []
            pov_buffers = None
            if m_i is None:
                if trk.device_type == DeviceType.COSTUME:
                    led_colors = np.zeros((320, 3), dtype=np.uint8)
                elif trk.device_type == DeviceType.UMBRELLA:
                    led_colors = np.zeros((1352, 3), dtype=np.uint8)
                elif trk.device_type == DeviceType.UMBRELLA_V1:
                    from ..core.device_config import UmbrellaV1DeviceConfig
                    led_colors = np.zeros((UmbrellaV1DeviceConfig.TOTAL_LEDS, 3), dtype=np.uint8)
            elif trk.device_type == DeviceType.UMBRELLA:
                _, led_colors = FrameProcessor.sample_umbrella_frame(
                    patch_rgb,
                    gamma_val=preview_gamma,
                    brightness=brightness_val,
                    return_bytes=False,
                    return_numpy=True,
                )
            elif trk.device_type == DeviceType.UMBRELLA_V1:
                _, led_colors = FrameProcessor.sample_umbrella_v1_frame(
                    patch_rgb,
                    gamma_val=preview_gamma,
                    brightness=brightness_val,
                    return_bytes=False,
                    return_numpy=True,
                )
            elif trk.device_type == DeviceType.COSTUME:
                _, led_colors = FrameProcessor.sample_costume_frame(
                    patch_rgb,
                    gamma_val=preview_gamma,
                    brightness=brightness_val,
                    return_bytes=False,
                    return_numpy=True,
                )
            else:
                if lw_mode == "Vertical":
                    col_idx = int((elapsed * 60) % patch_rgb.shape[1]) if patch_rgb.shape[1] > 1 else 0
                    _, led_colors = FrameProcessor.sample_leviwand_slice(
                        patch_rgb[:, col_idx],
                        gamma_val=preview_gamma,
                        brightness=brightness_val,
                        return_bytes=False,
                        return_numpy=True,
                    )
                else:
                    pov_buffers = FrameProcessor.extract_leviwand_pov_buffers(
                        patch_rgb,
                        gamma_val=preview_gamma,
                        brightness=brightness_val,
                        mode=pov_extract_mode,
                        return_bytes=False,
                    )
            tracks_render_data.append({
                "track_id": trk.id,
                "name": f"Preview: {clip_title}" if idx == 0 else trk.name,
                "device_type": trk.device_type,
                "led_colors": led_colors,
                "pov_buffers": pov_buffers,
                "raw_img_rgb": patch_rgb,
                "is_selected": (idx == 0),
            })

        td_by_id = {d.get("track_id"): d for d in tracks_render_data}
        self.mapper.external_led_colors = [
            td_by_id.get(t.id, {}).get("led_colors") if (mapper_idx_by_id.get(t.id) is not None) else None
            for t in mapper_tracks
        ] if mapper_tracks else None
        self.mapper.update()

        if self.right_3d_card.isVisible():
            self.live_3d.update_stage_state(tracks_render_data, pos_map)
            pos_sig = tuple((k, tuple(round(float(x), 3) for x in v)) for k, v in sorted(pos_map.items()))
            if pos_sig != self._last_3d_pos_sig:
                self._last_3d_pos_sig = pos_sig
                if not getattr(self.live_3d, "_user_orbited_cam", False):
                    self.live_3d.auto_frame_front_stack()

        return tracks_render_data

    def _on_quick_lock_kf(self):
        if self._project_ref and self._active_gid:
            self._project_ref.push_undo_state()
            apply_live_canvas_pan_zoom_rot(self._project_ref, self._active_gid, self._project_ref.playhead_time, force_keyframe=True)
            win = self.window()
            if win and hasattr(win, "_update_undo_redo_ui"):
                win._update_undo_redo_ui()
            self.canvas_edited.emit()

    def _on_quick_del_kf(self):
        if not self._project_ref or not self._active_gid:
            return
        win = self.window()
        mct = getattr(getattr(win, "timeline_view", None), "master_canvas_track", None) if win else None
        target_kf_id = getattr(mct, "selected_kf_id", None) if mct else None
        if not target_kf_id:
            grp = _find_group_entry(self._project_ref, self._active_gid)
            if grp is not None:
                rel_t = float(self._project_ref.playhead_time) - grp["start_time"]
                kfs = list((grp.get("meta") or {}).get("media_keyframes") or [])
                near = min(
                    (mk for mk in kfs if abs(float(mk.get("rel_t", 0.0)) - rel_t) <= 0.12),
                    key=lambda mk: abs(float(mk.get("rel_t", 0.0)) - rel_t),
                    default=None,
                )
                if near is not None:
                    target_kf_id = str(near.get("id"))
        if target_kf_id:
            delete_canvas_motion_keyframe(self._project_ref, self._active_gid, kf_id=target_kf_id, push_undo=True)
            if mct is not None:
                mct.selected_kf_id = None
                mct.update()
            if win and hasattr(win, "_update_undo_redo_ui"):
                win._update_undo_redo_ui()
            self.canvas_edited.emit()

    def update_live_frame(
        self,
        project,
        tracks_render_data: List[Dict[str, Any]],
        pos_map: Dict[str, Tuple[float, float, float, float]],
        curr_t: float,
        selected_clip: Optional[TimelineClipModel] = None,
        media_sample_t: Optional[float] = None,
        shared_frames: Optional[Dict[str, Tuple[Optional[np.ndarray], bool]]] = None,
    ):
        from .v34_dialogs import compute_canvas_group_bounds, eval_canvas_media_transform_at
        self._project_ref = project
        self._previewing_library_asset = False
        grp = find_active_canvas_group(project, curr_t, selected_clip, target_group=self.active_canvas_group)
        mapper_tracks = self._get_mapper_group_tracks(project, active_grp=grp)
        if mapper_tracks:
            t_names = [t.name for t in mapper_tracks]
            t_types = [
            "costume" if t.device_type == DeviceType.COSTUME else (
                "leviwand" if t.device_type == DeviceType.LEVIWAND else (
                    "umbrella_v1" if t.device_type == DeviceType.UMBRELLA_V1 else "umbrella"
                )
            )
            for t in mapper_tracks
        ]
        elif self.active_canvas_group == "all":
            t_names = ["Payung 1", "Kostum 1"]
            t_types = ["umbrella", "costume"]
        else:
            t_names = ["Kostum 1" if self.active_canvas_group == "costume" else "Payung 1"]
            t_types = ["costume" if self.active_canvas_group == "costume" else "umbrella"]
        if self.mapper.track_names != t_names or self.mapper.track_types != t_types:
            self.mapper.track_names = t_names
            self.mapper.track_types = t_types
            self.mapper.active_devices = [True] * len(t_names)

        # Feed active Master Canvas frame & transform filtered to `self.active_canvas_group`
        if mapper_tracks:
            cw_c, ch_c = 604.0, 324.0
            t_orig_b = grp["start_time"] if grp else 0.0
            t_end_b = grp["end_time"] if grp else max(10.0, float(curr_t) + 4.0)
            gid_b = grp["gid"] if grp else "_idle"
            t_units_b = (grp.get("meta") or {}).get("target_units") or None if grp else None
            ppm, base_nr, floor_line_ny, floor_ny = compute_canvas_group_bounds(
                project, gid_b, t_orig_b, t_end_b, cw_c, ch_c, target_group=self.active_canvas_group, target_units=t_units_b
            )
            pts = []
            for idx, trk in enumerate(mapper_tracks):
                xv, yv, zv, _ = pos_map.get(trk.id, (float(idx) * 1.4, 0.0, 1.8, math.pi * 0.5))
                vv = -(zv + yv * 0.55)
                nx = max(0.04, min(0.96, 0.50 + (xv * ppm) / cw_c))
                ny = max(0.06, min(0.95, floor_line_ny + (vv * ppm) / ch_c))
                pts.append((nx, ny))
            self.mapper.floor_line_norm_y = floor_line_ny
            self.mapper.floor_norm_y = floor_ny
            self.mapper.base_norm_radius = base_nr
            self.mapper.norm_positions = pts

            # Ide 4: Build ghosted backdrop zone for the OTHER device group so users can click directly to switch!
            ghost_list = []
            if self.active_canvas_group in ("umbrella", "costume"):
                other_tg = "costume" if self.active_canvas_group == "umbrella" else "umbrella"
                other_tracks = [
                    t for t in (getattr(project, "tracks", None) or [])
                    if (t.device_type == DeviceType.COSTUME if other_tg == "costume" else is_umbrella_device(t.device_type))
                ]
                if other_tracks:
                    g_pts = []
                    for oi, ot in enumerate(other_tracks):
                        xv, yv, zv, _ = pos_map.get(ot.id, (float(oi) * 1.4, 0.0, 0.9 if other_tg == "costume" else 1.8, math.pi * 0.5))
                        vv = -(zv + yv * 0.55)
                        gnx = max(0.05, min(0.95, 0.50 + (xv * ppm) / cw_c))
                        gny = max(0.08, min(0.92, floor_line_ny + (vv * ppm) / ch_c))
                        p_pref = "K" if other_tg == "costume" else "P"
                        g_pts.append((gnx, gny, f"{p_pref}{oi+1}", other_tg))
                    xs = [p[0] for p in g_pts]
                    ys = [p[1] for p in g_pts]
                    pad_x = max(0.08, base_nr * 0.95)
                    pad_y = max(0.11, base_nr * (1.25 if other_tg == "costume" else 1.05))
                    other_grp = find_active_canvas_group(project, curr_t, target_group=other_tg)
                    g_title = f"{'Kostum' if other_tg == 'costume' else 'Payung'} ({len(other_tracks)})"
                    if other_grp:
                        g_title = f"{other_grp.get('title', '')[:12]} • Klik Edit"
                    else:
                        g_title = f"{g_title} • Klik Edit"
                    ghost_list.append({
                        "group_key": other_tg,
                        "label": g_title,
                        "rect_norm": (
                            max(0.02, min(xs) - pad_x),
                            max(0.04, min(ys) - pad_y),
                            min(0.98, max(xs) + pad_x),
                            min(0.95, max(ys) + pad_y),
                        ),
                        "positions": g_pts,
                    })
            self.mapper.ghost_regions = ghost_list
        else:
            self.mapper.ghost_regions = []

        # 1:1 zero-copy LED sync directly from MainWindow's tracks_render_data
        td_by_id = {d.get("track_id"): d for d in (tracks_render_data or []) if isinstance(d, dict)}
        ext_leds = [td_by_id.get(t.id, {}).get("led_colors") for t in mapper_tracks] if mapper_tracks else None
        self.mapper.external_led_colors = ext_leds

        is_strobe_dark = False
        m_t = float(curr_t if media_sample_t is None else media_sample_t)
        if grp is not None:
            self._active_gid = grp["gid"]
            lead = grp["lead_clip"]
            meta = grp["meta"] or {}
            raw_rgb = None
            fade_mult_bg = 1.0
            if getattr(lead, "auto_fade_enabled", False):
                rel_f = max(0.0, float(curr_t) - float(lead.start_time))
                dur_f = max(0.05, float(lead.duration))
                fi_f = max(0.0, float(getattr(lead, "fade_in_dur", 0.5)))
                fo_f = max(0.0, float(getattr(lead, "fade_out_dur", 0.5)))
                if fi_f > 1e-4 and rel_f < fi_f:
                    fade_mult_bg *= max(0.0, min(1.0, rel_f / fi_f))
                if fo_f > 1e-4 and (dur_f - rel_f) < fo_f:
                    fade_mult_bg *= max(0.0, min(1.0, (dur_f - rel_f) / fo_f))

            if getattr(lead, "asset_type", "") == "transition":
                # Full-canvas uncropped transition composite for 2D Spatial Mapper backdrop!
                prog_tr = min(1.0, max(0.0, (float(curr_t) - float(lead.start_time)) / max(0.1, float(lead.duration))))
                t_kind = str(getattr(lead, "asset_path", "") or "").lower()
                cand_grps = [
                    cg for cg in collect_master_canvas_groups(project, target_group=grp.get("target_group"))
                    if cg["gid"] != grp["gid"] and getattr(cg.get("lead_clip"), "asset_type", "") != "transition"
                ]
                prev_g = None
                next_g = None
                for cg in cand_grps:
                    if cg["end_time"] <= lead.start_time + 0.15 or (cg["start_time"] < lead.start_time < cg["end_time"]):
                        if prev_g is None or cg["end_time"] > prev_g["end_time"]:
                            prev_g = cg
                    if cg["start_time"] >= lead.end_time - 0.15 or (cg["start_time"] < lead.end_time < cg["end_time"]):
                        if cg is not prev_g and (next_g is None or cg["start_time"] < next_g["start_time"]):
                            next_g = cg

                def _warp_grp_canvas(nb_g):
                    if nb_g is None:
                        return None
                    nb_lead = nb_g["lead_clip"]
                    nb_meta = nb_g["meta"] or {}
                    nb_rel = max(0.0, m_t - float(nb_lead.start_time))
                    fr_nb = FrameProcessor.sample_clip_visual(nb_lead, nb_rel, track=nb_g["clips"][0][0])
                    if fr_nb is None:
                        return None
                    nsx, nsy, nox, noy, nrot = eval_canvas_media_transform_at(nb_meta, max(0.0, float(curr_t) - nb_g["start_time"]))
                    fr_xf = FrameProcessor.apply_canvas_spatial_xform(fr_nb, bool(nb_meta.get("mirror_h", False)), nrot)
                    cw_w, ch_w = 384, 216
                    mw_p = max(4, int(round(cw_w * nsx)))
                    mh_p = max(4, int(round(ch_w * nsy)))
                    rsz = cv2.resize(fr_xf, (mw_p, mh_p), interpolation=cv2.INTER_LINEAR)
                    canv = np.zeros((ch_w, cw_w, 3), dtype=np.uint8)
                    dx0 = int(round(cw_w * (0.5 + nox) - mw_p * 0.5))
                    dy0 = int(round(ch_w * (0.5 + noy) - mh_p * 0.5))
                    ix0, iy0 = max(0, dx0), max(0, dy0)
                    ix1, iy1 = min(cw_w, dx0 + mw_p), min(ch_w, dy0 + mh_p)
                    if ix1 > ix0 and iy1 > iy0:
                        canv[iy0:iy1, ix0:ix1] = rsz[(iy0 - dy0):(iy1 - dy0), (ix0 - dx0):(ix1 - dx0)]
                    return canv

                canv_a = _warp_grp_canvas(prev_g) if "fade_in" not in t_kind else None
                canv_b = _warp_grp_canvas(next_g) if "fade_out" not in t_kind else None
                if "fade_in" in t_kind and canv_b is not None:
                    raw_rgb = (canv_b.astype(np.float32) * prog_tr).clip(0, 255).astype(np.uint8)
                elif "fade_out" in t_kind and canv_a is not None:
                    raw_rgb = (canv_a.astype(np.float32) * (1.0 - prog_tr)).clip(0, 255).astype(np.uint8)
                elif canv_a is not None and canv_b is not None:
                    raw_rgb = cv2.addWeighted(canv_a, 1.0 - prog_tr, canv_b, prog_tr, 0.0)
                elif canv_a is not None:
                    raw_rgb = (canv_a.astype(np.float32) * (1.0 - prog_tr)).clip(0, 255).astype(np.uint8)
                elif canv_b is not None:
                    raw_rgb = (canv_b.astype(np.float32) * prog_tr).clip(0, 255).astype(np.uint8)
                if raw_rgb is not None:
                    self.mapper._set_rgb_frame(raw_rgb, is_bgr=False)
                self.mapper.scale_x = 1.0
                self.mapper.scale_y = 1.0
                self.mapper.offset_x = 0.0
                self.mapper.offset_y = 0.0
                self.mapper.rotation_deg = 0.0
                self.mapper.mirror_h = False
                self.mapper.bg_peek_opacity = self._backdrop_opacity * fade_mult_bg
                self.mapper.blocking_badge = ("", "")
            else:
                sh = shared_frames.get(grp["gid"]) if isinstance(shared_frames, dict) else None
                if sh is not None:
                    raw_rgb, is_strobe_dark = sh
                if raw_rgb is None:
                    rel_t = max(0.0, m_t - float(lead.start_time))
                    spd_f = float(getattr(lead, "speed", 1.0))
                    spd_v = round(spd_f, 3)
                    hue_deg = int(getattr(lead, "hue_shift", 0)) % 360
                    s_key = (lead.id, lead.asset_type, lead.asset_path, round(rel_t * spd_f + float(getattr(lead, "offset_time", 0.0)), 3), spd_v, bool(getattr(lead, "reverse", False)), hue_deg)
                    if s_key == self._last_src_key and self._last_src_rgb is not None:
                        raw_rgb = self._last_src_rgb
                    else:
                        raw_rgb = FrameProcessor.sample_clip_visual(lead, rel_t, track=grp["clips"][0][0])
                        if raw_rgb is not None and hue_deg != 0:
                            hsv = cv2.cvtColor(raw_rgb, cv2.COLOR_RGB2HSV)
                            hsv[:, :, 0] = (hsv[:, :, 0].astype(np.int16) + int(round(hue_deg / 2.0))) % 180
                            raw_rgb = cv2.cvtColor(hsv, cv2.COLOR_HSV2RGB)
                        self._last_src_key = s_key
                        self._last_src_rgb = raw_rgb
                if raw_rgb is not None:
                    self.mapper._set_rgb_frame(raw_rgb, is_bgr=False)

                sx_f, sy_f, ox_f, oy_f, rot_d = eval_canvas_media_transform_at(meta, max(0.0, float(curr_t) - grp["start_time"]))
                self.mapper.scale_x = sx_f
                self.mapper.scale_y = sy_f
                self.mapper.offset_x = ox_f
                self.mapper.offset_y = oy_f
                self.mapper.rotation_deg = rot_d
                self.mapper.mirror_h = bool(meta.get("mirror_h", False))
                self.mapper.bg_peek_opacity = (0.04 if is_strobe_dark else self._backdrop_opacity) * fade_mult_bg
                self.mapper.blocking_badge = ("", "")
                if self.btn_mirror.isChecked() != bool(meta.get("mirror_h", False)):
                    self.btn_mirror.blockSignals(True)
                    self.btn_mirror.setChecked(bool(meta.get("mirror_h", False)))
                    self.btn_mirror.blockSignals(False)
        else:
            self._active_gid = None
            self.mapper.bg_peek_opacity = self._backdrop_opacity
            self.mapper.blocking_badge = ("", "")
        self.mapper.update()

        if self.right_3d_card.isVisible():
            self.live_3d.update_stage_state(tracks_render_data, pos_map)
            pos_sig = tuple((k, tuple(round(float(x), 3) for x in v)) for k, v in sorted(pos_map.items()))
            if pos_sig != self._last_3d_pos_sig:
                self._last_3d_pos_sig = pos_sig
                if not getattr(self.live_3d, "_user_orbited_cam", False):
                    self.live_3d.auto_frame_front_stack()
