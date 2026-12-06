"""
Inspector Panel (Left Bottom):
- Shows 'Select element or track.' when empty
- Detailed properties when element is selected:
  - Header: Material name & resolution
  - Collapsible Accordions:
    - Sizing: Repeats (+ lock), Scale (lines/s), Spacing, Repeat V, Hoop Repeat V, Cyr Wheel Repeat V, Aerial Hoop Repeat V
    - Transformations: Rotation, Flip H, Flip V, Offset X/Y
    - Adjustments: Brightness, Gamma Correction (with live preview updates)
    - Stabilize & Warp
    - FPS Settings (default 25 FPS)
"""

import os
import json
import cv2
from typing import Optional
from PySide6.QtWidgets import (
    QWidget, QVBoxLayout, QHBoxLayout, QGridLayout, QLabel, QFrame, QScrollArea,
    QSlider, QDoubleSpinBox, QSpinBox, QCheckBox, QPushButton, QStackedWidget,
    QColorDialog, QLineEdit, QComboBox, QInputDialog, QMenu, QMessageBox,
    QButtonGroup, QSizePolicy
)
from PySide6.QtGui import QColor, QPainter, QPen
from PySide6.QtCore import Qt, Signal, QTimer
from ..core.project import TimelineClipModel, TrackModel
from ..core.device_config import DeviceType

class NoScrollSlider(QSlider):
    def wheelEvent(self, event):
        event.ignore()

class NoScrollSpinBox(QSpinBox):
    def wheelEvent(self, event):
        event.ignore()

class NoScrollDoubleSpinBox(QDoubleSpinBox):
    def wheelEvent(self, event):
        event.ignore()

class NoScrollComboBox(QComboBox):
    def wheelEvent(self, event):
        event.ignore()


class InteractiveTouchPad(QWidget):
    """Mini XY touch pad allowing users to click/drag an interactive shockwave epicenter."""

    center_changed = Signal(float, float)

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setFixedHeight(74)
        self.setCursor(Qt.CursorShape.CrossCursor)
        self._cx = 0.5
        self._cy = 0.5
        self._dragging = False

    def set_center(self, cx: float, cy: float):
        self._cx = max(0.05, min(0.95, float(cx)))
        self._cy = max(0.05, min(0.95, float(cy)))
        self.update()

    def _emit_from_pos(self, pos):
        w = max(1, self.width())
        h = max(1, self.height())
        nx = max(0.05, min(0.95, round(pos.x() / float(w), 3)))
        ny = max(0.05, min(0.95, round(pos.y() / float(h), 3)))
        self._cx, self._cy = nx, ny
        self.update()
        self.center_changed.emit(nx, ny)

    def mousePressEvent(self, event):
        if event.button() == Qt.MouseButton.LeftButton:
            self._dragging = True
            self._emit_from_pos(event.position())
            event.accept()

    def mouseMoveEvent(self, event):
        if self._dragging:
            self._emit_from_pos(event.position())
            event.accept()

    def mouseReleaseEvent(self, event):
        self._dragging = False
        super().mouseReleaseEvent(event)

    def paintEvent(self, event):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        w, h = self.width(), self.height()
        p.setBrush(QColor(8, 12, 22))
        p.setPen(QPen(QColor(34, 50, 82), 1))
        p.drawRoundedRect(1, 1, w - 2, h - 2, 6, 6)

        # Subtle stage crosshair
        p.setPen(QPen(QColor(25, 38, 62), 1, Qt.PenStyle.DotLine))
        p.drawLine(w // 2, 2, w // 2, h - 2)
        p.drawLine(2, h // 2, w - 2, h // 2)

        px = int(round(self._cx * (w - 1)))
        py = int(round(self._cy * (h - 1)))
        p.setBrush(Qt.BrushStyle.NoBrush)
        p.setPen(QPen(QColor(213, 0, 249, 150), 1.4))
        p.drawEllipse(px - 11, py - 11, 22, 22)
        p.setPen(QPen(QColor(0, 229, 255), 1.6))
        p.drawEllipse(px - 6, py - 6, 12, 12)
        p.setBrush(QColor(255, 255, 255))
        p.setPen(Qt.PenStyle.NoPen)
        p.drawEllipse(px - 2, py - 2, 4, 4)
        p.end()

class CollapsibleSection(QWidget):
    def __init__(self, title: str, parent=None, is_expanded: bool = False):
        super().__init__(parent)
        self.is_expanded = is_expanded
        self.title_text = title

        self.layout = QVBoxLayout(self)
        self.layout.setContentsMargins(0, 2, 0, 2)
        self.layout.setSpacing(2)

        # Header Toggle Button
        self.btn_toggle = QPushButton(self)
        self.btn_toggle.setStyleSheet("""
            QPushButton {
                background-color: #12192b;
                color: #dbe7fa;
                border: 1px solid #1f2c46;
                text-align: left;
                padding: 6px 10px;
                font-size: 11px;
                font-weight: 700;
                border-radius: 8px;
            }
            QPushButton:hover {
                background-color: #18233a;
                color: #ffffff;
                border-color: #38bdf8;
            }
        """)
        self.btn_toggle.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btn_toggle.clicked.connect(self.toggle)
        self.layout.addWidget(self.btn_toggle)

        # Content Widget
        self.content_widget = QWidget(self)
        self.content_widget.setStyleSheet(
            "QLabel { color: #b8c7df; font-size: 10.5px; background: transparent; border: none; } "
            "QCheckBox { font-size: 10.5px; spacing: 6px; }"
        )
        self.content_layout = QVBoxLayout(self.content_widget)
        self.content_layout.setContentsMargins(6, 6, 6, 8)
        self.content_layout.setSpacing(7)
        self.layout.addWidget(self.content_widget)

        self._update_header()
        self.content_widget.setVisible(self.is_expanded)

    def toggle(self):
        self.is_expanded = not self.is_expanded
        self.content_widget.setVisible(self.is_expanded)
        self._update_header()

    def set_expanded(self, expanded: bool):
        self.is_expanded = expanded
        self.content_widget.setVisible(self.is_expanded)
        self._update_header()

    def _update_header(self):
        arrow = "∨ " if self.is_expanded else "> "
        self.btn_toggle.setText(f"{arrow}{self.title_text}")


class InspectorPanel(QFrame):
    property_changed = Signal() # Emitted when any clip adjustment/size/transform is modified
    request_load_audio = Signal()
    request_unload_audio = Signal()
    audio_volume_changed = Signal(float)
    audio_mute_toggled = Signal(bool)
    request_load_video = Signal()
    request_unload_video = Signal()
    video_volume_changed = Signal(float)
    video_mute_toggled = Signal(bool)
    video_preview_toggled = Signal(bool)
    auto_sync_beats_requested = Signal()
    save_favorite_requested = Signal(object) # Emits TimelineClipModel
    master_dimmer_changed = Signal(float)
    canvas_wow_preset_requested = Signal(str)
    canvas_live_xform_changed = Signal(dict)
    canvas_lock_kf_requested = Signal()
    canvas_jump_kf_requested = Signal(int)
    canvas_pulse_changed = Signal(bool, float)

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setObjectName("inspectorPanel")
        self.current_clip: Optional[TimelineClipModel] = None
        self.current_track: Optional[TrackModel] = None
        self._drawer_collapsed: bool = False
        self._last_expanded_width: int = 272

        outer_layout = QHBoxLayout(self)
        outer_layout.setContentsMargins(0, 0, 0, 0)
        outer_layout.setSpacing(0)

        # Collapsed narrow vertical strip ("◀ Inspector") when folded for maximum canvas/stage space
        self.collapsed_strip = QFrame(self)
        self.collapsed_strip.setFixedWidth(30)
        self.collapsed_strip.setVisible(False)
        self.collapsed_strip.setStyleSheet(
            "QFrame { background-color: #080d1a; border-left: 1px solid #1b2842; border-radius: 10px; }"
        )
        strip_lay = QVBoxLayout(self.collapsed_strip)
        strip_lay.setContentsMargins(2, 6, 2, 6)
        strip_lay.setSpacing(6)
        self.btn_expand_inspector = QPushButton("◀", self.collapsed_strip)
        self.btn_expand_inspector.setFixedSize(24, 24)
        self.btn_expand_inspector.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btn_expand_inspector.setToolTip("Buka Panel Inspector")
        self.btn_expand_inspector.setStyleSheet("""
            QPushButton { background: #10182b; color: #c084fc; border: 1px solid #2b3556; border-radius: 6px; font-size: 11px; font-weight: 700; padding: 0; }
            QPushButton:hover { background: #1b2542; border-color: #c084fc; color: #ffffff; }
        """)
        self.btn_expand_inspector.clicked.connect(lambda: self.set_drawer_collapsed(False))
        strip_lay.addWidget(self.btn_expand_inspector, 0, Qt.AlignmentFlag.AlignCenter)

        lbl_strip = QLabel("I\nN\nS\nP\nE\nC\nT\nO\nR", self.collapsed_strip)
        lbl_strip.setAlignment(Qt.AlignmentFlag.AlignCenter)
        lbl_strip.setStyleSheet("color: #94a3b8; font-size: 9px; font-weight: 700; letter-spacing: 1px; background: transparent; border: none;")
        strip_lay.addWidget(lbl_strip, 1, Qt.AlignmentFlag.AlignCenter)
        outer_layout.addWidget(self.collapsed_strip)

        self.body_widget = QWidget(self)
        self.body_widget.setStyleSheet("background: transparent; border: none;")
        main_layout = QVBoxLayout(self.body_widget)
        main_layout.setContentsMargins(6, 6, 6, 6)
        main_layout.setSpacing(6)
        outer_layout.addWidget(self.body_widget, 1)

        # Top Studio Header Bar with quick collapse toggle
        hdr_insp_row = QHBoxLayout()
        hdr_insp_row.setContentsMargins(4, 2, 4, 4)
        hdr_insp_row.setSpacing(6)
        lbl_insp_hdr = QLabel("Inspector", self.body_widget)
        lbl_insp_hdr.setStyleSheet(
            "color: #eef4ff; font-size: 13px; font-weight: 700; letter-spacing: 0.2px; background: transparent; border: none;"
        )
        hdr_insp_row.addWidget(lbl_insp_hdr)
        hdr_insp_row.addStretch()
        self.btn_collapse_inspector = QPushButton("▶", self.body_widget)
        self.btn_collapse_inspector.setFixedSize(22, 18)
        self.btn_collapse_inspector.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btn_collapse_inspector.setToolTip("Lipat Inspector agar Stage & 2D Canvas Mapper lebih lega")
        self.btn_collapse_inspector.setStyleSheet("""
            QPushButton { background: #10182b; color: #c084fc; border: 1px solid #2b3556; border-radius: 4px; font-size: 9px; font-weight: 700; padding: 0; }
            QPushButton:hover { background: #1c2745; border-color: #c084fc; color: #ffffff; }
        """)
        self.btn_collapse_inspector.clicked.connect(lambda: self.set_drawer_collapsed(True))
        hdr_insp_row.addWidget(self.btn_collapse_inspector)

        hdr_wrap = QFrame(self.body_widget)
        hdr_wrap.setStyleSheet("QFrame { border-bottom: 1px solid #1b263b; background: transparent; border-top: none; border-left: none; border-right: none; }")
        hdr_wrap.setLayout(hdr_insp_row)
        main_layout.addWidget(hdr_wrap)

        # Stacked Widget: 0 = Empty placeholder / Track Settings, 1 = Inspector Controls
        self.stacked = QStackedWidget(self.body_widget)
        self.stacked.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Expanding)
        main_layout.addWidget(self.stacked)

        # --- PAGE 0: EMPTY STATE & TRACK SETTINGS ---
        self.page_empty = QWidget()
        empty_layout = QVBoxLayout(self.page_empty)
        empty_layout.setContentsMargins(8, 10, 8, 8)
        empty_layout.setSpacing(10)

        self.lbl_empty = QLabel(
            "<div style='text-align: center; padding: 14px 8px;'>"
            "<div style='font-size: 26px; color: #7c4dff; margin-bottom: 8px;'>🎛</div>"
            "<div style='color: #dce6f7; font-size: 13px; font-weight: 700;'>No element selected</div>"
            "<div style='color: #6f81a1; font-size: 10.5px; margin-top: 6px; line-height: 145%;'>"
            "Select a device, track, or element in the timeline<br>to edit properties."
            "</div>"
            "</div>",
            self.page_empty
        )
        self.lbl_empty.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.lbl_empty.setWordWrap(True)
        self.lbl_empty.setStyleSheet("background: transparent; border: none;")
        empty_layout.addWidget(self.lbl_empty, 1)

        # Card Track Settings (Active when track is selected without clip)
        self.card_track_settings = QFrame(self.page_empty)
        self.card_track_settings.setObjectName("cardTrackSettings")
        self.card_track_settings.setStyleSheet("""
            QFrame#cardTrackSettings {
                background-color: #121824;
                border: 1px solid #22304a;
                border-radius: 8px;
            }
            QFrame#cardTrackSettings QLabel {
                background: transparent;
                border: none;
                padding: 0px;
            }
        """)
        ts_layout = QVBoxLayout(self.card_track_settings)
        ts_layout.setContentsMargins(12, 12, 12, 12)
        ts_layout.setSpacing(8)

        lbl_ts_title = QLabel("⚙ Device Settings", self.card_track_settings)
        lbl_ts_title.setStyleSheet("color: #00e5ff; font-weight: bold; font-size: 12px; background: transparent; border: none;")
        ts_layout.addWidget(lbl_ts_title)

        lbl_name_tag = QLabel("Device Name:", self.card_track_settings)
        lbl_name_tag.setStyleSheet("color: #a0b4cc; font-size: 10px; font-weight: bold; background: transparent; border: none;")
        ts_layout.addWidget(lbl_name_tag)

        self.edit_track_name = QLineEdit(self.card_track_settings)
        self.edit_track_name.setPlaceholderText("Nama Device...")
        self.edit_track_name.setStyleSheet("""
            QLineEdit {
                background-color: #0b0f16;
                color: #ffffff;
                border: 1px solid #28374d;
                border-radius: 4px;
                padding: 6px 8px;
                font-size: 11px;
                font-weight: 500;
            }
            QLineEdit:focus {
                border-color: #00e5ff;
            }
        """)
        self.edit_track_name.editingFinished.connect(self._on_track_name_edited)
        ts_layout.addWidget(self.edit_track_name)

        self.lbl_track_dev = QLabel("Tipe: -", self.card_track_settings)
        self.lbl_track_dev.setStyleSheet("color: #8899aa; font-size: 10px; background: transparent; border: none;")
        ts_layout.addWidget(self.lbl_track_dev)

        self.lbl_track_clips = QLabel("Total: 0 Klip", self.card_track_settings)
        self.lbl_track_clips.setStyleSheet("color: #8899aa; font-size: 10px; background: transparent; border: none;")
        ts_layout.addWidget(self.lbl_track_clips)

        ts_layout.addStretch()
        empty_layout.addWidget(self.card_track_settings)
        self.card_track_settings.setVisible(False)

        self.stacked.addWidget(self.page_empty)

        # --- PAGE 1: PROPERTIES INSPECTOR ---
        self.page_content = QWidget()
        content_vbox = QVBoxLayout(self.page_content)
        content_vbox.setContentsMargins(0, 0, 0, 0)
        content_vbox.setSpacing(6)

        # Header Info Card
        self.card_header = QFrame(self.page_content)
        self.card_header.setObjectName("inspectorHeaderCard")
        self.card_header.setStyleSheet("""
            QFrame#inspectorHeaderCard {
                background-color: #141b28;
                border: 1px solid #22304a;
                border-radius: 8px;
            }
            QFrame#inspectorHeaderCard QLabel {
                background: transparent;
                border: none;
                padding: 0px;
            }
        """)
        card_layout = QVBoxLayout(self.card_header)
        card_layout.setContentsMargins(10, 8, 10, 8)
        card_layout.setSpacing(4)

        self.lbl_material_name = QLabel("Image: Blossom.png", self.card_header)
        self.lbl_material_name.setWordWrap(True)
        self.lbl_material_name.setStyleSheet("color: #00e5ff; font-weight: bold; font-size: 11px;")
        card_layout.addWidget(self.lbl_material_name)

        self.btn_save_favorite = QPushButton("★ Simpan ke Preset Favorit", self.card_header)
        self.btn_save_favorite.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btn_save_favorite.setStyleSheet("""
            QPushButton {
                background: qlineargradient(x1:0, y1:0, x2:1, y2:0, stop:0 rgba(0, 210, 255, 0.16), stop:1 rgba(224, 64, 251, 0.20));
                color: #ffd54f;
                border: 1px solid rgba(224, 64, 251, 0.48);
                border-radius: 5px;
                padding: 4px 10px;
                font-size: 10.5px;
                font-weight: 600;
            }
            QPushButton:hover {
                background: qlineargradient(x1:0, y1:0, x2:1, y2:0, stop:0 #00b8d4, stop:1 #d946ef);
                color: #ffffff;
                border-color: #ffffff;
            }
        """)
        self.btn_save_favorite.clicked.connect(self._on_save_favorite_clicked)
        card_layout.addWidget(self.btn_save_favorite)

        # Quick Context Actions Row ([Edit di Canvas Studio] + [Reset Klip])
        act_row = QHBoxLayout()
        act_row.setContentsMargins(0, 2, 0, 0)
        act_row.setSpacing(6)

        self.btn_edit_canvas = QPushButton("✦ Edit di Canvas Studio", self.card_header)
        self.btn_edit_canvas.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btn_edit_canvas.setToolTip("Buka klip [CANVAS] ini langsung di Canvas Studio")
        self.btn_edit_canvas.setStyleSheet("""
            QPushButton {
                background: qlineargradient(x1:0, y1:0, x2:1, y2:0, stop:0 rgba(124, 58, 237, 0.35), stop:1 rgba(217, 70, 239, 0.35));
                color: #f3e8ff;
                border: 1px solid #a855f7;
                border-radius: 5px;
                padding: 4px 8px;
                font-size: 10px;
                font-weight: 700;
            }
            QPushButton:hover {
                background: qlineargradient(x1:0, y1:0, x2:1, y2:0, stop:0 #7c3aed, stop:1 #d946ef);
                color: #ffffff;
                border-color: #ffffff;
            }
        """)
        self.btn_edit_canvas.clicked.connect(self._on_edit_canvas_clicked)
        self.btn_edit_canvas.setVisible(False)
        act_row.addWidget(self.btn_edit_canvas, 1)

        self.btn_reset_clip = QPushButton("↻ Reset Klip", self.card_header)
        self.btn_reset_clip.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btn_reset_clip.setToolTip("Kembalikan ukuran, rotasi, warna & efek klip ke standar")
        self.btn_reset_clip.setStyleSheet("""
            QPushButton {
                background-color: #141c2e;
                color: #9bb4d4;
                border: 1px solid #263756;
                border-radius: 5px;
                padding: 4px 8px;
                font-size: 10px;
                font-weight: 600;
            }
            QPushButton:hover {
                background-color: #1c2842;
                color: #38bdf8;
                border-color: #38bdf8;
            }
        """)
        self.btn_reset_clip.clicked.connect(self._reset_clip_properties)
        act_row.addWidget(self.btn_reset_clip)
        card_layout.addLayout(act_row)

        self.lbl_resolution = QLabel("200 x 2000 px", self.card_header)
        self.lbl_resolution.setStyleSheet("color: #7b8ea6; font-size: 10px; font-family: 'JetBrains Mono', Consolas, monospace;")
        card_layout.addWidget(self.lbl_resolution)
        content_vbox.addWidget(self.card_header)

        # 4 Segmented Pill Tabs (Konsep 1: Clip | Color/FX | 3D Pos | Master)
        self._inspector_tab_idx = 0
        self.insp_tabs_bar = QFrame(self.page_content)
        self.insp_tabs_bar.setObjectName("inspectorSegmentedBar")
        self.insp_tabs_bar.setFixedHeight(30)
        self.insp_tabs_bar.setStyleSheet("""
            QFrame#inspectorSegmentedBar {
                background-color: #090e1a;
                border: 1px solid #1b2842;
                border-radius: 9px;
            }
            QPushButton {
                background: transparent;
                color: #7f94b4;
                border: 1px solid transparent;
                border-radius: 6px;
                padding: 2px 2px;
                font-size: 9.5px;
                font-weight: 600;
            }
            QPushButton:hover {
                color: #e2f1ff;
                background-color: rgba(56, 189, 248, 0.10);
            }
            QPushButton:checked {
                background: qlineargradient(x1:0, y1:0, x2:1, y2:0, stop:0 rgba(0, 200, 255, 0.25), stop:1 rgba(124, 77, 255, 0.30));
                color: #ffffff;
                border: 1px solid #38bdf8;
                font-weight: 700;
            }
        """)
        tab_pill_lay = QHBoxLayout(self.insp_tabs_bar)
        tab_pill_lay.setContentsMargins(3, 3, 3, 3)
        tab_pill_lay.setSpacing(3)
        self._insp_tab_group = QButtonGroup(self.insp_tabs_bar)
        self._insp_tab_group.setExclusive(True)
        self.insp_tab_buttons = []
        for idx, t_label in enumerate(["Clip", "Color/FX", "3D Pos", "Master"]):
            tb = QPushButton(t_label, self.insp_tabs_bar)
            tb.setCheckable(True)
            tb.setCursor(Qt.CursorShape.PointingHandCursor)
            tb.clicked.connect(lambda checked=False, i=idx: self.set_inspector_tab(i))
            self._insp_tab_group.addButton(tb, idx)
            self.insp_tab_buttons.append(tb)
            tab_pill_lay.addWidget(tb, 1)
        self.insp_tab_buttons[0].setChecked(True)
        self.btn_tab_clip = self.insp_tab_buttons[0]
        self.btn_tab_fx = self.insp_tab_buttons[1]
        self.btn_tab_pos = self.insp_tab_buttons[2]
        self.btn_tab_master = self.insp_tab_buttons[3]
        content_vbox.addWidget(self.insp_tabs_bar)

        # Scroll Area for Accordions
        self.scroll = QScrollArea(self.page_content)
        self.scroll.setWidgetResizable(True)
        self.scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.scroll.setStyleSheet("""
            QScrollArea { background: transparent; border: none; }
            QScrollBar:vertical {
                background: #0a0e18;
                width: 6px;
                margin: 2px 0;
                border-radius: 3px;
            }
            QScrollBar::handle:vertical {
                background: #243352;
                min-height: 24px;
                border-radius: 3px;
            }
            QScrollBar::handle:vertical:hover { background: #38bdf8; }
            QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical { height: 0px; }
        """)
        self.accordion_container = QWidget()
        self.accordion_layout = QVBoxLayout(self.accordion_container)
        self.accordion_layout.setContentsMargins(0, 0, 0, 0)
        self.accordion_layout.setSpacing(4)
        self.scroll.setWidget(self.accordion_container)
        content_vbox.addWidget(self.scroll)

        self.stacked.addWidget(self.page_content)

        # Build Accordions (1-Click WOW Canvas Card placed at very top when [CANVAS] clip selected)
        self._build_canvas_wow_card()
        self._build_text_accordion()
        self._build_image_anim_accordion()
        self._build_geo_fx_accordion()
        self._build_sizing_accordion()
        self._build_transformations_accordion()
        self._build_colors_speed_accordion()
        self._build_adjustments_accordion()
        self._build_master_tab_card()
        self._build_audio_video_page()

        # Setup Undo / Redo tracking for Inspector controls
        self._slider_undo_snapshot = None
        self._spin_undo_snapshot = None
        self._spin_debounce_timer = QTimer(self)
        self._spin_debounce_timer.setSingleShot(True)
        self._spin_debounce_timer.setInterval(400)
        self._spin_debounce_timer.timeout.connect(self._commit_spin_debounce)

        self._hook_slider_undo_events()

        self.accordion_layout.addStretch()
        self.set_clip(None)

    def _build_audio_video_page(self):
        self.page_audio_video = QWidget()
        vbox = QVBoxLayout(self.page_audio_video)
        vbox.setContentsMargins(0, 0, 0, 0)
        vbox.setSpacing(6)

        # Header Info Card
        card_header = QFrame(self.page_audio_video)
        card_header.setObjectName("audioVideoHeaderCard")
        card_header.setStyleSheet("""
            QFrame#audioVideoHeaderCard {
                background-color: #121824;
                border: 1px solid #22304a;
                border-radius: 8px;
            }
            QFrame#audioVideoHeaderCard QLabel {
                background: transparent;
                border: none;
                padding: 0px;
            }
        """)
        ch_layout = QVBoxLayout(card_header)
        ch_layout.setContentsMargins(10, 8, 10, 8)
        ch_layout.setSpacing(3)

        lbl_title = QLabel("✦ Audio & Video Inspector", card_header)
        lbl_title.setStyleSheet("color: #00e5ff; font-weight: bold; font-size: 11px;")
        ch_layout.addWidget(lbl_title)

        lbl_sub = QLabel("Musik pengiring & video referensi pertunjukan", card_header)
        lbl_sub.setStyleSheet("color: #7b8ea6; font-size: 10px;")
        ch_layout.addWidget(lbl_sub)
        vbox.addWidget(card_header)

        # Scroll Area for sections
        scroll = QScrollArea(self.page_audio_video)
        scroll.setWidgetResizable(True)
        scroll.setStyleSheet("background: transparent; border: none;")
        container = QWidget()
        lay = QVBoxLayout(container)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(6)
        scroll.setWidget(container)
        vbox.addWidget(scroll)

        # 1. Section: Audio Music (WAV / MP3)
        self.sec_audio = CollapsibleSection("Musik Audio (WAV / MP3)", is_expanded=True)
        a_lay = self.sec_audio.content_layout

        self.lbl_audio_status = QLabel("File: Belum ada file audio", self.sec_audio)
        self.lbl_audio_status.setStyleSheet("color: #8da4be; font-size: 11px;")
        a_lay.addWidget(self.lbl_audio_status)

        btn_row_a = QHBoxLayout()
        self.btn_load_audio = QPushButton("Pilih Audio", self.sec_audio)
        self.btn_load_audio.setStyleSheet("""
            QPushButton { background-color: #102235; color: #00e5ff; border: 1px solid #144060; border-radius: 4px; padding: 5px; font-weight: bold; font-size: 10px; }
            QPushButton:hover { background-color: #00e5ff; color: #080c14; }
        """)
        self.btn_load_audio.clicked.connect(self.request_load_audio.emit)
        btn_row_a.addWidget(self.btn_load_audio)

        self.btn_unload_audio = QPushButton("Hapus Audio", self.sec_audio)
        self.btn_unload_audio.setStyleSheet("""
            QPushButton { background-color: #24141d; color: #ff5252; border: 1px solid #501e28; border-radius: 4px; padding: 5px; font-weight: bold; font-size: 10px; }
            QPushButton:hover { background-color: #ff5252; color: #ffffff; }
        """)
        self.btn_unload_audio.clicked.connect(self.request_unload_audio.emit)
        btn_row_a.addWidget(self.btn_unload_audio)
        a_lay.addLayout(btn_row_a)

        # Audio Volume
        vol_row = QHBoxLayout()
        vol_row.addWidget(QLabel("Volume Audio:"))
        self.slider_audio_vol = NoScrollSlider(Qt.Orientation.Horizontal)
        self.slider_audio_vol.setRange(0, 100)
        self.slider_audio_vol.setValue(100)
        self.slider_audio_vol.valueChanged.connect(lambda v: self.audio_volume_changed.emit(v / 100.0))
        self.slider_audio_vol.valueChanged.connect(lambda v: self.lbl_audio_vol_val.setText(f"{v}%"))
        vol_row.addWidget(self.slider_audio_vol)
        self.lbl_audio_vol_val = QLabel("100%")
        self.lbl_audio_vol_val.setFixedWidth(40)
        vol_row.addWidget(self.lbl_audio_vol_val)
        a_lay.addLayout(vol_row)

        self.chk_audio_mute = QCheckBox("Mute Audio Musik", self.sec_audio)
        self.chk_audio_mute.toggled.connect(self.audio_mute_toggled.emit)
        a_lay.addWidget(self.chk_audio_mute)
        lay.addWidget(self.sec_audio)

        # 2. Section: Video Referensi (MP4)
        self.sec_video = CollapsibleSection("Video Referensi (MP4)", is_expanded=True)
        v_lay = self.sec_video.content_layout

        self.lbl_video_status = QLabel("File: Belum ada file video", self.sec_video)
        self.lbl_video_status.setStyleSheet("color: #8da4be; font-size: 11px;")
        v_lay.addWidget(self.lbl_video_status)

        btn_row_v = QHBoxLayout()
        self.btn_load_video = QPushButton("Pilih Video (MP4)", self.sec_video)
        self.btn_load_video.setStyleSheet("""
            QPushButton { background-color: #2b1235; color: #d500f9; border: 1px solid #5a1458; border-radius: 4px; padding: 5px; font-weight: bold; font-size: 10px; }
            QPushButton:hover { background-color: #d500f9; color: #ffffff; }
        """)
        self.btn_load_video.clicked.connect(self.request_load_video.emit)
        btn_row_v.addWidget(self.btn_load_video)

        self.btn_unload_video = QPushButton("Hapus Video", self.sec_video)
        self.btn_unload_video.setStyleSheet("""
            QPushButton { background-color: #24141d; color: #ff5252; border: 1px solid #501e28; border-radius: 4px; padding: 5px; font-weight: bold; font-size: 10px; }
            QPushButton:hover { background-color: #ff5252; color: #ffffff; }
        """)
        self.btn_unload_video.clicked.connect(self.request_unload_video.emit)
        btn_row_v.addWidget(self.btn_unload_video)
        v_lay.addLayout(btn_row_v)

        # Video Volume
        vvol_row = QHBoxLayout()
        vvol_row.addWidget(QLabel("Volume Video:"))
        self.slider_video_vol = NoScrollSlider(Qt.Orientation.Horizontal)
        self.slider_video_vol.setRange(0, 100)
        self.slider_video_vol.setValue(100)
        self.slider_video_vol.valueChanged.connect(lambda v: self.video_volume_changed.emit(v / 100.0))
        self.slider_video_vol.valueChanged.connect(lambda v: self.lbl_video_vol_val.setText(f"{v}%"))
        vvol_row.addWidget(self.slider_video_vol)
        self.lbl_video_vol_val = QLabel("100%")
        self.lbl_video_vol_val.setFixedWidth(40)
        vvol_row.addWidget(self.lbl_video_vol_val)
        v_lay.addLayout(vvol_row)

        self.chk_video_mute = QCheckBox("Mute Audio Video", self.sec_video)
        self.chk_video_mute.toggled.connect(self.video_mute_toggled.emit)
        v_lay.addWidget(self.chk_video_mute)

        self.chk_video_panel = QCheckBox("Tampilkan Panel Video Preview", self.sec_video)
        self.chk_video_panel.toggled.connect(self.video_preview_toggled.emit)
        v_lay.addWidget(self.chk_video_panel)
        lay.addWidget(self.sec_video)

        # 3. Section: Auto Beat Marking (Audio / Video Detector)
        self.sec_creative = CollapsibleSection("Auto Beat & Marking", is_expanded=True)
        c_lay = self.sec_creative.content_layout

        self.btn_auto_beat_marking = QPushButton("Auto Beat Marking...", self.sec_creative)
        self.btn_auto_beat_marking.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btn_auto_beat_marking.setToolTip("Deteksi ketukan beat musik dari Audio/Video untuk membuat Marking otomatis")
        self.btn_auto_beat_marking.setStyleSheet("""
            QPushButton { background-color: #102030; color: #00e5ff; border: 1px solid #1e5078; border-radius: 6px; padding: 7px 10px; font-weight: bold; font-size: 11px; }
            QPushButton:hover { background-color: #00e5ff; color: #081018; }
        """)
        self.btn_auto_beat_marking.clicked.connect(self.auto_sync_beats_requested.emit)
        c_lay.addWidget(self.btn_auto_beat_marking)

        lay.addWidget(self.sec_creative)
        lay.addStretch()

        self.stacked.addWidget(self.page_audio_video)

    def set_audio_video_state(self, audio_path: Optional[str] = None, audio_dur: float = 0.0, audio_vol: float = 1.0, audio_muted: bool = False,
                              video_path: Optional[str] = None, video_dur: float = 0.0, video_vol: float = 1.0, video_muted: bool = False, video_visible: bool = False):
        self.current_clip = None
        self.stacked.setCurrentIndex(2)

        if audio_path:
            afname = os.path.basename(audio_path)
            self.lbl_audio_status.setText(f"File: {afname} ({audio_dur:.1f}s)")
            self.lbl_audio_status.setStyleSheet("color: #00e5ff; font-weight: bold; font-size: 11px;")
        else:
            from ..core.i18n import tr as _tr
            self.lbl_audio_status.setText(_tr("File: Belum ada file audio", "File: No audio loaded"))
            self.lbl_audio_status.setStyleSheet("color: #8da4be; font-size: 11px;")

        self.slider_audio_vol.blockSignals(True)
        self.slider_audio_vol.setValue(int(round(audio_vol * 100)))
        self.lbl_audio_vol_val.setText(f"{int(round(audio_vol * 100))}%")
        self.slider_audio_vol.blockSignals(False)

        self.chk_audio_mute.blockSignals(True)
        self.chk_audio_mute.setChecked(audio_muted)
        self.chk_audio_mute.blockSignals(False)

        if video_path:
            vfname = os.path.basename(video_path)
            self.lbl_video_status.setText(f"File: {vfname} ({video_dur:.1f}s)")
            self.lbl_video_status.setStyleSheet("color: #d500f9; font-weight: bold; font-size: 11px;")
        else:
            from ..core.i18n import tr as _tr
            self.lbl_video_status.setText(_tr("File: Belum ada file video", "File: No video loaded"))
            self.lbl_video_status.setStyleSheet("color: #8da4be; font-size: 11px;")

        self.slider_video_vol.blockSignals(True)
        self.slider_video_vol.setValue(int(round(video_vol * 100)))
        self.lbl_video_vol_val.setText(f"{int(round(video_vol * 100))}%")
        self.slider_video_vol.blockSignals(False)

        self.chk_video_mute.blockSignals(True)
        self.chk_video_mute.setChecked(video_muted)
        self.chk_video_mute.blockSignals(False)

        self.chk_video_panel.blockSignals(True)
        self.chk_video_panel.setChecked(video_visible)
        self.chk_video_panel.blockSignals(False)

    def _build_text_accordion(self):
        self.sec_text = CollapsibleSection("Text Settings", is_expanded=True)
        lay = self.sec_text.content_layout

        # 1. Text Content
        row1 = QVBoxLayout()
        row1.addWidget(QLabel("Teks:"))
        self.input_text_content = QLineEdit()
        self.input_text_content.setPlaceholderText("Ketik teks di sini...")
        self.input_text_content.setStyleSheet("background-color: #0d1117; border: 1px solid #1f2637; border-radius: 4px; padding: 4px; color: #ffffff;")
        self.input_text_content.textChanged.connect(self._on_text_content_changed)
        row1.addWidget(self.input_text_content)
        lay.addLayout(row1)

        # 1b. Font Family Selector
        row_font = QVBoxLayout()
        row_font.addWidget(QLabel("Gaya Font:"))
        self.combo_text_font = NoScrollComboBox()
        self.combo_text_font.setStyleSheet("background-color: #0d1117; border: 1px solid #1f2637; border-radius: 4px; padding: 4px; color: #38f6ff;")
        font_options = [
            ("Arial Bold (Default)", "arialbd.ttf"),
            ("Impact (Heavy Block)", "impact.ttf"),
            ("Arial Black (Ultra Bold)", "ariblk.ttf"),
            ("Segoe UI Black (Modern)", "seguibl.ttf"),
            ("Consolas Bold (Tech Mono)", "consolab.ttf"),
            ("Courier New Bold (Retro LED)", "courbd.ttf"),
            ("Verdana Bold (Wide Clear)", "verdanab.ttf"),
            ("Trebuchet Bold (Dynamic)", "trebucbd.ttf"),
            ("Tahoma Bold (Compact)", "tahomabd.ttf"),
            ("Candara Bold (Sleek)", "candarab.ttf"),
            ("Georgia Bold (Classic Serif)", "georgiab.ttf"),
            ("Times New Roman Bold (Formal)", "timesbd.ttf"),
            ("Comic Sans Bold (Playful)", "comicbd.ttf"),
            ("Gabriola (Script / Kaligrafi)", "gabriola.ttf"),
        ]
        for f_label, f_file in font_options:
            self.combo_text_font.addItem(f_label, f_file)
        self.combo_text_font.currentIndexChanged.connect(self._on_text_font_changed)
        row_font.addWidget(self.combo_text_font)
        lay.addLayout(row_font)

        # 2. Font Size & Text Color
        row2 = QHBoxLayout()
        row2.addWidget(QLabel("Ukuran:"))
        self.spin_text_size = NoScrollSpinBox()
        self.spin_text_size.setRange(10, 150)
        self.spin_text_size.setValue(40)
        self.spin_text_size.valueChanged.connect(self._on_text_size_changed)
        row2.addWidget(self.spin_text_size)

        row2.addWidget(QLabel("Warna:"))
        self.btn_text_color = QPushButton("#00E5FF")
        self.btn_text_color.setFixedWidth(70)
        self.btn_text_color.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btn_text_color.clicked.connect(self._pick_text_color)
        row2.addWidget(self.btn_text_color)
        lay.addLayout(row2)

        # 3. Motion Mode
        row3 = QVBoxLayout()
        row3.addWidget(QLabel("Animasi Gerak:"))
        self.combo_text_anim = NoScrollComboBox()
        self.combo_text_anim.setStyleSheet("background-color: #0d1117; border: 1px solid #1f2637; border-radius: 4px; padding: 4px; color: #00e5ff;")
        self.combo_text_anim.addItem("Geser Kiri -> Kanan", "scroll_left_right")
        self.combo_text_anim.addItem("Geser Kanan -> Kiri", "scroll_right_left")
        self.combo_text_anim.addItem("Geser Atas -> Bawah", "scroll_top_bottom")
        self.combo_text_anim.addItem("Geser Bawah -> Atas", "scroll_bottom_top")
        self.combo_text_anim.addItem("Mengelilingi Ujung/Tengah Payung (Ring)", "umbrella_ring")
        self.combo_text_anim.addItem("Diam / Statis (Posisi Bebas X/Y)", "static")
        self.combo_text_anim.currentIndexChanged.connect(self._on_text_anim_changed)
        row3.addWidget(self.combo_text_anim)
        lay.addLayout(row3)

        # 4. Ring Row Position (for umbrella ring mode)
        self.container_ring_row = QWidget()
        row4 = QHBoxLayout(self.container_ring_row)
        row4.setContentsMargins(0, 0, 0, 0)
        row4.addWidget(QLabel("Posisi Payung:"))
        self.slider_ring_row = NoScrollSlider(Qt.Orientation.Horizontal)
        self.slider_ring_row.setRange(0, 32)
        self.slider_ring_row.setValue(0)
        self.slider_ring_row.valueChanged.connect(self._on_text_ring_row_changed)
        row4.addWidget(self.slider_ring_row)
        self.lbl_ring_row_val = QLabel("Ujung (Row 0)")
        self.lbl_ring_row_val.setStyleSheet("color: #00e5ff; font-weight: bold;")
        row4.addWidget(self.lbl_ring_row_val)
        lay.addWidget(self.container_ring_row)

        # 5. Background Mode
        row5 = QVBoxLayout()
        row5.addWidget(QLabel("Mode Background:"))
        self.combo_text_bg = NoScrollComboBox()
        self.combo_text_bg.setStyleSheet("background-color: #0d1117; border: 1px solid #1f2637; border-radius: 4px; padding: 4px; color: #ffffff;")
        self.combo_text_bg.addItem("Transparent (Menimpa Layer Background)", "transparent")
        self.combo_text_bg.addItem("Solid Black", "solid_black")
        self.combo_text_bg.addItem("Solid Color", "solid_color")
        self.combo_text_bg.addItem("Rainbow Flow", "rainbow")
        self.combo_text_bg.addItem("Cyber Gradient", "gradient")
        self.combo_text_bg.currentIndexChanged.connect(self._on_text_bg_changed)
        row5.addWidget(self.combo_text_bg)
        lay.addLayout(row5)

        self.accordion_layout.addWidget(self.sec_text)

    def _build_image_anim_accordion(self):
        self.sec_image_anim = CollapsibleSection("Animasikan Gambar (Motion)", is_expanded=True)
        lay = self.sec_image_anim.content_layout

        row = QVBoxLayout()
        row.setSpacing(4)
        row.addWidget(QLabel("Efek Gerak Gambar / Logo:"))
        self.combo_image_anim = NoScrollComboBox()
        self.combo_image_anim.setStyleSheet(
            "background-color: #0d1117; border: 1px solid #1f2637; border-radius: 4px; padding: 5px; color: #00e5ff; font-weight: bold;"
        )
        self.combo_image_anim.addItem("Diam (Normal)", "none")
        self.combo_image_anim.addItem("✦ Pecahan → Nyatu Jadi Logo", "shatter_assemble")
        self.combo_image_anim.addItem("✦ Partikel → Nyatu Jadi Logo", "pixel_assemble")
        self.combo_image_anim.addItem("↻ Pecah ↔ Nyatu (Loop)", "shatter_cycle")
        self.combo_image_anim.addItem("→ Geser Masuk (Kiri → Kanan)", "slide_right")
        self.combo_image_anim.addItem("← Geser Masuk (Kanan → Kiri)", "slide_left")
        self.combo_image_anim.addItem("↓ Geser Turun (Atas → Bawah)", "slide_down")
        self.combo_image_anim.addItem("↑ Geser Naik (Bawah → Atas)", "slide_up")
        self.combo_image_anim.addItem("→ Jalan Kontinu (Kiri → Kanan)", "scroll_h")
        self.combo_image_anim.addItem("← Jalan Kontinu (Kanan → Kiri)", "scroll_h_rl")
        self.combo_image_anim.addItem("↓ Jalan Kontinu (Atas → Bawah)", "scroll_v_down")
        self.combo_image_anim.addItem("↑ Jalan Kontinu (Bawah → Atas)", "scroll_v_up")
        self.combo_image_anim.addItem("⊕ Zoom In (Kecil → Penuh)", "zoom_in")
        self.combo_image_anim.addItem("⊖ Zoom Out (Besar → Normal)", "zoom_out")
        self.combo_image_anim.addItem("◈ Ken Burns (Zoom & Float Halus)", "ken_burns")
        self.combo_image_anim.addItem("⟲ Putar Masuk (Spin Reveal)", "spin_reveal")
        self.combo_image_anim.currentIndexChanged.connect(self._on_image_anim_changed)
        row.addWidget(self.combo_image_anim)

        lbl_tip = QLabel("Tip: Atur kecepatan animasi di slider Speed / Freq pada bagian Colors & Speed.")
        lbl_tip.setWordWrap(True)
        lbl_tip.setStyleSheet("color: #7b8ea6; font-size: 9px;")
        row.addWidget(lbl_tip)
        lay.addLayout(row)

        self.accordion_layout.addWidget(self.sec_image_anim)
        self.sec_image_anim.setVisible(False)

    @staticmethod
    def _is_geometric_clip(clip) -> bool:
        if not clip or getattr(clip, "asset_type", "") != "procedural":
            return False
        ap = (getattr(clip, "asset_path", "") or "").lower()
        return any(
            k in ap
            for k in (
                "geo_square",
                "geo_triangle",
                "geo_circle",
                "geo_hexagon",
                "laser_xbeam",
                "interactive_ripple",
                "beat_reactor",
            )
        )

    def _build_geo_fx_accordion(self):
        self.sec_geo_fx = CollapsibleSection("Geometric & Interactive FX", is_expanded=True)
        lay = self.sec_geo_fx.content_layout

        # Shape selector
        row_sh = QHBoxLayout()
        row_sh.setSpacing(6)
        lbl_sh = QLabel("Bentuk:")
        lbl_sh.setFixedWidth(74)
        row_sh.addWidget(lbl_sh)
        self.combo_geo_shape = NoScrollComboBox()
        self.combo_geo_shape.addItem("Kotak (Square)", "square")
        self.combo_geo_shape.addItem("Segitiga (Triangle)", "triangle")
        self.combo_geo_shape.addItem("Bulat (Circle)", "circle")
        self.combo_geo_shape.addItem("Hexagon (Prism)", "hexagon")
        self.combo_geo_shape.addItem("Mix Berubah-ubah", "mixed")
        self.combo_geo_shape.currentIndexChanged.connect(self._on_geo_shape_changed)
        row_sh.addWidget(self.combo_geo_shape, 1)
        lay.addLayout(row_sh)

        # Echo / Wave Count slider (1..8)
        row_echo = QHBoxLayout()
        row_echo.setSpacing(6)
        lbl_ec = QLabel("Jumlah Echo:")
        lbl_ec.setFixedWidth(74)
        row_echo.addWidget(lbl_ec)
        self.slider_geo_echo = NoScrollSlider(Qt.Orientation.Horizontal)
        self.slider_geo_echo.setRange(1, 8)
        self.slider_geo_echo.setValue(4)
        self.slider_geo_echo.valueChanged.connect(self._on_geo_echo_changed)
        row_echo.addWidget(self.slider_geo_echo, 1)
        self.lbl_geo_echo_val = QLabel("4x")
        self.lbl_geo_echo_val.setFixedWidth(34)
        self.lbl_geo_echo_val.setAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
        self.lbl_geo_echo_val.setStyleSheet("color: #38bdf8; font-weight: 700;")
        row_echo.addWidget(self.lbl_geo_echo_val)
        lay.addLayout(row_echo)

        # Tilt / Angle slider (-180..180 deg) + Reset button
        row_tilt = QHBoxLayout()
        row_tilt.setSpacing(6)
        lbl_tl = QLabel("Kemiringan:")
        lbl_tl.setFixedWidth(74)
        row_tilt.addWidget(lbl_tl)
        self.slider_geo_tilt = NoScrollSlider(Qt.Orientation.Horizontal)
        self.slider_geo_tilt.setRange(-180, 180)
        self.slider_geo_tilt.setValue(0)
        self.slider_geo_tilt.valueChanged.connect(self._on_geo_tilt_changed)
        row_tilt.addWidget(self.slider_geo_tilt, 1)
        self.lbl_geo_tilt_val = QLabel("0°")
        self.lbl_geo_tilt_val.setFixedWidth(36)
        self.lbl_geo_tilt_val.setAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
        self.lbl_geo_tilt_val.setStyleSheet("color: #c084fc; font-weight: 700;")
        row_tilt.addWidget(self.lbl_geo_tilt_val)
        self.btn_geo_tilt_reset = QPushButton("0°")
        self.btn_geo_tilt_reset.setFixedSize(26, 20)
        self.btn_geo_tilt_reset.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btn_geo_tilt_reset.clicked.connect(self._on_geo_tilt_reset)
        row_tilt.addWidget(self.btn_geo_tilt_reset)
        lay.addLayout(row_tilt)

        self.chk_geo_random_tilt = QCheckBox("Random Kemiringan per Gelombang")
        self.chk_geo_random_tilt.setStyleSheet("color: #c084fc; font-weight: 600; font-size: 11px;")
        self.chk_geo_random_tilt.toggled.connect(self._on_geo_random_tilt_toggled)
        lay.addWidget(self.chk_geo_random_tilt)

        # Interactive Epicenter XY Touch Pad
        pad_hdr = QHBoxLayout()
        self.lbl_geo_pad = QLabel("Pusat Interaktif (Klik / Geser): 50%, 50%")
        self.lbl_geo_pad.setStyleSheet("color: #8fa5c4; font-size: 10px; font-weight: 600;")
        pad_hdr.addWidget(self.lbl_geo_pad)
        pad_hdr.addStretch()
        self.btn_geo_center_reset = QPushButton("Center")
        self.btn_geo_center_reset.setFixedHeight(19)
        self.btn_geo_center_reset.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btn_geo_center_reset.clicked.connect(self._on_geo_center_reset)
        pad_hdr.addWidget(self.btn_geo_center_reset)
        lay.addLayout(pad_hdr)

        self.touch_geo_pad = InteractiveTouchPad()
        self.touch_geo_pad.center_changed.connect(self._on_geo_center_changed)
        lay.addWidget(self.touch_geo_pad)

        self.chk_geo_auto_hop = QCheckBox("Auto-Random Titik Sentuh")
        self.chk_geo_auto_hop.setStyleSheet("color: #00e5ff; font-weight: 600; font-size: 11px;")
        self.chk_geo_auto_hop.toggled.connect(self._on_geo_auto_hop_toggled)
        lay.addWidget(self.chk_geo_auto_hop)

        self.btn_geo_go_colors = QPushButton("Edit Warna (Recolor) & Speed →")
        self.btn_geo_go_colors.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btn_geo_go_colors.setStyleSheet(
            "QPushButton { background: #10253a; color: #38bdf8; border: 1px solid #24527a; border-radius: 5px; "
            "padding: 5px; font-size: 10.5px; font-weight: 700; } "
            "QPushButton:hover { border-color: #38bdf8; color: #ffffff; }"
        )
        self.btn_geo_go_colors.clicked.connect(lambda: self.set_inspector_tab(1))
        lay.addWidget(self.btn_geo_go_colors)

        self.accordion_layout.addWidget(self.sec_geo_fx)
        self.sec_geo_fx.setVisible(False)

    def _on_geo_shape_changed(self):
        sh = self.combo_geo_shape.currentData()
        if not sh:
            return
        targets = self._get_target_clips()
        if not targets:
            return
        self._push_undo_snapshot()
        for c in targets:
            c.geo_shape = str(sh)
        self.property_changed.emit()

    def _on_geo_echo_changed(self, val: int):
        v = max(1, min(8, int(val)))
        self.lbl_geo_echo_val.setText(f"{v}x")
        targets = self._get_target_clips()
        for c in targets:
            c.geo_echo = v
        if targets:
            self.property_changed.emit()

    def _on_geo_tilt_changed(self, deg: int):
        d = int(deg)
        self.lbl_geo_tilt_val.setText(f"{d}°")
        targets = self._get_target_clips()
        for c in targets:
            c.geo_tilt = float(d)
        if targets:
            self.property_changed.emit()

    def _on_geo_tilt_reset(self):
        self._push_undo_snapshot()
        self.slider_geo_tilt.setValue(0)

    def _on_geo_random_tilt_toggled(self, checked: bool):
        targets = self._get_target_clips()
        if not targets:
            return
        self._push_undo_snapshot()
        for c in targets:
            c.geo_random_tilt = bool(checked)
        self.property_changed.emit()

    @staticmethod
    def _format_geo_pad_text(cx: float, cy: float) -> str:
        from ..core.i18n import get_language
        prefix = "Touch Origin (Click / Drag):" if get_language() == "en" else "Pusat Interaktif (Klik / Geser):"
        return f"{prefix} {int(round(cx * 100))}%, {int(round(cy * 100))}%"

    def _on_geo_center_changed(self, cx: float, cy: float):
        self.lbl_geo_pad.setText(self._format_geo_pad_text(cx, cy))
        targets = self._get_target_clips()
        for c in targets:
            c.geo_center_x = float(cx)
            c.geo_center_y = float(cy)
        if targets:
            self.property_changed.emit()

    def _on_geo_center_reset(self):
        self._push_undo_snapshot()
        self.touch_geo_pad.set_center(0.5, 0.5)
        self._on_geo_center_changed(0.5, 0.5)

    def _on_geo_auto_hop_toggled(self, checked: bool):
        targets = self._get_target_clips()
        if not targets:
            return
        self._push_undo_snapshot()
        for c in targets:
            c.geo_auto_hop = bool(checked)
        self.property_changed.emit()

    def _build_sizing_accordion(self):
        self.sec_sizing = CollapsibleSection("Sizing", is_expanded=True)
        lay = self.sec_sizing.content_layout

        # Repeats (hidden for video / [CANVAS] clips where looping repeats isn't applicable)
        self.row_repeats_w = QWidget()
        row1 = QHBoxLayout(self.row_repeats_w)
        row1.setContentsMargins(0, 0, 0, 0)
        row1.addWidget(QLabel("Repeats:"))
        self.spin_repeats = NoScrollDoubleSpinBox()
        self.spin_repeats.setRange(0.01, 500.0)
        self.spin_repeats.setValue(1.0)
        self.spin_repeats.valueChanged.connect(self._on_repeats_changed)
        row1.addWidget(self.spin_repeats)
        lay.addWidget(self.row_repeats_w)

        # Scale All (Uniform scaling for both X and Y)
        row_sall = QHBoxLayout()
        row_sall.addWidget(QLabel("Scale All:"))
        self.slider_scale_all = NoScrollSlider(Qt.Orientation.Horizontal)
        self.slider_scale_all.setRange(10, 500) # 0.1x to 5.0x
        self.slider_scale_all.setValue(100)
        self.slider_scale_all.valueChanged.connect(self._on_scale_all_changed)
        row_sall.addWidget(self.slider_scale_all)

        self.spin_scale_all = NoScrollDoubleSpinBox()
        self.spin_scale_all.setRange(0.1, 5.0)
        self.spin_scale_all.setSingleStep(0.1)
        self.spin_scale_all.setValue(1.0)
        self.spin_scale_all.setFixedWidth(66)
        self.spin_scale_all.valueChanged.connect(self._on_scale_all_spin_changed)
        row_sall.addWidget(self.spin_scale_all)
        lay.addLayout(row_sall)

        # Scale X Slider + SpinBox
        row_sx = QHBoxLayout()
        row_sx.addWidget(QLabel("Scale X:"))
        self.slider_scale_x = NoScrollSlider(Qt.Orientation.Horizontal)
        self.slider_scale_x.setRange(5, 1000) # 0.05x to 10.0x
        self.slider_scale_x.setValue(100)
        self.slider_scale_x.valueChanged.connect(self._on_scale_x_changed)
        row_sx.addWidget(self.slider_scale_x)

        self.spin_scale_x = NoScrollDoubleSpinBox()
        self.spin_scale_x.setRange(0.05, 10.0)
        self.spin_scale_x.setSingleStep(0.1)
        self.spin_scale_x.setValue(1.0)
        self.spin_scale_x.setFixedWidth(66)
        self.spin_scale_x.valueChanged.connect(self._on_scale_x_spin_changed)
        row_sx.addWidget(self.spin_scale_x)
        lay.addLayout(row_sx)

        # Scale Y Slider + SpinBox
        row_sy = QHBoxLayout()
        row_sy.addWidget(QLabel("Scale Y:"))
        self.slider_scale_y = NoScrollSlider(Qt.Orientation.Horizontal)
        self.slider_scale_y.setRange(5, 1000) # 0.05x to 10.0x
        self.slider_scale_y.setValue(100)
        self.slider_scale_y.valueChanged.connect(self._on_scale_y_changed)
        row_sy.addWidget(self.slider_scale_y)

        self.spin_scale_y = NoScrollDoubleSpinBox()
        self.spin_scale_y.setRange(0.05, 10.0)
        self.spin_scale_y.setSingleStep(0.1)
        self.spin_scale_y.setValue(1.0)
        self.spin_scale_y.setFixedWidth(66)
        self.spin_scale_y.valueChanged.connect(self._on_scale_y_spin_changed)
        row_sy.addWidget(self.spin_scale_y)
        lay.addLayout(row_sy)

        # Backward compatibility alias
        self.slider_scale = self.slider_scale_x
        self.lbl_scale_val = QLabel("1.0")

        # Spacing Slider
        self.row_spacing_w = QWidget()
        row3 = QHBoxLayout(self.row_spacing_w)
        row3.setContentsMargins(0, 0, 0, 0)
        row3.addWidget(QLabel("Spacing:"))
        self.slider_spacing = NoScrollSlider(Qt.Orientation.Horizontal)
        self.slider_spacing.setRange(0, 50)
        self.slider_spacing.setValue(0)
        self.slider_spacing.valueChanged.connect(self._on_spacing_changed)
        row3.addWidget(self.slider_spacing)
        self.lbl_spacing_val = QLabel("0")
        row3.addWidget(self.lbl_spacing_val)
        lay.addWidget(self.row_spacing_w)

        # Repeat V Slider
        self.row_repeat_v_w = QWidget()
        row4 = QHBoxLayout(self.row_repeat_v_w)
        row4.setContentsMargins(0, 0, 0, 0)
        row4.addWidget(QLabel("Repeat V:"))
        self.slider_repeat_v = NoScrollSlider(Qt.Orientation.Horizontal)
        self.slider_repeat_v.setRange(1, 10)
        self.slider_repeat_v.setValue(1)
        self.slider_repeat_v.valueChanged.connect(self._on_repeat_v_changed)
        row4.addWidget(self.slider_repeat_v)
        self.lbl_repeat_v_val = QLabel("1")
        row4.addWidget(self.lbl_repeat_v_val)
        lay.addWidget(self.row_repeat_v_w)

        self.accordion_layout.addWidget(self.sec_sizing)

    def _build_transformations_accordion(self):
        self.sec_transform = CollapsibleSection("Transformations", is_expanded=False)
        lay = self.sec_transform.content_layout

        row1 = QHBoxLayout()
        row1.addWidget(QLabel("Rotation:"))
        self.spin_rot = NoScrollSpinBox()
        self.spin_rot.setRange(0, 360)
        self.spin_rot.setSingleStep(90)
        self.spin_rot.valueChanged.connect(self._on_prop_modified)
        row1.addWidget(self.spin_rot)
        lay.addLayout(row1)

        # Shift X (Offset X)
        row_x = QHBoxLayout()
        row_x.addWidget(QLabel("Shift X:"))
        self.slider_shift_x = NoScrollSlider(Qt.Orientation.Horizontal)
        self.slider_shift_x.setRange(-1000, 1000)
        self.slider_shift_x.setValue(0)
        self.slider_shift_x.valueChanged.connect(self._on_shift_x_slider_changed)
        row_x.addWidget(self.slider_shift_x)

        self.spin_shift_x = NoScrollSpinBox()
        self.spin_shift_x.setRange(-9999, 9999)
        self.spin_shift_x.setValue(0)
        self.spin_shift_x.setFixedWidth(70)
        self.spin_shift_x.valueChanged.connect(self._on_shift_x_spin_changed)
        row_x.addWidget(self.spin_shift_x)
        lay.addLayout(row_x)

        # Shift Y (Offset Y)
        row_y = QHBoxLayout()
        row_y.addWidget(QLabel("Shift Y:"))
        self.slider_shift_y = NoScrollSlider(Qt.Orientation.Horizontal)
        self.slider_shift_y.setRange(-1000, 1000)
        self.slider_shift_y.setValue(0)
        self.slider_shift_y.valueChanged.connect(self._on_shift_y_slider_changed)
        row_y.addWidget(self.slider_shift_y)

        self.spin_shift_y = NoScrollSpinBox()
        self.spin_shift_y.setRange(-9999, 9999)
        self.spin_shift_y.setValue(0)
        self.spin_shift_y.setFixedWidth(70)
        self.spin_shift_y.valueChanged.connect(self._on_shift_y_spin_changed)
        row_y.addWidget(self.spin_shift_y)
        lay.addLayout(row_y)

        row2 = QHBoxLayout()
        self.chk_flip_h = QCheckBox("Flip Horizontal")
        self.chk_flip_h.toggled.connect(self._on_flip_h_toggled)
        row2.addWidget(self.chk_flip_h)

        self.chk_flip_v = QCheckBox("Flip Vertical")
        self.chk_flip_v.toggled.connect(self._on_flip_v_toggled)
        row2.addWidget(self.chk_flip_v)
        lay.addLayout(row2)

        self.accordion_layout.addWidget(self.sec_transform)

    def _build_colors_speed_accordion(self):
        self.sec_colors_speed = CollapsibleSection("Colors & Speed", is_expanded=True)
        lay = self.sec_colors_speed.content_layout

        # Color Pickers & Palettes container (hidden automatically for [CANVAS] clips)
        self.color_pickers_box = QWidget()
        cp_lay = QVBoxLayout(self.color_pickers_box)
        cp_lay.setContentsMargins(0, 0, 0, 0)
        cp_lay.setSpacing(6)

        # Recolor Checkbox (for Animations / Images / Presets)
        self.chk_recolor_anim = QCheckBox("Recolor (Duo-Tone)")
        self.chk_recolor_anim.setStyleSheet("color: #00e5ff; font-weight: bold; font-size: 11px;")
        self.chk_recolor_anim.toggled.connect(self._on_recolor_toggled)
        cp_lay.addWidget(self.chk_recolor_anim)

        # Row 1: Color 1 (Start / Main Color)
        row1 = QHBoxLayout()
        row1.addWidget(QLabel("Color 1 (Start/Main):"))
        self.btn_color1 = QPushButton("#00E5FF")
        self.btn_color1.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btn_color1.setFixedSize(68, 21)
        self.btn_color1.clicked.connect(self._pick_color1)
        row1.addWidget(self.btn_color1)
        cp_lay.addLayout(row1)

        # Row 2: Color 2 (End / Gradient Color)
        row2 = QHBoxLayout()
        row2.addWidget(QLabel("Color 2 (End/Second):"))
        self.btn_color2 = QPushButton("#D500F9")
        self.btn_color2.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btn_color2.setFixedSize(68, 21)
        self.btn_color2.clicked.connect(self._pick_color2)
        row2.addWidget(self.btn_color2)
        cp_lay.addLayout(row2)

        # Quick Color Palette Bar (Built-in + User Custom Saved Palettes)
        pal_hdr = QHBoxLayout()
        lbl_pal = QLabel("Quick Palette:")
        lbl_pal.setStyleSheet("color: #8fa5c4; font-size: 10px; font-weight: 600;")
        pal_hdr.addWidget(lbl_pal)
        pal_hdr.addStretch()
        self.btn_save_palette = QPushButton("+ Save Preset")
        self.btn_save_palette.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btn_save_palette.setFixedHeight(20)
        self.btn_save_palette.setToolTip("Simpan kombinasi Color 1 & Color 2 saat ini menjadi preset palet pribadi")
        self.btn_save_palette.setStyleSheet(
            "QPushButton { background:#111930; color:#38f6ff; border:1px solid #2c3e6b; border-radius:4px; "
            "padding:1px 6px; font-size:9px; font-weight:600; } "
            "QPushButton:hover { border-color:#e040fb; color:#ffffff; }"
        )
        self.btn_save_palette.clicked.connect(self._on_save_custom_palette)
        pal_hdr.addWidget(self.btn_save_palette)
        cp_lay.addLayout(pal_hdr)

        self.palette_grid_widget = QWidget()
        self.palette_grid = QVBoxLayout(self.palette_grid_widget)
        self.palette_grid.setContentsMargins(0, 0, 0, 2)
        self.palette_grid.setSpacing(4)
        cp_lay.addWidget(self.palette_grid_widget)
        self._refresh_quick_palettes()
        lay.addWidget(self.color_pickers_box)

        # Row 3: Animation Speed / Frequency Slider (0.1x to 5.0x)
        def _mk_row_lbl(txt: str) -> QLabel:
            lb = QLabel(txt)
            lb.setFixedWidth(86)
            return lb

        def _mk_val_lbl(txt: str, col: str) -> QLabel:
            lb = QLabel(txt)
            lb.setFixedWidth(40)
            lb.setAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
            lb.setStyleSheet(f"color: {col}; font-weight: 700; font-size: 10.5px; font-family: 'JetBrains Mono', Consolas, monospace;")
            return lb

        row3 = QHBoxLayout()
        row3.setSpacing(6)
        row3.addWidget(_mk_row_lbl("Speed / Freq:"))
        self.slider_speed = NoScrollSlider(Qt.Orientation.Horizontal)
        self.slider_speed.setRange(10, 500) # 0.1x to 5.0x
        self.slider_speed.setValue(100)     # 1.0x
        self.slider_speed.valueChanged.connect(self._on_speed_slider_changed)
        row3.addWidget(self.slider_speed, 1)
        self.lbl_speed_val = _mk_val_lbl("1.0x", "#00e676")
        row3.addWidget(self.lbl_speed_val)
        lay.addLayout(row3)

        # Hue Shift Slider (0..360 deg real-time spectrum shift)
        row_hue = QHBoxLayout()
        row_hue.setSpacing(6)
        row_hue.addWidget(_mk_row_lbl("Hue Shift:"))
        self.slider_hue_shift = NoScrollSlider(Qt.Orientation.Horizontal)
        self.slider_hue_shift.setRange(0, 360)
        self.slider_hue_shift.setValue(0)
        self.slider_hue_shift.valueChanged.connect(self._on_hue_shift_changed)
        row_hue.addWidget(self.slider_hue_shift, 1)
        self.lbl_hue_val = _mk_val_lbl("0°", "#f042ff")
        row_hue.addWidget(self.lbl_hue_val)
        lay.addLayout(row_hue)

        # Strobe / Flash (Hz) — active for BOTH regular & [CANVAS] clips!
        self.chk_strobe = QCheckBox("Strobe Flash")
        self.chk_strobe.setStyleSheet("color: #ffca28; font-weight: 600; font-size: 10.5px;")
        self.chk_strobe.toggled.connect(self._on_strobe_toggled)
        lay.addWidget(self.chk_strobe)

        row_st = QHBoxLayout()
        row_st.setSpacing(6)
        row_st.addWidget(_mk_row_lbl("Strobe Rate:"))
        self.slider_strobe_hz = NoScrollSlider(Qt.Orientation.Horizontal)
        self.slider_strobe_hz.setRange(1, 25)
        self.slider_strobe_hz.setValue(8)
        self.slider_strobe_hz.valueChanged.connect(self._on_strobe_hz_changed)
        row_st.addWidget(self.slider_strobe_hz, 1)
        self.lbl_strobe_val = _mk_val_lbl("8 Hz", "#ffca28")
        row_st.addWidget(self.lbl_strobe_val)
        lay.addLayout(row_st)

        # Audio Reactive FX container (hidden on [CANVAS] clips)
        self.audio_reactive_box = QWidget()
        ar_lay = QVBoxLayout(self.audio_reactive_box)
        ar_lay.setContentsMargins(0, 0, 0, 0)
        ar_lay.setSpacing(6)

        self.chk_audio_reactive = QCheckBox("Audio Reactive")
        self.chk_audio_reactive.setToolTip("Kecerahan LED otomatis mengikuti dinamika bass & high notes musik (0% - 100%).")
        self.chk_audio_reactive.setStyleSheet("color: #38f6ff; font-weight: 600; font-size: 10.5px;")
        self.chk_audio_reactive.toggled.connect(self._on_audio_reactive_toggled)
        ar_lay.addWidget(self.chk_audio_reactive)

        row_ar = QHBoxLayout()
        row_ar.setSpacing(6)
        row_ar.addWidget(_mk_row_lbl("Response:"))
        self.slider_ar_strength = NoScrollSlider(Qt.Orientation.Horizontal)
        self.slider_ar_strength.setRange(0, 100)
        self.slider_ar_strength.setValue(85)
        self.slider_ar_strength.valueChanged.connect(self._on_ar_strength_changed)
        row_ar.addWidget(self.slider_ar_strength, 1)
        self.lbl_ar_val = _mk_val_lbl("85%", "#e040fb")
        row_ar.addWidget(self.lbl_ar_val)
        ar_lay.addLayout(row_ar)
        lay.addWidget(self.audio_reactive_box)

        self.accordion_layout.addWidget(self.sec_colors_speed)

    def _build_adjustments_accordion(self):
        self.sec_adjust = CollapsibleSection("Adjustments", is_expanded=True)
        lay = self.sec_adjust.content_layout

        def _mk_adj_lbl(txt: str) -> QLabel:
            lb = QLabel(txt)
            lb.setFixedWidth(86)
            return lb

        def _mk_adj_val(txt: str, col: str) -> QLabel:
            lb = QLabel(txt)
            lb.setFixedWidth(40)
            lb.setAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
            lb.setStyleSheet(f"color: {col}; font-weight: 700; font-size: 10.5px; font-family: 'JetBrains Mono', Consolas, monospace;")
            return lb

        # Brightness Slider
        row1 = QHBoxLayout()
        row1.setSpacing(6)
        row1.addWidget(_mk_adj_lbl("Brightness:"))
        self.slider_bright = NoScrollSlider(Qt.Orientation.Horizontal)
        self.slider_bright.setRange(0, 100)
        self.slider_bright.setValue(100)
        self.slider_bright.valueChanged.connect(self._on_brightness_changed)
        row1.addWidget(self.slider_bright, 1)
        self.lbl_bright_val = _mk_adj_val("100%", "#38bdf8")
        row1.addWidget(self.lbl_bright_val)
        lay.addLayout(row1)

        # Saturation Slider (0% grayscale .. 100% normal .. 200% vivid)
        row_sat = QHBoxLayout()
        row_sat.setSpacing(6)
        row_sat.addWidget(_mk_adj_lbl("Saturasi:"))
        self.slider_sat = NoScrollSlider(Qt.Orientation.Horizontal)
        self.slider_sat.setRange(0, 200)
        self.slider_sat.setValue(100)
        self.slider_sat.setToolTip("Atur kepekatan warna (0% Hitam-Putih, 100% Normal, 200% Sangat Pekat)")
        self.slider_sat.valueChanged.connect(self._on_saturation_changed)
        row_sat.addWidget(self.slider_sat, 1)
        self.lbl_sat_val = _mk_adj_val("100%", "#a78bfa")
        row_sat.addWidget(self.lbl_sat_val)
        lay.addLayout(row_sat)

        # Gamma Correction Slider (Default 2.2)
        row2 = QHBoxLayout()
        row2.setSpacing(6)
        row2.addWidget(_mk_adj_lbl("Gamma:"))
        self.slider_gamma = NoScrollSlider(Qt.Orientation.Horizontal)
        self.slider_gamma.setObjectName("magentaSlider")
        self.slider_gamma.setRange(5, 30) # 0.5 to 3.0
        self.slider_gamma.setValue(22)    # 2.2
        self.slider_gamma.valueChanged.connect(self._on_gamma_changed)
        row2.addWidget(self.slider_gamma, 1)
        self.lbl_gamma_val = _mk_adj_val("2.2", "#e879f9")
        row2.addWidget(self.lbl_gamma_val)
        lay.addLayout(row2)

        # Auto Fade In / Fade Out (ON/OFF per clip, default OFF)
        self.chk_auto_fade = QCheckBox("Auto Fade In / Fade Out")
        self.chk_auto_fade.setToolTip("Aktifkan transisi masuk & keluar halus otomatis pada klip ini (Default OFF)")
        self.chk_auto_fade.setStyleSheet("color: #38f6ff; font-weight: 600; font-size: 10.5px;")
        self.chk_auto_fade.toggled.connect(self._on_auto_fade_toggled)
        lay.addWidget(self.chk_auto_fade)

        row_fade = QHBoxLayout()
        row_fade.setSpacing(6)
        row_fade.addWidget(QLabel("In:"))
        self.spin_fade_in = NoScrollDoubleSpinBox()
        self.spin_fade_in.setRange(0.0, 10.0)
        self.spin_fade_in.setSingleStep(0.1)
        self.spin_fade_in.setValue(0.5)
        self.spin_fade_in.setSuffix(" s")
        self.spin_fade_in.setFixedWidth(74)
        self.spin_fade_in.valueChanged.connect(self._on_fade_dur_changed)
        row_fade.addWidget(self.spin_fade_in)

        row_fade.addSpacing(6)
        row_fade.addWidget(QLabel("Out:"))
        self.spin_fade_out = NoScrollDoubleSpinBox()
        self.spin_fade_out.setRange(0.0, 10.0)
        self.spin_fade_out.setSingleStep(0.1)
        self.spin_fade_out.setValue(0.5)
        self.spin_fade_out.setSuffix(" s")
        self.spin_fade_out.setFixedWidth(74)
        self.spin_fade_out.valueChanged.connect(self._on_fade_dur_changed)
        row_fade.addWidget(self.spin_fade_out)
        row_fade.addStretch()
        lay.addLayout(row_fade)

        # Reverse Playback (Putar Mundur) for MP4 / GIF / Procedural
        self.chk_reverse = QCheckBox("Putar Mundur (Reverse)")
        self.chk_reverse.setToolTip("Memutar balik arah animasi / video MP4 / GIF (keren untuk efek build-up)")
        self.chk_reverse.setStyleSheet("color: #c084fc; font-weight: 600;")
        self.chk_reverse.toggled.connect(self._on_reverse_toggled)
        lay.addWidget(self.chk_reverse)

        self.accordion_layout.addWidget(self.sec_adjust)

    def _build_stabilize_accordion(self):
        self.sec_warp = CollapsibleSection("Stabilize & Warp", is_expanded=False)
        lay = self.sec_warp.content_layout

        row1 = QHBoxLayout()
        row1.addWidget(QLabel("POV Stretch:"))
        self.slider_pov = NoScrollSlider(Qt.Orientation.Horizontal)
        self.slider_pov.setRange(50, 200) # 0.5x to 2.0x
        self.slider_pov.setValue(100)     # 1.0x
        self.slider_pov.valueChanged.connect(self._on_pov_slider_changed)
        row1.addWidget(self.slider_pov)
        self.lbl_pov_val = QLabel("1.0x")
        self.lbl_pov_val.setStyleSheet("color: #00e5ff; font-weight: bold; font-family: monospace;")
        row1.addWidget(self.lbl_pov_val)
        lay.addLayout(row1)

        self.accordion_layout.addWidget(self.sec_warp)

    def _build_master_tab_card(self):
        """Tab 3 (Master) focused panel: Master Dimmer, Blackout preset & Clip Timing."""
        self.card_master_insp = QFrame(self.accordion_container)
        self.card_master_insp.setObjectName("inspectorMasterCard")
        self.card_master_insp.setStyleSheet("""
            QFrame#inspectorMasterCard {
                background-color: #101727;
                border: 1px solid #203152;
                border-radius: 8px;
            }
            QFrame#inspectorMasterCard QLabel {
                background: transparent;
                border: none;
            }
        """)
        mlay = QVBoxLayout(self.card_master_insp)
        mlay.setContentsMargins(10, 10, 10, 10)
        mlay.setSpacing(8)

        lbl_m_hdr = QLabel("✦ Master Stage Dimmer", self.card_master_insp)
        lbl_m_hdr.setStyleSheet("color: #38bdf8; font-weight: 700; font-size: 11px;")
        mlay.addWidget(lbl_m_hdr)

        d_row = QHBoxLayout()
        d_row.setSpacing(6)
        self.slider_insp_dimmer = NoScrollSlider(Qt.Orientation.Horizontal, self.card_master_insp)
        self.slider_insp_dimmer.setRange(0, 100)
        self.slider_insp_dimmer.setValue(100)
        self.slider_insp_dimmer.valueChanged.connect(self._on_insp_dimmer_changed)
        d_row.addWidget(self.slider_insp_dimmer, 1)

        self.lbl_insp_dimmer = QLabel("100%", self.card_master_insp)
        self.lbl_insp_dimmer.setFixedWidth(36)
        self.lbl_insp_dimmer.setAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
        self.lbl_insp_dimmer.setStyleSheet("color: #eef6ff; font-weight: 700; font-family: 'JetBrains Mono', Consolas, monospace; font-size: 10.5px;")
        d_row.addWidget(self.lbl_insp_dimmer)
        mlay.addLayout(d_row)

        preset_row = QHBoxLayout()
        preset_row.setSpacing(4)
        for p_pct, p_txt in [(100, "100%"), (75, "75%"), (50, "50%"), (0, "Blackout")]:
            pb = QPushButton(p_txt, self.card_master_insp)
            pb.setCursor(Qt.CursorShape.PointingHandCursor)
            is_bo = (p_pct == 0)
            pb.setStyleSheet(f"""
                QPushButton {{
                    background-color: {'#2a1222' if is_bo else '#141d30'};
                    color: {'#fb7185' if is_bo else '#b8cbe5'};
                    border: 1px solid {'#5e2040' if is_bo else '#263756'};
                    border-radius: 5px;
                    padding: 4px 5px;
                    font-size: 9.5px;
                    font-weight: 700;
                }}
                QPushButton:hover {{
                    border-color: {'#f43f5e' if is_bo else '#38bdf8'};
                    color: #ffffff;
                }}
            """)
            pb.clicked.connect(lambda checked=False, val=p_pct: self.slider_insp_dimmer.setValue(val))
            preset_row.addWidget(pb, 1)
        mlay.addLayout(preset_row)

        self.lbl_insp_clip_timing = QLabel("Durasi Klip: -", self.card_master_insp)
        self.lbl_insp_clip_timing.setWordWrap(True)
        self.lbl_insp_clip_timing.setStyleSheet(
            "color: #93acc9; font-size: 10px; font-family: 'JetBrains Mono', Consolas, monospace; padding-top: 4px;"
        )
        mlay.addWidget(self.lbl_insp_clip_timing)

        self.card_master_insp.setVisible(False)
        self.accordion_layout.addWidget(self.card_master_insp)

    def _build_canvas_wow_card(self):
        """Konsep C: Stage Motion FX Card shown at top of Clip tab for `[CANVAS]` clips."""
        self.card_canvas_wow = QFrame(self.accordion_container)
        self.card_canvas_wow.setObjectName("inspectorWowCard")
        self.card_canvas_wow.setStyleSheet("""
            QFrame#inspectorWowCard {
                background-color: #0d1428;
                border: 1px solid rgba(56, 189, 248, 0.45);
                border-radius: 9px;
            }
            QFrame#inspectorWowCard QLabel {
                background: transparent;
                border: none;
            }
        """)
        wlay = QVBoxLayout(self.card_canvas_wow)
        wlay.setContentsMargins(9, 8, 9, 9)
        wlay.setSpacing(6)

        hdr = QHBoxLayout()
        hdr.setSpacing(4)
        lbl_w = QLabel("✦ MOTION FX", self.card_canvas_wow)
        lbl_w.setStyleSheet("color: #38bdf8; font-weight: 800; font-size: 10.5px; letter-spacing: 0.4px;")
        hdr.addWidget(lbl_w)
        hdr.addStretch()
        self.lbl_wow_active = QLabel("MANUAL", self.card_canvas_wow)
        self.lbl_wow_active.setStyleSheet(
            "background-color: rgba(124, 58, 237, 0.25); color: #d8b4fe; "
            "border: 1px solid rgba(168, 85, 247, 0.5); border-radius: 6px; "
            "padding: 1px 6px; font-size: 9px; font-weight: 700;"
        )
        hdr.addWidget(self.lbl_wow_active)
        wlay.addLayout(hdr)

        pgrid = QGridLayout()
        pgrid.setContentsMargins(0, 0, 0, 0)
        pgrid.setSpacing(4)
        self._wow_preset_btns = {}
        preset_specs = [
            ("auto_fit", "⌖ Stage Fit", 0, 0),
            ("slow_zoom", "⊕ Cinema Zoom", 0, 1),
            ("sweep", "⇄ Horizon Pan", 1, 0),
            ("kaleido_spin", "↻ Vortex 360°", 1, 1),
            ("beat_pulse", "⚡ Pulse Zoom", 2, 0),
            ("clear", "↺ Reset", 2, 1),
        ]
        for pkey, plbl, pr, pc in preset_specs:
            btn = QPushButton(plbl, self.card_canvas_wow)
            btn.setCheckable(pkey != "clear")
            btn.setCursor(Qt.CursorShape.PointingHandCursor)
            is_pulse = (pkey == "beat_pulse")
            btn.setStyleSheet(f"""
                QPushButton {{
                    background-color: {'#161233' if is_pulse else '#111930'};
                    color: {'#f0abfc' if is_pulse else '#cbd5e1'};
                    border: 1px solid {'#7c3aed' if is_pulse else '#233554'};
                    border-radius: 6px;
                    padding: 4px 2px;
                    font-size: 9px;
                    font-weight: 700;
                }}
                QPushButton:hover {{
                    border-color: #38bdf8;
                    color: #ffffff;
                    background-color: #172544;
                }}
                QPushButton:checked {{
                    background: qlineargradient(x1:0,y1:0,x2:1,y2:0, stop:0 rgba(6,182,212,0.34), stop:1 rgba(168,85,247,0.38));
                    border-color: #38f6ff;
                    color: #ffffff;
                }}
            """)
            btn.clicked.connect(lambda checked=False, k=pkey: self.canvas_wow_preset_requested.emit(k))
            self._wow_preset_btns[pkey] = btn
            pgrid.addWidget(btn, pr, pc)
        wlay.addLayout(pgrid)

        z_row = QHBoxLayout()
        z_row.addWidget(QLabel("Scale:"))
        self.slider_canvas_zoom = NoScrollSlider(Qt.Orientation.Horizontal, self.card_canvas_wow)
        self.slider_canvas_zoom.setRange(25, 250)
        self.slider_canvas_zoom.setValue(100)
        self.slider_canvas_zoom.valueChanged.connect(self._emit_canvas_live_xform)
        z_row.addWidget(self.slider_canvas_zoom, 1)
        self.lbl_canvas_zoom = QLabel("100%", self.card_canvas_wow)
        self.lbl_canvas_zoom.setFixedWidth(36)
        self.lbl_canvas_zoom.setStyleSheet("color: #38bdf8; font-weight: 700; font-family: Consolas, monospace; font-size: 10px;")
        z_row.addWidget(self.lbl_canvas_zoom)
        wlay.addLayout(z_row)

        r_row = QHBoxLayout()
        r_row.addWidget(QLabel("Angle:"))
        self.slider_canvas_rot = NoScrollSlider(Qt.Orientation.Horizontal, self.card_canvas_wow)
        self.slider_canvas_rot.setRange(-180, 180)
        self.slider_canvas_rot.setValue(0)
        self.slider_canvas_rot.valueChanged.connect(self._emit_canvas_live_xform)
        r_row.addWidget(self.slider_canvas_rot, 1)
        self.lbl_canvas_rot = QLabel("0°", self.card_canvas_wow)
        self.lbl_canvas_rot.setFixedWidth(36)
        self.lbl_canvas_rot.setStyleSheet("color: #c084fc; font-weight: 700; font-family: Consolas, monospace; font-size: 10px;")
        r_row.addWidget(self.lbl_canvas_rot)
        wlay.addLayout(r_row)

        p_row = QHBoxLayout()
        p_row.addWidget(QLabel("Pulse Speed:"))
        self.slider_canvas_pulse = NoScrollSlider(Qt.Orientation.Horizontal, self.card_canvas_wow)
        self.slider_canvas_pulse.setRange(3, 60)  # 0.3x .. 6.0x (Hz)
        self.slider_canvas_pulse.setValue(20)     # 2.0x default
        self.slider_canvas_pulse.setToolTip("Atur kecepatan Pulse Zoom secara bebas (0.3x - 6.0x)")
        self.slider_canvas_pulse.valueChanged.connect(self._on_canvas_pulse_slider)
        p_row.addWidget(self.slider_canvas_pulse, 1)
        self.lbl_canvas_pulse = QLabel("2.0x", self.card_canvas_wow)
        self.lbl_canvas_pulse.setFixedWidth(36)
        self.lbl_canvas_pulse.setStyleSheet("color: #f0abfc; font-weight: 700; font-family: Consolas, monospace; font-size: 10px;")
        p_row.addWidget(self.lbl_canvas_pulse)
        wlay.addLayout(p_row)

        bot_row = QHBoxLayout()
        self.chk_canvas_mirror = QCheckBox("Mirror X", self.card_canvas_wow)
        self.chk_canvas_mirror.pressed.connect(self._push_undo_snapshot)
        self.chk_canvas_mirror.toggled.connect(self._emit_canvas_live_xform)
        bot_row.addWidget(self.chk_canvas_mirror)
        bot_row.addStretch()

        nav_qss = """
            QPushButton {
                background-color: #141c33; color: #cbd5e1;
                border: 1px solid #2b3c61; border-radius: 5px;
                padding: 3px 5px; font-size: 9px; font-weight: 700;
            }
            QPushButton:hover { border-color: #38bdf8; color: #ffffff; background-color: #1e2d4d; }
        """
        self.btn_canvas_prev_kf = QPushButton("◀", self.card_canvas_wow)
        self.btn_canvas_prev_kf.setFixedWidth(22)
        self.btn_canvas_prev_kf.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btn_canvas_prev_kf.setToolTip("Lompat ke Keyframe sebelumnya")
        self.btn_canvas_prev_kf.setStyleSheet(nav_qss)
        self.btn_canvas_prev_kf.clicked.connect(lambda: self.canvas_jump_kf_requested.emit(-1))
        bot_row.addWidget(self.btn_canvas_prev_kf)

        self.btn_canvas_lock_kf = QPushButton("+◆ KF", self.card_canvas_wow)
        self.btn_canvas_lock_kf.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btn_canvas_lock_kf.setToolTip("Lock Current Canvas Framing as Keyframe at Playhead")
        self.btn_canvas_lock_kf.setStyleSheet("""
            QPushButton {
                background-color: #1f143a; color: #f0abfc;
                border: 1px solid #a855f7; border-radius: 5px;
                padding: 3px 8px; font-size: 9.5px; font-weight: 700;
            }
            QPushButton:hover { background-color: #7c3aed; color: #ffffff; }
        """)
        self.btn_canvas_lock_kf.clicked.connect(self.canvas_lock_kf_requested.emit)
        bot_row.addWidget(self.btn_canvas_lock_kf)

        self.btn_canvas_next_kf = QPushButton("▶", self.card_canvas_wow)
        self.btn_canvas_next_kf.setFixedWidth(22)
        self.btn_canvas_next_kf.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btn_canvas_next_kf.setToolTip("Lompat ke Keyframe berikutnya")
        self.btn_canvas_next_kf.setStyleSheet(nav_qss)
        self.btn_canvas_next_kf.clicked.connect(lambda: self.canvas_jump_kf_requested.emit(1))
        bot_row.addWidget(self.btn_canvas_next_kf)
        wlay.addLayout(bot_row)

        self.card_canvas_wow.setVisible(False)
        self.accordion_layout.addWidget(self.card_canvas_wow)

    def _emit_canvas_live_xform(self, *_args):
        z_v = int(self.slider_canvas_zoom.value())
        r_v = int(self.slider_canvas_rot.value())
        self.lbl_canvas_zoom.setText(f"{z_v}%")
        self.lbl_canvas_rot.setText(f"{r_v}°")
        self.canvas_live_xform_changed.emit({
            "scale": z_v,
            "rotation": r_v,
            "mirror_h": bool(self.chk_canvas_mirror.isChecked()),
        })

    def _on_canvas_pulse_slider(self, val: int):
        hz = max(0.3, min(6.0, float(val) / 10.0))
        self.lbl_canvas_pulse.setText(f"{hz:.1f}x")
        if "beat_pulse" in getattr(self, "_wow_preset_btns", {}):
            self._wow_preset_btns["beat_pulse"].blockSignals(True)
            self._wow_preset_btns["beat_pulse"].setChecked(True)
            self._wow_preset_btns["beat_pulse"].blockSignals(False)
        self.lbl_wow_active.setText("PULSE ZOOM")
        self.canvas_pulse_changed.emit(True, hz)

    def _on_insp_dimmer_changed(self, value: int):
        self.lbl_insp_dimmer.setText(f"{int(value)}%")
        self.master_dimmer_changed.emit(max(0.0, min(1.0, float(value) / 100.0)))

    def set_master_dimmer(self, brightness: float):
        if not hasattr(self, "slider_insp_dimmer"):
            return
        pct = max(0, min(100, int(round(float(brightness) * 100.0))))
        self.slider_insp_dimmer.blockSignals(True)
        self.slider_insp_dimmer.setValue(pct)
        self.lbl_insp_dimmer.setText(f"{pct}%")
        self.slider_insp_dimmer.blockSignals(False)

    def set_inspector_tab(self, index: int):
        index = max(0, min(3, int(index)))
        self._inspector_tab_idx = index
        if 0 <= index < len(getattr(self, "insp_tab_buttons", [])):
            self.insp_tab_buttons[index].setChecked(True)
        self._apply_inspector_tab_visibility()

    def _apply_inspector_tab_visibility(self):
        tab = getattr(self, "_inspector_tab_idx", 0)
        clip = getattr(self, "current_clip", None)
        is_text = bool(clip and (clip.asset_type in ("text", "txt") or "text" in (clip.asset_path or "").lower()))
        is_image = bool(clip and clip.asset_type == "image")
        is_canvas = bool(clip and str(getattr(clip, "title", "") or "").startswith("[CANVAS]"))
        try:
            from ..core.pro_license import is_owner_pro_enabled
            show_wow = is_canvas and is_owner_pro_enabled()
        except Exception:
            show_wow = False

        if hasattr(self, "card_canvas_wow"):
            self.card_canvas_wow.setVisible(tab == 0 and show_wow)
        self.sec_text.setVisible(tab == 0 and is_text)
        self.sec_image_anim.setVisible(tab == 0 and is_image)
        if hasattr(self, "sec_geo_fx"):
            self.sec_geo_fx.setVisible(tab == 0 and self._is_geometric_clip(clip))
        self.sec_sizing.setVisible(tab == 0)

        self.sec_colors_speed.setVisible(tab == 1)
        if hasattr(self, "color_pickers_box"):
            self.color_pickers_box.setVisible(not is_canvas)
        if hasattr(self, "audio_reactive_box"):
            self.audio_reactive_box.setVisible(not is_canvas)
        self.sec_colors_speed.title_text = "Hue, Speed & Strobe" if is_canvas else "Colors & Speed"
        self.sec_colors_speed._update_header()
        self.sec_adjust.setVisible(tab == 1)

        self.sec_transform.setVisible(tab == 2)
        if tab == 2:
            self.sec_transform.set_expanded(True)

        if hasattr(self, "card_master_insp"):
            self.card_master_insp.setVisible(tab == 3)

    def set_track(self, track: Optional[TrackModel]):
        self.current_track = track
        if self.current_clip is None:
            if track:
                self.lbl_empty.setVisible(False)
                self.card_track_settings.setVisible(True)
                self.edit_track_name.blockSignals(True)
                self.edit_track_name.setText(track.name)
                self.edit_track_name.blockSignals(False)
                if track.device_type == DeviceType.UMBRELLA:
                    dev_text = "Payung (1.352 LED)"
                elif track.device_type == DeviceType.UMBRELLA_V1:
                    dev_text = "Payung V1"
                elif track.device_type == DeviceType.COSTUME:
                    dev_text = "Kostum LED"
                else:
                    dev_text = "Leviwand"
                self.lbl_track_dev.setText(f"Tipe: {dev_text}")
                self.lbl_track_clips.setText(f"Total: {len(track.clips)} Klip")
                self.stacked.setCurrentIndex(0)
            else:
                self.lbl_empty.setVisible(True)
                self.card_track_settings.setVisible(False)
                self.stacked.setCurrentIndex(0)

    def _on_track_name_edited(self):
        if self.current_track:
            new_name = self.edit_track_name.text().strip()
            if new_name and new_name != self.current_track.name:
                self._push_undo_snapshot()
                self.current_track.name = new_name
                self.property_changed.emit()

    def set_clip(self, clip: Optional[TimelineClipModel]):
        self.current_clip = clip
        if not clip:
            if self.current_track:
                self.set_track(self.current_track)
            else:
                self.lbl_empty.setVisible(True)
                self.card_track_settings.setVisible(False)
                self.stacked.setCurrentIndex(0)
            return

        self.stacked.setCurrentIndex(1)
        target_clips = self._get_target_clips()
        if len(target_clips) > 1:
            self.lbl_material_name.setText(f"✦ Mengedit {len(target_clips)} Klip Sekaligus ({clip.title})")
        else:
            title_s = str(getattr(clip, "title", "") or "")
            if title_s.startswith("[CANVAS]"):
                self.lbl_material_name.setText(title_s)
            elif clip.asset_type == "video":
                self.lbl_material_name.setText(f"Video: {title_s}")
            elif clip.asset_type == "animation":
                self.lbl_material_name.setText(f"Anim: {title_s}")
            elif clip.asset_type in ("text", "txt"):
                self.lbl_material_name.setText(f"Text: {title_s}")
            elif clip.asset_type == "procedural":
                self.lbl_material_name.setText(f"FX: {title_s}")
            else:
                self.lbl_material_name.setText(f"Image: {title_s}")

        # Update resolution text cleanly by media type (avoid calling cv2.imread on .mp4 videos)
        is_canvas = str(getattr(clip, "title", "") or "").startswith("[CANVAS]")
        if clip.asset_type == "animation":
            self.lbl_resolution.setText("100 x 58 px (25 FPS)")
        elif clip.asset_type == "video" and clip.asset_path and os.path.exists(clip.asset_path):
            try:
                from ..core.frame_processor import FrameProcessor
                meta = FrameProcessor._video_meta.get(clip.asset_path)
                if not meta:
                    cap = cv2.VideoCapture(clip.asset_path)
                    if cap.isOpened():
                        vw = int(cap.get(cv2.CAP_PROP_FRAME_WIDTH) or 0)
                        vh = int(cap.get(cv2.CAP_PROP_FRAME_HEIGHT) or 0)
                        vfps = float(cap.get(cv2.CAP_PROP_FPS) or 25.0)
                        cap.release()
                        meta = {"w": vw, "h": vh, "fps": vfps}
                    else:
                        cap.release()
                if meta and meta.get("w") and meta.get("h"):
                    vfps = float(meta.get("fps") or 25.0)
                    tag = "Canvas Video" if is_canvas else "Video"
                    self.lbl_resolution.setText(f"{meta['w']} x {meta['h']} px ({vfps:.0f} FPS • {tag})")
                else:
                    self.lbl_resolution.setText("Canvas Area Mapping" if is_canvas else "Video MP4")
            except Exception:
                self.lbl_resolution.setText("Video MP4")
        elif clip.asset_type in ("text", "txt") or "text" in (clip.asset_path or "").lower():
            self.lbl_resolution.setText("Dynamic Text Overlay")
        elif clip.asset_path and os.path.exists(clip.asset_path):
            try:
                img = cv2.imread(clip.asset_path)
                if img is not None:
                    h, w = img.shape[:2]
                    tag = " • Canvas" if is_canvas else ""
                    self.lbl_resolution.setText(f"{w} x {h} px{tag}")
                else:
                    self.lbl_resolution.setText("Image: Set default values")
            except Exception:
                self.lbl_resolution.setText("Image: Set default values")
        else:
            self.lbl_resolution.setText("Procedural Preset")

        if hasattr(self, "btn_edit_canvas"):
            self.btn_edit_canvas.setVisible(False)
        hide_tiling = (clip.asset_type == "video" or is_canvas)
        for w_row in (
            getattr(self, "row_repeats_w", None),
            getattr(self, "row_spacing_w", None),
            getattr(self, "row_repeat_v_w", None),
        ):
            if w_row is not None:
                w_row.setVisible(not hide_tiling)

        # Block signals while loading clip properties
        self._block_all_signals(True)

        self.spin_repeats.setValue(clip.repeats)
        sx = getattr(clip, "scale_x", getattr(clip, "scale", 1.0))
        sy = getattr(clip, "scale_y", getattr(clip, "scale", 1.0))
        s_all = getattr(clip, "scale", (sx + sy) / 2.0)
        self.slider_scale_all.setValue(int(round(s_all * 100)))
        self.spin_scale_all.setValue(s_all)
        self.slider_scale_x.setValue(int(round(sx * 100)))
        self.spin_scale_x.setValue(sx)
        self.slider_scale_y.setValue(int(round(sy * 100)))
        self.spin_scale_y.setValue(sy)

        self.slider_spacing.setValue(clip.spacing)
        self.lbl_spacing_val.setText(str(clip.spacing))

        self.slider_repeat_v.setValue(clip.repeat_v)
        self.lbl_repeat_v_val.setText(str(clip.repeat_v))

        self.spin_rot.setValue(clip.rotation)
        ox = getattr(clip, "offset_x", 0)
        oy = getattr(clip, "offset_y", 0)
        self.slider_shift_x.setValue(max(-1000, min(1000, ox)))
        self.spin_shift_x.setValue(ox)
        self.slider_shift_y.setValue(max(-1000, min(1000, oy)))
        self.spin_shift_y.setValue(oy)

        self.chk_flip_h.setChecked(clip.flip_h)
        self.chk_flip_v.setChecked(clip.flip_v)

        self.slider_bright.setValue(int(clip.brightness * 100))
        self.lbl_bright_val.setText(f"{int(clip.brightness * 100)}%")

        sat_pct = int(round(float(getattr(clip, "saturation", 1.0)) * 100))
        self.slider_sat.setValue(max(0, min(200, sat_pct)))
        self.lbl_sat_val.setText(f"{sat_pct}%")

        self.slider_gamma.setValue(int(clip.gamma * 10))
        self.lbl_gamma_val.setText(f"{clip.gamma:.1f}")

        # Text Settings visibility & values
        is_text = (clip.asset_type in ("text", "txt") or "text" in (clip.asset_path or "").lower())
        self.sec_text.setVisible(is_text)
        if is_text:
            self.input_text_content.setText(getattr(clip, "text_content", "MixTrix"))
            tf = getattr(clip, "text_font", "arialbd.ttf") or "arialbd.ttf"
            if tf == "Arial":
                tf = "arialbd.ttf"
            idx_f = self.combo_text_font.findData(tf)
            self.combo_text_font.setCurrentIndex(idx_f if idx_f >= 0 else 0)
            self.spin_text_size.setValue(int(getattr(clip, "text_size", 40)))
            tc = getattr(clip, "text_color", (0, 229, 255))
            self._update_color_button(self.btn_text_color, tc)

            amode = getattr(clip, "text_anim_mode", "scroll_left_right")
            idx = self.combo_text_anim.findData(amode)
            if idx >= 0:
                self.combo_text_anim.setCurrentIndex(idx)

            r_row = int(getattr(clip, "text_ring_row", 0))
            self.slider_ring_row.setValue(r_row)
            self._update_ring_row_label(r_row)
            self.container_ring_row.setVisible(amode == "umbrella_ring")

            bgm = getattr(clip, "text_bg_mode", "transparent")
            idx_bg = self.combo_text_bg.findData(bgm)
            if idx_bg >= 0:
                self.combo_text_bg.setCurrentIndex(idx_bg)

        # Recolor Animation & Image Motion Animation
        is_image = (clip.asset_type == "image")
        self.sec_image_anim.setVisible(is_image)
        if is_image:
            im_eff = getattr(clip, "image_anim_effect", "none") or "none"
            idx_im = self.combo_image_anim.findData(im_eff)
            self.combo_image_anim.setCurrentIndex(idx_im if idx_im >= 0 else 0)

        is_recolorable = (clip.asset_type in ("animation", "image", "video"))
        self.chk_recolor_anim.setVisible(is_recolorable)
        self.chk_recolor_anim.setChecked(getattr(clip, "recolor_enabled", False))

        # Geometric & Interactive FX values
        if hasattr(self, "sec_geo_fx"):
            is_geo = self._is_geometric_clip(clip)
            self.sec_geo_fx.setVisible(is_geo and getattr(self, "_inspector_tab_idx", 0) == 0)
            if is_geo:
                g_sh = str(getattr(clip, "geo_shape", "square") or "square")
                idx_sh = self.combo_geo_shape.findData(g_sh)
                self.combo_geo_shape.setCurrentIndex(idx_sh if idx_sh >= 0 else 0)
                g_echo = max(1, min(8, int(getattr(clip, "geo_echo", 4) or 4)))
                self.slider_geo_echo.setValue(g_echo)
                self.lbl_geo_echo_val.setText(f"{g_echo}x")
                g_tilt = int(round(float(getattr(clip, "geo_tilt", 0.0) or 0.0)))
                self.slider_geo_tilt.setValue(max(-180, min(180, g_tilt)))
                self.lbl_geo_tilt_val.setText(f"{g_tilt}°")
                self.chk_geo_random_tilt.setChecked(bool(getattr(clip, "geo_random_tilt", False)))
                g_cx = max(0.05, min(0.95, float(getattr(clip, "geo_center_x", 0.5))))
                g_cy = max(0.05, min(0.95, float(getattr(clip, "geo_center_y", 0.5))))
                self.touch_geo_pad.set_center(g_cx, g_cy)
                self.lbl_geo_pad.setText(self._format_geo_pad_text(g_cx, g_cy))
                ap_l = (getattr(clip, "asset_path", "") or "").lower()
                self.chk_geo_auto_hop.setVisible("interactive_ripple" in ap_l)
                self.chk_geo_auto_hop.setChecked(bool(getattr(clip, "geo_auto_hop", False)))

        # Color 1, Color 2 & Speed
        c1 = getattr(clip, "color1", (0, 229, 255))
        c2 = getattr(clip, "color2", (213, 0, 249))
        self._update_color_button(self.btn_color1, c1)
        self._update_color_button(self.btn_color2, c2)

        spd = getattr(clip, "speed", 1.0)
        self.slider_speed.setValue(int(spd * 100))
        self.lbl_speed_val.setText(f"{spd:.1f}x")

        hue_v = int(getattr(clip, "hue_shift", 0))
        self.slider_hue_shift.setValue(max(0, min(360, hue_v)))
        self.lbl_hue_val.setText(f"{hue_v}°")

        st_on = bool(getattr(clip, "strobe_enabled", False))
        st_hz = int(round(float(getattr(clip, "strobe_hz", 8.0))))
        self.chk_strobe.setChecked(st_on)
        self.slider_strobe_hz.setValue(max(1, min(25, st_hz)))
        self.slider_strobe_hz.setEnabled(st_on)
        self.lbl_strobe_val.setText(f"{st_hz} Hz")

        ar_on = bool(getattr(clip, "audio_reactive", False))
        ar_str = int(round(float(getattr(clip, "audio_reactive_strength", 0.85)) * 100))
        self.chk_audio_reactive.setChecked(ar_on)
        self.slider_ar_strength.setValue(max(0, min(100, ar_str)))
        self.slider_ar_strength.setEnabled(ar_on)
        self.lbl_ar_val.setText(f"{max(0, min(100, ar_str))}%")

        fade_on = bool(getattr(clip, "auto_fade_enabled", False))
        self.chk_auto_fade.setChecked(fade_on)
        self.spin_fade_in.setValue(float(getattr(clip, "fade_in_dur", 0.5)))
        self.spin_fade_out.setValue(float(getattr(clip, "fade_out_dur", 0.5)))
        self.spin_fade_in.setEnabled(fade_on)
        self.spin_fade_out.setEnabled(fade_on)
        self.chk_reverse.setChecked(bool(getattr(clip, "reverse", False)))

        if hasattr(self, "lbl_insp_clip_timing"):
            st = float(getattr(clip, "start_time", 0.0))
            en = float(getattr(clip, "end_time", 0.0))
            self.lbl_insp_clip_timing.setText(f"Rentang: {st:.2f}s — {en:.2f}s  ({max(0.0, en - st):.2f}s)")

        if is_canvas and hasattr(self, "card_canvas_wow"):
            c_meta = getattr(clip, "canvas_meta", None) or {}
            wow_p = str(c_meta.get("wow_preset", "none") or "none").lower()
            pulse_on = bool(c_meta.get("pulse_enabled", False)) or wow_p == "beat_pulse"
            if pulse_on:
                wow_p = "beat_pulse"
            wow_badges = {
                "none": "MANUAL",
                "auto_fit": "STAGE FIT",
                "slow_zoom": "CINEMA ZOOM",
                "sweep": "HORIZON PAN",
                "kaleido_spin": "VORTEX 360°",
                "beat_pulse": "PULSE ZOOM",
            }
            self.lbl_wow_active.setText(wow_badges.get(wow_p, wow_p.upper()))
            for k_b, btn_b in self._wow_preset_btns.items():
                if btn_b.isCheckable():
                    btn_b.setChecked(k_b == wow_p)
            sc_pct = int(round(0.5 * (float(c_meta.get("scale_x", 100)) + float(c_meta.get("scale_y", 100)))))
            rot_v = int(round(float(c_meta.get("rotation", getattr(clip, "canvas_rotation", 0.0) or 0.0))))
            mir_v = bool(c_meta.get("mirror_h", getattr(clip, "canvas_mirror", False)))
            pulse_hz_v = max(0.3, min(6.0, float(c_meta.get("pulse_hz", 2.0) or 2.0)))
            for w_s in (self.slider_canvas_zoom, self.slider_canvas_rot, self.chk_canvas_mirror, self.slider_canvas_pulse):
                w_s.blockSignals(True)
            self.slider_canvas_zoom.setValue(max(25, min(250, sc_pct)))
            self.lbl_canvas_zoom.setText(f"{self.slider_canvas_zoom.value()}%")
            self.slider_canvas_rot.setValue(max(-180, min(180, rot_v)))
            self.lbl_canvas_rot.setText(f"{self.slider_canvas_rot.value()}°")
            self.chk_canvas_mirror.setChecked(mir_v)
            self.slider_canvas_pulse.setValue(max(3, min(60, int(round(pulse_hz_v * 10.0)))))
            self.lbl_canvas_pulse.setText(f"{pulse_hz_v:.1f}x")
            for w_s in (self.slider_canvas_zoom, self.slider_canvas_rot, self.chk_canvas_mirror, self.slider_canvas_pulse):
                w_s.blockSignals(False)

        self._block_all_signals(False)
        self._apply_inspector_tab_visibility()

    def _on_reverse_toggled(self, checked: bool):
        self._push_undo_snapshot()
        targets = self._get_target_clips()
        for c in targets:
            c.reverse = bool(checked)
        if targets:
            self.property_changed.emit()

    def _block_all_signals(self, block: bool):
        for w in [self.spin_repeats, self.slider_scale_all, self.spin_scale_all,
                  self.slider_scale_x, self.spin_scale_x,
                  self.slider_scale_y, self.spin_scale_y, self.slider_spacing,
                  self.slider_repeat_v,
                  self.spin_rot, self.slider_shift_x, self.spin_shift_x, self.slider_shift_y,
                  self.spin_shift_y, self.chk_flip_h, self.chk_flip_v, self.slider_bright,
                  self.slider_sat, self.slider_gamma, self.slider_speed, self.chk_recolor_anim,
                  self.input_text_content, self.combo_text_font, self.spin_text_size, self.combo_text_anim,
                  self.slider_ring_row, self.combo_text_bg, self.combo_image_anim,
                  self.chk_audio_reactive, self.slider_ar_strength,
                  self.slider_hue_shift, self.chk_strobe, self.slider_strobe_hz,
                  self.chk_auto_fade, self.spin_fade_in, self.spin_fade_out, self.chk_reverse,
                  self.combo_geo_shape, self.slider_geo_echo, self.slider_geo_tilt,
                  self.chk_geo_random_tilt, self.chk_geo_auto_hop]:
            w.blockSignals(block)

    def _hook_slider_undo_events(self):
        sliders = [
            getattr(self, "slider_geo_echo", None),
            getattr(self, "slider_geo_tilt", None),
            getattr(self, "slider_scale_all", None),
            getattr(self, "slider_scale_x", None),
            getattr(self, "slider_scale_y", None),
            getattr(self, "slider_shift_x", None),
            getattr(self, "slider_shift_y", None),
            getattr(self, "slider_speed", None),
            getattr(self, "slider_bright", None),
            getattr(self, "slider_sat", None),
            getattr(self, "slider_gamma", None),
            getattr(self, "slider_hue_shift", None),
            getattr(self, "slider_strobe_hz", None),
            getattr(self, "slider_ar_strength", None),
            getattr(self, "slider_pov", None),
            getattr(self, "slider_spacing", None),
            getattr(self, "slider_repeat_v", None),
            getattr(self, "slider_ring_row", None),
            getattr(self, "slider_audio_vol", None),
            getattr(self, "slider_video_vol", None),
            getattr(self, "slider_canvas_zoom", None),
            getattr(self, "slider_canvas_rot", None),
            getattr(self, "slider_canvas_pulse", None),
        ]
        for s in sliders:
            if s is not None:
                s.sliderPressed.connect(self._on_slider_pressed)
                s.sliderReleased.connect(self._on_slider_released)

    def _get_project_snapshot(self) -> Optional[dict]:
        win = self.window()
        if hasattr(win, "project") and win.project is not None:
            return win.project.to_dict()
        return None

    def _push_undo_snapshot(self):
        """Pushes current project state before a discrete change."""
        self.flush_pending_undo()
        win = self.window()
        if hasattr(win, "project") and win.project is not None:
            win.project.push_undo_state()
            if hasattr(win, "_update_undo_redo_ui"):
                win._update_undo_redo_ui()

    def _on_slider_pressed(self):
        self.flush_pending_undo()
        self._slider_undo_snapshot = self._get_project_snapshot()

    def _on_slider_released(self):
        if getattr(self, "_slider_undo_snapshot", None):
            curr = self._get_project_snapshot()
            if curr and curr != self._slider_undo_snapshot:
                win = self.window()
                if hasattr(win, "project") and win.project is not None:
                    win.project.push_undo_state(self._slider_undo_snapshot)
                    if hasattr(win, "_update_undo_redo_ui"):
                        win._update_undo_redo_ui()
            self._slider_undo_snapshot = None

    def _on_spin_or_edit_changed(self):
        """Starts debounce timer to commit pre-edit snapshot after typing stops."""
        if getattr(self, "_slider_undo_snapshot", None) is not None:
            return  # Slider drag is actively tracking undo snapshot
        if getattr(self, "_spin_undo_snapshot", None) is None:
            self._spin_undo_snapshot = self._get_project_snapshot()
        if hasattr(self, "_spin_debounce_timer"):
            self._spin_debounce_timer.start(400)

    def _commit_spin_debounce(self):
        if getattr(self, "_spin_undo_snapshot", None) is not None:
            curr = self._get_project_snapshot()
            if curr and curr != self._spin_undo_snapshot:
                win = self.window()
                if hasattr(win, "project") and win.project is not None:
                    win.project.push_undo_state(self._spin_undo_snapshot)
                    if hasattr(win, "_update_undo_redo_ui"):
                        win._update_undo_redo_ui()
            self._spin_undo_snapshot = None

    def flush_pending_undo(self):
        """Commits any pending debounce or slider snapshot immediately."""
        if hasattr(self, "_spin_debounce_timer") and self._spin_debounce_timer.isActive():
            self._spin_debounce_timer.stop()
            self._commit_spin_debounce()

    def _on_flip_h_toggled(self, checked: bool):
        self._push_undo_snapshot()
        for c in self._get_target_clips():
            c.flip_h = checked
        if self._get_target_clips():
            self.property_changed.emit()

    def _on_flip_v_toggled(self, checked: bool):
        self._push_undo_snapshot()
        for c in self._get_target_clips():
            c.flip_v = checked
        if self._get_target_clips():
            self.property_changed.emit()

    def _get_target_clips(self) -> list:
        """Returns all currently selected clips, expanding any `[CANVAS]` clip across its `canvas_group_id` siblings."""
        win = self.window()
        base = []
        if hasattr(win, "timeline_view") and hasattr(win.timeline_view, "selected_clips"):
            sel = win.timeline_view.selected_clips
            if sel and self.current_clip in sel:
                base = list(sel)
        if not base and self.current_clip:
            base = [self.current_clip]

        if not base or not hasattr(win, "project") or getattr(win, "project", None) is None:
            return base

        canvas_gids = set()
        for c in base:
            if str(getattr(c, "title", "") or "").startswith("[CANVAS]"):
                cm = getattr(c, "canvas_meta", None)
                if isinstance(cm, dict) and cm.get("canvas_group_id"):
                    canvas_gids.add(str(cm["canvas_group_id"]))
        if not canvas_gids:
            return base

        seen = {id(c) for c in base}
        expanded = list(base)
        for trk in (getattr(win.project, "tracks", None) or []):
            for c in (getattr(trk, "clips", None) or []):
                if id(c) in seen:
                    continue
                cm = getattr(c, "canvas_meta", None)
                if isinstance(cm, dict) and str(cm.get("canvas_group_id") or "") in canvas_gids:
                    expanded.append(c)
                    seen.add(id(c))
        return expanded

    def _pick_color1(self):
        if not self.current_clip:
            return
        curr = QColor(*getattr(self.current_clip, "color1", (0, 229, 255)))
        col = QColorDialog.getColor(curr, self, "Pilih Color 1 (Start / Main)")
        if col.isValid():
            self._push_undo_snapshot()
            new_c = (col.red(), col.green(), col.blue())
            for c in self._get_target_clips():
                c.color1 = new_c
                if c.asset_type in ("animation", "video"):
                    c.recolor_enabled = True
            if hasattr(self, "chk_recolor_anim") and self.current_clip.asset_type in ("animation", "video"):
                self.chk_recolor_anim.blockSignals(True)
                self.chk_recolor_anim.setChecked(True)
                self.chk_recolor_anim.blockSignals(False)
            self._update_color_button(self.btn_color1, new_c)
            self.property_changed.emit()

    def _pick_color2(self):
        if not self.current_clip:
            return
        curr = QColor(*getattr(self.current_clip, "color2", (213, 0, 249)))
        col = QColorDialog.getColor(curr, self, "Pilih Color 2 (End / Second)")
        if col.isValid():
            self._push_undo_snapshot()
            new_c = (col.red(), col.green(), col.blue())
            for c in self._get_target_clips():
                c.color2 = new_c
                if c.asset_type in ("animation", "video"):
                    c.recolor_enabled = True
            if hasattr(self, "chk_recolor_anim") and self.current_clip.asset_type in ("animation", "video"):
                self.chk_recolor_anim.blockSignals(True)
                self.chk_recolor_anim.setChecked(True)
                self.chk_recolor_anim.blockSignals(False)
            self._update_color_button(self.btn_color2, new_c)
            self.property_changed.emit()

    def _on_recolor_toggled(self, checked: bool):
        self._push_undo_snapshot()
        for c in self._get_target_clips():
            c.recolor_enabled = checked
        if self._get_target_clips():
            self.property_changed.emit()

    def _on_pov_slider_changed(self, val: int):
        fval = val / 100.0
        self.lbl_pov_val.setText(f"{fval:.2f}x")
        for c in self._get_target_clips():
            c.pov_stretch = fval
        if self._get_target_clips():
            self.property_changed.emit()

    def _update_color_button(self, btn: QPushButton, rgb: tuple):
        hex_str = f"#{rgb[0]:02x}{rgb[1]:02x}{rgb[2]:02x}".upper()
        # Luminance check for text contrast
        lum = rgb[0] * 0.299 + rgb[1] * 0.587 + rgb[2] * 0.114
        text_col = "#000000" if lum > 140 else "#ffffff"
        btn.setText(hex_str)
        btn.setStyleSheet(f"""
            QPushButton {{
                background-color: {hex_str};
                color: {text_col};
                border: 1px solid #445577;
                border-radius: 4px;
                font-family: 'JetBrains Mono', Consolas, monospace;
                font-weight: bold;
                font-size: 10px;
                padding: 4px;
            }}
            QPushButton:hover {{
                border-color: #ffffff;
            }}
        """)

    def _on_speed_slider_changed(self, val: int):
        spd = max(0.05, val / 100.0)
        self.lbl_speed_val.setText(f"{spd:.1f}x")
        targets = self._get_target_clips()
        duration_updated = False
        for c in targets:
            old_spd = max(0.05, float(getattr(c, "speed", 1.0)))
            c.speed = spd
            if getattr(c, "asset_type", "") == "video" and getattr(c, "asset_path", ""):
                from ..core.frame_processor import FrameProcessor
                is_builtin = FrameProcessor.is_builtin_loop_asset(c.asset_path)
                scaled_dur = max(0.1, float(c.duration) * (old_spd / spd))
                if is_builtin:
                    c.duration = scaled_dur
                    duration_updated = True
                else:
                    src_dur = FrameProcessor.get_video_duration(c.asset_path, default=0.0)
                    if src_dur > 0.0:
                        off = max(0.0, float(getattr(c, "offset_time", 0.0)))
                        max_dur = max(0.1, (src_dur - off) / spd)
                        c.duration = min(max_dur, scaled_dur)
                        duration_updated = True
        if targets:
            if duration_updated:
                win = self.window()
                if hasattr(win, "timeline_view"):
                    win.timeline_view.update_all_lanes()
            self.property_changed.emit()

    def _update_ring_row_label(self, row: int):
        if row == 0:
            txt = "Ujung Payung (Row 0)"
        elif row == 16:
            txt = "Pusat / Tengah Payung (Row 16)"
        elif row == 32:
            txt = "Ujung Payung (Row 32)"
        elif row < 16:
            txt = f"Baris {row} (0=Ujung, 16=Tengah)"
        else:
            txt = f"Baris {row} (16=Tengah, 32=Ujung)"
        self.lbl_ring_row_val.setText(txt)

    def _on_text_content_changed(self, text: str):
        self._on_spin_or_edit_changed()
        for c in self._get_target_clips():
            c.text_content = text
        if self._get_target_clips():
            self.property_changed.emit()

    def _on_save_favorite_clicked(self):
        if self.current_clip is not None:
            self.save_favorite_requested.emit(self.current_clip)

    def _get_custom_palettes_path(self) -> str:
        from ..core.path_utils import get_user_writable_dir
        pdir = get_user_writable_dir("presets")
        try:
            os.makedirs(pdir, exist_ok=True)
        except Exception:
            pass
        return os.path.join(pdir, "color_palettes.json")

    def _load_custom_palettes(self) -> list:
        fpath = self._get_custom_palettes_path()
        if not os.path.exists(fpath):
            return []
        try:
            with open(fpath, "r", encoding="utf-8") as f:
                data = json.load(f)
                return data if isinstance(data, list) else []
        except Exception:
            return []

    def _save_custom_palettes(self, palettes: list):
        try:
            with open(self._get_custom_palettes_path(), "w", encoding="utf-8") as f:
                json.dump(palettes, f, indent=2)
        except Exception:
            pass

    def _refresh_quick_palettes(self):
        while self.palette_grid.count() > 0:
            item = self.palette_grid.takeAt(0)
            w = item.widget()
            if w:
                w.deleteLater()
            elif item.layout():
                sub = item.layout()
                while sub.count() > 0:
                    si = sub.takeAt(0)
                    if si.widget():
                        si.widget().deleteLater()

        builtin = [
            ("MixTrix", (0, 229, 255), (224, 64, 251), False),
            ("Merah Putih", (255, 24, 48), (255, 255, 255), False),
            ("Gold", (255, 196, 0), (255, 92, 0), False),
            ("Cyber Ice", (0, 255, 220), (30, 100, 255), False),
            ("Sunset", (255, 0, 128), (255, 165, 0), False),
            ("Emerald", (0, 230, 118), (0, 229, 255), False),
        ]
        all_pals = list(builtin)
        for cp in self._load_custom_palettes():
            try:
                all_pals.append((cp["name"], tuple(cp["c1"]), tuple(cp["c2"]), True))
            except Exception:
                pass

        from PySide6.QtWidgets import QSizePolicy
        for row_start in range(0, len(all_pals), 3):
            row_lay = QHBoxLayout()
            row_lay.setContentsMargins(0, 0, 0, 0)
            row_lay.setSpacing(4)
            for pname, c1, c2, is_custom in all_pals[row_start : row_start + 3]:
                btn = QPushButton(pname, self.palette_grid_widget)
                btn.setCursor(Qt.CursorShape.PointingHandCursor)
                btn.setFixedHeight(20)
                btn.setMinimumWidth(0)
                btn.setSizePolicy(QSizePolicy.Policy.Maximum, QSizePolicy.Policy.Fixed)
                h1 = f"#{c1[0]:02x}{c1[1]:02x}{c1[2]:02x}"
                h2 = f"#{c2[0]:02x}{c2[1]:02x}{c2[2]:02x}"
                btn.setStyleSheet(
                    f"QPushButton {{ background: qlineargradient(x1:0,y1:0,x2:1,y2:0, stop:0 {h1}, stop:1 {h2}); "
                    f"color: #050812; font-size: 9px; font-weight: 700; border: 1px solid rgba(255,255,255,0.28); "
                    f"border-radius: 4px; padding: 1px 7px; min-width: 0px; }} "
                    f"QPushButton:hover {{ border: 1.5px solid #ffffff; }}"
                )
                btn.setToolTip(f"Terapkan Palet '{pname}'" + (" (Klik kanan untuk hapus)" if is_custom else ""))
                btn.clicked.connect(lambda checked=False, a=c1, b=c2: self._apply_quick_palette(a, b))
                if is_custom:
                    btn.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
                    btn.customContextMenuRequested.connect(lambda pos, b_ref=btn, n=pname: self._on_palette_context_menu(b_ref, pos, n))
                row_lay.addWidget(btn)
            row_lay.addStretch(1)
            self.palette_grid.addLayout(row_lay)

    def _apply_quick_palette(self, c1: tuple, c2: tuple):
        if not self.current_clip:
            return
        self._push_undo_snapshot()
        for c in self._get_target_clips():
            c.color1 = tuple(int(v) for v in c1)
            c.color2 = tuple(int(v) for v in c2)
            if c.asset_type in ("text", "txt"):
                c.text_color = tuple(int(v) for v in c1)
            elif c.asset_type in ("animation", "image", "video"):
                c.recolor_enabled = True
        self._update_color_button(self.btn_color1, c1)
        self._update_color_button(self.btn_color2, c2)
        if self.current_clip.asset_type in ("animation", "image", "video"):
            self.chk_recolor_anim.blockSignals(True)
            self.chk_recolor_anim.setChecked(True)
            self.chk_recolor_anim.blockSignals(False)
        elif self.current_clip.asset_type in ("text", "txt"):
            self._update_color_button(self.btn_text_color, c1)
        self.property_changed.emit()

    def _on_save_custom_palette(self):
        c1 = getattr(self.current_clip, "color1", (0, 229, 255)) if self.current_clip else (0, 229, 255)
        c2 = getattr(self.current_clip, "color2", (224, 64, 251)) if self.current_clip else (224, 64, 251)
        name, ok = QInputDialog.getText(self, "Simpan Palet Warna", "Nama palet warna kustom:")
        if not ok or not name.strip():
            return
        name = name.strip()[:16]
        pals = [p for p in self._load_custom_palettes() if p.get("name") != name]
        pals.append({"name": name, "c1": list(c1), "c2": list(c2)})
        self._save_custom_palettes(pals)
        self._refresh_quick_palettes()

    def _on_palette_context_menu(self, btn, pos, name: str):
        menu = QMenu(btn)
        act_del = menu.addAction(f"Hapus Palet '{name}'")
        if menu.exec(btn.mapToGlobal(pos)) == act_del:
            pals = [p for p in self._load_custom_palettes() if p.get("name") != name]
            self._save_custom_palettes(pals)
            self._refresh_quick_palettes()

    def _on_hue_shift_changed(self, val: int):
        self.lbl_hue_val.setText(f"{val}°")
        for c in self._get_target_clips():
            c.hue_shift = int(val)
        if self._get_target_clips():
            self.property_changed.emit()

    def _on_strobe_toggled(self, checked: bool):
        self._push_undo_snapshot()
        self.slider_strobe_hz.setEnabled(checked)
        for c in self._get_target_clips():
            c.strobe_enabled = checked
        if self._get_target_clips():
            self.property_changed.emit()

    def _on_strobe_hz_changed(self, val: int):
        self.lbl_strobe_val.setText(f"{val} Hz")
        for c in self._get_target_clips():
            c.strobe_hz = float(val)
        if self._get_target_clips():
            self.property_changed.emit()

    def _on_auto_fade_toggled(self, checked: bool):
        self._push_undo_snapshot()
        self.spin_fade_in.setEnabled(checked)
        self.spin_fade_out.setEnabled(checked)
        for c in self._get_target_clips():
            c.auto_fade_enabled = checked
        if self._get_target_clips():
            self.property_changed.emit()

    def _on_fade_dur_changed(self):
        self._on_spin_or_edit_changed()
        fin = self.spin_fade_in.value()
        fout = self.spin_fade_out.value()
        for c in self._get_target_clips():
            c.fade_in_dur = fin
            c.fade_out_dur = fout
        if self._get_target_clips():
            self.property_changed.emit()

    def _on_audio_reactive_toggled(self, checked: bool):
        self._push_undo_snapshot()
        self.slider_ar_strength.setEnabled(checked)
        for c in self._get_target_clips():
            c.audio_reactive = checked
        if self._get_target_clips():
            self.property_changed.emit()

    def _on_ar_strength_changed(self, val: int):
        self.lbl_ar_val.setText(f"{val}%")
        strength = val / 100.0
        for c in self._get_target_clips():
            c.audio_reactive_strength = strength
        if self._get_target_clips():
            self.property_changed.emit()

    def _on_text_font_changed(self, index: int):
        self._push_undo_snapshot()
        font_file = self.combo_text_font.currentData() or "arialbd.ttf"
        for c in self._get_target_clips():
            c.text_font = font_file
        if self._get_target_clips():
            self.property_changed.emit()

    def _on_text_size_changed(self, size: int):
        self._on_spin_or_edit_changed()
        for c in self._get_target_clips():
            c.text_size = size
        if self._get_target_clips():
            self.property_changed.emit()

    def _pick_text_color(self):
        if not self.current_clip:
            return
        curr = QColor(*getattr(self.current_clip, "text_color", (0, 229, 255)))
        col = QColorDialog.getColor(curr, self, "Pilih Warna Teks")
        if col.isValid():
            self._push_undo_snapshot()
            new_c = (col.red(), col.green(), col.blue())
            for c in self._get_target_clips():
                c.text_color = new_c
            self._update_color_button(self.btn_text_color, new_c)
            self.property_changed.emit()

    def _on_text_anim_changed(self, index: int):
        self._push_undo_snapshot()
        anim_mode = self.combo_text_anim.currentData()
        self.container_ring_row.setVisible(anim_mode == "umbrella_ring")
        for c in self._get_target_clips():
            c.text_anim_mode = anim_mode
        if self._get_target_clips():
            self.property_changed.emit()

    def _on_text_ring_row_changed(self, row: int):
        self._update_ring_row_label(row)
        for c in self._get_target_clips():
            c.text_ring_row = row
        if self._get_target_clips():
            self.property_changed.emit()

    def _on_text_bg_changed(self, index: int):
        self._push_undo_snapshot()
        bg_mode = self.combo_text_bg.currentData()
        for c in self._get_target_clips():
            c.text_bg_mode = bg_mode
        if self._get_target_clips():
            self.property_changed.emit()

    def _on_image_anim_changed(self, index: int):
        self._push_undo_snapshot()
        eff = self.combo_image_anim.currentData() or "none"
        for c in self._get_target_clips():
            c.image_anim_effect = eff
        if self._get_target_clips():
            self.property_changed.emit()

    def _on_repeats_changed(self, val: float):
        self._on_spin_or_edit_changed()
        for c in self._get_target_clips():
            c.repeats = val
        if self._get_target_clips():
            self.property_changed.emit()

    def _on_shift_x_slider_changed(self, val: int):
        self.spin_shift_x.blockSignals(True)
        self.spin_shift_x.setValue(val)
        self.spin_shift_x.blockSignals(False)
        for c in self._get_target_clips():
            c.offset_x = val
        if self._get_target_clips():
            self.property_changed.emit()

    def _on_shift_x_spin_changed(self, val: int):
        self._on_spin_or_edit_changed()
        self.slider_shift_x.blockSignals(True)
        self.slider_shift_x.setValue(max(-1000, min(1000, val)))
        self.slider_shift_x.blockSignals(False)
        for c in self._get_target_clips():
            c.offset_x = val
        if self._get_target_clips():
            self.property_changed.emit()

    def _on_shift_y_slider_changed(self, val: int):
        self.spin_shift_y.blockSignals(True)
        self.spin_shift_y.setValue(val)
        self.spin_shift_y.blockSignals(False)
        for c in self._get_target_clips():
            c.offset_y = val
        if self._get_target_clips():
            self.property_changed.emit()

    def _on_shift_y_spin_changed(self, val: int):
        self._on_spin_or_edit_changed()
        self.slider_shift_y.blockSignals(True)
        self.slider_shift_y.setValue(max(-1000, min(1000, val)))
        self.slider_shift_y.blockSignals(False)
        for c in self._get_target_clips():
            c.offset_y = val
        if self._get_target_clips():
            self.property_changed.emit()

    def _on_scale_all_changed(self, val: int):
        scale = val / 100.0
        self.spin_scale_all.blockSignals(True)
        self.spin_scale_all.setValue(scale)
        self.spin_scale_all.blockSignals(False)

        self.slider_scale_x.blockSignals(True)
        self.slider_scale_x.setValue(val)
        self.slider_scale_x.blockSignals(False)
        self.spin_scale_x.blockSignals(True)
        self.spin_scale_x.setValue(scale)
        self.spin_scale_x.blockSignals(False)

        self.slider_scale_y.blockSignals(True)
        self.slider_scale_y.setValue(val)
        self.slider_scale_y.blockSignals(False)
        self.spin_scale_y.blockSignals(True)
        self.spin_scale_y.setValue(scale)
        self.spin_scale_y.blockSignals(False)

        for c in self._get_target_clips():
            c.scale = scale
            c.scale_x = scale
            c.scale_y = scale
        if self._get_target_clips():
            self.property_changed.emit()

    def _on_scale_all_spin_changed(self, val: float):
        self._on_spin_or_edit_changed()
        int_val = int(round(val * 100))
        self.slider_scale_all.blockSignals(True)
        self.slider_scale_all.setValue(int_val)
        self.slider_scale_all.blockSignals(False)
        self._on_scale_all_changed(int_val)

    def _on_scale_x_changed(self, val: int):
        scale = val / 100.0
        self.spin_scale_x.blockSignals(True)
        self.spin_scale_x.setValue(scale)
        self.spin_scale_x.blockSignals(False)
        for c in self._get_target_clips():
            c.scale_x = scale
        if self._get_target_clips():
            self.property_changed.emit()

    def _on_scale_x_spin_changed(self, val: float):
        self._on_spin_or_edit_changed()
        self.slider_scale_x.blockSignals(True)
        self.slider_scale_x.setValue(int(round(val * 100)))
        self.slider_scale_x.blockSignals(False)
        for c in self._get_target_clips():
            c.scale_x = val
        if self._get_target_clips():
            self.property_changed.emit()

    def _on_scale_y_changed(self, val: int):
        scale = val / 100.0
        self.spin_scale_y.blockSignals(True)
        self.spin_scale_y.setValue(scale)
        self.spin_scale_y.blockSignals(False)
        for c in self._get_target_clips():
            c.scale_y = scale
        if self._get_target_clips():
            self.property_changed.emit()

    def _on_scale_y_spin_changed(self, val: float):
        self._on_spin_or_edit_changed()
        self.slider_scale_y.blockSignals(True)
        self.slider_scale_y.setValue(int(round(val * 100)))
        self.slider_scale_y.blockSignals(False)
        for c in self._get_target_clips():
            c.scale_y = val
        if self._get_target_clips():
            self.property_changed.emit()

    def _on_scale_changed(self, val: int):
        self._on_scale_x_changed(val)

    def _on_spacing_changed(self, val: int):
        self.lbl_spacing_val.setText(str(val))
        for c in self._get_target_clips():
            c.spacing = val
        if self._get_target_clips():
            self.property_changed.emit()

    def _on_repeat_v_changed(self, val: int):
        self.lbl_repeat_v_val.setText(str(val))
        for c in self._get_target_clips():
            c.repeat_v = val
        if self._get_target_clips():
            self.property_changed.emit()

    def _on_brightness_changed(self, val: int):
        self.lbl_bright_val.setText(f"{val}%")
        b = val / 100.0
        for c in self._get_target_clips():
            c.brightness = b
        if self._get_target_clips():
            self.property_changed.emit()

    def _on_saturation_changed(self, val: int):
        self.lbl_sat_val.setText(f"{val}%")
        s = val / 100.0
        for c in self._get_target_clips():
            c.saturation = s
        if self._get_target_clips():
            self.property_changed.emit()

    def _on_gamma_changed(self, val: int):
        gamma = val / 10.0
        self.lbl_gamma_val.setText(f"{gamma:.1f}")
        for c in self._get_target_clips():
            c.gamma = gamma
        if self._get_target_clips():
            self.property_changed.emit()

    def _on_prop_modified(self):
        self._on_spin_or_edit_changed()
        targets = self._get_target_clips()
        for c in targets:
            c.rotation = self.spin_rot.value()
            c.flip_h = self.chk_flip_h.isChecked()
            c.flip_v = self.chk_flip_v.isChecked()
        if targets:
            self.property_changed.emit()

    def _on_edit_canvas_clicked(self):
        win = self.window()
        if hasattr(win, "open_canvas_mapping_dialog"):
            win.open_canvas_mapping_dialog()

    def _reset_clip_properties(self):
        targets = self._get_target_clips()
        if not targets:
            return
        self._push_undo_snapshot()
        for c in targets:
            c.repeats = 1.0
            c.scale = 1.0
            c.scale_x = 1.0
            c.scale_y = 1.0
            c.spacing = 0
            c.repeat_v = 1
            c.rotation = 0
            c.offset_x = 0
            c.offset_y = 0
            c.flip_h = False
            c.flip_v = False
            c.brightness = 1.0
            c.saturation = 1.0
            c.gamma = 2.2
            c.speed = 1.0
            c.hue_shift = 0
            c.strobe_enabled = False
            c.audio_reactive = False
            c.auto_fade_enabled = False
            c.reverse = False
        if self.current_clip is not None:
            self.set_clip(self.current_clip)
        self.property_changed.emit()

    def toggle_drawer_collapsed(self):
        self.set_drawer_collapsed(not getattr(self, "_drawer_collapsed", False))

    def set_drawer_collapsed(self, collapsed: bool):
        """Folds/unfolds Inspector cleanly to a 30px edge strip to maximize center Stage & Mapper space."""
        collapsed = bool(collapsed)
        if collapsed == getattr(self, "_drawer_collapsed", False):
            return
        if collapsed and self.width() > 70:
            self._last_expanded_width = self.width()
        self._drawer_collapsed = collapsed
        self.body_widget.setVisible(not collapsed)
        self.collapsed_strip.setVisible(collapsed)
        if collapsed:
            self.setMinimumWidth(30)
            self.setMaximumWidth(32)
        else:
            self.setMinimumWidth(244)
            self.setMaximumWidth(16777215)
        from PySide6.QtWidgets import QSplitter
        parent_sp = self.parentWidget()
        if isinstance(parent_sp, QSplitter):
            sizes = parent_sp.sizes()
            idx = parent_sp.indexOf(self)
            if 0 <= idx < len(sizes) and len(sizes) >= 2:
                neighbor = idx - 1 if idx > 0 else 1
                total = sizes[idx] + sizes[neighbor]
                target_w = 30 if collapsed else max(244, min(total - 340, self._last_expanded_width))
                sizes[idx] = target_w
                sizes[neighbor] = max(220, total - target_w)
                parent_sp.setSizes(sizes)
