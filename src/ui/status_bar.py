"""
Bottom Status Bar for MixTrix Composer:
- Left: Bento Hardware Status Card ('No Device' when idle; Battery, Temp & Storage when MixTrix Controller connected)
- Center: Transient Status / Feedback Toast message
- Right: Timeline Devices, Elements, and Start/End range timestamps
"""

from PySide6.QtWidgets import QWidget, QHBoxLayout, QLabel, QFrame, QPushButton, QSizePolicy
from PySide6.QtCore import Qt, Signal, QTimer, QSize
from .timeline_toolbar import format_timestamp
from .vector_icons import make_ui_icon, make_vector_pixmap


class _ClickableBentoCard(QFrame):
    clicked = Signal()
    wheel_cycled = Signal(int)

    def mousePressEvent(self, event):
        if event.button() == Qt.MouseButton.LeftButton:
            child = self.childAt(event.position().toPoint())
            if isinstance(child, QPushButton):
                super().mousePressEvent(event)
                return
            self.clicked.emit()
        super().mousePressEvent(event)

    def wheelEvent(self, event):
        dy = event.angleDelta().y()
        if dy != 0:
            self.wheel_cycled.emit(-1 if dy > 0 else 1)
            event.accept()
            return
        super().wheelEvent(event)


class CustomStatusBar(QWidget):
    view_filter_changed = Signal(str)
    usb_status_clicked = Signal()

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setFixedHeight(34)
        self.setObjectName("customStatusBar")
        self.setStyleSheet("""
            QWidget#customStatusBar {
                background-color: #070b14;
                border-top: 1px solid #162238;
            }
            QLabel {
                background: transparent;
                background-color: transparent;
                border: none;
                padding: 0px;
                color: #8296b5;
                font-size: 11px;
            }
        """)

        layout = QHBoxLayout(self)
        layout.setContentsMargins(10, 3, 14, 3)
        layout.setSpacing(10)

        # 1. Left Bento Hardware Card (Konsep 3 Bento Card on Footer Left)
        self.bento_card = _ClickableBentoCard(self)
        self.bento_card.setObjectName("footerBentoCard")
        self.bento_card.setFixedHeight(25)
        self.bento_card.setSizePolicy(QSizePolicy.Policy.Maximum, QSizePolicy.Policy.Fixed)
        self.bento_card.setCursor(Qt.CursorShape.PointingHandCursor)
        self.bento_card.setToolTip("Status Hardware MixTrix Controller — Klik untuk buka Devices (Scroll untuk ganti unit)")
        self.bento_card.clicked.connect(self.usb_status_clicked.emit)
        self.bento_card.wheel_cycled.connect(self._cycle_bento_unit)
        b_lay = QHBoxLayout(self.bento_card)
        b_lay.setContentsMargins(10, 2, 10, 2)
        b_lay.setSpacing(6)

        self._usb_devices = []
        self._active_dev_idx = 0

        self.lbl_bento_dot = QLabel("", self.bento_card)
        self.lbl_bento_dot.setFixedSize(10, 10)
        b_lay.addWidget(self.lbl_bento_dot)

        self.btn_bento_prev = QPushButton("", self.bento_card)
        self.btn_bento_prev.setFixedSize(14, 16)
        self.btn_bento_prev.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btn_bento_prev.setIcon(make_ui_icon("chevron_left", 10, "#93c5fd"))
        self.btn_bento_prev.setIconSize(QSize(10, 10))
        self.btn_bento_prev.setStyleSheet("QPushButton { background: transparent; border: none; padding: 0; } QPushButton:hover { background: rgba(56,189,248,0.2); border-radius: 3px; }")
        self.btn_bento_prev.setToolTip("Lihat unit controller sebelumnya")
        self.btn_bento_prev.clicked.connect(lambda: self._cycle_bento_unit(-1))
        self.btn_bento_prev.setVisible(False)
        b_lay.addWidget(self.btn_bento_prev)

        self.lbl_bento_unit_idx = QLabel("", self.bento_card)
        self.lbl_bento_unit_idx.setStyleSheet("color: #38bdf8; font-weight: 800; font-family: 'JetBrains Mono', Consolas, monospace; font-size: 10px;")
        self.lbl_bento_unit_idx.setVisible(False)
        b_lay.addWidget(self.lbl_bento_unit_idx)

        self.btn_bento_next = QPushButton("", self.bento_card)
        self.btn_bento_next.setFixedSize(14, 16)
        self.btn_bento_next.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btn_bento_next.setIcon(make_ui_icon("chevron_right", 10, "#93c5fd"))
        self.btn_bento_next.setIconSize(QSize(10, 10))
        self.btn_bento_next.setStyleSheet("QPushButton { background: transparent; border: none; padding: 0; } QPushButton:hover { background: rgba(56,189,248,0.2); border-radius: 3px; }")
        self.btn_bento_next.setToolTip("Lihat unit controller berikutnya")
        self.btn_bento_next.clicked.connect(lambda: self._cycle_bento_unit(1))
        self.btn_bento_next.setVisible(False)
        b_lay.addWidget(self.btn_bento_next)

        # Preserve lbl_usb_status name for compatibility
        self.lbl_usb_status = QLabel("No Device", self.bento_card)
        self.lbl_usb_status.setStyleSheet("color: #7c90ad; font-weight: 600; font-size: 11px;")
        b_lay.addWidget(self.lbl_usb_status)

        self._bento_sep1 = QLabel("|", self.bento_card)
        self._bento_sep1.setStyleSheet("color: #243554; font-size: 10px;")
        b_lay.addWidget(self._bento_sep1)

        self._ico_bento_bat = QLabel("", self.bento_card)
        self._ico_bento_bat.setPixmap(make_vector_pixmap("battery", 13, "#00e676"))
        b_lay.addWidget(self._ico_bento_bat)

        self.lbl_bento_battery = QLabel("", self.bento_card)
        self.lbl_bento_battery.setStyleSheet(
            "color: #00e676; font-weight: 700; font-family: 'JetBrains Mono', Consolas, monospace; font-size: 10.5px;"
        )
        b_lay.addWidget(self.lbl_bento_battery)

        self._bento_sep2 = QLabel("|", self.bento_card)
        self._bento_sep2.setStyleSheet("color: #243554; font-size: 10px;")
        b_lay.addWidget(self._bento_sep2)

        self._ico_bento_temp = QLabel("", self.bento_card)
        self._ico_bento_temp.setPixmap(make_vector_pixmap("temp", 13, "#38bdf8"))
        b_lay.addWidget(self._ico_bento_temp)

        self.lbl_bento_temp = QLabel("", self.bento_card)
        self.lbl_bento_temp.setStyleSheet(
            "color: #38bdf8; font-weight: 700; font-family: 'JetBrains Mono', Consolas, monospace; font-size: 10.5px;"
        )
        b_lay.addWidget(self.lbl_bento_temp)

        self._bento_sep3 = QLabel("|", self.bento_card)
        self._bento_sep3.setStyleSheet("color: #243554; font-size: 10px;")
        b_lay.addWidget(self._bento_sep3)

        self._ico_bento_mem = QLabel("", self.bento_card)
        self._ico_bento_mem.setPixmap(make_vector_pixmap("memory", 13, "#c084fc"))
        b_lay.addWidget(self._ico_bento_mem)

        self.lbl_bento_storage = QLabel("", self.bento_card)
        self.lbl_bento_storage.setStyleSheet(
            "color: #c084fc; font-weight: 700; font-family: 'JetBrains Mono', Consolas, monospace; font-size: 10.5px;"
        )
        b_lay.addWidget(self.lbl_bento_storage)

        layout.addWidget(self.bento_card)

        # Center Message / Toast label (flexible so narrow windows never squash Bento Card or Stats)
        self._msg_seq = 0
        self.lbl_msg = QLabel("", self)
        self.lbl_msg.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Preferred)
        self.lbl_msg.setStyleSheet("color: #00e5ff; font-weight: bold; margin-left: 6px;")
        layout.addWidget(self.lbl_msg, 1)

        # 2. Right Stats ONLY: Devices, Elements, Start, End (Battery & Temp removed from right side!)
        self.lbl_stats = QLabel("Devices: 0  Elements: 0   Start: 00:00.000  End: 00:30.000", self)
        self.lbl_stats.setSizePolicy(QSizePolicy.Policy.Minimum, QSizePolicy.Policy.Preferred)
        self.lbl_stats.setStyleSheet(
            "color: #8da4be; font-family: 'JetBrains Mono', Consolas, monospace; font-size: 11px;"
        )
        layout.addWidget(self.lbl_stats)

        self._apply_bento_disconnected_style()

    def _apply_bento_disconnected_style(self):
        self.bento_card.setStyleSheet("""
            QFrame#footerBentoCard {
                background-color: #0b1222;
                border: 1px solid #1b2842;
                border-radius: 7px;
            }
            QFrame#footerBentoCard:hover {
                border-color: #2e4570;
                background-color: #0e182d;
            }
            QFrame#footerBentoCard QLabel {
                background: transparent;
                border: none;
            }
        """)
        self.lbl_bento_dot.setStyleSheet(
            "background-color: transparent; border: 1.5px solid #64748b; border-radius: 5px;"
        )
        self.lbl_usb_status.setText("No Device")
        self.lbl_usb_status.setStyleSheet("color: #7c90ad; font-weight: 600; font-size: 11px;")
        for w in (
            self.btn_bento_prev,
            self.lbl_bento_unit_idx,
            self.btn_bento_next,
            self._bento_sep1,
            self._ico_bento_bat,
            self.lbl_bento_battery,
            self._bento_sep2,
            self._ico_bento_temp,
            self.lbl_bento_temp,
            self._bento_sep3,
            self._ico_bento_mem,
            self.lbl_bento_storage,
        ):
            w.setVisible(False)

    def _apply_bento_connected_style(self):
        self.bento_card.setStyleSheet("""
            QFrame#footerBentoCard {
                background: qlineargradient(x1:0, y1:0, x2:1, y2:0, stop:0 #091726, stop:1 #0d162c);
                border: 1px solid rgba(0, 230, 118, 0.45);
                border-radius: 7px;
            }
            QFrame#footerBentoCard:hover {
                border-color: #00e676;
                background-color: #0e1d30;
            }
            QFrame#footerBentoCard QLabel {
                background: transparent;
                border: none;
            }
        """)
        self.lbl_bento_dot.setStyleSheet(
            "background-color: #00e676; border: 1px solid #86efac; border-radius: 5px;"
        )
        multi = len(self._usb_devices) > 1
        for w in (self.btn_bento_prev, self.lbl_bento_unit_idx, self.btn_bento_next):
            w.setVisible(multi)
        for w in (
            self._bento_sep1,
            self._ico_bento_bat,
            self.lbl_bento_battery,
            self._bento_sep2,
            self._ico_bento_temp,
            self.lbl_bento_temp,
            self._bento_sep3,
            self._ico_bento_mem,
            self.lbl_bento_storage,
        ):
            w.setVisible(True)

    def _apply_bento_connecting_style(self, port_label: str = ""):
        self.bento_card.setStyleSheet("""
            QFrame#footerBentoCard {
                background: qlineargradient(x1:0, y1:0, x2:1, y2:0, stop:0 #0b182e, stop:1 #101933);
                border: 1px solid rgba(56, 189, 248, 0.55);
                border-radius: 7px;
            }
            QFrame#footerBentoCard:hover {
                border-color: #38bdf8;
                background-color: #10203b;
            }
            QFrame#footerBentoCard QLabel {
                background: transparent;
                border: none;
            }
        """)
        self.lbl_bento_dot.setStyleSheet(
            "background-color: #38bdf8; border: 1px solid #bae6fd; border-radius: 5px;"
        )
        multi = len(self._usb_devices) > 1
        for w in (self.btn_bento_prev, self.lbl_bento_unit_idx, self.btn_bento_next):
            w.setVisible(multi)
        for w in (
            self._bento_sep1,
            self._ico_bento_bat,
            self.lbl_bento_battery,
            self._bento_sep2,
            self._ico_bento_temp,
            self.lbl_bento_temp,
            self._bento_sep3,
            self._ico_bento_mem,
            self.lbl_bento_storage,
        ):
            w.setVisible(False)
        lbl = f"Connecting {port_label}..." if port_label else "Reading device..."
        self.lbl_usb_status.setText(lbl)
        self.lbl_usb_status.setStyleSheet("color: #7dd3fc; font-weight: 700; font-size: 11px;")

    def show_message(self, text: str, timeout_ms: int = 3000):
        self._msg_seq = getattr(self, "_msg_seq", 0) + 1
        seq = self._msg_seq
        self.lbl_msg.setText(text)
        QTimer.singleShot(timeout_ms, lambda: (self.lbl_msg.setText("") if getattr(self, "_msg_seq", 0) == seq else None))

    def refresh_device_labels(self):
        self._render_active_bento_unit()

    def _format_storage_text(self, info: dict = None) -> str:
        if isinstance(info, dict):
            sd_free = info.get("mem_free_mb") if info.get("mem_free_mb") is not None else info.get("sd_free_mb")
            sd_total = info.get("mem_total_mb") if info.get("mem_total_mb") is not None else info.get("sd_total_mb")
            if sd_free is not None and sd_total is not None and float(sd_total) > 0:
                return f"{float(sd_free):.0f}/{float(sd_total):.0f} MB"
            if info.get("sd_ready") is False:
                return "No Memory"
            bank_counts = info.get("bank_counts")
            if isinstance(bank_counts, (list, tuple)) and len(bank_counts) > 0:
                used = sum(1 for c in bank_counts if int(c or 0) > 0)
                total = max(4, len(bank_counts))
                return f"Bank {used}/{total}"
            if info.get("sd_ready"):
                return "Memory Ready"
        return "Memory —"

    def _cycle_bento_unit(self, delta: int):
        if len(self._usb_devices) <= 1:
            return
        self._active_dev_idx = (self._active_dev_idx + int(delta)) % len(self._usb_devices)
        self._render_active_bento_unit()

    def _render_active_bento_unit(self):
        if not self._usb_devices:
            self._apply_bento_disconnected_style()
            return
        idx = max(0, min(len(self._usb_devices) - 1, self._active_dev_idx))
        self._active_dev_idx = idx
        d = self._usb_devices[idx]
        p_name = str(d.get("port") or "USB")
        n_devs = len(self._usb_devices)
        if d.get("connecting"):
            if n_devs > 1:
                self.lbl_bento_unit_idx.setText(f"[{idx + 1}/{n_devs}]")
            self._apply_bento_connecting_style(p_name)
            self.bento_card.setToolTip(f"Membaca identitas controller pada {p_name}... Klik untuk buka Devices")
            return
        ssid = str(d.get("ssid") or "").strip()
        raw_desc = str(d.get("display_name") or d.get("description") or "").strip()
        if raw_desc:
            import re as _re_sb
            raw_desc = _re_sb.sub(r"\s*\(COM\d+\)", "", raw_desc, flags=_re_sb.IGNORECASE).strip()
        from ..core.serial_uploader import get_device_display_name
        disp_name = get_device_display_name(d, "")
        dev_name = disp_name or ssid or raw_desc or p_name or "MixTrix Controller"
        fw_ver = d.get("fw_version")
        ch = d.get("sync_channel")
        pct = d.get("battery_pct")
        temp = d.get("temp_c")
        charging = bool(d.get("charging", False))
        chg_full = bool(d.get("chg_full", False))
        storage_text = self._format_storage_text(d)
        self._apply_bento_connected_style()
        ch_tag = f" • CH{ch}" if ch else ""
        fw_tag = f" • {fw_ver}" if fw_ver else ""
        if n_devs > 1:
            self.lbl_bento_unit_idx.setText(f"[{idx + 1}/{n_devs}]")
            self.lbl_usb_status.setText(f"{dev_name[:18]}{fw_tag}{ch_tag}")
        else:
            self.lbl_usb_status.setText(f"{dev_name[:22]}{fw_tag}{ch_tag}")
        self.bento_card.setToolTip(
            f"Display: {disp_name or '-'} | Device: {ssid or raw_desc or p_name} ({p_name}) — Klik untuk buka Devices (Scroll ganti unit)"
        )
        self.lbl_usb_status.setStyleSheet("color: #e6fff4; font-weight: 700; font-size: 11px;")
        self.update_telemetry(
            pct=pct, temp=temp, fw_ver=fw_ver, storage_text=storage_text,
            connected=True, charging=charging, chg_full=chg_full,
        )

    def set_usb_devices(self, devices: list, fallback_port: str = ""):
        """Updates Bento Hardware Card to display & cycle through 1..N connected controllers."""
        prev_port = None
        if 0 <= self._active_dev_idx < len(self._usb_devices):
            prev_port = self._usb_devices[self._active_dev_idx].get("port")
        clean = [d for d in (devices or []) if isinstance(d, dict)]
        if not clean and fallback_port:
            clean = [{"port": fallback_port, "connecting": True}]
        self._usb_devices = clean
        if not self._usb_devices:
            self._active_dev_idx = 0
            self._apply_bento_disconnected_style()
            return
        if prev_port:
            match_idx = next((i for i, item in enumerate(self._usb_devices) if item.get("port") == prev_port), None)
            if match_idx is not None:
                self._active_dev_idx = match_idx
        if self._active_dev_idx >= len(self._usb_devices):
            self._active_dev_idx = 0
        self._render_active_bento_unit()

    def set_usb_status(self, connected: bool, port_name: str = "", info: dict = None):
        if connected:
            d = dict(info) if isinstance(info, dict) else {}
            if port_name and not d.get("port"):
                d["port"] = port_name
            self._usb_devices = [d]
            self._active_dev_idx = 0
            self._render_active_bento_unit()
        else:
            self._usb_devices = []
            self._active_dev_idx = 0
            self._apply_bento_disconnected_style()

    def update_telemetry(
        self,
        voltage: float = None,
        pct: int = None,
        temp: float = None,
        fw_ver: str = None,
        storage_text: str = None,
        connected: bool = False,
        charging: bool = False,
        chg_full: bool = False,
    ):
        if connected:
            self._apply_bento_connected_style()
            if pct is not None and pct >= 0:
                if charging:
                    color = "#00e676" if chg_full or pct >= 99 else "#38bdf8"
                    b_txt = f"{int(pct)}%⚡" if not chg_full else "100%⚡"
                else:
                    color = "#00e676" if pct >= 60 else ("#ffab00" if pct >= 25 else "#ff5252")
                    b_txt = f"{int(pct)}%"
                self._ico_bento_bat.setPixmap(make_vector_pixmap("battery", 13, color))
                self.lbl_bento_battery.setText(b_txt)
                self.lbl_bento_battery.setStyleSheet(
                    f"color: {color}; font-weight: 700; font-family: 'JetBrains Mono', Consolas, monospace; font-size: 10.5px;"
                )
            else:
                self._ico_bento_bat.setPixmap(make_vector_pixmap("battery", 13, "#93c5fd"))
                self.lbl_bento_battery.setText("USB⚡" if charging else "USB")
                self.lbl_bento_battery.setStyleSheet(
                    "color: #93c5fd; font-weight: 700; font-family: 'JetBrains Mono', Consolas, monospace; font-size: 10.5px;"
                )

            if temp is not None:
                t_col = "#00e676" if temp < 50.0 else ("#ffab00" if temp < 68.0 else "#ff5252")
                self._ico_bento_temp.setPixmap(make_vector_pixmap("temp", 13, t_col))
                self.lbl_bento_temp.setText(f"{float(temp):.1f}°C")
                self.lbl_bento_temp.setStyleSheet(
                    f"color: {t_col}; font-weight: 700; font-family: 'JetBrains Mono', Consolas, monospace; font-size: 10.5px;"
                )
            else:
                self._ico_bento_temp.setPixmap(make_vector_pixmap("temp", 13, "#7b8ea6"))
                self.lbl_bento_temp.setText("—")
                self.lbl_bento_temp.setStyleSheet(
                    "color: #7b8ea6; font-weight: 600; font-family: 'JetBrains Mono', Consolas, monospace; font-size: 10.5px;"
                )

            self._ico_bento_mem.setPixmap(make_vector_pixmap("memory", 13, "#c084fc"))
            self.lbl_bento_storage.setText(storage_text or "Memory Ready")
        else:
            self._apply_bento_disconnected_style()

    def update_stats(self, track_count: int, element_count: int, start_sec: float, end_sec: float):
        start_str = format_timestamp(start_sec)
        end_str = format_timestamp(end_sec)
        self.lbl_stats.setText(
            f"Devices: {track_count}  Elements: {element_count}   Start: {start_str}  End: {end_str}"
        )
