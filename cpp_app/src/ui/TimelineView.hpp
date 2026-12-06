#pragma once

#include <QWidget>
#include <QScrollArea>
#include <QLabel>
#include <QString>
#include <QPixmap>
#include <QPoint>
#include <vector>
#include "../model/DeviceTrack.hpp"
#include "../core/AudioManager.hpp"
#include "../core/ProjectSerializer.hpp"

namespace Trisuka::UI {

// 1. Dual-Tier Ruler with Range Slider, Markers & Scrubbing Playhead
class TimelineRulerWidget : public QWidget {
    Q_OBJECT
public:
    explicit TimelineRulerWidget(QWidget* parent = nullptr);

    void setZoom(double pxPerSec) { m_pxPerSec = pxPerSec; update(); }
    void setPlayhead(double sec) { m_playheadSec = sec; update(); }
    void setRange(double startSec, double endSec) { m_startRange = startSec; m_endRange = endSec; update(); }
    double headerWidth() const { return m_headerWidth; }
    double pixelsPerSecond() const { return m_pxPerSec; }

    double timeToX(double sec) const { return m_headerWidth + sec * m_pxPerSec; }
    double xToTime(double x) const { return std::max(0.0, (x - m_headerWidth) / m_pxPerSec); }

    // Markers API
    void setMarkers(const std::vector<Core::MarkerModel>& markers) { m_markers = markers; update(); }
    const std::vector<Core::MarkerModel>& markers() const { return m_markers; }
    void addMarker(double sec, const QString& label = "Cue", const QString& color = "#00a8ff");
    void deleteMarker(const QString& id);
    void clearAllMarkers();

    QString selectedMarkerId() const { return m_selectedMarkerId; }
    void setSelectedMarkerId(const QString& id) { m_selectedMarkerId = id; update(); }
    void deleteSelectedMarker();
    void setMagnetEnabled(bool en) { m_magnetEnabled = en; }
    bool isMagnetEnabled() const { return m_magnetEnabled; }
    void setSnapTargets(const std::vector<double>& targets) { m_snapTargets = targets; }

signals:
    void playheadScrubbed(double sec);
    void rangeChanged(double startSec, double endSec);
    void markerAdded(double sec, const QString& label, const QString& color);
    void markerDeleted(const QString& id);
    void allMarkersDeleted();

protected:
    void paintEvent(QPaintEvent* event) override;
    void mousePressEvent(QMouseEvent* event) override;
    void mouseMoveEvent(QMouseEvent* event) override;
    void mouseReleaseEvent(QMouseEvent* event) override;
    void contextMenuEvent(QContextMenuEvent* event) override;

private:
    double m_headerWidth = 180.0;
    double m_pxPerSec = 40.0;
    double m_playheadSec = 0.0;
    double m_startRange = 0.0;
    double m_endRange = 30.0;

    bool m_isScrubbing = false;
    bool m_isDraggingStartHandle = false;
    bool m_isDraggingEndHandle = false;
    bool m_magnetEnabled = true;

    QString m_selectedMarkerId;
    std::vector<double> m_snapTargets;
    std::vector<Core::MarkerModel> m_markers;
};

// 2. Interactive Tracks Widget (Clip Selection, Move, Resize Handles, Magnet Snapping, Floating Placement, Drag & Drop, Filmstrip Thumbnails, Rubberband Multi-Select)
class TimelineTracksWidget : public QWidget {
    Q_OBJECT
public:
    explicit TimelineTracksWidget(QWidget* parent = nullptr);

    void setZoom(double pxPerSec) { m_pxPerSec = pxPerSec; update(); }
    void setPlayhead(double sec) { m_playheadSec = sec; update(); }
    void setTracks(std::vector<Model::DeviceTrack>* tracks) { m_tracks = tracks; updateLayout(); }
    void setMagnetEnabled(bool enabled) { m_magnetEnabled = enabled; }
    void setBeatGridEnabled(bool enabled) { m_beatGridEnabled = enabled; update(); }

    void addTrack(const Model::DeviceTrack& track);
    Model::TimelineClip* addClipToTrack(size_t trackIdx, const QString& title, Model::AssetType type, double startTime, double duration = 5.0, const QString& path = "");

    Model::TimelineClip* getSelectedClip();
    void selectAllClips();
    void deleteSelectedClip();
    void splitSelectedClipAt(double timeSec);
    void cropLeftSelectedClipAt(double timeSec);
    void cropRightSelectedClipAt(double timeSec);
    void duplicateSelectedClip();
    void copySelectedClip();
    void pasteClipAt(double timeSec);

    // Auto-sync clips to music beat drops
    void autoSyncClipsToBeats(const std::vector<double>& beatDrops);

    // Floating Placement (1:1 with Python start_floating_paste)
    void startFloatingPaste(const Model::TimelineClip& clip);
    void cancelFloatingPaste();
    void executeFloatingDurationCommit();
    bool isFloatingPaste() const { return m_isFloatingPaste; }

    // Filmstrip Thumbnail Generator & Cache
    static QPixmap getClipThumbnail(const Model::TimelineClip& clip);
    static void cacheThumbnail(const QString& key, const QPixmap& pix);

    int selectedTrackIndex() const { return m_selectedTrackIdx; }
    void setSelectedTrackIndex(int idx) { m_selectedTrackIdx = idx; update(); }
    void promptRenameTrack(int trackIdx);
    void duplicateTrack(int trackIdx);
    void deleteTrack(int trackIdx);

    double xToTime(double x) const { return std::max(0.0, (x - m_headerWidth) / m_pxPerSec); }
    double timeToX(double sec) const { return m_headerWidth + sec * m_pxPerSec; }

    // Drag & Drop
    void dragEnterEvent(QDragEnterEvent* event) override;
    void dragMoveEvent(QDragMoveEvent* event) override;
    void dragLeaveEvent(QDragLeaveEvent* event) override;
    void dropEvent(QDropEvent* event) override;

signals:
    void clipSelected(Model::TimelineClip* clip);
    void clipDeselected();
    void clipModified(const Model::TimelineClip& clip);
    void trackSelected(int trackIdx);
    void trackNameChanged(int trackIdx, const QString& newName);
    void trackDuplicated(int trackIdx);
    void trackDeleted(int trackIdx);
    void trackCountChanged(int count);
    void deviceTrackAdded(const QString& name, const QString& type);
    void statusMessageRequested(const QString& msg);
    void audioFileDropped(const QString& filePath);

protected:
    void paintEvent(QPaintEvent* event) override;
    void mousePressEvent(QMouseEvent* event) override;
    void mouseDoubleClickEvent(QMouseEvent* event) override;
    void mouseMoveEvent(QMouseEvent* event) override;
    void mouseReleaseEvent(QMouseEvent* event) override;
    void keyPressEvent(QKeyEvent* event) override;
    void contextMenuEvent(QContextMenuEvent* event) override;

private:
    enum class DragMode { None, MoveClip, ResizeLeft, ResizeRight };
    enum class FloatingPhase { Position, Duration };

    double snapTimeToTargets(double targetTime, size_t trackIdx, const QString& excludeClipId, double snapPx = 10.0);
    void updateLayout();

    double m_headerWidth = 180.0;
    double m_pxPerSec = 40.0;
    double m_playheadSec = 0.0;
    bool m_magnetEnabled = true;
    bool m_beatGridEnabled = false;

    std::vector<Model::DeviceTrack>* m_tracks = nullptr;
    std::vector<Model::DeviceTrack> m_internalTracks;

    QString m_selectedClipId;
    int m_selectedTrackIdx = -1;
    std::vector<QString> m_multiSelectedClipIds;

    DragMode m_dragMode = DragMode::None;
    QPointF m_dragStartPos;
    double m_clipOriginalStartTime = 0.0;
    double m_clipOriginalDuration = 0.0;
    double m_snapGuideX = -1.0;

    // Rubberband Marquee Selection State
    bool m_isRubberbanding = false;
    QPoint m_rubberbandStart;
    QPoint m_rubberbandCurrent;
    void startRubberband(const QPoint& pt);
    void updateRubberband(const QPoint& pt);
    void finishRubberband();

    // Floating Placement State
    bool m_isFloatingPaste = false;
    FloatingPhase m_floatingPhase = FloatingPhase::Position;
    Model::TimelineClip m_floatingClip;
    double m_floatingStartTime = 0.0;
    double m_floatingDuration = 5.0;
    int m_floatingTargetTrackIdx = 0;
    QPoint m_floatingMousePos;
    bool m_floatingPressActive = false;
    QPoint m_floatingPressStartPos;

    // Drag & Drop Hover State
    bool m_dragActive = false;
    int m_dragHoverTrackIdx = 0;
    double m_dragHoverTime = 0.0;
    QString m_dragTitle;
    QString m_dragAssetType;
    QString m_dragAssetPath;
    double m_dragDuration = 5.0;
    bool m_dragIsSnapped = false;

    QLabel* m_lblEmpty = nullptr;
};

// 3. Audio Track Widget with Waveform Visualization & Audio Offset Slip
class AudioTrackWidget : public QWidget {
    Q_OBJECT
public:
    explicit AudioTrackWidget(QWidget* parent = nullptr);

    void setAudioManager(Core::AudioManager* audioManager);
    void setPlayhead(double sec) { m_playheadSec = sec; update(); }
    void setZoom(double pxPerSec) { m_pxPerSec = pxPerSec; update(); }

signals:
    void audioRequested();
    void audioFileDropped(const QString& filePath);
    void audioOffsetChanged(double offsetSec);
    void audioTrackClicked();

protected:
    void paintEvent(QPaintEvent* event) override;
    void mousePressEvent(QMouseEvent* event) override;
    void mouseMoveEvent(QMouseEvent* event) override;
    void mouseReleaseEvent(QMouseEvent* event) override;
    void contextMenuEvent(QContextMenuEvent* event) override;
    void dragEnterEvent(QDragEnterEvent* event) override;
    void dropEvent(QDropEvent* event) override;

private:
    double m_headerWidth = 180.0;
    double m_pxPerSec = 40.0;
    double m_playheadSec = 0.0;
    Core::AudioManager* m_audioManager = nullptr;

    bool m_isDraggingAudioSlip = false;
    double m_audioSlipStartMouseX = 0.0;
    double m_audioSlipStartOffset = 0.0;
};

// 4. Playhead Overlay Widget (Continuous unbroken neon cyan playhead & cue markers across entire timeline)
class TimelineView;
class PlayheadOverlayWidget : public QWidget {
    Q_OBJECT
public:
    explicit PlayheadOverlayWidget(TimelineView* tv, QWidget* parent = nullptr);

    void setPlayhead(double sec) { m_playheadSec = sec; update(); }
    void setZoom(double pxPerSec) { m_pxPerSec = pxPerSec; update(); }
    void setHeaderWidth(double hw) { m_headerWidth = hw; update(); }
    void setMarkers(const std::vector<Core::MarkerModel>& markers) { m_markers = markers; update(); }
    void setSelectedMarkerId(const QString& id) { m_selectedMarkerId = id; update(); }
    void setBeatGridEnabled(bool en) { m_beatGridEnabled = en; update(); }

protected:
    void paintEvent(QPaintEvent* event) override;

private:
    TimelineView* m_tv = nullptr;
    double m_playheadSec = 0.0;
    double m_pxPerSec = 40.0;
    double m_headerWidth = 180.0;
    bool m_beatGridEnabled = false;
    QString m_selectedMarkerId;
    std::vector<Core::MarkerModel> m_markers;
};

// 5. Main Timeline View
class TimelineView : public QWidget {
    Q_OBJECT
public:
    explicit TimelineView(QWidget* parent = nullptr);

    void setTracks(std::vector<Model::DeviceTrack>* tracks);
    void setAudioManager(Core::AudioManager* audioMgr);
    void setPlayhead(double sec);
    void setRange(double startSec, double endSec);
    void setMagnetEnabled(bool enabled);
    void setBeatGridEnabled(bool enabled);

    TimelineRulerWidget* ruler() const { return m_ruler; }
    TimelineTracksWidget* tracksWidget() const { return m_tracksWidget; }
    AudioTrackWidget* audioTrackWidget() const { return m_audioTrack; }
    PlayheadOverlayWidget* overlay() const { return m_overlay; }

    double playhead() const { return m_playhead; }
    void selectAllClips();
    void splitSelectedClip();
    void cropLeftSelectedClip();
    void cropRightSelectedClip();
    void copySelectedClip();
    void pasteClipAtPlayhead();
    void duplicateSelectedClip();

    void startFloatingPaste(const Model::TimelineClip& clip);
    void cancelFloatingPaste();

    // Auto-sync clips to beat drops
    void autoSyncClipsToBeats(const std::vector<double>& beatDrops);

    // Markers & Tracks
    void addMarkerAtPlayhead();
    void deleteSelectedMarker();
    int selectedTrackIndex() const;
    void duplicateActiveTrack();
    void deleteActiveTrack();
    void promptRenameActiveTrack();

public slots:
    void zoomIn();
    void zoomOut();
    void addDeviceTrack(const QString& name, const QString& type);
    void addClipAtPlayhead(const QString& title, Model::AssetType type, const QString& path = "");
    void openAudioFileDialog();
    void deleteSelectedClip();

signals:
    void playheadScrubbed(double sec);
    void clipSelected(Model::TimelineClip* clip);
    void clipDeselected();
    void clipModified(const Model::TimelineClip& clip);
    void trackSelected(int trackIdx);
    void trackNameChanged(int trackIdx, const QString& newName);
    void trackDuplicated(int trackIdx);
    void trackDeleted(int trackIdx);
    void trackCountChanged(int count);
    void audioLoaded(const QString& path);
    void audioTrackClicked();
    void deviceTrackAdded(const QString& name, const QString& type);
    void statusMessageRequested(const QString& msg);

protected:
    void paintEvent(QPaintEvent* event) override;
    void resizeEvent(QResizeEvent* event) override;
    bool eventFilter(QObject* watched, QEvent* event) override;
    void dragEnterEvent(QDragEnterEvent* event) override;
    void dragMoveEvent(QDragMoveEvent* event) override;
    void dragLeaveEvent(QDragLeaveEvent* event) override;
    void dropEvent(QDropEvent* event) override;

private:
    void setupUI();

    TimelineRulerWidget* m_ruler = nullptr;
    QScrollArea* m_scrollArea = nullptr;
    TimelineTracksWidget* m_tracksWidget = nullptr;
    AudioTrackWidget* m_audioTrack = nullptr;
    PlayheadOverlayWidget* m_overlay = nullptr;

    double m_zoom = 40.0; // px per second
    double m_playhead = 0.0;

    Model::TimelineClip m_clipboardClip;
    bool m_hasClipboard = false;
};

} // namespace Trisuka::UI
