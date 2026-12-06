#include "ProceduralGenerator.hpp"
#include <cmath>
#include <numbers>
#include <algorithm>

namespace Trisuka::Core {

cv::Mat ProceduralGenerator::generateSolid(int width, int height, cv::Scalar color) {
    cv::Mat img(height, width, CV_8UC3, color);
    return img;
}

cv::Mat ProceduralGenerator::generateGradient(int width, int height, cv::Scalar color1, cv::Scalar color2, bool vertical) {
    cv::Mat img(height, width, CV_8UC3);
    if (vertical) {
        for (int y = 0; y < height; ++y) {
            double t = static_cast<double>(y) / std::max(1, height - 1);
            cv::Vec3b c;
            for (int ch = 0; ch < 3; ++ch) {
                c[ch] = static_cast<uchar>(std::clamp((1.0 - t) * color1[ch] + t * color2[ch], 0.0, 255.0));
            }
            img.row(y).setTo(c);
        }
    } else {
        for (int x = 0; x < width; ++x) {
            double t = static_cast<double>(x) / std::max(1, width - 1);
            cv::Vec3b c;
            for (int ch = 0; ch < 3; ++ch) {
                c[ch] = static_cast<uchar>(std::clamp((1.0 - t) * color1[ch] + t * color2[ch], 0.0, 255.0));
            }
            img.col(x).setTo(c);
        }
    }
    return img;
}

cv::Mat ProceduralGenerator::generateRainbow(int width, int height, double phase) {
    cv::Mat hsv(height, width, CV_8UC3);
    for (int x = 0; x < width; ++x) {
        double ratio = static_cast<double>(x) / std::max(1, width);
        double hueVal = std::fmod((ratio * 180.0 + phase * 180.0), 180.0);
        if (hueVal < 0) hueVal += 180.0;
        uchar hue = static_cast<uchar>(hueVal);
        hsv.col(x).setTo(cv::Vec3b(hue, 255, 255));
    }
    cv::Mat rgb;
    cv::cvtColor(hsv, rgb, cv::COLOR_HSV2RGB);
    return rgb;
}

cv::Mat ProceduralGenerator::generateFlash(int width, int height, cv::Scalar color1, cv::Scalar color2, double speed, double t) {
    bool isOn = (static_cast<int>(t * speed * 6.0) % 2 == 0);
    return cv::Mat(height, width, CV_8UC3, isOn ? color1 : color2);
}

cv::Mat ProceduralGenerator::generateDots(int width, int height, cv::Scalar color, double speed, double t) {
    int step = static_cast<int>(t * speed * 8.0) % 8;
    bool isOn = (step == 0 || step == 2 || step == 4);
    return cv::Mat(height, width, CV_8UC3, isOn ? color : cv::Scalar(0, 0, 0));
}

cv::Mat ProceduralGenerator::generatePulse(int width, int height, cv::Scalar color, double speed, double t) {
    double intensity = 0.5 * (1.0 + std::sin(t * speed * 3.0 * std::numbers::pi));
    cv::Scalar c(
        std::clamp(color[0] * intensity, 0.0, 255.0),
        std::clamp(color[1] * intensity, 0.0, 255.0),
        std::clamp(color[2] * intensity, 0.0, 255.0)
    );
    return cv::Mat(height, width, CV_8UC3, c);
}

cv::Mat ProceduralGenerator::generateExpandingRings(int width, int height, cv::Scalar color1, cv::Scalar color2, double speed, double t) {
    cv::Mat img = cv::Mat::zeros(height, width, CV_8UC3);
    cv::Point center(width / 2, height / 2);
    double maxR = std::max(width, height);
    int numRings = 6;

    for (int rIdx = 0; rIdx < numRings; ++rIdx) {
        double prog = std::fmod((t * speed * 1.5 + static_cast<double>(rIdx) / numRings), 1.0);
        if (prog < 0) prog += 1.0;
        int r = static_cast<int>(prog * maxR);
        double fade = 1.0 - prog;

        cv::Scalar c1(color1[0] * fade, color1[1] * fade, color1[2] * fade);
        cv::Scalar c2(color2[0] * fade, color2[1] * fade, color2[2] * fade);

        cv::circle(img, center, r, c1, 3, cv::LINE_AA);
        if (r > 4) {
            cv::circle(img, center, r - 4, c2, 2, cv::LINE_AA);
        }
    }
    return img;
}

cv::Mat ProceduralGenerator::generatePlasmaWave(int width, int height, cv::Scalar color1, cv::Scalar color2, double speed, double t) {
    cv::Mat img(height, width, CV_8UC3);
    double phase = t * speed * 3.0;

    for (int y = 0; y < height; ++y) {
        double yy = (static_cast<double>(y) / std::max(1, height)) * 2.0 * std::numbers::pi;
        cv::Vec3b* ptr = img.ptr<cv::Vec3b>(y);
        for (int x = 0; x < width; ++x) {
            double xx = (static_cast<double>(x) / std::max(1, width)) * 4.0 * std::numbers::pi;
            double v1 = std::sin(xx + phase);
            double v2 = std::sin(10.0 * (xx * std::sin(phase * 0.5) + yy * std::cos(phase / 3.0)) + phase);
            double cx = xx + 0.5 * std::sin(phase * 0.2);
            double cy = yy + 0.5 * std::cos(phase / 3.0);
            double v3 = std::sin(std::sqrt(100.0 * (cx * cx + cy * cy) + 1.0) + phase);
            double plasma = (v1 + v2 + v3) / 3.0;
            double norm = std::clamp((plasma + 1.0) * 0.5, 0.0, 1.0);

            for (int ch = 0; ch < 3; ++ch) {
                ptr[x][ch] = static_cast<uchar>(std::clamp((1.0 - norm) * color1[ch] + norm * color2[ch], 0.0, 255.0));
            }
        }
    }
    return img;
}

cv::Mat ProceduralGenerator::generateJellyfish(int width, int height, double speed, double t) {
    cv::Mat img = cv::Mat::zeros(height, width, CV_8UC3);
    int cx = width / 2;
    double pulse = std::sin(t * speed * 3.5);
    int cy = 65 + static_cast<int>(10.0 * pulse);
    int rx = 55 + static_cast<int>(12.0 * pulse);
    int ry = 36 + static_cast<int>(8.0 * std::cos(t * speed * 3.5));

    // Bell dome
    cv::ellipse(img, cv::Point(cx, cy), cv::Size(rx, ry), 0, 180, 360, cv::Scalar(0, 229, 255), 3, cv::LINE_AA);
    cv::ellipse(img, cv::Point(cx, cy), cv::Size(std::max(10, rx - 6), std::max(6, ry - 6)), 0, 180, 360, cv::Scalar(213, 0, 249), 2, cv::LINE_AA);
    cv::ellipse(img, cv::Point(cx, cy), cv::Size(std::max(6, rx - 14), std::max(4, ry - 12)), 0, 180, 360, cv::Scalar(0, 230, 118), 1, cv::LINE_AA);

    // Tentacles
    int tentacleOffsets[] = {-40, -28, -14, 0, 14, 28, 40};
    for (size_t idx = 0; idx < sizeof(tentacleOffsets)/sizeof(tentacleOffsets[0]); ++idx) {
        int xOff = tentacleOffsets[idx];
        std::vector<cv::Point> pts;
        int baseX = cx + xOff;
        for (int segY = cy; segY < std::min(height, cy + 110); segY += 4) {
            double wave = std::sin((segY * 0.08) - (t * speed * 6.0) + (idx * 0.8));
            double amp = 8.0 + 4.0 * std::sin(static_cast<double>(idx));
            int curX = static_cast<int>(baseX + wave * amp);
            pts.push_back(cv::Point(curX, segY));
        }
        if (pts.size() > 1) {
            cv::Scalar tCol = (idx % 2 == 0) ? cv::Scalar(0, 229, 255) : cv::Scalar(213, 0, 249);
            const cv::Point* curvePts[1] = { pts.data() };
            int nPts[] = { static_cast<int>(pts.size()) };
            cv::polylines(img, curvePts, nPts, 1, false, tCol, 2, cv::LINE_AA);
        }
    }
    return img;
}

cv::Mat ProceduralGenerator::generateButterfly(int width, int height, double speed, double t) {
    cv::Mat img = cv::Mat::zeros(height, width, CV_8UC3);
    int cx = width / 2;
    int cy = height / 2;
    double flap = std::max(0.12, std::abs(std::cos(t * speed * 7.0)));

    int wSpan = static_cast<int>(75.0 * flap);
    int hUpper = 55;
    int hLower = 40;

    // Upper Wings
    cv::ellipse(img, cv::Point(cx - static_cast<int>(wSpan * 0.55), cy - 16), cv::Size(static_cast<int>(wSpan * 0.5), hUpper), -25, 0, 360, cv::Scalar(0, 229, 255), 2, cv::LINE_AA);
    cv::ellipse(img, cv::Point(cx - static_cast<int>(wSpan * 0.55), cy - 16), cv::Size(static_cast<int>(wSpan * 0.35), static_cast<int>(hUpper * 0.7)), -25, 0, 360, cv::Scalar(213, 0, 249), -1, cv::LINE_AA);

    cv::ellipse(img, cv::Point(cx + static_cast<int>(wSpan * 0.55), cy - 16), cv::Size(static_cast<int>(wSpan * 0.5), hUpper), 25, 0, 360, cv::Scalar(0, 229, 255), 2, cv::LINE_AA);
    cv::ellipse(img, cv::Point(cx + static_cast<int>(wSpan * 0.55), cy - 16), cv::Size(static_cast<int>(wSpan * 0.35), static_cast<int>(hUpper * 0.7)), 25, 0, 360, cv::Scalar(213, 0, 249), -1, cv::LINE_AA);

    // Lower Wings
    cv::ellipse(img, cv::Point(cx - static_cast<int>(wSpan * 0.45), cy + 28), cv::Size(static_cast<int>(wSpan * 0.4), hLower), 30, 0, 360, cv::Scalar(0, 230, 118), 2, cv::LINE_AA);
    cv::ellipse(img, cv::Point(cx - static_cast<int>(wSpan * 0.45), cy + 28), cv::Size(static_cast<int>(wSpan * 0.25), static_cast<int>(hLower * 0.65)), 30, 0, 360, cv::Scalar(255, 170, 0), -1, cv::LINE_AA);

    cv::ellipse(img, cv::Point(cx + static_cast<int>(wSpan * 0.45), cy + 28), cv::Size(static_cast<int>(wSpan * 0.4), hLower), -30, 0, 360, cv::Scalar(0, 230, 118), 2, cv::LINE_AA);
    cv::ellipse(img, cv::Point(cx + static_cast<int>(wSpan * 0.45), cy + 28), cv::Size(static_cast<int>(wSpan * 0.25), static_cast<int>(hLower * 0.65)), -30, 0, 360, cv::Scalar(255, 170, 0), -1, cv::LINE_AA);

    // Body & Antennae
    cv::ellipse(img, cv::Point(cx, cy + 4), cv::Size(4, 38), 0, 0, 360, cv::Scalar(255, 255, 255), -1, cv::LINE_AA);
    cv::line(img, cv::Point(cx, cy - 34), cv::Point(cx - 18, cy - 54), cv::Scalar(0, 229, 255), 2, cv::LINE_AA);
    cv::line(img, cv::Point(cx, cy - 34), cv::Point(cx + 18, cy - 54), cv::Scalar(0, 229, 255), 2, cv::LINE_AA);
    cv::circle(img, cv::Point(cx - 18, cy - 54), 3, cv::Scalar(255, 255, 255), -1, cv::LINE_AA);
    cv::circle(img, cv::Point(cx + 18, cy - 54), 3, cv::Scalar(255, 255, 255), -1, cv::LINE_AA);
    return img;
}

cv::Mat ProceduralGenerator::generateShockwave(int width, int height, double speed, double t) {
    cv::Mat img = cv::Mat::zeros(height, width, CV_8UC3);
    int cx = width / 2;
    int cy = height / 2;
    double maxDist = std::hypot(cx, cy);
    double phase = std::fmod(t * speed * 1.6, 1.0);
    if (phase < 0) phase += 1.0;

    int r1 = static_cast<int>(phase * maxDist * 0.85);
    double fade1 = 1.0 - phase;
    int thick1 = std::max(2, static_cast<int>(14.0 * fade1));
    cv::circle(img, cv::Point(cx, cy), r1, cv::Scalar(0, 229 * fade1, 255 * fade1), thick1, cv::LINE_AA);
    if (r1 > 6) {
        cv::circle(img, cv::Point(cx, cy), r1 - 4, cv::Scalar(213 * fade1, 0, 249 * fade1), std::max(1, thick1 / 2), cv::LINE_AA);
    }

    double phase2 = std::fmod(phase + 0.5, 1.0);
    int r2 = static_cast<int>(phase2 * maxDist * 0.85);
    double fade2 = 1.0 - phase2;
    int thick2 = std::max(1, static_cast<int>(10.0 * fade2));
    cv::circle(img, cv::Point(cx, cy), r2, cv::Scalar(0, 230 * fade2, 118 * fade2), thick2, cv::LINE_AA);
    return img;
}

cv::Mat ProceduralGenerator::generateExplode(int width, int height, double speed, double t) {
    cv::Mat img = cv::Mat::zeros(height, width, CV_8UC3);
    int cx = width / 2;
    int cy = height / 2;
    double phase = std::fmod(t * speed * 2.0, 1.0);
    if (phase < 0) phase += 1.0;
    double fade = std::max(0.0, 1.0 - phase);

    if (phase < 0.25) {
        int flashR = static_cast<int>((0.25 - phase) * 80.0);
        cv::circle(img, cv::Point(cx, cy), flashR, cv::Scalar(255, 255, 255), -1, cv::LINE_AA);
    }

    int numParticles = 28;
    for (int i = 0; i < numParticles; ++i) {
        double angle = i * (2.0 * std::numbers::pi / numParticles) + std::sin(i * 3.7) * 0.2;
        double vMod = 0.7 + 0.6 * ((i * 13) % 7) / 7.0;
        double dist = phase * 180.0 * vMod;
        int px = static_cast<int>(cx + std::cos(angle) * dist);
        int py = static_cast<int>(cy + std::sin(angle) * dist);

        double tailDist = std::max(0.0, dist - 18.0);
        int tx = static_cast<int>(cx + std::cos(angle) * tailDist);
        int ty = static_cast<int>(cy + std::sin(angle) * tailDist);

        cv::Scalar pCol(
            255 * fade,
            (160 + 95 * std::sin(i)) * fade,
            40 * fade
        );
        if (px >= 0 && px < width && py >= 0 && py < height) {
            cv::line(img, cv::Point(tx, ty), cv::Point(px, py), pCol, 2, cv::LINE_AA);
            cv::circle(img, cv::Point(px, py), std::max(1, static_cast<int>(3.0 * fade)), cv::Scalar(255, 255, 255), -1, cv::LINE_AA);
        }
    }
    return img;
}

cv::Mat ProceduralGenerator::generateFade(const std::string& fadeType, cv::Scalar color1, cv::Scalar color2, double progress, int width, int height) {
    double prog = std::clamp(progress, 0.0, 1.0);
    cv::Mat img(height, width, CV_8UC3);

    if (fadeType == "fade_in") {
        cv::Scalar c(color1[0] * prog, color1[1] * prog, color1[2] * prog);
        img.setTo(c);
    } else if (fadeType == "fade_out") {
        double factor = 1.0 - prog;
        cv::Scalar c(color1[0] * factor, color1[1] * factor, color1[2] * factor);
        img.setTo(c);
    } else if (fadeType == "crossfade") {
        cv::Scalar c(
            (1.0 - prog) * color1[0] + prog * color2[0],
            (1.0 - prog) * color1[1] + prog * color2[1],
            (1.0 - prog) * color1[2] + prog * color2[2]
        );
        img.setTo(c);
    } else {
        img.setTo(color1);
    }
    return img;
}

cv::Mat ProceduralGenerator::recolorDuoTone(const cv::Mat& srcRgb, cv::Scalar color1, cv::Scalar color2) {
    if (srcRgb.empty()) return srcRgb;
    cv::Mat gray;
    cv::cvtColor(srcRgb, gray, cv::COLOR_RGB2GRAY);

    cv::Mat lut(1, 256, CV_8UC3);
    cv::Vec3b* lutPtr = lut.ptr<cv::Vec3b>(0);
    lutPtr[0] = cv::Vec3b(0, 0, 0); // Black remains black

    for (int i = 1; i < 256; ++i) {
        double t = static_cast<double>(i) / 255.0;
        double br = 0.2 + 0.8 * t;
        for (int ch = 0; ch < 3; ++ch) {
            double v = ((1.0 - t) * color1[ch] + t * color2[ch]) * br;
            lutPtr[i][ch] = static_cast<uchar>(std::clamp(v, 0.0, 255.0));
        }
    }

    cv::Mat out(srcRgb.size(), CV_8UC3);
    for (int y = 0; y < gray.rows; ++y) {
        const uchar* g = gray.ptr<uchar>(y);
        cv::Vec3b* o = out.ptr<cv::Vec3b>(y);
        for (int x = 0; x < gray.cols; ++x) {
            o[x] = lutPtr[g[x]];
        }
    }
    return out;
}

QImage ProceduralGenerator::generateThumbnail(const QString& presetName, int w, int h) {
    QString p = presetName.toLower();
    cv::Mat mat;
    if (p.contains("plasma")) {
        mat = generatePlasmaWave(w, h, cv::Scalar(0, 229, 255), cv::Scalar(213, 0, 249), 1.0, 0.5);
    } else if (p.contains("rainbow")) {
        mat = generateRainbow(w, h, 0.2);
    } else if (p.contains("jellyfish") || p.contains("ubur")) {
        mat = generateJellyfish(w, h, 1.0, 0.4);
    } else if (p.contains("butterfly") || p.contains("kupu")) {
        mat = generateButterfly(w, h, 1.0, 0.2);
    } else if (p.contains("shockwave")) {
        mat = generateShockwave(w, h, 1.0, 0.35);
    } else if (p.contains("explode") || p.contains("burst")) {
        mat = generateExplode(w, h, 1.0, 0.25);
    } else if (p.contains("ring")) {
        mat = generateExpandingRings(w, h, cv::Scalar(0, 229, 255), cv::Scalar(213, 0, 249), 1.0, 0.4);
    } else if (p.contains("pulse")) {
        mat = generatePulse(w, h, cv::Scalar(0, 229, 255), 1.0, 0.25);
    } else if (p.contains("dot")) {
        mat = generateDots(w, h, cv::Scalar(0, 229, 255), 1.0, 0.0);
    } else if (p.contains("gradient")) {
        mat = generateGradient(w, h, cv::Scalar(0, 229, 255), cv::Scalar(213, 0, 249), false);
    } else if (p.contains("flash")) {
        mat = generateFlash(w, h, cv::Scalar(0, 229, 255), cv::Scalar(0, 0, 0), 1.0, 0.0);
    } else {
        mat = generateGradient(w, h, cv::Scalar(0, 229, 255), cv::Scalar(213, 0, 249), true);
    }
    return matToQImage(mat);
}

QImage ProceduralGenerator::matToQImage(const cv::Mat& matRgb) {
    if (matRgb.empty()) return QImage();
    return QImage(matRgb.data, matRgb.cols, matRgb.rows, static_cast<int>(matRgb.step), QImage::Format_RGB888).copy();
}

cv::Mat ProceduralGenerator::qImageToMat(const QImage& qimg) {
    QImage conv = qimg.convertToFormat(QImage::Format_RGB888);
    cv::Mat mat(conv.height(), conv.width(), CV_8UC3, const_cast<uchar*>(conv.bits()), conv.bytesPerLine());
    return mat.clone();
}

} // namespace Trisuka::Core
