"""
Smart Beat Auto-Marking & Timeline-to-Marking Automation Dialogs for MixTrix Composer.
- SmartBeatMarkerDialog: generates 6 distinct beat marker candidates from audio/video soundtrack,
  previews markers interactively on a multi-band waveform HUD, and optionally auto-fills
  music-synced random animations onto the timeline.
- TimelineMarkingAutomationDialog: modern 2-tab studio UI combining AI Music-Synced Random
  Animation Generation (Tab 1) and Sequential Fit / Slice / Fill / Snap clip tools (Tab 2).
"""

import os
from typing import List, Dict, Any, Optional, Tuple
import numpy as np
from PySide6.QtWidgets import (
    QDialog, QVBoxLayout, QHBoxLayout, QGridLayout, QLabel, QPushButton, QSlider,
    QListWidget, QListWidgetItem, QCheckBox, QRadioButton, QButtonGroup,
    QFrame, QWidget, QDoubleSpinBox, QComboBox, QMessageBox, QTabWidget
)
from PySide6.QtCore import Qt, Signal, QPoint, QPointF
from PySide6.QtGui import QPainter, QColor, QPen, QFont, QPolygonF, QPixmap
from ..core.path_utils import get_resource_path
from .vector_icons import VectorButton

from ..core.project import TrisukaProject, TrackModel, TimelineClipModel
from ..core.audio_manager import AudioManager
from ..core.marking_automation import (
    get_sorted_marker_times,
    apply_beat_markers_to_project,
    fit_clips_to_markers,
    slice_clips_at_markers,
    fill_markers_with_clips,
    snap_clips_to_markers,
    generate_music_synced_random_clips,
)


_COLOR_THEME_OPTIONS: List[Tuple[str, str]] = [
    ("Auto Energi Musik (Tenang → Panas saat Drop)", "auto_energy"),
    ("Warna Asli Animasi (.bin / .gif Original)", "original"),
    ("Cyberpunk Neon (Cyan & Magenta)", "cyber_neon"),
    ("Fire & Gold (Merah, Oranye & Emas)", "fire_gold"),
    ("Ocean Aurora (Biru, Tosca & Violet)", "ocean_aurora"),
    ("Emerald Matrix (Hijau Neon & Cyan)", "emerald_matrix"),
]

_PACING_OPTIONS: List[Tuple[str, int]] = [
    ("Adaptif Pintar (Drop Cepat, Tenang Mengalir)", 0),
    ("Setiap 1 Marking (Cepat / 1 Beat)", 1),
    ("Setiap 2 Marking (Sedang / 2 Beat)", 2),
    ("Setiap 4 Marking (Halus / 1 Bar)", 4),
]

_SHARED_DIALOG_QSS = """
QDialog {
    background-color: #060a16;
    color: #e6edf5;
    font-family: 'Inter', 'Segoe UI', sans-serif;
}
QLabel { color: #d6e2f0; }
QFrame#headerBanner {
    background: qlineargradient(x1:0, y1:0, x2:1, y2:0, stop:0 #0b1224, stop:1 #160c26);
    border: 1px solid rgba(139, 92, 246, 0.55);
    border-radius: 8px;
}
QFrame#sectionCard {
    background-color: #0b1020;
    border: 1px solid rgba(124, 77, 255, 0.35);
    border-radius: 8px;
}
QFrame#aiCard {
    background: qlineargradient(x1:0, y1:0, x2:1, y2:0, stop:0 #0c1428, stop:1 #180d29);
    border: 1px solid rgba(224, 64, 251, 0.45);
    border-radius: 8px;
}
QFrame#optionSubCard {
    background-color: #0e1428;
    border: 1px solid rgba(124, 77, 255, 0.35);
    border-radius: 6px;
}
QWidget#tabPage {
    background: transparent;
    border: none;
}
QListWidget {
    background-color: #060914;
    border: 1px solid rgba(124, 77, 255, 0.35);
    border-radius: 8px;
    padding: 5px;
    outline: none;
}
QListWidget::item {
    background-color: #0c1224;
    border: 1px solid #1e2848;
    border-radius: 6px;
    padding: 8px 11px;
    margin-bottom: 5px;
    color: #dbe6f5;
}
QListWidget::item:hover {
    border-color: #8b5cf6;
    background-color: #131b35;
}
QListWidget::item:selected {
    background: qlineargradient(x1:0, y1:0, x2:1, y2:0, stop:0 #0c263e, stop:1 #241038);
    border: 1px solid #00e5ff;
    color: #ffffff;
}
QTabWidget::pane {
    border: 1px solid rgba(124, 77, 255, 0.35);
    border-radius: 8px;
    background-color: #070b17;
    top: -1px;
}
QTabBar::tab {
    background-color: #0d1326;
    color: #93a7c8;
    border: 1px solid rgba(124, 77, 255, 0.30);
    border-bottom: none;
    border-top-left-radius: 6px;
    border-top-right-radius: 6px;
    padding: 7px 16px;
    margin-right: 4px;
    font-weight: 600;
    font-size: 12px;
}
QTabBar::tab:selected {
    background: qlineargradient(x1:0, y1:0, x2:1, y2:0, stop:0 #00d2ff, stop:0.55 #7c4dff, stop:1 #e040fb);
    color: #ffffff;
    border-color: #38f6ff;
}
QTabBar::tab:hover:!selected {
    background-color: #161f38;
    color: #38f6ff;
}
QComboBox, QDoubleSpinBox {
    background-color: #141e30;
    border: 1px solid #2a3f63;
    border-radius: 6px;
    padding: 3px 10px;
    color: #eaf2fc;
    font-size: 11.5px;
}
QComboBox::drop-down {
    border: none;
    width: 22px;
}
QComboBox QAbstractItemView {
    background-color: #101725;
    color: #eaf2fc;
    border: 1px solid #2a3f63;
    selection-background-color: #0f2d45;
    selection-color: #00e5ff;
    padding: 4px;
}
QLabel {
    background: transparent;
    border: none;
}
QComboBox:hover, QDoubleSpinBox:hover {
    border-color: #00e5ff;
}
QRadioButton, QCheckBox {
    background: transparent;
    border: none;
    color: #dce7f5;
    spacing: 8px;
    font-size: 11.5px;
    padding: 2px 0px;
}
QRadioButton::indicator {
    width: 14px;
    height: 14px;
    border-radius: 8px;
    border: 1.5px solid #4a6588;
    background-color: #0c121e;
}
QRadioButton::indicator:hover {
    border-color: #00e5ff;
}
QRadioButton::indicator:checked {
    border: 2px solid #00e5ff;
    background-color: #00e5ff;
}
QSlider::groove:horizontal {
    height: 6px;
    background: #142036;
    border-radius: 3px;
}
QSlider::sub-page:horizontal {
    background: #00b4d8;
    border-radius: 3px;
}
QSlider::handle:horizontal {
    background: #00e5ff;
    border: 2px solid #09121e;
    width: 14px;
    height: 14px;
    margin: -5px 0;
    border-radius: 7px;
}
QPushButton {
    background-color: #141f33;
    border: 1px solid #283b5e;
    border-radius: 6px;
    padding: 7px 14px;
    color: #e2ecf8;
    font-weight: 600;
    font-size: 12px;
}
QPushButton:hover {
    border-color: #00e5ff;
    background-color: #1a2b46;
}
QPushButton#primaryCta {
    background-color: #0077b6;
    border: 1px solid #00e5ff;
    color: #ffffff;
    font-weight: bold;
    padding: 8px 16px;
}
QPushButton#primaryCta:hover {
    background-color: #0096c7;
}
QPushButton#aiCta {
    background: qlineargradient(x1:0, y1:0, x2:1, y2:0, stop:0 #0077b6, stop:1 #7b2cbf);
    border: 1px solid #00e5ff;
    color: #ffffff;
    font-weight: bold;
    padding: 9px 18px;
    font-size: 12px;
}
QPushButton#aiCta:hover {
    background: qlineargradient(x1:0, y1:0, x2:1, y2:0, stop:0 #0096c7, stop:1 #9d4edd);
}
"""


def _populate_combo(combo: QComboBox, options: List[Tuple[str, Any]]):
    combo.clear()
    for label, val in options:
        combo.addItem(label, val)


def _resolve_scope_tracks(
    project: TrisukaProject,
    active_track: Optional[TrackModel],
    scope_key: str,
) -> Tuple[List[TrackModel], bool]:
    """Returns (target_tracks, sync_across_tracks) for 'active', 'all' / 'all_varied', or 'all_sync'."""
    if scope_key in ("all", "all_varied"):
        return list(project.tracks), False
    if scope_key == "all_sync":
        return list(project.tracks), True
    if active_track and active_track in project.tracks:
        return [active_track], False
    return ([project.tracks[0]] if project.tracks else []), False


class BeatPreviewCanvas(QWidget):
    """Multi-layered waveform, bass-energy glow & beat marker studio preview canvas."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setMinimumHeight(98)
        self.setMaximumHeight(114)
        self.peaks: np.ndarray = np.zeros(0, dtype=np.float32)
        self.bass_peaks: np.ndarray = np.zeros(0, dtype=np.float32)
        self.duration_sec: float = 1.0
        self.markers: List[float] = []
        self.range_start: Optional[float] = None
        self.range_end: Optional[float] = None
        self.bpm: float = 0.0

    def set_data(
        self,
        peaks: np.ndarray,
        duration_sec: float,
        markers: List[float],
        range_start: Optional[float] = None,
        range_end: Optional[float] = None,
        bass_peaks: Optional[np.ndarray] = None,
        bpm: float = 0.0,
    ):
        self.peaks = peaks if peaks is not None else np.zeros(0, dtype=np.float32)
        self.bass_peaks = bass_peaks if bass_peaks is not None else np.zeros(0, dtype=np.float32)
        self.duration_sec = max(0.1, float(duration_sec))
        self.markers = markers or []
        self.range_start = range_start
        self.range_end = range_end
        self.bpm = float(bpm or 0.0)
        self.update()

    def paintEvent(self, event):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, False)
        w = self.width()
        h = self.height()

        painter.fillRect(0, 0, w, h, QColor("#060a14"))
        # Subtle gridlines
        painter.setPen(QPen(QColor("#111c33"), 1))
        painter.drawLine(1, int(h * 0.28), w - 2, int(h * 0.28))
        painter.drawLine(1, int(h * 0.56), w - 2, int(h * 0.56))
        painter.drawLine(1, int(h * 0.84), w - 2, int(h * 0.84))

        hud_h = 22
        body_top = hud_h + 2
        body_h = max(20, h - body_top - 4)
        mid_y = body_top + body_h / 2.0
        max_amp = max(6.0, (body_h - 8) / 2.0)

        # Active Play Range highlight
        if self.range_start is not None and self.range_end is not None and self.duration_sec > 0:
            x0 = int((max(0.0, self.range_start) / self.duration_sec) * w)
            x1 = int((min(self.duration_sec, self.range_end) / self.duration_sec) * w)
            if x1 > x0:
                painter.fillRect(x0, body_top, x1 - x0, body_h, QColor(0, 229, 255, 22))
                painter.setPen(QPen(QColor(0, 229, 255, 90), 1))
                painter.drawLine(x0, body_top, x0, h - 2)
                painter.drawLine(x1, body_top, x1, h - 2)

        # Center line
        painter.setPen(QPen(QColor("#152238"), 1))
        painter.drawLine(2, int(mid_y), w - 2, int(mid_y))

        # Waveform + Bass glow bars
        n = len(self.peaks)
        nb = len(self.bass_peaks)
        if n > 0:
            for x in range(2, w - 2, 2):
                idx = min(n - 1, int((x / float(max(1, w))) * n))
                val = float(self.peaks[idx])
                if val > 0.01:
                    amp = max(1.0, val * max_amp)
                    painter.setPen(QPen(QColor("#00b4d8"), 1))
                    painter.drawLine(x, int(mid_y - amp), x, int(mid_y + amp))
                if nb > 0:
                    b_idx = min(nb - 1, int((x / float(max(1, w))) * nb))
                    b_val = float(self.bass_peaks[b_idx])
                    if b_val > 0.25:
                        b_amp = max(1.0, b_val * (max_amp * 0.55))
                        painter.setPen(QPen(QColor(224, 64, 251, 150), 1))
                        painter.drawLine(x, int(mid_y - b_amp), x, int(mid_y + b_amp))
        else:
            painter.setPen(QColor("#415570"))
            painter.setFont(QFont("Segoe UI", 9))
            painter.drawText(w // 2 - 90, int(mid_y + 4), "Waveform audio / MP4 preview")

        # Beat Marker lines + top diamond notches
        if self.markers and self.duration_sec > 0:
            last_mx = -99
            for t in self.markers:
                if 0.0 <= t <= self.duration_sec:
                    mx = int((t / self.duration_sec) * (w - 4)) + 2
                    if mx - last_mx < 2:
                        continue
                    last_mx = mx
                    painter.setPen(QPen(QColor(0, 240, 255, 200), 1))
                    painter.drawLine(mx, body_top + 4, mx, h - 2)
                    painter.setBrush(QColor("#ffaa00"))
                    painter.setPen(Qt.PenStyle.NoPen)
                    painter.drawPolygon(QPolygonF([
                        QPointF(mx, body_top),
                        QPointF(mx + 3.5, body_top + 4),
                        QPointF(mx, body_top + 8),
                        QPointF(mx - 3.5, body_top + 4),
                    ]))

        # Reset brush so subsequent drawRect calls do not fill the canvas!
        painter.setBrush(Qt.BrushStyle.NoBrush)

        # Top HUD strip
        painter.fillRect(1, 1, w - 2, hud_h - 1, QColor("#091120"))
        painter.setPen(QPen(QColor("#1c2b48"), 1))
        painter.drawLine(0, hud_h, w, hud_h)

        # Outer border
        painter.setBrush(Qt.BrushStyle.NoBrush)
        painter.setPen(QPen(QColor("#1e3352"), 1))
        painter.drawRect(0, 0, w - 1, h - 1)

        avg_iv = 0.0
        if len(self.markers) >= 2:
            avg_iv = (self.markers[-1] - self.markers[0]) / max(1, len(self.markers) - 1)
        bpm_txt = f"~{self.bpm:.0f} BPM  •  " if self.bpm > 0 else ""
        iv_txt = f"  •  Avg ~{avg_iv:.2f} dtk" if avg_iv > 0 else ""
        painter.setPen(QColor("#00e5ff"))
        painter.setFont(QFont("JetBrains Mono", 8, QFont.Weight.Bold))
        painter.drawText(10, 15, f"{bpm_txt}{len(self.markers)} Marking{iv_txt}  •  Durasi {self.duration_sec:.1f} dtk")


class SmartBeatMarkerDialog(QDialog):
    """
    Dialog interaktif berdesain modern untuk generate beberapa opsi Beat Marking dari musik,
    memilih hasil deteksi paling pas, dan (opsional) langsung mengisi animasi acak yang sinkron musik.
    """

    markers_applied = Signal(int)

    def __init__(
        self,
        project: TrisukaProject,
        audio_mgr: AudioManager,
        video_peaks: Optional[np.ndarray] = None,
        video_duration: float = 0.0,
        active_track: Optional[TrackModel] = None,
        parent=None,
    ):
        super().__init__(parent)
        self.project = project
        self.audio_mgr = audio_mgr
        self.video_peaks = video_peaks
        self.video_duration = video_duration
        self.active_track = active_track
        self.candidates: Dict[str, Dict[str, Any]] = {}
        self._selected_id: str = "beat_1_2"
        self.generated_clips_count: int = 0

        self.setWindowTitle("Auto Beat Marking — MixTrix Composer")
        self.setMinimumSize(700, 610)
        self.resize(740, 650)
        self.setStyleSheet(_SHARED_DIALOG_QSS)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(14, 14, 14, 14)
        layout.setSpacing(10)

        # 1. Header Banner
        header = QFrame(self)
        header.setObjectName("headerBanner")
        hdr_lay = QHBoxLayout(header)
        hdr_lay.setContentsMargins(14, 10, 14, 10)
        hdr_lay.setSpacing(10)

        hdr_text = QVBoxLayout()
        hdr_text.setSpacing(2)
        lbl_head = QLabel("Auto Beat Marking", header)
        lbl_head.setStyleSheet("font-size: 14px; font-weight: bold; color: #00e5ff;")
        lbl_sub = QLabel(
            "Pilih pola ketukan terbaik pada lagu/MP4 Anda, lalu terapkan sebagai marking ke timeline.",
            header,
        )
        lbl_sub.setStyleSheet("font-size: 11px; color: #90a7c7;")
        lbl_sub.setWordWrap(True)
        hdr_text.addWidget(lbl_head)
        hdr_text.addWidget(lbl_sub)
        hdr_lay.addLayout(hdr_text, 1)

        bpm_val = float(getattr(self.audio_mgr, "estimated_bpm", 120.0) or 120.0)
        self.lbl_bpm_badge = QLabel(f"♪ {bpm_val:.0f} BPM", header)
        self.lbl_bpm_badge.setStyleSheet(
            "background-color: #0c2638; border: 1px solid #00e5ff; border-radius: 6px; "
            "padding: 6px 10px; color: #00e5ff; font-weight: bold; font-size: 12px;"
        )
        hdr_lay.addWidget(self.lbl_bpm_badge)
        layout.addWidget(header)

        # 2. Waveform + Live Beat Marker Preview
        self.canvas = BeatPreviewCanvas(self)
        layout.addWidget(self.canvas)

        # 3. Candidate Preset Selector List
        self.list_candidates = QListWidget(self)
        self.list_candidates.setMinimumHeight(175)
        self.list_candidates.currentRowChanged.connect(self._on_candidate_selected)
        layout.addWidget(self.list_candidates, 1)

        # 4. Tuning Controls Card
        tune_box = QFrame(self)
        tune_box.setObjectName("sectionCard")
        tune_lay = QVBoxLayout(tune_box)
        tune_lay.setContentsMargins(12, 8, 12, 8)
        tune_lay.setSpacing(6)

        row_sens = QHBoxLayout()
        row_sens.addWidget(QLabel("Sensitivitas Ketukan:", tune_box))
        self.slider_sens = QSlider(Qt.Orientation.Horizontal, tune_box)
        self.slider_sens.setRange(15, 95)
        self.slider_sens.setValue(55)
        self.lbl_sens_val = QLabel("55%", tune_box)
        self.lbl_sens_val.setFixedWidth(40)
        self.lbl_sens_val.setStyleSheet("color: #00e5ff; font-weight: bold;")
        self.slider_sens.valueChanged.connect(self._on_params_changed)
        row_sens.addWidget(self.slider_sens, 1)
        row_sens.addWidget(self.lbl_sens_val)
        tune_lay.addLayout(row_sens)

        row_gap = QHBoxLayout()
        row_gap.addWidget(QLabel("Jarak Min Antar Marking:", tune_box))
        self.spin_min_gap = QDoubleSpinBox(tune_box)
        self.spin_min_gap.setRange(0.12, 5.0)
        self.spin_min_gap.setSingleStep(0.05)
        self.spin_min_gap.setValue(0.30)
        self.spin_min_gap.setSuffix(" dtk")
        self.spin_min_gap.valueChanged.connect(self._on_params_changed)
        row_gap.addWidget(self.spin_min_gap)

        row_gap.addSpacing(14)
        self.chk_only_range = QCheckBox("Hanya di Play Range (Pin Merah-Biru)", tune_box)
        self.chk_only_range.toggled.connect(self._refresh_preview)
        row_gap.addWidget(self.chk_only_range)
        row_gap.addStretch()
        tune_lay.addLayout(row_gap)
        layout.addWidget(tune_box)

        # 5. Integrated Random Music-Synced Animation Card
        self.ai_fill_box = QFrame(self)
        self.ai_fill_box.setObjectName("aiCard")
        ai_lay = QVBoxLayout(self.ai_fill_box)
        ai_lay.setContentsMargins(12, 9, 12, 9)
        ai_lay.setSpacing(6)

        self.chk_auto_populate = QCheckBox(
            "🎲 Langsung isi timeline dengan Random Animasi Pintar menyesuaikan musik (Bass, Drop & BPM)",
            self.ai_fill_box,
        )
        self.chk_auto_populate.setStyleSheet("font-weight: bold; color: #7ef9ff; font-size: 12px;")
        self.chk_auto_populate.toggled.connect(self._on_auto_populate_toggled)
        ai_lay.addWidget(self.chk_auto_populate)

        grid_ai = QGridLayout()
        grid_ai.setContentsMargins(20, 2, 0, 0)
        grid_ai.setHorizontalSpacing(10)
        grid_ai.setVerticalSpacing(5)

        grid_ai.addWidget(QLabel("Pola Pergantian:", self.ai_fill_box), 0, 0)
        self.combo_ai_pacing = QComboBox(self.ai_fill_box)
        _populate_combo(self.combo_ai_pacing, _PACING_OPTIONS)
        grid_ai.addWidget(self.combo_ai_pacing, 0, 1)

        grid_ai.addWidget(QLabel("Tema Warna:", self.ai_fill_box), 0, 2)
        self.combo_ai_theme = QComboBox(self.ai_fill_box)
        _populate_combo(self.combo_ai_theme, _COLOR_THEME_OPTIONS)
        grid_ai.addWidget(self.combo_ai_theme, 0, 3)

        grid_ai.addWidget(QLabel("Target Track:", self.ai_fill_box), 1, 0)
        self.combo_ai_scope = QComboBox(self.ai_fill_box)
        active_name = self.active_track.name if self.active_track else "Track Pertama"
        _populate_combo(self.combo_ai_scope, [
            (f"Track Aktif ({active_name})", "active"),
            (f"Semua Device ({len(self.project.tracks)} — Variasi Acak)", "all_varied"),
            (f"Semua Device ({len(self.project.tracks)} — Seragam)", "all_sync"),
        ])
        grid_ai.addWidget(self.combo_ai_scope, 1, 1)

        self.chk_ai_smart_sync = QCheckBox("Mode Pintar (Speed & Animasi ikut Energi Lagu)", self.ai_fill_box)
        self.chk_ai_smart_sync.setChecked(True)
        grid_ai.addWidget(self.chk_ai_smart_sync, 1, 2, 1, 2)
        grid_ai.setColumnStretch(1, 1)
        grid_ai.setColumnStretch(3, 1)

        ai_lay.addLayout(grid_ai)
        layout.addWidget(self.ai_fill_box)

        # 6. Action Buttons
        btn_row = QHBoxLayout()
        self.btn_regen = QPushButton("↻ Analisis Ulang", self)
        self.btn_regen.clicked.connect(self._recompute_candidates)
        btn_row.addWidget(self.btn_regen)
        btn_row.addStretch()

        self.btn_merge = QPushButton("➕ Tambah ke Marking", self)
        self.btn_merge.clicked.connect(lambda: self._apply(replace=False))
        btn_row.addWidget(self.btn_merge)

        self.btn_replace = QPushButton("✓ Terapkan Pilihan Marking", self)
        self.btn_replace.setObjectName("primaryCta")
        self.btn_replace.clicked.connect(lambda: self._apply(replace=True))
        btn_row.addWidget(self.btn_replace)

        btn_cancel = QPushButton("Batal", self)
        btn_cancel.clicked.connect(self.reject)
        btn_row.addWidget(btn_cancel)
        layout.addLayout(btn_row)

        self._on_auto_populate_toggled(False)
        self._recompute_candidates()

    def _on_auto_populate_toggled(self, checked: bool):
        for w in (self.combo_ai_pacing, self.combo_ai_theme, self.combo_ai_scope, self.chk_ai_smart_sync):
            w.setEnabled(checked)
        if checked:
            self.btn_replace.setText("✓ Terapkan Marking & Isi Random Animasi")
        else:
            self.btn_replace.setText("✓ Terapkan Pilihan Marking")

    def _on_params_changed(self):
        self.lbl_sens_val.setText(f"{self.slider_sens.value()}%")
        self._recompute_candidates()

    def _recompute_candidates(self):
        sens = self.slider_sens.value() / 100.0
        min_gap = self.spin_min_gap.value()
        self.candidates = self.audio_mgr.generate_beat_candidates(
            sensitivity=sens,
            min_interval=min_gap,
            fallback_peaks=self.video_peaks,
            fallback_duration=self.video_duration,
        )
        bpm_val = float(getattr(self.audio_mgr, "estimated_bpm", 120.0) or 120.0)
        self.lbl_bpm_badge.setText(f"♪ {bpm_val:.0f} BPM")

        prev_id = self._selected_id
        self.list_candidates.blockSignals(True)
        self.list_candidates.clear()

        preferred_order = ["bass_kick", "transients", "beat_1_1", "beat_1_2", "beat_1_4", "drops_climax"]
        select_row = 0
        for key in preferred_order:
            c = self.candidates.get(key)
            if not c:
                continue
            markers = c["markers"]
            avg_iv = c.get("avg_interval", 0.0)
            iv_text = f"~{avg_iv:.2f} dtk" if avg_iv > 0 else "—"
            text = f"{c['title']}   •   [{len(markers)} Titik | Interval {iv_text}]\n    {c['desc']}"
            item = QListWidgetItem(text)
            item.setData(Qt.ItemDataRole.UserRole, key)
            self.list_candidates.addItem(item)
            if key == prev_id:
                select_row = self.list_candidates.count() - 1

        if self.list_candidates.count() > 0:
            self.list_candidates.setCurrentRow(select_row)
            self._selected_id = self.list_candidates.item(select_row).data(Qt.ItemDataRole.UserRole)
        self.list_candidates.blockSignals(False)
        self._refresh_preview()

    def _on_candidate_selected(self, row: int):
        item = self.list_candidates.item(row)
        if item is not None:
            self._selected_id = item.data(Qt.ItemDataRole.UserRole)
            self._refresh_preview()

    def _get_filtered_markers(self) -> List[float]:
        cand = self.candidates.get(self._selected_id)
        if not cand:
            return []
        audio_offset = float(getattr(self.project, "audio_start_time", 0.0)) if self.audio_mgr.is_loaded() else 0.0
        pts = [round(t + audio_offset, 3) for t in cand["markers"] if (t + audio_offset) >= 0.0]
        if self.chk_only_range.isChecked():
            r0 = min(self.project.start_range, self.project.end_range)
            r1 = max(self.project.start_range, self.project.end_range)
            pts = [t for t in pts if r0 <= t <= r1]
        return pts

    def _refresh_preview(self):
        if self.audio_mgr.is_loaded() and len(self.audio_mgr.waveform_peaks) > 0:
            peaks = self.audio_mgr.waveform_peaks
            bass = getattr(self.audio_mgr, "bass_peaks", None)
            dur = max(0.1, self.audio_mgr.duration_sec)
            audio_off = float(getattr(self.project, "audio_start_time", 0.0))
        else:
            peaks = self.video_peaks if self.video_peaks is not None else np.zeros(0, dtype=np.float32)
            bass = getattr(self.audio_mgr, "bass_peaks", None) if len(getattr(self.audio_mgr, "bass_peaks", [])) > 0 else None
            dur = max(0.1, self.video_duration)
            audio_off = 0.0

        cand = self.candidates.get(self._selected_id)
        raw_pts = list(cand["markers"]) if cand else []
        if self.chk_only_range.isChecked():
            r0 = min(self.project.start_range, self.project.end_range) - audio_off
            r1 = max(self.project.start_range, self.project.end_range) - audio_off
            raw_pts = [t for t in raw_pts if r0 <= t <= r1]

        r0_vis = (self.project.start_range - audio_off) if self.chk_only_range.isChecked() else None
        r1_vis = (self.project.end_range - audio_off) if self.chk_only_range.isChecked() else None
        bpm_val = float(getattr(self.audio_mgr, "estimated_bpm", 0.0) or 0.0)
        self.canvas.set_data(peaks, dur, raw_pts, r0_vis, r1_vis, bass_peaks=bass, bpm=bpm_val)

    def _apply(self, replace: bool = True):
        pts = self._get_filtered_markers()
        if not pts:
            QMessageBox.warning(
                self,
                "Belum Ada Marking",
                "Tidak ada titik beat yang terdeteksi pada rentang ini. Coba naikkan sensitivitas atau pilih mode beat lain.",
            )
            return

        added = apply_beat_markers_to_project(self.project, pts, replace=replace, label_prefix="Beat")
        self.generated_clips_count = 0

        if self.chk_auto_populate.isChecked() and self.project.tracks:
            targets, sync_tracks = _resolve_scope_tracks(
                self.project, self.active_track, self.combo_ai_scope.currentData()
            )
            marker_times = get_sorted_marker_times(self.project)
            audio_off = float(getattr(self.project, "audio_start_time", 0.0)) if self.audio_mgr.is_loaded() else 0.0
            self.generated_clips_count = generate_music_synced_random_clips(
                tracks=targets,
                marker_times=marker_times,
                audio_mgr=self.audio_mgr,
                fallback_peaks=self.video_peaks,
                fallback_duration=self.video_duration,
                audio_offset=audio_off,
                smart_music_sync=self.chk_ai_smart_sync.isChecked(),
                include_procedural=True,
                include_bin_gif=True,
                color_theme=self.combo_ai_theme.currentData(),
                step_markers=int(self.combo_ai_pacing.currentData()),
                start_from_zero=True,
                clear_existing=True,
                sync_across_tracks=sync_tracks,
            )
            self.project.sync_end_range_after_edit()

        self.markers_applied.emit(added)
        self.accept()


class TimelineMarkingAutomationDialog(QDialog):
    """
    Studio Otomasi Timeline & Random Animasi Musik Pintar:
    - Tab 1: Random Animasi Musik Pintar (AI) menyesuaikan BPM, Bass, Drop & Energi Lagu.
    - Tab 2: Susun, Potong (Slice), Isi Celah, atau Snap Klip yang Sudah Ada ke Marking.
    """

    def __init__(
        self,
        project: TrisukaProject,
        active_track: Optional[TrackModel],
        selected_clips: List[TimelineClipModel],
        on_open_beat_generator=None,
        audio_mgr: Optional[AudioManager] = None,
        video_peaks: Optional[np.ndarray] = None,
        video_duration: float = 0.0,
        parent=None,
    ):
        super().__init__(parent)
        self.project = project
        self.active_track = active_track
        self.selected_clips = list(selected_clips or [])
        self.on_open_beat_generator = on_open_beat_generator
        self.audio_mgr = audio_mgr
        self.video_peaks = video_peaks
        self.video_duration = float(video_duration or 0.0)
        self.result_message: str = ""
        self._drag_pos: Optional[QPoint] = None

        self.setWindowTitle("Sync Marking Studio")
        self.setWindowFlags(Qt.WindowType.Dialog | Qt.WindowType.FramelessWindowHint)
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground, True)
        self.setStyleSheet("QDialog { background-color: rgba(5, 7, 11, 0.75); }")

        if parent:
            self.resize(parent.size())
        else:
            self.setFixedSize(780, 680)

        outer_layout = QVBoxLayout(self)
        outer_layout.setContentsMargins(0, 0, 0, 0)
        outer_layout.setAlignment(Qt.AlignmentFlag.AlignCenter)

        # Main Glassmorphic Modal Card — Compact & Clean
        self.card = QFrame(self)
        self.card.setObjectName("cueSyncCard")
        self.card.setFixedSize(660, 470)
        self.card.setStyleSheet("""
            QFrame#cueSyncCard {
                background-color: #0c1017;
                border: 1.5px solid #223048;
                border-radius: 12px;
            }
            QFrame#cueSyncCard QLabel {
                background: transparent;
                border: none;
                padding: 0px;
            }
        """ + _SHARED_DIALOG_QSS)
        outer_layout.addWidget(self.card)

        layout = QVBoxLayout(self.card)
        layout.setContentsMargins(18, 14, 18, 14)
        layout.setSpacing(10)

        # 0. Top Modal Title Bar
        title_bar = QHBoxLayout()
        title_bar.setContentsMargins(2, 0, 2, 0)
        header_path = get_resource_path("assets/icons/header_banner.png")
        if os.path.exists(header_path):
            lbl_banner = QLabel(self.card)
            lbl_banner.setPixmap(QPixmap(header_path).scaledToHeight(24, Qt.TransformationMode.SmoothTransformation))
            lbl_banner.setStyleSheet("background: transparent; border: none; margin-right: 6px;")
            lbl_banner.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents, True)
            title_bar.addWidget(lbl_banner)
        else:
            lbl_brand = QLabel("Sync Marking Studio", self.card)
            lbl_brand.setStyleSheet("color: #ffffff; font-weight: bold; font-size: 14px;")
            lbl_brand.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents, True)
            title_bar.addWidget(lbl_brand)

        lbl_sub = QLabel("— Sync Marking Studio", self.card)
        lbl_sub.setStyleSheet("color: #8899aa; font-size: 11px; margin-left: 4px;")
        lbl_sub.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents, True)
        title_bar.addWidget(lbl_sub)
        title_bar.addStretch()

        btn_close_x = VectorButton("close_x", self.card, size=28, tooltip="Tutup Dialog (Esc)")
        btn_close_x.clicked.connect(self.reject)
        title_bar.addWidget(btn_close_x)
        layout.addLayout(title_bar)

        # 1. Live Music & Marker Status Banner
        from ..core.marking_automation import analyze_song_summary
        song_info = analyze_song_summary(self.audio_mgr, self.video_peaks, self.video_duration)

        header = QFrame(self.card)
        header.setObjectName("headerBanner")
        hdr_lay = QVBoxLayout(header)
        hdr_lay.setContentsMargins(14, 9, 14, 9)
        hdr_lay.setSpacing(3)

        self.lbl_marker_info = QLabel(header)
        self.lbl_marker_info.setWordWrap(True)
        hdr_lay.addWidget(self.lbl_marker_info)

        self.lbl_music_analysis = QLabel(song_info["summary"], header)
        self.lbl_music_analysis.setWordWrap(True)
        self.lbl_music_analysis.setStyleSheet("color: #7dd3fc; font-size: 10.5px;")
        hdr_lay.addWidget(self.lbl_music_analysis)
        layout.addWidget(header)

        # 2. Ultra-Clean 3-Tab Workspace
        self.tabs = QTabWidget(self.card)
        layout.addWidget(self.tabs, 1)

        active_name = self.active_track.name if self.active_track else "Track Pertama"

        # ==================== TAB 1: AUTO BEAT MARKING (SIMPLE & PATEN) ====================
        tab_beat = QWidget()
        tab_beat.setObjectName("tabPage")
        beat_lay = QVBoxLayout(tab_beat)
        beat_lay.setContentsMargins(14, 14, 14, 14)
        beat_lay.setSpacing(12)

        bcfg_card = QFrame(tab_beat)
        bcfg_card.setObjectName("sectionCard")
        bgrid = QGridLayout(bcfg_card)
        bgrid.setContentsMargins(14, 14, 14, 14)
        bgrid.setHorizontalSpacing(14)
        bgrid.setVerticalSpacing(12)

        bgrid.addWidget(QLabel("Gaya Ketukan:", bcfg_card), 0, 0)
        self.combo_beat_preset = QComboBox(bcfg_card)
        self.combo_beat_preset.setFixedHeight(32)
        _populate_combo(self.combo_beat_preset, [
            ("Auto Pintar — Drop & Beat Utama (Rekomendasi)", "smart"),
            ("Cepat / Rapat — Setiap Ketukan Tempo (1/1 Beat)", "fast"),
            ("Santai — Perubahan Bagian & Drop Besar Saja", "chill"),
        ])
        bgrid.addWidget(self.combo_beat_preset, 0, 1)
        bgrid.setColumnStretch(1, 1)

        lbl_beat_note = QLabel(
            "Otomatis mendengarkan musik (BPM, Bass, Drop & bagian hening) untuk membuat titik marking paling pas.",
            bcfg_card,
        )
        lbl_beat_note.setWordWrap(True)
        lbl_beat_note.setStyleSheet("color: #8ea4be; font-size: 11px;")
        bgrid.addWidget(lbl_beat_note, 1, 0, 1, 2)
        beat_lay.addWidget(bcfg_card)

        beat_lay.addStretch()

        beat_btns = QHBoxLayout()
        beat_btns.setSpacing(8)
        beat_btns.addStretch()
        self.btn_run_auto_beat = QPushButton("⚡ Buat Auto Beat Marking", tab_beat)
        self.btn_run_auto_beat.setObjectName("aiCta")
        self.btn_run_auto_beat.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btn_run_auto_beat.clicked.connect(self._execute_inline_auto_beat)
        beat_btns.addWidget(self.btn_run_auto_beat)

        btn_close_0 = QPushButton("Tutup", tab_beat)
        btn_close_0.setCursor(Qt.CursorShape.PointingHandCursor)
        btn_close_0.clicked.connect(self.reject)
        beat_btns.addWidget(btn_close_0)
        beat_lay.addLayout(beat_btns)

        self.tabs.addTab(tab_beat, "Auto Beat Marking")

        # ==================== TAB 2: AI ANIMASI MUSIK (SIMPLE & PATEN) ====================
        tab_rand = QWidget()
        tab_rand.setObjectName("tabPage")
        rand_lay = QVBoxLayout(tab_rand)
        rand_lay.setContentsMargins(14, 14, 14, 14)
        rand_lay.setSpacing(12)

        cfg_card = QFrame(tab_rand)
        cfg_card.setObjectName("sectionCard")
        cfg_grid = QGridLayout(cfg_card)
        cfg_grid.setContentsMargins(14, 14, 14, 14)
        cfg_grid.setHorizontalSpacing(14)
        cfg_grid.setVerticalSpacing(11)

        cfg_grid.addWidget(QLabel("Target Track:", cfg_card), 0, 0)
        self.combo_rand_scope = QComboBox(cfg_card)
        self.combo_rand_scope.setFixedHeight(32)
        _populate_combo(self.combo_rand_scope, [
            (f"Track Aktif ({active_name})", "active"),
            (f"Semua Device ({len(self.project.tracks)} — Variasi)", "all_varied"),
            (f"Semua Device ({len(self.project.tracks)} — Seragam)", "all_sync"),
        ])
        cfg_grid.addWidget(self.combo_rand_scope, 0, 1)

        cfg_grid.addWidget(QLabel("Tema Warna:", cfg_card), 1, 0)
        self.combo_rand_theme = QComboBox(cfg_card)
        self.combo_rand_theme.setFixedHeight(32)
        _populate_combo(self.combo_rand_theme, _COLOR_THEME_OPTIONS)
        cfg_grid.addWidget(self.combo_rand_theme, 1, 1)

        cfg_grid.addWidget(QLabel("Sumber Materi:", cfg_card), 2, 0)
        src_row = QHBoxLayout()
        src_row.setSpacing(14)
        self.chk_src_procedural = QCheckBox("Animasi Prosedural", cfg_card)
        self.chk_src_procedural.setChecked(True)
        self.chk_src_library = QCheckBox("Library (.bin / .gif)", cfg_card)
        self.chk_src_library.setChecked(True)
        src_row.addWidget(self.chk_src_procedural)
        src_row.addWidget(self.chk_src_library)
        src_row.addStretch()
        cfg_grid.addLayout(src_row, 2, 1)

        lbl_ai_note = QLabel(
            "AI otomatis mengatur Flash/Strobe Hz sesuai BPM, Audio Reactive saat drop, Fade Out saat musik turun, & mati (blackout) saat musik hening.",
            cfg_card,
        )
        lbl_ai_note.setWordWrap(True)
        lbl_ai_note.setStyleSheet("color: #8ea4be; font-size: 11px;")
        cfg_grid.addWidget(lbl_ai_note, 3, 0, 1, 2)
        cfg_grid.setColumnStretch(1, 1)
        rand_lay.addWidget(cfg_card)

        rand_lay.addStretch()

        rand_btns = QHBoxLayout()
        rand_btns.setSpacing(8)
        rand_btns.addStretch()
        self.btn_generate_random = QPushButton("✦ Generate Animasi Pintar", tab_rand)
        self.btn_generate_random.setObjectName("aiCta")
        self.btn_generate_random.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btn_generate_random.clicked.connect(self._execute_random_animation)
        rand_btns.addWidget(self.btn_generate_random)

        btn_close_1 = QPushButton("Tutup", tab_rand)
        btn_close_1.setCursor(Qt.CursorShape.PointingHandCursor)
        btn_close_1.clicked.connect(self.reject)
        rand_btns.addWidget(btn_close_1)
        rand_lay.addLayout(rand_btns)

        self.tabs.addTab(tab_rand, "AI Animasi Musik")

        # ==================== TAB 3: SUSUN KLIP ADA (SIMPLE) ====================
        tab_arrange = QWidget()
        tab_arrange.setObjectName("tabPage")
        arr_lay = QVBoxLayout(tab_arrange)
        arr_lay.setContentsMargins(14, 14, 14, 14)
        arr_lay.setSpacing(10)

        scope_row = QHBoxLayout()
        scope_row.setSpacing(10)
        scope_row.addWidget(QLabel("Target Track:", tab_arrange))
        self.combo_scope = QComboBox(tab_arrange)
        self.combo_scope.setFixedHeight(30)
        self.combo_scope.addItem(f"Track Aktif ({active_name})", "active")
        self.combo_scope.addItem(f"Semua Device ({len(self.project.tracks)} track)", "all")
        scope_row.addWidget(self.combo_scope, 1)
        arr_lay.addLayout(scope_row)

        mode_box = QFrame(tab_arrange)
        mode_box.setObjectName("sectionCard")
        mode_lay = QVBoxLayout(mode_box)
        mode_lay.setContentsMargins(12, 10, 12, 10)
        mode_lay.setSpacing(9)

        self.btn_group = QButtonGroup(self)
        self.rb_fit = QRadioButton("1. Susun && Pas-kan Klip ke Antar-Marking (Sequential Fit)", mode_box)
        self.rb_fit.setChecked(True)
        self.rb_slice = QRadioButton("2. Potong (Slice) Klip Panjang di Semua Titik Marking", mode_box)
        self.rb_fill = QRadioButton("3. Isi Celah Marking dengan Klip Terpilih (Clone Pattern)", mode_box)
        self.rb_snap = QRadioButton("4. Snap Awal Klip ke Marking Terdekat", mode_box)

        for rb in (self.rb_fit, self.rb_slice, self.rb_fill, self.rb_snap):
            self.btn_group.addButton(rb)
            mode_lay.addWidget(rb)
        arr_lay.addWidget(mode_box)
        arr_lay.addStretch()

        btns = QHBoxLayout()
        btns.addStretch()
        self.btn_apply = QPushButton("Terapkan ke Timeline", tab_arrange)
        self.btn_apply.setObjectName("primaryCta")
        self.btn_apply.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btn_apply.clicked.connect(self._execute)
        btns.addWidget(self.btn_apply)

        btn_cancel = QPushButton("Tutup", tab_arrange)
        btn_cancel.setCursor(Qt.CursorShape.PointingHandCursor)
        btn_cancel.clicked.connect(self.reject)
        btns.addWidget(btn_cancel)
        arr_lay.addLayout(btns)

        self.tabs.addTab(tab_arrange, "Susun Klip Ada")

        marker_times = get_sorted_marker_times(self.project)
        self._refresh_marker_summary(marker_times)

    def showEvent(self, event):
        super().showEvent(event)
        if self.parent():
            self.setGeometry(self.parent().rect())

    def mousePressEvent(self, event):
        if hasattr(self, "card"):
            card_geo = self.card.geometry()
            pos = event.position().toPoint()
            if not card_geo.contains(pos):
                self.reject()
                return
            if pos.y() - card_geo.top() <= 68:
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

    def _execute_inline_auto_beat(self):
        """Runs Smart Auto Beat Marking directly inside Sync Marking Studio Tab 1!"""
        preset = self.combo_beat_preset.currentData() or "smart"
        if preset == "fast":
            sens_f, min_gap, cand_key = 0.72, 0.30, "beat_1_1"
        elif preset == "chill":
            sens_f, min_gap, cand_key = 0.48, 1.20, "drops_climax"
        else:
            sens_f, min_gap, cand_key = 0.62, 0.45, "bass_kick"

        timestamps: List[float] = []
        audio_offset = float(getattr(self.project, "audio_start_time", 0.0) or 0.0)

        if self.audio_mgr is not None and self.audio_mgr.is_loaded():
            cands = self.audio_mgr.generate_beat_candidates(
                sensitivity=sens_f,
                min_interval=min_gap,
                fallback_peaks=self.video_peaks,
                fallback_duration=self.video_duration,
            )
            cand = cands.get(cand_key) or next(iter(cands.values()), None)
            raw_beats = list(cand.get("markers", [])) if cand else []
            if preset == "smart" and cands.get("drops_climax"):
                merged = sorted(raw_beats + list(cands["drops_climax"].get("markers", [])))
                dedup: List[float] = []
                for t in merged:
                    if not dedup or (t - dedup[-1]) >= max(0.20, min_gap * 0.7):
                        dedup.append(t)
                raw_beats = dedup
            timestamps = [round(audio_offset + float(b), 3) for b in raw_beats if (audio_offset + float(b)) >= 0.0]
        elif self.video_peaks is not None and len(self.video_peaks) > 10 and self.video_duration > 0.5:
            mgr = AudioManager()
            cands = mgr.generate_beat_candidates(
                sensitivity=sens_f,
                min_interval=min_gap,
                fallback_peaks=self.video_peaks,
                fallback_duration=self.video_duration,
            )
            cand = cands.get(cand_key) or next(iter(cands.values()), None)
            timestamps = [round(float(b), 3) for b in (cand.get("markers", []) if cand else [])]
        else:
            QMessageBox.information(
                self,
                "Audio Belum Dimuat",
                "Silakan masukkan file musik (MP3/WAV) atau video MP4 ke timeline terlebih dahulu agar Auto Beat Marking bisa mendengarkan musiknya."
            )
            return

        if not timestamps:
            QMessageBox.information(self, "Auto Beat Marking", "Tidak ada titik beat yang terdeteksi pada audio ini.")
            return

        added = apply_beat_markers_to_project(self.project, timestamps, replace=True, label_prefix="Beat")
        marker_times = get_sorted_marker_times(self.project)
        self._refresh_marker_summary(marker_times)
        self.result_message = f"Auto Beat Marking selesai: {added} titik beat ditambahkan ke timeline!"
        win = self.parent()
        if win and hasattr(win, "timeline_view"):
            win.timeline_view.ruler.update()
            win.timeline_view.playhead_overlay.update()
        # Switch smoothly to Tab 2 (AI Animasi Musik) so user can generate right away
        self.tabs.setCurrentIndex(1)
        QMessageBox.information(
            self,
            "Auto Beat Marking Berhasil",
            f"Berhasil membuat {added} titik Beat Marking di timeline!\n\n"
            f"Sekarang klik '✦ Generate Animasi Pintar' di tab AI Animasi Musik."
        )

    def _refresh_marker_summary(self, marker_times: List[float]):
        if not marker_times:
            self.lbl_marker_info.setText(
                "Belum ada Marking aktif — buat lewat Tab 1 (Auto Beat Marking) atau langsung Generate di Tab 2."
            )
            self.lbl_marker_info.setStyleSheet("font-size: 11px; font-weight: 600; color: #ffab00;")
        else:
            self.lbl_marker_info.setText(
                f"Marking Aktif: {len(marker_times)} titik ({marker_times[0]:.2f}s → {marker_times[-1]:.2f}s)"
            )
            self.lbl_marker_info.setStyleSheet("font-size: 11px; font-weight: 600; color: #8be9fd;")

    def _open_generator(self):
        if self.on_open_beat_generator:
            self.on_open_beat_generator()
            self._refresh_marker_summary(get_sorted_marker_times(self.project))

    def _get_target_tracks(self) -> List[TrackModel]:
        targets, _ = _resolve_scope_tracks(
            self.project, self.active_track, self.combo_scope.currentData()
        )
        return targets

    def _ensure_markers_for_random(self) -> List[float]:
        marker_times = get_sorted_marker_times(self.project)
        if marker_times:
            return marker_times

        has_audio = self.audio_mgr is not None and len(getattr(self.audio_mgr, "waveform_peaks", [])) > 10
        has_video = self.video_peaks is not None and len(self.video_peaks) > 10 and self.video_duration > 0.1
        if not has_audio and not has_video:
            return []

        mgr = self.audio_mgr if self.audio_mgr is not None else AudioManager()
        cands = mgr.generate_beat_candidates(
            sensitivity=0.60,
            min_interval=0.45,
            fallback_peaks=self.video_peaks,
            fallback_duration=self.video_duration,
        )
        picked = cands.get("bass_kick") or cands.get("beat_1_2") or next(iter(cands.values()), None)
        if not picked or not picked.get("markers"):
            return []

        audio_off = float(getattr(self.project, "audio_start_time", 0.0)) if (self.audio_mgr is not None and self.audio_mgr.is_loaded()) else 0.0
        pts = [round(t + audio_off, 3) for t in picked["markers"] if (t + audio_off) >= 0.0]
        if pts:
            apply_beat_markers_to_project(self.project, pts, replace=True, label_prefix="Beat")
        return get_sorted_marker_times(self.project)

    def _execute_random_animation(self):
        if not self.chk_src_procedural.isChecked() and not self.chk_src_library.isChecked():
            QMessageBox.warning(self, "Sumber Kosong", "Pilih minimal satu sumber animasi (Prosedural atau Library .bin/.gif).")
            return

        if not self.project.tracks:
            QMessageBox.warning(self, "Belum Ada Track", "Tambahkan minimal 1 device track di timeline.")
            return

        marker_times = self._ensure_markers_for_random()
        if not marker_times:
            QMessageBox.warning(
                self,
                "Belum Ada Marking / Audio",
                "Masukkan file musik (MP3/WAV/MP4) atau buat marking terlebih dahulu di timeline.",
            )
            return

        targets, sync_tracks = _resolve_scope_tracks(
            self.project, self.active_track, self.combo_rand_scope.currentData()
        )
        if not targets:
            return

        self.project.push_undo_state()
        audio_off = (
            float(getattr(self.project, "audio_start_time", 0.0))
            if (self.audio_mgr is not None and self.audio_mgr.is_loaded())
            else 0.0
        )
        placed = generate_music_synced_random_clips(
            tracks=targets,
            marker_times=marker_times,
            audio_mgr=self.audio_mgr,
            fallback_peaks=self.video_peaks,
            fallback_duration=self.video_duration,
            audio_offset=audio_off,
            smart_music_sync=True,
            include_procedural=self.chk_src_procedural.isChecked(),
            include_bin_gif=self.chk_src_library.isChecked(),
            color_theme=self.combo_rand_theme.currentData(),
            step_markers=0,
            start_from_zero=True,
            clear_existing=True,
            sync_across_tracks=sync_tracks,
        )
        self.project.sync_end_range_after_edit()
        self.project.is_modified = True
        self.result_message = f"AI Animasi Musik: {placed} klip ditempatkan (auto Flash Hz, Fade Out & Blackout hening)!"
        self.accept()

    def _execute(self):
        marker_times = get_sorted_marker_times(self.project)
        if not marker_times:
            QMessageBox.warning(
                self,
                "Belum Ada Marking",
                "Belum ada marking di timeline. Buat dulu di Tab 1 (Auto Beat Marking) atau tekan [M].",
            )
            return

        tracks = self._get_target_tracks()
        if not tracks:
            QMessageBox.warning(self, "Belum Ada Track", "Tambahkan minimal 1 device track di timeline.")
            return

        self.project.push_undo_state()
        from_zero = True

        if self.rb_fit.isChecked():
            n = fit_clips_to_markers(tracks, marker_times, loop_pattern=True, start_from_zero=from_zero)
            self.result_message = f"Otomasi Fit: {n} klip disusun pas mengikuti marking!"
        elif self.rb_slice.isChecked():
            n = slice_clips_at_markers(tracks, marker_times)
            self.result_message = f"Otomasi Slice: Terbentuk {n} potongan klip baru di titik marking!"
        elif self.rb_fill.isChecked():
            templates = list(self.selected_clips)
            if not templates and tracks[0].clips:
                templates = [tracks[0].clips[0]]
            n = fill_markers_with_clips(tracks, templates, marker_times, start_from_zero=from_zero)
            self.result_message = f"Otomasi Fill: {n} klip ditempel ke semua celah marking!"
        else:
            n = snap_clips_to_markers(tracks, marker_times)
            self.result_message = f"Otomasi Snap: {n} klip ditarik pas ke marking terdekat!"

        self.project.sync_end_range_after_edit()
        self.project.is_modified = True
        self.accept()
