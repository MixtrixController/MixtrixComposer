#pragma once

#include <QString>
#include <vector>
#include "TimelineClip.hpp"

namespace Trisuka::Model {

class DeviceTrack {
public:
    DeviceTrack() = default;
    DeviceTrack(const QString& name, const QString& deviceType, int ledCount = 1352);

    QString name = "Payung 1";
    QString deviceType = "UMBRELLA";
    int ledCount = 1352;
    bool muted = false;
    bool solo = false;
    std::vector<TimelineClip> clips;

    // Clip querying
    TimelineClip* getClipAtTime(double sec);
    const TimelineClip* getClipAtTime(double sec) const;

    TimelineClip* getClipById(const QString& id);
    bool removeClipById(const QString& id);

    // Anti-overlap Auto-trim
    void addClip(const TimelineClip& clip, bool autoTrim = true);
    void resolveClipOverlaps(const QString& activeClipId);

    // Editing operations
    bool sliceClipAt(const QString& clipId, double playheadSec);
    bool cropLeftAt(const QString& clipId, double playheadSec);
    bool cropRightAt(const QString& clipId, double playheadSec);
};

} // namespace Trisuka::Model
