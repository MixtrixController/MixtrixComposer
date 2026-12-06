#pragma once

#include <QObject>
#include <QTimer>
#include <QElapsedTimer>
#include <QImage>
#include <vector>
#include "../model/DeviceTrack.hpp"

namespace Trisuka::Core {

class PlaybackEngine : public QObject {
    Q_OBJECT
public:
    explicit PlaybackEngine(QObject* parent = nullptr);

    void setTracks(std::vector<Model::DeviceTrack>* tracks) { m_tracks = tracks; }
    void setRange(double startSec, double endSec);
    void setLoop(bool loop) { m_isLooping = loop; }
    void setFps(int fps);

    bool isPlaying() const { return m_isPlaying; }
    double currentTime() const { return m_currentTime; }
    double startRange() const { return m_startRange; }
    double endRange() const { return m_endRange; }

public slots:
    void play();
    void pause();
    void stop();
    void seek(double seconds);

signals:
    void playheadUpdated(double seconds);
    void frameReady(const QImage& frame);
    void playbackStateChanged(bool isPlaying);

private slots:
    void onTick();

private:
    void extractAndEmitFrame();

    std::vector<Model::DeviceTrack>* m_tracks = nullptr;
    QTimer* m_timer = nullptr;
    QElapsedTimer m_elapsedTimer;

    bool m_isPlaying = false;
    bool m_isLooping = true;
    double m_currentTime = 0.0;
    double m_startRange = 0.0;
    double m_endRange = 30.0;
    int m_fps = 60; // Smooth 60 FPS tick
    double m_lastElapsedSec = 0.0;
};

} // namespace Trisuka::Core
