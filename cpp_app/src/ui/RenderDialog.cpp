#include "RenderDialog.hpp"
#include <QFileInfo>
#include <QCoreApplication>
#include <QPixmap>
#include <QDir>
#include <QMessageBox>
#include <QFileDialog>
#include <thread>
#include "VectorIcons.hpp"

namespace Trisuka::UI {

const std::vector<BankTarget> RenderDialog::s_bankTargets = {
    {"bank1", "Bank 1 (Pink)", "#ff66cc", 0},
    {"bank2", "Bank 2 (Biru)", "#00e5ff", 1},
    {"bank3", "Bank 3 (Hijau)", "#00e676", 2},
    {"bank4", "Bank 4 (Orange)", "#ff9900", 3}
};

RenderDialog::RenderDialog(
    const std::vector<Trisuka::Model::DeviceTrack>& tracks,
    double startRange,
    double endRange,
    int fps,
    QWidget* parent
) : QDialog(parent),
    m_tracks(tracks),
    m_startRange(startRange),
    m_endRange(endRange),
    m_fps(fps)
{
    setWindowTitle("Render ke Controller Bank");
    setWindowFlags(Qt::Dialog | Qt::FramelessWindowHint);
    setAttribute(Qt::WA_TranslucentBackground, true);
    setStyleSheet("QDialog { background-color: rgba(5, 7, 11, 0.75); }");

    if (parent) {
        resize(parent->size());
    } else {
        setFixedSize(920, 580);
    }

    auto* dialogLayout = new QVBoxLayout(this);
    dialogLayout->setContentsMargins(0, 0, 0, 0);
    dialogLayout->setAlignment(Qt::AlignCenter);

    // Main Card Frame (920x580)
    m_card = new QFrame(this);
    m_card->setObjectName("uploadCard");
    m_card->setFixedSize(920, 580);
    m_card->setStyleSheet(
        "QFrame#uploadCard {"
        "   background-color: #0c1017;"
        "   border: 2px solid #1f2637;"
        "   border-radius: 12px;"
        "}"
    );
    dialogLayout->addWidget(m_card);

    auto* mainLayout = new QVBoxLayout(m_card);
    mainLayout->setContentsMargins(14, 12, 14, 12);
    mainLayout->setSpacing(10);

    // 1. Header Bar
    auto* headerBar = new QHBoxLayout();
    headerBar->setContentsMargins(4, 0, 4, 0);

    QString bannerPath = QDir::currentPath() + "/assets/icons/header_banner.png";
    if (!QFileInfo::exists(bannerPath)) {
        bannerPath = QCoreApplication::applicationDirPath() + "/assets/icons/header_banner.png";
    }

    if (QFileInfo::exists(bannerPath)) {
        auto* lblBanner = new QLabel(m_card);
        QPixmap pix(bannerPath);
        lblBanner->setPixmap(pix.scaledToHeight(26, Qt::SmoothTransformation));
        lblBanner->setStyleSheet("background: transparent; border: none; margin-right: 6px;");
        headerBar->addWidget(lblBanner);
    } else {
        auto* lblTitle = new QLabel("Render & Controller Uploader", m_card);
        lblTitle->setStyleSheet("color: #ffffff; font-weight: bold; font-size: 15px; background: transparent; border: none;");
        headerBar->addWidget(lblTitle);
    }

    auto* lblSub = new QLabel("— High-Speed USB CDC Matrix Streamer", m_card);
    lblSub->setStyleSheet("color: #888888; font-size: 11px; background: transparent; border: none; margin-left: 6px;");
    headerBar->addWidget(lblSub);
    headerBar->addStretch();

    auto* btnClose = new VectorButton(VectorButton::IconType::CloseX, m_card, 28, "Tutup (Esc)");
    connect(btnClose, &QPushButton::clicked, this, &QDialog::reject);
    headerBar->addWidget(btnClose);

    mainLayout->addLayout(headerBar);

    // 2. Splitters: Left Splitter (Col 1 & Col 2), Right Frame (Col 3)
    m_mainSplitter = new QSplitter(Qt::Horizontal, m_card);
    m_mainSplitter->setStyleSheet(
        "QSplitter::handle:horizontal {"
        "   background-color: #1f2637; width: 6px; margin: 4px 1px; border-radius: 3px;"
        "}"
        "QSplitter::handle:horizontal:hover { background-color: #00e5ff; }"
    );

    m_leftSplitter = new QSplitter(Qt::Horizontal, m_mainSplitter);
    m_leftSplitter->setStyleSheet(
        "QSplitter::handle:horizontal {"
        "   background-color: #1f2637; width: 6px; margin: 4px 1px; border-radius: 3px;"
        "}"
        "QSplitter::handle:horizontal:hover { background-color: #00e5ff; }"
    );

    // Column 1: Select Track & Hardware Mode Settings
    auto* col1Frame = new QFrame(m_leftSplitter);
    col1Frame->setStyleSheet("background-color: #121620; border: 1px solid #1f2637; border-radius: 8px;");
    auto* col1Layout = new QVBoxLayout(col1Frame);
    col1Layout->setContentsMargins(10, 10, 10, 10);
    col1Layout->setSpacing(6);

    auto* lblTrackHeader = new QLabel("Select device track:", col1Frame);
    lblTrackHeader->setStyleSheet("color: #cccccc; font-weight: bold; font-size: 11px;");
    col1Layout->addWidget(lblTrackHeader);

    m_listTracks = new QListWidget(col1Frame);
    m_listTracks->setMinimumWidth(240);
    m_listTracks->setStyleSheet(
        "QListWidget {"
        "   background-color: #0b0e14; border: 1px solid #1f2637; border-radius: 6px; color: #ffffff; font-weight: 500; font-size: 11px;"
        "}"
        "QListWidget::item { padding: 6px 8px; border-radius: 4px; }"
        "QListWidget::item:selected { background-color: #00e5ff; color: #000000; font-weight: bold; }"
    );
    connect(m_listTracks, &QListWidget::currentRowChanged, this, &RenderDialog::onTrackSelected);
    col1Layout->addWidget(m_listTracks, 1);

    // Payung Dual-Channel (P1/P2) mode selector
    m_frameUmbrellaMode = new QFrame(col1Frame);
    m_frameUmbrellaMode->setStyleSheet("background-color: #161b26; border-radius: 4px; padding: 4px;");
    auto* umbLayout = new QVBoxLayout(m_frameUmbrellaMode);
    umbLayout->setContentsMargins(6, 6, 6, 6);
    umbLayout->setSpacing(4);
    auto* lblUmbTitle = new QLabel("Payung Channel Mode:", m_frameUmbrellaMode);
    lblUmbTitle->setStyleSheet("color: #00e5ff; font-weight: bold; font-size: 10px;");
    umbLayout->addWidget(lblUmbTitle);
    m_comboChannelMode = new QComboBox(m_frameUmbrellaMode);
    m_comboChannelMode->addItems({
        "Full Matrix P1+P2 (1,352 LEDs)",
        "Channel P1 Only (Rows 0-22, 990 LEDs)",
        "Channel P2 Only (Rows 23-32, 362 LEDs)"
    });
    m_comboChannelMode->setStyleSheet("QComboBox { background-color: #0d1117; border: 1px solid #1f2637; color: #ffffff; font-size: 10px; padding: 3px; border-radius: 3px; }");
    umbLayout->addWidget(m_comboChannelMode);
    col1Layout->addWidget(m_frameUmbrellaMode);

    // Leviwand Mode selector
    m_frameLeviwandMode = new QFrame(col1Frame);
    m_frameLeviwandMode->setStyleSheet("background-color: #161b26; border-radius: 4px; padding: 4px;");
    auto* lvmLayout = new QVBoxLayout(m_frameLeviwandMode);
    lvmLayout->setContentsMargins(6, 6, 6, 6);
    lvmLayout->setSpacing(4);
    auto* lblModeTitle = new QLabel("Leviwand Mode:", m_frameLeviwandMode);
    lblModeTitle->setStyleSheet("color: #00e5ff; font-weight: bold; font-size: 10px;");
    lvmLayout->addWidget(lblModeTitle);
    m_comboLeviwandMode = new QComboBox(m_frameLeviwandMode);
    m_comboLeviwandMode->addItems({
        "Smart Dual-Mode Hybrid (41.760 B)",
        "Single Mode 1: Orbit Saja (20.880 B)",
        "Single Mode 2: Spin 360° Saja (20.880 B)"
    });
    m_comboLeviwandMode->setStyleSheet("QComboBox { background-color: #0d1117; border: 1px solid #1f2637; color: #ffffff; font-size: 10px; padding: 3px; border-radius: 3px; }");
    lvmLayout->addWidget(m_comboLeviwandMode);
    col1Layout->addWidget(m_frameLeviwandMode);

    // FPS & Encryption Options
    auto* optFrame = new QFrame(col1Frame);
    optFrame->setStyleSheet("background-color: #141924; border-radius: 4px; padding: 4px;");
    auto* optLayout = new QVBoxLayout(optFrame);
    optLayout->setContentsMargins(6, 6, 6, 6);
    optLayout->setSpacing(4);

    auto* fpsRow = new QHBoxLayout();
    auto* lblFps = new QLabel("FPS Target:", optFrame);
    lblFps->setStyleSheet("color: #8899aa; font-size: 10px;");
    fpsRow->addWidget(lblFps);
    m_comboFps = new QComboBox(optFrame);
    m_comboFps->addItems({"25 FPS (Broadcast)", "30 FPS", "60 FPS"});
    m_comboFps->setStyleSheet("QComboBox { background-color: #0d1117; border: 1px solid #1f2637; color: #ffffff; font-size: 10px; padding: 2px; }");
    fpsRow->addWidget(m_comboFps);
    optLayout->addLayout(fpsRow);

    auto* encRow = new QHBoxLayout();
    m_chkEncrypt = new QCheckBox("XOR Key Scramble", optFrame);
    m_chkEncrypt->setStyleSheet("color: #d500f9; font-size: 10px; font-weight: bold;");
    encRow->addWidget(m_chkEncrypt);
    m_txtEncryptKey = new QLineEdit("TRZK", optFrame);
    m_txtEncryptKey->setFixedWidth(60);
    m_txtEncryptKey->setPlaceholderText("Key");
    m_txtEncryptKey->setStyleSheet("QLineEdit { background-color: #0d1117; border: 1px solid #1f2637; color: #ffffff; font-size: 10px; padding: 2px; }");
    encRow->addWidget(m_txtEncryptKey);
    optLayout->addLayout(encRow);

    col1Layout->addWidget(optFrame);
    m_leftSplitter->addWidget(col1Frame);

    // Column 2: Select Device / COM Port & USB Settings
    auto* col2Frame = new QFrame(m_leftSplitter);
    col2Frame->setStyleSheet("background-color: #121620; border: 1px solid #1f2637; border-radius: 8px;");
    auto* col2Layout = new QVBoxLayout(col2Frame);
    col2Layout->setContentsMargins(10, 10, 10, 10);
    col2Layout->setSpacing(6);

    auto* devHeaderRow = new QHBoxLayout();
    auto* lblDevHeader = new QLabel("Select controller port:", col2Frame);
    lblDevHeader->setStyleSheet("color: #00e5ff; font-weight: bold; font-size: 11px;");
    devHeaderRow->addWidget(lblDevHeader);
    devHeaderRow->addStretch();

    m_chkActive = new QCheckBox("Active", col2Frame);
    m_chkActive->setChecked(true);
    m_chkActive->setStyleSheet("color: #00e676; font-size: 11px; font-weight: bold;");
    devHeaderRow->addWidget(m_chkActive);
    col2Layout->addLayout(devHeaderRow);

    m_listDevices = new QListWidget(col2Frame);
    m_listDevices->setMinimumWidth(250);
    m_listDevices->setStyleSheet(
        "QListWidget {"
        "   background-color: #121620; border: 1px solid #1f2637; border-radius: 6px; color: #ffffff; font-size: 11px;"
        "}"
        "QListWidget::item { padding: 6px 8px; border-radius: 4px; }"
        "QListWidget::item:selected { background-color: #00e5ff; color: #000000; font-weight: bold; }"
    );
    connect(m_listDevices, &QListWidget::currentRowChanged, this, &RenderDialog::onDeviceSelected);
    col2Layout->addWidget(m_listDevices, 1);

    auto* chunkRow = new QHBoxLayout();
    auto* lblChunk = new QLabel("Block Transfer:", col2Frame);
    lblChunk->setStyleSheet("color: #8899aa; font-size: 10px;");
    chunkRow->addWidget(lblChunk);
    m_comboChunkSize = new QComboBox(col2Frame);
    m_comboChunkSize->addItems({
        "65536 B (64 KB Ultra Speed)",
        "32768 B (32 KB Turbo)",
        "16384 B (16 KB Fast)",
        "4096 B (Legacy Safe)"
    });
    m_comboChunkSize->setStyleSheet("QComboBox { background-color: #0d1117; border: 1px solid #1f2637; color: #ffffff; font-size: 10px; padding: 2px; }");
    chunkRow->addWidget(m_comboChunkSize);
    col2Layout->addLayout(chunkRow);

    m_btnScanDevices = new QPushButton("Scan Hardware", col2Frame);
    m_btnScanDevices->setCursor(Qt::PointingHandCursor);
    m_btnScanDevices->setStyleSheet(
        "QPushButton {"
        "   background-color: #161c28; color: #e0e8f5; border: 1px solid #283650; border-radius: 4px; padding: 6px; font-size: 11px; font-weight: 500;"
        "}"
        "QPushButton:hover { background-color: #1e283a; border-color: #00e5ff; color: #00e5ff; }"
    );
    connect(m_btnScanDevices, &QPushButton::clicked, this, &RenderDialog::scanDevices);
    col2Layout->addWidget(m_btnScanDevices);
    m_leftSplitter->addWidget(col2Frame);

    m_mainSplitter->addWidget(m_leftSplitter);

    // Column 3: Select Bank & Actions
    auto* rightFrame = new QFrame(m_mainSplitter);
    rightFrame->setStyleSheet("background-color: #121620; border: 1px solid #1f2637; border-radius: 8px;");
    auto* rightLayout = new QVBoxLayout(rightFrame);
    rightLayout->setContentsMargins(10, 8, 10, 8);
    rightLayout->setSpacing(8);

    auto* lblBankHeader = new QLabel("Select target bank:", rightFrame);
    lblBankHeader->setStyleSheet("color: #d500f9; font-weight: bold; font-size: 11px;");
    rightLayout->addWidget(lblBankHeader);

    m_listBanks = new QListWidget(rightFrame);
    m_listBanks->setStyleSheet(
        "QListWidget {"
        "   background-color: #0d1118; border: 1px solid #1f2637; border-radius: 6px; color: #ffffff;"
        "}"
        "QListWidget::item { padding: 8px 10px; border-radius: 4px; margin-bottom: 2px; }"
        "QListWidget::item:selected { background-color: #00e5ff; color: #000000; font-weight: bold; }"
    );
    connect(m_listBanks, &QListWidget::currentRowChanged, this, &RenderDialog::onBankSelected);
    rightLayout->addWidget(m_listBanks, 1);

    // Bottom Action Card
    auto* bottomCard = new QFrame(rightFrame);
    bottomCard->setStyleSheet("background-color: #161c28; border-radius: 6px; padding: 6px;");
    auto* brLayout = new QVBoxLayout(bottomCard);
    brLayout->setContentsMargins(8, 8, 8, 8);
    brLayout->setSpacing(6);

    m_lblConnStatus = new QLabel("● No device connected", bottomCard);
    m_lblConnStatus->setStyleSheet("color: #ff5252; font-weight: bold; font-size: 11px;");
    brLayout->addWidget(m_lblConnStatus);

    m_progressBar = new QProgressBar(bottomCard);
    m_progressBar->setFixedHeight(8);
    m_progressBar->setTextVisible(false);
    m_progressBar->setStyleSheet(
        "QProgressBar { background-color: #0d1118; border-radius: 4px; }"
        "QProgressBar::chunk { background-color: #00e5ff; border-radius: 4px; }"
    );
    m_progressBar->setVisible(false);
    brLayout->addWidget(m_progressBar);

    m_lblUploadStatus = new QLabel("", bottomCard);
    m_lblUploadStatus->setStyleSheet("color: #aaaaaa; font-size: 10px;");
    brLayout->addWidget(m_lblUploadStatus);

    auto* actionBtnRow = new QHBoxLayout();
    actionBtnRow->setSpacing(6);

    m_btnDeleteBank = new QPushButton("Hapus Bank", bottomCard);
    m_btnDeleteBank->setCursor(Qt::PointingHandCursor);
    m_btnDeleteBank->setToolTip("Kosongkan file pada bank terpilih di controller");
    m_btnDeleteBank->setStyleSheet(
        "QPushButton { background-color: #241118; color: #ff5277; border: 1px solid #66182a; font-weight: bold; padding: 7px 10px; border-radius: 5px; font-size: 11px; }"
        "QPushButton:hover { background-color: #d32f2f; color: #ffffff; border-color: #ff5252; }"
    );
    connect(m_btnDeleteBank, &QPushButton::clicked, this, &RenderDialog::onDeleteBankClicked);
    actionBtnRow->addWidget(m_btnDeleteBank);

    m_btnExportBin = new QPushButton("Export .bin...", bottomCard);
    m_btnExportBin->setCursor(Qt::PointingHandCursor);
    m_btnExportBin->setToolTip("Simpan file binary stream mentah ke harddisk komputer");
    m_btnExportBin->setStyleSheet(
        "QPushButton { background-color: #121e2d; color: #64b5f6; border: 1px solid #1e3a5f; font-weight: bold; padding: 7px 10px; border-radius: 5px; font-size: 11px; }"
        "QPushButton:hover { background-color: #1976d2; color: #ffffff; border-color: #64b5f6; }"
    );
    connect(m_btnExportBin, &QPushButton::clicked, this, &RenderDialog::exportBinFile);
    actionBtnRow->addWidget(m_btnExportBin);

    m_btnCancelUpload = new QPushButton("✕ Batal", bottomCard);
    m_btnCancelUpload->setCursor(Qt::PointingHandCursor);
    m_btnCancelUpload->setStyleSheet(
        "QPushButton { background-color: #3b1419; color: #ff5252; border: 1px solid #ff5252; font-weight: bold; padding: 7px 10px; border-radius: 5px; font-size: 11px; }"
        "QPushButton:hover { background-color: #ff5252; color: #ffffff; }"
    );
    m_btnCancelUpload->setVisible(false);
    connect(m_btnCancelUpload, &QPushButton::clicked, this, &RenderDialog::cancelRender);
    actionBtnRow->addWidget(m_btnCancelUpload);

    m_btnExecuteUpload = new QPushButton("Render ke Bank", bottomCard);
    m_btnExecuteUpload->setCursor(Qt::PointingHandCursor);
    m_btnExecuteUpload->setStyleSheet(
        "QPushButton { background-color: #00e5ff; color: #000000; font-weight: bold; padding: 7px 14px; border-radius: 5px; font-size: 11px; }"
        "QPushButton:hover { background-color: #33ebff; }"
        "QPushButton:disabled { background-color: #1f2637; color: #55627a; }"
    );
    connect(m_btnExecuteUpload, &QPushButton::clicked, this, &RenderDialog::startRenderAndUpload);
    actionBtnRow->addWidget(m_btnExecuteUpload, 1);

    brLayout->addLayout(actionBtnRow);
    rightLayout->addWidget(bottomCard);

    m_mainSplitter->addWidget(rightFrame);

    m_leftSplitter->setSizes({260, 260});
    m_mainSplitter->setSizes({520, 370});
    mainLayout->addWidget(m_mainSplitter, 1);

    // Initial Population
    populateTracks();
    populateBanks();
    scanDevices();
}

RenderDialog::~RenderDialog() {
    cancelRender();
}

void RenderDialog::populateTracks() {
    m_listTracks->clear();
    for (size_t i = 0; i < m_tracks.size(); ++i) {
        auto* item = new QListWidgetItem(QString("%1 (%2)")
                                             .arg(m_tracks[i].name)
                                             .arg(m_tracks[i].deviceType == "UMBRELLA" ? "Payung Hologram" : "Leviwand"));
        m_listTracks->addItem(item);
    }

    if (!m_tracks.empty()) {
        m_listTracks->setCurrentRow(0);
        onTrackSelected(0);
    } else {
        m_frameLeviwandMode->setVisible(false);
        m_frameUmbrellaMode->setVisible(false);
    }
}

void RenderDialog::populateBanks(const QList<int>& bankCounts) {
    m_listBanks->clear();
    for (const auto& b : s_bankTargets) {
        QString countSuffix = "  [Kosong]";
        if (b.bankIdx < bankCounts.size() && bankCounts[b.bankIdx] > 0) {
            countSuffix = QString("  [1 File Aktif]");
        }
        auto* item = new QListWidgetItem(b.label + countSuffix);
        item->setForeground(QColor(b.badgeColor));
        m_listBanks->addItem(item);
    }
    m_listBanks->setCurrentRow(0);
    m_selectedTargetCode = s_bankTargets[0].code;
}

void RenderDialog::scanDevices() {
    m_listDevices->clear();

    // 1. Always offer Virtual Simulation Port
    auto* itemSim = new QListWidgetItem("SIMULATION (Simulasi Virtual Memory)");
    itemSim->setForeground(QColor("#00e5ff"));
    m_listDevices->addItem(itemSim);

    m_detectedPorts = Trisuka::Core::SerialDeviceScanner::scanPorts(true);
    for (const auto& p : m_detectedPorts) {
        QString label = QString("%1 (%2)").arg(p.port, p.ssid);
        if (p.sdReady) {
            label += " [SD Ready]";
        }
        auto* item = new QListWidgetItem(label);
        m_listDevices->addItem(item);
    }

    if (m_detectedPorts.isEmpty()) {
        m_listDevices->setCurrentRow(0);
        onDeviceSelected(0);
    } else {
        m_listDevices->setCurrentRow(1);
        onDeviceSelected(1);
    }
}

void RenderDialog::onTrackSelected(int row) {
    if (row < 0 || row >= static_cast<int>(m_tracks.size())) return;
    m_selectedTrackIdx = row;
    bool isLeviwand = (m_tracks[row].deviceType.toUpper() == "LEVIWAND");
    m_frameLeviwandMode->setVisible(isLeviwand);
    m_frameUmbrellaMode->setVisible(!isLeviwand);
}

void RenderDialog::onDeviceSelected(int row) {
    if (row <= 0) {
        m_selectedPort = "SIMULATION";
        m_selectedDeviceInfo = {};
        populateBanks();
    } else {
        int devIdx = row - 1;
        if (devIdx < m_detectedPorts.size()) {
            m_selectedDeviceInfo = m_detectedPorts[devIdx];
            m_selectedPort = m_selectedDeviceInfo.port;
            populateBanks(m_selectedDeviceInfo.bankCounts);
        }
    }
    updateConnectionStatus();
}

void RenderDialog::onBankSelected(int row) {
    if (row >= 0 && row < static_cast<int>(s_bankTargets.size())) {
        m_selectedTargetCode = s_bankTargets[row].code;
    }
}

void RenderDialog::updateConnectionStatus() {
    if (m_selectedPort == "SIMULATION" || m_selectedPort.isEmpty()) {
        m_lblConnStatus->setText("● Mode Simulasi (Virtual RAM)");
        m_lblConnStatus->setStyleSheet("color: #00e5ff; font-weight: bold; font-size: 11px;");
    } else {
        QString text = QString("● Terhubung ke %1 (%2)").arg(m_selectedPort, m_selectedDeviceInfo.ssid);
        if (m_selectedDeviceInfo.sdReady) {
            text += " [SD Ready]";
            m_lblConnStatus->setStyleSheet("color: #00e676; font-weight: bold; font-size: 11px;");
        } else {
            text += " [SD Belum Siap / FAT32]";
            m_lblConnStatus->setStyleSheet("color: #ff9900; font-weight: bold; font-size: 11px;");
        }
        m_lblConnStatus->setText(text);
    }
}

void RenderDialog::setUiFrozen(bool frozen) {
    if (parentWidget()) {
        parentWidget()->setEnabled(!frozen);
    }
    m_listTracks->setEnabled(!frozen);
    m_listDevices->setEnabled(!frozen);
    m_listBanks->setEnabled(!frozen);
    m_btnScanDevices->setEnabled(!frozen);
    m_btnDeleteBank->setEnabled(!frozen);
    m_btnExportBin->setEnabled(!frozen);
    m_btnExecuteUpload->setEnabled(!frozen);
    m_btnCancelUpload->setVisible(frozen);
    m_btnCancelUpload->setEnabled(frozen);
    m_progressBar->setVisible(frozen);
}

Trisuka::Core::RenderSettings RenderDialog::getRenderSettings() const {
    Trisuka::Core::RenderSettings settings;
    settings.startT = m_startRange;
    settings.endT = m_endRange;

    int fpsIdx = m_comboFps->currentIndex();
    if (fpsIdx == 1) settings.fps = 30;
    else if (fpsIdx == 2) settings.fps = 60;
    else settings.fps = 25;

    settings.leviwandMode = m_comboLeviwandMode->currentIndex();
    settings.channelMode = m_comboChannelMode->currentIndex();
    settings.encrypt = m_chkEncrypt->isChecked();
    settings.encryptionKey = m_txtEncryptKey->text().toUtf8();
    if (settings.encryptionKey.isEmpty()) {
        settings.encryptionKey = "TRZK";
    }
    return settings;
}

void RenderDialog::exportBinFile() {
    if (m_tracks.empty() || m_selectedTrackIdx >= static_cast<int>(m_tracks.size())) {
        QMessageBox::warning(this, "Export", "Pilih device / track terlebih dahulu.");
        return;
    }

    QString savePath = QFileDialog::getSaveFileName(
        this,
        "Simpan File Binary (.bin / .trzk)",
        QString("%1_%2.bin").arg(m_selectedTargetCode, m_tracks[m_selectedTrackIdx].name.replace(" ", "_")),
        "Binary Files (*.bin);;Trisuka Animation (*.trzk);;All Files (*.*)"
    );
    if (savePath.isEmpty()) return;

    m_isCancelled.store(false);
    setUiFrozen(true);
    m_progressBar->setValue(0);
    m_lblUploadStatus->setText("Merender file binary ke disk...");

    const auto* track = &m_tracks[m_selectedTrackIdx];
    Trisuka::Core::RenderSettings settings = getRenderSettings();
    bool isTrzk = savePath.endsWith(".trzk", Qt::CaseInsensitive);

    std::thread([this, track, settings, savePath, isTrzk]() {
        Trisuka::Core::BinaryRenderer renderer;
        QByteArray buffer;
        if (isTrzk) {
            buffer = renderer.renderTrzkTrack(
                track,
                settings,
                m_isCancelled,
                [this](qint64 curr, qint64 tot, double pct, double fps, const QString& status) {
                    QMetaObject::invokeMethod(this, [this, curr, tot, pct, fps, status]() {
                        onUploadProgress(curr, tot, pct, fps, status);
                    });
                }
            );
        } else {
            buffer = renderer.renderTrack(
                track,
                settings,
                m_isCancelled,
                [this](qint64 curr, qint64 tot, double pct, double fps, const QString& status) {
                    QMetaObject::invokeMethod(this, [this, curr, tot, pct, fps, status]() {
                        onUploadProgress(curr, tot, pct, fps, status);
                    });
                }
            );
        }

        if (m_isCancelled.load()) {
            QMetaObject::invokeMethod(this, [this]() {
                setUiFrozen(false);
                m_progressBar->setVisible(false);
                m_lblUploadStatus->setText("Export dibatalkan.");
            });
            return;
        }

        if (buffer.isEmpty()) {
            QMetaObject::invokeMethod(this, [this]() {
                setUiFrozen(false);
                m_progressBar->setVisible(false);
                QMessageBox::critical(this, "Export Gagal", "Gagal merender frame (buffer kosong).");
            });
            return;
        }

        QFile outFile(savePath);
        bool ok = outFile.open(QIODevice::WriteOnly) && (outFile.write(buffer) == buffer.size());
        outFile.close();

        QMetaObject::invokeMethod(this, [this, ok, savePath, buffer]() {
            setUiFrozen(false);
            m_progressBar->setVisible(false);
            if (ok) {
                QMessageBox::information(
                    this, "Export Berhasil",
                    QString("File binary berhasil disimpan ke:\n%1\nTotal: %2 bytes")
                        .arg(savePath)
                        .arg(buffer.size())
                );
                m_lblUploadStatus->setText(QString("Berhasil disimpan: %1").arg(QFileInfo(savePath).fileName()));
            } else {
                QMessageBox::critical(this, "Export Gagal", "Tidak dapat menulis file ke disk.");
            }
        });
    }).detach();
}

void RenderDialog::startRenderAndUpload() {
    if (m_tracks.empty() || m_selectedTrackIdx >= static_cast<int>(m_tracks.size())) {
        QMessageBox::warning(this, "Render", "Pilih device / track terlebih dahulu.");
        return;
    }

    if (!m_chkActive->isChecked()) {
        QMessageBox::warning(this, "Render", "Device tidak aktif (centang checkbox 'Active').");
        return;
    }

    m_isCancelled.store(false);
    setUiFrozen(true);
    m_progressBar->setValue(0);
    m_lblUploadStatus->setText("Merender frame di memori (RAM)...");

    const auto* track = &m_tracks[m_selectedTrackIdx];
    Trisuka::Core::RenderSettings settings = getRenderSettings();
    bool isSim = (m_selectedPort == "SIMULATION" || m_selectedPort.isEmpty());
    int chunkSize = 65536;
    if (m_comboChunkSize->currentIndex() == 1) chunkSize = 32768;
    else if (m_comboChunkSize->currentIndex() == 2) chunkSize = 16384;
    else if (m_comboChunkSize->currentIndex() == 3) chunkSize = 4096;

    // Asynchronous render in background thread
    std::thread([this, track, settings, isSim, chunkSize]() {
        Trisuka::Core::BinaryRenderer renderer;
        QByteArray buffer = renderer.renderTrack(
            track,
            settings,
            m_isCancelled,
            [this](qint64 curr, qint64 tot, double pct, double fps, const QString& status) {
                QMetaObject::invokeMethod(this, [this, curr, tot, pct, fps, status]() {
                    onUploadProgress(curr, tot, pct, fps, status);
                });
            }
        );

        if (m_isCancelled.load()) {
            QMetaObject::invokeMethod(this, [this]() {
                onUploadFinished(false, "Render dibatalkan oleh pengguna.");
            });
            return;
        }

        if (buffer.isEmpty()) {
            QMetaObject::invokeMethod(this, [this]() {
                onUploadFinished(false, "Gagal merender frame (buffer kosong).");
            });
            return;
        }

        // Start serial streaming on QThread
        QMetaObject::invokeMethod(this, [this, buffer, isSim, chunkSize]() {
            QString clipFilename = QString("%1.bin").arg(m_selectedTargetCode);

            m_uploadWorker = new Trisuka::Core::SerialUploaderWorker(
                m_selectedPort,
                m_selectedTargetCode,
                clipFilename,
                buffer,
                921600, // 921,600 baud (Firmware v0.1.0 High-Speed Standard for CDC & CH340)
                chunkSize,
                isSim,
                this
            );

            connect(m_uploadWorker, &Trisuka::Core::SerialUploaderWorker::progress,
                    this, [this](qint64 c, qint64 t, double p, double kbps, const QString& st) {
                double totalPct = 50.0 + (p * 0.5); // 50..100%
                onUploadProgress(c, t, totalPct, kbps, st);
            });

            connect(m_uploadWorker, &Trisuka::Core::SerialUploaderWorker::finished,
                    this, &RenderDialog::onUploadFinished);

            m_uploadWorker->start();
        });
    }).detach();
}

void RenderDialog::cancelRender() {
    m_isCancelled.store(true);
    if (m_uploadWorker && m_uploadWorker->isRunning()) {
        m_uploadWorker->cancel();
    }
    m_lblUploadStatus->setText("Membatalkan proses...");
    m_btnCancelUpload->setEnabled(false);
}

void RenderDialog::onDeleteBankClicked() {
    auto res = QMessageBox::question(
        this,
        "Konfirmasi Hapus Bank",
        QString("Apakah Anda yakin ingin menghapus semua file animasi di '%1'?\n\n"
                "Semua file pada target ini di Trisuka Controller / SD Card akan dikosongkan.")
            .arg(m_selectedTargetCode),
        QMessageBox::Yes | QMessageBox::No,
        QMessageBox::No
    );
    if (res != QMessageBox::Yes) {
        return;
    }

    bool isSim = (m_selectedPort == "SIMULATION" || m_selectedPort.isEmpty());
    auto [ok, msg] = Trisuka::Core::SerialDeviceScanner::clearBank(
        m_selectedPort,
        m_selectedTargetCode,
        921600,
        isSim
    );

    if (ok) {
        // Reset bank counts in UI
        for (size_t i = 0; i < s_bankTargets.size(); ++i) {
            if (s_bankTargets[i].code == m_selectedTargetCode) {
                if (static_cast<int>(i) < m_selectedDeviceInfo.bankCounts.size()) {
                    m_selectedDeviceInfo.bankCounts[static_cast<int>(i)] = 0;
                }
            }
        }
        populateBanks(m_selectedDeviceInfo.bankCounts);
        m_lblUploadStatus->setText(QString("[OK] %1").arg(msg));
        m_lblUploadStatus->setStyleSheet("color: #00e676; font-size: 11px; font-weight: bold;");
    } else {
        m_lblUploadStatus->setText(QString("[ERROR] %1").arg(msg));
        m_lblUploadStatus->setStyleSheet("color: #ff5252; font-size: 11px; font-weight: bold;");
    }
}

void RenderDialog::onUploadProgress(qint64 curr, qint64 total, double pct, double kbps, const QString& status) {
    Q_UNUSED(curr);
    Q_UNUSED(total);
    m_progressBar->setValue(static_cast<int>(pct));
    QString speedStr = (kbps >= 1024.0) ? QString("%1 MB/s").arg(kbps / 1024.0, 0, 'f', 2)
                                        : QString("%1 KB/s").arg(kbps, 0, 'f', 1);
    m_lblUploadStatus->setText(QString("%1 (%2)").arg(status, speedStr));
}

void RenderDialog::onUploadFinished(bool success, const QString& message) {
    setUiFrozen(false);
    m_progressBar->setVisible(false);
    m_lblUploadStatus->setText(message);

    if (m_uploadWorker) {
        m_uploadWorker->deleteLater();
        m_uploadWorker = nullptr;
    }

    if (success) {
        bool isSim = (m_selectedPort == "SIMULATION" || m_selectedPort.isEmpty());
        if (isSim) {
            QMessageBox::information(
                this, "Render Selesai (Simulasi)",
                QString("%1\n\nPERINGATAN: Mode Simulasi aktif, file binary TIDAK ditulis ke kartu SD fisik.\n"
                        "Untuk menyimpan file ke kartu SD fisik controller, pastikan Trisuka Controller dicolokkan ke USB PC dan pilih port COM fisiknya (misal: COM21).")
                    .arg(message)
            );
        } else {
            QMessageBox::information(
                this, "Render ke SD Card Berhasil",
                QString("%1\n\nFile di kartu SD folder /animasi/%2/ berhasil di-overwrite (1 file aktif).")
                    .arg(message, m_selectedTargetCode)
            );
        }
        scanDevices();
    } else {
        auto res = QMessageBox::critical(
            this,
            "Render ke Controller Gagal",
            message,
            QMessageBox::Retry | QMessageBox::Ok
        );
        if (res == QMessageBox::Retry) {
            startRenderAndUpload();
        }
    }
}

void RenderDialog::mousePressEvent(QMouseEvent* event) {
    if (m_card) {
        QRect cardGeo = m_card->geometry();
        QPoint pos = event->position().toPoint();
        if (!cardGeo.contains(pos)) {
            if (!m_btnCancelUpload->isVisible()) {
                reject();
            }
            return;
        }
        if (pos.y() - cardGeo.top() <= 50) {
            m_dragging = true;
            m_dragPos = event->globalPosition().toPoint() - m_card->pos();
            event->accept();
            return;
        }
    }
    QDialog::mousePressEvent(event);
}

void RenderDialog::mouseMoveEvent(QMouseEvent* event) {
    if (m_dragging && (event->buttons() & Qt::LeftButton)) {
        m_card->move(event->globalPosition().toPoint() - m_dragPos);
        event->accept();
        return;
    }
    QDialog::mouseMoveEvent(event);
}

void RenderDialog::mouseReleaseEvent(QMouseEvent* event) {
    m_dragging = false;
    QDialog::mouseReleaseEvent(event);
}

} // namespace Trisuka::UI
