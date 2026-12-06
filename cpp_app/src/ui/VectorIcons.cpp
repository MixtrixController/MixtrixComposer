#include "VectorIcons.hpp"
#include <QPainter>
#include <QPainterPath>
#include <QPolygonF>
#include <cmath>

namespace Trisuka::UI {

VectorButton::VectorButton(IconType type, QWidget* parent, int size, const QString& tooltip)
    : QPushButton(parent), m_type(type), m_size(size) {
    setFixedSize(size, size);
    if (!tooltip.isEmpty()) setToolTip(tooltip);
    setCursor(Qt::PointingHandCursor);
}

void VectorButton::setIconType(IconType type) {
    m_type = type;
    update();
}

void VectorButton::paintEvent(QPaintEvent* event) {
    Q_UNUSED(event);
    QPainter p(this);
    p.setRenderHint(QPainter::Antialiasing, true);

    double w = width();
    double h = height();
    QRectF rect(0.5, 0.5, w - 1.0, h - 1.0);

    QColor baseBg, baseBorder, iconColor;

    switch (m_type) {
    case IconType::Play:
        baseBg = QColor(8, 32, 20);
        baseBorder = QColor(18, 70, 42);
        iconColor = QColor(0, 230, 118);
        break;
    case IconType::Pause:
        baseBg = QColor(8, 26, 38);
        baseBorder = QColor(16, 56, 80);
        iconColor = QColor(0, 229, 255);
        break;
    case IconType::Stop:
        baseBg = QColor(36, 12, 18);
        baseBorder = QColor(80, 24, 36);
        iconColor = QColor(255, 82, 82);
        break;
    case IconType::CloseX:
        baseBg = QColor(28, 14, 20);
        baseBorder = QColor(64, 24, 34);
        iconColor = QColor(255, 90, 110);
        break;
    default:
        baseBg = QColor(22, 28, 40);
        baseBorder = QColor(37, 46, 66);
        iconColor = QColor(200, 215, 235);
        break;
    }

    bool btnDown = this->isDown();
    bool isChk = this->isChecked();

    if (btnDown || isChk) {
        p.setBrush(QColor(0, 229, 255, 60));
        p.setPen(QPen(QColor(0, 229, 255), 1));
        iconColor = btnDown ? QColor(255, 255, 255) : QColor(0, 229, 255);
    } else if (underMouse()) {
        p.setBrush(QColor(32, 42, 60));
        p.setPen(QPen(QColor(0, 229, 255, 220), 1));
        iconColor = QColor(255, 255, 255);
    } else {
        p.setBrush(baseBg);
        p.setPen(QPen(baseBorder, 1));
    }

    p.drawRoundedRect(rect, 6, 6);

    double cx = w / 2.0;
    double cy = h / 2.0;

    switch (m_type) {
    case IconType::Play: {
        QPolygonF poly;
        poly << QPointF(cx - 4.5, cy - 6.5)
             << QPointF(cx + 6.5, cy)
             << QPointF(cx - 4.5, cy + 6.5);
        p.setBrush(iconColor);
        p.setPen(Qt::NoPen);
        p.drawPolygon(poly);
        break;
    }
    case IconType::Pause: {
        p.setBrush(iconColor);
        p.setPen(Qt::NoPen);
        p.drawRoundedRect(QRectF(cx - 5.5, cy - 6.5, 3.5, 13), 1, 1);
        p.drawRoundedRect(QRectF(cx + 2.0, cy - 6.5, 3.5, 13), 1, 1);
        break;
    }
    case IconType::Stop: {
        p.setBrush(iconColor);
        p.setPen(Qt::NoPen);
        p.drawRoundedRect(QRectF(cx - 5.5, cy - 5.5, 11, 11), 1.5, 1.5);
        break;
    }
    case IconType::Loop: {
        p.setPen(QPen(iconColor, 2.0, Qt::SolidLine, Qt::RoundCap, Qt::RoundJoin));
        p.setBrush(Qt::NoBrush);
        p.drawArc(QRectF(cx - 6.5, cy - 6.5, 13, 13), 30 * 16, 120 * 16);
        p.drawArc(QRectF(cx - 6.5, cy - 6.5, 13, 13), 210 * 16, 120 * 16);

        QPolygonF a1;
        a1 << QPointF(cx + 3, cy - 8) << QPointF(cx + 7, cy - 5) << QPointF(cx + 2.5, cy - 3.5);
        QPolygonF a2;
        a2 << QPointF(cx - 3, cy + 8) << QPointF(cx - 7, cy + 5) << QPointF(cx - 2.5, cy + 3.5);
        p.setBrush(iconColor);
        p.setPen(Qt::NoPen);
        p.drawPolygon(a1);
        p.drawPolygon(a2);
        break;
    }
    case IconType::Undo: {
        p.setPen(QPen(iconColor, 2.4, Qt::SolidLine, Qt::RoundCap, Qt::RoundJoin));
        p.setBrush(Qt::NoBrush);
        QPainterPath path;
        path.arcMoveTo(QRectF(cx - 7, cy - 6, 14, 13), 20);
        path.arcTo(QRectF(cx - 7, cy - 6, 14, 13), 20, 180);
        p.drawPath(path);

        QPolygonF arrow;
        arrow << QPointF(cx - 8, cy + 3.5) << QPointF(cx - 3, cy - 0.5) << QPointF(cx - 3, cy + 7.5);
        p.setBrush(iconColor);
        p.setPen(Qt::NoPen);
        p.drawPolygon(arrow);
        break;
    }
    case IconType::Redo: {
        p.setPen(QPen(iconColor, 2.4, Qt::SolidLine, Qt::RoundCap, Qt::RoundJoin));
        p.setBrush(Qt::NoBrush);
        QPainterPath path;
        path.arcMoveTo(QRectF(cx - 7, cy - 6, 14, 13), 160);
        path.arcTo(QRectF(cx - 7, cy - 6, 14, 13), 160, -180);
        p.drawPath(path);

        QPolygonF arrow;
        arrow << QPointF(cx + 8, cy + 3.5) << QPointF(cx + 3, cy - 0.5) << QPointF(cx + 3, cy + 7.5);
        p.setBrush(iconColor);
        p.setPen(Qt::NoPen);
        p.drawPolygon(arrow);
        break;
    }
    case IconType::ZoomIn: {
        p.setPen(QPen(iconColor, 1.8));
        p.setBrush(Qt::NoBrush);
        p.drawEllipse(QPointF(cx - 2, cy - 2), 6, 6);
        p.drawLine(QPointF(cx + 3, cy + 3), QPointF(cx + 7.5, cy + 7.5));
        p.drawLine(QPointF(cx - 4.5, cy - 2), QPointF(cx + 0.5, cy - 2));
        p.drawLine(QPointF(cx - 2, cy - 4.5), QPointF(cx - 2, cy + 0.5));
        break;
    }
    case IconType::ZoomOut: {
        p.setPen(QPen(iconColor, 1.8));
        p.setBrush(Qt::NoBrush);
        p.drawEllipse(QPointF(cx - 2, cy - 2), 6, 6);
        p.drawLine(QPointF(cx + 3, cy + 3), QPointF(cx + 7.5, cy + 7.5));
        p.drawLine(QPointF(cx - 4.5, cy - 2), QPointF(cx + 0.5, cy - 2));
        break;
    }
    case IconType::ImportMedia: {
        p.setPen(QPen(iconColor, 1.8, Qt::SolidLine, Qt::RoundCap, Qt::RoundJoin));
        p.setBrush(Qt::NoBrush);
        p.drawRoundedRect(QRectF(cx - 7, cy - 6, 14, 12), 2, 2);

        QPolygonF poly;
        poly << QPointF(cx - 5, cy + 3)
             << QPointF(cx - 1, cy - 1)
             << QPointF(cx + 2, cy + 1)
             << QPointF(cx + 5, cy + 3);
        p.drawPolyline(poly);

        p.setPen(QPen(QColor(0, 229, 255), 2, Qt::SolidLine, Qt::RoundCap));
        p.drawLine(QPointF(cx + 4, cy - 3), QPointF(cx + 4, cy + 1));
        p.drawLine(QPointF(cx + 2, cy - 1), QPointF(cx + 6, cy - 1));
        break;
    }
    case IconType::CloseX: {
        p.setPen(QPen(iconColor, 2.0, Qt::SolidLine, Qt::RoundCap));
        double sz = 4.5;
        p.drawLine(QPointF(cx - sz, cy - sz), QPointF(cx + sz, cy + sz));
        p.drawLine(QPointF(cx - sz, cy + sz), QPointF(cx + sz, cy - sz));
        break;
    }
    }
}

// Sun Brightness Icon
SunBrightnessIcon::SunBrightnessIcon(QWidget* parent, int size)
    : QWidget(parent), m_size(size) {
    setFixedSize(size, size);
}

void SunBrightnessIcon::paintEvent(QPaintEvent* event) {
    Q_UNUSED(event);
    QPainter p(this);
    p.setRenderHint(QPainter::Antialiasing, true);

    double cx = width() / 2.0;
    double cy = height() / 2.0;
    double r = 4.2;

    p.setBrush(QColor(0, 229, 255));
    p.setPen(Qt::NoPen);
    p.drawEllipse(QPointF(cx, cy), r, r);

    p.setPen(QPen(QColor(0, 229, 255), 1.6, Qt::SolidLine, Qt::RoundCap));
    for (int i = 0; i < 8; ++i) {
        double ang = i * (6.2831853 / 8.0);
        double x1 = cx + std::cos(ang) * 6.5;
        double y1 = cy + std::sin(ang) * 6.5;
        double x2 = cx + std::cos(ang) * 9.5;
        double y2 = cy + std::sin(ang) * 9.5;
        p.drawLine(QPointF(x1, y1), QPointF(x2, y2));
    }
}

// Magnet Icon Widget
MagnetIconWidget::MagnetIconWidget(QWidget* parent, int size)
    : QWidget(parent), m_size(size) {
    setFixedSize(size, size);
}

void MagnetIconWidget::paintEvent(QPaintEvent* event) {
    Q_UNUSED(event);
    QPainter p(this);
    p.setRenderHint(QPainter::Antialiasing, true);

    double cx = width() / 2.0;
    double cy = height() / 2.0;

    // Horseshoe magnet
    p.setPen(QPen(QColor(0, 229, 255), 2.5, Qt::SolidLine, Qt::FlatCap));
    p.setBrush(Qt::NoBrush);
    QPainterPath path;
    path.arcMoveTo(QRectF(cx - 6, cy - 6, 12, 12), 0);
    path.arcTo(QRectF(cx - 6, cy - 6, 12, 12), 0, 180);
    p.drawPath(path);

    p.drawLine(QPointF(cx - 6, cy), QPointF(cx - 6, cy + 4));
    p.drawLine(QPointF(cx + 6, cy), QPointF(cx + 6, cy + 4));

    // Silver poles
    p.setPen(QPen(QColor(255, 255, 255), 2.5, Qt::SolidLine, Qt::FlatCap));
    p.drawLine(QPointF(cx - 6, cy + 4), QPointF(cx - 6, cy + 6.5));
    p.drawLine(QPointF(cx + 6, cy + 4), QPointF(cx + 6, cy + 6.5));
}

} // namespace Trisuka::UI
