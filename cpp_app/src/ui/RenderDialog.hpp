#pragma once

#include <QDialog>
#include <QVBoxLayout>
#include <QHBoxLayout>
#include <QSplitter>
#include <QListWidget>
#include <QComboBox>
#include <QCheckBox>
#include <QLineEdit>
#include <QLabel>
#include <QProgressBar>
#include <QPushButton>
#include <QPoint>
#include <QMouseEvent>
#include <memory>
#include <atomic>
#include "../model/DeviceTrack.hpp"
#include "../core/BinaryRenderer.hpp"
#include "../core/SerialUploader.hpp"

namespace Trisuka::UI {

struct BankTarget {
    QString code;
    QString label;
    QString badgeColor;
    int bankIdx;
};

class RenderDialog : public QDialog {
    Q_OBJECT
public:
    explicit RenderDialog(
        const std::vector<Trisuka::Model::DeviceTrack>& tracks,
        double startRange,
        double endRange,
        int fps = 25,
        QWidget* parent = nullptr
    );
    ~RenderDialog() override;

protected:
    void mousePressEvent(QMouseEvent* event) override;
    void mouseMoveEvent(QMouseEvent* event) override;
    void mouseReleaseEvent(QMouseEvent* event) override;

private slots:
    void onTrackSelected(int row);
    void onDeviceSelected(int row);
    void onBankSelected(int row);
    void scanDevices();
    void startRenderAndUpload();
    void exportBinFile();
    void cancelRender();
    void onDeleteBankClicked();
    void onUploadProgress(qint64 curr, qint64 total, double pct, double kbps, const QString& status);
    void onUploadFinished(bool success, const QString& message);

private:
    std::vector<Trisuka::Model::DeviceTrack> m_tracks;
    double m_startRange = 0.0;
    double m_endRange = 30.0;
    int m_fps = 25;

    // Selected state
    int m_selectedTrackIdx = 0;
    QString m_selectedPort = "SIMULATION";
    QString m_selectedTargetCode = "bank1";
    Trisuka::Core::DeviceInfo m_selectedDeviceInfo;

    // Worker threads
    std::atomic<bool> m_isCancelled{false};
    Trisuka::Core::SerialUploaderWorker* m_uploadWorker = nullptr;

    // UI Widgets
    QFrame* m_card = nullptr;
    QSplitter* m_mainSplitter = nullptr;
    QSplitter* m_leftSplitter = nullptr;
    QListWidget* m_listTracks = nullptr;
    QFrame* m_frameLeviwandMode = nullptr;
    QComboBox* m_comboLeviwandMode = nullptr;
    QFrame* m_frameUmbrellaMode = nullptr;
    QComboBox* m_comboChannelMode = nullptr;

    QComboBox* m_comboFps = nullptr;
    QComboBox* m_comboChunkSize = nullptr;
    QCheckBox* m_chkEncrypt = nullptr;
    QLineEdit* m_txtEncryptKey = nullptr;

    QCheckBox* m_chkActive = nullptr;
    QListWidget* m_listDevices = nullptr;
    QPushButton* m_btnScanDevices = nullptr;

    QListWidget* m_listBanks = nullptr;
    QLabel* m_lblConnStatus = nullptr;
    QProgressBar* m_progressBar = nullptr;
    QLabel* m_lblUploadStatus = nullptr;
    QPushButton* m_btnDeleteBank = nullptr;
    QPushButton* m_btnExportBin = nullptr;
    QPushButton* m_btnCancelUpload = nullptr;
    QPushButton* m_btnExecuteUpload = nullptr;

    QPoint m_dragPos;
    bool m_dragging = false;

    QList<Trisuka::Core::DeviceInfo> m_detectedPorts;
    static const std::vector<BankTarget> s_bankTargets;

    void populateTracks();
    void populateBanks(const QList<int>& bankCounts = {});
    void updateConnectionStatus();
    void setUiFrozen(bool frozen);
    Trisuka::Core::RenderSettings getRenderSettings() const;
};

} // namespace Trisuka::UI
