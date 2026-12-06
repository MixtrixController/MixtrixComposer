#pragma once

#include <QDialog>
#include <QFrame>
#include <QCheckBox>
#include <QRadioButton>
#include <QButtonGroup>
#include <QDoubleSpinBox>
#include <QSlider>
#include <QPoint>
#include <vector>
#include "model/DeviceTrack.hpp"

namespace Trisuka::UI {

class GroupChaserDialog : public QDialog {
    Q_OBJECT
public:
    explicit GroupChaserDialog(std::vector<Model::DeviceTrack>& tracks, QWidget* parent = nullptr);

signals:
    void chaserApplied();

protected:
    void mousePressEvent(QMouseEvent* event) override;
    void mouseMoveEvent(QMouseEvent* event) override;
    void mouseReleaseEvent(QMouseEvent* event) override;
    void keyPressEvent(QKeyEvent* event) override;

private slots:
    void applyChaser();

private:
    std::vector<Model::DeviceTrack>& m_tracks;
    QFrame* m_card = nullptr;
    std::vector<std::pair<Model::DeviceTrack*, QCheckBox*>> m_trackCheckboxes;
    QRadioButton* m_rbForward = nullptr;
    QRadioButton* m_rbReverse = nullptr;
    QRadioButton* m_rbCenter = nullptr;
    QDoubleSpinBox* m_spinDelay = nullptr;
    QSlider* m_sliderDelay = nullptr;

    bool m_dragging = false;
    QPoint m_dragPos;
};

} // namespace Trisuka::UI
