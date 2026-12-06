#include "ProjectSerializer.hpp"
#include <QFile>
#include <QJsonDocument>
#include <QJsonObject>
#include <QJsonArray>
#include <QFileInfo>
#include "MediaLoader.hpp"

namespace Trisuka::Core {

static QString assetTypeToString(Trisuka::Model::AssetType type) {
    switch (type) {
        case Trisuka::Model::AssetType::Image: return "image";
        case Trisuka::Model::AssetType::Video: return "video";
        case Trisuka::Model::AssetType::Color: return "color";
        case Trisuka::Model::AssetType::Animation: return "animation";
        case Trisuka::Model::AssetType::Procedural: return "procedural";
        case Trisuka::Model::AssetType::Text: return "text";
        case Trisuka::Model::AssetType::Transition: return "transition";
    }
    return "image";
}

static Trisuka::Model::AssetType stringToAssetType(const QString& str) {
    QString s = str.toLower();
    if (s == "video") return Trisuka::Model::AssetType::Video;
    if (s == "color") return Trisuka::Model::AssetType::Color;
    if (s == "animation") return Trisuka::Model::AssetType::Animation;
    if (s == "procedural") return Trisuka::Model::AssetType::Procedural;
    if (s == "text" || s == "txt") return Trisuka::Model::AssetType::Text;
    if (s == "transition") return Trisuka::Model::AssetType::Transition;
    return Trisuka::Model::AssetType::Image;
}

bool ProjectSerializer::saveToFile(const QString& filePath, const ProjectData& data) {
    QJsonObject root;
    root["format"] = "TrisukaProject";
    root["version"] = "5.0";
    root["name"] = data.name;
    root["fps"] = data.fps;
    root["duration"] = data.duration;
    root["startRange"] = data.startRange;
    root["endRange"] = data.endRange;
    root["audioPath"] = data.audioPath;
    root["audioOffset"] = data.audioOffset;

    // Markers array
    QJsonArray markersArr;
    for (const auto& marker : data.markers) {
        QJsonObject mObj;
        mObj["id"] = marker.id;
        mObj["time_sec"] = marker.timeSec;
        mObj["label"] = marker.label;
        mObj["color"] = marker.color;
        markersArr.append(mObj);
    }
    root["markers"] = markersArr;

    QJsonArray tracksArr;
    for (const auto& track : data.tracks) {
        QJsonObject trackObj;
        trackObj["name"] = track.name;
        trackObj["deviceType"] = track.deviceType;
        trackObj["ledCount"] = track.ledCount;

        QJsonArray clipsArr;
        for (const auto& clip : track.clips) {
            QJsonObject clipObj;
            clipObj["id"] = clip.id;
            clipObj["title"] = clip.title;
            clipObj["type"] = assetTypeToString(clip.type);
            clipObj["assetPath"] = clip.assetPath;
            clipObj["startTime"] = clip.startTime;
            clipObj["duration"] = clip.duration;
            clipObj["offsetTime"] = clip.offsetTime;

            // Transformations
            clipObj["flipH"] = clip.flipH;
            clipObj["flipV"] = clip.flipV;
            clipObj["rotation"] = clip.rotation;

            // Sizing
            clipObj["repeats"] = clip.repeats;
            clipObj["repeatV"] = clip.repeatV;
            clipObj["scaleX"] = clip.scaleX;
            clipObj["scaleY"] = clip.scaleY;
            clipObj["offsetX"] = clip.offsetX;
            clipObj["offsetY"] = clip.offsetY;
            clipObj["spacing"] = clip.spacing;
            clipObj["povStretch"] = clip.povStretch;

            // Adjustments
            clipObj["brightness"] = clip.brightness;
            clipObj["gamma"] = clip.gamma;
            clipObj["speed"] = clip.speed;

            // Duo-Tone
            clipObj["recolorEnabled"] = clip.recolorEnabled;
            clipObj["color1"] = clip.color1.name();
            clipObj["color2"] = clip.color2.name();

            // Text Settings
            clipObj["textContent"] = clip.textContent;
            clipObj["textSize"] = clip.textSize;
            clipObj["textColor"] = clip.textColor.name();
            clipObj["textAnimMode"] = clip.textAnimMode;
            clipObj["textRingRow"] = clip.textRingRow;
            clipObj["textBgMode"] = clip.textBgMode;
            clipObj["textBgColor"] = clip.textBgColor.name();

            clipsArr.append(clipObj);
        }
        trackObj["clips"] = clipsArr;
        tracksArr.append(trackObj);
    }
    root["tracks"] = tracksArr;

    QJsonDocument doc(root);
    QFile file(filePath);
    if (!file.open(QIODevice::WriteOnly | QIODevice::Truncate)) {
        return false;
    }
    file.write(doc.toJson(QJsonDocument::Indented));
    file.close();
    return true;
}

bool ProjectSerializer::loadFromFile(const QString& filePath, ProjectData& data) {
    QFile file(filePath);
    if (!file.open(QIODevice::ReadOnly)) {
        return false;
    }
    QByteArray bytes = file.readAll();
    file.close();

    QJsonParseError parseErr;
    QJsonDocument doc = QJsonDocument::fromJson(bytes, &parseErr);
    if (parseErr.error != QJsonParseError::NoError || !doc.isObject()) {
        return false;
    }

    QJsonObject root = doc.object();
    data.name = root.value("name").toString("Untitled Project");
    data.fps = root.value("fps").toInt(25);
    data.duration = root.value("duration").toDouble(30.0);
    data.startRange = root.value("startRange").toDouble(0.0);
    data.endRange = root.value("endRange").toDouble(30.0);
    data.audioPath = root.value("audioPath").toString();
    data.audioOffset = root.value("audioOffset").toDouble(0.0);

    // Read markers
    data.markers.clear();
    if (root.contains("markers")) {
        QJsonArray markersArr = root.value("markers").toArray();
        for (const auto& mVal : markersArr) {
            QJsonObject mObj = mVal.toObject();
            MarkerModel marker;
            marker.id = mObj.value("id").toString();
            marker.timeSec = mObj.value("time_sec").toDouble(0.0);
            marker.label = mObj.value("label").toString("Cue");
            marker.color = mObj.value("color").toString("#00a8ff");
            data.markers.push_back(marker);
        }
    }

    data.tracks.clear();
    QJsonArray tracksArr = root.value("tracks").toArray();
    for (const auto& tVal : tracksArr) {
        QJsonObject tObj = tVal.toObject();
        QString name = tObj.value("name").toString("Payung 1");
        QString devType = tObj.value("deviceType").toString("UMBRELLA");
        int ledCount = tObj.value("ledCount").toInt(1352);

        Trisuka::Model::DeviceTrack track(name, devType, ledCount);

        QJsonArray clipsArr = tObj.value("clips").toArray();
        for (const auto& cVal : clipsArr) {
            QJsonObject cObj = cVal.toObject();
            Trisuka::Model::TimelineClip clip;
            clip.id = cObj.value("id").toString();
            clip.title = cObj.value("title").toString("Clip");
            clip.type = stringToAssetType(cObj.value("type").toString("image"));
            clip.assetPath = cObj.value("assetPath").toString();
            clip.startTime = cObj.value("startTime").toDouble(0.0);
            clip.duration = cObj.value("duration").toDouble(5.0);
            clip.offsetTime = cObj.value("offsetTime").toDouble(0.0);

            clip.flipH = cObj.value("flipH").toBool(false);
            clip.flipV = cObj.value("flipV").toBool(false);
            clip.rotation = cObj.value("rotation").toInt(0);

            clip.repeats = cObj.value("repeats").toDouble(1.0);
            clip.repeatV = cObj.value("repeatV").toInt(1);
            clip.scaleX = cObj.value("scaleX").toDouble(1.0);
            clip.scaleY = cObj.value("scaleY").toDouble(1.0);
            clip.offsetX = cObj.value("offsetX").toInt(0);
            clip.offsetY = cObj.value("offsetY").toInt(0);
            clip.spacing = cObj.value("spacing").toInt(0);
            clip.povStretch = cObj.value("povStretch").toDouble(1.0);

            clip.brightness = cObj.value("brightness").toDouble(1.0);
            clip.gamma = cObj.value("gamma").toDouble(2.2);
            clip.speed = cObj.value("speed").toDouble(1.0);

            clip.recolorEnabled = cObj.value("recolorEnabled").toBool(false);
            if (cObj.contains("color1")) clip.color1 = QColor(cObj.value("color1").toString());
            if (cObj.contains("color2")) clip.color2 = QColor(cObj.value("color2").toString());

            clip.textContent = cObj.value("textContent").toString("TRISUKA");
            clip.textSize = cObj.value("textSize").toInt(40);
            if (cObj.contains("textColor")) clip.textColor = QColor(cObj.value("textColor").toString());
            clip.textAnimMode = cObj.value("textAnimMode").toString("scroll_left_right");
            clip.textRingRow = cObj.value("textRingRow").toInt(0);
            clip.textBgMode = cObj.value("textBgMode").toString("transparent");
            if (cObj.contains("textBgColor")) clip.textBgColor = QColor(cObj.value("textBgColor").toString());

            // Load media thumbnail or video frames if assetPath exists
            if (!clip.assetPath.isEmpty() && QFileInfo::exists(clip.assetPath)) {
                if (clip.type == Trisuka::Model::AssetType::Video || clip.type == Trisuka::Model::AssetType::Animation) {
                    clip.cachedVideoFrames = MediaLoader::loadVideoFrames(clip.assetPath, 300, 52, 33);
                } else {
                    clip.baseImage = MediaLoader::loadImage(clip.assetPath);
                }
            }

            track.clips.push_back(clip);
        }

        data.tracks.push_back(track);
    }

    return true;
}

} // namespace Trisuka::Core
