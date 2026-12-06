#pragma once

#include <QString>
#include <QImage>
#include <vector>
#include <memory>

namespace Trisuka::Core {

class MediaLoader {
public:
    static QImage loadImage(const QString& filePath, int targetW = 0, int targetH = 0);
    static std::vector<QImage> loadVideoFrames(const QString& filePath, int maxFrames = 300, int targetW = 52, int targetH = 33);
    static QImage generateThumbnail(const QString& filePath, int targetW = 120, int targetH = 75);
};

} // namespace Trisuka::Core
