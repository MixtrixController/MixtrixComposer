"""
MixTrix Composer Neon Cyber Theme QSS
Cohesive visual identity inspired by MixTrix Logo, Header & About artwork:
- Color Palette:
  - Deep Cyber Midnight Void: #050812
  - Elevated Midnight Card Surface: #090e1c
  - Card Hover Surface: #11182e
  - Electric Neon Cyan: #00e5ff (left gradient stop, highlights, active accents)
  - Electric Cyber Violet: #7c4dff / #8b5cf6 (gradient bridge, structural borders)
  - Hot Neon Magenta: #e040fb / #f542f5 (right gradient stop, upload, markers, active glow)
  - Matrix Neon Green: #00e676 (audio, ready state)
  - Cyber Amber: #ffaa00 (warning, simulation, bank)
"""

CYBERPUNK_THEME_QSS = """
/* Global Application Style */
QWidget {
    background-color: #050812;
    color: #e4ecfa;
    font-family: "Segoe UI", "Inter", -apple-system, Roboto, sans-serif;
    font-size: 12px;
}

/* Explicit transparent defaults prevent parent QFrame stylesheets leaking borders/padding onto child labels */
QLabel {
    background: transparent;
    border: none;
}

/* Main Window */
QMainWindow {
    background-color: #050812;
}

/* Top Menu Bar - MixTrix Cyan-to-Magenta Midnight Header */
QMenuBar {
    background: qlineargradient(x1:0, y1:0, x2:1, y2:0,
        stop:0.0 #060d1e,
        stop:0.5 #0a0d20,
        stop:1.0 #130921);
    border-bottom: 1px solid qlineargradient(x1:0, y1:0, x2:1, y2:0,
        stop:0.0 rgba(0, 229, 255, 0.55),
        stop:0.5 rgba(124, 77, 255, 0.45),
        stop:1.0 rgba(224, 64, 251, 0.55));
    padding: 3px 8px;
    font-weight: 500;
}

QMenuBar::item {
    background: transparent;
    padding: 6px 14px;
    border-radius: 5px;
    color: #a6b8d8;
}

QMenuBar::item:selected {
    background-color: rgba(124, 77, 255, 0.22);
    color: #38f6ff;
}

QMenuBar::item:pressed {
    background: qlineargradient(x1:0, y1:0, x2:1, y2:0, stop:0 #00e5ff, stop:1 #e040fb);
    color: #050812;
    font-weight: bold;
}

/* Dropdown Menu */
QMenu {
    background-color: #0a0f20;
    border: 1px solid rgba(139, 92, 246, 0.55);
    padding: 6px 6px;
    border-radius: 8px;
}

QMenu::item {
    padding: 7px 26px 7px 32px;
    border-radius: 5px;
    color: #cddaf0;
}

QMenu::icon {
    padding-left: 10px;
}

QMenu::indicator {
    width: 14px;
    height: 14px;
    margin-left: 8px;
}

QMenu::item:selected {
    background: qlineargradient(x1:0, y1:0, x2:1, y2:0,
        stop:0 rgba(0, 229, 255, 0.18),
        stop:1 rgba(224, 64, 251, 0.18));
    color: #ffffff;
}

QMenu::separator {
    height: 1px;
    background: qlineargradient(x1:0, y1:0, x2:1, y2:0,
        stop:0 rgba(0, 229, 255, 0.25),
        stop:1 rgba(224, 64, 251, 0.25));
    margin: 5px 8px;
}

/* =========================================================================
   4 MAIN MIXTRIX STUDIO PRO CARDS: ASSET LIBRARY, STAGE, INSPECTOR, TIMELINE
   Soft Deep Slate-Navy Cards, Generous Rounded Corners & Eye-Friendly Borders
   ========================================================================= */
QFrame#panelFrame, QFrame#assetLibraryPanel, QFrame#inspectorPanel, QFrame#simulatorPanel, QFrame#timelinePanel {
    background-color: #0d1220;
    border: 1px solid #1e2a42;
    border-radius: 14px;
}

QFrame#panelFrame:hover, QFrame#assetLibraryPanel:hover, QFrame#inspectorPanel:hover, QFrame#simulatorPanel:hover, QFrame#timelinePanel:hover {
    border: 1px solid rgba(110, 150, 220, 0.45);
}

/* =========================================================================
   TAB WIDGET (Images | Media | Colors | Anim | Fav)
   Soft Rounded Pills with Comfortable Low-Glare Contrast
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
    background-color: #12192b;
    color: #93a7c7;
    border: 1px solid #22304d;
    border-radius: 9px;
    padding: 5px 12px;
    margin-right: 4px;
    margin-bottom: 2px;
    font-weight: 600;
    font-size: 10.5px;
}

QTabBar::tab:hover:!selected {
    background-color: #19243d;
    border-color: #3b5380;
    color: #e4eeff;
}

QTabBar::tab:selected {
    background: qlineargradient(x1:0, y1:0, x2:1, y2:0,
        stop:0.0 #0ea5e9,
        stop:0.55 #7c3aed,
        stop:1.0 #c026d3);
    border: 1px solid rgba(125, 211, 252, 0.65);
    color: #ffffff;
    font-weight: 700;
    border-radius: 9px;
}

/* Push Buttons — Soft Rounded Geometry */
QPushButton {
    background-color: #131b2e;
    color: #d6e2f5;
    border: 1px solid #243352;
    padding: 6px 14px;
    border-radius: 9px;
    font-weight: 500;
}

QPushButton:hover {
    background-color: #1a2540;
    border-color: rgba(56, 189, 248, 0.65);
    color: #ffffff;
}

QPushButton:pressed {
    background: qlineargradient(x1:0, y1:0, x2:1, y2:0, stop:0 #0ea5e9, stop:1 #a855f7);
    color: #ffffff;
    font-weight: 600;
}

QPushButton:disabled {
    background-color: #0b101c;
    color: #4b5873;
    border-color: #182033;
}

/* Primary Cyan-Violet Action Buttons */
QPushButton#primaryBtn {
    background: qlineargradient(x1:0, y1:0, x2:1, y2:0, stop:0 #0ea5e9, stop:1 #7c3aed);
    color: #ffffff;
    border: 1px solid rgba(125, 211, 252, 0.6);
    font-weight: 700;
    border-radius: 10px;
}

QPushButton#primaryBtn:hover {
    background: qlineargradient(x1:0, y1:0, x2:1, y2:0, stop:0 #38bdf8, stop:1 #8b5cf6);
    border-color: #e0f2fe;
}

/* Cyber Pink / Magenta Buttons */
QPushButton#magentaBtn {
    background: qlineargradient(x1:0, y1:0, x2:1, y2:0, stop:0 #7c3aed, stop:1 #d946ef);
    color: #ffffff;
    border: 1px solid rgba(240, 171, 252, 0.6);
    font-weight: 700;
    border-radius: 10px;
}

QPushButton#magentaBtn:hover {
    background: qlineargradient(x1:0, y1:0, x2:1, y2:0, stop:0 #8b5cf6, stop:1 #e879f9);
    border-color: #fae8ff;
}

/* Top Action Buttons (Header Bar — Smooth Rounded Pills matching Reference Mockup) */
QPushButton#topActionBtn {
    background-color: #111828;
    color: #cbd7ec;
    border: 1px solid #263552;
    padding: 5px 16px;
    border-radius: 14px;
    font-weight: 600;
}

QPushButton#topActionBtn:hover {
    background-color: #18233a;
    border-color: #38bdf8;
    color: #ffffff;
}

QPushButton#topUploadBtn {
    background: qlineargradient(x1:0, y1:0, x2:1, y2:0, stop:0 #06b6d4, stop:0.5 #7c3aed, stop:1 #d946ef);
    color: #ffffff;
    border: 1px solid rgba(165, 243, 252, 0.65);
    padding: 5px 18px;
    border-radius: 14px;
    font-weight: 700;
}

QPushButton#topUploadBtn:hover {
    background: qlineargradient(x1:0, y1:0, x2:1, y2:0, stop:0 #22d3ee, stop:0.5 #8b5cf6, stop:1 #e879f9);
    border-color: #ffffff;
}

/* Text Inputs, Spinboxes, ComboBoxes — Soft Rounded Pills */
QLineEdit, QSpinBox, QDoubleSpinBox {
    background-color: #090e1a;
    border: 1px solid #23314f;
    color: #e4eeff;
    padding: 5px 10px;
    border-radius: 9px;
    font-family: "JetBrains Mono", "Consolas", monospace;
    font-size: 11px;
}

QComboBox {
    background-color: #101728;
    border: 1px solid #23314f;
    color: #e4eeff;
    padding: 5px 10px;
    border-radius: 9px;
    font-family: "Segoe UI", "Inter", sans-serif;
    font-size: 11px;
}

QComboBox::drop-down {
    border: none;
    width: 18px;
}

QLineEdit:focus, QSpinBox:focus, QDoubleSpinBox:focus, QComboBox:focus {
    border: 1px solid #38bdf8;
    background-color: #0e1628;
}

/* Sliders — Soft Comfortable Studio Pro Track & Rounded Thumb */
QSlider::groove:horizontal {
    border: none;
    height: 5px;
    background: #1b253c;
    border-radius: 2.5px;
}

QSlider::sub-page:horizontal {
    background: qlineargradient(x1:0, y1:0, x2:1, y2:0, stop:0 #22d3ee, stop:1 #a855f7);
    border-radius: 2.5px;
}

QSlider::handle:horizontal {
    background: #38bdf8;
    border: 1.5px solid #e0f2fe;
    width: 13px;
    height: 13px;
    margin-top: -4px;
    margin-bottom: -4px;
    border-radius: 7px;
}

QSlider::handle:horizontal:hover {
    background: #c084fc;
    border-color: #ffffff;
}

/* Magenta Slider Variant */
QSlider#magentaSlider::sub-page:horizontal {
    background: qlineargradient(x1:0, y1:0, x2:1, y2:0, stop:0 #8b5cf6, stop:1 #e879f9);
}

QSlider#magentaSlider::handle:horizontal {
    background: #e879f9;
    border: 1.5px solid #fae8ff;
}

/* Checkboxes */
QCheckBox {
    color: #c2d1ec;
    spacing: 7px;
}

QCheckBox::indicator {
    width: 15px;
    height: 15px;
    border: 1.5px solid #2b3a63;
    border-radius: 4px;
    background-color: #070b17;
}

QCheckBox::indicator:hover {
    border-color: #e040fb;
}

QCheckBox::indicator:checked {
    background-color: #131c36;
    border-color: #00e5ff;
    image: url(assets/icons/checkmark.png);
}

/* Scrollbars */
QScrollBar:vertical {
    border: none;
    background: #050812;
    width: 7px;
    margin: 0px;
    border-radius: 3px;
}

QScrollBar::handle:vertical {
    background: #1b2542;
    min-height: 24px;
    border-radius: 3px;
}

QScrollBar::handle:vertical:hover {
    background: qlineargradient(x1:0, y1:0, x2:0, y2:1, stop:0 #00e5ff, stop:1 #e040fb);
}

QScrollBar:horizontal {
    border: none;
    background: #050812;
    height: 7px;
    margin: 0px;
    border-radius: 3px;
}

QScrollBar::handle:horizontal {
    background: #1b2542;
    min-width: 24px;
    border-radius: 3px;
}

QScrollBar::handle:horizontal:hover {
    background: qlineargradient(x1:0, y1:0, x2:1, y2:0, stop:0 #00e5ff, stop:1 #e040fb);
}

QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical,
QScrollBar::add-line:horizontal, QScrollBar::sub-line:horizontal {
    width: 0px;
    height: 0px;
}

/* =========================================================================
   SPLITTER HANDLES: MixTrix Dual-Neon Laser Guides (Cyan -> Violet -> Magenta)
   ========================================================================= */
QSplitter::handle {
    background-color: transparent;
}

QSplitter::handle:horizontal {
    width: 6px;
    margin: 1px 1px;
    background: qlineargradient(x1:0, y1:0, x2:0, y2:1,
        stop:0.0 transparent,
        stop:0.15 rgba(0, 229, 255, 0.45),
        stop:0.50 rgba(124, 77, 255, 0.60),
        stop:0.85 rgba(224, 64, 251, 0.45),
        stop:1.0 transparent);
    border-radius: 3px;
}

QSplitter::handle:vertical {
    height: 6px;
    margin: 1px 1px;
    background: qlineargradient(x1:0, y1:0, x2:1, y2:0,
        stop:0.0 transparent,
        stop:0.10 rgba(0, 229, 255, 0.58),
        stop:0.50 rgba(124, 77, 255, 0.62),
        stop:0.90 rgba(224, 64, 251, 0.58),
        stop:1.0 transparent);
    border-radius: 3px;
}

QSplitter::handle:hover {
    background: qlineargradient(x1:0, y1:0, x2:1, y2:1, stop:0 #00e5ff, stop:1 #e040fb);
}

/* Tooltips */
QToolTip {
    background-color: #0b1024;
    color: #ffffff;
    border: 1px solid #8b5cf6;
    padding: 5px 9px;
    border-radius: 6px;
    font-size: 11px;
}

/* Dialogs */
QDialog {
    background-color: #070b18;
    border: 1px solid rgba(139, 92, 246, 0.50);
    border-radius: 10px;
}
"""

def get_theme_qss() -> str:
    from ..core.path_utils import get_resource_path
    chk_path = get_resource_path("assets/icons/checkmark.png").replace("\\", "/")
    return CYBERPUNK_THEME_QSS.replace("assets/icons/checkmark.png", chk_path)

DARK_THEME_QSS = get_theme_qss()
