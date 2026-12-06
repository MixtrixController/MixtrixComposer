"""
Modal Dialog 'Upload' (Direct USB to Controller Bank):
- Left Area (2 Columns):
  1. 'Select track:' (Timeline tracks, white highlight when active)
  2. 'Select devices:' with checkbox 'Active: [x]'
- Right Area:
  - 'Select bank:' targets matching Trisuka Controller firmware structure:
    * Bank 1 (/animasi/bank1 - Pink) -> 'bank1'
    * Bank 2 (/animasi/bank2 - Biru) -> 'bank2'
    * Bank 3 (/animasi/bank3 - Hijau) -> 'bank3'
    * Bank 4 (/animasi/bank4 - Orange) -> 'bank4'
    * Memory Utama (Root / Klik 1x) -> 'sd'
    * Folder /animasi (Klik 3x) -> 'animasi'
  - Live Status Indicator: 'No device connected' or 'Connected (SSID / COMx)'
  - 'Upload to Bank' button
- Direct RAM streaming protocol (TRZK_UP:<target>|<file>|<len>, READY, 4096-byte chunk, OK, DONE)
"""

import os
import re
import time
import threading
import cv2
import numpy as np
from typing import List, Optional, Dict, Tuple
from PySide6.QtWidgets import (
    QDialog, QVBoxLayout, QHBoxLayout, QLabel, QPushButton, QListWidget,
    QListWidgetItem, QCheckBox, QProgressBar, QFrame, QMessageBox, QComboBox,
    QSplitter, QFileDialog, QStackedWidget, QTableWidget, QTableWidgetItem,
    QHeaderView, QAbstractItemView, QWidget, QInputDialog
)
from PySide6.QtGui import QFont, QColor, QPixmap
from PySide6.QtCore import Qt, QThread, Signal, QSize, QTimer, QSettings
from ..core.project import TrisukaProject, TrackModel
from ..core.device_config import DeviceType, UmbrellaDeviceConfig, UmbrellaV1DeviceConfig, LeviwandDeviceConfig, CostumeDeviceConfig
from ..core.frame_processor import FrameProcessor
from ..core.serial_uploader import (
    SerialDeviceScanner, UploadWorker, ControllerLiveSync,
    set_device_ssid, blink_identify_device, set_device_bank_led_hidden
)
from ..core.updater import is_registered_mixtrix_device, is_remote_controller_device
from ..core.path_utils import get_resource_path
from .vector_icons import VectorButton, make_ui_icon


_RAM_RENDER_SERIAL_LOCK = threading.Lock()

_KNOWN_MEDIA_EXTS = {
    ".mp4", ".mov", ".avi", ".mkv", ".webm", ".gif",
    ".png", ".jpg", ".jpeg", ".webp", ".bmp", ".bin",
}


def _clean_filename_token(raw: str, max_len: int) -> str:
    txt = str(raw or "").strip()
    if not txt:
        return ""
    txt = txt.replace("[CANVAS]", "").strip()
    if txt.lower().startswith("proc://"):
        txt = txt[7:]
    root, ext = os.path.splitext(txt)
    if ext.lower() in _KNOWN_MEDIA_EXTS and root:
        txt = root
    txt = re.sub(r"[^A-Za-z0-9_-]+", "_", txt)
    txt = re.sub(r"_+", "_", txt).strip("._-")
    if "system" in txt.lower() or "trash" in txt.lower():
        txt = re.sub(r"(?i)system|trash", "clip", txt)
    return txt[:max_len].strip("._-")


def build_bank_bin_filename(track: TrackModel, start_t: float, end_t: float, fallback_code: str = "bank1") -> str:
    """
    Builds exact descriptive '<NamaMateriDevice>.bin' <= 32 chars (fits SyncPacket.filename[36] & FAT32)
    without truncating device numbers like 'Umbrella 2' -> 'Umbrella_2.bin'.
    """
    dev_tok = _clean_filename_token(getattr(track, "name", "") if track else "", 28)
    stem = dev_tok.strip("._-")
    if not stem or stem[0] in "._~":
        stem = _clean_filename_token(fallback_code, 20) or "bank1"
    return f"{stem}.bin"


class RenderAndUploadWorker(QThread):
    progress = Signal(int, int, float, float, str) # curr_bytes, total_bytes, pct, kbps, status
    finished = Signal(bool, str) # success, message

    def __init__(self, track: TrackModel, start_t: float, end_t: float, fps: int, target_code: str, port_name: Optional[str], mode_idx: int, simulate: bool = False, global_brightness: float = 1.0, master_fx_clips: Optional[list] = None):
        super().__init__()
        self.track = track
        self.start_t = start_t
        self.end_t = end_t
        self.fps = fps
        self.target_code = target_code
        self.port_name = port_name
        self.mode_idx = mode_idx
        self.simulate = simulate
        self.global_brightness = global_brightness
        self.master_fx_clips = list(master_fx_clips or [])
        self.is_aborted = False
        self.active_upload_worker: Optional[UploadWorker] = None
        self.uploaded_filename: str = ""

    def _render_ram_bytes_locked(self) -> Optional[bytes]:
        num_frames = max(1, int(round((self.end_t - self.start_t) * self.fps)))
        full_data_buffer = bytearray()
        t0 = time.time()

        # Precompute empty blackout frame bytes once, cache static & discrete video clip frames
        static_clip_cache: Dict[str, bytes] = {}
        clip_frame_cache: Dict[Tuple[str, int], bytes] = {}
        empty_frame_bytes: Optional[bytes] = None
        mode_str = "both" if self.mode_idx == 0 else ("orbit" if self.mode_idx == 1 else "spin")

        for frame_idx in range(num_frames):
            if self.is_aborted:
                return None

            frame_time = self.start_t + (frame_idx / float(self.fps))

            # Fast check for active clips and Master FX at frame_time
            active_clips = [c for c in self.track.clips if c.start_time <= frame_time <= c.end_time]
            active_mfx = [fx for fx in self.master_fx_clips if fx.start_time <= frame_time <= fx.end_time]
            has_master_fx = bool(active_mfx)
            if not active_clips:
                if not has_master_fx:
                    if empty_frame_bytes is None:
                        black_img = np.zeros((60, 120, 3), dtype=np.uint8)
                        if self.track.device_type == DeviceType.UMBRELLA:
                            empty_frame_bytes, _ = FrameProcessor.sample_umbrella_frame(
                                black_img, gamma_val=2.2, brightness=0.0, return_colors=False
                            )
                        elif self.track.device_type == DeviceType.UMBRELLA_V1:
                            empty_frame_bytes, _ = FrameProcessor.sample_umbrella_v1_frame(
                                black_img, gamma_val=2.2, brightness=0.0, return_colors=False
                            )
                        elif self.track.device_type == DeviceType.COSTUME:
                            empty_frame_bytes, _ = FrameProcessor.sample_costume_frame(
                                black_img, gamma_val=2.2, brightness=0.0, return_colors=False
                            )
                        else:
                            pov_data = FrameProcessor.extract_leviwand_pov_buffers(
                                black_img, gamma_val=2.2, brightness=0.0, mode=mode_str, return_bytes=True
                            )
                            empty_frame_bytes = pov_data['hybrid_bytes'] if self.mode_idx == 0 else (
                                pov_data['orbit_bytes'] if self.mode_idx == 1 else pov_data['spin_bytes']
                            )
                    full_data_buffer.extend(empty_frame_bytes)
                else:
                    black_img = np.zeros((60, 120, 3), dtype=np.uint8)
                    fx_img = FrameProcessor.apply_master_fx(black_img, active_mfx, frame_time)
                    if fx_img is None:
                        fx_img = black_img
                    if self.track.device_type == DeviceType.UMBRELLA:
                        raw_bytes, _ = FrameProcessor.sample_umbrella_frame(
                            fx_img, gamma_val=2.2, brightness=self.global_brightness, return_colors=False
                        )
                    elif self.track.device_type == DeviceType.UMBRELLA_V1:
                        raw_bytes, _ = FrameProcessor.sample_umbrella_v1_frame(
                            fx_img, gamma_val=2.2, brightness=self.global_brightness, return_colors=False
                        )
                    elif self.track.device_type == DeviceType.COSTUME:
                        raw_bytes, _ = FrameProcessor.sample_costume_frame(
                            fx_img, gamma_val=2.2, brightness=self.global_brightness, return_colors=False
                        )
                    else:
                        pov_data = FrameProcessor.extract_leviwand_pov_buffers(
                            fx_img, gamma_val=2.2, brightness=self.global_brightness, mode=mode_str, return_bytes=True
                        )
                        raw_bytes = pov_data['hybrid_bytes'] if self.mode_idx == 0 else (
                            pov_data['orbit_bytes'] if self.mode_idx == 1 else pov_data['spin_bytes']
                        )
                    full_data_buffer.extend(raw_bytes)
            else:
                # Check if single static or discrete video/animation clip
                single_clip = active_clips[0] if len(active_clips) == 1 else None
                is_static = False
                v_cache_key = None
                if single_clip is not None:
                    c_meta = getattr(single_clip, "canvas_meta", None)
                    has_canvas_motion = bool(
                        isinstance(c_meta, dict)
                        and (
                            bool(c_meta.get("media_keyframes"))
                            or bool(c_meta.get("pulse_enabled", False))
                            or str(c_meta.get("wow_preset", "") or "").lower() == "beat_pulse"
                        )
                    )
                    is_dyn_canvas = bool(
                        has_canvas_motion
                        or (
                            isinstance(c_meta, dict)
                            and (c_meta.get("layout_mode") == "stage_blocking" or c_meta.get("live_blocking_sync", False))
                            and getattr(getattr(self.track, "project", None), "blocking_formations", None)
                        )
                    )
                    has_time_fx = (
                        bool(getattr(single_clip, "strobe_enabled", False))
                        or bool(getattr(single_clip, "audio_reactive", False))
                        or bool(getattr(single_clip, "auto_fade_enabled", False))
                        or has_master_fx
                        or is_dyn_canvas
                    )
                    if single_clip.asset_type == "image":
                        img_eff = getattr(single_clip, "image_anim_effect", "none") or "none"
                        if img_eff == "none" and not has_time_fx:
                            is_static = True
                    elif single_clip.asset_type == "procedural":
                        path_l = (single_clip.asset_path or "").lower()
                        if ("solid" in path_l or "gradient" in path_l) and not has_time_fx:
                            is_static = True
                    elif single_clip.asset_type in ("video", "animation") and single_clip.asset_path and not has_time_fx:
                        spd = max(0.05, float(getattr(single_clip, "speed", 1.0)))
                        is_rev = bool(getattr(single_clip, "reverse", False))
                        rel_t = max(0.0, float(getattr(single_clip, "duration", 1.0)) - max(0.0, frame_time - single_clip.start_time)) if is_rev else max(0.0, frame_time - single_clip.start_time)
                        eff_t = max(0.0, float(getattr(single_clip, "offset_time", 0.0))) + rel_t * spd
                        meta = FrameProcessor._video_meta.get(single_clip.asset_path)
                        is_gif = single_clip.asset_path.lower().endswith(".gif")
                        default_fps = 20.0 if is_gif else 25.0
                        src_fps = (meta.get("fps") or default_fps) if meta else default_fps
                        total_f = meta.get("frames", 0) if meta else 0
                        v_frame_idx = int(eff_t * src_fps)
                        if total_f > 0:
                            if single_clip.asset_type == "video" and not is_gif:
                                v_frame_idx = max(0, min(int(total_f) - 1, v_frame_idx))
                            else:
                                v_frame_idx %= int(total_f)
                        v_cache_key = (single_clip.id, v_frame_idx, round(spd, 2), is_rev)

                if is_static and single_clip.id in static_clip_cache:
                    raw_bytes = static_clip_cache[single_clip.id]
                elif v_cache_key is not None and v_cache_key in clip_frame_cache:
                    raw_bytes = clip_frame_cache[v_cache_key]
                else:
                    img_rgb = FrameProcessor.sample_track_visual(self.track, frame_time)
                    if active_mfx:
                        img_rgb = FrameProcessor.apply_master_fx(img_rgb, active_mfx, frame_time)
                    gamma_val = single_clip.gamma if single_clip else active_clips[0].gamma
                    brightness_val = ((single_clip.brightness if single_clip else active_clips[0].brightness) * self.global_brightness)

                    if img_rgb is None:
                        img_rgb = np.zeros((60, 120, 3), dtype=np.uint8)

                    if self.track.device_type == DeviceType.UMBRELLA:
                        clip_ref = single_clip or (active_clips[0] if active_clips else None)
                        pres_sq_u = bool(clip_ref and getattr(clip_ref, "asset_type", "") in ("video", "image"))
                        raw_bytes, _ = FrameProcessor.sample_umbrella_frame(
                            img_rgb, gamma_val=gamma_val, brightness=brightness_val, return_colors=False,
                            preserve_square_aspect=pres_sq_u,
                        )
                    elif self.track.device_type == DeviceType.UMBRELLA_V1:
                        clip_ref = single_clip or (active_clips[0] if active_clips else None)
                        pres_sq_u = bool(clip_ref and getattr(clip_ref, "asset_type", "") in ("video", "image"))
                        raw_bytes, _ = FrameProcessor.sample_umbrella_v1_frame(
                            img_rgb, gamma_val=gamma_val, brightness=brightness_val, return_colors=False,
                            preserve_square_aspect=pres_sq_u,
                        )
                    elif self.track.device_type == DeviceType.COSTUME:
                        raw_bytes, _ = FrameProcessor.sample_costume_frame(
                            img_rgb, gamma_val=gamma_val, brightness=brightness_val, return_colors=False
                        )
                    else:
                        pov_data = FrameProcessor.extract_leviwand_pov_buffers(
                            img_rgb, gamma_val=gamma_val, brightness=brightness_val, mode=mode_str, return_bytes=True
                        )
                        if self.mode_idx == 0:
                            raw_bytes = pov_data['hybrid_bytes']
                        elif self.mode_idx == 1:
                            raw_bytes = pov_data['orbit_bytes']
                        else:
                            raw_bytes = pov_data['spin_bytes']

                    if is_static and single_clip is not None:
                        static_clip_cache[single_clip.id] = raw_bytes
                    elif v_cache_key is not None:
                        if len(clip_frame_cache) >= 512:
                            clip_frame_cache.clear()
                        clip_frame_cache[v_cache_key] = raw_bytes

                full_data_buffer.extend(raw_bytes)

            if frame_idx % 25 == 0 or frame_idx == num_frames - 1:
                render_pct = ((frame_idx + 1) / float(num_frames)) * 50.0 # 0..50%
                elapsed = max(0.001, time.time() - t0)
                fps_rate = (frame_idx + 1) / elapsed
                render_kbps = (len(full_data_buffer) / 1024.0) / elapsed
                self.progress.emit(
                    len(full_data_buffer),
                    len(full_data_buffer),
                    render_pct,
                    render_kbps,
                    f"Merender frame {frame_idx + 1}/{num_frames} di RAM ({fps_rate:.0f} FPS)"
                )

        return bytes(full_data_buffer)

    def run(self):
        try:
            SerialDeviceScanner.mark_port_uploading(self.port_name, True)

            # Serialize OpenCV/FrameProcessor decode pass across parallel batch workers (0 USB bottleneck)
            with _RAM_RENDER_SERIAL_LOCK:
                data_bytes = self._render_ram_bytes_locked()

            if self.is_aborted or data_bytes is None:
                self.finished.emit(False, "Render dibatalkan.")
                return

            # 1 bank = 1 file aktif: gunakan nama <device>_<materi>.bin (<= 20 karakter agar aman di SyncPacket)
            clip_filename = build_bank_bin_filename(self.track, self.start_t, self.end_t, self.target_code)
            self.uploaded_filename = clip_filename

            # Stage 2: High-speed streaming to hardware
            def _sub_prog(curr, tot, pct, kbps, st):
                total_pct = 50.0 + (pct * 0.5)
                self.progress.emit(curr, tot, total_pct, kbps, st)

            if self.track.device_type == DeviceType.UMBRELLA:
                f_bytes = UmbrellaDeviceConfig.BYTES_PER_FRAME
            elif self.track.device_type == DeviceType.UMBRELLA_V1:
                f_bytes = UmbrellaV1DeviceConfig.BYTES_PER_FRAME
            elif self.track.device_type == DeviceType.COSTUME:
                f_bytes = CostumeDeviceConfig.BYTES_PER_FRAME
            else:
                f_bytes = (41760 if self.mode_idx == 0 else 20880)
            worker = UploadWorker(
                port_name=self.port_name,
                target_code=self.target_code,
                clip_filename=clip_filename,
                data_bytes=data_bytes,
                baud_rate=2000000,
                simulate=self.simulate,
                frame_bytes=f_bytes
            )
            self.active_upload_worker = worker
            if self.is_aborted:
                worker.cancel()
                self.finished.emit(False, "Render dibatalkan.")
                return

            worker.progress.connect(_sub_prog)
            box = []
            worker.finished.connect(lambda ok, msg: box.append((ok, msg)))
            worker.run()

            if box and box[0][0]:
                self.finished.emit(True, f"Render dan transfer '{clip_filename}' ({len(data_bytes)} bytes) ke {self.target_code} berhasil!")
            else:
                err_msg = box[0][1] if box else "Gagal transfer binary ke controller."
                self.finished.emit(False, err_msg)
        except Exception as e:
            self.finished.emit(False, f"Render error: {str(e)}")
        finally:
            self.active_upload_worker = None
            SerialDeviceScanner.mark_port_uploading(self.port_name, False)

class UploadDialog(QDialog):
    BANK_TARGETS = [
        {"code": "bank1", "label": "Bank 1 (Pink)", "badge_color": "#ff66cc", "bank_idx": 0},
        {"code": "bank2", "label": "Bank 2 (Biru)", "badge_color": "#00e5ff", "bank_idx": 1},
        {"code": "bank3", "label": "Bank 3 (Hijau)", "badge_color": "#00e676", "bank_idx": 2},
        {"code": "bank4", "label": "Bank 4 (Orange)", "badge_color": "#ff9900", "bank_idx": 3},
    ]

    def __init__(self, project: TrisukaProject, parent=None):
        super().__init__(parent)
        self.project = project
        for _t in getattr(self.project, "tracks", []):
            _t.project = self.project
        self.setWindowTitle("Render ke Controller Bank")
        self.setWindowFlags(Qt.WindowType.Dialog | Qt.WindowType.FramelessWindowHint)

        if parent:
            self.resize(parent.size())
            self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground, True)
            self.setStyleSheet("QDialog { background-color: rgba(5, 7, 11, 0.75); }")
        else:
            self.setFixedSize(880, 540)
            self.setStyleSheet("QDialog { background-color: #0c1017; }")

        self.selected_track: Optional[TrackModel] = None
        self.selected_port: Optional[str] = None
        self.selected_target_code: str = "bank1"
        self.selected_device_info: Optional[Dict[str, any]] = None
        self.render_worker: Optional[RenderAndUploadWorker] = None
        self._drag_pos = None
        self._scanned_ports: List[Dict[str, any]] = []
        self._routing_rows: List[Dict[str, any]] = []
        self._batch_usb_workers: Dict[int, RenderAndUploadWorker] = {}
        self._retired_batch_workers: List[RenderAndUploadWorker] = []
        self._batch_usb_simulate: bool = False
        self._user_picked_mode: bool = False
        self._preflight_cache: Dict[tuple, dict] = {}

        dialog_layout = QVBoxLayout(self)
        dialog_layout.setContentsMargins(0, 0, 0, 0)
        dialog_layout.setAlignment(Qt.AlignmentFlag.AlignCenter)

        # Main Content Card (980x645 for unified Multi-Controller Batch Routing & Single Controller view)
        self.card = QFrame(self)
        self.card.setObjectName("uploadCard")
        self.card.setFixedSize(980, 645)
        self.card.setStyleSheet("""
            QFrame#uploadCard {
                background-color: #0c1017;
                border: 2px solid #1f2637;
                border-radius: 12px;
            }
        """)
        dialog_layout.addWidget(self.card)

        main_layout = QVBoxLayout(self.card)
        main_layout.setContentsMargins(14, 12, 14, 12)
        main_layout.setSpacing(8)

        # 1. Header Bar with Mode Switcher + Close 'X'
        header_bar = QHBoxLayout()
        header_bar.setContentsMargins(4, 0, 4, 0)
        
        header_path = get_resource_path("assets/icons/header_banner.png")
        if os.path.exists(header_path):
            lbl_banner = QLabel(self.card)
            pix = QPixmap(header_path)
            lbl_banner.setPixmap(pix.scaledToHeight(26, Qt.TransformationMode.SmoothTransformation))
            lbl_banner.setStyleSheet("background: transparent; background-color: transparent; border: none; margin-right: 6px;")
            lbl_banner.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents, True)
            header_bar.addWidget(lbl_banner)
        else:
            lbl_title = QLabel("Upload", self.card)
            lbl_title.setStyleSheet("background: transparent; background-color: transparent; border: none; color: #ffffff; font-weight: bold; font-size: 15px;")
            lbl_title.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents, True)
            header_bar.addWidget(lbl_title)

        lbl_sub = QLabel("— Direct USB High-Speed Transfer", self.card)
        lbl_sub.setStyleSheet("background: transparent; background-color: transparent; border: none; color: #888888; font-size: 11px; margin-left: 6px;")
        lbl_sub.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents, True)
        header_bar.addWidget(lbl_sub)

        header_bar.addStretch()

        mode_pill = QFrame(self.card)
        mode_pill.setStyleSheet("QFrame { background-color: #080d18; border: 1px solid #1f2c46; border-radius: 7px; }")
        mp_lay = QHBoxLayout(mode_pill)
        mp_lay.setContentsMargins(3, 3, 3, 3)
        mp_lay.setSpacing(4)

        self.btn_tab_batch = QPushButton("Batch USB Routing", mode_pill)
        self.btn_tab_batch.setIcon(make_ui_icon("bolt", 12, "#00e5ff"))
        self.btn_tab_batch.setIconSize(QSize(12, 12))
        self.btn_tab_batch.setCheckable(True)
        self.btn_tab_batch.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btn_tab_batch.setStyleSheet("""
            QPushButton { background: transparent; color: #94a3b8; border: none; border-radius: 5px; padding: 4px 10px; font-size: 10.5px; font-weight: 700; }
            QPushButton:checked { background: qlineargradient(x1:0,y1:0,x2:1,y2:0, stop:0 #06b6d4, stop:1 #7c3aed); color: #ffffff; }
        """)
        self.btn_tab_batch.clicked.connect(lambda: self._set_dialog_mode("batch", user_initiated=True))
        mp_lay.addWidget(self.btn_tab_batch)

        self.btn_tab_single = QPushButton("Single Controller", mode_pill)
        self.btn_tab_single.setIcon(make_ui_icon("memory", 12, "#cbd5e1"))
        self.btn_tab_single.setIconSize(QSize(12, 12))
        self.btn_tab_single.setCheckable(True)
        self.btn_tab_single.setChecked(True)
        self.btn_tab_single.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btn_tab_single.setStyleSheet("""
            QPushButton { background: transparent; color: #94a3b8; border: none; border-radius: 5px; padding: 4px 10px; font-size: 10.5px; font-weight: 700; }
            QPushButton:checked { background-color: #1c2944; color: #00e5ff; border: 1px solid #38bdf8; }
        """)
        self.btn_tab_single.clicked.connect(lambda: self._set_dialog_mode("single", user_initiated=True))
        mp_lay.addWidget(self.btn_tab_single)
        header_bar.addWidget(mode_pill)

        btn_close = VectorButton("close_x", self.card, size=30, tooltip="Tutup Dialog (Esc)")
        btn_close.clicked.connect(self.reject)
        header_bar.addWidget(btn_close)
        main_layout.addLayout(header_bar)

        self.view_stack = QStackedWidget(self.card)

        # 2. VIEW 0 (Single Controller): Main Content Splitters (Resizable Columns & Mini Tabs)
        self.main_splitter = QSplitter(Qt.Orientation.Horizontal, self.card)
        self.main_splitter.setStyleSheet("""
            QSplitter::handle:horizontal {
                background-color: #1f2637;
                width: 6px;
                margin: 4px 1px;
                border-radius: 3px;
            }
            QSplitter::handle:horizontal:hover {
                background-color: #00e5ff;
            }
        """)

        # --- LEFT SPLITTER (Column 1: Track, Column 2: Device) ---
        self.left_splitter = QSplitter(Qt.Orientation.Horizontal, self.main_splitter)
        self.left_splitter.setStyleSheet("""
            QSplitter::handle:horizontal {
                background-color: #1f2637;
                width: 6px;
                margin: 4px 1px;
                border-radius: 3px;
            }
            QSplitter::handle:horizontal:hover {
                background-color: #00e5ff;
            }
        """)

        # Column 1 Frame: Select Track
        col1_frame = QFrame(self.left_splitter)
        col1_frame.setObjectName("uploadColCard")
        col1_frame.setStyleSheet("""
            QFrame#uploadColCard {
                background-color: #111622;
                border: 1px solid #22304a;
                border-radius: 8px;
            }
            QFrame#uploadColCard QLabel {
                background: transparent;
                border: none;
                padding: 0px;
            }
        """)
        col1_layout = QVBoxLayout(col1_frame)
        col1_layout.setContentsMargins(12, 10, 12, 10)
        col1_layout.setSpacing(8)

        lbl_track_header = QLabel("Track Timeline:", self)
        lbl_track_header.setStyleSheet("color: #d6e4f5; font-weight: bold; font-size: 11px;")
        col1_layout.addWidget(lbl_track_header)

        self.list_tracks = QListWidget(self)
        self.list_tracks.setMinimumWidth(240)
        self.list_tracks.setTextElideMode(Qt.TextElideMode.ElideNone)
        self.list_tracks.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAsNeeded)
        self.list_tracks.setStyleSheet("""
            QListWidget {
                background-color: #0a0e16;
                border: 1px solid #1f2b40;
                border-radius: 6px;
                color: #ffffff;
                font-weight: 500;
                font-size: 11px;
                padding: 4px;
            }
            QListWidget::item {
                padding: 8px 10px;
                border-radius: 5px;
                margin-bottom: 2px;
            }
            QListWidget::item:selected {
                background-color: #00e5ff;
                color: #04070e;
                font-weight: bold;
            }
        """)
        self.list_tracks.itemClicked.connect(self._on_track_selected)
        col1_layout.addWidget(self.list_tracks)

        # Leviwand POV Export Mode Selection (Requirement 3c)
        self.frame_leviwand_mode = QFrame(self)
        self.frame_leviwand_mode.setObjectName("uploadSubCard")
        self.frame_leviwand_mode.setStyleSheet("""
            QFrame#uploadSubCard {
                background-color: #141b29;
                border: 1px solid #22314a;
                border-radius: 6px;
            }
            QFrame#uploadSubCard QLabel {
                background: transparent;
                border: none;
                padding: 0px;
            }
        """)
        lvm_layout = QVBoxLayout(self.frame_leviwand_mode)
        lvm_layout.setContentsMargins(10, 8, 10, 8)
        lvm_layout.setSpacing(5)

        lbl_mode_title = QLabel("Leviwand Mode:", self)
        lbl_mode_title.setStyleSheet("color: #00e5ff; font-weight: bold; font-size: 10px;")
        lvm_layout.addWidget(lbl_mode_title)

        self.combo_leviwand_mode = QComboBox(self)
        self.combo_leviwand_mode.addItems([
            "Smart Dual-Mode Hybrid (41.760 B)",
            "Single Mode 1: Orbit Saja (20.880 B)",
            "Single Mode 2: Spin 360° Saja (20.880 B)"
        ])
        self.combo_leviwand_mode.setStyleSheet("""
            QComboBox {
                background-color: #0a0e16;
                border: 1px solid #263652;
                color: #ffffff;
                font-size: 10px;
                padding: 5px 8px;
                border-radius: 4px;
            }
        """)
        lvm_layout.addWidget(self.combo_leviwand_mode)
        self.combo_leviwand_mode.currentIndexChanged.connect(self._update_preflight_summary)
        col1_layout.addWidget(self.frame_leviwand_mode)
        self.left_splitter.addWidget(col1_frame)

        # Column 2 Frame: Select Devices & Active Checkbox
        col2_frame = QFrame(self.left_splitter)
        col2_frame.setObjectName("uploadColCard")
        col2_frame.setStyleSheet("""
            QFrame#uploadColCard {
                background-color: #111622;
                border: 1px solid #22304a;
                border-radius: 8px;
            }
            QFrame#uploadColCard QLabel {
                background: transparent;
                border: none;
                padding: 0px;
            }
        """)
        col2_layout = QVBoxLayout(col2_frame)
        col2_layout.setContentsMargins(12, 10, 12, 10)
        col2_layout.setSpacing(8)

        dev_header_row = QHBoxLayout()
        lbl_dev_header = QLabel("Controller Terhubung:", self)
        lbl_dev_header.setStyleSheet("color: #00e5ff; font-weight: bold; font-size: 11px;")
        dev_header_row.addWidget(lbl_dev_header)
        dev_header_row.addStretch()

        self.chk_active = QCheckBox("Aktif", self)
        self.chk_active.setChecked(True)
        self.chk_active.setStyleSheet("color: #00e676; font-size: 11px; font-weight: bold;")
        dev_header_row.addWidget(self.chk_active)
        col2_layout.addLayout(dev_header_row)

        self.list_devices = QListWidget(self)
        self.list_devices.setMinimumWidth(250)
        self.list_devices.setTextElideMode(Qt.TextElideMode.ElideNone)
        self.list_devices.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAsNeeded)
        self.list_devices.setStyleSheet("""
            QListWidget {
                background-color: #0a0e16;
                border: 1px solid #1f2b40;
                border-radius: 6px;
                color: #ffffff;
                font-size: 11px;
                padding: 4px;
            }
            QListWidget::item {
                padding: 8px 10px;
                border-radius: 5px;
                margin-bottom: 2px;
            }
            QListWidget::item:selected {
                background-color: #00e5ff;
                color: #04070e;
                font-weight: bold;
            }
        """)
        self.list_devices.itemClicked.connect(self._on_device_selected)
        self.list_devices.currentItemChanged.connect(lambda cur, _prev: self._on_device_selected(cur) if cur is not None else None)
        col2_layout.addWidget(self.list_devices)

        # Refresh devices button
        btn_refresh_dev = QPushButton("Scan Hardware", self)
        btn_refresh_dev.setCursor(Qt.CursorShape.PointingHandCursor)
        btn_refresh_dev.setStyleSheet("""
            QPushButton {
                background-color: #161c28;
                color: #e0e8f5;
                border: 1px solid #283650;
                border-radius: 5px;
                padding: 7px 10px;
                font-size: 11px;
                font-weight: 500;
            }
            QPushButton:hover {
                background-color: #1e283a;
                border-color: #00e5ff;
                color: #00e5ff;
            }
        """)
        btn_refresh_dev.clicked.connect(self._scan_devices)
        col2_layout.addWidget(btn_refresh_dev)
        self.left_splitter.addWidget(col2_frame)

        self.main_splitter.addWidget(self.left_splitter)

        # --- RIGHT AREA (PANEL "SELECT BANK:") ---
        right_frame = QFrame(self.main_splitter)
        right_frame.setObjectName("uploadColCard")
        right_frame.setStyleSheet("""
            QFrame#uploadColCard {
                background-color: #111622;
                border: 1px solid #22304a;
                border-radius: 8px;
            }
            QFrame#uploadColCard QLabel {
                background: transparent;
                border: none;
                padding: 0px;
            }
        """)
        right_layout = QVBoxLayout(right_frame)
        right_layout.setContentsMargins(12, 10, 12, 10)
        right_layout.setSpacing(8)

        lbl_bank_header = QLabel("Slot Bank:", self)
        lbl_bank_header.setStyleSheet("color: #d500f9; font-weight: bold; font-size: 11px;")
        right_layout.addWidget(lbl_bank_header)

        self.list_banks = QListWidget(self)
        self.list_banks.setStyleSheet("""
            QListWidget {
                background-color: #0a0e16;
                border: 1px solid #1f2b40;
                border-radius: 6px;
                color: #ffffff;
                padding: 4px;
            }
            QListWidget::item {
                padding: 8px 10px;
                border-radius: 5px;
                margin-bottom: 2px;
            }
            QListWidget::item:selected {
                background-color: #00e5ff;
                color: #04070e;
                font-weight: bold;
            }
        """)
        self.list_banks.itemClicked.connect(self._on_bank_selected)
        right_layout.addWidget(self.list_banks, 1)

        # Switch Hide LED Selection Bank (P1 Payung gelap, Display tetap tampil)
        bank_led_card = QFrame(self)
        bank_led_card.setObjectName("bankLedHideCard")
        bank_led_card.setStyleSheet("""
            QFrame#bankLedHideCard {
                background-color: #121726;
                border: 1px solid #263654;
                border-radius: 6px;
            }
            QFrame#bankLedHideCard QLabel {
                background: transparent;
                border: none;
                padding: 0px;
            }
        """)
        bl_layout = QVBoxLayout(bank_led_card)
        bl_layout.setContentsMargins(10, 8, 10, 8)
        bl_layout.setSpacing(4)

        bl_top_row = QHBoxLayout()
        bl_top_row.setSpacing(8)
        bl_text_col = QVBoxLayout()
        bl_text_col.setSpacing(1)
        self.lbl_hide_bank_led_title = QLabel("Hide LED Selection Bank", self)
        self.lbl_hide_bank_led_title.setStyleSheet("color: #e2e8f0; font-weight: 700; font-size: 10.5px;")
        bl_text_col.addWidget(self.lbl_hide_bank_led_title)
        self.lbl_hide_bank_led_desc = QLabel("Hubungkan device untuk mengatur indikator P1 (Display tetap aktif)", self)
        self.lbl_hide_bank_led_desc.setWordWrap(True)
        self.lbl_hide_bank_led_desc.setStyleSheet("color: #7c90ad; font-size: 9.5px;")
        bl_text_col.addWidget(self.lbl_hide_bank_led_desc)
        bl_top_row.addLayout(bl_text_col, 1)

        self.btn_hide_bank_led = QPushButton("OFF", self)
        self.btn_hide_bank_led.setCheckable(True)
        self.btn_hide_bank_led.setEnabled(False)
        self.btn_hide_bank_led.setFixedSize(64, 26)
        self.btn_hide_bank_led.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btn_hide_bank_led.setToolTip("Sembunyikan indikator LED Pilih/Lock Bank pada payung (jalur P1), Display tetap tampil")
        self.btn_hide_bank_led.setStyleSheet("""
            QPushButton {
                background-color: #162033;
                color: #94a3b8;
                border: 1px solid #2b3c5e;
                border-radius: 13px;
                font-size: 10px;
                font-weight: 800;
            }
            QPushButton:hover:enabled {
                border-color: #38bdf8;
                color: #ffffff;
            }
            QPushButton:checked {
                background: qlineargradient(x1:0,y1:0,x2:1,y2:0, stop:0 #06b6d4, stop:1 #7c3aed);
                color: #ffffff;
                border: 1px solid #38f6ff;
            }
            QPushButton:disabled {
                background-color: #0e131e;
                color: #42506b;
                border-color: #1a2334;
            }
        """)
        self.btn_hide_bank_led.clicked.connect(self._on_single_hide_bank_led_clicked)
        bl_top_row.addWidget(self.btn_hide_bank_led)
        bl_layout.addLayout(bl_top_row)
        right_layout.addWidget(bank_led_card)

        # Bottom Connection & Action Indicator
        bottom_right_card = QFrame(self)
        bottom_right_card.setObjectName("uploadSubCard")
        bottom_right_card.setStyleSheet("""
            QFrame#uploadSubCard {
                background-color: #141b29;
                border: 1px solid #22314a;
                border-radius: 6px;
            }
            QFrame#uploadSubCard QLabel {
                background: transparent;
                border: none;
                padding: 0px;
            }
        """)
        br_layout = QVBoxLayout(bottom_right_card)
        br_layout.setContentsMargins(10, 9, 10, 9)
        br_layout.setSpacing(7)

        # Connection status label
        self.lbl_conn_status = QLabel("● Belum ada controller terhubung", self)
        self.lbl_conn_status.setStyleSheet("color: #ff5252; font-weight: bold; font-size: 11px;")
        br_layout.addWidget(self.lbl_conn_status)

        # Progress bar
        self.progress_bar = QProgressBar(self)
        self.progress_bar.setFixedHeight(8)
        self.progress_bar.setTextVisible(False)
        # Pre-Flight Check & Power/Battery Saver Card
        pf_card = QFrame(self)
        pf_card.setObjectName("preflightCard")
        pf_card.setStyleSheet("""
            QFrame#preflightCard {
                background-color: #0b111e;
                border: 1px solid #20304c;
                border-radius: 7px;
            }
            QFrame#preflightCard QLabel {
                background: transparent;
                border: none;
            }
        """)
        pf_lay = QVBoxLayout(pf_card)
        pf_lay.setContentsMargins(10, 7, 10, 7)
        pf_lay.setSpacing(5)

        pf_top = QHBoxLayout()
        pf_top.setSpacing(8)
        lbl_pw = QLabel("Power Saver (Max Brightness):", pf_card)
        lbl_pw.setStyleSheet("color: #9bb8db; font-size: 10.5px; font-weight: 600;")
        pf_top.addWidget(lbl_pw)

        self.combo_power_cap = QComboBox(pf_card)
        self.combo_power_cap.setFixedHeight(24)
        self.combo_power_cap.setStyleSheet("""
            QComboBox {
                background-color: #131c30;
                color: #e6f2ff;
                border: 1px solid #2b4166;
                border-radius: 4px;
                padding: 2px 8px;
                font-size: 10.5px;
                font-weight: 600;
            }
            QComboBox::drop-down { border: none; width: 18px; }
        """)
        self.combo_power_cap.addItem("100% Full Brightness", 1.0)
        self.combo_power_cap.addItem("80% Balanced (Rekomendasi)", 0.80)
        self.combo_power_cap.addItem("65% Long Show (Hemat Baterai)", 0.65)
        self.combo_power_cap.addItem("50% Eco Saver (Durasi Panjang)", 0.50)
        self.combo_power_cap.currentIndexChanged.connect(self._update_preflight_summary)
        pf_top.addWidget(self.combo_power_cap, 1)
        pf_lay.addLayout(pf_top)

        self.lbl_preflight = QLabel("Memeriksa media & estimasi baterai...", pf_card)
        self.lbl_preflight.setWordWrap(True)
        self.lbl_preflight.setStyleSheet("color: #38f6ff; font-size: 10px;")
        pf_lay.addWidget(self.lbl_preflight)
        br_layout.addWidget(pf_card)

        self.progress_bar.setStyleSheet("""
            QProgressBar {
                background-color: #0d1118;
                border-radius: 4px;
            }
            QProgressBar::chunk {
                background: qlineargradient(x1:0, y1:0, x2:1, y2:0, stop:0 #00e5ff, stop:0.5 #7c4dff, stop:1 #e040fb);
                border-radius: 4px;
            }
        """)
        self.progress_bar.setVisible(False)
        br_layout.addWidget(self.progress_bar)

        self.lbl_upload_status = QLabel("", self)
        self.lbl_upload_status.setStyleSheet("color: #aaaaaa; font-size: 10px;")
        br_layout.addWidget(self.lbl_upload_status)

        # Action Buttons Row: [Hapus Bank] [Upload to Bank]
        action_btn_row = QHBoxLayout()
        action_btn_row.setSpacing(8)

        self.btn_delete_bank = QPushButton("Hapus Bank", self)
        self.btn_delete_bank.setIcon(make_ui_icon("trash", 12, "#ff5277"))
        self.btn_delete_bank.setIconSize(QSize(12, 12))
        self.btn_delete_bank.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btn_delete_bank.setToolTip("Kosongkan file pada bank terpilih di controller")
        self.btn_delete_bank.setStyleSheet("""
            QPushButton {
                background-color: #241118;
                color: #ff5277;
                border: 1px solid #66182a;
                font-weight: bold;
                padding: 8px 14px;
                border-radius: 5px;
                font-size: 11px;
            }
            QPushButton:hover {
                background-color: #d32f2f;
                color: #ffffff;
                border-color: #ff5252;
            }
        """)
        self.btn_delete_bank.clicked.connect(self._on_delete_bank_clicked)
        action_btn_row.addWidget(self.btn_delete_bank)

        # Cancel Render Button
        self.btn_cancel_upload = QPushButton("Batal Render", self)
        self.btn_cancel_upload.setIcon(make_ui_icon("close_x", 12, "#ff5252"))
        self.btn_cancel_upload.setIconSize(QSize(12, 12))
        self.btn_cancel_upload.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btn_cancel_upload.setToolTip("Hentikan proses render dan pengiriman data ke controller")
        self.btn_cancel_upload.setStyleSheet("""
            QPushButton {
                background-color: #3b1419;
                color: #ff5252;
                border: 1px solid #ff5252;
                font-weight: bold;
                padding: 8px 14px;
                border-radius: 5px;
                font-size: 11px;
            }
            QPushButton:hover {
                background-color: #ff5252;
                color: #ffffff;
            }
            QPushButton:disabled {
                background-color: #201316;
                color: #6d3a41;
                border-color: #552026;
            }
        """)
        self.btn_cancel_upload.clicked.connect(self._cancel_upload)
        self.btn_cancel_upload.setVisible(False)
        action_btn_row.addWidget(self.btn_cancel_upload)

        self.btn_batch_render = QPushButton("Batch Export Materi", self)
        self.btn_batch_render.setVisible(False)
        self.btn_batch_render.clicked.connect(self._start_batch_render)

        # Render / Upload Button
        self.btn_execute_upload = QPushButton("Render ke Bank", self)
        self.btn_execute_upload.setIcon(make_ui_icon("bolt", 13, "#ffffff"))
        self.btn_execute_upload.setIconSize(QSize(13, 13))
        self.btn_execute_upload.setObjectName("primaryBtn")
        self.btn_execute_upload.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btn_execute_upload.setStyleSheet("""
            QPushButton {
                background: qlineargradient(x1:0, y1:0, x2:1, y2:0, stop:0 #00d2ff, stop:0.5 #7c4dff, stop:1 #e040fb);
                color: #ffffff;
                border: 1px solid rgba(56, 246, 255, 0.65);
                font-weight: bold;
                padding: 8px 16px;
                border-radius: 5px;
                font-size: 12px;
            }
            QPushButton:hover {
                background: qlineargradient(x1:0, y1:0, x2:1, y2:0, stop:0 #38f6ff, stop:0.5 #9b6dff, stop:1 #ff55ff);
                border-color: #ffffff;
            }
            QPushButton:disabled {
                background-color: #1f2637;
                color: #55627a;
            }
        """)
        self.btn_execute_upload.clicked.connect(self._start_upload)
        action_btn_row.addWidget(self.btn_execute_upload, 1)

        br_layout.addLayout(action_btn_row)
        right_layout.addWidget(bottom_right_card)
        self.main_splitter.addWidget(right_frame)

        self.left_splitter.setSizes([280, 290])
        self.main_splitter.setSizes([570, 360])
        self.view_stack.addWidget(self.main_splitter)

        # 2b. VIEW 1 (Multi-Controller Batch USB Routing)
        self.batch_panel = QFrame(self.card)
        self.batch_panel.setObjectName("batchRoutingCard")
        self.batch_panel.setStyleSheet("""
            QFrame#batchRoutingCard {
                background-color: #0e1421;
                border: 1px solid #22304a;
                border-radius: 9px;
            }
            QFrame#batchRoutingCard QLabel { background: transparent; border: none; }
        """)
        bp_lay = QVBoxLayout(self.batch_panel)
        bp_lay.setContentsMargins(12, 10, 12, 10)
        bp_lay.setSpacing(8)

        bp_top = QHBoxLayout()
        bp_top.setSpacing(8)
        lbl_rt_title = QLabel("Mapping Materi Track ➔ Target MixTrix Controller (Auto-Optimal Streaming)", self.batch_panel)
        lbl_rt_title.setStyleSheet("color: #38f6ff; font-size: 12px; font-weight: 800;")
        bp_top.addWidget(lbl_rt_title)
        bp_top.addStretch()

        lbl_tb = QLabel("Target Bank:", self.batch_panel)
        lbl_tb.setStyleSheet("color: #94a3b8; font-size: 10.5px; font-weight: 700;")
        bp_top.addWidget(lbl_tb)

        self.combo_batch_bank = QComboBox(self.batch_panel)
        for b_info in self.BANK_TARGETS:
            self.combo_batch_bank.addItem(b_info["label"], b_info["code"])
        self.combo_batch_bank.setFixedHeight(26)
        self.combo_batch_bank.setStyleSheet(
            "QComboBox { background-color: #131c30; color: #f8fafc; border: 1px solid #2b4166; "
            "border-radius: 5px; padding: 2px 10px; font-size: 10.5px; font-weight: 700; }"
        )
        self.combo_batch_bank.currentIndexChanged.connect(self._on_batch_bank_changed)
        bp_top.addWidget(self.combo_batch_bank)

        self.btn_auto_match = QPushButton("Auto-Match", self.batch_panel)
        self.btn_auto_match.setIcon(make_ui_icon("bolt", 12, "#fbbf24"))
        self.btn_auto_match.setIconSize(QSize(12, 12))
        self.btn_auto_match.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btn_auto_match.setStyleSheet(
            "QPushButton { background-color: #141e33; color: #fde047; border: 1px solid #ca8a04; border-radius: 5px; padding: 4px 10px; font-size: 10.5px; font-weight: 700; }"
            "QPushButton:hover { background-color: #202d4a; color: #ffffff; }"
        )
        self.btn_auto_match.clicked.connect(lambda: self._auto_match_routing_rows(force=True))
        bp_top.addWidget(self.btn_auto_match)

        self.btn_batch_scan = QPushButton("Scan Hardware", self.batch_panel)
        self.btn_batch_scan.setIcon(make_ui_icon("reset", 12, "#38bdf8"))
        self.btn_batch_scan.setIconSize(QSize(12, 12))
        self.btn_batch_scan.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btn_batch_scan.setStyleSheet(
            "QPushButton { background-color: #141e33; color: #7dd3fc; border: 1px solid #2b4466; border-radius: 5px; padding: 4px 10px; font-size: 10.5px; font-weight: 700; }"
            "QPushButton:hover { border-color: #38bdf8; color: #ffffff; }"
        )
        self.btn_batch_scan.clicked.connect(self._scan_devices)
        bp_top.addWidget(self.btn_batch_scan)
        bp_lay.addLayout(bp_top)

        self.routing_table = QTableWidget(0, 5, self.batch_panel)
        self.routing_table.setHorizontalHeaderLabels(["Aktif", "Materi Track", "Target Controller", "Aksi Unit", "Progress & Status"])
        self.routing_table.verticalHeader().setVisible(False)
        self.routing_table.setSelectionMode(QAbstractItemView.SelectionMode.NoSelection)
        self.routing_table.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.routing_table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.routing_table.setShowGrid(False)
        self.routing_table.setStyleSheet("""
            QTableWidget {
                background-color: #080d17;
                border: 1px solid #1e2d48;
                border-radius: 7px;
                color: #f1f5f9;
                font-size: 11px;
            }
            QHeaderView::section {
                background-color: #111a2e;
                color: #93c5fd;
                border: none;
                border-bottom: 1px solid #1f3152;
                padding: 6px 8px;
                font-size: 10.5px;
                font-weight: 700;
            }
            QTableWidget::item {
                border-bottom: 1px solid #131d32;
                padding: 4px 6px;
            }
        """)
        hh = self.routing_table.horizontalHeader()
        hh.setSectionResizeMode(0, QHeaderView.ResizeMode.Fixed)
        hh.setSectionResizeMode(1, QHeaderView.ResizeMode.Fixed)
        hh.setSectionResizeMode(2, QHeaderView.ResizeMode.Fixed)
        hh.setSectionResizeMode(3, QHeaderView.ResizeMode.Fixed)
        hh.setSectionResizeMode(4, QHeaderView.ResizeMode.Stretch)
        self.routing_table.setColumnWidth(0, 54)
        self.routing_table.setColumnWidth(1, 200)
        self.routing_table.setColumnWidth(2, 275)
        self.routing_table.setColumnWidth(3, 138)
        bp_lay.addWidget(self.routing_table, 1)

        self.lbl_batch_summary = QLabel("Menyiapkan daftar routing controller...", self.batch_panel)
        self.lbl_batch_summary.setWordWrap(True)
        self.lbl_batch_summary.setStyleSheet("color: #38bdf8; font-size: 10.5px; font-weight: 600;")
        bp_lay.addWidget(self.lbl_batch_summary)

        batch_act = QHBoxLayout()
        batch_act.setSpacing(8)

        self.btn_test_sync_all = QPushButton("Test Sync All", self.batch_panel)
        self.btn_test_sync_all.setIcon(make_ui_icon("play_sm", 12, "#00e676"))
        self.btn_test_sync_all.setIconSize(QSize(12, 12))
        self.btn_test_sync_all.setCheckable(True)
        self.btn_test_sync_all.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btn_test_sync_all.setToolTip("Putar & sinkronkan seluruh controller USB yang ter-mapping secara bersamaan")
        self.btn_test_sync_all.setStyleSheet(
            "QPushButton { background-color: #0b221e; color: #34d399; border: 1px solid #10b981; border-radius: 5px; padding: 7px 11px; font-size: 10.5px; font-weight: 700; }"
            "QPushButton:checked { background-color: #059669; color: #ffffff; border-color: #6ee7b7; }"
        )
        self.btn_test_sync_all.toggled.connect(self._on_test_sync_all_toggled)
        batch_act.addWidget(self.btn_test_sync_all)

        self.btn_clear_bank_all = QPushButton("Clear Bank All", self.batch_panel)
        self.btn_clear_bank_all.setIcon(make_ui_icon("trash", 12, "#f87171"))
        self.btn_clear_bank_all.setIconSize(QSize(12, 12))
        self.btn_clear_bank_all.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btn_clear_bank_all.setToolTip("Hapus isi Target Bank di seluruh controller yang terpilih sekaligus")
        self.btn_clear_bank_all.setStyleSheet(
            "QPushButton { background-color: #261119; color: #fda4af; border: 1px solid #9f1239; border-radius: 5px; padding: 7px 11px; font-size: 10.5px; font-weight: 700; }"
            "QPushButton:hover { background-color: #be123c; color: #ffffff; }"
        )
        self.btn_clear_bank_all.clicked.connect(self._on_clear_bank_all_clicked)
        batch_act.addWidget(self.btn_clear_bank_all)

        self.btn_batch_hide_bank_led = QPushButton("Hide LED Bank: OFF", self.batch_panel)
        self.btn_batch_hide_bank_led.setCheckable(True)
        self.btn_batch_hide_bank_led.setEnabled(False)
        self.btn_batch_hide_bank_led.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btn_batch_hide_bank_led.setToolTip("Sembunyikan/tampilkan indikator LED Selection Bank di jalur P1 untuk semua controller terhubung")
        self.btn_batch_hide_bank_led.setStyleSheet("""
            QPushButton {
                background-color: #141c2e;
                color: #cbd5e1;
                border: 1px solid #2e4266;
                border-radius: 5px;
                padding: 7px 11px;
                font-size: 10.5px;
                font-weight: 700;
            }
            QPushButton:hover:enabled {
                border-color: #38bdf8;
                color: #ffffff;
            }
            QPushButton:checked {
                background: qlineargradient(x1:0,y1:0,x2:1,y2:0, stop:0 #06b6d4, stop:1 #7c3aed);
                color: #ffffff;
                border-color: #38f6ff;
            }
            QPushButton:disabled {
                background-color: #121722;
                color: #475569;
                border-color: #1e293b;
            }
        """)
        self.btn_batch_hide_bank_led.clicked.connect(self._on_batch_hide_bank_led_clicked)
        batch_act.addWidget(self.btn_batch_hide_bank_led)

        self.btn_batch_export = QPushButton("Export Materi", self.batch_panel)
        self.btn_batch_export.setVisible(False)
        self.btn_batch_export.clicked.connect(self._start_batch_render)

        batch_act.addStretch()

        self.btn_batch_retry = QPushButton("Retry Failed", self.batch_panel)
        self.btn_batch_retry.setIcon(make_ui_icon("reset", 12, "#fbbf24"))
        self.btn_batch_retry.setIconSize(QSize(12, 12))
        self.btn_batch_retry.setEnabled(False)
        self.btn_batch_retry.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btn_batch_retry.setStyleSheet(
            "QPushButton { background-color: #291e0b; color: #fde047; border: 1px solid #ca8a04; border-radius: 5px; padding: 7px 11px; font-size: 10.5px; font-weight: 700; }"
            "QPushButton:disabled { background-color: #141824; color: #475569; border-color: #1e293b; }"
        )
        self.btn_batch_retry.clicked.connect(lambda: self._start_batch_usb_render(retry_only=True))
        batch_act.addWidget(self.btn_batch_retry)

        self.btn_batch_cancel = QPushButton("Batal Batch", self.batch_panel)
        self.btn_batch_cancel.setIcon(make_ui_icon("close_x", 12, "#ff5252"))
        self.btn_batch_cancel.setIconSize(QSize(12, 12))
        self.btn_batch_cancel.setVisible(False)
        self.btn_batch_cancel.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btn_batch_cancel.setStyleSheet(
            "QPushButton { background-color: #3b1419; color: #ff5252; border: 1px solid #ff5252; border-radius: 5px; padding: 7px 12px; font-size: 10.5px; font-weight: 700; }"
        )
        self.btn_batch_cancel.clicked.connect(self._cancel_batch_usb_render)
        batch_act.addWidget(self.btn_batch_cancel)

        self.btn_batch_usb_start = QPushButton("Batch Render USB", self.batch_panel)
        self.btn_batch_usb_start.setIcon(make_ui_icon("bolt", 13, "#ffffff"))
        self.btn_batch_usb_start.setIconSize(QSize(13, 13))
        self.btn_batch_usb_start.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btn_batch_usb_start.setStyleSheet(
            "QPushButton { background: qlineargradient(x1:0,y1:0,x2:1,y2:0, stop:0 #00d2ff, stop:0.5 #7c4dff, stop:1 #e040fb); "
            "color: #ffffff; border: 1px solid rgba(56,246,255,0.65); border-radius: 6px; padding: 8px 18px; font-size: 11.5px; font-weight: 800; }"
            "QPushButton:hover { border-color: #ffffff; }"
            "QPushButton:disabled { background-color: #1f2637; color: #55627a; border-color: #263147; }"
        )
        self.btn_batch_usb_start.clicked.connect(lambda: self._start_batch_usb_render(retry_only=False))
        batch_act.addWidget(self.btn_batch_usb_start)
        bp_lay.addLayout(batch_act)

        self.view_stack.addWidget(self.batch_panel)
        main_layout.addWidget(self.view_stack, 1)

        # Populate initial components
        self._populate_tracks()
        self._populate_banks()
        self._sync_bank_led_switch_ui()
        self._scan_devices()

    @staticmethod
    def _fmt_sec(sec: float) -> str:
        sec = max(0.0, float(sec))
        mins = int(sec) // 60
        rem = sec - (mins * 60)
        return f"{mins:02d}:{rem:05.2f}"

    def _sync_bank_led_switch_ui(self):
        """Syncs Single & Batch Hide LED Selection Bank switches directly with connected device state."""
        if hasattr(self, "btn_hide_bank_led"):
            info = self.selected_device_info
            connected_single = bool(info and info.get("is_trzk") and self.selected_port and self.selected_port != "SIMULATION")
            self.btn_hide_bank_led.blockSignals(True)
            if connected_single:
                is_hid = bool(info.get("bank_led_hidden", False))
                self.btn_hide_bank_led.setEnabled(True)
                self.btn_hide_bank_led.setChecked(is_hid)
                self.btn_hide_bank_led.setText("ON" if is_hid else "OFF")
                if hasattr(self, "lbl_hide_bank_led_desc"):
                    ssid_s = str(info.get("ssid") or self.selected_port)
                    self.lbl_hide_bank_led_desc.setText(
                        f"{ssid_s}: LED Selection Bank P1 disembunyikan (Display aktif)"
                        if is_hid else
                        f"{ssid_s}: LED Selection Bank P1 tampil normal"
                    )
            else:
                self.btn_hide_bank_led.setEnabled(False)
                self.btn_hide_bank_led.setChecked(False)
                self.btn_hide_bank_led.setText("OFF")
                if hasattr(self, "lbl_hide_bank_led_desc"):
                    self.lbl_hide_bank_led_desc.setText("Hubungkan device untuk mengatur indikator P1 (Display tetap aktif)")
            self.btn_hide_bank_led.blockSignals(False)

        if hasattr(self, "btn_batch_hide_bank_led"):
            trzk_ports = [p for p in (self._scanned_ports or []) if p.get("is_trzk")]
            self.btn_batch_hide_bank_led.blockSignals(True)
            if not trzk_ports:
                self.btn_batch_hide_bank_led.setEnabled(False)
                self.btn_batch_hide_bank_led.setChecked(False)
                self.btn_batch_hide_bank_led.setText("Hide LED Bank: —")
            else:
                hid_cnt = sum(1 for p in trzk_ports if p.get("bank_led_hidden", False))
                self.btn_batch_hide_bank_led.setEnabled(True)
                if hid_cnt == len(trzk_ports):
                    self.btn_batch_hide_bank_led.setChecked(True)
                    self.btn_batch_hide_bank_led.setText("Hide LED Bank: ON")
                elif hid_cnt > 0:
                    self.btn_batch_hide_bank_led.setChecked(False)
                    self.btn_batch_hide_bank_led.setText(f"Hide LED Bank: {hid_cnt}/{len(trzk_ports)}")
                else:
                    self.btn_batch_hide_bank_led.setChecked(False)
                    self.btn_batch_hide_bank_led.setText("Hide LED Bank: OFF")
            self.btn_batch_hide_bank_led.blockSignals(False)

    def _apply_bank_led_hidden_to_port(self, port_name: str, hidden: bool) -> Tuple[bool, str]:
        ok, msg = set_device_bank_led_hidden(port_name, hidden)
        if ok:
            for p in (self._scanned_ports or []):
                if p.get("port") == port_name:
                    p["bank_led_hidden"] = bool(hidden)
            if self.selected_device_info and self.selected_device_info.get("port") == port_name:
                self.selected_device_info["bank_led_hidden"] = bool(hidden)
            win = self.parent()
            if win is not None:
                v_map = getattr(win, "_verified_trzk_ports", None)
                if isinstance(v_map, dict) and port_name in v_map:
                    v_map[port_name]["bank_led_hidden"] = bool(hidden)
        return ok, msg

    def _on_single_hide_bank_led_clicked(self, checked: bool):
        if not self.selected_port or not self.selected_device_info or not self.selected_device_info.get("is_trzk"):
            self._sync_bank_led_switch_ui()
            return
        ok, msg = self._apply_bank_led_hidden_to_port(self.selected_port, bool(checked))
        self._sync_bank_led_switch_ui()
        if ok:
            self.lbl_upload_status.setText(f"[OK] {msg}")
            self.lbl_upload_status.setStyleSheet("color: #00e676; font-size: 11px; font-weight: bold;")
        else:
            self.lbl_upload_status.setText(f"[ERROR] {msg}")
            self.lbl_upload_status.setStyleSheet("color: #ff5252; font-size: 11px; font-weight: bold;")

    def _on_batch_hide_bank_led_clicked(self, checked: bool):
        trzk_ports = [p for p in (self._scanned_ports or []) if p.get("is_trzk")]
        if not trzk_ports:
            self._sync_bank_led_switch_ui()
            return
        ok_cnt = 0
        last_err = ""
        for p in trzk_ports:
            ok, msg = self._apply_bank_led_hidden_to_port(str(p.get("port")), bool(checked))
            if ok:
                ok_cnt += 1
            else:
                last_err = msg
        self._sync_bank_led_switch_ui()
        if ok_cnt == len(trzk_ports):
            st_lbl = "ON (P1 disembunyikan)" if checked else "OFF (P1 tampil)"
            self.lbl_batch_summary.setStyleSheet("color: #00e676; font-size: 10.5px; font-weight: 700;")
            self.lbl_batch_summary.setText(f"Hide LED Selection Bank di {ok_cnt} controller disetel ke {st_lbl}.")
        else:
            self.lbl_batch_summary.setStyleSheet("color: #ff5252; font-size: 10.5px; font-weight: 700;")
            self.lbl_batch_summary.setText(f"Berhasil di {ok_cnt}/{len(trzk_ports)} controller ({last_err}).")

    def _populate_tracks(self):
        self.list_tracks.clear()
        for track in self.project.tracks:
            item = QListWidgetItem(track.name)
            item.setData(Qt.ItemDataRole.UserRole, track)
            self.list_tracks.addItem(item)

        if self.project.tracks:
            self.list_tracks.setCurrentRow(0)
            self.selected_track = self.project.tracks[0]
            self.frame_leviwand_mode.setVisible(self.selected_track.device_type == DeviceType.LEVIWAND)
        else:
            self.frame_leviwand_mode.setVisible(False)

    def _sync_bento_status_bar(self, win):
        if win is not None and hasattr(win, "status_bar") and hasattr(win.status_bar, "set_usb_devices"):
            v_map = getattr(win, "_verified_trzk_ports", None)
            if isinstance(v_map, dict) and v_map:
                win.status_bar.set_usb_devices(list(v_map.values()))

    def _populate_banks(self, bank_counts: Optional[List[int]] = None, bank_files: Optional[List[str]] = None):
        from ..core.serial_uploader import format_bank_display_name
        prev_code = getattr(self, "selected_target_code", "bank1") or "bank1"
        self.list_banks.clear()
        sel_row = 0
        for row_idx, b_info in enumerate(self.BANK_TARGETS):
            code = b_info["code"]
            base_label = b_info["label"]
            idx = b_info["bank_idx"]

            fname = ""
            if bank_files and 0 <= idx < len(bank_files):
                fname = str(bank_files[idx] or "").strip()

            clean_fn = format_bank_display_name(fname)
            count_suffix = "  [Kosong]"
            if clean_fn:
                count_suffix = f"  [{clean_fn}]"
            elif bank_counts and 0 <= idx < len(bank_counts):
                c = min(1, max(0, bank_counts[idx]))
                if c > 0:
                    count_suffix = f"  [bank{idx + 1}]"

            display_text = f"{base_label}{count_suffix}"
            item = QListWidgetItem(display_text)
            item.setData(Qt.ItemDataRole.UserRole, code)
            item.setForeground(QColor(b_info["badge_color"]))
            self.list_banks.addItem(item)
            if hasattr(self, "combo_batch_bank") and row_idx < self.combo_batch_bank.count():
                self.combo_batch_bank.setItemText(row_idx, display_text)
            if code == prev_code:
                sel_row = row_idx

        self.list_banks.setCurrentRow(sel_row)
        self.selected_target_code = self.BANK_TARGETS[sel_row]["code"] if self.BANK_TARGETS else "bank1"

    def _on_track_selected(self, item: QListWidgetItem):
        self.selected_track = item.data(Qt.ItemDataRole.UserRole)
        if self.selected_track:
            self.frame_leviwand_mode.setVisible(self.selected_track.device_type == DeviceType.LEVIWAND)
        self._update_preflight_summary()

    def _on_bank_selected(self, item: QListWidgetItem):
        self.selected_target_code = item.data(Qt.ItemDataRole.UserRole)
        if hasattr(self, "combo_batch_bank"):
            idx = self.combo_batch_bank.findData(self.selected_target_code)
            if idx >= 0:
                self.combo_batch_bank.blockSignals(True)
                self.combo_batch_bank.setCurrentIndex(idx)
                self.combo_batch_bank.blockSignals(False)
        self._update_batch_summary()

    def _on_batch_bank_changed(self, idx: int):
        code = str(self.combo_batch_bank.itemData(idx) or "bank1")
        self.selected_target_code = code
        for r in range(self.list_banks.count()):
            it = self.list_banks.item(r)
            if it and it.data(Qt.ItemDataRole.UserRole) == code:
                self.list_banks.setCurrentRow(r)
                break
        self._update_batch_summary()

    def _set_dialog_mode(self, mode: str, user_initiated: bool = False):
        if user_initiated:
            self._user_picked_mode = True
        is_batch = (str(mode).lower() == "batch")
        if hasattr(self, "btn_tab_batch") and hasattr(self, "btn_tab_single") and hasattr(self, "view_stack"):
            self.btn_tab_batch.setChecked(is_batch)
            self.btn_tab_single.setChecked(not is_batch)
            self.view_stack.setCurrentIndex(1 if is_batch else 0)

    def _on_delete_bank_clicked(self):
        bank_name = self.selected_target_code
        reply = QMessageBox.question(
            self,
            "Konfirmasi Hapus Bank",
            f"Apakah Anda yakin ingin menghapus semua file animasi di '{bank_name}'?\n\nSemua file pada target ini di MixTrix Controller / Memory akan dikosongkan.",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
            QMessageBox.StandardButton.No
        )
        if reply != QMessageBox.StandardButton.Yes:
            return

        is_sim = (not self.selected_port or self.selected_port == "SIMULATION")
        ok, msg = UploadWorker.clear_bank(self.selected_port, self.selected_target_code, simulate=is_sim)
        if ok:
            # Update bank counts in UI
            if self.selected_device_info and "bank_counts" in self.selected_device_info:
                for b_info in self.BANK_TARGETS:
                    if b_info["code"] == self.selected_target_code and b_info["bank_idx"] >= 0:
                        idx = b_info["bank_idx"]
                        if idx < len(self.selected_device_info["bank_counts"]):
                            self.selected_device_info["bank_counts"][idx] = 0
                        bf_list = self.selected_device_info.setdefault("bank_files", ["", "", "", ""])
                        if idx < len(bf_list):
                            bf_list[idx] = ""
                self._populate_banks(self.selected_device_info.get("bank_counts"), self.selected_device_info.get("bank_files"))
                win = self.parent()
                if win and self.selected_port and self.selected_port != "SIMULATION":
                    v_map = getattr(win, "_verified_trzk_ports", None)
                    if isinstance(v_map, dict) and self.selected_port in v_map:
                        v_map[self.selected_port]["bank_counts"] = list(self.selected_device_info["bank_counts"])
                        v_map[self.selected_port]["bank_files"] = list(self.selected_device_info.get("bank_files", ["", "", "", ""]))
                    if hasattr(win, "_port_bank_counts"):
                        win._port_bank_counts[self.selected_port] = list(self.selected_device_info["bank_counts"])
                    if hasattr(win, "timeline_toolbar"):
                        win.timeline_toolbar.set_bank_play_state(True, win._port_bank_counts[self.selected_port])
                    self._sync_bento_status_bar(win)
            else:
                self._populate_banks([0, 0, 0, 0], ["", "", "", ""])
            self.lbl_upload_status.setText(f"[OK] {msg}")
            self.lbl_upload_status.setStyleSheet("color: #00e676; font-size: 11px; font-weight: bold;")
        else:
            self.lbl_upload_status.setText(f"[ERROR] {msg}")
            self.lbl_upload_status.setStyleSheet("color: #ff5252; font-size: 11px; font-weight: bold;")

    def _scan_devices(self):
        self.list_devices.clear()
        ports = SerialDeviceScanner.scan_ports(check_trzk_info=True)
        # Hanya masukkan MixTrix Controller terdaftar yang mendukung Render materi (kecualikan COM nyasar & MixTrix Remote)
        self._scanned_ports = [
            p for p in (ports or [])
            if isinstance(p, dict) and p.get("port")
            and is_registered_mixtrix_device(p)
            and not is_remote_controller_device(p)
        ]

        hw_targets = []
        for p in self._scanned_ports:
            mem_free = p.get("mem_free_mb") if p.get("mem_free_mb") is not None else p.get("sd_free_mb")
            mem_total = p.get("mem_total_mb") if p.get("mem_total_mb") is not None else p.get("sd_total_mb")
            if mem_free is not None and mem_total:
                mem_str = f" (Mem {int(mem_free)}/{int(mem_total)}MB)"
            else:
                mem_str = " (Memory Ready)" if p.get("sd_ready") else " (No Memory)"
            label = f"● {p['port']}: {p['ssid']} [{p['dev_type']}]{mem_str}"
            item = QListWidgetItem(label)
            item.setData(Qt.ItemDataRole.UserRole, p)
            item.setForeground(QColor(0, 255, 127))
            self.list_devices.addItem(item)
            hw_targets.append((item, p))

        # Prioritize physical hardware if connected
        if hw_targets:
            first_item, first_data = hw_targets[0]
            self.list_devices.setCurrentItem(first_item)
            self._select_device_data(first_data)
            self.btn_execute_upload.setEnabled(True)
            self.btn_delete_bank.setEnabled(True)
        else:
            empty_item = QListWidgetItem("● No Device — Hubungkan MixTrix Controller via USB")
            empty_item.setFlags(Qt.ItemFlag.NoItemFlags)
            empty_item.setForeground(QColor(130, 148, 178))
            self.list_devices.addItem(empty_item)
            self.selected_device_info = None
            self.selected_port = None
            self.lbl_conn_status.setText("● No Device — Hubungkan MixTrix Controller via USB")
            self.lbl_conn_status.setStyleSheet("color: #ff6b6b; font-weight: bold; font-size: 11px;")
            self._populate_banks([0, 0, 0, 0], ["", "", "", ""])
            self.btn_execute_upload.setEnabled(False)
            self.btn_delete_bank.setEnabled(False)
            self._sync_bank_led_switch_ui()

        self._rebuild_routing_table()
        # Default selalu tetap di Single Controller saat dialog Render dibuka (tidak auto-pindah ke Batch)
        if not self._user_picked_mode:
            self._set_dialog_mode("single", user_initiated=False)

    def _on_device_selected(self, item: QListWidgetItem):
        data = item.data(Qt.ItemDataRole.UserRole)
        if not data:
            return
        self._select_device_data(data)

    def _select_device_data(self, data: Dict[str, any]):
        self.selected_device_info = data
        self.selected_port = data["port"]

        mem_free = data.get("mem_free_mb") if data.get("mem_free_mb") is not None else data.get("sd_free_mb")
        mem_total = data.get("mem_total_mb") if data.get("mem_total_mb") is not None else data.get("sd_total_mb")
        if mem_free is not None and mem_total:
            mem_text = f" (Mem {int(mem_free)}/{int(mem_total)} MB)"
        else:
            mem_text = " (Memory Ready)" if data.get("sd_ready") else " (No Memory)"
        ssid = data.get("ssid", data["port"])
        dtype = data.get("dev_type", "")

        self.lbl_conn_status.setText(f"● Hardware Terhubung: {ssid} [{dtype}] ({data['port']}){mem_text}")
        self.lbl_conn_status.setStyleSheet("color: #00ff7f; font-weight: bold; font-size: 11px;")
        self.btn_execute_upload.setEnabled(True)
        self.btn_delete_bank.setEnabled(True)

        # Update bank file counts & active filenames
        counts = data.get("bank_counts", [0, 0, 0, 0])
        files = data.get("bank_files", ["", "", "", ""])
        self._populate_banks(counts, files)
        self._update_preflight_summary()
        self._sync_bank_led_switch_ui()

    def _rebuild_routing_table(self):
        """Populates Multi-Controller Batch Routing Table (`Materi Track -> Target Controller`) with per-row progress bars."""
        if not hasattr(self, "routing_table"):
            return
        prev_ports = {}
        prev_checked = {}
        for r in self._routing_rows:
            trk = r["track"]
            prev_ports[trk.id] = r["combo"].currentData()
            prev_checked[trk.id] = r["chk"].isChecked()

        self._routing_rows.clear()
        for r_old in range(self.routing_table.rowCount()):
            for c_old in range(self.routing_table.columnCount()):
                old_w = self.routing_table.cellWidget(r_old, c_old)
                if old_w is not None:
                    self.routing_table.removeCellWidget(r_old, c_old)
                    old_w.hide()
                    old_w.setParent(None)
                    old_w.deleteLater()
        self.routing_table.setRowCount(0)
        tracks = list(getattr(self.project, "tracks", None) or [])
        self.routing_table.setRowCount(len(tracks))

        hw_ports = [
            p for p in self._scanned_ports
            if is_registered_mixtrix_device(p) and not is_remote_controller_device(p)
        ]
        any_solo = any(getattr(t, "solo", False) for t in tracks)

        # Auto-load persistent Chip ID -> Track routing memory
        qs = QSettings("Mixtrix", "Composer")
        raw_alias_map = qs.value("routing/chip_id_to_track", "{}")
        try:
            chip_to_trk = json.loads(str(raw_alias_map or "{}"))
            if not isinstance(chip_to_trk, dict):
                chip_to_trk = {}
        except Exception:
            chip_to_trk = {}
        tgt_code_cur = self.selected_target_code or "bank1"
        b_idx_cur = next((b["bank_idx"] for b in self.BANK_TARGETS if b["code"] == tgt_code_cur), -1)

        for idx, trk in enumerate(tracks):
            self.routing_table.setRowHeight(idx, 42)
            # Col 0: Active Checkbox
            chk_wrap = QWidget(self.routing_table)
            cw_lay = QHBoxLayout(chk_wrap)
            cw_lay.setContentsMargins(0, 0, 0, 0)
            cw_lay.setAlignment(Qt.AlignmentFlag.AlignCenter)
            chk = QCheckBox(chk_wrap)
            default_on = (not getattr(trk, "muted", False)) and (not any_solo or getattr(trk, "solo", False))
            chk.setChecked(prev_checked.get(trk.id, default_on))
            chk.stateChanged.connect(lambda _s: self._update_batch_summary())
            cw_lay.addWidget(chk)
            self.routing_table.setCellWidget(idx, 0, chk_wrap)

            # Col 1: Materi Track Name & Clip Span
            if trk.device_type == DeviceType.LEVIWAND:
                dtype_str = "Leviwand"
            elif trk.device_type == DeviceType.COSTUME:
                dtype_str = "Kostum LED"
            elif trk.device_type == DeviceType.UMBRELLA_V1:
                dtype_str = "Payung V1"
            else:
                dtype_str = "Payung"
            n_clips = len(getattr(trk, "clips", None) or [])
            lbl_trk = QLabel(f"<b>{trk.name}</b><br><span style='color:#7c90ad;font-size:9.5px;'>{dtype_str} • {n_clips} klip</span>", self.routing_table)
            lbl_trk.setStyleSheet("padding-left: 4px; background: transparent;")
            self.routing_table.setCellWidget(idx, 1, lbl_trk)

            # Col 2: Target Controller Combo
            combo = QComboBox(self.routing_table)
            combo.setFixedHeight(28)
            combo.addItem("— Skip (Tidak dikirim) —", "")
            matched_alias_port = ""
            for p in hw_ports:
                pname = str(p.get("port", ""))
                pssid = str(p.get("ssid") or p.get("description") or pname)
                ch = int(p.get("sync_channel") or 1)
                mf = p.get("mem_free_mb") if p.get("mem_free_mb") is not None else p.get("sd_free_mb")
                mt = p.get("mem_total_mb") if p.get("mem_total_mb") is not None else p.get("sd_total_mb")
                m_info = f" • {int(mf)}/{int(mt)}MB" if (mf is not None and mt) else (" • Mem OK" if p.get("sd_ready") else " • No Mem")
                bat_v = p.get("battery_pct")
                bat_info = f" • {int(bat_v)}%{'⚡' if p.get('charging') else ''}" if bat_v is not None else ""
                combo.addItem(f"{pname} • {pssid} (CH{ch}{bat_info}{m_info})", pname)
                cid = str(p.get("chip_id") or "").strip().upper()
                if cid and chip_to_trk.get(cid) == trk.id and not matched_alias_port:
                    matched_alias_port = pname
            combo.setStyleSheet(
                "QComboBox { background-color: #101728; color: #e2e8f0; border: 1px solid #26395a; "
                "border-radius: 5px; padding: 2px 8px; font-size: 10px; font-weight: 600; }"
            )
            chosen_p = prev_ports.get(trk.id) or matched_alias_port
            if chosen_p:
                pidx = combo.findData(chosen_p)
                if pidx >= 0:
                    combo.setCurrentIndex(pidx)
            combo.currentIndexChanged.connect(lambda _i: self._update_batch_summary())
            self.routing_table.setCellWidget(idx, 2, combo)

            # Col 3: Unit Actions [Identify] [Rename]
            act_w = QWidget(self.routing_table)
            aw_lay = QHBoxLayout(act_w)
            aw_lay.setContentsMargins(2, 2, 2, 2)
            aw_lay.setSpacing(4)
            btn_id = QPushButton("Identify", act_w)
            btn_id.setIcon(make_ui_icon("target", 11, "#00e5ff"))
            btn_id.setIconSize(QSize(11, 11))
            btn_id.setFixedHeight(26)
            btn_id.setCursor(Qt.CursorShape.PointingHandCursor)
            btn_id.setToolTip("Kedipkan LED unit untuk verifikasi fisik")
            btn_id.setStyleSheet("QPushButton { background-color: #10192e; color: #38bdf8; border: 1px solid #284268; border-radius: 4px; padding: 2px 6px; font-size: 9.5px; font-weight: 700; } QPushButton:hover { border-color: #00e5ff; color: #ffffff; }")
            btn_id.clicked.connect(lambda _c=False, r_i=idx: self._identify_routing_row(r_i))
            aw_lay.addWidget(btn_id)

            btn_ren = QPushButton("", act_w)
            btn_ren.setIcon(make_ui_icon("edit", 11, "#c084fc"))
            btn_ren.setIconSize(QSize(11, 11))
            btn_ren.setFixedSize(26, 26)
            btn_ren.setCursor(Qt.CursorShape.PointingHandCursor)
            btn_ren.setToolTip("Ubah Nama Device / SSID unit ini")
            btn_ren.setStyleSheet("QPushButton { background-color: #15142b; border: 1px solid #4c2d7c; border-radius: 4px; } QPushButton:hover { border-color: #c084fc; }")
            btn_ren.clicked.connect(lambda _c=False, r_i=idx: self._rename_routing_row(r_i))
            aw_lay.addWidget(btn_ren)
            self.routing_table.setCellWidget(idx, 3, act_w)

            # Col 4: Individual Progress Bar & Speed Status
            prog_w = QWidget(self.routing_table)
            pw_lay = QVBoxLayout(prog_w)
            pw_lay.setContentsMargins(4, 3, 4, 3)
            pw_lay.setSpacing(2)
            pbar = QProgressBar(prog_w)
            pbar.setRange(0, 100)
            pbar.setValue(0)
            pbar.setTextVisible(False)
            pbar.setFixedHeight(8)
            pbar.setStyleSheet(
                "QProgressBar { background-color: #0b111e; border: 1px solid #1e2d48; border-radius: 4px; } "
                "QProgressBar::chunk { background: qlineargradient(x1:0,y1:0,x2:1,y2:0, stop:0 #06b6d4, stop:1 #a855f7); border-radius: 3px; }"
            )
            init_st = "Siap"
            exp_name = build_bank_bin_filename(trk, self.project.start_range, self.project.end_range, tgt_code_cur)
            if chosen_p and 0 <= b_idx_cur < 4:
                p_obj = next((p for p in hw_ports if p.get("port") == chosen_p), None)
                if p_obj:
                    from ..core.serial_uploader import format_bank_display_name
                    cur_bf = (p_obj.get("bank_files") or ["", "", "", ""])[b_idx_cur]
                    if cur_bf:
                        clean_bf = format_bank_display_name(cur_bf)
                        init_st = f"Bank: {clean_bf}" + (" (Sama)" if cur_bf.lower() == exp_name.lower() else "")
            lbl_st = QLabel(init_st, prog_w)
            lbl_st.setStyleSheet("color: #7c90ad; font-size: 9.5px; font-weight: 600;")
            pw_lay.addWidget(pbar)
            pw_lay.addWidget(lbl_st)
            self.routing_table.setCellWidget(idx, 4, prog_w)

            self._routing_rows.append({
                "idx": idx,
                "track": trk,
                "chk": chk,
                "combo": combo,
                "pbar": pbar,
                "lbl_status": lbl_st,
                "state": "idle",  # "idle" | "running" | "done" | "failed"
            })

        self._auto_match_routing_rows(force=False)
        self._update_batch_summary()
        self.routing_table.updateGeometries()

    def _auto_match_routing_rows(self, force: bool = False):
        """Auto-maps active tracks 1-to-1 to connected physical MixTrix controllers."""
        if not self._routing_rows:
            return
        hw_ports = [
            p for p in self._scanned_ports
            if is_registered_mixtrix_device(p) and not is_remote_controller_device(p)
        ]
        if not hw_ports:
            return
        used_ports = set()
        if not force:
            for r in self._routing_rows:
                cur = str(r["combo"].currentData() or "")
                if cur:
                    used_ports.add(cur)

        avail = [p for p in hw_ports if str(p.get("port")) not in used_ports]
        import re as _re_m
        for r in self._routing_rows:
            if not force and str(r["combo"].currentData() or ""):
                continue
            if not avail:
                if force:
                    r["combo"].setCurrentIndex(0)
                continue
            trk = r["track"]
            m_t = _re_m.search(r"(\d+)$", trk.name.strip())
            want_num = m_t.group(1) if m_t else ""
            want_lw = (trk.device_type == DeviceType.LEVIWAND)
            want_costume = (trk.device_type == DeviceType.COSTUME)
            want_umb_v1 = (trk.device_type == DeviceType.UMBRELLA_V1)
            chosen_p = None
            def _cand_matches_type(cand_dict) -> bool:
                ssid_u = str(cand_dict.get("ssid") or "").upper()
                dt_u = str(cand_dict.get("dev_type") or "").upper()
                f_bytes = int(cand_dict.get("frame_bytes") or 0)
                t_leds = int(cand_dict.get("total_leds") or 0)
                is_cand_lw = ("LEVI" in dt_u) or ("LEVI" in ssid_u)
                is_cand_cost = ("KOSTUM" in dt_u) or ("COSTUME" in dt_u) or ("KOSTUM" in ssid_u)
                is_cand_v1 = (
                    ("PAYUNG_V1" in dt_u) or ("UMBRELLA_V1" in dt_u) or dt_u.endswith("_V1")
                    or ("PAYUNGV1" in ssid_u) or ("PAYUNG_V1" in ssid_u) or ("PAYUNG V1" in ssid_u)
                    or (t_leds == UmbrellaV1DeviceConfig.TOTAL_LEDS)
                    or (f_bytes == UmbrellaV1DeviceConfig.BYTES_PER_FRAME)
                )
                return (
                    is_cand_lw == want_lw
                    and is_cand_cost == want_costume
                    and is_cand_v1 == want_umb_v1
                )

            for cand in avail:
                ssid_u = str(cand.get("ssid") or "").upper()
                if _cand_matches_type(cand) and want_num and (want_num in ssid_u or f"0{want_num}" in ssid_u):
                    chosen_p = cand
                    break
            if chosen_p is None:
                for cand in avail:
                    if _cand_matches_type(cand):
                        chosen_p = cand
                        break
            if chosen_p is None:
                chosen_p = avail[0]
            avail.remove(chosen_p)
            pidx = r["combo"].findData(str(chosen_p.get("port")))
            if pidx >= 0:
                r["combo"].blockSignals(True)
                r["combo"].setCurrentIndex(pidx)
                r["combo"].blockSignals(False)
        self._update_batch_summary()

    def _update_batch_summary(self):
        if not hasattr(self, "lbl_batch_summary"):
            return
        mapped = []
        port_counts: Dict[str, int] = {}
        for r in self._routing_rows:
            p = str(r["combo"].currentData() or "")
            if r["chk"].isChecked() and p:
                mapped.append((r, p))
                port_counts[p] = port_counts.get(p, 0) + 1
        dups = [p for p, c in port_counts.items() if c > 1]
        for r in self._routing_rows:
            p = str(r["combo"].currentData() or "")
            if p and p in dups and r["chk"].isChecked():
                r["combo"].setStyleSheet(
                    "QComboBox { background-color: #2b1d0c; color: #fde047; border: 1.5px solid #f59e0b; "
                    "border-radius: 5px; padding: 2px 8px; font-size: 10px; font-weight: 700; }"
                )
            else:
                r["combo"].setStyleSheet(
                    "QComboBox { background-color: #101728; color: #e2e8f0; border: 1px solid #26395a; "
                    "border-radius: 5px; padding: 2px 8px; font-size: 10px; font-weight: 600; }"
                )

        n_map = len(mapped)
        n_fail = sum(1 for r in self._routing_rows if r.get("state") == "failed")
        self.btn_batch_retry.setEnabled(n_fail > 0 and not bool(self._batch_usb_workers))
        self.btn_batch_usb_start.setEnabled(n_map > 0 and not bool(self._batch_usb_workers))

        dur = max(0.1, float(self.project.end_range) - float(self.project.start_range))
        mapped_trks = [r["track"] for r in self._routing_rows if r.get("combo") and r["combo"].currentData()]
        if mapped_trks:
            avg_bpf = sum(
                UmbrellaV1DeviceConfig.BYTES_PER_FRAME if t.device_type == DeviceType.UMBRELLA_V1 else (
                    CostumeDeviceConfig.BYTES_PER_FRAME if t.device_type == DeviceType.COSTUME else UmbrellaDeviceConfig.BYTES_PER_FRAME
                )
                for t in mapped_trks
            ) / float(len(mapped_trks))
        else:
            avg_bpf = 4056.0
        est_mb = (dur * max(1, int(self.project.fps)) * avg_bpf) / (1024.0 * 1024.0)
        if dups:
            self.lbl_batch_summary.setStyleSheet("color: #fbbf24; font-size: 10.5px; font-weight: 700;")
            self.lbl_batch_summary.setText(
                f"Peringatan: Port {', '.join(dups)} dipilih lebih dari 1 track! ({n_map} track ter-mapping • ~{est_mb:.1f} MB/unit -> {self.selected_target_code})"
            )
        elif n_map == 0:
            self.lbl_batch_summary.setStyleSheet("color: #94a3b8; font-size: 10.5px; font-weight: 600;")
            self.lbl_batch_summary.setText("Pilih Target Controller untuk tiap Materi Track di atas, lalu klik 'Batch Render USB'.")
        else:
            self.lbl_batch_summary.setStyleSheet("color: #38f6ff; font-size: 10.5px; font-weight: 600;")
            self.lbl_batch_summary.setText(
                f"Siap Batch USB: {n_map} controller terpilih → Target '{self.selected_target_code}' (~{est_mb:.1f} MB/unit • Auto-Optimal Streaming)"
            )

    def _identify_routing_row(self, row_idx: int):
        if not (0 <= row_idx < len(self._routing_rows)):
            return
        r = self._routing_rows[row_idx]
        p = str(r["combo"].currentData() or "")
        if not p:
            QMessageBox.information(self, "Identify Unit", "Pilih Target Controller pada baris ini terlebih dahulu.")
            return
        ok, msg = blink_identify_device(p)
        r["lbl_status"].setText(msg if ok else f"Err: {msg}")
        r["lbl_status"].setStyleSheet("color: #00e5ff; font-size: 9.5px; font-weight: 700;" if ok else "color: #f87171; font-size: 9.5px;")

    def _rename_routing_row(self, row_idx: int):
        if not (0 <= row_idx < len(self._routing_rows)):
            return
        r = self._routing_rows[row_idx]
        p = str(r["combo"].currentData() or "")
        if not p:
            QMessageBox.information(self, "Rename Unit", "Pilih Target Controller pada baris ini terlebih dahulu.")
            return
        cur_info = next((d for d in self._scanned_ports if str(d.get("port")) == p), {})
        cur_ssid = str(cur_info.get("ssid") or p)
        new_name, ok = QInputDialog.getText(self, "Ubah Nama Device / SSID", f"Nama baru untuk {p} (1–24 karakter):", text=cur_ssid)
        if not ok or not new_name.strip():
            return
        success, msg = set_device_ssid(p, new_name.strip())
        if success:
            QMessageBox.information(self, "Nama Diperbarui", msg)
            QTimer.singleShot(2200, self._scan_devices)
        else:
            QMessageBox.warning(self, "Gagal Ubah Nama", msg)

    def _on_test_sync_all_toggled(self, checked: bool):
        targets = {}
        tgt_code = self.selected_target_code or "bank1"
        for r in self._routing_rows:
            p = str(r["combo"].currentData() or "")
            if r["chk"].isChecked() and p and p not in targets:
                targets[p] = tgt_code
        if checked:
            if not targets:
                self.btn_test_sync_all.blockSignals(True)
                self.btn_test_sync_all.setChecked(False)
                self.btn_test_sync_all.blockSignals(False)
                QMessageBox.information(self, "Test Sync All", "Belum ada controller ter-mapping di tabel.")
                return
            self.btn_test_sync_all.setText("Stop Sync All")
            start_t = float(getattr(self.project, "start_range", 0.0) or 0.0)
            ok, msg = ControllerLiveSync.instance().sync_all_ports_once(targets, time_sec=start_t, is_playing=True, state_override=1)
            self.lbl_batch_summary.setText(msg)
        else:
            self.btn_test_sync_all.setText("Test Sync All")
            ControllerLiveSync.instance().stop_playback(release_after=True)
            self.lbl_batch_summary.setText("Test Sync All dihentikan (controller otomatis masuk mode hemat baterai saat idle).")

    def _on_clear_bank_all_clicked(self):
        tgt_code = self.selected_target_code or "bank1"
        ports = []
        for r in self._routing_rows:
            p = str(r["combo"].currentData() or "")
            if r["chk"].isChecked() and p and p not in ports:
                ports.append(p)
        if not ports:
            ports = [str(p.get("port")) for p in self._scanned_ports if p.get("is_trzk") and p.get("port")]
        if not ports:
            QMessageBox.information(self, "Clear Bank All", "Tidak ada controller terhubung.")
            return
        reply = QMessageBox.question(
            self,
            "Konfirmasi Clear Bank All",
            f"Kosongkan isi '{tgt_code}' di SEMUA {len(ports)} controller terpilih ({', '.join(ports)})?",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
            QMessageBox.StandardButton.No,
        )
        if reply != QMessageBox.StandardButton.Yes:
            return
        ok_cnt = 0
        for p in ports:
            ok, _ = UploadWorker.clear_bank(p, tgt_code, simulate=(p == "SIMULATION"))
            if ok:
                ok_cnt += 1
        self.lbl_batch_summary.setStyleSheet("color: #00e676; font-size: 10.5px; font-weight: 700;")
        self.lbl_batch_summary.setText(f"Clear Bank All selesai: {ok_cnt}/{len(ports)} controller dikosongkan pada '{tgt_code}'.")
        self._scan_devices()

    def _start_batch_usb_render(self, retry_only: bool = False):
        if self._batch_usb_workers:
            return
        if self.btn_test_sync_all.isChecked():
            self.btn_test_sync_all.setChecked(False)

        jobs = []
        seen_ports = set()
        for r in self._routing_rows:
            if not r["chk"].isChecked():
                continue
            if retry_only and r.get("state") != "failed":
                continue
            port_name = str(r["combo"].currentData() or "")
            if not port_name:
                continue
            if port_name in seen_ports:
                QMessageBox.warning(self, "Konflik Port USB", f"Port '{port_name}' dipakai dua track sekaligus. Pilih port unik per track.")
                return
            seen_ports.add(port_name)
            jobs.append((r, port_name))

        if not jobs:
            QMessageBox.information(self, "Batch Render USB", "Tidak ada baris yang siap dirender.")
            return

        win = self.parent()
        if win:
            if hasattr(win, "stop"):
                win.stop()
            if hasattr(win, "usb_poll_timer"):
                win.usb_poll_timer.stop()

        start_t = float(self.project.start_range)
        end_t = float(self.project.end_range)
        fps = int(self.project.fps)
        mode_idx = self.combo_leviwand_mode.currentIndex() if hasattr(self, "combo_leviwand_mode") else 0
        power_cap = float(self.combo_power_cap.currentData() or 1.0) if hasattr(self, "combo_power_cap") else 1.0
        global_br = min(float(getattr(win, "global_brightness", 1.0) if win else 1.0), power_cap)
        master_fx = list(getattr(self.project, "master_fx_clips", []) or [])
        tgt_code = self.selected_target_code or "bank1"

        self.btn_batch_usb_start.setEnabled(False)
        self.btn_batch_retry.setEnabled(False)
        self.btn_clear_bank_all.setEnabled(False)
        self.btn_batch_scan.setEnabled(False)
        self.btn_batch_cancel.setVisible(True)
        self.lbl_batch_summary.setStyleSheet("color: #38bdf8; font-size: 10.5px; font-weight: 700;")
        self.lbl_batch_summary.setText(f"Menjalankan Batch USB ke {len(jobs)} controller ke '{tgt_code}'...")

        for rw in self._retired_batch_workers:
            if rw.isRunning():
                rw.wait(1000)
        self._retired_batch_workers.clear()

        # Persist Chip ID -> Track routing memory so COM port swaps remember each device
        try:
            qs = QSettings("Mixtrix", "Composer")
            cur_map = json.loads(str(qs.value("routing/chip_id_to_track", "{}") or "{}"))
            if not isinstance(cur_map, dict):
                cur_map = {}
            for r, port_name in jobs:
                p_obj = next((p for p in self._scanned_ports if p.get("port") == port_name), None)
                cid = str(p_obj.get("chip_id") or "").strip().upper() if p_obj else ""
                if cid:
                    cur_map[cid] = r["track"].id
            qs.setValue("routing/chip_id_to_track", json.dumps(cur_map))
        except Exception:
            pass

        for r, port_name in jobs:
            r_idx = r["idx"]
            r["state"] = "running"
            r["pbar"].setValue(0)
            r["lbl_status"].setStyleSheet("color: #38bdf8; font-size: 9.5px; font-weight: 600;")
            r["lbl_status"].setText("Menunggu giliran decode RAM...")
            w = RenderAndUploadWorker(
                track=r["track"],
                start_t=start_t,
                end_t=end_t,
                fps=fps,
                target_code=tgt_code,
                port_name=port_name,
                mode_idx=mode_idx,
                simulate=(bool(self._batch_usb_simulate) or port_name == "SIMULATION"),
                global_brightness=global_br,
                master_fx_clips=master_fx,
            )
            w.progress.connect(lambda curr, tot, pct, kbps, st, ri=r_idx: self._on_batch_row_progress(ri, pct, kbps, st))
            w.finished.connect(lambda ok, msg, ri=r_idx: self._on_batch_row_finished(ri, ok, msg))
            self._batch_usb_workers[r_idx] = w
            w.start()

    def _on_batch_row_progress(self, row_idx: int, pct: float, kbps: float, status: str):
        if 0 <= row_idx < len(self._routing_rows):
            r = self._routing_rows[row_idx]
            r["pbar"].setValue(max(0, min(100, int(round(pct)))))
            spd = f"{kbps / 1024.0:.1f} MB/s" if kbps >= 1024.0 else f"{kbps:.0f} KB/s"
            r["lbl_status"].setText(f"{int(round(pct))}% • {spd} • {status[:32]}")

    def _on_batch_row_finished(self, row_idx: int, success: bool, message: str):
        w = self._batch_usb_workers.pop(row_idx, None)
        up_fname = getattr(w, "uploaded_filename", "") if w is not None else ""
        up_port = getattr(w, "port_name", "") if w is not None else ""
        up_code = getattr(w, "target_code", self.selected_target_code) if w is not None else self.selected_target_code
        if w is not None:
            w.wait(1000)
            self._retired_batch_workers.append(w)
        if 0 <= row_idx < len(self._routing_rows):
            r = self._routing_rows[row_idx]
            if success:
                r["state"] = "done"
                r["pbar"].setValue(100)
                from ..core.serial_uploader import format_bank_display_name
                r["lbl_status"].setStyleSheet("color: #00e676; font-size: 9.5px; font-weight: 700;")
                r["lbl_status"].setText(f"Selesai ({format_bank_display_name(up_fname) or 'Memory OK'})")
                b_idx = next((b["bank_idx"] for b in self.BANK_TARGETS if b["code"] == up_code), -1)
                if b_idx >= 0 and up_port:
                    final_fn = up_fname or f"{up_code}.bin"
                    for pd in self._scanned_ports:
                        if pd.get("port") == up_port:
                            pd.setdefault("bank_counts", [0, 0, 0, 0])[b_idx] = 1
                            pd.setdefault("bank_files", ["", "", "", ""])[b_idx] = final_fn
                            if self.selected_port == up_port:
                                self._populate_banks(pd.get("bank_counts"), pd.get("bank_files"))
                            break
                    mw = self.parent()
                    if mw is not None and up_port != "SIMULATION":
                        v_map = getattr(mw, "_verified_trzk_ports", None)
                        if isinstance(v_map, dict) and up_port in v_map:
                            v_map[up_port].setdefault("bank_counts", [0, 0, 0, 0])[b_idx] = 1
                            v_map[up_port].setdefault("bank_files", ["", "", "", ""])[b_idx] = final_fn
                        bc_map = getattr(mw, "_port_bank_counts", None)
                        if isinstance(bc_map, dict):
                            bc_map.setdefault(up_port, [0, 0, 0, 0])[b_idx] = 1
                        self._sync_bento_status_bar(mw)
            else:
                r["state"] = "failed"
                r["lbl_status"].setStyleSheet("color: #ff5252; font-size: 9.5px; font-weight: 700;")
                r["lbl_status"].setText(f"Gagal: {message[:42]}")

        if not self._batch_usb_workers:
            self.btn_batch_cancel.setVisible(False)
            self.btn_clear_bank_all.setEnabled(True)
            self.btn_batch_scan.setEnabled(True)
            win = self.parent()
            if win and hasattr(win, "usb_poll_timer") and not win.usb_poll_timer.isActive():
                win.usb_poll_timer.start()
            done_c = sum(1 for r in self._routing_rows if r.get("state") == "done")
            fail_c = sum(1 for r in self._routing_rows if r.get("state") == "failed")
            if fail_c > 0:
                self.lbl_batch_summary.setStyleSheet("color: #ffab00; font-size: 10.5px; font-weight: 700;")
                self.lbl_batch_summary.setText(f"Batch USB selesai sebagian: {done_c} sukses, {fail_c} gagal — klik 'Retry Failed' untuk mengulang yang gagal.")
            else:
                self.lbl_batch_summary.setStyleSheet("color: #00e676; font-size: 10.5px; font-weight: 700;")
                self.lbl_batch_summary.setText(f"Batch USB Sukses! {done_c} controller selesai dirender & ditransfer ke Memory.")
            self._update_batch_summary()

    def _cancel_batch_usb_render(self):
        for w in list(self._batch_usb_workers.values()):
            w.is_aborted = True
            if getattr(w, "active_upload_worker", None):
                w.active_upload_worker.cancel()
        self.lbl_batch_summary.setText("Membatalkan transfer Batch USB...")

    def _run_preflight_check(self) -> dict:
        """Content-aware Pre-Flight check: samples real timeline frames, enforces firmware 5.5A cap, & checks Memory/battery."""
        start_t = float(getattr(self.project, "start_range", 0.0) or 0.0)
        end_t = max(start_t + 0.1, float(getattr(self.project, "end_range", 30.0) or 30.0))
        dur = end_t - start_t
        fps = max(1, int(getattr(self.project, "fps", 25) or 25))
        num_frames = max(1, int(round(dur * fps)))

        primary_trk = self.selected_track
        if primary_trk is None:
            active_trks = [t for t in self.project.tracks if not getattr(t, "muted", False)]
            primary_trk = active_trks[0] if active_trks else (self.project.tracks[0] if self.project.tracks else None)
        tracks_to_check = [self.selected_track] if self.selected_track is not None else [t for t in self.project.tracks if not getattr(t, "muted", False)]
        missing_media = []
        for trk in tracks_to_check:
            if trk is None:
                continue
            for c in trk.clips:
                if c.end_time < start_t or c.start_time > end_t:
                    continue
                ap = getattr(c, "asset_path", "") or ""
                at = getattr(c, "asset_type", "") or ""
                if at in ("image", "video", "animation") and ap and not ap.startswith("proc://"):
                    if not os.path.exists(ap):
                        missing_media.append(f"{trk.name}: {os.path.basename(ap)}")

        is_lw = bool(primary_trk and primary_trk.device_type == DeviceType.LEVIWAND)
        is_cost = bool(primary_trk and primary_trk.device_type == DeviceType.COSTUME)
        mode_idx = self.combo_leviwand_mode.currentIndex() if hasattr(self, "combo_leviwand_mode") else 0
        is_umb_v1 = bool(primary_trk and primary_trk.device_type == DeviceType.UMBRELLA_V1)
        if is_lw:
            bytes_per_frame = 41760 if mode_idx == 0 else 20880
        elif is_cost:
            bytes_per_frame = CostumeDeviceConfig.BYTES_PER_FRAME
        elif is_umb_v1:
            bytes_per_frame = UmbrellaV1DeviceConfig.BYTES_PER_FRAME
        else:
            bytes_per_frame = UmbrellaDeviceConfig.BYTES_PER_FRAME
        est_mb = (num_frames * bytes_per_frame) / (1024.0 * 1024.0)

        win = self.parent()
        global_br = float(getattr(win, "global_brightness", 1.0) if win else 1.0)
        power_cap = float(self.combo_power_cap.currentData() or 1.0) if hasattr(self, "combo_power_cap") else 1.0
        eff_br = max(0.05, min(global_br, power_cap))

        if is_lw:
            led_count = 144
            hw_cap_led_amps = 2.5
        elif is_cost:
            led_count = CostumeDeviceConfig.TOTAL_LEDS
            hw_cap_led_amps = 3.5
        elif is_umb_v1:
            led_count = UmbrellaV1DeviceConfig.TOTAL_LEDS
            hw_cap_led_amps = 5.5
        else:
            led_count = 1352
            hw_cap_led_amps = 5.5  # Sesuai MAX_POWER_MILLIAMPS firmware (5.5A @ 5V pada Payung)
        base_idle_amps = round((led_count * 0.00055) + (0.10 if is_lw else 0.12), 2)

        master_fx = [fx for fx in (getattr(self.project, "master_fx_clips", None) or []) if fx.end_time >= start_t and fx.start_time <= end_t]
        clip_sig = tuple(
            (
                c.id,
                round(float(c.start_time), 2),
                round(float(c.end_time), 2),
                c.asset_type,
                c.asset_path,
                round(float(getattr(c, "brightness", 1.0)), 2),
                round(float(getattr(c, "gamma", 2.2)), 2),
                tuple(getattr(c, "canvas_crop", None) or ()),
            )
            for c in (primary_trk.clips if primary_trk else [])
            if c.end_time >= start_t and c.start_time <= end_t
        )
        mfx_sig = tuple((fx.id, fx.fx_type, round(float(fx.intensity), 2)) for fx in master_fx)
        cache_key = (
            getattr(primary_trk, "id", None),
            round(start_t, 2),
            round(end_t, 2),
            round(eff_br, 3),
            is_lw,
            clip_sig,
            mfx_sig,
        )
        cached_pw = self._preflight_cache.get(cache_key)
        if cached_pw is not None:
            avg_amps = cached_pw["avg_amps"]
            peak_amps = cached_pw["peak_amps"]
            avg_duty = cached_pw["avg_duty"]
            sampled_n = cached_pw["sampled_n"]
        else:
            sampled_currents = []
            sampled_duties = []
            n_samp = min(20, max(4, num_frames))
            if primary_trk is None:
                sampled_currents = [base_idle_amps]
                sampled_duties = [0.0]
            else:
                primary_trk.project = self.project
                for si in range(n_samp):
                    ts = start_t + ((si + 0.5) / float(n_samp)) * dur
                    ac = [c for c in primary_trk.clips if c.start_time <= ts <= c.end_time]
                    mfx_at = [fx for fx in master_fx if fx.start_time <= ts <= fx.end_time]
                    if not ac and not mfx_at:
                        sampled_currents.append(base_idle_amps)
                        sampled_duties.append(0.0)
                        continue
                    try:
                        if ac:
                            img = FrameProcessor.sample_track_visual(primary_trk, ts)
                        else:
                            img = np.zeros((60, 120, 3), dtype=np.uint8)
                        if img is None:
                            img = np.zeros((60, 120, 3), dtype=np.uint8)
                        if mfx_at:
                            fx_img = FrameProcessor.apply_master_fx(img, mfx_at, ts)
                            if fx_img is not None:
                                img = fx_img
                        c0 = ac[0] if ac else None
                        clip_br = float(getattr(c0, "brightness", 1.0)) if c0 is not None else 1.0
                        clip_gm = max(0.4, float(getattr(c0, "gamma", 2.2))) if c0 is not None else 2.2
                        lin = (np.asarray(img, dtype=np.float32) / 255.0) ** clip_gm
                        mean_rgb = float(np.mean(lin)) * max(0.0, clip_br) * eff_br
                        mean_rgb = max(0.0, min(1.0, mean_rgb))
                    except Exception:
                        mean_rgb = 0.28 * eff_br
                    raw_led_a = led_count * 0.042 * mean_rgb
                    capped_led_a = min(hw_cap_led_amps, raw_led_a)
                    sampled_currents.append(base_idle_amps + capped_led_a)
                    sampled_duties.append(mean_rgb)
            avg_amps = round(float(np.mean(sampled_currents)), 2)
            peak_amps = round(float(np.max(sampled_currents)), 2)
            avg_duty = round(float(np.mean(sampled_duties)) * 100.0, 1)
            sampled_n = len(sampled_currents)
            if len(self._preflight_cache) > 64:
                self._preflight_cache.clear()
            self._preflight_cache[cache_key] = {
                "avg_amps": avg_amps,
                "peak_amps": peak_amps,
                "avg_duty": avg_duty,
                "sampled_n": sampled_n,
            }

        # Real 1S 21700 battery pack runtime (4800mAh @3.7V * ~85% boost eff => ~3.02Ah @5V down to 5% cutoff)
        full_5v_ah = 0.95 if is_lw else 3.02
        bat_pct = self.selected_device_info.get("battery_pct") if isinstance(self.selected_device_info, dict) else None
        usable_frac = max(0.03, (float(bat_pct) - 5.0) / 95.0) if (bat_pct is not None and bat_pct > 0) else 1.0
        est_mins = int(round(((full_5v_ah * usable_frac) / max(0.18, avg_amps)) * 60.0))
        runtime_str = f"{est_mins // 60}j {est_mins % 60}m" if est_mins >= 60 else f"{est_mins} mnt"

        mem_free_mb = self.selected_device_info.get("mem_free_mb") if isinstance(self.selected_device_info, dict) else None
        mem_insufficient = bool(mem_free_mb is not None and float(mem_free_mb) > 0 and (est_mb + 1.0) > float(mem_free_mb))

        return {
            "missing": missing_media,
            "num_frames": num_frames,
            "dur": dur,
            "est_mb": est_mb,
            "eff_br": eff_br,
            "avg_amps": avg_amps,
            "peak_amps": peak_amps,
            "avg_duty": avg_duty,
            "sampled_n": sampled_n,
            "bat_pct": bat_pct,
            "mem_free_mb": mem_free_mb,
            "mem_insufficient": mem_insufficient,
            "runtime_str": runtime_str,
        }

    def _update_preflight_summary(self):
        if not hasattr(self, "lbl_preflight"):
            return
        pf = self._run_preflight_check()
        bat_note = f" @Bat {pf['bat_pct']}%" if pf.get("bat_pct") is not None else " @21700 Full"
        self.lbl_preflight.setToolTip(
            f"Pre-Flight Content-Aware ({pf['sampled_n']} sample frame di Range Pink):\n"
            f"• Rata-rata kecerahan isi materi: {pf['avg_duty']:.1f}% (Cap {int(round(pf['eff_br']*100))}%)\n"
            f"• Arus rata-rata: {pf['avg_amps']}A | Puncak: {pf['peak_amps']}A (dilimit hardware 5.5A LED)\n"
            f"• Estimasi ukuran materi: {pf['est_mb']:.2f} MB | Runtime baterai 21700{bat_note}: ~{pf['runtime_str']}"
        )
        if pf.get("mem_insufficient"):
            self.lbl_preflight.setStyleSheet("color: #ff5252; font-size: 10px; font-weight: 700;")
            self.lbl_preflight.setText(
                f"⚠ Memory Kurang: butuh ~{pf['est_mb']:.1f} MB (sisa {int(pf['mem_free_mb'])} MB) • "
                f"Arus ~{pf['avg_amps']}A (Bat{bat_note}: ~{pf['runtime_str']})"
            )
        elif pf["missing"]:
            sample = ", ".join(pf["missing"][:2])
            extra = f" (+{len(pf['missing']) - 2} lagi)" if len(pf["missing"]) > 2 else ""
            self.lbl_preflight.setStyleSheet("color: #ffab00; font-size: 10px; font-weight: 600;")
            self.lbl_preflight.setText(
                f"⚠ Pre-Flight: {len(pf['missing'])} media hilang ({sample}{extra}) • "
                f"Est. materi {pf['est_mb']:.1f} MB • Arus ~{pf['avg_amps']}A (~{pf['runtime_str']})"
            )
        else:
            self.lbl_preflight.setStyleSheet("color: #4ade80; font-size: 10px; font-weight: 600;")
            self.lbl_preflight.setText(
                f"✓ Pre-Flight OK ({pf['dur']:.1f}s / {pf['num_frames']}f) • "
                f"Materi ~{pf['est_mb']:.1f} MB • ~{pf['avg_amps']}A (Peak {pf['peak_amps']}A • {pf['runtime_str']}{bat_note})"
            )

    def _start_upload(self):
        if not self.selected_port:
            QMessageBox.warning(self, "No Device", "Hubungkan MixTrix Controller via USB terlebih dahulu.")
            return
        if not self.selected_track:
            QMessageBox.warning(self, "Render", "Pilih device terlebih dahulu.")
            return

        if not self.chk_active.isChecked():
            QMessageBox.warning(self, "Render", "Device tidak aktif (centang checkbox 'Active').")
            return

        pf = self._run_preflight_check()
        if pf.get("mem_insufficient"):
            ans_mem = QMessageBox.warning(
                self,
                "Pre-Flight Warning — Kapasitas Memory Tidak Cukup",
                f"Estimasi ukuran materi (~{pf['est_mb']:.1f} MB) melebihi sisa Memory controller ({int(pf['mem_free_mb'])} MB).\n\n"
                f"Tetap lanjutkan render?",
                QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
                QMessageBox.StandardButton.No,
            )
            if ans_mem != QMessageBox.StandardButton.Yes:
                return
        if pf["missing"]:
            ans = QMessageBox.warning(
                self,
                "Pre-Flight Warning — Media Hilang",
                f"Ditemukan {len(pf['missing'])} file media tidak ditemukan:\n• " + "\n• ".join(pf["missing"][:5]) +
                "\n\nLanjutkan render (bagian media hilang akan menjadi gelap/hitam)?",
                QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
                QMessageBox.StandardButton.No,
            )
            if ans != QMessageBox.StandardButton.Yes:
                return

        start_t = self.project.start_range
        end_t = self.project.end_range
        fps = self.project.fps
        num_frames = max(1, int(round((end_t - start_t) * fps)))

        # Freeze composer during render & upload to dedicate 100% CPU/RAM
        win = self.parent()
        if win:
            if hasattr(win, "stop"):
                win.stop()
            if hasattr(win, "playback_timer"):
                win.playback_timer.stop()
            if hasattr(win, "usb_poll_timer"):
                win.usb_poll_timer.stop()
            if hasattr(win, "audio_player"):
                try:
                    win.audio_player.pause()
                except Exception:
                    pass
            if hasattr(win, "video_panel"):
                try:
                    win.video_panel.pause()
                except Exception:
                    pass
            for attr in ("timeline_view", "asset_library", "inspector", "timeline_toolbar", "top_menu"):
                w = getattr(win, attr, None)
                if w:
                    w.setEnabled(False)

        self.lbl_upload_status.setText(f"Merender {num_frames} frame di memori (RAM)...")
        self.progress_bar.setVisible(True)
        self.progress_bar.setValue(0)
        self.btn_execute_upload.setEnabled(False)
        self.btn_delete_bank.setEnabled(False)
        self.btn_cancel_upload.setVisible(True)
        self.btn_cancel_upload.setEnabled(True)

        mode_idx = self.combo_leviwand_mode.currentIndex()

        power_cap = float(self.combo_power_cap.currentData() or 1.0) if hasattr(self, "combo_power_cap") else 1.0
        global_br = min(float(getattr(win, "global_brightness", 1.0) if win else 1.0), power_cap)
        self.render_worker = RenderAndUploadWorker(
            track=self.selected_track,
            start_t=start_t,
            end_t=end_t,
            fps=fps,
            target_code=self.selected_target_code,
            port_name=self.selected_port,
            mode_idx=mode_idx,
            simulate=False,
            global_brightness=global_br,
            master_fx_clips=getattr(self.project, "master_fx_clips", []),
        )
        self.render_worker.progress.connect(self._on_upload_progress)
        self.render_worker.finished.connect(self._on_upload_finished)
        self.render_worker.start()

    def _cancel_upload(self):
        if hasattr(self, "render_worker") and self.render_worker and self.render_worker.isRunning():
            self.render_worker.is_aborted = True
            if hasattr(self.render_worker, "active_upload_worker") and self.render_worker.active_upload_worker:
                self.render_worker.active_upload_worker.cancel()
            self.lbl_upload_status.setText("Membatalkan proses render & upload...")
            self.btn_cancel_upload.setEnabled(False)

    def _on_upload_progress(self, curr_bytes: int, total_bytes: int, pct: float, kbps: float, status: str):
        self.progress_bar.setValue(int(pct))
        speed_str = f"{kbps / 1024.0:.2f} MB/s" if kbps >= 1024.0 else f"{kbps:.1f} KB/s"
        self.lbl_upload_status.setText(f"{status} • {speed_str}")

    def _on_upload_finished(self, success: bool, message: str):
        # Restore composer UI and timers
        win = self.parent()
        if win:
            for attr in ("timeline_view", "asset_library", "inspector", "timeline_toolbar", "top_menu"):
                w = getattr(win, attr, None)
                if w:
                    w.setEnabled(True)
            if hasattr(win, "usb_poll_timer") and not win.usb_poll_timer.isActive():
                win.usb_poll_timer.start()

        self.btn_execute_upload.setEnabled(True)
        self.btn_delete_bank.setEnabled(True)
        self.btn_cancel_upload.setVisible(False)
        self.btn_cancel_upload.setEnabled(True)
        self.progress_bar.setVisible(False)
        self.lbl_upload_status.setText(message)
        if success:
            up_fname = getattr(self.render_worker, "uploaded_filename", "") or build_bank_bin_filename(
                self.selected_track, self.project.start_range, self.project.end_range, self.selected_target_code
            )
            # Overwrite logic: 1 bank cmn bisa 1 file
            if self.selected_device_info and "bank_counts" in self.selected_device_info:
                for b_info in self.BANK_TARGETS:
                    if b_info["code"] == self.selected_target_code and b_info["bank_idx"] >= 0:
                        idx = b_info["bank_idx"]
                        if idx < len(self.selected_device_info["bank_counts"]):
                            self.selected_device_info["bank_counts"][idx] = 1
                        bf_list = self.selected_device_info.setdefault("bank_files", ["", "", "", ""])
                        if idx < len(bf_list):
                            bf_list[idx] = up_fname
                self._populate_banks(self.selected_device_info.get("bank_counts"), self.selected_device_info.get("bank_files"))
                if win and self.selected_port and self.selected_port != "SIMULATION":
                    v_map = getattr(win, "_verified_trzk_ports", None)
                    if isinstance(v_map, dict) and self.selected_port in v_map:
                        v_map[self.selected_port]["bank_counts"] = list(self.selected_device_info["bank_counts"])
                        v_map[self.selected_port]["bank_files"] = list(self.selected_device_info.get("bank_files", ["", "", "", ""]))
                    if hasattr(win, "_port_bank_counts"):
                        win._port_bank_counts[self.selected_port] = list(self.selected_device_info["bank_counts"])
                    if hasattr(win, "timeline_toolbar"):
                        win.timeline_toolbar.set_bank_play_state(True, win._port_bank_counts[self.selected_port])
                    self._sync_bento_status_bar(win)

            QMessageBox.information(
                self, "Render ke Memory Berhasil",
                f"{message}\n\nFile '{up_fname}' di Memory folder /animasi/{self.selected_target_code}/ berhasil disimpan (1 file aktif)."
            )
        else:
            QMessageBox.critical(self, "Render ke Controller Gagal", message)

    def showEvent(self, event):
        super().showEvent(event)
        if self.parent():
            self.setGeometry(self.parent().rect())

    def mousePressEvent(self, event):
        # Click outside main card to dismiss modal (Requirement 1 - Part 2)
        if hasattr(self, "card"):
            card_geo = self.card.geometry()
            pos = event.position().toPoint()
            if not card_geo.contains(pos):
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

    def _start_batch_render(self):
        any_solo = any(getattr(t, "solo", False) for t in self.project.tracks)
        active_tracks = [
            t for t in self.project.tracks
            if not getattr(t, "muted", False) and (not any_solo or getattr(t, "solo", False))
        ]
        if not active_tracks:
            QMessageBox.warning(self, "Batch Render", "Tidak ada device yang aktif di timeline.")
            return

        from ..core.path_utils import get_last_dialog_dir, remember_dialog_dir
        out_dir = QFileDialog.getExistingDirectory(
            self, "Pilih Folder Tujuan Export Materi (atau Root Memory Controller)", get_last_dialog_dir("export")
        )
        if not out_dir:
            return
        remember_dialog_dir(out_dir, "export")

        start_t = self.project.start_range
        end_t = self.project.end_range
        fps = self.project.fps
        win = self.parent()
        power_cap = float(self.combo_power_cap.currentData() or 1.0) if hasattr(self, "combo_power_cap") else 1.0
        global_br = min(float(getattr(win, "global_brightness", 1.0) if win else 1.0), power_cap)
        target_code = self.selected_target_code or "bank1"
        master_fx = list(getattr(self.project, "master_fx_clips", []) or [])

        self.progress_bar.setVisible(True)
        self.progress_bar.setValue(0)
        self.btn_execute_upload.setEnabled(False)
        self.btn_batch_render.setEnabled(False)
        self.btn_delete_bank.setEnabled(False)
        self.lbl_upload_status.setText(f"Batch Render {len(active_tracks)} device ke {out_dir}...")

        proj_ref = self.project

        class _BatchWorker(QThread):
            prog = Signal(int, str)
            done = Signal(bool, str)

            def __init__(self, tracks, dest, st, en, f_fps, t_code, g_br, mfx):
                super().__init__()
                self.tracks = tracks
                self.dest = dest
                self.st = st
                self.en = en
                self.fps = f_fps
                self.t_code = t_code
                self.g_br = g_br
                self.master_fx_clips = mfx
                self.is_aborted = False

            def run(self):
                n_tracks = len(self.tracks)
                num_frames = max(1, int(round((self.en - self.st) * self.fps)))
                saved_paths = []
                try:
                    for t_idx, tr in enumerate(self.tracks):
                        if self.is_aborted:
                            self.done.emit(False, "Batch render dibatalkan.")
                            return
                        safe_dev = "".join(c if (c.isalnum() or c in "-_ ") else "_" for c in tr.name).strip() or f"Device_{t_idx+1}"
                        dev_dir = os.path.join(self.dest, safe_dev)
                        os.makedirs(dev_dir, exist_ok=True)
                        out_file = os.path.join(dev_dir, build_bank_bin_filename(tr, self.st, self.en, self.t_code))

                        is_umb = (tr.device_type == DeviceType.UMBRELLA)
                        is_umb_v1 = (tr.device_type == DeviceType.UMBRELLA_V1)
                        is_cost = (tr.device_type == DeviceType.COSTUME)
                        tr.project = proj_ref
                        buf = bytearray()
                        for fi in range(num_frames):
                            if self.is_aborted:
                                self.done.emit(False, "Batch render dibatalkan.")
                                return
                            t_sec = self.st + (fi / float(self.fps))
                            active_c = next((c for c in tr.clips if c.start_time <= t_sec <= c.end_time), None)
                            clip_gamma = float(getattr(active_c, "gamma", 2.2) or 2.2) if active_c else 2.2
                            clip_br = (float(getattr(active_c, "brightness", 1.0)) if active_c else 1.0) * self.g_br
                            frame_rgb = FrameProcessor.sample_track_visual(tr, t_sec)
                            if self.master_fx_clips:
                                frame_rgb = FrameProcessor.apply_master_fx(frame_rgb, self.master_fx_clips, t_sec)
                            if frame_rgb is None:
                                frame_rgb = np.zeros((200, 400, 3), dtype=np.uint8)
                            if is_umb:
                                pres_sq_b = bool(active_c and getattr(active_c, "asset_type", "") in ("video", "image"))
                                raw_b, _ = FrameProcessor.sample_umbrella_frame(
                                    frame_rgb, gamma_val=clip_gamma, brightness=clip_br, return_bytes=True, return_colors=False,
                                    preserve_square_aspect=pres_sq_b,
                                )
                                buf.extend(raw_b)
                            elif is_umb_v1:
                                pres_sq_b = bool(active_c and getattr(active_c, "asset_type", "") in ("video", "image"))
                                raw_b, _ = FrameProcessor.sample_umbrella_v1_frame(
                                    frame_rgb, gamma_val=clip_gamma, brightness=clip_br, return_bytes=True, return_colors=False,
                                    preserve_square_aspect=pres_sq_b,
                                )
                                buf.extend(raw_b)
                            elif is_cost:
                                raw_b, _ = FrameProcessor.sample_costume_frame(
                                    frame_rgb, gamma_val=clip_gamma, brightness=clip_br, return_bytes=True, return_colors=False
                                )
                                buf.extend(raw_b)
                            else:
                                raw_b = FrameProcessor.sample_leviwand_dual_format(
                                    frame_rgb, gamma_val=clip_gamma, brightness=clip_br
                                )
                                buf.extend(raw_b)
                            if fi % 5 == 0 or fi == num_frames - 1:
                                overall = int(((t_idx + (fi + 1) / float(num_frames)) / float(n_tracks)) * 100)
                                self.prog.emit(overall, f"Batch {t_idx+1}/{n_tracks}: {tr.name} ({fi+1}/{num_frames} fr)")

                        with open(out_file, "wb") as f:
                            f.write(buf)
                        saved_paths.append(out_file)

                    self.done.emit(True, f"Batch Render selesai! {len(saved_paths)} file materi berhasil disimpan ke:\n{self.dest}")
                except Exception as exc:
                    self.done.emit(False, f"Batch Render gagal: {exc}")

        self._batch_worker = _BatchWorker(active_tracks, out_dir, start_t, end_t, fps, target_code, global_br, master_fx)
        self._batch_worker.prog.connect(lambda p, m: (self.progress_bar.setValue(p), self.lbl_upload_status.setText(m)))
        self._batch_worker.done.connect(self._on_batch_finished)
        self._batch_worker.start()

    def _on_batch_finished(self, ok: bool, msg: str):
        self.btn_execute_upload.setEnabled(True)
        self.btn_batch_render.setEnabled(True)
        self.btn_delete_bank.setEnabled(True)
        if ok:
            self.progress_bar.setValue(100)
            self.lbl_upload_status.setText("Batch Render selesai!")
            QMessageBox.information(self, "Batch Render Sukses", msg)
        else:
            self.lbl_upload_status.setText("Batch Render dibatalkan / gagal.")
            QMessageBox.warning(self, "Batch Render", msg)

    def keyPressEvent(self, event):
        # Esc to dismiss modal (Requirement 1 - Part 2)
        if event.key() == Qt.Key.Key_Escape:
            self.reject()
            return
        super().keyPressEvent(event)

    def reject(self):
        if hasattr(self, "btn_test_sync_all") and self.btn_test_sync_all.isChecked():
            ControllerLiveSync.instance().stop_playback(release_after=True)
        if hasattr(self, "_batch_usb_workers") and self._batch_usb_workers:
            self._cancel_batch_usb_render()
            for w in list(self._batch_usb_workers.values()):
                w.wait(1000)
        for rw in getattr(self, "_retired_batch_workers", []):
            if rw.isRunning():
                rw.wait(1000)
        if hasattr(self, "_retired_batch_workers"):
            self._retired_batch_workers.clear()
        if hasattr(self, "render_worker") and self.render_worker and self.render_worker.isRunning():
            self._cancel_upload()
            self.render_worker.wait(1000)
        if hasattr(self, "_batch_worker") and self._batch_worker and self._batch_worker.isRunning():
            self._batch_worker.is_aborted = True
            self._batch_worker.wait(1000)
        win = self.parent()
        if win:
            for attr in ("timeline_view", "asset_library", "inspector", "timeline_toolbar", "top_menu"):
                w = getattr(win, attr, None)
                if w:
                    w.setEnabled(True)
            if hasattr(win, "usb_poll_timer") and not win.usb_poll_timer.isActive():
                win.usb_poll_timer.start()
        super().reject()

    def closeEvent(self, event):
        self.reject()
        super().closeEvent(event)
