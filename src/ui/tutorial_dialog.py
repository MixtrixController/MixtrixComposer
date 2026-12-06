"""
MixTrix Composer v3.2 Studio Pro — Welcome Tutorial & Feature Showcase Dialog
- Auto-opens on startup unless user checks "Jangan tampilkan lagi" (Don't show again)
- Accessible anytime via Help -> Tutorial & Panduan Cepat
- Segmented Switch: [ ▶ Video Tutorial | ✦ Highlight Fitur ]
- BOTH tabs feature crisp, rock-steady (zero-shake) built-in HD MP4 video players
  (mixtrix_tutorial.mp4 & mixtrix_features.mp4) with clickable chapter pills!
"""

import os
import cv2
import numpy as np
from typing import Optional, List, Tuple

from PySide6.QtCore import Qt, QTimer, QPoint, QSettings, QUrl, QSize
from PySide6.QtGui import QImage, QPixmap, QGuiApplication
from PySide6.QtWidgets import (
    QDialog, QWidget, QVBoxLayout, QHBoxLayout,
    QLabel, QPushButton, QCheckBox, QFrame, QSlider, QSizePolicy
)
try:
    from PySide6.QtMultimedia import QMediaPlayer, QAudioOutput
except Exception:
    QMediaPlayer = None
    QAudioOutput = None

from ..core.path_utils import get_resource_path
from ..core.updater import APP_VERSION
from .vector_icons import make_ui_icon

SETTINGS_ORG = "Mixtrix"
SETTINGS_APP = "MixtrixComposer"
SETTINGS_KEY_HIDE_TUTORIAL = "onboarding/dont_show_tutorial"


def should_show_tutorial_on_startup() -> bool:
    s = QSettings(SETTINGS_ORG, SETTINGS_APP)
    return not bool(s.value(SETTINGS_KEY_HIDE_TUTORIAL, False, type=bool))


def set_dont_show_tutorial(hide: bool):
    s = QSettings(SETTINGS_ORG, SETTINGS_APP)
    s.setValue(SETTINGS_KEY_HIDE_TUTORIAL, bool(hide))


class TutorialDialog(QDialog):
    """Frameless Rounded MixTrix v3.2 Studio Pro Tutorial & Feature Highlight Video Modal."""

    MODES = {
        0: {
            "video": "assets/tutorials/mixtrix_tutorial.mp4",
            "chapters": [
                ("1. Workspace && Audio", 3.2),
                ("2. Clips && Inspector", 94.1),
                ("3. 3D Stage && Upload", 163.9),
                ("4. Canvas Pro v3.7", 269.1),
            ],
        },
        1: {
            "video": "assets/tutorials/mixtrix_features.mp4",
            "chapters": [
                ("✦ Studio Pro UI", 0.0),
                ("✦ 3D && 2D Stage 1:1", 7.0),
                ("✦ Inspector && Saturasi", 14.0),
                ("✦ USB && Export 1080p", 21.0),
            ],
        },
    }

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setWindowTitle(f"MixTrix Composer v{APP_VERSION} — Tutorial & Highlight Fitur")
        self.setWindowFlags(Qt.WindowType.FramelessWindowHint | Qt.WindowType.Dialog)
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground, True)
        self.setModal(True)
        self.setMinimumSize(820, 580)
        self.resize(880, 625)
        self._drag_pos: Optional[QPoint] = None
        self._is_fullscreen: bool = False
        self._normal_geom = None
        self._last_rgb_frame: Optional[np.ndarray] = None

        self._active_mode: int = 0
        self._cap: Optional[cv2.VideoCapture] = None
        self._video_fps: float = 25.0
        self._total_frames: int = 1
        self._cur_frame: int = 0
        self._is_playing: bool = False
        self._scrubbing: bool = False
        self._chap_btns: List[QPushButton] = []
        self._chapters: List[Tuple[str, float]] = list(self.MODES[0]["chapters"])

        self._timer = QTimer(self)
        self._timer.timeout.connect(self._next_video_frame)

        # Synchronized studio voiceover & BGM audio output via QtMultimedia
        self._muted: bool = False
        self._pending_seek_ms: Optional[int] = None
        self._audio_out = None
        self._audio_player = None
        if QMediaPlayer is not None and QAudioOutput is not None:
            try:
                self._audio_out = QAudioOutput(self)
                self._audio_out.setVolume(0.95)
                self._audio_player = QMediaPlayer(self)
                self._audio_player.setAudioOutput(self._audio_out)
                self._audio_player.mediaStatusChanged.connect(self._on_audio_media_status)
            except Exception:
                self._audio_out = None
                self._audio_player = None

        self._init_ui()
        self._load_mode(0)

    def mousePressEvent(self, event):
        if not self._is_fullscreen and event.button() == Qt.MouseButton.LeftButton and event.position().y() <= 64:
            self._drag_pos = event.globalPosition().toPoint() - self.frameGeometry().topLeft()
            event.accept()
            return
        super().mousePressEvent(event)

    def mouseDoubleClickEvent(self, event):
        if event.button() == Qt.MouseButton.LeftButton and hasattr(self, "_video_card") and self._video_card.underMouse():
            self._toggle_fullscreen()
            event.accept()
            return
        super().mouseDoubleClickEvent(event)

    def keyPressEvent(self, event):
        key = event.key()
        if key in (Qt.Key.Key_F, Qt.Key.Key_F11):
            self._toggle_fullscreen()
            event.accept()
            return
        if key == Qt.Key.Key_Escape:
            if self._is_fullscreen:
                self._toggle_fullscreen(force_exit=True)
            else:
                self._close_and_save()
            event.accept()
            return
        if key == Qt.Key.Key_Space:
            self._toggle_play_pause()
            event.accept()
            return
        if key == Qt.Key.Key_M and hasattr(self, "btn_mute"):
            self.btn_mute.toggle()
            event.accept()
            return
        super().keyPressEvent(event)

    def resizeEvent(self, event):
        super().resizeEvent(event)
        if self._last_rgb_frame is not None:
            self._blit_rgb_frame(self._last_rgb_frame)

    def mouseMoveEvent(self, event):
        if self._drag_pos is not None and (event.buttons() & Qt.MouseButton.LeftButton):
            self.move(event.globalPosition().toPoint() - self._drag_pos)
            event.accept()
            return
        super().mouseMoveEvent(event)

    def mouseReleaseEvent(self, event):
        self._drag_pos = None
        super().mouseReleaseEvent(event)

    def _init_ui(self):
        outer = QVBoxLayout(self)
        outer.setContentsMargins(10, 10, 10, 10)
        outer.setSpacing(0)
        self._outer_lay = outer

        shell = QFrame(self)
        shell.setObjectName("tutShell")
        shell.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
        self._shell = shell
        shell.setStyleSheet("""
            QFrame#tutShell {
                background-color: #0b101d;
                border: 1px solid #253657;
                border-radius: 16px;
            }
            QFrame#tutShell QLabel {
                background: transparent;
                border: none;
            }
        """)
        shell_lay = QVBoxLayout(shell)
        shell_lay.setContentsMargins(0, 0, 0, 0)
        shell_lay.setSpacing(0)

        # Top Gradient Accent Strip
        accent = QFrame(shell)
        accent.setFixedHeight(2)
        accent.setStyleSheet(
            "background: qlineargradient(x1:0, y1:0, x2:1, y2:0, "
            "stop:0.0 #06b6d4, stop:0.5 #7c3aed, stop:1.0 #e879f9); border: none;"
        )
        shell_lay.addWidget(accent)

        # Top Header Bar
        hdr = QFrame(shell)
        hdr.setFixedHeight(58)
        hdr.setStyleSheet("background: transparent; border-bottom: 1px solid #1a253d;")
        hdr_lay = QHBoxLayout(hdr)
        hdr_lay.setContentsMargins(20, 10, 16, 10)
        hdr_lay.setSpacing(12)

        banner_path = get_resource_path("assets/icons/header_banner.png")
        lbl_logo = QLabel(hdr)
        if os.path.exists(banner_path):
            pix = QPixmap(banner_path)
            if not pix.isNull():
                lbl_logo.setPixmap(pix.scaledToHeight(26, Qt.TransformationMode.SmoothTransformation))
            else:
                lbl_logo.setText("MixTrix Composer")
                lbl_logo.setStyleSheet("color: #38bdf8; font-weight: 800; font-size: 14px;")
        else:
            lbl_logo.setText("MixTrix Composer")
            lbl_logo.setStyleSheet("color: #38bdf8; font-weight: 800; font-size: 14px;")
        hdr_lay.addWidget(lbl_logo)

        lbl_sub = QLabel(f"v{APP_VERSION} Studio Pro  •  Panduan & Fitur", hdr)
        lbl_sub.setStyleSheet("color: #8fa5c8; font-size: 11px; font-weight: 600;")
        hdr_lay.addWidget(lbl_sub)

        hdr_lay.addStretch()

        # Segmented Switch Pill: [ ▶ Video Tutorial | ✦ Highlight Fitur ]
        seg_pill = QFrame(hdr)
        seg_pill.setObjectName("tutSegPill")
        seg_pill.setStyleSheet("""
            QFrame#tutSegPill {
                background-color: #080c17;
                border: 1px solid #223150;
                border-radius: 15px;
            }
        """)
        seg_lay = QHBoxLayout(seg_pill)
        seg_lay.setContentsMargins(3, 3, 3, 3)
        seg_lay.setSpacing(3)

        seg_btn_qss = """
            QPushButton {
                background: transparent; color: #93a7c7;
                border: 1px solid transparent; border-radius: 12px;
                padding: 0px 14px; font-size: 11px; font-weight: 600;
            }
            QPushButton:hover { color: #ffffff; background-color: rgba(255,255,255,0.05); }
            QPushButton:checked {
                background: qlineargradient(x1:0, y1:0, x2:1, y2:0, stop:0 #06b6d4, stop:0.55 #7c3aed, stop:1 #d946ef);
                color: #ffffff; border-color: rgba(165, 243, 252, 0.7); font-weight: 700;
            }
        """
        self.btn_tab_video = QPushButton("▶ Video Tutorial", seg_pill)
        self.btn_tab_video.setCheckable(True)
        self.btn_tab_video.setChecked(True)
        self.btn_tab_video.setFixedHeight(26)
        self.btn_tab_video.setMinimumWidth(130)
        self.btn_tab_video.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btn_tab_video.setStyleSheet(seg_btn_qss)
        self.btn_tab_video.clicked.connect(lambda: self._load_mode(0))
        seg_lay.addWidget(self.btn_tab_video)

        self.btn_tab_features = QPushButton("✦ Highlight Fitur", seg_pill)
        self.btn_tab_features.setCheckable(True)
        self.btn_tab_features.setFixedHeight(26)
        self.btn_tab_features.setMinimumWidth(138)
        self.btn_tab_features.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btn_tab_features.setStyleSheet(seg_btn_qss)
        self.btn_tab_features.clicked.connect(lambda: self._load_mode(1))
        seg_lay.addWidget(self.btn_tab_features)

        hdr_lay.addWidget(seg_pill)

        btn_close = QPushButton("✕", hdr)
        btn_close.setFixedSize(28, 28)
        btn_close.setCursor(Qt.CursorShape.PointingHandCursor)
        btn_close.setStyleSheet("""
            QPushButton {
                background-color: rgba(255,255,255,0.05); color: #93a7c7;
                border: none; border-radius: 14px; font-weight: 700; font-size: 11px; padding: 0px;
            }
            QPushButton:hover { background-color: #e11d48; color: #ffffff; }
        """)
        btn_close.clicked.connect(self._close_and_save)
        hdr_lay.addWidget(btn_close)

        shell_lay.addWidget(hdr)

        # =====================================================================
        # UNIFIED HD VIDEO PLAYER BODY (Switches seamlessly between Tutorial & Features)
        # =====================================================================
        body = QWidget(shell)
        body.setStyleSheet("background: transparent;")
        lay = QVBoxLayout(body)
        lay.setContentsMargins(20, 14, 20, 12)
        lay.setSpacing(10)

        video_card = QFrame(body)
        video_card.setObjectName("tutVideoCard")
        video_card.setMinimumHeight(360)
        video_card.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Expanding)
        self._video_card = video_card
        video_card.setStyleSheet("""
            QFrame#tutVideoCard {
                background-color: #050811;
                border: 1px solid #223150;
                border-radius: 12px;
            }
        """)
        vc_lay = QVBoxLayout(video_card)
        vc_lay.setContentsMargins(4, 4, 4, 4)

        self.lbl_video = QLabel("Memuat video...", video_card)
        self.lbl_video.setMinimumSize(640, 360)
        self.lbl_video.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Ignored)
        self.lbl_video.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.lbl_video.setStyleSheet("color: #6b7fa3; background: #050811; border-radius: 9px;")
        vc_lay.addWidget(self.lbl_video, 1)
        lay.addWidget(video_card, 1)

        # Playback Controls Row
        ctrl_row = QHBoxLayout()
        ctrl_row.setSpacing(10)

        self.btn_play_pause = QPushButton("❚❚  Pause", body)
        self.btn_play_pause.setFixedSize(88, 28)
        self.btn_play_pause.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btn_play_pause.setStyleSheet("""
            QPushButton {
                background-color: #131c30; color: #38bdf8;
                border: 1px solid #26395c; border-radius: 14px;
                font-size: 10.5px; font-weight: 700; padding: 0px 10px;
            }
            QPushButton:hover { border-color: #38bdf8; color: #ffffff; background-color: #1b2844; }
        """)
        self.btn_play_pause.clicked.connect(self._toggle_play_pause)
        ctrl_row.addWidget(self.btn_play_pause)

        self.btn_mute = QPushButton("", body)
        self.btn_mute.setFixedSize(28, 28)
        self.btn_mute.setCheckable(True)
        self.btn_mute.setChecked(False)
        self.btn_mute.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btn_mute.setToolTip("Mute / Unmute Tutorial Audio")
        self.btn_mute.setIcon(make_ui_icon("volume_on", 14, "#38bdf8"))
        self.btn_mute.setIconSize(QSize(14, 14))
        self.btn_mute.setStyleSheet("""
            QPushButton {
                background-color: #131c30; color: #38bdf8;
                border: 1px solid #26395c; border-radius: 14px; padding: 0px;
            }
            QPushButton:hover { border-color: #38bdf8; background-color: #1b2844; }
            QPushButton:checked { border-color: #f43f5e; background-color: rgba(244, 63, 94, 0.16); }
        """)
        self.btn_mute.toggled.connect(self._on_toggle_mute)
        ctrl_row.addWidget(self.btn_mute)

        self.slider_pos = QSlider(Qt.Orientation.Horizontal, body)
        self.slider_pos.setRange(0, 100)
        self.slider_pos.sliderPressed.connect(self._on_scrub_start)
        self.slider_pos.sliderReleased.connect(self._on_scrub_end)
        self.slider_pos.sliderMoved.connect(self._on_scrub_moved)
        ctrl_row.addWidget(self.slider_pos, 1)

        self.lbl_vid_time = QLabel("00:00 / 00:32", body)
        self.lbl_vid_time.setStyleSheet(
            "color: #9bb0cf; font-family: 'JetBrains Mono', Consolas, monospace; font-size: 10.5px; font-weight: 600;"
        )
        ctrl_row.addWidget(self.lbl_vid_time)

        self.btn_fullscreen = QPushButton("", body)
        self.btn_fullscreen.setFixedSize(28, 28)
        self.btn_fullscreen.setCheckable(True)
        self.btn_fullscreen.setChecked(False)
        self.btn_fullscreen.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btn_fullscreen.setToolTip("Fullscreen / Exit Fullscreen (F / F11 / Double-Click Video)")
        self.btn_fullscreen.setIcon(make_ui_icon("fullscreen", 14, "#38bdf8"))
        self.btn_fullscreen.setIconSize(QSize(14, 14))
        self.btn_fullscreen.setStyleSheet("""
            QPushButton {
                background-color: #131c30; color: #38bdf8;
                border: 1px solid #26395c; border-radius: 14px; padding: 0px;
            }
            QPushButton:hover { border-color: #38bdf8; background-color: #1b2844; }
            QPushButton:checked { border-color: #a855f7; background-color: rgba(124, 58, 237, 0.25); }
        """)
        self.btn_fullscreen.clicked.connect(lambda: self._toggle_fullscreen())
        ctrl_row.addWidget(self.btn_fullscreen)
        lay.addLayout(ctrl_row)

        # 4 Dynamic Chapter Pills (Updated automatically when switching Tutorial <-> Features)
        self.chap_row = QHBoxLayout()
        self.chap_row.setSpacing(8)
        self._chap_qss = """
            QPushButton {
                background-color: #111829; color: #93a7c7;
                border: 1px solid #1f2d47; border-radius: 10px;
                padding: 5px 10px; font-size: 10.5px; font-weight: 600;
            }
            QPushButton:hover { border-color: #38bdf8; color: #ffffff; background-color: #18233c; }
            QPushButton:checked {
                background-color: rgba(6, 182, 212, 0.18);
                border: 1px solid #38bdf8; color: #eef6ff; font-weight: 700;
            }
        """
        for i in range(4):
            b = QPushButton("", body)
            b.setCheckable(True)
            b.setCursor(Qt.CursorShape.PointingHandCursor)
            b.setStyleSheet(self._chap_qss)
            b.clicked.connect(lambda _=False, idx=i: self._on_chapter_clicked(idx))
            self.chap_row.addWidget(b, 1)
            self._chap_btns.append(b)
        lay.addLayout(self.chap_row)

        shell_lay.addWidget(body, 1)

        # Footer Bar
        footer = QFrame(shell)
        footer.setFixedHeight(58)
        footer.setStyleSheet(
            "background-color: #090e1a; border-top: 1px solid #1a253d; "
            "border-bottom-left-radius: 15px; border-bottom-right-radius: 15px;"
        )
        fl = QHBoxLayout(footer)
        fl.setContentsMargins(20, 10, 20, 10)
        fl.setSpacing(12)

        self.chk_dont_show = QCheckBox("Jangan tampilkan panduan ini saat startup", footer)
        self.chk_dont_show.setChecked(not should_show_tutorial_on_startup())
        self.chk_dont_show.setCursor(Qt.CursorShape.PointingHandCursor)
        self.chk_dont_show.setStyleSheet("color: #9bb0cf; font-size: 11px; font-weight: 500;")
        fl.addWidget(self.chk_dont_show)

        fl.addStretch()

        self.btn_start = QPushButton("Mulai Berkarya →", footer)
        self.btn_start.setFixedHeight(32)
        self.btn_start.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btn_start.setStyleSheet("""
            QPushButton {
                background: qlineargradient(x1:0, y1:0, x2:1, y2:0, stop:0 #06b6d4, stop:0.5 #7c3aed, stop:1 #d946ef);
                color: #ffffff; border: 1px solid rgba(165, 243, 252, 0.72);
                border-radius: 16px; padding: 0px 22px; font-size: 11.5px; font-weight: 700;
            }
            QPushButton:hover {
                background: qlineargradient(x1:0, y1:0, x2:1, y2:0, stop:0 #22d3ee, stop:0.5 #8b5cf6, stop:1 #e879f9);
                border-color: #ffffff;
            }
        """)
        self.btn_start.clicked.connect(self._close_and_save)
        fl.addWidget(self.btn_start)

        shell_lay.addWidget(footer)
        outer.addWidget(shell)

    def _load_mode(self, mode_idx: int):
        self._active_mode = 1 if mode_idx == 1 else 0
        self.btn_tab_video.setChecked(self._active_mode == 0)
        self.btn_tab_features.setChecked(self._active_mode == 1)

        cfg = self.MODES[self._active_mode]
        self._chapters = list(cfg["chapters"])
        for i, btn in enumerate(self._chap_btns):
            lbl, _ = self._chapters[i]
            btn.setText(lbl)
            btn.setChecked(i == 0)

        self._cleanup_video()
        vpath = get_resource_path(cfg["video"])
        if not os.path.exists(vpath):
            self.lbl_video.setText(f"Video tidak ditemukan: {cfg['video']}")
            return
        self._cap = cv2.VideoCapture(vpath)
        if not self._cap.isOpened():
            self._cap = None
            self.lbl_video.setText("Gagal membuka video.")
            return
        fps = self._cap.get(cv2.CAP_PROP_FPS)
        self._video_fps = fps if fps and fps > 1.0 else 25.0
        total = int(self._cap.get(cv2.CAP_PROP_FRAME_COUNT))
        self._total_frames = max(1, total)
        self.slider_pos.setRange(0, self._total_frames - 1)
        self._cur_frame = 0
        if self._audio_player is not None:
            try:
                self._audio_player.setSource(QUrl.fromLocalFile(os.path.abspath(vpath)))
                self._audio_player.setPosition(0)
            except Exception:
                pass
        self._render_single_frame()
        self._play_video()

    def _on_toggle_mute(self, muted: bool):
        self._muted = bool(muted)
        if hasattr(self, "btn_mute"):
            self.btn_mute.setIcon(make_ui_icon("volume_off" if self._muted else "volume_on", 14, "#fb7185" if self._muted else "#38bdf8"))
        if self._audio_out is not None:
            try:
                self._audio_out.setMuted(self._muted)
            except Exception:
                pass

    def _on_audio_media_status(self, status):
        if QMediaPlayer is None or self._audio_player is None:
            return
        if status in (QMediaPlayer.MediaStatus.LoadedMedia, QMediaPlayer.MediaStatus.BufferedMedia):
            if self._pending_seek_ms is not None:
                pos_ms = max(0, int(self._pending_seek_ms))
                self._pending_seek_ms = None
                try:
                    self._audio_player.setPosition(pos_ms)
                    if self._is_playing and self._audio_player.playbackState() != QMediaPlayer.PlaybackState.PlayingState:
                        self._audio_player.play()
                except Exception:
                    pass
        elif status == QMediaPlayer.MediaStatus.EndOfMedia and self._is_playing:
            self._seek_seconds(0.0)

    def _on_chapter_clicked(self, idx: int):
        if 0 <= idx < len(self._chapters):
            _, sec = self._chapters[idx]
            self._seek_seconds(sec)

    def _play_video(self):
        if self._cap is None:
            return
        self._is_playing = True
        self.btn_play_pause.setText("❚❚  Pause")
        if self._audio_player is not None:
            try:
                ms = int(round((self._cur_frame / max(1.0, self._video_fps)) * 1000.0))
                if abs(int(self._audio_player.position()) - ms) > 160:
                    self._audio_player.setPosition(max(0, ms))
                self._audio_player.play()
            except Exception:
                pass
        self._timer.start(max(15, int(round(1000.0 / self._video_fps))))

    def _pause_video(self):
        self._is_playing = False
        self.btn_play_pause.setText("▶  Play")
        self._timer.stop()
        if self._audio_player is not None:
            try:
                self._audio_player.pause()
            except Exception:
                pass

    def _toggle_play_pause(self):
        if self._is_playing:
            self._pause_video()
        else:
            self._play_video()

    def _seek_seconds(self, sec: float):
        if self._cap is None:
            return
        target_f = max(0, min(self._total_frames - 1, int(round(sec * self._video_fps))))
        self._cap.set(cv2.CAP_PROP_POS_FRAMES, target_f)
        self._cur_frame = target_f
        if self._audio_player is not None:
            try:
                pos_ms = max(0, int(round(sec * 1000.0)))
                self._pending_seek_ms = pos_ms
                self._audio_player.setPosition(pos_ms)
            except Exception:
                pass
        self._render_single_frame()
        if not self._is_playing:
            self._play_video()

    def _on_scrub_start(self):
        self._scrubbing = True
        if self._audio_player is not None:
            try:
                self._audio_player.pause()
            except Exception:
                pass

    def _on_scrub_moved(self, val: int):
        if self._cap is None:
            return
        self._cap.set(cv2.CAP_PROP_POS_FRAMES, val)
        self._cur_frame = val
        if self._audio_player is not None:
            try:
                self._audio_player.setPosition(max(0, int(round((val / max(1.0, self._video_fps)) * 1000.0))))
            except Exception:
                pass
        self._render_single_frame()

    def _on_scrub_end(self):
        self._scrubbing = False
        if self._is_playing and self._audio_player is not None:
            try:
                self._audio_player.setPosition(max(0, int(round((self._cur_frame / max(1.0, self._video_fps)) * 1000.0))))
                self._audio_player.play()
            except Exception:
                pass

    def _toggle_fullscreen(self, force_exit: bool = False):
        want_fs = False if force_exit else (not self._is_fullscreen)
        if want_fs == self._is_fullscreen:
            return
        self._is_fullscreen = want_fs
        if want_fs:
            self._normal_geom = self.geometry()
            self._outer_lay.setContentsMargins(0, 0, 0, 0)
            self._shell.setStyleSheet("""
                QFrame#tutShell {
                    background-color: #0b101d;
                    border: none;
                    border-radius: 0px;
                }
                QFrame#tutShell QLabel {
                    background: transparent;
                    border: none;
                }
            """)
            self.btn_fullscreen.blockSignals(True)
            self.btn_fullscreen.setChecked(True)
            self.btn_fullscreen.setIcon(make_ui_icon("exit_fullscreen", 14, "#e879f9"))
            self.btn_fullscreen.blockSignals(False)
            self.showFullScreen()
            scr = self.screen() or QGuiApplication.primaryScreen()
            if scr is not None:
                self.setGeometry(scr.geometry())
        else:
            self.showNormal()
            self._outer_lay.setContentsMargins(10, 10, 10, 10)
            self._shell.setStyleSheet("""
                QFrame#tutShell {
                    background-color: #0b101d;
                    border: 1px solid #253657;
                    border-radius: 16px;
                }
                QFrame#tutShell QLabel {
                    background: transparent;
                    border: none;
                }
            """)
            if self._normal_geom is not None:
                self.setGeometry(self._normal_geom)
            else:
                self.resize(880, 625)
            self.btn_fullscreen.blockSignals(True)
            self.btn_fullscreen.setChecked(False)
            self.btn_fullscreen.setIcon(make_ui_icon("fullscreen", 14, "#38bdf8"))
            self.btn_fullscreen.blockSignals(False)
        if self._last_rgb_frame is not None:
            QTimer.singleShot(25, lambda: (self._blit_rgb_frame(self._last_rgb_frame) if self._last_rgb_frame is not None else None))

    def _blit_rgb_frame(self, src_rgb: np.ndarray):
        if src_rgb is None:
            return
        rgb = src_rgb
        h, w, _ = rgb.shape
        dpr = max(1.0, float(self.devicePixelRatioF()))
        target_w = max(1, int(round(self.lbl_video.width() * dpr)))
        target_h = max(1, int(round(self.lbl_video.height() * dpr)))
        if w > 0 and h > 0 and (w != target_w or h != target_h):
            sc = min(target_w / float(w), target_h / float(h))
            fit_w = max(1, int(round(w * sc)))
            fit_h = max(1, int(round(h * sc)))
            if fit_w != w or fit_h != h:
                interp = cv2.INTER_AREA if (fit_w < w or fit_h < h) else cv2.INTER_LINEAR
                rgb = np.ascontiguousarray(cv2.resize(rgb, (fit_w, fit_h), interpolation=interp))
        rh, rw, rch = rgb.shape
        qimg = QImage(rgb.data, rw, rh, rch * rw, QImage.Format.Format_RGB888).copy()
        pix = QPixmap.fromImage(qimg)
        pix.setDevicePixelRatio(dpr)
        self.lbl_video.setPixmap(pix)

    def _render_single_frame(self):
        if self._cap is None:
            return
        ret, bgr = self._cap.read()
        if not ret:
            self._cap.set(cv2.CAP_PROP_POS_FRAMES, 0)
            self._cur_frame = 0
            ret, bgr = self._cap.read()
            if not ret:
                return
        rgb = cv2.cvtColor(bgr, cv2.COLOR_BGR2RGB)
        self._last_rgb_frame = rgb
        self._blit_rgb_frame(rgb)

        cur_sec = self._cur_frame / max(1.0, self._video_fps)
        tot_sec = self._total_frames / max(1.0, self._video_fps)
        cm, cs = divmod(max(0, int(cur_sec)), 60)
        tm, ts = divmod(max(0, int(tot_sec)), 60)
        self.lbl_vid_time.setText(f"{cm:02d}:{cs:02d} / {tm:02d}:{ts:02d}")
        if not self._scrubbing:
            self.slider_pos.blockSignals(True)
            self.slider_pos.setValue(min(self._total_frames - 1, self._cur_frame))
            self.slider_pos.blockSignals(False)

        active_chap = 0
        for i, (_, start_s) in enumerate(self._chapters):
            if cur_sec >= start_s - 0.15:
                active_chap = i
        for i, btn in enumerate(self._chap_btns):
            btn.setChecked(i == active_chap)

    def _next_video_frame(self):
        if self._scrubbing or self._cap is None:
            return
        if (
            self._audio_player is not None
            and QMediaPlayer is not None
            and self._audio_player.playbackState() == QMediaPlayer.PlaybackState.PlayingState
            and self._audio_player.duration() > 0
        ):
            audio_sec = float(self._audio_player.position()) / 1000.0
            target_f = max(0, min(self._total_frames - 1, int(round(audio_sec * self._video_fps))))
            cur_pos = int(self._cap.get(cv2.CAP_PROP_POS_FRAMES))
            if target_f < cur_pos - 1:
                return
            if abs(target_f - cur_pos) >= 3:
                self._cap.set(cv2.CAP_PROP_POS_FRAMES, target_f)
                self._cur_frame = target_f
            else:
                self._cur_frame = cur_pos
        else:
            self._cur_frame = int(self._cap.get(cv2.CAP_PROP_POS_FRAMES))
        self._render_single_frame()

    def _close_and_save(self):
        set_dont_show_tutorial(self.chk_dont_show.isChecked())
        self._cleanup_video()
        self.accept()

    def _cleanup_video(self):
        self._timer.stop()
        if self._audio_player is not None:
            try:
                self._audio_player.stop()
                self._audio_player.setSource(QUrl())
            except Exception:
                pass
        if self._cap is not None:
            try:
                self._cap.release()
            except Exception:
                pass
            self._cap = None

    def closeEvent(self, event):
        set_dont_show_tutorial(self.chk_dont_show.isChecked())
        self._cleanup_video()
        super().closeEvent(event)

