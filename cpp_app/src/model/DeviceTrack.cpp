#include "DeviceTrack.hpp"
#include <QUuid>
#include <algorithm>

namespace Trisuka::Model {

DeviceTrack::DeviceTrack(const QString& name_, const QString& deviceType_, int ledCount_)
    : name(name_), deviceType(deviceType_), ledCount(ledCount_) {}

TimelineClip* DeviceTrack::getClipAtTime(double sec) {
    for (auto& clip : clips) {
        if (sec >= clip.startTime && sec < clip.endTime()) {
            return &clip;
        }
    }
    return nullptr;
}

const TimelineClip* DeviceTrack::getClipAtTime(double sec) const {
    for (const auto& clip : clips) {
        if (sec >= clip.startTime && sec < clip.endTime()) {
            return &clip;
        }
    }
    return nullptr;
}

TimelineClip* DeviceTrack::getClipById(const QString& id) {
    for (auto& clip : clips) {
        if (clip.id == id) {
            return &clip;
        }
    }
    return nullptr;
}

bool DeviceTrack::removeClipById(const QString& id) {
    auto it = std::remove_if(clips.begin(), clips.end(), [&id](const TimelineClip& c) {
        return c.id == id;
    });
    if (it != clips.end()) {
        clips.erase(it, clips.end());
        return true;
    }
    return false;
}

void DeviceTrack::addClip(const TimelineClip& clip, bool autoTrim) {
    clips.push_back(clip);
    if (autoTrim) {
        resolveClipOverlaps(clip.id);
    } else {
        std::sort(clips.begin(), clips.end(), [](const TimelineClip& a, const TimelineClip& b) {
            return a.startTime < b.startTime;
        });
    }
}

void DeviceTrack::resolveClipOverlaps(const QString& activeClipId) {
    TimelineClip* activeClip = getClipById(activeClipId);
    if (!activeClip) return;

    if (activeClip->type == AssetType::Text && activeClip->textBgMode == "transparent") {
        std::sort(clips.begin(), clips.end(), [](const TimelineClip& a, const TimelineClip& b) {
            return a.startTime < b.startTime;
        });
        return;
    }

    double cStart = activeClip->startTime;
    double cEnd = activeClip->endTime();

    std::vector<QString> toRemove;
    std::vector<TimelineClip> toAdd;

    for (auto& oldClip : clips) {
        if (oldClip.id == activeClip->id) continue;

        double oStart = oldClip.startTime;
        double oEnd = oldClip.endTime();

        // Check overlap
        if (cStart < oEnd && cEnd > oStart) {
            // Case 1: activeClip covers oldClip completely
            if (cStart <= oStart && cEnd >= oEnd) {
                toRemove.push_back(oldClip.id);
            }
            // Case 2: activeClip splits oldClip in the middle
            else if (cStart > oStart && cEnd < oEnd) {
                double leftDur = cStart - oStart;
                double rightDur = oEnd - cEnd;

                if (leftDur >= 0.1) {
                    oldClip.duration = leftDur;
                } else {
                    toRemove.push_back(oldClip.id);
                }

                if (rightDur >= 0.1) {
                    TimelineClip rightClip = oldClip;
                    rightClip.id = QUuid::createUuid().toString(QUuid::WithoutBraces).left(8);
                    rightClip.startTime = cEnd;
                    rightClip.duration = rightDur;
                    rightClip.offsetTime = oldClip.offsetTime + (cEnd - oStart);
                    toAdd.push_back(rightClip);
                }
            }
            // Case 3: activeClip overlaps oldClip's right end
            else if (cStart > oStart && cEnd >= oEnd) {
                double newDur = cStart - oStart;
                if (newDur >= 0.1) {
                    oldClip.duration = newDur;
                } else {
                    toRemove.push_back(oldClip.id);
                }
            }
            // Case 4: activeClip overlaps oldClip's left end
            else if (cStart <= oStart && cEnd < oEnd) {
                double newDur = oEnd - cEnd;
                double shift = cEnd - oStart;
                if (newDur >= 0.1) {
                    oldClip.startTime = cEnd;
                    oldClip.duration = newDur;
                    oldClip.offsetTime = oldClip.offsetTime + shift;
                } else {
                    toRemove.push_back(oldClip.id);
                }
            }
        }
    }

    for (const auto& remId : toRemove) {
        removeClipById(remId);
    }
    for (const auto& c : toAdd) {
        clips.push_back(c);
    }

    std::sort(clips.begin(), clips.end(), [](const TimelineClip& a, const TimelineClip& b) {
        return a.startTime < b.startTime;
    });
}

bool DeviceTrack::sliceClipAt(const QString& clipId, double playheadSec) {
    TimelineClip* clip = getClipById(clipId);
    if (!clip) return false;

    if (playheadSec <= clip->startTime + 0.05 || playheadSec >= clip->endTime() - 0.05) {
        return false;
    }

    double leftDur = playheadSec - clip->startTime;
    double rightDur = clip->endTime() - playheadSec;

    TimelineClip rightClip = *clip;
    rightClip.id = QUuid::createUuid().toString(QUuid::WithoutBraces).left(8);
    rightClip.startTime = playheadSec;
    rightClip.duration = rightDur;
    rightClip.offsetTime = clip->offsetTime + leftDur;

    clip->duration = leftDur;
    clips.push_back(rightClip);

    std::sort(clips.begin(), clips.end(), [](const TimelineClip& a, const TimelineClip& b) {
        return a.startTime < b.startTime;
    });
    return true;
}

bool DeviceTrack::cropLeftAt(const QString& clipId, double playheadSec) {
    TimelineClip* clip = getClipById(clipId);
    if (!clip) return false;

    if (playheadSec <= clip->startTime || playheadSec >= clip->endTime() - 0.05) {
        return false;
    }

    double shift = playheadSec - clip->startTime;
    clip->startTime = playheadSec;
    clip->duration -= shift;
    clip->offsetTime += shift;
    return true;
}

bool DeviceTrack::cropRightAt(const QString& clipId, double playheadSec) {
    TimelineClip* clip = getClipById(clipId);
    if (!clip) return false;

    if (playheadSec <= clip->startTime + 0.05 || playheadSec >= clip->endTime()) {
        return false;
    }

    clip->duration = playheadSec - clip->startTime;
    return true;
}

} // namespace Trisuka::Model
