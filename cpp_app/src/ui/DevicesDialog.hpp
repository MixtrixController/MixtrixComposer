#pragma once

#include <QDialog>
#include <QVBoxLayout>
#include <QHBoxLayout>
#include <QLabel>
#include <QPushButton>
#include <QScrollArea>
#include <QPoint>
#include <QMouseEvent>
#include "../core/SerialUploader.hpp"

namespace Trisuka::UI {

class DevicesDialog : public QDialog {
    Q_OBJECT
public:
    explicit DevicesDialog(QWidget* parent = nullptr);

public slots:
    void refreshDevices();

protected:
    void mousePressEvent(QMouseEvent* event) override;
    void mouseMoveEvent(QMouseEvent* event) override;
    void mouseReleaseEvent(QMouseEvent* event) override;

private:
    QFrame* m_card = nullptr;
    QScrollArea* m_scrollArea = nullptr;
    QWidget* m_container = nullptr;
    QVBoxLayout* m_cardsLayout = nullptr;
    QLabel* m_lblStatus = nullptr;
    QPushButton* m_btnRefresh = nullptr;
    QPoint m_dragPos;
    bool m_dragging = false;

    void addDeviceCard(const Trisuka::Core::DeviceInfo& info);
};

} // namespace Trisuka::UI
