#include "MediaLoader.hpp"
#include <opencv2/opencv.hpp>
#include <QFileInfo>
#include <QImageReader>
#include <QFile>
#include <algorithm>

namespace Trisuka::Core {

QImage MediaLoader::loadImage(const QString& filePath, int targetW, int targetH) {
    if (filePath.isEmpty() || !QFileInfo::exists(filePath)) {
        return QImage();
    }

    QString lower = filePath.toLower();

    // 1. If animated GIF or image readable by QImageReader
    if (lower.endsWith(".gif")) {
        QImageReader reader(filePath);
        QImage img = reader.read();
        if (!img.isNull()) {
            if (targetW > 0 && targetH > 0) {
                return img.scaled(targetW, targetH, Qt::IgnoreAspectRatio, Qt::SmoothTransformation).convertToFormat(QImage::Format_RGB32);
            }
            return img.convertToFormat(QImage::Format_RGB32);
        }
    }

    // 2. If TRZK .bin animation
    if (lower.endsWith(".bin")) {
        QFile file(filePath);
        if (file.open(QIODevice::ReadOnly)) {
            QByteArray header = file.read(16);
            if (header.size() >= 16 && header.startsWith("TRZK")) {
                const uint16_t* u16 = reinterpret_cast<const uint16_t*>(header.constData() + 4);
                uint16_t w = u16[0];
                uint16_t h = u16[1];
                int frameLen = w * h * 3;
                QByteArray fData = file.read(frameLen);
                if (fData.size() == frameLen) {
                    QImage img(reinterpret_cast<const uchar*>(fData.constData()), w, h, w * 3, QImage::Format_RGB888);
                    QImage copyImg = img.copy();
                    if (targetW > 0 && targetH > 0) {
                        return copyImg.scaled(targetW, targetH, Qt::IgnoreAspectRatio, Qt::SmoothTransformation).convertToFormat(QImage::Format_RGB32);
                    }
                    return copyImg.convertToFormat(QImage::Format_RGB32);
                }
            }
        }
    }

    // 3. Try OpenCV first for standard images
    cv::Mat mat = cv::imread(filePath.toLocal8Bit().constData(), cv::IMREAD_COLOR);
    if (!mat.empty()) {
        cv::Mat rgb;
        cv::cvtColor(mat, rgb, cv::COLOR_BGR2RGB);
        QImage img(rgb.data, rgb.cols, rgb.rows, static_cast<int>(rgb.step), QImage::Format_RGB888);
        QImage result = img.copy();
        if (targetW > 0 && targetH > 0) {
            return result.scaled(targetW, targetH, Qt::IgnoreAspectRatio, Qt::SmoothTransformation).convertToFormat(QImage::Format_RGB32);
        }
        return result.convertToFormat(QImage::Format_RGB32);
    }

    // 4. Fallback to Qt QImage
    QImage qImg(filePath);
    if (!qImg.isNull()) {
        if (targetW > 0 && targetH > 0) {
            return qImg.scaled(targetW, targetH, Qt::IgnoreAspectRatio, Qt::SmoothTransformation).convertToFormat(QImage::Format_RGB32);
        }
        return qImg.convertToFormat(QImage::Format_RGB32);
    }

    return QImage();
}

std::vector<QImage> MediaLoader::loadVideoFrames(const QString& filePath, int maxFrames, int targetW, int targetH) {
    std::vector<QImage> frames;
    if (filePath.isEmpty() || !QFileInfo::exists(filePath)) {
        return frames;
    }

    QString lower = filePath.toLower();

    // 1. Handle Animated GIF (use streaming QImageReader to avoid imageCount() returning 0)
    if (lower.endsWith(".gif")) {
        QImageReader reader(filePath);
        while (reader.canRead() && (maxFrames <= 0 || static_cast<int>(frames.size()) < maxFrames)) {
            QImage img = reader.read();
            if (img.isNull()) break;
            frames.push_back(img.scaled(targetW, targetH, Qt::IgnoreAspectRatio, Qt::SmoothTransformation).convertToFormat(QImage::Format_RGB32));
        }
        if (!frames.empty()) return frames;
    }

    // 2. Handle TRZK .bin Animation
    if (lower.endsWith(".bin")) {
        QFile file(filePath);
        if (file.open(QIODevice::ReadOnly)) {
            QByteArray header = file.read(16);
            if (header.size() >= 16 && header.startsWith("TRZK")) {
                const uint16_t* u16 = reinterpret_cast<const uint16_t*>(header.constData() + 4);
                uint16_t w = u16[0];
                uint16_t h = u16[1];
                uint16_t nFrames = u16[2];
                int frameLen = w * h * 3;
                int count = 0;
                while (!file.atEnd() && count < nFrames && (maxFrames <= 0 || count < maxFrames)) {
                    QByteArray fData = file.read(frameLen);
                    if (fData.size() < frameLen) break;
                    QImage img(reinterpret_cast<const uchar*>(fData.constData()), w, h, w * 3, QImage::Format_RGB888);
                    frames.push_back(img.scaled(targetW, targetH, Qt::IgnoreAspectRatio, Qt::SmoothTransformation).convertToFormat(QImage::Format_RGB32));
                    count++;
                }
            }
        }
        if (!frames.empty()) return frames;
    }

    // 3. Use OpenCV VideoCapture for MP4, AVI, MOV, WEBM, etc.
    cv::VideoCapture cap(filePath.toLocal8Bit().constData());
    if (!cap.isOpened()) {
        return frames;
    }

    frames.reserve(maxFrames > 0 ? maxFrames : 300);
    cv::Mat frameBgr, frameRgb, frameResized;
    int count = 0;

    while (cap.read(frameBgr) && (maxFrames <= 0 || count < maxFrames)) {
        cv::resize(frameBgr, frameResized, cv::Size(targetW, targetH), 0, 0, cv::INTER_AREA);
        cv::cvtColor(frameResized, frameRgb, cv::COLOR_BGR2RGB);

        QImage qImg(frameRgb.data, frameRgb.cols, frameRgb.rows, static_cast<int>(frameRgb.step), QImage::Format_RGB888);
        frames.push_back(qImg.copy());
        count++;
    }

    return frames;
}

QImage MediaLoader::generateThumbnail(const QString& filePath, int targetW, int targetH) {
    if (filePath.isEmpty() || !QFileInfo::exists(filePath)) {
        return QImage();
    }
    QImage img = loadImage(filePath, targetW, targetH);
    if (!img.isNull()) return img;

    auto frames = loadVideoFrames(filePath, 1, targetW, targetH);
    if (!frames.empty()) return frames.front();

    return QImage();
}

} // namespace Trisuka::Core
