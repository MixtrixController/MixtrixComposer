#include "TimelineView.hpp"
#include <QVBoxLayout>
#include <QHBoxLayout>
#include <QPainter>
#include <QPainterPath>
#include <QMouseEvent>
#include <QKeyEvent>
#include <QMenu>
#include <QAction>
#include <QUuid>
#include <QDragEnterEvent>
#include <QDragMoveEvent>
#include <QDragLeaveEvent>
#include <QDropEvent>
#include <QMimeData>
#include <QFileDialog>
#include <QFileInfo>
#include <QCoreApplication>
#include <QJsonObject>
#include <QJsonDocument>
#include <cmath>
#include <algorithm>
#include <unordered_map>
#include "../core/MediaLoader.hpp"
#include "../core/ProceduralGenerator.hpp"
#include <QInputDialog>

namespace Trisuka::UI {

// ============================================================================
// 1. Dual-Tier Ruler with Range Slider & Scrubbing Playhead
// ============================================================================
TimelineRulerWidget::TimelineRulerWidget(QWidget* parent) : QWidget(parent) {
    setFixedHeight(44);
    setMouseTracking(true);
    setStyleSheet("background-color: #0c101a; border-bottom: 1px solid rgba(0, 229, 255, 0.25);");
}

void TimelineRulerWidget::paintEvent(QPaintEvent* event) {
    Q_UNUSED(event);
    QPainter p(this);
    p.setRenderHint(QPainter::Antialiasing, true);

    p.fillRect(rect(), QColor(12, 16, 26));

    // Header divider
    p.fillRect(QRectF(0, 0, m_headerWidth, height()), QColor(18, 24, 34));
    p.setPen(QPen(QColor(31, 40, 58), 1.0));
    p.drawLine(QPointF(m_headerWidth, 0), QPointF(m_headerWidth, height()));

    // 1. Tier 1: Second marks & Labels
    p.setFont(QFont("JetBrains Mono", 8));

    double secStep = 5.0;
    if (m_pxPerSec < 15.0) secStep = 10.0;
    else if (m_pxPerSec > 80.0) secStep = 1.0;

    double maxSec = 120.0;
    for (double sec = 0.0; sec <= maxSec; sec += secStep) {
        double x = m_headerWidth + sec * m_pxPerSec;
        if (x > width()) break;

        // Major tick line
        p.setPen(QPen(QColor(0, 229, 255, 140), 1.0));
        p.drawLine(QPointF(x, 0), QPointF(x, 6));

        int m = static_cast<int>(sec) / 60;
        int s = static_cast<int>(sec) % 60;
        p.setPen(QColor(0, 229, 255));
        double textX = (sec == 0.0) ? (x + 8.0) : (x - 18.0);
        p.drawText(QPointF(textX, 16), QString("'%1:%2").arg(m, 2, 10, QChar('0')).arg(s, 2, 10, QChar('0')));

        // Minor ticks
        p.setPen(QPen(QColor(40, 60, 85), 1.0));
        for (int sub = 1; sub < 5; ++sub) {
            double subX = x + (sub * (secStep / 5.0)) * m_pxPerSec;
            if (subX < width()) {
                p.drawLine(QPointF(subX, 0), QPointF(subX, 3));
            }
        }
    }

    // 2. Tier 2: Range Bar & Handles (Magenta Theme)
    double tier2Y = 24.0;
    double tier2H = 18.0;

    double startX = m_headerWidth + m_startRange * m_pxPerSec;
    double endX = m_headerWidth + m_endRange * m_pxPerSec;

    // Range background line
    p.setPen(QPen(QColor(25, 35, 50), 1.0));
    p.drawLine(QPointF(m_headerWidth, tier2Y + tier2H / 2.0), QPointF(width(), tier2Y + tier2H / 2.0));

    // Active Range Bar (Magenta)
    QRectF rangeBar(startX, tier2Y + 3, std::max(4.0, endX - startX), tier2H - 6);
    p.fillRect(rangeBar, QColor(213, 0, 249, 120));
    p.setPen(QPen(QColor(213, 0, 249), 1.5));
    p.drawRect(rangeBar);

    // Range Start Handle (Diamond / Bracket)
    QPolygonF startHandle;
    startHandle << QPointF(startX, tier2Y + 2) << QPointF(startX + 6, tier2Y + tier2H / 2.0)
                << QPointF(startX, tier2Y + tier2H - 2) << QPointF(startX - 2, tier2Y + tier2H - 2)
                << QPointF(startX - 2, tier2Y + 2);
    p.setBrush(QColor(213, 0, 249));
    p.setPen(Qt::NoPen);
    p.drawPolygon(startHandle);

    // Range End Handle
    QPolygonF endHandle;
    endHandle << QPointF(endX, tier2Y + 2) << QPointF(endX - 6, tier2Y + tier2H / 2.0)
              << QPointF(endX, tier2Y + tier2H - 2) << QPointF(endX + 2, tier2Y + tier2H - 2)
              << QPointF(endX + 2, tier2Y + 2);
    p.drawPolygon(endHandle);

    // 3. Playhead Cursor (Cyan Diamond Head + Vertical Line)
    double playheadX = m_headerWidth + m_playheadSec * m_pxPerSec;
    QPolygonF playheadDiamond;
    playheadDiamond << QPointF(playheadX, 0)
                    << QPointF(playheadX + 6, 7)
                    << QPointF(playheadX + 4, 14)
                    << QPointF(playheadX - 4, 14)
                    << QPointF(playheadX - 6, 7);
    p.setBrush(QColor(0, 229, 255));
    p.setPen(Qt::NoPen);
    p.drawPolygon(playheadDiamond);

    // Playhead line through ruler
    p.setPen(QPen(QColor(0, 229, 255), 2.0));
    p.drawLine(QPointF(playheadX, 14), QPointF(playheadX, height()));

    // 4. Markers (Flags & Labels)
    for (const auto& marker : m_markers) {
        double mx = m_headerWidth + marker.timeSec * m_pxPerSec;
        if (mx >= m_headerWidth && mx <= width()) {
            bool isSel = (marker.id == m_selectedMarkerId);
            QColor mCol(marker.color);
            if (isSel) mCol = QColor(0, 229, 255);
            QPolygonF flag;
            flag << QPointF(mx, 2) << QPointF(mx + 9, 7) << QPointF(mx, 12);
            p.setBrush(mCol);
            p.setPen(isSel ? QPen(QColor(255, 255, 255), 1.5) : Qt::NoPen);
            p.drawPolygon(flag);

            p.setPen(QPen(mCol, 1.0, isSel ? Qt::SolidLine : Qt::DashLine));
            p.drawLine(QPointF(mx, 12), QPointF(mx, height()));

            p.setPen(isSel ? QColor(0, 229, 255) : QColor(240, 240, 240));
            p.setFont(QFont("JetBrains Mono", 7, isSel ? QFont::Bold : QFont::Normal));
            p.drawText(QPointF(mx + 2, 22), marker.label);
        }
    }
}

void TimelineRulerWidget::contextMenuEvent(QContextMenuEvent* event) {
    double x = event->pos().x();
    double clickTime = xToTime(x);

    QMenu menu(this);
    menu.setStyleSheet("QMenu { background-color: #121721; color: #e0e6ed; border: 1px solid rgba(0, 229, 255, 0.4); padding: 4px; }"
                       "QMenu::item:selected { background-color: rgba(0, 229, 255, 0.2); }");

    int hitIdx = -1;
    for (size_t i = 0; i < m_markers.size(); ++i) {
        if (std::abs(timeToX(m_markers[i].timeSec) - x) <= 12.0) {
            hitIdx = static_cast<int>(i);
            break;
        }
    }

    if (hitIdx >= 0) {
        m_selectedMarkerId = m_markers[hitIdx].id;
        QAction* actDel = menu.addAction(QString("Hapus Marker '%1'").arg(m_markers[hitIdx].label));
        connect(actDel, &QAction::triggered, this, [this, hitIdx]() {
            deleteMarker(m_markers[hitIdx].id);
        });
        menu.addSeparator();
    }

    QAction* actAdd = menu.addAction(QString("Tambah Marker di %1s (M)").arg(clickTime, 0, 'f', 2));
    connect(actAdd, &QAction::triggered, this, [this, clickTime]() {
        addMarker(clickTime, QString("Cue %1").arg(m_markers.size() + 1), "#00a8ff");
    });

    if (!m_markers.empty()) {
        menu.addSeparator();
        QAction* actClear = menu.addAction("Hapus Semua Marker");
        connect(actClear, &QAction::triggered, this, &TimelineRulerWidget::clearAllMarkers);
    }

    menu.exec(event->globalPos());
}

void TimelineRulerWidget::addMarker(double sec, const QString& label, const QString& color) {
    Core::MarkerModel marker;
    marker.id = QUuid::createUuid().toString(QUuid::WithoutBraces).left(8);
    marker.timeSec = sec;
    marker.label = label;
    marker.color = color;
    m_markers.push_back(marker);
    m_selectedMarkerId = marker.id;
    emit markerAdded(sec, label, color);
    update();
}

void TimelineRulerWidget::deleteMarker(const QString& id) {
    auto it = std::remove_if(m_markers.begin(), m_markers.end(), [&](const Core::MarkerModel& m) {
        return m.id == id;
    });
    if (it != m_markers.end()) {
        m_markers.erase(it, m_markers.end());
        if (m_selectedMarkerId == id) m_selectedMarkerId.clear();
        emit markerDeleted(id);
        update();
    }
}

void TimelineRulerWidget::deleteSelectedMarker() {
    if (!m_selectedMarkerId.isEmpty()) {
        deleteMarker(m_selectedMarkerId);
    }
}

void TimelineRulerWidget::clearAllMarkers() {
    m_markers.clear();
    m_selectedMarkerId.clear();
    emit allMarkersDeleted();
    update();
}

void TimelineRulerWidget::mousePressEvent(QMouseEvent* event) {
    if (event->button() != Qt::LeftButton) return;

    double x = event->position().x();

    double startX = m_headerWidth + m_startRange * m_pxPerSec;
    double endX = m_headerWidth + m_endRange * m_pxPerSec;

    // 1. Check Range Handles with generous 12px hit margin
    if (std::abs(x - startX) <= 12.0) {
        m_isDraggingStartHandle = true;
        return;
    } else if (std::abs(x - endX) <= 12.0) {
        m_isDraggingEndHandle = true;
        return;
    }

    // 2. Check Marker clicks
    m_selectedMarkerId.clear();
    for (size_t i = 0; i < m_markers.size(); ++i) {
        double mx = m_headerWidth + m_markers[i].timeSec * m_pxPerSec;
        if (std::abs(x - mx) <= 10.0) {
            m_selectedMarkerId = m_markers[i].id;
            update();
            return;
        }
    }

    // 3. Playhead Scrubbing
    if (x >= m_headerWidth) {
        m_isScrubbing = true;
        m_playheadSec = xToTime(x);
        emit playheadScrubbed(m_playheadSec);
        update();
    }
}

void TimelineRulerWidget::mouseMoveEvent(QMouseEvent* event) {
    double x = event->position().x();

    if (m_isDraggingStartHandle) {
        double rawT = xToTime(x);
        if (m_magnetEnabled) {
            double snapThresh = 10.0 / std::max(1.0, m_pxPerSec);
            double bestT = rawT;
            double minDiff = snapThresh;
            for (double t : m_snapTargets) {
                if (std::abs(rawT - t) < minDiff) {
                    minDiff = std::abs(rawT - t);
                    bestT = t;
                }
            }
            rawT = bestT;
        }
        m_startRange = std::clamp(rawT, 0.0, m_endRange - 0.5);
        emit rangeChanged(m_startRange, m_endRange);
        update();
        return;
    }

    if (m_isDraggingEndHandle) {
        double rawT = xToTime(x);
        if (m_magnetEnabled) {
            double snapThresh = 10.0 / std::max(1.0, m_pxPerSec);
            double bestT = rawT;
            double minDiff = snapThresh;
            for (double t : m_snapTargets) {
                if (std::abs(rawT - t) < minDiff) {
                    minDiff = std::abs(rawT - t);
                    bestT = t;
                }
            }
            rawT = bestT;
        }
        m_endRange = std::clamp(rawT, m_startRange + 0.5, 3600.0);
        emit rangeChanged(m_startRange, m_endRange);
        update();
        return;
    }

    if (m_isScrubbing) {
        m_playheadSec = xToTime(x);
        emit playheadScrubbed(m_playheadSec);
        update();
        return;
    }

    // Hover cursor updates
    double startX = m_headerWidth + m_startRange * m_pxPerSec;
    double endX = m_headerWidth + m_endRange * m_pxPerSec;
    if (std::abs(x - startX) <= 12.0 || std::abs(x - endX) <= 12.0) {
        setCursor(Qt::SizeHorCursor);
    } else {
        setCursor(Qt::ArrowCursor);
    }
}

void TimelineRulerWidget::mouseReleaseEvent(QMouseEvent* event) {
    Q_UNUSED(event);
    m_isScrubbing = false;
    m_isDraggingStartHandle = false;
    m_isDraggingEndHandle = false;
}

// ============================================================================
// 2. Interactive Tracks Widget (Clip Selection, Move, Resize Handles, Magnet Snapping, Floating Placement, Drag & Drop, Filmstrip Thumbnails)
// ============================================================================
TimelineTracksWidget::TimelineTracksWidget(QWidget* parent) : QWidget(parent) {
    setFocusPolicy(Qt::StrongFocus);
    setAcceptDrops(true);
    setMouseTracking(true);

    m_lblEmpty = new QLabel("Click '+ New Device' to add device(s).", this);
    m_lblEmpty->setAlignment(Qt::AlignCenter);
    m_lblEmpty->setAttribute(Qt::WA_TransparentForMouseEvents, true);
    m_lblEmpty->setAcceptDrops(false);
    m_lblEmpty->setStyleSheet("color: #4a5c78; font-size: 13px; font-weight: 500; background: transparent;");

    updateLayout();
}

void TimelineTracksWidget::updateLayout() {
    auto* trks = m_tracks ? m_tracks : &m_internalTracks;
    if (trks->empty()) {
        if (m_lblEmpty) {
            m_lblEmpty->setGeometry(rect());
            m_lblEmpty->show();
        }
        setMinimumHeight(140);
    } else {
        if (m_lblEmpty) m_lblEmpty->hide();
        setMinimumHeight(std::max(140, static_cast<int>(trks->size() * 62 + 20)));
    }
    update();
}

void TimelineTracksWidget::addTrack(const Model::DeviceTrack& track) {
    if (m_tracks) {
        m_tracks->push_back(track);
    } else {
        m_internalTracks.push_back(track);
    }
    updateLayout();
    emit trackCountChanged(static_cast<int>(m_tracks ? m_tracks->size() : m_internalTracks.size()));
}

Model::TimelineClip* TimelineTracksWidget::addClipToTrack(size_t trackIdx, const QString& title, Model::AssetType type, double startTime, double duration, const QString& path) {
    auto* trks = m_tracks ? m_tracks : &m_internalTracks;
    if (trackIdx >= trks->size()) return nullptr;

    Model::TimelineClip clip(title, type, startTime, duration);
    clip.assetPath = path;
    if (!path.isEmpty()) {
        if (type == Model::AssetType::Video || type == Model::AssetType::Animation) {
            clip.cachedVideoFrames = Core::MediaLoader::loadVideoFrames(path, 300, 52, 33);
        } else {
            clip.baseImage = Core::MediaLoader::loadImage(path);
        }
    }
    (*trks)[trackIdx].clips.push_back(clip);
    (*trks)[trackIdx].resolveClipOverlaps(clip.id);

    m_selectedClipId = clip.id;
    m_selectedTrackIdx = static_cast<int>(trackIdx);

    update();
    Model::TimelineClip* added = &(*trks)[trackIdx].clips.back();
    emit clipSelected(added);
    emit clipModified(*added);
    return added;
}

Model::TimelineClip* TimelineTracksWidget::getSelectedClip() {
    auto* trks = m_tracks ? m_tracks : &m_internalTracks;
    if (m_selectedClipId.isEmpty()) return nullptr;
    for (auto& track : *trks) {
        auto* c = track.getClipById(m_selectedClipId);
        if (c) return c;
    }
    return nullptr;
}

void TimelineTracksWidget::deleteSelectedClip() {
    auto* trks = m_tracks ? m_tracks : &m_internalTracks;
    if (!m_multiSelectedClipIds.empty()) {
        for (const auto& id : m_multiSelectedClipIds) {
            for (size_t t = 0; t < trks->size(); ++t) {
                (*trks)[t].removeClipById(id);
            }
        }
        m_multiSelectedClipIds.clear();
        m_selectedClipId.clear();
        m_selectedTrackIdx = -1;
        emit clipDeselected();
        update();
        return;
    }
    if (m_selectedClipId.isEmpty()) return;

    for (size_t t = 0; t < trks->size(); ++t) {
        if ((*trks)[t].removeClipById(m_selectedClipId)) {
            m_selectedClipId.clear();
            m_selectedTrackIdx = -1;
            emit clipDeselected();
            update();
            return;
        }
    }
}

void TimelineTracksWidget::selectAllClips() {
    m_multiSelectedClipIds.clear();
    auto* trks = m_tracks ? m_tracks : &m_internalTracks;
    for (size_t t = 0; t < trks->size(); ++t) {
        for (const auto& clip : (*trks)[t].clips) {
            m_multiSelectedClipIds.push_back(clip.id);
        }
    }
    if (!m_multiSelectedClipIds.empty()) {
        m_selectedClipId = m_multiSelectedClipIds.back();
        auto* c = getSelectedClip();
        if (c) emit clipSelected(c);
    }
    update();
}

void TimelineTracksWidget::autoSyncClipsToBeats(const std::vector<double>& beatDrops) {
    if (beatDrops.empty()) return;
    auto* trks = m_tracks ? m_tracks : &m_internalTracks;
    if (trks->empty()) return;

    size_t targetIdx = (m_selectedTrackIdx >= 0 && m_selectedTrackIdx < static_cast<int>(trks->size()))
                           ? static_cast<size_t>(m_selectedTrackIdx) : 0;

    int count = 0;
    for (auto& clip : (*trks)[targetIdx].clips) {
        double nearest = beatDrops[0];
        double minDist = std::abs(nearest - clip.startTime);
        for (double b : beatDrops) {
            double d = std::abs(b - clip.startTime);
            if (d < minDist) {
                minDist = d;
                nearest = b;
            }
        }
        if (minDist < 3.0) {
            clip.startTime = nearest;
            count++;
        }
    }
    if (count > 0) {
        emit statusMessageRequested(QString("Otomasi Kreatif: %1 klip berhasil disinkronkan ke beat!").arg(count));
        update();
    }
}

void TimelineTracksWidget::startRubberband(const QPoint& pt) {
    m_isRubberbanding = true;
    m_rubberbandStart = pt;
    m_rubberbandCurrent = pt;
    m_multiSelectedClipIds.clear();
    m_selectedClipId.clear();
    m_selectedTrackIdx = -1;
    emit clipDeselected();
    update();
}

void TimelineTracksWidget::updateRubberband(const QPoint& pt) {
    if (!m_isRubberbanding) return;
    m_rubberbandCurrent = pt;
    QRect rubberRect(std::min(m_rubberbandStart.x(), m_rubberbandCurrent.x()),
                     std::min(m_rubberbandStart.y(), m_rubberbandCurrent.y()),
                     std::abs(m_rubberbandStart.x() - m_rubberbandCurrent.x()),
                     std::abs(m_rubberbandStart.y() - m_rubberbandCurrent.y()));

    m_multiSelectedClipIds.clear();
    auto* trks = m_tracks ? m_tracks : &m_internalTracks;
    double trackHeight = 56.0;

    for (size_t t = 0; t < trks->size(); ++t) {
        double ty = 4.0 + t * (trackHeight + 6.0);
        for (const auto& clip : (*trks)[t].clips) {
            double cx = m_headerWidth + clip.startTime * m_pxPerSec;
            double cw = clip.duration * m_pxPerSec;
            QRect clipRect(static_cast<int>(cx), static_cast<int>(ty + 2),
                           static_cast<int>(cw), static_cast<int>(trackHeight - 4));
            if (rubberRect.intersects(clipRect)) {
                m_multiSelectedClipIds.push_back(clip.id);
            }
        }
    }
    update();
}

void TimelineTracksWidget::finishRubberband() {
    m_isRubberbanding = false;
    if (!m_multiSelectedClipIds.empty()) {
        m_selectedClipId = m_multiSelectedClipIds.back();
        auto* trks = m_tracks ? m_tracks : &m_internalTracks;
        for (size_t t = 0; t < trks->size(); ++t) {
            auto* c = (*trks)[t].getClipById(m_selectedClipId);
            if (c) {
                m_selectedTrackIdx = static_cast<int>(t);
                emit clipSelected(c);
                break;
            }
        }
    } else {
        m_selectedClipId.clear();
        m_selectedTrackIdx = -1;
        emit clipDeselected();
    }
    update();
}

void TimelineTracksWidget::splitSelectedClipAt(double timeSec) {
    auto* trks = m_tracks ? m_tracks : &m_internalTracks;
    if (m_selectedClipId.isEmpty()) return;

    for (size_t t = 0; t < trks->size(); ++t) {
        auto* clip = (*trks)[t].getClipById(m_selectedClipId);
        if (clip && timeSec > clip->startTime && timeSec < clip->endTime()) {
            double origDuration = clip->duration;
            double firstPartDuration = timeSec - clip->startTime;
            double secondPartDuration = origDuration - firstPartDuration;

            clip->duration = firstPartDuration;

            // Second part
            Model::TimelineClip secondPart = *clip;
            secondPart.id = QUuid::createUuid().toString(QUuid::WithoutBraces).left(8);
            secondPart.startTime = timeSec;
            secondPart.duration = secondPartDuration;
            secondPart.offsetTime += firstPartDuration;

            (*trks)[t].clips.push_back(secondPart);
            emit clipModified(*(*trks)[t].getClipById(m_selectedClipId));
            update();
            return;
        }
    }
}

void TimelineTracksWidget::duplicateSelectedClip() {
    auto* trks = m_tracks ? m_tracks : &m_internalTracks;
    auto* clip = getSelectedClip();
    if (!clip || m_selectedTrackIdx < 0 || m_selectedTrackIdx >= static_cast<int>(trks->size())) return;

    Model::TimelineClip dup = *clip;
    dup.id = QUuid::createUuid().toString(QUuid::WithoutBraces).left(8);
    startFloatingPaste(dup);
}

static std::optional<Model::TimelineClip> s_timelineClipboard;

void TimelineTracksWidget::cropLeftSelectedClipAt(double timeSec) {
    auto* trks = m_tracks ? m_tracks : &m_internalTracks;
    if (m_selectedClipId.isEmpty()) return;
    for (size_t t = 0; t < trks->size(); ++t) {
        if ((*trks)[t].cropLeftAt(m_selectedClipId, timeSec)) {
            emit clipModified(*(*trks)[t].getClipById(m_selectedClipId));
            update();
            return;
        }
    }
}

void TimelineTracksWidget::cropRightSelectedClipAt(double timeSec) {
    auto* trks = m_tracks ? m_tracks : &m_internalTracks;
    if (m_selectedClipId.isEmpty()) return;
    for (size_t t = 0; t < trks->size(); ++t) {
        if ((*trks)[t].cropRightAt(m_selectedClipId, timeSec)) {
            emit clipModified(*(*trks)[t].getClipById(m_selectedClipId));
            update();
            return;
        }
    }
}

void TimelineTracksWidget::copySelectedClip() {
    auto* clip = getSelectedClip();
    if (clip) {
        s_timelineClipboard = *clip;
        emit statusMessageRequested(QString("Disalin klip '%1' ke clipboard").arg(clip->title));
    }
}

void TimelineTracksWidget::pasteClipAt(double timeSec) {
    if (!s_timelineClipboard.has_value()) return;
    startFloatingPaste(s_timelineClipboard.value());
}

// ============================================================================
// Floating Placement Mode (1:1 with Python start_floating_paste)
// ============================================================================
void TimelineTracksWidget::startFloatingPaste(const Model::TimelineClip& clip) {
    auto* trks = m_tracks ? m_tracks : &m_internalTracks;
    if (trks->empty()) {
        addTrack(Model::DeviceTrack("Payung 1", "UMBRELLA", 1352));
    }

    m_isFloatingPaste = true;
    m_floatingPhase = FloatingPhase::Position;
    m_floatingClip = clip;
    m_floatingStartTime = 0.0;
    m_floatingDuration = clip.duration > 0.1 ? clip.duration : 5.0;
    m_floatingTargetTrackIdx = (m_selectedTrackIdx >= 0 && m_selectedTrackIdx < static_cast<int>(trks->size())) ? m_selectedTrackIdx : 0;
    m_floatingPressActive = false;

    setCursor(Qt::CrossCursor);
    setMouseTracking(true);
    update();

    emit statusMessageRequested("Geser kursor ke posisi awal yang diinginkan, lalu klik 1x untuk mengunci awal materi (Esc batal)");
}

void TimelineTracksWidget::cancelFloatingPaste() {
    m_isFloatingPaste = false;
    m_floatingPhase = FloatingPhase::Position;
    m_floatingPressActive = false;
    unsetCursor();
    update();
}

void TimelineTracksWidget::executeFloatingDurationCommit() {
    if (!m_isFloatingPaste) return;
    auto* trks = m_tracks ? m_tracks : &m_internalTracks;
    if (trks->empty()) {
        addTrack(Model::DeviceTrack("Payung 1", "UMBRELLA", 1352));
        emit deviceTrackAdded("Payung 1", "UMBRELLA");
    }

    int maxTracks = static_cast<int>(trks->size());
    size_t targetTrackIdx = maxTracks > 0 ? static_cast<size_t>(std::clamp(m_floatingTargetTrackIdx, 0, maxTracks - 1)) : 0;

    Model::TimelineClip newClip = m_floatingClip;
    newClip.id = QUuid::createUuid().toString(QUuid::WithoutBraces).left(8);
    newClip.startTime = m_floatingStartTime;
    newClip.duration = std::max(0.1, m_floatingDuration);

    // Add with 4-case anti-overlap auto-trim
    (*trks)[targetTrackIdx].addClip(newClip, /*autoTrim=*/true);

    m_selectedClipId = newClip.id;
    m_selectedTrackIdx = static_cast<int>(targetTrackIdx);

    cancelFloatingPaste();
    updateLayout();

    auto* pClip = (*trks)[targetTrackIdx].getClipById(newClip.id);
    if (pClip) {
        emit clipSelected(pClip);
        emit clipModified(*pClip);
    }
    emit statusMessageRequested(QString("Materi '%1' berhasil diterapkan (durasi: %2s)").arg(newClip.title).arg(newClip.duration, 0, 'f', 2));
}

// ============================================================================
// Filmstrip Thumbnail Generator & Cache
// ============================================================================
static std::unordered_map<std::string, QPixmap> s_clipThumbCache;

void TimelineTracksWidget::cacheThumbnail(const QString& key, const QPixmap& pix) {
    if (!key.isEmpty() && !pix.isNull()) {
        s_clipThumbCache[key.toStdString()] = pix;
    }
}

QPixmap TimelineTracksWidget::getClipThumbnail(const Model::TimelineClip& clip) {
    std::string key = clip.assetPath.isEmpty() ? (clip.title.toStdString() + "_" + std::to_string(static_cast<int>(clip.type))) : clip.assetPath.toStdString();
    auto it = s_clipThumbCache.find(key);
    if (it != s_clipThumbCache.end() && !it->second.isNull()) {
        return it->second;
    }
    auto itTitle = s_clipThumbCache.find(clip.title.toStdString());
    if (itTitle != s_clipThumbCache.end() && !itTitle->second.isNull()) {
        return itTitle->second;
    }

    QPixmap pix;

    // 1. If assetPath exists
    if (!clip.assetPath.isEmpty() && QFileInfo::exists(clip.assetPath)) {
        QString appDir = QCoreApplication::applicationDirPath();
        QString baseName = QFileInfo(clip.assetPath).completeBaseName();
        QString dir = QFileInfo(clip.assetPath).absolutePath();

        QStringList candidates = {
            dir + "/thumbnails/" + baseName + ".png",
            appDir + "/assets/library/thumbnails/" + baseName + ".png",
            appDir + "/assets/animations/thumbnails/" + baseName + ".png",
            appDir + "/assets/my_media/thumbnails/" + baseName + ".png",
            appDir + "/../assets/library/thumbnails/" + baseName + ".png",
            appDir + "/../assets/animations/thumbnails/" + baseName + ".png",
            appDir + "/../../assets/library/thumbnails/" + baseName + ".png",
            appDir + "/../../assets/animations/thumbnails/" + baseName + ".png"
        };

        for (const auto& c : candidates) {
            if (QFileInfo::exists(c)) {
                QPixmap p(c);
                if (!p.isNull()) {
                    pix = p;
                    break;
                }
            }
        }

        if (pix.isNull()) {
            if (!clip.baseImage.isNull()) {
                pix = QPixmap::fromImage(clip.baseImage);
            } else if (!clip.cachedVideoFrames.empty()) {
                pix = QPixmap::fromImage(clip.cachedVideoFrames.front());
            } else {
                QImage loaded = Core::MediaLoader::generateThumbnail(clip.assetPath, 80, 52);
                if (!loaded.isNull()) pix = QPixmap::fromImage(loaded);
            }
        }
    }

    // 2. Procedural & Colors
    if (pix.isNull()) {
        QImage pImg = Model::TimelineClip::generateProceduralFrame(clip.title, 0.25, 1.0, 80, 52);
        if (!pImg.isNull()) {
            pix = QPixmap::fromImage(pImg);
        }
    }

    // 3. Fallback: Styled solid color banner
    if (pix.isNull()) {
        pix = QPixmap(80, 52);
        pix.fill(clip.color.isValid() ? clip.color : QColor(0, 180, 216));
    }

    QPixmap scaled = pix.scaledToHeight(52, Qt::SmoothTransformation);
    s_clipThumbCache[key] = scaled;
    return scaled;
}

double TimelineTracksWidget::snapTimeToTargets(double targetTime, size_t trackIdx, const QString& excludeClipId, double snapPx) {
    if (!m_magnetEnabled) return targetTime;

    double thresholdSec = snapPx / std::max(1.0, m_pxPerSec);
    std::vector<double> candidates;
    candidates.push_back(0.0);
    candidates.push_back(m_playheadSec);

    // Neighbor clips on this track
    auto* trks = m_tracks ? m_tracks : &m_internalTracks;
    if (trackIdx < trks->size()) {
        for (const auto& c : (*trks)[trackIdx].clips) {
            if (c.id == excludeClipId) continue;
            candidates.push_back(c.startTime);
            candidates.push_back(c.endTime());
        }
    }

    // Beat grid intervals
    if (m_beatGridEnabled) {
        for (double bt = 0.0; bt <= 60.0; bt += 0.5) {
            candidates.push_back(bt);
        }
    }

    // Ruler Cue Markers & Range Markers
    auto* tv = qobject_cast<TimelineView*>(parent());
    if (!tv && parent()) tv = qobject_cast<TimelineView*>(parent()->parent());
    if (tv && tv->ruler()) {
        for (const auto& m : tv->ruler()->markers()) {
            candidates.push_back(m.timeSec);
        }
    }

    double bestTarget = targetTime;
    double minDiff = thresholdSec;
    for (double c : candidates) {
        double diff = std::abs(targetTime - c);
        if (diff < minDiff) {
            minDiff = diff;
            bestTarget = c;
        }
    }

    if (bestTarget != targetTime) {
        m_snapGuideX = m_headerWidth + bestTarget * m_pxPerSec;
    } else {
        m_snapGuideX = -1.0;
    }

    return bestTarget;
}

void TimelineTracksWidget::paintEvent(QPaintEvent* event) {
    Q_UNUSED(event);
    QPainter p(this);
    p.setRenderHint(QPainter::Antialiasing, true);

    p.fillRect(rect(), QColor(8, 12, 20));

    auto* trks = m_tracks ? m_tracks : &m_internalTracks;
    int maxTracks = static_cast<int>(trks->size());
    double trackHeight = 56.0;

    if (maxTracks == 0) {
        QRectF emptyLane(m_headerWidth, 4, width() - m_headerWidth - 8, trackHeight);
        p.setBrush(QColor(10, 15, 24, 140));
        p.setPen(QPen(QColor(25, 35, 50, 120), 1.0, Qt::DashLine));
        p.drawRoundedRect(emptyLane, 4, 4);
    }

    // Beat Grid vertical dash lines
    if (m_beatGridEnabled) {
        p.setPen(QPen(QColor(255, 170, 0, 45), 1.0, Qt::DashLine));
        for (double bt = 0.0; bt <= 120.0; bt += 0.5) {
            double bx = m_headerWidth + bt * m_pxPerSec;
            if (bx > width()) break;
            p.drawLine(QPointF(bx, 0), QPointF(bx, height()));
        }
    }

    for (size_t i = 0; i < trks->size(); ++i) {
        const auto& track = (*trks)[i];
        double ty = 4.0 + i * (trackHeight + 6.0);

        // Track Header (left)
        QRectF headerRect(4, ty, m_headerWidth - 8, trackHeight);
        bool isTrkSel = (static_cast<int>(i) == m_selectedTrackIdx);
        p.setBrush(isTrkSel ? QColor(22, 34, 52) : QColor(16, 22, 34));
        p.setPen(QPen(isTrkSel ? QColor(0, 229, 255) : QColor(0, 229, 255, 80), isTrkSel ? 2.0 : 1.0));
        p.drawRoundedRect(headerRect, 5, 5);

        p.setFont(QFont("Inter", 9, QFont::Bold));
        p.setPen(QColor(240, 245, 255));
        p.drawText(headerRect.adjusted(8, 6, -8, -24), Qt::AlignLeft, track.name);

        p.setFont(QFont("JetBrains Mono", 8));
        p.setPen(QColor(0, 229, 255));
        p.drawText(headerRect.adjusted(8, 28, -8, -6), Qt::AlignLeft, QString("%1 LEDs").arg(track.ledCount));

        // Track Lane background
        QRectF laneRect(m_headerWidth, ty, width() - m_headerWidth, trackHeight);
        p.setBrush(QColor(10, 15, 24));
        p.setPen(QPen(QColor(25, 35, 50), 1.0));
        p.drawRect(laneRect);

        // Clips inside lane
        for (const auto& clip : track.clips) {
            double cx = m_headerWidth + clip.startTime * m_pxPerSec;
            double cw = clip.duration * m_pxPerSec;
            QRectF clipRect(cx, ty + 2, cw, trackHeight - 4);

            bool isSelected = (clip.id == m_selectedClipId ||
                               std::find(m_multiSelectedClipIds.begin(), m_multiSelectedClipIds.end(), clip.id) != m_multiSelectedClipIds.end());

            p.save();
            QPainterPath clipPath;
            clipPath.addRoundedRect(clipRect, 5, 5);
            p.setClipPath(clipPath);

            // 1. Clip Base Fill
            p.fillRect(clipRect, QColor(10, 15, 24));

            // 2. Filmstrip Repeating Thumbnails
            QPixmap thumb = getClipThumbnail(clip);
            if (!thumb.isNull() && thumb.width() > 0) {
                p.setOpacity(0.85);
                int tw = std::max(16, thumb.width());
                int th = std::min(static_cast<int>(clipRect.height()), thumb.height());
                double tileY = clipRect.top() + (clipRect.height() - th) / 2.0;
                double currX = cx;
                int count = 0;
                while (currX < cx + cw && count < 80) {
                    p.drawPixmap(static_cast<int>(currX), static_cast<int>(tileY), thumb);
                    currX += tw;
                    count++;
                }
                p.setOpacity(1.0);
            }

            // 3. Subtle dark gradient over left text area so title is always crisp
            double badgeW = std::min(cw, 160.0);
            QLinearGradient grad(clipRect.left(), clipRect.top(), clipRect.left() + badgeW, clipRect.top());
            grad.setColorAt(0.0, QColor(9, 11, 16, 215));
            grad.setColorAt(0.7, QColor(9, 11, 16, 120));
            grad.setColorAt(1.0, QColor(9, 11, 16, 0));
            p.fillRect(QRectF(clipRect.left(), clipRect.top(), badgeW, clipRect.height()), grad);

            // 4. Selection Overlay Tint
            if (isSelected) {
                p.fillRect(clipRect, QColor(0, 229, 255, 45));
            }
            p.restore();

            // 5. Clip Border
            if (isSelected) {
                p.setPen(QPen(QColor(0, 229, 255), 2.0));
            } else {
                p.setPen(QPen(QColor(36, 50, 72), 1.0));
            }
            p.setBrush(Qt::NoBrush);
            p.drawRoundedRect(clipRect, 5, 5);

            // 6. Selection Handle Notches
            if (isSelected) {
                p.setBrush(QColor(255, 255, 255));
                p.setPen(Qt::NoPen);
                p.drawRect(QRectF(cx + 2, ty + 6, 3, trackHeight - 12));
                p.drawRect(QRectF(cx + cw - 5, ty + 6, 3, trackHeight - 12));
            }

            // 7. Title & Duration Text
            p.setFont(QFont("Inter", 8, QFont::Bold));
            p.setPen(QColor(255, 255, 255));
            p.drawText(clipRect.adjusted(10, 6, -10, -20), Qt::AlignLeft | Qt::AlignTop, clip.title);

            p.setFont(QFont("JetBrains Mono", 8));
            p.setPen(QColor(0, 229, 255));
            p.drawText(clipRect.adjusted(10, 24, -10, -4), Qt::AlignLeft | Qt::AlignTop, QString("%1s").arg(clip.duration, 0, 'f', 1));
        }
    }

    // ========================================================================
    // Floating Placement Ghost (1:1 with Python Phase 1 & Phase 2)
    // ========================================================================
    if (m_isFloatingPaste) {
        size_t targetIdx = maxTracks > 0 ? static_cast<size_t>(std::clamp(m_floatingTargetTrackIdx, 0, maxTracks - 1)) : 0;
        double ty = 4.0 + targetIdx * (trackHeight + 6.0);
        double gh = trackHeight - 4.0;

        if (m_floatingPhase == FloatingPhase::Position) {
            // PHASE 1: Positioning the start point (marking depan)
            double gx = m_headerWidth + m_floatingStartTime * m_pxPerSec;
            double availSpace = 5.0;
            if (targetIdx < trks->size()) {
                for (const auto& c : (*trks)[targetIdx].clips) {
                    if (c.startTime > m_floatingStartTime) {
                        availSpace = std::min(availSpace, c.startTime - m_floatingStartTime);
                    }
                }
            }
            double previewDur = std::max(0.4, std::min(m_floatingClip.duration, availSpace));
            double gw = std::max(40.0, previewDur * m_pxPerSec);
            QRectF ghostRect(gx, ty + 2, gw, gh);

            bool isSnapped = (m_snapGuideX >= m_headerWidth);
            QColor guideCol = isSnapped ? QColor(0, 230, 118) : QColor(0, 229, 255);

            // Vertical Guideline across tracks
            p.setPen(QPen(guideCol, 2.0, Qt::DashLine));
            p.drawLine(QPointF(gx, 0), QPointF(gx, height()));

            // Diamond notches
            QPolygonF topNotch;
            topNotch << QPointF(gx, 0) << QPointF(gx + 6, 7) << QPointF(gx, 14) << QPointF(gx - 6, 7);
            p.setBrush(guideCol);
            p.setPen(Qt::NoPen);
            p.drawPolygon(topNotch);

            QPolygonF laneNotch;
            laneNotch << QPointF(gx, ty + 2) << QPointF(gx + 6, ty + 8) << QPointF(gx, ty + 14) << QPointF(gx - 6, ty + 8);
            p.drawPolygon(laneNotch);

            // Ghost Box
            p.save();
            QPainterPath ghostPath;
            ghostPath.addRoundedRect(ghostRect, 5, 5);
            p.setClipPath(ghostPath);
            p.fillRect(ghostRect, QColor(10, 14, 22, 210));

            QPixmap thumb = getClipThumbnail(m_floatingClip);
            if (!thumb.isNull()) {
                p.setOpacity(0.85);
                int tw = std::max(16, thumb.width());
                int th = std::min(static_cast<int>(ghostRect.height()), thumb.height());
                double tileY = ghostRect.top() + (ghostRect.height() - th) / 2.0;
                double currX = gx;
                int count = 0;
                while (currX < gx + gw && count < 60) {
                    p.drawPixmap(static_cast<int>(currX), static_cast<int>(tileY), thumb);
                    currX += tw;
                    count++;
                }
                p.setOpacity(1.0);
            }

            double badgeW = std::min(gw, 160.0);
            QLinearGradient grad(ghostRect.left(), ghostRect.top(), ghostRect.left() + badgeW, ghostRect.top());
            grad.setColorAt(0.0, QColor(9, 11, 16, 210));
            grad.setColorAt(0.7, QColor(9, 11, 16, 120));
            grad.setColorAt(1.0, QColor(9, 11, 16, 0));
            p.fillRect(QRectF(ghostRect.left(), ghostRect.top(), badgeW, ghostRect.height()), grad);
            p.restore();

            p.setPen(QPen(guideCol, 2.0, Qt::DashLine));
            p.setBrush(Qt::NoBrush);
            p.drawRoundedRect(ghostRect, 5, 5);

            QString snapTag = isSnapped ? " [MAGNET]" : "";
            p.setFont(QFont("Inter", 8, QFont::Bold));
            p.setPen(QColor(255, 255, 255));
            p.drawText(ghostRect.adjusted(8, 6, -8, -20), Qt::AlignLeft, QString("[POSISI AWAL] %1%2").arg(m_floatingClip.title, snapTag));

            p.setFont(QFont("JetBrains Mono", 8));
            p.setPen(guideCol);
            p.drawText(ghostRect.adjusted(8, 24, -8, -4), Qt::AlignLeft, "Klik 1x untuk kunci awal materi • Esc batal");

        } else {
            // PHASE 2: Adjusting duration following the cursor
            double gxStart = m_headerWidth + m_floatingStartTime * m_pxPerSec;
            double gxEnd = m_headerWidth + (m_floatingStartTime + m_floatingDuration) * m_pxPerSec;
            double gw = std::max(16.0, gxEnd - gxStart);
            QRectF ghostRect(gxStart, ty + 2, gw, gh);

            // Detect overlaps on target track
            std::vector<Model::TimelineClip> overlaps;
            double endT = m_floatingStartTime + m_floatingDuration;
            if (targetIdx < trks->size()) {
                for (const auto& c : (*trks)[targetIdx].clips) {
                    if (c.startTime < endT && c.endTime() > m_floatingStartTime) {
                        overlaps.push_back(c);
                    }
                }
            }

            // Draw red warning overlay on covered sections of existing clips (AKAN DIPOTONG)
            for (const auto& c : overlaps) {
                double ovS = std::max(c.startTime, m_floatingStartTime);
                double ovE = std::min(c.endTime(), endT);
                double ox1 = m_headerWidth + ovS * m_pxPerSec;
                double ox2 = m_headerWidth + ovE * m_pxPerSec;
                QRectF ovRect(ox1, ty + 2, std::max(4.0, ox2 - ox1), gh);

                p.save();
                p.fillRect(ovRect, QColor(255, 23, 68, 120));
                p.setPen(QPen(QColor(255, 23, 68, 230), 1.5, Qt::DashLine));
                p.drawRect(ovRect);
                p.setPen(QColor(255, 255, 255));
                p.setFont(QFont("JetBrains Mono", 8, QFont::Bold));
                p.drawText(ovRect, Qt::AlignCenter, "AKAN DIPOTONG");
                p.restore();
            }

            // Start vertical line (Solid Cyan)
            p.setPen(QPen(QColor(0, 229, 255), 2.0));
            p.drawLine(QPointF(gxStart, ty + 2), QPointF(gxStart, ty + 2 + gh));

            QPolygonF startNotch;
            startNotch << QPointF(gxStart, ty + 2) << QPointF(gxStart + 6, ty + 8) << QPointF(gxStart, ty + 14) << QPointF(gxStart - 6, ty + 8);
            p.setBrush(QColor(0, 229, 255));
            p.setPen(Qt::NoPen);
            p.drawPolygon(startNotch);

            // End vertical line following cursor
            QColor endCol = (!overlaps.empty()) ? QColor(255, 145, 0) : QColor(0, 229, 255);
            p.setPen(QPen(endCol, 2.0, Qt::DashLine));
            p.drawLine(QPointF(gxEnd, 0), QPointF(gxEnd, height()));

            QPolygonF endTopNotch;
            endTopNotch << QPointF(gxEnd, 0) << QPointF(gxEnd + 6, 7) << QPointF(gxEnd, 14) << QPointF(gxEnd - 6, 7);
            p.setBrush(endCol);
            p.setPen(Qt::NoPen);
            p.drawPolygon(endTopNotch);

            // Ghost Box
            p.save();
            QPainterPath ghostPath;
            ghostPath.addRoundedRect(ghostRect, 5, 5);
            p.setClipPath(ghostPath);
            p.fillRect(ghostRect, QColor(10, 14, 22, 210));

            QPixmap thumb = getClipThumbnail(m_floatingClip);
            if (!thumb.isNull()) {
                p.setOpacity(0.85);
                int tw = std::max(16, thumb.width());
                int th = std::min(static_cast<int>(ghostRect.height()), thumb.height());
                double tileY = ghostRect.top() + (ghostRect.height() - th) / 2.0;
                double currX = gxStart;
                int count = 0;
                while (currX < gxEnd && count < 60) {
                    p.drawPixmap(static_cast<int>(currX), static_cast<int>(tileY), thumb);
                    currX += tw;
                    count++;
                }
                p.setOpacity(1.0);
            }
            p.restore();

            p.setPen(QPen(endCol, 2.0));
            p.setBrush(Qt::NoBrush);
            p.drawRoundedRect(ghostRect, 5, 5);

            p.setFont(QFont("Inter", 8, QFont::Bold));
            p.setPen(QColor(255, 255, 255));
            p.drawText(ghostRect.adjusted(8, 6, -8, -20), Qt::AlignLeft, QString("[ATUR DURASI] %1 (%2s)").arg(m_floatingClip.title).arg(m_floatingDuration, 0, 'f', 2));

            p.setFont(QFont("JetBrains Mono", 8));
            p.setPen(endCol);
            p.drawText(ghostRect.adjusted(8, 24, -8, -4), Qt::AlignLeft, "Klik 1x untuk terapkan materi • Esc batal");
        }
    }

    // ========================================================================
    // Drag & Drop Hover Ghost
    // ========================================================================
    if (m_dragActive) {
        size_t targetIdx = maxTracks > 0 ? static_cast<size_t>(std::clamp(m_dragHoverTrackIdx, 0, maxTracks - 1)) : 0;
        double ty = 4.0 + targetIdx * (trackHeight + 6.0);
        double gx = m_headerWidth + m_dragHoverTime * m_pxPerSec;
        double gw = std::max(40.0, m_dragDuration * m_pxPerSec);
        QRectF ghostRect(gx, ty + 2, gw, trackHeight - 4);

        QColor guideCol = m_dragIsSnapped ? QColor(0, 230, 118) : QColor(0, 229, 255);

        // Snap guideline across tracks
        p.setPen(QPen(guideCol, 2.0, Qt::DashLine));
        p.drawLine(QPointF(gx, 0), QPointF(gx, height()));

        QPolygonF topNotch;
        topNotch << QPointF(gx, 0) << QPointF(gx + 6, 7) << QPointF(gx, 14) << QPointF(gx - 6, 7);
        p.setBrush(guideCol);
        p.setPen(Qt::NoPen);
        p.drawPolygon(topNotch);

        // Ghost box
        p.save();
        QPainterPath path;
        path.addRoundedRect(ghostRect, 5, 5);
        p.setClipPath(path);
        p.fillRect(ghostRect, QColor(10, 14, 22, 210));

        Model::TimelineClip tempClip(m_dragTitle, Model::AssetType::Image, m_dragHoverTime, m_dragDuration);
        tempClip.assetPath = m_dragAssetPath;
        QPixmap thumb = getClipThumbnail(tempClip);
        if (!thumb.isNull()) {
            p.setOpacity(0.85);
            int tw = std::max(16, thumb.width());
            int th = std::min(static_cast<int>(ghostRect.height()), thumb.height());
            double tileY = ghostRect.top() + (ghostRect.height() - th) / 2.0;
            double currX = gx;
            int count = 0;
            while (currX < gx + gw && count < 60) {
                p.drawPixmap(static_cast<int>(currX), static_cast<int>(tileY), thumb);
                currX += tw;
                count++;
            }
            p.setOpacity(1.0);
        }

        double badgeW = std::min(gw, 160.0);
        QLinearGradient grad(ghostRect.left(), ghostRect.top(), ghostRect.left() + badgeW, ghostRect.top());
        grad.setColorAt(0.0, QColor(9, 11, 16, 210));
        grad.setColorAt(0.7, QColor(9, 11, 16, 120));
        grad.setColorAt(1.0, QColor(9, 11, 16, 0));
        p.fillRect(QRectF(ghostRect.left(), ghostRect.top(), badgeW, ghostRect.height()), grad);
        p.restore();

        p.setPen(QPen(guideCol, 2.0, Qt::DashLine));
        p.setBrush(Qt::NoBrush);
        p.drawRoundedRect(ghostRect, 5, 5);

        QString snapTag = m_dragIsSnapped ? " [MAGNET]" : "";
        p.setFont(QFont("Inter", 8, QFont::Bold));
        p.setPen(QColor(255, 255, 255));
        p.drawText(ghostRect.adjusted(8, 6, -8, -20), Qt::AlignLeft, QString("[TARUH MATERI] %1%2").arg(m_dragTitle, snapTag));

        p.setFont(QFont("JetBrains Mono", 8));
        p.setPen(guideCol);
        p.drawText(ghostRect.adjusted(8, 24, -8, -4), Qt::AlignLeft, QString("Lepas untuk menaruh (%1s)").arg(m_dragDuration, 0, 'f', 1));
    }

    // Magnet Snap Guideline
    if (!m_isFloatingPaste && !m_dragActive && m_snapGuideX >= m_headerWidth) {
        p.setPen(QPen(QColor(0, 230, 118, 200), 2.0, Qt::DashLine));
        p.drawLine(QPointF(m_snapGuideX, 0), QPointF(m_snapGuideX, height()));
    }

    // Rubberband Marquee Selection
    if (m_isRubberbanding) {
        QRect r(std::min(m_rubberbandStart.x(), m_rubberbandCurrent.x()),
                std::min(m_rubberbandStart.y(), m_rubberbandCurrent.y()),
                std::abs(m_rubberbandStart.x() - m_rubberbandCurrent.x()),
                std::abs(m_rubberbandStart.y() - m_rubberbandCurrent.y()));
        p.fillRect(r, QColor(0, 229, 255, 30));
        p.setPen(QPen(QColor(0, 229, 255, 200), 1.0, Qt::DashLine));
        p.drawRect(r);
    }
}

void TimelineTracksWidget::mousePressEvent(QMouseEvent* event) {
    if (m_isFloatingPaste) {
        if (event->button() == Qt::RightButton) {
            cancelFloatingPaste();
            return;
        } else if (event->button() == Qt::LeftButton) {
            if (m_floatingPhase == FloatingPhase::Position) {
                double clickX = event->position().x();
                double clickTime = xToTime(clickX);
                if (m_magnetEnabled) {
                    clickTime = snapTimeToTargets(clickTime, m_floatingTargetTrackIdx, "", 12.0);
                }
                m_floatingStartTime = clickTime;

                // Smart initial duration
                double availSpace = 5.0;
                auto* trks = m_tracks ? m_tracks : &m_internalTracks;
                if (!trks->empty() && m_floatingTargetTrackIdx < static_cast<int>(trks->size())) {
                    for (const auto& c : (*trks)[m_floatingTargetTrackIdx].clips) {
                        if (c.startTime > clickTime) {
                            availSpace = std::min(availSpace, c.startTime - clickTime);
                        }
                    }
                }
                m_floatingDuration = std::max(0.2, std::min(m_floatingClip.duration, availSpace));
                m_floatingPhase = FloatingPhase::Duration;
                m_floatingPressStartPos = event->pos();
                m_floatingPressActive = true;

                emit statusMessageRequested("Geser kursor ke kanan untuk atur durasi, lalu klik 1x untuk terapkan (Esc batal)");
                update();
                return;
            } else if (m_floatingPhase == FloatingPhase::Duration) {
                executeFloatingDurationCommit();
                return;
            }
        }
        return;
    }

    if (event->button() != Qt::LeftButton && event->button() != Qt::RightButton) {
        return;
    }

    double mx = event->position().x();
    double my = event->position().y();
    auto* trks = m_tracks ? m_tracks : &m_internalTracks;
    double trackHeight = 56.0;

    for (size_t t = 0; t < trks->size(); ++t) {
        double ty = 4.0 + t * (trackHeight + 6.0);
        if (my >= ty && my <= ty + trackHeight) {
            // Check if click is on Track Header (device label)
            if (mx < m_headerWidth) {
                m_selectedTrackIdx = static_cast<int>(t);
                m_selectedClipId.clear();
                emit clipDeselected();
                emit trackSelected(m_selectedTrackIdx);
                update();

                if (event->button() == Qt::RightButton) {
                    QMenu menu(this);
                    menu.setStyleSheet("QMenu { background-color: #121721; color: #e0e6ed; border: 1px solid rgba(0, 229, 255, 0.4); padding: 4px; }"
                                       "QMenu::item:selected { background-color: rgba(0, 229, 255, 0.2); }");
                    QAction* actRename = menu.addAction(QString("Ubah Nama Device '%1'...").arg((*trks)[t].name));
                    connect(actRename, &QAction::triggered, this, [this, t]() {
                        promptRenameTrack(static_cast<int>(t));
                    });
                    QAction* actDup = menu.addAction("Duplikat Device (Ctrl+D)");
                    connect(actDup, &QAction::triggered, this, [this, t]() {
                        duplicateTrack(static_cast<int>(t));
                    });
                    menu.addSeparator();
                    QAction* actDel = menu.addAction(QString("Hapus Device '%1'").arg((*trks)[t].name));
                    connect(actDel, &QAction::triggered, this, [this, t]() {
                        deleteTrack(static_cast<int>(t));
                    });
                    menu.exec(event->globalPosition().toPoint());
                }
                return;
            }
            for (auto& clip : (*trks)[t].clips) {
                double cx = m_headerWidth + clip.startTime * m_pxPerSec;
                double cw = clip.duration * m_pxPerSec;
                if (mx >= cx && mx <= cx + cw) {
                    m_selectedClipId = clip.id;
                    m_selectedTrackIdx = static_cast<int>(t);
                    m_dragStartPos = event->position();
                    m_clipOriginalStartTime = clip.startTime;
                    m_clipOriginalDuration = clip.duration;

                    if (mx <= cx + 8.0) {
                        m_dragMode = DragMode::ResizeLeft;
                    } else if (mx >= cx + cw - 8.0) {
                        m_dragMode = DragMode::ResizeRight;
                    } else {
                        m_dragMode = DragMode::MoveClip;
                    }

                    emit clipSelected(&clip);
                    update();
                    return;
                }
            }
        }
    }

    // Clicked empty lane
    if (event->button() == Qt::LeftButton) {
        if (mx >= m_headerWidth) {
            startRubberband(event->pos());
            return;
        }
        m_selectedClipId.clear();
        m_selectedTrackIdx = -1;
        m_dragMode = DragMode::None;
        emit clipDeselected();
        update();
    }
}

void TimelineTracksWidget::mouseMoveEvent(QMouseEvent* event) {
    if (m_isRubberbanding) {
        updateRubberband(event->pos());
        return;
    }

    double mx = event->position().x();
    double my = event->position().y();
    auto* trks = m_tracks ? m_tracks : &m_internalTracks;
    double trackHeight = 56.0;
    int maxTracks = static_cast<int>(trks->size());

    if (m_isFloatingPaste) {
        m_floatingMousePos = event->pos();
        int trackIdx = static_cast<int>((my - 4.0) / (trackHeight + 6.0));
        m_floatingTargetTrackIdx = std::clamp(trackIdx, 0, std::max(0, maxTracks - 1));

        if (m_floatingPhase == FloatingPhase::Position) {
            double rawTime = xToTime(mx);
            double snapped = rawTime;
            if (m_magnetEnabled && maxTracks > 0) {
                snapped = snapTimeToTargets(rawTime, m_floatingTargetTrackIdx, "", 12.0);
            }
            m_floatingStartTime = snapped;
        } else if (m_floatingPhase == FloatingPhase::Duration) {
            double currT = std::max(0.0, xToTime(mx));
            double rawEnd = std::max(m_floatingStartTime + 0.1, currT);
            if (m_magnetEnabled && maxTracks > 0) {
                rawEnd = snapTimeToTargets(rawEnd, m_floatingTargetTrackIdx, "", 12.0);
            }
            m_floatingDuration = std::max(0.1, rawEnd - m_floatingStartTime);
        }
        update();
        return;
    }

    if (m_dragMode != DragMode::None && !m_selectedClipId.isEmpty() && m_selectedTrackIdx >= 0) {
        auto* clip = (*trks)[m_selectedTrackIdx].getClipById(m_selectedClipId);
        if (!clip) return;

        double deltaX = mx - m_dragStartPos.x();
        double deltaSec = deltaX / m_pxPerSec;

        if (m_dragMode == DragMode::MoveClip) {
            double newStart = std::max(0.0, m_clipOriginalStartTime + deltaSec);
            newStart = snapTimeToTargets(newStart, m_selectedTrackIdx, clip->id);
            clip->startTime = newStart;
            emit clipModified(*clip);
        } else if (m_dragMode == DragMode::ResizeRight) {
            double newDur = std::max(0.2, m_clipOriginalDuration + deltaSec);
            double newEnd = snapTimeToTargets(clip->startTime + newDur, m_selectedTrackIdx, clip->id);
            clip->duration = std::max(0.2, newEnd - clip->startTime);
            emit clipModified(*clip);
        } else if (m_dragMode == DragMode::ResizeLeft) {
            double newStart = std::clamp(m_clipOriginalStartTime + deltaSec, 0.0, m_clipOriginalStartTime + m_clipOriginalDuration - 0.2);
            newStart = snapTimeToTargets(newStart, m_selectedTrackIdx, clip->id);
            double end = m_clipOriginalStartTime + m_clipOriginalDuration;
            clip->startTime = newStart;
            clip->duration = std::max(0.2, end - newStart);
            emit clipModified(*clip);
        }
        update();
        return;
    }

    // Hover cursor updates
    bool cursorSet = false;
    for (size_t t = 0; t < trks->size(); ++t) {
        double ty = 4.0 + t * (trackHeight + 6.0);
        if (my >= ty && my <= ty + trackHeight) {
            if (mx < m_headerWidth) {
                setCursor(Qt::PointingHandCursor);
                cursorSet = true;
                break;
            }
            for (const auto& clip : (*trks)[t].clips) {
                double cx = m_headerWidth + clip.startTime * m_pxPerSec;
                double cw = clip.duration * m_pxPerSec;
                if (mx >= cx && mx <= cx + cw) {
                    if (mx <= cx + 8.0 || mx >= cx + cw - 8.0) {
                        setCursor(Qt::SizeHorCursor);
                    } else {
                        setCursor(Qt::OpenHandCursor);
                    }
                    cursorSet = true;
                    break;
                }
            }
        }
    }
    if (!cursorSet) {
        unsetCursor();
    }
}

void TimelineTracksWidget::mouseReleaseEvent(QMouseEvent* event) {
    if (m_isRubberbanding) {
        finishRubberband();
        return;
    }

    if (m_isFloatingPaste && m_floatingPhase == FloatingPhase::Duration) {
        if (m_floatingPressActive) {
            m_floatingPressActive = false;
            QPoint pos = event->pos();
            if ((pos - m_floatingPressStartPos).manhattanLength() > 20 && m_floatingDuration >= 0.3) {
                executeFloatingDurationCommit();
                return;
            }
        }
    }

    if (m_dragMode != DragMode::None) {
        auto* trks = m_tracks ? m_tracks : &m_internalTracks;
        if (m_selectedTrackIdx >= 0 && m_selectedTrackIdx < static_cast<int>(trks->size()) && !m_selectedClipId.isEmpty()) {
            (*trks)[m_selectedTrackIdx].resolveClipOverlaps(m_selectedClipId);
            auto* selClip = (*trks)[m_selectedTrackIdx].getClipById(m_selectedClipId);
            if (selClip) {
                emit clipModified(*selClip);
            }
        }
        m_dragMode = DragMode::None;
        m_snapGuideX = -1.0;
        update();
    }
}

void TimelineTracksWidget::mouseDoubleClickEvent(QMouseEvent* event) {
    if (event->button() == Qt::LeftButton) {
        double mx = event->position().x();
        double my = event->position().y();
        if (mx < m_headerWidth) {
            auto* trks = m_tracks ? m_tracks : &m_internalTracks;
            double trackHeight = 56.0;
            for (size_t t = 0; t < trks->size(); ++t) {
                double ty = 4.0 + t * (trackHeight + 6.0);
                if (my >= ty && my <= ty + trackHeight) {
                    promptRenameTrack(static_cast<int>(t));
                    return;
                }
            }
        }
    }
    QWidget::mouseDoubleClickEvent(event);
}

void TimelineTracksWidget::promptRenameTrack(int trackIdx) {
    auto* trks = m_tracks ? m_tracks : &m_internalTracks;
    if (trackIdx < 0 || trackIdx >= static_cast<int>(trks->size())) return;

    bool ok = false;
    QString newName = QInputDialog::getText(
        this,
        "Ubah Nama Device",
        "Nama baru untuk device ini:",
        QLineEdit::Normal,
        (*trks)[trackIdx].name,
        &ok
    );
    if (ok && !newName.trimmed().isEmpty()) {
        (*trks)[trackIdx].name = newName.trimmed();
        emit trackNameChanged(trackIdx, newName.trimmed());
        update();
    }
}

void TimelineTracksWidget::duplicateTrack(int trackIdx) {
    auto* trks = m_tracks ? m_tracks : &m_internalTracks;
    if (trackIdx < 0 || trackIdx >= static_cast<int>(trks->size())) return;

    Model::DeviceTrack dup = (*trks)[trackIdx];
    dup.name = QString("%1 Copy").arg(dup.name);
    for (auto& clip : dup.clips) {
        clip.id = QUuid::createUuid().toString(QUuid::WithoutBraces).left(8);
    }
    trks->push_back(dup);
    updateLayout();
    emit trackCountChanged(static_cast<int>(trks->size()));
    emit trackDuplicated(trackIdx);
    emit statusMessageRequested(QString("Device '%1' berhasil diduplikasi.").arg(dup.name));
}

void TimelineTracksWidget::deleteTrack(int trackIdx) {
    auto* trks = m_tracks ? m_tracks : &m_internalTracks;
    if (trackIdx < 0 || trackIdx >= static_cast<int>(trks->size())) return;

    QString name = (*trks)[trackIdx].name;
    trks->erase(trks->begin() + trackIdx);
    m_selectedTrackIdx = std::clamp(trackIdx, 0, static_cast<int>(trks->size()) - 1);
    if (trks->empty()) m_selectedTrackIdx = -1;
    m_selectedClipId.clear();
    updateLayout();
    emit trackCountChanged(static_cast<int>(trks->size()));
    emit trackDeleted(trackIdx);
    emit statusMessageRequested(QString("Device '%1' dihapus.").arg(name));
}

void TimelineTracksWidget::keyPressEvent(QKeyEvent* event) {
    if (m_isFloatingPaste && event->key() == Qt::Key_Escape) {
        cancelFloatingPaste();
        return;
    }

    if (event->key() == Qt::Key_Delete || event->key() == Qt::Key_Backspace) {
        deleteSelectedClip();
    } else if (event->matches(QKeySequence::Copy)) {
        copySelectedClip();
    } else if (event->matches(QKeySequence::Paste)) {
        pasteClipAt(m_playheadSec);
    } else {
        QWidget::keyPressEvent(event);
    }
}

void TimelineTracksWidget::contextMenuEvent(QContextMenuEvent* event) {
    if (m_isFloatingPaste) {
        cancelFloatingPaste();
        return;
    }

    QMenu menu(this);
    menu.setStyleSheet(R"(
        QMenu {
            background-color: #0e1420;
            border: 1px solid #1a2638;
            color: #d8e2f0;
            padding: 4px;
        }
        QMenu::item:selected {
            background-color: #00e5ff;
            color: #050a10;
        }
    )");

    auto* clip = getSelectedClip();
    if (clip) {
        auto* actSplit = menu.addAction("Split Clip at Playhead");
        connect(actSplit, &QAction::triggered, this, [this](){
            splitSelectedClipAt(m_playheadSec);
        });

        auto* actCropL = menu.addAction("Crop Left at Playhead");
        connect(actCropL, &QAction::triggered, this, [this](){
            cropLeftSelectedClipAt(m_playheadSec);
        });

        auto* actCropR = menu.addAction("Crop Right at Playhead");
        connect(actCropR, &QAction::triggered, this, [this](){
            cropRightSelectedClipAt(m_playheadSec);
        });

        menu.addSeparator();

        auto* actCopy = menu.addAction("Copy Clip");
        connect(actCopy, &QAction::triggered, this, &TimelineTracksWidget::copySelectedClip);

        auto* actDup = menu.addAction("Duplicate Clip");
        connect(actDup, &QAction::triggered, this, &TimelineTracksWidget::duplicateSelectedClip);

        menu.addSeparator();

        auto* actDel = menu.addAction("Delete Clip");
        connect(actDel, &QAction::triggered, this, &TimelineTracksWidget::deleteSelectedClip);
    } else {
        auto* actPaste = menu.addAction("Paste Clip");
        connect(actPaste, &QAction::triggered, this, [this](){
            pasteClipAt(m_playheadSec);
        });
    }

    if (!menu.isEmpty()) {
        menu.exec(event->globalPos());
    }
}

// ============================================================================
// Drag & Drop Implementation (1:1 with Python)
// ============================================================================
void TimelineTracksWidget::dragEnterEvent(QDragEnterEvent* event) {
    if (event->mimeData()->hasFormat("application/x-trisuka-asset") ||
        event->mimeData()->hasUrls() ||
        event->mimeData()->hasText()) {
        
        m_dragActive = true;
        
        if (event->mimeData()->hasFormat("application/x-trisuka-asset")) {
            QByteArray data = event->mimeData()->data("application/x-trisuka-asset");
            QJsonDocument doc = QJsonDocument::fromJson(data);
            if (!doc.isNull() && doc.isObject()) {
                QJsonObject obj = doc.object();
                m_dragTitle = obj["title"].toString();
                m_dragAssetType = obj["asset_type"].toString();
                m_dragAssetPath = obj["asset_path"].toString();
                m_dragDuration = obj["duration"].toDouble(5.0);
            }
        } else if (event->mimeData()->hasUrls()) {
            auto urls = event->mimeData()->urls();
            if (!urls.isEmpty()) {
                QString localFile = urls.front().toLocalFile();
                m_dragTitle = QFileInfo(localFile).fileName();
                m_dragAssetPath = localFile;
                QString ext = QFileInfo(localFile).suffix().toLower();
                if (ext == "bin") m_dragAssetType = "animation";
                else if (ext == "mp4" || ext == "avi" || ext == "mov" || ext == "webm" || ext == "gif") m_dragAssetType = "video";
                else m_dragAssetType = "image";
                m_dragDuration = 5.0;
            }
        } else if (event->mimeData()->hasText()) {
            m_dragTitle = event->mimeData()->text();
            m_dragAssetType = "image";
            m_dragAssetPath = "";
            m_dragDuration = 5.0;
        }

        event->acceptProposedAction();
        update();
    }
}

void TimelineTracksWidget::dragMoveEvent(QDragMoveEvent* event) {
    if (event->mimeData()->hasFormat("application/x-trisuka-asset") ||
        event->mimeData()->hasUrls() ||
        event->mimeData()->hasText()) {
        
        m_dragActive = true;
        auto* trks = m_tracks ? m_tracks : &m_internalTracks;
        int maxTracks = static_cast<int>(trks->size());

        double trackHeight = 56.0;
        double spacing = 6.0;
        double y = event->position().y() - 4.0;
        int trackIdx = static_cast<int>(y / (trackHeight + spacing));
        m_dragHoverTrackIdx = std::clamp(trackIdx, 0, std::max(0, maxTracks - 1));

        double rawTime = xToTime(event->position().x());
        double snappedTime = rawTime;
        m_dragIsSnapped = false;
        if (m_magnetEnabled && maxTracks > 0) {
            snappedTime = snapTimeToTargets(rawTime, m_dragHoverTrackIdx, "", 12.0);
            if (std::abs(snappedTime - rawTime) > 1e-4) {
                m_dragIsSnapped = true;
            }
        }
        m_dragHoverTime = snappedTime;

        event->acceptProposedAction();
        update();
    } else {
        event->ignore();
    }
}

void TimelineTracksWidget::dragLeaveEvent(QDragLeaveEvent* event) {
    m_dragActive = false;
    update();
    event->accept();
}

void TimelineTracksWidget::dropEvent(QDropEvent* event) {
    m_dragActive = false;

    // Check if audio file dropped
    if (event->mimeData()->hasUrls()) {
        for (const auto& u : event->mimeData()->urls()) {
            QString path = u.toLocalFile();
            QString lower = path.toLower();
            if (lower.endsWith(".wav") || lower.endsWith(".mp3") || lower.endsWith(".ogg") || lower.endsWith(".flac")) {
                emit audioFileDropped(path);
                event->acceptProposedAction();
                update();
                return;
            }
        }
    }

    auto* trks = m_tracks ? m_tracks : &m_internalTracks;
    if (trks->empty()) {
        addTrack(Model::DeviceTrack("Payung 1", "UMBRELLA", 1352));
        emit deviceTrackAdded("Payung 1", "UMBRELLA");
    }

    if (m_dragTitle.isEmpty() && event->mimeData()->hasFormat("application/x-trisuka-asset")) {
        QByteArray data = event->mimeData()->data("application/x-trisuka-asset");
        QJsonDocument doc = QJsonDocument::fromJson(data);
        if (!doc.isNull() && doc.isObject()) {
            QJsonObject obj = doc.object();
            m_dragTitle = obj["title"].toString();
            m_dragAssetType = obj["asset_type"].toString();
            m_dragAssetPath = obj["asset_path"].toString();
            m_dragDuration = obj["duration"].toDouble(5.0);
        }
    }

    int maxTracks = static_cast<int>(trks->size());
    size_t targetTrackIdx = maxTracks > 0 ? static_cast<size_t>(std::clamp(m_dragHoverTrackIdx, 0, maxTracks - 1)) : 0;

    Model::AssetType aType = Model::AssetType::Image;
    if (m_dragAssetType == "video") aType = Model::AssetType::Video;
    else if (m_dragAssetType == "animation") aType = Model::AssetType::Animation;
    else if (m_dragAssetType == "color" || m_dragAssetType == "procedural") aType = Model::AssetType::Color;
    else if (m_dragAssetType == "text") aType = Model::AssetType::Text;

    double startTime = m_dragHoverTime;
    if (m_magnetEnabled && maxTracks > 0) {
        startTime = snapTimeToTargets(startTime, targetTrackIdx, "", 12.0);
    }

    auto* clip = addClipToTrack(targetTrackIdx, m_dragTitle, aType, startTime, m_dragDuration, m_dragAssetPath);
    if (clip) {
        if (!m_dragAssetPath.isEmpty()) {
            if (aType == Model::AssetType::Video || aType == Model::AssetType::Animation) {
                clip->cachedVideoFrames = Core::MediaLoader::loadVideoFrames(m_dragAssetPath, 300, 52, 33);
            } else {
                clip->baseImage = Core::MediaLoader::loadImage(m_dragAssetPath);
            }
        }
        (*trks)[targetTrackIdx].resolveClipOverlaps(clip->id);
        m_selectedClipId = clip->id;
        m_selectedTrackIdx = static_cast<int>(targetTrackIdx);
        emit clipSelected(clip);
        emit clipModified(*clip);
        emit statusMessageRequested(QString("Materi '%1' berhasil ditaruh di %2").arg(m_dragTitle, (*trks)[targetTrackIdx].name));
    }

    event->acceptProposedAction();
    update();
}

// ============================================================================
// 3. Audio Track Widget with Waveform Visualization
// ============================================================================
AudioTrackWidget::AudioTrackWidget(QWidget* parent) : QWidget(parent) {
    setFixedHeight(56);
    setAcceptDrops(true);
    setFocusPolicy(Qt::StrongFocus);
    setStyleSheet("background-color: #070a10; border-top: 1px solid #121a26;");
}

void AudioTrackWidget::setAudioManager(Core::AudioManager* audioManager) {
    m_audioManager = audioManager;
    if (m_audioManager) {
        connect(m_audioManager, &Core::AudioManager::audioLoaded, this, [this](){
            update();
        });
        connect(m_audioManager, &Core::AudioManager::waveformUpdated, this, [this](){
            update();
        });
    }
}

void AudioTrackWidget::paintEvent(QPaintEvent* event) {
    Q_UNUSED(event);
    QPainter p(this);
    p.setRenderHint(QPainter::Antialiasing, true);

    double w = width();
    double h = height();

    // 1. Left Audio Header
    p.fillRect(QRectF(0, 0, m_headerWidth, h), QColor(10, 15, 24));
    p.setPen(QColor(22, 32, 46));
    p.drawLine(QPointF(m_headerWidth, 0), QPointF(m_headerWidth, h));

    // Vinyl Record Icon
    p.setPen(QPen(QColor(0, 229, 255), 2));
    p.setBrush(QColor(10, 18, 28));
    p.drawEllipse(QRectF(14, 12, 32, 32));
    p.setPen(QColor(0, 229, 255, 120));
    p.drawEllipse(QRectF(19, 17, 22, 22));
    p.drawEllipse(QRectF(23, 21, 14, 14));
    p.setBrush(QColor(0, 229, 255));
    p.drawEllipse(QRectF(28, 26, 4, 4));
    p.setBrush(Qt::NoBrush);

    // Audio Title & Subtitle
    bool hasAud = m_audioManager && m_audioManager->hasAudio();
    QString name = hasAud ? QFileInfo(m_audioManager->filePath()).fileName() : "Audio Track";
    p.setFont(QFont("Inter", 9, QFont::Bold));
    p.setPen(QColor(220, 240, 255));
    p.drawText(56, 25, name);

    p.setFont(QFont("JetBrains Mono", 8));
    p.setPen(QColor(0, 229, 255));
    p.drawText(56, 40, hasAud ? QString("%1s (slip: %2s)").arg(m_audioManager->durationSeconds(), 0, 'f', 1).arg(m_audioManager->audioOffset(), 0, 'f', 2) : "Drop WAV / MP3");

    // 2. Waveform or Drop Box
    if (hasAud && !m_audioManager->waveformPeaks().empty()) {
        double offsetSec = m_audioManager->audioOffset();
        double ax = m_headerWidth + offsetSec * m_pxPerSec;
        double aw = m_audioManager->durationSeconds() * m_pxPerSec;

        p.save();
        p.setClipRect(QRectF(m_headerWidth, 0, std::max(0.0, w - m_headerWidth), h));

        QRectF waveRect(ax, 4, aw, h - 8);
        p.setBrush(QColor(10, 18, 30));
        p.setPen(QPen(QColor(0, 229, 255, 100), 1.0));
        p.drawRoundedRect(waveRect, 4, 4);

        const auto& peaks = m_audioManager->waveformPeaks();
        double midY = h / 2.0;
        double maxAmp = (h - 16.0) / 2.0;
        int pts = static_cast<int>(peaks.size());
        double step = (aw - 8.0) / std::max(1, pts);

        p.setPen(QPen(QColor(0, 229, 255, 220), 1.5));
        for (int i = 0; i < pts; ++i) {
            double x = waveRect.left() + 4.0 + i * step;
            if (x < m_headerWidth || x > w) continue;
            double amp = peaks[i] * maxAmp;
            p.drawLine(QPointF(x, midY - amp), QPointF(x, midY + amp));
        }

        p.restore();
    } else {
        QRectF dropBox(m_headerWidth + 14, 8, std::max(80.0, w - m_headerWidth - 28), h - 16);
        p.setPen(QPen(QColor(0, 120, 235, 120), 1.5, Qt::DashLine));
        p.setBrush(Qt::NoBrush);
        p.drawRoundedRect(dropBox, 6, 6);

        p.setPen(QColor(0, 140, 250));
        p.setFont(QFont("Inter", 9, QFont::Medium));
        p.drawText(dropBox, Qt::AlignCenter, "Klik di sini atau seret file audio (WAV / MP3) / video (MP4)");
    }
}

void AudioTrackWidget::mousePressEvent(QMouseEvent* event) {
    if (event->button() == Qt::LeftButton) {
        emit audioTrackClicked();
        double x = event->position().x();
        if (x < m_headerWidth || (!m_audioManager || !m_audioManager->hasAudio())) {
            emit audioRequested();
            return;
        }

        double ax = m_headerWidth + m_audioManager->audioOffset() * m_pxPerSec;
        double aw = m_audioManager->durationSeconds() * m_pxPerSec;
        if (x >= ax && x <= ax + aw) {
            m_isDraggingAudioSlip = true;
            m_audioSlipStartMouseX = x;
            m_audioSlipStartOffset = m_audioManager->audioOffset();
            setCursor(Qt::SizeAllCursor);
        }
    }
}

void AudioTrackWidget::mouseMoveEvent(QMouseEvent* event) {
    double x = event->position().x();
    if (!m_isDraggingAudioSlip) {
        if (x < m_headerWidth || (!m_audioManager || !m_audioManager->hasAudio())) {
            setCursor(Qt::PointingHandCursor);
        } else {
            double ax = m_headerWidth + m_audioManager->audioOffset() * m_pxPerSec;
            double aw = m_audioManager->durationSeconds() * m_pxPerSec;
            if (x >= ax && x <= ax + aw) {
                setCursor(Qt::SizeHorCursor);
            } else {
                setCursor(Qt::ArrowCursor);
            }
        }
        return;
    }

    if (m_audioManager && m_audioManager->hasAudio()) {
        double deltaPx = x - m_audioSlipStartMouseX;
        double deltaSec = deltaPx / std::max(1.0, m_pxPerSec);
        double newOffset = std::max(0.0, m_audioSlipStartOffset + deltaSec);
        m_audioManager->setAudioOffset(newOffset);
        emit audioOffsetChanged(newOffset);
        update();
    }
}

void AudioTrackWidget::mouseReleaseEvent(QMouseEvent* event) {
    Q_UNUSED(event);
    if (m_isDraggingAudioSlip) {
        m_isDraggingAudioSlip = false;
        unsetCursor();
    }
}

void AudioTrackWidget::contextMenuEvent(QContextMenuEvent* event) {
    if (m_audioManager && m_audioManager->hasAudio()) {
        QMenu menu(this);
        menu.setStyleSheet(R"(
            QMenu {
                background-color: #0e1420;
                border: 1px solid #1a2638;
                color: #d8e2f0;
                padding: 4px;
            }
            QMenu::item:selected {
                background-color: #00e5ff;
                color: #050a10;
            }
        )");

        auto* actReset = menu.addAction("Reset Audio Slip (00:00)");
        connect(actReset, &QAction::triggered, this, [this](){
            if (m_audioManager) {
                m_audioManager->setAudioOffset(0.0);
                emit audioOffsetChanged(0.0);
                update();
            }
        });

        auto* actDetect = menu.addAction("Detect Beat Drops (Auto-Sync Markers)");
        connect(actDetect, &QAction::triggered, this, [this](){
            if (m_audioManager) {
                m_audioManager->detectBeatDrops();
            }
        });

        menu.addSeparator();

        auto* actUnload = menu.addAction("Hapus Audio Track (Del)");
        connect(actUnload, &QAction::triggered, this, [this](){
            if (m_audioManager) {
                m_audioManager->unloadAudio();
                update();
            }
        });

        menu.exec(event->globalPos());
    }
}

void AudioTrackWidget::dragEnterEvent(QDragEnterEvent* event) {
    if (event->mimeData()->hasUrls()) {
        event->acceptProposedAction();
    }
}

void AudioTrackWidget::dropEvent(QDropEvent* event) {
    if (event->mimeData()->hasUrls()) {
        for (const auto& url : event->mimeData()->urls()) {
            QString path = url.toLocalFile();
            QString lower = path.toLower();
            if (lower.endsWith(".wav") || lower.endsWith(".mp3") || lower.endsWith(".mp4") ||
                lower.endsWith(".ogg") || lower.endsWith(".flac")) {
                if (m_audioManager) {
                    m_audioManager->loadAudio(path);
                }
                emit audioFileDropped(path);
                event->acceptProposedAction();
                return;
            }
        }
    }
}

// ============================================================================
// 4. Playhead Overlay Widget (Continuous unbroken neon cyan playhead & cue markers across entire timeline)
// ============================================================================
PlayheadOverlayWidget::PlayheadOverlayWidget(TimelineView* tv, QWidget* parent)
    : QWidget(parent ? parent : tv), m_tv(tv) {
    setAttribute(Qt::WA_TransparentForMouseEvents, true);
    setStyleSheet("background: transparent;");
}

void PlayheadOverlayWidget::paintEvent(QPaintEvent* event) {
    Q_UNUSED(event);
    QPainter p(this);
    p.setRenderHint(QPainter::Antialiasing, true);

    double hw = m_headerWidth;
    double px = hw + m_playheadSec * m_pxPerSec;

    // 1. Blue Cue Markers (Dashed vertical lines down all tracks)
    for (const auto& marker : m_markers) {
        double mx = hw + marker.timeSec * m_pxPerSec;
        if (mx >= hw && mx <= width()) {
            bool isSel = (marker.id == m_selectedMarkerId);
            QColor mColor = isSel ? QColor(0, 229, 255, 230) : QColor(0, 168, 255, 175);
            p.setPen(QPen(mColor, 1.0, Qt::DashDotLine));
            p.drawLine(QPointF(mx, 0), QPointF(mx, height()));
        }
    }

    // 2. Solid unbroken cyan playhead line passing through all tracks and audio
    if (px >= hw && px <= width()) {
        // Glow effect (4px outer glow)
        p.setPen(QPen(QColor(0, 229, 255, 60), 4));
        p.drawLine(QPointF(px, 0), QPointF(px, height()));

        // Core cyan line (2px solid)
        p.setPen(QPen(QColor(0, 229, 255), 2));
        p.drawLine(QPointF(px, 0), QPointF(px, height()));

        // Diamond needle on top of ruler
        QPolygonF needle;
        needle << QPointF(px, 0)
               << QPointF(px + 8, 8)
               << QPointF(px + 5, 17)
               << QPointF(px - 5, 17)
               << QPointF(px - 8, 8);
        p.setBrush(QColor(0, 229, 255));
        p.setPen(Qt::NoPen);
        p.drawPolygon(needle);
    }
}

// ============================================================================
// 5. Main Timeline View
// ============================================================================
TimelineView::TimelineView(QWidget* parent) : QWidget(parent) {
    setupUI();
}

void TimelineView::setupUI() {
    setAcceptDrops(true);
    auto* layout = new QVBoxLayout(this);
    layout->setContentsMargins(0, 0, 0, 0);
    layout->setSpacing(0);

    // 1. Dual-Tier Ruler
    m_ruler = new TimelineRulerWidget(this);
    connect(m_ruler, &TimelineRulerWidget::playheadScrubbed, this, [this](double sec) {
        setPlayhead(sec);
        emit playheadScrubbed(sec);
    });
    layout->addWidget(m_ruler);

    // 2. Tracks Scroll Area
    m_scrollArea = new QScrollArea(this);
    m_scrollArea->setWidgetResizable(true);
    m_scrollArea->setAcceptDrops(true);
    if (m_scrollArea->viewport()) {
        m_scrollArea->viewport()->setAcceptDrops(true);
        m_scrollArea->viewport()->installEventFilter(this);
    }
    m_scrollArea->setStyleSheet("background: transparent; border: none;");

    m_tracksWidget = new TimelineTracksWidget(this);
    connect(m_tracksWidget, &TimelineTracksWidget::clipSelected, this, &TimelineView::clipSelected);
    connect(m_tracksWidget, &TimelineTracksWidget::clipDeselected, this, &TimelineView::clipDeselected);
    connect(m_tracksWidget, &TimelineTracksWidget::clipModified, this, &TimelineView::clipModified);
    connect(m_tracksWidget, &TimelineTracksWidget::statusMessageRequested, this, &TimelineView::statusMessageRequested);
    connect(m_tracksWidget, &TimelineTracksWidget::deviceTrackAdded, this, &TimelineView::deviceTrackAdded);
    connect(m_tracksWidget, &TimelineTracksWidget::trackSelected, this, &TimelineView::trackSelected);
    connect(m_tracksWidget, &TimelineTracksWidget::trackNameChanged, this, &TimelineView::trackNameChanged);
    connect(m_tracksWidget, &TimelineTracksWidget::trackDuplicated, this, &TimelineView::trackDuplicated);
    connect(m_tracksWidget, &TimelineTracksWidget::trackDeleted, this, &TimelineView::trackDeleted);
    connect(m_tracksWidget, &TimelineTracksWidget::trackCountChanged, this, &TimelineView::trackCountChanged);
    connect(m_tracksWidget, &TimelineTracksWidget::audioFileDropped, this, [this](const QString& path){
        if (m_audioTrack) {
            emit audioLoaded(path);
        }
    });

    m_scrollArea->setWidget(m_tracksWidget);
    layout->addWidget(m_scrollArea, 1);

    // 3. Audio Track
    m_audioTrack = new AudioTrackWidget(this);
    connect(m_audioTrack, &AudioTrackWidget::audioRequested, this, &TimelineView::openAudioFileDialog);
    connect(m_audioTrack, &AudioTrackWidget::audioTrackClicked, this, &TimelineView::audioTrackClicked);
    connect(m_audioTrack, &AudioTrackWidget::audioFileDropped, this, [this](const QString& path) {
        emit audioLoaded(path);
    });
    layout->addWidget(m_audioTrack);

    // 4. Playhead Overlay Widget
    m_overlay = new PlayheadOverlayWidget(this, this);
    m_overlay->setGeometry(rect());
    m_overlay->raise();

    connect(m_ruler, &TimelineRulerWidget::markerAdded, this, [this](double, const QString&, const QString&){
        if (m_overlay && m_ruler) {
            m_overlay->setMarkers(m_ruler->markers());
            m_overlay->setSelectedMarkerId(m_ruler->selectedMarkerId());
            m_overlay->update();
        }
    });
    connect(m_ruler, &TimelineRulerWidget::markerDeleted, this, [this](const QString&){
        if (m_overlay && m_ruler) {
            m_overlay->setMarkers(m_ruler->markers());
            m_overlay->setSelectedMarkerId(m_ruler->selectedMarkerId());
            m_overlay->update();
        }
    });
    connect(m_ruler, &TimelineRulerWidget::allMarkersDeleted, this, [this](){
        if (m_overlay && m_ruler) {
            m_overlay->setMarkers(m_ruler->markers());
            m_overlay->setSelectedMarkerId(m_ruler->selectedMarkerId());
            m_overlay->update();
        }
    });
}

void TimelineView::resizeEvent(QResizeEvent* event) {
    QWidget::resizeEvent(event);
    if (m_overlay) {
        m_overlay->setGeometry(rect());
        m_overlay->raise();
    }
}

void TimelineView::setTracks(std::vector<Model::DeviceTrack>* tracks) {
    m_tracksWidget->setTracks(tracks);
}

void TimelineView::setAudioManager(Core::AudioManager* audioMgr) {
    m_audioTrack->setAudioManager(audioMgr);
}

void TimelineView::setPlayhead(double sec) {
    m_playhead = sec;
    m_ruler->setPlayhead(sec);
    m_tracksWidget->setPlayhead(sec);
    m_audioTrack->setPlayhead(sec);
    if (m_overlay) {
        m_overlay->setPlayhead(sec);
        if (m_ruler) {
            m_overlay->setMarkers(m_ruler->markers());
            m_overlay->setSelectedMarkerId(m_ruler->selectedMarkerId());
        }
    }
}

void TimelineView::setRange(double startSec, double endSec) {
    m_ruler->setRange(startSec, endSec);
}

void TimelineView::setMagnetEnabled(bool enabled) {
    m_tracksWidget->setMagnetEnabled(enabled);
}

void TimelineView::setBeatGridEnabled(bool enabled) {
    m_tracksWidget->setBeatGridEnabled(enabled);
}

void TimelineView::zoomIn() {
    m_zoom = std::min(200.0, m_zoom * 1.25);
    m_ruler->setZoom(m_zoom);
    m_tracksWidget->setZoom(m_zoom);
    m_audioTrack->setZoom(m_zoom);
    if (m_overlay) m_overlay->setZoom(m_zoom);
}

void TimelineView::zoomOut() {
    m_zoom = std::max(5.0, m_zoom / 1.25);
    m_ruler->setZoom(m_zoom);
    m_tracksWidget->setZoom(m_zoom);
    m_audioTrack->setZoom(m_zoom);
    if (m_overlay) m_overlay->setZoom(m_zoom);
}

void TimelineView::splitSelectedClip() {
    m_tracksWidget->splitSelectedClipAt(m_playhead);
}

void TimelineView::cropLeftSelectedClip() {
    m_tracksWidget->cropLeftSelectedClipAt(m_playhead);
}

void TimelineView::cropRightSelectedClip() {
    m_tracksWidget->cropRightSelectedClipAt(m_playhead);
}

void TimelineView::copySelectedClip() {
    auto* clip = m_tracksWidget->getSelectedClip();
    if (clip) {
        m_clipboardClip = *clip;
        m_hasClipboard = true;
        m_tracksWidget->copySelectedClip();
        emit statusMessageRequested(QString("Disalin klip '%1' ke clipboard").arg(clip->title));
    }
}

void TimelineView::pasteClipAtPlayhead() {
    if (m_hasClipboard) {
        m_tracksWidget->startFloatingPaste(m_clipboardClip);
    } else {
        m_tracksWidget->pasteClipAt(m_playhead);
    }
}

void TimelineView::startFloatingPaste(const Model::TimelineClip& clip) {
    m_tracksWidget->startFloatingPaste(clip);
}

void TimelineView::cancelFloatingPaste() {
    m_tracksWidget->cancelFloatingPaste();
}

void TimelineView::addDeviceTrack(const QString& name, const QString& type) {
    Model::DeviceTrack trk(name, type, (type == "UMBRELLA" ? 1352 : 58));
    m_tracksWidget->addTrack(trk);
    emit deviceTrackAdded(name, type);
    update();
}

void TimelineView::addClipAtPlayhead(const QString& title, Model::AssetType type, const QString& path) {
    m_tracksWidget->addClipToTrack(0, title, type, m_playhead, 5.0, path);
    update();
}

void TimelineView::deleteSelectedClip() {
    m_tracksWidget->deleteSelectedClip();
}

void TimelineView::openAudioFileDialog() {
    QString file = QFileDialog::getOpenFileName(
        this,
        "Import Audio Track",
        "",
        "Audio Files (*.wav *.mp3 *.ogg *.flac *.mp4);;All Files (*.*)"
    );
    if (!file.isEmpty()) {
        emit audioLoaded(file);
    }
}

void TimelineView::duplicateSelectedClip() {
    m_tracksWidget->duplicateSelectedClip();
}

bool TimelineView::eventFilter(QObject* watched, QEvent* event) {
    if (m_scrollArea && watched == m_scrollArea->viewport()) {
        if (event->type() == QEvent::DragEnter) {
            auto* e = static_cast<QDragEnterEvent*>(event);
            m_tracksWidget->dragEnterEvent(e);
            return e->isAccepted();
        } else if (event->type() == QEvent::DragMove) {
            auto* e = static_cast<QDragMoveEvent*>(event);
            QPoint posInTracks = m_tracksWidget->mapFromGlobal(m_scrollArea->viewport()->mapToGlobal(e->position().toPoint()));
            QDragMoveEvent mapped(posInTracks, e->possibleActions(), e->mimeData(), e->buttons(), e->modifiers());
            m_tracksWidget->dragMoveEvent(&mapped);
            if (mapped.isAccepted()) e->accept();
            return mapped.isAccepted();
        } else if (event->type() == QEvent::DragLeave) {
            auto* e = static_cast<QDragLeaveEvent*>(event);
            m_tracksWidget->dragLeaveEvent(e);
            return true;
        } else if (event->type() == QEvent::Drop) {
            auto* e = static_cast<QDropEvent*>(event);
            QPoint posInTracks = m_tracksWidget->mapFromGlobal(m_scrollArea->viewport()->mapToGlobal(e->position().toPoint()));
            QDropEvent mapped(posInTracks, e->possibleActions(), e->mimeData(), e->buttons(), e->modifiers());
            m_tracksWidget->dropEvent(&mapped);
            if (mapped.isAccepted()) e->accept();
            return mapped.isAccepted();
        }
    }
    return QWidget::eventFilter(watched, event);
}

void TimelineView::dragEnterEvent(QDragEnterEvent* event) {
    if (m_tracksWidget) {
        m_tracksWidget->dragEnterEvent(event);
    }
}

void TimelineView::dragMoveEvent(QDragMoveEvent* event) {
    if (m_tracksWidget) {
        QPoint posInTracks = m_tracksWidget->mapFromGlobal(mapToGlobal(event->position().toPoint()));
        QDragMoveEvent mapped(posInTracks, event->possibleActions(), event->mimeData(), event->buttons(), event->modifiers());
        m_tracksWidget->dragMoveEvent(&mapped);
        if (mapped.isAccepted()) event->accept();
    }
}

void TimelineView::dragLeaveEvent(QDragLeaveEvent* event) {
    if (m_tracksWidget) {
        m_tracksWidget->dragLeaveEvent(event);
    }
}

void TimelineView::dropEvent(QDropEvent* event) {
    if (m_tracksWidget) {
        QPoint posInTracks = m_tracksWidget->mapFromGlobal(mapToGlobal(event->position().toPoint()));
        QDropEvent mapped(posInTracks, event->possibleActions(), event->mimeData(), event->buttons(), event->modifiers());
        m_tracksWidget->dropEvent(&mapped);
        if (mapped.isAccepted()) event->accept();
    }
}

void TimelineView::paintEvent(QPaintEvent* event) {
    Q_UNUSED(event);
}

void TimelineView::selectAllClips() {
    if (m_tracksWidget) {
        m_tracksWidget->selectAllClips();
    }
}

void TimelineView::autoSyncClipsToBeats(const std::vector<double>& beatDrops) {
    if (m_tracksWidget) {
        m_tracksWidget->autoSyncClipsToBeats(beatDrops);
    }
}

void TimelineView::addMarkerAtPlayhead() {
    if (m_ruler) {
        int count = static_cast<int>(m_ruler->markers().size()) + 1;
        m_ruler->addMarker(m_playhead, QString("Cue %1").arg(count), "#00a8ff");
        if (m_overlay) {
            m_overlay->setMarkers(m_ruler->markers());
            m_overlay->setSelectedMarkerId(m_ruler->selectedMarkerId());
            m_overlay->update();
        }
        emit statusMessageRequested(QString("Marker Cue %1 ditambahkan pada %2s").arg(count).arg(m_playhead, 0, 'f', 2));
    }
}

void TimelineView::deleteSelectedMarker() {
    if (m_ruler) {
        m_ruler->deleteSelectedMarker();
        if (m_overlay) {
            m_overlay->setMarkers(m_ruler->markers());
            m_overlay->setSelectedMarkerId(m_ruler->selectedMarkerId());
            m_overlay->update();
        }
        emit statusMessageRequested("Marker dihapus");
    }
}

int TimelineView::selectedTrackIndex() const {
    return m_tracksWidget ? m_tracksWidget->selectedTrackIndex() : -1;
}

void TimelineView::duplicateActiveTrack() {
    if (m_tracksWidget) {
        int idx = m_tracksWidget->selectedTrackIndex();
        if (idx >= 0) m_tracksWidget->duplicateTrack(idx);
    }
}

void TimelineView::deleteActiveTrack() {
    if (m_tracksWidget) {
        int idx = m_tracksWidget->selectedTrackIndex();
        if (idx >= 0) m_tracksWidget->deleteTrack(idx);
    }
}

void TimelineView::promptRenameActiveTrack() {
    if (m_tracksWidget) {
        int idx = m_tracksWidget->selectedTrackIndex();
        if (idx >= 0) m_tracksWidget->promptRenameTrack(idx);
    }
}

} // namespace Trisuka::UI
