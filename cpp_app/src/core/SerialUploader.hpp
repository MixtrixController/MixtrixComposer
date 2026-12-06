#pragma once

#include <QObject>
#include <QThread>
#include <QString>
#include <QByteArray>
#include <QList>
#include <QSerialPort>
#include <atomic>

namespace Trisuka::Core {

struct DeviceInfo {
    QString port;
    QString devType = "Payung";
    QString ssid = "Trisuka-Controller";
    int totalLeds = 1352;
    int frameBytes = 4056;
    bool sdReady = false;
    QList<int> bankCounts = {0, 0, 0, 0};
    QString description;
    QString displayName;
    QString fwVersion = "v0.1.0";
};

class SerialDeviceScanner {
public:
    static inline std::atomic<bool> isUploading{false};
    static inline QString activeUploadPort = "";

    // Scans COM ports and optionally queries TRZK_INFO?
    static QList<DeviceInfo> scanPorts(bool checkTrzkInfo = true);

    // Queries TRZK_INFO? handshake
    static DeviceInfo queryDeviceInfo(const QString& portName, int baudRate = 921600, int timeoutMs = 450);

    // Aggressively terminates competing processes locking the port
    static bool forceTakeoverPort(const QString& portName);

    // Win32 Native Handle Reset / Bus Reset helper
    static bool resetPortHandle(const QString& portName);

    // Sends TRZK_DEL:<target_code> to controller to delete files in target bank
    static std::pair<bool, QString> clearBank(
        const QString& portName,
        const QString& targetCode,
        int baudRate = 921600,
        bool simulate = false
    );

    // Sends TRZK_PLAY:<target_code> to controller to trigger playback from SD card bank
    static std::pair<bool, QString> playBank(
        const QString& portName,
        const QString& targetCode,
        int baudRate = 921600,
        bool simulate = false
    );
};

class SerialUploaderWorker : public QThread {
    Q_OBJECT
public:
    SerialUploaderWorker(
        const QString& portName,
        const QString& targetCode,
        const QString& clipFilename,
        const QByteArray& dataBytes,
        int baudRate = 921600,
        int chunkSize = 65536,
        bool simulate = false,
        QObject* parent = nullptr
    );
    ~SerialUploaderWorker() override;

    void cancel();

signals:
    void progress(qint64 currBytes, qint64 totalBytes, double percent, double kbps, const QString& status);
    void finished(bool success, const QString& message);

protected:
    void run() override;

private:
    QString m_portName;
    QString m_targetCode;
    QString m_clipFilename;
    QByteArray m_dataBytes;
    int m_baudRate;
    int m_chunkSize;
    bool m_simulate;
    std::atomic<bool> m_isCancelled{false};
};

} // namespace Trisuka::Core
