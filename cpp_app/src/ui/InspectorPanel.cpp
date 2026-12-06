#include "InspectorPanel.hpp"
#include <QVBoxLayout>
#include <QHBoxLayout>
#include <QScrollArea>
#include <QPushButton>
#include <QColorDialog>
#include <QFileInfo>

namespace Trisuka::UI {

InspectorPanel::InspectorPanel(QWidget* parent) : QFrame(parent) {
    setObjectName("inspectorPanel");
    setupUI();
}

void InspectorPanel::setupUI() {
    auto* rootLayout = new QVBoxLayout(this);
    rootLayout->setContentsMargins(4, 4, 4, 4);
    rootLayout->setSpacing(4);

    m_stack = new QStackedWidget(this);
    m_stack->setStyleSheet("background: transparent; border: none;");

    // --- Page 0: Empty State & Track Settings matching Python 1:1 ---
    m_pageEmpty = new QWidget(m_stack);
    auto* emptyLayout = new QVBoxLayout(m_pageEmpty);
    emptyLayout->setContentsMargins(6, 6, 6, 6);
    emptyLayout->setSpacing(10);

    m_lblEmpty = new QLabel("Select element or device.", m_pageEmpty);
    m_lblEmpty->setAlignment(Qt::AlignCenter);
    m_lblEmpty->setStyleSheet("color: #777777; font-family: 'Inter', 'Segoe UI', sans-serif; font-size: 13px; font-weight: 500;");
    emptyLayout->addWidget(m_lblEmpty);

    // Card Track Settings (Active when track is selected without clip)
    m_cardTrackSettings = new QFrame(m_pageEmpty);
    m_cardTrackSettings->setStyleSheet(R"(
        QFrame {
            background-color: #121824;
            border: 1px solid #1f2a3c;
            border-radius: 8px;
            padding: 6px;
        }
    )");
    auto* tsLayout = new QVBoxLayout(m_cardTrackSettings);
    tsLayout->setContentsMargins(10, 10, 10, 10);
    tsLayout->setSpacing(8);

    auto* lblTsTitle = new QLabel(QString::fromUtf8("⚙ Device Settings"), m_cardTrackSettings);
    lblTsTitle->setStyleSheet("color: #00e5ff; font-weight: bold; font-size: 12px; background: transparent; border: none;");
    tsLayout->addWidget(lblTsTitle);

    auto* lblNameTag = new QLabel("Device Name:", m_cardTrackSettings);
    lblNameTag->setStyleSheet("color: #a0b4cc; font-size: 10px; font-weight: bold; background: transparent; border: none;");
    tsLayout->addWidget(lblNameTag);

    m_editTrackName = new QLineEdit(m_cardTrackSettings);
    m_editTrackName->setPlaceholderText("Nama Device...");
    m_editTrackName->setStyleSheet(R"(
        QLineEdit {
            background-color: #0b0f16;
            color: #ffffff;
            border: 1px solid #28374d;
            border-radius: 4px;
            padding: 6px 8px;
            font-size: 11px;
            font-weight: 500;
        }
        QLineEdit:focus {
            border-color: #00e5ff;
        }
    )");
    connect(m_editTrackName, &QLineEdit::editingFinished, this, [this]() {
        emit trackNameChanged(m_editTrackName->text());
    });
    tsLayout->addWidget(m_editTrackName);

    m_lblTrackDev = new QLabel("Tipe: -", m_cardTrackSettings);
    m_lblTrackDev->setStyleSheet("color: #8899aa; font-size: 10px; background: transparent; border: none;");
    tsLayout->addWidget(m_lblTrackDev);

    m_lblTrackClips = new QLabel("Total: 0 Klip", m_cardTrackSettings);
    m_lblTrackClips->setStyleSheet("color: #8899aa; font-size: 10px; background: transparent; border: none;");
    tsLayout->addWidget(m_lblTrackClips);

    tsLayout->addStretch();
    emptyLayout->addWidget(m_cardTrackSettings);
    m_cardTrackSettings->setVisible(false);

    m_stack->addWidget(m_pageEmpty);

    // --- Page 1: Interactive Clip Properties ---
    auto* scrollArea = new QScrollArea(m_stack);
    scrollArea->setWidgetResizable(true);
    scrollArea->setStyleSheet("QScrollArea { background: transparent; border: none; }");

    m_pageClip = new QWidget();
    auto* clipLayout = new QVBoxLayout(m_pageClip);
    clipLayout->setContentsMargins(8, 8, 8, 8);
    clipLayout->setSpacing(10);

    // 1. Header Box
    auto* headerBox = new QFrame(m_pageClip);
    headerBox->setStyleSheet("background-color: #0c121d; border: 1px solid #1c273a; border-radius: 6px; padding: 6px;");
    auto* hbLayout = new QVBoxLayout(headerBox);
    hbLayout->setContentsMargins(6, 6, 6, 6);
    hbLayout->setSpacing(6);

    auto* topRow = new QHBoxLayout();
    m_lblType = new QLabel("IMAGE", headerBox);
    m_lblType->setStyleSheet("background-color: #00e5ff; color: #050811; font-weight: bold; font-size: 9px; padding: 2px 6px; border-radius: 4px;");
    topRow->addWidget(m_lblType);

    m_lblDuration = new QLabel("5.00s", headerBox);
    m_lblDuration->setStyleSheet("color: #00e5ff; font-family: 'JetBrains Mono', Consolas, monospace; font-size: 11px; font-weight: bold;");
    topRow->addStretch();
    topRow->addWidget(m_lblDuration);
    hbLayout->addLayout(topRow);

    m_editTitle = new QLineEdit(headerBox);
    m_editTitle->setStyleSheet(R"(
        QLineEdit {
            background-color: #080d15;
            color: #ffffff;
            border: 1px solid #22324a;
            border-radius: 4px;
            padding: 5px 8px;
            font-size: 11px;
            font-weight: bold;
        }
        QLineEdit:focus {
            border-color: #00e5ff;
        }
    )");
    connect(m_editTitle, &QLineEdit::textChanged, this, [this](const QString& text){
        if (m_currentClip && !m_isUpdatingUI) {
            m_currentClip->title = text;
            emit clipModified(*m_currentClip);
        }
    });
    hbLayout->addWidget(m_editTitle);
    clipLayout->addWidget(headerBox);

    // 2. Section: Transformations
    auto* secTrans = new QFrame(m_pageClip);
    secTrans->setStyleSheet("background-color: #090e17; border: 1px solid #182335; border-radius: 6px; padding: 6px;");
    auto* stLayout = new QVBoxLayout(secTrans);
    stLayout->setContentsMargins(6, 6, 6, 6);
    stLayout->setSpacing(6);

    auto* lblTransTitle = new QLabel("Transformations", secTrans);
    lblTransTitle->setStyleSheet("color: #00e5ff; font-weight: bold; font-size: 11px;");
    stLayout->addWidget(lblTransTitle);

    auto* flipRow = new QHBoxLayout();
    m_chkFlipH = new QCheckBox("Flip H", secTrans);
    m_chkFlipH->setStyleSheet("QCheckBox { color: #8da4be; font-size: 11px; } QCheckBox:hover { color: #00e5ff; }");
    connect(m_chkFlipH, &QCheckBox::toggled, this, [this](bool checked){
        if (m_currentClip && !m_isUpdatingUI) {
            m_currentClip->flipH = checked;
            emit clipModified(*m_currentClip);
        }
    });
    flipRow->addWidget(m_chkFlipH);

    m_chkFlipV = new QCheckBox("Flip V", secTrans);
    m_chkFlipV->setStyleSheet("QCheckBox { color: #8da4be; font-size: 11px; } QCheckBox:hover { color: #00e5ff; }");
    connect(m_chkFlipV, &QCheckBox::toggled, this, [this](bool checked){
        if (m_currentClip && !m_isUpdatingUI) {
            m_currentClip->flipV = checked;
            emit clipModified(*m_currentClip);
        }
    });
    flipRow->addWidget(m_chkFlipV);
    stLayout->addLayout(flipRow);

    auto* rotRow = new QHBoxLayout();
    auto* lblRot = new QLabel("Rotation:", secTrans);
    lblRot->setStyleSheet("color: #8da4be; font-size: 11px;");
    rotRow->addWidget(lblRot);

    m_spinRotation = new QSpinBox(secTrans);
    m_spinRotation->setRange(0, 360);
    m_spinRotation->setSingleStep(90);
    m_spinRotation->setSuffix("°");
    m_spinRotation->setStyleSheet(R"(
        QSpinBox {
            background-color: #080d15;
            color: #00e5ff;
            border: 1px solid #22324a;
            border-radius: 4px;
            padding: 2px 6px;
            font-weight: bold;
        }
    )");
    connect(m_spinRotation, QOverload<int>::of(&QSpinBox::valueChanged), this, [this](int val){
        if (m_currentClip && !m_isUpdatingUI) {
            m_currentClip->rotation = val;
            emit clipModified(*m_currentClip);
        }
    });
    rotRow->addWidget(m_spinRotation);
    stLayout->addLayout(rotRow);
    clipLayout->addWidget(secTrans);

    // 3. Section: Adjustments (Brightness, Gamma, Speed)
    auto* secAdj = new QFrame(m_pageClip);
    secAdj->setStyleSheet("background-color: #090e17; border: 1px solid #182335; border-radius: 6px; padding: 6px;");
    auto* saLayout = new QVBoxLayout(secAdj);
    saLayout->setContentsMargins(6, 6, 6, 6);
    saLayout->setSpacing(6);

    auto* lblAdjTitle = new QLabel("Adjustments", secAdj);
    lblAdjTitle->setStyleSheet("color: #00e5ff; font-weight: bold; font-size: 11px;");
    saLayout->addWidget(lblAdjTitle);

    // Brightness Slider (0% - 200%)
    auto* rowBright = new QHBoxLayout();
    auto* lblBright = new QLabel("Brightness:", secAdj);
    lblBright->setStyleSheet("color: #8da4be; font-size: 11px;");
    rowBright->addWidget(lblBright);
    m_lblBrightnessVal = new QLabel("100%", secAdj);
    m_lblBrightnessVal->setStyleSheet("color: #00e5ff; font-size: 10px; font-weight: bold;");
    rowBright->addStretch();
    rowBright->addWidget(m_lblBrightnessVal);
    saLayout->addLayout(rowBright);

    m_sliderBrightness = new QSlider(Qt::Horizontal, secAdj);
    m_sliderBrightness->setRange(0, 200);
    m_sliderBrightness->setValue(100);
    connect(m_sliderBrightness, &QSlider::valueChanged, this, [this](int v){
        m_lblBrightnessVal->setText(QString("%1%").arg(v));
        if (m_currentClip && !m_isUpdatingUI) {
            m_currentClip->brightness = v / 100.0;
            emit clipModified(*m_currentClip);
        }
    });
    saLayout->addWidget(m_sliderBrightness);

    // Gamma Slider (0.5 - 3.0)
    auto* rowGamma = new QHBoxLayout();
    auto* lblGamma = new QLabel("Gamma:", secAdj);
    lblGamma->setStyleSheet("color: #8da4be; font-size: 11px;");
    rowGamma->addWidget(lblGamma);
    m_lblGammaVal = new QLabel("2.2", secAdj);
    m_lblGammaVal->setStyleSheet("color: #00e5ff; font-size: 10px; font-weight: bold;");
    rowGamma->addStretch();
    rowGamma->addWidget(m_lblGammaVal);
    saLayout->addLayout(rowGamma);

    m_sliderGamma = new QSlider(Qt::Horizontal, secAdj);
    m_sliderGamma->setObjectName("magentaSlider");
    m_sliderGamma->setRange(5, 30);
    m_sliderGamma->setValue(22);
    connect(m_sliderGamma, &QSlider::valueChanged, this, [this](int v){
        double g = v / 10.0;
        m_lblGammaVal->setText(QString::number(g, 'f', 1));
        if (m_currentClip && !m_isUpdatingUI) {
            m_currentClip->gamma = g;
            emit clipModified(*m_currentClip);
        }
    });
    saLayout->addWidget(m_sliderGamma);

    // Speed Multiplier (0.1x - 5.0x)
    auto* rowSpeed = new QHBoxLayout();
    auto* lblSpeed = new QLabel("Speed Multiplier:", secAdj);
    lblSpeed->setStyleSheet("color: #8da4be; font-size: 11px;");
    rowSpeed->addWidget(lblSpeed);
    m_lblSpeedVal = new QLabel("1.0x", secAdj);
    m_lblSpeedVal->setStyleSheet("color: #00e5ff; font-size: 10px; font-weight: bold;");
    rowSpeed->addStretch();
    rowSpeed->addWidget(m_lblSpeedVal);
    saLayout->addLayout(rowSpeed);

    m_sliderSpeed = new QSlider(Qt::Horizontal, secAdj);
    m_sliderSpeed->setRange(10, 500);
    m_sliderSpeed->setValue(100);
    connect(m_sliderSpeed, &QSlider::valueChanged, this, [this](int v){
        double s = v / 100.0;
        m_lblSpeedVal->setText(QString("%1x").arg(s, 0, 'f', 1));
        if (m_currentClip && !m_isUpdatingUI) {
            m_currentClip->speed = s;
            emit clipModified(*m_currentClip);
        }
    });
    saLayout->addWidget(m_sliderSpeed);
    clipLayout->addWidget(secAdj);

    // 4. Section: Sizing & Repeat Accordion
    auto* secSizing = new QFrame(m_pageClip);
    secSizing->setStyleSheet("background-color: #090e17; border: 1px solid #182335; border-radius: 6px; padding: 4px;");
    auto* ssLayout = new QVBoxLayout(secSizing);
    ssLayout->setContentsMargins(4, 4, 4, 4);
    ssLayout->setSpacing(4);

    m_btnToggleSizing = new QPushButton("> Sizing & Repeat", secSizing);
    m_btnToggleSizing->setStyleSheet("QPushButton { background: transparent; color: #00e5ff; font-weight: bold; font-size: 11px; text-align: left; border: none; padding: 4px; } QPushButton:hover { color: #ffffff; }");
    m_btnToggleSizing->setCursor(Qt::PointingHandCursor);
    ssLayout->addWidget(m_btnToggleSizing);

    m_frameSizing = new QFrame(secSizing);
    m_frameSizing->setVisible(false);
    auto* fsLayout = new QVBoxLayout(m_frameSizing);
    fsLayout->setContentsMargins(4, 4, 4, 4);
    fsLayout->setSpacing(6);

    connect(m_btnToggleSizing, &QPushButton::clicked, this, [this](){
        bool isVis = m_frameSizing->isVisible();
        m_frameSizing->setVisible(!isVis);
        m_btnToggleSizing->setText(isVis ? "> Sizing & Repeat" : "v Sizing & Repeat");
    });

    // Repeats
    auto* rowRep = new QHBoxLayout();
    auto* lblRep = new QLabel("Repeats (X):", m_frameSizing);
    lblRep->setStyleSheet("color: #8da4be; font-size: 11px;");
    rowRep->addWidget(lblRep);
    m_spinRepeats = new QSpinBox(m_frameSizing);
    m_spinRepeats->setRange(1, 20);
    m_spinRepeats->setValue(1);
    m_spinRepeats->setStyleSheet("background-color: #080d15; color: #00e5ff; border: 1px solid #22324a; border-radius: 4px; padding: 2px 4px; font-weight: bold; width: 45px;");
    connect(m_spinRepeats, QOverload<int>::of(&QSpinBox::valueChanged), this, [this](int v){
        if (m_currentClip && !m_isUpdatingUI) {
            m_currentClip->repeats = v;
            emit clipModified(*m_currentClip);
        }
    });
    rowRep->addWidget(m_spinRepeats);
    fsLayout->addLayout(rowRep);

    // Repeat V
    auto* rowRepV = new QHBoxLayout();
    auto* lblRepV = new QLabel("Repeat (V):", m_frameSizing);
    lblRepV->setStyleSheet("color: #8da4be; font-size: 11px;");
    rowRepV->addWidget(lblRepV);
    m_spinRepeatV = new QSpinBox(m_frameSizing);
    m_spinRepeatV->setRange(1, 20);
    m_spinRepeatV->setValue(1);
    m_spinRepeatV->setStyleSheet("background-color: #080d15; color: #00e5ff; border: 1px solid #22324a; border-radius: 4px; padding: 2px 4px; font-weight: bold; width: 45px;");
    connect(m_spinRepeatV, QOverload<int>::of(&QSpinBox::valueChanged), this, [this](int v){
        if (m_currentClip && !m_isUpdatingUI) {
            m_currentClip->repeatV = v;
            emit clipModified(*m_currentClip);
        }
    });
    rowRepV->addWidget(m_spinRepeatV);
    fsLayout->addLayout(rowRepV);

    // Scale All
    auto* rowScaleAll = new QHBoxLayout();
    auto* lblScaleAll = new QLabel("Scale:", m_frameSizing);
    lblScaleAll->setStyleSheet("color: #8da4be; font-size: 11px;");
    rowScaleAll->addWidget(lblScaleAll);
    m_sliderScaleAll = new QSlider(Qt::Horizontal, m_frameSizing);
    m_sliderScaleAll->setRange(10, 400);
    m_sliderScaleAll->setValue(100);
    rowScaleAll->addWidget(m_sliderScaleAll);
    m_spinScaleAll = new QSpinBox(m_frameSizing);
    m_spinScaleAll->setRange(10, 400);
    m_spinScaleAll->setValue(100);
    m_spinScaleAll->setSuffix("%");
    m_spinScaleAll->setStyleSheet("background-color: #080d15; color: #00e5ff; border: 1px solid #22324a; border-radius: 4px; padding: 2px 4px; font-weight: bold; width: 50px;");
    connect(m_sliderScaleAll, &QSlider::valueChanged, m_spinScaleAll, &QSpinBox::setValue);
    connect(m_spinScaleAll, QOverload<int>::of(&QSpinBox::valueChanged), this, [this](int v){
        m_sliderScaleAll->blockSignals(true);
        m_sliderScaleAll->setValue(v);
        m_sliderScaleAll->blockSignals(false);
        if (m_currentClip && !m_isUpdatingUI) {
            m_currentClip->scaleX = v / 100.0;
            m_currentClip->scaleY = v / 100.0;
            m_spinScaleX->blockSignals(true);
            m_spinScaleX->setValue(v);
            m_spinScaleX->blockSignals(false);
            m_spinScaleY->blockSignals(true);
            m_spinScaleY->setValue(v);
            m_spinScaleY->blockSignals(false);
            emit clipModified(*m_currentClip);
        }
    });
    rowScaleAll->addWidget(m_spinScaleAll);
    fsLayout->addLayout(rowScaleAll);

    // Scale X
    auto* rowScaleX = new QHBoxLayout();
    auto* lblScaleX = new QLabel("Scale X:", m_frameSizing);
    lblScaleX->setStyleSheet("color: #8da4be; font-size: 11px;");
    rowScaleX->addWidget(lblScaleX);
    m_sliderScaleX = new QSlider(Qt::Horizontal, m_frameSizing);
    m_sliderScaleX->setRange(10, 400);
    m_sliderScaleX->setValue(100);
    rowScaleX->addWidget(m_sliderScaleX);
    m_spinScaleX = new QSpinBox(m_frameSizing);
    m_spinScaleX->setRange(10, 400);
    m_spinScaleX->setValue(100);
    m_spinScaleX->setSuffix("%");
    m_spinScaleX->setStyleSheet("background-color: #080d15; color: #00e5ff; border: 1px solid #22324a; border-radius: 4px; padding: 2px 4px; font-weight: bold; width: 50px;");
    connect(m_sliderScaleX, &QSlider::valueChanged, m_spinScaleX, &QSpinBox::setValue);
    connect(m_spinScaleX, QOverload<int>::of(&QSpinBox::valueChanged), this, [this](int v){
        m_sliderScaleX->blockSignals(true);
        m_sliderScaleX->setValue(v);
        m_sliderScaleX->blockSignals(false);
        if (m_currentClip && !m_isUpdatingUI) {
            m_currentClip->scaleX = v / 100.0;
            emit clipModified(*m_currentClip);
        }
    });
    rowScaleX->addWidget(m_spinScaleX);
    fsLayout->addLayout(rowScaleX);

    // Scale Y
    auto* rowScaleY = new QHBoxLayout();
    auto* lblScaleY = new QLabel("Scale Y:", m_frameSizing);
    lblScaleY->setStyleSheet("color: #8da4be; font-size: 11px;");
    rowScaleY->addWidget(lblScaleY);
    m_sliderScaleY = new QSlider(Qt::Horizontal, m_frameSizing);
    m_sliderScaleY->setRange(10, 400);
    m_sliderScaleY->setValue(100);
    rowScaleY->addWidget(m_sliderScaleY);
    m_spinScaleY = new QSpinBox(m_frameSizing);
    m_spinScaleY->setRange(10, 400);
    m_spinScaleY->setValue(100);
    m_spinScaleY->setSuffix("%");
    m_spinScaleY->setStyleSheet("background-color: #080d15; color: #00e5ff; border: 1px solid #22324a; border-radius: 4px; padding: 2px 4px; font-weight: bold; width: 50px;");
    connect(m_sliderScaleY, &QSlider::valueChanged, m_spinScaleY, &QSpinBox::setValue);
    connect(m_spinScaleY, QOverload<int>::of(&QSpinBox::valueChanged), this, [this](int v){
        m_sliderScaleY->blockSignals(true);
        m_sliderScaleY->setValue(v);
        m_sliderScaleY->blockSignals(false);
        if (m_currentClip && !m_isUpdatingUI) {
            m_currentClip->scaleY = v / 100.0;
            emit clipModified(*m_currentClip);
        }
    });
    rowScaleY->addWidget(m_spinScaleY);
    fsLayout->addLayout(rowScaleY);

    // Offset X
    auto* rowOffX = new QHBoxLayout();
    auto* lblOffX = new QLabel("Offset X:", m_frameSizing);
    lblOffX->setStyleSheet("color: #8da4be; font-size: 11px;");
    rowOffX->addWidget(lblOffX);
    m_sliderOffsetX = new QSlider(Qt::Horizontal, m_frameSizing);
    m_sliderOffsetX->setRange(-100, 100);
    m_sliderOffsetX->setValue(0);
    connect(m_sliderOffsetX, &QSlider::valueChanged, this, [this](int v){
        if (m_currentClip && !m_isUpdatingUI) {
            m_currentClip->offsetX = v;
            emit clipModified(*m_currentClip);
        }
    });
    rowOffX->addWidget(m_sliderOffsetX);
    fsLayout->addLayout(rowOffX);

    // Offset Y
    auto* rowOffY = new QHBoxLayout();
    auto* lblOffY = new QLabel("Offset Y:", m_frameSizing);
    lblOffY->setStyleSheet("color: #8da4be; font-size: 11px;");
    rowOffY->addWidget(lblOffY);
    m_sliderOffsetY = new QSlider(Qt::Horizontal, m_frameSizing);
    m_sliderOffsetY->setRange(-100, 100);
    m_sliderOffsetY->setValue(0);
    connect(m_sliderOffsetY, &QSlider::valueChanged, this, [this](int v){
        if (m_currentClip && !m_isUpdatingUI) {
            m_currentClip->offsetY = v;
            emit clipModified(*m_currentClip);
        }
    });
    rowOffY->addWidget(m_sliderOffsetY);
    fsLayout->addLayout(rowOffY);

    // Spacing (0 to 100px)
    auto* rowSpacing = new QHBoxLayout();
    auto* lblSpacing = new QLabel("Spacing Gap:", m_frameSizing);
    lblSpacing->setStyleSheet("color: #8da4be; font-size: 11px;");
    rowSpacing->addWidget(lblSpacing);
    m_sliderSpacing = new QSlider(Qt::Horizontal, m_frameSizing);
    m_sliderSpacing->setRange(0, 100);
    m_sliderSpacing->setValue(0);
    connect(m_sliderSpacing, &QSlider::valueChanged, this, [this](int v){
        if (m_currentClip && !m_isUpdatingUI) {
            m_currentClip->spacing = v;
            emit clipModified(*m_currentClip);
        }
    });
    rowSpacing->addWidget(m_sliderSpacing);
    fsLayout->addLayout(rowSpacing);

    // POV Stretch (50% to 300%)
    auto* rowPov = new QHBoxLayout();
    auto* lblPov = new QLabel("POV Stretch:", m_frameSizing);
    lblPov->setStyleSheet("color: #8da4be; font-size: 11px;");
    rowPov->addWidget(lblPov);
    m_sliderPovStretch = new QSlider(Qt::Horizontal, m_frameSizing);
    m_sliderPovStretch->setRange(50, 300);
    m_sliderPovStretch->setValue(100);
    connect(m_sliderPovStretch, &QSlider::valueChanged, this, [this](int v){
        if (m_currentClip && !m_isUpdatingUI) {
            m_currentClip->povStretch = v / 100.0;
            emit clipModified(*m_currentClip);
        }
    });
    rowPov->addWidget(m_sliderPovStretch);
    fsLayout->addLayout(rowPov);

    ssLayout->addWidget(m_frameSizing);
    clipLayout->addWidget(secSizing);

    // 5. Section: Colors & Duo-Tone Accordion
    auto* secDuoTone = new QFrame(m_pageClip);
    secDuoTone->setStyleSheet("background-color: #090e17; border: 1px solid #182335; border-radius: 6px; padding: 4px;");
    auto* dtLayout = new QVBoxLayout(secDuoTone);
    dtLayout->setContentsMargins(4, 4, 4, 4);
    dtLayout->setSpacing(4);

    m_btnToggleDuoTone = new QPushButton("> Colors & Duo-Tone", secDuoTone);
    m_btnToggleDuoTone->setStyleSheet("QPushButton { background: transparent; color: #00e5ff; font-weight: bold; font-size: 11px; text-align: left; border: none; padding: 4px; } QPushButton:hover { color: #ffffff; }");
    m_btnToggleDuoTone->setCursor(Qt::PointingHandCursor);
    dtLayout->addWidget(m_btnToggleDuoTone);

    m_frameDuoTone = new QFrame(secDuoTone);
    m_frameDuoTone->setVisible(false);
    auto* fdtLayout = new QVBoxLayout(m_frameDuoTone);
    fdtLayout->setContentsMargins(4, 4, 4, 4);
    fdtLayout->setSpacing(6);

    connect(m_btnToggleDuoTone, &QPushButton::clicked, this, [this](){
        bool isVis = m_frameDuoTone->isVisible();
        m_frameDuoTone->setVisible(!isVis);
        m_btnToggleDuoTone->setText(isVis ? "> Colors & Duo-Tone" : "v Colors & Duo-Tone");
    });

    m_chkRecolorEnabled = new QCheckBox("Enable Duo-Tone Recoloring", m_frameDuoTone);
    m_chkRecolorEnabled->setStyleSheet("QCheckBox { color: #8da4be; font-size: 11px; } QCheckBox:hover { color: #00e5ff; }");
    connect(m_chkRecolorEnabled, &QCheckBox::toggled, this, [this](bool checked){
        if (m_currentClip && !m_isUpdatingUI) {
            m_currentClip->recolorEnabled = checked;
            emit clipModified(*m_currentClip);
        }
    });
    fdtLayout->addWidget(m_chkRecolorEnabled);

    auto* colRow = new QHBoxLayout();
    m_btnColor1 = new QPushButton("Color 1", m_frameDuoTone);
    m_btnColor1->setCursor(Qt::PointingHandCursor);
    m_btnColor1->setStyleSheet("QPushButton { background-color: #00e5ff; color: #000000; font-weight: bold; border-radius: 4px; padding: 4px; }");
    connect(m_btnColor1, &QPushButton::clicked, this, [this](){
        if (!m_currentClip) return;
        QColor col = QColorDialog::getColor(m_currentClip->color1, this, "Pilih Color 1");
        if (col.isValid()) {
            m_currentClip->color1 = col;
            m_btnColor1->setStyleSheet(QString("QPushButton { background-color: %1; color: %2; font-weight: bold; border-radius: 4px; padding: 4px; }")
                .arg(col.name(), col.lightness() > 128 ? "#000000" : "#ffffff"));
            emit clipModified(*m_currentClip);
        }
    });
    colRow->addWidget(m_btnColor1);

    m_btnColor2 = new QPushButton("Color 2", m_frameDuoTone);
    m_btnColor2->setCursor(Qt::PointingHandCursor);
    m_btnColor2->setStyleSheet("QPushButton { background-color: #d500f9; color: #ffffff; font-weight: bold; border-radius: 4px; padding: 4px; }");
    connect(m_btnColor2, &QPushButton::clicked, this, [this](){
        if (!m_currentClip) return;
        QColor col = QColorDialog::getColor(m_currentClip->color2, this, "Pilih Color 2");
        if (col.isValid()) {
            m_currentClip->color2 = col;
            m_btnColor2->setStyleSheet(QString("QPushButton { background-color: %1; color: %2; font-weight: bold; border-radius: 4px; padding: 4px; }")
                .arg(col.name(), col.lightness() > 128 ? "#000000" : "#ffffff"));
            emit clipModified(*m_currentClip);
        }
    });
    colRow->addWidget(m_btnColor2);
    fdtLayout->addLayout(colRow);

    dtLayout->addWidget(m_frameDuoTone);
    clipLayout->addWidget(secDuoTone);

    // 6. Section: Text Overlay & Motion Accordion
    auto* secText = new QFrame(m_pageClip);
    secText->setStyleSheet("background-color: #090e17; border: 1px solid #182335; border-radius: 6px; padding: 4px;");
    auto* tLayout = new QVBoxLayout(secText);
    tLayout->setContentsMargins(4, 4, 4, 4);
    tLayout->setSpacing(4);

    m_btnToggleText = new QPushButton("> Text Overlay & Motion", secText);
    m_btnToggleText->setStyleSheet("QPushButton { background: transparent; color: #00e5ff; font-weight: bold; font-size: 11px; text-align: left; border: none; padding: 4px; } QPushButton:hover { color: #ffffff; }");
    m_btnToggleText->setCursor(Qt::PointingHandCursor);
    tLayout->addWidget(m_btnToggleText);

    m_frameText = new QFrame(secText);
    m_frameText->setVisible(false);
    auto* ftLayout = new QVBoxLayout(m_frameText);
    ftLayout->setContentsMargins(4, 4, 4, 4);
    ftLayout->setSpacing(6);

    connect(m_btnToggleText, &QPushButton::clicked, this, [this](){
        bool isVis = m_frameText->isVisible();
        m_frameText->setVisible(!isVis);
        m_btnToggleText->setText(isVis ? "> Text Overlay & Motion" : "v Text Overlay & Motion");
    });

    // Text Content Input
    auto* lblTxt = new QLabel("Teks Tampilan:", m_frameText);
    lblTxt->setStyleSheet("color: #8da4be; font-size: 11px;");
    ftLayout->addWidget(lblTxt);
    m_editTextContent = new QLineEdit(m_frameText);
    m_editTextContent->setPlaceholderText("Tuliskan teks di sini...");
    m_editTextContent->setStyleSheet("QLineEdit { background: #080d15; color: #ffffff; border: 1px solid #22324a; border-radius: 4px; padding: 4px; font-weight: bold; }");
    connect(m_editTextContent, &QLineEdit::textChanged, this, [this](const QString& text){
        if (m_currentClip && !m_isUpdatingUI) {
            m_currentClip->textContent = text;
            emit clipModified(*m_currentClip);
        }
    });
    ftLayout->addWidget(m_editTextContent);

    // Text Size Slider
    auto* rowSize = new QHBoxLayout();
    auto* lblSize = new QLabel("Ukuran Font:", m_frameText);
    lblSize->setStyleSheet("color: #8da4be; font-size: 11px;");
    rowSize->addWidget(lblSize);
    m_sliderTextSize = new QSlider(Qt::Horizontal, m_frameText);
    m_sliderTextSize->setRange(10, 120);
    m_sliderTextSize->setValue(40);
    connect(m_sliderTextSize, &QSlider::valueChanged, this, [this](int v){
        if (m_currentClip && !m_isUpdatingUI) {
            m_currentClip->textSize = v;
            emit clipModified(*m_currentClip);
        }
    });
    rowSize->addWidget(m_sliderTextSize);
    ftLayout->addLayout(rowSize);

    // Text Color Picker
    m_btnTextColor = new QPushButton("Warna Teks (Neon)", m_frameText);
    m_btnTextColor->setCursor(Qt::PointingHandCursor);
    m_btnTextColor->setStyleSheet("QPushButton { background-color: #00e5ff; color: #000000; font-weight: bold; border-radius: 4px; padding: 4px; }");
    connect(m_btnTextColor, &QPushButton::clicked, this, [this](){
        if (!m_currentClip) return;
        QColor col = QColorDialog::getColor(m_currentClip->textColor, this, "Pilih Warna Teks");
        if (col.isValid()) {
            m_currentClip->textColor = col;
            m_btnTextColor->setStyleSheet(QString("QPushButton { background-color: %1; color: %2; font-weight: bold; border-radius: 4px; padding: 4px; }")
                .arg(col.name(), col.lightness() > 128 ? "#000000" : "#ffffff"));
            emit clipModified(*m_currentClip);
        }
    });
    ftLayout->addWidget(m_btnTextColor);

    // Animation Mode Combo
    auto* lblAnim = new QLabel("Mode Animasi:", m_frameText);
    lblAnim->setStyleSheet("color: #8da4be; font-size: 11px;");
    ftLayout->addWidget(lblAnim);
    m_comboTextAnimMode = new QComboBox(m_frameText);
    m_comboTextAnimMode->addItem("Horizontal Scroll (Left → Right)", "scroll_left_right");
    m_comboTextAnimMode->addItem("Horizontal Scroll (Right → Left)", "scroll_right_left");
    m_comboTextAnimMode->addItem("Vertical Scroll (Top → Bottom)", "scroll_top_bottom");
    m_comboTextAnimMode->addItem("Vertical Scroll (Bottom → Top)", "scroll_bottom_top");
    m_comboTextAnimMode->addItem("Keliling Kubah / Ring Row", "umbrella_ring");
    m_comboTextAnimMode->addItem("Static Centered (Diam)", "static");
    m_comboTextAnimMode->setStyleSheet("QComboBox { background: #080d15; color: #00e5ff; border: 1px solid #22324a; border-radius: 4px; padding: 3px; font-weight: bold; }");
    connect(m_comboTextAnimMode, QOverload<int>::of(&QComboBox::currentIndexChanged), this, [this](int idx){
        if (m_currentClip && !m_isUpdatingUI) {
            m_currentClip->textAnimMode = m_comboTextAnimMode->itemData(idx).toString();
            emit clipModified(*m_currentClip);
        }
    });
    ftLayout->addWidget(m_comboTextAnimMode);

    // Ring Row Slider (0 - 32)
    auto* rowRing = new QHBoxLayout();
    auto* lblRing = new QLabel("Ring Row (0-32):", m_frameText);
    lblRing->setStyleSheet("color: #8da4be; font-size: 11px;");
    rowRing->addWidget(lblRing);
    m_sliderTextRingRow = new QSlider(Qt::Horizontal, m_frameText);
    m_sliderTextRingRow->setRange(0, 32);
    m_sliderTextRingRow->setValue(0);
    connect(m_sliderTextRingRow, &QSlider::valueChanged, this, [this](int v){
        if (m_currentClip && !m_isUpdatingUI) {
            m_currentClip->textRingRow = v;
            emit clipModified(*m_currentClip);
        }
    });
    rowRing->addWidget(m_sliderTextRingRow);
    ftLayout->addLayout(rowRing);

    // Background Mode Combo
    auto* lblBg = new QLabel("Background Mode:", m_frameText);
    lblBg->setStyleSheet("color: #8da4be; font-size: 11px;");
    ftLayout->addWidget(lblBg);
    m_comboTextBgMode = new QComboBox(m_frameText);
    m_comboTextBgMode->addItem("Transparent (Overlay Materi)", "transparent");
    m_comboTextBgMode->addItem("Solid Black", "solid_black");
    m_comboTextBgMode->addItem("Solid Color", "solid_color");
    m_comboTextBgMode->addItem("Rainbow Spectrum", "rainbow");
    m_comboTextBgMode->addItem("Two-Color Gradient", "gradient");
    m_comboTextBgMode->setStyleSheet("QComboBox { background: #080d15; color: #00e5ff; border: 1px solid #22324a; border-radius: 4px; padding: 3px; font-weight: bold; }");
    connect(m_comboTextBgMode, QOverload<int>::of(&QComboBox::currentIndexChanged), this, [this](int idx){
        if (m_currentClip && !m_isUpdatingUI) {
            m_currentClip->textBgMode = m_comboTextBgMode->itemData(idx).toString();
            emit clipModified(*m_currentClip);
        }
    });
    ftLayout->addWidget(m_comboTextBgMode);

    tLayout->addWidget(m_frameText);
    clipLayout->addWidget(secText);

    // Delete Clip Button
    auto* btnDelete = new QPushButton("🗑 Delete Clip", m_pageClip);
    btnDelete->setStyleSheet(R"(
        QPushButton {
            background-color: #2b0c10;
            color: #ff5252;
            border: 1px solid #5a1920;
            border-radius: 6px;
            padding: 6px 12px;
            font-weight: bold;
            font-size: 11px;
        }
        QPushButton:hover {
            background-color: #4a151b;
            color: #ffffff;
            border-color: #ff5252;
        }
    )");
    connect(btnDelete, &QPushButton::clicked, this, &InspectorPanel::deleteSelectedClipRequested);
    clipLayout->addWidget(btnDelete);

    clipLayout->addStretch();
    scrollArea->setWidget(m_pageClip);
    m_stack->addWidget(scrollArea);

    // --- Page 2: Audio & Video Inspector ---
    buildAudioVideoPage();

    rootLayout->addWidget(m_stack);
    m_stack->setCurrentIndex(0); // Start on Page 0
}

void InspectorPanel::setSelectedClip(Model::TimelineClip* clip) {
    m_currentClip = clip;
    if (!m_currentClip) {
        clearSelection();
        return;
    }

    updateUIFromClip();
    m_stack->setCurrentIndex(1);
}

void InspectorPanel::clearSelection() {
    m_currentClip = nullptr;
    if (m_lblEmpty) m_lblEmpty->setVisible(true);
    if (m_cardTrackSettings) m_cardTrackSettings->setVisible(false);
    m_stack->setCurrentIndex(0);
}

void InspectorPanel::updateUIFromClip() {
    if (!m_currentClip) return;

    m_isUpdatingUI = true;

    m_editTitle->setText(m_currentClip->title);
    m_lblDuration->setText(QString("%1s").arg(m_currentClip->duration, 0, 'f', 2));

    QString typeStr = "IMAGE";
    if (m_currentClip->type == Model::AssetType::Video) typeStr = "VIDEO";
    else if (m_currentClip->type == Model::AssetType::Animation) typeStr = "ANIMATION";
    else if (m_currentClip->type == Model::AssetType::Color) typeStr = "COLOR";
    else if (m_currentClip->type == Model::AssetType::Text) typeStr = "TEXT";
    m_lblType->setText(typeStr);

    m_chkFlipH->setChecked(m_currentClip->flipH);
    m_chkFlipV->setChecked(m_currentClip->flipV);
    m_spinRotation->setValue(m_currentClip->rotation);

    int bVal = static_cast<int>(m_currentClip->brightness * 100.0);
    m_sliderBrightness->setValue(bVal);
    m_lblBrightnessVal->setText(QString("%1%").arg(bVal));

    int gVal = static_cast<int>(m_currentClip->gamma * 10.0);
    m_sliderGamma->setValue(gVal);
    m_lblGammaVal->setText(QString::number(m_currentClip->gamma, 'f', 1));

    int sVal = static_cast<int>(m_currentClip->speed * 100.0);
    m_sliderSpeed->setValue(sVal);
    m_lblSpeedVal->setText(QString("%1x").arg(m_currentClip->speed, 0, 'f', 1));

    // Sizing & Repeat
    m_spinRepeats->setValue(m_currentClip->repeats);
    m_spinRepeatV->setValue(m_currentClip->repeatV);
    int sxVal = static_cast<int>(m_currentClip->scaleX * 100.0);
    m_sliderScaleX->setValue(sxVal);
    m_spinScaleX->setValue(sxVal);
    int syVal = static_cast<int>(m_currentClip->scaleY * 100.0);
    m_sliderScaleY->setValue(syVal);
    m_spinScaleY->setValue(syVal);
    int sAll = (sxVal + syVal) / 2;
    m_sliderScaleAll->setValue(sAll);
    m_spinScaleAll->setValue(sAll);
    m_sliderOffsetX->setValue(m_currentClip->offsetX);
    m_sliderOffsetY->setValue(m_currentClip->offsetY);
    m_sliderSpacing->setValue(m_currentClip->spacing);
    m_sliderPovStretch->setValue(static_cast<int>(m_currentClip->povStretch * 100.0));

    // Duo-Tone
    m_chkRecolorEnabled->setChecked(m_currentClip->recolorEnabled);
    m_btnColor1->setStyleSheet(QString("QPushButton { background-color: %1; color: %2; font-weight: bold; border-radius: 4px; padding: 4px; }")
        .arg(m_currentClip->color1.name(), m_currentClip->color1.lightness() > 128 ? "#000000" : "#ffffff"));
    m_btnColor2->setStyleSheet(QString("QPushButton { background-color: %1; color: %2; font-weight: bold; border-radius: 4px; padding: 4px; }")
        .arg(m_currentClip->color2.name(), m_currentClip->color2.lightness() > 128 ? "#000000" : "#ffffff"));

    // Text Overlay
    m_editTextContent->setText(m_currentClip->textContent);
    m_sliderTextSize->setValue(m_currentClip->textSize);
    m_btnTextColor->setStyleSheet(QString("QPushButton { background-color: %1; color: %2; font-weight: bold; border-radius: 4px; padding: 4px; }")
        .arg(m_currentClip->textColor.name(), m_currentClip->textColor.lightness() > 128 ? "#000000" : "#ffffff"));
    int animIdx = m_comboTextAnimMode->findData(m_currentClip->textAnimMode);
    if (animIdx >= 0) m_comboTextAnimMode->setCurrentIndex(animIdx);
    m_sliderTextRingRow->setValue(m_currentClip->textRingRow);
    int bgIdx = m_comboTextBgMode->findData(m_currentClip->textBgMode);
    if (bgIdx >= 0) m_comboTextBgMode->setCurrentIndex(bgIdx);

    m_isUpdatingUI = false;
}

void InspectorPanel::buildAudioVideoPage() {
    auto* scrollArea = new QScrollArea(m_stack);
    scrollArea->setWidgetResizable(true);
    scrollArea->setStyleSheet("QScrollArea { background: transparent; border: none; }");

    m_pageAudioVideo = new QWidget();
    auto* avLayout = new QVBoxLayout(m_pageAudioVideo);
    avLayout->setContentsMargins(6, 6, 6, 6);
    avLayout->setSpacing(8);

    // 1. Header Info Card
    auto* cardHeader = new QFrame(m_pageAudioVideo);
    cardHeader->setStyleSheet("background-color: #121824; border: 1px solid #1f2a3c; border-radius: 8px; padding: 4px;");
    auto* chLayout = new QVBoxLayout(cardHeader);
    chLayout->setContentsMargins(8, 6, 8, 6);
    chLayout->setSpacing(2);

    auto* lblTitle = new QLabel(QString::fromUtf8("✦ Audio & Video Inspector"), cardHeader);
    lblTitle->setStyleSheet("color: #00e5ff; font-weight: bold; font-size: 11px; background: transparent; border: none;");
    chLayout->addWidget(lblTitle);

    auto* lblSub = new QLabel(QString::fromUtf8("Musik pengiring & video referensi pertunjukan"), cardHeader);
    lblSub->setStyleSheet("color: #7b8ea6; font-size: 10px; background: transparent; border: none;");
    chLayout->addWidget(lblSub);
    avLayout->addWidget(cardHeader);

    // 2. Section: Audio Music (WAV / MP3)
    auto* secAudio = new QFrame(m_pageAudioVideo);
    secAudio->setStyleSheet("background-color: #090e17; border: 1px solid #182335; border-radius: 6px; padding: 6px;");
    auto* aLay = new QVBoxLayout(secAudio);
    aLay->setContentsMargins(8, 8, 8, 8);
    aLay->setSpacing(6);

    auto* lblAudioSec = new QLabel(QString::fromUtf8("Musik Audio (WAV / MP3)"), secAudio);
    lblAudioSec->setStyleSheet("color: #00e5ff; font-weight: bold; font-size: 11px;");
    aLay->addWidget(lblAudioSec);

    m_lblAudioStatus = new QLabel("File: Belum ada file audio", secAudio);
    m_lblAudioStatus->setStyleSheet("color: #8da4be; font-size: 11px;");
    aLay->addWidget(m_lblAudioStatus);

    auto* btnRowA = new QHBoxLayout();
    m_btnLoadAudio = new QPushButton("Pilih Audio", secAudio);
    m_btnLoadAudio->setStyleSheet(R"(
        QPushButton { background-color: #102235; color: #00e5ff; border: 1px solid #144060; border-radius: 4px; padding: 5px; font-weight: bold; font-size: 10px; }
        QPushButton:hover { background-color: #00e5ff; color: #080c14; }
    )");
    connect(m_btnLoadAudio, &QPushButton::clicked, this, &InspectorPanel::requestLoadAudio);
    btnRowA->addWidget(m_btnLoadAudio);

    m_btnUnloadAudio = new QPushButton("Hapus Audio", secAudio);
    m_btnUnloadAudio->setStyleSheet(R"(
        QPushButton { background-color: #24141d; color: #ff5252; border: 1px solid #501e28; border-radius: 4px; padding: 5px; font-weight: bold; font-size: 10px; }
        QPushButton:hover { background-color: #ff5252; color: #ffffff; }
    )");
    connect(m_btnUnloadAudio, &QPushButton::clicked, this, &InspectorPanel::requestUnloadAudio);
    btnRowA->addWidget(m_btnUnloadAudio);
    aLay->addLayout(btnRowA);

    auto* volRow = new QHBoxLayout();
    auto* lblVolText = new QLabel("Volume Audio:", secAudio);
    lblVolText->setStyleSheet("color: #8da4be; font-size: 11px;");
    volRow->addWidget(lblVolText);

    m_sliderAudioVol = new QSlider(Qt::Horizontal, secAudio);
    m_sliderAudioVol->setRange(0, 100);
    m_sliderAudioVol->setValue(100);
    volRow->addWidget(m_sliderAudioVol);

    m_lblAudioVolVal = new QLabel("100%", secAudio);
    m_lblAudioVolVal->setFixedWidth(34);
    m_lblAudioVolVal->setStyleSheet("color: #ffffff; font-family: 'JetBrains Mono'; font-size: 10px;");
    volRow->addWidget(m_lblAudioVolVal);
    aLay->addLayout(volRow);

    connect(m_sliderAudioVol, &QSlider::valueChanged, this, [this](int v) {
        m_lblAudioVolVal->setText(QString("%1%").arg(v));
        emit audioVolumeChanged(v / 100.0f);
    });

    m_chkAudioMute = new QCheckBox("Mute Audio Musik", secAudio);
    connect(m_chkAudioMute, &QCheckBox::toggled, this, &InspectorPanel::audioMuteToggled);
    aLay->addWidget(m_chkAudioMute);

    avLayout->addWidget(secAudio);

    // 3. Section: Video Referensi (MP4)
    auto* secVideo = new QFrame(m_pageAudioVideo);
    secVideo->setStyleSheet("background-color: #090e17; border: 1px solid #182335; border-radius: 6px; padding: 6px;");
    auto* vLay = new QVBoxLayout(secVideo);
    vLay->setContentsMargins(8, 8, 8, 8);
    vLay->setSpacing(6);

    auto* lblVidSec = new QLabel(QString::fromUtf8("Video Referensi (MP4)"), secVideo);
    lblVidSec->setStyleSheet("color: #d500f9; font-weight: bold; font-size: 11px;");
    vLay->addWidget(lblVidSec);

    m_lblVideoStatus = new QLabel("File: Belum ada file video", secVideo);
    m_lblVideoStatus->setStyleSheet("color: #8da4be; font-size: 11px;");
    vLay->addWidget(m_lblVideoStatus);

    auto* btnRowV = new QHBoxLayout();
    m_btnLoadVideo = new QPushButton("Pilih Video (MP4)", secVideo);
    m_btnLoadVideo->setStyleSheet(R"(
        QPushButton { background-color: #2b1235; color: #d500f9; border: 1px solid #5a1458; border-radius: 4px; padding: 5px; font-weight: bold; font-size: 10px; }
        QPushButton:hover { background-color: #d500f9; color: #ffffff; }
    )");
    connect(m_btnLoadVideo, &QPushButton::clicked, this, &InspectorPanel::requestLoadVideo);
    btnRowV->addWidget(m_btnLoadVideo);

    m_btnUnloadVideo = new QPushButton("Hapus Video", secVideo);
    m_btnUnloadVideo->setStyleSheet(R"(
        QPushButton { background-color: #24141d; color: #ff5252; border: 1px solid #501e28; border-radius: 4px; padding: 5px; font-weight: bold; font-size: 10px; }
        QPushButton:hover { background-color: #ff5252; color: #ffffff; }
    )");
    connect(m_btnUnloadVideo, &QPushButton::clicked, this, &InspectorPanel::requestUnloadVideo);
    btnRowV->addWidget(m_btnUnloadVideo);
    vLay->addLayout(btnRowV);

    auto* vvolRow = new QHBoxLayout();
    auto* lblVVolText = new QLabel("Volume Video:", secVideo);
    lblVVolText->setStyleSheet("color: #8da4be; font-size: 11px;");
    vvolRow->addWidget(lblVVolText);

    m_sliderVideoVol = new QSlider(Qt::Horizontal, secVideo);
    m_sliderVideoVol->setRange(0, 100);
    m_sliderVideoVol->setValue(100);
    vvolRow->addWidget(m_sliderVideoVol);

    m_lblVideoVolVal = new QLabel("100%", secVideo);
    m_lblVideoVolVal->setFixedWidth(34);
    m_lblVideoVolVal->setStyleSheet("color: #ffffff; font-family: 'JetBrains Mono'; font-size: 10px;");
    vvolRow->addWidget(m_lblVideoVolVal);
    vLay->addLayout(vvolRow);

    connect(m_sliderVideoVol, &QSlider::valueChanged, this, [this](int v) {
        m_lblVideoVolVal->setText(QString("%1%").arg(v));
        emit videoVolumeChanged(v / 100.0f);
    });

    m_chkVideoMute = new QCheckBox("Mute Audio Video", secVideo);
    connect(m_chkVideoMute, &QCheckBox::toggled, this, &InspectorPanel::videoMuteToggled);
    vLay->addWidget(m_chkVideoMute);

    m_chkVideoPanel = new QCheckBox("Tampilkan Panel Video Preview", secVideo);
    connect(m_chkVideoPanel, &QCheckBox::toggled, this, &InspectorPanel::videoPreviewToggled);
    vLay->addWidget(m_chkVideoPanel);

    avLayout->addWidget(secVideo);

    // 4. Section: Otomasi Kreatif
    auto* secCreative = new QFrame(m_pageAudioVideo);
    secCreative->setStyleSheet("background-color: #090e17; border: 1px solid #182335; border-radius: 6px; padding: 6px;");
    auto* cLay = new QVBoxLayout(secCreative);
    cLay->setContentsMargins(8, 8, 8, 8);
    cLay->setSpacing(6);

    auto* lblCreativeTitle = new QLabel(QString::fromUtf8("Otomasi Kreatif (Creative Workflow)"), secCreative);
    lblCreativeTitle->setStyleSheet("color: #00e676; font-weight: bold; font-size: 11px;");
    cLay->addWidget(lblCreativeTitle);

    m_btnSyncBeats = new QPushButton(QString::fromUtf8("✦ Sinkronkan Klip ke Beat Musik"), secCreative);
    m_btnSyncBeats->setStyleSheet(R"(
        QPushButton { background-color: #1a2212; color: #00e676; border: 1px solid #28501e; border-radius: 4px; padding: 6px; font-weight: bold; font-size: 11px; }
        QPushButton:hover { background-color: #00e676; color: #081005; }
    )");
    connect(m_btnSyncBeats, &QPushButton::clicked, this, &InspectorPanel::autoSyncBeatsRequested);
    cLay->addWidget(m_btnSyncBeats);

    avLayout->addWidget(secCreative);
    avLayout->addStretch();

    scrollArea->setWidget(m_pageAudioVideo);
    m_stack->addWidget(scrollArea);
}

void InspectorPanel::setTrack(const QString& trackName, const QString& deviceType, int clipCount) {
    m_currentClip = nullptr;
    if (m_lblEmpty) m_lblEmpty->setVisible(false);
    if (m_cardTrackSettings) {
        m_cardTrackSettings->setVisible(true);
        if (m_editTrackName) m_editTrackName->setText(trackName);
        if (m_lblTrackDev) m_lblTrackDev->setText(QString("Tipe: %1 (%2)").arg(deviceType).arg(deviceType == "UMBRELLA" ? "1352 LEDs" : "200 LEDs"));
        if (m_lblTrackClips) m_lblTrackClips->setText(QString("Total: %1 Klip").arg(clipCount));
    }
    m_stack->setCurrentIndex(0);
}

void InspectorPanel::setAudioVideoState(const QString& audioPath, double audioDur, float audioVol, bool audioMuted,
                                        const QString& videoPath, double videoDur, float videoVol, bool videoMuted, bool videoVisible) {
    m_currentClip = nullptr;
    m_stack->setCurrentIndex(2);

    if (!audioPath.isEmpty()) {
        QString fn = QFileInfo(audioPath).fileName();
        m_lblAudioStatus->setText(QString("File: %1 (%2s)").arg(fn).arg(audioDur, 0, 'f', 1));
        m_lblAudioStatus->setStyleSheet("color: #00e5ff; font-weight: bold; font-size: 11px;");
    } else {
        m_lblAudioStatus->setText("File: Belum ada file audio");
        m_lblAudioStatus->setStyleSheet("color: #8da4be; font-size: 11px;");
    }

    if (m_sliderAudioVol) {
        m_sliderAudioVol->blockSignals(true);
        m_sliderAudioVol->setValue(static_cast<int>(std::round(audioVol * 100)));
        if (m_lblAudioVolVal) m_lblAudioVolVal->setText(QString("%1%").arg(static_cast<int>(std::round(audioVol * 100))));
        m_sliderAudioVol->blockSignals(false);
    }

    if (m_chkAudioMute) {
        m_chkAudioMute->blockSignals(true);
        m_chkAudioMute->setChecked(audioMuted);
        m_chkAudioMute->blockSignals(false);
    }

    if (!videoPath.isEmpty()) {
        QString fn = QFileInfo(videoPath).fileName();
        m_lblVideoStatus->setText(QString("File: %1 (%2s)").arg(fn).arg(videoDur, 0, 'f', 1));
        m_lblVideoStatus->setStyleSheet("color: #d500f9; font-weight: bold; font-size: 11px;");
    } else {
        m_lblVideoStatus->setText("File: Belum ada file video");
        m_lblVideoStatus->setStyleSheet("color: #8da4be; font-size: 11px;");
    }

    if (m_sliderVideoVol) {
        m_sliderVideoVol->blockSignals(true);
        m_sliderVideoVol->setValue(static_cast<int>(std::round(videoVol * 100)));
        if (m_lblVideoVolVal) m_lblVideoVolVal->setText(QString("%1%").arg(static_cast<int>(std::round(videoVol * 100))));
        m_sliderVideoVol->blockSignals(false);
    }

    if (m_chkVideoMute) {
        m_chkVideoMute->blockSignals(true);
        m_chkVideoMute->setChecked(videoMuted);
        m_chkVideoMute->blockSignals(false);
    }

    if (m_chkVideoPanel) {
        m_chkVideoPanel->blockSignals(true);
        m_chkVideoPanel->setChecked(videoVisible);
        m_chkVideoPanel->blockSignals(false);
    }
}

void InspectorPanel::setVideoPreviewChecked(bool checked) {
    if (m_chkVideoPanel) {
        m_chkVideoPanel->blockSignals(true);
        m_chkVideoPanel->setChecked(checked);
        m_chkVideoPanel->blockSignals(false);
    }
}

} // namespace Trisuka::UI
