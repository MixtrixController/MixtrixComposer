#pragma once

#include <QOpenGLWidget>
#include <QOpenGLFunctions>
#include <QTimer>
#include <QMatrix4x4>
#include <QVector3D>
#include <QImage>
#include <QPoint>
#include <QColor>
#include <vector>

namespace Trisuka::GL {

enum class SimulatorMode {
    VideoCanvas,
    LEDSimulator,
    Orbit3D,
    Dome,
    Linear
};

enum class LeviwandMode {
    Orbit,
    Spinning,
    Vertical
};

struct UmbrellaLED {
    float nx;    // Normalized x in [-1.0, 1.0]
    float ny;    // Normalized y in [-1.0, 1.0]
    float u;     // Texture u coordinate [0.0, 1.0]
    float v;     // Texture v coordinate [0.0, 1.0]
    int row;     // Row index (0 to 32)
    int col;     // Column index in row
    bool isP2;   // true if row >= 23 (LED >= 990)
    float x3d, y3d, z3d; // 3D coordinates on dome
    int ribbonCol;
    int ribbonRow;
    int ribbonCount;
};

struct SimTrackData {
    QString name;
    QString deviceType = "UMBRELLA"; // "UMBRELLA" or "LEVIWAND"
    QImage canvasImage;
    std::vector<QColor> ledColors;
    bool isSelected = false;
};

class SimulatorGLWidget : public QOpenGLWidget, protected QOpenGLFunctions {
    Q_OBJECT
public:
    explicit SimulatorGLWidget(QWidget* parent = nullptr);
    ~SimulatorGLWidget() override = default;

    void setMode(SimulatorMode mode);
    SimulatorMode mode() const { return m_mode; }

    void setUmbrellaMode(const QString& mode);
    QString umbrellaMode() const { return (m_mode == SimulatorMode::Linear) ? "Linear" : "Dome"; }

    void set3DMode(bool enabled);
    bool is3DMode() const { return m_is3DMode; }
    bool toggle3DMode();

    void setShowGuides(bool show);
    bool showGuides() const { return m_showGuides; }

    void setDeviceType(const QString& type);
    QString deviceType() const { return m_deviceType; }

    void setLeviwandMode(LeviwandMode mode);
    LeviwandMode leviwandMode() const { return m_leviwandMode; }

    void setActiveDevice(bool active);
    bool hasActiveDevice() const { return m_hasActiveDevice; }

    void setTrackName(const QString& name);
    QString trackName() const { return m_trackName; }

    void setSampleImage(const QImage& img);
    void setPlayheadTime(double timeSec);

    void setMultiTracks(const std::vector<SimTrackData>& tracks);
    const std::vector<SimTrackData>& multiTracks() const { return m_multiTracks; }

    const std::vector<UmbrellaLED>& umbrellaLeds() const { return m_umbrellaLeds; }
    const std::vector<QColor>& ledColors() const { return m_ledColors; }

public slots:
    void resetCamera();

signals:
    void modeChanged(SimulatorMode mode);
    void leviwandModeChanged(LeviwandMode mode);

protected:
    void initializeGL() override;
    void resizeGL(int w, int h) override;
    void paintGL() override;

    void mousePressEvent(QMouseEvent* event) override;
    void mouseMoveEvent(QMouseEvent* event) override;
    void mouseReleaseEvent(QMouseEvent* event) override;
    void wheelEvent(QWheelEvent* event) override;
    void mouseDoubleClickEvent(QMouseEvent* event) override;

private:
    void initUmbrellaGeometry();
    void sampleLedColors();

    void renderUmbrellaDome(QPainter& p);
    void renderUmbrellaLinear(QPainter& p);
    void renderUmbrella3DOrbit(QPainter& p);

    void renderUmbrellaSlot(QPainter& p, double vx, double vy, double vw, double vh, const SimTrackData& track);
    void renderLeviwandSlot(QPainter& p, double vx, double vy, double vw, double vh, const SimTrackData& track);

    // Leviwand Renderers
    void renderLeviwandOrbit(QPainter& p);
    void renderLeviwandSpin(QPainter& p);
    void renderLeviwandVertical(QPainter& p);

    SimulatorMode m_mode = SimulatorMode::Dome;
    QString m_deviceType = "UMBRELLA";
    LeviwandMode m_leviwandMode = LeviwandMode::Orbit;
    bool m_is3DMode = false;
    bool m_showGuides = true;
    QString m_trackName = "Payung 1";

    bool m_hasActiveDevice = false;
    QTimer* m_frameTimer = nullptr;

    // Simulation state
    double m_timeSec = 0.0;
    float m_animPhase = 0.0f;
    QImage m_canvasTexture;
    std::vector<UmbrellaLED> m_umbrellaLeds;
    std::vector<QColor> m_ledColors;
    std::vector<SimTrackData> m_multiTracks;

    // 3D Camera Controls
    float m_camYaw = 30.0f;       // Horizontal rotation in degrees
    float m_camPitch = 28.0f;     // Vertical tilt in degrees
    float m_camZoom = 1.0f;       // Zoom scale multiplier
    bool m_isDragging = false;
    QPoint m_lastMousePos;
};

} // namespace Trisuka::GL
