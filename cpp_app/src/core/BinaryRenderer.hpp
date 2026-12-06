#pragma once

#include <QByteArray>
#include <QString>
#include <QImage>
#include <QRandomGenerator>
#include <functional>
#include <atomic>
#include <vector>
#include <cstdint>
#include <cstring>
#include "../model/DeviceTrack.hpp"

namespace Trisuka::Core {

// =========================================================================
// FIRMWARE v0.1.0 TRZK BUNDLE CONSTANTS & STRUCTURES
// =========================================================================
static constexpr uint8_t TRZK_MASTER_KEY[16] = {
    0x54, 0x52, 0x5A, 0x4B, 0x9E, 0x37, 0x79, 0xB9,
    0x7F, 0x4A, 0x7C, 0x15, 0xF3, 0x9C, 0xC0, 0x60
};

static constexpr uint8_t TRZK_MAGIC[8] = {'T', 'R', 'Z', 'K', 0x09, 0x26, 0xA5, 0x5A};

#pragma pack(push, 1)
struct TrzkHeader {
    uint8_t  magic[8];    // {'T', 'R', 'Z', 'K', 0x09, 0x26, 0xA5, 0x5A}
    uint32_t fwSize;      // Size of plaintext firmware binary
    uint32_t htmlSize;    // Size of plaintext /PixelStudio/index.html
    uint32_t salt;        // 32-bit dynamic encryption salt
    uint32_t payloadCrc;  // CRC32 of plaintext (fw + html)
};
#pragma pack(pop)

struct UmbrellaCoord {
    float normX;
    float normY;
    int rowIdx;
    bool isP1; // true if row 0..22 (P1: 990 LEDs), false if row 23..32 (P2: 362 LEDs)
};

struct RenderSettings {
    double startT = 0.0;
    double endT = 30.0;
    int fps = 25;
    int leviwandMode = 0;   // 0: Hybrid Dual, 1: Orbit, 2: Spin 360
    int channelMode = 0;    // 0: Combined P1+P2 (1352 LEDs), 1: P1 Only (990 LEDs), 2: P2 Only (362 LEDs)
    bool encrypt = false;
    QByteArray encryptionKey = "TRZK";
};

class BinaryRenderer {
public:
    using ProgressCallback = std::function<void(qint64 currBytes, qint64 totalBytes, double pct, double fpsRate, const QString& status)>;

    BinaryRenderer();

    // Renders the device track from startT to endT into raw binary bytes (.bin)
    QByteArray renderTrack(
        const Trisuka::Model::DeviceTrack* track,
        const RenderSettings& settings,
        std::atomic<bool>& cancelFlag,
        ProgressCallback progressCb = nullptr
    );

    // Renders full .trzk package with header and payload
    QByteArray renderTrzkTrack(
        const Trisuka::Model::DeviceTrack* track,
        const RenderSettings& settings,
        std::atomic<bool>& cancelFlag,
        ProgressCallback progressCb = nullptr
    );

    // Samples a single Payung frame (1352 LEDs, or P1/P2 channel)
    static QByteArray sampleUmbrellaFrame(const QImage& sourceImage, int channelMode = 0);

    // Samples a Leviwand POV frame (Hybrid, Orbit, or Spin)
    static QByteArray sampleLeviwandFrame(const QImage& sourceImage, int modeIdx = 0);

    // Stream Cipher Rolling Key (v0.1.0 Firmware Spec)
    static inline uint8_t encryptTrzkByte(uint8_t plainByte, uint32_t pos, uint32_t salt) {
        uint8_t k = TRZK_MASTER_KEY[pos & 0x0F];
        uint8_t s = static_cast<uint8_t>((salt >> ((pos & 3) * 8)) & 0xFF);
        uint32_t mix = (pos * 0x45D9F3B) ^ salt;
        uint8_t m = static_cast<uint8_t>((mix >> 16) ^ (mix & 0xFF));
        uint8_t unxored = static_cast<uint8_t>((plainByte << 3) | (plainByte >> 5));
        return unxored ^ static_cast<uint8_t>(k + s) ^ m;
    }

    static inline uint8_t decryptTrzkByte(uint8_t cipherByte, uint32_t pos, uint32_t salt) {
        uint8_t k = TRZK_MASTER_KEY[pos & 0x0F];
        uint8_t s = static_cast<uint8_t>((salt >> ((pos & 3) * 8)) & 0xFF);
        uint32_t mix = (pos * 0x45D9F3B) ^ salt;
        uint8_t m = static_cast<uint8_t>((mix >> 16) ^ (mix & 0xFF));
        uint8_t unxored = cipherByte ^ static_cast<uint8_t>(k + s) ^ m;
        return static_cast<uint8_t>((unxored >> 3) | (unxored << 5));
    }

    // Standard IEEE 802.3 CRC32 matching ESP-IDF rom/crc.h crc32_le
    static uint32_t calculateCrc32(const uint8_t* data, size_t len, uint32_t runningCrc = 0);
    static uint32_t calculateCrc32(const QByteArray& data, uint32_t runningCrc = 0);

    // Bundles Firmware .bin and /PixelStudio/index.html into encrypted .trzk package
    static QByteArray createTrzkBundle(
        const QByteArray& firmwareBin,
        const QByteArray& htmlContent = QByteArray(),
        uint32_t salt = 0
    );

    // Unpacks and validates encrypted .trzk package against CRC32
    static bool unpackTrzkBundle(
        const QByteArray& bundleData,
        QByteArray& outFw,
        QByteArray& outHtml,
        QString& errorMsg
    );

    // Applies Rolling Key Stream Cipher / XOR key encryption
    static void applyEncryption(QByteArray& data, const QByteArray& key);

private:
    static void initUmbrellaCoords();
    static void initSpinCoords();

    static inline bool s_coordsInitialized = false;
    static inline std::vector<UmbrellaCoord> s_umbrellaCoords;
    static inline int s_spinPx[120][58];
    static inline int s_spinPy[120][58];
};

} // namespace Trisuka::Core
