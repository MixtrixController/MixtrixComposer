"""
Asset and Media Library Panel (Left Top):
- 3 Tabs: "Images" | "Colors" | "Animation"
- Tab "Images": Grid of 105+ default patterns + imported Images and Videos (.png, .jpg, .jpeg, .webp, .bmp, .gif, .mp4, .avi, .mov, .webm)
- Tab "Colors": Procedural presets & Fade transitions (Solid, Gradient, Rainbow, Flash, Dots, Pulse, Fade In, Fade Out, Crossfade)
- Tab "Animation": Grid of 105+ pre-rendered .bin animations compatible with Payung 1,352 LED & Leviwand 58 LED
- Complete Drag & Drop support to Timeline tracks
"""

import os
import json
import cv2
import numpy as np
from typing import List, Dict, Optional
from PySide6.QtWidgets import (
    QWidget, QVBoxLayout, QHBoxLayout, QTabWidget, QLineEdit, QScrollArea,
    QGridLayout, QLabel, QFrame, QPushButton, QFileDialog, QSizePolicy,
    QMenu, QMessageBox, QToolButton, QButtonGroup
)
from PySide6.QtGui import QPixmap, QImage, QDrag, QPainter, QColor, QFont, QPen
from PySide6.QtCore import Qt, QMimeData, QPoint, Signal, QEvent, QSize

from ..core.procedural_generator import ProceduralGenerator
from ..core.path_utils import get_resource_path, get_user_writable_dir
from ..core.default_assets_generator import ensure_default_assets, ensure_featured_motion_assets, FEATURED_MOTION_PACKS
from ..core.project import TimelineClipModel
from .vector_icons import VectorButton, make_ui_icon

MEDIA_FILE_FILTER = (
    "Media Files (*.png *.jpg *.jpeg *.webp *.bmp *.gif *.mp4 *.avi *.mov *.webm);;"
    "Images (*.png *.jpg *.jpeg *.webp *.bmp);;"
    "Videos (*.mp4 *.avi *.mov *.webm *.gif);;"
    "Animations (*.bin);;"
    "All Files (*.*)"
)

def cv_to_pixmap(cv_img: np.ndarray) -> QPixmap:
    if cv_img is None or cv_img.size == 0:
        return QPixmap()
    cv_img = np.ascontiguousarray(cv_img)
    h, w = cv_img.shape[:2]
    if len(cv_img.shape) == 2:
        q_img = QImage(cv_img.tobytes(), w, h, w, QImage.Format.Format_Grayscale8).copy()
    else:
        q_img = QImage(cv_img.tobytes(), w, h, 3 * w, QImage.Format.Format_RGB888).copy()
    return QPixmap.fromImage(q_img)

class DraggableAssetCard(QFrame):
    _active_drag_card = None
    delete_requested = Signal(str)
    clicked = Signal(object)

    def __init__(
        self,
        title: str,
        asset_type: str,
        asset_path: str = "",
        badge_text: str = "",
        thumbnail_pixmap: QPixmap = None,
        parent=None,
        deletable: bool = False,
        preset_clip: Optional[dict] = None,
        delete_key: Optional[str] = None,
        show_badge: bool = False,
        card_size: tuple = (86, 62),
    ):
        super().__init__(parent)
        self.title = title
        self.asset_type = asset_type  # "image", "video", "procedural", "animation", "transition"
        self.asset_path = asset_path
        self.badge_text = badge_text
        self.show_badge = bool(show_badge)
        self.thumbnail_pixmap = thumbnail_pixmap
        self.deletable = deletable
        self.preset_clip = preset_clip
        self.delete_key = delete_key if delete_key is not None else asset_path
        self._selected = False

        cw, ch = int(card_size[0]), int(card_size[1])
        self.setFixedSize(cw, ch)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setObjectName("assetCard")
        self.setProperty("selected", False)
        self.setStyleSheet("""
            QFrame#assetCard {
                background-color: #090e1c;
                border: 1px solid #223254;
                border-radius: 9px;
            }
            QFrame#assetCard:hover {
                border: 1.5px solid #8b5cf6;
                background-color: #131c33;
            }
            QFrame#assetCard[selected="true"] {
                border: 1.8px solid #38bdf8;
                background-color: #102442;
            }
        """)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(2, 2, 2, 2)
        layout.setSpacing(0)

        tw, th = cw - 4, ch - 4
        # Full-bleed sleek image card with bottom gradient & crisp embedded title inside image!
        self.lbl_thumb = QLabel(self)
        self.lbl_thumb.setFixedSize(tw, th)
        self.lbl_thumb.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.lbl_thumb.setStyleSheet("background-color: #070b15; border-radius: 7px; border: none;")

        from PySide6.QtGui import QPainterPath, QLinearGradient, QFontMetrics
        base_pix = thumbnail_pixmap if (thumbnail_pixmap and not thumbnail_pixmap.isNull()) else QPixmap(tw, th)
        if thumbnail_pixmap is None or thumbnail_pixmap.isNull():
            base_pix.fill(QColor("#0a1020"))
        scaled = base_pix.scaled(
            tw, th,
            Qt.AspectRatioMode.KeepAspectRatioByExpanding,
            Qt.TransformationMode.SmoothTransformation,
        )
        if scaled.width() > tw or scaled.height() > th:
            scaled = scaled.copy((scaled.width() - tw) // 2, (scaled.height() - th) // 2, tw, th)

        composed = QPixmap(tw, th)
        composed.fill(Qt.GlobalColor.transparent)
        painter = QPainter(composed)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        clip_p = QPainterPath()
        clip_p.addRoundedRect(0.0, 0.0, float(tw), float(th), 7.0, 7.0)
        painter.setClipPath(clip_p)
        painter.drawPixmap(0, 0, scaled)

        # Sleek bottom dark vignette so white title inside image is ultra-legible
        grad = QLinearGradient(0.0, th * 0.36, 0.0, float(th))
        grad.setColorAt(0.0, QColor(5, 8, 18, 0))
        grad.setColorAt(0.55, QColor(5, 8, 18, 170))
        grad.setColorAt(1.0, QColor(5, 8, 18, 238))
        painter.fillRect(0, int(th * 0.36), tw, th - int(th * 0.36), grad)

        # Preserve type badge ONLY on Colors tab (show_badge=True); remove RUN/GIF/BIN/VID/IMG clutter elsewhere!
        if self.show_badge and badge_text:
            painter.setPen(Qt.PenStyle.NoPen)
            if badge_text == "EDIT":
                bw, bh = 38, 14
                painter.setBrush(QColor(22, 12, 42, 232))
                painter.setPen(QPen(QColor(192, 132, 252, 220), 1.0))
                painter.drawRoundedRect(4, 4, bw, bh, 5, 5)
                painter.setPen(QColor(56, 246, 255))
                painter.setFont(QFont("Inter", 6.8, QFont.Weight.Bold))
                painter.drawText(4, 4, bw, bh, Qt.AlignmentFlag.AlignCenter, "✦ EDIT")
            else:
                painter.setBrush(QColor(8, 14, 28, 218))
                painter.drawRoundedRect(4, 4, 30, 14, 4, 4)
                badge_col = QColor(240, 66, 255) if badge_text == "FX" else (QColor(250, 204, 21) if badge_text == "TXT" else QColor(0, 229, 255))
                painter.setPen(badge_col)
                painter.setFont(QFont("Inter", 7, QFont.Weight.Bold))
                painter.drawText(4, 4, 30, 14, Qt.AlignmentFlag.AlignCenter, badge_text)

        # Embedded title text centered at bottom INSIDE image
        font_t = QFont("Inter", 8 if cw < 140 else 8.5, QFont.Weight.DemiBold)
        painter.setFont(font_t)
        fm_t = QFontMetrics(font_t)
        elided = fm_t.elidedText(title, Qt.TextElideMode.ElideRight, tw - 10)
        painter.setPen(QColor("#eef4ff"))
        painter.drawText(5, th - 20, tw - 10, 18, Qt.AlignmentFlag.AlignCenter, elided)
        painter.end()

        self.lbl_thumb.setPixmap(composed)
        layout.addWidget(self.lbl_thumb)

        self.lbl_title = QLabel(title, self)
        self.lbl_title.setVisible(False)
        self.setToolTip(title)

        # Delete overlay button for user-uploaded My Media items
        self.btn_delete: Optional[QPushButton] = None
        if self.deletable:
            self.btn_delete = QPushButton("×", self)
            self.btn_delete.setGeometry(cw - 22, 4, 18, 18)
            self.btn_delete.setCursor(Qt.CursorShape.PointingHandCursor)
            self.btn_delete.setToolTip("Hapus file dari My Media")
            self.btn_delete.setStyleSheet("""
                QPushButton {
                    background-color: rgba(24, 10, 28, 200);
                    color: #ff6ec7;
                    border: 1px solid rgba(224, 64, 251, 140);
                    border-radius: 9px;
                    font-size: 12px;
                    font-weight: bold;
                    padding: 0px 0px 1px 0px;
                }
                QPushButton:hover {
                    background-color: #ff1744;
                    color: #ffffff;
                    border: 1px solid #ff80ab;
                }
            """)
            self.btn_delete.clicked.connect(lambda: self.delete_requested.emit(self.delete_key))
            self.btn_delete.raise_()

    def contextMenuEvent(self, event):
        if self.deletable and self.delete_key:
            menu = QMenu(self)
            act_apply = None
            if isinstance(self.preset_clip, dict):
                act_apply = menu.addAction("✦ Terapkan Efek ke Klip Terpilih")
                menu.addSeparator()
            lbl = "Hapus Preset" if self.preset_clip else "Hapus File dari My Media"
            act_del = menu.addAction(lbl)
            chosen = menu.exec(event.globalPos())
            if chosen is not None and chosen == act_apply:
                win = self.window()
                if hasattr(win, "apply_custom_preset_to_selected_clips"):
                    win.apply_custom_preset_to_selected_clips(self.preset_clip)
                return
            if chosen == act_del:
                self.delete_requested.emit(self.delete_key)
            return
        super().contextMenuEvent(event)

    def set_selected(self, selected: bool):
        self._selected = bool(selected)
        self.setProperty("selected", self._selected)
        self.style().unpolish(self)
        self.style().polish(self)
        self.update()

    def mousePressEvent(self, event):
        if event.button() == Qt.MouseButton.LeftButton:
            self.drag_start_pos = event.pos()
            self.clicked.emit(self)
        super().mousePressEvent(event)

    def mouseDoubleClickEvent(self, event):
        if event.button() == Qt.MouseButton.LeftButton:
            win = self.window()
            if hasattr(win, "timeline_view") and getattr(win, "project", None):
                tl = win.timeline_view
                track = tl.active_track or (win.project.tracks[0] if win.project.tracks else None)
                if track:
                    # Multi-Clip Preset Combo -> launch exact floating copy-paste placement (preserves gaps, durations & tracks!)
                    if isinstance(self.preset_clip, dict) and isinstance(self.preset_clip.get("clips"), list) and len(self.preset_clip["clips"]) >= 1:
                        tl.start_floating_paste(self.preset_clip["clips"], fixed_duration=True)
                        return
                    win.project.push_undo_state()
                    if isinstance(self.preset_clip, dict):
                        pdict = dict(self.preset_clip)
                        pdict["start_time"] = win.project.playhead_time
                        pdict.pop("id", None)
                        clip = TimelineClipModel.from_dict(pdict)
                    else:
                        dur = 5.0
                        if self.asset_type == "transition":
                            dur = 1.0
                        elif self.asset_type == "video" and self.asset_path and os.path.exists(self.asset_path):
                            from ..core.frame_processor import FrameProcessor
                            dur = FrameProcessor.get_video_duration(self.asset_path, default=5.0)
                        clip = TimelineClipModel(
                            title=self.title,
                            asset_type=self.asset_type,
                            asset_path=self.asset_path,
                            start_time=win.project.playhead_time,
                            duration=dur
                        )
                    track.add_clip(clip, auto_trim=True)
                    win.project.sync_end_range_after_edit()
                    win.project.is_modified = True
                    tl.refresh_tracks()
                    tl.clip_modified.emit()
                    tl.clip_selected.emit(clip)
                    if hasattr(win, "_render_current_frame"):
                        win._render_current_frame()
        super().mouseDoubleClickEvent(event)

    def mouseReleaseEvent(self, event):
        if hasattr(self, "drag_start_pos"):
            try:
                del self.drag_start_pos
            except Exception:
                pass
        super().mouseReleaseEvent(event)

    def mouseMoveEvent(self, event):
        if not (event.buttons() & Qt.MouseButton.LeftButton):
            return
        if not hasattr(self, "drag_start_pos"):
            return
        if (event.pos() - self.drag_start_pos).manhattanLength() < 8:
            return

        drag = QDrag(self)
        mime_data = QMimeData()
        dur = 5.0
        if self.asset_type == "transition":
            dur = 1.0
        elif self.asset_type == "video" and self.asset_path and os.path.exists(self.asset_path):
            from ..core.frame_processor import FrameProcessor
            dur = FrameProcessor.get_video_duration(self.asset_path, default=5.0)

        payload = {
            "title": self.title,
            "asset_type": self.asset_type,
            "asset_path": self.asset_path,
            "badge_text": self.badge_text,
            "duration": dur
        }
        if isinstance(self.preset_clip, dict):
            payload["preset_clip"] = self.preset_clip
        mime_data.setData("application/x-trisuka-asset", json.dumps(payload).encode("utf-8"))
        drag.setMimeData(mime_data)

        # Sleek minimal transparent drag cursor so timeline overlay renders the rich floating ghost
        ghost_icon = QPixmap(36, 24)
        ghost_icon.fill(Qt.GlobalColor.transparent)
        p = QPainter(ghost_icon)
        p.setBrush(QColor(0, 229, 255, 45))
        p.setPen(QPen(QColor(0, 229, 255, 200), 1.5))
        p.drawRoundedRect(1, 1, 34, 22, 4, 4)
        p.end()
        drag.setPixmap(ghost_icon)
        drag.setHotSpot(QPoint(18, 12))

        DraggableAssetCard._active_drag_card = self
        try:
            drag.exec(Qt.DropAction.CopyAction)
        except Exception as e:
            print(f"Warning during drag.exec: {e}")
        finally:
            DraggableAssetCard._active_drag_card = None
            if hasattr(self, "drag_start_pos"):
                try:
                    del self.drag_start_pos
                except Exception:
                    pass


class AssetLibraryPanel(QFrame):
    asset_double_clicked = Signal(dict)
    asset_selected = Signal(dict)
    asset_cleared = Signal()

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setObjectName("assetLibraryPanel")
        self.setAcceptDrops(True)

        ensure_default_assets()
        ensure_featured_motion_assets()

        self._drawer_collapsed = False
        self._last_expanded_width = 258
        self.setMinimumWidth(246)

        root_layout = QHBoxLayout(self)
        root_layout.setContentsMargins(0, 0, 0, 0)
        root_layout.setSpacing(0)

        # 1. Slim Vertical Neon Icon Rail (Konsep 1)
        self.rail_frame = QFrame(self)
        self.rail_frame.setObjectName("assetIconRail")
        self.rail_frame.setFixedWidth(48)
        self.rail_frame.setStyleSheet("""
            QFrame#assetIconRail {
                background-color: #080d1a;
                border-right: 1px solid #18233a;
                border-top-left-radius: 13px;
                border-bottom-left-radius: 13px;
            }
            QToolButton {
                background: transparent;
                color: #7c90ad;
                border: 1px solid transparent;
                border-radius: 9px;
                padding: 4px 2px;
                font-size: 9px;
                font-weight: 600;
            }
            QToolButton:hover {
                color: #e2f1ff;
                background-color: rgba(56, 189, 248, 0.12);
                border-color: rgba(56, 189, 248, 0.35);
            }
            QToolButton:checked {
                background: qlineargradient(x1:0, y1:0, x2:1, y2:1, stop:0 rgba(0, 229, 255, 0.24), stop:1 rgba(124, 77, 255, 0.30));
                color: #ffffff;
                border: 1px solid #38bdf8;
                font-weight: 700;
            }
        """)
        rail_lay = QVBoxLayout(self.rail_frame)
        rail_lay.setContentsMargins(4, 8, 4, 8)
        rail_lay.setSpacing(5)

        self._rail_group = QButtonGroup(self.rail_frame)
        self._rail_group.setExclusive(True)
        self.rail_buttons: List[QToolButton] = []

        rail_specs = [
            ("Images", "image", "#38bdf8"),
            ("Media", "folder", "#22d3ee"),
            ("Colors", "palette", "#f472b6"),
            ("Anim", "sparkle", "#a855f7"),
            ("Fav", "star", "#fbbf24"),
            ("Preset", "layers", "#34d399"),
        ]
        for idx, (label_txt, icon_kind, icon_col) in enumerate(rail_specs):
            btn = QToolButton(self.rail_frame)
            btn.setText(label_txt)
            btn.setIcon(make_ui_icon(icon_kind, 16, icon_col))
            btn.setIconSize(QSize(16, 16))
            btn.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonTextUnderIcon)
            btn.setCheckable(True)
            btn.setFixedSize(44, 44)
            btn.setCursor(Qt.CursorShape.PointingHandCursor)
            btn.setToolTip(label_txt)
            btn.clicked.connect(lambda checked=False, i=idx: self.select_category_tab(i))
            self._rail_group.addButton(btn, idx)
            self.rail_buttons.append(btn)
            rail_lay.addWidget(btn)
        if self.rail_buttons:
            self.rail_buttons[0].setChecked(True)

        rail_lay.addStretch()

        self.btn_collapse_rail = QPushButton("«", self.rail_frame)
        self.btn_collapse_rail.setFixedSize(40, 26)
        self.btn_collapse_rail.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btn_collapse_rail.setToolTip("Lipat / Buka Panel Library")
        self.btn_collapse_rail.setStyleSheet("""
            QPushButton {
                background-color: #10182b; color: #8da4be;
                border: 1px solid #1f2e4d; border-radius: 7px;
                font-size: 13px; font-weight: bold;
            }
            QPushButton:hover {
                background-color: #182542; color: #38bdf8; border-color: #38bdf8;
            }
        """)
        self.btn_collapse_rail.clicked.connect(self.toggle_drawer_collapsed)
        rail_lay.addWidget(self.btn_collapse_rail, 0, Qt.AlignmentFlag.AlignCenter)

        root_layout.addWidget(self.rail_frame)

        # 2. Collapsible Drawer Container holding Header & Tab Pages
        self.drawer_frame = QWidget(self)
        self.drawer_frame.setStyleSheet("background: transparent; border: none;")
        main_layout = QVBoxLayout(self.drawer_frame)
        main_layout.setContentsMargins(4, 6, 4, 6)
        main_layout.setSpacing(5)

        hdr_row = QHBoxLayout()
        hdr_row.setContentsMargins(2, 0, 2, 2)
        hdr_row.setSpacing(6)
        self.lbl_lib_hdr = QLabel("Asset Library", self.drawer_frame)
        self.lbl_lib_hdr.setStyleSheet(
            "color: #eef4ff; font-size: 12.5px; font-weight: 700; letter-spacing: 0.2px; "
            "background: transparent; border: none;"
        )
        hdr_row.addWidget(self.lbl_lib_hdr)
        hdr_row.addStretch()
        self.lbl_drawer_cat = QLabel("Images", self.drawer_frame)
        self.lbl_drawer_cat.setStyleSheet(
            "background-color: rgba(0, 229, 255, 0.14); color: #38bdf8; "
            "border: 1px solid rgba(56, 189, 248, 0.35); border-radius: 9px; "
            "padding: 1px 8px; font-size: 9.5px; font-weight: 700;"
        )
        hdr_row.addWidget(self.lbl_drawer_cat)
        self.btn_collapse_hdr = QPushButton("◀", self.drawer_frame)
        self.btn_collapse_hdr.setFixedSize(20, 18)
        self.btn_collapse_hdr.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btn_collapse_hdr.setToolTip("Lipat Asset Library agar Stage & Canvas lebih lega")
        self.btn_collapse_hdr.setStyleSheet("""
            QPushButton { background: #10182b; color: #7dd3fc; border: 1px solid #223556; border-radius: 4px; font-size: 9px; font-weight: 700; padding: 0; }
            QPushButton:hover { background: #182744; border-color: #38bdf8; color: #ffffff; }
        """)
        self.btn_collapse_hdr.clicked.connect(self.toggle_drawer_collapsed)
        hdr_row.addWidget(self.btn_collapse_hdr)
        main_layout.addLayout(hdr_row)

        # Hidden TabBar keeps full compatibility with all tab_widget callers & i18n
        self.tab_widget = QTabWidget(self.drawer_frame)
        self.tab_widget.setTabPosition(QTabWidget.TabPosition.North)
        self.tab_widget.setUsesScrollButtons(False)
        self.tab_widget.tabBar().hide()
        self.tab_widget.setStyleSheet("QTabWidget::pane { border: none; background: transparent; }")
        root_layout.addWidget(self.drawer_frame, 1)

        _scroll_qss = """
            QScrollArea { background: transparent; border: none; }
            QScrollBar:vertical { background: #080d18; width: 6px; margin: 2px 0; border-radius: 3px; }
            QScrollBar::handle:vertical { background: #243554; min-height: 24px; border-radius: 3px; }
            QScrollBar::handle:vertical:hover { background: #38bdf8; }
            QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical { height: 0px; }
        """

        # --- TAB 1: DEFAULT IMAGES ---
        self.tab_images = QWidget()
        images_layout = QVBoxLayout(self.tab_images)
        images_layout.setContentsMargins(2, 4, 2, 4)
        images_layout.setSpacing(6)

        search_row = QHBoxLayout()
        search_row.setContentsMargins(0, 0, 0, 0)
        self.search_images = QLineEdit(self)
        self.search_images.setPlaceholderText("Default Presets (Images)")
        self.search_images.textChanged.connect(self._filter_images)
        search_row.addWidget(self.search_images)

        self.btn_add_img = VectorButton("import_media", self, size=28, tooltip="Import Gambar atau Video")
        self.btn_add_img.clicked.connect(lambda: self.import_media_dialog("all"))
        search_row.addWidget(self.btn_add_img)
        images_layout.addLayout(search_row)

        self.scroll_images = QScrollArea(self)
        self.scroll_images.setWidgetResizable(True)
        self.scroll_images.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.scroll_images.setStyleSheet(_scroll_qss)
        self.container_images = QWidget()
        self.grid_images = QGridLayout(self.container_images)
        self.grid_images.setContentsMargins(1, 2, 1, 2)
        self.grid_images.setSpacing(5)
        self.scroll_images.setWidget(self.container_images)
        images_layout.addWidget(self.scroll_images)

        # --- TAB 2: MY MEDIA (Imported User Media) ---
        self.tab_my_media = QWidget()
        my_media_layout = QVBoxLayout(self.tab_my_media)
        my_media_layout.setContentsMargins(2, 4, 2, 4)
        my_media_layout.setSpacing(6)

        search_my_media_row = QHBoxLayout()
        search_my_media_row.setContentsMargins(0, 0, 0, 0)
        self.search_my_media = QLineEdit(self)
        self.search_my_media.setPlaceholderText("Search My Media (User Uploads)...")
        self.search_my_media.textChanged.connect(self._filter_my_media)
        search_my_media_row.addWidget(self.search_my_media)

        self.btn_add_my_media = VectorButton("import_media", self, size=28, tooltip="Tambah Gambar atau Video Saya")
        self.btn_add_my_media.clicked.connect(lambda: self.import_media_dialog("all"))
        search_my_media_row.addWidget(self.btn_add_my_media)
        my_media_layout.addLayout(search_my_media_row)

        self.scroll_my_media = QScrollArea(self)
        self.scroll_my_media.setWidgetResizable(True)
        self.scroll_my_media.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.scroll_my_media.setStyleSheet(_scroll_qss)
        self.container_my_media = QWidget()
        self.grid_my_media = QGridLayout(self.container_my_media)
        self.grid_my_media.setContentsMargins(1, 2, 1, 2)
        self.grid_my_media.setSpacing(5)
        self.scroll_my_media.setWidget(self.container_my_media)
        my_media_layout.addWidget(self.scroll_my_media)

        # --- TAB 3: COLORS ---
        self.tab_colors = QWidget()
        colors_layout = QVBoxLayout(self.tab_colors)
        colors_layout.setContentsMargins(2, 4, 2, 4)
        colors_layout.setSpacing(6)

        self.scroll_colors = QScrollArea(self)
        self.scroll_colors.setWidgetResizable(True)
        self.scroll_colors.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.scroll_colors.setStyleSheet(_scroll_qss)
        self.container_colors = QWidget()
        self.grid_colors = QGridLayout(self.container_colors)
        self.grid_colors.setContentsMargins(1, 2, 1, 2)
        self.grid_colors.setSpacing(5)
        self.scroll_colors.setWidget(self.container_colors)
        colors_layout.addWidget(self.scroll_colors)

        # --- TAB 4: ANIMATION ---
        self.tab_animation = QWidget()
        anim_layout = QVBoxLayout(self.tab_animation)
        anim_layout.setContentsMargins(2, 4, 2, 4)
        anim_layout.setSpacing(6)

        search_anim_row = QHBoxLayout()
        search_anim_row.setContentsMargins(0, 0, 0, 0)
        self.search_anim = QLineEdit(self)
        self.search_anim.setPlaceholderText("Search Animations (.gif, .bin)...")
        self.search_anim.textChanged.connect(self._filter_animations)
        search_anim_row.addWidget(self.search_anim)

        self.btn_add_anim = VectorButton("import_media", self, size=28, tooltip="Import Animasi (.gif, .bin)")
        self.btn_add_anim.clicked.connect(self.import_animation_dialog)
        search_anim_row.addWidget(self.btn_add_anim)
        anim_layout.addLayout(search_anim_row)

        self.scroll_anim = QScrollArea(self)
        self.scroll_anim.setWidgetResizable(True)
        self.scroll_anim.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.scroll_anim.setStyleSheet(_scroll_qss)
        self.container_anim = QWidget()
        self.grid_anim = QGridLayout(self.container_anim)
        self.grid_anim.setContentsMargins(1, 2, 1, 2)
        self.grid_anim.setSpacing(5)
        self.scroll_anim.setWidget(self.container_anim)
        anim_layout.addWidget(self.scroll_anim)

        # --- TAB 5: FAVORITE PRESETS (Saved User Favorites) ---
        self.tab_favorites = QWidget()
        fav_layout = QVBoxLayout(self.tab_favorites)
        fav_layout.setContentsMargins(2, 4, 2, 4)
        fav_layout.setSpacing(6)

        lbl_fav_hint = QLabel("Pilih klip di Timeline lalu klik '★ Simpan ke Preset Favorit' di Inspector.", self.tab_favorites)
        lbl_fav_hint.setWordWrap(True)
        lbl_fav_hint.setStyleSheet("color: #7d92b5; font-size: 10px; padding: 2px 4px;")
        fav_layout.addWidget(lbl_fav_hint)

        self.scroll_fav = QScrollArea(self)
        self.scroll_fav.setWidgetResizable(True)
        self.scroll_fav.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.scroll_fav.setStyleSheet(_scroll_qss)
        self.container_fav = QWidget()
        self.grid_fav = QGridLayout(self.container_fav)
        self.grid_fav.setContentsMargins(1, 2, 1, 2)
        self.grid_fav.setSpacing(5)
        self.scroll_fav.setWidget(self.container_fav)
        fav_layout.addWidget(self.scroll_fav)

        # --- TAB 6: CUSTOM PRESET COMBOS (Next to Fav) ---
        self.tab_presets = QWidget()
        presets_layout = QVBoxLayout(self.tab_presets)
        presets_layout.setContentsMargins(2, 4, 2, 4)
        presets_layout.setSpacing(6)

        lbl_preset_hint = QLabel("Klik kanan klip di Timeline → '★ Simpan ke Preset Saya'. Drag/Double-Click untuk masukkan, atau Klik Kanan kartu untuk tempel efek.", self.tab_presets)
        lbl_preset_hint.setWordWrap(True)
        lbl_preset_hint.setStyleSheet("color: #7d92b5; font-size: 9.5px; padding: 2px 4px;")
        presets_layout.addWidget(lbl_preset_hint)

        self.scroll_presets = QScrollArea(self)
        self.scroll_presets.setWidgetResizable(True)
        self.scroll_presets.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.scroll_presets.setStyleSheet(_scroll_qss)
        self.container_presets = QWidget()
        self.grid_presets = QGridLayout(self.container_presets)
        self.grid_presets.setContentsMargins(1, 2, 1, 2)
        self.grid_presets.setSpacing(5)
        self.scroll_presets.setWidget(self.container_presets)
        presets_layout.addWidget(self.scroll_presets)

        # Add 6 Tabs (Compact Studio Pro pill labels fitting cleanly in panel)
        self.tab_widget.addTab(self.tab_images, "Images")
        self.tab_widget.addTab(self.tab_my_media, "Media")
        self.tab_widget.addTab(self.tab_colors, "Colors")
        self.tab_widget.addTab(self.tab_animation, "Anim")
        self.tab_widget.addTab(self.tab_favorites, "Fav")
        self.tab_widget.addTab(self.tab_presets, "Preset")

        main_layout.addWidget(self.tab_widget)
        self.tab_widget.currentChanged.connect(self._on_drawer_tab_changed)

        # Allow dragging files from Windows Explorer onto any tab or scroll area
        for sa in (self.scroll_images, self.scroll_my_media, self.scroll_colors, self.scroll_anim):
            sa.setAcceptDrops(True)
            sa.viewport().setAcceptDrops(True)
            sa.viewport().installEventFilter(self)

        self.color_cards: List[DraggableAssetCard] = []
        self.image_cards: List[DraggableAssetCard] = []
        self.my_media_cards: List[DraggableAssetCard] = []
        self.animation_cards: List[DraggableAssetCard] = []
        self.favorite_cards: List[DraggableAssetCard] = []
        self.custom_preset_cards: List[DraggableAssetCard] = []
        self._selected_card: Optional[DraggableAssetCard] = None

        self._populate_procedural_presets()
        self.reload_image_library()
        self.reload_my_media_library()
        self.reload_animation_library()
        self.reload_favorites_library()
        self.reload_custom_presets_library()

    def select_category_tab(self, index: int):
        """Activates the given category tab from the Neon Icon Rail, expanding drawer if collapsed."""
        if getattr(self, "_drawer_collapsed", False):
            self.set_drawer_collapsed(False)
        if 0 <= index < self.tab_widget.count():
            self.tab_widget.setCurrentIndex(index)
            self._on_drawer_tab_changed(index)

    def _on_drawer_tab_changed(self, index: int):
        if 0 <= index < len(getattr(self, "rail_buttons", [])):
            btn = self.rail_buttons[index]
            if not btn.isChecked():
                btn.setChecked(True)
            if hasattr(self, "lbl_drawer_cat"):
                self.lbl_drawer_cat.setText(btn.text())

    def toggle_drawer_collapsed(self):
        self.set_drawer_collapsed(not getattr(self, "_drawer_collapsed", False))

    def set_drawer_collapsed(self, collapsed: bool):
        collapsed = bool(collapsed)
        if collapsed == getattr(self, "_drawer_collapsed", False):
            return
        if collapsed and self.width() > 90:
            self._last_expanded_width = self.width()
        self._drawer_collapsed = collapsed
        self.drawer_frame.setVisible(not collapsed)
        if collapsed:
            self.setMinimumWidth(54)
            self.setMaximumWidth(56)
            self.btn_collapse_rail.setText("»")
        else:
            self.setMinimumWidth(246)
            self.setMaximumWidth(16777215)
            self.btn_collapse_rail.setText("«")

        # Adjust parent QSplitter smoothly so center stage gains/restores space immediately
        from PySide6.QtWidgets import QSplitter
        parent_sp = self.parentWidget()
        if isinstance(parent_sp, QSplitter):
            sizes = parent_sp.sizes()
            idx = parent_sp.indexOf(self)
            if 0 <= idx < len(sizes) and len(sizes) >= 2:
                neighbor = 1 if idx == 0 else idx - 1
                total = sizes[idx] + sizes[neighbor]
                target_w = 54 if collapsed else max(246, min(total - 320, self._last_expanded_width))
                sizes[idx] = target_w
                sizes[neighbor] = max(200, total - target_w)
                parent_sp.setSizes(sizes)

    def _register_card(self, card: DraggableAssetCard):
        card.clicked.connect(self._on_card_clicked)

    def _on_card_clicked(self, card: DraggableAssetCard):
        """Enforces strictly single-card selection across all tabs and emits preview payload."""
        if self._selected_card is not None and self._selected_card is not card:
            try:
                self._selected_card.set_selected(False)
            except RuntimeError:
                pass
        self._selected_card = card
        card.set_selected(True)
        payload = {
            "title": card.title,
            "asset_type": card.asset_type,
            "asset_path": card.asset_path,
            "badge_text": card.badge_text,
            "preset_clip": card.preset_clip,
        }
        self.asset_selected.emit(payload)

    def clear_selection(self):
        if self._selected_card is not None:
            try:
                self._selected_card.set_selected(False)
            except RuntimeError:
                pass
            self._selected_card = None
            self.asset_cleared.emit()

    def _populate_procedural_presets(self):
        # Flash, Dots, Pulse moved to Animation per user request
        presets = [
            ("Text", "text", cv_to_pixmap(ProceduralGenerator.generate_text_thumbnail())),
            ("Solid", "procedural", cv_to_pixmap(ProceduralGenerator.generate_solid())),
            ("Gradient", "procedural", cv_to_pixmap(ProceduralGenerator.generate_gradient())),
            ("Rainbow", "procedural", cv_to_pixmap(ProceduralGenerator.generate_rainbow())),
            ("Fade In", "transition", cv_to_pixmap(ProceduralGenerator.generate_fade_in_thumbnail())),
            ("Fade Out", "transition", cv_to_pixmap(ProceduralGenerator.generate_fade_out_thumbnail())),
            ("Crossfade", "transition", cv_to_pixmap(ProceduralGenerator.generate_crossfade_thumbnail())),
        ]

        row, col = 0, 0
        for title, ptype, thumb in presets:
            badge = "TXT" if ptype == "text" else "FX" if ptype == "transition" else "CLR"
            card = DraggableAssetCard(
                title=title,
                asset_type=ptype,
                asset_path=title.lower().replace(" ", "_"),
                badge_text=badge,
                thumbnail_pixmap=thumb,
                parent=self.container_colors,
                show_badge=True,
            )
            self._register_card(card)
            self.color_cards.append(card)
            self.grid_colors.addWidget(card, row, col)
            col += 1
            if col >= 2:
                col = 0
                row += 1

    def reload_image_library(self):
        if self._selected_card in self.image_cards:
            self._selected_card = None
        for c in self.image_cards:
            c.setParent(None)
        self.image_cards.clear()

        library_dir = get_resource_path("assets/library")
        thumb_dir = get_user_writable_dir("library/thumbnails")
        try:
            os.makedirs(thumb_dir, exist_ok=True)
        except Exception:
            pass

        row, col = 0, 0
        # Built-in static per-row LED Calibration Image (auto-adapts row & pixel counts per device)
        cal_img_card = DraggableAssetCard(
            title="Calibrate",
            asset_type="procedural",
            asset_path="img_calibrate",
            badge_text="CAL",
            thumbnail_pixmap=cv_to_pixmap(ProceduralGenerator.generate_calibrate_static(width=200, height=200, device_type="umbrella")),
            parent=self.container_images,
            show_badge=True,
        )
        cal_img_card.setToolTip(
            "Calibrate (Diam per Baris) — Otomatis mengikuti jumlah baris & pixel tiap device "
            "(Payung 33 baris/1.352 LED, Payung V1 25 baris/1.108 LED, Leviwand 58 LED, Kostum 320 LED)"
        )
        self._register_card(cal_img_card)
        self.image_cards.append(cal_img_card)
        self.grid_images.addWidget(cal_img_card, row, col)
        col += 1

        if not os.path.exists(library_dir):
            return

        valid_exts = (".png", ".jpg", ".jpeg", ".webp", ".bmp", ".gif", ".mp4", ".avi", ".mov", ".webm")
        files = [f for f in os.listdir(library_dir) if f.lower().endswith(valid_exts)]
        files.sort()

        for fname in files:
            full_path = os.path.join(library_dir, fname)
            ext = os.path.splitext(fname)[1].lower()
            base_name = os.path.splitext(fname)[0]

            is_video = ext in (".mp4", ".avi", ".mov", ".webm", ".gif")
            atype = "video" if is_video else "image"

            pix = None
            badge = "VID" if ext in (".mp4", ".avi", ".mov", ".webm") else "GIF" if ext == ".gif" else "200"
            if "wand" in fname.lower():
                badge = "58"
            elif "payung" in fname.lower() or "umbrella" in fname.lower():
                badge = "1352"

            if is_video:
                # Video thumbnail
                thumb_path = os.path.join(thumb_dir, f"{base_name}.png")
                if os.path.exists(thumb_path):
                    pix = QPixmap(thumb_path)
                else:
                    # Extract frame 0 as thumbnail
                    try:
                        if ext == ".gif":
                            from PIL import Image
                            im = Image.open(full_path)
                            im.seek(0)
                            rgb = np.array(im.convert("RGB"))
                            cv2.imwrite(thumb_path, cv2.cvtColor(rgb, cv2.COLOR_RGB2BGR))
                            pix = cv_to_pixmap(rgb)
                        else:
                            cap = cv2.VideoCapture(full_path)
                            ret, frame_bgr = cap.read()
                            cap.release()
                            if ret and frame_bgr is not None:
                                cv2.imwrite(thumb_path, frame_bgr)
                                pix = cv_to_pixmap(cv2.cvtColor(frame_bgr, cv2.COLOR_BGR2RGB))
                    except Exception:
                        pass
                if pix is None or pix.isNull():
                    pix = cv_to_pixmap(np.full((60, 80, 3), 40, dtype=np.uint8))
            else:
                # Regular image
                pix = QPixmap(full_path)

            card = DraggableAssetCard(
                title=base_name.replace("-", " "),
                asset_type=atype,
                asset_path=full_path,
                badge_text=badge,
                thumbnail_pixmap=pix,
                parent=self.container_images
            )
            self._register_card(card)
            self.image_cards.append(card)
            self.grid_images.addWidget(card, row, col)
            col += 1
            if col >= 2:
                col = 0
                row += 1

    def reload_my_media_library(self):
        if self._selected_card in self.my_media_cards:
            self._selected_card = None
        for c in self.my_media_cards:
            c.setParent(None)
        self.my_media_cards.clear()

        media_dirs = [get_resource_path("assets/my_media"), get_user_writable_dir("my_media")]
        thumb_dir = get_user_writable_dir("my_media/thumbnails")
        try:
            os.makedirs(thumb_dir, exist_ok=True)
        except Exception:
            pass

        valid_exts = (".png", ".jpg", ".jpeg", ".webp", ".bmp", ".gif", ".mp4", ".avi", ".mov", ".webm")
        seen_fnames = set()
        files_to_load = []
        for mdir in media_dirs:
            if os.path.exists(mdir):
                try:
                    for fname in os.listdir(mdir):
                        if fname.lower().endswith(valid_exts) and fname not in seen_fnames:
                            seen_fnames.add(fname)
                            files_to_load.append((fname, os.path.join(mdir, fname)))
                except Exception:
                    pass
        files_to_load.sort(key=lambda x: x[0])

        if not files_to_load:
            return

        row, col = 0, 0
        for fname, full_path in files_to_load:
            ext = os.path.splitext(fname)[1].lower()
            base_name = os.path.splitext(fname)[0]

            is_video = ext in (".mp4", ".avi", ".mov", ".webm", ".gif")
            atype = "video" if is_video else "image"

            pix = None
            badge = "VID" if ext in (".mp4", ".avi", ".mov", ".webm") else "GIF" if ext == ".gif" else "IMG"

            if is_video:
                thumb_path = os.path.join(thumb_dir, f"{base_name}.png")
                if os.path.exists(thumb_path):
                    pix = QPixmap(thumb_path)
                else:
                    try:
                        if ext == ".gif":
                            from PIL import Image
                            im = Image.open(full_path)
                            im.seek(0)
                            rgb = np.array(im.convert("RGB"))
                            cv2.imwrite(thumb_path, cv2.cvtColor(rgb, cv2.COLOR_RGB2BGR))
                            pix = cv_to_pixmap(rgb)
                        else:
                            cap = cv2.VideoCapture(full_path)
                            ret, frame_bgr = cap.read()
                            cap.release()
                            if ret and frame_bgr is not None:
                                cv2.imwrite(thumb_path, frame_bgr)
                                pix = cv_to_pixmap(cv2.cvtColor(frame_bgr, cv2.COLOR_BGR2RGB))
                    except Exception:
                        pass
                if pix is None or pix.isNull():
                    pix = cv_to_pixmap(np.full((60, 80, 3), 40, dtype=np.uint8))
            else:
                pix = QPixmap(full_path)

            card = DraggableAssetCard(
                title=base_name.replace("-", " "),
                asset_type=atype,
                asset_path=full_path,
                badge_text=badge,
                thumbnail_pixmap=pix,
                parent=self.container_my_media,
                deletable=True
            )
            self._register_card(card)
            card.delete_requested.connect(self._delete_my_media_file)
            self.my_media_cards.append(card)
            self.grid_my_media.addWidget(card, row, col)
            col += 1
            if col >= 2:
                col = 0
                row += 1

    def _delete_my_media_file(self, file_path: str, confirm: bool = True) -> bool:
        """Delete a user-uploaded media file from My Media and clean up its thumbnail."""
        if not file_path:
            return False
        fname = os.path.basename(file_path)
        if confirm:
            reply = QMessageBox.question(
                self,
                "Hapus File My Media",
                f"Yakin ingin menghapus file ini secara permanen dari My Media?\n\n{fname}",
                QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
                QMessageBox.StandardButton.No
            )
            if reply != QMessageBox.StandardButton.Yes:
                return False

        deleted_any = False
        # Remove from target path and any duplicate in secondary media dir
        candidate_paths = [file_path]
        for mdir in (get_resource_path("assets/my_media"), get_user_writable_dir("my_media")):
            p = os.path.join(mdir, fname)
            if p not in candidate_paths:
                candidate_paths.append(p)

        last_err = None
        for p in candidate_paths:
            if os.path.exists(p):
                try:
                    os.remove(p)
                    deleted_any = True
                except Exception as e:
                    last_err = e

        # Remove cached thumbnail if present
        base_name = os.path.splitext(fname)[0]
        for tdir in (get_resource_path("assets/my_media/thumbnails"), get_user_writable_dir("my_media/thumbnails")):
            tpath = os.path.join(tdir, f"{base_name}.png")
            if os.path.exists(tpath):
                try:
                    os.remove(tpath)
                except Exception:
                    pass

        if deleted_any:
            self.reload_my_media_library()
            win = self.window()
            if hasattr(win, "show_toast"):
                win.show_toast("FILE DIHAPUS", f"{fname} berhasil dihapus dari My Media.", icon="🗑", toast_type="info")
            return True
        elif last_err is not None and confirm:
            QMessageBox.warning(self, "Gagal Menghapus File", f"Tidak dapat menghapus {fname}:\n{last_err}")
        return False

    def _get_favorites_path(self) -> str:
        pdir = get_user_writable_dir("presets")
        try:
            os.makedirs(pdir, exist_ok=True)
        except Exception:
            pass
        return os.path.join(pdir, "favorites.json")

    def _load_favorites_list(self) -> List[Dict]:
        fpath = self._get_favorites_path()
        if not os.path.exists(fpath):
            return []
        try:
            with open(fpath, "r", encoding="utf-8") as f:
                data = json.load(f)
                return data if isinstance(data, list) else []
        except Exception:
            return []

    def _save_favorites_list(self, items: List[Dict]):
        fpath = self._get_favorites_path()
        try:
            with open(fpath, "w", encoding="utf-8") as f:
                json.dump(items, f, indent=2)
        except Exception as e:
            print(f"[Favorites] Error saving favorites: {e}")

    def save_favorite_preset(self, clip: TimelineClipModel, custom_name: Optional[str] = None) -> bool:
        """Save a clip's complete styling/effects/font/color settings as a reusable Favorite Preset."""
        if clip is None:
            return False
        import uuid
        fav_id = str(uuid.uuid4())[:8]
        name = (custom_name or clip.title or "Preset").strip()
        cdict = clip.to_dict()
        cdict["title"] = name
        items = self._load_favorites_list()
        items.insert(0, {
            "id": fav_id,
            "name": name,
            "clip": cdict
        })
        self._save_favorites_list(items)
        self.reload_favorites_library()
        self.tab_widget.setCurrentWidget(self.tab_favorites)
        win = self.window()
        if hasattr(win, "show_toast"):
            win.show_toast("PRESET FAVORIT DISIMPAN", f"'{name}' ditambahkan ke tab ★ Favorit.", icon="★", toast_type="success")
        return True

    def _delete_favorite_preset(self, fav_id: str, confirm: bool = True) -> bool:
        items = self._load_favorites_list()
        target = next((it for it in items if it.get("id") == fav_id), None)
        if not target:
            return False
        if confirm:
            reply = QMessageBox.question(
                self,
                "Hapus Preset Favorit",
                f"Hapus preset favorit '{target.get('name', 'Preset')}'?",
                QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
                QMessageBox.StandardButton.No
            )
            if reply != QMessageBox.StandardButton.Yes:
                return False
        items = [it for it in items if it.get("id") != fav_id]
        self._save_favorites_list(items)
        self.reload_favorites_library()
        return True

    def reload_favorites_library(self):
        if self._selected_card in self.favorite_cards:
            self._selected_card = None
        for c in self.favorite_cards:
            c.setParent(None)
        self.favorite_cards.clear()

        items = self._load_favorites_list()
        row, col = 0, 0
        from ..core.frame_processor import FrameProcessor
        for it in items:
            fav_id = it.get("id", "")
            name = it.get("name", "Preset")
            cdict = it.get("clip", {})
            try:
                temp_clip = TimelineClipModel.from_dict(cdict)
                frame = FrameProcessor.sample_clip_visual(temp_clip, 0.35)
                if frame is not None:
                    thumb = cv_to_pixmap(cv2.resize(frame, (80, 60), interpolation=cv2.INTER_AREA))
                else:
                    thumb = cv_to_pixmap(ProceduralGenerator.generate_gradient(80, 60, temp_clip.color1, temp_clip.color2))
            except Exception:
                thumb = cv_to_pixmap(ProceduralGenerator.generate_gradient(80, 60))

            card = DraggableAssetCard(
                title=name,
                asset_type=cdict.get("asset_type", "procedural"),
                asset_path=cdict.get("asset_path", ""),
                badge_text="★FAV",
                thumbnail_pixmap=thumb,
                parent=self.container_fav,
                deletable=True,
                preset_clip=cdict,
                delete_key=fav_id
            )
            self._register_card(card)
            card.delete_requested.connect(self._delete_favorite_preset)
            self.favorite_cards.append(card)
            self.grid_fav.addWidget(card, row, col)
            col += 1
            if col >= 2:
                col = 0
                row += 1

    def _delete_custom_preset(self, preset_name: str, confirm: bool = True) -> bool:
        from ..core.project import CustomPresetManager
        if not preset_name:
            return False
        if confirm:
            reply = QMessageBox.question(
                self,
                "Hapus Preset Combo",
                f"Hapus preset combo '{preset_name}'?",
                QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
                QMessageBox.StandardButton.No,
            )
            if reply != QMessageBox.StandardButton.Yes:
                return False
        CustomPresetManager.delete_preset(preset_name)
        self.reload_custom_presets_library()
        return True

    def reload_custom_presets_library(self):
        from ..core.project import CustomPresetManager
        from ..core.frame_processor import FrameProcessor
        if self._selected_card in self.custom_preset_cards:
            self._selected_card = None
        for c in self.custom_preset_cards:
            c.setParent(None)
        self.custom_preset_cards.clear()

        items = CustomPresetManager.list_presets()
        row, col = 0, 0
        for p in items:
            pname = str(p.get("preset_name") or p.get("title") or "Preset")
            c_cnt = int(p.get("clip_count", len(p.get("clips", [])) if isinstance(p.get("clips"), list) else 1))
            badge_lbl = f"{c_cnt}X" if c_cnt > 1 else "COMBO"
            try:
                temp_clip = TimelineClipModel.from_dict(p)
                frame = FrameProcessor.sample_clip_visual(temp_clip, 0.35)
                if frame is not None:
                    thumb = cv_to_pixmap(cv2.resize(frame, (80, 60), interpolation=cv2.INTER_AREA))
                else:
                    thumb = cv_to_pixmap(ProceduralGenerator.generate_gradient(80, 60, temp_clip.color1, temp_clip.color2))
            except Exception:
                thumb = cv_to_pixmap(ProceduralGenerator.generate_gradient(80, 60))

            card = DraggableAssetCard(
                title=pname,
                asset_type=p.get("asset_type", "procedural"),
                asset_path=p.get("asset_path", ""),
                badge_text=badge_lbl,
                thumbnail_pixmap=thumb,
                parent=self.container_presets,
                deletable=True,
                preset_clip=p,
                delete_key=pname,
            )
            self._register_card(card)
            card.delete_requested.connect(self._delete_custom_preset)
            self.custom_preset_cards.append(card)
            self.grid_presets.addWidget(card, row, col)
            col += 1
            if col >= 2:
                col = 0
                row += 1

    def reload_animation_library(self):
        if self._selected_card in self.animation_cards:
            self._selected_card = None
        for c in self.animation_cards:
            c.setParent(None)
        self.animation_cards.clear()

        anim_dir = get_resource_path("assets/animations")
        thumb_dir = get_resource_path("assets/animations/thumbnails")
        if not os.path.exists(anim_dir):
            return

        files = [f for f in os.listdir(anim_dir) if f.lower().endswith((".mp4", ".gif", ".bin"))]
        files.sort()

        row, col = 0, 0

        def _append_anim_card(card: DraggableAssetCard):
            nonlocal row, col
            self._register_card(card)
            self.animation_cards.append(card)
            self.grid_anim.addWidget(card, row, col)
            col += 1
            if col >= 2:
                col = 0
                row += 1

        def _add_file_item(fn_item: str, item_title: str, thumb_name: str, item_atype: str):
            if fn_item not in files:
                return
            files.remove(fn_item)
            f_path = os.path.join(anim_dir, fn_item)
            t_path = os.path.join(thumb_dir, thumb_name)
            f_pix = QPixmap(t_path) if os.path.exists(t_path) else (QPixmap(f_path) if item_atype == "animation" else QPixmap())
            _append_anim_card(DraggableAssetCard(
                title=item_title,
                asset_type=item_atype,
                asset_path=f_path,
                badge_text="",
                thumbnail_pixmap=f_pix,
                parent=self.container_anim,
            ))

        # 1. TOP BRANDING: MixTrix Packs, Header & Logo paling atas
        brand_items = [
            ("Mixtrix-Neon-Pulse.mp4", "MixTrix Neon Pulse", "Mixtrix-Neon-Pulse.png", "video"),
            ("Mixtrix-Vortex-Sweep.mp4", "MixTrix Vortex Sweep", "Mixtrix-Vortex-Sweep.png", "video"),
            ("Mixtrix-Header-Sweep.gif", "MixTrix Header", "Mixtrix-Header-Sweep.png", "animation"),
            ("Mixtrix-Logo-Pulse.gif", "MixTrix Logo", "Mixtrix-Logo-Pulse.png", "animation"),
        ]
        for fn_item, item_title, thumb_name, item_atype in brand_items:
            _add_file_item(fn_item, item_title, thumb_name, item_atype)

        # 2. BASIC RUNNING PRESETS (Flash, Dots, Rainbow, Pulse, Rings, Plasma)
        basic_procedural = [
            ("Running Flash", "running_flash", ProceduralGenerator.generate_flash(width=200, height=200, speed=2.0, t=0.0)),
            ("Running Dots", "running_dots", ProceduralGenerator.generate_dots(width=200, height=200, speed=2.0, t=0.25)),
            ("Running Rainbow", "running_rainbow", ProceduralGenerator.generate_rainbow(width=200, height=200, phase=0.3)),
            ("Running Pulse", "running_pulse", ProceduralGenerator.generate_pulse(width=200, height=200, speed=2.0, t=0.25)),
            ("Expanding Rings", "expanding_rings", ProceduralGenerator.generate_expanding_rings(width=200, height=200, speed=2.0, t=0.25)),
            ("Plasma Wave", "plasma_wave", ProceduralGenerator.generate_plasma_wave(width=200, height=200, speed=2.0, t=0.25)),
            ("Calibrate", "anim_calibrate", ProceduralGenerator.generate_calibrate(width=200, height=200, speed=1.0, t=6.5, device_type="umbrella")),
        ]
        for p_title, p_path, p_img in basic_procedural:
            c_basic = DraggableAssetCard(
                title=p_title,
                asset_type="procedural",
                asset_path=p_path,
                badge_text="EDIT",
                thumbnail_pixmap=cv_to_pixmap(p_img),
                parent=self.container_anim,
                show_badge=True,
            )
            c_basic.setToolTip(f"{p_title} — Editable FX (Color 1/2, Palette, Speed, Strobe, Audio Reactive)")
            _append_anim_card(c_basic)

        # 3. EDITABLE GEOMETRIC & INTERACTIVE SHOCKWAVES (ditandai badge ✦ EDIT)
        editable_procedural = [
            ("Shockwave Kotak", "anim_geo_square", ProceduralGenerator.generate_geometric_shockwave(width=200, height=200, shape="square", color1=(0, 229, 255), color2=(168, 85, 247), speed=1.3, t=0.28, echo_count=4)),
            ("Shockwave Segitiga", "anim_geo_triangle", ProceduralGenerator.generate_geometric_shockwave(width=200, height=200, shape="triangle", color1=(240, 55, 215), color2=(0, 229, 255), speed=1.3, t=0.28, echo_count=4)),
            ("Shockwave Bulat", "anim_geo_circle", ProceduralGenerator.generate_geometric_shockwave(width=200, height=200, shape="circle", color1=(0, 229, 255), color2=(56, 189, 248), speed=1.3, t=0.28, echo_count=4)),
            ("Shockwave Hexagon", "anim_geo_hexagon", ProceduralGenerator.generate_geometric_shockwave(width=200, height=200, shape="hexagon", color1=(45, 245, 195), color2=(120, 85, 255), speed=1.3, t=0.28, echo_count=4)),
            ("Corner Laser X-Beam", "anim_laser_xbeam", ProceduralGenerator.generate_corner_laser_xbeam(width=200, height=200, color1=(255, 195, 30), color2=(0, 229, 255), speed=1.2, t=0.25, echo_count=4)),
            ("Interactive Touch Ripple", "anim_interactive_ripple", ProceduralGenerator.generate_interactive_ripple(width=200, height=200, shape="mixed", color1=(0, 229, 255), color2=(255, 65, 205), speed=1.2, t=0.28, echo_count=4, center_x=0.38, center_y=0.45)),
            ("Beat Geometric Reactor", "anim_beat_reactor", ProceduralGenerator.generate_beat_reactor(width=200, height=200, shape="triangle", color1=(0, 229, 255), color2=(213, 0, 249), speed=1.3, t=0.18, echo_count=4)),
        ]
        for p_title, p_path, p_img in editable_procedural:
            card_ed = DraggableAssetCard(
                title=p_title,
                asset_type="procedural",
                asset_path=p_path,
                badge_text="EDIT",
                thumbnail_pixmap=cv_to_pixmap(p_img),
                parent=self.container_anim,
                show_badge=True,
            )
            card_ed.setToolTip(f"{p_title} — Editable FX (Echo, Kemiringan, Random Tilt, Recolor, Speed)")
            _append_anim_card(card_ed)

        # 4. FEATURED SHOCKWAVE MP4 PACKS & OTHER BUILT-IN ANIMATIONS
        for ftitle, fname in FEATURED_MOTION_PACKS:
            if fname in ("Mixtrix-Neon-Pulse.mp4", "Mixtrix-Vortex-Sweep.mp4"):
                continue
            _add_file_item(fname, ftitle, os.path.splitext(fname)[0] + ".png", "video")

        other_procedural = [
            ("Ubur-ubur (Jellyfish)", "anim_jellyfish", ProceduralGenerator.generate_jellyfish(width=200, height=200, speed=1.5, t=0.25)),
            ("Butterfly (Kupu-kupu)", "anim_butterfly", ProceduralGenerator.generate_butterfly(width=200, height=200, speed=1.5, t=0.25)),
            ("Shockwave", "anim_shockwave", ProceduralGenerator.generate_shockwave(width=200, height=200, speed=1.5, t=0.25)),
            ("Explode", "anim_explode", ProceduralGenerator.generate_explode(width=200, height=200, speed=1.5, t=0.25)),
            ("Kaleido Vortex", "anim_kaleidoscope", ProceduralGenerator.generate_kaleidoscope(width=200, height=200, speed=1.5, t=0.35)),
            ("Kembang Api (Fireworks)", "anim_fireworks", ProceduralGenerator.generate_fireworks(width=200, height=200, speed=1.5, t=0.45)),
            ("Aurora Prisma Flow", "anim_aurora", ProceduralGenerator.generate_aurora(width=200, height=200, speed=1.5, t=0.35)),
            ("Laser Spiral DNA", "anim_spiral_dna", ProceduralGenerator.generate_spiral_dna(width=200, height=200, speed=1.5, t=0.35)),
            ("Spectrum Equalizer", "anim_equalizer", ProceduralGenerator.generate_equalizer(width=200, height=200, speed=1.5, t=0.35)),
            ("Hujan Meteor", "anim_meteor_rain", ProceduralGenerator.generate_meteor_rain(width=200, height=200, speed=1.5, t=0.35)),
        ]
        for p_title, p_path, p_img in other_procedural:
            c_oth = DraggableAssetCard(
                title=p_title,
                asset_type="procedural",
                asset_path=p_path,
                badge_text="EDIT",
                thumbnail_pixmap=cv_to_pixmap(p_img),
                parent=self.container_anim,
                show_badge=True,
            )
            c_oth.setToolTip(f"{p_title} — Editable FX (Color 1/2, Palette, Speed, Strobe, Audio Reactive)")
            _append_anim_card(c_oth)

        for fname in files:
            full_anim = os.path.join(anim_dir, fname)
            base_name = os.path.splitext(fname)[0]
            thumb_path = os.path.join(thumb_dir, base_name + ".png")

            pix = None
            if os.path.exists(thumb_path):
                pix = QPixmap(thumb_path)
            else:
                img = np.full((60, 80, 3), 30, dtype=np.uint8)
                pix = cv_to_pixmap(img)

            is_mp4 = fname.lower().endswith(".mp4")
            card = DraggableAssetCard(
                title=os.path.splitext(base_name)[0].replace("-", " "),
                asset_type="video" if is_mp4 else "animation",
                asset_path=full_anim,
                badge_text="",
                thumbnail_pixmap=pix,
                parent=self.container_anim
            )
            self._register_card(card)
            self.animation_cards.append(card)
            self.grid_anim.addWidget(card, row, col)
            col += 1
            if col >= 2:
                col = 0
                row += 1

    def _filter_images(self, text: str):
        query = text.strip().lower()
        for card in self.image_cards:
            visible = (query in card.title.lower()) or (query in card.asset_path.lower())
            card.setVisible(visible)

    def _filter_my_media(self, text: str):
        query = text.strip().lower()
        for card in self.my_media_cards:
            visible = (query in card.title.lower()) or (query in card.asset_path.lower())
            card.setVisible(visible)

    def _filter_animations(self, text: str):
        query = text.strip().lower()
        for card in self.animation_cards:
            visible = (query in card.title.lower()) or (query in card.asset_path.lower())
            card.setVisible(visible)

    def import_media_dialog(self, mode: str = "all"):
        filter_str = MEDIA_FILE_FILTER
        if mode == "image":
            filter_str = "Images (*.png *.jpg *.jpeg *.webp *.bmp);;All Files (*.*)"
        elif mode == "video":
            filter_str = "Videos (*.mp4 *.avi *.mov *.webm *.gif);;All Files (*.*)"

        from ..core.path_utils import get_last_dialog_dir, remember_dialog_dir
        cat = "image" if mode == "image" else ("video" if mode == "video" else "media")
        files, _ = QFileDialog.getOpenFileNames(
            self, "Import Media Files (Images / Videos / Animations)", get_last_dialog_dir(cat), filter_str
        )
        if files:
            remember_dialog_dir(files[0], cat)
            self.import_files(files)

    def import_image_dialog(self):
        self.import_media_dialog("image")

    def import_video_dialog(self):
        self.import_media_dialog("video")

    def import_animation_dialog(self):
        from ..core.path_utils import get_last_dialog_dir, remember_dialog_dir
        files, _ = QFileDialog.getOpenFileNames(
            self, "Import Animations", get_last_dialog_dir("media"), "Trisuka Animations (*.bin);;All Files (*.*)"
        )
        if files:
            remember_dialog_dir(files[0], "media")
            self.import_files(files)

    def import_files(self, file_paths: List[str]):
        import shutil
        media_dir = get_user_writable_dir("my_media")
        anim_dir = get_user_writable_dir("animations")
        thumb_dir = get_user_writable_dir("my_media/thumbnails")
        try:
            os.makedirs(media_dir, exist_ok=True)
            os.makedirs(anim_dir, exist_ok=True)
            os.makedirs(thumb_dir, exist_ok=True)
        except Exception:
            pass

        has_user_media = False
        has_anim = False
        imported_clips = []

        for f in file_paths:
            if not os.path.exists(f):
                continue
            ext = os.path.splitext(f)[1].lower()
            fname = os.path.basename(f)
            base_name = os.path.splitext(fname)[0]

            try:
                if ext == ".bin":
                    dest = os.path.join(anim_dir, fname)
                    if os.path.abspath(f) != os.path.abspath(dest):
                        shutil.copy2(f, dest)
                    has_anim = True
                    imported_clips.append(("animation", dest, fname))
                elif ext in (".png", ".jpg", ".jpeg", ".webp", ".bmp", ".gif", ".mp4", ".avi", ".mov", ".webm"):
                    dest = os.path.join(media_dir, fname)
                    if os.path.abspath(f) != os.path.abspath(dest):
                        shutil.copy2(f, dest)
                    has_user_media = True
                    is_vid = ext in (".mp4", ".avi", ".mov", ".webm", ".gif")
                    imported_clips.append(("video" if is_vid else "image", dest, fname))
                    if ext in (".mp4", ".avi", ".mov", ".webm"):
                        from ..core.frame_processor import FrameProcessor
                        FrameProcessor.prewarm_video_cache(dest)
            except Exception as e:
                print(f"[AssetLibrary] Error importing {f}: {e}")

        self.reload_my_media_library()
        self.reload_image_library()
        self.reload_animation_library()

        if has_user_media:
            self.tab_widget.setCurrentWidget(self.tab_my_media)
        elif has_anim:
            self.tab_widget.setCurrentWidget(self.tab_animation)

    def eventFilter(self, watched, event):
        if event.type() == QEvent.Type.DragEnter:
            if event.mimeData().hasUrls():
                event.acceptProposedAction()
                return True
        elif event.type() == QEvent.Type.DragMove:
            if event.mimeData().hasUrls():
                event.acceptProposedAction()
                return True
        elif event.type() == QEvent.Type.Drop:
            if event.mimeData().hasUrls():
                urls = event.mimeData().urls()
                file_paths = [u.toLocalFile() for u in urls if os.path.exists(u.toLocalFile())]
                if file_paths:
                    self.import_files(file_paths)
                    event.acceptProposedAction()
                return True
        return super().eventFilter(watched, event)

    def dragEnterEvent(self, event):
        if event.mimeData().hasUrls():
            event.acceptProposedAction()

    def dragMoveEvent(self, event):
        if event.mimeData().hasUrls():
            event.acceptProposedAction()
        else:
            event.ignore()

    def dropEvent(self, event):
        urls = event.mimeData().urls()
        file_paths = [u.toLocalFile() for u in urls if os.path.exists(u.toLocalFile())]
        if file_paths:
            self.import_files(file_paths)
            event.acceptProposedAction()
