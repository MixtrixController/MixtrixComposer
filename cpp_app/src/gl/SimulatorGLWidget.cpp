#include "SimulatorGLWidget.hpp"
#include <QPainter>
#include <QPainterPath>
#include <QMouseEvent>
#include <QWheelEvent>
#include <QRadialGradient>
#include <QConicalGradient>
#include <cmath>
#include <algorithm>

namespace Trisuka::GL {

static const int UMBRELLA_ROW_COUNTS[33] = {
    17, 21, 27, 33, 35, 37, 39, 41, 43, 45, 
    47, 49, 49, 51, 51, 51, 51, 51, 50, 51, 
    52, 50, 49, 47, 47, 45, 43, 40, 36, 34, 
    29, 23, 18
};

SimulatorGLWidget::SimulatorGLWidget(QWidget* parent)
    : QOpenGLWidget(parent) {
    setMinimumSize(320, 260);
    setMouseTracking(true);

    initUmbrellaGeometry();

    // 60 FPS Refresh Timer
    m_frameTimer = new QTimer(this);
    m_frameTimer->setInterval(16); // ~60 Hz
    connect(m_frameTimer, &QTimer::timeout, this, [this]() {
        m_animPhase += 0.04f;
        if (m_animPhase > 62.8318f) m_animPhase -= 62.8318f;
        update();
    });
    m_frameTimer->start();

    // Initial default test texture
    QImage testImg(52, 33, QImage::Format_RGB32);
    testImg.fill(Qt::black);
    m_canvasTexture = testImg;
    sampleLedColors();
}

void SimulatorGLWidget::setMode(SimulatorMode mode) {
    if (m_mode != mode) {
        m_mode = mode;
        emit modeChanged(mode);
        update();
    }
}

void SimulatorGLWidget::setUmbrellaMode(const QString& mode) {
    if (mode.toLower() == "linear") {
        setMode(SimulatorMode::Linear);
    } else {
        setMode(SimulatorMode::Dome);
    }
}

void SimulatorGLWidget::set3DMode(bool enabled) {
    if (m_is3DMode != enabled) {
        m_is3DMode = enabled;
        update();
    }
}

bool SimulatorGLWidget::toggle3DMode() {
    m_is3DMode = !m_is3DMode;
    update();
    return m_is3DMode;
}

void SimulatorGLWidget::setShowGuides(bool show) {
    if (m_showGuides != show) {
        m_showGuides = show;
        update();
    }
}

void SimulatorGLWidget::setDeviceType(const QString& type) {
    if (m_deviceType != type) {
        m_deviceType = type;
        update();
    }
}

void SimulatorGLWidget::setLeviwandMode(LeviwandMode mode) {
    if (m_leviwandMode != mode) {
        m_leviwandMode = mode;
        emit leviwandModeChanged(mode);
        update();
    }
}

void SimulatorGLWidget::setActiveDevice(bool active) {
    if (m_hasActiveDevice != active) {
        m_hasActiveDevice = active;
        update();
    }
}

void SimulatorGLWidget::setTrackName(const QString& name) {
    if (m_trackName != name) {
        m_trackName = name;
        update();
    }
}

void SimulatorGLWidget::setSampleImage(const QImage& img) {
    if (!img.isNull()) {
        if (m_deviceType == "LEVIWAND") {
            m_canvasTexture = img;
        } else {
            m_canvasTexture = img.scaled(52, 33, Qt::IgnoreAspectRatio, Qt::SmoothTransformation);
        }
        sampleLedColors();
        update();
    }
}

void SimulatorGLWidget::setMultiTracks(const std::vector<SimTrackData>& tracks) {
    m_multiTracks = tracks;
    for (auto& trk : m_multiTracks) {
        if (trk.deviceType == "UMBRELLA") {
            trk.ledColors.assign(1352, QColor(15, 18, 25));
            if (!trk.canvasImage.isNull() && !m_umbrellaLeds.empty()) {
                QImage scaled = trk.canvasImage.scaled(52, 33, Qt::IgnoreAspectRatio, Qt::SmoothTransformation);
                int imgW = scaled.width();
                int imgH = scaled.height();
                for (size_t i = 0; i < m_umbrellaLeds.size(); ++i) {
                    const auto& led = m_umbrellaLeds[i];
                    int px = std::clamp(static_cast<int>(led.u * imgW), 0, imgW - 1);
                    int py = std::clamp(static_cast<int>(led.v * imgH), 0, imgH - 1);
                    trk.ledColors[i] = scaled.pixelColor(px, py);
                }
            }
        }
    }
    update();
}

void SimulatorGLWidget::setPlayheadTime(double timeSec) {
    m_timeSec = timeSec;
    update();
}

void SimulatorGLWidget::resetCamera() {
    m_camYaw = 30.0f;
    m_camPitch = 28.0f;
    m_camZoom = 1.0f;
    update();
}

void SimulatorGLWidget::initUmbrellaGeometry() {
    m_umbrellaLeds.clear();
    m_umbrellaLeds.reserve(1352);

    const int totalRows = 33;
    const float maxCols = 52.0f;
    const float yStep = 2.0f / (totalRows - 1);

    for (int rowIdx = 0; rowIdx < totalRows; ++rowIdx) {
        int numLeds = UMBRELLA_ROW_COUNTS[rowIdx];
        float ny = -1.0f + rowIdx * yStep; // -1.0 (bottom rim) to +1.0 (top apex)
        float rowWidthRatio = numLeds / maxCols;
        float xStep = (numLeds > 1) ? ((2.0f * rowWidthRatio) / (numLeds - 1)) : 0.0f;
        float xStart = -rowWidthRatio;

        bool isOdd = (rowIdx % 2 == 1);
        bool isP2 = (rowIdx >= 23); // P1 = rows 0..22 (990 LEDs), P2 = rows 23..32 (362 LEDs)

        float normR = (totalRows - 1 - rowIdx) / static_cast<float>(totalRows - 1);
        float z3d = (1.0f - normR * normR) * 0.38f;

        for (int c = 0; c < numLeds; ++c) {
            int col = isOdd ? (numLeds - 1 - c) : c;
            float nx = xStart + col * xStep;

            float theta = (col / static_cast<float>(numLeds)) * 6.2831853f;
            float x3d = std::sin(theta) * normR;
            float y3d = std::cos(theta) * normR;

            float u = std::clamp((nx * 0.5f) + 0.5f, 0.0f, 1.0f);
            float v = std::clamp((totalRows - 1 - rowIdx) / static_cast<float>(totalRows - 1), 0.0f, 1.0f);

            int ribbonCol = rowIdx;
            int ribbonRow = c;
            int ribbonCount = numLeds;

            m_umbrellaLeds.push_back({ nx, ny, u, v, rowIdx, col, isP2, x3d, y3d, z3d, ribbonCol, ribbonRow, ribbonCount });
        }
    }
}

void SimulatorGLWidget::sampleLedColors() {
    m_ledColors.resize(m_umbrellaLeds.size());
    if (m_canvasTexture.isNull()) {
        std::fill(m_ledColors.begin(), m_ledColors.end(), QColor(0, 0, 0));
        return;
    }

    int w = m_canvasTexture.width();
    int h = m_canvasTexture.height();

    for (size_t i = 0; i < m_umbrellaLeds.size(); ++i) {
        int tx = std::clamp(static_cast<int>(std::round(m_umbrellaLeds[i].u * (w - 1))), 0, w - 1);
        int ty = std::clamp(static_cast<int>(std::round(m_umbrellaLeds[i].v * (h - 1))), 0, h - 1);
        m_ledColors[i] = m_canvasTexture.pixelColor(tx, ty);
    }
}

void SimulatorGLWidget::initializeGL() {
    initializeOpenGLFunctions();
    glClearColor(0.02f, 0.027f, 0.043f, 1.0f); // #05070b
    glEnable(GL_BLEND);
    glBlendFunc(GL_SRC_ALPHA, GL_ONE_MINUS_SRC_ALPHA);
}

void SimulatorGLWidget::resizeGL(int w, int h) {
    glViewport(0, 0, w, h);
}

void SimulatorGLWidget::paintGL() {
    glClear(GL_COLOR_BUFFER_BIT | GL_DEPTH_BUFFER_BIT);

    QPainter painter(this);
    painter.setRenderHint(QPainter::Antialiasing, true);
    painter.setRenderHint(QPainter::SmoothPixmapTransform, true);

    if (!m_hasActiveDevice && m_multiTracks.empty()) {
        painter.setPen(QColor(80, 95, 120));
        painter.setFont(QFont("Inter", 11, QFont::Medium));
        painter.drawText(
            0, 0, width(), height(),
            Qt::AlignCenter,
            "No active device in timeline\nAdd a device using '+ New Device'"
        );
        return;
    }

    if (m_multiTracks.size() > 1) {
        int numTracks = static_cast<int>(m_multiTracks.size());
        double slotW = static_cast<double>(width()) / numTracks;
        for (int i = 0; i < numTracks; ++i) {
            double vx = i * slotW;
            double vw = slotW;
            double vh = height();
            if (i > 0) {
                painter.setPen(QPen(QColor(31, 38, 55), 1));
                painter.drawLine(QPointF(vx, 15), QPointF(vx, vh - 25));
            }
            if (m_multiTracks[i].deviceType == "UMBRELLA") {
                renderUmbrellaSlot(painter, vx, 0, vw, vh, m_multiTracks[i]);
            } else {
                renderLeviwandSlot(painter, vx, 0, vw, vh, m_multiTracks[i]);
            }
        }

        if (m_is3DMode) {
            painter.setFont(QFont("Inter", 8, QFont::Bold));
            painter.setPen(QColor(0, 229, 255, 200));
            painter.drawText(
                12, 22,
                QString("✦ 3D ORBIT [Yaw: %1° Pitch: %2° Zoom: %3x] (Drag: Rotate | Wheel: Zoom | Dbl-click: Reset)")
                    .arg(static_cast<int>(m_camYaw))
                    .arg(static_cast<int>(m_camPitch))
                    .arg(m_camZoom, 0, 'f', 1)
            );
        }
        return;
    }

    if (m_deviceType == "LEVIWAND") {
        switch (m_leviwandMode) {
        case LeviwandMode::Orbit:
            renderLeviwandOrbit(painter);
            break;
        case LeviwandMode::Spinning:
            renderLeviwandSpin(painter);
            break;
        case LeviwandMode::Vertical:
            renderLeviwandVertical(painter);
            break;
        }
        return;
    }

    // UMBRELLA MODE ROUTING
    if (m_is3DMode) {
        renderUmbrella3DOrbit(painter);
    } else if (m_mode == SimulatorMode::Linear) {
        renderUmbrellaLinear(painter);
    } else {
        renderUmbrellaDome(painter);
    }
}

void SimulatorGLWidget::renderUmbrellaSlot(QPainter& p, double vx, double vy, double vw, double vh, const SimTrackData& track) {
    double cx = vx + vw / 2.0;
    double cy = vy + (vh - 35) / 2.0;
    double radius = std::min(vw * 0.44, (vh - 65) * 0.46);
    if (radius < 10) return;

    QRectF domeRect(cx - radius, cy - radius, radius * 2.0, radius * 2.0);

    if (track.isSelected) {
        p.setPen(QPen(QColor(0, 229, 255, 140), 2.0));
        p.setBrush(QColor(7, 10, 16));
        p.drawEllipse(domeRect.adjusted(-3, -3, 3, 3));
    }

    p.setPen(QPen(QColor(31, 38, 55), 1.5));
    p.setBrush(QColor(7, 10, 16));
    p.drawEllipse(domeRect);

    double scaleX = radius * 0.90;
    double scaleY = radius * 0.90;

    std::vector<QPointF> coords(m_umbrellaLeds.size());
    for (size_t i = 0; i < m_umbrellaLeds.size(); ++i) {
        double px = cx + m_umbrellaLeds[i].nx * scaleX;
        double py = cy - m_umbrellaLeds[i].ny * scaleY;
        coords[i] = QPointF(px, py);
    }

    if (m_showGuides && coords.size() >= 1352) {
        for (size_t i = 0; i < coords.size() - 1; ++i) {
            if (i == 989) continue;
            bool isP2 = (i >= 990);
            p.setPen(QPen(isP2 ? QColor(213, 0, 249, 56) : QColor(0, 229, 255, 46), 1.0));
            p.drawLine(coords[i], coords[i + 1]);
        }
    }

    p.setPen(Qt::NoPen);
    for (size_t i = 0; i < coords.size(); ++i) {
        bool isP2 = (i >= 990);
        p.setBrush(isP2 ? QColor(213, 0, 249, 46) : QColor(0, 229, 255, 46));
        p.drawEllipse(QRectF(coords[i].x() - 1.5, coords[i].y() - 1.5, 3.0, 3.0));
    }

    if (m_showGuides && coords.size() >= 991 && vw > 220) {
        p.setFont(QFont("Consolas", 8, QFont::Bold));
        p.setPen(QColor(0, 230, 118));
        p.drawText(static_cast<int>(coords[0].x() - 12), static_cast<int>(coords[0].y() + 16), "▶ P1 START");
        p.setPen(QColor(213, 0, 249));
        p.drawText(static_cast<int>(coords[990].x() - 75), static_cast<int>(coords[990].y() - 6), "▶ P2 START");
    }

    double dotRadius = std::max(2.0, std::clamp(radius / 38.0, 2.0, 3.5));
    double glowRadius = dotRadius * 2.0;

    for (size_t i = 0; i < coords.size(); ++i) {
        if (i < track.ledColors.size()) {
            const QColor& c = track.ledColors[i];
            if (c.red() > 4 || c.green() > 4 || c.blue() > 4) {
                double px = coords[i].x();
                double py = coords[i].y();

                p.setBrush(QColor(c.red(), c.green(), c.blue(), 75));
                p.drawEllipse(QRectF(px - glowRadius, py - glowRadius, glowRadius * 2.0, glowRadius * 2.0));

                int cr = std::min(255, c.red() + 50);
                int cg = std::min(255, c.green() + 50);
                int cb = std::min(255, c.blue() + 50);
                p.setBrush(QColor(cr, cg, cb, 255));
                p.drawEllipse(QRectF(px - dotRadius, py - dotRadius, dotRadius * 2.0, dotRadius * 2.0));
            }
        }
    }

    p.setFont(QFont("Inter", 9, QFont::DemiBold));
    p.setPen(track.isSelected ? QColor(0, 229, 255) : QColor(160, 180, 205));
    QString labelText = QString("● [Payung Dome] %1").arg(track.name);
    p.drawText(static_cast<int>(vx), static_cast<int>(vh - 16), static_cast<int>(vw), 18, Qt::AlignHCenter, labelText);
}

void SimulatorGLWidget::renderLeviwandSlot(QPainter& p, double vx, double vy, double vw, double vh, const SimTrackData& track) {
    QRectF boxRect(vx + 6, vy + 24, vw - 12, vh - 55);
    p.fillRect(boxRect, QColor(5, 7, 11));

    if (!track.canvasImage.isNull()) {
        p.drawImage(boxRect, track.canvasImage);
    }

    double scanX = boxRect.left() + std::fmod(m_timeSec * 60.0 * 2.0, boxRect.width());
    p.setPen(QPen(QColor(0, 229, 255, 200), 2.0));
    p.drawLine(QPointF(scanX, boxRect.top()), QPointF(scanX, boxRect.bottom()));

    p.setFont(QFont("Inter", 9, QFont::DemiBold));
    p.setPen(track.isSelected ? QColor(213, 0, 249) : QColor(160, 180, 205));
    QString labelText = QString("● [Leviwand POV] %1").arg(track.name);
    p.drawText(static_cast<int>(vx), static_cast<int>(vh - 16), static_cast<int>(vw), 18, Qt::AlignHCenter, labelText);
}

void SimulatorGLWidget::renderUmbrellaDome(QPainter& p) {
    double cx = width() / 2.0;
    double cy = (height() - 35) / 2.0;
    double radius = std::min(width() * 0.44, (height() - 65) * 0.46);
    if (radius < 10) return;

    QRectF domeRect(cx - radius, cy - radius, radius * 2.0, radius * 2.0);

    // 1. Dark circular canopy border & dark fill (matching Trisuka Pixel Studio #070a10)
    p.setPen(QPen(QColor(31, 38, 55), 1.5));
    p.setBrush(QColor(7, 10, 16));
    p.drawEllipse(domeRect);

    double scaleX = radius * 0.90;
    double scaleY = radius * 0.90;

    std::vector<QPointF> coords(m_umbrellaLeds.size());
    for (size_t i = 0; i < m_umbrellaLeds.size(); ++i) {
        double px = cx + m_umbrellaLeds[i].nx * scaleX;
        double py = cy - m_umbrellaLeds[i].ny * scaleY;
        coords[i] = QPointF(px, py);
    }

    // 2. Garis Jalur Kabel (Ring & Cable Guides)
    if (m_showGuides && coords.size() >= 1352) {
        for (size_t i = 0; i < coords.size() - 1; ++i) {
            if (i == 989) continue; // Skip jump across P1 to P2
            bool isP2 = (i >= 990);
            p.setPen(QPen(isP2 ? QColor(213, 0, 249, 56) : QColor(0, 229, 255, 46), 1.0));
            p.drawLine(coords[i], coords[i + 1]);
        }
    }

    // 3. Unlit dots for all 1,352 LEDs
    p.setPen(Qt::NoPen);
    for (size_t i = 0; i < coords.size(); ++i) {
        bool isP2 = (i >= 990);
        p.setBrush(isP2 ? QColor(213, 0, 249, 46) : QColor(0, 229, 255, 46));
        p.drawEllipse(QRectF(coords[i].x() - 1.5, coords[i].y() - 1.5, 3.0, 3.0));
    }

    // 4. Start indicator labels: ▶ P1 START (Baris 1) & ▶ P2 START (Baris 24)
    if (m_showGuides && coords.size() >= 991) {
        p.setFont(QFont("Consolas", 8, QFont::Bold));
        p.setPen(QColor(0, 230, 118)); // Green #00e676
        p.drawText(static_cast<int>(coords[0].x() - 12), static_cast<int>(coords[0].y() + 16), "▶ P1 START (Baris 1)");

        p.setPen(QColor(213, 0, 249)); // Purple #d500f9
        p.drawText(static_cast<int>(coords[990].x() - 125), static_cast<int>(coords[990].y() - 6), "▶ P2 START (Baris 24)");
    }

    // 5. Draw lit LEDs with realistic bloom glow & core (directly sampled from timeline!)
    double dotRadius = std::max(2.0, std::clamp(radius / 38.0, 2.2, 3.8));
    double glowRadius = dotRadius * 2.0;

    for (size_t i = 0; i < coords.size(); ++i) {
        if (i < m_ledColors.size()) {
            const QColor& c = m_ledColors[i];
            if (c.red() > 4 || c.green() > 4 || c.blue() > 4) {
                double px = coords[i].x();
                double py = coords[i].y();

                // Soft luminous glow
                p.setBrush(QColor(c.red(), c.green(), c.blue(), 75));
                p.drawEllipse(QRectF(px - glowRadius, py - glowRadius, glowRadius * 2.0, glowRadius * 2.0));

                // Bright inner core
                int cr = std::min(255, c.red() + 50);
                int cg = std::min(255, c.green() + 50);
                int cb = std::min(255, c.blue() + 50);
                p.setBrush(QColor(cr, cg, cb, 255));
                p.drawEllipse(QRectF(px - dotRadius, py - dotRadius, dotRadius * 2.0, dotRadius * 2.0));
            }
        }
    }

    // 6. Track name badge at bottom
    p.setFont(QFont("Inter", 9, QFont::DemiBold));
    p.setPen(QColor(0, 229, 255));
    QString labelText = QString("● [Payung Dome] %1").arg(m_trackName.isEmpty() ? "Payung 1" : m_trackName);
    p.drawText(0, height() - 12, width(), 18, Qt::AlignHCenter, labelText);
}

void SimulatorGLWidget::renderUmbrellaLinear(QPainter& p) {
    const int numCols = 33;
    const int maxLeds = 52;

    double marginX = 14.0;
    double marginY = 28.0;
    double availW = std::max(20.0, width() - marginX * 2);
    double availH = std::max(20.0, height() - marginY - 36.0);

    double colW = availW / static_cast<double>(numCols);
    double ledSpacing = availH / static_cast<double>(maxLeds);
    double dotR = std::max(1.0, std::clamp(std::min(colW, ledSpacing) * 0.42, 1.0, 3.0));
    double glowR = std::max(2.0, dotR * 1.8);

    // Header title indicator
    p.setFont(QFont("Inter", 8, QFont::Bold));
    p.setPen(QColor(0, 229, 255));
    p.drawText(static_cast<int>(marginX), static_cast<int>(18), "PAYUNG: 33 STRIP VERTICAL RIBBON (1.352 LEDs)");

    // 33 vertical guideline strips
    p.setPen(QPen(QColor(22, 28, 40), 1));
    for (int colI = 0; colI < 33; ++colI) {
        int count = UMBRELLA_ROW_COUNTS[colI];
        double cx = marginX + colI * colW + colW / 2.0;
        double ribH = count * ledSpacing;
        double startY = marginY + (availH - ribH) / 2.0;
        p.drawLine(QPointF(cx, startY), QPointF(cx, startY + ribH));
    }

    p.setPen(Qt::NoPen);
    for (size_t i = 0; i < m_umbrellaLeds.size(); ++i) {
        const auto& led = m_umbrellaLeds[i];
        double cx = marginX + led.ribbonCol * colW + colW / 2.0;
        double ribH = led.ribbonCount * ledSpacing;
        double startY = marginY + (availH - ribH) / 2.0;
        double cy = startY + led.ribbonRow * ledSpacing + ledSpacing / 2.0;

        if (i < m_ledColors.size()) {
            const QColor& c = m_ledColors[i];
            if (c.red() > 4 || c.green() > 4 || c.blue() > 4) {
                // Soft glow
                p.setBrush(QColor(c.red(), c.green(), c.blue(), 75));
                p.drawEllipse(QRectF(cx - glowR, cy - glowR, glowR * 2.0, glowR * 2.0));

                // Bright core
                int cr = std::min(255, c.red() + 55);
                int cg = std::min(255, c.green() + 55);
                int cb = std::min(255, c.blue() + 55);
                p.setBrush(QColor(cr, cg, cb, 255));
                p.drawEllipse(QRectF(cx - dotR, cy - dotR, dotR * 2.0, dotR * 2.0));
            } else {
                p.setBrush(QColor(18, 24, 34, 255));
                p.drawEllipse(QRectF(cx - 1.0, cy - 1.0, 2.0, 2.0));
            }
        }
    }

    p.setFont(QFont("Inter", 9, QFont::DemiBold));
    p.setPen(QColor(0, 229, 255));
    QString labelText = QString("● [Payung Linear] %1").arg(m_trackName.isEmpty() ? "Payung 1" : m_trackName);
    p.drawText(0, height() - 12, width(), 18, Qt::AlignHCenter, labelText);
}

void SimulatorGLWidget::renderUmbrella3DOrbit(QPainter& p) {
    float cx = width() / 2.0f;
    float cy = (height() - 35) / 2.0f;
    float R = std::min(width() * 0.40f, (height() - 65) * 0.42f) * m_camZoom;

    float yawRad = m_camYaw * 0.0174532925f;
    float pitchRad = m_camPitch * 0.0174532925f;
    float cosY = std::cos(yawRad);
    float sinY = std::sin(yawRad);
    float cosP = std::cos(pitchRad);
    float sinP = std::sin(pitchRad);
    float D = 750.0f;

    auto project3D = [&](float x, float y, float z, float& sx, float& sy, float& z2) {
        float x1 = x * cosY - y * sinY;
        float y1 = x * sinY + y * cosY;
        float z1 = z;
        float x2 = x1;
        float y2 = y1 * cosP - z1 * sinP;
        z2 = y1 * sinP + z1 * cosP;
        float persp = D / std::max(100.0f, D + z2);
        sx = cx + x2 * persp;
        sy = cy - y2 * persp;
    };

    // 1. Center handle shaft
    float ax, ay, az2, bx, by, bz2;
    project3D(0, 0, R * 0.38f, ax, ay, az2);
    project3D(0, 0, -R * 0.55f, bx, by, bz2);
    p.setPen(QPen(QColor(45, 60, 85, 180), 2));
    p.drawLine(QPointF(ax, ay), QPointF(bx, by));

    // 2. 16 3D rib curves from apex to rim
    p.setPen(QPen(QColor(24, 34, 52, 140), 1));
    const int numRibs = 16;
    for (int i = 0; i < numRibs; ++i) {
        float ang = (6.2831853f * i) / numRibs;
        float rx = std::cos(ang) * R;
        float ry = std::sin(ang) * R;
        QPointF prevPt;
        bool hasPrev = false;
        for (float t : {0.0f, 0.35f, 0.70f, 1.0f}) {
            float px = rx * t;
            float py = ry * t;
            float pz = (1.0f - t * t) * (R * 0.38f);
            float sx, sy, sz;
            project3D(px, py, pz, sx, sy, sz);
            QPointF currPt(sx, sy);
            if (hasPrev) {
                p.drawLine(prevPt, currPt);
            }
            prevPt = currPt;
            hasPrev = true;
        }
    }

    // 3. Project 1,352 LEDs and depth sort
    struct ProjLED {
        float sx, sy, sz;
        QColor color;
    };
    std::vector<ProjLED> projList;
    projList.reserve(m_umbrellaLeds.size());

    for (size_t i = 0; i < m_umbrellaLeds.size(); ++i) {
        const auto& led = m_umbrellaLeds[i];
        float sx, sy, sz;
        project3D(led.x3d * R, led.y3d * R, led.z3d * R, sx, sy, sz);
        QColor col = (i < m_ledColors.size()) ? m_ledColors[i] : QColor(0, 0, 0);
        projList.push_back({sx, sy, sz, col});
    }

    std::sort(projList.begin(), projList.end(), [](const ProjLED& a, const ProjLED& b) {
        return a.sz < b.sz; // Back to front
    });

    float dotBase = std::clamp(R / 38.0f, 1.4f, 3.2f);
    p.setPen(Qt::NoPen);

    for (const auto& pt : projList) {
        if (pt.color.red() > 4 || pt.color.green() > 4 || pt.color.blue() > 4) {
            // Glow
            p.setBrush(QColor(pt.color.red(), pt.color.green(), pt.color.blue(), 75));
            p.drawEllipse(QRectF(pt.sx - dotBase * 2.0f, pt.sy - dotBase * 2.0f, dotBase * 4.0f, dotBase * 4.0f));

            // Core
            int cr = std::min(255, pt.color.red() + 50);
            int cg = std::min(255, pt.color.green() + 50);
            int cb = std::min(255, pt.color.blue() + 50);
            p.setBrush(QColor(cr, cg, cb, 255));
            p.drawEllipse(QRectF(pt.sx - dotBase, pt.sy - dotBase, dotBase * 2.0f, dotBase * 2.0f));
        } else {
            p.setBrush(QColor(18, 24, 34, 255));
            p.drawEllipse(QRectF(pt.sx - 1.0f, pt.sy - 1.0f, 2.0f, 2.0f));
        }
    }

    // 3D HUD Badge matching Python 1:1
    p.setFont(QFont("Inter", 8, QFont::Bold));
    p.setPen(QColor(0, 229, 255, 200));
    p.drawText(12, 22, QString("✦ 3D ORBIT [Yaw: %1° Pitch: %2° Zoom: %3x] (Drag: Rotate | Wheel: Zoom | Dbl-click: Reset)")
        .arg(static_cast<int>(m_camYaw))
        .arg(static_cast<int>(m_camPitch))
        .arg(m_camZoom, 0, 'f', 1));
}

void SimulatorGLWidget::renderLeviwandOrbit(QPainter& p) {
    double w = width();
    double h = height();
    QRectF boxRect(0, 0, w, h);
    p.fillRect(boxRect, QColor(5, 7, 11));

    p.setFont(QFont("Inter", 8, QFont::Bold));
    p.setPen(QColor(0, 229, 255));
    p.drawText(14, 22, "LEVIWAND POV: ORBIT AROUND BODY");

    double gridLeft = 14.0;
    double gridTop = 32.0;
    double gridW = w - 28.0;
    double gridH = h - 68.0;
    if (gridW <= 0 || gridH <= 0) return;

    QRectF gridRect(gridLeft, gridTop, gridW, gridH);
    p.setPen(QPen(QColor(0, 229, 255, 30), 1.0));
    p.setBrush(QColor(8, 12, 18));
    p.drawRect(gridRect);

    double cursorFrac = std::fmod(m_timeSec * 0.5 + m_animPhase * 0.05, 1.0);
    if (cursorFrac < 0) cursorFrac += 1.0;

    if (!m_canvasTexture.isNull()) {
        p.save();
        p.setClipRect(gridRect);
        p.drawImage(gridRect, m_canvasTexture);

        p.setPen(QPen(QColor(0, 229, 255, 15), 1.0));
        for (double y = gridTop; y <= gridTop + gridH; y += 6.0) {
            p.drawLine(QPointF(gridLeft, y), QPointF(gridLeft + gridW, y));
        }
        p.restore();
    }

    double wandX = gridLeft + cursorFrac * gridW;
    double pivotY = gridTop + gridH / 2.0;

    p.setPen(QPen(QColor(0, 229, 255, 100), 1.0, Qt::DotLine));
    p.drawLine(QPointF(wandX, gridTop - 4), QPointF(wandX, pivotY));

    p.setPen(QPen(QColor(0, 229, 255, 70), 8.0));
    p.drawLine(QPointF(wandX, gridTop + 6), QPointF(wandX, gridTop + gridH - 6));

    p.setPen(QPen(QColor(220, 245, 255, 230), 2.5));
    p.drawLine(QPointF(wandX, gridTop + 6), QPointF(wandX, gridTop + gridH - 6));

    p.setPen(Qt::NoPen);
    p.setBrush(QColor(213, 0, 249, 220));
    p.drawEllipse(QRectF(wandX - 4, gridTop + 4, 8, 8));

    p.setBrush(QColor(0, 230, 118, 220));
    p.drawEllipse(QRectF(wandX - 4, gridTop + gridH - 12, 8, 8));

    p.setBrush(QColor(255, 255, 255, 250));
    p.drawEllipse(QRectF(wandX - 2.5, pivotY - 2.5, 5, 5));

    p.setFont(QFont("Inter", 9, QFont::Bold));
    p.setPen(QColor(0, 229, 255));
    p.drawText(0, height() - 26, width(), 20, Qt::AlignCenter, "● 58 Leviwand POV [Orbit Active]");
}

void SimulatorGLWidget::renderLeviwandSpin(QPainter& p) {
    double w = width();
    double h = height();
    QRectF boxRect(0, 0, w, h);
    p.fillRect(boxRect, QColor(5, 7, 11));

    p.setFont(QFont("Inter", 8, QFont::Bold));
    p.setPen(QColor(192, 132, 252));
    p.drawText(14, 22, "LEVIWAND POV: SPINNING PROP / FAN (360°)");

    double cx = w / 2.0;
    double cy = h / 2.0 - 4.0;
    double maxRadius = std::min(w * 0.40, (h - 50) * 0.44);
    if (maxRadius <= 0) return;

    p.setBrush(Qt::NoBrush);
    p.setPen(QPen(QColor(213, 0, 249, 45), 1.0, Qt::DashLine));
    p.drawEllipse(QRectF(cx - maxRadius, cy - maxRadius, maxRadius * 2, maxRadius * 2));

    double spinAngle = std::fmod(m_timeSec * 4.0 + m_animPhase * 0.5, 6.2831853);
    QRectF discRect(cx - maxRadius, cy - maxRadius, maxRadius * 2, maxRadius * 2);

    if (!m_canvasTexture.isNull()) {
        p.save();
        QPainterPath clip;
        clip.addEllipse(discRect);
        p.setClipPath(clip);
        p.drawImage(discRect, m_canvasTexture);

        QConicalGradient blurGrad(cx, cy, spinAngle * 180.0 / 3.14159265);
        blurGrad.setColorAt(0.0, QColor(0, 229, 255, 120));
        blurGrad.setColorAt(0.4, QColor(213, 0, 249, 60));
        blurGrad.setColorAt(1.0, QColor(0, 0, 0, 180));
        p.setBrush(blurGrad);
        p.setPen(Qt::NoPen);
        p.drawEllipse(discRect);
        p.restore();
    }

    double sinRod = std::sin(spinAngle);
    double cosRod = std::cos(spinAngle);

    QPointF tip(cx - maxRadius * sinRod, cy - maxRadius * cosRod);
    QPointF chip(cx + maxRadius * sinRod, cy + maxRadius * cosRod);

    p.setPen(QPen(QColor(0, 229, 255, 60), 7.0));
    p.drawLine(tip, chip);

    p.setPen(QPen(QColor(220, 245, 255, 230), 2.5));
    p.drawLine(tip, chip);

    p.setPen(Qt::NoPen);
    p.setBrush(QColor(213, 0, 249, 240));
    p.drawEllipse(QRectF(tip.x() - 4.5, tip.y() - 4.5, 9, 9));

    p.setBrush(QColor(0, 230, 118, 240));
    p.drawEllipse(QRectF(chip.x() - 4.5, chip.y() - 4.5, 9, 9));

    p.setBrush(QColor(255, 255, 255, 250));
    p.drawEllipse(QRectF(cx - 3, cy - 3, 6, 6));

    p.setFont(QFont("Inter", 9, QFont::Bold));
    p.setPen(QColor(192, 132, 252));
    p.drawText(0, height() - 26, width(), 20, Qt::AlignCenter, "● 58 Leviwand POV [Spinning Active]");
}

void SimulatorGLWidget::renderLeviwandVertical(QPainter& p) {
    double w = width();
    double h = height();
    QRectF boxRect(0, 0, w, h);
    p.fillRect(boxRect, QColor(5, 7, 11));

    p.setFont(QFont("Inter", 8, QFont::Bold));
    p.setPen(QColor(0, 230, 118));
    p.drawText(14, 22, "LEVIWAND POV: VERTICAL WAND (58 LEDs)");

    double cx = w / 2.0;
    double cy = (h - 26) / 2.0;
    double wandHeight = std::min(w * 1.2, (h - 70) * 0.90);
    double yStart = cy - wandHeight / 2.0;
    double yStep = wandHeight / 57.0;

    p.setPen(QPen(QColor(30, 38, 55), 2.5));
    p.drawLine(QPointF(cx, yStart - 4), QPointF(cx, yStart + wandHeight + 4));

    p.setPen(Qt::NoPen);
    for (int i = 0; i < 58; ++i) {
        double py = yStart + i * yStep;
        int r = 25, g = 25, b = 25;

        if (!m_canvasTexture.isNull()) {
            int texY = std::clamp(static_cast<int>(i * m_canvasTexture.height() / 58.0), 0, m_canvasTexture.height() - 1);
            int texX = 0;
            if (m_canvasTexture.width() > 1) {
                texX = std::clamp(static_cast<int>(std::fmod(m_timeSec * 60.0, m_canvasTexture.width())), 0, m_canvasTexture.width() - 1);
            }
            QColor c = m_canvasTexture.pixelColor(texX, texY);
            r = c.red();
            g = c.green();
            b = c.blue();
        }

        // Bloom
        p.setBrush(QColor(r, g, b, 70));
        p.drawEllipse(QRectF(cx - 5.0, py - 5.0, 10.0, 10.0));

        // Core
        p.setBrush(QColor(std::min(255, r + 50), std::min(255, g + 50), std::min(255, b + 50), 240));
        p.drawEllipse(QRectF(cx - 2.0, py - 2.0, 4.0, 4.0));
    }

    p.setBrush(QColor(213, 0, 249, 240));
    p.drawEllipse(QRectF(cx - 5, yStart - 8, 10, 10));

    p.setBrush(QColor(0, 230, 118, 240));
    p.drawEllipse(QRectF(cx - 5, yStart + wandHeight + 2, 10, 10));

    p.setFont(QFont("Inter", 9, QFont::Bold));
    p.setPen(QColor(0, 230, 118));
    p.drawText(0, height() - 26, width(), 20, Qt::AlignCenter, "● 58 Leviwand POV [Vertical Active]");
}

void SimulatorGLWidget::mousePressEvent(QMouseEvent* event) {
    if (m_is3DMode && event->button() == Qt::LeftButton) {
        m_isDragging = true;
        m_lastMousePos = event->pos();
        setCursor(Qt::ClosedHandCursor);
        event->accept();
        return;
    }
    QOpenGLWidget::mousePressEvent(event);
}

void SimulatorGLWidget::mouseMoveEvent(QMouseEvent* event) {
    if (m_is3DMode && m_isDragging && (event->buttons() & Qt::LeftButton)) {
        QPoint delta = event->pos() - m_lastMousePos;
        m_lastMousePos = event->pos();

        m_camYaw = std::fmod(m_camYaw + delta.x() * 0.7f, 360.0f);
        m_camPitch = std::clamp(m_camPitch + delta.y() * 0.7f, -85.0f, 85.0f);

        update();
        event->accept();
        return;
    }
    QOpenGLWidget::mouseMoveEvent(event);
}

void SimulatorGLWidget::mouseReleaseEvent(QMouseEvent* event) {
    if (m_isDragging && event->button() == Qt::LeftButton) {
        m_isDragging = false;
        setCursor(Qt::ArrowCursor);
        event->accept();
        return;
    }
    QOpenGLWidget::mouseReleaseEvent(event);
}

void SimulatorGLWidget::wheelEvent(QWheelEvent* event) {
    if (m_is3DMode) {
        int delta = event->angleDelta().y();
        if (delta > 0) {
            m_camZoom = std::min(2.5f, m_camZoom * 1.1f);
        } else if (delta < 0) {
            m_camZoom = std::max(0.4f, m_camZoom * 0.9f);
        }
        update();
        event->accept();
        return;
    }
    QOpenGLWidget::wheelEvent(event);
}

void SimulatorGLWidget::mouseDoubleClickEvent(QMouseEvent* event) {
    if (m_is3DMode) {
        resetCamera();
        event->accept();
        return;
    }
    QOpenGLWidget::mouseDoubleClickEvent(event);
}

} // namespace Trisuka::GL
