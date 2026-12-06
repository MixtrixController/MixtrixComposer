#include "FloatingSplashScreen.hpp"
#include <QGuiApplication>
#include <QScreen>
#include <QPixmap>
#include <QFileInfo>
#include <QCoreApplication>

namespace Trisuka::UI {

FloatingSplashScreen::FloatingSplashScreen(QWidget* parent) : QWidget(parent) {
    setWindowFlags(Qt::FramelessWindowHint | Qt::WindowStaysOnTopHint | Qt::SplashScreen);
    setAttribute(Qt::WA_TranslucentBackground, true);
    setFixedSize(600, 260);

    // Center on primary screen
    if (auto* screen = QGuiApplication::primaryScreen()) {
        auto geom = screen->geometry();
        move((geom.width() - 600) / 2, (geom.height() - 260) / 2);
    }

    auto* mainLayout = new QVBoxLayout(this);
    mainLayout->setContentsMargins(10, 10, 10, 10);

    // Card Container with Glassmorphism Border & Glow
    m_card = new QFrame(this);
    m_card->setStyleSheet(R"(
        QFrame {
            background-color: #0b0e14;
            border: 1.5px solid #1f2a3e;
            border-radius: 12px;
        }
    )");

    auto* cardLayout = new QVBoxLayout(m_card);
    cardLayout->setContentsMargins(28, 22, 28, 22);
    cardLayout->setSpacing(14);

    // 1. Header Banner Image
    m_lblBanner = new QLabel(m_card);
    m_lblBanner->setAlignment(Qt::AlignCenter);
    m_lblBanner->setStyleSheet("background: transparent; border: none;");

    QString appDir = QCoreApplication::applicationDirPath();
    QStringList candidates = {
        appDir + "/assets/icons/header_banner.png",
        appDir + "/../assets/icons/header_banner.png",
        appDir + "/../../assets/icons/header_banner.png"
    };

    QString bannerPath;
    for (const auto& c : candidates) {
        if (QFileInfo::exists(c)) {
            bannerPath = c;
            break;
        }
    }

    if (!bannerPath.isEmpty()) {
        QPixmap pix(bannerPath);
        m_lblBanner->setPixmap(pix.scaledToHeight(68, Qt::SmoothTransformation));
    } else {
        m_lblBanner->setText("TRISUKA COMPOSER");
        m_lblBanner->setStyleSheet("color: #00e5ff; font-size: 20px; font-weight: bold; background: transparent; border: none; font-family: 'Inter', sans-serif;");
    }
    cardLayout->addWidget(m_lblBanner);

    cardLayout->addStretch();

    // 2. Status Label
    m_lblStatus = new QLabel("Memuat Trisuka Engine...", m_card);
    m_lblStatus->setAlignment(Qt::AlignCenter);
    m_lblStatus->setStyleSheet(R"(
        color: #8da4be;
        font-size: 11px;
        font-weight: 500;
        background: transparent;
        border: none;
        font-family: 'JetBrains Mono', Consolas, sans-serif;
    )");
    cardLayout->addWidget(m_lblStatus);

    // 3. Slim Neon Cyan Progress Bar
    m_progressBar = new QProgressBar(m_card);
    m_progressBar->setFixedHeight(5);
    m_progressBar->setTextVisible(false);
    m_progressBar->setStyleSheet(R"(
        QProgressBar {
            background-color: #121824;
            border: none;
            border-radius: 2px;
        }
        QProgressBar::chunk {
            background-color: qlineargradient(x1:0, y1:0, x2:1, y2:0, stop:0 #00e5ff, stop:1 #00e676);
            border-radius: 2px;
        }
    )");
    cardLayout->addWidget(m_progressBar);

    mainLayout->addWidget(m_card);

    // Setup 4 animation steps (1:1 with Python)
    m_steps = {
        {20, "Memuat Engine LED & Modul Sampling..."},
        {45, "Menyiapkan Aset Library & Generator..."},
        {75, "Menginisialisasi USB Serial Scanner..."},
        {100, "Siap! Membuka Trisuka Composer..."}
    };

    m_animTimer = new QTimer(this);
    m_animTimer->setInterval(25);
    connect(m_animTimer, &QTimer::timeout, this, &FloatingSplashScreen::onTick);
}

void FloatingSplashScreen::setProgress(int val, const QString& text) {
    m_currProgress = val;
    m_progressBar->setValue(val);
    if (!text.isEmpty()) {
        m_lblStatus->setText(text);
    }
}

void FloatingSplashScreen::startLoading() {
    show();
    m_animTimer->start();
}

void FloatingSplashScreen::onTick() {
    if (m_stepIdx < m_steps.size()) {
        const auto& step = m_steps[m_stepIdx];
        if (m_currProgress < step.progress) {
            m_currProgress += 2;
            m_progressBar->setValue(m_currProgress);
            m_lblStatus->setText(step.text);
        } else {
            m_stepIdx++;
        }
    } else {
        m_animTimer->stop();
        emit finished();
        close();
    }
}

} // namespace Trisuka::UI
