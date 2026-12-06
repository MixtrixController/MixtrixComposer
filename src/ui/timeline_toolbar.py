"""
Timeline Toolbar (Center):
- '+ New track' with 'Add Device' dropdown:
  1. LED Payung (1.352 LEDs, 33 Rows Center-Aligned Zig-Zag, 25 FPS)
  2. Leviwand (58 LEDs Single-Line Vertical Array, 25 FPS)
- Time indicator (00:00.000)
- Play, Pause, Stop (Vector Buttons)
- Start & End range indicators (magenta 00:00.000)
- Global Brightness with shining Sun Vector Icon + Dropdown
- Realtime & Magnet Snapping toggle with Magnet Vector Icon
- Undo, Redo, Zoom In, Zoom Out (Vector Buttons)
"""

from typing import Optional, List
from PySide6.QtWidgets import (
    QWidget, QHBoxLayout, QPushButton, QLabel, QMenu, QComboBox,
    QCheckBox, QToolButton, QScrollArea, QSizePolicy, QFrame
)
from PySide6.QtGui import QAction, QIcon, QFont
from PySide6.QtCore import Qt, Signal, QTimer
from ..core.device_config import DeviceType
from .vector_icons import VectorButton, SunBrightnessIcon, MagnetIconWidget

def format_timestamp(sec: float) -> str:
    """Formats seconds into MM:SS.mmm format (e.g. 00:00.000)."""
    sec = max(0.0, float(sec))
    minutes = int(sec // 60)
    seconds = int(sec % 60)
    millis = int((sec - int(sec)) * 1000)
    return f"{minutes:02d}:{seconds:02d}.{millis:03d}"

class TimelineToolbar(QWidget):
    add_track_requested = Signal(str, DeviceType) # track_name, device_type
    play_clicked = Signal()
    pause_clicked = Signal()
    stop_clicked = Signal()
    undo_clicked = Signal()
    redo_clicked = Signal()
    zoom_in_clicked = Signal()
    zoom_out_clicked = Signal()
    zoom_fit_clicked = Signal()
    speed_changed = Signal(float)
    loop_toggled = Signal(bool)
    global_brightness_changed = Signal(float)
    play_bank_requested = Signal(str) # bank1, bank2, bank3, bank4
    bank_sync_toggled = Signal(bool, str) # active, bank_code
    auto_marking_clicked = Signal()
    automate_to_marking_clicked = Signal()
    beat_grid_toggled = Signal(bool)
    seq_repeat_toggled = Signal(bool)
    video_toggled = Signal(bool)
    live_mirror_toggled = Signal(bool)
    cursor_guide_toggled = Signal(bool)
    follow_pink_toggled = Signal(bool)
    canvas_studio_clicked = Signal()

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setObjectName("TimelineToolbar")
        self.setFixedHeight(46)
        self.setStyleSheet(
            "QWidget#TimelineToolbar { background-color: #0d1220; border-bottom: 1px solid #1e2a42; "
            "border-top-left-radius: 13px; border-top-right-radius: 13px; }"
        )

        outer_layout = QHBoxLayout(self)
        outer_layout.setContentsMargins(0, 0, 0, 0)
        outer_layout.setSpacing(0)

        self.scroll_area = QScrollArea(self)
        self.scroll_area.setWidgetResizable(True)
        self.scroll_area.setFrameShape(QFrame.Shape.NoFrame)
        self.scroll_area.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.scroll_area.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAsNeeded)
        self.scroll_area.viewport().setStyleSheet("background: transparent; border: none;")
        self.scroll_area.setStyleSheet("""
            QScrollArea { background: transparent; border: none; }
            QScrollBar:horizontal { height: 3px; background: #080c14; margin: 0px; }
            QScrollBar::handle:horizontal { background: rgba(0, 229, 255, 0.35); border-radius: 1px; min-width: 24px; }
            QScrollBar::add-line:horizontal, QScrollBar::sub-line:horizontal { width: 0px; }
        """)
        outer_layout.addWidget(self.scroll_area)

        self._inner = QWidget(self.scroll_area)
        self._inner.setObjectName("TimelineToolbarInner")
        self._inner.setStyleSheet("QWidget#TimelineToolbarInner { background: transparent; border: none; }")
        self.scroll_area.setWidget(self._inner)

        layout = QHBoxLayout(self._inner)
        layout.setContentsMargins(8, 4, 8, 4)
        layout.setSpacing(5)

        def _lock_min_width(widget, base_px: int):
            w = max(base_px, widget.sizeHint().width())
            widget.setMinimumWidth(w)
            widget.setSizePolicy(QSizePolicy.Policy.Minimum, QSizePolicy.Policy.Fixed)

        # 1. "+ New Device" Button with Studio Pro Cyan-to-Violet Gradient Pill
        self.btn_new_track = QPushButton("+ New Device", self._inner)
        self.btn_new_track.setStyleSheet("""
            QPushButton {
                background: qlineargradient(x1:0, y1:0, x2:1, y2:0, stop:0 #00c8ff, stop:0.55 #6d4aff, stop:1 #c040fb);
                color: #ffffff;
                border: 1px solid #38f6ff;
                font-weight: 800;
                padding: 4px 14px 4px 8px;
                border-radius: 12px;
                font-size: 10.5px;
            }
            QPushButton::menu-indicator {
                subcontrol-origin: padding;
                subcontrol-position: right center;
                right: 5px;
                width: 8px;
            }
            QPushButton:hover {
                background: qlineargradient(x1:0, y1:0, x2:1, y2:0, stop:0 #38f6ff, stop:0.55 #8b5cf6, stop:1 #e066ff);
                border-color: #ffffff;
                color: #ffffff;
            }
        """)
        self.btn_new_track.setCursor(Qt.CursorShape.PointingHandCursor)

        # Dropdown menu (Payung V1 & Kostum LED — Payung Default & Leviwand disembunyikan dari UI pembuatan device)
        from ..core.i18n import tr as _tr
        self.menu_new_track = QMenu(self)
        self.act_umbrella = QAction(_tr("Payung", "Umbrella"), self)
        self.act_umbrella.triggered.connect(lambda: self.add_track_requested.emit(_tr("Payung V1 1", "Umbrella V1 1"), DeviceType.UMBRELLA_V1))
        self.act_umbrella.setVisible(False)
        self.menu_new_track.addAction(self.act_umbrella)

        self.act_umbrella_v1 = QAction(_tr("Payung V1", "Umbrella V1"), self)
        self.act_umbrella_v1.triggered.connect(lambda: self.add_track_requested.emit(_tr("Payung V1 1", "Umbrella V1 1"), DeviceType.UMBRELLA_V1))
        self.menu_new_track.addAction(self.act_umbrella_v1)

        self.act_costume = QAction(_tr("Kostum LED", "LED Costume"), self)
        self.act_costume.triggered.connect(lambda: self.add_track_requested.emit(_tr("Kostum 1", "Costume 1"), DeviceType.COSTUME))
        self.menu_new_track.addAction(self.act_costume)

        # Hold / Hide Leviwand from user-facing device creation UI while preserving backend support
        self.act_wand = QAction("Leviwand", self)
        self.act_wand.triggered.connect(lambda: self.add_track_requested.emit("Leviwand 1", DeviceType.LEVIWAND))
        self.act_wand.setVisible(False)
        self.menu_new_track.addAction(self.act_wand)

        self.btn_new_track.setMenu(self.menu_new_track)
        self.btn_new_track.setFixedSize(112, 26)
        layout.addWidget(self.btn_new_track)

        # 2. Time Playhead Display (Crisp Studio Pro digital timecode matching reference mockup)
        self.lbl_time = QLabel("00:00.000", self._inner)
        self.lbl_time.setFixedSize(82, 26)
        self.lbl_time.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.lbl_time.setStyleSheet("""
            background-color: #080d18;
            color: #eef6ff;
            border: 1px solid #1b2c48;
            border-radius: 7px;
            font-family: 'JetBrains Mono', Consolas, monospace;
            font-size: 12px;
            font-weight: 800;
            padding: 0px 4px;
        """)
        layout.addWidget(self.lbl_time)

        # 3. Transport Controls: Play (Green), Pause (Cyan), Stop (Red) — Colored Vector Buttons
        self.btn_play = VectorButton("play", self._inner, size=24, tooltip="Play (Space)")
        self.btn_play.clicked.connect(self.play_clicked.emit)
        layout.addWidget(self.btn_play)

        self.btn_pause = VectorButton("pause", self._inner, size=24, tooltip="Pause")
        self.btn_pause.clicked.connect(self.pause_clicked.emit)
        layout.addWidget(self.btn_pause)

        self.btn_stop = VectorButton("stop", self._inner, size=24, tooltip="Stop")
        self.btn_stop.clicked.connect(self.stop_clicked.emit)
        layout.addWidget(self.btn_stop)

        # 4. Unified Magenta Range Pill: Start — End (Matching Studio Pro Reference Mockup)
        self.lbl_range_pill = QLabel("00:00.000 — 00:30.000", self._inner)
        self.lbl_range_pill.setFixedSize(148, 24)
        self.lbl_range_pill.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.lbl_range_pill.setToolTip("Rentang Marking Pink (Start — End)")
        self.lbl_range_pill.setStyleSheet("""
            background: qlineargradient(x1:0, y1:0, x2:1, y2:0, stop:0 #4a124a, stop:0.5 #6b1866, stop:1 #4a124a);
            color: #ff9eff;
            border: 1px solid #d500f9;
            border-radius: 12px;
            font-family: 'JetBrains Mono', Consolas, monospace;
            font-size: 10px;
            font-weight: 700;
            padding: 0px 8px;
        """)
        layout.addWidget(self.lbl_range_pill)

        # Hidden compatibility aliases for legacy callers
        self.lbl_start_range = QLabel("00:00.000", self._inner)
        self.lbl_start_range.setVisible(False)
        self.lbl_end_range = QLabel("00:30.000", self._inner)
        self.lbl_end_range.setVisible(False)

        # 4b. Direct Bank Play Container (Before Brightness)
        self._is_device_connected = False
        self._bank_counts = [0, 0, 0, 0]

        self.play_bank_container = QWidget(self._inner)
        self.play_bank_container.setStyleSheet("background: transparent; border: none;")
        pb_lay = QHBoxLayout(self.play_bank_container)
        pb_lay.setContentsMargins(0, 0, 0, 0)
        pb_lay.setSpacing(2)

        self.btn_play_bank = QPushButton("▶ Play Bank", self.play_bank_container)
        self.btn_play_bank.setCheckable(True)
        self.btn_play_bank.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btn_play_bank.setEnabled(False)
        self.btn_play_bank.setToolTip("Perangkat MixTrix Controller tidak terhubung.")
        self.btn_play_bank.setStyleSheet("""
            QPushButton {
                background-color: #162030;
                color: #00e5ff;
                border: 1px solid #00b0ff;
                border-radius: 6px;
                padding: 3px 6px;
                font-size: 10.5px;
                font-weight: bold;
            }
            QPushButton:hover {
                background-color: #00e5ff;
                color: #090b10;
            }
            QPushButton:checked {
                background-color: #093320;
                color: #00ff88;
                border: 1px solid #00e676;
            }
            QPushButton:disabled {
                background-color: #121620;
                color: #434e66;
                border-color: #1f2637;
            }
        """)
        self.btn_play_bank.setFixedWidth(86)
        self.btn_play_bank.clicked.connect(self._on_play_bank_clicked)
        pb_lay.addWidget(self.btn_play_bank)

        self.combo_play_bank = QComboBox(self.play_bank_container)
        self.combo_play_bank.addItems(["Bank 1", "Bank 2", "Bank 3", "Bank 4"])
        self.combo_play_bank.setSizeAdjustPolicy(QComboBox.SizeAdjustPolicy.AdjustToContents)
        self.combo_play_bank.setToolTip("Pilih Bank untuk diputar & disinkronkan di controller")
        self.combo_play_bank.setStyleSheet("""
            QComboBox {
                background-color: #161c28;
                color: #00e5ff;
                border: 1px solid #1f2637;
                border-radius: 6px;
                padding: 3px 6px 3px 6px;
                font-size: 10.5px;
                font-weight: bold;
            }
            QComboBox::drop-down {
                border: none;
                width: 12px;
            }
        """)
        self.combo_play_bank.setFixedWidth(70)
        self.combo_play_bank.currentIndexChanged.connect(self._on_bank_combo_changed)
        pb_lay.addWidget(self.combo_play_bank)
        self.play_bank_container.setVisible(False)
        layout.addWidget(self.play_bank_container)

        # 5. Global Brightness with shining Sun Vector Icon
        self.brightness_container = QWidget(self._inner)
        self.brightness_container.setStyleSheet("background: transparent; border: none;")
        bright_lay = QHBoxLayout(self.brightness_container)
        bright_lay.setContentsMargins(0, 0, 0, 0)
        bright_lay.setSpacing(2)

        self.icon_sun = SunBrightnessIcon(self.brightness_container, size=18)
        bright_lay.addWidget(self.icon_sun)

        self.combo_brightness = QComboBox(self.brightness_container)
        self.combo_brightness.addItems(["25%", "50%", "75%", "100%"])
        self.combo_brightness.setCurrentText("100%")
        self.combo_brightness.setSizeAdjustPolicy(QComboBox.SizeAdjustPolicy.AdjustToContents)
        self.combo_brightness.setStyleSheet("""
            QComboBox {
                background-color: #161c28;
                color: #ffffff;
                border: 1px solid #1f2637;
                border-radius: 6px;
                padding: 3px 6px 3px 6px;
                font-size: 10.5px;
                font-weight: bold;
            }
            QComboBox::drop-down {
                border: none;
                width: 12px;
            }
        """)
        self.combo_brightness.setFixedWidth(60)
        self.combo_brightness.currentTextChanged.connect(self._on_brightness_changed)
        bright_lay.addWidget(self.combo_brightness)
        layout.addWidget(self.brightness_container)

        # 7. Sequence Loop / Repeat Button (Vector Button - No Truncated Text)
        self.btn_loop = VectorButton("loop", self._inner, size=22, tooltip="Sequence Loop / Repeat")
        self.btn_loop.setCheckable(True)
        self.btn_loop.toggled.connect(self.seq_repeat_toggled.emit)
        layout.addWidget(self.btn_loop)

        # 8. Sync Marking Studio Button (Auto Beat moved to Audio/Video Inspector when clicking waveform)
        self.btn_automate_marking = QPushButton("Sync Marking", self._inner)
        self.btn_automate_marking.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btn_automate_marking.setToolTip("Sync Marking Studio: Otomasi Susun, Potong & Random Animasi Mengikuti Marking")
        self.btn_automate_marking.setStyleSheet("""
            QPushButton {
                background-color: #121c2c;
                color: #00e5ff;
                border: 1px solid #1e4268;
                border-radius: 6px;
                padding: 3px 5px;
                font-size: 10px;
                font-weight: 700;
            }
            QPushButton:hover {
                background-color: rgba(0, 229, 255, 0.18);
                border-color: #00f0ff;
                color: #ffffff;
            }
        """)
        self.btn_automate_marking.setFixedWidth(84)
        self.btn_automate_marking.clicked.connect(self.automate_to_marking_clicked.emit)
        layout.addWidget(self.btn_automate_marking)

        # 8B. Owner-Exclusive Canvas Studio Button (hidden until Owner Pro unlocked via Ctrl+Shift+Alt+M!)
        from ..core.pro_license import is_owner_pro_enabled
        from .vector_icons import make_ui_icon
        self.btn_canvas_pro = QPushButton("Canvas Studio", self._inner)
        self.btn_canvas_pro.setIcon(make_ui_icon("canvas", 14))
        self.btn_canvas_pro.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btn_canvas_pro.setToolTip("Buka Canvas Studio Multi-Device [Owner Pro]")
        self.btn_canvas_pro.setStyleSheet("""
            QPushButton {
                background: qlineargradient(x1:0, y1:0, x2:1, y2:0, stop:0 #1d1440, stop:1 #2e1065);
                color: #e9d5ff;
                border: 1px solid #a855f7;
                border-radius: 6px;
                padding: 3px 8px;
                font-size: 10px;
                font-weight: 700;
            }
            QPushButton:hover {
                background: qlineargradient(x1:0, y1:0, x2:1, y2:0, stop:0 #3b0764, stop:1 #6b21a8);
                color: #ffffff;
                border-color: #d8b4fe;
            }
        """)
        self.btn_canvas_pro.setFixedHeight(24)
        self.btn_canvas_pro.setVisible(False)
        self.btn_canvas_pro.clicked.connect(self.canvas_studio_clicked.emit)
        layout.addWidget(self.btn_canvas_pro)

        self.magnet_container = QWidget(self._inner)
        self.magnet_container.setStyleSheet("background: transparent; border: none;")
        self.magnet_container.setToolTip("Magnet: Aktifkan / Nonaktifkan Magnetic Snapping (Klip, Marking & Guide)")
        mag_lay = QHBoxLayout(self.magnet_container)
        mag_lay.setContentsMargins(0, 0, 0, 0)
        mag_lay.setSpacing(2)
        self.icon_mag = MagnetIconWidget(self.magnet_container, size=14)
        mag_lay.addWidget(self.icon_mag)
        self.chk_magnet = QCheckBox("", self.magnet_container)
        self.chk_magnet.setChecked(True)
        self.chk_magnet.setToolTip("Magnet: Aktifkan / Nonaktifkan Magnetic Snapping (Klip, Marking & Guide)")
        self.chk_magnet.setStyleSheet("QCheckBox { spacing: 0px; }")
        self.chk_magnet.setFixedWidth(18)
        mag_lay.addWidget(self.chk_magnet)
        layout.addWidget(self.magnet_container)

        self.chk_guide = QCheckBox("Guide", self._inner)
        self.chk_guide.setChecked(False)
        self.chk_guide.setToolTip("Aktifkan / Nonaktifkan Garis Bantu Kursor (Guide Line) — tekan M untuk buat Marking di posisi Guide")
        self.chk_guide.setStyleSheet("QCheckBox { color: #b8c7e0; font-weight: bold; font-size: 10px; spacing: 3px; } QCheckBox:hover { color: #00e5ff; }")
        self.chk_guide.setFixedWidth(52)
        self.chk_guide.toggled.connect(self.cursor_guide_toggled.emit)
        layout.addWidget(self.chk_guide)

        self.chk_follow_pink = QCheckBox("Follow Pink", self._inner)
        self.chk_follow_pink.setChecked(True)
        self.chk_follow_pink.setToolTip("Otomatis ikuti batas akhir Marking Pink ke materi terakhir di Timeline")
        self.chk_follow_pink.setStyleSheet("QCheckBox { color: #e040fb; font-weight: bold; font-size: 10px; spacing: 3px; } QCheckBox:hover { color: #ff80ff; }")
        self.chk_follow_pink.setFixedWidth(78)
        self.chk_follow_pink.toggled.connect(self.follow_pink_toggled.emit)
        layout.addWidget(self.chk_follow_pink)

        layout.addStretch()

        # 7. Undo & Redo (Custom Vector Buttons - No Emoji)
        self.btn_undo = VectorButton("undo", self._inner, size=22, tooltip="Undo (Ctrl+Z)")
        self.btn_undo.clicked.connect(self.undo_clicked.emit)
        layout.addWidget(self.btn_undo)

        self.btn_redo = VectorButton("redo", self._inner, size=22, tooltip="Redo (Ctrl+Shift+Z)")
        self.btn_redo.clicked.connect(self.redo_clicked.emit)
        layout.addWidget(self.btn_redo)

        # 8. Zoom Out & Zoom In (Custom Vector Buttons - No Emoji)
        self.btn_zoom_out = VectorButton("zoom_out", self._inner, size=22, tooltip="Zoom Out Timeline")
        self.btn_zoom_out.clicked.connect(self.zoom_out_clicked.emit)
        layout.addWidget(self.btn_zoom_out)

        self.btn_zoom_in = VectorButton("zoom_in", self._inner, size=22, tooltip="Zoom In Timeline")
        self.btn_zoom_in.clicked.connect(self.zoom_in_clicked.emit)
        layout.addWidget(self.btn_zoom_in)

        self.btn_zoom_fit = QPushButton("Fit", self._inner)
        self.btn_zoom_fit.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btn_zoom_fit.setToolTip("Zoom Fit Semua Materi & Lagu dalam 1 Layar (Shift+Z)")
        self.btn_zoom_fit.setStyleSheet("""
            QPushButton {
                background-color: #121c2c;
                color: #7dd3fc;
                border: 1px solid #1e4268;
                border-radius: 5px;
                padding: 2px 6px;
                font-size: 9.5px;
                font-weight: 700;
            }
            QPushButton:hover {
                background-color: #17304d;
                color: #ffffff;
                border-color: #00e5ff;
            }
        """)
        self.btn_zoom_fit.setFixedSize(32, 22)
        self.btn_zoom_fit.clicked.connect(self.zoom_fit_clicked.emit)
        layout.addWidget(self.btn_zoom_fit)

        # 9. Video Preview Toggle (Image 7: Video: [x])
        self.chk_video = QCheckBox("Video:", self._inner)
        self.chk_video.setLayoutDirection(Qt.LayoutDirection.RightToLeft)
        self.chk_video.setToolTip("Tampilkan / Sembunyikan Panel Video Preview (MP4)")
        self.chk_video.setStyleSheet("QCheckBox { color: #8da4be; font-size: 10px; font-weight: bold; margin-left: 0px; spacing: 3px; } QCheckBox:hover { color: #00e5ff; }")
        self.chk_video.setFixedWidth(56)
        self.chk_video.toggled.connect(self.video_toggled.emit)
        layout.addWidget(self.chk_video)

        # 10. Live Mirror Toggle (Studio Pro Pill Switch)
        self.btn_live_mirror = QPushButton("○ Live Mirror", self._inner)
        self.btn_live_mirror.setCheckable(True)
        self.btn_live_mirror.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btn_live_mirror.setToolTip("Stream tampilan simulator langsung ke Payung/Leviwand via USB tanpa perlu render")
        self.btn_live_mirror.setStyleSheet("""
            QPushButton {
                background-color: #0d1424;
                color: #8da4be;
                border: 1px solid #22304d;
                border-radius: 10px;
                padding: 2px 7px;
                font-size: 9.5px;
                font-weight: 700;
            }
            QPushButton:hover {
                border-color: #00e5ff;
                color: #ffffff;
            }
            QPushButton:checked {
                background: qlineargradient(x1:0, y1:0, x2:1, y2:0, stop:0 #00c853, stop:1 #00e5ff);
                color: #041016;
                border-color: #69f0ae;
                font-weight: 800;
            }
        """)
        self.btn_live_mirror.setFixedSize(82, 22)
        self.btn_live_mirror.toggled.connect(lambda on: self.btn_live_mirror.setText("● Live Mirror" if on else "○ Live Mirror"))
        self.btn_live_mirror.toggled.connect(self.live_mirror_toggled.emit)
        layout.addWidget(self.btn_live_mirror)

    def sync_layout_position(self):
        """Ensures toolbar snaps cleanly back to x=0 when panel widens (e.g. left panel hidden)."""
        if not hasattr(self, "scroll_area") or not hasattr(self, "_inner"):
            return
        lay = self._inner.layout()
        if lay:
            lay.invalidate()
            lay.activate()
        vp_w = self.scroll_area.viewport().width()
        min_w = self._inner.minimumSizeHint().width()
        hbar = self.scroll_area.horizontalScrollBar()
        if vp_w >= min_w or hbar.maximum() <= 0:
            hbar.setValue(0)
            self._inner.resize(max(vp_w, min_w), self.scroll_area.viewport().height())
            self._inner.move(0, 0)
        elif hbar.value() > hbar.maximum():
            hbar.setValue(hbar.maximum())
        self._inner.updateGeometry()
        self.scroll_area.viewport().update()

    def resizeEvent(self, event):
        super().resizeEvent(event)
        self.sync_layout_position()
        QTimer.singleShot(0, self.sync_layout_position)

    def wheelEvent(self, event):
        hbar = self.scroll_area.horizontalScrollBar()
        if hbar.maximum() > 0:
            delta = event.angleDelta().y() or event.angleDelta().x()
            if delta != 0:
                hbar.setValue(hbar.value() - int(delta / 2))
                event.accept()
                return
        super().wheelEvent(event)

    def set_playhead_time(self, time_sec: float):
        self.lbl_time.setText(format_timestamp(time_sec))

    def set_range(self, start_sec: float, end_sec: float):
        s_str = format_timestamp(start_sec)
        e_str = format_timestamp(end_sec)
        self.lbl_start_range.setText(s_str)
        self.lbl_end_range.setText(e_str)
        if hasattr(self, "lbl_range_pill"):
            self.lbl_range_pill.setText(f"{s_str} — {e_str}")

    def _on_speed_changed(self, text: str):
        val = float(text.replace("x", ""))
        self.speed_changed.emit(val)

    def _on_brightness_changed(self, text: str):
        val = float(text.replace("%", "")) / 100.0
        self.global_brightness_changed.emit(val)

    def set_bank_play_state(self, is_connected: bool, bank_counts: Optional[List[int]] = None):
        """
        Updates enabled/disabled state of Play Bank button:
        - Disabled cleanly if device is not connected.
        - Preserves last known bank counts if bank_counts is None.
        """
        self._is_device_connected = is_connected
        if bank_counts is not None:
            self._bank_counts = list(bank_counts)
        if not is_connected and self.btn_play_bank.isChecked():
            self.btn_play_bank.blockSignals(True)
            self.btn_play_bank.setChecked(False)
            self.btn_play_bank.blockSignals(False)
        if hasattr(self, "play_bank_container"):
            self.play_bank_container.setVisible(bool(is_connected))
        self._update_bank_play_button_state()
        self.sync_layout_position()

    def _update_bank_play_button_state(self):
        idx = self.combo_play_bank.currentIndex()
        bank_num = idx + 1
        count = self._bank_counts[idx] if idx < len(self._bank_counts) else 0

        if not self._is_device_connected:
            self.btn_play_bank.setEnabled(False)
            self.btn_play_bank.setText("▶ Play Bank")
            self.btn_play_bank.setToolTip("Perangkat MixTrix Controller tidak terhubung.")
        else:
            self.btn_play_bank.setEnabled(True)
            if self.btn_play_bank.isChecked():
                self.btn_play_bank.setText("● Sync Bank")
                self.btn_play_bank.setToolTip(
                    f"Sinkronisasi Live Timeline → Controller Bank {bank_num} AKTIF (geser timeline atau Play/Pause untuk mengontrol LED)."
                )
            else:
                self.btn_play_bank.setText("▶ Play Bank")
                hint = f" ({count} file)" if count > 0 else ""
                self.btn_play_bank.setToolTip(
                    f"Klik untuk Play & Sinkronkan Bank {bank_num}{hint} langsung dengan posisi timeline."
                )

    def _on_bank_combo_changed(self):
        if hasattr(self, "play_bank_container"):
            self.play_bank_container.setVisible(bool(self._is_device_connected))
        self._update_bank_play_button_state()
        self.sync_layout_position()
        if self._is_device_connected and self.btn_play_bank.isChecked():
            idx = self.combo_play_bank.currentIndex()
            self.bank_sync_toggled.emit(True, f"bank{idx + 1}")

    def _on_play_bank_clicked(self):
        idx = self.combo_play_bank.currentIndex()
        target_code = f"bank{idx + 1}"
        active = self.btn_play_bank.isChecked()
        if hasattr(self, "play_bank_container"):
            self.play_bank_container.setVisible(bool(self._is_device_connected))
        self._update_bank_play_button_state()
        self.sync_layout_position()
        self.bank_sync_toggled.emit(active, target_code)
        if active:
            self.play_bank_requested.emit(target_code)
