#include "AudioManager.hpp"
#include <QUrl>
#include <QFileInfo>
#include <QFile>
#include <cmath>
#include <algorithm>
#include <cstring>

namespace Trisuka::Core {

AudioManager::AudioManager(QObject* parent) : QObject(parent) {
    m_player = new QMediaPlayer(this);
    m_audioOutput = new QAudioOutput(this);
    m_player->setAudioOutput(m_audioOutput);
    m_audioOutput->setVolume(1.0f);

    connect(m_player, &QMediaPlayer::durationChanged, this, [this](qint64 durMs) {
        if (durMs > 0) {
            m_durationSec = durMs / 1000.0;
            emit audioLoaded(m_filePath, m_durationSec);
            emit waveformUpdated();
        }
    });

    connect(m_player, &QMediaPlayer::positionChanged, this, [this](qint64 posMs) {
        emit positionChanged((posMs / 1000.0) + m_audioOffsetSec);
    });

    connect(m_player, &QMediaPlayer::mediaStatusChanged, this, [this](QMediaPlayer::MediaStatus status) {
        if (status == QMediaPlayer::EndOfMedia) {
            emit playbackFinished();
        }
    });
}

AudioManager::~AudioManager() {
    unloadAudio();
}

bool AudioManager::loadAudio(const QString& filePath) {
    if (filePath.isEmpty() || !QFileInfo::exists(filePath)) {
        return false;
    }

    m_filePath = filePath;
    m_player->setSource(QUrl::fromLocalFile(filePath));
    m_hasAudio = true;
    m_durationSec = 120.0; // temporary default until durationChanged or WAV decode

    extractWaveform();
    emit audioLoaded(filePath, m_durationSec);
    return true;
}

void AudioManager::unloadAudio() {
    if (m_player) {
        m_player->stop();
        m_player->setSource(QUrl());
    }
    m_hasAudio = false;
    m_filePath.clear();
    m_durationSec = 0.0;
    m_audioOffsetSec = 0.0;
    m_waveformPeaks.clear();
    emit waveformUpdated();
}

void AudioManager::play(double startPosSec) {
    if (m_player && m_hasAudio) {
        double targetSec = std::max(0.0, startPosSec - m_audioOffsetSec);
        m_player->setPosition(static_cast<qint64>(targetSec * 1000.0));
        m_player->play();
    }
}

void AudioManager::pause() {
    if (m_player && m_hasAudio) {
        m_player->pause();
    }
}

void AudioManager::stop() {
    if (m_player && m_hasAudio) {
        m_player->stop();
        m_player->setPosition(0);
    }
}

void AudioManager::seek(double seconds) {
    if (m_player && m_hasAudio) {
        double targetSec = std::max(0.0, seconds - m_audioOffsetSec);
        m_player->setPosition(static_cast<qint64>(targetSec * 1000.0));
    }
}

void AudioManager::setVolume(float volume) {
    if (m_audioOutput) {
        m_audioOutput->setVolume(std::clamp(volume, 0.0f, 1.0f));
    }
}

void AudioManager::extractWaveform() {
    if (decodeWavPcm(m_filePath)) {
        emit waveformUpdated();
        return;
    }
    generateRhythmicFallback();
    emit waveformUpdated();
}

bool AudioManager::decodeWavPcm(const QString& path) {
    QFile file(path);
    if (!file.open(QIODevice::ReadOnly)) {
        return false;
    }

    QByteArray header = file.read(12);
    if (header.size() < 12 || std::memcmp(header.data(), "RIFF", 4) != 0 || std::memcmp(header.data() + 8, "WAVE", 4) != 0) {
        return false;
    }

    uint16_t audioFormat = 0;
    uint16_t numChannels = 0;
    uint32_t sampleRate = 0;
    uint16_t bitsPerSample = 0;
    qint64 dataOffset = 0;
    qint64 dataSize = 0;

    // Scan chunks
    while (!file.atEnd()) {
        char chunkId[4];
        if (file.read(chunkId, 4) < 4) break;
        uint32_t chunkSize = 0;
        if (file.read(reinterpret_cast<char*>(&chunkSize), 4) < 4) break;

        if (std::memcmp(chunkId, "fmt ", 4) == 0) {
            QByteArray fmtData = file.read(chunkSize);
            if (fmtData.size() >= 16) {
                std::memcpy(&audioFormat, fmtData.data(), 2);
                std::memcpy(&numChannels, fmtData.data() + 2, 2);
                std::memcpy(&sampleRate, fmtData.data() + 4, 4);
                std::memcpy(&bitsPerSample, fmtData.data() + 14, 2);
            }
        } else if (std::memcmp(chunkId, "data", 4) == 0) {
            dataOffset = file.pos();
            dataSize = chunkSize;
            break;
        } else {
            file.seek(file.pos() + chunkSize);
        }
    }

    if (numChannels == 0 || sampleRate == 0 || bitsPerSample == 0 || dataSize <= 0) {
        return false;
    }

    // Calculate actual duration
    int bytesPerSample = bitsPerSample / 8;
    int blockAlign = numChannels * bytesPerSample;
    if (blockAlign <= 0) return false;
    int totalSamples = static_cast<int>(dataSize / blockAlign);
    m_durationSec = static_cast<double>(totalSamples) / sampleRate;

    // Read and sample peaks
    const int targetBins = 800;
    m_waveformPeaks.clear();
    m_waveformPeaks.resize(targetBins, 0.0f);

    int samplesPerBin = std::max(1, totalSamples / targetBins);
    file.seek(dataOffset);

    QByteArray pcmBuffer = file.read(dataSize);
    const char* rawPtr = pcmBuffer.constData();

    for (int bin = 0; bin < targetBins; ++bin) {
        int startSample = bin * samplesPerBin;
        int endSample = std::min(totalSamples, startSample + samplesPerBin);
        float maxAmp = 0.0f;

        for (int s = startSample; s < endSample; ++s) {
            int byteIndex = s * blockAlign;
            if (byteIndex + bytesPerSample > pcmBuffer.size()) break;

            float sampleVal = 0.0f;
            if (bitsPerSample == 16) {
                int16_t val;
                std::memcpy(&val, rawPtr + byteIndex, 2);
                sampleVal = std::abs(val) / 32768.0f;
            } else if (bitsPerSample == 8) {
                uint8_t val = static_cast<uint8_t>(rawPtr[byteIndex]);
                sampleVal = std::abs(val - 128) / 128.0f;
            } else if (bitsPerSample == 24) {
                int32_t val = (static_cast<uint8_t>(rawPtr[byteIndex + 2]) << 24) |
                              (static_cast<uint8_t>(rawPtr[byteIndex + 1]) << 16) |
                              (static_cast<uint8_t>(rawPtr[byteIndex]) << 8);
                val >>= 8;
                sampleVal = std::abs(val) / 8388608.0f;
            } else if (bitsPerSample == 32) {
                float val;
                std::memcpy(&val, rawPtr + byteIndex, 4);
                sampleVal = std::abs(val);
            }

            if (sampleVal > maxAmp) {
                maxAmp = sampleVal;
            }
        }
        m_waveformPeaks[bin] = std::clamp(maxAmp, 0.02f, 1.0f);
    }

    return true;
}

void AudioManager::generateRhythmicFallback() {
    m_waveformPeaks.clear();
    const int numPeaks = 800;
    m_waveformPeaks.reserve(numPeaks);

    uint32_t seed = 0;
    for (QChar c : m_filePath) {
        seed = seed * 33 + c.unicode();
    }

    for (int i = 0; i < numPeaks; ++i) {
        float f = static_cast<float>(i) / numPeaks;
        float beat = std::abs(std::sin(f * 3.14159f * 36.0f + (seed % 10)));
        float harmonic = 0.4f * std::sin(f * 3.14159f * 108.0f);
        float noise = 0.1f * ((seed * (i + 1)) % 100) / 100.0f;
        float peak = std::clamp(beat * 0.7f + harmonic * 0.2f + noise, 0.05f, 0.95f);
        m_waveformPeaks.push_back(peak);
    }
}

std::vector<double> AudioManager::detectBeatDrops(float threshold, float minDistanceSec, float minProminence) {
    std::vector<double> results;
    if (m_waveformPeaks.size() < 10 || m_durationSec <= 0.0) {
        return results;
    }

    double ptsPerSec = static_cast<double>(m_waveformPeaks.size()) / m_durationSec;
    int minDistSamples = std::max(2, static_cast<int>(ptsPerSec * minDistanceSec));
    int n = static_cast<int>(m_waveformPeaks.size());

    int lastPeakIdx = -minDistSamples;

    for (int i = 1; i < n - 1; ++i) {
        float val = m_waveformPeaks[i];
        if (val >= threshold && val > m_waveformPeaks[i - 1] && val > m_waveformPeaks[i + 1]) {
            if (i - lastPeakIdx >= minDistSamples) {
                // Calculate prominence: height above local valley
                float leftMin = val;
                for (int l = i - 1; l >= std::max(0, i - minDistSamples); --l) {
                    leftMin = std::min(leftMin, m_waveformPeaks[l]);
                    if (m_waveformPeaks[l] > val) break;
                }
                float rightMin = val;
                for (int r = i + 1; r <= std::min(n - 1, i + minDistSamples); ++r) {
                    rightMin = std::min(rightMin, m_waveformPeaks[r]);
                    if (m_waveformPeaks[r] > val) break;
                }
                float prominence = val - std::max(leftMin, rightMin);
                if (prominence >= minProminence) {
                    double timestamp = i / ptsPerSec;
                    results.push_back(timestamp);
                    lastPeakIdx = i;
                }
            }
        }
    }

    emit beatDropsDetected(results);
    return results;
}

} // namespace Trisuka::Core
