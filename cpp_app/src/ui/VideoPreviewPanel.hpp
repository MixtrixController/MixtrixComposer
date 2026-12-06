#pragma once

#include <QFrame>
#include <QLabel>
#include <QPushButton>
#include <QThread>
#include <QMap>
#include <QPixmap>
#include <QMutex>
#include <opencv2/opencv.hpp>

namespace Trisuka::UI {

class VideoPreloadWorker : public QThread {
    Q_OBJECT
public:
    VideoPreloadWorker(const QString& videoPath, int maxCacheFrames = 5000, int targetWidth = 640, QObject* parent = nullptr);
    ~VideoPreloadWorker() override;

    void stop();

signals:
    void frameReady(int frameIdx, const QPixmap& pix);
    void preloadProgress(int current, int total);
    void preloadFinished();

protected:
    void run() override;

private:
    QString m_videoPath;
    int m_maxCacheFrames;
    int m_targetWidth;
    std::atomic<bool> m_isRunning{true};
};

class VideoPreviewPanel : public QFrame {
    Q_OBJECT
public:
    explicit VideoPreviewPanel(QWidget* parent = nullptr);
    ~VideoPreviewPanel() override;

    bool loadVideo(const QString& filePath);
    void unloadVideo();
    void seek(double timeSec);
    void displayFrameAt(double timeSec, bool isContinuous = false);

    QString currentVideoPath() const { return m_currentVideoPath; }
    double videoDuration() const { return m_videoDuration; }
    int totalFrames() const { return m_totalFrames; }
    double fps() const { return m_fps; }

signals:
    void closeRequested();
    void videoLoaded(const QString& path, double duration);
    void videoUnloaded();
    void videoDropped(const QString& path);

protected:
    void dragEnterEvent(QDragEnterEvent* event) override;
    void dropEvent(QDropEvent* event) override;
    void mousePressEvent(QMouseEvent* event) override;

private slots:
    void onSelectVideoFile();
    void onPreloadedFrame(int idx, const QPixmap& pix);
    void onPreloadProgress(int current, int total);
    void onPreloadFinished();

private:
    void setupUI();

    QLabel* m_lblTitle = nullptr;
    QLabel* m_lblRamStatus = nullptr;
    QPushButton* m_btnLoadVideo = nullptr;
    QPushButton* m_btnClose = nullptr;
    QLabel* m_lblFrame = nullptr;

    cv::VideoCapture m_cap;
    QString m_currentVideoPath;
    double m_videoDuration = 0.0;
    double m_fps = 25.0;
    int m_totalFrames = 0;
    double m_lastSeekTime = -1.0;

    QMap<int, QPixmap> m_ramPool;
    QMutex m_poolMutex;
    VideoPreloadWorker* m_preloadWorker = nullptr;
};

} // namespace Trisuka::UI
