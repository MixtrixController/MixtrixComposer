#pragma once

#include <QImage>
#include <QColor>
#include <opencv2/opencv.hpp>
#include <string>

namespace Trisuka::Core {

class ProceduralGenerator {
public:
    static cv::Mat generateSolid(int width = 400, int height = 200, cv::Scalar color = cv::Scalar(0, 229, 255));
    static cv::Mat generateGradient(int width = 400, int height = 200, 
                                   cv::Scalar color1 = cv::Scalar(0, 229, 255), 
                                   cv::Scalar color2 = cv::Scalar(213, 0, 249), 
                                   bool vertical = false);
    static cv::Mat generateRainbow(int width = 400, int height = 200, double phase = 0.0);
    static cv::Mat generateFlash(int width = 400, int height = 200, 
                                cv::Scalar color1 = cv::Scalar(0, 229, 255), 
                                cv::Scalar color2 = cv::Scalar(0, 0, 0), 
                                double speed = 1.0, double t = 0.0);
    static cv::Mat generateDots(int width = 400, int height = 200, 
                               cv::Scalar color = cv::Scalar(0, 229, 255), 
                               double speed = 1.0, double t = 0.0);
    static cv::Mat generatePulse(int width = 400, int height = 200, 
                                cv::Scalar color = cv::Scalar(0, 229, 255), 
                                double speed = 1.0, double t = 0.0);
    static cv::Mat generateExpandingRings(int width = 400, int height = 200, 
                                         cv::Scalar color1 = cv::Scalar(0, 229, 255), 
                                         cv::Scalar color2 = cv::Scalar(213, 0, 249), 
                                         double speed = 1.0, double t = 0.0);
    static cv::Mat generatePlasmaWave(int width = 400, int height = 200, 
                                     cv::Scalar color1 = cv::Scalar(0, 229, 255), 
                                     cv::Scalar color2 = cv::Scalar(213, 0, 249), 
                                     double speed = 1.0, double t = 0.0);
    static cv::Mat generateJellyfish(int width = 400, int height = 200, double speed = 1.0, double t = 0.0);
    static cv::Mat generateButterfly(int width = 400, int height = 200, double speed = 1.0, double t = 0.0);
    static cv::Mat generateShockwave(int width = 400, int height = 200, double speed = 1.0, double t = 0.0);
    static cv::Mat generateExplode(int width = 400, int height = 200, double speed = 1.0, double t = 0.0);
    static cv::Mat generateFade(const std::string& fadeType, 
                               cv::Scalar color1 = cv::Scalar(0, 229, 255), 
                               cv::Scalar color2 = cv::Scalar(213, 0, 249), 
                               double progress = 0.5, 
                               int width = 400, int height = 200);

    // Dynamic Duo-tone frame recoloring
    static cv::Mat recolorDuoTone(const cv::Mat& srcRgb, cv::Scalar color1, cv::Scalar color2);

    // Preset thumbnails for Asset Library
    static QImage generateThumbnail(const QString& presetName, int w = 120, int h = 80);

    // Helpers
    static QImage matToQImage(const cv::Mat& matRgb);
    static cv::Mat qImageToMat(const QImage& qimg);
};

} // namespace Trisuka::Core
