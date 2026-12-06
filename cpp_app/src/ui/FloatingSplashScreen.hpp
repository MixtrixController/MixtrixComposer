#pragma once
#include <QWidget>
#include <QFrame>
#include <QLabel>
#include <QProgressBar>
#include <QVBoxLayout>
#include <QTimer>
#include <vector>

namespace Trisuka::UI {

class FloatingSplashScreen : public QWidget {
    Q_OBJECT
public:
    explicit FloatingSplashScreen(QWidget* parent = nullptr);
    ~FloatingSplashScreen() override = default;

    void startLoading();
    void setProgress(int val, const QString& text = "");

signals:
    void finished();

private slots:
    void onTick();

private:
    struct Step {
        int progress;
        QString text;
    };

    QFrame* m_card = nullptr;
    QLabel* m_lblBanner = nullptr;
    QLabel* m_lblStatus = nullptr;
    QProgressBar* m_progressBar = nullptr;
    QTimer* m_animTimer = nullptr;

    int m_currProgress = 0;
    size_t m_stepIdx = 0;
    std::vector<Step> m_steps;
};

} // namespace Trisuka::UI
