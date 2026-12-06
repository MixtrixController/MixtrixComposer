#include "CustomStatusBar.hpp"
#include <QHBoxLayout>
#include <QTimer>

namespace Trisuka::UI {

CustomStatusBar::CustomStatusBar(QWidget* parent) : QWidget(parent) {
    setFixedHeight(26);
    setObjectName("customStatusBar");
    setStyleSheet(R"(
        QWidget#customStatusBar {
            background-color: #0c1017;
            border-top: 1px solid #1c2538;
        }
        QLabel {
            background: transparent;
            border: none;
            color: #8da4be;
            font-size: 11px;
        }
    )");
    setupUI();
}

void CustomStatusBar::setupUI() {
    auto* layout = new QHBoxLayout(this);
    layout->setContentsMargins(14, 0, 14, 0);
    layout->setSpacing(12);

    // 1. USB Connection
    m_lblUsbStatus = new QLabel(QString::fromUtf8("● USB Disconnected"), this);
    m_lblUsbStatus->setStyleSheet("color: #6b7d99; font-weight: 500; background: transparent; border: none; font-size: 11px;");
    m_lblUsbStatus->setCursor(Qt::PointingHandCursor);
    layout->addWidget(m_lblUsbStatus);

    // Message
    m_lblMsg = new QLabel("", this);
    m_lblMsg->setStyleSheet("color: #00e5ff; font-weight: bold; margin-left: 10px; background: transparent; border: none;");
    layout->addWidget(m_lblMsg);

    layout->addStretch();

    // Telemetry container
    m_telemetryContainer = new QFrame(this);
    m_telemetryContainer->setStyleSheet("background-color: #101622; border: 1px solid #1c273a; border-radius: 4px;");
    auto* tLay = new QHBoxLayout(m_telemetryContainer);
    tLay->setContentsMargins(6, 1, 6, 1);
    tLay->setSpacing(8);

    m_lblBattery = new QLabel(QString::fromUtf8("🔋 Standby"), m_telemetryContainer);
    m_lblBattery->setStyleSheet("color: #6b7d99; font-weight: bold; font-family: 'JetBrains Mono', Consolas, monospace; font-size: 10px;");
    tLay->addWidget(m_lblBattery);

    m_lblHealth = new QLabel("Hardware: Standby", m_telemetryContainer);
    m_lblHealth->setStyleSheet("color: #556677; font-size: 10px;");
    tLay->addWidget(m_lblHealth);

    layout->addWidget(m_telemetryContainer);

    // Right Stats
    m_lblStats = new QLabel("Devices: 0   Elements: 0   Start: 00:00.000   End: 00:30.000", this);
    m_lblStats->setStyleSheet("color: #8da4be; font-family: 'JetBrains Mono', Consolas, monospace; font-size: 11px;");
    layout->addWidget(m_lblStats);
}

void CustomStatusBar::showMessage(const QString& msg, int timeoutMs) {
    m_lblMsg->setText(msg);
    QTimer::singleShot(timeoutMs, this, [this](){ m_lblMsg->setText(""); });
}

void CustomStatusBar::setUSBStatus(bool connected, const QString& portName) {
    if (connected) {
        m_lblUsbStatus->setText(QString("● Connected (%1)").arg(portName));
        m_lblUsbStatus->setStyleSheet("color: #00e676; font-weight: bold;");
        updateTelemetry(4.18, 95, 38, true);
    } else {
        m_lblUsbStatus->setText("● USB Disconnected");
        m_lblUsbStatus->setStyleSheet("color: #6b7d99; font-weight: 500;");
        updateTelemetry(0, 0, 0, false);
    }
}

void CustomStatusBar::updateTelemetry(double voltage, int pct, int temp, bool connected) {
    if (connected) {
        QString col = (pct > 30) ? "#00e676" : ((pct > 15) ? "#ff9900" : "#ff5252");
        m_lblBattery->setText(QString("🔋 %1V (%2%)").arg(voltage, 0, 'f', 2).arg(pct));
        m_lblBattery->setStyleSheet(QString("color: %1; font-weight: bold; font-family: 'JetBrains Mono', Consolas, monospace; font-size: 10px;").arg(col));
        m_lblHealth->setText(QString("Temp: %1°C | 25 FPS").arg(temp));
        m_lblHealth->setStyleSheet("color: #00e5ff; font-size: 10px;");
    } else {
        m_lblBattery->setText("🔋 Standby");
        m_lblBattery->setStyleSheet("color: #6b7d99; font-weight: bold; font-family: 'JetBrains Mono', Consolas, monospace; font-size: 10px;");
        m_lblHealth->setText("Hardware: Standby");
        m_lblHealth->setStyleSheet("color: #556677; font-size: 10px;");
    }
}

void CustomStatusBar::updateStats(int devices, int elements, double startSec, double endSec) {
    auto fmt = [](double s) -> QString {
        int m = static_cast<int>(s / 60.0);
        int sec = static_cast<int>(s) % 60;
        int ms = static_cast<int>((s - static_cast<int>(s)) * 1000.0);
        return QString("%1:%2.%3").arg(m, 2, 10, QChar('0')).arg(sec, 2, 10, QChar('0')).arg(ms, 3, 10, QChar('0'));
    };

    m_lblStats->setText(QString("Devices: %1  Elements: %2   Start: %3  End: %4")
        .arg(devices).arg(elements).arg(fmt(startSec)).arg(fmt(endSec)));
}

} // namespace Trisuka::UI
