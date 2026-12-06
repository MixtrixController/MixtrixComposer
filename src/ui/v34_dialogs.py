"""
MixTrix Composer v3.4 Studio Pro Feature Dialogs:
- TextLogoGeneratorDialog: create animated Banner Text, Stage Countdown (3-2-1-GO!), or PNG Logo clips
- CustomPresetPickerDialog: apply or delete saved Custom Preset Combos
- ShowMode3DFullscreenDialog: luxury F11 Fullscreen 3D Stage presentation mode for clients
- CanvasMappingDialog (Owner-Exclusive): split 1 video/image/animation across all devices as 1 giant LED screen
"""

import os
import time
import copy
import math
import cv2
import numpy as np
from typing import Optional, List, Dict, Any, Tuple

from PySide6.QtWidgets import (
    QDialog, QVBoxLayout, QHBoxLayout, QGridLayout, QLabel, QPushButton,
    QLineEdit, QComboBox, QDoubleSpinBox, QSpinBox, QListWidget, QListWidgetItem,
    QFrame, QFileDialog, QMessageBox, QColorDialog, QWidget, QSlider, QCheckBox,
    QStackedWidget, QScrollArea, QToolButton, QInputDialog, QApplication,
    QAbstractSpinBox, QTextEdit, QMenu
)
from PySide6.QtCore import Qt, QTimer, QRect, QRectF, QPointF, QPoint, QSize, QEvent, QEventLoop, QObject, Signal
from PySide6.QtGui import (
    QColor, QKeySequence, QShortcut, QPainter, QPen, QFont, QFontMetrics,
    QImage, QPixmap, QPainterPath, QLinearGradient, QPolygonF
)

from ..core.project import TrisukaProject, TrackModel, TimelineClipModel, CustomPresetManager
from ..core.pro_license import is_owner_pro_enabled
from ..core.frame_processor import FrameProcessor


CANVAS_R_PHYS: float = 0.53
CANVAS_FLOOR_LINE_NY: float = 0.985
COSTUME_MAPPER_HW_MULT: float = 0.92   # 0.98m width vs 1.06m umbrella -> ~0.92x rad_px
COSTUME_MAPPER_HH_MULT: float = 1.72   # 1.84m human height vs 1.06m umbrella -> ~1.72x rad_px (taller than Payung!)


_V34_MODAL_QSS = """
QDialog { background-color: #090d16; color: #e6edf7; font-family: 'Inter', 'Segoe UI', sans-serif; }
QLabel { color: #c7d7ec; }
QLineEdit, QComboBox, QSpinBox, QDoubleSpinBox, QListWidget {
    background-color: #0e1526; color: #ffffff; border: 1px solid #253657;
    border-radius: 6px; padding: 5px 8px; font-size: 11.5px;
}
QPushButton {
    background-color: #141e34; color: #d8e6f8; border: 1px solid #283c60;
    border-radius: 7px; padding: 7px 14px; font-weight: 600; font-size: 11.5px;
}
QPushButton:hover { border-color: #00e5ff; color: #ffffff; background-color: #1b2946; }
QPushButton#primaryCta {
    background: qlineargradient(x1:0, y1:0, x2:1, y2:0, stop:0 #00c4e8, stop:0.55 #7c4dff, stop:1 #e040fb);
    color: #ffffff; border: 1px solid #38bdf8; font-weight: 700;
}
"""


class TextLogoGeneratorDialog(QDialog):
    """Creates Countdown (3-2-1-GO!), Animated Stage Text, or PNG Logo clip directly onto timeline."""

    def __init__(self, start_time: float = 0.0, parent=None):
        super().__init__(parent)
        self.start_time = max(0.0, float(start_time))
        self.created_clip: Optional[TimelineClipModel] = None
        self.c1 = (0, 229, 255)
        self.c2 = (213, 0, 249)
        self.logo_path = ""

        self.setWindowTitle("Generator Teks / Countdown / Logo")
        self.setFixedSize(460, 320)
        self.setStyleSheet(_V34_MODAL_QSS)

        lay = QVBoxLayout(self)
        lay.setContentsMargins(18, 16, 18, 16)
        lay.setSpacing(10)

        hdr = QLabel("✦ Generator Teks, Countdown & Logo Panggung")
        hdr.setStyleSheet("color: #38bdf8; font-size: 13.5px; font-weight: 700;")
        lay.addWidget(hdr)

        grid = QGridLayout()
        grid.setHorizontalSpacing(10)
        grid.setVerticalSpacing(9)

        grid.addWidget(QLabel("Jenis Konten:"), 0, 0)
        self.combo_kind = QComboBox()
        self.combo_kind.addItem("Countdown Panggung (3 - 2 - 1 - GO!)", "countdown")
        self.combo_kind.addItem("Teks Animasi (Nama Brand / Show)", "banner_text")
        self.combo_kind.addItem("Logo PNG Transparan (Spin / Pulse)", "logo_png")
        self.combo_kind.currentIndexChanged.connect(self._on_kind_changed)
        grid.addWidget(self.combo_kind, 0, 1)

        self.lbl_text = QLabel("Mulai Hitung:")
        grid.addWidget(self.lbl_text, 1, 0)
        self.edit_text = QLineEdit("MixTrix")
        self.edit_text.setVisible(False)
        self.spin_count = QSpinBox()
        self.spin_count.setRange(2, 10)
        self.spin_count.setValue(3)
        self.btn_pick_logo = QPushButton("Pilih File Logo PNG...")
        self.btn_pick_logo.setVisible(False)
        self.btn_pick_logo.clicked.connect(self._pick_logo)

        val_box = QHBoxLayout()
        val_box.addWidget(self.spin_count)
        val_box.addWidget(self.edit_text)
        val_box.addWidget(self.btn_pick_logo)
        grid.addLayout(val_box, 1, 1)

        grid.addWidget(QLabel("Gaya Animasi:"), 2, 0)
        self.combo_anim = QComboBox()
        self.combo_anim.addItem("Pulse (Berdenyut Neon)", "pulse")
        self.combo_anim.addItem("Spin (Berputar 360°)", "spin")
        self.combo_anim.addItem("Scroll (Berjalan)", "scroll")
        grid.addWidget(self.combo_anim, 2, 1)

        grid.addWidget(QLabel("Durasi Klip:"), 3, 0)
        self.spin_dur = QDoubleSpinBox()
        self.spin_dur.setRange(0.5, 60.0)
        self.spin_dur.setValue(4.0)
        self.spin_dur.setSuffix(" dtk")
        grid.addWidget(self.spin_dur, 3, 1)

        grid.addWidget(QLabel("Warna Utama / Aksen:"), 4, 0)
        col_row = QHBoxLayout()
        self.btn_c1 = QPushButton("Warna Utama")
        self.btn_c1.clicked.connect(lambda: self._pick_color(1))
        self.btn_c2 = QPushButton("Warna Ring")
        self.btn_c2.clicked.connect(lambda: self._pick_color(2))
        col_row.addWidget(self.btn_c1)
        col_row.addWidget(self.btn_c2)
        grid.addLayout(col_row, 4, 1)
        self._refresh_color_btns()

        grid.setColumnStretch(1, 1)
        lay.addLayout(grid)
        lay.addStretch()

        btns = QHBoxLayout()
        btns.addStretch()
        btn_ok = QPushButton("✦ Masukkan ke Timeline")
        btn_ok.setObjectName("primaryCta")
        btn_ok.clicked.connect(self._create)
        btn_cancel = QPushButton("Batal")
        btn_cancel.clicked.connect(self.reject)
        btns.addWidget(btn_ok)
        btns.addWidget(btn_cancel)
        lay.addLayout(btns)

    def _on_kind_changed(self):
        k = self.combo_kind.currentData()
        self.spin_count.setVisible(k == "countdown")
        self.edit_text.setVisible(k == "banner_text")
        self.btn_pick_logo.setVisible(k == "logo_png")
        if k == "countdown":
            self.lbl_text.setText("Mulai Hitung:")
        elif k == "banner_text":
            self.lbl_text.setText("Teks Tampil:")
        else:
            self.lbl_text.setText("File Logo:")

    def _pick_logo(self):
        from ..core.path_utils import get_last_dialog_dir, remember_dialog_dir
        p, _ = QFileDialog.getOpenFileName(self, "Pilih Logo PNG / Gambar", get_last_dialog_dir("image"), "Images (*.png *.jpg *.jpeg *.webp)")
        if p:
            remember_dialog_dir(p, "image")
            self.logo_path = p
            self.btn_pick_logo.setText(os.path.basename(p))

    def _pick_color(self, which: int):
        init = QColor(*(self.c1 if which == 1 else self.c2))
        col = QColorDialog.getColor(init, self, "Pilih Warna")
        if col.isValid():
            rgb = (col.red(), col.green(), col.blue())
            if which == 1:
                self.c1 = rgb
            else:
                self.c2 = rgb
            self._refresh_color_btns()

    def _refresh_color_btns(self):
        self.btn_c1.setStyleSheet(f"background-color: rgb{self.c1}; color: #000000; font-weight: 700; border-radius: 6px; padding: 6px;")
        self.btn_c2.setStyleSheet(f"background-color: rgb{self.c2}; color: #ffffff; font-weight: 700; border-radius: 6px; padding: 6px;")

    def _create(self):
        k = self.combo_kind.currentData()
        dur = float(self.spin_dur.value())
        if k == "countdown":
            n = int(self.spin_count.value())
            c = TimelineClipModel(
                title=f"Countdown {n}..1",
                asset_type="procedural",
                asset_path="proc://countdown",
                start_time=self.start_time,
                duration=dur,
            )
            c.text_size = n
            c.color1 = self.c1
            c.color2 = self.c2
            self.created_clip = c
        elif k == "banner_text":
            txt = (self.edit_text.text() or "MixTrix").strip()
            c = TimelineClipModel(
                title=f"Text: {txt}",
                asset_type="procedural",
                asset_path="proc://banner_text",
                start_time=self.start_time,
                duration=dur,
            )
            c.text_content = txt
            c.text_anim_mode = self.combo_anim.currentData()
            c.color1 = self.c1
            c.color2 = self.c2
            self.created_clip = c
        else:
            if not self.logo_path or not os.path.exists(self.logo_path):
                QMessageBox.warning(self, "Pilih Logo", "Pilih file logo PNG/gambar terlebih dahulu.")
                return
            c = TimelineClipModel(
                title=f"Logo: {os.path.basename(self.logo_path)}",
                asset_type="image",
                asset_path=self.logo_path,
                start_time=self.start_time,
                duration=dur,
            )
            anim_map = {"pulse": "pulse", "spin": "spin_cw", "scroll": "slide_lr"}
            c.image_anim_effect = anim_map.get(self.combo_anim.currentData(), "pulse")
            self.created_clip = c
        self.accept()


class CustomPresetPickerDialog(QDialog):
    """Lets the user insert, apply to selected clips, or delete their saved Custom Preset Combos."""

    def __init__(self, has_selected_clips: bool = False, parent=None):
        super().__init__(parent)
        self.selected_preset: Optional[Dict[str, Any]] = None
        self.apply_mode: str = "insert"  # "insert" or "apply"
        self.presets_changed: bool = False
        self.setWindowTitle("Preset Combo Studio")
        self.setFixedSize(520, 360)
        self.setStyleSheet(_V34_MODAL_QSS)

        lay = QVBoxLayout(self)
        lay.setContentsMargins(16, 14, 16, 14)
        lay.setSpacing(10)

        hdr = QLabel("✦ Preset Combo — Resep Efek, Warna & Animasi Favorit")
        hdr.setStyleSheet("color: #38bdf8; font-size: 13px; font-weight: 700;")
        lay.addWidget(hdr)

        self.list_w = QListWidget()
        self.list_w.itemDoubleClicked.connect(lambda _it: self._accept_selected("insert"))
        lay.addWidget(self.list_w, 1)

        self._reload()

        row = QHBoxLayout()
        btn_del = QPushButton("Hapus")
        btn_del.clicked.connect(self._delete_selected)
        row.addWidget(btn_del)
        row.addStretch()

        self.btn_apply_fx = QPushButton("✦ Terapkan ke Klip Terpilih")
        self.btn_apply_fx.setEnabled(bool(has_selected_clips))
        self.btn_apply_fx.setToolTip("Tempel semua efek, warna, strobe, reactive & animasi preset ini ke klip yang sedang dipilih di timeline")
        self.btn_apply_fx.clicked.connect(lambda: self._accept_selected("apply"))
        row.addWidget(self.btn_apply_fx)

        btn_ok = QPushButton("+ Masukkan Klip")
        btn_ok.setObjectName("primaryCta")
        btn_ok.clicked.connect(lambda: self._accept_selected("insert"))
        btn_close = QPushButton("Tutup")
        btn_close.clicked.connect(self.reject)
        row.addWidget(btn_ok)
        row.addWidget(btn_close)
        lay.addLayout(row)

    def _reload(self):
        self.list_w.clear()
        for p in CustomPresetManager.list_presets():
            adj = p.get("adjustments", {})
            tags = []
            c_cnt = int(p.get("clip_count", len(p.get("clips", [])) if isinstance(p.get("clips"), list) else 1))
            if c_cnt > 1:
                tspan = int(p.get("track_span", 1))
                tdur = float(p.get("total_duration", 0.0))
                tags.append(f"{c_cnt} klip • {tspan} device • {tdur:.1f}s")
            if adj.get("image_anim_effect") and adj.get("image_anim_effect") != "none":
                tags.append(str(adj.get("image_anim_effect")))
            if adj.get("strobe_enabled"):
                tags.append(f"Strobe {adj.get('strobe_hz', 8)}Hz")
            if adj.get("audio_reactive"):
                tags.append("Reactive")
            if adj.get("auto_fade_enabled"):
                tags.append("AutoFade")
            if adj.get("reverse"):
                tags.append("Reverse")
            sub = f"  [{', '.join(tags)}]" if tags else ""
            it = QListWidgetItem(f"★ {p.get('preset_name', p.get('title', 'Preset'))}{sub}")
            it.setData(Qt.ItemDataRole.UserRole, p)
            self.list_w.addItem(it)
        if self.list_w.count() > 0:
            self.list_w.setCurrentRow(0)

    def _delete_selected(self):
        it = self.list_w.currentItem()
        if it:
            p = it.data(Qt.ItemDataRole.UserRole)
            CustomPresetManager.delete_preset(p.get("preset_name", ""))
            self.presets_changed = True
            self._reload()

    def _accept_selected(self, mode: str = "insert"):
        it = self.list_w.currentItem()
        if not it:
            QMessageBox.information(self, "Belum Ada Preset", "Klik kanan klip di timeline → '★ Simpan ke Preset Saya' terlebih dahulu.")
            return
        self.selected_preset = it.data(Qt.ItemDataRole.UserRole)
        self.apply_mode = mode
        self.accept()


class _CanvasMapPreviewWidget(QWidget):
    """
    Interactive live WYSIWYG preview for Multi-Device Canvas Mapping:
    - Displays real 1,352 physical LED dots inside each circular umbrella so text/logo readability is 100% accurate
    - Supports real-time MP4 / GIF playback (25 FPS), Scale X / Scale Y, and dragging individual umbrellas
    """

    _ACCENTS = (
        QColor(0, 229, 255),
        QColor(179, 136, 255),
        QColor(0, 230, 118),
        QColor(255, 215, 64),
        QColor(255, 64, 129),
    )

    # Precomputed normalized polar LED coordinates (1,352 physical umbrella LEDs & 320 physical costume LEDs)
    _LED_UX: Optional[np.ndarray] = None
    _LED_UY: Optional[np.ndarray] = None
    _LED_V1_UX: Optional[np.ndarray] = None
    _LED_V1_UY: Optional[np.ndarray] = None
    _LED_V1_ACTIVE: Optional[np.ndarray] = None
    _COSTUME_UX: Optional[np.ndarray] = None
    _COSTUME_UY: Optional[np.ndarray] = None
    _COSTUME_POLY: Optional[List[Tuple[float, float]]] = None
    _LW_UY: np.ndarray = np.linspace(-0.92, 0.92, 58, dtype=np.float32)

    @classmethod
    def _ensure_led_coords(cls):
        if cls._LED_UX is not None and cls._LED_V1_UX is not None and cls._COSTUME_UX is not None:
            return
        # Exact 1:1 physical LED coordinates identical to Standard LED Simulator!
        from ..core.device_config import UmbrellaDeviceConfig, UmbrellaV1DeviceConfig, CostumeDeviceConfig
        if cls._LED_UX is None:
            pos = np.asarray(UmbrellaDeviceConfig.get_led_positions(), dtype=np.float32)
            cls._LED_UX = np.ascontiguousarray(pos[:, 0] * 0.88, dtype=np.float32)
            # Invert normalized_y (+Y up in DeviceConfig -> +Y down in Qt screen coords) so Row 0 (bottom rim) stays at bottom of circle!
            cls._LED_UY = np.ascontiguousarray(-pos[:, 1] * 0.88, dtype=np.float32)
        if cls._LED_V1_UX is None:
            pos1 = np.asarray(UmbrellaV1DeviceConfig.get_led_positions(), dtype=np.float32)
            cls._LED_V1_UX = np.ascontiguousarray(pos1[:, 0] * 0.88, dtype=np.float32)
            cls._LED_V1_UY = np.ascontiguousarray(-pos1[:, 1] * 0.88, dtype=np.float32)
            cls._LED_V1_ACTIVE = np.ascontiguousarray(~UmbrellaV1DeviceConfig.get_dead_mask(), dtype=bool)
        if cls._COSTUME_UX is None:
            cpos = np.asarray(CostumeDeviceConfig.get_led_positions(), dtype=np.float32)
            cls._COSTUME_UX = np.ascontiguousarray((cpos[:, 0] / 0.80) * 0.94, dtype=np.float32)
            cls._COSTUME_UY = np.ascontiguousarray(-cpos[:, 1] * 0.96, dtype=np.float32)
            cls._COSTUME_POLY = [(nx / 0.80, -ny) for nx, ny in CostumeDeviceConfig.get_silhouette_polygon()]

    def __init__(self, track_names: List[str], parent=None, track_types: Optional[List[str]] = None):
        super().__init__(parent)
        self._ensure_led_coords()
        self.track_names = list(track_names or ["Payung 1"])
        self.track_types: List[str] = list(track_types or ["umbrella"] * len(self.track_names))
        self.setMinimumSize(460, 260)
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        self.setMouseTracking(True)
        self.raw_rgb: Optional[np.ndarray] = None
        self.preview_pixmap: Optional[QPixmap] = None
        self.norm_positions: List[Tuple[float, float]] = []  # [(cx, cy) in 0..1]
        self.base_norm_radius: float = 0.14  # True physical radius in canvas units
        self.radius_mult: float = 1.0        # User fine-tune multiplier (0.5..2.0)
        self.scale_x: float = 1.0
        self.scale_y: float = 1.0
        self.offset_x: float = 0.0           # Horizontal media shift (-0.5..+0.5)
        self.offset_y: float = 0.0           # Vertical media shift (-0.5..+0.5)
        self.bg_peek_opacity: float = 0.24   # Background video peek opacity (0.0..0.60)
        self.mirror_h: bool = False          # Left-Right horizontal symmetry mirror
        self.rotation_deg: float = 0.0       # -180..+180 deg material rotation
        self.active_devices: List[bool] = [True] * len(self.track_names)
        self._drag_idx: int = -1
        self.can_drag_devices: bool = True
        self.magnet_enabled: bool = True
        self.show_grid: bool = True
        self.floor_line_norm_y: float = 0.985  # Visual cyan floor boundary at bottom edge of preview
        self.floor_norm_y: float = 0.90  # Enforced stage floor center limit (ny <= floor_norm_y)
        self.fixed_aspect: Optional[float] = None  # When set (e.g. 604/324), locks mapper canvas_rect 1:1 with eval_dynamic_canvas_crop_at
        self.external_led_colors: Optional[List[Optional[np.ndarray]]] = None  # Shared 1:1 LED arrays from MainWindow
        self._last_input_rgb_ref: Optional[np.ndarray] = None
        self._snap_guides: List[Tuple[str, float, str]] = []  # [("x"|"y", px_coord, kind)]
        self._panning_media: bool = False
        self._pan_last_pt = QPointF()
        self._pan_start_pt = QPointF()
        self._pan_start_ox: float = 0.0
        self._pan_start_oy: float = 0.0
        self._resizing_media_corner: Optional[str] = None
        self._hovered_media_corner: Optional[str] = None
        self._rotating_media: bool = False
        self._hovered_rot_handle: bool = False
        self._rot_start_angle_rad: float = 0.0
        self._rot_start_deg: float = 0.0
        self.rig_locked: bool = False
        self.view_zoom: float = 1.0
        self.view_pan_x: float = 0.0
        self.view_pan_y: float = 0.0
        self._panning_viewport: bool = False
        self._vp_pan_last_pt = QPointF()
        self._space_held: bool = False
        self._resize_start_dist: float = 1.0
        self._resize_start_dx: float = 1.0
        self._resize_start_dy: float = 1.0
        self._resize_start_sx: float = 1.0
        self._resize_start_sy: float = 1.0
        self._mouse_hud_pos: Optional[QPointF] = None
        self._hud_pill_text: str = ""
        self.blocking_badge: Tuple[str, str] = ("", "")  # ("unlocked"|"locked", text)
        self.on_positions_dragged = None                  # Optional callback(List[(nx, ny)], dragged_idx)
        self.on_media_pan_zoom = None                     # Optional callback(dx_pct, dy_pct, dscale_pct, drad_pct)
        self.on_media_scale_set = None                    # Optional callback(sx_pct, sy_pct) for drift-free corner scaling
        self.on_media_offset_set = None                   # Optional callback(ox_pct, oy_pct) for magnetic pan snapping
        self.on_media_rotation_set = None                 # Optional callback(rot_deg: int) for live visual rotation handle
        self.on_view_zoom_changed = None                  # Optional callback(zoom_pct: int) for viewport zoom slider sync
        self.on_drag_started = None                       # Optional callback() emitted once per drag gesture
        self.ghost_regions: List[Dict[str, Any]] = []     # Dimmed other-group Canvas zones for Click-to-Switch
        self._ghost_priority_hits: List[Tuple[QRectF, str]] = []
        self.on_ghost_group_clicked = None                # Callback(group_key: str)
        self._drag_undo_pushed: bool = False
        self._led_buf: Optional[np.ndarray] = None
        self._xform_cache_key: Optional[tuple] = None
        self._xform_cache_rgb: Optional[np.ndarray] = None
        self._lock_flash_active: bool = False
        self._build_demo_frame()

    def _get_transformed_rgb(self) -> Optional[np.ndarray]:
        """Applies Canvas Pro Mirror Symmetry & Rotation with zero-cost memoization when static."""
        if self.raw_rgb is None or self.raw_rgb.size == 0:
            return None
        ckey = (id(self.raw_rgb), bool(self.mirror_h), round(float(self.rotation_deg), 1))
        if self._xform_cache_key == ckey and self._xform_cache_rgb is not None:
            return self._xform_cache_rgb
        out = self.raw_rgb
        if self.mirror_h and out.shape[1] >= 2:
            out = out.copy()
            w_m = out.shape[1]
            mid_x = w_m // 2
            out[:, mid_x:] = out[:, :w_m - mid_x][:, ::-1]
        if abs(self.rotation_deg) > 0.1:
            h_m, w_m = out.shape[:2]
            M_rot = cv2.getRotationMatrix2D((w_m * 0.5, h_m * 0.5), -float(self.rotation_deg), 1.0)
            out = cv2.warpAffine(out, M_rot, (w_m, h_m), flags=cv2.INTER_LINEAR, borderMode=cv2.BORDER_CONSTANT, borderValue=(0, 0, 0))
            res = out if out.flags.c_contiguous else np.ascontiguousarray(out, dtype=np.uint8)
        elif self.mirror_h:
            res = out if out.flags.c_contiguous else np.ascontiguousarray(out, dtype=np.uint8)
        else:
            res = out
        self._xform_cache_key = ckey
        self._xform_cache_rgb = res
        return res

    def _set_rgb_frame(self, rgb: np.ndarray, is_bgr: bool = False):
        if rgb is None or rgb.size == 0:
            return
        if not is_bgr and rgb is self._last_input_rgb_ref and self.raw_rgb is not None:
            return
        self._last_input_rgb_ref = rgb if not is_bgr else None
        h, w = rgb.shape[:2]
        max_dim = max(h, w)
        if max_dim >= 640:
            # Single-pass stride decimation + channel flip (~0.04ms for 1080p/4K, zero extra resize!)
            step = max(2, (max_dim + 383) // 384)
            rgb = rgb[::step, ::step, ::-1] if is_bgr else rgb[::step, ::step]
            is_bgr = False
        elif max_dim > 384:
            sc = 384.0 / float(max_dim)
            rgb = cv2.resize(rgb, (max(8, int(w * sc)), max(8, int(h * sc))), interpolation=cv2.INTER_AREA)
        if is_bgr:
            rgb = cv2.cvtColor(rgb, cv2.COLOR_BGR2RGB)
        if rgb.dtype == np.uint8 and rgb.flags.c_contiguous:
            self.raw_rgb = rgb
        else:
            self.raw_rgb = np.ascontiguousarray(rgb, dtype=np.uint8)
        self._xform_cache_key = None
        self.update()

    def _build_demo_frame(self):
        w, h = 480, 240
        yy, xx = np.mgrid[0:h, 0:w].astype(np.float32)
        hue = ((xx / w) * 179.0).astype(np.uint8)
        sat = np.full((h, w), 220, dtype=np.uint8)
        val = (140 + 115 * np.sin((yy / h) * math.pi)).clip(0, 255).astype(np.uint8)
        hsv = np.stack([hue, sat, val], axis=-1)
        rgb = cv2.cvtColor(hsv, cv2.COLOR_HSV2RGB)
        cv2.putText(rgb, "MixTrix", (68, 148), cv2.FONT_HERSHEY_DUPLEX, 2.5, (255, 255, 255), 6, cv2.LINE_AA)
        self._set_rgb_frame(rgb)

    def set_layout_preset(self, mode: str, project: TrisukaProject, at_time: float):
        n = max(1, len(self.track_names))
        pts: List[Tuple[float, float]] = []

        if mode == "stage_blocking" and project.tracks:
            # Unified 3D Perspective Stage Camera Projection anchored at Stage Center (X=0.0m, Z=1.80m, Y=0.0m) -> 1:1 with Preview 3D!
            from ..core.blocking import StageBlockingEngine
            tids = [t.id for t in project.tracks]
            pos_map = StageBlockingEngine.sample_positions_at(
                getattr(project, "blocking_formations", []), tids, at_time
            )
            raw_xyz = [pos_map.get(tid, (float(i) * 1.6, 0.0, 1.8, math.pi * 0.5)) for i, tid in enumerate(tids)]
            xs = [v[0] for v in raw_xyz]
            vs = [-(v[2] + v[1] * 0.55) for v in raw_xyz]
            vv_0 = -1.80
            R_PHYS = 0.72
            max_dx = max([abs(x) for x in xs] or [0.0])
            max_dv = max([abs(v - vv_0) for v in vs] or [0.0])
            phys_w = max(9.2, 2.0 * max_dx + 2.0 * R_PHYS + 0.50)
            phys_h = max(4.8, 2.0 * max_dv + 2.0 * R_PHYS + 0.55)

            cr = self._canvas_rect()
            cw_eff = max(320.0, float(cr.width()))
            ch_eff = max(200.0, float(cr.height()))
            ppm = min((cw_eff * 0.90) / phys_w, (ch_eff * 0.84) / phys_h)
            for idx in range(n):
                nx = 0.50 + (xs[idx] * ppm) / cw_eff
                ny = 0.50 + ((vs[idx] - vv_0) * ppm) / ch_eff
                pts.append((max(0.04, min(0.96, nx)), max(0.06, min(0.94, ny))))

            rad_px_phys = R_PHYS * ppm
            self.base_norm_radius = max(0.06, min(0.38, rad_px_phys / max(1.0, min(cw_eff, ch_eff))))
            self.norm_positions = pts
            self.update()
            return
        elif mode == "grid2" and n >= 2:
            cols = (n + 1) // 2
            for i in range(n):
                r = 0 if i < cols else 1
                c_i = i if i < cols else (i - cols)
                c_cnt = cols if r == 0 else max(1, n - cols)
                nx = (c_i + 0.5) / float(c_cnt)
                ny = 0.30 if r == 0 else 0.72
                pts.append((0.08 + nx * 0.84, ny))
        elif mode == "v_shape":
            for i in range(n):
                u = (i / float(max(1, n - 1))) if n > 1 else 0.5
                nx = 0.12 + u * 0.76
                ny = 0.76 - abs(u - 0.5) * 1.04
                pts.append((nx, max(0.18, min(0.82, ny))))
        elif mode == "v_inv":
            for i in range(n):
                u = (i / float(max(1, n - 1))) if n > 1 else 0.5
                nx = 0.12 + u * 0.76
                ny = 0.24 + abs(u - 0.5) * 1.04
                pts.append((nx, max(0.18, min(0.82, ny))))
        elif mode == "arc":
            for i in range(n):
                u = (i / float(max(1, n - 1))) if n > 1 else 0.5
                ang = math.pi * (0.15 + 0.70 * u)
                nx = 0.5 - 0.40 * math.cos(ang)
                ny = 0.75 - 0.48 * math.sin(ang)
                pts.append((nx, ny))
        elif mode == "circle":
            for i in range(n):
                ang = (2.0 * math.pi * i) / float(n) - math.pi * 0.5
                nx = 0.5 + 0.32 * math.cos(ang)
                ny = 0.5 + 0.32 * math.sin(ang)
                pts.append((nx, ny))
        elif mode == "diagonal":
            for i in range(n):
                u = (i / float(max(1, n - 1))) if n > 1 else 0.5
                pts.append((0.14 + u * 0.72, 0.78 - u * 0.56))
        else:
            for i in range(n):
                nx = (i + 0.5) / float(n)
                pts.append((0.04 + nx * 0.92, 0.50))

        self.base_norm_radius = max(0.08, min(0.22, 0.42 / max(1.8, math.sqrt(float(n)))))
        self.norm_positions = pts
        self.update()

    def _effective_rad_px(self, cr: QRectF, apply_view_zoom: bool = True) -> float:
        z = max(0.5, min(4.0, float(getattr(self, "view_zoom", 1.0)))) if apply_view_zoom else 1.0
        min_r = (8.0 if self.fixed_aspect else 16.0) * z
        return max(min_r, min(cr.width(), cr.height()) * self.base_norm_radius * self.radius_mult)

    def _base_canvas_rect(self) -> QRectF:
        avail_w = max(10.0, float(self.width()) - 16.0)
        avail_h = max(10.0, float(self.height()) - 16.0)
        if self.fixed_aspect and self.fixed_aspect > 0.1:
            if avail_w / avail_h > self.fixed_aspect:
                cw = avail_h * self.fixed_aspect
                ch = avail_h
            else:
                cw = avail_w
                ch = avail_w / self.fixed_aspect
            return QRectF((float(self.width()) - cw) * 0.5, (float(self.height()) - ch) * 0.5, cw, ch)
        return QRectF(8.0, 8.0, avail_w, avail_h)

    def _clamp_view_pan(self, bcr: Optional[QRectF] = None):
        if bcr is None:
            bcr = self._base_canvas_rect()
        z = max(0.5, min(4.0, float(getattr(self, "view_zoom", 1.0))))
        max_px = max(24.0, bcr.width() * max(0.25, (z - 0.5) * 0.65))
        max_py = max(20.0, bcr.height() * max(0.25, (z - 0.5) * 0.65))
        self.view_pan_x = max(-max_px, min(max_px, float(self.view_pan_x)))
        self.view_pan_y = max(-max_py, min(max_py, float(self.view_pan_y)))

    def set_view_zoom(self, zoom_factor: float, anchor_pt: Optional[QPointF] = None, emit_cb: bool = True):
        bcr = self._base_canvas_rect()
        old_z = max(0.5, min(4.0, float(getattr(self, "view_zoom", 1.0))))
        new_z = max(0.5, min(4.0, float(zoom_factor)))
        if anchor_pt is not None and abs(new_z - old_z) > 1e-4:
            old_cx = bcr.center().x() + self.view_pan_x
            old_cy = bcr.center().y() + self.view_pan_y
            rel_x = (anchor_pt.x() - old_cx) / old_z
            rel_y = (anchor_pt.y() - old_cy) / old_z
            new_cx = anchor_pt.x() - rel_x * new_z
            new_cy = anchor_pt.y() - rel_y * new_z
            self.view_pan_x = new_cx - bcr.center().x()
            self.view_pan_y = new_cy - bcr.center().y()
        self.view_zoom = new_z
        if abs(new_z - 1.0) < 0.015 and anchor_pt is None:
            self.view_zoom = 1.0
        self._clamp_view_pan(bcr)
        self._ov_cache_key = None
        self._led_coord_cache = None
        if emit_cb and callable(self.on_view_zoom_changed):
            self.on_view_zoom_changed(int(round(self.view_zoom * 100.0)))
        self.update()

    def reset_view_camera(self, emit_cb: bool = True):
        self.view_zoom = 1.0
        self.view_pan_x = 0.0
        self.view_pan_y = 0.0
        self._ov_cache_key = None
        self._led_coord_cache = None
        if emit_cb and callable(self.on_view_zoom_changed):
            self.on_view_zoom_changed(100)
        self.update()

    def _canvas_rect(self) -> QRectF:
        bcr = self._base_canvas_rect()
        z = max(0.5, min(4.0, float(getattr(self, "view_zoom", 1.0))))
        px = float(getattr(self, "view_pan_x", 0.0))
        py = float(getattr(self, "view_pan_y", 0.0))
        if abs(z - 1.0) < 1e-4 and abs(px) < 0.5 and abs(py) < 0.5:
            return bcr
        zw = bcr.width() * z
        zh = bcr.height() * z
        cx = bcr.center().x() + px
        cy = bcr.center().y() + py
        return QRectF(cx - zw * 0.5, cy - zh * 0.5, zw, zh)

    def _media_rect(self, cr: QRectF) -> QRectF:
        mw = cr.width() * float(self.scale_x)
        mh = cr.height() * float(self.scale_y)
        cx = cr.center().x() + cr.width() * float(self.offset_x)
        cy = cr.center().y() + cr.height() * float(self.offset_y)
        return QRectF(cx - mw * 0.5, cy - mh * 0.5, mw, mh)

    def _media_scale_handles(self, cr: QRectF) -> Dict[str, QPointF]:
        """Returns 8 handle points (4 proportional corners + 4 X/Y edge midpoints) for Canvas media."""
        bcr = self._base_canvas_rect()
        mr = self._media_rect(cr)
        pad = 5.0
        lim_l = min(cr.left(), bcr.left()) + pad
        lim_r = max(cr.right(), bcr.right()) - pad
        lim_t = min(cr.top(), bcr.top()) + pad
        lim_b = max(cr.bottom(), bcr.bottom()) - pad
        bx0 = max(lim_l, min(lim_r, mr.left()))
        bx1 = max(lim_l, min(lim_r, mr.right()))
        by0 = max(lim_t, min(lim_b, mr.top()))
        by1 = max(lim_t, min(lim_b, mr.bottom()))
        if bx1 - bx0 < 20.0:
            cx_m = 0.5 * (bx0 + bx1)
            bx0, bx1 = max(lim_l, cx_m - 10.0), min(lim_r, cx_m + 10.0)
        if by1 - by0 < 20.0:
            cy_m = 0.5 * (by0 + by1)
            by0, by1 = max(lim_t, cy_m - 10.0), min(lim_b, cy_m + 10.0)
        cx_m = 0.5 * (bx0 + bx1)
        cy_m = 0.5 * (by0 + by1)
        return {
            "tl": QPointF(bx0, by0),
            "tr": QPointF(bx1, by0),
            "bl": QPointF(bx0, by1),
            "br": QPointF(bx1, by1),
            "t": QPointF(cx_m, by0),
            "b": QPointF(cx_m, by1),
            "l": QPointF(bx0, cy_m),
            "r": QPointF(bx1, cy_m),
        }

    def _rotation_handle_point(self, cr: QRectF) -> Tuple[QPointF, QPointF]:
        """Returns `(top_anchor_pt, rot_knob_pt)` for the visual media rotation handle."""
        bcr = self._base_canvas_rect()
        handles = self._media_scale_handles(cr)
        t_pt = handles["t"]
        knob_y = t_pt.y() - 20.0
        if knob_y < bcr.top() + 10.0:
            knob_y = min(bcr.bottom() - 10.0, t_pt.y() + 20.0)
        knob_x = max(bcr.left() + 12.0, min(bcr.right() - 12.0, t_pt.x()))
        return t_pt, QPointF(knob_x, knob_y)

    def _hit_rotation_handle(self, pos: QPointF, cr: QRectF, tol: float = 11.5) -> bool:
        if not (callable(self.on_media_rotation_set) or callable(self.on_media_pan_zoom)):
            return False
        _t_pt, r_pt = self._rotation_handle_point(cr)
        return math.hypot(pos.x() - r_pt.x(), pos.y() - r_pt.y()) <= tol

    def _media_corner_handles(self, cr: QRectF) -> Dict[str, QPointF]:
        return self._media_scale_handles(cr)

    @staticmethod
    def _cursor_for_scale_handle(handle_key: Optional[str]) -> Qt.CursorShape:
        if handle_key in ("tl", "br"):
            return Qt.CursorShape.SizeFDiagCursor
        if handle_key in ("tr", "bl"):
            return Qt.CursorShape.SizeBDiagCursor
        if handle_key in ("l", "r"):
            return Qt.CursorShape.SizeHorCursor
        if handle_key in ("t", "b"):
            return Qt.CursorShape.SizeVerCursor
        return Qt.CursorShape.ArrowCursor

    def _hit_media_corner(self, pos: QPointF, cr: QRectF, tol: float = 11.0) -> Optional[str]:
        if not (callable(self.on_media_scale_set) or callable(self.on_media_pan_zoom)):
            return None
        handles = self._media_scale_handles(cr)
        for group_keys in (("tl", "tr", "bl", "br"), ("l", "r", "t", "b")):
            best_k = None
            best_d = tol
            for ck in group_keys:
                pt = handles[ck]
                d = math.hypot(pos.x() - pt.x(), pos.y() - pt.y())
                if d <= best_d:
                    best_d = d
                    best_k = ck
            if best_k is not None:
                return best_k
        return None

    def get_crops(self) -> List[List[float]]:
        """Computes exact media-space [x0, y0, x1, y1] for each umbrella (100% invariant to viewport zoom/pan)."""
        cr = self._base_canvas_rect()
        mr = self._media_rect(cr)
        rad_px = self._effective_rad_px(cr, apply_view_zoom=False)
        mw = max(1.0, mr.width())
        mh = max(1.0, mr.height())
        crops = []
        for idx, (nx, ny) in enumerate(self.norm_positions):
            cx = cr.left() + nx * cr.width()
            cy = cr.top() + ny * cr.height()
            dev_t = self.track_types[idx] if idx < len(self.track_types) else "umbrella"
            if dev_t == "costume":
                hw_b, hh_b = rad_px * COSTUME_MAPPER_HW_MULT, rad_px * COSTUME_MAPPER_HH_MULT
            else:
                hw_b, hh_b = rad_px, rad_px
            x0 = (cx - hw_b - mr.left()) / mw
            y0 = (cy - hh_b - mr.top()) / mh
            x1 = (cx + hw_b - mr.left()) / mw
            y1 = (cy + hh_b - mr.top()) / mh
            crops.append([round(x0, 4), round(y0, 4), round(x1, 4), round(y1, 4)])
        return crops

    def paintEvent(self, event):
        iw, ih = max(2, self.width()), max(2, self.height())
        qbuf = getattr(self, "_rgb32_qimg", None)
        if qbuf is None or qbuf.width() != iw or qbuf.height() != ih:
            qbuf = QImage(iw, ih, QImage.Format.Format_RGB32)
            self._rgb32_qimg = qbuf

        bcr = self._base_canvas_rect()
        vp_rect_i = bcr.toRect().intersected(QRect(0, 0, iw, ih))
        cr = self._canvas_rect()
        mr = self._media_rect(cr)
        rad_px = self._effective_rad_px(cr)
        rgb_src = self._get_transformed_rgb()

        # 1. Pre-baked static canopy + rim + badge overlay (0ms redraw overhead during video playback!)
        norm_sig = tuple((round(nx, 4), round(ny, 4)) for nx, ny in self.norm_positions)
        can_drag_eff = bool(self.can_drag_devices and not getattr(self, "rig_locked", False))
        ov_key = (
            iw, ih, norm_sig, tuple(self.active_devices), tuple(self.track_types),
            round(rad_px, 2), can_drag_eff, int(self._drag_idx),
            round(cr.left(), 1), round(cr.top(), 1), round(cr.width(), 1), round(cr.height(), 1),
        )
        ov_qimg = getattr(self, "_ov_cache_qimg", None)
        if getattr(self, "_ov_cache_key", None) != ov_key or ov_qimg is None:
            ov_qimg = QImage(iw, ih, QImage.Format.Format_ARGB32_Premultiplied)
            ov_qimg.fill(Qt.GlobalColor.transparent)
            op = QPainter(ov_qimg)
            op.setRenderHint(QPainter.RenderHint.Antialiasing, True)
            op.setClipRect(vp_rect_i)
            op.setPen(QPen(QColor(36, 54, 88), 1.2))
            op.setBrush(Qt.BrushStyle.NoBrush)
            op.drawRoundedRect(bcr, 8, 8)

            font_lbl = QFont("Inter", 8, QFont.Weight.Bold)
            # Detect whether standard wide badges collide so close formations use compact anti-collision pills
            _n_devs = len(self.norm_positions)
            _px_pts = [(cr.left() + nx * cr.width(), cr.top() + ny * cr.height()) for nx, ny in self.norm_positions]
            _use_compact = False
            for _a in range(_n_devs):
                for _b in range(_a + 1, _n_devs):
                    if abs(_px_pts[_a][0] - _px_pts[_b][0]) < 84.0 and abs(_px_pts[_a][1] - _px_pts[_b][1]) < 34.0:
                        _use_compact = True
                        break
                if _use_compact:
                    break

            for i, (nx, ny) in enumerate(self.norm_positions):
                cx = cr.left() + nx * cr.width()
                cy = cr.top() + ny * cr.height()
                accent = self._ACCENTS[i % len(self._ACCENTS)]
                is_active = (self.active_devices[i] if i < len(self.active_devices) else True)
                dev_t = (self.track_types[i] if i < len(self.track_types) else "umbrella")
                if dev_t == "leviwand":
                    lw_w = max(8.0, rad_px * 0.24)
                    lw_h = max(36.0, rad_px * 1.85)
                    lw_rect = QRectF(cx - lw_w * 0.5, cy - lw_h * 0.5, lw_w, lw_h)
                    if not is_active:
                        op.setBrush(QColor(8, 12, 22, 135))
                        op.setPen(QPen(QColor(100, 116, 139, 105), 1.1, Qt.PenStyle.DashLine))
                        op.drawRoundedRect(lw_rect, lw_w * 0.45, lw_w * 0.45)
                    else:
                        op.setBrush(QColor(5, 8, 16, 248))
                        op.setPen(QPen(accent, 1.8 if self.can_drag_devices else 1.2))
                        op.drawRoundedRect(lw_rect, lw_w * 0.45, lw_w * 0.45)
                elif dev_t == "costume":
                    hw_c, hh_c = rad_px * COSTUME_MAPPER_HW_MULT, rad_px * COSTUME_MAPPER_HH_MULT
                    poly_pts = [QPointF(cx + px_n * hw_c, cy + py_n * hh_c) for px_n, py_n in (self._COSTUME_POLY or [])]
                    if not is_active:
                        op.setBrush(QColor(4, 6, 12, 115))
                        op.setPen(QPen(QColor(100, 116, 139, 110), 1.2, Qt.PenStyle.DashLine))
                    else:
                        op.setBrush(QColor(4, 6, 12, 248))
                        border_w = 2.2 if i == self._drag_idx else (1.7 if self.can_drag_devices else 1.2)
                        c_col = QColor("#fbbf24") if accent is None else accent
                        op.setPen(QPen(QColor("#fbbf24") if i == self._drag_idx else c_col, border_w, Qt.PenStyle.SolidLine if self.can_drag_devices else Qt.PenStyle.DashLine))
                    op.drawPolygon(QPolygonF(poly_pts))
                else:
                    u_rect = QRectF(cx - rad_px, cy - rad_px, rad_px * 2.0, rad_px * 2.0)
                    if not is_active:
                        op.setBrush(QColor(4, 6, 12, 115))
                        op.setPen(QPen(QColor(100, 116, 139, 110), 1.2, Qt.PenStyle.DashLine))
                        op.drawEllipse(u_rect)
                    else:
                        op.setBrush(QColor(4, 6, 12, 248))
                        border_w = 2.2 if i == self._drag_idx else (1.7 if self.can_drag_devices else 1.2)
                        op.setPen(QPen(accent, border_w, Qt.PenStyle.SolidLine if self.can_drag_devices else Qt.PenStyle.DashLine))
                        op.drawEllipse(u_rect)

                op.setFont(font_lbl)
                raw_nm = self.track_names[i] if i < len(self.track_names) else f"D{i+1}"
                if _use_compact:
                    import re as _re_u
                    _m_num = _re_u.search(r"(\d+)$", raw_nm.strip())
                    _prefix = "L" if dev_t == "leviwand" else ("K" if dev_t == "costume" else "U")
                    lbl = f"{_prefix}{_m_num.group(1)}" if _m_num else raw_nm[:4]
                    if not is_active:
                        lbl = f"{lbl}*"
                    bw_p = max(26.0, op.fontMetrics().horizontalAdvance(lbl) + 10.0)
                else:
                    lbl = raw_nm[:12]
                    if not is_active:
                        lbl = f"{lbl[:8]} (OFF)"
                    bw_p = 80.0
                by_p = max(cr.top() + 3.0, cy - (rad_px * COSTUME_MAPPER_HH_MULT if dev_t == "costume" else rad_px) - 17.0)
                badge_r = QRectF(max(cr.left() + 2.0, min(cr.right() - bw_p - 2.0, cx - bw_p * 0.5)), by_p, bw_p, 15.0)
                op.setBrush(QColor(8, 12, 22, 232 if is_active else 145))
                op.setPen(QPen(accent if is_active else QColor(100, 116, 139, 130), 1.0))
                op.drawRoundedRect(badge_r, 6, 6)
                op.setPen(accent if is_active else QColor(120, 136, 160))
                op.drawText(badge_r, Qt.AlignmentFlag.AlignCenter, lbl)
            op.end()
            ov_arr = np.frombuffer(ov_qimg.constBits(), dtype=np.uint8).reshape((ih, ov_qimg.bytesPerLine() // 4, 4))[:, :iw, :]
            nz_mask = (ov_arr[:, :, 3] > 32)
            ov_sy, ov_sx = np.nonzero(nz_mask)
            ov_px = np.ascontiguousarray(ov_arr[ov_sy, ov_sx])
            # Un-premultiply if semi-transparent alpha (<255) onto #060912 so direct assign looks anti-aliased & crisp!
            a_col = ov_px[:, 3:4].astype(np.uint16)
            if np.any(a_col < 255):
                inv_a = 255 - a_col
                ov_px[:, 0] = np.clip(ov_px[:, 0].astype(np.uint16) + (18 * inv_a[:, 0]) // 255, 0, 255).astype(np.uint8)
                ov_px[:, 1] = np.clip(ov_px[:, 1].astype(np.uint16) + (9 * inv_a[:, 0]) // 255, 0, 255).astype(np.uint8)
                ov_px[:, 2] = np.clip(ov_px[:, 2].astype(np.uint16) + (6 * inv_a[:, 0]) // 255, 0, 255).astype(np.uint8)
                ov_px[:, 3] = 255
            self._ov_cache_key = ov_key
            self._ov_cache_qimg = ov_qimg
            self._ov_stamp = (ov_sy, ov_sx, ov_px)
        else:
            ov_sy, ov_sx, ov_px = self._ov_stamp

        bpl = qbuf.bytesPerLine()
        bgra_view = np.frombuffer(qbuf.bits(), dtype=np.uint8).reshape((ih, bpl // 4, 4))[:, :iw, :]
        # Fast Stage Floor clear (BGRX: B=18, G=9, R=6, A=255)
        qbuf.fill(0xFF060912)

        cr_i = cr.toRect()
        mr_i = mr.toRect()
        # 1B. Viewport-clipped backdrop sampler (constant tiny memory even at 400% zoom!)
        if rgb_src is not None and self.bg_peek_opacity > 0.005 and mr.width() >= 4.0 and mr.height() >= 4.0:
            rh, rw = rgb_src.shape[:2]
            op_q = round(float(self.bg_peek_opacity), 2)
            ix0 = max(vp_rect_i.left(), cr_i.left(), mr_i.left())
            iy0 = max(vp_rect_i.top(), cr_i.top(), mr_i.top())
            ix1 = min(vp_rect_i.right() + 1, cr_i.right() + 1, mr_i.right() + 1)
            iy1 = min(vp_rect_i.bottom() + 1, cr_i.bottom() + 1, mr_i.bottom() + 1)
            if ix1 > ix0 and iy1 > iy0:
                if getattr(self, "_dim_lut_key", None) != op_q:
                    vals = np.arange(256, dtype=np.float32)
                    inv_op = 1.0 - op_q
                    self._dim_luts = (
                        np.clip(vals * op_q + 18.0 * inv_op, 0, 255).astype(np.uint8),
                        np.clip(vals * op_q + 9.0 * inv_op, 0, 255).astype(np.uint8),
                        np.clip(vals * op_q + 6.0 * inv_op, 0, 255).astype(np.uint8),
                    )
                    self._dim_lut_key = op_q
                lb, lg, lr = self._dim_luts
                xs_src = np.clip(((np.arange(ix0, ix1, dtype=np.float32) - mr.left()) / max(1.0, mr.width()) * rw).astype(np.int32), 0, rw - 1)
                ys_src = np.clip(((np.arange(iy0, iy1, dtype=np.float32) - mr.top()) / max(1.0, mr.height()) * rh).astype(np.int32), 0, rh - 1)
                vis_patch = rgb_src[ys_src[:, None], xs_src[None, :]]
                vis_view = bgra_view[iy0:iy1, ix0:ix1]
                vis_view[:, :, 0] = lb[vis_patch[:, :, 2]]
                vis_view[:, :, 1] = lg[vis_patch[:, :, 1]]
                vis_view[:, :, 2] = lr[vis_patch[:, :, 0]]
                vis_view[:, :, 3] = 255

        # Lightweight vector Alignment Grid + Media Frame border + L-brackets onto qbuf (under umbrella domes & LEDs)
        p = QPainter(qbuf)
        p.setClipRect(vp_rect_i)
        if getattr(self, "show_grid", True):
            line_ny_g = max(0.85, min(0.995, float(getattr(self, "floor_line_norm_y", 0.985))))
            y_fl_g = cr.top() + line_ny_g * cr.height()
            cx_mid = cr.center().x()
            cy_mid = cr.center().y()
            x_l = cr.left() + 0.25 * cr.width()
            x_r = cr.left() + 0.75 * cr.width()
            y_t = cr.top() + 0.25 * cr.height()
            y_b = cr.top() + 0.75 * cr.height()

            # Subtle Left/Right/Top/Bottom perimeter & 25%/75% quadrant guides
            p.setPen(QPen(QColor(56, 189, 248, 52), 1.0))
            p.setBrush(Qt.BrushStyle.NoBrush)
            p.drawRect(cr.adjusted(0.5, 0.5, -0.5, -0.5))

            p.setPen(QPen(QColor(148, 163, 184, 62), 1.0, Qt.PenStyle.DotLine))
            p.drawLine(QPointF(x_l, cr.top()), QPointF(x_l, y_fl_g))
            p.drawLine(QPointF(x_r, cr.top()), QPointF(x_r, y_fl_g))
            p.drawLine(QPointF(cr.left(), y_t), QPointF(cr.right(), y_t))
            p.drawLine(QPointF(cr.left(), y_b), QPointF(cr.right(), y_b))

            # Crisp Center Crosshair (Top-Bottom & Left-Right)
            p.setPen(QPen(QColor(56, 189, 248, 130), 1.15, Qt.PenStyle.DashLine))
            p.drawLine(QPointF(cx_mid, cr.top()), QPointF(cx_mid, y_fl_g))
            p.drawLine(QPointF(cr.left(), cy_mid), QPointF(cr.right(), cy_mid))

            # Center reticle (+)
            p.setPen(QPen(QColor(56, 189, 248, 195), 1.3))
            p.drawLine(QPointF(cx_mid - 6.0, cy_mid), QPointF(cx_mid + 6.0, cy_mid))
            p.drawLine(QPointF(cx_mid, cy_mid - 6.0), QPointF(cx_mid, cy_mid + 6.0))
            p.drawEllipse(QPointF(cx_mid, cy_mid), 3.5, 3.5)

            # Edge ticks at 25% / 50% / 75% on all 4 sides + micro edge labels (T, B, L, R)
            p.setPen(QPen(QColor(56, 189, 248, 145), 1.1))
            for tx in (x_l, cx_mid, x_r):
                p.drawLine(QPointF(tx, cr.top()), QPointF(tx, cr.top() + 5.0))
                p.drawLine(QPointF(tx, y_fl_g - 5.0), QPointF(tx, y_fl_g))
            for ty in (y_t, cy_mid, y_b):
                p.drawLine(QPointF(cr.left(), ty), QPointF(cr.left() + 5.0, ty))
                p.drawLine(QPointF(cr.right() - 5.0, ty), QPointF(cr.right(), ty))

            p.setFont(QFont("Inter", 6, QFont.Weight.Bold))
            p.setPen(QColor(148, 163, 184, 165))
            p.drawText(QRectF(cx_mid - 15.0, cr.top() + 2.0, 12.0, 10.0), Qt.AlignmentFlag.AlignRight, "T")
            p.drawText(QRectF(cx_mid + 4.0, y_fl_g - 12.0, 12.0, 10.0), Qt.AlignmentFlag.AlignLeft, "B")
            p.drawText(QRectF(cr.left() + 6.0, cy_mid - 11.0, 12.0, 10.0), Qt.AlignmentFlag.AlignLeft, "L")
            p.drawText(QRectF(cr.right() - 18.0, cy_mid - 11.0, 12.0, 10.0), Qt.AlignmentFlag.AlignRight, "R")

        p.setPen(QPen(QColor(139, 92, 246, 145), 1.1, Qt.PenStyle.DashLine))
        p.setBrush(Qt.BrushStyle.NoBrush)
        p.drawRect(mr)
        p.setPen(QPen(QColor(56, 189, 248, 200), 1.5))
        cl_len = 8.0
        for cx_c, sx_c in ((mr.left(), 1.0), (mr.right(), -1.0)):
            for cy_c, sy_c in ((mr.top(), 1.0), (mr.bottom(), -1.0)):
                p.drawLine(QPointF(cx_c, cy_c), QPointF(cx_c + sx_c * cl_len, cy_c))
                p.drawLine(QPointF(cx_c, cy_c), QPointF(cx_c, cy_c + sy_c * cl_len))
        mc = mr.center()
        p.setPen(QPen(QColor(56, 189, 248, 95), 1.0))
        p.drawLine(QPointF(mc.x() - 5.0, mc.y()), QPointF(mc.x() + 5.0, mc.y()))
        p.drawLine(QPointF(mc.x(), mc.y() - 5.0), QPointF(mc.x(), mc.y() + 5.0))
        p.end()

        # Stamp pre-baked obsidian umbrella domes, rims & labels directly in NumPy OVER the background grid!
        if len(ov_sy) > 0:
            bgra_view[ov_sy, ov_sx] = ov_px

        # 2. Vectorized Cached-Coordinate LED Stamping directly onto qbuf
        src_h, src_w = (rgb_src.shape[:2] if rgb_src is not None else (0, 0))
        dot_half = 1 if rad_px >= 34 else 0
        ext_list = self.external_led_colors
        if (rgb_src is not None and src_w > 0 and src_h > 0) or ext_list is not None:
            coord_key = (
                iw, ih, src_w, src_h, norm_sig, tuple(self.active_devices), tuple(self.track_types),
                round(rad_px, 2), dot_half, round(mr.left(), 1), round(mr.top(), 1), round(mr.width(), 1), round(mr.height(), 1),
            )
            cached_coords = getattr(self, "_led_coord_cache", None)
            if cached_coords is not None and cached_coords[0] == coord_key:
                all_ix, all_iy, all_sx, all_sy, all_in_m, dev_slices = cached_coords[1]
            else:
                ux, uy = self._LED_UX, self._LED_UY
                mw, mh = max(1.0, mr.width()), max(1.0, mr.height())
                ix_parts, iy_parts, sx_parts, sy_parts, inm_parts, dev_slices = [], [], [], [], [], []
                for i, (nx, ny) in enumerate(self.norm_positions):
                    if i < len(self.active_devices) and not self.active_devices[i]:
                        continue
                    cx = cr.left() + nx * cr.width()
                    cy = cr.top() + ny * cr.height()
                    dev_t = (self.track_types[i] if i < len(self.track_types) else "umbrella")
                    if dev_t == "leviwand":
                        lw_h = max(36.0, rad_px * 1.85)
                        ly_p = cy + self._LW_UY * (lw_h * 0.46)
                        lx_p = np.full_like(ly_p, cx)
                    elif dev_t == "costume":
                        lx_p = cx + self._COSTUME_UX * (rad_px * COSTUME_MAPPER_HW_MULT)
                        ly_p = cy + self._COSTUME_UY * (rad_px * COSTUME_MAPPER_HH_MULT)
                    elif dev_t == "umbrella_v1":
                        lx_p = cx + self._LED_V1_UX * rad_px
                        ly_p = cy + self._LED_V1_UY * rad_px
                    else:
                        lx_p = cx + ux * rad_px
                        ly_p = cy + uy * rad_px
                    u_n = (lx_p - mr.left()) / mw
                    v_n = (ly_p - mr.top()) / mh
                    in_m = (u_n >= 0.0) & (u_n < 1.0) & (v_n >= 0.0) & (v_n < 1.0)
                    if src_w > 0 and src_h > 0:
                        sx = np.clip((u_n * src_w).astype(np.int32), 0, src_w - 1)
                        sy = np.clip((v_n * src_h).astype(np.int32), 0, src_h - 1)
                    else:
                        sx = np.zeros(len(lx_p), dtype=np.int32)
                        sy = np.zeros(len(ly_p), dtype=np.int32)
                    ix = np.round(lx_p).astype(np.int32)
                    iy = np.round(ly_p).astype(np.int32)
                    pad_xy = max(1, dot_half)
                    valid = (
                        (ix >= max(pad_xy, vp_rect_i.left()))
                        & (ix < min(iw - pad_xy, vp_rect_i.right() - pad_xy + 1))
                        & (iy >= max(pad_xy, vp_rect_i.top()))
                        & (iy < min(ih - pad_xy, vp_rect_i.bottom() - pad_xy + 1))
                    )
                    if dev_t == "umbrella_v1" and self._LED_V1_ACTIVE is not None:
                        valid = valid & self._LED_V1_ACTIVE
                    if np.any(valid):
                        ix_parts.append(ix[valid])
                        iy_parts.append(iy[valid])
                        sx_parts.append(sx[valid])
                        sy_parts.append(sy[valid])
                        inm_parts.append(in_m[valid])
                        dev_slices.append((i, valid, int(np.count_nonzero(valid))))
                if ix_parts:
                    packed = (
                        np.concatenate(ix_parts), np.concatenate(iy_parts),
                        np.concatenate(sx_parts), np.concatenate(sy_parts),
                        np.concatenate(inm_parts), tuple(dev_slices),
                    )
                else:
                    packed = None
                self._led_coord_cache = (coord_key, packed)
                if packed is not None:
                    all_ix, all_iy, all_sx, all_sy, all_in_m, dev_slices = packed
                else:
                    all_ix, all_iy, all_sx, all_sy, all_in_m, dev_slices = (None, None, None, None, None, ())

            if all_ix is not None and len(all_ix) > 0:
                if ext_list is not None:
                    ext_parts = []
                    for d_i, v_mask, n_v in dev_slices:
                        d_cols = ext_list[d_i] if d_i < len(ext_list) else None
                        if d_cols is not None and len(d_cols) == len(v_mask):
                            ext_parts.append(np.asarray(d_cols, dtype=np.uint8)[v_mask])
                        else:
                            ext_parts.append(np.zeros((n_v, 3), dtype=np.uint8))
                    in_cols = np.concatenate(ext_parts, axis=0) if ext_parts else np.zeros((len(all_ix), 3), dtype=np.uint8)
                else:
                    cols = rgb_src[all_sy, all_sx]
                    in_cols = np.where(all_in_m[:, None], cols, 0)
                lit = (in_cols[:, 0] > 8) | (in_cols[:, 1] > 8) | (in_cols[:, 2] > 8)
                n_led = len(all_ix)
                bgra_all = getattr(self, "_bgra_stamp_buf", None)
                if bgra_all is None or bgra_all.shape[0] != n_led:
                    bgra_all = np.empty((n_led, 4), dtype=np.uint8)
                    bgra_all[:, 3] = 255
                    self._bgra_stamp_buf = bgra_all
                bgra_all[:, 0] = np.where(lit, in_cols[:, 2], 38)
                bgra_all[:, 1] = np.where(lit, in_cols[:, 1], 24)
                bgra_all[:, 2] = np.where(lit, in_cols[:, 0], 18)
                offsets = ((0, 0), (1, 0), (0, 1)) if dot_half == 1 else ((0, 0),)
                for dy_o, dx_o in offsets:
                    bgra_view[all_iy + dy_o, all_ix + dx_o] = bgra_all

        p = QPainter(self)
        p.setCompositionMode(QPainter.CompositionMode.CompositionMode_Source)
        p.drawImage(0, 0, qbuf)
        p.setCompositionMode(QPainter.CompositionMode.CompositionMode_SourceOver)

        # 2A. Stage Floor boundary line anchored cleanly at the very bottom edge of preview
        ny_lim = max(0.30, min(0.95, float(getattr(self, "floor_norm_y", 0.90))))
        line_ny = max(0.85, min(0.995, float(getattr(self, "floor_line_norm_y", 0.985))))
        y_fl_px = cr.top() + line_ny * cr.height()
        p.save()
        p.setClipRect(bcr)
        p.setPen(QPen(QColor(56, 189, 248, 92), 1.0, Qt.PenStyle.DashLine))
        p.drawLine(QPointF(cr.left() + 6.0, y_fl_px), QPointF(cr.right() - 6.0, y_fl_px))
        if self._drag_idx >= 0 and self._drag_idx < len(self.norm_positions) and self.norm_positions[self._drag_idx][1] >= ny_lim - 0.015:
            p.setFont(QFont("Inter", 7, QFont.Weight.Bold))
            p.setPen(QColor(56, 189, 248, 220))
            p.drawText(QRectF(cr.left() + 10.0, y_fl_px - 14.0, 120.0, 13.0), Qt.AlignmentFlag.AlignLeft, "STAGE FLOOR")
        p.restore()

        # 2A-bis. Ghosted other-device Canvas regions (Click-to-Switch without touching dropdown!)
        self._ghost_priority_hits = []
        if getattr(self, "ghost_regions", None):
            p.save()
            p.setClipRect(bcr)
            p.setRenderHint(QPainter.RenderHint.Antialiasing, True)
            f_tag = QFont("Inter", 7.2, QFont.Weight.Bold)
            f_unit = QFont("JetBrains Mono", 6.5, QFont.Weight.Bold)
            for gr in self.ghost_regions:
                g_key = str(gr.get("group_key") or "umbrella")
                is_gc = (g_key == "costume")
                g_col = QColor("#fbbf24") if is_gc else QColor("#38bdf8")
                rn = gr.get("rect_norm") or (0.1, 0.15, 0.9, 0.85)
                grect = QRectF(
                    cr.left() + float(rn[0]) * cr.width(),
                    cr.top() + float(rn[1]) * cr.height(),
                    max(44.0, (float(rn[2]) - float(rn[0])) * cr.width()),
                    max(36.0, (float(rn[3]) - float(rn[1])) * cr.height()),
                )
                p.setBrush(QColor(g_col.red(), g_col.green(), g_col.blue(), 18))
                p.setPen(QPen(QColor(g_col.red(), g_col.green(), g_col.blue(), 125), 1.3, Qt.PenStyle.DashLine))
                p.drawRoundedRect(grect, 6.0, 6.0)

                # Ghost unit outlines (clickable!)
                g_rad = max(10.0, min(rad_px * 0.88, 22.0))
                for p_nx, p_ny, p_lbl, p_dt in (gr.get("positions") or []):
                    gx = cr.left() + float(p_nx) * cr.width()
                    gy = cr.top() + float(p_ny) * cr.height()
                    p.setBrush(QColor(g_col.red(), g_col.green(), g_col.blue(), 26))
                    p.setPen(QPen(QColor(g_col.red(), g_col.green(), g_col.blue(), 135), 1.15, Qt.PenStyle.DashLine))
                    if p_dt == "costume":
                        u_box = QRectF(gx - g_rad * 0.55, gy - g_rad * 0.9, g_rad * 1.1, g_rad * 1.8)
                        p.drawRoundedRect(u_box, 3.0, 3.0)
                        hit_u = u_box
                    else:
                        u_box = QRectF(gx - g_rad, gy - g_rad, g_rad * 2.0, g_rad * 2.0)
                        p.drawEllipse(u_box)
                        hit_u = u_box
                    p.setFont(f_unit)
                    p.setPen(QColor(g_col.red(), g_col.green(), g_col.blue(), 200))
                    p.drawText(u_box, Qt.AlignmentFlag.AlignCenter, p_lbl)
                    self._ghost_priority_hits.append((hit_u.adjusted(-2, -2, 2, 2), g_key))

                # Clickable tag badge on ghost box
                g_lbl = str(gr.get("label") or ("Kostum • Klik Edit" if is_gc else "Payung • Klik Edit"))
                p.setFont(f_tag)
                tw_g = min(grect.width(), float(p.fontMetrics().horizontalAdvance(g_lbl) + 14))
                tag_r = QRectF(max(cr.left() + 4.0, grect.left() + 4.0), max(cr.top() + 4.0, grect.top() + 4.0), max(54.0, tw_g), 16.0)
                p.setBrush(QColor(8, 16, 32, 220))
                p.setPen(QPen(QColor(g_col.red(), g_col.green(), g_col.blue(), 165), 1.0))
                p.drawRoundedRect(tag_r, 4.0, 4.0)
                p.setPen(g_col)
                p.drawText(tag_r, Qt.AlignmentFlag.AlignCenter, g_lbl)
                self._ghost_priority_hits.append((tag_r.adjusted(-2, -2, 2, 2), g_key))
            p.restore()

        # 2B. Smart Magnet Alignment Guide Lines while dragging umbrella or panning media!
        if self._snap_guides and (self._drag_idx >= 0 or self._panning_media):
            p.save()
            p.setClipRect(bcr)
            for axis_g, px_g, kind_g in self._snap_guides:
                if kind_g == "center":
                    col_g = QColor(0, 229, 255, 225)
                elif kind_g == "grid":
                    col_g = QColor(56, 189, 248, 215)
                else:
                    col_g = QColor(253, 224, 71, 225)
                p.setPen(QPen(col_g, 1.6, Qt.PenStyle.DashLine))
                if axis_g == "x":
                    p.drawLine(QPointF(px_g, bcr.top()), QPointF(px_g, bcr.bottom()))
                elif axis_g == "y":
                    p.drawLine(QPointF(bcr.left(), px_g), QPointF(bcr.right(), px_g))
            p.restore()

        # 3. Interactive 8-Handle Media Scale + Visual Rotation Knob
        if callable(self.on_media_scale_set) or callable(self.on_media_pan_zoom):
            p.save()
            p.setClipRect(bcr)
            p.setRenderHint(QPainter.RenderHint.Antialiasing, True)
            active_c = self._resizing_media_corner or self._hovered_media_corner
            for ck, pt in self._media_scale_handles(cr).items():
                is_hi = (ck == active_c)
                if ck in ("l", "r"):
                    hw_h = 3.2 if is_hi else 2.4
                    hh_h = 6.8 if is_hi else 5.0
                    hr = QRectF(pt.x() - hw_h, pt.y() - hh_h, hw_h * 2.0, hh_h * 2.0)
                elif ck in ("t", "b"):
                    hw_h = 6.8 if is_hi else 5.0
                    hh_h = 3.2 if is_hi else 2.4
                    hr = QRectF(pt.x() - hw_h, pt.y() - hh_h, hw_h * 2.0, hh_h * 2.0)
                else:
                    hs = 4.6 if is_hi else 3.5
                    hr = QRectF(pt.x() - hs, pt.y() - hs, hs * 2.0, hs * 2.0)
                p.setBrush(QColor("#00e5ff") if is_hi else QColor(11, 18, 34, 235))
                p.setPen(QPen(QColor("#ffffff") if is_hi else QColor("#38bdf8"), 1.6 if is_hi else 1.3))
                p.drawRoundedRect(hr, 2.2, 2.2)

            if callable(self.on_media_rotation_set):
                t_pt, r_pt = self._rotation_handle_point(cr)
                rot_hi = bool(self._rotating_media or self._hovered_rot_handle)
                p.setPen(QPen(QColor("#e879f9") if rot_hi else QColor(56, 189, 248, 180), 1.4, Qt.PenStyle.DashLine))
                p.drawLine(t_pt, r_pt)
                rk_r = 6.6 if rot_hi else 5.4
                p.setBrush(QColor("#9333ea") if rot_hi else QColor(12, 20, 38, 242))
                p.setPen(QPen(QColor("#ffffff") if rot_hi else QColor("#e879f9"), 1.6 if rot_hi else 1.3))
                p.drawEllipse(r_pt, rk_r, rk_r)
                # Crisp mini vector arc inside rotation knob
                arc_r = rk_r * 0.56
                p.setBrush(Qt.BrushStyle.NoBrush)
                p.setPen(QPen(QColor("#ffffff") if rot_hi else QColor("#f5d0fe"), 1.2))
                p.drawArc(QRectF(r_pt.x() - arc_r, r_pt.y() - arc_r, arc_r * 2.0, arc_r * 2.0), 35 * 16, 255 * 16)
            p.restore()

        # 4. Blocking Keyframe Editability HUD Badge (Top-Right inside Canvas Preview)
        b_kind, b_txt = self.blocking_badge
        if b_txt:
            p.setRenderHint(QPainter.RenderHint.Antialiasing, True)
            p.setFont(QFont("Inter", 8, QFont.Weight.Bold))
            fm_b = p.fontMetrics()
            bw = min(cr.width() - 16.0, float(fm_b.horizontalAdvance(b_txt) + 20))
            br = QRectF(cr.right() - bw - 8.0, cr.top() + 7.0, bw, 20.0)
            if b_kind == "unlocked":
                p.setBrush(QColor(28, 22, 6, 225))
                p.setPen(QPen(QColor("#ffd740"), 1.3))
                txt_col = QColor("#fde047")
            else:
                flash = self._lock_flash_active
                p.setBrush(QColor(46, 18, 12, 240) if flash else QColor(12, 18, 32, 215))
                p.setPen(QPen(QColor("#fb923c") if flash else QColor(100, 116, 139, 175), 1.4 if flash else 1.0))
                txt_col = QColor("#fdba74") if flash else QColor("#cbd5e1")
            p.drawRoundedRect(br, 6.0, 6.0)
            p.setPen(txt_col)
            p.drawText(br, Qt.AlignmentFlag.AlignCenter, b_txt)

        # 5. Floating Cursor HUD Readout during interactive drag / scale / pan
        if self._hud_pill_text and self._mouse_hud_pos is not None:
            p.save()
            p.setRenderHint(QPainter.RenderHint.Antialiasing, True)
            p.setFont(QFont("Inter", 8, QFont.Weight.Bold))
            fm_h = p.fontMetrics()
            hw_pill = float(fm_h.horizontalAdvance(self._hud_pill_text) + 18)
            hh_pill = 21.0
            hx = min(self.width() - hw_pill - 6.0, max(6.0, self._mouse_hud_pos.x() + 14.0))
            hy = min(self.height() - hh_pill - 6.0, max(6.0, self._mouse_hud_pos.y() - 28.0))
            hrect = QRectF(hx, hy, hw_pill, hh_pill)
            p.setBrush(QColor(7, 13, 28, 242))
            p.setPen(QPen(QColor("#38bdf8"), 1.3))
            p.drawRoundedRect(hrect, 6.0, 6.0)
            p.setPen(QColor("#e0f2fe"))
            p.drawText(hrect, Qt.AlignmentFlag.AlignCenter, self._hud_pill_text)
            p.restore()

    def mouseDoubleClickEvent(self, event):
        if event.button() == Qt.MouseButton.MiddleButton:
            self.reset_view_camera(emit_cb=True)
            event.accept()
            return
        super().mouseDoubleClickEvent(event)

    def keyPressEvent(self, event):
        mods = event.modifiers()
        is_ctrl = bool(mods & Qt.KeyboardModifier.ControlModifier)
        is_shift = bool(mods & Qt.KeyboardModifier.ShiftModifier)
        k = event.key()
        win = self.window()
        if is_ctrl and win is not None:
            if k == Qt.Key.Key_Z:
                if is_shift and hasattr(win, "redo"):
                    win.redo()
                elif hasattr(win, "undo"):
                    win.undo()
                event.accept()
                return
            if k == Qt.Key.Key_Y and hasattr(win, "redo"):
                win.redo()
                event.accept()
                return
            if k == Qt.Key.Key_A and hasattr(win, "select_all"):
                win.select_all()
                event.accept()
                return
        if k == Qt.Key.Key_Space and not event.isAutoRepeat():
            self._space_held = True
            self.setCursor(Qt.CursorShape.OpenHandCursor)
            event.accept()
            return
        super().keyPressEvent(event)

    def keyReleaseEvent(self, event):
        if event.key() == Qt.Key.Key_Space and not event.isAutoRepeat():
            self._space_held = False
            if not self._panning_viewport:
                self.unsetCursor()
            event.accept()
            return
        super().keyReleaseEvent(event)

    def mousePressEvent(self, event):
        if event.button() == Qt.MouseButton.MiddleButton or (
            event.button() == Qt.MouseButton.LeftButton and getattr(self, "_space_held", False)
        ):
            self.setFocus()
            self._panning_viewport = True
            self._vp_pan_last_pt = event.position()
            self._mouse_hud_pos = event.position()
            self._hud_pill_text = f"Pan View ({int(round(self.view_zoom * 100.0))}%)"
            self.setCursor(Qt.CursorShape.ClosedHandCursor)
            event.accept()
            self.update()
            return

        if event.button() == Qt.MouseButton.LeftButton:
            self.setFocus()
            bcr = self._base_canvas_rect()
            cr = self._canvas_rect()
            rad_px = self._effective_rad_px(cr)
            mx, my = event.position().x(), event.position().y()

            if self._hit_rotation_handle(event.position(), cr):
                mc = self._media_rect(cr).center()
                self._rotating_media = True
                self._rot_start_angle_rad = math.atan2(my - mc.y(), mx - mc.x())
                self._rot_start_deg = float(self.rotation_deg)
                self._drag_undo_pushed = False
                self._mouse_hud_pos = event.position()
                self._hud_pill_text = f"Rotate: {int(round(self.rotation_deg)):+d}°"
                self.setCursor(Qt.CursorShape.CrossCursor)
                self.update()
                return

            c_hit = self._hit_media_corner(event.position(), cr)
            if c_hit is not None:
                mr = self._media_rect(cr)
                mc = mr.center()
                self._resizing_media_corner = c_hit
                self._resize_start_dist = max(10.0, math.hypot(mx - mc.x(), my - mc.y()))
                self._resize_start_dx = max(6.0, abs(mx - mc.x()))
                self._resize_start_dy = max(6.0, abs(my - mc.y()))
                self._resize_start_sx = max(0.05, float(self.scale_x))
                self._resize_start_sy = max(0.05, float(self.scale_y))
                self._drag_undo_pushed = False
                self._mouse_hud_pos = event.position()
                sx_p = int(round(self._resize_start_sx * 100.0))
                sy_p = int(round(self._resize_start_sy * 100.0))
                if c_hit in ("l", "r"):
                    self._hud_pill_text = f"Scale X: {sx_p}%"
                elif c_hit in ("t", "b"):
                    self._hud_pill_text = f"Scale Y: {sy_p}%"
                else:
                    self._hud_pill_text = f"Scale All: {sx_p}% × {sy_p}%"
                self.setCursor(self._cursor_for_scale_handle(c_hit))
                self.update()
                return

            shift_override_rig = bool(event.modifiers() & Qt.KeyboardModifier.ShiftModifier)
            allow_unit_hit = (not getattr(self, "rig_locked", False)) or shift_override_rig
            if allow_unit_hit:
                for i in range(len(self.norm_positions) - 1, -1, -1):
                    cx = cr.left() + self.norm_positions[i][0] * cr.width()
                    cy = cr.top() + self.norm_positions[i][1] * cr.height()
                    badge_r = QRectF(cx - 40, cy - rad_px - 18, 80, 15)
                    if math.hypot(mx - cx, my - cy) <= rad_px + 4.0 or badge_r.contains(event.position()):
                        if not self.can_drag_devices:
                            auto_unlock = getattr(self, "on_request_auto_keyframe", None)
                            if callable(auto_unlock) and auto_unlock():
                                pass
                            else:
                                self._drag_idx = -1
                                self._lock_flash_active = True
                                self.setCursor(Qt.CursorShape.ForbiddenCursor)
                                QTimer.singleShot(500, self._clear_lock_flash)
                                self.update()
                                return
                        self._drag_idx = i
                        self._drag_undo_pushed = False
                        self._snap_guides.clear()
                        self.setCursor(Qt.CursorShape.ClosedHandCursor)
                        self.update()
                        return

            # Ide 4: Click on a ghosted other-group tag or unit icon -> switch focus directly!
            if callable(self.on_ghost_group_clicked):
                for h_rect, g_key in getattr(self, "_ghost_priority_hits", []):
                    if h_rect.contains(event.position()):
                        self.on_ghost_group_clicked(g_key)
                        event.accept()
                        return
            # Dragging inside Viewport pans the media directly with magnetic Center & Top/Bottom snap!
            if bcr.contains(event.position()):
                self._panning_media = True
                self._drag_undo_pushed = False
                self._pan_last_pt = event.position()
                self._pan_start_pt = event.position()
                self._pan_start_ox = float(self.offset_x)
                self._pan_start_oy = float(self.offset_y)
                self._snap_guides.clear()
                self.setCursor(Qt.CursorShape.SizeAllCursor)
                return

    def _clear_lock_flash(self):
        self._lock_flash_active = False
        self.unsetCursor()
        self.update()

    def _snap_canvas_xy(self, raw_cx: float, raw_cy: float, cr: QRectF, bypass: bool = False) -> Tuple[float, float]:
        self._snap_guides.clear()
        if not self.magnet_enabled or bypass or self._drag_idx < 0:
            return raw_cx, raw_cy
        rad_px = self._effective_rad_px(cr)
        mr = self._media_rect(cr)
        tol = 9.0
        touch_d = 2.0 * rad_px  # Exact edge-to-edge canopy touch!

        cands_x: List[Tuple[float, str]] = [
            (cr.center().x(), "center"),
            (mr.center().x(), "center"),
        ]
        cands_y: List[Tuple[float, str]] = [
            (cr.center().y(), "center"),
            (mr.center().y(), "center"),
        ]
        if getattr(self, "show_grid", True):
            cands_x.append((cr.left() + 0.25 * cr.width(), "grid"))
            cands_x.append((cr.left() + 0.75 * cr.width(), "grid"))
            cands_y.append((cr.top() + 0.25 * cr.height(), "grid"))
            cands_y.append((cr.top() + 0.75 * cr.height(), "grid"))
        for j, (pnx, pny) in enumerate(self.norm_positions):
            if j == self._drag_idx:
                continue
            if j < len(self.active_devices) and not self.active_devices[j]:
                continue
            pcx = cr.left() + pnx * cr.width()
            pcy = cr.top() + pny * cr.height()
            cands_x.append((pcx, "peer"))
            sym_x = 2.0 * cr.center().x() - pcx
            if abs(sym_x - cr.center().x()) >= 14.0:
                cands_x.append((sym_x, "sym"))
            if abs(raw_cy - pcy) <= rad_px * 1.7:
                cands_x.append((pcx + touch_d, "touch"))
                cands_x.append((pcx - touch_d, "touch"))

            cands_y.append((pcy, "peer"))
            if abs(raw_cx - pcx) <= rad_px * 1.7:
                cands_y.append((pcy + touch_d, "touch"))
                cands_y.append((pcy - touch_d, "touch"))

        sx, sy = raw_cx, raw_cy
        best_x = None
        best_dx = 9999.0
        for tx, kind in cands_x:
            d = abs(raw_cx - tx)
            if d <= tol and d < best_dx:
                best_dx = d
                best_x = (tx, kind)
        if best_x is not None:
            sx = best_x[0]
            self._snap_guides.append(("x", sx, best_x[1]))

        best_y = None
        best_dy = 9999.0
        for ty, kind in cands_y:
            d = abs(raw_cy - ty)
            if d <= tol and d < best_dy:
                best_dy = d
                best_y = (ty, kind)
        if best_y is not None:
            sy = best_y[0]
            self._snap_guides.append(("y", sy, best_y[1]))

        return sx, sy

    def mouseMoveEvent(self, event):
        if self._panning_viewport and (event.buttons() & (Qt.MouseButton.MiddleButton | Qt.MouseButton.LeftButton)):
            dx = event.position().x() - self._vp_pan_last_pt.x()
            dy = event.position().y() - self._vp_pan_last_pt.y()
            self._vp_pan_last_pt = event.position()
            self.view_pan_x += dx
            self.view_pan_y += dy
            self._clamp_view_pan()
            self._ov_cache_key = None
            self._led_coord_cache = None
            self._mouse_hud_pos = event.position()
            self._hud_pill_text = f"View {int(round(self.view_zoom * 100.0))}%  •  Pan ({int(round(self.view_pan_x)):+d}, {int(round(self.view_pan_y)):+d})"
            self.update()
            return

        if self._rotating_media and (event.buttons() & Qt.MouseButton.LeftButton):
            if not self._drag_undo_pushed:
                self._drag_undo_pushed = True
                if callable(self.on_drag_started):
                    self.on_drag_started()
            cr = self._canvas_rect()
            mc = self._media_rect(cr).center()
            cur_ang = math.atan2(event.position().y() - mc.y(), event.position().x() - mc.x())
            d_deg = math.degrees(cur_ang - self._rot_start_angle_rad)
            raw_deg = ((self._rot_start_deg + d_deg + 180.0) % 360.0) - 180.0
            if event.modifiers() & Qt.KeyboardModifier.ShiftModifier:
                raw_deg = round(raw_deg / 15.0) * 15.0
            elif self.magnet_enabled and not (event.modifiers() & Qt.KeyboardModifier.AltModifier):
                for snap_a in (-180.0, -135.0, -90.0, -45.0, 0.0, 45.0, 90.0, 135.0, 180.0):
                    if abs(raw_deg - snap_a) <= 3.0:
                        raw_deg = snap_a
                        break
            deg_i = max(-180, min(180, int(round(raw_deg))))
            self.rotation_deg = float(deg_i)
            self._xform_cache_key = None
            self._mouse_hud_pos = event.position()
            self._hud_pill_text = f"Rotate: {deg_i:+d}°"
            if callable(self.on_media_rotation_set):
                self.on_media_rotation_set(deg_i)
            self.update()
            return

        if self._resizing_media_corner and (event.buttons() & Qt.MouseButton.LeftButton):
            if not self._drag_undo_pushed:
                self._drag_undo_pushed = True
                if callable(self.on_drag_started):
                    self.on_drag_started()
            cr = self._canvas_rect()
            mc = self._media_rect(cr).center()
            mx, my = event.position().x(), event.position().y()
            hk = self._resizing_media_corner
            if hk in ("l", "r"):
                ratio_x = max(2.0, abs(mx - mc.x())) / max(1.0, self._resize_start_dx)
                new_sx = max(5, min(1000, int(round(self._resize_start_sx * 100.0 * ratio_x))))
                new_sy = max(5, min(1000, int(round(self._resize_start_sy * 100.0))))
                self._hud_pill_text = f"Scale X: {new_sx}%"
            elif hk in ("t", "b"):
                ratio_y = max(2.0, abs(my - mc.y())) / max(1.0, self._resize_start_dy)
                new_sx = max(5, min(1000, int(round(self._resize_start_sx * 100.0))))
                new_sy = max(5, min(1000, int(round(self._resize_start_sy * 100.0 * ratio_y))))
                self._hud_pill_text = f"Scale Y: {new_sy}%"
            else:
                cur_dist = max(2.0, math.hypot(mx - mc.x(), my - mc.y()))
                ratio = cur_dist / max(1.0, self._resize_start_dist)
                new_sx = max(5, min(1000, int(round(self._resize_start_sx * 100.0 * ratio))))
                new_sy = max(5, min(1000, int(round(self._resize_start_sy * 100.0 * ratio))))
                self._hud_pill_text = f"Scale All: {new_sx}% × {new_sy}%"
            self._mouse_hud_pos = event.position()
            if callable(self.on_media_scale_set):
                self.on_media_scale_set(new_sx, new_sy)
            elif callable(self.on_media_pan_zoom):
                ds = int(round(new_sx - self.scale_x * 100.0))
                if ds != 0:
                    self.on_media_pan_zoom(0.0, 0.0, ds, 0)
            self.update()
            return
        elif self._drag_idx >= 0 and self.can_drag_devices and (event.buttons() & Qt.MouseButton.LeftButton):
            if not self._drag_undo_pushed:
                self._drag_undo_pushed = True
                if callable(self.on_drag_started):
                    self.on_drag_started()
            cr = self._canvas_rect()
            raw_cx = max(cr.left() + cr.width() * 0.04, min(cr.left() + cr.width() * 0.96, event.position().x()))
            ny_lim = max(0.30, min(0.95, float(getattr(self, "floor_norm_y", 0.90))))
            raw_cy = max(cr.top() + cr.height() * 0.06, min(cr.top() + cr.height() * ny_lim, event.position().y()))
            alt_bypass = bool(event.modifiers() & Qt.KeyboardModifier.AltModifier)
            cx, cy = self._snap_canvas_xy(raw_cx, raw_cy, cr, bypass=alt_bypass)
            nx = max(0.04, min(0.96, (cx - cr.left()) / max(1.0, cr.width())))
            ny = max(0.06, min(ny_lim, (cy - cr.top()) / max(1.0, cr.height())))
            self.norm_positions[self._drag_idx] = (nx, ny)
            nm_u = (self.track_names[self._drag_idx] if self._drag_idx < len(self.track_names) else f"Unit {self._drag_idx+1}")[:12]
            self._mouse_hud_pos = event.position()
            self._hud_pill_text = f"{nm_u}  X:{int(round((nx - 0.5) * 200))}%  Y:{int(round((ny - 0.5) * 200))}%"
            if callable(self.on_positions_dragged):
                self.on_positions_dragged(list(self.norm_positions), self._drag_idx)
            self.update()
        elif self._panning_media and (event.buttons() & Qt.MouseButton.LeftButton):
            cr = self._canvas_rect()
            raw_ox = max(-100.0, min(100.0, self._pan_start_ox * 100.0 + ((event.position().x() - self._pan_start_pt.x()) / max(1.0, cr.width())) * 100.0))
            raw_oy = max(-100.0, min(100.0, self._pan_start_oy * 100.0 + ((event.position().y() - self._pan_start_pt.y()) / max(1.0, cr.height())) * 100.0))
            self._snap_guides.clear()
            alt_bypass = bool(event.modifiers() & Qt.KeyboardModifier.AltModifier)
            snap_tags = []
            if self.magnet_enabled and not alt_bypass:
                if abs(raw_ox) <= 3.5:
                    raw_ox = 0.0
                    self._snap_guides.append(("x", cr.center().x(), "center"))
                    snap_tags.append("CTR-X")
                y_cands = [
                    (0.0, cr.center().y(), "center", "CTR-Y"),
                    (-25.0, cr.top() + 0.25 * cr.height(), "grid", "TOP-CTR"),
                    (25.0, cr.top() + 0.75 * cr.height(), "grid", "BTM-CTR"),
                ]
                best_y_c = min(y_cands, key=lambda c: abs(raw_oy - c[0]))
                if abs(raw_oy - best_y_c[0]) <= 3.5:
                    raw_oy = best_y_c[0]
                    self._snap_guides.append(("y", best_y_c[1], best_y_c[2]))
                    snap_tags.append(best_y_c[3])
            ox_i = int(round(raw_ox))
            oy_i = int(round(raw_oy))
            self._mouse_hud_pos = event.position()
            if abs(ox_i - int(round(self.offset_x * 100.0))) >= 1 or abs(oy_i - int(round(self.offset_y * 100.0))) >= 1 or self._snap_guides:
                if not self._drag_undo_pushed:
                    self._drag_undo_pushed = True
                    if callable(self.on_drag_started):
                        self.on_drag_started()
                self.offset_x = ox_i / 100.0
                self.offset_y = oy_i / 100.0
                self._pan_last_pt = event.position()
                if callable(self.on_media_offset_set):
                    self.on_media_offset_set(ox_i, oy_i)
                elif callable(self.on_media_pan_zoom):
                    dx_d = ox_i - int(round(self._pan_start_ox * 100.0))
                    dy_d = oy_i - int(round(self._pan_start_oy * 100.0))
                    self.on_media_pan_zoom(dx_d, dy_d, 0, 0)
            tag_s = f" • {' '.join(snap_tags)}" if snap_tags else ""
            self._hud_pill_text = f"Offset X:{ox_i:+d}%  Y:{oy_i:+d}%{tag_s}"
            self.update()
        elif not (event.buttons() & (Qt.MouseButton.LeftButton | Qt.MouseButton.MiddleButton)):
            cr = self._canvas_rect()
            r_hov = self._hit_rotation_handle(event.position(), cr)
            c_hov = None if r_hov else self._hit_media_corner(event.position(), cr)
            if r_hov != self._hovered_rot_handle or c_hov != self._hovered_media_corner:
                self._hovered_rot_handle = r_hov
                self._hovered_media_corner = c_hov
                self.update()
            if getattr(self, "_space_held", False):
                self.setCursor(Qt.CursorShape.OpenHandCursor)
            elif r_hov:
                self.setCursor(Qt.CursorShape.CrossCursor)
            elif c_hov is not None:
                self.setCursor(self._cursor_for_scale_handle(c_hov))
            else:
                rad_px = self._effective_rad_px(cr)
                mx, my = event.position().x(), event.position().y()
                shift_ov = bool(event.modifiers() & Qt.KeyboardModifier.ShiftModifier)
                over_umb = (not getattr(self, "rig_locked", False) or shift_ov) and any(
                    math.hypot(mx - (cr.left() + nx * cr.width()), my - (cr.top() + ny * cr.height())) <= rad_px + 4.0
                    for nx, ny in self.norm_positions
                )
                if over_umb:
                    self.setCursor(Qt.CursorShape.OpenHandCursor)
                else:
                    self.unsetCursor()

    def mouseReleaseEvent(self, event):
        self._drag_idx = -1
        self._panning_media = False
        self._panning_viewport = False
        self._resizing_media_corner = None
        self._rotating_media = False
        self._drag_undo_pushed = False
        self._mouse_hud_pos = None
        self._hud_pill_text = ""
        if self._snap_guides:
            self._snap_guides.clear()
        if getattr(self, "_space_held", False):
            self.setCursor(Qt.CursorShape.OpenHandCursor)
        else:
            self.unsetCursor()
        self.update()

    def wheelEvent(self, event):
        delta = event.angleDelta().y() or event.pixelDelta().y()
        if delta == 0:
            return
        if event.modifiers() & Qt.KeyboardModifier.ControlModifier:
            factor = 1.15 if delta > 0 else (1.0 / 1.15)
            self.set_view_zoom(self.view_zoom * factor, anchor_pt=event.position(), emit_cb=True)
            event.accept()
            return
        cur_pct = max(float(self.scale_x), float(self.scale_y)) * 100.0
        mag = max(2, min(40, int(round(cur_pct * 0.10))))
        step = mag if delta > 0 else -mag
        if callable(self.on_media_pan_zoom):
            self.on_media_pan_zoom(0, 0, step, 0)
        event.accept()


class CanvasMappingDialog(QDialog):
    """OWNER-EXCLUSIVE: Interactive visual Canvas Mapping with live 25 FPS LED-dot playback, Scale X/Y & Blocking selector."""

    def __init__(self, project: TrisukaProject, start_time: float = 0.0, parent=None):
        super().__init__(parent)
        # Pause main window playback if active so Timeline audio and Canvas Studio audio never overlap!
        if parent is not None and getattr(parent, "is_playing", False) and hasattr(parent, "pause"):
            try:
                parent.pause()
            except Exception:
                pass
        self.project = project
        self.start_time = max(0.0, float(start_time))
        # Snapshot initial 3D Stage Blocking so Cancel safely reverts any Canvas blocking moves,
        # while Apply commits both Canvas + Timeline Blocking in 1 single Undo step!
        self._orig_blocking_snapshot = [f.to_dict() for f in getattr(project, "blocking_formations", [])]
        self._blocking_edited_in_canvas: bool = False
        self._applied_ok: bool = False
        self.media_path = ""
        self.media_type = "video"
        self._vid_cap: Optional[cv2.VideoCapture] = None
        self._vid_fps: float = 25.0
        self._vid_total_frames: int = 0
        self._vid_cur_sec: float = 0.0
        self._vid_dur_sec: float = 0.0
        self._source_mode: str = "file"  # "file" | "text" | "procedural" | "anim_bin"
        self._proc_asset_type: str = "procedural"
        self._proc_asset_path: str = ""
        self._proc_preset_clip: Optional[Dict[str, Any]] = None
        self._anim_t: float = 0.0
        self._static_img_rgb: Optional[np.ndarray] = None
        self._gif_frames: List[np.ndarray] = []
        self._gif_idx: int = 0
        self._is_playing: bool = False
        self._live_3d_enabled: bool = True
        self._applying_interpolated_media: bool = False
        self._base_media_xform: Dict[str, int] = {"scale_x": 100, "scale_y": 100, "offset_x": 0, "offset_y": 0, "rotation": 0}
        self._media_keyframes: List[Dict[str, Any]] = []
        self._media_interp_mode: str = "smooth"  # "smooth" | "hold"
        self._canvas_markings: List[float] = []  # relative seconds [0..dur]
        self._selected_lane_target: Optional[Tuple[str, Any]] = None  # ("mark"|"blocking"|"media", id_or_rel_t)
        self._canvas_undo_stack: List[Dict[str, Any]] = []
        self._canvas_redo_stack: List[Dict[str, Any]] = []
        self._canvas_clipboard: Optional[Dict[str, Any]] = None
        self._restoring_undo: bool = False
        self._custom_blocking_presets: Dict[str, Dict[str, Any]] = self._load_custom_blocking_presets()
        # Timeline Audio Slice Sync State
        self._aud_player = None
        self._aud_out = None
        self._aud_has_source: bool = False
        self._aud_muted: bool = False
        self._aud_timeline_offset: float = 0.0
        self._aud_total_dur: float = 0.0
        self._aud_full_peaks: np.ndarray = np.zeros(0, dtype=np.float32)
        self._play_wall_t0: float = time.perf_counter()
        self._play_rel_t0: float = 0.0
        self._last_aud_seek_wall: float = 0.0
        self._in_play_tick: bool = False
        self._play_timer = QTimer(self)
        self._play_timer.setInterval(20)  # 50 Hz wall-clock synced preview loop
        self._play_timer.timeout.connect(self._on_play_tick)
        # Coalesced video seek timer so dragging Pink In/Out or Cyan Playhead stays 60-120 FPS smooth!
        self._pending_scrub_val: Optional[int] = None
        self._last_seek_frame: int = -1
        self._scrub_seek_timer = QTimer(self)
        self._scrub_seek_timer.setSingleShot(True)
        self._scrub_seek_timer.setInterval(45)
        self._scrub_seek_timer.timeout.connect(self._flush_scrub_seek)

        self.setWindowTitle("MixTrix Canvas Studio [Owner Pro]")
        self.setObjectName("canvasOverlayCard")
        self.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
        self.resize(1320, 800)
        self.setStyleSheet(_V34_MODAL_QSS + """
            QDialog#canvasOverlayCard {
                background-color: #070b14;
                border: 1.5px solid #2b416e;
                border-radius: 14px;
            }
            QFrame#adjCard, QFrame#scrubCard, QFrame#stageWrapCard, QFrame#inspSubCard, QFrame#mediaDeckCard, QFrame#live3dCard {
                background-color: #0b1222;
                border: 1px solid #1e3156;
                border-radius: 10px;
            }
            QFrame#adjCard {
                background-color: transparent;
                border: none;
            }
            QFrame#stageWrapCard {
                background-color: #060a14;
                border: 1px solid #243963;
            }
            QFrame#inspSubCard QLabel, QFrame#live3dCard QLabel { background: transparent; border: none; font-size: 10px; color: #b8cde6; }
            QSlider::groove:horizontal { height: 5px; background: #16223a; border-radius: 2px; }
            QSlider::sub-page:horizontal { background: qlineargradient(x1:0, y1:0, x2:1, y2:0, stop:0 #00c4e8, stop:1 #a855f7); border-radius: 2px; }
            QSlider::handle:horizontal { background: #e6f6ff; border: 1.5px solid #00e5ff; width: 12px; height: 12px; margin: -4px 0; border-radius: 6px; }
        """)

        lay = QVBoxLayout(self)
        lay.setContentsMargins(12, 10, 12, 10)
        lay.setSpacing(8)

        tracks_raw = list(project.tracks or [])
        track_names = [t.name for t in tracks_raw] if tracks_raw else ["Payung 1"]
        track_types = [
            str(getattr(getattr(t, "device_type", None), "value", "umbrella")).lower()
            for t in tracks_raw
        ] if tracks_raw else ["umbrella"]
        self._track_types = track_types
        self._track_names = track_names

        # === 1. TOP STUDIO HEADER BAR ===
        hdr_row = QHBoxLayout()
        hdr_row.setSpacing(8)
        hdr = QLabel("✦ MixTrix Canvas Studio")
        hdr.setStyleSheet("color: #e9d5ff; font-size: 13.5px; font-weight: 800; background: transparent; border: none;")
        hdr_row.addWidget(hdr)

        self.lbl_dev_cnt_pill = QLabel(f"{len(track_names)} Units Active")
        self.lbl_dev_cnt_pill.setStyleSheet(
            "color:#7dd3fc; background:#0f223d; border:1px solid #38bdf8; border-radius:10px; "
            "padding:2px 10px; font-size:9.5px; font-weight:700;"
        )
        hdr_row.addWidget(self.lbl_dev_cnt_pill)

        self.lbl_audio_slice = QLabel("🎵 00:00.0–00:10.0")
        self.lbl_audio_slice.setToolTip("Rentang potongan musik dari Timeline utama (mulai dari posisi garis biru)")
        self.lbl_audio_slice.setStyleSheet(
            "color:#67e8f9; background:#0b1f35; border:1px solid #1d4e78; border-radius:10px; "
            "padding:2px 10px; font-family:Consolas,monospace; font-size:9.5px; font-weight:700;"
        )
        hdr_row.addWidget(self.lbl_audio_slice)
        hdr_row.addStretch()

        self.btn_toggle_live3d = QCheckBox("● Live 3D View")
        self.btn_toggle_live3d.setChecked(True)
        self.btn_toggle_live3d.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.btn_toggle_live3d.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btn_toggle_live3d.setToolTip("Aktif / Matikan Live 3D Stage Mini-Preview (Matikan di laptop spek rendah untuk ekstra FPS)")
        self.btn_toggle_live3d.setStyleSheet(
            "QCheckBox { color:#64748b; background:#0f1c34; border:1px solid #2b4470; border-radius:7px; "
            "padding:4px 10px; font-size:10px; font-weight:700; }"
            "QCheckBox:checked { color:#67e8f9; background:#0c283e; border-color:#00e5ff; }"
            "QCheckBox::indicator { width: 0px; height: 0px; }"
        )
        hdr_row.addWidget(self.btn_toggle_live3d)

        btn_go = QPushButton("✦ Apply to Timeline")
        btn_go.setObjectName("primaryCta")
        btn_go.setFixedHeight(30)
        btn_go.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        btn_go.setCursor(Qt.CursorShape.PointingHandCursor)
        btn_go.setStyleSheet(
            "QPushButton { background: qlineargradient(x1:0,y1:0,x2:1,y2:0, stop:0 #00c4e8, stop:0.5 #7c3aed, stop:1 #db2777); "
            "color:#ffffff; border:1px solid #67e8f9; border-radius:8px; font-size:11px; font-weight:800; padding:4px 14px; }"
            "QPushButton:hover { background: qlineargradient(x1:0,y1:0,x2:1,y2:0, stop:0 #22d3ee, stop:0.5 #8b5cf6, stop:1 #ec4899); border-color:#ffffff; }"
        )
        btn_go.clicked.connect(self._apply)
        hdr_row.addWidget(btn_go)

        btn_cancel = QPushButton("Cancel")
        btn_cancel.setFixedHeight(30)
        btn_cancel.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        btn_cancel.setCursor(Qt.CursorShape.PointingHandCursor)
        btn_cancel.setStyleSheet(
            "QPushButton { background:#141e34; color:#cbd5e1; border:1px solid #283c60; border-radius:8px; padding:4px 12px; font-size:10.5px; font-weight:700; }"
            "QPushButton:hover { border-color:#ef4444; color:#ffffff; background:#45121d; }"
        )
        btn_cancel.clicked.connect(self.reject)
        hdr_row.addWidget(btn_cancel)
        lay.addLayout(hdr_row)

        # === 2. UPPER WORKSPACE (OPSI 2: ICON RAIL + COLLAPSIBLE MEDIA DECK | CANVAS MAPPER | LIVE 3D + CONTROL DOCK) ===
        upper_row = QHBoxLayout()
        upper_row.setSpacing(8)

        # --- LEFT: SLIM VERTICAL ICON RAIL (48px) + COLLAPSIBLE 1-COLUMN MEDIA DECK (196px) ---
        from .vector_icons import make_ui_icon as _mk_ico
        from ..core.i18n import tr as _tr
        from ..core.blocking import FORMATION_PRESETS

        rail_frame = QFrame(self)
        rail_frame.setObjectName("mediaDeckCard")
        rail_frame.setFixedWidth(70)
        rail_lay = QVBoxLayout(rail_frame)
        rail_lay.setContentsMargins(4, 6, 4, 6)
        rail_lay.setSpacing(4)

        self._deck_rail_btns: Dict[str, QToolButton] = {}
        rail_tab_qss = (
            "QToolButton { background:transparent; color:#7d92b5; border:1px solid transparent; border-radius:8px; "
            "padding:4px 1px 3px 1px; font-size:8.5px; font-weight:700; }"
            "QToolButton:hover { background:#131f38; color:#e2e8f0; }"
            "QToolButton:checked { background:qlineargradient(x1:0,y1:0,x2:1,y2:1,stop:0 #0284c7,stop:1 #6d28d9); color:#ffffff; border-color:#38bdf8; }"
        )
        rail_btn_font = QFont("Inter", 8, QFont.Weight.Bold)
        for _tk, _tlbl, _tico in (
            ("images", "Images", "image"),
            ("my_media", "Media", "folder"),
            ("colors", "Colors", "palette"),
            ("anim", "Anim", "sparkle"),
            ("fav", "Fav", "star"),
            ("preset", "Preset", "layers"),
            ("text", "Text", "text"),
        ):
            rb = QToolButton(rail_frame)
            rb.setFont(rail_btn_font)
            rb.setText(_tlbl)
            rb.setIcon(_mk_ico(_tico, 18))
            rb.setIconSize(QSize(18, 18))
            rb.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonTextUnderIcon)
            rb.setCheckable(True)
            rb.setFocusPolicy(Qt.FocusPolicy.NoFocus)
            rb.setCursor(Qt.CursorShape.PointingHandCursor)
            rb.setFixedSize(62, 50)
            rb.setToolTip(f"Tab {_tlbl}")
            rb.setStyleSheet(rail_tab_qss)
            rb.clicked.connect(lambda _chk, k=_tk: self._switch_media_deck_tab(k))
            rail_lay.addWidget(rb)
            self._deck_rail_btns[_tk] = rb
        rail_lay.addStretch(1)

        self.btn_deck_collapse = QPushButton("«")
        self.btn_deck_collapse.setFixedHeight(26)
        self.btn_deck_collapse.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.btn_deck_collapse.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btn_deck_collapse.setToolTip("Lipat / Buka Panel Media Deck")
        self.btn_deck_collapse.setStyleSheet(
            "QPushButton { background:#0d162a; color:#38bdf8; border:1px solid #223862; border-radius:6px; font-size:12px; font-weight:800; padding:0; }"
            "QPushButton:hover { background:#16294a; color:#ffffff; }"
        )
        self.btn_deck_collapse.clicked.connect(self._toggle_media_deck_collapsed)
        rail_lay.addWidget(self.btn_deck_collapse)
        upper_row.addWidget(rail_frame)

        self.media_deck_card = QFrame(self)
        self.media_deck_card.setObjectName("mediaDeckCard")
        self.media_deck_card.setFixedWidth(204)
        md_lay = QVBoxLayout(self.media_deck_card)
        md_lay.setContentsMargins(7, 7, 7, 7)
        md_lay.setSpacing(6)

        md_hdr_row = QHBoxLayout()
        md_hdr_row.setSpacing(4)
        self.lbl_deck_title = QLabel("MEDIA DECK")
        self.lbl_deck_title.setStyleSheet("color:#7dd3fc; font-size:9.5px; font-weight:800; letter-spacing:0.5px; border:none; background:transparent;")
        md_hdr_row.addWidget(self.lbl_deck_title)
        md_hdr_row.addStretch()
        btn_md_close = QPushButton("«")
        btn_md_close.setFixedSize(20, 20)
        btn_md_close.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        btn_md_close.setCursor(Qt.CursorShape.PointingHandCursor)
        btn_md_close.setStyleSheet("QPushButton { background:#0f1930; color:#94a3b8; border:1px solid #223458; border-radius:5px; padding:0; font-size:11px; } QPushButton:hover { color:#38bdf8; }")
        btn_md_close.clicked.connect(self._toggle_media_deck_collapsed)
        md_hdr_row.addWidget(btn_md_close)
        md_lay.addLayout(md_hdr_row)

        # Compatibility file / text mode controls + search/import bar inside Media Deck
        self.deck_search_row_w = QWidget(self.media_deck_card)
        dsr = QHBoxLayout(self.deck_search_row_w)
        dsr.setContentsMargins(0, 0, 0, 0)
        dsr.setSpacing(4)
        self.edit_deck_search = QLineEdit(self.deck_search_row_w)
        self.edit_deck_search.setFocusPolicy(Qt.FocusPolicy.ClickFocus)
        self.edit_deck_search.setPlaceholderText("Search...")
        self.edit_deck_search.setFixedHeight(26)
        self.edit_deck_search.textChanged.connect(self._filter_media_deck_cards)
        self.btn_deck_import = QPushButton("+ Import", self.deck_search_row_w)
        self.btn_deck_import.setFixedHeight(26)
        self.btn_deck_import.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.btn_deck_import.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btn_deck_import.setStyleSheet(
            "QPushButton { background:#112340; color:#7dd3fc; border:1px solid #284b80; border-radius:6px; padding:2px 7px; font-size:9.5px; font-weight:700; }"
            "QPushButton:hover { border-color:#38bdf8; color:#ffffff; }"
        )
        self.btn_deck_import.clicked.connect(self._import_into_deck)
        dsr.addWidget(self.edit_deck_search, 1)
        dsr.addWidget(self.btn_deck_import)
        md_lay.addWidget(self.deck_search_row_w)

        self.btn_pick = QPushButton("Browse MP4 / GIF / Image...", self.media_deck_card)
        self.btn_pick.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.btn_pick.setFixedHeight(25)
        self.btn_pick.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btn_pick.setStyleSheet(
            "QPushButton { background:#080e1c; color:#cbd5e1; border:1px solid #21345a; border-radius:6px; padding:2px 8px; font-size:9.5px; font-weight:600; text-align:left; }"
            "QPushButton:hover { border-color:#38bdf8; color:#ffffff; }"
        )
        self.btn_pick.clicked.connect(self._pick_file)
        md_lay.addWidget(self.btn_pick)

        # Scrollable 1-column Media Deck grid
        self.deck_scroll = QScrollArea(self.media_deck_card)
        self.deck_scroll.setWidgetResizable(True)
        self.deck_scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.deck_scroll.setStyleSheet("QScrollArea { background:transparent; border:none; }")
        self.deck_container = QWidget()
        self.deck_container.setStyleSheet("background:transparent;")
        self.deck_vbox = QVBoxLayout(self.deck_container)
        self.deck_vbox.setContentsMargins(0, 0, 2, 0)
        self.deck_vbox.setSpacing(6)
        self.deck_vbox.addStretch(1)
        self.deck_scroll.setWidget(self.deck_container)
        md_lay.addWidget(self.deck_scroll, 1)

        # Motion Text / Image FX Controls panel inside Media Deck (shown when Text tab or static image selected!)
        self.anim_ctrl_row_w = QWidget(self.media_deck_card)
        gt_lay = QVBoxLayout(self.anim_ctrl_row_w)
        gt_lay.setContentsMargins(0, 2, 0, 0)
        gt_lay.setSpacing(5)
        self.lbl_txt_in = QLabel("Motion Text Banner:")
        self.lbl_txt_in.setStyleSheet("color:#93c5fd; font-size:9.5px; font-weight:700; border:none; background:transparent;")
        self.input_giant_text = QLineEdit("MixTrix SHOW")
        self.input_giant_text.setPlaceholderText("Enter stage banner text...")
        self.input_giant_text.textChanged.connect(self._on_anim_settings_changed)
        self.combo_giant_color = QComboBox()
        self.combo_giant_color.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.combo_giant_color.addItem("Rainbow Spectrum", "rainbow")
        self.combo_giant_color.addItem("Neon Cyan", "cyan")
        self.combo_giant_color.addItem("Electric Magenta", "magenta")
        self.combo_giant_color.addItem("Solar Gold", "gold")
        self.combo_giant_color.addItem("Pure White", "white")
        self.combo_giant_color.addItem("Blaze Orange", "fire")
        self.combo_giant_color.currentIndexChanged.connect(self._on_anim_settings_changed)
        self.lbl_anim_in = QLabel("Motion FX:")
        self.lbl_anim_in.setStyleSheet("color:#93c5fd; font-size:9.5px; font-weight:700; border:none; background:transparent;")
        self.combo_canvas_anim = QComboBox()
        self.combo_canvas_anim.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        for _lbl, _key in (
            ("Static", "none"),
            ("Shatter Assemble", "assemble"),
            ("Shatter Burst", "shatter_out"),
            ("Morph Shatter Loop", "assemble_loop"),
            ("Flow Left → Right", "scroll_lr"),
            ("Flow Right → Left", "scroll_rl"),
            ("Slide Reveal X", "slide_in_l"),
            ("Rise Reveal Y", "slide_in_up"),
            ("Zoom Pop", "zoom_in"),
            ("Beat Pulse", "pulse"),
            ("Liquid Wave", "wave"),
            ("Center Split", "curtain"),
            ("Cyber Laser Sweep", "laser_scan"),
            ("RGB Glitch", "glitch"),
            ("Vortex Spin", "spin_in"),
            ("Prism Shimmer", "rainbow_shimmer"),
        ):
            self.combo_canvas_anim.addItem(_lbl, _key)
        self.combo_canvas_anim.currentIndexChanged.connect(self._on_anim_settings_changed)
        gt_lay.addWidget(self.lbl_txt_in)
        gt_lay.addWidget(self.input_giant_text)
        gt_lay.addWidget(self.combo_giant_color)
        gt_lay.addWidget(self.lbl_anim_in)
        gt_lay.addWidget(self.combo_canvas_anim)
        self.anim_ctrl_row_w.setVisible(False)
        md_lay.addWidget(self.anim_ctrl_row_w)

        # Hidden mode toggles preserved for API compatibility
        self.btn_mode_file = QPushButton("Media File", self.media_deck_card)
        self.btn_mode_file.setCheckable(True)
        self.btn_mode_file.setChecked(True)
        self.btn_mode_file.setVisible(False)
        self.btn_mode_file.clicked.connect(lambda: self._set_source_mode("file"))
        self.btn_mode_text = QPushButton("Motion Text", self.media_deck_card)
        self.btn_mode_text.setCheckable(True)
        self.btn_mode_text.setVisible(False)
        self.btn_mode_text.clicked.connect(lambda: self._set_source_mode("text"))

        self._active_deck_cat: str = "anim"
        self._deck_cards_cache: Dict[str, List[Any]] = {}
        upper_row.addWidget(self.media_deck_card)

        # --- CENTER: WIDE CANVAS MAPPER VIEWPORT + FLOATING MINI ACTION BAR ---
        center_col = QVBoxLayout()
        center_col.setSpacing(6)
        stage_wrap = QFrame(self)
        stage_wrap.setObjectName("stageWrapCard")
        sw_lay = QVBoxLayout(stage_wrap)
        sw_lay.setContentsMargins(4, 4, 4, 5)
        sw_lay.setSpacing(4)

        self.preview = _CanvasMapPreviewWidget(track_names, self, track_types=track_types)
        self.preview.on_positions_dragged = self._on_preview_positions_dragged
        self.preview.on_media_pan_zoom = self._on_preview_media_pan_zoom
        self.preview.on_media_rotation_set = lambda deg: self.slider_rot.setValue(max(-180, min(180, int(deg)))) if hasattr(self, "slider_rot") else None
        self.preview.on_request_auto_keyframe = self._auto_keyframe_for_drag
        self.preview.on_drag_started = self._push_canvas_undo
        sw_lay.addWidget(self.preview, 1)

        # Sleek Floating Action Pill inside Bottom of Viewport (Blocking Preset Dropdown + Save Preset + Viewport Tools)
        vp_bar = QHBoxLayout()
        vp_bar.setContentsMargins(6, 0, 6, 1)
        vp_bar.setSpacing(5)
        vp_bar.addStretch()
        vp_btn_qss = (
            "QPushButton { background:#0c1528; color:#cbd5e1; border:1px solid #22365d; border-radius:6px; "
            "padding:3px 9px; font-size:9.5px; font-weight:700; } "
            "QPushButton:hover { border-color:#38bdf8; color:#ffffff; background:#14223e; }"
        )

        self.combo_blocking_preset = QComboBox(self)
        self.combo_blocking_preset.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.combo_blocking_preset.setFixedHeight(25)
        self.combo_blocking_preset.setMinimumWidth(148)
        self.combo_blocking_preset.setToolTip("Pilih Preset Blocking Panggung (bawaan atau preset tersimpan)")
        self.combo_blocking_preset.setStyleSheet(
            "QComboBox { background:#0c1528; color:#e0f2fe; border:1px solid #264878; border-radius:6px; "
            "padding:2px 8px; font-size:9.5px; font-weight:700; }"
            "QComboBox:hover { border-color:#38bdf8; }"
        )
        self._populate_blocking_preset_combo()
        self.combo_blocking_preset.activated.connect(self._on_blocking_preset_chosen)
        vp_bar.addWidget(self.combo_blocking_preset)

        self.btn_save_blocking_preset = QPushButton("💾 Save Preset", self)
        self.btn_save_blocking_preset.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.btn_save_blocking_preset.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btn_save_blocking_preset.setToolTip("Simpan susunan Blocking saat ini sebagai Preset kustom")
        self.btn_save_blocking_preset.setStyleSheet(
            "QPushButton { background:#102542; color:#7dd3fc; border:1px solid #2b548a; border-radius:6px; "
            "padding:3px 9px; font-size:9.5px; font-weight:700; }"
            "QPushButton:hover { background:#183760; color:#ffffff; border-color:#38bdf8; }"
        )
        self.btn_save_blocking_preset.clicked.connect(self._prompt_save_custom_blocking_preset)
        vp_bar.addWidget(self.btn_save_blocking_preset)

        self.btn_del_blocking_preset = QPushButton("✕", self)
        self.btn_del_blocking_preset.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.btn_del_blocking_preset.setFixedSize(24, 24)
        self.btn_del_blocking_preset.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btn_del_blocking_preset.setToolTip("Hapus Custom Blocking Preset yang sedang dipilih")
        self.btn_del_blocking_preset.setStyleSheet(
            "QPushButton { background:#23111c; color:#fda4af; border:1px solid #7f1d3a; border-radius:6px; font-size:10px; font-weight:800; padding:0; }"
            "QPushButton:hover { background:#4c1528; color:#ffffff; border-color:#fb7185; }"
        )
        self.btn_del_blocking_preset.setVisible(False)
        self.btn_del_blocking_preset.clicked.connect(self._delete_selected_custom_blocking_preset)
        vp_bar.addWidget(self.btn_del_blocking_preset)

        self.chk_canvas_magnet = QCheckBox("🧲 Magnet")
        self.chk_canvas_magnet.setChecked(True)
        self.chk_canvas_magnet.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.chk_canvas_magnet.setCursor(Qt.CursorShape.PointingHandCursor)
        self.chk_canvas_magnet.setToolTip("Magnetic Snap to Stage Center & Peer Units (Hold Alt to bypass)")
        self.chk_canvas_magnet.setStyleSheet(
            "QCheckBox { color:#94a3b8; background:#0c1528; border:1px solid #22365d; border-radius:6px; padding:3px 9px; font-size:9.5px; font-weight:700; }"
            "QCheckBox:checked { color:#fde047; background:#2b2108; border-color:#eab308; }"
            "QCheckBox::indicator { width: 0px; height: 0px; }"
        )
        self.chk_canvas_magnet.toggled.connect(self._on_canvas_magnet_toggled)
        vp_bar.addWidget(self.chk_canvas_magnet)

        self.chk_mirror = QCheckBox("⇄ Mirror")
        self.chk_mirror.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.chk_mirror.setCursor(Qt.CursorShape.PointingHandCursor)
        self.chk_mirror.setToolTip("Mirror visual canvas symmetrically across center axis")
        self.chk_mirror.setStyleSheet(
            "QCheckBox { color:#bae6fd; background:#0c1528; border:1px solid #22365d; border-radius:6px; padding:3px 9px; font-size:9.5px; font-weight:700; }"
            "QCheckBox:checked { color:#ffffff; background:#163059; border-color:#38bdf8; }"
            "QCheckBox::indicator { width: 0px; height: 0px; }"
        )
        self.chk_mirror.toggled.connect(self._on_transform_changed)
        vp_bar.addWidget(self.chk_mirror)

        btn_reset = QPushButton("↺ Reset")
        btn_reset.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        btn_reset.setCursor(Qt.CursorShape.PointingHandCursor)
        btn_reset.setStyleSheet(vp_btn_qss)
        btn_reset.clicked.connect(self._reset_adjustments)
        vp_bar.addWidget(btn_reset)

        self.btn_fit_umbrellas = QPushButton("🎯 Auto-Fit")
        self.btn_fit_umbrellas.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.btn_fit_umbrellas.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btn_fit_umbrellas.setToolTip("1-Click Smart Frame: Lock media scale & pan onto active formation")
        self.btn_fit_umbrellas.setStyleSheet(
            "QPushButton { background:#271342; color:#e9d5ff; border:1px solid #a855f7; border-radius:6px; padding:3px 10px; font-size:9.5px; font-weight:800; }"
            "QPushButton:hover { background:#3b1c63; color:#ffffff; border-color:#e879f9; }"
        )
        self.btn_fit_umbrellas.clicked.connect(lambda: self._quick_align("fit"))
        vp_bar.addWidget(self.btn_fit_umbrellas)
        vp_bar.addStretch()
        sw_lay.addLayout(vp_bar)
        center_col.addWidget(stage_wrap, 1)
        upper_row.addLayout(center_col, 1)

        # --- RIGHT SPLIT COLUMN (304px): LIVE 3D STAGE PREVIEW + CONTROL DOCK ---
        right_col = QVBoxLayout()
        right_col.setSpacing(7)

        self.live3d_card = QFrame(self)
        self.live3d_card.setObjectName("live3dCard")
        self.live3d_card.setFixedWidth(306)
        l3d_lay = QVBoxLayout(self.live3d_card)
        l3d_lay.setContentsMargins(7, 6, 7, 6)
        l3d_lay.setSpacing(4)

        l3d_hdr = QHBoxLayout()
        l3d_hdr.setSpacing(5)
        lbl_l3d = QLabel("● LIVE 3D STAGE PREVIEW")
        lbl_l3d.setStyleSheet("color:#38bdf8; font-size:9px; font-weight:800; letter-spacing:0.4px; border:none; background:transparent;")
        l3d_hdr.addWidget(lbl_l3d)
        l3d_hdr.addStretch()
        btn_cam_rst = QPushButton("Reset Cam")
        btn_cam_rst.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        btn_cam_rst.setCursor(Qt.CursorShape.PointingHandCursor)
        btn_cam_rst.setStyleSheet("QPushButton { background:#0d172c; color:#94a3b8; border:1px solid #21345a; border-radius:5px; padding:1px 6px; font-size:8.5px; font-weight:700; } QPushButton:hover { color:#38bdf8; }")
        l3d_hdr.addWidget(btn_cam_rst)
        l3d_lay.addLayout(l3d_hdr)

        try:
            from .stage_3d_view import Stage3DCanvas
            self.live_3d_canvas = Stage3DCanvas(self.live3d_card)
            self.live_3d_canvas.setMinimumSize(180, 120)
            self.live_3d_canvas.setFixedHeight(168)
            self.live_3d_canvas.show_labels = False
            self.live_3d_canvas.show_hud_hint = False
            self.live_3d_canvas.set_camera_preset("front")
            btn_cam_rst.clicked.connect(
                lambda: (
                    setattr(self.live_3d_canvas, "_user_orbited_cam", False),
                    self.live_3d_canvas.set_camera_preset("front"),
                )
            )
            l3d_lay.addWidget(self.live_3d_canvas)
        except Exception:
            self.live_3d_canvas = None
        self.btn_toggle_live3d.toggled.connect(self._on_live3d_toggled)
        right_col.addWidget(self.live3d_card)

        # Bottom-Right: Control Dock (Device Groups + Formation + Scale & Motion)
        adj_card = QFrame(self)
        adj_card.setObjectName("inspSubCard")
        adj_card.setFixedWidth(306)
        cdock_scroll = QScrollArea(adj_card)
        cdock_scroll.setWidgetResizable(True)
        cdock_scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        cdock_scroll.setStyleSheet("QScrollArea { background:transparent; border:none; }")
        cdock_inner = QWidget()
        cdock_inner.setStyleSheet("background:transparent;")
        adj_lay = QVBoxLayout(cdock_inner)
        adj_lay.setContentsMargins(9, 8, 9, 8)
        adj_lay.setSpacing(6)

        lbl_cd = QLabel("CONTROL DOCK")
        lbl_cd.setStyleSheet("color:#7dd3fc; font-size:9px; font-weight:800; letter-spacing:0.5px; border:none; background:transparent;")
        adj_lay.addWidget(lbl_cd)

        # Device Group Divider Checkboxes (Payung vs Leviwand — 2-way synced with Timeline Headers!)
        self._group_master_cbs: Dict[str, QCheckBox] = {}
        self.dev_checkboxes: List[QCheckBox] = [QCheckBox() for _ in track_names]
        for cb_init, t_nm in zip(self.dev_checkboxes, track_names):
            cb_init.setChecked(True)
            cb_init.setFocusPolicy(Qt.FocusPolicy.NoFocus)
            cb_init.setCursor(Qt.CursorShape.PointingHandCursor)
            cb_init.setToolTip(f"{t_nm} (Toggle Canvas Active)")

        grp_defs = [
            ("umbrella", "☂️ PAYUNG", "#38bdf8", [i for i, dt in enumerate(track_types) if dt in ("umbrella", "umbrella_v1")]),
            ("costume", "🦺 KOSTUM LED", "#fbbf24", [i for i, dt in enumerate(track_types) if dt == "costume"]),
            ("leviwand", "🥢 LEVIWAND", "#c084fc", [i for i, dt in enumerate(track_types) if dt == "leviwand"]),
        ]
        for g_key, g_title, g_col, g_indices in grp_defs:
            if not g_indices:
                continue
            g_box = QFrame(cdock_inner)
            g_box.setStyleSheet(f"QFrame {{ background:#081020; border:1px solid #1e335a; border-radius:7px; }}")
            gb_l = QVBoxLayout(g_box)
            gb_l.setContentsMargins(7, 5, 7, 5)
            gb_l.setSpacing(4)
            mcb = QCheckBox(f"{g_title} ({len(g_indices)}/{len(g_indices)})")
            mcb.setChecked(True)
            mcb.setFocusPolicy(Qt.FocusPolicy.NoFocus)
            mcb.setCursor(Qt.CursorShape.PointingHandCursor)
            mcb.setStyleSheet(
                f"QCheckBox {{ color:{g_col}; font-size:9.5px; font-weight:800; background:transparent; border:none; spacing:5px; }}"
            )
            mcb.clicked.connect(lambda chk, k=g_key: self._on_device_group_toggled(k, chk))
            gb_l.addWidget(mcb)
            self._group_master_cbs[g_key] = mcb

            u_grid = QGridLayout()
            u_grid.setHorizontalSpacing(4)
            u_grid.setVerticalSpacing(4)
            for pos_i, d_idx in enumerate(g_indices):
                cb = self.dev_checkboxes[d_idx]
                cb.setText(f"{d_idx+1:02d}")
                cb.setStyleSheet(
                    "QCheckBox { color:#64748b; background:#091122; border:1px solid #1d2e4e; border-radius:5px; "
                    "padding:2px 0px; font-family:Consolas,monospace; font-size:9px; font-weight:800; min-width:34px; }"
                    f"QCheckBox:checked {{ color:#ffffff; background:#122b4e; border:1px solid {g_col}; }}"
                    "QCheckBox::indicator { width: 0px; height: 0px; }"
                )
                cb.toggled.connect(self._on_active_devices_changed)
                u_grid.addWidget(cb, pos_i // 6, pos_i % 6)
            gb_l.addLayout(u_grid)
            adj_lay.addWidget(g_box)

        # Formation & Duration Row
        self.combo_layout = QComboBox(cdock_inner)
        self.combo_layout.setVisible(False)
        self.combo_layout.addItem("● Live 3D Sync", "stage_blocking")
        for _leg_k in ("row", "grid2", "v_shape", "v_inv", "arc", "circle", "diagonal"):
            self.combo_layout.addItem(_leg_k, _leg_k)

        form_row = QHBoxLayout()
        form_row.setSpacing(6)
        lbl_cd_dur = QLabel("Durasi Canvas:")
        lbl_cd_dur.setStyleSheet("color:#94a3b8; font-size:9.5px; font-weight:700; border:none; background:transparent;")

        self.spin_dur = QDoubleSpinBox(cdock_inner)
        self.spin_dur.setFocusPolicy(Qt.FocusPolicy.ClickFocus)
        self.spin_dur.setRange(0.5, 300.0)
        self.spin_dur.setValue(10.0)
        self.spin_dur.setSuffix(" s")
        self.spin_dur.setFixedHeight(26)
        self.spin_dur.setFixedWidth(92)
        self.spin_dur.valueChanged.connect(self._on_spin_dur_changed)
        form_row.addWidget(lbl_cd_dur)
        form_row.addStretch(1)
        form_row.addWidget(self.spin_dur)
        adj_lay.addLayout(form_row)

        def _compact_slider_row(lbl_text: str, lo: int, hi: int, val: int, suf: str, cb_fn):
            r = QHBoxLayout()
            r.setSpacing(6)
            lt = QLabel(lbl_text)
            lt.setFixedWidth(70)
            sl = QSlider(Qt.Orientation.Horizontal)
            sl.setRange(lo, hi)
            sl.setValue(val)
            sl.setFocusPolicy(Qt.FocusPolicy.NoFocus)
            lv = QLabel(f"{val}{suf}")
            lv.setFixedWidth(40)
            lv.setAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
            lv.setStyleSheet("color:#38bdf8; font-family:Consolas,monospace; font-size:9.5px; font-weight:700;")
            sl.valueChanged.connect(cb_fn)
            r.addWidget(lt)
            r.addWidget(sl, 1)
            r.addWidget(lv)
            return r, sl, lv

        self._syncing_zoom_sliders = False
        w_zm, self.slider_zoom, self.lbl_zoom = _compact_slider_row("Media Zoom", 5, 1000, 100, "%", self._on_unified_zoom_changed)
        w_pk, self.slider_peek, self.lbl_peek = _compact_slider_row("Backdrop", 0, 60, 24, "%", self._on_transform_changed)
        for _sr in (w_zm, w_pk):
            adj_lay.addLayout(_sr)

        self.btn_adv_toggle = QPushButton("+ Fine Tune (Scale, Pan & Rotate)")
        self.btn_adv_toggle.setCheckable(True)
        self.btn_adv_toggle.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.btn_adv_toggle.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btn_adv_toggle.setStyleSheet(
            "QPushButton { background:#081020; color:#93c5fd; border:1px solid #1d3258; border-radius:6px; "
            "padding:3px 8px; font-size:9.5px; font-weight:700; text-align:left; }"
            "QPushButton:hover { border-color:#38bdf8; color:#e0f2fe; }"
        )
        adj_lay.addWidget(self.btn_adv_toggle)

        self.adv_xform_box = QWidget(cdock_inner)
        ax_lay = QVBoxLayout(self.adv_xform_box)
        ax_lay.setContentsMargins(0, 1, 0, 0)
        ax_lay.setSpacing(3)
        r_sx, self.slider_sx, self.lbl_sx = _compact_slider_row("Scale X", 5, 1000, 100, "%", self._on_transform_changed)
        r_sy, self.slider_sy, self.lbl_sy = _compact_slider_row("Scale Y", 5, 1000, 100, "%", self._on_transform_changed)
        r_ox, self.slider_ox, self.lbl_ox = _compact_slider_row("Pan X", -200, 200, 0, "%", self._on_transform_changed)
        r_oy, self.slider_oy, self.lbl_oy = _compact_slider_row("Pan Y", -200, 200, 0, "%", self._on_transform_changed)
        r_rot, self.slider_rot, self.lbl_rot = _compact_slider_row("Rotate", -180, 180, 0, "°", self._on_transform_changed)
        for _ar in (r_sx, r_sy, r_ox, r_oy, r_rot):
            ax_lay.addLayout(_ar)
        self.adv_xform_box.setVisible(False)
        adj_lay.addWidget(self.adv_xform_box)

        def _toggle_adv_box(checked: bool):
            self.adv_xform_box.setVisible(checked)
            self.btn_adv_toggle.setText(
                ("− Hide Fine Tune" if checked else "+ Fine Tune (Scale, Pan & Rotate)")
            )

        self.btn_adv_toggle.toggled.connect(_toggle_adv_box)
        for _sl_u in (self.slider_zoom, self.slider_peek, self.slider_sx, self.slider_sy, self.slider_ox, self.slider_oy, self.slider_rot):
            _sl_u.sliderPressed.connect(self._push_canvas_undo)
        adj_lay.addStretch(1)

        cdock_scroll.setWidget(cdock_inner)
        dock_wrap_l = QVBoxLayout(adj_card)
        dock_wrap_l.setContentsMargins(0, 0, 0, 0)
        dock_wrap_l.addWidget(cdock_scroll)
        right_col.addWidget(adj_card, 1)

        # Keep Live Blocking Sync always enabled under the hood
        self.chk_live_blocking_sync = QCheckBox(self)
        self.chk_live_blocking_sync.setChecked(True)
        self.chk_live_blocking_sync.setVisible(False)

        upper_row.addLayout(right_col)
        lay.addLayout(upper_row, 1)

        # === 3. LOWER SECTION (100% FULL EDGE-TO-EDGE WIDTH — 1:1 TIMELINE!) ===
        class _CanvasPinkScrubber(QWidget):
            sliderMoved = Signal(int)        # 0..1000 playhead
            rangeChanged = Signal(int, int)  # in_val (0..1000), out_val (0..1000)
            sliderReleased = Signal()
            addBlockingKfClicked = Signal()
            addMediaKfClicked = Signal()
            laneItemClicked = Signal(str, int)  # ("mark"|"blocking"|"media"|"none", index)
            itemDragStarted = Signal()
            itemMoved = Signal(str, int, int)   # ("mark"|"blocking"|"blocking_resize_r"|"blocking_resize_l"|"media", index, new_val)
            groupToggled = Signal(str, bool)    # ("umbrella"|"leviwand", new_checked)
            unitToggled = Signal(int, bool)     # (track_idx, new_checked)
            contextMenuRequested = Signal(object, int)  # (globalPos, timeline_val)

            def __init__(self_s, parent=None):
                super().__init__(parent)
                self_s.setFixedHeight(192)
                self_s.setMouseTracking(True)
                self_s._hdr_w = 166.0
                self_s._min = 0
                self_s._max = 1000
                self_s._val = 0
                self_s._in_val = 0
                self_s._out_val = 1000
                self_s._cur_sec_txt = "00:00.0"
                self_s._t_origin_sec: float = 0.0
                self_s._dur_sec: float = 10.0
                self_s._zoom_mult: float = 1.0
                self_s._scroll_u: float = 0.0
                self_s._track_scroll_px: float = 0.0
                self_s._track_types: List[str] = []
                self_s._track_names: List[str] = []
                self_s._active_flags: List[bool] = []
                self_s._media_title: str = "Canvas Media"
                self_s._blocking_blocks: List[Tuple[int, int, str, str]] = []  # [(v0, v1, name, id)]
                self_s._audio_peaks: np.ndarray = np.zeros(0, dtype=np.float32)
                self_s._markings: List[Tuple[int, str, float]] = []
                self_s._yellow_kfs: List[Any] = []
                self_s._yellow_trans: List[Tuple[int, int]] = []
                self_s._active_kf_val: Optional[int] = None
                self_s._media_kfs: List[Tuple[int, str, str]] = []
                self_s._active_media_kf_val: Optional[int] = None
                self_s._media_interp: str = "smooth"
                self_s._selected_kind: Optional[str] = None
                self_s._selected_val: Optional[int] = None
                self_s._drag_mode = None
                self_s._drag_item_kind: Optional[str] = None
                self_s._drag_item_idx: int = -1
                self_s._drag_item_id: str = ""
                self_s._drag_grab_offset_val: int = 0
                self_s._drag_item_orig_val: int = 0
                self_s._drag_item_undo_pending: bool = False
                self_s._hover_mode = None
                self_s._hover_add_btn = None
                self_s._rect_add_blk = QRectF()
                self_s._rect_add_med = QRectF()
                self_s._group_hit_rects: List[Tuple[QRectF, str, bool]] = []
                self_s._unit_hit_rects: List[Tuple[QRectF, int, bool]] = []

            def minimum(self_s) -> int: return self_s._min
            def maximum(self_s) -> int: return self_s._max
            def setRange(self_s, lo: int, hi: int):
                self_s._min, self_s._max = int(lo), max(int(lo) + 1, int(hi))
                self_s.update()
            def value(self_s) -> int: return self_s._val
            def trimRange(self_s) -> Tuple[int, int]: return (self_s._in_val, self_s._out_val)
            def setValue(self_s, v: int):
                self_s._val = max(self_s._min, min(self_s._max, int(v)))
                # Auto-scroll viewport horizontally if zoomed in and playhead exits view
                if self_s._zoom_mult > 1.01:
                    u = (self_s._val - self_s._min) / float(self_s._max - self_s._min)
                    vis_span = 1.0 / self_s._zoom_mult
                    if u < self_s._scroll_u + 0.04 * vis_span:
                        self_s._scroll_u = max(0.0, u - 0.10 * vis_span)
                    elif u > self_s._scroll_u + 0.96 * vis_span:
                        self_s._scroll_u = min(1.0 - vis_span, u - 0.88 * vis_span)
                self_s.update()
            def setPlayheadLabel(self_s, txt: str):
                if self_s._cur_sec_txt != txt:
                    self_s._cur_sec_txt = txt
                    self_s.update()
            def inValue(self_s) -> int: return self_s._in_val
            def outValue(self_s) -> int: return self_s._out_val
            def setTrimRange(self_s, in_v: int, out_v: int):
                iv = max(self_s._min, min(self_s._max - 5, int(in_v)))
                ov = max(iv + 5, min(self_s._max, int(out_v)))
                self_s._in_val, self_s._out_val = iv, ov
                self_s.update()
            def setZoom(self_s, zoom_mult: float):
                zm = max(1.0, min(12.0, float(zoom_mult)))
                u = (self_s._val - self_s._min) / float(max(1, self_s._max - self_s._min))
                vis = 1.0 / zm
                self_s._zoom_mult = zm
                self_s._scroll_u = max(0.0, min(1.0 - vis, u - vis * 0.5))
                self_s.update()
            def setTracksModel(self_s, track_types: List[str], track_names: List[str], active_flags: List[bool], media_title: str):
                self_s._track_types = list(track_types or [])
                self_s._track_names = list(track_names or [])
                self_s._active_flags = list(active_flags or [])
                self_s._media_title = str(media_title or "Canvas Media")
                self_s.update()
            def setTimelineMeta(self_s, t_origin_sec: float, dur_sec: float, blocking_blocks: Optional[List[Tuple[int, int, str]]] = None):
                self_s._t_origin_sec = float(t_origin_sec)
                self_s._dur_sec = max(0.2, float(dur_sec))
                if blocking_blocks is not None:
                    self_s._blocking_blocks = list(blocking_blocks)
                self_s.update()
            def setAudioPeaks(self_s, peaks: np.ndarray):
                self_s._audio_peaks = peaks if peaks is not None else np.zeros(0, dtype=np.float32)
                self_s.update()
            def setMarkings(self_s, marks: List[Tuple[int, str, float]]):
                self_s._markings = list(marks or [])
                self_s.update()
            def setYellowKeyframes(
                self_s,
                kfs: List[Tuple[int, str]],
                active_val: Optional[int] = None,
                transitions: Optional[List[Tuple[int, int]]] = None,
            ):
                self_s._yellow_kfs = list(kfs or [])
                self_s._yellow_trans = list(transitions or [])
                self_s._active_kf_val = active_val
                self_s.update()
            def setActiveYellowKeyframe(self_s, active_val: Optional[int]):
                if self_s._active_kf_val != active_val:
                    self_s._active_kf_val = active_val
                    self_s.update()
            def setMediaKeyframes(
                self_s,
                kfs: List[Tuple[int, str, str]],
                active_val: Optional[int] = None,
                interp_mode: str = "smooth",
            ):
                self_s._media_kfs = list(kfs or [])
                self_s._active_media_kf_val = active_val
                self_s._media_interp = interp_mode or "smooth"
                self_s.update()
            def setActiveMediaKeyframe(self_s, active_val: Optional[int]):
                if self_s._active_media_kf_val != active_val:
                    self_s._active_media_kf_val = active_val
                    self_s.update()
            def setSelectedItem(self_s, kind: Optional[str], val: Optional[int]):
                self_s._selected_kind = kind
                self_s._selected_val = val
                self_s.update()

            def _track_left(self_s) -> float:
                return self_s._hdr_w + 8.0
            def _track_right(self_s) -> float:
                return max(self_s._track_left() + 20.0, float(self_s.width()) - 8.0)

            def _val_to_x(self_s, v: int) -> float:
                x0 = self_s._track_left()
                span = max(1.0, self_s._track_right() - x0)
                u = (v - self_s._min) / float(self_s._max - self_s._min)
                u_view = (u - self_s._scroll_u) * self_s._zoom_mult
                return x0 + u_view * span

            def _x_to_val(self_s, x: float) -> int:
                x0 = self_s._track_left()
                span = max(1.0, self_s._track_right() - x0)
                u_view = (x - x0) / span
                u = max(0.0, min(1.0, self_s._scroll_u + u_view / max(1.0, self_s._zoom_mult)))
                return int(round(self_s._min + u * (self_s._max - self_s._min)))

            def _audio_y_top(self_s) -> float:
                return float(self_s.height()) - 32.0

            def _hit_mode(self_s, x: float, y: float) -> str:
                if y >= self_s._audio_y_top() - 2.0:
                    xi = self_s._val_to_x(self_s._in_val)
                    xo = self_s._val_to_x(self_s._out_val)
                    di = abs(x - xi)
                    do = abs(x - xo)
                    if di <= 9.0 and di <= do:
                        return "in"
                    if do <= 9.0:
                        return "out"
                return "playhead"

            def _build_device_rows(self_s):
                rows = []
                for g_key, g_title, g_col in (("umbrella", "☂️ PAYUNG", "#38bdf8"), ("leviwand", "🥢 LEVIWAND", "#c084fc")):
                    idxs = [i for i, dt in enumerate(self_s._track_types) if (dt in ("umbrella", "umbrella_v1") if g_key == "umbrella" else dt == g_key)]
                    if not idxs:
                        continue
                    act_cnt = sum(1 for i in idxs if (i >= len(self_s._active_flags) or self_s._active_flags[i]))
                    all_on = (act_cnt == len(idxs))
                    rows.append(("group", g_key, g_title, g_col, all_on, act_cnt, len(idxs)))
                    for i in idxs:
                        nm = self_s._track_names[i] if i < len(self_s._track_names) else f"Unit {i+1}"
                        on_i = (i >= len(self_s._active_flags) or self_s._active_flags[i])
                        rows.append(("unit", i, nm, g_col, on_i, 0, 0))
                return rows

            def wheelEvent(self_s, ev):
                dy = ev.angleDelta().y()
                if ev.modifiers() & Qt.KeyboardModifier.ControlModifier:
                    new_z = max(1.0, min(12.0, self_s._zoom_mult * (1.2 if dy > 0 else 0.83)))
                    self_s.setZoom(new_z)
                    ev.accept()
                    return
                if ev.modifiers() & Qt.KeyboardModifier.ShiftModifier and self_s._zoom_mult > 1.01:
                    vis = 1.0 / self_s._zoom_mult
                    step = (-0.12 if dy > 0 else 0.12) * vis
                    self_s._scroll_u = max(0.0, min(1.0 - vis, self_s._scroll_u + step))
                    self_s.update()
                    ev.accept()
                    return
                rows = self_s._build_device_rows()
                total_h = len(rows) * 19.0
                dev_top, dev_bot = 68.0, self_s._audio_y_top() - 2.0
                max_scroll = max(0.0, total_h - max(1.0, dev_bot - dev_top))
                if max_scroll > 0.0:
                    self_s._track_scroll_px = max(0.0, min(max_scroll, self_s._track_scroll_px - (dy / 120.0) * 26.0))
                    self_s.update()
                    ev.accept()
                    return
                super().wheelEvent(ev)

            def paintEvent(self_s, ev):
                iw, ih = max(2, int(self_s.width())), max(2, int(self_s.height()))
                dpr = max(1.0, float(self_s.devicePixelRatioF()))
                pw, ph = max(2, int(round(iw * dpr))), max(2, int(round(ih * dpr)))
                w, h = float(iw), float(ih)
                hw = self_s._hdr_w
                tx0 = self_s._track_left()
                tw = max(12.0, self_s._track_right() - tx0)
                y_ruler, h_ruler = 2.0, 20.0
                y_blk, h_blk = 23.0, 21.0
                y_mot, h_mot = 45.0, 21.0
                y_dev_top = 67.0
                y_aud = self_s._audio_y_top()
                h_aud = 29.0
                y_dev_bot = max(y_dev_top + 10.0, y_aud - 2.0)

                bg_sig = (
                    iw, ih, round(dpr, 2), bool(self_s.isEnabled()),
                    self_s._in_val, self_s._out_val,
                    round(self_s._t_origin_sec, 2), round(self_s._dur_sec, 2),
                    round(self_s._zoom_mult, 2), round(self_s._scroll_u, 4), round(self_s._track_scroll_px, 1),
                    tuple(self_s._track_types), tuple(self_s._active_flags), self_s._media_title,
                    id(self_s._audio_peaks), tuple(self_s._blocking_blocks),
                    tuple(self_s._yellow_kfs), tuple(self_s._yellow_trans), self_s._active_kf_val,
                    tuple(self_s._media_kfs), self_s._active_media_kf_val, self_s._media_interp,
                    tuple(self_s._markings), self_s._selected_kind, self_s._selected_val,
                    self_s._hover_add_btn, self_s._hover_mode, self_s._drag_mode,
                )
                tl_qimg = getattr(self_s, "_tl_bg_qimg", None)
                if getattr(self_s, "_tl_bg_sig", None) != bg_sig or tl_qimg is None:
                    if tl_qimg is None or tl_qimg.width() != pw or tl_qimg.height() != ph:
                        tl_qimg = QImage(pw, ph, QImage.Format.Format_RGB32)
                        self_s._tl_bg_qimg = tl_qimg
                    tl_qimg.setDevicePixelRatio(dpr)
                    self_s._paint_timeline_static(tl_qimg, w, h, hw, tx0, tw, y_ruler, h_ruler, y_blk, h_blk, y_mot, h_mot, y_dev_top, y_dev_bot, y_aud, h_aud)
                    self_s._tl_bg_sig = bg_sig

                p = QPainter(self_s)
                p.setRenderHint(QPainter.RenderHint.Antialiasing, True)
                p.setRenderHint(QPainter.RenderHint.TextAntialiasing, True)
                p.setCompositionMode(QPainter.CompositionMode.CompositionMode_Source)
                p.drawImage(0, 0, tl_qimg)
                if self_s.isEnabled():
                    p.setCompositionMode(QPainter.CompositionMode.CompositionMode_SourceOver)
                    p.setClipRect(QRectF(tx0 - 4.0, 1.0, tw + 8.0, h - 2.0))
                    xp = self_s._val_to_x(self_s._val)
                    p.setPen(QPen(QColor(0, 229, 255, 85), 3.2))
                    p.drawLine(QPointF(xp, y_ruler + 13.0), QPointF(xp, y_aud + h_aud))
                    p.setPen(QPen(QColor("#38bdf8"), 1.8))
                    p.drawLine(QPointF(xp, y_ruler + 13.0), QPointF(xp, y_aud + h_aud))
                    pill_w = 46.0
                    px_pill = max(tx0 - 2.0, min(w - pill_w - 2.0, xp - pill_w * 0.5))
                    pill_r = QRectF(px_pill, y_ruler + 2.0, pill_w, 12.5)
                    p.setBrush(QColor(8, 28, 48, 245))
                    p.setPen(QPen(QColor("#00e5ff"), 1.1))
                    p.drawRoundedRect(pill_r, 3.5, 3.5)
                    p.setFont(QFont("Consolas", 7, QFont.Weight.Bold))
                    p.setPen(QColor("#e0f2fe"))
                    p.drawText(pill_r, Qt.AlignmentFlag.AlignCenter, self_s._cur_sec_txt)
                p.end()

            def _paint_timeline_static(self_s, tl_qimg, w, h, hw, tx0, tw, y_ruler, h_ruler, y_blk, h_blk, y_mot, h_mot, y_dev_top, y_dev_bot, y_aud, h_aud):
                p = QPainter(tl_qimg)
                p.setRenderHint(QPainter.RenderHint.Antialiasing, True)
                p.setRenderHint(QPainter.RenderHint.TextAntialiasing, True)
                p.fillRect(0, 0, int(w), int(h), QColor(6, 10, 19))
                y_dev_bot = max(y_dev_top + 10.0, y_aud - 2.0)

                p.setBrush(QColor(6, 10, 19))
                p.setPen(QPen(QColor(26, 42, 72), 1.0))
                p.drawRoundedRect(QRectF(0.5, 0.5, w - 1.0, h - 1.0), 7.0, 7.0)

                # --- RULER ---
                p.setBrush(QColor(10, 16, 30))
                p.setPen(QPen(QColor(22, 36, 62), 1.0))
                p.drawRect(QRectF(2.0, y_ruler, hw - 2.0, h_ruler))
                p.drawRect(QRectF(tx0 - 4.0, y_ruler, tw + 8.0, h_ruler))
                p.setFont(QFont("Inter", 7.5, QFont.Weight.Bold))
                p.setPen(QColor("#64748b"))
                p.drawText(QRectF(8.0, y_ruler, hw - 14.0, h_ruler), Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignLeft, "Time Ruler")

                # --- LANE 1 (STAGE BLOCKING) & LANE 2 (CANVAS MOTION) ---
                font_hdr = QFont("Inter", 7.5, QFont.Weight.Bold)
                for ly, lh, ltxt, lcol, btn_k in (
                    (y_blk, h_blk, "STAGE BLOCKING", QColor("#facc15"), "blk"),
                    (y_mot, h_mot, "CANVAS MOTION", QColor("#c084fc"), "med"),
                ):
                    p.setBrush(QColor(11, 18, 34))
                    p.setPen(QPen(QColor(24, 38, 64), 1.0))
                    p.drawRoundedRect(QRectF(2.0, ly, hw - 2.0, lh), 4.0, 4.0)
                    p.setPen(Qt.PenStyle.NoPen)
                    p.setBrush(lcol)
                    p.drawEllipse(QPointF(11.0, ly + lh * 0.5), 3.6, 3.6)
                    p.setFont(font_hdr)
                    p.setPen(QColor("#e2e8f0"))
                    p.drawText(QRectF(20.0, ly, hw - 50.0, lh), Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignLeft, ltxt)
                    br = QRectF(hw - 27.0, ly + 2.5, 23.0, lh - 5.0)
                    if btn_k == "blk":
                        self_s._rect_add_blk = br
                    else:
                        self_s._rect_add_med = br
                    is_hov = (self_s._hover_add_btn == btn_k)
                    p.setBrush(QColor(36, 48, 78) if is_hov else QColor(17, 27, 48))
                    p.setPen(QPen(lcol if is_hov else QColor(45, 66, 104), 1.0))
                    p.drawRoundedRect(br, 4.0, 4.0)
                    p.setPen(lcol)
                    p.drawText(br, Qt.AlignmentFlag.AlignCenter, "+◆")

                    tint = QColor(19, 17, 10) if btn_k == "blk" else QColor(17, 12, 26)
                    p.setBrush(tint)
                    p.setPen(QPen(QColor(24, 37, 62), 1.0))
                    p.drawRoundedRect(QRectF(tx0 - 4.0, ly, tw + 8.0, lh), 4.0, 4.0)

                # --- DEVICE GROUP DIVIDERS & TRACK ROWS (Scrollable Clip Region) ---
                self_s._group_hit_rects.clear()
                self_s._unit_hit_rects.clear()
                dev_rows = self_s._build_device_rows()
                row_h = 19.0
                total_dev_h = len(dev_rows) * row_h
                max_scroll = max(0.0, total_dev_h - (y_dev_bot - y_dev_top))
                if self_s._track_scroll_px > max_scroll:
                    self_s._track_scroll_px = max_scroll

                p.save()
                p.setClipRect(QRectF(1.0, y_dev_top, w - 2.0, y_dev_bot - y_dev_top))
                xi_clip = max(tx0, min(tx0 + tw, self_s._val_to_x(self_s._in_val)))
                xo_clip = max(tx0, min(tx0 + tw, self_s._val_to_x(self_s._out_val)))
                for r_idx, row_item in enumerate(dev_rows):
                    ry = y_dev_top + r_idx * row_h - self_s._track_scroll_px
                    if ry + row_h < y_dev_top or ry > y_dev_bot:
                        continue
                    kind_r = row_item[0]
                    if kind_r == "group":
                        _, gk, gt, gc_hex, all_on, act_c, tot_c = row_item
                        gcol = QColor(gc_hex)
                        hdr_r = QRectF(2.0, ry + 0.5, hw - 2.0, row_h - 1.5)
                        self_s._group_hit_rects.append((hdr_r, gk, all_on))
                        p.setBrush(QColor(13, 32, 54) if all_on else QColor(15, 19, 30))
                        p.setPen(QPen(gcol if all_on else QColor(51, 65, 85), 1.0))
                        p.drawRoundedRect(hdr_r, 4.0, 4.0)
                        cb_r = QRectF(7.0, ry + 3.5, 11.0, 11.0)
                        p.setBrush(gcol if all_on else QColor(10, 14, 24))
                        p.setPen(QPen(gcol if all_on else QColor(100, 116, 139), 1.1))
                        p.drawRoundedRect(cb_r, 2.5, 2.5)
                        if all_on:
                            p.setPen(QPen(QColor("#060a14"), 1.7))
                            p.drawLine(QPointF(cb_r.left() + 2.2, cb_r.center().y()), QPointF(cb_r.center().x() - 0.5, cb_r.bottom() - 2.6))
                            p.drawLine(QPointF(cb_r.center().x() - 0.5, cb_r.bottom() - 2.6), QPointF(cb_r.right() - 2.0, cb_r.top() + 2.5))
                        st_txt = f"{gt} ({act_c}/{tot_c})"
                        p.setFont(QFont("Inter", 7.5, QFont.Weight.Bold))
                        p.setPen(QColor("#e0f2fe") if all_on else QColor("#64748b"))
                        p.drawText(QRectF(22.0, ry, hw - 26.0, row_h), Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignLeft, st_txt)
                        p.setBrush(QColor(11, 22, 38) if all_on else QColor(10, 13, 22))
                        p.setPen(QPen(QColor(28, 52, 86) if all_on else QColor(24, 32, 48), 0.8))
                        p.drawRect(QRectF(tx0 - 4.0, ry + 0.5, tw + 8.0, row_h - 1.5))
                    else:
                        _, trk_i, trk_nm, gc_hex, is_on, _, _ = row_item
                        uhdr_r = QRectF(2.0, ry + 0.5, hw - 2.0, row_h - 1.5)
                        self_s._unit_hit_rects.append((uhdr_r, trk_i, is_on))
                        p.setBrush(QColor(9, 14, 26))
                        p.setPen(QPen(QColor(22, 32, 54), 0.8))
                        p.drawRect(uhdr_r)
                        p.setFont(QFont("Inter", 7.2, QFont.Weight.DemiBold))
                        p.setPen(QColor("#cbd5e1") if is_on else QColor("#475569"))
                        p.drawText(QRectF(14.0, ry, hw - 18.0, row_h), Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignLeft, trk_nm)
                        p.setBrush(QColor(8, 12, 22))
                        p.setPen(QPen(QColor(20, 30, 50), 0.8))
                        p.drawRect(QRectF(tx0 - 4.0, ry + 0.5, tw + 8.0, row_h - 1.5))
                        if xo_clip > xi_clip + 4.0:
                            clip_r = QRectF(xi_clip, ry + 2.0, xo_clip - xi_clip, row_h - 4.0)
                            if is_on:
                                cg = QLinearGradient(xi_clip, 0, xo_clip, 0)
                                cg.setColorAt(0.0, QColor(14, 165, 233, 185))
                                cg.setColorAt(0.55, QColor(124, 58, 237, 185))
                                cg.setColorAt(1.0, QColor(217, 70, 239, 185))
                                p.setBrush(cg)
                                p.setPen(QPen(QColor("#38bdf8"), 0.9))
                                p.drawRoundedRect(clip_r, 3.0, 3.0)
                                p.setFont(QFont("Inter", 6.8, QFont.Weight.Bold))
                                p.setPen(QColor("#f8fafc"))
                                p.drawText(clip_r.adjusted(6, 0, -4, 0), Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignLeft, f"[CANVAS] {self_s._media_title}")
                            else:
                                p.setBrush(QColor(15, 20, 32, 160))
                                p.setPen(QPen(QColor(51, 65, 85, 160), 0.9, Qt.PenStyle.DashLine))
                                p.drawRoundedRect(clip_r, 3.0, 3.0)
                                p.setFont(QFont("Inter", 6.6))
                                p.setPen(QColor("#64748b"))
                                p.drawText(clip_r.adjusted(6, 0, -4, 0), Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignLeft, "Canvas Unchecked (Existing Clips Preserved)")
                p.restore()

                # --- AUDIO TRACK HEADER & GROOVE ---
                p.setBrush(QColor(11, 18, 34))
                p.setPen(QPen(QColor(24, 38, 64), 1.0))
                p.drawRoundedRect(QRectF(2.0, y_aud, hw - 2.0, h_aud), 4.0, 4.0)
                p.setFont(font_hdr)
                p.setPen(QColor("#bae6fd"))
                p.drawText(QRectF(10.0, y_aud, hw - 14.0, h_aud), Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignLeft, "🎵 AUDIO TRACK")
                p.setBrush(QColor(9, 16, 30))
                p.setPen(QPen(QColor(24, 37, 62), 1.0))
                p.drawRoundedRect(QRectF(tx0 - 4.0, y_aud, tw + 8.0, h_aud), 4.0, 4.0)

                if not self_s.isEnabled():
                    p.end()
                    return

                # Clip interactive timeline painting horizontally to track area
                p.save()
                p.setClipRect(QRectF(tx0 - 4.0, 1.0, tw + 8.0, h - 2.0))

                # --- TIME RULER TICKS & PER-FRAME LINES (WHEN ZOOMED IN) ---
                dur_t = max(0.2, float(self_s._dur_sec))
                vis_dur = dur_t / max(1.0, self_s._zoom_mult)
                step_s = 2.0 if vis_dur > 14.0 else (1.0 if vis_dur > 5.0 else (0.5 if vis_dur > 2.2 else 0.2))
                t_vis_lo = self_s._scroll_u * dur_t
                t_vis_hi = t_vis_lo + vis_dur
                tick_t = math.floor(t_vis_lo / step_s) * step_s
                p.setFont(QFont("Consolas", 7))
                while tick_t <= t_vis_hi + step_s * 0.5:
                    if tick_t >= -0.001:
                        u_tk = max(0.0, min(1.0, tick_t / dur_t))
                        vx = self_s._val_to_x(int(round(self_s._min + u_tk * (self_s._max - self_s._min))))
                        p.setPen(QPen(QColor(48, 72, 112, 145), 1.0))
                        p.drawLine(QPointF(vx, y_ruler + 11.0), QPointF(vx, y_ruler + h_ruler))
                        p.setPen(QPen(QColor(30, 46, 78, 55), 0.8))
                        p.drawLine(QPointF(vx, y_blk), QPointF(vx, y_aud + h_aud))
                        abs_s = self_s._t_origin_sec + tick_t
                        lbl_s = f"{int(abs_s // 60):02d}:{abs_s % 60:04.1f}" if step_s < 1.0 else f"{int(abs_s // 60):02d}:{int(abs_s % 60):02d}"
                        p.setPen(QColor("#94a3b8"))
                        p.drawText(QRectF(vx + 3.0, y_ruler + 1.0, 44.0, h_ruler - 4.0), Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter, lbl_s)
                    tick_t += step_s

                if self_s._zoom_mult >= 2.8:
                    # Subtle per-frame 25 FPS vertical grid!
                    f_start = max(0, int(t_vis_lo * 25.0))
                    f_end = min(int(dur_t * 25.0), int(t_vis_hi * 25.0) + 1)
                    if (f_end - f_start) <= 180:
                        p.setPen(QPen(QColor(56, 189, 248, 28), 0.8))
                        for fi in range(f_start, f_end + 1):
                            u_f = (fi / 25.0) / dur_t
                            fx = self_s._val_to_x(int(round(self_s._min + u_f * (self_s._max - self_s._min))))
                            p.drawLine(QPointF(fx, y_ruler + 15.0), QPointF(fx, y_aud + h_aud))

                xi = self_s._val_to_x(self_s._in_val)
                xo = self_s._val_to_x(self_s._out_val)
                xp = self_s._val_to_x(self_s._val)

                # --- AUDIO WAVEFORM + TRIM BRACKETS [ ] ---
                cy_aud = y_aud + h_aud * 0.5
                rng_r = QRectF(xi, y_aud + 2.0, max(2.0, xo - xi), h_aud - 4.0)
                grad0 = QLinearGradient(xi, 0, xo, 0)
                grad0.setColorAt(0.0, QColor(14, 116, 144, 55))
                grad0.setColorAt(0.5, QColor(56, 189, 248, 40))
                grad0.setColorAt(1.0, QColor(168, 85, 247, 55))
                p.setBrush(grad0)
                p.setPen(Qt.PenStyle.NoPen)
                p.drawRoundedRect(rng_r, 3.5, 3.5)

                peaks = self_s._audio_peaks
                span_w = max(4.0, xo - xi)
                if peaks is not None and len(peaks) > 1:
                    from PySide6.QtCore import QLineF
                    w_key = (id(peaks), round(xi, 1), round(xo, 1), round(cy_aud, 1))
                    cached_w = getattr(self_s, "_wave_qline_cache", None)
                    if cached_w is not None and cached_w[0] == w_key:
                        w_lines = cached_w[1]
                    else:
                        n_pk = len(peaks)
                        max_amp = (h_aud - 9.0) * 0.5
                        step_px = max(2.0, span_w / float(min(180, n_pk)))
                        n_bars = max(2, int(span_w / step_px))
                        w_lines = []
                        for bi in range(n_bars):
                            u_b = bi / float(max(1, n_bars - 1))
                            pk_v = float(peaks[min(n_pk - 1, int(u_b * n_pk))])
                            amp = max(1.2, min(1.0, pk_v) * max_amp)
                            bx = xi + u_b * span_w
                            w_lines.append(QLineF(bx, cy_aud - amp, bx, cy_aud + amp))
                        self_s._wave_qline_cache = (w_key, w_lines)
                    p.setPen(QPen(QColor(34, 211, 238, 200), 1.2))
                    p.drawLines(w_lines)
                else:
                    p.setPen(QPen(QColor(56, 189, 248, 65), 1.0, Qt.PenStyle.DashLine))
                    p.drawLine(QPointF(xi, cy_aud), QPointF(xo, cy_aud))

                for hx, is_left, mode_k in ((xi, True, "in"), (xo, False, "out")):
                    act_h = (self_s._drag_mode == mode_k or self_s._hover_mode == mode_k)
                    bcol = QColor("#ff79ff") if act_h else QColor("#d946ef")
                    p.setPen(QPen(bcol, 2.3 if act_h else 1.9))
                    arm = 4.5 if is_left else -4.5
                    y_top, y_bot = y_aud + 3.0, y_aud + h_aud - 3.0
                    p.drawLine(QPointF(hx, y_top), QPointF(hx, y_bot))
                    p.drawLine(QPointF(hx, y_top), QPointF(hx + arm, y_top))
                    p.drawLine(QPointF(hx, y_bot), QPointF(hx + arm, y_bot))

                # --- BEAT MARKINGS (M1, M2...) ON RULER + FULL VERTICAL CUE LINE ---
                p.setFont(QFont("Inter", 6.5, QFont.Weight.Bold))
                for _m_i, (mv, mlbl, _mr) in enumerate(self_s._markings):
                    mx = self_s._val_to_x(mv)
                    is_sel_m = (self_s._selected_kind == "mark" and self_s._selected_val is not None and abs(mv - self_s._selected_val) <= 2)
                    p.setPen(QPen(QColor(56, 189, 248, 95 if not is_sel_m else 210), 1.0, Qt.PenStyle.DotLine))
                    p.drawLine(QPointF(mx, y_ruler + 12.0), QPointF(mx, y_aud + h_aud))
                    mr_tag = QRectF(mx - 10.0, y_ruler + 2.0, 20.0, 11.0)
                    p.setBrush(QColor("#0284c7") if not is_sel_m else QColor("#38bdf8"))
                    p.setPen(QPen(QColor("#ffffff") if is_sel_m else QColor("#7dd3fc"), 0.9))
                    p.drawRoundedRect(mr_tag, 2.5, 2.5)
                    p.setPen(QColor("#090d16") if is_sel_m else QColor("#f0f9ff"))
                    p.drawText(mr_tag, Qt.AlignmentFlag.AlignCenter, mlbl)

                # --- LANE 1: STAGE BLOCKING FORMATION BLOCKS + KEYFRAMES ---
                cy1 = y_blk + h_blk * 0.5
                p.setPen(QPen(QColor(250, 204, 21, 55), 1.0))
                p.drawLine(QPointF(tx0, cy1), QPointF(tx0 + tw, cy1))
                for blk_item in self_s._blocking_blocks:
                    b0, b1, bname = blk_item[0], blk_item[1], blk_item[2]
                    bx0, bx1 = self_s._val_to_x(b0), self_s._val_to_x(b1)
                    if bx1 > bx0 + 6.0:
                        br_b = QRectF(bx0, y_blk + 2.5, bx1 - bx0, h_blk - 5.0)
                        p.setBrush(QColor(234, 179, 8, 56))
                        p.setPen(QPen(QColor(250, 204, 21, 185), 1.05))
                        p.drawRoundedRect(br_b, 3.0, 3.0)
                        if (bx1 - bx0) >= 12.0:
                            # Crisp Left/Right Resize Grip Bars so users see edges are draggable!
                            p.setPen(Qt.PenStyle.NoPen)
                            p.setBrush(QColor(254, 240, 138, 195))
                            p.drawRoundedRect(QRectF(bx0 + 1.0, y_blk + 4.5, 2.2, h_blk - 9.0), 1.0, 1.0)
                            p.drawRoundedRect(QRectF(bx1 - 3.2, y_blk + 4.5, 2.2, h_blk - 9.0), 1.0, 1.0)
                        if (bx1 - bx0) >= 34.0:
                            p.setFont(QFont("Inter", 6.8, QFont.Weight.Bold))
                            p.setPen(QColor("#fef08a"))
                            p.drawText(br_b.adjusted(7, 0, -6, 0), Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignLeft, bname)
                for tv0, tv1 in self_s._yellow_trans:
                    kx0, kx1 = self_s._val_to_x(tv0), self_s._val_to_x(tv1)
                    if kx1 > kx0 + 4.0:
                        arc_p = QPainterPath(QPointF(kx0, cy1))
                        arc_p.quadTo(0.5 * (kx0 + kx1), cy1 - 5.5, kx1, cy1)
                        p.setBrush(Qt.BrushStyle.NoBrush)
                        p.setPen(QPen(QColor(250, 204, 21, 215), 1.3, Qt.PenStyle.DashLine))
                        p.drawPath(arc_p)
                for yk_item in self_s._yellow_kfs:
                    kf_v = yk_item[0]
                    kx = self_s._val_to_x(kf_v)
                    is_act = (self_s._active_kf_val is not None and abs(kf_v - self_s._active_kf_val) <= 2) or (
                        self_s._selected_kind == "blocking" and self_s._selected_val is not None and abs(kf_v - self_s._selected_val) <= 2
                    )
                    rd = 4.9 if is_act else 4.0
                    dia = QPolygonF([QPointF(kx, cy1 - rd), QPointF(kx + rd, cy1), QPointF(kx, cy1 + rd), QPointF(kx - rd, cy1)])
                    p.setBrush(QColor("#fde047") if is_act else QColor("#eab308"))
                    p.setPen(QPen(QColor("#ffffff") if is_act else QColor("#422006"), 1.0))
                    p.drawPolygon(dia)

                # --- LANE 2: CANVAS MOTION CURVE & KEYFRAMES ---
                cy2 = y_mot + h_mot * 0.5
                p.setPen(QPen(QColor(192, 132, 252, 55), 1.0))
                p.drawLine(QPointF(tx0, cy2), QPointF(tx0 + tw, cy2))
                mkfs_sorted = sorted(self_s._media_kfs, key=lambda item: item[0])
                for mi in range(1, len(mkfs_sorted)):
                    mx0, mx1 = self_s._val_to_x(mkfs_sorted[mi - 1][0]), self_s._val_to_x(mkfs_sorted[mi][0])
                    if mx1 > mx0 + 4.0:
                        p.setBrush(Qt.BrushStyle.NoBrush)
                        p.setPen(QPen(QColor(216, 180, 254, 205), 1.4, Qt.PenStyle.DashLine))
                        if self_s._media_interp == "hold":
                            p.drawLine(QPointF(mx0, cy2), QPointF(mx1, cy2))
                        else:
                            arc_m = QPainterPath(QPointF(mx0, cy2))
                            arc_m.quadTo(0.5 * (mx0 + mx1), cy2 - 5.5, mx1, cy2)
                            p.drawPath(arc_m)
                for mk_v, _mk_lbl, _mk_id in mkfs_sorted:
                    kx = self_s._val_to_x(mk_v)
                    is_act_m = (self_s._active_media_kf_val is not None and abs(mk_v - self_s._active_media_kf_val) <= 2) or (
                        self_s._selected_kind == "media" and self_s._selected_val is not None and abs(mk_v - self_s._selected_val) <= 2
                    )
                    rd = 4.9 if is_act_m else 4.0
                    dia = QPolygonF([QPointF(kx, cy2 - rd), QPointF(kx + rd, cy2), QPointF(kx, cy2 + rd), QPointF(kx - rd, cy2)])
                    p.setBrush(QColor("#f0abfc") if is_act_m else QColor("#c084fc"))
                    p.setPen(QPen(QColor("#ffffff") if is_act_m else QColor("#3b0764"), 1.0))
                    p.drawPolygon(dia)

                # (Playhead & Timecode pill drawn dynamically on top in paintEvent)
                p.restore()
                p.end()

            def _find_blocking_hit(self_s, x: float):
                """Returns (action_kind, idx_in_list, item_val, item_id, grab_offset_val) or None."""
                # 1. Right/Left resize edges of yellow blocking blocks first!
                for idx_b, blk_item in enumerate(self_s._blocking_blocks):
                    b0, b1 = blk_item[0], blk_item[1]
                    bid = blk_item[3] if len(blk_item) > 3 else ""
                    bx0, bx1 = self_s._val_to_x(b0), self_s._val_to_x(b1)
                    if (bx1 - bx0) >= 10.0 and abs(x - bx1) <= 7.0:
                        return ("blocking_resize_r", idx_b, b1, bid, 0)
                    if (bx1 - bx0) >= 16.0 and (bx0 - 7.0) <= x <= (bx0 - 2.0):
                        return ("blocking_resize_l", idx_b, b0, bid, 0)
                # 2. Yellow Keyframe diamonds
                for idx_k, yk_item in enumerate(self_s._yellow_kfs):
                    kv = yk_item[0]
                    kid = yk_item[2] if len(yk_item) > 2 else ""
                    if abs(x - self_s._val_to_x(kv)) <= 9.0:
                        return ("blocking", idx_k, kv, kid, 0)
                # 3. Block body drag (slides block smoothly preserving grab offset!)
                for idx_b, blk_item in enumerate(self_s._blocking_blocks):
                    b0, b1 = blk_item[0], blk_item[1]
                    bid = blk_item[3] if len(blk_item) > 3 else ""
                    bx0, bx1 = self_s._val_to_x(b0), self_s._val_to_x(b1)
                    if (bx0 - 3.0) <= x <= (bx1 + 3.0):
                        grab_off = self_s._x_to_val(x) - b0
                        return ("blocking", idx_b, b0, bid, grab_off)
                return None

            def mousePressEvent(self_s, ev):
                pt = ev.position()
                x, y = pt.x(), pt.y()
                if ev.button() == Qt.MouseButton.RightButton and x >= self_s._hdr_w and self_s.isEnabled():
                    if y <= 23.0:
                        hit_m = next(((i, mv) for i, (mv, _ml, _mr) in enumerate(self_s._markings) if abs(x - self_s._val_to_x(mv)) <= 9.5), None)
                        if hit_m is not None:
                            self_s._selected_kind, self_s._selected_val = "mark", hit_m[1]
                            self_s._val = hit_m[1]
                            self_s.laneItemClicked.emit("mark", hit_m[0])
                    elif 23.0 < y <= 44.5:
                        bh = self_s._find_blocking_hit(x)
                        if bh is not None:
                            self_s._selected_kind, self_s._selected_val = "blocking", bh[2]
                            self_s._val = bh[2]
                            self_s.laneItemClicked.emit("blocking", bh[1])
                    elif 44.5 < y <= 67.5:
                        hit_md = next(((i, mkv) for i, (mkv, _mkl, _mkid) in enumerate(self_s._media_kfs) if abs(x - self_s._val_to_x(mkv)) <= 9.5), None)
                        if hit_md is not None:
                            self_s._selected_kind, self_s._selected_val = "media", hit_md[1]
                            self_s._val = hit_md[1]
                            self_s.laneItemClicked.emit("media", hit_md[0])
                    else:
                        self_s._selected_kind, self_s._selected_val = None, None
                        self_s.laneItemClicked.emit("none", -1)
                    v_clk = max(self_s._min, min(self_s._max, self_s._x_to_val(x)))
                    self_s.update()
                    self_s.contextMenuRequested.emit(ev.globalPosition().toPoint(), int(v_clk))
                    ev.accept()
                    return

                if ev.button() == Qt.MouseButton.LeftButton:
                    if self_s._rect_add_blk.contains(pt):
                        self_s.addBlockingKfClicked.emit()
                        ev.accept()
                        return
                    if self_s._rect_add_med.contains(pt):
                        self_s.addMediaKfClicked.emit()
                        ev.accept()
                        return
                    if x < self_s._hdr_w:
                        for gr, gk, cur_on in self_s._group_hit_rects:
                            if gr.contains(pt):
                                self_s.groupToggled.emit(gk, not cur_on)
                                ev.accept()
                                return
                        for ur, u_idx, cur_u_on in self_s._unit_hit_rects:
                            if ur.contains(pt):
                                self_s.unitToggled.emit(u_idx, not cur_u_on)
                                ev.accept()
                                return
                        return
                    if not self_s.isEnabled():
                        return
                    if y <= 23.0:
                        for idx_m, (mv, _ml, _mr) in enumerate(self_s._markings):
                            if abs(x - self_s._val_to_x(mv)) <= 9.5:
                                self_s._selected_kind, self_s._selected_val = "mark", mv
                                self_s._drag_mode = "item"
                                self_s._drag_item_kind = "mark"
                                self_s._drag_item_idx = idx_m
                                self_s._drag_item_id = ""
                                self_s._drag_grab_offset_val = 0
                                self_s._drag_item_orig_val = mv
                                self_s._drag_item_undo_pending = True
                                self_s._val = mv
                                self_s.setCursor(Qt.CursorShape.SizeHorCursor)
                                self_s.update()
                                self_s.sliderMoved.emit(mv)
                                self_s.laneItemClicked.emit("mark", idx_m)
                                ev.accept()
                                return
                    elif 23.0 < y <= 44.5:
                        bh = self_s._find_blocking_hit(x)
                        if bh is not None:
                            b_kind, idx_b, b_val, b_id, grab_off = bh
                            self_s._selected_kind, self_s._selected_val = "blocking", b_val
                            self_s._drag_mode = "item"
                            self_s._drag_item_kind = b_kind
                            self_s._drag_item_idx = idx_b
                            self_s._drag_item_id = str(b_id or "")
                            self_s._drag_grab_offset_val = int(grab_off)
                            self_s._drag_item_orig_val = int(b_val)
                            self_s._drag_item_undo_pending = True
                            if b_kind == "blocking":
                                self_s._val = b_val
                                self_s.sliderMoved.emit(b_val)
                            self_s.setCursor(Qt.CursorShape.SizeHorCursor)
                            self_s.update()
                            self_s.laneItemClicked.emit("blocking", idx_b)
                            ev.accept()
                            return
                    elif 44.5 < y <= 67.5:
                        for idx_md, (mkv, _mkl, mk_id) in enumerate(self_s._media_kfs):
                            if abs(x - self_s._val_to_x(mkv)) <= 9.5:
                                self_s._selected_kind, self_s._selected_val = "media", mkv
                                self_s._drag_mode = "item"
                                self_s._drag_item_kind = "media"
                                self_s._drag_item_idx = idx_md
                                self_s._drag_item_id = str(mk_id or "")
                                self_s._drag_grab_offset_val = 0
                                self_s._drag_item_orig_val = mkv
                                self_s._drag_item_undo_pending = True
                                self_s._val = mkv
                                self_s.setCursor(Qt.CursorShape.SizeHorCursor)
                                self_s.update()
                                self_s.sliderMoved.emit(mkv)
                                self_s.laneItemClicked.emit("media", idx_md)
                                ev.accept()
                                return

                    self_s._selected_kind = None
                    self_s._selected_val = None
                    self_s.laneItemClicked.emit("none", -1)
                    self_s._drag_mode = self_s._hit_mode(x, y)
                    self_s._apply_drag_x(x, is_press=True)
                    ev.accept()
                    return
                super().mousePressEvent(ev)

            def mouseMoveEvent(self_s, ev):
                pt = ev.position()
                x, y = pt.x(), pt.y()
                hov_btn = "blk" if self_s._rect_add_blk.contains(pt) else ("med" if self_s._rect_add_med.contains(pt) else None)
                if hov_btn != self_s._hover_add_btn:
                    self_s._hover_add_btn = hov_btn
                    self_s.setCursor(Qt.CursorShape.PointingHandCursor if hov_btn else Qt.CursorShape.ArrowCursor)
                    self_s.update()
                if hov_btn is not None:
                    self_s.setToolTip("Lock Blocking Keyframe at Playhead" if hov_btn == "blk" else "Lock Motion Keyframe at Playhead")
                    return
                if not self_s.isEnabled():
                    return
                if self_s._drag_mode == "item" and self_s._drag_item_kind is not None:
                    self_s._apply_drag_item_x(x)
                    ev.accept()
                    return
                if self_s._drag_mode is not None:
                    self_s._apply_drag_x(x, is_press=False)
                    ev.accept()
                    return
                if x < self_s._hdr_w:
                    on_grp = any(gr.contains(pt) for gr, _, _ in self_s._group_hit_rects) or any(ur.contains(pt) for ur, _, _ in self_s._unit_hit_rects)
                    self_s.setCursor(Qt.CursorShape.PointingHandCursor if on_grp else Qt.CursorShape.ArrowCursor)
                    return
                blk_hit = self_s._find_blocking_hit(x) if (23.0 < y <= 44.5) else None
                on_drag_item = (
                    (y <= 23.0 and any(abs(x - self_s._val_to_x(mv)) <= 9.5 for mv, _, _ in self_s._markings))
                    or (blk_hit is not None)
                    or (44.5 < y <= 67.5 and any(abs(x - self_s._val_to_x(mv)) <= 9.5 for mv, _, _ in self_s._media_kfs))
                )
                hm = self_s._hit_mode(x, y)
                if hm != self_s._hover_mode:
                    self_s._hover_mode = hm
                    self_s.update()
                if on_drag_item or hm in ("in", "out"):
                    self_s.setCursor(Qt.CursorShape.SizeHorCursor)
                else:
                    self_s.setCursor(Qt.CursorShape.PointingHandCursor)
                if 23.0 < y <= 44.5:
                    if blk_hit is not None and blk_hit[0] in ("blocking_resize_r", "blocking_resize_l"):
                        self_s.setToolTip("Geser kanan/kiri untuk ubah durasi (lebar) Blocking")
                    else:
                        near_b = next(((yk[0], yk[1]) for yk in self_s._yellow_kfs if abs(x - self_s._val_to_x(yk[0])) <= 8.5), None)
                        self_s.setToolTip(f"◆ Blocking: {near_b[1]} (Geser pindah / tepi kanan untuk ubah lebar)" if near_b else "")
                elif 44.5 < y <= 67.5:
                    near_m = next(((mv, ml, mid) for mv, ml, mid in self_s._media_kfs if abs(x - self_s._val_to_x(mv)) <= 8.5), None)
                    self_s.setToolTip(f"◆ Motion: {near_m[1]}" if near_m else "")
                elif self_s.toolTip():
                    self_s.setToolTip("")

            def mouseReleaseEvent(self_s, ev):
                was_dragging = self_s._drag_mode is not None
                was_item_drag = (self_s._drag_mode == "item")
                self_s._drag_mode = None
                self_s._drag_item_kind = None
                self_s._drag_item_idx = -1
                self_s._drag_item_id = ""
                self_s._drag_grab_offset_val = 0
                self_s._drag_item_undo_pending = False
                self_s.unsetCursor()
                self_s.update()
                if was_dragging and not was_item_drag:
                    self_s.sliderReleased.emit()
                super().mouseReleaseEvent(ev)

            def _apply_drag_item_x(self_s, x: float):
                raw_val = self_s._x_to_val(x) - int(getattr(self_s, "_drag_grab_offset_val", 0) or 0)
                val = max(self_s._min, min(self_s._max, raw_val))
                kind = self_s._drag_item_kind or ""
                target_x = self_s._val_to_x(val)
                snap_px = 5.0
                cands: List[int] = []
                if kind != "mark":
                    cands += [bv for bv, _, _ in self_s._markings]
                if not kind.startswith("blocking"):
                    cands += [blk[0] for blk in self_s._blocking_blocks] + [blk[1] for blk in self_s._blocking_blocks]
                elif kind in ("blocking_resize_r", "blocking_resize_l"):
                    cands += [mv for mv, _, _ in self_s._media_kfs]
                if kind != "media":
                    cands += [mv for mv, _, _ in self_s._media_kfs]
                best_v = val
                best_dx = snap_px + 1.0
                for cv in cands:
                    dx_c = abs(target_x - self_s._val_to_x(cv))
                    if dx_c <= snap_px and dx_c < best_dx:
                        best_dx = dx_c
                        best_v = cv
                if best_v == self_s._drag_item_orig_val:
                    return
                if self_s._drag_item_undo_pending:
                    self_s._drag_item_undo_pending = False
                    self_s.itemDragStarted.emit()
                self_s._drag_item_orig_val = best_v
                self_s._selected_val = best_v
                if kind not in ("blocking_resize_r", "blocking_resize_l"):
                    self_s._val = best_v
                self_s.itemMoved.emit(str(kind), int(self_s._drag_item_idx), int(best_v))

            def leaveEvent(self_s, ev):
                self_s._hover_mode = None
                self_s._hover_add_btn = None
                self_s.update()
                super().leaveEvent(ev)

            def _apply_drag_x(self_s, x: float, is_press: bool = False):
                val = self_s._x_to_val(x)
                snap_px = 8.5 if is_press else 4.5
                snap_cands = (
                    [yk[0] for yk in self_s._yellow_kfs]
                    + [mv for mv, _, _ in self_s._media_kfs]
                    + [bv for bv, _, _ in self_s._markings]
                    + [blk[0] for blk in self_s._blocking_blocks]
                    + [blk[1] for blk in self_s._blocking_blocks]
                )
                best_v = val
                best_dx = snap_px + 1.0
                for cv in snap_cands:
                    dx_c = abs(x - self_s._val_to_x(cv))
                    if dx_c <= snap_px and dx_c < best_dx:
                        best_dx = dx_c
                        best_v = cv
                if self_s._drag_mode == "in":
                    nv = max(self_s._min, min(self_s._out_val - 5, best_v))
                    if nv == self_s._in_val:
                        return
                    self_s._in_val = nv
                    self_s.update()
                    self_s.rangeChanged.emit(self_s._in_val, self_s._out_val)
                elif self_s._drag_mode == "out":
                    nv = max(self_s._in_val + 5, min(self_s._max, best_v))
                    if nv == self_s._out_val:
                        return
                    self_s._out_val = nv
                    self_s.update()
                    self_s.rangeChanged.emit(self_s._in_val, self_s._out_val)
                else:
                    if best_v == self_s._val:
                        return
                    self_s._val = best_v
                    self_s.update()
                    self_s.sliderMoved.emit(self_s._val)

        self._trim_in_sec: float = 0.0
        self._trim_out_sec: float = 0.0
        self._canvas_keyframes: List[Dict[str, Any]] = []
        self._blocking_bounds_cache: Optional[tuple] = None
        self._kf_custom_deltas: Dict[str, List[Tuple[float, float]]] = {}
        self._vid_decoded_f: int = -999

        scrub_card = QFrame(self)
        scrub_card.setObjectName("scrubCard")
        scrub_vbox = QVBoxLayout(scrub_card)
        scrub_vbox.setContentsMargins(9, 6, 9, 7)
        scrub_vbox.setSpacing(5)

        # Full-Width Timeline Transport + Zoom Toolbar
        scrub_row = QHBoxLayout()
        scrub_row.setContentsMargins(0, 0, 0, 0)
        scrub_row.setSpacing(5)

        self.btn_play = QPushButton("▶ Play")
        self.btn_play.setFixedHeight(25)
        self.btn_play.setFixedWidth(68)
        self.btn_play.setAutoDefault(False)
        self.btn_play.setDefault(False)
        self.btn_play.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.btn_play.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btn_play.setToolTip("Play / Pause Preview + Musik Timeline (Space)")
        self.btn_play.setStyleSheet(
            "QPushButton { background:#0284c7; color:#ffffff; border:1px solid #38bdf8; border-radius:7px; padding:2px 8px; font-size:10px; font-weight:700; }"
            "QPushButton:hover { background:#0ea5e9; }"
        )
        self.btn_play.clicked.connect(self._toggle_play)

        self.btn_audio_mute = QPushButton("🔊")
        self.btn_audio_mute.setFixedSize(25, 25)
        self.btn_audio_mute.setCheckable(True)
        self.btn_audio_mute.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.btn_audio_mute.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btn_audio_mute.setToolTip("Suara Musik dari Timeline Utama (Klik untuk Mute / Unmute)")
        self.btn_audio_mute.setStyleSheet(
            "QPushButton { background:#10223b; color:#7dd3fc; border:1px solid #264878; border-radius:6px; font-size:11px; padding:0; }"
            "QPushButton:checked { background:#1c1926; color:#64748b; border-color:#334155; }"
            "QPushButton:hover { border-color:#38bdf8; }"
        )
        self.btn_audio_mute.toggled.connect(self._on_audio_mute_toggled)

        self.lbl_vid_tc = QLabel("00:00.0")
        self.lbl_vid_tc.setStyleSheet("color:#e0f2fe; font-family:Consolas,monospace; font-size:11px; font-weight:800; border:none; background:transparent;")

        kf_nav_qss = (
            "QPushButton { background:#131f38; color:#e2e8f0; border:1px solid #283e68; border-radius:6px; "
            "padding:2px 7px; font-size:10px; font-weight:700; min-height:23px; } "
            "QPushButton:hover { background:#1d3054; color:#38bdf8; border-color:#38bdf8; }"
        )
        self.btn_prev_kf = QPushButton("◀")
        self.btn_prev_kf.setFixedWidth(25)
        self.btn_prev_kf.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.btn_prev_kf.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btn_prev_kf.setToolTip("Prev Cue / Keyframe (Left Arrow ←)")
        self.btn_prev_kf.setStyleSheet(kf_nav_qss)
        self.btn_prev_kf.clicked.connect(lambda: self._jump_yellow_kf(-1))

        self.btn_add_kf = QPushButton("✦ Cue (M)")
        self.btn_add_kf.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.btn_add_kf.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btn_add_kf.setToolTip("Drop Beat Cue at Playhead without pausing playback (Shortcut: M)")
        self.btn_add_kf.setStyleSheet(
            "QPushButton { background:qlineargradient(x1:0,y1:0,x2:1,y2:0,stop:0 #0284c7,stop:1 #06b6d4); "
            "color:#ffffff; border:1px solid #67e8f9; border-radius:6px; padding:2px 10px; font-size:9.5px; font-weight:800; min-height:23px; }"
            "QPushButton:hover { background:qlineargradient(x1:0,y1:0,x2:1,y2:0,stop:0 #0ea5e9,stop:1 #22d3ee); }"
        )
        self.btn_add_kf.clicked.connect(self._add_beat_marking_at_playhead)

        self.btn_next_kf = QPushButton("▶")
        self.btn_next_kf.setFixedWidth(25)
        self.btn_next_kf.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.btn_next_kf.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btn_next_kf.setToolTip("Next Cue / Keyframe (Right Arrow →)")
        self.btn_next_kf.setStyleSheet(kf_nav_qss)
        self.btn_next_kf.clicked.connect(lambda: self._jump_yellow_kf(1))

        self.btn_del_kf = QPushButton("🗑")
        self.btn_del_kf.setFixedSize(25, 25)
        self.btn_del_kf.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.btn_del_kf.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btn_del_kf.setToolTip("Delete selected Cue / Keyframe (Del)")
        self.btn_del_kf.setStyleSheet(
            "QPushButton { background:#131f38; color:#94a3b8; border:1px solid #283e68; border-radius:6px; font-size:11px; padding:0; }"
            "QPushButton:hover { background:#5f1420; color:#fecdd3; border-color:#f43f5e; }"
        )
        self.btn_del_kf.clicked.connect(self._delete_active_keyframe)

        lbl_zm_tl = QLabel("Zoom")
        lbl_zm_tl.setStyleSheet("color:#7d92b5; font-size:9px; font-weight:700; border:none; background:transparent;")
        self.slider_tl_zoom = QSlider(Qt.Orientation.Horizontal, scrub_card)
        self.slider_tl_zoom.setRange(10, 120)
        self.slider_tl_zoom.setValue(10)
        self.slider_tl_zoom.setFixedWidth(96)
        self.slider_tl_zoom.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.slider_tl_zoom.setToolTip("Zoom Timeline Canvas hingga level Per-Frame (Ctrl+Wheel)")
        self.lbl_pink_range = QLabel("0:00.0–0:00.0")
        self.lbl_pink_range.setToolTip("Rentang Trim MP4 Aktif (Geser kurung ungu [ ] pada Audio Track)")
        self.lbl_pink_range.setStyleSheet(
            "color:#f5d0fe; background:#230d30; border:1px solid rgba(217,70,239,0.60); "
            "border-radius:6px; padding:2px 8px; font-family:Consolas,monospace; font-size:9px; font-weight:700;"
        )

        scrub_row.addWidget(self.btn_play)
        scrub_row.addWidget(self.btn_audio_mute)
        scrub_row.addWidget(self.lbl_vid_tc)
        scrub_row.addStretch(1)
        scrub_row.addWidget(self.btn_prev_kf)
        scrub_row.addWidget(self.btn_add_kf)
        scrub_row.addWidget(self.btn_next_kf)
        scrub_row.addWidget(self.btn_del_kf)
        scrub_row.addStretch(1)
        scrub_row.addWidget(lbl_zm_tl)
        scrub_row.addWidget(self.slider_tl_zoom)
        scrub_row.addWidget(self.lbl_pink_range)
        scrub_vbox.addLayout(scrub_row)

        self.slider_scrub = _CanvasPinkScrubber(self)
        self.slider_scrub.setRange(0, 1000)
        self.slider_scrub.setValue(0)
        self.slider_scrub.setEnabled(False)
        self.slider_scrub.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.slider_scrub.setTracksModel(track_types, track_names, [cb.isChecked() for cb in self.dev_checkboxes], "Demo Banner")
        self.slider_scrub.sliderMoved.connect(self._on_scrub_moved)
        self.slider_scrub.rangeChanged.connect(self._on_pink_trim_changed)
        self.slider_scrub.sliderReleased.connect(self._flush_scrub_seek)
        self.slider_scrub.addBlockingKfClicked.connect(self._add_keyframe_at_playhead)
        self.slider_scrub.addMediaKfClicked.connect(self._add_media_keyframe_at_playhead)
        self.slider_scrub.laneItemClicked.connect(self._on_lane_item_clicked)
        self.slider_scrub.itemDragStarted.connect(self._push_canvas_undo)
        self.slider_scrub.itemMoved.connect(self._on_scrubber_item_moved)
        self.slider_scrub.groupToggled.connect(self._on_device_group_toggled)
        self.slider_scrub.unitToggled.connect(self._on_timeline_unit_toggled)
        self.slider_scrub.contextMenuRequested.connect(self._on_timeline_context_menu)
        self.slider_tl_zoom.valueChanged.connect(lambda v: self.slider_scrub.setZoom(v / 10.0))
        scrub_vbox.addWidget(self.slider_scrub)
        lay.addWidget(scrub_card)

        # Keyboard Shortcuts inside Canvas Studio (Full Editing Parity: Undo/Redo, Copy/Cut/Paste/Dup, Trim I/O, KFs, Frame Step):
        def _bind_sc(seq, fn, repeat: bool = False):
            sc = QShortcut(QKeySequence(seq), self)
            sc.setAutoRepeat(bool(repeat))
            sc.setContext(Qt.ShortcutContext.WidgetWithChildrenShortcut)
            sc.activated.connect(fn)
            return sc

        self._space_sc = _bind_sc("Space", self._on_shortcut_space)
        self._sc_add_kf = _bind_sc("M", self._on_shortcut_m_pressed)
        self._sc_add_med_kf = _bind_sc("K", lambda: None if self._is_typing_in_input() else self._add_media_keyframe_at_playhead())
        self._sc_add_blk_kf = _bind_sc("B", lambda: None if self._is_typing_in_input() else self._add_keyframe_at_playhead())
        self._sc_trim_in = _bind_sc("I", lambda: None if self._is_typing_in_input() else self._set_trim_edge_to_playhead("in"))
        self._sc_trim_out = _bind_sc("O", lambda: None if self._is_typing_in_input() else self._set_trim_edge_to_playhead("out"))
        self._sc_prev_kf = _bind_sc(Qt.Key.Key_Left, lambda: self._on_shortcut_arrow_kf(-1))
        self._sc_next_kf = _bind_sc(Qt.Key.Key_Right, lambda: self._on_shortcut_arrow_kf(1))
        self._sc_step_back = _bind_sc(",", lambda: None if self._is_typing_in_input() else self._step_canvas_frame(-1), repeat=True)
        self._sc_step_fwd = _bind_sc(".", lambda: None if self._is_typing_in_input() else self._step_canvas_frame(1), repeat=True)
        self._sc_home = _bind_sc(Qt.Key.Key_Home, lambda: None if self._is_typing_in_input() else self._jump_canvas_edge(True))
        self._sc_end = _bind_sc(Qt.Key.Key_End, lambda: None if self._is_typing_in_input() else self._jump_canvas_edge(False))
        self._sc_del_kf = _bind_sc(Qt.Key.Key_Delete, self._on_shortcut_del_kf)
        self._sc_bksp_kf = _bind_sc(Qt.Key.Key_Backspace, self._on_shortcut_del_kf)
        self._sc_undo = _bind_sc("Ctrl+Z", self._undo_canvas, repeat=True)
        self._sc_redo_y = _bind_sc("Ctrl+Y", self._redo_canvas, repeat=True)
        self._sc_redo_z = _bind_sc("Ctrl+Shift+Z", self._redo_canvas, repeat=True)
        self._sc_copy = _bind_sc("Ctrl+C", self._copy_canvas_item)
        self._sc_cut = _bind_sc("Ctrl+X", self._cut_canvas_item)
        self._sc_paste = _bind_sc("Ctrl+V", self._paste_canvas_item)
        self._sc_dup = _bind_sc("Ctrl+D", self._duplicate_canvas_item)
        self._sc_reset_xf = _bind_sc("0", lambda: None if self._is_typing_in_input() else self._reset_adjustments())
        self._sc_apply_ent = _bind_sc("Ctrl+Return", self._apply)
        self._sc_apply_ent2 = _bind_sc("Ctrl+Enter", self._apply)

        # Prevent Enter/Space from auto-activating QDialog default buttons
        for b in self.findChildren(QPushButton):
            b.setAutoDefault(False)
            b.setDefault(False)

        self._sc_esc = QShortcut(QKeySequence(Qt.Key.Key_Escape), self)
        self._sc_esc.setAutoRepeat(False)
        self._sc_esc.setContext(Qt.ShortcutContext.WindowShortcut)
        self._sc_esc.activated.connect(self.reject)

        self._switch_media_deck_tab("anim")
        self._init_timeline_audio_sync()
        self._on_blocking_changed()
        self._on_active_devices_changed()
        self._restore_canvas_state()
        self._seed_timeline_markings_into_canvas()
        self._refresh_audio_waveform_and_pill()
        self._rebuild_media_lane_ui()
        self.preview.setFocus()

    def exec_in_window(self, host: QWidget) -> int:
        """
        Embeds CanvasMappingDialog as a near-full-window overlay inside `host` (MainWindow)
        so it shares the exact same OS HWND and keeps OBS/screen capture + Full-Width Timeline ultra spacious!
        """
        if host is None:
            return int(self.exec())

        backdrop = QFrame(host)
        backdrop.setObjectName("canvasModalBackdrop")
        backdrop.setStyleSheet("QFrame#canvasModalBackdrop { background-color: rgba(4, 7, 14, 195); border: none; }")
        backdrop.setGeometry(host.rect())

        bl = QVBoxLayout(backdrop)
        bl.setContentsMargins(10, 10, 10, 10)
        bl.setAlignment(Qt.AlignmentFlag.AlignCenter)

        card_w = min(1480, max(920, host.width() - 20))
        card_h = min(880, max(600, host.height() - 20))
        self.setParent(backdrop, Qt.WindowType.Widget)
        self.setFixedSize(card_w, card_h)
        bl.addWidget(self, 0, Qt.AlignmentFlag.AlignCenter)

        class _HostResizeFilter(QObject):
            def eventFilter(self_f, obj, ev):
                if ev.type() == QEvent.Type.Resize:
                    backdrop.setGeometry(host.rect())
                    cw = min(1480, max(920, host.width() - 20))
                    ch = min(880, max(600, host.height() - 20))
                    self.setFixedSize(cw, ch)
                return False

        resize_flt = _HostResizeFilter(backdrop)
        host.installEventFilter(resize_flt)
        setattr(host, "_active_overlay_dialog", self)

        loop = QEventLoop(self)
        self.finished.connect(loop.quit)

        backdrop.show()
        backdrop.raise_()
        self.show()
        self.setFocus(Qt.FocusReason.ActiveWindowFocusReason)
        if not getattr(self, "_restored_custom_pos", False) or (self.combo_layout.currentData() == "stage_blocking"):
            QTimer.singleShot(0, self._on_blocking_changed)

        try:
            loop.exec()
            return int(self.result())
        finally:
            self._release_media()
            try:
                host.removeEventFilter(resize_flt)
            except Exception:
                pass
            if getattr(host, "_active_overlay_dialog", None) is self:
                setattr(host, "_active_overlay_dialog", None)
            self.setParent(None)
            backdrop.hide()
            backdrop.deleteLater()

    def showEvent(self, event):
        super().showEvent(event)
        if not getattr(self, "_restored_custom_pos", False) or (self.combo_layout.currentData() == "stage_blocking"):
            QTimer.singleShot(0, self._on_blocking_changed)

    def _get_canvas_timeline_start(self) -> float:
        edit_origin = getattr(self, "_edit_origin_start", None)
        if edit_origin is not None:
            return max(0.0, float(edit_origin))
        return max(0.0, float(self.start_time))

    def _get_current_rel_canvas_sec(self) -> float:
        dur = max(0.2, float(self.spin_dur.value()))
        if self._source_mode == "file" and self.media_type == "video" and self._vid_dur_sec > 0.05:
            t_in = max(0.0, float(getattr(self, "_trim_in_sec", 0.0) or 0.0))
            cur_s = (self.slider_scrub.value() / 1000.0) * self._vid_dur_sec
            return max(0.0, min(dur, cur_s - t_in))
        return max(0.0, min(dur, (self.slider_scrub.value() / 1000.0) * dur))

    @staticmethod
    def _eval_stage_v_coord(y_val: float, z_val: float, v_mode: str = "3d") -> float:
        """Unified 3D Front-Elevated Stage Camera projection matching Preview 3D 1:1 (+Z up, +Y upstage, -Y front)."""
        return -(float(z_val) + float(y_val) * 0.55)

    def _compute_raw_blocking_norm_pts(self, proj_t: float) -> List[Tuple[float, float]]:
        """Projects 3D Stage Blocking at proj_t into Stage-Center-Anchored (X=0, Z=1.8, Y=0) Canvas coordinates [0..1]."""
        from ..core.blocking import StageBlockingEngine
        tracks = self.project.tracks
        n = max(1, len(tracks))
        if not tracks:
            return [(0.5, 0.5)]
        tids = [t.id for t in tracks]
        formations = getattr(self.project, "blocking_formations", [])
        pos_map = StageBlockingEngine.sample_positions_at(formations, tids, proj_t)
        raw_xyz = [pos_map.get(tid, (float(i) * 1.6, 0.0, 1.8, math.pi * 0.5)) for i, tid in enumerate(tids)]

        b_cache = self._blocking_bounds_cache
        R_PHYS = CANVAS_R_PHYS
        if b_cache is None:
            xs = [v[0] for v in raw_xyz]
            vs = [self._eval_stage_v_coord(v[1], v[2]) for v in raw_xyz]
            cx_m, floor_line_ny = 0.0, CANVAS_FLOOR_LINE_NY
            max_dx = max([abs(x - cx_m) for x in xs] or [0.0])
            max_top_m = max([(-v) + R_PHYS for v in vs] or [2.52])
            phys_w = max(9.2, 2.0 * max_dx + 2.0 * R_PHYS + 0.50)
            phys_h = max(3.6, max_top_m + 0.30)
            v_mode = "3d"
        else:
            cx_m, floor_line_ny, phys_w, phys_h, v_mode = b_cache

        cr = self.preview._canvas_rect()
        cw_eff = max(320.0, float(cr.width()))
        ch_eff = max(200.0, float(cr.height()))
        ppm = min((cw_eff * 0.90) / max(0.5, phys_w), (ch_eff * 0.91) / max(0.5, phys_h))
        rad_px_phys = R_PHYS * ppm
        self.preview.base_norm_radius = max(0.06, min(0.38, rad_px_phys / max(1.0, min(cw_eff, ch_eff))))
        v_floor = self._eval_stage_v_coord(0.0, 0.72, v_mode)
        self.preview.floor_line_norm_y = floor_line_ny
        self.preview.floor_norm_y = max(0.40, min(0.95, floor_line_ny + (v_floor * ppm) / ch_eff))

        pts: List[Tuple[float, float]] = []
        for idx in range(n):
            xv = raw_xyz[idx][0]
            vv = self._eval_stage_v_coord(raw_xyz[idx][1], raw_xyz[idx][2], v_mode)
            dx_px = (xv - cx_m) * ppm
            nx = 0.50 + dx_px / cw_eff
            ny = floor_line_ny + (vv * ppm) / ch_eff
            pts.append((max(0.04, min(0.96, nx)), max(0.06, min(0.95, ny))))
        return pts

    def _sample_canvas_blocking_positions(self, proj_t: float) -> List[Tuple[float, float]]:
        """Samples 3D Stage Blocking at proj_t + smoothly interpolates any per-keyframe Yellow-Dot custom deltas!"""
        base_pts = self._compute_raw_blocking_norm_pts(proj_t)
        if not self._kf_custom_deltas:
            return base_pts
        formations = sorted(getattr(self.project, "blocking_formations", []), key=lambda f: f.start_time)
        n = len(base_pts)
        zeros = [(0.0, 0.0)] * n
        if not formations:
            d0 = self._kf_custom_deltas.get("__default__", zeros)
            return [
                (max(0.04, min(0.96, bx + (d0[i][0] if i < len(d0) else 0.0))),
                 max(0.06, min(0.94, by + (d0[i][1] if i < len(d0) else 0.0))))
                for i, (bx, by) in enumerate(base_pts)
            ]

        deltas = zeros
        if proj_t <= formations[0].start_time:
            deltas = self._kf_custom_deltas.get(formations[0].id, zeros)
        else:
            prev_f = formations[0]
            matched = False
            for idx in range(1, len(formations)):
                curr_f = formations[idx]
                if proj_t < prev_f.end_time:
                    deltas = self._kf_custom_deltas.get(prev_f.id, zeros)
                    matched = True
                    break
                if curr_f.start_time > prev_f.end_time + 1e-4 and proj_t < curr_f.start_time:
                    u = (proj_t - prev_f.end_time) / max(1e-4, curr_f.start_time - prev_f.end_time)
                    u = max(0.0, min(1.0, u))
                    s = u * u * (3.0 - 2.0 * u)
                    d_a = self._kf_custom_deltas.get(prev_f.id, zeros)
                    d_b = self._kf_custom_deltas.get(curr_f.id, zeros)
                    deltas = [
                        (
                            (d_a[i][0] if i < len(d_a) else 0.0) * (1.0 - s) + (d_b[i][0] if i < len(d_b) else 0.0) * s,
                            (d_a[i][1] if i < len(d_a) else 0.0) * (1.0 - s) + (d_b[i][1] if i < len(d_b) else 0.0) * s,
                        )
                        for i in range(n)
                    ]
                    matched = True
                    break
                if proj_t < curr_f.start_time:
                    deltas = self._kf_custom_deltas.get(prev_f.id, zeros)
                    matched = True
                    break
                prev_f = curr_f
            if not matched:
                deltas = self._kf_custom_deltas.get(formations[-1].id, zeros)

        return [
            (
                max(0.04, min(0.96, bx + (deltas[i][0] if i < len(deltas) else 0.0))),
                max(0.06, min(0.94, by + (deltas[i][1] if i < len(deltas) else 0.0))),
            )
            for i, (bx, by) in enumerate(base_pts)
        ]

    def _is_in_blocking_transition(self, proj_t: float) -> bool:
        formations = sorted(getattr(self.project, "blocking_formations", []), key=lambda f: f.start_time)
        for idx in range(1, len(formations)):
            p_end = float(formations[idx - 1].end_time)
            c_st = float(formations[idx].start_time)
            if c_st > p_end + 1e-4 and (p_end + 0.01 < proj_t < c_st - 0.01):
                return True
        return False

    def _rel_to_scrub_val(self, rel_sec: float) -> int:
        dur = max(0.2, float(self.spin_dur.value()))
        r_cl = max(0.0, min(dur, float(rel_sec)))
        if self._source_mode == "file" and self.media_type == "video" and self._vid_dur_sec > 0.05:
            t_in = max(0.0, float(getattr(self, "_trim_in_sec", 0.0) or 0.0))
            return max(0, min(1000, int(round(((t_in + r_cl) / self._vid_dur_sec) * 1000.0))))
        return max(0, min(1000, int(round((r_cl / dur) * 1000.0))))

    def _init_timeline_audio_sync(self):
        """Connects Canvas Studio to the main Timeline's audio/video track for 1:1 synchronized slice playback & waveform."""
        try:
            from PySide6.QtCore import QUrl
            from PySide6.QtMultimedia import QMediaPlayer, QAudioOutput, QMediaDevices
        except Exception:
            return

        aud_path = getattr(self.project, "audio_path", None)
        aud_off = float(getattr(self.project, "audio_start_time", 0.0) or 0.0)
        aud_dur = float(getattr(self.project, "audio_duration", 0.0) or 0.0)

        # Walk up parent chain to locate MainWindow for pre-decoded RAM waveform peaks
        host_win = self.parent()
        while host_win is not None and not hasattr(host_win, "audio_mgr"):
            host_win = host_win.parent()

        peaks = np.zeros(0, dtype=np.float32)
        if aud_path and os.path.exists(aud_path):
            if host_win is not None and getattr(host_win.audio_mgr, "waveform_peaks", None) is not None and len(host_win.audio_mgr.waveform_peaks) > 0:
                peaks = np.asarray(host_win.audio_mgr.waveform_peaks, dtype=np.float32)
                if aud_dur <= 0.05:
                    aud_dur = float(getattr(host_win.audio_mgr, "duration_sec", 0.0) or 0.0)
        elif getattr(self.project, "video_path", None) and os.path.exists(str(self.project.video_path)):
            aud_path = str(self.project.video_path)
            if host_win is not None and hasattr(host_win, "timeline_view"):
                at = host_win.timeline_view.audio_track
                aud_off = float(getattr(at, "video_start_time", 0.0) or 0.0)
                aud_dur = float(getattr(at, "video_duration", 0.0) or 0.0)
                vpks = getattr(at, "video_waveform_peaks", None)
                if vpks is not None and len(vpks) > 0:
                    peaks = np.asarray(vpks, dtype=np.float32)

        if aud_path and os.path.exists(aud_path) and len(peaks) == 0:
            try:
                from ..core.audio_manager import AudioManager
                samples, _sr, d_dec = AudioManager.decode_pcm_file(aud_path, timeout_ms=2500)
                if d_dec > 0.05:
                    aud_dur = d_dec
                if samples is not None and len(samples) > 0:
                    peaks = AudioManager._bin_max(np.abs(samples).astype(np.float32), 1600)
            except Exception:
                pass

        self._aud_timeline_offset = aud_off
        self._aud_total_dur = max(0.0, aud_dur)
        self._aud_full_peaks = peaks

        if aud_path and os.path.exists(aud_path):
            try:
                self._aud_player = QMediaPlayer(self)
                def_dev = QMediaDevices.defaultAudioOutput()
                self._aud_out = QAudioOutput(def_dev, self) if not def_dev.isNull() else QAudioOutput(self)
                self._aud_out.setVolume(0.95)
                self._aud_player.setAudioOutput(self._aud_out)
                self._aud_player.setSource(QUrl.fromLocalFile(os.path.abspath(aud_path)))
                self._aud_has_source = True
            except Exception:
                self._aud_has_source = False
        else:
            self._aud_has_source = False
            if hasattr(self, "btn_audio_mute"):
                self.btn_audio_mute.setText("🔇")
                self.btn_audio_mute.setToolTip("Belum ada lagu di Timeline utama")

    def _on_audio_mute_toggled(self, muted: bool):
        self._aud_muted = bool(muted)
        self.btn_audio_mute.setText("🔇" if self._aud_muted else "🔊")
        if self._aud_out is not None:
            try:
                self._aud_out.setMuted(self._aud_muted)
            except Exception:
                pass
        if self._aud_muted and self._aud_player is not None:
            try:
                self._aud_player.pause()
            except Exception:
                pass
        elif self._is_playing:
            self._sync_canvas_audio(True, force_seek=True)

    def _refresh_audio_waveform_and_pill(self):
        """Updates the `🎵 MM:SS.x–MM:SS.x` Timeline slice badge & extracts the exact waveform slice `[t_origin .. t_origin + dur]`."""
        t0 = self._get_canvas_timeline_start()
        dur = max(0.2, float(self.spin_dur.value()))
        t1 = t0 + dur
        if hasattr(self, "lbl_audio_slice"):
            if self._aud_has_source:
                self.lbl_audio_slice.setText(f"🎵 {int(t0//60):02d}:{t0%60:04.1f}–{int(t1//60):02d}:{t1%60:04.1f}")
            else:
                self.lbl_audio_slice.setText(f"🎵 {int(t0//60):02d}:{t0%60:04.1f} • No Track")

        if len(self._aud_full_peaks) > 1 and self._aud_total_dur > 0.05:
            n_full = len(self._aud_full_peaks)
            n_out = 160
            ts = np.linspace(t0 - self._aud_timeline_offset, t1 - self._aud_timeline_offset, n_out, dtype=np.float32)
            out_p = np.zeros(n_out, dtype=np.float32)
            valid = (ts >= 0.0) & (ts < self._aud_total_dur)
            if np.any(valid):
                idxs = np.clip(((ts[valid] / self._aud_total_dur) * n_full).astype(np.int32), 0, n_full - 1)
                out_p[valid] = self._aud_full_peaks[idxs]
                pk_max = float(np.max(out_p))
                if pk_max > 0.02:
                    out_p = np.clip(out_p / max(0.25, pk_max), 0.0, 1.0)
            self.slider_scrub.setAudioPeaks(out_p)
        else:
            self.slider_scrub.setAudioPeaks(np.zeros(0, dtype=np.float32))
        self._rebuild_markings_ui()
        self._rebuild_media_lane_ui()

    def _anchor_play_clock(self, rel_sec: Optional[float] = None):
        """Anchors wall-clock playback timer to exact relative Canvas seconds for zero-drift 1.0x sync."""
        self._play_wall_t0 = time.perf_counter()
        self._play_rel_t0 = max(
            0.0,
            self._get_current_rel_canvas_sec() if rel_sec is None else float(rel_sec),
        )

    def _sync_canvas_audio(self, should_play: bool, force_seek: bool = False):
        """Keeps Timeline audio locked cleanly to `[t_origin .. t_origin + dur]` without WASAPI buffer-flush lag."""
        if self._aud_player is None or not self._aud_has_source:
            return
        try:
            from PySide6.QtMultimedia import QMediaPlayer
            if not should_play or self._aud_muted:
                if self._aud_player.playbackState() == QMediaPlayer.PlaybackState.PlayingState:
                    self._aud_player.pause()
                return
            rel_s = self._get_current_rel_canvas_sec()
            song_sec = (self._get_canvas_timeline_start() + rel_s) - self._aud_timeline_offset
            total_d = self._aud_total_dur if self._aud_total_dur > 0.1 else (self._aud_player.duration() / 1000.0)
            if song_sec < -0.02 or (total_d > 0.1 and song_sec >= total_d - 0.03):
                if self._aud_player.playbackState() == QMediaPlayer.PlaybackState.PlayingState:
                    self._aud_player.pause()
                return
            target_ms = max(0, int(round(max(0.0, song_sec) * 1000.0)))
            now_w = time.perf_counter()
            is_playing_now = (self._aud_player.playbackState() == QMediaPlayer.PlaybackState.PlayingState)
            if force_seek:
                if not getattr(self, "_in_play_tick", False):
                    self._anchor_play_clock(rel_s)
                if (not is_playing_now) or ((now_w - getattr(self, "_last_aud_seek_wall", 0.0)) >= 0.09):
                    self._aud_player.setPosition(target_ms)
                    self._last_aud_seek_wall = now_w
            elif not is_playing_now:
                self._aud_player.setPosition(target_ms)
                self._last_aud_seek_wall = now_w
            else:
                cur_ms = int(self._aud_player.position())
                # Only hard-reseek if genuinely drifted (>650ms) and spaced >=1.2s apart so audio never stutters!
                if (now_w - getattr(self, "_last_aud_seek_wall", 0.0)) > 1.2 and abs(cur_ms - target_ms) > 650:
                    self._aud_player.setPosition(target_ms)
                    self._last_aud_seek_wall = now_w
            if not is_playing_now:
                self._aud_player.play()
        except Exception:
            pass

    def _seed_timeline_markings_into_canvas(self):
        """Pulls any Timeline beat markers inside `[t_origin .. t_origin + dur]` into Canvas markings on open."""
        t0 = self._get_canvas_timeline_start()
        dur = max(0.2, float(self.spin_dur.value()))
        existing = list(self._canvas_markings)
        for m in getattr(self.project, "markers", []) or []:
            rt = round(float(m.time_sec) - t0, 3)
            if -0.01 <= rt <= dur + 0.01:
                rt_cl = max(0.0, min(dur, rt))
                if not any(abs(rt_cl - ex) <= 0.06 for ex in existing):
                    existing.append(rt_cl)
        existing.sort()
        self._canvas_markings = existing
        self._rebuild_markings_ui()

    def _rebuild_markings_ui(self):
        dur = max(0.2, float(self.spin_dur.value()))
        valid_m = sorted([round(r, 3) for r in self._canvas_markings if 0.0 <= r <= dur + 0.02])
        marks_ui = [
            (self._rel_to_scrub_val(r), f"M{i + 1}", r)
            for i, r in enumerate(valid_m)
        ]
        self.slider_scrub.setMarkings(marks_ui)

    def _add_beat_marking_at_playhead(self):
        """Shortcut `M` / `✦ Mark (M)`: drops a Beat Marking pin at current playhead while keeping preview + audio playing!"""
        self._push_canvas_undo()
        dur = max(0.2, float(self.spin_dur.value()))
        rel_s = round(max(0.0, min(dur, self._get_current_rel_canvas_sec())), 3)
        if not any(abs(rel_s - m) <= 0.06 for m in self._canvas_markings):
            self._canvas_markings.append(rel_s)
            self._canvas_markings.sort()
        self._selected_lane_target = ("mark", rel_s)
        self._rebuild_markings_ui()
        if not self._is_playing:
            self.slider_scrub.setSelectedItem("mark", self._rel_to_scrub_val(rel_s))

    def _rebuild_media_lane_ui(self, active_rel_s: Optional[float] = None):
        dur = max(0.2, float(self.spin_dur.value()))
        self._media_keyframes.sort(key=lambda k: float(k.get("rel_t", 0.0)))
        r_cur = self._get_current_rel_canvas_sec() if active_rel_s is None else float(active_rel_s)
        act_v = None
        ui_list: List[Tuple[int, str, str]] = []
        for idx_m, mk in enumerate(self._media_keyframes):
            rt = max(0.0, min(dur, float(mk.get("rel_t", 0.0))))
            kv = self._rel_to_scrub_val(rt)
            lbl = f"Motion #{idx_m + 1} ({rt:.1f}s)"
            ui_list.append((kv, lbl, str(mk.get("id", f"mk_{idx_m}"))))
            if not self._is_playing and (abs(rt - r_cur) <= 0.07 or abs(kv - self.slider_scrub.value()) <= 3):
                act_v = kv
        self.slider_scrub.setMediaKeyframes(ui_list, act_v, interp_mode=self._media_interp_mode)

    def _add_media_keyframe_at_playhead(self):
        """Explicit `+◆` on `🟣 MATERI`: locks/inserts a Media Pan/Zoom/Rot keyframe at current playhead (keeps playing if active!)."""
        import uuid
        self._push_canvas_undo()
        dur = max(0.2, float(self.spin_dur.value()))
        rel_s = round(max(0.0, min(dur, self._get_current_rel_canvas_sec())), 3)
        cur_vals = {
            "scale_x": int(self.slider_sx.value()),
            "scale_y": int(self.slider_sy.value()),
            "offset_x": int(self.slider_ox.value()),
            "offset_y": int(self.slider_oy.value()),
            "rotation": int(self.slider_rot.value()),
        }
        existing = next((mk for mk in self._media_keyframes if abs(float(mk.get("rel_t", 0.0)) - rel_s) <= 0.08), None)
        if existing is not None:
            existing.update(cur_vals)
            kf_id = existing["id"]
        else:
            if not self._media_keyframes and rel_s > 0.12:
                # Also anchor start position at 0.0s so transition from 0.0s -> rel_s is well-defined
                base0 = dict(self._base_media_xform)
                base0["id"] = str(uuid.uuid4())[:8]
                base0["rel_t"] = 0.0
                self._media_keyframes.append(base0)
            kf_id = str(uuid.uuid4())[:8]
            entry = {"id": kf_id, "rel_t": rel_s}
            entry.update(cur_vals)
            self._media_keyframes.append(entry)
        self._media_keyframes.sort(key=lambda k: float(k.get("rel_t", 0.0)))
        self._selected_lane_target = ("media", kf_id)
        self._rebuild_media_lane_ui(rel_s)
        if not self._is_playing:
            self.slider_scrub.setSelectedItem("media", self._rel_to_scrub_val(rel_s))
            self._sync_live_blocking_at_rel_sec(rel_s)

    def _record_or_update_media_kf_from_ui(self):
        """CapCut-style Auto-Keyframe when user drags Media Frame or adjusts Zoom/Scale/Pan/Rot sliders!"""
        if getattr(self, "_applying_interpolated_media", False) or getattr(self, "_restoring_undo", False):
            return
        import uuid
        cur_vals = {
            "scale_x": int(self.slider_sx.value()),
            "scale_y": int(self.slider_sy.value()),
            "offset_x": int(self.slider_ox.value()),
            "offset_y": int(self.slider_oy.value()),
            "rotation": int(self.slider_rot.value()),
        }
        dur = max(0.2, float(self.spin_dur.value()))
        rel_s = round(max(0.0, min(dur, self._get_current_rel_canvas_sec())), 3)

        if not self._media_keyframes:
            if rel_s <= 0.12:
                self._base_media_xform = dict(cur_vals)
                return
            # User moved playhead past 0.12s (e.g. onto Marking M1) and dragged media -> auto-create KF1@0s + KF2@rel_s!
            kf0 = {"id": str(uuid.uuid4())[:8], "rel_t": 0.0}
            kf0.update(self._base_media_xform)
            kf1_id = str(uuid.uuid4())[:8]
            kf1 = {"id": kf1_id, "rel_t": rel_s}
            kf1.update(cur_vals)
            self._media_keyframes = [kf0, kf1]
            self._selected_lane_target = ("media", kf1_id)
            self._rebuild_media_lane_ui(rel_s)
            return

        existing = next((mk for mk in self._media_keyframes if abs(float(mk.get("rel_t", 0.0)) - rel_s) <= 0.08), None)
        if existing is not None:
            existing.update(cur_vals)
            self._selected_lane_target = ("media", existing["id"])
        else:
            kf_id = str(uuid.uuid4())[:8]
            entry = {"id": kf_id, "rel_t": rel_s}
            entry.update(cur_vals)
            self._media_keyframes.append(entry)
            self._media_keyframes.sort(key=lambda k: float(k.get("rel_t", 0.0)))
            self._selected_lane_target = ("media", kf_id)
        if abs(rel_s) <= 0.08:
            self._base_media_xform = dict(cur_vals)
        self._rebuild_media_lane_ui(rel_s)

    def _on_media_curve_changed(self):
        self._media_interp_mode = "smooth"
        self._rebuild_media_lane_ui()
        self._sync_live_media_at_rel_sec()

    def _sync_live_media_at_rel_sec(self, rel_sec: Optional[float] = None) -> Optional[int]:
        """Evaluates `🟣 MATERI` keyframes at `rel_sec` and updates preview + sliders without feedback loops."""
        r_s = self._get_current_rel_canvas_sec() if rel_sec is None else max(0.0, float(rel_sec))
        if not self._media_keyframes:
            self.slider_scrub.setActiveMediaKeyframe(None)
            return None

        meta_tmp = {
            "scale_x": self._base_media_xform.get("scale_x", 100),
            "scale_y": self._base_media_xform.get("scale_y", 100),
            "offset_x": self._base_media_xform.get("offset_x", 0),
            "offset_y": self._base_media_xform.get("offset_y", 0),
            "rotation": self._base_media_xform.get("rotation", 0),
            "media_keyframes": self._media_keyframes,
            "media_interp_mode": self._media_interp_mode,
        }
        sx_f, sy_f, ox_f, oy_f, rot_d = eval_canvas_media_transform_at(meta_tmp, r_s)
        sx_i = int(round(sx_f * 100.0))
        sy_i = int(round(sy_f * 100.0))
        ox_i = int(round(ox_f * 100.0))
        oy_i = int(round(oy_f * 100.0))
        rot_i = int(round(rot_d))

        self._applying_interpolated_media = True
        try:
            self.slider_sx.setValue(sx_i)
            self.slider_sy.setValue(sy_i)
            self.slider_ox.setValue(ox_i)
            self.slider_oy.setValue(oy_i)
            self.slider_rot.setValue(rot_i)
            self.preview.scale_x = sx_f
            self.preview.scale_y = sy_f
            self.preview.offset_x = ox_f
            self.preview.offset_y = oy_f
            self.preview.rotation_deg = rot_d
        finally:
            self._applying_interpolated_media = False

        act_idx = None
        act_val = None
        for idx_m, mk in enumerate(self._media_keyframes):
            rt = float(mk.get("rel_t", 0.0))
            kv = self._rel_to_scrub_val(rt)
            if abs(rt - r_s) <= 0.07 or abs(kv - self.slider_scrub.value()) <= 3:
                act_idx = idx_m + 1
                act_val = kv
                break
        self.slider_scrub.setActiveMediaKeyframe(None if self._is_playing else act_val)
        return act_idx

    def _ensure_editable_blocking_formation(self, fm_id: Optional[str], fallback_rel_s: float = 0.0):
        """Materializes `"__default__"` or pre-clip inherited formations into a local editable BlockingFormationClip."""
        from ..core.blocking import BlockingFormationClip, StageBlockingEngine
        t_origin = self._get_canvas_timeline_start()
        dur = max(0.2, float(self.spin_dur.value()))
        t_end = t_origin + dur
        if not hasattr(self.project, "blocking_formations") or self.project.blocking_formations is None:
            self.project.blocking_formations = []
        forms = self.project.blocking_formations
        fm = next((f for f in forms if f.id == fm_id), None) if (fm_id and fm_id != "__default__") else None
        if fm is not None and float(fm.start_time) >= t_origin - 0.02:
            return fm

        tids = [t.id for t in self.project.tracks]
        sample_t = round(t_origin + max(0.0, float(fallback_rel_s)), 3)
        if forms and tids:
            pm = StageBlockingEngine.sample_positions_at(forms, tids, sample_t)
            pos_dict = {
                tid: {
                    "x": round(float(pm.get(tid, (0.0, 0.0, 1.8, 1.57))[0]), 2),
                    "y": round(float(pm.get(tid, (0.0, 0.0, 1.8, 1.57))[1]), 2),
                    "z": round(float(pm.get(tid, (0.0, 0.0, 1.8, 1.57))[2]), 2),
                    "delay": 0.0,
                    "facing": "front",
                }
                for tid in tids
            }
        else:
            pos_dict = self._generate_flat_canvas_preset_positions(tids, "line")

        if fm is not None and float(fm.start_time) < t_origin - 0.02:
            fm.duration = max(0.20, round(t_origin - float(fm.start_time) - 0.02, 3))

        nxt_list = [f for f in forms if f.start_time > sample_t + 0.05]
        max_end = min(t_end, min(float(f.start_time) - 0.02 for f in nxt_list)) if nxt_list else t_end
        new_dur = max(0.25, round(max_end - sample_t, 3))
        new_fm = BlockingFormationClip(
            name=f"Block #{len(forms) + 1}" if forms else "Block #1",
            start_time=sample_t,
            duration=new_dur,
            transition_dur=0.6,
            preset=fm.preset if fm is not None else "line",
            positions=pos_dict,
        )
        if "__default__" in self._kf_custom_deltas:
            self._kf_custom_deltas[new_fm.id] = list(self._kf_custom_deltas.pop("__default__"))
        forms.append(new_fm)
        forms.sort(key=lambda f: f.start_time)
        self._blocking_edited_in_canvas = True
        return new_fm

    def _on_scrubber_item_moved(self, kind: str, idx: int, new_val: int):
        """Handles live horizontal dragging & resizing of Markings (M), Blocking KFs/Boxes (🟡), and Motion KFs (🟣)."""
        dur = max(0.2, float(self.spin_dur.value()))
        if self._source_mode == "file" and self.media_type == "video" and self._vid_dur_sec > 0.05:
            t_in = max(0.0, float(getattr(self, "_trim_in_sec", 0.0) or 0.0))
            new_rel = round(max(0.0, min(dur, (new_val / 1000.0) * self._vid_dur_sec - t_in)), 3)
        else:
            new_rel = round(max(0.0, min(dur, (new_val / 1000.0) * dur)), 3)

        if kind == "mark" and 0 <= idx < len(self._canvas_markings):
            self._canvas_markings[idx] = new_rel
            sorted_idx = sorted(range(len(self._canvas_markings)), key=lambda i: self._canvas_markings[i])
            new_idx = sorted_idx.index(idx)
            self._canvas_markings.sort()
            self.slider_scrub._drag_item_idx = new_idx
            self._selected_lane_target = ("mark", self._canvas_markings[new_idx])
            self._rebuild_markings_ui()
            self.slider_scrub.setSelectedItem("mark", self._rel_to_scrub_val(self._canvas_markings[new_idx]))
            self._sync_live_blocking_at_rel_sec(new_rel)
        elif kind == "media":
            is_mouse_drag = (getattr(self.slider_scrub, "_drag_mode", None) == "item")
            drag_id = (getattr(self.slider_scrub, "_drag_item_id", "") or "") if is_mouse_drag else ""
            mk = next((m for m in self._media_keyframes if str(m.get("id", "")) == drag_id), None) if drag_id else None
            if mk is None and 0 <= idx < len(self._media_keyframes):
                mk = self._media_keyframes[idx]
            if mk is None:
                return
            mk_id = str(mk.get("id", ""))
            mk["rel_t"] = new_rel
            if abs(new_rel) <= 0.05:
                self._base_media_xform = {
                    "scale_x": int(mk.get("scale_x", 100)),
                    "scale_y": int(mk.get("scale_y", 100)),
                    "offset_x": int(mk.get("offset_x", 0)),
                    "offset_y": int(mk.get("offset_y", 0)),
                    "rotation": int(mk.get("rotation", 0)),
                }
            self._media_keyframes.sort(key=lambda m: float(m.get("rel_t", 0.0)))
            new_idx = next((i for i, m in enumerate(self._media_keyframes) if m.get("id") == mk_id), idx)
            if is_mouse_drag:
                self.slider_scrub._drag_item_idx = new_idx
                self.slider_scrub._drag_item_id = mk_id
            self._selected_lane_target = ("media", mk_id)
            self._rebuild_media_lane_ui(new_rel)
            self.slider_scrub.setSelectedItem("media", self._rel_to_scrub_val(new_rel))
            self._sync_live_blocking_at_rel_sec(new_rel)
        elif kind in ("blocking", "blocking_resize_r", "blocking_resize_l"):
            is_mouse_drag = (getattr(self.slider_scrub, "_drag_mode", None) == "item")
            drag_id = (getattr(self.slider_scrub, "_drag_item_id", "") or "") if is_mouse_drag else ""
            if not drag_id and 0 <= idx < len(self._canvas_keyframes):
                drag_id = str(self._canvas_keyframes[idx].get("id", ""))
            fm = self._ensure_editable_blocking_formation(drag_id, fallback_rel_s=0.0)
            if fm is None:
                return
            t_origin = self._get_canvas_timeline_start()
            t_end = t_origin + dur
            forms_sorted = sorted(self.project.blocking_formations, key=lambda f: f.start_time)
            if kind == "blocking_resize_r":
                nxt_list = [f for f in forms_sorted if f is not fm and float(f.start_time) > float(fm.start_time) + 0.02]
                max_end = min(t_end, min(float(f.start_time) - 0.02 for f in nxt_list)) if nxt_list else t_end
                target_end = max(float(fm.start_time) + 0.15, min(max_end, t_origin + new_rel))
                fm.duration = round(max(0.15, target_end - float(fm.start_time)), 3)
                sync_rel = max(0.0, float(fm.start_time) - t_origin)
            elif kind == "blocking_resize_l":
                orig_end = float(fm.end_time)
                prv_list = [f for f in forms_sorted if f is not fm and float(f.start_time) < float(fm.start_time) - 0.02]
                min_st = max(t_origin, max(float(f.end_time) + 0.02 for f in prv_list)) if prv_list else t_origin
                new_st = round(max(min_st, min(orig_end - 0.15, t_origin + new_rel)), 3)
                fm.start_time = new_st
                fm.duration = round(max(0.15, orig_end - new_st), 3)
                sync_rel = max(0.0, new_st - t_origin)
            else:
                # Sliding whole blocking keyframe / block left or right
                new_start = round(max(t_origin, min(t_end - 0.15, t_origin + new_rel)), 3)
                prv_list = [f for f in forms_sorted if f is not fm and float(f.start_time) < new_start]
                if prv_list:
                    pf = prv_list[-1]
                    if float(pf.end_time) > new_start - 0.02:
                        pf.duration = max(0.15, round(new_start - float(pf.start_time) - 0.02, 3))
                        if float(pf.end_time) > new_start:
                            new_start = round(float(pf.end_time) + 0.02, 3)
                nxt_list = [f for f in forms_sorted if f is not fm and float(f.start_time) > new_start + 0.02]
                max_end = min(t_end, min(float(f.start_time) - 0.02 for f in nxt_list)) if nxt_list else t_end
                fm.start_time = new_start
                if fm.end_time > max_end:
                    fm.duration = max(0.15, round(max_end - new_start, 3))
                sync_rel = max(0.0, fm.start_time - t_origin)

            self.project.blocking_formations.sort(key=lambda f: f.start_time)
            self._blocking_edited_in_canvas = True
            self._selected_lane_target = ("blocking", fm.id)
            self.slider_scrub._drag_item_id = fm.id
            self._rebuild_blocking_keyframes_and_bounds()
            new_idx = next((i for i, k in enumerate(self._canvas_keyframes) if k.get("id") == fm.id), idx)
            self.slider_scrub._drag_item_idx = new_idx
            self.slider_scrub.setSelectedItem("blocking", self._rel_to_scrub_val(max(0.0, fm.start_time - t_origin)))
            self._sync_live_blocking_at_rel_sec(sync_rel)

    def _on_lane_item_clicked(self, kind: str, idx: int):
        if self._is_playing:
            self._toggle_play()
        if kind == "none":
            self._selected_lane_target = None
            return
        if kind == "mark" and 0 <= idx < len(self._canvas_markings):
            self._selected_lane_target = ("mark", self._canvas_markings[idx])
        elif kind == "blocking" and 0 <= idx < len(self._canvas_keyframes):
            self._selected_lane_target = ("blocking", self._canvas_keyframes[idx]["id"])
        elif kind == "media" and 0 <= idx < len(self._media_keyframes):
            self._selected_lane_target = ("media", self._media_keyframes[idx]["id"])
        self._sync_live_blocking_at_rel_sec()

    def _on_shortcut_del_kf(self):
        if self._is_typing_in_input():
            return
        self._delete_active_keyframe()

    def _rebuild_blocking_keyframes_and_bounds(self):
        """Rebuilds Yellow Keyframe Dots strictly within [t_origin .. t_origin + spin_dur] & unified physical bounds."""
        mode = self.combo_layout.currentData() or "stage_blocking"
        if mode != "stage_blocking":
            self._canvas_keyframes = []
            self._blocking_bounds_cache = None
            self.slider_scrub.setYellowKeyframes([], None)
            self.preview.can_drag_devices = True
            self.preview.blocking_badge = ("", "")
            return

        t_origin = self._get_canvas_timeline_start()
        dur = max(0.2, float(self.spin_dur.value()))
        t_end = t_origin + dur
        formations = sorted(getattr(self.project, "blocking_formations", []), key=lambda f: f.start_time)
        tids = [t.id for t in self.project.tracks]

        # 1. Unified physical stage bounds across the ENTIRE [t_origin .. t_end] window so umbrellas move naturally!
        if tids:
            from ..core.blocking import StageBlockingEngine
            sample_ts = {t_origin, t_end}
            for fm in formations:
                if fm.end_time >= t_origin - 0.05 and fm.start_time <= t_end + 0.05:
                    sample_ts.add(max(t_origin, min(t_end, float(fm.start_time))))
                    sample_ts.add(max(t_origin, min(t_end, float(fm.end_time))))
            all_x, all_y, all_z = [], [], []
            for st_t in sorted(sample_ts):
                pm = StageBlockingEngine.sample_positions_at(formations, tids, st_t)
                for i, tid in enumerate(tids):
                    xyz = pm.get(tid, (float(i) * 1.6, 0.0, 1.8, math.pi * 0.5))
                    all_x.append(xyz[0])
                    all_y.append(xyz[1])
                    all_z.append(xyz[2])
            if all_x:
                all_v = [self._eval_stage_v_coord(all_y[k], all_z[k]) for k in range(len(all_x))]
                R_PHYS = CANVAS_R_PHYS
                cx_m = 0.0
                max_dx = max([abs(x - cx_m) for x in all_x] or [0.0])
                max_top_m = max([(-v) + R_PHYS for v in all_v] or [2.52])
                phys_w = max(9.2, 2.0 * max_dx + 2.0 * R_PHYS + 0.50)
                phys_h = max(3.6, max_top_m + 0.30)
                self._blocking_bounds_cache = (cx_m, CANVAS_FLOOR_LINE_NY, phys_w, phys_h, "3d")

        # 2. Collect Yellow Keyframes & Yellow Transition Dashed Segments strictly within [t_origin .. t_end]
        def _rel_to_scrub_val(rel_sec: float) -> int:
            if self._source_mode == "file" and self.media_type == "video" and self._vid_dur_sec > 0.05:
                t_in = max(0.0, float(getattr(self, "_trim_in_sec", 0.0) or 0.0))
                return max(0, min(1000, int(round(((t_in + rel_sec) / self._vid_dur_sec) * 1000.0))))
            return max(0, min(1000, int(round((rel_sec / dur) * 1000.0))))

        kfs: List[Dict[str, Any]] = []
        for fm in formations:
            if fm.end_time > t_origin + 0.01 and fm.start_time < t_end - 0.01:
                rel_t = round(max(0.0, float(fm.start_time) - t_origin), 3)
                kv = _rel_to_scrub_val(rel_t)
                kfs.append({
                    "id": fm.id,
                    "name": fm.name,
                    "rel_t": rel_t,
                    "proj_t": t_origin + rel_t,
                    "val": kv,
                })

        # Collect visible transition gaps [prev_f.end_time .. curr_f.start_time] intersecting [t_origin .. t_end]
        trans_spans: List[Tuple[int, int]] = []
        for idx_f in range(1, len(formations)):
            p_end = float(formations[idx_f - 1].end_time)
            c_st = float(formations[idx_f].start_time)
            if c_st > p_end + 0.02 and c_st > t_origin + 0.01 and p_end < t_end - 0.01:
                r0 = max(0.0, p_end - t_origin)
                r1 = min(dur, c_st - t_origin)
                if r1 > r0 + 0.01:
                    trans_spans.append((_rel_to_scrub_val(r0), _rel_to_scrub_val(r1)))

        # Fallback when no blocking box overlaps [t_origin .. t_end] directly (and t_origin isn't mid-transition)
        if not kfs and not self._is_in_blocking_transition(t_origin):
            inh_id = "__default__"
            inh_name = "Blocking Awal"
            if formations:
                prevs = [fm for fm in formations if fm.start_time <= t_origin]
                inh_f = prevs[-1] if prevs else formations[0]
                inh_id, inh_name = inh_f.id, inh_f.name
            kfs.append({
                "id": inh_id,
                "name": inh_name,
                "rel_t": 0.0,
                "proj_t": t_origin,
                "val": _rel_to_scrub_val(0.0),
            })

        self._canvas_keyframes = kfs
        blocking_blocks: List[Tuple[int, int, str, str]] = []
        for fm in formations:
            if fm.end_time > t_origin + 0.01 and fm.start_time < t_end - 0.01:
                r0 = max(0.0, float(fm.start_time) - t_origin)
                r1 = min(dur, float(fm.end_time) - t_origin)
                if r1 > r0 + 0.01:
                    blocking_blocks.append((_rel_to_scrub_val(r0), _rel_to_scrub_val(r1), str(fm.name), str(fm.id)))
        if not blocking_blocks and kfs:
            blocking_blocks.append((_rel_to_scrub_val(0.0), _rel_to_scrub_val(dur), str(kfs[0]["name"]), str(kfs[0]["id"])))
        self.slider_scrub.setTimelineMeta(t_origin, dur, blocking_blocks)
        self.slider_scrub.setYellowKeyframes([(k["val"], k["name"], k["id"]) for k in kfs], None, transitions=trans_spans)

    def _get_active_yellow_keyframe(self, rel_sec: Optional[float] = None) -> Optional[Dict[str, Any]]:
        if (self.combo_layout.currentData() or "stage_blocking") != "stage_blocking":
            return None
        if not self._canvas_keyframes:
            return None
        cur_v = self.slider_scrub.value()
        r_s = self._get_current_rel_canvas_sec() if rel_sec is None else float(rel_sec)
        # 1. Exact/near slider dot match FIRST so integer 0..1000 rounding never misses or falls into transition!
        best = None
        best_dv = 9999
        for kf in self._canvas_keyframes:
            dv = abs(cur_v - kf["val"])
            if dv <= 3 and dv < best_dv:
                best = kf
                best_dv = dv
        if best is not None:
            return best

        proj_t = self._get_canvas_timeline_start() + r_s
        if self._is_in_blocking_transition(proj_t):
            return None
        for kf in self._canvas_keyframes:
            dv = abs(cur_v - kf["val"])
            dt = abs(r_s - kf["rel_t"])
            if (dv <= 7 or dt <= 0.07) and dv < best_dv:
                best = kf
                best_dv = dv
        return best

    def _get_exact_kf_sample_time(self, kf: Dict[str, Any]) -> float:
        """Returns a timestamp strictly inside `kf`'s target BlockingFormationClip so 0..1000 slider rounding NEVER lands 0.005s early on the previous blocking!"""
        fm = next((f for f in getattr(self.project, "blocking_formations", []) if f.id == kf.get("id")), None)
        base_t = float(kf.get("proj_t", self._get_canvas_timeline_start()))
        if fm is not None:
            eps = min(0.02, max(0.002, float(fm.duration) * 0.1))
            return min(float(fm.end_time) - 1e-4, max(float(fm.start_time) + eps, base_t + eps))
        return base_t + 0.005

    def _sync_live_blocking_at_rel_sec(self, rel_sec: Optional[float] = None):
        mode = self.combo_layout.currentData() or "stage_blocking"
        if mode != "stage_blocking":
            self.preview.can_drag_devices = True
            self.preview.blocking_badge = ("", "")
            self.slider_scrub.setActiveYellowKeyframe(None)
            return
        r_s = self._get_current_rel_canvas_sec() if rel_sec is None else max(0.0, float(rel_sec))
        proj_t = self._get_canvas_timeline_start() + r_s
        med_kf_idx = self._sync_live_media_at_rel_sec(r_s)

        active_kf = None if self._is_playing else self._get_active_yellow_keyframe(r_s)
        if active_kf is not None:
            sample_t = self._get_exact_kf_sample_time(active_kf)
            self.preview.norm_positions = self._sample_canvas_blocking_positions(sample_t)
            self.preview.can_drag_devices = True
            self.slider_scrub.setActiveYellowKeyframe(active_kf["val"])
            idx_kf = next((i + 1 for i, k in enumerate(self._canvas_keyframes) if k["id"] == active_kf["id"] and k["val"] == active_kf["val"]), 1)
            med_part = f" • Motion #{med_kf_idx}" if med_kf_idx is not None else ""
            self.preview.blocking_badge = ("unlocked", f"◆ Block #{idx_kf}{med_part}")
            self._sync_preset_combo_to_active_kf(active_kf)
        else:
            cur_v = self.slider_scrub.value()
            exact_dot_kf = next((k for k in self._canvas_keyframes if k["val"] == cur_v), None) if rel_sec is None else None
            sample_t = self._get_exact_kf_sample_time(exact_dot_kf) if exact_dot_kf is not None else proj_t
            self.preview.norm_positions = self._sample_canvas_blocking_positions(sample_t)
            self.preview.can_drag_devices = False
            self.slider_scrub.setActiveYellowKeyframe(None)
            if med_kf_idx is not None and not self._is_playing:
                self.preview.blocking_badge = ("unlocked", f"◆ Motion #{med_kf_idx}")
            elif self._is_playing:
                self.preview.blocking_badge = ("locked", "▶ Live Sync")
            else:
                self.preview.blocking_badge = ("locked", "")
        self.preview.update()
        self._sync_live_3d_preview(proj_t)

    def _sync_preset_combo_to_active_kf(self, active_kf: Optional[Dict[str, Any]]):
        if not hasattr(self, "combo_blocking_preset"):
            return
        target_data = "stage_blocking"
        if active_kf is not None:
            fm = next((f for f in getattr(self.project, "blocking_formations", []) if f.id == active_kf.get("id")), None)
            if fm is not None and getattr(fm, "preset", ""):
                p_str = str(fm.preset)
                cand = p_str if p_str.startswith("user:") else f"preset:{p_str.lower()}"
                if self.combo_blocking_preset.findData(cand) >= 0:
                    target_data = cand
        idx_p = self.combo_blocking_preset.findData(target_data)
        if idx_p >= 0 and self.combo_blocking_preset.currentIndex() != idx_p:
            self.combo_blocking_preset.blockSignals(True)
            self.combo_blocking_preset.setCurrentIndex(idx_p)
            self.combo_blocking_preset.blockSignals(False)
        if hasattr(self, "btn_del_blocking_preset"):
            cur_d = str(self.combo_blocking_preset.currentData() or "")
            self.btn_del_blocking_preset.setVisible(cur_d.startswith("user:"))

    @staticmethod
    def _generate_flat_canvas_preset_positions(track_ids: List[str], preset_key: str) -> Dict[str, Dict[str, Any]]:
        """Generates any of the 18 Stage Blocking presets projected onto a flat Y=0.0m front-facing Canvas plane!"""
        from ..core.blocking import StageBlockingEngine
        raw = StageBlockingEngine.generate_formation_positions(track_ids, preset_key, facing="front")
        if not raw:
            return raw
        zs = [float(p.get("z", 1.8)) for p in raw.values()]
        ys = [float(p.get("y", 0.0)) for p in raw.values()]
        z_span = (max(zs) - min(zs)) if zs else 0.0
        y_span = (max(ys) - min(ys)) if ys else 0.0
        out: Dict[str, Dict[str, Any]] = {}
        for tid, p in raw.items():
            x_v = round(float(p.get("x", 0.0)), 2)
            if z_span < 0.08 and y_span > 0.08:
                # Floor formation (V-Shape, Circle, Grid, Double Line, etc.) -> map Y onto vertical height Z with flat Y=0.0!
                z_v = round(max(0.55, min(5.50, 1.85 - float(p.get("y", 0.0)) * 0.58)), 2)
            else:
                z_v = round(max(0.35, min(7.50, float(p.get("z", 1.8)))), 2)
            out[tid] = {"x": x_v, "y": 0.0, "z": z_v, "delay": 0.0, "facing": "front"}
        return out

    def _on_shortcut_m_pressed(self):
        if self._is_typing_in_input():
            return
        self._add_beat_marking_at_playhead()

    def _on_shortcut_arrow_kf(self, step_dir: int):
        if self._is_typing_in_input():
            return
        self._jump_yellow_kf(step_dir)

    def _auto_keyframe_for_drag(self) -> bool:
        """If paused between keyframes and user directly drags an umbrella, auto-insert a keyframe at playhead!"""
        if self._is_playing:
            return False
        if (self.combo_layout.currentData() or "stage_blocking") != "stage_blocking":
            return True
        self._add_keyframe_at_playhead()
        return bool(self.preview.can_drag_devices)

    def _add_keyframe_at_playhead(self):
        """
        Adds a Stage Blocking Keyframe at the current Canvas playhead (Button `+ Keyframe` or Shortcut `M`).
        - Keeps Y (front-back depth) unchanged / flat (0.0m on new Canvas formations).
        - If preview is currently PLAYING, keeps playing continuously without pausing!
        """
        from ..core.blocking import BlockingFormationClip, StageBlockingEngine
        self._push_canvas_undo()
        if not self.project.tracks:
            return
        # Ensure live Stage Blocking mode is active
        idx_sb = self.combo_layout.findData("stage_blocking")
        if idx_sb >= 0 and self.combo_layout.currentIndex() != idx_sb:
            self.combo_layout.blockSignals(True)
            self.combo_layout.setCurrentIndex(idx_sb)
            self.combo_layout.blockSignals(False)

        t_origin = self._get_canvas_timeline_start()
        dur = max(0.5, float(self.spin_dur.value()))
        t_end = t_origin + dur
        rel_s = self._get_current_rel_canvas_sec()
        proj_t = round(max(t_origin, min(t_end - 0.05, t_origin + rel_s)), 3)

        if not hasattr(self.project, "blocking_formations") or self.project.blocking_formations is None:
            self.project.blocking_formations = []
        formations = sorted(self.project.blocking_formations, key=lambda f: f.start_time)
        tids = [t.id for t in self.project.tracks]

        # If a keyframe start already exists right at proj_t (±0.08s), avoid duplicating
        near_existing = next((f for f in formations if abs(float(f.start_time) - proj_t) <= 0.08), None)
        if near_existing is not None:
            self._rebuild_blocking_keyframes_and_bounds()
            if not self._is_playing:
                self._sync_live_blocking_at_rel_sec(rel_s)
            return

        # Sample current interpolated positions at proj_t (keeping Y flat if creating fresh Canvas formations)
        if formations:
            sampled = StageBlockingEngine.sample_positions_at(formations, tids, proj_t)
            pos_dict = {
                tid: {
                    "x": round(float(sampled.get(tid, (0.0, 0.0, 1.8, 1.57))[0]), 2),
                    "y": round(float(sampled.get(tid, (0.0, 0.0, 1.8, 1.57))[1]), 2),
                    "z": round(float(sampled.get(tid, (0.0, 0.0, 1.8, 1.57))[2]), 2),
                    "delay": 0.0,
                    "facing": "front",
                }
                for tid in tids
            }
        else:
            pos_dict = self._generate_flat_canvas_preset_positions(tids, "line")

        # If no formation exists near/before t_origin and proj_t is > t_origin + 0.35s, anchor KF 1 at t_origin first
        if not formations and proj_t > t_origin + 0.35:
            f_init = BlockingFormationClip(
                name="KF 1",
                start_time=round(t_origin, 3),
                duration=max(0.25, round((proj_t - t_origin) * 0.75, 3)),
                transition_dur=0.6,
                preset="line",
                positions=dict(pos_dict),
            )
            self.project.blocking_formations.append(f_init)
            formations = [f_init]

        # Carve room from the preceding formation with a smooth transition gap so umbrellas glide cleanly into the new keyframe!
        prev_list = [f for f in formations if f.start_time < proj_t]
        next_list = [f for f in formations if f.start_time > proj_t]
        if prev_list:
            pf = prev_list[-1]
            span_avail = proj_t - float(pf.start_time)
            # Leave a smooth transition gap (up to 0.7s) before proj_t when space allows while keeping pf.duration >= 0.25s
            trans_gap = min(0.70, max(0.20, span_avail * 0.32)) if span_avail >= 0.65 else max(0.0, span_avail - 0.25)
            new_pf_end = max(float(pf.start_time) + 0.20, proj_t - trans_gap)
            if float(pf.end_time) > new_pf_end:
                pf.duration = round(max(0.20, new_pf_end - float(pf.start_time)), 3)

        if next_list:
            nf = next_list[0]
            avail_after = float(nf.start_time) - proj_t
            next_gap = min(0.60, max(0.18, avail_after * 0.30)) if avail_after >= 0.60 else 0.05
            new_dur = max(0.20, round(avail_after - next_gap, 3))
        else:
            new_dur = max(0.50, round(max(t_end - proj_t, 1.5), 3))

        kf_num = len(self.project.blocking_formations) + 1
        new_fm = BlockingFormationClip(
            name=f"KF {kf_num}",
            start_time=proj_t,
            duration=new_dur,
            transition_dur=0.6,
            preset="custom",
            positions=pos_dict,
        )
        self.project.blocking_formations.append(new_fm)
        self.project.blocking_formations.sort(key=lambda f: f.start_time)
        self._blocking_edited_in_canvas = True
        self._rebuild_blocking_keyframes_and_bounds()

        # CRITICAL: If playing, DO NOT pause! Keep preview running seamlessly!
        if self._is_playing:
            self.preview.blocking_badge = ("unlocked", f"✦ + {new_fm.name} ({rel_s:.1f}s)")
            self.preview.update()
        else:
            # Snap scrubber to exact new keyframe val so user can drag/edit immediately
            created_kf = next((k for k in self._canvas_keyframes if k["id"] == new_fm.id), None)
            if created_kf is not None:
                self.slider_scrub.blockSignals(True)
                self.slider_scrub.setValue(int(created_kf["val"]))
                self.slider_scrub.blockSignals(False)
            self._sync_live_blocking_at_rel_sec(rel_s)

    def _delete_active_keyframe(self):
        """Deletes the selected or playhead-aligned Marking (M), Media Keyframe (🟣), or Blocking Keyframe (🟡)."""
        self._push_canvas_undo()
        r_s = self._get_current_rel_canvas_sec()
        sel = getattr(self, "_selected_lane_target", None)

        # 1. Explicit selection from clicking a diamond/flag
        if sel is not None:
            s_kind, s_id = sel
            self._selected_lane_target = None
            self.slider_scrub.setSelectedItem(None, None)
            if s_kind == "mark":
                before = len(self._canvas_markings)
                self._canvas_markings = [m for m in self._canvas_markings if abs(m - float(s_id)) > 0.04]
                if len(self._canvas_markings) < before:
                    self._rebuild_markings_ui()
                    return
            elif s_kind == "media":
                before = len(self._media_keyframes)
                self._media_keyframes = [mk for mk in self._media_keyframes if mk.get("id") != s_id]
                if len(self._media_keyframes) < before:
                    self._rebuild_media_lane_ui(r_s)
                    self._sync_live_blocking_at_rel_sec(r_s)
                    return

        # 2. Fallback at current playhead: Media KF -> Marking -> Blocking KF
        near_med = next((mk for mk in self._media_keyframes if abs(float(mk.get("rel_t", 0.0)) - r_s) <= 0.08), None)
        if near_med is not None:
            self._media_keyframes.remove(near_med)
            self._rebuild_media_lane_ui(r_s)
            self._sync_live_blocking_at_rel_sec(r_s)
            return

        near_mk = next((m for m in self._canvas_markings if abs(m - r_s) <= 0.08), None)
        if near_mk is not None:
            self._canvas_markings.remove(near_mk)
            self._rebuild_markings_ui()
            return

        active_kf = self._get_active_yellow_keyframe()
        forms = getattr(self.project, "blocking_formations", None) or []
        if active_kf is None or len(forms) <= 1:
            return
        target = next((f for f in forms if f.id == active_kf.get("id")), None)
        if target is None:
            return
        ordered = sorted(forms, key=lambda f: f.start_time)
        idx_t = ordered.index(target)
        if idx_t > 0:
            prev_f = ordered[idx_t - 1]
            prev_f.duration = round(max(prev_f.duration, target.end_time - prev_f.start_time), 3)
        forms.remove(target)
        self._kf_custom_deltas.pop(target.id, None)
        self._blocking_edited_in_canvas = True
        self._rebuild_blocking_keyframes_and_bounds()
        self._sync_live_blocking_at_rel_sec()

    @staticmethod
    def _load_custom_blocking_presets() -> Dict[str, Dict[str, Any]]:
        import json
        from PySide6.QtCore import QSettings
        raw = QSettings("Mixtrix", "Composer").value("canvas_pro/custom_blocking_presets", "")
        if not raw:
            return {}
        try:
            data = json.loads(str(raw))
            return data if isinstance(data, dict) else {}
        except Exception:
            return {}

    def _save_custom_blocking_presets_store(self):
        import json
        from PySide6.QtCore import QSettings
        QSettings("Mixtrix", "Composer").setValue(
            "canvas_pro/custom_blocking_presets",
            json.dumps(self._custom_blocking_presets),
        )

    def _populate_blocking_preset_combo(self, select_data: Optional[str] = None):
        from ..core.blocking import FORMATION_PRESETS
        if not hasattr(self, "combo_blocking_preset"):
            return
        cur_data = select_data if select_data is not None else str(self.combo_blocking_preset.currentData() or "stage_blocking")
        self.combo_blocking_preset.blockSignals(True)
        self.combo_blocking_preset.clear()
        self.combo_blocking_preset.addItem("● Live 3D Sync", "stage_blocking")
        for _pk, _plbl in FORMATION_PRESETS:
            self.combo_blocking_preset.addItem(_plbl, f"preset:{_pk}")
        if self._custom_blocking_presets:
            self.combo_blocking_preset.insertSeparator(self.combo_blocking_preset.count())
            for u_key, u_obj in sorted(self._custom_blocking_presets.items(), key=lambda kv: str(kv[1].get("name", kv[0])).lower()):
                self.combo_blocking_preset.addItem(f"★ {u_obj.get('name', u_key)}", f"user:{u_key}")
        idx_sel = self.combo_blocking_preset.findData(cur_data)
        self.combo_blocking_preset.setCurrentIndex(idx_sel if idx_sel >= 0 else 0)
        self.combo_blocking_preset.blockSignals(False)
        if hasattr(self, "btn_del_blocking_preset"):
            self.btn_del_blocking_preset.setVisible(str(self.combo_blocking_preset.currentData() or "").startswith("user:"))

    def save_current_blocking_preset(self, preset_name: str) -> str:
        """Saves current Canvas / Blocking device positions (X, Y=0, Z) as a persistent Custom Blocking Preset."""
        import re
        from ..core.blocking import StageBlockingEngine
        clean_name = (preset_name or "").strip() or f"Custom Blocking {len(self._custom_blocking_presets) + 1}"
        slug = re.sub(r"[^a-z0-9_]+", "_", clean_name.lower()).strip("_") or f"custom_{len(self._custom_blocking_presets) + 1}"
        base_slug = slug
        suf = 2
        while slug in self._custom_blocking_presets and str(self._custom_blocking_presets[slug].get("name", "")).lower() != clean_name.lower():
            slug = f"{base_slug}_{suf}"
            suf += 1

        tids = [t.id for t in self.project.tracks]
        formations = getattr(self.project, "blocking_formations", [])
        proj_t = self._get_canvas_timeline_start() + self._get_current_rel_canvas_sec()
        pm = StageBlockingEngine.sample_positions_at(formations, tids, proj_t) if tids else {}
        coords: List[Dict[str, Any]] = []
        for idx, tid in enumerate(tids):
            xyz = pm.get(tid, (float(idx) * 1.4, 0.0, 1.8, math.pi * 0.5))
            coords.append({
                "x": round(float(xyz[0]), 2),
                "y": 0.0,
                "z": round(float(xyz[2]), 2),
                "facing": "front",
            })
        self._custom_blocking_presets[slug] = {"name": clean_name, "coords": coords}
        self._save_custom_blocking_presets_store()
        self._populate_blocking_preset_combo(select_data=f"user:{slug}")
        return slug

    def _prompt_save_custom_blocking_preset(self):
        default_nm = f"Custom Blocking {len(self._custom_blocking_presets) + 1}"
        name, ok = QInputDialog.getText(
            self,
            "Save Blocking Preset",
            "Nama Preset Blocking:",
            text=default_nm,
        )
        if not ok or not (name or "").strip():
            return
        self.save_current_blocking_preset(name.strip())

    def _delete_selected_custom_blocking_preset(self):
        val_data = str(self.combo_blocking_preset.currentData() or "")
        if not val_data.startswith("user:"):
            return
        u_key = val_data.split("user:", 1)[1]
        if u_key in self._custom_blocking_presets:
            self._custom_blocking_presets.pop(u_key, None)
            self._save_custom_blocking_presets_store()
            self._populate_blocking_preset_combo(select_data="stage_blocking")

    # =========================================================================
    # FULL CANVAS KEYBOARD SHORTCUTS, UNDO/REDO & COPY/CUT/PASTE/DUPLICATE
    # =========================================================================

    def _is_typing_in_input(self) -> bool:
        fw = QApplication.focusWidget()
        return isinstance(fw, (QLineEdit, QAbstractSpinBox, QTextEdit))

    def _on_shortcut_space(self):
        if self._is_typing_in_input():
            return
        self._toggle_play()

    def _capture_canvas_undo_snapshot(self) -> Dict[str, Any]:
        return {
            "blocking": [f.to_dict() for f in getattr(self.project, "blocking_formations", [])],
            "markings": list(self._canvas_markings),
            "media_kfs": [dict(mk) for mk in self._media_keyframes],
            "base_media": dict(self._base_media_xform),
            "kf_deltas": {k: [tuple(pt) for pt in v] for k, v in self._kf_custom_deltas.items()},
            "media_interp": str(self._media_interp_mode),
            "sx": int(self.slider_sx.value()),
            "sy": int(self.slider_sy.value()),
            "ox": int(self.slider_ox.value()),
            "oy": int(self.slider_oy.value()),
            "rot": int(self.slider_rot.value()),
            "peek": int(self.slider_peek.value()),
            "rad": 100,
            "mirror": bool(self.chk_mirror.isChecked()),
            "active_devs": [cb.isChecked() for cb in self.dev_checkboxes],
            "rel_t": float(self._get_current_rel_canvas_sec()),
        }

    def _push_canvas_undo(self):
        if getattr(self, "_restoring_undo", False):
            return
        snap = self._capture_canvas_undo_snapshot()
        self._canvas_undo_stack.append(snap)
        if len(self._canvas_undo_stack) > 60:
            self._canvas_undo_stack.pop(0)
        self._canvas_redo_stack.clear()

    def _restore_canvas_undo_snapshot(self, snap: Dict[str, Any]):
        from ..core.blocking import BlockingFormationClip
        self._restoring_undo = True
        try:
            self.project.blocking_formations = [
                BlockingFormationClip.from_dict(d) for d in snap.get("blocking", [])
            ]
            self._canvas_markings = list(snap.get("markings", []))
            self._media_keyframes = [dict(mk) for mk in snap.get("media_kfs", [])]
            self._base_media_xform = dict(snap.get("base_media", self._base_media_xform))
            self._kf_custom_deltas = {k: [tuple(pt) for pt in v] for k, v in snap.get("kf_deltas", {}).items()}
            self._media_interp_mode = "smooth"

            self._applying_interpolated_media = True
            try:
                self.slider_sx.setValue(int(snap.get("sx", 100)))
                self.slider_sy.setValue(int(snap.get("sy", 100)))
                self.slider_ox.setValue(int(snap.get("ox", 0)))
                self.slider_oy.setValue(int(snap.get("oy", 0)))
                self.slider_rot.setValue(int(snap.get("rot", 0)))
                self.slider_peek.setValue(int(snap.get("peek", 24)))
                self.preview.radius_mult = 1.0
                self.chk_mirror.setChecked(bool(snap.get("mirror", False)))
                if hasattr(self, "slider_zoom"):
                    self.slider_zoom.blockSignals(True)
                    self.slider_zoom.setValue(int(round(0.5 * (int(snap.get("sx", 100)) + int(snap.get("sy", 100))))))
                    self.slider_zoom.blockSignals(False)
                    self.lbl_zoom.setText(f"{self.slider_zoom.value()}%")
            finally:
                self._applying_interpolated_media = False

            saved_devs = snap.get("active_devs")
            if isinstance(saved_devs, list) and len(saved_devs) == len(self.dev_checkboxes):
                for cb, fl in zip(self.dev_checkboxes, saved_devs):
                    cb.blockSignals(True)
                    cb.setChecked(bool(fl))
                    cb.blockSignals(False)
                self._on_active_devices_changed()

            self._blocking_bounds_cache = None
            self._rebuild_markings_ui()
            self._rebuild_media_lane_ui()
            self._rebuild_blocking_keyframes_and_bounds()
            self._on_transform_changed()
            self._sync_live_blocking_at_rel_sec()
        finally:
            self._restoring_undo = False

    def _undo_canvas(self):
        if self._is_typing_in_input() or not self._canvas_undo_stack:
            return
        self._canvas_redo_stack.append(self._capture_canvas_undo_snapshot())
        snap = self._canvas_undo_stack.pop()
        self._restore_canvas_undo_snapshot(snap)

    def _redo_canvas(self):
        if self._is_typing_in_input() or not self._canvas_redo_stack:
            return
        self._canvas_undo_stack.append(self._capture_canvas_undo_snapshot())
        snap = self._canvas_redo_stack.pop()
        self._restore_canvas_undo_snapshot(snap)

    def _snapshot_blocking_for_clipboard(self, fm_id: Optional[str], fallback_rel_s: float = 0.0) -> Optional[Dict[str, Any]]:
        from ..core.blocking import StageBlockingEngine
        forms = getattr(self.project, "blocking_formations", []) or []
        fm = next((f for f in forms if f.id == fm_id), None) if (fm_id and fm_id != "__default__") else None
        if fm is not None:
            return {
                "data": copy.deepcopy(fm.to_dict()),
                "deltas": list(self._kf_custom_deltas.get(fm.id, [])),
            }
        tids = [t.id for t in self.project.tracks]
        sample_t = self._get_canvas_timeline_start() + max(0.0, float(fallback_rel_s))
        if forms and tids:
            pm = StageBlockingEngine.sample_positions_at(forms, tids, sample_t)
            pos_dict = {
                tid: {
                    "x": round(float(pm.get(tid, (0.0, 0.0, 1.8, 1.57))[0]), 2),
                    "y": round(float(pm.get(tid, (0.0, 0.0, 1.8, 1.57))[1]), 2),
                    "z": round(float(pm.get(tid, (0.0, 0.0, 1.8, 1.57))[2]), 2),
                    "delay": 0.0,
                    "facing": "front",
                }
                for tid in tids
            }
        else:
            pos_dict = self._generate_flat_canvas_preset_positions(tids, "line")
        return {
            "data": {
                "name": "Block Copy",
                "preset": "custom",
                "transition_dur": 0.6,
                "positions": pos_dict,
            },
            "deltas": list(self._kf_custom_deltas.get("__default__", [])),
        }

    def _copy_canvas_item(self) -> bool:
        if self._is_typing_in_input():
            return False
        r_s = self._get_current_rel_canvas_sec()
        sel = getattr(self, "_selected_lane_target", None)
        copied = False
        if sel is not None and sel[0] == "media":
            mk = next((m for m in self._media_keyframes if m.get("id") == sel[1]), None)
            if mk is not None:
                self._canvas_clipboard = {"kind": "media", "data": copy.deepcopy(mk)}
                copied = True
        elif sel is not None and sel[0] == "blocking":
            snap_b = self._snapshot_blocking_for_clipboard(sel[1], fallback_rel_s=r_s)
            if snap_b is not None:
                self._canvas_clipboard = {"kind": "blocking", "data": snap_b["data"], "deltas": snap_b["deltas"]}
                copied = True
        elif sel is not None and sel[0] == "mark":
            self._canvas_clipboard = {"kind": "mark", "rel_t": float(sel[1])}
            copied = True

        if not copied:
            near_med = next((mk for mk in self._media_keyframes if abs(float(mk.get("rel_t", 0.0)) - r_s) <= 0.09), None)
            active_kf = self._get_active_yellow_keyframe(r_s)
            if near_med is not None and active_kf is not None:
                snap_b = self._snapshot_blocking_for_clipboard(active_kf.get("id"), fallback_rel_s=r_s)
                if snap_b is not None:
                    self._canvas_clipboard = {
                        "kind": "both",
                        "media": copy.deepcopy(near_med),
                        "blocking": snap_b["data"],
                        "deltas": snap_b["deltas"],
                    }
                    copied = True
            if not copied and near_med is not None:
                self._canvas_clipboard = {"kind": "media", "data": copy.deepcopy(near_med)}
                copied = True
            if not copied and active_kf is not None:
                snap_b = self._snapshot_blocking_for_clipboard(active_kf.get("id"), fallback_rel_s=r_s)
                if snap_b is not None:
                    self._canvas_clipboard = {"kind": "blocking", "data": snap_b["data"], "deltas": snap_b["deltas"]}
                    copied = True
            if not copied:
                near_mk = next((m for m in self._canvas_markings if abs(float(m) - r_s) <= 0.08), None)
                if near_mk is not None:
                    self._canvas_clipboard = {"kind": "mark", "rel_t": float(near_mk)}
                    copied = True

        if not copied:
            # Fallback: copy current Media Transform at playhead
            self._canvas_clipboard = {
                "kind": "media",
                "data": {
                    "scale_x": int(self.slider_sx.value()),
                    "scale_y": int(self.slider_sy.value()),
                    "offset_x": int(self.slider_ox.value()),
                    "offset_y": int(self.slider_oy.value()),
                    "rotation": int(self.slider_rot.value()),
                },
            }

        if self._canvas_clipboard:
            k_lbl = str(self._canvas_clipboard.get("kind", "kf")).upper()
            self.preview.blocking_badge = ("unlocked", f"✦ Copied ({k_lbl})")
            self.preview.update()
        return True

    def _paste_media_dict_at(self, src_d: Dict[str, Any], rel_s: float) -> str:
        import uuid
        d = copy.deepcopy(src_d)
        kf_id = str(uuid.uuid4())[:8]
        d["id"] = kf_id
        d["rel_t"] = rel_s
        existing = next((mk for mk in self._media_keyframes if abs(float(mk.get("rel_t", 0.0)) - rel_s) <= 0.06), None)
        if existing is not None:
            existing.update({k: v for k, v in d.items() if k != "id"})
            kf_id = existing["id"]
        else:
            if not self._media_keyframes and rel_s > 0.12:
                b0 = dict(self._base_media_xform)
                b0["id"] = str(uuid.uuid4())[:8]
                b0["rel_t"] = 0.0
                self._media_keyframes.append(b0)
            self._media_keyframes.append(d)
            self._media_keyframes.sort(key=lambda m: float(m.get("rel_t", 0.0)))
        if abs(rel_s) <= 0.05:
            self._base_media_xform = {
                "scale_x": int(d.get("scale_x", 100)),
                "scale_y": int(d.get("scale_y", 100)),
                "offset_x": int(d.get("offset_x", 0)),
                "offset_y": int(d.get("offset_y", 0)),
                "rotation": int(d.get("rotation", 0)),
            }
        return kf_id

    def _paste_blocking_dict_at(self, src_d: Dict[str, Any], deltas: List[Any], rel_s: float, dur: float) -> str:
        import uuid
        from ..core.blocking import BlockingFormationClip
        t_origin = self._get_canvas_timeline_start()
        t_end = t_origin + dur
        proj_t = round(max(t_origin, min(t_end - 0.15, t_origin + rel_s)), 3)
        if not hasattr(self.project, "blocking_formations") or self.project.blocking_formations is None:
            self.project.blocking_formations = []
        forms = self.project.blocking_formations

        existing_f = next((f for f in forms if abs(float(f.start_time) - proj_t) <= 0.07), None)
        if existing_f is not None:
            existing_f.positions = copy.deepcopy(src_d.get("positions", {}))
            existing_f.preset = str(src_d.get("preset", "custom") or "custom")
            if deltas:
                self._kf_custom_deltas[existing_f.id] = [tuple(pt) for pt in deltas]
            else:
                self._kf_custom_deltas.pop(existing_f.id, None)
            self._blocking_edited_in_canvas = True
            return existing_f.id

        for f in forms:
            if f.start_time < proj_t - 0.15 and f.end_time > proj_t - 0.02:
                f.duration = max(0.20, round(proj_t - f.start_time - 0.02, 3))
        nxt_list = [f for f in forms if f.start_time > proj_t + 0.06]
        nxt_t = min(float(f.start_time) - 0.02 for f in nxt_list) if nxt_list else t_end
        new_dur = max(0.25, round(min(t_end, nxt_t) - proj_t, 3))
        d_cp = copy.deepcopy(src_d)
        d_cp["id"] = str(uuid.uuid4())[:8]
        d_cp["start_time"] = proj_t
        d_cp["duration"] = new_dur
        new_fm = BlockingFormationClip.from_dict(d_cp)
        forms.append(new_fm)
        forms.sort(key=lambda f: f.start_time)
        if deltas:
            self._kf_custom_deltas[new_fm.id] = [tuple(pt) for pt in deltas]
        self._blocking_edited_in_canvas = True
        return new_fm.id

    def _paste_canvas_item(self, target_rel_t: Optional[float] = None) -> bool:
        if isinstance(target_rel_t, bool):
            target_rel_t = None
        if self._is_typing_in_input() or not self._canvas_clipboard:
            return False
        cb = self._canvas_clipboard
        dur = max(0.2, float(self.spin_dur.value()))
        rel_s = round(max(0.0, min(dur, self._get_current_rel_canvas_sec() if target_rel_t is None else float(target_rel_t))), 3)
        self._push_canvas_undo()

        kind = cb.get("kind")
        if kind == "media":
            kf_id = self._paste_media_dict_at(cb["data"], rel_s)
            self._selected_lane_target = ("media", kf_id)
            self._rebuild_media_lane_ui(rel_s)
            self._sync_live_blocking_at_rel_sec(rel_s)
            self.preview.blocking_badge = ("unlocked", f"✦ Pasted Motion @ {rel_s:.1f}s")
            self.preview.update()
            return True

        if kind == "blocking":
            fm_id = self._paste_blocking_dict_at(cb["data"], cb.get("deltas") or [], rel_s, dur)
            self._selected_lane_target = ("blocking", fm_id)
            self._rebuild_blocking_keyframes_and_bounds()
            self._sync_live_blocking_at_rel_sec(rel_s)
            self.preview.blocking_badge = ("unlocked", f"✦ Pasted Blocking @ {rel_s:.1f}s")
            self.preview.update()
            return True

        if kind == "both":
            kf_id = self._paste_media_dict_at(cb["media"], rel_s)
            self._paste_blocking_dict_at(cb["blocking"], cb.get("deltas") or [], rel_s, dur)
            self._selected_lane_target = ("media", kf_id)
            self._rebuild_media_lane_ui(rel_s)
            self._rebuild_blocking_keyframes_and_bounds()
            self._sync_live_blocking_at_rel_sec(rel_s)
            self.preview.blocking_badge = ("unlocked", f"✦ Pasted All @ {rel_s:.1f}s")
            self.preview.update()
            return True

        if kind == "mark":
            if not any(abs(float(m) - rel_s) <= 0.05 for m in self._canvas_markings):
                self._canvas_markings.append(rel_s)
                self._canvas_markings.sort()
            self._selected_lane_target = ("mark", rel_s)
            self._rebuild_markings_ui()
            self.preview.blocking_badge = ("unlocked", f"✦ Pasted Cue @ {rel_s:.1f}s")
            self.preview.update()
            return True
        return False

    def _on_timeline_context_menu(self, global_pos: QPoint, val: int):
        """Right-click menu on Canvas Timeline for fast Copy / Paste / Duplicate / Delete Keyframe."""
        dur = max(0.2, float(self.spin_dur.value()))
        if self._source_mode == "file" and self.media_type == "video" and self._vid_dur_sec > 0.05:
            t_in = max(0.0, float(getattr(self, "_trim_in_sec", 0.0) or 0.0))
            rel_t = round(max(0.0, min(dur, (val / 1000.0) * self._vid_dur_sec - t_in)), 3)
        else:
            rel_t = round(max(0.0, min(dur, (val / 1000.0) * dur)), 3)

        menu = QMenu(self)
        act_copy = menu.addAction("Copy Keyframe (Ctrl+C)")
        act_paste = menu.addAction(f"Paste Keyframe @ {rel_t:.2f}s (Ctrl+V)")
        act_paste.setEnabled(bool(self._canvas_clipboard))
        act_dup = menu.addAction("Duplicate Keyframe (Ctrl+D)")
        act_del = menu.addAction("Delete Keyframe (Del)")
        menu.addSeparator()
        act_add_blk = menu.addAction("+ Tambah Blocking Keyframe (B)")
        act_add_med = menu.addAction("+ Tambah Motion Keyframe (K)")

        chosen = menu.exec(global_pos)
        if chosen is act_copy:
            self._copy_canvas_item()
        elif chosen is act_paste:
            self._paste_canvas_item(target_rel_t=rel_t)
        elif chosen is act_dup:
            self._duplicate_canvas_item()
        elif chosen is act_del:
            self._delete_active_keyframe()
        elif chosen is act_add_blk:
            sv = self._rel_to_scrub_val(rel_t)
            self.slider_scrub.setValue(sv)
            self._on_scrub_moved(sv)
            self._add_keyframe_at_playhead()
        elif chosen is act_add_med:
            sv = self._rel_to_scrub_val(rel_t)
            self.slider_scrub.setValue(sv)
            self._on_scrub_moved(sv)
            self._add_media_keyframe_at_playhead()

    def _cut_canvas_item(self):
        if self._copy_canvas_item():
            self._delete_active_keyframe()

    def _duplicate_canvas_item(self):
        if not self._copy_canvas_item():
            return
        dur = max(0.5, float(self.spin_dur.value()))
        r_s = min(dur - 0.1, self._get_current_rel_canvas_sec() + 0.5)
        self._paste_canvas_item(target_rel_t=r_s)
        sv = self._rel_to_scrub_val(r_s)
        self.slider_scrub.blockSignals(True)
        self.slider_scrub.setValue(sv)
        self.slider_scrub.blockSignals(False)
        self._on_scrub_moved(sv)

    def _set_trim_edge_to_playhead(self, side: str):
        if not self.slider_scrub.isEnabled():
            return
        cur_v = self.slider_scrub.value()
        iv, ov = self.slider_scrub.trimRange()
        if side == "in":
            iv = max(0, min(ov - 5, cur_v))
        else:
            ov = min(1000, max(iv + 5, cur_v))
        self.slider_scrub.setTrimRange(iv, ov)
        self._on_pink_trim_changed(iv, ov)

    def _step_canvas_frame(self, delta_dir: int):
        if self._is_playing:
            self._toggle_play()
        dur = max(0.2, float(self.spin_dur.value()))
        cur_s = self._get_current_rel_canvas_sec()
        nxt_s = max(0.0, min(dur, cur_s + float(delta_dir) * 0.04))
        sv = self._rel_to_scrub_val(nxt_s)
        self.slider_scrub.blockSignals(True)
        self.slider_scrub.setValue(sv)
        self.slider_scrub.blockSignals(False)
        self._on_scrub_moved(sv)
        self._flush_scrub_seek()

    def _jump_canvas_edge(self, to_start: bool):
        if self._is_playing:
            self._toggle_play()
        iv, ov = self.slider_scrub.trimRange()
        sv = iv if to_start else ov
        self.slider_scrub.blockSignals(True)
        self.slider_scrub.setValue(sv)
        self.slider_scrub.blockSignals(False)
        self._on_scrub_moved(sv)
        self._flush_scrub_seek()

    def _on_blocking_preset_chosen(self, idx_combo: int):
        """Applies a built-in or user-saved Stage Blocking preset onto the active/playhead keyframe with flat Y=0.0!"""
        self._push_canvas_undo()
        val_data = str(self.combo_blocking_preset.itemData(idx_combo) or "stage_blocking")
        idx_sb = self.combo_layout.findData("stage_blocking")
        if idx_sb >= 0:
            self.combo_layout.blockSignals(True)
            self.combo_layout.setCurrentIndex(idx_sb)
            self.combo_layout.blockSignals(False)

        if hasattr(self, "btn_del_blocking_preset"):
            self.btn_del_blocking_preset.setVisible(val_data.startswith("user:"))

        if val_data == "stage_blocking":
            self._on_blocking_changed()
            return

        is_user = val_data.startswith("user:")
        is_builtin = val_data.startswith("preset:")
        if (not is_user and not is_builtin) or not self.project.tracks:
            return
        preset_key = val_data.split(":", 1)[1]
        preset_lbl = self.combo_blocking_preset.itemText(idx_combo).lstrip("★ ").strip()

        if self._is_playing:
            self._toggle_play()

        active_kf = self._get_active_yellow_keyframe()
        if active_kf is None:
            self._add_keyframe_at_playhead()
            active_kf = self._get_active_yellow_keyframe()
        if active_kf is None:
            return

        from ..core.blocking import BlockingFormationClip
        tids = [t.id for t in self.project.tracks]
        if is_user:
            u_obj = self._custom_blocking_presets.get(preset_key, {})
            u_coords = u_obj.get("coords", [])
            flat_pos = {}
            for idx, tid in enumerate(tids):
                c_src = u_coords[idx] if idx < len(u_coords) else (u_coords[-1] if u_coords else {"x": float(idx) * 1.4, "y": 0.0, "z": 1.8})
                flat_pos[tid] = {
                    "x": round(float(c_src.get("x", 0.0)), 2),
                    "y": 0.0,
                    "z": round(float(c_src.get("z", 1.8)), 2),
                    "delay": 0.0,
                    "facing": str(c_src.get("facing", "front")),
                }
            stored_preset_tag = f"user:{preset_key}"
        else:
            flat_pos = self._generate_flat_canvas_preset_positions(tids, preset_key)
            stored_preset_tag = preset_key

        fm = next((f for f in getattr(self.project, "blocking_formations", []) if f.id == active_kf.get("id")), None)
        if fm is None:
            fm = BlockingFormationClip(
                name=preset_lbl,
                start_time=self._get_canvas_timeline_start(),
                duration=max(1.0, float(self.spin_dur.value())),
                preset=stored_preset_tag,
                positions=flat_pos,
            )
            self.project.blocking_formations.append(fm)
            active_kf["id"] = fm.id
        else:
            fm.preset = stored_preset_tag
            fm.name = preset_lbl
            for tid, pd in flat_pos.items():
                fm.set_pos(tid, pd["x"], 0.0, pd["z"], delay=float(fm.get_pos(tid).get("delay", 0.0)), facing="front")

        self._kf_custom_deltas.pop(fm.id, None)
        self._blocking_edited_in_canvas = True
        self._blocking_bounds_cache = None
        self._rebuild_blocking_keyframes_and_bounds()
        self._sync_live_blocking_at_rel_sec()

    def _quick_align(self, kind: str):
        """1-Click Quick Align: 'row' (Rapi Baris), 'stack' (Rapi Tumpuk), 'center' (Rata Tengah), 'fit' (Fit Semua)."""
        pts = list(self.preview.norm_positions)
        if not pts:
            return
        act_idx = [i for i in range(len(pts)) if (i >= len(self.preview.active_devices) or self.preview.active_devices[i])]
        if not act_idx:
            return

        if kind == "fit":
            self._push_canvas_undo()
            if self._is_playing:
                self._toggle_play()
            cr = self.preview._canvas_rect()
            rad_px = self.preview._effective_rad_px(cr)
            xs_px = [cr.left() + pts[i][0] * cr.width() for i in act_idx]
            ys_px = [cr.top() + pts[i][1] * cr.height() for i in act_idx]
            x0, x1 = min(xs_px) - rad_px * 1.14, max(xs_px) + rad_px * 1.14
            y0, y1 = min(ys_px) - rad_px * 1.14, max(ys_px) + rad_px * 1.14
            cx_g, cy_g = 0.5 * (x0 + x1), 0.5 * (y0 + y1)
            sx_pct = int(round(max(30.0, min(250.0, ((x1 - x0) / max(1.0, cr.width())) * 100.0))))
            sy_pct = int(round(max(30.0, min(250.0, ((y1 - y0) / max(1.0, cr.height())) * 100.0))))
            ox_pct = int(round(max(-80.0, min(80.0, ((cx_g - cr.center().x()) / max(1.0, cr.width())) * 100.0))))
            oy_pct = int(round(max(-80.0, min(80.0, ((cy_g - cr.center().y()) / max(1.0, cr.height())) * 100.0))))
            self._applying_interpolated_media = True
            try:
                self.slider_sx.setValue(sx_pct)
                self.slider_sy.setValue(sy_pct)
                self.slider_ox.setValue(ox_pct)
                self.slider_oy.setValue(oy_pct)
            finally:
                self._applying_interpolated_media = False
            self._on_transform_changed()
            return

        mode = self.combo_layout.currentData() or "stage_blocking"
        if mode == "stage_blocking" and not self.preview.can_drag_devices:
            self.preview._lock_flash_active = True
            QTimer.singleShot(500, self.preview._clear_lock_flash)
            self.preview.update()
            return

        m = len(act_idx)
        if kind == "row":
            for k_i, idx in enumerate(act_idx):
                nx = 0.50 if m == 1 else (0.14 + (0.72 * k_i) / (m - 1))
                pts[idx] = (nx, 0.50)
        elif kind == "stack":
            for k_i, idx in enumerate(act_idx):
                ny = 0.50 if m == 1 else (0.16 + (0.68 * k_i) / (m - 1))
                pts[idx] = (0.50, ny)
        elif kind == "center":
            cx_n = 0.5 * (min(pts[i][0] for i in act_idx) + max(pts[i][0] for i in act_idx))
            cy_n = 0.5 * (min(pts[i][1] for i in act_idx) + max(pts[i][1] for i in act_idx))
            dx_n, dy_n = 0.50 - cx_n, 0.50 - cy_n
            for idx in act_idx:
                pts[idx] = (max(0.04, min(0.96, pts[idx][0] + dx_n)), max(0.06, min(0.94, pts[idx][1] + dy_n)))
            self.slider_ox.setValue(0)
            self.slider_oy.setValue(0)

        self.preview.norm_positions = pts
        self._on_preview_positions_dragged(pts, dragged_idx=-1)
        self.preview.update()

    def _on_canvas_magnet_toggled(self, checked: bool):
        self.preview.magnet_enabled = bool(checked)
        self.preview._snap_guides.clear()
        self.preview.update()

    def _on_preview_media_pan_zoom(self, dx_pct: float, dy_pct: float, dscale_pct: int, drad_pct: int):
        changed_media = False
        self._applying_interpolated_media = True
        try:
            if abs(dx_pct) > 0.01:
                self.slider_ox.setValue(max(-200, min(200, int(round(self.slider_ox.value() + dx_pct)))))
                changed_media = True
            if abs(dy_pct) > 0.01:
                self.slider_oy.setValue(max(-200, min(200, int(round(self.slider_oy.value() + dy_pct)))))
                changed_media = True
            if dscale_pct != 0:
                self.slider_sx.setValue(max(5, min(1000, self.slider_sx.value() + int(dscale_pct))))
                self.slider_sy.setValue(max(5, min(1000, self.slider_sy.value() + int(dscale_pct))))
                changed_media = True
        finally:
            self._applying_interpolated_media = False
        if changed_media:
            self._on_transform_changed()

    def _jump_yellow_kf(self, step_dir: int):
        """1-click / Left-Right Arrow jump across ALL Beat Markings (M), Blocking KFs (🟡) & Media KFs (🟣)!"""
        all_vals = set()
        for k in self._canvas_keyframes:
            all_vals.add(int(k["val"]))
        for mk in self._media_keyframes:
            all_vals.add(self._rel_to_scrub_val(float(mk.get("rel_t", 0.0))))
        for rm in self._canvas_markings:
            all_vals.add(self._rel_to_scrub_val(float(rm)))
        if not all_vals:
            return
        if self._is_playing:
            self._toggle_play()
        cur_v = self.slider_scrub.value()
        vals = sorted(all_vals)
        if step_dir > 0:
            nxt = next((v for v in vals if v > cur_v + 3), vals[0])
        else:
            prevs = [v for v in vals if v < cur_v - 3]
            nxt = prevs[-1] if prevs else vals[-1]
        self.slider_scrub.blockSignals(True)
        self.slider_scrub.setValue(nxt)
        self.slider_scrub.blockSignals(False)
        self._last_seek_frame = -1
        self._on_scrub_moved(nxt)
        self._flush_scrub_seek()

    def _on_preview_positions_dragged(self, new_pts: List[Tuple[float, float]], dragged_idx: int = -1):
        mode = self.combo_layout.currentData() or "stage_blocking"
        if mode != "stage_blocking":
            return
        active_kf = self._get_active_yellow_keyframe()
        if active_kf is None or not self.project.tracks:
            return

        # Automatically update the REAL Timeline BlockingFormationClip so Timeline & 3D Preview follow Canvas 1:1!
        from ..core.blocking import BlockingFormationClip, StageBlockingEngine
        if self._blocking_bounds_cache is None:
            self._rebuild_blocking_keyframes_and_bounds()
        if self._blocking_bounds_cache is None:
            return

        cx_m, floor_line_ny, phys_w, phys_h, _v_mode = self._blocking_bounds_cache
        cr = self.preview._canvas_rect()
        cw_eff = max(320.0, float(cr.width()))
        ch_eff = max(200.0, float(cr.height()))
        ppm = min((cw_eff * 0.90) / max(0.5, phys_w), (ch_eff * 0.91) / max(0.5, phys_h))

        fm = next((f for f in getattr(self.project, "blocking_formations", []) if f.id == active_kf["id"]), None)
        if fm is None:
            tids = [t.id for t in self.project.tracks]
            fm = BlockingFormationClip(
                name="Blocking Canvas",
                start_time=self._get_canvas_timeline_start(),
                duration=max(1.0, float(self.spin_dur.value())),
                preset="custom",
                positions=StageBlockingEngine.generate_formation_positions(tids, "line", facing="front"),
            )
            self.project.blocking_formations.append(fm)
            active_kf["id"] = fm.id
            active_kf["name"] = fm.name

        target_indices = [dragged_idx] if (0 <= dragged_idx < len(new_pts) and dragged_idx < len(self.project.tracks)) else list(range(min(len(new_pts), len(self.project.tracks))))
        for idx in target_indices:
            tid = self.project.tracks[idx].id
            nx, ny = new_pts[idx]
            old_d = fm.get_pos(tid, (0.0, 0.0, 1.8))
            old_y = float(old_d.get("y", 0.0))
            old_delay = float(old_d.get("delay", 0.0))
            old_fac = str(old_d.get("facing", "front"))

            # Strictly lock front-back depth Y in Canvas Blocking: only X (left-right) & Z (height up-down) move!
            new_x = round(max(-6.0, min(6.0, cx_m + ((nx - 0.50) * cw_eff) / max(1.0, ppm))), 2)
            target_vv = ((ny - floor_line_ny) * ch_eff) / max(1.0, ppm)
            raw_z = -target_vv - old_y * 0.55
            new_z = round(max(0.72, min(7.50, raw_z)), 2)

            fm.set_pos(tid, new_x, old_y, new_z, delay=old_delay, facing=old_fac)

            # Enforce 1:1 visual parity: write exact projected (X, Y, Z) coordinates back into preview
            # so what you see while editing NEVER jumps when pressing Play!
            proj_vv = self._eval_stage_v_coord(old_y, new_z)
            proj_nx = max(0.04, min(0.96, 0.50 + ((new_x - cx_m) * ppm) / cw_eff))
            proj_ny = max(0.06, min(0.95, floor_line_ny + (proj_vv * ppm) / ch_eff))
            new_pts[idx] = (proj_nx, proj_ny)
            if idx < len(self.preview.norm_positions):
                self.preview.norm_positions[idx] = (proj_nx, proj_ny)

        self._kf_custom_deltas.pop(fm.id, None)
        self._blocking_edited_in_canvas = True

    def _on_spin_dur_changed(self, val: float):
        dur = max(0.5, float(val))
        if self._source_mode == "file" and self.media_type == "video" and self._vid_dur_sec > 0.1:
            t_in = max(0.0, float(getattr(self, "_trim_in_sec", 0.0) or 0.0))
            t_out = min(self._vid_dur_sec, t_in + dur)
            if t_out > t_in + 0.05:
                self._trim_out_sec = round(t_out, 2)
                iv = int(round((t_in / self._vid_dur_sec) * 1000.0))
                ov = int(round((t_out / self._vid_dur_sec) * 1000.0))
                self.slider_scrub.blockSignals(True)
                self.slider_scrub.setTrimRange(iv, max(iv + 5, ov))
                self.slider_scrub.blockSignals(False)
        else:
            # For GIF / Image / Text, scrubber spans the exact full Canvas duration (e.g. 11.0s)!
            self._vid_dur_sec = dur
            self._trim_in_sec = 0.0
            self._trim_out_sec = dur
            self.slider_scrub.blockSignals(True)
            self.slider_scrub.setTrimRange(0, 1000)
            self.slider_scrub.blockSignals(False)
            self.slider_scrub.setEnabled(True)
        self._rebuild_blocking_keyframes_and_bounds()
        self._refresh_audio_waveform_and_pill()
        self._sync_live_blocking_at_rel_sec()
        self._update_tc_ui()

    def _on_blocking_changed(self):
        mode = self.combo_layout.currentData() or "stage_blocking"
        if mode == "stage_blocking":
            if not (self._source_mode == "file" and self.media_type == "video" and self._vid_cap is not None):
                self._vid_dur_sec = max(0.5, float(self.spin_dur.value()))
                self._trim_in_sec = 0.0
                self._trim_out_sec = self._vid_dur_sec
                self.slider_scrub.setTrimRange(0, 1000)
                self.slider_scrub.setEnabled(True)
            self._rebuild_blocking_keyframes_and_bounds()
            self._sync_live_blocking_at_rel_sec()
        else:
            self._rebuild_blocking_keyframes_and_bounds()
            self.preview.set_layout_preset(mode, self.project, self._get_canvas_timeline_start())

    def _on_unified_zoom_changed(self, val: int):
        if getattr(self, "_syncing_zoom_sliders", False):
            return
        self._syncing_zoom_sliders = True
        try:
            self.lbl_zoom.setText(f"{val}%")
            self.slider_sx.setValue(val)
            self.slider_sy.setValue(val)
        finally:
            self._syncing_zoom_sliders = False
        self._on_transform_changed()

    def _on_transform_changed(self):
        sx = self.slider_sx.value()
        sy = self.slider_sy.value()
        ox = self.slider_ox.value()
        oy = self.slider_oy.value()
        rot = self.slider_rot.value()
        pk = self.slider_peek.value()
        self.lbl_sx.setText(f"{sx}%")
        self.lbl_sy.setText(f"{sy}%")
        self.lbl_ox.setText(f"{ox:+d}%" if ox != 0 else "0%")
        self.lbl_oy.setText(f"{oy:+d}%" if oy != 0 else "0%")
        self.lbl_rot.setText(f"{rot:+d}°" if rot != 0 else "0°")
        self.lbl_peek.setText(f"{pk}%")
        if hasattr(self, "slider_zoom") and not getattr(self, "_syncing_zoom_sliders", False):
            avg_z = int(round((sx + sy) * 0.5))
            self._syncing_zoom_sliders = True
            try:
                self.slider_zoom.setValue(avg_z)
                self.lbl_zoom.setText(f"{avg_z}%")
            finally:
                self._syncing_zoom_sliders = False
        self.preview.scale_x = sx / 100.0
        self.preview.scale_y = sy / 100.0
        self.preview.offset_x = ox / 100.0
        self.preview.offset_y = oy / 100.0
        self.preview.rotation_deg = float(rot)
        self.preview.bg_peek_opacity = pk / 100.0
        self.preview.mirror_h = bool(self.chk_mirror.isChecked())
        if not getattr(self, "_applying_interpolated_media", False):
            self._record_or_update_media_kf_from_ui()
        self.preview.update()
        self._sync_live_3d_preview()

    def _on_device_group_toggled(self, dev_type: str, checked: bool):
        """Master checkbox toggle for an entire device group ('umbrella' or 'leviwand') — synced 2-way with Timeline & Control Dock."""
        for i, cb in enumerate(self.dev_checkboxes):
            dt = self._track_types[i] if i < len(self._track_types) else "umbrella"
            if dt == dev_type:
                cb.blockSignals(True)
                cb.setChecked(bool(checked))
                cb.blockSignals(False)
        self._on_active_devices_changed()

    def _on_timeline_unit_toggled(self, idx: int, checked: bool):
        if 0 <= idx < len(self.dev_checkboxes):
            self.dev_checkboxes[idx].setChecked(bool(checked))

    def _on_active_devices_changed(self):
        flags = [cb.isChecked() for cb in self.dev_checkboxes]
        self.preview.active_devices = flags

        # Sync group master checkboxes in Control Dock
        u_idxs = [i for i, dt in enumerate(self._track_types) if dt in ("umbrella", "umbrella_v1")]
        l_idxs = [i for i, dt in enumerate(self._track_types) if dt == "leviwand"]
        u_on = sum(1 for i in u_idxs if i < len(flags) and flags[i])
        l_on = sum(1 for i in l_idxs if i < len(flags) and flags[i])

        if hasattr(self, "_group_master_cbs"):
            if "umbrella" in self._group_master_cbs and u_idxs:
                mcb = self._group_master_cbs["umbrella"]
                mcb.blockSignals(True)
                mcb.setChecked(u_on == len(u_idxs))
                mcb.setText(f"☂️ PAYUNG ({u_on}/{len(u_idxs)})")
                mcb.blockSignals(False)
            if "leviwand" in self._group_master_cbs and l_idxs:
                mcb = self._group_master_cbs["leviwand"]
                mcb.blockSignals(True)
                mcb.setChecked(l_on == len(l_idxs))
                mcb.setText(f"🥢 LEVIWAND ({l_on}/{len(l_idxs)})")
                mcb.blockSignals(False)

        if hasattr(self, "lbl_dev_cnt_pill"):
            parts = []
            if u_idxs:
                parts.append(f"{u_on} PAYUNG ON" if u_on else "PAYUNG OFF")
            if l_idxs:
                parts.append(f"{l_on} LEVIWAND ON" if l_on else "LEVIWAND OFF")
            self.lbl_dev_cnt_pill.setText(" • ".join(parts) if parts else f"{sum(1 for f in flags if f)} Units Active")

        if hasattr(self, "slider_scrub") and hasattr(self.slider_scrub, "setTracksModel"):
            self.slider_scrub.setTracksModel(self._track_types, self._track_names, flags, self._current_canvas_media_title())
        self.preview.update()
        self._sync_live_3d_preview()

    def _current_canvas_media_title(self) -> str:
        if self._source_mode == "text":
            return f"Text: {(self.input_giant_text.text() or 'MixTrix').strip()[:18]}"
        if self._source_mode == "procedural":
            return os.path.basename(self._proc_asset_path or "Procedural FX")
        if self.media_path:
            return os.path.basename(self.media_path)
        return "Canvas Media"

    def _on_live3d_toggled(self, enabled: bool):
        self._live_3d_enabled = bool(enabled)
        if hasattr(self, "live3d_card") and self.live3d_card is not None:
            self.live3d_card.setVisible(self._live_3d_enabled)
        if self._live_3d_enabled:
            self._sync_live_3d_preview()

    def _sync_live_3d_preview(self, proj_t: Optional[float] = None):
        """Updates the embedded LIVE 3D STAGE PREVIEW card using zero-decode shared Canvas samples."""
        if not getattr(self, "_live_3d_enabled", True) or getattr(self, "live_3d_canvas", None) is None:
            return
        tracks = list(getattr(self.project, "tracks", None) or [])
        if not tracks:
            return
        if proj_t is None:
            proj_t = self._get_canvas_timeline_start() + self._get_current_rel_canvas_sec()
        from ..core.blocking import StageBlockingEngine
        from ..core.device_config import DeviceType
        tids = [t.id for t in tracks]
        formations = getattr(self.project, "blocking_formations", [])
        pos_map = StageBlockingEngine.sample_positions_at(formations, tids, float(proj_t))

        rgb_src = self.preview._get_transformed_rgb()
        flags = [cb.isChecked() for cb in self.dev_checkboxes]
        pos_sig = tuple(
            (k, round(float(v[0]), 2), round(float(v[1]), 2), round(float(v[2]), 2), round(float(v[3]), 2))
            for k, v in pos_map.items()
        )
        l3d_sig = (
            id(rgb_src),
            tuple(flags),
            round(self.preview.scale_x, 3),
            round(self.preview.scale_y, 3),
            round(self.preview.offset_x, 3),
            round(self.preview.offset_y, 3),
            round(self.preview.radius_mult, 3),
            pos_sig,
        )
        if getattr(self, "_last_live_3d_sig", None) == l3d_sig:
            return
        self._last_live_3d_sig = l3d_sig

        crops = self.preview.get_crops()
        render_data = []
        for idx, trk in enumerate(tracks):
            is_on = (flags[idx] if idx < len(flags) else True)
            dt_obj = getattr(trk, "device_type", DeviceType.UMBRELLA)
            is_lw = (str(getattr(dt_obj, "value", "")).lower() == "leviwand")
            led_colors = None
            pov_buf = None
            raw_img = None
            if is_on and rgb_src is not None:
                crop_i = crops[idx] if idx < len(crops) else [0.0, 0.0, 1.0, 1.0]
                if dt_obj == DeviceType.UMBRELLA_V1:
                    led_colors = FrameProcessor.sample_umbrella_v1_from_canvas(rgb_src, crop_i, gamma_val=1.0, brightness=1.0)
                elif not is_lw:
                    led_colors = FrameProcessor.sample_umbrella_canvas_direct(rgb_src, crop_i, gamma_val=1.0, brightness=1.0)
                else:
                    h_r, w_r = rgb_src.shape[:2]
                    cx_f = 0.5 * (float(crop_i[0]) + float(crop_i[2]))
                    ix = max(0, min(w_r - 1, int(round(cx_f * (w_r - 1)))))
                    col_src = np.repeat(rgb_src[:, ix:ix + 1, :], 4, axis=1)
                    raw_img = col_src
                    pov_buf = FrameProcessor.extract_leviwand_pov_buffers(col_src, gamma_val=1.0, brightness=1.0, mode="orbit", return_bytes=False)
            elif not is_on:
                # Bypassed devices preserve regular non-Canvas timeline visual if any exists at proj_t!
                for c_ex in (trk.clips or []):
                    if c_ex.start_time <= proj_t <= c_ex.end_time and not str(getattr(c_ex, "title", "")).startswith("[CANVAS]"):
                        img_ex = FrameProcessor.sample_track_visual(trk, proj_t)
                        if img_ex is not None:
                            if dt_obj == DeviceType.UMBRELLA_V1:
                                _, led_colors = FrameProcessor.sample_umbrella_v1_frame(img_ex, gamma_val=1.0, brightness=1.0, return_bytes=False, return_numpy=True)
                            elif not is_lw:
                                _, led_colors = FrameProcessor.sample_umbrella_frame(img_ex, gamma_val=1.0, brightness=1.0, return_bytes=False, return_numpy=True)
                            else:
                                raw_img = img_ex
                                pov_buf = FrameProcessor.extract_leviwand_pov_buffers(img_ex, gamma_val=1.0, brightness=1.0, mode="orbit", return_bytes=False)
                        break
            render_data.append({
                "track_id": trk.id,
                "name": trk.name,
                "device_type": dt_obj,
                "led_colors": led_colors,
                "pov_buffers": pov_buf,
                "raw_img_rgb": raw_img,
                "is_selected": False,
            })
        self.live_3d_canvas.update_stage_state(render_data, pos_map)
        if not getattr(self.live_3d_canvas, "_user_orbited_cam", False):
            self.live_3d_canvas.auto_frame_front_stack()

    def _toggle_media_deck_collapsed(self):
        if not hasattr(self, "media_deck_card"):
            return
        vis = not self.media_deck_card.isVisible()
        self.media_deck_card.setVisible(vis)
        if hasattr(self, "btn_deck_collapse"):
            self.btn_deck_collapse.setText("«" if vis else "»")

    def _switch_media_deck_tab(self, cat_key: str):
        self._active_deck_cat = cat_key
        for k, rb in getattr(self, "_deck_rail_btns", {}).items():
            rb.blockSignals(True)
            rb.setChecked(k == cat_key)
            rb.blockSignals(False)
        if hasattr(self, "media_deck_card") and not self.media_deck_card.isVisible():
            self.media_deck_card.setVisible(True)
            self.btn_deck_collapse.setText("«")

        if cat_key == "text":
            self.deck_scroll.setVisible(False)
            self.deck_search_row_w.setVisible(False)
            self.btn_pick.setVisible(False)
            self.lbl_deck_title.setText("MOTION TEXT")
            self._set_source_mode("text")
            return

        self.deck_scroll.setVisible(True)
        self.deck_search_row_w.setVisible(True)
        self.btn_pick.setVisible(True)
        titles = {
            "images": "IMAGES",
            "my_media": "MY MEDIA",
            "colors": "COLORS & FX",
            "anim": "ANIMATIONS",
            "fav": "FAVORITES",
            "preset": "PRESETS",
        }
        self.lbl_deck_title.setText(titles.get(cat_key, "MEDIA DECK"))
        if self._source_mode == "text":
            self._source_mode = "file"
            self.btn_mode_file.setChecked(True)
            self.btn_mode_text.setChecked(False)
            self._update_anim_row_visibility()
        self._populate_media_deck_category(cat_key)

    def _get_host_asset_library(self):
        p = self.parent()
        while p is not None:
            if hasattr(p, "asset_library") and getattr(p, "asset_library", None) is not None:
                return p.asset_library
            p = p.parent()
        return None

    def _populate_media_deck_category(self, cat_key: str):
        from .asset_library import DraggableAssetCard, cv_to_pixmap
        # Clear current layout items without destroying cached items unnecessarily
        while self.deck_vbox.count() > 1:
            it = self.deck_vbox.takeAt(0)
            if it and it.widget():
                it.widget().setVisible(False)

        cards = self._deck_cards_cache.get(cat_key)
        if cards is None:
            cards = []
            show_b = (cat_key == "colors")
            alib = self._get_host_asset_library()
            src_list = []
            if alib is not None:
                attr_map = {
                    "images": "image_cards",
                    "my_media": "my_media_cards",
                    "colors": "color_cards",
                    "anim": "animation_cards",
                    "fav": "favorite_cards",
                    "preset": "custom_preset_cards",
                }
                src_list = list(getattr(alib, attr_map.get(cat_key, ""), []) or [])

            if src_list:
                for sc in src_list:
                    dc = DraggableAssetCard(
                        title=sc.title,
                        asset_type=sc.asset_type,
                        asset_path=sc.asset_path,
                        badge_text=sc.badge_text,
                        thumbnail_pixmap=sc.thumbnail_pixmap,
                        parent=self.deck_container,
                        deletable=False,
                        preset_clip=sc.preset_clip,
                        show_badge=show_b,
                        card_size=(174, 80),
                    )
                    dc.clicked.connect(lambda c=dc: self._on_media_deck_card_clicked(c))
                    cards.append(dc)
            else:
                # Lightweight standalone directory scan fallback if opened outside MainWindow
                from ..core.path_utils import get_resource_path, get_user_writable_dir
                if cat_key == "colors":
                    from ..core.procedural_generator import ProceduralGenerator
                    for t_n, p_t, p_im, b_t in (
                        ("Text", "text", ProceduralGenerator.generate_text_thumbnail(), "TXT"),
                        ("Solid", "procedural", ProceduralGenerator.generate_solid(), "CLR"),
                        ("Gradient", "procedural", ProceduralGenerator.generate_gradient(), "CLR"),
                        ("Rainbow", "procedural", ProceduralGenerator.generate_rainbow(), "CLR"),
                    ):
                        dc = DraggableAssetCard(t_n, p_t, t_n.lower(), b_t, cv_to_pixmap(p_im), self.deck_container, show_badge=True, card_size=(174, 80))
                        dc.clicked.connect(lambda c=dc: self._on_media_deck_card_clicked(c))
                        cards.append(dc)
                elif cat_key in ("anim", "my_media", "images"):
                    sub = "animations" if cat_key == "anim" else ("my_media" if cat_key == "my_media" else "library")
                    d_p = get_resource_path(f"assets/{sub}")
                    t_d = get_resource_path(f"assets/{sub}/thumbnails")
                    if os.path.exists(d_p):
                        exts = (".mp4", ".gif", ".bin", ".png", ".jpg")
                        for fn in sorted(os.listdir(d_p))[:40]:
                            if fn.lower().endswith(exts):
                                fp = os.path.join(d_p, fn)
                                tp = os.path.join(t_d, os.path.splitext(fn)[0] + ".png")
                                px = QPixmap(tp) if os.path.exists(tp) else (QPixmap(fp) if fn.lower().endswith((".png", ".jpg", ".gif")) else QPixmap())
                                at = "video" if fn.lower().endswith(".mp4") else ("animation" if fn.lower().endswith((".gif", ".bin")) else "image")
                                dc = DraggableAssetCard(os.path.splitext(fn)[0].replace("-", " "), at, fp, "", px, self.deck_container, show_badge=False, card_size=(174, 80))
                                dc.clicked.connect(lambda c=dc: self._on_media_deck_card_clicked(c))
                                cards.append(dc)
            self._deck_cards_cache[cat_key] = cards

        q = self.edit_deck_search.text().strip().lower() if hasattr(self, "edit_deck_search") else ""
        for dc in cards:
            self.deck_vbox.insertWidget(self.deck_vbox.count() - 1, dc)
            vis = (not q) or (q in dc.title.lower()) or (q in dc.asset_path.lower())
            dc.setVisible(vis)

    def _filter_media_deck_cards(self, text: str):
        q = text.strip().lower()
        for dc in self._deck_cards_cache.get(self._active_deck_cat, []):
            dc.setVisible((not q) or (q in dc.title.lower()) or (q in dc.asset_path.lower()))

    def _import_into_deck(self):
        alib = self._get_host_asset_library()
        if alib is not None and hasattr(alib, "import_media_dialog"):
            alib.import_media_dialog("all")
            self._deck_cards_cache.pop("my_media", None)
            self._deck_cards_cache.pop("anim", None)
            self._switch_media_deck_tab("my_media")
        else:
            self._pick_file()

    def _on_media_deck_card_clicked(self, card):
        if card is None:
            return
        for dc in self._deck_cards_cache.get(self._active_deck_cat, []):
            dc.set_selected(dc is card)
        atype = str(getattr(card, "asset_type", "video") or "video")
        apath = str(getattr(card, "asset_path", "") or "")
        pclip = getattr(card, "preset_clip", None)
        if atype == "text":
            self._switch_media_deck_tab("text")
            return
        if atype in ("procedural", "transition"):
            self._release_media()
            self._source_mode = "procedural"
            self.media_type = atype
            self.media_path = apath
            self._proc_asset_type = atype
            self._proc_asset_path = apath
            self._proc_preset_clip = dict(pclip) if isinstance(pclip, dict) else None
            self.btn_pick.setText(card.title)
            self._vid_dur_sec = max(0.5, float(self.spin_dur.value()))
            self._trim_in_sec = 0.0
            self._trim_out_sec = self._vid_dur_sec
            self._anim_t = 0.0
            self.slider_scrub.setTrimRange(0, 1000)
            self.slider_scrub.setEnabled(True)
            self._update_anim_row_visibility()
            self._render_animated_preview(0.0)
            self._is_playing = True
            self.btn_play.setText("❚❚ Pause")
            self._play_timer.start()
            self._rebuild_blocking_keyframes_and_bounds()
            self._refresh_audio_waveform_and_pill()
            self._on_active_devices_changed()
            self._sync_live_blocking_at_rel_sec(0.0)
            self._sync_canvas_audio(True, force_seek=True)
            return
        if apath and os.path.exists(apath):
            if apath.lower().endswith(".bin"):
                self._release_media()
                self._source_mode = "anim_bin"
                self.media_type = "animation"
                self.media_path = apath
                self._proc_asset_type = "animation"
                self._proc_asset_path = apath
                self.btn_pick.setText(card.title)
                self._vid_dur_sec = max(0.5, float(self.spin_dur.value()))
                self._trim_in_sec = 0.0
                self._trim_out_sec = self._vid_dur_sec
                self._anim_t = 0.0
                self.slider_scrub.setTrimRange(0, 1000)
                self.slider_scrub.setEnabled(True)
                self._update_anim_row_visibility()
                self._render_animated_preview(0.0)
                self._is_playing = True
                self.btn_play.setText("❚❚ Pause")
                self._play_timer.start()
                self._rebuild_blocking_keyframes_and_bounds()
                self._refresh_audio_waveform_and_pill()
                self._on_active_devices_changed()
                self._sync_live_blocking_at_rel_sec(0.0)
                self._sync_canvas_audio(True, force_seek=True)
            else:
                self._load_media_path(apath, auto_play=True, set_default_dur=(self._edit_origin_start is None))
                self._on_active_devices_changed()

    def _update_anim_row_visibility(self):
        is_text = (self._source_mode == "text")
        is_img = (self._source_mode == "file" and self.media_type == "image" and self._static_img_rgb is not None)
        self.anim_ctrl_row_w.setVisible(is_text or is_img)
        self.lbl_txt_in.setVisible(is_text)
        self.input_giant_text.setVisible(is_text)
        self.combo_giant_color.setVisible(is_text)
        self.lbl_anim_in.setVisible(is_text or is_img)
        self.combo_canvas_anim.setVisible(is_text or is_img)

    def _set_source_mode(self, mode: str):
        self._source_mode = "text" if mode == "text" else "file"
        self.btn_mode_file.setChecked(self._source_mode == "file")
        self.btn_mode_text.setChecked(self._source_mode == "text")
        self.btn_pick.setVisible(self._source_mode == "file")
        self._update_anim_row_visibility()
        if self._source_mode == "text":
            self._release_media()
            if self.combo_canvas_anim.currentData() == "none":
                idx_sc = self.combo_canvas_anim.findData("scroll_lr")
                if idx_sc >= 0:
                    self.combo_canvas_anim.blockSignals(True)
                    self.combo_canvas_anim.setCurrentIndex(idx_sc)
                    self.combo_canvas_anim.blockSignals(False)
            self._anim_t = 0.0
            self._vid_dur_sec = max(0.5, float(self.spin_dur.value()))
            self._trim_in_sec = 0.0
            self._trim_out_sec = self._vid_dur_sec
            self.slider_scrub.setTrimRange(0, 1000)
            self.slider_scrub.setEnabled(True)
            self._rebuild_blocking_keyframes_and_bounds()
            self._render_animated_preview(0.0)
            self._is_playing = True
            self.btn_play.setText("❚❚ Pause")
            self._play_timer.start()
            self._sync_live_blocking_at_rel_sec(0.0)
            self._sync_canvas_audio(True, force_seek=True)
        else:
            self._is_playing = False
            self._play_timer.stop()
            self.btn_play.setText("▶ Play")
            self._sync_canvas_audio(False)
            if self.media_path and os.path.exists(self.media_path):
                self._load_media_path(self.media_path, auto_play=True, set_default_dur=False)

    def _on_anim_settings_changed(self):
        if self._source_mode == "text" or (self._source_mode == "file" and self.media_type == "image" and self._static_img_rgb is not None):
            anim = self.combo_canvas_anim.currentData() or "none"
            self._vid_dur_sec = max(0.5, float(self.spin_dur.value()))
            self._trim_in_sec = 0.0
            self._trim_out_sec = self._vid_dur_sec
            self.slider_scrub.setTrimRange(0, 1000)
            self.slider_scrub.setEnabled(True)
            self._rebuild_blocking_keyframes_and_bounds()
            if anim != "none" or self._source_mode == "text":
                self._render_animated_preview(self._anim_t)
                self._is_playing = True
                self.btn_play.setText("❚❚ Pause")
                if not self._play_timer.isActive():
                    self._play_timer.start()
                self._sync_canvas_audio(True, force_seek=True)
            else:
                self.preview._set_rgb_frame(self._static_img_rgb)
                self._is_playing = False
                self._play_timer.stop()
                self.btn_play.setText("▶ Play")
                self._sync_canvas_audio(False)
            self._sync_live_blocking_at_rel_sec()
            self._update_tc_ui()

    def _render_base_text_rgb(self, t_sec: float, w: int = 512, h: int = 240) -> np.ndarray:
        """Renders crisp centered text banner as base RGB image for all 16 interactive animations."""
        txt = (self.input_giant_text.text() or "MixTrix").strip() or "MixTrix"
        col_mode = self.combo_giant_color.currentData() or "rainbow"
        img = np.zeros((h, w, 3), dtype=np.uint8)
        font = cv2.FONT_HERSHEY_DUPLEX
        base_scale = 2.6 if len(txt) <= 10 else (1.9 if len(txt) <= 18 else 1.35)
        thick = max(4, int(round(base_scale * 2.6)))
        (tw, th), _ = cv2.getTextSize(txt, font, base_scale, thick)
        if tw > w - 24:
            base_scale *= (w - 24) / float(max(1, tw))
            thick = max(3, int(round(base_scale * 2.5)))
            (tw, th), _ = cv2.getTextSize(txt, font, base_scale, thick)
        tx = int((w - tw) * 0.5)
        ty = int((h + th) * 0.5)
        mask = np.zeros((h, w), dtype=np.uint8)
        cv2.putText(mask, txt, (tx, ty), font, base_scale, 255, thick, cv2.LINE_AA)
        if col_mode == "rainbow":
            xx = np.linspace(0, 179, w, dtype=np.float32)
            hue = ((xx + t_sec * 65.0) % 180.0).astype(np.uint8)
            hsv = np.zeros((h, w, 3), dtype=np.uint8)
            hsv[:, :, 0] = hue[None, :]
            hsv[:, :, 1] = 240
            hsv[:, :, 2] = 255
            grad_rgb = cv2.cvtColor(hsv, cv2.COLOR_HSV2RGB)
            img[mask > 0] = grad_rgb[mask > 0]
        else:
            palette = {
                "cyan": (0, 235, 255),
                "magenta": (235, 65, 255),
                "gold": (255, 200, 40),
                "white": (255, 255, 255),
                "fire": (255, 85, 20),
            }
            img[mask > 0] = palette.get(col_mode, (0, 235, 255))
        return img

    @staticmethod
    def _apply_interactive_canvas_anim(base_rgb: np.ndarray, anim: str, t_sec: float, cycle: float = 4.0) -> np.ndarray:
        """Applies 16 rich interactive animations (Shatter/Assemble, Slide, Wave, Curtain, Laser, Glitch, Spin, etc.) to ANY Image or Text!"""
        if base_rgb is None or anim == "none":
            return base_rgb
        h, w = base_rgb.shape[:2]
        u = (t_sec % cycle) / max(0.01, cycle)  # 0.0 -> 1.0

        def _tile_scatter(progress: float) -> np.ndarray:
            """progress=0.0 -> shattered apart; progress=1.0 -> cleanly locked together as 1."""
            p = max(0.0, min(1.0, progress))
            ease = 1.0 - (1.0 - p) ** 3
            if ease >= 0.995:
                return base_rgb
            out = np.zeros_like(base_rgb)
            rows, cols = 6, 10
            th, tw = max(1, h // rows), max(1, w // cols)
            for r in range(rows):
                y0 = r * th
                y1 = h if r == rows - 1 else (r + 1) * th
                for c in range(cols):
                    x0 = c * tw
                    x1 = w if c == cols - 1 else (c + 1) * tw
                    # Deterministic outward scatter vector per tile
                    seed = (r * 31 + c * 17 + 7)
                    ang = (seed % 360) * (math.pi / 180.0)
                    dist = (0.45 + ((seed * 13) % 100) / 140.0) * max(w, h) * 0.55
                    dx = int(round(math.cos(ang) * dist * (1.0 - ease)))
                    dy = int(round(math.sin(ang) * dist * (1.0 - ease)))
                    dst_x0, dst_y0 = x0 + dx, y0 + dy
                    dst_x1, dst_y1 = x1 + dx, y1 + dy
                    ix0, iy0 = max(0, dst_x0), max(0, dst_y0)
                    ix1, iy1 = min(w, dst_x1), min(h, dst_y1)
                    if ix1 > ix0 and iy1 > iy0:
                        sx0 = x0 + (ix0 - dst_x0)
                        sy0 = y0 + (iy0 - dst_y0)
                        out[iy0:iy1, ix0:ix1] = base_rgb[sy0:sy0 + (iy1 - iy0), sx0:sx0 + (ix1 - ix0)]
            return out

        if anim == "assemble":
            return _tile_scatter(min(1.0, u / 0.55))
        elif anim == "shatter_out":
            return _tile_scatter(1.0 if u < 0.40 else max(0.0, 1.0 - (u - 0.40) / 0.55))
        elif anim == "assemble_loop":
            if u < 0.35:
                return _tile_scatter(u / 0.35)
            elif u < 0.65:
                return base_rgb
            else:
                return _tile_scatter(max(0.0, 1.0 - (u - 0.65) / 0.35))
        elif anim == "scroll_lr":
            shift = int(round(u * w))
            return np.roll(base_rgb, shift, axis=1)
        elif anim == "scroll_rl":
            shift = -int(round(u * w))
            return np.roll(base_rgb, shift, axis=1)
        elif anim == "slide_in_l":
            p = 1.0 - (1.0 - min(1.0, u / 0.45)) ** 3
            dx = int(round(-(1.0 - p) * w))
            M = np.array([[1.0, 0.0, float(dx)], [0.0, 1.0, 0.0]], dtype=np.float32)
            return cv2.warpAffine(base_rgb, M, (w, h), borderMode=cv2.BORDER_CONSTANT, borderValue=(0, 0, 0))
        elif anim == "slide_in_up":
            p = 1.0 - (1.0 - min(1.0, u / 0.45)) ** 3
            dy = int(round((1.0 - p) * h))
            M = np.array([[1.0, 0.0, 0.0], [0.0, 1.0, float(dy)]], dtype=np.float32)
            return cv2.warpAffine(base_rgb, M, (w, h), borderMode=cv2.BORDER_CONSTANT, borderValue=(0, 0, 0))
        elif anim == "zoom_in":
            p = 1.0 - (1.0 - min(1.0, u / 0.45)) ** 3
            sc = max(0.08, p)
            M = cv2.getRotationMatrix2D((w * 0.5, h * 0.5), 0.0, sc)
            return cv2.warpAffine(base_rgb, M, (w, h), borderMode=cv2.BORDER_CONSTANT, borderValue=(0, 0, 0))
        elif anim == "pulse":
            sc = 0.80 + 0.28 * (0.5 + 0.5 * math.sin(u * math.pi * 4.0))
            M = cv2.getRotationMatrix2D((w * 0.5, h * 0.5), 0.0, sc)
            return cv2.warpAffine(base_rgb, M, (w, h), borderMode=cv2.BORDER_CONSTANT, borderValue=(0, 0, 0))
        elif anim == "wave":
            out = np.zeros_like(base_rgb)
            amp = max(4.0, h * 0.14)
            xs = np.arange(w, dtype=np.float32)
            shifts = np.round(np.sin(xs * (2.0 * math.pi / max(1.0, w * 0.45)) + u * math.pi * 4.0) * amp).astype(np.int32)
            yy = np.arange(h, dtype=np.int32)[:, None]
            src_y = (yy - shifts[None, :])
            valid = (src_y >= 0) & (src_y < h)
            src_y_cl = np.clip(src_y, 0, h - 1)
            out = base_rgb[src_y_cl, np.arange(w)[None, :]]
            out[~valid] = 0
            return out
        elif anim == "curtain":
            p = min(1.0, u / 0.50) if u < 0.78 else max(0.0, 1.0 - (u - 0.78) / 0.22)
            half = int(round((w * 0.5) * p))
            out = np.zeros_like(base_rgb)
            cx = w // 2
            x0, x1 = max(0, cx - half), min(w, cx + half)
            out[:, x0:x1] = base_rgb[:, x0:x1]
            return out
        elif anim == "laser_scan":
            out = (base_rgb.astype(np.float32) * 0.28).astype(np.uint8)
            bar_x = int(round(u * (w + 60))) - 30
            bw = max(14, w // 14)
            x0, x1 = max(0, bar_x - bw), min(w, bar_x + bw)
            if x1 > x0:
                out[:, x0:x1] = np.clip(base_rgb[:, x0:x1].astype(np.int16) + 75, 0, 255).astype(np.uint8)
                if 0 <= bar_x < w - 2:
                    out[:, bar_x:bar_x + 3] = (0, 240, 255)
            return out
        elif anim == "glitch":
            out = base_rgb.copy()
            phase = int(t_sec * 16.0)
            dx = ((phase * 37) % 19) - 9
            if abs(dx) > 2:
                out[:, :, 0] = np.roll(out[:, :, 0], dx, axis=1)
                out[:, :, 2] = np.roll(out[:, :, 2], -dx, axis=1)
                sy0 = (phase * 53) % max(1, h - 24)
                out[sy0:sy0 + 18] = np.roll(out[sy0:sy0 + 18], dx * 3, axis=1)
            return out
        elif anim == "spin_in":
            p = 1.0 - (1.0 - min(1.0, u / 0.55)) ** 3
            ang = (1.0 - p) * 360.0
            sc = max(0.10, p)
            M = cv2.getRotationMatrix2D((w * 0.5, h * 0.5), ang, sc)
            return cv2.warpAffine(base_rgb, M, (w, h), borderMode=cv2.BORDER_CONSTANT, borderValue=(0, 0, 0))
        elif anim == "rainbow_shimmer":
            hsv = cv2.cvtColor(base_rgb, cv2.COLOR_RGB2HSV)
            shift = int(round(u * 180.0))
            hsv[:, :, 0] = (hsv[:, :, 0].astype(np.int16) + shift) % 180
            hsv[:, :, 1] = np.maximum(hsv[:, :, 1], 190)
            lit = (base_rgb.max(axis=2) > 12)
            res = cv2.cvtColor(hsv, cv2.COLOR_HSV2RGB)
            res[~lit] = 0
            return res
        return base_rgb

    def _render_animated_frame(self, t_sec: float) -> Optional[np.ndarray]:
        if self._source_mode == "procedural":
            if isinstance(self._proc_preset_clip, dict):
                tc = TimelineClipModel.from_dict(dict(self._proc_preset_clip, start_time=0.0, duration=max(1.0, float(self.spin_dur.value()))))
            else:
                tc = TimelineClipModel(
                    title=self._proc_asset_path or "FX",
                    asset_type=self._proc_asset_type,
                    asset_path=self._proc_asset_path,
                    start_time=0.0,
                    duration=max(1.0, float(self.spin_dur.value())),
                )
            return FrameProcessor.sample_clip_visual(tc, float(t_sec))
        if self._source_mode == "anim_bin" and self.media_path and os.path.exists(self.media_path):
            return FrameProcessor.read_animation_frame(self.media_path, float(t_sec))
        anim = self.combo_canvas_anim.currentData() or "none"
        if self._source_mode == "text":
            base = self._render_base_text_rgb(t_sec, w=512, h=240)
            return self._apply_interactive_canvas_anim(base, anim, t_sec, cycle=4.0)
        if self._static_img_rgb is not None:
            return self._apply_interactive_canvas_anim(self._static_img_rgb, anim, t_sec, cycle=4.0)
        return None

    def _render_animated_preview(self, t_sec: float):
        rgb = self._render_animated_frame(t_sec)
        if rgb is not None:
            self.preview._set_rgb_frame(rgb)
        self._vid_cur_sec = t_sec % max(0.1, self._vid_dur_sec)
        self._update_tc_ui()

    def _export_animated_canvas_mp4(self) -> str:
        """Renders a crisp looping 4-second 25fps MP4 of the animated Image or Text Banner for 1:1 Timeline/Hardware playback."""
        import hashlib
        anim = self.combo_canvas_anim.currentData() or "none"
        if self._source_mode == "text":
            txt = (self.input_giant_text.text() or "MixTrix").strip() or "MixTrix"
            col_mode = self.combo_giant_color.currentData() or "rainbow"
            sig = f"text|{txt}|{anim}|{col_mode}"
            w, h = 512, 240
        else:
            sig = f"img|{self.media_path}|{anim}"
            h, w = self._static_img_rgb.shape[:2]
            w = max(64, (w // 2) * 2)
            h = max(64, (h // 2) * 2)
        from ..core.path_utils import get_user_writable_dir
        key_hash = hashlib.md5(sig.encode("utf-8")).hexdigest()[:10]
        out_dir = get_user_writable_dir("generated_canvas")
        out_mp4 = os.path.join(out_dir, f"canvas_anim_{key_hash}.mp4")
        fps, n_frames = 25, 100  # Exact 4.0s seamless loop
        vw = cv2.VideoWriter(out_mp4, cv2.VideoWriter_fourcc(*"mp4v"), float(fps), (w, h))
        if not vw.isOpened():
            raise RuntimeError(f"Gagal membuat file video Canvas di: {out_mp4}")
        for fi in range(n_frames):
            rgb = self._render_animated_frame(fi / float(fps))
            if rgb is not None:
                if rgb.shape[1] != w or rgb.shape[0] != h:
                    rgb = cv2.resize(rgb, (w, h), interpolation=cv2.INTER_AREA)
                vw.write(cv2.cvtColor(rgb, cv2.COLOR_RGB2BGR))
        vw.release()
        return out_mp4

    def _reset_adjustments(self):
        self._push_canvas_undo()
        self._kf_custom_deltas.clear()
        self._media_keyframes.clear()
        self._base_media_xform = {"scale_x": 100, "scale_y": 100, "offset_x": 0, "offset_y": 0, "rotation": 0}
        self._applying_interpolated_media = True
        try:
            if hasattr(self, "slider_zoom"):
                self.slider_zoom.setValue(100)
            self.slider_sx.setValue(100)
            self.slider_sy.setValue(100)
            self.slider_ox.setValue(0)
            self.slider_oy.setValue(0)
            self.slider_rot.setValue(0)
        finally:
            self._applying_interpolated_media = False
        self.slider_peek.setValue(24)
        self.preview.radius_mult = 1.0
        self.chk_mirror.setChecked(False)
        for cb in self.dev_checkboxes:
            cb.setChecked(True)
        self._rebuild_media_lane_ui()
        self._on_blocking_changed()
        self._on_transform_changed()

    def _on_radius_changed(self, val: int):
        self.preview.radius_mult = 1.0
        self.preview.update()

    def _shutdown_canvas_audio(self):
        if self._aud_player is not None:
            try:
                from PySide6.QtCore import QUrl
                self._aud_player.stop()
                self._aud_player.setSource(QUrl())
            except Exception:
                pass

    def _release_media(self):
        self._is_playing = False
        self._play_timer.stop()
        self._scrub_seek_timer.stop()
        self._pending_scrub_val = None
        self._last_seek_frame = -1
        self.btn_play.setText("▶ Play")
        self._sync_canvas_audio(False)
        if self._vid_cap is not None:
            try:
                self._vid_cap.release()
            except Exception:
                pass
            self._vid_cap = None
        self._vid_cur_sec = 0.0
        self._vid_dur_sec = 0.0
        self._gif_frames.clear()
        self._gif_idx = 0
        self.slider_scrub.setEnabled(False)
        self.slider_scrub.setValue(0)
        self.slider_scrub.setPlayheadLabel("00:00.0")
        self.lbl_vid_tc.setText("00:00.0")

    def _update_tc_ui(self):
        c, d = self._vid_cur_sec, max(0.01, self._vid_dur_sec)
        tc_short = f"{int(c//60):02d}:{c%60:04.1f}"
        self.lbl_vid_tc.setText(tc_short)
        self.slider_scrub.blockSignals(True)
        self.slider_scrub.setValue(int(min(1000, max(0, (c / d) * 1000.0))))
        self.slider_scrub.setPlayheadLabel(tc_short)
        self.slider_scrub.blockSignals(False)
        if not getattr(self, "_in_play_tick", False):
            self._anchor_play_clock()
        if hasattr(self, "lbl_pink_range"):
            ti = max(0.0, float(getattr(self, "_trim_in_sec", 0.0)))
            to = max(ti, float(getattr(self, "_trim_out_sec", 0.0) or d))
            self.lbl_pink_range.setText(f"{int(ti//60)}:{ti%60:04.1f}–{int(to//60)}:{to%60:04.1f}")

    def _on_pink_trim_changed(self, in_val: int, out_val: int):
        d = max(0.1, float(self._vid_dur_sec or 0.0))
        self._trim_in_sec = round((in_val / 1000.0) * d, 2)
        self._trim_out_sec = round((out_val / 1000.0) * d, 2)
        trim_dur = max(0.2, round(self._trim_out_sec - self._trim_in_sec, 2))
        self.spin_dur.blockSignals(True)
        self.spin_dur.setValue(min(300.0, trim_dur))
        self.spin_dur.blockSignals(False)
        if hasattr(self, "lbl_pink_range"):
            ti, to = self._trim_in_sec, max(self._trim_in_sec, self._trim_out_sec)
            self.lbl_pink_range.setText(f"{int(ti//60)}:{ti%60:04.1f}–{int(to//60)}:{to%60:04.1f}")
        self._rebuild_blocking_keyframes_and_bounds()
        self._refresh_audio_waveform_and_pill()
        self._sync_live_blocking_at_rel_sec()

    def _set_pink_in_at_cur(self):
        if self._vid_dur_sec <= 0.1:
            return
        cur_v = self.slider_scrub.value()
        out_v = max(cur_v + 5, self.slider_scrub.outValue())
        self.slider_scrub.setTrimRange(cur_v, out_v)
        self._on_pink_trim_changed(self.slider_scrub.inValue(), self.slider_scrub.outValue())

    def _set_pink_out_at_cur(self):
        if self._vid_dur_sec <= 0.1:
            return
        cur_v = self.slider_scrub.value()
        in_v = min(cur_v - 5, self.slider_scrub.inValue())
        self.slider_scrub.setTrimRange(max(0, in_v), max(5, cur_v))
        self._on_pink_trim_changed(self.slider_scrub.inValue(), self.slider_scrub.outValue())

    def _on_scrub_moved(self, val: int):
        # If user manually clicks/snaps onto a Keyframe or Marking while playing, pause immediately so they can inspect & edit!
        snap_stop = (
            any(abs(int(val) - int(k["val"])) <= 2 for k in getattr(self, "_canvas_keyframes", []))
            or any(abs(int(val) - self._rel_to_scrub_val(float(mk.get("rel_t", 0.0)))) <= 2 for mk in getattr(self, "_media_keyframes", []))
            or any(abs(int(val) - self._rel_to_scrub_val(float(rm))) <= 2 for rm in getattr(self, "_canvas_markings", []))
        )
        if self._is_playing and snap_stop:
            self._is_playing = False
            self._play_timer.stop()
            self.btn_play.setText("▶ Play")
            self._sync_canvas_audio(False)
        is_img_or_text = (self._source_mode in ("text", "procedural", "anim_bin")) or (
            self._source_mode == "file" and self.media_type == "image" and self._static_img_rgb is not None
        )
        if is_img_or_text:
            self._anim_t = (val / 1000.0) * max(0.1, self._vid_dur_sec)
            anim = self.combo_canvas_anim.currentData() or "none"
            if self._source_mode in ("text", "procedural", "anim_bin") or anim != "none":
                self._render_animated_preview(self._anim_t)
            else:
                self._vid_cur_sec = self._anim_t
                self._update_tc_ui()
            self._sync_live_blocking_at_rel_sec()
            self._sync_canvas_audio(self._is_playing, force_seek=True)
            return
        if self._vid_cap is not None and self._vid_dur_sec > 0.05:
            # Instant UI timecode + live blocking update (zero lag at 60-120 FPS), coalesce heavy OpenCV seek!
            self._vid_cur_sec = (val / 1000.0) * self._vid_dur_sec
            c = self._vid_cur_sec
            tc_short = f"{int(c//60):02d}:{c%60:04.1f}"
            self.lbl_vid_tc.setText(tc_short)
            self.slider_scrub.setPlayheadLabel(tc_short)
            self._sync_live_blocking_at_rel_sec()
            self._sync_canvas_audio(self._is_playing, force_seek=True)
            self._pending_scrub_val = int(val)
            if not self._scrub_seek_timer.isActive():
                self._scrub_seek_timer.start()
        elif self._gif_frames:
            dur = max(0.1, self._vid_dur_sec)
            self._vid_cur_sec = (val / 1000.0) * dur
            self._gif_idx = int(self._vid_cur_sec * 25.0) % len(self._gif_frames)
            self.preview._set_rgb_frame(self._gif_frames[self._gif_idx])
            self._update_tc_ui()
            self._sync_live_blocking_at_rel_sec()
            self._sync_canvas_audio(self._is_playing, force_seek=True)
        else:
            # Even before picking media, allow scrubbing demo frame across blocking keyframes!
            self._vid_cur_sec = (val / 1000.0) * max(0.1, self._vid_dur_sec)
            self._update_tc_ui()
            self._sync_live_blocking_at_rel_sec()
            self._sync_canvas_audio(self._is_playing, force_seek=True)

    def _flush_scrub_seek(self):
        """Performs the actual coalesced OpenCV frame seek so dragging Pink/Cyan handles never stutters."""
        self._scrub_seek_timer.stop()
        val = self._pending_scrub_val
        self._pending_scrub_val = None
        if val is None or self._vid_cap is None or self._vid_dur_sec <= 0.05:
            return
        self._vid_cur_sec = (val / 1000.0) * self._vid_dur_sec
        target_f = max(0, min(self._vid_total_frames - 1, int(round(self._vid_cur_sec * self._vid_fps))))
        if target_f != self._last_seek_frame:
            self._last_seek_frame = target_f
            cached_rgb = FrameProcessor.peek_cached_video_frame(self.media_path, target_f) if self.media_path else None
            if cached_rgb is not None:
                self.preview._set_rgb_frame(cached_rgb, is_bgr=False)
            else:
                self._vid_cap.set(cv2.CAP_PROP_POS_FRAMES, target_f)
                ok, bgr = self._vid_cap.read()
                self._vid_decoded_f = target_f
                if ok and bgr is not None:
                    self.preview._set_rgb_frame(bgr, is_bgr=True)
                    if self.media_path and self.preview.raw_rgb is not None:
                        FrameProcessor._store_video_lru(self.media_path, target_f, self.preview.raw_rgb)
        c = self._vid_cur_sec
        self.lbl_vid_tc.setText(f"{int(c//60):02d}:{c%60:04.1f}")
        self._sync_live_blocking_at_rel_sec()
        if self._is_playing:
            self._sync_canvas_audio(True, force_seek=True)

    def _toggle_play(self):
        if getattr(self, "input_giant_text", None) is not None and self.input_giant_text.hasFocus():
            self.input_giant_text.insert(" ")
            return
        if self._is_playing:
            self._is_playing = False
            self._play_timer.stop()
            self._last_seek_frame = -1
            self.btn_play.setText("▶ Play")
            self._sync_canvas_audio(False)
            self._sync_live_blocking_at_rel_sec()
        else:
            is_img_mode = (
                self._source_mode == "file" and self.media_type == "image"
                and self._static_img_rgb is not None
            )
            if self._source_mode in ("text", "procedural", "anim_bin") or is_img_mode:
                self._vid_dur_sec = max(0.5, float(self.spin_dur.value()))
                self.slider_scrub.setEnabled(True)
                self._is_playing = True
                self.btn_play.setText("❚❚ Pause")
                self._anchor_play_clock(self._get_current_rel_canvas_sec())
                self._play_timer.start()
                self._sync_canvas_audio(True, force_seek=True)
                self._sync_live_blocking_at_rel_sec()
                return
            if not self.media_path or (self._vid_cap is None and not self._gif_frames):
                QMessageBox.information(self, "Pilih Media", "Pilih file MP4 / GIF / Gambar atau gunakan tab Text.")
                return
            self._is_playing = True
            self.btn_play.setText("❚❚ Pause")
            self._anchor_play_clock(self._get_current_rel_canvas_sec())
            self._play_timer.start()
            self._sync_canvas_audio(True, force_seek=True)
            self._sync_live_blocking_at_rel_sec()

    def _on_play_tick(self):
        if not self._is_playing:
            return
        self._in_play_tick = True
        try:
            elapsed = max(0.0, time.perf_counter() - getattr(self, "_play_wall_t0", time.perf_counter()))
            raw_rel = getattr(self, "_play_rel_t0", 0.0) + elapsed
            is_img_or_text = (self._source_mode in ("text", "procedural", "anim_bin")) or (
                self._source_mode == "file" and self.media_type == "image"
                and self._static_img_rgb is not None
            )
            if is_img_or_text:
                dur = max(0.2, float(self.spin_dur.value()))
                self._vid_dur_sec = dur
                wrapped = (raw_rel >= dur)
                self._anim_t = (raw_rel % dur) if wrapped else raw_rel
                if wrapped:
                    self._anchor_play_clock(self._anim_t)
                anim = self.combo_canvas_anim.currentData() or "none"
                if self._source_mode in ("text", "procedural", "anim_bin") or anim != "none":
                    self._render_animated_preview(self._anim_t)
                else:
                    self._vid_cur_sec = self._anim_t
                    self._update_tc_ui()
                self._sync_live_blocking_at_rel_sec(self._anim_t)
                self._sync_canvas_audio(True, force_seek=wrapped)
                return
            if self._vid_cap is not None and self._vid_dur_sec > 0.05:
                lo_s = max(0.0, float(getattr(self, "_trim_in_sec", 0.0) or 0.0))
                hi_s = float(getattr(self, "_trim_out_sec", 0.0) or 0.0)
                if hi_s <= lo_s + 0.05:
                    hi_s = self._vid_dur_sec
                span_v = max(0.1, hi_s - lo_s)
                wrapped_v = (raw_rel >= span_v)
                rel_now = (raw_rel % span_v) if wrapped_v else raw_rel
                if wrapped_v:
                    self._anchor_play_clock(rel_now)
                self._vid_cur_sec = lo_s + rel_now
                target_f = max(0, min(self._vid_total_frames - 1, int(round(self._vid_cur_sec * self._vid_fps))))

                if target_f != self._last_seek_frame or wrapped_v:
                    cached_rgb = FrameProcessor.peek_cached_video_frame(self.media_path, target_f) if self.media_path else None
                    if cached_rgb is not None:
                        self._last_seek_frame = target_f
                        self.preview._set_rgb_frame(cached_rgb, is_bgr=False)
                    else:
                        delta_f = target_f - self._vid_decoded_f
                        if not wrapped_v and delta_f <= 0:
                            ok, bgr = False, None
                        elif not wrapped_v and 1 <= delta_f <= 4:
                            for _ in range(delta_f - 1):
                                self._vid_cap.grab()
                            ok, bgr = self._vid_cap.read()
                            self._vid_decoded_f = target_f
                        else:
                            self._vid_cap.set(cv2.CAP_PROP_POS_FRAMES, target_f)
                            ok, bgr = self._vid_cap.read()
                            self._vid_decoded_f = target_f
                        if ok and bgr is not None:
                            self._last_seek_frame = target_f
                            self.preview._set_rgb_frame(bgr, is_bgr=True)
                            if self.media_path and self.preview.raw_rgb is not None:
                                FrameProcessor._store_video_lru(self.media_path, target_f, self.preview.raw_rgb)
                self._update_tc_ui()
                self._sync_live_blocking_at_rel_sec(rel_now)
                self._sync_canvas_audio(True, force_seek=wrapped_v)
            elif self._gif_frames:
                dur = max(0.2, float(self.spin_dur.value()))
                self._vid_dur_sec = dur
                wrapped_g = (raw_rel >= dur)
                self._vid_cur_sec = (raw_rel % dur) if wrapped_g else raw_rel
                if wrapped_g:
                    self._anchor_play_clock(self._vid_cur_sec)
                self._gif_idx = int(self._vid_cur_sec * 25.0) % len(self._gif_frames)
                self.preview._set_rgb_frame(self._gif_frames[self._gif_idx])
                self._update_tc_ui()
                self._sync_live_blocking_at_rel_sec(self._vid_cur_sec)
                self._sync_canvas_audio(True, force_seek=wrapped_g)
        finally:
            self._in_play_tick = False

    def _build_canvas_state_dict(self) -> Dict[str, Any]:
        base_xf = getattr(self, "_base_media_xform", {}) or {}
        has_mkfs = bool(getattr(self, "_media_keyframes", None))
        return {
            "source_mode": self._source_mode,
            "media_path": self.media_path or "",
            "giant_text": self.input_giant_text.text(),
            "canvas_anim": self.combo_canvas_anim.currentData() or "none",
            "giant_color": self.combo_giant_color.currentData() or "rainbow",
            "layout_mode": self.combo_layout.currentData() or "stage_blocking",
            "scale_x": int(base_xf.get("scale_x", self.slider_sx.value())) if has_mkfs else int(self.slider_sx.value()),
            "scale_y": int(base_xf.get("scale_y", self.slider_sy.value())) if has_mkfs else int(self.slider_sy.value()),
            "offset_x": int(base_xf.get("offset_x", self.slider_ox.value())) if has_mkfs else int(self.slider_ox.value()),
            "offset_y": int(base_xf.get("offset_y", self.slider_oy.value())) if has_mkfs else int(self.slider_oy.value()),
            "rotation": int(base_xf.get("rotation", self.slider_rot.value())) if has_mkfs else int(self.slider_rot.value()),
            "media_keyframes": [
                {
                    "id": str(mk.get("id", f"mk_{i}")),
                    "rel_t": round(float(mk.get("rel_t", 0.0)), 3),
                    "scale_x": int(mk.get("scale_x", 100)),
                    "scale_y": int(mk.get("scale_y", 100)),
                    "offset_x": int(mk.get("offset_x", 0)),
                    "offset_y": int(mk.get("offset_y", 0)),
                    "rotation": int(mk.get("rotation", 0)),
                }
                for i, mk in enumerate(getattr(self, "_media_keyframes", []) or [])
            ],
            "media_interp_mode": str(getattr(self, "_media_interp_mode", "smooth") or "smooth"),
            "canvas_markings": [round(float(m), 3) for m in (getattr(self, "_canvas_markings", []) or [])],
            "bg_peek": int(self.slider_peek.value()),
            "mirror_h": bool(self.chk_mirror.isChecked()),
            "canvas_magnet": bool(getattr(self, "chk_canvas_magnet", None) is None or self.chk_canvas_magnet.isChecked()),
            "live_blocking_sync": bool(getattr(self, "chk_live_blocking_sync", None) and self.chk_live_blocking_sync.isChecked()),
            "radius": 100,
            "duration": float(self.spin_dur.value()),
            "trim_in_sec": float(getattr(self, "_trim_in_sec", 0.0) or 0.0),
            "trim_out_sec": float(getattr(self, "_trim_out_sec", 0.0) or 0.0),
            "kf_custom_deltas": {k: [[float(dx), float(dy)] for (dx, dy) in v] for k, v in getattr(self, "_kf_custom_deltas", {}).items()},
            "norm_positions": [[float(x), float(y)] for (x, y) in self.preview.norm_positions],
            "active_devices": [cb.isChecked() for cb in self.dev_checkboxes],
            "preview_w": int(max(320, self.preview.width())),
            "preview_h": int(max(200, self.preview.height())),
        }

    def _save_canvas_state(self):
        """Persist Canvas Studio settings to project & QSettings."""
        try:
            import json
            from PySide6.QtCore import QSettings
            state = self._build_canvas_state_dict()
            if hasattr(self.project, "canvas_last_state"):
                self.project.canvas_last_state = dict(state)
            QSettings("Mixtrix", "Composer").setValue("canvas_pro/last_state", json.dumps(state))
        except Exception:
            pass

    def _restore_canvas_state(self):
        """
        Smart Playhead-Aware Restore:
        1. If a [CANVAS] clip exists at the current blue playhead (self.start_time), loads THAT clip's exact
           saved canvas_meta so the user can directly revise it without re-picking media!
        2. Otherwise falls back to project.canvas_last_state / QSettings.
        """
        try:
            import json
            from PySide6.QtCore import QSettings

            state: Dict[str, Any] = {}
            self._edit_origin_start: Optional[float] = None
            self._edit_group_id: Optional[str] = None
            self._initial_preview_sec: float = 0.0
            self._edit_orig_title: Optional[str] = None
            self._edit_orig_path: Optional[str] = None

            # 1. Check [CANVAS] clip under current blue playhead first!
            active_at_ph = []
            for idx_t, trk in enumerate(self.project.tracks or []):
                found_here = False
                for c in (trk.clips or []):
                    if str(getattr(c, "title", "")).startswith("[CANVAS]") and (c.start_time - 0.01 <= self.start_time < c.end_time - 0.01):
                        found_here = True
                        if not state:
                            rel_at_ph = max(0.0, (self.start_time - float(c.start_time)) + float(getattr(c, "offset_time", 0.0) or 0.0))
                            self._initial_preview_sec = rel_at_ph
                            self._edit_orig_title = str(getattr(c, "title", ""))
                            self._edit_orig_path = str(getattr(c, "asset_path", "") or "")
                            if isinstance(getattr(c, "canvas_meta", None), dict) and c.canvas_meta:
                                state = dict(c.canvas_meta)
                                self._edit_group_id = state.get("canvas_group_id")
                                # Always compute live timeline origin & span from actual group clips on timeline
                                # (so if user moved/trimmed [CANVAS] clips on timeline, keyframes still match Preview 3D 1:1!)
                                grp_clips = [
                                    gc
                                    for tr_g in (self.project.tracks or [])
                                    for gc in (tr_g.clips or [])
                                    if str(getattr(gc, "title", "")).startswith("[CANVAS]")
                                    and isinstance(getattr(gc, "canvas_meta", None), dict)
                                    and self._edit_group_id
                                    and gc.canvas_meta.get("canvas_group_id") == self._edit_group_id
                                ]
                                if grp_clips:
                                    first_g = min(grp_clips, key=lambda gc: float(gc.start_time))
                                    self._edit_origin_start = max(0.0, float(first_g.start_time))
                                    live_end = max(float(gc.end_time) for gc in grp_clips)
                                    live_dur = max(0.2, round(live_end - self._edit_origin_start, 2))
                                    live_t_in = max(0.0, float(getattr(first_g, "offset_time", state.get("trim_in_sec", 0.0)) or 0.0))
                                    state["duration"] = live_dur
                                    state["trim_in_sec"] = round(live_t_in, 2)
                                    state["trim_out_sec"] = round(live_t_in + live_dur, 2)
                                    self._initial_preview_sec = live_t_in + max(0.0, self.start_time - self._edit_origin_start)
                                else:
                                    self._edit_origin_start = float(
                                        state.get("canvas_group_start", max(0.0, float(c.start_time) - float(getattr(c, "offset_time", 0.0) or 0.0)))
                                    )
                            else:
                                # Reconstruct full contiguous [CANVAS] chain when editing legacy split segments without canvas_meta!
                                same_segs = sorted(
                                    [
                                        sc for sc in (trk.clips or [])
                                        if str(getattr(sc, "title", "")) == self._edit_orig_title
                                        and str(getattr(sc, "asset_path", "") or "") == self._edit_orig_path
                                    ],
                                    key=lambda sc: float(sc.start_time),
                                )
                                chain = [c]
                                if same_segs:
                                    idx_c = next((k for k, sc in enumerate(same_segs) if sc is c), -1)
                                    if idx_c >= 0:
                                        lo_k, hi_k = idx_c, idx_c
                                        while lo_k > 0 and same_segs[lo_k - 1].end_time >= same_segs[lo_k].start_time - 0.55:
                                            lo_k -= 1
                                        while hi_k + 1 < len(same_segs) and same_segs[hi_k + 1].start_time <= same_segs[hi_k].end_time + 0.55:
                                            hi_k += 1
                                        chain = same_segs[lo_k : hi_k + 1]
                                first_seg, last_seg = chain[0], chain[-1]
                                self._edit_origin_start = max(0.0, float(first_seg.start_time))
                                leg_trim_in = max(0.0, float(getattr(first_seg, "offset_time", 0.0) or 0.0))
                                leg_full_dur = max(0.2, float(last_seg.end_time) - float(first_seg.start_time))
                                state = {
                                    "source_mode": "file",
                                    "media_path": getattr(c, "asset_path", "") or "",
                                    "mirror_h": bool(getattr(c, "canvas_mirror", False)),
                                    "rotation": int(round(float(getattr(c, "canvas_rotation", 0.0) or 0.0))),
                                    "duration": round(leg_full_dur, 2),
                                    "trim_in_sec": round(leg_trim_in, 2),
                                    "trim_out_sec": round(leg_trim_in + leg_full_dur, 2),
                                }
                active_at_ph.append(found_here)

            if self._edit_origin_start is not None and hasattr(self, "chk_replace_canvas"):
                from ..core.i18n import tr as _tr
                self.chk_replace_canvas.setText(
                    _tr(f"Timpa Klip Aktif (dari {self._edit_origin_start:.2f}s)", f"Overwrite Current Clip (from {self._edit_origin_start:.2f}s)")
                )

            if state and any(active_at_ph) and len(active_at_ph) == len(self.dev_checkboxes):
                state.setdefault("active_devices", active_at_ph)

            from_global_qsettings = False
            if not state:
                state = dict(getattr(self.project, "canvas_last_state", None) or {})
            if not state:
                raw = QSettings("Mixtrix", "Composer").value("canvas_pro/last_state", "")
                if raw:
                    state = json.loads(str(raw))
                    from_global_qsettings = True
            if not isinstance(state, dict) or not state:
                return

            if "live_blocking_sync" in state and hasattr(self, "chk_live_blocking_sync"):
                self.chk_live_blocking_sync.setChecked(bool(state["live_blocking_sync"]))
            saved_devs = None if from_global_qsettings else state.get("active_devices")
            if isinstance(saved_devs, list) and len(saved_devs) == len(self.dev_checkboxes):
                for cb, flag in zip(self.dev_checkboxes, saved_devs):
                    cb.blockSignals(True)
                    cb.setChecked(bool(flag))
                    cb.blockSignals(False)
                self._on_active_devices_changed()

            mode = state.get("layout_mode", "stage_blocking")
            idx_m = self.combo_layout.findData(mode)
            if idx_m >= 0:
                self.combo_layout.blockSignals(True)
                self.combo_layout.setCurrentIndex(idx_m)
                self.combo_layout.blockSignals(False)
                self._on_blocking_changed()

            self._applying_interpolated_media = True
            try:
                if "scale_x" in state:
                    self.slider_sx.setValue(int(state["scale_x"]))
                if "scale_y" in state:
                    self.slider_sy.setValue(int(state["scale_y"]))
                if "offset_x" in state:
                    self.slider_ox.setValue(int(state["offset_x"]))
                if "offset_y" in state:
                    self.slider_oy.setValue(int(state["offset_y"]))
                if "rotation" in state:
                    self.slider_rot.setValue(int(state["rotation"]))
            finally:
                self._applying_interpolated_media = False
            self._base_media_xform = {
                "scale_x": int(self.slider_sx.value()),
                "scale_y": int(self.slider_sy.value()),
                "offset_x": int(self.slider_ox.value()),
                "offset_y": int(self.slider_oy.value()),
                "rotation": int(self.slider_rot.value()),
            }
            if "bg_peek" in state:
                self.slider_peek.setValue(int(state["bg_peek"]))
            if "mirror_h" in state:
                self.chk_mirror.setChecked(bool(state["mirror_h"]))
            if "canvas_magnet" in state and hasattr(self, "chk_canvas_magnet"):
                self.chk_canvas_magnet.setChecked(bool(state["canvas_magnet"]))
            self.preview.radius_mult = 1.0
            if "duration" in state and float(state["duration"]) >= 0.5:
                self.spin_dur.setValue(min(300.0, float(state["duration"])))
            if "giant_text" in state:
                self.input_giant_text.setText(str(state["giant_text"]))
            anim_saved = state.get("canvas_anim") or state.get("giant_anim")
            if anim_saved:
                ia = self.combo_canvas_anim.findData(anim_saved)
                if ia >= 0:
                    self.combo_canvas_anim.setCurrentIndex(ia)
            if "giant_color" in state:
                ic = self.combo_giant_color.findData(state["giant_color"])
                if ic >= 0:
                    self.combo_giant_color.setCurrentIndex(ic)

            is_editing_existing = (self._edit_origin_start is not None)
            if is_editing_existing:
                saved_mkfs = state.get("media_keyframes")
                if isinstance(saved_mkfs, list):
                    self._media_keyframes = [dict(k) for k in saved_mkfs if isinstance(k, dict)]
                self._media_interp_mode = "smooth"
                saved_marks = state.get("canvas_markings")
                if isinstance(saved_marks, list):
                    self._canvas_markings = [round(float(x), 3) for x in saved_marks]
            saved_kf_deltas = state.get("kf_custom_deltas") if is_editing_existing else None
            if isinstance(saved_kf_deltas, dict):
                self._kf_custom_deltas = {
                    str(k): [(float(p[0]), float(p[1])) for p in v]
                    for k, v in saved_kf_deltas.items()
                    if isinstance(v, list)
                }
            saved_pos = state.get("norm_positions")
            if mode == "stage_blocking":
                # Always live-refresh active 3D Stage Blocking at the blue playhead (never use stale saved positions!)
                self._restored_custom_pos = False
                self._on_blocking_changed()
            elif isinstance(saved_pos, list) and len(saved_pos) == len(self.preview.norm_positions):
                self.preview.norm_positions = [(float(p[0]), float(p[1])) for p in saved_pos]
                self._restored_custom_pos = True
                self.preview.update()

            smode = str(state.get("source_mode", "file") or "file")
            mp = str(state.get("media_path", "") or "")
            init_sec = float(getattr(self, "_initial_preview_sec", 0.0) or 0.0)
            if smode == "text":
                self._set_source_mode("text")
                self._is_playing = False
                self._play_timer.stop()
                self.btn_play.setText("▶ Play")
                self._anim_t = init_sec % max(0.1, self._vid_dur_sec) if self._vid_dur_sec > 0.1 else 0.0
                self._render_animated_preview(self._anim_t)
                self._rebuild_blocking_keyframes_and_bounds()
                self._sync_live_blocking_at_rel_sec(self._anim_t)
            elif mp and os.path.exists(mp):
                # Open PAUSED: when opening at a NEW spot (not editing an existing [CANVAS] clip),
                # sync spin_dur & Pink trim to the video's true duration immediately so ALL real keyframes appear right away!
                self._load_media_path(mp, auto_play=False, set_default_dur=(not is_editing_existing))
                d_v = max(0.1, float(self._vid_dur_sec or 0.0))
                if is_editing_existing and self.media_type == "video":
                    t_in = max(0.0, min(d_v - 0.1, float(state.get("trim_in_sec", 0.0) or 0.0)))
                    t_out = float(state.get("trim_out_sec", 0.0) or 0.0)
                    saved_dur = float(state.get("duration", 0.0) or 0.0)
                    if t_out <= t_in + 0.05 or t_out > d_v:
                        t_out = min(d_v, t_in + saved_dur) if saved_dur >= 0.2 else d_v
                    self._trim_in_sec = round(t_in, 2)
                    self._trim_out_sec = round(max(t_in + 0.2, t_out), 2)
                    # Guarantee spin_dur matches (trim_out - trim_in) 1:1 on open without needing to nudge Pink!
                    self.spin_dur.blockSignals(True)
                    self.spin_dur.setValue(min(300.0, round(self._trim_out_sec - self._trim_in_sec, 2)))
                    self.spin_dur.blockSignals(False)
                    self.slider_scrub.setTrimRange(
                        int(round((self._trim_in_sec / d_v) * 1000.0)),
                        int(round((self._trim_out_sec / d_v) * 1000.0)),
                    )
                elif self.media_type == "video":
                    self._trim_in_sec = 0.0
                    self._trim_out_sec = round(d_v, 2)
                    self.spin_dur.blockSignals(True)
                    self.spin_dur.setValue(min(300.0, round(d_v, 2)))
                    self.spin_dur.blockSignals(False)
                    self.slider_scrub.setTrimRange(0, 1000)
                self._rebuild_blocking_keyframes_and_bounds()
                self._seek_preview_to_sec(init_sec if init_sec >= self._trim_in_sec else self._trim_in_sec)
                self._update_tc_ui()
                self._sync_live_blocking_at_rel_sec()
        except Exception:
            pass

    def _seek_preview_to_sec(self, sec: float):
        """Seeks the Canvas preview (Video, GIF, or Animated Image/Text) to an exact timestamp in PAUSED state."""
        dur = max(0.05, float(self._vid_dur_sec or 0.0))
        target_s = max(0.0, float(sec))
        if dur > 0.05 and target_s > dur:
            target_s = target_s % dur
        val = int(round((target_s / max(0.05, dur)) * 1000.0)) if dur > 0.05 else 0
        val = max(0, min(1000, val))
        self.slider_scrub.blockSignals(True)
        self.slider_scrub.setValue(val)
        self.slider_scrub.blockSignals(False)
        self._last_seek_frame = -1
        self._on_scrub_moved(val)
        self._flush_scrub_seek()

    def _pick_file(self):
        from ..core.path_utils import get_last_dialog_dir, remember_dialog_dir
        start_dir = os.path.dirname(self.media_path) if (self.media_path and os.path.exists(self.media_path)) else get_last_dialog_dir("media")
        p, _ = QFileDialog.getOpenFileName(
            self, "Pilih Video / GIF / Gambar untuk Canvas Mapping", start_dir,
            "Media (*.mp4 *.mov *.avi *.gif *.png *.jpg *.jpeg *.webp)"
        )
        if not p:
            return
        remember_dialog_dir(p, "media")
        self._load_media_path(p, auto_play=True, set_default_dur=(self._edit_origin_start is None))

    def _load_media_path(self, p: str, auto_play: bool = True, set_default_dur: bool = True):
        if not p or not os.path.exists(p):
            return
        if self._source_mode != "file":
            self._source_mode = "file"
            self.btn_mode_file.setChecked(True)
            self.btn_mode_text.setChecked(False)
            self.btn_pick.setVisible(True)
        self._release_media()
        self.media_path = p
        ext = os.path.splitext(p)[1].lower()
        self.media_type = "video" if ext in (".mp4", ".mov", ".avi") else ("animation" if ext == ".gif" else "image")
        self.btn_pick.setText(os.path.basename(p))

        try:
            if self.media_type == "video":
                cap = cv2.VideoCapture(p)
                fps_v = float(cap.get(cv2.CAP_PROP_FPS) or 25.0)
                cnt_v = int(cap.get(cv2.CAP_PROP_FRAME_COUNT) or 0)
                if fps_v < 1.0 or fps_v > 120.0:
                    fps_v = 25.0
                self._vid_fps = fps_v
                self._vid_total_frames = max(1, cnt_v)
                self._vid_dur_sec = max(0.1, cnt_v / fps_v) if cnt_v > 0 else 10.0
                if set_default_dur:
                    self.spin_dur.blockSignals(True)
                    self.spin_dur.setValue(min(300.0, round(self._vid_dur_sec, 2)))
                    self.spin_dur.blockSignals(False)
                cached0 = FrameProcessor.peek_cached_video_frame(p, 0)
                if cached0 is not None:
                    self._vid_decoded_f = -1
                    self.preview._set_rgb_frame(cached0, is_bgr=False)
                else:
                    ok, bgr = cap.read()
                    self._vid_decoded_f = 0
                    if ok and bgr is not None:
                        self.preview._set_rgb_frame(bgr, is_bgr=True)
                        if self.preview.raw_rgb is not None:
                            FrameProcessor._store_video_lru(p, 0, self.preview.raw_rgb)
                FrameProcessor._video_meta[p] = {"fps": fps_v, "frames": self._vid_total_frames}
                FrameProcessor.prewarm_video_cache(p, max_frames=300, start_sec=0.0)
                self._vid_cap = cap
                self._trim_in_sec = 0.0
                if set_default_dur:
                    self._trim_out_sec = self._vid_dur_sec
                    self.slider_scrub.setTrimRange(0, 1000)
                else:
                    keep_dur = max(0.5, float(self.spin_dur.value()))
                    self._trim_out_sec = round(min(self._vid_dur_sec, keep_dur), 2)
                    ov_trim = max(5, min(1000, int(round((self._trim_out_sec / max(0.1, self._vid_dur_sec)) * 1000.0))))
                    self.slider_scrub.setTrimRange(0, ov_trim)
                self.slider_scrub.setEnabled(True)
                self._rebuild_blocking_keyframes_and_bounds()
                self._refresh_audio_waveform_and_pill()
                self._sync_live_blocking_at_rel_sec(0.0)
                self._update_tc_ui()
                if auto_play:
                    self._is_playing = True
                    self.btn_play.setText("❚❚ Pause")
                    self._play_timer.start()
                    self._sync_canvas_audio(True, force_seek=True)
                    self._sync_live_blocking_at_rel_sec(0.0)
            elif self.media_type == "animation" and ext == ".gif":
                from PIL import Image, ImageSequence
                im = Image.open(p)
                gif_ms_total = 0.0
                for fr in ImageSequence.Iterator(im):
                    fr_ms = float(fr.info.get("duration", 40) or 40)
                    if fr_ms < 10.0:
                        fr_ms = 40.0
                    gif_ms_total += fr_ms
                    self._gif_frames.append(np.array(fr.convert("RGB"), dtype=np.uint8))
                    if len(self._gif_frames) >= 150:
                        break
                if self._gif_frames:
                    gif_native_dur = max(0.5, round(gif_ms_total / 1000.0, 2))
                    if set_default_dur:
                        self.spin_dur.blockSignals(True)
                        self.spin_dur.setValue(min(300.0, gif_native_dur))
                        self.spin_dur.blockSignals(False)
                    self._vid_dur_sec = max(0.5, float(self.spin_dur.value()))
                    self._trim_in_sec = 0.0
                    self._trim_out_sec = self._vid_dur_sec
                    self.preview._set_rgb_frame(self._gif_frames[0])
                    self.slider_scrub.setTrimRange(0, 1000)
                    self.slider_scrub.setEnabled(True)
                    self._rebuild_blocking_keyframes_and_bounds()
                    self._refresh_audio_waveform_and_pill()
                    self._sync_live_blocking_at_rel_sec(0.0)
                    self._update_tc_ui()
                    if auto_play:
                        self._is_playing = True
                        self.btn_play.setText("❚❚ Pause")
                        self._play_timer.start()
                        self._sync_canvas_audio(True, force_seek=True)
                        self._sync_live_blocking_at_rel_sec(0.0)
            else:
                bgr = cv2.imread(p, cv2.IMREAD_COLOR)
                if bgr is not None:
                    rgb_im = cv2.cvtColor(bgr, cv2.COLOR_BGR2RGB)
                    h_i, w_i = rgb_im.shape[:2]
                    if max(h_i, w_i) > 384:
                        sc = 384.0 / float(max(h_i, w_i))
                        rgb_im = cv2.resize(rgb_im, (max(16, (int(w_i * sc) // 2) * 2), max(16, (int(h_i * sc) // 2) * 2)), interpolation=cv2.INTER_AREA)
                    self._static_img_rgb = np.ascontiguousarray(rgb_im, dtype=np.uint8)
                    self._vid_dur_sec = max(0.5, float(self.spin_dur.value()))
                    self._trim_in_sec = 0.0
                    self._trim_out_sec = self._vid_dur_sec
                    self._anim_t = 0.0
                    self.slider_scrub.setTrimRange(0, 1000)
                    self.slider_scrub.setEnabled(True)
                    self._update_anim_row_visibility()
                    self._on_anim_settings_changed()
            if self.media_type != "image":
                self._static_img_rgb = None
                self._update_anim_row_visibility()
        except Exception as e:
            print("Canvas preview load warning:", e)

    def _revert_unapplied_blocking_edits(self):
        if getattr(self, "_blocking_edited_in_canvas", False) and not getattr(self, "_applied_ok", False):
            from ..core.blocking import BlockingFormationClip
            self.project.blocking_formations = [
                BlockingFormationClip.from_dict(d) for d in getattr(self, "_orig_blocking_snapshot", [])
            ]
            self._blocking_edited_in_canvas = False

    def closeEvent(self, event):
        self._revert_unapplied_blocking_edits()
        if self.media_path:
            self._save_canvas_state()
        self._release_media()
        self._shutdown_canvas_audio()
        super().closeEvent(event)

    def reject(self):
        self._revert_unapplied_blocking_edits()
        if self.media_path:
            self._save_canvas_state()
        self._release_media()
        self._shutdown_canvas_audio()
        super().reject()

    def _apply(self):
        self._save_canvas_state()
        self._release_media()
        self._shutdown_canvas_audio()
        if not is_owner_pro_enabled():
            self.reject()
            return

        anim_sel = self.combo_canvas_anim.currentData() or "none"
        if self._source_mode == "text":
            apply_path = self._export_animated_canvas_mp4()
            apply_type = "video"
            title = f"[CANVAS] Text: {(self.input_giant_text.text() or 'MixTrix').strip()[:18]}"
        elif self._source_mode == "procedural":
            apply_path = self._proc_asset_path
            apply_type = self._proc_asset_type
            title = f"[CANVAS] {os.path.basename(self._proc_asset_path or 'FX')}"
        elif self._source_mode == "anim_bin":
            apply_path = self.media_path
            apply_type = "animation"
            title = f"[CANVAS] {os.path.basename(self.media_path)}"
        else:
            if not self.media_path or not os.path.exists(self.media_path):
                QMessageBox.warning(self, "Pilih Media", "Pilih file video/gambar terlebih dahulu.")
                return
            if self.media_type == "image" and self._static_img_rgb is not None and anim_sel != "none":
                apply_path = self._export_animated_canvas_mp4()
                apply_type = "video"
                title = f"[CANVAS] {os.path.basename(self.media_path)}"
            else:
                apply_path = self.media_path
                apply_type = self.media_type
                title = f"[CANVAS] {os.path.basename(self.media_path)}"

        tracks = self.project.tracks
        if not tracks:
            QMessageBox.warning(self, "Belum Ada Device", "Tambahkan minimal 2 device di timeline.")
            return

        active_flags = [cb.isChecked() for cb in self.dev_checkboxes] if getattr(self, "dev_checkboxes", None) else [True] * len(tracks)
        if not any(active_flags):
            QMessageBox.warning(self, "Pilih Device", "Centang minimal 1 device untuk menerapkan Canvas Mapping.")
            return

        # Capture BEFORE-Canvas blocking snapshot inside push_undo_state() so 1x Ctrl+Z cleanly undoes BOTH Canvas clips & Blocking moves!
        if getattr(self, "_blocking_edited_in_canvas", False):
            from ..core.blocking import BlockingFormationClip
            edited_blk_dicts = [f.to_dict() for f in getattr(self.project, "blocking_formations", [])]
            self.project.blocking_formations = [
                BlockingFormationClip.from_dict(d) for d in getattr(self, "_orig_blocking_snapshot", [])
            ]
            self.project.push_undo_state()
            self.project.blocking_formations = [BlockingFormationClip.from_dict(d) for d in edited_blk_dicts]
        else:
            self.project.push_undo_state()
        self._applied_ok = True
        dur = float(self.spin_dur.value())
        # Always overwrite automatically when editing an existing [CANVAS] clip at the blue playhead!
        replace_at_playhead = (getattr(self, "_edit_origin_start", None) is not None)
        live_sync_blocking = bool(getattr(self, "chk_live_blocking_sync", None) and self.chk_live_blocking_sync.isChecked())
        c_mir = bool(self.chk_mirror.isChecked())
        c_rot = float(self.slider_rot.value())

        # Overwrite uses the ORIGINAL start time where the clip was generated (NOT the current blue playhead)!
        import uuid
        edit_origin = getattr(self, "_edit_origin_start", None)
        edit_gid = getattr(self, "_edit_group_id", None)
        t_start = float(edit_origin) if (replace_at_playhead and edit_origin is not None) else float(self.start_time)
        t_end = t_start + dur

        new_gid = str(uuid.uuid4())[:10]
        saved_meta = self._build_canvas_state_dict()
        saved_meta["canvas_group_id"] = new_gid
        saved_meta["canvas_group_start"] = t_start
        saved_meta["canvas_engine_ver"] = 357
        sx0_f, sy0_f, ox0_f, oy0_f, rot0_d = eval_canvas_media_transform_at(saved_meta, 0.0)
        c_rot = float(rot0_d)

        # Create 1 clean continuous [CANVAS] clip per track (real-time continuous crop tracking in FrameProcessor -> 0 overlap lag & 100% 1:1 with 3D Stage!)
        is_stage_blk_mode = ((self.combo_layout.currentData() or "stage_blocking") == "stage_blocking")
        use_live_blocking = (live_sync_blocking or is_stage_blk_mode) and bool(getattr(self.project, "blocking_formations", None))
        prev_m_state = (self.preview.scale_x, self.preview.scale_y, self.preview.offset_x, self.preview.offset_y, self.preview.rotation_deg)
        self.preview.scale_x, self.preview.scale_y = sx0_f, sy0_f
        self.preview.offset_x, self.preview.offset_y = ox0_f, oy0_f
        self.preview.rotation_deg = rot0_d
        if use_live_blocking:
            self._rebuild_blocking_keyframes_and_bounds()
            orig_pos = list(self.preview.norm_positions)
            orig_rad = self.preview.base_norm_radius
            self.preview.norm_positions = self._sample_canvas_blocking_positions(t_start)
            initial_crops = self.preview.get_crops()
            self.preview.norm_positions = orig_pos
            self.preview.base_norm_radius = orig_rad
        else:
            initial_crops = self.preview.get_crops()
        (self.preview.scale_x, self.preview.scale_y, self.preview.offset_x, self.preview.offset_y, self.preview.rotation_deg) = prev_m_state

        # When Overwrite Current Clip is ON, clean matching [CANVAS] segments ONLY on CHECKED tracks
        # (Unchecked devices/groups are left untouched so their existing clips stay intact!)
        if replace_at_playhead:
            orig_title = getattr(self, "_edit_orig_title", None)
            orig_path = getattr(self, "_edit_orig_path", None)
            for idx_trk, trk in enumerate(tracks):
                if idx_trk < len(active_flags) and not active_flags[idx_trk]:
                    continue
                kept = []
                for c in trk.clips:
                    is_canvas = str(getattr(c, "title", "")).startswith("[CANVAS]")
                    if not is_canvas:
                        kept.append(c)
                        continue
                    c_meta = getattr(c, "canvas_meta", None) or {}
                    same_group = bool(edit_gid and c_meta.get("canvas_group_id") == edit_gid)
                    touches_ph = (c.start_time - 0.01 <= self.start_time < c.end_time - 0.01)
                    same_legacy_gen = (
                        not edit_gid and orig_title and str(c.title) == orig_title
                        and str(getattr(c, "asset_path", "") or "") == str(orig_path or "")
                        and (c.end_time > t_start + 0.01 and c.start_time < t_end - 0.01)
                    )
                    if same_group or touches_ph or same_legacy_gen:
                        continue
                    kept.append(c)
                trk.clips = kept

        base_trim_in = max(0.0, float(getattr(self, "_trim_in_sec", 0.0) or 0.0)) if apply_type in ("video", "animation") else 0.0
        for idx, trk in enumerate(tracks):
            trk.project = self.project
            if idx < len(active_flags) and not active_flags[idx]:
                continue
            crop = initial_crops[idx] if idx < len(initial_crops) else [0.0, 0.0, 1.0, 1.0]
            clip = TimelineClipModel(
                title=title,
                asset_type=apply_type,
                asset_path=apply_path,
                start_time=t_start,
                duration=dur,
            )
            clip.offset_time = round(base_trim_in, 4)
            clip.canvas_crop = crop
            clip.canvas_mirror = c_mir
            clip.canvas_rotation = c_rot
            clip.canvas_meta = dict(saved_meta)
            trk.add_clip(clip)
            trk.resolve_clip_overlaps(clip)

        # Immediately prewarm video frames into RAM starting right at trim-in so 3D playback is instant 0ms!
        if apply_type == "video" and apply_path and os.path.exists(apply_path):
            try:
                FrameProcessor.prewarm_video_cache(apply_path, max_frames=450, start_sec=base_trim_in)
            except Exception:
                pass

        self.project.sync_end_range_after_edit()
        self.project.is_modified = True
        self._save_canvas_state()
        self.accept()


_DYN_CANVAS_BOUNDS_CACHE: Dict[Any, Tuple[float, float, float, float, float, float, float, float]] = {}
_DYN_CANVAS_POS_CACHE: Tuple[Any, Dict[str, Tuple[float, float, float, float]]] = (None, {})
_DYN_FORM_SIG_CACHE: Tuple[Any, tuple, list] = (None, (), [])


def _eval_base_media_xform_at(meta: Dict[str, Any], rel_t: float) -> Tuple[float, float, float, float, float]:
    sx_def = float(meta.get("scale_x", 100)) / 100.0
    sy_def = float(meta.get("scale_y", 100)) / 100.0
    ox_def = float(meta.get("offset_x", 0)) / 100.0
    oy_def = float(meta.get("offset_y", 0)) / 100.0
    rot_def = float(meta.get("rotation", 0))
    raw_kfs = meta.get("media_keyframes")
    if not isinstance(raw_kfs, list) or not raw_kfs:
        return sx_def, sy_def, ox_def, oy_def, rot_def

    kfs = sorted(raw_kfs, key=lambda k: float(k.get("rel_t", 0.0)))
    t = max(0.0, float(rel_t))

    def _unpack(kd: Dict[str, Any]) -> Tuple[float, float, float, float, float]:
        return (
            float(kd.get("scale_x", 100)) / 100.0,
            float(kd.get("scale_y", 100)) / 100.0,
            float(kd.get("offset_x", 0)) / 100.0,
            float(kd.get("offset_y", 0)) / 100.0,
            float(kd.get("rotation", 0)),
        )

    if len(kfs) == 1 or t <= float(kfs[0].get("rel_t", 0.0)):
        return _unpack(kfs[0])
    if t >= float(kfs[-1].get("rel_t", 0.0)):
        return _unpack(kfs[-1])

    interp_mode = str(meta.get("media_interp_mode", "smooth") or "smooth")
    for idx in range(1, len(kfs)):
        k0, k1 = kfs[idx - 1], kfs[idx]
        t0, t1 = float(k0.get("rel_t", 0.0)), float(k1.get("rel_t", 0.0))
        if t < t1:
            if interp_mode == "hold" or t1 <= t0 + 1e-4:
                return _unpack(k0)
            u = max(0.0, min(1.0, (t - t0) / (t1 - t0)))
            s = u * u * (3.0 - 2.0 * u)
            a = _unpack(k0)
            b = _unpack(k1)
            return (
                a[0] + (b[0] - a[0]) * s,
                a[1] + (b[1] - a[1]) * s,
                a[2] + (b[2] - a[2]) * s,
                a[3] + (b[3] - a[3]) * s,
                a[4] + (b[4] - a[4]) * s,
            )
    return _unpack(kfs[-1])


def eval_canvas_media_transform_at(meta: Dict[str, Any], rel_t: float) -> Tuple[float, float, float, float, float]:
    """
    Evaluates `(scale_x_frac, scale_y_frac, offset_x_frac, offset_y_frac, rotation_deg)` at `rel_t`
    from `meta["media_keyframes"]` (`smooth` or `hold`) plus continuous user-adjustable Pulse Zoom.
    """
    sx, sy, ox, oy, rot = _eval_base_media_xform_at(meta, rel_t)
    pulse_on = bool(meta.get("pulse_enabled", False)) or str(meta.get("wow_preset", "") or "").lower() == "beat_pulse"
    if pulse_on:
        pulse_hz = max(0.2, min(8.0, float(meta.get("pulse_hz", 2.0) or 2.0)))
        base_shift = max(0.0, float(meta.get("canvas_group_start", 0.0)) - float(meta.get("media_origin_start", meta.get("canvas_group_start", 0.0))))
        phase = ((max(0.0, float(rel_t)) + base_shift) * pulse_hz) % 1.0
        punch = math.exp(-phase * 5.2) * 0.34
        sx *= (1.0 + punch)
        sy *= (1.0 + punch)
    return sx, sy, ox, oy, rot


def compute_canvas_group_bounds(
    project,
    gid: str,
    t_origin: float,
    t_end: float,
    cw_eff: float = 604.0,
    ch_eff: float = 324.0,
    target_group: Optional[str] = None,
    target_units: Optional[List[str]] = None,
) -> Tuple[float, float, float, float]:
    """Returns `(ppm, base_norm_radius, floor_line_ny, floor_norm_y)` across matching group tracks & ALL blocking formations."""
    from ..core.blocking import StageBlockingEngine
    from ..core.device_config import DeviceType
    all_tracks = getattr(project, "tracks", None) or []
    tg = str(target_group or "").lower()
    if target_units:
        tu_set = set(target_units)
        tracks = [t for t in all_tracks if t.id in tu_set]
    elif tg == "costume":
        tracks = [t for t in all_tracks if t.device_type == DeviceType.COSTUME]
    elif tg == "umbrella":
        tracks = [t for t in all_tracks if t.device_type in (DeviceType.UMBRELLA, DeviceType.UMBRELLA_V1)]
    elif tg == "all":
        tracks = [t for t in all_tracks if t.device_type in (DeviceType.UMBRELLA, DeviceType.UMBRELLA_V1, DeviceType.COSTUME)]
    else:
        tracks = list(all_tracks)
    if not tracks:
        tracks = list(all_tracks)
    tids = [t.id for t in tracks]
    raw_forms = getattr(project, "blocking_formations", None) or []
    formations = sorted(raw_forms, key=lambda f: f.start_time)
    R_PHYS = CANVAS_R_PHYS
    floor_line_ny = CANVAS_FLOOR_LINE_NY
    cx_m = 0.0
    sample_ts = {0.0}
    for fm in formations:
        sample_ts.add(max(0.0, float(fm.start_time)))
        sample_ts.add(max(0.0, float(fm.end_time)))
    all_x, all_y, all_z = [], [], []
    if tids:
        for st_t in sorted(sample_ts):
            pm_s = StageBlockingEngine.sample_positions_at(formations, tids, st_t)
            for i, tid in enumerate(tids):
                xyz = pm_s.get(tid, (float(i) * 1.6, 0.0, 1.8, math.pi * 0.5))
                all_x.append(xyz[0])
                all_y.append(xyz[1])
                all_z.append(xyz[2])
    all_v = [CanvasMappingDialog._eval_stage_v_coord(all_y[k], all_z[k]) for k in range(len(all_x))]
    has_cost = any(t.device_type == DeviceType.COSTUME for t in tracks)
    use_cost_pad = (tg == "costume") or (tg == "all" and has_cost)
    top_pad = R_PHYS * COSTUME_MAPPER_HH_MULT if use_cost_pad else R_PHYS
    hw_pad = R_PHYS * COSTUME_MAPPER_HW_MULT if use_cost_pad else R_PHYS
    max_dx = max([abs(x - cx_m) for x in all_x] or [0.0])
    max_top_m = max([(-v) + top_pad for v in all_v] or [2.52])
    phys_w = max(9.2, 2.0 * max_dx + 2.0 * hw_pad + 0.50)
    phys_h = max(3.6, max_top_m + 0.30)
    ppm = min((cw_eff * 0.90) / max(0.5, phys_w), (ch_eff * 0.91) / max(0.5, phys_h))
    base_norm_radius = max(0.06, min(0.38, (R_PHYS * ppm) / max(1.0, min(cw_eff, ch_eff))))
    floor_norm_y = max(0.40, min(0.95, floor_line_ny + (-0.53 * ppm) / ch_eff))
    return ppm, base_norm_radius, floor_line_ny, floor_norm_y


def eval_dynamic_canvas_rotation_at(clip, frame_time: float) -> float:
    """Returns interpolated Canvas media rotation (deg) at `frame_time` (1:1 across 3D Stage & .bin Export)."""
    meta = getattr(clip, "canvas_meta", None)
    if not isinstance(meta, dict) or not meta.get("media_keyframes"):
        return float(getattr(clip, "canvas_rotation", 0.0) or 0.0)
    t_origin = float(meta.get("canvas_group_start", getattr(clip, "start_time", 0.0)))
    rel_t = max(0.0, float(frame_time) - t_origin)
    return eval_canvas_media_transform_at(meta, rel_t)[4]


def eval_dynamic_canvas_crop_at(project, track, clip, frame_time: float) -> Optional[List[float]]:
    """
    Evaluates the exact continuous [x0, y0, x1, y1] canvas_crop at `frame_time` from BOTH
    StageBlockingEngine AND `media_keyframes` (Pan/Zoom) so 3D Preview & Hardware .bin match 1:1!
    """
    global _DYN_CANVAS_POS_CACHE, _DYN_FORM_SIG_CACHE
    from ..core.device_config import DeviceType
    all_tracks = getattr(project, "tracks", None) or []
    if not all_tracks:
        return None
    meta = getattr(clip, "canvas_meta", None)
    if not isinstance(meta, dict):
        return None
    has_media_kfs = bool(meta.get("media_keyframes"))
    has_pulse = bool(meta.get("pulse_enabled", False)) or str(meta.get("wow_preset", "") or "").lower() == "beat_pulse"
    raw_forms = getattr(project, "blocking_formations", None) or []
    use_stage_blk = bool(raw_forms) and (meta.get("layout_mode", "stage_blocking") == "stage_blocking" or meta.get("live_blocking_sync", False))
    if not use_stage_blk and not has_media_kfs and not has_pulse:
        return None

    tg = str(meta.get("target_group") or ("costume" if track.device_type == DeviceType.COSTUME else "umbrella")).lower()
    raw_tu = meta.get("target_units") or []
    if raw_tu:
        tu_set = set(raw_tu)
        tracks = [t for t in all_tracks if t.id in tu_set] or list(all_tracks)
    elif tg == "all":
        tracks = [t for t in all_tracks if t.device_type in (DeviceType.UMBRELLA, DeviceType.UMBRELLA_V1, DeviceType.COSTUME)] or list(all_tracks)
    elif tg == "costume":
        tracks = [t for t in all_tracks if t.device_type == DeviceType.COSTUME] or list(all_tracks)
    else:
        tracks = [t for t in all_tracks if t.device_type in (DeviceType.UMBRELLA, DeviceType.UMBRELLA_V1)] or list(all_tracks)
    trk_idx = -1
    tids = []
    for i, t in enumerate(tracks):
        tids.append(t.id)
        if t is track or t.id == track.id:
            trk_idx = i
    if trk_idx < 0:
        return None

    gid = str(meta.get("canvas_group_id") or clip.id)
    t_origin = float(meta.get("canvas_group_start", clip.start_time))
    t_end = max(t_origin + 0.1, float(clip.end_time))
    rel_t = max(0.0, float(frame_time) - t_origin)
    scale_x, scale_y, offset_x, offset_y, _rot_d = eval_canvas_media_transform_at(meta, rel_t)
    rad_mult = 1.0
    cw_eff = max(320.0, float(meta.get("preview_w", 620) or 620) - 16.0)
    ch_eff = max(200.0, float(meta.get("preview_h", 340) or 340) - 16.0)
    mr_w = max(1.0, cw_eff * scale_x)
    mr_h = max(1.0, ch_eff * scale_y)
    mr_left = (cw_eff * 0.5 + cw_eff * offset_x) - mr_w * 0.5
    mr_top = (ch_eff * 0.5 + ch_eff * offset_y) - mr_h * 0.5

    if not use_stage_blk:
        # Static umbrella formation + animated Media Keyframes!
        saved_norm = meta.get("norm_positions") or []
        if trk_idx < len(saved_norm):
            nx, ny = float(saved_norm[trk_idx][0]), float(saved_norm[trk_idx][1])
        else:
            nx = 0.50 if len(tids) == 1 else (0.14 + (0.72 * trk_idx) / max(1, len(tids) - 1))
            ny = 0.50
        R_PHYS = CANVAS_R_PHYS
        ppm_s = min((cw_eff * 0.90) / 9.2, (ch_eff * 0.84) / 4.8)
        base_nr = max(0.06, min(0.38, (R_PHYS * ppm_s) / max(1.0, min(cw_eff, ch_eff))))
        rad_px_s = max(16.0, min(cw_eff, ch_eff) * base_nr * rad_mult)
        cx_px = nx * cw_eff
        cy_px = ny * ch_eff
        hw_s = rad_px_s * COSTUME_MAPPER_HW_MULT if track.device_type == DeviceType.COSTUME else rad_px_s
        hh_s = rad_px_s * COSTUME_MAPPER_HH_MULT if track.device_type == DeviceType.COSTUME else rad_px_s
        return [
            (cx_px - hw_s - mr_left) / mr_w,
            (cy_px - hh_s - mr_top) / mr_h,
            (cx_px + hw_s - mr_left) / mr_w,
            (cy_px + hh_s - mr_top) / mr_h,
        ]

    from ..core.blocking import StageBlockingEngine
    n = len(tids)
    t_tick_q = round(float(frame_time), 4)
    sig_tick_key = (id(project), getattr(project, "_blocking_rev", 0), len(raw_forms), tg, n, t_tick_q)
    if _DYN_FORM_SIG_CACHE[0] == sig_tick_key:
        form_sig, formations = _DYN_FORM_SIG_CACHE[1], _DYN_FORM_SIG_CACHE[2]
    else:
        formations = sorted(raw_forms, key=lambda f: f.start_time)
        form_sig = tuple(
            (
                f.id,
                round(float(f.start_time), 3),
                round(float(f.end_time), 3),
                round(float(getattr(f, "transition_dur", 2.0)), 3),
                tuple(
                    (
                        tid,
                        round(float(f.positions.get(tid, {}).get("x", 0.0)), 2),
                        round(float(f.positions.get(tid, {}).get("y", 0.0)), 2),
                        round(float(f.positions.get(tid, {}).get("z", 1.8)), 2),
                        round(float(f.positions.get(tid, {}).get("delay", 0.0)), 2),
                    )
                    for tid in tids
                ),
            )
            for f in formations
        )
        _DYN_FORM_SIG_CACHE = (sig_tick_key, form_sig, formations)

    b_key = (id(project), tg, tuple(raw_tu), n, rad_mult, cw_eff, ch_eff, form_sig)
    bounds = _DYN_CANVAS_BOUNDS_CACHE.get(b_key)
    if bounds is None:
        R_PHYS = CANVAS_R_PHYS
        cx_m, floor_line_ny = 0.0, CANVAS_FLOOR_LINE_NY
        sample_ts = {0.0}
        for fm in formations:
            sample_ts.add(max(0.0, float(fm.start_time)))
            sample_ts.add(max(0.0, float(fm.end_time)))
        all_x, all_y, all_z = [], [], []
        for st_t in sorted(sample_ts):
            pm_s = StageBlockingEngine.sample_positions_at(formations, tids, st_t)
            for i, tid in enumerate(tids):
                xyz = pm_s.get(tid, (float(i) * 1.6, 0.0, 1.8, math.pi * 0.5))
                all_x.append(xyz[0])
                all_y.append(xyz[1])
                all_z.append(xyz[2])
        all_v = [CanvasMappingDialog._eval_stage_v_coord(all_y[k], all_z[k]) for k in range(len(all_x))]
        has_cost = any(t.device_type == DeviceType.COSTUME for t in tracks)
        use_cost_pad = (tg == "costume") or (tg == "all" and has_cost)
        top_pad = R_PHYS * COSTUME_MAPPER_HH_MULT if use_cost_pad else R_PHYS
        hw_pad = R_PHYS * COSTUME_MAPPER_HW_MULT if use_cost_pad else R_PHYS
        max_dx = max([abs(x - cx_m) for x in all_x] or [0.0])
        max_top_m = max([(-v) + top_pad for v in all_v] or [2.52])
        phys_w = max(9.2, 2.0 * max_dx + 2.0 * hw_pad + 0.50)
        phys_h = max(3.6, max_top_m + 0.30)
        ppm = min((cw_eff * 0.90) / max(0.5, phys_w), (ch_eff * 0.91) / max(0.5, phys_h))
        base_norm_radius = max(0.06, min(0.38, (R_PHYS * ppm) / max(1.0, min(cw_eff, ch_eff))))
        rad_px = max(16.0, min(cw_eff, ch_eff) * base_norm_radius * rad_mult)
        bounds = (ppm, rad_px, cx_m, floor_line_ny, 0.0, 0.0, 0.0, 0.0)
        if len(_DYN_CANVAS_BOUNDS_CACHE) >= 64:
            _DYN_CANVAS_BOUNDS_CACHE.clear()
        _DYN_CANVAS_BOUNDS_CACHE[b_key] = bounds

    ppm, rad_px, cx_m, floor_line_ny, _, _, _, _ = bounds

    # Share StageBlockingEngine.sample_positions_at across all tracks on the same frame_time!
    pos_key = (id(project), round(float(frame_time), 4), form_sig)
    if _DYN_CANVAS_POS_CACHE[0] == pos_key:
        pm = _DYN_CANVAS_POS_CACHE[1]
    else:
        pm = StageBlockingEngine.sample_positions_at(formations, tids, float(frame_time))
        _DYN_CANVAS_POS_CACHE = (pos_key, pm)

    xv, yv, zv, _ = pm.get(tids[trk_idx], (float(trk_idx) * 1.6, 0.0, 1.8, math.pi * 0.5))
    vv = CanvasMappingDialog._eval_stage_v_coord(yv, zv)
    bx = max(0.04, min(0.96, 0.50 + ((xv - cx_m) * ppm) / cw_eff))
    by = max(0.06, min(0.95, floor_line_ny + (vv * ppm) / ch_eff))

    kf_deltas = meta.get("kf_custom_deltas") or {}
    dx_d, dy_d = 0.0, 0.0
    if kf_deltas:
        zeros = [(0.0, 0.0)] * n
        t_cur = float(frame_time)
        if t_cur <= formations[0].start_time:
            deltas = kf_deltas.get(formations[0].id, zeros)
        else:
            prev_f = formations[0]
            deltas = None
            for fi in range(1, len(formations)):
                curr_f = formations[fi]
                if t_cur < prev_f.end_time:
                    deltas = kf_deltas.get(prev_f.id, zeros)
                    break
                if curr_f.start_time > prev_f.end_time + 1e-4 and t_cur < curr_f.start_time:
                    u = max(0.0, min(1.0, (t_cur - prev_f.end_time) / max(1e-4, curr_f.start_time - prev_f.end_time)))
                    s = u * u * (3.0 - 2.0 * u)
                    d_a = kf_deltas.get(prev_f.id, zeros)
                    d_b = kf_deltas.get(curr_f.id, zeros)
                    da_i = d_a[trk_idx] if trk_idx < len(d_a) else (0.0, 0.0)
                    db_i = d_b[trk_idx] if trk_idx < len(d_b) else (0.0, 0.0)
                    dx_d = da_i[0] * (1.0 - s) + db_i[0] * s
                    dy_d = da_i[1] * (1.0 - s) + db_i[1] * s
                    deltas = ()
                    break
                if t_cur < curr_f.start_time:
                    deltas = kf_deltas.get(prev_f.id, zeros)
                    break
                prev_f = curr_f
            if deltas is None:
                deltas = kf_deltas.get(formations[-1].id, zeros)
        if deltas and trk_idx < len(deltas):
            dx_d, dy_d = deltas[trk_idx][0], deltas[trk_idx][1]

    nx = max(0.04, min(0.96, bx + dx_d))
    ny = max(0.06, min(0.95, by + dy_d))
    if track.device_type == DeviceType.COSTUME:
        hw_box, hh_box = rad_px * COSTUME_MAPPER_HW_MULT, rad_px * COSTUME_MAPPER_HH_MULT
        hh_n = hh_box / max(1.0, ch_eff)
        ny = max(max(0.06, hh_n), min(max(0.55, 1.0 - hh_n * 0.92), ny))
    else:
        hw_box, hh_box = rad_px, rad_px
    cx_px = nx * cw_eff
    cy_px = ny * ch_eff
    return [
        (cx_px - hw_box - mr_left) / mr_w,
        (cy_px - hh_box - mr_top) / mr_h,
        (cx_px + hw_box - mr_left) / mr_w,
        (cy_px + hh_box - mr_top) / mr_h,
    ]


def resync_canvas_clips_with_blocking(project) -> int:
    """
    Recomputes canvas_crop for existing [CANVAS] clips linked to Stage Blocking whenever
    blocking formations, device positions, or tracks change on the Timeline/3D Stage.
    Returns the number of clips whose canvas_crop changed.
    """
    from ..core.blocking import StageBlockingEngine
    from ..core.device_config import DeviceType
    all_tracks = getattr(project, "tracks", None) or []
    formations = sorted(getattr(project, "blocking_formations", None) or [], key=lambda f: f.start_time)
    if not all_tracks or not formations:
        return 0

    # Group sync-enabled [CANVAS] clips by canvas_group_id so bounds match CanvasMappingDialog 1:1
    groups: Dict[str, List[Tuple[Any, Any]]] = {}
    for trk in all_tracks:
        for clip in trk.clips:
            if not str(getattr(clip, "title", "") or "").startswith("[CANVAS]"):
                continue
            if getattr(clip, "asset_type", "") == "transition":
                clip.canvas_crop = None
                continue
            meta = getattr(clip, "canvas_meta", None)
            if not isinstance(meta, dict):
                continue
            layout_m = meta.get("layout_mode", "stage_blocking")
            if layout_m != "stage_blocking" and not meta.get("live_blocking_sync", False):
                continue
            gid = str(meta.get("canvas_group_id") or f"_clip_{clip.id}")
            groups.setdefault(gid, []).append((trk, clip))

    if not groups:
        return 0

    R_PHYS = CANVAS_R_PHYS
    cx_m, floor_line_ny = 0.0, CANVAS_FLOOR_LINE_NY
    updated_count = 0

    for _gid, items in groups.items():
        first_trk, first_clip = items[0]
        first_meta = first_clip.canvas_meta or {}
        tg = str(first_meta.get("target_group") or ("costume" if first_trk.device_type == DeviceType.COSTUME else "umbrella")).lower()
        raw_tu = first_meta.get("target_units") or []
        if raw_tu:
            tu_set = set(raw_tu)
            grp_tracks = [t for t in all_tracks if t.id in tu_set] or list(all_tracks)
        elif tg == "all":
            grp_tracks = [t for t in all_tracks if t.device_type in (DeviceType.UMBRELLA, DeviceType.UMBRELLA_V1, DeviceType.COSTUME)] or list(all_tracks)
        elif tg == "costume":
            grp_tracks = [t for t in all_tracks if t.device_type == DeviceType.COSTUME] or list(all_tracks)
        else:
            grp_tracks = [t for t in all_tracks if t.device_type in (DeviceType.UMBRELLA, DeviceType.UMBRELLA_V1)] or list(all_tracks)
        tids = [t.id for t in grp_tracks]
        n = len(tids)
        tid_to_gidx = {tid: i for i, tid in enumerate(tids)}

        t_origin = min(float(c.start_time) for _, c in items)
        t_end = max(float(c.end_time) for _, c in items)
        cw_eff = max(320.0, float(first_meta.get("preview_w", 620) or 620) - 16.0)
        ch_eff = max(200.0, float(first_meta.get("preview_h", 340) or 340) - 16.0)

        ppm, base_norm_radius, floor_line_ny, _ = compute_canvas_group_bounds(
            project, _gid, t_origin, t_end, cw_eff, ch_eff, target_group=tg, target_units=raw_tu or None
        )

        scale_x = float(first_meta.get("scale_x", 100)) / 100.0
        scale_y = float(first_meta.get("scale_y", 100)) / 100.0
        offset_x = float(first_meta.get("offset_x", 0)) / 100.0
        offset_y = float(first_meta.get("offset_y", 0)) / 100.0
        rad_mult = 1.0
        kf_deltas = first_meta.get("kf_custom_deltas") or {}
        zeros = [(0.0, 0.0)] * n

        mr_w = max(1.0, cw_eff * scale_x)
        mr_h = max(1.0, ch_eff * scale_y)
        mr_left = (cw_eff * 0.5 + cw_eff * offset_x) - mr_w * 0.5
        mr_top = (ch_eff * 0.5 + ch_eff * offset_y) - mr_h * 0.5
        rad_px = max(16.0, min(cw_eff, ch_eff) * base_norm_radius * rad_mult)

        for trk_obj, clip in items:
            trk_idx = tid_to_gidx.get(trk_obj.id, 0)
            mid_t = 0.5 * (float(clip.start_time) + float(clip.end_time))
            pm = StageBlockingEngine.sample_positions_at(formations, tids, mid_t)
            xv, yv, zv, _ = pm.get(trk_obj.id, (float(trk_idx) * 1.6, 0.0, 1.8, math.pi * 0.5))
            vv = CanvasMappingDialog._eval_stage_v_coord(yv, zv)
            bx = max(0.04, min(0.96, 0.50 + ((xv - cx_m) * ppm) / cw_eff))
            by = max(0.06, min(0.95, floor_line_ny + (vv * ppm) / ch_eff))

            deltas = zeros
            if kf_deltas:
                if mid_t <= formations[0].start_time:
                    deltas = kf_deltas.get(formations[0].id, zeros)
                else:
                    prev_f = formations[0]
                    matched = False
                    for fi in range(1, len(formations)):
                        curr_f = formations[fi]
                        if mid_t < prev_f.end_time:
                            deltas = kf_deltas.get(prev_f.id, zeros)
                            matched = True
                            break
                        if curr_f.start_time > prev_f.end_time + 1e-4 and mid_t < curr_f.start_time:
                            u = max(0.0, min(1.0, (mid_t - prev_f.end_time) / max(1e-4, curr_f.start_time - prev_f.end_time)))
                            s = u * u * (3.0 - 2.0 * u)
                            d_a = kf_deltas.get(prev_f.id, zeros)
                            d_b = kf_deltas.get(curr_f.id, zeros)
                            deltas = [
                                (
                                    (d_a[i][0] if i < len(d_a) else 0.0) * (1.0 - s) + (d_b[i][0] if i < len(d_b) else 0.0) * s,
                                    (d_a[i][1] if i < len(d_a) else 0.0) * (1.0 - s) + (d_b[i][1] if i < len(d_b) else 0.0) * s,
                                )
                                for i in range(n)
                            ]
                            matched = True
                            break
                        if mid_t < curr_f.start_time:
                            deltas = kf_deltas.get(prev_f.id, zeros)
                            matched = True
                            break
                        prev_f = curr_f
                    if not matched:
                        deltas = kf_deltas.get(formations[-1].id, zeros)

            nx = max(0.04, min(0.96, bx + (deltas[trk_idx][0] if trk_idx < len(deltas) else 0.0)))
            ny = max(0.06, min(0.95, by + (deltas[trk_idx][1] if trk_idx < len(deltas) else 0.0)))
            if trk_obj.device_type == DeviceType.COSTUME:
                hw_box, hh_box = rad_px * COSTUME_MAPPER_HW_MULT, rad_px * COSTUME_MAPPER_HH_MULT
                hh_n = hh_box / max(1.0, ch_eff)
                ny = max(max(0.06, hh_n), min(max(0.55, 1.0 - hh_n * 0.92), ny))
            else:
                hw_box, hh_box = rad_px, rad_px
            cx_px = nx * cw_eff
            cy_px = ny * ch_eff
            new_crop = [
                round((cx_px - hw_box - mr_left) / mr_w, 4),
                round((cy_px - hh_box - mr_top) / mr_h, 4),
                round((cx_px + hw_box - mr_left) / mr_w, 4),
                round((cy_px + hh_box - mr_top) / mr_h, 4),
            ]
            if clip.canvas_crop != new_crop:
                clip.canvas_crop = new_crop
                updated_count += 1
    return updated_count


class ShowMode3DFullscreenDialog(QDialog):
    """Luxury F11 Fullscreen 3D Stage Show Mode for live client presentations."""

    def __init__(self, main_window, parent=None):
        super().__init__(parent)
        self.mw = main_window
        self.setWindowTitle("MixTrix Show Mode — Fullscreen 3D Preview")
        self.setWindowFlags(Qt.WindowType.Window | Qt.WindowType.FramelessWindowHint)
        self.setStyleSheet("QDialog { background-color: #04060c; }")

        lay = QVBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(0)

        # Reparent advance_stage canvas temporarily into fullscreen view, restore on close!
        self._stage = self.mw.simulator.advance_stage
        self._stage._in_fullscreen_show_mode = True
        self._orig_parent = self._stage.parentWidget()
        self._orig_layout = self._orig_parent.layout() if self._orig_parent else None
        self._prev_adv = bool(getattr(self.mw.simulator, "advance_mode", False))

        # Capture explicit visibility state BEFORE reparenting (ov.isVisible() would be False on unshown parent!)
        self._hidden_stage_overlays = []
        for ov_attr in ("xyz_bar", "hud_frame", "squad_bar"):
            ov = getattr(self._stage, ov_attr, None)
            if ov is not None:
                was_shown = True if ov_attr in ("xyz_bar", "hud_frame") else (not ov.isHidden())
                self._hidden_stage_overlays.append((ov_attr, ov, was_shown))

        self.mw.simulator.set_advance_mode(True)
        self._stage.set_viewport_mode("3d")
        vs = getattr(self.mw.simulator, "view_stack", None)
        if vs is not None and vs.indexOf(self._stage) >= 0:
            vs.removeWidget(self._stage)
        self._stage.setParent(self)
        lay.addWidget(self._stage, 1)
        self._stage.setVisible(True)
        self._stage.show()
        # Hide editor HUD & bottom coordinate pill (X/Y/Z/Delay) in clean Fullscreen Show Mode!
        for _, ov, _ in self._hidden_stage_overlays:
            ov.setVisible(False)
        if hasattr(self._stage, "stage_canvas"):
            self._stage.stage_canvas.setVisible(True)
            self._stage.stage_canvas.show()

        # Floating Sleek Bottom Control Bar
        bar = QFrame(self)
        bar.setFixedHeight(46)
        bar.setStyleSheet("QFrame { background-color: rgba(8, 12, 22, 235); border-top: 1px solid #1e2d4a; }")
        b_lay = QHBoxLayout(bar)
        b_lay.setContentsMargins(18, 6, 18, 6)
        b_lay.setSpacing(10)

        lbl_brand = QLabel(f"MixTrix SHOW MODE  •  {self.mw.project.name}", bar)
        lbl_brand.setStyleSheet("color: #38bdf8; font-weight: 700; font-size: 12px;")
        b_lay.addWidget(lbl_brand)
        b_lay.addStretch()

        self.lbl_tc = QLabel("00:00.00", bar)
        self.lbl_tc.setStyleSheet("color: #ffffff; font-family: Consolas, monospace; font-size: 13px; font-weight: 700;")
        b_lay.addWidget(self.lbl_tc)

        btn_play = QPushButton("▶ Play / Pause (Space)", bar)
        btn_play.setAutoDefault(False)
        btn_play.setDefault(False)
        btn_play.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        btn_play.setStyleSheet("background:#0ea5e9; color:#ffffff; border-radius:6px; padding:6px 14px; font-weight:700;")
        btn_play.clicked.connect(self._toggle_play_pause)
        b_lay.addWidget(btn_play)

        btn_stop = QPushButton("■ Stop", bar)
        btn_stop.setAutoDefault(False)
        btn_stop.setDefault(False)
        btn_stop.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        btn_stop.setStyleSheet("background:#dc2626; color:#ffffff; border-radius:6px; padding:6px 12px; font-weight:700;")
        btn_stop.clicked.connect(self.mw.stop)
        b_lay.addWidget(btn_stop)

        btn_exit = QPushButton("✕ Keluar (Esc / F11)", bar)
        btn_exit.setAutoDefault(False)
        btn_exit.setDefault(False)
        btn_exit.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        btn_exit.setStyleSheet("background:#1e293b; color:#e2e8f0; border:1px solid #334155; border-radius:6px; padding:6px 12px; font-weight:600;")
        btn_exit.clicked.connect(self.accept)
        b_lay.addWidget(btn_exit)
        lay.addWidget(bar)

        self._tc_timer = QTimer(self)
        self._tc_timer.setInterval(80)
        self._tc_timer.timeout.connect(self._update_tc)
        self._tc_timer.start()

        sc_sp = QShortcut(QKeySequence("Space"), self)
        sc_sp.setAutoRepeat(False)
        sc_sp.activated.connect(self._toggle_play_pause)
        sc_f11 = QShortcut(QKeySequence("F11"), self)
        sc_f11.setAutoRepeat(False)
        sc_f11.activated.connect(self.accept)
        sc_esc = QShortcut(QKeySequence("Escape"), self)
        sc_esc.setAutoRepeat(False)
        sc_esc.activated.connect(self.accept)

    def showEvent(self, event):
        super().showEvent(event)
        if self._stage:
            self._stage.setVisible(True)
            self._stage.show()
            if hasattr(self._stage, "stage_canvas"):
                self._stage.stage_canvas.show()
                self._stage.stage_canvas.update()
            if hasattr(self._stage, "_reposition_overlays"):
                QTimer.singleShot(20, self._stage._reposition_overlays)
            for _, ov, _ in getattr(self, "_hidden_stage_overlays", []):
                ov.setVisible(False)
                QTimer.singleShot(30, lambda w=ov: w.setVisible(False) if (self.isVisible() and getattr(self._stage, "_in_fullscreen_show_mode", False)) else None)
        if hasattr(self.mw, "_render_current_frame"):
            QTimer.singleShot(20, self.mw._render_current_frame)

    def _toggle_play_pause(self):
        if getattr(self.mw, "is_playing", False):
            self.mw.pause()
        else:
            self.mw.play()

    def _update_tc(self):
        t = float(getattr(self.mw.project, "playhead_time", 0.0) or 0.0)
        self.lbl_tc.setText(f"{int(t // 60):02d}:{t % 60:05.2f}")

    def closeEvent(self, event):
        self._restore_stage()
        super().closeEvent(event)

    def accept(self):
        self._restore_stage()
        super().accept()

    def reject(self):
        self._restore_stage()
        super().reject()

    def _restore_stage(self):
        if hasattr(self, "_tc_timer"):
            self._tc_timer.stop()
        if self._stage:
            self._stage._in_fullscreen_show_mode = False
        if self._stage and self._stage.parentWidget() is self:
            vs = getattr(self.mw.simulator, "view_stack", None)
            if vs is not None:
                vs.insertWidget(1, self._stage)
                vs.setCurrentIndex(1 if self._prev_adv else 0)
            elif self._orig_parent is not None:
                self._stage.setParent(self._orig_parent)
                if self._orig_layout is not None:
                    self._orig_layout.addWidget(self._stage)
            for ov_attr, ov, was_vis in getattr(self, "_hidden_stage_overlays", []):
                ov.setVisible(True if ov_attr in ("xyz_bar", "hud_frame") else was_vis)
                if ov.isVisible():
                    ov.raise_()
            self._hidden_stage_overlays = []
            self.mw.simulator.set_advance_mode(self._prev_adv)
            if hasattr(self._stage, "_refresh_squad_bar"):
                self._stage._refresh_squad_bar()
            if hasattr(self._stage, "_reposition_overlays"):
                self._stage._reposition_overlays()
                QTimer.singleShot(20, self._stage._reposition_overlays)
