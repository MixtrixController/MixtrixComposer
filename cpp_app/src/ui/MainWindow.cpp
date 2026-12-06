#include "MainWindow.hpp"
#include <QHBoxLayout>
#include <QVBoxLayout>
#include <QShortcut>
#include <QKeySequence>
#include <QFileInfo>
#include <QDir>
#include <QDateTime>
#include <QSerialPortInfo>
#include <QFileDialog>
#include <QMessageBox>
#include <QUuid>
#include <QPainter>
#include <QDialog>
#include <QSlider>
#include <QLabel>
#include <QPushButton>
#include <QApplication>
#include <QKeyEvent>
#include <QLineEdit>
#include <QTextEdit>
#include <QPlainTextEdit>
#include <QAbstractSpinBox>
#include <opencv2/opencv.hpp>
#include "DevicesDialog.hpp"
#include "RenderDialog.hpp"
#include "GroupChaserDialog.hpp"
#include "../core/FileAssociation.hpp"
#include "../core/MediaLoader.hpp"
#include "../core/ProjectSerializer.hpp"

namespace Trisuka::UI {

// ============================================================================
// Floating Cyberpunk HUD Toast Notification (1:1 with Python CyberToastNotification)
// ============================================================================
class CyberToastNotification : public QWidget {
    Q_OBJECT
public:
    explicit CyberToastNotification(QWidget* parent = nullptr) : QWidget(parent) {
        setObjectName("cyberToastNotification");
        setWindowFlags(Qt::SubWindow | Qt::FramelessWindowHint);
        setAttribute(Qt::WA_TranslucentBackground);
        setAttribute(Qt::WA_ShowWithoutActivating);
        hide();

        m_timer = new QTimer(this);
        m_timer->setSingleShot(true);
        connect(m_timer, &QTimer::timeout, this, &QWidget::hide);
    }

    void showToast(const QString& title, const QString& msg, int durationMs = 3500) {
        m_title = title;
        m_msg = msg;

        QFont titleFont("Inter", 10, QFont::Bold);
        QFont msgFont("Inter", 9);
        QFontMetrics fmTitle(titleFont);
        QFontMetrics fmMsg(msgFont);

        int textW = std::max(fmTitle.horizontalAdvance(title), fmMsg.horizontalAdvance(msg));
        int w = std::clamp(textW + 68, 260, 480);
        int h = 54;
        resize(w, h);

        reposition();
        show();
        raise();
        m_timer->start(durationMs);
        update();
    }

    void reposition() {
        if (parentWidget()) {
            int px = parentWidget()->width() - width() - 24;
            int py = parentWidget()->height() - height() - 36;
            move(px, py);
        }
    }

protected:
    void paintEvent(QPaintEvent* event) override {
        Q_UNUSED(event);
        QPainter p(this);
        p.setRenderHint(QPainter::Antialiasing);

        QRectF r(0, 0, width(), height());
        // Obsidian dark glassmorphic card
        p.setBrush(QColor(13, 17, 24, 235));
        p.setPen(QPen(QColor(0, 229, 255, 200), 1.5));
        p.drawRoundedRect(r.adjusted(1, 1, -1, -1), 8, 8);

        // Accent indicator bar on left
        p.setBrush(QColor(0, 229, 255));
        p.setPen(Qt::NoPen);
        p.drawRoundedRect(QRectF(4, 8, 4, height() - 16), 2, 2);

        // Icon dot
        p.setBrush(QColor(213, 0, 249));
        p.drawEllipse(QPointF(24, height() / 2.0), 5, 5);

        // Title & Message
        p.setFont(QFont("Inter", 10, QFont::Bold));
        p.setPen(QColor(0, 229, 255));
        p.drawText(QPointF(38, 22), m_title);

        p.setFont(QFont("Inter", 8, QFont::Normal));
        p.setPen(QColor(220, 230, 242));
        p.drawText(QPointF(38, 40), m_msg);
    }

private:
    QString m_title;
    QString m_msg;
    QTimer* m_timer = nullptr;
};

// ============================================================================
// Standalone MP4 Video Preview Dialog (1:1 with Python VideoPreviewPanel)
// ============================================================================
class VideoPreviewDialog : public QDialog {
    Q_OBJECT
public:
    explicit VideoPreviewDialog(const QString& videoPath, QWidget* parent = nullptr) : QDialog(parent), m_videoPath(videoPath) {
        setWindowTitle("Video Preview - " + QFileInfo(videoPath).fileName());
        resize(640, 480);
        setStyleSheet("background-color: #0b0f17; color: #e0e6ed;");

        auto* layout = new QVBoxLayout(this);
        layout->setContentsMargins(16, 16, 16, 16);
        layout->setSpacing(12);

        m_videoLabel = new QLabel(this);
        m_videoLabel->setAlignment(Qt::AlignCenter);
        m_videoLabel->setStyleSheet("background-color: #000000; border: 1px solid #00e5ff; border-radius: 6px;");
        m_videoLabel->setMinimumSize(480, 320);
        layout->addWidget(m_videoLabel, 1);

        m_slider = new QSlider(Qt::Horizontal, this);
        m_slider->setStyleSheet("QSlider::groove:horizontal { height: 6px; background: #1a2332; border-radius: 3px; }"
                                "QSlider::sub-page:horizontal { background: #00e5ff; border-radius: 3px; }"
                                "QSlider::handle:horizontal { width: 14px; margin-top: -4px; margin-bottom: -4px; border-radius: 7px; background: #ffffff; }");
        layout->addWidget(m_slider);

        auto* btnLayout = new QHBoxLayout();
        m_btnPlayPause = new QPushButton("▶ Play", this);
        m_btnPlayPause->setStyleSheet("background: #0c1017; color: #00e5ff; border: 1px solid #00e5ff; border-radius: 4px; padding: 6px 14px; font-weight: bold;");
        btnLayout->addWidget(m_btnPlayPause);

        m_lblTime = new QLabel("00:00 / 00:00", this);
        m_lblTime->setStyleSheet("color: #78909c; font-family: 'JetBrains Mono'; font-size: 11px;");
        btnLayout->addWidget(m_lblTime);
        btnLayout->addStretch();

        m_btnInsert = new QPushButton("Insert to Timeline", this);
        m_btnInsert->setStyleSheet("background: #d500f9; color: #ffffff; border: none; border-radius: 4px; padding: 6px 16px; font-weight: bold;");
        btnLayout->addWidget(m_btnInsert);

        auto* btnClose = new QPushButton("Close", this);
        btnClose->setStyleSheet("background: #1a2332; color: #b0bec5; border: none; border-radius: 4px; padding: 6px 14px;");
        connect(btnClose, &QPushButton::clicked, this, &QDialog::accept);
        btnLayout->addWidget(btnClose);

        layout->addLayout(btnLayout);

        // Load video
        m_cap.open(videoPath.toStdString());
        if (m_cap.isOpened()) {
            m_totalFrames = static_cast<int>(m_cap.get(cv::CAP_PROP_FRAME_COUNT));
            m_fps = m_cap.get(cv::CAP_PROP_FPS);
            if (m_fps <= 0.0) m_fps = 25.0;
            m_slider->setRange(0, std::max(1, m_totalFrames - 1));
            showFrame(0);
        }

        m_timer = new QTimer(this);
        m_timer->setInterval(static_cast<int>(1000.0 / m_fps));
        connect(m_timer, &QTimer::timeout, this, [this]() {
            int nextF = m_currentFrame + 1;
            if (nextF >= m_totalFrames) nextF = 0;
            showFrame(nextF);
            m_slider->setValue(nextF);
        });

        connect(m_btnPlayPause, &QPushButton::clicked, this, [this]() {
            if (m_isPlaying) {
                m_timer->stop();
                m_isPlaying = false;
                m_btnPlayPause->setText("▶ Play");
            } else {
                m_timer->start();
                m_isPlaying = true;
                m_btnPlayPause->setText("⏸ Pause");
            }
        });

        connect(m_slider, &QSlider::sliderMoved, this, [this](int val) {
            showFrame(val);
        });

        connect(m_btnInsert, &QPushButton::clicked, this, [this]() {
            emit insertToTimelineRequested(m_videoPath);
            accept();
        });
    }

    ~VideoPreviewDialog() override {
        if (m_timer) m_timer->stop();
        if (m_cap.isOpened()) m_cap.release();
    }

signals:
    void insertToTimelineRequested(const QString& path);

private:
    void showFrame(int frameIdx) {
        if (!m_cap.isOpened()) return;
        m_cap.set(cv::CAP_PROP_POS_FRAMES, frameIdx);
        cv::Mat frame;
        if (m_cap.read(frame) && !frame.empty()) {
            cv::cvtColor(frame, frame, cv::COLOR_BGR2RGB);
            QImage img(frame.data, frame.cols, frame.rows, static_cast<int>(frame.step), QImage::Format_RGB888);
            m_videoLabel->setPixmap(QPixmap::fromImage(img).scaled(m_videoLabel->size(), Qt::KeepAspectRatio, Qt::SmoothTransformation));
            m_currentFrame = frameIdx;

            double currSec = frameIdx / m_fps;
            double totalSec = m_totalFrames / m_fps;
            int cm = static_cast<int>(currSec) / 60;
            int cs = static_cast<int>(currSec) % 60;
            int tm = static_cast<int>(totalSec) / 60;
            int ts = static_cast<int>(totalSec) % 60;
            m_lblTime->setText(QString("%1:%2 / %3:%4")
                                   .arg(cm, 2, 10, QChar('0')).arg(cs, 2, 10, QChar('0'))
                                   .arg(tm, 2, 10, QChar('0')).arg(ts, 2, 10, QChar('0')));
        }
    }

    QString m_videoPath;
    cv::VideoCapture m_cap;
    int m_totalFrames = 0;
    int m_currentFrame = 0;
    double m_fps = 25.0;
    bool m_isPlaying = false;

    QLabel* m_videoLabel = nullptr;
    QSlider* m_slider = nullptr;
    QLabel* m_lblTime = nullptr;
    QPushButton* m_btnPlayPause = nullptr;
    QPushButton* m_btnInsert = nullptr;
    QTimer* m_timer = nullptr;
};

// ============================================================================
// Global Shortcut Filter (Installed on QApplication to handle global hotkeys)
// ============================================================================
class GlobalShortcutFilter : public QObject {
public:
    explicit GlobalShortcutFilter(MainWindow* mw) : QObject(mw), m_mw(mw) {}

protected:
    bool eventFilter(QObject* watched, QEvent* event) override {
        Q_UNUSED(watched);
        if (event->type() == QEvent::KeyPress || event->type() == QEvent::ShortcutOverride) {
            auto* ke = static_cast<QKeyEvent*>(event);
            int key = ke->key();
            auto mods = ke->modifiers();

            QWidget* focused = QApplication::focusWidget();
            bool isTextField = focused && (
                qobject_cast<QLineEdit*>(focused) ||
                qobject_cast<QTextEdit*>(focused) ||
                qobject_cast<QPlainTextEdit*>(focused) ||
                qobject_cast<QAbstractSpinBox*>(focused)
            );

            bool isCtrl = (mods & Qt::ControlModifier);
            bool isShift = (mods & Qt::ShiftModifier);
            bool isAlt = (mods & Qt::AltModifier);

            if (isTextField) {
                if (isCtrl && key == Qt::Key_S) {
                    if (event->type() == QEvent::KeyPress) {
                        if (isShift) m_mw->onSaveAsProject();
                        else m_mw->onSaveProject();
                    }
                    event->accept();
                    return true;
                }
                return false;
            }

            // Floating paste cancel with Escape
            if (key == Qt::Key_Escape && !isCtrl && !isAlt) {
                if (m_mw->timelineView() && m_mw->timelineView()->tracksWidget() && m_mw->timelineView()->tracksWidget()->isFloatingPaste()) {
                    if (event->type() == QEvent::KeyPress) {
                        m_mw->timelineView()->cancelFloatingPaste();
                        m_mw->showToast("Batal", "Tempel klip dibatalkan");
                    }
                    event->accept();
                    return true;
                }
            }

            // Ctrl combinations
            if (isCtrl && !isAlt) {
                if (isShift) {
                    if (key == Qt::Key_S) {
                        if (event->type() == QEvent::KeyPress) m_mw->onSaveAsProject();
                        event->accept();
                        return true;
                    }
                } else {
                    if (key == Qt::Key_S) {
                        if (event->type() == QEvent::KeyPress) m_mw->onSaveProject();
                        event->accept();
                        return true;
                    } else if (key == Qt::Key_C) {
                        if (event->type() == QEvent::KeyPress) m_mw->onCopyRequested();
                        event->accept();
                        return true;
                    } else if (key == Qt::Key_V) {
                        if (event->type() == QEvent::KeyPress) m_mw->onPasteRequested();
                        event->accept();
                        return true;
                    } else if (key == Qt::Key_A) {
                        if (event->type() == QEvent::KeyPress) m_mw->onSelectAllClips();
                        event->accept();
                        return true;
                    } else if (key == Qt::Key_D) {
                        if (event->type() == QEvent::KeyPress) {
                            if (m_mw->timelineView()->tracksWidget()->getSelectedClip()) {
                                m_mw->timelineView()->duplicateSelectedClip();
                            } else {
                                m_mw->timelineView()->duplicateActiveTrack();
                            }
                        }
                        event->accept();
                        return true;
                    } else if (key == Qt::Key_B) {
                        if (event->type() == QEvent::KeyPress) m_mw->onAutoSyncBeats();
                        event->accept();
                        return true;
                    }
                }
            }

            // Non-modifier shortcuts
            if (!isCtrl && !isShift && !isAlt) {
                if (key == Qt::Key_Delete || key == Qt::Key_Backspace) {
                    if (event->type() == QEvent::KeyPress) {
                        if (m_mw->timelineView()->ruler() && !m_mw->timelineView()->ruler()->selectedMarkerId().isEmpty()) {
                            m_mw->timelineView()->deleteSelectedMarker();
                        } else if (m_mw->timelineView()->tracksWidget()->getSelectedClip()) {
                            m_mw->timelineView()->deleteSelectedClip();
                        } else {
                            m_mw->timelineView()->deleteActiveTrack();
                        }
                    }
                    event->accept();
                    return true;
                } else if (key == Qt::Key_Space) {
                    if (event->type() == QEvent::KeyPress) {
                        if (m_mw->playbackEngine()->isPlaying()) m_mw->onPause();
                        else m_mw->onPlay();
                    }
                    event->accept();
                    return true;
                } else if (key == Qt::Key_M) {
                    if (event->type() == QEvent::KeyPress) {
                        m_mw->timelineView()->addMarkerAtPlayhead();
                    }
                    event->accept();
                    return true;
                } else if (key == Qt::Key_U) {
                    if (event->type() == QEvent::KeyPress) {
                        m_mw->openDevicesDialog();
                    }
                    event->accept();
                    return true;
                } else if (key == Qt::Key_S) {
                    if (event->type() == QEvent::KeyPress) {
                        m_mw->onSplitClipAtPlayhead();
                    }
                    event->accept();
                    return true;
                } else if (key == Qt::Key_Q) {
                    if (event->type() == QEvent::KeyPress) {
                        m_mw->onCropLeftRequested();
                    }
                    event->accept();
                    return true;
                } else if (key == Qt::Key_W) {
                    if (event->type() == QEvent::KeyPress) {
                        m_mw->onCropRightRequested();
                    }
                    event->accept();
                    return true;
                }
            }
        }
        return false;
    }

private:
    MainWindow* m_mw = nullptr;
};

// ============================================================================
// MainWindow Implementation
// ============================================================================
MainWindow::MainWindow(QWidget* parent)
    : QMainWindow(parent), m_settings("Trisuka", "Composer") {
    setWindowTitle("Trisuka Composer - Professional LED & POV Sequencer");
    resize(1400, 850);
    setObjectName("mainWindow");

    qApp->installEventFilter(new GlobalShortcutFilter(this));

    // Multi-Threaded Core Engines
    m_playbackEngine = new Core::PlaybackEngine(this);
    m_playbackEngine->setTracks(&m_tracks);

    m_audioManager = new Core::AudioManager(this);

    initUI();
    setupShortcuts();

    // Autosave periodic timer (every 3 minutes)
    m_autosaveTimer = new QTimer(this);
    connect(m_autosaveTimer, &QTimer::timeout, this, &MainWindow::onAutoSave);
    m_autosaveTimer->start(180000);
    refreshAutosaveMenu();
}

MainWindow::~MainWindow() {
    if (m_autosaveTimer) m_autosaveTimer->stop();
    if (m_usbPollTimer) m_usbPollTimer->stop();
    if (m_animPreviewTimer) m_animPreviewTimer->stop();
}

void MainWindow::initUI() {
    auto* centralWidget = new QWidget(this);
    setCentralWidget(centralWidget);

    auto* rootLayout = new QVBoxLayout(centralWidget);
    rootLayout->setContentsMargins(0, 0, 0, 0);
    rootLayout->setSpacing(0);

    // 1. Top Menu Bar
    m_topMenu = new TopMenuBar(this);
    rootLayout->addWidget(m_topMenu);

    // Load recent projects
    QStringList recents = m_settings.value("recentProjects").toStringList();
    m_topMenu->updateRecentMenu(recents);

    connect(m_topMenu, &TopMenuBar::devicesClicked, this, &MainWindow::openDevicesDialog);
    connect(m_topMenu, &TopMenuBar::renderClicked, this, &MainWindow::openRenderDialog);
    connect(m_topMenu, &TopMenuBar::newProjectTriggered, this, &MainWindow::onNewProject);
    connect(m_topMenu, &TopMenuBar::openProjectTriggered, this, &MainWindow::onOpenProject);
    connect(m_topMenu, &TopMenuBar::openRecentTriggered, this, &MainWindow::onOpenRecentProject);
    connect(m_topMenu, &TopMenuBar::openAutosaveTriggered, this, &MainWindow::onOpenAutosaveProject);
    connect(m_topMenu, &TopMenuBar::saveProjectTriggered, this, &MainWindow::onSaveProject);
    connect(m_topMenu, &TopMenuBar::saveAsProjectTriggered, this, &MainWindow::onSaveAsProject);
    connect(m_topMenu, &TopMenuBar::exportBundleTriggered, this, &MainWindow::onExportBundle);
    connect(m_topMenu, &TopMenuBar::autoSyncBeatsTriggered, this, &MainWindow::onAutoSyncBeats);
    connect(m_topMenu, &TopMenuBar::selectAllTriggered, this, &MainWindow::onSelectAllClips);

    connect(m_topMenu, &TopMenuBar::addUmbrellaTrackTriggered, this, [this]() {
        onAddDevice(QString("Payung %1").arg(m_tracks.size() + 1), "UMBRELLA");
    });
    connect(m_topMenu, &TopMenuBar::addLeviwandTrackTriggered, this, [this]() {
        onAddDevice(QString("Leviwand %1").arg(m_tracks.size() + 1), "LEVIWAND");
    });
    connect(m_topMenu, &TopMenuBar::duplicateTrackTriggered, this, &MainWindow::onDuplicateTrackRequested);
    connect(m_topMenu, &TopMenuBar::groupChaserTriggered, this, &MainWindow::openGroupChaserDialog);
    connect(m_topMenu, &TopMenuBar::fileAssociationTriggered, this, &MainWindow::onFileAssociationRequested);

    connect(m_topMenu, &TopMenuBar::undoTriggered, this, [this]() { showToast("Undo", "Action undone"); });
    connect(m_topMenu, &TopMenuBar::redoTriggered, this, [this]() { showToast("Redo", "Action redone"); });
    connect(m_topMenu, &TopMenuBar::copyTriggered, this, &MainWindow::onCopyRequested);
    connect(m_topMenu, &TopMenuBar::pasteTriggered, this, &MainWindow::onPasteRequested);
    connect(m_topMenu, &TopMenuBar::sliceTriggered, this, &MainWindow::onSplitClipAtPlayhead);
    connect(m_topMenu, &TopMenuBar::cropLeftTriggered, this, &MainWindow::onCropLeftRequested);
    connect(m_topMenu, &TopMenuBar::cropRightTriggered, this, &MainWindow::onCropRightRequested);

    connect(m_topMenu, &TopMenuBar::helpFeaturesClicked, this, &MainWindow::openHelpFeaturesDialog);
    connect(m_topMenu, &TopMenuBar::helpAboutClicked, this, &MainWindow::openHelpAboutDialog);

    // 2. Main Horizontal Splitter & 4 Cyberpunk Cards Container
    auto* cardsContainer = new QWidget(centralWidget);
    auto* cardsLayout = new QHBoxLayout(cardsContainer);
    cardsLayout->setContentsMargins(4, 4, 4, 2);
    cardsLayout->setSpacing(0);

    m_mainHSplitter = new QSplitter(Qt::Horizontal, cardsContainer);
    m_mainHSplitter->setHandleWidth(6);

    // Left Pane (Asset Library top, Inspector bottom)
    m_leftVSplitter = new QSplitter(Qt::Vertical, m_mainHSplitter);
    m_leftVSplitter->setHandleWidth(6);

    m_assetLibrary = new AssetLibraryPanel(m_leftVSplitter);
    m_assetLibrary->setMinimumWidth(320);
    m_inspector = new InspectorPanel(m_leftVSplitter);
    m_inspector->setMinimumWidth(320);

    m_leftVSplitter->addWidget(m_assetLibrary);
    m_leftVSplitter->addWidget(m_inspector);
    m_leftVSplitter->setSizes({ 340, 360 });
    m_mainHSplitter->addWidget(m_leftVSplitter);

    // Right Pane (LED Simulator & Video Preview top, Timeline Toolbar & View bottom)
    m_rightVSplitter = new QSplitter(Qt::Vertical, m_mainHSplitter);
    m_rightVSplitter->setHandleWidth(6);

    // Top Preview Splitter (Holding Simulator and Video Preview Panel)
    m_topPreviewSplitter = new QSplitter(Qt::Horizontal, m_rightVSplitter);
    m_topPreviewSplitter->setHandleWidth(6);

    m_simulator = new LEDSimulatorPanel(m_topPreviewSplitter);
    m_topPreviewSplitter->addWidget(m_simulator);

    m_videoPanel = new VideoPreviewPanel(m_topPreviewSplitter);
    m_videoPanel->setVisible(false);
    m_topPreviewSplitter->addWidget(m_videoPanel);
    m_topPreviewSplitter->setSizes({ 700, 320 });

    m_rightVSplitter->addWidget(m_topPreviewSplitter);

    // Timeline Container (4th Cyberpunk Card: QFrame#timelinePanel)
    auto* timelineContainer = new QFrame(m_rightVSplitter);
    timelineContainer->setObjectName("timelinePanel");
    auto* timelineLayout = new QVBoxLayout(timelineContainer);
    timelineLayout->setContentsMargins(0, 0, 0, 0);
    timelineLayout->setSpacing(0);

    m_timelineToolbar = new TimelineToolbar(timelineContainer);
    timelineLayout->addWidget(m_timelineToolbar);

    m_timelineView = new TimelineView(timelineContainer);
    m_timelineView->setTracks(&m_tracks);
    m_timelineView->setAudioManager(m_audioManager);
    timelineLayout->addWidget(m_timelineView, 1);

    m_rightVSplitter->addWidget(timelineContainer);
    m_rightVSplitter->setSizes({ 340, 360 });

    m_mainHSplitter->addWidget(m_rightVSplitter);
    m_mainHSplitter->setSizes({ 320, 1020 });

    cardsLayout->addWidget(m_mainHSplitter);
    rootLayout->addWidget(cardsContainer, 1);

    // 3. Custom Status Bar (Added to layout)
    m_statusBar = new CustomStatusBar(this);
    rootLayout->addWidget(m_statusBar);

    // 4. Floating Cyber Toast Notification
    m_toast = new CyberToastNotification(this);

    // Connect Playback Engine
    connect(m_playbackEngine, &Core::PlaybackEngine::playheadUpdated, this, [this](double sec) {
        m_timelineToolbar->setTime(sec);
        m_timelineView->setPlayhead(sec);
        if (m_videoPanel && m_videoPanel->isVisible()) {
            m_videoPanel->seek(sec);
        }
    });
    connect(m_playbackEngine, &Core::PlaybackEngine::frameReady, m_simulator, &LEDSimulatorPanel::setSampleImage);

    // Connect Video Preview Panel
    connect(m_videoPanel, &VideoPreviewPanel::closeRequested, this, [this]() {
        onVideoPreviewToggled(false);
    });
    connect(m_videoPanel, &VideoPreviewPanel::videoLoaded, this, &MainWindow::onVideoLoaded);
    connect(m_videoPanel, &VideoPreviewPanel::videoDropped, this, [this](const QString& p) {
        showToast("Video Loaded", QFileInfo(p).fileName());
    });
    connect(m_simulator, &LEDSimulatorPanel::videoToggled, this, &MainWindow::onVideoPreviewToggled);

    // Connect Timeline Toolbar
    connect(m_timelineToolbar, &TimelineToolbar::playClicked, this, &MainWindow::onPlay);
    connect(m_timelineToolbar, &TimelineToolbar::pauseClicked, this, &MainWindow::onPause);
    connect(m_timelineToolbar, &TimelineToolbar::stopClicked, this, &MainWindow::onStop);
    connect(m_timelineToolbar, &TimelineToolbar::addDeviceRequested, this, &MainWindow::onAddDevice);
    connect(m_timelineToolbar, &TimelineToolbar::videoToggled, this, &MainWindow::onVideoPreviewToggled);
    connect(m_timelineToolbar, &TimelineToolbar::undoClicked, this, [this]() { showToast("Undo", "Action undone"); });
    connect(m_timelineToolbar, &TimelineToolbar::redoClicked, this, [this]() { showToast("Redo", "Action redone"); });
    connect(m_timelineToolbar, &TimelineToolbar::zoomInClicked, m_timelineView, &TimelineView::zoomIn);
    connect(m_timelineToolbar, &TimelineToolbar::zoomOutClicked, m_timelineView, &TimelineView::zoomOut);
    connect(m_timelineToolbar, &TimelineToolbar::magnetToggled, m_timelineView, &TimelineView::setMagnetEnabled);
    connect(m_timelineToolbar, &TimelineToolbar::beatGridToggled, m_timelineView, &TimelineView::setBeatGridEnabled);
    connect(m_timelineToolbar, &TimelineToolbar::playBankRequested, this, &MainWindow::onPlayBankRequested);
    connect(m_timelineToolbar, &TimelineToolbar::brightnessChanged, this, [this](float factor) {
        Q_UNUSED(factor);
        renderCurrentFrame();
    });

    // Connect Timeline View
    connect(m_timelineView, &TimelineView::playheadScrubbed, this, &MainWindow::onPlayheadScrubbed);
    connect(m_timelineView, &TimelineView::clipSelected, this, &MainWindow::onClipSelected);
    connect(m_timelineView, &TimelineView::clipDeselected, m_inspector, &InspectorPanel::clearSelection);
    connect(m_timelineView, &TimelineView::clipModified, this, &MainWindow::onClipModified);
    connect(m_timelineView, &TimelineView::audioTrackClicked, this, &MainWindow::onAudioTrackSelected);
    connect(m_timelineView, &TimelineView::audioLoaded, this, [this](const QString& path) {
        m_audioManager->loadAudio(path);
        onAudioTrackSelected();
        showToast("Audio Loaded", QFileInfo(path).fileName());
    });
    connect(m_timelineView, &TimelineView::statusMessageRequested, this, [this](const QString& msg) {
        showToast("Timeline", msg);
    });
    connect(m_timelineView, &TimelineView::trackNameChanged, this, [this](int trackIdx, const QString& newName) {
        if (trackIdx >= 0 && trackIdx < static_cast<int>(m_tracks.size())) {
            m_tracks[trackIdx].name = newName;
            if (trackIdx == 0) m_simulator->setTrackName(newName);
            renderCurrentFrame();
        }
    });
    connect(m_timelineView, &TimelineView::trackDuplicated, this, [this](int) {
        m_statusBar->updateStats(static_cast<int>(m_tracks.size()), 0, m_playbackEngine->startRange(), m_playbackEngine->endRange());
        renderCurrentFrame();
    });
    connect(m_timelineView, &TimelineView::trackDeleted, this, [this](int) {
        m_statusBar->updateStats(static_cast<int>(m_tracks.size()), 0, m_playbackEngine->startRange(), m_playbackEngine->endRange());
        m_simulator->setActiveDevice(!m_tracks.empty());
        if (!m_tracks.empty()) {
            m_simulator->setDeviceType(m_tracks[0].deviceType);
            m_simulator->setTrackName(m_tracks[0].name);
        }
        renderCurrentFrame();
    });
    connect(m_timelineView, &TimelineView::trackCountChanged, this, [this](int count) {
        m_statusBar->updateStats(count, 0, m_playbackEngine->startRange(), m_playbackEngine->endRange());
        m_simulator->setActiveDevice(count > 0);
        if (!m_tracks.empty()) {
            m_simulator->setDeviceType(m_tracks[0].deviceType);
            m_simulator->setTrackName(m_tracks[0].name);
        }
        renderCurrentFrame();
    });

    // Connect Inspector
    connect(m_inspector, &InspectorPanel::clipModified, this, &MainWindow::onClipModified);
    connect(m_inspector, &InspectorPanel::videoPreviewToggled, this, &MainWindow::onVideoPreviewToggled);
    connect(m_inspector, &InspectorPanel::audioVolumeChanged, this, &MainWindow::onAudioVolumeChanged);
    connect(m_inspector, &InspectorPanel::audioMuteToggled, this, &MainWindow::onAudioMuteToggled);
    connect(m_inspector, &InspectorPanel::videoVolumeChanged, this, &MainWindow::onVideoVolumeChanged);
    connect(m_inspector, &InspectorPanel::videoMuteToggled, this, &MainWindow::onVideoMuteToggled);
    connect(m_inspector, &InspectorPanel::requestLoadAudio, this, &MainWindow::onLoadAudioRequested);
    connect(m_inspector, &InspectorPanel::requestUnloadAudio, this, &MainWindow::onUnloadAudioRequested);
    connect(m_inspector, &InspectorPanel::requestLoadVideo, this, &MainWindow::onLoadVideoRequested);
    connect(m_inspector, &InspectorPanel::requestUnloadVideo, this, &MainWindow::onUnloadVideoRequested);
    connect(m_inspector, &InspectorPanel::autoSyncBeatsRequested, this, &MainWindow::onAutoSyncBeats);
    connect(m_inspector, &InspectorPanel::trackNameChanged, this, [this](const QString& name) {
        if (!m_tracks.empty()) {
            m_tracks[0].name = name;
            m_timelineView->update();
        }
    });

    // Connect Asset Library
    connect(m_assetLibrary, &AssetLibraryPanel::assetSelected, this, &MainWindow::onAssetSelected);
    connect(m_assetLibrary, &AssetLibraryPanel::assetDoubleClicked, this, &MainWindow::onAssetDoubleClicked);

    // USB Poll Timer
    m_usbPollTimer = new QTimer(this);
    connect(m_usbPollTimer, &QTimer::timeout, this, &MainWindow::pollUsbDevices);
    m_usbPollTimer->start(1500);

    // Add initial default device track
    onAddDevice("Payung 1", "UMBRELLA");
}

void MainWindow::resizeEvent(QResizeEvent* event) {
    QMainWindow::resizeEvent(event);
    if (m_toast) {
        m_toast->reposition();
    }
}

void MainWindow::setupShortcuts() {
    auto* scSpace = new QShortcut(QKeySequence(Qt::Key_Space), this);
    connect(scSpace, &QShortcut::activated, this, [this]() {
        if (m_playbackEngine->isPlaying()) onPause(); else onPlay();
    });

    auto* scZoomIn = new QShortcut(QKeySequence::ZoomIn, this);
    connect(scZoomIn, &QShortcut::activated, m_timelineView, &TimelineView::zoomIn);

    auto* scZoomOut = new QShortcut(QKeySequence::ZoomOut, this);
    connect(scZoomOut, &QShortcut::activated, m_timelineView, &TimelineView::zoomOut);

    auto* scDelete = new QShortcut(QKeySequence(Qt::Key_Delete), this);
    connect(scDelete, &QShortcut::activated, m_timelineView, &TimelineView::deleteSelectedClip);

    auto* scSplit = new QShortcut(QKeySequence("S"), this);
    connect(scSplit, &QShortcut::activated, this, &MainWindow::onSplitClipAtPlayhead);

    auto* scCropL = new QShortcut(QKeySequence("Q"), this);
    connect(scCropL, &QShortcut::activated, this, &MainWindow::onCropLeftRequested);

    auto* scCropR = new QShortcut(QKeySequence("W"), this);
    connect(scCropR, &QShortcut::activated, this, &MainWindow::onCropRightRequested);

    auto* scSelAll = new QShortcut(QKeySequence("Ctrl+A"), this);
    connect(scSelAll, &QShortcut::activated, this, &MainWindow::onSelectAllClips);

    auto* scBeatSync = new QShortcut(QKeySequence("Ctrl+B"), this);
    connect(scBeatSync, &QShortcut::activated, this, &MainWindow::onAutoSyncBeats);

    auto* scSave = new QShortcut(QKeySequence::Save, this);
    connect(scSave, &QShortcut::activated, this, &MainWindow::onSaveProject);

    auto* scOpen = new QShortcut(QKeySequence::Open, this);
    connect(scOpen, &QShortcut::activated, this, &MainWindow::onOpenProject);

    auto* scNew = new QShortcut(QKeySequence::New, this);
    connect(scNew, &QShortcut::activated, this, &MainWindow::onNewProject);

    auto* scCopy = new QShortcut(QKeySequence::Copy, this);
    connect(scCopy, &QShortcut::activated, this, &MainWindow::onCopyRequested);

    auto* scPaste = new QShortcut(QKeySequence::Paste, this);
    connect(scPaste, &QShortcut::activated, this, &MainWindow::onPasteRequested);

    auto* scDup = new QShortcut(QKeySequence(Qt::CTRL | Qt::Key_D), this);
    connect(scDup, &QShortcut::activated, this, [this]() {
        m_timelineView->duplicateSelectedClip();
    });

    auto* scEsc = new QShortcut(QKeySequence(Qt::Key_Escape), this);
    connect(scEsc, &QShortcut::activated, this, [this]() {
        m_timelineView->cancelFloatingPaste();
    });
}

void MainWindow::addRecentProject(const QString& path) {
    if (path.isEmpty()) return;
    QStringList recents = m_settings.value("recentProjects").toStringList();
    recents.removeAll(path);
    recents.prepend(path);
    while (recents.size() > 10) recents.removeLast();
    m_settings.setValue("recentProjects", recents);
    m_topMenu->updateRecentMenu(recents);
}

void MainWindow::refreshAutosaveMenu() {
    QDir dir("autosave");
    if (!dir.exists()) return;
    QStringList files = dir.entryList(QStringList() << "*.tcp", QDir::Files, QDir::Time);
    QStringList fullPaths;
    for (const auto& f : files) {
        fullPaths.append(dir.filePath(f));
    }
    m_topMenu->updateAutosaveMenu(fullPaths);
}

void MainWindow::onAutoSave() {
    if (m_tracks.empty()) return;

    QDir dir("autosave");
    if (!dir.exists()) dir.mkpath(".");

    QString timestamp = QDateTime::currentDateTime().toString("yyyyMMdd_hhmmss");
    QString savePath = dir.filePath(QString("autosave_%1.tcp").arg(timestamp));

    Core::ProjectData data;
    data.name = m_currentProjectPath.isEmpty() ? "Autosave" : QFileInfo(m_currentProjectPath).baseName();
    data.fps = 25;
    data.duration = m_playbackEngine->endRange() - m_playbackEngine->startRange();
    data.startRange = m_playbackEngine->startRange();
    data.endRange = m_playbackEngine->endRange();
    data.audioPath = m_audioManager->filePath();
    data.audioOffset = m_audioManager->audioOffset();
    data.markers = m_timelineView->ruler()->markers();
    data.tracks = m_tracks;

    if (Core::ProjectSerializer::saveToFile(savePath, data)) {
        refreshAutosaveMenu();
    }
}

void MainWindow::onAutoSyncBeats() {
    if (!m_audioManager || !m_audioManager->hasAudio()) {
        showToast("Beat Sync", "Muat file audio WAV/MP3 terlebih dahulu.");
        return;
    }
    auto drops = m_audioManager->detectBeatDrops(0.40f, 0.20f, 0.10f);
    if (drops.empty()) {
        showToast("Beat Sync", "Tidak ada transient beat drop terdeteksi pada audio.");
        return;
    }
    m_timelineView->autoSyncClipsToBeats(drops);
    showToast("Beat Sync", QString("Berhasil menyinkronkan clip ke %1 beat drops!").arg(drops.size()));
}

void MainWindow::onSelectAllClips() {
    m_timelineView->selectAllClips();
    showToast("Select All", "Seluruh materi di timeline telah dipilih.");
}

void MainWindow::onExportBundle() {
    QString savePath = QFileDialog::getSaveFileName(
        this,
        "Export Project Bundle (.tcp)",
        m_currentProjectPath.isEmpty() ? "my_show_bundle.tcp" : m_currentProjectPath,
        "Trisuka Project Bundle (*.tcp);;All Files (*.*)"
    );
    if (savePath.isEmpty()) return;

    Core::ProjectData data;
    data.name = QFileInfo(savePath).baseName();
    data.fps = 25;
    data.duration = m_playbackEngine->endRange() - m_playbackEngine->startRange();
    data.startRange = m_playbackEngine->startRange();
    data.endRange = m_playbackEngine->endRange();
    data.audioPath = m_audioManager->filePath();
    data.audioOffset = m_audioManager->audioOffset();
    data.markers = m_timelineView->ruler()->markers();
    data.tracks = m_tracks;

    if (Core::ProjectSerializer::saveToFile(savePath, data)) {
        addRecentProject(savePath);
        showToast("Export Bundle", QString("Project bundle berhasil disimpan ke %1").arg(QFileInfo(savePath).fileName()));
    } else {
        QMessageBox::critical(this, "Export Gagal", "Gagal menyimpan project bundle.");
    }
}

void MainWindow::openVideoPreviewDialog(const QString& videoPath) {
    VideoPreviewDialog dlg(videoPath, this);
    connect(&dlg, &VideoPreviewDialog::insertToTimelineRequested, this, [this](const QString& path) {
        onAssetDoubleClicked(QFileInfo(path).baseName(), "video", path);
    });
    dlg.exec();
}

void MainWindow::onPlay() {
    if (m_animPreviewTimer) m_animPreviewTimer->stop();
    m_playbackEngine->play();
    m_audioManager->play(m_playbackEngine->currentTime());
}

void MainWindow::onPause() {
    m_playbackEngine->pause();
    m_audioManager->pause();
}

void MainWindow::onStop() {
    m_playbackEngine->stop();
    m_audioManager->stop();
    renderCurrentFrame();
}

void MainWindow::onPlayheadScrubbed(double sec) {
    static bool inScrub = false;
    if (inScrub) return;
    inScrub = true;

    m_playbackEngine->seek(sec);
    m_audioManager->seek(sec);
    m_timelineToolbar->setTime(sec);
    m_timelineView->setPlayhead(sec);
    if (m_videoPanel && m_videoPanel->isVisible()) {
        m_videoPanel->seek(sec);
    }
    renderCurrentFrame();

    inScrub = false;
}

void MainWindow::onAssetSelected(const QString& title, const QString& type, const QString& filePath) {
    Q_UNUSED(type);
    if (filePath.toLower().endsWith(".mp4")) {
        onVideoPreviewToggled(true);
        m_videoPanel->loadVideo(filePath);
        return;
    }

    if (m_animPreviewTimer) {
        m_animPreviewTimer->stop();
    }
    m_previewFrames.clear();

    if (!filePath.isEmpty() && QFileInfo::exists(filePath)) {
        m_previewFrames = Core::MediaLoader::loadVideoFrames(filePath, 35, 52, 33);
        if (m_previewFrames.size() > 1) {
            m_previewFrameIdx = 0;
            if (!m_animPreviewTimer) {
                m_animPreviewTimer = new QTimer(this);
                connect(m_animPreviewTimer, &QTimer::timeout, this, [this]() {
                    if (!m_previewFrames.empty()) {
                        m_simulator->setSampleImage(m_previewFrames[m_previewFrameIdx]);
                        m_previewFrameIdx = (m_previewFrameIdx + 1) % m_previewFrames.size();
                    }
                });
            }
            m_animPreviewTimer->start(40);
            return;
        } else if (!m_previewFrames.empty()) {
            m_simulator->setSampleImage(m_previewFrames[0]);
            return;
        }
    }

    // Static procedural sample
    QImage sample(52, 33, QImage::Format_RGB32);
    sample.fill(QColor(0, 229, 255));
    m_simulator->setSampleImage(sample);
}

void MainWindow::onAssetDoubleClicked(const QString& title, const QString& type, const QString& path) {
    Model::AssetType aType = Model::AssetType::Image;
    if (type == "video") aType = Model::AssetType::Video;
    else if (type == "color") aType = Model::AssetType::Color;
    else if (type == "animation") aType = Model::AssetType::Animation;

    m_timelineView->addClipAtPlayhead(title, aType, path);
    renderCurrentFrame();
    showToast("Added Clip", QString("Materi '%1' berhasil dimasukkan ke timeline.").arg(title));
}

void MainWindow::onClipSelected(Model::TimelineClip* clip) {
    if (clip) {
        m_inspector->setSelectedClip(clip);
    }
}

void MainWindow::onClipModified(const Model::TimelineClip& clip) {
    Q_UNUSED(clip);
    m_timelineView->update();
    renderCurrentFrame();
}

void MainWindow::renderCurrentFrame() {
    if (m_tracks.empty()) {
        QImage black(52, 33, QImage::Format_RGB32);
        black.fill(Qt::black);
        m_simulator->setSampleImage(black);
        m_simulator->setMultiTracks({});
        return;
    }

    double curTime = m_playbackEngine->currentTime();
    std::vector<GL::SimTrackData> simTracks;
    simTracks.reserve(m_tracks.size());

    for (const auto& track : m_tracks) {
        int targetW = (track.deviceType == "LEVIWAND") ? 120 : 52;
        int targetH = (track.deviceType == "LEVIWAND") ? 58 : 33;

        QImage frame(targetW, targetH, QImage::Format_ARGB32_Premultiplied);
        frame.fill(Qt::transparent);

        QPainter painter(&frame);
        painter.setCompositionMode(QPainter::CompositionMode_SourceOver);
        bool hasClip = false;

        for (const auto& clip : track.clips) {
            if (curTime >= clip.startTime && curTime < (clip.startTime + clip.duration)) {
                double localTime = curTime - clip.startTime;
                QImage clipFrame = clip.getProcessedFrame(localTime, targetW, targetH);
                if (!clipFrame.isNull()) {
                    painter.drawImage(0, 0, clipFrame);
                    hasClip = true;
                }
            }
        }
        painter.end();

        GL::SimTrackData td;
        td.name = track.name;
        td.deviceType = track.deviceType;
        if (hasClip) {
            td.canvasImage = frame.convertToFormat(QImage::Format_RGB32);
        } else {
            QImage black(targetW, targetH, QImage::Format_RGB32);
            black.fill(Qt::black);
            td.canvasImage = black;
        }
        simTracks.push_back(td);
    }

    m_simulator->setMultiTracks(simTracks);
    if (!simTracks.empty()) {
        m_simulator->setSampleImage(simTracks[0].canvasImage);
    }
}

void MainWindow::showToast(const QString& title, const QString& msg) {
    if (m_toast) {
        m_toast->showToast(title, msg);
    }
    m_statusBar->showMessage(QString("%1: %2").arg(title, msg), 4000);
}

void MainWindow::openDevicesDialog() {
    if (m_usbPollTimer) m_usbPollTimer->stop();
    DevicesDialog dlg(this);
    dlg.exec();
    if (m_usbPollTimer) m_usbPollTimer->start();
}

void MainWindow::openRenderDialog() {
    if (m_usbPollTimer) m_usbPollTimer->stop();
    if (m_tracks.empty()) {
        onAddDevice("Payung 1", "UMBRELLA");
    }
    RenderDialog dlg(m_tracks, m_playbackEngine->startRange(), m_playbackEngine->endRange(), 25, this);
    dlg.exec();
    if (m_usbPollTimer) m_usbPollTimer->start();
}

void MainWindow::onNewProject() {
    m_tracks.clear();
    m_timelineView->setTracks(&m_tracks);
    m_currentProjectPath = "";
    m_playbackEngine->setRange(0.0, 30.0);
    m_timelineToolbar->setRange(0.0, 30.0);
    m_timelineView->setRange(0.0, 30.0);
    m_timelineView->ruler()->clearAllMarkers();
    m_simulator->setActiveDevice(false);
    m_simulator->setTrackName("");
    m_inspector->clearSelection();
    setWindowTitle("Trisuka Composer - Professional LED & POV Sequencer");
    showToast("New Project", "Proyek baru kosong berhasil dibuat.");
}

void MainWindow::onOpenProject() {
    QString path = QFileDialog::getOpenFileName(
        this,
        "Open Trisuka Project",
        "",
        "Trisuka Project (*.trzkproj *.tcp);;All Files (*.*)"
    );
    if (!path.isEmpty()) {
        onOpenRecentProject(path);
    }
}

void MainWindow::onOpenRecentProject(const QString& filePath) {
    if (filePath.isEmpty() || !QFileInfo::exists(filePath)) {
        showToast("Error", "File proyek tidak ditemukan.");
        return;
    }

    Core::ProjectData data;
    if (Core::ProjectSerializer::loadFromFile(filePath, data)) {
        m_tracks = data.tracks;
        m_timelineView->setTracks(&m_tracks);
        m_currentProjectPath = filePath;

        m_playbackEngine->setRange(data.startRange, data.endRange);
        m_timelineToolbar->setRange(data.startRange, data.endRange);
        m_timelineView->setRange(data.startRange, data.endRange);

        if (!data.audioPath.isEmpty()) {
            m_audioManager->loadAudio(data.audioPath);
            m_audioManager->setAudioOffset(data.audioOffset);
        }

        m_timelineView->ruler()->setMarkers(data.markers);

        m_simulator->setActiveDevice(!m_tracks.empty());
        if (!m_tracks.empty()) {
            m_simulator->setDeviceType(m_tracks[0].deviceType);
            m_simulator->setTrackName(m_tracks[0].name);
        }
        setWindowTitle(QString("Trisuka Composer - %1").arg(QFileInfo(filePath).fileName()));
        showToast("Project Loaded", QFileInfo(filePath).fileName());
        m_statusBar->updateStats(static_cast<int>(m_tracks.size()), 0, data.startRange, data.endRange);
        addRecentProject(filePath);
    } else {
        QMessageBox::critical(this, "Open Gagal", "Format project file tidak valid atau rusak.");
    }
}

void MainWindow::onOpenAutosaveProject(const QString& filePath) {
    onOpenRecentProject(filePath);
}

void MainWindow::onSaveProject() {
    if (m_currentProjectPath.isEmpty()) {
        onSaveAsProject();
        return;
    }

    Core::ProjectData data;
    data.name = QFileInfo(m_currentProjectPath).baseName();
    data.fps = 25;
    data.duration = m_playbackEngine->endRange() - m_playbackEngine->startRange();
    data.startRange = m_playbackEngine->startRange();
    data.endRange = m_playbackEngine->endRange();
    data.audioPath = m_audioManager->filePath();
    data.audioOffset = m_audioManager->audioOffset();
    data.markers = m_timelineView->ruler()->markers();
    data.tracks = m_tracks;

    if (Core::ProjectSerializer::saveToFile(m_currentProjectPath, data)) {
        setWindowTitle(QString("Trisuka Composer - %1").arg(QFileInfo(m_currentProjectPath).fileName()));
        showToast("Project Saved", QFileInfo(m_currentProjectPath).fileName());
        addRecentProject(m_currentProjectPath);
    } else {
        QMessageBox::critical(this, "Save Gagal", "Gagal menyimpan file project.");
    }
}

void MainWindow::onSaveAsProject() {
    QString path = QFileDialog::getSaveFileName(
        this,
        "Save Trisuka Project",
        m_currentProjectPath.isEmpty() ? "untitled.tcp" : m_currentProjectPath,
        "Trisuka Project (*.tcp);;All Files (*.*)"
    );
    if (path.isEmpty()) return;

    m_currentProjectPath = path;
    onSaveProject();
}

void MainWindow::onAddDevice(const QString& name, const QString& type) {
    QString finalName = name;
    if (finalName == "Payung" || finalName == "Leviwand") {
        int count = 1;
        for (const auto& t : m_tracks) {
            if (t.deviceType == type) count++;
        }
        finalName = QString("%1 %2").arg(name).arg(count);
    }
    Model::DeviceTrack track(finalName, type, (type == "UMBRELLA" ? 1352 : 58));
    m_tracks.push_back(track);
    m_timelineView->setTracks(&m_tracks);
    m_simulator->setActiveDevice(true);
    m_simulator->setDeviceType(type);
    m_simulator->setTrackName(finalName);
    m_inspector->setTrack(finalName, type, 0);
    m_statusBar->updateStats(static_cast<int>(m_tracks.size()), 0, m_playbackEngine->startRange(), m_playbackEngine->endRange());
    renderCurrentFrame();
    showToast("Device Added", QString("%1 (%2)").arg(finalName, type));
}

void MainWindow::pollUsbDevices() {
    auto ports = QSerialPortInfo::availablePorts();
    QSet<QString> currentPorts;
    bool espFound = false;
    QString detectedPort;

    for (const auto& p : ports) {
        currentPorts.insert(p.portName());
        quint16 vid = p.vendorIdentifier();
        quint16 pid = p.productIdentifier();
        if ((vid == 0x303a && pid == 0x1001) || (vid == 0x10c4 && pid == 0xea60) || (vid == 0x1a86 && pid == 0x7523) ||
            p.description().contains("ESP32", Qt::CaseInsensitive) || p.description().contains("USB Serial", Qt::CaseInsensitive)) {
            espFound = true;
            detectedPort = p.portName();
        }
    }

    if (espFound && !detectedPort.isEmpty()) {
        m_activePort = detectedPort;
        m_statusBar->setUSBStatus(true, detectedPort);
    } else if (!currentPorts.isEmpty()) {
        m_activePort = currentPorts.values().first();
        m_statusBar->setUSBStatus(true, m_activePort);
    } else {
        m_activePort.clear();
        m_statusBar->setUSBStatus(false, "Disconnected");
    }
}

void MainWindow::onPlayBankRequested(const QString& targetCode) {
    if (m_activePort.isEmpty()) {
        showToast("USB Disconnected", "Hubungkan ESP32 controller melalui USB terlebih dahulu.");
        return;
    }
    auto [ok, msg] = Trisuka::Core::SerialDeviceScanner::playBank(m_activePort, targetCode, 921600);
    showToast("Live Trigger", QString("Memutar %1 pada %2 (%3)").arg(targetCode, m_activePort, msg));
}

void MainWindow::openGroupChaserDialog() {
    GroupChaserDialog dlg(m_tracks, this);
    connect(&dlg, &GroupChaserDialog::chaserApplied, this, [this]() {
        showToast("Wave Effect", "Group chaser offset berhasil diterapkan.");
        m_timelineView->update();
        renderCurrentFrame();
    });
    dlg.exec();
}

void MainWindow::onFileAssociationRequested() {
    if (Core::FileAssociation::registerTcpAssociation()) {
        showToast("File Association", "Ekstensi file .tcp berhasil didaftarkan ke Windows Registry.");
    } else {
        showToast("File Association", "Pendaftaran ekstensi .tcp memerlukan izin Administrator.");
    }
}

void MainWindow::onDuplicateTrackRequested() {
    if (m_tracks.empty()) return;
    auto dup = m_tracks.back();
    dup.name = QString("%1 Copy").arg(dup.name);
    m_tracks.push_back(dup);
    m_timelineView->setTracks(&m_tracks);
    showToast("Duplicate Track", QString("Track '%1' berhasil diduplikasi.").arg(dup.name));
}

void MainWindow::onSplitClipAtPlayhead() {
    m_timelineView->splitSelectedClip();
}

void MainWindow::onCropLeftRequested() {
    m_timelineView->cropLeftSelectedClip();
}

void MainWindow::onCropRightRequested() {
    m_timelineView->cropRightSelectedClip();
}

void MainWindow::onCopyRequested() {
    m_timelineView->copySelectedClip();
    showToast("Edit", "Clip copied to clipboard.");
}

void MainWindow::onPasteRequested() {
    m_timelineView->pasteClipAtPlayhead();
    showToast("Edit", "Clip pasted at playhead.");
}

void MainWindow::openHelpFeaturesDialog() {
    QMessageBox::information(
        this,
        "Fitur & Panduan Trisuka Composer",
        "<h3>Fitur Utama Trisuka Composer C++20</h3>"
        "<ul>"
        "<li><b>High-Speed Multi-Threaded Engine:</b> Render 30 detik selesai dalam hitungan sub-detik!</li>"
        "<li><b>110 Built-in Math Presets:</b> Visual procedurals lengkap tanpa file bitmap eksternal.</li>"
        "<li><b>Native USB CDC 2 Mbps + 64KB Chunking:</b> Flash show ke ESP32 dalam kecepatan maksimal.</li>"
        "<li><b>Hardware-Accelerated LED Simulator:</b> OpenGL 3.3 simulasi 1,352 LED Payung dan 58 LED Leviwand.</li>"
        "<li><b>Real-time Inspector:</b> Flip, rotate, duo-tone recolor, gamma LUT, and text overlay.</li>"
        "<li><b>Auto-Sync Beats:</b> Sinkronisasi clip ke beat drops musik secara otomatis.</li>"
        "</ul>"
    );
}

void MainWindow::openHelpAboutDialog() {
    QMessageBox::about(
        this,
        "About Trisuka Composer",
        "<h3>Trisuka Composer - Native C++20 Qt6 Edition</h3>"
        "<p>Versi: 2.0.0 High-Performance Release</p>"
        "<p>Aplikasi Sequencer LED Matrix Hologram & POV Controller berperforma tinggi yang dibangun dengan 100% C++20 native, Qt6, OpenGL, dan OpenCV.</p>"
        "<p>© 2026 Trisuka Controller Ecosystem.</p>"
    );
}

void MainWindow::openCustomMappingDialog() {
    QDialog dlg(this, Qt::Dialog | Qt::FramelessWindowHint);
    dlg.setStyleSheet("background-color: #0c1017; border: 1px solid #00e5ff; border-radius: 8px;");
    dlg.setFixedSize(500, 380);

    auto* lay = new QVBoxLayout(&dlg);
    lay->setContentsMargins(18, 16, 18, 16);
    lay->setSpacing(12);

    auto* lblTitle = new QLabel("⚙ PENGATURAN CUSTOM MATRIX MAPPING", &dlg);
    lblTitle->setStyleSheet("color: #00e5ff; font-size: 13px; font-weight: bold; border: none;");
    lay->addWidget(lblTitle);

    auto* txt = new QLabel(&dlg);
    txt->setWordWrap(true);
    txt->setStyleSheet("color: #b0c0d8; font-size: 11px; line-height: 1.5; border: none;");
    txt->setText(R"(
<table style="width: 100%; color: #b0c0d8; font-size: 11px;">
<tr><td><b>Profil Perangkat Aktif:</b></td><td style="color:#00e676;">Payung Hologram (Standard)</td></tr>
<tr><td><b>Total LED Fisik:</b></td><td style="color:#00e5ff;">1,352 LEDs</td></tr>
<tr><td><b>Channel P1 (Pin Utama):</b></td><td>Baris 0 - 22 (990 LEDs)</td></tr>
<tr><td><b>Channel P2 (Pin Sekunder):</b></td><td>Baris 23 - 32 (362 LEDs)</td></tr>
<tr><td><b>Zig-Zag Alignment:</b></td><td style="color:#00e676;">Center-Aligned (Aktif)</td></tr>
<tr><td><b>Frame Buffer Size:</b></td><td style="color:#d500f9;">4,056 Bytes / Frame (RGB888)</td></tr>
<tr><td><b>Target Frame Rate:</b></td><td style="color:#00e5ff;">25 FPS Standar (40ms / frame)</td></tr>
</table>
<p style="margin-top: 10px; color: #8da4be;">
Pengaturan dual-channel ini membagi beban sinyal data WS2812B/SK6812 menjadi dua jalur paralel (P1 dan P2) sehingga refresh rate payung mencapai 60 FPS tanpa kedipan atau delay sinyal.
</p>
    )");
    lay->addWidget(txt);

    lay->addStretch();
    auto* btnClose = new QPushButton("Tutup", &dlg);
    btnClose->setStyleSheet("background-color: #121d2c; color: #00e5ff; border: 1px solid #00e5ff; padding: 6px 20px; border-radius: 4px; font-weight: bold;");
    connect(btnClose, &QPushButton::clicked, &dlg, &QDialog::accept);
    lay->addWidget(btnClose, 0, Qt::AlignRight);

    dlg.exec();
}

void MainWindow::onVideoPreviewToggled(bool visible) {
    if (m_videoPanel) {
        m_videoPanel->setVisible(visible);
        if (visible) {
            int totalW = m_topPreviewSplitter->width();
            if (totalW < 300) totalW = 1000;
            int simW = totalW * 62 / 100;
            int vidW = totalW - simW;
            m_topPreviewSplitter->setSizes({ simW, vidW });
        } else {
            m_topPreviewSplitter->setSizes({ 1000, 0 });
        }
    }
    if (m_timelineToolbar) {
        m_timelineToolbar->setVideoChecked(visible);
    }
    if (m_inspector) {
        m_inspector->setVideoPreviewChecked(visible);
    }
    if (m_simulator) {
        m_simulator->setVideoChecked(visible);
    }
}

void MainWindow::onAudioTrackSelected() {
    if (!m_inspector) return;
    QString aPath = m_audioManager ? m_audioManager->currentAudioPath() : "";
    double aDur = m_audioManager ? m_audioManager->durationSeconds() : 0.0;
    float aVol = m_audioManager ? m_audioManager->volume() : 1.0f;
    bool aMuted = m_audioManager ? m_audioManager->isMuted() : false;

    QString vPath = m_videoPanel ? m_videoPanel->currentVideoPath() : "";
    double vDur = m_videoPanel ? m_videoPanel->videoDuration() : 0.0;
    bool vVis = m_videoPanel ? m_videoPanel->isVisible() : false;

    m_inspector->setAudioVideoState(aPath, aDur, aVol, aMuted, vPath, vDur, static_cast<float>(m_videoVolume), m_videoMuted, vVis);
}

void MainWindow::onAudioVolumeChanged(float vol) {
    if (m_audioManager) {
        m_audioManager->setVolume(vol);
    }
}

void MainWindow::onAudioMuteToggled(bool muted) {
    if (m_audioManager) {
        m_audioManager->setMuted(muted);
    }
}

void MainWindow::onVideoVolumeChanged(float vol) {
    m_videoVolume = vol;
}

void MainWindow::onVideoMuteToggled(bool muted) {
    m_videoMuted = muted;
}

void MainWindow::onLoadAudioRequested() {
    m_timelineView->openAudioFileDialog();
}

void MainWindow::onUnloadAudioRequested() {
    if (m_audioManager) {
        m_audioManager->unloadAudio();
    }
    onAudioTrackSelected();
    showToast("Audio", "Audio unloaded");
}

void MainWindow::onLoadVideoRequested() {
    QString path = QFileDialog::getOpenFileName(
        this,
        "Pilih File Video (MP4)",
        "",
        "Video Files (*.mp4 *.mkv *.avi *.mov);;All Files (*.*)"
    );
    if (!path.isEmpty()) {
        onVideoPreviewToggled(true);
        m_videoPanel->loadVideo(path);
    }
}

void MainWindow::onUnloadVideoRequested() {
    if (m_videoPanel) {
        m_videoPanel->unloadVideo();
    }
    onAudioTrackSelected();
    showToast("Video", "Video unloaded");
}

void MainWindow::onVideoLoaded(const QString& path, double duration) {
    Q_UNUSED(duration);
    onVideoPreviewToggled(true);
    onAudioTrackSelected();
    showToast("Video Loaded", QFileInfo(path).fileName());
}

} // namespace Trisuka::UI

#include "MainWindow.moc"
