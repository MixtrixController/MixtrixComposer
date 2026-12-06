#include "TimelineClip.hpp"
#include "core/ProceduralGenerator.hpp"
#include "core/DefaultAssetsGenerator.hpp"
#include "core/MediaLoader.hpp"
#include <QUuid>
#include <QPainter>
#include <QTransform>
#include <QFileInfo>
#include <cmath>
#include <algorithm>

namespace Trisuka::Model {

TimelineClip::TimelineClip() {
    id = QUuid::createUuid().toString(QUuid::WithoutBraces).left(8);
}

TimelineClip::TimelineClip(const QString& title_, AssetType type_, double startTime_, double duration_)
    : title(title_), type(type_), startTime(startTime_), duration(duration_) {
    id = QUuid::createUuid().toString(QUuid::WithoutBraces).left(8);

    if (type == AssetType::Video) {
        color = QColor(213, 0, 249); // Cyber Magenta
    } else if (type == AssetType::Color) {
        color = QColor(0, 230, 118); // Emerald Green
    } else if (type == AssetType::Animation) {
        color = QColor(255, 170, 0); // Neon Amber
    } else if (type == AssetType::Text) {
        color = QColor(0, 229, 255); // Cyan Neon
    } else {
        color = QColor(0, 180, 255); // Cyan Blue
    }

    baseImage = createProceduralThumbnail(title_, 52, 33);
}

QImage TimelineClip::createProceduralThumbnail(const QString& name, int w, int h) {
    QImage thumb = Core::DefaultAssetsGenerator::generateThumbnail(name, w, h);
    if (!thumb.isNull()) {
        return thumb;
    }
    return generateProceduralFrame(name, 0.25, 1.0, w, h);
}

QImage TimelineClip::generateProceduralFrame(const QString& name, double localTimeSec, double spd, int w, int h) {
    // 0. Check 110 exact mathematical patterns from DefaultAssetsGenerator
    int pIdx = Core::DefaultAssetsGenerator::findPatternIndex(name.toStdString());
    if (pIdx < 0) {
        QString clean = name.toLower().remove('-').remove('_').remove(' ').remove(".gif").remove(".bin").remove(".png");
        const auto& pNames = Core::DefaultAssetsGenerator::getPatternNames();
        for (size_t i = 0; i < pNames.size(); ++i) {
            QString cand = QString::fromStdString(pNames[i]).toLower().remove('-').remove('_').remove(' ');
            if (cand == clean || cand.contains(clean) || clean.contains(cand)) {
                pIdx = static_cast<int>(i);
                break;
            }
        }
    }

    if (pIdx >= 0) {
        cv::Mat m = Core::DefaultAssetsGenerator::generatePatternFrame(pIdx, w, h, localTimeSec * spd);
        return Core::ProceduralGenerator::matToQImage(m);
    }

    QString lower = name.toLower();

    // 1. Procedural generator engine calls
    if (lower.contains("plasma")) {
        cv::Mat m = Core::ProceduralGenerator::generatePlasmaWave(w, h, cv::Scalar(0, 229, 255), cv::Scalar(213, 0, 249), spd, localTimeSec);
        return Core::ProceduralGenerator::matToQImage(m);
    }
    if (lower.contains("rainbow")) {
        cv::Mat m = Core::ProceduralGenerator::generateRainbow(w, h, localTimeSec * spd * 0.4);
        return Core::ProceduralGenerator::matToQImage(m);
    }
    if (lower.contains("jellyfish") || lower.contains("ubur")) {
        cv::Mat m = Core::ProceduralGenerator::generateJellyfish(w, h, spd, localTimeSec);
        return Core::ProceduralGenerator::matToQImage(m);
    }
    if (lower.contains("butterfly") || lower.contains("kupu")) {
        cv::Mat m = Core::ProceduralGenerator::generateButterfly(w, h, spd, localTimeSec);
        return Core::ProceduralGenerator::matToQImage(m);
    }
    if (lower.contains("shockwave")) {
        cv::Mat m = Core::ProceduralGenerator::generateShockwave(w, h, spd, localTimeSec);
        return Core::ProceduralGenerator::matToQImage(m);
    }
    if (lower.contains("explode") || lower.contains("burst")) {
        cv::Mat m = Core::ProceduralGenerator::generateExplode(w, h, spd, localTimeSec);
        return Core::ProceduralGenerator::matToQImage(m);
    }
    if (lower.contains("ring")) {
        cv::Mat m = Core::ProceduralGenerator::generateExpandingRings(w, h, cv::Scalar(0, 229, 255), cv::Scalar(213, 0, 249), spd, localTimeSec);
        return Core::ProceduralGenerator::matToQImage(m);
    }
    if (lower.contains("pulse")) {
        cv::Mat m = Core::ProceduralGenerator::generatePulse(w, h, cv::Scalar(0, 229, 255), spd, localTimeSec);
        return Core::ProceduralGenerator::matToQImage(m);
    }
    if (lower.contains("dot")) {
        cv::Mat m = Core::ProceduralGenerator::generateDots(w, h, cv::Scalar(0, 229, 255), spd, localTimeSec);
        return Core::ProceduralGenerator::matToQImage(m);
    }
    if (lower.contains("flash")) {
        cv::Mat m = Core::ProceduralGenerator::generateFlash(w, h, cv::Scalar(0, 229, 255), cv::Scalar(0, 0, 0), spd, localTimeSec);
        return Core::ProceduralGenerator::matToQImage(m);
    }
    if (lower.contains("gradient")) {
        cv::Mat m = Core::ProceduralGenerator::generateGradient(w, h, cv::Scalar(0, 229, 255), cv::Scalar(213, 0, 249), false);
        return Core::ProceduralGenerator::matToQImage(m);
    }
    if (lower.contains("solid")) {
        cv::Mat m = Core::ProceduralGenerator::generateSolid(w, h, cv::Scalar(213, 0, 249));
        return Core::ProceduralGenerator::matToQImage(m);
    }

    // Default holographic mathematical pattern
    uint32_t seed = 0;
    for (QChar c : name) {
        seed = seed * 31 + c.unicode();
    }
    float freqX = 1.0f + (seed % 5);
    float freqY = 1.0f + ((seed / 7) % 5);
    float phase = (seed % 100) / 10.0f + static_cast<float>(localTimeSec * spd * 2.0);

    QImage img(w, h, QImage::Format_RGB32);
    for (int y = 0; y < h; ++y) {
        float ny = static_cast<float>(y) / h;
        for (int x = 0; x < w; ++x) {
            float nx = static_cast<float>(x) / w;
            float val1 = 0.5f + 0.5f * std::sin(nx * 3.14159f * freqX + phase);
            float val2 = 0.5f + 0.5f * std::sin(ny * 3.14159f * freqY + phase * 0.5f);
            float val3 = 0.5f + 0.5f * std::sin((nx + ny) * 3.14159f * 3.0f + phase);

            int r = std::clamp(static_cast<int>(val1 * 255.0f), 0, 255);
            int g = std::clamp(static_cast<int>(val2 * 255.0f), 0, 255);
            int b = std::clamp(static_cast<int>(val3 * 255.0f), 0, 255);
            img.setPixelColor(x, y, QColor(r, g, b));
        }
    }
    return img;
}

QImage TimelineClip::getProcessedFrame(double localTimeSec, int targetW, int targetH) const {
    double effTime = (localTimeSec * speed) + offsetTime;
    QImage frame;

    // 1. Fetch base frame from source
    if (type == AssetType::Text || (!textContent.isEmpty() && title.contains("Text", Qt::CaseInsensitive))) {
        // Render text canvas
        frame = QImage(targetW, targetH, QImage::Format_RGB32);
        if (textBgMode == "solid_color") {
            frame.fill(textBgColor);
        } else if (textBgMode == "rainbow") {
            cv::Mat r = Core::ProceduralGenerator::generateRainbow(targetW, targetH, effTime * 0.3);
            frame = Core::ProceduralGenerator::matToQImage(r);
        } else if (textBgMode == "gradient") {
            cv::Mat g = Core::ProceduralGenerator::generateGradient(targetW, targetH, 
                cv::Scalar(color1.red(), color1.green(), color1.blue()),
                cv::Scalar(color2.red(), color2.green(), color2.blue()));
            frame = Core::ProceduralGenerator::matToQImage(g);
        } else {
            frame.fill(QColor(5, 8, 14)); // Transparent/dark base
        }

        QPainter p(&frame);
        p.setRenderHint(QPainter::Antialiasing);

        int fSize = std::max(10, textSize / 2);
        p.setFont(QFont("Arial", fSize, QFont::Bold));
        QFontMetrics fm = p.fontMetrics();
        int textW = fm.horizontalAdvance(textContent);
        int textH = fm.height();

        int posX = 0;
        int posY = (targetH + textH) / 2 - fm.descent();

        if (textAnimMode == "scroll_left_right") {
            double travel = targetW + textW + 20.0;
            posX = static_cast<int>(-textW + std::fmod(effTime * 45.0, travel));
        } else if (textAnimMode == "scroll_right_left") {
            double travel = targetW + textW + 20.0;
            posX = static_cast<int>(targetW - std::fmod(effTime * 45.0, travel));
        } else if (textAnimMode == "scroll_top_bottom") {
            double travel = targetH + textH + 20.0;
            posX = (targetW - textW) / 2;
            posY = static_cast<int>(-textH + std::fmod(effTime * 30.0, travel));
        } else if (textAnimMode == "scroll_bottom_top") {
            double travel = targetH + textH + 20.0;
            posX = (targetW - textW) / 2;
            posY = static_cast<int>(targetH + textH - std::fmod(effTime * 30.0, travel));
        } else if (textAnimMode == "umbrella_ring") {
            double travel = targetW + textW + 20.0;
            posX = static_cast<int>(-textW + std::fmod(effTime * 45.0, travel));
            double yRatio = std::clamp(textRingRow, 0, 32) / 32.0;
            posY = static_cast<int>(yRatio * (targetH - 1));
        } else {
            posX = (targetW - textW) / 2;
        }

        // Crisp dark outline
        p.setPen(QColor(0, 0, 0));
        for (int dx = -2; dx <= 2; ++dx) {
            for (int dy = -2; dy <= 2; ++dy) {
                if (dx != 0 || dy != 0) {
                    p.drawText(posX + dx, posY + dy, textContent);
                }
            }
        }
        // Foreground neon text
        p.setPen(textColor);
        p.drawText(posX, posY, textContent);
        p.end();

    } else if ((type == AssetType::Video || type == AssetType::Animation) && !cachedVideoFrames.empty()) {
        int frameIndex = static_cast<int>(effTime * videoFps) % static_cast<int>(cachedVideoFrames.size());
        if (frameIndex < 0) frameIndex += cachedVideoFrames.size();
        frame = cachedVideoFrames[frameIndex];
    } else if (!assetPath.isEmpty() && (type == AssetType::Video || type == AssetType::Animation) && QFileInfo::exists(assetPath)) {
        auto frames = Core::MediaLoader::loadVideoFrames(assetPath, 300, targetW, targetH);
        if (!frames.empty()) {
            const_cast<TimelineClip*>(this)->cachedVideoFrames = frames;
            int frameIndex = static_cast<int>(effTime * videoFps) % static_cast<int>(frames.size());
            if (frameIndex < 0) frameIndex += frames.size();
            frame = frames[frameIndex];
        } else {
            frame = generateProceduralFrame(title, effTime, speed, targetW, targetH);
        }
    } else if (type == AssetType::Color || type == AssetType::Procedural) {
        frame = generateProceduralFrame(title, effTime, speed, targetW, targetH);
    } else if (!baseImage.isNull()) {
        frame = baseImage;
    } else if (!assetPath.isEmpty() && QFileInfo::exists(assetPath)) {
        QImage loaded = Core::MediaLoader::loadImage(assetPath, targetW, targetH);
        if (!loaded.isNull()) {
            const_cast<TimelineClip*>(this)->baseImage = loaded;
            frame = loaded;
        } else {
            frame = generateProceduralFrame(title, effTime, speed, targetW, targetH);
        }
    } else {
        frame = generateProceduralFrame(title, effTime, speed, targetW, targetH);
    }

    if (frame.format() != QImage::Format_RGB32 && frame.format() != QImage::Format_ARGB32) {
        frame = frame.convertToFormat(QImage::Format_RGB32);
    }

    // 2. Duo-Tone Dynamic Recoloring
    if (recolorEnabled) {
        cv::Mat mat = Core::ProceduralGenerator::qImageToMat(frame);
        cv::Scalar c1(color1.red(), color1.green(), color1.blue());
        cv::Scalar c2(color2.red(), color2.green(), color2.blue());
        cv::Mat recolored = Core::ProceduralGenerator::recolorDuoTone(mat, c1, c2);
        frame = Core::ProceduralGenerator::matToQImage(recolored);
    }

    // 3. Transformations: Flip Horizontal & Flip Vertical
    if (flipH || flipV) {
        frame = frame.mirrored(flipH, flipV);
    }

    // 4. Transformations: Rotation (0, 90, 180, 270 degrees)
    if (rotation != 0) {
        QTransform transform;
        transform.rotate(rotation);
        frame = frame.transformed(transform, Qt::SmoothTransformation);
    }

    // 5. Sizing: Repeats (Horizontal tiling) and Repeat V (Vertical tiling)
    int intRepX = std::max(1, static_cast<int>(std::ceil(repeats)));
    int intRepY = std::max(1, repeatV);
    if (intRepX > 1 || intRepY > 1) {
        int origW = frame.width();
        int origH = frame.height();
        QImage tiled(origW * intRepX, origH * intRepY, frame.format());
        QPainter tp(&tiled);
        for (int ry = 0; ry < intRepY; ++ry) {
            for (int rx = 0; rx < intRepX; ++rx) {
                tp.drawImage(rx * origW, ry * origH, frame);
            }
        }
        frame = tiled;
    }

    // 6. POV Stretch (for Leviwand & POV props)
    if (std::abs(povStretch - 1.0) > 0.02) {
        int pw = std::max(4, static_cast<int>(frame.width() * povStretch));
        frame = frame.scaled(pw, frame.height(), Qt::IgnoreAspectRatio, Qt::SmoothTransformation);
    }

    // 7. Spacing (adds gap horizontally)
    if (spacing > 0) {
        QImage spaced(frame.width() + spacing, frame.height(), frame.format());
        spaced.fill(Qt::black);
        QPainter sp(&spaced);
        sp.drawImage(0, 0, frame);
        frame = spaced;
    }

    // 8. Scale X, Scale Y, Offset X, Offset Y
    if (std::abs(scaleX - 1.0) > 0.01 || std::abs(scaleY - 1.0) > 0.01 || offsetX != 0 || offsetY != 0) {
        int sw = std::max(4, static_cast<int>(frame.width() * scaleX));
        int sh = std::max(4, static_cast<int>(frame.height() * scaleY));
        QImage scaled = frame.scaled(sw, sh, Qt::IgnoreAspectRatio, Qt::SmoothTransformation);

        QImage canvas(targetW, targetH, QImage::Format_RGB32);
        canvas.fill(Qt::black);
        QPainter cp(&canvas);
        int destX = (targetW - sw) / 2 + offsetX;
        int destY = (targetH - sh) / 2 + offsetY;
        cp.drawImage(destX, destY, scaled);
        frame = canvas;
    }

    // 9. Final Scale to target matrix dimensions
    if (frame.width() != targetW || frame.height() != targetH) {
        frame = frame.scaled(targetW, targetH, Qt::IgnoreAspectRatio, Qt::SmoothTransformation);
    }

    // 10. Adjustments: Brightness (0.0 to 2.0) and Gamma (0.5 to 3.0)
    bool needAdjust = (std::abs(brightness - 1.0) > 0.01) || (std::abs(gamma - 2.2) > 0.05);
    if (needAdjust) {
        uint8_t lut[256];
        double invGamma = 1.0 / std::max(0.1, gamma);
        for (int i = 0; i < 256; ++i) {
            double normalized = i / 255.0;
            double adjusted = std::pow(normalized, invGamma) * brightness;
            adjusted = std::clamp(adjusted, 0.0, 1.0);
            lut[i] = static_cast<uint8_t>(adjusted * 255.0);
        }

        for (int y = 0; y < frame.height(); ++y) {
            QRgb* line = reinterpret_cast<QRgb*>(frame.scanLine(y));
            for (int x = 0; x < frame.width(); ++x) {
                QRgb p = line[x];
                int r = lut[qRed(p)];
                int g = lut[qGreen(p)];
                int b = lut[qBlue(p)];
                line[x] = qRgb(r, g, b);
            }
        }
    }

    return frame;
}

} // namespace Trisuka::Model
