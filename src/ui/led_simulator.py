"""
LED Dot Simulator Preview Canvas (Right Top):
- Real-time Multi-Track Simultaneous Preview:
  - LED Payung (1,352 LEDs, 33-row circular dome matrix with P1/P2 zone coloring & wire guides)
    Matches reference UI: dark obsidian card, circular canopy border, 33 rows of discrete P1 (cyan)
    and P2 (purple) LED dots, bottom-left P1/P2 legend, and bottom-right 'Garis Jalur Kabel' toggle.
  - Leviwand (58 LEDs):
    * Mode "Orbit": True-to-life 120×58 discrete Cartesian LED matrix preview (right-side up)
      showing exact 58-LED vertical resolution for logo/text legibility + sweeping physical wand.
    * Mode "Spinning": True-to-life 360° Polar POV preview mapping all 58 LEDs (both arms of the
      wand, LEDs 0..28 and 29..57) onto 29 concentric LED rings × 120 angular rays + rotating wand.
    * Mode "Vertical": Single 58-LED vertical wand bar with luminous glow.
"""

import math
from typing import List, Tuple, Optional, Dict, Any
import numpy as np
import cv2
from PySide6.QtWidgets import (
    QWidget, QVBoxLayout, QHBoxLayout, QPushButton, QCheckBox, QLabel, QFrame, QStackedWidget,
    QSlider, QSizePolicy
)
from PySide6.QtGui import (
    QPainter, QColor, QPen, QBrush, QFont, QImage, QPixmap, QLinearGradient, QRadialGradient, QPolygonF
)
from PySide6.QtCore import Qt, QRectF, QPointF, Signal, QTimer
from ..core.device_config import DeviceType, UmbrellaDeviceConfig, UmbrellaV1DeviceConfig, LeviwandDeviceConfig, CostumeDeviceConfig
from .stage_3d_view import AdvanceStagePanel


class LEDSimulatorCanvas(QWidget):
    # True-color 1:1 sRGB LUT: main_window.py already passes preview_gamma=1.0 (true sRGB)
    # so applying inverse gamma here would double-lift dark channels and wash out saturation!
    _DISPLAY_LUT: np.ndarray = np.arange(256, dtype=np.uint8)

    # Alternating neon accent palette matching Timeline device badges & 3D Stage 1:1
    _TRACK_ACCENTS = (
        QColor(0, 229, 255),   # 01 Cyan
        QColor(179, 136, 255), # 02 Purple
        QColor(0, 230, 118),   # 03 Emerald
        QColor(255, 215, 64),  # 04 Amber
        QColor(255, 64, 129),  # 05 Pink
    )

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setAttribute(Qt.WidgetAttribute.WA_OpaquePaintEvent, True)

        self.device_type: DeviceType = DeviceType.LEVIWAND
        self.track_name: str = "58 Visual Wand 1"
        self.current_led_colors: List[Tuple[int, int, int]] = []

        self.umbrella_mode: str = "Dome"   # Always "Dome" (Circular Canopy)
        self.leviwand_mode: str = "Orbit"  # "Orbit", "Spinning", "Vertical"
        self.show_guides: bool = False     # "Garis Jalur Kabel" default unchecked like reference photo
        self.show_video: bool = False
        self.is_3d_mode: bool = False      # Kept False (3D Orbit removed per user request)

        self.multi_tracks_data: List[Dict[str, Any]] = []

        # Precompute positions
        self.umbrella_positions = UmbrellaDeviceConfig.get_led_positions()
        self.umbrella_v1_positions = UmbrellaV1DeviceConfig.get_led_positions()
        self.umbrella_v1_dead_mask = UmbrellaV1DeviceConfig.get_dead_mask()
        self.wand_positions = LeviwandDeviceConfig.get_led_positions()
        self.costume_positions = CostumeDeviceConfig.get_led_positions()
        self.costume_silhouette = CostumeDeviceConfig.get_silhouette_polygon()

        # Vectorized precomputations for zero CPU overhead
        self._umbrella_nx = np.array([p[0] for p in self.umbrella_positions], dtype=np.float32)
        self._umbrella_ny = np.array([p[1] for p in self.umbrella_positions], dtype=np.float32)
        self._umbrella_v1_nx = np.array([p[0] for p in self.umbrella_v1_positions], dtype=np.float32)
        self._umbrella_v1_ny = np.array([p[1] for p in self.umbrella_v1_positions], dtype=np.float32)
        self._costume_nx = np.array([p[0] for p in self.costume_positions], dtype=np.float32)
        self._costume_ny = np.array([p[1] for p in self.costume_positions], dtype=np.float32)

        # Playhead animation step
        self.playhead_time: float = 0.0
        self.active_col_cursor: int = 0

        # Cached polar mapping buffers for zero-lag true-to-life POV Spinning
        self._cached_disc_size: int = 0
        self._cached_polar_data: Optional[Dict[str, np.ndarray]] = None

        # Cached circular stamp offsets & precomputed dome coordinates
        self._stamp_cache: Dict[int, List[Tuple[int, int]]] = {}
        self._stamp_layer_cache: Dict[int, Tuple[List[Tuple[int, int]], List[Tuple[int, int]], List[Tuple[int, int]]]] = {}
        self._dome_coord_cache: Dict[float, Tuple[int, np.ndarray, np.ndarray, int]] = {}
        self._costume_coord_cache: Dict[float, Tuple[int, np.ndarray, np.ndarray, int]] = {}
        self._rgba_scratch: Dict[int, np.ndarray] = {}

        # Cached fonts & pens to avoid per-frame allocations inside paintEvent
        self._font_empty = QFont("Inter", 11, QFont.Weight.Medium)
        self._font_label = QFont("Inter", 8, QFont.Weight.DemiBold)
        self._font_header = QFont("Inter", 8, QFont.Weight.Bold)
        self._font_mono = QFont("Consolas", 8)

        # Cached background pixmap for Umbrella Dome, Costume suit & main 2D stage canvas
        self._cached_umbrella_key: Optional[Tuple[float, bool]] = None
        self._cached_umbrella_bg: Optional[QPixmap] = None
        self._cached_costume_key: Optional[float] = None
        self._cached_costume_bg: Optional[QPixmap] = None
        self._cached_stage_bg_key: Optional[Tuple[int, int, float]] = None
        self._cached_stage_bg_pix: Optional[QPixmap] = None

        self.setStyleSheet("background-color: #05070b; border-radius: 10px;")
        self.setMinimumSize(420, 240)

    def _get_circle_offsets(self, radius_px: int) -> List[Tuple[int, int]]:
        cached = self._stamp_cache.get(radius_px)
        if cached is not None:
            return cached
        r2 = radius_px * radius_px
        offsets = [
            (dy, dx)
            for dy in range(-radius_px, radius_px + 1)
            for dx in range(-radius_px, radius_px + 1)
            if (dx * dx + dy * dy) <= r2
        ]
        self._stamp_cache[radius_px] = offsets
        return offsets

    def _get_luminous_stamp_layers(self, dot_r_2x: int) -> Tuple[List[Tuple[int, int]], List[Tuple[int, int]], List[Tuple[int, int]]]:
        cached = self._stamp_layer_cache.get(dot_r_2x)
        if cached is not None:
            return cached
        halo_r = dot_r_2x + 1
        core_r = max(0, dot_r_2x - 1)
        all_halo = set(self._get_circle_offsets(halo_r))
        all_body = set(self._get_circle_offsets(dot_r_2x))
        all_core = set(self._get_circle_offsets(core_r))
        halo_offsets = [off for off in all_halo if off not in all_body]
        body_offsets = [off for off in all_body if off not in all_core]
        core_offsets = list(all_core)
        res = (halo_offsets, body_offsets, core_offsets)
        self._stamp_layer_cache[dot_r_2x] = res
        return res

    def _get_dome_coords_2x(self, radius: float, is_v1: bool = False) -> Tuple[int, np.ndarray, np.ndarray, int]:
        """Returns (dome_size_1x, lx_2x, ly_2x, dot_r_2x) guaranteed non-overlapping per Payung geometry."""
        r_key = (round(radius, 1), bool(is_v1))
        cached = self._dome_coord_cache.get(r_key)
        if cached is not None:
            return cached

        pad_1x = 8
        dome_s = int(math.ceil(radius * 2.0)) + pad_1x * 2
        s2 = dome_s * 2
        center_2x = float(s2) / 2.0
        scale_2x = (radius * 0.88) * 2.0

        min_pitch_2x = scale_2x * (2.0 / 51.0)
        dot_r_2x = max(2, min(5 if is_v1 else 6, int(round(min_pitch_2x * (0.44 if is_v1 else 0.47)))))

        halo_r = dot_r_2x + 1
        nx_arr = self._umbrella_v1_nx if is_v1 else self._umbrella_nx
        ny_arr = self._umbrella_v1_ny if is_v1 else self._umbrella_ny
        lx_2x = np.clip(np.round(center_2x + nx_arr * scale_2x), halo_r, s2 - 1 - halo_r).astype(np.int32)
        ly_2x = np.clip(np.round(center_2x - ny_arr * scale_2x), halo_r, s2 - 1 - halo_r).astype(np.int32)

        res = (dome_s, lx_2x, ly_2x, dot_r_2x)
        if len(self._dome_coord_cache) > 24:
            self._dome_coord_cache.clear()
        self._dome_coord_cache[r_key] = res
        return res

    def _get_polar_map(self, S: int) -> Dict[str, np.ndarray]:
        """
        Precomputes true-to-life 58-LED Polar 360° lookup indices for disc size S x S.
        In real life, the 58-LED Leviwand is pivoted at its center (halfLed = 28.5):
        - Arm 1 (LEDs 0..28, bottom half toward green chip) has r_norm in [0, +1] at angle theta.
        - Arm 2 (LEDs 29..57, top half toward purple tip) has r_norm in [0, -1] at angle theta + pi.
        Both arms sweep across the 360° disc with 29 concentric LED rings (58 LEDs across diameter)
        and 120 angular rays.
        """
        if S == self._cached_disc_size and self._cached_polar_data is not None:
            return self._cached_polar_data

        center = (S - 1.0) / 2.0
        y, x = np.indices((S, S), dtype=np.float32)
        dx = x - center
        dy = y - center
        radius = np.sqrt(dx * dx + dy * dy)
        max_r = max(1.0, center)
        r_norm = np.clip(radius / max_r, 0.0, 1.0)

        # Angle matching FrameProcessor._init_spin_coords():
        # px = center + r_norm * center * sin(theta), py = center + r_norm * center * cos(theta)
        angle = np.arctan2(dx, dy) % (2.0 * np.pi)

        c_float = (angle / (2.0 * np.pi)) * 120.0
        c1_idx = np.floor(c_float).astype(np.int32) % 120
        c2_idx = (c1_idx + 60) % 120

        # Discrete physical LED ring index along each arm (29 LED rings from center to rim = 58 across diameter)
        r_led = r_norm * 28.5
        l1_idx = np.clip(np.round(28.5 - r_led), 0, 28).astype(np.int32)
        l2_idx = np.clip(np.round(28.5 + r_led), 29, 57).astype(np.int32)

        # Authentic physical 58-LED concentric ring & 120-ray grid modulation so user sees real LED separation without dimming
        ring_dist = np.abs(r_led - np.round(r_led))
        spoke_dist = np.abs(c_float - np.round(c_float))
        atten = np.ones((S, S), dtype=np.float32)
        atten[ring_dist > 0.40] *= 0.58
        atten[(spoke_dist > 0.44) & (r_norm > 0.18)] *= 0.84
        # Center pivot blindspot (where string/pivot sits between LED 28 and 29)
        atten[r_norm < 0.025] *= 0.30

        mask_outside = (radius > max_r)

        data = {
            "c1_idx": c1_idx,
            "c2_idx": c2_idx,
            "l1_idx": l1_idx,
            "l2_idx": l2_idx,
            "atten": atten[:, :, None],
            "mask_outside": mask_outside,
        }
        self._cached_disc_size = S
        self._cached_polar_data = data
        return data

    def set_device_type(self, dev_type: DeviceType, track_name: str = ""):
        self.device_type = dev_type
        if track_name:
            self.track_name = track_name
        self.update()

    def set_leviwand_mode(self, mode: str):
        self.leviwand_mode = mode
        self.update()

    def set_umbrella_mode(self, mode: str):
        self.umbrella_mode = "Dome"
        self.update()

    def set_show_guides(self, show: bool):
        self.show_guides = show
        self._cached_umbrella_key = None
        self._cached_umbrella_bg = None
        self.update()

    def set_show_video(self, show: bool):
        self.show_video = show
        self.update()

    def set_preview_display_mode(self, mode: str):
        self.is_3d_mode = False
        self.update()

    def set_3d_mode(self, enabled: bool):
        self.is_3d_mode = False
        self.update()

    def toggle_3d_mode(self) -> bool:
        self.is_3d_mode = False
        self.update()
        return False

    def update_multi_tracks(self, tracks_data: List[Dict[str, Any]], playhead_time: float = 0.0):
        self.multi_tracks_data = tracks_data
        self.playhead_time = playhead_time
        self.active_col_cursor = int((playhead_time * 60.0)) % 120
        self.update()

    def update_frame(self, led_colors: List[Tuple[int, int, int]], playhead_time: float = 0.0):
        self.current_led_colors = led_colors
        self.playhead_time = playhead_time
        self.active_col_cursor = int((playhead_time * 60.0)) % 120
        self.update()

    def paintEvent(self, event):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        painter.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform, True)

        w, h = self.width(), self.height()
        dpr = max(1.0, float(self.devicePixelRatioF()))
        bg_key = (int(w), int(h), round(dpr, 2))
        if self._cached_stage_bg_key != bg_key or self._cached_stage_bg_pix is None:
            pix_bg = QPixmap(max(1, int(round(w * dpr))), max(1, int(round(h * dpr))))
            pix_bg.setDevicePixelRatio(dpr)
            pix_bg.fill(QColor(7, 10, 18))
            bgp = QPainter(pix_bg)
            bgp.setRenderHint(QPainter.RenderHint.Antialiasing, True)

            # 1. Subtle Cyber Studio Grid Background (cached)
            grid_step = 28
            bgp.setPen(QPen(QColor(18, 25, 42, 130), 1.0))
            for gx in range(grid_step, w, grid_step):
                bgp.drawLine(gx, 2, gx, h - 2)
            for gy in range(grid_step, h, grid_step):
                bgp.drawLine(2, gy, w - 2, gy)

            # 2. Subtle Centered Radial Ambient Glow (cached)
            rad_grad = QRadialGradient(w * 0.5, h * 0.5, max(w, h) * 0.42)
            rad_grad.setColorAt(0.0, QColor(0, 229, 255, 18))
            rad_grad.setColorAt(0.55, QColor(124, 77, 255, 10))
            rad_grad.setColorAt(1.0, QColor(0, 0, 0, 0))
            bgp.fillRect(2, 2, w - 4, h - 4, QBrush(rad_grad))

            # 3. Signature MixTrix Neon Perimeter Frame (cached)
            border_grad = QLinearGradient(0, 0, w, h)
            border_grad.setColorAt(0.0, QColor(0, 229, 255, 200))
            border_grad.setColorAt(0.5, QColor(124, 77, 255, 165))
            border_grad.setColorAt(1.0, QColor(224, 64, 251, 200))
            bgp.setPen(QPen(QBrush(border_grad), 1.6))
            bgp.setBrush(Qt.BrushStyle.NoBrush)
            bgp.drawRoundedRect(QRectF(4.0, 4.0, w - 8.0, h - 8.0), 10.0, 10.0)
            bgp.end()
            self._cached_stage_bg_key = bg_key
            self._cached_stage_bg_pix = pix_bg

        painter.drawPixmap(0, 0, self._cached_stage_bg_pix)

        tracks_to_draw = self.multi_tracks_data
        if not tracks_to_draw and self.current_led_colors:
            tracks_to_draw = [{
                'name': self.track_name,
                'device_type': self.device_type,
                'led_colors': self.current_led_colors,
                'is_selected': True
            }]

        num_tracks = len(tracks_to_draw)
        if num_tracks == 0:
            # Sleek centered MixTrix circular stage ring + empty state message
            cx, cy = w * 0.5, h * 0.5
            ring_r = min(w, h) * 0.34
            painter.setPen(QPen(QColor(124, 77, 255, 55), 1.2))
            painter.drawEllipse(QPointF(cx, cy), ring_r, ring_r)

            # Mini glowing neon emblem above text
            em_r = 22.0
            em_cy = cy - 32.0
            border_grad = QLinearGradient(0, 0, w, h)
            border_grad.setColorAt(0.0, QColor(0, 229, 255, 200))
            border_grad.setColorAt(0.5, QColor(124, 77, 255, 165))
            border_grad.setColorAt(1.0, QColor(224, 64, 251, 200))
            painter.setPen(QPen(QBrush(border_grad), 1.8))
            painter.drawEllipse(QPointF(cx, em_cy), em_r, em_r)
            painter.drawEllipse(QPointF(cx, em_cy), em_r * 0.45, em_r * 0.45)

            painter.setPen(QColor(232, 240, 252))
            f_title = QFont("Inter", 12, QFont.Weight.Bold)
            painter.setFont(f_title)
            painter.drawText(
                QRectF(0, cy + 4, w, 26),
                Qt.AlignmentFlag.AlignHCenter | Qt.AlignmentFlag.AlignTop,
                "No Active Device in Timeline"
            )
            painter.setPen(QColor(122, 140, 170))
            f_sub = QFont("Inter", 9)
            painter.setFont(f_sub)
            painter.drawText(
                QRectF(0, cy + 30, w, 34),
                Qt.AlignmentFlag.AlignHCenter | Qt.AlignmentFlag.AlignTop,
                "Add a device using '+ New Device' or drag a preset from the library to begin"
            )
            return

        slot_w = w / float(num_tracks)
        for i, tdata in enumerate(tracks_to_draw):
            vx = i * slot_w
            vw = slot_w
            vh = h

            if i > 0:
                painter.setPen(QPen(QColor(24, 32, 48), 1))
                painter.drawLine(int(vx), 12, int(vx), vh - 12)

            t_name = tdata.get('name', f"Track {i+1}")
            t_dev = tdata.get('device_type', DeviceType.LEVIWAND)
            colors = tdata.get('led_colors', [])
            pov = tdata.get('pov_buffers')
            is_sel = tdata.get('is_selected', False)

            if t_dev in (DeviceType.UMBRELLA, DeviceType.UMBRELLA_V1):
                self._render_umbrella_slot(painter, vx, 0, vw, vh, colors, t_name, is_sel, num_tracks, track_idx=i, is_v1=(t_dev == DeviceType.UMBRELLA_V1))
            elif t_dev == DeviceType.COSTUME:
                self._render_costume_slot(painter, vx, 0, vw, vh, colors, t_name, is_sel, num_tracks, track_idx=i)
            else:
                self._render_leviwand_slot(painter, vx, 0, vw, vh, colors, pov, t_name, is_sel, track_idx=i)

    # =========================================================================
    # PAYUNG (UMBRELLA): DOME 1,352 LEDs (MATCHING REFERENCE PHOTO)
    # =========================================================================

    def _get_cached_umbrella_bg(self, radius: float, is_v1: bool = False) -> QPixmap:
        r_key = round(radius, 1)
        cache_key = (r_key, bool(is_v1))
        if self._cached_umbrella_key == cache_key and self._cached_umbrella_bg is not None:
            return self._cached_umbrella_bg

        dome_s, lx_2x, ly_2x, dot_r_2x = self._get_dome_coords_2x(radius, is_v1=is_v1)
        s2 = dome_s * 2
        pix = QPixmap(s2, s2)
        pix.fill(Qt.GlobalColor.transparent)
        p = QPainter(pix)
        p.setRenderHint(QPainter.RenderHint.Antialiasing, True)

        cx = s2 / 2.0
        cy = s2 / 2.0
        r2 = radius * 2.0

        # Circular canopy border & deep obsidian fill (#05070b) so colors never wash out to grey
        p.setPen(QPen(QColor(24, 32, 46), 2.0))
        p.setBrush(QColor(5, 7, 11))
        p.drawEllipse(QRectF(cx - r2, cy - r2, r2 * 2.0, r2 * 2.0))

        # Crisp tiny unlit LED housing sockets matching exact Payung layout (skip 42 dead turnaround LEDs on V1)
        unlit_r_2x = max(0.85, float(dot_r_2x) * 0.85)
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QColor(18, 22, 32, 220))
        if is_v1:
            active_m = ~self.umbrella_v1_dead_mask
            pts_iter = zip(lx_2x[active_m].tolist(), ly_2x[active_m].tolist())
        else:
            pts_iter = zip(lx_2x.tolist(), ly_2x.tolist())
        for px, py in pts_iter:
            p.drawEllipse(QRectF(px - unlit_r_2x, py - unlit_r_2x, unlit_r_2x * 2.0, unlit_r_2x * 2.0))

        p.end()
        self._cached_umbrella_key = cache_key
        self._cached_umbrella_bg = pix
        return pix

    def _render_umbrella_slot(
        self,
        painter: QPainter,
        vx: float,
        vy: float,
        vw: float,
        vh: float,
        colors: Any,
        track_name: str,
        is_selected: bool,
        num_tracks: int = 1,
        track_idx: int = 0,
        is_v1: bool = False,
    ):
        # DOME: 1,352 LEDs (Default) atau 1,832 LEDs (Payung V1)
        center_x = vx + vw / 2.0
        center_y = vy + (vh - 28.0) / 2.0
        has_costume = any(td.get("device_type") == DeviceType.COSTUME for td in (self.multi_tracks_data or []))
        base_r = min(vw * 0.45, (vh - 36.0) * 0.45)
        radius = base_r * (0.62 if has_costume else 1.0)
        if radius < 10:
            return

        dome_s, lx_2x, ly_2x, dot_r_2x = self._get_dome_coords_2x(radius, is_v1=is_v1)
        dome_rect = QRectF(center_x - dome_s / 2.0, center_y - dome_s / 2.0, float(dome_s), float(dome_s))

        # 1. Blit 2x supersampled circular canopy onto slot
        bg_pix = self._get_cached_umbrella_bg(radius, is_v1=is_v1)
        painter.drawPixmap(dome_rect, bg_pix, QRectF(bg_pix.rect()))

        num_leds = len(self.umbrella_v1_positions) if is_v1 else len(self.umbrella_positions)
        if isinstance(colors, np.ndarray):
            if colors.shape[0] >= num_leds:
                colors_arr = colors[:num_leds]
            elif colors.shape[0] == 0:
                colors_arr = None
            else:
                colors_arr = np.zeros((num_leds, 3), dtype=np.uint8)
                colors_arr[:colors.shape[0]] = colors
        elif isinstance(colors, list) and len(colors) > 0:
            if len(colors) >= num_leds:
                colors_arr = np.array(colors[:num_leds], dtype=np.uint8)
            else:
                colors_arr = np.zeros((num_leds, 3), dtype=np.uint8)
                colors_arr[:len(colors)] = np.array(colors, dtype=np.uint8)
        else:
            colors_arr = None

        # 2. Vectorized non-overlapping luminous LED stamping with sRGB display gamma lift (< 0.1ms)
        if colors_arr is not None:
            is_lit = (colors_arr[:, 0] > 1) | (colors_arr[:, 1] > 1) | (colors_arr[:, 2] > 1)
            if np.any(is_lit):
                lit_indices = np.flatnonzero(is_lit)
                lx = lx_2x[lit_indices]
                ly = ly_2x[lit_indices]
                lc_disp = self._DISPLAY_LUT[colors_arr[lit_indices]]

                s2 = dome_s * 2
                rgba_buf = self._rgba_scratch.get(s2)
                if rgba_buf is None:
                    rgba_buf = np.zeros((s2, s2, 4), dtype=np.uint8)
                    if len(self._rgba_scratch) > 8:
                        self._rgba_scratch.clear()
                    self._rgba_scratch[s2] = rgba_buf
                else:
                    rgba_buf.fill(0)

                lc_f = lc_disp.astype(np.float32)
                lc_halo = np.clip(lc_f * 0.90, 0, 255).astype(np.uint8)
                lc_bright = lc_disp
                lc_core = lc_disp

                halo_offsets, body_offsets, core_offsets = self._get_luminous_stamp_layers(dot_r_2x)
                # Rich luminous outer rim (alpha 215, preserves exact true hue & matches 3D brightness)
                for dy, dx in halo_offsets:
                    rgba_buf[ly + dy, lx + dx, :3] = lc_halo
                    rgba_buf[ly + dy, lx + dx, 3] = 215
                # Vivid saturated LED body (alpha 255)
                for dy, dx in body_offsets:
                    rgba_buf[ly + dy, lx + dx, :3] = lc_bright
                    rgba_buf[ly + dy, lx + dx, 3] = 255
                # High-intensity glowing LED core (alpha 255)
                for dy, dx in core_offsets:
                    rgba_buf[ly + dy, lx + dx, :3] = lc_core
                    rgba_buf[ly + dy, lx + dx, 3] = 255

                qimg = QImage(rgba_buf.data, s2, s2, s2 * 4, QImage.Format.Format_RGBA8888)
                painter.drawImage(dome_rect, qimg)

        # Always draw track name label at bottom using exact Timeline & 3D Stage accent color
        painter.setFont(self._font_label)
        accent_c = self._TRACK_ACCENTS[track_idx % len(self._TRACK_ACCENTS)]
        painter.setPen(accent_c)
        label_text = f"● [Payung] {track_name}" if is_selected else f"[Payung] {track_name}"
        painter.drawText(int(vx), int(vh - 20), int(vw), 16, Qt.AlignmentFlag.AlignHCenter, label_text)

    # =========================================================================
    # KOSTUM LED (320 LEDs): FULL-BODY SILUET & LUMINOUS MATRIX SUIT
    # =========================================================================

    def _get_costume_coords_2x(self, half_ext: float) -> Tuple[int, np.ndarray, np.ndarray, int]:
        r_key = round(half_ext, 1)
        cached = self._costume_coord_cache.get(r_key)
        if cached is not None:
            return cached
        pad_1x = 8
        box_s = int(math.ceil(half_ext * 2.0)) + pad_1x * 2
        s2 = box_s * 2
        center_2x = float(s2) / 2.0
        scale_2x = (half_ext * 0.95) * 2.0
        dot_r_2x = max(2, min(5, int(round(half_ext * 0.036))))
        halo_r = dot_r_2x + 1
        lx_2x = np.clip(np.round(center_2x + self._costume_nx * scale_2x), halo_r, s2 - 1 - halo_r).astype(np.int32)
        ly_2x = np.clip(np.round(center_2x - self._costume_ny * scale_2x), halo_r, s2 - 1 - halo_r).astype(np.int32)
        res = (box_s, lx_2x, ly_2x, dot_r_2x)
        if len(self._costume_coord_cache) > 16:
            self._costume_coord_cache.clear()
        self._costume_coord_cache[r_key] = res
        return res

    def _get_cached_costume_bg(self, half_ext: float) -> QPixmap:
        r_key = round(half_ext, 1)
        if self._cached_costume_key == r_key and self._cached_costume_bg is not None:
            return self._cached_costume_bg
        box_s, lx_2x, ly_2x, dot_r_2x = self._get_costume_coords_2x(half_ext)
        s2 = box_s * 2
        pix = QPixmap(s2, s2)
        pix.fill(Qt.GlobalColor.transparent)
        p = QPainter(pix)
        p.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        center_2x = float(s2) / 2.0
        scale_2x = (half_ext * 0.95) * 2.0

        def _pt(nx: float, ny: float) -> QPointF:
            return QPointF(center_2x + nx * scale_2x, center_2x - ny * scale_2x)

        # Signature Opsi C neon floor stage oval beneath boots
        p.setBrush(Qt.BrushStyle.NoBrush)
        p.setPen(QPen(QColor(0, 229, 255, 130), max(1.8, scale_2x * 0.011)))
        p.drawEllipse(QRectF(center_2x - scale_2x * 0.42, center_2x + scale_2x * 0.93, scale_2x * 0.84, scale_2x * 0.11))

        # 3D-shaded Techwear Hoodie + Cargo Pants silhouette
        poly = QPolygonF([_pt(nx, ny) for nx, ny in self.costume_silhouette])
        body_grad = QLinearGradient(center_2x - scale_2x * 0.45, center_2x - scale_2x * 0.95, center_2x + scale_2x * 0.45, center_2x + scale_2x * 0.95)
        body_grad.setColorAt(0.0, QColor(24, 33, 52, 248))
        body_grad.setColorAt(0.42, QColor(14, 20, 34, 250))
        body_grad.setColorAt(1.0, QColor(7, 10, 18, 252))
        p.setPen(QPen(QColor(52, 74, 110, 215), 2.0))
        p.setBrush(body_grad)
        p.drawPolygon(poly)

        # Dark recessed hood interior oval + glossy cyber goggle visor + nose bridge
        hood_inner = QRectF(center_2x - scale_2x * 0.165, center_2x - scale_2x * 0.935, scale_2x * 0.33, scale_2x * 0.32)
        p.setPen(QPen(QColor(34, 48, 72, 180), 1.4))
        p.setBrush(QColor(4, 6, 12, 248))
        p.drawEllipse(hood_inner)
        visor_r = QRectF(center_2x - scale_2x * 0.125, center_2x - scale_2x * 0.825, scale_2x * 0.25, scale_2x * 0.085)
        v_grad = QLinearGradient(visor_r.left(), visor_r.top(), visor_r.right(), visor_r.bottom())
        v_grad.setColorAt(0.0, QColor(14, 38, 64, 245))
        v_grad.setColorAt(0.5, QColor(26, 62, 98, 245))
        v_grad.setColorAt(1.0, QColor(10, 26, 46, 245))
        p.setPen(QPen(QColor(56, 189, 248, 120), 1.0))
        p.setBrush(v_grad)
        p.drawRoundedRect(visor_r, scale_2x * 0.03, scale_2x * 0.03)

        # Subtle Techwear tailoring seams (hoodie pocket, cargo leg pocket outlines, zipper groove)
        p.setBrush(Qt.BrushStyle.NoBrush)
        p.setPen(QPen(QColor(40, 56, 84, 155), 1.2))
        p.drawLine(_pt(0.0, 0.52), _pt(0.0, -0.02))
        p.drawRoundedRect(QRectF(center_2x - scale_2x * 0.20, center_2x - scale_2x * 0.02, scale_2x * 0.40, scale_2x * 0.10), 4.0, 4.0)
        for sign in (-1.0, 1.0):
            kx0 = center_2x + (sign * 0.33 if sign < 0 else 0.27) * scale_2x
            p.drawRoundedRect(QRectF(kx0, center_2x + scale_2x * 0.36, scale_2x * 0.06, scale_2x * 0.16), 3.0, 3.0)

        unlit_r = max(1.0, float(dot_r_2x) * 0.85)
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QColor(22, 28, 42, 220))
        for px, py in zip(lx_2x.tolist(), ly_2x.tolist()):
            p.drawEllipse(QPointF(px, py), unlit_r, unlit_r)
        p.end()
        self._cached_costume_key = r_key
        self._cached_costume_bg = pix
        return pix

    def _render_costume_slot(
        self,
        painter: QPainter,
        vx: float,
        vy: float,
        vw: float,
        vh: float,
        colors: Any,
        track_name: str,
        is_selected: bool,
        num_tracks: int = 1,
        track_idx: int = 0,
    ):
        center_x = vx + vw / 2.0
        center_y = vy + (vh - 28.0) / 2.0
        half_ext = min(vw * 0.48, (vh - 30.0) * 0.485)
        if half_ext < 10:
            return
        box_s, lx_2x, ly_2x, dot_r_2x = self._get_costume_coords_2x(half_ext)
        box_rect = QRectF(center_x - box_s / 2.0, center_y - box_s / 2.0, float(box_s), float(box_s))
        bg_pix = self._get_cached_costume_bg(half_ext)
        painter.drawPixmap(box_rect, bg_pix, QRectF(bg_pix.rect()))

        num_leds = len(self.costume_positions)
        if isinstance(colors, np.ndarray) and colors.shape[0] > 0:
            colors_arr = colors[:num_leds] if colors.shape[0] >= num_leds else np.pad(colors, ((0, num_leds - colors.shape[0]), (0, 0)))
        elif isinstance(colors, list) and len(colors) > 0:
            arr_raw = np.array(colors[:num_leds], dtype=np.uint8)
            colors_arr = arr_raw if arr_raw.shape[0] >= num_leds else np.pad(arr_raw, ((0, num_leds - arr_raw.shape[0]), (0, 0)))
        else:
            colors_arr = None

        if colors_arr is not None:
            is_lit = (colors_arr[:, 0] > 1) | (colors_arr[:, 1] > 1) | (colors_arr[:, 2] > 1)
            if np.any(is_lit):
                lit_idx = np.flatnonzero(is_lit)
                lx = lx_2x[lit_idx]
                ly = ly_2x[lit_idx]
                lc_disp = self._DISPLAY_LUT[colors_arr[lit_idx]]
                s2 = box_s * 2
                rgba_buf = self._rgba_scratch.get(s2)
                if rgba_buf is None:
                    rgba_buf = np.zeros((s2, s2, 4), dtype=np.uint8)
                    if len(self._rgba_scratch) > 8:
                        self._rgba_scratch.clear()
                    self._rgba_scratch[s2] = rgba_buf
                else:
                    rgba_buf.fill(0)
                lc_halo = np.clip(lc_disp.astype(np.float32) * 0.90, 0, 255).astype(np.uint8)
                halo_offsets, body_offsets, core_offsets = self._get_luminous_stamp_layers(dot_r_2x)
                for dy, dx in halo_offsets:
                    rgba_buf[ly + dy, lx + dx, :3] = lc_halo
                    rgba_buf[ly + dy, lx + dx, 3] = 215
                for dy, dx in body_offsets:
                    rgba_buf[ly + dy, lx + dx, :3] = lc_disp
                    rgba_buf[ly + dy, lx + dx, 3] = 255
                for dy, dx in core_offsets:
                    rgba_buf[ly + dy, lx + dx, :3] = lc_disp
                    rgba_buf[ly + dy, lx + dx, 3] = 255
                qimg = QImage(rgba_buf.data, s2, s2, s2 * 4, QImage.Format.Format_RGBA8888)
                painter.drawImage(box_rect, qimg)

        painter.setFont(self._font_label)
        accent_c = QColor("#fbbf24") if not is_selected else self._TRACK_ACCENTS[track_idx % len(self._TRACK_ACCENTS)]
        painter.setPen(accent_c)
        label_text = f"● [Kostum] {track_name}" if is_selected else f"[Kostum] {track_name}"
        painter.drawText(int(vx), int(vh - 20), int(vw), 16, Qt.AlignmentFlag.AlignHCenter, label_text)

    # =========================================================================
    # LEVIWAND (58 LEDs): TRUE-TO-LIFE ORBIT, SPINNING & VERTICAL
    # =========================================================================

    def _render_leviwand_slot(
        self,
        painter: QPainter,
        vx: float,
        vy: float,
        vw: float,
        vh: float,
        colors: Any,
        pov_data: Optional[Dict[str, Any]],
        track_name: str,
        is_selected: bool,
        track_idx: int = 0
    ):
        mode = self.leviwand_mode
        if mode in ("Spinning", "Spin"):
            self._draw_paket_b_spin(painter, vx + 8, vy + 4, vw - 16, vh - 28, pov_data)
        elif mode == "Vertical":
            self._draw_vertical_wand(painter, vx, vy, vw, vh, colors)
        else:  # "Orbit"
            self._draw_paket_a_orbit(painter, vx + 8, vy + 4, vw - 16, vh - 28, pov_data)

        painter.setFont(QFont("Inter", 8, QFont.Weight.DemiBold))
        accent_c = self._TRACK_ACCENTS[track_idx % len(self._TRACK_ACCENTS)]
        painter.setPen(accent_c)
        label_text = f"● [Wand {mode}] {track_name}" if is_selected else f"[Wand {mode}] {track_name}"
        painter.drawText(int(vx), int(vh - 20), int(vw), 16, Qt.AlignmentFlag.AlignHCenter, label_text)

    def _draw_paket_a_orbit(
        self,
        painter: QPainter,
        bx: float,
        by: float,
        bw: float,
        bh: float,
        pov_data: Optional[Dict[str, Any]]
    ):
        """
        Renders PAKET A: ORBIT TEGAK (120 cols x 58 LEDs) True-to-Life Legibility Preview:
        - Preserves upright orientation (row 0 = top LED 57, row 57 = bottom LED 0, NO flipud).
        - Renders discrete 120×58 LED cells (INTER_NEAREST + physical LED pitch grid) with
          proportional aspect ratio so the user can immediately see whether a logo or text
          is legible on 58 vertical LEDs in real life.
        - High persistence visibility (82%–100%) across the sweep so the full logo is readable,
          plus the sweeping physical Leviwand bar (purple tip at top, green chip at bottom).
        """
        box_rect = QRectF(bx, by, bw, bh)
        painter.fillRect(box_rect, QColor(5, 7, 11))

        painter.setPen(QPen(QColor(28, 37, 54), 1.0))
        painter.setBrush(Qt.BrushStyle.NoBrush)
        painter.drawRoundedRect(box_rect, 8, 8)

        painter.setFont(QFont("Inter", 8, QFont.Weight.Bold))
        painter.setPen(QColor(0, 229, 255))
        painter.drawText(int(bx + 10), int(by + 16), "PAKET A: ORBIT TEGAK (REAL-LIFE 58 LED)")
        painter.setFont(QFont("Consolas", 8))
        painter.setPen(QColor(140, 155, 180))
        painter.drawText(int(bx + bw - 62), int(by + 16), "120×58")

        avail_top = by + 24
        avail_h = bh - 32
        avail_w = bw - 20
        avail_left = bx + 10

        if avail_w <= 10 or avail_h <= 10:
            return

        # Keep true-to-life 120:58 (~2.07:1) physical aspect ratio so logos/text are not stretched
        target_aspect = 120.0 / 58.0
        if avail_w / avail_h > target_aspect * 1.15:
            grid_h = avail_h
            grid_w = min(avail_w, grid_h * target_aspect * 1.12)
        else:
            grid_w = avail_w
            grid_h = min(avail_h, grid_w / (target_aspect * 0.92))

        grid_left = avail_left + (avail_w - grid_w) / 2.0
        grid_top = avail_top + (avail_h - grid_h) / 2.0

        gw = int(max(120, round(grid_w)))
        gh = int(max(58, round(grid_h)))

        # Subtle border around the 120x58 physical sweep zone
        painter.setPen(QPen(QColor(24, 34, 50), 1.0))
        painter.drawRect(int(grid_left - 1), int(grid_top - 1), gw + 2, gh + 2)

        orbit_grid = pov_data.get('orbit_grid') if pov_data else None
        live_cursor = int((self.playhead_time * 60.0) % 120)
        cell_w = gw / 120.0

        if orbit_grid is not None and isinstance(orbit_grid, np.ndarray) and orbit_grid.shape[:2] == (58, 120):
            # 1. High-fidelity true-color persistence with sRGB display gamma lift (zero grey wash)
            dist = (live_cursor - np.arange(120)) % 120
            fade = (np.power(np.maximum(0.0, 1.0 - (dist / 120.0)), 1.4) * 0.06 + 0.94).astype(np.float32)
            lit_mask = (orbit_grid[:, :, 0] > 1) | (orbit_grid[:, :, 1] > 1) | (orbit_grid[:, :, 2] > 1)

            lifted_orbit = self._DISPLAY_LUT[orbit_grid].astype(np.float32)
            display_grid = (lifted_orbit * fade[np.newaxis, :, np.newaxis]).clip(0, 255).astype(np.uint8)
            display_grid[~lit_mask] = (6, 8, 12)

            # 2. Discrete Nearest-Neighbor upscale so every one of the 120x58 LEDs is sharp (never blurred!)
            resized = cv2.resize(display_grid, (gw, gh), interpolation=cv2.INTER_NEAREST)

            # 3. Crisp physical 58-row × 120-column LED pitch separators
            if gh >= 116:
                row_borders = np.round(np.arange(1, 58) * (gh / 58.0)).astype(np.int32)
                row_borders = row_borders[row_borders < gh]
                resized[row_borders, :] = (resized[row_borders, :].astype(np.uint16) * 3) // 5
            if gw >= 240:
                col_borders = np.round(np.arange(1, 120) * (gw / 120.0)).astype(np.int32)
                col_borders = col_borders[col_borders < gw]
                resized[:, col_borders] = (resized[:, col_borders].astype(np.uint16) * 4) // 5

            if not resized.flags['C_CONTIGUOUS']:
                resized = np.ascontiguousarray(resized)

            qimg = QImage(resized.data, gw, gh, gw * 3, QImage.Format.Format_RGB888)
            painter.drawImage(int(grid_left), int(grid_top), qimg)
        else:
            painter.fillRect(QRectF(grid_left, grid_top, gw, gh), QColor(8, 11, 18))

        # 4. Physical Moving Wand Stick at live_cursor with live 58 LEDs
        wand_pos_x = grid_left + live_cursor * cell_w + cell_w / 2.0
        pivot_y = grid_top + gh / 2.0

        painter.setPen(QPen(QColor(0, 229, 255, 65), 4))
        painter.drawLine(int(wand_pos_x), int(grid_top + 2), int(wand_pos_x), int(grid_top + gh - 2))

        painter.setPen(QPen(QColor(230, 248, 255, 220), 1.8))
        painter.drawLine(int(wand_pos_x), int(grid_top + 2), int(wand_pos_x), int(grid_top + gh - 2))

        # Center Balance Pivot (LED 28.5)
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QColor(0, 229, 255, 210))
        painter.drawEllipse(QRectF(wand_pos_x - 3.0, pivot_y - 3.0, 6.0, 6.0))

        # Top Tip (Purple LED #d500f9 - LED 57)
        painter.setBrush(QColor(213, 0, 249, 150))
        painter.drawEllipse(QRectF(wand_pos_x - 5.0, grid_top - 3.0, 10.0, 10.0))
        painter.setBrush(QColor(255, 140, 255))
        painter.drawEllipse(QRectF(wand_pos_x - 2.5, grid_top - 0.5, 5.0, 5.0))

        # Bottom Chip (Green LED #00e676 - LED 0)
        painter.setBrush(QColor(0, 230, 118, 150))
        painter.drawEllipse(QRectF(wand_pos_x - 5.5, grid_top + gh - 7.5, 11.0, 11.0))
        painter.setBrush(QColor(180, 255, 200))
        painter.drawEllipse(QRectF(wand_pos_x - 3.0, grid_top + gh - 5.0, 6.0, 6.0))

    def _draw_paket_b_spin(
        self,
        painter: QPainter,
        bx: float,
        by: float,
        bw: float,
        bh: float,
        pov_data: Optional[Dict[str, Any]]
    ):
        """
        Renders PAKET B: SPIN 360° (Polar) True-to-Life Legibility Preview:
        - Maps ALL 58 LEDs (Arm 1: LEDs 0..28 and Arm 2: LEDs 29..57) around the 360° circle
          onto 29 discrete concentric LED rings (58 LEDs across diameter) × 120 angular rays.
        - Shows exact radial 58-LED ring resolution and center pivot blindspot so the user can
          accurately judge whether a logo or text will be legible when spun 360° in real life.
        - Draws the rotating physical wand rod with live 58 LEDs, Purple Tip (LED 57), and Green Chip (LED 0).
        """
        box_rect = QRectF(bx, by, bw, bh)
        painter.fillRect(box_rect, QColor(5, 7, 11))

        painter.setPen(QPen(QColor(28, 37, 54), 1.0))
        painter.setBrush(Qt.BrushStyle.NoBrush)
        painter.drawRoundedRect(box_rect, 8, 8)

        painter.setFont(QFont("Inter", 8, QFont.Weight.Bold))
        painter.setPen(QColor(192, 132, 252))
        painter.drawText(int(bx + 10), int(by + 16), "PAKET B: SPIN 360° (REAL-LIFE 58 LED)")
        painter.setFont(QFont("Consolas", 8))
        painter.setPen(QColor(140, 155, 180))
        painter.drawText(int(bx + bw - 52), int(by + 16), "Polar")

        cx = bx + bw / 2.0
        cy = by + 22 + (bh - 26) / 2.0
        max_radius = min((bw - 18) / 2.0, (bh - 30) / 2.0)

        if max_radius <= 8:
            return

        spin_speed = 1.8  # rev/s
        rod_theta = (self.playhead_time * spin_speed * 2.0 * math.pi) % (2.0 * math.pi)
        spin_grid = pov_data.get('spin_grid') if pov_data else None

        if spin_grid is not None and isinstance(spin_grid, np.ndarray) and spin_grid.shape[:2] == (58, 120):
            S = int(max(24, round(max_radius * 2.0)))
            pdata = self._get_polar_map(S)

            # High-fidelity rotational persistence across all 120 rays (0.94 base + 0.06 wand trail)
            c_indices = np.arange(120, dtype=np.float32)
            theta_arr = (c_indices / 120.0) * (2.0 * np.pi)
            diff1 = (rod_theta - theta_arr) % (2.0 * np.pi)
            diff2 = (rod_theta + math.pi - theta_arr) % (2.0 * np.pi)
            min_diff = np.minimum(diff1, diff2)
            fade = (np.power(np.maximum(0.0, 1.0 - (min_diff / math.pi)), 1.5) * 0.06 + 0.94).astype(np.float32)

            lit_mask = (spin_grid[:, :, 0] > 1) | (spin_grid[:, :, 1] > 1) | (spin_grid[:, :, 2] > 1)
            boosted_spin = self._DISPLAY_LUT[spin_grid].astype(np.float32)
            decayed = (boosted_spin * fade[np.newaxis, :, np.newaxis]).clip(0, 255)
            decayed[~lit_mask] = (6.0, 8.0, 12.0)

            # Reconstruct both arms (LEDs 0..28 and LEDs 29..57) at their exact physical 58-LED rings
            arm1 = decayed[pdata["l1_idx"], pdata["c1_idx"]]
            arm2 = decayed[pdata["l2_idx"], pdata["c2_idx"]]
            disc_f = np.maximum(arm1, arm2) * pdata["atten"]
            disc = np.clip(disc_f, 0, 255).astype(np.uint8)
            disc[pdata["mask_outside"]] = (5, 7, 11)

            if not disc.flags['C_CONTIGUOUS']:
                disc = np.ascontiguousarray(disc)

            qimg = QImage(disc.data, S, S, S * 3, QImage.Format.Format_RGB888)
            painter.drawImage(int(cx - S / 2.0), int(cy - S / 2.0), qimg)

        # Subtle circular stage perimeter guideline
        painter.setPen(QPen(QColor(213, 0, 249, 80), 1.0, Qt.PenStyle.DashLine))
        painter.setBrush(Qt.BrushStyle.NoBrush)
        painter.drawEllipse(QRectF(cx - max_radius, cy - max_radius, max_radius * 2.0, max_radius * 2.0))

        # Rotating Physical Leviwand Rod (Pivot at center cx, cy)
        sin_rod = math.sin(rod_theta)
        cos_rod = math.cos(rod_theta)

        # At theta: LED 57 (r_norm = -1.0) is at (-sin_rod, -cos_rod), LED 0 (r_norm = +1.0) is at (+sin_rod, +cos_rod)
        x_tip = cx - max_radius * sin_rod
        y_tip = cy - max_radius * cos_rod
        x_chip = cx + max_radius * sin_rod
        y_chip = cy + max_radius * cos_rod

        painter.setPen(QPen(QColor(0, 229, 255, 55), 5))
        painter.drawLine(QPointF(x_tip, y_tip), QPointF(x_chip, y_chip))

        painter.setPen(QPen(QColor(220, 245, 255, 210), 2.0))
        painter.drawLine(QPointF(x_tip, y_tip), QPointF(x_chip, y_chip))

        # Draw the 58 live LEDs along the spinning physical wand rod
        if spin_grid is not None and isinstance(spin_grid, np.ndarray) and spin_grid.shape[:2] == (58, 120):
            c_rod = int(round((rod_theta / (2.0 * math.pi)) * 120.0)) % 120
            rod_leds = spin_grid[:, c_rod]  # (58, 3)
            painter.setPen(Qt.PenStyle.NoPen)
            for l_idx in range(0, 58, 2):
                r_val, g_val, b_val = int(rod_leds[l_idx, 0]), int(rod_leds[l_idx, 1]), int(rod_leds[l_idx, 2])
                if r_val > 5 or g_val > 5 or b_val > 5:
                    rn = (28.5 - l_idx) / 28.5
                    lx = cx + rn * max_radius * sin_rod
                    ly = cy + rn * max_radius * cos_rod
                    painter.setBrush(QColor(r_val, g_val, b_val, 255))
                    painter.drawEllipse(QRectF(lx - 1.8, ly - 1.8, 3.6, 3.6))

        # Center Pivot Ring (between LED 28 and 29)
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QColor(0, 229, 255, 210))
        painter.drawEllipse(QRectF(cx - 3.5, cy - 3.5, 7.0, 7.0))
        painter.setBrush(QColor(255, 255, 255))
        painter.drawEllipse(QRectF(cx - 1.5, cy - 1.5, 3.0, 3.0))

        # Top Tip (Purple LED #d500f9 - LED 57)
        painter.setBrush(QColor(213, 0, 249, 150))
        painter.drawEllipse(QRectF(x_tip - 5.5, y_tip - 5.5, 11.0, 11.0))
        painter.setBrush(QColor(255, 140, 255))
        painter.drawEllipse(QRectF(x_tip - 3.0, y_tip - 3.0, 6.0, 6.0))

        # Bottom Chip (Green LED #00e676 - LED 0)
        painter.setBrush(QColor(0, 230, 118, 150))
        painter.drawEllipse(QRectF(x_chip - 6.0, y_chip - 6.0, 12.0, 12.0))
        painter.setBrush(QColor(180, 255, 200))
        painter.drawEllipse(QRectF(x_chip - 3.2, y_chip - 3.2, 6.4, 6.4))

    def _draw_vertical_wand(
        self,
        painter: QPainter,
        vx: float,
        vy: float,
        vw: float,
        vh: float,
        colors: Any
    ):
        """Renders single vertical 58-LED wand line."""
        center_x = vx + vw / 2.0
        center_y = vy + (vh - 30) / 2.0
        wand_height = min(vw * 1.4, (vh - 60) * 0.88)
        dot_radius = max(1.8, min(4.0, wand_height / 110.0))

        total_colors = len(colors) if colors is not None else 0
        y_start = center_y - wand_height / 2.0
        y_step = wand_height / float(LeviwandDeviceConfig.TOTAL_LEDS - 1)
        dot_radius = max(1, min(3, int(round(min(dot_radius, y_step * 0.36)))))

        painter.setFont(self._font_header)
        painter.setPen(QColor(0, 229, 255))
        painter.drawText(int(vx + 16), int(vy + 18), "LEVIWAND VERTICAL (58 LEDs)")

        painter.setPen(QPen(QColor(20, 26, 38), 2))
        painter.drawLine(int(center_x), int(y_start - 4), int(center_x), int(y_start + wand_height + 4))

        buf_w = int(max(10, vw))
        buf_h = int(max(10, vh))
        rgba_buf = np.zeros((buf_h, buf_w, 4), dtype=np.uint8)
        px = int(round(center_x - vx))

        for i in range(LeviwandDeviceConfig.TOTAL_LEDS):
            py = int(round(y_start - vy + i * y_step))
            if px < 0 or px >= buf_w or py < 0 or py >= buf_h:
                continue
            if i < total_colors:
                c_item = colors[i]
                r, g, b = int(c_item[0]), int(c_item[1]), int(c_item[2])
            else:
                r, g, b = 0, 0, 0
            if r <= 1 and g <= 1 and b <= 1:
                cv2.circle(rgba_buf, (px, py), 1, (16, 20, 28, 220), -1, lineType=cv2.LINE_4)
            else:
                rd = int(self._DISPLAY_LUT[min(255, max(0, r))])
                gd = int(self._DISPLAY_LUT[min(255, max(0, g))])
                bd = int(self._DISPLAY_LUT[min(255, max(0, b))])
                r_lit = min(255, int(rd * 1.22))
                g_lit = min(255, int(gd * 1.22))
                b_lit = min(255, int(bd * 1.22))
                r_core = min(255, int(rd * 1.40))
                g_core = min(255, int(gd * 1.40))
                b_core = min(255, int(bd * 1.40))
                cv2.circle(rgba_buf, (px, py), dot_radius + 1, (rd, gd, bd, 165), -1, lineType=cv2.LINE_AA)
                cv2.circle(rgba_buf, (px, py), dot_radius, (r_lit, g_lit, b_lit, 255), -1, lineType=cv2.LINE_AA)
                if dot_radius >= 2:
                    cv2.circle(rgba_buf, (px, py), dot_radius - 1, (r_core, g_core, b_core, 255), -1, lineType=cv2.LINE_AA)

        qimg = QImage(rgba_buf.data, buf_w, buf_h, buf_w * 4, QImage.Format.Format_RGBA8888)
        painter.drawImage(int(vx), int(vy), qimg)


class LEDSimulatorPanel(QFrame):
    advance_mode_toggled = Signal(bool)
    mode_changed = Signal(str)  # "standard" | "advance_3d" | "canvas"
    play_pause_clicked = Signal()
    stop_clicked = Signal()
    master_dimmer_changed = Signal(float)

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setObjectName("simulatorPanel")
        self.advance_mode: bool = False
        self.canvas_mode: bool = False
        self._is_playing: bool = False
        self._pre_blackout_dimmer: int = 100

        main_layout = QVBoxLayout(self)
        main_layout.setContentsMargins(2, 2, 2, 2)
        main_layout.setSpacing(0)

        mode_btn_style = """
            QPushButton {
                background-color: rgba(12, 18, 32, 220);
                color: #8da4be;
                border: 1px solid #243352;
                border-radius: 5px;
                padding: 3px 10px;
                font-size: 10.5px;
                font-weight: 600;
            }
            QPushButton:hover {
                color: #ffffff;
                border-color: #00e5ff;
            }
            QPushButton:checked {
                background-color: #00e5ff;
                color: #05070b;
                border-color: #00e5ff;
                font-weight: bold;
            }
        """

        self.setMinimumWidth(440)

        # Stacked Viewport fills 100% of the Stage card: [0] Standard LED Simulator | [1] Advance 3D Stage | [2] Inline Canvas Stage
        self.view_stack = QStackedWidget(self)
        self.view_stack.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Ignored)
        self.canvas = LEDSimulatorCanvas(self)
        self.advance_stage = AdvanceStagePanel(self)
        from .master_canvas_studio import InlineCanvasStagePanel
        from ..core.pro_license import is_owner_pro_enabled
        self.inline_canvas_stage = InlineCanvasStagePanel(self)
        self.view_stack.addWidget(self.canvas)
        self.view_stack.addWidget(self.advance_stage)
        self.view_stack.addWidget(self.inline_canvas_stage)
        main_layout.addWidget(self.view_stack, 1)

        # Floating Top-Left Glass Segmented Pill: [ Standard | Advance 3D | ✦ Canvas ]
        self.seg_pill = QFrame(self)
        self.seg_pill.setObjectName("modeSegPill")
        self.seg_pill.setStyleSheet("""
            QFrame#modeSegPill {
                background-color: rgba(10, 15, 28, 222);
                border: 1px solid rgba(124, 77, 255, 0.55);
                border-radius: 10px;
            }
        """)
        seg_lay = QHBoxLayout(self.seg_pill)
        seg_lay.setContentsMargins(3, 3, 3, 3)
        seg_lay.setSpacing(3)

        self.btn_mode_std = QPushButton("Standard", self.seg_pill)
        self.btn_mode_std.setCheckable(True)
        self.btn_mode_std.setChecked(True)
        self.btn_mode_std.setMinimumWidth(64)
        self.btn_mode_std.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btn_mode_std.setStyleSheet("""
            QPushButton {
                background: transparent; color: #96aac8;
                border: 1px solid transparent; border-radius: 7px;
                padding: 4px 8px; font-size: 10.5px; font-weight: 600;
            }
            QPushButton:hover { color: #ffffff; background-color: rgba(255,255,255,0.06); }
            QPushButton:checked {
                background: qlineargradient(x1:0, y1:0, x2:1, y2:0, stop:0 #00c8ff, stop:1 #00e5ff);
                color: #05070b; border-color: #38f6ff; font-weight: 800;
            }
        """)
        self.btn_mode_std.clicked.connect(lambda: self.set_viewport_stage_mode("standard"))
        seg_lay.addWidget(self.btn_mode_std)

        self.btn_mode_adv = QPushButton("Advance 3D", self.seg_pill)
        self.btn_mode_adv.setCheckable(True)
        self.btn_mode_adv.setMinimumWidth(78)
        self.btn_mode_adv.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btn_mode_adv.setToolTip("Buka Mode Advance 3D Stage & Blocking Payung (X / Y / Z)")
        self.btn_mode_adv.setStyleSheet("""
            QPushButton {
                background: transparent; color: #b7a4f0;
                border: 1px solid transparent; border-radius: 7px;
                padding: 4px 8px; font-size: 10.5px; font-weight: 600;
            }
            QPushButton:hover { color: #ffffff; background-color: rgba(124,77,255,0.18); }
            QPushButton:checked {
                background: qlineargradient(x1:0, y1:0, x2:1, y2:0, stop:0 #00b8ff, stop:0.5 #7c4dff, stop:1 #e040fb);
                color: #ffffff; border-color: #82e9ff; font-weight: 800;
            }
        """)
        self.btn_mode_adv.clicked.connect(lambda: self.set_viewport_stage_mode("advance_3d"))
        seg_lay.addWidget(self.btn_mode_adv)

        self.btn_mode_canvas = QPushButton("✦ Canvas", self.seg_pill)
        self.btn_mode_canvas.setCheckable(True)
        self.btn_mode_canvas.setMinimumWidth(72)
        self.btn_mode_canvas.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btn_mode_canvas.setToolTip("Mode Edit Canvas 2D Mapper + Live 3D langsung di Panggung Utama")
        self.btn_mode_canvas.setStyleSheet("""
            QPushButton {
                background: transparent; color: #7dd3fc;
                border: 1px solid transparent; border-radius: 7px;
                padding: 4px 8px; font-size: 10.5px; font-weight: 700;
            }
            QPushButton:hover { color: #ffffff; background-color: rgba(0,229,255,0.16); }
            QPushButton:checked {
                background: qlineargradient(x1:0, y1:0, x2:1, y2:0, stop:0 #06b6d4, stop:0.5 #7c3aed, stop:1 #e040fb);
                color: #ffffff; border-color: #38f6ff; font-weight: 800;
            }
        """)
        self.btn_mode_canvas.setVisible(is_owner_pro_enabled())
        self.btn_mode_canvas.clicked.connect(lambda: self.set_viewport_stage_mode("canvas"))
        seg_lay.addWidget(self.btn_mode_canvas)
        self.seg_pill.adjustSize()
        self.seg_pill.raise_()

        # Split 3D Toggle Pill (visible in ✦ Canvas mode beside seg_pill)
        self.btn_split_3d = QPushButton("◫ Split 3D", self)
        self.btn_split_3d.setCheckable(True)
        self.btn_split_3d.setChecked(True)
        self.btn_split_3d.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btn_split_3d.setToolTip("Tampilkan 2D Canvas Mapper & Live 3D Stage berdampingan")
        self.btn_split_3d.setStyleSheet("""
            QPushButton {
                background-color: rgba(10, 15, 28, 222); color: #9bb4d4;
                border: 1px solid rgba(56, 189, 248, 0.45); border-radius: 9px;
                padding: 5px 11px; font-size: 10.5px; font-weight: 700;
            }
            QPushButton:hover { color: #ffffff; border-color: #38bdf8; }
            QPushButton:checked {
                background: qlineargradient(x1:0, y1:0, x2:1, y2:0, stop:0 rgba(6,182,212,0.34), stop:1 rgba(124,58,237,0.34));
                color: #ffffff; border-color: #38f6ff;
            }
        """)
        self.btn_split_3d.toggled.connect(self.inline_canvas_stage.set_split_3d_enabled)
        self.btn_split_3d.setVisible(False)
        self.btn_split_3d.adjustSize()
        self.btn_split_3d.raise_()

        # Floating Top-Right Leviwand Mode Controls (Orbit, Spinning, Vertical — visible only for Leviwand in Standard mode)
        self.leviwand_mode_container = QWidget(self)
        self.leviwand_mode_container.setStyleSheet("background: transparent; border: none;")
        lw_layout = QHBoxLayout(self.leviwand_mode_container)
        lw_layout.setContentsMargins(0, 0, 0, 0)
        lw_layout.setSpacing(4)

        self.btn_orbit = QPushButton("Orbit", self.leviwand_mode_container)
        self.btn_orbit.setCheckable(True)
        self.btn_orbit.setChecked(True)
        self.btn_orbit.setStyleSheet(mode_btn_style)
        self.btn_orbit.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btn_orbit.setToolTip("Paket A: Preview 120x58 LED Real-Life Orbit (Patokan keterbacaan logo/teks)")
        self.btn_orbit.clicked.connect(lambda: self._set_leviwand_mode("Orbit"))
        lw_layout.addWidget(self.btn_orbit)

        self.btn_spin = QPushButton("Spinning", self.leviwand_mode_container)
        self.btn_spin.setCheckable(True)
        self.btn_spin.setStyleSheet(mode_btn_style)
        self.btn_spin.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btn_spin.setToolTip("Paket B: Preview Polar 360° Real-Life 58 LED (Patokan keterbacaan logo/teks saat berputar)")
        self.btn_spin.clicked.connect(lambda: self._set_leviwand_mode("Spinning"))
        lw_layout.addWidget(self.btn_spin)

        self.btn_vertical = QPushButton("Vertical", self.leviwand_mode_container)
        self.btn_vertical.setCheckable(True)
        self.btn_vertical.setStyleSheet(mode_btn_style)
        self.btn_vertical.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btn_vertical.setToolTip("Garis tongkat vertikal 58 LED dengan luminous glow")
        self.btn_vertical.clicked.connect(lambda: self._set_leviwand_mode("Vertical"))
        lw_layout.addWidget(self.btn_vertical)

        self.leviwand_mode_container.adjustSize()
        self.leviwand_mode_container.setVisible(False)
        self.leviwand_mode_container.raise_()

        # Hidden compatibility placeholders (P1/P2 legends and Garis Jalur Kabel removed from UI)
        self.umbrella_mode_container = QWidget(self)
        self.umbrella_mode_container.setVisible(False)
        self.chk_guides = QCheckBox("Garis Jalur Kabel", self)
        self.chk_guides.setChecked(False)
        self.chk_guides.setVisible(False)
        self.chk_video = QCheckBox("Video:", self)
        self.chk_video.setLayoutDirection(Qt.LayoutDirection.RightToLeft)
        self.chk_video.toggled.connect(self.canvas.set_show_video)
        self.chk_video.setVisible(False)

    def set_transport_state(self, is_playing: bool, time_sec: float):
        self._is_playing = bool(is_playing)

    def set_master_dimmer(self, brightness: float):
        pct = max(0, min(100, int(round(float(brightness) * 100.0))))
        if pct > 0:
            self._pre_blackout_dimmer = pct

    def _reposition_floating_hud(self):
        w, h = max(1, self.width()), max(1, self.height())
        if hasattr(self, "seg_pill"):
            self.seg_pill.adjustSize()
            self.seg_pill.move(12, 10)
            self.seg_pill.raise_()
        if hasattr(self, "btn_split_3d"):
            self.btn_split_3d.adjustSize()
            sx = self.seg_pill.x() + self.seg_pill.width() + 8 if hasattr(self, "seg_pill") else 280
            self.btn_split_3d.move(sx, 11)
            if self.btn_split_3d.isVisible():
                self.btn_split_3d.raise_()
        if hasattr(self, "leviwand_mode_container") and self.leviwand_mode_container.isVisible():
            self.leviwand_mode_container.adjustSize()
            lw_x = max(210, w - self.leviwand_mode_container.width() - 12)
            self.leviwand_mode_container.move(lw_x, 12)
            self.leviwand_mode_container.raise_()

    def resizeEvent(self, event):
        super().resizeEvent(event)
        self._reposition_floating_hud()

    def _set_umbrella_mode(self, mode: str):
        self.canvas.set_umbrella_mode("Dome")

    def _set_leviwand_mode(self, mode: str):
        self.btn_orbit.setChecked(mode == "Orbit")
        self.btn_spin.setChecked(mode in ("Spinning", "Spin"))
        self.btn_vertical.setChecked(mode == "Vertical")
        self.canvas.set_leviwand_mode(mode)
        win = self.window()
        if win and hasattr(win, "_render_current_frame"):
            win._render_current_frame()

    def _on_guides_toggled(self, checked: bool):
        self.canvas.set_show_guides(False)

    def set_active_device_type(self, dev_type: DeviceType):
        self.canvas.device_type = dev_type
        is_wand = (dev_type == DeviceType.LEVIWAND) and (not self.advance_mode) and (not self.canvas_mode)
        self.leviwand_mode_container.setVisible(is_wand)
        self.umbrella_mode_container.setVisible(False)
        self.chk_guides.setVisible(False)
        self._reposition_floating_hud()

    def set_leviwand_controls_visible(self, visible: bool):
        self.leviwand_mode_container.setVisible(bool(visible) and (not self.advance_mode) and (not self.canvas_mode))
        self.umbrella_mode_container.setVisible(False)
        self.chk_guides.setVisible(False)
        self._reposition_floating_hud()

    def set_device(self, dev_type: DeviceType, track_name: str = ""):
        self.canvas.set_device_type(dev_type, track_name)

    def refresh_owner_pro_visibility(self):
        from ..core.pro_license import is_owner_pro_enabled
        pro_on = is_owner_pro_enabled()
        if hasattr(self, "btn_mode_canvas"):
            self.btn_mode_canvas.setVisible(pro_on)
        if not pro_on and self.canvas_mode:
            self.set_viewport_stage_mode("standard")
        self._reposition_floating_hud()

    def set_viewport_stage_mode(self, mode: str):
        mode = str(mode or "standard").lower()
        if mode == "canvas":
            from ..core.pro_license import is_owner_pro_enabled
            if not is_owner_pro_enabled():
                mode = "standard"
        self.advance_mode = (mode == "advance_3d")
        self.canvas_mode = (mode == "canvas")
        self.btn_mode_std.setChecked(mode == "standard")
        self.btn_mode_adv.setChecked(self.advance_mode)
        if hasattr(self, "btn_mode_canvas"):
            self.btn_mode_canvas.setChecked(self.canvas_mode)
        if hasattr(self, "btn_split_3d"):
            self.btn_split_3d.setVisible(self.canvas_mode)

        stack_idx = 2 if self.canvas_mode else (1 if self.advance_mode else 0)
        self.view_stack.setCurrentIndex(stack_idx)

        if self.advance_mode:
            self.leviwand_mode_container.setVisible(False)
            if not getattr(self.advance_stage, "_in_fullscreen_show_mode", False):
                if hasattr(self.advance_stage, "hud_frame"):
                    self.advance_stage.hud_frame.setVisible(True)
                if hasattr(self.advance_stage, "xyz_bar"):
                    self.advance_stage.xyz_bar.setVisible(True)
            self.advance_stage._reposition_overlays()
            QTimer.singleShot(25, self.advance_stage._reposition_overlays)
        elif self.canvas_mode:
            self.leviwand_mode_container.setVisible(False)
            if hasattr(self, "inline_canvas_stage"):
                self.inline_canvas_stage._reposition_overlays()
                QTimer.singleShot(25, self.inline_canvas_stage._reposition_overlays)

        self._reposition_floating_hud()
        QTimer.singleShot(50, self._reposition_floating_hud)
        self.advance_mode_toggled.emit(self.advance_mode)
        self.mode_changed.emit(mode)

    def set_advance_mode(self, enabled: bool):
        self.set_viewport_stage_mode("advance_3d" if enabled else "standard")

    def update_multi_tracks(self, tracks_data: List[Dict[str, Any]], playhead_time: float = 0.0):
        self.canvas.update_multi_tracks(tracks_data, playhead_time)

    def update_simulation(self, led_colors: List[Tuple[int, int, int]], playhead_time: float = 0.0):
        self.canvas.update_frame(led_colors, playhead_time)
