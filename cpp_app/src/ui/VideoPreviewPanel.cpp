#include "VideoPreviewPanel.hpp"
#include <QVBoxLayout>
#include <QHBoxLayout>
#include <QFileDialog>
#include <QFileInfo>
#include <QDragEnterEvent>
#include <QDropEvent>
#include <QMimeData>
#include <QImage>

namespace Trisuka::UI {

// ============================================================================
// VideoPreloadWorker Implementation
// ============================================================================
VideoPreloadWorker::VideoPreloadWorker(const QString& videoPath, int maxCacheFrames, int targetWidth, QObject* parent)
    : QThread(parent), m_videoPath(videoPath), m_maxCacheFrames(maxCacheFrames), m_targetWidth(targetWidth) {}

VideoPreloadWorker::~VideoPreloadWorker() {
    stop();
    wait(500);
}

void VideoPreloadWorker::stop() {
    m_isRunning = false;
}

void VideoPreloadWorker::run() {
    cv::VideoCapture cap(m_videoPath.toStdString());
    if (!cap.isOpened()) return;

    int total = static_cast<int>(cap.get(cv::CAP_PROP_FRAME_COUNT));
    int limit = std::min(total, m_maxCacheFrames);
    int frameIdx = 0;

    while (m_isRunning && frameIdx < limit) {
        cv::Mat frame;
        if (!cap.read(frame) || frame.empty()) break;

        if (frame.cols > m_targetWidth) {
            double scale = static_cast<double>(m_targetWidth) / frame.cols;
            int newH = std::max(2, static_cast<int>(frame.rows * scale));
            cv::resize(frame, frame, cv::Size(m_targetWidth, newH), 0, 0, cv::INTER_AREA);
        }

        cv::cvtColor(frame, frame, cv::COLOR_BGR2RGB);
        QImage qimg(frame.data, frame.cols, frame.rows, static_cast<int>(frame.step), QImage::Format_RGB888);
        QPixmap pix = QPixmap::fromImage(qimg.copy());

        emit frameReady(frameIdx, pix);
        frameIdx++;

        if (frameIdx % 25 == 0) {
            emit preloadProgress(frameIdx, limit);
        }
    }

    cap.release();
    if (m_isRunning) {
        emit preloadProgress(frameIdx, limit);
        emit preloadFinished();
    }
}

// ============================================================================
// VideoPreviewPanel Implementation
// ============================================================================
VideoPreviewPanel::VideoPreviewPanel(QWidget* parent) : QFrame(parent) {
    setObjectName("videoPreviewPanel");
    setAcceptDrops(true);
    setupUI();
}

VideoPreviewPanel::~VideoPreviewPanel() {
    unloadVideo();
}

void VideoPreviewPanel::setupUI() {
    setStyleSheet(R"(
        QFrame#videoPreviewPanel {
            background-color: #07090e;
            border: 1px solid #1a2234;
            border-radius: 8px;
        }
    )");

    auto* layout = new QVBoxLayout(this);
    layout->setContentsMargins(8, 8, 8, 8);
    layout->setSpacing(6);

    // Header bar
    auto* header = new QHBoxLayout();
    header->setContentsMargins(4, 0, 4, 0);

    m_lblTitle = new QLabel(QString::fromUtf8("✦ Video Preview (MP4)"), this);
    m_lblTitle->setStyleSheet("color: #d500f9; font-weight: bold; font-size: 11px; background: transparent; border: none;");
    header->addWidget(m_lblTitle);

    header->addStretch();

    m_lblRamStatus = new QLabel("RAM Pool: Standby", this);
    m_lblRamStatus->setStyleSheet(R"(
        color: #d500f9;
        font-size: 10px;
        font-weight: bold;
        background: rgba(213, 0, 249, 0.12);
        border: 1px solid rgba(213, 0, 249, 0.35);
        border-radius: 4px;
        padding: 2px 6px;
    )");
    header->addWidget(m_lblRamStatus);

    m_btnLoadVideo = new QPushButton("Pilih Video", this);
    m_btnLoadVideo->setCursor(Qt::PointingHandCursor);
    m_btnLoadVideo->setStyleSheet(R"(
        QPushButton {
            background-color: #1e1226;
            color: #d500f9;
            border: 1px solid #4a1458;
            border-radius: 4px;
            padding: 3px 8px;
            font-size: 10px;
            font-weight: bold;
        }
        QPushButton:hover {
            background-color: #d500f9;
            color: #ffffff;
        }
    )");
    connect(m_btnLoadVideo, &QPushButton::clicked, this, &VideoPreviewPanel::onSelectVideoFile);
    header->addWidget(m_btnLoadVideo);

    m_btnClose = new QPushButton(QString::fromUtf8("✕"), this);
    m_btnClose->setCursor(Qt::PointingHandCursor);
    m_btnClose->setToolTip("Sembunyikan Video Preview");
    m_btnClose->setStyleSheet(R"(
        QPushButton {
            background: transparent;
            color: #8da4be;
            border: none;
            font-size: 12px;
            font-weight: bold;
            padding: 2px 6px;
        }
        QPushButton:hover {
            color: #00e5ff;
        }
    )");
    connect(m_btnClose, &QPushButton::clicked, this, &VideoPreviewPanel::closeRequested);
    header->addWidget(m_btnClose);

    layout->addLayout(header);

    // Frame Display Label
    m_lblFrame = new QLabel(this);
    m_lblFrame->setAlignment(Qt::AlignCenter);
    m_lblFrame->setSizePolicy(QSizePolicy::Ignored, QSizePolicy::Ignored);
    m_lblFrame->setMinimumSize(100, 80);
    m_lblFrame->setStyleSheet(R"(
        background-color: #030508;
        border: 1px dashed #1a2438;
        border-radius: 6px;
        color: #8da4be;
        font-size: 11px;
    )");
    m_lblFrame->setText(QString::fromUtf8("🎬\n\nKlik di sini atau seret file Video (MP4)\nuntuk memutar video referensi pertunjukan"));
    m_lblFrame->setCursor(Qt::PointingHandCursor);
    layout->addWidget(m_lblFrame, 1);
}

void VideoPreviewPanel::mousePressEvent(QMouseEvent* event) {
    Q_UNUSED(event);
    onSelectVideoFile();
}

void VideoPreviewPanel::onSelectVideoFile() {
    QString path = QFileDialog::getOpenFileName(
        this,
        "Pilih File Video (MP4)",
        "",
        "Video Files (*.mp4 *.mkv *.avi *.mov);;All Files (*.*)"
    );
    if (!path.isEmpty()) {
        loadVideo(path);
    }
}

bool VideoPreviewPanel::loadVideo(const QString& filePath) {
    if (!QFileInfo::exists(filePath)) return false;

    unloadVideo();

    m_cap.open(filePath.toStdString());
    if (!m_cap.isOpened()) {
        m_lblFrame->setText(QString("Gagal membuka file video:\n%1").arg(QFileInfo(filePath).fileName()));
        return false;
    }

    m_currentVideoPath = filePath;
    m_totalFrames = static_cast<int>(m_cap.get(cv::CAP_PROP_FRAME_COUNT));
    m_fps = m_cap.get(cv::CAP_PROP_FPS);
    if (m_fps <= 0.0) m_fps = 25.0;
    m_videoDuration = m_totalFrames / m_fps;
    m_lastSeekTime = -1.0;

    m_lblRamStatus->setText("RAM Pool: Buffering...");

    m_preloadWorker = new VideoPreloadWorker(filePath, 5000, 640, this);
    connect(m_preloadWorker, &VideoPreloadWorker::frameReady, this, &VideoPreviewPanel::onPreloadedFrame);
    connect(m_preloadWorker, &VideoPreloadWorker::preloadProgress, this, &VideoPreviewPanel::onPreloadProgress);
    connect(m_preloadWorker, &VideoPreloadWorker::preloadFinished, this, &VideoPreviewPanel::onPreloadFinished);
    m_preloadWorker->start();

    emit videoLoaded(filePath, m_videoDuration);
    emit videoDropped(filePath);
    seek(0.0);
    return true;
}

void VideoPreviewPanel::unloadVideo() {
    if (m_preloadWorker) {
        m_preloadWorker->stop();
        m_preloadWorker->wait(400);
        delete m_preloadWorker;
        m_preloadWorker = nullptr;
    }

    if (m_cap.isOpened()) {
        m_cap.release();
    }

    m_currentVideoPath.clear();
    m_videoDuration = 0.0;
    m_totalFrames = 0;
    m_lastSeekTime = -1.0;

    {
        QMutexLocker locker(&m_poolMutex);
        m_ramPool.clear();
    }

    m_lblRamStatus->setText("RAM Pool: Standby");
    m_lblFrame->clear();
    m_lblFrame->setText(QString::fromUtf8("🎬\n\nKlik di sini atau seret file Video (MP4)\nuntuk memutar video referensi pertunjukan"));
    emit videoUnloaded();
}

void VideoPreviewPanel::onPreloadedFrame(int idx, const QPixmap& pix) {
    QMutexLocker locker(&m_poolMutex);
    m_ramPool[idx] = pix;
}

void VideoPreviewPanel::onPreloadProgress(int current, int total) {
    int pct = total > 0 ? (current * 100 / total) : 0;
    int mb = static_cast<int>(current * 0.7);
    m_lblRamStatus->setText(QString("RAM Pool: %1% (%2 MB)").arg(pct).arg(mb));
}

void VideoPreviewPanel::onPreloadFinished() {
    int totalCount = 0;
    {
        QMutexLocker locker(&m_poolMutex);
        totalCount = m_ramPool.size();
    }
    int mb = static_cast<int>(totalCount * 0.7);
    m_lblRamStatus->setText(QString("RAM Pool: 100% Ready (%1 MB)").arg(mb));
}

void VideoPreviewPanel::displayFrameAt(double timeSec, bool isContinuous) {
    if (!m_cap.isOpened()) return;

    int frameIdx = static_cast<int>(std::round(timeSec * m_fps));

    // 1. Instant RAM Memory Pool check (< 0.01ms, zero disk I/O)
    {
        QMutexLocker locker(&m_poolMutex);
        if (m_ramPool.contains(frameIdx)) {
            const QPixmap& pix = m_ramPool[frameIdx];
            QSize targetSize = m_lblFrame->size();
            if (targetSize.width() > 10 && targetSize.height() > 10) {
                m_lblFrame->setPixmap(pix.scaled(targetSize, Qt::KeepAspectRatio, Qt::FastTransformation));
            } else {
                m_lblFrame->setPixmap(pix);
            }
            m_lastSeekTime = timeSec;
            return;
        }
    }

    // 2. Sequential fallback if frame has not yet been preloaded into RAM
    bool needSeek = true;
    if (isContinuous && m_lastSeekTime >= 0.0) {
        double diff = timeSec - m_lastSeekTime;
        if (diff >= 0.0 && diff < 0.15) {
            needSeek = false;
        }
    }

    if (needSeek) {
        double msec = std::max(0.0, timeSec * 1000.0);
        m_cap.set(cv::CAP_PROP_POS_MSEC, msec);
    }

    cv::Mat frame;
    if (m_cap.read(frame) && !frame.empty()) {
        m_lastSeekTime = timeSec;

        QSize targetSize = m_lblFrame->size();
        if (targetSize.width() < 100 || targetSize.height() < 60) {
            targetSize = QSize(320, 240);
        }
        int maxW = std::clamp(targetSize.width(), 160, 640);
        if (frame.cols > maxW) {
            double scale = static_cast<double>(maxW) / frame.cols;
            int newH = std::max(2, static_cast<int>(frame.rows * scale));
            cv::resize(frame, frame, cv::Size(maxW, newH), 0, 0, cv::INTER_AREA);
        }

        cv::cvtColor(frame, frame, cv::COLOR_BGR2RGB);
        QImage qimg(frame.data, frame.cols, frame.rows, static_cast<int>(frame.step), QImage::Format_RGB888);
        QPixmap pix = QPixmap::fromImage(qimg.copy());
        QPixmap scaledPix = pix.scaled(targetSize, Qt::KeepAspectRatio, Qt::SmoothTransformation);
        m_lblFrame->setPixmap(scaledPix);
        QMutexLocker locker(&m_poolMutex);
        m_ramPool[frameIdx] = scaledPix;
    }
}

void VideoPreviewPanel::seek(double timeSec) {
    displayFrameAt(timeSec, false);
}

void VideoPreviewPanel::dragEnterEvent(QDragEnterEvent* event) {
    if (event->mimeData()->hasUrls()) {
        for (const QUrl& url : event->mimeData()->urls()) {
            QString ext = QFileInfo(url.toLocalFile()).suffix().toLower();
            if (ext == "mp4" || ext == "mkv" || ext == "avi" || ext == "mov") {
                event->acceptProposedAction();
                return;
            }
        }
    }
}

void VideoPreviewPanel::dropEvent(QDropEvent* event) {
    for (const QUrl& url : event->mimeData()->urls()) {
        QString fpath = url.toLocalFile();
        QString ext = QFileInfo(fpath).suffix().toLower();
        if (ext == "mp4" || ext == "mkv" || ext == "avi" || ext == "mov") {
            loadVideo(fpath);
            event->acceptProposedAction();
            break;
        }
    }
}

} // namespace Trisuka::UI
