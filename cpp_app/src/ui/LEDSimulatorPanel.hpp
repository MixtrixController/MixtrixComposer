#pragma once

#include <QFrame>
#include <QPushButton>
#include <QCheckBox>
#include <QStackedWidget>
#include <QLabel>
#include "../gl/SimulatorGLWidget.hpp"

namespace Trisuka::UI {

class LEDSimulatorPanel : public QFrame {
    Q_OBJECT
public:
    explicit LEDSimulatorPanel(QWidget* parent = nullptr);

    GL::SimulatorGLWidget* glWidget() const { return m_glWidget; }
    void setPlayheadTime(double timeSec);
    void setSampleImage(const QImage& img);
    void setMultiTracks(const std::vector<GL::SimTrackData>& tracks) {
        if (m_glWidget) m_glWidget->setMultiTracks(tracks);
    }
    void setActiveDevice(bool active);
    void setDeviceType(const QString& type);
    void setTrackName(const QString& name);
    void setVideoChecked(bool checked);

signals:
    void modeChanged(GL::SimulatorMode mode);
    void videoToggled(bool checked);

private:
    void setupUI();

    // Umbrella Controls
    QWidget* m_umbrellaModeContainer = nullptr;
    QPushButton* m_btnDome = nullptr;
    QPushButton* m_btnLinear = nullptr;
    QCheckBox* m_chkGuides = nullptr;
    QLabel* m_lblLegendP1 = nullptr;
    QLabel* m_lblLegendP2 = nullptr;

    // Leviwand Controls
    QWidget* m_leviwandModeContainer = nullptr;
    QPushButton* m_btnOrbit = nullptr;
    QPushButton* m_btnSpin = nullptr;
    QPushButton* m_btnVertical = nullptr;

    // Universal 3D Button
    QPushButton* m_btn3DOrbit = nullptr;

    QStackedWidget* m_stackWidget = nullptr;
    QLabel* m_emptyLabel = nullptr;
    GL::SimulatorGLWidget* m_glWidget = nullptr;
    QCheckBox* m_chkVideo = nullptr;
};

} // namespace Trisuka::UI
