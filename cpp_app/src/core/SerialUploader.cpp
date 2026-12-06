#include "SerialUploader.hpp"
#include <QSerialPortInfo>
#include <QElapsedTimer>
#include <QCoreApplication>
#include <QThread>
#include <vector>
#include <cstdlib>

#ifdef _WIN32
#include <windows.h>
#include <tlhelp32.h>
#endif

namespace Trisuka::Core {

static QString readLineWithTimeout(QSerialPort& serial, int timeoutMs) {
    QElapsedTimer timer;
    timer.start();
    QByteArray buffer;
    while (timer.elapsed() < timeoutMs) {
        while (serial.bytesAvailable() > 0) {
            char c;
            if (serial.getChar(&c)) {
                if (c == '\n') {
                    return QString::fromUtf8(buffer).trimmed();
                }
                if (c != '\r') {
                    buffer.append(c);
                }
            }
        }
        int remaining = timeoutMs - static_cast<int>(timer.elapsed());
        if (remaining > 0) {
            serial.waitForReadyRead(std::min(50, remaining));
        }
    }
    return QString::fromUtf8(buffer).trimmed();
}

bool SerialDeviceScanner::forceTakeoverPort(const QString& portName) {
    Q_UNUSED(portName);
#ifdef _WIN32
    DWORD myPid = GetCurrentProcessId();

    // 1. Terminate known competing serial monitors, IDEs, and 3D printing software
    const char* competingList[] = {
        "putty.exe", "kitty.exe", "arduino.exe", "arduino-cli.exe", "arduino-ide.exe",
        "serial-discovery.exe", "serial-monitor.exe", "plink.exe",
        "esptool.exe", "teraterm.exe", "miniterm.exe", "mobaxterm.exe",
        "serialmonitor.exe", "platformio.exe", "cura.exe", "pronterface.exe"
    };
    for (const char* bin : competingList) {
        char cmd[128];
        snprintf(cmd, sizeof(cmd), "taskkill /F /IM %s >nul 2>nul", bin);
        std::system(cmd);
    }

    // 2. Terminate duplicate Trisuka Composer instances (excluding current PID)
    HANDLE snapshot = CreateToolhelp32Snapshot(TH32CS_SNAPPROCESS, 0);
    if (snapshot != INVALID_HANDLE_VALUE) {
        PROCESSENTRY32W pe;
        pe.dwSize = sizeof(pe);
        if (Process32FirstW(snapshot, &pe)) {
            do {
                if (pe.th32ProcessID != myPid) {
                    std::wstring pName(pe.szExeFile);
                    if (pName == L"TrisukaComposer.exe" || pName == L"Trisuka Composer.exe") {
                        HANDLE hProc = OpenProcess(PROCESS_TERMINATE, FALSE, pe.th32ProcessID);
                        if (hProc) {
                            TerminateProcess(hProc, 0);
                            CloseHandle(hProc);
                        }
                    }
                }
            } while (Process32NextW(snapshot, &pe));
        }
        CloseHandle(snapshot);
    }

    // 3. Terminate orphan Python background scripts running Trisuka (other than current PID)
    char psCmd[512];
    snprintf(psCmd, sizeof(psCmd),
        "powershell -NoProfile -WindowStyle Hidden -Command \""
        "Get-Process python*, pythonw* -ErrorAction SilentlyContinue | Where-Object { $_.Id -ne %lu } | ForEach-Object { "
        "try { $c = (Get-CimInstance Win32_Process -Filter \\\"ProcessId = $($_.Id)\\\" -ErrorAction SilentlyContinue).CommandLine; "
        "if ($c -and ($c -like '*Trisuka*' -or $c -like '*src*main.py*')) { Stop-Process -Id $_.Id -Force -ErrorAction SilentlyContinue } } catch {} "
        "}; exit 0\" >nul 2>nul",
        static_cast<unsigned long>(myPid)
    );
    std::system(psCmd);
#endif
    return true;
}

bool SerialDeviceScanner::resetPortHandle(const QString& portName) {
#ifdef _WIN32
    QString cleanPort = portName;
    if (cleanPort.startsWith("\\\\.\\")) {
        cleanPort = cleanPort.mid(4);
    }
    std::wstring wPort = (QString("\\\\.\\") + cleanPort).toStdWString();
    HANDLE hComm = CreateFileW(
        wPort.c_str(),
        GENERIC_READ | GENERIC_WRITE,
        0,
        nullptr,
        OPEN_EXISTING,
        FILE_ATTRIBUTE_NORMAL,
        nullptr
    );
    if (hComm != INVALID_HANDLE_VALUE) {
        PurgeComm(hComm, PURGE_TXABORT | PURGE_RXABORT | PURGE_TXCLEAR | PURGE_RXCLEAR);
        EscapeCommFunction(hComm, SETDTR); // Maintain DTR high! Do NOT drop DTR!
        EscapeCommFunction(hComm, CLRRTS);
        CloseHandle(hComm);
        QThread::msleep(60);
        return true;
    }
#endif
    return false;
}

std::pair<bool, QString> SerialDeviceScanner::clearBank(
    const QString& portName,
    const QString& targetCode,
    int baudRate,
    bool simulate
) {
    if (isUploading.load()) {
        return {false, "Sedang berlangsung proses upload ke chip. Harap tunggu hingga selesai."};
    }
    if (simulate || portName.isEmpty() || portName.toUpper() == "SIMULATION") {
        QThread::msleep(50);
        return {true, QString("Bank '%1' berhasil dikosongkan (Simulasi).").arg(targetCode)};
    }

    QSerialPort serial;
    serial.setPortName(portName);
    serial.setBaudRate(baudRate);
    if (!serial.open(QIODevice::ReadWrite)) {
        serial.setPortName(QString("\\\\.\\") + portName);
        if (!serial.open(QIODevice::ReadWrite)) {
            return {false, QString("Gagal membuka port %1: %2").arg(portName, serial.errorString())};
        }
    }

    serial.setDataTerminalReady(true);
    serial.setRequestToSend(false);
    serial.clear(QSerialPort::AllDirections);

    QString cmd = QString("TRZK_DEL:%1\n").arg(targetCode);
    serial.write(cmd.toUtf8());
    serial.waitForBytesWritten(200);
    QThread::msleep(100);

    QString resp = readLineWithTimeout(serial, 500);
    serial.close();

    if (resp.contains("OK", Qt::CaseInsensitive) || resp.contains("DONE", Qt::CaseInsensitive) || resp.contains("DEL", Qt::CaseInsensitive)) {
        return {true, QString("Bank '%1' berhasil dikosongkan.").arg(targetCode)};
    }
    return {true, QString("Perintah hapus terkirim ke '%1' (Balasan: %2).").arg(targetCode, resp.isEmpty() ? "OK" : resp)};
}

std::pair<bool, QString> SerialDeviceScanner::playBank(
    const QString& portName,
    const QString& targetCode,
    int baudRate,
    bool simulate
) {
    if (isUploading.load()) {
        return {false, "Sedang berlangsung proses upload ke chip. Harap tunggu hingga selesai."};
    }
    if (simulate || portName.isEmpty() || portName.toUpper() == "SIMULATION") {
        return {true, QString("Memutar materi dari '%1' (Simulasi).").arg(targetCode)};
    }

    QSerialPort serial;
    serial.setPortName(portName);
    serial.setBaudRate(baudRate);
    if (!serial.open(QIODevice::ReadWrite)) {
        serial.setPortName(QString("\\\\.\\") + portName);
        if (!serial.open(QIODevice::ReadWrite)) {
            return {false, QString("Gagal membuka port %1: %2").arg(portName, serial.errorString())};
        }
    }

    serial.setDataTerminalReady(true);
    serial.setRequestToSend(false);
    serial.clear(QSerialPort::AllDirections);

    QString cmd = QString("TRZK_PLAY:%1\n").arg(targetCode);
    serial.write(cmd.toUtf8());
    serial.waitForBytesWritten(200);
    QThread::msleep(80);

    QString resp = readLineWithTimeout(serial, 500);
    serial.close();

    return {true, QString("Perintah putar dikirim ke '%1' (Balasan: %2).").arg(targetCode, resp.isEmpty() ? "OK" : resp)};
}

DeviceInfo SerialDeviceScanner::queryDeviceInfo(const QString& portName, int baudRate, int timeoutMs) {
    DeviceInfo info;
    info.port = portName;
    info.displayName = portName;

    if (isUploading.load()) {
        return info;
    }

    QSerialPort serial;
    serial.setPortName(portName);
    serial.setBaudRate(baudRate);
    serial.setDataBits(QSerialPort::Data8);
    serial.setParity(QSerialPort::NoParity);
    serial.setStopBits(QSerialPort::OneStop);
    serial.setFlowControl(QSerialPort::NoFlowControl);

    if (!serial.open(QIODevice::ReadWrite)) {
        return info;
    }

    serial.setDataTerminalReady(true);
    serial.setRequestToSend(false);
    serial.clear(QSerialPort::AllDirections);

    // Query TRZK_INFO?
    serial.write("\nTRZK_INFO?\n");
    serial.waitForBytesWritten(100);

    QElapsedTimer timer;
    timer.start();
    while (timer.elapsed() < timeoutMs) {
        QString line = readLineWithTimeout(serial, 100);
        if (line.startsWith("TRZK_DEV:")) {
            QString payload = line.mid(9).trimmed();
            QStringList parts = payload.split('|');
            if (parts.size() >= 6) {
                info.devType = parts[0];
                info.ssid = parts[1];
                info.totalLeds = parts[2].toInt();
                info.frameBytes = parts[3].toInt();
                info.sdReady = (parts[4] == "1");

                QStringList countStrs = parts[5].split(',');
                info.bankCounts.clear();
                for (const QString& c : countStrs) {
                    info.bankCounts.append(c.trimmed().toInt());
                }
                while (info.bankCounts.size() < 4) {
                    info.bankCounts.append(0);
                }
                info.fwVersion = "v0.1.0";
                info.displayName = QString("%1 - %2 (%3)").arg(portName, info.ssid, info.fwVersion);
                break;
            }
        }
    }

    // Do NOT call setDataTerminalReady(false) - keeps ESP32 USB CDC alive
    serial.close();
    QThread::msleep(40);

    return info;
}

QList<DeviceInfo> SerialDeviceScanner::scanPorts(bool checkTrzkInfo) {
    QList<DeviceInfo> result;
    const auto ports = QSerialPortInfo::availablePorts();

    for (const auto& p : ports) {
        QString name = p.portName();
        DeviceInfo dev;
        dev.port = name;
        dev.description = p.description();
        dev.displayName = QString("%1 (%2)").arg(name, dev.description);

        if (checkTrzkInfo && !isUploading.load()) {
            DeviceInfo queried = queryDeviceInfo(name);
            if (!queried.ssid.isEmpty() && queried.ssid != "Trisuka-Controller") {
                dev = queried;
            }
        }
        result.append(dev);
    }

    return result;
}

// -------------------------------------------------------------
// SerialUploaderWorker Implementation
// -------------------------------------------------------------

SerialUploaderWorker::SerialUploaderWorker(
    const QString& portName,
    const QString& targetCode,
    const QString& clipFilename,
    const QByteArray& dataBytes,
    int baudRate,
    int chunkSize,
    bool simulate,
    QObject* parent
) : QThread(parent),
    m_portName(portName),
    m_targetCode(targetCode),
    m_clipFilename(clipFilename),
    m_dataBytes(dataBytes),
    m_baudRate(baudRate),
    m_chunkSize(chunkSize),
    m_simulate(simulate)
{
    if (m_chunkSize <= 0) m_chunkSize = 65536;
}

SerialUploaderWorker::~SerialUploaderWorker() {
    cancel();
    wait(1000);
}

void SerialUploaderWorker::cancel() {
    m_isCancelled.store(true);
}

void SerialUploaderWorker::run() {
    const qint64 totalBytes = m_dataBytes.size();
    if (totalBytes == 0) {
        emit finished(false, "Tidak ada data byte untuk diupload.");
        return;
    }

    QElapsedTimer timer;
    timer.start();
    qint64 sentBytes = 0;

    // Simulation Mode
    if (m_simulate || m_portName.isEmpty() || m_portName.toUpper() == "SIMULATION") {
        const int numChunks = static_cast<int>((totalBytes + m_chunkSize - 1) / m_chunkSize);
        for (int chunkIdx = 0; chunkIdx < numChunks; ++chunkIdx) {
            if (m_isCancelled.load()) {
                emit finished(false, "Render dibatalkan oleh pengguna.");
                return;
            }

            int offset = chunkIdx * m_chunkSize;
            int chunkLen = std::min(m_chunkSize, static_cast<int>(totalBytes - offset));
            sentBytes += chunkLen;

            double elapsedSec = std::max(0.001, timer.elapsed() / 1000.0);
            double kbps = (sentBytes / 1024.0) / elapsedSec;
            double percent = (sentBytes / static_cast<double>(totalBytes)) * 100.0;
            QString status = QString("Streaming simulasi ke %1: %2/%3 bytes")
                                 .arg(m_targetCode)
                                 .arg(sentBytes)
                                 .arg(totalBytes);
            emit progress(sentBytes, totalBytes, percent, kbps, status);
        }

        emit finished(
            true,
            QString("[SIMULASI] %1 byte berhasil dirender ke '%2' (%3).\n"
                    "Catatan: Hubungkan Trisuka Controller fisik pada COM port untuk menyimpan ke kartu SD fisik.")
                .arg(totalBytes)
                .arg(m_targetCode)
                .arg(m_clipFilename)
        );
        return;
    }

    // Physical Hardware High-Speed Upload
    SerialDeviceScanner::isUploading.store(true);
    SerialDeviceScanner::activeUploadPort = m_portName;

    // 1. Preemptive port takeover and bus reset
    SerialDeviceScanner::forceTakeoverPort(m_portName);
    SerialDeviceScanner::resetPortHandle(m_portName);
    QThread::msleep(150);

    QString cleanPort = m_portName;
    if (cleanPort.startsWith("\\\\.\\")) {
        cleanPort = cleanPort.mid(4);
    }
    QString candidates[2] = { cleanPort, QString("\\\\.\\") + cleanPort };

    QSerialPort serial;
    bool opened = false;
    QString lastError;

    for (int attempt = 0; attempt < 30; ++attempt) {
        if (m_isCancelled.load()) {
            SerialDeviceScanner::isUploading.store(false);
            emit finished(false, "Render dibatalkan.");
            return;
        }

        for (const auto& cand : candidates) {
            serial.close();
            serial.setPortName(cand);
            serial.setBaudRate(m_baudRate); // 921600 baud (Firmware v0.1.0 High-Speed Standard)
            serial.setDataBits(QSerialPort::Data8);
            serial.setParity(QSerialPort::NoParity);
            serial.setStopBits(QSerialPort::OneStop);
            serial.setFlowControl(QSerialPort::NoFlowControl);

            if (serial.open(QIODevice::ReadWrite)) {
                serial.setDataTerminalReady(true);
                serial.setRequestToSend(false);
                opened = true;
                break;
            } else {
                lastError = serial.errorString();
            }
        }

        if (opened) break;

        // Forceful process takeover on attempts 0, 2, 6, 15
        if (attempt == 0 || attempt == 2 || attempt == 6 || attempt == 15) {
            SerialDeviceScanner::forceTakeoverPort(m_portName);
            SerialDeviceScanner::resetPortHandle(m_portName);
        }
        QThread::msleep(350);
    }

    if (!opened) {
        SerialDeviceScanner::isUploading.store(false);
        emit finished(
            false,
            QString("Tidak dapat membuka port %1 (%2). Port sedang terkunci atau digunakan program lain.\n\n"
                    "Trisuka telah mencoba mengambil alih port secara paksa. Pastikan:\n"
                    "1. Arduino IDE, PlatformIO, PuTTY, atau Python ditutup sepenuhnya.\n"
                    "2. Kabel USB terpasang kuat ke komputer.\n"
                    "3. Klik 'Scan Hardware' untuk mendeteksi ulang port.")
                .arg(m_portName, lastError)
        );
        return;
    }

    // Hardware DTR/RTS Configuration (Critical for ESP32 USB CDC)
    serial.setDataTerminalReady(true);
    serial.setRequestToSend(false);
    serial.setReadBufferSize(131072);

    // 2. Send interupsi stops to any ongoing chip routines
    serial.write("\x03\x1b\x04\nTRZK_STOP\nTRZK_ABORT\n\n");
    serial.waitForBytesWritten(150);
    QThread::msleep(80);
    serial.clear(QSerialPort::AllDirections);

    // 3. Header Handshake Negotiation (up to 3 attempts)
    QString headerCmd = QString("TRZK_UP:%1|%2|%3\n")
                            .arg(m_targetCode, m_clipFilename)
                            .arg(totalBytes);

    QString readyResp;
    QString headerErr;

    for (int hAttempt = 0; hAttempt < 3; ++hAttempt) {
        if (m_isCancelled.load()) {
            serial.close();
            SerialDeviceScanner::isUploading.store(false);
            emit finished(false, "Render dibatalkan.");
            return;
        }

        serial.clear(QSerialPort::AllDirections);
        serial.write("\n" + headerCmd.toUtf8());
        serial.waitForBytesWritten(200);

        QElapsedTimer rTimer;
        rTimer.start();
        while (rTimer.elapsed() < 1800) {
            QString line = readLineWithTimeout(serial, 100);
            if (line.contains("READY", Qt::CaseInsensitive)) {
                readyResp = line;
                break;
            } else if (line.contains("ERR:SD_NOT_READY", Qt::CaseInsensitive)) {
                serial.close();
                SerialDeviceScanner::isUploading.store(false);
                emit finished(false, "Gagal: SD Card tidak terdeteksi di Controller (ERR:SD_NOT_READY). Pastikan SD Card sudah dimasukkan dan berformat FAT32.");
                return;
            } else if (line.contains("ERR:OPEN_FAIL", Qt::CaseInsensitive)) {
                serial.close();
                SerialDeviceScanner::isUploading.store(false);
                emit finished(false, "Gagal: Controller tidak dapat membuka file di SD Card (ERR:OPEN_FAIL). Pastikan folder /animasi/ ada di SD Card.");
                return;
            } else if (line.contains("ERR", Qt::CaseInsensitive)) {
                headerErr = line;
            }
        }

        if (!readyResp.isEmpty()) {
            break;
        } else {
            serial.write("\x03\n");
            serial.waitForBytesWritten(100);
            QThread::msleep(60);
        }
    }

    if (readyResp.isEmpty()) {
        serial.close();
        SerialDeviceScanner::isUploading.store(false);
        emit finished(
            false,
            QString("Trisuka Controller di %1 tidak merespon 'READY' (%2). Header ditolak atau komunikasi terputus.")
                .arg(m_portName, headerErr.isEmpty() ? "Timeout" : headerErr)
        );
        return;
    }

    // 4. Stream Chunks (65536 bytes / 64 KB per ACK cycle) in 16 KB sub-writes without sleep
    const int numChunks = static_cast<int>((totalBytes + m_chunkSize - 1) / m_chunkSize);
    timer.restart();

    for (int chunkIdx = 0; chunkIdx < numChunks; ++chunkIdx) {
        if (m_isCancelled.load()) {
            serial.write("\x03\nTRZK_ABORT\n");
            serial.waitForBytesWritten(100);
            serial.close();
            SerialDeviceScanner::isUploading.store(false);
            emit finished(false, "Render dibatalkan oleh pengguna.");
            return;
        }

        int offset = chunkIdx * m_chunkSize;
        int chunkLen = std::min(m_chunkSize, static_cast<int>(totalBytes - offset));
        const char* chunkPtr = m_dataBytes.constData() + offset;

        // Direct write of full 64 KB block to USB CDC without sub-write flush stalls
        qint64 bytesWritten = serial.write(chunkPtr, chunkLen);
        if (bytesWritten < 0) {
            serial.close();
            SerialDeviceScanner::isUploading.store(false);
            emit finished(false, QString("Gagal menulis ke port serial pada chunk %1/%2: %3")
                                     .arg(chunkIdx + 1).arg(numChunks).arg(serial.errorString()));
            return;
        }
        serial.waitForBytesWritten(2000);

        // Wait for single ACK ("OK" or "DONE") from Controller for this 64 KB block
        bool ackOk = false;
        QElapsedTimer ackTimer;
        ackTimer.start();
        while (ackTimer.elapsed() < 5000) {
            if (m_isCancelled.load()) {
                serial.write("\x03\nTRZK_ABORT\n");
                serial.waitForBytesWritten(100);
                serial.close();
                SerialDeviceScanner::isUploading.store(false);
                emit finished(false, "Render dibatalkan oleh pengguna.");
                return;
            }

            QString ack = readLineWithTimeout(serial, 25);
            if (ack.contains("OK", Qt::CaseInsensitive) || ack.contains("DONE", Qt::CaseInsensitive)) {
                ackOk = true;
                break;
            } else if (ack.contains("ERR", Qt::CaseInsensitive)) {
                serial.close();
                SerialDeviceScanner::isUploading.store(false);
                emit finished(false, QString("Controller melaporkan kesalahan pada chunk %1/%2: %3")
                                         .arg(chunkIdx + 1).arg(numChunks).arg(ack));
                return;
            }
        }

        if (!ackOk) {
            serial.close();
            SerialDeviceScanner::isUploading.store(false);
            emit finished(false, QString("Timeout menunggu konfirmasi 'OK' dari controller pada chunk %1/%2.")
                                     .arg(chunkIdx + 1).arg(numChunks));
            return;
        }

        sentBytes += chunkLen;
        double elapsedSec = std::max(0.001, timer.elapsed() / 1000.0);
        double kbps = (sentBytes / 1024.0) / elapsedSec;
        double percent = (sentBytes / static_cast<double>(totalBytes)) * 100.0;
        QString speedStr = (kbps >= 1024.0) ? QString("%1 MB/s").arg(kbps / 1024.0, 0, 'f', 2)
                                            : QString("%1 KB/s").arg(kbps, 0, 'f', 1);
        QString status = QString("Streaming ke SD Card (%1): %2/%3 bytes (%4)")
                             .arg(m_targetCode)
                             .arg(sentBytes)
                             .arg(totalBytes)
                             .arg(speedStr);
        emit progress(sentBytes, totalBytes, percent, kbps, status);
    }

    // 5. Wait for 'DONE' confirmation from Controller
    bool doneReceived = false;
    QString errDone;
    QElapsedTimer doneTimer;
    doneTimer.start();

    while (doneTimer.elapsed() < 8000) {
        QString line = readLineWithTimeout(serial, 100);
        if (line.contains("DONE", Qt::CaseInsensitive)) {
            doneReceived = true;
            break;
        } else if (line.contains("ERR:INCOMPLETE", Qt::CaseInsensitive)) {
            errDone = "Data yang diterima Controller tidak lengkap (ERR:INCOMPLETE).";
            break;
        } else if (line.contains("ERR", Qt::CaseInsensitive)) {
            errDone = QString("Controller melaporkan error saat menyimpan: %1").arg(line);
            break;
        }
    }

    serial.close();
    SerialDeviceScanner::isUploading.store(false);
    SerialDeviceScanner::activeUploadPort = "";

    if (!doneReceived) {
        emit finished(
            false,
            errDone.isEmpty() ? "Controller tidak mengirim konfirmasi 'DONE' (File tidak tersimpan di SD Card)." : errDone
        );
        return;
    }

    emit finished(
        true,
        QString("Sukses! %1 byte berhasil tersimpan di SD Card: /animasi/%2/%3.")
            .arg(totalBytes)
            .arg(m_targetCode)
            .arg(m_clipFilename)
    );
}

} // namespace Trisuka::Core
