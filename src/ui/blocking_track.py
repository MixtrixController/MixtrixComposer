"""
Global 'STAGE BLOCKING' Timeline Track (Opsi C Hybrid):
- Displayed directly above Device Tracks when Advance 3D Mode is active.
- Custom vector 3D stage icon in header.
- 100% Timeline Editing Parity with material clips:
  * S: Split / Cut blocking at playhead / cursor
  * Q: Crop / Trim left side to playhead / cursor
  * W: Crop / Trim right side to playhead / cursor
  * Delete / Backspace: Delete selected blocking
  * Ctrl+C / Ctrl+V / Ctrl+D: Copy / Paste / Duplicate blocking
  * Ctrl+Z / Ctrl+Y: Undo / Redo
  * Visual Magnetic Snapping (cyan snap guide + [MAGNET] tag) to playhead,
    other blocking blocks, material clip edges, markers, and pink range handles.
"""

import uuid
from typing import Optional, Tuple, Dict, Any
from PySide6.QtWidgets import QWidget, QMenu, QInputDialog
from PySide6.QtGui import QPainter, QColor, QPen, QFont, QPolygonF, QMouseEvent, QContextMenuEvent, QKeyEvent
from PySide6.QtCore import Qt, Signal, QRectF, QPointF

from ..core.blocking import BlockingFormationClip, StageBlockingEngine, FORMATION_PRESETS


class StageBlockingTrackWidget(QWidget):
    formation_selected = Signal(object)   # BlockingFormationClip or None
    blocking_modified = Signal()

    def __init__(self, project, ruler, parent=None):
        super().__init__(parent)
        self.project = project
        self.ruler = ruler
        self.magnet_enabled: bool = True
        self.setFixedHeight(24)
        self.setMouseTracking(True)
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)

        self.selected_formation: Optional[BlockingFormationClip] = None
        self.selected_formations: list = []
        self._is_rubberbanding: bool = False
        self._drag_clip: Optional[BlockingFormationClip] = None
        self._drag_mode: Optional[str] = None  # "move", "left", "right"
        self._drag_offset_x: float = 0.0
        self._pre_drag_state = None
        self._snap_guide_time: Optional[float] = None

        self._font_hdr = QFont("Inter", 8, QFont.Weight.Bold)
        self._font_sub = QFont("Inter", 7)
        self._font_clip = QFont("Inter", 8, QFont.Weight.Bold)

    def set_selected_formation(self, clip: Optional[BlockingFormationClip]):
        self.selected_formation = clip
        self.selected_formations = [clip] if clip is not None else []
        self.update()

    def set_selected_formations(self, clips: list):
        self.selected_formations = list(clips)
        self.selected_formation = clips[-1] if clips else None
        self.update()

    def _get_formations(self):
        if not hasattr(self.project, "blocking_formations"):
            self.project.blocking_formations = []
        return self.project.blocking_formations

    def _get_timeline_view(self):
        p = self.parent()
        while p is not None:
            if hasattr(p, "magnet_enabled") and hasattr(p, "selected_clips"):
                return p
            p = p.parent()
        return None

    def _is_magnet_enabled(self) -> bool:
        tv = self._get_timeline_view()
        if tv is not None:
            return bool(getattr(tv, "magnet_enabled", self.magnet_enabled))
        return bool(self.magnet_enabled)

    def _get_snap_target_with_flag(self, raw_time: float, snap_px: float = 14.0, exclude_clip=None) -> Tuple[float, bool]:
        """Magnetically snaps blocking blocks to other blocks, material clips, markers, playhead & pink range."""
        if not self._is_magnet_enabled():
            return max(0.0, raw_time), False
        pps = max(1.0, float(self.ruler.pixels_per_second))
        snap_sec = snap_px / pps
        best_t = raw_time
        best_dist = snap_sec
        snapped = False

        # 1. Playhead, Pink Range & Origin
        for cand in (0.0, self.project.playhead_time, self.project.start_range, self.project.end_range):
            d = abs(raw_time - cand)
            if d < best_dist:
                best_dist = d
                best_t = cand
                snapped = True

        # 2. Other blocking clips
        for f in self._get_formations():
            if f is exclude_clip:
                continue
            for edge_t in (f.start_time, f.end_time):
                d = abs(raw_time - edge_t)
                if d < best_dist:
                    best_dist = d
                    best_t = edge_t
                    snapped = True

        # 3. Ruler Markers
        for m in getattr(self.project, "markers", []):
            d = abs(raw_time - m.time_sec)
            if d < best_dist:
                best_dist = d
                best_t = m.time_sec
                snapped = True

        # 4. Material clip edges across all tracks
        for tr in getattr(self.project, "tracks", []):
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

    def _get_snap_target(self, raw_time: float, snap_px: float = 14.0, exclude_clip=None) -> float:
        t, _ = self._get_snap_target_with_flag(raw_time, snap_px=snap_px, exclude_clip=exclude_clip)
        return t

    def _hit_test(self, x: float):
        for f in reversed(self._get_formations()):
            cx = self.ruler.time_to_x(f.start_time)
            cw = max(14.0, f.duration * self.ruler.pixels_per_second)
            if cx <= x <= cx + cw:
                if abs(x - cx) <= 8:
                    return f, "left"
                if abs(x - (cx + cw)) <= 8:
                    return f, "right"
                return f, "move"
        return None, None

    def _find_target_formation_at(self, target_t: float) -> Optional[BlockingFormationClip]:
        """Finds blocking clip spanning target_t (preferring selected_formation if it covers target_t)."""
        if (
            self.selected_formation is not None
            and self.selected_formation in self._get_formations()
            and self.selected_formation.start_time + 0.02 < target_t < self.selected_formation.end_time - 0.02
        ):
            return self.selected_formation
        for f in self._get_formations():
            if f.start_time + 0.02 < target_t < f.end_time - 0.02:
                return f
        return None

    # =========================================================================
    # TIMELINE-PARITY EDITING ACTIONS (S, Q, W, Del, Ctrl+C, Ctrl+V, Ctrl+D)
    # =========================================================================

    def slice_at_time(self, target_t: float) -> bool:
        """Splits the blocking block at target_t into two blocks (Shortcut: S)."""
        clip = self._find_target_formation_at(target_t)
        if clip is None:
            return False
        self.project.push_undo_state()
        orig_end = clip.end_time
        split_t = round(float(target_t), 3)
        left_dur = max(0.25, round(split_t - clip.start_time, 3))
        right_dur = max(0.25, round(orig_end - split_t, 3))
        clip.duration = left_dur

        right_data = clip.to_dict()
        right_data["id"] = str(uuid.uuid4())[:8]
        right_data["start_time"] = split_t
        right_data["duration"] = right_dur
        right_data["transition_dur"] = min(clip.transition_dur, right_dur * 0.8)
        right_clip = BlockingFormationClip.from_dict(right_data)

        forms = self._get_formations()
        forms.append(right_clip)
        forms.sort(key=lambda f: f.start_time)
        self.selected_formation = right_clip
        self.formation_selected.emit(right_clip)
        self.blocking_modified.emit()
        self.update()
        return True

    def crop_right_at_time(self, target_t: float) -> bool:
        """Trims the right side of the blocking block at target_t (Shortcut: W)."""
        clip = self._find_target_formation_at(target_t)
        if clip is None:
            return False
        self.project.push_undo_state()
        clip.duration = max(0.25, round(float(target_t) - clip.start_time, 3))
        self.selected_formation = clip
        self.formation_selected.emit(clip)
        self.blocking_modified.emit()
        self.update()
        return True

    def crop_left_at_time(self, target_t: float) -> bool:
        """Trims the left side of the blocking block at target_t (Shortcut: Q)."""
        clip = self._find_target_formation_at(target_t)
        if clip is None:
            return False
        self.project.push_undo_state()
        orig_end = clip.end_time
        new_start = round(float(target_t), 3)
        clip.start_time = new_start
        clip.duration = max(0.25, round(orig_end - new_start, 3))
        self.selected_formation = clip
        self.formation_selected.emit(clip)
        self.blocking_modified.emit()
        self.update()
        return True

    def copy_selected_formation(self) -> Optional[Dict[str, Any]]:
        if self.selected_formation is None:
            return None
        return self.selected_formation.to_dict()

    def paste_formation_dict(self, data: Dict[str, Any], target_time: float) -> Optional[BlockingFormationClip]:
        if not data:
            return None
        self.project.push_undo_state()
        snapped_t = round(self._get_snap_target(max(0.0, float(target_time)), snap_px=14.0), 3)
        d = dict(data)
        d["id"] = str(uuid.uuid4())[:8]
        d["start_time"] = snapped_t
        new_f = BlockingFormationClip.from_dict(d)
        forms = self._get_formations()
        forms.append(new_f)
        forms.sort(key=lambda f: f.start_time)
        self.selected_formation = new_f
        self.formation_selected.emit(new_f)
        self.blocking_modified.emit()
        self.update()
        return new_f

    def duplicate_selected_formation(self) -> Optional[BlockingFormationClip]:
        if self.selected_formation is None:
            return None
        return self.paste_formation_dict(self.selected_formation.to_dict(), self.selected_formation.end_time)

    def delete_selected_formation(self, push_undo: bool = True) -> bool:
        targets = list(self.selected_formations) if self.selected_formations else (
            [self.selected_formation] if self.selected_formation is not None else []
        )
        if not targets:
            return False
        forms = self._get_formations()
        removed = False
        if push_undo:
            self.project.push_undo_state()
        for t in targets:
            if t in forms:
                forms.remove(t)
                removed = True
        if removed:
            self.selected_formation = None
            self.selected_formations = []
            self.formation_selected.emit(None)
            self.blocking_modified.emit()
            self.update()
            return True
        return False

    def _draw_stage_vector_icon(self, p: QPainter, x: float, y: float, sz: float):
        """Draws a crisp neon 3D stage perspective trapezoid + formation nodes icon."""
        trap = QPolygonF([
            QPointF(x + sz * 0.18, y + sz * 0.36),
            QPointF(x + sz * 0.82, y + sz * 0.36),
            QPointF(x + sz * 0.98, y + sz * 0.86),
            QPointF(x + sz * 0.02, y + sz * 0.86),
        ])
        p.setBrush(QColor(0, 229, 255, 35))
        p.setPen(QPen(QColor(0, 229, 255), 1.2))
        p.drawPolygon(trap)

        p.setPen(QPen(QColor(224, 64, 251), 1.6))
        p.drawLine(QPointF(x + sz * 0.05, y + sz * 0.86), QPointF(x + sz * 0.95, y + sz * 0.86))

        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QColor(255, 215, 64))
        for nx, ny in [(0.28, 0.44), (0.50, 0.24), (0.72, 0.44)]:
            p.drawEllipse(QPointF(x + sz * nx, y + sz * ny), 2.1, 2.1)

    def paintEvent(self, event):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        w, h = self.width(), self.height()
        hw = self.ruler.header_width

        # Background
        p.fillRect(0, 0, w, h, QColor(12, 14, 26))
        p.setPen(QColor(48, 36, 78))
        p.drawLine(0, h - 1, w, h - 1)

        # Left Header Card (Slim 24px bar matching pink marking strip)
        p.fillRect(0, 0, hw, h, QColor(14, 16, 30))
        p.setPen(QPen(QColor(124, 77, 255, 160), 1.0))
        p.setBrush(QColor(20, 18, 40))
        p.drawRoundedRect(QRectF(6, 2, hw - 12, h - 4), 4, 4)
        p.fillRect(QRectF(7, 4, 3, h - 8), QColor(0, 229, 255))

        self._draw_stage_vector_icon(p, 14.0, 4.0, 15.0)

        p.setFont(self._font_hdr)
        p.setPen(QColor(235, 245, 255))
        p.drawText(QRectF(34, 0, hw - 42, h), Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter, "STAGE BLOCKING")

        # Right Lane Area (Clipped)
        p.save()
        p.setClipRect(QRectF(float(hw), 0.0, max(0.0, float(w - hw)), float(h)))

        formations = sorted(self._get_formations(), key=lambda f: f.start_time)
        if not formations:
            p.setPen(QColor(115, 128, 162))
            p.setFont(self._font_sub)
            p.drawText(
                QRectF(hw + 14, 0, max(100, w - hw - 28), h),
                Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter,
                "Double-klik di sini atau pilih preset di '+ Tambah Blocking' • S: Split • Q/W: Cut • Del: Hapus"
            )
        else:
            for idx in range(1, len(formations)):
                prev_f = formations[idx - 1]
                curr_f = formations[idx]
                x0 = self.ruler.time_to_x(prev_f.end_time)
                x1 = self.ruler.time_to_x(curr_f.start_time)
                if x1 > x0 + 2:
                    p.setPen(QPen(QColor(255, 208, 32, 220), 1.8, Qt.PenStyle.DashLine))
                    p.drawLine(QPointF(x0, h / 2.0), QPointF(x1, h / 2.0))

            for f in formations:
                cx = self.ruler.time_to_x(f.start_time)
                cw = max(14.0, f.duration * self.ruler.pixels_per_second)
                if cx + cw < hw or cx > w:
                    continue
                is_sel = (f is self.selected_formation) or (f in self.selected_formations)
                # Viewport-clamp wide boxes so 1600 px/sec per-frame zoom never overflows Qt ±32767 rasterizer!
                vis_x0 = max(float(cx), float(hw) - 18.0)
                vis_x1 = min(float(cx + cw), float(w) + 18.0)
                vis_w = max(4.0, vis_x1 - vis_x0)
                rect = QRectF(vis_x0, 2, vis_w, h - 4)
                fill_c = QColor(72, 42, 128, 225) if is_sel else QColor(36, 26, 68, 210)
                border_c = QColor(0, 229, 255) if is_sel else QColor(148, 102, 255, 190)
                p.setBrush(fill_c)
                p.setPen(QPen(border_c, 1.8 if is_sel else 1.0))
                p.drawRoundedRect(rect, 4, 4)

                lbl_anchor_x = max(float(cx), float(hw) + 2.0)
                dx = lbl_anchor_x + 7
                dy = h / 2.0
                if dx + 6 < vis_x1:
                    dia = QPolygonF([
                        QPointF(dx, dy - 3.5),
                        QPointF(dx + 3.5, dy),
                        QPointF(dx, dy + 3.5),
                        QPointF(dx - 3.5, dy),
                    ])
                    p.setBrush(QColor(255, 215, 64))
                    p.setPen(Qt.PenStyle.NoPen)
                    p.drawPolygon(dia)

                avail_vis_w = vis_x1 - lbl_anchor_x
                if avail_vis_w > 24:
                    # Show keyframe Tilt tag ([UP] / [FRT]) on the right side of the blocking block!
                    fac_vals = [str(v.get("facing", "front")).lower() for v in f.positions.values()] if f.positions else ["front"]
                    is_up_blk = (fac_vals.count("up") > len(fac_vals) / 2.0)
                    tilt_tag = "UP" if is_up_blk else "FRT"
                    tag_r_x = min(float(cx + cw), float(w)) - 31.0
                    tag_w = 28.0 if avail_vis_w > 76 else 0.0

                    p.setFont(self._font_sub)
                    p.setPen(QColor(255, 255, 255))
                    p.drawText(
                        QRectF(lbl_anchor_x + 14, 1, max(8.0, avail_vis_w - 18 - tag_w), h - 2),
                        Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter,
                        f.name
                    )
                    if tag_w > 0:
                        tr_r = QRectF(tag_r_x, 4, tag_w, h - 8)
                        p.setBrush(QColor(0, 229, 255, 55) if not is_up_blk else QColor(255, 215, 64, 55))
                        p.setPen(QPen(QColor(0, 229, 255, 190) if not is_up_blk else QColor(255, 215, 64, 190), 0.9))
                        p.drawRoundedRect(tr_r, 3, 3)
                        p.setPen(QColor(220, 248, 255) if not is_up_blk else QColor(255, 235, 140))
                        p.drawText(tr_r, Qt.AlignmentFlag.AlignCenter, tilt_tag)

        # Visual Magnet Snap Guideline when magnetically snapped during drag/resize
        if self._snap_guide_time is not None:
            sx = self.ruler.time_to_x(self._snap_guide_time)
            if hw <= sx <= w:
                p.setPen(QPen(QColor(0, 229, 255, 235), 2.0, Qt.PenStyle.DashLine))
                p.drawLine(QPointF(sx, 0), QPointF(sx, h))
                p.setFont(self._font_sub)
                p.setPen(QColor(255, 215, 64))
                p.drawText(int(sx) + 4, 12, "MAGNET")

        p.restore()

    def mousePressEvent(self, event: QMouseEvent):
        if event.button() == Qt.MouseButton.LeftButton:
            self.setFocus()
            x = event.position().x()
            if x < self.ruler.header_width:
                return
            clip, mode = self._hit_test(x)
            is_ctrl = bool(event.modifiers() & Qt.KeyboardModifier.ControlModifier)
            is_shift = bool(event.modifiers() & Qt.KeyboardModifier.ShiftModifier)
            is_ctrl_shift = is_ctrl or is_shift
            tv = self._get_timeline_view()
            if clip is not None:
                if is_ctrl and not is_shift:
                    # Defer Ctrl+Click toggle until release so Ctrl+Hold+Drag copies selected keyframe(s) cleanly!
                    self._ctrl_click_clip = clip
                    self._ctrl_was_selected = (clip in self.selected_formations)
                    self._ctrl_press_pos = event.position()
                    self._ctrl_drag_cloned = False
                    if not self._ctrl_was_selected:
                        self.selected_formations.append(clip)
                    self.selected_formation = clip
                elif is_shift:
                    if clip in self.selected_formations:
                        self.selected_formations.remove(clip)
                    else:
                        self.selected_formations.append(clip)
                    self.selected_formation = self.selected_formations[-1] if self.selected_formations else None
                    self._ctrl_click_clip = None
                    self._ctrl_drag_cloned = False
                else:
                    self._ctrl_click_clip = None
                    self._ctrl_drag_cloned = False
                    if clip not in self.selected_formations:
                        self.selected_formations = [clip]
                    self.selected_formation = clip
                # Clear regular material clip / marker / audio selection when a blocking clip is selected
                # so Del / Ctrl+D / Ctrl+C / S / Q / W unambiguously operate on this blocking clip!
                if tv is not None:
                    if getattr(tv, "selected_clips", None):
                        tv.selected_clips.clear()
                        if hasattr(tv, "update_all_lanes"):
                            tv.update_all_lanes()
                    if getattr(self.ruler, "selected_marker_id", None) is not None:
                        self.ruler.selected_marker_id = None
                        self.ruler.update()
                    at = getattr(tv, "audio_track", None)
                    if at is not None and getattr(at, "is_selected", False):
                        at.is_selected = False
                        at.update()
                    mct = getattr(tv, "master_canvas_track", None)
                    if mct is not None and (getattr(mct, "selected_gid", None) or getattr(mct, "selected_kf_id", None)):
                        mct.selected_gid = None
                        mct.selected_kf_id = None
                        mct.update()
                self.formation_selected.emit(self.selected_formation)
                self._pre_drag_state = self.project.to_dict()
                self._drag_clip = clip
                self._drag_mode = mode
                self._drag_offset_x = x - self.ruler.time_to_x(clip.start_time)
                self._drag_start_time = clip.start_time
                self._initial_form_starts = {f: f.start_time for f in self.selected_formations}
            else:
                # Start rubberband marquee selection strictly scoped to STAGE BLOCKING track!
                if tv is not None and hasattr(tv, "start_rubberband"):
                    self._is_rubberbanding = True
                    tv.start_rubberband(event.globalPosition().toPoint(), clear_selection=(not is_ctrl_shift), target="blocking")
                else:
                    self.set_selected_formation(None)
                    self.formation_selected.emit(None)
            self.update()
        super().mousePressEvent(event)

    def mouseMoveEvent(self, event: QMouseEvent):
        if self._is_rubberbanding:
            tv = self._get_timeline_view()
            if tv is not None and hasattr(tv, "update_rubberband"):
                tv.update_rubberband(event.globalPosition().toPoint())
            return
        x = event.position().x()
        if self._drag_clip is None:
            if x >= self.ruler.header_width:
                _, mode = self._hit_test(x)
                if mode in ("left", "right"):
                    self.setCursor(Qt.CursorShape.SizeHorCursor)
                elif mode == "move":
                    self.setCursor(Qt.CursorShape.OpenHandCursor)
                else:
                    self.setCursor(Qt.CursorShape.ArrowCursor)
            else:
                self.setCursor(Qt.CursorShape.ArrowCursor)
            return

        clip = self._drag_clip
        self._snap_guide_time = None
        tv = self._get_timeline_view()
        if tv is not None and hasattr(tv, "autoscroll_at_global_pos"):
            tv.autoscroll_at_global_pos(event.globalPosition().toPoint())
        if self._drag_mode == "move":
            # Ctrl + Hold & Drag >= 6px => Duplicate selected blocking keyframe(s) in-place!
            if getattr(self, "_ctrl_click_clip", None) is not None and not getattr(self, "_ctrl_drag_cloned", False):
                p0 = getattr(self, "_ctrl_press_pos", None)
                dist_px = ((x - p0.x()) ** 2 + (event.position().y() - p0.y()) ** 2) ** 0.5 if p0 is not None else 0.0
                if dist_px < 6.0:
                    return
                src_forms = list(self.selected_formations) if self.selected_formations else [clip]
                if clip not in src_forms:
                    src_forms.append(clip)
                forms = self._get_formations()
                cloned_list = []
                new_drag = clip
                for sf in src_forms:
                    d = sf.to_dict()
                    d["id"] = str(uuid.uuid4())[:8]
                    cf = BlockingFormationClip.from_dict(d)
                    forms.append(cf)
                    cloned_list.append(cf)
                    if sf is clip:
                        new_drag = cf
                forms.sort(key=lambda f: f.start_time)
                self.selected_formations = cloned_list
                self.selected_formation = new_drag
                self._drag_clip = new_drag
                clip = new_drag
                self._drag_start_time = new_drag.start_time
                self._initial_form_starts = {f: f.start_time for f in cloned_list}
                self._ctrl_drag_cloned = True

            self.setCursor(Qt.CursorShape.DragCopyCursor if getattr(self, "_ctrl_drag_cloned", False) else Qt.CursorShape.ClosedHandCursor)
            raw_s = max(0.0, self.ruler.x_to_time(x - self._drag_offset_x))
            snapped_s, did_snap_s = self._get_snap_target_with_flag(raw_s, snap_px=14.0, exclude_clip=clip)
            if did_snap_s:
                self._snap_guide_time = snapped_s
            else:
                raw_e = raw_s + clip.duration
                snapped_e, did_snap_e = self._get_snap_target_with_flag(raw_e, snap_px=14.0, exclude_clip=clip)
                if did_snap_e:
                    snapped_s = max(0.0, snapped_e - clip.duration)
                    self._snap_guide_time = snapped_e
            init_starts = getattr(self, "_initial_form_starts", {clip: clip.start_time})
            delta_t = max(0.0, round(snapped_s, 3)) - getattr(self, "_drag_start_time", clip.start_time)
            min_dt = -min(init_starts.values()) if init_starts else 0.0
            actual_dt = max(min_dt, delta_t)
            for f_obj, init_t in init_starts.items():
                f_obj.start_time = max(0.0, round(init_t + actual_dt, 3))
        elif self._drag_mode == "left":
            raw_s = max(0.0, self.ruler.x_to_time(x))
            new_s, did_snap = self._get_snap_target_with_flag(raw_s, snap_px=14.0, exclude_clip=clip)
            if did_snap:
                self._snap_guide_time = new_s
            end_t = clip.end_time
            if end_t - new_s >= 0.25:
                clip.start_time = round(new_s, 3)
                clip.duration = round(end_t - new_s, 3)
        elif self._drag_mode == "right":
            raw_e = self.ruler.x_to_time(x)
            snapped_e, did_snap = self._get_snap_target_with_flag(raw_e, snap_px=14.0, exclude_clip=clip)
            new_e = max(clip.start_time + 0.25, snapped_e)
            if did_snap:
                self._snap_guide_time = new_e
            clip.duration = round(new_e - clip.start_time, 3)

        self.blocking_modified.emit()
        self.update()

    def mouseReleaseEvent(self, event: QMouseEvent):
        if self._is_rubberbanding:
            self._is_rubberbanding = False
            tv = self._get_timeline_view()
            if tv is not None and hasattr(tv, "finish_rubberband"):
                tv.finish_rubberband()
            self.setCursor(Qt.CursorShape.ArrowCursor)
            return
        if self._drag_clip is not None:
            # Pure Ctrl + Click (no drag moved >= 6px) -> toggle keyframe multi-selection cleanly!
            ctrl_f = getattr(self, "_ctrl_click_clip", None)
            if ctrl_f is not None and not getattr(self, "_ctrl_drag_cloned", False):
                if getattr(self, "_ctrl_was_selected", False) and ctrl_f in self.selected_formations:
                    self.selected_formations.remove(ctrl_f)
                self.selected_formation = self.selected_formations[-1] if self.selected_formations else None
                self._ctrl_click_clip = None
                self._ctrl_drag_cloned = False
                self._pre_drag_state = None
                self._drag_clip = None
                self._drag_mode = None
                self._initial_form_starts = {}
                self.formation_selected.emit(self.selected_formation)
                self.update()
                self.setCursor(Qt.CursorShape.ArrowCursor)
                return
            self._ctrl_click_clip = None
            self._ctrl_drag_cloned = False
            self._initial_form_starts = {}
            self._get_formations().sort(key=lambda f: f.start_time)
            if self._pre_drag_state is not None:
                if self._pre_drag_state != self.project.to_dict():
                    self.project.push_undo_state(self._pre_drag_state)
                self._pre_drag_state = None
            self._drag_clip = None
            self._drag_mode = None
            self._snap_guide_time = None
            self.blocking_modified.emit()
            self.update()
        self.setCursor(Qt.CursorShape.ArrowCursor)

    def keyPressEvent(self, event: QKeyEvent):
        mods = event.modifiers()
        is_ctrl = bool(mods & Qt.KeyboardModifier.ControlModifier)
        k = event.key()
        tv = self._get_timeline_view()
        target_t = tv.get_action_time() if (tv is not None and hasattr(tv, "get_action_time")) else self.project.playhead_time

        if not is_ctrl:
            if k in (Qt.Key.Key_Delete, Qt.Key.Key_Backspace):
                if self.delete_selected_formation():
                    event.accept()
                    return
            elif k == Qt.Key.Key_S:
                if self.slice_at_time(target_t):
                    event.accept()
                    return
            elif k == Qt.Key.Key_W:
                if self.crop_right_at_time(target_t):
                    event.accept()
                    return
            elif k == Qt.Key.Key_Q:
                if self.crop_left_at_time(target_t):
                    event.accept()
                    return
        else:
            win = self.window()
            if k == Qt.Key.Key_D:
                if self.duplicate_selected_formation():
                    event.accept()
                    return
            elif k == Qt.Key.Key_C:
                if hasattr(win, "copy_selection"):
                    win.copy_selection()
                event.accept()
                return
            elif k == Qt.Key.Key_V:
                if hasattr(win, "paste_selection"):
                    win.paste_selection()
                event.accept()
                return
            elif k == Qt.Key.Key_Z:
                if mods & Qt.KeyboardModifier.ShiftModifier:
                    if hasattr(win, "redo"):
                        win.redo()
                else:
                    if hasattr(win, "undo"):
                        win.undo()
                event.accept()
                return
            elif k == Qt.Key.Key_Y:
                if hasattr(win, "redo"):
                    win.redo()
                event.accept()
                return
        super().keyPressEvent(event)

    def mouseDoubleClickEvent(self, event: QMouseEvent):
        if event.button() == Qt.MouseButton.LeftButton:
            x = event.position().x()
            if x >= self.ruler.header_width:
                clip, _ = self._hit_test(x)
                if clip is None:
                    raw_t = max(0.0, self.ruler.x_to_time(x))
                    t = round(self._get_snap_target(raw_t, snap_px=14.0), 2)
                    self.add_custom_formation_from_last(t)
                    return
        super().mouseDoubleClickEvent(event)

    @staticmethod
    def _calc_compact_new_duration(formations: list, t_place: float, default_dur: float = 2.0) -> Tuple[float, float]:
        """Returns compact (duration, transition_dur) for a newly inserted Stage Blocking, clamped cleanly before the next block."""
        next_f = next((f for f in sorted(formations, key=lambda f: f.start_time) if f.start_time > t_place + 0.05), None)
        if next_f is not None:
            dur = min(default_dur, max(0.5, round(next_f.start_time - t_place - 0.05, 2)))
        else:
            dur = default_dur
        trans = min(0.8, max(0.2, round(dur * 0.4, 2)))
        return dur, trans

    def add_custom_formation_from_last(self, start_time: float, push_undo: bool = True) -> BlockingFormationClip:
        """Creates a new 'Custom Blocking #N' copying positions & facing from the last blocking formation."""
        if push_undo:
            self.project.push_undo_state()
        tids = [t.id for t in self.project.tracks]
        formations = self._get_formations()
        t_place = max(0.0, round(float(start_time), 2))

        # Prefer the last blocking before t_place; fallback to the last blocking overall
        ordered = sorted(formations, key=lambda f: f.start_time)
        prev_candidates = [f for f in ordered if f.start_time <= t_place]
        src_form = prev_candidates[-1] if prev_candidates else (ordered[-1] if ordered else None)

        if src_form is not None:
            defaults = StageBlockingEngine.generate_formation_positions(tids, "line", facing="front")
            positions = {}
            for tid in tids:
                d = defaults[tid]
                p = src_form.get_pos(tid, (d["x"], d["y"], d["z"]))
                positions[tid] = dict(p)
        else:
            positions = StageBlockingEngine.generate_formation_positions(tids, "line", facing="front")

        custom_count = sum(1 for f in formations if f.name.startswith("Custom Blocking")) + 1
        inherited_links = dict(getattr(src_form, "links", {}) or {}) if src_form is not None else {}
        dur_new, trans_new = self._calc_compact_new_duration(ordered, t_place, default_dur=2.0)
        new_f = BlockingFormationClip(
            name=f"Custom Blocking #{custom_count}",
            start_time=t_place,
            duration=dur_new,
            transition_dur=trans_new,
            preset="custom",
            positions=positions,
            links=inherited_links,
        )
        formations.append(new_f)
        formations.sort(key=lambda f: f.start_time)
        self.selected_formation = new_f
        self.formation_selected.emit(new_f)
        self.blocking_modified.emit()
        self.update()
        return new_f

    def contextMenuEvent(self, event: QContextMenuEvent):
        x = event.pos().x()
        if x < self.ruler.header_width:
            return
        clip, _ = self._hit_test(x)
        menu = QMenu(self)
        if clip is not None:
            self.selected_formation = clip
            self.formation_selected.emit(clip)
            self.update()
            act_ren = menu.addAction("Ubah Nama Formasi...")
            sub_preset = menu.addMenu("Ganti Preset Formasi Ini")
            preset_acts = {}
            for key, lbl in FORMATION_PRESETS:
                preset_acts[sub_preset.addAction(lbl)] = key
            menu.addSeparator()
            act_split = menu.addAction("Potong / Split di Playhead (S)")
            act_trim_l = menu.addAction("Potong Bagian Kiri ke Playhead (Q)")
            act_trim_r = menu.addAction("Potong Bagian Kanan ke Playhead (W)")
            act_dup = menu.addAction("Duplikat Blocking Ini (Ctrl+D)")
            menu.addSeparator()
            act_del = menu.addAction("Hapus Blocking Ini (Del)")
            chosen = menu.exec(event.globalPos())
            if chosen == act_ren:
                name, ok = QInputDialog.getText(self, "Nama Formasi", "Masukkan nama formasi:", text=clip.name)
                if ok and name.strip():
                    self.project.push_undo_state()
                    clip.name = name.strip()
                    self.blocking_modified.emit()
                    self.update()
            elif chosen in preset_acts:
                key = preset_acts[chosen]
                self.project.push_undo_state()
                tids = [t.id for t in self.project.tracks]
                old_pos = {tid: dict(clip.get_pos(tid)) for tid in tids}
                clip.preset = key
                clip.positions = self._generate_positions_respecting_links(
                    tids, key, getattr(clip, "links", {}) or {}, old_pos, facing="front"
                )
                self.blocking_modified.emit()
                self.update()
            elif chosen == act_split:
                self.slice_at_time(self.project.playhead_time)
            elif chosen == act_trim_l:
                self.crop_left_at_time(self.project.playhead_time)
            elif chosen == act_trim_r:
                self.crop_right_at_time(self.project.playhead_time)
            elif chosen == act_dup:
                self.duplicate_selected_formation()
            elif chosen == act_del:
                self.delete_selected_formation()
        else:
            t = round(self._get_snap_target(max(0.0, self.ruler.x_to_time(x)), snap_px=14.0), 2)
            for key, lbl in FORMATION_PRESETS:
                act = menu.addAction(f"+ Tambah {lbl} di {t:.1f}s")
                act.setData(key)
            chosen = menu.exec(event.globalPos())
            if chosen and chosen.data():
                self.add_formation_at(t, preset=chosen.data())

    @staticmethod
    def _generate_positions_respecting_links(
        tids: list,
        preset: str,
        links: dict,
        ref_positions: Optional[dict] = None,
        facing: str = "front",
        default_z: float = 1.8,
    ) -> dict:
        """Generates preset positions for independent/parent devices while keeping linked children locked to their parent's relative offset!"""
        valid_links = {c: p for c, p in (links or {}).items() if c in tids and p in tids and c != p}
        if not valid_links:
            return StageBlockingEngine.generate_formation_positions(tids, preset, default_z=default_z, facing=facing)

        # Generate formation cleanly for unlinked/parent devices only
        root_tids = [t for t in tids if t not in valid_links]
        if not root_tids:
            return StageBlockingEngine.generate_formation_positions(tids, preset, default_z=default_z, facing=facing)

        positions = StageBlockingEngine.generate_formation_positions(root_tids, preset, default_z=default_z, facing=facing)

        # Resolve each linked child's new position from its parent's new position + preserved relative (dx, dy, dz) offset!
        def _resolve_child(cid: str, visited: set):
            if cid in positions:
                return positions[cid]
            pid = valid_links.get(cid)
            if not pid or cid in visited:
                return {"x": 0.0, "y": 0.0, "z": 1.8, "delay": 0.0, "facing": facing}
            visited.add(cid)
            p_new = _resolve_child(pid, visited) if pid not in positions else positions[pid]
            if ref_positions and cid in ref_positions and pid in ref_positions:
                dx = float(ref_positions[cid].get("x", 0.0)) - float(ref_positions[pid].get("x", 0.0))
                dy = float(ref_positions[cid].get("y", 0.0)) - float(ref_positions[pid].get("y", 0.0))
                dz = float(ref_positions[cid].get("z", 1.8)) - float(ref_positions[pid].get("z", 1.8))
                cfac = str(ref_positions[cid].get("facing", p_new.get("facing", facing)))
                cdelay = float(ref_positions[cid].get("delay", p_new.get("delay", 0.0)))
            else:
                dx, dy, dz = 0.0, 0.0, 0.0
                cfac = str(p_new.get("facing", facing))
                cdelay = float(p_new.get("delay", 0.0))
            positions[cid] = {
                "x": max(-6.0, min(6.0, round(float(p_new["x"]) + dx, 3))),
                "y": max(-4.0, min(4.0, round(float(p_new["y"]) + dy, 3))),
                "z": max(0.0, min(7.5, round(float(p_new["z"]) + dz, 3))),
                "delay": cdelay,
                "facing": cfac,
            }
            return positions[cid]

        for cid in valid_links:
            _resolve_child(cid, set())
        return positions

    def add_formation_at(
        self,
        start_time: float,
        preset: str = "line",
        facing: str = "front",
        target_device_type=None,
    ) -> BlockingFormationClip:
        from ..core.blocking import CustomBlockingPresetManager
        from ..core.device_config import DeviceType, is_umbrella_device
        self.project.push_undo_state()
        all_tracks = list(getattr(self.project, "tracks", None) or [])
        all_tids = [t.id for t in all_tracks]
        if target_device_type is not None:
            edit_tids = [
                t.id for t in all_tracks
                if (is_umbrella_device(t.device_type) if is_umbrella_device(target_device_type) else t.device_type == target_device_type)
            ]
            if not edit_tids:
                edit_tids = list(all_tids)
        else:
            edit_tids = list(all_tids)
        def_z = 0.90 if target_device_type == DeviceType.COSTUME else 1.8
        formations = self._get_formations()
        preset_lbl = CustomBlockingPresetManager.get_preset_label(preset)
        t_place = max(0.0, round(float(start_time), 2))

        # If an existing blocking already covers the blue playhead -> REPLACE it in-place (preserving non-target device groups!)
        existing = next((f for f in formations if f.start_time - 0.02 <= t_place < f.end_time - 0.02), None)
        if existing is not None:
            active_links = dict(getattr(existing, "links", {}) or {})
            ref_pos = {tid: dict(existing.get_pos(tid)) for tid in all_tids}
            new_sub = self._generate_positions_respecting_links(
                edit_tids, preset, active_links, ref_pos, facing=facing, default_z=def_z
            )
            merged_pos = dict(ref_pos)
            merged_pos.update(new_sub)
            existing.preset = preset
            if target_device_type is None:
                existing.name = preset_lbl
            else:
                grp_tag = "Kostum" if target_device_type == DeviceType.COSTUME else "Payung"
                existing.name = f"{grp_tag}: {preset_lbl}"
            existing.positions = merged_pos
            self.selected_formation = existing
            self.formation_selected.emit(existing)
            self.blocking_modified.emit()
            self.update()
            return existing

        # Otherwise playhead is in empty space -> insert new blocking right at t_place inheriting previous links!
        name = f"{preset_lbl} #{len(formations) + 1}"
        ordered = sorted(formations, key=lambda f: f.start_time)
        prev_candidates = [f for f in ordered if f.start_time <= t_place]
        src_form = prev_candidates[-1] if prev_candidates else (ordered[-1] if ordered else None)
        inherited_links = dict(getattr(src_form, "links", {}) or {}) if src_form is not None else {}
        ref_pos = {tid: dict(src_form.get_pos(tid)) for tid in all_tids} if src_form is not None else {}

        new_sub = self._generate_positions_respecting_links(
            edit_tids, preset, inherited_links, ref_pos or None, facing=facing, default_z=def_z
        )
        positions = dict(ref_pos)
        positions.update(new_sub)
        if target_device_type is not None:
            grp_tag = "Kostum" if target_device_type == DeviceType.COSTUME else "Payung"
            name = f"{grp_tag}: {preset_lbl} #{len(formations) + 1}"
        dur_new, trans_new = self._calc_compact_new_duration(ordered, t_place, default_dur=2.0)
        new_f = BlockingFormationClip(
            name=name,
            start_time=t_place,
            duration=dur_new,
            transition_dur=trans_new,
            preset=preset,
            positions=positions,
            links=inherited_links,
        )
        formations.append(new_f)
        formations.sort(key=lambda f: f.start_time)
        self.selected_formation = new_f
        self.formation_selected.emit(new_f)
        self.blocking_modified.emit()
        self.update()
        return new_f
