#include "TopMenuBar.hpp"
#include <QHBoxLayout>
#include <QAction>
#include <QKeySequence>
#include <QPixmap>
#include <QCoreApplication>
#include <QFileInfo>

namespace Trisuka::UI {

TopMenuBar::TopMenuBar(QWidget* parent) : QWidget(parent) {
    setObjectName("topMenuBarWidget");
    setFixedHeight(38);

    auto* layout = new QHBoxLayout(this);
    layout->setContentsMargins(8, 0, 8, 0);
    layout->setSpacing(10);

    // Brand logo banner on far left
    QString appDir = QCoreApplication::applicationDirPath();
    QStringList bannerPaths = {
        appDir + "/assets/icons/header_banner.png",
        appDir + "/../assets/icons/header_banner.png",
        appDir + "/../../assets/icons/header_banner.png"
    };

    QString bannerPath;
    for (const auto& p : bannerPaths) {
        if (QFileInfo::exists(p)) {
            bannerPath = p;
            break;
        }
    }

    if (!bannerPath.isEmpty()) {
        auto* lblHeader = new QLabel(this);
        QPixmap pix(bannerPath);
        lblHeader->setPixmap(pix.scaledToHeight(22, Qt::SmoothTransformation));
        lblHeader->setStyleSheet("margin-right: 6px; background: transparent; border: none;");
        layout->addWidget(lblHeader);
    } else {
        QStringList iconPaths = {
            appDir + "/assets/icons/app_icon.png",
            appDir + "/../assets/icons/app_icon.png",
            appDir + "/../../assets/icons/app_icon.png"
        };
        QString iconPath;
        for (const auto& p : iconPaths) {
            if (QFileInfo::exists(p)) {
                iconPath = p;
                break;
            }
        }
        if (!iconPath.isEmpty()) {
            auto* lblLogo = new QLabel(this);
            QPixmap pix(iconPath);
            lblLogo->setPixmap(pix.scaled(24, 24, Qt::KeepAspectRatio, Qt::SmoothTransformation));
            lblLogo->setStyleSheet("margin-right: 6px; background: transparent; border: none;");
            layout->addWidget(lblLogo);
        }
    }

    m_menuBar = new QMenuBar(this);
    m_menuBar->setStyleSheet("background: transparent; border: none;");
    layout->addWidget(m_menuBar);

    setupMenus();

    layout->addStretch();

    // Right side Action Buttons: Devices & Render
    m_btnDevices = new QPushButton("Devices", this);
    m_btnDevices->setObjectName("topActionBtn");
    m_btnDevices->setCursor(Qt::PointingHandCursor);
    m_btnDevices->setStyleSheet(R"(
        QPushButton#topActionBtn {
            background-color: #0c1017;
            color: #00e5ff;
            border: 1px solid #00e5ff;
            border-radius: 6px;
            padding: 4px 14px;
            font-size: 11px;
            font-weight: bold;
        }
        QPushButton#topActionBtn:hover {
            background-color: rgba(0, 229, 255, 0.18);
        }
    )");
    connect(m_btnDevices, &QPushButton::clicked, this, &TopMenuBar::devicesClicked);
    layout->addWidget(m_btnDevices);

    m_btnRender = new QPushButton("Render", this);
    m_btnRender->setObjectName("topUploadBtn");
    m_btnRender->setCursor(Qt::PointingHandCursor);
    m_btnRender->setStyleSheet(R"(
        QPushButton#topUploadBtn {
            background-color: #d500f9;
            color: #ffffff;
            border: 1px solid #d500f9;
            border-radius: 6px;
            padding: 4px 16px;
            font-size: 11px;
            font-weight: bold;
        }
        QPushButton#topUploadBtn:hover {
            background-color: #ff007f;
            border-color: #ff3399;
        }
    )");
    connect(m_btnRender, &QPushButton::clicked, this, &TopMenuBar::renderClicked);
    layout->addWidget(m_btnRender);
}

void TopMenuBar::updateRecentMenu(const QStringList& recentFiles) {
    if (!m_recentMenu) return;
    m_recentMenu->clear();
    if (recentFiles.isEmpty()) {
        auto* emptyAct = m_recentMenu->addAction("(No recent files)");
        emptyAct->setEnabled(false);
        return;
    }
    for (const auto& path : recentFiles) {
        auto* act = m_recentMenu->addAction(path);
        connect(act, &QAction::triggered, this, [this, path]() {
            emit openRecentTriggered(path);
        });
    }
}

void TopMenuBar::updateAutosaveMenu(const QStringList& autosaveFiles) {
    if (!m_autosaveMenu) return;
    m_autosaveMenu->clear();
    if (autosaveFiles.isEmpty()) {
        auto* emptyAct = m_autosaveMenu->addAction("(No autosave snapshots)");
        emptyAct->setEnabled(false);
        return;
    }
    for (const auto& path : autosaveFiles) {
        QFileInfo fi(path);
        auto* act = m_autosaveMenu->addAction(fi.fileName());
        connect(act, &QAction::triggered, this, [this, path]() {
            emit openAutosaveTriggered(path);
        });
    }
}

void TopMenuBar::setupMenus() {
    // 1. File Menu
    m_fileMenu = m_menuBar->addMenu("File");
    auto* actNew = m_fileMenu->addAction("New");
    actNew->setShortcut(QKeySequence("Ctrl+N"));
    connect(actNew, &QAction::triggered, this, &TopMenuBar::newProjectTriggered);

    auto* actOpen = m_fileMenu->addAction("Open...");
    actOpen->setShortcut(QKeySequence("Ctrl+O"));
    connect(actOpen, &QAction::triggered, this, &TopMenuBar::openProjectTriggered);

    m_recentMenu = m_fileMenu->addMenu("Open Recent");
    auto* emptyRecent = m_recentMenu->addAction("(No recent files)");
    emptyRecent->setEnabled(false);

    m_autosaveMenu = m_fileMenu->addMenu("Open Autosave");
    auto* emptyAuto = m_autosaveMenu->addAction("(No autosave files)");
    emptyAuto->setEnabled(false);

    auto* actImport = m_fileMenu->addAction("Import...");
    actImport->setShortcut(QKeySequence("Ctrl+I"));
    connect(actImport, &QAction::triggered, this, &TopMenuBar::importTriggered);

    m_fileMenu->addSeparator();

    auto* actSave = m_fileMenu->addAction("Save");
    actSave->setShortcut(QKeySequence("Ctrl+S"));
    connect(actSave, &QAction::triggered, this, &TopMenuBar::saveProjectTriggered);

    auto* actSaveAs = m_fileMenu->addAction("Save As...");
    actSaveAs->setShortcut(QKeySequence("Ctrl+Shift+S"));
    connect(actSaveAs, &QAction::triggered, this, &TopMenuBar::saveAsProjectTriggered);

    auto* exportSub = m_fileMenu->addMenu("Export");
    auto* actExport = exportSub->addAction("Export Project Package (.tcp bundle)");
    connect(actExport, &QAction::triggered, this, &TopMenuBar::exportBundleTriggered);

    // 2. Media Menu
    m_mediaMenu = m_menuBar->addMenu("Media");
    auto* actAddImg = m_mediaMenu->addAction("Add Image...");
    connect(actAddImg, &QAction::triggered, this, &TopMenuBar::addImageTriggered);

    auto* actAddVid = m_mediaMenu->addAction("Add Video...");
    connect(actAddVid, &QAction::triggered, this, &TopMenuBar::addVideoTriggered);

    auto* actImpLib = m_mediaMenu->addAction("Import Media Library...");
    connect(actImpLib, &QAction::triggered, this, &TopMenuBar::importMediaTriggered);

    m_mediaMenu->addSeparator();

    auto* actImpAud = m_mediaMenu->addAction("Import Audio (WAV/MP3)...");
    connect(actImpAud, &QAction::triggered, this, &TopMenuBar::importAudioTriggered);

    // 3. Edit Menu
    m_editMenu = m_menuBar->addMenu("Edit");
    auto* actUndo = m_editMenu->addAction("Undo");
    actUndo->setShortcut(QKeySequence("Ctrl+Z"));
    connect(actUndo, &QAction::triggered, this, &TopMenuBar::undoTriggered);

    auto* actRedo = m_editMenu->addAction("Redo");
    actRedo->setShortcut(QKeySequence("Ctrl+Shift+Z"));
    connect(actRedo, &QAction::triggered, this, &TopMenuBar::redoTriggered);

    m_editMenu->addSeparator();

    auto* actCopy = m_editMenu->addAction("Copy");
    actCopy->setShortcut(QKeySequence("Ctrl+C"));
    connect(actCopy, &QAction::triggered, this, &TopMenuBar::copyTriggered);

    auto* actPaste = m_editMenu->addAction("Paste");
    actPaste->setShortcut(QKeySequence("Ctrl+V"));
    connect(actPaste, &QAction::triggered, this, &TopMenuBar::pasteTriggered);

    auto* actSelAll = m_editMenu->addAction("Select All");
    actSelAll->setShortcut(QKeySequence("Ctrl+A"));
    connect(actSelAll, &QAction::triggered, this, &TopMenuBar::selectAllTriggered);

    m_editMenu->addSeparator();

    auto* actSlice = m_editMenu->addAction("Slice / Split Material (S)");
    actSlice->setShortcut(QKeySequence("S"));
    connect(actSlice, &QAction::triggered, this, &TopMenuBar::sliceTriggered);

    auto* actCropR = m_editMenu->addAction("Crop Right (W)");
    actCropR->setShortcut(QKeySequence("W"));
    connect(actCropR, &QAction::triggered, this, &TopMenuBar::cropRightTriggered);

    auto* actCropL = m_editMenu->addAction("Crop Left (Q)");
    actCropL->setShortcut(QKeySequence("Q"));
    connect(actCropL, &QAction::triggered, this, &TopMenuBar::cropLeftTriggered);

    m_editMenu->addSeparator();

    auto* actAutoSync = m_editMenu->addAction("Auto-Sync to Beat Drops (Ctrl+B)");
    actAutoSync->setShortcut(QKeySequence("Ctrl+B"));
    connect(actAutoSync, &QAction::triggered, this, &TopMenuBar::autoSyncBeatsTriggered);

    // 4. Device Menu
    m_deviceMenu = m_menuBar->addMenu("Device");
    auto* actAddPayung = m_deviceMenu->addAction("+ Add Payung (1,352 LEDs)");
    connect(actAddPayung, &QAction::triggered, this, &TopMenuBar::addUmbrellaTrackTriggered);

    auto* actAddWand = m_deviceMenu->addAction("+ Add Leviwand (58 LEDs)");
    connect(actAddWand, &QAction::triggered, this, &TopMenuBar::addLeviwandTrackTriggered);

    auto* actDupDevice = m_deviceMenu->addAction("Duplicate Active Device");
    actDupDevice->setShortcut(QKeySequence("Ctrl+D"));
    connect(actDupDevice, &QAction::triggered, this, &TopMenuBar::duplicateTrackTriggered);

    // 5. Tools Menu
    m_toolsMenu = m_menuBar->addMenu("Tools");
    auto* actChaser = m_toolsMenu->addAction("Multi-Device Group Chaser / Wave Effect...");
    connect(actChaser, &QAction::triggered, this, &TopMenuBar::groupChaserTriggered);

    m_toolsMenu->addSeparator();

    auto* actToolsRender = m_toolsMenu->addAction("Render to Controller Bank (U)...");
    actToolsRender->setShortcut(QKeySequence("U"));
    connect(actToolsRender, &QAction::triggered, this, &TopMenuBar::renderClicked);

    m_toolsMenu->addSeparator();

    auto* actAssoc = m_toolsMenu->addAction("Asosiasikan File .tcp ke Windows Explorer");
    connect(actAssoc, &QAction::triggered, this, &TopMenuBar::fileAssociationTriggered);

    // 6. Help Menu
    m_helpMenu = m_menuBar->addMenu("Help");
    auto* actFeatures = m_helpMenu->addAction("Fitur-Fitur Trisuka Controller");
    connect(actFeatures, &QAction::triggered, this, &TopMenuBar::helpFeaturesClicked);
    auto* actAbout = m_helpMenu->addAction("About Trisuka Composer");
    connect(actAbout, &QAction::triggered, this, &TopMenuBar::helpAboutClicked);
}

} // namespace Trisuka::UI
