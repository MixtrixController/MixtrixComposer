"""
Top Menu Bar and Actions for MixTrix Composer:
- File, Media, Edit, Track, Tools, Help
- Right side "Devices" and "Upload" buttons
"""

import os
from PySide6.QtWidgets import (
    QMenuBar, QMenu, QWidget, QHBoxLayout, QVBoxLayout, QPushButton, QLabel, 
    QSpacerItem, QSizePolicy, QDialog, QScrollArea, QFrame
)
from PySide6.QtGui import QAction, QKeySequence, QIcon, QPixmap, QFont
from PySide6.QtCore import Signal, Qt, QPoint
from ..core.path_utils import get_resource_path
from ..core.updater import APP_VERSION
from .vector_icons import VectorButton, make_flag_icon, make_ui_icon

class TopMenuBar(QWidget):
    # Signals
    new_project_triggered = Signal()
    open_project_triggered = Signal()
    open_recent_triggered = Signal(str)
    open_autosave_triggered = Signal(str)
    import_triggered = Signal()
    save_project_triggered = Signal()
    save_as_triggered = Signal()
    export_bundle_triggered = Signal()
    export_sim_video_triggered = Signal()
    export_sim_3d_video_triggered = Signal()

    import_media_triggered = Signal()
    add_image_triggered = Signal()
    add_video_triggered = Signal()
    import_audio_triggered = Signal()

    undo_triggered = Signal()
    redo_triggered = Signal()
    copy_triggered = Signal()
    paste_triggered = Signal()
    select_all_triggered = Signal()
    slice_triggered = Signal()
    crop_right_triggered = Signal()
    crop_left_triggered = Signal()

    add_umbrella_track_triggered = Signal()
    add_umbrella_v1_track_triggered = Signal()
    add_costume_track_triggered = Signal()
    add_leviwand_track_triggered = Signal()
    duplicate_track_triggered = Signal()

    devices_clicked = Signal()
    upload_clicked = Signal()
    group_chaser_triggered = Signal()
    tutorial_triggered = Signal()
    check_update_triggered = Signal()
    pack_project_triggered = Signal()
    save_template_triggered = Signal()
    open_template_triggered = Signal()
    text_logo_gen_triggered = Signal()
    rehearsal_mode_triggered = Signal()
    custom_presets_triggered = Signal()
    show_mode_3d_triggered = Signal()
    canvas_mapping_triggered = Signal()
    language_changed = Signal(str)

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setObjectName("topMenuBarWidget")
        self.setFixedHeight(40)
        self.setStyleSheet(
            "QWidget#topMenuBarWidget { "
            "background: qlineargradient(x1:0, y1:0, x2:1, y2:0, stop:0 #060a16, stop:0.5 #090e1d, stop:1 #11091f); "
            "border-bottom: 1px solid qlineargradient(x1:0, y1:0, x2:1, y2:0, stop:0 rgba(0, 229, 255, 0.45), stop:0.5 rgba(124, 77, 255, 0.35), stop:1 rgba(224, 64, 251, 0.45)); "
            "}"
        )

        layout = QHBoxLayout(self)
        layout.setContentsMargins(10, 0, 10, 0)
        layout.setSpacing(10)

        # Brand Header / Logo on far left (Transparent PNG MIXTRIX Header + Studio Subtitle)
        header_path = get_resource_path("assets/icons/header_banner.png")
        if os.path.exists(header_path):
            self.lbl_header = QLabel(self)
            pix = QPixmap(header_path)
            self.lbl_header.setPixmap(pix.scaledToHeight(26, Qt.TransformationMode.SmoothTransformation))
            self.lbl_header.setStyleSheet("background: transparent; border: none; margin-right: 4px;")
            layout.addWidget(self.lbl_header)
        else:
            logo_path = get_resource_path("assets/icons/app_icon.png")
            if os.path.exists(logo_path):
                self.lbl_logo = QLabel(self)
                pix = QPixmap(logo_path)
                self.lbl_logo.setPixmap(pix.scaled(26, 26, Qt.AspectRatioMode.KeepAspectRatio, Qt.TransformationMode.SmoothTransformation))
                layout.addWidget(self.lbl_logo)

        brand_meta = QLabel(
            "<div style='line-height: 112%;'>"
            f"<span style='color:#f0f4fc; font-size:10px; font-weight:700; letter-spacing:0.5px;'>COMPOSER v{APP_VERSION}</span><br>"
            "<span style='color:#6e7f9e; font-size:8.5px;'>Professional LED &amp; POV Sequencer</span>"
            "</div>",
            self
        )
        brand_meta.setStyleSheet("background: transparent; border: none; margin-right: 10px;")
        layout.addWidget(brand_meta)

        # QMenuBar on the left
        self.menu_bar = QMenuBar(self)
        self.menu_bar.setStyleSheet("background: transparent; border: none;")

        # 1. FILE MENU
        self.file_menu = self.menu_bar.addMenu("File")

        self.act_new = QAction("New", self)
        self.act_new.setShortcut(QKeySequence("Ctrl+N"))
        self.act_new.triggered.connect(self.new_project_triggered.emit)
        self.file_menu.addAction(self.act_new)

        self.act_open = QAction("Open...", self)
        self.act_open.setShortcut(QKeySequence("Ctrl+O"))
        self.act_open.triggered.connect(self.open_project_triggered.emit)
        self.file_menu.addAction(self.act_open)

        self.menu_recent = self.file_menu.addMenu("Open Recent")
        self.menu_autosave = self.file_menu.addMenu("Open Autosave")

        self.act_import = QAction("Import...", self)
        self.act_import.setShortcut(QKeySequence("Ctrl+I"))
        self.act_import.triggered.connect(self.import_triggered.emit)
        self.file_menu.addAction(self.act_import)

        self.file_menu.addSeparator()

        self.act_save = QAction("Save", self)
        self.act_save.setShortcut(QKeySequence("Ctrl+S"))
        self.act_save.triggered.connect(self.save_project_triggered.emit)
        self.file_menu.addAction(self.act_save)

        self.act_save_as = QAction("Save As...", self)
        self.act_save_as.setShortcut(QKeySequence("Ctrl+Shift+S"))
        self.act_save_as.triggered.connect(self.save_as_triggered.emit)
        self.file_menu.addAction(self.act_save_as)

        self.menu_export = self.file_menu.addMenu("Export")
        self.act_export_bundle = QAction("Pack Project (Include Semua Media .mtcp)...", self)
        self.act_export_bundle.triggered.connect(self.pack_project_triggered.emit)
        self.menu_export.addAction(self.act_export_bundle)

        self.menu_templates = self.file_menu.addMenu("Project Templates")
        self.act_save_tpl = QAction("Simpan Setup Saat Ini sebagai Template...", self)
        self.act_save_tpl.triggered.connect(self.save_template_triggered.emit)
        self.menu_templates.addAction(self.act_save_tpl)
        self.act_open_tpl = QAction("Buka dari Template...", self)
        self.act_open_tpl.triggered.connect(self.open_template_triggered.emit)
        self.menu_templates.addAction(self.act_open_tpl)

        self.act_export_sim_mp4 = QAction("Export Video Simulasi 2D (.mp4 + Audio)...", self)
        self.act_export_sim_mp4.triggered.connect(self.export_sim_video_triggered.emit)
        self.menu_export.addAction(self.act_export_sim_mp4)

        self.act_export_sim_3d_mp4 = QAction("Export Video Simulasi 3D (.mp4 + Audio)...", self)
        self.act_export_sim_3d_mp4.triggered.connect(self.export_sim_3d_video_triggered.emit)
        self.menu_export.addAction(self.act_export_sim_3d_mp4)

        # 2. MEDIA MENU
        self.media_menu = self.menu_bar.addMenu("Media")
        self.act_add_image = QAction("Add Image...", self)
        self.act_add_image.triggered.connect(self.add_image_triggered.emit)
        self.media_menu.addAction(self.act_add_image)

        self.act_add_video = QAction("Add Video...", self)
        self.act_add_video.triggered.connect(self.add_video_triggered.emit)
        self.media_menu.addAction(self.act_add_video)

        self.act_media_img = QAction("Import Media Library...", self)
        self.act_media_img.triggered.connect(self.import_media_triggered.emit)
        self.media_menu.addAction(self.act_media_img)

        self.media_menu.addSeparator()

        self.act_media_audio = QAction("Import Audio (WAV/MP3)...", self)
        self.act_media_audio.triggered.connect(self.import_audio_triggered.emit)
        self.media_menu.addAction(self.act_media_audio)

        # 3. EDIT MENU
        self.edit_menu = self.menu_bar.addMenu("Edit")
        self.act_undo = QAction("Undo", self)
        self.act_undo.setShortcut(QKeySequence("Ctrl+Z"))
        self.act_undo.triggered.connect(self.undo_triggered.emit)
        self.edit_menu.addAction(self.act_undo)

        self.act_redo = QAction("Redo", self)
        self.act_redo.setShortcut(QKeySequence("Ctrl+Shift+Z"))
        self.act_redo.triggered.connect(self.redo_triggered.emit)
        self.edit_menu.addAction(self.act_redo)

        self.edit_menu.addSeparator()

        self.act_copy = QAction("Copy", self)
        self.act_copy.setShortcut(QKeySequence("Ctrl+C"))
        self.act_copy.triggered.connect(self.copy_triggered.emit)
        self.edit_menu.addAction(self.act_copy)

        self.act_paste = QAction("Paste", self)
        self.act_paste.setShortcut(QKeySequence("Ctrl+V"))
        self.act_paste.triggered.connect(self.paste_triggered.emit)
        self.edit_menu.addAction(self.act_paste)

        self.act_select_all = QAction("Select All", self)
        self.act_select_all.setShortcut(QKeySequence("Ctrl+A"))
        self.act_select_all.triggered.connect(self.select_all_triggered.emit)
        self.edit_menu.addAction(self.act_select_all)

        self.edit_menu.addSeparator()

        self.act_slice = QAction("Slice / Split Material (S)", self)
        self.act_slice.setShortcut(QKeySequence("S"))
        self.act_slice.triggered.connect(self.slice_triggered.emit)
        self.edit_menu.addAction(self.act_slice)

        self.act_crop_right = QAction("Crop Right (W)", self)
        self.act_crop_right.setShortcut(QKeySequence("W"))
        self.act_crop_right.triggered.connect(self.crop_right_triggered.emit)
        self.edit_menu.addAction(self.act_crop_right)

        self.act_crop_left = QAction("Crop Left (Q)", self)
        self.act_crop_left.setShortcut(QKeySequence("Q"))
        self.act_crop_left.triggered.connect(self.crop_left_triggered.emit)
        self.edit_menu.addAction(self.act_crop_left)

        # 4. DEVICE MENU (Requirement: Track -> Device — Payung V1 aktif, Payung Default & Leviwand disembunyikan)
        self.track_menu = self.menu_bar.addMenu("Device")
        self.act_add_umbrella = QAction("Add Payung Device", self)
        self.act_add_umbrella.triggered.connect(self.add_umbrella_v1_track_triggered.emit)
        self.act_add_umbrella.setVisible(False)
        self.track_menu.addAction(self.act_add_umbrella)

        self.act_add_umbrella_v1 = QAction("Add Payung V1 Device", self)
        self.act_add_umbrella_v1.triggered.connect(self.add_umbrella_v1_track_triggered.emit)
        self.track_menu.addAction(self.act_add_umbrella_v1)

        self.act_add_costume = QAction("Add Kostum LED Device", self)
        self.act_add_costume.triggered.connect(self.add_costume_track_triggered.emit)
        self.track_menu.addAction(self.act_add_costume)

        self.act_add_wand = QAction("Add Leviwand Device", self)
        self.act_add_wand.triggered.connect(self.add_leviwand_track_triggered.emit)
        self.act_add_wand.setVisible(False)
        self.track_menu.addAction(self.act_add_wand)

        self.act_dup_device = QAction("Duplicate Active Device", self)
        self.act_dup_device.setShortcut(QKeySequence("Ctrl+D"))
        self.act_dup_device.triggered.connect(self.duplicate_track_triggered.emit)
        self.act_duplicate_track = self.act_dup_device
        self.act_duplicate_device = self.act_dup_device
        self.track_menu.addAction(self.act_dup_device)

        # 5. TOOLS MENU
        self.tools_menu = self.menu_bar.addMenu("Tools")
        self.act_text_logo_gen = QAction(make_ui_icon("sparkle", 15, "#38bdf8"), "Generator Teks / Countdown / Logo...", self)
        self.act_text_logo_gen.triggered.connect(self.text_logo_gen_triggered.emit)
        self.tools_menu.addAction(self.act_text_logo_gen)

        self.act_rehearsal_mode = QAction(make_ui_icon("teleprompter", 16, "#38bdf8"), "Stage Teleprompter — Monitor Latihan (F10)", self)
        self.act_rehearsal_mode.setShortcut(QKeySequence("F10"))
        self.act_rehearsal_mode.triggered.connect(self.rehearsal_mode_triggered.emit)
        self.tools_menu.addAction(self.act_rehearsal_mode)

        self.act_custom_presets = QAction(make_ui_icon("sparkle", 15, "#fde047"), "Preset Combo Saya...", self)
        self.act_custom_presets.triggered.connect(self.custom_presets_triggered.emit)
        self.tools_menu.addAction(self.act_custom_presets)

        self.act_show_mode = QAction("Show Mode — Fullscreen 3D (F11)", self)
        self.act_show_mode.setShortcut(QKeySequence("F11"))
        self.act_show_mode.triggered.connect(self.show_mode_3d_triggered.emit)
        self.tools_menu.addAction(self.act_show_mode)

        # Owner-Exclusive Menu Item (completely hidden in client builds until unlocked!)
        from ..core.pro_license import is_owner_pro_enabled
        self.act_canvas_mapping = QAction(make_ui_icon("canvas", 15), "Master Canvas Split View [Owner Pro]...", self)
        self.act_canvas_mapping.triggered.connect(self.canvas_mapping_triggered.emit)
        self.act_canvas_mapping.setVisible(False)
        self.tools_menu.addAction(self.act_canvas_mapping)

        self.tools_menu.addSeparator()

        self.act_group_chaser = QAction("Group Chaser / Wave Effect...", self)
        self.act_group_chaser.triggered.connect(self.group_chaser_triggered.emit)
        self.tools_menu.addAction(self.act_group_chaser)

        self.tools_menu.addSeparator()

        self.act_tools_upload = QAction("Render ke Bank Controller (U)...", self)
        self.act_tools_upload.setShortcut(QKeySequence("U"))
        self.act_tools_upload.triggered.connect(self.upload_clicked.emit)
        self.tools_menu.addAction(self.act_tools_upload)

        self.tools_menu.addSeparator()

        self.act_tools_assoc = QAction("Asosiasikan File .mtcp ke Windows", self)
        self.act_tools_assoc.triggered.connect(self._register_file_assoc)
        self.tools_menu.addAction(self.act_tools_assoc)

        # 6. HELP MENU
        self.help_menu = self.menu_bar.addMenu("Help")
        self.act_help_tutorial = QAction("Tutorial & Panduan Cepat...", self)
        self.act_help_tutorial.triggered.connect(self.tutorial_triggered.emit)
        self.help_menu.addAction(self.act_help_tutorial)

        self.act_help_features = QAction("Fitur MixTrix Composer", self)
        self.act_help_features.triggered.connect(self._show_features_dialog)
        self.help_menu.addAction(self.act_help_features)

        self.act_help_shortcuts = QAction("Keyboard Shortcuts (F1)", self)
        self.act_help_shortcuts.setShortcut(QKeySequence("F1"))
        self.act_help_shortcuts.triggered.connect(self._show_shortcuts_dialog)
        self.help_menu.addAction(self.act_help_shortcuts)

        self.act_help_changelog = QAction("Changelog & Riwayat Versi", self)
        self.act_help_changelog.triggered.connect(self._show_changelog_dialog)
        self.help_menu.addAction(self.act_help_changelog)

        self.act_help_update = QAction(make_ui_icon("refresh", 15, "#38bdf8"), "Cek Update Otomatis...", self)
        self.act_help_update.triggered.connect(self.check_update_triggered.emit)
        self.help_menu.addAction(self.act_help_update)

        from ..core.i18n import get_language
        cur_lang = get_language()
        self.menu_lang = self.help_menu.addMenu("Bahasa / Language")
        self.menu_lang.setIcon(make_ui_icon("globe", 16, "#38bdf8"))
        self.act_lang_id = QAction(make_flag_icon("id", 20, 14), "Bahasa Indonesia", self)
        self.act_lang_id.setCheckable(True)
        self.act_lang_id.setChecked(cur_lang != "en")
        self.act_lang_id.triggered.connect(lambda: self.language_changed.emit("id"))
        self.menu_lang.addAction(self.act_lang_id)

        self.act_lang_en = QAction(make_flag_icon("en", 20, 14), "English", self)
        self.act_lang_en.setCheckable(True)
        self.act_lang_en.setChecked(cur_lang == "en")
        self.act_lang_en.triggered.connect(lambda: self.language_changed.emit("en"))
        self.menu_lang.addAction(self.act_lang_en)

        self.help_menu.addSeparator()

        self.act_help_about = QAction("About MixTrix Composer", self)
        self.act_help_about.triggered.connect(self._show_about_dialog)
        self.help_menu.addAction(self.act_help_about)

        layout.addWidget(self.menu_bar)

        # Spacer in the middle
        layout.addSpacerItem(QSpacerItem(40, 20, QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Minimum))

        # Right Side Action Buttons: Studio Pro Devices Pill (live USB status dot) + Render Gradient Pill
        self.btn_devices = QPushButton("○ Devices", self)
        self.btn_devices.setObjectName("topActionBtn")
        self.btn_devices.setFixedHeight(28)
        self.btn_devices.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btn_devices.setStyleSheet("""
            QPushButton#topActionBtn {
                background-color: #111828; color: #cbd7ec;
                border: 1px solid #263552; border-radius: 14px;
                padding: 0px 15px; font-size: 11px; font-weight: 600;
            }
            QPushButton#topActionBtn:hover { border-color: #38bdf8; color: #ffffff; background-color: #18233a; }
        """)
        self.btn_devices.clicked.connect(self.devices_clicked.emit)
        layout.addWidget(self.btn_devices)

        self.btn_upload = QPushButton("▶ Render", self)
        self.btn_upload.setObjectName("topUploadBtn")
        self.btn_upload.setFixedHeight(28)
        self.btn_upload.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btn_upload.setStyleSheet("""
            QPushButton#topUploadBtn {
                background: qlineargradient(x1:0, y1:0, x2:1, y2:0, stop:0 #06b6d4, stop:0.5 #7c3aed, stop:1 #d946ef);
                color: #ffffff; border: 1px solid rgba(165, 243, 252, 0.7); border-radius: 14px;
                padding: 0px 18px; font-size: 11px; font-weight: 700;
            }
            QPushButton#topUploadBtn:hover {
                background: qlineargradient(x1:0, y1:0, x2:1, y2:0, stop:0 #22d3ee, stop:0.5 #8b5cf6, stop:1 #e879f9);
                border-color: #ffffff;
            }
        """)
        self.btn_upload.clicked.connect(self.upload_clicked.emit)
        layout.addWidget(self.btn_upload)

    def set_usb_connected(self, connected: bool):
        if connected:
            self.btn_devices.setText("● Devices")
            self.btn_devices.setStyleSheet("""
                QPushButton#topActionBtn {
                    background-color: #0c1f1a; color: #00e676;
                    border: 1px solid #165943; border-radius: 14px;
                    padding: 0px 15px; font-size: 11px; font-weight: 700;
                }
                QPushButton#topActionBtn:hover { border-color: #00e676; color: #ffffff; background-color: #122e26; }
            """)
        else:
            self.btn_devices.setText("○ Devices")
            self.btn_devices.setStyleSheet("""
                QPushButton#topActionBtn {
                    background-color: #111828; color: #cbd7ec;
                    border: 1px solid #263552; border-radius: 14px;
                    padding: 0px 15px; font-size: 11px; font-weight: 600;
                }
                QPushButton#topActionBtn:hover { border-color: #38bdf8; color: #ffffff; background-color: #18233a; }
            """)

    def update_recent_menu(self, recent_files: list):
        self.menu_recent.clear()
        if not recent_files:
            empty_act = QAction("(No recent files)", self)
            empty_act.setEnabled(False)
            self.menu_recent.addAction(empty_act)
            return

        for p in recent_files:
            act = QAction(p, self)
            act.triggered.connect(lambda checked=False, path=p: self.open_recent_triggered.emit(path))
            self.menu_recent.addAction(act)

    def update_autosave_menu(self, autosaves: list):
        self.menu_autosave.clear()
        if not autosaves:
            empty_act = QAction("(No autosaves found)", self)
            empty_act.setEnabled(False)
            self.menu_autosave.addAction(empty_act)
            return

        for item in autosaves:
            label = f"{item['filename']} ({item['time']})"
            act = QAction(label, self)
            path = item["path"]
            act.triggered.connect(lambda checked=False, p=path: self.open_autosave_triggered.emit(p))
            self.menu_autosave.addAction(act)

    def _show_features_dialog(self):
        parent_win = self.window()

        class _FeaturesModalDialog(QDialog):
            def __init__(self, parent=None):
                super().__init__(parent)
                self.setWindowTitle("Fitur-Fitur MixTrix Composer")
                self.setWindowFlags(Qt.WindowType.Dialog | Qt.WindowType.FramelessWindowHint)
                self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground, True)
                self.setStyleSheet("QDialog { background-color: rgba(5, 7, 11, 0.75); }")
                self._drag_pos = None

                if parent:
                    self.resize(parent.size())
                else:
                    self.setFixedSize(760, 580)

                outer = QVBoxLayout(self)
                outer.setContentsMargins(0, 0, 0, 0)
                outer.setAlignment(Qt.AlignmentFlag.AlignCenter)

                self.card = QFrame(self)
                self.card.setObjectName("featuresCard")
                self.card.setFixedSize(720, 540)
                self.card.setStyleSheet("""
                    QFrame#featuresCard {
                        background-color: #0c1017;
                        border: 1.5px solid #223048;
                        border-radius: 12px;
                    }
                    QFrame#featuresCard QLabel {
                        background: transparent;
                        border: none;
                        padding: 0px;
                    }
                """)
                outer.addWidget(self.card)

                card_layout = QVBoxLayout(self.card)
                card_layout.setContentsMargins(18, 16, 18, 16)
                card_layout.setSpacing(12)

                # 1. Header Bar matching DevicesDialog
                header_bar = QHBoxLayout()
                header_bar.setContentsMargins(4, 0, 4, 0)
                header_path = get_resource_path("assets/icons/header_banner.png")
                if os.path.exists(header_path):
                    lbl_banner = QLabel(self.card)
                    lbl_banner.setPixmap(QPixmap(header_path).scaledToHeight(26, Qt.TransformationMode.SmoothTransformation))
                    lbl_banner.setStyleSheet("background: transparent; border: none; margin-right: 6px;")
                    lbl_banner.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents, True)
                    header_bar.addWidget(lbl_banner)
                else:
                    lbl_title = QLabel("MixTrix Composer", self.card)
                    lbl_title.setStyleSheet("color: #ffffff; font-weight: bold; font-size: 15px;")
                    lbl_title.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents, True)
                    header_bar.addWidget(lbl_title)

                lbl_sub = QLabel(f"— Fitur & Ekosistem MixTrix Composer v{APP_VERSION} Studio Pro", self.card)
                lbl_sub.setStyleSheet("color: #8899aa; font-size: 11px; margin-left: 6px;")
                lbl_sub.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents, True)
                header_bar.addWidget(lbl_sub)
                header_bar.addStretch()

                btn_close = VectorButton("close_x", self.card, size=30, tooltip="Tutup Dialog (Esc)")
                btn_close.clicked.connect(self.reject)
                header_bar.addWidget(btn_close)
                card_layout.addLayout(header_bar)

                # 2. Scroll Area Container matching DevicesDialog
                scroll = QScrollArea(self.card)
                scroll.setWidgetResizable(True)
                scroll.setStyleSheet("""
                    QScrollArea {
                        background-color: #090c12;
                        border: 1px solid #1a2232;
                        border-radius: 8px;
                    }
                """)
                container = QWidget()
                container.setStyleSheet("background: transparent;")
                c_layout = QVBoxLayout(container)
                c_layout.setContentsMargins(12, 12, 12, 12)
                c_layout.setSpacing(10)
                c_layout.setAlignment(Qt.AlignmentFlag.AlignTop)

                sections = [
                    (
                        "STUDIO PRO & 3D", "#38bdf8",
                        "1. Studio Pro UI v3.5, Auto-Update App & Firmware (.mtfw)",
                        [
                            ("Arsitektur Studio Pro 3-Kolom + Full-Width Timeline:", "Asset Library (Kiri), 3D/2D Preview Stage dengan floating glass HUD (Tengah), Inspector (Kanan Atas), dan Timeline lebar penuh (Bawah)."),
                            ("Advance 3D Stage & 2D Stage 1:1 (18 Preset Formasi):", "Visualisasi 1.352 titik LED lengkung dengan glow tepi kanopi, drag langsung X/Z &amp; Shift+Drag Depth (Y), Mirror Edit, Lock Cam, dan Tilt Up/Front per keyframe."),
                            ("Auto-Keyframe Blocking & Auto-Deselect Playhead:", "Geser payung saat playhead di ruang kosong otomatis membuat Custom Blocking baru; playhead yang melewati kotak keyframe otomatis melepas seleksi."),
                            ("Export Video Simulasi 3D Full HD 1080p (.mp4 + Audio):", "Render video presentasi 3D 1920×1080 bersih dengan opsi resolusi, label payung, dan watermark/timecode."),
                        ],
                    ),
                    (
                        "HARDWARE ENGINE", "#00e5ff",
                        "2. MixTrix Controller Hardware & Direct USB Engine",
                        [
                            ("Dukungan Perangkat LED Dual-Mode:", "Payung 1.352 LED (33 baris dome) &amp; Leviwand 58 LED (Orbit &amp; Spinning 360°)."),
                            ("USB High-Speed Direct Upload & Live Mirror:", "Render langsung ke Memory controller via USB serta streaming Live Mirror real-time tanpa render."),
                            ("Sistem Bank 1 - Bank 4 & Live Play Bank:", "Manajemen bank materi terintegrasi beserta sinkronisasi playhead live ke hardware."),
                            ("Auto-Discovery Scanner & Telemetri Realtime:", "Mendeteksi port serial, kapasitas Memory, baterai realtime, dan suhu chip controller di footer."),
                        ],
                    ),
                    (
                        "TIMELINE & SYNC", "#d500f9",
                        "3. Multi-Device Timeline, Marquee Select & Sync Marking",
                        [
                            ("Multi-Device Group Chaser & Marquee Rubberband:", "Efek gelombang tunda otomatis lintas device, seleksi banyak klip/blocking dengan drag kotak, serta multi-clip resize &amp; Split/Crop."),
                            ("Compact Track (V) & Touchpad 2-Jari Halus:", "Toggle tinggi track 34px/62px, Audio Track collapsible, badge nomor device warna-warni, dan scroll touchpad Windows presisi."),
                            ("Sync Marking Studio & Smart Beat Auto-Marker:", "Deteksi ketukan musik otomatis + susun/potong klip pintar tepat mengikuti titik marking."),
                            ("Magnetic Snapping 2-Arah & Undo/Redo Lengkap:", "Snap magnetik presisi untuk klip, blocking, playhead, marking, serta pink range gabungan (Start — End)."),
                        ],
                    ),
                    (
                        "VISUAL STUDIO", "#ff9100",
                        "4. Inspector Pro, Slider Saturasi, FX & Onboarding Video",
                        [
                            ("Inspector Pro + Slider Saturasi Real-Time (0%–200%):", "Atur Brightness, Saturasi (Hitam-Putih hingga Sangat Pekat), Gamma, Hue Shift, Speed, Strobe, Audio Reactive, dan Quick Color Palette."),
                            ("Teks 14 Font + Marquee PNG/GIF dengan Jeda Blackout:", "Animasi kontinu geser kiri/kanan/atas/bawah dilengkapi jeda blackout alami antar looping, plus Shift X/Y &amp; Scale X/Y independen."),
                            ("Video Tutorial & Highlight Fitur Terintegrasi:", "Jendela panduan cepat dengan 2 video HD bawaan di awal buka aplikasi &amp; menu Help."),
                            ("Real-Life True-Color 1:1 Simulator & MP4 Companion:", "Simulasi warna akurat 1:1 antara 2D, 3D, dan fisik LED plus pemutar video MP4 referensi."),
                        ],
                    ),
                    (
                        "HARDWARE & WORKFLOW", "#e040fb",
                        "5. Batch Render, Keamanan Proyek & Studio Pro Setup",
                        [
                            ("Batch Render Semua Device & Manajemen Hardware:", "Render seluruh device aktif sekaligus ke folder/Memory, pantau Baterai/Suhu/Versi Firmware, ubah Nama/SSID, Set Sync Channel, dan Upgrade Firmware (.mtfw) via USB."),
                            ("Timeline Track Solo (S), Lock (🔒) & Shortcuts (F1):", "Fokus preview 1 device dengan Solo, kunci track agar aman dari geser/hapus tak sengaja, dan daftar pintasan keyboard F1."),
                            ("Format Proyek (.mtcp) & Auto-Save Recovery:", "Format proyek terpadu .mtcp (kompatibel .tcp) dengan pemulihan otomatis saat startup jika terjadi crash/mati lampu."),
                        ],
                    ),
                ]

                for tag, accent, title, bullets in sections:
                    item_card = QFrame(container)
                    item_card.setObjectName("featureItemCard")
                    item_card.setStyleSheet(f"""
                        QFrame#featureItemCard {{
                            background-color: #101725;
                            border: 1px solid #1e2d45;
                            border-left: 3px solid {accent};
                            border-radius: 8px;
                        }}
                        QFrame#featureItemCard QLabel {{
                            background: transparent;
                            border: none;
                            padding: 0px;
                        }}
                    """)
                    ic_lay = QVBoxLayout(item_card)
                    ic_lay.setContentsMargins(14, 11, 14, 11)
                    ic_lay.setSpacing(6)

                    top_r = QHBoxLayout()
                    top_r.setSpacing(8)
                    lbl_t = QLabel(title, item_card)
                    lbl_t.setStyleSheet(f"color: {accent}; font-size: 13px; font-weight: bold;")
                    top_r.addWidget(lbl_t)
                    top_r.addStretch()
                    lbl_tag = QLabel(tag, item_card)
                    lbl_tag.setStyleSheet(
                        f"background-color: #162235; color: {accent}; border: 1px solid #263954; "
                        "border-radius: 4px; font-size: 9px; font-weight: bold; padding: 2px 7px;"
                    )
                    top_r.addWidget(lbl_tag)
                    ic_lay.addLayout(top_r)

                    li_html = "".join(
                        f"<div style='margin-bottom: 3px;'><span style='color:{accent};'>•</span> "
                        f"<b style='color:#e8f0fa;'>{head}</b> <span style='color:#9db2cc;'>{desc}</span></div>"
                        for head, desc in bullets
                    )
                    lbl_body = QLabel(f"<div style='font-size: 11px; line-height: 148%;'>{li_html}</div>", item_card)
                    lbl_body.setTextFormat(Qt.TextFormat.RichText)
                    lbl_body.setWordWrap(True)
                    ic_lay.addWidget(lbl_body)
                    c_layout.addWidget(item_card)

                scroll.setWidget(container)
                card_layout.addWidget(scroll, 1)

                # 3. Bottom Bar matching DevicesDialog
                bottom_bar = QHBoxLayout()
                bottom_bar.setContentsMargins(4, 2, 4, 2)
                lbl_ver = QLabel(f"MixTrix Composer v{APP_VERSION} Studio Pro — Professional LED & POV Sequencer", self.card)
                lbl_ver.setStyleSheet("color: #7b8ea6; font-size: 11px;")
                bottom_bar.addWidget(lbl_ver)
                bottom_bar.addStretch()

                btn_ok = QPushButton("Tutup", self.card)
                btn_ok.setObjectName("btnCloseFeatures")
                btn_ok.setCursor(Qt.CursorShape.PointingHandCursor)
                btn_ok.setStyleSheet("""
                    QPushButton {
                        background-color: #1a2333;
                        color: #c0d0e8;
                        border: 1px solid #283650;
                        border-radius: 6px;
                        padding: 6px 20px;
                        font-size: 11px;
                        font-weight: 600;
                    }
                    QPushButton:hover {
                        background-color: #00e5ff;
                        border-color: #00e5ff;
                        color: #090b10;
                    }
                """)
                btn_ok.clicked.connect(self.accept)
                bottom_bar.addWidget(btn_ok)
                card_layout.addLayout(bottom_bar)

            def showEvent(self, event):
                super().showEvent(event)
                if self.parent():
                    self.setGeometry(self.parent().rect())

            def mousePressEvent(self, event):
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

        dlg = _FeaturesModalDialog(parent_win)
        dlg.exec()

    def _show_changelog_dialog(self):
        parent_win = self.window()

        class _ChangelogModalDialog(QDialog):
            def __init__(self, parent=None):
                super().__init__(parent)
                self.setWindowTitle(f"Changelog — MixTrix Composer v{APP_VERSION}")
                self.setWindowFlags(Qt.WindowType.Dialog | Qt.WindowType.FramelessWindowHint)
                self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground, True)
                self.setStyleSheet("QDialog { background-color: rgba(5, 7, 11, 0.75); }")
                self._drag_pos = None

                if parent:
                    self.resize(parent.size())
                else:
                    self.setFixedSize(760, 580)

                outer = QVBoxLayout(self)
                outer.setContentsMargins(0, 0, 0, 0)
                outer.setAlignment(Qt.AlignmentFlag.AlignCenter)

                self.card = QFrame(self)
                self.card.setObjectName("changelogCard")
                self.card.setFixedSize(720, 540)
                self.card.setStyleSheet("""
                    QFrame#changelogCard {
                        background-color: #0c1017;
                        border: 1.5px solid #223048;
                        border-radius: 12px;
                    }
                    QFrame#changelogCard QLabel {
                        background: transparent;
                        border: none;
                        padding: 0px;
                    }
                """)
                outer.addWidget(self.card)

                card_layout = QVBoxLayout(self.card)
                card_layout.setContentsMargins(18, 16, 18, 16)
                card_layout.setSpacing(12)

                # 1. Header Bar matching Features & Devices Dialogs
                header_bar = QHBoxLayout()
                header_bar.setContentsMargins(4, 0, 4, 0)
                header_path = get_resource_path("assets/icons/header_banner.png")
                if os.path.exists(header_path):
                    lbl_banner = QLabel(self.card)
                    lbl_banner.setPixmap(QPixmap(header_path).scaledToHeight(26, Qt.TransformationMode.SmoothTransformation))
                    lbl_banner.setStyleSheet("background: transparent; border: none; margin-right: 6px;")
                    lbl_banner.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents, True)
                    header_bar.addWidget(lbl_banner)
                else:
                    lbl_title = QLabel("MixTrix Composer", self.card)
                    lbl_title.setStyleSheet("color: #ffffff; font-weight: bold; font-size: 15px;")
                    lbl_title.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents, True)
                    header_bar.addWidget(lbl_title)

                lbl_sub = QLabel(f"— Changelog & Riwayat Pembaruan (v1.0 → v{APP_VERSION})", self.card)
                lbl_sub.setStyleSheet("color: #8899aa; font-size: 11px; margin-left: 6px;")
                lbl_sub.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents, True)
                header_bar.addWidget(lbl_sub)
                header_bar.addStretch()

                btn_close = VectorButton("close_x", self.card, size=30, tooltip="Tutup Dialog (Esc)")
                btn_close.clicked.connect(self.reject)
                header_bar.addWidget(btn_close)
                card_layout.addLayout(header_bar)

                # 2. Scroll Area Container matching Features & Devices Dialogs
                scroll = QScrollArea(self.card)
                scroll.setWidgetResizable(True)
                scroll.setStyleSheet("""
                    QScrollArea {
                        background-color: #090c12;
                        border: 1px solid #1a2232;
                        border-radius: 8px;
                    }
                """)
                container = QWidget()
                container.setStyleSheet("background: transparent;")
                c_layout = QVBoxLayout(container)
                c_layout.setContentsMargins(12, 12, 12, 12)
                c_layout.setSpacing(10)
                c_layout.setAlignment(Qt.AlignmentFlag.AlignTop)

                releases = [
                    (
                        "LATEST", "#00e5ff",
                        "v3.7.2 — Registrasi MixTrix Remote, Fix Notif Upgrade FW 100%, Filter Port Terdaftar, Last-Folder Explorer & Payung V1-Only",
                        [
                            ("Perbaikan Selesai Upgrade Firmware 100% di Tab Device:", "Memperbaiki sinyal penyelesaian upgrade firmware agar notifikasi berhasil langsung muncul saat progres mencapai 100%, kontrol otomatis terbuka kembali, dan daftar device langsung rescan otomatis tanpa perlu tutup-buka tab."),
                            ("Registrasi MixTrix Remote & Branding Koneksi MixTrix:", "MixTrix Remote kini resmi terdaftar di tab Device untuk manajemen Sync Channel & Upgrade Firmware (Online maupun Manual .mtfw) dengan nama permanen, deteksi baud otomatis, serta label koneksi penuh MixTrix; dikecualikan otomatis dari daftar Render."),
                            ("Filter Port Terdaftar di Tab Device:", "Menu Device kini hanya menampilkan perangkat MixTrix resmi yang lolos handshake sehingga port COM OS lain tidak lagi ikut terbaca."),
                            ("Default Single Controller di Menu Render & Fokus Payung V1:", "Dialog Render selalu terbuka di mode Single Controller meskipun banyak perangkat terhubung, dan opsi Payung Default telah dihapus dari menu pembuatan device sehingga seluruh Payung langsung menggunakan standar Payung V1 (1.108 LED)."),
                            ("Simpan Folder Terakhir di Semua File Explorer:", "Pemilihan file Manual .mtfw, import materi eksternal, audio, video, project, dan export kini otomatis mengingat folder terakhir per kategori dan tidak pernah kembali ke folder instalasi aplikasi."),
                        ]
                    ),
                    (
                        "PREVIOUS", "#a855f7",
                        "v3.7.1 — Geometri Baru Payung V1 (1.108 LED / 25 Baris) & Pasangan Firmware v0.2.8 (Deep Sleep + Wakeup 1s)",
                        [
                            ("Pembaruan Geometri Payung V1 (13 Baris/Jalur • 1.108 LED Fisik):", "Penyesuaian mapping Payung V1 menjadi 13 baris per jalur (530 LED aktif + 24 LED mati belokan 2-LED = 554 LED/jalur; total 1.108 LED fisik / 1.060 aktif / 3.324 byte per frame / 25 baris visual) di Simulator 2D/3D, Master Canvas, Kalibrasi, dan Render/Upload."),
                            ("Pasangan Firmware v0.2.8 (Deep Sleep 3s & Wakeup Instan 1s):", "Perbaikan tahan tombol 3 detik agar selalu bisa masuk OFF STANDBY (Deep Sleep) dari kondisi Standby mana pun tanpa terhalang Lock 1 detik, tetap Auto-Wake saat dicolok ke MixTrix Composer, serta percepatan Wakeup menjadi instan 1 detik tanpa reboot."),
                        ]
                    ),
                    (
                        "PREVIOUS", "#a855f7",
                        "v3.7.0 — Canvas Pro (Crossfade, Zoom/Pan, Rubber-Band & Ctrl+Z), Tutorial Fullscreen+Audio, Bento & Drag-Reorder Timeline",
                        [
                            ("Perbaikan Penuh Crossfade, Fade In & Fade Out di Master Canvas:", "Kartu transisi (Crossfade, Fade In, Fade Out) yang di-drop ke Master Canvas kini melakukan spatial blend mulus tanpa double-crop di seluruh unit Payung & Kostum sekaligus pada preview 2D Mapper, 3D Stage, maupun saat Render/Upload."),
                            ("Toolbar Canvas 2 Baris, Zoom/Pan Viewport & Undo Presisi:", "Toolbar Canvas dibagi menjadi 2 baris rapi bebas tumpuk (Transform/Rig + Keyframe/Zoom/Dimmer); mendukung Ctrl+Scroll zoom kamera 50%–400%, geser via Middle-Click / Space+Drag, Lock Rig, Visual Rotation Handle, seleksi Rubber-Band / Ctrl+A di lane MASTER CANVAS, serta Ctrl+Z / Ctrl+Y untuk skala, rotasi, dan mirror."),
                            ("Audio & Mode Fullscreen Video Tutorial v3.7.0:", "Video tutorial terbaru v3.7.0 (5 menit 22 detik) kini memutar suara narasi & musik sinkron lengkap dengan tombol Mute/Unmute serta mode layar penuh (Fullscreen via tombol, Double-Click video, atau F / F11)."),
                            ("Geser Urutan Device di Timeline & Bento Card Responsif:", "Header device di Timeline kini mendukung drag-and-drop atas/bawah dengan garis indikator posisi target serta Undo/Redo (Ctrl+Z); Bento Hardware Card merespons colok/cabut USB lebih cepat dengan indikator Connecting, scroll ganti unit, dan sinkronisasi langsung dengan Devices."),
                            ("Sinkronisasi Filter Auto-Update Firmware & Pasangan Firmware v0.2.7:", "Perbaikan deteksi tipe hardware (dev_type & jumlah LED) pada popup auto-update agar unit Payung Default (1.352 LED) dan Payung V1 (1.826 LED) selalu mendapat paket .mtfw yang tepat; pasangan Firmware v0.2.7 memperbaiki tombol Hold Lock Bank 1s agar tidak memicu Shutdown saat ditahan >3 detik."),
                        ]
                    ),
                    (
                        "PREVIOUS", "#a855f7",
                        "v3.6.9 — Filter Update Firmware Hardware-Strict & Kalibrasi Presisi Payung V1 (1.826 LED)",
                        [
                            ("Filter Update Firmware Online Per Hardware:", "Perbaikan deteksi tipe controller (dev_type) agar unit Payung V1 selalu otomatis memilih paket Mixtrix_Umbrella_V1_Firmware dan tidak pernah tertukar dengan paket Payung Default; disertai pengaman tambahan pada mode Recovery & Manual .mtfw."),
                            ("Koreksi Geometri Payung V1 (1.826 LED / 1.784 Aktif):", "Penyelarasan jumlah LED Payung V1 pada baris 20–22 P1 & P2 (23, 19, dan 16 LED aktif -> 913 LED/channel, total 1.826 LED fisik / 5.478 byte/frame) agar sinkron dengan Firmware v0.2.6."),
                        ]
                    ),
                    (
                        "PREVIOUS", "#a855f7",
                        "v3.6.8 — Stage Teleprompter (Multi-Language, Fast MP4, Exact Beats), Blocking Count & Timeline Multi-Duplicate",
                        [
                            ("Stage Teleprompter Redesain & Multi-Bahasa:", "Tampilan vektor modern dengan dukungan multi-bahasa penuh (ID/EN), aba-aba ketukan diam tanpa nama blocking ('SIAP PINDAH 1×8' / 'PINDAH 1×8'), durasi fleksibel hingga 1×2 / 4 ketuk / 2 ketuk, dan perhitungan pindah akurat saat proses pergeseran blocking."),
                            ("Fast Export MP4 & Spasi Fullscreen Teleprompter:", "Tambahan tombol 'Fast Export MP4' untuk export ringan & cepat (720p @ 20 FPS + Audio) ke HP dancer, serta perbaikan tombol Spacebar agar Play/Pause berjalan mulus saat mode Fullscreen (F11)."),
                            ("Perbaikan Select-All Drag Duplicate & Tampilan Device:", "Saat melakukan Select All lalu drag vertikal ke bawah pada Timeline, seluruh klip terpilih kini ikut terduplikasi secara penuh; label Umbrella V1 / Payung V1 dirapikan tanpa detail jumlah LED."),
                        ]
                    ),
                    (
                        "PREVIOUS", "#a855f7",
                        "v3.6.7 — English Default, Hide LED Selection Bank, Geser Master Canvas & Sync Standby OFF v0.2.4",
                        [
                            ("Switch Hide LED Selection Bank (P1 Payung & Batch Routing):", "Mengganti kartu Range Pink di dialog Render dengan switch Hide LED Selection Bank (live per-device di Single Controller & serentak di Batch USB Routing, hanya aktif saat controller terhubung) untuk menyembunyikan lampu indikator Bank di jalur P1 sementara layar Display unit tetap tampil normal."),
                            ("Master Canvas Dinamis & Geser Antar Device:", "Timeline Master Canvas otomatis bersembunyi saat belum ada device, opsi drop/sub-lane mengikuti tipe device yang ada (Payung, Kostum, atau keduanya), bebas auto-generate track, dan mendukung drag vertikal antar sub-lane secara non-destruktif; duplikat/tambah device juga kini selalu masuk ke barisan tipenya masing-masing."),
                            ("Default English & Multi-Bahasa Menyeluruh:", "Pengaturan bahasa default English, Splash Screen & Setup Wizard dwibahasa yang menjaga pilihan bahasa tersimpan, serta cakupan terjemahan otomatis Studio Pro di seluruh dialog & status dinamis 3D/Inspector."),
                            ("Pasangan Firmware v0.2.4 (Nyala/Lock 1s, Standby OFF 3s Sync & OLED Langsung Menyala):", "Durasi Wake Up 1 detik, Lock/Unlock Bank 1 detik, Standby OFF manual 3 detik yang otomatis menyinkronkan semua unit se-channel ikut Standby OFF, serta penghapusan blink merah saat stop/selesai dengan layar Display langsung menyala ke Standby ON bersih."),
                        ]
                    ),
                    (
                        "PREVIOUS", "#a855f7",
                        "v3.6.6 — Display Bank 1, Nama Materi Bersih, Responsif 0ms Non-Blocking & On-Beat v0.2.2",
                        [
                            ("Display Bank 1 di Devices, Bento Footer & Layar Unit:", "Menampilkan badge Display (nama materi aktif di Bank 1 dengan spasi rapi) di sebelah nama device pada dialog Hardware Devices, sekaligus menjadi nama utama pada Bento Hardware Card di footer."),
                            ("Nama Bank Bersih & Pasangan Firmware v0.2.2 (Non-Blocking & 0ms On-Beat):", "Semua tampilan nama Bank 1–4 pada Window Render/Upload & Devices menampilkan nama materinya saja; di Firmware v0.2.2 layar OFF STANDBY memakai Display Bank 1 dan saat pilih Bank menampilkan nama Bank aktif, animasi fade/indikator berjalan non-blocking berbasis timer, serta Push-On Nyala 2s, Lock/Unlock 1.5s, dan OFF 3s (standby) / 5s (running) dengan start 0ms on-beat."),
                        ]
                    ),
                    (
                        "PREVIOUS", "#a855f7",
                        "v3.6.5 — Finalisasi MixTrix Recovery Mode Firmware Flashing",
                        [
                            ("Peningkatan Jalur Penulisan MixTrix Recovery Mode:", "Mengirim paket firmware terverifikasi langsung melalui jalur streaming internal sehingga pembaruan firmware via port COM maupun port USB (BOOT+RST) berjalan mulus sampai 100% + restart otomatis."),
                        ]
                    ),
                    (
                        "PREVIOUS", "#a855f7",
                        "v3.6.4 — MixTrix Recovery Mode (Port COM & USB), Anti-Reset Serial Scan & Guard Firmware",
                        [
                            ("Perbaikan MixTrix Recovery Mode Port COM & USB:", "Mengamankan sesi logger saat proses pemulihan firmware berulang, fallback otomatis ke MixTrix Recovery Mode apabila koneksi USB mengalami timeout, serta langsung menggunakan mode pemulihan pada port [UNKNOWN] baik via COM maupun Native USB."),
                            ("Anti-Reset Port COM & Sinkronisasi Dual-Port:", "Seluruh pembukaan port serial kini menyetel sinyal kontrol sebelum port aktif agar bridge COM tidak me-reset unit saat scan, berpasangan dengan proteksi komunikasi dual-port USB & COM pada firmware terbaru."),
                        ]
                    ),
                    (
                        "PREVIOUS", "#a855f7",
                        "v3.6.3 — Pembaruan Firmware via Port COM & USB Instan",
                        [
                            ("Upgrade Firmware via Port COM & MixTrix Recovery Mode:", "Firmware Updater kini otomatis masuk ke MixTrix Recovery Mode apabila unit masih memakai firmware lawas, status [UNKNOWN], WiFi ter-hide, atau dihubungkan melalui port COM — tetap menjaga pengaturan SSID, Password WiFi, & Channel."),
                            ("Perbaikan Handshake Port COM & Deteksi USB Instan:", "Memisahkan kontrol port Native USB vs port COM agar unit tidak ter-reset saat handshake, disertai deteksi USB instan, refresh telemetri Baterai ⚡ Charging, Suhu, & Memori, Motion FX Canvas untuk Text, durasi bebas materi bawaan, dan nama materi Bank mengikuti track."),
                        ]
                    ),
                    (
                        "PREVIOUS", "#a855f7",
                        "v3.6.2 — Reliable USB Controller Handshake Sync & Zero-Crash Motion Text Engine",
                        [
                            ("Anti-COM Fallback & Full USB Telemetry Sync:", "Penyempurnaan handshake USB Composer (pembacaan baris lengkap \\n, retry cerdas saat controller baru bangun/boot, dan kecocokan penuh dengan Firmware v0.2.0 Auto-Wake Standby Bank) sehingga nama SSID unit, Bank 1–4, Baterai, Suhu, Memory, & Channel langsung tampil lengkap tanpa nyangkut di COM."),
                            ("Fix Force-Close Fitur Text (Canvas & Multi-Track):", "Perbaikan izin direktori writable pada export Motion Text Master Canvas (aman saat terpasang di Program Files) serta pencegahan rekursi tak terbatas ketika dua atau lebih klip Text transparan saling bertumpukan antar-track."),
                        ]
                    ),
                    (
                        "PREVIOUS", "#a855f7",
                        "v3.6.1 — Multi-Device Live Control Dropdown, Canvas All Device, 3-Lane Master Canvas & Workspace Leluasa",
                        [
                            ("Live Control USB Dropdown Per-Track:", "Tombol L di header track diganti dropdown Live ▾ untuk memilih controller USB MixTrix aktif per track secara independen (routing Live Mirror & Live Sync multi-controller sekaligus); Lock track tersedia di menu klik-kanan."),
                            ("Preview Canvas [All] + 2D Mapper Click-to-Switch:", "Menambahkan opsi [All] tepat di samping dropdown device Canvas untuk menggabungkan Payung + Kostum dalam satu Canvas, lengkap dengan ghosting grup lain di 2D Mapper yang bisa diklik langsung untuk pindah fokus."),
                            ("Master Canvas Dinamis + Target Checklist Per-Klip:", "Baris Master Canvas otomatis menyesuaikan jumlah grup aktif (1–3 jalur) tanpa dropdown berlebih, dan tiap klip memiliki badge target [P1-6 ▾] / [K1-4 ▾] / [All ▾] untuk memilih unit tertentu per klip tanpa mengunci track."),
                            ("Timeline Ringkas & Panel Samping Bisa Dilipat:", "Grup track terlipat tampil sebagai summary bar aktif, klip Canvas unit tampil ramping tanpa duplikat menumpuk, padding ruler atas diperkecil, Asset Library & Inspector dapat dilipat ke strip tepi, serta card library pas 2 kolom."),
                        ]
                    ),
                    (
                        "PREVIOUS", "#a855f7",
                        "v3.6.0 — Kostum LED 3D Volumetrik (Techwear Dance Crew), Multi-Device Anti-Clutter Canvas & Blocking, Shortcut Keyframe & Toolbar 3D Ringkas",
                        [
                            ("Device Baru Kostum LED 3D Volumetrik (Skala Manusia 1,84 m):", "Dukungan perangkat Kostum LED 320 piksel berdesain Techwear Dance Crew (tudung hoodie 3D, goggle visor, matriks equalizer dada kembar, strip lengan, belt, dan band celana cargo) yang tampil bervolume 3D nyata dari segala sudut orbit kamera, 2D Simulator, maupun export materi."),
                            ("Multi-Device Anti-Numpuk (1 Baris Master Canvas & Stage Blocking):", "Tab grup [Payung] / [Kostum] pada 1 baris Master Canvas yang sinkron ke 2D Spatial Mapper sehingga tiap grup perangkat memiliki materi dan area crop independen di waktu yang sama tanpa menumpuk baris timeline, lengkap dengan folder track lipat (▼ PAYUNG / ▶ KOSTUM)."),
                            ("Shortcut Penuh Keyframe & Layer Master Canvas:", "Pilih dan hapus keyframe gerak menggunakan tombol Del / Backspace atau tombol cepat hapus keyframe tanpa menghapus layer induk, dilengkapi Copy-Paste (Ctrl+C / Ctrl+V), Duplicate (Ctrl+D), serta Undo / Redo (Ctrl+Z / Ctrl+Y) atomik."),
                            ("Toolbar Stage 3D Ringkas & Proporsi Panel Adaptif:", "Tombol [All] dipadukan dengan dropdown [Grup ▾], [⌖ Kamera ▾], dan [⚙ Opsi ▾] untuk mengisolasi editing per grup perangkat (unit grup lain otomatis di-ghost & terkunci), serta menjaga panel Inspector tetap utuh di berbagai resolusi layar laptop."),
                        ]
                    ),
                    (
                        "PREVIOUS", "#a855f7",
                        "v3.5.9 — Multi-Controller USB Batch Routing, 8-Handle Canvas Scale, Magnetic Media Snap & Firmware v0.1.7 Sync",
                        [
                            ("Multi-Controller USB Batch Routing:", "Mapping langsung tiap Materi Track ke masing-masing MixTrix Controller lewat 1 tabel terpadu lengkap dengan Auto-Match, Progress Bar per unit, Test Sync All, Clear Bank All, Identify, Quick Rename, dan Retry Failed."),
                            ("8-Handle 2D Canvas Scale & Magnetic Pan Snap:", "Tarik tepi kiri/kanan untuk Scale X, atas/bawah untuk Scale Y, atau sudut untuk Scale All proporsional. Geser materi di preview Canvas kini dilengkapi magnet snap otomatis ke Center dan Center Atas/Bawah."),
                            ("Zero-Shift Cut/Trim & Collapse Track Umbrella:", "Potong/trim layer Master Canvas tanpa menggeser framing payung maupun fase beat, preview bersih tanpa teks nama file, Floating HUD presisi, serta tombol lipat track unit Umbrella."),
                            ("Multi-Unit Bento Card & Auto-Popup Update Firmware:", "Menampilkan langsung nama device (SSID), kapasitas Memory bebas, Sync Channel (CH 1–16) untuk multi-panggung tanpa bentrok, 100% ikon vektor, serta notifikasi otomatis saat controller memiliki pembaruan firmware."),
                        ]
                    ),
                    (
                        "PREVIOUS", "#a855f7",
                        "v3.5.8 — Custom 3D Blocking Presets, Compact Blocking Workflow, Instant Undo/Redo Sync & Render Precision",
                        [
                            ("Simpan & Gunakan Custom Preset Blocking 3D:", "Susun posisi perangkat di panggung 3D lalu simpan sebagai Preset pribadi lewat tombol ★ Save Preset pada menu + Blocking, dengan durasi default blok baru lebih ringkas (2,0 detik) agar timeline tetap rapi."),
                            ("Presisi Render Materi MixTrix Controller & Animasi Dinamis:", "Penyempurnaan evaluasi frame gerak dinamis saat proses Render / Upload ke MixTrix Controller agar seluruh efek zoom, rotasi, dan ritme tampil 100% akurat sesuai simulasi panggung."),
                            ("Sinkronisasi Instan Drag Panggung, + New Device & Undo/Redo:", "Perubahan posisi perangkat saat mode Pause langsung memperbarui tampilan LED secara real-time, penambahan unit baru (+ New Device) otomatis mengikuti grup sekuens aktif, serta dukungan penuh Ctrl+Z / Ctrl+Y pada seluruh slider efek."),
                            ("Stabilitas Buka Project .mtcp & Performa Ringan:", "Pengikatan ulang state timeline yang lebih bersih saat berganti file project .mtcp serta peningkatan responsivitas antarmuka pada laptop berspesifikasi ringan."),
                        ]
                    ),
                    (
                        "PREVIOUS", "#a855f7",
                        "v3.5.7 — Obsidian Studio Hybrid UI, Bento MixTrix Telemetry, Contextual 4-Tab Inspector & Low-Spec Zero-Lag Engine",
                        [
                            ("Obsidian Studio Hybrid UI & Auto-Fit Asset Library:", "Header studio ramping, Slim Neon Icon Rail pada Asset Library yang pas tanpa perlu scroll samping, serta area Viewport Stage 3D dan Timeline yang jauh lebih lega."),
                            ("Inspector 4 Tab Kontekstual (Clip | Color/FX | 3D Pos | Master):", "Navigasi pengaturan klip lebih rapi dan intuitif dengan tab terpisah untuk properti klip, kontrol Warna/Speed/Hue/Strobe, posisi 3D, dan Master Dimmer."),
                            ("Kartu Telemetri Bento MixTrix Controller di Footer:", "Kartu status perangkat baru di pojok kiri bawah menampilkan No Device saat tidak terhubung, dan langsung menampilkan Baterai, Suhu, serta Storage saat MixTrix Controller aktif."),
                            ("Zero-Lag Low-Spec Engine & Optimalisasi Project Lama:", "Peningkatan mesin render dan dekode video bersama yang lebih ringan, manajemen RAM adaptif untuk laptop spesifikasi ringan (<6 GB RAM), serta proses Converting Project otomatis saat membuka file .mtcp versi sebelumnya agar berjalan lancar."),
                        ]
                    ),
                    (
                        "PREVIOUS", "#a855f7",
                        "v3.5.6 — Asset Library Redesign, Pack Visual MixTrix & Shockwave, Stage 3D Portrait Stacking & Gestur Touchpad Laptop",
                        [
                            ("Asset Library Kartu Visual Modern & 5 Pack Animasi Bawaan:", "Judul materi kini menyatu elegan di dalam gambar dengan gradien gelap tanpa badge berlebih (badge tetap hadir khusus di tab Colors), ditambah 5 pack animasi MP4 bawaan (MixTrix Neon Pulse, MixTrix Vortex Sweep, Shockwave Cyan Burst, Shockwave Gold Supernova, Shockwave Dual Impact)."),
                            ("Stage 3D Portrait Stacking Hingga 7,5 Meter & Auto-Center Front:", "Batas ketinggian stage 3D dinaikkan hingga 7,50 m sehingga formasi payung bertumpuk vertikal multi-tingkat tampil leluasa tanpa bertabrakan, lengkap dengan penyejajaran kamera Front otomatis di tengah formasi."),
                            ("Gestur Touchpad Laptop 3D (2-Jari Rotate & Pinch Zoom):", "Geser dua jari di touchpad laptop (vertikal, horizontal, maupun diagonal) langsung memutar sudut kamera Stage 3D secara halus, sementara pinch-to-zoom melakukan zoom kamera tanpa mengganggu scroll wheel mouse fisik."),
                            ("Magnet Snap Timeline Menyeluruh & Optimasi Performa HiDPI:", "Snapping magnet aktif penuh ke batas kotak Stage Blocking maupun titik cue/marking, serta peningkatan caching sampler & buffer 3D untuk respons lebih cepat pada perangkat berspesifikasi ringan."),
                        ]
                    ),
                    (
                        "PREVIOUS", "#a855f7",
                        "v3.5.5 — Zero-Lag 3D & Video Playback Engine, 1:1 Batch/USB Render Parity & MixTrix Controller v0.1.6 Sync",
                        [
                            ("Zero-Lag 3D Stage & Multi-Device Video Engine:", "Upgrade cache video ke 3.600 frame dengan dedicated background lookahead prefetcher yang tetap aktif setelah lompat playhead, pre-warm instan tepat di posisi playhead saat klik Play, serta akselerasi loncatan frame tanpa jeda keyframe."),
                            ("Playback 25 FPS Bebas Stutter & Auto-Scroll Gaya DAW:", "Menahan sementara scan port serial Windows di latar belakang selama musik/3D berjalan (menghilangkan jeda tiap 3 detik pada laptop dengan Bluetooth/USB hub) serta memperhalus lompatan halaman timeline (72% lebar layar)."),
                            ("Kesamaan Mutlak 1:1 Preview 3D, USB Upload & Batch Render:", "Penyelarasan penuh alur sampling piksel dan format frame materi murni pada Batch Render Semua Device agar 100% identik byte-for-byte dengan Preview 3D dan Direct USB Upload."),
                            ("Efek Plasma Wave 13× Lebih Cepat & Dukungan Firmware MixTrix v0.1.6:", "Optimasi generator Plasma Wave berbasis float32 grid (0.35 ms/frame) serta kompatibilitas penuh dengan fitur terbaru MixTrix Controller v0.1.6 (telemetri baterai presisi, Kosongkan Bank, dan Instant Cancel upload)."),
                        ]
                    ),
                    (
                        "PREVIOUS", "#a855f7",
                        "v3.5.4 — 3D Magnet/Mirror Precision, Global Master FX, Batch Render Fix, Low-Spec Performance & Setup Pro",
                        [
                            ("3D & 2D Stage Magnet Snap (🧲), Live Mirror & Auto Device Blocking:", "Geser device langsung di 3D Stage & Denah 2D lebih presisi dengan Magnet Snap, cermin simetris real-time X → -X, serta device baru (+ New Device) otomatis masuk ke seluruh formasi Stage Blocking."),
                            ("Perbaikan Batch Render, Global Master FX & Cache Efek Waktu USB:", "Memperbaiki crash Batch Render semua device (menghormati Mute/Solo & gamma per klip), mengaktifkan Global Master FX (Flash/Blackout/Fade) di preview & render USB, serta mencegah Strobe/Audio-Reactive/Fade membeku di cache."),
                            ("Keamanan Data, Inspector Kontekstual & Anti-Ghost Playhead:", "Perbaikan pre-update autosave sebelum install pembaruan, reset bersih File → New, import blocking & Master FX saat merge .mtcp, dukungan drop audio .aac, startup 1× load lebih cepat, deteksi resolusi video MP4 + 4 slider Undo & tombol '↻ Reset Klip' di Inspector, serta penghapusan garis playhead cyan ganda saat scrub."),
                            ("Optimasi Performa & RAM (Low-Spec Ready):", "Cache latar belakang Simulator Standard 2D (~60% lebih hemat CPU), pembatasan cache animasi .GIF ≤256px dengan eviksi LRU, serta tooltip nama lengkap pada Asset Library."),
                            ("Modal Studio Pro Seragam, Group Chaser & Setup Installer v3.5.4:", "Seragamkan dialog About (info GPU/OS, Cek Update, Changelog, Salin Info) & Shortcuts (F1) frameless dark-glass, opsi pertahankan posisi waktu di Group Chaser, toolbar USB adaptif, format durasi MM:SS di Tutorial Dialog, launch non-admin dari Setup, Uninstaller menyeluruh (.mtcp/OneDrive/HKCU+HKLM), Milestone Cards, dan konfirmasi tutup aplikasi yang aman."),
                        ]
                    ),
                    (
                        "PREVIOUS", "#a855f7",
                        "v3.5.3 — 3D Drag Undo/Redo, Immediate Blocking Box, Persistent Select-All, Rock-Solid 3D Toolbar & Full Audio Auto-Save",
                        [
                            ("Undo & Redo Geser Langsung di 3D / 2D Stage (Ctrl+Z / Ctrl+Y):", "Geser posisi payung/kostum langsung di 3D maupun 2D Preview (single, multi-select, maupun grup Link) kini tercatat sebagai 1 langkah Undo/Redo bersih, termasuk saat auto-keyframe di area kosong dan ubah spinbox X/Y/Z/Delay."),
                            ("Blocking Langsung Aktif dari Awal Box & Transisi Garis Kuning:", "Formasi blocking langsung aktif 100% tepat dari awal box (start_time), sementara transisi perpindahan murni berjalan di celah garis kuning putus-putus antar box."),
                            ("Select All (Ctrl+A) Tetap Utuh Saat Geser Marking Biru:", "Klik atau geser garis playhead biru maupun handle pink di ruler tidak lagi membatalkan pilihan Select All klip atau multi-select blocking."),
                            ("Toolbar 3D (Front / Top / HUD) Dikunci Selalu Tampil:", "Perbaikan visibilitas overlay saat keluar mode Fullscreen (F11) maupun berpindah mode Standard ↔ Advance 3D agar toolbar 3D tidak pernah hilang sendiri."),
                            ("Auto-Save Audio Penuh & Selalu Restore Project Paling Baru:", "Auto-Save kini menyimpan penuh audio musik (WAV/MP3/M4A/AAC/OGG/FLAC), offset waktu audio, serta video referensi MP4, dengan pengurutan mtime milidetik + last_session.json agar Restore Last Project selalu memuat project terakhir yang baru ditutup."),
                        ]
                    ),
                    (
                        "PREVIOUS", "#a855f7",
                        "v3.5.2 — Blocking Ctrl+Drag Copy, Clean F11 Fullscreen, Startup Foreground & Redesign Shortcut Window",
                        [
                            ("Stage Blocking — Multi-Select & Ctrl+Drag Copy Keyframe:", "Pilih banyak keyframe blocking sekaligus dengan Ctrl+Klik, geser bersamaan sambil mempertahankan jarak, dan duplikasi keyframe dengan Ctrl+Tahan+Geser seperti klip materi."),
                            ("Show Mode Fullscreen 3D (F11) Lebih Bersih:", "Bar koordinat XYZ, HUD overlay, dan squad bar disembunyikan otomatis saat mode presentasi Fullscreen 3D (F11) dan dikembalikan rapi saat keluar."),
                            ("Window Daftar Shortcut (F1) Baru & Lengkap:", "Tampilan 2-kolom Studio Pro yang lebih nyaman dibaca, bilingual (ID/EN), serta merangkum seluruh shortcut keyboard & mouse terbaru (Timeline, Stage Blocking, 3D/2D Stage, dan Show Mode)."),
                            ("Startup Foreground Fix:", "Saat aplikasi dibuka setelah splash screen, jendela MixTrix Composer kini otomatis muncul di paling depan di atas Chrome/aplikasi lain."),
                        ]
                    ),
                    (
                        "PREVIOUS", "#a855f7",
                        "v3.5.1 — GPU OpenGL, Flexible Multi-Group Link, Multi-Clip Preset Combo, Audio M4A, Universal Auto-Scroll & ID/EN",
                        [
                            ("Akselerasi GPU NVIDIA / AMD (Hardware OpenGL):", "Viewport 3D & 2D Stage kini otomatis berjalan di GPU diskrit NVIDIA/AMD (High Performance) untuk preview jauh lebih mulus, dengan fallback otomatis ke GPU onboard pada laptop tanpa VGA tambahan."),
                            ("Dukungan Audio M4A & AAC Penuh:", "Import audio, ekstraksi waveform instan (<100 ms), Sync Marking AI, playback, hingga Export 3D MP4 kini mendukung penuh format .m4a dan .aac menggunakan FFmpeg bawaan."),
                            ("Flexible Multi-Group Link / Unlink per Blocking:", "Hubungkan banyak pasangan device secara independen (misal Payung 1 → Kostum 1, Payung 2 → Kostum 2) dengan Ctrl+Klik. Device terhubung otomatis mengikuti gerakan maupun preset blocking Parent, dan dapat di-Unlink kapan saja di blocking berikutnya."),
                            ("Nama Device 3D/2D Bisa Diklik & Replace Blocking di Playhead:", "Klik langsung pill nama device di 3D/2D Stage untuk memilih dengan mudah, dan tombol '+ Blocking' kini otomatis mengganti formasi yang aktif di posisi playhead biru."),
                            ("Multi-Clip Sequence Preset Combo + Tab 'Preset':", "Simpan banyak klip lintas device beserta jarak jeda, pola wave, durasi, dan efeknya sebagai Preset Combo di tab 'Preset' samping 'Fav'. Drag & drop atau double-click langsung masuk mode floating copy-paste."),
                            ("Auto-Scroll Universal & Ctrl+Geser Copy:", "Auto-scroll halus horizontal & vertikal di semua aktivitas timeline (rubberband terpisah Materi vs Blocking, geser/copy/resize klip anti-skip lintas device, floating paste, drag asset, playhead, marker, marking pink & blocking)."),
                            ("Multi-Language (English & Bahasa Indonesia) Live:", "Ganti bahasa antarmuka langsung dari Help → Bahasa / Language lengkap dengan bendera vektor tanpa restart, plus pilihan bahasa di Setup Installer."),
                            ("Studio Pro Vector Icons & Optimasi Anti-Freeze Project Panjang:", "Ikon menu vektor neon tajam, tab Pustaka Materi 6-tab tanpa scroll, Inspector lebih ramping & sejajar rapi, serta optimasi anti-lag untuk project 5–10 menit+ (teruji ringan di spek 2-core low-end)."),
                        ]
                    ),
                    (
                        "MAJOR", "#38bdf8",
                        "v3.5 — Turbo GPU Export 3D MP4, Anti-Lag 3D & MP4 Lookahead, Show Mode F11 & Studio Workflow Upgrade",
                        [
                            ("Export 3D MP4 Turbo GPU (NVENC/QSV/AMF) + Audio AAC 1-Pass:", "Export simulasi 3D 1080p kini 3×–6× lebih cepat dengan auto-deteksi GPU encoder, 1-pass direct FFmpeg pipe (terbundel otomatis di installer), kamera Front auto-framing, live FPS & estimasi sisa waktu (ETA), default simpan ke Videos\\MixTrix, plus tombol 1-klik Buka Folder & Putar Video."),
                            ("Optimasi Anti-Lag 3D Stage & Rolling MP4 Lookahead:", "Cache proyeksi geometri 3D 1.352 LED + lantai/grid + buffer RGBA reusable (3.8× lebih cepat), serta upgrade cache LRU video ke 2.400 frame dengan background lookahead agar playback MP4 panjang tetap mulus dari awal hingga akhir lagu."),
                            ("Show Mode Fullscreen 3D (F11):", "Mode presentasi layar penuh panggung 3D dengan kontrol Play/Pause (Space), Stop, timecode live, dan pemulihan viewport otomatis saat keluar."),
                            ("Sync Marking Studio 3-Tab & Smarter Music AI:", "Auto Fade Out mengikuti dinamika musik, deteksi senyap untuk Blackout otomatis, serta Strobe/Flash Hz terkunci ke BPM lagu."),
                            ("Auto Audio Device Hot-Swap & Wave Effect Drag:", "Otomatis berpindah output saat colok/cabut headset atau speaker tanpa restart; drag vertikal klip kini mendukung Wave Effect & Center-Out Symmetry (tahan Alt)."),
                            ("Produktivitas Timeline & Inspector:", "Tombol Zoom Fit Timeline (Shift+Z), Multi-Clip Batch Edit di Inspector (termasuk Putar Mundur/Reverse), Text/Countdown/Logo Generator, Custom Preset Combo, Pack Project Portable, Project Templates, Pre-Flight Check & Power Saver, serta perbaikan resize durasi klip video setelah Cut."),
                            ("Auto-Update App & Online-Only Firmware (.mtfw):", "Pembaruan aplikasi otomatis dari GitHub Releases (tersimpan di Downloads\\MixTrix) dan peningkatan firmware MixTrix Controller online yang aman."),
                        ]
                    ),
                    (
                        "MAJOR", "#a855f7",
                        "v3.2 — MixTrix Studio Pro UI, Slider Saturasi, Video Tutorial & Setup Wizard Baru",
                        [
                            ("MixTrix Studio Pro 3-Kolom + Full-Width Timeline:", "Desain ulang antarmuka modern soft-rounded: Asset Library (Kiri), 3D/2D Preview Stage dengan floating glass HUD (Tengah), Inspector (Kanan Atas), dan Timeline lebar penuh 100% (Bawah) dengan splitter gradien selaras border."),
                            ("Toolbar Timeline Unified Pink Range & Tombol Rounded:", "Rentang Start — End digabung menjadi 1 pill magenta elegan, tombol Devices & Render kapsul rounded, serta tombol Play (Hijau), Pause (Cyan), Stop (Merah) yang tetap utuh."),
                            ("Slider Saturasi Real-Time di Inspector (0%–200%):", "Kontrol kepekatan warna HSV secara live untuk preview 2D, 3D, maupun render/export, tersimpan otomatis di file project .mtcp."),
                            ("Auto-Keyframe Blocking & Auto-Deselect Playhead:", "Playhead yang melewati kotak keyframe blocking otomatis melepas seleksi; menggeser payung di ruang kosong otomatis membuat keyframe Custom Blocking baru; Tilt Up/Front kini ikut masuk keyframe."),
                            ("Video Tutorial & Highlight Fitur Terintegrasi:", "Jendela panduan interaktif dengan 2 video HD bawaan (Video Tutorial + Highlight Fitur), tombol pindah tab, opsi 'Jangan tampilkan lagi', dan akses ulang dari menu Help."),
                            ("Setup Wizard Studio Pro Frameless:", "Installer Windows modern 2-kolom dengan stepper 5 tahap, 1-klik 'Pasang Cepat', deteksi ruang disk otomatis, dan live extraction log."),
                            ("Penyempurnaan 3D Stage, Blackout & Rebranding MixTrix:", "Luminous rim glow kanopi 3D, blackout 3D seragam dengan Standard, 18 preset formasi (One Line Samping & Depan), jeda blackout antar looping animasi kontinu, deselect device bersih, status 'No Device' di footer, serta penghapusan mode simulasi offline."),
                        ]
                    ),
                    (
                        "MAJOR", "#38bdf8",
                        "v3.1 — Advance 3D Stage, True-Color Preview & Blocking Timeline",
                        [
                            ("Advance 3D Stage & Denah 2D Lebar:", "Viewport 3D interaktif (1.352 titik LED fisik) yang bisa di-switch dengan Denah 2D (12m × 6m) untuk mengatur posisi X/Y/Z tiap payung."),
                            ("Mode Arah Payung (Hadap Depan & Hadap Atas):", "Default Hadap Depan (90° ke penonton) dengan transisi kemiringan halus antar formasi."),
                            ("Dropdown '+ Tambah Blocking' (12 Preset Formasi):", "1 Baris, 2 Saf, Formasi V, V Terbalik, Lingkaran, Setengah Lingkaran, Diamond, Diagonal, Zig-Zag, Grid, dan Cluster langsung masuk ke timeline."),
                            ("Timeline STAGE BLOCKING Full Parity:", "Mendukung penuh S (Split), Q (Potong Kiri), W (Potong Kanan), Del/Backspace, Ctrl+C/V/D, Ctrl+Z/Y, dan Magnet Snapping 2 arah dengan garis indikator."),
                            ("Pemisahan Seleksi Tanpa Bentrok:", "Klik Device, Materi Timeline, atau Blocking kini saling melepas seleksi sehingga Ctrl+D dan shortcut editing selalu tepat sasaran."),
                            ("True-Color 1:1 LED Preview (2D & 3D):", "Menghapus double-gamma washout dan memperbesar kepadatan titik LED 2D agar warna & kecerahan preview Standard 2D dan 3D sama persis dengan warna asli materi."),
                            ("Live Mirror 2 Mbps & Safe Firmware Upgrade:", "Perbaikan streaming Live Mirror real-time, filter 'MixTrix Firmware (.mtfw)', validasi paket terenkripsi, serta full lockdown PC & MixTrix Controller saat upgrade."),
                            ("Telemetry Real-Time & Audio Reactive 0%–100%:", "Suhu chip MixTrix Controller dan baterai real-time di footer (tanpa nilai dummy), plus Audio Reactive dinamis gabungan Bass + High Notes."),
                            ("MP4 Edge-Cut & Crossfade Seamless:", "Potong durasi klip MP4 langsung dari tepi klip tanpa looping, serta perbaikan transisi Crossfade MP4 anti-EOF."),
                            ("Toolbar Timeline Ringkas & Single-Click Preview:", "Toolbar pas 100% di layar 1366×768, perbaikan ghost badge ruler, serta preview 1-klik di Asset Library."),
                        ]
                    ),
                    (
                        "MAJOR", "#d500f9",
                        "v3.0 — Rebranding MixTrix Composer & Dual-Device Ecosystem",
                        [
                            ("Identitas Visual Cyber-Obsidian:", "Rebranding penuh MixTrix Composer, splash screen, installer resmi Nuitka Onefile, dan asosiasi file .mtcp di Windows Explorer."),
                            ("Dual-Device LED Engine:", "Dukungan penuh LED Payung (1.352 LED, 33 baris) & Leviwand (58 LED Dual-Format: Orbit Tegak + Spin 360° Polar) secara simultan."),
                            ("Auto-Sync Beat & Marking System:", "Deteksi ketukan musik otomatis, penandaan marker cepat (M), dan magnet snapping ke beat & marker."),
                            ("Direct USB Upload & Bank Manager:", "Pengunggahan langsung file materi berkecepatan tinggi ke Memory controller melalui USB/WiFi dengan manajemen Bank 1–9."),
                        ]
                    ),
                    (
                        "TIMELINE", "#00e676",
                        "v2.0 — Multi-Track Non-Linear Sequencer & Smart Editing",
                        [
                            ("Sequencer Multi-Track:", "Timeline multi-device yang mendukung materi gambar, GIF, video MP4, teks overlay, dan efek prosedural real-time."),
                            ("Smart Editing Shortcuts:", "Penambahan S (Split), Q/W (Crop Kiri/Kanan), Floating Paste (Ctrl+C/V), Track Solo/Lock, serta Undo/Redo menyeluruh."),
                            ("Audio Waveform & Pink Export Range:", "Tampilan gelombang audio langsung di timeline dan handle pink untuk menentukan rentang ekspor."),
                        ]
                    ),
                    (
                        "INITIAL", "#ff9100",
                        "v1.0 — Fondasi Sequencer LED Payung",
                        [
                            ("Core LED Payung Engine:", "Pemetaan 1.352 LED 33 baris zig-zag (4.056 byte/frame, 25 FPS) dengan simulator preview 2D dasar dan ekspor materi ke Memory."),
                        ]
                    ),
                ]

                for tag, accent, title, bullets in releases:
                    item_card = QFrame(container)
                    item_card.setStyleSheet("""
                        QFrame {
                            background-color: #111622;
                            border: 1px solid #1e2a3d;
                            border-radius: 8px;
                        }
                        QLabel {
                            background: transparent;
                            border: none;
                        }
                    """)
                    ic_lay = QVBoxLayout(item_card)
                    ic_lay.setContentsMargins(14, 11, 14, 11)
                    ic_lay.setSpacing(6)

                    top_r = QHBoxLayout()
                    top_r.setSpacing(8)
                    lbl_t = QLabel(title, item_card)
                    lbl_t.setStyleSheet("color: #f0f4fc; font-weight: bold; font-size: 12.5px;")
                    top_r.addWidget(lbl_t)
                    top_r.addStretch()

                    lbl_tag = QLabel(tag, item_card)
                    lbl_tag.setStyleSheet(
                        f"background-color: #162235; color: {accent}; border: 1px solid #263954; "
                        "border-radius: 4px; font-size: 9px; font-weight: bold; padding: 2px 7px;"
                    )
                    top_r.addWidget(lbl_tag)
                    ic_lay.addLayout(top_r)

                    li_html = "".join(
                        f"<div style='margin-bottom: 3px;'><span style='color:{accent};'>•</span> "
                        f"<b style='color:#e8f0fa;'>{head}</b> <span style='color:#9db2cc;'>{desc}</span></div>"
                        for head, desc in bullets
                    )
                    lbl_body = QLabel(f"<div style='font-size: 11px; line-height: 148%;'>{li_html}</div>", item_card)
                    lbl_body.setTextFormat(Qt.TextFormat.RichText)
                    lbl_body.setWordWrap(True)
                    ic_lay.addWidget(lbl_body)
                    c_layout.addWidget(item_card)

                scroll.setWidget(container)
                card_layout.addWidget(scroll, 1)

                # 3. Bottom Bar matching Features & Devices Dialogs
                bottom_bar = QHBoxLayout()
                bottom_bar.setContentsMargins(4, 2, 4, 2)
                lbl_ver = QLabel(f"MixTrix Composer v{APP_VERSION} Studio Pro — Professional LED & POV Sequencer", self.card)
                lbl_ver.setStyleSheet("color: #7b8ea6; font-size: 11px;")
                bottom_bar.addWidget(lbl_ver)
                bottom_bar.addStretch()

                btn_ok = QPushButton("Tutup", self.card)
                btn_ok.setCursor(Qt.CursorShape.PointingHandCursor)
                btn_ok.setStyleSheet("""
                    QPushButton {
                        background-color: #1a2333;
                        color: #c0d0e8;
                        border: 1px solid #283650;
                        border-radius: 6px;
                        padding: 6px 20px;
                        font-size: 11px;
                        font-weight: 600;
                    }
                    QPushButton:hover {
                        background-color: #00e5ff;
                        border-color: #00e5ff;
                        color: #090b10;
                    }
                """)
                btn_ok.clicked.connect(self.accept)
                bottom_bar.addWidget(btn_ok)
                card_layout.addLayout(bottom_bar)

            def showEvent(self, event):
                super().showEvent(event)
                if self.parent():
                    self.setGeometry(self.parent().rect())

            def mousePressEvent(self, event):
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

        dlg = _ChangelogModalDialog(parent_win)
        dlg.exec()

    def _show_shortcuts_dialog(self):
        from ..core.i18n import tr as _tr
        from PySide6.QtWidgets import QGridLayout
        parent_win = self.window()

        class _ShortcutsModalDialog(QDialog):
            def __init__(self, parent=None):
                super().__init__(parent)
                self.setWindowTitle(_tr("Pintasan Keyboard & Mouse — MixTrix Composer", "Keyboard & Mouse Shortcuts — MixTrix Composer"))
                self.setWindowFlags(Qt.WindowType.Dialog | Qt.WindowType.FramelessWindowHint)
                self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground, True)
                self.setStyleSheet("QDialog { background-color: rgba(5, 7, 11, 0.75); }")
                self._drag_pos = None

                if parent:
                    self.resize(parent.size())
                else:
                    self.setFixedSize(820, 620)

                outer = QVBoxLayout(self)
                outer.setContentsMargins(0, 0, 0, 0)
                outer.setAlignment(Qt.AlignmentFlag.AlignCenter)

                self.card = QFrame(self)
                self.card.setObjectName("shortcutsModalCard")
                self.card.setFixedSize(780, 575)
                self.card.setStyleSheet("""
                    QFrame#shortcutsModalCard {
                        background-color: #0c1018;
                        border: 1.5px solid #2b3a55;
                        border-radius: 12px;
                    }
                    QLabel { background: transparent; border: none; color: #dce6f7; }
                    QScrollArea { background: transparent; border: none; }
                    QPushButton#btnCloseSc {
                        background: qlineargradient(x1:0, y1:0, x2:1, y2:0, stop:0 #00d2ff, stop:0.5 #7c4dff, stop:1 #e040fb);
                        color: #ffffff;
                        border: 1px solid rgba(56, 246, 255, 0.6);
                        border-radius: 7px;
                        padding: 6px 26px;
                        font-weight: bold;
                        font-size: 11px;
                    }
                    QPushButton#btnCloseSc:hover {
                        background: qlineargradient(x1:0, y1:0, x2:1, y2:0, stop:0 #38f6ff, stop:0.5 #9b6dff, stop:1 #ff55ff);
                    }
                """)
                outer.addWidget(self.card)

                lay = QVBoxLayout(self.card)
                lay.setContentsMargins(20, 14, 20, 16)
                lay.setSpacing(10)

                hdr_bar = QHBoxLayout()
                hdr_bar.setContentsMargins(2, 0, 0, 4)
                hdr = QLabel(_tr("Pintasan Keyboard & Mouse — MixTrix Composer", "Keyboard & Mouse Shortcuts — MixTrix Composer"), self.card)
                hdr.setStyleSheet("color: #38bdf8; font-size: 15px; font-weight: 800;")
                hdr.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents, True)
                hdr_bar.addWidget(hdr)
                hdr_bar.addStretch()
                btn_x = VectorButton("close_x", self.card, size=28, tooltip="Tutup (Esc)")
                btn_x.clicked.connect(self.reject)
                hdr_bar.addWidget(btn_x)
                lay.addLayout(hdr_bar)

                sub = QLabel(
                    _tr(
                        "Daftar lengkap semua shortcut untuk mempercepat proses editing timeline, blocking 3D, dan render.",
                        "Complete reference of all shortcuts to speed up timeline editing, 3D stage blocking, and rendering."
                    ),
                    self.card
                )
                sub.setStyleSheet("color: #8ba3c7; font-size: 10.5px;")
                lay.addWidget(sub)

                categories = [
                    (
                        _tr("PLAYBACK & TAMPILAN", "PLAYBACK & VIEW"), "#38bdf8",
                        [
                            ("Space", _tr("Play / Pause simulasi timeline", "Play / Pause timeline preview")),
                            ("F11", _tr("Show Mode — Layar Penuh 3D (tanpa HUD)", "Show Mode — Clean Fullscreen 3D")),
                            ("Shift + Z", _tr("Zoom Fit seluruh lagu & klip dalam 1 layar", "Zoom Fit entire timeline to view")),
                            ("Ctrl + Scroll", _tr("Zoom In / Zoom Out timeline di kursor", "Zoom In / Zoom Out at cursor")),
                            ("Scroll", _tr("Geser timeline ke kiri / kanan", "Scroll timeline horizontally")),
                            ("Shift + Scroll", _tr("Geser daftar track ke atas / bawah", "Scroll device tracks vertically")),
                            ("V", _tr("Toggle tinggi track (Compact / Normal)", "Toggle track height (Compact / Normal)")),
                            ("F1", _tr("Buka jendela Pintasan Keyboard ini", "Open this Keyboard Shortcuts window")),
                        ]
                    ),
                    (
                        _tr("EDITING TIMELINE", "TIMELINE EDITING"), "#a78bfa",
                        [
                            ("S", _tr("Potong / Split klip atau blocking di playhead", "Slice / Split clip or blocking at playhead")),
                            ("Q", _tr("Pangkas bagian kiri klip / blocking ke playhead", "Trim left side of clip / blocking")),
                            ("W", _tr("Pangkas bagian kanan klip / blocking ke playhead", "Trim right side of clip / blocking")),
                            ("M", _tr("Tambah titik Marking di posisi playhead", "Add beat/cue Marker at playhead")),
                            ("Del / Backspace", _tr("Hapus klip, blocking, atau marker terpilih", "Delete selected clips, blocking, or marker")),
                            ("Ctrl + Z", _tr("Urungkan perubahan terakhir (Undo)", "Undo last action")),
                            ("Ctrl + Shift + Z", _tr("Ulangi perubahan (Redo)", "Redo action")),
                            ("Ctrl + Y", _tr("Ulangi perubahan (Redo alternatif)", "Redo action (alternate)")),
                        ]
                    ),
                    (
                        _tr("SELEKSI, COPY & DUPLIKAT", "SELECTION, COPY & DUPLICATE"), "#34d399",
                        [
                            ("Ctrl + Klik", _tr("Pilih / lepas banyak klip atau keyframe blocking", "Multi-select clips or blocking keyframes")),
                            ("Shift + Klik", _tr("Pilih rentang banyak klip sekaligus", "Range-select multiple clips")),
                            ("Ctrl + Geser", _tr("Copy / duplikat langsung klip atau keyframe blocking", "Quick-copy clips or blocking keyframes by dragging")),
                            ("Drag Area Kosong", _tr("Kotak pilih (Rubberband) terpisah Materi vs Blocking", "Rubberband box select (isolated Clips vs Blocking)")),
                            ("Ctrl + C / Ctrl + V", _tr("Salin & Tempel melayang (Floating Paste)", "Copy & Floating Paste (exact timing & tracks)")),
                            ("Ctrl + A", _tr("Pilih semua klip di seluruh timeline", "Select all clips across timeline")),
                            ("Ctrl + D", _tr("Duplikat device aktif atau blocking terpilih", "Duplicate active device or selected blocking")),
                            ("Alt + Drag Tepi", _tr("Wave Effect / duplikat vertikal lintas device", "Vertical clone / Wave Effect across devices")),
                            ("Esc", _tr("Batalkan paste melayang / lepas pilihan / tutup", "Cancel floating paste / clear selection / close")),
                        ]
                    ),
                    (
                        _tr("3D STAGE, BLOCKING & LINK", "3D STAGE, BLOCKING & LINK"), "#f472b6",
                        [
                            ("Klik Nama Device", _tr("Pilih device langsung dari label nama di 3D/2D", "Select device by clicking its 3D/2D name pill")),
                            ("Ctrl + Klik 3D", _tr("Pilih Parent & Child untuk Link antar-device", "Select Parent & Child(ren) to Link devices")),
                            ("Drag Device 3D", _tr("Geser posisi X (kiri-kanan) & Z (tinggi/tumpuk)", "Move X (left/right) & Z (height/stacking)")),
                            ("Shift + Drag 3D", _tr("Geser kedalaman Y (maju-mundur panggung)", "Move Y stage depth (front/back)")),
                            ("Drag Kosong 3D", _tr("Putar kamera orbit 3D (Scroll = Zoom)", "Orbit 3D camera (Scroll = Zoom)")),
                            ("Klik Kanan Drag", _tr("Geser / Pan kamera 3D atau Denah 2D", "Pan 3D camera or 2D Floor Plan")),
                            ("Double-Click 2D", _tr("Reset zoom & posisi Denah 2D ke tengah", "Reset 2D Floor Plan zoom & pan")),
                        ]
                    ),
                    (
                        _tr("PROJECT & RENDER CONTROLLER", "PROJECT & CONTROLLER RENDER"), "#fbbf24",
                        [
                            ("Ctrl + N", _tr("Buat Project Baru", "New Project")),
                            ("Ctrl + O", _tr("Buka file Project (.mtcp)", "Open Project (.mtcp)")),
                            ("Ctrl + I", _tr("Import / Gabungkan Project lain", "Import / Merge Project")),
                            ("Ctrl + S", _tr("Simpan Project (Save)", "Save Project")),
                            ("Ctrl + Shift + S", _tr("Simpan Project Sebagai... (Save As)", "Save Project As...")),
                            ("U", _tr("Buka Render & Batch Upload ke MixTrix Controller", "Open Render & Upload to MixTrix Controller")),
                        ]
                    ),
                ]

                scroll = QScrollArea(self.card)
                scroll.setWidgetResizable(True)
                scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
                container = QWidget()
                grid = QGridLayout(container)
                grid.setContentsMargins(2, 2, 6, 4)
                grid.setSpacing(10)

                for idx_c, (cat_title, accent, items) in enumerate(categories):
                    card_c = QFrame(container)
                    card_c.setStyleSheet(
                        "QFrame { background-color: #0e1526; border: 1px solid #202f4d; border-radius: 10px; } "
                        "QLabel { background: transparent; border: none; }"
                    )
                    cl = QVBoxLayout(card_c)
                    cl.setContentsMargins(12, 10, 12, 10)
                    cl.setSpacing(6)

                    ch = QLabel(cat_title, card_c)
                    ch.setStyleSheet(f"color: {accent}; font-size: 10.5px; font-weight: 800; letter-spacing: 0.6px;")
                    cl.addWidget(ch)

                    rows_html = ""
                    for k, desc in items:
                        rows_html += (
                            "<tr>"
                            "<td style='padding: 3px 8px 3px 0px; white-space: nowrap;' valign='top'>"
                            "<span style='background:#15203a; color:#f1f6ff; border:1px solid #354c7a; "
                            f"border-radius:4px; padding:1px 6px; font-family:Consolas,monospace; font-size:10px; font-weight:700;'>{k}</span>"
                            "</td>"
                            f"<td style='padding: 3px 0px; color:#b8c8e2; font-size:10.5px;'>{desc}</td>"
                            "</tr>"
                        )
                    tbl = QLabel(f"<table width='100%' cellspacing='1'>{rows_html}</table>", card_c)
                    tbl.setWordWrap(True)
                    cl.addWidget(tbl)
                    cl.addStretch()

                    if idx_c < 4:
                        grid.addWidget(card_c, idx_c // 2, idx_c % 2)
                    else:
                        grid.addWidget(card_c, 2, 0, 1, 2)

                scroll.setWidget(container)
                lay.addWidget(scroll, 1)

                btn_ok = QPushButton(_tr("Tutup", "Close"), self.card)
                btn_ok.setObjectName("btnCloseSc")
                btn_ok.setCursor(Qt.CursorShape.PointingHandCursor)
                btn_ok.clicked.connect(self.accept)
                lay.addWidget(btn_ok, alignment=Qt.AlignmentFlag.AlignCenter)

            def showEvent(self, event):
                super().showEvent(event)
                if self.parent():
                    self.setGeometry(self.parent().rect())

            def mousePressEvent(self, event):
                card_geo = self.card.geometry()
                pos = event.position().toPoint()
                if not card_geo.contains(pos):
                    self.reject()
                    return
                if pos.y() - card_geo.top() <= 56:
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

        dlg = _ShortcutsModalDialog(parent_win)
        dlg.exec()

    def _show_about_dialog(self):
        import platform
        from PySide6.QtWidgets import QApplication
        from PySide6.QtCore import QTimer
        parent_win = self.window()
        top_bar = self

        # Gather concise system & graphics mode info for diagnostic support
        os_str = f"{platform.system()} {platform.release()}"
        gfx_mode = "Hardware OpenGL"
        try:
            from .stage_3d_view import _STAGE_IS_GL
            gfx_mode = "GPU OpenGL (High Performance)" if _STAGE_IS_GL else "Software / 2D Fallback"
        except Exception:
            pass
        py_ver = platform.python_version()
        diag_text = (
            f"MixTrix Composer v{APP_VERSION} Studio Pro\n"
            f"OS: {os_str} ({platform.machine()})\n"
            f"Graphics: {gfx_mode}\n"
            f"Runtime: Python {py_ver} / Qt"
        )

        class _AboutModalDialog(QDialog):
            def __init__(self, parent=None):
                super().__init__(parent)
                self.setWindowTitle(f"About MixTrix Composer v{APP_VERSION}")
                self.setWindowFlags(Qt.WindowType.Dialog | Qt.WindowType.FramelessWindowHint)
                self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground, True)
                self.setStyleSheet("QDialog { background-color: rgba(5, 7, 11, 0.75); }")
                self._drag_pos = None

                if parent:
                    self.resize(parent.size())
                else:
                    self.setFixedSize(600, 560)

                outer = QVBoxLayout(self)
                outer.setContentsMargins(0, 0, 0, 0)
                outer.setAlignment(Qt.AlignmentFlag.AlignCenter)

                self.card = QFrame(self)
                self.card.setObjectName("aboutModalCard")
                self.card.setFixedSize(560, 520)
                self.card.setStyleSheet("""
                    QFrame#aboutModalCard {
                        background: qlineargradient(x1:0, y1:0, x2:1, y2:1,
                            stop:0.0 #060b18, stop:0.5 #080c1c, stop:1.0 #110920);
                        border: 1.5px solid rgba(139, 92, 246, 0.58);
                        border-radius: 12px;
                    }
                    QLabel { background: transparent; border: none; }
                    QPushButton#btnAboutSec {
                        background-color: #131c2e;
                        color: #cfe0f5;
                        border: 1px solid #263756;
                        border-radius: 7px;
                        padding: 6px 14px;
                        font-size: 11px;
                        font-weight: 600;
                    }
                    QPushButton#btnAboutSec:hover {
                        background-color: #1b2840;
                        border-color: #38bdf8;
                        color: #ffffff;
                    }
                    QPushButton#btnAboutClose {
                        background: qlineargradient(x1:0, y1:0, x2:1, y2:0, stop:0 #00d2ff, stop:0.5 #7c4dff, stop:1 #e040fb);
                        color: #ffffff;
                        font-size: 11.5px;
                        font-weight: bold;
                        border: 1px solid rgba(56, 246, 255, 0.6);
                        border-radius: 7px;
                        padding: 6px 22px;
                    }
                    QPushButton#btnAboutClose:hover {
                        background: qlineargradient(x1:0, y1:0, x2:1, y2:0, stop:0 #38f6ff, stop:0.5 #9b6dff, stop:1 #ff55ff);
                        border-color: #ffffff;
                    }
                """)
                outer.addWidget(self.card)

                vbox = QVBoxLayout(self.card)
                vbox.setContentsMargins(20, 14, 20, 16)
                vbox.setSpacing(10)

                hdr_bar = QHBoxLayout()
                lbl_hdr = QLabel("Tentang MixTrix Composer", self.card)
                lbl_hdr.setStyleSheet("color: #38bdf8; font-size: 12.5px; font-weight: 800;")
                lbl_hdr.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents, True)
                hdr_bar.addWidget(lbl_hdr)
                hdr_bar.addStretch()
                btn_x = VectorButton("close_x", self.card, size=28, tooltip="Tutup (Esc)")
                btn_x.clicked.connect(self.reject)
                hdr_bar.addWidget(btn_x)
                vbox.addLayout(hdr_bar)

                about_path = get_resource_path("assets/icons/about_banner.png")
                if not os.path.exists(about_path):
                    about_path = get_resource_path("assets/icons/header_banner.png")
                if os.path.exists(about_path):
                    lbl_banner = QLabel(self.card)
                    pix = QPixmap(about_path).scaled(
                        512, 240,
                        Qt.AspectRatioMode.KeepAspectRatio,
                        Qt.TransformationMode.SmoothTransformation
                    )
                    lbl_banner.setPixmap(pix)
                    lbl_banner.setAlignment(Qt.AlignmentFlag.AlignCenter)
                    lbl_banner.setStyleSheet(
                        "border: 1px solid rgba(139, 92, 246, 0.55); border-radius: 8px; background: #050812; padding: 2px;"
                    )
                    vbox.addWidget(lbl_banner, alignment=Qt.AlignmentFlag.AlignCenter)

                lbl_desc = QLabel(
                    "<div style='text-align: center; line-height: 150%; color: #c4d3ec; font-size: 11.5px;'>"
                    f"<b style='color: #ffffff; font-size: 15px;'>MixTrix Composer v{APP_VERSION} Studio Pro</b><br>"
                    "<span style='color: #38f6ff; font-weight: 600;'>Professional LED &amp; POV Sequencer</span>"
                    " &nbsp;•&nbsp; <span style='color: #e040fb; font-weight: 600;'>By Trisuka &amp; Mikail</span><br>"
                    "<span style='color: #93a7c8;'>Supported Hardware:</span> "
                    "<b style='color: #00e5ff;'>Payung</b> &nbsp;|&nbsp; <b style='color: #f042ff;'>Leviwand</b>"
                    "</div>",
                    self.card
                )
                lbl_desc.setAlignment(Qt.AlignmentFlag.AlignCenter)
                vbox.addWidget(lbl_desc)

                info_pill = QLabel(
                    f"Sistem: {os_str}  •  Grafis: {gfx_mode}",
                    self.card
                )
                info_pill.setAlignment(Qt.AlignmentFlag.AlignCenter)
                info_pill.setStyleSheet(
                    "background-color: rgba(16, 25, 44, 180); color: #8fa5c8; "
                    "border: 1px solid #1f2e4a; border-radius: 6px; padding: 5px 10px; "
                    "font-size: 10px; font-family: 'JetBrains Mono', Consolas, monospace;"
                )
                vbox.addWidget(info_pill)

                btn_row = QHBoxLayout()
                btn_row.setSpacing(8)
                btn_row.addStretch()

                self.btn_update = QPushButton("Cek Update", self.card)
                self.btn_update.setObjectName("btnAboutSec")
                self.btn_update.setCursor(Qt.CursorShape.PointingHandCursor)
                self.btn_update.clicked.connect(lambda: (self.accept(), top_bar.check_update_triggered.emit()))
                btn_row.addWidget(self.btn_update)

                self.btn_changelog = QPushButton("Changelog", self.card)
                self.btn_changelog.setObjectName("btnAboutSec")
                self.btn_changelog.setCursor(Qt.CursorShape.PointingHandCursor)
                self.btn_changelog.clicked.connect(lambda: (self.accept(), top_bar._show_changelog_dialog()))
                btn_row.addWidget(self.btn_changelog)

                self.btn_copy = QPushButton("Salin Info", self.card)
                self.btn_copy.setObjectName("btnAboutSec")
                self.btn_copy.setCursor(Qt.CursorShape.PointingHandCursor)
                def _do_copy():
                    cb = QApplication.clipboard()
                    if cb:
                        cb.setText(diag_text)
                    self.btn_copy.setText("✓ Disalin")
                    QTimer.singleShot(1400, lambda: self.btn_copy.setText("Salin Info"))
                self.btn_copy.clicked.connect(_do_copy)
                btn_row.addWidget(self.btn_copy)

                btn_ok = QPushButton("Tutup", self.card)
                btn_ok.setObjectName("btnAboutClose")
                btn_ok.setCursor(Qt.CursorShape.PointingHandCursor)
                btn_ok.clicked.connect(self.accept)
                btn_row.addWidget(btn_ok)
                btn_row.addStretch()
                vbox.addLayout(btn_row)

            def showEvent(self, event):
                super().showEvent(event)
                if self.parent():
                    self.setGeometry(self.parent().rect())

            def mousePressEvent(self, event):
                card_geo = self.card.geometry()
                pos = event.position().toPoint()
                if not card_geo.contains(pos):
                    self.reject()
                    return
                if pos.y() - card_geo.top() <= 52:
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

        dlg = _AboutModalDialog(parent_win)
        dlg.exec()

    def _register_file_assoc(self):
        from ..core.file_association import register_tcp_association
        if register_tcp_association():
            QMessageBox.information(
                self, "Asosiasi File .mtcp",
                "Berhasil mengasosiasikan ekstensi .mtcp!\n\n"
                "Sekarang Anda dapat membuka file project .mtcp langsung dengan mengeklik ganda di Windows Explorer."
            )
        else:
            QMessageBox.warning(
                self, "Asosiasi File .mtcp",
                "Gagal mendaftarkan asosiasi registry file .mtcp."
            )
