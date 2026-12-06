"""
Vector Icons module for MixTrix Composer:
Draws crisp, anti-aliased vector icons using QPainter.
Replaces all OS/Android emoji characters with custom-drawn professional cyberpunk assets.
"""

from PySide6.QtWidgets import QPushButton, QWidget
from PySide6.QtGui import QPainter, QColor, QPen, QBrush, QPolygonF, QPainterPath, QLinearGradient
from PySide6.QtCore import Qt, QPointF, QRectF, QSize, Signal
import math

class VectorButton(QPushButton):
    """
    Push button with high-contrast, scalable vector icon drawn via QPainter.
    Supports hover, press, active states, and custom glow effects.
    """
    def __init__(self, icon_type: str, parent=None, size: int = 34, tooltip: str = ""):
        super().__init__(parent)
        self.icon_type = icon_type
        self.setFixedSize(size, size)
        if tooltip:
            self.setToolTip(tooltip)
        self.setCursor(Qt.CursorShape.PointingHandCursor)

        self._is_hovered = False
        self._is_pressed = False

    def enterEvent(self, event):
        self._is_hovered = True
        self.update()
        super().enterEvent(event)

    def leaveEvent(self, event):
        self._is_hovered = False
        self.update()
        super().leaveEvent(event)

    def mousePressEvent(self, event):
        if event.button() == Qt.MouseButton.LeftButton:
            self._is_pressed = True
            self.update()
        super().mousePressEvent(event)

    def mouseReleaseEvent(self, event):
        if event.button() == Qt.MouseButton.LeftButton:
            self._is_pressed = False
            self.update()
        super().mouseReleaseEvent(event)

    def paintEvent(self, event):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)

        w = self.width()
        h = self.height()
        rect = QRectF(0.5, 0.5, w - 1, h - 1)

        # 1. Background Card Styling with Role-based Theme Accents
        if self.icon_type == "play":
            base_bg = QColor(8, 32, 20)
            base_border = QColor(18, 70, 42)
            default_icon = QColor(0, 230, 118)
        elif self.icon_type == "pause":
            base_bg = QColor(8, 26, 38)
            base_border = QColor(16, 56, 80)
            default_icon = QColor(0, 229, 255)
        elif self.icon_type == "stop":
            base_bg = QColor(36, 12, 18)
            base_border = QColor(80, 24, 36)
            default_icon = QColor(255, 82, 82)
        elif self.icon_type == "close_x":
            base_bg = QColor(28, 14, 20)
            base_border = QColor(64, 24, 34)
            default_icon = QColor(255, 90, 110)
        else:
            base_bg = QColor(22, 28, 40)
            base_border = QColor(37, 46, 66)
            default_icon = QColor(200, 215, 235)

        is_checked = getattr(self, "isChecked", lambda: False)()
        if self._is_pressed or is_checked:
            bg_color = QColor(0, 229, 255, 60)
            border_color = QColor(0, 229, 255)
            icon_color = QColor(255, 255, 255) if self._is_pressed else QColor(0, 229, 255)
        elif self._is_hovered:
            bg_color = QColor(32, 42, 60)
            border_color = QColor(0, 229, 255, 220)
            icon_color = QColor(255, 255, 255)
        else:
            bg_color = base_bg
            border_color = base_border
            icon_color = default_icon

        painter.setBrush(bg_color)
        painter.setPen(QPen(border_color, 1))
        painter.drawRoundedRect(rect, 6, 6)

        # 2. Draw Vector Icon
        cx = w / 2.0
        cy = h / 2.0

        if self.icon_type == "play":
            # Play triangle pointing right (Neon Green)
            poly = QPolygonF([
                QPointF(cx - 4.5, cy - 6.5),
                QPointF(cx + 6.5, cy),
                QPointF(cx - 4.5, cy + 6.5)
            ])
            painter.setBrush(icon_color)
            painter.setPen(Qt.PenStyle.NoPen)
            painter.drawPolygon(poly)

        elif self.icon_type == "pause":
            # Two vertical pause bars
            painter.setBrush(icon_color)
            painter.setPen(Qt.PenStyle.NoPen)
            painter.drawRoundedRect(QRectF(cx - 5.5, cy - 6.5, 3.5, 13), 1, 1)
            painter.drawRoundedRect(QRectF(cx + 2.0, cy - 6.5, 3.5, 13), 1, 1)

        elif self.icon_type == "stop":
            # Square stop button (Cyber Red)
            painter.setBrush(icon_color)
            painter.setPen(Qt.PenStyle.NoPen)
            painter.drawRoundedRect(QRectF(cx - 5.5, cy - 5.5, 11, 11), 1.5, 1.5)

        elif self.icon_type == "loop":
            # Two cyclic curved repeat arrows
            painter.setPen(QPen(icon_color, 2.0, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap, Qt.PenJoinStyle.RoundJoin))
            painter.setBrush(Qt.BrushStyle.NoBrush)
            painter.drawArc(QRectF(cx - 6.5, cy - 6.5, 13, 13), 30 * 16, 120 * 16)
            painter.drawArc(QRectF(cx - 6.5, cy - 6.5, 13, 13), 210 * 16, 120 * 16)
            # Top-right arrowhead
            a1 = QPolygonF([QPointF(cx + 3, cy - 8), QPointF(cx + 7, cy - 5), QPointF(cx + 2.5, cy - 3.5)])
            # Bottom-left arrowhead
            a2 = QPolygonF([QPointF(cx - 3, cy + 8), QPointF(cx - 7, cy + 5), QPointF(cx - 2.5, cy + 3.5)])
            painter.setBrush(icon_color)
            painter.setPen(Qt.PenStyle.NoPen)
            painter.drawPolygon(a1)
            painter.drawPolygon(a2)

        elif self.icon_type == "undo":
            # Standard curved return arrow counter-clockwise (Adobe / Office style)
            painter.setPen(QPen(icon_color, 2.4, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap, Qt.PenJoinStyle.RoundJoin))
            path = QPainterPath()
            path.arcMoveTo(QRectF(cx - 7, cy - 6, 14, 13), 20)
            path.arcTo(QRectF(cx - 7, cy - 6, 14, 13), 20, 180)
            painter.drawPath(path)
            # Crisp Arrow head pointing left-down
            arrow = QPolygonF([
                QPointF(cx - 8, cy + 3.5),
                QPointF(cx - 3, cy - 0.5),
                QPointF(cx - 3, cy + 7.5)
            ])
            painter.setBrush(icon_color)
            painter.setPen(Qt.PenStyle.NoPen)
            painter.drawPolygon(arrow)

        elif self.icon_type == "redo":
            # Standard curved forward arrow clockwise (Adobe / Office style)
            painter.setPen(QPen(icon_color, 2.4, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap, Qt.PenJoinStyle.RoundJoin))
            path = QPainterPath()
            path.arcMoveTo(QRectF(cx - 7, cy - 6, 14, 13), 160)
            path.arcTo(QRectF(cx - 7, cy - 6, 14, 13), 160, -180)
            painter.drawPath(path)
            # Crisp Arrow head pointing right-down
            arrow = QPolygonF([
                QPointF(cx + 8, cy + 3.5),
                QPointF(cx + 3, cy - 0.5),
                QPointF(cx + 3, cy + 7.5)
            ])
            painter.setBrush(icon_color)
            painter.setPen(Qt.PenStyle.NoPen)
            painter.drawPolygon(arrow)

        elif self.icon_type == "import_media":
            # Media folder / photo frame with plus sign
            painter.setPen(QPen(icon_color, 1.8, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap, Qt.PenJoinStyle.RoundJoin))
            painter.setBrush(Qt.BrushStyle.NoBrush)
            # Outer frame
            painter.drawRoundedRect(QRectF(cx - 7, cy - 6, 14, 12), 2, 2)
            # Mountain / wave peak inside
            poly = QPolygonF([
                QPointF(cx - 5, cy + 3),
                QPointF(cx - 1, cy - 1),
                QPointF(cx + 2, cy + 1),
                QPointF(cx + 5, cy + 3)
            ])
            painter.drawPolyline(poly)
            # Plus badge in top right
            painter.setPen(QPen(QColor(0, 229, 255), 2, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap))
            painter.drawLine(QPointF(cx + 4, cy - 3), QPointF(cx + 4, cy + 1))
            painter.drawLine(QPointF(cx + 2, cy - 1), QPointF(cx + 6, cy - 1))

        elif self.icon_type == "zoom_in":
            # Magnifier glass with +
            painter.setPen(QPen(icon_color, 1.8))
            painter.setBrush(Qt.BrushStyle.NoBrush)
            painter.drawEllipse(QPointF(cx - 2, cy - 2), 6, 6)
            painter.drawLine(QPointF(cx + 3, cy + 3), QPointF(cx + 7.5, cy + 7.5))
            # Plus sign
            painter.drawLine(QPointF(cx - 4.5, cy - 2), QPointF(cx + 0.5, cy - 2))
            painter.drawLine(QPointF(cx - 2, cy - 4.5), QPointF(cx - 2, cy + 0.5))

        elif self.icon_type == "zoom_out":
            # Magnifier glass with -
            painter.setPen(QPen(icon_color, 1.8))
            painter.setBrush(Qt.BrushStyle.NoBrush)
            painter.drawEllipse(QPointF(cx - 2, cy - 2), 6, 6)
            painter.drawLine(QPointF(cx + 3, cy + 3), QPointF(cx + 7.5, cy + 7.5))
            # Minus sign
            painter.drawLine(QPointF(cx - 4.5, cy - 2), QPointF(cx + 0.5, cy - 2))

        elif self.icon_type == "close_x":
            # Close X button
            x_col = QColor(255, 60, 100) if self._is_hovered else QColor(220, 230, 245)
            painter.setPen(QPen(x_col, 2.2, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap))
            sz = 5.0
            painter.drawLine(QPointF(cx - sz, cy - sz), QPointF(cx + sz, cy + sz))
            painter.drawLine(QPointF(cx - sz, cy + sz), QPointF(cx + sz, cy - sz))

        elif self.icon_type == "trash":
            # Trash can
            painter.setPen(QPen(icon_color, 1.8, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap))
            # Lid
            painter.drawLine(QPointF(cx - 6, cy - 5), QPointF(cx + 6, cy - 5))
            painter.drawLine(QPointF(cx - 2, cy - 7), QPointF(cx + 2, cy - 7))
            # Body
            painter.setBrush(Qt.BrushStyle.NoBrush)
            t_poly = QPolygonF([
                QPointF(cx - 4.5, cy - 4),
                QPointF(cx - 3.5, cy + 6.5),
                QPointF(cx + 3.5, cy + 6.5),
                QPointF(cx + 4.5, cy - 4)
            ])
            painter.drawPolygon(t_poly)
            # Inner ribs
            painter.drawLine(QPointF(cx - 1.5, cy - 2), QPointF(cx - 1.5, cy + 4.5))
            painter.drawLine(QPointF(cx + 1.5, cy - 2), QPointF(cx + 1.5, cy + 4.5))


class SunBrightnessIcon(QWidget):
    """
    Shining Sun/Star brightness vector icon.
    Placed directly beside the global brightness dropdown to indicate luminosity.
    """
    def __init__(self, parent=None, size: int = 24):
        super().__init__(parent)
        self.setFixedSize(size, size)
        self.setToolTip("Global Brightness (Kecerahan LED)")

    def paintEvent(self, event):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)

        cx = self.width() / 2.0
        cy = self.height() / 2.0
        r_core = 3.5

        # Brightness Sun Color (#00e5ff glow or amber yellow #ffea00)
        sun_color = QColor(0, 229, 255)
        painter.setBrush(sun_color)
        painter.setPen(Qt.PenStyle.NoPen)
        painter.drawEllipse(QPointF(cx, cy), r_core, r_core)

        # 8 Radiating Beams
        painter.setPen(QPen(sun_color, 1.8, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap))
        r_inner = 5.5
        r_outer = 8.5
        for i in range(8):
            ang = i * (math.pi / 4.0)
            x1 = cx + math.cos(ang) * r_inner
            y1 = cy + math.sin(ang) * r_inner
            x2 = cx + math.cos(ang) * r_outer
            y2 = cy + math.sin(ang) * r_outer
            painter.drawLine(QPointF(x1, y1), QPointF(x2, y2))


class MagnetIconWidget(QWidget):
    """
    Horseshoe magnet vector icon.
    Used for timeline magnetic snapping toggle.
    """
    def __init__(self, parent=None, size: int = 18):
        super().__init__(parent)
        self.setFixedSize(size, size)

    def paintEvent(self, event):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)

        cx = self.width() / 2.0
        cy = self.height() / 2.0

        # Draw U shape
        pen = QPen(QColor(0, 229, 255), 3.0, Qt.PenStyle.SolidLine, Qt.PenCapStyle.FlatCap)
        painter.setPen(pen)
        painter.setBrush(Qt.BrushStyle.NoBrush)

        path = QPainterPath()
        path.moveTo(cx - 5, cy - 4)
        path.lineTo(cx - 5, cy + 1)
        path.arcTo(QRectF(cx - 5, cy - 2, 10, 8), 180, 180)
        path.lineTo(cx + 5, cy - 4)
        painter.drawPath(path)

        # Red & White tips (magnetic poles)
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QColor(255, 60, 100)) # North pole
        painter.drawRect(QRectF(cx - 6.5, cy - 6, 3, 3))
        painter.setBrush(QColor(0, 229, 255))  # South pole
        painter.drawRect(QRectF(cx + 3.5, cy - 6, 3, 3))


_UI_ICON_CACHE = {}


def make_flag_icon(code: str, width: int = 20, height: int = 14) -> "QIcon":
    """Draws a crisp, antialiased rounded-rectangle country flag QIcon ('id' or 'en')."""
    from PySide6.QtGui import QIcon, QPixmap
    key = ("flag", code, width, height)
    if key in _UI_ICON_CACHE:
        return _UI_ICON_CACHE[key]
    dpr = 2
    pw, ph = width * dpr, height * dpr
    pix = QPixmap(pw, ph)
    pix.setDevicePixelRatio(dpr)
    pix.fill(Qt.GlobalColor.transparent)
    p = QPainter(pix)
    p.setRenderHint(QPainter.RenderHint.Antialiasing, True)
    r = QRectF(0.75, 0.75, width - 1.5, height - 1.5)
    clip_path = QPainterPath()
    clip_path.addRoundedRect(r, 2.6, 2.6)
    p.save()
    p.setClipPath(clip_path)
    if str(code).lower() == "id":
        # Indonesian Flag: Crimson Red top half + Crisp White bottom half
        p.fillRect(QRectF(0, 0, width, height * 0.5), QColor("#e11d48"))
        p.fillRect(QRectF(0, height * 0.5, width, height * 0.5), QColor("#f8fafc"))
    else:
        # English / UK Union Jack Flag
        p.fillRect(r, QColor("#1d4ed8"))
        # White diagonals
        p.setPen(QPen(QColor("#ffffff"), 2.4))
        p.drawLine(QPointF(0, 0), QPointF(width, height))
        p.drawLine(QPointF(width, 0), QPointF(0, height))
        # Red diagonals
        p.setPen(QPen(QColor("#e11d48"), 1.0))
        p.drawLine(QPointF(0, 0), QPointF(width, height))
        p.drawLine(QPointF(width, 0), QPointF(0, height))
        # White center cross
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QColor("#ffffff"))
        p.drawRect(QRectF(0, height * 0.5 - 2.1, width, 4.2))
        p.drawRect(QRectF(width * 0.5 - 2.1, 0, 4.2, height))
        # Red center cross
        p.setBrush(QColor("#e11d48"))
        p.drawRect(QRectF(0, height * 0.5 - 1.15, width, 2.3))
        p.drawRect(QRectF(width * 0.5 - 1.15, 0, 2.3, height))
    p.restore()
    p.setBrush(Qt.BrushStyle.NoBrush)
    p.setPen(QPen(QColor(255, 255, 255, 95), 0.9))
    p.drawRoundedRect(r, 2.6, 2.6)
    p.end()
    ico = QIcon(pix)
    _UI_ICON_CACHE[key] = ico
    return ico


def make_ui_icon(kind: str, size: int = 16, color: str = "#38bdf8") -> "QIcon":
    """Draws sleek Studio Pro neon vector QIcons replacing basic OS emojis."""
    from PySide6.QtGui import QIcon, QPixmap
    key = ("ui", kind, size, color)
    if key in _UI_ICON_CACHE:
        return _UI_ICON_CACHE[key]
    dpr = 2
    pix = QPixmap(size * dpr, size * dpr)
    pix.setDevicePixelRatio(dpr)
    pix.fill(Qt.GlobalColor.transparent)
    p = QPainter(pix)
    p.setRenderHint(QPainter.RenderHint.Antialiasing, True)
    c = QColor(color)
    cx, cy = size * 0.5, size * 0.5
    s = size / 16.0

    if kind == "globe":
        p.setPen(QPen(c, 1.35 * s))
        p.setBrush(Qt.BrushStyle.NoBrush)
        p.drawEllipse(QPointF(cx, cy), 5.8 * s, 5.8 * s)
        p.drawEllipse(QPointF(cx, cy), 2.8 * s, 5.8 * s)
        p.drawLine(QPointF(cx - 5.6 * s, cy), QPointF(cx + 5.6 * s, cy))
        p.drawLine(QPointF(cx - 4.6 * s, cy - 2.8 * s), QPointF(cx + 4.6 * s, cy - 2.8 * s))
        p.drawLine(QPointF(cx - 4.6 * s, cy + 2.8 * s), QPointF(cx + 4.6 * s, cy + 2.8 * s))
    elif kind == "live_sync":
        # Dual neon orbital sync arcs with crisp arrowheads
        p.setPen(QPen(QColor("#38bdf8"), 1.6 * s, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap))
        p.setBrush(Qt.BrushStyle.NoBrush)
        arc_r = QRectF(cx - 5.4 * s, cy - 5.4 * s, 10.8 * s, 10.8 * s)
        p.drawArc(arc_r, 35 * 16, 130 * 16)
        p.setPen(QPen(QColor("#c084fc"), 1.6 * s, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap))
        p.drawArc(arc_r, 215 * 16, 130 * 16)
        # Center live pulse dot
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QColor("#38bdf8"))
        p.drawEllipse(QPointF(cx, cy), 2.0 * s, 2.0 * s)
    elif kind == "canvas":
        # 4-panel multi-device neon screen grid
        p.setPen(QPen(QColor("#38bdf8"), 1.3 * s))
        p.setBrush(QColor(56, 189, 248, 55))
        p.drawRoundedRect(QRectF(2.0 * s, 2.0 * s, 5.2 * s, 5.2 * s), 1.4 * s, 1.4 * s)
        p.drawRoundedRect(QRectF(8.8 * s, 8.8 * s, 5.2 * s, 5.2 * s), 1.4 * s, 1.4 * s)
        p.setPen(QPen(QColor("#e879f9"), 1.3 * s))
        p.setBrush(QColor(232, 121, 249, 55))
        p.drawRoundedRect(QRectF(8.8 * s, 2.0 * s, 5.2 * s, 5.2 * s), 1.4 * s, 1.4 * s)
        p.drawRoundedRect(QRectF(2.0 * s, 8.8 * s, 5.2 * s, 5.2 * s), 1.4 * s, 1.4 * s)
    elif kind == "link":
        p.translate(cx, cy)
        p.rotate(-40)
        p.setPen(QPen(QColor("#fde047"), 1.65 * s, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap))
        p.setBrush(Qt.BrushStyle.NoBrush)
        p.drawRoundedRect(QRectF(-6.2 * s, -2.5 * s, 6.8 * s, 5.0 * s), 2.5 * s, 2.5 * s)
        p.setPen(QPen(QColor("#38bdf8"), 1.65 * s, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap))
        p.drawRoundedRect(QRectF(-0.6 * s, -2.5 * s, 6.8 * s, 5.0 * s), 2.5 * s, 2.5 * s)
    elif kind == "unlink":
        p.translate(cx, cy)
        p.rotate(-40)
        p.setPen(QPen(QColor("#f87171"), 1.6 * s, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap))
        p.setBrush(Qt.BrushStyle.NoBrush)
        p.drawRoundedRect(QRectF(-6.8 * s, -2.4 * s, 5.4 * s, 4.8 * s), 2.4 * s, 2.4 * s)
        p.drawRoundedRect(QRectF(1.4 * s, -2.4 * s, 5.4 * s, 4.8 * s), 2.4 * s, 2.4 * s)
        p.rotate(40)
        p.setPen(QPen(QColor("#ffffff"), 1.5 * s, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap))
        p.drawLine(QPointF(-2.5 * s, -4.5 * s), QPointF(2.5 * s, 4.5 * s))
    elif kind == "image":
        # Crisp neon picture frame with mountain peaks & glowing sun dot
        p.setPen(QPen(QColor("#38bdf8"), 1.35 * s, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap, Qt.PenJoinStyle.RoundJoin))
        p.setBrush(QColor(56, 189, 248, 36))
        p.drawRoundedRect(QRectF(2.0 * s, 2.8 * s, 12.0 * s, 10.4 * s), 2.0 * s, 2.0 * s)
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QColor("#fde047"))
        p.drawEllipse(QPointF(5.2 * s, 6.0 * s), 1.35 * s, 1.35 * s)
        mp = QPainterPath()
        mp.moveTo(3.1 * s, 11.8 * s)
        mp.lineTo(6.4 * s, 8.2 * s)
        mp.lineTo(8.7 * s, 10.3 * s)
        mp.lineTo(10.8 * s, 7.2 * s)
        mp.lineTo(13.0 * s, 11.8 * s)
        mp.closeSubpath()
        p.setBrush(QColor(56, 189, 248, 175))
        p.drawPath(mp)
    elif kind == "palette":
        # Overlapping RGB/CMY neon prism circles
        p.setPen(QPen(QColor(255, 255, 255, 165), 0.9 * s))
        p.setBrush(QColor(56, 189, 248, 190))
        p.drawEllipse(QPointF(6.1 * s, 6.2 * s), 3.3 * s, 3.3 * s)
        p.setBrush(QColor(232, 121, 249, 185))
        p.drawEllipse(QPointF(10.0 * s, 6.4 * s), 3.3 * s, 3.3 * s)
        p.setBrush(QColor(250, 204, 21, 185))
        p.drawEllipse(QPointF(8.0 * s, 9.9 * s), 3.3 * s, 3.3 * s)
    elif kind == "star":
        # Sleek 5-point neon gold/cyan star
        star = QPolygonF()
        for k_s in range(10):
            ang = math.radians(-90 + k_s * 36)
            rad_k = (6.3 if k_s % 2 == 0 else 2.8) * s
            star.append(QPointF(cx + math.cos(ang) * rad_k, cy + 0.3 * s + math.sin(ang) * rad_k))
        p.setPen(QPen(QColor("#fde047"), 1.3 * s, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap, Qt.PenJoinStyle.RoundJoin))
        p.setBrush(QColor(250, 204, 21, 72))
        p.drawPolygon(star)
    elif kind == "layers":
        # Stacked isometric preset layers
        p.setPen(QPen(QColor("#38bdf8"), 1.3 * s, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap, Qt.PenJoinStyle.RoundJoin))
        p.setBrush(QColor(56, 189, 248, 55))
        top_d = QPolygonF([
            QPointF(cx, 2.2 * s),
            QPointF(13.8 * s, 5.4 * s),
            QPointF(cx, 8.6 * s),
            QPointF(2.2 * s, 5.4 * s),
        ])
        p.drawPolygon(top_d)
        p.setPen(QPen(QColor("#c084fc"), 1.35 * s, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap, Qt.PenJoinStyle.RoundJoin))
        p.setBrush(Qt.BrushStyle.NoBrush)
        for dy_l in (3.0 * s, 5.6 * s):
            p.drawPolyline(QPolygonF([
                QPointF(2.4 * s, 5.4 * s + dy_l),
                QPointF(cx, 8.4 * s + dy_l),
                QPointF(13.6 * s, 5.4 * s + dy_l),
            ]))
    elif kind == "sparkle":
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(c)
        sp = QPainterPath()
        sp.moveTo(cx, cy - 6.5 * s)
        sp.quadTo(cx, cy, cx + 6.5 * s, cy)
        sp.quadTo(cx, cy, cx, cy + 6.5 * s)
        sp.quadTo(cx, cy, cx - 6.5 * s, cy)
        sp.quadTo(cx, cy, cx, cy - 6.5 * s)
        p.drawPath(sp)
    elif kind == "folder":
        # Sleek neon cyan media folder icon
        p.setPen(QPen(QColor("#38bdf8"), 1.35 * s, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap, Qt.PenJoinStyle.RoundJoin))
        p.setBrush(QColor(56, 189, 248, 42))
        fp = QPainterPath()
        fp.moveTo(1.8 * s, 4.2 * s)
        fp.lineTo(6.0 * s, 4.2 * s)
        fp.lineTo(7.4 * s, 5.8 * s)
        fp.lineTo(14.2 * s, 5.8 * s)
        fp.lineTo(14.2 * s, 12.6 * s)
        fp.lineTo(1.8 * s, 12.6 * s)
        fp.closeSubpath()
        p.drawPath(fp)
    elif kind == "text":
        # Crisp glowing neon 'T' typography icon
        p.setPen(QPen(QColor("#c084fc"), 1.75 * s, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap))
        p.drawLine(QPointF(3.0 * s, 3.4 * s), QPointF(13.0 * s, 3.4 * s))
        p.drawLine(QPointF(8.0 * s, 3.4 * s), QPointF(8.0 * s, 13.0 * s))
        p.setPen(QPen(QColor("#38bdf8"), 1.35 * s, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap))
        p.drawLine(QPointF(5.5 * s, 13.0 * s), QPointF(10.5 * s, 13.0 * s))
    elif kind == "refresh":
        p.setPen(QPen(c, 1.55 * s, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap))
        p.setBrush(Qt.BrushStyle.NoBrush)
        p.drawArc(QRectF(cx - 5.2 * s, cy - 5.2 * s, 10.4 * s, 10.4 * s), 30 * 16, 290 * 16)
        p.setBrush(c)
        p.setPen(Qt.PenStyle.NoPen)
        p.drawPolygon(QPolygonF([
            QPointF(cx + 4.8 * s, cy - 5.0 * s),
            QPointF(cx + 6.5 * s, cy - 1.5 * s),
            QPointF(cx + 2.6 * s, cy - 2.2 * s),
        ]))
    elif kind == "battery":
        p.setPen(QPen(c, 1.35 * s, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap, Qt.PenJoinStyle.RoundJoin))
        p.setBrush(Qt.BrushStyle.NoBrush)
        p.drawRoundedRect(QRectF(1.8 * s, 4.2 * s, 11.2 * s, 7.6 * s), 1.6 * s, 1.6 * s)
        p.setBrush(c)
        p.setPen(Qt.PenStyle.NoPen)
        p.drawRoundedRect(QRectF(13.2 * s, 6.2 * s, 1.5 * s, 3.6 * s), 0.7 * s, 0.7 * s)
        p.drawRoundedRect(QRectF(3.3 * s, 5.7 * s, 3.4 * s, 4.6 * s), 0.7 * s, 0.7 * s)
        p.drawRoundedRect(QRectF(7.6 * s, 5.7 * s, 3.4 * s, 4.6 * s), 0.7 * s, 0.7 * s)
    elif kind == "temp":
        p.setPen(QPen(c, 1.35 * s, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap))
        p.setBrush(Qt.BrushStyle.NoBrush)
        p.drawRoundedRect(QRectF(6.2 * s, 1.8 * s, 3.6 * s, 8.2 * s), 1.8 * s, 1.8 * s)
        p.setBrush(c)
        p.drawEllipse(QPointF(cx, 11.6 * s), 2.9 * s, 2.9 * s)
        p.drawRect(QRectF(7.2 * s, 5.0 * s, 1.6 * s, 5.0 * s))
    elif kind == "memory":
        p.setPen(QPen(c, 1.3 * s, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap, Qt.PenJoinStyle.RoundJoin))
        p.setBrush(QColor(c.red(), c.green(), c.blue(), 42))
        p.drawRoundedRect(QRectF(3.6 * s, 3.6 * s, 8.8 * s, 8.8 * s), 1.6 * s, 1.6 * s)
        p.setBrush(c)
        p.drawRoundedRect(QRectF(6.0 * s, 6.0 * s, 4.0 * s, 4.0 * s), 0.8 * s, 0.8 * s)
        for p_o in (5.5 * s, 8.0 * s, 10.5 * s):
            p.drawLine(QPointF(p_o, 1.8 * s), QPointF(p_o, 3.5 * s))
            p.drawLine(QPointF(p_o, 12.5 * s), QPointF(p_o, 14.2 * s))
            p.drawLine(QPointF(1.8 * s, p_o), QPointF(3.5 * s, p_o))
            p.drawLine(QPointF(12.5 * s, p_o), QPointF(14.2 * s, p_o))
    elif kind == "channel":
        p.setPen(QPen(c, 1.4 * s, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap))
        p.setBrush(Qt.BrushStyle.NoBrush)
        p.drawArc(QRectF(cx - 6.2 * s, cy - 6.2 * s, 12.4 * s, 12.4 * s), -45 * 16, 90 * 16)
        p.drawArc(QRectF(cx - 6.2 * s, cy - 6.2 * s, 12.4 * s, 12.4 * s), 135 * 16, 90 * 16)
        p.drawArc(QRectF(cx - 3.9 * s, cy - 3.9 * s, 7.8 * s, 7.8 * s), -40 * 16, 80 * 16)
        p.drawArc(QRectF(cx - 3.9 * s, cy - 3.9 * s, 7.8 * s, 7.8 * s), 140 * 16, 80 * 16)
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(c)
        p.drawEllipse(QPointF(cx, cy), 1.8 * s, 1.8 * s)
    elif kind == "bolt":
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(c)
        p.drawPolygon(QPolygonF([
            QPointF(9.2 * s, 1.5 * s),
            QPointF(3.8 * s, 8.6 * s),
            QPointF(7.6 * s, 8.6 * s),
            QPointF(6.4 * s, 14.5 * s),
            QPointF(12.4 * s, 7.0 * s),
            QPointF(8.4 * s, 7.0 * s),
        ]))
    elif kind == "sun":
        p.setPen(QPen(c, 1.45 * s, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap))
        p.setBrush(QColor(c.red(), c.green(), c.blue(), 65))
        p.drawEllipse(QPointF(cx, cy), 3.1 * s, 3.1 * s)
        for a_i in range(8):
            ang = math.radians(a_i * 45)
            p.drawLine(
                QPointF(cx + math.cos(ang) * 4.5 * s, cy + math.sin(ang) * 4.5 * s),
                QPointF(cx + math.cos(ang) * 6.4 * s, cy + math.sin(ang) * 6.4 * s),
            )
    elif kind == "target":
        p.setPen(QPen(c, 1.4 * s, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap))
        p.setBrush(Qt.BrushStyle.NoBrush)
        p.drawEllipse(QPointF(cx, cy), 4.6 * s, 4.6 * s)
        p.drawLine(QPointF(cx - 6.6 * s, cy), QPointF(cx - 3.2 * s, cy))
        p.drawLine(QPointF(cx + 3.2 * s, cy), QPointF(cx + 6.6 * s, cy))
        p.drawLine(QPointF(cx, cy - 6.6 * s), QPointF(cx, cy - 3.2 * s))
        p.drawLine(QPointF(cx, cy + 3.2 * s), QPointF(cx, cy + 6.6 * s))
        p.setBrush(c)
        p.drawEllipse(QPointF(cx, cy), 1.3 * s, 1.3 * s)
    elif kind == "grid":
        p.setPen(QPen(c, 1.25 * s))
        p.setBrush(Qt.BrushStyle.NoBrush)
        p.drawRoundedRect(QRectF(2.4 * s, 2.4 * s, 11.2 * s, 11.2 * s), 1.4 * s, 1.4 * s)
        p.drawLine(QPointF(cx, 2.4 * s), QPointF(cx, 13.6 * s))
        p.drawLine(QPointF(2.4 * s, cy), QPointF(13.6 * s, cy))
    elif kind == "mirror":
        p.setPen(QPen(c, 1.4 * s, Qt.PenStyle.DashLine))
        p.drawLine(QPointF(cx, 2.0 * s), QPointF(cx, 14.0 * s))
        p.setPen(QPen(c, 1.2 * s))
        p.setBrush(QColor(c.red(), c.green(), c.blue(), 120))
        p.drawPolygon(QPolygonF([QPointF(cx - 1.8 * s, 3.6 * s), QPointF(2.0 * s, cy), QPointF(cx - 1.8 * s, 12.4 * s)]))
        p.setBrush(Qt.BrushStyle.NoBrush)
        p.drawPolygon(QPolygonF([QPointF(cx + 1.8 * s, 3.6 * s), QPointF(14.0 * s, cy), QPointF(cx + 1.8 * s, 12.4 * s)]))
    elif kind == "scissors":
        p.setPen(QPen(c, 1.4 * s, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap))
        p.setBrush(Qt.BrushStyle.NoBrush)
        p.drawEllipse(QPointF(4.2 * s, 11.4 * s), 2.1 * s, 2.1 * s)
        p.drawEllipse(QPointF(11.8 * s, 11.4 * s), 2.1 * s, 2.1 * s)
        p.drawLine(QPointF(5.4 * s, 9.6 * s), QPointF(12.2 * s, 2.4 * s))
        p.drawLine(QPointF(10.6 * s, 9.6 * s), QPointF(3.8 * s, 2.4 * s))
    elif kind == "trim_l":
        p.setPen(QPen(c, 1.6 * s, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap))
        p.drawLine(QPointF(3.2 * s, 2.6 * s), QPointF(3.2 * s, 13.4 * s))
        p.drawLine(QPointF(13.0 * s, cy), QPointF(6.2 * s, cy))
        p.drawPolyline(QPolygonF([QPointF(9.0 * s, 4.8 * s), QPointF(6.0 * s, cy), QPointF(9.0 * s, 11.2 * s)]))
    elif kind == "trim_r":
        p.setPen(QPen(c, 1.6 * s, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap))
        p.drawLine(QPointF(12.8 * s, 2.6 * s), QPointF(12.8 * s, 13.4 * s))
        p.drawLine(QPointF(3.0 * s, cy), QPointF(9.8 * s, cy))
        p.drawPolyline(QPolygonF([QPointF(7.0 * s, 4.8 * s), QPointF(10.0 * s, cy), QPointF(7.0 * s, 11.2 * s)]))
    elif kind == "clone":
        p.setPen(QPen(c, 1.3 * s))
        p.setBrush(Qt.BrushStyle.NoBrush)
        p.drawRoundedRect(QRectF(2.2 * s, 4.8 * s, 8.2 * s, 8.6 * s), 1.4 * s, 1.4 * s)
        p.setBrush(QColor(c.red(), c.green(), c.blue(), 65))
        p.drawRoundedRect(QRectF(5.4 * s, 2.2 * s, 8.4 * s, 8.6 * s), 1.4 * s, 1.4 * s)
    elif kind == "swap":
        p.setPen(QPen(c, 1.45 * s, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap, Qt.PenJoinStyle.RoundJoin))
        p.drawLine(QPointF(2.8 * s, 5.4 * s), QPointF(12.6 * s, 5.4 * s))
        p.drawPolyline(QPolygonF([QPointF(10.0 * s, 3.0 * s), QPointF(12.8 * s, 5.4 * s), QPointF(10.0 * s, 7.8 * s)]))
        p.drawLine(QPointF(13.2 * s, 10.6 * s), QPointF(3.4 * s, 10.6 * s))
        p.drawPolyline(QPolygonF([QPointF(6.0 * s, 8.2 * s), QPointF(3.2 * s, 10.6 * s), QPointF(6.0 * s, 13.0 * s)]))
    elif kind == "trash":
        p.setPen(QPen(c, 1.35 * s, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap, Qt.PenJoinStyle.RoundJoin))
        p.setBrush(Qt.BrushStyle.NoBrush)
        p.drawLine(QPointF(2.6 * s, 4.2 * s), QPointF(13.4 * s, 4.2 * s))
        p.drawLine(QPointF(6.0 * s, 2.4 * s), QPointF(10.0 * s, 2.4 * s))
        p.drawRoundedRect(QRectF(4.0 * s, 4.4 * s, 8.0 * s, 9.2 * s), 1.4 * s, 1.4 * s)
        p.drawLine(QPointF(6.6 * s, 6.6 * s), QPointF(6.6 * s, 11.4 * s))
        p.drawLine(QPointF(9.4 * s, 6.6 * s), QPointF(9.4 * s, 11.4 * s))
    elif kind == "edit":
        p.setPen(QPen(c, 1.45 * s, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap, Qt.PenJoinStyle.RoundJoin))
        p.setBrush(Qt.BrushStyle.NoBrush)
        p.drawPolygon(QPolygonF([
            QPointF(3.0 * s, 13.0 * s),
            QPointF(3.6 * s, 9.8 * s),
            QPointF(10.6 * s, 2.8 * s),
            QPointF(13.2 * s, 5.4 * s),
            QPointF(6.2 * s, 12.4 * s),
        ]))
    elif kind == "chevron_left":
        p.setPen(QPen(c, 1.75 * s, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap, Qt.PenJoinStyle.RoundJoin))
        p.drawPolyline(QPolygonF([QPointF(10.2 * s, 3.6 * s), QPointF(5.6 * s, cy), QPointF(10.2 * s, 12.4 * s)]))
    elif kind == "chevron_right":
        p.setPen(QPen(c, 1.75 * s, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap, Qt.PenJoinStyle.RoundJoin))
        p.drawPolyline(QPolygonF([QPointF(5.8 * s, 3.6 * s), QPointF(10.4 * s, cy), QPointF(5.8 * s, 12.4 * s)]))
    elif kind == "chevron_down":
        p.setPen(QPen(c, 1.75 * s, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap, Qt.PenJoinStyle.RoundJoin))
        p.drawPolyline(QPolygonF([QPointF(3.6 * s, 5.8 * s), QPointF(cx, 10.4 * s), QPointF(12.4 * s, 5.8 * s)]))
    elif kind == "play_sm":
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(c)
        p.drawPolygon(QPolygonF([QPointF(4.4 * s, 3.2 * s), QPointF(12.8 * s, cy), QPointF(4.4 * s, 12.8 * s)]))
    elif kind == "check":
        p.setPen(QPen(c, 1.8 * s, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap, Qt.PenJoinStyle.RoundJoin))
        p.drawPolyline(QPolygonF([QPointF(3.0 * s, 8.4 * s), QPointF(6.4 * s, 11.8 * s), QPointF(13.2 * s, 4.4 * s)]))
    elif kind == "warning":
        p.setPen(QPen(c, 1.45 * s, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap, Qt.PenJoinStyle.RoundJoin))
        p.setBrush(QColor(c.red(), c.green(), c.blue(), 45))
        p.drawPolygon(QPolygonF([QPointF(cx, 2.2 * s), QPointF(14.0 * s, 13.4 * s), QPointF(2.0 * s, 13.4 * s)]))
        p.drawLine(QPointF(cx, 6.2 * s), QPointF(cx, 9.6 * s))
        p.drawPoint(QPointF(cx, 11.4 * s))
    elif kind == "camera":
        p.setPen(QPen(c, 1.35 * s, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap, Qt.PenJoinStyle.RoundJoin))
        p.setBrush(QColor(c.red(), c.green(), c.blue(), 45))
        p.drawRoundedRect(QRectF(2.0 * s, 4.4 * s, 9.2 * s, 7.2 * s), 1.5 * s, 1.5 * s)
        p.drawPolygon(QPolygonF([QPointF(11.4 * s, 6.4 * s), QPointF(14.2 * s, 4.8 * s), QPointF(14.2 * s, 11.2 * s), QPointF(11.4 * s, 9.6 * s)]))
    elif kind == "lock":
        p.setPen(QPen(c, 1.45 * s, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap, Qt.PenJoinStyle.RoundJoin))
        p.setBrush(Qt.BrushStyle.NoBrush)
        p.drawArc(QRectF(4.8 * s, 2.0 * s, 6.4 * s, 6.4 * s), 0, 180 * 16)
        p.drawLine(QPointF(4.8 * s, 5.2 * s), QPointF(4.8 * s, 6.8 * s))
        p.drawLine(QPointF(11.2 * s, 5.2 * s), QPointF(11.2 * s, 6.8 * s))
        p.setBrush(QColor(c.red(), c.green(), c.blue(), 55))
        p.drawRoundedRect(QRectF(3.2 * s, 6.8 * s, 9.6 * s, 7.0 * s), 1.6 * s, 1.6 * s)
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(c)
        p.drawEllipse(QPointF(cx, 10.3 * s), 1.2 * s, 1.2 * s)
    elif kind == "eye":
        p.setPen(QPen(c, 1.4 * s, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap, Qt.PenJoinStyle.RoundJoin))
        p.setBrush(QColor(c.red(), c.green(), c.blue(), 35))
        ep = QPainterPath()
        ep.moveTo(1.8 * s, cy)
        ep.quadTo(cx, 3.2 * s, 14.2 * s, cy)
        ep.quadTo(cx, 12.8 * s, 1.8 * s, cy)
        ep.closeSubpath()
        p.drawPath(ep)
        p.setBrush(c)
        p.drawEllipse(QPointF(cx, cy), 1.9 * s, 1.9 * s)
    elif kind == "eye_off":
        p.setPen(QPen(c, 1.35 * s, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap, Qt.PenJoinStyle.RoundJoin))
        p.setBrush(Qt.BrushStyle.NoBrush)
        ep = QPainterPath()
        ep.moveTo(2.0 * s, cy)
        ep.quadTo(cx, 3.6 * s, 14.0 * s, cy)
        ep.quadTo(cx, 12.4 * s, 2.0 * s, cy)
        ep.closeSubpath()
        p.drawPath(ep)
        p.drawEllipse(QPointF(cx, cy), 1.7 * s, 1.7 * s)
        p.setPen(QPen(c, 1.6 * s, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap))
        p.drawLine(QPointF(2.6 * s, 13.0 * s), QPointF(13.4 * s, 3.0 * s))
    elif kind == "teleprompter":
        # Sleek Stage Monitor frame + 3 glowing dancer formation nodes + stand
        p.setPen(QPen(c, 1.45 * s, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap, Qt.PenJoinStyle.RoundJoin))
        p.setBrush(Qt.BrushStyle.NoBrush)
        p.drawRoundedRect(QRectF(1.6 * s, 2.2 * s, 12.8 * s, 9.0 * s), 1.8 * s, 1.8 * s)
        p.drawLine(QPointF(6.0 * s, 11.4 * s), QPointF(5.2 * s, 13.8 * s))
        p.drawLine(QPointF(10.0 * s, 11.4 * s), QPointF(10.8 * s, 13.8 * s))
        p.drawLine(QPointF(4.2 * s, 13.8 * s), QPointF(11.8 * s, 13.8 * s))
        # Stage formation V-dots inside monitor
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(c)
        p.drawEllipse(QPointF(4.6 * s, 5.4 * s), 1.25 * s, 1.25 * s)
        p.drawEllipse(QPointF(8.0 * s, 7.6 * s), 1.45 * s, 1.45 * s)
        p.drawEllipse(QPointF(11.4 * s, 5.4 * s), 1.25 * s, 1.25 * s)
    elif kind == "pause_sm":
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(c)
        p.drawRoundedRect(QRectF(4.0 * s, 3.2 * s, 2.6 * s, 9.6 * s), 0.9 * s, 0.9 * s)
        p.drawRoundedRect(QRectF(9.4 * s, 3.2 * s, 2.6 * s, 9.6 * s), 0.9 * s, 0.9 * s)
    elif kind == "stop_sm":
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(c)
        p.drawRoundedRect(QRectF(3.8 * s, 3.8 * s, 8.4 * s, 8.4 * s), 1.5 * s, 1.5 * s)
    elif kind == "rewind_sm":
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(c)
        p.drawPolygon(QPolygonF([QPointF(8.0 * s, 3.6 * s), QPointF(2.2 * s, cy), QPointF(8.0 * s, 12.4 * s)]))
        p.drawPolygon(QPolygonF([QPointF(13.8 * s, 3.6 * s), QPointF(8.0 * s, cy), QPointF(13.8 * s, 12.4 * s)]))
    elif kind == "fullscreen":
        p.setPen(QPen(c, 1.6 * s, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap, Qt.PenJoinStyle.RoundJoin))
        p.setBrush(Qt.BrushStyle.NoBrush)
        # Four outward corner brackets
        p.drawPolyline(QPolygonF([QPointF(2.4 * s, 5.8 * s), QPointF(2.4 * s, 2.4 * s), QPointF(5.8 * s, 2.4 * s)]))
        p.drawPolyline(QPolygonF([QPointF(10.2 * s, 2.4 * s), QPointF(13.6 * s, 2.4 * s), QPointF(13.6 * s, 5.8 * s)]))
        p.drawPolyline(QPolygonF([QPointF(2.4 * s, 10.2 * s), QPointF(2.4 * s, 13.6 * s), QPointF(5.8 * s, 13.6 * s)]))
        p.drawPolyline(QPolygonF([QPointF(10.2 * s, 13.6 * s), QPointF(13.6 * s, 13.6 * s), QPointF(13.6 * s, 10.2 * s)]))
    elif kind == "exit_fullscreen":
        p.setPen(QPen(c, 1.6 * s, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap, Qt.PenJoinStyle.RoundJoin))
        p.setBrush(Qt.BrushStyle.NoBrush)
        p.drawPolyline(QPolygonF([QPointF(5.8 * s, 2.4 * s), QPointF(5.8 * s, 5.8 * s), QPointF(2.4 * s, 5.8 * s)]))
        p.drawPolyline(QPolygonF([QPointF(10.2 * s, 2.4 * s), QPointF(10.2 * s, 5.8 * s), QPointF(13.6 * s, 5.8 * s)]))
        p.drawPolyline(QPolygonF([QPointF(2.4 * s, 10.2 * s), QPointF(5.8 * s, 10.2 * s), QPointF(5.8 * s, 13.6 * s)]))
        p.drawPolyline(QPolygonF([QPointF(13.6 * s, 10.2 * s), QPointF(10.2 * s, 10.2 * s), QPointF(10.2 * s, 13.6 * s)]))
    elif kind == "close_sm":
        p.setPen(QPen(c, 1.7 * s, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap))
        p.drawLine(QPointF(3.6 * s, 3.6 * s), QPointF(12.4 * s, 12.4 * s))
        p.drawLine(QPointF(12.4 * s, 3.6 * s), QPointF(3.6 * s, 12.4 * s))
    elif kind in ("zoom_in", "zoom_out", "zoom"):
        p.setPen(QPen(c, 1.45 * s, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap, Qt.PenJoinStyle.RoundJoin))
        p.setBrush(QColor(c.red(), c.green(), c.blue(), 34))
        p.drawEllipse(QPointF(7.0 * s, 7.0 * s), 4.6 * s, 4.6 * s)
        p.setPen(QPen(c, 1.85 * s, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap))
        p.drawLine(QPointF(10.5 * s, 10.5 * s), QPointF(13.8 * s, 13.8 * s))
        if kind in ("zoom_in", "zoom"):
            p.setPen(QPen(c, 1.35 * s, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap))
            p.drawLine(QPointF(5.0 * s, 7.0 * s), QPointF(9.0 * s, 7.0 * s))
            if kind == "zoom_in":
                p.drawLine(QPointF(7.0 * s, 5.0 * s), QPointF(7.0 * s, 9.0 * s))
        elif kind == "zoom_out":
            p.setPen(QPen(c, 1.35 * s, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap))
            p.drawLine(QPointF(5.0 * s, 7.0 * s), QPointF(9.0 * s, 7.0 * s))
    elif kind == "unlock":
        p.setPen(QPen(c, 1.45 * s, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap, Qt.PenJoinStyle.RoundJoin))
        p.setBrush(Qt.BrushStyle.NoBrush)
        p.drawArc(QRectF(6.2 * s, 1.6 * s, 6.4 * s, 6.2 * s), 0, 165 * 16)
        p.drawLine(QPointF(6.2 * s, 4.7 * s), QPointF(6.2 * s, 6.8 * s))
        p.setBrush(QColor(c.red(), c.green(), c.blue(), 42))
        p.drawRoundedRect(QRectF(3.0 * s, 6.8 * s, 9.6 * s, 7.0 * s), 1.6 * s, 1.6 * s)
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(c)
        p.drawEllipse(QPointF(7.8 * s, 10.3 * s), 1.15 * s, 1.15 * s)
    elif kind == "rotate_cw":
        p.setPen(QPen(c, 1.5 * s, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap, Qt.PenJoinStyle.RoundJoin))
        p.setBrush(Qt.BrushStyle.NoBrush)
        p.drawArc(QRectF(2.8 * s, 2.8 * s, 10.4 * s, 10.4 * s), 50 * 16, 265 * 16)
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(c)
        p.drawPolygon(QPolygonF([
            QPointF(12.8 * s, 2.4 * s),
            QPointF(13.8 * s, 6.6 * s),
            QPointF(9.6 * s, 5.6 * s),
        ]))
    elif kind == "crossfade":
        p.setPen(QPen(c, 1.55 * s, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap, Qt.PenJoinStyle.RoundJoin))
        p.setBrush(Qt.BrushStyle.NoBrush)
        path_a = QPainterPath(QPointF(2.0 * s, 12.6 * s))
        path_a.cubicTo(QPointF(6.8 * s, 12.6 * s), QPointF(9.2 * s, 3.4 * s), QPointF(14.0 * s, 3.4 * s))
        p.drawPath(path_a)
        c_dim = QColor(c.red(), c.green(), c.blue(), 175)
        p.setPen(QPen(c_dim, 1.45 * s, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap))
        path_b = QPainterPath(QPointF(2.0 * s, 3.4 * s))
        path_b.cubicTo(QPointF(6.8 * s, 3.4 * s), QPointF(9.2 * s, 12.6 * s), QPointF(14.0 * s, 12.6 * s))
        p.drawPath(path_b)
    elif kind == "fade_in":
        poly = QPolygonF([QPointF(2.2 * s, 12.8 * s), QPointF(13.8 * s, 3.2 * s), QPointF(13.8 * s, 12.8 * s)])
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QColor(c.red(), c.green(), c.blue(), 65))
        p.drawPolygon(poly)
        p.setPen(QPen(c, 1.6 * s, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap))
        p.drawLine(QPointF(2.2 * s, 12.8 * s), QPointF(13.8 * s, 3.2 * s))
    elif kind == "fade_out":
        poly = QPolygonF([QPointF(2.2 * s, 3.2 * s), QPointF(13.8 * s, 12.8 * s), QPointF(2.2 * s, 12.8 * s)])
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QColor(c.red(), c.green(), c.blue(), 65))
        p.drawPolygon(poly)
        p.setPen(QPen(c, 1.6 * s, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap))
        p.drawLine(QPointF(2.2 * s, 3.2 * s), QPointF(13.8 * s, 12.8 * s))
    elif kind == "hand_pan":
        p.setPen(QPen(c, 1.4 * s, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap, Qt.PenJoinStyle.RoundJoin))
        p.drawLine(QPointF(cx, 2.2 * s), QPointF(cx, 13.8 * s))
        p.drawLine(QPointF(2.2 * s, cy), QPointF(13.8 * s, cy))
        for ax, ay, bx, by, tx, ty in (
            (6.2, 4.0, 9.8, 4.0, 8.0, 1.8),
            (6.2, 12.0, 9.8, 12.0, 8.0, 14.2),
            (4.0, 6.2, 4.0, 9.8, 1.8, 8.0),
            (12.0, 6.2, 12.0, 9.8, 14.2, 8.0),
        ):
            p.drawPolyline(QPolygonF([QPointF(ax * s, ay * s), QPointF(tx * s, ty * s), QPointF(bx * s, by * s)]))
    elif kind in ("volume_on", "volume_off"):
        poly = QPolygonF([
            QPointF(2.2 * s, 6.0 * s),
            QPointF(5.2 * s, 6.0 * s),
            QPointF(8.6 * s, 3.0 * s),
            QPointF(8.6 * s, 13.0 * s),
            QPointF(5.2 * s, 10.0 * s),
            QPointF(2.2 * s, 10.0 * s),
        ])
        p.setPen(QPen(c, 1.3 * s, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap, Qt.PenJoinStyle.RoundJoin))
        p.setBrush(QColor(c.red(), c.green(), c.blue(), 80))
        p.drawPolygon(poly)
        p.setBrush(Qt.BrushStyle.NoBrush)
        if kind == "volume_on":
            p.setPen(QPen(c, 1.45 * s, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap))
            p.drawArc(QRectF(8.4 * s, 5.1 * s, 3.8 * s, 5.8 * s), -55 * 16, 110 * 16)
            p.drawArc(QRectF(9.6 * s, 3.2 * s, 5.0 * s, 9.6 * s), -55 * 16, 110 * 16)
        else:
            p.setPen(QPen(c, 1.7 * s, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap))
            p.drawLine(QPointF(10.6 * s, 5.6 * s), QPointF(14.2 * s, 10.4 * s))
            p.drawLine(QPointF(14.2 * s, 5.6 * s), QPointF(10.6 * s, 10.4 * s))
    else:
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(c)
        p.drawEllipse(QPointF(cx, cy), 4.0 * s, 4.0 * s)

    p.end()
    ico = QIcon(pix)
    _UI_ICON_CACHE[key] = ico
    return ico


def make_vector_pixmap(kind: str, size: int = 14, color: str = "#38bdf8") -> "QPixmap":
    """Returns a crisp high-DPI QPixmap for any vector icon kind (zero OS emojis)."""
    ico = make_ui_icon(kind, size=size, color=color)
    return ico.pixmap(size, size)
