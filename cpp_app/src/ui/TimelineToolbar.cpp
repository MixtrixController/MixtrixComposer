#include "TimelineToolbar.hpp"
#include <QHBoxLayout>
#include <QAction>

namespace Trisuka::UI {

static QString formatTime(double sec) {
    if (sec < 0.0) sec = 0.0;
    int minutes = static_cast<int>(sec / 60.0);
    int seconds = static_cast<int>(sec) % 60;
    int millis = static_cast<int>((sec - static_cast<int>(sec)) * 1000.0);
    return QString("%1:%2.%3")
        .arg(minutes, 2, 10, QChar('0'))
        .arg(seconds, 2, 10, QChar('0'))
        .arg(millis, 3, 10, QChar('0'));
}

TimelineToolbar::TimelineToolbar(QWidget* parent) : QWidget(parent) {
    setFixedHeight(38);
    setStyleSheet("background-color: #080c14; border-bottom: 1px solid rgba(0, 229, 255, 0.18); border-top-left-radius: 7px; border-top-right-radius: 7px;");
    setupUI();
}

void TimelineToolbar::setupUI() {
    auto* layout = new QHBoxLayout(this);
    layout->setContentsMargins(6, 2, 6, 2);
    layout->setSpacing(3);

    // 1. "+ New Device" Button with dropdown menu
    m_btnNewDevice = new QPushButton("+ New Device", this);
    m_btnNewDevice->setFixedWidth(102);
    m_btnNewDevice->setStyleSheet(R"(
        QPushButton {
            background-color: #0a2618;
            color: #00e676;
            border: 1px solid #125530;
            font-weight: bold;
            padding: 3px 2px 3px 6px;
            border-radius: 6px;
            font-size: 11px;
            text-align: left;
        }
        QPushButton:hover {
            background-color: #123d26;
            border-color: #00e676;
            color: #ffffff;
        }
        QPushButton::menu-indicator {
            subcontrol-origin: padding;
            subcontrol-position: right center;
            right: 4px;
        }
    )");
    m_btnNewDevice->setCursor(Qt::PointingHandCursor);

    m_menuNewDevice = new QMenu(this);
    auto* actUmb = m_menuNewDevice->addAction("Payung");
    connect(actUmb, &QAction::triggered, this, [this](){ emit addDeviceRequested("Payung", "UMBRELLA"); });
    auto* actWand = m_menuNewDevice->addAction("Leviwand");
    connect(actWand, &QAction::triggered, this, [this](){ emit addDeviceRequested("Leviwand", "LEVIWAND"); });
    m_btnNewDevice->setMenu(m_menuNewDevice);
    layout->addWidget(m_btnNewDevice);

    // 2. Playhead Time
    m_lblTime = new QLabel("00:00.000", this);
    m_lblTime->setFixedWidth(76);
    m_lblTime->setAlignment(Qt::AlignCenter);
    m_lblTime->setStyleSheet(R"(
        background-color: #0b1a28;
        color: #00e5ff;
        border: 1px solid #144060;
        border-radius: 6px;
        font-family: 'JetBrains Mono', Consolas, monospace;
        font-size: 11px;
        font-weight: bold;
        padding: 2px 1px;
    )");
    layout->addWidget(m_lblTime);

    // 3. Transport Vector Buttons
    m_btnPlay = new VectorButton(VectorButton::IconType::Play, this, 26, "Play (Space)");
    connect(m_btnPlay, &QPushButton::clicked, this, &TimelineToolbar::playClicked);
    layout->addWidget(m_btnPlay);

    m_btnPause = new VectorButton(VectorButton::IconType::Pause, this, 26, "Pause");
    connect(m_btnPause, &QPushButton::clicked, this, &TimelineToolbar::pauseClicked);
    layout->addWidget(m_btnPause);

    m_btnStop = new VectorButton(VectorButton::IconType::Stop, this, 26, "Stop");
    connect(m_btnStop, &QPushButton::clicked, this, &TimelineToolbar::stopClicked);
    layout->addWidget(m_btnStop);

    // 4. Magenta Range labels
    const QString rangeStyle = R"(
        background-color: #2b0b28;
        color: #d500f9;
        border: 1px solid #5a1458;
        border-radius: 6px;
        font-family: 'JetBrains Mono', Consolas, monospace;
        font-size: 11px;
        font-weight: bold;
        padding: 2px 1px;
    )";
    m_lblStartRange = new QLabel("00:00.000", this);
    m_lblStartRange->setFixedWidth(72);
    m_lblStartRange->setAlignment(Qt::AlignCenter);
    m_lblStartRange->setStyleSheet(rangeStyle);
    layout->addWidget(m_lblStartRange);

    m_lblEndRange = new QLabel("00:30.000", this);
    m_lblEndRange->setFixedWidth(72);
    m_lblEndRange->setAlignment(Qt::AlignCenter);
    m_lblEndRange->setStyleSheet(rangeStyle);
    layout->addWidget(m_lblEndRange);

    // 5. Play Bank (Disabled in empty state)
    m_btnPlayBank = new QPushButton("Play Bank", this);
    m_btnPlayBank->setEnabled(false);
    m_btnPlayBank->setStyleSheet(R"(
        QPushButton {
            background-color: #162030;
            color: #00e5ff;
            border: 1px solid #00b0ff;
            border-radius: 6px;
            padding: 3px 6px;
            font-size: 11px;
            font-weight: bold;
        }
        QPushButton:hover {
            background-color: #00e5ff;
            color: #090b10;
        }
        QPushButton:disabled {
            background-color: #121620;
            color: #434e66;
            border: 1px solid #1f2637;
        }
    )");
    connect(m_btnPlayBank, &QPushButton::clicked, this, [this]() {
        int idx = m_comboPlayBank->currentIndex();
        QString targetCode = QString("bank%1").arg(idx + 1);
        emit playBankRequested(targetCode);
    });
    layout->addWidget(m_btnPlayBank);

    m_comboPlayBank = new QComboBox(this);
    m_comboPlayBank->setMinimumWidth(70);
    m_comboPlayBank->addItems({"Bank 1", "Bank 2", "Bank 3", "Bank 4"});
    connect(m_comboPlayBank, QOverload<int>::of(&QComboBox::currentIndexChanged), this, [this](int) {
        updateBankPlayButtonState();
    });
    layout->addWidget(m_comboPlayBank);

    // 6. Global Brightness
    m_iconSun = new SunBrightnessIcon(this, 18);
    layout->addWidget(m_iconSun);

    m_comboBrightness = new QComboBox(this);
    m_comboBrightness->setMinimumWidth(62);
    m_comboBrightness->addItems({"25%", "50%", "75%", "100%"});
    m_comboBrightness->setCurrentText("100%");
    connect(m_comboBrightness, &QComboBox::currentTextChanged, this, [this](const QString& text){
        float val = text.left(text.length() - 1).toFloat() / 100.0f;
        emit brightnessChanged(val);
    });
    layout->addWidget(m_comboBrightness);

    // 7. Sequence Loop
    m_btnLoop = new VectorButton(VectorButton::IconType::Loop, this, 26, "Sequence Loop / Repeat");
    m_btnLoop->setCheckable(true);
    connect(m_btnLoop, &QPushButton::toggled, this, &TimelineToolbar::loopToggled);
    layout->addWidget(m_btnLoop);

    // 8. Beat Grid & Magnet
    m_btnBeatGrid = new QPushButton("✦ Beat Grid", this);
    m_btnBeatGrid->setCheckable(true);
    m_btnBeatGrid->setStyleSheet(R"(
        QPushButton {
            background-color: #101622;
            color: #8da4be;
            border: 1px solid #1f2a3c;
            border-radius: 6px;
            padding: 3px 6px;
            font-size: 11px;
            font-weight: 600;
        }
        QPushButton:hover {
            border-color: #00e5ff;
            color: #00e5ff;
        }
        QPushButton:checked {
            background-color: rgba(0, 229, 255, 0.18);
            color: #00f0ff;
            border: 1px solid #00f0ff;
            font-weight: bold;
        }
    )");
    connect(m_btnBeatGrid, &QPushButton::toggled, this, &TimelineToolbar::beatGridToggled);
    layout->addWidget(m_btnBeatGrid);

    auto* magnetCont = new QWidget(this);
    auto* magLay = new QHBoxLayout(magnetCont);
    magLay->setContentsMargins(0, 0, 0, 0);
    magLay->setSpacing(2);
    magLay->addWidget(new MagnetIconWidget(magnetCont, 15));
    m_chkMagnet = new QCheckBox("Magnet", magnetCont);
    m_chkMagnet->setChecked(true);
    m_chkMagnet->setStyleSheet("QCheckBox { color: #00e5ff; font-weight: bold; font-size: 11px; }");
    connect(m_chkMagnet, &QCheckBox::toggled, this, &TimelineToolbar::magnetToggled);
    magLay->addWidget(m_chkMagnet);
    layout->addWidget(magnetCont);

    layout->addStretch();

    // 9. Undo / Redo / Zoom
    m_btnUndo = new VectorButton(VectorButton::IconType::Undo, this, 26, "Undo (Ctrl+Z)");
    connect(m_btnUndo, &QPushButton::clicked, this, &TimelineToolbar::undoClicked);
    layout->addWidget(m_btnUndo);

    m_btnRedo = new VectorButton(VectorButton::IconType::Redo, this, 26, "Redo (Ctrl+Shift+Z)");
    connect(m_btnRedo, &QPushButton::clicked, this, &TimelineToolbar::redoClicked);
    layout->addWidget(m_btnRedo);

    m_btnZoomOut = new VectorButton(VectorButton::IconType::ZoomOut, this, 26, "Zoom Out");
    connect(m_btnZoomOut, &QPushButton::clicked, this, &TimelineToolbar::zoomOutClicked);
    layout->addWidget(m_btnZoomOut);

    m_btnZoomIn = new VectorButton(VectorButton::IconType::ZoomIn, this, 26, "Zoom In");
    connect(m_btnZoomIn, &QPushButton::clicked, this, &TimelineToolbar::zoomInClicked);
    layout->addWidget(m_btnZoomIn);

    m_chkVideo = new QCheckBox("Video:", this);
    m_chkVideo->setLayoutDirection(Qt::RightToLeft);
    m_chkVideo->setStyleSheet("QCheckBox { color: #8da4be; font-size: 11px; font-weight: bold; margin-left: 4px; } QCheckBox:hover { color: #00e5ff; }");
    connect(m_chkVideo, &QCheckBox::toggled, this, &TimelineToolbar::videoToggled);
    layout->addWidget(m_chkVideo);
}

void TimelineToolbar::setTime(double seconds) {
    m_lblTime->setText(formatTime(seconds));
}

void TimelineToolbar::setRange(double startSec, double endSec) {
    m_lblStartRange->setText(formatTime(startSec));
    m_lblEndRange->setText(formatTime(endSec));
}

void TimelineToolbar::setBankPlayState(bool isConnected, const QList<int>& bankCounts) {
    m_isDeviceConnected = isConnected;
    if (!bankCounts.isEmpty()) {
        m_bankCounts = bankCounts;
    }
    updateBankPlayButtonState();
}

void TimelineToolbar::setVideoChecked(bool checked) {
    if (m_chkVideo) {
        m_chkVideo->blockSignals(true);
        m_chkVideo->setChecked(checked);
        m_chkVideo->blockSignals(false);
    }
}

void TimelineToolbar::updateBankPlayButtonState() {
    int idx = m_comboPlayBank->currentIndex();
    int bankNum = idx + 1;
    int count = (idx < m_bankCounts.size()) ? m_bankCounts[idx] : 0;

    if (!m_isDeviceConnected) {
        m_btnPlayBank->setEnabled(false);
        m_btnPlayBank->setToolTip("Perangkat Trisuka Controller tidak terhubung.");
    } else if (count <= 0) {
        m_btnPlayBank->setEnabled(false);
        m_btnPlayBank->setToolTip(QString("Bank %1 kosong (0 file di controller).").arg(bankNum));
    } else {
        m_btnPlayBank->setEnabled(true);
        m_btnPlayBank->setToolTip(QString("Putar materi di Bank %1 (%2 file) pada controller.").arg(bankNum).arg(count));
    }
}

} // namespace Trisuka::UI
