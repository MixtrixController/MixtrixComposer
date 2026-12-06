#include "Theme.hpp"
#include <QDir>
#include <QFile>
#include <QCoreApplication>

namespace Trisuka::UI {

QString Theme::getCyberpunkThemeQSS() {
    QString chkPath = "assets/icons/checkmark.png";
    QString appDir = QCoreApplication::applicationDirPath();
    QStringList candidates = {
        appDir + "/assets/icons/checkmark.png",
        appDir + "/../assets/icons/checkmark.png",
        appDir + "/../../assets/icons/checkmark.png",
        "assets/icons/checkmark.png"
    };
    for (const QString& cand : candidates) {
        if (QFile::exists(cand)) {
            chkPath = QDir::cleanPath(cand).replace("\\", "/");
            break;
        }
    }

    QString qss = QString::fromUtf8(R"QSS(
/* Global Application Style */
QWidget {
    background-color: #06080e;
    color: #e0e8f5;
    font-family: "Inter", "Segoe UI", -apple-system, Roboto, sans-serif;
    font-size: 12px;
}

/* Main Window */
QMainWindow {
    background-color: #06080e;
}

/* Top Menu Bar */
QMenuBar {
    background-color: #080c14;
    border-bottom: 1px solid rgba(0, 229, 255, 0.22);
    padding: 3px 8px;
    font-weight: 500;
}

QMenuBar::item {
    background: transparent;
    padding: 6px 14px;
    border-radius: 5px;
    color: #9cb0c8;
}

QMenuBar::item:selected {
    background-color: rgba(0, 229, 255, 0.12);
    color: #00e5ff;
}

QMenuBar::item:pressed {
    background-color: #00e5ff;
    color: #04060a;
    font-weight: bold;
}

/* Dropdown Menu */
QMenu {
    background-color: #0c101a;
    border: 1px solid rgba(0, 229, 255, 0.35);
    padding: 6px 0px;
    border-radius: 8px;
}

QMenu::item {
    padding: 7px 28px 7px 20px;
    color: #c4d4e8;
}

QMenu::item:selected {
    background-color: rgba(0, 229, 255, 0.15);
    color: #00e5ff;
}

QMenu::separator {
    height: 1px;
    background-color: rgba(0, 229, 255, 0.15);
    margin: 5px 8px;
}

/* =========================================================================
   4 MAIN CYBERPUNK CARDS: PREVIEW, TIMELINE, EDITOR, MEDIA
   Subtle glowing neon cyan border, comfortable for long work sessions
   ========================================================================= */
QFrame#panelFrame, QFrame#assetLibraryPanel, QFrame#inspectorPanel, QFrame#simulatorPanel, QFrame#timelinePanel {
    background-color: #080c14;
    border: 1px solid rgba(0, 229, 255, 0.32);
    border-radius: 8px;
}

QFrame#panelFrame:hover, QFrame#assetLibraryPanel:hover, QFrame#inspectorPanel:hover, QFrame#simulatorPanel:hover, QFrame#timelinePanel:hover {
    border: 1px solid rgba(0, 229, 255, 0.60);
}

/* =========================================================================
   TAB WIDGET (Images | My Media | Colors | Animation)
   Seamless Segmented Capsule Pills - ZERO Clashing Background
   ========================================================================= */
QTabWidget {
    background-color: transparent;
    border: none;
}

QTabWidget::pane {
    border: none;
    background-color: transparent;
    margin: 0px;
    padding: 0px;
}

QTabBar {
    background: transparent;
    border: none;
    qproperty-drawBase: 0;
}

QTabBar::tab {
    background-color: #0c121e;
    color: #8da4be;
    border: 1px solid rgba(0, 229, 255, 0.20);
    border-radius: 6px;
    padding: 5px 14px;
    margin-right: 4px;
    margin-bottom: 2px;
    font-weight: 600;
    font-size: 11px;
}

QTabBar::tab:hover:!selected {
    background-color: rgba(0, 229, 255, 0.12);
    border-color: rgba(0, 229, 255, 0.50);
    color: #00e5ff;
}

QTabBar::tab:selected {
    background: qlineargradient(x1:0, y1:0, x2:0, y2:1, stop:0 #00f0ff, stop:1 #0099cc);
    border: 1px solid #00f0ff;
    color: #03060c;
    font-weight: 800;
    border-radius: 6px;
}

/* Push Buttons */
QPushButton {
    background-color: #101622;
    color: #d6e2f2;
    border: 1px solid #1e2a3c;
    padding: 6px 14px;
    border-radius: 6px;
    font-weight: 500;
}

QPushButton:hover {
    background-color: #151d2d;
    border-color: rgba(0, 229, 255, 0.5);
    color: #00e5ff;
}

QPushButton:pressed {
    background-color: #00e5ff;
    color: #050811;
    font-weight: bold;
}

QPushButton:disabled {
    background-color: #0b0e14;
    color: #424e5e;
    border-color: #151922;
}

/* Primary Action Buttons */
QPushButton#primaryBtn {
    background-color: #00e5ff;
    color: #050811;
    border: 1px solid #00e5ff;
    font-weight: bold;
    border-radius: 6px;
}

QPushButton#primaryBtn:hover {
    background-color: #33ebff;
    border-color: #ffffff;
}

/* Cyber Pink / Magenta Buttons */
QPushButton#magentaBtn {
    background-color: #d500f9;
    color: #ffffff;
    border: 1px solid #d500f9;
    font-weight: bold;
    border-radius: 6px;
}

QPushButton#magentaBtn:hover {
    background-color: #ff007f;
    border-color: #ff3399;
}

QPushButton#topActionBtn {
    background-color: #09101a;
    color: #00e5ff;
    border: 1px solid rgba(0, 229, 255, 0.40);
    padding: 5px 16px;
    border-radius: 6px;
    font-weight: 600;
}

QPushButton#topActionBtn:hover {
    background-color: #111d2e;
    border-color: #00e5ff;
    color: #ffffff;
}

QPushButton#topUploadBtn {
    background-color: #d500f9;
    color: #ffffff;
    border: 1px solid #d500f9;
    padding: 5px 18px;
    border-radius: 6px;
    font-weight: bold;
}

QPushButton#topUploadBtn:hover {
    background-color: #ff007f;
    border-color: #ff007f;
}

/* Inputs & Spinboxes */
QLineEdit, QSpinBox, QDoubleSpinBox, QComboBox {
    background-color: #070a12;
    border: 1px solid rgba(0, 229, 255, 0.22);
    color: #ffffff;
    padding: 5px 8px;
    border-radius: 5px;
    font-family: "JetBrains Mono", "Consolas", monospace;
    font-size: 11px;
}

QLineEdit:focus, QSpinBox:focus, QDoubleSpinBox:focus, QComboBox:focus {
    border: 1px solid #00e5ff;
    background-color: #0a101c;
}

/* Sliders with Neon Cyan Track & Glowing Handle */
QSlider::groove:horizontal {
    border: none;
    height: 4px;
    background: #151d2b;
    border-radius: 2px;
}

QSlider::sub-page:horizontal {
    background: #00e5ff;
    border-radius: 2px;
}

QSlider::handle:horizontal {
    background: #00e5ff;
    border: 2px solid #ffffff;
    width: 14px;
    height: 14px;
    margin-top: -5px;
    margin-bottom: -5px;
    border-radius: 7px;
}

QSlider::handle:horizontal:hover {
    background: #33ebff;
    border-color: #00e5ff;
}

/* Magenta Slider Variant */
QSlider#magentaSlider::sub-page:horizontal {
    background: #d500f9;
}

QSlider#magentaSlider::handle:horizontal {
    background: #d500f9;
    border: 2px solid #ffffff;
}

/* Checkboxes */
QCheckBox {
    color: #b8cbe0;
    spacing: 7px;
}

QCheckBox::indicator {
    width: 15px;
    height: 15px;
    border: 1.5px solid #233148;
    border-radius: 4px;
    background-color: #070a12;
}

QCheckBox::indicator:hover {
    border-color: #00e5ff;
}

QCheckBox::indicator:checked {
    background-color: #0e1726;
    border-color: #00e5ff;
    image: url(assets/icons/checkmark.png);
}

/* Scrollbars */
QScrollBar:vertical {
    border: none;
    background: #06080e;
    width: 7px;
    margin: 0px;
    border-radius: 3px;
}

QScrollBar::handle:vertical {
    background: #172030;
    min-height: 24px;
    border-radius: 3px;
}

QScrollBar::handle:vertical:hover {
    background: #00e5ff;
}

QScrollBar:horizontal {
    border: none;
    background: #06080e;
    height: 7px;
    margin: 0px;
    border-radius: 3px;
}

QScrollBar::handle:horizontal {
    background: #172030;
    min-width: 24px;
    border-radius: 3px;
}

QScrollBar::handle:horizontal:hover {
    background: #00e5ff;
}

QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical,
QScrollBar::add-line:horizontal, QScrollBar::sub-line:horizontal {
    width: 0px;
    height: 0px;
}

/* Splitter Laser Guides */
QSplitter::handle {
    background-color: transparent;
}

QSplitter::handle:horizontal {
    width: 6px;
    margin: 4px 1px;
    background: qlineargradient(x1:0, y1:0, x2:0, y2:1,
        stop:0.0 transparent,
        stop:0.12 rgba(0, 229, 255, 0.15),
        stop:0.50 rgba(0, 229, 255, 0.55),
        stop:0.88 rgba(0, 229, 255, 0.15),
        stop:1.0 transparent);
    border-radius: 3px;
}

QSplitter::handle:vertical {
    height: 6px;
    margin: 1px 4px;
    background: qlineargradient(x1:0, y1:0, x2:1, y2:0,
        stop:0.0 transparent,
        stop:0.12 rgba(0, 229, 255, 0.15),
        stop:0.50 rgba(0, 229, 255, 0.55),
        stop:0.88 rgba(0, 229, 255, 0.15),
        stop:1.0 transparent);
    border-radius: 3px;
}

QSplitter::handle:hover {
    background-color: #00e5ff;
}

/* Tooltips */
QToolTip {
    background-color: #0c121c;
    color: #ffffff;
    border: 1px solid #00e5ff;
    padding: 5px 9px;
    border-radius: 6px;
    font-size: 11px;
}

/* Dialogs */
QDialog {
    background-color: #090e18;
    border: 1px solid rgba(0, 229, 255, 0.40);
    border-radius: 10px;
}
)QSS");

    return qss.replace("assets/icons/checkmark.png", chkPath);
}

} // namespace Trisuka::UI
