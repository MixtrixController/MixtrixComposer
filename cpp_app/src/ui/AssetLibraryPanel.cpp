#include "AssetLibraryPanel.hpp"
#include <QVBoxLayout>
#include <QHBoxLayout>
#include <QScrollArea>
#include <QPainter>
#include <QPainterPath>
#include <QMouseEvent>
#include <QDrag>
#include <QMimeData>
#include <QFileDialog>
#include <QDir>
#include <QFileInfo>
#include <QCoreApplication>
#include <QLinearGradient>
#include <QRadialGradient>
#include <QJsonObject>
#include <QJsonDocument>
#include <cmath>
#include <algorithm>
#include "../core/MediaLoader.hpp"
#include "../core/DefaultAssetsGenerator.hpp"
#include "../model/TimelineClip.hpp"
#include "TimelineView.hpp"

namespace Trisuka::UI {

AssetCardWidget::AssetCardWidget(const QString& title, const QString& badge, const QString& thumbPath, QWidget* parent)
    : QFrame(parent), m_title(title), m_badge(badge), m_filePath(thumbPath) {
    
    QPixmap pix;
    if (!thumbPath.isEmpty() && QFileInfo::exists(thumbPath)) {
        QPixmap loaded(thumbPath);
        if (!loaded.isNull()) {
            pix = loaded.scaled(80, 60, Qt::KeepAspectRatioByExpanding, Qt::SmoothTransformation);
            // Center crop to 80x60
            if (pix.width() > 80 || pix.height() > 60) {
                int x = std::max(0, (pix.width() - 80) / 2);
                int y = std::max(0, (pix.height() - 60) / 2);
                pix = pix.copy(x, y, 80, 60);
            }
        }
    }

    if (pix.isNull()) {
        pix = AssetLibraryPanel::generateProceduralThumbnail(title, badge, 80, 60);
    }

    m_pixmap = pix;
    initUI(title, badge, pix);
}

AssetCardWidget::AssetCardWidget(const QString& title, const QString& badge, const QPixmap& pixmap, QWidget* parent)
    : QFrame(parent), m_title(title), m_badge(badge), m_pixmap(pixmap) {
    initUI(title, badge, pixmap);
}

void AssetCardWidget::initUI(const QString& title, const QString& badge, const QPixmap& pixmap) {
    setFixedSize(88, 96);
    setCursor(Qt::PointingHandCursor);
    setObjectName("assetCard");
    setStyleSheet(R"(
        QFrame#assetCard {
            background-color: #121620;
            border: 1px solid #1f2637;
            border-radius: 6px;
        }
        QFrame#assetCard:hover {
            border: 1px solid #00e5ff;
            background-color: #18202e;
        }
    )");

    auto* layout = new QVBoxLayout(this);
    layout->setContentsMargins(4, 4, 4, 4);
    layout->setSpacing(4);

    // Thumbnail with badge and rounded corners
    auto* lblThumb = new QLabel(this);
    lblThumb->setFixedSize(80, 60);
    lblThumb->setAlignment(Qt::AlignCenter);

    QPixmap roundedPix(80, 60);
    roundedPix.fill(Qt::transparent);
    {
        QPainter p(&roundedPix);
        p.setRenderHint(QPainter::Antialiasing, true);
        p.setRenderHint(QPainter::SmoothPixmapTransform, true);

        QPainterPath clip;
        clip.addRoundedRect(0, 0, 80, 60, 4, 4);
        p.setClipPath(clip);

        p.drawPixmap(0, 0, pixmap);

        // Badge pill in top-left (e.g. "200")
        if (!badge.isEmpty()) {
            p.setBrush(QColor(9, 11, 16, 200));
            p.setPen(Qt::NoPen);
            p.drawRoundedRect(QRectF(2, 2, 28, 14), 2, 2);

            QColor badgeCol = (badge == "VID" || badge == "GIF") ? QColor(0, 230, 118) : QColor(0, 229, 255);
            p.setPen(badgeCol);
            p.setFont(QFont("Inter", 8, QFont::Bold));
            p.drawText(QRectF(2, 2, 28, 14), Qt::AlignCenter, badge);
        }

        // Inner subtle border
        p.setPen(QPen(QColor(255, 255, 255, 20), 1.0));
        p.setBrush(Qt::NoBrush);
        p.drawRoundedRect(QRectF(0.5, 0.5, 79, 59), 4, 4);
    }
    lblThumb->setPixmap(roundedPix);
    layout->addWidget(lblThumb);

    // Title label (truncated with .. to match screenshot)
    QString displayName = QFileInfo(title).completeBaseName();
    if (displayName.length() > 12) {
        displayName = displayName.left(10) + "..";
    }
    auto* lblTitle = new QLabel(displayName, this);
    lblTitle->setAlignment(Qt::AlignCenter);
    lblTitle->setStyleSheet("color: #b0c0d8; font-size: 10px; font-weight: 500; background: transparent; border: none;");
    layout->addWidget(lblTitle);
}

void AssetCardWidget::mousePressEvent(QMouseEvent* event) {
    if (event->button() == Qt::LeftButton) {
        m_dragStartPos = event->pos();
        emit cardClicked(m_title, m_assetType, m_filePath);
    }
    QFrame::mousePressEvent(event);
}

void AssetCardWidget::mouseDoubleClickEvent(QMouseEvent* event) {
    if (event->button() == Qt::LeftButton) {
        emit cardDoubleClicked(m_title, m_assetType, m_filePath);
    }
    QFrame::mouseDoubleClickEvent(event);
}

void AssetCardWidget::mouseMoveEvent(QMouseEvent* event) {
    if (event->buttons() & Qt::LeftButton) {
        if ((event->pos() - m_dragStartPos).manhattanLength() > 6) {
            auto* drag = new QDrag(this);
            auto* mime = new QMimeData();

            QJsonObject obj;
            obj["title"] = m_title;
            obj["badge_text"] = m_badge;
            obj["asset_type"] = m_assetType;
            obj["asset_path"] = m_filePath;
            obj["duration"] = m_duration > 0.1 ? m_duration : 5.0;

            QJsonDocument doc(obj);
            mime->setData("application/x-trisuka-asset", doc.toJson(QJsonDocument::Compact));
            mime->setText(m_title);
            drag->setMimeData(mime);

            // Sleek transparent drag cursor
            QPixmap ghostIcon(36, 24);
            ghostIcon.fill(Qt::transparent);
            QPainter p(&ghostIcon);
            p.setRenderHint(QPainter::Antialiasing);
            p.setBrush(QColor(0, 229, 255, 45));
            p.setPen(QPen(QColor(0, 229, 255, 200), 1.5));
            p.drawRoundedRect(1, 1, 34, 22, 4, 4);
            p.end();

            drag->setPixmap(ghostIcon);
            drag->setHotSpot(QPoint(18, 12));

            drag->exec(Qt::CopyAction);
            return;
        }
    }
    QFrame::mouseMoveEvent(event);
}

// Procedural Vibrant Thumbnail Generator
QPixmap AssetLibraryPanel::generateProceduralThumbnail(const QString& title, const QString& badge, int width, int height) {
    QImage mathThumb = Core::DefaultAssetsGenerator::generateThumbnail(title, width, height);
    if (!mathThumb.isNull()) {
        return QPixmap::fromImage(mathThumb);
    }

    QPixmap pix(width, height);
    pix.fill(Qt::black);

    QPainter p(&pix);
    p.setRenderHint(QPainter::Antialiasing, true);

    uint32_t hash = qHash(title);
    int style = (hash % 6);
    int baseHue = (hash * 37) % 360;
    int secHue = (baseHue + 140) % 360;

    QColor col1 = QColor::fromHsv(baseHue, 230, 255);
    QColor col2 = QColor::fromHsv(secHue, 240, 255);

    if (style == 0) {
        // Equalizer VU-Bars (Acoustic-Beat-Nodes style)
        int numBars = 10;
        float barW = static_cast<float>(width) / numBars;
        for (int i = 0; i < numBars; ++i) {
            float norm = std::sin((i + hash % 5) * 0.8f) * 0.5f + 0.5f;
            float barH = norm * (height - 12) + 8;
            QLinearGradient grad(0, height, 0, height - barH);
            grad.setColorAt(0.0, QColor(0, 229, 255));
            grad.setColorAt(0.6, QColor(213, 0, 249));
            grad.setColorAt(1.0, QColor(255, 40, 100));
            p.fillRect(QRectF(i * barW + 1, height - barH, barW - 2, barH), grad);
        }
    } else if (style == 1) {
        // Dual Neon Waves (All-Colour-Prismatic style)
        p.setPen(QPen(col1, 2.5));
        for (int x = 0; x < width - 1; ++x) {
            float y1 = height * 0.5f + std::sin(x * 0.08f + 1.0f) * (height * 0.35f);
            float y2 = height * 0.5f + std::sin((x + 1) * 0.08f + 1.0f) * (height * 0.35f);
            p.drawLine(QPointF(x, y1), QPointF(x + 1, y2));
        }
        p.setPen(QPen(col2, 2.5));
        for (int x = 0; x < width - 1; ++x) {
            float y1 = height * 0.5f + std::cos(x * 0.08f) * (height * 0.35f);
            float y2 = height * 0.5f + std::cos((x + 1) * 0.08f) * (height * 0.35f);
            p.drawLine(QPointF(x, y1), QPointF(x + 1, y2));
        }
    } else if (style == 2) {
        // Striped Slats / Amber Solar
        int lines = 8;
        float gap = static_cast<float>(height) / lines;
        for (int i = 0; i < lines; ++i) {
            float y = i * gap;
            QLinearGradient g(0, y, width, y);
            g.setColorAt(0.0, col1);
            g.setColorAt(0.5, QColor(255, 200, 50));
            g.setColorAt(1.0, col2);
            p.setPen(QPen(QBrush(g), gap * 0.5f));
            p.drawLine(0, y + gap * 0.5f, width, y + gap * 0.5f);
        }
    } else if (style == 3) {
        // Radial Aura Sphere / Arc Reactor
        QRadialGradient rad(width * 0.5, height * 0.5, width * 0.5);
        rad.setColorAt(0.0, QColor(255, 255, 255, 240));
        rad.setColorAt(0.2, col1);
        rad.setColorAt(0.6, col2);
        rad.setColorAt(1.0, QColor(0, 0, 0, 0));
        p.fillRect(0, 0, width, height, rad);
    } else if (style == 4) {
        // Diagonal Matrix / Neon Grid
        p.setPen(QPen(col1, 1.5));
        for (int d = -width; d < width * 2; d += 10) {
            p.drawLine(d, 0, d + height, height);
        }
        p.setPen(QPen(col2, 1.0));
        for (int d = -width; d < width * 2; d += 10) {
            p.drawLine(d + height, 0, d, height);
        }
    } else {
        // Glowing Rings / Concentric Echo
        QPoint center(width / 2, height / 2);
        for (int r = 8; r < width * 0.6; r += 8) {
            p.setPen(QPen(QColor::fromHsv((baseHue + r * 5) % 360, 220, 255), 1.5));
            p.drawEllipse(center, r, r * height / width);
        }
    }

    return pix;
}

AssetLibraryPanel::AssetLibraryPanel(QWidget* parent) : QFrame(parent) {
    setupUI();
}

void AssetLibraryPanel::setupUI() {
    setObjectName("assetLibraryPanel");
    setStyleSheet(R"(
        QFrame#assetLibraryPanel {
            background-color: #0b0e14;
            border-right: 1px solid #161c28;
        }
        QTabWidget::pane {
            border: none;
            background: transparent;
        }
        QTabBar::tab {
            background-color: #0d121c;
            color: #7b8ea8;
            font-size: 11px;
            font-weight: 600;
            padding: 7px 12px;
            border-top-left-radius: 6px;
            border-top-right-radius: 6px;
            margin-right: 2px;
            border: 1px solid #1a2232;
            border-bottom: none;
        }
        QTabBar::tab:selected {
            background-color: #151d2a;
            color: #00e5ff;
            border-top: 2px solid #00e5ff;
            border-left: 1px solid #00e5ff;
            border-right: 1px solid #00e5ff;
        }
        QLineEdit {
            background-color: #121824;
            border: 1px solid #1f283a;
            border-radius: 4px;
            color: #d8e2f0;
            padding: 4px 8px;
            font-size: 11px;
        }
        QLineEdit:focus {
            border: 1px solid #00e5ff;
        }
    )");

    auto* layout = new QVBoxLayout(this);
    layout->setContentsMargins(6, 6, 6, 6);
    layout->setSpacing(6);

    m_tabWidget = new QTabWidget(this);

    // --- TAB 1: Images ---
    m_tabImages = new QWidget(this);
    auto* lImages = new QVBoxLayout(m_tabImages);
    lImages->setContentsMargins(2, 6, 2, 2);
    lImages->setSpacing(6);

    auto* topRow1 = new QHBoxLayout();
    m_searchImages = new QLineEdit(m_tabImages);
    m_searchImages->setPlaceholderText("Search Assets...");
    topRow1->addWidget(m_searchImages);

    auto* btnImportImg = new VectorButton(VectorButton::IconType::ImportMedia, m_tabImages, 24, "Import Image");
    connect(btnImportImg, &QPushButton::clicked, this, &AssetLibraryPanel::openImportDialog);
    topRow1->addWidget(btnImportImg);
    lImages->addLayout(topRow1);

    auto* lblDefault = new QLabel("Default Presets (Images)", m_tabImages);
    lblDefault->setStyleSheet("color: #607590; font-size: 10px; font-weight: 600; margin-top: 2px;");
    lImages->addWidget(lblDefault);

    auto* scrollImages = new QScrollArea(m_tabImages);
    scrollImages->setWidgetResizable(true);
    scrollImages->setStyleSheet("background: transparent; border: none;");
    auto* containerImages = new QWidget();
    m_gridImages = new QGridLayout(containerImages);
    m_gridImages->setContentsMargins(0, 0, 0, 0);
    m_gridImages->setSpacing(6);
    scrollImages->setWidget(containerImages);
    lImages->addWidget(scrollImages);

    // Connect search filter
    connect(m_searchImages, &QLineEdit::textChanged, this, [this](const QString& text){
        for (int i = 0; i < m_gridImages->count(); ++i) {
            auto* item = m_gridImages->itemAt(i);
            if (item && item->widget()) {
                QString title = item->widget()->property("title").toString();
                item->widget()->setVisible(title.contains(text, Qt::CaseInsensitive));
            }
        }
    });

    // --- TAB 2: My Media ---
    m_tabMyMedia = new QWidget(this);
    auto* lMyMedia = new QVBoxLayout(m_tabMyMedia);
    lMyMedia->setContentsMargins(2, 6, 2, 2);
    lMyMedia->setSpacing(6);

    auto* topRow2 = new QHBoxLayout();
    m_searchMyMedia = new QLineEdit(m_tabMyMedia);
    m_searchMyMedia->setPlaceholderText("Search My Media...");
    topRow2->addWidget(m_searchMyMedia);

    auto* btnImportMy = new VectorButton(VectorButton::IconType::ImportMedia, m_tabMyMedia, 24, "Import Media");
    connect(btnImportMy, &QPushButton::clicked, this, &AssetLibraryPanel::openImportDialog);
    topRow2->addWidget(btnImportMy);
    lMyMedia->addLayout(topRow2);

    auto* scrollMy = new QScrollArea(m_tabMyMedia);
    scrollMy->setWidgetResizable(true);
    scrollMy->setStyleSheet("background: transparent; border: none;");
    auto* containerMy = new QWidget();
    m_gridMyMedia = new QGridLayout(containerMy);
    m_gridMyMedia->setContentsMargins(0, 0, 0, 0);
    m_gridMyMedia->setSpacing(6);
    scrollMy->setWidget(containerMy);
    lMyMedia->addWidget(scrollMy);

    connect(m_searchMyMedia, &QLineEdit::textChanged, this, [this](const QString& text){
        for (int i = 0; i < m_gridMyMedia->count(); ++i) {
            auto* item = m_gridMyMedia->itemAt(i);
            if (item && item->widget()) {
                QString title = item->widget()->property("title").toString();
                item->widget()->setVisible(title.contains(text, Qt::CaseInsensitive));
            }
        }
    });

    // --- TAB 3: Colors ---
    m_tabColors = new QWidget(this);
    auto* lColors = new QVBoxLayout(m_tabColors);
    lColors->setContentsMargins(2, 6, 2, 2);
    lColors->setSpacing(6);

    auto* scrollColors = new QScrollArea(m_tabColors);
    scrollColors->setWidgetResizable(true);
    scrollColors->setStyleSheet("background: transparent; border: none;");
    auto* containerColors = new QWidget();
    m_gridColors = new QGridLayout(containerColors);
    m_gridColors->setContentsMargins(0, 0, 0, 0);
    m_gridColors->setSpacing(6);
    scrollColors->setWidget(containerColors);
    lColors->addWidget(scrollColors);

    // --- TAB 4: Animation ---
    m_tabAnimation = new QWidget(this);
    auto* lAnim = new QVBoxLayout(m_tabAnimation);
    lAnim->setContentsMargins(2, 6, 2, 2);
    lAnim->setSpacing(6);

    auto* topRow4 = new QHBoxLayout();
    m_searchAnim = new QLineEdit(m_tabAnimation);
    m_searchAnim->setPlaceholderText("Search Animation...");
    topRow4->addWidget(m_searchAnim);

    auto* btnImportAnim = new VectorButton(VectorButton::IconType::ImportMedia, m_tabAnimation, 24, "Import Animation");
    connect(btnImportAnim, &QPushButton::clicked, this, &AssetLibraryPanel::openImportDialog);
    topRow4->addWidget(btnImportAnim);
    lAnim->addLayout(topRow4);

    auto* scrollAnim = new QScrollArea(m_tabAnimation);
    scrollAnim->setWidgetResizable(true);
    scrollAnim->setStyleSheet("background: transparent; border: none;");
    auto* containerAnim = new QWidget();
    m_gridAnimation = new QGridLayout(containerAnim);
    m_gridAnimation->setContentsMargins(0, 0, 0, 0);
    m_gridAnimation->setSpacing(6);
    scrollAnim->setWidget(containerAnim);
    lAnim->addWidget(scrollAnim);

    connect(m_searchAnim, &QLineEdit::textChanged, this, [this](const QString& text){
        for (int i = 0; i < m_gridAnimation->count(); ++i) {
            auto* item = m_gridAnimation->itemAt(i);
            if (item && item->widget()) {
                QString title = item->widget()->property("title").toString();
                item->widget()->setVisible(title.contains(text, Qt::CaseInsensitive));
            }
        }
    });

    // Add Tabs
    m_tabWidget->addTab(m_tabImages, "Images");
    m_tabWidget->addTab(m_tabMyMedia, "My Media");
    m_tabWidget->addTab(m_tabColors, "Colors");
    m_tabWidget->addTab(m_tabAnimation, "Animation");

    layout->addWidget(m_tabWidget);

    // Populate Tab Presets
    populateImagesTab();
    populateMyMediaTab();
    populateColorsTab();
    populateAnimationsTab();
}

void AssetLibraryPanel::populateImagesTab() {
    QString appDir = QCoreApplication::applicationDirPath();
    QStringList searchDirs = {
        appDir + "/assets/library",
        appDir + "/../assets/library",
        appDir + "/../../assets/library"
    };

    QString libDir;
    for (const auto& d : searchDirs) {
        if (QFileInfo::exists(d)) {
            libDir = d;
            break;
        }
    }

    int row = 0, col = 0;

    if (!libDir.isEmpty()) {
        QDir dir(libDir);
        QStringList files = dir.entryList({"*.png", "*.jpg", "*.jpeg", "*.webp", "*.gif", "*.mp4"}, QDir::Files, QDir::Name);

        for (const auto& fname : files) {
            QString badge = "200";
            QString filePath = libDir + "/" + fname;
            QString thumbPath = libDir + "/thumbnails/" + fname;
            if (!QFileInfo::exists(thumbPath)) {
                thumbPath = filePath;
            }

            auto* card = new AssetCardWidget(fname, badge, thumbPath, m_tabImages);
            card->setAssetType("image");
            card->setFilePath(filePath);
            card->setProperty("title", fname);
            TimelineTracksWidget::cacheThumbnail(fname, card->pixmap());
            TimelineTracksWidget::cacheThumbnail(filePath, card->pixmap());

            connect(card, &AssetCardWidget::cardClicked, this, [this, fname, filePath](){
                emit assetSelected(fname, "image", filePath);
            });
            connect(card, &AssetCardWidget::cardDoubleClicked, this, [this, fname, filePath](){
                emit assetDoubleClicked(fname, "image", filePath);
            });
            m_gridImages->addWidget(card, row, col);
            col++;
            if (col >= 3) {
                col = 0;
                row++;
            }
        }
    }

    // Fallback: If library directory is empty or missing, populate all 110 mathematical patterns directly
    if (row == 0 && col == 0) {
        const auto& pNames = Core::DefaultAssetsGenerator::getPatternNames();
        for (size_t i = 0; i < pNames.size(); ++i) {
            QString name = QString::fromStdString(pNames[i]);
            QImage thumbImg = Core::DefaultAssetsGenerator::generateThumbnail(static_cast<int>(i), 80, 60);
            QPixmap pix = QPixmap::fromImage(thumbImg);
            auto* card = new AssetCardWidget(name, "200", pix, m_tabImages);
            card->setAssetType("image");
            card->setProperty("title", name);
            TimelineTracksWidget::cacheThumbnail(name, pix);

            connect(card, &AssetCardWidget::cardClicked, this, [this, name](){
                emit assetSelected(name, "image", "");
            });
            connect(card, &AssetCardWidget::cardDoubleClicked, this, [this, name](){
                emit assetDoubleClicked(name, "image", "");
            });
            m_gridImages->addWidget(card, row, col);
            col++;
            if (col >= 3) {
                col = 0;
                row++;
            }
        }
    }
}

void AssetLibraryPanel::populateMyMediaTab() {
    QString appDir = QCoreApplication::applicationDirPath();
    QStringList searchDirs = {
        appDir + "/assets/user_media",
        appDir + "/assets/library",
        appDir + "/../assets/library",
        appDir + "/../../assets/library"
    };

    QString userDir;
    for (const auto& d : searchDirs) {
        if (QFileInfo::exists(d)) {
            userDir = d;
            break;
        }
    }
    if (userDir.isEmpty()) return;

    QDir dir(userDir);
    QStringList files = dir.entryList({"*.mp4", "*.avi", "*.mov", "*.gif", "*.png", "*.jpg"}, QDir::Files, QDir::Time);

    int row = 0, col = 0;
    for (const auto& fname : files) {
        QString ext = QFileInfo(fname).suffix().toLower();
        QString badge = (ext == "mp4" || ext == "avi" || ext == "mov") ? "VID" : ((ext == "gif") ? "GIF" : "IMG");
        QString filePath = userDir + "/" + fname;

        QImage thumbImg = Core::MediaLoader::generateThumbnail(filePath, 80, 60);
        QPixmap thumbPix = QPixmap::fromImage(thumbImg);
        if (thumbPix.isNull()) {
            thumbPix = generateProceduralThumbnail(fname, badge, 80, 60);
        }

        auto* card = new AssetCardWidget(fname, badge, thumbPix, m_tabMyMedia);
        card->setFilePath(filePath);
        card->setProperty("title", fname);
        TimelineTracksWidget::cacheThumbnail(fname, thumbPix);
        TimelineTracksWidget::cacheThumbnail(filePath, thumbPix);

        QString typeStr = (badge == "VID" || badge == "GIF") ? "video" : "image";
        card->setAssetType(typeStr);

        connect(card, &AssetCardWidget::cardClicked, this, [this, fname, typeStr, filePath](){
            emit assetSelected(fname, typeStr, filePath);
        });
        connect(card, &AssetCardWidget::cardDoubleClicked, this, [this, fname, typeStr, filePath](){
            emit assetDoubleClicked(fname, typeStr, filePath);
        });
        m_gridMyMedia->addWidget(card, row, col);
        col++;
        if (col >= 3) {
            col = 0;
            row++;
        }
        if (row * 3 + col > 30) break;
    }
}

void AssetLibraryPanel::populateColorsTab() {
    struct PresetDef {
        QString title;
        QString badge;
        QString type;
        double duration;
        std::function<QPixmap()> makePix;
    };

    std::vector<PresetDef> presets = {
        {"Text", "TXT", "text", 5.0, []() {
            QPixmap p(80, 60);
            p.fill(QColor(10, 18, 30));
            QPainter pt(&p);
            pt.setRenderHint(QPainter::Antialiasing);
            pt.setPen(QPen(QColor(0, 229, 255, 50), 1.0));
            for (int y = 0; y < 60; y += 8) pt.drawLine(0, y, 80, y);
            pt.setFont(QFont("Inter", 20, QFont::Bold));
            pt.setPen(QColor(0, 229, 255));
            pt.drawText(QRectF(0, 0, 80, 60), Qt::AlignCenter, "Aa");
            return p;
        }},
        {"Solid", "CLR", "color", 5.0, []() {
            QPixmap p(80, 60);
            QPainter pt(&p);
            QLinearGradient g(0, 0, 80, 60);
            g.setColorAt(0.0, QColor(255, 40, 120));
            g.setColorAt(1.0, QColor(140, 10, 80));
            pt.fillRect(0, 0, 80, 60, g);
            return p;
        }},
        {"Gradient", "CLR", "color", 5.0, []() {
            QPixmap p(80, 60);
            QPainter pt(&p);
            QLinearGradient g(0, 0, 80, 60);
            g.setColorAt(0.0, QColor(0, 229, 255));
            g.setColorAt(1.0, QColor(213, 0, 249));
            pt.fillRect(0, 0, 80, 60, g);
            return p;
        }},
        {"Rainbow", "CLR", "color", 5.0, []() {
            QPixmap p(80, 60);
            QPainter pt(&p);
            QLinearGradient g(0, 0, 80, 0);
            g.setColorAt(0.00, QColor(255, 0, 0));
            g.setColorAt(0.20, QColor(255, 165, 0));
            g.setColorAt(0.40, QColor(255, 255, 0));
            g.setColorAt(0.60, QColor(0, 230, 118));
            g.setColorAt(0.80, QColor(0, 229, 255));
            g.setColorAt(1.00, QColor(213, 0, 249));
            pt.fillRect(0, 0, 80, 60, g);
            return p;
        }},
        {"Fade In", "FX", "transition", 1.0, []() {
            QPixmap p(80, 60);
            QPainter pt(&p);
            QLinearGradient g(0, 0, 80, 0);
            g.setColorAt(0.0, QColor(0, 0, 0));
            g.setColorAt(1.0, QColor(0, 229, 255));
            pt.fillRect(0, 0, 80, 60, g);
            pt.setPen(QColor(255, 255, 255, 200));
            pt.setFont(QFont("Inter", 8, QFont::Bold));
            pt.drawText(QRectF(0, 0, 80, 60), Qt::AlignCenter, "FADE IN");
            return p;
        }},
        {"Fade Out", "FX", "transition", 1.0, []() {
            QPixmap p(80, 60);
            QPainter pt(&p);
            QLinearGradient g(0, 0, 80, 0);
            g.setColorAt(0.0, QColor(213, 0, 249));
            g.setColorAt(1.0, QColor(0, 0, 0));
            pt.fillRect(0, 0, 80, 60, g);
            pt.setPen(QColor(255, 255, 255, 200));
            pt.setFont(QFont("Inter", 8, QFont::Bold));
            pt.drawText(QRectF(0, 0, 80, 60), Qt::AlignCenter, "FADE OUT");
            return p;
        }},
        {"Crossfade", "FX", "transition", 1.0, []() {
            QPixmap p(80, 60);
            QPainter pt(&p);
            QLinearGradient g(0, 0, 80, 60);
            g.setColorAt(0.0, QColor(0, 229, 255));
            g.setColorAt(0.5, QColor(255, 160, 0));
            g.setColorAt(1.0, QColor(213, 0, 249));
            pt.fillRect(0, 0, 80, 60, g);
            pt.setPen(QColor(0, 0, 0, 180));
            pt.setFont(QFont("Inter", 8, QFont::Bold));
            pt.drawText(QRectF(0, 0, 80, 60), Qt::AlignCenter, "CROSSFADE");
            return p;
        }},
    };

    int row = 0, col = 0;
    for (const auto& p : presets) {
        QPixmap pix = p.makePix();
        auto* card = new AssetCardWidget(p.title, p.badge, pix, m_tabColors);
        card->setAssetType(p.type);
        card->setDuration(p.duration);
        card->setProperty("title", p.title);
        TimelineTracksWidget::cacheThumbnail(p.title, pix);

        QString title = p.title;
        QString type = p.type;
        connect(card, &AssetCardWidget::cardClicked, this, [this, title, type](){
            emit assetSelected(title, type, "");
        });
        connect(card, &AssetCardWidget::cardDoubleClicked, this, [this, title, type](){
            emit assetDoubleClicked(title, type, "");
        });
        m_gridColors->addWidget(card, row, col);
        col++;
        if (col >= 3) {
            col = 0;
            row++;
        }
    }
}

void AssetLibraryPanel::populateAnimationsTab() {
    int row = 0, col = 0;

    // 1. Procedural Running Animation Presets (1:1 with Python)
    struct ProceduralAnimPreset {
        QString title;
        QString badge;
        QString type;
        QString assetPath;
    };
    std::vector<ProceduralAnimPreset> animPresets = {
        {"Ubur-ubur (Jellyfish)", "GIF", "animation", "anim_jellyfish"},
        {"Butterfly (Kupu-kupu)", "GIF", "animation", "anim_butterfly"},
        {"Shockwave", "GIF", "animation", "anim_shockwave"},
        {"Explode", "GIF", "animation", "anim_explode"},
        {"Running Flash", "GIF", "animation", "running_flash"},
        {"Running Pulse", "GIF", "animation", "running_pulse"},
        {"Running Dots", "GIF", "animation", "running_dots"},
        {"Running Rainbow", "GIF", "animation", "running_rainbow"},
        {"Expanding Rings", "GIF", "animation", "anim_rings"},
        {"Plasma Void", "GIF", "animation", "anim_plasma"}
    };

    for (const auto& p : animPresets) {
        QImage f = Model::TimelineClip::generateProceduralFrame(p.title, 0.25, 1.0, 80, 60);
        QPixmap pix = QPixmap::fromImage(f);
        auto* card = new AssetCardWidget(p.title, p.badge, pix, m_tabAnimation);
        card->setAssetType("animation");
        card->setFilePath(p.assetPath);
        card->setProperty("title", p.title);
        TimelineTracksWidget::cacheThumbnail(p.title, pix);
        TimelineTracksWidget::cacheThumbnail(p.assetPath, pix);

        connect(card, &AssetCardWidget::cardClicked, this, [this, p](){
            emit assetSelected(p.title, "animation", p.assetPath);
        });
        connect(card, &AssetCardWidget::cardDoubleClicked, this, [this, p](){
            emit assetDoubleClicked(p.title, "animation", p.assetPath);
        });
        m_gridAnimation->addWidget(card, row, col);
        col++;
        if (col >= 3) {
            col = 0;
            row++;
        }
    }

    // 2. Pre-rendered GIF & BIN animations from disk
    QString appDir = QCoreApplication::applicationDirPath();
    QStringList searchDirs = {
        appDir + "/assets/animations",
        appDir + "/../assets/animations",
        appDir + "/../../assets/animations"
    };

    QString animDir;
    for (const auto& d : searchDirs) {
        if (QFileInfo::exists(d)) {
            animDir = d;
            break;
        }
    }

    int diskAnimCount = 0;
    if (!animDir.isEmpty()) {
        QDir dir(animDir);
        QStringList files = dir.entryList({"*.gif", "*.bin"}, QDir::Files, QDir::Name);
        diskAnimCount = files.size();

        for (const auto& fname : files) {
            QString badge = fname.endsWith(".gif", Qt::CaseInsensitive) ? "GIF" : "BIN";
            QString baseName = QFileInfo(fname).completeBaseName();

            // Check if pre-rendered PNG thumbnail exists
            QString thumbPath = animDir + "/thumbnails/" + baseName + ".png";
            if (!QFileInfo::exists(thumbPath)) {
                thumbPath = appDir + "/../../assets/animations/thumbnails/" + baseName + ".png";
            }

            auto* card = new AssetCardWidget(fname, badge, thumbPath, m_tabAnimation);
            card->setProperty("title", fname);
            QString fullAnimPath = animDir + "/" + fname;
            card->setFilePath(fullAnimPath);
            card->setAssetType("animation");
            TimelineTracksWidget::cacheThumbnail(fname, card->pixmap());
            TimelineTracksWidget::cacheThumbnail(fullAnimPath, card->pixmap());

            connect(card, &AssetCardWidget::cardClicked, this, [this, fname, fullAnimPath](){
                emit assetSelected(fname, "animation", fullAnimPath);
            });
            connect(card, &AssetCardWidget::cardDoubleClicked, this, [this, fname, fullAnimPath](){
                emit assetDoubleClicked(fname, "animation", fullAnimPath);
            });
            m_gridAnimation->addWidget(card, row, col);
            col++;
            if (col >= 3) {
                col = 0;
                row++;
            }
        }
    }

    // Fallback: If animations directory is empty or missing, populate all 110 mathematical patterns directly
    if (diskAnimCount == 0 && row <= 4) {
        const auto& pNames = Core::DefaultAssetsGenerator::getPatternNames();
        for (size_t i = 0; i < pNames.size(); ++i) {
            QString name = QString::fromStdString(pNames[i]);
            QImage thumbImg = Core::DefaultAssetsGenerator::generateThumbnail(static_cast<int>(i), 80, 60);
            QPixmap pix = QPixmap::fromImage(thumbImg);
            auto* card = new AssetCardWidget(name, "GIF", pix, m_tabAnimation);
            card->setAssetType("animation");
            card->setProperty("title", name);
            TimelineTracksWidget::cacheThumbnail(name, pix);

            connect(card, &AssetCardWidget::cardClicked, this, [this, name](){
                emit assetSelected(name, "animation", "");
            });
            connect(card, &AssetCardWidget::cardDoubleClicked, this, [this, name](){
                emit assetDoubleClicked(name, "animation", "");
            });
            m_gridAnimation->addWidget(card, row, col);
            col++;
            if (col >= 3) {
                col = 0;
                row++;
            }
        }
    }
}

void AssetLibraryPanel::openImportDialog() {
    QStringList files = QFileDialog::getOpenFileNames(
        this,
        "Import Media (MP4 / GIF / PNG / JPG)",
        "",
        "Media Files (*.mp4 *.gif *.bin *.png *.jpg *.jpeg *.bmp *.avi *.mov);;All Files (*.*)"
    );
    for (const auto& f : files) {
        addMediaFile(f);
    }
}

void AssetLibraryPanel::addMediaFile(const QString& filePath) {
    if (filePath.isEmpty() || !QFileInfo::exists(filePath)) return;

    QFileInfo info(filePath);
    QString fname = info.fileName();
    QString ext = info.suffix().toLower();
    QString badge = (ext == "mp4" || ext == "avi" || ext == "mov") ? "VID" : ((ext == "gif") ? "GIF" : (ext == "bin" ? "BIN" : "IMG"));

    QImage thumbImg = Core::MediaLoader::generateThumbnail(filePath, 80, 60);
    QPixmap thumbPix = QPixmap::fromImage(thumbImg);
    if (thumbPix.isNull()) {
        thumbPix = generateProceduralThumbnail(fname, badge, 80, 60);
    }

    auto* card = new AssetCardWidget(fname, badge, thumbPix, m_tabMyMedia);
    card->setFilePath(filePath);
    card->setProperty("title", fname);

    QString typeStr = (badge == "VID" || badge == "GIF") ? "video" : (badge == "BIN" ? "animation" : "image");
    card->setAssetType(typeStr);

    connect(card, &AssetCardWidget::cardClicked, this, [this, fname, typeStr, filePath](){
        emit assetSelected(fname, typeStr, filePath);
    });
    connect(card, &AssetCardWidget::cardDoubleClicked, this, [this, fname, typeStr, filePath](){
        emit assetDoubleClicked(fname, typeStr, filePath);
    });

    int count = m_gridMyMedia->count();
    int row = count / 3;
    int col = count % 3;
    m_gridMyMedia->addWidget(card, row, col);

    m_tabWidget->setCurrentIndex(1); // Switch to My Media tab
}

} // namespace Trisuka::UI
