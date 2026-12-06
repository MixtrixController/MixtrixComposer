#pragma once

#include <QString>
#include <QColor>
#include <QImage>
#include <vector>

namespace Trisuka::Model {

enum class AssetType {
    Image,
    Video,
    Color,
    Animation,
    Procedural,
    Text,
    Transition
};

class TimelineClip {
public:
    TimelineClip();
    TimelineClip(const QString& title, AssetType type = AssetType::Image, double startTime = 0.0, double duration = 5.0);

    QString id;
    QString title;
    AssetType type = AssetType::Image;
    QString assetPath;
    double startTime = 0.0;
    double duration = 5.0;
    double offsetTime = 0.0;
    QColor color = QColor(0, 180, 255);

    // Inspector Transformations
    bool flipH = false;
    bool flipV = false;
    int rotation = 0; // 0, 90, 180, 270 degrees

    // Sizing & Repeat
    double repeats = 1.0;    // Horizontal tiling (0.01 to 50.0)
    double scaleX = 1.0;     // Zoom X (0.1 to 5.0)
    double scaleY = 1.0;     // Zoom Y (0.1 to 5.0)
    int repeatV = 1;         // Vertical tiling (1 to 20)
    int offsetX = 0;         // Pan X
    int offsetY = 0;         // Pan Y
    int spacing = 0;         // Gap between repeats (0 to 100px)
    double povStretch = 1.0; // POV stretch for Leviwand (0.5 to 3.0)

    // Inspector Adjustments
    double brightness = 1.0; // 0.0 to 2.0 (1.0 = 100%)
    double gamma = 2.2;      // 0.5 to 3.0 (2.2 default)
    double speed = 1.0;      // 0.1 to 10.0 (1.0 default)

    // Duo-tone recoloring
    bool recolorEnabled = false;
    QColor color1 = QColor(0, 229, 255);
    QColor color2 = QColor(213, 0, 249);

    // Text & Custom Settings
    QString textContent = "TRISUKA";
    int textSize = 40;
    QColor textColor = QColor(0, 229, 255);
    QString textAnimMode = "scroll_left_right"; // "scroll_left_right", "scroll_right_left", "scroll_top_bottom", "scroll_bottom_top", "umbrella_ring", "static"
    int textRingRow = 0;                        // 0 to 32
    QString textBgMode = "transparent";         // "transparent", "solid_black", "solid_color", "rainbow", "gradient"
    QColor textBgColor = QColor(0, 0, 0);

    // Media Frame Cache
    QImage baseImage;
    std::vector<QImage> cachedVideoFrames;
    double videoFps = 25.0;

    double endTime() const { return startTime + duration; }

    // Generates/retrieves transformed matrix frame for current local time (0.0..duration)
    QImage getProcessedFrame(double localTimeSec, int targetW = 52, int targetH = 33) const;

    // Helper to generate a default colorful holographic image if none exists
    static QImage createProceduralThumbnail(const QString& title, int w = 52, int h = 33);
    static QImage generateProceduralFrame(const QString& title, double localTimeSec, double speed, int w = 52, int h = 33);
};

} // namespace Trisuka::Model
