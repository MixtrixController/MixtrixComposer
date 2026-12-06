#pragma once

#include <QString>
#include <vector>
#include "../model/DeviceTrack.hpp"

namespace Trisuka::Core {

struct MarkerModel {
    QString id;
    double timeSec = 0.0;
    QString label = "Cue";
    QString color = "#00a8ff";
};

struct ProjectData {
    QString name = "Untitled Project";
    int fps = 25;
    double duration = 30.0;
    double startRange = 0.0;
    double endRange = 30.0;
    QString audioPath;
    double audioOffset = 0.0;
    std::vector<MarkerModel> markers;
    std::vector<Trisuka::Model::DeviceTrack> tracks;
};

class ProjectSerializer {
public:
    static bool saveToFile(const QString& filePath, const ProjectData& data);
    static bool loadFromFile(const QString& filePath, ProjectData& data);
};

} // namespace Trisuka::Core
