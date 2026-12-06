#include <QApplication>
#include <QTimer>
#include <QPixmap>
#include <QPainter>
#include <QMimeData>
#include <QJsonObject>
#include <QJsonDocument>
#include <QDropEvent>
#include <QIcon>
#include <QFileInfo>
#include <QDir>
#include <QCoreApplication>
#include "ui/MainWindow.hpp"
#include "ui/Theme.hpp"
#include "ui/FloatingSplashScreen.hpp"
#include "core/FileAssociation.hpp"
#include "test/SystemAuditRunner.hpp"

int main(int argc, char* argv[]) {
    QApplication app(argc, argv);
    app.setApplicationName("Trisuka Composer");
    app.setOrganizationName("Trisuka Tech");
    app.setApplicationVersion("5.0 Native C++20");

    // Resolve app icon path
    QString appDir = QCoreApplication::applicationDirPath();
    QStringList iconCandidates = {
        appDir + "/assets/icons/app_icon.png",
        appDir + "/../assets/icons/app_icon.png",
        appDir + "/../../assets/icons/app_icon.png"
    };

    QString iconPath;
    for (const auto& c : iconCandidates) {
        if (QFileInfo::exists(c)) {
            iconPath = c;
            break;
        }
    }

    if (!iconPath.isEmpty()) {
        QIcon appIcon(iconPath);
        app.setWindowIcon(appIcon);
    }

    // Automatically register .tcp file extension in Windows HKCU registry
    try {
        Trisuka::Core::FileAssociation::registerTcpAssociation();
    } catch (...) {}

    // Apply 1:1 Cyberpunk Dark Obsidian QSS Theme
    app.setStyleSheet(Trisuka::UI::Theme::getCyberpunkThemeQSS());

    if (app.arguments().contains("--run-full-audit")) {
        auto results = Trisuka::Test::SystemAuditRunner::runFullSystemAudit();
        QString report = Trisuka::Test::SystemAuditRunner::generateAuditReport(results);
        Trisuka::Test::SystemAuditRunner::saveAuditReport("C:/Users/mikai/.gemini/antigravity/brain/c5429790-554e-4e42-bbd4-23d7aad74675/Full_System_Audit_Report.md", report);
        QTextStream(stdout) << report << "\n";
        return 0;
    }

    Trisuka::UI::MainWindow window;
    if (!iconPath.isEmpty()) {
        window.setWindowIcon(QIcon(iconPath));
    }

    bool isTestMode = false;
    for (int i = 1; i < argc; ++i) {
        QString a = QString::fromLocal8Bit(argv[i]);
        if (a.startsWith("--")) {
            isTestMode = true;
            break;
        }
    }

    if (isTestMode) {
        window.show();

        if (app.arguments().contains("--screenshot")) {
            QTimer::singleShot(1500, [&window, &app]() {
                QPixmap pix = window.grab();
                pix.save("C:/Users/mikai/.gemini/antigravity/brain/c5429790-554e-4e42-bbd4-23d7aad74675/cpp_window_capture.png");
                pix.save("C:/Users/mikai/.gemini/antigravity/brain/c5429790-554e-4e42-bbd4-23d7aad74675/cpp_theme_cards_verification.png");
                app.quit();
            });
        } else if (app.arguments().contains("--render-dialog")) {
            QTimer::singleShot(800, []() {
                QWidget* modal = QApplication::activeModalWidget();
                if (modal) {
                    QPixmap pix = modal->grab();
                    pix.save("C:/Users/mikai/.gemini/antigravity/brain/c5429790-554e-4e42-bbd4-23d7aad74675/cpp_render_dialog_capture.png");
                    modal->close();
                }
                QApplication::quit();
            });
            QTimer::singleShot(100, [&window]() {
                window.openRenderDialog();
            });
        } else if (app.arguments().contains("--devices-dialog")) {
            QTimer::singleShot(800, []() {
                QWidget* modal = QApplication::activeModalWidget();
                if (modal) {
                    QPixmap pix = modal->grab();
                    pix.save("C:/Users/mikai/.gemini/antigravity/brain/c5429790-554e-4e42-bbd4-23d7aad74675/cpp_devices_dialog_capture.png");
                    modal->close();
                }
                QApplication::quit();
            });
            QTimer::singleShot(100, [&window]() {
                window.openDevicesDialog();
            });
        } else if (app.arguments().contains("--chaser-dialog")) {
            QTimer::singleShot(100, [&window]() {
                window.onAddDevice("Payung 1", "UMBRELLA");
                window.onAddDevice("Payung 2", "UMBRELLA");
                window.openGroupChaserDialog();
            });
            QTimer::singleShot(800, []() {
                QWidget* modal = QApplication::activeModalWidget();
                if (modal) {
                    QPixmap pix = modal->grab();
                    pix.save("C:/Users/mikai/.gemini/antigravity/brain/c5429790-554e-4e42-bbd4-23d7aad74675/cpp_chaser_dialog_capture.png");
                    modal->close();
                }
                QApplication::quit();
            });
        } else if (app.arguments().contains("--test-clip")) {
            QTimer::singleShot(200, [&window]() {
                window.onAddDevice("Payung 1", "UMBRELLA");
                window.onAssetDoubleClicked("Rainbow", "color", "");
            });
            QTimer::singleShot(1500, [&window, &app]() {
                QPixmap pix = window.grab();
                pix.save("C:/Users/mikai/.gemini/antigravity/brain/c5429790-554e-4e42-bbd4-23d7aad74675/cpp_window_clip_capture.png");
                app.quit();
            });
        } else if (app.arguments().contains("--test-parity")) {
            QTimer::singleShot(200, [&window]() {
                window.onAddDevice("Payung 1", "UMBRELLA");
                window.onAssetDoubleClicked("Acoustic-Beat-Nodes.gif", "animation", "assets/animations/Acoustic-Beat-Nodes.gif");
                window.onAssetDoubleClicked("Rainbow", "color", "");
            });
            QTimer::singleShot(1500, [&window, &app]() {
                QPixmap pix = window.grab();
                if (window.simulator() && window.simulator()->glWidget()) {
                    QImage glImg = window.simulator()->glWidget()->grabFramebuffer();
                    QPoint glPos = window.simulator()->glWidget()->mapTo(&window, QPoint(0, 0));
                    QPainter p(&pix);
                    p.drawImage(glPos, glImg);
                    p.end();
                }
                pix.save("C:/Users/mikai/.gemini/antigravity/brain/c5429790-554e-4e42-bbd4-23d7aad74675/cpp_parity_verification.png");
                app.quit();
            });
        } else if (app.arguments().contains("--test-drop-floating")) {
            QTimer::singleShot(200, [&window]() {
                QMimeData mime;
                QJsonObject obj;
                obj["title"] = "Amethyst-Quartz-Shimmer.gif";
                obj["badge_text"] = "GIF";
                obj["asset_type"] = "animation";
                obj["asset_path"] = "assets/animations/Amethyst-Quartz-Shimmer.gif";
                obj["duration"] = 5.0;
                QJsonDocument doc(obj);
                mime.setData("application/x-trisuka-asset", doc.toJson(QJsonDocument::Compact));

                QDropEvent dropEv(QPointF(250, 20), Qt::CopyAction, &mime, Qt::LeftButton, Qt::NoModifier);
                window.timelineView()->tracksWidget()->dropEvent(&dropEv);
            });
            QTimer::singleShot(1500, [&window, &app]() {
                QPixmap pix = window.grab();
                if (window.simulator() && window.simulator()->glWidget()) {
                    QImage glImg = window.simulator()->glWidget()->grabFramebuffer();
                    QPoint glPos = window.simulator()->glWidget()->mapTo(&window, QPoint(0, 0));
                    QPainter p(&pix);
                    p.drawImage(glPos, glImg);
                    p.end();
                }
                pix.save("C:/Users/mikai/.gemini/antigravity/brain/c5429790-554e-4e42-bbd4-23d7aad74675/cpp_drop_verification.png");
                app.quit();
            });
        } else if (app.arguments().contains("--test-splash")) {
            auto* splashTest = new Trisuka::UI::FloatingSplashScreen();
            splashTest->startLoading();
            QTimer::singleShot(600, [splashTest, &app]() {
                QPixmap pix = splashTest->grab();
                pix.save("C:/Users/mikai/.gemini/antigravity/brain/c5429790-554e-4e42-bbd4-23d7aad74675/cpp_splash_verification.png");
                app.quit();
            });
        } else if (app.arguments().contains("--test-video-preview")) {
            QTimer::singleShot(200, [&window]() {
                window.onVideoPreviewToggled(true);
                window.onAudioTrackSelected();
            });
            QTimer::singleShot(1500, [&window, &app]() {
                QPixmap pix = window.grab();
                pix.save("C:/Users/mikai/.gemini/antigravity/brain/c5429790-554e-4e42-bbd4-23d7aad74675/cpp_video_preview_dock_capture.png");
                app.quit();
            });
        } else if (app.arguments().contains("--test-leviwand")) {
            QTimer::singleShot(200, [&window]() {
                window.onAddDevice("Leviwand 1", "LEVIWAND");
                window.onAssetDoubleClicked("Rainbow", "color", "");
            });
            QTimer::singleShot(1500, [&window, &app]() {
                QPixmap pix = window.grab();
                if (window.simulator() && window.simulator()->glWidget()) {
                    QImage glImg = window.simulator()->glWidget()->grabFramebuffer();
                    QPoint glPos = window.simulator()->glWidget()->mapTo(&window, QPoint(0, 0));
                    QPainter p(&pix);
                    p.drawImage(glPos, glImg);
                    p.end();
                }
                pix.save("C:/Users/mikai/.gemini/antigravity/brain/c5429790-554e-4e42-bbd4-23d7aad74675/cpp_leviwand_mode_verification.png");
                app.quit();
            });
        } else if (app.arguments().contains("--test-3d-orbit")) {
            QTimer::singleShot(200, [&window]() {
                window.onAddDevice("Payung 1", "UMBRELLA");
                window.onAssetDoubleClicked("Rainbow", "color", "");
                if (window.simulator() && window.simulator()->glWidget()) {
                    window.simulator()->glWidget()->set3DMode(true);
                }
            });
            QTimer::singleShot(1500, [&window, &app]() {
                QPixmap pix = window.grab();
                if (window.simulator() && window.simulator()->glWidget()) {
                    QImage glImg = window.simulator()->glWidget()->grabFramebuffer();
                    QPoint glPos = window.simulator()->glWidget()->mapTo(&window, QPoint(0, 0));
                    QPainter p(&pix);
                    p.drawImage(glPos, glImg);
                    p.end();
                }
                pix.save("C:/Users/mikai/.gemini/antigravity/brain/c5429790-554e-4e42-bbd4-23d7aad74675/cpp_3d_orbit_verification.png");
                app.quit();
            });
        } else if (app.arguments().contains("--test-multi-devices")) {
            QTimer::singleShot(200, [&window]() {
                window.onAddDevice("Leviwand", "LEVIWAND");
                window.onAssetDoubleClicked("Rainbow", "color", "");
                window.timelineView()->setPlayhead(3.5);
                window.timelineView()->addMarkerAtPlayhead();
                window.timelineView()->setPlayhead(7.0);
                window.timelineView()->addMarkerAtPlayhead();
                window.timelineView()->setPlayhead(4.25);
                window.renderCurrentFrame();
            });
            QTimer::singleShot(1500, [&window, &app]() {
                QPixmap pix = window.grab();
                if (window.simulator() && window.simulator()->glWidget()) {
                    QImage glImg = window.simulator()->glWidget()->grabFramebuffer();
                    QPoint glPos = window.simulator()->glWidget()->mapTo(&window, QPoint(0, 0));
                    QPainter p(&pix);
                    p.drawImage(glPos, glImg);
                    p.end();
                }
                pix.save("C:/Users/mikai/.gemini/antigravity/brain/c5429790-554e-4e42-bbd4-23d7aad74675/cpp_multi_devices_verification.png");
                app.quit();
            });
        }
    } else {
        // Normal Startup: Show Floating Cyberpunk Splash Screen then showMaximized
        auto* splash = new Trisuka::UI::FloatingSplashScreen();
        splash->startLoading();

        QObject::connect(splash, &Trisuka::UI::FloatingSplashScreen::finished, [&window, argc, argv]() {
            window.showMaximized();

            // Open project file if passed as command line argument (e.g. double-click in Windows Explorer)
            if (argc > 1) {
                QString tcpPath = QString::fromLocal8Bit(argv[1]).trimmed();
                if (tcpPath.startsWith("\"") && tcpPath.endsWith("\"")) {
                    tcpPath = tcpPath.mid(1, tcpPath.length() - 2);
                }
                if (QFileInfo::exists(tcpPath) && tcpPath.toLower().endsWith(".tcp")) {
                    window.onOpenRecentProject(tcpPath);
                }
            }
        });
    }

    return app.exec();
}
