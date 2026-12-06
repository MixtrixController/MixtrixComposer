"""
MixTrix Composer Project (.tcp) Data Model and Serialization:
- TrisukaProject
- TrackModel
- TimelineClipModel
- MarkerModel
- Autosave Manager
- Import / Export Bundle (.tcp archive)
"""

import copy
import json
import zlib
import zipfile
import os
import shutil
import time
import uuid
from typing import List, Dict, Any, Optional
from .device_config import DeviceType, UmbrellaDeviceConfig, UmbrellaV1DeviceConfig, LeviwandDeviceConfig, CostumeDeviceConfig
from .blocking import BlockingFormationClip

class MasterFXClip:
    """Global Master Effect overlaid across ALL devices simultaneously (Flash, Blackout, Fade Out/In)."""
    def __init__(
        self,
        fx_type: str = "flash",
        start_time: float = 0.0,
        duration: float = 0.5,
        color: tuple = (255, 255, 255),
        intensity: float = 1.0,
        label: Optional[str] = None,
        fx_id: Optional[str] = None,
    ):
        self.id = fx_id or str(uuid.uuid4())[:8]
        self.fx_type = fx_type  # "flash", "blackout", "fade_out", "fade_in"
        self.start_time = max(0.0, float(start_time))
        self.duration = max(0.05, float(duration))
        self.color = tuple(int(c) for c in color[:3])
        self.intensity = max(0.0, min(1.0, float(intensity)))
        default_lbls = {
            "flash": "Global Flash",
            "blackout": "Global Blackout",
            "fade_out": "Global Fade Out",
            "fade_in": "Global Fade In",
        }
        self.label = label or default_lbls.get(fx_type, "Master FX")

    @property
    def end_time(self) -> float:
        return self.start_time + self.duration

    def to_dict(self) -> Dict[str, Any]:
        return {
            "id": self.id,
            "fx_type": self.fx_type,
            "start_time": self.start_time,
            "duration": self.duration,
            "color": list(self.color),
            "intensity": self.intensity,
            "label": self.label,
        }

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> "MasterFXClip":
        c = data.get("color", [255, 255, 255])
        return cls(
            fx_type=str(data.get("fx_type", "flash")),
            start_time=float(data.get("start_time", 0.0)),
            duration=float(data.get("duration", 0.5)),
            color=tuple(int(v) for v in c) if isinstance(c, (list, tuple)) and len(c) >= 3 else (255, 255, 255),
            intensity=float(data.get("intensity", 1.0)),
            label=data.get("label"),
            fx_id=data.get("id"),
        )


class MarkerModel:
    def __init__(self, time_sec: float, label: str = "Cue", color: str = "#00a8ff", marker_id: str = None):
        self.id = marker_id or str(uuid.uuid4())[:8]
        self.time_sec = float(time_sec)
        self.label = label
        self.color = color

    def to_dict(self) -> Dict[str, Any]:
        return {
            "id": self.id,
            "time_sec": self.time_sec,
            "label": self.label,
            "color": self.color
        }

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> "MarkerModel":
        return cls(
            time_sec=data.get("time_sec", 0.0),
            label=data.get("label", "Cue"),
            color=data.get("color", "#00a8ff"),
            marker_id=data.get("id")
        )


class TimelineClipModel:
    def __init__(
        self,
        title: str,
        asset_type: str = "image", # "image", "video", "procedural"
        asset_path: str = "",
        start_time: float = 0.0,
        duration: float = 5.0,
        clip_id: str = None
    ):
        self.id = clip_id or str(uuid.uuid4())[:8]
        self.title = title
        self.asset_type = asset_type
        self.asset_path = asset_path
        self.start_time = float(start_time)
        self.duration = float(duration)
        self.offset_time = 0.0

        # Sizing parameters
        self.repeats = 1.0
        self.locked_aspect = True
        self.scale_x = 1.0
        self.scale_y = 1.0
        self.spacing = 0
        self.repeat_v = 1
        self.hoop_repeat_v = 3
        self.cyr_wheel_repeat_v = 5
        self.aerial_hoop_repeat_v = 8

        # Transformations
        self.rotation = 0 # 0, 90, 180, 270
        self.flip_h = False
        self.flip_v = False
        self.offset_x = 0
        self.offset_y = 0

        # Adjustments
        self.brightness = 1.0 # 0.0 to 1.0
        self.saturation = 1.0 # 0.0 (grayscale) to 2.0 (vivid)
        self.gamma = 2.2      # 0.1 to 3.0 (default 2.2)
        self.pov_stretch = 1.0 # 0.5 to 2.0 (POV Stretch for Leviwand)

        # Procedural Color & Speed Parameters
        self.recolor_enabled = False # Enable dynamic recoloring for animations
        self.color1 = (0, 229, 255) # RGB (Neon Cyan)
        is_monochrome_fx = (
            asset_type == "procedural"
            and any(k in (asset_path or "").lower() for k in ("flash", "dots", "pulse"))
        )
        self.color2 = (0, 0, 0) if is_monochrome_fx else (213, 0, 249) # RGB (Cyber Magenta or Off)
        self.speed = 1.0            # 0.1 to 10.0

        # Editable Geometric / Interactive Shockwave Parameters
        ap_l = (asset_path or "").lower()
        if "geo_triangle" in ap_l or "beat_reactor" in ap_l:
            _def_shape = "triangle"
        elif "geo_circle" in ap_l:
            _def_shape = "circle"
        elif "geo_hexagon" in ap_l:
            _def_shape = "hexagon"
        elif "interactive_ripple" in ap_l:
            _def_shape = "mixed"
        else:
            _def_shape = "square"
        self.geo_shape: str = _def_shape
        self.geo_echo: int = 4
        self.geo_tilt: float = 0.0
        self.geo_random_tilt: bool = False
        self.geo_center_x: float = 0.5
        self.geo_center_y: float = 0.5
        self.geo_auto_hop: bool = False

        # Text Animation Parameters
        self.text_content = "MixTrix"
        self.text_font = "arialbd.ttf"
        self.text_size = 40
        self.text_color = (0, 229, 255)
        self.text_anim_mode = "scroll_left_right" # "scroll_left_right", "scroll_right_left", "scroll_top_bottom", "scroll_bottom_top", "umbrella_ring"
        self.text_ring_row = 0                    # 0 to 32 (0=ujung payung, 16=tengah payung)
        self.text_bg_mode = "transparent"         # "transparent", "solid_black", "solid_color"
        self.text_bg_color = (0, 0, 0)

        # Transitions
        self.transition_type = None # None, "fade_in", "fade_out", "crossfade"
        self.transition_duration = 0.5

        # Image Motion / Assemble Animation (for static logos/images)
        self.image_anim_effect: str = "none"

        # Audio Reactive Mode (real-time bass brightness pulse)
        self.audio_reactive: bool = False
        self.audio_reactive_strength: float = 0.65

        # Auto Fade In / Fade Out per clip (default OFF)
        self.auto_fade_enabled: bool = False
        self.fade_in_dur: float = 0.5
        self.fade_out_dur: float = 0.5

        # Strobe / Flash & Hue Shift effects
        self.strobe_enabled: bool = False
        self.strobe_hz: float = 8.0
        self.hue_shift: int = 0 # 0 to 360 degrees
        self.reverse: bool = False  # Reverse playback (video/GIF/procedural)
        self.canvas_crop: Optional[List[float]] = None  # [x0, y0, x1, y1] normalized 0..1 (Owner Pro Multi-Device Canvas Mapping)
        self.canvas_mirror: bool = False  # Left-Right horizontal symmetry mirror (Owner Pro Canvas)
        self.canvas_rotation: float = 0.0  # -180..+180 deg material rotation (Owner Pro Canvas)
        self.canvas_meta: Optional[Dict[str, Any]] = None  # Per-clip saved Canvas Studio state for playhead re-editing

    @property
    def end_time(self) -> float:
        return self.start_time + self.duration

    @property
    def scale(self) -> float:
        return (getattr(self, "scale_x", 1.0) + getattr(self, "scale_y", 1.0)) / 2.0

    @scale.setter
    def scale(self, val: float):
        self.scale_x = float(val)
        self.scale_y = float(val)

    def to_dict(self) -> Dict[str, Any]:
        return {
            "id": self.id,
            "title": self.title,
            "asset_type": self.asset_type,
            "asset_path": self.asset_path,
            "start_time": self.start_time,
            "duration": self.duration,
            "offset_time": self.offset_time,
            "sizing": {
                "repeats": self.repeats,
                "locked_aspect": self.locked_aspect,
                "scale": self.scale,
                "scale_x": getattr(self, "scale_x", self.scale),
                "scale_y": getattr(self, "scale_y", self.scale),
                "spacing": self.spacing,
                "repeat_v": self.repeat_v,
                "hoop_repeat_v": self.hoop_repeat_v,
                "cyr_wheel_repeat_v": self.cyr_wheel_repeat_v,
                "aerial_hoop_repeat_v": self.aerial_hoop_repeat_v
            },
            "transformations": {
                "rotation": self.rotation,
                "flip_h": self.flip_h,
                "flip_v": self.flip_v,
                "offset_x": self.offset_x,
                "offset_y": self.offset_y
            },
            "adjustments": {
                "brightness": self.brightness,
                "saturation": float(getattr(self, "saturation", 1.0)),
                "gamma": self.gamma,
                "pov_stretch": getattr(self, "pov_stretch", 1.0),
                "recolor_enabled": getattr(self, "recolor_enabled", False),
                "color1": list(self.color1),
                "color2": list(self.color2),
                "speed": self.speed,
                "image_anim_effect": getattr(self, "image_anim_effect", "none"),
                "audio_reactive": bool(getattr(self, "audio_reactive", False)),
                "audio_reactive_strength": float(getattr(self, "audio_reactive_strength", 0.65)),
                "auto_fade_enabled": bool(getattr(self, "auto_fade_enabled", False)),
                "fade_in_dur": float(getattr(self, "fade_in_dur", 0.5)),
                "fade_out_dur": float(getattr(self, "fade_out_dur", 0.5)),
                "strobe_enabled": bool(getattr(self, "strobe_enabled", False)),
                "strobe_hz": float(getattr(self, "strobe_hz", 8.0)),
                "hue_shift": int(getattr(self, "hue_shift", 0)),
                "reverse": bool(getattr(self, "reverse", False)),
                "canvas_crop": list(self.canvas_crop) if getattr(self, "canvas_crop", None) else None,
                "canvas_mirror": bool(getattr(self, "canvas_mirror", False)),
                "canvas_rotation": float(getattr(self, "canvas_rotation", 0.0) or 0.0),
                "canvas_meta": copy.deepcopy(self.canvas_meta) if isinstance(getattr(self, "canvas_meta", None), dict) else None,
                "geo_shape": str(getattr(self, "geo_shape", "square") or "square"),
                "geo_echo": int(getattr(self, "geo_echo", 4) or 4),
                "geo_tilt": float(getattr(self, "geo_tilt", 0.0) or 0.0),
                "geo_random_tilt": bool(getattr(self, "geo_random_tilt", False)),
                "geo_center_x": float(getattr(self, "geo_center_x", 0.5)),
                "geo_center_y": float(getattr(self, "geo_center_y", 0.5)),
                "geo_auto_hop": bool(getattr(self, "geo_auto_hop", False)),
            },
            "text_settings": {
                "content": self.text_content,
                "font": self.text_font,
                "size": self.text_size,
                "color": list(self.text_color),
                "anim_mode": self.text_anim_mode,
                "ring_row": self.text_ring_row,
                "bg_mode": self.text_bg_mode,
                "bg_color": list(self.text_bg_color)
            },
            "transition": {
                "type": self.transition_type,
                "duration": self.transition_duration
            }
        }

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> "TimelineClipModel":
        clip = cls(
            title=data.get("title", "Clip"),
            asset_type=data.get("asset_type", "image"),
            asset_path=data.get("asset_path", ""),
            start_time=data.get("start_time", 0.0),
            duration=data.get("duration", 5.0),
            clip_id=data.get("id")
        )
        clip.offset_time = data.get("offset_time", 0.0)

        sizing = data.get("sizing", {})
        clip.repeats = sizing.get("repeats", 1.0)
        clip.locked_aspect = sizing.get("locked_aspect", True)
        clip.scale = sizing.get("scale", 1.0)
        clip.scale_x = sizing.get("scale_x", clip.scale)
        clip.scale_y = sizing.get("scale_y", clip.scale)
        clip.spacing = sizing.get("spacing", 0)
        clip.repeat_v = sizing.get("repeat_v", 1)
        clip.hoop_repeat_v = sizing.get("hoop_repeat_v", 3)
        clip.cyr_wheel_repeat_v = sizing.get("cyr_wheel_repeat_v", 5)
        clip.aerial_hoop_repeat_v = sizing.get("aerial_hoop_repeat_v", 8)

        trans = data.get("transformations", {})
        clip.rotation = trans.get("rotation", 0)
        clip.flip_h = trans.get("flip_h", False)
        clip.flip_v = trans.get("flip_v", False)
        clip.offset_x = trans.get("offset_x", 0)
        clip.offset_y = trans.get("offset_y", 0)

        adj = data.get("adjustments", {})
        clip.brightness = adj.get("brightness", 1.0)
        clip.saturation = float(adj.get("saturation", 1.0))
        clip.gamma = adj.get("gamma", 2.2)
        clip.pov_stretch = float(adj.get("pov_stretch", 1.0))
        clip.recolor_enabled = bool(adj.get("recolor_enabled", False))
        c1 = adj.get("color1", list(clip.color1))
        clip.color1 = tuple(int(v) for v in c1) if isinstance(c1, (list, tuple)) and len(c1) >= 3 else clip.color1
        c2 = adj.get("color2", list(clip.color2))
        clip.color2 = tuple(int(v) for v in c2) if isinstance(c2, (list, tuple)) and len(c2) >= 3 else clip.color2
        clip.speed = float(adj.get("speed", 1.0))
        clip.image_anim_effect = str(adj.get("image_anim_effect", "none") or "none")
        clip.audio_reactive = bool(adj.get("audio_reactive", False))
        clip.audio_reactive_strength = float(adj.get("audio_reactive_strength", 0.65))
        clip.auto_fade_enabled = bool(adj.get("auto_fade_enabled", False))
        clip.fade_in_dur = float(adj.get("fade_in_dur", 0.5))
        clip.fade_out_dur = float(adj.get("fade_out_dur", 0.5))
        clip.strobe_enabled = bool(adj.get("strobe_enabled", False))
        clip.strobe_hz = float(adj.get("strobe_hz", 8.0))
        clip.hue_shift = int(adj.get("hue_shift", 0))
        clip.reverse = bool(adj.get("reverse", False))
        cc = adj.get("canvas_crop", None)
        clip.canvas_crop = [float(v) for v in cc] if isinstance(cc, (list, tuple)) and len(cc) == 4 else None
        clip.canvas_mirror = bool(adj.get("canvas_mirror", False))
        clip.canvas_rotation = float(adj.get("canvas_rotation", 0.0) or 0.0)
        cm = adj.get("canvas_meta", None)
        clip.canvas_meta = copy.deepcopy(cm) if isinstance(cm, dict) else None
        if "geo_shape" in adj:
            clip.geo_shape = str(adj.get("geo_shape") or clip.geo_shape)
        clip.geo_echo = max(1, min(8, int(adj.get("geo_echo", getattr(clip, "geo_echo", 4)))))
        clip.geo_tilt = float(adj.get("geo_tilt", getattr(clip, "geo_tilt", 0.0)) or 0.0)
        clip.geo_random_tilt = bool(adj.get("geo_random_tilt", getattr(clip, "geo_random_tilt", False)))
        clip.geo_center_x = max(0.05, min(0.95, float(adj.get("geo_center_x", getattr(clip, "geo_center_x", 0.5)))))
        clip.geo_center_y = max(0.05, min(0.95, float(adj.get("geo_center_y", getattr(clip, "geo_center_y", 0.5)))))
        clip.geo_auto_hop = bool(adj.get("geo_auto_hop", getattr(clip, "geo_auto_hop", False)))

        tr = data.get("transition", {})
        clip.transition_type = tr.get("type", None)
        clip.transition_duration = tr.get("duration", 0.5)

        txt = data.get("text_settings", {})
        clip.text_content = txt.get("content", "MixTrix")
        clip.text_font = txt.get("font", "Arial")
        clip.text_size = int(txt.get("size", 40))
        tc = txt.get("color", [0, 229, 255])
        clip.text_color = tuple(int(v) for v in tc) if isinstance(tc, (list, tuple)) and len(tc) >= 3 else (0, 229, 255)
        clip.text_anim_mode = txt.get("anim_mode", "scroll_left_right")
        clip.text_ring_row = int(txt.get("ring_row", 0))
        clip.text_bg_mode = txt.get("bg_mode", "transparent")
        tbg = txt.get("bg_color", [0, 0, 0])
        clip.text_bg_color = tuple(int(v) for v in tbg) if isinstance(tbg, (list, tuple)) and len(tbg) >= 3 else (0, 0, 0)

        return clip

    def clone(self) -> "TimelineClipModel":
        """Creates an independent duplicate of this clip with a new unique ID."""
        cloned = TimelineClipModel.from_dict(self.to_dict())
        cloned.id = str(uuid.uuid4())[:8]
        return cloned


class TrackModel:
    def __init__(
        self,
        name: str,
        device_type: DeviceType = DeviceType.LEVIWAND,
        track_id: str = None
    ):
        self.id = track_id or str(uuid.uuid4())[:8]
        self.name = name
        self.device_type = device_type
        self.muted = False
        self.solo = False
        self.locked = False
        self.live_port: Optional[str] = None
        self.live_device_name: str = ""
        self.clips: List[TimelineClipModel] = []

    @property
    def led_count(self) -> int:
        if self.device_type == DeviceType.UMBRELLA:
            return UmbrellaDeviceConfig.TOTAL_LEDS    # 1352
        if self.device_type == DeviceType.UMBRELLA_V1:
            return UmbrellaV1DeviceConfig.TOTAL_LEDS  # 1832
        if self.device_type == DeviceType.COSTUME:
            return CostumeDeviceConfig.TOTAL_LEDS     # 320
        return LeviwandDeviceConfig.TOTAL_LEDS        # 58

    def add_clip(self, clip: TimelineClipModel, auto_trim: bool = True):
        self.clips.append(clip)
        if auto_trim:
            self.resolve_clip_overlaps(clip)
        else:
            self.clips.sort(key=lambda c: c.start_time)

    def resolve_clip_overlaps(self, active_clip: TimelineClipModel):
        """
        Anti-overlap & Auto-Trim / Auto-Cut (Overwrite) logic (Requirement 1):
        - If active_clip covers old_clip completely (or remaining duration < 0.1s) -> delete old_clip
        - If active_clip splits old_clip in the middle -> divide old_clip into 2 separate clips
        - If active_clip overlaps old_clip's right end -> trim old_clip right end to active_clip.start_time
        - If active_clip overlaps old_clip's left end -> shift old_clip.start_time to active_clip.end_time and shorten duration
        - NOTE: Transparent text clips (bg_mode == 'transparent') DO NOT overwrite background material
        """
        # Transparent text overlay does not cut background material underneath
        if getattr(active_clip, "asset_type", "") in ("text", "txt") and getattr(active_clip, "text_bg_mode", "transparent") == "transparent":
            self.clips.sort(key=lambda c: c.start_time)
            return

        c_start = active_clip.start_time
        c_end = active_clip.end_time

        clips_to_remove = []
        clips_to_add = []

        for old_clip in list(self.clips):
            if old_clip.id == active_clip.id:
                continue

            o_start = old_clip.start_time
            o_end = old_clip.end_time

            # Check overlap
            if c_start < o_end and c_end > o_start:
                # Case 1: active_clip covers old_clip completely
                if c_start <= o_start and c_end >= o_end:
                    clips_to_remove.append(old_clip)

                # Case 2: active_clip splits old_clip in the middle
                elif c_start > o_start and c_end < o_end:
                    left_dur = c_start - o_start
                    right_dur = o_end - c_end

                    if left_dur >= 0.1:
                        old_clip.duration = left_dur
                        if isinstance(getattr(old_clip, "canvas_meta", None), dict):
                            old_clip.canvas_meta["duration"] = round(left_dur, 3)
                    else:
                        clips_to_remove.append(old_clip)

                    if right_dur >= 0.1:
                        right_clip = TimelineClipModel.from_dict(old_clip.to_dict())
                        right_clip.id = str(uuid.uuid4())[:8]
                        right_clip.start_time = c_end
                        right_clip.duration = right_dur
                        spd_old = max(0.05, float(getattr(old_clip, "speed", 1.0))) if getattr(old_clip, "asset_type", "") in ("video", "animation") else 1.0
                        shift_mid = c_end - o_start
                        right_clip.offset_time = getattr(old_clip, "offset_time", 0.0) + shift_mid * spd_old
                        if isinstance(getattr(right_clip, "canvas_meta", None), dict):
                            old_gid = str(right_clip.canvas_meta.get("canvas_group_id") or "")
                            if old_gid:
                                # Deterministic split group ID so all device tracks in the same Canvas group stay grouped together!
                                right_clip.canvas_meta["canvas_group_id"] = f"{old_gid[:8]}s{int(round(c_end * 100))}"
                            right_clip.canvas_meta.setdefault("media_origin_start", o_start)
                            right_clip.canvas_meta["canvas_group_start"] = round(c_end, 3)
                            right_clip.canvas_meta["duration"] = round(right_dur, 3)
                            rkfs = list(right_clip.canvas_meta.get("media_keyframes") or [])
                            if rkfs:
                                shifted_rkfs = []
                                for mk in rkfs:
                                    mk_c = dict(mk)
                                    mk_c["rel_t"] = round(float(mk.get("rel_t", 0.0)) - shift_mid, 4)
                                    shifted_rkfs.append(mk_c)
                                right_clip.canvas_meta["media_keyframes"] = shifted_rkfs
                        clips_to_add.append(right_clip)

                # Case 3: active_clip overlaps old_clip's right end
                elif c_start > o_start and c_end >= o_end:
                    new_dur = c_start - o_start
                    if new_dur >= 0.1:
                        old_clip.duration = new_dur
                        if isinstance(getattr(old_clip, "canvas_meta", None), dict):
                            old_clip.canvas_meta["duration"] = round(new_dur, 3)
                    else:
                        clips_to_remove.append(old_clip)

                # Case 4: active_clip overlaps old_clip's left end
                elif c_start <= o_start and c_end < o_end:
                    new_dur = o_end - c_end
                    shift = c_end - o_start
                    if new_dur >= 0.1:
                        old_clip.start_time = c_end
                        old_clip.duration = new_dur
                        spd_old = max(0.05, float(getattr(old_clip, "speed", 1.0))) if getattr(old_clip, "asset_type", "") in ("video", "animation") else 1.0
                        old_clip.offset_time = getattr(old_clip, "offset_time", 0.0) + shift * spd_old
                        if isinstance(getattr(old_clip, "canvas_meta", None), dict):
                            old_clip.canvas_meta.setdefault("media_origin_start", o_start)
                            old_clip.canvas_meta["canvas_group_start"] = round(c_end, 3)
                            old_clip.canvas_meta["duration"] = round(new_dur, 3)
                            okfs = list(old_clip.canvas_meta.get("media_keyframes") or [])
                            if okfs:
                                shifted_okfs = []
                                for mk in okfs:
                                    mk_c = dict(mk)
                                    mk_c["rel_t"] = round(float(mk.get("rel_t", 0.0)) - shift, 4)
                                    shifted_okfs.append(mk_c)
                                old_clip.canvas_meta["media_keyframes"] = shifted_okfs
                    else:
                        clips_to_remove.append(old_clip)

        for c in clips_to_remove:
            if c in self.clips:
                self.clips.remove(c)

        for c in clips_to_add:
            self.clips.append(c)

        self.clips.sort(key=lambda c: c.start_time)

    def remove_clip(self, clip_id: str):
        self.clips = [c for c in self.clips if c.id != clip_id]

    def to_dict(self) -> Dict[str, Any]:
        return {
            "id": self.id,
            "name": self.name,
            "device_type": self.device_type.value,
            "muted": self.muted,
            "solo": self.solo,
            "locked": getattr(self, "locked", False),
            "live_port": getattr(self, "live_port", None),
            "live_device_name": str(getattr(self, "live_device_name", "") or ""),
            "clips": [c.to_dict() for c in self.clips]
        }

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> "TrackModel":
        dev_type = DeviceType(data.get("device_type", DeviceType.LEVIWAND.value))
        track = cls(
            name=data.get("name", "Track"),
            device_type=dev_type,
            track_id=data.get("id")
        )
        track.muted = data.get("muted", False)
        track.solo = data.get("solo", False)
        track.locked = data.get("locked", False)
        lp = data.get("live_port", None)
        track.live_port = str(lp).strip() if lp else None
        track.live_device_name = str(data.get("live_device_name", "") or "")
        track.clips = [TimelineClipModel.from_dict(c) for c in data.get("clips", [])]
        return track


class TrisukaProject:
    def __init__(self, name: str = "Untitled Project"):
        self.name = name
        self.version = "1.0.0"
        self.fps = 25
        self._total_duration: float = 600.0 # Dynamic baseline (auto-expands with no limit)
        self.start_range = 0.0
        self.end_range = 30.0
        self._manual_end_range = False
        self.auto_follow_pink = True
        self.playhead_time = 0.0
        self.audio_path: Optional[str] = None
        self.audio_duration: float = 0.0
        self.audio_start_time: float = 0.0
        self.video_path: Optional[str] = None
        self.original_file_path: Optional[str] = None

        self.tracks: List[TrackModel] = []
        self.markers: List[MarkerModel] = []
        self.blocking_formations: List[BlockingFormationClip] = []
        self.master_fx_clips: List[MasterFXClip] = []
        self.canvas_last_state: Dict[str, Any] = {}
        self.current_file_path: Optional[str] = None
        self.is_modified = False

        # Undo / Redo history stacks
        self.undo_stack: List[Dict[str, Any]] = []
        self.redo_stack: List[Dict[str, Any]] = []

    @property
    def total_duration(self) -> float:
        # Dynamic auto-expanding duration with no upper limit (tak terbatas)
        base = max(300.0, getattr(self, "_total_duration", 600.0))
        if self.audio_duration > 0:
            base = max(base, self.audio_start_time + self.audio_duration + 60.0)
        for t in self.tracks:
            for c in t.clips:
                base = max(base, c.end_time + 60.0)
        for m in self.markers:
            base = max(base, m.time_sec + 60.0)
        if self.playhead_time > base - 30.0:
            base = self.playhead_time + 120.0
        return base

    @total_duration.setter
    def total_duration(self, val: float):
        self._total_duration = max(60.0, float(val))

    @staticmethod
    def _pack_undo_state(state: Dict[str, Any]) -> bytes:
        return zlib.compress(json.dumps(state, separators=(",", ":")).encode("utf-8"), level=1)

    @staticmethod
    def _unpack_undo_state(raw: Any) -> Dict[str, Any]:
        if isinstance(raw, (bytes, bytearray)):
            return json.loads(zlib.decompress(raw).decode("utf-8"))
        return raw

    def push_undo_state(self, state: Optional[Dict[str, Any]] = None):
        if state is None:
            state = self.to_dict()
        packed = self._pack_undo_state(state)
        if self.undo_stack and self.undo_stack[-1] == packed:
            return  # Avoid redundant identical snapshots
        self.undo_stack.append(packed)
        if len(self.undo_stack) > 40:
            self.undo_stack.pop(0)
        self.redo_stack.clear()
        self.is_modified = True

    def undo(self) -> bool:
        if not self.undo_stack:
            return False
        current_packed = self._pack_undo_state(self.to_dict())
        self.redo_stack.append(current_packed)
        if len(self.redo_stack) > 40:
            self.redo_stack.pop(0)
        prev_state = self._unpack_undo_state(self.undo_stack.pop())
        self._restore_from_dict(prev_state)
        return True

    def redo(self) -> bool:
        if not self.redo_stack:
            return False
        current_packed = self._pack_undo_state(self.to_dict())
        self.undo_stack.append(current_packed)
        if len(self.undo_stack) > 40:
            self.undo_stack.pop(0)
        next_state = self._unpack_undo_state(self.redo_stack.pop())
        self._restore_from_dict(next_state)
        return True

    def _restore_from_dict(self, data: Dict[str, Any]):
        self.name = data.get("name", self.name)
        self.fps = data.get("fps", 25)
        self._total_duration = data.get("total_duration", 600.0)
        self.start_range = data.get("start_range", 0.0)
        self.end_range = data.get("end_range", 30.0)
        self._manual_end_range = bool(data.get("manual_end_range", False))
        self.auto_follow_pink = bool(data.get("auto_follow_pink", True))
        self.playhead_time = data.get("playhead_time", 0.0)
        self.audio_path = data.get("audio_path")
        self.audio_duration = data.get("audio_duration", 0.0)
        self.audio_start_time = data.get("audio_start_time", 0.0)
        self.video_path = data.get("video_path")
        self.tracks = [TrackModel.from_dict(t) for t in data.get("tracks", [])]
        for t in self.tracks:
            t.project = self
        self.markers = [MarkerModel.from_dict(m) for m in data.get("markers", [])]
        self.blocking_formations = [BlockingFormationClip.from_dict(b) for b in data.get("blocking_formations", [])]
        self.master_fx_clips = [MasterFXClip.from_dict(x) for x in data.get("master_fx_clips", [])]
        self.canvas_last_state = dict(data.get("canvas_last_state", {}) or {})
        self.is_modified = True

    def get_last_clip_end_time(self) -> float:
        """Finds the maximum end_time across all clips in all tracks."""
        max_end = 0.0
        for t in self.tracks:
            for c in t.clips:
                if c.end_time > max_end:
                    max_end = c.end_time
        return max_end

    def auto_update_end_range(self, respect_manual: bool = True, force: bool = False):
        """Grow-only auto alignment for the pink ending range handle (extends forward, NEVER shrinks backward)."""
        if not force and not getattr(self, "auto_follow_pink", True):
            return
        if not force and respect_manual and getattr(self, "_manual_end_range", False):
            return
        last_t = self.get_last_clip_end_time()
        if last_t > self.end_range:
            self.end_range = max(last_t, self.start_range + 0.2)
            if self.end_range > self.total_duration - 2.0:
                self.total_duration = max(self.total_duration, self.end_range + 10.0)

    def sync_end_range_after_edit(self):
        """
        Grow-only sync for pink end_range when Follow Pink is enabled:
        - If clips grow beyond current end_range, pink end_range extends to match.
        - Deleting or shortening clips NEVER shrinks pink end_range (only manual handle drag shrinks it).
        """
        if not getattr(self, "auto_follow_pink", True):
            return
        last_t = self.get_last_clip_end_time()
        if last_t > self.end_range:
            self.end_range = max(last_t, self.start_range + 0.2)
            if self.end_range > self.total_duration - 2.0:
                self.total_duration = max(self.total_duration, self.end_range + 10.0)

    def _insert_track_in_type_group(self, track: TrackModel) -> None:
        """Inserts `track` right after the last existing track of the same group so groups never interleave."""
        tgt_gk = self._track_group_key(track)
        last_same_idx = -1
        for i, existing in enumerate(self.tracks):
            if self._track_group_key(existing) == tgt_gk:
                last_same_idx = i
        if last_same_idx >= 0:
            self.tracks.insert(last_same_idx + 1, track)
        else:
            self.tracks.append(track)

    def duplicate_track(self, track_id: str) -> Optional[TrackModel]:
        """Duplicates an existing track and all its clips with smart auto-increment naming (e.g. Payung 1 -> Payung 2)."""
        orig = next((t for t in self.tracks if t.id == track_id), None)
        if not orig:
            return None

        self.push_undo_state()
        import re
        existing_names = {t.name.strip().lower() for t in self.tracks}
        m = re.match(r"^(.*?)(\d+)\s*$", orig.name.strip())
        if m:
            prefix = m.group(1)
            num = int(m.group(2)) + 1
            while f"{prefix}{num}".strip().lower() in existing_names:
                num += 1
            new_name = f"{prefix}{num}"
        else:
            base = orig.name.strip()
            num = 2
            while f"{base} {num}".strip().lower() in existing_names:
                num += 1
            new_name = f"{base} {num}"
        new_track = TrackModel(name=new_name, device_type=orig.device_type)
        new_track.project = self
        
        for c in orig.clips:
            cloned = TimelineClipModel.from_dict(c.to_dict())
            cloned.id = str(uuid.uuid4())[:8]
            new_track.clips.append(cloned)

        self._insert_track_in_type_group(new_track)
        self.auto_update_end_range()
        self.is_modified = True
        return new_track

    def add_track(self, name: str, device_type: DeviceType) -> TrackModel:
        self.push_undo_state()
        track = TrackModel(name=name, device_type=device_type)
        track.project = self
        self._insert_track_in_type_group(track)
        self.is_modified = True
        return track

    def remove_track(self, track_id: str):
        self.push_undo_state()
        self.tracks = [t for t in self.tracks if t.id != track_id]
        self.is_modified = True

    @staticmethod
    def _track_group_key(track: TrackModel):
        if track.device_type in (DeviceType.UMBRELLA, DeviceType.UMBRELLA_V1):
            return DeviceType.UMBRELLA
        return track.device_type

    def move_track_to(self, track_id: str, target_track_id: str, insert_after: bool = False) -> bool:
        """
        Reorders `track_id` relative to `target_track_id` (above/below).
        If both share a device group, reorders within that group; if across different groups,
        reorders the source track's group relative to the target group. Pushes undo state.
        """
        src = next((t for t in self.tracks if t.id == track_id), None)
        tgt = next((t for t in self.tracks if t.id == target_track_id), None)
        if src is None or tgt is None or src is tgt:
            return False

        src_grp = self._track_group_key(src)
        tgt_grp = self._track_group_key(tgt)

        # Build canonical grouped track lists preserving current group & intra-group order
        grp_order = []
        by_grp: Dict[Any, List[TrackModel]] = {}
        for t in self.tracks:
            gk = self._track_group_key(t)
            if gk not in by_grp:
                grp_order.append(gk)
                by_grp[gk] = []
            by_grp[gk].append(t)

        if src_grp == tgt_grp:
            lst = by_grp[src_grp]
            lst.remove(src)
            tgt_pos = lst.index(tgt)
            if insert_after:
                tgt_pos += 1
            lst.insert(tgt_pos, src)
        else:
            grp_order.remove(src_grp)
            t_pos = grp_order.index(tgt_grp)
            if insert_after:
                t_pos += 1
            grp_order.insert(t_pos, src_grp)

        new_tracks = []
        for gk in grp_order:
            new_tracks.extend(by_grp[gk])
        if new_tracks == self.tracks:
            return False

        self.push_undo_state()
        self.tracks = new_tracks
        self.is_modified = True
        return True

    def move_track_step(self, track_id: str, delta: int) -> bool:
        """Moves `track_id` one slot up (delta=-1) or down (delta=+1) within its group."""
        src = next((t for t in self.tracks if t.id == track_id), None)
        if src is None or delta == 0:
            return False
        gk = self._track_group_key(src)
        same_grp = [t for t in self.tracks if self._track_group_key(t) == gk]
        idx = same_grp.index(src)
        new_idx = idx + (-1 if delta < 0 else 1)
        if not (0 <= new_idx < len(same_grp)):
            return False
        return self.move_track_to(track_id, same_grp[new_idx].id, insert_after=(delta > 0))

    def add_marker(self, time_sec: float, label: str = "Cue") -> MarkerModel:
        self.push_undo_state()
        marker = MarkerModel(time_sec=time_sec, label=label)
        self.markers.append(marker)
        self.markers.sort(key=lambda m: m.time_sec)
        self.is_modified = True
        return marker

    def remove_marker(self, marker_id: str):
        self.push_undo_state()
        self.markers = [m for m in self.markers if m.id != marker_id]
        self.is_modified = True

    def clear_all_markers(self):
        self.push_undo_state()
        self.markers.clear()
        self.is_modified = True

    def to_dict(self) -> Dict[str, Any]:
        ap = os.path.abspath(self.audio_path) if self.audio_path else None
        vp = os.path.abspath(self.video_path) if getattr(self, "video_path", None) else None
        return {
            "name": self.name,
            "version": self.version,
            "fps": self.fps,
            "total_duration": self.total_duration,
            "start_range": self.start_range,
            "end_range": self.end_range,
            "manual_end_range": bool(getattr(self, "_manual_end_range", False)),
            "auto_follow_pink": bool(getattr(self, "auto_follow_pink", True)),
            "playhead_time": self.playhead_time,
            "audio_path": ap,
            "audio_duration": self.audio_duration,
            "audio_start_time": getattr(self, "audio_start_time", 0.0),
            "video_path": vp,
            "tracks": [t.to_dict() for t in self.tracks],
            "markers": [m.to_dict() for m in self.markers],
            "blocking_formations": [b.to_dict() for b in getattr(self, "blocking_formations", [])],
            "master_fx_clips": [x.to_dict() for x in getattr(self, "master_fx_clips", [])],
            "canvas_last_state": dict(getattr(self, "canvas_last_state", {}) or {}),
        }

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> "TrisukaProject":
        project = cls(name=data.get("name", "Untitled Project"))
        project.version = data.get("version", "1.0.0")
        project.fps = data.get("fps", 25)
        project.total_duration = data.get("total_duration", 60.0)
        project.start_range = data.get("start_range", 0.0)
        project.end_range = data.get("end_range", 30.0)
        project._manual_end_range = bool(data.get("manual_end_range", False))
        project.auto_follow_pink = bool(data.get("auto_follow_pink", True))
        project.playhead_time = data.get("playhead_time", 0.0)
        project.audio_path = data.get("audio_path")
        project.audio_duration = data.get("audio_duration", 0.0)
        project.audio_start_time = data.get("audio_start_time", 0.0)
        project.video_path = data.get("video_path")
        project.original_file_path = data.get("original_file_path")

        project.tracks = [TrackModel.from_dict(t) for t in data.get("tracks", [])]
        for t in project.tracks:
            t.project = project
        project.markers = [MarkerModel.from_dict(m) for m in data.get("markers", [])]
        project.blocking_formations = [BlockingFormationClip.from_dict(b) for b in data.get("blocking_formations", [])]
        project.master_fx_clips = [MasterFXClip.from_dict(x) for x in data.get("master_fx_clips", [])]
        project.canvas_last_state = dict(data.get("canvas_last_state", {}) or {})
        return project

    def save_to_tcp(self, file_path: str, bundle_assets: bool = True, is_autosave: bool = False):
        """
        Saves project to .tcp format (ZIP compressed archive with project.json and bundled assets).
        Defaults to bundle_assets=True so .tcp projects are 100% self-contained and shareable.
        When is_autosave=True, preserves self.current_file_path and self.is_modified.
        """
        temp_zip = file_path + ".tmp"
        with zipfile.ZipFile(temp_zip, "w", zipfile.ZIP_DEFLATED) as zf:
            project_data = self.to_dict()
            
            # If bundling assets, copy local images, custom bin files, and audio into assets/ inside zip
            if bundle_assets:
                for t in project_data.get("tracks", []):
                    for c in t.get("clips", []):
                        orig_path = c.get("asset_path")
                        if orig_path and os.path.exists(orig_path):
                            fname = os.path.basename(orig_path)
                            cid = c.get("id", "c")
                            arcname = f"assets/{cid}_{fname}"
                            try:
                                zf.write(orig_path, arcname)
                                c["asset_path"] = arcname
                            except Exception as e:
                                print(f"Warning bundling clip asset {orig_path}: {e}")

                if self.audio_path and os.path.exists(self.audio_path):
                    afname = os.path.basename(self.audio_path)
                    arcname = f"assets/audio_{afname}"
                    try:
                        zf.write(self.audio_path, arcname)
                        project_data["audio_path"] = arcname
                    except Exception as e:
                        print(f"Warning bundling audio {self.audio_path}: {e}")

                vpath = getattr(self, "video_path", None)
                if vpath and os.path.exists(vpath):
                    vfname = os.path.basename(vpath)
                    arcname_v = f"assets/video_{vfname}"
                    try:
                        zf.write(vpath, arcname_v)
                        project_data["video_path"] = arcname_v
                    except Exception as e:
                        print(f"Warning bundling video {vpath}: {e}")

            if is_autosave:
                project_data["original_file_path"] = self.current_file_path

            zf.writestr("project.json", json.dumps(project_data, indent=2))

        if os.path.exists(file_path):
            # Auto-Backup: keep 1-step .bak.mtcp safety copy before overwriting user project
            if not is_autosave:
                try:
                    base_no_ext, ext = os.path.splitext(file_path)
                    bak_path = f"{base_no_ext}.bak{ext or '.mtcp'}"
                    shutil.copy2(file_path, bak_path)
                except Exception as e_bak:
                    print(f"Warning creating backup file: {e_bak}")
            try:
                os.remove(file_path)
            except Exception:
                pass
        os.rename(temp_zip, file_path)
        if not is_autosave:
            self.current_file_path = file_path
            self.is_modified = False

    @classmethod
    def load_from_tcp(cls, file_path: str, extract_dir: Optional[str] = None) -> "TrisukaProject":
        """
        Loads project from .tcp file. Automatically unpacks bundled assets into app cache folder
        instead of cluttering the project directory.
        """
        if extract_dir is None:
            base_name = os.path.splitext(os.path.basename(file_path))[0]
            app_data = os.environ.get("LOCALAPPDATA", os.path.expanduser("~"))
            extract_dir = os.path.join(app_data, "Mixtrix Composer", "cache", f"{base_name}_assets")

        with zipfile.ZipFile(file_path, "r") as zf:
            raw_json = zf.read("project.json").decode("utf-8")
            data = json.loads(raw_json)

            # Check if archive contains bundled assets
            has_bundled = any(item.startswith("assets/") for item in zf.namelist())
            if has_bundled:
                os.makedirs(extract_dir, exist_ok=True)
                for item in zf.namelist():
                    if item.startswith("assets/"):
                        zf.extract(item, extract_dir)
                        target_full = os.path.abspath(os.path.join(extract_dir, item))
                        for t in data.get("tracks", []):
                            for c in t.get("clips", []):
                                if c.get("asset_path") == item:
                                    c["asset_path"] = target_full
                        if data.get("audio_path") == item:
                            data["audio_path"] = target_full
                        if data.get("video_path") == item:
                            data["video_path"] = target_full

        project = cls.from_dict(data)
        project.current_file_path = file_path
        project.is_modified = False
        return project


class AutosaveManager:
    def __init__(self, autosave_dir: Optional[str] = None, max_snapshots: int = 12):
        if not autosave_dir:
            app_data = os.environ.get("LOCALAPPDATA", os.path.expanduser("~"))
            autosave_dir = os.path.join(app_data, "Mixtrix Composer", "autosave")
        self.autosave_dir = autosave_dir
        self.max_snapshots = max_snapshots
        self._meta_file = os.path.join(self.autosave_dir, "last_session.json")
        os.makedirs(self.autosave_dir, exist_ok=True)

    def trigger_autosave(self, project: TrisukaProject) -> str:
        now = time.time()
        ms = int((now - int(now)) * 1000)
        timestamp_str = f"{time.strftime('%Y%m%d_%H%M%S', time.localtime(now))}_{ms:03d}"
        raw_name = project.name or "Untitled_Project"
        if raw_name.lower().startswith("autosave_"):
            raw_name = "Untitled_Project"
        safe_name = "".join(c if c.isalnum() else "_" for c in raw_name).strip("_") or "Project"
        fname = f"autosave_{safe_name}_{timestamp_str}.mtcp"
        save_path = os.path.join(self.autosave_dir, fname)
        project.save_to_tcp(save_path, bundle_assets=False, is_autosave=True)
        try:
            meta = {
                "filename": fname,
                "path": save_path,
                "project_name": project.name,
                "original_file_path": project.current_file_path,
                "mtime": os.path.getmtime(save_path),
                "time": time.strftime("%Y-%m-%d %H:%M:%S", time.localtime(now)),
            }
            tmp_meta = self._meta_file + ".tmp"
            with open(tmp_meta, "w", encoding="utf-8") as mf:
                json.dump(meta, mf, indent=2)
            os.replace(tmp_meta, self._meta_file)
        except Exception:
            pass
        self._prune_snapshots()
        return save_path

    def list_autosaves(self) -> List[Dict[str, str]]:
        """Returns list of autosaves sorted strictly by modification time (newest first)."""
        if not os.path.exists(self.autosave_dir):
            return []
        entries = []
        for f in os.listdir(self.autosave_dir):
            if not f.endswith((".mtcp", ".tcp")):
                continue
            path = os.path.join(self.autosave_dir, f)
            try:
                st = os.stat(path)
                mtime = st.st_mtime
                mtime_ns = getattr(st, "st_mtime_ns", int(mtime * 1e9))
            except OSError:
                continue
            time_str = time.strftime("%Y-%m-%d %H:%M:%S", time.localtime(mtime))
            entries.append((
                mtime_ns,
                {
                    "filename": f,
                    "path": path,
                    "time": time_str,
                },
            ))
        entries.sort(key=lambda x: x[0], reverse=True)
        return [item for _, item in entries]

    def get_latest_autosave(self) -> Optional[Dict[str, str]]:
        """Returns the exact most recent session snapshot (guaranteed newest across all project names)."""
        if os.path.exists(self._meta_file):
            try:
                with open(self._meta_file, "r", encoding="utf-8") as mf:
                    meta = json.load(mf)
                p = meta.get("path", "")
                if p and os.path.exists(p):
                    snaps = self.list_autosaves()
                    if snaps and os.path.getmtime(snaps[0]["path"]) > os.path.getmtime(p) + 0.5:
                        return snaps[0]
                    return {
                        "filename": meta.get("filename") or os.path.basename(p),
                        "path": p,
                        "time": meta.get("time") or time.strftime("%Y-%m-%d %H:%M:%S", time.localtime(os.path.getmtime(p))),
                        "project_name": meta.get("project_name") or "",
                    }
            except Exception:
                pass
        snaps = self.list_autosaves()
        return snaps[0] if snaps else None

    def _prune_snapshots(self):
        autosaves = self.list_autosaves()
        if len(autosaves) > self.max_snapshots:
            for old in autosaves[self.max_snapshots:]:
                try:
                    os.remove(old["path"])
                except Exception:
                    pass


class ProjectTemplateManager:
    """Saves & loads reusable show templates (device tracks + 3D blocking formations, zero clips)."""

    @staticmethod
    def get_templates_dir() -> str:
        base = os.environ.get("LOCALAPPDATA") or os.path.expanduser("~")
        d = os.path.join(base, "Mixtrix Composer", "templates")
        os.makedirs(d, exist_ok=True)
        return d

    @classmethod
    def save_template(cls, project: TrisukaProject, template_name: str) -> str:
        clean = "".join(c if (c.isalnum() or c in " _-") else "_" for c in (template_name or "Template")).strip() or "Template"
        data = project.to_dict()
        data["name"] = clean
        data["audio_path"] = None
        data["audio_duration"] = 0.0
        data["markers"] = []
        data["master_fx_clips"] = []
        for t in data.get("tracks", []):
            t["clips"] = []
        out_path = os.path.join(cls.get_templates_dir(), f"{clean}.mttpl")
        with open(out_path, "w", encoding="utf-8") as f:
            json.dump(data, f, indent=2)
        return out_path

    @classmethod
    def list_templates(cls) -> List[Dict[str, str]]:
        d = cls.get_templates_dir()
        res = []
        for fn in sorted(os.listdir(d)):
            if fn.lower().endswith(".mttpl"):
                res.append({"name": fn[:-6], "path": os.path.join(d, fn)})
        return res

    @classmethod
    def load_template(cls, path: str) -> TrisukaProject:
        with open(path, "r", encoding="utf-8") as f:
            data = json.load(f)
        proj = TrisukaProject.from_dict(data)
        proj.current_file_path = None
        proj.is_modified = False
        return proj


class CustomPresetManager:
    """Persists user's custom favorite clip combos (material + color + strobe + reactive + fade + reverse)."""

    @staticmethod
    def get_presets_path() -> str:
        base = os.environ.get("LOCALAPPDATA") or os.path.expanduser("~")
        d = os.path.join(base, "Mixtrix Composer")
        os.makedirs(d, exist_ok=True)
        return os.path.join(d, "custom_presets.json")

    @classmethod
    def list_presets(cls) -> List[Dict[str, Any]]:
        p = cls.get_presets_path()
        if not os.path.exists(p):
            return []
        try:
            data = json.load(open(p, "r", encoding="utf-8"))
            return data if isinstance(data, list) else []
        except Exception:
            return []

    @classmethod
    def save_combo_as_preset(cls, clips_data: List[Dict[str, Any]], preset_name: str) -> Dict[str, Any]:
        """Saves 1 or MANY selected clips (preserving exact relative gaps, durations & multi-device track offsets) as a Preset Combo."""
        if not clips_data:
            return {}
        presets = cls.list_presets()
        min_start = min(float(cd.get("start_time", 0.0)) for cd in clips_data)
        min_toff = min(int(cd.get("_track_offset", 0)) for cd in clips_data)
        norm_clips = []
        max_end = 0.0
        max_toff = 0
        for cd in clips_data:
            c = dict(cd)
            rel_s = max(0.0, round(float(c.get("start_time", 0.0)) - min_start, 3))
            dur = max(0.05, round(float(c.get("duration", 5.0)), 3))
            toff = max(0, int(c.get("_track_offset", 0)) - min_toff)
            c["start_time"] = rel_s
            c["duration"] = dur
            c["_track_offset"] = toff
            c.pop("id", None)
            norm_clips.append(c)
            max_end = max(max_end, rel_s + dur)
            max_toff = max(max_toff, toff)

        first = dict(norm_clips[0])
        clean_name = (preset_name or first.get("title") or "Preset Combo").strip()
        entry = dict(first)
        entry["preset_name"] = clean_name
        entry["title"] = clean_name
        entry["id"] = str(uuid.uuid4())[:8]
        entry["is_combo"] = True
        entry["clips"] = norm_clips
        entry["clip_count"] = len(norm_clips)
        entry["track_span"] = max_toff + 1
        entry["total_duration"] = round(max_end, 2)

        presets = [x for x in presets if x.get("preset_name") != clean_name]
        presets.insert(0, entry)
        with open(cls.get_presets_path(), "w", encoding="utf-8") as f:
            json.dump(presets[:50], f, indent=2)
        return entry

    @classmethod
    def save_clip_as_preset(cls, clip: TimelineClipModel, preset_name: str) -> Dict[str, Any]:
        return cls.save_combo_as_preset([clip.to_dict()], preset_name)

    @classmethod
    def delete_preset(cls, preset_name: str):
        presets = [x for x in cls.list_presets() if x.get("preset_name") != preset_name]
        with open(cls.get_presets_path(), "w", encoding="utf-8") as f:
            json.dump(presets, f, indent=2)
