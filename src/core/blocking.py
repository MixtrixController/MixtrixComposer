
"""
Advance Mode Stage Blocking & 3D Choreography Engine for MixTrix Composer.
- Hybrid Timeline (Opsi C): Global Stage Blocking track with formation blocks +
  per-device X/Y/Z coordinates, umbrella facing ('up' or 'front'), & walk delay.
- Smooth cubic ease-in-out interpolation between formations (including 0° <-> 90° tilt).
- 12 instant stage formation presets.
"""

import json
import math
import os
import uuid
from typing import Dict, List, Optional, Tuple, Any


FORMATION_PRESETS = [
    ("line", "Linear Row"),
    ("one_line_tight", "Depth Column"),
    ("double_line", "Dual Line"),
    ("stacked_2tier", "Stacked 2-Tier"),
    ("pyramid_3d", "Apex Pyramid"),
    ("staircase_z", "Rising Steps"),
    ("v_shape", "V-Formation"),
    ("inv_v", "Chevron V"),
    ("x_cross", "X-Matrix"),
    ("wings", "Phoenix Wings"),
    ("circle", "Orbital Ring"),
    ("semi_circle", "Horizon Arc"),
    ("diamond", "Diamond Core"),
    ("diag_lr", "Slash L → R"),
    ("diag_rl", "Slash R → L"),
    ("zigzag", "Pulse Zig-Zag"),
    ("grid", "Grid Matrix"),
    ("cluster", "Core Cluster"),
]


class CustomBlockingPresetManager:
    """Persists user-saved 3D Stage Blocking formation presets to JSON for instant reuse across + Blocking menus."""

    @staticmethod
    def get_presets_path() -> str:
        override = os.environ.get("MIXTRIX_CUSTOM_BLOCKING_PATH", "").strip()
        if override:
            os.makedirs(os.path.dirname(os.path.abspath(override)), exist_ok=True)
            return override
        base = os.environ.get("LOCALAPPDATA") or os.path.expanduser("~")
        d = os.path.join(base, "Mixtrix Composer")
        os.makedirs(d, exist_ok=True)
        return os.path.join(d, "custom_blocking_presets.json")

    @classmethod
    def list_presets(cls) -> List[Dict[str, Any]]:
        p = cls.get_presets_path()
        if not os.path.exists(p):
            return []
        try:
            with open(p, "r", encoding="utf-8") as f:
                data = json.load(f)
            return data if isinstance(data, list) else []
        except Exception:
            return []

    @classmethod
    def _write_presets(cls, presets: List[Dict[str, Any]]):
        p = cls.get_presets_path()
        os.makedirs(os.path.dirname(os.path.abspath(p)), exist_ok=True)
        with open(p, "w", encoding="utf-8") as f:
            json.dump(presets, f, indent=2, ensure_ascii=False)

    @classmethod
    def save_preset(cls, name: str, slots: List[Dict[str, Any]]) -> Dict[str, Any]:
        clean_name = str(name or "").strip() or "Custom Blocking"
        norm_slots = []
        for s in (slots or []):
            fac = str(s.get("facing", "front")).lower()
            norm_slots.append({
                "x": round(max(-6.0, min(6.0, float(s.get("x", 0.0)))), 3),
                "y": round(max(-4.0, min(4.0, float(s.get("y", 0.0)))), 3),
                "z": round(max(0.0, min(7.5, float(s.get("z", 1.8)))), 3),
                "delay": round(max(0.0, min(5.0, float(s.get("delay", 0.0)))), 2),
                "facing": "front" if fac == "front" else "up",
            })
        if not norm_slots:
            return {}
        presets = cls.list_presets()
        existing = next((cp for cp in presets if str(cp.get("name", "")).strip().lower() == clean_name.lower()), None)
        if existing is not None:
            existing["name"] = clean_name
            existing["slots"] = norm_slots
            entry = existing
        else:
            entry = {
                "id": str(uuid.uuid4())[:8],
                "name": clean_name,
                "slots": norm_slots,
            }
            presets.append(entry)
        cls._write_presets(presets)
        return entry

    @classmethod
    def delete_preset(cls, preset_id: str) -> bool:
        pid = str(preset_id or "").strip()
        presets = cls.list_presets()
        kept = [cp for cp in presets if str(cp.get("id", "")) != pid]
        if len(kept) == len(presets):
            return False
        cls._write_presets(kept)
        return True

    @classmethod
    def get_preset_by_key(cls, preset_key: str) -> Optional[Dict[str, Any]]:
        pk = str(preset_key or "")
        if not pk.startswith("custom:"):
            return None
        pid = pk.split(":", 1)[1].strip()
        return next((cp for cp in cls.list_presets() if str(cp.get("id", "")) == pid), None)

    @classmethod
    def get_preset_label(cls, preset_key: str) -> str:
        cp = cls.get_preset_by_key(preset_key)
        if cp is not None:
            return str(cp.get("name", "Custom Blocking"))
        return dict(FORMATION_PRESETS).get(str(preset_key), "Formasi")


class BlockingFormationClip:
    """
    A formation / blocking block placed on the global 'STAGE BLOCKING' track.
    Per device stores: x, y, z (meters), delay (seconds), and facing ('up' or 'front').
    """

    def __init__(
        self,
        name: str = "Formasi 1",
        start_time: float = 0.0,
        duration: float = 2.0,
        transition_dur: float = 0.8,
        preset: str = "line",
        positions: Optional[Dict[str, Dict[str, Any]]] = None,
        clip_id: Optional[str] = None,
        links: Optional[Dict[str, str]] = None,
    ):
        self.id: str = clip_id or str(uuid.uuid4())[:8]
        self.name: str = name
        self.start_time: float = max(0.0, float(start_time))
        self.duration: float = max(0.5, float(duration))
        self.transition_dur: float = max(0.1, float(transition_dur))
        self.preset: str = preset
        # Flexible multi-group parent-child links per blocking: child_track_id -> parent_track_id
        # e.g. {"payung_1": "kostum_1", "payung_2": "kostum_2"} — can be unlinked on any later blocking!
        self.links: Dict[str, str] = {str(k): str(v) for k, v in (links or {}).items() if k and v and str(k) != str(v)}
        # track_id -> {"x": float, "y": float, "z": float, "delay": float, "facing": "up"|"front"}
        self.positions: Dict[str, Dict[str, Any]] = {}
        if positions:
            for tid, pos in positions.items():
                fac = str(pos.get("facing", "front")).lower()
                if fac not in ("up", "front"):
                    fac = "front"
                self.positions[str(tid)] = {
                    "x": float(pos.get("x", 0.0)),
                    "y": float(pos.get("y", 0.0)),
                    "z": float(pos.get("z", 1.8)),
                    "delay": max(0.0, float(pos.get("delay", 0.0))),
                    "facing": fac,
                }

    @property
    def end_time(self) -> float:
        return self.start_time + self.duration

    def get_pos(self, track_id: str, fallback: Tuple[float, float, float] = (0.0, 0.0, 1.8)) -> Dict[str, Any]:
        p = self.positions.get(str(track_id))
        if p is None:
            return {"x": fallback[0], "y": fallback[1], "z": fallback[2], "delay": 0.0, "facing": "front"}
        if "facing" not in p:
            p["facing"] = "front"
        return p

    def set_pos(
        self,
        track_id: str,
        x: float,
        y: float,
        z: float,
        delay: Optional[float] = None,
        facing: Optional[str] = None,
    ):
        tid = str(track_id)
        cur = self.positions.get(tid, {"x": 0.0, "y": 0.0, "z": 1.8, "delay": 0.0, "facing": "front"})
        fac = str(cur.get("facing", "front") if facing is None else facing).lower()
        if fac not in ("up", "front"):
            fac = "front"
        self.positions[tid] = {
            "x": max(-6.0, min(6.0, round(float(x), 3))),
            "y": max(-4.0, min(4.0, round(float(y), 3))),
            "z": max(0.0, min(7.5, round(float(z), 3))),
            "delay": max(0.0, min(5.0, round(float(cur["delay"] if delay is None else delay), 2))),
            "facing": fac,
        }

    def set_all_facing(self, track_ids: List[str], facing: str):
        fac = "front" if str(facing).lower() == "front" else "up"
        for tid in track_ids:
            p = self.get_pos(tid)
            self.set_pos(tid, p["x"], p["y"], p["z"], delay=p.get("delay", 0.0), facing=fac)

    def to_dict(self) -> Dict[str, Any]:
        return {
            "id": self.id,
            "name": self.name,
            "start_time": self.start_time,
            "duration": self.duration,
            "transition_dur": self.transition_dur,
            "preset": self.preset,
            "positions": {tid: dict(p) for tid, p in self.positions.items()},
            "links": dict(self.links),
        }

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> "BlockingFormationClip":
        return cls(
            name=str(data.get("name", "Formasi")),
            start_time=float(data.get("start_time", 0.0)),
            duration=float(data.get("duration", 6.0)),
            transition_dur=float(data.get("transition_dur", 2.0)),
            preset=str(data.get("preset", "line")),
            positions=data.get("positions", {}),
            clip_id=data.get("id"),
            links=data.get("links", {}),
        )


def _smoothstep(t: float) -> float:
    t = max(0.0, min(1.0, t))
    return t * t * (3.0 - 2.0 * t)


class StageBlockingEngine:
    """Computes formation layouts and interpolates smooth 3D X/Y/Z + tilt_rad at any timestamp."""

    @staticmethod
    def generate_formation_positions(
        track_ids: List[str],
        preset: str = "line",
        stage_w: float = 10.0,
        stage_d: float = 6.0,
        default_z: float = 1.8,
        facing: str = "front",
    ) -> Dict[str, Dict[str, Any]]:
        n = len(track_ids)
        out: Dict[str, Dict[str, Any]] = {}
        if n == 0:
            return out

        fac = "front" if str(facing).lower() == "front" else "up"
        preset_raw = str(preset or "line")
        if preset_raw.startswith("custom:"):
            cp = CustomBlockingPresetManager.get_preset_by_key(preset_raw)
            slots = (cp or {}).get("slots") or []
            if slots:
                for i, tid in enumerate(track_ids):
                    if i < len(slots):
                        sl = slots[i]
                        out[tid] = {
                            "x": round(max(-6.0, min(6.0, float(sl.get("x", 0.0)))), 3),
                            "y": round(max(-4.0, min(4.0, float(sl.get("y", 0.0)))), 3),
                            "z": round(max(0.0, min(7.5, float(sl.get("z", default_z)))), 3),
                            "delay": round(max(0.0, min(5.0, float(sl.get("delay", 0.0)))), 2),
                            "facing": "front" if str(sl.get("facing", fac)).lower() == "front" else "up",
                        }
                    else:
                        base_sl = slots[-1]
                        extra_dx = (i - len(slots) + 1) * 1.4
                        out[tid] = {
                            "x": round(max(-6.0, min(6.0, float(base_sl.get("x", 0.0)) + extra_dx)), 3),
                            "y": round(max(-4.0, min(4.0, float(base_sl.get("y", 0.0)))), 3),
                            "z": round(max(0.0, min(7.5, float(base_sl.get("z", default_z)))), 3),
                            "delay": round(max(0.0, min(5.0, float(base_sl.get("delay", 0.0)))), 2),
                            "facing": "front" if str(base_sl.get("facing", fac)).lower() == "front" else "up",
                        }
                return out

        preset_l = preset_raw.lower()
        half_w = min(stage_w * 0.44, max(1.4, (n - 1) * 0.95))

        if preset_l == "line":
            for i, tid in enumerate(track_ids):
                x = 0.0 if n == 1 else (-half_w + (2.0 * half_w * i) / (n - 1))
                out[tid] = {"x": round(x, 2), "y": 0.0, "z": default_z, "delay": 0.0, "facing": fac}

        elif preset_l == "one_line_tight":
            # One Line (Samping): single vertical column lined front-to-back along Y-axis (X = 0)
            half_d_line = min(stage_d * 0.44, max(1.2, (n - 1) * 0.65))
            for i, tid in enumerate(track_ids):
                y = 0.0 if n == 1 else (-half_d_line + (2.0 * half_d_line * i) / (n - 1))
                out[tid] = {"x": 0.0, "y": round(y, 2), "z": default_z, "delay": 0.0, "facing": fac}

        elif preset_l == "stacked_2tier":
            # Tumpuk 2 Tingkat (Atas-Bawah): alternating low (1.15m) & high (2.55m) stacked display wall
            low_n = (n + 1) // 2
            high_n = n - low_n
            for i, tid in enumerate(track_ids):
                if i < low_n:
                    lw = min(stage_w * 0.36, max(1.0, (low_n - 1) * 0.90))
                    x = 0.0 if low_n == 1 else (-lw + (2.0 * lw * i) / (low_n - 1))
                    out[tid] = {"x": round(x, 2), "y": -0.35, "z": 1.15, "delay": 0.0, "facing": fac}
                else:
                    j = i - low_n
                    hw_s = min(stage_w * 0.36, max(1.0, (high_n - 1) * 0.90))
                    x = 0.0 if high_n == 1 else (-hw_s + (2.0 * hw_s * j) / (high_n - 1))
                    out[tid] = {"x": round(x, 2), "y": 0.25, "z": 2.55, "delay": 0.0, "facing": fac}

        elif preset_l == "pyramid_3d":
            # Piramida 3D: center umbrella highest (2.8m), sides step down to 1.2m
            mid = (n - 1) / 2.0
            for i, tid in enumerate(track_ids):
                rel = (i - mid) / max(1.0, mid) if n > 1 else 0.0
                x = rel * min(half_w, 3.8)
                z = 2.80 - abs(rel) * 1.55
                y = (1.0 - abs(rel)) * 0.6
                out[tid] = {"x": round(x, 2), "y": round(y, 2), "z": round(z, 2), "delay": 0.0, "facing": fac}

        elif preset_l == "staircase_z":
            # Tangga / Staircase: Z climbs steadily left -> right (1.1m to 2.9m)
            for i, tid in enumerate(track_ids):
                u = i / max(1, n - 1) if n > 1 else 0.5
                x = -half_w + 2.0 * half_w * u
                z = 1.10 + 1.80 * u
                out[tid] = {"x": round(x, 2), "y": 0.0, "z": round(z, 2), "delay": 0.0, "facing": fac}

        elif preset_l == "x_cross":
            # Formasi X (Silang): two crossing diagonals
            for i, tid in enumerate(track_ids):
                if i == 0 and n % 2 == 1:
                    x, y = 0.0, 0.0
                else:
                    arm = i % 2
                    idx_a = i // 2
                    tot_a = max(1, (n + 1) // 2 - 1)
                    u = (idx_a / float(tot_a)) * 2.0 - 1.0
                    x = u * min(half_w, 3.2)
                    y = (u if arm == 0 else -u) * 1.8
                out[tid] = {"x": round(x, 2), "y": round(y, 2), "z": default_z, "delay": 0.0, "facing": fac}

        elif preset_l == "wings":
            # Sayap / Wing: center lower & forward, outer wings higher & swept back
            mid = (n - 1) / 2.0
            for i, tid in enumerate(track_ids):
                rel = (i - mid) / max(1.0, mid) if n > 1 else 0.0
                x = rel * min(half_w, 4.2)
                y = -1.2 + abs(rel) * 2.4
                z = 1.35 + abs(rel) * 1.35
                out[tid] = {"x": round(x, 2), "y": round(y, 2), "z": round(z, 2), "delay": 0.0, "facing": fac}

        elif preset_l == "double_line":
            front_n = (n + 1) // 2
            back_n = n - front_n
            for i, tid in enumerate(track_ids):
                if i < front_n:
                    fw = min(stage_w * 0.42, max(1.1, (front_n - 1) * 1.0))
                    x = 0.0 if front_n == 1 else (-fw + (2.0 * fw * i) / (front_n - 1))
                    y = -1.3
                else:
                    j = i - front_n
                    bw = min(stage_w * 0.42, max(1.1, (back_n - 1) * 1.0))
                    x = 0.0 if back_n == 1 else (-bw + (2.0 * bw * j) / (back_n - 1))
                    y = 1.3
                out[tid] = {"x": round(x, 2), "y": round(y, 2), "z": default_z, "delay": 0.0, "facing": fac}

        elif preset_l == "v_shape":
            mid = (n - 1) / 2.0
            for i, tid in enumerate(track_ids):
                rel = (i - mid) / max(1.0, mid) if n > 1 else 0.0
                x = rel * half_w
                y = -1.6 + abs(rel) * 3.2
                out[tid] = {"x": round(x, 2), "y": round(y, 2), "z": default_z, "delay": 0.0, "facing": fac}

        elif preset_l == "inv_v":
            mid = (n - 1) / 2.0
            for i, tid in enumerate(track_ids):
                rel = (i - mid) / max(1.0, mid) if n > 1 else 0.0
                x = rel * half_w
                y = 1.6 - abs(rel) * 3.2
                out[tid] = {"x": round(x, 2), "y": round(y, 2), "z": default_z, "delay": 0.0, "facing": fac}

        elif preset_l == "circle":
            rad_x = min(stage_w * 0.36, max(1.5, n * 0.40))
            rad_y = min(stage_d * 0.40, rad_x * 0.72)
            for i, tid in enumerate(track_ids):
                ang = (2.0 * math.pi * i) / n - (math.pi / 2.0)
                x = rad_x * math.cos(ang)
                y = rad_y * math.sin(ang)
                out[tid] = {"x": round(x, 2), "y": round(y, 2), "z": default_z, "delay": 0.0, "facing": fac}

        elif preset_l == "semi_circle":
            rad_x = min(stage_w * 0.42, max(1.8, n * 0.48))
            rad_y = min(stage_d * 0.38, rad_x * 0.58)
            for i, tid in enumerate(track_ids):
                ang = math.pi * (i / max(1, n - 1)) if n > 1 else math.pi * 0.5
                x = -rad_x * math.cos(ang)
                y = -1.2 + rad_y * math.sin(ang)
                out[tid] = {"x": round(x, 2), "y": round(y, 2), "z": default_z, "delay": 0.0, "facing": fac}

        elif preset_l == "diamond":
            rad_x = min(stage_w * 0.38, max(1.6, n * 0.42))
            rad_y = min(stage_d * 0.42, max(1.5, rad_x * 0.70))
            for i, tid in enumerate(track_ids):
                ang = (2.0 * math.pi * i) / n - (math.pi / 2.0)
                ca, sa = math.cos(ang), math.sin(ang)
                denom = max(0.001, abs(ca) + abs(sa))
                x = rad_x * (ca / denom)
                y = rad_y * (sa / denom)
                out[tid] = {"x": round(x, 2), "y": round(y, 2), "z": default_z, "delay": 0.0, "facing": fac}

        elif preset_l == "diag_lr":
            for i, tid in enumerate(track_ids):
                u = 0.0 if n == 1 else (-1.0 + 2.0 * i / (n - 1))
                x = u * half_w
                y = u * min(stage_d * 0.38, 2.0)
                out[tid] = {"x": round(x, 2), "y": round(y, 2), "z": default_z, "delay": 0.0, "facing": fac}

        elif preset_l == "diag_rl":
            for i, tid in enumerate(track_ids):
                u = 0.0 if n == 1 else (-1.0 + 2.0 * i / (n - 1))
                x = u * half_w
                y = -u * min(stage_d * 0.38, 2.0)
                out[tid] = {"x": round(x, 2), "y": round(y, 2), "z": default_z, "delay": 0.0, "facing": fac}

        elif preset_l == "zigzag":
            for i, tid in enumerate(track_ids):
                x = 0.0 if n == 1 else (-half_w + (2.0 * half_w * i) / (n - 1))
                y = -1.1 if (i % 2 == 0) else 1.1
                out[tid] = {"x": round(x, 2), "y": round(y, 2), "z": default_z, "delay": 0.0, "facing": fac}

        elif preset_l == "grid":
            cols = max(1, int(math.ceil(math.sqrt(n))))
            rows = max(1, int(math.ceil(n / cols)))
            gw = min(stage_w * 0.40, max(1.2, (cols - 1) * 1.1))
            gd = min(stage_d * 0.36, max(1.0, (rows - 1) * 1.1))
            for i, tid in enumerate(track_ids):
                r, c = divmod(i, cols)
                x = 0.0 if cols == 1 else (-gw + 2.0 * gw * c / (cols - 1))
                y = 0.0 if rows == 1 else (-gd + 2.0 * gd * r / (rows - 1))
                out[tid] = {"x": round(x, 2), "y": round(y, 2), "z": default_z, "delay": 0.0, "facing": fac}

        elif preset_l == "cluster":
            rad = min(1.5, max(0.7, n * 0.20))
            for i, tid in enumerate(track_ids):
                if i == 0 and n % 2 == 1:
                    x, y = 0.0, 0.0
                else:
                    ang = (2.0 * math.pi * i) / max(1, n)
                    x = rad * math.cos(ang)
                    y = rad * 0.75 * math.sin(ang)
                out[tid] = {"x": round(x, 2), "y": round(y, 2), "z": default_z, "delay": 0.0, "facing": fac}
        else:
            for i, tid in enumerate(track_ids):
                x = 0.0 if n == 1 else (-half_w + (2.0 * half_w * i) / (n - 1))
                out[tid] = {"x": round(x, 2), "y": 0.0, "z": default_z, "delay": 0.0, "facing": fac}

        return out

    @staticmethod
    def _facing_to_tilt(facing: str) -> float:
        """'up' -> 0.0 rad (pointing skyward), 'front' -> pi/2 rad (90 deg facing audience)."""
        return (math.pi * 0.5) if str(facing).lower() == "front" else 0.0

    _DEFAULTS_CACHE: Dict[tuple, Dict[str, Dict[str, Any]]] = {}
    _SAMPLE_POS_CACHE: Dict[tuple, Dict[str, Tuple[float, float, float, float]]] = {}

    @staticmethod
    def sample_positions_at(
        formations: List[BlockingFormationClip],
        track_ids: List[str],
        time_sec: float,
    ) -> Dict[str, Tuple[float, float, float, float]]:
        """
        Returns interpolated (x, y, z, tilt_rad) for every track_id at time_sec.
        tilt_rad: 0.0 = canopy faces UP, pi/2 = canopy faces FRONT (audience).
        """
        tids_t = tuple(track_ids)
        defaults = StageBlockingEngine._DEFAULTS_CACHE.get(tids_t)
        if defaults is None:
            defaults = StageBlockingEngine.generate_formation_positions(track_ids, "line", facing="front")
            if len(StageBlockingEngine._DEFAULTS_CACHE) >= 64:
                StageBlockingEngine._DEFAULTS_CACHE.clear()
            StageBlockingEngine._DEFAULTS_CACHE[tids_t] = defaults
        if not formations:
            return {tid: (p["x"], p["y"], p["z"], math.pi * 0.5) for tid, p in defaults.items()}

        t = float(time_sec)
        form_sig = tuple((f.id, round(f.start_time, 3), round(f.duration, 3), len(f.positions)) for f in formations)
        s_key = (form_sig, tids_t, round(t, 4))
        # Validate no coordinate edited inside active clip by including id(formations) & shallow pos sig only when needed?
        # Wait: positions inside fm might be dragged in-place without changing duration! Only cache when playing or include pos hash?
        # Skipping sample cache for mutable dicts unless keyed safely — caching `defaults` + `ordered` fast path is 100% safe!

        ordered = sorted(formations, key=lambda f: f.start_time)
        t = float(time_sec)

        # If any blocking clip(s) explicitly span `t`, prefer the latest-started active clip so
        # overlapping boxes match the exact block being edited (1:1 Edit == Play parity!).
        active_covering = [f for f in ordered if float(f.start_time) - 1e-4 <= t <= float(f.end_time) + 1e-4]
        if active_covering:
            active_f = active_covering[-1]
            res = {}
            for tid in track_ids:
                d = defaults[tid]
                p = active_f.get_pos(tid, (d["x"], d["y"], d["z"]))
                res[tid] = (p["x"], p["y"], p["z"], StageBlockingEngine._facing_to_tilt(p.get("facing", "front")))
            return res

        if t <= ordered[0].start_time:
            f0 = ordered[0]
            res = {}
            for tid in track_ids:
                d = defaults[tid]
                p = f0.get_pos(tid, (d["x"], d["y"], d["z"]))
                res[tid] = (p["x"], p["y"], p["z"], StageBlockingEngine._facing_to_tilt(p.get("facing", "front")))
            return res

        prev_f = ordered[0]
        for idx in range(1, len(ordered)):
            curr_f = ordered[idx]
            # Blocking formation takes effect IMMEDIATELY at the start of its box (curr_f.start_time).
            # Transition ONLY happens across the gap [prev_f.end_time .. curr_f.start_time] (yellow dashed line).
            trans_start = float(prev_f.end_time)
            trans_end = float(curr_f.start_time)

            if t < trans_start:
                res = {}
                for tid in track_ids:
                    d = defaults[tid]
                    p = prev_f.get_pos(tid, (d["x"], d["y"], d["z"]))
                    res[tid] = (p["x"], p["y"], p["z"], StageBlockingEngine._facing_to_tilt(p.get("facing", "front")))
                return res

            if trans_end > trans_start + 1e-4 and t < trans_end:
                gap_dur = trans_end - trans_start
                res = {}
                for tid in track_ids:
                    d = defaults[tid]
                    p0 = prev_f.get_pos(tid, (d["x"], d["y"], d["z"]))
                    p1 = curr_f.get_pos(tid, (d["x"], d["y"], d["z"]))
                    delay = max(0.0, float(p1.get("delay", 0.0)))
                    # Clamp delay strictly inside the yellow dashed gap so 100% of devices finish by curr_f.start_time!
                    dev_start = min(trans_start + delay, trans_end - min(0.05, gap_dur * 0.5))
                    dev_dur = max(1e-4, trans_end - dev_start)
                    u = _smoothstep((t - dev_start) / dev_dur)
                    t0 = StageBlockingEngine._facing_to_tilt(p0.get("facing", "front"))
                    t1 = StageBlockingEngine._facing_to_tilt(p1.get("facing", "front"))
                    res[tid] = (
                        p0["x"] + (p1["x"] - p0["x"]) * u,
                        p0["y"] + (p1["y"] - p0["y"]) * u,
                        p0["z"] + (p1["z"] - p0["z"]) * u,
                        t0 + (t1 - t0) * u,
                    )
                return res

            if t < curr_f.start_time:
                res = {}
                for tid in track_ids:
                    d = defaults[tid]
                    p = prev_f.get_pos(tid, (d["x"], d["y"], d["z"]))
                    res[tid] = (p["x"], p["y"], p["z"], StageBlockingEngine._facing_to_tilt(p.get("facing", "front")))
                return res

            prev_f = curr_f

        last_f = ordered[-1]
        res = {}
        for tid in track_ids:
            d = defaults[tid]
            p = last_f.get_pos(tid, (d["x"], d["y"], d["z"]))
            res[tid] = (p["x"], p["y"], p["z"], StageBlockingEngine._facing_to_tilt(p.get("facing", "front")))
        return res
