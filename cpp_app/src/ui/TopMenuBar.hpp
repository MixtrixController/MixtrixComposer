#pragma once
#include <QWidget>
#include <QMenuBar>
#include <QPushButton>
#include <QLabel>
#include <QStringList>

namespace Trisuka::UI {

class TopMenuBar : public QWidget {
    Q_OBJECT
public:
    explicit TopMenuBar(QWidget* parent = nullptr);

    void updateRecentMenu(const QStringList& recentFiles);
    void updateAutosaveMenu(const QStringList& autosaveFiles);

signals:
    void newProjectTriggered();
    void openProjectTriggered();
    void openRecentTriggered(const QString& filePath);
    void openAutosaveTriggered(const QString& filePath);
    void importTriggered();
    void saveProjectTriggered();
    void saveAsProjectTriggered();
    void exportBundleTriggered();

    void importMediaTriggered();
    void addImageTriggered();
    void addVideoTriggered();
    void importAudioTriggered();

    void undoTriggered();
    void redoTriggered();
    void copyTriggered();
    void pasteTriggered();
    void selectAllTriggered();
    void sliceTriggered();
    void cropRightTriggered();
    void cropLeftTriggered();
    void autoSyncBeatsTriggered();

    void addUmbrellaTrackTriggered();
    void addLeviwandTrackTriggered();
    void duplicateTrackTriggered();
    void groupChaserTriggered();
    void fileAssociationTriggered();

    void devicesClicked();
    void renderClicked();
    void helpFeaturesClicked();
    void helpAboutClicked();

private:
    void setupMenus();

    QMenuBar* m_menuBar = nullptr;
    QMenu* m_fileMenu = nullptr;
    QMenu* m_recentMenu = nullptr;
    QMenu* m_autosaveMenu = nullptr;
    QMenu* m_mediaMenu = nullptr;
    QMenu* m_editMenu = nullptr;
    QMenu* m_deviceMenu = nullptr;
    QMenu* m_toolsMenu = nullptr;
    QMenu* m_helpMenu = nullptr;

    QPushButton* m_btnDevices = nullptr;
    QPushButton* m_btnRender = nullptr;
};

} // namespace Trisuka::UI
