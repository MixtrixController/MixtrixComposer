#pragma once
#include <QWidget>
#include <QPushButton>
#include <QLabel>
#include <QComboBox>
#include <QCheckBox>
#include <QMenu>
#include "VectorIcons.hpp"

namespace Trisuka::UI {

class TimelineToolbar : public QWidget {
    Q_OBJECT
public:
    explicit TimelineToolbar(QWidget* parent = nullptr);
    void setTime(double seconds);
    void setRange(double startSec, double endSec);
    void setBankPlayState(bool isConnected, const QList<int>& bankCounts = {});
    void setVideoChecked(bool checked);

signals:
    void addDeviceRequested(const QString& name, const QString& type);
    void playBankRequested(const QString& targetCode);
    void playClicked();
    void pauseClicked();
    void stopClicked();
    void undoClicked();
    void redoClicked();
    void zoomInClicked();
    void zoomOutClicked();
    void loopToggled(bool enabled);
    void beatGridToggled(bool enabled);
    void magnetToggled(bool enabled);
    void brightnessChanged(float factor);
    void videoToggled(bool enabled);

private:
    void setupUI();
    void updateBankPlayButtonState();

    bool m_isDeviceConnected = false;
    QList<int> m_bankCounts = {0, 0, 0, 0};

    QPushButton* m_btnNewDevice;
    QMenu* m_menuNewDevice;

    QLabel* m_lblTime;
    VectorButton* m_btnPlay;
    VectorButton* m_btnPause;
    VectorButton* m_btnStop;

    QLabel* m_lblStartRange;
    QLabel* m_lblEndRange;

    QPushButton* m_btnPlayBank;
    QComboBox* m_comboPlayBank;

    SunBrightnessIcon* m_iconSun;
    QComboBox* m_comboBrightness;

    VectorButton* m_btnLoop;
    QPushButton* m_btnBeatGrid;
    QCheckBox* m_chkMagnet;

    VectorButton* m_btnUndo;
    VectorButton* m_btnRedo;
    VectorButton* m_btnZoomOut;
    VectorButton* m_btnZoomIn;
    QCheckBox* m_chkVideo;
};

} // namespace Trisuka::UI
