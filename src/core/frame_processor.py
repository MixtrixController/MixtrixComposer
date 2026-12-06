"""
Frame Processor for MixTrix Composer:
- Unified Color Pipeline (Gamma Correction LUT & Brightness Limiting)
- In-Memory RAM Buffer Byte Mapping for LED Payung (1,352 LEDs, 33-row zig-zag, 4,056 bytes/frame)
- In-Memory RAM Buffer Byte Mapping for Leviwand (58 LEDs vertical array, 174 bytes/slice)
- Leviwand Dual-Format POV Buffer Extractor (Paket A Orbit Tegak 120x58 + Paket B Spin 360 Polar 120x58)
- Video & Animation Frame Decoders (.mp4, .gif, .webm, .mov, .bin)
- Real-time sampling for preview simulation
"""

import os
import math
import struct
import threading
from collections import OrderedDict

# Limit FFmpeg capture thread pool to 2 threads per VideoCapture (cuts 1080p virtual RAM by ~8x while decoding >300 FPS!)
os.environ.setdefault("OPENCV_FFMPEG_CAPTURE_OPTIONS", "threads;2")

import numpy as np
import cv2
from typing import List, Tuple, Optional, Dict, Any
from .device_config import DeviceType, UmbrellaDeviceConfig, UmbrellaV1DeviceConfig, LeviwandDeviceConfig, CostumeDeviceConfig, is_umbrella_device

def _detect_optimal_video_lru_max() -> int:
    """Caps in-memory video ring buffer dynamically on low-RAM laptops (<6 GB) to prevent OS paging/stutter."""
    if os.name == "nt":
        try:
            import ctypes
            class _MEMSTATUSEX(ctypes.Structure):
                _fields_ = [
                    ("dwLength", ctypes.c_ulong),
                    ("dwMemoryLoad", ctypes.c_ulong),
                    ("ullTotalPhys", ctypes.c_ulonglong),
                    ("ullAvailPhys", ctypes.c_ulonglong),
                    ("ullTotalPageFile", ctypes.c_ulonglong),
                    ("ullAvailPageFile", ctypes.c_ulonglong),
                    ("ullTotalVirtual", ctypes.c_ulonglong),
                    ("ullAvailVirtual", ctypes.c_ulonglong),
                    ("ullAvailExtendedVirtual", ctypes.c_ulonglong),
                ]
            st = _MEMSTATUSEX()
            st.dwLength = ctypes.sizeof(_MEMSTATUSEX)
            if ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(st)):
                if int(st.ullTotalPhys) < 6 * 1024 * 1024 * 1024:
                    return 750
        except Exception:
            pass
    return 1500


class FrameProcessor:
    _video_caps: Dict[str, cv2.VideoCapture] = {}
    _video_meta: Dict[str, Dict[str, Any]] = {}
    _video_last_frame: Dict[str, int] = {}
    _video_last_rgb: Dict[str, np.ndarray] = {}
    _video_frame_lru: "OrderedDict[Tuple[str, int], np.ndarray]" = OrderedDict()
    _VIDEO_LRU_MAX: int = _detect_optimal_video_lru_max()
    _video_lru_lock = threading.Lock()
    _video_cap_lock = threading.Lock()
    _video_path_locks: Dict[str, threading.Lock] = {}
    _prewarming_videos: set = set()
    _prewarmed_done: set = set()
    _prewarm_cancel: set = set()
    _prewarm_threads: Dict[str, threading.Thread] = {}
    _prefetch_windows: set = set()
    _prewarm_sem = threading.Semaphore(1)
    _prefetch_sem = threading.Semaphore(1)
    _prefetch_active: int = 0
    _video_duration_cache: Dict[str, Tuple[float, float]] = {}
    _UMBRELLA_IDX_CACHE: Dict[Tuple[int, int], np.ndarray] = {}
    _COSTUME_IDX_CACHE: Dict[Tuple[int, int], np.ndarray] = {}
    _gif_cache: "OrderedDict[str, List[np.ndarray]]" = OrderedDict()
    _GIF_CACHE_MAX_FILES: int = 8
    _image_cache: Dict[str, Tuple[float, np.ndarray]] = {}
    _bin_cache: Dict[str, Tuple[float, bytes, int, int, int, int]] = {}
    _recolor_lut_cache: Dict[Tuple[Tuple[int, int, int], Tuple[int, int, int]], np.ndarray] = {}
    _canvas_xform_cache: Dict[Tuple[int, bool, float], np.ndarray] = {}

    @staticmethod
    def _init_umbrella_coords():
        norm_y = []
        norm_x = []
        is_p1_list = []
        max_cols = max(UmbrellaDeviceConfig.ROW_COUNTS)
        total_rows = UmbrellaDeviceConfig.TOTAL_ROWS
        for row_idx, num_leds in enumerate(UmbrellaDeviceConfig.ROW_COUNTS):
            # Physical Payung LED wiring starts from bottom rim (Row 0) up to dome tip (Row 32)
            # Invert vertical mapping so visual content is right-side up on physical hardware
            ny = (total_rows - 1 - row_idx) / (total_rows - 1) if total_rows > 1 else 0.0
            row_width_ratio = num_leds / max_cols
            x_span = row_width_ratio
            x_start = (1.0 - x_span) / 2.0
            x_step = (x_span / (num_leds - 1)) if num_leds > 1 else 0.0
            col_indices = list(range(num_leds))
            if row_idx % 2 == 1:
                col_indices = list(reversed(col_indices))
            is_p1 = (row_idx < 23) # P1: Rows 0..22 (990 LEDs), P2: Rows 23..32 (362 LEDs)
            for col in col_indices:
                nx = x_start + col * x_step
                norm_y.append(ny)
                norm_x.append(nx)
                is_p1_list.append(is_p1)
        return (
            np.array(norm_y, dtype=np.float32), 
            np.array(norm_x, dtype=np.float32),
            np.array(is_p1_list, dtype=bool)
        )

    @staticmethod
    def _init_spin_coords():
        # Vectorized polar grid generator via NumPy broadcasting (0 Python loops)
        c = np.arange(120, dtype=np.float32)[:, None]
        l = np.arange(58, dtype=np.float32)[None, :]
        theta = (c / 120.0) * (2.0 * np.pi)
        r_norm = (28.5 - l) / 28.5
        px_arr = np.clip(np.round(119.5 + r_norm * 119.5 * np.sin(theta)), 0, 239).astype(np.int32)
        py_arr = np.clip(np.round(119.5 + r_norm * 119.5 * np.cos(theta)), 0, 239).astype(np.int32)
        return px_arr, py_arr

    @staticmethod
    def _init_costume_coords():
        pts = CostumeDeviceConfig.get_led_positions()
        # Map nx in [-0.80, +0.80] -> [0.03, 0.97], ny in [-1.0, +1.0] (bottom=-1, top=+1) -> image [0.98, 0.02]
        nx_arr = np.array([max(0.02, min(0.98, 0.5 + (p[0] / 0.80) * 0.47)) for p in pts], dtype=np.float32)
        ny_arr = np.array([max(0.02, min(0.98, 0.5 - p[1] * 0.48)) for p in pts], dtype=np.float32)
        return ny_arr, nx_arr

    @staticmethod
    def _init_umbrella_v1_coords():
        pts = UmbrellaV1DeviceConfig.get_led_positions()
        dead_mask = UmbrellaV1DeviceConfig.get_dead_mask().copy()
        nx_arr = np.clip(np.array([(p[0] + 1.0) * 0.5 for p in pts], dtype=np.float32), 0.0, 1.0)
        ny_arr = np.clip(np.array([(1.0 - p[1]) * 0.5 for p in pts], dtype=np.float32), 0.0, 1.0)
        is_p1 = np.zeros(len(pts), dtype=bool)
        is_p1[:UmbrellaV1DeviceConfig.NUM_P1] = True
        return ny_arr, nx_arr, is_p1, dead_mask

    _UMBRELLA_NORM_Y, _UMBRELLA_NORM_X, _UMBRELLA_IS_P1 = _init_umbrella_coords()
    _UMBRELLA_V1_NORM_Y, _UMBRELLA_V1_NORM_X, _UMBRELLA_V1_IS_P1, _UMBRELLA_V1_DEAD_MASK = _init_umbrella_v1_coords()
    _UMBRELLA_V1_IDX_CACHE: Dict[Tuple[int, int, bool], np.ndarray] = {}
    _COSTUME_NORM_Y, _COSTUME_NORM_X = _init_costume_coords()
    _SPIN_SAMPLE_PX, _SPIN_SAMPLE_PY = _init_spin_coords()

    _LUT_CACHE: Dict[Tuple[float, float], np.ndarray] = {}

    @staticmethod
    def create_gamma_lut(gamma_val: float = 2.2, brightness: float = 1.0) -> np.ndarray:
        """
        Creates Gamma Correction Lookup Table with Brightness factor (NumPy Vectorized LUT).
        gamma_val: e.g. 2.2 (default)
        brightness: 0.0 to 1.0
        """
        key = (round(float(gamma_val), 2), round(float(brightness), 2))
        if key in FrameProcessor._LUT_CACHE:
            return FrameProcessor._LUT_CACHE[key]

        gv = max(0.1, key[0])
        br = max(0.0, min(1.0, key[1]))
        indices = np.arange(256, dtype=np.float32)
        lut = np.clip(np.power(indices / 255.0, gv) * (255.0 * br), 0, 255).astype(np.uint8)
        FrameProcessor._LUT_CACHE[key] = lut
        return lut

    @staticmethod
    def apply_color_pipeline(frame_rgb: np.ndarray, gamma_val: float = 2.2, brightness: float = 1.0) -> np.ndarray:
        """
        Passes RGB frame through Gamma Correction & Brightness Limiter using cv2.LUT.
        """
        lut = FrameProcessor.create_gamma_lut(gamma_val, brightness)
        if frame_rgb.dtype != np.uint8:
            frame_rgb = np.clip(frame_rgb, 0, 255).astype(np.uint8)
        return cv2.LUT(frame_rgb, lut)

    @classmethod
    def apply_clip_transforms(cls, img_rgb: np.ndarray, clip, preserve_oversize: bool = False) -> np.ndarray:
        """
        Applies Sizing (Repeats, Scale, Spacing, Repeat V) and
        Transformations (Flip Horizontal, Flip Vertical, Rotation) to the source frame.
        When preserve_oversize=True (used before image animations like scroll/slide),
        keeps the full scaled width/height when scale_x > 1 or scale_y > 1 so animations
        can travel across the entire scaled image without pre-cropping!
        """
        if img_rgb is None or img_rgb.size == 0 or clip is None:
            return img_rgb

        # Zero-copy identity fast path when all transform parameters are at defaults
        scale_x = float(getattr(clip, "scale_x", getattr(clip, "scale", 1.0)))
        scale_y = float(getattr(clip, "scale_y", getattr(clip, "scale", 1.0)))
        if (
            not getattr(clip, "flip_h", False)
            and not getattr(clip, "flip_v", False)
            and (getattr(clip, "rotation", 0) % 360) == 0
            and int(getattr(clip, "repeat_v", 1)) <= 1
            and abs(float(getattr(clip, "repeats", 1.0)) - 1.0) < 1e-4
            and abs(scale_x - 1.0) < 1e-4
            and abs(scale_y - 1.0) < 1e-4
            and int(getattr(clip, "offset_x", 0)) == 0
            and int(getattr(clip, "offset_y", 0)) == 0
            and abs(float(getattr(clip, "pov_stretch", 1.0)) - 1.0) < 1e-4
            and int(getattr(clip, "spacing", 0)) <= 0
        ):
            return img_rgb

        out = img_rgb.copy()
        h, w = out.shape[:2]

        # 1. Flip Horizontal & Vertical
        if getattr(clip, "flip_h", False):
            out = cv2.flip(out, 1)
        if getattr(clip, "flip_v", False):
            out = cv2.flip(out, 0)

        # 2. Rotation (0, 90, 180, 270 or arbitrary)
        rot = getattr(clip, "rotation", 0) % 360
        if rot != 0:
            if rot == 90:
                out = cv2.rotate(out, cv2.ROTATE_90_CLOCKWISE)
            elif rot == 180:
                out = cv2.rotate(out, cv2.ROTATE_180)
            elif rot == 270:
                out = cv2.rotate(out, cv2.ROTATE_90_COUNTERCLOCKWISE)
            else:
                center = (w / 2.0, h / 2.0)
                M = cv2.getRotationMatrix2D(center, -rot, 1.0)
                out = cv2.warpAffine(out, M, (w, h), borderMode=cv2.BORDER_WRAP)

        # 3. Vertical Repetition (Repeat V)
        repeat_v = max(1, int(getattr(clip, "repeat_v", 1)))
        if repeat_v > 1:
            out = np.tile(out, (repeat_v, 1, 1))

        # 4. Horizontal Repeats (repeats factor)
        repeats = float(getattr(clip, "repeats", 1.0))
        if repeats > 0.05 and repeats != 1.0:
            int_rep = int(math.ceil(repeats))
            if int_rep > 1:
                tiled = np.tile(out, (1, int_rep, 1))
                target_w = max(4, int(out.shape[1] * repeats))
                out = cv2.resize(tiled, (target_w, out.shape[0]), interpolation=cv2.INTER_LINEAR)
            else:
                target_w = max(4, int(out.shape[1] * repeats))
                out = cv2.resize(out, (target_w, out.shape[0]), interpolation=cv2.INTER_LINEAR)

        # 5. Scale X and Scale Y with Pan / Shift (Seamless 360° Horizontal Wrapping, No Empty Cropping)
        scale_x = float(getattr(clip, "scale_x", getattr(clip, "scale", 1.0)))
        scale_y = float(getattr(clip, "scale_y", getattr(clip, "scale", 1.0)))
        off_x = int(getattr(clip, "offset_x", 0))
        off_y = int(getattr(clip, "offset_y", 0))

        if (scale_x > 0.01 and scale_x != 1.0) or (scale_y > 0.01 and scale_y != 1.0) or off_x != 0 or off_y != 0:
            cur_h, cur_w = out.shape[:2]
            target_w = max(4, int(round(cur_w * scale_x)))
            target_h = max(4, int(round(cur_h * scale_y)))
            resized = cv2.resize(out, (target_w, target_h), interpolation=cv2.INTER_LINEAR)

            if preserve_oversize and (target_w > cur_w or target_h > cur_h):
                # Keep full scaled dimensions so scroll/slide animations travel across the ENTIRE image!
                can_w = max(cur_w, target_w)
                can_h = max(cur_h, target_h)
                canvas = np.zeros((can_h, can_w, 3), dtype=np.uint8)
                dx0 = (can_w - target_w) // 2 + (off_x if target_w < cur_w else 0)
                dy0 = (can_h - target_h) // 2 + (off_y if target_h < cur_h else 0)
                sx0 = max(0, -dx0)
                sy0 = max(0, -dy0)
                dx_dst = max(0, dx0)
                dy_dst = max(0, dy0)
                copy_w = min(target_w - sx0, can_w - dx_dst)
                copy_h = min(target_h - sy0, can_h - dy_dst)
                if copy_w > 0 and copy_h > 0:
                    canvas[dy_dst:dy_dst + copy_h, dx_dst:dx_dst + copy_w] = resized[sy0:sy0 + copy_h, sx0:sx0 + copy_w]
                out = canvas
            else:
                canvas = np.zeros((cur_h, cur_w, 3), dtype=np.uint8)

                # Horizontal mapping with seamless 360° wrapping (no black void when shifted left/right)
                if target_w >= cur_w:
                    sx_base = (target_w - cur_w) // 2 - off_x
                    xs = (np.arange(cur_w) + sx_base) % target_w
                    sy_base = (target_h - cur_h) // 2 - off_y
                    ys = np.arange(cur_h) + sy_base
                    valid_y = (ys >= 0) & (ys < target_h)
                    dst_y = np.where(valid_y)[0]
                    src_y = ys[valid_y]
                    if len(dst_y) > 0:
                        canvas[dst_y, :] = resized[src_y[:, None], xs[None, :]]
                else:
                    dest_x0 = (cur_w - target_w) // 2 + off_x
                    xs = (np.arange(target_w) + dest_x0) % cur_w
                    dest_y0 = (cur_h - target_h) // 2 + off_y
                    sy_arr = np.arange(target_h)
                    dys = dest_y0 + sy_arr
                    valid_y = (dys >= 0) & (dys < cur_h)
                    if np.any(valid_y):
                        canvas[dys[valid_y][:, None], xs[None, :]] = resized[sy_arr[valid_y][:, None], np.arange(target_w)[None, :]]
                out = canvas

        # 6. POV Stretch (for Leviwand & POV Props: horizontal compression / stretch)
        pov_stretch = float(getattr(clip, "pov_stretch", 1.0))
        if pov_stretch > 0.05 and pov_stretch != 1.0:
            target_w = max(4, int(round(out.shape[1] * pov_stretch)))
            out = cv2.resize(out, (target_w, out.shape[0]), interpolation=cv2.INTER_LINEAR)

        # 7. Spacing (adds black gap horizontally if spacing > 0)
        spacing = int(getattr(clip, "spacing", 0))
        if spacing > 0:
            gap = np.zeros((out.shape[0], spacing, 3), dtype=np.uint8)
            out = np.hstack([out, gap])

        return out

    @classmethod
    def recolor_frame(cls, frame: np.ndarray, color1: tuple, color2: tuple) -> np.ndarray:
        """
        Dynamically recolors an RGB frame using a vectorized Duo-Tone luminance gradient map.
        - Background / Black (0 luminance) remains completely black.
        - Highlights and details are smoothly mapped from color1 (low/mid) to color2 (peak).
        - Extremely fast (vectorized NumPy lookup with LUT cache, < 0.05 ms).
        """
        if frame is None or frame.size == 0:
            return frame
        try:
            gray = cv2.cvtColor(frame, cv2.COLOR_RGB2GRAY)
            c1_tup = (int(color1[0]), int(color1[1]), int(color1[2]))
            c2_tup = (int(color2[0]), int(color2[1]), int(color2[2]))
            key = (c1_tup, c2_tup)
            lut = cls._recolor_lut_cache.get(key)
            if lut is None:
                lut = np.zeros((256, 3), dtype=np.uint8)
                c1 = np.array(color1, dtype=np.float32)
                c2 = np.array(color2, dtype=np.float32)

                lut[0] = [0, 0, 0]
                t = np.linspace(0.0, 1.0, 255, dtype=np.float32)[:, None]
                grad = (1.0 - t) * c1 + t * c2
                bright = np.linspace(0.2, 1.0, 255, dtype=np.float32)[:, None]
                lut[1:] = np.clip(grad * bright, 0, 255).astype(np.uint8)
                cls._recolor_lut_cache[key] = lut

            return lut[gray]
        except Exception:
            return frame

    @classmethod
    def sample_track_visual(cls, track, frame_time: float) -> Optional[np.ndarray]:
        """
        Samples the composite visual frame for a track at frame_time.
        Properly handles layered clips:
        - Base clip (image, video, animation, procedural)
        - Transparent text overlay clip (rendered on top of base clip with crisp outline)
        """
        if track is None or not getattr(track, "clips", None):
            return None

        # 1. Identify all active clips at frame_time
        active_clips = [c for c in track.clips if c.start_time <= frame_time <= c.end_time]
        if not active_clips:
            return None

        base_clips = []
        text_clip = None

        # Separate base clip(s) and text overlay clip
        for c in active_clips:
            if cls._is_text_clip(c):
                if text_clip is None or getattr(c, "text_bg_mode", "transparent") == "transparent":
                    text_clip = c
            else:
                base_clips.append(c)

        # 2. Render base clip(s) — zero-lag single-decode crop interpolation for [CANVAS] & smooth crossfade for regular overlaps!
        proj_ref = getattr(track, "project", None)

        def _resolve_dynamic_crop(bc):
            c_meta = getattr(bc, "canvas_meta", None)
            if not isinstance(c_meta, dict):
                return None
            has_pulse = bool(c_meta.get("pulse_enabled", False)) or str(c_meta.get("wow_preset", "") or "").lower() == "beat_pulse"
            has_media_kfs = bool(c_meta.get("media_keyframes")) or has_pulse
            has_blk = (proj_ref is not None and bool(getattr(proj_ref, "blocking_formations", None)))
            if not has_media_kfs and not has_blk:
                return None
            if not has_media_kfs and c_meta.get("layout_mode") != "stage_blocking" and not c_meta.get("live_blocking_sync", False):
                return None
            if not str(getattr(bc, "title", "") or "").startswith("[CANVAS]"):
                return None
            try:
                from ..ui.v34_dialogs import eval_dynamic_canvas_crop_at
                return eval_dynamic_canvas_crop_at(proj_ref, track, bc, frame_time)
            except Exception:
                return None

        def _render_single_base(bc, override_crop=None):
            rel_t = frame_time - bc.start_time
            raw = cls.sample_clip_visual(bc, rel_t, track=track)
            if raw is None:
                return None
            fr = raw if bc.asset_type == "image" else cls.apply_clip_transforms(raw, bc)
            if bc.asset_type == "transition":
                # Transition clips already cropped & post-processed prev/next clips inside sample_clip_visual!
                return cls._apply_clip_post_fx(fr, bc, frame_time, override_crop=[])
            eff_crop = override_crop if override_crop is not None else _resolve_dynamic_crop(bc)
            return cls._apply_clip_post_fx(fr, bc, frame_time, override_crop=eff_crop)

        base_frame = None
        if len(base_clips) == 1:
            base_frame = _render_single_base(base_clips[0])
        elif len(base_clips) >= 2:
            # Sort by start_time: earlier clip fades out while newer clip fades in across their overlap
            base_clips.sort(key=lambda x: x.start_time)
            c_old, c_new = base_clips[-2], base_clips[-1]
            ov_start = max(c_old.start_time, c_new.start_time)
            ov_end = min(c_old.end_time, c_new.end_time)
            ov_dur = max(1e-4, ov_end - ov_start)
            alpha = float(np.clip((frame_time - ov_start) / ov_dur, 0.0, 1.0))

            # Fast path for legacy split [CANVAS] segments sharing the same source media:
            # Interpolate canvas_crop directly & decode ONCE (eliminates H.264 backward-seek stalls & 2x warp/blend!)
            same_canvas_media = (
                c_old.asset_type == c_new.asset_type
                and bool(c_old.asset_path)
                and c_old.asset_path == c_new.asset_path
                and getattr(c_old, "canvas_crop", None)
                and getattr(c_new, "canvas_crop", None)
            )
            if same_canvas_media:
                dyn_c = _resolve_dynamic_crop(c_new)
                if dyn_c is None:
                    co = c_old.canvas_crop
                    cn = c_new.canvas_crop
                    dyn_c = [float(co[k]) * (1.0 - alpha) + float(cn[k]) * alpha for k in range(4)]
                base_frame = _render_single_base(c_old, override_crop=dyn_c)
            else:
                f_old = _render_single_base(c_old)
                f_new = _render_single_base(c_new)
                if f_old is not None and f_new is not None:
                    if f_old.shape[:2] != f_new.shape[:2]:
                        f_old = cv2.resize(f_old, (f_new.shape[1], f_new.shape[0]), interpolation=cv2.INTER_LINEAR)
                    base_frame = cv2.addWeighted(f_old, 1.0 - alpha, f_new, alpha, 0.0)
                else:
                    base_frame = f_new if f_new is not None else f_old

        # 3. If there is a text clip
        if text_clip:
            rel_t = frame_time - text_clip.start_time
            bg_mode = getattr(text_clip, "text_bg_mode", "transparent")
            if bg_mode == "transparent" and base_frame is not None:
                # Composite text over base frame!
                raw_text = cls.render_text_frame(text_clip, rel_t, track=track, bg_img=base_frame)
            else:
                raw_text = cls.sample_clip_visual(text_clip, rel_t, track=track)

            if raw_text is not None:
                eff_text_crop = _resolve_dynamic_crop(text_clip)
                raw_text = cls._apply_clip_post_fx(raw_text, text_clip, frame_time, override_crop=eff_text_crop)
            return raw_text if raw_text is not None else base_frame

        return base_frame

    _AUDIO_BASS_PEAKS: Optional[np.ndarray] = None
    _AUDIO_DURATION: float = 0.0
    _AUDIO_OFFSET: float = 0.0

    @classmethod
    def set_audio_bass_envelope(cls, bass_peaks: Optional[np.ndarray], duration_sec: float, audio_offset: float = 0.0):
        cls._AUDIO_BASS_PEAKS = bass_peaks if (bass_peaks is not None and len(bass_peaks) > 0) else None
        cls._AUDIO_DURATION = max(0.0, float(duration_sec or 0.0))
        cls._AUDIO_OFFSET = float(audio_offset or 0.0)

    @classmethod
    def get_bass_energy_at(cls, frame_time: float) -> float:
        if cls._AUDIO_BASS_PEAKS is None or cls._AUDIO_DURATION <= 0.05:
            # Fallback smooth synthetic pulse when no audio is loaded yet
            return 0.5 + 0.5 * math.sin(frame_time * 6.28318 * 2.0)
        t = frame_time - cls._AUDIO_OFFSET
        if t < 0.0 or t > cls._AUDIO_DURATION:
            return 0.0
        n = len(cls._AUDIO_BASS_PEAKS)
        idx = min(n - 1, max(0, int((t / cls._AUDIO_DURATION) * n)))
        return float(np.clip(cls._AUDIO_BASS_PEAKS[idx], 0.0, 1.0))

    @classmethod
    def _apply_audio_reactive(cls, frame_rgb: np.ndarray, clip, frame_time: float) -> np.ndarray:
        if frame_rgb is None or not getattr(clip, "audio_reactive", False):
            return frame_rgb
        strength = float(np.clip(getattr(clip, "audio_reactive_strength", 0.85), 0.0, 1.0))
        if strength <= 0.001:
            return frame_rgb
        energy = cls.get_bass_energy_at(frame_time)
        # True 0% -> 100% dynamic brightness swing reactive to both bass drops and high notes:
        # At strength=100%, silent parts drop all the way to 0% (dark) and hits flash to 100%!
        floor_br = max(0.0, 1.0 - strength)
        e_gated = max(0.0, (energy - 0.08) / 0.92)
        e_punch = min(1.0, (e_gated ** 1.35) * 1.25)
        gain = floor_br + (1.0 - floor_br) * e_punch
        return np.clip(frame_rgb.astype(np.float32) * gain, 0, 255).astype(np.uint8)

    @classmethod
    def apply_canvas_spatial_xform(cls, frame_rgb: np.ndarray, c_mir: bool, c_rot: float) -> np.ndarray:
        """Applies Canvas Studio horizontal symmetry & rotation once per shared source frame (cached across all tracks)."""
        if frame_rgb is None or frame_rgb.ndim < 2 or (not c_mir and abs(c_rot) <= 0.1):
            return frame_rgb
        x_key = (id(frame_rgb), bool(c_mir), round(float(c_rot), 1))
        cached_xf = cls._canvas_xform_cache.get(x_key)
        if cached_xf is not None:
            return cached_xf
        out = frame_rgb
        h_m, w_m = out.shape[:2]
        if c_mir and w_m >= 2:
            out = out.copy()
            mid_x = w_m // 2
            out[:, mid_x:] = out[:, :w_m - mid_x][:, ::-1]
        if abs(c_rot) > 0.1:
            M_rot = cv2.getRotationMatrix2D((w_m * 0.5, h_m * 0.5), -float(c_rot), 1.0)
            out = cv2.warpAffine(out, M_rot, (w_m, h_m), flags=cv2.INTER_LINEAR, borderMode=cv2.BORDER_CONSTANT, borderValue=(0, 0, 0))
        if len(cls._canvas_xform_cache) >= 8:
            cls._canvas_xform_cache.clear()
        cls._canvas_xform_cache[x_key] = out
        return out

    _DIRECT_CANVAS_IDX_CACHE: Dict[tuple, tuple] = {}

    @classmethod
    def sample_umbrella_canvas_direct(
        cls,
        xf_rgb: np.ndarray,
        crop: List[float],
        gamma_val: float = 1.0,
        brightness: float = 1.0,
    ) -> np.ndarray:
        """
        Zero-resize vectorized 1,352-LED sampler directly from a shared Canvas RGB frame.
        Caches pre-flattened source pixel indices per (src_shape, crop) for sub-0.05ms gathers.
        """
        h_c, w_c = xf_rgb.shape[:2]
        if not crop or len(crop) != 4:
            _, leds = cls.sample_umbrella_frame(xf_rgb, gamma_val=gamma_val, brightness=brightness, return_bytes=False, return_numpy=True)
            return leds
        cx0, cy0, cx1, cy1 = float(crop[0]), float(crop[1]), float(crop[2]), float(crop[3])
        if cx1 <= cx0 or cy1 <= cy0:
            return np.zeros((len(cls._UMBRELLA_NORM_X), 3), dtype=np.uint8)

        c_key = ("umbrella", h_c, w_c, round(cx0, 4), round(cy0, 4), round(cx1, 4), round(cy1, 4))
        cached_idx = cls._DIRECT_CANVAS_IDX_CACHE.get(c_key)
        if cached_idx is None:
            px0_f, py0_f = cx0 * w_c, cy0 * h_c
            px1_f, py1_f = cx1 * w_c, cy1 * h_c
            px = px0_f + cls._UMBRELLA_NORM_X * max(0.0, (px1_f - px0_f) - 1.0)
            py = py0_f + cls._UMBRELLA_NORM_Y * max(0.0, (py1_f - py0_f) - 1.0)
            in_b = (px >= -0.5) & (px < (w_c - 0.5)) & (py >= -0.5) & (py < (h_c - 0.5))
            ix = np.clip((px + 0.5).astype(np.int32), 0, max(0, w_c - 1))
            iy = np.clip((py + 0.5).astype(np.int32), 0, max(0, h_c - 1))
            flat_all = iy * w_c + ix
            all_in = bool(np.all(in_b))
            if all_in:
                cached_idx = (True, None, flat_all)
            else:
                v_idx = np.flatnonzero(in_b).astype(np.int32)
                cached_idx = (False, v_idx, flat_all[v_idx])
            if len(cls._DIRECT_CANVAS_IDX_CACHE) >= 512:
                cls._DIRECT_CANVAS_IDX_CACHE.clear()
            cls._DIRECT_CANVAS_IDX_CACHE[c_key] = cached_idx

        all_in, v_idx, flat_src_idx = cached_idx
        src_u8 = xf_rgb if xf_rgb.dtype == np.uint8 else np.clip(xf_rgb, 0, 255).astype(np.uint8)
        flat_rgb = src_u8.reshape(-1, 3)
        if all_in:
            raw_pixels = flat_rgb[flat_src_idx]
        else:
            raw_pixels = np.zeros((len(cls._UMBRELLA_NORM_X), 3), dtype=np.uint8)
            if len(v_idx) > 0:
                raw_pixels[v_idx] = flat_rgb[flat_src_idx]
        if abs(gamma_val - 1.0) < 1e-4 and abs(brightness - 1.0) < 1e-4:
            return raw_pixels if raw_pixels.flags.c_contiguous else np.ascontiguousarray(raw_pixels)
        lut = cls.create_gamma_lut(gamma_val, brightness)
        return np.ascontiguousarray(lut[raw_pixels])

    @classmethod
    def _apply_clip_post_fx(cls, frame_rgb: np.ndarray, clip, frame_time: float, override_crop=None) -> np.ndarray:
        """Applies optional Hue Shift, Audio Reactive, Strobe (Hz), and Auto Fade In/Out."""
        if frame_rgb is None or clip is None:
            return frame_rgb
        out = frame_rgb

        # 0. Multi-Device Canvas Mapping Spatial Transform & Crop (Owner Pro: Mirror, Rotation, Media Keyframes!)
        crop = override_crop if override_crop is not None else getattr(clip, "canvas_crop", None)
        c_mir = bool(getattr(clip, "canvas_mirror", False))
        c_rot = float(getattr(clip, "canvas_rotation", 0.0) or 0.0)
        c_meta_fx = getattr(clip, "canvas_meta", None)
        if isinstance(c_meta_fx, dict) and c_meta_fx.get("media_keyframes"):
            try:
                from ..ui.v34_dialogs import eval_dynamic_canvas_rotation_at
                c_rot = eval_dynamic_canvas_rotation_at(clip, frame_time)
            except Exception:
                pass
        if (c_mir or abs(c_rot) > 0.1) and out.ndim >= 2:
            out = cls.apply_canvas_spatial_xform(out, c_mir, c_rot)
        if crop and len(crop) == 4 and out.ndim >= 2:
            h_c, w_c = out.shape[:2]
            cx0, cy0, cx1, cy1 = float(crop[0]), float(crop[1]), float(crop[2]), float(crop[3])
            if (cx0 != 0.0 or cy0 != 0.0 or cx1 != 1.0 or cy1 != 1.0) and (cx1 > cx0) and (cy1 > cy0):
                # 96x96 output is 2.9x higher than 33-ring umbrella resolution & 4.3x lighter than 200x200!
                out_w = min(w_c, 96)
                out_h = min(h_c, 96)
                px0 = int(round(cx0 * w_c))
                py0 = int(round(cy0 * h_c))
                px1 = int(round(cx1 * w_c))
                py1 = int(round(cy1 * h_c))
                pw = px1 - px0
                ph = py1 - py0
                if pw >= 4 and ph >= 4:
                    # Direct NumPy slice + cv2.resize (4-5x faster than warpAffine; zero rotation since c_rot was already applied)
                    if px1 <= 0 or py1 <= 0 or px0 >= w_c or py0 >= h_c:
                        out = np.zeros((out_h, out_w, out.shape[2]) if out.ndim == 3 else (out_h, out_w), dtype=out.dtype)
                    elif px0 >= 0 and py0 >= 0 and px1 <= w_c and py1 <= h_c:
                        out = cv2.resize(out[py0:py1, px0:px1], (out_w, out_h), interpolation=cv2.INTER_LINEAR)
                    else:
                        patch_shape = (ph, pw, out.shape[2]) if out.ndim == 3 else (ph, pw)
                        patch = np.zeros(patch_shape, dtype=out.dtype)
                        ix0, iy0 = max(0, px0), max(0, py0)
                        ix1, iy1 = min(w_c, px1), min(h_c, py1)
                        if ix1 > ix0 and iy1 > iy0:
                            patch[(iy0 - py0):(iy1 - py0), (ix0 - px0):(ix1 - px0)] = out[iy0:iy1, ix0:ix1]
                        out = cv2.resize(patch, (out_w, out_h), interpolation=cv2.INTER_LINEAR)
                else:
                    sw = max(1e-4, (cx1 - cx0) * w_c)
                    sh = max(1e-4, (cy1 - cy0) * h_c)
                    sx = out_w / sw
                    sy = out_h / sh
                    tx = -cx0 * w_c * sx
                    ty = -cy0 * h_c * sy
                    M = np.array([[sx, 0.0, tx], [0.0, sy, ty]], dtype=np.float32)
                    out = cv2.warpAffine(out, M, (out_w, out_h), flags=cv2.INTER_LINEAR, borderMode=cv2.BORDER_CONSTANT, borderValue=(0, 0, 0))

        # 1. Hue Shift (0..360 deg) & Saturation (0.0 .. 2.0, default 1.0)
        hue_deg = int(getattr(clip, "hue_shift", 0)) % 360
        sat_mult = float(getattr(clip, "saturation", 1.0))
        if hue_deg != 0 or abs(sat_mult - 1.0) > 0.01:
            hsv = cv2.cvtColor(out, cv2.COLOR_RGB2HSV)
            if hue_deg != 0:
                shift_cv = int(round(hue_deg / 2.0)) # OpenCV H is [0..179]
                hsv[:, :, 0] = (hsv[:, :, 0].astype(np.int16) + shift_cv) % 180
            if abs(sat_mult - 1.0) > 0.01:
                hsv[:, :, 1] = np.clip(hsv[:, :, 1].astype(np.float32) * sat_mult, 0, 255).astype(np.uint8)
            out = cv2.cvtColor(hsv, cv2.COLOR_HSV2RGB)

        # 2. Audio Reactive Bass Pulse
        if getattr(clip, "audio_reactive", False):
            out = cls._apply_audio_reactive(out, clip, frame_time)

        # 3. Strobe / Flash Gating (Hz)
        if getattr(clip, "strobe_enabled", False):
            hz = max(0.5, float(getattr(clip, "strobe_hz", 8.0)))
            rel_t = max(0.0, frame_time - float(getattr(clip, "start_time", 0.0)))
            # 50% duty cycle crisp strobe
            if ((rel_t * hz) % 1.0) >= 0.5:
                return np.zeros_like(out)

        # 4. Auto Fade In / Fade Out per clip (default OFF)
        if getattr(clip, "auto_fade_enabled", False):
            rel_t = frame_time - float(getattr(clip, "start_time", 0.0))
            dur = max(0.05, float(getattr(clip, "duration", 1.0)))
            fin = max(0.0, float(getattr(clip, "fade_in_dur", 0.5)))
            fout = max(0.0, float(getattr(clip, "fade_out_dur", 0.5)))
            alpha = 1.0
            if fin > 0.001 and rel_t < fin:
                alpha = min(alpha, max(0.0, rel_t / fin))
            if fout > 0.001 and (dur - rel_t) < fout:
                alpha = min(alpha, max(0.0, (dur - rel_t) / fout))
            if alpha < 0.999:
                out = np.clip(out.astype(np.float32) * alpha, 0, 255).astype(np.uint8)

        return out

    @classmethod
    def apply_master_fx(cls, frame_rgb: Optional[np.ndarray], master_fx_clips: list, frame_time: float) -> Optional[np.ndarray]:
        """Applies Global Master FX Track overlays (Global Flash, Blackout, Fade Out/In) across all devices."""
        if not master_fx_clips:
            return frame_rgb
        out = frame_rgb
        for fx in master_fx_clips:
            if fx.start_time <= frame_time <= fx.end_time:
                dur = max(0.05, float(fx.duration))
                prog = float(np.clip((frame_time - fx.start_time) / dur, 0.0, 1.0))
                if out is None:
                    out = np.zeros((200, 200, 3), dtype=np.uint8)
                ftype = fx.fx_type
                inten = float(fx.intensity)
                if ftype == "blackout":
                    return np.zeros_like(out)
                elif ftype == "flash":
                    alpha = inten * max(0.0, 1.0 - 0.65 * prog)
                    col = np.array(fx.color, dtype=np.float32).reshape((1, 1, 3))
                    out = np.clip(out.astype(np.float32) * (1.0 - alpha) + col * alpha, 0, 255).astype(np.uint8)
                elif ftype == "fade_out":
                    gain = max(0.0, 1.0 - prog * inten)
                    out = np.clip(out.astype(np.float32) * gain, 0, 255).astype(np.uint8)
                elif ftype == "fade_in":
                    gain = min(1.0, prog)
                    out = np.clip(out.astype(np.float32) * gain, 0, 255).astype(np.uint8)
        return out

    @staticmethod
    def is_builtin_loop_asset(asset_path: str) -> bool:
        """Returns True if asset_path belongs to MixTrix's built-in seamless loop animations."""
        if not asset_path:
            return False
        norm = os.path.normcase(os.path.abspath(str(asset_path)))
        base = os.path.basename(norm)
        try:
            from .default_assets_generator import FEATURED_MOTION_PACKS
            if any(os.path.normcase(fn) == base for _, fn in FEATURED_MOTION_PACKS):
                return True
        except Exception:
            pass
        anim_seg = os.path.normcase(os.path.join("assets", "animations"))
        return anim_seg in norm

    @staticmethod
    def _is_text_clip(clip) -> bool:
        if clip is None:
            return False
        if getattr(clip, "asset_type", "") in ("text", "txt"):
            return True
        ap = str(getattr(clip, "asset_path", "") or "").strip()
        return os.path.basename(ap).lower() in ("text", "txt")

    @classmethod
    def sample_clip_visual(
        cls, clip, rel_time: float, track=None, _visited_clips: Optional[set] = None
    ) -> Optional[np.ndarray]:
        """
        Samples an RGB frame from any clip (image, video, animation, procedural, or transition).
        For transitions (fade_in, fade_out, crossfade), automatically follows the visual content
        of the adjacent clips on the same track (Requirement 8).
        Respects clip.offset_time so split clips continue seamlessly without repeating from start.
        """
        if clip is None:
            return None
        visited = set(_visited_clips) if _visited_clips is not None else set()
        if id(clip) in visited:
            return None
        visited.add(id(clip))

        # Reverse playback support (Putar Mundur) for Video, GIF, .bin & Procedural clips
        if getattr(clip, "reverse", False):
            rel_time = max(0.0, float(getattr(clip, "duration", 1.0)) - float(rel_time))

        eff_time = rel_time + getattr(clip, "offset_time", 0.0)
        c1 = getattr(clip, "color1", (0, 229, 255))
        c2 = getattr(clip, "color2", (213, 0, 249))
        spd = getattr(clip, "speed", 1.0)
        spd_safe = max(0.05, float(spd))

        if clip.asset_type == "image" and clip.asset_path and os.path.exists(clip.asset_path):
            try:
                mtime = os.path.getmtime(clip.asset_path)
                cached = cls._image_cache.get(clip.asset_path)
                if cached is not None and cached[0] == mtime:
                    img_base = cached[1]
                else:
                    raw_img = cv2.imread(clip.asset_path, cv2.IMREAD_UNCHANGED)
                    if raw_img is not None:
                        if raw_img.ndim == 3 and raw_img.shape[2] == 4:
                            # Premultiply PNG alpha onto black background so transparent areas stay pitch black on LEDs
                            bgr = raw_img[:, :, :3].astype(np.float32)
                            alpha = raw_img[:, :, 3:4].astype(np.float32) / 255.0
                            bgr_black = np.clip(bgr * alpha, 0, 255).astype(np.uint8)
                            img_base = cv2.cvtColor(bgr_black, cv2.COLOR_BGR2RGB)
                        elif raw_img.ndim == 2:
                            img_base = cv2.cvtColor(raw_img, cv2.COLOR_GRAY2RGB)
                        else:
                            img_base = cv2.cvtColor(raw_img[:, :, :3], cv2.COLOR_BGR2RGB)
                        # Cap cached PNG resolution to max 256px on longest side (4x LED supersampling, ZERO preview lag!)
                        ih_r, iw_r = img_base.shape[:2]
                        max_dim = max(ih_r, iw_r)
                        if max_dim > 256:
                            sc = 256.0 / float(max_dim)
                            img_base = cv2.resize(
                                img_base,
                                (max(8, int(round(iw_r * sc))), max(8, int(round(ih_r * sc)))),
                                interpolation=cv2.INTER_AREA,
                            )
                        if len(cls._image_cache) > 64:
                            cls._image_cache.pop(next(iter(cls._image_cache)), None)
                        cls._image_cache[clip.asset_path] = (mtime, img_base)
                    else:
                        img_base = None
                if img_base is not None:
                    base_h, base_w = img_base.shape[:2]
                    if getattr(clip, "recolor_enabled", False):
                        img_base = cls.recolor_frame(img_base, c1, c2)
                    img_eff = getattr(clip, "image_anim_effect", "none") or "none"
                    transformed = cls.apply_clip_transforms(img_base, clip, preserve_oversize=(img_eff != "none"))
                    if img_eff != "none":
                        return cls.apply_image_animation(transformed, clip, rel_time, viewport_size=(base_h, base_w))
                    return transformed
            except Exception:
                pass
        elif clip.asset_type == "video" and clip.asset_path and os.path.exists(clip.asset_path):
            video_t = max(0.0, float(getattr(clip, "offset_time", 0.0))) + max(0.0, float(rel_time)) * spd_safe
            v_img = cls.read_video_frame(clip.asset_path, video_t, loop=False)
            if v_img is not None and getattr(clip, "recolor_enabled", False):
                v_img = cls.recolor_frame(v_img, c1, c2)
            return v_img
        elif clip.asset_type == "animation" and clip.asset_path and os.path.exists(clip.asset_path):
            anim_t = max(0.0, float(getattr(clip, "offset_time", 0.0))) + max(0.0, float(rel_time)) * spd_safe
            if clip.asset_path.lower().endswith(".gif"):
                img = cls.read_video_frame(clip.asset_path, anim_t, loop=True)
            else:
                img = cls.read_animation_frame(clip.asset_path, anim_t)
            if img is not None and getattr(clip, "recolor_enabled", False):
                img = cls.recolor_frame(img, c1, c2)
            return img
        elif clip.asset_type == "procedural":
            from .procedural_generator import ProceduralGenerator
            path_l = (clip.asset_path or "").lower()
            is_umb = is_umbrella_device(getattr(track, "device_type", None))
            gw, gh = (240, 240) if is_umb else (400, 200)
            if "gradient" in path_l:
                return ProceduralGenerator.generate_gradient(width=gw, height=gh, color1=c1, color2=c2)
            elif "rainbow" in path_l:
                phase = (eff_time * 0.5 * spd) % 1.0
                return ProceduralGenerator.generate_rainbow(width=gw, height=gh, phase=phase)
            elif "flash" in path_l:
                return ProceduralGenerator.generate_flash(width=gw, height=gh, color=c1, color2=c2, speed=spd, t=eff_time)
            elif "dots" in path_l:
                return ProceduralGenerator.generate_dots(width=gw, height=gh, color=c1, speed=spd, t=eff_time)
            elif "pulse" in path_l:
                return ProceduralGenerator.generate_pulse(width=gw, height=gh, color=c1, speed=spd, t=eff_time)
            elif "ring" in path_l:
                return ProceduralGenerator.generate_expanding_rings(width=gw, height=gh, color=c1, color2=c2, speed=spd, t=eff_time)
            elif "plasma" in path_l:
                return ProceduralGenerator.generate_plasma_wave(width=gw, height=gh, color1=c1, color2=c2, speed=spd, t=eff_time)
            elif "kaleido" in path_l:
                return ProceduralGenerator.generate_kaleidoscope(width=gw, height=gh, color1=c1, color2=c2, speed=spd, t=eff_time)
            elif "firework" in path_l or "kembang" in path_l:
                return ProceduralGenerator.generate_fireworks(width=gw, height=gh, color1=c1, color2=c2, speed=spd, t=eff_time)
            elif "aurora" in path_l:
                return ProceduralGenerator.generate_aurora(width=gw, height=gh, color1=c1, color2=c2, speed=spd, t=eff_time)
            elif "spiral_dna" in path_l or "dna" in path_l:
                return ProceduralGenerator.generate_spiral_dna(width=gw, height=gh, color1=c1, color2=c2, speed=spd, t=eff_time)
            elif "equalizer" in path_l:
                return ProceduralGenerator.generate_equalizer(width=gw, height=gh, color1=c1, color2=c2, speed=spd, t=eff_time)
            elif "countdown" in path_l:
                start_n = int(getattr(clip, "text_size", 3) or 3)
                return ProceduralGenerator.generate_countdown(
                    start_num=max(1, min(10, start_n)), color=c1, accent=c2, t=eff_time, duration=max(0.5, float(clip.duration))
                )
            elif "banner_text" in path_l:
                return ProceduralGenerator.generate_banner_text(
                    text=getattr(clip, "text_content", clip.title),
                    color=c1, accent=c2,
                    anim=getattr(clip, "text_anim_mode", "pulse"),
                    speed=spd, t=eff_time,
                )
            elif "meteor" in path_l:
                return ProceduralGenerator.generate_meteor_rain(width=gw, height=gh, color1=c1, color2=c2, speed=spd, t=eff_time)
            elif "img_calibrate" in path_l:
                dev_t = getattr(track, "device_type", DeviceType.UMBRELLA)
                return ProceduralGenerator.generate_calibrate_static(width=gw, height=gh, device_type=dev_t)
            elif "calibrate" in path_l:
                dev_t = getattr(track, "device_type", DeviceType.UMBRELLA)
                return ProceduralGenerator.generate_calibrate(width=gw, height=gh, speed=spd, t=eff_time, device_type=dev_t)
            elif "jellyfish" in path_l or "ubur" in path_l:
                raw = ProceduralGenerator.generate_jellyfish(width=gw, height=gh, speed=spd, t=eff_time)
                return cls.recolor_frame(raw, c1, c2)
            elif "butterfly" in path_l or "kupu" in path_l:
                raw = ProceduralGenerator.generate_butterfly(width=gw, height=gh, speed=spd, t=eff_time)
                return cls.recolor_frame(raw, c1, c2)
            elif any(k in path_l for k in ("geo_square", "geo_triangle", "geo_circle", "geo_hexagon", "laser_xbeam", "interactive_ripple", "beat_reactor")):
                g_echo = int(getattr(clip, "geo_echo", 4) or 4)
                g_tilt = float(getattr(clip, "geo_tilt", 0.0) or 0.0)
                g_rnd = bool(getattr(clip, "geo_random_tilt", False))
                g_cx = float(getattr(clip, "geo_center_x", 0.5))
                g_cy = float(getattr(clip, "geo_center_y", 0.5))
                if "laser_xbeam" in path_l:
                    return ProceduralGenerator.generate_corner_laser_xbeam(
                        width=gw, height=gh, color1=c1, color2=c2, speed=spd, t=eff_time,
                        echo_count=g_echo, tilt_deg=g_tilt, random_tilt=g_rnd, center_x=g_cx, center_y=g_cy,
                    )
                if "interactive_ripple" in path_l:
                    g_sh = str(getattr(clip, "geo_shape", "mixed") or "mixed")
                    g_hop = bool(getattr(clip, "geo_auto_hop", False))
                    return ProceduralGenerator.generate_interactive_ripple(
                        width=gw, height=gh, shape=g_sh, color1=c1, color2=c2, speed=spd, t=eff_time,
                        echo_count=g_echo, tilt_deg=g_tilt, random_tilt=g_rnd,
                        center_x=g_cx, center_y=g_cy, auto_hop=g_hop,
                    )
                if "beat_reactor" in path_l:
                    g_sh = str(getattr(clip, "geo_shape", "triangle") or "triangle")
                    return ProceduralGenerator.generate_beat_reactor(
                        width=gw, height=gh, shape=g_sh, color1=c1, color2=c2, speed=spd, t=eff_time,
                        echo_count=g_echo, tilt_deg=g_tilt, random_tilt=g_rnd, center_x=g_cx, center_y=g_cy,
                    )
                def_sh = "square" if "geo_square" in path_l else ("triangle" if "geo_triangle" in path_l else ("hexagon" if "geo_hexagon" in path_l else "circle"))
                g_sh = str(getattr(clip, "geo_shape", def_sh) or def_sh)
                return ProceduralGenerator.generate_geometric_shockwave(
                    width=gw, height=gh, shape=g_sh, color1=c1, color2=c2, speed=spd, t=eff_time,
                    echo_count=g_echo, tilt_deg=g_tilt, random_tilt=g_rnd, center_x=g_cx, center_y=g_cy,
                )
            elif "shockwave" in path_l:
                raw = ProceduralGenerator.generate_shockwave(width=gw, height=gh, speed=spd, t=eff_time)
                return cls.recolor_frame(raw, c1, c2)
            elif "explode" in path_l or "burst" in path_l:
                raw = ProceduralGenerator.generate_explode(width=gw, height=gh, speed=spd, t=eff_time)
                return cls.recolor_frame(raw, c1, c2)
            else:
                return ProceduralGenerator.generate_solid(width=gw, height=gh, color=c1)
        elif cls._is_text_clip(clip):
            bg_mode = getattr(clip, "text_bg_mode", "transparent")
            bg_img = None
            if bg_mode == "transparent" and track:
                cur_global_t = clip.start_time + rel_time
                # 1. Search for underlying non-text background clip on same track
                for other in getattr(track, "clips", []):
                    if (
                        other is not clip
                        and id(other) not in visited
                        and not cls._is_text_clip(other)
                        and getattr(other, "asset_type", "") != "transition"
                        and other.start_time <= cur_global_t <= other.end_time
                    ):
                        bg_rel_t = cur_global_t - other.start_time
                        raw_bg = cls.sample_clip_visual(other, bg_rel_t, track=track, _visited_clips=visited)
                        if raw_bg is not None:
                            bg_img = cls.apply_clip_transforms(raw_bg, other)
                        break
                # 2. Search for underlying non-text track of same device type if not on same track
                if bg_img is None and hasattr(track, "project") and getattr(track.project, "tracks", None):
                    for other_track in track.project.tracks:
                        if other_track is not track and other_track.device_type == track.device_type and not other_track.muted:
                            for other in other_track.clips:
                                if (
                                    id(other) not in visited
                                    and not cls._is_text_clip(other)
                                    and getattr(other, "asset_type", "") != "transition"
                                    and other.start_time <= cur_global_t <= other.end_time
                                ):
                                    bg_rel_t = cur_global_t - other.start_time
                                    raw_bg = cls.sample_clip_visual(other, bg_rel_t, track=other_track, _visited_clips=visited)
                                    if raw_bg is not None:
                                        bg_img = cls.apply_clip_transforms(raw_bg, other)
                                    break
                            if bg_img is not None:
                                break
            return cls.render_text_frame(clip, eff_time, track=track, bg_img=bg_img)
        elif clip.asset_type == "transition":
            from .procedural_generator import ProceduralGenerator
            prog = min(1.0, max(0.0, rel_time / max(0.1, clip.duration)))
            path_l = (clip.asset_path or "").lower()

            prev_clip = None
            next_clip = None
            if track:
                for c in track.clips:
                    if c == clip or c.asset_type == "transition":
                        continue
                    # Match adjacent OR overlapping clip on the left of transition
                    if c.end_time <= clip.start_time + 0.15 or (c.start_time < clip.start_time < c.end_time):
                        if prev_clip is None or c.end_time > prev_clip.end_time:
                            prev_clip = c
                    # Match adjacent OR overlapping clip on the right of transition
                    if c.start_time >= clip.end_time - 0.15 or (c.start_time < clip.end_time < c.end_time):
                        if c is not prev_clip and (next_clip is None or c.start_time < next_clip.start_time):
                            next_clip = c

            # Compute real advancing animation time so animations/MP4s do NOT pause or jump during fade / crossfade
            global_t = clip.start_time + rel_time
            proj_tr = getattr(track, "project", None) if track is not None else None

            def _eval_neighbor_dyn_crop(nb_clip):
                if nb_clip is None or proj_tr is None or track is None:
                    return None
                nb_meta = getattr(nb_clip, "canvas_meta", None)
                if not isinstance(nb_meta, dict) or not str(getattr(nb_clip, "title", "") or "").startswith("[CANVAS]"):
                    return None
                has_p = bool(nb_meta.get("pulse_enabled", False)) or str(nb_meta.get("wow_preset", "") or "").lower() == "beat_pulse"
                has_k = bool(nb_meta.get("media_keyframes")) or has_p
                has_b = bool(getattr(proj_tr, "blocking_formations", None))
                if not has_k and not has_b:
                    return None
                try:
                    from ..ui.v34_dialogs import eval_dynamic_canvas_crop_at
                    return eval_dynamic_canvas_crop_at(proj_tr, track, nb_clip, global_t)
                except Exception:
                    return None

            if prev_clip:
                prev_rel = max(0.0, global_t - prev_clip.start_time)
                raw_prev = cls.sample_clip_visual(prev_clip, prev_rel, track=track)
                if raw_prev is not None:
                    img_prev = raw_prev if prev_clip.asset_type == "image" else cls.apply_clip_transforms(raw_prev, prev_clip)
                    img_prev = cls._apply_clip_post_fx(img_prev, prev_clip, global_t, override_crop=_eval_neighbor_dyn_crop(prev_clip))
                    b_prev = float(getattr(prev_clip, "brightness", 1.0))
                    if b_prev != 1.0:
                        img_prev = np.clip(img_prev.astype(np.float32) * b_prev, 0, 255).astype(np.uint8)
                else:
                    img_prev = None
            else:
                img_prev = None

            if next_clip:
                signed_rel = global_t - next_clip.start_time
                spd_next = max(0.05, float(getattr(next_clip, "speed", 1.0)))
                off_next = max(0.0, float(getattr(next_clip, "offset_time", 0.0)))
                if next_clip.asset_type == "video" and next_clip.asset_path and os.path.exists(next_clip.asset_path):
                    # Seamless pre-roll into MP4/GIF: matches next_clip.offset_time at transition end with ZERO jump
                    vid_t = max(0.0, off_next + signed_rel * spd_next)
                    is_gif = next_clip.asset_path.lower().endswith(".gif")
                    raw_next = cls.read_video_frame(next_clip.asset_path, vid_t, loop=is_gif)
                elif next_clip.asset_type == "animation" and next_clip.asset_path and os.path.exists(next_clip.asset_path):
                    # Seamless pre-roll into GIF/.bin: lands cleanly on next_clip.offset_time with ZERO jump
                    anim_t = max(0.0, off_next + signed_rel * spd_next)
                    if next_clip.asset_path.lower().endswith(".gif"):
                        raw_next = cls.read_video_frame(next_clip.asset_path, anim_t, loop=True)
                    else:
                        raw_next = cls.read_animation_frame(next_clip.asset_path, anim_t)
                    if raw_next is not None and getattr(next_clip, "recolor_enabled", False):
                        raw_next = cls.recolor_frame(
                            raw_next,
                            getattr(next_clip, "color1", (0, 229, 255)),
                            getattr(next_clip, "color2", (213, 0, 249)),
                        )
                elif next_clip.asset_type == "procedural":
                    # Continuous mathematical pre-roll (signed_rel: -dur -> 0.0s) guarantees ZERO phase jump!
                    raw_next = cls.sample_clip_visual(next_clip, signed_rel, track=track)
                else:
                    # Static/animated image or text: hold opening frame (0.0s) until next_clip starts (zero backward jump!)
                    next_rel = max(0.0, signed_rel)
                    raw_next = cls.sample_clip_visual(next_clip, next_rel, track=track)
                if raw_next is not None:
                    img_next = raw_next if next_clip.asset_type == "image" else cls.apply_clip_transforms(raw_next, next_clip)
                    img_next = cls._apply_clip_post_fx(img_next, next_clip, global_t, override_crop=_eval_neighbor_dyn_crop(next_clip))
                    b_next = float(getattr(next_clip, "brightness", 1.0))
                    if b_next != 1.0:
                        img_next = np.clip(img_next.astype(np.float32) * b_next, 0, 255).astype(np.uint8)
                else:
                    img_next = None
            else:
                img_next = None

            if "fade_out" in path_l:
                if img_prev is not None:
                    alpha = 1.0 - prog
                    return (img_prev.astype(np.float32) * alpha).clip(0, 255).astype(np.uint8)
                return ProceduralGenerator.generate_fade("fade_out", color1=c1, color2=c2, progress=prog)
            elif "fade_in" in path_l:
                if img_next is not None:
                    return (img_next.astype(np.float32) * prog).clip(0, 255).astype(np.uint8)
                return ProceduralGenerator.generate_fade("fade_in", color1=c1, color2=c2, progress=prog)
            else: # crossfade
                if img_prev is not None and img_next is not None:
                    p_u8 = np.ascontiguousarray(img_prev, dtype=np.uint8)
                    n_u8 = np.ascontiguousarray(img_next, dtype=np.uint8)
                    if p_u8.ndim == 2:
                        p_u8 = cv2.cvtColor(p_u8, cv2.COLOR_GRAY2RGB)
                    if n_u8.ndim == 2:
                        n_u8 = cv2.cvtColor(n_u8, cv2.COLOR_GRAY2RGB)
                    if p_u8.shape[:2] != n_u8.shape[:2]:
                        tgt_h = max(p_u8.shape[0], n_u8.shape[0])
                        tgt_w = max(p_u8.shape[1], n_u8.shape[1])
                        if p_u8.shape[:2] != (tgt_h, tgt_w):
                            p_u8 = cv2.resize(p_u8, (tgt_w, tgt_h), interpolation=cv2.INTER_LINEAR)
                        if n_u8.shape[:2] != (tgt_h, tgt_w):
                            n_u8 = cv2.resize(n_u8, (tgt_w, tgt_h), interpolation=cv2.INTER_LINEAR)
                    return cv2.addWeighted(p_u8, 1.0 - prog, n_u8, prog, 0)
                elif img_prev is not None:
                    return (img_prev.astype(np.float32) * (1.0 - prog)).clip(0, 255).astype(np.uint8)
                elif img_next is not None:
                    return (img_next.astype(np.float32) * prog).clip(0, 255).astype(np.uint8)
                return ProceduralGenerator.generate_fade("crossfade", color1=c1, color2=c2, progress=prog)

        return None

    @classmethod
    def apply_image_animation(cls, img_rgb: np.ndarray, clip, rel_time: float, viewport_size: Optional[Tuple[int, int]] = None) -> np.ndarray:
        """
        Applies interactive entrance / continuous motion effects to static image / logo clips:
        - shatter_assemble: Exploded shards fly smoothly together to form crisp logo
        - pixel_assemble: Swirling mosaic blocks converge into full logo
        - shatter_cycle: Rhythmic shatter <-> assemble loop
        - slide_left, slide_right, slide_up, slide_down: Smooth directional slides (starts 100% out of frame)
        - scroll_h: Continuous horizontal marquee scroll (Kiri -> Kanan, starts 100% out of frame)
        - scroll_h_rl: Continuous horizontal marquee scroll (Kanan -> Kiri, starts 100% out of frame)
        - zoom_in, zoom_out, ken_burns, spin_reveal: Dynamic scaling & rotation reveals (starts 100% out of frame)
        """
        effect = getattr(clip, "image_anim_effect", "none") or "none"
        if effect == "none" or img_rgb is None or img_rgb.size == 0:
            return img_rgb

        work = img_rgb
        h, w = work.shape[:2]
        vh, vw = viewport_size if (viewport_size is not None and viewport_size[0] > 0 and viewport_size[1] > 0) else (h, w)
        # Vertical center slice of work into vh when horizontal scrolling
        y0_c = max(0, (h - vh) // 2)
        work_vh = work[y0_c:y0_c + vh, :] if h > vh else work
        spd = max(0.1, float(getattr(clip, "speed", 1.0)))
        dur = max(0.2, float(getattr(clip, "duration", 5.0)))
        eff_t = max(0.0, float(rel_time) + float(getattr(clip, "offset_time", 0.0)))

        # Continuous motion modes with clean BLACKOUT PAUSE between loops (gap > viewport width/height!)
        # Supports full oversize scale_x / scale_y without cropping!
        if effect in ("scroll_h", "scroll_h_lr"):
            # Jalan Kontinu: Kiri -> Kanan + jeda blackout penuh antar loop
            gap = int(round(vw * 1.20))
            belt_w = w + gap
            belt = np.zeros((work_vh.shape[0], belt_w, 3), dtype=np.uint8)
            belt[:, :w] = work_vh
            speed_px = spd * vw * 0.55
            travel = int(eff_t * speed_px)
            start_col = (w - travel) % belt_w
            xs = (np.arange(vw) + start_col) % belt_w
            return belt[:, xs]

        elif effect == "scroll_h_rl":
            # Jalan Kontinu: Kanan -> Kiri + jeda blackout penuh antar loop
            gap = int(round(vw * 1.20))
            belt_w = w + gap
            belt = np.zeros((work_vh.shape[0], belt_w, 3), dtype=np.uint8)
            belt[:, :w] = work_vh
            speed_px = spd * vw * 0.55
            travel = int(eff_t * speed_px)
            start_col = (belt_w - vw + travel) % belt_w
            xs = (np.arange(vw) + start_col) % belt_w
            return belt[:, xs]

        elif effect == "scroll_v_down":
            # Jalan Kontinu: Atas -> Bawah + jeda blackout penuh antar loop
            x0_c = max(0, (w - vw) // 2)
            work_vw = work[:, x0_c:x0_c + vw] if w > vw else work
            gap = int(round(vh * 1.20))
            belt_h = h + gap
            belt = np.zeros((belt_h, work_vw.shape[1], 3), dtype=np.uint8)
            belt[:h, :] = work_vw
            speed_px = spd * vh * 0.55
            travel = int(eff_t * speed_px)
            start_row = (h - travel) % belt_h
            ys = (np.arange(vh) + start_row) % belt_h
            return belt[ys, :]

        elif effect == "scroll_v_up":
            # Jalan Kontinu: Bawah -> Atas + jeda blackout penuh antar loop
            x0_c = max(0, (w - vw) // 2)
            work_vw = work[:, x0_c:x0_c + vw] if w > vw else work
            gap = int(round(vh * 1.20))
            belt_h = h + gap
            belt = np.zeros((belt_h, work_vw.shape[1], 3), dtype=np.uint8)
            belt[:h, :] = work_vw
            speed_px = spd * vh * 0.55
            travel = int(eff_t * speed_px)
            start_row = (belt_h - vh + travel) % belt_h
            ys = (np.arange(vh) + start_row) % belt_h
            return belt[ys, :]

        # For non-scroll animations, crop oversized work to viewport centered
        if h > vh or w > vw:
            x0_c = max(0, (w - vw) // 2)
            work = work[y0_c:y0_c + vh, x0_c:x0_c + vw]
            h, w = work.shape[:2]

        if effect == "ken_burns":
            ph = eff_t * spd * 1.4
            scale_f = 1.0 + 0.22 * (0.5 + 0.5 * math.sin(ph - math.pi / 2.0))
            dx = math.sin(ph * 0.7) * (w * 0.06)
            dy = math.cos(ph * 0.5) * (h * 0.06)
            M = cv2.getRotationMatrix2D((w / 2.0, h / 2.0), 0.0, scale_f)
            M[0, 2] += dx
            M[1, 2] += dy
            return cv2.warpAffine(work, M, (w, h), flags=cv2.INTER_LINEAR, borderMode=cv2.BORDER_CONSTANT, borderValue=(0, 0, 0))

        # Eased progress computation
        if effect == "shatter_cycle":
            cyc = (eff_t * spd * 0.45) % 1.0
            if cyc < 0.36:
                p = cyc / 0.36
            elif cyc < 0.68:
                p = 1.0
            else:
                p = max(0.0, 1.0 - (cyc - 0.68) / 0.32)
        else:
            anim_dur = min(dur * 0.75, 1.8 / spd)
            p = min(1.0, max(0.0, float(rel_time) / max(0.05, anim_dur)))

        if p >= 0.998:
            return work

        # Guarantee 100% outframe at t = 0 (0 visible pixels)
        if effect != "shatter_cycle" and p <= 0.001:
            return np.zeros_like(work)

        # Cubic ease-out for crisp landing
        ease = 1.0 - (1.0 - p) ** 3

        if effect in ("shatter_assemble", "shatter_cycle", "pixel_assemble"):
            if effect != "shatter_cycle" and ease <= 0.001:
                return np.zeros_like(work)
            cols = 8 if effect != "pixel_assemble" else 14
            rows = 6 if effect != "pixel_assemble" else 9
            scatter = 1.0 - ease
            out = np.zeros_like(work)
            tile_w = max(2, w // cols)
            tile_h = max(2, h // rows)
            diag = math.sqrt(w * w + h * h) + 40.0
            for r in range(rows):
                y0 = r * tile_h
                y1 = h if r == rows - 1 else (r + 1) * tile_h
                th = y1 - y0
                for c in range(cols):
                    x0 = c * tile_w
                    x1 = w if c == cols - 1 else (c + 1) * tile_w
                    tw = x1 - x0
                    tile = work[y0:y1, x0:x1]
                    if not np.any(tile):
                        continue
                    seed_val = (r * 37 + c * 73 + 11)
                    ang = ((seed_val % 360) * math.pi) / 180.0
                    if effect == "pixel_assemble":
                        ang += scatter * 2.2
                    mag_x = (0.75 + 0.5 * ((seed_val % 19) / 18.0)) * diag
                    mag_y = (0.75 + 0.5 * ((seed_val % 23) / 22.0)) * diag
                    dx = int(round(math.cos(ang) * mag_x * scatter))
                    dy = int(round(math.sin(ang) * mag_y * scatter))

                    nx0 = x0 + dx
                    ny0 = y0 + dy
                    nx1 = nx0 + tw
                    ny1 = ny0 + th
                    ix0 = max(0, nx0)
                    iy0 = max(0, ny0)
                    ix1 = min(w, nx1)
                    iy1 = min(h, ny1)
                    if ix1 > ix0 and iy1 > iy0:
                        sx0 = ix0 - nx0
                        sy0 = iy0 - ny0
                        patch = tile[sy0 : sy0 + (iy1 - iy0), sx0 : sx0 + (ix1 - ix0)]
                        alpha = max(0.0, min(1.0, (1.0 - scatter) * 2.0))
                        if alpha < 0.99:
                            out[iy0:iy1, ix0:ix1] = np.maximum(out[iy0:iy1, ix0:ix1], (patch.astype(np.float32) * alpha).astype(np.uint8))
                        else:
                            out[iy0:iy1, ix0:ix1] = np.maximum(out[iy0:iy1, ix0:ix1], patch)
            return out

        elif effect == "slide_right":
            # Geser Masuk (Kiri -> Kanan): Datang dari kiri bergerak ke kanan
            out = np.zeros_like(work)
            shift_x = int(round(w * (1.0 - ease)))
            if 0 < shift_x < w:
                out[:, : w - shift_x] = work[:, shift_x:]
            elif shift_x == 0:
                out = work.copy()
            return out

        elif effect == "slide_left":
            # Geser Masuk (Kanan -> Kiri): Datang dari kanan bergerak ke kiri
            out = np.zeros_like(work)
            shift_x = int(round(w * (1.0 - ease)))
            if 0 < shift_x < w:
                out[:, shift_x:] = work[:, : w - shift_x]
            elif shift_x == 0:
                out = work.copy()
            return out

        elif effect == "slide_up":
            # Geser Naik (Bawah -> Atas): Datang dari bawah bergerak ke atas
            out = np.zeros_like(work)
            shift_y = int(round(h * (1.0 - ease)))
            if 0 < shift_y < h:
                out[shift_y:, :] = work[: h - shift_y, :]
            elif shift_y == 0:
                out = work.copy()
            return out

        elif effect == "slide_down":
            # Geser Turun (Atas -> Bawah): Datang dari atas bergerak ke bawah
            out = np.zeros_like(work)
            shift_y = int(round(h * (1.0 - ease)))
            if 0 < shift_y < h:
                out[: h - shift_y, :] = work[shift_y:, :]
            elif shift_y == 0:
                out = work.copy()
            return out

        elif effect == "zoom_in":
            # Zoom In: Mulai dari skala 0 (0 pixel terlihat) tumbuh hingga 100%
            scale_f = max(0.001, ease)
            M = cv2.getRotationMatrix2D((w / 2.0, h / 2.0), 0.0, scale_f)
            return cv2.warpAffine(work, M, (w, h), flags=cv2.INTER_LINEAR, borderMode=cv2.BORDER_CONSTANT, borderValue=(0, 0, 0))

        elif effect == "zoom_out":
            scale_f = 2.4 - 1.4 * ease
            M = cv2.getRotationMatrix2D((w / 2.0, h / 2.0), 0.0, scale_f)
            return cv2.warpAffine(work, M, (w, h), flags=cv2.INTER_LINEAR, borderMode=cv2.BORDER_CONSTANT, borderValue=(0, 0, 0))

        elif effect == "spin_reveal":
            # Spin Reveal: Mulai dari skala 0 (0 pixel terlihat) berputar masuk
            ang_deg = (1.0 - ease) * 360.0
            scale_f = max(0.001, ease)
            M = cv2.getRotationMatrix2D((w / 2.0, h / 2.0), ang_deg, scale_f)
            return cv2.warpAffine(work, M, (w, h), flags=cv2.INTER_LINEAR, borderMode=cv2.BORDER_CONSTANT, borderValue=(0, 0, 0))

        return work

    _TEXT_FONT_CACHE: dict = {}
    _TEXT_FONT_MAP = {
        "Arial": "arialbd.ttf",
        "arialbd.ttf": "arialbd.ttf",
        "impact.ttf": "impact.ttf",
        "consolab.ttf": "consolab.ttf",
        "courbd.ttf": "courbd.ttf",
        "seguibl.ttf": "seguibl.ttf",
        "ariblk.ttf": "ariblk.ttf",
        "verdanab.ttf": "verdanab.ttf",
        "trebucbd.ttf": "trebucbd.ttf",
        "georgiab.ttf": "georgiab.ttf",
        "timesbd.ttf": "timesbd.ttf",
        "comicbd.ttf": "comicbd.ttf",
        "tahomabd.ttf": "tahomabd.ttf",
        "candarab.ttf": "candarab.ttf",
        "gabriola.ttf": "gabriola.ttf",
    }

    @classmethod
    def _load_pil_font(cls, font_key: str, px_size: int):
        px_size = max(10, min(260, int(px_size)))
        cache_key = (font_key, px_size)
        if cache_key in cls._TEXT_FONT_CACHE:
            return cls._TEXT_FONT_CACHE[cache_key]
        from PIL import ImageFont
        fname = cls._TEXT_FONT_MAP.get(font_key, font_key)
        candidates = [
            fname,
            os.path.join(r"C:\Windows\Fonts", fname),
            os.path.join(r"C:\Windows\Fonts", "arialbd.ttf"),
        ]
        loaded = None
        for p in candidates:
            try:
                if os.path.exists(p):
                    loaded = ImageFont.truetype(p, px_size)
                    break
            except Exception:
                continue
        if loaded is None:
            try:
                loaded = ImageFont.truetype("arial.ttf", px_size)
            except Exception:
                loaded = ImageFont.load_default()
        if len(cls._TEXT_FONT_CACHE) > 96:
            cls._TEXT_FONT_CACHE.clear()
        cls._TEXT_FONT_CACHE[cache_key] = loaded
        return loaded

    @classmethod
    def render_text_frame(cls, clip, rel_time: float, track=None, bg_img: Optional[np.ndarray] = None, width: int = 400, height: int = 200) -> np.ndarray:
        """
        Renders animated text frame with custom TrueType font, font size, color, shift (offset_x/offset_y),
        rotation, flip, and motion modes:
        - scroll_left_right, scroll_right_left, scroll_top_bottom, scroll_bottom_top, umbrella_ring, static.
        """
        from PIL import Image, ImageDraw
        content = getattr(clip, "text_content", "MIXTRIX") or "MIXTRIX"
        font_key = getattr(clip, "text_font", "arialbd.ttf") or "arialbd.ttf"
        scale_x = max(0.1, float(getattr(clip, "scale_x", getattr(clip, "scale", 1.0))))
        scale_y = max(0.1, float(getattr(clip, "scale_y", getattr(clip, "scale", 1.0))))
        base_size = float(getattr(clip, "text_size", 40))
        px_size = max(12, int(round(base_size * 1.15)))
        raw_tc = getattr(clip, "text_color", (0, 229, 255)) or (0, 229, 255)
        color = tuple(int(c) for c in raw_tc[:3]) if len(raw_tc) >= 3 else (0, 229, 255)
        anim_mode = getattr(clip, "text_anim_mode", "scroll_left_right")
        ring_row = getattr(clip, "text_ring_row", 0)
        bg_mode = getattr(clip, "text_bg_mode", "transparent")
        raw_bc = getattr(clip, "text_bg_color", (0, 0, 0)) or (0, 0, 0)
        bg_col = tuple(int(c) for c in raw_bc[:3]) if len(raw_bc) >= 3 else (0, 0, 0)
        spd = float(getattr(clip, "speed", 1.0))
        off_x = int(getattr(clip, "offset_x", 0))
        off_y = int(getattr(clip, "offset_y", 0))
        rot = float(getattr(clip, "rotation", 0.0))
        flip_h = bool(getattr(clip, "flip_h", False))
        flip_v = bool(getattr(clip, "flip_v", False))

        # 1. Base canvas background
        from .procedural_generator import ProceduralGenerator
        if bg_mode == "solid_color":
            img = np.zeros((height, width, 3), dtype=np.uint8)
            img[:] = bg_col
        elif bg_mode == "solid_black":
            img = np.zeros((height, width, 3), dtype=np.uint8)
        elif bg_mode == "rainbow":
            img = ProceduralGenerator.generate_rainbow(width=width, height=height, phase=(rel_time * 0.3 * spd) % 1.0)
        elif bg_mode == "gradient":
            img = ProceduralGenerator.generate_gradient(width=width, height=height, color1=getattr(clip, "color1", (0, 229, 255)), color2=getattr(clip, "color2", (213, 0, 249)))
        else: # "transparent" (over background material if present)
            if bg_img is not None:
                if bg_img.shape[0] != height or bg_img.shape[1] != width:
                    img = cv2.resize(bg_img, (width, height), interpolation=cv2.INTER_AREA).copy()
                else:
                    img = bg_img.copy()
            else:
                img = np.zeros((height, width, 3), dtype=np.uint8)

        # 2. Render crisp glyph bitmap at base size, then stretch independently by scale_x & scale_y!
        font = cls._load_pil_font(font_key, px_size)
        stroke_w = max(1, int(round(px_size * 0.05)))
        dummy = Image.new("RGBA", (1, 1))
        ddraw = ImageDraw.Draw(dummy)
        bbox = ddraw.textbbox((0, 0), content, font=font, stroke_width=stroke_w)
        raw_tw = max(1, bbox[2] - bbox[0])
        raw_th = max(1, bbox[3] - bbox[1])
        bx_off = bbox[0]
        by_off = bbox[1]

        glyph_pad = stroke_w + 4
        glyph_img = Image.new("RGBA", (raw_tw + 2 * glyph_pad, raw_th + 2 * glyph_pad), (0, 0, 0, 0))
        gdraw = ImageDraw.Draw(glyph_img)
        gdraw.text(
            (glyph_pad - bx_off, glyph_pad - by_off),
            content,
            font=font,
            fill=(color[0], color[1], color[2], 255),
            stroke_width=stroke_w,
            stroke_fill=(0, 0, 0, 255),
        )

        # Apply independent Scale X (width) & Scale Y (height), clamped safely to avoid huge PIL buffers
        tw = max(2, min(4096, int(round(glyph_img.width * scale_x))))
        th = max(2, min(2048, int(round(glyph_img.height * scale_y))))
        if tw != glyph_img.width or th != glyph_img.height:
            glyph_img = glyph_img.resize((tw, th), Image.Resampling.BILINEAR)

        pad = int(stroke_w + 35)

        if anim_mode == "scroll_left_right":
            total_travel = width + tw + 2 * pad
            pos_x = int(-tw - pad + ((rel_time * spd * 90.0) % total_travel)) + off_x
            pos_y = int((height - th) / 2.0) + off_y
        elif anim_mode == "scroll_right_left":
            total_travel = width + tw + 2 * pad
            pos_x = int(width + pad - ((rel_time * spd * 90.0) % total_travel)) + off_x
            pos_y = int((height - th) / 2.0) + off_y
        elif anim_mode == "scroll_top_bottom":
            total_travel = height + th + 2 * pad
            pos_x = int((width - tw) / 2.0) + off_x
            pos_y = int(-th - pad + ((rel_time * spd * 60.0) % total_travel)) + off_y
        elif anim_mode == "scroll_bottom_top":
            total_travel = height + th + 2 * pad
            pos_x = int((width - tw) / 2.0) + off_x
            pos_y = int(height + pad - ((rel_time * spd * 60.0) % total_travel)) + off_y
        elif anim_mode == "umbrella_ring":
            y_ratio = float(np.clip(ring_row, 0, 32)) / 32.0
            row_y = int(y_ratio * (height - 1))
            total_travel = width + tw + 2 * pad
            pos_x = int(-tw - pad + ((rel_time * spd * 90.0) % total_travel)) + off_x
            pos_y = int(np.clip(row_y - th // 2, 2, max(2, height - th - 2))) + off_y
        else:
            # Static centered + user shift X/Y
            pos_x = int((width - tw) / 2.0) + off_x
            pos_y = int((height - th) / 2.0) + off_y

        # 3. Paste scaled glyph onto transparent RGBA layer & apply optional Flip / Rotation
        txt_layer = Image.new("RGBA", (width, height), (0, 0, 0, 0))
        txt_layer.paste(glyph_img, (pos_x, pos_y), glyph_img)

        if flip_h:
            txt_layer = txt_layer.transpose(Image.Transpose.FLIP_LEFT_RIGHT)
        if flip_v:
            txt_layer = txt_layer.transpose(Image.Transpose.FLIP_TOP_BOTTOM)
        if abs(rot) > 0.1:
            txt_layer = txt_layer.rotate(-rot, resample=Image.Resampling.BILINEAR, expand=False)

        # 4. Alpha composite text layer onto base image
        txt_arr = np.array(txt_layer)
        alpha = txt_arr[:, :, 3:4].astype(np.float32) / 255.0
        if alpha.max() > 0.0:
            blended = txt_arr[:, :, :3].astype(np.float32) * alpha + img.astype(np.float32) * (1.0 - alpha)
            img = np.clip(blended, 0, 255).astype(np.uint8)

        return img

    @classmethod
    def sample_umbrella_frame(
        cls, 
        source_img_rgb: np.ndarray, 
        gamma_val: float = 2.2, 
        brightness: float = 1.0,
        channel_mode: int = 0,
        return_bytes: bool = True,
        return_colors: bool = True,
        return_numpy: bool = False,
        preserve_square_aspect: bool = False,
    ) -> Tuple[bytes, Any]:
        """
        Samples an image into the 33-row center-aligned zig-zag LED Payung pattern.
        Total 1,352 LEDs (4,056 bytes).
        P1 = 990 LEDs (23 rows), P2 = 362 LEDs (10 rows).
        channel_mode: 0 = All (1352 LEDs), 1 = P1 only (990 LEDs), 2 = P2 only (362 LEDs).
        When preserve_square_aspect=True and w != h, center-crops the largest 1:1 square
        so circular/square graphics in 16:9 videos or images never appear squashed (gepeng/oval) on Payung.
        """
        h, w = source_img_rgb.shape[:2]
        use_sq = bool(preserve_square_aspect and abs(w - h) > 2)
        c_key = (h, w, use_sq)
        flat_idx = cls._UMBRELLA_IDX_CACHE.get(c_key)
        if flat_idx is None:
            if use_sq:
                side = float(min(w, h) - 1)
                x_off = (w - 1 - side) * 0.5
                y_off = (h - 1 - side) * 0.5
                coords_x = np.clip(np.round(x_off + cls._UMBRELLA_NORM_X * side), 0, w - 1).astype(np.int32)
                coords_y = np.clip(np.round(y_off + cls._UMBRELLA_NORM_Y * side), 0, h - 1).astype(np.int32)
            else:
                coords_y = np.clip(np.round(cls._UMBRELLA_NORM_Y * (h - 1)), 0, h - 1).astype(np.int32)
                coords_x = np.clip(np.round(cls._UMBRELLA_NORM_X * (w - 1)), 0, w - 1).astype(np.int32)
            flat_idx = coords_y * w + coords_x
            cls._UMBRELLA_IDX_CACHE[c_key] = flat_idx

        if source_img_rgb.dtype != np.uint8:
            src_u8 = np.clip(source_img_rgb, 0, 255).astype(np.uint8)
        else:
            src_u8 = source_img_rgb

        raw_pixels = src_u8.reshape(-1, 3)[flat_idx] # shape (1352, 3), dtype=uint8
        lut = cls.create_gamma_lut(gamma_val, brightness)
        sampled_pixels = lut[raw_pixels]

        if channel_mode == 1:
            sampled_pixels = sampled_pixels[cls._UMBRELLA_IS_P1]
        elif channel_mode == 2:
            sampled_pixels = sampled_pixels[~cls._UMBRELLA_IS_P1]

        if not sampled_pixels.flags['C_CONTIGUOUS']:
            sampled_pixels = np.ascontiguousarray(sampled_pixels)

        raw_bytes = sampled_pixels.tobytes() if return_bytes else b""
        if return_numpy:
            led_colors = sampled_pixels
        elif return_colors:
            led_colors = sampled_pixels.tolist()
        else:
            led_colors = []
        return raw_bytes, led_colors

    @classmethod
    def sample_umbrella_v1_frame(
        cls,
        source_img_rgb: np.ndarray,
        gamma_val: float = 2.2,
        brightness: float = 1.0,
        channel_mode: int = 0,
        return_bytes: bool = True,
        return_colors: bool = True,
        return_numpy: bool = False,
        preserve_square_aspect: bool = False,
    ) -> Tuple[bytes, Any]:
        """
        Samples an image into the 1,108-LED Payung V1 physical layout (3,324 bytes/frame):
        - P1: 554 LEDs (center-left -> zig-zag down, 24 dead turnaround LEDs masked black)
        - P2: 554 LEDs (center-right -> zig-zag up, 24 dead turnaround LEDs masked black)
        """
        h, w = source_img_rgb.shape[:2]
        use_sq = bool(preserve_square_aspect and abs(w - h) > 2)
        c_key = (h, w, use_sq)
        flat_idx = cls._UMBRELLA_V1_IDX_CACHE.get(c_key)
        if flat_idx is None:
            if use_sq:
                side = float(min(w, h) - 1)
                x_off = (w - 1 - side) * 0.5
                y_off = (h - 1 - side) * 0.5
                coords_x = np.clip(np.round(x_off + cls._UMBRELLA_V1_NORM_X * side), 0, w - 1).astype(np.int32)
                coords_y = np.clip(np.round(y_off + cls._UMBRELLA_V1_NORM_Y * side), 0, h - 1).astype(np.int32)
            else:
                coords_y = np.clip(np.round(cls._UMBRELLA_V1_NORM_Y * (h - 1)), 0, h - 1).astype(np.int32)
                coords_x = np.clip(np.round(cls._UMBRELLA_V1_NORM_X * (w - 1)), 0, w - 1).astype(np.int32)
            flat_idx = coords_y * w + coords_x
            cls._UMBRELLA_V1_IDX_CACHE[c_key] = flat_idx

        src_u8 = source_img_rgb if source_img_rgb.dtype == np.uint8 else np.clip(source_img_rgb, 0, 255).astype(np.uint8)
        raw_pixels = src_u8.reshape(-1, 3)[flat_idx]
        lut = cls.create_gamma_lut(gamma_val, brightness)
        sampled_pixels = lut[raw_pixels].copy()
        # Force all 42 physical turnaround LEDs strictly dark (0,0,0)
        sampled_pixels[cls._UMBRELLA_V1_DEAD_MASK] = 0

        if channel_mode == 1:
            sampled_pixels = sampled_pixels[cls._UMBRELLA_V1_IS_P1]
        elif channel_mode == 2:
            sampled_pixels = sampled_pixels[~cls._UMBRELLA_V1_IS_P1]

        if not sampled_pixels.flags["C_CONTIGUOUS"]:
            sampled_pixels = np.ascontiguousarray(sampled_pixels)

        raw_bytes = sampled_pixels.tobytes() if return_bytes else b""
        if return_numpy:
            led_colors = sampled_pixels
        elif return_colors:
            led_colors = sampled_pixels.tolist()
        else:
            led_colors = []
        return raw_bytes, led_colors

    @classmethod
    def sample_umbrella_v1_from_canvas(
        cls,
        xf_rgb: np.ndarray,
        crop: Optional[list],
        gamma_val: float = 1.0,
        brightness: float = 1.0,
    ) -> np.ndarray:
        """Zero-resize vectorized 1,832-LED sampler directly from a shared Master Canvas RGB frame."""
        h_c, w_c = xf_rgb.shape[:2]
        if not crop or len(crop) != 4:
            _, leds = cls.sample_umbrella_v1_frame(
                xf_rgb, gamma_val=gamma_val, brightness=brightness, return_bytes=False, return_numpy=True
            )
            return leds
        cx0, cy0, cx1, cy1 = float(crop[0]), float(crop[1]), float(crop[2]), float(crop[3])
        if cx1 <= cx0 or cy1 <= cy0:
            return np.zeros((len(cls._UMBRELLA_V1_NORM_X), 3), dtype=np.uint8)

        c_key = ("umbrella_v1", h_c, w_c, round(cx0, 4), round(cy0, 4), round(cx1, 4), round(cy1, 4))
        cached_idx = cls._DIRECT_CANVAS_IDX_CACHE.get(c_key)
        if cached_idx is None:
            px0_f, py0_f = cx0 * w_c, cy0 * h_c
            px1_f, py1_f = cx1 * w_c, cy1 * h_c
            px = px0_f + cls._UMBRELLA_V1_NORM_X * max(0.0, (px1_f - px0_f) - 1.0)
            py = py0_f + cls._UMBRELLA_V1_NORM_Y * max(0.0, (py1_f - py0_f) - 1.0)
            in_b = (px >= -0.5) & (px < (w_c - 0.5)) & (py >= -0.5) & (py < (h_c - 0.5))
            ix = np.clip((px + 0.5).astype(np.int32), 0, max(0, w_c - 1))
            iy = np.clip((py + 0.5).astype(np.int32), 0, max(0, h_c - 1))
            flat_all = iy * w_c + ix
            all_in = bool(np.all(in_b))
            if all_in:
                cached_idx = (True, None, flat_all)
            else:
                v_idx = np.flatnonzero(in_b).astype(np.int32)
                cached_idx = (False, v_idx, flat_all[v_idx])
            if len(cls._DIRECT_CANVAS_IDX_CACHE) >= 512:
                cls._DIRECT_CANVAS_IDX_CACHE.clear()
            cls._DIRECT_CANVAS_IDX_CACHE[c_key] = cached_idx

        all_in, v_idx, flat_src_idx = cached_idx
        src_u8 = xf_rgb if xf_rgb.dtype == np.uint8 else np.clip(xf_rgb, 0, 255).astype(np.uint8)
        flat_rgb = src_u8.reshape(-1, 3)
        if all_in:
            raw_pixels = flat_rgb[flat_src_idx]
        else:
            raw_pixels = np.zeros((len(cls._UMBRELLA_V1_NORM_X), 3), dtype=np.uint8)
            if v_idx is not None and len(v_idx) > 0:
                raw_pixels[v_idx] = flat_rgb[flat_src_idx]
        lut = cls.create_gamma_lut(gamma_val, brightness)
        out = lut[raw_pixels].copy()
        out[cls._UMBRELLA_V1_DEAD_MASK] = 0
        return out

    @classmethod
    def sample_costume_frame(
        cls,
        source_img_rgb: np.ndarray,
        gamma_val: float = 2.2,
        brightness: float = 1.0,
        return_bytes: bool = True,
        return_colors: bool = True,
        return_numpy: bool = False,
    ) -> Tuple[bytes, Any]:
        """Samples an image into the 320-LED full-body Costume layout (960 bytes/frame)."""
        h, w = source_img_rgb.shape[:2]
        flat_idx = cls._COSTUME_IDX_CACHE.get((h, w))
        if flat_idx is None:
            coords_y = np.clip(np.round(cls._COSTUME_NORM_Y * (h - 1)), 0, h - 1).astype(np.int32)
            coords_x = np.clip(np.round(cls._COSTUME_NORM_X * (w - 1)), 0, w - 1).astype(np.int32)
            flat_idx = coords_y * w + coords_x
            cls._COSTUME_IDX_CACHE[(h, w)] = flat_idx

        src_u8 = source_img_rgb if source_img_rgb.dtype == np.uint8 else np.clip(source_img_rgb, 0, 255).astype(np.uint8)
        raw_pixels = src_u8.reshape(-1, 3)[flat_idx]
        lut = cls.create_gamma_lut(gamma_val, brightness)
        sampled_pixels = lut[raw_pixels]
        if not sampled_pixels.flags["C_CONTIGUOUS"]:
            sampled_pixels = np.ascontiguousarray(sampled_pixels)

        raw_bytes = sampled_pixels.tobytes() if return_bytes else b""
        if return_numpy:
            led_colors = sampled_pixels
        elif return_colors:
            led_colors = sampled_pixels.tolist()
        else:
            led_colors = []
        return raw_bytes, led_colors

    @classmethod
    def sample_costume_canvas_direct(
        cls,
        xf_rgb: np.ndarray,
        crop: List[float],
        gamma_val: float = 1.0,
        brightness: float = 1.0,
    ) -> np.ndarray:
        """Vectorized 320-LED sampler directly from a shared Canvas RGB frame using the Costume crop rectangle."""
        h_c, w_c = xf_rgb.shape[:2]
        if not crop or len(crop) != 4:
            _, leds = cls.sample_costume_frame(xf_rgb, gamma_val=gamma_val, brightness=brightness, return_bytes=False, return_numpy=True)
            return leds
        cx0, cy0, cx1, cy1 = float(crop[0]), float(crop[1]), float(crop[2]), float(crop[3])
        if cx1 <= cx0 or cy1 <= cy0:
            return np.zeros((len(cls._COSTUME_NORM_X), 3), dtype=np.uint8)

        c_key = ("costume", h_c, w_c, round(cx0, 4), round(cy0, 4), round(cx1, 4), round(cy1, 4))
        cached_idx = cls._DIRECT_CANVAS_IDX_CACHE.get(c_key)
        if cached_idx is None:
            px0_f, py0_f = cx0 * w_c, cy0 * h_c
            px1_f, py1_f = cx1 * w_c, cy1 * h_c
            px = px0_f + cls._COSTUME_NORM_X * max(0.0, (px1_f - px0_f) - 1.0)
            py = py0_f + cls._COSTUME_NORM_Y * max(0.0, (py1_f - py0_f) - 1.0)
            in_b = (px >= -0.5) & (px < (w_c - 0.5)) & (py >= -0.5) & (py < (h_c - 0.5))
            ix = np.clip((px + 0.5).astype(np.int32), 0, max(0, w_c - 1))
            iy = np.clip((py + 0.5).astype(np.int32), 0, max(0, h_c - 1))
            flat_all = iy * w_c + ix
            all_in = bool(np.all(in_b))
            if all_in:
                cached_idx = (True, None, flat_all)
            else:
                v_idx = np.flatnonzero(in_b).astype(np.int32)
                cached_idx = (False, v_idx, flat_all[v_idx])
            if len(cls._DIRECT_CANVAS_IDX_CACHE) >= 512:
                cls._DIRECT_CANVAS_IDX_CACHE.clear()
            cls._DIRECT_CANVAS_IDX_CACHE[c_key] = cached_idx

        all_in, v_idx, flat_src_idx = cached_idx
        src_u8 = xf_rgb if xf_rgb.dtype == np.uint8 else np.clip(xf_rgb, 0, 255).astype(np.uint8)
        flat_rgb = src_u8.reshape(-1, 3)
        if all_in:
            raw_pixels = flat_rgb[flat_src_idx]
        else:
            raw_pixels = np.zeros((len(cls._COSTUME_NORM_X), 3), dtype=np.uint8)
            if len(v_idx) > 0:
                raw_pixels[v_idx] = flat_rgb[flat_src_idx]
        if abs(gamma_val - 1.0) < 1e-4 and abs(brightness - 1.0) < 1e-4:
            return raw_pixels if raw_pixels.flags.c_contiguous else np.ascontiguousarray(raw_pixels)
        lut = cls.create_gamma_lut(gamma_val, brightness)
        return np.ascontiguousarray(lut[raw_pixels])

    @classmethod
    def sample_leviwand_slice(
        cls, 
        source_col_rgb: np.ndarray, 
        gamma_val: float = 2.2, 
        brightness: float = 1.0,
        return_bytes: bool = True,
        return_colors: bool = True,
        return_numpy: bool = False
    ) -> Tuple[bytes, Any]:
        """
        Samples a vertical column into 58 LEDs for Leviwand (174 bytes).
        Vectorized zero-lag slice conversion.
        """
        if len(source_col_rgb.shape) == 2:
            source_col_rgb = source_col_rgb.reshape(-1, 1, 3)
        
        if source_col_rgb.shape[0] != LeviwandDeviceConfig.TOTAL_LEDS:
            resized = cv2.resize(
                source_col_rgb, 
                (1, LeviwandDeviceConfig.TOTAL_LEDS), 
                interpolation=cv2.INTER_AREA
            )
        else:
            resized = source_col_rgb

        processed = cls.apply_color_pipeline(resized, gamma_val, brightness)
        flat = np.ascontiguousarray(processed.reshape(LeviwandDeviceConfig.TOTAL_LEDS, 3))
        raw_bytes = flat.tobytes() if return_bytes else b""
        if return_numpy:
            led_colors = flat
        elif return_colors:
            led_colors = flat.tolist()
        else:
            led_colors = []
        return raw_bytes, led_colors

    @classmethod
    def sample_leviwand_dual_format(
        cls, 
        source_img_rgb: np.ndarray, 
        gamma_val: float = 2.2, 
        brightness: float = 1.0
    ) -> bytes:
        """
        Generates Dual-Format POV buffer (120 Orbit cols + 120 Spin cols = 240 columns x 58 LEDs = 41,760 bytes).
        """
        pov_data = cls.extract_leviwand_pov_buffers(source_img_rgb, gamma_val, brightness, mode="both", return_bytes=True)
        return pov_data['hybrid_bytes']

    @classmethod
    def extract_leviwand_pov_buffers(
        cls,
        source_img_rgb: np.ndarray,
        gamma_val: float = 2.2,
        brightness: float = 1.0,
        mode: str = "both",
        return_bytes: bool = True
    ) -> Dict[str, Any]:
        """
        Extracts Leviwand POV Buffers matching Web UI Trisuka Pixel Studio & Firmware:
        - Paket A: Orbit Tegak (Cartesian 120 cols x 58 LEDs, 20,880 bytes)
          In hardware, LED 0 (bottom near green chip) = imgY 57, LED 57 (top purple tip) = imgY 0.
          For display, orbit_grid is (58, 120, 3) right-side up (row 0 = top, row 57 = bottom).
        - Paket B: Spin 360 Polar Radial (120 cols x 58 LEDs from 240x240 square canvas, 20,880 bytes)
        - Dual Hybrid: orbit_bytes + spin_bytes (41,760 bytes)
        mode: "both" (or "hybrid"), "orbit", "spin"
        Vectorized NumPy lookups (< 0.15 ms execution).
        """
        mode_l = mode.lower()
        orbit_bytes = b""
        orbit_grid = None
        spin_bytes = b""
        spin_grid = None

        # --- 1. PAKET A: ORBIT TEGAK (Cartesian 120 cols x 58 LEDs) ---
        if mode_l in ("both", "hybrid", "orbit"):
            orbit_resized = cv2.resize(source_img_rgb, (120, 58), interpolation=cv2.INTER_AREA)
            orbit_processed = cls.apply_color_pipeline(orbit_resized, gamma_val, brightness)
            # Authentic upright orientation for display: (58, 120, 3), row 0 = top, row 57 = bottom
            orbit_grid = orbit_processed
            if return_bytes:
                # Hardware wiring: LED 0 (bottom) = imgY 57, LED 57 (top) = imgY 0, column-major (120, 58, 3)
                orbit_bytes = np.ascontiguousarray(orbit_processed[::-1].transpose(1, 0, 2)).tobytes()

        # --- 2. PAKET B: SPIN 360 POLAR (120 cols x 58 LEDs from 240x240 square canvas) ---
        if mode_l in ("both", "hybrid", "spin"):
            spin_resized = cv2.resize(source_img_rgb, (240, 240), interpolation=cv2.INTER_AREA)
            raw_spin = spin_resized[cls._SPIN_SAMPLE_PY, cls._SPIN_SAMPLE_PX] # (120, 58, 3)
            if raw_spin.dtype != np.uint8:
                raw_spin = np.clip(raw_spin, 0, 255).astype(np.uint8)
            lut = cls.create_gamma_lut(gamma_val, brightness)
            sampled_spin = lut[raw_spin]
            spin_grid = sampled_spin.transpose(1, 0, 2) # (58, 120, 3) where index 0 = LED 0, index 57 = LED 57
            if return_bytes:
                spin_bytes = np.ascontiguousarray(sampled_spin).tobytes()

        hybrid_bytes = (orbit_bytes + spin_bytes) if return_bytes else b""

        return {
            'orbit_bytes': orbit_bytes,
            'orbit_grid': orbit_grid,
            'spin_bytes': spin_bytes,
            'spin_grid': spin_grid,
            'hybrid_bytes': hybrid_bytes
        }

    @classmethod
    def read_animation_frame(cls, bin_path: str, time_sec: float) -> Optional[np.ndarray]:
        """
        Reads a single RGB frame from a .bin animation at time_sec.
        Supports TRZK format: 16-byte header followed by RGB frames.
        Uses in-memory cache to eliminate repetitive disk I/O.
        Returns:
            np.ndarray of shape (height, width, 3) in RGB, or None on error.
        """
        if not os.path.exists(bin_path):
            return None
        try:
            mtime = os.path.getmtime(bin_path)
            cached = cls._bin_cache.get(bin_path)
            if cached is None or cached[0] != mtime:
                with open(bin_path, "rb") as f:
                    header = f.read(16)
                    if len(header) < 16:
                        return None
                    magic, w, h, n_frames, fps = struct.unpack("<4sHHHH", header[:12])
                    if magic != b"TRZK" or n_frames == 0 or w == 0 or h == 0:
                        return None
                    data = f.read()
                    cls._bin_cache[bin_path] = (mtime, data, w, h, n_frames, fps)
                    cached = cls._bin_cache[bin_path]

            _, data, w, h, n_frames, fps = cached
            frame_idx = int(max(0.0, float(time_sec)) * fps + 0.5) % n_frames
            frame_bytes_len = w * h * 3
            offset = frame_idx * frame_bytes_len
            if offset + frame_bytes_len > len(data):
                return None
            frame_arr = np.frombuffer(data[offset : offset + frame_bytes_len], dtype=np.uint8).reshape((h, w, 3))
            return frame_arr
        except Exception:
            return None

    @staticmethod
    def _fast_downscale_bgr_to_rgb(bgr_frame: np.ndarray) -> np.ndarray:
        """Fast downscale (max width 320px for crisp Multi-Device Canvas LEDs) & BGR->RGB conversion."""
        w = bgr_frame.shape[1]
        if w >= 640:
            step = max(1, w // 320)
            return np.ascontiguousarray(bgr_frame[::step, ::step, ::-1])
        elif w > 320:
            scale = 320.0 / w
            new_h = max(2, int(bgr_frame.shape[0] * scale))
            resized = cv2.resize(bgr_frame, (320, new_h), interpolation=cv2.INTER_AREA)
            return cv2.cvtColor(resized, cv2.COLOR_BGR2RGB)
        return cv2.cvtColor(bgr_frame, cv2.COLOR_BGR2RGB)

    @classmethod
    def peek_cached_video_frame(cls, video_path: str, frame_idx: int) -> Optional[np.ndarray]:
        """Fast lock-light RAM lookup for pre-decoded 320px RGB video frames (shared with Canvas Studio)."""
        if not video_path:
            return None
        key = (video_path, int(frame_idx))
        with cls._video_lru_lock:
            frm = cls._video_frame_lru.get(key)
            if frm is not None:
                cls._video_frame_lru.move_to_end(key)
            return frm

    @classmethod
    def _store_video_lru(cls, video_path: str, frame_idx: int, rgb_frame: np.ndarray):
        key = (video_path, frame_idx)
        with cls._video_lru_lock:
            cls._video_frame_lru[key] = rgb_frame
            cls._video_frame_lru.move_to_end(key)
            while len(cls._video_frame_lru) > cls._VIDEO_LRU_MAX:
                cls._video_frame_lru.popitem(last=False)

    @classmethod
    def _prefetch_video_window(cls, video_path: str, start_frame: int, count: int = 260):
        """
        Rolling background lookahead prefetcher: decodes upcoming frames sequentially on a
        single-thread low-contention worker so MP4 playback NEVER stalls or starves the UI thread!
        """
        if not video_path or not os.path.exists(video_path):
            return
        meta = cls._video_meta.get(video_path)
        if not meta:
            return
        total_f = int(meta.get("frames") or 0)
        start_frame = max(0, int(start_frame))
        if total_f <= 0 or start_frame >= total_f:
            return
        count = min(int(count), max(25, int(cls._VIDEO_LRU_MAX * 0.65)))
        win_bucket = (video_path, start_frame // max(25, min(100, count // 2)))
        with cls._video_lru_lock:
            if win_bucket in cls._prefetch_windows:
                return
            cls._prefetch_windows.add(win_bucket)

        def _worker():
            if not cls._prefetch_sem.acquire(blocking=False):
                with cls._video_lru_lock:
                    cls._prefetch_windows.discard(win_bucket)
                return
            cls._prefetch_active += 1
            cap = None
            try:
                import time as _t
                cap = cv2.VideoCapture(video_path)
                if not cap.isOpened():
                    return
                if start_frame > 0:
                    cap.set(cv2.CAP_PROP_POS_FRAMES, start_frame)
                end_f = min(total_f, start_frame + count)
                for step_i, idx in enumerate(range(start_frame, end_f)):
                    if video_path in cls._prewarm_cancel:
                        break
                    ret, bgr = cap.read()
                    if not ret or bgr is None:
                        break
                    key = (video_path, idx)
                    with cls._video_lru_lock:
                        already = key in cls._video_frame_lru
                    if not already:
                        rgb = cls._fast_downscale_bgr_to_rgb(bgr)
                        cls._store_video_lru(video_path, idx, rgb)
                    # Yield GIL every 4 frames so 50Hz Qt UI thread stays 100% stutter-free
                    if (step_i & 3) == 3:
                        _t.sleep(0.003)
            except Exception:
                pass
            finally:
                cls._prefetch_active = max(0, cls._prefetch_active - 1)
                if cap is not None:
                    try:
                        cap.release()
                    except Exception:
                        pass
                with cls._video_lru_lock:
                    cls._prefetch_windows.discard(win_bucket)
                cls._prefetch_sem.release()

        threading.Thread(target=_worker, daemon=True).start()

    @classmethod
    def prewarm_video_cache(cls, video_path: str, max_frames: int = 450, start_sec: float = 0.0):
        """
        Spawns a background daemon thread to sequentially decode and downscale video frames
        into the thread-safe LRU cache starting at start_sec (e.g. Canvas trim-in offset).
        """
        if not video_path or not os.path.exists(video_path):
            return
        ext = os.path.splitext(video_path)[1].lower()
        if ext == ".gif":
            return
        prewarm_key = (video_path, round(max(0.0, float(start_sec or 0.0)), 1))
        with cls._video_lru_lock:
            if video_path in cls._prewarming_videos or prewarm_key in cls._prewarmed_done:
                return
            cls._prewarm_cancel.discard(video_path)
            cls._prewarming_videos.add(video_path)

        def _worker():
            cls._prewarm_sem.acquire()
            cap = None
            cancelled = False
            try:
                import time as _t
                cap = cv2.VideoCapture(video_path)
                if not cap.isOpened():
                    return
                fps = cap.get(cv2.CAP_PROP_FPS) or 25.0
                n_frames = int(cap.get(cv2.CAP_PROP_FRAME_COUNT) or 0)
                if video_path not in cls._video_meta and n_frames > 0:
                    cls._video_meta[video_path] = {"fps": fps, "frames": n_frames}
                start_idx = max(0, int(max(0.0, float(start_sec or 0.0)) * fps + 0.5))
                if n_frames > 0 and start_idx >= n_frames:
                    start_idx = 0
                if start_idx > 0:
                    cap.set(cv2.CAP_PROP_POS_FRAMES, start_idx)
                eff_max = min(int(max_frames), max(30, int(cls._VIDEO_LRU_MAX * 0.80)))
                end_idx = min(n_frames, start_idx + eff_max) if n_frames > 0 else (start_idx + eff_max)
                for step_i, idx in enumerate(range(start_idx, end_idx)):
                    if video_path in cls._prewarm_cancel:
                        cancelled = True
                        break
                    # Yield immediately while live playback prefetcher is active so only 1 FFmpeg decode runs at once
                    while cls._prefetch_active > 0 and video_path not in cls._prewarm_cancel:
                        _t.sleep(0.008)
                    ret, bgr = cap.read()
                    if not ret or bgr is None:
                        break
                    key = (video_path, idx)
                    with cls._video_lru_lock:
                        already = key in cls._video_frame_lru
                    if not already:
                        rgb = cls._fast_downscale_bgr_to_rgb(bgr)
                        cls._store_video_lru(video_path, idx, rgb)
                    if (step_i & 3) == 3:
                        _t.sleep(0.003)
                if not cancelled:
                    with cls._video_lru_lock:
                        cls._prewarmed_done.add(prewarm_key)
            except Exception:
                pass
            finally:
                if cap is not None:
                    try:
                        cap.release()
                    except Exception:
                        pass
                with cls._video_lru_lock:
                    cls._prewarming_videos.discard(video_path)
                    cls._prewarm_threads.pop(video_path, None)
                cls._prewarm_sem.release()

        t = threading.Thread(target=_worker, daemon=True)
        with cls._video_lru_lock:
            cls._prewarm_threads[video_path] = t
        t.start()

    @classmethod
    def get_video_duration(cls, video_path: str, default: float = 5.0) -> float:
        """
        Returns cached duration in seconds for a video file without repeatedly opening cv2.VideoCapture.
        """
        if not video_path or not os.path.exists(video_path):
            return default
        try:
            mtime = os.path.getmtime(video_path)
            cached = cls._video_duration_cache.get(video_path)
            if cached is not None and cached[0] == mtime:
                return cached[1]
            meta = cls._video_meta.get(video_path)
            if meta and meta.get("fps", 0) > 0 and meta.get("frames", 0) > 0:
                dur = max(0.5, float(meta["frames"]) / float(meta["fps"]))
                cls._video_duration_cache[video_path] = (mtime, dur)
                cls.prewarm_video_cache(video_path)
                return dur
            cap = cv2.VideoCapture(video_path)
            fps = cap.get(cv2.CAP_PROP_FPS) or 25.0
            frames = cap.get(cv2.CAP_PROP_FRAME_COUNT)
            cap.release()
            if fps > 0 and frames > 0:
                dur = max(0.5, float(frames) / float(fps))
                cls._video_meta[video_path] = {"fps": fps, "frames": frames}
            else:
                dur = default
            cls._video_duration_cache[video_path] = (mtime, dur)
            cls.prewarm_video_cache(video_path)
            return dur
        except Exception:
            return default

    @classmethod
    def _get_video_lock(cls, video_path: str) -> threading.Lock:
        with cls._video_cap_lock:
            lk = cls._video_path_locks.get(video_path)
            if lk is None:
                lk = threading.Lock()
                cls._video_path_locks[video_path] = lk
            return lk

    @classmethod
    def read_video_frame(cls, video_path: str, time_sec: float, loop: bool = True) -> Optional[np.ndarray]:
        """
        Extracts a single RGB frame from a video or GIF file at time_sec.
        Supports .mp4, .gif, .webm, .avi, .mov.
        Optimized with a 1500-frame background pre-warmed LRU Ring-Buffer Cache and sequential
        reading so timeline playback & MP4 export run at maximum memory bandwidth.
        """
        if not os.path.exists(video_path):
            return None

        ext = os.path.splitext(video_path)[1].lower()
        t_safe = max(0.0, float(time_sec))

        def _calc_frame_idx(fps_val: float, total_frames: float) -> int:
            tf = max(1, int(total_frames) if total_frames > 0 else 100)
            # Nearest-frame rounding (+0.5) eliminates 25Hz timer-jitter frame duplication/skipping!
            raw_idx = int(t_safe * fps_val + 0.5)
            if loop:
                return raw_idx % tf
            return max(0, min(tf - 1, raw_idx))

        # Handle animated GIF (capped at <=256px + LRU eviction to prevent RAM bloat)
        if ext == ".gif":
            cached = cls._gif_cache.get(video_path)
            if cached is None:
                try:
                    from PIL import Image, ImageSequence
                    im = Image.open(video_path)
                    frames = []
                    for frame in ImageSequence.Iterator(im):
                        rgb_im = frame.convert("RGB")
                        gw, gh = rgb_im.size
                        if max(gw, gh) > 256:
                            scale_g = 256.0 / float(max(gw, gh))
                            nw = max(16, int(round(gw * scale_g)))
                            nh = max(16, int(round(gh * scale_g)))
                            rgb_im = rgb_im.resize((nw, nh), Image.Resampling.BILINEAR)
                        frames.append(np.ascontiguousarray(np.array(rgb_im, dtype=np.uint8)))
                    while len(cls._gif_cache) >= cls._GIF_CACHE_MAX_FILES:
                        cls._gif_cache.popitem(last=False)
                    cls._gif_cache[video_path] = frames
                    cached = frames
                except Exception:
                    cached = None
            else:
                cls._gif_cache.move_to_end(video_path)

            if cached:
                idx = int(t_safe * 20.0 + 0.5) % len(cached)
                return cached[idx]

        # Check LRU cache first using cached metadata before touching cv2.VideoCapture
        meta = cls._video_meta.get(video_path)
        if meta is not None:
            frame_idx = _calc_frame_idx(meta["fps"], meta["frames"])
            lru_key = (video_path, frame_idx)
            need_prefetch = False
            with cls._video_lru_lock:
                cached_rgb = cls._video_frame_lru.get(lru_key)
                if cached_rgb is not None:
                    cls._video_frame_lru.move_to_end(lru_key)
                    # Rolling lookahead: if ~1.5s ahead isn't cached yet, prefetch it in background!
                    lookahead_off = min(45, max(12, cls._VIDEO_LRU_MAX // 4))
                    ahead_idx = frame_idx + lookahead_off
                    if ahead_idx < int(meta.get("frames") or 0) and (video_path, ahead_idx) not in cls._video_frame_lru:
                        need_prefetch = True
            if cached_rgb is not None:
                if need_prefetch:
                    cls._prefetch_video_window(video_path, frame_idx + max(8, lookahead_off - 10), count=240)
                return cached_rgb

        v_lock = cls._get_video_lock(video_path)
        with v_lock:
            # Re-check LRU after acquiring lock in case another thread just decoded it
            meta = cls._video_meta.get(video_path)
            if meta is not None:
                frame_idx = _calc_frame_idx(meta["fps"], meta["frames"])
                lru_key = (video_path, frame_idx)
                with cls._video_lru_lock:
                    cached_rgb = cls._video_frame_lru.get(lru_key)
                    if cached_rgb is not None:
                        cls._video_frame_lru.move_to_end(lru_key)
                        return cached_rgb

            # Open VideoCapture only on LRU cache miss
            cap = cls._video_caps.get(video_path)
            if cap is None or not cap.isOpened():
                cap = cv2.VideoCapture(video_path)
                cls._video_caps[video_path] = cap
                fps = cap.get(cv2.CAP_PROP_FPS) or 25.0
                n_frames = cap.get(cv2.CAP_PROP_FRAME_COUNT)
                cls._video_meta[video_path] = {"fps": fps, "frames": n_frames}
                cls._video_last_frame[video_path] = -999
                cls.prewarm_video_cache(video_path)

            meta = cls._video_meta.get(video_path, {"fps": 25.0, "frames": 100})
            frame_idx = _calc_frame_idx(meta["fps"], meta["frames"])

            # 1. Zero-lag LRU Ring-Buffer Lookup (thread-safe across pre-warm thread!)
            lru_key = (video_path, frame_idx)
            with cls._video_lru_lock:
                cached_rgb = cls._video_frame_lru.get(lru_key)
                if cached_rgb is not None:
                    cls._video_frame_lru.move_to_end(lru_key)
                    return cached_rgb

            last_f = cls._video_last_frame.get(video_path, -999)
            last_rgb = cls._video_last_rgb.get(video_path)

            if frame_idx == last_f and last_rgb is not None:
                return last_rgb

            # 2. Fast Sequential Path: Use lightweight cap.grab() for skipped frames up to 18 ahead (avoids H.264 keyframe seek!)
            delta = frame_idx - last_f
            ret = False
            bgr_frame = None
            if 1 <= delta <= 6:
                for step in range(delta):
                    ret, bgr_step = cap.read()
                    if not ret or bgr_step is None:
                        break
                    cur_step_idx = last_f + step + 1
                    rgb_step = cls._fast_downscale_bgr_to_rgb(bgr_step)
                    cls._store_video_lru(video_path, cur_step_idx, rgb_step)
                    cls._video_last_frame[video_path] = cur_step_idx
                    cls._video_last_rgb[video_path] = rgb_step
                if cls._video_last_frame.get(video_path) == frame_idx:
                    cls._prefetch_video_window(video_path, frame_idx + 1, count=260)
                    return cls._video_last_rgb[video_path]
            elif 7 <= delta <= 18:
                ok_grab = True
                for _ in range(delta - 1):
                    if not cap.grab():
                        ok_grab = False
                        break
                if ok_grab:
                    ret, bgr_frame = cap.read()
                else:
                    cap.set(cv2.CAP_PROP_POS_FRAMES, frame_idx)
                    ret, bgr_frame = cap.read()
            else:
                cap.set(cv2.CAP_PROP_POS_FRAMES, frame_idx)
                ret, bgr_frame = cap.read()

            if ret and bgr_frame is not None:
                rgb_frame = cls._fast_downscale_bgr_to_rgb(bgr_frame)
                cls._video_last_frame[video_path] = frame_idx
                cls._video_last_rgb[video_path] = rgb_frame
                cls._store_video_lru(video_path, frame_idx, rgb_frame)
                # Always launch background lookahead on cache miss so subsequent frames hit RAM in 0.0ms!
                cls._prefetch_video_window(video_path, frame_idx + 1, count=260)
                return rgb_frame

            # If non-looping seek near EOF failed (common with H.264 B-frame frame_count overshoot),
            # step back to the last decodable frame instead of wrongly rewinding to frame 0!
            if not loop and frame_idx > 0:
                for back in (2, 5, 10):
                    alt_idx = max(0, frame_idx - back)
                    cap.set(cv2.CAP_PROP_POS_FRAMES, alt_idx)
                    ret, bgr_frame = cap.read()
                    if ret and bgr_frame is not None:
                        rgb_frame = cls._fast_downscale_bgr_to_rgb(bgr_frame)
                        cls._video_last_frame[video_path] = alt_idx
                        cls._video_last_rgb[video_path] = rgb_frame
                        cls._store_video_lru(video_path, frame_idx, rgb_frame)
                        return rgb_frame
                if last_rgb is not None:
                    return last_rgb

            # Fallback rewind to frame 0
            cap.set(cv2.CAP_PROP_POS_FRAMES, 0)
            ret, bgr_frame = cap.read()
            if ret and bgr_frame is not None:
                rgb_frame = cls._fast_downscale_bgr_to_rgb(bgr_frame)
                cls._video_last_frame[video_path] = 0
                cls._video_last_rgb[video_path] = rgb_frame
                cls._store_video_lru(video_path, 0, rgb_frame)
                return rgb_frame

            return None

    @classmethod
    def release_video(cls, video_path: str = ""):
        """Releases cached VideoCapture object(s), cancels prewarm threads, and resets state."""
        if video_path:
            with cls._video_lru_lock:
                cls._prewarm_cancel.add(video_path)
                cls._prewarmed_done = {pk for pk in cls._prewarmed_done if pk[0] != video_path}
                t = cls._prewarm_threads.get(video_path)
            if t is not None and t.is_alive():
                t.join(timeout=1.5)
            v_lock = cls._get_video_lock(video_path)
            with v_lock:
                cap = cls._video_caps.pop(video_path, None)
                if cap is not None and cap.isOpened():
                    cap.release()
                cls._video_meta.pop(video_path, None)
                cls._video_last_frame.pop(video_path, None)
                cls._video_last_rgb.pop(video_path, None)
            with cls._video_lru_lock:
                cls._prewarm_cancel.discard(video_path)
                keys_to_del = [k for k in cls._video_frame_lru if k[0] == video_path]
                for k in keys_to_del:
                    cls._video_frame_lru.pop(k, None)
        else:
            with cls._video_lru_lock:
                all_paths = list(cls._prewarm_threads.keys())
                cls._prewarm_cancel.update(all_paths)
                threads = list(cls._prewarm_threads.values())
                cls._prewarmed_done.clear()
            for t in threads:
                if t is not None and t.is_alive():
                    t.join(timeout=1.5)
            with cls._video_cap_lock:
                caps_items = list(cls._video_caps.items())
                cls._video_caps.clear()
            for p, cap in caps_items:
                lk = cls._video_path_locks.get(p)
                if lk is not None:
                    with lk:
                        if cap is not None and cap.isOpened():
                            cap.release()
                elif cap is not None and cap.isOpened():
                    cap.release()
            cls._video_meta.clear()
            cls._video_last_frame.clear()
            cls._video_last_rgb.clear()
            with cls._video_lru_lock:
                cls._prewarm_cancel.clear()
                cls._video_frame_lru.clear()

    @classmethod
    def clear_caches(cls):
        """Clears all frame, image, and recolor caches to free memory."""
        cls._image_cache.clear()
        cls._bin_cache.clear()
        cls._recolor_lut_cache.clear()
        cls._video_last_rgb.clear()
        cls.release_video()
