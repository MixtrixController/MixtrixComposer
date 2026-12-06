"""
Mixtrix Spatial FX Lab — Standalone Sandbox Preview (Point 3 Testbed)
=====================================================================
Aplikasi test terpisah (TIDAK mengubah src/ atau firmware inti) untuk menguji:
  1. 3D Spatial Shockwave (gelombang meter 3D lintas Payung & Kostum + Click Epicenter)
  2. Stage Comet Chase (bola energi 3D terbang melintasi koordinat panggung [x, y, z])
  3. Payung -> Kostum Energy Flow (aliran plasma apex payung -> rim -> visor/dada/kaki kostum)
  4. Show Climax Combo + Live Drag & Moving Choreography Formation

Jalankan langsung:
    python test_spatial_fx_sandbox.py
"""

from __future__ import annotations

import math
import os
import sys
import time
from typing import Dict, List, Optional, Tuple

import numpy as np
from PySide6.QtCore import Qt, QTimer
from PySide6.QtGui import QColor, QFont
from PySide6.QtWidgets import (
    QApplication,
    QButtonGroup,
    QCheckBox,
    QComboBox,
    QFrame,
    QHBoxLayout,
    QLabel,
    QMainWindow,
    QPushButton,
    QSlider,
    QSpinBox,
    QVBoxLayout,
    QWidget,
)

# Pastikan root repo ada di sys.path agar import src.* bekerja di mana pun script dipanggil
_ROOT_DIR = os.path.dirname(os.path.abspath(__file__))
if _ROOT_DIR not in sys.path:
    sys.path.insert(0, _ROOT_DIR)

from src.core.device_config import CostumeDeviceConfig, DeviceType, UmbrellaDeviceConfig
from src.ui.stage_3d_view import Stage3DCanvas


# ---------------------------------------------------------------------------
# Color Palettes (vectorized LUT sampling: t in [0, 1] -> RGB uint8)
# ---------------------------------------------------------------------------
PALETTES: Dict[str, List[Tuple[int, int, int]]] = {
    "Cyber Cyan-Violet": [
        (4, 12, 32),
        (0, 215, 255),
        (120, 85, 255),
        (255, 55, 210),
        (240, 252, 255),
    ],
    "Solar Gold-Crimson": [
        (24, 6, 4),
        (255, 70, 20),
        (255, 185, 20),
        (255, 245, 160),
    ],
    "Aurora Emerald-Magenta": [
        (4, 22, 18),
        (16, 235, 165),
        (45, 175, 255),
        (235, 70, 255),
    ],
    "Electric Ice-White": [
        (8, 16, 38),
        (35, 130, 255),
        (110, 230, 255),
        (255, 255, 255),
    ],
    "Rainbow Neon": [
        (255, 35, 90),
        (255, 190, 20),
        (40, 245, 130),
        (30, 200, 255),
        (185, 70, 255),
    ],
}


def sample_palette(palette_name: str, values: np.ndarray) -> np.ndarray:
    """Maps scalar array values in [0, 1] -> (N, 3) float32 RGB [0..255]."""
    stops = PALETTES.get(palette_name) or PALETTES["Cyber Cyan-Violet"]
    n_stops = len(stops)
    arr = np.asarray(stops, dtype=np.float32)  # (K, 3)
    v = np.clip(values, 0.0, 1.0) * (n_stops - 1)
    idx0 = np.floor(v).astype(np.int32)
    idx1 = np.minimum(idx0 + 1, n_stops - 1)
    frac = (v - idx0)[:, None]
    return arr[idx0] * (1.0 - frac) + arr[idx1] * frac


# ---------------------------------------------------------------------------
# Precomputed Device Geometry Templates (matching Stage3DCanvas world coords)
# ---------------------------------------------------------------------------
class SpatialGeometryCache:
    """Precomputes 1,352 umbrella & 320 costume local 3D coords + vertical flow coords."""

    def __init__(self):
        # Umbrella local coords (exact match to Stage3DCanvas._dome_local_*)
        u_raw = UmbrellaDeviceConfig.get_led_positions()
        nx = np.array([p[0] for p in u_raw], dtype=np.float32)
        ny = np.array([p[1] for p in u_raw], dtype=np.float32)
        r = np.sqrt(np.clip(nx * nx + ny * ny, 0.0, 1.0))
        r2 = r * r
        self.umb_lx = nx * 0.53
        self.umb_ly = ny * 0.53
        self.umb_lz = (1.0 - r2) * 0.19
        # Canopy vertical flow coord: 0.0 = Top Apex -> 1.0 = Outer Rim
        self.umb_flow_p = np.clip(r, 0.0, 1.0).astype(np.float32)
        # Angle around umbrella center for subtle swirl harmonics
        self.umb_angle = np.arctan2(ny, nx).astype(np.float32)

        # Costume local coords (exact match to Stage3DCanvas._costume_local_*)
        c_raw = CostumeDeviceConfig.get_led_positions()
        c_depths = CostumeDeviceConfig.get_led_3d_depth()
        self.cost_lx = np.array(
            [(p[0] / 0.80) * (CostumeDeviceConfig.PHYS_W * 0.5) for p in c_raw],
            dtype=np.float32,
        )
        self.cost_ly = np.array(
            [nd * (CostumeDeviceConfig.PHYS_D * 0.5) for nd in c_depths],
            dtype=np.float32,
        )
        self.cost_lz = np.array(
            [((p[1] + 1.0) * 0.5) * CostumeDeviceConfig.PHYS_H for p in c_raw],
            dtype=np.float32,
        )
        # Body vertical flow coord seamlessly continuing from Umbrella Rim (1.0) down to Boots (2.05)
        c_ny = np.array([p[1] for p in c_raw], dtype=np.float32)
        self.cost_flow_p = (1.04 + ((0.96 - c_ny) / 1.92)).astype(np.float32)

    def umbrella_world_xyz(self, px: float, py: float, pz: float, tilt_rad: float) -> np.ndarray:
        ct = math.cos(tilt_rad)
        st = math.sin(tilt_rad)
        wy = (self.umb_ly * ct - self.umb_lz * st) + py
        wz = (self.umb_ly * st + self.umb_lz * ct) + pz
        wx = self.umb_lx + px
        return np.column_stack([wx, wy, wz]).astype(np.float32)

    def costume_world_xyz(self, px: float, py: float, pz: float) -> np.ndarray:
        z_foot = max(0.0, float(pz) - 0.90)
        return np.column_stack([
            self.cost_lx + px,
            self.cost_ly + py,
            self.cost_lz + z_foot,
        ]).astype(np.float32)


# ---------------------------------------------------------------------------
# Stage Formations & Linked Units
# ---------------------------------------------------------------------------
def build_formation(formation_name: str, umb_tilt_deg: float) -> Tuple[list, dict, dict]:
    """Creates paired (Umbrella + Linked Costume) performers across realistic stage positions."""
    tilt_rad = math.radians(umb_tilt_deg)
    performers_xy: List[Tuple[float, float]] = []

    if formation_name == "Circle Showcase (6 Pair)":
        n = 6
        rx, ry = 3.3, 1.85
        for i in range(n):
            ang = math.radians(210.0 + i * (360.0 / n))
            performers_xy.append((round(math.cos(ang) * rx, 2), round(math.sin(ang) * ry, 2)))
    elif formation_name == "V-Formation (6 Pair)":
        performers_xy = [
            (-3.8, 1.55),
            (-2.1, 0.35),
            (-0.7, -0.95),
            (0.7, -0.95),
            (2.1, 0.35),
            (3.8, 1.55),
        ]
    elif formation_name == "2-Row Battle Stage (6 Pair)":
        performers_xy = [
            (-2.6, -1.05),
            (0.0, -1.25),
            (2.6, -1.05),
            (-3.2, 1.15),
            (0.0, 1.35),
            (3.2, 1.15),
        ]
    else:  # "Diamond Hero (4 Pair)"
        performers_xy = [
            (0.0, -1.45),
            (-2.6, 0.10),
            (2.6, 0.10),
            (0.0, 1.65),
        ]

    tracks: list = []
    positions: Dict[str, Tuple[float, float, float, float]] = {}
    links: Dict[str, str] = {}

    for idx, (x, y) in enumerate(performers_xy, start=1):
        uid = f"umb_{idx}"
        cid = f"cost_{idx}"
        tracks.append({
            "track_id": uid,
            "name": f"Payung {idx}",
            "device_type": DeviceType.UMBRELLA,
            "led_colors": np.zeros((UmbrellaDeviceConfig.TOTAL_LEDS, 3), dtype=np.uint8),
        })
        tracks.append({
            "track_id": cid,
            "name": f"Kostum {idx}",
            "device_type": DeviceType.COSTUME,
            "led_colors": np.zeros((CostumeDeviceConfig.TOTAL_LEDS, 3), dtype=np.uint8),
        })
        # Costume stands on stage floor (pz=0.90); paired Umbrella hovers slightly forward & above head
        positions[cid] = (x, y, 0.90, math.pi * 0.5)
        positions[uid] = (x, round(y - 0.16, 2), 2.12, tilt_rad)
        links[cid] = uid

    return tracks, positions, links


# ---------------------------------------------------------------------------
# Main Sandbox Window
# ---------------------------------------------------------------------------
class SpatialFxSandboxWindow(QMainWindow):
    def __init__(self):
        super().__init__()
        self.setWindowTitle("Mixtrix Spatial FX Lab — Point 3 Sandbox (Standalone Preview)")
        self.resize(1420, 860)
        self.setMinimumSize(1120, 680)

        self.geom = SpatialGeometryCache()
        self.tracks_data: list = []
        self.base_positions: Dict[str, Tuple[float, float, float, float]] = {}
        self.live_positions: Dict[str, Tuple[float, float, float, float]] = {}
        self.links_map: Dict[str, str] = {}

        # Simulation state
        self.is_playing: bool = True
        self.sim_time: float = 0.0
        self.last_tick: float = time.perf_counter()
        self.shockwave_age: float = 0.0
        self.shockwave_origin: np.ndarray = np.array([0.0, 0.0, 1.35], dtype=np.float32)
        self.selected_track_id: Optional[str] = None
        self.fx_mode: str = "shockwave"  # shockwave | comet | energy_flow | climax
        self._fps_ema: float = 30.0
        self._frame_count: int = 0

        self._apply_theme()
        self._build_ui()
        self._load_formation("Circle Showcase (6 Pair)")
        self.canvas.set_camera_preset("iso")

        self.timer = QTimer(self)
        self.timer.setInterval(33)  # ~30 FPS responsive animation
        self.timer.timeout.connect(self._on_tick)
        self.timer.start()

    def closeEvent(self, event):
        if hasattr(self, "timer") and self.timer.isActive():
            self.timer.stop()
        super().closeEvent(event)

    def _apply_theme(self):
        self.setStyleSheet("""
            QMainWindow, QWidget#rootBg {
                background-color: #070b15;
                color: #e6edf7;
                font-family: "Segoe UI", "Inter", sans-serif;
            }
            QFrame#glassCard {
                background-color: #0d1424;
                border: 1px solid #1e2d4a;
                border-radius: 10px;
            }
            QFrame#topBanner {
                background-color: #0b1120;
                border-bottom: 1px solid #1d2b45;
            }
            QLabel#sectionTitle {
                color: #7ee8ff;
                font-size: 11px;
                font-weight: 700;
                letter-spacing: 0.8px;
                text-transform: uppercase;
            }
            QLabel#mutedLabel {
                color: #93a4c3;
                font-size: 11px;
            }
            QPushButton {
                background-color: #151f36;
                border: 1px solid #283a5e;
                border-radius: 7px;
                color: #dbe7ff;
                padding: 7px 10px;
                font-size: 12px;
                font-weight: 600;
            }
            QPushButton:hover {
                background-color: #1c2a48;
                border-color: #3d5a91;
            }
            QPushButton:checked {
                background-color: #103a56;
                border: 1px solid #2dd4ff;
                color: #ffffff;
            }
            QPushButton#triggerBtn {
                background-color: #1b4d6e;
                border: 1px solid #38bdf8;
                color: #ffffff;
                font-weight: 700;
                padding: 9px 12px;
            }
            QPushButton#triggerBtn:hover {
                background-color: #25648e;
            }
            QComboBox, QSpinBox {
                background-color: #121b30;
                border: 1px solid #263656;
                border-radius: 6px;
                color: #edf2ff;
                padding: 5px 8px;
                font-size: 12px;
            }
            QSlider::groove:horizontal {
                height: 6px;
                background: #17233b;
                border-radius: 3px;
            }
            QSlider::handle:horizontal {
                background: #38bdf8;
                border: 2px solid #0b1120;
                width: 14px;
                margin: -4px 0;
                border-radius: 7px;
            }
            QCheckBox {
                color: #d6e2f5;
                font-size: 12px;
                spacing: 7px;
            }
        """)

    def _build_ui(self):
        root = QWidget(objectName="rootBg")
        self.setCentralWidget(root)
        outer = QVBoxLayout(root)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.setSpacing(0)

        # --- Top Telemetry Header ---
        banner = QFrame(objectName="topBanner")
        banner_lay = QHBoxLayout(banner)
        banner_lay.setContentsMargins(16, 10, 16, 10)
        banner_lay.setSpacing(14)

        title_lbl = QLabel("MIXTRIX SPATIAL FX LAB  ·  SANDBOX POIN 3")
        title_lbl.setFont(QFont("Segoe UI", 12, QFont.Weight.Bold))
        title_lbl.setStyleSheet("color: #f8fafc;")
        banner_lay.addWidget(title_lbl)

        pill_badge = QLabel("ISOLATED TESTBED (CORE SAFE)")
        pill_badge.setStyleSheet(
            "background: #0f3a2e; color: #34d399; border: 1px solid #10b981; "
            "border-radius: 10px; padding: 3px 9px; font-size: 10px; font-weight: 700;"
        )
        banner_lay.addWidget(pill_badge)
        banner_lay.addStretch(1)

        self.telemetry_lbl = QLabel("Origin: (0.00, 0.00, 1.35) m  |  Radius: 0.00 m  |  30.0 FPS")
        self.telemetry_lbl.setStyleSheet(
            "color: #7dd3fc; font-family: 'Consolas', monospace; font-size: 12px;"
        )
        banner_lay.addWidget(self.telemetry_lbl)
        outer.addWidget(banner)

        # --- Main Workspace: 3D Stage Canvas + Inspector Dock ---
        body = QHBoxLayout()
        body.setContentsMargins(12, 12, 12, 12)
        body.setSpacing(12)
        outer.addLayout(body, 1)

        # Left: Real Stage3DCanvas
        stage_wrap = QFrame(objectName="glassCard")
        stage_lay = QVBoxLayout(stage_wrap)
        stage_lay.setContentsMargins(6, 6, 6, 6)
        stage_lay.setSpacing(6)

        cam_bar = QHBoxLayout()
        cam_bar.setSpacing(6)
        for label, action in [
            ("3D Iso", lambda: self.canvas.set_camera_preset("iso")),
            ("Front", lambda: self.canvas.set_camera_preset("front")),
            ("Side", lambda: self.canvas.set_camera_preset("side")),
            ("Top 3D", lambda: self.canvas.set_camera_preset("top3d")),
            ("2D Floor", lambda: self.canvas.set_view_mode("2d")),
        ]:
            b = QPushButton(label)
            b.clicked.connect(action)
            cam_bar.addWidget(b)

        cam_bar.addStretch(1)
        hint = QLabel("Tip: Klik device di panggung untuk pindah Origin Shockwave • Drag device untuk geser posisi 3D live")
        hint.setObjectName("mutedLabel")
        cam_bar.addWidget(hint)
        stage_lay.addLayout(cam_bar)

        self.canvas = Stage3DCanvas(stage_wrap)
        self.canvas.show_labels = True
        self.canvas.device_selected.connect(self._on_device_selected)
        self.canvas.device_position_edited.connect(self._on_device_dragged)
        stage_lay.addWidget(self.canvas, 1)
        body.addWidget(stage_wrap, 1)

        # Right: Controls Dock
        dock = QFrame(objectName="glassCard")
        dock.setFixedWidth(365)
        dock_lay = QVBoxLayout(dock)
        dock_lay.setContentsMargins(14, 14, 14, 14)
        dock_lay.setSpacing(11)

        # 1. FX Mode Buttons
        dock_lay.addWidget(self._section_label("1. Mode Spatial FX (Poin 3)"))
        self.mode_group = QButtonGroup(self)
        self.mode_buttons: Dict[str, QPushButton] = {}
        modes = [
            ("shockwave", "3D Spatial Shockwave (Radial Meter)"),
            ("comet", "Stage Comet Chase (Volumetric Beam)"),
            ("energy_flow", "Payung -> Kostum Energy Flow"),
            ("climax", "Show Climax (Semua Efek Aktif)"),
        ]
        for key, text in modes:
            btn = QPushButton(text)
            btn.setCheckable(True)
            btn.clicked.connect(lambda checked, m=key: self._set_fx_mode(m))
            self.mode_group.addButton(btn)
            self.mode_buttons[key] = btn
            dock_lay.addWidget(btn)
        self.mode_buttons["shockwave"].setChecked(True)

        # Playback + Trigger row
        play_row = QHBoxLayout()
        self.play_btn = QPushButton("Pause")
        self.play_btn.clicked.connect(self._toggle_play)
        play_row.addWidget(self.play_btn)

        self.trigger_btn = QPushButton("Trigger Shockwave Burst!")
        self.trigger_btn.setObjectName("triggerBtn")
        self.trigger_btn.clicked.connect(self.trigger_burst)
        play_row.addWidget(self.trigger_btn, 1)
        dock_lay.addLayout(play_row)

        # 2. Formation & Live Choreography
        dock_lay.addWidget(self._section_label("2. Formasi & Posisi Panggung"))
        self.formation_combo = QComboBox()
        self.formation_combo.addItems([
            "Circle Showcase (6 Pair)",
            "V-Formation (6 Pair)",
            "2-Row Battle Stage (6 Pair)",
            "Diamond Hero (4 Pair)",
        ])
        self.formation_combo.currentTextChanged.connect(self._load_formation)
        dock_lay.addWidget(self.formation_combo)

        self.choreo_chk = QCheckBox("Animasikan Formasi Penari (Orbit/Wave Live)")
        self.choreo_chk.setChecked(False)
        dock_lay.addWidget(self.choreo_chk)

        self.links_chk = QCheckBox("Tampilkan Garis Link Payung -> Kostum")
        self.links_chk.setChecked(True)
        self.links_chk.toggled.connect(self._toggle_links_display)
        dock_lay.addWidget(self.links_chk)

        # 3. Origin & Direction
        dock_lay.addWidget(self._section_label("3. Pusat Efek & Parameter"))
        origin_row = QHBoxLayout()
        origin_row.addWidget(QLabel("Epicenter:"))
        self.origin_combo = QComboBox()
        self.origin_combo.addItems([
            "Auto Orbit Epicenter",
            "Center Stage (0, 0, 1.35m)",
            "Selected Device (Klik di 3D)",
        ])
        self.origin_combo.currentIndexChanged.connect(self._on_origin_mode_changed)
        origin_row.addWidget(self.origin_combo, 1)
        dock_lay.addLayout(origin_row)

        pal_row = QHBoxLayout()
        pal_row.addWidget(QLabel("Palet Warna:"))
        self.palette_combo = QComboBox()
        self.palette_combo.addItems(list(PALETTES.keys()))
        pal_row.addWidget(self.palette_combo, 1)
        dock_lay.addLayout(pal_row)

        self.auto_pulse_chk = QCheckBox("Auto Beat Shockwave Loop")
        self.auto_pulse_chk.setChecked(True)
        dock_lay.addWidget(self.auto_pulse_chk)

        self.reverse_flow_chk = QCheckBox("Balik Aliran Energi (Kostum -> Payung)")
        self.reverse_flow_chk.setChecked(False)
        dock_lay.addWidget(self.reverse_flow_chk)

        # Sliders
        self.bpm_spin = self._add_bpm_row(dock_lay)
        self.speed_slider = self._add_slider_row(dock_lay, "Wave / Comet Speed", 20, 250, 100, "%")
        self.width_slider = self._add_slider_row(dock_lay, "Ring / Beam Thickness", 35, 220, 95, " cm")
        self.tilt_slider = self._add_slider_row(dock_lay, "Kemiringan Payung", 0, 65, 28, "°")
        self.tilt_slider.valueChanged.connect(self._on_tilt_changed)

        dock_lay.addStretch(1)

        footer = QLabel(
            "Output sandbox menggerakkan 1,352 LED per Payung + 320 LED per Kostum "
            "secara real-time berbasis jarak 3D (meter) & garis link device."
        )
        footer.setWordWrap(True)
        footer.setObjectName("mutedLabel")
        dock_lay.addWidget(footer)

        body.addWidget(dock)

    def _section_label(self, text: str) -> QLabel:
        lbl = QLabel(text)
        lbl.setObjectName("sectionTitle")
        return lbl

    def _add_bpm_row(self, parent_lay: QVBoxLayout) -> QSpinBox:
        row = QHBoxLayout()
        row.addWidget(QLabel("Tempo Auto-Pulse (BPM):"))
        spin = QSpinBox()
        spin.setRange(60, 180)
        spin.setValue(118)
        spin.setSuffix(" BPM")
        row.addWidget(spin)
        parent_lay.addLayout(row)
        return spin

    def _add_slider_row(
        self,
        parent_lay: QVBoxLayout,
        label: str,
        min_v: int,
        max_v: int,
        init_v: int,
        unit: str,
    ) -> QSlider:
        hdr = QHBoxLayout()
        hdr.addWidget(QLabel(label))
        val_lbl = QLabel(f"{init_v}{unit}")
        val_lbl.setObjectName("mutedLabel")
        hdr.addStretch(1)
        hdr.addWidget(val_lbl)
        parent_lay.addLayout(hdr)

        slider = QSlider(Qt.Orientation.Horizontal)
        slider.setRange(min_v, max_v)
        slider.setValue(init_v)
        slider.valueChanged.connect(lambda v: val_lbl.setText(f"{v}{unit}"))
        parent_lay.addWidget(slider)
        return slider

    # -----------------------------------------------------------------------
    # Formation / Interaction Handlers
    # -----------------------------------------------------------------------
    def _load_formation(self, name: str):
        tilt_deg = self.tilt_slider.value() if hasattr(self, "tilt_slider") else 28
        tracks, positions, links = build_formation(name, tilt_deg)
        self.tracks_data = tracks
        self.base_positions = dict(positions)
        self.live_positions = dict(positions)
        self.links_map = dict(links)
        self.selected_track_id = None
        self.canvas.links_map = dict(links) if self.links_chk.isChecked() else {}
        self.canvas.auto_frame_front_stack()
        self._render_frame(dt=0.0)

    def _toggle_links_display(self, checked: bool):
        self.canvas.links_map = dict(self.links_map) if checked else {}
        self.canvas.update()

    def _on_tilt_changed(self, deg: int):
        tilt_rad = math.radians(deg)
        for tid, pos in list(self.base_positions.items()):
            if tid.startswith("umb_"):
                self.base_positions[tid] = (pos[0], pos[1], pos[2], tilt_rad)
                self.live_positions[tid] = (
                    self.live_positions[tid][0],
                    self.live_positions[tid][1],
                    self.live_positions[tid][2],
                    tilt_rad,
                )

    def _set_fx_mode(self, mode: str):
        self.fx_mode = mode
        if mode == "shockwave":
            self.trigger_burst()

    def _toggle_play(self):
        self.is_playing = not self.is_playing
        self.play_btn.setText("Pause" if self.is_playing else "Resume")
        self.last_tick = time.perf_counter()

    def trigger_burst(self):
        self.shockwave_age = 0.0

    def _on_origin_mode_changed(self, idx: int):
        if idx == 1:
            self.shockwave_origin = np.array([0.0, 0.0, 1.35], dtype=np.float32)

    def _on_device_selected(self, track_id: str):
        if not track_id or track_id not in self.live_positions:
            return
        self.selected_track_id = track_id
        px, py, pz, _ = self.live_positions[track_id]
        self.shockwave_origin = np.array([px, py, pz], dtype=np.float32)
        self.origin_combo.setCurrentIndex(2)  # "Selected Device (Klik di 3D)"
        self.trigger_burst()

    def _on_device_dragged(self, track_id: str, nx: float, ny: float, nz: float):
        if track_id not in self.base_positions:
            return
        _, _, _, cur_tilt = self.base_positions[track_id]
        self.base_positions[track_id] = (nx, ny, nz, cur_tilt)
        self.live_positions[track_id] = (nx, ny, nz, cur_tilt)
        if track_id == self.selected_track_id and self.origin_combo.currentIndex() == 2:
            self.shockwave_origin = np.array([nx, ny, nz], dtype=np.float32)

    # -----------------------------------------------------------------------
    # Spatial FX Engine (Vectorized NumPy across all 3D LED Coordinates)
    # -----------------------------------------------------------------------
    def _on_tick(self):
        now = time.perf_counter()
        dt = min(0.1, max(0.001, now - self.last_tick))
        self.last_tick = now

        inst_fps = 1.0 / dt
        self._fps_ema = self._fps_ema * 0.88 + inst_fps * 0.12

        if self.is_playing:
            speed_mul = self.speed_slider.value() / 100.0
            self.sim_time += dt * speed_mul
            self.shockwave_age += dt * speed_mul

            beat_period = 60.0 / max(40, self.bpm_spin.value())
            # Trigger fresh shockwave every 2 beats when Auto-Pulse is checked
            if self.auto_pulse_chk.isChecked() and self.shockwave_age >= beat_period * 2.0:
                self.shockwave_age = 0.0

        self._render_frame(dt)

    def _update_choreography_positions(self):
        if not self.choreo_chk.isChecked():
            self.live_positions = dict(self.base_positions)
            return

        t = self.sim_time
        # Smooth stage rotation + vertical dance breath on every performer pair
        rot = t * 0.42
        cr, sr = math.cos(rot), math.sin(rot)
        for tid, (bx, by, bz, btilt) in self.base_positions.items():
            # Orbit X/Y gently while preserving paired umbrella + costume alignment
            pair_key = tid.split("_")[-1]
            phase = int(pair_key) * 0.85 if pair_key.isdigit() else 0.0
            rx = bx * cr - by * sr * 0.65
            ry = bx * sr * 0.45 + by * cr
            bob = 0.14 * math.sin(t * 2.2 + phase) if tid.startswith("umb_") else 0.0
            self.live_positions[tid] = (
                round(max(-5.2, min(5.2, rx)), 3),
                round(max(-2.6, min(2.6, ry)), 3),
                round(bz + bob, 3),
                btilt,
            )

    def _resolve_epicenter(self) -> np.ndarray:
        mode_idx = self.origin_combo.currentIndex()
        if mode_idx == 2 and self.selected_track_id in self.live_positions:
            px, py, pz, _ = self.live_positions[self.selected_track_id]
            return np.array([px, py, pz], dtype=np.float32)
        if mode_idx == 0:
            # Smooth figure-8 epicenter sweeping through performers
            return np.array([
                math.sin(self.sim_time * 0.9) * 3.1,
                math.cos(self.sim_time * 1.4) * 1.3,
                1.35 + 0.55 * math.sin(self.sim_time * 1.7),
            ], dtype=np.float32)
        return np.array([0.0, 0.0, 1.35], dtype=np.float32)

    def _render_frame(self, dt: float):
        self._update_choreography_positions()
        palette = self.palette_combo.currentText()
        width_m = max(0.30, self.width_slider.value() / 100.0)
        epicenter = self._resolve_epicenter()
        self.shockwave_origin = epicenter

        # Wave & Comet state
        wave_speed_mps = 4.6
        wave_radius = self.shockwave_age * wave_speed_mps
        # Comet spotlight 3D position traveling across stage
        ct = self.sim_time * 1.35
        comet_pos = np.array([
            math.sin(ct) * 4.2,
            math.sin(ct * 2.0) * 1.7,
            1.45 + 0.85 * math.cos(ct * 1.5),
        ], dtype=np.float32)
        comet_trail_pos = np.array([
            math.sin(ct - 0.25) * 4.2,
            math.sin((ct - 0.25) * 2.0) * 1.7,
            1.45 + 0.85 * math.cos((ct - 0.25) * 1.5),
        ], dtype=np.float32)

        # Energy Flow cursor across Umbrella Apex (0.0) -> Rim (1.0) -> Costume Boots (2.05)
        flow_cycle = (self.sim_time * 0.72) % 1.0
        if self.reverse_flow_chk.isChecked():
            flow_cycle = 1.0 - flow_cycle
        flow_head = flow_cycle * 2.35 - 0.15

        use_shock = self.fx_mode in ("shockwave", "climax")
        use_comet = self.fx_mode in ("comet", "climax")
        use_flow = self.fx_mode in ("energy_flow", "climax")

        for track in self.tracks_data:
            tid = track["track_id"]
            dev_type = track["device_type"]
            px, py, pz, tilt_rad = self.live_positions[tid]

            if dev_type == DeviceType.UMBRELLA:
                xyz = self.geom.umbrella_world_xyz(px, py, pz, tilt_rad)
                flow_p = self.geom.umb_flow_p
            else:
                xyz = self.geom.costume_world_xyz(px, py, pz)
                flow_p = self.geom.cost_flow_p

            n_leds = xyz.shape[0]
            rgb_acc = np.full((n_leds, 3), 8.0, dtype=np.float32)  # Subtle dark ambient glow

            # Layer 1: 3D Spatial Shockwave
            if use_shock:
                dist_origin = np.linalg.norm(xyz - epicenter[None, :], axis=1)
                ring_delta = np.abs(dist_origin - wave_radius)
                # Gaussian wavefront + soft inner wake
                ring_energy = np.exp(-((ring_delta / (width_m * 0.55)) ** 2))
                wake = np.where(
                    dist_origin < wave_radius,
                    0.26 * np.exp(-(wave_radius - dist_origin) * 0.45),
                    0.0,
                )
                fade = max(0.0, 1.0 - (wave_radius / 8.5))
                shock_int = np.clip((ring_energy + wake) * fade, 0.0, 1.0)
                color_t = np.clip(0.25 + shock_int * 0.75, 0.0, 1.0)
                rgb_acc += sample_palette(palette, color_t) * (shock_int[:, None] * 1.15)

            # Layer 2: Stage Comet Chase
            if use_comet:
                d_head = np.linalg.norm(xyz - comet_pos[None, :], axis=1)
                d_tail = np.linalg.norm(xyz - comet_trail_pos[None, :], axis=1)
                beam_r = width_m * 1.15
                e_head = np.exp(-((d_head / (beam_r * 0.7)) ** 2))
                e_tail = 0.55 * np.exp(-((d_tail / (beam_r * 0.95)) ** 2))
                comet_int = np.clip(e_head + e_tail, 0.0, 1.0)
                color_t = np.clip(0.2 + comet_int * 0.8, 0.0, 1.0)
                rgb_acc += sample_palette(palette, color_t) * (comet_int[:, None] * 1.15)

            # Layer 3: Payung -> Kostum Energy Flow (Synchronized per Linked Pair!)
            if use_flow:
                # Slight wave phase stagger between pairs (based on X position!) for stage sweep feel
                pair_offset = (px + 4.0) * 0.035
                local_head = ((flow_head - pair_offset) % 2.35) - 0.15
                delta_p = np.abs(flow_p - local_head)
                pulse_w = 0.16 + width_m * 0.10
                stream = np.exp(-((delta_p / pulse_w) ** 2))
                # Secondary plasma harmonic
                secondary = 0.38 * np.exp(-((np.abs(flow_p - ((local_head + 1.15) % 2.35 - 0.15)) / (pulse_w * 0.85)) ** 2))
                flow_int = np.clip(stream + secondary, 0.0, 1.0)
                # Map palette cleanly from apex cyan -> visor neon -> chest/pants plasma
                color_t = np.clip((flow_p * 0.45) + flow_int * 0.45, 0.0, 1.0)
                rgb_acc += sample_palette(palette, color_t) * (flow_int[:, None] * 1.25)

            track["led_colors"] = np.clip(rgb_acc, 0.0, 255.0).astype(np.uint8)

        self.canvas.update_stage_state(
            tracks_data=self.tracks_data,
            positions_map=self.live_positions,
            prev_positions_map=None,
            selected_track_id=self.selected_track_id,
        )

        self._frame_count += 1
        if self._frame_count % 3 == 0:
            total_leds = sum(t["led_colors"].shape[0] for t in self.tracks_data)
            self.telemetry_lbl.setText(
                f"Origin: ({epicenter[0]:+.2f}, {epicenter[1]:+.2f}, {epicenter[2]:.2f}) m  |  "
                f"Shockwave R: {wave_radius:.2f} m  |  {total_leds:,} LEDs Active  |  {self._fps_ema:.1f} FPS"
            )


def main():
    app = QApplication(sys.argv)
    win = SpatialFxSandboxWindow()
    win.show()
    sys.exit(app.exec())


if __name__ == "__main__":
    main()
