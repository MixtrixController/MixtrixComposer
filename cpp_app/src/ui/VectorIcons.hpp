#pragma once
#include <QPushButton>
#include <QWidget>
#include <QString>

namespace Trisuka::UI {

class VectorButton : public QPushButton {
    Q_OBJECT
public:
    enum class IconType {
        Play,
        Pause,
        Stop,
        Loop,
        Undo,
        Redo,
        ZoomIn,
        ZoomOut,
        ImportMedia,
        CloseX
    };

    explicit VectorButton(IconType type, QWidget* parent = nullptr, int size = 30, const QString& tooltip = "");
    void setIconType(IconType type);

protected:
    void paintEvent(QPaintEvent* event) override;

private:
    IconType m_type;
    int m_size;
};

class SunBrightnessIcon : public QWidget {
    Q_OBJECT
public:
    explicit SunBrightnessIcon(QWidget* parent = nullptr, int size = 22);
protected:
    void paintEvent(QPaintEvent* event) override;
private:
    int m_size;
};

class MagnetIconWidget : public QWidget {
    Q_OBJECT
public:
    explicit MagnetIconWidget(QWidget* parent = nullptr, int size = 16);
protected:
    void paintEvent(QPaintEvent* event) override;
private:
    int m_size;
};

} // namespace Trisuka::UI
