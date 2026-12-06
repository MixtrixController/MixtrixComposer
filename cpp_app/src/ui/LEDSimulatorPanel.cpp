#include "LEDSimulatorPanel.hpp"
#include <QVBoxLayout>
#include <QHBoxLayout>

namespace Trisuka::UI {

LEDSimulatorPanel::LEDSimulatorPanel(QWidget* parent) : QFrame(parent) {
    setObjectName("simulatorPanel");
    setupUI();
}

void LEDSimulatorPanel::setPlayheadTime(double timeSec) {
    if (m_glWidget) {
        m_glWidget->setPlayheadTime(timeSec);
    }
}

void LEDSimulatorPanel::setSampleImage(const QImage& img) {
    if (m_glWidget) {
        m_glWidget->setSampleImage(img);
    }
}

void LEDSimulatorPanel::setActiveDevice(bool active) {
    if (m_stackWidget) {
        m_stackWidget->setCurrentIndex(active ? 1 : 0);
    }
    if (m_glWidget) {
        m_glWidget->setActiveDevice(active);
    }
}

void LEDSimulatorPanel::setTrackName(const QString& name) {
    if (m_glWidget) {
        m_glWidget->setTrackName(name);
    }
}

void LEDSimulatorPanel::setVideoChecked(bool checked) {
    if (m_chkVideo) {
        m_chkVideo->blockSignals(true);
        m_chkVideo->setChecked(checked);
        m_chkVideo->blockSignals(false);
    }
}

void LEDSimulatorPanel::setDeviceType(const QString& type) {
    bool isLeviwand = (type.toUpper() == "LEVIWAND");
    if (m_leviwandModeContainer) {
        m_leviwandModeContainer->setVisible(isLeviwand);
    }
    if (m_umbrellaModeContainer) {
        m_umbrellaModeContainer->setVisible(!isLeviwand);
    }
    if (m_glWidget) {
        m_glWidget->setDeviceType(isLeviwand ? "LEVIWAND" : "UMBRELLA");
    }
}

void LEDSimulatorPanel::setupUI() {
    auto* mainLayout = new QVBoxLayout(this);
    mainLayout->setContentsMargins(6, 6, 6, 6);
    mainLayout->setSpacing(4);

    const char* modeBtnStyle = R"(
        QPushButton {
            background-color: #121824;
            color: #8da4be;
            border: 1px solid #1f2a3c;
            border-radius: 4px;
            padding: 3px 8px;
            font-size: 11px;
            font-weight: 500;
        }
        QPushButton:hover {
            color: #ffffff;
            border-color: #00e5ff;
        }
        QPushButton:checked {
            background-color: #00e5ff;
            color: #05070b;
            border-color: #00e5ff;
            font-weight: bold;
        }
    )";

    // Top Header Row
    auto* headerRow = new QHBoxLayout();
    headerRow->setContentsMargins(4, 2, 4, 2);
    headerRow->setSpacing(6);

    // 1. UMBRELLA MODE CONTAINER (Dome, Linear, Garis Jalur Kabel, P1/P2 Legends)
    m_umbrellaModeContainer = new QWidget(this);
    auto* umbLay = new QHBoxLayout(m_umbrellaModeContainer);
    umbLay->setContentsMargins(0, 0, 0, 0);
    umbLay->setSpacing(6);

    m_btnDome = new QPushButton("Dome", m_umbrellaModeContainer);
    m_btnDome->setCheckable(true);
    m_btnDome->setChecked(true);
    m_btnDome->setStyleSheet(modeBtnStyle);
    m_btnDome->setCursor(Qt::PointingHandCursor);
    m_btnDome->setToolTip("Tampilan kubah fisik melingkar 1.352 titik LED");
    umbLay->addWidget(m_btnDome);

    m_btnLinear = new QPushButton("Linear", m_umbrellaModeContainer);
    m_btnLinear->setCheckable(true);
    m_btnLinear->setStyleSheet(modeBtnStyle);
    m_btnLinear->setCursor(Qt::PointingHandCursor);
    m_btnLinear->setToolTip("Tampilan pita matriks 33 strip vertikal proporsional");
    umbLay->addWidget(m_btnLinear);

    m_chkGuides = new QCheckBox("Garis Jalur Kabel", m_umbrellaModeContainer);
    m_chkGuides->setChecked(true);
    m_chkGuides->setStyleSheet(R"(
        QCheckBox {
            color: #8da4be;
            font-size: 10px;
            font-family: 'JetBrains Mono', Consolas, monospace;
        }
        QCheckBox:hover { color: #ffffff; }
        QCheckBox::indicator:checked { background-color: #00e5ff; border: 1px solid #00e5ff; }
    )");
    umbLay->addWidget(m_chkGuides);

    m_lblLegendP1 = new QLabel("<span style='color:#00e5ff;'>●</span> P1 (1-23)", m_umbrellaModeContainer);
    m_lblLegendP1->setStyleSheet("color: #8da4be; font-size: 10px; font-family: monospace;");
    umbLay->addWidget(m_lblLegendP1);

    m_lblLegendP2 = new QLabel("<span style='color:#d500f9;'>●</span> P2 (24-33)", m_umbrellaModeContainer);
    m_lblLegendP2->setStyleSheet("color: #8da4be; font-size: 10px; font-family: monospace;");
    umbLay->addWidget(m_lblLegendP2);

    headerRow->addWidget(m_umbrellaModeContainer);

    // 2. LEVIWAND MODE CONTAINER (Orbit, Spinning, Vertical)
    m_leviwandModeContainer = new QWidget(this);
    auto* lwLay = new QHBoxLayout(m_leviwandModeContainer);
    lwLay->setContentsMargins(0, 0, 0, 0);
    lwLay->setSpacing(6);

    m_btnOrbit = new QPushButton("Orbit", m_leviwandModeContainer);
    m_btnOrbit->setCheckable(true);
    m_btnOrbit->setChecked(true);
    m_btnOrbit->setStyleSheet(modeBtnStyle);
    m_btnOrbit->setCursor(Qt::PointingHandCursor);
    m_btnOrbit->setToolTip("Paket A: Simulasi sapuan silinder POV 120x58 mengitari tubuh penari");
    lwLay->addWidget(m_btnOrbit);

    m_btnSpin = new QPushButton("Spinning", m_leviwandModeContainer);
    m_btnSpin->setCheckable(true);
    m_btnSpin->setStyleSheet(modeBtnStyle);
    m_btnSpin->setCursor(Qt::PointingHandCursor);
    m_btnSpin->setToolTip("Paket B: Simulasi kipas/baling-baling POV putar 360°");
    lwLay->addWidget(m_btnSpin);

    m_btnVertical = new QPushButton("Vertical", m_leviwandModeContainer);
    m_btnVertical->setCheckable(true);
    m_btnVertical->setStyleSheet(modeBtnStyle);
    m_btnVertical->setCursor(Qt::PointingHandCursor);
    m_btnVertical->setToolTip("Garis tongkat vertikal 58 LED dengan luminous glow");
    lwLay->addWidget(m_btnVertical);

    m_leviwandModeContainer->setVisible(false);
    headerRow->addWidget(m_leviwandModeContainer);

    headerRow->addStretch();

    // 3. UNIVERSAL 3D ORBIT BUTTON
    m_btn3DOrbit = new QPushButton("🌐 3D Orbit", this);
    m_btn3DOrbit->setCheckable(true);
    m_btn3DOrbit->setStyleSheet(modeBtnStyle);
    m_btn3DOrbit->setCursor(Qt::PointingHandCursor);
    m_btn3DOrbit->setToolTip("Mode 3D Interaktif Orbit (Bisa diputar dengan drag mouse & zoom dengan wheel)");
    headerRow->addWidget(m_btn3DOrbit);

    mainLayout->addLayout(headerRow);

    // Stacked Viewport: Page 0 = Empty State matching 1:1 screenshot, Page 1 = 60 FPS GL Widget
    m_stackWidget = new QStackedWidget(this);
    m_stackWidget->setStyleSheet("background-color: #05070b; border: none;");

    m_emptyLabel = new QLabel("No active device in timeline\nAdd a device using '+ New Device'", this);
    m_emptyLabel->setAlignment(Qt::AlignCenter);
    m_emptyLabel->setStyleSheet(R"(
        QLabel {
            color: #505f78;
            font-family: 'Inter', 'Segoe UI', sans-serif;
            font-size: 11pt;
            font-weight: 500;
            background-color: #05070b;
        }
    )");
    m_stackWidget->addWidget(m_emptyLabel);

    // Hardware-accelerated OpenGL Simulator
    m_glWidget = new GL::SimulatorGLWidget(this);
    m_stackWidget->addWidget(m_glWidget);

    m_stackWidget->setCurrentIndex(1); // Show simulator directly when device exists
    mainLayout->addWidget(m_stackWidget, 1);

    // Bottom row: Video checkbox matching 1:1 screenshot
    auto* bottomRow = new QHBoxLayout();
    bottomRow->setContentsMargins(4, 0, 4, 0);
    bottomRow->addStretch();

    m_chkVideo = new QCheckBox("Video:", this);
    m_chkVideo->setLayoutDirection(Qt::RightToLeft);
    m_chkVideo->setStyleSheet("QCheckBox { color: #8da4be; font-size: 11px; font-weight: bold; } QCheckBox:hover { color: #00e5ff; }");
    bottomRow->addWidget(m_chkVideo);
    mainLayout->addLayout(bottomRow);

    // Mode connections
    connect(m_btnDome, &QPushButton::clicked, this, [this]() {
        m_btnDome->setChecked(true);
        m_btnLinear->setChecked(false);
        m_glWidget->setMode(GL::SimulatorMode::Dome);
        if (m_glWidget->is3DMode()) {
            m_glWidget->set3DMode(false);
            m_btn3DOrbit->setChecked(false);
        }
        emit modeChanged(GL::SimulatorMode::Dome);
    });

    connect(m_btnLinear, &QPushButton::clicked, this, [this]() {
        m_btnDome->setChecked(false);
        m_btnLinear->setChecked(true);
        m_glWidget->setMode(GL::SimulatorMode::Linear);
        if (m_glWidget->is3DMode()) {
            m_glWidget->set3DMode(false);
            m_btn3DOrbit->setChecked(false);
        }
        emit modeChanged(GL::SimulatorMode::Linear);
    });

    connect(m_chkGuides, &QCheckBox::toggled, this, [this](bool checked) {
        m_glWidget->setShowGuides(checked);
    });

    connect(m_btn3DOrbit, &QPushButton::clicked, this, [this]() {
        bool is3D = m_glWidget->toggle3DMode();
        m_btn3DOrbit->setChecked(is3D);
        if (is3D) {
            emit modeChanged(GL::SimulatorMode::Orbit3D);
        } else {
            emit modeChanged(m_glWidget->mode());
        }
    });

    connect(m_btnOrbit, &QPushButton::clicked, this, [this]() {
        m_btnOrbit->setChecked(true);
        m_btnSpin->setChecked(false);
        m_btnVertical->setChecked(false);
        m_glWidget->setLeviwandMode(GL::LeviwandMode::Orbit);
        if (m_glWidget->is3DMode()) {
            m_glWidget->set3DMode(false);
            m_btn3DOrbit->setChecked(false);
        }
    });

    connect(m_btnSpin, &QPushButton::clicked, this, [this]() {
        m_btnOrbit->setChecked(false);
        m_btnSpin->setChecked(true);
        m_btnVertical->setChecked(false);
        m_glWidget->setLeviwandMode(GL::LeviwandMode::Spinning);
        if (m_glWidget->is3DMode()) {
            m_glWidget->set3DMode(false);
            m_btn3DOrbit->setChecked(false);
        }
    });

    connect(m_btnVertical, &QPushButton::clicked, this, [this]() {
        m_btnOrbit->setChecked(false);
        m_btnSpin->setChecked(false);
        m_btnVertical->setChecked(true);
        m_glWidget->setLeviwandMode(GL::LeviwandMode::Vertical);
        if (m_glWidget->is3DMode()) {
            m_glWidget->set3DMode(false);
            m_btn3DOrbit->setChecked(false);
        }
    });

    connect(m_chkVideo, &QCheckBox::toggled, this, [this](bool checked) {
        emit videoToggled(checked);
    });
}

} // namespace Trisuka::UI
