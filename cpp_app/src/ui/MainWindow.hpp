#pragma once
#include <QMainWindow>
#include <QSplitter>
#include <QTimer>
#include <QSet>
#include <QSettings>
#include <vector>
#include "TopMenuBar.hpp"
#include "AssetLibraryPanel.hpp"
#include "InspectorPanel.hpp"
#include "LEDSimulatorPanel.hpp"
#include "VideoPreviewPanel.hpp"
#include "TimelineToolbar.hpp"
#include "TimelineView.hpp"
#include "CustomStatusBar.hpp"
#include "../model/DeviceTrack.hpp"
#include "../core/PlaybackEngine.hpp"
#include "../core/AudioManager.hpp"

namespace Trisuka::Test {
class SystemAuditRunner;
}

namespace Trisuka::UI {

class CyberToastNotification;
class GlobalShortcutFilter;

class MainWindow : public QMainWindow {
    Q_OBJECT
    friend class Trisuka::Test::SystemAuditRunner;
    friend class GlobalShortcutFilter;
public:
    explicit MainWindow(QWidget* parent = nullptr);
    ~MainWindow() override;

    void renderCurrentFrame();
    Core::PlaybackEngine* playbackEngine() const { return m_playbackEngine; }
    LEDSimulatorPanel* simulator() const { return m_simulator; }
    VideoPreviewPanel* videoPanel() const { return m_videoPanel; }
    TimelineView* timelineView() const { return m_timelineView; }
    AssetLibraryPanel* assetLibrary() const { return m_assetLibrary; }

public slots:
    void openDevicesDialog();
    void openRenderDialog();
    void openGroupChaserDialog();
    void openVideoPreviewDialog(const QString& videoPath);
    void onVideoPreviewToggled(bool visible);
    void onAudioTrackSelected();
    void onNewProject();
    void onOpenProject();
    void onOpenRecentProject(const QString& filePath);
    void onOpenAutosaveProject(const QString& filePath);
    void onSaveProject();
    void onSaveAsProject();
    void onExportBundle();
    void onAutoSave();
    void onAutoSyncBeats();
    void onSelectAllClips();
    void onAddDevice(const QString& name, const QString& type);
    void onAssetDoubleClicked(const QString& title, const QString& type, const QString& path = "");

private slots:
    void onPlay();
    void onPause();
    void onStop();
    void onPlayheadScrubbed(double sec);
    void onAssetSelected(const QString& title, const QString& type, const QString& filePath = "");
    void onClipSelected(Model::TimelineClip* clip);
    void onClipModified(const Model::TimelineClip& clip);
    void showToast(const QString& title, const QString& msg);
    void pollUsbDevices();
    void onPlayBankRequested(const QString& targetCode);
    void openHelpFeaturesDialog();
    void openHelpAboutDialog();
    void openCustomMappingDialog();
    void onFileAssociationRequested();
    void onDuplicateTrackRequested();
    void onSplitClipAtPlayhead();
    void onCropLeftRequested();
    void onCropRightRequested();
    void onCopyRequested();
    void onPasteRequested();

    // Video & Audio Integration
    void onAudioVolumeChanged(float vol);
    void onAudioMuteToggled(bool muted);
    void onVideoVolumeChanged(float vol);
    void onVideoMuteToggled(bool muted);
    void onLoadAudioRequested();
    void onUnloadAudioRequested();
    void onLoadVideoRequested();
    void onUnloadVideoRequested();
    void onVideoLoaded(const QString& path, double duration);

protected:
    void resizeEvent(QResizeEvent* event) override;

private:
    void initUI();
    void setupShortcuts();
    void addRecentProject(const QString& path);
    void refreshAutosaveMenu();

    TopMenuBar* m_topMenu = nullptr;
    QSplitter* m_mainHSplitter = nullptr;
    QSplitter* m_leftVSplitter = nullptr;
    QSplitter* m_rightVSplitter = nullptr;
    QSplitter* m_topPreviewSplitter = nullptr;

    AssetLibraryPanel* m_assetLibrary = nullptr;
    InspectorPanel* m_inspector = nullptr;
    LEDSimulatorPanel* m_simulator = nullptr;
    VideoPreviewPanel* m_videoPanel = nullptr;

    TimelineToolbar* m_timelineToolbar = nullptr;
    TimelineView* m_timelineView = nullptr;
    CustomStatusBar* m_statusBar = nullptr;

    Core::PlaybackEngine* m_playbackEngine = nullptr;
    Core::AudioManager* m_audioManager = nullptr;
    std::vector<Model::DeviceTrack> m_tracks;

    double m_videoVolume = 1.0;
    bool m_videoMuted = false;

    CyberToastNotification* m_toast = nullptr;
    QTimer* m_autosaveTimer = nullptr;
    QTimer* m_usbPollTimer = nullptr;
    QTimer* m_animPreviewTimer = nullptr;
    std::vector<QImage> m_previewFrames;
    size_t m_previewFrameIdx = 0;
    QSet<QString> m_lastDetectedPorts;
    QString m_activePort;
    QList<int> m_activeBankCounts;
    QString m_currentProjectPath;
    QSettings m_settings;
};

} // namespace Trisuka::UI
