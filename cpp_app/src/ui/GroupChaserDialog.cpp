#include "GroupChaserDialog.hpp"
#include <QVBoxLayout>
#include <QHBoxLayout>
#include <QLabel>
#include <QPushButton>
#include <QScrollArea>
#include <QMessageBox>
#include <QMouseEvent>
#include <cmath>

namespace Trisuka::UI {

GroupChaserDialog::GroupChaserDialog(std::vector<Model::DeviceTrack>& tracks, QWidget* parent)
    : QDialog(parent), m_tracks(tracks)
{
    setWindowTitle("Multi-Device Group Chaser / Wave Effect");
    setWindowFlags(Qt::Dialog | Qt::FramelessWindowHint);
    setAttribute(Qt::WA_TranslucentBackground, true);
    setStyleSheet("QDialog { background-color: rgba(5, 7, 11, 0.75); }");

    if (parent) {
        resize(parent->size());
    } else {
        setFixedSize(560, 520);
    }

    auto* mainLayout = new QVBoxLayout(this);
    mainLayout->setContentsMargins(0, 0, 0, 0);
    mainLayout->setAlignment(Qt::AlignCenter);

    // Main Card (520 x 480)
    m_card = new QFrame(this);
    m_card->setObjectName("chaserCard");
    m_card->setFixedSize(520, 480);
    m_card->setStyleSheet(
        "QFrame {"
        "  background-color: #0b1017;"
        "  border: 2px solid #00e5ff;"
        "  border-radius: 12px;"
        "}"
    );
    mainLayout->addWidget(m_card);

    auto* cardLayout = new QVBoxLayout(m_card);
    cardLayout->setContentsMargins(18, 14, 18, 14);
    cardLayout->setSpacing(12);

    // Header Bar
    auto* hdr = new QHBoxLayout();
    auto* lblIcon = new QLabel("✦", m_card);
    lblIcon->setStyleSheet("color: #00e5ff; font-size: 16px; font-weight: bold; border: none;");
    hdr->addWidget(lblIcon);

    auto* lblTitle = new QLabel("Multi-Device Group Chaser / Wave Effect", m_card);
    lblTitle->setStyleSheet("color: #ffffff; font-size: 14px; font-weight: bold; border: none;");
    hdr->addWidget(lblTitle);
    hdr->addStretch();

    auto* btnClose = new QPushButton("✕", m_card);
    btnClose->setFixedSize(28, 28);
    btnClose->setCursor(Qt::PointingHandCursor);
    btnClose->setStyleSheet(
        "QPushButton { background: transparent; color: #8899aa; border: none; font-size: 14px; font-weight: bold; }"
        "QPushButton:hover { color: #ff5252; }"
    );
    connect(btnClose, &QPushButton::clicked, this, &QDialog::reject);
    hdr->addWidget(btnClose);
    cardLayout->addLayout(hdr);

    auto* lblDesc = new QLabel(
        "Otomatis mengatur waktu mulai klip antar device secara bertingkat untuk menciptakan efek ombak / ripple.",
        m_card
    );
    lblDesc->setStyleSheet("color: #8899aa; font-size: 11px; border: none;");
    lblDesc->setWordWrap(true);
    cardLayout->addWidget(lblDesc);

    // 1. Device Selection List
    auto* lblSel = new QLabel("Pilih Device Target:", m_card);
    lblSel->setStyleSheet("color: #00e5ff; font-size: 11px; font-weight: bold; border: none;");
    cardLayout->addWidget(lblSel);

    auto* scroll = new QScrollArea(m_card);
    scroll->setWidgetResizable(true);
    scroll->setFixedHeight(110);
    scroll->setStyleSheet("QScrollArea { background-color: #080c12; border: 1px solid #1a2333; border-radius: 6px; }");

    auto* devContainer = new QWidget();
    auto* devLayout = new QVBoxLayout(devContainer);
    devLayout->setContentsMargins(8, 6, 8, 6);
    devLayout->setSpacing(4);

    m_trackCheckboxes.clear();
    for (auto& track : m_tracks) {
        QString icon = (track.deviceType.toUpper() == "UMBRELLA") ? "☂" : "✦";
        auto* chk = new QCheckBox(QString("%1 %2 (%3 clips)").arg(icon, track.name).arg(track.clips.size()), devContainer);
        chk->setChecked(true);
        chk->setStyleSheet(
            "QCheckBox { color: #d0e0f5; font-size: 11px; border: none; }"
            "QCheckBox::indicator { width: 14px; height: 14px; border: 1px solid #00e5ff; border-radius: 3px; background: #0c121d; }"
            "QCheckBox::indicator:checked { background: #00e5ff; }"
        );
        devLayout->addWidget(chk);
        m_trackCheckboxes.push_back({&track, chk});
    }

    if (m_tracks.empty()) {
        auto* lblEmpty = new QLabel("Tidak ada track/device aktif di timeline.", devContainer);
        lblEmpty->setStyleSheet("color: #667788; font-size: 11px; font-style: italic; border: none;");
        devLayout->addWidget(lblEmpty);
    }

    devLayout->addStretch();
    scroll->setWidget(devContainer);
    cardLayout->addWidget(scroll);

    // 2. Mode Selection (Cascade Patterns)
    auto* lblMode = new QLabel("Pola Ombak / Chaser Mode:", m_card);
    lblMode->setStyleSheet("color: #00e5ff; font-size: 11px; font-weight: bold; border: none;");
    cardLayout->addWidget(lblMode);

    auto* modeBox = new QHBoxLayout();
    auto* btnGroup = new QButtonGroup(this);

    m_rbForward = new QRadioButton("Forward Cascade (1 → N)", m_card);
    m_rbForward->setChecked(true);
    m_rbReverse = new QRadioButton("Reverse Cascade (N → 1)", m_card);
    m_rbCenter = new QRadioButton("Center-Out Wave", m_card);

    for (auto* rb : {m_rbForward, m_rbReverse, m_rbCenter}) {
        rb->setStyleSheet(
            "QRadioButton { color: #c0d0e8; font-size: 11px; border: none; }"
            "QRadioButton::indicator:checked { background: #00e5ff; border: 2px solid #ffffff; border-radius: 6px; }"
        );
        btnGroup->addButton(rb);
        modeBox->addWidget(rb);
    }
    cardLayout->addLayout(modeBox);

    // 3. Delay per Device (Spinbox + Slider)
    auto* lblDelay = new QLabel("Step Delay Antar Device (detik):", m_card);
    lblDelay->setStyleSheet("color: #00e5ff; font-size: 11px; font-weight: bold; border: none;");
    cardLayout->addWidget(lblDelay);

    auto* delayRow = new QHBoxLayout();
    m_spinDelay = new QDoubleSpinBox(m_card);
    m_spinDelay->setRange(0.02, 5.0);
    m_spinDelay->setSingleStep(0.05);
    m_spinDelay->setValue(0.25);
    m_spinDelay->setStyleSheet(
        "QDoubleSpinBox {"
        "  background-color: #0d1420;"
        "  color: #00e5ff;"
        "  border: 1px solid #1a2a40;"
        "  border-radius: 4px;"
        "  padding: 4px 8px;"
        "  font-weight: bold;"
        "  font-size: 12px;"
        "}"
    );

    m_sliderDelay = new QSlider(Qt::Horizontal, m_card);
    m_sliderDelay->setRange(2, 500); // 0.02 to 5.00s
    m_sliderDelay->setValue(25);      // 0.25s
    m_sliderDelay->setStyleSheet(
        "QSlider::groove:horizontal { height: 4px; background: #162235; border-radius: 2px; border: none; }"
        "QSlider::sub-page:horizontal { background: #00e5ff; border-radius: 2px; }"
        "QSlider::handle:horizontal { background: #ffffff; width: 14px; margin-top: -5px; margin-bottom: -5px; border-radius: 7px; }"
    );

    connect(m_sliderDelay, &QSlider::valueChanged, this, [this](int v) {
        m_spinDelay->setValue(v / 100.0);
    });
    connect(m_spinDelay, QOverload<double>::of(&QDoubleSpinBox::valueChanged), this, [this](double v) {
        m_sliderDelay->setValue(static_cast<int>(v * 100));
    });

    delayRow->addWidget(m_sliderDelay, 1);
    delayRow->addWidget(m_spinDelay);
    cardLayout->addLayout(delayRow);

    cardLayout->addStretch();

    // Action Buttons
    auto* btnBox = new QHBoxLayout();
    btnBox->setSpacing(10);
    btnBox->addStretch();

    auto* btnCancel = new QPushButton("Batal", m_card);
    btnCancel->setCursor(Qt::PointingHandCursor);
    btnCancel->setStyleSheet(
        "QPushButton {"
        "  background-color: #162030;"
        "  color: #a0b0c8;"
        "  border: 1px solid #283650;"
        "  border-radius: 6px;"
        "  padding: 7px 18px;"
        "  font-size: 11px;"
        "}"
        "QPushButton:hover { background-color: #202d44; color: #ffffff; }"
    );
    connect(btnCancel, &QPushButton::clicked, this, &QDialog::reject);
    btnBox->addWidget(btnCancel);

    auto* btnApply = new QPushButton("✦ Terapkan Wave Effect", m_card);
    btnApply->setCursor(Qt::PointingHandCursor);
    btnApply->setStyleSheet(
        "QPushButton {"
        "  background-color: #00e5ff;"
        "  color: #090b10;"
        "  border: none;"
        "  border-radius: 6px;"
        "  padding: 7px 20px;"
        "  font-size: 12px;"
        "  font-weight: bold;"
        "}"
        "QPushButton:hover { background-color: #33ebff; }"
    );
    connect(btnApply, &QPushButton::clicked, this, &GroupChaserDialog::applyChaser);
    btnBox->addWidget(btnApply);

    cardLayout->addLayout(btnBox);
}

void GroupChaserDialog::applyChaser() {
    std::vector<Model::DeviceTrack*> selectedTracks;
    for (auto& pair : m_trackCheckboxes) {
        if (pair.second->isChecked()) {
            selectedTracks.push_back(pair.first);
        }
    }

    if (selectedTracks.size() < 2) {
        QMessageBox::information(this, "Wave Effect", "Pilih minimal 2 device untuk menerapkan efek ombak/chaser.");
        return;
    }

    double stepDelay = m_spinDelay->value();
    int n = static_cast<int>(selectedTracks.size());

    for (int i = 0; i < n; ++i) {
        double offset = 0.0;
        if (m_rbForward->isChecked()) {
            offset = i * stepDelay;
        } else if (m_rbReverse->isChecked()) {
            offset = (n - 1 - i) * stepDelay;
        } else { // Center-Out
            double center = (n - 1) / 2.0;
            offset = std::abs(i - center) * stepDelay;
        }

        auto* track = selectedTracks[i];
        if (track->clips.empty()) continue;

        double minStart = 999999.0;
        for (const auto& c : track->clips) {
            if (c.startTime < minStart) minStart = c.startTime;
        }

        double shiftDelta = offset - minStart;
        for (auto& clip : track->clips) {
            clip.startTime = std::max(0.0, clip.startTime + shiftDelta);
        }
    }

    emit chaserApplied();
    accept();
}

void GroupChaserDialog::mousePressEvent(QMouseEvent* event) {
    if (m_card) {
        QRect cardGeo = m_card->geometry();
        QPoint pos = event->position().toPoint();
        if (!cardGeo.contains(pos)) {
            reject();
            return;
        }
        if (pos.y() - cardGeo.top() <= 50) {
            m_dragging = true;
            m_dragPos = event->globalPosition().toPoint() - m_card->pos();
            event->accept();
            return;
        }
    }
    QDialog::mousePressEvent(event);
}

void GroupChaserDialog::mouseMoveEvent(QMouseEvent* event) {
    if (m_dragging && (event->buttons() & Qt::LeftButton)) {
        m_card->move(event->globalPosition().toPoint() - m_dragPos);
        event->accept();
        return;
    }
    QDialog::mouseMoveEvent(event);
}

void GroupChaserDialog::mouseReleaseEvent(QMouseEvent* event) {
    m_dragging = false;
    QDialog::mouseReleaseEvent(event);
}

void GroupChaserDialog::keyPressEvent(QKeyEvent* event) {
    if (event->key() == Qt::Key_Escape) {
        reject();
        return;
    }
    QDialog::keyPressEvent(event);
}

} // namespace Trisuka::UI
