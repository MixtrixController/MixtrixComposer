"""
Devices Dialog (MixTrix Controller Hardware Ports, Channel & SSID Manager):
- Lists all connected MixTrix Controller devices queried via TRZK_INFO?
- Displays Firmware SSID, COM Port, device type, Memory capacity, Sync Channel (1..16), Battery & Temp
- Clean dark glassmorphic design matching app theme, draggable modal
"""

import os
from typing import Optional, List, Dict
from PySide6.QtWidgets import (
    QDialog, QVBoxLayout, QHBoxLayout, QLabel, QPushButton, QFrame,
    QScrollArea, QWidget, QInputDialog, QFileDialog, QMessageBox, QProgressBar, QComboBox
)
from PySide6.QtGui import QFont, QColor, QPixmap
from PySide6.QtCore import Qt, QPoint, QTimer, QSize, QThread, Signal
from ..core.serial_uploader import (
    SerialDeviceScanner, set_device_ssid, set_device_channel,
    set_device_sync_role, set_device_wifi_password, set_device_wifi_hidden,
    blink_identify_device, FirmwareUpgradeWorker
)
from ..core.updater import (
    FirmwareUpdateCheckWorker,
    FirmwareDownloadWorker,
    pick_firmware_asset_for_device,
    resolve_controller_device_type,
    classify_firmware_asset_variant,
    is_registered_mixtrix_device,
    is_remote_controller_device,
    is_newer_version,
    is_internet_available,
)
from ..core.path_utils import get_resource_path, get_last_dialog_dir, remember_dialog_dir
from .vector_icons import VectorButton, make_ui_icon


class _DevicesScanWorker(QThread):
    scan_done = Signal(list)

    def run(self):
        try:
            ports = SerialDeviceScanner.scan_ports(check_trzk_info=True)
            self.scan_done.emit(list(ports or []))
        except Exception:
            self.scan_done.emit([])

class DevicesDialog(QDialog):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setWindowTitle("MixTrix Hardware Devices")
        self.setWindowFlags(Qt.WindowType.Dialog | Qt.WindowType.FramelessWindowHint)
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground, True)
        self.setStyleSheet("QDialog { background-color: rgba(5, 7, 11, 0.75); }")
        self._drag_pos: Optional[QPoint] = None

        if parent:
            self.resize(parent.size())
        else:
            self.setFixedSize(880, 570)

        dialog_layout = QVBoxLayout(self)
        dialog_layout.setContentsMargins(0, 0, 0, 0)
        dialog_layout.setAlignment(Qt.AlignmentFlag.AlignCenter)

        # Main Card Widget (860x550 for generous breathing room + full online/bank badges)
        self.card = QFrame(self)
        self.card.setObjectName("devicesCard")
        self.card.setFixedSize(860, 550)
        self.card.setStyleSheet("""
            QFrame#devicesCard {
                background: qlineargradient(x1:0, y1:0, x2:1, y2:1, stop:0 #060b18, stop:0.5 #080d1d, stop:1 #120920);
                border: 1.5px solid rgba(139, 92, 246, 0.55);
                border-radius: 12px;
            }
            QFrame#devicesCard QLabel {
                background: transparent;
                border: none;
                padding: 0px;
            }
        """)
        self._fw_worker: Optional[FirmwareUpgradeWorker] = None
        self._fw_check_worker: Optional[FirmwareUpdateCheckWorker] = None
        self._fw_dl_worker: Optional[FirmwareDownloadWorker] = None
        self._scan_worker: Optional[_DevicesScanWorker] = None
        self._retired_scan_workers: list = []
        self._latest_fw_info: Optional[dict] = None
        self._pending_online_target: Optional[tuple] = None
        dialog_layout.addWidget(self.card)

        card_layout = QVBoxLayout(self.card)
        card_layout.setContentsMargins(18, 16, 18, 16)
        card_layout.setSpacing(12)

        # 1. Header Bar with Logo/Banner and Close 'X'
        header_bar = QHBoxLayout()
        header_bar.setContentsMargins(4, 0, 4, 0)

        header_path = get_resource_path("assets/icons/header_banner.png")
        if os.path.exists(header_path):
            lbl_banner = QLabel(self.card)
            pix = QPixmap(header_path)
            lbl_banner.setPixmap(pix.scaledToHeight(26, Qt.TransformationMode.SmoothTransformation))
            lbl_banner.setStyleSheet("background: transparent; border: none; margin-right: 6px;")
            lbl_banner.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents, True)
            header_bar.addWidget(lbl_banner)
        else:
            lbl_title = QLabel("Devices", self.card)
            lbl_title.setStyleSheet("color: #ffffff; font-weight: bold; font-size: 15px; background: transparent; border: none;")
            lbl_title.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents, True)
            header_bar.addWidget(lbl_title)

        lbl_sub = QLabel("— Hardware Devices (MixTrix Controller Ports)", self.card)
        lbl_sub.setStyleSheet("color: #8899aa; font-size: 11px; background: transparent; border: none; margin-left: 6px;")
        lbl_sub.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents, True)
        header_bar.addWidget(lbl_sub)

        header_bar.addStretch()

        self.combo_all_channel = QComboBox(self.card)
        for ch_i in range(1, 17):
            self.combo_all_channel.addItem(f"CH {ch_i}", ch_i)
        self.combo_all_channel.setFixedHeight(26)
        self.combo_all_channel.setToolTip("Channel Sync Wireless (CH 1–16) agar beberapa stage di 1 venue tidak bentrok")
        self.combo_all_channel.setStyleSheet(
            "QComboBox { background-color: #10192d; color: #cbd5e1; border: 1px solid #2b4466; "
            "border-radius: 5px; padding: 2px 8px; font-size: 10.5px; font-weight: 700; }"
        )
        header_bar.addWidget(self.combo_all_channel)

        self.btn_set_all_ch = QPushButton("Set All CH", self.card)
        self.btn_set_all_ch.setIcon(make_ui_icon("channel", 12, "#38bdf8"))
        self.btn_set_all_ch.setIconSize(QSize(12, 12))
        self.btn_set_all_ch.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btn_set_all_ch.setToolTip("Terapkan Channel Sync ini ke semua controller yang terhubung")
        self.btn_set_all_ch.setStyleSheet(
            "QPushButton { background-color: #10192d; color: #38bdf8; border: 1px solid #2b4466; "
            "border-radius: 5px; padding: 4px 10px; font-size: 10.5px; font-weight: 700; } "
            "QPushButton:hover { border-color: #38bdf8; color: #ffffff; }"
        )
        self.btn_set_all_ch.clicked.connect(self._apply_channel_to_all)
        header_bar.addWidget(self.btn_set_all_ch)

        self._detected_ports: List[Dict[str, any]] = []

        btn_close = VectorButton("close_x", self.card, size=30, tooltip="Tutup Dialog (Esc)")
        btn_close.clicked.connect(self.reject)
        header_bar.addWidget(btn_close)
        card_layout.addLayout(header_bar)

        # 2. Scroll Area for Device Cards
        self.scroll_area = QScrollArea(self.card)
        self.scroll_area.setWidgetResizable(True)
        self.scroll_area.setStyleSheet("""
            QScrollArea {
                background-color: #090c12;
                border: 1px solid #1a2232;
                border-radius: 8px;
            }
        """)

        self.container = QWidget()
        self.cards_layout = QVBoxLayout(self.container)
        self.cards_layout.setContentsMargins(12, 12, 12, 12)
        self.cards_layout.setSpacing(10)
        self.cards_layout.setAlignment(Qt.AlignmentFlag.AlignTop)
        self.scroll_area.setWidget(self.container)
        card_layout.addWidget(self.scroll_area, 1)

        # 2b. Firmware Upgrade Live Progress Bar (hidden until upgrading)
        self.fw_progress_bar = QProgressBar(self.card)
        self.fw_progress_bar.setFixedHeight(18)
        self.fw_progress_bar.setVisible(False)
        self.fw_progress_bar.setStyleSheet("""
            QProgressBar {
                background-color: #070b17;
                border: 1px solid rgba(139, 92, 246, 0.50);
                border-radius: 5px;
                color: #ffffff;
                text-align: center;
                font-size: 10px;
                font-weight: bold;
            }
            QProgressBar::chunk {
                background: qlineargradient(x1:0, y1:0, x2:1, y2:0, stop:0 #00e5ff, stop:0.5 #7c4dff, stop:1 #e040fb);
                border-radius: 4px;
            }
        """)
        card_layout.addWidget(self.fw_progress_bar)

        # 3. Bottom Action Bar
        bottom_bar = QHBoxLayout()
        bottom_bar.setContentsMargins(4, 2, 4, 2)
        bottom_bar.setSpacing(10)

        self.lbl_status = QLabel("Ready.", self.card)
        self.lbl_status.setStyleSheet("color: #8fa6c9; font-size: 11px; background: transparent; border: none;")
        bottom_bar.addWidget(self.lbl_status)

        bottom_bar.addStretch()

        self.btn_refresh = QPushButton("Scan Hardware", self.card)
        self.btn_refresh.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btn_refresh.setStyleSheet("""
            QPushButton {
                background: qlineargradient(x1:0, y1:0, x2:1, y2:0, stop:0 #00d2ff, stop:0.5 #7c4dff, stop:1 #e040fb);
                color: #ffffff;
                border: 1px solid rgba(56, 246, 255, 0.65);
                border-radius: 6px;
                padding: 6px 15px;
                font-size: 11px;
                font-weight: bold;
            }
            QPushButton:hover {
                background: qlineargradient(x1:0, y1:0, x2:1, y2:0, stop:0 #38f6ff, stop:0.5 #9b6dff, stop:1 #ff55ff);
                border-color: #ffffff;
            }
        """)
        self.btn_refresh.clicked.connect(self.refresh_devices)
        bottom_bar.addWidget(self.btn_refresh)

        btn_tutup = QPushButton("Tutup", self.card)
        btn_tutup.setCursor(Qt.CursorShape.PointingHandCursor)
        btn_tutup.setStyleSheet("""
            QPushButton {
                background-color: #1a2333;
                color: #c0d0e8;
                border: 1px solid #283650;
                border-radius: 6px;
                padding: 6px 18px;
                font-size: 11px;
                font-weight: 500;
            }
            QPushButton:hover {
                background-color: #243046;
                color: #ffffff;
            }
        """)
        btn_tutup.clicked.connect(self.accept)
        bottom_bar.addWidget(btn_tutup)

        card_layout.addLayout(bottom_bar)

        # Pre-seed instantly from MainWindow cache if available, then live background scan (0ms freeze!)
        pw = self.parent()
        if pw is not None and isinstance(getattr(pw, "_verified_trzk_ports", None), dict) and pw._verified_trzk_ports:
            cached_devs = list(pw._verified_trzk_ports.values())
            self._render_ports_list(cached_devs)
        self.refresh_devices()
        self._live_timer = QTimer(self)
        self._live_timer.setInterval(2500)
        self._live_timer.timeout.connect(self._on_live_refresh)
        self._live_timer.start()

    def _on_live_refresh(self):
        if self._fw_worker is not None and self._fw_worker.isRunning():
            return
        if self.isVisible() and not SerialDeviceScanner.is_uploading:
            self.refresh_devices()

    def _cleanup_workers(self):
        if hasattr(self, "_live_timer"):
            self._live_timer.stop()
        for w in (self._fw_check_worker, self._fw_dl_worker, self._scan_worker, *getattr(self, "_retired_scan_workers", [])):
            if w is not None and w.isRunning():
                w.wait(1500)
        if hasattr(self, "_retired_scan_workers"):
            self._retired_scan_workers.clear()

    def closeEvent(self, event):
        if self._is_fw_upgrading():
            event.ignore()
            return
        self._cleanup_workers()
        super().closeEvent(event)

    def done(self, result):
        self._cleanup_workers()
        super().done(result)

    def refresh_devices(self):
        # Silently check latest online MixTrix Controller firmware (.mtfw) once per dialog open
        if self._latest_fw_info is None and not (self._fw_check_worker and self._fw_check_worker.isRunning()):
            self._fw_check_worker = FirmwareUpdateCheckWorker(parent=self)
            self._fw_check_worker.check_finished.connect(self._on_fw_update_checked)
            self._fw_check_worker.start()

        if self._scan_worker is not None and self._scan_worker.isRunning():
            return
        if not self._detected_ports:
            self.lbl_status.setText("Memindai perangkat MixTrix Controller via USB...")
        w = _DevicesScanWorker(self)
        w.scan_done.connect(self._on_scan_finished)
        self._scan_worker = w
        w.start()

    def _on_scan_finished(self, ports: list):
        if self._scan_worker is not None:
            self._retired_scan_workers = [x for x in self._retired_scan_workers if x.isRunning()]
            self._scan_worker = None
        if not self.isVisible():
            return
        # Hanya tampilkan port device MixTrix yang sudah terdaftar & lolos handshake (anti COM nyasar)
        registered_ports = [
            p for p in (ports or [])
            if isinstance(p, dict) and p.get("port") and is_registered_mixtrix_device(p)
        ]
        self._render_ports_list(registered_ports)
        pw = self.parent()
        if pw is not None:
            if isinstance(getattr(pw, "_verified_trzk_ports", None), dict):
                pw._verified_trzk_ports.clear()
                for vp in registered_ports:
                    pw._verified_trzk_ports[vp["port"]] = dict(vp)
            if hasattr(pw, "status_bar") and hasattr(pw.status_bar, "set_usb_devices"):
                pw.status_bar.set_usb_devices(registered_ports)

    def _render_ports_list(self, ports: list):
        # Clear existing device cards
        while self.cards_layout.count() > 0:
            item = self.cards_layout.takeAt(0)
            w = item.widget()
            if w:
                w.deleteLater()

        self._detected_ports = list(ports or [])
        if not ports:
            # Empty state
            empty_frame = QFrame(self.container)
            empty_frame.setObjectName("emptyDeviceCard")
            empty_frame.setStyleSheet("""
                QFrame#emptyDeviceCard {
                    background-color: #101624;
                    border: 1px dashed #2a3c5c;
                    border-radius: 10px;
                }
                QFrame#emptyDeviceCard QLabel {
                    background: transparent;
                    border: none;
                    padding: 0px;
                }
            """)
            ef_layout = QVBoxLayout(empty_frame)
            ef_layout.setContentsMargins(20, 24, 20, 24)
            ef_layout.setSpacing(8)
            ef_layout.setAlignment(Qt.AlignmentFlag.AlignCenter)

            lbl_empty_title = QLabel("Tidak Ada Perangkat Controller Terdeteksi", empty_frame)
            lbl_empty_title.setAlignment(Qt.AlignmentFlag.AlignCenter)
            lbl_empty_title.setStyleSheet("color: #ff9900; font-size: 13px; font-weight: bold;")
            ef_layout.addWidget(lbl_empty_title)

            lbl_empty_desc = QLabel(
                "Pastikan MixTrix Controller terhubung ke PC menggunakan kabel data USB,\n"
                "kemudian klik tombol 'Scan Hardware' di bawah.",
                empty_frame
            )
            lbl_empty_desc.setAlignment(Qt.AlignmentFlag.AlignCenter)
            lbl_empty_desc.setStyleSheet("color: #8da4be; font-size: 11px; line-height: 150%;")
            ef_layout.addWidget(lbl_empty_desc)

            self.cards_layout.addWidget(empty_frame)
            from ..core.i18n import tr
            self.lbl_status.setText(tr("0 perangkat terdeteksi via USB Serial.", "0 controllers detected via USB Serial."))
            return

        from ..core.i18n import tr
        self.lbl_status.setText(
            tr(f"{len(ports)} port USB Serial terdeteksi.", f"{len(ports)} MixTrix Controller(s) connected via USB.")
        )

        for p in ports:
            card = self._create_device_card(p)
            self.cards_layout.addWidget(card)

    def _create_device_card(self, port_info: Dict[str, any]) -> QFrame:
        card = QFrame(self.container)
        card.setObjectName("deviceItemCard")
        is_esp = port_info.get("is_esp", False)
        is_trzk = port_info.get("is_trzk", False)
        border_col = "#00e5ff" if is_trzk else ("#2c4160" if is_esp else "#1e293d")

        card.setStyleSheet(f"""
            QFrame#deviceItemCard {{
                background-color: #101725;
                border: 1px solid {border_col};
                border-radius: 8px;
            }}
            QFrame#deviceItemCard QLabel {{
                background: transparent;
                border: none;
                padding: 0px;
            }}
            QFrame#deviceItemCard QLabel#portBadge {{
                background-color: #162235;
                color: #ffffff;
                border: 1px solid #2b4466;
                border-radius: 4px;
                font-size: 10px;
                font-weight: bold;
                padding: 2px 7px;
            }}
        """)

        layout = QVBoxLayout(card)
        layout.setContentsMargins(14, 12, 14, 12)
        layout.setSpacing(7)

        # Top row: SSID / Device Name + Status Badge
        top_row = QHBoxLayout()
        top_row.setSpacing(8)

        # Firmware SSID (primary name requested by user); MixTrix Remote selalu pakai nama permanen
        is_remote = is_remote_controller_device(port_info)
        ssid = "MixTrix Remote" if is_remote else (port_info.get("ssid") or port_info.get("description") or port_info.get("port"))
        dev_type = port_info.get("dev_type", "MixTrix Controller")
        port_name = port_info.get("port", "COM?")

        lbl_ssid = QLabel(f"{ssid}", card)
        lbl_ssid.setStyleSheet(
            "color: #c084fc; font-size: 13px; font-weight: bold;"
            if is_remote else
            "color: #00e5ff; font-size: 13px; font-weight: bold;"
        )
        top_row.addWidget(lbl_ssid)

        if is_remote:
            lbl_rem_badge = QLabel("REMOTE", card)
            lbl_rem_badge.setStyleSheet(
                "background-color: rgba(168, 85, 247, 0.18); color: #d8b4fe; "
                "border: 1px solid rgba(192, 132, 252, 0.50); border-radius: 4px; "
                "font-size: 9.5px; font-weight: bold; padding: 2px 7px;"
            )
            lbl_rem_badge.setToolTip("MixTrix Remote — Wireless Remote Controller")
            top_row.addWidget(lbl_rem_badge)
        elif is_trzk:
            from ..core.serial_uploader import get_device_display_name
            disp_name = get_device_display_name(port_info, "")
            disp_txt = f"Display: {disp_name}" if disp_name else "Display: —"
            lbl_disp = QLabel(disp_txt, card)
            lbl_disp.setStyleSheet(
                "background-color: rgba(16, 185, 129, 0.16); color: #6ee7b7; "
                "border: 1px solid rgba(52, 211, 153, 0.45); border-radius: 4px; "
                "font-size: 10px; font-weight: bold; padding: 2px 7px;"
                if disp_name else
                "background-color: rgba(100, 116, 139, 0.16); color: #94a3b8; "
                "border: 1px solid rgba(148, 163, 184, 0.35); border-radius: 4px; "
                "font-size: 10px; font-weight: bold; padding: 2px 7px;"
            )
            lbl_disp.setToolTip("Nama Display diambil otomatis dari materi aktif di Bank 1")
            top_row.addWidget(lbl_disp)

        lbl_badge_port = QLabel(f"{port_name}", card)
        lbl_badge_port.setObjectName("portBadge")
        top_row.addWidget(lbl_badge_port)

        fw_ver = port_info.get("fw_version")
        if fw_ver:
            lbl_fw = QLabel(f"FW {fw_ver}", card)
            lbl_fw.setStyleSheet(
                "background-color: rgba(124, 77, 255, 0.22); color: #e0aaff; "
                "border: 1px solid rgba(224, 64, 251, 0.50); border-radius: 4px; "
                "font-size: 10px; font-weight: bold; padding: 2px 7px;"
            )
            top_row.addWidget(lbl_fw)
        elif is_trzk:
            lbl_fw_old = QLabel("FW Lama", card)
            lbl_fw_old.setStyleSheet(
                "background-color: rgba(255, 170, 0, 0.14); color: #ffca28; "
                "border: 1px solid rgba(255, 170, 0, 0.45); border-radius: 4px; "
                "font-size: 10px; font-weight: bold; padding: 2px 7px;"
            )
            top_row.addWidget(lbl_fw_old)

        sync_ch = int(port_info.get("sync_channel") or 1)
        sync_role = int(port_info.get("sync_role") or 0)
        fo_count = int(port_info.get("failover_count") or 0)
        wifi_hidden = bool(port_info.get("wifi_hidden", False))
        if is_trzk:
            lbl_ch = QLabel(f"CH {sync_ch}", card)
            lbl_ch.setStyleSheet(
                "background-color: rgba(6, 182, 212, 0.16); color: #67e8f9; "
                "border: 1px solid rgba(56, 189, 248, 0.45); border-radius: 4px; "
                "font-size: 10px; font-weight: bold; padding: 2px 7px;"
            )
            top_row.addWidget(lbl_ch)

            if not is_remote:
                role_txt = "AUTO-MASTER" if sync_role == 0 else ("FORCE MASTER" if sync_role == 1 else "SLAVE ONLY")
                if fo_count > 0:
                    role_txt += f" (FO:{fo_count})"
                lbl_role = QLabel(role_txt, card)
                lbl_role.setStyleSheet(
                    "background-color: rgba(16, 185, 129, 0.14); color: #6ee7b7; "
                    "border: 1px solid rgba(52, 211, 153, 0.45); border-radius: 4px; "
                    "font-size: 9.5px; font-weight: bold; padding: 2px 6px;"
                )
                top_row.addWidget(lbl_role)
                if wifi_hidden:
                    lbl_wh = QLabel("WIFI HIDDEN", card)
                    lbl_wh.setStyleSheet(
                        "background-color: rgba(245, 158, 11, 0.16); color: #fcd34d; "
                        "border: 1px solid rgba(251, 191, 36, 0.45); border-radius: 4px; "
                        "font-size: 9.5px; font-weight: bold; padding: 2px 6px;"
                    )
                    top_row.addWidget(lbl_wh)

        top_row.addStretch()

        if is_remote:
            badge_text = "● REMOTE ONLINE"
            badge_style = "color: #c084fc; font-size: 10px; font-weight: bold; background: transparent; border: none;"
        elif is_trzk:
            badge_text = "● CONTROLLER ONLINE"
            badge_style = "color: #00e676; font-size: 10px; font-weight: bold; background: transparent; border: none;"
        elif is_esp:
            badge_text = "● USB SERIAL (READY)"
            badge_style = "color: #00e5ff; font-size: 10px; font-weight: bold; background: transparent; border: none;"
        else:
            badge_text = "● SERIAL PORT"
            badge_style = "color: #7b8ea6; font-size: 10px; font-weight: bold; background: transparent; border: none;"

        lbl_status = QLabel(badge_text, card)
        lbl_status.setStyleSheet(badge_style)
        top_row.addWidget(lbl_status)
        layout.addLayout(top_row)

        # Sub row: Details (Hardware specs, Memory, Banks, Sync Channel, and Realtime Battery & Temperature)
        desc_text = port_info.get("description", "")
        total_leds = port_info.get("total_leds", 0)
        sd_ready = port_info.get("sd_ready", True)
        mem_free = port_info.get("mem_free_mb") if port_info.get("mem_free_mb") is not None else port_info.get("sd_free_mb")
        mem_total = port_info.get("mem_total_mb") if port_info.get("mem_total_mb") is not None else port_info.get("sd_total_mb")
        bank_counts = port_info.get("bank_counts", [0, 0, 0, 0])
        bank_files = port_info.get("bank_files") or ["", "", "", ""]
        battery_pct = port_info.get("battery_pct", None)
        temp_c = port_info.get("temp_c", None)
        charging = bool(port_info.get("charging", False))
        chg_full = bool(port_info.get("chg_full", False))
        chip_id = str(port_info.get("chip_id") or "").strip()

        clean_type = (
            "MixTrix Remote" if is_remote else (
                "Umbrella V1" if "PAYUNG_V1" in dev_type.upper() else (
                    "Umbrella" if "PAYUNG" in dev_type.upper() else (
                        "Leviwand" if "LEVI" in dev_type.upper() else dev_type
                    )
                )
            )
        )
        if mem_free is not None and mem_total is not None and float(mem_total) > 0:
            mem_str = f"<b style='color:#00e676;'>Siap ({int(mem_free)}/{int(mem_total)} MB bebas)</b>"
        elif sd_ready:
            mem_str = "<b style='color:#00e676;'>Siap / Tersedia</b>"
        else:
            mem_str = "<b style='color:#ff5252;'>Memory Tidak Terdeteksi</b>"

        from ..core.serial_uploader import format_bank_display_name
        b_strs = []
        for i in range(4):
            bf = str(bank_files[i]).strip() if i < len(bank_files) else ""
            cnt = bank_counts[i] if i < len(bank_counts) else 0
            clean_bf = format_bank_display_name(bf)
            if clean_bf:
                b_strs.append(f"Bank {i+1}: <b style='color:#ffffff;'>{clean_bf}</b>")
            elif cnt > 0:
                b_strs.append(f"Bank {i+1}: <b style='color:#ffffff;'>bank{i+1}</b>")
            else:
                b_strs.append(f"Bank {i+1}: <span style='color:#64748b;'>Kosong</span>")
        bank_summary = " • ".join(b_strs)

        if battery_pct is not None:
            if charging:
                bat_col = "#00e676" if chg_full or battery_pct >= 99 else "#38bdf8"
                chg_note = " ⚡ PENUH" if chg_full else " ⚡ Charging"
                bat_html = f"<b style='color:{bat_col};'>{battery_pct}%{chg_note}</b>"
            else:
                bat_col = "#00e676" if battery_pct >= 60 else ("#ffab00" if battery_pct >= 25 else "#ff5252")
                bat_html = f"<b style='color:{bat_col};'>{battery_pct}%</b>"
        elif is_trzk and temp_c is not None:
            bat_html = "<span style='color:#7b8ea6;'>— (USB / Pin ADC belum aktif)</span>"
        else:
            bat_html = "<span style='color:#7b8ea6;'>— (Perlu Upgrade Firmware)</span>" if is_trzk else "<span style='color:#5c6f88;'>—</span>"

        if temp_c is not None:
            tmp_col = "#00e676" if temp_c < 50.0 else ("#ffab00" if temp_c < 68.0 else "#ff5252")
            tmp_html = f"<b style='color:{tmp_col};'>{temp_c:.1f}°C</b>"
        else:
            tmp_html = "<span style='color:#7b8ea6;'>— (Perlu Upgrade Firmware)</span>" if is_trzk else "<span style='color:#5c6f88;'>—</span>"

        is_native = bool(port_info.get("is_native", False))
        conn_label = (
            "MixTrix USB Data" if is_remote else (
                "MixTrix USB High-Speed" if is_native else "MixTrix USB Serial"
            )
        )
        id_html = f" &nbsp;|&nbsp; Hardware ID: <b style='color:#93c5fd;'>{chip_id}</b>" if chip_id else ""
        rec_hint = (
            "<br><span style='color:#fbbf24;'>⚡ MixTrix Recovery Mode Siap — Klik <b>Update FW</b> atau <b>Manual .mtfw</b> untuk pasang firmware otomatis.</span>"
            if (not is_trzk and is_esp) else ""
        )
        if is_remote:
            details_html = (
                f"<div style='color: #8899aa; font-size: 11px; line-height: 148%;'>"
                f"Tipe: <b style='color:#d8b4fe;'>{clean_type}</b> &nbsp;|&nbsp; Koneksi: <b style='color:#cbd5e1;'>{conn_label}</b>{id_html}<br>"
                f"Fungsi: <b style='color:#e2e8f0;'>Wireless Remote Controller</b> &nbsp;|&nbsp; Manajemen Channel &amp; Upgrade Firmware"
                f"</div>"
            )
        else:
            details_html = (
                f"<div style='color: #8899aa; font-size: 11px; line-height: 148%;'>"
                f"Tipe: <b style='color:#e0e8f5;'>{clean_type}</b> &nbsp;|&nbsp; Koneksi: <b style='color:#cbd5e1;'>{conn_label}</b>{id_html}<br>"
                f"Penyimpanan Memory: {mem_str} &nbsp;|&nbsp; Status Bank: {bank_summary}<br>"
                f"Baterai Realtime: {bat_html} &nbsp;|&nbsp; Suhu Sistem: {tmp_html}{rec_hint}"
                f"</div>"
            )
        lbl_details = QLabel(details_html, card)
        lbl_details.setStyleSheet("background: transparent; border: none;")
        layout.addWidget(lbl_details)

        # Action Rows: Line 1 (Identity & WiFi Security), Line 2 (Channel & Firmware)
        if is_trzk or is_esp:
            act_row = QHBoxLayout()
            act_row.setSpacing(6)
            act_row.setContentsMargins(0, 4, 0, 0)

            btn_ident = QPushButton("Identify", card)
            btn_ident.setIcon(make_ui_icon("target", 12, "#00e5ff"))
            btn_ident.setIconSize(QSize(12, 12))
            btn_ident.setCursor(Qt.CursorShape.PointingHandCursor)
            btn_ident.setToolTip("Kedipkan LED unit fisik secara langsung (aman saat USB standby)")
            btn_ident.setStyleSheet("""
                QPushButton {
                    background-color: #10172e; color: #38bdf8; border: 1px solid rgba(56, 189, 248, 0.45);
                    border-radius: 5px; padding: 4px 10px; font-size: 10.5px; font-weight: 600;
                }
                QPushButton:hover { background-color: #17254a; border-color: #00e5ff; color: #ffffff; }
            """)
            btn_ident.clicked.connect(lambda checked=False, p=port_name, s=ssid: self._identify_device(p, s))
            act_row.addWidget(btn_ident)

            if not is_remote:
                btn_rename = QPushButton("Ubah Nama / SSID", card)
                btn_rename.setIcon(make_ui_icon("edit", 12, "#38f6ff"))
                btn_rename.setIconSize(QSize(12, 12))
                btn_rename.setCursor(Qt.CursorShape.PointingHandCursor)
                btn_rename.setStyleSheet("""
                    QPushButton {
                        background-color: #10172e;
                        color: #38f6ff;
                        border: 1px solid rgba(0, 229, 255, 0.50);
                        border-radius: 5px;
                        padding: 4px 10px;
                        font-size: 10.5px;
                        font-weight: 600;
                    }
                    QPushButton:hover {
                        background-color: #17254a;
                        border-color: #00e5ff;
                        color: #ffffff;
                    }
                """)
                btn_rename.clicked.connect(lambda checked=False, p=port_name, s=ssid: self._rename_device_ssid(p, s))
                act_row.addWidget(btn_rename)

                btn_wifi_pass = QPushButton("Password WiFi", card)
                btn_wifi_pass.setIcon(make_ui_icon("lock", 12, "#fbbf24"))
                btn_wifi_pass.setIconSize(QSize(12, 12))
                btn_wifi_pass.setCursor(Qt.CursorShape.PointingHandCursor)
                btn_wifi_pass.setToolTip("Ubah password hotspot WiFi controller (8–32 karakter)")
                btn_wifi_pass.setStyleSheet("""
                    QPushButton {
                        background-color: #181726;
                        color: #fde047;
                        border: 1px solid rgba(251, 191, 36, 0.45);
                        border-radius: 5px;
                        padding: 4px 10px;
                        font-size: 10.5px;
                        font-weight: 600;
                    }
                    QPushButton:hover {
                        background-color: #292316;
                        border-color: #fbbf24;
                        color: #ffffff;
                    }
                """)
                btn_wifi_pass.clicked.connect(lambda checked=False, p=port_name, s=ssid: self._change_device_wifi_password(p, s))
                act_row.addWidget(btn_wifi_pass)

                btn_hide_wifi = QPushButton("WiFi Hidden" if wifi_hidden else "Hide WiFi", card)
                btn_hide_wifi.setCheckable(True)
                btn_hide_wifi.setChecked(wifi_hidden)
                btn_hide_wifi.setIcon(make_ui_icon("eye_off" if wifi_hidden else "eye", 12, "#fcd34d" if wifi_hidden else "#cbd5e1"))
                btn_hide_wifi.setIconSize(QSize(12, 12))
                btn_hide_wifi.setCursor(Qt.CursorShape.PointingHandCursor)
                btn_hide_wifi.setToolTip("Sembunyikan SSID WiFi agar tidak muncul di scan HP umum (sinkronasi nirkabel tetap berjalan normal)")
                btn_hide_wifi.setStyleSheet("""
                    QPushButton {
                        background-color: #121a2d;
                        color: #cbd5e1;
                        border: 1px solid #2b4466;
                        border-radius: 5px;
                        padding: 4px 10px;
                        font-size: 10.5px;
                        font-weight: 600;
                    }
                    QPushButton:checked {
                        background-color: #2e1d0b;
                        color: #fcd34d;
                        border-color: #f59e0b;
                    }
                    QPushButton:hover { border-color: #38bdf8; color: #ffffff; }
                """)
                btn_hide_wifi.toggled.connect(lambda checked, p=port_name, s=ssid: self._toggle_device_wifi_hidden(p, s, checked))
                act_row.addWidget(btn_hide_wifi)

            act_row.addStretch()
            layout.addLayout(act_row)

            act_row2 = QHBoxLayout()
            act_row2.setSpacing(6)
            act_row2.setContentsMargins(0, 2, 0, 0)

            combo_ch = QComboBox(card)
            for ch_n in range(1, 17):
                combo_ch.addItem(f"CH {ch_n}", ch_n)
            combo_ch.blockSignals(True)
            combo_ch.setCurrentIndex(max(0, min(15, sync_ch - 1)))
            combo_ch.blockSignals(False)
            combo_ch.setToolTip("Sync Channel (CH 1–16): bedakan channel tiap panggung di 1 venue agar tidak saling terima sinyal")
            combo_ch.setStyleSheet(
                "QComboBox { background-color: #10172e; color: #67e8f9; border: 1px solid #2b4466; "
                "border-radius: 5px; padding: 3px 8px; font-size: 10.5px; font-weight: 700; }"
            )
            combo_ch.currentIndexChanged.connect(lambda idx, p=port_name, cb=combo_ch: self._change_device_channel(p, int(cb.itemData(idx))))
            act_row2.addWidget(combo_ch)

            if not is_remote:
                combo_role = QComboBox(card)
                combo_role.addItem("Auto-Master (<300ms)", 0)
                combo_role.addItem("Force Master", 1)
                combo_role.addItem("Force Slave", 2)
                combo_role.blockSignals(True)
                combo_role.setCurrentIndex(max(0, min(2, sync_role)))
                combo_role.blockSignals(False)
                combo_role.setToolTip("Sync Role Failover: Auto-Master otomatis mengambil alih < 300ms jika Master utama mati")
                combo_role.setStyleSheet(
                    "QComboBox { background-color: #10172e; color: #6ee7b7; border: 1px solid #2b4466; "
                    "border-radius: 5px; padding: 3px 8px; font-size: 10px; font-weight: 700; }"
                )
                combo_role.currentIndexChanged.connect(lambda idx, p=port_name, cb=combo_role: self._change_device_role(p, int(cb.itemData(idx))))
                act_row2.addWidget(combo_role)

            # Online Firmware Update button (always available; requires internet connection)
            fw_info = self._latest_fw_info or {}
            latest_fw = fw_info.get("latest_version", "")
            card_dev_type = resolve_controller_device_type(port_info)
            card_assets = fw_info.get("assets") or []
            if card_assets and card_dev_type != "UNKNOWN":
                card_matched = pick_firmware_asset_for_device(card_assets, device_type=card_dev_type, port_info=port_info)
                has_matching_asset = bool(card_matched and card_matched.get("browser_download_url"))
            else:
                fb_name = str(fw_info.get("asset_name") or "")
                has_matching_asset = bool(
                    fw_info.get("download_url")
                    and card_dev_type
                    and card_dev_type != "UNKNOWN"
                    and classify_firmware_asset_variant(fb_name) == card_dev_type
                )
            has_fw_update = bool(
                fw_info.get("status") == "ok"
                and latest_fw
                and has_matching_asset
                and (not fw_ver or is_newer_version(latest_fw, str(fw_ver)))
            )
            fw_btn_text = f"Update FW v{latest_fw}" if has_fw_update else "Cek & Update FW"
            btn_fw_online = QPushButton(fw_btn_text, card)
            btn_fw_online.setIcon(make_ui_icon("reset", 12, "#031018" if has_fw_update else "#ffffff"))
            btn_fw_online.setIconSize(QSize(12, 12))
            btn_fw_online.setCursor(Qt.CursorShape.PointingHandCursor)
            btn_fw_online.setToolTip("Unduh & pasang firmware resmi MixTrix Controller secara online (wajib koneksi internet)")
            if has_fw_update:
                btn_fw_online.setStyleSheet("""
                    QPushButton {
                        background: qlineargradient(x1:0, y1:0, x2:1, y2:0, stop:0 #00c853, stop:1 #00b8d4);
                        color: #031018;
                        border: 1px solid #4ade80;
                        border-radius: 5px;
                        padding: 4px 10px;
                        font-size: 10.5px;
                        font-weight: 700;
                    }
                    QPushButton:hover {
                        background: qlineargradient(x1:0, y1:0, x2:1, y2:0, stop:0 #00e676, stop:1 #00e5ff);
                        border-color: #ffffff;
                    }
                """)
            else:
                btn_fw_online.setStyleSheet("""
                    QPushButton {
                        background: qlineargradient(x1:0, y1:0, x2:1, y2:0, stop:0 #0ea5e9, stop:1 #7c4dff);
                        color: #ffffff;
                        border: 1px solid #38bdf8;
                        border-radius: 5px;
                        padding: 4px 10px;
                        font-size: 10.5px;
                        font-weight: 600;
                    }
                    QPushButton:hover {
                        background: qlineargradient(x1:0, y1:0, x2:1, y2:0, stop:0 #00e5ff, stop:1 #a855f7);
                        border-color: #ffffff;
                    }
                """)
            btn_fw_online.clicked.connect(lambda checked=False, p=port_name, s=ssid, fv=fw_ver: self._start_online_fw_update(p, s, fv))
            act_row2.addWidget(btn_fw_online)

            btn_fw = QPushButton("Manual .mtfw", card)
            btn_fw.setIcon(make_ui_icon("memory", 12, "#ffffff"))
            btn_fw.setIconSize(QSize(12, 12))
            btn_fw.setCursor(Qt.CursorShape.PointingHandCursor)
            btn_fw.setStyleSheet("""
                QPushButton {
                    background: qlineargradient(x1:0, y1:0, x2:1, y2:0, stop:0 #6d28d9, stop:1 #d946ef);
                    color: #ffffff;
                    border: 1px solid #f042ff;
                    border-radius: 5px;
                    padding: 4px 10px;
                    font-size: 10.5px;
                    font-weight: 600;
                }
                QPushButton:hover {
                    background: qlineargradient(x1:0, y1:0, x2:1, y2:0, stop:0 #8b5cf6, stop:1 #ff40cc);
                    border-color: #ffffff;
                }
            """)
            btn_fw.clicked.connect(lambda checked=False, p=port_name, s=ssid: self._upgrade_device_firmware(p, s))
            act_row2.addWidget(btn_fw)

            act_row2.addStretch()
            layout.addLayout(act_row2)

        return card

    def _identify_device(self, port_name: str, ssid: str):
        ok, msg = blink_identify_device(port_name)
        self.lbl_status.setText(msg)
        if not ok:
            QMessageBox.warning(self, f"Identify {ssid}", msg)

    def _change_device_channel(self, port_name: str, channel: int):
        ok, msg = set_device_channel(port_name, channel)
        self.lbl_status.setText(msg)

    def _change_device_role(self, port_name: str, role_mode: int):
        ok, msg = set_device_sync_role(port_name, role_mode)
        self.lbl_status.setText(msg)
        if ok:
            self.scan_devices(force=True)
        else:
            QMessageBox.warning(self, "Auto-Master Sync Role", msg)
        if ok:
            self.refresh_devices()
        else:
            QMessageBox.warning(self, f"Ubah Channel ({port_name})", msg)

    def _apply_channel_to_all(self):
        ch = int(self.combo_all_channel.currentData() or 1)
        targets = [p.get("port") for p in self._detected_ports if p.get("is_trzk") or p.get("is_esp")]
        if not targets:
            QMessageBox.information(self, "Set Channel", "Belum ada controller terhubung.")
            return
        ok_cnt = 0
        for p_name in targets:
            ok, _ = set_device_channel(p_name, ch)
            if ok:
                ok_cnt += 1
        self.lbl_status.setText(f"CH {ch} diterapkan ke {ok_cnt}/{len(targets)} controller.")
        self.refresh_devices()

    def _rename_device_ssid(self, port_name: str, current_ssid: str):
        dev_match = next((d for d in (self._detected_ports or []) if d.get("port") == port_name), None)
        if is_remote_controller_device(dev_match):
            QMessageBox.information(
                self,
                "Nama Remote Terkunci",
                "Nama MixTrix Remote bersifat permanen dan tidak dapat diubah.",
            )
            return
        new_name, ok = QInputDialog.getText(
            self,
            "Ubah Nama Device & WiFi SSID",
            f"Masukkan nama baru untuk controller di {port_name} (1–24 karakter).\n"
            f"Nama ini sekaligus mengubah nama WiFi Hotspot (SSID) perangkat:",
            text=str(current_ssid or "")
        )
        if not ok:
            return
        new_name = new_name.strip()
        if not (1 <= len(new_name) <= 24):
            QMessageBox.warning(self, "Nama Tidak Valid", "Nama device / SSID harus antara 1 sampai 24 karakter.")
            return

        self.lbl_status.setText(f"Mengubah nama & SSID {port_name} menjadi '{new_name}'...")
        success, msg = set_device_ssid(port_name, new_name)
        if success:
            QMessageBox.information(self, "Nama Device & SSID Diperbarui", msg)
            self.lbl_status.setText(f"SSID diubah ke '{new_name}'. Menunggu controller restart...")
            QTimer.singleShot(2500, self.refresh_devices)
        else:
            QMessageBox.warning(self, "Gagal Mengubah Nama / SSID", msg)
            self.lbl_status.setText("Gagal mengubah nama device / SSID.")

    def _change_device_wifi_password(self, port_name: str, current_ssid: str):
        new_pass, ok = QInputDialog.getText(
            self,
            "Ubah Password WiFi Controller",
            f"Masukkan password WiFi baru untuk '{current_ssid}' ({port_name}):\n"
            f"Wajib 8–32 karakter ASCII (default pabrik: 12345678).",
        )
        if not ok:
            return
        if not (8 <= len(new_pass) <= 32) or "|" in new_pass or any(ord(ch) < 32 or ord(ch) > 126 for ch in new_pass):
            QMessageBox.warning(self, "Password Tidak Valid", "Password WiFi wajib 8–32 karakter ASCII standar (tanpa '|').")
            return
        self.lbl_status.setText(f"Mengubah password WiFi {current_ssid} ({port_name})...")
        success, msg = set_device_wifi_password(port_name, new_pass)
        self.lbl_status.setText(msg)
        if success:
            QMessageBox.information(self, "Password WiFi Diperbarui", msg)
        else:
            QMessageBox.warning(self, "Gagal Ubah Password WiFi", msg)

    def _toggle_device_wifi_hidden(self, port_name: str, current_ssid: str, hide: bool):
        self.lbl_status.setText(f"Mengatur Hide WiFi untuk {current_ssid} ({port_name})...")
        success, msg = set_device_wifi_hidden(port_name, bool(hide))
        self.lbl_status.setText(msg)
        if success:
            self.refresh_devices()
        else:
            QMessageBox.warning(self, f"Hide WiFi ({current_ssid})", msg)
            self.refresh_devices()

    def _on_fw_update_checked(self, info: dict):
        self._latest_fw_info = info
        if info.get("status") == "ok" and info.get("latest_version") and not self._is_fw_upgrading():
            if self._detected_ports:
                self._render_ports_list(self._detected_ports)

    def _require_internet_for_upgrade(self) -> bool:
        """Enforces online connectivity before allowing any firmware upgrade."""
        if not is_internet_available(timeout=2.5):
            self.lbl_status.setText("⚠ Offline — Koneksi internet diperlukan untuk upgrade firmware.")
            QMessageBox.warning(
                self,
                "Koneksi Internet Diperlukan (Harus Online)",
                "Tidak dapat melakukan upgrade firmware saat offline.\n\n"
                "Untuk keamanan dan verifikasi firmware resmi MixTrix Controller, "
                "komputer harus terhubung ke internet (Online) terlebih dahulu.\n\n"
                "Silakan sambungkan WiFi / internet lalu coba lagi.",
            )
            return False
        return True

    def _start_online_fw_update(self, port_name: str, current_ssid: str, current_fw: Optional[str] = None):
        if self._is_fw_upgrading() or (self._fw_dl_worker and self._fw_dl_worker.isRunning()):
            QMessageBox.information(self, "Sedang Berjalan", "Proses update firmware sedang berlangsung.")
            return
        if not self._require_internet_for_upgrade():
            return

        info = self._latest_fw_info or {}
        if info.get("status") != "ok" or not info.get("download_url"):
            # Re-check online firmware releases immediately
            self.lbl_status.setText("Memeriksa rilis firmware terbaru secara online...")
            self._latest_fw_info = None
            self.refresh_devices()
            QMessageBox.information(
                self,
                "Cek Firmware Online",
                "Sedang memeriksa rilis firmware terbaru dari server.\n"
                "Jika sudah ada versi terbaru, tombol hijau '⬇ Update FW' akan langsung muncul.",
            )
            return

        dev_match = next((d for d in (self._detected_ports or []) if d.get("port") == port_name), None)
        dev_type_str = resolve_controller_device_type(dev_match)
        assets_list = info.get("assets") or []

        # Recovery / UNKNOWN port: do NOT blindly assume Default Payung if multiple variants exist!
        if dev_type_str == "UNKNOWN" and len(assets_list) > 1:
            choices = []
            for a in assets_list:
                aname = str(a.get("name") or "")
                var = classify_firmware_asset_variant(aname)
                label = (
                    "Umbrella V1 (1.108 LED)" if var == "PAYUNG_V1" else (
                        "Umbrella Default (1.352 LED)" if var == "PAYUNG" else (
                            "LED Costume" if var == "COSTUME" else var
                        )
                    )
                )
                choices.append((f"{label} — {aname}", var))
            items_txt = [c[0] for c in choices]
            chosen_txt, ok_pick = QInputDialog.getItem(
                self,
                "Pilih Tipe Controller (Recovery Mode)",
                f"Perangkat di {port_name} sedang dalam Recovery Mode dan tidak mengirim identitas hardware.\n"
                f"Pilih model controller yang sesuai agar tidak salah firmware:",
                items_txt,
                0,
                False,
            )
            if not ok_pick or not chosen_txt:
                return
            for lbl, var in choices:
                if lbl == chosen_txt:
                    dev_type_str = var
                    break

        total_leds_int = int((dev_match or {}).get("total_leds") or 0)
        matched_asset = pick_firmware_asset_for_device(assets_list, device_type=dev_type_str, total_leds=total_leds_int)
        if matched_asset:
            dl_url = str(matched_asset.get("browser_download_url") or "")
            chosen_asset_name = str(matched_asset.get("name") or f"Mixtrix_Firmware_v{info.get('latest_version', '')}.mtfw")
            chosen_asset_size = int(matched_asset.get("size", 0) or 0)
        elif assets_list or not dev_type_str or dev_type_str == "UNKNOWN" or classify_firmware_asset_variant(str(info.get("asset_name") or "")) != dev_type_str:
            QMessageBox.warning(
                self,
                "Paket Firmware Khusus Belum Tersedia",
                f"Paket firmware khusus untuk perangkat '{current_ssid}' ({dev_type_str or 'UNKNOWN'}) belum ditemukan pada rilis online.\n"
                f"Upgrade dibatalkan demi keamanan agar tidak salah flash firmware tipe lain.",
            )
            return
        else:
            dl_url = info.get("download_url", "")
            chosen_asset_name = info.get("asset_name", f"Mixtrix_Firmware_v{info.get('latest_version', '')}.mtfw")
            chosen_asset_size = int(info.get("asset_size", 0) or 0)

        latest = info.get("latest_version", "")
        if current_fw and not is_newer_version(latest, str(current_fw)):
            QMessageBox.information(
                self,
                "Firmware Sudah Terbaru",
                f"Perangkat '{current_ssid}' sudah menggunakan firmware versi terbaru ({current_fw}).",
            )
            return
        notes = (info.get("release_notes") or "").strip()[:320]

        reply = QMessageBox.question(
            self,
            f"Update Firmware ke v{latest}",
            f"Unduh & pasang firmware terbaru v{latest} ({chosen_asset_name}) ke perangkat '{current_ssid}' ({port_name})?\n\n"
            f"Catatan rilis:\n{notes}\n\n"
            f"Jangan cabut kabel USB sampai proses selesai.",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
            QMessageBox.StandardButton.Yes,
        )
        if reply != QMessageBox.StandardButton.Yes:
            return

        self._pending_online_target = (port_name, current_ssid)
        self._set_upgrade_lock(True)
        self.fw_progress_bar.setValue(0)
        self.fw_progress_bar.setVisible(True)
        self.lbl_status.setText(f"Mengunduh firmware v{latest} ({chosen_asset_name}) untuk {current_ssid}...")

        self._fw_dl_worker = FirmwareDownloadWorker(
            download_url=dl_url,
            asset_name=chosen_asset_name,
            expected_size=chosen_asset_size,
            parent=self,
        )
        self._fw_dl_worker.progress.connect(self._on_fw_progress)
        self._fw_dl_worker.finished_download.connect(self._on_online_fw_downloaded)
        self._fw_dl_worker.start()

    def _on_online_fw_downloaded(self, success: bool, path_or_err: str):
        if not success:
            self._set_upgrade_lock(False)
            self.fw_progress_bar.setVisible(False)
            self.lbl_status.setText("Unduhan firmware gagal.")
            QMessageBox.warning(self, "Unduhan Firmware Gagal", path_or_err)
            return
        target = self._pending_online_target
        if not target:
            self._set_upgrade_lock(False)
            return
        port_name, _ = target
        self._launch_fw_flash(port_name, path_or_err)

    def _upgrade_device_firmware(self, port_name: str, current_ssid: str):
        if self._fw_worker is not None and self._fw_worker.isRunning():
            QMessageBox.information(self, "Sedang Berjalan", "Proses upgrade firmware sedang berlangsung.")
            return

        bin_path, _ = QFileDialog.getOpenFileName(
            self,
            f"Pilih File Firmware (.mtfw) untuk {current_ssid} ({port_name})",
            get_last_dialog_dir("firmware"),
            "MixTrix Firmware (*.mtfw *.trzk);;All Files (*.*)"
        )
        if not bin_path:
            return
        remember_dialog_dir(bin_path, "firmware")

        # Safety cross-flash check on Manual .mtfw selection too
        dev_match = next((d for d in (self._detected_ports or []) if d.get("port") == port_name), None)
        dev_type_str = resolve_controller_device_type(dev_match)
        file_variant = classify_firmware_asset_variant(os.path.basename(bin_path))
        if dev_type_str and dev_type_str != "UNKNOWN" and file_variant != dev_type_str:
            warn_reply = QMessageBox.warning(
                self,
                "Peringatan: Tipe Firmware Tidak Cocok!",
                f"Perangkat '{current_ssid}' di {port_name} terdeteksi sebagai tipe '{dev_type_str}',\n"
                f"sedangkan file yang Anda pilih ('{os.path.basename(bin_path)}') terdeteksi untuk tipe '{file_variant}'.\n\n"
                f"Apakah Anda YAKIN tetap ingin melanjutkan flash firmware ini?\n"
                f"(Pilih Yes hanya jika Anda memang sedang memulihkan board yang sebelumnya salah ter-flash.)",
                QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
                QMessageBox.StandardButton.No,
            )
            if warn_reply != QMessageBox.StandardButton.Yes:
                return

        reply = QMessageBox.question(
            self,
            "Konfirmasi Upgrade Firmware",
            f"Upgrade firmware perangkat '{current_ssid}' ({port_name}) menggunakan:\n\n"
            f"{os.path.basename(bin_path)}\n\n"
            f"Semua kontrol akan dikunci otomatis selama proses berlangsung.\n"
            f"Jangan cabut kabel USB sampai selesai. Lanjutkan?",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
            QMessageBox.StandardButton.No
        )
        if reply != QMessageBox.StandardButton.Yes:
            return

        self._set_upgrade_lock(True)
        self._launch_fw_flash(port_name, bin_path)

    def _launch_fw_flash(self, port_name: str, fw_path: str):
        self.fw_progress_bar.setValue(0)
        self.fw_progress_bar.setVisible(True)
        self.lbl_status.setText(f"⚠ UPGRADE FIRMWARE KE {port_name} — JANGAN CABUT USB / TUTUP APLIKASI...")

        # Pause Live Mirror & Live Sync on parent MainWindow if active
        pw = self.parent()
        if pw is not None:
            if hasattr(pw, "live_mirror") and pw.live_mirror.is_enabled():
                pw.live_mirror.set_enabled(False)
                if hasattr(pw, "timeline_toolbar") and hasattr(pw.timeline_toolbar, "btn_live_mirror"):
                    pw.timeline_toolbar.btn_live_mirror.blockSignals(True)
                    pw.timeline_toolbar.btn_live_mirror.setChecked(False)
                    pw.timeline_toolbar.btn_live_mirror.blockSignals(False)

        dev_match = next((d for d in (self._detected_ports or []) if d.get("port") == port_name), None)
        force_bt = bool(dev_match and not dev_match.get("is_trzk"))
        self._fw_worker = FirmwareUpgradeWorker(port_name, fw_path, baudrate=2000000, parent=self, force_bootloader=force_bt)
        self._fw_worker.progress.connect(self._on_fw_progress)
        self._fw_worker.upgrade_finished.connect(self._on_fw_finished)
        self._fw_worker.start()

    def _is_fw_upgrading(self) -> bool:
        return self._fw_worker is not None and self._fw_worker.isRunning()

    def _set_upgrade_lock(self, locked: bool):
        """Locks all dialog controls & prevents accidental close/interrupt during firmware flashing."""
        enabled = not locked
        self.btn_refresh.setEnabled(enabled)
        if hasattr(self, "btn_close"):
            self.btn_close.setEnabled(enabled)
        if hasattr(self, "btn_close_bottom"):
            self.btn_close_bottom.setEnabled(enabled)
        if hasattr(self, "scroll_area"):
            self.scroll_area.setEnabled(enabled)

    def _on_fw_progress(self, pct: int, msg: str):
        self.fw_progress_bar.setValue(pct)
        self.lbl_status.setText(f"⚠ {msg} (Jangan cabut USB)")

    def _on_fw_finished(self, success: bool, msg: str):
        if self._fw_worker is not None:
            self._fw_worker.wait(1500)
            self._fw_worker = None
        self._set_upgrade_lock(False)
        if success:
            self.fw_progress_bar.setValue(100)
            self.lbl_status.setText("✓ Upgrade firmware berhasil! Controller sedang restart...")
            QMessageBox.information(self, "Upgrade Firmware Berhasil", msg)
            self.fw_progress_bar.setVisible(False)
            self.lbl_status.setText("Memindai ulang perangkat setelah restart...")
            QTimer.singleShot(2500, self.refresh_devices)
            QTimer.singleShot(5200, self.refresh_devices)
        else:
            self.fw_progress_bar.setVisible(False)
            self.lbl_status.setText("Upgrade firmware gagal.")
            QMessageBox.warning(self, "Upgrade Firmware Gagal", msg)

    def reject(self):
        if self._is_fw_upgrading():
            return
        super().reject()

    def showEvent(self, event):
        super().showEvent(event)
        if self.parent():
            self.setGeometry(self.parent().rect())

    def mousePressEvent(self, event):
        # Click outside main card to dismiss modal (disabled while firmware upgrade is locked)
        if hasattr(self, "card"):
            card_geo = self.card.geometry()
            pos = event.position().toPoint()
            if not card_geo.contains(pos):
                if not self._is_fw_upgrading():
                    self.reject()
                return
            # If clicked in card header region (top 68px), allow dragging dialog
            if pos.y() - card_geo.top() <= 68:
                self._drag_pos = event.globalPosition().toPoint() - self.card.pos()
                event.accept()
                return
        super().mousePressEvent(event)

    def mouseMoveEvent(self, event):
        if self._drag_pos is not None and (event.buttons() & Qt.MouseButton.LeftButton):
            new_pos = event.globalPosition().toPoint() - self._drag_pos
            self.card.move(new_pos)
            event.accept()
            return
        super().mouseMoveEvent(event)

    def mouseReleaseEvent(self, event):
        self._drag_pos = None
        super().mouseReleaseEvent(event)

    def keyPressEvent(self, event):
        if event.key() == Qt.Key.Key_Escape:
            if not self._is_fw_upgrading():
                self.reject()
            return
        super().keyPressEvent(event)
