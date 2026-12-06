#pragma once

#include <QObject>
#include <QString>
#include <QMediaPlayer>
#include <QAudioOutput>
#include <vector>

namespace Trisuka::Test {
class SystemAuditRunner;
}

namespace Trisuka::Core {

class AudioManager : public QObject {
    Q_OBJECT
    friend class Trisuka::Test::SystemAuditRunner;
public:
    explicit AudioManager(QObject* parent = nullptr);
    ~AudioManager() override;

    bool loadAudio(const QString& filePath);
    void unloadAudio();
    void play(double startPosSec = 0.0);
    void pause();
    void stop();
    void seek(double seconds);
    void setVolume(float volume); // 0.0 to 1.0
    void setMuted(bool muted) { if (m_audioOutput) m_audioOutput->setMuted(muted); }
    bool isMuted() const { return m_audioOutput ? m_audioOutput->isMuted() : false; }
    float volume() const { return m_audioOutput ? m_audioOutput->volume() : 1.0f; }
    QString currentAudioPath() const { return m_filePath; }

    bool hasAudio() const { return m_hasAudio; }
    bool isLoaded() const { return m_hasAudio; }
    QString filePath() const { return m_filePath; }
    double durationSeconds() const { return m_durationSec; }
    const std::vector<float>& waveformPeaks() const { return m_waveformPeaks; }

    // Transient & Beat Drop Detection
    std::vector<double> detectBeatDrops(float threshold = 0.45f, float minDistanceSec = 0.20f, float minProminence = 0.12f);

    // Audio offset slip
    double audioOffset() const { return m_audioOffsetSec; }
    void setAudioOffset(double offsetSec) { m_audioOffsetSec = offsetSec; }

signals:
    void audioLoaded(const QString& path, double durationSec);
    void positionChanged(double seconds);
    void playbackFinished();
    void waveformUpdated();
    void beatDropsDetected(const std::vector<double>& timestamps);

private:
    void extractWaveform();
    bool decodeWavPcm(const QString& path);
    void generateRhythmicFallback();

    QMediaPlayer* m_player = nullptr;
    QAudioOutput* m_audioOutput = nullptr;

    bool m_hasAudio = false;
    QString m_filePath;
    double m_durationSec = 0.0;
    double m_audioOffsetSec = 0.0;
    std::vector<float> m_waveformPeaks;
};

} // namespace Trisuka::Core
