#include "DevicesDialog.hpp"
#include <QFileInfo>
#include <QCoreApplication>
#include <QPixmap>
#include <QTimer>
#include <QDir>
#include "VectorIcons.hpp"

namespace Trisuka::UI {

DevicesDialog::DevicesDialog(QWidget* parent) : QDialog(parent) {
    setWindowTitle("Trisuka Hardware Devices");
    setWindowFlags(Qt::Dialog | Qt::FramelessWindowHint);
    setAttribute(Qt::WA_TranslucentBackground, true);
    setStyleSheet("QDialog { background-color: rgba(5, 7, 11, 0.75); }");

    if (parent) {
        resize(parent->size());
    } else {
        setFixedSize(680, 480);
    }

    auto* dialogLayout = new QVBoxLayout(this);
    dialogLayout->setContentsMargins(0, 0, 0, 0);
    dialogLayout->setAlignment(Qt::AlignCenter);

    // Main Card Widget (640x440)
    m_card = new QFrame(this);
    m_card->setObjectName("devicesCard");
    m_card->setFixedSize(640, 440);
    m_card->setStyleSheet(
        "QFrame#devicesCard {"
        "   background-color: #0c1017;"
        "   border: 2px solid #1f2637;"
        "   border-radius: 12px;"
        "}"
    );
    dialogLayout->addWidget(m_card);

    auto* cardLayout = new QVBoxLayout(m_card);
    cardLayout->setContentsMargins(16, 14, 16, 14);
    cardLayout->setSpacing(12);

    // Header Bar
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
        auto* lblTitle = new QLabel("Devices", m_card);
        lblTitle->setStyleSheet("color: #ffffff; font-weight: bold; font-size: 15px; background: transparent; border: none;");
        headerBar->addWidget(lblTitle);
    }

    auto* lblSub = new QLabel("— Hardware Devices (Trisuka Controller Ports)", m_card);
    lblSub->setStyleSheet("color: #8899aa; font-size: 11px; background: transparent; border: none; margin-left: 6px;");
    headerBar->addWidget(lblSub);
    headerBar->addStretch();

    auto* btnClose = new VectorButton(VectorButton::IconType::CloseX, m_card, 28, "Tutup (Esc)");
    connect(btnClose, &QPushButton::clicked, this, &QDialog::reject);
    headerBar->addWidget(btnClose);

    cardLayout->addLayout(headerBar);

    // Scroll Area for Device Cards
    m_scrollArea = new QScrollArea(m_card);
    m_scrollArea->setWidgetResizable(true);
    m_scrollArea->setStyleSheet(
        "QScrollArea {"
        "   background-color: #090c12;"
        "   border: 1px solid #1a2232;"
        "   border-radius: 8px;"
        "}"
    );

    m_container = new QWidget();
    m_cardsLayout = new QVBoxLayout(m_container);
    m_cardsLayout->setContentsMargins(10, 10, 10, 10);
    m_cardsLayout->setSpacing(8);
    m_cardsLayout->setAlignment(Qt::AlignTop);
    m_scrollArea->setWidget(m_container);
    cardLayout->addWidget(m_scrollArea, 1);

    // Bottom Action Bar
    auto* bottomBar = new QHBoxLayout();
    bottomBar->setContentsMargins(4, 2, 4, 2);
    bottomBar->setSpacing(10);

    m_lblStatus = new QLabel("Ready.", m_card);
    m_lblStatus->setStyleSheet("color: #7b8ea6; font-size: 11px; background: transparent; border: none;");
    bottomBar->addWidget(m_lblStatus);
    bottomBar->addStretch();

    m_btnRefresh = new QPushButton("Scan Hardware", m_card);
    m_btnRefresh->setCursor(Qt::PointingHandCursor);
    m_btnRefresh->setStyleSheet(
        "QPushButton {"
        "   background-color: #121824;"
        "   color: #00e5ff;"
        "   border: 1px solid #00e5ff;"
        "   border-radius: 6px;"
        "   padding: 6px 14px;"
        "   font-size: 11px;"
        "   font-weight: bold;"
        "}"
        "QPushButton:hover {"
        "   background-color: #00e5ff;"
        "   color: #090b10;"
        "}"
    );
    connect(m_btnRefresh, &QPushButton::clicked, this, &DevicesDialog::refreshDevices);
    bottomBar->addWidget(m_btnRefresh);

    auto* btnTutup = new QPushButton("Tutup", m_card);
    btnTutup->setCursor(Qt::PointingHandCursor);
    btnTutup->setStyleSheet(
        "QPushButton {"
        "   background-color: #1a2333;"
        "   color: #c0d0e8;"
        "   border: 1px solid #283650;"
        "   border-radius: 6px;"
        "   padding: 6px 18px;"
        "   font-size: 11px;"
        "   font-weight: 500;"
        "}"
        "QPushButton:hover {"
        "   background-color: #243046;"
        "   color: #ffffff;"
        "}"
    );
    connect(btnTutup, &QPushButton::clicked, this, &QDialog::accept);
    bottomBar->addWidget(btnTutup);

    cardLayout->addLayout(bottomBar);

    QTimer::singleShot(50, this, &DevicesDialog::refreshDevices);
}

void DevicesDialog::refreshDevices() {
    m_lblStatus->setText("Scanning COM ports...");
    m_btnRefresh->setEnabled(false);

    // Clear old cards
    QLayoutItem* child;
    while ((child = m_cardsLayout->takeAt(0)) != nullptr) {
        delete child->widget();
        delete child;
    }

    auto ports = Trisuka::Core::SerialDeviceScanner::scanPorts(true);

    if (ports.isEmpty()) {
        auto* lblEmpty = new QLabel("Tidak ada port COM controller terdeteksi.\nHubungkan Trisuka Controller ke port USB PC.", m_container);
        lblEmpty->setAlignment(Qt::AlignCenter);
        lblEmpty->setStyleSheet("color: #60728c; font-size: 12px; padding: 40px;");
        m_cardsLayout->addWidget(lblEmpty);
    } else {
        for (const auto& p : ports) {
            addDeviceCard(p);
        }
    }

    m_lblStatus->setText(QString("Ditemukan %1 port COM.").arg(ports.size()));
    m_btnRefresh->setEnabled(true);
}

void DevicesDialog::addDeviceCard(const Trisuka::Core::DeviceInfo& info) {
    auto* card = new QFrame(m_container);
    bool isTrzk = (info.devType.toUpper().contains("PAYUNG") || info.devType.toUpper().contains("LEVI") || info.ssid.contains("Trisuka"));
    QString borderCol = isTrzk ? "#00e5ff" : "#1f2637";

    card->setStyleSheet(QString(
        "QFrame {"
        "   background-color: #10151f;"
        "   border: 1px solid %1;"
        "   border-radius: 8px;"
        "   padding: 4px;"
        "}"
    ).arg(borderCol));

    auto* layout = new QVBoxLayout(card);
    layout->setContentsMargins(12, 10, 12, 10);
    layout->setSpacing(6);

    // Row 1: SSID / Device Name + Port Badge + Status Badge
    auto* topRow = new QHBoxLayout();
    topRow->setSpacing(8);

    auto* lblSsid = new QLabel(info.ssid, card);
    lblSsid->setStyleSheet("color: #00e5ff; font-size: 13px; font-weight: bold; background: transparent; border: none;");
    topRow->addWidget(lblSsid);

    auto* lblBadgePort = new QLabel(QString(" %1 ").arg(info.port), card);
    lblBadgePort->setStyleSheet("background-color: #162235; color: #ffffff; border: 1px solid #283e5e; border-radius: 4px; font-size: 10px; font-weight: bold; padding: 2px 6px;");
    topRow->addWidget(lblBadgePort);

    topRow->addStretch();

    QString badgeText = isTrzk ? "● CONTROLLER ONLINE" : "● SERIAL PORT";
    QString badgeStyle = isTrzk ? "color: #00e676; font-size: 10px; font-weight: bold; background: transparent; border: none;"
                                : "color: #7b8ea6; font-size: 10px; font-weight: bold; background: transparent; border: none;";
    auto* lblStatus = new QLabel(badgeText, card);
    lblStatus->setStyleSheet(badgeStyle);
    topRow->addWidget(lblStatus);
    layout->addLayout(topRow);

    // Row 2: Details HTML (Type, Driver, Firmware Version, MicroSD, Bank Status)
    QString cleanType = info.devType.toUpper().contains("PAYUNG") ? "Payung Hologram" : (info.devType.toUpper().contains("LEVI") ? "Leviwand" : info.devType);
    QString descText = info.description.isEmpty() ? "USB Serial (921,600 baud)" : QString("%1 (921,600 baud)").arg(info.description);
    QString sdStr = info.sdReady ? "<b style='color:#00e676;'>Tersedia / Siap</b>" : "<b style='color:#ff5252;'>Tidak Terdeteksi</b>";
    QString fwVerStr = QString("<b style='color:#00e5ff;'>%1</b>").arg(info.fwVersion.isEmpty() ? "v0.1.0" : info.fwVersion);

    QStringList bStrs;
    for (int i = 0; i < 4; ++i) {
        int cnt = info.bankCounts.value(i, 0);
        bStrs.append(QString("Bank %1: <b style='color:#ffffff;'>%2</b> file").arg(i + 1).arg(cnt));
    }
    QString bankSummary = bStrs.join(" • ");

    auto* lblDetails = new QLabel(card);
    lblDetails->setText(QString(
        "<div style='color: #8899aa; font-size: 11px; line-height: 140%;'>"
        "Firmware: %1 &nbsp;|&nbsp; Tipe: <b style='color:#e0e8f5;'>%2</b> &nbsp;|&nbsp; Driver: %3<br>"
        "Penyimpanan MicroSD: %4 &nbsp;|&nbsp; Status Bank: %5"
        "</div>"
    ).arg(fwVerStr, cleanType, descText, sdStr, bankSummary));
    lblDetails->setStyleSheet("background: transparent; border: none;");
    layout->addWidget(lblDetails);

    m_cardsLayout->addWidget(card);
}

void DevicesDialog::mousePressEvent(QMouseEvent* event) {
    if (m_card) {
        QRect cardGeo = m_card->geometry();
        QPoint pos = event->position().toPoint();
        if (!cardGeo.contains(pos)) {
            reject();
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

void DevicesDialog::mouseMoveEvent(QMouseEvent* event) {
    if (m_dragging && (event->buttons() & Qt::LeftButton)) {
        m_card->move(event->globalPosition().toPoint() - m_dragPos);
        event->accept();
        return;
    }
    QDialog::mouseMoveEvent(event);
}

void DevicesDialog::mouseReleaseEvent(QMouseEvent* event) {
    m_dragging = false;
    QDialog::mouseReleaseEvent(event);
}

} // namespace Trisuka::UI
