"""
Studio Pro Auto-Update Dialog for MixTrix Composer:
- Displays available update version, richly formatted changelog (GitHub Markdown -> Styled HTML), and installer size
- Downloads Mixtrix_Composer_Setup.exe in-app with live progress & speed
- Launches the Setup Installer and exits Composer cleanly
"""

import os
import re
import html
from typing import Optional, Dict, Any

from PySide6.QtWidgets import (
    QDialog, QVBoxLayout, QHBoxLayout, QLabel, QPushButton, QFrame,
    QProgressBar, QTextEdit, QMessageBox, QApplication
)
from PySide6.QtCore import Qt, QPoint, QSize, QTimer
from PySide6.QtGui import QPixmap

from ..core.path_utils import get_resource_path
from ..core.updater import (
    APP_VERSION,
    UpdateCheckWorker,
    UpdateDownloadWorker,
    FirmwareDownloadWorker,
    pick_firmware_asset_for_device,
    resolve_controller_device_type,
    classify_firmware_asset_variant,
    launch_installer,
)
from .vector_icons import VectorButton, make_ui_icon


def _render_markdown_to_html(md_text: str) -> str:
    """Converts GitHub Release Markdown (headings, bullets, bold, italic, inline code, hr) into clean Studio Pro HTML."""
    lines = (md_text or "").replace("\r\n", "\n").split("\n")
    out = []
    in_list = False

    def _fmt_inline(raw: str) -> str:
        s = html.escape(raw)
        # Bold + inline code combinations: **`code`**
        s = re.sub(
            r"\*\*`([^`]+)`\*\*",
            r"<span style='background-color:#15233d; color:#7ef9ff; font-weight:700; padding:1px 4px;'>\1</span>",
            s,
        )
        # Bold: **text**
        s = re.sub(r"\*\*([^*]+)\*\*", r"<b style='color:#ffffff;'>\1</b>", s)
        # Inline code: `code`
        s = re.sub(
            r"`([^`]+)`",
            r"<span style='background-color:#15233d; color:#7ef9ff; font-family:Consolas,monospace; padding:1px 4px;'>\1</span>",
            s,
        )
        # Italic: *text*
        s = re.sub(r"\*([^*]+)\*", r"<i style='color:#9fb8d8;'>\1</i>", s)
        return s

    for line in lines:
        stripped = line.strip()
        if not stripped:
            if in_list:
                out.append("</ul>")
                in_list = False
            continue

        if stripped in ("---", "***", "___"):
            if in_list:
                out.append("</ul>")
                in_list = False
            out.append("<hr style='border:0; border-top:1px solid #1f304d; margin:8px 0;'>")
            continue

        if stripped.startswith("### "):
            if in_list:
                out.append("</ul>")
                in_list = False
            out.append(
                f"<div style='color:#38bdf8; font-size:12px; font-weight:700; margin-top:10px; margin-bottom:4px;'>"
                f"{_fmt_inline(stripped[4:].strip())}</div>"
            )
            continue

        if stripped.startswith("## "):
            if in_list:
                out.append("</ul>")
                in_list = False
            out.append(
                f"<div style='color:#ffffff; font-size:14px; font-weight:700; margin-top:2px; margin-bottom:6px;'>"
                f"{_fmt_inline(stripped[3:].strip())}</div>"
            )
            continue

        if stripped.startswith("# "):
            if in_list:
                out.append("</ul>")
                in_list = False
            out.append(
                f"<div style='color:#00e5ff; font-size:15px; font-weight:700; margin-top:2px; margin-bottom:6px;'>"
                f"{_fmt_inline(stripped[2:].strip())}</div>"
            )
            continue

        if stripped.startswith("- ") or stripped.startswith("* "):
            if not in_list:
                out.append("<ul style='margin:2px 0 6px 0; padding-left:18px;'>")
                in_list = True
            out.append(
                f"<li style='margin-bottom:4px; line-height:145%; color:#cfe0f5;'>"
                f"{_fmt_inline(stripped[2:].strip())}</li>"
            )
            continue

        if in_list:
            out.append("</ul>")
            in_list = False
        out.append(f"<p style='margin:4px 0; line-height:145%; color:#b9cde6;'>{_fmt_inline(stripped)}</p>")

    if in_list:
        out.append("</ul>")

    return (
        "<div style='font-family:Inter,Segoe UI,sans-serif; font-size:11.5px; color:#cfe0f5;'>"
        + "".join(out)
        + "</div>"
    )


class UpdateDialog(QDialog):
    """Frameless Studio Pro Glassmorphic Auto-Updater Modal."""

    def __init__(self, update_info: Optional[Dict[str, Any]] = None, parent=None):
        super().__init__(parent)
        self.update_info: Optional[Dict[str, Any]] = update_info
        self._check_worker: Optional[UpdateCheckWorker] = None
        self._dl_worker: Optional[UpdateDownloadWorker] = None
        self._drag_pos: Optional[QPoint] = None

        self.setWindowTitle("Pembaruan MixTrix Composer")
        self.setWindowFlags(Qt.WindowType.Dialog | Qt.WindowType.FramelessWindowHint)
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground, True)
        self.setStyleSheet("QDialog { background-color: rgba(5, 7, 11, 0.76); }")

        if parent:
            self.resize(parent.size())
        else:
            self.setFixedSize(620, 480)

        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.setAlignment(Qt.AlignmentFlag.AlignCenter)

        self.card = QFrame(self)
        self.card.setObjectName("updateCard")
        self.card.setFixedSize(570, 435)
        self.card.setStyleSheet("""
            QFrame#updateCard {
                background-color: #0c1017;
                border: 1.5px solid #243656;
                border-radius: 12px;
            }
            QFrame#updateCard QLabel {
                background: transparent;
                border: none;
            }
            QFrame#verBanner {
                background: qlineargradient(x1:0, y1:0, x2:1, y2:0, stop:0 #0d162b, stop:1 #1a1030);
                border: 1px solid #263c63;
                border-radius: 9px;
            }
            QTextEdit#notesBox {
                background-color: #080c14;
                border: 1px solid #1d2b44;
                border-radius: 8px;
                color: #cfe0f5;
                font-family: 'Inter', 'Segoe UI', sans-serif;
                font-size: 11.5px;
                padding: 10px 12px;
            }
            QProgressBar {
                background-color: #0a0f1a;
                border: 1px solid #22324f;
                border-radius: 5px;
                height: 12px;
                text-align: center;
                color: #ffffff;
                font-size: 9.5px;
                font-weight: bold;
            }
            QProgressBar::chunk {
                background: qlineargradient(x1:0, y1:0, x2:1, y2:0, stop:0 #00e5ff, stop:0.55 #7c4dff, stop:1 #e040fb);
                border-radius: 4px;
            }
            QPushButton {
                background-color: #141d30;
                color: #d8e6f8;
                border: 1px solid #283c60;
                border-radius: 7px;
                padding: 7px 14px;
                font-size: 11.5px;
                font-weight: 600;
            }
            QPushButton:hover {
                background-color: #1b2842;
                border-color: #00e5ff;
                color: #ffffff;
            }
            QPushButton#primaryUpdateBtn {
                background: qlineargradient(x1:0, y1:0, x2:1, y2:0, stop:0 #00c4e8, stop:1 #a855f7);
                color: #ffffff;
                border: 1px solid #38bdf8;
                font-weight: 700;
            }
            QPushButton#primaryUpdateBtn:hover {
                background: qlineargradient(x1:0, y1:0, x2:1, y2:0, stop:0 #00e5ff, stop:1 #c084fc);
            }
            QPushButton:disabled {
                background-color: #111622;
                color: #556680;
                border-color: #1b2436;
            }
        """)
        outer.addWidget(self.card)

        lay = QVBoxLayout(self.card)
        lay.setContentsMargins(18, 14, 18, 14)
        lay.setSpacing(10)

        # 0. Clean Title Bar (no Repo button)
        tbar = QHBoxLayout()
        header_path = get_resource_path("assets/icons/header_banner.png")
        if os.path.exists(header_path):
            lbl_b = QLabel(self.card)
            lbl_b.setPixmap(QPixmap(header_path).scaledToHeight(22, Qt.TransformationMode.SmoothTransformation))
            lbl_b.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents, True)
            tbar.addWidget(lbl_b)
        lbl_t = QLabel("— Pembaruan Aplikasi", self.card)
        lbl_t.setStyleSheet("color: #93a9c4; font-size: 11px; margin-left: 4px;")
        lbl_t.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents, True)
        tbar.addWidget(lbl_t)
        tbar.addStretch()

        btn_x = VectorButton("close_x", self.card, size=26, tooltip="Tutup (Esc)")
        btn_x.clicked.connect(self._on_close_clicked)
        tbar.addWidget(btn_x)
        lay.addLayout(tbar)

        # 1. Version Status Banner
        banner = QFrame(self.card)
        banner.setObjectName("verBanner")
        b_lay = QVBoxLayout(banner)
        b_lay.setContentsMargins(14, 10, 14, 10)
        b_lay.setSpacing(4)

        self.lbl_headline = QLabel("Memeriksa pembaruan terbaru...", banner)
        self.lbl_headline.setStyleSheet("color: #00e5ff; font-size: 13.5px; font-weight: 700;")
        b_lay.addWidget(self.lbl_headline)

        self.lbl_sub = QLabel(f"Versi terpasang saat ini: v{APP_VERSION}", banner)
        self.lbl_sub.setStyleSheet("color: #9cb4d2; font-size: 10.5px;")
        self.lbl_sub.setWordWrap(True)
        b_lay.addWidget(self.lbl_sub)
        lay.addWidget(banner)

        # 2. Rich Formatted Release Notes Box
        lbl_notes_hdr = QLabel("Catatan Pembaruan (Changelog):", self.card)
        lbl_notes_hdr.setStyleSheet("color: #a9bed8; font-size: 11px; font-weight: 600;")
        lay.addWidget(lbl_notes_hdr)

        self.txt_notes = QTextEdit(self.card)
        self.txt_notes.setObjectName("notesBox")
        self.txt_notes.setReadOnly(True)
        self.txt_notes.setHtml(_render_markdown_to_html("Menghubungi server pembaruan..."))
        lay.addWidget(self.txt_notes, 1)

        # 3. Download Progress Area
        self.progress_bar = QProgressBar(self.card)
        self.progress_bar.setRange(0, 100)
        self.progress_bar.setValue(0)
        self.progress_bar.setVisible(False)
        lay.addWidget(self.progress_bar)

        self.lbl_dl_status = QLabel("", self.card)
        self.lbl_dl_status.setStyleSheet("color: #7dd3fc; font-size: 10.5px;")
        self.lbl_dl_status.setVisible(False)
        lay.addWidget(self.lbl_dl_status)

        # 4. Clean Action Buttons Row (no Buka GitHub button)
        btn_row = QHBoxLayout()
        btn_row.setSpacing(8)

        self.btn_recheck = QPushButton("↻ Cek Ulang", self.card)
        self.btn_recheck.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btn_recheck.clicked.connect(self.start_check)
        btn_row.addWidget(self.btn_recheck)

        btn_row.addStretch()

        self.btn_download = QPushButton("⬇ Download && Install Sekarang", self.card)
        self.btn_download.setObjectName("primaryUpdateBtn")
        self.btn_download.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btn_download.setVisible(False)
        self.btn_download.clicked.connect(self._start_download)
        btn_row.addWidget(self.btn_download)

        self.btn_close = QPushButton("Tutup", self.card)
        self.btn_close.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btn_close.clicked.connect(self._on_close_clicked)
        btn_row.addWidget(self.btn_close)
        lay.addLayout(btn_row)

        if self.update_info is not None:
            self._apply_check_result(self.update_info)
        else:
            self.start_check()

    def start_check(self):
        if self._check_worker and self._check_worker.isRunning():
            return
        self.btn_recheck.setEnabled(False)
        self.btn_download.setVisible(False)
        self.lbl_headline.setStyleSheet("color: #00e5ff; font-size: 13.5px; font-weight: 700;")
        self.lbl_headline.setText("Memeriksa pembaruan terbaru...")
        self.lbl_sub.setText(f"Versi terpasang saat ini: v{APP_VERSION}")
        self.txt_notes.setHtml(_render_markdown_to_html("Menghubungi server pembaruan..."))

        self._check_worker = UpdateCheckWorker(parent=self)
        self._check_worker.check_finished.connect(self._apply_check_result)
        self._check_worker.start()

    def _apply_check_result(self, info: Dict[str, Any]):
        self.update_info = info
        self.btn_recheck.setEnabled(True)
        status = info.get("status", "error")

        if status == "update_available":
            latest = info.get("latest_version", "")
            sz_mb = (int(info.get("asset_size", 0) or 0)) / (1024.0 * 1024.0)
            sz_txt = f" • Ukuran installer: {sz_mb:.1f} MB" if sz_mb > 0.1 else ""
            self.lbl_headline.setStyleSheet("color: #4ade80; font-size: 13.5px; font-weight: 700;")
            self.lbl_headline.setText(f"✦ Versi Baru Tersedia: v{latest}!")
            self.lbl_sub.setText(f"Versi kamu: v{APP_VERSION} → Terbaru: v{latest}{sz_txt}")
            self.txt_notes.setHtml(_render_markdown_to_html(info.get("release_notes", "")))
            if info.get("download_url"):
                self.btn_download.setVisible(True)
                self.btn_download.setEnabled(True)
            else:
                self.btn_download.setVisible(False)
        elif status == "up_to_date":
            self.lbl_headline.setStyleSheet("color: #38f6ff; font-size: 13.5px; font-weight: 700;")
            self.lbl_headline.setText(f"✓ MixTrix Composer v{APP_VERSION} Sudah Terbaru!")
            self.lbl_sub.setText("Kamu sudah menggunakan versi resmi terbaru MixTrix Composer.")
            notes = info.get("release_notes") or "Kamu sudah menggunakan versi terbaru."
            self.txt_notes.setHtml(_render_markdown_to_html(notes))
            self.btn_download.setVisible(False)
        elif status == "offline":
            self.lbl_headline.setStyleSheet("color: #ffab00; font-size: 13.5px; font-weight: 700;")
            self.lbl_headline.setText("Tidak Ada Koneksi Internet")
            self.lbl_sub.setText(f"Versi terpasang saat ini: v{APP_VERSION}")
            self.txt_notes.setHtml(
                _render_markdown_to_html(info.get("error_msg", "Periksa koneksi internet lalu klik Cek Ulang."))
            )
        else:
            self.lbl_headline.setStyleSheet("color: #ffab00; font-size: 13.5px; font-weight: 700;")
            self.lbl_headline.setText("Belum Bisa Mengambil Info Pembaruan")
            self.lbl_sub.setText(f"Versi terpasang saat ini: v{APP_VERSION}")
            self.txt_notes.setHtml(_render_markdown_to_html(info.get("error_msg", "Terjadi kesalahan.")))

    def _start_download(self):
        info = self.update_info or {}
        dl_url = info.get("download_url", "")
        if not dl_url:
            return

        self.btn_download.setEnabled(False)
        self.btn_recheck.setEnabled(False)
        self.btn_close.setText("Batal Unduh")
        self.progress_bar.setVisible(True)
        self.progress_bar.setValue(0)
        self.lbl_dl_status.setVisible(True)
        self.lbl_dl_status.setText("Menghubungkan ke server unduhan...")

        self._dl_worker = UpdateDownloadWorker(
            download_url=dl_url,
            asset_name=info.get("asset_name", "Mixtrix_Composer_Setup.exe"),
            expected_size=int(info.get("asset_size", 0) or 0),
            parent=self,
        )
        self._dl_worker.progress.connect(self._on_download_progress)
        self._dl_worker.finished_download.connect(self._on_download_finished)
        self._dl_worker.start()

    def _on_download_progress(self, downloaded: int, total: int, kbps: float):
        dl_mb = downloaded / (1024.0 * 1024.0)
        spd = f"{kbps / 1024.0:.2f} MB/s" if kbps >= 1024.0 else f"{kbps:.0f} KB/s"
        if total > 0:
            pct = min(100, int((downloaded * 100) / total))
            tot_mb = total / (1024.0 * 1024.0)
            self.progress_bar.setRange(0, 100)
            self.progress_bar.setValue(pct)
            self.lbl_dl_status.setText(f"Mengunduh: {dl_mb:.1f} MB / {tot_mb:.1f} MB ({pct}%) • {spd}")
        else:
            self.progress_bar.setRange(0, 0)
            self.lbl_dl_status.setText(f"Mengunduh: {dl_mb:.1f} MB • {spd}")

    def _on_download_finished(self, success: bool, path_or_err: str):
        self.btn_close.setText("Tutup")
        self.btn_recheck.setEnabled(True)
        if not success:
            self.progress_bar.setVisible(False)
            self.lbl_dl_status.setText(path_or_err)
            self.btn_download.setEnabled(True)
            if "dibatalkan" not in path_or_err.lower():
                QMessageBox.warning(self, "Unduhan Gagal", path_or_err)
            return

        self.progress_bar.setRange(0, 100)
        self.progress_bar.setValue(100)
        self.lbl_dl_status.setText("✓ Unduhan selesai! Menjalankan Setup Installer...")

        ans = QMessageBox.question(
            self,
            "Siap Install Pembaruan",
            "Installer versi terbaru berhasil diunduh!\n\n"
            "MixTrix Composer akan ditutup otomatis agar proses instalasi berjalan mulus "
            "(proyek terakhir tetap aman tersimpan di Autosave).\n\n"
            "Jalankan Setup Installer sekarang?",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
            QMessageBox.StandardButton.Yes,
        )
        if ans == QMessageBox.StandardButton.Yes:
            win = self.parent()
            if win and hasattr(win, "_auto_save"):
                try:
                    win._auto_save(force=True)
                except Exception:
                    pass
            if launch_installer(path_or_err):
                self.accept()
                QApplication.quit()
            else:
                QMessageBox.warning(
                    self,
                    "Gagal Membuka Installer",
                    f"Silakan jalankan file installer secara manual di:\n{path_or_err}",
                )
        else:
            self.lbl_dl_status.setText(f"File tersimpan di: {path_or_err}")
            self.btn_download.setEnabled(True)

    def _on_close_clicked(self):
        if self._dl_worker and self._dl_worker.isRunning():
            self._dl_worker.cancel()
            return
        self.reject()

    def closeEvent(self, event):
        if self._check_worker and self._check_worker.isRunning():
            try:
                self._check_worker.check_finished.disconnect(self._apply_check_result)
            except Exception:
                pass
            self._check_worker.wait(1500)
        super().closeEvent(event)

    def showEvent(self, event):
        super().showEvent(event)
        if self.parent():
            self.setGeometry(self.parent().rect())

    def mousePressEvent(self, event):
        if hasattr(self, "card"):
            geo = self.card.geometry()
            pos = event.position().toPoint()
            if not geo.contains(pos):
                if not (self._dl_worker and self._dl_worker.isRunning()):
                    self.reject()
                return
            if pos.y() - geo.top() <= 54:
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
            self._on_close_clicked()
            return
        super().keyPressEvent(event)


class FirmwareUpdateDialog(QDialog):
    """Frameless Studio Pro Auto-Updater Modal for MixTrix Controller Firmware (.mtfw)."""

    def __init__(self, devices: list, fw_info: Dict[str, Any], parent=None):
        super().__init__(parent)
        self.devices: list = [dict(d) for d in (devices or []) if isinstance(d, dict) and d.get("port")]
        self.fw_info: Dict[str, Any] = dict(fw_info or {})
        self._dl_worker: Optional[FirmwareDownloadWorker] = None
        self._flash_worker = None
        self._retired_workers: list = []
        self._fw_local_path: str = ""
        self._flash_queue: list = []
        self._flash_total: int = 0
        self._flash_done: int = 0
        self._drag_pos: Optional[QPoint] = None

        self.setWindowTitle("Pembaruan Firmware Controller")
        self.setWindowFlags(Qt.WindowType.Dialog | Qt.WindowType.FramelessWindowHint)
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground, True)
        self.setStyleSheet("QDialog { background-color: rgba(5, 7, 11, 0.76); }")

        if parent:
            self.resize(parent.size())
        else:
            self.setFixedSize(620, 480)

        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.setAlignment(Qt.AlignmentFlag.AlignCenter)

        self.card = QFrame(self)
        self.card.setObjectName("updateCard")
        self.card.setFixedSize(570, 445)
        self.card.setStyleSheet("""
            QFrame#updateCard {
                background-color: #0c1017;
                border: 1.5px solid #243656;
                border-radius: 12px;
            }
            QFrame#updateCard QLabel { background: transparent; border: none; }
            QFrame#verBanner {
                background: qlineargradient(x1:0, y1:0, x2:1, y2:0, stop:0 #0d162b, stop:1 #1a1030);
                border: 1px solid #263c63;
                border-radius: 9px;
            }
            QTextEdit#notesBox {
                background-color: #080c14;
                border: 1px solid #1d2b44;
                border-radius: 8px;
                color: #cfe0f5;
                font-family: 'Inter', 'Segoe UI', sans-serif;
                font-size: 11.5px;
                padding: 10px 12px;
            }
            QProgressBar {
                background-color: #0a0f1a;
                border: 1px solid #22324f;
                border-radius: 5px;
                height: 12px;
                text-align: center;
                color: #ffffff;
                font-size: 9.5px;
                font-weight: bold;
            }
            QProgressBar::chunk {
                background: qlineargradient(x1:0, y1:0, x2:1, y2:0, stop:0 #00e5ff, stop:0.55 #7c4dff, stop:1 #e040fb);
                border-radius: 4px;
            }
            QPushButton {
                background-color: #141d30;
                color: #d8e6f8;
                border: 1px solid #283c60;
                border-radius: 7px;
                padding: 7px 14px;
                font-size: 11.5px;
                font-weight: 600;
            }
            QPushButton:hover {
                background-color: #1b2842;
                border-color: #00e5ff;
                color: #ffffff;
            }
            QPushButton#primaryUpdateBtn {
                background: qlineargradient(x1:0, y1:0, x2:1, y2:0, stop:0 #00c4e8, stop:1 #a855f7);
                color: #ffffff;
                border: 1px solid #38bdf8;
                font-weight: 700;
            }
            QPushButton#primaryUpdateBtn:hover {
                background: qlineargradient(x1:0, y1:0, x2:1, y2:0, stop:0 #00e5ff, stop:1 #c084fc);
            }
            QPushButton:disabled {
                background-color: #111622;
                color: #556680;
                border-color: #1b2436;
            }
        """)
        outer.addWidget(self.card)

        lay = QVBoxLayout(self.card)
        lay.setContentsMargins(18, 14, 18, 14)
        lay.setSpacing(10)

        tbar = QHBoxLayout()
        header_path = get_resource_path("assets/icons/header_banner.png")
        if os.path.exists(header_path):
            lbl_b = QLabel(self.card)
            lbl_b.setPixmap(QPixmap(header_path).scaledToHeight(22, Qt.TransformationMode.SmoothTransformation))
            lbl_b.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents, True)
            tbar.addWidget(lbl_b)
        lbl_t = QLabel("— Pembaruan Firmware Controller", self.card)
        lbl_t.setStyleSheet("color: #93a9c4; font-size: 11px; margin-left: 4px;")
        lbl_t.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents, True)
        tbar.addWidget(lbl_t)
        tbar.addStretch()

        self.btn_close_x = VectorButton("close_x", self.card, size=26, tooltip="Tutup (Esc)")
        self.btn_close_x.clicked.connect(self._on_close_clicked)
        tbar.addWidget(self.btn_close_x)
        lay.addLayout(tbar)

        banner = QFrame(self.card)
        banner.setObjectName("verBanner")
        b_lay = QVBoxLayout(banner)
        b_lay.setContentsMargins(14, 10, 14, 10)
        b_lay.setSpacing(4)

        latest = str(self.fw_info.get("latest_version") or "").lstrip("vV")
        self.lbl_headline = QLabel(f"Pembaruan Firmware Tersedia: v{latest}!", banner)
        self.lbl_headline.setStyleSheet("color: #4ade80; font-size: 13.5px; font-weight: 700;")
        b_lay.addWidget(self.lbl_headline)

        unit_summaries = []
        assets_list = self.fw_info.get("assets") or []
        for d in self.devices[:4]:
            name = str(d.get("ssid") or d.get("port") or "MixTrix Unit").strip()
            cur_v = str(d.get("fw_version") or "FW Lama")
            var_lbl = resolve_controller_device_type(d) or "UNKNOWN"
            nice_var = (
                "MixTrix Remote" if var_lbl == "REMOTE" else (
                    "Umbrella V1" if var_lbl == "PAYUNG_V1" else (
                        "Umbrella" if var_lbl == "PAYUNG" else var_lbl
                    )
                )
            )
            matched_a = self._resolve_asset_for_device(d) if hasattr(self, "_resolve_asset_for_device") else None
            a_tag = f" → {matched_a.get('name')}" if matched_a and matched_a.get("name") else ""
            unit_summaries.append(f"{name} [{nice_var}] ({cur_v}){a_tag}")
        if len(self.devices) > 4:
            unit_summaries.append(f"+{len(self.devices) - 4} unit lain")
        sz_kb = (int(self.fw_info.get("asset_size", 0) or 0)) / 1024.0
        sz_txt = f" • Ukuran: {sz_kb / 1024.0:.2f} MB" if sz_kb >= 1024.0 else (f" • Ukuran: {sz_kb:.0f} KB" if sz_kb > 10 else "")
        sub_txt = f"{', '.join(unit_summaries) or 'MixTrix Controller'} → v{latest}{sz_txt}"
        self.lbl_sub = QLabel(sub_txt, banner)
        self.lbl_sub.setStyleSheet("color: #9cb4d2; font-size: 10.5px;")
        self.lbl_sub.setWordWrap(True)
        b_lay.addWidget(self.lbl_sub)
        lay.addWidget(banner)

        lbl_notes_hdr = QLabel("Catatan Pembaruan Firmware (Changelog):", self.card)
        lbl_notes_hdr.setStyleSheet("color: #a9bed8; font-size: 11px; font-weight: 600;")
        lay.addWidget(lbl_notes_hdr)

        self.txt_notes = QTextEdit(self.card)
        self.txt_notes.setObjectName("notesBox")
        self.txt_notes.setReadOnly(True)
        self.txt_notes.setHtml(_render_markdown_to_html(self.fw_info.get("release_notes", "")))
        lay.addWidget(self.txt_notes, 1)

        self.progress_bar = QProgressBar(self.card)
        self.progress_bar.setRange(0, 100)
        self.progress_bar.setValue(0)
        self.progress_bar.setVisible(False)
        lay.addWidget(self.progress_bar)

        self.lbl_dl_status = QLabel("", self.card)
        self.lbl_dl_status.setStyleSheet("color: #7dd3fc; font-size: 10.5px;")
        self.lbl_dl_status.setVisible(False)
        lay.addWidget(self.lbl_dl_status)

        btn_row = QHBoxLayout()
        btn_row.setSpacing(8)
        btn_row.addStretch()

        self.btn_download = QPushButton("Update Firmware Sekarang", self.card)
        self.btn_download.setObjectName("primaryUpdateBtn")
        self.btn_download.setIcon(make_ui_icon("bolt", 13, "#ffffff"))
        self.btn_download.setIconSize(QSize(13, 13))
        self.btn_download.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btn_download.setEnabled(bool(self.fw_info.get("download_url") and self.devices))
        self.btn_download.clicked.connect(self._start_firmware_update)
        btn_row.addWidget(self.btn_download)

        self.btn_close = QPushButton("Nanti Saja", self.card)
        self.btn_close.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btn_close.clicked.connect(self._on_close_clicked)
        btn_row.addWidget(self.btn_close)
        lay.addLayout(btn_row)

    def _is_busy(self) -> bool:
        return bool(
            (self._dl_worker and self._dl_worker.isRunning())
            or (self._flash_worker and self._flash_worker.isRunning())
        )

    def _resolve_asset_for_device(self, dev: dict) -> Optional[dict]:
        canonical = resolve_controller_device_type(dev)
        if not canonical or canonical == "UNKNOWN":
            return None
        assets = self.fw_info.get("assets") or []
        if assets:
            return pick_firmware_asset_for_device(assets, port_info=dev)
        dl_url = str(self.fw_info.get("download_url") or "")
        fallback_name = str(self.fw_info.get("asset_name") or "Mixtrix_Firmware.mtfw")
        if not dl_url or classify_firmware_asset_variant(fallback_name) != canonical:
            return None
        return {
            "browser_download_url": dl_url,
            "name": fallback_name,
            "size": int(self.fw_info.get("asset_size", 0) or 0),
        }

    def _start_firmware_update(self):
        if not self.devices or self._is_busy():
            return
        self.btn_download.setEnabled(False)
        self.btn_close.setEnabled(False)
        self.btn_close_x.setEnabled(False)
        self.progress_bar.setVisible(True)
        self.lbl_dl_status.setVisible(True)
        if not hasattr(self, "_fw_local_paths"):
            self._fw_local_paths = {}

        pw = self.parent()
        if pw is not None:
            if hasattr(pw, "live_mirror") and pw.live_mirror.is_enabled():
                pw.live_mirror.set_enabled(False)
            try:
                from ..core.serial_uploader import ControllerLiveSync
                ControllerLiveSync.instance().set_enabled(False)
            except Exception:
                pass

        self._flash_queue = list(self.devices)
        self._flash_total = max(1, len(self._flash_queue))
        self._flash_done = 0
        self._active_flash_dev = None
        self._active_dl_asset_name = ""
        self._flash_next_device()

    def _on_dl_progress(self, pct: int, status: str):
        scaled = int(round((max(0, min(100, pct)) / 100.0) * 35.0))
        self.progress_bar.setValue(scaled)
        self.lbl_dl_status.setText(status)

    def _on_dl_finished(self, success: bool, path_or_err: str):
        if self._dl_worker is not None:
            self._dl_worker.wait(1000)
            self._retired_workers.append(self._dl_worker)
            self._dl_worker = None
        if not success:
            self.btn_download.setEnabled(True)
            self.btn_close.setEnabled(True)
            self.btn_close_x.setEnabled(True)
            self.progress_bar.setVisible(False)
            self.lbl_dl_status.setText(path_or_err)
            QMessageBox.warning(self, "Unduhan Firmware Gagal", path_or_err)
            return

        self._fw_local_path = path_or_err
        if self._active_dl_asset_name:
            self._fw_local_paths[self._active_dl_asset_name] = path_or_err
        dev = self._active_flash_dev
        if dev is None:
            self._flash_next_device()
            return
        self._start_flash_for_device(dev, path_or_err)

    def _flash_next_device(self):
        if not self._flash_queue:
            self.progress_bar.setValue(100)
            self.lbl_headline.setText("Pembaruan Firmware Selesai!")
            self.lbl_dl_status.setText("Seluruh controller selesai di-update & sedang restart...")
            self.btn_close.setText("Selesai")
            self.btn_close.setEnabled(True)
            self.btn_close_x.setEnabled(True)
            pw = self.parent()
            if pw is not None and hasattr(pw, "_poll_usb_devices"):
                QTimer.singleShot(2500, lambda: pw._poll_usb_devices(force_telemetry=True))
            return

        dev = self._flash_queue.pop(0)
        self._active_flash_dev = dev
        ssid = str(dev.get("ssid") or dev.get("port") or "Controller")
        asset = self._resolve_asset_for_device(dev)
        if not asset:
            var_txt = resolve_controller_device_type(dev) or "UNKNOWN"
            QMessageBox.warning(
                self,
                f"Firmware {ssid} Tidak Ditemukan",
                f"Paket firmware khusus untuk {ssid} ({var_txt}) tidak tersedia di rilis online.\n"
                f"Perangkat ini dilewati agar tidak salah flash.",
            )
            self._flash_done += 1
            self._flash_next_device()
            return

        asset_name = str(asset.get("name") or "Mixtrix_Firmware.mtfw")
        cached = self._fw_local_paths.get(asset_name)
        if cached and os.path.exists(cached) and os.path.getsize(cached) >= 16384:
            self._start_flash_for_device(dev, cached)
            return

        self._active_dl_asset_name = asset_name
        self.progress_bar.setValue(2)
        self.lbl_dl_status.setText(f"[{ssid}] Mengunduh {asset_name}...")
        self._dl_worker = FirmwareDownloadWorker(
            download_url=str(asset.get("browser_download_url") or ""),
            asset_name=asset_name,
            expected_size=int(asset.get("size", 0) or 0),
            parent=self,
        )
        self._dl_worker.progress.connect(self._on_dl_progress)
        self._dl_worker.finished_download.connect(self._on_dl_finished)
        self._dl_worker.start()

    def _start_flash_for_device(self, dev: dict, fw_path: str):
        port_name = str(dev.get("port"))
        ssid = str(dev.get("ssid") or port_name)
        from ..core.serial_uploader import FirmwareUpgradeWorker
        self._flash_worker = FirmwareUpgradeWorker(port_name, fw_path, baudrate=2000000, parent=self)
        self._flash_worker.progress.connect(lambda p, msg, s=ssid: self._on_flash_progress(p, msg, s))
        self._flash_worker.upgrade_finished.connect(lambda ok, msg, s=ssid: self._on_flash_finished(ok, msg, s))
        self._flash_worker.start()

    def _on_flash_progress(self, pct: int, msg: str, ssid: str):
        unit_span = 65.0 / float(self._flash_total)
        overall = 35.0 + (self._flash_done * unit_span) + ((max(0, min(100, pct)) / 100.0) * unit_span)
        self.progress_bar.setValue(min(99, int(round(overall))))
        self.lbl_dl_status.setText(f"[{ssid}] {msg} — Jangan cabut USB")

    def _on_flash_finished(self, ok: bool, msg: str, ssid: str):
        if self._flash_worker is not None:
            self._flash_worker.wait(1000)
            self._retired_workers.append(self._flash_worker)
            self._flash_worker = None
        if not ok:
            self.btn_download.setEnabled(True)
            self.btn_close.setEnabled(True)
            self.btn_close_x.setEnabled(True)
            self.lbl_dl_status.setText(f"[{ssid}] Gagal: {msg}")
            QMessageBox.warning(self, f"Update Firmware {ssid} Gagal", msg)
            return
        self._flash_done += 1
        self._flash_next_device()

    def _on_close_clicked(self):
        if self._is_busy():
            return
        self.reject()

    def reject(self):
        if self._is_busy():
            return
        for rw in self._retired_workers:
            if rw.isRunning():
                rw.wait(1000)
        self._retired_workers.clear()
        super().reject()

    def showEvent(self, event):
        super().showEvent(event)
        if self.parent():
            self.setGeometry(self.parent().rect())

    def mousePressEvent(self, event):
        if hasattr(self, "card"):
            geo = self.card.geometry()
            pos = event.position().toPoint()
            if not geo.contains(pos):
                self._on_close_clicked()
                return
            if pos.y() - geo.top() <= 54:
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
            self._on_close_clicked()
            return
        super().keyPressEvent(event)
