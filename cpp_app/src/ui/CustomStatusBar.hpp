#pragma once
#include <QWidget>
#include <QLabel>
#include <QFrame>

namespace Trisuka::UI {

class CustomStatusBar : public QWidget {
    Q_OBJECT
public:
    explicit CustomStatusBar(QWidget* parent = nullptr);
    void showMessage(const QString& msg, int timeoutMs = 3000);
    void setUSBStatus(bool connected, const QString& portName = "");
    void updateTelemetry(double voltage, int pct, int temp, bool connected);
    void updateStats(int devices, int elements, double startSec, double endSec);

signals:
    void usbStatusClicked();

private:
    void setupUI();

    QLabel* m_lblUsbStatus;
    QLabel* m_lblMsg;

    QFrame* m_telemetryContainer;
    QLabel* m_lblBattery;
    QLabel* m_lblHealth;

    QLabel* m_lblStats;
};

} // namespace Trisuka::UI
