"""
Toggleable Slim 26px Global Master FX Track for MixTrix Composer v3.4:
- Sits cleanly above device tracks (hidden by default so timeline stays spacious)
- Supports Global White Flash, Global Blackout, Global Fade Out, and Global Fade In
- Right-click anywhere to add/delete Master FX; drag horizontally to reposition
"""

from typing import Optional
from PySide6.QtWidgets import QWidget, QMenu, QInputDialog
from PySide6.QtCore import Qt, Signal, QRectF
from PySide6.QtGui import QPainter, QColor, QPen, QFont, QMouseEvent, QContextMenuEvent

from ..core.project import TrisukaProject, MasterFXClip


class MasterFXTrackWidget(QWidget):
    fx_modified = Signal()

    def __init__(self, project: TrisukaProject, ruler, parent=None):
        super().__init__(parent)
        self.project = project
        self.ruler = ruler
        self.setFixedHeight(26)
        self.setMouseTracking(True)
        self._dragging_fx: Optional[MasterFXClip] = None
        self._drag_offset_sec: float = 0.0
        self._selected_fx_id: Optional[str] = None

    def paintEvent(self, event):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        w = self.width()
        h = self.height()
        hw = self.ruler.header_width

        # Background
        p.fillRect(0, 0, w, h, QColor(14, 10, 26))
        p.setPen(QColor(46, 30, 74))
        p.drawLine(0, h - 1, w, h - 1)

        # Left Header Pill
        p.fillRect(0, 0, hw, h, QColor(20, 12, 36))
        p.setPen(QPen(QColor(192, 132, 252, 180), 1.0))
        p.drawLine(hw - 1, 0, hw - 1, h)
        p.setFont(QFont("Inter", 8, QFont.Weight.Bold))
        p.setPen(QColor(216, 180, 254))
        p.drawText(QRectF(8, 0, hw - 14, h), Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignLeft, "✦ MASTER FX (Klik Kanan)")

        # Clip area
        p.setClipRect(QRectF(float(hw), 0.0, max(0.0, float(w - hw)), float(h)))
        pps = max(1.0, float(self.ruler.pixels_per_second))
        colors = {
            "flash": (QColor(250, 204, 21, 180), QColor(254, 240, 138)),
            "blackout": (QColor(30, 41, 59, 230), QColor(148, 163, 184)),
            "fade_out": (QColor(168, 85, 247, 170), QColor(233, 213, 255)),
            "fade_in": (QColor(14, 165, 233, 170), QColor(186, 230, 253)),
        }
        p.setFont(QFont("Inter", 8, QFont.Weight.Bold))
        for fx in getattr(self.project, "master_fx_clips", []):
            x0 = self.ruler.time_to_x(fx.start_time)
            cw = max(14.0, fx.duration * pps)
            if x0 + cw < hw or x0 > w:
                continue
            r = QRectF(x0, 3, cw, h - 6)
            fill_c, border_c = colors.get(fx.fx_type, (QColor(124, 77, 255, 160), QColor(216, 180, 254)))
            p.setBrush(fill_c)
            is_sel = (fx.id == self._selected_fx_id)
            p.setPen(QPen(QColor(255, 255, 255) if is_sel else border_c, 1.8 if is_sel else 1.0))
            p.drawRoundedRect(r, 4, 4)
            if cw >= 32:
                p.setPen(QColor(255, 255, 255) if fx.fx_type != "flash" else QColor(15, 23, 42))
                p.drawText(r.adjusted(5, 0, -4, 0), Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignLeft, fx.label)

    def _hit_fx(self, x: float) -> Optional[MasterFXClip]:
        t = self.ruler.x_to_time(x)
        for fx in reversed(getattr(self.project, "master_fx_clips", [])):
            if fx.start_time <= t <= fx.end_time:
                return fx
        return None

    def mousePressEvent(self, event: QMouseEvent):
        if event.button() == Qt.MouseButton.LeftButton and event.position().x() > self.ruler.header_width:
            hit = self._hit_fx(event.position().x())
            if hit:
                self._selected_fx_id = hit.id
                self._dragging_fx = hit
                self._drag_offset_sec = self.ruler.x_to_time(event.position().x()) - hit.start_time
                self.update()
                return
            self._selected_fx_id = None
            self.update()
        super().mousePressEvent(event)

    def mouseMoveEvent(self, event: QMouseEvent):
        if self._dragging_fx is not None and (event.buttons() & Qt.MouseButton.LeftButton):
            new_t = max(0.0, round(self.ruler.x_to_time(event.position().x()) - self._drag_offset_sec, 3))
            self._dragging_fx.start_time = new_t
            self.update()
            self.fx_modified.emit()
            return
        super().mouseMoveEvent(event)

    def mouseReleaseEvent(self, event: QMouseEvent):
        if self._dragging_fx is not None:
            self._dragging_fx = None
            self.project.is_modified = True
            self.fx_modified.emit()
        super().mouseReleaseEvent(event)

    def contextMenuEvent(self, event: QContextMenuEvent):
        x = event.pos().x()
        if x <= self.ruler.header_width:
            return
        click_t = max(0.0, round(self.ruler.x_to_time(x), 2))
        hit = self._hit_fx(x)
        menu = QMenu(self)
        menu.setStyleSheet("""
            QMenu { background-color: #101624; color: #e6edf7; border: 1px solid #2b3c5e; border-radius: 6px; padding: 4px; }
            QMenu::item { padding: 6px 14px; border-radius: 4px; }
            QMenu::item:selected { background-color: #7c4dff; color: #ffffff; }
        """)
        if hit:
            act_dur = menu.addAction(f"Ubah Durasi '{hit.label}' ({hit.duration:.2f}s)...")
            act_del = menu.addAction(f"Hapus '{hit.label}'")
            chosen = menu.exec(event.globalPos())
            if chosen == act_del:
                self.project.push_undo_state()
                self.project.master_fx_clips = [f for f in self.project.master_fx_clips if f.id != hit.id]
                self.project.is_modified = True
                self.update()
                self.fx_modified.emit()
            elif chosen == act_dur:
                val, ok = QInputDialog.getDouble(self, "Durasi Master FX", "Durasi (detik):", hit.duration, 0.05, 60.0, 2)
                if ok:
                    self.project.push_undo_state()
                    hit.duration = float(val)
                    self.project.is_modified = True
                    self.update()
                    self.fx_modified.emit()
            return

        a_flash = menu.addAction("⚡ Tambah Global White Flash (0.30s)")
        a_black = menu.addAction("⬛ Tambah Global Blackout (1.00s)")
        a_fout = menu.addAction("↘ Tambah Global Fade Out (1.50s)")
        a_fin = menu.addAction("↗ Tambah Global Fade In (1.00s)")
        chosen = menu.exec(event.globalPos())
        fx_map = {
            a_flash: ("flash", 0.30),
            a_black: ("blackout", 1.00),
            a_fout: ("fade_out", 1.50),
            a_fin: ("fade_in", 1.00),
        }
        if chosen in fx_map:
            ftype, fdur = fx_map[chosen]
            self.project.push_undo_state()
            self.project.master_fx_clips.append(MasterFXClip(fx_type=ftype, start_time=click_t, duration=fdur))
            self.project.is_modified = True
            self.update()
            self.fx_modified.emit()
