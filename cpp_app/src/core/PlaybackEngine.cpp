#include "PlaybackEngine.hpp"
#include <QPainter>
#include <algorithm>

namespace Trisuka::Core {

PlaybackEngine::PlaybackEngine(QObject* parent) : QObject(parent) {
    m_timer = new QTimer(this);
    m_timer->setInterval(16); // ~60 Hz
    m_timer->setTimerType(Qt::PreciseTimer);
    connect(m_timer, &QTimer::timeout, this, &PlaybackEngine::onTick);
}

void PlaybackEngine::setRange(double startSec, double endSec) {
    m_startRange = std::max(0.0, startSec);
    m_endRange = std::max(m_startRange + 0.1, endSec);
}

void PlaybackEngine::setFps(int fps) {
    m_fps = std::clamp(fps, 10, 120);
    int intervalMs = std::max(8, 1000 / m_fps);
    m_timer->setInterval(intervalMs);
}

void PlaybackEngine::play() {
    if (m_isPlaying) return;

    m_isPlaying = true;
    m_elapsedTimer.start();
    m_lastElapsedSec = 0.0;
    m_timer->start();
    emit playbackStateChanged(true);
}

void PlaybackEngine::pause() {
    if (!m_isPlaying) return;

    m_isPlaying = false;
    m_timer->stop();
    emit playbackStateChanged(false);
}

void PlaybackEngine::stop() {
    m_isPlaying = false;
    m_timer->stop();
    m_currentTime = m_startRange;
    emit playheadUpdated(m_currentTime);
    extractAndEmitFrame();
    emit playbackStateChanged(false);
}

void PlaybackEngine::seek(double seconds) {
    m_currentTime = std::clamp(seconds, 0.0, 3600.0);
    m_lastElapsedSec = m_elapsedTimer.isValid() ? (m_elapsedTimer.elapsed() / 1000.0) : 0.0;
    emit playheadUpdated(m_currentTime);
    extractAndEmitFrame();
}

void PlaybackEngine::onTick() {
    if (!m_isPlaying) return;

    double elapsed = m_elapsedTimer.elapsed() / 1000.0;
    double delta = elapsed - m_lastElapsedSec;
    m_lastElapsedSec = elapsed;

    // Guard against large time jumps
    if (delta > 0.1) delta = 0.016;

    m_currentTime += delta;

    // Check bounds & loop
    if (m_currentTime >= m_endRange) {
        if (m_isLooping) {
            m_currentTime = m_startRange;
        } else {
            m_currentTime = m_endRange;
            pause();
        }
    }

    emit playheadUpdated(m_currentTime);
    extractAndEmitFrame();
}

void PlaybackEngine::extractAndEmitFrame() {
    if (!m_tracks || m_tracks->empty()) {
        return;
    }

    // Default target resolution 52x33 for Umbrella
    int targetW = 52;
    int targetH = 33;

    // Query active device tracks and compose active clips
    for (const auto& track : *m_tracks) {
        if (track.deviceType == "LEVIWAND") {
            targetW = 120;
            targetH = 58;
        }

        std::vector<const Model::TimelineClip*> activeClips;
        for (const auto& clip : track.clips) {
            if (m_currentTime >= clip.startTime && m_currentTime < (clip.startTime + clip.duration)) {
                activeClips.push_back(&clip);
            }
        }

        if (!activeClips.empty()) {
            QImage composite(targetW, targetH, QImage::Format_ARGB32_Premultiplied);
            composite.fill(Qt::transparent);

            QPainter painter(&composite);
            painter.setCompositionMode(QPainter::CompositionMode_SourceOver);

            for (const auto* clip : activeClips) {
                double localTime = m_currentTime - clip->startTime;
                QImage clipFrame = clip->getProcessedFrame(localTime, targetW, targetH);
                if (!clipFrame.isNull()) {
                    painter.drawImage(0, 0, clipFrame);
                }
            }
            painter.end();

            emit frameReady(composite.convertToFormat(QImage::Format_RGB32));
            return;
        }
    }

    // If no clip active at current time, emit empty black frame
    QImage black(targetW, targetH, QImage::Format_RGB32);
    black.fill(QColor(0, 0, 0));
    emit frameReady(black);
}

} // namespace Trisuka::Core
