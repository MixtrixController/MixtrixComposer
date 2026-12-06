#pragma once

#include <QFrame>
#include <QStackedWidget>
#include <QLabel>
#include <QLineEdit>
#include <QCheckBox>
#include <QSlider>
#include <QSpinBox>
#include <QPushButton>
#include <QComboBox>
#include "../model/TimelineClip.hpp"

namespace Trisuka::UI {

class InspectorPanel : public QFrame {
    Q_OBJECT
public:
    explicit InspectorPanel(QWidget* parent = nullptr);

    void setSelectedClip(Model::TimelineClip* clip);
    void clearSelection();

    // Track Settings (Page 0)
    void setTrack(const QString& trackName, const QString& deviceType, int clipCount);

    // Audio & Video State (Page 2)
    void setAudioVideoState(const QString& audioPath, double audioDur, float audioVol, bool audioMuted,
                            const QString& videoPath, double videoDur, float videoVol, bool videoMuted, bool videoVisible);
    void setVideoPreviewChecked(bool checked);

signals:
    void clipModified(const Model::TimelineClip& clip);
    void deleteSelectedClipRequested();

    // Audio / Video Signals
    void audioVolumeChanged(float vol);
    void audioMuteToggled(bool muted);
    void videoVolumeChanged(float vol);
    void videoMuteToggled(bool muted);
    void videoPreviewToggled(bool visible);
    void requestLoadAudio();
    void requestUnloadAudio();
    void requestLoadVideo();
    void requestUnloadVideo();
    void autoSyncBeatsRequested();
    void trackNameChanged(const QString& name);

private:
    void setupUI();
    void updateUIFromClip();
    void buildAudioVideoPage();

    QStackedWidget* m_stack = nullptr;

    // --- Page 0: Empty State & Track Settings ---
    QWidget* m_pageEmpty = nullptr;
    QLabel* m_lblEmpty = nullptr;
    QFrame* m_cardTrackSettings = nullptr;
    QLineEdit* m_editTrackName = nullptr;
    QLabel* m_lblTrackDev = nullptr;
    QLabel* m_lblTrackClips = nullptr;

    // --- Page 1: Clip Inspector ---
    QWidget* m_pageClip = nullptr;
    QLineEdit* m_editTitle = nullptr;
    QLabel* m_lblType = nullptr;
    QLabel* m_lblDuration = nullptr;

    // Transformations
    QCheckBox* m_chkFlipH = nullptr;
    QCheckBox* m_chkFlipV = nullptr;
    QSpinBox* m_spinRotation = nullptr;

    // Adjustments
    QSlider* m_sliderBrightness = nullptr;
    QLabel* m_lblBrightnessVal = nullptr;

    QSlider* m_sliderGamma = nullptr;
    QLabel* m_lblGammaVal = nullptr;

    QSlider* m_sliderSpeed = nullptr;
    QLabel* m_lblSpeedVal = nullptr;

    // Sizing & Repeat Accordion
    QPushButton* m_btnToggleSizing = nullptr;
    QFrame* m_frameSizing = nullptr;
    QSpinBox* m_spinRepeats = nullptr;
    QSlider* m_sliderScaleAll = nullptr;
    QSpinBox* m_spinScaleAll = nullptr;
    QSlider* m_sliderScaleX = nullptr;
    QSpinBox* m_spinScaleX = nullptr;
    QSlider* m_sliderScaleY = nullptr;
    QSpinBox* m_spinScaleY = nullptr;
    QSpinBox* m_spinRepeatV = nullptr;
    QSlider* m_sliderOffsetX = nullptr;
    QSlider* m_sliderOffsetY = nullptr;
    QSlider* m_sliderSpacing = nullptr;
    QSlider* m_sliderPovStretch = nullptr;

    // Duo-Tone Accordion
    QPushButton* m_btnToggleDuoTone = nullptr;
    QFrame* m_frameDuoTone = nullptr;
    QCheckBox* m_chkRecolorEnabled = nullptr;
    QPushButton* m_btnColor1 = nullptr;
    QPushButton* m_btnColor2 = nullptr;

    // Text Overlay Accordion
    QPushButton* m_btnToggleText = nullptr;
    QFrame* m_frameText = nullptr;
    QLineEdit* m_editTextContent = nullptr;
    QSlider* m_sliderTextSize = nullptr;
    QPushButton* m_btnTextColor = nullptr;
    QComboBox* m_comboTextAnimMode = nullptr;
    QSlider* m_sliderTextRingRow = nullptr;
    QComboBox* m_comboTextBgMode = nullptr;
    QPushButton* m_btnTextBgColor = nullptr;

    // --- Page 2: Audio & Video Inspector ---
    QWidget* m_pageAudioVideo = nullptr;
    QLabel* m_lblAudioStatus = nullptr;
    QPushButton* m_btnLoadAudio = nullptr;
    QPushButton* m_btnUnloadAudio = nullptr;
    QSlider* m_sliderAudioVol = nullptr;
    QLabel* m_lblAudioVolVal = nullptr;
    QCheckBox* m_chkAudioMute = nullptr;

    QLabel* m_lblVideoStatus = nullptr;
    QPushButton* m_btnLoadVideo = nullptr;
    QPushButton* m_btnUnloadVideo = nullptr;
    QSlider* m_sliderVideoVol = nullptr;
    QLabel* m_lblVideoVolVal = nullptr;
    QCheckBox* m_chkVideoMute = nullptr;
    QCheckBox* m_chkVideoPanel = nullptr;

    QPushButton* m_btnSyncBeats = nullptr;

    Model::TimelineClip* m_currentClip = nullptr;
    bool m_isUpdatingUI = false;
};

} // namespace Trisuka::UI
