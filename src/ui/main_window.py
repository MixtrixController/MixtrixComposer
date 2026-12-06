"""
Main Window for MixTrix Composer:
- 4-Quadrant Cyberpunk Layout:
  - Left Top: Asset & Media Library (Tabs 'Images' | 'Colors' | 'Animation' with 105+ presets)
  - Left Bottom: Inspector / Settings with Collapsible Accordions (positioned beside Timeline tracks)
  - Right Top: LED Dot Simulator Preview (Multi-Track Simultaneous Real-time Simulation)
  - Right Bottom: Timeline Toolbar + Interactive Timeline View (Unbroken Playhead, Magnetic Snapping, Selectable Markings & Audio)
- Empty Project Startup (0 tracks, no default audio)
- Complete Project File (.tcp) management
"""

import os
import sys
import math
import time
import uuid
import threading
from collections import OrderedDict
import cv2
import numpy as np
from typing import Optional, List, Tuple, Dict, Any
from PySide6.QtWidgets import (
    QMainWindow, QWidget, QVBoxLayout, QHBoxLayout, QSplitter, QFrame,
    QFileDialog, QMessageBox, QApplication, QLabel, QPushButton,
    QLineEdit, QTextEdit, QPlainTextEdit, QSpinBox, QDoubleSpinBox,
    QGraphicsDropShadowEffect, QSizePolicy, QDialog, QInputDialog
)
from PySide6.QtCore import Qt, QTimer, QObject, QEvent, QPoint, Signal, QThread, QUrl, QEventLoop
from PySide6.QtGui import QShortcut, QCloseEvent, QKeySequence, QKeyEvent, QImage, QPixmap, QColor
from PySide6.QtMultimedia import QMediaPlayer, QAudioOutput, QMediaDevices
from .vector_icons import VectorButton

from ..core.project import TrisukaProject, TrackModel, TimelineClipModel, AutosaveManager
from ..core.blocking import StageBlockingEngine, BlockingFormationClip
from ..core.device_config import DeviceType, UmbrellaDeviceConfig, UmbrellaV1DeviceConfig, LeviwandDeviceConfig, CostumeDeviceConfig, is_umbrella_device
from ..core.frame_processor import FrameProcessor
from ..core.audio_manager import AudioManager
from ..core.serial_uploader import SerialDeviceScanner, UploadWorker, ControllerLiveSync, LiveMirrorStreamer
from ..core.path_utils import get_resource_path
from ..core.updater import APP_VERSION

from .theme import DARK_THEME_QSS
from .top_menu import TopMenuBar
from .asset_library import AssetLibraryPanel
from .inspector_panel import InspectorPanel
from .led_simulator import LEDSimulatorPanel
from .timeline_toolbar import TimelineToolbar
from .timeline_view import TimelineView
from .upload_dialog import UploadDialog
from .devices_dialog import DevicesDialog
from .status_bar import CustomStatusBar
from .beat_marker_dialog import SmartBeatMarkerDialog, TimelineMarkingAutomationDialog

class GlobalShortcutFilter(QObject):
    """
    Global event filter installed directly on QApplication.instance().
    Guarantees that standard editor keyboard shortcuts (Ctrl+S, Ctrl+C, Ctrl+V,
    Ctrl+A, Ctrl+Z, Ctrl+Shift+Z, Ctrl+Y, Delete, Backspace, Space, U, M, Esc)
    function 100% reliably regardless of which child widget currently has focus.
    """
    def __init__(self, main_window: 'MainWindow'):
        super().__init__(main_window)
        self.mw = main_window

    def eventFilter(self, watched: QObject, event: QEvent) -> bool:
        ev_type = event.type()
        if ev_type in (QEvent.Type.KeyPress, QEvent.Type.ShortcutOverride):
            if not isinstance(event, QKeyEvent):
                return False
            # Do NOT hijack Space/keys when a modal dialog or embedded in-window overlay (e.g. Canvas Mapping) is open!
            if QApplication.activeModalWidget() is not None or getattr(self.mw, "_active_overlay_dialog", None) is not None:
                return False
            key = event.key()
            modifiers = event.modifiers()
            focused = QApplication.focusWidget()

            is_text_field = isinstance(focused, (QLineEdit, QTextEdit, QPlainTextEdit, QSpinBox, QDoubleSpinBox))

            is_ctrl = bool(modifiers & Qt.KeyboardModifier.ControlModifier)
            is_shift = bool(modifiers & Qt.KeyboardModifier.ShiftModifier)
            is_alt = bool(modifiers & Qt.KeyboardModifier.AltModifier)

            # When typing inside text fields / spinboxes, pass editing keystrokes through except Ctrl+S
            if is_text_field:
                if is_ctrl and key == Qt.Key.Key_S:
                    if ev_type == QEvent.Type.KeyPress:
                        if is_shift:
                            self.mw.save_as_dialog()
                        else:
                            self.mw.save_project()
                    event.accept()
                    return True
                return False

            # Secret Owner Pro Unlock (Ctrl+Shift+Alt+M) — intercepted at global eventFilter level!
            if is_ctrl and is_shift and is_alt and key == Qt.Key.Key_M:
                if ev_type == QEvent.Type.KeyPress:
                    QTimer.singleShot(0, self.mw._prompt_owner_pro_unlock)
                event.accept()
                return True

            # Escape: cancel floating paste OR deselect active device / clips / blocking (clean 3D view!)
            if key == Qt.Key.Key_Escape and not is_ctrl and not is_alt:
                if getattr(self.mw.timeline_view, "is_floating_paste", False):
                    if ev_type == QEvent.Type.KeyPress:
                        self.mw.timeline_view.cancel_floating_paste()
                        self.mw.status_bar.show_message("Tempel klip dibatalkan")
                    event.accept()
                    return True
                elif ev_type == QEvent.Type.KeyPress:
                    self.mw.timeline_view.clear_selection()
                    self.mw.timeline_view.set_active_track(None)
                    bt = getattr(self.mw.timeline_view, "blocking_track", None)
                    if bt is not None:
                        bt.set_selected_formations([])
                    return True

            # Control Modifier shortcuts
            if is_ctrl and not is_alt:
                if is_shift:
                    if key == Qt.Key.Key_S:
                        if ev_type == QEvent.Type.KeyPress: self.mw.save_as_dialog()
                        event.accept()
                        return True
                    elif key == Qt.Key.Key_Z:
                        if ev_type == QEvent.Type.KeyPress: self.mw.redo()
                        event.accept()
                        return True
                else:
                    if key == Qt.Key.Key_S:
                        if ev_type == QEvent.Type.KeyPress: self.mw.save_project()
                        event.accept()
                        return True
                    elif key == Qt.Key.Key_D:
                        if ev_type == QEvent.Type.KeyPress:
                            bt = getattr(self.mw.timeline_view, "blocking_track", None)
                            if bt is not None and bt.isVisible() and bt.selected_formation is not None and not self.mw.timeline_view.selected_clips:
                                bt.duplicate_selected_formation()
                                self.mw.status_bar.show_message("Blocking diduplikasi (Ctrl+D)")
                            elif self.mw._duplicate_selected_master_canvas():
                                pass
                            else:
                                self.mw.timeline_view.duplicate_active_track()
                        event.accept()
                        return True
                    elif key == Qt.Key.Key_C:
                        if ev_type == QEvent.Type.KeyPress: self.mw.copy_selection()
                        event.accept()
                        return True
                    elif key == Qt.Key.Key_V:
                        if ev_type == QEvent.Type.KeyPress: self.mw.paste_selection()
                        event.accept()
                        return True
                    elif key == Qt.Key.Key_A:
                        if ev_type == QEvent.Type.KeyPress: self.mw.select_all()
                        event.accept()
                        return True
                    elif key == Qt.Key.Key_Z:
                        if ev_type == QEvent.Type.KeyPress: self.mw.undo()
                        event.accept()
                        return True
                    elif key == Qt.Key.Key_Y:
                        if ev_type == QEvent.Type.KeyPress: self.mw.redo()
                        event.accept()
                        return True

            # Shift-only shortcut: Shift+Z = Zoom Fit Timeline
            if is_shift and not is_ctrl and not is_alt and key == Qt.Key.Key_Z:
                if ev_type == QEvent.Type.KeyPress:
                    if hasattr(self.mw.timeline_view, "fit_timeline_to_view"):
                        self.mw.timeline_view.fit_timeline_to_view()
                        self.mw.status_bar.show_message("Zoom Fit Timeline (Shift+Z)")
                event.accept()
                return True

            # Non-modifier shortcuts
            if not is_ctrl and not is_shift and not is_alt:
                if key in (Qt.Key.Key_Delete, Qt.Key.Key_Backspace):
                    if ev_type == QEvent.Type.KeyPress: self.mw.delete_selection()
                    event.accept()
                    return True
                elif key == Qt.Key.Key_Space:
                    if ev_type == QEvent.Type.KeyPress: self.mw._toggle_play_pause()
                    event.accept()
                    return True
                elif key == Qt.Key.Key_U:
                    if ev_type == QEvent.Type.KeyPress: self.mw.open_upload_dialog()
                    event.accept()
                    return True
                elif key == Qt.Key.Key_M:
                    if ev_type == QEvent.Type.KeyPress: self.mw._add_marking_at_playhead()
                    event.accept()
                    return True
                elif key == Qt.Key.Key_S:
                    if ev_type == QEvent.Type.KeyPress: self.mw.timeline_view.slice_at_cursor()
                    event.accept()
                    return True
                elif key == Qt.Key.Key_W:
                    if ev_type == QEvent.Type.KeyPress: self.mw.timeline_view.crop_right_at_cursor()
                    event.accept()
                    return True
                elif key == Qt.Key.Key_Q:
                    if ev_type == QEvent.Type.KeyPress: self.mw.timeline_view.crop_left_at_cursor()
                    event.accept()
                    return True
                elif key == Qt.Key.Key_V:
                    if ev_type == QEvent.Type.KeyPress:
                        is_compact = self.mw.timeline_view.toggle_compact_tracks()
                        mode_lbl = "Compact (Kecil)" if is_compact else "Normal"
                        self.mw.status_bar.show_message(f"Ukuran Track Timeline: {mode_lbl} (Shortcut: V)")
                    event.accept()
                    return True

        return super().eventFilter(watched, event)


class _UsbPollWorker(QThread):
    """
    Non-blocking parallel USB handshake & lightweight telemetry worker.
    Runs TRZK_INFO? (new/unverified ports) and TRZK_PING (verified telemetry) off the UI thread.
    """
    poll_finished = Signal(dict)

    def __init__(
        self,
        ports_to_query: list,
        ports_to_ping: list,
        fallback_query_ports: list,
        prioritized_ports: list,
        newly_connected: set,
        disconnected: set,
        is_initial: bool,
        parent=None,
    ):
        super().__init__(parent)
        self.ports_to_query = list(ports_to_query or [])
        self.ports_to_ping = list(ports_to_ping or [])
        self.fallback_query_ports = set(fallback_query_ports or ())
        self.prioritized_ports = list(prioritized_ports or [])
        self.newly_connected = set(newly_connected or ())
        self.disconnected = set(disconnected or ())
        self.is_initial = bool(is_initial)

    def run(self):
        from concurrent.futures import ThreadPoolExecutor
        queried_map = {}
        ping_map = {}
        try:
            all_tasks = list(dict.fromkeys(self.ports_to_query + self.ports_to_ping))
            if all_tasks:
                def _probe(pn: str):
                    if pn in self.ports_to_query:
                        return ("info", pn, SerialDeviceScanner.query_device_info(pn, timeout=0.65))
                    pong = SerialDeviceScanner.ping_device_telemetry(pn, timeout=0.26)
                    if pong is not None:
                        return ("ping", pn, pong)
                    if pn in self.fallback_query_ports:
                        return ("info", pn, SerialDeviceScanner.query_device_info(pn, timeout=0.45))
                    return ("none", pn, None)

                with ThreadPoolExecutor(max_workers=min(8, len(all_tasks))) as pool:
                    for kind, pn, res in pool.map(_probe, all_tasks):
                        if res is None:
                            continue
                        if kind == "info":
                            queried_map[pn] = res
                        elif kind == "ping":
                            ping_map[pn] = res
        except Exception:
            pass
        self.poll_finished.emit({
            "queried": queried_map,
            "pinged": ping_map,
            "prioritized_ports": self.prioritized_ports,
            "newly_connected": self.newly_connected,
            "disconnected": self.disconnected,
            "is_initial": self.is_initial,
        })


class VideoPreloadWorker(QThread):
    """
    Thread-safe Video Frame Preloader:
    Decodes video frames asynchronously in a dedicated worker thread as compact
    RGB NumPy arrays (NEVER constructing QPixmap/QImage outside the GUI thread!).
    Eliminates Qt GDI crashes, RAM bloat, and disk-decode lag during playback.
    """
    preload_progress = Signal(int, int)  # cached_count, total_count
    preload_finished = Signal()

    def __init__(
        self,
        video_path: str,
        frame_cache: "OrderedDict[int, np.ndarray]",
        cache_lock: threading.Lock,
        max_cache_frames: int = 450,
        target_width: int = 480,
    ):
        super().__init__()
        self.video_path = video_path
        self.frame_cache = frame_cache
        self.cache_lock = cache_lock
        self.max_cache_frames = max_cache_frames
        self.target_width = target_width
        self._is_running = True

    def stop(self):
        self._is_running = False

    def run(self):
        if not os.path.exists(self.video_path):
            return
        cap = cv2.VideoCapture(self.video_path)
        if not cap.isOpened():
            return

        frame_idx = 0
        limit = self.max_cache_frames
        try:
            total = int(cap.get(cv2.CAP_PROP_FRAME_COUNT) or 0)
            limit = min(total, self.max_cache_frames) if total > 0 else self.max_cache_frames

            while self._is_running and frame_idx < limit:
                ret, frame = cap.read()
                if not ret or frame is None:
                    break

                if frame.shape[1] > self.target_width:
                    scale = self.target_width / float(frame.shape[1])
                    new_h = max(2, int(frame.shape[0] * scale))
                    frame = cv2.resize(frame, (self.target_width, new_h), interpolation=cv2.INTER_AREA)

                rgb = np.ascontiguousarray(cv2.cvtColor(frame, cv2.COLOR_BGR2RGB))
                with self.cache_lock:
                    self.frame_cache[frame_idx] = rgb
                    self.frame_cache.move_to_end(frame_idx)
                    while len(self.frame_cache) > self.max_cache_frames:
                        self.frame_cache.popitem(last=False)

                frame_idx += 1
                if frame_idx % 20 == 0:
                    self.preload_progress.emit(frame_idx, limit)
                if frame_idx % 4 == 0:
                    self.msleep(2)
        except Exception:
            pass
        finally:
            try:
                cap.release()
            except Exception:
                pass

        if self._is_running:
            self.preload_progress.emit(frame_idx, max(1, limit))
            self.preload_finished.emit()


class VideoPreviewPanel(QFrame):
    close_requested = Signal()
    video_dropped = Signal(str)

    MAX_CACHE_FRAMES = 450

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setObjectName("videoPreviewPanel")
        self.setStyleSheet("""
            QFrame#videoPreviewPanel {
                background-color: #07090e;
                border: 1px solid #1a2234;
                border-radius: 8px;
            }
        """)
        self.setAcceptDrops(True)
        self.video_cap: Optional[cv2.VideoCapture] = None
        self.current_video_path: Optional[str] = None
        self.video_duration: float = 0.0
        self.fps: float = 25.0
        self.total_frames: int = 0
        self._frame_cache: "OrderedDict[int, np.ndarray]" = OrderedDict()
        self._cache_lock = threading.Lock()
        self._preload_worker: Optional[VideoPreloadWorker] = None
        self._retired_workers: List[QThread] = []
        self._last_displayed_frame_idx: int = -1
        self._last_rendered_size = None
        self._cap_next_frame_idx: int = 0
        self._last_scrub_seek_wall: float = 0.0
        self._current_raw_rgb: Optional[np.ndarray] = None

        layout = QVBoxLayout(self)
        layout.setContentsMargins(8, 8, 8, 8)
        layout.setSpacing(6)

        # Header bar
        header = QHBoxLayout()
        header.setContentsMargins(4, 0, 4, 0)
        lbl_title = QLabel("✦ Video Preview (MP4)", self)
        lbl_title.setStyleSheet("color: #d500f9; font-weight: bold; font-size: 11px; background: transparent; border: none;")
        header.addWidget(lbl_title)

        header.addStretch()

        self.lbl_ram_status = QLabel("Cache: Standby", self)
        self.lbl_ram_status.setStyleSheet("""
            color: #d500f9;
            font-size: 10px;
            font-weight: bold;
            background: rgba(213, 0, 249, 0.12);
            border: 1px solid rgba(213, 0, 249, 0.35);
            border-radius: 4px;
            padding: 2px 6px;
        """)
        header.addWidget(self.lbl_ram_status)

        self.btn_load_v = QPushButton("Pilih Video", self)
        self.btn_load_v.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btn_load_v.setStyleSheet("""
            QPushButton {
                background-color: #1e1226;
                color: #d500f9;
                border: 1px solid #4a1458;
                border-radius: 4px;
                padding: 3px 8px;
                font-size: 10px;
                font-weight: bold;
            }
            QPushButton:hover {
                background-color: #d500f9;
                color: #ffffff;
            }
        """)
        self.btn_load_v.clicked.connect(self._select_video_file)
        header.addWidget(self.btn_load_v)

        btn_close = VectorButton("close_x", self, size=24, tooltip="Sembunyikan Video Preview")
        btn_close.clicked.connect(self.close_requested.emit)
        header.addWidget(btn_close)
        layout.addLayout(header)

        # Video Frame Display (QLabel) — Ignored size policy prevents pixmap sizeHint from self-growing the window!
        self.lbl_frame = QLabel(self)
        self.lbl_frame.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.lbl_frame.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Ignored)
        self.lbl_frame.setMinimumSize(160, 120)
        self.lbl_frame.setStyleSheet("background-color: #030508; border: 1px dashed #1a2438; border-radius: 6px; color: #8da4be; font-size: 11px;")
        self.lbl_frame.setText("🎬\n\nKlik di sini atau seret file Video (MP4)\nuntuk memutar video referensi pertunjukan")
        self.lbl_frame.setCursor(Qt.CursorShape.PointingHandCursor)
        self.lbl_frame.mousePressEvent = lambda e: self._select_video_file()
        layout.addWidget(self.lbl_frame, 1)

    def resizeEvent(self, event):
        super().resizeEvent(event)
        if self._current_raw_rgb is not None:
            self._display_rgb_array(self._current_raw_rgb, fast_scale=True)

    def _select_video_file(self):
        from PySide6.QtWidgets import QFileDialog
        from ..core.path_utils import get_last_dialog_dir, remember_dialog_dir
        path, _ = QFileDialog.getOpenFileName(
            self, "Pilih File Video (MP4)", get_last_dialog_dir("video"), "Video Files (*.mp4 *.mkv *.avi *.mov);;All Files (*.*)"
        )
        if path:
            remember_dialog_dir(path, "video")
            self.video_dropped.emit(path)

    def _stop_preload_worker(self):
        w = self._preload_worker
        if w is not None:
            self._preload_worker = None
            try:
                w.preload_progress.disconnect()
            except Exception:
                pass
            try:
                w.preload_finished.disconnect()
            except Exception:
                pass
            w.stop()
            if not w.wait(2500):
                self._retired_workers.append(w)
                w.finished.connect(lambda rw=w: self._retired_workers.remove(rw) if rw in self._retired_workers else None)

    def load_video(self, file_path: str) -> bool:
        if not os.path.exists(file_path):
            return False

        self.unload_video()

        cap = cv2.VideoCapture(file_path)
        if not cap.isOpened():
            self.lbl_frame.setText(f"Gagal membuka file video:\n{os.path.basename(file_path)}")
            return False

        self.video_cap = cap
        self.current_video_path = file_path
        self.total_frames = max(1, int(self.video_cap.get(cv2.CAP_PROP_FRAME_COUNT) or 0))
        self.fps = max(1.0, float(self.video_cap.get(cv2.CAP_PROP_FPS) or 25.0))
        self.video_duration = self.total_frames / self.fps
        with self._cache_lock:
            self._frame_cache.clear()
        self._last_displayed_frame_idx = -1
        self._last_rendered_size = None
        self._cap_next_frame_idx = 0
        self._last_scrub_seek_wall = 0.0
        self._current_raw_rgb = None

        # Start safe NumPy-only background preloader (no QPixmap in QThread!)
        self.lbl_ram_status.setText("Cache: Buffering...")
        self._preload_worker = VideoPreloadWorker(
            file_path,
            self._frame_cache,
            self._cache_lock,
            max_cache_frames=self.MAX_CACHE_FRAMES,
            target_width=480,
        )
        self._preload_worker.preload_progress.connect(self._on_preload_progress)
        self._preload_worker.preload_finished.connect(self._on_preload_finished)
        self._preload_worker.start()

        self.seek(0.0)
        return True

    def _on_preload_progress(self, current: int, total: int):
        pct = min(100, int((current / max(1, total)) * 100))
        with self._cache_lock:
            cached_n = len(self._frame_cache)
        self.lbl_ram_status.setText(f"Cache: {pct}% ({cached_n} fr)")

    def _on_preload_finished(self):
        with self._cache_lock:
            cached_n = len(self._frame_cache)
        self.lbl_ram_status.setText(f"Cache: Ready ({cached_n} fr)")

    def unload_video(self):
        self._stop_preload_worker()

        if self.video_cap is not None:
            try:
                self.video_cap.release()
            except Exception:
                pass
            self.video_cap = None
        self.current_video_path = None
        self.video_duration = 0.0
        with self._cache_lock:
            self._frame_cache.clear()
        self._last_displayed_frame_idx = -1
        self._last_rendered_size = None
        self._cap_next_frame_idx = 0
        self._current_raw_rgb = None
        self.lbl_ram_status.setText("Cache: Standby")
        self.lbl_frame.setPixmap(QPixmap())
        self.lbl_frame.setText("🎬\n\nKlik di sini atau seret file Video (MP4)\nuntuk memutar video referensi pertunjukan")

    def _display_rgb_array(self, rgb: np.ndarray, fast_scale: bool = True):
        """Converts RGB NumPy array -> QImage -> QPixmap strictly on the main GUI thread."""
        if rgb is None or rgb.ndim != 3:
            return
        self._current_raw_rgb = rgb
        h, w, ch = rgb.shape
        qimg = QImage(rgb.data, w, h, ch * w, QImage.Format.Format_RGB888)
        pix = QPixmap.fromImage(qimg)
        avail_w = max(16, self.lbl_frame.width() - 6)
        avail_h = max(16, self.lbl_frame.height() - 6)
        if avail_w > 10 and avail_h > 10:
            tf = Qt.TransformationMode.FastTransformation if fast_scale else Qt.TransformationMode.SmoothTransformation
            pix = pix.scaled(avail_w, avail_h, Qt.AspectRatioMode.KeepAspectRatio, tf)
        self.lbl_frame.setPixmap(pix)

    def _store_cache_rgb(self, frame_idx: int, bgr_frame: np.ndarray) -> np.ndarray:
        max_w = 480
        if bgr_frame.shape[1] > max_w:
            scale = max_w / float(bgr_frame.shape[1])
            new_h = max(2, int(bgr_frame.shape[0] * scale))
            bgr_frame = cv2.resize(bgr_frame, (max_w, new_h), interpolation=cv2.INTER_AREA)
        rgb = np.ascontiguousarray(cv2.cvtColor(bgr_frame, cv2.COLOR_BGR2RGB))
        with self._cache_lock:
            self._frame_cache[frame_idx] = rgb
            self._frame_cache.move_to_end(frame_idx)
            while len(self._frame_cache) > self.MAX_CACHE_FRAMES:
                self._frame_cache.popitem(last=False)
        return rgb

    def display_frame_at(self, time_sec: float, is_continuous: bool = False):
        if not self.video_cap or not self.video_cap.isOpened():
            return

        if self.total_frames > 0:
            frame_idx = min(self.total_frames - 1, max(0, int(time_sec * self.fps)))
        else:
            frame_idx = max(0, int(time_sec * self.fps))

        # Fast-skip redundant 60 Hz ticks when frame hasn't changed
        if frame_idx == self._last_displayed_frame_idx:
            return

        # 1. Instant LRU Cache Check (thread-safe NumPy array -> GUI thread QPixmap)
        cached_rgb = None
        with self._cache_lock:
            cached_rgb = self._frame_cache.get(frame_idx)
            if cached_rgb is not None:
                self._frame_cache.move_to_end(frame_idx)

        if cached_rgb is not None:
            self._display_rgb_array(cached_rgb, fast_scale=is_continuous)
            self._last_displayed_frame_idx = frame_idx
            return

        # 2. Sequential / Throttled Fallback Read on Cache Miss
        now_wall = time.perf_counter()
        if not is_continuous and (now_wall - self._last_scrub_seek_wall) < 0.035 and self._last_displayed_frame_idx >= 0:
            return

        ret = False
        frame = None
        if is_continuous and 0 <= (frame_idx - self._cap_next_frame_idx) <= 5:
            steps = frame_idx - self._cap_next_frame_idx
            for _ in range(steps):
                if not self.video_cap.grab():
                    break
                self._cap_next_frame_idx += 1
            ret, frame = self.video_cap.read()
            if ret:
                self._cap_next_frame_idx = frame_idx + 1
        else:
            self._last_scrub_seek_wall = now_wall
            self.video_cap.set(cv2.CAP_PROP_POS_FRAMES, frame_idx)
            ret, frame = self.video_cap.read()
            if ret:
                self._cap_next_frame_idx = frame_idx + 1

        if ret and frame is not None:
            rgb = self._store_cache_rgb(frame_idx, frame)
            self._display_rgb_array(rgb, fast_scale=is_continuous)
            self._last_displayed_frame_idx = frame_idx

    def seek(self, time_sec: float):
        self.display_frame_at(time_sec, is_continuous=False)

    def dragEnterEvent(self, event):
        if event.mimeData().hasUrls():
            urls = event.mimeData().urls()
            if any(u.toLocalFile().lower().endswith(('.mp4', '.avi', '.mov', '.mkv')) for u in urls):
                event.acceptProposedAction()

    def dropEvent(self, event):
        urls = event.mimeData().urls()
        for u in urls:
            fpath = u.toLocalFile()
            if fpath.lower().endswith(('.mp4', '.avi', '.mov', '.mkv')):
                self.video_dropped.emit(fpath)
                event.acceptProposedAction()
                break


class CyberToastNotification(QFrame):
    """
    Sleek Cyberpunk HUD Floating Toast Notification.
    Appears at top-right of main window with smooth glowing aesthetics,
    distinctive icon, neon accent bar, title and subtitle.
    Dismisses automatically after duration_ms or on click.
    """
    def __init__(self, parent: Optional[QWidget] = None):
        super().__init__(parent)
        self.setObjectName("cyberToastNotification")
        self.setFixedWidth(390)
        self.hide()

        self._timer = QTimer(self)
        self._timer.setSingleShot(True)
        self._timer.timeout.connect(self.dismiss)

        layout = QHBoxLayout(self)
        layout.setContentsMargins(14, 10, 14, 10)
        layout.setSpacing(12)

        # Icon Label
        self.lbl_icon = QLabel(self)
        self.lbl_icon.setFixedSize(36, 36)
        self.lbl_icon.setAlignment(Qt.AlignmentFlag.AlignCenter)
        layout.addWidget(self.lbl_icon)

        # Text Column
        text_layout = QVBoxLayout()
        text_layout.setContentsMargins(0, 0, 0, 0)
        text_layout.setSpacing(3)

        self.lbl_title = QLabel("NOTIFIKASI", self)
        text_layout.addWidget(self.lbl_title)

        self.lbl_message = QLabel("Pesan notifikasi", self)
        self.lbl_message.setWordWrap(True)
        text_layout.addWidget(self.lbl_message)

        layout.addLayout(text_layout, 1)

        # Close Vector Button
        self.btn_close = VectorButton("close_x", self, size=18, tooltip="Tutup notifikasi")
        self.btn_close.clicked.connect(self.dismiss)
        layout.addWidget(self.btn_close, 0, Qt.AlignmentFlag.AlignTop)

        # Shadow effect
        shadow = QGraphicsDropShadowEffect(self)
        shadow.setBlurRadius(20)
        shadow.setXOffset(0)
        shadow.setYOffset(4)
        shadow.setColor(QColor(0, 0, 0, 180))
        self.setGraphicsEffect(shadow)

    def mousePressEvent(self, event):
        self.dismiss()
        super().mousePressEvent(event)

    def show_toast(self, title: str, message: str, icon: str = "⚡", toast_type: str = "info", duration_ms: int = 4000):
        accent_color = "#00e5ff"
        bg_icon = "rgba(0, 229, 255, 0.15)"
        border_icon = "rgba(0, 229, 255, 0.5)"

        if toast_type == "success":
            accent_color = "#00e676"
            bg_icon = "rgba(0, 230, 118, 0.15)"
            border_icon = "rgba(0, 230, 118, 0.5)"
        elif toast_type == "warning":
            accent_color = "#ff9100"
            bg_icon = "rgba(255, 145, 0, 0.15)"
            border_icon = "rgba(255, 145, 0, 0.5)"
        elif toast_type == "error":
            accent_color = "#ff1744"
            bg_icon = "rgba(255, 23, 68, 0.15)"
            border_icon = "rgba(255, 23, 68, 0.5)"

        self.setStyleSheet(f"""
            QFrame#cyberToastNotification {{
                background-color: #0b0f19;
                border: 1px solid {accent_color};
                border-left: 4px solid {accent_color};
                border-radius: 8px;
            }}
        """)
        self.lbl_icon.setText(icon)
        self.lbl_icon.setStyleSheet(f"""
            QLabel {{
                font-size: 18px;
                background-color: {bg_icon};
                border: 1px solid {border_icon};
                border-radius: 18px;
            }}
        """)
        self.lbl_title.setText(title.upper())
        self.lbl_title.setStyleSheet(f"""
            font-family: 'Inter', 'Segoe UI', sans-serif;
            font-size: 11px;
            font-weight: 800;
            letter-spacing: 0.8px;
            color: {accent_color};
        """)
        self.lbl_message.setText(message)
        self.lbl_message.setStyleSheet("""
            font-family: 'Inter', 'Segoe UI', sans-serif;
            font-size: 11px;
            color: #d1d5db;
        """)

        self.adjustSize()
        self.setFixedHeight(max(68, self.sizeHint().height()))
        self.raise_()
        self.show()

        self._timer.stop()
        if duration_ms > 0:
            self._timer.start(duration_ms)

    def dismiss(self):
        self._timer.stop()
        self.hide()


class MainWindow(QMainWindow):
    _live_sync_feedback_signal = Signal(str, str)

    def __init__(self):
        super().__init__()
        self.setWindowTitle(f"MixTrix Composer v{APP_VERSION} - Professional LED & POV Sequencer")
        self.resize(1340, 840)
        self.setWindowState(Qt.WindowState.WindowMaximized)
        self.setStyleSheet(DARK_THEME_QSS)

        # Initialize Project and Subsystems
        self.project = TrisukaProject("New Project")
        self.autosave_mgr = AutosaveManager(max_snapshots=15)
        self.audio_mgr = AudioManager(self)
        self.recent_files: List[str] = self._load_recent_files()
        self.clipboard_clips: List[dict] = []
        self.video_volume: float = 1.0
        self.video_muted: bool = False
        self.video_player = QMediaPlayer(self)
        _vid_def_dev = QMediaDevices.defaultAudioOutput()
        self.video_audio_output = QAudioOutput(_vid_def_dev, self) if not _vid_def_dev.isNull() else QAudioOutput(self)
        self.video_player.setAudioOutput(self.video_audio_output)
        self.video_audio_output.setVolume(self.video_volume)
        self.video_audio_output.setMuted(self.video_muted)
        self._video_want_playing: bool = False
        self._video_pending_seek_ms: Optional[int] = None
        self.video_player.mediaStatusChanged.connect(self._on_video_media_status_changed)
        self.audio_mgr.audio_device_changed.connect(self._on_default_audio_device_changed)

        # Playback Engine (Hardware Audio Master Clock + 60 Hz Display Sync)
        self.is_playing = False
        self.playback_speed = 1.0
        self.global_brightness = 1.0
        self.playback_timer = QTimer(self)
        self.playback_timer.setTimerType(Qt.TimerType.PreciseTimer)
        self.playback_timer.setInterval(20)  # 50 Hz (exact 2x 25 FPS): silky 50 FPS blocking & playhead + zero-skip 25 FPS LED cadence!
        self.playback_timer.timeout.connect(self._on_playback_tick)
        self._playback_start_wall: float = 0.0
        self._playback_start_proj_t: float = 0.0
        self._last_playback_tick25: int = -1
        self._dac_anchor_ready: bool = True
        self._dac_anchor_init_pos_ms: int = 0
        self._audio_wait_deadline: float = 0.0

        # Autosave Timer (every 30 seconds + 1.5s quick debounce on audio/video/timeline changes)
        self.autosave_timer = QTimer(self)
        self.autosave_timer.setInterval(30000)
        self.autosave_timer.timeout.connect(self._auto_save)
        self.autosave_timer.start()
        self._quick_autosave_timer = QTimer(self)
        self._quick_autosave_timer.setSingleShot(True)
        self._quick_autosave_timer.setInterval(1500)
        self._quick_autosave_timer.timeout.connect(lambda: self._auto_save(force=True))

        # Build UI Structure (4-Quadrant Layout)
        self._init_ui()
        self._setup_shortcuts()
        self._setup_default_project()
        from ..core.i18n import apply_language_to_main_window
        apply_language_to_main_window(self)
        self.top_menu.update_recent_menu(self.recent_files[:8])
        self.top_menu.update_autosave_menu(self.autosave_mgr.list_autosaves())
        self._update_all_views()
        self._active_upload_dlg = None
        self._active_devices_dlg = None

        # Floating Cyber Toast Notification & USB Sync State
        self._last_detected_ports = set()
        self._port_bank_counts = {}
        self._verified_trzk_ports = {}
        self._prompted_fw_ports = set()
        self._fw_auto_check_worker = None
        self._cached_fw_release_info = None
        self._last_usb_sync_heartbeat = 0.0
        self._initial_usb_scanned = False
        self._usb_poll_worker = None
        self._retired_usb_workers = []
        self._usb_change_debounce = False
        self.toast = CyberToastNotification(self)
        self._live_sync_feedback_signal.connect(self._on_live_sync_feedback)

        # Global Shortcut Filter on entire application
        self.global_shortcut_filter = GlobalShortcutFilter(self)
        QApplication.instance().installEventFilter(self.global_shortcut_filter)

        # Responsive USB Polling timer (1.2s lightweight TRZK_PING telemetry + WM_DEVICECHANGE instant plug-in)
        self._unverified_probe_retries = {}
        self._ping_miss_counts = {}
        self._usb_confirm_timer = QTimer(self)
        self._usb_confirm_timer.setSingleShot(True)
        self._usb_confirm_timer.timeout.connect(lambda: self._poll_usb_devices(force_telemetry=True))
        self.usb_poll_timer = QTimer(self)
        self.usb_poll_timer.setInterval(1200)
        self.usb_poll_timer.timeout.connect(self._poll_usb_devices)
        self.usb_poll_timer.start()

        # Auto-Save Crash Recovery Sentinel
        self._session_sentinel = os.path.join(self.autosave_mgr.autosave_dir, ".session_active")
        self._had_unclean_exit = os.path.exists(self._session_sentinel)
        try:
            with open(self._session_sentinel, "w", encoding="utf-8") as sf:
                sf.write(str(os.getpid()))
        except Exception:
            pass
        self._tutorial_triggered_on_show = False
        self._recovery_triggered_on_show = False
        self._poll_usb_devices()

    def showEvent(self, event):
        super().showEvent(event)
        if not self._tutorial_triggered_on_show:
            self._tutorial_triggered_on_show = True
            def _run_startup_prompts():
                if not os.environ.get("MIXTRIX_NO_TUTORIAL_PROMPT"):
                    self._maybe_show_welcome_tutorial()
                if not self._recovery_triggered_on_show and not os.environ.get("MIXTRIX_NO_RECOVERY_PROMPT"):
                    self._recovery_triggered_on_show = True
                    # Prompt Restore Last Project on BOTH force close and normal close if a saved session exists
                    if self.autosave_mgr.get_latest_autosave():
                        self._check_autosave_recovery()
                # Silent background update check on startup (only shows dialog if a newer release exists!)
                if not os.environ.get("MIXTRIX_NO_UPDATE_CHECK"):
                    QTimer.singleShot(1800, lambda: self.check_for_updates(silent=True))
            QTimer.singleShot(300, _run_startup_prompts)

    def check_for_updates(self, silent: bool = False):
        """Checks GitHub Releases for a newer version; silent=True only opens dialog if update is available."""
        if not silent:
            from .update_dialog import UpdateDialog
            dlg = UpdateDialog(update_info=None, parent=self)
            dlg.exec()
            return
        try:
            from ..core.updater import UpdateCheckWorker
            if getattr(self, "_bg_update_worker", None) and self._bg_update_worker.isRunning():
                return
            self._bg_update_worker = UpdateCheckWorker(parent=self)
            self._bg_update_worker.check_finished.connect(self._on_silent_update_checked)
            self._bg_update_worker.start()
        except Exception as e:
            print(f"Background update check warning: {e}")

    def _on_silent_update_checked(self, info: dict):
        if info.get("status") == "update_available":
            from .update_dialog import UpdateDialog
            dlg = UpdateDialog(update_info=info, parent=self)
            dlg.exec()

    def _maybe_show_welcome_tutorial(self):
        try:
            from .tutorial_dialog import should_show_tutorial_on_startup
            if should_show_tutorial_on_startup():
                self.open_tutorial_dialog()
        except Exception as e:
            print(f"Warning opening welcome tutorial: {e}")

    def open_tutorial_dialog(self):
        from .tutorial_dialog import TutorialDialog
        dlg = TutorialDialog(self)
        dlg.exec()

    # ================= MIXTRIX COMPOSER v3.4 STUDIO PRO FEATURES =================

    def pack_project_dialog(self):
        """Packs project + ALL audio, video, GIF & image assets into 1 portable .mtcp archive (0% missing media)."""
        from ..core.path_utils import get_last_dialog_dir, remember_dialog_dir
        default_name = get_last_dialog_dir("project", f"{self.project.name}_Portable.mtcp")
        out_path, _ = QFileDialog.getSaveFileName(
            self, "Pack Project Portable (Include Semua Media)", default_name, "MixTrix Project Package (*.mtcp)"
        )
        if not out_path:
            return
        remember_dialog_dir(out_path, "project")
        if not out_path.lower().endswith(".mtcp"):
            out_path += ".mtcp"
        try:
            self.project.save_to_tcp(out_path, bundle_assets=True, is_autosave=False)
            sz_mb = os.path.getsize(out_path) / (1024.0 * 1024.0)
            self.show_toast("PACK PROJECT SUKSES", f"{os.path.basename(out_path)} ({sz_mb:.1f} MB)", icon="📦", toast_type="success")
            QMessageBox.information(
                self, "Pack Project Portable Berhasil",
                f"Seluruh proyek, audio, dan file media berhasil dibungkus ke:\n{out_path}\n({sz_mb:.1f} MB)\n\n"
                f"File ini siap dipindah ke laptop lain tanpa risiko missing media!"
            )
        except Exception as e:
            QMessageBox.critical(self, "Pack Project Gagal", str(e))

    def save_template_dialog(self):
        from ..core.project import ProjectTemplateManager
        name, ok = QInputDialog.getText(self, "Simpan Project Template", "Nama template (misal: Setup 8 Payung):", text=f"{len(self.project.tracks)} Device Setup")
        if ok and name.strip():
            path = ProjectTemplateManager.save_template(self.project, name.strip())
            self.show_toast("TEMPLATE DISIMPAN", os.path.basename(path), icon="✦", toast_type="success")

    def open_template_dialog(self):
        from ..core.project import ProjectTemplateManager
        tpls = ProjectTemplateManager.list_templates()
        if not tpls:
            QMessageBox.information(self, "Belum Ada Template", "Belum ada template tersimpan.\nGunakan 'File → Project Templates → Simpan Setup Saat Ini' terlebih dahulu.")
            return
        names = [t["name"] for t in tpls]
        chosen, ok = QInputDialog.getItem(self, "Buka Project Template", "Pilih template setup device:", names, 0, False)
        if ok and chosen:
            match = next((t for t in tpls if t["name"] == chosen), None)
            if match:
                self.project = ProjectTemplateManager.load_template(match["path"])
                self._update_all_views()
                self.show_toast("TEMPLATE DIMUAT", chosen, icon="✦", toast_type="success")

    def open_text_logo_generator(self):
        from .v34_dialogs import TextLogoGeneratorDialog
        if not self.project.tracks:
            QMessageBox.warning(self, "Belum Ada Device", "Tambahkan minimal 1 device di timeline terlebih dahulu.")
            return
        dlg = TextLogoGeneratorDialog(start_time=self.project.playhead_time, parent=self)
        if dlg.exec() == QDialog.DialogCode.Accepted and dlg.created_clip:
            target = self.timeline_view.active_track or self.project.tracks[0]
            self.project.push_undo_state()
            target.add_clip(dlg.created_clip)
            target.resolve_clip_overlaps(dlg.created_clip)
            self.project.sync_end_range_after_edit()
            self.project.is_modified = True
            self.timeline_view.update_all_lanes()
            self._render_current_frame()
            self.show_toast("KLIP DITAMBAHKAN", dlg.created_clip.title, icon="✦", toast_type="success")

    def open_rehearsal_teleprompter(self):
        from .rehearsal_teleprompter import RehearsalTeleprompterDialog
        dlg = RehearsalTeleprompterDialog(self, parent=self)
        dlg.exec()

    def save_selected_clip_as_preset(self):
        from ..core.project import CustomPresetManager
        clips_data = self.timeline_view.copy_selected_clips()
        if not clips_data:
            clip = getattr(self.inspector, "current_clip", None)
            if clip is not None:
                d = clip.to_dict()
                d["_track_offset"] = 0
                clips_data = [d]
        if not clips_data:
            QMessageBox.information(self, "Pilih Klip", "Pilih 1 atau banyak klip di timeline terlebih dahulu.")
            return
        default_title = f"Combo ({len(clips_data)} Klip)" if len(clips_data) > 1 else clips_data[0].get("title", "Preset Combo")
        name, ok = QInputDialog.getText(self, "Simpan Preset Combo", f"Nama preset combo ({len(clips_data)} materi):", text=default_title)
        if ok and name.strip():
            entry = CustomPresetManager.save_combo_as_preset(clips_data, name.strip())
            if hasattr(self, "asset_library") and hasattr(self.asset_library, "reload_custom_presets_library"):
                self.asset_library.reload_custom_presets_library()
                self.asset_library.tab_widget.setCurrentWidget(self.asset_library.tab_presets)
            cnt = int(entry.get("clip_count", len(clips_data)))
            self.show_toast("PRESET COMBO DISIMPAN", f"{name.strip()} ({cnt} materi) siap di-drag dari tab Preset!", icon="✦", toast_type="success")

    def apply_custom_preset_to_selected_clips(self, preset_dict: dict) -> int:
        """Applies all saved effects/color/strobe/reactive/fade/reverse/animation settings from a Custom Preset Combo onto selected clip(s)."""
        if not isinstance(preset_dict, dict):
            return 0
        clips = list(getattr(self.timeline_view, "selected_clips", []) or [])
        if not clips and getattr(self.inspector, "current_clip", None) is not None:
            clips = [self.inspector.current_clip]
        if not clips:
            QMessageBox.information(self, "Pilih Klip", "Pilih minimal 1 klip di timeline terlebih dahulu.")
            return 0

        src = TimelineClipModel.from_dict(preset_dict)
        self.project.push_undo_state()
        fx_attrs = (
            "brightness", "contrast", "gamma", "hue", "saturation", "speed", "rotation",
            "color1", "color2", "rainbow_speed", "dot_density", "flash_hz",
            "image_anim_effect", "image_anim_speed", "auto_fade_enabled", "fade_in_sec", "fade_out_sec",
            "strobe_enabled", "strobe_hz", "audio_reactive", "audio_reactive_gain", "reverse",
            "glow_halo", "color_tint_enabled", "color_tint_rgb",
        )
        for c in clips:
            for attr in fx_attrs:
                if hasattr(src, attr) and hasattr(c, attr):
                    setattr(c, attr, getattr(src, attr))
        self.project.is_modified = True
        self.timeline_view.update_all_lanes()
        if getattr(self.inspector, "current_clip", None) in clips:
            self.inspector.load_clip(self.inspector.current_clip)
        self._render_current_frame()
        pname = preset_dict.get("preset_name", preset_dict.get("title", "Preset"))
        self.show_toast("PRESET COMBO DITERAPKAN", f"Efek '{pname}' diterapkan ke {len(clips)} klip!", icon="✦", toast_type="success")
        return len(clips)

    def open_custom_presets_dialog(self):
        from .v34_dialogs import CustomPresetPickerDialog
        if not self.project.tracks:
            QMessageBox.warning(self, "Belum Ada Device", "Tambahkan minimal 1 device di timeline terlebih dahulu.")
            return
        sel_clips = list(getattr(self.timeline_view, "selected_clips", []) or [])
        has_sel = bool(sel_clips or getattr(self.inspector, "current_clip", None) is not None)
        dlg = CustomPresetPickerDialog(has_selected_clips=has_sel, parent=self)
        res = dlg.exec()
        if getattr(dlg, "presets_changed", False) and hasattr(self, "asset_library"):
            self.asset_library.reload_custom_presets_library()
        if res == QDialog.DialogCode.Accepted and dlg.selected_preset:
            if getattr(dlg, "apply_mode", "insert") == "apply":
                self.apply_custom_preset_to_selected_clips(dlg.selected_preset)
                return
            combo_clips = dlg.selected_preset.get("clips")
            if isinstance(combo_clips, list) and len(combo_clips) >= 1:
                self.timeline_view.start_floating_paste(combo_clips, fixed_duration=True)
                self.show_toast("PRESET COMBO SIAP TEMPEL", f"Geser kursor ke timeline & klik 1x untuk menempel {len(combo_clips)} materi!", icon="✦", toast_type="info")
                return
            import uuid
            target = self.timeline_view.active_track or self.project.tracks[0]
            c = TimelineClipModel.from_dict(dlg.selected_preset)
            c.id = str(uuid.uuid4())[:8]
            c.title = str(dlg.selected_preset.get("preset_name") or c.title)
            c.start_time = max(0.0, float(self.project.playhead_time))
            self.project.push_undo_state()
            target.add_clip(c, auto_trim=True)
            self.project.sync_end_range_after_edit()
            self.project.is_modified = True
            self.timeline_view.update_all_lanes()
            self.timeline_view.clip_selected.emit(c)
            self._render_current_frame()
            self.show_toast("PRESET DIMASUKKAN", c.title, icon="★", toast_type="success")

    def toggle_master_fx_track(self, visible: bool):
        if hasattr(self.timeline_view, "master_fx_track"):
            self.timeline_view.master_fx_track.project = self.project
            self.timeline_view.master_fx_track.setVisible(bool(visible))
            self.timeline_view.master_fx_track.update()

    def open_show_mode_3d(self):
        from .v34_dialogs import ShowMode3DFullscreenDialog
        dlg = ShowMode3DFullscreenDialog(self, parent=self)
        dlg.showFullScreen()
        dlg.exec()

    def open_canvas_mapping_dialog(self):
        from ..core.pro_license import is_owner_pro_enabled
        if not is_owner_pro_enabled():
            return
        if self.is_playing:
            self.pause()
        from .v34_dialogs import CanvasMappingDialog
        dlg = CanvasMappingDialog(self.project, start_time=self.project.playhead_time, parent=self)
        if dlg.exec_in_window(self) == QDialog.DialogCode.Accepted:
            bt = getattr(self.timeline_view, "blocking_track", None)
            if bt is not None:
                bt.project = self.project
                bt.update()
            self.timeline_view.update_all_lanes()
            self._update_undo_redo_ui()
            self._schedule_quick_autosave()
            self._render_current_frame()
            self.show_toast("CANVAS MAPPING AKTIF", f"{len(self.project.tracks)} device & Stage Blocking otomatis tersinkron!", icon="✦", toast_type="success")

    def _on_language_changed(self, lang: str):
        from ..core.i18n import set_language, apply_language_to_main_window
        set_language(lang)
        apply_language_to_main_window(self)

    def _prompt_owner_pro_unlock(self):
        from ..core.pro_license import is_owner_pro_enabled, unlock_owner_pro, lock_owner_pro
        from PySide6.QtWidgets import QLineEdit
        if is_owner_pro_enabled():
            ans = QMessageBox.question(
                self, "Owner Pro Mode Aktif",
                "Mode Owner Pro saat ini AKTIF di PC ini.\nIngin mengunci kembali (sembunyikan fitur Owner Pro)?",
                QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
                QMessageBox.StandardButton.No,
            )
            if ans == QMessageBox.StandardButton.Yes:
                lock_owner_pro()
                if hasattr(self.top_menu, "act_canvas_mapping"):
                    self.top_menu.act_canvas_mapping.setVisible(False)
                if hasattr(self.timeline_toolbar, "btn_canvas_pro"):
                    self.timeline_toolbar.btn_canvas_pro.setVisible(False)
                if hasattr(self.simulator, "refresh_owner_pro_visibility"):
                    self.simulator.refresh_owner_pro_visibility()
                if hasattr(self.timeline_view, "update_master_canvas_visibility"):
                    self.timeline_view.update_master_canvas_visibility()
                self.inspector.set_clip(self.inspector.current_clip)
                self.show_toast("OWNER PRO DIKUNCI", "Mode Client standar aktif", icon="🔒", toast_type="info")
            return
        pin, ok = QInputDialog.getText(self, "Owner Pro Unlock", "Masukkan Owner PIN:", QLineEdit.EchoMode.Password)
        if ok and pin:
            if unlock_owner_pro(pin):
                if hasattr(self.top_menu, "act_canvas_mapping"):
                    self.top_menu.act_canvas_mapping.setVisible(False)
                if hasattr(self.timeline_toolbar, "btn_canvas_pro"):
                    self.timeline_toolbar.btn_canvas_pro.setVisible(False)
                if hasattr(self.simulator, "refresh_owner_pro_visibility"):
                    self.simulator.refresh_owner_pro_visibility()
                if hasattr(self.timeline_view, "update_master_canvas_visibility"):
                    self.timeline_view.update_master_canvas_visibility()
                self.inspector.set_clip(self.inspector.current_clip)
                self.show_toast("OWNER PRO UNLOCKED", "✦ Master Canvas Mode aktif!", icon="✦", toast_type="success")
            else:
                QMessageBox.warning(self, "PIN Salah", "Owner PIN tidak cocok.")

    def show_toast(self, title: str, message: str, icon: str = "⚡", toast_type: str = "info", duration_ms: int = 4000):
        """Displays a Cyberpunk HUD floating toast notification."""
        if hasattr(self, "toast"):
            self.toast.show_toast(title, message, icon, toast_type, duration_ms)
            self._reposition_toast()

    def _reposition_toast(self):
        """Aligns the floating toast to the top-right corner of the window."""
        if hasattr(self, "toast") and self.toast.isVisible():
            tx = max(10, self.width() - self.toast.width() - 28)
            ty = 48
            self.toast.move(tx, ty)
            self.toast.raise_()

    def resizeEvent(self, event):
        super().resizeEvent(event)
        self._reposition_toast()

    def nativeEvent(self, eventType, message):
        """Instant Windows USB plug/unplug detection via WM_DEVICECHANGE (<150ms response)."""
        if sys.platform == "win32":
            try:
                import ctypes
                class _MSG(ctypes.Structure):
                    _fields_ = [
                        ("hwnd", ctypes.c_void_p),
                        ("message", ctypes.c_uint),
                        ("wParam", ctypes.c_size_t),
                        ("lParam", ctypes.c_ssize_t),
                    ]
                ptr_val = int(message) if isinstance(message, int) else int(message.__int__())
                if ptr_val:
                    msg_s = _MSG.from_address(ptr_val)
                    # WM_DEVICECHANGE = 0x0219; DBT_DEVICEARRIVAL=0x8000, DBT_DEVICEREMOVECOMPLETE=0x8004, DBT_DEVNODES_CHANGED=0x0007
                    if msg_s.message == 0x0219 and msg_s.wParam in (0x8000, 0x8004, 0x0007):
                        if msg_s.wParam in (0x8000, 0x0007) and hasattr(self, "_unverified_probe_retries"):
                            self._unverified_probe_retries.clear()
                        if not getattr(self, "_usb_change_debounce", False):
                            self._usb_change_debounce = True
                            def _fire_instant_usb():
                                self._usb_change_debounce = False
                                self._poll_usb_devices(force_telemetry=True)
                            QTimer.singleShot(140, _fire_instant_usb)
                        if hasattr(self, "_usb_confirm_timer"):
                            self._usb_confirm_timer.start(800)
            except Exception:
                pass
        return super().nativeEvent(eventType, message)

    def _init_ui(self):
        self.setAcceptDrops(True)
        central_widget = QWidget(self)
        self.setCentralWidget(central_widget)
        root_layout = QVBoxLayout(central_widget)
        root_layout.setContentsMargins(0, 0, 0, 0)
        root_layout.setSpacing(0)

        # 1. TOP MENU BAR
        self.top_menu = TopMenuBar(self)
        root_layout.addWidget(self.top_menu)

        # 2. STUDIO PRO 3-COLUMN TOP + FULL-WIDTH BOTTOM ARCHITECTURE (Konsep 2 Spacious Stage & Timeline)
        cards_container = QWidget(self)
        cards_layout = QVBoxLayout(cards_container)
        cards_layout.setContentsMargins(4, 4, 4, 3)
        cards_layout.setSpacing(0)

        self.main_v_splitter = QSplitter(Qt.Orientation.Vertical, cards_container)
        self.main_v_splitter.setHandleWidth(5)

        # --- TOP ROW (3 Columns: Asset Library | 3D/2D Preview Stage | Inspector) ---
        from PySide6.QtWidgets import QSplitterHandle
        from PySide6.QtGui import QPainter, QLinearGradient, QColor

        class _HarmonizedHandle(QSplitterHandle):
            def __init__(self, orientation, parent, mode="cyan_purple"):
                super().__init__(orientation, parent)
                self._mode = mode
                self._hovered = False

            def enterEvent(self, event):
                self._hovered = True
                self.update()
                super().enterEvent(event)

            def leaveEvent(self, event):
                self._hovered = False
                self.update()
                super().leaveEvent(event)

            def paintEvent(self, event):
                p = QPainter(self)
                p.setRenderHint(QPainter.RenderHint.Antialiasing, True)
                r = self.rect().adjusted(1, 1, -1, -1)
                if self.orientation() == Qt.Orientation.Horizontal:
                    # Vertical bar separating left/center/right panels
                    grad = QLinearGradient(r.left(), r.top(), r.left(), r.bottom())
                    if self._mode == "left_blue":
                        c_mid = QColor(0, 229, 255, 235 if self._hovered else 155)
                        c_edge = QColor(0, 200, 255, 200 if self._hovered else 125)
                    else:
                        c_mid = QColor(218, 68, 251, 235 if self._hovered else 155)
                        c_edge = QColor(155, 81, 255, 200 if self._hovered else 125)
                    grad.setColorAt(0.0, QColor(0, 0, 0, 0))
                    grad.setColorAt(0.12, c_edge)
                    grad.setColorAt(0.50, c_mid)
                    grad.setColorAt(0.88, c_edge)
                    grad.setColorAt(1.0, QColor(0, 0, 0, 0))
                else:
                    # Horizontal bar separating Preview (top) and Timeline (bottom): Blue -> Violet -> Purple
                    grad = QLinearGradient(r.left(), r.top(), r.right(), r.top())
                    a = 235 if self._hovered else 155
                    grad.setColorAt(0.0, QColor(0, 0, 0, 0))
                    grad.setColorAt(0.08, QColor(0, 229, 255, a))
                    grad.setColorAt(0.50, QColor(124, 77, 255, a))
                    grad.setColorAt(0.92, QColor(224, 64, 251, a))
                    grad.setColorAt(1.0, QColor(0, 0, 0, 0))
                p.setPen(Qt.PenStyle.NoPen)
                p.setBrush(grad)
                p.drawRoundedRect(r, 2.5, 2.5)
                p.end()

        class _HarmonizedSplitter(QSplitter):
            def __init__(self, orientation, parent=None, per_handle_modes=None):
                super().__init__(orientation, parent)
                self._per_handle_modes = per_handle_modes or []
                self._created_count = 0

            def createHandle(self):
                idx = self._created_count
                self._created_count += 1
                mode = self._per_handle_modes[idx] if idx < len(self._per_handle_modes) else "cyan_purple"
                return _HarmonizedHandle(self.orientation(), self, mode=mode)

        # Replace main_v_splitter with harmonized horizontal handle too
        self.main_v_splitter.deleteLater()
        self.main_v_splitter = _HarmonizedSplitter(Qt.Orientation.Vertical, cards_container, ["cyan_purple", "cyan_purple"])
        self.main_v_splitter.setHandleWidth(5)

        self.top_h_splitter = _HarmonizedSplitter(
            Qt.Orientation.Horizontal, self.main_v_splitter,
            ["left_blue", "left_blue", "right_purple"]
        )
        self.top_h_splitter.setHandleWidth(5)

        self.asset_library = AssetLibraryPanel(self)
        self.asset_library.setMinimumWidth(246)
        self.top_h_splitter.addWidget(self.asset_library)

        # Center Preview Splitter (Holding Simulator and optional Video Preview Panel)
        self.top_preview_splitter = QSplitter(Qt.Orientation.Horizontal, self.top_h_splitter)
        self.top_preview_splitter.setHandleWidth(6)

        self.simulator = LEDSimulatorPanel(self)
        self.top_preview_splitter.addWidget(self.simulator)

        self.video_panel = VideoPreviewPanel(self)
        self.video_panel.setVisible(False)
        self.top_preview_splitter.addWidget(self.video_panel)
        self.top_preview_splitter.setSizes([720, 280])
        self.top_h_splitter.addWidget(self.top_preview_splitter)

        self.inspector = InspectorPanel(self)
        self.inspector.setMinimumWidth(244)
        self.top_h_splitter.addWidget(self.inspector)

        self.top_h_splitter.setCollapsible(0, True)
        self.top_h_splitter.setCollapsible(1, False)
        self.top_h_splitter.setCollapsible(2, True)
        self.top_h_splitter.setStretchFactor(0, 0)
        self.top_h_splitter.setStretchFactor(1, 1)
        self.top_h_splitter.setStretchFactor(2, 0)
        self.top_h_splitter.setSizes([256, 800, 272])

        # Backwards-compatibility alias
        self.main_h_splitter = self.top_h_splitter
        self.main_v_splitter.addWidget(self.top_h_splitter)

        # --- BOTTOM ROW (Full 100% Width Timeline; dynamically hosts Inspector on Bottom-Left when Video Preview is ON) ---
        self.bottom_h_splitter = _HarmonizedSplitter(
            Qt.Orientation.Horizontal, self.main_v_splitter,
            ["left_blue", "left_blue"]
        )
        self.bottom_h_splitter.setHandleWidth(6)

        self.timeline_container = QFrame(self)
        self.timeline_container.setObjectName("timelinePanel")
        timeline_layout = QVBoxLayout(self.timeline_container)
        timeline_layout.setContentsMargins(0, 0, 0, 0)
        timeline_layout.setSpacing(0)

        self.timeline_toolbar = TimelineToolbar(self)
        timeline_layout.addWidget(self.timeline_toolbar)

        self.timeline_view = TimelineView(self.project, self)
        timeline_layout.addWidget(self.timeline_view, 1)

        self.bottom_h_splitter.addWidget(self.timeline_container)
        self.bottom_h_splitter.splitterMoved.connect(
            lambda *_: QTimer.singleShot(0, self.timeline_toolbar.sync_layout_position)
        )

        self.main_v_splitter.addWidget(self.bottom_h_splitter)
        self.main_v_splitter.setCollapsible(0, False)
        self.main_v_splitter.setCollapsible(1, False)
        self.main_v_splitter.setStretchFactor(0, 5)
        self.main_v_splitter.setStretchFactor(1, 5)
        self.main_v_splitter.setSizes([380, 360])

        self.top_h_splitter.splitterMoved.connect(
            lambda *_: QTimer.singleShot(0, self.timeline_toolbar.sync_layout_position)
        )

        cards_layout.addWidget(self.main_v_splitter)
        root_layout.addWidget(cards_container, 1)

        # 3. BOTTOM STATUS BAR
        self.status_bar = CustomStatusBar(self)
        root_layout.addWidget(self.status_bar)

        # --- SIGNAL CONNECTIONS ---
        self.top_menu.new_project_triggered.connect(self.new_project)
        self.top_menu.open_project_triggered.connect(self.open_project_dialog)
        self.top_menu.open_recent_triggered.connect(self.open_project_file)
        self.top_menu.open_autosave_triggered.connect(lambda p: self.open_project_file(p, is_autosave_restore=True))
        self.top_menu.import_triggered.connect(self.import_project_dialog)
        self.top_menu.save_project_triggered.connect(self.save_project)
        self.top_menu.save_as_triggered.connect(self.save_as_dialog)
        self.top_menu.export_bundle_triggered.connect(self.export_bundle_dialog)
        self.top_menu.export_sim_video_triggered.connect(lambda: self.export_simulation_video_dialog("2d"))
        self.top_menu.export_sim_3d_video_triggered.connect(lambda: self.export_simulation_video_dialog("3d"))
        self.top_menu.group_chaser_triggered.connect(self.open_group_chaser_dialog)
        self.top_menu.tutorial_triggered.connect(self.open_tutorial_dialog)
        self.top_menu.check_update_triggered.connect(lambda: self.check_for_updates(silent=False))
        self.top_menu.pack_project_triggered.connect(self.pack_project_dialog)
        self.top_menu.save_template_triggered.connect(self.save_template_dialog)
        self.top_menu.open_template_triggered.connect(self.open_template_dialog)
        self.top_menu.text_logo_gen_triggered.connect(self.open_text_logo_generator)
        self.top_menu.rehearsal_mode_triggered.connect(self.open_rehearsal_teleprompter)
        self.top_menu.custom_presets_triggered.connect(self.open_custom_presets_dialog)
        self.top_menu.show_mode_3d_triggered.connect(self.open_show_mode_3d)
        self.top_menu.canvas_mapping_triggered.connect(self.open_canvas_mapping_dialog)
        if hasattr(self.top_menu, "language_changed"):
            self.top_menu.language_changed.connect(self._on_language_changed)
        if hasattr(self.timeline_toolbar, "canvas_studio_clicked"):
            self.timeline_toolbar.canvas_studio_clicked.connect(self.open_canvas_mapping_dialog)
        # Secret Owner Pro Unlock shortcut (Ctrl+Shift+Alt+M — hidden from menus in public client builds!)
        self._owner_pro_shortcut = QShortcut(QKeySequence("Ctrl+Shift+Alt+M"), self)
        self._owner_pro_shortcut.setContext(Qt.ShortcutContext.ApplicationShortcut)
        self._owner_pro_shortcut.activated.connect(self._prompt_owner_pro_unlock)
        self.top_menu.devices_clicked.connect(self.open_devices_info)
        self.top_menu.upload_clicked.connect(self.open_upload_dialog)
        self.top_menu.add_image_triggered.connect(self.asset_library.import_image_dialog)
        self.top_menu.add_video_triggered.connect(self.asset_library.import_video_dialog)
        self.top_menu.import_media_triggered.connect(lambda: self.asset_library.import_media_dialog("all"))
        self.asset_library.asset_selected.connect(self._on_asset_library_selected)
        self._preview_asset_clip: Optional[TimelineClipModel] = None
        self._preview_asset_start_t: float = 0.0
        self._preview_asset_vid_dur: float = 0.0
        self._asset_preview_timer = QTimer(self)
        self._asset_preview_timer.setInterval(40)
        self._asset_preview_timer.timeout.connect(self._render_asset_preview_frame)
        self.top_menu.copy_triggered.connect(self.copy_selection)
        self.top_menu.paste_triggered.connect(self.paste_selection)
        self.top_menu.select_all_triggered.connect(self.select_all)
        self.top_menu.slice_triggered.connect(self.timeline_view.slice_at_cursor)
        self.top_menu.crop_right_triggered.connect(self.timeline_view.crop_right_at_cursor)
        self.top_menu.crop_left_triggered.connect(self.timeline_view.crop_left_at_cursor)
        self.top_menu.duplicate_track_triggered.connect(self.timeline_view.duplicate_active_track)
        self.top_menu.import_audio_triggered.connect(self._import_audio_dialog)
        from ..core.i18n import tr as _tr_mw
        self.top_menu.add_umbrella_track_triggered.connect(lambda: self.add_track(_tr_mw("Payung V1 1", "Umbrella V1 1"), DeviceType.UMBRELLA_V1))
        self.top_menu.add_umbrella_v1_track_triggered.connect(lambda: self.add_track(_tr_mw("Payung V1 1", "Umbrella V1 1"), DeviceType.UMBRELLA_V1))
        self.top_menu.add_costume_track_triggered.connect(lambda: self.add_track(_tr_mw("Kostum 1", "Costume 1"), DeviceType.COSTUME))
        self.top_menu.add_leviwand_track_triggered.connect(lambda: self.add_track("Leviwand 1", DeviceType.LEVIWAND))

        self.inspector.property_changed.connect(self._on_inspector_modified)
        if hasattr(self.inspector, "master_dimmer_changed"):
            self.inspector.master_dimmer_changed.connect(self._on_brightness_changed)
        if hasattr(self.inspector, "canvas_wow_preset_requested"):
            self.inspector.canvas_wow_preset_requested.connect(self._on_canvas_wow_preset)
        if hasattr(self.inspector, "canvas_live_xform_changed"):
            self.inspector.canvas_live_xform_changed.connect(self._on_canvas_inspector_xform)
        if hasattr(self.inspector, "canvas_lock_kf_requested"):
            self.inspector.canvas_lock_kf_requested.connect(self._on_canvas_lock_kf)
        if hasattr(self.inspector, "canvas_jump_kf_requested"):
            self.inspector.canvas_jump_kf_requested.connect(self._on_canvas_jump_kf)
        if hasattr(self.inspector, "canvas_pulse_changed"):
            self.inspector.canvas_pulse_changed.connect(self._on_canvas_pulse_changed)

        self.status_bar.usb_status_clicked.connect(self.open_devices_info)

        self.timeline_toolbar.add_track_requested.connect(self.add_track)
        self.timeline_toolbar.play_clicked.connect(self.play)
        self.timeline_toolbar.pause_clicked.connect(self.pause)
        self.timeline_toolbar.stop_clicked.connect(self.stop)
        self.timeline_toolbar.chk_magnet.toggled.connect(self.timeline_view.set_magnet_enabled)
        if hasattr(self.timeline_toolbar, "cursor_guide_toggled"):
            self.timeline_toolbar.cursor_guide_toggled.connect(self.timeline_view.set_cursor_guide_enabled)
        if hasattr(self.timeline_toolbar, "follow_pink_toggled"):
            self.timeline_toolbar.follow_pink_toggled.connect(self._on_follow_pink_toggled)
        if hasattr(self.timeline_toolbar, "auto_marking_clicked"):
            self.timeline_toolbar.auto_marking_clicked.connect(self.open_smart_beat_marking_dialog)
        if hasattr(self.timeline_toolbar, "automate_to_marking_clicked"):
            self.timeline_toolbar.automate_to_marking_clicked.connect(self.open_marking_automation_dialog)
        if hasattr(self.timeline_toolbar, "beat_grid_toggled"):
            self.timeline_toolbar.beat_grid_toggled.connect(self._on_beat_grid_toggled)
        self.timeline_toolbar.global_brightness_changed.connect(self._on_brightness_changed)
        self.timeline_toolbar.play_bank_requested.connect(self._on_play_bank_requested)
        if hasattr(self.timeline_toolbar, "bank_sync_toggled"):
            self.timeline_toolbar.bank_sync_toggled.connect(self._on_bank_sync_toggled)
        self.timeline_toolbar.zoom_in_clicked.connect(lambda: self.timeline_view.set_zoom(self.timeline_view.ruler.pixels_per_second * 1.25))
        self.timeline_toolbar.zoom_out_clicked.connect(lambda: self.timeline_view.set_zoom(self.timeline_view.ruler.pixels_per_second * 0.8))
        if hasattr(self.timeline_toolbar, "zoom_fit_clicked"):
            self.timeline_toolbar.zoom_fit_clicked.connect(self.timeline_view.fit_timeline_to_view)

        if hasattr(self.timeline_toolbar, "video_toggled"):
            self.timeline_toolbar.video_toggled.connect(self._on_video_toggled)
        self.timeline_toolbar.live_mirror_toggled.connect(self._on_live_mirror_toggled)
        self.live_mirror = LiveMirrorStreamer()
        self.video_panel.close_requested.connect(lambda: self._on_video_toggled(False))
        self.video_panel.video_dropped.connect(self.load_video)

        self.timeline_view.audio_selected.connect(self._on_audio_track_selected)

        # Inspector Audio & Video connections
        self.inspector.request_load_audio.connect(self._import_audio_dialog)
        self.inspector.request_unload_audio.connect(self._on_audio_deleted)
        self.inspector.audio_volume_changed.connect(self._on_audio_volume_changed)
        self.inspector.audio_mute_toggled.connect(self._on_audio_mute_toggled)

        self.inspector.request_load_video.connect(self._import_video_dialog)
        self.inspector.request_unload_video.connect(self._on_video_deleted)
        self.inspector.video_volume_changed.connect(self._on_video_volume_changed)
        self.inspector.video_mute_toggled.connect(self._on_video_mute_toggled)
        self.inspector.video_preview_toggled.connect(self._on_video_toggled)
        self.inspector.auto_sync_beats_requested.connect(self.open_smart_beat_marking_dialog)
        self.inspector.save_favorite_requested.connect(self._on_save_favorite_preset)

        self.timeline_view.track_selected.connect(self._on_track_selected)
        self.timeline_view.track_name_changed.connect(self._on_track_name_changed)
        self.timeline_view.clip_selected.connect(self._on_clip_selected)
        self.timeline_view.clip_modified.connect(self._on_clip_modified)
        self.timeline_view.playhead_moved.connect(self._on_playhead_scrubbed)
        self.timeline_view.range_changed.connect(self._on_range_changed)
        self.timeline_view.audio_dropped.connect(self._load_audio_file)

        # Advance 3D Mode, Inline Master Canvas & Stage Blocking connections
        if hasattr(self.simulator, "mode_changed"):
            self.simulator.mode_changed.connect(self._on_stage_mode_changed)
        else:
            self.simulator.advance_mode_toggled.connect(self._on_advance_mode_toggled)
        if hasattr(self.simulator, "inline_canvas_stage"):
            self.simulator.inline_canvas_stage.canvas_edited.connect(self._on_inline_canvas_edited)
            self.simulator.inline_canvas_stage.blocking_edited.connect(self._on_inline_canvas_blocking_edited)
            if hasattr(self.simulator.inline_canvas_stage, "playhead_jump_requested"):
                self.simulator.inline_canvas_stage.playhead_jump_requested.connect(self._jump_playhead_from_canvas)
            if hasattr(self.simulator.inline_canvas_stage, "canvas_group_tab_changed"):
                self.simulator.inline_canvas_stage.canvas_group_tab_changed.connect(self._on_canvas_group_tab_changed)
            if hasattr(self.simulator.inline_canvas_stage, "group_filter_changed"):
                self.simulator.inline_canvas_stage.group_filter_changed.connect(self._on_stage_group_filter_changed)
        if hasattr(self.timeline_view, "master_canvas_track"):
            self.timeline_view.master_canvas_track.group_selected.connect(self._on_master_canvas_group_selected)
            self.timeline_view.master_canvas_track.canvas_modified.connect(self._on_inline_canvas_edited)
            self.timeline_view.master_canvas_track.canvas_dropped.connect(self._on_master_canvas_dropped)
            if hasattr(self.timeline_view.master_canvas_track, "playhead_jump_requested"):
                self.timeline_view.master_canvas_track.playhead_jump_requested.connect(self._jump_playhead_from_canvas)
            if hasattr(self.timeline_view.master_canvas_track, "target_group_changed"):
                self.timeline_view.master_canvas_track.target_group_changed.connect(self._on_canvas_group_tab_changed)
        if hasattr(self.simulator.advance_stage, "group_filter_changed"):
            self.simulator.advance_stage.group_filter_changed.connect(self._on_stage_group_filter_changed)
        self.timeline_view.blocking_track.formation_selected.connect(self._on_blocking_formation_selected)
        self.timeline_view.blocking_track.blocking_modified.connect(self._on_blocking_modified)
        self.simulator.advance_stage.add_blocking_requested.connect(self._on_add_blocking_requested)
        if hasattr(self.simulator.advance_stage, "save_blocking_preset_requested"):
            self.simulator.advance_stage.save_blocking_preset_requested.connect(self._prompt_save_custom_blocking_preset)
        if hasattr(self.simulator, "inline_canvas_stage"):
            self.simulator.inline_canvas_stage.add_blocking_preset_requested.connect(self._on_add_blocking_requested)
            self.simulator.inline_canvas_stage.save_blocking_preset_requested.connect(self._prompt_save_custom_blocking_preset)
        self.simulator.advance_stage.device_xyz_changed.connect(self._on_blocking_device_xyz_changed)
        if hasattr(self.simulator.advance_stage, "device_drag_started"):
            self.simulator.advance_stage.device_drag_started.connect(self._on_stage_device_drag_started)
        if hasattr(self.simulator.advance_stage, "device_drag_finished"):
            self.simulator.advance_stage.device_drag_finished.connect(self._on_stage_device_drag_finished)
        if hasattr(self.simulator.advance_stage, "multi_device_xyz_changed"):
            self.simulator.advance_stage.multi_device_xyz_changed.connect(self._on_blocking_multi_xyz_changed)
        if hasattr(self.simulator.advance_stage, "links_changed"):
            self.simulator.advance_stage.links_changed.connect(self._on_blocking_links_changed)
        self.simulator.advance_stage.all_facing_changed.connect(self._on_blocking_all_facing_changed)
        self.simulator.advance_stage.transition_dur_changed.connect(self._on_blocking_transition_dur_changed)
        self.simulator.advance_stage.export_3d_video_requested.connect(lambda: self.export_simulation_video_dialog("3d"))
        if hasattr(self.simulator.advance_stage, "center_rig_requested"):
            self.simulator.advance_stage.center_rig_requested.connect(self._on_center_stage_rig)
        self.timeline_view.audio_deleted.connect(self._on_audio_deleted)

    def _setup_shortcuts(self):
        # Register top menu actions into MainWindow with ApplicationShortcut context
        for act in [
            self.top_menu.act_new, self.top_menu.act_open, self.top_menu.act_import,
            self.top_menu.act_save, self.top_menu.act_save_as,
            self.top_menu.act_undo, self.top_menu.act_redo,
            self.top_menu.act_copy, self.top_menu.act_paste,
            self.top_menu.act_select_all,
            self.top_menu.act_slice, self.top_menu.act_crop_right,
            self.top_menu.act_crop_left,
            getattr(self.top_menu, "act_dup_device", getattr(self.top_menu, "act_duplicate_track", None))
        ]:
            if act is not None:
                act.setShortcutContext(Qt.ShortcutContext.ApplicationShortcut)
                self.addAction(act)

        # Connect Undo / Redo signals from toolbar and top menu
        self.top_menu.undo_triggered.connect(self.undo)
        self.top_menu.redo_triggered.connect(self.redo)
        self.timeline_toolbar.undo_clicked.connect(self.undo)
        self.timeline_toolbar.redo_clicked.connect(self.redo)

    def _setup_default_project(self):
        """Creates the initial default workspace: completely empty project (Requirement 3)."""
        self.project.tracks.clear()
        self.project.audio_path = None
        self.project.audio_duration = 0.0
        self.project.audio_start_time = 0.0
        self.project.undo_stack.clear()
        self.project.redo_stack.clear()
        self.audio_mgr.unload_audio()
        self.video_player.stop()
        self.video_player.setSource(QUrl())
        self.video_panel.unload_video()
        self.timeline_view.audio_track.set_video_waveform(np.zeros(0, dtype=np.float32), 0.0, None)
        self.timeline_view.refresh_tracks()
        self.inspector.set_clip(None)
        self._update_undo_redo_ui()

    def _on_track_selected(self, track: Optional[TrackModel]):
        if track is not None:
            self.simulator.set_active_device_type(track.device_type)
            if hasattr(self.simulator, "advance_stage"):
                sc = self.simulator.advance_stage.stage_canvas
                sc.selected_track_id = track.id
                sc.update()
        else:
            if hasattr(self.simulator, "advance_stage"):
                from ..core.i18n import tr as _tr_st
                sc = self.simulator.advance_stage.stage_canvas
                sc.selected_track_id = None
                self.simulator.advance_stage.lbl_sel_dev.setText(_tr_st("Tidak ada device dipilih", "No device selected"))
                sc.update()
        self.inspector.set_track(track)

    def _on_track_name_changed(self, track: TrackModel):
        self.simulator.canvas.update()
        self.status_bar.set_status(f"Track diubah menjadi '{track.name}'")
        self.inspector.set_track(track)

    def _on_clip_selected(self, clip: Optional[TimelineClipModel]):
        if clip is not None:
            self._clear_asset_preview()
        self.inspector.set_clip(clip)
        if clip:
            for t in self.project.tracks:
                if clip in t.clips:
                    self._on_track_selected(t)
                    break

    def add_track(self, name: str, device_type: DeviceType):
        self.project.push_undo_state()
        existing = [t for t in self.project.tracks if t.device_type == device_type]
        idx = len(existing) + 1
        if name and not any(tag in name for tag in ["1352", "58 Visual", "320 LED"]):
            track_name = name
        elif device_type == DeviceType.UMBRELLA:
            track_name = f"Payung {idx}"
        elif device_type == DeviceType.UMBRELLA_V1:
            track_name = f"Payung V1 {idx}"
        elif device_type == DeviceType.COSTUME:
            track_name = f"Kostum {idx}"
        else:
            track_name = f"Leviwand {idx}"

        new_track = self.project.add_track(track_name, device_type)
        # Ensure newly added device receives initial coordinates in all existing Stage Blocking keyframes
        forms = getattr(self.project, "blocking_formations", None) or []
        if forms:
            def_y = -0.9 if device_type == DeviceType.COSTUME else 0.0
            def_z = 0.90 if device_type == DeviceType.COSTUME else 1.8
            for fm in forms:
                if new_track.id not in fm.positions:
                    same_xs = [
                        float(fm.positions[t.id].get("x", 0.0))
                        for t in self.project.tracks
                        if t.id in fm.positions and (
                            is_umbrella_device(t.device_type) if is_umbrella_device(device_type) else t.device_type == device_type
                        )
                    ]
                    xs = same_xs or [float(p.get("x", 0.0)) for p in fm.positions.values()]
                    next_x = round((max(xs) + 1.5) if xs else 0.0, 2)
                    if next_x > 5.4:
                        next_x = round((min(xs) - 1.5) if xs else 0.0, 2)
                    next_x = max(-5.4, min(5.4, next_x))
                    facs = [str(p.get("facing", "front")).lower() for p in fm.positions.values()]
                    fac = facs[0] if facs else "front"
                    fm.set_pos(new_track.id, next_x, def_y, def_z, delay=0.0, facing=fac)
            if hasattr(self.timeline_view, "blocking_track"):
                self.timeline_view.blocking_track.update()
        try:
            from .master_canvas_studio import sync_new_track_into_master_canvas
            sync_new_track_into_master_canvas(self.project, new_track)
        except Exception:
            pass
        self.timeline_view.refresh_tracks()
        self.timeline_view.set_active_track(new_track)
        self._update_all_views()
        return new_track

    def _add_marking_at_playhead(self):
        tv = self.timeline_view
        if getattr(tv, "cursor_guide_enabled", True) and getattr(tv, "cursor_hover_time", None) is not None:
            target_t = float(tv.cursor_hover_time)
            src_lbl = "Guide"
        else:
            target_t = float(self.project.playhead_time)
            src_lbl = "Playhead"
        self.project.push_undo_state()
        m_count = len(self.project.markers) + 1
        self.project.add_marker(target_t, f"Cue {m_count}")
        self._update_undo_redo_ui()
        tv.ruler.update()
        tv.playhead_overlay.update()
        self.status_bar.show_message(f"Marker Cue {m_count} ditambahkan pada {target_t:.2f}s ({src_lbl})")

    def copy_selection(self):
        """Copies selected clips (or Master Canvas Keyframe / Layer / blocking block) into internal clipboard (Ctrl+C)."""
        self._clipboard_blocking = None
        self._clipboard_canvas_kf = None
        mct = getattr(self.timeline_view, "master_canvas_track", None)
        if mct is not None and mct.isVisible() and mct.selected_gid and mct.selected_kf_id:
            from .master_canvas_studio import _find_group_entry
            grp = _find_group_entry(self.project, mct.selected_gid)
            if grp is not None:
                kf_obj = next(
                    (mk for mk in ((grp.get("meta") or {}).get("media_keyframes") or []) if str(mk.get("id")) == str(mct.selected_kf_id)),
                    None,
                )
                if isinstance(kf_obj, dict):
                    self._clipboard_canvas_kf = {
                        "scale_x": int(kf_obj.get("scale_x", 100)),
                        "scale_y": int(kf_obj.get("scale_y", 100)),
                        "offset_x": int(kf_obj.get("offset_x", 0)),
                        "offset_y": int(kf_obj.get("offset_y", 0)),
                        "rotation": int(kf_obj.get("rotation", 0)),
                    }
                    self._clipboard_canvas_gid = None
                    self.clipboard_clips = []
                    self.status_bar.show_message("Disalin Keyframe Master Canvas (Ctrl+C)")
                    return
        bt = getattr(self.timeline_view, "blocking_track", None)
        if bt is not None and bt.isVisible() and bt.selected_formation is not None and not self.timeline_view.selected_clips:
            self._clipboard_blocking = bt.copy_selected_formation()
            self.clipboard_clips = []
            self._clipboard_canvas_gid = None
            if self._clipboard_blocking:
                self.status_bar.show_message(f"Disalin blocking '{self._clipboard_blocking.get('name', 'Formasi')}' (Ctrl+C)")
            return
        cgids = self.timeline_view._collect_target_canvas_gids(None) if hasattr(self.timeline_view, "_collect_target_canvas_gids") else []
        if mct is not None and len(cgids) == 1 and (mct.selected_gid == cgids[0] or all(
            isinstance(getattr(c, "canvas_meta", None), dict) and c.canvas_meta.get("canvas_group_id") == cgids[0]
            for c in (self.timeline_view.selected_clips or [])
        )):
            from .master_canvas_studio import _find_group_entry
            grp = _find_group_entry(self.project, cgids[0])
            if grp is not None and grp.get("lead_clip") is not None:
                self._clipboard_canvas_gid = grp["lead_clip"].to_dict()
                self.clipboard_clips = []
                self.status_bar.show_message(f"Disalin layer Master Canvas '{grp['title']}' (Ctrl+C)")
                return
        self._clipboard_canvas_gid = None
        self.clipboard_clips = self.timeline_view.copy_selected_clips()
        if self.clipboard_clips:
            self.status_bar.show_message(f"Disalin {len(self.clipboard_clips)} klip ke clipboard")

    def paste_selection(self):
        """Pastes copied blocking block / Master Canvas Keyframe / Layer at playhead OR activates floating paste mode (Ctrl+V)."""
        bt = getattr(self.timeline_view, "blocking_track", None)
        if getattr(self, "_clipboard_blocking", None) and bt is not None and bt.isVisible():
            pasted = bt.paste_formation_dict(self._clipboard_blocking, self.project.playhead_time)
            if pasted:
                self.status_bar.show_message(f"Blocking '{pasted.name}' ditempel di {pasted.start_time:.2f}s (Ctrl+V)")
            return
        mct = getattr(self.timeline_view, "master_canvas_track", None)
        kf_snap = getattr(self, "_clipboard_canvas_kf", None)
        if isinstance(kf_snap, dict) and mct is not None:
            from .master_canvas_studio import find_active_canvas_group, _find_group_entry, upsert_canvas_motion_keyframe_dict
            tgt_grp = (
                _find_group_entry(self.project, mct.selected_gid)
                if mct.selected_gid
                else find_active_canvas_group(self.project, self.project.playhead_time, self.inspector.current_clip, target_group=mct.active_target_group)
            )
            if tgt_grp is not None:
                pasted_kf_id = upsert_canvas_motion_keyframe_dict(self.project, tgt_grp["gid"], self.project.playhead_time, kf_snap, push_undo=True)
                if pasted_kf_id:
                    mct.selected_gid = tgt_grp["gid"]
                    mct.selected_kf_id = pasted_kf_id
                    mct.update()
                    self._update_undo_redo_ui()
                    self._render_current_frame()
                    self.status_bar.show_message(f"Keyframe Master Canvas ditempel di {self.project.playhead_time:.2f}s (Ctrl+V)")
                    return
        c_snap = getattr(self, "_clipboard_canvas_gid", None)
        if isinstance(c_snap, dict):
            import copy, uuid
            from ..core.project import TimelineClipModel
            from .v34_dialogs import resync_canvas_clips_with_blocking, _DYN_CANVAS_BOUNDS_CACHE
            from .master_canvas_studio import _find_group_entry, CANVAS_ENGINE_VER
            t_paste = round(max(0.0, float(self.project.playhead_time)), 3)
            self.project.push_undo_state()
            new_gid = uuid.uuid4().hex[:10]
            tg = str(getattr(mct, "active_target_group", "umbrella") or "umbrella").lower()
            if tg == "all":
                target_tracks = [t for t in self.project.tracks if t.device_type in (DeviceType.UMBRELLA, DeviceType.UMBRELLA_V1, DeviceType.COSTUME)] or list(self.project.tracks)
            elif tg == "costume":
                target_tracks = [t for t in self.project.tracks if t.device_type == DeviceType.COSTUME] or list(self.project.tracks)
            else:
                target_tracks = [t for t in self.project.tracks if t.device_type in (DeviceType.UMBRELLA, DeviceType.UMBRELLA_V1)] or list(self.project.tracks)
            for trk in target_tracks:
                cl = TimelineClipModel.from_dict(copy.deepcopy(c_snap))
                cl.id = uuid.uuid4().hex[:8]
                cl.start_time = t_paste
                cl.canvas_meta = copy.deepcopy(getattr(cl, "canvas_meta", None) or {})
                cl.canvas_meta["canvas_group_id"] = new_gid
                cl.canvas_meta["canvas_group_start"] = t_paste
                cl.canvas_meta["target_group"] = tg
                cl.canvas_meta["canvas_engine_ver"] = CANVAS_ENGINE_VER
                trk.add_clip(cl)
                trk.resolve_clip_overlaps(cl)
            _DYN_CANVAS_BOUNDS_CACHE.clear()
            resync_canvas_clips_with_blocking(self.project)
            self.project.sync_end_range_after_edit()
            self.project.is_modified = True
            self.timeline_view.refresh_tracks()
            grp = _find_group_entry(self.project, new_gid)
            if mct is not None and grp is not None:
                mct._select_group_in_timeline(grp)
            self._render_current_frame()
            self._update_undo_redo_ui()
            self.status_bar.show_message(f"Layer Master Canvas ditempel di {t_paste:.2f}s (Ctrl+V)")
            return
        if self.clipboard_clips:
            self.timeline_view.start_floating_paste(self.clipboard_clips, fixed_duration=True)
            self.status_bar.show_message("Mode Tempel (Durasi Asli): Arahkan kursor lalu klik 1x pada track untuk menempel materi (Esc untuk batal)")

    def select_all(self):
        """Selects all clips across all tracks on timeline (Ctrl+A)."""
        self.timeline_view.select_all()
        count = len(self.timeline_view.selected_clips)
        if count > 0:
            self.status_bar.show_message(f"Dipilih semua {count} klip")

    def delete_selection(self):
        """Deletes selected Master Canvas keyframe, Master Canvas group, clips, blocking block(s), marking, or audio track."""
        bt = getattr(self.timeline_view, "blocking_track", None)
        mct = getattr(self.timeline_view, "master_canvas_track", None)
        if mct is not None and mct.isVisible() and mct.selected_gid and mct.selected_kf_id:
            from .master_canvas_studio import delete_canvas_motion_keyframe
            if delete_canvas_motion_keyframe(self.project, mct.selected_gid, kf_id=mct.selected_kf_id, push_undo=True):
                mct.selected_kf_id = None
                mct.update()
                self._update_undo_redo_ui()
                self._render_current_frame()
                self._update_status_bar()
                self.status_bar.show_message("Keyframe Master Canvas dihapus (Del)")
                return

        has_clips = bool(self.timeline_view.selected_clips)
        all_sel_in_mct = bool(
            has_clips
            and mct is not None
            and mct.selected_gid
            and all(
                isinstance(getattr(c, "canvas_meta", None), dict)
                and str(c.canvas_meta.get("canvas_group_id")) == str(mct.selected_gid)
                for c in self.timeline_view.selected_clips
            )
        )
        has_mct_gid = bool(mct is not None and mct.isVisible() and mct.selected_gid and (not has_clips or all_sel_in_mct))
        has_blocks = bool(bt is not None and bt.isVisible() and (bt.selected_formations or bt.selected_formation is not None))

        if has_clips or has_mct_gid or has_blocks:
            self.project.push_undo_state()
            msgs = []
            if has_mct_gid:
                if mct.delete_group(mct.selected_gid, push_undo=False):
                    msgs.append("layer Master Canvas")
            elif has_clips:
                count = len(self.timeline_view.selected_clips)
                self.timeline_view.delete_selected_clips()
                msgs.append(f"{count} klip")
            if has_blocks:
                b_cnt = len(bt.selected_formations) if bt.selected_formations else 1
                if bt.delete_selected_formation(push_undo=False):
                    msgs.append(f"{b_cnt} blocking")
            if msgs:
                self.status_bar.show_message(f"Dihapus {' & '.join(msgs)} (Del)")
            self._update_undo_redo_ui()
            self._render_current_frame()
            self._update_status_bar()
            return

        sel_mid = getattr(self.timeline_view.ruler, "selected_marker_id", None)
        if sel_mid:
            marker_obj = next((m for m in self.project.markers if m.id == sel_mid), None)
            m_label = marker_obj.label if marker_obj else sel_mid
            self.project.remove_marker(sel_mid)
            self.timeline_view.ruler.selected_marker_id = None
            self.timeline_view.ruler.update()
            self.timeline_view.playhead_overlay.update()
            self.status_bar.show_message(f"Marking '{m_label}' dihapus (Del)")
            return

        if getattr(self.timeline_view.audio_track, "is_selected", False) and self.project.audio_path:
            self.timeline_view.audio_track.delete_audio()
            self.status_bar.show_message("Audio track dihapus")

    def undo(self):
        """Reverts project state to previous snapshot (Ctrl+Z)."""
        if hasattr(self, "inspector") and hasattr(self.inspector, "flush_pending_undo"):
            self.inspector.flush_pending_undo()
        self._xyz_spin_undo_locked = False

        sel_ids = [c.id for c in getattr(self.timeline_view, "selected_clips", [])]
        bt = getattr(self.timeline_view, "blocking_track", None)
        sel_form_ids = [f.id for f in getattr(bt, "selected_formations", [])] if bt else []
        prim_form_id = getattr(getattr(bt, "selected_formation", None), "id", None) if bt else None
        mct = getattr(self.timeline_view, "master_canvas_track", None)
        mct_gid = getattr(mct, "selected_gid", None) if mct else None
        mct_kf = getattr(mct, "selected_kf_id", None) if mct else None
        cur_track_idx = -1
        if hasattr(self.timeline_view, "active_track") and self.timeline_view.active_track in self.project.tracks:
            cur_track_idx = self.project.tracks.index(self.timeline_view.active_track)

        if self.project.undo():
            self._sync_after_undo_redo(sel_ids, cur_track_idx, sel_form_ids, prim_form_id, mct_gid=mct_gid, mct_kf=mct_kf)
            self._update_undo_redo_ui()
            self._schedule_quick_autosave()
            self.status_bar.show_message("Undo: Berhasil dikembalikan ke status sebelumnya (Ctrl+Z)")

    def redo(self):
        """Restores undone project state (Ctrl+Shift+Z / Ctrl+Y)."""
        if hasattr(self, "inspector") and hasattr(self.inspector, "flush_pending_undo"):
            self.inspector.flush_pending_undo()
        self._xyz_spin_undo_locked = False

        sel_ids = [c.id for c in getattr(self.timeline_view, "selected_clips", [])]
        bt = getattr(self.timeline_view, "blocking_track", None)
        sel_form_ids = [f.id for f in getattr(bt, "selected_formations", [])] if bt else []
        prim_form_id = getattr(getattr(bt, "selected_formation", None), "id", None) if bt else None
        mct = getattr(self.timeline_view, "master_canvas_track", None)
        mct_gid = getattr(mct, "selected_gid", None) if mct else None
        mct_kf = getattr(mct, "selected_kf_id", None) if mct else None
        cur_track_idx = -1
        if hasattr(self.timeline_view, "active_track") and self.timeline_view.active_track in self.project.tracks:
            cur_track_idx = self.project.tracks.index(self.timeline_view.active_track)

        if self.project.redo():
            self._sync_after_undo_redo(sel_ids, cur_track_idx, sel_form_ids, prim_form_id, mct_gid=mct_gid, mct_kf=mct_kf)
            self._update_undo_redo_ui()
            self._schedule_quick_autosave()
            self.status_bar.show_message("Redo: Perubahan dipulihkan (Ctrl+Y)")

    def _sync_after_undo_redo(
        self,
        sel_ids: list,
        cur_track_idx: int,
        sel_form_ids: Optional[list] = None,
        prim_form_id: Optional[str] = None,
        mct_gid: Optional[str] = None,
        mct_kf: Optional[str] = None,
    ):
        self.timeline_view.refresh_tracks()
        mct = getattr(self.timeline_view, "master_canvas_track", None)
        if mct is not None:
            from .master_canvas_studio import _find_group_entry
            restored_grp = _find_group_entry(self.project, mct_gid) if mct_gid else None
            if restored_grp is not None:
                mct.selected_gid = mct_gid
                kfs = (restored_grp.get("meta") or {}).get("media_keyframes") or []
                mct.selected_kf_id = mct_kf if (mct_kf and any(str(mk.get("id")) == str(mct_kf) for mk in kfs)) else None
            else:
                mct.selected_gid = None
                mct.selected_kf_id = None
            mct.update()

        new_selected = []
        for t in self.project.tracks:
            for c in t.clips:
                if c.id in sel_ids:
                    new_selected.append(c)
        self.timeline_view.selected_clips = new_selected

        bt = getattr(self.timeline_view, "blocking_track", None)
        if bt is not None:
            bt.project = self.project
            forms = getattr(self.project, "blocking_formations", [])
            restored_forms = [f for f in forms if sel_form_ids and f.id in sel_form_ids]
            prim_f = next((f for f in forms if prim_form_id and f.id == prim_form_id), None)
            if restored_forms:
                bt.set_selected_formations(restored_forms)
                if prim_f is not None:
                    bt.selected_formation = prim_f
            elif prim_f is not None:
                bt.set_selected_formation(prim_f)
            else:
                bt.set_selected_formation(None)
            bt.update()

        if 0 <= cur_track_idx < len(self.project.tracks):
            self.timeline_view.active_track = self.project.tracks[cur_track_idx]
        elif self.project.tracks:
            self.timeline_view.active_track = self.project.tracks[0]
        else:
            self.timeline_view.active_track = None

        if new_selected:
            self.inspector.set_clip(new_selected[-1])
        elif self.timeline_view.active_track:
            self.inspector.set_track(self.timeline_view.active_track)
        else:
            self.inspector.set_clip(None)

        try:
            from .v34_dialogs import _DYN_CANVAS_BOUNDS_CACHE
            _DYN_CANVAS_BOUNDS_CACHE.clear()
        except Exception:
            pass
        self._resync_canvas_blocking_clips()
        self._update_all_views()
        # Sync 3D/2D Stage XYZ pill spinboxes to restored positions after Undo/Redo!
        if hasattr(self, "simulator") and hasattr(self.simulator, "advance_stage"):
            adv = self.simulator.advance_stage
            tid = adv.stage_canvas.selected_track_id
            if tid:
                pos = adv.stage_canvas.positions_map.get(tid)
                if pos is not None:
                    fac = "front" if pos[3] > 0.7 else "up"
                    t_name = next((t.name for t in self.project.tracks if t.id == tid), tid)
                    sel_f = bt.selected_formation if bt is not None else None
                    dly = sel_f.get_pos(tid).get("delay", 0.0) if sel_f is not None else adv.spin_delay.value()
                    adv.set_selected_device_values(t_name, pos[0], pos[1], pos[2], dly, fac)

    def _update_undo_redo_ui(self):
        can_undo = bool(self.project and getattr(self.project, "undo_stack", None))
        can_redo = bool(self.project and getattr(self.project, "redo_stack", None))
        if hasattr(self, "timeline_toolbar"):
            if hasattr(self.timeline_toolbar, "btn_undo"):
                self.timeline_toolbar.btn_undo.setEnabled(can_undo)
            if hasattr(self.timeline_toolbar, "btn_redo"):
                self.timeline_toolbar.btn_redo.setEnabled(can_redo)
        if hasattr(self, "top_menu"):
            if hasattr(self.top_menu, "act_undo"):
                self.top_menu.act_undo.setEnabled(can_undo)
            if hasattr(self.top_menu, "act_redo"):
                self.top_menu.act_redo.setEnabled(can_redo)

    def keyPressEvent(self, event: QKeyEvent):
        mods = event.modifiers()
        if (mods & Qt.KeyboardModifier.ControlModifier) and (mods & Qt.KeyboardModifier.ShiftModifier) and (mods & Qt.KeyboardModifier.AltModifier):
            if event.key() == Qt.Key.Key_M:
                self._prompt_owner_pro_unlock()
                return
        if mods & Qt.KeyboardModifier.ControlModifier:
            k = event.key()
            if k == Qt.Key.Key_C:
                self.copy_selection()
                return
            elif k == Qt.Key.Key_V:
                self.paste_selection()
                return
            elif k == Qt.Key.Key_A:
                self.select_all()
                return
            elif k == Qt.Key.Key_Z:
                if event.modifiers() & Qt.KeyboardModifier.ShiftModifier:
                    self.redo()
                else:
                    self.undo()
                return
            elif k == Qt.Key.Key_Y:
                self.redo()
                return
            elif k == Qt.Key.Key_S:
                if event.modifiers() & Qt.KeyboardModifier.ShiftModifier:
                    self.save_as_dialog()
                else:
                    self.save_project()
                return
        elif event.key() in (Qt.Key.Key_Delete, Qt.Key.Key_Backspace):
            self.delete_selection()
            return
        super().keyPressEvent(event)

    def _toggle_play_pause(self):
        if self.is_playing:
            self.pause()
        else:
            self.play()

    def _on_video_media_status_changed(self, status):
        if status in (QMediaPlayer.MediaStatus.LoadedMedia, QMediaPlayer.MediaStatus.BufferedMedia):
            if self._video_pending_seek_ms is not None:
                pos = self._video_pending_seek_ms
                self._video_pending_seek_ms = None
                self.video_player.setPosition(pos)
            if self._video_want_playing and self.video_player.playbackState() != QMediaPlayer.PlaybackState.PlayingState:
                self.video_player.setPlaybackRate(self.playback_speed)
                self.video_player.play()

    def _on_default_audio_device_changed(self, device_name: str):
        """Hot-swaps reference video player's audio output whenever headset/speaker changes."""
        try:
            new_dev = QMediaDevices.defaultAudioOutput()
            if not new_dev.isNull():
                was_playing = (
                    self.video_player.playbackState() == QMediaPlayer.PlaybackState.PlayingState
                    or self._video_want_playing
                )
                pos_ms = self.video_player.position()
                old_out = self.video_audio_output
                new_out = QAudioOutput(new_dev, self)
                new_out.setVolume(self.video_volume)
                new_out.setMuted(self.video_muted)
                self.video_audio_output = new_out
                self.video_player.setAudioOutput(new_out)
                if old_out is not None:
                    old_out.deleteLater()
                if was_playing and self.video_panel.current_video_path:
                    if pos_ms > 0:
                        self.video_player.setPosition(pos_ms)
                    self.video_player.setPlaybackRate(self.playback_speed)
                    self.video_player.play()
        except Exception as e:
            print("Video audio device hot-swap warning:", e)
        if hasattr(self, "statusBar") and self.statusBar():
            self.statusBar().showMessage(f"Audio output aktif: {device_name}", 3500)

    def _sync_video_audio(self, time_sec: float, should_play: bool):
        vpath = self.video_panel.current_video_path
        if not vpath:
            return
        vid_offset = getattr(self.timeline_view.audio_track, "video_start_time", 0.0)
        vid_dur = self.video_panel.video_duration if self.video_panel.video_duration > 0.1 else 3600.0
        rel_v = time_sec - vid_offset
        if 0.0 <= rel_v < vid_dur:
            target_ms = max(0, int(rel_v * 1000))
            self._video_want_playing = bool(should_play)
            if self.video_player.mediaStatus() == QMediaPlayer.MediaStatus.LoadingMedia:
                self._video_pending_seek_ms = target_ms
            elif abs(self.video_player.position() - target_ms) > 50 or not should_play:
                self.video_player.setPosition(target_ms)
            if should_play:
                self.video_player.setPlaybackRate(self.playback_speed)
                self.video_player.play()
        else:
            self._video_want_playing = False
            self.video_player.pause()

    def _get_bank_sync_time(self, timeline_sec: float) -> float:
        """Converts global timeline time into bank-relative playback time starting from Pink start_range."""
        return max(0.0, float(timeline_sec) - float(getattr(self.project, "start_range", 0.0)))

    def play(self):
        self._clear_asset_preview()
        # Start from pink start handle if playhead is at origin or outside range
        if (self.project.playhead_time < self.project.start_range or
            self.project.playhead_time >= self.project.end_range or
            self.project.playhead_time <= 0.05):
            self.project.playhead_time = self.project.start_range
            self._update_playhead_ui(self.project.playhead_time)

        self.is_playing = True
        self._last_playback_tick25 = -1
        self._playback_start_wall = time.perf_counter()
        self._playback_start_proj_t = self.project.playhead_time
        self._last_usb_sync_heartbeat = time.perf_counter()
        audio_offset = getattr(self.project, "audio_start_time", 0.0)
        audio_dur = float(getattr(self.project, "audio_duration", 0.0) or 0.0)
        in_audio_window = (
            self.audio_mgr.is_loaded()
            and self.project.playhead_time >= audio_offset - 0.05
            and (audio_dur <= 0.0 or self.project.playhead_time < audio_offset + audio_dur - 0.05)
        )
        if in_audio_window:
            self._dac_anchor_ready = False
            self._dac_anchor_init_pos_ms = max(0, int((self.project.playhead_time - audio_offset) * 1000.0))
            self._audio_wait_deadline = time.perf_counter() + 1.5
        else:
            self._dac_anchor_ready = True
            self._dac_anchor_init_pos_ms = 0
            self._audio_wait_deadline = 0.0

        # Proactively warm upcoming video frames at current playhead so jumping straight into any MP4/[CANVAS] clip is 0ms!
        ph_now = float(self.project.playhead_time)
        seen_vp = set()
        for _tr in self.project.tracks:
            for _cl in _tr.clips:
                if _cl.asset_type == "video" and _cl.asset_path and _cl.asset_path not in seen_vp:
                    if _cl.end_time >= ph_now and _cl.start_time <= ph_now + 8.0:
                        seen_vp.add(_cl.asset_path)
                        _rel = max(0.0, ph_now - _cl.start_time) * max(0.05, float(getattr(_cl, "speed", 1.0)))
                        _st_v = max(0.0, float(getattr(_cl, "offset_time", 0.0))) + _rel
                        FrameProcessor.prewarm_video_cache(_cl.asset_path, max_frames=360, start_sec=_st_v)

        self.audio_mgr.player.setPlaybackRate(self.playback_speed)
        self.audio_mgr.play(self.project.playhead_time, audio_offset)
        self._sync_video_audio(self.project.playhead_time, should_play=True)
        self.playback_timer.start()
        if hasattr(self.simulator, "set_transport_state"):
            self.simulator.set_transport_state(True, self.project.playhead_time)

        sync = ControllerLiveSync.instance()
        if sync.enabled:
            sync.sync(self._get_bank_sync_time(self.project.playhead_time), is_playing=True, force_play_cmd=True)

    def pause(self):
        self.is_playing = False
        self._last_playback_tick25 = -1
        self.audio_mgr.pause()
        self._video_want_playing = False
        self.video_player.pause()
        self.playback_timer.stop()
        self._playback_start_proj_t = self.project.playhead_time
        self._dac_anchor_ready = True
        if hasattr(self.simulator, "set_transport_state"):
            self.simulator.set_transport_state(False, self.project.playhead_time)

        sync = ControllerLiveSync.instance()
        if sync.enabled:
            sync.sync(self._get_bank_sync_time(self.project.playhead_time), is_playing=False, force_play_cmd=True)
        QTimer.singleShot(80, self._poll_usb_devices)

    def stop(self):
        self.is_playing = False
        self._last_playback_tick25 = -1
        self.audio_mgr.stop()
        self._video_want_playing = False
        self._video_pending_seek_ms = None
        self.video_player.stop()
        self.playback_timer.stop()
        self.project.playhead_time = self.project.start_range
        self._playback_start_proj_t = self.project.start_range
        self._playback_start_wall = time.perf_counter()
        self._dac_anchor_ready = True
        self._update_playhead_ui(self.project.playhead_time)
        if hasattr(self.simulator, "set_transport_state"):
            self.simulator.set_transport_state(False, self.project.playhead_time)
        self._render_current_frame()
        if self.video_panel.isVisible():
            self.video_panel.seek(self.project.start_range)

        sync = ControllerLiveSync.instance()
        if sync.enabled:
            sync.sync(0.0, is_playing=False, force_play_cmd=True)
        QTimer.singleShot(80, self._poll_usb_devices)

    def _on_playback_tick(self):
        audio_offset = getattr(self.project, "audio_start_time", 0.0)
        vid_offset = getattr(self.timeline_view.audio_track, "video_start_time", 0.0)
        now_perf = time.perf_counter()
        elapsed = now_perf - self._playback_start_wall
        wall_time = self._playback_start_proj_t + (elapsed * self.playback_speed)
        sync = ControllerLiveSync.instance()

        # 1. Hardware Master Clock: Compensate WASAPI warmup latency (~0.1-0.75s) then track soundcard DAC
        new_time = wall_time
        audio_dur = float(getattr(self.project, "audio_duration", 0.0) or 0.0)
        aud_end = audio_offset + audio_dur
        if (self.audio_mgr.is_loaded() and
            self.audio_mgr.player.playbackState() == QMediaPlayer.PlaybackState.PlayingState and
            self._playback_start_proj_t >= audio_offset - 0.05 and
            (audio_dur <= 0.0 or wall_time < aud_end - 0.02)):
            pos_ms = self.audio_mgr.player.position()
            dac_time = (pos_ms / 1000.0) + audio_offset
            if not getattr(self, "_dac_anchor_ready", True):
                dac_started = (pos_ms > self._dac_anchor_init_pos_ms + 15) or (
                    self._dac_anchor_init_pos_ms == 0 and pos_ms >= 20
                )
                if dac_started:
                    self._dac_anchor_ready = True
                    self._playback_start_wall = now_perf
                    self._playback_start_proj_t = dac_time
                    new_time = dac_time
                    if sync.enabled:
                        sync.sync(self._get_bank_sync_time(new_time), is_playing=True, force_play_cmd=True)
                elif now_perf < getattr(self, "_audio_wait_deadline", 0.0) and self.audio_mgr.player.error() == QMediaPlayer.Error.NoError:
                    # Wait until speaker DAC starts advancing so visual/LED don't jump ahead of audio
                    self._playback_start_wall = now_perf
                    return
                else:
                    self._dac_anchor_ready = True
                    self._playback_start_wall = now_perf
                    self._playback_start_proj_t = max(self.project.playhead_time, dac_time)
                    new_time = self._playback_start_proj_t
            else:
                # Silky-smooth 60+ Hz continuous timeline progression locked to audio DAC.
                # Compensates for Windows WASAPI 93ms discrete step quantization so playhead never freezes or skips.
                drift = (dac_time + 0.046) - wall_time
                if abs(dac_time - wall_time) > 0.35:
                    # Large desync (e.g. user seeked or driver buffer stall): hard re-anchor
                    self._playback_start_wall = now_perf
                    self._playback_start_proj_t = dac_time
                    new_time = dac_time
                elif abs(drift) > 0.06:
                    # Gentle PLL clock slew for sustained hardware crystal drift (< 3ms/sec adjustment)
                    self._playback_start_proj_t += drift * 0.08
                    new_time = self._playback_start_proj_t + (elapsed * self.playback_speed)
                else:
                    new_time = wall_time
        elif (self.video_panel.current_video_path and
              self.video_player.playbackState() == QMediaPlayer.PlaybackState.PlayingState and
              not self.video_muted):
            pos_ms = self.video_player.position()
            dac_time = (pos_ms / 1000.0) + vid_offset
            drift = (dac_time + 0.046) - wall_time
            if abs(dac_time - wall_time) > 0.35:
                self._playback_start_wall = now_perf
                self._playback_start_proj_t = dac_time
                new_time = dac_time
            elif abs(drift) > 0.06:
                self._playback_start_proj_t += drift * 0.08
                new_time = self._playback_start_proj_t + (elapsed * self.playback_speed)
            else:
                new_time = wall_time

        if new_time >= self.project.end_range:
            if hasattr(self, "timeline_toolbar") and self.timeline_toolbar.btn_loop.isChecked():
                # Seamless Sequence Loop back to start_range
                new_time = self.project.start_range
                self.project.playhead_time = new_time
                self._playback_start_wall = time.perf_counter()
                self._playback_start_proj_t = new_time
                self._last_usb_sync_heartbeat = time.perf_counter()
                if self.audio_mgr.is_loaded() and new_time >= audio_offset - 0.05 and (audio_dur <= 0.0 or new_time < aud_end - 0.05):
                    self._dac_anchor_ready = False
                    self._dac_anchor_init_pos_ms = max(0, int((new_time - audio_offset) * 1000.0))
                    self._audio_wait_deadline = time.perf_counter() + 1.5
                self.audio_mgr.play(new_time, audio_offset)
                self._sync_video_audio(new_time, should_play=True)
                self._update_playhead_ui(new_time)
                self._render_current_frame()
                if self.video_panel.isVisible():
                    self.video_panel.seek(new_time)
                if sync.enabled:
                    sync.sync(0.0, is_playing=True, force_play_cmd=True)
                return
            else:
                self.stop()
                return

        self.project.playhead_time = new_time
        self._update_playhead_ui(new_time)

        # At 50 Hz (20ms), check whether 25 FPS LED frame stepped OR 3D Stage Blocking is actively transitioning:
        # - Static blocking on odd 20ms sub-ticks skips LED/3D redraw completely (0.0ms overhead!)
        # - Moving 3D blocking transitions interpolate smoothly at full 50 FPS!
        tick25 = int(new_time * 25.0)
        in_3d_trans = False
        if getattr(self.simulator, "advance_mode", False) or getattr(self.simulator, "canvas_mode", False):
            forms = getattr(self.project, "blocking_formations", None)
            if forms and len(forms) >= 2:
                ordered_f = sorted(forms, key=lambda f: f.start_time)
                for _fi in range(1, len(ordered_f)):
                    if ordered_f[_fi - 1].end_time - 0.01 <= new_time <= ordered_f[_fi].start_time + 0.01:
                        in_3d_trans = True
                        break

        if tick25 != self._last_playback_tick25 or in_3d_trans:
            stepped_25 = (tick25 != self._last_playback_tick25)
            self._last_playback_tick25 = tick25
            self._render_current_frame()
            if stepped_25 and self.video_panel.isVisible():
                self.video_panel.display_frame_at(new_time, is_continuous=True)

        # Lightweight periodic drift-correction heartbeat every 2.0s during USB Live Sync
        if sync.enabled:
            if (now_perf - self._last_usb_sync_heartbeat) >= 2.0:
                self._last_usb_sync_heartbeat = now_perf
                sync.sync(self._get_bank_sync_time(new_time), is_playing=True, force_play_cmd=False)

    def _on_playhead_scrubbed(self, time_sec: float):
        self._clear_asset_preview()
        self._last_playback_tick25 = -1
        self.project.playhead_time = time_sec
        self._playback_start_proj_t = time_sec
        self._playback_start_wall = time.perf_counter()
        self.timeline_toolbar.set_playhead_time(time_sec)
        audio_offset = getattr(self.project, "audio_start_time", 0.0)
        if self.is_playing and self.audio_mgr.is_loaded():
            self._dac_anchor_ready = False
            self._dac_anchor_init_pos_ms = max(0, int((time_sec - audio_offset) * 1000.0))
            self._audio_wait_deadline = time.perf_counter() + 1.0
        self.audio_mgr.seek(time_sec, audio_offset)
        self._sync_video_audio(time_sec, should_play=self.is_playing)
        self._render_current_frame()
        if self.video_panel.isVisible():
            self.video_panel.seek(time_sec)
        sync = ControllerLiveSync.instance()
        if sync.enabled:
            sync.sync(self._get_bank_sync_time(time_sec), is_playing=self.is_playing, force_play_cmd=False)

    def _on_range_changed(self, start_sec: float, end_sec: float):
        self.timeline_toolbar.set_range(start_sec, end_sec)
        self._update_status_bar()

    def _on_follow_pink_toggled(self, enabled: bool):
        self.project.auto_follow_pink = bool(enabled)
        if enabled:
            self.project.sync_end_range_after_edit()
            self.timeline_toolbar.set_range(self.project.start_range, self.project.end_range)
            self.timeline_view.ruler.update()
            self.timeline_view.playhead_overlay.update()
            self.status_bar.show_message("Follow Pink AKTIF — batas pink otomatis mengikuti materi terakhir.")
        else:
            self.project._manual_end_range = True
            self.status_bar.show_message("Follow Pink OFF — batas pink tetap di posisi manual Anda.")

    def _update_playhead_ui(self, time_sec: float):
        ms_i = int(time_sec * 1000.0)
        if getattr(self, "_last_toolbar_time_ms", None) != ms_i:
            self._last_toolbar_time_ms = ms_i
            self.timeline_toolbar.set_playhead_time(time_sec)
            if hasattr(self.simulator, "set_transport_state"):
                self.simulator.set_transport_state(self.is_playing, time_sec)
        self.timeline_view.set_playhead_time(time_sec)

    def _render_current_frame(self):
        """Samples ALL active tracks at current playhead and renders them simultaneously in simulator canvas (Requirement 4)."""
        curr_t = self.project.playhead_time
        tracks_render_data = []

        active_clip_selected = self.inspector.current_clip
        lw_mode = getattr(self.simulator.canvas, "leviwand_mode", "Orbit")
        pov_extract_mode = "spin" if lw_mode in ("Spinning", "Spin") else "orbit"
        memo_cache = {}
        canvas_xf_cache = {}
        self._shared_canvas_frames = {}
        # Lock discrete 25 FPS media sampling time during 1.0x playback to eliminate timer-jitter frame dupes/skips!
        media_sample_t = (int(curr_t * 25.0) / 25.0) if (self.is_playing and abs(self.playback_speed - 1.0) < 1e-3) else curr_t
        self._last_media_sample_t = media_sample_t
        master_fx_clips = getattr(self.project, "master_fx_clips", None) or []
        active_mfx = [fx for fx in master_fx_clips if fx.start_time <= curr_t <= fx.end_time]
        mfx_sig = tuple(
            (fx.id, fx.fx_type, round(float(fx.intensity), 2), tuple(fx.color), round(curr_t - fx.start_time, 3))
            for fx in active_mfx
        ) if active_mfx else ()

        any_solo = any(getattr(t, "solo", False) for t in self.project.tracks)
        for track in self.project.tracks:
            track.project = self.project
            if track.muted:
                continue
            if any_solo and not getattr(track, "solo", False):
                continue

            clip_found = None
            active_clips_on_track = []
            for clip in track.clips:
                if clip.start_time <= curr_t <= clip.end_time:
                    active_clips_on_track.append(clip)
                    if clip_found is None:
                        clip_found = clip

            led_colors = []
            pov_buffers = None
            img_rgb = None
            memo_key = None
            need_encode = False

            # Ultra-fast Zero-Resize Shared-Frame Direct Sampler for [CANVAS] Umbrella clips (supports Hue/Sat/Strobe/AutoFade!)
            if (
                len(active_clips_on_track) == 1
                and not active_mfx
                and track.device_type in (DeviceType.UMBRELLA, DeviceType.UMBRELLA_V1)
                and str(getattr(clip_found, "title", "") or "").startswith("[CANVAS]")
                and clip_found.asset_type in ("video", "image", "animation", "text")
                and not getattr(clip_found, "recolor_enabled", False)
                and not getattr(clip_found, "audio_reactive", False)
                and not getattr(clip_found, "flip_h", False)
                and not getattr(clip_found, "flip_v", False)
                and (int(getattr(clip_found, "rotation", 0)) % 360) == 0
                and abs(float(getattr(clip_found, "scale_x", 1.0)) - 1.0) < 1e-4
                and abs(float(getattr(clip_found, "scale_y", 1.0)) - 1.0) < 1e-4
                and int(getattr(clip_found, "offset_x", 0)) == 0
                and int(getattr(clip_found, "offset_y", 0)) == 0
            ):
                c = clip_found
                c_meta = getattr(c, "canvas_meta", None)
                has_media_kfs = bool(isinstance(c_meta, dict) and c_meta.get("media_keyframes"))
                has_pulse = bool(isinstance(c_meta, dict) and (c_meta.get("pulse_enabled", False) or str(c_meta.get("wow_preset", "") or "").lower() == "beat_pulse"))
                rel_ct = max(0.0, media_sample_t - c.start_time)
                c_mir = bool(getattr(c, "canvas_mirror", False))
                c_rot = float(getattr(c, "canvas_rotation", 0.0) or 0.0)
                if has_media_kfs:
                    try:
                        from .v34_dialogs import eval_dynamic_canvas_rotation_at
                        c_rot = eval_dynamic_canvas_rotation_at(c, curr_t)
                    except Exception:
                        pass
                hue_deg = int(getattr(c, "hue_shift", 0)) % 360
                sat_mult = round(float(getattr(c, "saturation", 1.0)), 2)
                src_key = (
                    c.asset_type,
                    c.asset_path,
                    round(rel_ct * float(getattr(c, "speed", 1.0)) + float(getattr(c, "offset_time", 0.0)), 4),
                    round(float(getattr(c, "speed", 1.0)), 3),
                    bool(getattr(c, "reverse", False)),
                    c_mir,
                    round(c_rot, 1),
                    hue_deg,
                    sat_mult,
                )
                if src_key in canvas_xf_cache:
                    raw_c, xf_rgb = canvas_xf_cache[src_key]
                else:
                    raw_c = FrameProcessor.sample_clip_visual(c, rel_ct, track=track)
                    if raw_c is not None and (hue_deg != 0 or abs(sat_mult - 1.0) > 0.01):
                        hsv = cv2.cvtColor(raw_c, cv2.COLOR_RGB2HSV)
                        if hue_deg != 0:
                            hsv[:, :, 0] = (hsv[:, :, 0].astype(np.int16) + int(round(hue_deg / 2.0))) % 180
                        if abs(sat_mult - 1.0) > 0.01:
                            hsv[:, :, 1] = np.clip(hsv[:, :, 1].astype(np.float32) * sat_mult, 0, 255).astype(np.uint8)
                        raw_c = cv2.cvtColor(hsv, cv2.COLOR_HSV2RGB)
                    xf_rgb = FrameProcessor.apply_canvas_spatial_xform(raw_c, c_mir, c_rot) if raw_c is not None else None
                    canvas_xf_cache[src_key] = (raw_c, xf_rgb)

                strobe_on = bool(getattr(c, "strobe_enabled", False))
                strobe_hz = max(0.5, float(getattr(c, "strobe_hz", 8.0)))
                rel_real_t = max(0.0, curr_t - c.start_time)
                is_strobe_dark = strobe_on and (((rel_real_t * strobe_hz) % 1.0) >= 0.5)
                gid_c = str((c_meta or {}).get("canvas_group_id") or c.id)
                self._shared_canvas_frames[gid_c] = (raw_c, is_strobe_dark)

                if is_strobe_dark:
                    dark_n = (
                        CostumeDeviceConfig.TOTAL_LEDS if track.device_type == DeviceType.COSTUME else (
                            UmbrellaV1DeviceConfig.TOTAL_LEDS if track.device_type == DeviceType.UMBRELLA_V1 else UmbrellaDeviceConfig.TOTAL_LEDS
                        )
                    )
                    led_colors = np.zeros((dark_n, 3), dtype=np.uint8)
                    img_rgb = xf_rgb
                    is_sel = (c == active_clip_selected) if active_clip_selected else False
                    tracks_render_data.append({
                        'track_id': track.id,
                        'name': track.name,
                        'device_type': track.device_type,
                        'led_colors': led_colors,
                        'pov_buffers': None,
                        'raw_img_rgb': img_rgb,
                        'is_selected': is_sel
                    })
                    continue

                if xf_rgb is not None:
                    eff_crop = getattr(c, "canvas_crop", None)
                    if isinstance(c_meta, dict) and (has_media_kfs or has_pulse or getattr(self.project, "blocking_formations", None)):
                        if has_media_kfs or has_pulse or c_meta.get("layout_mode") == "stage_blocking" or c_meta.get("live_blocking_sync", False):
                            try:
                                from .v34_dialogs import eval_dynamic_canvas_crop_at
                                dyn_cr = eval_dynamic_canvas_crop_at(self.project, track, c, curr_t)
                                if dyn_cr is not None:
                                    eff_crop = dyn_cr
                            except Exception:
                                pass
                    fade_mult = 1.0
                    if getattr(c, "auto_fade_enabled", False):
                        fi = max(0.0, float(getattr(c, "fade_in_dur", 0.5)))
                        fo = max(0.0, float(getattr(c, "fade_out_dur", 0.5)))
                        if fi > 1e-4 and rel_real_t < fi:
                            fade_mult *= max(0.0, min(1.0, rel_real_t / fi))
                        rem_t = max(0.0, float(c.duration) - rel_real_t)
                        if fo > 1e-4 and rem_t < fo:
                            fade_mult *= max(0.0, min(1.0, rem_t / fo))
                    preview_gamma = max(0.1, float(getattr(c, "gamma", 2.2)) / 2.2)
                    brightness_val = float(getattr(c, "brightness", 1.0)) * fade_mult * self.global_brightness
                    if track.device_type == DeviceType.COSTUME:
                        led_colors = FrameProcessor.sample_costume_canvas_direct(
                            xf_rgb, eff_crop, gamma_val=preview_gamma, brightness=brightness_val
                        )
                    elif track.device_type == DeviceType.UMBRELLA_V1:
                        led_colors = FrameProcessor.sample_umbrella_v1_from_canvas(
                            xf_rgb, eff_crop, gamma_val=preview_gamma, brightness=brightness_val
                        )
                    else:
                        led_colors = FrameProcessor.sample_umbrella_canvas_direct(
                            xf_rgb, eff_crop, gamma_val=preview_gamma, brightness=brightness_val
                        )
                    img_rgb = xf_rgb
                    is_sel = (c == active_clip_selected) if active_clip_selected else False
                    tracks_render_data.append({
                        'track_id': track.id,
                        'name': track.name,
                        'device_type': track.device_type,
                        'led_colors': led_colors,
                        'pov_buffers': None,
                        'raw_img_rgb': img_rgb,
                        'is_selected': is_sel
                    })
                    continue

            if active_clips_on_track:
                # Build fast memoization key for identical single-clip states across multiple tracks
                if len(active_clips_on_track) == 1 and clip_found.asset_type != "transition":
                    c = clip_found
                    eff_t = round((media_sample_t - c.start_time) + getattr(c, "offset_time", 0.0), 3)
                    memo_key = (
                        track.device_type,
                        c.asset_type,
                        c.asset_path,
                        eff_t,
                        getattr(c, "gamma", 2.2),
                        getattr(c, "brightness", 1.0),
                        getattr(c, "color1", None),
                        getattr(c, "color2", None),
                        getattr(c, "speed", 1.0),
                        getattr(c, "recolor_enabled", False),
                        getattr(c, "flip_h", False),
                        getattr(c, "flip_v", False),
                        getattr(c, "rotation", 0),
                        getattr(c, "repeats", 1.0),
                        getattr(c, "repeat_v", 1),
                        getattr(c, "scale_x", 1.0),
                        getattr(c, "scale_y", 1.0),
                        getattr(c, "offset_x", 0),
                        getattr(c, "offset_y", 0),
                        getattr(c, "pov_stretch", 1.0),
                        getattr(c, "spacing", 0),
                        getattr(c, "text_content", ""),
                        getattr(c, "text_font", "arialbd.ttf"),
                        getattr(c, "image_anim_effect", "none"),
                        getattr(c, "audio_reactive", False),
                        round(float(getattr(c, "audio_reactive_strength", 0.65)), 2),
                        getattr(c, "auto_fade_enabled", False),
                        round(float(getattr(c, "fade_in_dur", 0.5)), 2),
                        round(float(getattr(c, "fade_out_dur", 0.5)), 2),
                        getattr(c, "strobe_enabled", False),
                        round(float(getattr(c, "strobe_hz", 8.0)), 1),
                        int(getattr(c, "hue_shift", 0)),
                        round(float(getattr(c, "saturation", 1.0)), 2),
                        bool(getattr(c, "reverse", False)),
                        tuple(getattr(c, "canvas_crop", None) or ()),
                        track.id if str(getattr(c, "title", "") or "").startswith("[CANVAS]") else "",
                        bool(getattr(c, "canvas_mirror", False)),
                        round(float(getattr(c, "canvas_rotation", 0.0) or 0.0), 1),
                        mfx_sig,
                    )

                if memo_key is not None and memo_key in memo_cache:
                    led_colors, pov_buffers, img_rgb = memo_cache[memo_key]
                else:
                    sample_t_use = media_sample_t if (len(active_clips_on_track) == 1 and clip_found.asset_type in ("video", "animation")) else curr_t
                    img_rgb = FrameProcessor.sample_track_visual(track, sample_t_use)
                    if img_rgb is not None and active_mfx:
                        img_rgb = FrameProcessor.apply_master_fx(img_rgb, active_mfx, curr_t)
                    need_encode = (img_rgb is not None)
            elif active_mfx:
                # Apply global Master FX (e.g. Global Flash) even when track has no active clip
                memo_key = ("mfx_only", track.device_type, lw_mode, mfx_sig)
                if memo_key in memo_cache:
                    led_colors, pov_buffers, img_rgb = memo_cache[memo_key]
                else:
                    fx_img = FrameProcessor.apply_master_fx(np.zeros((60, 120, 3), dtype=np.uint8), active_mfx, curr_t)
                    if fx_img is not None and np.any(fx_img):
                        img_rgb = fx_img
                        need_encode = True

            if need_encode and img_rgb is not None:
                # Preview on sRGB computer display uses preview_gamma (defaults to 1.0) so colors are
                # not double-gamma crushed like hardware LEDs, while preserving relative slider adjustments.
                clip_gamma = clip_found.gamma if clip_found else 2.2
                preview_gamma = max(0.1, clip_gamma / 2.2)
                brightness_val = (clip_found.brightness if clip_found else 1.0) * self.global_brightness
                if track.device_type == DeviceType.UMBRELLA:
                    pres_sq = bool(clip_found and getattr(clip_found, "asset_type", "") in ("video", "image"))
                    _, led_colors = FrameProcessor.sample_umbrella_frame(
                        img_rgb,
                        gamma_val=preview_gamma,
                        brightness=brightness_val,
                        return_bytes=False,
                        return_numpy=True,
                        preserve_square_aspect=pres_sq,
                    )
                elif track.device_type == DeviceType.UMBRELLA_V1:
                    pres_sq = bool(clip_found and getattr(clip_found, "asset_type", "") in ("video", "image"))
                    _, led_colors = FrameProcessor.sample_umbrella_v1_frame(
                        img_rgb,
                        gamma_val=preview_gamma,
                        brightness=brightness_val,
                        return_bytes=False,
                        return_numpy=True,
                        preserve_square_aspect=pres_sq,
                    )
                elif track.device_type == DeviceType.COSTUME:
                    _, led_colors = FrameProcessor.sample_costume_frame(
                        img_rgb,
                        gamma_val=preview_gamma,
                        brightness=brightness_val,
                        return_bytes=False,
                        return_numpy=True
                    )
                else:
                    if lw_mode == "Vertical":
                        rel_time = (curr_t - clip_found.start_time) if clip_found else curr_t
                        col_idx = int((rel_time * 60) % img_rgb.shape[1]) if img_rgb.shape[1] > 1 else 0
                        slice_col = img_rgb[:, col_idx]
                        _, led_colors = FrameProcessor.sample_leviwand_slice(
                            slice_col,
                            gamma_val=preview_gamma,
                            brightness=brightness_val,
                            return_bytes=False,
                            return_numpy=True
                        )
                    else:
                        pov_buffers = FrameProcessor.extract_leviwand_pov_buffers(
                            img_rgb,
                            gamma_val=preview_gamma,
                            brightness=brightness_val,
                            mode=pov_extract_mode,
                            return_bytes=False
                        )
                if (active_clips_on_track or active_mfx) and memo_key is not None:
                    memo_cache[memo_key] = (led_colors, pov_buffers, img_rgb)

            is_sel = (clip_found == active_clip_selected) if active_clip_selected else False
            tracks_render_data.append({
                'track_id': track.id,
                'name': track.name,
                'device_type': track.device_type,
                'led_colors': led_colors,
                'pov_buffers': pov_buffers,
                'raw_img_rgb': img_rgb,
                'is_selected': is_sel
            })

        if getattr(self.simulator, "canvas_mode", False):
            self._sync_inline_canvas_stage(tracks_render_data, curr_t)
        elif getattr(self.simulator, "advance_mode", False):
            self._sync_advance_3d_stage(tracks_render_data, curr_t)
        else:
            self.simulator.update_multi_tracks(tracks_render_data, curr_t)

        # Zero-lag non-blocking multi-unit Live Control / Live Mirror push to connected USB controllers
        if not getattr(self, "_is_exporting_video", False) and hasattr(self, "live_mirror") and self.live_mirror.is_enabled() and tracks_render_data:
            self._push_live_mirror_frames(tracks_render_data, curr_t)

    def _on_stage_mode_changed(self, mode: str):
        mode = str(mode or "standard").lower()
        show_blk = mode in ("advance_3d", "canvas")
        self.timeline_view.set_advance_mode(show_blk)
        if show_blk and not getattr(self.project, "blocking_formations", None) and self.project.tracks:
            self.timeline_view.blocking_track.add_formation_at(0.0, preset="line")
        self._render_current_frame()
        if mode == "canvas":
            self.status_bar.show_message("✦ Master Canvas — 2D Spatial Mapper + Live 3D Stage")
        elif mode == "advance_3d":
            self.status_bar.show_message("✦ Advance 3D Stage & Blocking Mode AKTIF (Hybrid Timeline + 3D/2D Switchable)")
        else:
            self.status_bar.show_message("Mode Standard Simulator aktif.")

    def _on_advance_mode_toggled(self, enabled: bool):
        if getattr(self.simulator, "canvas_mode", False):
            return
        self._on_stage_mode_changed("advance_3d" if enabled else "standard")

    def _sync_inline_canvas_stage(self, tracks_render_data: list, curr_t: float):
        if not hasattr(self.simulator, "inline_canvas_stage"):
            return
        tids = [t.id for t in self.project.tracks]
        formations = getattr(self.project, "blocking_formations", [])
        pos_map = StageBlockingEngine.sample_positions_at(formations, tids, curr_t)
        self.simulator.inline_canvas_stage.update_live_frame(
            self.project,
            tracks_render_data,
            pos_map,
            curr_t,
            self.inspector.current_clip,
            media_sample_t=getattr(self, "_last_media_sample_t", curr_t),
            shared_frames=getattr(self, "_shared_canvas_frames", None),
        )

    def _on_master_canvas_group_selected(self, lead_clip):
        self._clear_asset_preview(clear_library_highlight=False)
        if lead_clip is not None:
            self.inspector.set_clip(lead_clip)
            if hasattr(self.inspector, "set_inspector_tab"):
                self.inspector.set_inspector_tab(0)
        else:
            self.inspector.set_clip(None)
        self._render_current_frame()

    def _on_master_canvas_dropped(self, lead_clip):
        self._clear_asset_preview()
        if hasattr(self.simulator, "set_viewport_stage_mode"):
            self.simulator.set_viewport_stage_mode("canvas")
        if lead_clip is not None:
            if not self.is_playing:
                self.project.playhead_time = float(lead_clip.start_time)
                self._update_playhead_ui(self.project.playhead_time)
            self.inspector.set_clip(lead_clip)
            if hasattr(self.inspector, "set_inspector_tab"):
                self.inspector.set_inspector_tab(0)
        self._update_undo_redo_ui()
        self._schedule_quick_autosave()
        self._render_current_frame()
        clean_ttl = str(lead_clip.title or "").replace("[CANVAS]", "").strip() or lead_clip.title
        self.show_toast("MASTER CANVAS", f"'{clean_ttl}' tersinkron ke seluruh unit panggung", icon="✦", toast_type="success")

    def _on_inline_canvas_edited(self):
        if (
            getattr(self, "_preview_asset_clip", None) is not None
            and getattr(self.simulator, "canvas_mode", False)
            and hasattr(self.simulator, "inline_canvas_stage")
            and getattr(self.simulator.inline_canvas_stage, "_previewing_library_asset", False)
        ):
            self._render_asset_preview_frame()
            return
        if hasattr(self.timeline_view, "master_canvas_track"):
            self.timeline_view.master_canvas_track.update()
        self.timeline_view.update_all_lanes(content_only=True)
        if self.inspector.current_clip is not None:
            self.inspector.set_clip(self.inspector.current_clip)
        self._update_undo_redo_ui()
        self._render_current_frame()

    def _on_inline_canvas_blocking_edited(self):
        if hasattr(self.timeline_view, "blocking_track"):
            self.timeline_view.blocking_track.update()
        if hasattr(self.timeline_view, "master_canvas_track"):
            self.timeline_view.master_canvas_track.update()
        self._resync_canvas_blocking_clips()
        self._update_undo_redo_ui()
        self._render_current_frame()

    def _on_canvas_wow_preset(self, preset_key: str):
        from .master_canvas_studio import find_active_canvas_group, apply_wow_motion_preset
        grp = find_active_canvas_group(self.project, self.project.playhead_time, self.inspector.current_clip)
        if grp is None:
            return
        apply_wow_motion_preset(self.project, grp["gid"], preset_key)
        self.inspector.set_clip(grp["lead_clip"])
        if hasattr(self.timeline_view, "master_canvas_track"):
            self.timeline_view.master_canvas_track.update()
        self.timeline_view.update_all_lanes()
        self._update_undo_redo_ui()
        self._render_current_frame()
        preset_names = {
            "auto_fit": "Stage Fit",
            "slow_zoom": "Cinema Zoom",
            "sweep": "Horizon Pan",
            "kaleido_spin": "Vortex 360°",
            "beat_pulse": "Pulse Zoom",
            "clear": "Manual Reset",
        }
        nice_name = preset_names.get(str(preset_key or "").lower(), str(preset_key).replace("_", " ").title())
        self.show_toast("MOTION FX", f"{nice_name} diperbarui pada Master Canvas", icon="✦", toast_type="success", duration_ms=1800)

    def _on_canvas_pulse_changed(self, enabled: bool, pulse_hz: float):
        from .master_canvas_studio import find_active_canvas_group, apply_canvas_pulse_settings
        grp = find_active_canvas_group(self.project, self.project.playhead_time, self.inspector.current_clip)
        if grp is None:
            return
        apply_canvas_pulse_settings(self.project, grp["gid"], enabled, pulse_hz)
        if hasattr(self.timeline_view, "master_canvas_track"):
            self.timeline_view.master_canvas_track.update()
        self._render_current_frame()

    def _on_canvas_inspector_xform(self, payload: dict):
        from .master_canvas_studio import find_active_canvas_group, apply_live_canvas_pan_zoom_rot
        grp = find_active_canvas_group(self.project, self.project.playhead_time, self.inspector.current_clip)
        if grp is None:
            return
        sc = int(payload.get("scale", 100))
        rot = int(payload.get("rotation", 0))
        mir = bool(payload.get("mirror_h", False))
        apply_live_canvas_pan_zoom_rot(
            self.project, grp["gid"], self.project.playhead_time,
            scale_x=sc, scale_y=sc, rotation=rot, mirror_h=mir,
        )
        if hasattr(self.timeline_view, "master_canvas_track"):
            self.timeline_view.master_canvas_track.update()
        self._render_current_frame()

    def _on_canvas_lock_kf(self):
        from .master_canvas_studio import find_active_canvas_group, apply_live_canvas_pan_zoom_rot
        grp = find_active_canvas_group(self.project, self.project.playhead_time, self.inspector.current_clip)
        if grp is None:
            return
        self.project.push_undo_state()
        apply_live_canvas_pan_zoom_rot(
            self.project, grp["gid"], self.project.playhead_time, force_keyframe=True,
        )
        if hasattr(self.timeline_view, "master_canvas_track"):
            self.timeline_view.master_canvas_track.update()
        self.inspector.set_clip(grp["lead_clip"])
        self._update_undo_redo_ui()
        self._render_current_frame()

    def _jump_playhead_from_canvas(self, target_t: float):
        self._on_playhead_scrubbed(max(0.0, float(target_t)))
        self.timeline_view.ruler.update()
        self.timeline_view.playhead_overlay.update()

    def _on_canvas_jump_kf(self, direction: int):
        from .master_canvas_studio import find_active_canvas_group, jump_canvas_motion_keyframe
        grp = find_active_canvas_group(self.project, self.project.playhead_time, self.inspector.current_clip)
        if grp is None:
            return
        t_dst = jump_canvas_motion_keyframe(self.project, grp["gid"], direction, self.project.playhead_time)
        if t_dst is not None:
            self._jump_playhead_from_canvas(t_dst)

    def _on_center_stage_rig(self):
        from .master_canvas_studio import center_stage_rig_at_playhead
        if center_stage_rig_at_playhead(self.project, self.project.playhead_time, push_undo=True):
            self._on_inline_canvas_blocking_edited()
            self.show_toast("AUTO CENTER", "Formasi Stage Rig ditengahkan (X=0, Y=0)", icon="⌖", toast_type="success", duration_ms=1700)

    def _duplicate_selected_master_canvas(self) -> bool:
        from .master_canvas_studio import clone_master_canvas_group
        mct = getattr(self.timeline_view, "master_canvas_track", None)
        cgids = self.timeline_view._collect_target_canvas_gids(None) if hasattr(self.timeline_view, "_collect_target_canvas_gids") else []
        if mct is None or not cgids:
            return False
        if not (mct.selected_gid or all(
            isinstance(getattr(c, "canvas_meta", None), dict) and c.canvas_meta.get("canvas_group_id") in cgids
            for c in (self.timeline_view.selected_clips or [])
        )):
            return False
        cloned = clone_master_canvas_group(self.project, cgids[0], push_undo=True)
        if cloned is None:
            return False
        self.timeline_view.refresh_tracks()
        mct._select_group_in_timeline(cloned)
        self.inspector.set_clip(cloned["lead_clip"])
        self._update_undo_redo_ui()
        self._render_current_frame()
        self.show_toast("MASTER CANVAS", f"Clone Layer '{cloned['title']}' dibuat (Ctrl+D)", icon="⧉", toast_type="success", duration_ms=1700)
        return True

    def _get_or_create_active_blocking(self, push_undo: bool = True) -> Optional[BlockingFormationClip]:
        bt = self.timeline_view.blocking_track
        curr_t = float(self.project.playhead_time)
        # 1. If a blocking is selected AND playhead is inside it, edit it directly
        if (
            bt.selected_formation is not None
            and bt.selected_formation in self.project.blocking_formations
            and bt.selected_formation.start_time - 0.02 <= curr_t <= bt.selected_formation.end_time + 0.02
        ):
            return bt.selected_formation
        # 2. If any existing blocking covers playhead, select & edit it
        ordered = sorted(self.project.blocking_formations, key=lambda f: f.start_time)
        for f in ordered:
            if f.start_time - 0.02 <= curr_t <= f.end_time + 0.02:
                bt.set_selected_formation(f)
                return f
        # 3. Playhead is in EMPTY space on STAGE BLOCKING -> auto-create new Custom Blocking keyframe at playhead!
        new_f = bt.add_custom_formation_from_last(curr_t, push_undo=push_undo)
        self.status_bar.show_message(f"Auto-Keyframe: '{new_f.name}' dibuat di {curr_t:.2f}s")
        return new_f

    def _on_blocking_formation_selected(self, formation: Optional[BlockingFormationClip]):
        if formation is not None:
            sc = self.simulator.advance_stage.stage_canvas
            tid = sc.selected_track_id
            # Sync Tilt (Up / Front) button state directly from this blocking keyframe even if no device is selected!
            tids = [t.id for t in self.project.tracks]
            ref_tid = tid if tid else (tids[0] if tids else None)
            if ref_tid:
                p_ref = formation.get_pos(ref_tid)
                fac = str(p_ref.get("facing", "front")).lower()
                self.simulator.advance_stage._blocking_signals = True
                self.simulator.advance_stage._current_facing = "front" if fac == "front" else "up"
                self.simulator.advance_stage.btn_face_up.setChecked(fac != "front")
                self.simulator.advance_stage.btn_face_front.setChecked(fac == "front")
                self.simulator.advance_stage._blocking_signals = False
            # Do NOT force-select tracks[0] when user deselected device (keeps 3D view free of yellow ring!)
            if tid:
                p = formation.get_pos(tid)
                t_name = next((t.name for t in self.project.tracks if t.id == tid), tid)
                self.simulator.advance_stage.set_selected_device_values(
                    t_name, p["x"], p["y"], p["z"], p.get("delay", 0.0), p.get("facing", "front")
                )
            self.simulator.advance_stage.set_transition_dur_value(getattr(formation, "transition_dur", 2.0))
        self._render_current_frame()

    def _resync_canvas_blocking_clips(self):
        try:
            self.project._blocking_rev = getattr(self.project, "_blocking_rev", 0) + 1
            from .v34_dialogs import resync_canvas_clips_with_blocking
            resync_canvas_clips_with_blocking(self.project)
        except Exception:
            pass

    def _on_blocking_modified(self):
        self._resync_canvas_blocking_clips()
        self._update_undo_redo_ui()
        self._render_current_frame()

    def _on_canvas_group_tab_changed(self, group_key: str):
        gk = str(group_key or "umbrella").strip().lower()
        tg = gk if gk in ("all", "umbrella", "costume") else "umbrella"
        mct = getattr(self.timeline_view, "master_canvas_track", None)
        if mct is not None and mct.active_target_group != tg:
            mct.set_active_target_group(tg, emit_signal=False)
        ics = getattr(self.simulator, "inline_canvas_stage", None)
        if ics is not None and ics.active_canvas_group != tg:
            ics.set_active_canvas_group(tg, emit_signal=False)
        self._render_current_frame()

    def _on_stage_group_filter_changed(self, group_key: str):
        gf = str(group_key or "all").lower()
        if gf not in ("all", "umbrella", "costume"):
            gf = "all"
        adv = getattr(self.simulator, "advance_stage", None)
        if adv is not None and getattr(adv.stage_canvas, "group_filter", "all") != gf:
            adv.set_group_filter(gf, emit_signal=False)
        ics = getattr(self.simulator, "inline_canvas_stage", None)
        if ics is not None and getattr(ics, "active_stage_filter", "all") != gf:
            ics.set_stage_group_filter(gf, emit_signal=False)
        self._render_current_frame()

    def _on_add_blocking_requested(self, preset: str):
        cur_fac = getattr(self.simulator.advance_stage, "_current_facing", "front")
        gf = str(getattr(self.simulator.advance_stage.stage_canvas, "group_filter", "all") or "all").lower()
        tgt_dt = DeviceType.COSTUME if gf == "costume" else (DeviceType.UMBRELLA if gf == "umbrella" else None)
        self.timeline_view.blocking_track.add_formation_at(
            self.project.playhead_time, preset=preset, facing=cur_fac, target_device_type=tgt_dt
        )
        self._resync_canvas_blocking_clips()
        self._render_current_frame()

    def _prompt_save_custom_blocking_preset(self):
        from ..core.blocking import CustomBlockingPresetManager
        tracks = list(getattr(self.project, "tracks", None) or [])
        if not tracks:
            return
        t_now = float(getattr(self.project, "playhead_time", 0.0))
        forms = sorted(getattr(self.project, "blocking_formations", None) or [], key=lambda f: f.start_time)
        fm = next((f for f in forms if f.start_time - 0.02 <= t_now <= f.end_time + 0.02), None)
        slots = []
        if fm is not None:
            for tr in tracks:
                slots.append(dict(fm.get_pos(tr.id)))
        else:
            pos_map = StageBlockingEngine.sample_positions_at(forms, [t.id for t in tracks], t_now)
            for tr in tracks:
                xv, yv, zv, tilt_r = pos_map.get(tr.id, (0.0, 0.0, 1.8, math.pi * 0.5))
                slots.append({
                    "x": xv, "y": yv, "z": zv, "delay": 0.0,
                    "facing": "front" if tilt_r > 0.7 else "up",
                })
        default_name = f"Custom Block {len(CustomBlockingPresetManager.list_presets()) + 1}"
        name, ok = QInputDialog.getText(self, "Save Blocking Preset", "Nama Preset Blocking 3D:", text=default_name)
        if not ok or not str(name or "").strip():
            return
        saved = CustomBlockingPresetManager.save_preset(name.strip(), slots)
        if saved:
            if hasattr(self.simulator, "inline_canvas_stage"):
                self.simulator.inline_canvas_stage._rebuild_blocking_3d_menu()
            if hasattr(self.simulator, "advance_stage"):
                self.simulator.advance_stage._rebuild_blocking_presets_menu()
            self.show_toast("BLOCKING PRESET SAVED", f"Preset '{saved['name']}' tersimpan di + Blocking", icon="★", toast_type="success")

    def _on_stage_device_drag_started(self):
        """Captures 1 clean undo snapshot right when user begins dragging device(s) in 3D/2D Stage."""
        self._in_stage_canvas_drag = True
        self._xyz_spin_undo_locked = False
        self.project.push_undo_state()
        self._update_undo_redo_ui()

    def _on_stage_device_drag_finished(self):
        self._in_stage_canvas_drag = False
        self._resync_canvas_blocking_clips()
        self._update_undo_redo_ui()
        self._schedule_quick_autosave()
        self._render_current_frame()

    def _push_xyz_spin_undo_once(self):
        """Coalesces rapid X/Y/Z/Delay spinbox ticks into 1 clean undo step."""
        if getattr(self, "_in_stage_canvas_drag", False):
            return
        if not getattr(self, "_xyz_spin_undo_locked", False):
            self._xyz_spin_undo_locked = True
            self.project.push_undo_state()
            self._update_undo_redo_ui()
        if not hasattr(self, "_xyz_spin_undo_timer"):
            self._xyz_spin_undo_timer = QTimer(self)
            self._xyz_spin_undo_timer.setSingleShot(True)
            self._xyz_spin_undo_timer.setInterval(450)
            self._xyz_spin_undo_timer.timeout.connect(lambda: setattr(self, "_xyz_spin_undo_locked", False))
        self._xyz_spin_undo_timer.start()

    def _on_blocking_all_facing_changed(self, facing: str):
        pre = self.project.to_dict()
        f = self._get_or_create_active_blocking(push_undo=False)
        if f is None:
            return
        self.project.push_undo_state(pre)
        tids = [t.id for t in self.project.tracks]
        f.set_all_facing(tids, facing)
        self.project.is_modified = True
        self._update_undo_redo_ui()
        self._schedule_quick_autosave()
        self.timeline_view.blocking_track.update()
        self._render_current_frame()

    def _on_blocking_transition_dur_changed(self, dur: float):
        f = self._get_or_create_active_blocking(push_undo=False)
        if f is None:
            return
        f.transition_dur = max(0.2, min(5.0, float(dur)))
        self.project.is_modified = True
        self.timeline_view.blocking_track.update()
        self._render_current_frame()

    def _on_blocking_device_xyz_changed(self, track_id: str, x: float, y: float, z: float, delay: float, facing: str):
        self._push_xyz_spin_undo_once()
        f = self._get_or_create_active_blocking(push_undo=False)
        if f is None:
            return
        f.set_pos(track_id, x, y, z, delay=delay, facing=facing)
        # Symmetrical / Mirror Edit: mirror X -> -X onto partner Payung (N - 1 - idx)
        if getattr(self.simulator.advance_stage.stage_canvas, "mirror_edit", False):
            tids = [t.id for t in self.project.tracks]
            if track_id in tids:
                idx = tids.index(track_id)
                mirror_idx = (len(tids) - 1) - idx
                if mirror_idx != idx and 0 <= mirror_idx < len(tids):
                    f.set_pos(tids[mirror_idx], -x, y, z, delay=delay, facing=facing)
        self.project.is_modified = True
        if not getattr(self, "_in_stage_canvas_drag", False):
            self._resync_canvas_blocking_clips()
            self._schedule_quick_autosave()
        self._render_current_frame()

    def _on_blocking_multi_xyz_changed(self, updates: dict):
        if not updates:
            return
        self._push_xyz_spin_undo_once()
        f = self._get_or_create_active_blocking(push_undo=False)
        if f is None:
            return
        mirror_on = bool(getattr(self.simulator.advance_stage.stage_canvas, "mirror_edit", False))
        tids = [t.id for t in self.project.tracks]
        for tid, val in updates.items():
            if len(val) >= 4:
                x, y, z, facing = val[0], val[1], val[2], val[3]
            else:
                x, y, z = val[0], val[1], val[2]
                facing = f.get_pos(tid).get("facing", "front")
            old_delay = f.get_pos(tid).get("delay", 0.0)
            f.set_pos(tid, float(x), float(y), float(z), delay=old_delay, facing=str(facing))
            if mirror_on and tid in tids:
                idx = tids.index(tid)
                mirror_idx = (len(tids) - 1) - idx
                if mirror_idx != idx and 0 <= mirror_idx < len(tids):
                    m_tid = tids[mirror_idx]
                    if m_tid not in updates:
                        f.set_pos(m_tid, -float(x), float(y), float(z), delay=old_delay, facing=str(facing))
        self.project.is_modified = True
        if not getattr(self, "_in_stage_canvas_drag", False):
            self._resync_canvas_blocking_clips()
            self._schedule_quick_autosave()
        self._render_current_frame()

    def _on_blocking_links_changed(self, links_map: dict):
        pre = self.project.to_dict()
        f = self._get_or_create_active_blocking(push_undo=False)
        if f is None:
            return
        self.project.push_undo_state(pre)
        f.links = {str(k): str(v) for k, v in (links_map or {}).items() if k and v and str(k) != str(v)}
        self.project.is_modified = True
        self._update_undo_redo_ui()
        self._schedule_quick_autosave()
        self._render_current_frame()

    def _sync_advance_3d_stage(self, tracks_render_data: list, curr_t: float):
        tids = [t.id for t in self.project.tracks]
        formations = getattr(self.project, "blocking_formations", [])
        bt = self.timeline_view.blocking_track
        # Auto-deselect blocking keyframe ONLY when playhead actually moves outside its time range
        # (NOT when user manually clicks another blocking block to select/cut/delete it!)
        last_t = getattr(self, "_last_blocking_sync_t", None)
        playhead_moved = (last_t is not None and abs(float(curr_t) - float(last_t)) > 0.005)
        self._last_blocking_sync_t = float(curr_t)
        if playhead_moved and bt.selected_formation is not None and len(getattr(bt, "selected_formations", [])) <= 1:
            sf = bt.selected_formation
            if curr_t < sf.start_time - 0.02 or curr_t > sf.end_time + 0.02:
                bt.set_selected_formation(None)

        pos_map = StageBlockingEngine.sample_positions_at(formations, tids, curr_t)

        prev_map = {}
        ordered = sorted(formations, key=lambda f: f.start_time)
        sel_f = self.timeline_view.blocking_track.selected_formation
        if sel_f in ordered:
            idx = ordered.index(sel_f)
            if idx > 0:
                pf = ordered[idx - 1]
                for tid in tids:
                    p = pf.get_pos(tid)
                    prev_map[tid] = (p["x"], p["y"], p["z"], StageBlockingEngine._facing_to_tilt(p.get("facing", "front")))

        # Sync active blocking's flexible parent-child links into 3D/2D Stage canvas
        active_f = None
        for fm in ordered:
            if fm.start_time - 0.02 <= curr_t <= fm.end_time + 0.02:
                active_f = fm
                break
        if active_f is None and ordered:
            # Inherit links from latest blocking before curr_t
            prev_list = [fm for fm in ordered if fm.start_time <= curr_t]
            active_f = prev_list[-1] if prev_list else ordered[0]
        sc = self.simulator.advance_stage.stage_canvas
        new_links = dict(getattr(active_f, "links", {}) or {}) if active_f is not None else {}
        if sc.links_map != new_links:
            sc.links_map = new_links
            self.simulator.advance_stage._refresh_squad_bar()

        sc.update_stage_state(
            tracks_render_data, pos_map, prev_positions_map=prev_map
        )

    def get_connected_live_devices(self, refresh: bool = True) -> List[Dict[str, Any]]:
        """Returns sorted connected MixTrix USB controllers `{port, ssid, dev_type, ...}` without stalling open streams."""
        known = dict(getattr(self, "_verified_trzk_ports", {}) or {})
        ports_map: Dict[str, Dict[str, Any]] = {}
        if refresh:
            try:
                scanned = SerialDeviceScanner.scan_ports(check_trzk_info=False)
                for p in scanned:
                    p_name = str(p.get("port") or "")
                    if not p_name:
                        continue
                    is_streaming = (
                        (hasattr(self, "live_mirror") and self.live_mirror.has_open_port(p_name))
                        or (ControllerLiveSync.instance().enabled and ControllerLiveSync.instance()._port_name == p_name)
                    )
                    if p_name in known:
                        info = dict(known[p_name])
                    elif (p.get("is_esp") or p.get("is_trzk")) and not is_streaming:
                        queried = SerialDeviceScanner.query_device_info(p_name, timeout=0.75)
                        if queried:
                            self._verified_trzk_ports[p_name] = queried
                            known[p_name] = queried
                            info = dict(queried)
                        else:
                            info = dict(p)
                    else:
                        info = dict(p)
                    if info.get("is_trzk") or info.get("is_esp") or p_name in known:
                        ports_map[p_name] = info
            except Exception:
                pass
        for p_name, info in known.items():
            if p_name not in ports_map:
                ports_map[p_name] = dict(info)
        return sorted(ports_map.values(), key=lambda d: str(d.get("port") or ""))

    def _resolve_live_mirror_ports(self) -> List[str]:
        """Collects connected USB ports mapped per-track (`track.live_port`), falling back to `_active_port`."""
        connected = {str(d.get("port") or "") for d in self.get_connected_live_devices(refresh=False)}
        mapped = []
        for trk in (getattr(self.project, "tracks", None) or []):
            lp = str(getattr(trk, "live_port", None) or "").strip()
            if lp and lp in connected and lp not in mapped:
                mapped.append(lp)
        if mapped:
            return mapped
        fallback = getattr(self, "_active_port", None)
        if fallback and fallback in connected:
            return [fallback]
        if connected:
            return [sorted(connected)[0]]
        return []

    def _push_live_mirror_frames(self, tracks_render_data: List[Dict[str, Any]], curr_t: float):
        """Routes each track's frame directly to its mapped `track.live_port` (or default fallback port)."""
        if not tracks_render_data or not hasattr(self, "live_mirror") or not self.live_mirror.is_enabled():
            return
        trk_by_id = {t.id: t for t in (getattr(self.project, "tracks", None) or [])}
        any_track_mapped = any(getattr(t, "live_port", None) for t in trk_by_id.values())

        def _extract_bytes(td_item: Dict[str, Any]) -> Optional[bytes]:
            lc = td_item.get("led_colors")
            if (lc is None or len(lc) == 0) and td_item.get("device_type") == DeviceType.LEVIWAND:
                r_img = td_item.get("raw_img_rgb")
                if r_img is not None and r_img.shape[1] > 0:
                    col_idx = int((curr_t * 60) % r_img.shape[1]) if r_img.shape[1] > 1 else 0
                    _, lc = FrameProcessor.sample_leviwand_slice(
                        r_img[:, col_idx], gamma_val=1.0, brightness=self.global_brightness,
                        return_bytes=False, return_numpy=True,
                    )
            if lc is not None and len(lc) > 0:
                try:
                    return np.ascontiguousarray(lc, dtype=np.uint8).tobytes()
                except Exception:
                    return None
            return None

        if any_track_mapped:
            for td in tracks_render_data:
                trk = trk_by_id.get(td.get("track_id"))
                lp = str(getattr(trk, "live_port", None) or "").strip() if trk is not None else ""
                if not lp or not self.live_mirror.has_open_port(lp):
                    continue
                raw_b = _extract_bytes(td)
                if raw_b:
                    self.live_mirror.push_frame_for_port(lp, raw_b)
            return

        chosen = next((t for t in tracks_render_data if t.get("is_selected")), tracks_render_data[0])
        raw_b = _extract_bytes(chosen)
        if raw_b:
            self.live_mirror.push_frame(raw_b)

    def on_track_live_port_assigned(self, track):
        """Activates or updates multi-unit Live Control whenever user picks a controller in a track dropdown."""
        lp = getattr(track, "live_port", None)
        ports = self._resolve_live_mirror_ports()
        if lp:
            if not self.live_mirror.is_enabled():
                self.timeline_toolbar.btn_live_mirror.setChecked(True)
            else:
                ControllerLiveSync.instance().set_enabled(False)
                ControllerLiveSync.instance().release_port()
                self.live_mirror.set_targets(ports)
            dev_lbl = getattr(track, "live_device_name", "") or lp
            self.status_bar.show_message(f"Live Control AKTIF: {track.name} → {dev_lbl} ({lp})")
        else:
            has_other_mapped = any(getattr(t, "live_port", None) for t in (getattr(self.project, "tracks", None) or []))
            if not has_other_mapped and self.live_mirror.is_enabled():
                self.timeline_toolbar.btn_live_mirror.setChecked(False)
            elif self.live_mirror.is_enabled():
                self.live_mirror.set_targets(ports)
            self.status_bar.show_message(f"Live Control dimatikan untuk {track.name}")
        self._render_current_frame()

    def _on_live_mirror_toggled(self, enabled: bool):
        if enabled:
            ports = self._resolve_live_mirror_ports()
            if not ports:
                ports_scan = SerialDeviceScanner.scan_ports(check_trzk_info=False)
                esp_ports = [p["port"] for p in ports_scan if p.get("is_esp") or p.get("is_trzk")]
                if esp_ports:
                    ports = [esp_ports[0]]
            if not ports:
                self.timeline_toolbar.btn_live_mirror.blockSignals(True)
                self.timeline_toolbar.btn_live_mirror.setChecked(False)
                self.timeline_toolbar.btn_live_mirror.blockSignals(False)
                self.show_toast("LIVE CONTROL", "Hubungkan Controller ke USB terlebih dahulu.", icon="🔌", toast_type="warning")
                return
            self.usb_poll_timer.stop()
            ControllerLiveSync.instance().set_enabled(False)
            for p_name in ports:
                ControllerLiveSync.instance().release_port(p_name)
            self.live_mirror.set_enabled(True, ports=ports)
            if len(ports) > 1:
                self.status_bar.show_message(f"Live Control AKTIF → {len(ports)} device ({', '.join(ports)})")
                self.show_toast("LIVE CONTROL MULTI-UNIT", f"Streaming real-time ke {len(ports)} controller sekaligus", icon="📡", toast_type="success")
            else:
                port_name = ports[0]
                v_info = self._verified_trzk_ports.get(port_name) or {}
                d_lbl = str(v_info.get("ssid") or port_name)
                self.status_bar.show_message(f"Live Control AKTIF → {d_lbl} ({port_name})")
                self.show_toast("LIVE CONTROL AKTIF", f"Streaming real-time ke {d_lbl} ({port_name})", icon="📡", toast_type="success")
            self._render_current_frame()
        else:
            self.live_mirror.set_enabled(False)
            if not self.usb_poll_timer.isActive():
                self.usb_poll_timer.start()
            self.status_bar.show_message("Live Control dimatikan.")

    def _on_save_favorite_preset(self, clip):
        from PySide6.QtWidgets import QInputDialog
        if clip is None:
            return
        name, ok = QInputDialog.getText(
            self, "Simpan Preset Favorit",
            "Nama preset favorit:",
            text=str(clip.title or "My Preset")
        )
        if ok and name.strip():
            self.asset_library.save_favorite_preset(clip, name.strip())

    def _on_inspector_modified(self):
        self._clear_asset_preview(clear_library_highlight=False)
        self._update_undo_redo_ui()
        self._render_current_frame()
        self.timeline_view.ruler.update()

    def _on_clip_modified(self):
        self._clear_asset_preview()
        self._update_undo_redo_ui()
        self.project.auto_update_end_range()
        self.timeline_toolbar.set_range(self.project.start_range, self.project.end_range)
        self.timeline_view.ruler.update()
        self.timeline_view.playhead_overlay.update()
        self._render_current_frame()
        self._update_status_bar()

    def _clear_asset_preview(self, clear_library_highlight: bool = True):
        if hasattr(self, "_asset_preview_timer") and self._asset_preview_timer.isActive():
            self._asset_preview_timer.stop()
        self._preview_asset_clip = None
        self._preview_asset_vid_dur = 0.0
        if clear_library_highlight and hasattr(self, "asset_library"):
            self.asset_library.clear_selection()

    def _on_asset_library_selected(self, payload: dict):
        """Displays a live preview of the single-clicked media/library item in the LED simulator."""
        if not isinstance(payload, dict):
            return
        if self.is_playing:
            self.pause()
        preset_clip = payload.get("preset_clip")
        if isinstance(preset_clip, dict):
            cdict = dict(preset_clip)
            cdict["start_time"] = 0.0
            cdict.pop("id", None)
            clip = TimelineClipModel.from_dict(cdict)
        else:
            clip = TimelineClipModel(
                title=payload.get("title", "Preview"),
                asset_type=payload.get("asset_type", "image"),
                asset_path=payload.get("asset_path", ""),
                start_time=0.0,
                duration=10.0,
            )

        self._preview_asset_clip = clip
        self._preview_asset_start_t = time.perf_counter()
        self._preview_asset_vid_dur = 0.0
        if clip.asset_type == "video" and clip.asset_path and os.path.exists(clip.asset_path):
            self._preview_asset_vid_dur = FrameProcessor.get_video_duration(clip.asset_path, default=0.0)
        if getattr(self.simulator, "canvas_mode", False) and hasattr(self.simulator, "inline_canvas_stage"):
            self.simulator.inline_canvas_stage.reset_library_preview_transform()

        self._render_asset_preview_frame()

        # Animate live in preview for videos, GIFs, .bin animations, and running procedural presets
        is_animated = (
            clip.asset_type in ("video", "animation")
            or (clip.asset_type == "procedural" and clip.asset_path not in ("solid", "gradient"))
            or getattr(clip, "image_anim_effect", "none") != "none"
            or getattr(clip, "strobe_enabled", False)
        )
        if is_animated:
            self._asset_preview_timer.start()
        else:
            self._asset_preview_timer.stop()

        if hasattr(self, "status_bar"):
            self.status_bar.show_message(f"Preview Materi: {clip.title} (Double-click atau drag ke Timeline untuk menambahkan)")

    def _render_asset_preview_frame(self):
        clip = getattr(self, "_preview_asset_clip", None)
        if clip is None:
            if hasattr(self, "_asset_preview_timer"):
                self._asset_preview_timer.stop()
            return

        elapsed = max(0.0, time.perf_counter() - self._preview_asset_start_t)
        sample_t = elapsed
        if clip.asset_type == "video" and self._preview_asset_vid_dur > 0.1:
            sample_t = elapsed % self._preview_asset_vid_dur

        img_rgb = FrameProcessor.sample_clip_visual(clip, sample_t)
        if img_rgb is None:
            return

        lw_mode = getattr(self.simulator.canvas, "leviwand_mode", "Orbit")
        pov_extract_mode = "spin" if lw_mode in ("Spinning", "Spin") else "orbit"
        preview_gamma = max(0.1, float(getattr(clip, "gamma", 2.2)) / 2.2)
        brightness_val = float(getattr(clip, "brightness", 1.0)) * self.global_brightness

        target_tracks = self.project.tracks if self.project.tracks else [
            TrackModel("Preview", DeviceType.UMBRELLA_V1)
        ]
        if getattr(self.simulator, "canvas_mode", False) and hasattr(self.simulator, "inline_canvas_stage"):
            tids = [t.id for t in target_tracks]
            formations = getattr(self.project, "blocking_formations", [])
            pos_map = StageBlockingEngine.sample_positions_at(formations, tids, self.project.playhead_time)
            tracks_render_data = self.simulator.inline_canvas_stage.preview_library_asset(
                self.project,
                clip.title,
                img_rgb,
                pos_map,
                self.project.playhead_time,
                elapsed=elapsed,
                preview_gamma=preview_gamma,
                brightness_val=brightness_val,
                lw_mode=lw_mode,
            )
            self.simulator.update_multi_tracks(tracks_render_data, elapsed)
        else:
            tracks_render_data = []
            memo_by_type = {}
            for idx, track in enumerate(target_tracks):
                dtype = track.device_type
                if dtype not in memo_by_type:
                    led_colors = []
                    pov_buffers = None
                    if dtype == DeviceType.UMBRELLA:
                        pres_sq_prev = bool(getattr(clip, "asset_type", "") in ("video", "image", "procedural"))
                        _, led_colors = FrameProcessor.sample_umbrella_frame(
                            img_rgb,
                            gamma_val=preview_gamma,
                            brightness=brightness_val,
                            return_bytes=False,
                            return_numpy=True,
                            preserve_square_aspect=pres_sq_prev,
                        )
                    elif dtype == DeviceType.UMBRELLA_V1:
                        pres_sq_prev = bool(getattr(clip, "asset_type", "") in ("video", "image", "procedural"))
                        _, led_colors = FrameProcessor.sample_umbrella_v1_frame(
                            img_rgb,
                            gamma_val=preview_gamma,
                            brightness=brightness_val,
                            return_bytes=False,
                            return_numpy=True,
                            preserve_square_aspect=pres_sq_prev,
                        )
                    elif dtype == DeviceType.COSTUME:
                        _, led_colors = FrameProcessor.sample_costume_frame(
                            img_rgb,
                            gamma_val=preview_gamma,
                            brightness=brightness_val,
                            return_bytes=False,
                            return_numpy=True,
                        )
                    else:
                        if lw_mode == "Vertical":
                            col_idx = int((elapsed * 60) % img_rgb.shape[1]) if img_rgb.shape[1] > 1 else 0
                            slice_col = img_rgb[:, col_idx]
                            _, led_colors = FrameProcessor.sample_leviwand_slice(
                                slice_col,
                                gamma_val=preview_gamma,
                                brightness=brightness_val,
                                return_bytes=False,
                                return_numpy=True,
                            )
                        else:
                            pov_buffers = FrameProcessor.extract_leviwand_pov_buffers(
                                img_rgb,
                                gamma_val=preview_gamma,
                                brightness=brightness_val,
                                mode=pov_extract_mode,
                                return_bytes=False,
                            )
                    memo_by_type[dtype] = (led_colors, pov_buffers)
                led_colors, pov_buffers = memo_by_type[dtype]
                tracks_render_data.append({
                    "track_id": track.id,
                    "name": f"Preview: {clip.title}" if idx == 0 else track.name,
                    "device_type": dtype,
                    "led_colors": led_colors,
                    "pov_buffers": pov_buffers,
                    "raw_img_rgb": img_rgb,
                    "is_selected": (idx == 0),
                })

            self.simulator.update_multi_tracks(tracks_render_data, elapsed)
            if getattr(self.simulator, "advance_mode", False):
                self._sync_advance_3d_stage(tracks_render_data, self.project.playhead_time)

        if hasattr(self, "live_mirror") and self.live_mirror.is_enabled() and tracks_render_data:
            self._push_live_mirror_frames(tracks_render_data, elapsed)

    def _on_speed_changed(self, speed: float):
        self.playback_speed = speed

    def _on_brightness_changed(self, brightness: float):
        brightness = max(0.0, min(1.0, float(brightness)))
        self.global_brightness = brightness
        if hasattr(self.simulator, "set_master_dimmer"):
            self.simulator.set_master_dimmer(brightness)
        if hasattr(self.inspector, "set_master_dimmer"):
            self.inspector.set_master_dimmer(brightness)
        if hasattr(self.timeline_toolbar, "combo_brightness"):
            pct_str = f"{int(round(brightness * 100))}%"
            cb = self.timeline_toolbar.combo_brightness
            if cb.findText(pct_str) >= 0 and cb.currentText() != pct_str:
                cb.blockSignals(True)
                cb.setCurrentText(pct_str)
                cb.blockSignals(False)
        self._render_current_frame()

    def _import_audio_dialog(self):
        from ..core.path_utils import get_last_dialog_dir, remember_dialog_dir
        path, _ = QFileDialog.getOpenFileName(
            self, "Import Audio", get_last_dialog_dir("audio"), "Audio Files (*.wav *.mp3 *.m4a *.aac *.ogg *.flac);;All Files (*.*)"
        )
        if path:
            remember_dialog_dir(path, "audio")
            self._load_audio_file(path)

    def _load_audio_file(self, file_path: str, mark_modified: bool = True):
        abs_path = os.path.abspath(file_path) if file_path else ""
        if abs_path and self.audio_mgr.load_audio(abs_path):
            self.project.audio_path = abs_path
            self.project.audio_duration = self.audio_mgr.duration_sec
            self.project.audio_start_time = 0.0
            FrameProcessor.set_audio_bass_envelope(self.audio_mgr.get_reactive_envelope(), self.audio_mgr.duration_sec, 0.0)
            self.timeline_view.set_waveform(self.audio_mgr.waveform_peaks)
            if self.project.get_last_clip_end_time() == 0.0 and self.project.audio_duration > 0.0:
                self.project.end_range = max(self.project.end_range, self.project.audio_duration)
            if getattr(self.timeline_view, "beat_grid_enabled", False):
                beats = self.audio_mgr.detect_beat_drops()
                self.timeline_view.set_beat_markers(beats)
            if mark_modified:
                self.project.is_modified = True
                self._schedule_quick_autosave()
            self._update_all_views()
            if self.timeline_view.audio_track.is_selected:
                self._on_audio_track_selected()
            fname = os.path.basename(abs_path)
            self.show_toast(
                "AUDIO MUSIK BERHASIL DIMUAT",
                f"{fname} ({self.project.audio_duration:.1f}s) siap disinkronkan ke timeline",
                icon="🎵",
                toast_type="info"
            )

    def _on_beat_grid_toggled(self, enabled: bool):
        self.timeline_view.set_beat_grid_enabled(enabled)
        if enabled and self.audio_mgr.is_loaded():
            beats = self.audio_mgr.detect_beat_drops()
            self.timeline_view.set_beat_markers(beats)
        else:
            self.timeline_view.set_beat_markers([])

    def _on_audio_deleted(self):
        self.audio_mgr.unload_audio()
        self.project.audio_path = None
        self.project.audio_duration = 0.0
        self.timeline_view.audio_track.waveform_peaks = np.zeros(0, dtype=np.float32)
        self.project.is_modified = True
        self._schedule_quick_autosave()
        self._update_all_views()
        if self.timeline_view.audio_track.is_selected:
            self._on_audio_track_selected()

    def load_video(self, file_path: str, mark_modified: bool = True):
        abs_path = os.path.abspath(file_path) if file_path else ""
        self._video_want_playing = False
        self._video_pending_seek_ms = None
        self.video_player.stop()
        self.video_player.setSource(QUrl())
        if abs_path and self.video_panel.load_video(abs_path):
            self.project.video_path = abs_path
            if mark_modified:
                self.project.is_modified = True
                self._schedule_quick_autosave()
            self._on_video_toggled(True)
            self.video_audio_output.setVolume(self.video_volume)
            self.video_audio_output.setMuted(self.video_muted)
            self.video_player.setSource(QUrl.fromLocalFile(abs_path))
            self._extract_video_waveform(abs_path)

            if self.video_player.mediaStatus() == QMediaPlayer.MediaStatus.LoadingMedia:
                wait_loop = QEventLoop()
                wait_timer = QTimer()
                wait_timer.setSingleShot(True)

                def _check_vloaded(st):
                    if st != QMediaPlayer.MediaStatus.LoadingMedia and wait_loop.isRunning():
                        wait_loop.quit()

                self.video_player.mediaStatusChanged.connect(_check_vloaded)
                wait_timer.timeout.connect(wait_loop.quit)
                wait_timer.start(350)
                try:
                    wait_loop.exec()
                finally:
                    wait_timer.stop()
                    try:
                        self.video_player.mediaStatusChanged.disconnect(_check_vloaded)
                    except Exception:
                        pass

            if self.project.get_last_clip_end_time() == 0.0 and self.video_panel.video_duration > 0.0:
                self.project.end_range = max(self.project.end_range, self.video_panel.video_duration)
            self._update_all_views()
            self.status_bar.show_message(f"Video dimuat: {os.path.basename(file_path)}")
            if self.timeline_view.audio_track.is_selected:
                self._on_audio_track_selected()
            fname = os.path.basename(file_path)
            self.show_toast(
                "VIDEO REFERENSI BERHASIL DIMUAT",
                f"{fname} ({self.video_panel.video_duration:.1f}s) siap diputar bersama timeline",
                icon="🎬",
                toast_type="info"
            )

    def _extract_video_waveform(self, video_path: str):
        """Safely extracts audio waveform from MP4 video via AudioManager.decode_pcm_file."""
        try:
            samples, sr, dur = AudioManager.decode_pcm_file(video_path, timeout_ms=10000)
            vid_dur = dur if dur > 0 else max(0.5, float(self.video_panel.video_duration))
            if samples is not None and len(samples) > 0:
                num_peaks = 2000
                peaks = AudioManager._bin_max(np.abs(samples).astype(np.float32), num_peaks)
                if float(np.max(peaks)) < 0.02:
                    peaks = np.maximum(peaks, 0.05).astype(np.float32)
                self.timeline_view.audio_track.set_video_waveform(peaks, vid_dur, video_path)
                if not self.audio_mgr.is_loaded():
                    self.audio_mgr.duration_sec = vid_dur
                    self.audio_mgr._compute_multiband_features(samples, sr, num_peaks=3000)
                    FrameProcessor.set_audio_bass_envelope(self.audio_mgr.get_reactive_envelope(), vid_dur, 0.0)
            else:
                # Silent MP4 still gets a visible track bar proportional to duration
                fallback_bar = np.full(200, 0.08, dtype=np.float32)
                self.timeline_view.audio_track.set_video_waveform(fallback_bar, vid_dur, video_path)
        except Exception as e:
            print("Video audio decode error:", e)
            vid_dur = max(0.5, float(self.video_panel.video_duration))
            self.timeline_view.audio_track.set_video_waveform(
                np.full(200, 0.08, dtype=np.float32), vid_dur, video_path
            )

    def _on_video_toggled(self, is_checked: bool):
        self.video_panel.setVisible(is_checked)
        self.timeline_toolbar.chk_video.blockSignals(True)
        self.timeline_toolbar.chk_video.setChecked(is_checked)
        self.timeline_toolbar.chk_video.blockSignals(False)
        if hasattr(self.inspector, "chk_video_panel"):
            self.inspector.chk_video_panel.blockSignals(True)
            self.inspector.chk_video_panel.setChecked(is_checked)
            self.inspector.chk_video_panel.blockSignals(False)

        # Adaptive Inspector Docking:
        # When Video Preview is ON -> move Inspector to Bottom-Left beside Timeline so Preview Stage stays wide!
        # When Video Preview is OFF -> move Inspector back to Top-Right so Timeline is 100% full width!
        win_w = max(1200, self.width())
        if is_checked:
            if self.bottom_h_splitter.indexOf(self.inspector) == -1:
                self.bottom_h_splitter.insertWidget(0, self.inspector)
                self.bottom_h_splitter.setCollapsible(0, True)
                self.bottom_h_splitter.setCollapsible(1, False)
                self.bottom_h_splitter.setStretchFactor(0, 0)
                self.bottom_h_splitter.setStretchFactor(1, 1)
            self.bottom_h_splitter.setSizes([356, max(600, win_w - 376)])
            self.top_h_splitter.setSizes([258, max(760, win_w - 278)])
            self.top_preview_splitter.setSizes([660, 440])
        else:
            if self.top_h_splitter.indexOf(self.inspector) == -1:
                self.top_h_splitter.addWidget(self.inspector)
                self.top_h_splitter.setCollapsible(2, False)
                self.top_h_splitter.setStretchFactor(2, 0)
            self.top_h_splitter.setSizes([258, max(540, win_w - 600), 312])

        QTimer.singleShot(0, self.timeline_toolbar.sync_layout_position)
        QTimer.singleShot(10, self.simulator._reposition_floating_hud)
        if self.simulator.advance_mode:
            QTimer.singleShot(10, self.simulator.advance_stage._reposition_overlays)

    def _on_audio_track_selected(self):
        vpath = getattr(self.project, "video_path", self.video_panel.current_video_path)
        vdur = self.video_panel.video_duration
        self.inspector.set_audio_video_state(
            audio_path=self.project.audio_path,
            audio_dur=self.project.audio_duration,
            audio_vol=self.audio_mgr.audio_output.volume(),
            audio_muted=self.audio_mgr.audio_output.isMuted(),
            video_path=vpath,
            video_dur=vdur,
            video_vol=self.video_volume,
            video_muted=self.video_muted,
            video_visible=self.video_panel.isVisible()
        )

    def _on_audio_volume_changed(self, vol: float):
        self.audio_mgr.audio_output.setVolume(vol)

    def _on_audio_mute_toggled(self, muted: bool):
        self.audio_mgr.audio_output.setMuted(muted)

    def _on_video_volume_changed(self, vol: float):
        self.video_volume = vol
        self.video_audio_output.setVolume(vol)

    def _on_video_mute_toggled(self, muted: bool):
        self.video_muted = muted
        self.video_audio_output.setMuted(muted)

    def _import_video_dialog(self):
        from ..core.path_utils import get_last_dialog_dir, remember_dialog_dir
        path, _ = QFileDialog.getOpenFileName(
            self, "Pilih File Video Referensi (MP4)", get_last_dialog_dir("video"), "Video Files (*.mp4 *.mkv *.avi *.mov);;All Files (*.*)"
        )
        if path:
            remember_dialog_dir(path, "video")
            self.load_video(path)

    def _on_video_deleted(self):
        self.video_player.stop()
        self.video_player.setSource(QUrl())
        self.video_panel.unload_video()
        self.project.video_path = None
        self.project.is_modified = True
        self._schedule_quick_autosave()
        self.timeline_view.audio_track.set_video_waveform(np.zeros(0, dtype=np.float32), 0.0, None)
        if not self.audio_mgr.is_loaded():
            self.audio_mgr.unload_audio()
        self._update_all_views()
        self.status_bar.show_message("Video referensi dihapus")
        if self.timeline_view.audio_track.is_selected:
            self._on_audio_track_selected()

    def open_smart_beat_marking_dialog(self):
        has_audio = self.audio_mgr.is_loaded() and len(self.audio_mgr.waveform_peaks) > 10
        vid_peaks = getattr(self.timeline_view.audio_track, "video_waveform_peaks", None)
        vid_dur = getattr(self.timeline_view.audio_track, "video_duration", 0.0)
        has_video = vid_peaks is not None and len(vid_peaks) > 10 and vid_dur > 0.1

        if not has_audio and not has_video:
            reply = QMessageBox.question(
                self,
                "Belum Ada Musik / Video",
                "Muat file audio musik (WAV/MP3) atau Video MP4 terlebih dahulu untuk mendeteksi beat.\nIngin memilih file audio sekarang?",
                QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
            )
            if reply == QMessageBox.StandardButton.Yes:
                self._import_audio_dialog()
                has_audio = self.audio_mgr.is_loaded() and len(self.audio_mgr.waveform_peaks) > 10
                if not has_audio:
                    return
            else:
                return

        dlg = SmartBeatMarkerDialog(
            self.project,
            self.audio_mgr,
            video_peaks=vid_peaks,
            video_duration=vid_dur,
            active_track=self.timeline_view.active_track,
            parent=self,
        )
        if dlg.exec():
            self.timeline_view.refresh_tracks()
            self._update_all_views()
            clips_n = getattr(dlg, "generated_clips_count", 0)
            if clips_n > 0:
                msg = f"{len(self.project.markers)} marking beat & {clips_n} animasi acak sinkron musik diterapkan!"
            else:
                msg = f"{len(self.project.markers)} titik marking beat siap dipakai (klik ⚡ Auto→Marking untuk menyusun/random klip)."
            self.status_bar.show_message(f"Auto Beat Marking: {msg}")
            self.show_toast(
                "AUTO BEAT MARKING DITERAPKAN",
                msg,
                icon="♪",
                toast_type="success",
            )

    def open_marking_automation_dialog(self):
        vid_peaks = getattr(self.timeline_view.audio_track, "video_waveform_peaks", None)
        vid_dur = getattr(self.timeline_view.audio_track, "video_duration", 0.0)
        dlg = TimelineMarkingAutomationDialog(
            self.project,
            self.timeline_view.active_track,
            self.timeline_view.selected_clips,
            on_open_beat_generator=self.open_smart_beat_marking_dialog,
            audio_mgr=self.audio_mgr,
            video_peaks=vid_peaks,
            video_duration=vid_dur,
            parent=self,
        )
        if dlg.exec():
            self.timeline_view.refresh_tracks()
            self._update_all_views()
            msg = dlg.result_message or "Otomasi klip ke marking berhasil diterapkan!"
            self.status_bar.show_message(msg)
            self.show_toast("OTOMASI TIMELINE SELESAI", msg, icon="⚡", toast_type="success")

    def _on_auto_sync_beats(self):
        self.open_smart_beat_marking_dialog()

    def _poll_usb_devices(self, force_telemetry: bool = False):
        if SerialDeviceScanner.is_uploading or SerialDeviceScanner.active_upload_port:
            return
        if getattr(self, "_active_upload_dlg", None) is not None:
            return
        if getattr(self, "_active_devices_dlg", None) is not None:
            return
        if hasattr(self, "live_mirror") and self.live_mirror.is_enabled():
            return
        if self._usb_poll_worker is not None and self._usb_poll_worker.isRunning():
            return

        # Fast non-blocking port enumeration (< 1ms)
        ports = SerialDeviceScanner.scan_ports(check_trzk_info=False)
        current_ports = {p["port"]: p for p in ports}
        current_port_names = set(current_ports.keys())
        if self.is_playing and not force_telemetry and current_port_names == self._last_detected_ports:
            # Skip periodic telemetry polling during 25 FPS playback unless hardware plug/unplug occurred
            return
        prioritized_ports = sorted(ports, key=lambda p: (not p.get("is_esp", False), not p.get("is_native", False), p["port"]))

        is_initial = not self._initial_usb_scanned
        if is_initial:
            self._initial_usb_scanned = True
            newly_connected = set(current_port_names)
            disconnected = set()
        else:
            newly_connected = current_port_names - self._last_detected_ports
            disconnected = self._last_detected_ports - current_port_names

        retries_map = getattr(self, "_unverified_probe_retries", {})
        misses_map = getattr(self, "_ping_miss_counts", {})
        self._last_detected_ports = current_port_names
        if disconnected:
            for p_name in disconnected:
                self._port_bank_counts.pop(p_name, None)
                self._verified_trzk_ports.pop(p_name, None)
                self._prompted_fw_ports.discard(p_name)
                retries_map.pop(p_name, None)
                misses_map.pop(p_name, None)
                ControllerLiveSync.instance().release_port(p_name)
                self.show_toast(
                    "CHIP CONTROLLER TERPUTUS",
                    f"Koneksi ke port {p_name} terputus atau kabel USB dicabut",
                    icon="🔌",
                    toast_type="warning",
                )
        for p_name in newly_connected:
            retries_map.pop(p_name, None)
            misses_map.pop(p_name, None)

        if not prioritized_ports:
            if disconnected and hasattr(self, "timeline_view"):
                self.timeline_view.update_all_lanes()
            self._apply_usb_ui_snapshot([], newly_connected=set(), disconnected=disconnected)
            return

        esp_ports = [p for p in prioritized_ports if p.get("is_esp")]
        unverified_candidates = [
            p["port"] for p in prioritized_ports
            if p["port"] not in self._verified_trzk_ports
            and (p.get("is_esp") or retries_map.get(p["port"], 0) < 3)
            and (p.get("is_esp") or len(prioritized_ports) <= 6)
        ]
        ports_to_query = list(dict.fromkeys(
            [p["port"] for p in prioritized_ports if p["port"] in newly_connected and (p.get("is_esp") or len(prioritized_ports) <= 6)]
            + unverified_candidates
        ))

        self._usb_telem_tick = getattr(self, "_usb_telem_tick", 0) + 1
        allow_telem = (not self.is_playing and not ControllerLiveSync.instance().enabled)
        ports_to_ping = []
        fallback_query_ports = set()
        if allow_telem:
            verified_list = [p["port"] for p in prioritized_ports if p["port"] in self._verified_trzk_ports and p["port"] not in ports_to_query]
            ports_to_ping = verified_list
            if force_telemetry or (self._usb_telem_tick % 2 == 0):
                fallback_query_ports = set(verified_list)

        if not ports_to_query and not ports_to_ping:
            self._apply_usb_ui_snapshot(prioritized_ports, newly_connected=newly_connected, disconnected=disconnected)
            return

        # Show provisional connecting status on Bento immediately while background handshake runs
        if newly_connected or disconnected:
            self._apply_usb_ui_snapshot(prioritized_ports, newly_connected=newly_connected, disconnected=disconnected)

        self._retired_usb_workers = [rw for rw in self._retired_usb_workers if rw.isRunning()]
        w = _UsbPollWorker(
            ports_to_query=ports_to_query,
            ports_to_ping=ports_to_ping,
            fallback_query_ports=list(fallback_query_ports),
            prioritized_ports=prioritized_ports,
            newly_connected=newly_connected,
            disconnected=disconnected,
            is_initial=is_initial,
            parent=self,
        )
        w.poll_finished.connect(self._on_usb_poll_done)
        self._usb_poll_worker = w
        w.start()

    def _on_usb_poll_done(self, payload: dict):
        if self._usb_poll_worker is not None:
            self._retired_usb_workers.append(self._usb_poll_worker)
            self._usb_poll_worker = None
        if SerialDeviceScanner.is_uploading or SerialDeviceScanner.active_upload_port:
            return
        if hasattr(self, "live_mirror") and self.live_mirror.is_enabled():
            return

        prioritized_ports = list(payload.get("prioritized_ports") or [])
        queried_map = dict(payload.get("queried") or {})
        ping_map = dict(payload.get("pinged") or {})
        newly_connected = set(payload.get("newly_connected") or ())
        disconnected = set(payload.get("disconnected") or ())
        retries_map = getattr(self, "_unverified_probe_retries", {})
        misses_map = getattr(self, "_ping_miss_counts", {})

        need_retry = False
        has_verified_delta = False

        for p_entry in prioritized_ports:
            p_name = p_entry["port"]
            if p_name not in self._last_detected_ports:
                continue
            q_res = queried_map.get(p_name)
            if q_res:
                retries_map.pop(p_name, None)
                misses_map[p_name] = 0
                was_new = (p_name in newly_connected) or (p_name not in self._verified_trzk_ports)
                self._verified_trzk_ports[p_name] = q_res
                if "bank_counts" in q_res:
                    self._port_bank_counts[p_name] = list(q_res["bank_counts"])
                if was_new:
                    has_verified_delta = True
                    desc = q_res.get("ssid") or q_res.get("display_name") or p_name
                    fw_s = q_res.get("fw_version") or "?"
                    self.show_toast(
                        "CHIP CONTROLLER TERHUBUNG",
                        f"{desc} ({p_name}) siap — FW {fw_s}",
                        icon="⚡",
                        toast_type="success",
                    )
            elif p_name not in self._verified_trzk_ports:
                cnt = int(retries_map.get(p_name, 0)) + 1
                retries_map[p_name] = cnt
                if p_entry.get("is_esp") or cnt < 3:
                    need_retry = True
                if p_name in newly_connected and p_entry.get("is_esp"):
                    desc = p_entry.get("display_name") or p_entry.get("description") or p_name
                    self.show_toast(
                        "MENGHUBUNGKAN CONTROLLER",
                        f"Membaca identitas controller di {p_name} ({desc})...",
                        icon="⚡",
                        toast_type="info",
                    )

            p_res = ping_map.get(p_name)
            if p_res and p_name in self._verified_trzk_ports:
                misses_map[p_name] = 0
                cur = self._verified_trzk_ports[p_name]
                for k in (
                    "battery_pct", "temp_c", "mem_free_mb", "mem_total_mb",
                    "sync_channel", "standby_mode", "charging", "chg_full", "chip_id",
                ):
                    val = p_res.get(k)
                    if val is not None and (k != "chip_id" or val):
                        cur[k] = val
                if p_res.get("mem_free_mb") is not None:
                    cur["sd_free_mb"] = p_res.get("mem_free_mb")
                if p_res.get("mem_total_mb") is not None:
                    cur["sd_total_mb"] = p_res.get("mem_total_mb")
            elif not q_res and p_name in self._verified_trzk_ports and not self.is_playing and not ControllerLiveSync.instance().enabled:
                misses = int(misses_map.get(p_name, 0)) + 1
                misses_map[p_name] = misses
                if misses >= 3:
                    # Controller reset or stopped responding; re-verify cleanly instead of showing stale green card
                    misses_map.pop(p_name, None)
                    self._verified_trzk_ports.pop(p_name, None)
                    need_retry = True

        if need_retry:
            QTimer.singleShot(650, lambda: self._poll_usb_devices(force_telemetry=True))

        # Re-filter prioritized_ports against currently live ports
        live_prioritized = [p for p in prioritized_ports if p["port"] in self._last_detected_ports]
        self._apply_usb_ui_snapshot(
            live_prioritized,
            newly_connected=newly_connected if has_verified_delta else set(),
            disconnected=disconnected,
            has_verified_delta=has_verified_delta,
        )

    def _apply_usb_ui_snapshot(
        self,
        prioritized_ports: list,
        newly_connected: set,
        disconnected: set,
        has_verified_delta: bool = False,
    ):
        if (newly_connected or disconnected or has_verified_delta) and hasattr(self, "timeline_view"):
            self.timeline_view.update_all_lanes()

        verified_ports = [p for p in prioritized_ports if p["port"] in self._verified_trzk_ports]
        esp_unverified = [p for p in prioritized_ports if p.get("is_esp") and p["port"] not in self._verified_trzk_ports]
        chosen = verified_ports[0] if verified_ports else (esp_unverified[0] if esp_unverified else None)
        if chosen:
            p_name = chosen["port"]
            self._active_port = p_name
            connected_infos = [self._verified_trzk_ports[vp["port"]] for vp in verified_ports]
            for ep in esp_unverified:
                ep_info = dict(ep)
                ep_info["connecting"] = True
                connected_infos.append(ep_info)
            if hasattr(self.status_bar, "set_usb_devices"):
                self.status_bar.set_usb_devices(connected_infos, fallback_port=p_name)
            else:
                self.status_bar.set_usb_status(True, p_name, info=self._verified_trzk_ports.get(p_name))
            if hasattr(self.top_menu, "set_usb_connected"):
                self.top_menu.set_usb_connected(True)
            cached_counts = self._port_bank_counts.get(p_name)
            self.timeline_toolbar.set_bank_play_state(True, cached_counts)
            self._maybe_check_connected_firmware_update()
        else:
            self._active_port = None
            ControllerLiveSync.instance().set_enabled(False)
            ControllerLiveSync.instance().release_port()
            if hasattr(self.status_bar, "set_usb_devices"):
                self.status_bar.set_usb_devices([])
            else:
                self.status_bar.set_usb_status(False)
            if hasattr(self.top_menu, "set_usb_connected"):
                self.top_menu.set_usb_connected(False)
            self.timeline_toolbar.set_bank_play_state(False, [0, 0, 0, 0])

    def _maybe_check_connected_firmware_update(self):
        """Auto-checks online Firmware releases whenever new MixTrix Controller unit(s) connect over USB."""
        if (
            os.environ.get("MIXTRIX_NO_TUTORIAL_PROMPT") == "1"
            or os.environ.get("MIXTRIX_NO_UPDATE_CHECK") == "1"
            or os.environ.get("QT_QPA_PLATFORM") == "offscreen"
        ):
            return
        if self.is_playing or SerialDeviceScanner.is_uploading:
            return
        candidates = [
            dict(info) for p_name, info in self._verified_trzk_ports.items()
            if p_name in self._last_detected_ports and p_name not in self._prompted_fw_ports and info.get("is_trzk", True)
        ]
        if not candidates:
            return
        if self._cached_fw_release_info is not None:
            self._evaluate_fw_popup_for_devices(self._cached_fw_release_info)
            return
        if self._fw_auto_check_worker is not None and self._fw_auto_check_worker.isRunning():
            return
        try:
            from ..core.updater import FirmwareUpdateCheckWorker
            self._fw_auto_check_worker = FirmwareUpdateCheckWorker(parent=self)
            self._fw_auto_check_worker.check_finished.connect(self._on_auto_fw_check_done)
            self._fw_auto_check_worker.start()
        except Exception:
            pass

    def _on_auto_fw_check_done(self, info: dict):
        self._cached_fw_release_info = info if isinstance(info, dict) else {}
        self._evaluate_fw_popup_for_devices(self._cached_fw_release_info)

    def _evaluate_fw_popup_for_devices(self, info: dict):
        if not isinstance(info, dict) or info.get("status") != "ok":
            return
        latest = str(info.get("latest_version") or "").strip()
        dl_url = str(info.get("download_url") or "").strip()
        if not latest or not dl_url:
            return
        from ..core.updater import (
            is_newer_version,
            resolve_controller_device_type,
            pick_firmware_asset_for_device,
            classify_firmware_asset_variant,
        )
        assets_list = info.get("assets") or []
        outdated = []
        for p_name, dev in list(self._verified_trzk_ports.items()):
            if p_name not in self._last_detected_ports or p_name in self._prompted_fw_ports:
                continue
            self._prompted_fw_ports.add(p_name)
            canonical = resolve_controller_device_type(dev)
            if not canonical or canonical == "UNKNOWN":
                continue
            if assets_list:
                matched_asset = pick_firmware_asset_for_device(assets_list, port_info=dev)
            else:
                fb_name = str(info.get("asset_name") or "")
                matched_asset = {"name": fb_name} if (fb_name and classify_firmware_asset_variant(fb_name) == canonical) else None
            if not matched_asset:
                continue
            cur_fw = str(dev.get("fw_version") or "").strip()
            if (not cur_fw) or is_newer_version(latest, cur_fw):
                outdated.append(dict(dev))
        if not outdated:
            return
        def _show_popup(devs=outdated, fw_i=dict(info)):
            if getattr(self, "_fw_popup_open", False):
                return
            self._fw_popup_open = True
            try:
                from .update_dialog import FirmwareUpdateDialog
                dlg = FirmwareUpdateDialog(devs, fw_i, parent=self)
                dlg.exec()
            finally:
                self._fw_popup_open = False
        QTimer.singleShot(300, _show_popup)

    def _on_live_sync_feedback(self, level: str, msg: str):
        if msg.startswith("ERR:EMPTY|"):
            bank_tag = msg.split("|", 1)[1].upper()
            self.show_toast(
                f"{bank_tag} KOSONG DI CONTROLLER",
                f"Belum ada file animasi pada {bank_tag} di Memory Controller. Klik 'Render ke Bank' untuk mengisi {bank_tag} terlebih dahulu.",
                icon="⚠",
                toast_type="warning",
                duration_ms=5500,
            )
            self.status_bar.show_message(f"{bank_tag} kosong di Controller — Render ke Bank dulu.")
        else:
            self.show_toast("LIVE SYNC CONTROLLER", msg, icon="⚡", toast_type="warning", duration_ms=4500)
            self.status_bar.show_message(msg)
        if level == "error" and self.timeline_toolbar.btn_play_bank.isChecked():
            ControllerLiveSync.instance().set_enabled(False)
            self.timeline_toolbar.btn_play_bank.blockSignals(True)
            self.timeline_toolbar.btn_play_bank.setChecked(False)
            self.timeline_toolbar.btn_play_bank.blockSignals(False)
            self.timeline_toolbar._update_bank_play_button_state()

    def _on_bank_sync_toggled(self, active: bool, bank_code: str):
        sync = ControllerLiveSync.instance()
        if active:
            ports = self._resolve_live_mirror_ports()
            active_port = ports[0] if ports else getattr(self, "_active_port", None)
            if not active_port:
                self.timeline_toolbar.btn_play_bank.setChecked(False)
                self.timeline_toolbar._update_bank_play_button_state()
                self.status_bar.show_message("Hubungkan MixTrix Controller via USB untuk Live Sync Bank.")
                return
            for p_chk in (ports or [active_port]):
                if p_chk not in self._verified_trzk_ports:
                    queried = SerialDeviceScanner.query_device_info(p_chk, timeout=0.75)
                    if queried:
                        self._verified_trzk_ports[p_chk] = queried
                        if "bank_counts" in queried:
                            self._port_bank_counts[p_chk] = list(queried["bank_counts"])
                            if p_chk == active_port:
                                self.timeline_toolbar.set_bank_play_state(True, self._port_bank_counts[p_chk])
            sync.set_feedback_callback(lambda lvl, msg: self._live_sync_feedback_signal.emit(lvl, msg))
            extra_ports = {p: bank_code for p in ports[1:]} if len(ports) > 1 else {}
            sync.set_multi_targets(extra_ports)
            sync.set_enabled(True, port=active_port, bank_code=bank_code)
            sync_t = self._get_bank_sync_time(self.project.playhead_time)
            target_desc = f"{len(ports)} device" if len(ports) > 1 else active_port
            self.status_bar.show_message(f"Live Sync {bank_code.upper()} aktif ({target_desc}) @ {self.project.playhead_time:.2f}s (bank {sync_t:.2f}s)")
            if self.is_playing:
                sync.sync(sync_t, is_playing=True, force_play_cmd=True)
            else:
                self.play()
        else:
            sync.set_multi_targets({})
            sync.stop_playback(release_after=True)
            self.status_bar.show_message("Live Sync Bank dimatikan (Controller Standby)")

    def _on_play_bank_requested(self, bank_code: str):
        # State change already handled by _on_bank_sync_toggled; keep hook for status feedback
        pass

    def _update_all_views(self):
        self.timeline_toolbar.set_playhead_time(self.project.playhead_time)
        self.timeline_toolbar.set_range(self.project.start_range, self.project.end_range)
        self.timeline_view.ruler.update()
        self.timeline_view.playhead_overlay.update()
        self.timeline_view.audio_track.update()
        if hasattr(self.timeline_view, "blocking_track"):
            self.timeline_view.blocking_track.project = self.project
            self.timeline_view.blocking_track.update()
        self._update_status_bar()
        self._render_current_frame()

    def _update_status_bar(self):
        elem_count = sum(len(t.clips) for t in self.project.tracks)
        self.status_bar.update_stats(
            len(self.project.tracks), elem_count, self.project.start_range, self.project.end_range
        )

    # --- PROJECT FILE OPERATIONS (.tcp) ---
    def new_project(self):
        self.stop()
        self.project = TrisukaProject("Untitled Project")
        self.project.tracks.clear()
        self.project.audio_path = None
        self.project.audio_duration = 0.0
        self.project.audio_start_time = 0.0
        self.project.undo_stack.clear()
        self.project.redo_stack.clear()
        self.audio_mgr.unload_audio()
        self.video_player.stop()
        self.video_player.setSource(QUrl())
        self.video_panel.unload_video()
        self.timeline_view.audio_track.set_video_waveform(np.zeros(0, dtype=np.float32), 0.0, None)

        self.timeline_view.cancel_floating_paste()
        self.timeline_view.selected_clips = []
        self.timeline_view._last_click_anchor = None
        self.timeline_view.set_active_track(None)
        self.timeline_view.project = self.project
        self.timeline_view.ruler.project = self.project
        self.timeline_view.audio_track.project = self.project
        if hasattr(self.timeline_view, "master_fx_track"):
            self.timeline_view.master_fx_track.project = self.project
            self.timeline_view.master_fx_track.update()
        if hasattr(self.timeline_view, "blocking_track"):
            self.timeline_view.blocking_track.project = self.project
            self.timeline_view.blocking_track.set_selected_formations([])
            self.timeline_view.blocking_track.update()
        if hasattr(self.timeline_view.playhead_overlay, "project"):
            self.timeline_view.playhead_overlay.project = self.project
        self.timeline_view.audio_track.waveform_peaks = np.zeros(0, dtype=np.float32)
        self.timeline_view.refresh_tracks()
        self.inspector.current_track = None
        self.inspector.set_clip(None)
        self._update_undo_redo_ui()
        self._update_all_views()

    def open_project_dialog(self):
        from ..core.path_utils import get_last_dialog_dir, remember_dialog_dir
        path, _ = QFileDialog.getOpenFileName(
            self, "Open MixTrix Composer Project", get_last_dialog_dir("project"), "MixTrix Composer Project (*.mtcp *.tcp);;All Files (*.*)"
        )
        if path:
            remember_dialog_dir(path, "project")
            self.open_project_file(path)

    def open_project_file(self, path: str, is_autosave_restore: bool = False):
        if not os.path.exists(path):
            QMessageBox.warning(self, "Error", f"File tidak ditemukan: {path}")
            return
        try:
            self.stop()
            # Cleanly reset any previously loaded audio/video before loading the new project
            self.audio_mgr.unload_audio()
            self.timeline_view.audio_track.waveform_peaks = np.zeros(0, dtype=np.float32)
            self.video_player.stop()
            self.video_player.setSource(QUrl())
            self.video_panel.unload_video()
            self.timeline_view.audio_track.set_video_waveform(np.zeros(0, dtype=np.float32), 0.0, None)

            loaded_proj = TrisukaProject.load_from_tcp(path)
            saved_audio_offset = float(getattr(loaded_proj, "audio_start_time", 0.0) or 0.0)
            saved_end_range = float(getattr(loaded_proj, "end_range", 30.0) or 30.0)
            saved_manual_end = bool(getattr(loaded_proj, "_manual_end_range", False))

            is_from_autosave_dir = (
                is_autosave_restore
                or os.path.abspath(os.path.dirname(path)).lower() == os.path.abspath(self.autosave_mgr.autosave_dir).lower()
            )
            if is_from_autosave_dir:
                orig_fp = getattr(loaded_proj, "original_file_path", None)
                if orig_fp and os.path.abspath(os.path.dirname(orig_fp)).lower() != os.path.abspath(self.autosave_mgr.autosave_dir).lower():
                    loaded_proj.current_file_path = orig_fp
                else:
                    loaded_proj.current_file_path = None
                if loaded_proj.name.lower().startswith("autosave_"):
                    loaded_proj.name = "Untitled Project"

            self.project = loaded_proj
            self.project.undo_stack.clear()
            self.project.redo_stack.clear()
            self.timeline_view.cancel_floating_paste()
            self.timeline_view.selected_clips = []
            self.timeline_view._last_click_anchor = None
            self.timeline_view.active_track = None
            self.inspector.current_track = None
            self.inspector.set_clip(None)
            self.timeline_view.project = self.project
            self.timeline_view.ruler.project = self.project
            self.timeline_view.audio_track.project = self.project
            if hasattr(self.timeline_view, "master_fx_track"):
                self.timeline_view.master_fx_track.project = self.project
                self.timeline_view.master_fx_track.update()
            if hasattr(self.timeline_view, "blocking_track"):
                self.timeline_view.blocking_track.project = self.project
                self.timeline_view.blocking_track.set_selected_formations([])
                self.timeline_view.blocking_track.update()
            if hasattr(self.timeline_view, "master_canvas_track"):
                self.timeline_view.master_canvas_track.project = self.project
                self.timeline_view.master_canvas_track.selected_gid = None
                self.timeline_view.master_canvas_track.update()
            if hasattr(self.timeline_view.playhead_overlay, "project"):
                self.timeline_view.playhead_overlay.project = self.project
            try:
                from .timeline_view import _CLIP_CARD_CACHE
                _CLIP_CARD_CACHE.clear()
            except Exception:
                pass
            self.timeline_view.refresh_tracks()

            # Restore Audio Track (WAV/MP3/M4A/AAC/OGG/FLAC) + exact saved audio_start_time!
            if self.project.audio_path and os.path.exists(self.project.audio_path):
                self._load_audio_file(self.project.audio_path, mark_modified=False)
                self.project.audio_start_time = saved_audio_offset
                FrameProcessor.set_audio_bass_envelope(
                    self.audio_mgr.get_reactive_envelope(), self.audio_mgr.duration_sec, saved_audio_offset
                )

            # Restore Reference Video / MP4 dropped onto Audio Track!
            vpath = getattr(self.project, "video_path", None)
            if vpath and os.path.exists(vpath):
                self.load_video(vpath, mark_modified=False)

            self.project.end_range = saved_end_range
            self.project._manual_end_range = saved_manual_end
            self.project.is_modified = bool(is_from_autosave_dir and not self.project.current_file_path)

            converted_canvas_n = 0
            try:
                from .master_canvas_studio import needs_legacy_canvas_conversion, convert_and_precache_legacy_canvas_project
                if needs_legacy_canvas_conversion(self.project):
                    converted_canvas_n = convert_and_precache_legacy_canvas_project(
                        self.project, parent=self, show_dialog=bool(self.isVisible())
                    )
                    if converted_canvas_n > 0:
                        self.timeline_view.refresh_tracks()
                        if hasattr(self.timeline_view, "update_master_canvas_visibility"):
                            self.timeline_view.update_master_canvas_visibility()
            except Exception:
                converted_canvas_n = 0

            if not is_from_autosave_dir:
                self._record_recent_file(path)

            self._update_all_views()
            self._update_undo_redo_ui()
            if converted_canvas_n > 0:
                self.show_toast(
                    "PROJECT OPTIMIZED",
                    f"{converted_canvas_n} klip Canvas lama berhasil dikonversi ke Master Canvas v3.5.7",
                    icon="✦", toast_type="success",
                )
            if self.project.current_file_path:
                title_lbl = os.path.basename(self.project.current_file_path)
            else:
                title_lbl = self.project.name or "Untitled Project"
            self.setWindowTitle(f"MixTrix Composer - {title_lbl}")
        except Exception as e:
            QMessageBox.critical(self, "Error", f"Gagal membuka file .mtcp: {str(e)}")

    def import_project_dialog(self):
        from ..core.path_utils import get_last_dialog_dir, remember_dialog_dir
        path, _ = QFileDialog.getOpenFileName(
            self, "Import Project / Asset Pack", get_last_dialog_dir("project"), "MixTrix Project / Asset Pack (*.mtcp *.tcp);;All Files (*.*)"
        )
        if path:
            remember_dialog_dir(path, "project")
            try:
                self.project.push_undo_state()
                imp = TrisukaProject.load_from_tcp(path)
                for t in imp.tracks:
                    self.project.tracks.append(t)
                for m in imp.markers:
                    self.project.markers.append(m)
                existing_form_ids = {f.id for f in getattr(self.project, "blocking_formations", [])}
                for bf in getattr(imp, "blocking_formations", []) or []:
                    if bf.id in existing_form_ids:
                        bf.id = str(uuid.uuid4())[:8]
                    self.project.blocking_formations.append(bf)
                existing_mfx_ids = {x.id for x in getattr(self.project, "master_fx_clips", [])}
                for fx in getattr(imp, "master_fx_clips", []) or []:
                    if fx.id in existing_mfx_ids:
                        fx.id = str(uuid.uuid4())[:8]
                    self.project.master_fx_clips.append(fx)
                self.timeline_view.refresh_tracks()
                if hasattr(self.timeline_view, "blocking_track"):
                    self.timeline_view.blocking_track.update()
                if hasattr(self.timeline_view, "master_fx_track"):
                    self.timeline_view.master_fx_track.update()
                try:
                    from .master_canvas_studio import needs_legacy_canvas_conversion, convert_and_precache_legacy_canvas_project
                    if needs_legacy_canvas_conversion(self.project):
                        convert_and_precache_legacy_canvas_project(self.project, parent=self, show_dialog=bool(self.isVisible()))
                        self.timeline_view.refresh_tracks()
                except Exception:
                    pass
                self._update_undo_redo_ui()
                self._update_all_views()
                QMessageBox.information(self, "Import", "Sukses mengimport track, blocking, FX, dan elemen dari file .mtcp eksternal.")
            except Exception as e:
                QMessageBox.critical(self, "Error", f"Gagal import: {str(e)}")

    def save_project(self):
        if self.project.current_file_path:
            self.project.name = os.path.splitext(os.path.basename(self.project.current_file_path))[0]
            self.project.save_to_tcp(self.project.current_file_path)
            if self._has_meaningful_project_content():
                self.autosave_mgr.trigger_autosave(self.project)
                self.top_menu.update_autosave_menu(self.autosave_mgr.list_autosaves())
            self.setWindowTitle(f"MixTrix Composer - {os.path.basename(self.project.current_file_path)}")
            self.status_bar.show_message("Project Saved!")
        else:
            self.save_as_dialog()

    def save_as_dialog(self):
        from ..core.path_utils import get_last_dialog_dir, remember_dialog_dir
        default_fn = get_last_dialog_dir("project", f"{self.project.name or 'project'}.mtcp")
        path, _ = QFileDialog.getSaveFileName(
            self, "Save Project As", default_fn, "MixTrix Composer Project (*.mtcp)"
        )
        if path:
            remember_dialog_dir(path, "project")
            if not path.lower().endswith(".mtcp"):
                path += ".mtcp"
            self.project.name = os.path.splitext(os.path.basename(path))[0]
            self.project.save_to_tcp(path)
            if self._has_meaningful_project_content():
                self.autosave_mgr.trigger_autosave(self.project)
                self.top_menu.update_autosave_menu(self.autosave_mgr.list_autosaves())
            self.setWindowTitle(f"MixTrix Composer - {os.path.basename(path)}")
            self._record_recent_file(path)
            self.status_bar.show_message("Project Saved!")

    def export_bundle_dialog(self):
        from ..core.path_utils import get_last_dialog_dir, remember_dialog_dir
        path, _ = QFileDialog.getSaveFileName(
            self, "Export Project Package Bundle", get_last_dialog_dir("project", f"{self.project.name}_bundle.mtcp"), "MixTrix Composer Bundle (*.mtcp)"
        )
        if path:
            remember_dialog_dir(path, "project")
            if not path.lower().endswith(".mtcp"):
                path += ".mtcp"
            self.project.save_to_tcp(path, bundle_assets=True)
            QMessageBox.information(
                self, "Export Bundle Sukses",
                "Project paket (.mtcp) beserta seluruh asset gambar & audio di dalamnya berhasil diexport!"
            )

    def export_simulation_video_dialog(self, mode: str = "2d"):
        """Exports the live LED Simulator preview canvas (2D Standard or 3D Advance Stage) + optional audio into an .mp4 video."""
        if not self.project.tracks:
            QMessageBox.warning(self, "Export Video Simulasi", "Tambahkan minimal 1 device di timeline terlebih dahulu.")
            return

        is_3d = (str(mode).lower() == "3d")
        mode_tag = "3D" if is_3d else "2D"

        export_w, export_h = 1920, 1080
        export_show_labels = False
        export_watermark = False
        export_cam_mode = "drone_auto"
        export_fast_turbo = True  # Always-on Turbo Fast Render engine
        export_cinema_slate = False
        if is_3d:
            from PySide6.QtWidgets import QDialog, QVBoxLayout, QHBoxLayout, QComboBox, QCheckBox, QPushButton, QLabel, QFrame, QGridLayout
            opt_dlg = QDialog(self)
            opt_dlg.setWindowTitle("Render 3D Showreel — Client & Reels Export")
            opt_dlg.setFixedWidth(480)
            opt_dlg.setStyleSheet("""
                QDialog { background-color: #0b101c; color: #e8f0fa; }
                QFrame#renderCard { background-color: #111829; border: 1px solid #223252; border-radius: 9px; }
                QLabel { color: #cbd5e1; font-size: 11px; background: transparent; }
                QLabel#secTitle { color: #38bdf8; font-size: 10.5px; font-weight: 700; letter-spacing: 0.6px; }
                QComboBox { background: #162036; color: #ffffff; border: 1px solid #2c4066; border-radius: 6px; padding: 6px 10px; font-size: 11px; }
                QComboBox:hover { border-color: #38bdf8; }
                QCheckBox { color: #e2e8f0; font-size: 11px; spacing: 8px; }
                QPushButton { background: #182338; color: #ffffff; border: 1px solid #2c3e60; border-radius: 6px; padding: 7px 18px; font-weight: bold; }
                QPushButton:hover { border-color: #00e5ff; }
            """)
            ol = QVBoxLayout(opt_dlg)
            ol.setSpacing(12)
            ol.setContentsMargins(18, 16, 18, 16)

            hdr_row = QHBoxLayout()
            lbl_hdr = QLabel("<b>Render 3D Showreel (.mp4 + Audio)</b>")
            lbl_hdr.setStyleSheet("font-size: 14px; color: #f8fafc;")
            hdr_row.addWidget(lbl_hdr)
            hdr_row.addStretch()
            lbl_badge = QLabel("⚡ Turbo Fast Render")
            lbl_badge.setStyleSheet(
                "background: #0d2b3e; color: #38bdf8; border: 1px solid #0284c7; "
                "border-radius: 10px; padding: 2px 9px; font-size: 9.5px; font-weight: 700;"
            )
            hdr_row.addWidget(lbl_badge)
            ol.addLayout(hdr_row)

            # Card 1: Format, Resolusi & Virtual Drone Camera
            card_vid = QFrame(opt_dlg)
            card_vid.setObjectName("renderCard")
            gv = QGridLayout(card_vid)
            gv.setContentsMargins(12, 10, 12, 12)
            gv.setHorizontalSpacing(10)
            gv.setVerticalSpacing(9)

            lbl_s1 = QLabel("FORMAT VIDEO & VIRTUAL DRONE CAMERA")
            lbl_s1.setObjectName("secTitle")
            gv.addWidget(lbl_s1, 0, 0, 1, 2)

            gv.addWidget(QLabel("Format & Resolusi:"), 1, 0)
            cmb_res = QComboBox(card_vid)
            cmb_res.addItem("16:9 Full HD 1080p Cinema (1920 × 1080)", (1920, 1080))
            cmb_res.addItem("16:9 HD 720p Cepat (1280 × 720)", (1280, 720))
            cmb_res.addItem("9:16 Reels / TikTok Full HD (1080 × 1920)", (1080, 1920))
            cmb_res.addItem("9:16 Reels / WA Preview (720 × 1280)", (720, 1280))
            cmb_res.addItem("1:1 Square Instagram (1080 × 1080)", (1080, 1080))
            cmb_res.addItem("16:9 Draft Kilat (960 × 540)", (960, 540))
            gv.addWidget(cmb_res, 1, 1)

            gv.addWidget(QLabel("Kamera Drone 3D:"), 2, 0)
            cmb_cam = QComboBox(card_vid)
            cmb_cam.addItem("Virtual Drone — Auto Director (Orbit → Crane → Zoom)", "drone_auto")
            cmb_cam.addItem("Drone Crane Top-Down (Bird's-Eye View)", "drone_crane")
            cmb_cam.addItem("Front Locked (Statis Depan)", "front_locked")
            cmb_cam.addItem("Cinema Orbit 360° (Keliling Panggung)", "orbit_360")
            cmb_cam.addItem("Hero Dolly Push & Sweep (Masuk + Sapu)", "dolly_sweep")
            cmb_cam.addItem("Stage Fly-By (Front → Iso → Side)", "fly_by")
            cmb_cam.addItem("Beat-Reactive Cinema Punch", "beat_punch")
            gv.addWidget(cmb_cam, 2, 1)
            gv.setColumnStretch(1, 1)
            ol.addWidget(card_vid)

            # Card 2: Overlay & Branding
            card_ov = QFrame(opt_dlg)
            card_ov.setObjectName("renderCard")
            ov_lay = QVBoxLayout(card_ov)
            ov_lay.setContentsMargins(12, 10, 12, 12)
            ov_lay.setSpacing(7)

            lbl_s2 = QLabel("TAMPILAN & BRANDING KLIEN")
            lbl_s2.setObjectName("secTitle")
            ov_lay.addWidget(lbl_s2)

            chk_cinema = QCheckBox("Cinema Opening Slate (Intro Judul 2 Detik + Bar 2.39:1)", card_ov)
            chk_cinema.setChecked(False)
            ov_lay.addWidget(chk_cinema)

            chk_lbl = QCheckBox("Tampilkan Nama Payung / Unit (Label)", card_ov)
            chk_lbl.setChecked(False)
            ov_lay.addWidget(chk_lbl)

            chk_wm = QCheckBox("Tampilkan Watermark Judul Show & Timecode", card_ov)
            chk_wm.setChecked(True)
            ov_lay.addWidget(chk_wm)
            ol.addWidget(card_ov)

            btn_row = QHBoxLayout()
            btn_row.addStretch()
            b_cancel = QPushButton("Batal", opt_dlg)
            b_cancel.clicked.connect(opt_dlg.reject)
            b_ok = QPushButton("Render Showreel...", opt_dlg)
            b_ok.setStyleSheet(
                "background: qlineargradient(x1:0,y1:0,x2:1,y2:0,stop:0 #00b8ff,stop:1 #7c4dff); "
                "border: 1px solid #38f6ff; color: #fff; border-radius: 6px; padding: 7px 20px; font-weight: bold;"
            )
            b_ok.clicked.connect(opt_dlg.accept)
            btn_row.addWidget(b_cancel)
            btn_row.addWidget(b_ok)
            ol.addLayout(btn_row)

            if opt_dlg.exec() != QDialog.DialogCode.Accepted:
                return
            export_w, export_h = cmb_res.currentData()
            export_cam_mode = str(cmb_cam.currentData() or "drone_auto")
            export_fast_turbo = True
            export_cinema_slate = chk_cinema.isChecked()
            export_show_labels = chk_lbl.isChecked()
            export_watermark = chk_wm.isChecked()

        default_vid_dir = os.path.join(os.path.expanduser("~"), "Videos", "Mixtrix")
        try:
            os.makedirs(default_vid_dir, exist_ok=True)
        except Exception:
            default_vid_dir = ""
        if is_3d:
            aspect_tag = "reels_9x16" if export_h > export_w else ("square_1x1" if export_h == export_w else f"{export_h}p")
            default_name = f"{self.project.name}_showreel_3d_{aspect_tag}.mp4"
        else:
            default_name = f"{self.project.name}_simulasi.mp4"
        from ..core.path_utils import get_last_dialog_dir, remember_dialog_dir
        default_save_path = get_last_dialog_dir("export", default_name)
        out_path, _ = QFileDialog.getSaveFileName(
            self, f"Export Video Simulasi {mode_tag} (.mp4)", default_save_path, "MP4 Video (*.mp4)"
        )
        if not out_path:
            return
        remember_dialog_dir(out_path, "export")
        if not out_path.lower().endswith(".mp4"):
            out_path += ".mp4"

        self.stop()
        st = max(0.0, float(self.project.start_range))
        en = max(st + 0.2, float(self.project.end_range))
        fps = max(15, int(self.project.fps))
        slate_frames = int(round(fps * 2.0)) if (is_3d and export_cinema_slate) else 0
        num_frames = max(1, int(round((en - st) * fps)))
        total_out_frames = slate_frames + num_frames

        prev_adv = bool(getattr(self.simulator, "advance_mode", False))
        prev_vp = getattr(self.simulator.advance_stage.stage_canvas, "view_mode", "3d") if hasattr(self.simulator, "advance_stage") else "3d"
        if is_3d:
            self.simulator.set_advance_mode(True)
            self.simulator.advance_stage.set_viewport_mode("3d")
            QApplication.processEvents()
            canvas = self.simulator.advance_stage.stage_canvas
            vid_w, vid_h = export_w, export_h
        else:
            if prev_adv:
                self.simulator.set_advance_mode(False)
                QApplication.processEvents()
            canvas = self.simulator.canvas
            grab0 = canvas.grab().toImage().convertToFormat(QImage.Format.Format_RGB888)
            vid_w = (grab0.width() // 2) * 2
            vid_h = (grab0.height() // 2) * 2
            if vid_w < 64 or vid_h < 64:
                vid_w, vid_h = 800, 450

        from PySide6.QtWidgets import QProgressDialog
        prog = QProgressDialog(f"Merekam video simulasi LED {mode_tag} ({vid_w}×{vid_h})...", "Batal", 0, total_out_frames, self)
        prog.setWindowTitle(f"Export Video Simulasi {mode_tag} (.mp4)")
        prog.setWindowModality(Qt.WindowModality.WindowModal)
        prog.setMinimumDuration(0)
        prog.show()

        audio_src_path = None
        audio_src_offset = 0.0
        if self.project.audio_path and os.path.exists(self.project.audio_path):
            audio_src_path = self.project.audio_path
            audio_src_offset = float(getattr(self.project, "audio_start_time", 0.0) or 0.0)
        elif getattr(self, "video_panel", None) and self.video_panel.current_video_path and os.path.exists(self.video_panel.current_video_path):
            audio_src_path = self.video_panel.current_video_path
            audio_src_offset = float(getattr(self.timeline_view.audio_track, "video_start_time", 0.0) or 0.0)

        has_audio = bool(audio_src_path)

        # Locate FFmpeg for ultra-fast 1-pass direct rawvideo pipe + simultaneous AAC audio muxing!
        import subprocess, shutil
        ff = shutil.which("ffmpeg")
        if not ff:
            base_app_dir = os.path.dirname(os.path.abspath(sys.argv[0]))
            for cand in (
                os.path.join(base_app_dir, "ffmpeg.exe"),
                os.path.join(base_app_dir, "assets", "ffmpeg.exe"),
                r"C:\msys64\ucrt64\bin\ffmpeg.exe",
                r"C:\msys64\mingw64\bin\ffmpeg.exe",
                r"C:\ffmpeg\bin\ffmpeg.exe",
            ):
                if os.path.exists(cand):
                    ff = cand
                    break
        if not ff:
            try:
                import imageio_ffmpeg
                ff = imageio_ffmpeg.get_ffmpeg_exe()
            except Exception:
                ff = None

        ff_proc = None
        writer = None
        raw_vid_path = out_path
        if ff:
            # Auto-detect fastest working hardware GPU H.264 encoder once per session (NVENC / QSV / AMF -> libx264 ultrafast)
            if not hasattr(self, "_cached_ff_venc_args"):
                venc_chosen = ["-c:v", "libx264", "-preset", "ultrafast", "-crf", "21", "-tune", "fastdecode", "-threads", "0"]
                for cand_args in (
                    ["-c:v", "h264_nvenc", "-preset", "p1", "-rc", "vbr", "-cq", "22"],
                    ["-c:v", "h264_qsv", "-preset", "veryfast", "-global_quality", "22"],
                    ["-c:v", "h264_amf", "-quality", "speed", "-rc", "cqp", "-qp_i", "22", "-qp_p", "22"],
                ):
                    try:
                        test_r = subprocess.run(
                            [ff, "-hide_banner", "-f", "lavfi", "-i", "color=c=black:s=256x144:d=0.04", "-frames:v", "1"]
                            + cand_args + ["-f", "null", "-"],
                            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                            timeout=3,
                            creationflags=0x08000000 if sys.platform == "win32" else 0,
                        )
                        if test_r.returncode == 0:
                            venc_chosen = cand_args
                            break
                    except Exception:
                        pass
                self._cached_ff_venc_args = venc_chosen

            cmd_pipe = [
                ff, "-y",
                "-f", "rawvideo", "-vcodec", "rawvideo",
                "-pix_fmt", "rgb24", "-s", f"{vid_w}x{vid_h}", "-r", str(fps),
                "-i", "pipe:0",
            ]
            if has_audio:
                aud_rel = st - audio_src_offset
                slate_sec = (slate_frames / float(fps)) if slate_frames > 0 else 0.0
                itsoff_args = ["-itsoffset", f"{slate_sec:.3f}"] if slate_sec > 0.01 else []
                if aud_rel >= 0.0:
                    cmd_pipe += itsoff_args + ["-ss", f"{aud_rel:.3f}", "-i", audio_src_path, "-map", "0:v:0", "-map", "1:a:0"]
                else:
                    delay_ms = int(round((abs(aud_rel) + slate_sec) * 1000.0))
                    cmd_pipe += [
                        "-i", audio_src_path,
                        "-filter_complex", f"[1:a]adelay={delay_ms}|{delay_ms}[aout]",
                        "-map", "0:v:0", "-map", "[aout]",
                    ]
                cmd_pipe += ["-c:a", "aac", "-b:a", "192k", "-shortest"]
            cmd_pipe += self._cached_ff_venc_args + [
                "-pix_fmt", "yuv420p", "-movflags", "+faststart", out_path,
            ]
            try:
                ff_proc = subprocess.Popen(
                    cmd_pipe,
                    stdin=subprocess.PIPE,
                    stdout=subprocess.DEVNULL,
                    stderr=subprocess.DEVNULL,
                    bufsize=vid_w * vid_h * 3 * 4,
                    creationflags=0x08000000 if sys.platform == "win32" else 0,
                )
            except Exception as e_pipe:
                print("FFmpeg pipe fallback:", e_pipe)
                ff_proc = None

        if ff_proc is None:
            raw_vid_path = out_path + ".raw.mp4" if has_audio else out_path
            fourcc = cv2.VideoWriter_fourcc(*"mp4v")
            writer = cv2.VideoWriter(raw_vid_path, fourcc, float(fps), (vid_w, vid_h))

        orig_t = self.project.playhead_time
        cancelled = False
        prev_cam = None
        if is_3d:
            # Save user's viewport camera, then switch to comfortable auto-framed Front camera for clean client preview!
            prev_cam = (
                float(canvas.cam_yaw),
                float(canvas.cam_pitch),
                float(canvas.cam_dist),
                canvas.cam_target.copy(),
            )
            max_abs_x = 2.0
            min_z, max_z = 1.6, 2.0
            forms = getattr(self.project, "blocking_formations", None) or []
            if forms:
                zs = []
                xs = []
                for fm in forms:
                    for _tid, pdict in (getattr(fm, "positions", None) or {}).items():
                        xs.append(abs(float(pdict.get("x", 0.0))))
                        zs.append(float(pdict.get("z", 1.8)))
                if xs:
                    max_abs_x = max(1.6, max(xs))
                if zs:
                    min_z = min(zs)
                    max_z = max(zs)
            else:
                n_tr = max(1, len(self.project.tracks))
                max_abs_x = max(1.6, (n_tr - 1) * 0.85)
            z_mid = max(1.30, min(2.25, (min_z + max_z) * 0.5))
            d_x = ((max_abs_x + 0.90) * 1.28) / 0.71
            d_z = (((max_z - z_mid) + 1.05) * 1.28) / 0.35
            base_cam_yaw = 0.0
            base_cam_pitch = 0.16
            base_cam_dist = max(8.4, min(13.5, max(d_x, d_z)))
            canvas.cam_yaw = base_cam_yaw
            canvas.cam_pitch = base_cam_pitch
            canvas.cam_dist = base_cam_dist
            canvas.cam_target = np.array([0.0, 0.0, z_mid], dtype=np.float32)
            canvas.setUpdatesEnabled(False)

        # Async writer thread overlaps Python frame rendering with FFmpeg GPU/CPU encoding!
        import queue
        write_q = queue.Queue(maxsize=12) if ff_proc is not None else None
        writer_thread = None
        if ff_proc is not None and write_q is not None:
            def _pipe_writer():
                try:
                    while True:
                        chunk = write_q.get()
                        if chunk is None:
                            break
                        ff_proc.stdin.write(chunk)
                except Exception:
                    pass
            writer_thread = threading.Thread(target=_pipe_writer, daemon=True)
            writer_thread.start()

        self._is_exporting_video = True
        try:
            row_bytes_exact = vid_w * 3
            t_exp_start = time.perf_counter()

            def _write_qimg(qimg_out: QImage):
                if ff_proc is not None and write_q is not None:
                    if qimg_out.width() == vid_w and qimg_out.height() == vid_h and qimg_out.bytesPerLine() == row_bytes_exact:
                        write_q.put(bytes(qimg_out.constBits()))
                    else:
                        ptr = qimg_out.constBits()
                        arr = np.frombuffer(ptr, dtype=np.uint8).reshape((qimg_out.height(), qimg_out.bytesPerLine()))
                        rgb = arr[:, :qimg_out.width() * 3].reshape((qimg_out.height(), qimg_out.width(), 3))
                        if rgb.shape[1] != vid_w or rgb.shape[0] != vid_h:
                            rgb = cv2.resize(rgb, (vid_w, vid_h), interpolation=cv2.INTER_AREA)
                        write_q.put(np.ascontiguousarray(rgb).tobytes())
                elif writer is not None:
                    ptr = qimg_out.constBits()
                    arr = np.frombuffer(ptr, dtype=np.uint8).reshape((qimg_out.height(), qimg_out.bytesPerLine()))
                    rgb = arr[:, :qimg_out.width() * 3].reshape((qimg_out.height(), qimg_out.width(), 3))
                    bgr = cv2.cvtColor(rgb, cv2.COLOR_RGB2BGR)
                    if bgr.shape[1] != vid_w or bgr.shape[0] != vid_h:
                        bgr = cv2.resize(bgr, (vid_w, vid_h), interpolation=cv2.INTER_AREA)
                    writer.write(bgr)

            def _update_prog(done_n: int):
                if done_n % 8 == 0 or done_n == total_out_frames:
                    el_s = max(0.05, time.perf_counter() - t_exp_start)
                    cur_fps = done_n / el_s
                    rem_s = max(0.0, (total_out_frames - done_n) / max(0.5, cur_fps))
                    eta_str = f"{int(rem_s // 60)}m {int(rem_s % 60)}d" if rem_s >= 60 else f"{int(round(rem_s))} detik"
                    prog.setLabelText(
                        f"Merekam Showreel {mode_tag} ({vid_w}×{vid_h})...\n"
                        f"Frame {done_n}/{total_out_frames}  •  {cur_fps:.1f} FPS  •  Sisa ~{eta_str}"
                    )
                    prog.setValue(done_n)
                    QApplication.processEvents()

            # Optional Point 6 Cinema Opening Slate (2 seconds)
            for si in range(slate_frames):
                if prog.wasCanceled():
                    cancelled = True
                    break
                sp = (si + 1) / float(max(1, slate_frames))
                s_img = canvas.render_cinema_slate(
                    vid_w, vid_h,
                    title=(self.project.name or "MixTrix 3D Show"),
                    subtitle="MIXTRIX STUDIO · CLIENT 3D SHOWREEL",
                    progress_01=sp,
                )
                _write_qimg(s_img)
                _update_prog(si + 1)

            for fi in range(num_frames):
                if cancelled or prog.wasCanceled():
                    cancelled = True
                    break
                cur_t = st + (fi / float(fps))
                self.project.playhead_time = cur_t
                self._render_current_frame()
                if is_3d:
                    # Point 6 Dynamic Cinema Camera Trajectory
                    if export_cam_mode != "front_locked":
                        u = fi / float(max(1, num_frames - 1))
                        if export_cam_mode == "drone_auto":
                            # Multi-act Virtual Drone Director: Wide Orbit -> High Crane Bird's-Eye -> Dramatic Zoom-In
                            bass = FrameProcessor.get_bass_energy_at(cur_t)
                            if u < 0.35:
                                p_u = u / 0.35
                                ease = 0.5 - 0.5 * math.cos(p_u * math.pi)
                                canvas.cam_yaw = -0.55 + 1.10 * ease
                                canvas.cam_pitch = 0.22 + 0.16 * ease
                                canvas.cam_dist = base_cam_dist * (1.12 - 0.10 * ease - 0.03 * bass)
                            elif u < 0.70:
                                p_u = (u - 0.35) / 0.35
                                arc = math.sin(p_u * math.pi)
                                canvas.cam_yaw = 0.55 - 0.55 * p_u
                                canvas.cam_pitch = 0.38 + 0.58 * arc  # High crane bird's-eye peak
                                canvas.cam_dist = base_cam_dist * (1.02 + 0.14 * arc - 0.04 * bass)
                            else:
                                p_u = (u - 0.70) / 0.30
                                ease = 0.5 - 0.5 * math.cos(p_u * math.pi)
                                canvas.cam_yaw = math.sin(p_u * math.pi * 1.5) * 0.38
                                canvas.cam_pitch = 0.38 - 0.18 * ease
                                canvas.cam_dist = base_cam_dist * (1.02 - 0.24 * ease - 0.05 * bass)
                        elif export_cam_mode == "drone_crane":
                            # Smooth Crane Lift up to Bird's-Eye Top-Down & back
                            arc = math.sin(u * math.pi)
                            canvas.cam_yaw = math.sin(u * math.pi * 2.0) * 0.28
                            canvas.cam_pitch = 0.22 + 0.78 * (arc ** 1.2)
                            canvas.cam_dist = base_cam_dist * (1.05 + 0.18 * arc)
                        elif export_cam_mode == "orbit_360":
                            canvas.cam_yaw = math.sin(u * math.pi * 2.0) * 1.15
                            canvas.cam_pitch = 0.22 + 0.14 * math.sin(u * math.pi * 2.0)
                            canvas.cam_dist = base_cam_dist * (1.02 - 0.08 * math.sin(u * math.pi))
                        elif export_cam_mode == "dolly_sweep":
                            ease = 0.5 - 0.5 * math.cos(u * math.pi)
                            canvas.cam_yaw = (u - 0.5) * 0.72
                            canvas.cam_pitch = 0.16 + 0.10 * ease
                            canvas.cam_dist = base_cam_dist * (1.16 - 0.24 * ease)
                        elif export_cam_mode == "fly_by":
                            canvas.cam_yaw = math.sin(u * math.pi * 1.5) * 1.25
                            canvas.cam_pitch = 0.18 + 0.26 * (math.sin(u * math.pi) ** 2)
                            canvas.cam_dist = base_cam_dist * (1.08 - 0.16 * math.sin(u * math.pi))
                        elif export_cam_mode == "beat_punch":
                            bass = FrameProcessor.get_bass_energy_at(cur_t)
                            canvas.cam_yaw = math.sin(u * math.pi * 2.0) * 0.45
                            canvas.cam_pitch = 0.19 + 0.05 * math.cos(u * math.pi * 2.0)
                            canvas.cam_dist = base_cam_dist * (1.02 - 0.09 * bass)

                    mins = int(cur_t // 60)
                    secs = cur_t % 60.0
                    tc_str = f"{mins:02d}:{secs:05.2f}" if export_watermark else ""
                    wm_str = (self.project.name or "MixTrix 3D Show") if export_watermark else ""
                    qimg = canvas.render_to_image(
                        vid_w, vid_h,
                        show_labels=export_show_labels,
                        watermark_title=wm_str,
                        timecode_str=tc_str,
                        fast_mode=True,
                        letterbox=(export_cinema_slate and vid_w >= vid_h),
                    )
                else:
                    qimg = canvas.grab().toImage().convertToFormat(QImage.Format.Format_RGB888)

                _write_qimg(qimg)
                _update_prog(slate_frames + fi + 1)
        finally:
            self._is_exporting_video = False
            if write_q is not None and writer_thread is not None:
                try:
                    write_q.put(None)
                    writer_thread.join(timeout=15)
                except Exception:
                    pass
            if ff_proc is not None:
                try:
                    if ff_proc.stdin:
                        ff_proc.stdin.close()
                except Exception:
                    pass
                try:
                    ff_proc.wait(timeout=30)
                except Exception:
                    try:
                        ff_proc.kill()
                    except Exception:
                        pass
            if writer is not None:
                writer.release()
            if is_3d:
                if prev_cam is not None:
                    canvas.cam_yaw, canvas.cam_pitch, canvas.cam_dist, canvas.cam_target = prev_cam
                canvas.setUpdatesEnabled(True)
                if hasattr(canvas, "release_export_buffers"):
                    canvas.release_export_buffers()
            self.project.playhead_time = orig_t
            if self.simulator.advance_mode != prev_adv:
                self.simulator.set_advance_mode(prev_adv)
            if hasattr(self.simulator, "advance_stage"):
                self.simulator.advance_stage.set_viewport_mode(prev_vp)
            self._render_current_frame()
            prog.close()

        if cancelled:
            try:
                if os.path.exists(raw_vid_path):
                    os.remove(raw_vid_path)
            except Exception:
                pass
            return

        # Fallback FFmpeg audio muxing only when cv2.VideoWriter fallback path was used
        if ff_proc is None and has_audio and raw_vid_path != out_path:
            import subprocess, shutil
            ff = shutil.which("ffmpeg")
            if not ff:
                base_app_dir = os.path.dirname(os.path.abspath(sys.argv[0]))
                for cand in (
                    os.path.join(base_app_dir, "ffmpeg.exe"),
                    os.path.join(base_app_dir, "assets", "ffmpeg.exe"),
                    r"C:\msys64\ucrt64\bin\ffmpeg.exe",
                    r"C:\msys64\mingw64\bin\ffmpeg.exe",
                    r"C:\ffmpeg\bin\ffmpeg.exe",
                ):
                    if os.path.exists(cand):
                        ff = cand
                        break
            if not ff:
                try:
                    import imageio_ffmpeg
                    ff = imageio_ffmpeg.get_ffmpeg_exe()
                except Exception:
                    ff = None
            muxed = False
            if ff:
                try:
                    aud_rel = st - audio_src_offset
                    cmd_mux = [ff, "-y", "-i", raw_vid_path]
                    if aud_rel >= 0.0:
                        cmd_mux += ["-ss", f"{aud_rel:.3f}", "-i", audio_src_path, "-map", "0:v:0", "-map", "1:a:0"]
                    else:
                        delay_ms = int(round(abs(aud_rel) * 1000.0))
                        cmd_mux += [
                            "-i", audio_src_path,
                            "-filter_complex", f"[1:a]adelay={delay_ms}|{delay_ms}[aout]",
                            "-map", "0:v:0", "-map", "[aout]",
                        ]
                    cmd_mux += [
                        "-c:v", "libx264", "-preset", "veryfast", "-crf", "20", "-pix_fmt", "yuv420p",
                        "-c:a", "aac", "-b:a", "192k", "-shortest", "-movflags", "+faststart", out_path,
                    ]
                    res = subprocess.run(
                        cmd_mux,
                        capture_output=True,
                        creationflags=0x08000000 if sys.platform == "win32" else 0
                    )
                    if res.returncode != 0 or not os.path.exists(out_path):
                        # Fallback to stream-copy video if libx264 unavailable
                        cmd_fb = [
                            ff, "-y", "-i", raw_vid_path,
                            "-ss", f"{max(0.0, aud_rel):.3f}", "-i", audio_src_path,
                            "-map", "0:v:0", "-map", "1:a:0",
                            "-c:v", "copy", "-c:a", "aac", "-b:a", "192k", "-shortest", out_path,
                        ]
                        res = subprocess.run(
                            cmd_fb,
                            capture_output=True,
                            creationflags=0x08000000 if sys.platform == "win32" else 0
                        )
                    if res.returncode == 0 and os.path.exists(out_path):
                        muxed = True
                    else:
                        print("FFmpeg mux warning:", (res.stderr or b"").decode("utf-8", errors="ignore")[-400:])
                except Exception as e_mux:
                    print("FFmpeg mux exception:", e_mux)
            if muxed:
                try:
                    os.remove(raw_vid_path)
                except Exception:
                    pass
            else:
                try:
                    if os.path.exists(out_path):
                        os.remove(out_path)
                    os.rename(raw_vid_path, out_path)
                except Exception:
                    pass

        self.show_toast("VIDEO SIMULASI TERSIMPAN", os.path.basename(out_path), icon="🎬", toast_type="success")
        msg_done = QMessageBox(self)
        msg_done.setWindowTitle("Export Video Simulasi Sukses")
        msg_done.setIcon(QMessageBox.Icon.Information)
        msg_done.setText(f"Video simulasi berhasil disimpan ke:\n{out_path}")
        btn_open_folder = msg_done.addButton("📁 Buka Folder Video", QMessageBox.ButtonRole.ActionRole)
        btn_play_vid = msg_done.addButton("▶ Putar Video", QMessageBox.ButtonRole.ActionRole)
        msg_done.addButton("Tutup", QMessageBox.ButtonRole.AcceptRole)
        msg_done.exec()
        clicked_b = msg_done.clickedButton()
        if clicked_b == btn_open_folder:
            try:
                norm_p = os.path.normpath(out_path)
                subprocess.Popen(["explorer", f"/select,{norm_p}"])
            except Exception:
                pass
        elif clicked_b == btn_play_vid:
            try:
                os.startfile(out_path)
            except Exception:
                pass

    def _check_autosave_recovery(self):
        if not self.isVisible():
            return
        latest = self.autosave_mgr.get_latest_autosave()
        if not latest:
            return
        snap_path = latest.get("path") or latest.get("filepath", "")
        if not snap_path or not os.path.exists(snap_path):
            return
        disp_name = latest.get("project_name") or latest.get("filename", "")
        if self._had_unclean_exit:
            title = "Restore Last Project (Auto-Save Recovery)"
            body = (
                f"MixTrix Composer sebelumnya tidak ditutup secara normal.\n\n"
                f"Pulihkan project terakhir dari Auto-Save?\n"
                f"Project: {disp_name}\n"
                f"Waktu Simpan: {latest['time']}"
            )
        else:
            title = "Restore Last Project"
            body = (
                f"Ditemukan sesi project terakhir yang disimpan otomatis.\n\n"
                f"Ingin melanjutkan / memulihkan project terakhir?\n"
                f"Project: {disp_name}\n"
                f"Waktu Simpan: {latest['time']}"
            )
        reply = QMessageBox.question(
            self,
            title,
            body,
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
            QMessageBox.StandardButton.Yes
        )
        if reply == QMessageBox.StandardButton.Yes:
            self.open_project_file(snap_path, is_autosave_restore=True)

    def _has_meaningful_project_content(self) -> bool:
        p = self.project
        if any(len(t.clips) > 0 for t in p.tracks):
            return True
        if len(getattr(p, "blocking_formations", [])) > 0:
            return True
        if p.audio_path or getattr(p, "video_path", None) or len(p.markers) > 0 or len(p.tracks) > 0:
            return True
        return False

    def _schedule_quick_autosave(self):
        if hasattr(self, "_quick_autosave_timer"):
            self._quick_autosave_timer.start()

    def _auto_save(self, force: bool = False):
        try:
            if not force and not getattr(self.project, "is_modified", False):
                return
            if not self._has_meaningful_project_content():
                return
            self.autosave_mgr.trigger_autosave(self.project)
            self.top_menu.update_autosave_menu(self.autosave_mgr.list_autosaves())
        except Exception:
            pass

    def _load_recent_files(self) -> List[str]:
        try:
            from PySide6.QtCore import QSettings
            s = QSettings("Mixtrix", "MixtrixComposer")
            raw = s.value("files/recent", [])
            if isinstance(raw, str):
                raw = [raw] if raw else []
            elif not isinstance(raw, list):
                raw = list(raw) if raw else []
            return [p for p in raw if isinstance(p, str) and os.path.exists(p)][:10]
        except Exception:
            return []

    def _save_recent_files(self):
        try:
            from PySide6.QtCore import QSettings
            s = QSettings("Mixtrix", "MixtrixComposer")
            s.setValue("files/recent", self.recent_files[:10])
        except Exception:
            pass

    def _record_recent_file(self, path: str):
        if not path or not os.path.exists(path):
            return
        norm = os.path.abspath(path)
        if norm in self.recent_files:
            self.recent_files.remove(norm)
        self.recent_files.insert(0, norm)
        self.recent_files = self.recent_files[:10]
        self._save_recent_files()
        self.top_menu.update_recent_menu(self.recent_files[:8])

    def open_devices_info(self):
        if hasattr(self, "_active_devices_dlg") and self._active_devices_dlg is not None:
            try:
                if self._active_devices_dlg.isVisible():
                    self._active_devices_dlg.raise_()
                    self._active_devices_dlg.activateWindow()
                    return
            except RuntimeError:
                self._active_devices_dlg = None

        self.usb_poll_timer.stop()
        ControllerLiveSync.instance().set_enabled(False)
        ControllerLiveSync.instance().release_port()
        if hasattr(self, "timeline_toolbar") and self.timeline_toolbar.btn_play_bank.isChecked():
            self.timeline_toolbar.btn_play_bank.blockSignals(True)
            self.timeline_toolbar.btn_play_bank.setChecked(False)
            self.timeline_toolbar.btn_play_bank.blockSignals(False)
            self.timeline_toolbar._update_bank_play_button_state()
        self._active_devices_dlg = DevicesDialog(self)
        def _on_devices_closed():
            self._active_devices_dlg = None
            if not self.usb_poll_timer.isActive():
                self.usb_poll_timer.start()
            QTimer.singleShot(150, lambda: self._poll_usb_devices(force_telemetry=True))
        self._active_devices_dlg.finished.connect(_on_devices_closed)
        self._active_devices_dlg.open()

    def open_group_chaser_dialog(self):
        try:
            from .group_chaser_dialog import GroupChaserDialog
            dlg = GroupChaserDialog(self.project, self)
            if dlg.exec():
                self.timeline_view.refresh_tracks()
                self.timeline_view.update()
                if self.timeline_view.selected_clip:
                    self.inspector.set_clip(self.timeline_view.selected_clip)
                self.project.is_modified = True
                self._update_all_views()
        except Exception as e:
            print(f"Error opening group chaser dialog: {e}")

    def open_upload_dialog(self):
        if hasattr(self, "_active_upload_dlg") and self._active_upload_dlg is not None:
            try:
                if self._active_upload_dlg.isVisible():
                    self._active_upload_dlg.raise_()
                    self._active_upload_dlg.activateWindow()
                    return
            except RuntimeError:
                self._active_upload_dlg = None

        self.usb_poll_timer.stop()
        ControllerLiveSync.instance().set_enabled(False)
        ControllerLiveSync.instance().release_port()
        if hasattr(self, "timeline_toolbar") and self.timeline_toolbar.btn_play_bank.isChecked():
            self.timeline_toolbar.btn_play_bank.blockSignals(True)
            self.timeline_toolbar.btn_play_bank.setChecked(False)
            self.timeline_toolbar.btn_play_bank.blockSignals(False)
            self.timeline_toolbar._update_bank_play_button_state()
        self._active_upload_dlg = UploadDialog(self.project, self)
        def _on_upload_closed():
            self._active_upload_dlg = None
            if not self.usb_poll_timer.isActive():
                self.usb_poll_timer.start()
            QTimer.singleShot(150, self._poll_usb_devices)
        self._active_upload_dlg.finished.connect(_on_upload_closed)
        self._active_upload_dlg.open()

    def dragEnterEvent(self, event):
        if event.mimeData().hasUrls():
            event.acceptProposedAction()

    def dragMoveEvent(self, event):
        if event.mimeData().hasUrls():
            event.acceptProposedAction()
        else:
            event.ignore()

    def dropEvent(self, event):
        if event.mimeData().hasUrls():
            urls = event.mimeData().urls()
            paths = [u.toLocalFile() for u in urls if os.path.exists(u.toLocalFile())]
            audio_paths = [p for p in paths if p.lower().endswith((".wav", ".mp3", ".ogg", ".flac", ".m4a", ".aac"))]
            media_paths = [p for p in paths if p not in audio_paths]

            if audio_paths:
                self._load_audio_file(audio_paths[0])
            if media_paths:
                self.asset_library.import_files(media_paths)
            event.acceptProposedAction()

    def closeEvent(self, event: QCloseEvent):
        if hasattr(self, "_quick_autosave_timer"):
            self._quick_autosave_timer.stop()
        self.autosave_timer.stop()
        # Save last session snapshot FIRST (before unloading audio/video) so exact latest project + audio are preserved!
        try:
            if self._has_meaningful_project_content():
                self.autosave_mgr.trigger_autosave(self.project)
        except Exception:
            pass
        try:
            QApplication.instance().removeEventFilter(self.global_shortcut_filter)
        except Exception:
            pass
        self.stop()
        if hasattr(self, "live_mirror"):
            self.live_mirror.shutdown()
        ControllerLiveSync.instance().stop_playback(release_after=True)
        ControllerLiveSync.instance().release_port()
        self.playback_timer.stop()
        self.usb_poll_timer.stop()
        for w in (
            getattr(self, "_usb_poll_worker", None),
            getattr(self, "_fw_auto_check_worker", None),
            *getattr(self, "_retired_usb_workers", []),
        ):
            if w is not None and w.isRunning():
                w.wait(1200)
        try:
            self.video_player.stop()
            self.video_player.setSource(QUrl())
            self.video_panel.unload_video()
        except Exception:
            pass
        self._save_recent_files()
        try:
            if hasattr(self, "_session_sentinel") and os.path.exists(self._session_sentinel):
                os.remove(self._session_sentinel)
        except Exception:
            pass
        event.accept()
