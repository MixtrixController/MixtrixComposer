"""
Floating Cyberpunk Loading Splash Screen for MixTrix Composer:
- Floating glassmorphic card with header banner (Header no 1)
- Smooth animated Neon Cyan progress bar
- Dynamic initialization status updates
"""

import os
from PySide6.QtWidgets import QWidget, QVBoxLayout, QLabel, QProgressBar, QFrame, QApplication
from PySide6.QtGui import QPixmap, QColor, QFont
from PySide6.QtCore import Qt, QTimer, Signal
from ..core.path_utils import get_resource_path
from ..core.i18n import tr

class FloatingSplashScreen(QWidget):
    finished = Signal()

    def __init__(self):
        super().__init__()
        self.setWindowFlags(
            Qt.WindowType.FramelessWindowHint | 
            Qt.WindowType.WindowStaysOnTopHint | 
            Qt.WindowType.SplashScreen
        )
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground, True)
        self.setFixedSize(600, 260)

        # Center on screen
        screen = QApplication.primaryScreen().geometry()
        self.move((screen.width() - 600) // 2, (screen.height() - 260) // 2)

        main_layout = QVBoxLayout(self)
        main_layout.setContentsMargins(10, 10, 10, 10)

        # Card Container with MixTrix Neon Midnight Border & Glow
        self.card = QFrame(self)
        self.card.setStyleSheet("""
            QFrame {
                background: qlineargradient(x1:0, y1:0, x2:1, y2:1,
                    stop:0.0 #060b18,
                    stop:0.5 #090d1e,
                    stop:1.0 #130922);
                border: 1.5px solid rgba(139, 92, 246, 0.65);
                border-radius: 14px;
            }
        """)
        card_layout = QVBoxLayout(self.card)
        card_layout.setContentsMargins(28, 22, 28, 22)
        card_layout.setSpacing(14)

        # 1. Header Banner Image (Transparent MIXTRIX PNG)
        self.lbl_banner = QLabel(self.card)
        self.lbl_banner.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.lbl_banner.setStyleSheet("background: transparent; border: none;")

        header_path = get_resource_path("assets/icons/header_banner.png")
        if os.path.exists(header_path):
            pix = QPixmap(header_path)
            self.lbl_banner.setPixmap(pix.scaledToHeight(84, Qt.TransformationMode.SmoothTransformation))
        else:
            self.lbl_banner.setText("MixTrix Composer")
            self.lbl_banner.setStyleSheet("color: #00e5ff; font-size: 20px; font-weight: bold; background: transparent; border: none;")
        card_layout.addWidget(self.lbl_banner)

        card_layout.addStretch()

        # 2. Status Label
        self.lbl_status = QLabel(tr("Memuat MixTrix Engine...", "Loading MixTrix Engine..."), self.card)
        self.lbl_status.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.lbl_status.setStyleSheet("""
            color: #9cb4d6;
            font-size: 11px;
            font-weight: 500;
            background: transparent;
            border: none;
            font-family: 'JetBrains Mono', Consolas, sans-serif;
        """)
        card_layout.addWidget(self.lbl_status)

        # 3. Slim Neon Cyan-Violet-Magenta Progress Bar
        self.progress_bar = QProgressBar(self.card)
        self.progress_bar.setFixedHeight(6)
        self.progress_bar.setTextVisible(False)
        self.progress_bar.setStyleSheet("""
            QProgressBar {
                background-color: #11182c;
                border: none;
                border-radius: 3px;
            }
            QProgressBar::chunk {
                background-color: qlineargradient(x1:0, y1:0, x2:1, y2:0, stop:0 #00e5ff, stop:0.5 #7c4dff, stop:1 #e040fb);
                border-radius: 3px;
            }
        """)
        card_layout.addWidget(self.progress_bar)

        main_layout.addWidget(self.card)

        # Step animation timer
        self.curr_progress = 0
        self.steps = [
            (20, tr("Memuat Engine LED & Modul Sampling...", "Loading LED Engine & Sampling Core...")),
            (45, tr("Menyiapkan Pustaka Materi & Generator...", "Preparing Asset Library & Generators...")),
            (75, tr("Menginisialisasi USB Hardware Scanner...", "Initializing USB Hardware Scanner...")),
            (100, tr("Siap! Membuka MixTrix Composer...", "Ready! Launching MixTrix Composer..."))
        ]
        self.step_idx = 0

        self.anim_timer = QTimer(self)
        self.anim_timer.setInterval(25) # 25ms tick
        self.anim_timer.timeout.connect(self._on_tick)

    def set_progress(self, val: int, text: str = ""):
        self.curr_progress = val
        self.progress_bar.setValue(val)
        if text:
            self.lbl_status.setText(text)

    def start_loading(self):
        self.show()
        self.anim_timer.start()

    def _on_tick(self):
        if self.step_idx < len(self.steps):
            target_prog, target_text = self.steps[self.step_idx]
            if self.curr_progress < target_prog:
                self.curr_progress += 2
                self.progress_bar.setValue(self.curr_progress)
                self.lbl_status.setText(target_text)
            else:
                self.step_idx += 1
        else:
            self.anim_timer.stop()
            self.finished.emit()
            self.close()
