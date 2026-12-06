#include "BinaryRenderer.hpp"
#include <QElapsedTimer>
#include <cmath>
#include <algorithm>

namespace Trisuka::Core {

static const int UMBRELLA_ROW_COUNTS[33] = {
    17, 21, 27, 33, 35, 37, 39, 41, 43, 45, 
    47, 49, 49, 51, 51, 51, 51, 51, 50, 51, 
    52, 50, 49, 47, 47, 45, 43, 40, 36, 34, 
    29, 23, 18
};

BinaryRenderer::BinaryRenderer() {
    initUmbrellaCoords();
    initSpinCoords();
}

void BinaryRenderer::initUmbrellaCoords() {
    if (s_coordsInitialized) return;

    s_umbrellaCoords.clear();
    s_umbrellaCoords.reserve(1352);

    const int totalRows = 33;
    const float maxCols = 52.0f;

    for (int rowIdx = 0; rowIdx < totalRows; ++rowIdx) {
        int numLeds = UMBRELLA_ROW_COUNTS[rowIdx];
        float ny = (totalRows - 1 - rowIdx) / static_cast<float>(totalRows - 1);
        float rowWidthRatio = numLeds / maxCols;
        float xSpan = rowWidthRatio;
        float xStart = (1.0f - xSpan) / 2.0f;
        float xStep = (numLeds > 1) ? (xSpan / static_cast<float>(numLeds - 1)) : 0.0f;

        std::vector<int> colIndices;
        colIndices.reserve(numLeds);
        for (int c = 0; c < numLeds; ++c) colIndices.push_back(c);

        if (rowIdx % 2 == 1) {
            std::reverse(colIndices.begin(), colIndices.end());
        }

        bool isP1 = (rowIdx < 23); // P1: Rows 0..22 (990 LEDs), P2: Rows 23..32 (362 LEDs)

        for (int col : colIndices) {
            float nx = xStart + col * xStep;
            s_umbrellaCoords.push_back({ nx, ny, rowIdx, isP1 });
        }
    }

    s_coordsInitialized = true;
}

void BinaryRenderer::initSpinCoords() {
    const int sqSize = 240;
    const double halfRadius = 28.5;
    const double centerXY = 119.5;
    const double pi = 3.14159265358979323846;

    for (int c = 0; c < 120; ++c) {
        double theta = (c / 120.0) * 2.0 * pi;
        double sinT = std::sin(theta);
        double cosT = std::cos(theta);

        for (int l = 0; l < 58; ++l) {
            double rNorm = (halfRadius - l) / halfRadius;
            int px = static_cast<int>(std::round(centerXY + rNorm * centerXY * sinT));
            int py = static_cast<int>(std::round(centerXY + rNorm * centerXY * cosT));

            s_spinPx[c][l] = std::clamp(px, 0, sqSize - 1);
            s_spinPy[c][l] = std::clamp(py, 0, sqSize - 1);
        }
    }
}

QByteArray BinaryRenderer::sampleUmbrellaFrame(const QImage& sourceImage, int channelMode) {
    initUmbrellaCoords();

    QImage img = sourceImage;
    if (img.isNull()) {
        img = QImage(52, 33, QImage::Format_RGB888);
        img.fill(Qt::black);
    } else if (img.format() != QImage::Format_RGB888) {
        img = img.convertToFormat(QImage::Format_RGB888);
    }

    const int w = img.width();
    const int h = img.height();

    int targetLedCount = 1352;
    if (channelMode == 1) targetLedCount = 990;      // P1 Only
    else if (channelMode == 2) targetLedCount = 362; // P2 Only

    QByteArray bytes;
    bytes.resize(targetLedCount * 3);
    char* data = bytes.data();

    int offset = 0;
    for (const auto& coord : s_umbrellaCoords) {
        if (channelMode == 1 && !coord.isP1) continue; // Skip P2
        if (channelMode == 2 && coord.isP1) continue;  // Skip P1

        int x = std::clamp(static_cast<int>(std::round(coord.normX * (w - 1))), 0, w - 1);
        int y = std::clamp(static_cast<int>(std::round(coord.normY * (h - 1))), 0, h - 1);

        const uchar* scan = img.scanLine(y) + x * 3;
        data[offset++] = static_cast<char>(scan[0]); // R
        data[offset++] = static_cast<char>(scan[1]); // G
        data[offset++] = static_cast<char>(scan[2]); // B
    }

    return bytes;
}

QByteArray BinaryRenderer::sampleLeviwandFrame(const QImage& sourceImage, int modeIdx) {
    initSpinCoords();

    QImage img = sourceImage;
    if (img.isNull()) {
        img = QImage(240, 240, QImage::Format_RGB888);
        img.fill(Qt::black);
    } else if (img.format() != QImage::Format_RGB888) {
        img = img.convertToFormat(QImage::Format_RGB888);
    }

    QByteArray orbitBytes;
    if (modeIdx == 0 || modeIdx == 1) {
        // Orbit: 120 cols x 58 rows
        QImage orbitImg = img.scaled(120, 58, Qt::IgnoreAspectRatio, Qt::SmoothTransformation);
        orbitBytes.resize(120 * 58 * 3);
        char* data = orbitBytes.data();
        int offset = 0;
        for (int c = 0; c < 120; ++c) {
            for (int l = 0; l < 58; ++l) {
                const uchar* scan = orbitImg.scanLine(l) + c * 3;
                data[offset++] = static_cast<char>(scan[0]);
                data[offset++] = static_cast<char>(scan[1]);
                data[offset++] = static_cast<char>(scan[2]);
            }
        }
    }

    QByteArray spinBytes;
    if (modeIdx == 0 || modeIdx == 2) {
        // Spin: 240x240 Polar sampling
        QImage spinImg = img.scaled(240, 240, Qt::IgnoreAspectRatio, Qt::SmoothTransformation);
        spinBytes.resize(120 * 58 * 3);
        char* data = spinBytes.data();
        int offset = 0;
        for (int c = 0; c < 120; ++c) {
            for (int l = 0; l < 58; ++l) {
                int px = s_spinPx[c][l];
                int py = s_spinPy[c][l];
                const uchar* scan = spinImg.scanLine(py) + px * 3;
                data[offset++] = static_cast<char>(scan[0]);
                data[offset++] = static_cast<char>(scan[1]);
                data[offset++] = static_cast<char>(scan[2]);
            }
        }
    }

    if (modeIdx == 0) {
        return orbitBytes + spinBytes; // 41,760 bytes
    } else if (modeIdx == 1) {
        return orbitBytes; // 20,880 bytes
    } else {
        return spinBytes;  // 20,880 bytes
    }
}

uint32_t BinaryRenderer::calculateCrc32(const uint8_t* data, size_t len, uint32_t runningCrc) {
    uint32_t crc = ~runningCrc;
    for (size_t i = 0; i < len; ++i) {
        crc ^= data[i];
        for (int b = 0; b < 8; ++b) {
            crc = (crc >> 1) ^ ((crc & 1) ? 0xEDB88320 : 0);
        }
    }
    return ~crc;
}

uint32_t BinaryRenderer::calculateCrc32(const QByteArray& data, uint32_t runningCrc) {
    return calculateCrc32(
        reinterpret_cast<const uint8_t*>(data.constData()),
        static_cast<size_t>(data.size()),
        runningCrc
    );
}

QByteArray BinaryRenderer::createTrzkBundle(
    const QByteArray& firmwareBin,
    const QByteArray& htmlContent,
    uint32_t salt
) {
    if (salt == 0) {
        salt = static_cast<uint32_t>(QRandomGenerator::global()->generate());
        if (salt == 0) salt = 0xA5A55A5A;
    }

    uint32_t fwSize = static_cast<uint32_t>(firmwareBin.size());
    uint32_t htmlSize = static_cast<uint32_t>(htmlContent.size());

    // Calculate CRC32 of plaintext (fw + html)
    uint32_t crc = calculateCrc32(firmwareBin, 0);
    if (htmlSize > 0) {
        crc = calculateCrc32(htmlContent, crc);
    }

    TrzkHeader header;
    std::memcpy(header.magic, TRZK_MAGIC, 8);
    header.fwSize = fwSize;
    header.htmlSize = htmlSize;
    header.salt = salt;
    header.payloadCrc = crc;

    QByteArray bundle;
    bundle.resize(static_cast<int>(sizeof(TrzkHeader) + fwSize + htmlSize));
    std::memcpy(bundle.data(), &header, sizeof(TrzkHeader));

    char* payloadPtr = bundle.data() + sizeof(TrzkHeader);
    uint32_t pos = 0;

    // Encrypt firmware bytes
    const uint8_t* fwPtr = reinterpret_cast<const uint8_t*>(firmwareBin.constData());
    for (uint32_t i = 0; i < fwSize; ++i) {
        payloadPtr[pos] = static_cast<char>(encryptTrzkByte(fwPtr[i], pos, salt));
        pos++;
    }

    // Encrypt html bytes
    const uint8_t* htmlPtr = reinterpret_cast<const uint8_t*>(htmlContent.constData());
    for (uint32_t i = 0; i < htmlSize; ++i) {
        payloadPtr[pos] = static_cast<char>(encryptTrzkByte(htmlPtr[i], pos, salt));
        pos++;
    }

    return bundle;
}

bool BinaryRenderer::unpackTrzkBundle(
    const QByteArray& bundleData,
    QByteArray& outFw,
    QByteArray& outHtml,
    QString& errorMsg
) {
    outFw.clear();
    outHtml.clear();

    if (bundleData.size() < static_cast<int>(sizeof(TrzkHeader))) {
        errorMsg = "Ukuran file lebih kecil dari header .trzk (24 bytes).";
        return false;
    }

    TrzkHeader header;
    std::memcpy(&header, bundleData.constData(), sizeof(TrzkHeader));

    if (std::memcmp(header.magic, TRZK_MAGIC, 8) != 0) {
        errorMsg = "Magic signature .trzk tidak cocok!";
        return false;
    }

    uint64_t totalPayload = static_cast<uint64_t>(header.fwSize) + static_cast<uint64_t>(header.htmlSize);
    if (bundleData.size() < static_cast<int>(sizeof(TrzkHeader) + totalPayload)) {
        errorMsg = "File .trzk tidak lengkap atau terpotong.";
        return false;
    }

    outFw.resize(header.fwSize);
    outHtml.resize(header.htmlSize);

    const uint8_t* cipherPtr = reinterpret_cast<const uint8_t*>(bundleData.constData() + sizeof(TrzkHeader));
    uint8_t* fwOutPtr = reinterpret_cast<uint8_t*>(outFw.data());
    uint8_t* htmlOutPtr = reinterpret_cast<uint8_t*>(outHtml.data());

    uint32_t runningCrc = 0;
    uint32_t pos = 0;

    for (uint32_t i = 0; i < header.fwSize; ++i) {
        uint8_t plain = decryptTrzkByte(cipherPtr[pos], pos, header.salt);
        fwOutPtr[i] = plain;
        runningCrc = calculateCrc32(&plain, 1, runningCrc);
        pos++;
    }

    for (uint32_t i = 0; i < header.htmlSize; ++i) {
        uint8_t plain = decryptTrzkByte(cipherPtr[pos], pos, header.salt);
        htmlOutPtr[i] = plain;
        runningCrc = calculateCrc32(&plain, 1, runningCrc);
        pos++;
    }

    if (runningCrc != header.payloadCrc) {
        errorMsg = QString("Integritas data rusak: CRC32 mismatch! Diharapkan: 0x%1, Hasil: 0x%2")
                       .arg(header.payloadCrc, 8, 16, QChar('0'))
                       .arg(runningCrc, 8, 16, QChar('0'));
        return false;
    }

    return true;
}

void BinaryRenderer::applyEncryption(QByteArray& data, const QByteArray& key) {
    if (data.isEmpty()) return;

    if (key.toUpper() == "TRZK" || key.isEmpty()) {
        // Stream Cipher Rolling Key (v0.1.0 Firmware Spec)
        uint8_t* ptr = reinterpret_cast<uint8_t*>(data.data());
        uint32_t salt = 0x54525A4B; // Dynamic seed salt
        for (int i = 0; i < data.size(); ++i) {
            ptr[i] = encryptTrzkByte(ptr[i], static_cast<uint32_t>(i), salt);
        }
    } else {
        // Custom Key XOR Scrambling
        const int keyLen = key.size();
        char* dataPtr = data.data();
        const char* keyPtr = key.constData();
        for (int i = 0; i < data.size(); ++i) {
            dataPtr[i] ^= keyPtr[i % keyLen];
        }
    }
}

QByteArray BinaryRenderer::renderTrack(
    const Trisuka::Model::DeviceTrack* track,
    const RenderSettings& settings,
    std::atomic<bool>& cancelFlag,
    ProgressCallback progressCb
) {
    if (!track) return {};

    const int totalFrames = std::max(1, static_cast<int>(std::round((settings.endT - settings.startT) * settings.fps)));
    const bool isUmbrella = (track->deviceType.toUpper() == "UMBRELLA");

    int ledsPerFrame = 1352;
    if (isUmbrella) {
        if (settings.channelMode == 1) ledsPerFrame = 990;
        else if (settings.channelMode == 2) ledsPerFrame = 362;
    } else {
        ledsPerFrame = (settings.leviwandMode == 0 ? (240 * 58) : (120 * 58));
    }
    const int frameSizeBytes = ledsPerFrame * 3;

    QByteArray fullBuffer;
    fullBuffer.reserve(totalFrames * frameSizeBytes);

    QElapsedTimer timer;
    timer.start();

    for (int frameIdx = 0; frameIdx < totalFrames; ++frameIdx) {
        if (cancelFlag.load()) {
            return {};
        }

        double frameTime = settings.startT + (frameIdx / static_cast<double>(settings.fps));
        const Trisuka::Model::TimelineClip* activeClip = track->getClipAtTime(frameTime);

        const int targetW = isUmbrella ? 52 : (settings.leviwandMode == 2 ? 240 : 120);
        const int targetH = isUmbrella ? 33 : (settings.leviwandMode == 2 ? 240 : 58);
        QImage frameImg;
        if (activeClip) {
            double localTime = frameTime - activeClip->startTime;
            frameImg = activeClip->getProcessedFrame(localTime, targetW, targetH);
        } else {
            frameImg = QImage(targetW, targetH, QImage::Format_RGB888);
            frameImg.fill(Qt::black);
        }

        QByteArray frameBytes;
        if (isUmbrella) {
            frameBytes = sampleUmbrellaFrame(frameImg, settings.channelMode);
        } else {
            frameBytes = sampleLeviwandFrame(frameImg, settings.leviwandMode);
        }

        fullBuffer.append(frameBytes);

        if (progressCb && (frameIdx % 10 == 0 || frameIdx == totalFrames - 1)) {
            double renderPct = ((frameIdx + 1) / static_cast<double>(totalFrames)) * 50.0; // 0..50%
            double elapsedSec = std::max(0.001, timer.elapsed() / 1000.0);
            double fpsRate = (frameIdx + 1) / elapsedSec;
            QString status = QString("Merender frame %1/%2 di RAM (%3 FPS)")
                                 .arg(frameIdx + 1)
                                 .arg(totalFrames)
                                 .arg(static_cast<int>(fpsRate));
            progressCb(fullBuffer.size(), totalFrames * frameSizeBytes, renderPct, fpsRate, status);
        }
    }

    // Apply encryption if enabled
    if (settings.encrypt) {
        applyEncryption(fullBuffer, settings.encryptionKey);
    }

    return fullBuffer;
}

#pragma pack(push, 1)
struct TrzkFileHeader {
    char magic[4];       // "TRZK"
    uint16_t width;      // Matrix width (e.g. 52 or 120)
    uint16_t height;     // Matrix height (e.g. 33 or 58)
    uint16_t numFrames;  // Total frames
    uint16_t fps;        // Target FPS
    uint16_t flags;      // Flags (1 = encrypted)
    uint16_t reserved;   // Reserved
};
#pragma pack(pop)

QByteArray BinaryRenderer::renderTrzkTrack(
    const Trisuka::Model::DeviceTrack* track,
    const RenderSettings& settings,
    std::atomic<bool>& cancelFlag,
    ProgressCallback progressCb
) {
    if (!track) return {};

    const int totalFrames = std::max(1, static_cast<int>(std::round((settings.endT - settings.startT) * settings.fps)));
    const bool isUmbrella = (track->deviceType.toUpper() == "UMBRELLA");

    // Render payload frames
    QByteArray payload = renderTrack(track, settings, cancelFlag, progressCb);
    if (payload.isEmpty() && cancelFlag.load()) {
        return {};
    }

    TrzkFileHeader header;
    header.magic[0] = 'T'; header.magic[1] = 'R'; header.magic[2] = 'Z'; header.magic[3] = 'K';
    header.width = isUmbrella ? 52 : (settings.leviwandMode == 0 ? 240 : 120);
    header.height = isUmbrella ? 33 : 58;
    header.numFrames = static_cast<uint16_t>(totalFrames);
    header.fps = static_cast<uint16_t>(settings.fps);
    header.flags = settings.encrypt ? 1 : 0;
    header.reserved = 0;

    QByteArray result;
    result.resize(sizeof(TrzkFileHeader) + payload.size());
    std::memcpy(result.data(), &header, sizeof(TrzkFileHeader));
    std::memcpy(result.data() + sizeof(TrzkFileHeader), payload.constData(), payload.size());

    return result;
}

} // namespace Trisuka::Core
