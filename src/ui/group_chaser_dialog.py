"""
Multi-Device Group Chaser / Wave Effect Dialog
Sequentially offsets clip start times across multiple devices to create ripples, cascades, and stage waves.
"""

from typing import List, Optional
from PySide6.QtWidgets import (
    QDialog, QVBoxLayout, QHBoxLayout, QLabel, QPushButton, QFrame,
    QCheckBox, QRadioButton, QButtonGroup, QDoubleSpinBox, QSlider,
    QScrollArea, QWidget, QMessageBox
)
from PySide6.QtCore import Qt, QPoint
from PySide6.QtGui import QColor, QFont
from ..core.project import TrisukaProject, TrackModel
from ..core.device_config import DeviceType
from .vector_icons import VectorButton

class GroupChaserDialog(QDialog):
    def __init__(self, project: TrisukaProject, parent=None):
        super().__init__(parent)
        self.project = project
        self.setWindowTitle("Multi-Device Group Chaser / Wave Effect")
        self.setWindowFlags(Qt.WindowType.Dialog | Qt.WindowType.FramelessWindowHint)
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground, True)
        self.setStyleSheet("QDialog { background-color: rgba(5, 7, 11, 0.75); }")
        self._drag_pos: Optional[QPoint] = None

        if parent:
            self.resize(parent.size())
        else:
            self.setFixedSize(560, 520)

        main_layout = QVBoxLayout(self)
        main_layout.setContentsMargins(0, 0, 0, 0)
        main_layout.setAlignment(Qt.AlignmentFlag.AlignCenter)

        # Main Card (520 x 480)
        self.card = QFrame(self)
        self.card.setObjectName("chaserCard")
        self.card.setFixedSize(520, 480)
        self.card.setStyleSheet("""
            QFrame#chaserCard {
                background-color: #0b1017;
                border: 2px solid #00e5ff;
                border-radius: 12px;
            }
        """)
        main_layout.addWidget(self.card)

        card_layout = QVBoxLayout(self.card)
        card_layout.setContentsMargins(18, 14, 18, 14)
        card_layout.setSpacing(12)

        # Header Bar
        hdr = QHBoxLayout()
        lbl_icon = QLabel("✦", self.card)
        lbl_icon.setStyleSheet("color: #00e5ff; font-size: 16px; font-weight: bold;")
        hdr.addWidget(lbl_icon)

        lbl_title = QLabel("Multi-Device Group Chaser / Wave Effect", self.card)
        lbl_title.setStyleSheet("color: #ffffff; font-size: 14px; font-weight: bold;")
        hdr.addWidget(lbl_title)
        hdr.addStretch()

        btn_close = VectorButton("close_x", self.card, size=28, tooltip="Tutup (Esc)")
        btn_close.clicked.connect(self.reject)
        hdr.addWidget(btn_close)
        card_layout.addLayout(hdr)

        lbl_desc = QLabel(
            "Otomatis mengatur waktu mulai klip antar device secara bertingkat untuk menciptakan efek ombak / ripple.",
            self.card
        )
        lbl_desc.setStyleSheet("color: #8899aa; font-size: 11px;")
        lbl_desc.setWordWrap(True)
        card_layout.addWidget(lbl_desc)

        # 1. Device Selection List
        lbl_sel = QLabel("Pilih Device Target:", self.card)
        lbl_sel.setStyleSheet("color: #00e5ff; font-size: 11px; font-weight: bold;")
        card_layout.addWidget(lbl_sel)

        scroll = QScrollArea(self.card)
        scroll.setWidgetResizable(True)
        scroll.setFixedHeight(110)
        scroll.setStyleSheet("QScrollArea { background-color: #080c12; border: 1px solid #1a2333; border-radius: 6px; }")
        
        dev_container = QWidget()
        dev_layout = QVBoxLayout(dev_container)
        dev_layout.setContentsMargins(8, 6, 8, 6)
        dev_layout.setSpacing(4)

        self.track_checkboxes = []
        for i, track in enumerate(self.project.tracks):
            if track.device_type in (DeviceType.UMBRELLA, DeviceType.UMBRELLA_V1):
                icon = "☂"
            elif track.device_type == DeviceType.COSTUME:
                icon = "🦺"
            else:
                icon = "✦"
            chk = QCheckBox(f"{icon} {track.name} ({len(track.clips)} clips)", dev_container)
            chk.setChecked(True)
            chk.setStyleSheet("""
                QCheckBox { color: #d0e0f5; font-size: 11px; }
                QCheckBox::indicator { width: 14px; height: 14px; border: 1px solid #00e5ff; border-radius: 3px; background: #0c121d; }
                QCheckBox::indicator:checked { background: #00e5ff; }
            """)
            dev_layout.addWidget(chk)
            self.track_checkboxes.append((track, chk))

        if not self.project.tracks:
            lbl_empty = QLabel("Tidak ada track/device aktif di timeline.", dev_container)
            lbl_empty.setStyleSheet("color: #667788; font-size: 11px; font-style: italic;")
            dev_layout.addWidget(lbl_empty)

        dev_layout.addStretch()
        scroll.setWidget(dev_container)
        card_layout.addWidget(scroll)

        # 2. Mode Selection (Cascade Patterns)
        lbl_mode = QLabel("Pola Ombak / Chaser Mode:", self.card)
        lbl_mode.setStyleSheet("color: #00e5ff; font-size: 11px; font-weight: bold;")
        card_layout.addWidget(lbl_mode)

        mode_box = QHBoxLayout()
        self.btn_group = QButtonGroup(self)

        self.rb_forward = QRadioButton("Forward Cascade (1 → N)", self.card)
        self.rb_forward.setChecked(True)
        self.rb_reverse = QRadioButton("Reverse Cascade (N → 1)", self.card)
        self.rb_center = QRadioButton("Center-Out Wave", self.card)

        for rb in (self.rb_forward, self.rb_reverse, self.rb_center):
            rb.setStyleSheet("""
                QRadioButton { color: #c0d0e8; font-size: 11px; }
                QRadioButton::indicator:checked { background: #00e5ff; border: 2px solid #ffffff; }
            """)
            self.btn_group.addButton(rb)
            mode_box.addWidget(rb)

        card_layout.addLayout(mode_box)

        # 3. Delay per Device (Spinbox + Slider)
        lbl_delay = QLabel("Step Delay Antar Device (detik):", self.card)
        lbl_delay.setStyleSheet("color: #00e5ff; font-size: 11px; font-weight: bold;")
        card_layout.addWidget(lbl_delay)

        delay_row = QHBoxLayout()
        self.spin_delay = QDoubleSpinBox(self.card)
        self.spin_delay.setRange(0.02, 5.0)
        self.spin_delay.setSingleStep(0.05)
        self.spin_delay.setValue(0.25)
        self.spin_delay.setStyleSheet("""
            QDoubleSpinBox {
                background-color: #0d1420;
                color: #00e5ff;
                border: 1px solid #1a2a40;
                border-radius: 4px;
                padding: 4px 8px;
                font-weight: bold;
                font-size: 12px;
            }
        """)

        self.slider_delay = QSlider(Qt.Orientation.Horizontal, self.card)
        self.slider_delay.setRange(2, 500) # 0.02 to 5.00s (val / 100)
        self.slider_delay.setValue(25) # 0.25s
        self.slider_delay.setStyleSheet("""
            QSlider::groove:horizontal { height: 4px; background: #162235; border-radius: 2px; }
            QSlider::sub-page:horizontal { background: #00e5ff; border-radius: 2px; }
            QSlider::handle:horizontal { background: #ffffff; width: 14px; margin-top: -5px; margin-bottom: -5px; border-radius: 7px; }
        """)

        self.slider_delay.valueChanged.connect(lambda v: self.spin_delay.setValue(v / 100.0))
        self.spin_delay.valueChanged.connect(lambda v: self.slider_delay.setValue(int(v * 100)))

        delay_row.addWidget(self.slider_delay, 1)
        delay_row.addWidget(self.spin_delay)
        card_layout.addLayout(delay_row)

        self.chk_preserve_anchor = QCheckBox("Pertahankan posisi waktu klip saat ini (tidak tarik ke 0.0s)", self.card)
        self.chk_preserve_anchor.setChecked(True)
        self.chk_preserve_anchor.setStyleSheet("""
            QCheckBox { color: #b8c8e2; font-size: 11px; margin-top: 2px; }
            QCheckBox::indicator { width: 14px; height: 14px; border: 1px solid #00e5ff; border-radius: 3px; background: #0c121d; }
            QCheckBox::indicator:checked { background: #00e5ff; }
        """)
        card_layout.addWidget(self.chk_preserve_anchor)

        card_layout.addStretch()

        # Action Buttons
        btn_box = QHBoxLayout()
        btn_box.setSpacing(10)
        btn_box.addStretch()

        btn_cancel = QPushButton("Batal", self.card)
        btn_cancel.setCursor(Qt.CursorShape.PointingHandCursor)
        btn_cancel.setStyleSheet("""
            QPushButton {
                background-color: #162030;
                color: #a0b0c8;
                border: 1px solid #283650;
                border-radius: 6px;
                padding: 7px 18px;
                font-size: 11px;
            }
            QPushButton:hover { background-color: #202d44; color: #ffffff; }
        """)
        btn_cancel.clicked.connect(self.reject)
        btn_box.addWidget(btn_cancel)

        btn_apply = QPushButton("✦ Terapkan Wave Effect", self.card)
        btn_apply.setCursor(Qt.CursorShape.PointingHandCursor)
        btn_apply.setStyleSheet("""
            QPushButton {
                background-color: #00e5ff;
                color: #090b10;
                border: none;
                border-radius: 6px;
                padding: 7px 20px;
                font-size: 12px;
                font-weight: bold;
            }
            QPushButton:hover { background-color: #33ebff; }
        """)
        btn_apply.clicked.connect(self._apply_chaser)
        btn_box.addWidget(btn_apply)

        card_layout.addLayout(btn_box)

    def _apply_chaser(self):
        selected_tracks = [t for t, chk in self.track_checkboxes if chk.isChecked()]
        if len(selected_tracks) < 2:
            QMessageBox.information(self, "Wave Effect", "Pilih minimal 2 device untuk menerapkan efek ombak/chaser.")
            return

        step_delay = self.spin_delay.value()
        n = len(selected_tracks)

        # Push undo state before modifying
        self.project.push_undo_state()

        # Anchor cascade either to earliest clip start across selected tracks (preserve position) or 0.0s
        starts = [min(c.start_time for c in t.clips) for t in selected_tracks if t.clips]
        anchor_t = min(starts) if (getattr(self, "chk_preserve_anchor", None) and self.chk_preserve_anchor.isChecked() and starts) else 0.0

        # Calculate time offsets for each track
        for i, track in enumerate(selected_tracks):
            if self.rb_forward.isChecked():
                offset = i * step_delay
            elif self.rb_reverse.isChecked():
                offset = (n - 1 - i) * step_delay
            else: # Center-Out
                center = (n - 1) / 2.0
                offset = abs(i - center) * step_delay

            # Find earliest clip start in this track to anchor
            if not track.clips:
                continue
            min_start = min(c.start_time for c in track.clips)
            shift_delta = (anchor_t + offset) - min_start

            for clip in track.clips:
                clip.start_time = max(0.0, clip.start_time + shift_delta)

        # Update end range if needed
        max_end = self.project.get_last_clip_end_time()
        if max_end > self.project.end_range:
            self.project.end_range = max_end + 2.0

        self.accept()

    def mousePressEvent(self, event):
        if hasattr(self, "card"):
            card_geo = self.card.geometry()
            pos = event.position().toPoint()
            if not card_geo.contains(pos):
                self.reject()
                return
            if pos.y() - card_geo.top() <= 50:
                self._drag_pos = event.globalPosition().toPoint() - self.card.pos()
                event.accept()
                return
        super().mousePressEvent(event)

    def mouseMoveEvent(self, event):
        if self._drag_pos is not None and (event.buttons() & Qt.MouseButton.LeftButton):
            self.card.move(event.globalPosition().toPoint() - self._drag_pos)
            event.accept()
            return
        super().mouseMoveEvent(event)

    def mouseReleaseEvent(self, event):
        self._drag_pos = None
        super().mouseReleaseEvent(event)

    def keyPressEvent(self, event):
        if event.key() == Qt.Key.Key_Escape:
            self.reject()
            return
        super().keyPressEvent(event)
