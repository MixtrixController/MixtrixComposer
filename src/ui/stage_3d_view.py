"""
Advance Mode 3D Stage & 2D Floor Plan Interactive Viewport (MixTrix Advance 3D Lab):
- Crisp ALL-1,352-LED 3D curved umbrella canopy rendering with sRGB display LUT
  so logos, text, and patterns are clearly visible in 3D!
- 2 Umbrella Facing modes: 'Atas' (canopy faces up) & 'Depan' (canopy tilts 90° facing audience).
- Extra-wide 2D Floor Plan for effortless click-and-drag X/Y positioning.
- Dropdown menu '+ Tambah Blocking' with 12 formation presets (clicking any preset immediately adds a blocking!).
"""

import math
import time
from typing import Dict, List, Optional, Tuple, Any
import numpy as np
from PySide6.QtWidgets import (
    QWidget, QVBoxLayout, QHBoxLayout, QPushButton, QLabel, QDoubleSpinBox, QFrame, QMenu
)
from PySide6.QtGui import (
    QPainter, QColor, QPen, QBrush, QFont, QPolygonF, QRadialGradient, QImage, QPixmap, QMouseEvent, QWheelEvent, QAction, QInputDevice
)
from PySide6.QtCore import Qt, Signal, QPointF, QRectF, QTimer, QEvent

from ..core.device_config import DeviceType, UmbrellaDeviceConfig, UmbrellaV1DeviceConfig, CostumeDeviceConfig, is_umbrella_device
from ..core.blocking import BlockingFormationClip, StageBlockingEngine, FORMATION_PRESETS, CustomBlockingPresetManager
from ..core.gpu_prefer import should_use_opengl_canvas


def populate_blocking_presets_menu(
    menu: QMenu,
    parent_widget,
    on_apply_key,
    on_save_clicked=None,
    on_delete_id=None,
):
    """Populates a Stage Blocking dropdown menu with Save Preset, Saved Custom Presets, and 18 Stage Presets."""
    menu.clear()
    if callable(on_save_clicked):
        act_save = QAction("★ Save Current Blocking Preset...", parent_widget)
        act_save.triggered.connect(lambda _=False: on_save_clicked())
        menu.addAction(act_save)
        menu.addSeparator()

    customs = CustomBlockingPresetManager.list_presets()
    if customs:
        hdr_c = QAction("— SAVED PRESETS —", parent_widget)
        hdr_c.setEnabled(False)
        menu.addAction(hdr_c)
        for cp in customs:
            cp_id = str(cp.get("id", ""))
            cp_name = str(cp.get("name", "Custom"))
            act_c = QAction(f"★ {cp_name}", parent_widget)
            act_c.triggered.connect(lambda _=False, k=f"custom:{cp_id}": on_apply_key(k))
            menu.addAction(act_c)
        del_sub = menu.addMenu("🗑 Hapus Saved Preset")
        for cp in customs:
            cp_id = str(cp.get("id", ""))
            cp_name = str(cp.get("name", "Custom"))
            act_d = QAction(f"Hapus '{cp_name}'", parent_widget)
            if callable(on_delete_id):
                act_d.triggered.connect(lambda _=False, pid=cp_id: on_delete_id(pid))
            else:
                act_d.triggered.connect(lambda _=False, pid=cp_id: CustomBlockingPresetManager.delete_preset(pid))
            del_sub.addAction(act_d)
        menu.addSeparator()

    hdr_b = QAction("— STAGE PRESETS —", parent_widget)
    hdr_b.setEnabled(False)
    menu.addAction(hdr_b)
    for key, lbl in FORMATION_PRESETS:
        act = QAction(lbl, parent_widget)
        act.triggered.connect(lambda _=False, k=key: on_apply_key(k))
        menu.addAction(act)

_STAGE_BASE_CLS = QWidget
_STAGE_IS_GL = False
if should_use_opengl_canvas():
    try:
        from PySide6.QtOpenGLWidgets import QOpenGLWidget
        _STAGE_BASE_CLS = QOpenGLWidget
        _STAGE_IS_GL = True
    except Exception:
        _STAGE_BASE_CLS = QWidget
        _STAGE_IS_GL = False


class Stage3DCanvas(_STAGE_BASE_CLS):
    """Interactive 3D Perspective Stage & Wide 2D Top-Down Floor Plan canvas."""
    device_selected = Signal(str)
    selection_changed = Signal(list)                          # list of selected track_ids (index 0 = ★ Leader)
    device_position_edited = Signal(str, float, float, float) # track_id, x, y, z
    multi_positions_edited = Signal(dict)                     # {track_id: (x, y, z)}
    device_drag_started = Signal()                            # emitted once on first move of a 3D/2D device drag
    device_drag_finished = Signal()                           # emitted once on mouse release after a device drag

    # True-color 1:1 sRGB LUT (main_window already supplies true sRGB preview_gamma=1.0;
    # applying extra inverse gamma here washes out saturation!)
    _DISPLAY_LUT: np.ndarray = np.arange(256, dtype=np.uint8)

    # Alternating neon accent palette matching Timeline device badges 1:1
    _TRACK_ACCENTS = (
        QColor(0, 229, 255),   # 01 Cyan
        QColor(179, 136, 255), # 02 Purple
        QColor(0, 230, 118),   # 03 Emerald
        QColor(255, 215, 64),  # 04 Amber
        QColor(255, 64, 129),  # 05 Pink
    )

    def __init__(self, parent=None):
        super().__init__(parent)
        if not _STAGE_IS_GL:
            self.setAttribute(Qt.WidgetAttribute.WA_OpaquePaintEvent, True)
        self.setAttribute(Qt.WidgetAttribute.WA_AcceptTouchEvents, True)
        self.setMouseTracking(True)
        self.setMinimumSize(200, 130)
        self._touchpad_latch_until: float = 0.0

        self.view_mode: str = "3d"  # "3d" or "2d"
        self.show_labels: bool = True
        self.show_hud_hint: bool = True
        self._user_orbited_cam: bool = False
        self.mirror_edit: bool = False
        self.magnet_enabled: bool = True
        self.lock_rotation: bool = False
        self.drag_3d_depth_mode: bool = False  # False: X/Z (Atas-Bawah Numpuk), True: X/Y (Depan-Belakang)
        self._drag_raw_xyz: Tuple[float, float, float] = (0.0, 0.0, 1.8)
        self._snap_guides: List[Tuple[str, float, str]] = []  # [("x"|"y"|"z", world_val, kind)]
        self.zoom_2d: float = 1.0
        self.pan_2d_x: float = 0.0
        self.pan_2d_y: float = 0.0
        self._panning_2d: bool = False
        self.stage_w: float = 12.0  # wider 12m stage (-6 .. +6)
        self.stage_d: float = 6.0   # 6m depth (-3 .. +3)

        # 3D Orbit Camera parameters (closer default for big, crisp LED readability)
        self.cam_yaw: float = 0.0
        self.cam_pitch: float = 0.38
        self.cam_dist: float = 9.0
        self.cam_target = np.array([0.0, 0.0, 1.45], dtype=np.float32)

        self._dragging_cam: bool = False
        self._panning_cam: bool = False
        self._dragging_device_id: Optional[str] = None
        self._last_mouse = QPointF()
        self._press_mouse = QPointF()
        self._press_hit_empty: bool = False

        self.tracks_data: List[Dict[str, Any]] = []
        # track_id -> (x, y, z, tilt_rad)
        self.positions_map: Dict[str, Tuple[float, float, float, float]] = {}
        self.prev_positions_map: Dict[str, Tuple[float, float, float, float]] = {}
        self.selected_track_id: Optional[str] = None
        self.selected_track_ids: List[str] = []     # Multi-select list; index 0 = ★ Parent
        self.links_map: Dict[str, str] = {}         # Flexible per-blocking links: {child_tid: parent_tid}
        self.group_filter: str = "all"              # "all" | "umbrella" | "costume"
        self._screen_hit_boxes: Dict[str, Tuple[float, float, float]] = {}
        self._label_hit_rects: Dict[str, QRectF] = {}  # Clickable device name pills in 3D & 2D view!

        # ALL 1,352 physical umbrella LED coordinates on a 3D curved dome (radius 0.53m = Ø 1.06m, dome height 0.19m)
        raw_pos = UmbrellaDeviceConfig.get_led_positions()
        nx = np.array([p[0] for p in raw_pos], dtype=np.float32)
        ny = np.array([p[1] for p in raw_pos], dtype=np.float32)
        r2 = np.clip(nx * nx + ny * ny, 0.0, 1.0)
        self._dome_local_x = nx * 0.53
        self._dome_local_y = ny * 0.53
        self._dome_local_z = (1.0 - r2) * 0.19

        # ALL 1,832 physical Payung V1 LED coordinates on the same Ø 1.06m 3D curved dome (42 dead LEDs masked)
        raw_v1 = UmbrellaV1DeviceConfig.get_led_positions()
        nx1 = np.array([p[0] for p in raw_v1], dtype=np.float32)
        ny1 = np.array([p[1] for p in raw_v1], dtype=np.float32)
        r2_1 = np.clip(nx1 * nx1 + ny1 * ny1, 0.0, 1.0)
        self._dome_v1_local_x = nx1 * 0.53
        self._dome_v1_local_y = ny1 * 0.53
        self._dome_v1_local_z = (1.0 - r2_1) * 0.19
        self._dome_v1_active_mask = ~UmbrellaV1DeviceConfig.get_dead_mask()

        # ALL 320 physical Kostum Opsi C volumetric coordinates (0.98m W x 0.34m D x 1.84m H)
        c_pos = CostumeDeviceConfig.get_led_positions()
        c_depths = CostumeDeviceConfig.get_led_3d_depth()
        self._costume_local_x = np.array([(p[0] / 0.80) * (CostumeDeviceConfig.PHYS_W * 0.5) for p in c_pos], dtype=np.float32)
        self._costume_local_y = np.array([nd * (CostumeDeviceConfig.PHYS_D * 0.5) for nd in c_depths], dtype=np.float32)
        self._costume_local_z = np.array([((p[1] + 1.0) * 0.5) * CostumeDeviceConfig.PHYS_H for p in c_pos], dtype=np.float32)
        self._costume_led_local = np.column_stack([
            self._costume_local_x, self._costume_local_y, self._costume_local_z
        ]).astype(np.float32)
        self._costume_verts_local, self._costume_faces = CostumeDeviceConfig.get_volumetric_3d_mesh()
        c_poly = CostumeDeviceConfig.get_silhouette_polygon()
        self._costume_poly_x = np.array([(p[0] / 0.80) * (CostumeDeviceConfig.PHYS_W * 0.5) for p in c_poly], dtype=np.float32)
        self._costume_poly_z = np.array([((p[1] + 1.0) * 0.5) * CostumeDeviceConfig.PHYS_H for p in c_poly], dtype=np.float32)

        # Canopy rim circle (24 segments, Ø 1.10m outer rim) for crisp dark backing disk behind LEDs
        ang = np.linspace(0.0, 2.0 * math.pi, 24, endpoint=False, dtype=np.float32)
        self._rim_x = np.cos(ang) * 0.55
        self._rim_y = np.sin(ang) * 0.55
        self._rim_z = np.zeros_like(ang)

        self._font_hdr = QFont("Inter", 8, QFont.Weight.Bold)
        self._font_lbl = QFont("Inter", 8, QFont.Weight.DemiBold)
        self._font_mono = QFont("JetBrains Mono", 8)

        # Performance caches for silky-smooth 25fps playback with zero per-frame re-allocation/re-projection
        self._led_rgba_buf: Optional[np.ndarray] = None
        self._live_qimg: Optional[QImage] = None
        self._live_bg_key: Optional[tuple] = None
        self._live_bg_qimg: Optional[QImage] = None
        self._pill_pix_cache: Dict[tuple, QPixmap] = {}
        self._stage_bg_cache_key: Optional[tuple] = None
        self._stage_bg_cache_pix: Optional[QPixmap] = None
        self._umb_proj_cache: Dict[tuple, tuple] = {}
        self._costume_proj_cache: Dict[tuple, tuple] = {}
        # Dedicated reusable buffers for ultra-fast 1080p MP4 video export (freed after export)
        self._exp_qimg: Optional[QImage] = None
        self._exp_rgba_buf: Optional[np.ndarray] = None
        self._exp_bg_key: Optional[tuple] = None
        self._exp_bg_qimg: Optional[QImage] = None

    def set_view_mode(self, mode: str):
        self.view_mode = "2d" if mode == "2d" else "3d"
        self.update()

    def is_device_in_active_filter(self, dev_type) -> bool:
        gf = str(getattr(self, "group_filter", "all") or "all").lower()
        if gf == "all":
            return True
        if gf == "costume":
            return dev_type == DeviceType.COSTUME
        if gf == "umbrella":
            return is_umbrella_device(dev_type)
        return True

    def set_group_filter(self, group_key: str):
        gf = str(group_key or "all").lower()
        self.group_filter = gf if gf in ("all", "umbrella", "costume") else "all"
        self.update()

    def set_camera_preset(self, preset: str):
        self.view_mode = "3d"
        self._user_orbited_cam = False
        if preset == "front":
            self.cam_yaw, self.cam_pitch, self.cam_dist = 0.0, 0.24, 8.6
        elif preset == "iso":
            self.cam_yaw, self.cam_pitch, self.cam_dist = 0.52, 0.48, 9.8
        elif preset == "side":
            self.cam_yaw, self.cam_pitch, self.cam_dist = 1.48, 0.26, 9.5
        elif preset == "top3d":
            self.cam_yaw, self.cam_pitch, self.cam_dist = 0.0, 1.32, 10.5
        self.cam_target = np.array([0.0, 0.0, 1.45], dtype=np.float32)
        if preset == "front" and self.positions_map:
            self.auto_frame_front_stack()
        self.update()

    def auto_frame_front_stack(self):
        """Centers & frames Front camera cleanly on the active formation horizontally and vertically."""
        if not self.positions_map:
            self.cam_target = np.array([0.0, 0.0, 1.45], dtype=np.float32)
            self.cam_dist = 8.6
            self.update()
            return
        xs = [float(p[0]) for p in self.positions_map.values()]
        ys = [float(p[1]) for p in self.positions_map.values()]
        zs = [float(p[2]) for p in self.positions_map.values()]
        x_mid = 0.5 * (min(xs) + max(xs))
        y_mid = 0.5 * (min(ys) + max(ys))
        z_min = max(0.3, min(zs))
        z_max = max(zs)
        x_span = max(0.0, max(xs) - min(xs))
        z_span = max(0.0, z_max - z_min)
        target_z = max(1.15, min(4.8, 0.5 * (z_min + z_max)))
        needed_d = max(7.4, 4.4 + z_span * 1.45, 4.2 + x_span * 0.88)
        self.cam_target = np.array([float(x_mid), float(y_mid), float(target_z)], dtype=np.float32)
        self.cam_dist = float(min(18.5, needed_d))
        self.update()

    def update_stage_state(
        self,
        tracks_data: List[Dict[str, Any]],
        positions_map: Dict[str, Tuple[float, float, float, float]],
        prev_positions_map: Optional[Dict[str, Tuple[float, float, float, float]]] = None,
        selected_track_id: Optional[str] = None,
    ):
        self.tracks_data = tracks_data
        self.positions_map = positions_map
        self.prev_positions_map = prev_positions_map or {}
        if selected_track_id is not None:
            self.selected_track_id = selected_track_id
        self.update()

    def _get_cam_basis(self):
        b_key = (
            round(float(self.cam_yaw), 5),
            round(float(self.cam_pitch), 5),
            round(float(self.cam_dist), 4),
            round(float(self.cam_target[0]), 4),
            round(float(self.cam_target[1]), 4),
            round(float(self.cam_target[2]), 4),
        )
        cached = getattr(self, "_cam_basis_cache", None)
        if cached is not None and cached[0] == b_key:
            return cached[1], cached[2]

        cy, sy = math.cos(self.cam_yaw), math.sin(self.cam_yaw)
        cp, sp = math.cos(self.cam_pitch), math.sin(self.cam_pitch)
        cam_pos = self.cam_target + np.array([
            self.cam_dist * cp * sy,
            -self.cam_dist * cp * cy,
            self.cam_dist * sp,
        ], dtype=np.float32)

        fwd = self.cam_target - cam_pos
        fwd /= max(1e-6, float(np.linalg.norm(fwd)))
        world_up = np.array([0.0, 0.0, 1.0], dtype=np.float32)
        right = np.cross(fwd, world_up)
        rn = float(np.linalg.norm(right))
        right = np.array([1.0, 0.0, 0.0], dtype=np.float32) if rn < 1e-5 else (right / rn)
        up = np.cross(right, fwd)
        basis_mat = np.column_stack([right, up, fwd]).astype(np.float32)
        self._cam_basis_cache = (b_key, cam_pos, basis_mat)
        return cam_pos, basis_mat

    def _project_3d(self, pts_world: np.ndarray, w: float, h: float) -> Tuple[np.ndarray, np.ndarray, np.ndarray]:
        cam_pos, basis_mat = self._get_cam_basis()
        cam_coords = (pts_world - cam_pos) @ basis_mat
        cx = cam_coords[:, 0]
        cy_c = cam_coords[:, 1]
        cz = cam_coords[:, 2]

        focal = max(w * 0.62, min(w, h) * 1.25)
        safe_z = np.maximum(0.25, cz)
        inv_z = focal / safe_z
        sx = (w * 0.5) + cx * inv_z
        sy_s = (h * 0.54) - cy_c * inv_z
        return sx, sy_s, cz

    def _get_2d_rect(self, w: float, h: float) -> Tuple[float, float, float, float]:
        """True 1:1 physical meter aspect ratio 2D Stage bounds with interactive zoom & pan."""
        pad_x = 18.0
        pad_top = 24.0
        pad_bot = 24.0
        avail_w = max(120.0, w - pad_x * 2.0)
        avail_h = max(80.0, h - pad_top - pad_bot)
        # Preserve exact 1:1 meter-to-pixel scale on X and Y (stage_w:stage_d = 12m:6m = 2:1)
        base_scale = min(avail_w / self.stage_w, avail_h / self.stage_d)
        scale = base_scale * self.zoom_2d
        sw_px = self.stage_w * scale
        sd_px = self.stage_d * scale
        x0 = (w - sw_px) * 0.5 + self.pan_2d_x
        y0 = pad_top + (avail_h - sd_px) * 0.5 + self.pan_2d_y
        return x0, y0, sw_px, sd_px

    def _world_to_2d(self, x: float, y: float, w: float, h: float) -> Tuple[float, float, float, float]:
        x0, y0, sw_px, sd_px = self._get_2d_rect(w, h)
        scale_x = sw_px / self.stage_w
        scale_y = sd_px / self.stage_d
        sx = x0 + (x + self.stage_w * 0.5) * scale_x
        sy = y0 + (self.stage_d * 0.5 - y) * scale_y
        return sx, sy, scale_x, scale_y

    def _2d_to_world(self, sx: float, sy: float, w: float, h: float) -> Tuple[float, float]:
        x0, y0, sw_px, sd_px = self._get_2d_rect(w, h)
        wx = ((sx - x0) / max(1.0, sw_px)) * self.stage_w - self.stage_w * 0.5
        wy = self.stage_d * 0.5 - ((sy - y0) / max(1.0, sd_px)) * self.stage_d
        return round(max(-6.0, min(6.0, wx)), 2), round(max(-4.0, min(4.0, wy)), 2)

    def paintEvent(self, event):
        w, h = float(self.width()), float(self.height())
        iw, ih = max(2, int(w)), max(2, int(h))
        self._screen_hit_boxes.clear()
        self._label_hit_rects.clear()

        if self.view_mode == "2d":
            p = QPainter(self)
            p.setRenderHint(QPainter.RenderHint.Antialiasing, True)
            p.fillRect(0, 0, iw, ih, QColor(6, 8, 16))
            self._paint_2d_floorplan(p, w, h)
            p.end()
            return

        # Ultra-fast Direct Zero-Blend Format_RGB32 (native Win32 32-bit BGRA) live renderer:
        # Eliminates full-screen RGBA8888 alpha blending, zero-fill overhead, and QRadialGradient stalls!
        if self._live_qimg is None or self._live_qimg.width() != iw or self._live_qimg.height() != ih:
            self._live_qimg = QImage(iw, ih, QImage.Format.Format_RGB32)
        img = self._live_qimg
        pending_leds: list = []
        p_buf = QPainter(img)
        p_buf.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        draw_meta = self._paint_3d_stage(
            p_buf, w, h,
            export_clean=False,
            deferred_rgb_leds=pending_leds,
            use_rgb32_bg=True,
        )
        p_buf.end()

        if pending_leds:
            bpl = img.bytesPerLine()
            bgra = np.frombuffer(img.bits(), dtype=np.uint8).reshape((ih, bpl // 4, 4))[:, :iw, :]
            unlit_bgra = np.array([32, 22, 18, 255], dtype=np.uint8)
            buf_lit = getattr(self, "_bgra_lit_buf", None)
            for item in pending_leds:
                kind = item[0]
                if kind == "unlit":
                    _, ux, uy = item
                    bgra[uy, ux] = unlit_bgra
                elif kind == "lit":
                    _, lx, ly, rgb_lit, offsets = item
                    nl = len(lx)
                    if buf_lit is None or buf_lit.shape[0] < nl:
                        buf_lit = np.empty((max(nl, 1400), 4), dtype=np.uint8)
                        buf_lit[:, 3] = 255
                        self._bgra_lit_buf = buf_lit
                    bgra_lit = buf_lit[:nl]
                    bgra_lit[:, 0] = rgb_lit[:, 2]
                    bgra_lit[:, 1] = rgb_lit[:, 1]
                    bgra_lit[:, 2] = rgb_lit[:, 0]
                    bgra_lit[:, 3] = 255
                    if len(offsets) == 1:
                        bgra[ly, lx] = bgra_lit
                    else:
                        for dy_o, dx_o in offsets:
                            bgra[ly + dy_o, lx + dx_o] = bgra_lit

        p = QPainter(self)
        p.setCompositionMode(QPainter.CompositionMode.CompositionMode_Source)
        p.drawImage(0, 0, img)
        p.setCompositionMode(QPainter.CompositionMode.CompositionMode_SourceOver)
        p.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        self._paint_3d_overlays(
            p, w, h,
            draw_list=draw_meta[0],
            canopy_top_y=draw_meta[1],
            export_clean=False,
        )
        p.end()

    def _paint_2d_floorplan(self, p: QPainter, w: float, h: float):
        x0, y0, sw_px, sd_px = self._get_2d_rect(w, h)

        p.setBrush(QColor(10, 14, 26))
        p.setPen(QPen(QColor(0, 229, 255, 130), 1.6))
        p.drawRoundedRect(QRectF(x0, y0, sw_px, sd_px), 6, 6)

        # 1-meter grid
        p.setPen(QPen(QColor(26, 38, 66), 1.0))
        half_w = int(self.stage_w / 2)
        half_d = int(self.stage_d / 2)
        for gx in range(-half_w + 1, half_w):
            sx, _, _, _ = self._world_to_2d(float(gx), 0.0, w, h)
            p.drawLine(QPointF(sx, y0), QPointF(sx, y0 + sd_px))
        for gy in range(-half_d + 1, half_d):
            _, sy, _, _ = self._world_to_2d(0.0, float(gy), w, h)
            p.drawLine(QPointF(x0, sy), QPointF(x0 + sw_px, sy))

        # Center crosshair
        cx, cy, sc_x, sc_y = self._world_to_2d(0.0, 0.0, w, h)
        p.setPen(QPen(QColor(124, 77, 255, 120), 1.2, Qt.PenStyle.DashLine))
        p.drawLine(QPointF(cx, y0), QPointF(cx, y0 + sd_px))
        p.drawLine(QPointF(x0, cy), QPointF(x0 + sw_px, cy))

        # Front magenta border
        p.setPen(QPen(QColor(224, 64, 251, 210), 2.5))
        p.drawLine(QPointF(x0 + 4, y0 + sd_px), QPointF(x0 + sw_px - 4, y0 + sd_px))

        p.setFont(self._font_hdr)
        p.setPen(QColor(224, 64, 251))
        p.drawText(QRectF(0, y0 + sd_px + 4, w, 18), Qt.AlignmentFlag.AlignCenter, "▼ FRONT STAGE ▼")
        p.setPen(QColor(125, 145, 180))
        p.drawText(QRectF(0, 4, w, 16), Qt.AlignmentFlag.AlignCenter, f"2D STAGE ({self.zoom_2d:.1f}x) — Scroll: Zoom • Drag: Pan • Double-Click: Reset")

        scale_min = min(sc_x, sc_y)
        for idx_t, td in enumerate(self.tracks_data):
            tid = td.get("track_id", "")
            name = td.get("name", "Device")
            pos = self.positions_map.get(tid, (0.0, 0.0, 1.8, 0.0))
            sx, sy, _, _ = self._world_to_2d(pos[0], pos[1], w, h)
            accent_c = self._TRACK_ACCENTS[idx_t % len(self._TRACK_ACCENTS)]

            prev_pos = self.prev_positions_map.get(tid)
            if prev_pos is not None:
                psx, psy, _, _ = self._world_to_2d(prev_pos[0], prev_pos[1], w, h)
                if math.hypot(sx - psx, sy - psy) > 4.0:
                    p.setPen(QPen(QColor(255, 196, 0, 140), 1.5, Qt.PenStyle.DashLine))
                    p.drawLine(QPointF(psx, psy), QPointF(sx, sy))

            avg_col = self._get_avg_led_color(td)
            # True physical umbrella top-down canopy radius (0.72m = 1.44m diameter, exact 1:1 with 3D Stage!)
            dev_type_2d = td.get("device_type", DeviceType.UMBRELLA)
            in_filter_2d = self.is_device_in_active_filter(dev_type_2d)
            rad_px = max(10.0, (0.52 if dev_type_2d == DeviceType.COSTUME else 0.53) * scale_min)
            if in_filter_2d:
                self._screen_hit_boxes[tid] = (sx, sy, rad_px + 4.0)
            is_parent = (tid in self.links_map.values()) or (len(self.selected_track_ids) >= 2 and self.selected_track_ids[0] == tid)
            is_child = (tid in self.links_map)
            is_sel = in_filter_2d and ((tid == self.selected_track_id) or (tid in self.selected_track_ids))

            is_lit_2d = (avg_col.alpha() > 0 and (avg_col.red() > 4 or avg_col.green() > 4 or avg_col.blue() > 4))
            if is_lit_2d:
                glow = QRadialGradient(sx, sy, rad_px * 1.45)
                ga = 175 if in_filter_2d else 45
                glow.setColorAt(0.0, QColor(avg_col.red(), avg_col.green(), avg_col.blue(), ga))
                glow.setColorAt(1.0, QColor(avg_col.red(), avg_col.green(), avg_col.blue(), 0))
                p.setBrush(glow)
                p.setPen(Qt.PenStyle.NoPen)
                p.drawEllipse(QPointF(sx, sy), rad_px * 1.45, rad_px * 1.45)

            p.save()
            if not in_filter_2d:
                p.setOpacity(0.28)
            p.setBrush(QColor(5, 7, 11, 245))
            default_col = QColor("#fbbf24") if dev_type_2d == DeviceType.COSTUME else accent_c
            rim_2d = QColor(255, 215, 64) if is_parent else (QColor(56, 189, 248) if is_child else (default_col if is_sel else (avg_col if is_lit_2d else default_col)))
            p.setPen(QPen(rim_2d, 3.0 if is_parent else (2.6 if is_sel else 1.5)))
            if dev_type_2d == DeviceType.COSTUME:
                # Top-down Opsi C Techwear shoulders capsule + inner hood ring
                p.drawRoundedRect(QRectF(sx - rad_px * 1.02, sy - rad_px * 0.46, rad_px * 2.04, rad_px * 0.92), rad_px * 0.42, rad_px * 0.42)
                p.setBrush(QColor(14, 20, 34, 235))
                p.drawEllipse(QPointF(sx, sy), rad_px * 0.46, rad_px * 0.46)
            else:
                p.drawEllipse(QPointF(sx, sy), rad_px, rad_px)
            if is_sel:
                p.setBrush(Qt.BrushStyle.NoBrush)
                halo_c = QColor(255, 215, 64, 150) if is_parent else QColor(default_col.red(), default_col.green(), default_col.blue(), 110)
                p.setPen(QPen(halo_c, 4.5))
                if dev_type_2d == DeviceType.COSTUME:
                    p.drawRoundedRect(QRectF(sx - rad_px * 1.02 - 2.5, sy - rad_px * 0.46 - 2.5, rad_px * 2.04 + 5.0, rad_px * 0.92 + 5.0), rad_px * 0.45, rad_px * 0.45)
                else:
                    p.drawEllipse(QPointF(sx, sy), rad_px + 2.0, rad_px + 2.0)

            # Facing arrow toward audience if facing front
            if pos[3] > 0.7:
                p.setPen(QPen(default_col, 2.0))
                p.drawLine(QPointF(sx, sy + rad_px - 3), QPointF(sx, sy + rad_px + 6))

            if self.show_labels:
                p.setFont(self._font_lbl)
                p.setPen(QColor(255, 215, 64) if is_parent else default_col)
                disp_name = f"★ {name}" if is_parent else (f"🔗 {name}" if is_child else name)
                lbl_r = QRectF(sx - 56, sy - rad_px - 22, 112, 17)
                if in_filter_2d:
                    self._label_hit_rects[tid] = lbl_r
                p.drawText(lbl_r, Qt.AlignmentFlag.AlignCenter, disp_name)
            p.setFont(self._font_mono)
            p.setPen(QColor(0, 229, 255) if dev_type_2d != DeviceType.COSTUME else QColor("#fde68a"))
            tag = "DPN" if pos[3] > 0.7 else "ATS"
            p.drawText(QRectF(sx - 38, sy - 7, 76, 14), Qt.AlignmentFlag.AlignCenter, f"Z:{pos[2]:.1f} {tag}")
            p.restore()

        # Draw tether lines for ALL active parent -> child links in 2D
        if self.links_map:
            p.setPen(QPen(QColor(255, 215, 64, 170), 1.8, Qt.PenStyle.DashLine))
            for child_tid, parent_tid in self.links_map.items():
                p_box = self._screen_hit_boxes.get(parent_tid)
                c_box = self._screen_hit_boxes.get(child_tid)
                if p_box and c_box:
                    p.drawLine(QPointF(p_box[0], p_box[1]), QPointF(c_box[0], c_box[1]))

        # Draw Smart Magnet Snap Guide Lines in 2D Floor Plan
        if self._snap_guides and self._dragging_device_id is not None:
            snap_tags = []
            for axis, val_m, kind in self._snap_guides:
                col_g = QColor(0, 229, 255, 230) if kind == "center" else QColor(255, 215, 64, 230)
                p.setPen(QPen(col_g, 1.8, Qt.PenStyle.DashLine))
                if axis == "x":
                    gx, _, _, _ = self._world_to_2d(val_m, 0.0, w, h)
                    p.drawLine(QPointF(gx, y0), QPointF(gx, y0 + sd_px))
                    snap_tags.append(f"X:{val_m:+.2f}m")
                elif axis == "y":
                    _, gy, _, _ = self._world_to_2d(0.0, val_m, w, h)
                    p.drawLine(QPointF(x0, gy), QPointF(x0 + sw_px, gy))
                    snap_tags.append(f"Y:{val_m:+.2f}m")
            if snap_tags:
                p.setFont(self._font_hdr)
                badge_txt = "🧲 SNAP  " + " • ".join(snap_tags)
                bw_s = float(p.fontMetrics().horizontalAdvance(badge_txt) + 18)
                br_s = QRectF(14.0, 42.0, bw_s, 20.0)
                p.setBrush(QColor(10, 20, 36, 230))
                p.setPen(QPen(QColor(0, 229, 255, 200), 1.2))
                p.drawRoundedRect(br_s, 6.0, 6.0)
                p.setPen(QColor("#fde047"))
                p.drawText(br_s, Qt.AlignmentFlag.AlignCenter, badge_txt)

    def release_export_buffers(self):
        """Frees temporary 1080p export buffers immediately after MP4 export finishes."""
        self._exp_qimg = None
        self._exp_rgba_buf = None
        self._exp_bg_key = None
        self._exp_bg_qimg = None

    def render_cinema_slate(
        self,
        width: int = 1920,
        height: int = 1080,
        title: str = "MixTrix 3D Showreel",
        subtitle: str = "MIXTRIX COMPOSER · STAGE VISUALIZATION",
        progress_01: float = 0.5,
    ) -> QImage:
        """Renders an animated obsidian-neon 3D Showreel intro slate frame cleanly in RGB888."""
        iw, ih = int(width), int(height)
        if self._exp_qimg is None or self._exp_qimg.width() != iw or self._exp_qimg.height() != ih:
            self._exp_qimg = QImage(iw, ih, QImage.Format.Format_RGB888)
        img = self._exp_qimg
        img.fill(QColor(6, 8, 16))
        p = QPainter(img)
        p.setRenderHint(QPainter.RenderHint.Antialiasing, True)

        prog = max(0.0, min(1.0, float(progress_01)))
        # Smooth fade in (0..0.25) and fade out (0.78..1.0)
        fade = min(1.0, prog / 0.25) if prog < 0.25 else (max(0.0, (1.0 - prog) / 0.22) if prog > 0.78 else 1.0)
        alpha = int(round(255 * fade))
        res_scale = max(0.75, min(iw, ih) / 1080.0)
        # Sweeping cyan-violet horizon laser bar
        bar_w = iw * (0.18 + 0.50 * min(1.0, prog * 1.45))
        bx0 = (iw - bar_w) * 0.5
        by = ih * 0.54
        p.setPen(QPen(QColor(0, 229, 255, int(alpha * 0.85)), max(2.0, 3.0 * res_scale)))
        p.drawLine(QPointF(bx0, by), QPointF(bx0 + bar_w, by))
        p.setPen(QPen(QColor(213, 0, 249, int(alpha * 0.55)), max(1.0, 1.5 * res_scale)))
        p.drawLine(QPointF(bx0 + bar_w * 0.12, by + 5 * res_scale), QPointF(bx0 + bar_w * 0.88, by + 5 * res_scale))

        # Subtitle pill
        f_sub = QFont("Inter", int(round(11 * res_scale)), QFont.Weight.Bold)
        f_sub.setLetterSpacing(QFont.SpacingType.AbsoluteSpacing, 2.0 * res_scale)
        p.setFont(f_sub)
        p.setPen(QColor(125, 211, 252, alpha))
        p.drawText(QRectF(iw * 0.04, ih * 0.34, iw * 0.92, 34 * res_scale), Qt.AlignmentFlag.AlignCenter, subtitle.upper())

        # Main Project Title
        f_title = QFont("Inter", int(round(30 * res_scale)), QFont.Weight.Bold)
        p.setFont(f_title)
        p.setPen(QColor(248, 250, 252, alpha))
        p.drawText(QRectF(iw * 0.06, ih * 0.40, iw * 0.88, 72 * res_scale), Qt.AlignmentFlag.AlignCenter, str(title or "MixTrix 3D Show"))

        # Cinema 2.39:1 letterbox bars (only for landscape formats)
        if iw >= ih:
            bar_h = int(round(ih * 0.115))
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(QColor(0, 0, 0))
            p.drawRect(0, 0, iw, bar_h)
            p.drawRect(0, ih - bar_h, iw, bar_h)
        p.end()
        return img

    def render_to_image(
        self,
        width: int = 1920,
        height: int = 1080,
        show_labels: bool = False,
        watermark_title: str = "",
        timecode_str: str = "",
        fast_mode: bool = False,
        letterbox: bool = False,
    ) -> QImage:
        """
        Ultra-fast native-resolution (e.g. 1920x1080 Full HD / 1280x720) 3D Stage renderer for MP4 export.
        Uses cached floor/grid + direct RGB888 LED stamping (zero 8.3MB RGBA fill & zero 2M-pixel alpha blend!).
        """
        iw, ih = int(width), int(height)
        if self._exp_qimg is None or self._exp_qimg.width() != iw or self._exp_qimg.height() != ih:
            self._exp_qimg = QImage(iw, ih, QImage.Format.Format_RGB888)
        img = self._exp_qimg
        pending_leds: list = []
        p = QPainter(img)
        if not fast_mode:
            p.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        draw_meta = self._paint_3d_stage(
            p,
            float(iw),
            float(ih),
            export_clean=True,
            override_show_labels=False,
            watermark_title="",
            timecode_str="",
            deferred_rgb_leds=pending_leds,
            fast_export=fast_mode,
        )
        p.end()

        # Direct zero-blend RGB888 stamping right into QImage memory
        if pending_leds:
            bpl = img.bytesPerLine()
            raw_view = np.frombuffer(img.bits(), dtype=np.uint8).reshape((ih, bpl))
            rgb_view = raw_view[:, :iw * 3].reshape((ih, iw, 3))
            unlit_rgb = np.array([18, 22, 32], dtype=np.uint8)
            for item in pending_leds:
                kind = item[0]
                if kind == "unlit":
                    _, ux, uy = item
                    rgb_view[uy, ux] = unlit_rgb
                elif kind == "lit":
                    _, lx, ly, rgb_lit, offsets = item
                    for dy_o, dx_o in offsets:
                        rgb_view[ly + dy_o, lx + dx_o] = rgb_lit

        # Draw crisp labels, optional watermark, or Cinema Letterbox bars on top of stamped LEDs
        if show_labels or watermark_title or timecode_str or letterbox:
            p2 = QPainter(img)
            if not fast_mode:
                p2.setRenderHint(QPainter.RenderHint.Antialiasing, True)
            if show_labels or watermark_title or timecode_str:
                self._paint_3d_overlays(
                    p2, float(iw), float(ih),
                    draw_list=draw_meta[0],
                    canopy_top_y=draw_meta[1],
                    export_clean=True,
                    override_show_labels=show_labels,
                    watermark_title=watermark_title,
                    timecode_str=timecode_str,
                )
            if letterbox:
                bar_h = int(round(ih * 0.115))
                p2.setPen(Qt.PenStyle.NoPen)
                p2.setBrush(QColor(0, 0, 0))
                p2.drawRect(0, 0, iw, bar_h)
                p2.drawRect(0, ih - bar_h, iw, bar_h)
            p2.end()
        return img

    def _paint_3d_stage(
        self,
        p: QPainter,
        w: float,
        h: float,
        export_clean: bool = False,
        override_show_labels: Optional[bool] = None,
        watermark_title: str = "",
        timecode_str: str = "",
        deferred_rgb_leds: Optional[list] = None,
        use_rgb32_bg: bool = False,
        fast_export: bool = False,
    ):
        half_w = self.stage_w * 0.5
        half_d = self.stage_d * 0.5
        iw, ih = int(w), int(h)
        cam_key = (
            round(float(self.cam_yaw), 3),
            round(float(self.cam_pitch), 3),
            round(float(self.cam_dist), 3),
            round(float(self.cam_target[0]), 3),
            round(float(self.cam_target[1]), 3),
            round(float(self.cam_target[2]), 3),
        )

        # 1 & 2. Stage Floor + Perspective Grid + Front Lip (cached when camera/size unchanged!)
        def _draw_stage_floor_and_grid(tp: QPainter):
            floor_corners = np.array([
                [-half_w, -half_d, 0.0],
                [half_w, -half_d, 0.0],
                [half_w, half_d, 0.0],
                [-half_w, half_d, 0.0],
            ], dtype=np.float32)
            fx, fy, _ = self._project_3d(floor_corners, w, h)
            tp.setBrush(QColor(10, 14, 26))
            tp.setPen(QPen(QColor(0, 229, 255, 120), 1.5))
            tp.drawPolygon(QPolygonF([QPointF(float(fx[i]), float(fy[i])) for i in range(4)]))

            tp.setPen(QPen(QColor(24, 38, 68, 150), 1.0))
            for gx in range(-int(half_w) + 1, int(half_w)):
                seg = np.array([[float(gx), -half_d, 0.0], [float(gx), half_d, 0.0]], dtype=np.float32)
                sx, sy, _ = self._project_3d(seg, w, h)
                tp.drawLine(QPointF(float(sx[0]), float(sy[0])), QPointF(float(sx[1]), float(sy[1])))
            for gy in range(-int(half_d) + 1, int(half_d)):
                seg = np.array([[-half_w, float(gy), 0.0], [half_w, float(gy), 0.0]], dtype=np.float32)
                sx, sy, _ = self._project_3d(seg, w, h)
                tp.drawLine(QPointF(float(sx[0]), float(sy[0])), QPointF(float(sx[1]), float(sy[1])))

            front_seg = np.array([[-half_w, -half_d, 0.0], [half_w, -half_d, 0.0]], dtype=np.float32)
            fsx, fsy, _ = self._project_3d(front_seg, w, h)
            tp.setPen(QPen(QColor(224, 64, 251, 220), 2.6))
            tp.drawLine(QPointF(float(fsx[0]), float(fsy[0])), QPointF(float(fsx[1]), float(fsy[1])))

        bg_key = (iw, ih, cam_key, round(float(self.stage_w), 2), round(float(self.stage_d), 2))
        n_tracks = len(self.tracks_data)
        if use_rgb32_bg and iw > 0 and ih > 0:
            if self._live_bg_key != bg_key or self._live_bg_qimg is None:
                bg_img = QImage(iw, ih, QImage.Format.Format_RGB32)
                bg_img.fill(QColor(6, 8, 16))
                bp = QPainter(bg_img)
                bp.setRenderHint(QPainter.RenderHint.Antialiasing, True)
                _draw_stage_floor_and_grid(bp)
                bp.end()
                self._live_bg_key = bg_key
                self._live_bg_qimg = bg_img
            p.setCompositionMode(QPainter.CompositionMode.CompositionMode_Source)
            p.drawImage(0, 0, self._live_bg_qimg)
            p.setCompositionMode(QPainter.CompositionMode.CompositionMode_SourceOver)
        elif not export_clean and iw > 0 and ih > 0:
            if self._stage_bg_cache_key != bg_key or self._stage_bg_cache_pix is None:
                bg_pix = QPixmap(iw, ih)
                bg_pix.fill(Qt.GlobalColor.transparent)
                bp = QPainter(bg_pix)
                bp.setRenderHint(QPainter.RenderHint.Antialiasing, True)
                _draw_stage_floor_and_grid(bp)
                bp.end()
                self._stage_bg_cache_key = bg_key
                self._stage_bg_cache_pix = bg_pix
            p.drawPixmap(0, 0, self._stage_bg_cache_pix)
        elif export_clean and iw > 0 and ih > 0:
            if self._exp_bg_key != bg_key or self._exp_bg_qimg is None:
                bg_img = QImage(iw, ih, QImage.Format.Format_RGB888)
                bg_img.fill(QColor(6, 8, 16))
                bp = QPainter(bg_img)
                bp.setRenderHint(QPainter.RenderHint.Antialiasing, True)
                _draw_stage_floor_and_grid(bp)
                bp.end()
                self._exp_bg_key = bg_key
                self._exp_bg_qimg = bg_img
            p.drawImage(0, 0, self._exp_bg_qimg)
        else:
            _draw_stage_floor_and_grid(p)

        # 3. Depth sort farthest -> nearest (batch project all track centers in ONE call!)
        draw_list = []
        if n_tracks > 0:
            centers_3d = np.empty((n_tracks, 3), dtype=np.float32)
            pos_list = []
            for idx_t, td in enumerate(self.tracks_data):
                tid = td.get("track_id", "")
                pos = self.positions_map.get(tid, (0.0, 0.0, 1.8, 0.0))
                pos_list.append((tid, pos))
                centers_3d[idx_t, 0] = pos[0]
                centers_3d[idx_t, 1] = pos[1]
                centers_3d[idx_t, 2] = pos[2]
            csx, csy, ccz = self._project_3d(centers_3d, w, h)
            for idx_t, td in enumerate(self.tracks_data):
                tid, pos = pos_list[idx_t]
                draw_list.append((float(ccz[idx_t]), idx_t, tid, td, pos, float(csx[idx_t]), float(csy[idx_t])))
            draw_list.sort(key=lambda item: item[0], reverse=True)

        # Reuse pre-allocated RGBA overlay buffer (skipped completely when deferred_rgb_leds direct-stamps RGB888!)
        led_rgba = None
        if deferred_rgb_leds is None:
            if not export_clean:
                if self._led_rgba_buf is None or self._led_rgba_buf.shape[0] != ih or self._led_rgba_buf.shape[1] != iw:
                    self._led_rgba_buf = np.zeros((ih, iw, 4), dtype=np.uint8)
                else:
                    self._led_rgba_buf.fill(0)
                led_rgba = self._led_rgba_buf
            else:
                if self._exp_rgba_buf is None or self._exp_rgba_buf.shape[0] != ih or self._exp_rgba_buf.shape[1] != iw:
                    self._exp_rgba_buf = np.zeros((ih, iw, 4), dtype=np.uint8)
                else:
                    self._exp_rgba_buf.fill(0)
                led_rgba = self._exp_rgba_buf

        lut = self._DISPLAY_LUT
        res_scale = max(1.0, w / 960.0)
        led_pad = max(1, int(round(res_scale * 1.6)))
        unlit_rgba_val = np.array([18, 22, 32, 210], dtype=np.uint8)

        canopy_top_y: Dict[str, float] = {}
        for depth, idx_t, tid, td, pos, center_sx, center_sy in draw_list:
            px, py, pz, tilt_rad = pos
            is_sel = (not export_clean) and (tid == self.selected_track_id)
            accent_c = self._TRACK_ACCENTS[idx_t % len(self._TRACK_ACCENTS)]
            avg_col = self._get_avg_led_color(td)
            floor_r = max(12.0, 160.0 / max(2.2, depth))
            dev_type = td.get("device_type", DeviceType.UMBRELLA)
            in_filter = self.is_device_in_active_filter(dev_type)
            is_sel = is_sel and in_filter
            is_ghost = (not export_clean) and (not in_filter)

            if is_umbrella_device(dev_type):
                is_v1_u = (dev_type == DeviceType.UMBRELLA_V1)
                # Per-umbrella 3D geometry projection cache (1cm quantized -> high cache hit rate even during transitions!)
                proj_key = (
                    iw, ih, cam_key, is_v1_u,
                    round(float(px), 2), round(float(py), 2), round(float(pz), 2),
                    round(float(tilt_rad), 2), led_pad,
                )
                cached_geom = self._umb_proj_cache.get(proj_key)
                if cached_geom is None:
                    ct = math.cos(tilt_rad)
                    st = math.sin(tilt_rad)
                    shaft_len = min(0.98, max(0.62, pz * 0.60))
                    grip_y = py + shaft_len * st
                    grip_z = max(0.08, pz - shaft_len * ct)
                    aux_pts = np.array([
                        [px, py, 0.0],
                        [px, py, pz],
                        [px, grip_y, grip_z],
                    ], dtype=np.float32)
                    asx, asy, _ = self._project_3d(aux_pts, w, h)
                    fx_b, fy_b = float(asx[0]), float(asy[0])
                    sh_p0 = QPointF(float(asx[1]), float(asy[1]))
                    sh_p1 = QPointF(float(asx[2]), float(asy[2]))

                    ry_t = self._rim_y * ct - self._rim_z * st
                    rz_t = self._rim_y * st + self._rim_z * ct
                    rim_world = np.column_stack([self._rim_x + px, ry_t + py, rz_t + pz]).astype(np.float32)
                    rsx, rsy, _ = self._project_3d(rim_world, w, h)
                    top_y = float(np.min(rsy)) if len(rsy) > 0 else (center_sy - floor_r)
                    rim_poly = QPolygonF([QPointF(float(rsx[i]), float(rsy[i])) for i in range(len(rsx))])

                    dlx = self._dome_v1_local_x if is_v1_u else self._dome_local_x
                    dly = self._dome_v1_local_y if is_v1_u else self._dome_local_y
                    dlz = self._dome_v1_local_z if is_v1_u else self._dome_local_z
                    ly_t = dly * ct - dlz * st
                    lz_t = dly * st + dlz * ct
                    pts = np.column_stack([dlx + px, ly_t + py, lz_t + pz]).astype(np.float32)
                    dsx, dsy, _ = self._project_3d(pts, w, h)
                    ix = np.round(dsx).astype(np.int32)
                    iy = np.round(dsy).astype(np.int32)
                    valid = (ix >= led_pad) & (ix < iw - led_pad) & (iy >= led_pad) & (iy < ih - led_pad)
                    if is_v1_u:
                        valid = valid & self._dome_v1_active_mask
                    vx = ix[valid]
                    vy = iy[valid]
                    n_pts = len(pts)

                    cached_geom = (fx_b, fy_b, sh_p0, sh_p1, rim_poly, top_y, valid, vx, vy, n_pts)
                    if len(self._umb_proj_cache) >= 2048:
                        # Drop oldest quarter instead of flushing all umbrellas mid-transition
                        for _k in list(self._umb_proj_cache.keys())[:512]:
                            self._umb_proj_cache.pop(_k, None)
                    self._umb_proj_cache[proj_key] = cached_geom
                else:
                    fx_b, fy_b, sh_p0, sh_p1, rim_poly, top_y, valid, vx, vy, n_pts = cached_geom

                canopy_top_y[tid] = top_y

                is_lit_canopy = (avg_col.alpha() > 0 and (avg_col.red() > 4 or avg_col.green() > 4 or avg_col.blue() > 4))
                if is_lit_canopy and w > 420.0:
                    p.setPen(Qt.PenStyle.NoPen)
                    p.setBrush(QColor(avg_col.red(), avg_col.green(), avg_col.blue(), 48))
                    p.drawEllipse(QPointF(fx_b, fy_b), floor_r * 1.12, floor_r * 0.45)

                if is_sel:
                    p.setBrush(Qt.BrushStyle.NoBrush)
                    p.setPen(QPen(accent_c, 2.2 * res_scale))
                    p.drawEllipse(QPointF(fx_b, fy_b), floor_r * 0.92, floor_r * 0.42)

                # Umbrella shaft/stick + grip cap
                p.setPen(QPen(QColor(120, 145, 185, 230), 2.4))
                p.drawLine(sh_p0, sh_p1)
                p.setBrush(QColor(70, 90, 128))
                p.setPen(Qt.PenStyle.NoPen)
                grip_r = max(2.8, 30.0 / max(2.2, depth))
                p.drawEllipse(sh_p1, grip_r, grip_r)

                # Deep obsidian canopy backing + crisp rim border
                p.setBrush(QColor(5, 7, 11, 248))
                if is_sel:
                    rim_pen = QPen(accent_c, 2.3 * res_scale)
                elif is_lit_canopy and w > 420.0:
                    rim_pen = QPen(QColor(avg_col.red(), avg_col.green(), avg_col.blue(), 220), 2.0 * res_scale)
                else:
                    rim_pen = QPen(QColor(38, 52, 76, 235), 1.3 * res_scale)
                p.setPen(rim_pen)
                p.drawPolygon(rim_poly)

                # 2. Fast 1-shot vectorized RGBA LED stamping using cached (vx, vy, valid)!
                lc = td.get("led_colors")
                if lc is not None and len(lc) == n_pts:
                    arr = np.asarray(lc, dtype=np.uint8)
                    av = arr[valid]
                    if lut is Stage3DCanvas._DISPLAY_LUT:
                        r_v, g_v, b_v = av[:, 0], av[:, 1], av[:, 2]
                    else:
                        r_v = lut[av[:, 0]]
                        g_v = lut[av[:, 1]]
                        b_v = lut[av[:, 2]]
                    lit = (r_v > 6) | (g_v > 6) | (b_v > 6)

                    # Unlit subtle LED housing sockets matching Standard 2D Simulator (18, 22, 32)
                    ux, uy = vx[~lit], vy[~lit]
                    if len(ux) > 0:
                        if deferred_rgb_leds is not None:
                            deferred_rgb_leds.append(("unlit", ux, uy))
                        else:
                            led_rgba[uy, ux] = unlit_rgba_val

                    # Lit crisp bright pixels (1-shot stamp!)
                    lx, ly = vx[lit], vy[lit]
                    n_lit = len(lx)
                    if n_lit > 0:
                        if w <= 420.0:
                            offsets = ((0, 0),)
                        elif fast_export:
                            offsets = ((0, 0), (1, 0), (-1, 0), (0, 1), (0, -1)) if depth < 14.0 else ((0, 0), (1, 0), (0, 1))
                        elif res_scale >= 1.7:
                            offsets = (
                                (0, 0), (1, 0), (-1, 0), (0, 1), (0, -1),
                                (1, 1), (-1, 1), (1, -1), (-1, -1),
                                (2, 0), (-2, 0), (0, 2), (0, -2),
                            )
                        elif depth < 10.5:
                            offsets = ((0, 0), (1, 0), (0, 1), (-1, 0), (0, -1))
                        else:
                            offsets = ((0, 0), (1, 0), (0, 1))
                        if deferred_rgb_leds is not None:
                            rgb_lit = np.empty((n_lit, 3), dtype=np.uint8)
                            rgb_lit[:, 0] = r_v[lit] >> (2 if is_ghost else 0)
                            rgb_lit[:, 1] = g_v[lit] >> (2 if is_ghost else 0)
                            rgb_lit[:, 2] = b_v[lit] >> (2 if is_ghost else 0)
                            deferred_rgb_leds.append(("lit", lx, ly, rgb_lit, offsets))
                        else:
                            rgba_lit = np.empty((n_lit, 4), dtype=np.uint8)
                            rgba_lit[:, 0] = r_v[lit] >> (2 if is_ghost else 0)
                            rgba_lit[:, 1] = g_v[lit] >> (2 if is_ghost else 0)
                            rgba_lit[:, 2] = b_v[lit] >> (2 if is_ghost else 0)
                            rgba_lit[:, 3] = 90 if is_ghost else 255
                            for dy_o, dx_o in offsets:
                                led_rgba[ly + dy_o, lx + dx_o] = rgba_lit
                else:
                    # Blackout / no active clip -> unlit sockets only
                    if len(vx) > 0:
                        if deferred_rgb_leds is not None:
                            deferred_rgb_leds.append(("unlit", vx, vy))
                        else:
                            led_rgba[vy, vx] = unlit_rgba_val
            elif dev_type == DeviceType.COSTUME:
                # 320-LED Opsi C Volumetric 3D Techwear Dancer standing firmly on stage floor (1.84m human scale)
                z_foot = max(0.0, float(pz) - 0.90)
                c_key = (
                    iw, ih, cam_key,
                    round(float(px), 2), round(float(py), 2), round(float(z_foot), 2), led_pad,
                )
                cached_c = self._costume_proj_cache.get(c_key)
                if cached_c is None:
                    base_pt = np.array([[px, py, z_foot]], dtype=np.float32)
                    bsx, bsy, _ = self._project_3d(base_pt, w, h)
                    fx_b, fy_b = float(bsx[0]), float(bsy[0])

                    verts_w = self._costume_verts_local + np.array([px, py, z_foot], dtype=np.float32)
                    vsx, vsy, vcz = self._project_3d(verts_w, w, h)
                    top_y = float(np.min(vsy)) if len(vsy) > 0 else (center_sy - floor_r)

                    # Sort faces back-to-front by camera depth and precompute 3D directional lighting scalar
                    lx_d, ly_d, lz_d = -0.35, -0.78, 0.52
                    face_entries = []
                    for v_idxs, role, nrm in self._costume_faces:
                        avg_z = float(np.mean(vcz[list(v_idxs)]))
                        ndotl = max(0.0, nrm[0] * lx_d + nrm[1] * ly_d + nrm[2] * lz_d)
                        rim_f = max(0.0, 1.0 - abs(nrm[1])) * 0.25
                        shade = max(0.18, min(1.0, 0.26 + ndotl * 0.66 + rim_f))
                        f_poly = QPolygonF([QPointF(float(vsx[vi]), float(vsy[vi])) for vi in v_idxs])
                        face_entries.append((avg_z, role, shade, f_poly))
                    face_entries.sort(key=lambda it: it[0], reverse=True)

                    led_w = self._costume_led_local + np.array([px, py, z_foot], dtype=np.float32)
                    csx, csy, _ = self._project_3d(led_w, w, h)
                    ix = np.round(csx).astype(np.int32)
                    iy = np.round(csy).astype(np.int32)
                    valid = (ix >= led_pad) & (ix < iw - led_pad) & (iy >= led_pad) & (iy < ih - led_pad)
                    vx, vy = ix[valid], iy[valid]
                    n_c = len(led_w)

                    cached_c = (fx_b, fy_b, top_y, face_entries, valid, vx, vy, n_c)
                    if len(self._costume_proj_cache) > 256:
                        self._costume_proj_cache.clear()
                    self._costume_proj_cache[c_key] = cached_c
                else:
                    fx_b, fy_b, top_y, face_entries, valid, vx, vy, n_c = cached_c

                canopy_top_y[tid] = top_y
                is_lit_c = (avg_col.alpha() > 0 and (avg_col.red() > 4 or avg_col.green() > 4 or avg_col.blue() > 4))

                # Signature Opsi C Neon Cyan Floor Stage Ring + LED floor reflection
                if is_lit_c and w > 420.0 and not is_ghost:
                    p.setPen(Qt.PenStyle.NoPen)
                    p.setBrush(QColor(avg_col.red(), avg_col.green(), avg_col.blue(), 48))
                    p.drawEllipse(QPointF(fx_b, fy_b), floor_r * 0.92, floor_r * 0.36)
                ring_col = QColor("#fbbf24") if is_sel else (QColor(72, 85, 112, 85) if is_ghost else QColor(0, 229, 255, 155))
                p.setBrush(Qt.BrushStyle.NoBrush)
                p.setPen(QPen(ring_col, (2.2 if is_sel else 1.4) * res_scale))
                p.drawEllipse(QPointF(fx_b, fy_b), floor_r * 0.68, floor_r * 0.27)

                # Paint 3D volumetric Techwear Hoodie + Cargo mesh back-to-front with directional lighting
                alpha_mesh = 85 if is_ghost else 248
                tint_r = (avg_col.red() * 0.14) if (is_lit_c and not is_ghost) else 0.0
                tint_g = (avg_col.green() * 0.14) if (is_lit_c and not is_ghost) else 0.0
                tint_b = (avg_col.blue() * 0.14) if (is_lit_c and not is_ghost) else 0.0
                seam_col = QColor(72, 85, 112, 55) if is_ghost else QColor(28, 42, 66, 95)
                seam_pen = QPen(seam_col, 0.7 * res_scale)
                for _fz, role, shade, f_poly in face_entries:
                    if role == "hood_inner":
                        f_col = QColor(4, 6, 12, alpha_mesh)
                    elif role == "visor":
                        f_col = QColor(int(12 + 18 * shade), int(26 + 32 * shade), int(48 + 52 * shade), alpha_mesh)
                    elif role == "boot":
                        f_col = QColor(int(8 + 14 * shade), int(11 + 18 * shade), int(18 + 26 * shade), alpha_mesh)
                    else:
                        f_col = QColor(
                            int(min(255, 11 + 26 * shade + tint_r * shade)),
                            int(min(255, 15 + 34 * shade + tint_g * shade)),
                            int(min(255, 26 + 50 * shade + tint_b * shade)),
                            alpha_mesh,
                        )
                    p.setBrush(f_col)
                    p.setPen(seam_pen if role == "fabric" else Qt.PenStyle.NoPen)
                    p.drawPolygon(f_poly)

                lc = td.get("led_colors")
                if lc is not None and len(lc) == n_c:
                    arr = np.asarray(lc, dtype=np.uint8)
                    av = arr[valid]
                    r_v, g_v, b_v = lut[av[:, 0]], lut[av[:, 1]], lut[av[:, 2]]
                    lit = (r_v > 6) | (g_v > 6) | (b_v > 6)
                    ux, uy = vx[~lit], vy[~lit]
                    if len(ux) > 0:
                        if deferred_rgb_leds is not None:
                            deferred_rgb_leds.append(("unlit", ux, uy))
                        else:
                            led_rgba[uy, ux] = unlit_rgba_val
                    lx, ly = vx[lit], vy[lit]
                    if len(lx) > 0:
                        c_off = ((0, 0), (1, 0), (-1, 0), (0, 1), (0, -1)) if depth < 12.0 else ((0, 0), (1, 0), (0, 1))
                        if deferred_rgb_leds is not None:
                            rgb_c = np.empty((len(lx), 3), dtype=np.uint8)
                            rgb_c[:, 0] = r_v[lit] >> (2 if is_ghost else 0)
                            rgb_c[:, 1] = g_v[lit] >> (2 if is_ghost else 0)
                            rgb_c[:, 2] = b_v[lit] >> (2 if is_ghost else 0)
                            deferred_rgb_leds.append(("lit", lx, ly, rgb_c, c_off))
                        else:
                            rgba_c = np.empty((len(lx), 4), dtype=np.uint8)
                            rgba_c[:, 0] = r_v[lit] >> (2 if is_ghost else 0)
                            rgba_c[:, 1] = g_v[lit] >> (2 if is_ghost else 0)
                            rgba_c[:, 2] = b_v[lit] >> (2 if is_ghost else 0)
                            rgba_c[:, 3] = 90 if is_ghost else 255
                            for dy_o, dx_o in c_off:
                                led_rgba[ly + dy_o, lx + dx_o] = rgba_c
                elif len(vx) > 0:
                    if deferred_rgb_leds is not None:
                        deferred_rgb_leds.append(("unlit", vx, vy))
                    else:
                        led_rgba[vy, vx] = unlit_rgba_val
            else:
                # Floor shadow/reflection glow at (px, py, 0.0)
                base_pt = np.array([[px, py, 0.0]], dtype=np.float32)
                bsx, bsy, _ = self._project_3d(base_pt, w, h)
                fx_b, fy_b = float(bsx[0]), float(bsy[0])
                if avg_col.alpha() > 0 and (avg_col.red() > 4 or avg_col.green() > 4 or avg_col.blue() > 4):
                    glow = QRadialGradient(fx_b, fy_b, floor_r * 1.45)
                    glow.setColorAt(0.0, QColor(avg_col.red(), avg_col.green(), avg_col.blue(), 115))
                    glow.setColorAt(1.0, QColor(avg_col.red(), avg_col.green(), avg_col.blue(), 0))
                    p.setBrush(glow)
                    p.setPen(Qt.PenStyle.NoPen)
                    p.drawEllipse(QPointF(fx_b, fy_b), floor_r * 1.45, floor_r * 0.62)
                if is_sel:
                    p.setBrush(Qt.BrushStyle.NoBrush)
                    p.setPen(QPen(accent_c, 2.2 * res_scale))
                    p.drawEllipse(QPointF(fx_b, fy_b), floor_r * 0.92, floor_r * 0.42)

                # 3D Leviwand 58-LED vertical wand
                wand_pts = np.zeros((58, 3), dtype=np.float32)
                wand_pts[:, 0] = px
                wand_pts[:, 1] = py
                wand_pts[:, 2] = np.linspace(max(0.2, pz - 0.6), pz + 0.6, 58)
                wsx, wsy, _ = self._project_3d(wand_pts, w, h)
                ix = np.round(wsx).astype(np.int32)
                iy = np.round(wsy).astype(np.int32)
                valid = (ix >= 1) & (ix < iw - 1) & (iy >= 1) & (iy < ih - 1)
                lc = td.get("led_colors")
                if lc is not None and len(lc) >= 58:
                    arr = np.asarray(lc[:58], dtype=np.uint8)
                    av = arr[valid]
                    lr, lg, lb = lut[av[:, 0]], lut[av[:, 1]], lut[av[:, 2]]
                else:
                    cnt = int(valid.sum())
                    lr = np.full(cnt, avg_col.red(), dtype=np.uint8)
                    lg = np.full(cnt, avg_col.green(), dtype=np.uint8)
                    lb = np.full(cnt, avg_col.blue(), dtype=np.uint8)
                vx, vy = ix[valid], iy[valid]
                if len(vx) > 0:
                    if deferred_rgb_leds is not None:
                        rgb_w = np.empty((len(vx), 3), dtype=np.uint8)
                        rgb_w[:, 0] = lr
                        rgb_w[:, 1] = lg
                        rgb_w[:, 2] = lb
                        deferred_rgb_leds.append(("lit", vx, vy, rgb_w, ((0, 0), (1, 0), (-1, 0))))
                    else:
                        rgba_w = np.empty((len(vx), 4), dtype=np.uint8)
                        rgba_w[:, 0] = lr
                        rgba_w[:, 1] = lg
                        rgba_w[:, 2] = lb
                        rgba_w[:, 3] = 255
                        for dy_o, dx_o in ((0, 0), (1, 0), (-1, 0)):
                            led_rgba[vy + dy_o, vx + dx_o] = rgba_w

            if in_filter:
                self._screen_hit_boxes[tid] = (center_sx, center_sy, max(24.0, floor_r))

        if deferred_rgb_leds is not None:
            return (draw_list, canopy_top_y)

        # Blit all crisp 3D LEDs in one shot
        qimg = QImage(led_rgba.data, iw, ih, iw * 4, QImage.Format.Format_RGBA8888)
        p.drawImage(0, 0, qimg)

        self._paint_3d_overlays(
            p, w, h,
            draw_list=draw_list,
            canopy_top_y=canopy_top_y,
            export_clean=export_clean,
            override_show_labels=override_show_labels,
            watermark_title=watermark_title,
            timecode_str=timecode_str,
        )
        return (draw_list, canopy_top_y)

    def _paint_3d_overlays(
        self,
        p: QPainter,
        w: float,
        h: float,
        draw_list: list,
        canopy_top_y: Dict[str, float],
        export_clean: bool = False,
        override_show_labels: Optional[bool] = None,
        watermark_title: str = "",
        timecode_str: str = "",
    ):
        res_scale = max(1.0, w / 960.0)

        # Draw color-coded Studio Pro pill badges above each umbrella matching Timeline accent colors!
        do_labels = self.show_labels if override_show_labels is None else bool(override_show_labels)
        if do_labels:
            lbl_font = QFont("Inter", max(8, int(round(8.5 * res_scale))), QFont.Weight.Bold)
            p.setFont(lbl_font)
            fm_lbl = p.fontMetrics()
            for depth, idx_t, tid, td, pos, center_sx, center_sy in draw_list:
                floor_r = max(16.0, (160.0 * res_scale) / max(2.2, depth))
                accent_c = self._TRACK_ACCENTS[idx_t % len(self._TRACK_ACCENTS)]
                is_parent = (not export_clean) and (
                    (tid in self.links_map.values())
                    or (len(self.selected_track_ids) >= 2 and self.selected_track_ids[0] == tid)
                )
                is_child = (not export_clean) and (tid in self.links_map)
                is_sel = (not export_clean) and (tid == self.selected_track_id or tid in self.selected_track_ids)
                raw_name = td.get("name", "")
                name_txt = f"★ {raw_name}" if is_parent else (f"🔗 {raw_name}" if is_child else raw_name)
                tw = fm_lbl.horizontalAdvance(name_txt)
                pill_w = max(54.0 * res_scale, tw + 16.0 * res_scale)
                pill_h = 18.0 * res_scale
                # Anchor cleanly above the true topmost projected pixel of the umbrella canopy with generous spacing!
                top_anchor_y = canopy_top_y.get(tid, center_sy - floor_r)
                pill_y = top_anchor_y - pill_h - 14.0 * res_scale
                pill_r = QRectF(
                    center_sx - pill_w * 0.5,
                    pill_y,
                    pill_w,
                    pill_h,
                )
                if not export_clean and self.is_device_in_active_filter(td.get("device_type", DeviceType.UMBRELLA)):
                    self._label_hit_rects[tid] = pill_r
                pill_border = QColor(255, 215, 64, 240) if is_parent else (QColor(56, 189, 248, 235) if (is_child or is_sel) else QColor(accent_c.red(), accent_c.green(), accent_c.blue(), 200))
                p.setBrush(QColor(22, 18, 8, 235) if is_parent else (QColor(14, 26, 48, 235) if is_sel else QColor(8, 12, 22, 215)))
                p.setPen(QPen(pill_border, (1.8 if (is_parent or is_sel) else 1.15) * res_scale))
                p.drawRoundedRect(pill_r, pill_h * 0.5, pill_h * 0.5)
                p.setPen(QColor(255, 215, 64) if is_parent else accent_c)
                p.drawText(pill_r, Qt.AlignmentFlag.AlignCenter, name_txt)

            # Draw tether lines for ALL active parent -> child links in 3D view
            if not export_clean and self.links_map:
                pos_2d_map = {tid: (csx, csy) for _, _, tid, _, _, csx, csy in draw_list}
                p.setPen(QPen(QColor(255, 215, 64, 165), 1.6, Qt.PenStyle.DashLine))
                for child_tid, parent_tid in self.links_map.items():
                    p_pt = pos_2d_map.get(parent_tid)
                    c_pt = pos_2d_map.get(child_tid)
                    if p_pt and c_pt:
                        p.drawLine(QPointF(p_pt[0], p_pt[1]), QPointF(c_pt[0], c_pt[1]))

        if not export_clean:
            # Draw Smart Magnet 3D Alignment Guide Lines during active device drag!
            if self._snap_guides and self._dragging_device_id is not None:
                d_pos = self.positions_map.get(self._dragging_device_id, (0.0, 0.0, 1.8, 0.0))
                half_w = self.stage_w * 0.5
                half_d = self.stage_d * 0.5
                snap_tags = []
                for axis, val_m, kind in self._snap_guides:
                    col_g = QColor(0, 229, 255, 230) if kind == "center" else QColor(255, 215, 64, 230)
                    p.setPen(QPen(col_g, 1.8, Qt.PenStyle.DashLine))
                    segs_3d = []
                    if axis == "x":
                        segs_3d.append(((val_m, d_pos[1], 0.04), (val_m, d_pos[1], 7.45)))
                        segs_3d.append(((val_m, -half_d, 0.03), (val_m, half_d, 0.03)))
                        snap_tags.append(f"X:{val_m:+.2f}m")
                    elif axis == "z":
                        segs_3d.append(((-half_w, d_pos[1], val_m), (half_w, d_pos[1], val_m)))
                        snap_tags.append(f"Z:{val_m:.2f}m")
                    elif axis == "y":
                        segs_3d.append(((-half_w, val_m, 0.03), (half_w, val_m, 0.03)))
                        segs_3d.append(((-half_w, val_m, d_pos[2]), (half_w, val_m, d_pos[2])))
                        snap_tags.append(f"Y:{val_m:+.2f}m")
                    for p_a, p_b in segs_3d:
                        arr = np.array([p_a, p_b], dtype=np.float32)
                        sx_a, sy_a, cz_a = self._project_3d(arr, w, h)
                        if cz_a[0] > 0.3 and cz_a[1] > 0.3:
                            p.drawLine(QPointF(float(sx_a[0]), float(sy_a[0])), QPointF(float(sx_a[1]), float(sy_a[1])))
                if snap_tags:
                    p.setFont(self._font_hdr)
                    badge_txt = "🧲 SNAP  " + " • ".join(snap_tags)
                    bw_s = float(p.fontMetrics().horizontalAdvance(badge_txt) + 18)
                    hint_y_s = int(getattr(self, "_hud_hint_y", 54))
                    br_s = QRectF(14.0, float(hint_y_s + 8), bw_s, 20.0)
                    p.setBrush(QColor(10, 20, 36, 230))
                    p.setPen(QPen(QColor(0, 229, 255, 205), 1.2))
                    p.drawRoundedRect(br_s, 6.0, 6.0)
                    p.setPen(QColor("#fde047"))
                    p.drawText(br_s, Qt.AlignmentFlag.AlignCenter, badge_txt)

            if getattr(self, "show_hud_hint", True):
                p.setFont(self._font_mono)
                p.setPen(QColor(130, 150, 185))
                drag_hint = "Depth (X/Y)" if self.drag_3d_depth_mode else "Height (X/Z) • Shift+Drag: Depth (Y)"
                mag_hint = " • 🧲 Magnet ON (Alt: Lepas)" if self.magnet_enabled else ""
                hint_y = int(getattr(self, "_hud_hint_y", 54))
                p.drawText(14, hint_y, f"3D STAGE | Drag: {drag_hint}{mag_hint}")
        elif watermark_title or timecode_str:
            # Sleek optional show title + timecode watermark for 1080p client preview export
            wm_pad = int(round(20 * res_scale))
            wm_h = int(round(44 * res_scale))
            wm_w = int(round(360 * res_scale))
            p.setBrush(QColor(10, 14, 24, 185))
            p.setPen(QPen(QColor(0, 229, 255, 140), 1.5))
            p.drawRoundedRect(QRectF(wm_pad, wm_pad, wm_w, wm_h), 8, 8)
            p.setFont(QFont("Inter", max(10, int(round(11 * res_scale))), QFont.Weight.Bold))
            p.setPen(QColor(240, 248, 255))
            p.drawText(QRectF(wm_pad + 14 * res_scale, wm_pad, wm_w * 0.62, wm_h), Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter, watermark_title or "MixTrix 3D Show")
            p.setFont(QFont("JetBrains Mono", max(10, int(round(11 * res_scale))), QFont.Weight.Bold))
            p.setPen(QColor(0, 229, 255))
            p.drawText(QRectF(wm_pad, wm_pad, wm_w - 14 * res_scale, wm_h), Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter, timecode_str)

    @staticmethod
    def _get_avg_led_color(td: Dict[str, Any]) -> QColor:
        lc = td.get("led_colors")
        if lc is not None and len(lc) > 0:
            # Subsample every 8th LED in integer math (~10x faster than full float32 cast over 1,352 LEDs!)
            sub = np.asarray(lc[::8], dtype=np.uint16)
            mx = int(sub.max())
            if mx > 10:
                mr = int(sub[:, 0].mean())
                mg = int(sub[:, 1].mean())
                mb = int(sub[:, 2].mean())
                m_top = max(1, mr, mg, mb)
                boost = min(2.2, 220.0 / float(m_top))
                return QColor(min(255, int(mr * boost)), min(255, int(mg * boost)), min(255, int(mb * boost)))
        return QColor(0, 0, 0, 0)

    def _hit_device(self, pos: QPointF) -> Optional[str]:
        # 1. Check clickable device name pills FIRST (super easy selection when devices overlap/stack!)
        for tid, rect in reversed(list(self._label_hit_rects.items())):
            if rect.adjusted(-2, -2, 2, 2).contains(pos):
                return tid
        # 2. Check 3D / 2D device bodies
        for tid, (sx, sy, rad) in reversed(list(self._screen_hit_boxes.items())):
            if math.hypot(pos.x() - sx, pos.y() - sy) <= rad:
                return tid
        return None

    def get_linked_descendants(self, root_ids: List[str]) -> List[str]:
        """Returns all unique device IDs that should move together with root_ids via active links_map (cycle-safe)."""
        result = []
        seen = set()
        queue = list(root_ids)
        while queue:
            cur = queue.pop(0)
            if cur in seen:
                continue
            seen.add(cur)
            result.append(cur)
            for child_tid, parent_tid in self.links_map.items():
                if parent_tid == cur and child_tid not in seen:
                    queue.append(child_tid)
        return result

    def mousePressEvent(self, event: QMouseEvent):
        pos = event.position()
        self._last_mouse = pos
        self._press_mouse = pos
        self._press_hit_empty = False
        if event.button() == Qt.MouseButton.LeftButton:
            hit = self._hit_device(pos)
            is_ctrl = bool(event.modifiers() & Qt.KeyboardModifier.ControlModifier)
            if hit is not None:
                if is_ctrl:
                    # Flexible Multi-Device Select: Ctrl+Click adds/removes devices; first selected = ★ Leader!
                    if hit in self.selected_track_ids:
                        self.selected_track_ids.remove(hit)
                    else:
                        self.selected_track_ids.append(hit)
                    self.selected_track_id = self.selected_track_ids[0] if self.selected_track_ids else None
                    self.device_selected.emit(self.selected_track_id or "")
                    self.selection_changed.emit(list(self.selected_track_ids))
                    self.update()
                    return
                else:
                    if hit not in self.selected_track_ids or len(self.selected_track_ids) <= 1:
                        self.selected_track_ids = [hit]
                        self.selection_changed.emit(list(self.selected_track_ids))
                    self.selected_track_id = hit
                    self.device_selected.emit(hit)
                    # Allow dragging umbrellas directly in BOTH 2D Stage (X/Y) AND 3D Stage (X/Z stackable!)
                    self._dragging_device_id = hit
                    self._device_drag_emitted = False
                    cur_init = self.positions_map.get(hit, (0.0, 0.0, 1.8, math.pi * 0.5))
                    self._drag_raw_xyz = (float(cur_init[0]), float(cur_init[1]), float(cur_init[2]))
                    self._snap_guides.clear()
                    self.setCursor(Qt.CursorShape.ClosedHandCursor)
                    self.update()
                    return
            self._press_hit_empty = True
            if self.view_mode == "3d" and not self.lock_rotation:
                self._dragging_cam = True
                self.setCursor(Qt.CursorShape.ClosedHandCursor)
            elif self.view_mode == "2d":
                self._panning_2d = True
                self.setCursor(Qt.CursorShape.SizeAllCursor)
        elif event.button() in (Qt.MouseButton.RightButton, Qt.MouseButton.MiddleButton):
            if self.view_mode == "3d":
                self._panning_cam = True
                self.setCursor(Qt.CursorShape.SizeAllCursor)
            else:
                self._panning_2d = True
                self.setCursor(Qt.CursorShape.SizeAllCursor)

    def mouseDoubleClickEvent(self, event: QMouseEvent):
        if self.view_mode == "2d" and self._hit_device(event.position()) is None:
            self.zoom_2d = 1.0
            self.pan_2d_x = 0.0
            self.pan_2d_y = 0.0
            self.update()
            return
        super().mouseDoubleClickEvent(event)

    def _snap_world_xyz(
        self,
        raw_x: float,
        raw_y: float,
        raw_z: float,
        group_ids: List[str],
        active_axes: Tuple[str, ...],
        bypass: bool = False,
    ) -> Tuple[float, float, float]:
        """Smart Magnet Snap to Stage Center, Peer Umbrella Columns/Rows/Heights & Canopy Edge-Touch (1.44m)."""
        self._snap_guides.clear()
        if not self.magnet_enabled or bypass:
            return round(raw_x, 2), round(raw_y, 2), round(raw_z, 2)

        peers = [
            (float(ox), float(oy), float(oz))
            for otid, (ox, oy, oz, _) in self.positions_map.items()
            if otid not in group_ids
        ]
        D_TOUCH = 1.44  # Exact 2 * 0.72m physical umbrella canopy diameter

        sx, sy, sz = raw_x, raw_y, raw_z

        if "x" in active_axes:
            cands_x: List[Tuple[float, float, str]] = [(0.0, 0.16, "center")]
            for px, py, pz in peers:
                cands_x.append((px, 0.15, "peer"))
                if abs(px) >= 0.35:
                    cands_x.append((-px, 0.13, "sym"))
                if abs(raw_y - py) < 0.85 and abs(raw_z - pz) < 0.85:
                    cands_x.append((px + D_TOUCH, 0.14, "touch"))
                    cands_x.append((px - D_TOUCH, 0.14, "touch"))
            best_x = None
            best_dx = 999.0
            for tx, tol, kind in cands_x:
                d = abs(raw_x - tx)
                if d <= tol and d < best_dx:
                    best_dx = d
                    best_x = (tx, kind)
            if best_x is not None:
                sx = round(max(-6.0, min(6.0, best_x[0])), 2)
                self._snap_guides.append(("x", sx, best_x[1]))
            else:
                gx = round(raw_x * 4.0) / 4.0
                sx = round(gx if abs(raw_x - gx) <= 0.04 else raw_x, 2)
        else:
            sx = round(raw_x, 2)

        if "y" in active_axes:
            cands_y: List[Tuple[float, float, str]] = [(0.0, 0.16, "center")]
            for px, py, pz in peers:
                cands_y.append((py, 0.15, "peer"))
                if abs(sx - px) < 0.85 and abs(raw_z - pz) < 0.85:
                    cands_y.append((py + D_TOUCH, 0.14, "touch"))
                    cands_y.append((py - D_TOUCH, 0.14, "touch"))
            best_y = None
            best_dy = 999.0
            for ty, tol, kind in cands_y:
                d = abs(raw_y - ty)
                if d <= tol and d < best_dy:
                    best_dy = d
                    best_y = (ty, kind)
            if best_y is not None:
                sy = round(max(-4.0, min(4.0, best_y[0])), 2)
                self._snap_guides.append(("y", sy, best_y[1]))
            else:
                gy = round(raw_y * 4.0) / 4.0
                sy = round(gy if abs(raw_y - gy) <= 0.04 else raw_y, 2)
        else:
            sy = round(raw_y, 2)

        if "z" in active_axes:
            cands_z: List[Tuple[float, float, str]] = [(1.80, 0.13, "center")]
            for px, py, pz in peers:
                cands_z.append((pz, 0.14, "peer"))
                if abs(sx - px) < 0.85 and abs(sy - py) < 0.85:
                    cands_z.append((pz + D_TOUCH, 0.14, "touch"))
                    cands_z.append((pz - D_TOUCH, 0.14, "touch"))
            best_z = None
            best_dz = 999.0
            for tz, tol, kind in cands_z:
                d = abs(raw_z - tz)
                if d <= tol and d < best_dz:
                    best_dz = d
                    best_z = (tz, kind)
            if best_z is not None:
                sz = round(max(0.2, min(7.5, best_z[0])), 2)
                self._snap_guides.append(("z", sz, best_z[1]))
            else:
                gz = round(raw_z * 10.0) / 10.0
                sz = round(gz if abs(raw_z - gz) <= 0.025 else raw_z, 2)
        else:
            sz = round(raw_z, 2)

        return sx, sy, sz

    def mouseMoveEvent(self, event: QMouseEvent):
        pos = event.position()
        dx = pos.x() - self._last_mouse.x()
        dy = pos.y() - self._last_mouse.y()
        self._last_mouse = pos

        if self._panning_2d and self.view_mode == "2d":
            self.pan_2d_x += dx
            self.pan_2d_y += dy
            self.update()
            return

        if self._dragging_device_id is not None:
            cur = self.positions_map.get(self._dragging_device_id, (0.0, 0.0, 1.8, math.pi * 0.5))
            rx, ry, rz = self._drag_raw_xyz
            w, h = float(self.width()), float(self.height())
            if self.view_mode == "2d":
                x0, y0, sw_px, sd_px = self._get_2d_rect(w, h)
                rx = max(-6.0, min(6.0, ((pos.x() - x0) / max(1.0, sw_px)) * self.stage_w - self.stage_w * 0.5))
                ry = max(-4.0, min(4.0, self.stage_d * 0.5 - ((pos.y() - y0) / max(1.0, sd_px)) * self.stage_d))
                rz = float(cur[2])
                active_axes = ("x", "y")
            else:
                # 3D Direct Drag:
                # - Default: X (left/right) + Z (up/down stacking!)
                # - Shift+Drag OR 'Maju-Mundur (Y)' mode: X (left/right) + Y (front/back depth!)
                focal = max(w * 0.62, min(w, h) * 1.25)
                pt = np.array([[cur[0], cur[1], cur[2]]], dtype=np.float32)
                _, _, cz = self._project_3d(pt, w, h)
                depth = max(1.5, float(cz[0]))
                m_per_px = depth / max(1.0, focal)
                cy_c = math.cos(self.cam_yaw)
                sy_c = math.sin(self.cam_yaw)
                use_depth_y = self.drag_3d_depth_mode or bool(event.modifiers() & Qt.KeyboardModifier.ShiftModifier)
                if use_depth_y:
                    # Drag up = backward (+Y), drag down = forward toward audience (-Y)
                    rx = max(-6.0, min(6.0, rx + dx * m_per_px * cy_c - dy * m_per_px * sy_c))
                    ry = max(-4.0, min(4.0, ry + dx * m_per_px * sy_c - dy * m_per_px * cy_c))
                    rz = float(cur[2])
                    active_axes = ("x", "y")
                else:
                    rx = max(-6.0, min(6.0, rx + dx * m_per_px * cy_c))
                    ry = max(-4.0, min(4.0, ry + dx * m_per_px * sy_c))
                    rz = max(0.2, min(7.5, rz - dy * m_per_px))
                    active_axes = ("x", "z") if abs(sy_c) < 0.25 else ("x", "y", "z")

            self._drag_raw_xyz = (rx, ry, rz)

            # Collect all devices moving together: dragged device (+ multi-selected) + ALL linked children!
            roots = list(self.selected_track_ids) if (len(self.selected_track_ids) >= 2 and self._dragging_device_id in self.selected_track_ids) else [self._dragging_device_id]
            group_ids = self.get_linked_descendants(roots)
            alt_bypass = bool(event.modifiers() & Qt.KeyboardModifier.AltModifier)
            nx_w, ny_w, nz_w = self._snap_world_xyz(rx, ry, rz, group_ids, active_axes, bypass=alt_bypass)

            ddx = nx_w - cur[0]
            ddy = ny_w - cur[1]
            ddz = nz_w - cur[2]
            if abs(ddx) < 1e-5 and abs(ddy) < 1e-5 and abs(ddz) < 1e-5:
                self.update()
                return
            if not getattr(self, "_device_drag_emitted", False):
                self._device_drag_emitted = True
                self.device_drag_started.emit()

            if len(group_ids) >= 2:
                updates = {}
                for gid in group_ids:
                    gcur = self.positions_map.get(gid, (0.0, 0.0, 1.8, cur[3]))
                    if gid == self._dragging_device_id:
                        gx, gy, gz = nx_w, ny_w, nz_w
                    else:
                        gx = max(-6.0, min(6.0, round(gcur[0] + ddx, 2)))
                        gy = max(-4.0, min(4.0, round(gcur[1] + ddy, 2)))
                        gz = max(0.2, min(7.5, round(gcur[2] + ddz, 2)))
                    self.positions_map[gid] = (gx, gy, gz, gcur[3])
                    updates[gid] = (gx, gy, gz)
                self.multi_positions_edited.emit(updates)
            else:
                self.positions_map[self._dragging_device_id] = (nx_w, ny_w, nz_w, cur[3])
                if self.mirror_edit and self.tracks_data:
                    tids = [t.get("track_id") for t in self.tracks_data if t.get("track_id")]
                    if self._dragging_device_id in tids:
                        idx = tids.index(self._dragging_device_id)
                        mirror_idx = (len(tids) - 1) - idx
                        if mirror_idx != idx and 0 <= mirror_idx < len(tids):
                            m_tid = tids[mirror_idx]
                            m_cur = self.positions_map.get(m_tid, (-nx_w, ny_w, nz_w, cur[3]))
                            self.positions_map[m_tid] = (-nx_w, ny_w, nz_w, m_cur[3])
                self.device_position_edited.emit(self._dragging_device_id, nx_w, ny_w, nz_w)
            self.update()
            return

        if self._dragging_cam and self.view_mode == "3d" and not self.lock_rotation:
            self._user_orbited_cam = True
            self.cam_yaw += dx * 0.008
            self.cam_pitch = max(0.06, min(1.48, self.cam_pitch + dy * 0.008))
            self.update()
            return

        if self._panning_cam and self.view_mode == "3d":
            self._user_orbited_cam = True
            self.cam_target[0] -= dx * 0.015
            self.cam_target[2] = max(0.0, min(7.5, self.cam_target[2] + dy * 0.015))
            self.update()
            return

    def mouseReleaseEvent(self, event: QMouseEvent):
        if self._press_hit_empty and event.button() == Qt.MouseButton.LeftButton:
            dist = math.hypot(event.position().x() - self._press_mouse.x(), event.position().y() - self._press_mouse.y())
            if dist <= 4.0 and (self.selected_track_id is not None or self.selected_track_ids):
                self.selected_track_id = None
                self.selected_track_ids.clear()
                self.device_selected.emit("")
                self.selection_changed.emit([])
                self.update()
        was_dev_drag = bool(getattr(self, "_device_drag_emitted", False))
        self._press_hit_empty = False
        self._dragging_cam = False
        self._panning_cam = False
        self._panning_2d = False
        self._dragging_device_id = None
        self._device_drag_emitted = False
        if self._snap_guides:
            self._snap_guides.clear()
            self.update()
        self.setCursor(Qt.CursorShape.ArrowCursor)
        if was_dev_drag:
            self.device_drag_finished.emit()

    def event(self, ev: QEvent) -> bool:
        if ev.type() == QEvent.Type.NativeGesture:
            gtype = ev.gestureType()
            val = float(ev.value())
            if gtype == Qt.NativeGestureType.ZoomNativeGesture:
                if self.view_mode == "3d":
                    factor = max(0.5, min(1.5, 1.0 - val))
                    self.cam_dist = max(3.5, min(22.0, self.cam_dist * factor))
                else:
                    self.zoom_2d = max(0.7, min(3.5, self.zoom_2d * (1.0 + val)))
                self.update()
                ev.accept()
                return True
            elif gtype == Qt.NativeGestureType.RotateNativeGesture and self.view_mode == "3d" and not self.lock_rotation:
                self._user_orbited_cam = True
                self.cam_yaw += math.radians(val)
                self.update()
                ev.accept()
                return True
        return super().event(ev)

    def wheelEvent(self, event: QWheelEvent):
        mods = event.modifiers()
        px_d = event.pixelDelta()
        ang_d = event.angleDelta()
        dev_fn = getattr(event, "device", None)
        dev = dev_fn() if callable(dev_fn) else None
        is_touchpad_dev = bool(dev is not None and dev.type() == QInputDevice.DeviceType.TouchPad)
        now_t = time.perf_counter()

        # Pinch gesture on Windows Precision Touchpad sends Ctrl+Wheel -> ALWAYS Zoom In / Out!
        if mods & Qt.KeyboardModifier.ControlModifier:
            delta = ang_d.y() or px_d.y()
            if delta != 0:
                if self.view_mode == "3d":
                    self.cam_dist = max(3.5, min(22.0, self.cam_dist - delta * 0.006))
                else:
                    factor = 1.12 if delta > 0 else (1.0 / 1.12)
                    self.zoom_2d = max(0.7, min(3.5, self.zoom_2d * factor))
                self.update()
            event.accept()
            return

        # Discrete physical mouse wheel clicks come strictly in ±120 vertical notches with zero pixelDelta / horizontal delta
        is_discrete_mouse_wheel = bool(
            (not is_touchpad_dev)
            and px_d.isNull()
            and ang_d.x() == 0
            and ang_d.y() != 0
            and (abs(ang_d.y()) % 120 == 0)
            and event.phase() == Qt.ScrollPhase.NoScrollPhase
            and event.source() != Qt.MouseEventSource.MouseEventSynthesizedBySystem
            and now_t > getattr(self, "_touchpad_latch_until", 0.0)
        )
        if is_discrete_mouse_wheel:
            delta = ang_d.y()
            if self.view_mode == "3d":
                self.cam_dist = max(3.5, min(22.0, self.cam_dist - delta * 0.006))
            else:
                factor = 1.12 if delta > 0 else (1.0 / 1.12)
                self.zoom_2d = max(0.7, min(3.5, self.zoom_2d * factor))
            self.update()
            event.accept()
            return

        # Laptop Touchpad 2-Finger Swipe (Up/Down/Left/Right/Diagonal) -> Smooth Camera Rotate in 3D!
        self._touchpad_latch_until = now_t + 0.25
        dx_f = float(px_d.x()) if not px_d.isNull() else float(ang_d.x()) * 0.30
        dy_f = float(px_d.y()) if not px_d.isNull() else float(ang_d.y()) * 0.30
        if abs(dx_f) > 0.0 or abs(dy_f) > 0.0:
            if self.view_mode == "3d":
                if not self.lock_rotation:
                    self._user_orbited_cam = True
                    self.cam_yaw -= dx_f * 0.0065
                    self.cam_pitch = max(0.06, min(1.48, self.cam_pitch + dy_f * 0.0065))
                    self.update()
            else:
                self.pan_2d_x += dx_f
                self.pan_2d_y += dy_f
                self.update()
        event.accept()


class AdvanceStagePanel(QWidget):
    """Advance Mode Stage Panel: Switchable 3D/2D + Dropdown '+ Blocking' (18 Presets + Saved Custom Presets) + X/Y/Z/Delay/Transisi + Facing + Labels + Mirror + Flexible Multi-Group Device Link."""
    add_blocking_requested = Signal(str)                             # preset (immediately adds new blocking!)
    save_blocking_preset_requested = Signal()                        # prompt to save current positions as custom preset
    device_xyz_changed = Signal(str, float, float, float, float, str)  # track_id, x, y, z, delay, facing
    multi_device_xyz_changed = Signal(dict)                          # {track_id: (x, y, z, facing)}
    device_drag_started = Signal()
    device_drag_finished = Signal()
    links_changed = Signal(dict)                                     # {child_tid: parent_tid} for active blocking
    all_facing_changed = Signal(str)                                 # "up" or "front"
    transition_dur_changed = Signal(float)                           # per-block transition duration (s)
    export_3d_video_requested = Signal()                             # Export 3D simulation MP4
    center_rig_requested = Signal()                                  # Center active Stage Blocking rig around X=0, Y=0
    group_filter_changed = Signal(str)                               # "all" | "umbrella" | "costume"

    def __init__(self, parent=None):
        super().__init__(parent)
        self._blocking_signals = False
        self._current_facing: str = "front"
        lay = QVBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(4)

        btn_qss = """
            QPushButton {
                background-color: rgba(16, 22, 38, 220); color: #b8c7e0;
                border: 1px solid #22304d; border-radius: 6px;
                padding: 2px 5px; font-size: 9.5px; font-weight: 600;
            }
            QPushButton:hover { border-color: #00e5ff; color: #ffffff; background-color: rgba(24, 38, 66, 230); }
            QPushButton:checked {
                background: qlineargradient(x1:0, y1:0, x2:1, y2:0, stop:0 #00b8ff, stop:1 #7c4dff);
                color: #ffffff; border-color: #38f6ff;
            }
        """

        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(0)

        # Full-bleed 3D / 2D Canvas fills 100% of AdvanceStagePanel
        self.stage_canvas = Stage3DCanvas(self)
        self.stage_canvas.device_selected.connect(self._on_canvas_device_selected)
        self.stage_canvas.selection_changed.connect(self._on_canvas_selection_changed)
        self.stage_canvas.device_position_edited.connect(self._on_canvas_pos_edited)
        self.stage_canvas.multi_positions_edited.connect(self._on_canvas_multi_pos_edited)
        self.stage_canvas.device_drag_started.connect(self.device_drag_started.emit)
        self.stage_canvas.device_drag_finished.connect(self.device_drag_finished.emit)
        lay.addWidget(self.stage_canvas, 1)

        # Floating Top-Right Glass HUD Bar (3D/2D + Camera + Toggles + Tilt + Blocking + Export 3D)
        self.hud_frame = QFrame(self)
        self.hud_frame.setObjectName("stageHudBar")
        self.hud_frame.setStyleSheet("""
            QFrame#stageHudBar {
                background-color: rgba(10, 15, 28, 222);
                border: 1px solid rgba(48, 72, 118, 0.78);
                border-radius: 10px;
            }
        """)
        top = QHBoxLayout(self.hud_frame)
        top.setContentsMargins(5, 3, 5, 3)
        top.setSpacing(2)

        def _mk_sep():
            sep = QFrame(self.hud_frame)
            sep.setFixedSize(1, 16)
            sep.setStyleSheet("background-color: rgba(125, 155, 205, 0.38); border: none;")
            return sep

        self.btn_3d = QPushButton("3D", self.hud_frame)
        self.btn_3d.setCheckable(True)
        self.btn_3d.setChecked(True)
        self.btn_3d.setToolTip("3D Stage Perspective View")
        self.btn_3d.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btn_3d.setStyleSheet(btn_qss)
        self.btn_3d.clicked.connect(lambda: self.set_viewport_mode("3d"))
        top.addWidget(self.btn_3d)

        self.btn_2d = QPushButton("2D", self.hud_frame)
        self.btn_2d.setCheckable(True)
        self.btn_2d.setToolTip("2D Floor Plan Stage View")
        self.btn_2d.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btn_2d.setStyleSheet(btn_qss)
        self.btn_2d.clicked.connect(lambda: self.set_viewport_mode("2d"))
        top.addWidget(self.btn_2d)

        top.addWidget(_mk_sep())

        self.btn_grp_all = QPushButton("All", self.hud_frame)
        self.btn_grp_all.setCheckable(True)
        self.btn_grp_all.setChecked(True)
        self.btn_grp_all.setToolTip("Edit & tampilkan semua device di panggung")
        self.btn_grp_all.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btn_grp_all.setStyleSheet(btn_qss)
        self.btn_grp_all.clicked.connect(lambda: self.set_group_filter("all", emit_signal=True))
        top.addWidget(self.btn_grp_all)

        self.btn_grp_dropdown = QPushButton("Grup", self.hud_frame)
        self.btn_grp_dropdown.setCheckable(True)
        self.btn_grp_dropdown.setChecked(False)
        self.btn_grp_dropdown.setToolTip("Pilih fokus grup spesifik (Payung / Kostum) — device lain jadi bayangan")
        self.btn_grp_dropdown.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btn_grp_dropdown.setStyleSheet(btn_qss + """
            QPushButton { padding-right: 12px; }
            QPushButton::menu-indicator { subcontrol-origin: padding; subcontrol-position: right center; right: 3px; width: 6px; }
        """)
        self.menu_grp_filter = QMenu(self.btn_grp_dropdown)
        self.act_grp_umb = self.menu_grp_filter.addAction("Payung LED")
        self.act_grp_umb.setCheckable(True)
        self.act_grp_umb.triggered.connect(lambda: self.set_group_filter("umbrella", emit_signal=True))
        self.act_grp_cost = self.menu_grp_filter.addAction("Kostum LED")
        self.act_grp_cost.setCheckable(True)
        self.act_grp_cost.triggered.connect(lambda: self.set_group_filter("costume", emit_signal=True))
        self.btn_grp_dropdown.setMenu(self.menu_grp_filter)
        top.addWidget(self.btn_grp_dropdown)

        top.addWidget(_mk_sep())

        self.btn_auto_center = QPushButton("⌖ Kamera", self.hud_frame)
        self.btn_auto_center.setToolTip("Preset Kamera (Front / Top) & Auto Center Stage Rig")
        self.btn_auto_center.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btn_auto_center.setStyleSheet(btn_qss + """
            QPushButton { padding-right: 12px; }
            QPushButton::menu-indicator { subcontrol-origin: padding; subcontrol-position: right center; right: 3px; width: 6px; }
        """)
        menu_ac = QMenu(self.btn_auto_center)
        act_cam_front = menu_ac.addAction("Front View")
        act_cam_front.triggered.connect(lambda: self._on_cam_preset("front"))
        act_cam_top = menu_ac.addAction("Top View")
        act_cam_top.triggered.connect(lambda: self._on_cam_preset("top3d"))
        menu_ac.addSeparator()
        act_focus_cam = menu_ac.addAction("🎥 Focus 3D Camera")
        act_focus_cam.triggered.connect(lambda: (setattr(self.stage_canvas, "_user_orbited_cam", False), self.stage_canvas.auto_frame_front_stack()))
        act_center_rig = menu_ac.addAction("⌖ Center Stage Rig (X=0, Y=0)")
        act_center_rig.triggered.connect(self.center_rig_requested.emit)
        act_reset_cam = menu_ac.addAction("↺ Reset Front View")
        act_reset_cam.triggered.connect(lambda: self.stage_canvas.set_camera_preset("front"))
        self.btn_auto_center.setMenu(menu_ac)
        top.addWidget(self.btn_auto_center)

        top.addWidget(_mk_sep())

        # Hidden compatibility proxies so external state sync (main_window.py / i18n.py) continues seamlessly
        self.btn_labels = QPushButton("Labels", self)
        self.btn_labels.setCheckable(True)
        self.btn_labels.setChecked(True)
        self.btn_labels.setVisible(False)
        self.btn_labels.toggled.connect(self._on_labels_toggled)

        self.btn_mirror = QPushButton("Mirror", self)
        self.btn_mirror.setCheckable(True)
        self.btn_mirror.setChecked(False)
        self.btn_mirror.setVisible(False)
        self.btn_mirror.toggled.connect(self._on_mirror_toggled)

        self.btn_magnet = QPushButton("Magnet", self)
        self.btn_magnet.setCheckable(True)
        self.btn_magnet.setChecked(True)
        self.btn_magnet.setVisible(False)
        self.btn_magnet.toggled.connect(self._on_magnet_toggled)

        self.btn_lock_rot = QPushButton("Lock", self)
        self.btn_lock_rot.setCheckable(True)
        self.btn_lock_rot.setChecked(False)
        self.btn_lock_rot.setVisible(False)
        self.btn_lock_rot.toggled.connect(self._on_lock_rot_toggled)

        self.btn_depth_drag = QPushButton("Depth", self)
        self.btn_depth_drag.setCheckable(True)
        self.btn_depth_drag.setChecked(False)
        self.btn_depth_drag.setVisible(False)
        self.btn_depth_drag.toggled.connect(self._on_depth_drag_toggled)

        self.btn_face_up = QPushButton("Up", self)
        self.btn_face_up.setCheckable(True)
        self.btn_face_up.setChecked(False)
        self.btn_face_up.setVisible(False)
        self.btn_face_up.clicked.connect(lambda: self._on_facing_clicked("up"))

        self.btn_face_front = QPushButton("Frt", self)
        self.btn_face_front.setCheckable(True)
        self.btn_face_front.setChecked(True)
        self.btn_face_front.setVisible(False)
        self.btn_face_front.clicked.connect(lambda: self._on_facing_clicked("front"))

        self.btn_stage_opts = QPushButton("⚙ Opsi", self.hud_frame)
        self.btn_stage_opts.setToolTip("Opsi Stage: Labels, Magnet Snap, Mirror, Lock Kamera, Drag Depth (X/Y), & Tilt Payung")
        self.btn_stage_opts.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btn_stage_opts.setStyleSheet(btn_qss + """
            QPushButton { padding-right: 12px; }
            QPushButton::menu-indicator { subcontrol-origin: padding; subcontrol-position: right center; right: 3px; width: 6px; }
        """)
        self.menu_stage_opts = QMenu(self.btn_stage_opts)
        self.act_opt_labels = self.menu_stage_opts.addAction("Labels")
        self.act_opt_labels.setCheckable(True)
        self.act_opt_labels.setChecked(True)
        self.act_opt_labels.toggled.connect(self.btn_labels.setChecked)

        self.act_opt_magnet = self.menu_stage_opts.addAction("Magnet Snap")
        self.act_opt_magnet.setCheckable(True)
        self.act_opt_magnet.setChecked(True)
        self.act_opt_magnet.toggled.connect(self.btn_magnet.setChecked)

        self.act_opt_mirror = self.menu_stage_opts.addAction("Mirror Edit (X → -X)")
        self.act_opt_mirror.setCheckable(True)
        self.act_opt_mirror.setChecked(False)
        self.act_opt_mirror.toggled.connect(self.btn_mirror.setChecked)

        self.act_opt_lock = self.menu_stage_opts.addAction("Lock Camera")
        self.act_opt_lock.setCheckable(True)
        self.act_opt_lock.setChecked(False)
        self.act_opt_lock.toggled.connect(self.btn_lock_rot.setChecked)

        self.act_opt_depth = self.menu_stage_opts.addAction("Drag Depth (X/Y)")
        self.act_opt_depth.setCheckable(True)
        self.act_opt_depth.setChecked(False)
        self.act_opt_depth.toggled.connect(self.btn_depth_drag.setChecked)

        self.menu_stage_opts.addSeparator()
        self.act_opt_tilt_front = self.menu_stage_opts.addAction("Tilt: Facing Front (90°)")
        self.act_opt_tilt_front.setCheckable(True)
        self.act_opt_tilt_front.setChecked(True)
        self.act_opt_tilt_front.triggered.connect(lambda: self._on_facing_clicked("front"))

        self.act_opt_tilt_up = self.menu_stage_opts.addAction("Tilt: Facing Up (0°)")
        self.act_opt_tilt_up.setCheckable(True)
        self.act_opt_tilt_up.setChecked(False)
        self.act_opt_tilt_up.triggered.connect(lambda: self._on_facing_clicked("up"))

        self.menu_stage_opts.aboutToShow.connect(self._sync_stage_opts_menu)
        self.btn_stage_opts.setMenu(self.menu_stage_opts)
        top.addWidget(self.btn_stage_opts)

        top.addWidget(_mk_sep())

        # Compact Dropdown Button: '+ Blocking' (18 Presets)
        self.btn_add_blocking = QPushButton("+ Blocking", self.hud_frame)
        self.btn_add_blocking.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btn_add_blocking.setStyleSheet("""
            QPushButton {
                background: qlineargradient(x1:0, y1:0, x2:1, y2:0, stop:0 #5b3fd6, stop:1 #9b30ff);
                color: #ffffff; border: 1px solid #ffd740; border-radius: 5px;
                padding: 3px 14px 3px 7px; font-size: 10px; font-weight: bold;
            }
            QPushButton::menu-indicator {
                subcontrol-origin: padding; subcontrol-position: right center; right: 4px; width: 7px;
            }
            QPushButton:hover { border-color: #ffffff; }
        """)
        self.menu_presets = QMenu(self)
        self.menu_presets.aboutToShow.connect(self._rebuild_blocking_presets_menu)
        self._rebuild_blocking_presets_menu()
        self.btn_add_blocking.setMenu(self.menu_presets)
        top.addWidget(self.btn_add_blocking)

        self.btn_export_3d = QPushButton("Export 3D", self.hud_frame)
        self.btn_export_3d.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btn_export_3d.setToolTip("Export 1080p Full HD 3D Stage Simulation Video (.mp4 + Audio)")
        self.btn_export_3d.setStyleSheet(btn_qss)
        self.btn_export_3d.clicked.connect(self.export_3d_video_requested.emit)
        top.addWidget(self.btn_export_3d)

        self.hud_frame.adjustSize()
        self.hud_frame.raise_()

        # Floating Bottom-Center Glass Coordinate Pill (Selected Device X / Y / Z / Delay / Transisi)
        self.xyz_bar = QFrame(self)
        self.xyz_bar.setObjectName("stageCoordPill")
        self.xyz_bar.setStyleSheet("""
            QFrame#stageCoordPill {
                background-color: rgba(10, 15, 28, 226);
                border: 1px solid rgba(56, 84, 134, 0.85);
                border-radius: 13px;
            }
            QFrame#stageCoordPill QLabel { color: #8da4be; font-size: 10px; font-weight: 600; border: none; background: transparent; }
            QFrame#stageCoordPill QDoubleSpinBox {
                background-color: rgba(6, 10, 20, 210);
                border: 1px solid #243556;
                border-radius: 5px;
                padding: 2px 4px;
                font-size: 10px;
                color: #e6f0ff;
            }
            QFrame#stageCoordPill QDoubleSpinBox:focus { border-color: #00e5ff; }
        """)
        xl = QHBoxLayout(self.xyz_bar)
        xl.setContentsMargins(12, 4, 12, 4)
        xl.setSpacing(5)

        from ..core.i18n import tr as _tr
        self.lbl_sel_dev = QLabel(_tr("Pilih Device di panggung", "Select a device on stage"), self.xyz_bar)
        self.lbl_sel_dev.setStyleSheet("color: #00e5ff; font-weight: 700; font-size: 10px; border: none;")
        xl.addWidget(self.lbl_sel_dev)

        def _mk_spin(lo, hi, step, val, suffix="m"):
            sp = QDoubleSpinBox(self.xyz_bar)
            sp.setRange(lo, hi)
            sp.setSingleStep(step)
            sp.setDecimals(2)
            sp.setValue(val)
            sp.setSuffix(suffix)
            sp.setFixedWidth(74)
            sp.valueChanged.connect(self._emit_xyz_change)
            return sp

        xl.addWidget(QLabel("X:"))
        self.spin_x = _mk_spin(-6.0, 6.0, 0.2, 0.0)
        xl.addWidget(self.spin_x)

        xl.addWidget(QLabel("Y:"))
        self.spin_y = _mk_spin(-4.0, 4.0, 0.2, 0.0)
        xl.addWidget(self.spin_y)

        xl.addWidget(QLabel("Z:"))
        self.spin_z = _mk_spin(0.0, 7.5, 0.1, 1.8)
        xl.addWidget(self.spin_z)

        xl.addWidget(QLabel("Delay:"))
        self.spin_delay = _mk_spin(0.0, 5.0, 0.1, 0.0, "s")
        xl.addWidget(self.spin_delay)

        self.lbl_trans = QLabel("Trans:", self.xyz_bar)
        self.lbl_trans.setVisible(False)
        xl.addWidget(self.lbl_trans)
        self.spin_trans = QDoubleSpinBox(self.xyz_bar)
        self.spin_trans.setRange(0.2, 5.0)
        self.spin_trans.setSingleStep(0.2)
        self.spin_trans.setDecimals(2)
        self.spin_trans.setValue(2.0)
        self.spin_trans.setSuffix("s")
        self.spin_trans.setFixedWidth(68)
        self.spin_trans.setToolTip("Durasi transisi diatur dari jarak garis kuning putus-putus antar box blocking")
        self.spin_trans.valueChanged.connect(self._emit_trans_change)
        self.spin_trans.setVisible(False)
        xl.addWidget(self.spin_trans)

        self.xyz_bar.adjustSize()
        self.xyz_bar.raise_()

        # Floating Flexible Multi-Group Device Link Pill (auto-appears when 2+ devices selected OR selected device is linked)
        self.squad_bar = QFrame(self)
        self.squad_bar.setObjectName("squadSnapPill")
        self.squad_bar.setStyleSheet("""
            QFrame#squadSnapPill {
                background-color: rgba(14, 18, 34, 236);
                border: 1.5px solid rgba(255, 215, 64, 0.78);
                border-radius: 12px;
            }
            QFrame#squadSnapPill QLabel { color: #ffd740; font-size: 10px; font-weight: 700; border: none; background: transparent; }
            QFrame#squadSnapPill QPushButton {
                background-color: rgba(24, 34, 58, 230); color: #e2eeff;
                border: 1px solid #354c7a; border-radius: 6px;
                padding: 2px 9px; font-size: 10px; font-weight: 700;
            }
            QFrame#squadSnapPill QPushButton:hover { border-color: #ffd740; color: #ffffff; }
            QFrame#squadSnapPill QPushButton#btnLinkPrimary {
                background: qlineargradient(x1:0, y1:0, x2:1, y2:0, stop:0 #f59e0b, stop:1 #ec4899);
                color: #ffffff; border-color: #fde047;
            }
        """)
        sql = QHBoxLayout(self.squad_bar)
        sql.setContentsMargins(10, 3, 8, 3)
        sql.setSpacing(6)

        self.lbl_squad_info = QLabel("★ Parent: -", self.squad_bar)
        sql.addWidget(self.lbl_squad_info)

        from .vector_icons import make_ui_icon
        self.btn_link_devices = QPushButton("Link", self.squad_bar)
        self.btn_link_devices.setIcon(make_ui_icon("link", 14))
        self.btn_link_devices.setObjectName("btnLinkPrimary")
        self.btn_link_devices.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btn_link_devices.setToolTip("Hubungkan device lain ke Parent pada blocking ini (bisa banyak grup link terpisah!)")
        self.btn_link_devices.clicked.connect(self._on_link_selected_clicked)
        sql.addWidget(self.btn_link_devices)

        self.btn_unlink_devices = QPushButton("Unlink", self.squad_bar)
        self.btn_unlink_devices.setIcon(make_ui_icon("unlink", 14))
        self.btn_unlink_devices.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btn_unlink_devices.setToolTip("Lepas link untuk device yang dipilih pada blocking ini saja (misal saat payung diletakkan di lantai)")
        self.btn_unlink_devices.clicked.connect(self._on_unlink_selected_clicked)
        sql.addWidget(self.btn_unlink_devices)

        self.squad_bar.setVisible(False)
        self.squad_bar.adjustSize()
        self.squad_bar.raise_()

    def _reposition_overlays(self):
        w, h = max(1, self.width()), max(1, self.height())
        in_fullscreen = bool(getattr(self, "_in_fullscreen_show_mode", False))
        if hasattr(self, "hud_frame"):
            if not in_fullscreen and self.hud_frame.isHidden():
                self.hud_frame.setVisible(True)
            self.hud_frame.adjustSize()
            hw = min(self.hud_frame.sizeHint().width(), max(200, w - 16))
            hh = self.hud_frame.sizeHint().height()
            self.hud_frame.resize(hw, hh)
            # Keep hud_frame clear of parent seg_pill ([Standard | Advance 3D | ✦ Canvas]); drop to row 2 only on tight widths
            par = self.parentWidget()
            while par is not None and not hasattr(par, "seg_pill"):
                par = par.parentWidget()
            if par is not None and hasattr(par, "seg_pill"):
                par.seg_pill.adjustSize()
                left_clear = par.seg_pill.x() + par.seg_pill.width() + 10
            else:
                left_clear = 260
            if w - hw - 8 >= left_clear:
                hx, hy = w - hw - 8, 8
            else:
                hx, hy = max(8, w - hw - 8), 44
            self.hud_frame.move(max(8, hx), hy)
            self.hud_frame.raise_()
            self.stage_canvas._hud_hint_y = 82 if hy > 20 else 54
        if hasattr(self, "xyz_bar"):
            if not in_fullscreen and self.xyz_bar.isHidden():
                self.xyz_bar.setVisible(True)
            self.xyz_bar.adjustSize()
            bw = min(self.xyz_bar.sizeHint().width(), max(280, w - 16))
            bh = self.xyz_bar.sizeHint().height()
            self.xyz_bar.resize(bw, bh)
            self.xyz_bar.move(max(8, (w - bw) // 2), max(46, h - bh - 10))
            self.xyz_bar.raise_()
        if hasattr(self, "squad_bar") and self.squad_bar.isVisible() and not in_fullscreen:
            self.squad_bar.adjustSize()
            sw = min(self.squad_bar.sizeHint().width(), max(260, w - 16))
            sh = self.squad_bar.sizeHint().height()
            self.squad_bar.resize(sw, sh)
            xyz_top = self.xyz_bar.y() if hasattr(self, "xyz_bar") else (h - 44)
            self.squad_bar.move(max(8, (w - sw) // 2), max(46, xyz_top - sh - 6))
            self.squad_bar.raise_()

    def showEvent(self, event):
        super().showEvent(event)
        self._reposition_overlays()
        QTimer.singleShot(0, self._reposition_overlays)
        QTimer.singleShot(40, self._reposition_overlays)

    def resizeEvent(self, event):
        super().resizeEvent(event)
        self._reposition_overlays()

    def set_viewport_mode(self, mode: str):
        self.btn_3d.setChecked(mode == "3d")
        self.btn_2d.setChecked(mode == "2d")
        self.stage_canvas.set_view_mode(mode)

    def set_group_filter(self, group_key: str, emit_signal: bool = False):
        gf = str(group_key or "all").lower()
        if gf not in ("all", "umbrella", "costume"):
            gf = "all"
        if hasattr(self, "btn_grp_all"):
            self.btn_grp_all.setChecked(gf == "all")
        if hasattr(self, "btn_grp_dropdown"):
            self.btn_grp_dropdown.setChecked(gf != "all")
            self.btn_grp_dropdown.setText("Payung" if gf == "umbrella" else ("Kostum" if gf == "costume" else "Grup"))
        if hasattr(self, "act_grp_umb"):
            self.act_grp_umb.setChecked(gf == "umbrella")
        if hasattr(self, "act_grp_cost"):
            self.act_grp_cost.setChecked(gf == "costume")
        self.stage_canvas.set_group_filter(gf)
        QTimer.singleShot(0, self._reposition_overlays)
        if emit_signal:
            self.group_filter_changed.emit(gf)

    def _rebuild_blocking_presets_menu(self):
        populate_blocking_presets_menu(
            self.menu_presets,
            self,
            on_apply_key=self.add_blocking_requested.emit,
            on_save_clicked=self.save_blocking_preset_requested.emit,
            on_delete_id=CustomBlockingPresetManager.delete_preset,
        )

    def _on_cam_preset(self, preset: str):
        self.btn_3d.setChecked(True)
        self.btn_2d.setChecked(False)
        self.stage_canvas.set_camera_preset(preset)

    def _on_labels_toggled(self, checked: bool):
        self.stage_canvas.show_labels = bool(checked)
        self.stage_canvas.update()

    def _on_mirror_toggled(self, checked: bool):
        self.stage_canvas.mirror_edit = bool(checked)

    def _on_magnet_toggled(self, checked: bool):
        self.stage_canvas.magnet_enabled = bool(checked)
        self.stage_canvas._snap_guides.clear()
        self.stage_canvas.update()

    def _on_lock_rot_toggled(self, checked: bool):
        self.stage_canvas.lock_rotation = bool(checked)

    def _on_depth_drag_toggled(self, checked: bool):
        self.stage_canvas.drag_3d_depth_mode = bool(checked)
        self.stage_canvas.update()

    def _sync_stage_opts_menu(self):
        pairs = (
            ("act_opt_labels", self.btn_labels.isChecked()),
            ("act_opt_magnet", self.btn_magnet.isChecked()),
            ("act_opt_mirror", self.btn_mirror.isChecked()),
            ("act_opt_lock", self.btn_lock_rot.isChecked()),
            ("act_opt_depth", self.btn_depth_drag.isChecked()),
            ("act_opt_tilt_front", self.btn_face_front.isChecked()),
            ("act_opt_tilt_up", self.btn_face_up.isChecked()),
        )
        for attr, val in pairs:
            act = getattr(self, attr, None)
            if act is not None:
                act.blockSignals(True)
                act.setChecked(bool(val))
                act.blockSignals(False)

    def _emit_trans_change(self, val: float):
        if self._blocking_signals:
            return
        self.transition_dur_changed.emit(float(val))

    def set_transition_dur_value(self, dur: float):
        self._blocking_signals = True
        self.spin_trans.setValue(max(0.2, min(5.0, float(dur))))
        self._blocking_signals = False

    def _on_facing_clicked(self, facing: str):
        self._current_facing = "front" if facing == "front" else "up"
        self.btn_face_up.setChecked(self._current_facing == "up")
        self.btn_face_front.setChecked(self._current_facing == "front")
        self.all_facing_changed.emit(self._current_facing)

    def set_selected_device_values(self, track_name: str, x: float, y: float, z: float, delay: float = 0.0, facing: str = "front"):
        self._blocking_signals = True
        self._current_facing = "front" if str(facing).lower() == "front" else "up"
        self.btn_face_up.setChecked(self._current_facing == "up")
        self.btn_face_front.setChecked(self._current_facing == "front")
        self.lbl_sel_dev.setText(f"● {track_name}")
        self.spin_x.setValue(x)
        self.spin_y.setValue(y)
        self.spin_z.setValue(z)
        self.spin_delay.setValue(delay)
        self._blocking_signals = False

    def _on_canvas_device_selected(self, track_id: str):
        if not track_id:
            from ..core.i18n import tr as _tr
            self.lbl_sel_dev.setText(_tr("Tidak ada device dipilih", "No device selected"))
            return
        pos = self.stage_canvas.positions_map.get(track_id, (0.0, 0.0, 1.8, 0.0))
        fac = "front" if pos[3] > 0.7 else "up"
        name = next((t.get("name", track_id) for t in self.stage_canvas.tracks_data if t.get("track_id") == track_id), track_id)
        self.set_selected_device_values(name, pos[0], pos[1], pos[2], self.spin_delay.value(), fac)

    def _on_canvas_pos_edited(self, track_id: str, x: float, y: float, z: float):
        name = next((t.get("name", track_id) for t in self.stage_canvas.tracks_data if t.get("track_id") == track_id), track_id)
        self.set_selected_device_values(name, x, y, z, self.spin_delay.value(), self._current_facing)
        self.device_xyz_changed.emit(track_id, x, y, z, self.spin_delay.value(), self._current_facing)

    def _on_canvas_selection_changed(self, sel_ids: list):
        self._refresh_squad_bar()

    def _track_name(self, tid: str) -> str:
        return next((t.get("name", tid) for t in self.stage_canvas.tracks_data if t.get("track_id") == tid), tid)

    def _refresh_squad_bar(self):
        sc = self.stage_canvas
        sel = list(sc.selected_track_ids)
        if not sel and sc.selected_track_id:
            sel = [sc.selected_track_id]

        # Check if any selected device is involved in a link (either as child or as parent)
        any_linked = any((tid in sc.links_map or tid in sc.links_map.values()) for tid in sel)
        can_link = len(sel) >= 2
        show_bar = can_link or any_linked

        if hasattr(self, "squad_bar"):
            self.squad_bar.setVisible(show_bar)
            if show_bar:
                if can_link:
                    p_name = self._track_name(sel[0])
                    from ..core.i18n import tr as _tr
                    self.lbl_squad_info.setText(f"Parent: {p_name}  (+{len(sel) - 1})")
                    self.btn_link_devices.setText(_tr(f"Link ke {p_name}", f"Link to {p_name}"))
                    self.btn_link_devices.setVisible(True)
                else:
                    tid0 = sel[0]
                    t0_name = self._track_name(tid0)
                    if tid0 in sc.links_map:
                        p_name = self._track_name(sc.links_map[tid0])
                        self.lbl_squad_info.setText(f"{t0_name} → {p_name}")
                    else:
                        kids = [k for k, v in sc.links_map.items() if v == tid0]
                        from ..core.i18n import tr as _tr
                        self.lbl_squad_info.setText(_tr(f"{t0_name} ({len(kids)} terhubung)", f"{t0_name} ({len(kids)} linked)"))
                    self.btn_link_devices.setVisible(False)
                self.btn_unlink_devices.setVisible(any_linked)
                self._reposition_overlays()

    def _on_link_selected_clicked(self):
        """Links all selected child devices (index 1..) to selected_track_ids[0] as ★ Parent in the active blocking."""
        sc = self.stage_canvas
        sel = list(sc.selected_track_ids)
        if len(sel) < 2:
            return
        parent_tid = sel[0]
        new_links = dict(sc.links_map)
        for child_tid in sel[1:]:
            if child_tid == parent_tid:
                continue
            # Prevent cycle: if parent_tid is currently a descendant of child_tid, clear that old link first
            if parent_tid in sc.get_linked_descendants([child_tid]):
                new_links.pop(parent_tid, None)
            new_links[child_tid] = parent_tid
        sc.links_map = new_links
        self.links_changed.emit(dict(new_links))
        self._refresh_squad_bar()
        sc.update()

    def _on_unlink_selected_clicked(self):
        """Unlinks ONLY the selected device(s) in the active blocking (other link groups stay intact!)."""
        sc = self.stage_canvas
        sel = list(sc.selected_track_ids) or ([sc.selected_track_id] if sc.selected_track_id else [])
        if not sel:
            return
        new_links = dict(sc.links_map)
        for tid in sel:
            if tid in new_links:
                new_links.pop(tid, None)
            else:
                # If user selected a Parent with no parent of its own, unlink its direct children
                for k in [c for c, p in list(new_links.items()) if p == tid]:
                    new_links.pop(k, None)
        sc.links_map = new_links
        self.links_changed.emit(dict(new_links))
        self._refresh_squad_bar()
        sc.update()

    def _on_canvas_multi_pos_edited(self, updates_xyz: dict):
        if not updates_xyz:
            return
        sc = self.stage_canvas
        lead_tid = sc.selected_track_id or next(iter(updates_xyz.keys()))
        if lead_tid in updates_xyz:
            lx, ly, lz = updates_xyz[lead_tid]
            name = self._track_name(lead_tid)
            self.set_selected_device_values(f"★ {name} (+{len(updates_xyz)-1})", lx, ly, lz, self.spin_delay.value(), self._current_facing)
        payload = {}
        for tid, (x, y, z) in updates_xyz.items():
            cur = sc.positions_map.get(tid, (x, y, z, math.pi * 0.5))
            fac = "front" if cur[3] > 0.7 else "up"
            payload[tid] = (x, y, z, fac)
        self.multi_device_xyz_changed.emit(payload)

    def _emit_xyz_change(self):
        if self._blocking_signals:
            return
        sc = self.stage_canvas
        tid = sc.selected_track_id
        if not tid:
            return
        nx, ny, nz = self.spin_x.value(), self.spin_y.value(), self.spin_z.value()
        roots = list(sc.selected_track_ids) if (len(sc.selected_track_ids) >= 2 and tid in sc.selected_track_ids) else [tid]
        group = sc.get_linked_descendants(roots)
        if len(group) >= 2:
            old = sc.positions_map.get(tid, (nx, ny, nz, math.pi * 0.5))
            ddx, ddy, ddz = nx - old[0], ny - old[1], nz - old[2]
            payload = {}
            for gid in group:
                gcur = sc.positions_map.get(gid, (nx, ny, nz, math.pi * 0.5))
                if gid == tid:
                    gx, gy, gz = nx, ny, nz
                else:
                    gx = max(-6.0, min(6.0, round(gcur[0] + ddx, 2)))
                    gy = max(-4.0, min(4.0, round(gcur[1] + ddy, 2)))
                    gz = max(0.2, min(7.5, round(gcur[2] + ddz, 2)))
                sc.positions_map[gid] = (gx, gy, gz, gcur[3])
                payload[gid] = (gx, gy, gz, self._current_facing)
            self.multi_device_xyz_changed.emit(payload)
            sc.update()
        else:
            self.device_xyz_changed.emit(
                tid, nx, ny, nz, self.spin_delay.value(), self._current_facing
            )
