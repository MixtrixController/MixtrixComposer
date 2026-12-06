#pragma once

#include <QFrame>
#include <QTabWidget>
#include <QLineEdit>
#include <QGridLayout>
#include <QLabel>
#include <QString>
#include <QPixmap>
#include <QColor>
#include "VectorIcons.hpp"

namespace Trisuka::UI {

class AssetCardWidget : public QFrame {
    Q_OBJECT
public:
    explicit AssetCardWidget(const QString& title, const QString& badge, const QString& thumbPath, QWidget* parent = nullptr);
    explicit AssetCardWidget(const QString& title, const QString& badge, const QPixmap& pixmap, QWidget* parent = nullptr);

    QString title() const { return m_title; }
    QString badge() const { return m_badge; }
    QString filePath() const { return m_filePath; }
    void setFilePath(const QString& p) { m_filePath = p; }

    QString assetType() const { return m_assetType; }
    void setAssetType(const QString& type) { m_assetType = type; }

    double duration() const { return m_duration; }
    void setDuration(double d) { m_duration = d; }

    QPixmap pixmap() const { return m_pixmap; }

signals:
    void cardClicked(const QString& title, const QString& type, const QString& filePath);
    void cardDoubleClicked(const QString& title, const QString& type, const QString& filePath);

protected:
    void mousePressEvent(QMouseEvent* event) override;
    void mouseDoubleClickEvent(QMouseEvent* event) override;
    void mouseMoveEvent(QMouseEvent* event) override;

private:
    void initUI(const QString& title, const QString& badge, const QPixmap& pixmap);

    QString m_title;
    QString m_badge;
    QString m_filePath;
    QString m_assetType = "image";
    double m_duration = 5.0;
    QPixmap m_pixmap;
    QPoint m_dragStartPos;
};

class AssetLibraryPanel : public QFrame {
    Q_OBJECT
public:
    explicit AssetLibraryPanel(QWidget* parent = nullptr);

    static QPixmap generateProceduralThumbnail(const QString& title, const QString& badge, int width = 80, int height = 60);

    void addMediaFile(const QString& filePath);
    void openImportDialog();

signals:
    void assetSelected(const QString& title, const QString& type, const QString& filePath = "");
    void assetDoubleClicked(const QString& title, const QString& type, const QString& filePath = "");
    void importMediaRequested();

private:
    void setupUI();
    void populateColorsTab();
    void populateImagesTab();
    void populateMyMediaTab();
    void populateAnimationsTab();

    QTabWidget* m_tabWidget = nullptr;

    QWidget* m_tabImages = nullptr;
    QWidget* m_tabMyMedia = nullptr;
    QWidget* m_tabColors = nullptr;
    QWidget* m_tabAnimation = nullptr;

    QLineEdit* m_searchImages = nullptr;
    QLineEdit* m_searchMyMedia = nullptr;
    QLineEdit* m_searchAnim = nullptr;

    QGridLayout* m_gridImages = nullptr;
    QGridLayout* m_gridMyMedia = nullptr;
    QGridLayout* m_gridColors = nullptr;
    QGridLayout* m_gridAnimation = nullptr;
};

} // namespace Trisuka::UI
