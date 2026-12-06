"""
Timeline View Component for MixTrix Composer:
- Solid Unbroken Playhead Line (#00e5ff) running continuously across ruler, all tracks, and audio waveform
- Magnetic Snapping (~8-10px) to Markings, Playhead, and adjacent clip boundaries
- Multi-Clip Selection & Clipboard Operations (Select All, Copy, Paste, Delete)
- Interactive Marking/Cue System: Click to select (highlighted), drag to adjust, Delete/Backspace key to remove
- Interactive Audio Waveform: Click to select (highlight border), drag horizontally to offset/sync, Delete/Backspace key to remove
- Full support for Images, Videos, Procedural Presets, and .bin Animations
"""

import os
import json
import uuid
import math
import time
import bisect
from collections import OrderedDict
import numpy as np
from typing import List, Optional, Tuple, Dict, Any
from PySide6.QtWidgets import (
    QApplication, QWidget, QVBoxLayout, QHBoxLayout, QScrollArea, QFrame, QLabel,
    QPushButton, QMenu, QInputDialog, QMessageBox, QSizePolicy, QScrollBar
)
from PySide6.QtGui import (
    QPainter, QColor, QPen, QBrush, QFont, QFontMetrics, QPolygonF, QMouseEvent, QContextMenuEvent, QKeyEvent,
    QPainterPath, QLinearGradient, QImage, QPixmap, QWheelEvent, QInputDevice
)
from PySide6.QtCore import Qt, QRectF, QPointF, QPoint, QRect, QLineF, Signal, QEvent, QTimer

_CLIP_TEXT_FADE_PIX: Optional[QPixmap] = None
_ELIDED_TEXT_CACHE: Dict[Tuple[str, int], str] = {}
_CLIP_CARD_CACHE: "OrderedDict[tuple, QPixmap]" = OrderedDict()
_CLIP_CARD_CACHE_MAX: int = 256
_MARKER_SORT_CACHE: Dict[int, Tuple[int, float, float, List[float], List[Any]]] = {}


def _get_clip_text_fade_pixmap() -> QPixmap:
    global _CLIP_TEXT_FADE_PIX
    if _CLIP_TEXT_FADE_PIX is None:
        pix = QPixmap(136, 60)
        pix.fill(Qt.GlobalColor.transparent)
        p = QPainter(pix)
        grad = QLinearGradient(0.0, 0.0, 136.0, 0.0)
        grad.setColorAt(0.0, QColor(9, 11, 16, 185))
        grad.setColorAt(0.7, QColor(9, 11, 16, 110))
        grad.setColorAt(1.0, QColor(9, 11, 16, 0))
        p.fillRect(0, 0, 136, 60, QBrush(grad))
        p.end()
        _CLIP_TEXT_FADE_PIX = pix
    return _CLIP_TEXT_FADE_PIX


def _get_sorted_marker_index(markers: List[Any]) -> Tuple[List[float], List[Any]]:
    """O(1) cached sorted (times, markers) index for O(log N) binary-search viewport culling."""
    n = len(markers)
    if n == 0:
        return [], []
    key = id(markers)
    t_first = float(markers[0].time_sec)
    t_last = float(markers[-1].time_sec)
    cached = _MARKER_SORT_CACHE.get(key)
    if cached is not None and cached[0] == n and cached[1] == t_first and cached[2] == t_last:
        # Verify unsorted check skipped if first/last match in normal workflows
        return cached[3], cached[4]
    ordered = sorted(markers, key=lambda m: m.time_sec)
    times = [float(m.time_sec) for m in ordered]
    if len(_MARKER_SORT_CACHE) > 8:
        _MARKER_SORT_CACHE.clear()
    _MARKER_SORT_CACHE[key] = (n, t_first, t_last, times, ordered)
    return times, ordered

from ..core.project import TrisukaProject, TrackModel, TimelineClipModel, MarkerModel
from ..core.device_config import DeviceType, UmbrellaDeviceConfig, LeviwandDeviceConfig
from ..core.frame_processor import FrameProcessor
from ..core.path_utils import get_resource_path
from .timeline_toolbar import format_timestamp
from .blocking_track import StageBlockingTrackWidget

class PlayheadOverlayWidget(QWidget):
    """
    Transparent overlay placed directly over TimelineView.
    Renders a 100% solid, unbroken vertical Neon Cyan line (#00e5ff) from the top
    of the ruler through all track lanes and down through the audio waveform.
    """
    def __init__(self, timeline_view, parent=None):
        super().__init__(parent or timeline_view)
        self.tv = timeline_view
        self._drawn_playhead_px: Optional[int] = None
        self.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents, True)
        self.setStyleSheet("background: transparent;")

    def paintEvent(self, event):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, False)

        px = self.tv.ruler.time_to_x(self.tv.project.playhead_time)
        hw = self.tv.ruler.header_width
        w = self.width()
        h = self.height()

        ev_rect = event.rect()
        ev_left = max(hw, ev_rect.left() - 6)
        ev_right = min(w, ev_rect.right() + 6)

        # Prevent markers, guidelines, playhead, or drag ghosts from painting over the left header
        painter.setClipRect(QRectF(float(hw), 0.0, max(0.0, float(w - hw)), float(h)))

        # 1a. Blue Cue Markers (O(log N) binary search viewport/dirty-rect culled)
        markers = self.tv.project.markers
        if markers:
            sel_id = self.tv.ruler.selected_marker_id
            ruler = self.tv.ruler
            time_to_x = ruler.time_to_x
            m_times, m_objs = _get_sorted_marker_index(markers)
            t_view_lo = ruler.x_to_time(hw)
            t_view_hi = ruler.x_to_time(w)
            vis_count = max(0, bisect.bisect_right(m_times, t_view_hi) - bisect.bisect_left(m_times, t_view_lo))
            t_ev_lo = ruler.x_to_time(ev_left)
            t_ev_hi = ruler.x_to_time(ev_right)
            i_lo = bisect.bisect_left(m_times, t_ev_lo)
            i_hi = bisect.bisect_right(m_times, t_ev_hi)

            if i_hi > i_lo:
                dense = (vis_count > 40)
                pen_norm = QPen(
                    QColor(0, 168, 255, 110 if dense else 175),
                    1.0,
                    Qt.PenStyle.SolidLine if dense else Qt.PenStyle.DashDotLine,
                )
                pen_sel = QPen(QColor(0, 229, 255, 230), 1.5, Qt.PenStyle.DashDotLine)
                painter.setPen(pen_norm)
                last_x = -9999
                sel_xs = []
                for marker in m_objs[i_lo:i_hi]:
                    mx_i = int(time_to_x(marker.time_sec))
                    if marker.id == sel_id:
                        sel_xs.append(mx_i)
                        continue
                    if mx_i - last_x < 3:
                        continue
                    painter.drawLine(mx_i, 19, mx_i, h)
                    last_x = mx_i
                if sel_xs:
                    painter.setPen(pen_sel)
                    for mx_i in sel_xs:
                        painter.drawLine(mx_i, 19, mx_i, h)

        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)

        # 1a-2. Pink Range Boundaries (Visual vertical guide for Pink Render Slider)
        rx_s = self.tv.ruler.time_to_x(self.tv.project.start_range)
        rx_e = self.tv.ruler.time_to_x(self.tv.project.end_range)
        if (ev_left <= rx_s <= ev_right) or (ev_left <= rx_e <= ev_right):
            painter.setPen(QPen(QColor(213, 0, 249, 100), 1.0, Qt.PenStyle.DashLine))
            if ev_left <= rx_s <= ev_right:
                painter.drawLine(int(rx_s), 29, int(rx_s), h)
            if ev_left <= rx_e <= ev_right:
                painter.drawLine(int(rx_e), 29, int(rx_e), h)

        # 1b. Cursor Hover Guideline (Following mouse cursor on timeline)
        if getattr(self.tv, "cursor_guide_enabled", True) and getattr(self.tv, "cursor_hover_x", None) is not None and not getattr(self.tv, "is_floating_paste", False):
            cx = self.tv.cursor_hover_x
            is_snapped = getattr(self.tv, "cursor_hover_snapped", False)
            is_frame_zoom = (self.tv.ruler.pixels_per_second >= 240.0)
            badge_w = 76 if is_frame_zoom else 64
            badge_h = 16
            bx = max(float(hw) + 2.0, min(float(self.width() - badge_w - 4), cx - badge_w / 2.0))
            by = 2.0

            if (ev_left - 2) <= cx <= (ev_right + 2):
                # Slender dashed line (turns bright cyan when magnetically snapped to a clip/marker!)
                line_col = QColor(0, 229, 255, 210) if is_snapped else QColor(255, 255, 255, 130)
                painter.setPen(QPen(line_col, 1.2 if is_snapped else 1.0, Qt.PenStyle.DashLine))
                painter.drawLine(int(cx), 0, int(cx), self.height())

            if bx <= (ev_right + 2) and (bx + badge_w) >= (ev_left - 2):
                # Timestamp pill badge at top (switches to exact MM:SS:FF frame readout when zoomed in!)
                c_time = max(0.0, float(getattr(self.tv, "cursor_hover_time", 0.0)))
                hrs = int(c_time) // 3600
                mins = (int(c_time) % 3600) // 60
                if is_frame_zoom:
                    tot_f = int(round(c_time * 25.0))
                    sec_i = (tot_f // 25) % 60
                    frm_i = tot_f % 25
                    badge_str = f"{mins:02d}:{sec_i:02d}:{frm_i:02d}f"
                else:
                    secs = c_time % 60
                    badge_str = f"{hrs:02d}:{mins:02d}:{secs:04.1f}" if hrs > 0 else f"{mins:02d}:{secs:04.1f}"

                painter.setBrush(QColor(9, 14, 22, 225))
                painter.setPen(QPen(QColor(0, 229, 255), 1.0))
                painter.drawRoundedRect(QRectF(bx, by, badge_w, badge_h), 3, 3)
                painter.setPen(QColor(255, 255, 255))
                painter.setFont(QFont("JetBrains Mono", 8, QFont.Weight.Bold))
                painter.drawText(QRectF(bx, by, badge_w, badge_h), Qt.AlignmentFlag.AlignCenter, badge_str)

        # Beat Grid Markers (Automated Beat-Drop Detection, Culled to viewport/dirty-rect)
        if getattr(self.tv, "beat_grid_enabled", False) and getattr(self.tv, "beat_marker_times", None):
            painter.setPen(QPen(QColor(255, 170, 0, 95), 1.0, Qt.PenStyle.DashLine))
            b_times = self.tv.beat_marker_times
            b_i_lo = bisect.bisect_left(b_times, self.tv.ruler.x_to_time(ev_left))
            b_i_hi = bisect.bisect_right(b_times, self.tv.ruler.x_to_time(ev_right))
            for bt in b_times[b_i_lo:b_i_hi]:
                bx = self.tv.ruler.time_to_x(bt)
                painter.drawLine(int(bx), 24, int(bx), self.height())

        # 2. Solid unbroken cyan playhead line
        if px >= hw and (ev_left - 10 <= px <= ev_right + 10):
            self._drawn_playhead_px = int(px)
            # Glow effect
            glow_pen = QPen(QColor(0, 229, 255, 60), 4)
            painter.setPen(glow_pen)
            painter.drawLine(int(px), 0, int(px), self.height())

            core_pen = QPen(QColor(0, 229, 255), 2)
            painter.setPen(core_pen)
            painter.drawLine(int(px), 0, int(px), self.height())

            # Playhead Diamond needle cleanly inside Tier 1 (y = 0..15, well above Marker lane at y = 30..46)
            p_head = QPolygonF([
                QPointF(px, 0),
                QPointF(px + 7, 7),
                QPointF(px + 4, 15),
                QPointF(px - 4, 15),
                QPointF(px - 7, 7)
            ])
            painter.setBrush(QColor(0, 229, 255))
            painter.setPen(Qt.PenStyle.NoPen)
            painter.drawPolygon(p_head)

        # 3. Render Drag & Drop from Library/Explorer Ghost Preview (Requirement: Like Floating Paste)
        if getattr(self.tv, "drag_hover_pos", None) is not None and getattr(self.tv, "drag_active", False):
            try:
                dpos = self.tv.drag_hover_pos
                target_lane = getattr(self.tv, "drag_target_lane", None) or (self.tv.track_lane_widgets[0] if self.tv.track_lane_widgets else None)
                click_time = max(0.0, self.tv.ruler.x_to_time(dpos.x()))
                is_snapped = False
                if target_lane and getattr(self.tv, "magnet_enabled", True):
                    snapped_time = target_lane._get_snap_target(click_time, snap_px=14.0)
                    if abs(snapped_time - click_time) > 1e-4:
                        is_snapped = True
                        click_time = snapped_time

                gx = max(float(hw), float(self.tv.ruler.time_to_x(click_time)))
                guide_color = QColor(0, 230, 118, 255) if is_snapped else QColor(0, 229, 255, 240)
                glow_color = QColor(0, 230, 118, 80) if is_snapped else QColor(0, 229, 255, 60)

                # Outer glow
                painter.setPen(QPen(glow_color, 4))
                painter.drawLine(int(gx), 0, int(gx), self.height())

                # Core vertical guideline
                painter.setPen(QPen(guide_color, 1.5, Qt.PenStyle.SolidLine))
                painter.drawLine(int(gx), 0, int(gx), self.height())

                # Top alignment diamond notch
                drag_notch = QPolygonF([
                    QPointF(gx, 0),
                    QPointF(gx + 6, 6),
                    QPointF(gx, 12),
                    QPointF(gx - 6, 6)
                ])
                painter.setBrush(guide_color)
                painter.setPen(Qt.PenStyle.NoPen)
                painter.drawPolygon(drag_notch)
                painter.setBrush(Qt.BrushStyle.NoBrush)

                # Target track bounds
                if target_lane and target_lane.isVisible():
                    lane_tl = self.mapFromGlobal(target_lane.mapToGlobal(QPoint(0, 0)))
                    gy = float(lane_tl.y()) + 2.0
                    gh = max(24.0, float(target_lane.height()) - 4.0)
                else:
                    gy = float(dpos.y()) - 26.0
                    gh = 52.0

                # Target track horizontal line
                painter.setPen(QPen(QColor(255, 255, 255, 80), 1.0, Qt.PenStyle.DashLine))
                painter.drawLine(int(hw), int(gy), self.width(), int(gy))

                # Dragged Asset Data
                asset_data = getattr(self.tv, "drag_asset_data", None) or {}
                c_dur = float(asset_data.get("duration", 5.0))
                gw = max(40.0, c_dur * self.tv.ruler.pixels_per_second)
                ghost_rect = QRectF(gx, gy, gw, gh)

                painter.save()
                try:
                    ghost_path = QPainterPath()
                    ghost_path.addRoundedRect(ghost_rect, 6, 6)
                    painter.setClipPath(ghost_path)

                    painter.fillRect(ghost_rect, QColor(10, 14, 22, 210))

                    # Render drag ghost thumbnail safely without disk I/O or unbounded loops
                    thumb = None
                    try:
                        from .asset_library import DraggableAssetCard
                        active_card = getattr(DraggableAssetCard, "_active_drag_card", None)
                        if active_card and hasattr(active_card, "thumbnail_pixmap"):
                            thumb = active_card.thumbnail_pixmap
                    except Exception:
                        thumb = None

                    if thumb is None or thumb.isNull():
                        try:
                            temp_clip = TimelineClipModel(
                                title=asset_data.get("title", "Materi"),
                                asset_type=asset_data.get("asset_type", "image"),
                                asset_path=asset_data.get("asset_path", ""),
                                start_time=click_time,
                                duration=c_dur
                            )
                            thumb = get_clip_thumbnail(temp_clip)
                        except Exception:
                            thumb = None

                    if thumb and not thumb.isNull() and int(gh) > 4:
                        painter.setOpacity(0.85)
                        thumb_w = min(gw, 120.0)
                        painter.drawPixmap(QRectF(gx, gy, thumb_w, gh).toRect(), thumb, thumb.rect())
                        painter.setOpacity(1.0)

                    # Subtle text gradient
                    badge_w = max(10.0, min(gw, 160.0))
                    grad = QLinearGradient(ghost_rect.left(), ghost_rect.top(), ghost_rect.left() + badge_w, ghost_rect.top())
                    grad.setColorAt(0.0, QColor(9, 11, 16, 210))
                    grad.setColorAt(0.7, QColor(9, 11, 16, 120))
                    grad.setColorAt(1.0, QColor(9, 11, 16, 0))
                    painter.fillRect(QRectF(ghost_rect.left(), ghost_rect.top(), badge_w, ghost_rect.height()), QBrush(grad))
                except Exception:
                    pass
                finally:
                    painter.restore()

                # Dashed Border (Neon Green #00e676 when snapped, Neon Cyan #00e5ff otherwise)
                dash_color = QColor(0, 230, 118) if is_snapped else QColor(0, 229, 255)
                painter.setPen(QPen(dash_color, 2, Qt.PenStyle.DashLine))
                painter.setBrush(Qt.BrushStyle.NoBrush)
                painter.drawRoundedRect(ghost_rect, 6, 6)

                # Info badge inside ghost
                painter.setPen(QColor(255, 255, 255))
                painter.setFont(QFont("Inter", 8, QFont.Weight.Bold))
                clip_title = asset_data.get("title", "Materi")
                magnet_tag = " [MAGNET]" if is_snapped else ""
                painter.drawText(int(gx) + 8, int(gy) + 20, f"[TARUH] {clip_title}{magnet_tag}")

                painter.setPen(dash_color)
                painter.setFont(QFont("JetBrains Mono", 8, QFont.Weight.Bold))
                painter.drawText(int(gx) + 8, int(gy) + 36, f"{c_dur:.1f}s • Lepas untuk taruh")
            except Exception:
                pass

        # 4. Render Floating Ghost Clip during Placement / Duration Mode (Turn 31)
        if getattr(self.tv, "is_floating_paste", False) and getattr(self.tv, "floating_clips_data", None):
            from PySide6.QtGui import QCursor
            mpos = self.tv.floating_mouse_pos or QCursor.pos()
            local_mpos = self.mapFromGlobal(mpos)
            target_lane = getattr(self.tv, "floating_target_lane", None) or (self.tv.track_lane_widgets[0] if self.tv.track_lane_widgets else None)
            cd0 = self.tv.floating_clips_data[0]
            clip_title = cd0.get("title", "Materi")
            is_duration_phase = (getattr(self.tv, "floating_phase", "position") == "duration")

            if target_lane and target_lane.isVisible():
                lane_tl = self.mapFromGlobal(target_lane.mapToGlobal(QPoint(0, 0)))
                gy = float(lane_tl.y()) + 2.0
                gh = float(target_lane.height()) - 4.0
            else:
                gy = float(local_mpos.y()) - 26.0
                gh = 52.0

            if not is_duration_phase:
                # --- PHASE 1: Positioning the start point (marking depan) ---
                click_time = max(0.0, self.tv.ruler.x_to_time(local_mpos.x()))
                is_snapped = False
                if target_lane and getattr(self.tv, "magnet_enabled", True):
                    snapped_time = target_lane._get_snap_target(click_time, snap_px=14.0)
                    if abs(snapped_time - click_time) > 1e-4:
                        is_snapped = True
                        click_time = snapped_time

                gx = max(float(hw), float(self.tv.ruler.time_to_x(click_time)))
                fixed_mode = getattr(self.tv, "floating_fixed_duration", True)
                clips_list = self.tv.floating_clips_data

                if fixed_mode:
                    preview_dur = max(0.1, float(cd0.get("duration", 5.0)))
                else:
                    avail_space = 5.0
                    if target_lane and hasattr(target_lane, "track"):
                        fut = [c.start_time - click_time for c in target_lane.track.clips if c.start_time > click_time]
                        if fut:
                            avail_space = min(fut)
                    preview_dur = max(0.4, min(float(cd0.get("duration", 5.0)), avail_space))
                gw = max(24.0, preview_dur * self.tv.ruler.pixels_per_second)

                guide_color = QColor(0, 230, 118, 255) if is_snapped else QColor(0, 229, 255, 255)
                glow_color = QColor(0, 230, 118, 120) if is_snapped else QColor(0, 229, 255, 100)

                # Vertical guideline for front edge (marking depan)
                painter.setPen(QPen(glow_color, 4))
                painter.drawLine(int(gx), 0, int(gx), self.height())
                painter.setPen(QPen(guide_color, 2.0, Qt.PenStyle.SolidLine))
                painter.drawLine(int(gx), 0, int(gx), self.height())

                # Diamond notches
                notch_pts = QPolygonF([QPointF(gx, 0), QPointF(gx + 6, 7), QPointF(gx, 14), QPointF(gx - 6, 7)])
                painter.setBrush(guide_color)
                painter.setPen(Qt.PenStyle.NoPen)
                painter.drawPolygon(notch_pts)

                lane_notch = QPolygonF([QPointF(gx, gy), QPointF(gx + 6, gy + 6), QPointF(gx, gy + 12), QPointF(gx - 6, gy + 6)])
                painter.drawPolygon(lane_notch)

                if fixed_mode and len(clips_list) > 1:
                    min_st = min(float(c.get("start_time", 0.0)) for c in clips_list)
                    lanes = getattr(self.tv, "track_lane_widgets", [])
                    base_idx = lanes.index(target_lane) if (target_lane in lanes) else 0
                    num_lanes = len(lanes)
                    dash_pen = QPen(guide_color, 2, Qt.PenStyle.DashLine)
                    used_lane_indices = set()
                    for idx_c, cd_item in enumerate(clips_list):
                        rel_t = float(cd_item.get("start_time", 0.0)) - min_st
                        item_dur = max(0.08, float(cd_item.get("duration", 5.0)))
                        t_off = int(cd_item.get("_track_offset", 0))
                        dst_idx = max(0, min(num_lanes - 1, base_idx + t_off)) if num_lanes > 0 else 0
                        dst_lane = lanes[dst_idx] if num_lanes > 0 else target_lane
                        used_lane_indices.add(dst_idx)
                        iy = float(dst_lane.mapTo(self.tv, QPoint(0, 0)).y()) + 3.0 if dst_lane else gy
                        ih = max(16.0, float(dst_lane.height()) - 6.0) if dst_lane else gh
                        ix = max(float(hw), float(self.tv.ruler.time_to_x(click_time + rel_t)))
                        iw = max(16.0, item_dur * self.tv.ruler.pixels_per_second)
                        irect = QRectF(ix, iy, iw, ih)

                        painter.save()
                        ipath = QPainterPath()
                        ipath.addRoundedRect(irect, 6, 6)
                        painter.setClipPath(ipath)
                        painter.fillRect(irect, QColor(10, 14, 22, 210))
                        try:
                            temp_c = TimelineClipModel.from_dict(cd_item)
                            thumb = get_clip_thumbnail(temp_c)
                            if thumb and not thumb.isNull():
                                sc_t = thumb.scaledToHeight(int(ih), Qt.TransformationMode.SmoothTransformation)
                                tw = max(16, sc_t.width())
                                th = sc_t.height()
                                tx = ix
                                painter.setOpacity(0.80)
                                while tx < ix + iw:
                                    painter.drawPixmap(int(tx), int(iy + (ih - th) / 2.0), sc_t)
                                    tx += tw
                                painter.setOpacity(1.0)
                        except Exception:
                            pass
                        painter.restore()

                        painter.setPen(dash_pen)
                        painter.setBrush(Qt.BrushStyle.NoBrush)
                        painter.drawRoundedRect(irect, 6, 6)
                        if iw >= 52:
                            painter.setPen(QColor(255, 255, 255))
                            painter.setFont(QFont("Inter", 8, QFont.Weight.Bold))
                            ty_txt = int(iy + ih * 0.5 + 4) if ih < 36 else int(iy + 18)
                            painter.drawText(int(ix) + 6, ty_txt, f"{cd_item.get('title', 'Materi')} ({item_dur:.1f}s)")
                    painter.setPen(guide_color)
                    painter.setFont(QFont("JetBrains Mono", 8, QFont.Weight.Bold))
                    dev_info = f" lintas {len(used_lane_indices)} device" if len(used_lane_indices) > 1 else ""
                    painter.drawText(int(gx) + 6, max(16, int(gy) - 4), f"Tempel {len(clips_list)} Klip{dev_info} • Klik 1x • Esc batal")
                else:
                    ghost_rect = QRectF(gx, gy, gw, gh)
                    painter.save()
                    ghost_path = QPainterPath()
                    ghost_path.addRoundedRect(ghost_rect, 6, 6)
                    painter.setClipPath(ghost_path)
                    painter.fillRect(ghost_rect, QColor(10, 14, 22, 210))

                    try:
                        temp_clip = TimelineClipModel.from_dict(cd0)
                        thumb = get_clip_thumbnail(temp_clip)
                        if thumb and not thumb.isNull():
                            scaled_thumb = thumb.scaledToHeight(int(gh), Qt.TransformationMode.SmoothTransformation)
                            tw = max(16, scaled_thumb.width())
                            th = scaled_thumb.height()
                            tx = gx
                            painter.setOpacity(0.85)
                            while tx < gx + gw:
                                painter.drawPixmap(int(tx), int(gy + (gh - th) / 2.0), scaled_thumb)
                                tx += tw
                            painter.setOpacity(1.0)
                    except Exception:
                        pass

                    badge_w = min(gw, 160.0)
                    grad = QLinearGradient(ghost_rect.left(), ghost_rect.top(), ghost_rect.left() + badge_w, ghost_rect.top())
                    grad.setColorAt(0.0, QColor(9, 11, 16, 210))
                    grad.setColorAt(0.7, QColor(9, 11, 16, 120))
                    grad.setColorAt(1.0, QColor(9, 11, 16, 0))
                    painter.fillRect(QRectF(ghost_rect.left(), ghost_rect.top(), badge_w, ghost_rect.height()), QBrush(grad))
                    painter.restore()

                    dash_pen = QPen(guide_color, 2, Qt.PenStyle.DashLine)
                    painter.setPen(dash_pen)
                    painter.setBrush(Qt.BrushStyle.NoBrush)
                    painter.drawRoundedRect(ghost_rect, 6, 6)

                    magnet_tag = " [MAGNET]" if is_snapped else ""
                    painter.setFont(QFont("Inter", 8, QFont.Weight.Bold))
                    painter.setPen(QColor(255, 255, 255))
                    if fixed_mode:
                        painter.drawText(int(gx) + 8, int(gy) + 20, f"[TEMPEL] {clip_title} ({preview_dur:.2f}s){magnet_tag}")
                        painter.setPen(guide_color)
                        painter.setFont(QFont("JetBrains Mono", 8, QFont.Weight.Bold))
                        painter.drawText(int(gx) + 8, int(gy) + 36, "Klik 1x untuk tempel durasi tetap • Esc batal")
                    else:
                        painter.drawText(int(gx) + 8, int(gy) + 20, f"[POSISI AWAL] {clip_title}{magnet_tag}")
                        painter.setPen(guide_color)
                        painter.setFont(QFont("JetBrains Mono", 8, QFont.Weight.Bold))
                        painter.drawText(int(gx) + 8, int(gy) + 36, "Klik 1x untuk kunci awal materi • Esc batal")

            else:
                # --- PHASE 2: Adjusting duration following the cursor (Turn 31) ---
                start_t = getattr(self.tv, "floating_start_time", 0.0)
                dur = getattr(self.tv, "floating_duration", 1.0)
                end_t = start_t + dur
                gx_start = max(float(hw), float(self.tv.ruler.time_to_x(start_t)))
                gx_end = max(float(hw), float(self.tv.ruler.time_to_x(end_t)))
                gw = max(16.0, gx_end - gx_start)
                ghost_rect = QRectF(gx_start, gy, gw, gh)

                # Check for overlap with existing clips on target track
                overlaps = []
                if target_lane and hasattr(target_lane, "track"):
                    for c in target_lane.track.clips:
                        if c.start_time < end_t and c.end_time > start_t:
                            overlaps.append(c)

                # Draw red warning overlay on covered sections of existing clips (DO NOT delete yet!)
                for c in overlaps:
                    ov_s = max(c.start_time, start_t)
                    ov_e = min(c.end_time, end_t)
                    ox1 = max(float(hw), float(self.tv.ruler.time_to_x(ov_s)))
                    ox2 = max(float(hw), float(self.tv.ruler.time_to_x(ov_e)))
                    ow = max(4.0, ox2 - ox1)
                    ov_rect = QRectF(ox1, gy, ow, gh)

                    painter.save()
                    painter.fillRect(ov_rect, QColor(255, 23, 68, 120))
                    painter.setPen(QPen(QColor(255, 23, 68, 230), 1.5, Qt.PenStyle.DashLine))
                    painter.drawRect(ov_rect)
                    painter.setPen(QColor(255, 255, 255))
                    painter.setFont(QFont("JetBrains Mono", 8, QFont.Weight.Bold))
                    painter.drawText(ov_rect, Qt.AlignmentFlag.AlignCenter, "AKAN DIPOTONG")
                    painter.restore()

                # Start vertical line (Solid Cyan)
                painter.setPen(QPen(QColor(0, 229, 255, 120), 4))
                painter.drawLine(int(gx_start), int(gy), int(gx_start), int(gy + gh))
                painter.setPen(QPen(QColor(0, 229, 255), 2.0))
                painter.drawLine(int(gx_start), int(gy), int(gx_start), int(gy + gh))

                start_notch = QPolygonF([QPointF(gx_start, gy), QPointF(gx_start + 6, gy + 6), QPointF(gx_start, gy + 12), QPointF(gx_start - 6, gy + 6)])
                painter.setBrush(QColor(0, 229, 255))
                painter.setPen(Qt.PenStyle.NoPen)
                painter.drawPolygon(start_notch)

                # End vertical guideline following the cursor
                end_color = QColor(255, 145, 0) if overlaps else QColor(0, 229, 255)
                end_glow = QColor(255, 145, 0, 100) if overlaps else QColor(0, 229, 255, 100)
                painter.setPen(QPen(end_glow, 4))
                painter.drawLine(int(gx_end), 0, int(gx_end), self.height())
                painter.setPen(QPen(end_color, 2.0, Qt.PenStyle.SolidLine))
                painter.drawLine(int(gx_end), 0, int(gx_end), self.height())

                end_notch = QPolygonF([QPointF(gx_end, 0), QPointF(gx_end + 6, 7), QPointF(gx_end, 14), QPointF(gx_end - 6, 7)])
                painter.setBrush(end_color)
                painter.setPen(Qt.PenStyle.NoPen)
                painter.drawPolygon(end_notch)

                lane_end_notch = QPolygonF([QPointF(gx_end, gy), QPointF(gx_end + 6, gy + 6), QPointF(gx_end, gy + 12), QPointF(gx_end - 6, gy + 6)])
                painter.drawPolygon(lane_end_notch)

                # Ghost background and material thumbnails across ALL spanned devices (Phase 2 multi-device!)
                span_lanes = getattr(self.tv, "floating_target_lanes", None) or ([target_lane] if target_lane else [])
                for extra_ln in span_lanes:
                    if extra_ln is target_lane or extra_ln is None:
                        continue
                    ey = float(extra_ln.mapTo(self.tv, QPoint(0, 0)).y()) + 3.0
                    eh = float(extra_ln.height()) - 6.0
                    er = QRectF(gx_start, ey, gw, eh)
                    painter.fillRect(er, QColor(0, 229, 255, 55))
                    painter.setPen(QPen(QColor(0, 229, 255, 220), 1.5, Qt.PenStyle.DashLine))
                    painter.drawRoundedRect(er, 5, 5)
                    painter.setPen(QColor(255, 255, 255))
                    painter.setFont(QFont("Inter", 8, QFont.Weight.Bold))
                    painter.drawText(int(gx_start) + 6, int(ey + eh * 0.5 + 4), f"+ {clip_title} ({dur:.1f}s)")

                painter.save()
                ghost_path = QPainterPath()
                ghost_path.addRoundedRect(ghost_rect, 6, 6)
                painter.setClipPath(ghost_path)
                painter.fillRect(ghost_rect, QColor(10, 14, 22, 210))

                try:
                    temp_clip = TimelineClipModel.from_dict(cd0)
                    thumb = get_clip_thumbnail(temp_clip)
                    if thumb and not thumb.isNull():
                        scaled_thumb = thumb.scaledToHeight(int(gh), Qt.TransformationMode.SmoothTransformation)
                        tw = max(16, scaled_thumb.width())
                        th = scaled_thumb.height()
                        tx = gx_start
                        painter.setOpacity(0.85)
                        while tx < gx_start + gw:
                            painter.drawPixmap(int(tx), int(gy + (gh - th) / 2.0), scaled_thumb)
                            tx += tw
                        painter.setOpacity(1.0)
                except Exception:
                    pass

                badge_w = min(gw, 180.0)
                grad = QLinearGradient(ghost_rect.left(), ghost_rect.top(), ghost_rect.left() + badge_w, ghost_rect.top())
                grad.setColorAt(0.0, QColor(9, 11, 16, 210))
                grad.setColorAt(0.7, QColor(9, 11, 16, 120))
                grad.setColorAt(1.0, QColor(9, 11, 16, 0))
                painter.fillRect(QRectF(ghost_rect.left(), ghost_rect.top(), badge_w, ghost_rect.height()), QBrush(grad))
                painter.restore()

                dash_pen = QPen(end_color, 2, Qt.PenStyle.DashLine)
                painter.setPen(dash_pen)
                painter.setBrush(Qt.BrushStyle.NoBrush)
                painter.drawRoundedRect(ghost_rect, 6, 6)

                painter.setFont(QFont("Inter", 8, QFont.Weight.Bold))
                painter.setPen(QColor(255, 255, 255))
                if overlaps:
                    painter.drawText(int(gx_start) + 8, int(gy) + 20, f"[DURASI: {dur:.2f}s] ⚠ Menimpa {len(overlaps)} materi di depan")
                    painter.setPen(QColor(255, 145, 0))
                    painter.setFont(QFont("JetBrains Mono", 8, QFont.Weight.Bold))
                    painter.drawText(int(gx_start) + 8, int(gy) + 36, "Klik 1x untuk potong materi tertutup & terapkan (Esc batal)")
                else:
                    painter.drawText(int(gx_start) + 8, int(gy) + 20, f"[DURASI: {dur:.2f}s] {clip_title}")
                    painter.setPen(end_color)
                    painter.setFont(QFont("JetBrains Mono", 8, QFont.Weight.Bold))
                    painter.drawText(int(gx_start) + 8, int(gy) + 36, "Klik 1x untuk terapkan durasi (Esc batal)")

        # 5. Render Rubberband / Marquee Selection Box (Transparent with thin border)
        if getattr(self.tv, "rubberband_rect", None):
            r = self.tv.rubberband_rect
            top_left = self.mapFromGlobal(r.topLeft())
            bottom_right = self.mapFromGlobal(r.bottomRight())
            local_r = QRectF(top_left, bottom_right).normalized()
            painter.setBrush(Qt.BrushStyle.NoBrush)
            painter.setPen(QPen(QColor(0, 229, 255, 230), 1.0, Qt.PenStyle.SolidLine))
            painter.drawRect(local_r)


_CLIP_THUMB_CACHE: Dict[str, QPixmap] = {}

def find_asset_file(path: str) -> str:
    """Robustly locates media/animation files across development and frozen directories with space/dash tolerance."""
    if not path:
        return ""
    if os.path.isabs(path) and os.path.exists(path):
        return path
    cand = get_resource_path(path)
    if os.path.exists(cand):
        return cand
    fname = os.path.basename(path)
    name_no_ext, ext = os.path.splitext(fname)
    variants = [
        fname,
        f"{name_no_ext.replace(' ', '-')}{ext}",
        f"{name_no_ext.replace('-', ' ')}{ext}",
        f"{name_no_ext.replace(' ', '_')}{ext}",
    ]
    for sub in ("assets/animations", "assets/library", "assets/my_media", "assets/animations/thumbnails", "assets/library/thumbnails", "assets/my_media/thumbnails"):
        for v in variants:
            c = get_resource_path(os.path.join(sub, v))
            if os.path.exists(c):
                return c
    return ""

def get_clip_thumbnail(clip: TimelineClipModel) -> Optional[QPixmap]:
    c1 = getattr(clip, "color1", (0, 229, 255))
    c2 = getattr(clip, "color2", (213, 0, 249))
    geo_sig = ""
    if clip.asset_type == "procedural":
        geo_sig = (
            f":{getattr(clip, 'geo_shape', '')}:{getattr(clip, 'geo_echo', 4)}:"
            f"{round(float(getattr(clip, 'geo_tilt', 0.0) or 0.0), 1)}:"
            f"{int(bool(getattr(clip, 'geo_random_tilt', False)))}:"
            f"{round(float(getattr(clip, 'geo_center_x', 0.5)), 2)}:"
            f"{round(float(getattr(clip, 'geo_center_y', 0.5)), 2)}"
        )
    cache_key = f"{clip.asset_type}:{clip.asset_path}:{clip.title}:{c1}:{c2}{geo_sig}"
    if cache_key in _CLIP_THUMB_CACHE:
        return _CLIP_THUMB_CACHE[cache_key]
    if len(_CLIP_THUMB_CACHE) > 512:
        _CLIP_THUMB_CACHE.clear()

    pix: Optional[QPixmap] = None
    try:
        from ..core.procedural_generator import ProceduralGenerator
        found_path = find_asset_file(clip.asset_path)
        base = os.path.splitext(os.path.basename(clip.asset_path or clip.title))[0]
        base_variants = [
            base,
            base.replace(" ", "-"),
            base.replace("-", " "),
            base.replace(" ", "_"),
        ]

        if clip.asset_type == "image":
            if found_path and os.path.exists(found_path) and found_path.lower().endswith(('.png', '.jpg', '.jpeg', '.webp', '.bmp')):
                pix = QPixmap(found_path)
            else:
                for bv in base_variants:
                    for sub in ("assets/library/thumbnails", "assets/my_media/thumbnails", "assets/library", "assets/my_media"):
                        t_cand = get_resource_path(os.path.join(sub, f"{bv}.png"))
                        if os.path.exists(t_cand):
                            pix = QPixmap(t_cand)
                            break
                    if pix and not pix.isNull():
                        break

        elif clip.asset_type == "animation":
            for bv in base_variants:
                t_candidates = [
                    os.path.join(os.path.dirname(found_path), "thumbnails", f"{bv}.png") if found_path else "",
                    get_resource_path(os.path.join("assets/animations/thumbnails", f"{bv}.png")),
                    get_resource_path(os.path.join("assets/library/thumbnails", f"{bv}.png")),
                    get_resource_path(os.path.join("assets/animations", f"{bv}.png")),
                    get_resource_path(os.path.join("assets/library", f"{bv}.png")),
                ]
                for tc in t_candidates:
                    if tc and os.path.exists(tc):
                        pix = QPixmap(tc)
                        break
                if pix and not pix.isNull():
                    break

            if (pix is None or pix.isNull()) and found_path:
                for sample_t in (0.5, 0.0, 1.0):
                    arr = FrameProcessor.read_animation_frame(found_path, sample_t)
                    if arr is not None and np.max(arr) > 10:
                        arr = np.ascontiguousarray(arr)
                        h, w = arr.shape[:2]
                        qimg = QImage(arr.tobytes(), w, h, 3 * w, QImage.Format.Format_RGB888).copy()
                        pix = QPixmap.fromImage(qimg)
                        break

        elif clip.asset_type == "video":
            for bv in base_variants:
                t_candidates = [
                    os.path.join(os.path.dirname(found_path), "thumbnails", f"{bv}.png") if found_path else "",
                    get_resource_path(os.path.join("assets/my_media/thumbnails", f"{bv}.png")),
                    get_resource_path(os.path.join("assets/library/thumbnails", f"{bv}.png")),
                    get_resource_path(os.path.join("assets/my_media", f"{bv}.png")),
                    get_resource_path(os.path.join("assets/library", f"{bv}.png")),
                ]
                for tc in t_candidates:
                    if tc and os.path.exists(tc):
                        pix = QPixmap(tc)
                        break
                if pix and not pix.isNull():
                    break

            if (pix is None or pix.isNull()) and found_path:
                for sample_t in (0.5, 0.0, 1.0):
                    arr = FrameProcessor.read_video_frame(found_path, sample_t)
                    if arr is not None and np.max(arr) > 10:
                        h, w = arr.shape[:2]
                        qimg = QImage(arr.data, w, h, 3 * w, QImage.Format.Format_RGB888)
                        pix = QPixmap.fromImage(qimg)
                        break

        elif clip.asset_type in ("text", "txt") or (clip.asset_path and "text" in clip.asset_path.lower()):
            arr = ProceduralGenerator.generate_text_thumbnail()
            h, w = arr.shape[:2]
            qimg = QImage(arr.data, w, h, 3 * w, QImage.Format.Format_RGB888)
            pix = QPixmap.fromImage(qimg)

        elif clip.asset_type in ("procedural", "transition"):
            p_path = (clip.asset_path or clip.title or "").lower()
            spd = getattr(clip, "speed", 1.0)
            if "fade_in" in p_path:
                arr = ProceduralGenerator.generate_fade_in_thumbnail()
            elif "fade_out" in p_path:
                arr = ProceduralGenerator.generate_fade_out_thumbnail()
            elif "crossfade" in p_path:
                arr = ProceduralGenerator.generate_crossfade_thumbnail()
            elif "rainbow" in p_path:
                arr = ProceduralGenerator.generate_rainbow(width=104, height=52, phase=0.3)
            elif "gradient" in p_path:
                arr = ProceduralGenerator.generate_gradient(width=104, height=52, color1=c1, color2=c2)
            elif "flash" in p_path:
                arr = ProceduralGenerator.generate_flash(width=104, height=52, color=c1, color2=c2, speed=spd, t=0.0)
            elif "dots" in p_path:
                arr = ProceduralGenerator.generate_dots(width=104, height=52, color=c1, speed=spd, t=0.25)
            elif "pulse" in p_path:
                arr = ProceduralGenerator.generate_pulse(width=104, height=52, color=c1, speed=spd, t=0.25)
            elif "ring" in p_path:
                arr = ProceduralGenerator.generate_expanding_rings(width=104, height=52, color=c1, color2=c2, speed=spd, t=0.25)
            elif "plasma" in p_path:
                arr = ProceduralGenerator.generate_plasma_wave(width=104, height=52, color1=c1, color2=c2, speed=spd, t=0.25)
            elif "jellyfish" in p_path or "ubur" in p_path:
                raw_j = ProceduralGenerator.generate_jellyfish(speed=spd, t=0.25)
                arr = FrameProcessor.recolor_frame(raw_j, c1, c2) if getattr(clip, "recolor_enabled", False) else raw_j
            elif "butterfly" in p_path or "kupu" in p_path:
                raw_b = ProceduralGenerator.generate_butterfly(speed=spd, t=0.25)
                arr = FrameProcessor.recolor_frame(raw_b, c1, c2) if getattr(clip, "recolor_enabled", False) else raw_b
            elif any(k in p_path for k in ("geo_square", "geo_triangle", "geo_circle", "geo_hexagon", "laser_xbeam", "interactive_ripple", "beat_reactor")):
                g_echo = int(getattr(clip, "geo_echo", 4) or 4)
                g_tilt = float(getattr(clip, "geo_tilt", 0.0) or 0.0)
                g_rnd = bool(getattr(clip, "geo_random_tilt", False))
                g_cx = float(getattr(clip, "geo_center_x", 0.5))
                g_cy = float(getattr(clip, "geo_center_y", 0.5))
                if "laser_xbeam" in p_path:
                    arr = ProceduralGenerator.generate_corner_laser_xbeam(
                        width=104, height=52, color1=c1, color2=c2, speed=spd, t=0.25,
                        echo_count=g_echo, tilt_deg=g_tilt, random_tilt=g_rnd, center_x=g_cx, center_y=g_cy,
                    )
                elif "interactive_ripple" in p_path:
                    arr = ProceduralGenerator.generate_interactive_ripple(
                        width=104, height=52, shape=str(getattr(clip, "geo_shape", "mixed") or "mixed"),
                        color1=c1, color2=c2, speed=spd, t=0.25, echo_count=g_echo,
                        tilt_deg=g_tilt, random_tilt=g_rnd, center_x=g_cx, center_y=g_cy,
                    )
                elif "beat_reactor" in p_path:
                    arr = ProceduralGenerator.generate_beat_reactor(
                        width=104, height=52, shape=str(getattr(clip, "geo_shape", "triangle") or "triangle"),
                        color1=c1, color2=c2, speed=spd, t=0.20, echo_count=g_echo,
                        tilt_deg=g_tilt, random_tilt=g_rnd, center_x=g_cx, center_y=g_cy,
                    )
                else:
                    def_sh = "square" if "geo_square" in p_path else ("triangle" if "geo_triangle" in p_path else ("hexagon" if "geo_hexagon" in p_path else "circle"))
                    arr = ProceduralGenerator.generate_geometric_shockwave(
                        width=104, height=52, shape=str(getattr(clip, "geo_shape", def_sh) or def_sh),
                        color1=c1, color2=c2, speed=spd, t=0.25, echo_count=g_echo,
                        tilt_deg=g_tilt, random_tilt=g_rnd, center_x=g_cx, center_y=g_cy,
                    )
            elif "shockwave" in p_path:
                raw_s = ProceduralGenerator.generate_shockwave(width=104, height=52, speed=spd, t=0.25)
                arr = FrameProcessor.recolor_frame(raw_s, c1, c2) if getattr(clip, "recolor_enabled", False) else raw_s
            elif "explode" in p_path or "burst" in p_path:
                raw_e = ProceduralGenerator.generate_explode(width=104, height=52, speed=spd, t=0.25)
                arr = FrameProcessor.recolor_frame(raw_e, c1, c2) if getattr(clip, "recolor_enabled", False) else raw_e
            elif "kaleido" in p_path:
                arr = ProceduralGenerator.generate_kaleidoscope(width=104, height=52, color1=c1, color2=c2, speed=spd, t=0.35)
            elif "firework" in p_path or "kembang" in p_path:
                arr = ProceduralGenerator.generate_fireworks(width=104, height=52, color1=c1, color2=c2, speed=spd, t=0.45)
            elif "aurora" in p_path:
                arr = ProceduralGenerator.generate_aurora(width=104, height=52, color1=c1, color2=c2, speed=spd, t=0.35)
            elif "spiral_dna" in p_path or "dna" in p_path:
                arr = ProceduralGenerator.generate_spiral_dna(width=104, height=52, color1=c1, color2=c2, speed=spd, t=0.35)
            elif "equalizer" in p_path:
                arr = ProceduralGenerator.generate_equalizer(width=104, height=52, color1=c1, color2=c2, speed=spd, t=0.35)
            elif "meteor" in p_path:
                arr = ProceduralGenerator.generate_meteor_rain(width=104, height=52, color1=c1, color2=c2, speed=spd, t=0.35)
            elif "img_calibrate" in p_path:
                arr = ProceduralGenerator.generate_calibrate_static(width=104, height=52, device_type="umbrella")
            elif "calibrate" in p_path:
                arr = ProceduralGenerator.generate_calibrate(width=104, height=52, speed=1.0, t=6.5, device_type="umbrella")
            else:
                arr = ProceduralGenerator.generate_solid(width=104, height=52, color=c1)

            arr = np.ascontiguousarray(arr)
            h, w = arr.shape[:2]
            qimg = QImage(arr.data, w, h, 3 * w, QImage.Format.Format_RGB888).copy()
            pix = QPixmap.fromImage(qimg)

        # Fallback: stylized solid color banner so no thumbnail is ever blank black
        if pix is None or pix.isNull():
            arr = ProceduralGenerator.generate_solid(width=96, height=52, color=c1)
            h, w = arr.shape[:2]
            qimg = QImage(arr.data, w, h, 3 * w, QImage.Format.Format_RGB888).copy()
            pix = QPixmap.fromImage(qimg)

    except Exception:
        pass

    if pix is not None and not pix.isNull():
        scaled = pix.scaledToHeight(52, Qt.TransformationMode.FastTransformation)
        _CLIP_THUMB_CACHE[cache_key] = scaled
        return scaled
    return None

class TimelineRulerWidget(QWidget):
    playhead_moved = Signal(float)       # time_sec
    range_changed = Signal(float, float) # start_sec, end_sec
    marker_added = Signal(float)         # time_sec
    marker_deleted = Signal(str)         # marker_id
    all_markers_deleted = Signal()

    def __init__(self, project: TrisukaProject, parent=None):
        super().__init__(parent)
        self.project = project
        self.pixels_per_second: float = 40.0 # Zoom level
        self.header_width: int = 180         # Width of track header column
        self.scroll_x: float = 0.0           # Horizontal scroll offset (unlimited timeline)
        self.setFixedHeight(42)
        self.setMouseTracking(True)
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)

        self.dragging_playhead = False
        self.dragging_start_handle = False
        self.dragging_end_handle = False
        self.magnet_enabled = True

        # Marking selection & dragging state
        self.selected_marker_id: Optional[str] = None
        self.dragging_marker: Optional[MarkerModel] = None

        self.setStyleSheet("background-color: #080c14;")

    def _get_playhead_snap_target(
        self,
        time_sec: float,
        snap_px: float = 8.0,
        exclude_marker_id: Optional[str] = None,
        exclude_start_range: bool = False,
        exclude_end_range: bool = False,
        include_playhead: bool = False,
    ) -> float:
        """O(log N) binary-search magnetic snap for playhead, cue markers & pink range handles."""
        if not getattr(self, "magnet_enabled", True):
            return time_sec

        min_dist = snap_px / max(1.0, self.pixels_per_second)
        best_target = time_sec

        base_cands = [0.0]
        if not exclude_start_range:
            base_cands.append(self.project.start_range)
        if not exclude_end_range:
            base_cands.append(self.project.end_range)
        if include_playhead:
            base_cands.append(self.project.playhead_time)

        for cand in base_cands:
            dist = abs(time_sec - cand)
            if dist < min_dist:
                min_dist = dist
                best_target = cand

        if self.project.markers:
            m_times, m_objs = _get_sorted_marker_index(self.project.markers)
            i0 = bisect.bisect_left(m_times, time_sec - min_dist)
            i1 = bisect.bisect_right(m_times, time_sec + min_dist)
            for m_obj in m_objs[i0:i1]:
                if exclude_marker_id is not None and m_obj.id == exclude_marker_id:
                    continue
                cand = m_obj.time_sec
                dist = abs(time_sec - cand)
                if dist < min_dist:
                    min_dist = dist
                    best_target = cand

        tv = self.parent()
        if tv and getattr(tv, "beat_grid_enabled", False) and getattr(tv, "beat_marker_times", None):
            b_times = tv.beat_marker_times
            bi0 = bisect.bisect_left(b_times, time_sec - min_dist)
            bi1 = bisect.bisect_right(b_times, time_sec + min_dist)
            for cand in b_times[bi0:bi1]:
                dist = abs(time_sec - cand)
                if dist < min_dist:
                    min_dist = dist
                    best_target = cand

        lo_c = time_sec - min_dist
        hi_c = time_sec + min_dist
        for f in getattr(self.project, "blocking_formations", []):
            st_f = f.start_time
            en_f = f.end_time
            if en_f < lo_c or st_f > hi_c:
                continue
            for edge_f in (st_f, en_f):
                dist = abs(time_sec - edge_f)
                if dist < min_dist:
                    min_dist = dist
                    best_target = edge_f

        for t in self.project.tracks:
            for c in t.clips:
                st = c.start_time
                en = st + c.duration
                if en < lo_c or st > hi_c:
                    continue
                d_s = abs(time_sec - st)
                if d_s < min_dist:
                    min_dist = d_s
                    best_target = st
                d_e = abs(time_sec - en)
                if d_e < min_dist:
                    min_dist = d_e
                    best_target = en

        # Per-frame (25 FPS = 0.04s) magnetic grid snap when zoomed into frame-level view
        if best_target == time_sec and self.pixels_per_second >= 320.0:
            frm_t = round(time_sec * 25.0) / 25.0
            if abs(time_sec - frm_t) < min_dist:
                best_target = max(0.0, frm_t)
        return best_target

    def set_zoom(self, pps: float):
        self.pixels_per_second = max(1.0, min(1600.0, pps))
        self.update()

    def time_to_x(self, time_sec: float) -> float:
        return self.header_width + time_sec * self.pixels_per_second - self.scroll_x

    def x_to_time(self, x: float) -> float:
        return max(0.0, (x - self.header_width + self.scroll_x) / self.pixels_per_second)

    def paintEvent(self, event):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        w, h = self.width(), self.height()

        # Background
        painter.fillRect(0, 0, w, h, QColor(12, 16, 23))

        # Left Header Zone ("DEVICE / TRACK" studio label)
        painter.fillRect(0, 0, self.header_width, h, QColor(15, 21, 31))
        painter.setPen(QPen(QColor(28, 40, 60), 1))
        painter.drawLine(self.header_width, 0, self.header_width, h)
        painter.drawLine(0, h - 1, self.header_width, h - 1)
        painter.setPen(QColor(135, 162, 194))
        painter.setFont(QFont("Inter", 8, QFont.Weight.Bold))
        hdr_lbl = "DEVICE / 25 FPS" if self.pixels_per_second >= 240.0 else "DEVICE / TIMELINE"
        painter.drawText(QRectF(12, 0, self.header_width - 20, h), Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignLeft, hdr_lbl)

        # 1. Top Tier (y = 0..24): Ticks & Time Labels (Clean playhead seek zone, well separated from Markers)
        painter.save()
        painter.setClipRect(QRectF(float(self.header_width), 0.0, max(0.0, float(w - self.header_width)), float(h)))

        pps = self.pixels_per_second
        if pps >= 240.0:
            # Per-Frame 25 FPS Precision Ruler Mode (up to 1600 px/sec = 64 px/frame!)
            f_lo = max(0, int(math.floor(self.x_to_time(self.header_width) * 25.0)) - 1)
            f_hi = int(math.ceil(self.x_to_time(w) * 25.0)) + 1
            font_sec = QFont("JetBrains Mono", 8, QFont.Weight.Bold)
            font_frm = QFont("JetBrains Mono", 7)
            pen_sec = QPen(QColor(0, 229, 255), 1.3)
            pen_5f = QPen(QColor(56, 189, 248, 175), 1.0)
            pen_1f = QPen(QColor(56, 189, 248, 95), 1.0)
            col_sec_txt = QColor(0, 229, 255)
            col_frm_txt = QColor(148, 197, 255, 215)

            for f_idx in range(f_lo, f_hi + 1):
                t_f = f_idx / 25.0
                xf = self.time_to_x(t_f)
                if xf < self.header_width - 2 or xf > w + 40:
                    continue
                rem_f = f_idx % 25
                ix = int(round(xf))
                if rem_f == 0:
                    painter.setPen(pen_sec)
                    painter.drawLine(ix, 0, ix, 9)
                    tot_s = f_idx // 25
                    mins = (tot_s % 3600) // 60
                    secs = tot_s % 60
                    painter.setFont(font_sec)
                    painter.setPen(col_sec_txt)
                    painter.drawText(ix + 4, 16, f"{mins:02d}:{secs:02d}:00f")
                elif rem_f % 5 == 0:
                    painter.setPen(pen_5f)
                    painter.drawLine(ix, 0, ix, 6)
                    if pps >= 280.0:
                        painter.setFont(font_frm)
                        painter.setPen(col_frm_txt)
                        painter.drawText(ix + 3, 15, f"f{rem_f:02d}")
                else:
                    painter.setPen(pen_1f)
                    painter.drawLine(ix, 0, ix, 4)
                    if pps >= 650.0:
                        painter.setFont(font_frm)
                        painter.setPen(QColor(125, 165, 215, 175))
                        painter.drawText(ix + 2, 15, f"f{rem_f:02d}")
        else:
            painter.setFont(QFont("JetBrains Mono", 8))
            painter.setPen(QColor(0, 229, 255))

            if pps < 3.0:
                sec_step = 120
            elif pps < 8.0:
                sec_step = 60
            elif pps < 15.0:
                sec_step = 30
            elif pps < 30.0:
                sec_step = 10
            elif pps < 60.0:
                sec_step = 5
            elif pps < 120.0:
                sec_step = 1
            else:
                sec_step = 0.5

            start_t = max(0.0, math.floor(self.x_to_time(self.header_width) / sec_step) * sec_step)
            end_t = self.x_to_time(w) + sec_step

            t = start_t
            while t <= end_t:
                x = self.time_to_x(t)
                if x >= self.header_width and x <= w + 40:
                    painter.drawLine(int(x), 0, int(x), 6)
                    tot_s = int(t)
                    hrs = tot_s // 3600
                    mins = (tot_s % 3600) // 60
                    secs = tot_s % 60
                    if sec_step < 1.0:
                        frac = int(round((t - math.floor(t)) * 10))
                        label = f"{mins:02d}:{secs:02d}.{frac}"
                    else:
                        label = f"{hrs:02d}:{mins:02d}:{secs:02d}" if hrs > 0 else f"{mins:02d}:{secs:02d}"
                    painter.drawText(int(x) + 4, 16, label)
                t += sec_step

            # Minor ticks
            minor_step = max(0.1, sec_step / 5.0)
            t = start_t
            painter.setPen(QColor(0, 180, 220, 80))
            while t <= end_t:
                x = self.time_to_x(t)
                if x >= self.header_width and x <= w + 40:
                    painter.drawLine(int(x), 0, int(x), 3)
                t += minor_step

        # Compact divider between Time/Playhead Seek Tier (y=0..17) and Marker Lane (y=18..28)
        painter.setPen(QPen(QColor(25, 36, 54), 1))
        painter.drawLine(self.header_width, 17, w, 17)

        # 2. Middle Tier (y = 18..28, center y = 23): Compact Cue Marker Track
        painter.fillRect(self.header_width, 18, w - self.header_width, 10, QColor(14, 20, 31))
        painter.setPen(QPen(QColor(25, 35, 52), 1))
        painter.drawLine(self.header_width, 28, w, 28)

        if self.project.markers:
            hw = self.header_width
            sel_id = self.selected_marker_id
            time_to_x = self.time_to_x
            m_times, m_objs = _get_sorted_marker_index(self.project.markers)
            t_lo = self.x_to_time(hw - 8)
            t_hi = self.x_to_time(w + 8)
            i_lo = bisect.bisect_left(m_times, t_lo)
            i_hi = bisect.bisect_right(m_times, t_hi)

            if i_hi > i_lo:
                font_norm = QFont("Inter", 8, QFont.Weight.Medium)
                font_sel = QFont("Inter", 8, QFont.Weight.Bold)
                pen_border_norm = QPen(QColor(10, 14, 20), 1)
                pen_border_sel = QPen(QColor(255, 255, 255), 1)
                pen_glow = QPen(QColor(255, 255, 255), 1.5)
                col_sel = QColor(0, 229, 255)
                col_glow = QColor(0, 229, 255, 90)
                col_cache = {}

                last_diamond_x = -9999.0
                last_label_x = -9999.0
                painter.setFont(font_norm)

                for marker in m_objs[i_lo:i_hi]:
                    mx = time_to_x(marker.time_sec)
                    if mx < hw:
                        continue
                    is_sel = (marker.id == sel_id)
                    if not is_sel and (mx - last_diamond_x) < 4.0:
                        continue

                    if is_sel:
                        m_color = col_sel
                        painter.setBrush(col_glow)
                        painter.setPen(pen_glow)
                        diamond_glow = QPolygonF([
                            QPointF(mx, 17.5),
                            QPointF(mx + 5.5, 23),
                            QPointF(mx, 28.5),
                            QPointF(mx - 5.5, 23)
                        ])
                        painter.drawPolygon(diamond_glow)
                        painter.setPen(pen_border_sel)
                    else:
                        c_key = marker.color
                        m_color = col_cache.get(c_key)
                        if m_color is None:
                            m_color = QColor(c_key)
                            col_cache[c_key] = m_color
                        painter.setPen(pen_border_norm)

                    diamond = QPolygonF([
                        QPointF(mx, 19.0),
                        QPointF(mx + 4.0, 23),
                        QPointF(mx, 27.0),
                        QPointF(mx - 4.0, 23)
                    ])
                    painter.setBrush(m_color)
                    painter.drawPolygon(diamond)
                    last_diamond_x = mx

        # 3. Bottom Tier (y = 29..41): Dual-Handle Range Slider Bar (Cyber Purple / Pink #d500f9)
        slider_y = 29
        slider_h = 12
        start_x = self.time_to_x(self.project.start_range)
        end_x = self.time_to_x(self.project.end_range)

        painter.fillRect(self.header_width, slider_y, w - self.header_width, slider_h, QColor(16, 22, 32))

        if end_x > start_x:
            painter.fillRect(QRectF(start_x, slider_y, end_x - start_x, slider_h), QColor(213, 0, 249, 45))
            painter.setPen(QPen(QColor(213, 0, 249), 1.5))
            painter.setBrush(Qt.BrushStyle.NoBrush)
            painter.drawRect(QRectF(start_x, slider_y, end_x - start_x, slider_h))

        # Start Handle
        painter.setBrush(QColor(213, 0, 249))
        painter.setPen(Qt.PenStyle.NoPen)
        start_poly = QPolygonF([
            QPointF(start_x, slider_y),
            QPointF(start_x + 8, slider_y),
            QPointF(start_x, slider_y + slider_h)
        ])
        painter.drawPolygon(start_poly)

        # End Handle
        end_poly = QPolygonF([
            QPointF(end_x, slider_y),
            QPointF(end_x - 8, slider_y),
            QPointF(end_x, slider_y + slider_h)
        ])
        painter.drawPolygon(end_poly)
        painter.restore()

    def mousePressEvent(self, event: QMouseEvent):
        if event.button() == Qt.MouseButton.LeftButton:
            x = event.position().x()
            y = event.position().y()
            tv = self.parent()
            if x < self.header_width:
                if tv and hasattr(tv, "selected_clips") and tv.selected_clips:
                    tv.clear_selection()
                if self.selected_marker_id is not None:
                    self.selected_marker_id = None
                    if tv and hasattr(tv, "playhead_overlay"):
                        tv.playhead_overlay.update()
                    self.update()
                return

            self.setFocus()

            # 1. Check if clicked a Marker (Compact Marker Lane y = 18..28) via O(log N) search
            if self.project.markers and 18 <= y <= 28:
                m_times, m_objs = _get_sorted_marker_index(self.project.markers)
                t_click = self.x_to_time(x)
                pad_t = 12.0 / max(1.0, self.pixels_per_second)
                i0 = bisect.bisect_left(m_times, t_click - pad_t)
                i1 = bisect.bisect_right(m_times, t_click + pad_t)
                best_m = None
                best_d = 13.0
                for marker in m_objs[i0:i1]:
                    d = abs(x - self.time_to_x(marker.time_sec))
                    if d <= best_d:
                        best_d = d
                        best_m = marker
                if best_m is not None:
                    if tv and hasattr(tv, "selected_clips") and tv.selected_clips:
                        tv.clear_selection()
                    self.selected_marker_id = best_m.id
                    self.dragging_marker = best_m
                    self._pre_ruler_drag_state = self.project.to_dict()
                    if tv and hasattr(tv, "playhead_overlay"):
                        tv.playhead_overlay.update()
                    self.update()
                    return

            if self.selected_marker_id is not None:
                self.selected_marker_id = None
                if tv and hasattr(tv, "playhead_overlay"):
                    tv.playhead_overlay.update()

            # 2. Check Range slider handles (Bottom Tier y >= 29)
            start_x = self.time_to_x(self.project.start_range)
            end_x = self.time_to_x(self.project.end_range)
            if y >= 29:
                if abs(x - start_x) < 12:
                    self.dragging_start_handle = True
                    self._pre_ruler_drag_state = self.project.to_dict()
                    return
                elif abs(x - end_x) < 12:
                    self.dragging_end_handle = True
                    self._pre_ruler_drag_state = self.project.to_dict()
                    return

            # 3. Scrub Playhead (with Magnetic Snapping to Markers & Clips)
            self.dragging_playhead = True
            raw_time = self.x_to_time(x)
            new_time = self._get_playhead_snap_target(raw_time, snap_px=8.0)
            self.project.playhead_time = new_time
            self.playhead_moved.emit(new_time)
            self.update()

    def mouseMoveEvent(self, event: QMouseEvent):
        x = event.position().x()
        y = event.position().y()
        start_x = self.time_to_x(self.project.start_range)
        end_x = self.time_to_x(self.project.end_range)

        # Hover state: change cursor to SizeHorCursor when hovering near pink range handles (strictly right of header)
        if not (self.dragging_marker or self.dragging_playhead or self.dragging_start_handle or self.dragging_end_handle):
            if x >= self.header_width and y >= 29 and ((start_x >= self.header_width - 2 and abs(x - start_x) <= 10) or (end_x >= self.header_width - 2 and abs(x - end_x) <= 10)):
                self.setCursor(Qt.CursorShape.SizeHorCursor)
            elif x >= self.header_width and 18 <= y <= 28:
                self.setCursor(Qt.CursorShape.PointingHandCursor)
            else:
                self.setCursor(Qt.CursorShape.ArrowCursor)

        if self.dragging_marker:
            self._range_drag_last_x = float(x)
            self._ensure_range_autoscroll_timer(True)
            self._apply_ruler_drag_x(x)
        elif self.dragging_playhead:
            self._range_drag_last_x = float(x)
            self._ensure_range_autoscroll_timer(True)
            self._apply_ruler_drag_x(x)
        elif self.dragging_start_handle:
            self.setCursor(Qt.CursorShape.SizeHorCursor)
            self._range_drag_last_x = float(x)
            self._ensure_range_autoscroll_timer(True)
            self._apply_range_handle_x(x)
        elif self.dragging_end_handle:
            self.setCursor(Qt.CursorShape.SizeHorCursor)
            self._range_drag_last_x = float(x)
            self._ensure_range_autoscroll_timer(True)
            self._apply_range_handle_x(x)

    def _apply_ruler_drag_x(self, x: float):
        if self.dragging_marker:
            raw_time = max(0.0, self.x_to_time(x))
            snapped = self._get_playhead_snap_target(
                raw_time,
                snap_px=10.0,
                exclude_marker_id=self.dragging_marker.id,
                include_playhead=True,
            )
            self.dragging_marker.time_sec = max(0.0, snapped)
            tv = self.parent()
            if tv and hasattr(tv, "playhead_overlay"):
                tv.playhead_overlay.update()
            self.update()
        elif self.dragging_playhead:
            raw_time = self.x_to_time(x)
            new_time = self._get_playhead_snap_target(raw_time, snap_px=8.0)
            self.project.playhead_time = new_time
            self.playhead_moved.emit(new_time)
            self.update()

    def _ensure_range_autoscroll_timer(self, active: bool):
        if not hasattr(self, "_range_autoscroll_timer"):
            self._range_autoscroll_timer = QTimer(self)
            self._range_autoscroll_timer.setInterval(25)
            self._range_autoscroll_timer.timeout.connect(self._on_range_autoscroll_tick)
        if active:
            if not self._range_autoscroll_timer.isActive():
                self._range_autoscroll_timer.start()
        else:
            if self._range_autoscroll_timer.isActive():
                self._range_autoscroll_timer.stop()

    def _apply_range_handle_x(self, x: float):
        if self.dragging_start_handle:
            raw_time = self.x_to_time(x)
            snapped = self._get_playhead_snap_target(
                raw_time,
                snap_px=10.0,
                exclude_start_range=True,
                include_playhead=True,
            )
            new_start = min(self.project.end_range - 0.2, snapped)
            self.project.start_range = max(0.0, new_start)
            self.range_changed.emit(self.project.start_range, self.project.end_range)
        elif self.dragging_end_handle:
            raw_time = self.x_to_time(x)
            snapped = self._get_playhead_snap_target(
                raw_time,
                snap_px=10.0,
                exclude_end_range=True,
                include_playhead=True,
            )
            new_end = max(self.project.start_range + 0.2, snapped)
            self.project.end_range = min(self.project.total_duration, new_end)
            self.project._manual_end_range = True
            self.range_changed.emit(self.project.start_range, self.project.end_range)
        tv = self.parent()
        if tv and hasattr(tv, "playhead_overlay"):
            tv.playhead_overlay.update()
        self.update()

    def _on_range_autoscroll_tick(self):
        if not (self.dragging_start_handle or self.dragging_end_handle or self.dragging_playhead or self.dragging_marker):
            self._ensure_range_autoscroll_timer(False)
            return
        x = getattr(self, "_range_drag_last_x", None)
        tv = self.parent()
        if x is None or tv is None or not hasattr(tv, "h_scrollbar"):
            return
        hbar = tv.h_scrollbar
        margin = 44.0
        left_edge = float(self.header_width) + margin
        right_edge = float(self.width()) - margin
        step = 0
        if x < left_edge:
            ratio = min(2.0, (left_edge - x) / margin)
            step = -max(6, int(round(26 * ratio)))
        elif x > right_edge:
            ratio = min(2.0, (x - right_edge) / margin)
            step = max(6, int(round(26 * ratio)))
        if step != 0:
            new_val = max(hbar.minimum(), min(hbar.maximum(), hbar.value() + step))
            if new_val != hbar.value():
                hbar.setValue(new_val)
            if self.dragging_start_handle or self.dragging_end_handle:
                self._apply_range_handle_x(x)
            else:
                self._apply_ruler_drag_x(x)

    def mouseReleaseEvent(self, event: QMouseEvent):
        self._ensure_range_autoscroll_timer(False)
        if getattr(self, "_pre_ruler_drag_state", None):
            curr_state = self.project.to_dict()
            if curr_state != self._pre_ruler_drag_state:
                self.project.push_undo_state(self._pre_ruler_drag_state)
                win = self.window()
                if hasattr(win, "_update_undo_redo_ui"):
                    win._update_undo_redo_ui()
            self._pre_ruler_drag_state = None

        self.dragging_marker = None
        self.dragging_playhead = False
        self.dragging_start_handle = False
        self.dragging_end_handle = False
        self.setCursor(Qt.CursorShape.ArrowCursor)

    def keyPressEvent(self, event: QKeyEvent):
        if event.key() in (Qt.Key.Key_Delete, Qt.Key.Key_Backspace):
            if self.selected_marker_id:
                self.project.remove_marker(self.selected_marker_id)
                self.marker_deleted.emit(self.selected_marker_id)
                self.selected_marker_id = None
                self.update()
                return

        if event.modifiers() & Qt.KeyboardModifier.ControlModifier:
            k = event.key()
            win = self.window()
            if k == Qt.Key.Key_C:
                if hasattr(win, "copy_selection"): win.copy_selection()
                return
            elif k == Qt.Key.Key_V:
                if hasattr(win, "paste_selection"): win.paste_selection()
                return
            elif k == Qt.Key.Key_A:
                if hasattr(win, "select_all"): win.select_all()
                return
            elif k == Qt.Key.Key_Z:
                if event.modifiers() & Qt.KeyboardModifier.ShiftModifier:
                    if hasattr(win, "redo"): win.redo()
                else:
                    if hasattr(win, "undo"): win.undo()
                return
            elif k == Qt.Key.Key_Y:
                if hasattr(win, "redo"): win.redo()
                return
            elif k == Qt.Key.Key_S:
                if event.modifiers() & Qt.KeyboardModifier.ShiftModifier:
                    if hasattr(win, "save_as_dialog"): win.save_as_dialog()
                else:
                    if hasattr(win, "save_project"): win.save_project()
                return

        super().keyPressEvent(event)

    def contextMenuEvent(self, event: QContextMenuEvent):
        click_x = event.pos().x()
        if click_x < self.header_width:
            return
        click_time = self.x_to_time(click_x)

        clicked_marker: Optional[MarkerModel] = None
        for m in self.project.markers:
            mx = self.time_to_x(m.time_sec)
            if mx >= self.header_width and abs(click_x - mx) < 10:
                clicked_marker = m
                break

        menu = QMenu(self)
        if clicked_marker:
            act_del = menu.addAction(f"Hapus Marking '{clicked_marker.label}' (Del)")
            act_del.triggered.connect(lambda: self._delete_specific_marker(clicked_marker.id))
            act_del_all = menu.addAction("Hapus Semua Marking")
            act_del_all.triggered.connect(self.all_markers_deleted.emit)
        else:
            act_add = menu.addAction(f"Tambah Marking di {format_timestamp(click_time)} (M)")
            act_add.triggered.connect(lambda: self.marker_added.emit(click_time))
            if self.project.markers:
                act_del_all = menu.addAction("Hapus Semua Marking")
                act_del_all.triggered.connect(self.all_markers_deleted.emit)

        menu.addSeparator()
        act_reset_pink = menu.addAction("Reset Marking Pink (00:00 → Akhir Materi)")
        act_reset_pink.triggered.connect(self._reset_pink_range_full)
        act_set_pink_start = menu.addAction(f"Set Pink Start di {format_timestamp(click_time)}")
        act_set_pink_start.triggered.connect(lambda: self._set_pink_start(click_time))
        act_set_pink_end = menu.addAction(f"Set Pink End di {format_timestamp(click_time)}")
        act_set_pink_end.triggered.connect(lambda: self._set_pink_end(click_time))

        menu.exec(event.globalPos())

    def _reset_pink_range_full(self):
        self.project.start_range = 0.0
        self.project._manual_end_range = False
        last_t = self.project.get_last_clip_end_time()
        if last_t > 0.0:
            self.project.auto_update_end_range(force=True)
        else:
            self.project.end_range = max(30.0, float(getattr(self.project, "audio_duration", 0.0) or 30.0))
        self.range_changed.emit(self.project.start_range, self.project.end_range)
        self.update()

    def _set_pink_start(self, t_sec: float):
        self.project.start_range = max(0.0, min(self.project.end_range - 0.2, float(t_sec)))
        self.range_changed.emit(self.project.start_range, self.project.end_range)
        self.update()

    def _set_pink_end(self, t_sec: float):
        self.project.end_range = min(self.project.total_duration, max(self.project.start_range + 0.2, float(t_sec)))
        self.project._manual_end_range = True
        self.range_changed.emit(self.project.start_range, self.project.end_range)
        self.update()

    def _delete_specific_marker(self, mid: str):
        self.project.remove_marker(mid)
        self.marker_deleted.emit(mid)
        self.selected_marker_id = None
        self.update()


class TrackLaneWidget(QWidget):
    clip_selected = Signal(TimelineClipModel)
    clip_modified = Signal()
    track_deleted = Signal(str)

    def __init__(self, track: TrackModel, project: TrisukaProject, ruler: TimelineRulerWidget, timeline_view, parent=None):
        super().__init__(parent)
        self.track = track
        self.project = project
        self.ruler = ruler
        self.timeline_view = timeline_view
        self.setFixedHeight(timeline_view.get_lane_height() if hasattr(timeline_view, "get_lane_height") else 34)
        self.setAcceptDrops(True)
        self.setMouseTracking(True)
        self.setAttribute(Qt.WidgetAttribute.WA_Hover, True)
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        self._hovered_clip_id: Optional[str] = None
        self._hovered_zone: Optional[str] = None
        self._hdr_drag_pending: bool = False
        self._hdr_drag_active: bool = False
        self._hdr_press_local: QPointF = QPointF()
        self._hdr_was_active: bool = False
        self._reorder_drop_edge: Optional[str] = None

        self.dragged_clip: Optional[TimelineClipModel] = None
        self.resize_edge: Optional[str] = None # 'left' or 'right'
        self.drag_offset_x: float = 0.0
        self.current_drag_lane: Optional['TrackLaneWidget'] = None
        self.is_rubberbanding: bool = False
        self.is_vertical_cloning: bool = False
        self.vertical_clone_target_lanes: List['TrackLaneWidget'] = []
        self.vertical_clone_target_offsets: Dict['TrackLaneWidget', float] = {}
        self.vertical_clone_start_x: float = 0.0
        self.vertical_clone_step_dt: float = 0.0
        self._pre_drag_state: Optional[dict] = None
        self._last_hover_cursor = None
        self._last_drag_emit_t: float = 0.0

        # Pre-cached paint resources & O(log N) clip spatial index
        self._col_bg = QColor(18, 24, 36)
        self._col_sel_tint = QColor(0, 229, 255, 58)
        self._col_white = QColor(255, 255, 255)
        self._col_cyan = QColor(0, 229, 255)
        self._pen_sel = QPen(self._col_cyan, 1.8)
        self._pen_norm = QPen(QColor(38, 54, 78), 1.0)
        self._pen_handle = QPen(QColor(0, 229, 255, 165), 1.0)
        self._font_title = QFont("Inter", 8, QFont.Weight.Bold)
        self._font_dur = QFont("JetBrains Mono", 7, QFont.Weight.Bold)
        self._fm_title = QFontMetrics(self._font_title)
        self._font_hdr = QFont("Inter", 9, QFont.Weight.Bold)
        self._fm_hdr = QFontMetrics(self._font_hdr)
        self._font_hdr_sub = QFont("Inter", 8)
        self._fm_hdr_sub = QFontMetrics(self._font_hdr_sub)
        self._font_hdr_pill = QFont("JetBrains Mono", 7, QFont.Weight.Bold)
        self._fm_hdr_pill = QFontMetrics(self._font_hdr_pill)

        self._spatial_sig: Optional[tuple] = None
        self._spatial_starts: List[float] = []
        self._spatial_clips: List[TimelineClipModel] = []
        self._spatial_max_dur: float = 0.0

    def _get_clips_in_window(self, t_lo: float, t_hi: float) -> List[TimelineClipModel]:
        clips = self.track.clips
        n = len(clips)
        if n <= 24 or self.dragged_clip is not None:
            return clips
        # Exact signature over all clip (start_time, duration) so resizing/moving ANY middle/long clip
        # immediately updates _spatial_starts and _spatial_max_dur (prevents right-end drag miss & black gaps!)
        sig = (n, tuple((round(c.start_time, 3), round(c.duration, 3)) for c in clips))
        if sig != self._spatial_sig:
            ordered = sorted(clips, key=lambda c: c.start_time)
            self._spatial_clips = ordered
            self._spatial_starts = [float(c.start_time) for c in ordered]
            self._spatial_max_dur = max((float(c.duration) for c in ordered), default=0.0)
            self._spatial_sig = sig
        i_lo = bisect.bisect_left(self._spatial_starts, t_lo - self._spatial_max_dur - 0.1)
        i_hi = bisect.bisect_right(self._spatial_starts, t_hi + 0.1)
        return self._spatial_clips[i_lo:i_hi]

    def _get_snap_target(self, time_sec: float, snap_px: float = 10.0, exclude_clip=None) -> float:
        if not getattr(self.timeline_view, "magnet_enabled", True):
            return time_sec
        min_dist = snap_px / max(1.0, self.ruler.pixels_per_second)
        best_target = time_sec

        for t in (self.project.playhead_time, self.project.start_range, self.project.end_range, 0.0):
            dist = abs(time_sec - t)
            if dist < min_dist:
                min_dist = dist
                best_target = t

        if self.project.markers:
            m_times, _ = _get_sorted_marker_index(self.project.markers)
            i0 = bisect.bisect_left(m_times, time_sec - min_dist)
            i1 = bisect.bisect_right(m_times, time_sec + min_dist)
            for cand in m_times[i0:i1]:
                dist = abs(time_sec - cand)
                if dist < min_dist:
                    min_dist = dist
                    best_target = cand

        lo_c = time_sec - min_dist
        hi_c = time_sec + min_dist
        for f in getattr(self.project, "blocking_formations", []):
            st_f = f.start_time
            en_f = f.end_time
            if en_f < lo_c or st_f > hi_c:
                continue
            for edge_f in (st_f, en_f):
                dist = abs(time_sec - edge_f)
                if dist < min_dist:
                    min_dist = dist
                    best_target = edge_f

        for tr in self.project.tracks:
            for c in tr.clips:
                if c != exclude_clip:
                    st = c.start_time
                    en = st + c.duration
                    if en < lo_c or st > hi_c:
                        continue
                    d_s = abs(time_sec - st)
                    if d_s < min_dist:
                        min_dist = d_s
                        best_target = st
                    d_e = abs(time_sec - en)
                    if d_e < min_dist:
                        min_dist = d_e
                        best_target = en

        if getattr(self.timeline_view, "beat_grid_enabled", False):
            bts = getattr(self.timeline_view, "beat_marker_times", [])
            if bts:
                i0 = bisect.bisect_left(bts, time_sec - min_dist)
                i1 = bisect.bisect_right(bts, time_sec + min_dist)
                for bt in bts[i0:i1]:
                    dist = abs(time_sec - bt)
                    if dist < min_dist:
                        min_dist = dist
                        best_target = bt

        if best_target == time_sec and self.ruler.pixels_per_second >= 320.0:
            frm_t = round(time_sec * 25.0) / 25.0
            if abs(time_sec - frm_t) < min_dist:
                best_target = max(0.0, frm_t)
        return best_target

    def paintEvent(self, event):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, False)
        w, h = self.width(), self.height()
        hw = self.ruler.header_width
        ev_rect = event.rect()
        ev_left = max(float(hw), float(ev_rect.left() - 6))
        ev_right = min(float(w), float(ev_rect.right() + 6))

        # Background
        painter.fillRect(ev_rect, QColor(12, 16, 24))
        painter.setPen(QColor(22, 30, 44))
        painter.drawLine(0, h - 1, w, h - 1)

        # 1. Clips on Track Lane (O(log N) binary search + 3-tier LOD + cached fonts/gradients)
        if ev_right > hw:
            painter.save()
            painter.setClipRect(QRectF(hw, 0, max(0.0, w - hw), h))

            selected_ids = {id(c) for c in self.timeline_view.selected_clips}
            pps = self.ruler.pixels_per_second
            time_to_x = self.ruler.time_to_x

            # Subtle per-frame vertical grid lines when zoomed into frame-by-frame editing (>= 400 px/sec)
            if pps >= 400.0:
                f_lo = max(0, int(math.floor(self.ruler.x_to_time(ev_left) * 25.0)))
                f_hi = int(math.ceil(self.ruler.x_to_time(ev_right) * 25.0))
                pen_fg = QPen(QColor(28, 42, 66, 110), 1.0)
                pen_sg = QPen(QColor(56, 189, 248, 70), 1.0)
                for f_i in range(f_lo, f_hi + 1):
                    gx_f = int(round(time_to_x(f_i / 25.0)))
                    if hw <= gx_f <= w:
                        painter.setPen(pen_sg if (f_i % 25 == 0) else pen_fg)
                        painter.drawLine(gx_f, 0, gx_f, h - 2)

            col_bg = self._col_bg
            col_sel_tint = self._col_sel_tint
            col_white = self._col_white
            col_cyan = self._col_cyan
            pen_sel = self._pen_sel
            pen_norm = self._pen_norm
            pen_handle = self._pen_handle
            font_title = self._font_title
            font_dur = self._font_dur
            fm_title = self._fm_title
            fade_pix = _get_clip_text_fade_pixmap()

            t_ev_lo = self.ruler.x_to_time(ev_left)
            t_ev_hi = self.ruler.x_to_time(ev_right)
            vis_clips = self._get_clips_in_window(t_ev_lo, t_ev_hi)

            last_tiny_x = -9999
            prev_canvas_gid = None

            for clip in vis_clips:
                is_canvas_clip = str(getattr(clip, "title", "") or "").startswith("[CANVAS]")
                c_meta = getattr(clip, "canvas_meta", None) if is_canvas_clip else None
                c_gid = (c_meta.get("canvas_group_id") if isinstance(c_meta, dict) else None) if is_canvas_clip else None
                is_canvas_cont = bool(is_canvas_clip and c_gid and c_gid == prev_canvas_gid)
                prev_canvas_gid = c_gid if is_canvas_clip else None
                cx = time_to_x(clip.start_time)
                cw = max(2.5, clip.duration * pps)

                if cx + cw < ev_left or cx > ev_right:
                    continue

                is_selected = id(clip) in selected_ids
                # Ide 1: Keep unit tracks crystal clear — render synced [CANVAS] clips as a slim 4px glowing top accent bar
                if is_canvas_clip:
                    tg_c = str((c_meta or {}).get("target_group") or ("costume" if self.track.device_type == DeviceType.COSTUME else "umbrella")).lower()
                    strip_col = QColor("#e879f9") if tg_c == "all" else (QColor("#fbbf24") if tg_c == "costume" else QColor("#38bdf8"))
                    painter.save()
                    painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
                    if is_selected:
                        painter.fillRect(QRectF(cx, 1.5, cw, min(10.0, h - 3.0)), QColor(strip_col.red(), strip_col.green(), strip_col.blue(), 38))
                    painter.setPen(QPen(QColor("#ffffff"), 0.8) if is_selected else Qt.PenStyle.NoPen)
                    painter.setBrush(strip_col if not is_selected else strip_col.lighter(118))
                    painter.drawRoundedRect(QRectF(cx, 2.0, max(3.0, cw), 4.0 if is_selected else 3.2), 1.5, 1.5)
                    painter.restore()
                    continue

                if cw < 3.0 and not is_selected:
                    ix = int(cx)
                    if ix - last_tiny_x < 2:
                        continue
                    last_tiny_x = ix

                clip_rect = QRectF(cx, 2.0, cw, h - 5.0)

                # TIER 1: Narrow zoomed-out clips (< 14px) -> fast colored block (zero clipPath/pixmap/text)
                if cw < 14.0:
                    c1 = getattr(clip, "color1", (0, 229, 255))
                    if clip.asset_type == "video":
                        bar_col = QColor(190, 40, 220, 210)
                    elif clip.asset_type == "animation":
                        bar_col = QColor(c1[0], c1[1], c1[2], 215) if getattr(clip, "recolor_enabled", False) else QColor(0, 175, 220, 215)
                    else:
                        bar_col = QColor(max(24, c1[0]), max(24, c1[1]), max(24, c1[2]), 220)
                    painter.save()
                    painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
                    painter.setPen(pen_sel if is_selected else (pen_norm if cw >= 5.0 else Qt.PenStyle.NoPen))
                    painter.setBrush(bar_col)
                    painter.drawRoundedRect(clip_rect, 4.0, 4.0)
                    painter.restore()
                    continue

                # TIER 2: Compact clips (14px .. 38px) -> rounded pill with cropped thumbnail
                if cw < 38.0:
                    from PySide6.QtGui import QPainterPath
                    painter.save()
                    painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
                    rpath = QPainterPath()
                    rpath.addRoundedRect(clip_rect, 6.0, 6.0)
                    painter.fillPath(rpath, col_bg)
                    painter.setClipPath(rpath)
                    thumb_pix = get_clip_thumbnail(clip)
                    if thumb_pix and not thumb_pix.isNull():
                        src_w = min(float(thumb_pix.width()), max(4.0, cw - 2.0))
                        painter.drawPixmap(
                            QRectF(cx + 1.0, 3.0, cw - 2.0, h - 7.0),
                            thumb_pix,
                            QRectF(0.0, 0.0, src_w, float(thumb_pix.height())),
                        )
                    if is_selected:
                        painter.fillPath(rpath, col_sel_tint)
                    painter.restore()
                    painter.save()
                    painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
                    painter.setPen(pen_sel if is_selected else pen_norm)
                    painter.setBrush(Qt.BrushStyle.NoBrush)
                    painter.drawRoundedRect(clip_rect, 6.0, 6.0)
                    if cw >= 22.0:
                        painter.setPen(pen_handle)
                        painter.drawLine(int(cx) + 4, 8, int(cx) + 4, h - 10)
                        painter.drawLine(int(cx + cw) - 4, 8, int(cx + cw) - 4, h - 10)
                    painter.restore()
                    continue

                # TIER 3: Full-detail clips (>= 38px) -> pre-composed rounded QPixmap card cache
                cw_i = int(round(cw))
                card_h = max(8, h - 5)
                if cw_i <= 420:
                    card_key = (
                        clip.title, round(clip.duration, 2), cw_i, card_h, is_selected,
                        getattr(clip, "color1", None), getattr(clip, "color2", None),
                        getattr(clip, "recolor_enabled", False), clip.asset_path, clip.asset_type,
                        getattr(clip, "text_content", ""), is_canvas_clip, is_canvas_cont,
                    )
                    card_pix = _CLIP_CARD_CACHE.get(card_key)
                    if card_pix is not None:
                        _CLIP_CARD_CACHE.move_to_end(card_key)
                    else:
                        from PySide6.QtGui import QPainterPath
                        card_pix = QPixmap(cw_i, card_h)
                        card_pix.fill(Qt.GlobalColor.transparent)
                        cp = QPainter(card_pix)
                        cp.setRenderHint(QPainter.RenderHint.Antialiasing, True)
                        card_rect_f = QRectF(0.5, 0.5, cw_i - 1.0, card_h - 1.0)
                        cpath = QPainterPath()
                        cpath.addRoundedRect(card_rect_f, 7.0, 7.0)
                        cp.fillPath(cpath, col_bg)
                        cp.save()
                        cp.setClipPath(cpath)

                        thumb_pix = get_clip_thumbnail(clip)
                        if thumb_pix and not thumb_pix.isNull() and thumb_pix.width() > 0:
                            tw = max(16, thumb_pix.width())
                            th = min(card_h, thumb_pix.height())
                            tile_y = int((card_h - th) // 2)
                            tx = 1
                            loop_c = 0
                            while tx < cw_i - 1 and loop_c < 16:
                                cp.drawPixmap(tx, tile_y, thumb_pix)
                                tx += tw
                                loop_c += 1

                        if cw_i >= 64:
                            badge_w = min(cw_i - 2, 136)
                            cp.drawPixmap(1, 1, fade_pix, 0, 0, badge_w, min(card_h - 2, fade_pix.height()))
                        else:
                            cp.fillRect(1, 1, cw_i - 2, card_h - 2, QColor(9, 11, 16, 90))

                        if is_selected:
                            cp.fillRect(1, 1, cw_i - 2, card_h - 2, col_sel_tint)
                        if is_canvas_clip:
                            # Connected violet/magenta top strip visually links Canvas group segments
                            cp.fillRect(1, 1, cw_i - 2, 3, QColor(192, 132, 252, 235))
                        cp.restore()

                        cp.setPen(pen_sel if is_selected else (QPen(QColor(168, 85, 247, 210), 1.2) if is_canvas_clip else pen_norm))
                        cp.setBrush(Qt.BrushStyle.NoBrush)
                        cp.drawRoundedRect(card_rect_f, 7.0, 7.0)

                        badge = "" if is_canvas_clip else ("[V] " if clip.asset_type == "video" else "[BIN] " if clip.asset_type == "animation" else "")
                        max_txt_w = cw_i - 16
                        if max_txt_w >= 20:
                            cp.setFont(font_title)
                            cp.setPen(col_white if not is_canvas_cont else QColor(216, 180, 254))
                            raw_title = ("✦ Canvas" if is_canvas_cont else f"{badge}{clip.title}")
                            w_bucket = max_txt_w // 4
                            el_key = (raw_title, w_bucket)
                            elided_c = _ELIDED_TEXT_CACHE.get(el_key)
                            if elided_c is None:
                                elided_c = fm_title.elidedText(raw_title, Qt.TextElideMode.ElideRight, w_bucket * 4)
                                if len(_ELIDED_TEXT_CACHE) > 1024:
                                    _ELIDED_TEXT_CACHE.clear()
                                _ELIDED_TEXT_CACHE[el_key] = elided_c
                            cp.drawText(9, 20, elided_c)
                            if cw_i >= 52:
                                cp.setPen(col_cyan)
                                cp.setFont(font_dur)
                                cp.drawText(9, 36, f"{clip.duration:.1f}s")

                        cp.setPen(pen_handle)
                        cp.drawLine(4, 7, 4, card_h - 8)
                        cp.drawLine(cw_i - 5, 7, cw_i - 5, card_h - 8)
                        cp.end()

                        _CLIP_CARD_CACHE[card_key] = card_pix
                        if len(_CLIP_CARD_CACHE) > _CLIP_CARD_CACHE_MAX:
                            _CLIP_CARD_CACHE.popitem(last=False)

                    painter.drawPixmap(int(cx), 2, card_pix)
                    continue

                # Wide clips (> 420px): viewport-clamped rounded pill (prevents Qt ±32767 rasterizer black overflow on long/zoomed clips!)
                from PySide6.QtGui import QPainterPath
                vis_x0 = max(float(cx), float(hw) - 24.0)
                vis_x1 = min(float(cx + cw), float(w) + 24.0)
                if vis_x1 <= vis_x0:
                    continue
                vis_rect = QRectF(vis_x0, 2.0, max(2.0, vis_x1 - vis_x0), h - 5.0)
                painter.save()
                painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
                wpath = QPainterPath()
                wpath.addRoundedRect(vis_rect, 7.0, 7.0)
                painter.fillPath(wpath, col_bg)
                painter.setClipPath(wpath)

                thumb_pix = get_clip_thumbnail(clip)
                if thumb_pix and not thumb_pix.isNull() and thumb_pix.width() > 0:
                    tw = max(16, thumb_pix.width())
                    th = min(vis_rect.height(), float(thumb_pix.height()))
                    tile_y = vis_rect.top() + (vis_rect.height() - th) / 2.0
                    curr_x = max(cx, ev_left - tw)
                    if curr_x > cx:
                        skip_n = int((curr_x - cx) // tw)
                        curr_x = cx + skip_n * tw
                    tile_end = min(cx + cw, ev_right)
                    loop_c = 0
                    while curr_x < tile_end and loop_c < 20:
                        painter.drawPixmap(int(curr_x), int(tile_y), thumb_pix)
                        curr_x += tw
                        loop_c += 1

                title_x = max(float(hw) + 4.0, float(cx))
                badge_w = int(min(max(0.0, (cx + cw) - title_x), 136.0))
                if badge_w > 8:
                    painter.drawPixmap(int(title_x), 2, fade_pix, 0, 0, badge_w, min(h - 5, fade_pix.height()))
                if is_selected:
                    painter.fillPath(wpath, col_sel_tint)
                if is_canvas_clip:
                    painter.fillRect(QRectF(vis_x0, 2.0, max(2.0, vis_x1 - vis_x0), 3.0), QColor(192, 132, 252, 235))
                painter.restore()

                painter.save()
                painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
                painter.setPen(pen_sel if is_selected else (QPen(QColor(168, 85, 247, 210), 1.2) if is_canvas_clip else pen_norm))
                painter.setBrush(Qt.BrushStyle.NoBrush)
                painter.drawRoundedRect(vis_rect, 7.0, 7.0)
                painter.restore()

                badge = "" if is_canvas_clip else ("[V] " if clip.asset_type == "video" else "[BIN] " if clip.asset_type == "animation" else "")
                avail_txt_w = int((min(float(cx + cw), float(w)) - title_x) - 14)
                is_compact_h = (h <= 42)
                if avail_txt_w >= 20:
                    painter.setFont(font_title)
                    painter.setPen(col_white if not is_canvas_cont else QColor(216, 180, 254))
                    base_ttl = "✦ Canvas" if is_canvas_cont else f"{badge}{clip.title}"
                    raw_title = base_ttl if not is_compact_h else f"{base_ttl} ({clip.duration:.1f}s)"
                    w_bucket = min(512, avail_txt_w // 4)
                    el_key = (clip.id, raw_title, w_bucket)
                    elided_c = _ELIDED_TEXT_CACHE.get(el_key)
                    if elided_c is None:
                        elided_c = fm_title.elidedText(raw_title, Qt.TextElideMode.ElideRight, w_bucket * 4)
                        if len(_ELIDED_TEXT_CACHE) > 1024:
                            _ELIDED_TEXT_CACHE.clear()
                        _ELIDED_TEXT_CACHE[el_key] = elided_c
                    if is_compact_h:
                        painter.drawText(int(title_x) + 6, int(h * 0.5 + 4), elided_c)
                    else:
                        painter.drawText(int(title_x) + 7, 22, elided_c)
                        painter.setPen(col_cyan)
                        painter.setFont(font_dur)
                        painter.drawText(int(title_x) + 7, 38, f"{clip.duration:.1f}s")

                painter.setPen(pen_handle)
                if hw - 4 <= cx <= w + 4:
                    painter.drawLine(int(cx) + 2, 5, int(cx) + 2, h - 6)
                if hw - 4 <= (cx + cw) <= w + 4:
                    painter.drawLine(int(cx + cw) - 2, 5, int(cx + cw) - 2, h - 6)

                # Bottom vertical-duplicate grip pill when hovered or selected
                if cw >= 22 and (is_selected or self._hovered_clip_id == clip.id):
                    pill_w = min(26.0, cw * 0.45)
                    pill_x = cx + (cw - pill_w) * 0.5
                    pill_y = h - 5.5
                    is_bot_hover = (self._hovered_clip_id == clip.id and self._hovered_zone == "bottom")
                    painter.setPen(Qt.PenStyle.NoPen)
                    painter.setBrush(QColor(0, 229, 255, 240) if is_bot_hover else QColor(0, 229, 255, 130))
                    painter.drawRoundedRect(QRectF(pill_x, pill_y, pill_w, 3.0), 1.5, 1.5)

            # 1b. Render Vertical Clone / Wave Effect Floating Ghost Preview (supports ALL selected clips!)
            for other_lane in self.timeline_view.track_lane_widgets:
                if getattr(other_lane, "is_vertical_cloning", False) and self in getattr(other_lane, "vertical_clone_target_lanes", []):
                    anchor_c = other_lane.dragged_clip
                    if anchor_c:
                        sel_set_v = set(self.timeline_view.selected_clips)
                        src_clips_v = [cl for cl in other_lane.track.clips if cl in sel_set_v] if (anchor_c in sel_set_v) else [anchor_c]
                        if not src_clips_v:
                            src_clips_v = [anchor_c]
                        offsets = getattr(other_lane, "vertical_clone_target_offsets", {})
                        step_dt = float(getattr(other_lane, "vertical_clone_step_dt", 0.0) or 0.0)
                        anchor_ghost_t = float(offsets.get(self, anchor_c.start_time))
                        rel_dt = anchor_ghost_t - float(anchor_c.start_time)
                        is_wave = abs(step_dt) >= 0.008

                        for c in src_clips_v:
                            ghost_t = max(0.0, float(c.start_time) + rel_dt)
                            cx = time_to_x(ghost_t)
                            cw = max(6.0, c.duration * pps)
                            ghost_r = QRectF(cx, 2, cw, h - 5)

                            painter.save()
                            from PySide6.QtGui import QPainterPath as _QPP
                            gpath = _QPP()
                            gpath.addRoundedRect(ghost_r, 6, 6)
                            painter.setClipPath(gpath)
                            painter.fillRect(ghost_r, QColor(18, 22, 38, 195))

                            try:
                                g_thumb = get_clip_thumbnail(c)
                            except Exception:
                                g_thumb = None
                            if g_thumb and not g_thumb.isNull() and cw >= 12:
                                painter.setOpacity(0.55)
                                painter.drawPixmap(ghost_r.toRect(), g_thumb)
                                painter.setOpacity(1.0)
                            elif getattr(c, "asset_type", "") == "color":
                                col_c = QColor(*getattr(c, "color1", (0, 229, 255)))
                                col_c.setAlpha(135)
                                painter.fillRect(ghost_r, col_c)

                            tint = QColor(217, 70, 239, 55) if is_wave else QColor(0, 229, 255, 55)
                            painter.fillRect(ghost_r, tint)
                            painter.restore()

                            border_col = QColor(232, 121, 249, 245) if is_wave else QColor(0, 229, 255, 235)
                            painter.setPen(QPen(border_col, 1.8, Qt.PenStyle.DashLine if is_wave else Qt.PenStyle.SolidLine))
                            painter.setBrush(Qt.BrushStyle.NoBrush)
                            painter.drawRoundedRect(ghost_r, 6, 6)

                            if cw >= 36:
                                painter.setPen(col_white)
                                painter.setFont(font_title)
                                sign = "+" if rel_dt >= 0 else ""
                                badge = f"∿ {sign}{rel_dt:.2f}s • {c.title}" if is_wave else f"[DUPLIKAT] {c.title}"
                                painter.drawText(ghost_r.adjusted(7, 0, -6, 0), Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignLeft, badge)

            painter.restore()

        # 2. Left Track Header Card with Big Device Number Badge + Alternating Accent Colors
        if ev_rect.left() <= hw:
            painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
            is_active = (self.timeline_view.active_track == self.track)
            try:
                track_idx = self.project.tracks.index(self.track)
            except ValueError:
                track_idx = 0

            # Alternating neon accent palette so scanning 10-20 devices is effortless
            _ACCENTS = (
                QColor(0, 229, 255),   # Cyan
                QColor(179, 136, 255), # Purple
                QColor(0, 230, 118),   # Emerald
                QColor(255, 215, 64),  # Amber
                QColor(255, 64, 129),  # Pink
            )
            accent = _ACCENTS[track_idx % len(_ACCENTS)]
            is_odd_row = (track_idx % 2 == 1)
            is_compact_h = (h <= 42)

            painter.fillRect(0, 0, hw, h, QColor(12, 16, 26) if is_odd_row else QColor(9, 13, 21))
            painter.setPen(QColor(24, 34, 52))
            painter.drawLine(hw, 0, hw, h)

            pad_y = 2 if is_compact_h else 5
            card_r = QRectF(5, pad_y, hw - 10, h - pad_y * 2)
            card_bg = (
                QColor(14, 42, 62) if getattr(self, "_hdr_drag_active", False)
                else (QColor(20, 30, 46) if is_active else (QColor(16, 22, 34) if is_odd_row else QColor(12, 17, 27)))
            )
            card_border = (
                QColor(0, 229, 255, 240) if getattr(self, "_hdr_drag_active", False)
                else (QColor(accent.red(), accent.green(), accent.blue(), 220) if is_active else QColor(accent.red(), accent.green(), accent.blue(), 75))
            )
            painter.setBrush(card_bg)
            painter.setPen(QPen(card_border, 1.5 if getattr(self, "_hdr_drag_active", False) else (1.3 if is_active else 1.0)))
            painter.drawRoundedRect(card_r, 5, 5)

            # Left colored accent stripe
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(accent if is_active else QColor(accent.red(), accent.green(), accent.blue(), 175))
            painter.drawRoundedRect(QRectF(6, pad_y + 3, 3.0, h - (pad_y + 3) * 2), 1.5, 1.5)

            # Subtle 2x3 vertical drag-grip dots on left side of badge
            grip_col = QColor(0, 229, 255, 220) if getattr(self, "_hdr_drag_active", False) else QColor(148, 163, 184, 115)
            painter.setBrush(grip_col)
            grip_cy = h * 0.5
            for r_off in (-4.0, 0.0, 4.0):
                painter.drawEllipse(QPointF(11.5, grip_cy + r_off), 1.0, 1.0)
                painter.drawEllipse(QPointF(14.5, grip_cy + r_off), 1.0, 1.0)

            # Big crisp Device Number Badge ('01', '02', ...)
            badge_w = 22 if is_compact_h else 26
            badge_h = h - (pad_y * 2 + 6)
            badge_r = QRectF(17, (h - badge_h) * 0.5, badge_w, badge_h)
            painter.setBrush(QColor(accent.red(), accent.green(), accent.blue(), 42 if is_active else 26))
            painter.setPen(QPen(QColor(accent.red(), accent.green(), accent.blue(), 180), 1.0))
            painter.drawRoundedRect(badge_r, 4, 4)
            num_font = QFont("JetBrains Mono", 9 if is_compact_h else 11, QFont.Weight.Black)
            painter.setFont(num_font)
            painter.setPen(accent)
            painter.drawText(badge_r, Qt.AlignmentFlag.AlignCenter, f"{track_idx + 1:02d}")

            # Solo (S) & Live Control USB Device Dropdown pills on right side of header card
            pill_h = 16
            pill_y = (h - pill_h) * 0.5 if is_compact_h else 31
            solo_r = QRectF(hw - 77, pill_y, 19, pill_h)
            live_r = QRectF(hw - 56, pill_y, 49, pill_h)
            self._solo_btn_rect = solo_r
            self._live_btn_rect = live_r
            self._lock_btn_rect = QRectF()

            text_x = int(badge_r.right() + 7)
            text_max_w = max(24, int(solo_r.left() - text_x - 3) if is_compact_h else int(hw - text_x - 10))
            painter.setFont(self._font_hdr)
            painter.setPen(QColor(255, 255, 255) if is_active else QColor(225, 236, 252))
            elided_title = self._fm_hdr.elidedText(self.track.name, Qt.TextElideMode.ElideRight, text_max_w)
            if is_compact_h:
                painter.drawText(QRectF(text_x, 0, text_max_w, h), Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter, elided_title)
            else:
                painter.drawText(text_x, 24, elided_title)
                painter.setPen(QColor(135, 165, 200))
                painter.setFont(self._font_hdr_sub)
                if self.track.device_type == DeviceType.UMBRELLA:
                    led_info = "Payung"
                elif self.track.device_type == DeviceType.UMBRELLA_V1:
                    led_info = "Payung V1"
                elif self.track.device_type == DeviceType.COSTUME:
                    led_info = "Kostum"
                else:
                    led_info = "Leviwand"
                sub_txt = f"{led_info} • {len(self.track.clips)}"
                sub_max_w = max(24, int(solo_r.left() - text_x - 3))
                painter.drawText(QRectF(text_x, 31, sub_max_w, 16), Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter, self._fm_hdr_sub.elidedText(sub_txt, Qt.TextElideMode.ElideRight, sub_max_w))

            is_solo = bool(getattr(self.track, "solo", False))
            is_lock = bool(getattr(self.track, "locked", False))

            painter.setFont(self._font_hdr_pill)
            painter.setBrush(QColor(255, 196, 0, 210) if is_solo else QColor(12, 18, 32))
            painter.setPen(QPen(QColor(255, 215, 64) if is_solo else QColor(42, 58, 90), 1.0))
            painter.drawRoundedRect(solo_r, 4, 4)
            painter.setPen(QColor(8, 10, 18) if is_solo else QColor(145, 165, 195))
            painter.drawText(solo_r, Qt.AlignmentFlag.AlignCenter, "S")

            # Live Control USB Device Dropdown pill (replaces L pill)
            live_port = getattr(self.track, "live_port", None)
            win = self.window()
            v_ports = getattr(win, "_verified_trzk_ports", {}) or {}
            det_ports = getattr(win, "_last_detected_ports", set()) or set()
            if live_port:
                is_conn = (live_port in v_ports) or (live_port in det_ports)
                d_inf = v_ports.get(live_port) or {}
                raw_dev_lbl = str(d_inf.get("ssid") or getattr(self.track, "live_device_name", "") or live_port)
                short_lbl = self._fm_hdr_pill.elidedText(raw_dev_lbl, Qt.TextElideMode.ElideRight, int(live_r.width() - 10))
                live_txt = f"{short_lbl}▾" if is_conn else f"!{short_lbl}▾"
                live_bg = QColor(6, 78, 59, 220) if is_conn else QColor(68, 42, 10, 210)
                live_bd = QColor("#00e676") if is_conn else QColor("#f59e0b")
                live_fg = QColor("#a7f3d0") if is_conn else QColor("#fde68a")
            else:
                live_txt = "🔒 ▾" if is_lock else "Live ▾"
                live_bg = QColor(42, 16, 54, 210) if is_lock else QColor(12, 18, 32)
                live_bd = QColor(240, 100, 255) if is_lock else QColor(46, 66, 102)
                live_fg = QColor("#f5d0fe") if is_lock else QColor(145, 175, 215)

            painter.setFont(self._font_hdr_pill)
            painter.setBrush(live_bg)
            painter.setPen(QPen(live_bd, 1.0))
            painter.drawRoundedRect(live_r, 4, 4)
            painter.setPen(live_fg)
            painter.drawText(live_r, Qt.AlignmentFlag.AlignCenter, live_txt)

        # 3. Drag-Reorder Target Drop Indicator Line across full lane width
        drop_edge = getattr(self, "_reorder_drop_edge", None)
        if drop_edge in ("top", "bottom"):
            painter.save()
            painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
            line_y = 2.0 if drop_edge == "top" else float(h - 2.0)
            painter.setPen(QPen(QColor("#00e5ff"), 2.5))
            painter.drawLine(QPointF(6.0, line_y), QPointF(float(w - 4), line_y))
            painter.setBrush(QColor("#00e5ff"))
            painter.setPen(Qt.PenStyle.NoPen)
            painter.drawEllipse(QPointF(8.0, line_y), 3.5, 3.5)
            painter.drawEllipse(QPointF(float(hw), line_y), 3.0, 3.0)
            painter.restore()

    def _get_clip_zone(self, clip: TimelineClipModel, x: float, y: float) -> str:
        """Returns 'left', 'right', 'top', 'bottom', 'body', or 'none'."""
        cx = self.ruler.time_to_x(clip.start_time)
        cw = max(4.0, clip.duration * self.ruler.pixels_per_second)
        h = self.height()
        if cx <= x <= cx + cw:
            dist_left = abs(x - cx)
            dist_right = abs(x - (cx + cw))
            edge_x = 6 if cw < 24 else 8
            if dist_left <= edge_x:
                return "left"
            elif dist_right <= edge_x:
                return "right"
            # Generous bottom/top vertical-duplicate band so grabbing downward is effortless
            band = 9 if h <= 42 else 14
            if y >= h - band:
                return "bottom"
            elif y <= band:
                return "top"
            return "body"
        return "none"

    def _get_edge_hover_zone(self, clip, time_or_x: float, is_time: bool = True) -> str | None:
        """Returns 'left', 'right', or None if within 8px of clip left/right edge."""
        x = self.ruler.time_to_x(time_or_x) if is_time else time_or_x
        z = self._get_clip_zone(clip, x, self.height() / 2.0)
        return z if z in ("left", "right") else None

    def mousePressEvent(self, event: QMouseEvent):
        # Handle Floating Paste mode first (Requirement 7 & Turn 31)
        if getattr(self.timeline_view, "is_floating_paste", False):
            tv = self.timeline_view
            if event.button() == Qt.MouseButton.LeftButton:
                click_time = max(0.0, self.ruler.x_to_time(event.position().x()))
                tv.handle_floating_left_click(self, click_time, event.globalPosition().toPoint())
            elif event.button() == Qt.MouseButton.RightButton:
                tv.cancel_floating_paste()
            return

        if event.button() == Qt.MouseButton.LeftButton:
            x = event.position().x()
            y = event.position().y()
            hw = self.ruler.header_width
            self.setFocus()
            was_active = (self.timeline_view.active_track == self.track)
            if x >= hw:
                self.timeline_view.set_active_track(self.track)
            if self.ruler.selected_marker_id is not None:
                self.ruler.selected_marker_id = None
                self.ruler.update()
                self.timeline_view.playhead_overlay.update()
            bt = getattr(self.timeline_view, "blocking_track", None)
            if bt is not None and bt.selected_formation is not None:
                bt.set_selected_formation(None)
            if x < hw:
                pt = QPointF(x, y)
                solo_r = getattr(self, "_solo_btn_rect", QRectF(hw - 77, 31, 19, 16))
                live_r = getattr(self, "_live_btn_rect", QRectF(hw - 56, 31, 49, 16))
                if solo_r.contains(pt):
                    self.timeline_view.set_active_track(self.track)
                    self.track.solo = not bool(getattr(self.track, "solo", False))
                    for lane in self.timeline_view.track_lane_widgets:
                        lane.update()
                    win = self.window()
                    if hasattr(win, "_render_current_frame"):
                        win._render_current_frame()
                    if hasattr(win, "status_bar"):
                        win.status_bar.show_message(f"Solo {'AKTIF' if self.track.solo else 'OFF'}: {self.track.name}")
                    return
                if live_r.contains(pt):
                    self.timeline_view.set_active_track(self.track)
                    self._open_live_device_dropdown(event.globalPosition().toPoint())
                    return
                # Start pending header click / drag-to-reorder up/down
                self._hdr_drag_pending = True
                self._hdr_drag_active = False
                self._hdr_press_local = pt
                self._hdr_was_active = was_active
                self.setCursor(Qt.CursorShape.OpenHandCursor)
                return

            if getattr(self.track, "locked", False):
                win = self.window()
                if hasattr(win, "status_bar"):
                    win.status_bar.show_message(f"Track '{self.track.name}' terkunci (klik ikon 🔒 untuk membuka)")
                return

            clicked_clip = None
            edge_hit = None
            click_t = self.ruler.x_to_time(x)
            pad_t = 12.0 / max(1.0, self.ruler.pixels_per_second)
            cand_clips = list(reversed(self._get_clips_in_window(click_t - pad_t, click_t + pad_t)))
            # Prioritize already-selected clips so dragging an edge right next to an adjacent cut clip hits the selected clip cleanly!
            sel_set = set(self.timeline_view.selected_clips)
            cand_clips.sort(key=lambda c_it: 0 if c_it in sel_set else 1)
            for clip in cand_clips:
                zone = self._get_clip_zone(clip, x, y)
                if zone != "none":
                    clicked_clip = clip
                    edge_hit = zone
                    break

            modifiers = event.modifiers()
            is_ctrl = bool(modifiers & Qt.KeyboardModifier.ControlModifier)
            is_shift = bool(modifiers & Qt.KeyboardModifier.ShiftModifier)
            is_ctrl_shift = is_ctrl or is_shift

            if clicked_clip:
                self._pre_drag_state = self.project.to_dict()
                if is_shift and getattr(self.timeline_view, "_last_click_anchor", None) is not None:
                    # Cross-device Shift+Click range selection (e.g., Device 4 -> Shift+Click Device 1 selects 4, 3, 2, 1!)
                    anchor_track, anchor_clip = self.timeline_view._last_click_anchor
                    tracks = self.project.tracks
                    if anchor_track in tracks and self.track in tracks:
                        i1 = tracks.index(anchor_track)
                        i2 = tracks.index(self.track)
                        lo_tr, hi_tr = (i1, i2) if i1 <= i2 else (i2, i1)
                        t_lo = min(anchor_clip.start_time, clicked_clip.start_time)
                        t_hi = max(anchor_clip.end_time, clicked_clip.end_time)
                        range_sel = []
                        for tr_i in range(lo_tr, hi_tr + 1):
                            tr_obj = tracks[tr_i]
                            for c_obj in tr_obj.clips:
                                # Select clips overlapping the time window between anchor & clicked clip
                                if c_obj.end_time > t_lo + 0.01 and c_obj.start_time < t_hi - 0.01:
                                    if c_obj not in range_sel:
                                        range_sel.append(c_obj)
                        if clicked_clip not in range_sel:
                            range_sel.append(clicked_clip)
                        if is_ctrl:
                            for c_obj in range_sel:
                                if c_obj not in self.timeline_view.selected_clips:
                                    self.timeline_view.selected_clips.append(c_obj)
                        else:
                            self.timeline_view.selected_clips = range_sel
                    else:
                        if clicked_clip not in self.timeline_view.selected_clips:
                            self.timeline_view.selected_clips.append(clicked_clip)
                elif is_ctrl:
                    # Defer Ctrl+Click multi-select toggle until release so Ctrl+Drag clones clip(s) cleanly!
                    self._ctrl_click_clip = clicked_clip
                    self._ctrl_was_selected = (clicked_clip in self.timeline_view.selected_clips)
                    self._ctrl_press_pos = event.position()
                    self._ctrl_drag_cloned = False
                    if not self._ctrl_was_selected:
                        self.timeline_view.selected_clips.append(clicked_clip)
                    self.timeline_view._last_click_anchor = (self.track, clicked_clip)
                else:
                    self._ctrl_click_clip = None
                    self._ctrl_drag_cloned = False
                    if clicked_clip not in self.timeline_view.selected_clips:
                        self.timeline_view.selected_clips = [clicked_clip]
                    self.timeline_view._last_click_anchor = (self.track, clicked_clip)

                self.dragged_clip = clicked_clip
                self.drag_offset_x = x - self.ruler.time_to_x(clicked_clip.start_time)
                self._initial_clip_starts = {c: c.start_time for c in self.timeline_view.selected_clips}
                self._initial_clip_geoms = {
                    c: (c.start_time, c.duration, float(getattr(c, "offset_time", 0.0)))
                    for c in self.timeline_view.selected_clips
                }
                self._initial_clip_track_idx = {}
                for _ti, _trk in enumerate(self.project.tracks):
                    for _c in self.timeline_view.selected_clips:
                        if _c in _trk.clips:
                            self._initial_clip_track_idx[_c] = _ti
                self._drag_start_track_idx = self._initial_clip_track_idx.get(clicked_clip, self.project.tracks.index(self.track) if self.track in self.project.tracks else 0)
                self._last_applied_track_delta = 0
                self._drag_start_time = clicked_clip.start_time
                self.timeline_view.update_all_lanes()
                try:
                    self.clip_selected.emit(clicked_clip)
                except Exception as e_sel:
                    print(f"Warning on clip_selected: {e_sel}")

                if edge_hit in ("left", "right"):
                    self.resize_edge = edge_hit
                    self.is_vertical_cloning = False
                    self.current_drag_lane = None
                    self.setCursor(Qt.CursorShape.SizeHorCursor)
                elif edge_hit in ("top", "bottom") and not is_ctrl:
                    self.is_vertical_cloning = True
                    self.resize_edge = None
                    self.current_drag_lane = self
                    self.vertical_clone_target_lanes = []
                    self.vertical_clone_target_offsets = {}
                    self.vertical_clone_start_x = float(event.globalPosition().x())
                    self.vertical_clone_step_dt = 0.0
                    self.setCursor(Qt.CursorShape.SizeAllCursor)
                    self.timeline_view._start_vclone_autoscroll(self, event.globalPosition().toPoint())
                else:
                    self.is_vertical_cloning = False
                    self.resize_edge = None
                    self.current_drag_lane = self
                    self.setCursor(Qt.CursorShape.ClosedHandCursor)
            else:
                # Rubberband selection initiated on empty lane area (Requirement 3)
                self.is_rubberbanding = True
                self.timeline_view.start_rubberband(event.globalPosition().toPoint(), clear_selection=(not is_ctrl_shift))

            self.timeline_view.update_all_lanes()

    def mouseMoveEvent(self, event: QMouseEvent):
        # Handle Rubberband box resizing
        if self.is_rubberbanding:
            self.timeline_view.update_rubberband(event.globalPosition().toPoint())
            return

        # Handle Floating Paste cursor position tracking (Requirement 7 & Turn 31 + Multi-Device Phase 2)
        if getattr(self.timeline_view, "is_floating_paste", False):
            tv = self.timeline_view
            gpos = event.globalPosition().toPoint()
            tv.floating_mouse_pos = gpos
            if tv.floating_phase == "position":
                tv.floating_target_lane = self
            elif tv.floating_phase == "duration":
                tv._update_floating_duration_from_pos(gpos)
            tv.playhead_overlay.update()
            self.setCursor(Qt.CursorShape.CrossCursor)
            return

        x = event.position().x()
        y = event.position().y()
        hw = self.ruler.header_width

        # Handle Track Header Drag-to-Reorder Up/Down
        if getattr(self, "_hdr_drag_pending", False) or getattr(self, "_hdr_drag_active", False):
            if not self._hdr_drag_active:
                if (event.position() - self._hdr_press_local).manhattanLength() >= 6.0:
                    self._hdr_drag_active = True
                    self.setCursor(Qt.CursorShape.ClosedHandCursor)
                    self.update()
            if self._hdr_drag_active:
                self.setCursor(Qt.CursorShape.ClosedHandCursor)
                self.timeline_view._update_track_reorder_drag(self, event.globalPosition().toPoint())
            return

        # Hover state when not dragging (O(log N) search + cursor change guard)
        if not self.dragged_clip:
            hover_cursor = Qt.CursorShape.ArrowCursor
            new_hov_id = None
            new_hov_zone = None
            if x < hw:
                pt = QPointF(x, y)
                solo_r = getattr(self, "_solo_btn_rect", QRectF(hw - 77, 31, 19, 16))
                live_r = getattr(self, "_live_btn_rect", QRectF(hw - 56, 31, 49, 16))
                if not solo_r.contains(pt) and not live_r.contains(pt):
                    hover_cursor = Qt.CursorShape.OpenHandCursor
            elif x >= hw:
                pps = max(1.0, self.ruler.pixels_per_second)
                hover_t = self.ruler.x_to_time(x)
                pad_t = 12.0 / pps
                lo_t = hover_t - pad_t
                hi_t = hover_t + pad_t
                for clip in self._get_clips_in_window(lo_t, hi_t):
                    if clip.start_time > hi_t or clip.end_time < lo_t:
                        continue
                    zone = self._get_clip_zone(clip, x, y)
                    if zone != "none":
                        new_hov_id = clip.id
                        new_hov_zone = zone
                    if zone in ("left", "right"):
                        hover_cursor = Qt.CursorShape.SizeHorCursor
                        break
                    elif zone in ("top", "bottom"):
                        hover_cursor = Qt.CursorShape.SizeVerCursor
                        break
                    elif zone == "body":
                        hover_cursor = Qt.CursorShape.OpenHandCursor
                        break
            if self._hovered_clip_id != new_hov_id or self._hovered_zone != new_hov_zone:
                self._hovered_clip_id = new_hov_id
                self._hovered_zone = new_hov_zone
                self.update()
            if self._last_hover_cursor != hover_cursor:
                self._last_hover_cursor = hover_cursor
                self.setCursor(hover_cursor)
            return

        # Handle Vertical Cloning / Duplicate across unlimited tracks spanning cursor + Auto-Scroll!
        if getattr(self, "is_vertical_cloning", False):
            self.setCursor(Qt.CursorShape.SizeVerCursor)
            global_pos = event.globalPosition().toPoint()
            self.timeline_view._update_vclone_drag(self, global_pos)
            return

        # Dragging / Resizing (supports multi-clip resize across ALL selected devices!)
        drag_moved = False
        geoms = getattr(self, "_initial_clip_geoms", None) or {
            self.dragged_clip: (self.dragged_clip.start_time, self.dragged_clip.duration, float(getattr(self.dragged_clip, "offset_time", 0.0)))
        }
        init_s0, init_d0, init_o0 = geoms.get(
            self.dragged_clip,
            (self.dragged_clip.start_time, self.dragged_clip.duration, float(getattr(self.dragged_clip, "offset_time", 0.0)))
        )

        if self.resize_edge == "left":
            self.setCursor(Qt.CursorShape.SizeHorCursor)
            raw_start = self.ruler.x_to_time(x)
            snapped_start = self._get_snap_target(raw_start, snap_px=10.0, exclude_clip=self.dragged_clip)
            new_start = max(0.0, snapped_start)
            delta = new_start - init_s0
            for c, (cs, cd, co) in geoms.items():
                spd_c = max(0.05, float(getattr(c, "speed", 1.0)))
                is_mt = getattr(c, "asset_type", "") in ("video", "animation")
                t_scale = spd_c if is_mt else 1.0
                cand_s = max(0.0, cs + delta)
                if getattr(c, "asset_type", "") == "video":
                    min_s = cs - (co / spd_c)
                    cand_s = max(0.0, min_s, cand_s)
                c_end = cs + cd
                cand_d = c_end - cand_s
                if cand_d > 0.1:
                    actual_d = cand_s - cs
                    c.start_time = cand_s
                    c.duration = cand_d
                    c.offset_time = max(0.0, co + actual_d * t_scale)
                    drag_moved = True
        elif self.resize_edge == "right":
            self.setCursor(Qt.CursorShape.SizeHorCursor)
            raw_end = self.ruler.x_to_time(x)
            snapped_end = self._get_snap_target(raw_end, snap_px=10.0, exclude_clip=self.dragged_clip)
            delta_d = (snapped_end - init_s0) - init_d0
            for c, (cs, cd, co) in geoms.items():
                cand_d = cd + delta_d
                # Allow freely extending video/canvas clips beyond single-pass length (read_video_frame loops seamlessly!)
                if cand_d > 0.1:
                    c.duration = cand_d
                    drag_moved = True
        else:
            # Ctrl + Drag = Copy/Duplicate selected clip(s) cleanly (while Ctrl + Click without drag stays multi-select!)
            if getattr(self, "_ctrl_click_clip", None) is not None and not getattr(self, "_ctrl_drag_cloned", False):
                p0 = getattr(self, "_ctrl_press_pos", None)
                dist_px = ((x - p0.x()) ** 2 + (event.position().y() - p0.y()) ** 2) ** 0.5 if p0 is not None else 0.0
                if dist_px < 6.0:
                    return
                import uuid
                src_clips = list(self.timeline_view.selected_clips)
                if self.dragged_clip not in src_clips:
                    src_clips.append(self.dragged_clip)
                cloned_list = []
                new_dragged = self.dragged_clip
                for sc in src_clips:
                    owner_trk = None
                    for trk in self.project.tracks:
                        if sc in trk.clips:
                            owner_trk = trk
                            break
                    if owner_trk is None:
                        continue
                    cl = TimelineClipModel.from_dict(sc.to_dict())
                    cl.id = str(uuid.uuid4())[:8]
                    owner_trk.clips.append(cl)
                    cloned_list.append(cl)
                    if sc is self.dragged_clip:
                        new_dragged = cl
                if cloned_list:
                    self.timeline_view.selected_clips = cloned_list
                    self.dragged_clip = new_dragged
                    self._initial_clip_starts = {c: c.start_time for c in cloned_list}
                    self._initial_clip_geoms = {
                        c: (c.start_time, c.duration, float(getattr(c, "offset_time", 0.0)))
                        for c in cloned_list
                    }
                    self._initial_clip_track_idx = {}
                    for _ti, _trk in enumerate(self.project.tracks):
                        for _c in cloned_list:
                            if _c in _trk.clips:
                                self._initial_clip_track_idx[_c] = _ti
                    self._drag_start_track_idx = self._initial_clip_track_idx.get(new_dragged, self._drag_start_track_idx)
                    self._last_applied_track_delta = 0
                    self._drag_start_time = new_dragged.start_time
                    self._ctrl_drag_cloned = True
                    win = self.window()
                    if hasattr(win, "status_bar"):
                        win.status_bar.show_message(f"Ctrl+Geser: Duplikat {len(cloned_list)} materi")

            self.setCursor(Qt.CursorShape.DragCopyCursor if getattr(self, "_ctrl_drag_cloned", False) else Qt.CursorShape.SizeAllCursor)
            raw_start = self.ruler.x_to_time(x - self.drag_offset_x)
            snapped_start = self._get_snap_target(raw_start, snap_px=10.0, exclude_clip=self.dragged_clip)
            if snapped_start != raw_start:
                new_start = max(0.0, snapped_start)
            else:
                raw_end = raw_start + self.dragged_clip.duration
                snapped_end = self._get_snap_target(raw_end, snap_px=10.0, exclude_clip=self.dragged_clip)
                if snapped_end != raw_end:
                    new_start = max(0.0, snapped_end - self.dragged_clip.duration)
                else:
                    new_start = max(0.0, raw_start)

            # Move all selected clips together by delta_t (Requirement 10)
            delta_t = new_start - getattr(self, "_drag_start_time", self.dragged_clip.start_time)
            init_starts = getattr(self, "_initial_clip_starts", {self.dragged_clip: self.dragged_clip.start_time})
            min_possible_dt = -min(init_starts.values()) if init_starts else 0.0
            actual_dt = max(min_possible_dt, delta_t)

            for c, init_t in init_starts.items():
                c.start_time = max(0.0, init_t + actual_dt)

            # Cross-track vertical movement preserving relative track spacing for ALL selected clips!
            global_pos = event.globalPosition().toPoint()
            self._apply_vertical_track_move(global_pos)

            drag_moved = True

        self._drag_last_x = float(x)
        self._drag_last_y = float(event.position().y())
        self._drag_last_global = event.globalPosition().toPoint()
        self._ensure_clip_autoscroll_timer(True)

        if drag_moved:
            now_d = time.perf_counter()
            if (now_d - self._last_drag_emit_t) >= 0.025:
                self._last_drag_emit_t = now_d
                self.clip_modified.emit()
        if len(self.timeline_view.selected_clips) > 1 or self.resize_edge is None:
            self.timeline_view.update_all_lanes()
        else:
            self.update()

    def mouseReleaseEvent(self, event: QMouseEvent):
        if getattr(self, "_hdr_drag_pending", False) or getattr(self, "_hdr_drag_active", False):
            was_dragging = bool(self._hdr_drag_active)
            was_active = bool(self._hdr_was_active)
            self._hdr_drag_pending = False
            self._hdr_drag_active = False
            if was_dragging:
                self.timeline_view._finish_track_reorder_drag(self)
                self.setCursor(Qt.CursorShape.ArrowCursor)
                return
            if self.timeline_view.selected_clips:
                self.timeline_view.clear_selection()
            if was_active:
                self.timeline_view.set_active_track(None)
            else:
                self.timeline_view.set_active_track(self.track)
            self.setCursor(Qt.CursorShape.OpenHandCursor)
            return

        if getattr(self.timeline_view, "is_floating_paste", False):
            tv = self.timeline_view
            if event.button() == Qt.MouseButton.LeftButton and tv.floating_phase == "duration":
                if getattr(tv, "_floating_press_active", False):
                    tv._floating_press_active = False
                    cur_pos = event.globalPosition().toPoint()
                    press_start = getattr(tv, "_floating_press_start_pos", None)
                    if press_start and (cur_pos - press_start).manhattanLength() > 20 and tv.floating_duration >= 0.3:
                        tv.execute_floating_duration_commit()
                        return

        if self.is_rubberbanding:
            self.is_rubberbanding = False
            self.timeline_view.finish_rubberband()
            self.setCursor(Qt.CursorShape.ArrowCursor)
            return

        # Finish Vertical Cloning / Wave Effect Duplicate across all spanned target tracks
        if getattr(self, "is_vertical_cloning", False):
            self.is_vertical_cloning = False
            self.timeline_view._stop_vclone_autoscroll()
            targets = list(getattr(self, "vertical_clone_target_lanes", []))
            offsets = dict(getattr(self, "vertical_clone_target_offsets", {}))
            self.vertical_clone_target_lanes = []
            self.vertical_clone_target_offsets = {}
            self.vertical_clone_step_dt = 0.0
            if targets and self.dragged_clip:
                self.project.push_undo_state()
                import uuid
                sel_set_v = set(self.timeline_view.selected_clips)
                src_clips_v = [cl for cl in self.track.clips if cl in sel_set_v] if (self.dragged_clip in sel_set_v) else [self.dragged_clip]
                if not src_clips_v:
                    src_clips_v = [self.dragged_clip]
                newly_cloned: List[TimelineClipModel] = []
                for tgt in targets:
                    rel_dt = float(offsets.get(tgt, self.dragged_clip.start_time)) - float(self.dragged_clip.start_time)
                    for sc in src_clips_v:
                        cloned = TimelineClipModel.from_dict(sc.to_dict())
                        cloned.id = str(uuid.uuid4())[:8]
                        cloned.start_time = max(0.0, float(sc.start_time) + rel_dt)
                        tgt.track.add_clip(cloned)
                        tgt.track.resolve_clip_overlaps(cloned)
                        newly_cloned.append(cloned)
                if newly_cloned:
                    self.timeline_view.selected_clips = list(src_clips_v) + newly_cloned
                self.project.sync_end_range_after_edit()
                self.project.is_modified = True
                self.timeline_view.set_active_track(targets[-1].track)
                self.clip_modified.emit()
            self.dragged_clip = None
            self.current_drag_lane = None
            self.resize_edge = None
            self.timeline_view.update_all_lanes()
            self.timeline_view.playhead_overlay.update()
            self.setCursor(Qt.CursorShape.ArrowCursor)
            return

        if self.dragged_clip:
            # Pure Ctrl + Click (no drag moved >= 6px) -> toggle multi-selection cleanly!
            ctrl_c = getattr(self, "_ctrl_click_clip", None)
            if ctrl_c is not None and not getattr(self, "_ctrl_drag_cloned", False):
                if getattr(self, "_ctrl_was_selected", False) and ctrl_c in self.timeline_view.selected_clips:
                    self.timeline_view.selected_clips.remove(ctrl_c)
                self._ctrl_click_clip = None
                self._ctrl_drag_cloned = False
                self._pre_drag_state = None
                self.dragged_clip = None
                self.current_drag_lane = None
                self.resize_edge = None
                self._initial_clip_starts = {}
                self.timeline_view.update_all_lanes()
                self.unsetCursor()
                self._last_hover_cursor = None
                return
            self._ctrl_click_clip = None
            self._ctrl_drag_cloned = False

            # Auto-Trim / Auto-Cut overlaps (Requirement 1 & 9 & 10)
            final_track = self.current_drag_lane.track if self.current_drag_lane else self.track
            final_track.resolve_clip_overlaps(self.dragged_clip)
            # Resolve overlaps for other selected clips that were dragged
            init_clips = getattr(self, "_initial_clip_starts", {})
            for c in init_clips.keys():
                if c != self.dragged_clip:
                    for t in self.project.tracks:
                        if c in t.clips:
                            t.resolve_clip_overlaps(c)
                            break
            self._initial_clip_starts = {}

            if self._pre_drag_state:
                curr_state = self.project.to_dict()
                if self._pre_drag_state != curr_state:
                    self.project.push_undo_state(self._pre_drag_state)
                    win = self.window()
                    if hasattr(win, "_update_undo_redo_ui"):
                        win._update_undo_redo_ui()
                self._pre_drag_state = None

            self.dragged_clip = None
            self.current_drag_lane = None
            self.resize_edge = None
            self.project.sync_end_range_after_edit()
            self.clip_modified.emit()
            self.timeline_view.update_all_lanes()
            self.timeline_view.playhead_overlay.update()
        self.unsetCursor()
        self._last_hover_cursor = None
        self._ensure_clip_autoscroll_timer(False)

    def _ensure_clip_autoscroll_timer(self, active: bool):
        if not hasattr(self, "_clip_autoscroll_timer"):
            self._clip_autoscroll_timer = QTimer(self)
            self._clip_autoscroll_timer.setInterval(25)
            self._clip_autoscroll_timer.timeout.connect(self._on_clip_autoscroll_tick)
        if active:
            if not self._clip_autoscroll_timer.isActive():
                self._clip_autoscroll_timer.start()
        else:
            if self._clip_autoscroll_timer.isActive():
                self._clip_autoscroll_timer.stop()

    def _apply_vertical_track_move(self, global_pos: QPoint) -> bool:
        """Moves ALL selected clips vertically across tracks preserving their exact relative track spacing (no skipping!)."""
        if self.dragged_clip is None or self.resize_edge is not None or global_pos is None:
            return False
        tracks = self.project.tracks
        if len(tracks) <= 1:
            return False
        target_lane = self.timeline_view.get_lane_at_global_pos(global_pos)
        if target_lane is None or target_lane.track not in tracks:
            return False
        target_idx = tracks.index(target_lane.track)
        init_map = getattr(self, "_initial_clip_track_idx", None)
        if not init_map:
            init_map = {}
            for ti, trk in enumerate(tracks):
                for c in self.timeline_view.selected_clips:
                    if c in trk.clips:
                        init_map[c] = ti
            self._initial_clip_track_idx = init_map
            self._drag_start_track_idx = init_map.get(self.dragged_clip, target_idx)

        raw_delta = target_idx - getattr(self, "_drag_start_track_idx", target_idx)
        # Clamp delta so EVERY selected clip stays safely within [0 .. len(tracks) - 1]
        min_idx = min(init_map.values()) if init_map else 0
        max_idx = max(init_map.values()) if init_map else 0
        clamped_delta = max(-min_idx, min((len(tracks) - 1) - max_idx, raw_delta))

        if clamped_delta == getattr(self, "_last_applied_track_delta", 0):
            return False

        # Move every selected clip cleanly to its exact destination track
        for clip_obj, orig_ti in init_map.items():
            dest_ti = orig_ti + clamped_delta
            dest_trk = tracks[dest_ti]
            for trk in tracks:
                if trk is not dest_trk and clip_obj in trk.clips:
                    trk.clips.remove(clip_obj)
            if clip_obj not in dest_trk.clips:
                dest_trk.clips.append(clip_obj)

        self._last_applied_track_delta = clamped_delta
        dragged_dest_ti = init_map.get(self.dragged_clip, target_idx) + clamped_delta
        lanes = self.timeline_view.track_lane_widgets
        if 0 <= dragged_dest_ti < len(lanes):
            self.current_drag_lane = lanes[dragged_dest_ti]
            self.timeline_view.active_track = tracks[dragged_dest_ti]
        return True

    def _on_clip_autoscroll_tick(self):
        if self.dragged_clip is None or getattr(self, "is_vertical_cloning", False):
            self._ensure_clip_autoscroll_timer(False)
            return
        x = getattr(self, "_drag_last_x", None)
        gpos = getattr(self, "_drag_last_global", None)
        tv = self.timeline_view
        if x is None or tv is None or not hasattr(tv, "h_scrollbar"):
            return
        hbar = tv.h_scrollbar
        hw = float(self.ruler.header_width)
        margin = 44.0
        left_edge = hw + margin
        right_edge = float(self.width()) - margin
        step_x = 0
        if x < left_edge:
            ratio = min(2.0, (left_edge - x) / margin)
            step_x = -max(6, int(round(26 * ratio)))
        elif x > right_edge:
            ratio = min(2.0, (x - right_edge) / margin)
            step_x = max(6, int(round(26 * ratio)))

        step_y = 0
        if self.resize_edge is None and gpos is not None and hasattr(tv, "scroll_tracks"):
            vp = tv.scroll_tracks.viewport()
            vy = vp.mapFromGlobal(gpos).y()
            margin_y = 28.0
            if vy < margin_y:
                step_y = -14
            elif vy > vp.height() - margin_y:
                step_y = 14

        scrolled = False
        if step_x != 0:
            new_val = max(hbar.minimum(), min(hbar.maximum(), hbar.value() + step_x))
            if new_val != hbar.value():
                hbar.setValue(new_val)
                scrolled = True
                # Re-apply clip drag/resize at new scrolled time smoothly
                geoms = getattr(self, "_initial_clip_geoms", None) or {
                    self.dragged_clip: (self.dragged_clip.start_time, self.dragged_clip.duration, float(getattr(self.dragged_clip, "offset_time", 0.0)))
                }
                init_s0, init_d0, _ = geoms.get(self.dragged_clip, (self.dragged_clip.start_time, self.dragged_clip.duration, 0.0))
                if self.resize_edge == "left":
                    new_s = max(0.0, self.ruler.x_to_time(x))
                    delta = new_s - init_s0
                    for c, (cs, cd, co) in geoms.items():
                        cand_s = max(0.0, cs + delta)
                        cand_d = (cs + cd) - cand_s
                        if cand_d > 0.1:
                            c.start_time = cand_s
                            c.duration = cand_d
                elif self.resize_edge == "right":
                    raw_end = self.ruler.x_to_time(x)
                    delta_d = (raw_end - init_s0) - init_d0
                    for c, (cs, cd, co) in geoms.items():
                        cand_d = cd + delta_d
                        if cand_d > 0.1:
                            c.duration = cand_d
                else:
                    raw_start = max(0.0, self.ruler.x_to_time(x - self.drag_offset_x))
                    delta_t = raw_start - getattr(self, "_drag_start_time", self.dragged_clip.start_time)
                    init_starts = getattr(self, "_initial_clip_starts", {self.dragged_clip: self.dragged_clip.start_time})
                    min_dt = -min(init_starts.values()) if init_starts else 0.0
                    actual_dt = max(min_dt, delta_t)
                    for c, init_t in init_starts.items():
                        c.start_time = max(0.0, init_t + actual_dt)

        if step_y != 0 and hasattr(tv, "scroll_tracks"):
            vbar = tv.scroll_tracks.verticalScrollBar()
            new_v = max(vbar.minimum(), min(vbar.maximum(), vbar.value() + step_y))
            if new_v != vbar.value():
                vbar.setValue(new_v)
                scrolled = True
            if gpos is not None:
                self._apply_vertical_track_move(gpos)

        if scrolled:
            self.timeline_view.update_all_lanes()

    def leaveEvent(self, event):
        changed = (self._hovered_clip_id is not None or self._hovered_zone is not None)
        self._hovered_clip_id = None
        self._hovered_zone = None
        self._last_hover_cursor = None
        self.unsetCursor()
        if changed:
            self.update()
        super().leaveEvent(event)
        super().leaveEvent(event)

    def keyPressEvent(self, event: QKeyEvent):
        if event.key() in (Qt.Key.Key_Delete, Qt.Key.Key_Backspace):
            self.timeline_view.delete_selected_clips()
            return

        if event.modifiers() & Qt.KeyboardModifier.ControlModifier:
            k = event.key()
            win = self.window()
            if k == Qt.Key.Key_C:
                if hasattr(win, "copy_selection"): win.copy_selection()
                return
            elif k == Qt.Key.Key_V:
                if hasattr(win, "paste_selection"): win.paste_selection()
                return
            elif k == Qt.Key.Key_A:
                if hasattr(win, "select_all"): win.select_all()
                return
            elif k == Qt.Key.Key_Z:
                if event.modifiers() & Qt.KeyboardModifier.ShiftModifier:
                    if hasattr(win, "redo"): win.redo()
                else:
                    if hasattr(win, "undo"): win.undo()
                return
            elif k == Qt.Key.Key_Y:
                if hasattr(win, "redo"): win.redo()
                return
            elif k == Qt.Key.Key_S:
                if event.modifiers() & Qt.KeyboardModifier.ShiftModifier:
                    if hasattr(win, "save_as_dialog"): win.save_as_dialog()
                else:
                    if hasattr(win, "save_project"): win.save_project()
                return

        super().keyPressEvent(event)

    def mouseDoubleClickEvent(self, event: QMouseEvent):
        if event.button() == Qt.MouseButton.LeftButton:
            x = event.position().x()
            if x < self.ruler.header_width:
                self._prompt_rename_track()
                return
            t_click = self.ruler.x_to_time(x)
            for clip in self.track.clips:
                if clip.start_time <= t_click <= clip.end_time:
                    if str(getattr(clip, "title", "") or "").startswith("[CANVAS]"):
                        from ..core.pro_license import is_owner_pro_enabled
                        if is_owner_pro_enabled():
                            self.timeline_view.selected_clips = [clip]
                            self.timeline_view.update_all_lanes()
                            try:
                                self.clip_selected.emit(clip)
                            except Exception:
                                pass
                            win = self.window()
                            if hasattr(win, "_seek_to"):
                                win._seek_to(clip.start_time + min(0.1, clip.duration * 0.25))
                            elif hasattr(win, "project"):
                                win.project.playhead_time = clip.start_time + min(0.1, clip.duration * 0.25)
                            if hasattr(win, "simulator") and hasattr(win.simulator, "set_viewport_stage_mode"):
                                win.simulator.set_viewport_stage_mode("canvas")
                            return
                    break
        super().mouseDoubleClickEvent(event)

    def _prompt_rename_track(self):
        from PySide6.QtWidgets import QInputDialog
        new_name, ok = QInputDialog.getText(
            self,
            "Ubah Nama Device",
            "Nama baru untuk device ini:",
            text=self.track.name
        )
        if ok and new_name.strip():
            self.track.name = new_name.strip()
            self.project.is_modified = True
            self.timeline_view.track_name_changed.emit(self.track)
            self.timeline_view.update_all_lanes()

    def contextMenuEvent(self, event: QContextMenuEvent):
        menu = QMenu(self)
        win = self.window()
        t_cur = self.ruler.x_to_time(event.pos().x())
        clicked_clip = next((c for c in self.track.clips if c.start_time <= t_cur <= c.end_time), None)
        cgid = None
        if clicked_clip is not None and isinstance(getattr(clicked_clip, "canvas_meta", None), dict):
            cgid = clicked_clip.canvas_meta.get("canvas_group_id")
        if not cgid:
            for c_sel in self.timeline_view.selected_clips:
                if isinstance(getattr(c_sel, "canvas_meta", None), dict) and c_sel.canvas_meta.get("canvas_group_id"):
                    cgid = c_sel.canvas_meta.get("canvas_group_id")
                    break
        mct = getattr(self.timeline_view, "master_canvas_track", None)
        if cgid and mct is not None:
            from .master_canvas_studio import _find_group_entry, clone_master_canvas_group
            grp = _find_group_entry(self.project, str(cgid))
            if grp is not None:
                m_mc = menu.addMenu("✦ Master Canvas Layer")
                t_ph = float(getattr(self.project, "playhead_time", t_cur))
                split_t = t_ph if (grp["start_time"] + 0.05 < t_ph < grp["end_time"] - 0.05) else t_cur
                act_s = m_mc.addAction("✂ Split Layer (S)")
                act_s.setEnabled(grp["start_time"] + 0.05 < split_t < grp["end_time"] - 0.05)
                act_s.triggered.connect(lambda: mct.slice_group_at_time(grp["gid"], split_t))

                n_beats = sum(
                    1 for m in (getattr(self.project, "markers", None) or [])
                    if grp["start_time"] + 0.08 < float(m.time_sec) < grp["end_time"] - 0.08
                )
                act_bs = m_mc.addAction(f"⚡ Beat Split ({n_beats} Markings)" if n_beats else "⚡ Beat Split (Follow Markings)")
                act_bs.setEnabled(n_beats > 0)
                act_bs.triggered.connect(lambda: mct.beat_split_group(grp["gid"]))

                trim_t = t_ph if (grp["start_time"] < t_ph < grp["end_time"]) else t_cur
                act_ql = m_mc.addAction("⇤ Trim Start (Q)")
                act_ql.setEnabled(grp["start_time"] + 0.02 < trim_t < grp["end_time"] - 0.05)
                act_ql.triggered.connect(lambda: mct.crop_group_left_at_time(grp["gid"], trim_t))

                act_wr = m_mc.addAction("⇥ Trim End (W)")
                act_wr.setEnabled(grp["start_time"] + 0.05 < trim_t < grp["end_time"] - 0.02)
                act_wr.triggered.connect(lambda: mct.crop_group_right_at_time(grp["gid"], trim_t))

                m_mc.addSeparator()
                act_cl = m_mc.addAction("⧉ Clone Layer (Ctrl+D)")
                act_cl.triggered.connect(lambda: (clone_master_canvas_group(self.project, grp["gid"], target_start=grp["end_time"], push_undo=True), self.timeline_view.refresh_tracks(), mct.update()))
                act_sw = m_mc.addAction("🔄 Swap Visual...")
                act_sw.triggered.connect(lambda: mct._prompt_swap_visual_for_group(grp["gid"]))
                menu.addSeparator()

        if self.timeline_view.selected_clips and hasattr(win, "copy_selection"):
            act_copy = menu.addAction(f"Salin {len(self.timeline_view.selected_clips)} Klip Terpilih (Ctrl+C)")
            act_copy.triggered.connect(win.copy_selection)
            act_save_preset = menu.addAction("★ Simpan ke Preset Saya (Combo)...")
            act_save_preset.triggered.connect(lambda: win.save_selected_clip_as_preset() if hasattr(win, "save_selected_clip_as_preset") else None)
        if getattr(win, "clipboard_clips", None) and hasattr(win, "paste_selection"):
            act_paste = menu.addAction(f"Tempel {len(win.clipboard_clips)} Klip (Ctrl+V)")
            act_paste.triggered.connect(win.paste_selection)
        if self.timeline_view.selected_clips or getattr(win, "clipboard_clips", None):
            menu.addSeparator()
        act_rename = menu.addAction(f"Ubah Nama Device '{self.track.name}'...")
        act_rename.triggered.connect(self._prompt_rename_track)
        is_lk = bool(getattr(self.track, "locked", False))
        act_lock = menu.addAction("🔓 Buka Kunci Track" if is_lk else "🔒 Kunci Track")
        act_lock.triggered.connect(self._toggle_track_lock_ctx)
        act_dup = menu.addAction("Duplikat Device (Ctrl+D)")
        act_dup.triggered.connect(self.timeline_view.duplicate_active_track)
        act_up = menu.addAction("↑ Naikkan Urutan Device")
        act_up.triggered.connect(lambda: self.timeline_view.move_track_step(self.track.id, -1))
        act_dn = menu.addAction("↓ Turunkan Urutan Device")
        act_dn.triggered.connect(lambda: self.timeline_view.move_track_step(self.track.id, 1))
        menu.addSeparator()
        if self.timeline_view.selected_clips:
            act_del_clips = menu.addAction(f"Hapus {len(self.timeline_view.selected_clips)} Klip Terpilih (Del)")
            act_del_clips.triggered.connect(self.timeline_view.delete_selected_clips)
        act_del_track = menu.addAction(f"Hapus Device '{self.track.name}'")
        act_del_track.triggered.connect(lambda: self.track_deleted.emit(self.track.id))
        menu.exec(event.globalPos())

    def _toggle_track_lock_ctx(self):
        self.track.locked = not bool(getattr(self.track, "locked", False))
        self.update()
        win = self.window()
        if hasattr(win, "status_bar"):
            win.status_bar.show_message(f"Track {'TERKUNCI 🔒' if self.track.locked else 'DIBUKA'}: {self.track.name}")

    def _assign_live_device(self, port_name: Optional[str], dev_label: str = ""):
        """Assigns or clears physical USB controller target for real-time Live Control of this track."""
        win = self.window()
        if port_name:
            for trk in (getattr(self.project, "tracks", None) or []):
                if trk is not self.track and getattr(trk, "live_port", None) == port_name:
                    trk.live_port = None
                    trk.live_device_name = ""
            self.track.live_port = str(port_name)
            self.track.live_device_name = str(dev_label or port_name)
        else:
            self.track.live_port = None
            self.track.live_device_name = ""
        self.project.is_modified = True
        for ln in self.timeline_view.track_lane_widgets:
            ln.update()
        if win and hasattr(win, "on_track_live_port_assigned"):
            win.on_track_live_port_assigned(self.track)

    def _open_live_device_dropdown(self, global_pos):
        """Shows connected MixTrix USB Controllers dropdown so user can route Live Control to an exact unit."""
        win = self.window()
        devices = win.get_connected_live_devices(refresh=True) if (win and hasattr(win, "get_connected_live_devices")) else []
        menu = QMenu(self)
        menu.setStyleSheet("""
            QMenu {
                background-color: #0b1120; color: #e2e8f0; border: 1px solid #2a3c60;
                border-radius: 6px; padding: 4px; font-size: 11px;
            }
            QMenu::item { padding: 6px 14px; border-radius: 4px; }
            QMenu::item:selected { background-color: #164e63; color: #ffffff; }
            QMenu::item:disabled { color: #64748b; }
        """)
        cur_port = getattr(self.track, "live_port", None)
        act_off = menu.addAction("✖ Tidak Terhubung / Matikan Live Control")
        act_off.setCheckable(True)
        act_off.setChecked(cur_port is None)
        act_off.triggered.connect(lambda: self._assign_live_device(None, ""))
        menu.addSeparator()

        if devices:
            for d in devices:
                p_name = str(d.get("port") or "")
                ssid = str(d.get("ssid") or d.get("description") or p_name)
                dtype = str(d.get("dev_type") or "")
                owner = next(
                    (t for t in (getattr(self.project, "tracks", None) or []) if t is not self.track and getattr(t, "live_port", None) == p_name),
                    None,
                )
                suffix = f" [dipakai {owner.name}]" if owner else ""
                type_tag = f" • {dtype}" if dtype else ""
                txt = f"⚡ {ssid} ({p_name}){type_tag}{suffix}"
                act = menu.addAction(txt)
                act.setCheckable(True)
                act.setChecked(cur_port == p_name)
                act.triggered.connect(lambda _c=False, pn=p_name, lb=ssid: self._assign_live_device(pn, lb))
        else:
            act_none = menu.addAction("Tidak ada device MixTrix terhubung USB")
            act_none.setEnabled(False)

        menu.addSeparator()
        act_rescan = menu.addAction("🔄 Scan Ulang USB Device")
        act_rescan.triggered.connect(
            lambda: (win._poll_usb_devices(force_telemetry=True) if (win and hasattr(win, "_poll_usb_devices")) else None, self._open_live_device_dropdown(global_pos))
        )
        menu.exec(global_pos)

    def dragEnterEvent(self, event):
        try:
            if event.mimeData().hasFormat("application/x-trisuka-asset") or event.mimeData().hasUrls():
                pos = event.position().toPoint() if hasattr(event, "position") else event.pos()
                gpos = self.mapToGlobal(pos)
                overlay_pos = self.timeline_view.playhead_overlay.mapFromGlobal(gpos)
                self.timeline_view.drag_active = True
                self.timeline_view.drag_target_lane = self
                self.timeline_view.drag_hover_pos = overlay_pos
                if event.mimeData().hasFormat("application/x-trisuka-asset"):
                    try:
                        self.timeline_view.drag_asset_data = json.loads(bytes(event.mimeData().data("application/x-trisuka-asset")).decode("utf-8"))
                    except Exception:
                        self.timeline_view.drag_asset_data = None
                elif event.mimeData().hasUrls():
                    urls = event.mimeData().urls()
                    if urls:
                        lp = urls[0].toLocalFile()
                        self.timeline_view.drag_asset_data = {"title": os.path.basename(lp), "asset_type": "image", "asset_path": lp, "duration": 5.0}
                self.timeline_view.playhead_overlay.update()
                event.acceptProposedAction()
        except Exception as e:
            event.acceptProposedAction()

    def dragMoveEvent(self, event):
        try:
            if event.mimeData().hasFormat("application/x-trisuka-asset") or event.mimeData().hasUrls():
                pos = event.position().toPoint() if hasattr(event, "position") else event.pos()
                gpos = self.mapToGlobal(pos)
                overlay_pos = self.timeline_view.playhead_overlay.mapFromGlobal(gpos)
                self.timeline_view.drag_active = True
                self.timeline_view.drag_target_lane = self
                self.timeline_view.drag_hover_pos = overlay_pos
                self.timeline_view.autoscroll_at_global_pos(gpos)
                self.timeline_view.playhead_overlay.update()
                event.acceptProposedAction()
            else:
                event.ignore()
        except Exception:
            event.acceptProposedAction()

    def dragLeaveEvent(self, event):
        try:
            self.timeline_view.drag_active = False
            self.timeline_view.drag_target_lane = None
            self.timeline_view.drag_hover_pos = None
            self.timeline_view.drag_asset_data = None
            self.timeline_view.playhead_overlay.update()
        except Exception:
            pass
        super().dragLeaveEvent(event)

    def dropEvent(self, event):
        try:
            self.timeline_view.drag_active = False
            self.timeline_view.drag_target_lane = None
            self.timeline_view.drag_hover_pos = None
            self.timeline_view.drag_asset_data = None
            self.timeline_view.playhead_overlay.update()

            if getattr(self.track, "locked", False):
                event.ignore()
                win = self.window()
                if hasattr(win, "status_bar"):
                    win.status_bar.show_message(f"Track '{self.track.name}' terkunci (🔒) — buka kunci untuk drop materi.")
                return

            pos = event.position().toPoint() if hasattr(event, "position") else event.pos()
            x = pos.x()
            raw_start = max(0.0, self.ruler.x_to_time(x))
            start_time = self._get_snap_target(raw_start, snap_px=14.0)

            if event.mimeData().hasFormat("application/x-trisuka-asset"):
                data = json.loads(bytes(event.mimeData().data("application/x-trisuka-asset")).decode("utf-8"))
                title = data.get("title", "Asset")
                atype = data.get("asset_type", "image")
                apath = data.get("asset_path", "")
                dur = float(data.get("duration", 5.0))

                if isinstance(data.get("preset_clip"), dict) and isinstance(data["preset_clip"].get("clips"), list) and len(data["preset_clip"]["clips"]) >= 1:
                    # Multi-Clip Sequence Preset Combo -> Floating Copy-Paste Ghost preserving exact gaps, durations & tracks!
                    event.acceptProposedAction()
                    for ln in self.timeline_view.track_lane_widgets:
                        ln.dragged_clip = None
                        ln.is_rubberbanding = False
                    self.timeline_view._bg_rubberbanding = False
                    combo_clips = [dict(c) for c in data["preset_clip"]["clips"]]
                    self.timeline_view.floating_target_lane = self
                    self.timeline_view.floating_mouse_pos = self.mapToGlobal(pos)
                    self.timeline_view.start_floating_paste(combo_clips, fixed_duration=True)
                    self.timeline_view.playhead_overlay.update()
                    win = self.window()
                    if hasattr(win, "status_bar"):
                        win.status_bar.show_message(f"Preset Combo '{title}' ({len(combo_clips)} materi): geser kursor lalu klik 1x untuk menempel (Esc batal)")
                    return

                if isinstance(data.get("preset_clip"), dict):
                    clip_dict = dict(data["preset_clip"])
                    clip_dict["start_time"] = start_time
                    clip_dict.pop("id", None)
                else:
                    clip_dict = {
                        "title": title,
                        "asset_type": atype,
                        "asset_path": apath,
                        "start_time": start_time,
                        "duration": dur
                    }
                event.acceptProposedAction()
                # Reset any lingering drag/rubberband state on lanes so post-drop clicks are always 100% responsive
                for ln in self.timeline_view.track_lane_widgets:
                    ln.dragged_clip = None
                    ln.is_rubberbanding = False
                self.timeline_view._bg_rubberbanding = False
                clip_dict["duration"] = max(0.5, float(clip_dict.get("duration", 5.0)))
                self.timeline_view.floating_target_lane = self
                self.timeline_view.floating_mouse_pos = self.mapToGlobal(pos)
                self.timeline_view.start_floating_paste([clip_dict], fixed_duration=False)
                self.timeline_view.playhead_overlay.update()
                win = self.window()
                if hasattr(win, "status_bar"):
                    win.status_bar.show_message(f"Geser kursor lalu klik untuk menempatkan '{title}' (Esc untuk batal)")

            elif event.mimeData().hasUrls():
                urls = event.mimeData().urls()
                clip_dicts = []
                curr_t = start_time
                for u in urls:
                    lpath = u.toLocalFile()
                    if os.path.exists(lpath):
                        ext = os.path.splitext(lpath)[1].lower()
                        if ext == ".bin":
                            atype = "animation"
                            dur = 4.0
                        elif ext in (".mp4", ".avi", ".mov", ".webm", ".gif"):
                            atype = "video"
                            dur = FrameProcessor.get_video_duration(lpath, default=5.0)
                        elif ext in (".png", ".jpg", ".jpeg", ".webp", ".bmp"):
                            atype = "image"
                            dur = 4.0
                        else:
                            continue

                        clip_dicts.append({
                            "title": os.path.basename(lpath),
                            "asset_type": atype,
                            "asset_path": lpath,
                            "start_time": curr_t,
                            "duration": dur
                        })
                        curr_t += dur

                if clip_dicts:
                    event.acceptProposedAction()
                    for ln in self.timeline_view.track_lane_widgets:
                        ln.dragged_clip = None
                        ln.is_rubberbanding = False
                    self.timeline_view._bg_rubberbanding = False
                    for cd in clip_dicts:
                        cd["duration"] = max(0.5, float(cd.get("duration", 5.0)))
                    self.timeline_view.floating_target_lane = self
                    self.timeline_view.floating_mouse_pos = self.mapToGlobal(pos)
                    self.timeline_view.start_floating_paste(clip_dicts, fixed_duration=False)
                    self.timeline_view.playhead_overlay.update()
                    win = self.window()
                    if hasattr(win, "status_bar"):
                        win.status_bar.show_message(f"Geser kursor lalu klik untuk menempatkan {len(clip_dicts)} materi (Esc batal)")
        except Exception as e:
            print("Drop error:", e)


class AudioTrackWidget(QWidget):
    audio_dropped = Signal(str)
    audio_deleted = Signal()
    track_selected = Signal(object) # Emits TrackModel when clicked
    audio_offset_changed = Signal(float)
    audio_selected = Signal()

    def __init__(self, project: TrisukaProject, ruler: TimelineRulerWidget, parent=None):
        super().__init__(parent)
        self.project = project
        self.ruler = ruler
        self.setFixedHeight(42)
        self.setAcceptDrops(True)
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        self.waveform_peaks = np.zeros(0, dtype=np.float32)
        self.video_waveform_peaks = np.zeros(0, dtype=np.float32)
        self.video_path: Optional[str] = None
        self.video_duration: float = 0.0
        self.video_start_time: float = 0.0

        self.is_selected: bool = False
        self.is_collapsed: bool = False
        self._collapse_btn_rect = QRectF(0, 0, 0, 0)
        self.dragging_audio: bool = False
        self.drag_start_x: float = 0.0
        self.drag_start_offset: float = 0.0
        self._wave_cache_key: Optional[tuple] = None
        self._wave_cache_pix: Optional[QPixmap] = None
        self._font_title = QFont("Inter", 9, QFont.Weight.Bold)
        self._fm_title = QFontMetrics(self._font_title)
        self._font_dur = QFont("JetBrains Mono", 8)
        self._font_tag = QFont("JetBrains Mono", 7, QFont.Weight.Bold)
        self._font_empty = QFont("Inter", 9, QFont.Weight.Medium)

    def toggle_collapsed(self):
        self.is_collapsed = not self.is_collapsed
        self.setFixedHeight(24 if self.is_collapsed else 56)
        self._wave_cache_key = None
        self.update()
        tv = self.parent()
        if tv is not None and hasattr(tv, "playhead_overlay"):
            tv.playhead_overlay.update()

    def set_waveform(self, peaks: np.ndarray):
        self.waveform_peaks = peaks
        self._wave_cache_key = None
        self.update()

    def set_video_waveform(self, peaks: np.ndarray, duration: float, video_path: Optional[str] = None):
        self.video_waveform_peaks = peaks
        self.video_duration = duration
        self.video_path = video_path
        self._wave_cache_key = None
        self.update()

    @staticmethod
    def _build_wave_lines(peaks: np.ndarray, start_x_px: float, width_px: float, area_w: int, mid_y: float, max_amp: float, min_amp: float = 1.2) -> List[QLineF]:
        num_p = len(peaks)
        if num_p == 0 or width_px <= 0.0:
            return []
        c0 = max(0, int(start_x_px))
        c1 = min(area_w - 1, int(start_x_px + width_px))
        if c1 <= c0:
            return []
        cols = np.arange(c0, c1 + 1, 2, dtype=np.float32)
        if cols.size == 0:
            return []
        idx_s = np.clip(((cols - start_x_px) / width_px * num_p).astype(np.int32), 0, num_p - 1)
        idx_e = np.clip((((cols + 2.0) - start_x_px) / width_px * num_p).astype(np.int32), idx_s + 1, num_p)
        span = int(np.max(idx_e - idx_s)) if idx_s.size else 1
        if span <= 1:
            vals = peaks[idx_s]
        else:
            # Fast vectorized chunk max via reduceat on clamped monotonic indices
            vals = np.maximum.reduceat(peaks, idx_s)
            # Guard last bin if truncated early
            if idx_e[-1] < num_p:
                vals[-1] = float(np.max(peaks[idx_s[-1]:idx_e[-1]]))
        active = vals > 0.015
        if not np.any(active):
            return []
        act_cols = cols[active]
        amps = np.maximum(min_amp, vals[active] * max_amp)
        y0s = mid_y - amps
        y1s = mid_y + amps
        return [QLineF(float(cx), float(y0), float(cx), float(y1)) for cx, y0, y1 in zip(act_cols.tolist(), y0s.tolist(), y1s.tolist())]

    def _get_waveform_pixmap(self, area_w: int, h: int, has_audio: bool, has_video: bool) -> QPixmap:
        hw = self.ruler.header_width
        audio_start = float(getattr(self.project, "audio_start_time", 0.0))
        key = (
            area_w, h,
            round(self.ruler.scroll_x, 1),
            round(self.ruler.pixels_per_second, 3),
            round(audio_start, 3),
            round(self.project.audio_duration, 3),
            round(self.video_start_time, 3),
            round(self.video_duration, 3),
            len(self.waveform_peaks), id(self.waveform_peaks),
            len(self.video_waveform_peaks), id(self.video_waveform_peaks),
            bool(self.is_selected),
        )
        if self._wave_cache_key == key and self._wave_cache_pix is not None:
            return self._wave_cache_pix

        pix = QPixmap(area_w, h)
        pix.fill(QColor(7, 10, 16))
        p = QPainter(pix)
        p.setRenderHint(QPainter.RenderHint.Antialiasing, False)
        p.setPen(QColor(18, 26, 38))
        p.drawLine(0, 0, area_w, 0)

        if self.is_selected:
            p.setPen(QPen(QColor(0, 229, 255, 230), 1.5))
            p.setBrush(Qt.BrushStyle.NoBrush)
            p.drawRoundedRect(QRectF(2, 2, area_w - 4, h - 4), 4, 4)
            p.setPen(QPen(QColor(0, 229, 255, 60), 3.0))
            p.drawRoundedRect(QRectF(2, 2, area_w - 4, h - 4), 4, 4)

        dual_mode = (has_audio and has_video)
        pps = self.ruler.pixels_per_second

        if dual_mode:
            audio_h = (h - 6) / 2.0
            ax = self.ruler.time_to_x(audio_start) - hw
            aw = self.project.audio_duration * pps
            mid_y_a = 3.0 + audio_h / 2.0
            max_amp_a = (audio_h - 4) / 2.0

            p.setPen(QPen(QColor(0, 80, 170, 90), 1.0))
            p.drawLine(int(max(0, ax)), int(mid_y_a), int(min(area_w, ax + aw)), int(mid_y_a))
            lines_a = self._build_wave_lines(self.waveform_peaks, ax, aw, area_w, mid_y_a, max_amp_a, 1.2)
            if lines_a:
                p.setPen(QPen(QColor(0, 130, 245, 230), 1.0))
                p.drawLines(lines_a)
            p.setPen(QColor(0, 170, 255, 200))
            p.setFont(self._font_tag)
            p.drawText(int(max(6, ax + 6)), 12, "AUDIO (WAV/MP3)")

            div_y = int(3.0 + audio_h)
            p.setPen(QPen(QColor(24, 34, 52), 1.0))
            p.drawLine(0, div_y, area_w, div_y)

            vx = self.ruler.time_to_x(self.video_start_time) - hw
            vw = self.video_duration * pps
            mid_y_v = div_y + audio_h / 2.0
            max_amp_v = (audio_h - 4) / 2.0

            p.setPen(QPen(QColor(160, 20, 180, 90), 1.0))
            p.drawLine(int(max(0, vx)), int(mid_y_v), int(min(area_w, vx + vw)), int(mid_y_v))
            lines_v = self._build_wave_lines(self.video_waveform_peaks, vx, vw, area_w, mid_y_v, max_amp_v, 1.2)
            if lines_v:
                p.setPen(QPen(QColor(213, 0, 249, 230), 1.0))
                p.drawLines(lines_v)
            p.setPen(QColor(213, 0, 249, 200))
            p.setFont(self._font_tag)
            p.drawText(int(max(6, vx + 6)), div_y + 11, "VIDEO (MP4)")

        elif has_audio:
            ax = self.ruler.time_to_x(audio_start) - hw
            aw = self.project.audio_duration * pps
            mid_y = h / 2.0
            max_amp = (h - 14) / 2.0

            p.setPen(QPen(QColor(0, 80, 170, 100), 1.0))
            p.drawLine(int(max(0, ax)), int(mid_y), int(min(area_w, ax + aw)), int(mid_y))
            lines_a = self._build_wave_lines(self.waveform_peaks, ax, aw, area_w, mid_y, max_amp, 1.5)
            if lines_a:
                p.setPen(QPen(QColor(0, 125, 240, 230), 1.0))
                p.drawLines(lines_a)
        else:
            vx = self.ruler.time_to_x(self.video_start_time) - hw
            vw = self.video_duration * pps
            mid_y = h / 2.0
            max_amp = (h - 14) / 2.0

            p.setPen(QPen(QColor(160, 20, 180, 100), 1.0))
            p.drawLine(int(max(0, vx)), int(mid_y), int(min(area_w, vx + vw)), int(mid_y))
            lines_v = self._build_wave_lines(self.video_waveform_peaks, vx, vw, area_w, mid_y, max_amp, 1.5)
            if lines_v:
                p.setPen(QPen(QColor(213, 0, 249, 230), 1.0))
                p.drawLines(lines_v)

        p.end()
        self._wave_cache_key = key
        self._wave_cache_pix = pix
        return pix

    def paintEvent(self, event):
        painter = QPainter(self)
        w, h = self.width(), self.height()
        hw = self.ruler.header_width
        ev_rect = event.rect()

        # 1. Left Audio Header (only paint if dirty rect intersects header!)
        if ev_rect.left() <= hw:
            painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
            painter.fillRect(0, 0, hw, h, QColor(10, 14, 22))
            painter.setPen(QColor(18, 26, 38))
            painter.drawLine(0, 0, hw, 0)
            painter.setPen(QColor(24, 34, 52))
            painter.drawLine(hw, 0, hw, h)

            card_r = QRectF(6, 2 if self.is_collapsed else 4, hw - 12, h - (4 if self.is_collapsed else 8))
            painter.setBrush(QColor(13, 19, 30))
            painter.setPen(QPen(QColor(0, 229, 255, 160) if self.is_selected else QColor(28, 40, 62), 1.0))
            painter.drawRoundedRect(card_r, 5, 5)

            # Collapse / Mini toggle button on right of audio header
            col_r = QRectF(hw - 28, (h - 16) * 0.5, 18, 16)
            self._collapse_btn_rect = col_r
            painter.setBrush(QColor(18, 28, 44))
            painter.setPen(QPen(QColor(0, 229, 255, 150) if self.is_collapsed else QColor(42, 58, 90), 1.0))
            painter.drawRoundedRect(col_r, 4, 4)
            painter.setFont(self._font_tag)
            painter.setPen(QColor(0, 229, 255))
            painter.drawText(col_r, Qt.AlignmentFlag.AlignCenter, "▸" if self.is_collapsed else "▾")

            if self.project.audio_path:
                audio_name = os.path.basename(self.project.audio_path)
                dur_label = f"{self.project.audio_duration:.1f}s"
                dur_color = QColor(0, 229, 255)
            elif self.video_path:
                audio_name = os.path.basename(self.video_path)
                dur_label = f"{self.video_duration:.1f}s (MP4)"
                dur_color = QColor(213, 0, 249)
            else:
                audio_name = "Audio Track"
                dur_label = "Drop WAV/MP3/MP4"
                dur_color = QColor(0, 229, 255)

            if self.is_collapsed:
                # Slim 24px 1-row mini audio header
                painter.setPen(QPen(QColor(0, 229, 255), 1.4))
                painter.setBrush(QColor(10, 18, 28))
                painter.drawEllipse(13, 5, 14, 14)
                painter.setBrush(QColor(0, 229, 255))
                painter.drawEllipse(18, 10, 4, 4)
                painter.setPen(QColor(220, 240, 255))
                painter.setFont(self._font_tag)
                max_name_w = max(30, int(col_r.left() - 36))
                elided_name = self._fm_title.elidedText(audio_name, Qt.TextElideMode.ElideRight, max_name_w)
                painter.drawText(QRectF(33, 0, max_name_w, h), Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter, elided_name)
            else:
                # Vinyl Record Icon (Cyan Neon)
                painter.setPen(QPen(QColor(0, 229, 255), 1.8))
                painter.setBrush(QColor(10, 18, 28))
                painter.drawEllipse(15, 13, 30, 30)
                painter.setPen(QColor(0, 229, 255, 120))
                painter.drawEllipse(20, 18, 20, 20)
                painter.drawEllipse(24, 22, 12, 12)
                painter.setBrush(QColor(0, 229, 255))
                painter.drawEllipse(28, 26, 4, 4)
                painter.setBrush(Qt.BrushStyle.NoBrush)

                painter.setPen(QColor(220, 240, 255))
                painter.setFont(self._font_title)
                max_name_w = max(40, int(col_r.left() - 58))
                elided_name = self._fm_title.elidedText(audio_name, Qt.TextElideMode.ElideRight, max_name_w)
                painter.drawText(54, 25, elided_name)
                painter.setPen(dur_color)
                painter.setFont(self._font_dur)
                painter.drawText(54, 40, dur_label)

        # 2. Waveform Canvas (Blit from pre-rendered offscreen QPixmap cache in <0.03ms!)
        area_w = max(1, w - hw)
        if ev_rect.right() >= hw:
            has_audio = (len(self.waveform_peaks) > 0 and self.project.audio_duration > 0)
            has_video = (len(self.video_waveform_peaks) > 0 and self.video_duration > 0)
            if has_audio or has_video:
                wave_pix = self._get_waveform_pixmap(area_w, h, has_audio, has_video)
                src_x = max(0, ev_rect.left() - hw)
                src_y = max(0, ev_rect.top())
                blit_w = min(area_w - src_x, ev_rect.right() - (hw + src_x) + 1)
                blit_h = min(h - src_y, ev_rect.height())
                if blit_w > 0 and blit_h > 0:
                    painter.drawPixmap(hw + src_x, src_y, wave_pix, src_x, src_y, blit_w, blit_h)
            else:
                painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
                painter.fillRect(hw, 0, area_w, h, QColor(7, 10, 16))
                painter.setPen(QColor(18, 26, 38))
                painter.drawLine(hw, 0, w, 0)
                drop_pad = 3 if self.is_collapsed else 8
                drop_box = QRectF(hw + 14, drop_pad, max(80.0, area_w - 28), max(12.0, h - drop_pad * 2))
                painter.setPen(QPen(QColor(0, 120, 235, 120), 1.2 if self.is_collapsed else 1.5, Qt.PenStyle.DashLine))
                painter.setBrush(Qt.BrushStyle.NoBrush)
                painter.drawRoundedRect(drop_box, 4 if self.is_collapsed else 6, 4 if self.is_collapsed else 6)
                painter.setPen(QColor(0, 140, 250))
                painter.setFont(self._font_tag if self.is_collapsed else self._font_empty)
                painter.drawText(drop_box, Qt.AlignmentFlag.AlignCenter, "Klik / seret Audio (WAV/MP3) atau Video (MP4)" if self.is_collapsed else "Klik di sini atau seret file audio (WAV / MP3) / video (MP4)")

    def mousePressEvent(self, event: QMouseEvent):
        if event.button() == Qt.MouseButton.LeftButton:
            x = event.position().x()
            y = event.position().y()
            hw = self.ruler.header_width

            if self._collapse_btn_rect.contains(QPointF(x, y)):
                self.toggle_collapsed()
                event.accept()
                return

            tv = self.parent()
            if tv and hasattr(tv, "selected_clips") and tv.selected_clips:
                tv.clear_selection()
            if self.ruler.selected_marker_id is not None:
                self.ruler.selected_marker_id = None
                self.ruler.update()
                if tv and hasattr(tv, "playhead_overlay"):
                    tv.playhead_overlay.update()

            self.is_selected = True
            self.audio_selected.emit()
            self.update()

            # If user clicked on left header (cassette icon) OR anywhere on track when no audio is loaded
            if x < hw or (not self.project.audio_path and not self.video_path):
                from PySide6.QtWidgets import QFileDialog
                from ..core.path_utils import get_last_dialog_dir, remember_dialog_dir
                path, _ = QFileDialog.getOpenFileName(
                    self, "Pilih File Audio atau Video", get_last_dialog_dir("audio"), "Media Files (*.wav *.mp3 *.m4a *.aac *.ogg *.flac *.mp4);;Audio (*.wav *.mp3 *.m4a *.aac *.ogg *.flac);;Video (*.mp4);;All Files (*.*)"
                )
                if path:
                    remember_dialog_dir(path, "audio")
                    if path.lower().endswith(".mp4"):
                        w = self.window()
                        if hasattr(w, "load_video"):
                            w.load_video(path)
                    else:
                        self.audio_dropped.emit(path)
                return

            self.setFocus()
            ax = self.ruler.time_to_x(getattr(self.project, "audio_start_time", 0.0))
            aw = self.project.audio_duration * self.ruler.pixels_per_second
            vx = self.ruler.time_to_x(self.video_start_time)
            vw = self.video_duration * self.ruler.pixels_per_second

            if self.project.audio_path and ax <= x <= ax + aw:
                self.dragging_audio = True
                self.drag_start_x = x
                self.drag_start_offset = getattr(self.project, "audio_start_time", 0.0)
            elif self.video_path and vx <= x <= vx + vw:
                self.is_selected = True
            else:
                self.is_selected = False

            self.update()

    def mouseMoveEvent(self, event: QMouseEvent):
        x = event.position().x()
        hw = self.ruler.header_width

        if not self.dragging_audio:
            if x < hw or not self.project.audio_path:
                self.setCursor(Qt.CursorShape.PointingHandCursor)
            else:
                self.setCursor(Qt.CursorShape.ArrowCursor)

        if self.dragging_audio:
            delta_px = x - self.drag_start_x
            delta_sec = delta_px / max(1.0, self.ruler.pixels_per_second)
            new_offset = max(0.0, self.drag_start_offset + delta_sec)
            self.project.audio_start_time = new_offset
            self.audio_offset_changed.emit(new_offset)
            self.update()

    def mouseReleaseEvent(self, event: QMouseEvent):
        self.dragging_audio = False

    def keyPressEvent(self, event: QKeyEvent):
        if event.key() in (Qt.Key.Key_Delete, Qt.Key.Key_Backspace):
            if self.is_selected and self.project.audio_path:
                self.delete_audio()
                return

        if event.modifiers() & Qt.KeyboardModifier.ControlModifier:
            k = event.key()
            win = self.window()
            if k == Qt.Key.Key_C:
                if hasattr(win, "copy_selection"): win.copy_selection()
                return
            elif k == Qt.Key.Key_V:
                if hasattr(win, "paste_selection"): win.paste_selection()
                return
            elif k == Qt.Key.Key_A:
                if hasattr(win, "select_all"): win.select_all()
                return
            elif k == Qt.Key.Key_Z:
                if event.modifiers() & Qt.KeyboardModifier.ShiftModifier:
                    if hasattr(win, "redo"): win.redo()
                else:
                    if hasattr(win, "undo"): win.undo()
                return
            elif k == Qt.Key.Key_Y:
                if hasattr(win, "redo"): win.redo()
                return
            elif k == Qt.Key.Key_S:
                if event.modifiers() & Qt.KeyboardModifier.ShiftModifier:
                    if hasattr(win, "save_as_dialog"): win.save_as_dialog()
                else:
                    if hasattr(win, "save_project"): win.save_project()
                return

        super().keyPressEvent(event)

    def delete_audio(self):
        self.project.push_undo_state()
        self.project.audio_path = None
        self.project.audio_duration = 0.0
        self.project.audio_start_time = 0.0
        self.waveform_peaks = np.zeros(0, dtype=np.float32)
        self.is_selected = False
        self.audio_deleted.emit()
        self.update()

    def contextMenuEvent(self, event: QContextMenuEvent):
        menu = QMenu(self)
        win = self.window()
        if hasattr(win, "open_smart_beat_marking_dialog"):
            act_beat = menu.addAction("Auto Beat Marking...")
            act_beat.triggered.connect(win.open_smart_beat_marking_dialog)
        if hasattr(win, "open_marking_automation_dialog"):
            act_auto = menu.addAction("⚡ Otomasi Materi ke Marking...")
            act_auto.triggered.connect(win.open_marking_automation_dialog)
        if self.project.audio_path:
            menu.addSeparator()
            act_del = menu.addAction("Hapus Audio Track (Del)")
            act_del.triggered.connect(self.delete_audio)
            act_reset = menu.addAction("Reset Posisi ke 00:00")
            act_reset.triggered.connect(self._reset_audio_offset)
        if menu.actions():
            menu.exec(event.globalPos())

    def _reset_audio_offset(self):
        self.project.audio_start_time = 0.0
        self.audio_offset_changed.emit(0.0)
        self.update()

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
        for u in urls:
            lpath = u.toLocalFile()
            low = lpath.lower()
            if os.path.exists(lpath) and low.endswith((".wav", ".mp3", ".ogg", ".flac", ".m4a", ".aac")):
                self.audio_dropped.emit(lpath)
                event.acceptProposedAction()
                break
            elif os.path.exists(lpath) and low.endswith((".mp4", ".mov", ".mkv", ".avi")):
                w = self.window()
                if hasattr(w, "load_video"):
                    w.load_video(lpath)
                    event.acceptProposedAction()
                    break


class DeviceGroupFolderHeader(QWidget):
    """Collapsible 24px device-group folder bar (`▼ PAYUNG` / `▶ KOSTUM LED`) that acts as an active summary lane when collapsed."""

    toggled = Signal(object, bool)  # device_type, new_collapsed
    summary_group_clicked = Signal(str)  # emits canvas gid when a collapsed Canvas summary pill is clicked

    def __init__(self, device_type: DeviceType, group_tracks: List[TrackModel], ruler, collapsed: bool = False, parent=None):
        super().__init__(parent)
        self.device_type = device_type
        self.group_tracks = list(group_tracks)
        self.ruler = ruler
        self.is_collapsed = bool(collapsed)
        self.setFixedHeight(24 if self.is_collapsed else 18)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self._font_hdr = QFont("Inter", 7.8, QFont.Weight.Bold)
        self._font_sub = QFont("Inter", 6.8, QFont.Weight.Bold)
        self._summary_hit_rects: List[Tuple[QRectF, str]] = []

    def mousePressEvent(self, event):
        if event.button() == Qt.MouseButton.LeftButton:
            pt = event.position()
            hw = float(getattr(self.ruler, "header_width", 180))
            if self.is_collapsed and pt.x() >= hw:
                for hr, gid in self._summary_hit_rects:
                    if hr.contains(pt):
                        self.summary_group_clicked.emit(gid)
                        event.accept()
                        return
            self.is_collapsed = not self.is_collapsed
            self.setFixedHeight(24 if self.is_collapsed else 18)
            self.toggled.emit(self.device_type, self.is_collapsed)
            self.update()
            event.accept()
            return
        super().mousePressEvent(event)

    def paintEvent(self, event):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        hw = float(getattr(self.ruler, "header_width", 180))
        w = float(self.width())
        h = float(self.height())
        is_cost = (self.device_type == DeviceType.COSTUME)
        accent = QColor("#fbbf24") if is_cost else (QColor("#c084fc") if self.device_type == DeviceType.LEVIWAND else QColor("#38bdf8"))
        bg_tint = QColor(24, 18, 8, 230) if is_cost else QColor(11, 20, 38, 230)

        p.fillRect(QRectF(hw, 0.0, max(1.0, w - hw), h), QColor("#080c16"))
        p.setPen(QPen(QColor("#1a2744"), 1.0))
        p.drawLine(QPointF(hw, h - 1.0), QPointF(w, h - 1.0))
        self._summary_hit_rects = []

        # Merged Group Summary Bars across timeline lane area
        p.save()
        p.setClipRect(QRectF(hw, 0.0, max(1.0, w - hw), h))
        if self.is_collapsed:
            # Group [CANVAS] clips by canvas_group_id + collect manual spans
            canvas_spans: Dict[str, Dict[str, Any]] = {}
            manual_spans: List[Tuple[float, float, str]] = []
            for tr in self.group_tracks:
                for cl in (getattr(tr, "clips", None) or []):
                    ttl = str(getattr(cl, "title", "") or "")
                    st_t, en_t = float(cl.start_time), float(cl.end_time)
                    if ttl.startswith("[CANVAS]"):
                        cm = getattr(cl, "canvas_meta", None) or {}
                        gid = str(cm.get("canvas_group_id") or f"c_{ttl}_{round(st_t, 2)}")
                        ent = canvas_spans.get(gid)
                        if ent is None:
                            canvas_spans[gid] = {
                                "gid": gid, "start": st_t, "end": en_t,
                                "title": ttl[8:].strip() or "Canvas",
                                "tg": str(cm.get("target_group") or ("costume" if is_cost else "umbrella")).lower(),
                                "units": 1,
                            }
                        else:
                            ent["start"] = min(ent["start"], st_t)
                            ent["end"] = max(ent["end"], en_t)
                            ent["units"] += 1
                    else:
                        manual_spans.append((st_t, en_t, ttl))

            for st_t, en_t, ttl in manual_spans:
                x0 = self.ruler.time_to_x(st_t)
                x1 = self.ruler.time_to_x(en_t)
                if x1 < hw or x0 > w:
                    continue
                mr = QRectF(max(hw, x0), 5.0, max(6.0, x1 - max(hw, x0)), h - 10.0)
                p.setBrush(QColor(16, 185, 129, 95))
                p.setPen(QPen(QColor(52, 211, 153, 180), 0.9))
                p.drawRoundedRect(mr, 3.5, 3.5)

            for gid, ent in canvas_spans.items():
                x0 = self.ruler.time_to_x(ent["start"])
                x1 = self.ruler.time_to_x(ent["end"])
                if x1 < hw or x0 > w:
                    continue
                cw_s = max(12.0, x1 - max(hw, x0))
                cr = QRectF(max(hw, x0), 3.0, cw_s, h - 6.0)
                c_col = QColor("#e879f9") if ent["tg"] == "all" else accent
                p.setBrush(QColor(c_col.red(), c_col.green(), c_col.blue(), 68))
                p.setPen(QPen(c_col, 1.15))
                p.drawRoundedRect(cr, 4.0, 4.0)
                self._summary_hit_rects.append((cr, gid))
                if cw_s >= 56.0:
                    p.setFont(self._font_sub)
                    p.setPen(QColor("#f8fafc"))
                    lbl_s = f"✦ {ent['title']} ({ent['units']}u)"
                    p.drawText(cr.adjusted(6.0, 0.0, -5.0, 0.0), Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignLeft, p.fontMetrics().elidedText(lbl_s, Qt.TextElideMode.ElideRight, max(10, int(cw_s - 10))))
        else:
            pass
        p.restore()

        # Sticky Left Header
        p.setBrush(bg_tint)
        p.setPen(QPen(accent, 1.0))
        p.drawRect(QRectF(0.0, 0.0, hw, h - 1.0))
        arrow = "▶" if self.is_collapsed else "▼"
        if self.device_type == DeviceType.UMBRELLA:
            title = f"{arrow} PAYUNG ({len(self.group_tracks)})"
        elif self.device_type == DeviceType.COSTUME:
            title = f"{arrow} KOSTUM ({len(self.group_tracks)})"
        else:
            title = f"{arrow} LEVIWAND ({len(self.group_tracks)})"
        p.setFont(self._font_hdr)
        p.setPen(accent)
        pill_w = 52.0
        p.drawText(QRectF(8.0, 0.0, max(40.0, hw - pill_w - 14.0), h), Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignLeft, title)
        pad_st = 4.0 if self.is_collapsed else 2.0
        st_r = QRectF(hw - pill_w - 5.0, pad_st, pill_w, h - 2.0 * pad_st)
        p.setBrush(QColor(6, 78, 59, 210) if self.is_collapsed else QColor(15, 23, 42, 210))
        p.setPen(QPen(QColor("#00e676") if self.is_collapsed else accent, 0.9))
        p.drawRoundedRect(st_r, 3.5, 3.5)
        p.setFont(self._font_sub)
        p.setPen(QColor("#a7f3d0") if self.is_collapsed else QColor("#cbd5e1"))
        p.drawText(st_r, Qt.AlignmentFlag.AlignCenter, "Ringkas" if self.is_collapsed else "Lipat")
        p.end()


class TimelineView(QWidget):
    clip_selected = Signal(TimelineClipModel)
    clip_modified = Signal()
    playhead_moved = Signal(float)
    range_changed = Signal(float, float)
    audio_dropped = Signal(str)
    audio_deleted = Signal()
    track_selected = Signal(object) # Emits TrackModel when clicked
    track_name_changed = Signal(object) # Emits TrackModel when renamed
    audio_selected = Signal()

    def __init__(self, project: TrisukaProject, parent=None):
        super().__init__(parent)
        self.project = project
        self.selected_clips: List[TimelineClipModel] = []
        self.active_track: Optional[TrackModel] = None
        self.magnet_enabled: bool = True
        self.compact_tracks: bool = True  # Default Compact (34px), toggle with 'V' to Normal (62px)
        self._umbrella_tracks_collapsed: bool = False
        self._collapsed_groups: Dict[DeviceType, bool] = {
            DeviceType.UMBRELLA: False,
            DeviceType.COSTUME: False,
            DeviceType.LEVIWAND: False,
        }
        self.group_folder_widgets: List[DeviceGroupFolderHeader] = []
        self._vclone_src_lane: Optional['TrackLaneWidget'] = None
        self._vclone_global_pos: Optional[QPoint] = None
        self._vclone_autoscroll_timer = QTimer(self)
        self._vclone_autoscroll_timer.setInterval(25)
        self._vclone_autoscroll_timer.timeout.connect(self._on_vclone_autoscroll_tick)
        self.is_floating_paste: bool = False
        self.floating_phase: str = "position"
        self.floating_fixed_duration: bool = True
        self.floating_start_time: float = 0.0
        self.floating_duration: float = 5.0
        self.floating_clips_data: List[Dict[str, Any]] = []
        self.floating_mouse_pos: Optional[QPoint] = None
        self.floating_target_lane: Optional['TrackLaneWidget'] = None
        self._floating_press_start_pos: Optional[QPoint] = None
        self._floating_press_active: bool = False
        self.rubberband_origin: Optional[QPoint] = None
        self.rubberband_rect: Optional[QRect] = None
        self._bg_rubberbanding: bool = False
        self.cursor_guide_enabled: bool = False
        self.cursor_hover_x: Optional[float] = None
        self.cursor_hover_time: Optional[float] = None
        self.cursor_hover_snapped: bool = False
        self._last_playhead_px: Optional[float] = None
        self.drag_hover_pos: Optional[QPoint] = None
        self.drag_active: bool = False
        self.setAcceptDrops(True)
        self.setMouseTracking(True)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(0)

        # 1. Interactive Ruler & Range Slider
        self.ruler = TimelineRulerWidget(project, self)
        self.ruler.playhead_moved.connect(self._on_playhead_moved)
        self.ruler.range_changed.connect(self.range_changed.emit)
        self.ruler.marker_added.connect(self._add_marker)
        self.ruler.marker_deleted.connect(self._delete_marker)
        self.ruler.all_markers_deleted.connect(self._delete_all_markers)
        self.ruler.installEventFilter(self)
        layout.addWidget(self.ruler)

        # 1b. Global '★ STAGE BLOCKING' Track (Opsi C Hybrid — visible in Advance 3D / Canvas Mode)
        self.blocking_track = StageBlockingTrackWidget(project, self.ruler, self)
        self.blocking_track.setVisible(False)
        self.blocking_track.installEventFilter(self)
        layout.addWidget(self.blocking_track)

        # 1c. Sticky 'MASTER CANVAS' Track (Konsep A Zero-Popup Master Canvas)
        from .master_canvas_studio import MasterCanvasTrackWidget
        self.master_canvas_track = MasterCanvasTrackWidget(project, self.ruler, self)
        self.master_canvas_track.setVisible(False)
        self.master_canvas_track.collapse_toggled.connect(self.set_umbrella_tracks_collapsed)
        self.master_canvas_track.installEventFilter(self)
        layout.addWidget(self.master_canvas_track)

        # 2. Scroll Area for Tracks
        self.scroll_tracks = QScrollArea(self)
        self.scroll_tracks.setWidgetResizable(True)
        self.scroll_tracks.setStyleSheet("background-color: #06080e; border: none; border-bottom-left-radius: 7px; border-bottom-right-radius: 7px;")
        self.scroll_tracks.setMouseTracking(True)
        self.scroll_tracks.viewport().setMouseTracking(True)
        self.scroll_tracks.viewport().installEventFilter(self)
        self.scroll_tracks.installEventFilter(self)

        self.tracks_container = QWidget()
        self.tracks_container.setMouseTracking(True)
        self.tracks_container.installEventFilter(self)
        self.tracks_layout = QVBoxLayout(self.tracks_container)
        self.tracks_layout.setContentsMargins(0, 0, 0, 0)
        self.tracks_layout.setSpacing(0)
        self.tracks_layout.setAlignment(Qt.AlignmentFlag.AlignTop)

        self.lbl_empty_tracks = QLabel("Click '+ New Device' to add device(s).", self.tracks_container)
        self.lbl_empty_tracks.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.lbl_empty_tracks.setStyleSheet("color: #4a5768; font-size: 13px; font-weight: 500; min-height: 120px;")
        self.lbl_empty_tracks.installEventFilter(self)
        self.tracks_layout.addWidget(self.lbl_empty_tracks)

        self.scroll_tracks.setWidget(self.tracks_container)
        layout.addWidget(self.scroll_tracks, 1)

        # 3. Audio Track at Bottom
        self.audio_track = AudioTrackWidget(project, self.ruler, self)
        self.audio_track.audio_dropped.connect(self.audio_dropped.emit)
        self.audio_track.audio_deleted.connect(self.audio_deleted.emit)
        self.audio_track.audio_selected.connect(self.audio_selected.emit)
        self.audio_track.installEventFilter(self)
        layout.addWidget(self.audio_track)

        # 4. Sleek Horizontal Scrollbar (Unlimited Timeline Navigation)
        self.h_scrollbar = QScrollBar(Qt.Orientation.Horizontal, self)
        self.h_scrollbar.setFixedHeight(12)
        self.h_scrollbar.setStyleSheet("""
            QScrollBar:horizontal {
                background: #090b10;
                height: 10px;
                margin: 0px;
                border: none;
            }
            QScrollBar::handle:horizontal {
                background: #1f283a;
                min-width: 40px;
                border-radius: 4px;
            }
            QScrollBar::handle:horizontal:hover {
                background: #00e5ff;
            }
            QScrollBar::add-line:horizontal, QScrollBar::sub-line:horizontal {
                width: 0px;
            }
        """)
        self.h_scrollbar.valueChanged.connect(self._on_h_scroll)
        layout.addWidget(self.h_scrollbar)

        self.track_lane_widgets: List[TrackLaneWidget] = []

        # 5. Solid Unbroken Playhead Overlay
        self.playhead_overlay = PlayheadOverlayWidget(self, self)
        self.playhead_overlay.show()
        self.playhead_overlay.raise_()

    def _on_h_scroll(self, val: int):
        self.ruler.scroll_x = float(val)
        hw = self.ruler.header_width
        rw = max(1, self.ruler.width() - hw)
        self.ruler.update(QRect(hw, 0, rw, self.ruler.height()))
        if hasattr(self, "blocking_track") and self.blocking_track.isVisible():
            bw = max(1, self.blocking_track.width() - hw)
            self.blocking_track.update(QRect(hw, 0, bw, self.blocking_track.height()))
        if hasattr(self, "master_canvas_track") and self.master_canvas_track.isVisible():
            mw = max(1, self.master_canvas_track.width() - hw)
            self.master_canvas_track.update(QRect(hw, 0, mw, self.master_canvas_track.height()))
        self.update_all_lanes(content_only=True)
        aw = max(1, self.audio_track.width() - hw)
        self.audio_track.update(QRect(hw, 0, aw, self.audio_track.height()))
        if self.playhead_overlay.geometry() != self.rect():
            self.playhead_overlay.setGeometry(self.rect())
        self.playhead_overlay.raise_()
        ow = max(1, self.playhead_overlay.width() - hw)
        self.playhead_overlay.update(QRect(hw, 0, ow, self.playhead_overlay.height()))

    def _update_h_scroll_range(self):
        total_px = self.project.total_duration * self.ruler.pixels_per_second
        visible_px = max(100.0, self.width() - self.ruler.header_width)
        max_scroll = max(0, int(total_px - visible_px))
        self.h_scrollbar.setRange(0, max_scroll)
        self.h_scrollbar.setPageStep(int(visible_px))

    def resizeEvent(self, event):
        super().resizeEvent(event)
        self.playhead_overlay.resize(self.size())
        self.playhead_overlay.raise_()
        self._update_h_scroll_range()

    def handle_timeline_wheel_event(self, event: QWheelEvent):
        """
        Unified mouse wheel & touchpad scroll routing:
        - Mouse wheel up/down (no modifier): horizontal timeline scroll
        - Ctrl + wheel: zoom in / out
        - Shift + wheel: vertical track scroll
        - Touchpad 2-finger scroll: dx horizontal, dy vertical
        - Pinch gesture: zoom in / out
        """
        mods = event.modifiers()
        angle_delta = event.angleDelta()
        pixel_delta = event.pixelDelta()

        # 1. Ctrl + Wheel => Zoom in/out anchored around mouse cursor
        if mods & Qt.KeyboardModifier.ControlModifier:
            delta = angle_delta.y() or pixel_delta.y()
            if delta != 0:
                factor = 1.15 if delta > 0 else 0.85
                mouse_x = event.position().x()
                self.set_zoom(self.ruler.pixels_per_second * factor, anchor_x=mouse_x)
                event.accept()
                return

        # 2. Shift + Wheel => Vertical Track Scroll
        if mods & Qt.KeyboardModifier.ShiftModifier:
            delta_y = angle_delta.y() or pixel_delta.y()
            v_bar = self.scroll_tracks.verticalScrollBar()
            v_bar.setValue(v_bar.value() - delta_y)
            event.accept()
            return

        # 3. Windows Precision Touchpad 2-finger scroll vs Discrete Physical Mouse Wheel:
        #    - Touchpad sends non-120 smooth angleDelta, non-zero pixelDelta, ScrollPhase != NoScrollPhase,
        #      or non-zero horizontal angleDelta.x(). Latch touchpad session for 1.2s so multi-tick gestures stay consistent!
        #    - Touchpad 2-finger: dx -> horizontal timeline scroll, dy -> vertical track scroll!
        #    - Discrete Physical Mouse Wheel (exact multiples of 120, dx==0): stays unchanged (horizontal scroll, Shift=vertical).
        now_ts = time.monotonic()
        is_touchpad = False
        try:
            dev = event.device()
            if dev is not None and dev.type() == QInputDevice.DeviceType.TouchPad:
                is_touchpad = True
        except Exception:
            pass
        if not pixel_delta.isNull() or event.source() == Qt.MouseEventSource.MouseEventSynthesizedBySystem:
            is_touchpad = True
        if event.phase() != Qt.ScrollPhase.NoScrollPhase:
            is_touchpad = True
        if angle_delta.x() != 0:
            is_touchpad = True
        if angle_delta.y() != 0 and (abs(angle_delta.y()) % 120 != 0):
            is_touchpad = True

        if is_touchpad:
            self._last_touchpad_wheel_ts = now_ts
        elif (now_ts - getattr(self, "_last_touchpad_wheel_ts", 0.0)) < 1.2:
            is_touchpad = True

        dx = pixel_delta.x() if not pixel_delta.isNull() else angle_delta.x()
        dy = pixel_delta.y() if not pixel_delta.isNull() else angle_delta.y()

        if is_touchpad:
            if dx != 0:
                self.h_scrollbar.setValue(self.h_scrollbar.value() - int(dx))
            if dy != 0:
                v_bar = self.scroll_tracks.verticalScrollBar()
                v_bar.setValue(v_bar.value() - int(dy))
            event.accept()
            return

        # Standard discrete mouse wheel up/down (stays unchanged: horizontal timeline scroll)
        if dy != 0:
            self.h_scrollbar.setValue(self.h_scrollbar.value() - int(dy))
            event.accept()
            return

        event.accept()

    def wheelEvent(self, event: QWheelEvent):
        self.handle_timeline_wheel_event(event)

    def eventFilter(self, obj, event):
        if event.type() == QEvent.Type.Wheel:
            self.handle_timeline_wheel_event(event)
            return True
        elif event.type() in (QEvent.Type.MouseMove, QEvent.Type.HoverMove):
            pos = event.position().toPoint() if hasattr(event, "position") else event.pos()
            global_pos = obj.mapToGlobal(pos)
            local_pos = self.mapFromGlobal(global_pos)
            hw = self.ruler.header_width
            old_hover_x = self.cursor_hover_x
            if getattr(self, "cursor_guide_enabled", True) and local_pos.x() >= hw:
                raw_x = float(local_pos.x())
                raw_t = max(0.0, self.ruler.x_to_time(raw_x))
                snapped_t, did_snap = self._snap_guide_time(raw_t, snap_px=9.0)
                self.cursor_hover_time = snapped_t
                self.cursor_hover_x = self.ruler.time_to_x(snapped_t) if did_snap else raw_x
                self.cursor_hover_snapped = did_snap
            else:
                self.cursor_hover_x = None
                self.cursor_hover_time = None
                self.cursor_hover_snapped = False

            if self.is_floating_paste:
                self.floating_mouse_pos = global_pos
                if self.floating_phase == "position":
                    self.floating_target_lane = self.get_lane_at_global_pos(global_pos) or self.floating_target_lane
                elif self.floating_phase == "duration":
                    self._update_floating_duration_from_pos(global_pos)

            if self._bg_rubberbanding:
                self.update_rubberband(global_pos)
                return True

            if self.is_floating_paste or getattr(self, "drag_active", False) or self.rubberband_origin is not None:
                self.playhead_overlay.update()
            elif old_hover_x != self.cursor_hover_x:
                if old_hover_x is None or self.cursor_hover_x is None or int(old_hover_x) != int(self.cursor_hover_x):
                    self._update_hover_overlay(old_hover_x, self.cursor_hover_x)
        elif event.type() == QEvent.Type.MouseButtonPress and self.is_floating_paste:
            if event.button() == Qt.MouseButton.RightButton:
                self.cancel_floating_paste()
                return True
            elif event.button() == Qt.MouseButton.LeftButton:
                pos = event.position().toPoint() if hasattr(event, "position") else event.pos()
                global_pos = obj.mapToGlobal(pos) if hasattr(obj, "mapToGlobal") else pos
                lane = self.get_lane_at_global_pos(global_pos) or self.floating_target_lane or (self.track_lane_widgets[0] if self.track_lane_widgets else None)
                if lane:
                    click_x = lane.mapFromGlobal(global_pos).x()
                    click_time = max(0.0, self.ruler.x_to_time(click_x))
                    self.handle_floating_left_click(lane, click_time, global_pos)
                return True
        elif event.type() == QEvent.Type.MouseButtonPress and not self.is_floating_paste:
            if event.button() == Qt.MouseButton.LeftButton and obj in (
                self.tracks_container,
                self.scroll_tracks.viewport(),
                self.lbl_empty_tracks,
            ):
                pos = event.position().toPoint() if hasattr(event, "position") else event.pos()
                global_pos = obj.mapToGlobal(pos) if hasattr(obj, "mapToGlobal") else pos
                local_x = self.mapFromGlobal(global_pos).x()
                if self.ruler.selected_marker_id is not None:
                    self.ruler.selected_marker_id = None
                    self.ruler.update()
                    self.playhead_overlay.update()
                if self.active_track is not None:
                    self.set_active_track(None)
                if local_x >= self.ruler.header_width:
                    is_ctrl_shift = bool(event.modifiers() & (Qt.KeyboardModifier.ControlModifier | Qt.KeyboardModifier.ShiftModifier))
                    self._bg_rubberbanding = True
                    self.start_rubberband(global_pos, clear_selection=(not is_ctrl_shift))
                    return True
                if self.selected_clips:
                    self.clear_selection()
                return False
        elif event.type() == QEvent.Type.MouseButtonRelease and not self.is_floating_paste:
            if self._bg_rubberbanding and event.button() == Qt.MouseButton.LeftButton:
                self._bg_rubberbanding = False
                self.finish_rubberband()
                return True
        elif event.type() == QEvent.Type.MouseButtonRelease and self.is_floating_paste:
            if event.button() == Qt.MouseButton.LeftButton and self.floating_phase == "duration":
                if getattr(self, "_floating_press_active", False):
                    self._floating_press_active = False
                    pos = event.position().toPoint() if hasattr(event, "position") else event.pos()
                    global_pos = obj.mapToGlobal(pos) if hasattr(obj, "mapToGlobal") else pos
                    press_start = getattr(self, "_floating_press_start_pos", None)
                    if press_start and (global_pos - press_start).manhattanLength() > 20 and self.floating_duration >= 0.3:
                        self.execute_floating_duration_commit()
                        return True
        elif event.type() == QEvent.Type.Leave:
            old_hover_x = self.cursor_hover_x
            self.cursor_hover_x = None
            self.cursor_hover_time = None
            self.cursor_hover_snapped = False
            if old_hover_x is not None:
                self._update_hover_overlay(old_hover_x)
        return super().eventFilter(obj, event)

    def set_cursor_guide_enabled(self, enabled: bool):
        self.cursor_guide_enabled = bool(enabled)
        if not self.cursor_guide_enabled:
            old_x = self.cursor_hover_x
            self.cursor_hover_x = None
            self.cursor_hover_time = None
            self.cursor_hover_snapped = False
            if old_x is not None:
                self._update_hover_overlay(old_x)
            else:
                self.playhead_overlay.update()

    def _snap_guide_time(self, raw_time: float, snap_px: float = 9.0) -> Tuple[float, bool]:
        """Magnetically snaps the hover cursor guide line to clips, markers, playhead & pink handles."""
        if not getattr(self, "magnet_enabled", True):
            return raw_time, False
        pps = max(1.0, float(self.ruler.pixels_per_second))
        snap_sec = snap_px / pps
        best_t = raw_time
        best_dist = snap_sec
        snapped = False

        # 1. Playhead, Pink Range Handles & Origin
        for cand in (0.0, self.project.playhead_time, self.project.start_range, self.project.end_range):
            d = abs(raw_time - cand)
            if d < best_dist:
                best_dist = d
                best_t = cand
                snapped = True

        # 2. Markers (O(log N) via sorted index)
        if self.project.markers:
            m_times, _ = _get_sorted_marker_index(self.project.markers)
            idx = bisect.bisect_left(m_times, raw_time)
            for j in (idx - 1, idx):
                if 0 <= j < len(m_times):
                    d = abs(raw_time - m_times[j])
                    if d < best_dist:
                        best_dist = d
                        best_t = m_times[j]
                        snapped = True

        # 3. Blocking formations & clip start/end edges across all tracks
        for f in getattr(self.project, "blocking_formations", []):
            for edge_f in (f.start_time, f.end_time):
                d = abs(raw_time - edge_f)
                if d < best_dist:
                    best_dist = d
                    best_t = edge_f
                    snapped = True

        for tr in self.project.tracks:
            for c in tr.clips:
                for edge_t in (c.start_time, c.end_time):
                    d = abs(raw_time - edge_t)
                    if d < best_dist:
                        best_dist = d
                        best_t = edge_t
                        snapped = True

        if not snapped and pps >= 320.0:
            frm_t = round(raw_time * 25.0) / 25.0
            if abs(raw_time - frm_t) < best_dist:
                best_t = frm_t
                snapped = True

        return max(0.0, best_t), snapped

    def get_action_time(self) -> float:
        """Determines target timestamp: cursor hover line (when Guide enabled), nearest marker, or playhead."""
        if getattr(self, "cursor_guide_enabled", True) and getattr(self, "cursor_hover_time", None) is not None:
            t = self.cursor_hover_time
            # Snap to nearest blue marker if within 6px
            for m in self.project.markers:
                if abs(self.ruler.time_to_x(m.time_sec) - self.ruler.time_to_x(t)) <= 6.0:
                    return m.time_sec
            return t
        return self.project.playhead_time

    def _collect_target_canvas_gids(self, target_t: Optional[float] = None) -> List[str]:
        """Collects active/selected `[CANVAS]` `canvas_group_id` values for top-to-bottom group editing (Slice/Trim/Del)."""
        mct = getattr(self, "master_canvas_track", None)
        if mct is None or not mct.isVisible():
            return []
        gids: List[str] = []
        seen = set()

        def _add_gid(g):
            if g and str(g) not in seen:
                seen.add(str(g))
                gids.append(str(g))

        if mct.selected_gid:
            _add_gid(mct.selected_gid)

        for clip in (self.selected_clips or []):
            cm = getattr(clip, "canvas_meta", None)
            if isinstance(cm, dict) and cm.get("canvas_group_id"):
                _add_gid(cm.get("canvas_group_id"))

        if not gids and not self.selected_clips and target_t is not None:
            # Check active track first, then any track under playhead
            check_tracks = [self.active_track] if self.active_track in (self.project.tracks or []) else list(self.project.tracks or [])
            for trk in check_tracks:
                for clip in (trk.clips or []):
                    if clip.start_time <= target_t <= clip.end_time:
                        cm = getattr(clip, "canvas_meta", None)
                        if isinstance(cm, dict) and cm.get("canvas_group_id"):
                            _add_gid(cm.get("canvas_group_id"))
        return gids

    def slice_at_cursor(self):
        """Splits ALL selected clips (including full Master Canvas header-to-tracks layers) or blocking at playhead/cursor (Shortcut: S)."""
        target_t = self.get_action_time()
        mct = getattr(self, "master_canvas_track", None)
        bt = getattr(self, "blocking_track", None)
        if bt is not None and bt.isVisible() and (bt.selected_formation is not None or bt.hasFocus()) and not self.selected_clips and not (mct and mct.selected_gid):
            if bt.slice_at_time(target_t):
                return

        sel_set = set(self.selected_clips)
        target_gids = self._collect_target_canvas_gids(target_t)
        sliced_gids = set()
        undo_pushed = False

        if mct is not None and target_gids:
            from .master_canvas_studio import _find_group_entry
            for gid in target_gids:
                grp = _find_group_entry(self.project, gid)
                if grp is not None and (grp["start_time"] + 0.05 < target_t < grp["end_time"] - 0.05):
                    if not undo_pushed:
                        self.project.push_undo_state()
                        undo_pushed = True
                    if mct.slice_group_at_time(gid, target_t, push_undo=False):
                        sliced_gids.add(gid)

        tracks_to_check = self.project.tracks if sel_set else ([self.active_track] if self.active_track else self.project.tracks)
        split_done = bool(sliced_gids)
        new_right_clips = []

        for track in tracks_to_check:
            for clip in list(track.clips):
                cm = getattr(clip, "canvas_meta", None)
                if isinstance(cm, dict) and cm.get("canvas_group_id") in sliced_gids:
                    continue
                if sel_set and clip not in sel_set:
                    continue
                if clip.start_time + 0.02 < target_t < clip.end_time - 0.02:
                    if not undo_pushed:
                        self.project.push_undo_state()
                        undo_pushed = True
                    import uuid
                    orig_duration = clip.duration
                    split_offset = target_t - clip.start_time
                    clip.duration = split_offset

                    right_clip = TimelineClipModel.from_dict(clip.to_dict())
                    right_clip.id = str(uuid.uuid4())[:8]
                    right_clip.start_time = target_t
                    right_clip.duration = orig_duration - split_offset
                    spd_safe = max(0.05, float(getattr(clip, "speed", 1.0)))
                    time_scale = spd_safe if getattr(clip, "asset_type", "") in ("video", "animation") else 1.0
                    right_clip.offset_time = getattr(clip, "offset_time", 0.0) + split_offset * time_scale

                    track.clips.append(right_clip)
                    new_right_clips.append(right_clip)
                    split_done = True
                    if not sel_set:
                        break
            if split_done and not sel_set and not sliced_gids:
                break

        if split_done:
            if sel_set and new_right_clips:
                self.selected_clips = list(self.selected_clips) + new_right_clips
            self.project.sync_end_range_after_edit()
            self.project.is_modified = True
            self.refresh_tracks()
            self.clip_modified.emit()
            self.update_all_lanes()
            if mct is not None:
                mct.update()
            self.playhead_overlay.update()
        elif bt is not None and bt.isVisible():
            bt.slice_at_time(target_t)

    def crop_right_at_cursor(self):
        """Trims the right side of ALL selected clips (including full Master Canvas header-to-tracks layers) or blocking (Shortcut: W)."""
        target_t = self.get_action_time()
        mct = getattr(self, "master_canvas_track", None)
        bt = getattr(self, "blocking_track", None)
        if bt is not None and bt.isVisible() and (bt.selected_formation is not None or bt.hasFocus()) and not self.selected_clips and not (mct and mct.selected_gid):
            if bt.crop_right_at_time(target_t):
                return

        sel_set = set(self.selected_clips)
        target_gids = self._collect_target_canvas_gids(target_t)
        trimmed_gids = set()
        undo_pushed = False

        if mct is not None and target_gids:
            from .master_canvas_studio import _find_group_entry
            for gid in target_gids:
                grp = _find_group_entry(self.project, gid)
                if grp is not None and (grp["start_time"] + 0.05 < target_t < grp["end_time"] - 0.02):
                    if not undo_pushed:
                        self.project.push_undo_state()
                        undo_pushed = True
                    if mct.crop_group_right_at_time(gid, target_t, push_undo=False):
                        trimmed_gids.add(gid)

        tracks_to_check = self.project.tracks if sel_set else ([self.active_track] if self.active_track else self.project.tracks)
        crop_done = bool(trimmed_gids)

        for track in tracks_to_check:
            for clip in track.clips:
                cm = getattr(clip, "canvas_meta", None)
                if isinstance(cm, dict) and cm.get("canvas_group_id") in trimmed_gids:
                    continue
                if sel_set and clip not in sel_set:
                    continue
                if clip.start_time + 0.02 < target_t < clip.end_time - 0.02:
                    if not undo_pushed:
                        self.project.push_undo_state()
                        undo_pushed = True
                    clip.duration = max(0.1, target_t - clip.start_time)
                    crop_done = True
                    if not sel_set:
                        break
            if crop_done and not sel_set and not trimmed_gids:
                break

        if crop_done:
            self.project.sync_end_range_after_edit()
            self.project.is_modified = True
            self.refresh_tracks()
            self.clip_modified.emit()
            self.update_all_lanes()
            if mct is not None:
                mct.update()
            self.playhead_overlay.update()
        elif bt is not None and bt.isVisible():
            bt.crop_right_at_time(target_t)

    def crop_left_at_cursor(self):
        """Trims the left side of ALL selected clips (including full Master Canvas header-to-tracks layers) or blocking (Shortcut: Q)."""
        target_t = self.get_action_time()
        mct = getattr(self, "master_canvas_track", None)
        bt = getattr(self, "blocking_track", None)
        if bt is not None and bt.isVisible() and (bt.selected_formation is not None or bt.hasFocus()) and not self.selected_clips and not (mct and mct.selected_gid):
            if bt.crop_left_at_time(target_t):
                return

        sel_set = set(self.selected_clips)
        target_gids = self._collect_target_canvas_gids(target_t)
        trimmed_gids = set()
        undo_pushed = False

        if mct is not None and target_gids:
            from .master_canvas_studio import _find_group_entry
            for gid in target_gids:
                grp = _find_group_entry(self.project, gid)
                if grp is not None and (grp["start_time"] + 0.02 < target_t < grp["end_time"] - 0.05):
                    if not undo_pushed:
                        self.project.push_undo_state()
                        undo_pushed = True
                    if mct.crop_group_left_at_time(gid, target_t, push_undo=False):
                        trimmed_gids.add(gid)

        tracks_to_check = self.project.tracks if sel_set else ([self.active_track] if self.active_track else self.project.tracks)
        crop_done = bool(trimmed_gids)

        for track in tracks_to_check:
            for clip in track.clips:
                cm = getattr(clip, "canvas_meta", None)
                if isinstance(cm, dict) and cm.get("canvas_group_id") in trimmed_gids:
                    continue
                if sel_set and clip not in sel_set:
                    continue
                if clip.start_time + 0.02 < target_t < clip.end_time - 0.02:
                    if not undo_pushed:
                        self.project.push_undo_state()
                        undo_pushed = True
                    shift = target_t - clip.start_time
                    clip.start_time = target_t
                    clip.duration = max(0.1, clip.duration - shift)
                    spd_safe = max(0.05, float(getattr(clip, "speed", 1.0)))
                    time_scale = spd_safe if getattr(clip, "asset_type", "") in ("video", "animation") else 1.0
                    clip.offset_time = getattr(clip, "offset_time", 0.0) + shift * time_scale
                    crop_done = True
                    if not sel_set:
                        break
            if crop_done and not sel_set and not trimmed_gids:
                break

        if crop_done:
            self.project.sync_end_range_after_edit()
            self.project.is_modified = True
            self.refresh_tracks()
            self.clip_modified.emit()
            self.update_all_lanes()
            if mct is not None:
                mct.update()
            self.playhead_overlay.update()
        elif bt is not None and bt.isVisible():
            bt.crop_left_at_time(target_t)

    def duplicate_active_track(self):
        """Duplicates the active track / device along with all its clips (Ctrl+D)."""
        if not self.active_track:
            return
        new_track = self.project.duplicate_track(self.active_track.id)
        if new_track:
            self.refresh_tracks()
            self.set_active_track(new_track)
            self.clip_modified.emit()

    def dragEnterEvent(self, event):
        if event.mimeData().hasFormat("application/x-trisuka-asset") or event.mimeData().hasUrls():
            self.drag_active = True
            pos = event.position().toPoint() if hasattr(event, "position") else event.pos()
            self.drag_hover_pos = pos
            self.playhead_overlay.update()
            event.acceptProposedAction()

    def dragMoveEvent(self, event):
        if event.mimeData().hasFormat("application/x-trisuka-asset") or event.mimeData().hasUrls():
            self.drag_active = True
            pos = event.position().toPoint() if hasattr(event, "position") else event.pos()
            self.drag_hover_pos = pos
            self.playhead_overlay.update()
            event.acceptProposedAction()
        else:
            event.ignore()

    def dragLeaveEvent(self, event):
        self.drag_active = False
        self.drag_hover_pos = None
        self.playhead_overlay.update()
        super().dragLeaveEvent(event)

    def dropEvent(self, event):
        self.drag_active = False
        self.drag_hover_pos = None
        self.playhead_overlay.update()

        if event.mimeData().hasFormat("application/x-trisuka-asset"):
            try:
                data = json.loads(bytes(event.mimeData().data("application/x-trisuka-asset")).decode("utf-8"))
                pos = event.position().toPoint() if hasattr(event, "position") else event.pos()
                gpos = self.mapToGlobal(pos)
                target_lane = self.get_lane_at_global_pos(gpos) or (self.track_lane_widgets[0] if self.track_lane_widgets else None)
                click_time = max(0.0, self.ruler.x_to_time(pos.x()))
                dur = float(data.get("duration", 5.0))
                clip_dict = {
                    "title": data.get("title", "Asset"),
                    "asset_type": data.get("asset_type", "image"),
                    "asset_path": data.get("asset_path", ""),
                    "start_time": click_time,
                    "duration": dur
                }
                event.acceptProposedAction()
                self.floating_target_lane = target_lane
                self.floating_mouse_pos = gpos
                self.start_floating_paste([clip_dict], fixed_duration=False)
                self.playhead_overlay.update()
                return
            except Exception as e:
                print("TimelineView drop asset error:", e)

        if event.mimeData().hasUrls():
            urls = event.mimeData().urls()
            audio_files = []
            media_files = []
            for u in urls:
                lp = u.toLocalFile()
                if os.path.exists(lp):
                    ext = os.path.splitext(lp)[1].lower()
                    if ext in (".wav", ".mp3", ".ogg", ".flac", ".m4a"):
                        audio_files.append(lp)
                    else:
                        media_files.append(lp)
            if audio_files:
                self.audio_dropped.emit(audio_files[0])
            if media_files:
                pos = event.position().toPoint() if hasattr(event, "position") else event.pos()
                gpos = self.mapToGlobal(pos)
                target_lane = self.get_lane_at_global_pos(gpos) or (self.track_lane_widgets[0] if self.track_lane_widgets else None)
                click_time = max(0.0, self.ruler.x_to_time(pos.x()))
                clip_dicts = []
                cur_t = click_time
                for mf in media_files:
                    ext = os.path.splitext(mf)[1].lower()
                    atype = "animation" if ext == ".bin" else "video" if ext in (".mp4", ".avi", ".mov", ".webm", ".gif") else "image"
                    dur = 5.0
                    if atype == "video":
                        try:
                            dur = max(0.5, float(FrameProcessor.get_video_duration(mf, default=5.0)))
                        except Exception:
                            dur = 5.0
                    clip_dicts.append({
                        "title": os.path.basename(mf),
                        "asset_type": atype,
                        "asset_path": mf,
                        "start_time": cur_t,
                        "duration": dur
                    })
                    cur_t += dur

                if clip_dicts:
                    event.acceptProposedAction()
                    self.floating_target_lane = target_lane
                    self.floating_mouse_pos = gpos
                    self.start_floating_paste(clip_dicts, fixed_duration=False)
                    self.playhead_overlay.update()
                    win = self.window()
                    if hasattr(win, "status_bar"):
                        win.status_bar.show_message(f"Geser kursor lalu klik untuk menempatkan {len(clip_dicts)} materi (Esc batal)")
                    return
            event.acceptProposedAction()

    def keyPressEvent(self, event: QKeyEvent):
        if not (event.modifiers() & Qt.KeyboardModifier.ControlModifier):
            if event.key() == Qt.Key.Key_S:
                self.slice_at_cursor()
                return
            elif event.key() == Qt.Key.Key_W:
                self.crop_right_at_cursor()
                return
            elif event.key() == Qt.Key.Key_Q:
                self.crop_left_at_cursor()
                return
        elif event.modifiers() & Qt.KeyboardModifier.ControlModifier:
            k = event.key()
            win = self.window()
            if k == Qt.Key.Key_D:
                bt = getattr(self, "blocking_track", None)
                if bt is not None and bt.isVisible() and bt.selected_formation is not None and not self.selected_clips:
                    bt.duplicate_selected_formation()
                elif hasattr(win, "_duplicate_selected_master_canvas") and win._duplicate_selected_master_canvas():
                    pass
                else:
                    self.duplicate_active_track()
                return
            elif k == Qt.Key.Key_C:
                if hasattr(win, "copy_selection"): win.copy_selection()
                return
            elif k == Qt.Key.Key_V:
                if hasattr(win, "paste_selection"): win.paste_selection()
                return
            elif k == Qt.Key.Key_A:
                if hasattr(win, "select_all"): win.select_all()
                return
            elif k == Qt.Key.Key_Z:
                if event.modifiers() & Qt.KeyboardModifier.ShiftModifier:
                    if hasattr(win, "redo"): win.redo()
                else:
                    if hasattr(win, "undo"): win.undo()
                return
            elif k == Qt.Key.Key_Y:
                if hasattr(win, "redo"): win.redo()
                return
            elif k == Qt.Key.Key_S:
                if event.modifiers() & Qt.KeyboardModifier.ShiftModifier:
                    if hasattr(win, "save_as_dialog"): win.save_as_dialog()
                else:
                    if hasattr(win, "save_project"): win.save_project()
                return
        super().keyPressEvent(event)

    def _on_group_summary_canvas_clicked(self, gid: str):
        """Selects the clicked collapsed Canvas summary bar directly in Master Canvas & Preview."""
        mct = getattr(self, "master_canvas_track", None)
        if mct is None:
            return
        from .master_canvas_studio import _find_group_entry
        grp = _find_group_entry(self.project, gid)
        if grp is not None:
            mct.set_active_target_group(grp.get("target_group", "umbrella"), emit_signal=True)
            mct._select_group_in_timeline(grp)
            self.playhead_moved.emit(float(grp["start_time"]))

    def toggle_device_group_collapsed(self, device_type: DeviceType, collapsed: Optional[bool] = None):
        """Collapses or expands all TrackLaneWidgets of a given DeviceType (folder fold toggle; Payung & Payung V1 share 1 group)."""
        grp_key = DeviceType.UMBRELLA if device_type in (DeviceType.UMBRELLA, DeviceType.UMBRELLA_V1) else device_type
        cur = bool(self._collapsed_groups.get(grp_key, False))
        new_val = (not cur) if collapsed is None else bool(collapsed)
        self._collapsed_groups[grp_key] = new_val
        if grp_key == DeviceType.UMBRELLA:
            self._umbrella_tracks_collapsed = new_val
            if hasattr(self, "master_canvas_track"):
                self.master_canvas_track.tracks_collapsed = new_val
                self.master_canvas_track.update()
        for gfw in getattr(self, "group_folder_widgets", []):
            if gfw.device_type == grp_key:
                gfw.is_collapsed = new_val
                gfw.setFixedHeight(24 if new_val else 18)
                gfw.update()
        for tlw in self.track_lane_widgets:
            t_grp = DeviceType.UMBRELLA if tlw.track.device_type in (DeviceType.UMBRELLA, DeviceType.UMBRELLA_V1) else tlw.track.device_type
            if t_grp == grp_key:
                tlw.setVisible(not new_val)
        if hasattr(self, "playhead_overlay"):
            self.playhead_overlay.update()

    def update_master_canvas_visibility(self):
        if hasattr(self, "master_canvas_track"):
            from ..core.pro_license import is_owner_pro_enabled
            from .master_canvas_studio import get_available_master_canvas_lanes
            has_tracks = len(getattr(self.project, "tracks", None) or []) > 0
            avail_lanes = get_available_master_canvas_lanes(self.project)
            vis = bool(is_owner_pro_enabled() and has_tracks and len(avail_lanes) > 0)
            self.master_canvas_track.project = self.project
            if avail_lanes and getattr(self.master_canvas_track, "active_target_group", "umbrella") not in avail_lanes:
                self.master_canvas_track.set_active_target_group(avail_lanes[0], emit_signal=True)
            self.master_canvas_track.tracks_collapsed = bool(self._collapsed_groups.get(DeviceType.UMBRELLA, self._umbrella_tracks_collapsed))
            self.master_canvas_track.sync_dynamic_height()
            self.master_canvas_track.setVisible(vis)
            self.master_canvas_track.update()
            for tlw in self.track_lane_widgets:
                t_grp = DeviceType.UMBRELLA if tlw.track.device_type in (DeviceType.UMBRELLA, DeviceType.UMBRELLA_V1) else tlw.track.device_type
                is_col = bool(self._collapsed_groups.get(t_grp, False))
                tlw.setVisible(not is_col)
        win = self.window()
        sim = getattr(win, "simulator", None) if win is not None else None
        ics = getattr(sim, "inline_canvas_stage", None) if sim is not None else None
        if ics is not None and hasattr(ics, "sync_available_device_groups"):
            ics.sync_available_device_groups(self.project)

    def set_umbrella_tracks_collapsed(self, collapsed: bool):
        """Collapses/expands active group tracks under Master Canvas to keep timeline tidy."""
        mct = getattr(self, "master_canvas_track", None)
        tg = str(getattr(mct, "active_target_group", "umbrella") or "umbrella").lower()
        target_dt = DeviceType.COSTUME if tg == "costume" else DeviceType.UMBRELLA
        self.toggle_device_group_collapsed(target_dt, collapsed=bool(collapsed))

    def set_advance_mode(self, enabled: bool):
        if hasattr(self, "blocking_track"):
            self.blocking_track.setVisible(bool(enabled))
            self.blocking_track.update()
        self.update_master_canvas_visibility()
        self.playhead_overlay.update()

    def get_lane_height(self) -> int:
        return 28 if getattr(self, "compact_tracks", True) else 56

    def toggle_compact_tracks(self) -> bool:
        """Toggles track row height between Compact (34px) and Normal (62px) via Shortcut 'V'."""
        vbar = self.scroll_tracks.verticalScrollBar()
        old_v = vbar.value() if vbar else 0
        self.compact_tracks = not getattr(self, "compact_tracks", True)
        new_h = self.get_lane_height()
        for lane in self.track_lane_widgets:
            lane.setFixedHeight(new_h)
            lane.update()
        if vbar:
            QTimer.singleShot(0, lambda v=old_v: vbar.setValue(min(v, vbar.maximum())))
        self.playhead_overlay.update()
        return self.compact_tracks

    def _start_vclone_autoscroll(self, src_lane: 'TrackLaneWidget', global_pos: QPoint):
        self._vclone_src_lane = src_lane
        self._vclone_global_pos = global_pos
        self._update_vclone_drag(src_lane, global_pos)
        if not self._vclone_autoscroll_timer.isActive():
            self._vclone_autoscroll_timer.start()

    def _stop_vclone_autoscroll(self):
        self._vclone_autoscroll_timer.stop()
        self._vclone_src_lane = None
        self._vclone_global_pos = None

    def _update_vclone_drag(self, src_lane: 'TrackLaneWidget', global_pos: QPoint):
        self._vclone_src_lane = src_lane
        self._vclone_global_pos = global_pos
        target_lane = self.get_lane_at_global_pos(global_pos)
        lanes = self.track_lane_widgets
        if target_lane is None and lanes:
            vp = self.scroll_tracks.viewport()
            local_y = vp.mapFromGlobal(global_pos).y()
            if local_y >= vp.height():
                target_lane = lanes[-1]
            elif local_y <= 0:
                target_lane = lanes[0]

        # Order target lanes outward from src_lane so Wave Effect steps smoothly 1..N toward cursor.
        # Hold ALT while dragging for Center-Out Symmetry Wave (mirrors symmetrically to BOTH sides)!
        is_symmetry = bool(QApplication.keyboardModifiers() & Qt.KeyboardModifier.AltModifier)
        target_lanes = []
        lane_steps: Dict['TrackLaneWidget', int] = {}
        max_step = 0
        if target_lane and target_lane != src_lane and target_lane in lanes and src_lane in lanes:
            src_i = lanes.index(src_lane)
            tgt_i = lanes.index(target_lane)
            span = abs(tgt_i - src_i)
            max_step = span
            if is_symmetry:
                for k in range(1, span + 1):
                    if src_i + k < len(lanes):
                        l_dn = lanes[src_i + k]
                        target_lanes.append(l_dn)
                        lane_steps[l_dn] = k
                    if src_i - k >= 0:
                        l_up = lanes[src_i - k]
                        target_lanes.append(l_up)
                        lane_steps[l_up] = k
            else:
                ordered = lanes[src_i + 1 : tgt_i + 1] if tgt_i > src_i else list(reversed(lanes[tgt_i : src_i]))
                for k, l_item in enumerate(ordered, start=1):
                    target_lanes.append(l_item)
                    lane_steps[l_item] = k

        offsets: Dict['TrackLaneWidget', float] = {}
        step_dt = 0.0
        drag_clip = getattr(src_lane, "dragged_clip", None)
        if target_lanes and drag_clip is not None and max_step > 0:
            orig_start = float(drag_clip.start_time)
            dx_px = float(global_pos.x()) - float(getattr(src_lane, "vertical_clone_start_x", global_pos.x()))
            if abs(dx_px) < 10.0:
                total_dt = 0.0
            else:
                pps = max(1.0, float(self.ruler.pixels_per_second))
                raw_tip_t = max(0.0, orig_start + (dx_px / pps))
                if getattr(self, "magnet_enabled", True) and target_lane is not None:
                    snapped_t = target_lane._get_snap_target(raw_tip_t, snap_px=10.0)
                    if abs(snapped_t - raw_tip_t) <= (10.0 / pps):
                        raw_tip_t = max(0.0, snapped_t)
                total_dt = raw_tip_t - orig_start

            step_dt = total_dt / float(max_step)
            for lane in target_lanes:
                k = lane_steps.get(lane, 1)
                t_k = max(0.0, round(orig_start + step_dt * k, 3))
                offsets[lane] = t_k

        src_lane.vertical_clone_target_lanes = target_lanes
        src_lane.vertical_clone_target_offsets = offsets
        src_lane.vertical_clone_step_dt = step_dt
        self.update_all_lanes()
        if hasattr(self, "playhead_overlay"):
            self.playhead_overlay.update()

    def _on_vclone_autoscroll_tick(self):
        if self._vclone_src_lane is None or self._vclone_global_pos is None:
            self._stop_vclone_autoscroll()
            return
        if not getattr(self._vclone_src_lane, "is_vertical_cloning", False):
            self._stop_vclone_autoscroll()
            return
        vp = self.scroll_tracks.viewport()
        vbar = self.scroll_tracks.verticalScrollBar()
        local_y = vp.mapFromGlobal(self._vclone_global_pos).y()
        edge_zone = 28
        delta = 0
        if local_y > vp.height() - edge_zone:
            overshoot = local_y - (vp.height() - edge_zone)
            delta = min(28, max(6, int(overshoot * 0.45)))
        elif local_y < edge_zone:
            overshoot = edge_zone - local_y
            delta = -min(28, max(6, int(overshoot * 0.45)))
        if delta != 0 and vbar is not None:
            old_val = vbar.value()
            vbar.setValue(max(vbar.minimum(), min(vbar.maximum(), old_val + delta)))
            if vbar.value() != old_val:
                self._update_vclone_drag(self._vclone_src_lane, self._vclone_global_pos)

    def refresh_tracks(self):
        vbar = self.scroll_tracks.verticalScrollBar()
        saved_vscroll = vbar.value() if vbar else 0

        if hasattr(self, "blocking_track") and self.blocking_track.isVisible():
            self.blocking_track.project = self.project
            self.blocking_track.update()
        self.update_master_canvas_visibility()
        for gfw in getattr(self, "group_folder_widgets", []):
            gfw.setParent(None)
        if hasattr(self, "group_folder_widgets"):
            self.group_folder_widgets.clear()
        for tlw in self.track_lane_widgets:
            tlw.setParent(None)
        self.track_lane_widgets.clear()

        has_tracks = len(self.project.tracks) > 0
        self.lbl_empty_tracks.setVisible(not has_tracks)

        lane_h = self.get_lane_height()
        group_order: List[DeviceType] = []
        grouped_tracks = []
        for track in self.project.tracks:
            grp_dt = DeviceType.UMBRELLA if track.device_type in (DeviceType.UMBRELLA, DeviceType.UMBRELLA_V1) else track.device_type
            if grp_dt not in group_order:
                group_order.append(grp_dt)
        for dtype in group_order:
            same_grp_tracks = [
                t for t in self.project.tracks
                if (DeviceType.UMBRELLA if t.device_type in (DeviceType.UMBRELLA, DeviceType.UMBRELLA_V1) else t.device_type) == dtype
            ]
            grouped_tracks.extend(same_grp_tracks)
            is_grp_col = bool(self._collapsed_groups.get(dtype, False))
            g_hdr = DeviceGroupFolderHeader(dtype, same_grp_tracks, self.ruler, collapsed=is_grp_col, parent=self.tracks_container)
            g_hdr.toggled.connect(self.toggle_device_group_collapsed)
            g_hdr.summary_group_clicked.connect(self._on_group_summary_canvas_clicked)
            self.group_folder_widgets.append(g_hdr)
            self.tracks_layout.addWidget(g_hdr)

            for track in same_grp_tracks:
                tlw = TrackLaneWidget(track, self.project, self.ruler, self, self.tracks_container)
                tlw.setFixedHeight(lane_h)
                tlw.magnet_enabled = self.magnet_enabled
                tlw.installEventFilter(self)
                tlw.setMouseTracking(True)
                tlw.clip_selected.connect(self.clip_selected.emit)
                tlw.clip_modified.connect(self.clip_modified.emit)
                tlw.track_deleted.connect(self._delete_track)
                if self._collapsed_groups.get(track.device_type, False):
                    tlw.setVisible(False)
                self.track_lane_widgets.append(tlw)
                self.tracks_layout.addWidget(tlw)

        if grouped_tracks != self.project.tracks and len(grouped_tracks) == len(self.project.tracks):
            self.project.tracks = grouped_tracks

        self._update_h_scroll_range()
        self.ruler.update()
        self.audio_track.update()
        self.playhead_overlay.update()

        # Lock vertical scroll position so adding/editing clips on Device 1 NEVER jumps to the bottom!
        if vbar is not None:
            vbar.setValue(min(saved_vscroll, vbar.maximum()))
            QTimer.singleShot(0, lambda v=saved_vscroll, b=vbar: b.setValue(min(v, b.maximum())))

    def set_magnet_enabled(self, enabled: bool):
        self.magnet_enabled = enabled
        self.ruler.magnet_enabled = enabled
        if hasattr(self, "blocking_track"):
            self.blocking_track.magnet_enabled = enabled
        if hasattr(self, "master_canvas_track"):
            self.master_canvas_track.magnet_enabled = enabled
        for lane in self.track_lane_widgets:
            lane.magnet_enabled = enabled
        self.ruler.update()
        self.update_all_lanes()

    def set_active_track(self, track: Optional[TrackModel]):
        self.active_track = track
        if track is not None:
            bt = getattr(self, "blocking_track", None)
            if bt is not None and bt.selected_formation is not None:
                bt.set_selected_formation(None)
        self.track_selected.emit(track)
        self.update_all_lanes()

    def update_all_lanes(self, content_only: bool = False):
        if not content_only:
            if hasattr(self, "master_canvas_track") and self.master_canvas_track.isVisible():
                self.master_canvas_track.update()
            for gfw in getattr(self, "group_folder_widgets", []):
                gfw.update()
            for lane in self.track_lane_widgets:
                lane.update()
            return
        hw = self.ruler.header_width
        vbar = self.scroll_tracks.verticalScrollBar()
        vis_top = vbar.value() if vbar else 0
        vis_bot = vis_top + self.scroll_tracks.viewport().height()
        for lane in self.track_lane_widgets:
            ly = lane.y()
            lh = lane.height()
            if (ly + lh) < vis_top or ly > vis_bot:
                continue
            lw = max(1, lane.width() - hw)
            lane.update(QRect(hw, 0, lw, lh))

    def select_all(self):
        """Selects all clips across all tracks AND Master Canvas groups simultaneously (Ctrl+A)."""
        self.selected_clips.clear()
        for track in self.project.tracks:
            for clip in track.clips:
                self.selected_clips.append(clip)
        mct = getattr(self, "master_canvas_track", None)
        if mct is not None and mct.isVisible():
            from .master_canvas_studio import collect_master_canvas_groups
            grps = collect_master_canvas_groups(self.project, target_group=None)
            mct.selected_gids = {g["gid"] for g in grps}
            mct.selected_gid = grps[-1]["gid"] if grps else None
            mct.update()
        self.update_all_lanes()
        if self.selected_clips:
            self.clip_selected.emit(self.selected_clips[-1])

    def clear_selection(self):
        self.selected_clips.clear()
        mct = getattr(self, "master_canvas_track", None)
        if mct is not None:
            if hasattr(mct, "selected_gids"):
                mct.selected_gids.clear()
            mct.selected_gid = None
            mct.update()
        self.update_all_lanes()
        self.clip_selected.emit(None)

    def delete_selected_clips(self):
        """Deletes all selected clips (expanding any `[CANVAS]` clip deletion across the entire Master Canvas group)."""
        if not self.selected_clips:
            return
        self.project.push_undo_state()
        del_gids = set()
        for c in self.selected_clips:
            cm = getattr(c, "canvas_meta", None)
            if isinstance(cm, dict) and cm.get("canvas_group_id"):
                del_gids.add(str(cm.get("canvas_group_id")))

        for clip in list(self.selected_clips):
            for track in self.project.tracks:
                if clip in track.clips:
                    track.remove_clip(clip.id)
        if del_gids:
            for track in self.project.tracks:
                for clip in list(track.clips):
                    cm = getattr(clip, "canvas_meta", None)
                    if isinstance(cm, dict) and str(cm.get("canvas_group_id") or "") in del_gids:
                        track.remove_clip(clip.id)
            mct = getattr(self, "master_canvas_track", None)
            if mct is not None:
                if str(getattr(mct, "selected_gid", "") or "") in del_gids:
                    mct.selected_gid = None
                mct.update()
        self.selected_clips.clear()
        self.project.sync_end_range_after_edit()
        self.refresh_tracks()
        self.clip_modified.emit()
        self.clip_selected.emit(None)

    def start_rubberband(self, origin_global: QPoint, clear_selection: bool = True, target: str = "clips"):
        """Initiates multi-selection rubberband scoped to 'clips', 'canvas' (MASTER CANVAS), or 'blocking' (STAGE BLOCKING)."""
        self._rb_target = target if target in ("blocking", "canvas") else "clips"
        if clear_selection:
            self.selected_clips.clear()
            bt = getattr(self, "blocking_track", None)
            if bt is not None:
                bt.set_selected_formations([])
            mct = getattr(self, "master_canvas_track", None)
            if mct is not None:
                if hasattr(mct, "selected_gids"):
                    mct.selected_gids.clear()
                mct.selected_gid = None
                mct.update()
        self.rubberband_origin = origin_global
        self._rb_last_global = origin_global
        self.rubberband_rect = QRect(origin_global, origin_global)
        self._ensure_rb_autoscroll_timer(True)
        self.playhead_overlay.update()

    def _ensure_rb_autoscroll_timer(self, active: bool):
        if not hasattr(self, "_rb_autoscroll_timer"):
            self._rb_autoscroll_timer = QTimer(self)
            self._rb_autoscroll_timer.setInterval(25)
            self._rb_autoscroll_timer.timeout.connect(self._on_rb_autoscroll_tick)
        if active:
            if not self._rb_autoscroll_timer.isActive():
                self._rb_autoscroll_timer.start()
        else:
            if self._rb_autoscroll_timer.isActive():
                self._rb_autoscroll_timer.stop()

    def _on_rb_autoscroll_tick(self):
        if self.rubberband_origin is None or getattr(self, "_rb_last_global", None) is None:
            self._ensure_rb_autoscroll_timer(False)
            return
        gpos = self._rb_last_global
        local_tv = self.mapFromGlobal(gpos)
        hw = float(self.ruler.header_width)
        margin_x = 42.0
        dx = 0
        if local_tv.x() < hw + margin_x:
            ratio = min(2.0, (hw + margin_x - local_tv.x()) / margin_x)
            dx = -max(6, int(round(24 * ratio)))
        elif local_tv.x() > self.width() - margin_x:
            ratio = min(2.0, (local_tv.x() - (self.width() - margin_x)) / margin_x)
            dx = max(6, int(round(24 * ratio)))

        dy = 0
        if getattr(self, "_rb_target", "clips") != "blocking":
            vp = self.scroll_tracks.viewport()
            local_vp = vp.mapFromGlobal(gpos)
            margin_y = 30.0
            if local_vp.y() < margin_y:
                dy = -14
            elif local_vp.y() > vp.height() - margin_y:
                dy = 14

        scrolled = False
        if dx != 0 and hasattr(self, "h_scrollbar"):
            old_h = self.h_scrollbar.value()
            new_h = max(self.h_scrollbar.minimum(), min(self.h_scrollbar.maximum(), old_h + dx))
            if new_h != old_h:
                self.h_scrollbar.setValue(new_h)
                actual_dx = new_h - old_h
                self.rubberband_origin = QPoint(self.rubberband_origin.x() - actual_dx, self.rubberband_origin.y())
                scrolled = True
        if dy != 0:
            vbar = self.scroll_tracks.verticalScrollBar()
            old_v = vbar.value()
            new_v = max(vbar.minimum(), min(vbar.maximum(), old_v + dy))
            if new_v != old_v:
                vbar.setValue(new_v)
                actual_dy = new_v - old_v
                self.rubberband_origin = QPoint(self.rubberband_origin.x(), self.rubberband_origin.y() - actual_dy)
                scrolled = True
        if scrolled:
            self.update_rubberband(gpos)

    def update_rubberband(self, current_global: QPoint):
        """Updates the rubberband box strictly scoped to EITHER material clips OR STAGE BLOCKING (never mixed!)."""
        self._rb_last_global = current_global
        if self.rubberband_origin is None:
            self.start_rubberband(current_global)
            return

        rb_target = getattr(self, "_rb_target", "clips")
        x1 = min(self.rubberband_origin.x(), current_global.x())
        raw_y1 = min(self.rubberband_origin.y(), current_global.y())
        x2 = max(self.rubberband_origin.x(), current_global.x())
        raw_y2 = max(self.rubberband_origin.y(), current_global.y())

        # Unclamped hit_rect preserves selection of clips/tracks that have auto-scrolled off-screen!
        hit_rect = QRect(x1, raw_y1, max(1, x2 - x1), max(1, raw_y2 - raw_y1))

        # Visually clamp drawn rubberband_rect to its timeline zone ('clips' + Master Canvas, 'canvas', or 'blocking')
        vis_y1, vis_y2 = raw_y1, raw_y2
        mct = getattr(self, "master_canvas_track", None)
        if rb_target == "canvas":
            if mct is not None and mct.isVisible():
                mc_top = mct.mapToGlobal(QPoint(0, 0)).y()
                mc_bot = mc_top + mct.height()
                vis_y1 = max(mc_top, min(mc_bot, raw_y1))
                vis_y2 = max(mc_top, min(mc_bot, raw_y2))
        elif rb_target == "clips":
            vp = self.scroll_tracks.viewport()
            vp_top = vp.mapToGlobal(QPoint(0, 0)).y()
            if mct is not None and mct.isVisible():
                vp_top = min(vp_top, mct.mapToGlobal(QPoint(0, 0)).y())
            vp_bot = vp.mapToGlobal(QPoint(0, 0)).y() + vp.height()
            vis_y1 = max(vp_top, min(vp_bot, raw_y1))
            vis_y2 = max(vp_top, min(vp_bot, raw_y2))
        else:
            bt = getattr(self, "blocking_track", None)
            if bt is not None and bt.isVisible():
                bt_top = bt.mapToGlobal(QPoint(0, 0)).y()
                bt_bot = bt_top + bt.height()
                vis_y1 = max(bt_top, min(bt_bot, raw_y1))
                vis_y2 = max(bt_top, min(bt_bot, raw_y2))

        self.rubberband_rect = QRect(x1, vis_y1, max(1, x2 - x1), max(1, vis_y2 - vis_y1))

        if rb_target == "canvas":
            new_sel = []
            sel_gids = set()
            if mct is not None and mct.isVisible():
                from .master_canvas_studio import collect_master_canvas_groups
                groups = collect_master_canvas_groups(self.project, target_group=None)
                active_lanes = mct._active_lane_keys(groups)
                n_lanes = max(1, len(active_lanes))
                for g in groups:
                    g_tg = g.get("target_group", "umbrella")
                    l_idx = active_lanes.index(g_tg) if g_tg in active_lanes else 0
                    ly0, ly1 = mct._lane_y_bounds(l_idx, n_lanes)
                    gx0 = mct.ruler.time_to_x(g["start_time"])
                    gx1 = mct.ruler.time_to_x(g["end_time"])
                    g_local = QRect(int(gx0), int(ly0), max(6, int(gx1 - gx0)), max(4, int(ly1 - ly0)))
                    g_global = QRect(mct.mapToGlobal(g_local.topLeft()), g_local.size())
                    if hit_rect.intersects(g_global):
                        sel_gids.add(g["gid"])
                        for _t, cl in g["clips"]:
                            if cl not in new_sel:
                                new_sel.append(cl)
                mct.selected_gids = sel_gids
                mct.selected_gid = next(iter(reversed(list(sel_gids))), None) if sel_gids else None
                mct.update()
            self.selected_clips = new_sel
            self.update_all_lanes()
        elif rb_target == "clips":
            new_sel = []
            sel_gids = set()
            if mct is not None and mct.isVisible():
                from .master_canvas_studio import collect_master_canvas_groups
                groups = collect_master_canvas_groups(self.project, target_group=None)
                active_lanes = mct._active_lane_keys(groups)
                n_lanes = max(1, len(active_lanes))
                for g in groups:
                    g_tg = g.get("target_group", "umbrella")
                    l_idx = active_lanes.index(g_tg) if g_tg in active_lanes else 0
                    ly0, ly1 = mct._lane_y_bounds(l_idx, n_lanes)
                    gx0 = mct.ruler.time_to_x(g["start_time"])
                    gx1 = mct.ruler.time_to_x(g["end_time"])
                    g_local = QRect(int(gx0), int(ly0), max(6, int(gx1 - gx0)), max(4, int(ly1 - ly0)))
                    g_global = QRect(mct.mapToGlobal(g_local.topLeft()), g_local.size())
                    if hit_rect.intersects(g_global):
                        sel_gids.add(g["gid"])
                        for _t, cl in g["clips"]:
                            if cl not in new_sel:
                                new_sel.append(cl)
            for lane in self.track_lane_widgets:
                for clip in lane.track.clips:
                    cx = lane.ruler.time_to_x(clip.start_time)
                    cw = max(4.0, clip.duration * lane.ruler.pixels_per_second)
                    clip_local = QRect(int(cx), 2, int(cw), max(4, lane.height() - 4))
                    clip_global = QRect(lane.mapToGlobal(clip_local.topLeft()), clip_local.size())
                    if hit_rect.intersects(clip_global):
                        if clip not in new_sel:
                            new_sel.append(clip)
                        cm = getattr(clip, "canvas_meta", None)
                        if isinstance(cm, dict) and cm.get("canvas_group_id"):
                            sel_gids.add(str(cm["canvas_group_id"]))
            if mct is not None:
                mct.selected_gids = sel_gids
                mct.selected_gid = next(iter(sel_gids), None) if sel_gids else None
                mct.update()
            self.selected_clips = new_sel
            self.update_all_lanes()
        else:
            bt = getattr(self, "blocking_track", None)
            if bt is not None and bt.isVisible():
                sel_forms = []
                for f in bt._get_formations():
                    fx = bt.ruler.time_to_x(f.start_time)
                    fw = max(14.0, f.duration * bt.ruler.pixels_per_second)
                    f_local = QRect(int(fx), 2, int(fw), max(4, bt.height() - 4))
                    f_global = QRect(bt.mapToGlobal(f_local.topLeft()), f_local.size())
                    if hit_rect.intersects(f_global):
                        sel_forms.append(f)
                bt.set_selected_formations(sel_forms)

        self.playhead_overlay.update()

    def finish_rubberband(self):
        """Finishes rubberband selection."""
        self._ensure_rb_autoscroll_timer(False)
        self.rubberband_origin = None
        self._rb_last_global = None
        self.rubberband_rect = None
        self.playhead_overlay.update()
        bt = getattr(self, "blocking_track", None)
        if bt is not None and bt.isVisible() and bt.selected_formations:
            bt.formation_selected.emit(bt.selected_formation)
        if self.selected_clips:
            self.clip_selected.emit(self.selected_clips[-1])
        else:
            self.clip_selected.emit(None)

    def copy_selected_clips(self) -> List[Dict[str, Any]]:
        """Returns serialized dictionaries of all selected clips with relative multi-device track offsets (Ctrl+C)."""
        if not self.selected_clips:
            return []
        clip_to_track_idx = {}
        for ti, tr in enumerate(self.project.tracks):
            for c in tr.clips:
                clip_to_track_idx[c.id] = ti
        indices = [clip_to_track_idx.get(c.id, 0) for c in self.selected_clips]
        min_ti = min(indices) if indices else 0
        out = []
        for c in self.selected_clips:
            d = c.to_dict()
            d["_track_offset"] = clip_to_track_idx.get(c.id, min_ti) - min_ti
            out.append(d)
        return out

    def paste_clips(self, clips_data: List[Dict[str, Any]], target_track: Optional[TrackModel] = None):
        """Pastes clips from clipboard into target track starting at playhead (Ctrl+V)."""
        if not clips_data or not self.project.tracks:
            return

        self.project.push_undo_state()
        track = target_track or self.active_track or self.project.tracks[0]

        base_time = self.project.playhead_time
        min_start = min(cd.get("start_time", 0.0) for cd in clips_data)

        new_clips = []
        for cd in clips_data:
            cloned = TimelineClipModel.from_dict(cd)
            rel_offset = cd.get("start_time", 0.0) - min_start
            cloned.start_time = max(0.0, base_time + rel_offset)
            cloned.id = str(uuid.uuid4())[:8]
            track.add_clip(cloned, auto_trim=True)
            new_clips.append(cloned)

        self.selected_clips = new_clips
        if new_clips:
            max_end = max(c.end_time for c in new_clips)
            self.set_playhead_time(max_end)
            self.playhead_moved.emit(max_end)
            self.clip_selected.emit(new_clips[-1])

        self.project.sync_end_range_after_edit()
        self.refresh_tracks()
        self.clip_modified.emit()

    def get_lane_at_global_pos(self, global_pos: QPoint) -> Optional[TrackLaneWidget]:
        """Finds which TrackLaneWidget is located under the global screen coordinate."""
        for lane in self.track_lane_widgets:
            rect = QRect(lane.mapToGlobal(QPoint(0, 0)), lane.size())
            if rect.contains(global_pos):
                return lane
        return None

    def start_floating_paste(self, clips_data: List[Dict[str, Any]], fixed_duration: bool = True):
        """Initiates floating placement mode where a ghost clip follows the mouse cursor."""
        if not clips_data or not self.project.tracks:
            return
        # For drag & drop external MP4 (fixed_duration=False): lock max duration ONLY for non-builtin user videos
        has_locked_video = any(
            (
                c.get("asset_type") == "video"
                and not str(c.get("asset_path", "") or "").lower().endswith(".gif")
                and not FrameProcessor.is_builtin_loop_asset(str(c.get("asset_path", "") or ""))
            )
            for c in clips_data
        )
        from PySide6.QtGui import QCursor
        self.is_floating_paste = True
        self.floating_phase = "position"
        self.floating_fixed_duration = bool(fixed_duration)
        self.floating_clips_data = [dict(cd) for cd in clips_data]
        self.floating_start_time = 0.0
        base_dur = max(0.2, float(clips_data[0].get("duration", 5.0)))
        self.floating_duration = base_dur
        self.floating_max_duration = base_dur if (has_locked_video and not fixed_duration) else None
        self.floating_mouse_pos = QCursor.pos()
        self.floating_target_lane = self.get_lane_at_global_pos(self.floating_mouse_pos) or (self.track_lane_widgets[0] if self.track_lane_widgets else None)
        self.floating_target_lanes = [self.floating_target_lane] if self.floating_target_lane else []
        self._floating_press_start_pos = None
        self._floating_press_active = False
        self.setMouseTracking(True)
        if hasattr(self, "scroll_tracks"):
            self.scroll_tracks.viewport().setMouseTracking(True)
        if hasattr(self, "tracks_container"):
            self.tracks_container.setMouseTracking(True)
        self.setCursor(Qt.CursorShape.CrossCursor)
        self._ensure_floating_autoscroll_timer(True)
        self.playhead_overlay.update()
        win = self.window()
        if hasattr(win, "status_bar"):
            if fixed_duration:
                win.status_bar.show_message("Geser kursor ke posisi target lalu klik 1x untuk menempel materi dengan durasi asli (Esc batal)")
            elif self.floating_max_duration is not None:
                win.status_bar.show_message(f"Geser kursor lalu klik 1x untuk kunci awal video (maks {self.floating_max_duration:.1f}s — bisa diperpendek, Esc batal)")
            else:
                win.status_bar.show_message("Geser kursor ke posisi awal yang diinginkan, lalu klik 1x untuk mengunci awal materi (Esc batal)")

    def _update_floating_duration_from_pos(self, global_pos: QPoint):
        """Updates floating Phase 2 duration (horizontal, capped at real MP4 max duration if locked) AND multi-device vertical span."""
        base_lane = self.floating_target_lane or (self.track_lane_widgets[0] if self.track_lane_widgets else None)
        if not base_lane:
            return
        local_x = base_lane.mapFromGlobal(global_pos).x()
        curr_t = max(0.0, self.ruler.x_to_time(local_x))
        raw_end = max(self.floating_start_time + 0.1, curr_t)
        if self.magnet_enabled:
            raw_end = base_lane._get_snap_target(raw_end, snap_px=12.0)
        dur = max(0.1, raw_end - self.floating_start_time)
        max_dur = getattr(self, "floating_max_duration", None)
        if max_dur is not None:
            dur = min(float(max_dur), dur)
        self.floating_duration = dur

        # Vertical span across multiple devices when user moves cursor down/up during Phase 2!
        lanes = self.track_lane_widgets
        cur_lane = self.get_lane_at_global_pos(global_pos)
        if cur_lane is None and lanes:
            vp = self.scroll_tracks.viewport()
            vy = vp.mapFromGlobal(global_pos).y()
            vbar = self.scroll_tracks.verticalScrollBar()
            if vy > vp.height() - 16 and vbar:
                vbar.setValue(min(vbar.maximum(), vbar.value() + 14))
                cur_lane = self.get_lane_at_global_pos(global_pos) or lanes[-1]
            elif vy < 16 and vbar:
                vbar.setValue(max(vbar.minimum(), vbar.value() - 14))
                cur_lane = self.get_lane_at_global_pos(global_pos) or lanes[0]

        if cur_lane and base_lane in lanes and cur_lane in lanes:
            i0 = lanes.index(base_lane)
            i1 = lanes.index(cur_lane)
            lo, hi = (i0, i1) if i0 <= i1 else (i1, i0)
            self.floating_target_lanes = lanes[lo : hi + 1]
        else:
            self.floating_target_lanes = [base_lane]

    def mouseMoveEvent(self, event: QMouseEvent):
        if self.is_floating_paste:
            self.floating_mouse_pos = event.globalPosition().toPoint()
            if self.floating_phase == "position":
                self.floating_target_lane = self.get_lane_at_global_pos(self.floating_mouse_pos) or self.floating_target_lane
            elif self.floating_phase == "duration":
                self._update_floating_duration_from_pos(self.floating_mouse_pos)
            self.playhead_overlay.update()
        super().mouseMoveEvent(event)

    def autoscroll_at_global_pos(self, gpos: QPoint) -> bool:
        """Lightweight universal H+V edge auto-scroll helper shared by Floating Paste, Asset Drag, etc."""
        if gpos is None:
            return False
        local_tv = self.mapFromGlobal(gpos)
        hw = float(self.ruler.header_width)
        margin_x = 46.0
        dx = 0
        if local_tv.x() < hw + margin_x:
            ratio = min(2.0, (hw + margin_x - local_tv.x()) / margin_x)
            dx = -max(6, int(round(26 * ratio)))
        elif local_tv.x() > self.width() - margin_x:
            ratio = min(2.0, (local_tv.x() - (self.width() - margin_x)) / margin_x)
            dx = max(6, int(round(26 * ratio)))

        dy = 0
        vp = self.scroll_tracks.viewport()
        local_vp = vp.mapFromGlobal(gpos)
        margin_y = 28.0
        if local_vp.y() < margin_y:
            dy = -14
        elif local_vp.y() > vp.height() - margin_y:
            dy = 14

        scrolled = False
        if dx != 0 and hasattr(self, "h_scrollbar"):
            old_h = self.h_scrollbar.value()
            new_h = max(self.h_scrollbar.minimum(), min(self.h_scrollbar.maximum(), old_h + dx))
            if new_h != old_h:
                self.h_scrollbar.setValue(new_h)
                scrolled = True
        if dy != 0:
            vbar = self.scroll_tracks.verticalScrollBar()
            old_v = vbar.value()
            new_v = max(vbar.minimum(), min(vbar.maximum(), old_v + dy))
            if new_v != old_v:
                vbar.setValue(new_v)
                scrolled = True
        return scrolled

    def _ensure_floating_autoscroll_timer(self, active: bool):
        if not hasattr(self, "_floating_autoscroll_timer"):
            self._floating_autoscroll_timer = QTimer(self)
            self._floating_autoscroll_timer.setInterval(25)
            self._floating_autoscroll_timer.timeout.connect(self._on_floating_autoscroll_tick)
        if active:
            if not self._floating_autoscroll_timer.isActive():
                self._floating_autoscroll_timer.start()
        else:
            if self._floating_autoscroll_timer.isActive():
                self._floating_autoscroll_timer.stop()

    def _on_floating_autoscroll_tick(self):
        if not self.is_floating_paste or self.floating_mouse_pos is None:
            self._ensure_floating_autoscroll_timer(False)
            return
        if self.autoscroll_at_global_pos(self.floating_mouse_pos):
            if self.floating_phase == "position":
                self.floating_target_lane = self.get_lane_at_global_pos(self.floating_mouse_pos) or self.floating_target_lane
            elif self.floating_phase == "duration":
                self._update_floating_duration_from_pos(self.floating_mouse_pos)
            self.playhead_overlay.update()

    def cancel_floating_paste(self):
        """Cancels floating paste/placement mode and removes ghost overlay without altering tracks."""
        self._ensure_floating_autoscroll_timer(False)
        self.is_floating_paste = False
        self.floating_phase = "position"
        self.floating_fixed_duration = True
        self.floating_clips_data.clear()
        self.floating_mouse_pos = None
        self.floating_target_lane = None
        self.floating_target_lanes = []
        self.floating_start_time = 0.0
        self.floating_duration = 5.0
        self.floating_max_duration = None
        self._floating_press_start_pos = None
        self._floating_press_active = False
        self._bg_rubberbanding = False
        self.unsetCursor()
        for lane in self.track_lane_widgets:
            lane.dragged_clip = None
            lane.is_rubberbanding = False
            lane.unsetCursor()
        self.playhead_overlay.update()

    def execute_floating_duration_commit(self):
        """Finalizes the floating clip placement with the chosen duration across ALL spanned devices."""
        if not self.floating_clips_data:
            self.cancel_floating_paste()
            return

        lanes = [ln for ln in getattr(self, "floating_target_lanes", []) if ln and hasattr(ln, "track")]
        if not lanes:
            lane = self.floating_target_lane or (self.track_lane_widgets[0] if self.track_lane_widgets else None)
            if lane and hasattr(lane, "track"):
                lanes = [lane]
        if not lanes:
            self.cancel_floating_paste()
            return

        cd0 = self.floating_clips_data[0]
        self.project.push_undo_state()
        new_clips = []
        for ln in lanes:
            cd0_copy = dict(cd0)
            cd0_copy["start_time"] = self.floating_start_time
            cd0_copy["duration"] = max(0.1, self.floating_duration)
            cd0_copy["id"] = str(uuid.uuid4())[:8]
            nc = TimelineClipModel.from_dict(cd0_copy)
            ln.track.add_clip(nc, auto_trim=True)
            new_clips.append(nc)

        self.selected_clips = new_clips
        self.cancel_floating_paste()
        self.project.sync_end_range_after_edit()
        self.refresh_tracks()
        self.clip_modified.emit()
        self.clip_selected.emit(new_clips[-1])

        win = self.window()
        if hasattr(win, "status_bar"):
            if len(new_clips) > 1:
                win.status_bar.show_message(f"Materi '{new_clips[0].title}' diterapkan ke {len(new_clips)} device (durasi: {new_clips[0].duration:.2f}s)")
            else:
                win.status_bar.show_message(f"Materi '{new_clips[0].title}' berhasil diterapkan (durasi: {new_clips[0].duration:.2f}s)")
        if hasattr(win, "_render_current_frame"):
            win._render_current_frame()

    def handle_floating_left_click(self, lane, click_time: float, global_pos: QPoint):
        """Handles a left click during floating paste or placement cleanly in one shared path."""
        if not self.floating_clips_data:
            self.cancel_floating_paste()
            return
        if self.floating_phase == "position":
            if lane:
                if getattr(self, "magnet_enabled", True):
                    click_time = lane._get_snap_target(click_time, snap_px=10.0)
                if getattr(self, "floating_fixed_duration", True) and hasattr(lane, "track"):
                    self.execute_floating_paste(lane.track, click_time)
                    return
                self.floating_target_lane = lane
                self.floating_target_lanes = [lane]
                self.floating_start_time = click_time
                max_dur = getattr(self, "floating_max_duration", None)
                avail_space = float(max_dur) if max_dur is not None else 5.0
                if hasattr(lane, "track"):
                    future_clips = [c.start_time - click_time for c in lane.track.clips if c.start_time > click_time]
                    if future_clips:
                        avail_space = min(avail_space, min(future_clips))
                cap = float(max_dur) if max_dur is not None else 5.0
                self.floating_duration = max(0.2, min(cap, avail_space))
                self.floating_phase = "duration"
                self._floating_press_start_pos = global_pos
                self._floating_press_active = True
                self.playhead_overlay.update()
                win = self.window()
                if hasattr(win, "status_bar"):
                    if max_dur is not None:
                        win.status_bar.show_message(f"Geser ke kiri untuk perpendek video (maks terkunci {max_dur:.1f}s), lalu klik 1x untuk terapkan (Esc batal)")
                    else:
                        win.status_bar.show_message("Geser kursor ke kanan untuk atur durasi, lalu klik 1x untuk terapkan (Esc batal)")
        elif self.floating_phase == "duration":
            self.execute_floating_duration_commit()

    def execute_floating_paste(self, target_track: TrackModel, start_time: float):
        """Pastes floating clips preserving BOTH exact timing offsets (wave effect) AND multi-device track offsets!"""
        if not self.floating_clips_data:
            self.cancel_floating_paste()
            return

        self.project.push_undo_state()
        min_start = min(float(cd.get("start_time", 0.0)) for cd in self.floating_clips_data)
        base_idx = self.project.tracks.index(target_track) if target_track in self.project.tracks else 0
        num_tracks = len(self.project.tracks)
        new_clips = []
        used_tracks = set()
        for cd in self.floating_clips_data:
            cloned = TimelineClipModel.from_dict(cd)
            rel_offset = float(cd.get("start_time", 0.0)) - min_start
            t_off = int(cd.get("_track_offset", 0))
            dst_idx = max(0, min(num_tracks - 1, base_idx + t_off))
            dst_track = self.project.tracks[dst_idx]
            cloned.start_time = max(0.0, round(start_time + rel_offset, 3))
            cloned.duration = max(0.05, round(float(cd.get("duration", cloned.duration)), 3))
            cloned.id = str(uuid.uuid4())[:8]
            dst_track.add_clip(cloned, auto_trim=True)
            new_clips.append(cloned)
            used_tracks.add(dst_track.id)

        count = len(new_clips)
        self.selected_clips = new_clips
        self.cancel_floating_paste()
        self.set_active_track(target_track)
        self.project.sync_end_range_after_edit()
        self.refresh_tracks()
        self.clip_modified.emit()
        if new_clips:
            self.clip_selected.emit(new_clips[-1])
        win = self.window()
        if hasattr(win, "status_bar"):
            if len(used_tracks) > 1:
                win.status_bar.show_message(f"Ditempel {count} klip lintas {len(used_tracks)} device (timing & pola wave terjaga)")
            else:
                win.status_bar.show_message(f"Ditempel {count} klip (durasi asli) ke track '{target_track.name}'")
        if hasattr(win, "_render_current_frame"):
            win._render_current_frame()

    def mousePressEvent(self, event: QMouseEvent):
        if self.is_floating_paste:
            if event.button() == Qt.MouseButton.RightButton:
                self.cancel_floating_paste()
                return
            elif event.button() == Qt.MouseButton.LeftButton:
                gpos = event.globalPosition().toPoint()
                lane = self.get_lane_at_global_pos(gpos) or self.floating_target_lane or (self.track_lane_widgets[0] if self.track_lane_widgets else None)
                if lane:
                    click_x = lane.mapFromGlobal(gpos).x()
                    click_time = max(0.0, self.ruler.x_to_time(click_x))
                    self.handle_floating_left_click(lane, click_time, gpos)
                return
        super().mousePressEvent(event)

    def mouseReleaseEvent(self, event: QMouseEvent):
        if self.is_floating_paste and self.floating_phase == "duration":
            if getattr(self, "_floating_press_active", False):
                self._floating_press_active = False
                pos = event.globalPosition().toPoint()
                press_start = getattr(self, "_floating_press_start_pos", None)
                if press_start and (pos - press_start).manhattanLength() > 20 and self.floating_duration >= 0.3:
                    self.execute_floating_duration_commit()
                    return
        super().mouseReleaseEvent(event)

    def fit_timeline_to_view(self):
        """Zooms and scrolls the timeline so the entire song / clips span cleanly fits in 1 screen (Shift+Z)."""
        hw = self.ruler.header_width
        avail_w = max(240.0, float(self.width() - hw - 28))
        aud_end = 0.0
        if getattr(self.project, "audio_duration", 0.0) > 0.0:
            aud_end = float(getattr(self.project, "audio_start_time", 0.0) or 0.0) + float(self.project.audio_duration)
        last_clip = float(self.project.get_last_clip_end_time() or 0.0)
        end_rng = float(getattr(self.project, "end_range", 0.0) or 0.0)
        total_span = max(10.0, aud_end, last_clip, end_rng)
        target_pps = max(1.0, min(300.0, avail_w / (total_span * 1.04)))
        self.set_zoom(target_pps, anchor_time=0.0)
        if hasattr(self, "h_scrollbar"):
            self.h_scrollbar.setValue(0)
        self.ruler.scroll_x = 0.0
        self.update_all_lanes()

    def set_zoom(self, zoom_pps: float, anchor_x: Optional[float] = None, anchor_time: Optional[float] = None):
        old_pps = self.ruler.pixels_per_second
        new_pps = max(1.0, min(1600.0, float(zoom_pps)))
        if abs(new_pps - old_pps) < 0.001:
            return

        hw = self.ruler.header_width

        if anchor_time is None:
            if anchor_x is not None and anchor_x >= hw:
                anchor_time = self.ruler.x_to_time(anchor_x)
            else:
                anchor_time = self.project.playhead_time
                anchor_x = self.ruler.time_to_x(anchor_time)
        elif anchor_x is None:
            anchor_x = self.ruler.time_to_x(anchor_time)

        # Apply new zoom
        self.ruler.pixels_per_second = new_pps

        # Keep anchor_time directly at anchor_x
        new_scroll = (anchor_time * new_pps) - (anchor_x - hw)
        new_scroll = max(0, int(round(new_scroll)))

        self._update_h_scroll_range()
        self.h_scrollbar.setValue(new_scroll)
        self.ruler.scroll_x = self.h_scrollbar.value()

        self.ruler.update()
        self.update_all_lanes()
        self.audio_track.update()
        self.playhead_overlay.update()

    def _update_overlay_x_strip(self, *xs: Optional[float], half_width: int = 14):
        """Repaints only narrow vertical strip(s) on playhead_overlay instead of full-viewport repaint."""
        oh = self.playhead_overlay.height()
        ow = self.playhead_overlay.width()
        if oh <= 0 or ow <= 0:
            return
        for x in xs:
            if x is None:
                continue
            x0 = max(0, int(x) - half_width)
            x1 = min(ow, int(x) + half_width + 2)
            if x1 > x0:
                self.playhead_overlay.update(QRect(x0, 0, x1 - x0, oh))

    def _update_hover_overlay(self, *xs: Optional[float]):
        """Repaints the cursor hover dashed line AND its exact clamped top timestamp badge."""
        oh = self.playhead_overlay.height()
        ow = self.playhead_overlay.width()
        if oh <= 0 or ow <= 0:
            return
        hw = self.ruler.header_width
        badge_w = 78
        for x in xs:
            if x is None:
                continue
            # 1. Narrow vertical strip for the dashed guideline
            lx0 = max(0, int(x) - 3)
            lx1 = min(ow, int(x) + 4)
            if lx1 > lx0:
                self.playhead_overlay.update(QRect(lx0, 0, lx1 - lx0, oh))
            # 2. Exact clamped top badge strip (prevents leftover ghost fragments at left/right edges)
            bx = max(float(hw) + 2.0, min(float(ow - badge_w - 4), x - badge_w / 2.0))
            bx0 = max(0, int(bx) - 3)
            bx1 = min(ow, int(bx) + badge_w + 4)
            if bx1 > bx0:
                self.playhead_overlay.update(QRect(bx0, 0, bx1 - bx0, 24))

    def set_playhead_time(self, time_sec: float, update_lanes: bool = False):
        self.project.playhead_time = time_sec
        if self.playhead_overlay.geometry() != self.rect():
            self.playhead_overlay.setGeometry(self.rect())
            self.playhead_overlay.raise_()
        px = self.ruler.time_to_x(time_sec)
        hw = self.ruler.header_width
        w = self.width()
        old_scroll = self.ruler.scroll_x
        if px > w - 36:
            page_step = max(140, int((w - hw) * 0.72))
            target = int(self.ruler.scroll_x + (px - (w - 40)) + page_step)
            self.h_scrollbar.setValue(target)
        elif px < hw and self.ruler.scroll_x > 0:
            target = max(0, int(self.ruler.scroll_x - (hw - px + 60)))
            self.h_scrollbar.setValue(target)

        scrolled = (self.ruler.scroll_x != old_scroll)
        new_px = self.ruler.time_to_x(time_sec)
        old_px = getattr(self, "_last_playhead_px", None)

        if scrolled:
            self._last_playhead_px = new_px
            self.playhead_overlay.update()
            return
        drawn_px = getattr(self.playhead_overlay, "_drawn_playhead_px", None)
        if update_lanes:
            self._last_playhead_px = new_px
            self.ruler.update()
            if hasattr(self, "blocking_track") and self.blocking_track.isVisible():
                self.blocking_track.update()
            self.update_all_lanes()
            self.audio_track.update()
            self.playhead_overlay.update()
        elif self.is_floating_paste or self.rubberband_origin is not None or (drawn_px is not None and abs(new_px - drawn_px) > 28):
            self._last_playhead_px = new_px
            self.playhead_overlay.update()
        else:
            # Repaint unbroken full-height playhead strip from Ruler -> Stage Blocking -> Lanes -> Audio (including true last-drawn px!)
            self._update_overlay_x_strip(drawn_px, old_px, new_px, half_width=22)
            self._last_playhead_px = new_px

    def set_waveform(self, peaks: np.ndarray):
        self.audio_track.set_waveform(peaks)

    def _on_playhead_moved(self, time_sec: float):
        old_px = getattr(self, "_last_playhead_px", None)
        drawn_px = getattr(self.playhead_overlay, "_drawn_playhead_px", None)
        new_px = self.ruler.time_to_x(time_sec)
        self.playhead_moved.emit(time_sec)
        if self.is_floating_paste or self.rubberband_origin is not None or (drawn_px is not None and abs(new_px - drawn_px) > 28):
            self.playhead_overlay.update()
        else:
            self._update_overlay_x_strip(drawn_px, old_px, new_px, half_width=20)
        self._last_playhead_px = new_px

    def _delete_track(self, track_id: str):
        self.project.remove_track(track_id)
        self.project.auto_update_end_range()
        self.refresh_tracks()
        self.clip_modified.emit()

    def _clear_reorder_indicators(self):
        for lane in self.track_lane_widgets:
            if getattr(lane, "_reorder_drop_edge", None) is not None or getattr(lane, "_hdr_drag_active", False):
                lane._reorder_drop_edge = None
                lane.update()

    def _resolve_reorder_drop_target(self, src_lane: TrackLaneWidget, global_pos: QPoint):
        """Finds target TrackLaneWidget and edge ('top'/'bottom') under global_pos, supporting smooth vertical auto-scroll."""
        vp = self.scroll_tracks.viewport()
        vp_pt = vp.mapFromGlobal(global_pos)
        vbar = self.scroll_tracks.verticalScrollBar()
        if vbar is not None:
            if vp_pt.y() < 18:
                vbar.setValue(max(0, vbar.value() - 16))
            elif vp_pt.y() > vp.height() - 18:
                vbar.setValue(min(vbar.maximum(), vbar.value() + 16))

        src_grp = TrisukaProject._track_group_key(src_lane.track)
        same_lanes = [
            ln for ln in self.track_lane_widgets
            if ln.isVisible() and TrisukaProject._track_group_key(ln.track) == src_grp
        ]
        cand_lanes = same_lanes if len(same_lanes) > 1 else [ln for ln in self.track_lane_widgets if ln.isVisible()]
        if not cand_lanes:
            return None, None
        gy = global_pos.y()
        for ln in cand_lanes:
            top_g = ln.mapToGlobal(QPoint(0, 0)).y()
            bot_g = top_g + ln.height()
            if top_g <= gy <= bot_g:
                edge = "top" if gy < (top_g + ln.height() * 0.5) else "bottom"
                return ln, edge
        first_top = cand_lanes[0].mapToGlobal(QPoint(0, 0)).y()
        if gy < first_top:
            return cand_lanes[0], "top"
        return cand_lanes[-1], "bottom"

    def _update_track_reorder_drag(self, src_lane: TrackLaneWidget, global_pos: QPoint):
        tgt_lane, edge = self._resolve_reorder_drop_target(src_lane, global_pos)
        self._reorder_target_pair = (tgt_lane, edge)
        for ln in self.track_lane_widgets:
            want = edge if ln is tgt_lane else None
            if getattr(ln, "_reorder_drop_edge", None) != want:
                ln._reorder_drop_edge = want
                ln.update()
        win = self.window()
        if hasattr(win, "status_bar"):
            win.status_bar.show_message(f"Geser '{src_lane.track.name}' ke atas / bawah untuk ubah urutan device")

    def _finish_track_reorder_drag(self, src_lane: TrackLaneWidget):
        tgt_lane, edge = getattr(self, "_reorder_target_pair", (None, None))
        self._reorder_target_pair = (None, None)
        self._clear_reorder_indicators()
        src_lane.update()
        if tgt_lane is None or edge is None or tgt_lane is src_lane:
            return
        moved = self.project.move_track_to(
            src_lane.track.id,
            tgt_lane.track.id,
            insert_after=(edge == "bottom"),
        )
        if moved:
            self.refresh_tracks()
            self.set_active_track(src_lane.track)
            self.clip_modified.emit()
            win = self.window()
            if hasattr(win, "_update_undo_redo_ui"):
                win._update_undo_redo_ui()
            if hasattr(win, "_render_current_frame"):
                win._render_current_frame()
            if hasattr(win, "status_bar"):
                win.status_bar.show_message(f"Urutan device diperbarui: {src_lane.track.name}")

    def move_track_step(self, track_id: str, delta: int):
        if self.project.move_track_step(track_id, delta):
            trk = next((t for t in self.project.tracks if t.id == track_id), None)
            self.refresh_tracks()
            if trk is not None:
                self.set_active_track(trk)
            self.clip_modified.emit()
            win = self.window()
            if hasattr(win, "_update_undo_redo_ui"):
                win._update_undo_redo_ui()
            if hasattr(win, "_render_current_frame"):
                win._render_current_frame()

    def _add_marker(self, time_sec: float):
        self.project.add_marker(time_sec, f"Cue {len(self.project.markers) + 1}")
        self.ruler.update()
        self.playhead_overlay.update()

    def _delete_marker(self, marker_id: str):
        self.project.remove_marker(marker_id)
        self.ruler.update()
        self.playhead_overlay.update()

    def _delete_all_markers(self):
        self.project.clear_all_markers()
        self.ruler.update()
        self.playhead_overlay.update()
