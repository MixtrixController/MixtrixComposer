#pragma once

#include <string>
#include <vector>
#include <opencv2/opencv.hpp>
#include <QImage>
#include <QString>

namespace Trisuka::Core {

class DefaultAssetsGenerator {
public:
    static const std::vector<std::string>& getPatternNames();
    static int getPatternCount();
    static std::string getPatternName(int index);
    static int findPatternIndex(const std::string& name);

    /**
     * @brief Generates an exact 1:1 mathematical pattern frame
     * @param index Pattern index (0..109)
     * @param width Frame width (typically 200)
     * @param height Frame height (typically 200)
     * @param t Continuous time in seconds
     * @return cv::Mat (CV_8UC3, RGB format)
     */
    static cv::Mat generatePatternFrame(int index, int width, int height, double t);

    /**
     * @brief Generates static thumbnail QImage for UI cards
     */
    static QImage generateThumbnail(int index, int width = 120, int height = 90);
    static QImage generateThumbnail(const QString& name, int width = 120, int height = 90);

    /**
     * @brief Generates TRZK binary animation with 16-byte packed header and companion thumbnail
     */
    static std::vector<uint8_t> createAnimationBinary(const QString& name, int index, int numFrames = 35, int width = 120, int height = 58, int fps = 25);

    /**
     * @brief Generates animated sequence / file and companion thumbnail for built-in animation library
     */
    static bool createAnimationGif(const QString& name, int index, int numFrames = 35, int width = 120, int height = 58, int fps = 25);

    /**
     * @brief Cleans any existing duplicate assets and ensures all default assets exist in disk cache
     */
    static void ensureDefaultAssets(bool forceRegenerate = false);
};

} // namespace Trisuka::Core
