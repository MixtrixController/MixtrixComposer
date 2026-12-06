#include "DefaultAssetsGenerator.hpp"
#include <cmath>
#include <numbers>
#include <algorithm>
#include <vector>
#include <cstring>
#include <QDir>
#include <QFile>

namespace Trisuka::Core {

static const std::vector<std::string> s_patternNames = {
    "Concentric Echo Rings",
    "Pulsing Ripple Wave",
    "Supernova Shockwave",
    "Hypersonic Sound Ring",
    "Orbital Resonance Core",
    "Quantum Wavefront",
    "Target Radar Beacon",
    "Expanding Corona Ring",
    "Hydro Drop Ripple",
    "Gravity Well Pulse",
    "Tachyon Burst Ring",
    "Aura Sphere Expansion",
    "Sacred Lotus Mandala",
    "Twelve Petal Star Mandala",
    "Metatron Matrix Cube",
    "Flower of Life Geometry",
    "Sri Yantra Triangles",
    "Celestial Sun Wheel",
    "Golden Ratio Nautilus",
    "Hexagonal Crystal Blossom",
    "Merkaba Energy Field",
    "Vortex Octagram Star",
    "Harmonic Chladni Pattern",
    "Sacred Knot Mandala",
    "Cyan Plasma Currents",
    "Cyber Magenta Field",
    "Deep Space Nebula Wave",
    "Solar Prominence Plasma",
    "Bioluminescent Tide",
    "Electric Storm Plasma",
    "Liquid Mercury Flow",
    "Aurora Borealis Wave",
    "Quantum Foam Fluctuation",
    "Dark Energy Drift",
    "Superheated Ion Stream",
    "Plasma Filament Flare",
    "Equalizer Bar Peaks",
    "Bouncing VU Frequency",
    "Oscilloscope Waveform",
    "Sonic Laser Interference",
    "Digital Sound Horizon",
    "Acoustic Beat Nodes",
    "Cybernetic Subwoofer",
    "Harmonic Audio Ribbon",
    "Stereo Spectrum Waves",
    "Bass Pulse Shockwave",
    "Synthwave Rhythm Bars",
    "Ultrasonic Echo Field",
    "Mega Mendung Cloud Drift",
    "Kawung Golden Symmetry",
    "Parang Rusak Geometric",
    "Truntum Starfield",
    "Batik Fractal Lace",
    "Sekar Jagad Harmony",
    "Tambal Batik Mosaic",
    "Nitik Dot Matrix Batik",
    "Nusantara Cyber Loom",
    "Wayang Silhouette Wave",
    "Keris Flame Damascene",
    "Songket Gold Weave",
    "Infinite Cyber Tunnel",
    "Time Warp Vortex",
    "Event Horizon Swirl",
    "Double Helix Twist",
    "Optical Moire Spiral",
    "Hypercube 4D Tesseract",
    "Chroma Spiral Tunnel",
    "Fibonacci Spiral Galaxy",
    "Kaleidoscope Tunnel",
    "Wormhole Singularity",
    "Centrifugal Light Swirl",
    "Vortex Pinwheel",
    "Dual Laser Fan Sweep",
    "Crosshair Targeting HUD",
    "Particle Accelerator Ring",
    "Strobe Chaser Cannon",
    "Matrix Digital Phosphor",
    "Subatomic Electron Orbits",
    "Tachyon Laser Beams",
    "Photon Torpedo Arc",
    "Superconductor Magnetic Flux",
    "Neon Shuriken Blades",
    "Arc Reactor Core",
    "Laser Grid Matrix",
    "Campfire Flame Dance",
    "Volcanic Lava Veins",
    "Lightning Branch Arc",
    "Ocean Wave Crest",
    "Tornado Funnel Twist",
    "Glacier Ice Shimmer",
    "Blizzard Snowflake Drift",
    "Desert Dune Ripples",
    "Biolum Jellyfish Glow",
    "Dragon Scale Armor",
    "Dragonfly Wings Iridescence",
    "Firefly Night Swarm",
    "Smooth Spectrum Flow",
    "All Colour Prismatic Ribbon",
    "Neon Horizon Sunset",
    "Midnight Cyberpunk Grid",
    "Monochrome Diamond Pulse",
    "Emerald Crystal Lattice",
    "Amethyst Quartz Shimmer",
    "Sapphire Flow Wave",
    "Cobalt Cyan Ribbon",
    "Ruby Ember Glow",
    "Amber Solar Radiance",
    "Obsidian Glass Fracture",
    "Cosmic Explode Blast",
    "Neon Butterfly Wings"
};

const std::vector<std::string>& DefaultAssetsGenerator::getPatternNames() {
    return s_patternNames;
}

int DefaultAssetsGenerator::getPatternCount() {
    return static_cast<int>(s_patternNames.size());
}

std::string DefaultAssetsGenerator::getPatternName(int index) {
    if (index >= 0 && index < static_cast<int>(s_patternNames.size())) {
        return s_patternNames[index];
    }
    return "";
}

int DefaultAssetsGenerator::findPatternIndex(const std::string& name) {
    for (size_t i = 0; i < s_patternNames.size(); ++i) {
        if (s_patternNames[i] == name) return static_cast<int>(i);
    }
    return -1;
}

cv::Mat DefaultAssetsGenerator::generatePatternFrame(int index, int width, int height, double t) {
    cv::Mat img = cv::Mat::zeros(height, width, CV_8UC3);
    if (width <= 0 || height <= 0) return img;

    const double cx = width / 2.0;
    const double cy = height / 2.0;
    const int category = index / 12;
    const int sub = index % 12;
    double norm_t = std::fmod(t, 1.0);
    if (norm_t < 0.0) norm_t += 1.0;
    const double TWO_PI = 2.0 * std::numbers::pi;

    // Coordinate grid: Y=+1.0 is TOP (row 0), Y=-1.0 is BOTTOM (row height-1)
    // Angle: +pi/2 is UP (towards row 0 / top of screen)
    cv::Mat xx(height, width, CV_64F);
    cv::Mat yy(height, width, CV_64F);
    cv::Mat dist(height, width, CV_64F);
    cv::Mat angle(height, width, CV_64F);

    for (int r = 0; r < height; ++r) {
        double y_coord = (height > 1) ? (1.0 - (2.0 * r) / (height - 1)) : 0.0;
        double* p_xx = xx.ptr<double>(r);
        double* p_yy = yy.ptr<double>(r);
        double* p_dist = dist.ptr<double>(r);
        double* p_angle = angle.ptr<double>(r);
        for (int c = 0; c < width; ++c) {
            double x_coord = (width > 1) ? (-1.0 + (2.0 * c) / (width - 1)) : 0.0;
            p_xx[c] = x_coord;
            p_yy[c] = y_coord;
            p_dist[c] = std::sqrt(x_coord * x_coord + y_coord * y_coord) + 1e-5;
            p_angle[c] = std::atan2(y_coord, x_coord);
        }
    }

    if (category == 0) {
        // Category 0: Expanding Rings & Concentric Ripples (12 distinct formulas)
        for (int y = 0; y < height; ++y) {
            const double* p_xx = xx.ptr<double>(y);
            const double* p_yy = yy.ptr<double>(y);
            const double* p_dist = dist.ptr<double>(y);
            const double* p_angle = angle.ptr<double>(y);
            cv::Vec3b* p_img = img.ptr<cv::Vec3b>(y);

            for (int x = 0; x < width; ++x) {
                const double x_val = p_xx[x];
                const double y_val = p_yy[x];
                const double d = p_dist[x];
                const double ang = p_angle[x];

                if (sub == 0) {
                    // Concentric Echo Rings: smooth sine rings expanding
                    double val = std::sin(d * 18.0 - norm_t * TWO_PI * 2.0) * 0.5 + 0.5;
                    p_img[x][0] = static_cast<uchar>(std::clamp(val * 40.0, 0.0, 255.0));
                    p_img[x][1] = static_cast<uchar>(std::clamp(val * 229.0, 0.0, 255.0));
                    p_img[x][2] = static_cast<uchar>(std::clamp(val * 255.0, 0.0, 255.0));
                } else if (sub == 1) {
                    // Dual Offset Ripples: two interfering centers
                    double d1 = std::sqrt((x_val - 0.35) * (x_val - 0.35) + y_val * y_val);
                    double d2 = std::sqrt((x_val + 0.35) * (x_val + 0.35) + y_val * y_val);
                    double val = (std::sin(d1 * 20.0 - norm_t * TWO_PI * 2.0) + std::sin(d2 * 20.0 - norm_t * TWO_PI * 2.0)) * 0.25 + 0.5;
                    p_img[x][0] = static_cast<uchar>(std::clamp(val * 213.0, 0.0, 255.0));
                    p_img[x][1] = static_cast<uchar>(std::clamp(val * 80.0, 0.0, 255.0));
                    p_img[x][2] = static_cast<uchar>(std::clamp(val * 249.0, 0.0, 255.0));
                } else if (sub == 2) {
                    // Supernova Shockwave: expanding high-energy ring with smooth cyclic fade
                    double ring_r = norm_t * 1.35;
                    double fade = std::max(0.0, 1.0 - norm_t);
                    double r_diff = std::abs(d - ring_r);
                    double spike = std::cos(ang * 16.0) * 0.05;
                    double ring = std::exp(-((r_diff + spike) * (r_diff + spike)) / 0.015) * fade;
                    p_img[x][0] = static_cast<uchar>(std::clamp(ring * 255.0, 0.0, 255.0));
                    p_img[x][1] = static_cast<uchar>(std::clamp(ring * 180.0, 0.0, 255.0));
                    p_img[x][2] = static_cast<uchar>(std::clamp(ring * 40.0, 0.0, 255.0));
                } else if (sub == 3) {
                    // Hypersonic Sound Ring: elliptical Mach wave compression
                    double ellip_dist = std::sqrt((x_val * 0.6) * (x_val * 0.6) + (y_val * 1.4) * (y_val * 1.4));
                    double val = std::sin(ellip_dist * 22.0 - norm_t * TWO_PI * 2.0) * 0.5 + 0.5;
                    p_img[x][0] = 0;
                    p_img[x][1] = static_cast<uchar>(std::clamp(val * 230.0, 0.0, 255.0));
                    p_img[x][2] = static_cast<uchar>(std::clamp(val * 118.0, 0.0, 255.0));
                } else if (sub == 4) {
                    // Concentric Square Diamond Rings
                    double diamond = std::max(std::abs(x_val), std::abs(y_val));
                    double val = std::sin(diamond * 18.0 - norm_t * TWO_PI * 2.0) * 0.5 + 0.5;
                    p_img[x][0] = static_cast<uchar>(std::clamp(val * 255.0, 0.0, 255.0));
                    p_img[x][1] = static_cast<uchar>(std::clamp(val * 128.0, 0.0, 255.0));
                    p_img[x][2] = static_cast<uchar>(std::clamp(val * 255.0, 0.0, 255.0));
                } else if (sub == 5) {
                    // Hexagonal Expanding Wavefront
                    double hex_d = std::max(std::abs(x_val) * 0.866 + std::abs(y_val) * 0.5, std::abs(y_val));
                    double val = std::sin(hex_d * 20.0 - norm_t * TWO_PI * 2.0) * 0.5 + 0.5;
                    p_img[x][0] = 0;
                    p_img[x][1] = static_cast<uchar>(std::clamp(val * 255.0, 0.0, 255.0));
                    p_img[x][2] = static_cast<uchar>(std::clamp(val * 200.0, 0.0, 255.0));
                } else if (sub == 6) {
                    // Target Radar Beacon: smooth 360-degree sweep beam + rings
                    double beam = (std::sin(ang - norm_t * TWO_PI) > 0.94) ? 0.8 : 0.0;
                    double rings = std::sin(d * 16.0) * 0.3 + 0.3;
                    double val = std::clamp(beam + rings, 0.0, 1.0);
                    p_img[x][0] = static_cast<uchar>(std::clamp(val * 30.0, 0.0, 255.0));
                    p_img[x][1] = static_cast<uchar>(std::clamp(val * 255.0, 0.0, 255.0));
                    p_img[x][2] = static_cast<uchar>(std::clamp(val * 60.0, 0.0, 255.0));
                } else if (sub == 7) {
                    // Coronal Plasma Flare Ring
                    double noise = std::sin(ang * 7.0 + norm_t * TWO_PI) * 0.08;
                    double r_diff = std::abs(d - (0.55 + noise));
                    double val = std::exp(-(r_diff * r_diff) / 0.02);
                    p_img[x][0] = static_cast<uchar>(std::clamp(val * 255.0, 0.0, 255.0));
                    p_img[x][1] = static_cast<uchar>(std::clamp(val * 100.0, 0.0, 255.0));
                    p_img[x][2] = 0;
                } else if (sub == 8) {
                    // Hydro Droplet Impact: multiple centered rings
                    double d3 = std::sqrt(x_val * x_val + (y_val - 0.2) * (y_val - 0.2));
                    double val = std::sin(d3 * 26.0 - norm_t * TWO_PI * 2.0) * std::exp(-d3 * 1.5);
                    val = std::clamp(val * 0.8 + 0.2, 0.0, 1.0);
                    p_img[x][0] = static_cast<uchar>(std::clamp(val * 40.0, 0.0, 255.0));
                    p_img[x][1] = static_cast<uchar>(std::clamp(val * 180.0, 0.0, 255.0));
                    p_img[x][2] = static_cast<uchar>(std::clamp(val * 255.0, 0.0, 255.0));
                } else if (sub == 9) {
                    // Gravitational Lensing Pulse
                    double val = std::sin(std::sqrt(d) * 16.0 - norm_t * TWO_PI * 2.0) * 0.5 + 0.5;
                    p_img[x][0] = static_cast<uchar>(std::clamp(val * 180.0, 0.0, 255.0));
                    p_img[x][1] = 0;
                    p_img[x][2] = static_cast<uchar>(std::clamp(val * 220.0, 0.0, 255.0));
                } else if (sub == 10) {
                    // Tachyon Strobe Dash Rings
                    bool dash = (std::sin(ang * 24.0) > 0.0);
                    bool ring = (std::sin(d * 20.0 - norm_t * TWO_PI * 3.0) > 0.4);
                    double val = (dash && ring) ? 1.0 : 0.0;
                    p_img[x][0] = static_cast<uchar>(val * 255.0);
                    p_img[x][1] = static_cast<uchar>(val * 255.0);
                    p_img[x][2] = static_cast<uchar>(val * 255.0);
                } else {
                    // Aura Sphere Expansion
                    double pulse = std::sin(norm_t * TWO_PI) * 0.2 + 0.6;
                    double val = std::pow(std::clamp(1.0 - (d / pulse), 0.0, 1.0), 1.8);
                    p_img[x][0] = 0;
                    p_img[x][1] = static_cast<uchar>(std::clamp(val * 229.0, 0.0, 255.0));
                    p_img[x][2] = static_cast<uchar>(std::clamp(val * 255.0, 0.0, 255.0));
                }
            }
        }
    } else if (category == 1) {
        // Category 1: Sacred Geometry & Mandalas (12 distinct formulas, integer cyclic rotations)
        const double rot_ang = norm_t * (1 + (sub % 3)) * TWO_PI;
        const double rad_max = std::min(width, height) * 0.44;

        if (sub == 0) {
            // 8-Petal Sacred Lotus
            for (int p = 0; p < 8; ++p) {
                double a = rot_ang + (p * std::numbers::pi / 4.0);
                int px = static_cast<int>(cx + std::cos(a) * rad_max * 0.5);
                int py = static_cast<int>(cy - std::sin(a) * rad_max * 0.5);
                cv::circle(img, cv::Point(px, py), static_cast<int>(rad_max * 0.4), cv::Scalar(0, 229, 255), 1, cv::LINE_AA);
            }
            cv::circle(img, cv::Point(static_cast<int>(cx), static_cast<int>(cy)), static_cast<int>(rad_max * 0.2), cv::Scalar(255, 128, 255), 1, cv::LINE_AA);
        } else if (sub == 1) {
            // 12-Petal Star Mandala
            for (int p = 0; p < 12; ++p) {
                double a = rot_ang + (p * std::numbers::pi / 6.0);
                int px = static_cast<int>(cx + std::cos(a) * rad_max * 0.7);
                int py = static_cast<int>(cy - std::sin(a) * rad_max * 0.7);
                cv::line(img, cv::Point(static_cast<int>(cx), static_cast<int>(cy)), cv::Point(px, py), cv::Scalar(213, 0, 249), 1, cv::LINE_AA);
                cv::circle(img, cv::Point(px, py), 4, cv::Scalar(0, 230, 118), -1);
            }
        } else if (sub == 2) {
            // Metatron Matrix Cube
            for (int p = 0; p < 6; ++p) {
                double a = rot_ang + (p * std::numbers::pi / 3.0);
                int px = static_cast<int>(cx + std::cos(a) * rad_max * 0.6);
                int py = static_cast<int>(cy - std::sin(a) * rad_max * 0.6);
                cv::circle(img, cv::Point(px, py), static_cast<int>(rad_max * 0.3), cv::Scalar(255, 215, 0), 1, cv::LINE_AA);
                for (int q = 0; q < 6; ++q) {
                    double qa = rot_ang + (q * std::numbers::pi / 3.0);
                    int qx = static_cast<int>(cx + std::cos(qa) * rad_max * 0.6);
                    int qy = static_cast<int>(cy - std::sin(qa) * rad_max * 0.6);
                    cv::line(img, cv::Point(px, py), cv::Point(qx, qy), cv::Scalar(0, 180, 255), 1, cv::LINE_AA);
                }
            }
        } else if (sub == 3) {
            // Flower of Life
            for (int p = 0; p < 6; ++p) {
                double a = rot_ang + (p * std::numbers::pi / 3.0);
                int px = static_cast<int>(cx + std::cos(a) * rad_max * 0.4);
                int py = static_cast<int>(cy - std::sin(a) * rad_max * 0.4);
                cv::circle(img, cv::Point(px, py), static_cast<int>(rad_max * 0.4), cv::Scalar(0, 229, 255), 1, cv::LINE_AA);
            }
            cv::circle(img, cv::Point(static_cast<int>(cx), static_cast<int>(cy)), static_cast<int>(rad_max * 0.4), cv::Scalar(255, 255, 255), 1, cv::LINE_AA);
            cv::circle(img, cv::Point(static_cast<int>(cx), static_cast<int>(cy)), static_cast<int>(rad_max * 0.8), cv::Scalar(0, 230, 118), 1, cv::LINE_AA);
        } else if (sub == 4) {
            // Sri Yantra Triangles (Upright facing upward)
            for (int k = 0; k < 5; ++k) {
                double s = rad_max * (0.8 - k * 0.14);
                double inv = (k % 2 == 1) ? -1.0 : 1.0;
                cv::Point p1(static_cast<int>(cx), static_cast<int>(cy - s * inv));
                cv::Point p2(static_cast<int>(cx - s * 0.866), static_cast<int>(cy + s * 0.5 * inv));
                cv::Point p3(static_cast<int>(cx + s * 0.866), static_cast<int>(cy + s * 0.5 * inv));
                cv::Scalar col(255, 60 + k * 40, 120 + k * 30);
                std::vector<cv::Point> pts = {p1, p2, p3};
                const cv::Point* curvePts[1] = { pts.data() };
                int nPts[] = { static_cast<int>(pts.size()) };
                cv::polylines(img, curvePts, nPts, 1, true, col, 1, cv::LINE_AA);
            }
        } else if (sub == 5) {
            // Celestial Sun Wheel
            for (int r = 0; r < 16; ++r) {
                double a = rot_ang + (r * 2.0 * std::numbers::pi / 16.0);
                double tip_r = rad_max * (0.85 + 0.12 * std::sin(a * 4.0));
                int px = static_cast<int>(cx + std::cos(a) * tip_r);
                int py = static_cast<int>(cy - std::sin(a) * tip_r);
                cv::line(img, cv::Point(static_cast<int>(cx), static_cast<int>(cy)), cv::Point(px, py), cv::Scalar(255, 180, 0), 1, cv::LINE_AA);
            }
            cv::circle(img, cv::Point(static_cast<int>(cx), static_cast<int>(cy)), static_cast<int>(rad_max * 0.35), cv::Scalar(255, 80, 0), 2, cv::LINE_AA);
        } else if (sub == 6) {
            // Golden Ratio Nautilus Spiral
            std::vector<cv::Point> spiral_pts;
            for (int deg = 0; deg < 720; deg += 10) {
                double th = (deg * std::numbers::pi / 180.0) + rot_ang;
                double r = (deg / 720.0) * rad_max * 0.85;
                int px = static_cast<int>(cx + std::cos(th) * r);
                int py = static_cast<int>(cy - std::sin(th) * r);
                spiral_pts.push_back(cv::Point(px, py));
            }
            const cv::Point* curvePts[1] = { spiral_pts.data() };
            int nPts[] = { static_cast<int>(spiral_pts.size()) };
            cv::polylines(img, curvePts, nPts, 1, false, cv::Scalar(0, 229, 255), 2, cv::LINE_AA);
        } else if (sub == 7) {
            // Hexagonal Crystal Blossom
            for (int h = 0; h < 6; ++h) {
                double a = rot_ang + (h * std::numbers::pi / 3.0);
                double branches[] = {0.3, 0.6, 0.9};
                for (double branch : branches) {
                    int bx = static_cast<int>(cx + std::cos(a) * rad_max * branch);
                    int by = static_cast<int>(cy - std::sin(a) * rad_max * branch);
                    cv::circle(img, cv::Point(bx, by), 3, cv::Scalar(160, 240, 255), -1);
                }
                int px = static_cast<int>(cx + std::cos(a) * rad_max);
                int py = static_cast<int>(cy - std::sin(a) * rad_max);
                cv::line(img, cv::Point(static_cast<int>(cx), static_cast<int>(cy)), cv::Point(px, py), cv::Scalar(255, 255, 255), 1, cv::LINE_AA);
            }
        } else if (sub == 8) {
            // Merkaba Energy Field
            double s = rad_max * 0.75;
            std::vector<cv::Point> t1 = {
                cv::Point(static_cast<int>(cx), static_cast<int>(cy - s)),
                cv::Point(static_cast<int>(cx - s * 0.866), static_cast<int>(cy + s * 0.5)),
                cv::Point(static_cast<int>(cx + s * 0.866), static_cast<int>(cy + s * 0.5))
            };
            std::vector<cv::Point> t2 = {
                cv::Point(static_cast<int>(cx), static_cast<int>(cy + s)),
                cv::Point(static_cast<int>(cx - s * 0.866), static_cast<int>(cy - s * 0.5)),
                cv::Point(static_cast<int>(cx + s * 0.866), static_cast<int>(cy - s * 0.5))
            };
            const cv::Point* c1[1] = { t1.data() }; int n1[] = { 3 };
            const cv::Point* c2[1] = { t2.data() }; int n2[] = { 3 };
            cv::polylines(img, c1, n1, 1, true, cv::Scalar(0, 229, 255), 2, cv::LINE_AA);
            cv::polylines(img, c2, n2, 1, true, cv::Scalar(213, 0, 249), 2, cv::LINE_AA);
        } else if (sub == 9) {
            // Vortex Octagram Star
            for (int o = 0; o < 8; ++o) {
                double a1 = rot_ang + (o * std::numbers::pi / 4.0);
                double a2 = rot_ang + ((o + 3) * std::numbers::pi / 4.0);
                cv::Point p1(static_cast<int>(cx + std::cos(a1) * rad_max * 0.8), static_cast<int>(cy - std::sin(a1) * rad_max * 0.8));
                cv::Point p2(static_cast<int>(cx + std::cos(a2) * rad_max * 0.8), static_cast<int>(cy - std::sin(a2) * rad_max * 0.8));
                cv::line(img, p1, p2, cv::Scalar(0, 230, 118), 1, cv::LINE_AA);
            }
        } else if (sub == 10) {
            // Chladni Nodal Resonance Pattern
            for (int y = 0; y < height; ++y) {
                const double* p_xx = xx.ptr<double>(y);
                const double* p_yy = yy.ptr<double>(y);
                cv::Vec3b* p_img = img.ptr<cv::Vec3b>(y);
                for (int x = 0; x < width; ++x) {
                    double chladni = std::sin(p_xx[x] * 6.0) * std::sin(p_yy[x] * 6.0) -
                                     std::cos(p_xx[x] * 6.0 + norm_t * TWO_PI) * std::cos(p_yy[x] * 6.0 + norm_t * TWO_PI);
                    double val = (std::abs(chladni) < 0.25) ? 1.0 : 0.0;
                    p_img[x][0] = static_cast<uchar>(val * 240.0);
                    p_img[x][1] = static_cast<uchar>(val * 180.0);
                    p_img[x][2] = static_cast<uchar>(val * 255.0);
                }
            }
        } else {
            // Sacred Knot Weave
            for (int y = 0; y < height; ++y) {
                const double* p_dist = dist.ptr<double>(y);
                const double* p_angle = angle.ptr<double>(y);
                cv::Vec3b* p_img = img.ptr<cv::Vec3b>(y);
                for (int x = 0; x < width; ++x) {
                    double knot = std::sin(3.0 * p_angle[x] + rot_ang) * 0.3 + 0.6;
                    double r_diff = std::abs(p_dist[x] - knot);
                    double val = std::exp(-(r_diff * r_diff) / 0.02);
                    p_img[x][0] = static_cast<uchar>(val * 255.0);
                    p_img[x][1] = static_cast<uchar>(val * 215.0);
                    p_img[x][2] = 0;
                }
            }
        }
    } else if (category == 2) {
        // Category 2: Dynamic Plasma Waves (12 distinct formulas, seamless phase loop)
        const double phase = norm_t * (1 + (sub % 3)) * TWO_PI;
        const double k1 = 2.0 + (sub % 4) * 0.8;
        const double k2 = 3.0 + (sub / 3) * 0.7;

        double r_mult[] = {0.1, 0.9, 0.4, 1.0, 0.0, 0.8, 0.7, 0.2, 0.5, 0.3, 1.0, 0.8};
        double g_mult[] = {0.9, 0.2, 0.8, 0.6, 0.8, 0.9, 0.8, 0.9, 0.5, 0.1, 0.5, 0.4};
        double b_mult[] = {1.0, 0.9, 1.0, 0.1, 1.0, 0.3, 0.9, 0.4, 0.9, 0.7, 0.2, 0.9};

        cv::Mat v_mat(height, width, CV_64F);
        double min_v = 1e9, max_v = -1e9;

        for (int y = 0; y < height; ++y) {
            const double* p_xx = xx.ptr<double>(y);
            const double* p_yy = yy.ptr<double>(y);
            const double* p_dist = dist.ptr<double>(y);
            const double* p_angle = angle.ptr<double>(y);
            double* p_v = v_mat.ptr<double>(y);

            for (int x = 0; x < width; ++x) {
                double v = 0.0;
                if (sub % 4 == 0) {
                    v = std::sin(p_xx[x] * k1 + phase) + std::sin(p_yy[x] * k2 - phase) + std::cos(p_dist[x] * 6.0);
                } else if (sub % 4 == 1) {
                    v = std::sin(p_xx[x] * k1 * 1.5 + p_yy[x] * k2) + std::sin(p_angle[x] * 4.0 + phase);
                } else if (sub % 4 == 2) {
                    v = std::cos(p_dist[x] * 10.0 - phase * 1.5) + std::sin(p_xx[x] * 3.0) * std::cos(p_yy[x] * 3.0);
                } else {
                    v = std::sin((p_xx[x] + p_yy[x]) * 4.0 + phase) * std::cos((p_xx[x] - p_yy[x]) * 4.0 - phase);
                }
                p_v[x] = v;
                if (v < min_v) min_v = v;
                if (v > max_v) max_v = v;
            }
        }

        double denom = std::max(1e-5, max_v - min_v);
        for (int y = 0; y < height; ++y) {
            const double* p_v = v_mat.ptr<double>(y);
            cv::Vec3b* p_img = img.ptr<cv::Vec3b>(y);
            for (int x = 0; x < width; ++x) {
                double norm = (p_v[x] - min_v) / denom;
                p_img[x][0] = static_cast<uchar>(std::clamp(norm * 255.0 * r_mult[sub], 0.0, 255.0));
                p_img[x][1] = static_cast<uchar>(std::clamp(norm * 255.0 * g_mult[sub], 0.0, 255.0));
                p_img[x][2] = static_cast<uchar>(std::clamp(norm * 255.0 * b_mult[sub], 0.0, 255.0));
            }
        }
    } else if (category == 3) {
        // Category 3: Cyber Wave & Audio Spectrum (12 distinct formulas, bars rise UP)
        int num_bars = 14 + (sub % 7) * 3;
        int bar_w = std::max(2, width / num_bars);
        for (int b = 0; b < num_bars; ++b) {
            double freq = std::sin((b / static_cast<double>(num_bars)) * (std::numbers::pi * (1.5 + sub * 0.3)) + norm_t * TWO_PI * 2.0 + sub);
            int bh = static_cast<int>(std::abs(freq) * (height * 0.85)) + 3;
            int bx = b * bar_w;
            for (int y_seg = 0; y_seg < bh; ++y_seg) {
                int py = height - 1 - y_seg; // Rises from bottom upwards
                if (py >= 0 && py < height) {
                    double frac = y_seg / static_cast<double>(std::max(1, bh));
                    cv::Vec3b c;
                    if (sub % 3 == 0) {
                        c = cv::Vec3b(static_cast<uchar>(frac * 255.0), static_cast<uchar>((1.0 - frac) * 230.0), 200);
                    } else if (sub % 3 == 1) {
                        c = cv::Vec3b(static_cast<uchar>(255.0 * frac), static_cast<uchar>(120.0 * frac), static_cast<uchar>(255.0 * (1.0 - frac)));
                    } else {
                        c = cv::Vec3b(static_cast<uchar>(20.0 + 200.0 * (1.0 - frac)), static_cast<uchar>(255.0 * frac), static_cast<uchar>(100.0 + 155.0 * frac));
                    }
                    for (int w_i = 0; w_i < bar_w - 1; ++w_i) {
                        int cur_x = bx + w_i;
                        if (cur_x < width) {
                            img.at<cv::Vec3b>(py, cur_x) = c;
                        }
                    }
                }
            }
        }
    } else if (category == 4) {
        // Category 4: Batik & Cultural Fractals
        if (sub == 0) {
            // Mega Mendung Cloud Drift: curved clouds arching UPWARDS (180 to 360 deg)
            for (int layer = 0; layer < 5; ++layer) {
                int ly = static_cast<int>(height * 0.2 * layer + std::sin(norm_t * TWO_PI + layer) * 5.0);
                cv::Scalar col(0, 100 + layer * 30, 180 + layer * 15);
                int dx = static_cast<int>(norm_t * 24.0);
                for (int bx = -24; bx < width + 24; bx += 24) {
                    cv::ellipse(img, cv::Point(bx + dx, ly), cv::Size(18, 10), 0, 180, 360, col, -1);
                }
            }
        } else if (sub == 1) {
            // Kawung 4-lobed fruit with gentle cyclic pulse
            double pulse = std::sin(norm_t * TWO_PI) * 2.0;
            int cs = 20;
            for (int kx = 0; kx < width + cs; kx += cs) {
                for (int ky = 0; ky < height + cs; ky += cs) {
                    cv::ellipse(img, cv::Point(kx, ky), cv::Size(static_cast<int>(8 + pulse), 4), 45, 0, 360, cv::Scalar(212, 175, 55), 1);
                    cv::ellipse(img, cv::Point(kx, ky), cv::Size(static_cast<int>(8 + pulse), 4), -45, 0, 360, cv::Scalar(0, 229, 255), 1);
                }
            }
        } else if (sub == 2) {
            // Parang Rusak 45-degree diagonal waves
            for (int y = 0; y < height; ++y) {
                const double* p_xx = xx.ptr<double>(y);
                const double* p_yy = yy.ptr<double>(y);
                cv::Vec3b* p_img = img.ptr<cv::Vec3b>(y);
                for (int x = 0; x < width; ++x) {
                    double diag = (p_xx[x] + p_yy[x]) * 12.0 + norm_t * TWO_PI * 2.0;
                    double val = (std::sin(diag) > 0.3) ? 1.0 : 0.0;
                    p_img[x][0] = static_cast<uchar>(val * 180.0);
                    p_img[x][1] = static_cast<uchar>(val * 130.0);
                    p_img[x][2] = static_cast<uchar>(val * 60.0);
                }
            }
        } else {
            // Truntum / Batik Lace geometry varied by sub
            double freq = 6.0 + sub;
            int col_b = (sub * 20) % 255;
            int col_g = (150 + sub * 10) % 255;
            int col_r = (200 - sub * 15) % 255;
            for (int y = 0; y < height; ++y) {
                const double* p_xx = xx.ptr<double>(y);
                const double* p_yy = yy.ptr<double>(y);
                cv::Vec3b* p_img = img.ptr<cv::Vec3b>(y);
                for (int x = 0; x < width; ++x) {
                    double pat = std::sin(p_xx[x] * freq + norm_t * TWO_PI) * std::sin(p_yy[x] * freq - norm_t * TWO_PI);
                    double val = (pat > 0.2) ? 1.0 : 0.0;
                    p_img[x][0] = static_cast<uchar>(val * col_r);
                    p_img[x][1] = static_cast<uchar>(val * col_g);
                    p_img[x][2] = static_cast<uchar>(val * col_b);
                }
            }
        }
    } else if (category == 5) {
        // Category 5: Vortex, Tunnels & Spirals (Integer full 2pi rotation speed)
        int arms = 1 + (sub % 5);
        double twist = 4.0 + sub * 1.2;
        double speed = norm_t * (1 + (sub % 4)) * TWO_PI;
        cv::Scalar palettes[] = {
            cv::Scalar(0, 229, 255), cv::Scalar(213, 0, 249), cv::Scalar(0, 230, 118), cv::Scalar(255, 170, 0),
            cv::Scalar(255, 60, 100), cv::Scalar(120, 120, 255), cv::Scalar(255, 230, 40), cv::Scalar(0, 255, 200),
            cv::Scalar(200, 100, 255), cv::Scalar(255, 120, 180), cv::Scalar(100, 220, 255), cv::Scalar(255, 255, 255)
        };
        cv::Scalar c = palettes[sub];

        for (int y = 0; y < height; ++y) {
            const double* p_dist = dist.ptr<double>(y);
            const double* p_angle = angle.ptr<double>(y);
            cv::Vec3b* p_img = img.ptr<cv::Vec3b>(y);
            for (int x = 0; x < width; ++x) {
                double spiral_val = std::sin(p_angle[x] * arms + twist / (p_dist[x] + 0.08) - speed);
                double mask = (spiral_val > 0.05) ? 1.0 : 0.0;
                double decay = std::max(0.0, 1.1 - p_dist[x] * 0.4);
                p_img[x][0] = static_cast<uchar>(std::clamp(mask * c[0] * decay, 0.0, 255.0));
                p_img[x][1] = static_cast<uchar>(std::clamp(mask * c[1] * decay, 0.0, 255.0));
                p_img[x][2] = static_cast<uchar>(std::clamp(mask * c[2] * decay, 0.0, 255.0));
            }
        }
    } else if (category == 6) {
        // Category 6: Laser Scanner & Particle FX
        if (sub == 0) {
            // Dual Laser Fan Sweep from bottom emitter shooting UP
            double a1 = norm_t * TWO_PI;
            double a2 = std::numbers::pi - norm_t * TWO_PI;
            cv::line(img, cv::Point(static_cast<int>(cx), height - 1), cv::Point(static_cast<int>(cx + std::cos(a1) * width), 0), cv::Scalar(0, 229, 255), 2);
            cv::line(img, cv::Point(static_cast<int>(cx), height - 1), cv::Point(static_cast<int>(cx + std::cos(a2) * width), 0), cv::Scalar(213, 0, 249), 2);
        } else if (sub == 1) {
            // Tactical HUD Reticle (Full 360 degree rotation)
            double rot_hud = norm_t * TWO_PI;
            cv::circle(img, cv::Point(static_cast<int>(cx), static_cast<int>(cy)), 18, cv::Scalar(0, 230, 118), 1);
            int dx = static_cast<int>(std::cos(rot_hud) * 28.0);
            int dy = static_cast<int>(std::sin(rot_hud) * 28.0);
            cv::line(img, cv::Point(static_cast<int>(cx - dx), static_cast<int>(cy - dy)), cv::Point(static_cast<int>(cx + dx), static_cast<int>(cy + dy)), cv::Scalar(0, 230, 118), 1);
            cv::line(img, cv::Point(static_cast<int>(cx + dy), static_cast<int>(cy - dx)), cv::Point(static_cast<int>(cx - dy), static_cast<int>(cy + dx)), cv::Scalar(0, 230, 118), 1);
        } else if (sub == 2) {
            // Particle Accelerator Cyclotron (Seamless 2-turn orbits)
            int orbit_r = 22;
            for (int p = 0; p < 4; ++p) {
                double pa = norm_t * TWO_PI * 2.0 + p * (std::numbers::pi / 2.0);
                int px = static_cast<int>(cx + std::cos(pa) * orbit_r);
                int py = static_cast<int>(cy - std::sin(pa) * orbit_r);
                cv::circle(img, cv::Point(px, py), 3, cv::Scalar(255, 255, 255), -1);
            }
            cv::circle(img, cv::Point(static_cast<int>(cx), static_cast<int>(cy)), orbit_r, cv::Scalar(0, 229, 255), 1);
        } else if (sub == 3) {
            // Matrix Falling Rain (Seamless modulo height)
            for (int col_i = 0; col_i < width; col_i += 6) {
                int drop_y = static_cast<int>((col_i * 7 + norm_t * height * 2.0)) % height;
                cv::line(img, cv::Point(col_i, std::max(0, drop_y - 12)), cv::Point(col_i, drop_y), cv::Scalar(0, 240, 100), 1);
                img.at<cv::Vec3b>(drop_y, col_i) = cv::Vec3b(200, 255, 200);
            }
        } else {
            // Laser grids & particle tracks varied per sub (Vertical beams rising UP)
            int n_lines = 3 + (sub % 5);
            double span = width / static_cast<double>(n_lines);
            for (int l_i = 0; l_i < n_lines; ++l_i) {
                int lx = static_cast<int>(std::fmod(span * l_i + norm_t * span, width));
                cv::Scalar col(sub * 25 % 255, 200, 255 - sub * 20 % 255);
                cv::line(img, cv::Point(lx, 0), cv::Point(lx, height), col, 1);
            }
        }
    } else if (category == 7) {
        // Category 7: Elemental & Organic Nature (Flame, wave, jellyfish facing UP)
        if (sub == 0) {
            // Campfire Flame Dance: upward flickering flame tongues rising from bottom
            for (int fx = 0; fx < width; ++fx) {
                int flame_h = static_cast<int>(std::abs(std::sin(fx * 0.18 + norm_t * TWO_PI * 2.0)) * (height * 0.75));
                for (int fy = 0; fy < flame_h; ++fy) {
                    int py = height - 1 - fy;
                    cv::Vec3b c(255, static_cast<uchar>(180.0 * (1.0 - fy / static_cast<double>(std::max(1, flame_h)))), 0);
                    img.at<cv::Vec3b>(py, fx) = c;
                }
            }
        } else if (sub == 1) {
            // Volcanic Lava Veins: glowing cracks
            for (int y = 0; y < height; ++y) {
                const double* p_xx = xx.ptr<double>(y);
                const double* p_yy = yy.ptr<double>(y);
                cv::Vec3b* p_img = img.ptr<cv::Vec3b>(y);
                for (int x = 0; x < width; ++x) {
                    double lava = std::abs(std::sin(p_xx[x] * 8.0 + std::cos(p_yy[x] * 8.0 + norm_t * TWO_PI)));
                    double val = (lava < 0.25) ? 1.0 : 0.0;
                    p_img[x][0] = static_cast<uchar>(val * 255.0);
                    p_img[x][1] = static_cast<uchar>(val * 60.0);
                    p_img[x][2] = 0;
                }
            }
        } else if (sub == 2) {
            // Lightning Branch Arc: jagged electrical discharge
            std::vector<cv::Point> pts;
            pts.push_back(cv::Point(0, static_cast<int>(cy)));
            for (int x_p = 10; x_p < width; x_p += 10) {
                pts.push_back(cv::Point(x_p, static_cast<int>(cy - std::sin(x_p * 0.3 + norm_t * TWO_PI * 2.0) * 16.0)));
            }
            const cv::Point* cPts[1] = { pts.data() }; int nPts[] = { static_cast<int>(pts.size()) };
            cv::polylines(img, cPts, nPts, 1, false, cv::Scalar(180, 220, 255), 2);
            cv::polylines(img, cPts, nPts, 1, false, cv::Scalar(255, 255, 255), 1);
        } else if (sub == 3) {
            // Ocean Wave Crest: rolling curl of blue sea with crest on TOP
            for (int x_p = 0; x_p < width; ++x_p) {
                int wy = static_cast<int>(cy + std::sin(x_p * 0.08 - norm_t * TWO_PI * 2.0) * 12.0 + std::cos(x_p * 0.16) * 4.0);
                for (int y_p = std::max(0, wy); y_p < height; ++y_p) {
                    img.at<cv::Vec3b>(y_p, x_p) = cv::Vec3b(0, static_cast<uchar>(140 + (y_p * 3 / 2) % 115), 240);
                }
            }
        } else if (sub == 4) {
            // Tornado Funnel Twist (Wide at sky/top, narrow at ground/bottom)
            for (int y_p = 0; y_p < height; ++y_p) {
                int fw = static_cast<int>(((height - 1 - y_p) / static_cast<double>(height)) * 25.0) + 3;
                int fx = static_cast<int>(cx + std::sin(y_p * 0.12 + norm_t * TWO_PI * 2.0) * 18.0);
                cv::line(img, cv::Point(fx - fw, y_p), cv::Point(fx + fw, y_p), cv::Scalar(160, 180, 205), 1);
            }
        } else if (sub == 5) {
            // Glacier Ice Shimmer: crystalline fissures
            for (int y = 0; y < height; ++y) {
                const double* p_xx = xx.ptr<double>(y);
                const double* p_yy = yy.ptr<double>(y);
                cv::Vec3b* p_img = img.ptr<cv::Vec3b>(y);
                for (int x = 0; x < width; ++x) {
                    double ice = std::sin(p_xx[x] * 14.0 + p_yy[x] * 8.0 + norm_t * TWO_PI) * std::cos(p_yy[x] * 14.0 - p_xx[x] * 8.0 - norm_t * TWO_PI);
                    double val = (ice > 0.4) ? 1.0 : 0.0;
                    p_img[x][0] = static_cast<uchar>(val * 120.0);
                    p_img[x][1] = static_cast<uchar>(val * 220.0);
                    p_img[x][2] = static_cast<uchar>(val * 255.0);
                }
            }
        } else if (sub == 6) {
            // Blizzard Snowflake Drift (Seamless modulo)
            for (int s_i = 0; s_i < 35; ++s_i) {
                int sx = static_cast<int>(std::fmod(s_i * 19 + norm_t * width, width));
                int sy = static_cast<int>(std::fmod(s_i * 23 + std::sin(norm_t * TWO_PI + s_i) * 12.0, height));
                if (sx < 0) sx += width;
                if (sy < 0) sy += height;
                cv::circle(img, cv::Point(sx, sy), 1 + (s_i % 2), cv::Scalar(240, 250, 255), -1);
            }
        } else if (sub == 7) {
            // Desert Dune Ripples
            for (int y = 0; y < height; ++y) {
                const double* p_xx = xx.ptr<double>(y);
                const double* p_yy = yy.ptr<double>(y);
                cv::Vec3b* p_img = img.ptr<cv::Vec3b>(y);
                for (int x = 0; x < width; ++x) {
                    double dune = std::sin(p_yy[x] * 12.0 + std::sin(p_xx[x] * 4.0 + norm_t * TWO_PI)) * 0.5 + 0.5;
                    p_img[x][0] = static_cast<uchar>(dune * 240.0);
                    p_img[x][1] = static_cast<uchar>(dune * 160.0);
                    p_img[x][2] = static_cast<uchar>(dune * 60.0);
                }
            }
        } else if (sub == 8) {
            // Biolum Jellyfish Dome (Bell arches UP, tentacles hang DOWN towards bottom)
            int jx = static_cast<int>(cx + std::sin(norm_t * TWO_PI) * 20.0);
            int jy = static_cast<int>(cy * 0.65);
            cv::ellipse(img, cv::Point(jx, jy), cv::Size(22, 14), 0, 180, 360, cv::Scalar(0, 229, 255), 2, cv::LINE_AA);
            cv::ellipse(img, cv::Point(jx, jy), cv::Size(15, 9), 0, 180, 360, cv::Scalar(213, 0, 249), 1, cv::LINE_AA);
            for (int ten = -14; ten <= 16; ten += 5) {
                int wave = static_cast<int>(std::sin(norm_t * TWO_PI * 2.0 + ten * 0.4) * 6.0);
                cv::line(img, cv::Point(jx + ten, jy), cv::Point(jx + ten + wave, height - 3), cv::Scalar(213, 0, 249), 1);
            }
        } else if (sub == 9) {
            // Dragon Scale Armor: overlapping scales
            double pulse = std::sin(norm_t * TWO_PI);
            int scale_s = 14;
            for (int sy = 0; sy < height + scale_s; sy += scale_s) {
                for (int sx = 0; sx < width + scale_s; sx += scale_s) {
                    int offset_x = (sy / scale_s) * (scale_s / 2);
                    cv::ellipse(img, cv::Point(sx + offset_x, sy), cv::Size(7, 10), 0, 0, 180, cv::Scalar(0, std::clamp(180.0 + pulse * 40.0, 0.0, 255.0), 100), 1);
                }
            }
        } else if (sub == 10) {
            // Dragonfly Wing Iridescence
            for (int y = 0; y < height; ++y) {
                const double* p_xx = xx.ptr<double>(y);
                const double* p_yy = yy.ptr<double>(y);
                cv::Vec3b* p_img = img.ptr<cv::Vec3b>(y);
                for (int x = 0; x < width; ++x) {
                    bool mesh = (std::sin(p_xx[x] * 25.0 + norm_t * TWO_PI) > 0.8) || (std::sin(p_yy[x] * 25.0 - norm_t * TWO_PI) > 0.8);
                    double val = mesh ? 1.0 : 0.0;
                    p_img[x][0] = static_cast<uchar>(val * 140.0);
                    p_img[x][1] = static_cast<uchar>(val * 240.0);
                    p_img[x][2] = static_cast<uchar>(val * 200.0);
                }
            }
        } else {
            // Firefly Night Swarm
            for (int ff = 0; ff < 25; ++ff) {
                int fx = static_cast<int>(std::fmod(ff * 29 + std::sin(norm_t * TWO_PI + ff) * 15.0, width));
                int fy = static_cast<int>(std::fmod(ff * 17 + std::cos(norm_t * TWO_PI + ff) * 10.0, height));
                if (fx < 0) fx += width;
                if (fy < 0) fy += height;
                int bright = static_cast<int>((std::sin(norm_t * TWO_PI * 2.0 + ff * 2.0) * 0.5 + 0.5) * 255.0);
                cv::circle(img, cv::Point(fx, fy), 2, cv::Scalar(bright, bright, 40), -1);
            }
        }
    } else if (category == 8) {
        // Category 8: Aesthetic Spectra & Gemstones (12 distinct formulas)
        double flow = norm_t;
        if (sub == 0) {
            // Smooth Full Spectrum Flow (HSV to RGB)
            for (int x = 0; x < width; ++x) {
                int hue = static_cast<int>(std::fmod((x / static_cast<double>(width)) * 180.0 + flow * 180.0, 180.0));
                cv::Mat hsvPix(1, 1, CV_8UC3, cv::Scalar(hue, 220, 240));
                cv::Mat rgbPix;
                cv::cvtColor(hsvPix, rgbPix, cv::COLOR_HSV2RGB);
                img.col(x).setTo(rgbPix.at<cv::Vec3b>(0, 0));
            }
        } else if (sub == 1) {
            // Double Prismatic Ribbon
            for (int x = 0; x < width; ++x) {
                double x_val = (width > 1) ? (-1.0 + (2.0 * x) / (width - 1)) : 0.0;
                double ribbon1 = std::sin(x_val * 6.0 + flow * TWO_PI) * 0.4;
                double ribbon2 = std::cos(x_val * 6.0 - flow * TWO_PI) * 0.4;
                int y1 = static_cast<int>(cy - ribbon1 * height);
                int y2 = static_cast<int>(cy - ribbon2 * height);
                if (y1 >= 0 && y1 < height) cv::circle(img, cv::Point(x, y1), 3, cv::Scalar(0, 229, 255), -1);
                if (y2 >= 0 && y2 < height) cv::circle(img, cv::Point(x, y2), 3, cv::Scalar(255, 60, 220), -1);
            }
        } else if (sub == 2) {
            // Synthwave Neon Sunset
            for (int y_p = 0; y_p < height; ++y_p) {
                double frac = y_p / static_cast<double>(height);
                img.row(y_p).setTo(cv::Scalar(static_cast<uchar>(255.0 * (1.0 - frac)), static_cast<uchar>(80.0 * frac), static_cast<uchar>(220.0 * frac)));
            }
        } else if (sub == 3) {
            // Midnight Cyberpunk Grid
            for (int y = 0; y < height; ++y) {
                const double* p_xx = xx.ptr<double>(y);
                const double* p_yy = yy.ptr<double>(y);
                cv::Vec3b* p_img = img.ptr<cv::Vec3b>(y);
                for (int x = 0; x < width; ++x) {
                    bool grid = (std::abs(std::sin(p_xx[x] * 16.0 + norm_t * TWO_PI)) < 0.1) ||
                                (std::abs(std::sin(p_yy[x] * 16.0 - norm_t * TWO_PI)) < 0.1);
                    double val = grid ? 1.0 : 0.0;
                    p_img[x][0] = static_cast<uchar>(val * 20.0);
                    p_img[x][1] = static_cast<uchar>(val * 180.0);
                    p_img[x][2] = static_cast<uchar>(val * 255.0);
                }
            }
        } else {
            // Gemstone crystals (Diamond, Emerald, Amethyst, Sapphire, etc.)
            cv::Scalar gem_colors[] = {
                cv::Scalar(240, 240, 255), cv::Scalar(0, 220, 110), cv::Scalar(180, 80, 240), cv::Scalar(20, 120, 255),
                cv::Scalar(0, 220, 255), cv::Scalar(255, 40, 60), cv::Scalar(255, 180, 20), cv::Scalar(140, 40, 200)
            };
            cv::Scalar gc = gem_colors[std::clamp(sub - 4, 0, 7)];
            for (int y = 0; y < height; ++y) {
                const double* p_xx = xx.ptr<double>(y);
                const double* p_yy = yy.ptr<double>(y);
                cv::Vec3b* p_img = img.ptr<cv::Vec3b>(y);
                for (int x = 0; x < width; ++x) {
                    double facet = std::sin(p_xx[x] * 12.0 + p_yy[x] * 8.0 + norm_t * TWO_PI) *
                                   std::sin(p_yy[x] * 12.0 - p_xx[x] * 8.0 - norm_t * TWO_PI);
                    double val = std::pow(facet * 0.5 + 0.5, 1.5);
                    p_img[x][0] = static_cast<uchar>(std::clamp(val * gc[0], 0.0, 255.0));
                    p_img[x][1] = static_cast<uchar>(std::clamp(val * gc[1], 0.0, 255.0));
                    p_img[x][2] = static_cast<uchar>(std::clamp(val * gc[2], 0.0, 255.0));
                }
            }
        }
    } else {
        // Category 9 / Special FX: Cosmic Explode & Butterfly
        if (index == 108) {
            // Cosmic Explode Blast (Supernova particle explosion outward)
            double exp_radius = norm_t * 1.5;
            double fade = std::max(0.0, 1.0 - norm_t);
            double ring_w = 0.16;

            for (int y = 0; y < height; ++y) {
                const double* p_dist = dist.ptr<double>(y);
                const double* p_angle = angle.ptr<double>(y);
                cv::Vec3b* p_img = img.ptr<cv::Vec3b>(y);
                for (int x = 0; x < width; ++x) {
                    double d = p_dist[x];
                    double ang = p_angle[x];
                    double ring_mask = std::exp(-((d - exp_radius) * (d - exp_radius)) / (2.0 * ring_w * ring_w)) * fade;
                    double sparks = std::pow(std::abs(std::sin(ang * 16.0 + norm_t * TWO_PI * 2.0)), 4.0) * std::exp(-d * 1.5) * fade;
                    double core = std::exp(-(d * d) / (0.15 + norm_t * 0.4)) * (1.0 - norm_t);
                    double intensity = std::clamp(ring_mask * 1.4 + sparks * 0.9 + core * 1.6, 0.0, 1.0);
                    p_img[x][0] = static_cast<uchar>(std::clamp(intensity * 255.0, 0.0, 255.0));
                    p_img[x][1] = static_cast<uchar>(std::clamp(intensity * (180.0 * fade), 0.0, 255.0));
                    p_img[x][2] = static_cast<uchar>(std::clamp(intensity * (50.0 * fade), 0.0, 255.0));
                }
            }
        } else {
            // Neon Butterfly Wings (Bioluminescent fluttering butterfly curve facing UP)
            double flutter = 1.0 + 0.25 * std::sin(norm_t * TWO_PI * 3.0);
            for (int y = 0; y < height; ++y) {
                const double* p_dist = dist.ptr<double>(y);
                const double* p_angle = angle.ptr<double>(y);
                cv::Vec3b* p_img = img.ptr<cv::Vec3b>(y);
                for (int x = 0; x < width; ++x) {
                    double d = p_dist[x];
                    double ang = p_angle[x];
                    double bf_r = (std::exp(std::cos(ang)) - 2.0 * std::cos(4.0 * ang) + std::pow(std::sin(ang / 12.0), 5.0)) * 0.35 * flutter;
                    double wing_dist = std::abs(d - bf_r);
                    double wing_glow = std::exp(-(wing_dist * wing_dist) / 0.04);
                    double veins = std::sin(d * 24.0 - ang * 6.0 + norm_t * TWO_PI * 2.0) * 0.5 + 0.5;
                    double v_comb = std::clamp(wing_glow * (0.6 + 0.4 * veins), 0.0, 1.0);
                    p_img[x][0] = static_cast<uchar>(std::clamp(v_comb * (220.0 * (std::sin(ang * 2.0) * 0.5 + 0.5)), 0.0, 255.0));
                    p_img[x][1] = static_cast<uchar>(std::clamp(v_comb * 240.0, 0.0, 255.0));
                    p_img[x][2] = static_cast<uchar>(std::clamp(v_comb * 255.0, 0.0, 255.0));
                }
            }
        }
    }

    return img;
}

QImage DefaultAssetsGenerator::generateThumbnail(int index, int width, int height) {
    cv::Mat mat = generatePatternFrame(index, width, height, 0.25);
    if (mat.empty()) return QImage();
    return QImage(mat.data, mat.cols, mat.rows, static_cast<int>(mat.step), QImage::Format_RGB888).copy();
}

QImage DefaultAssetsGenerator::generateThumbnail(const QString& name, int width, int height) {
    int idx = findPatternIndex(name.toStdString());
    if (idx < 0) {
        // Try loose match
        QString clean = name.toLower().remove('-').remove('_').remove(' ').remove(".gif").remove(".bin").remove(".png");
        if (!clean.isEmpty()) {
            for (size_t i = 0; i < s_patternNames.size(); ++i) {
                QString cand = QString::fromStdString(s_patternNames[i]).toLower().remove('-').remove('_').remove(' ');
                if (cand == clean || (clean.length() >= 4 && (cand.contains(clean) || clean.contains(cand)))) {
                    idx = static_cast<int>(i);
                    break;
                }
            }
        }
    }
    if (idx < 0) return QImage();
    return generateThumbnail(idx, width, height);
}

std::vector<uint8_t> DefaultAssetsGenerator::createAnimationBinary(const QString& name, int index, int numFrames, int width, int height, int fps) {
    if (index < 0 || index >= getPatternCount()) index = 0;
    size_t frameBytes = static_cast<size_t>(width * height * 3);
    size_t totalPayloadSize = 16 + static_cast<size_t>(numFrames) * frameBytes;

    std::vector<uint8_t> buffer;
    buffer.resize(totalPayloadSize);

    // 16-byte packed header: <4sHHHHHH
    std::memcpy(buffer.data(), "TRZK", 4);
    uint16_t w = static_cast<uint16_t>(width);
    uint16_t h = static_cast<uint16_t>(height);
    uint16_t f = static_cast<uint16_t>(fps);
    uint16_t n = static_cast<uint16_t>(numFrames);
    uint16_t flags = 0;
    uint16_t reserved = 0;

    std::memcpy(buffer.data() + 4, &w, 2);
    std::memcpy(buffer.data() + 6, &h, 2);
    std::memcpy(buffer.data() + 8, &f, 2);
    std::memcpy(buffer.data() + 10, &n, 2);
    std::memcpy(buffer.data() + 12, &flags, 2);
    std::memcpy(buffer.data() + 14, &reserved, 2);

    uint8_t* ptr = buffer.data() + 16;
    for (int frameIdx = 0; frameIdx < numFrames; ++frameIdx) {
        double t = static_cast<double>(frameIdx) / fps;
        cv::Mat frame = generatePatternFrame(index, width, height, t);
        if (!frame.empty() && frame.isContinuous()) {
            std::memcpy(ptr, frame.data, frameBytes);
        } else if (!frame.empty()) {
            for (int r = 0; r < height; ++r) {
                std::memcpy(ptr + r * width * 3, frame.ptr(r), width * 3);
            }
        }
        ptr += frameBytes;
    }

    return buffer;
}

bool DefaultAssetsGenerator::createAnimationGif(const QString& name, int index, int numFrames, int width, int height, int fps) {
    if (index < 0 || index >= getPatternCount()) index = 0;

    QDir dir("assets/library/animations");
    if (!dir.exists()) {
        dir.mkpath(".");
    }

    QString baseName = name;
    if (baseName.isEmpty()) {
        baseName = QString::fromStdString(getPatternName(index)).replace(" ", "_").toLower();
    }

    // Save companion thumbnail
    QImage thumb = generateThumbnail(index, width, height);
    if (!thumb.isNull()) {
        thumb.save(dir.filePath(baseName + ".png"));
    }

    // Save TRZK binary
    std::vector<uint8_t> bin = createAnimationBinary(baseName, index, numFrames, width, height, fps);
    QFile file(dir.filePath(baseName + ".trzk"));
    if (file.open(QIODevice::WriteOnly)) {
        file.write(reinterpret_cast<const char*>(bin.data()), bin.size());
        file.close();
        return true;
    }
    return false;
}

void DefaultAssetsGenerator::ensureDefaultAssets(bool forceRegenerate) {
    QDir dir("assets/library/animations");
    if (!dir.exists()) {
        dir.mkpath(".");
    }

    int count = getPatternCount();
    for (int i = 0; i < count; ++i) {
        QString name = QString::fromStdString(getPatternName(i)).replace(" ", "_").toLower();
        QString binPath = dir.filePath(name + ".trzk");
        QString thumbPath = dir.filePath(name + ".png");

        if (forceRegenerate || !QFile::exists(binPath) || !QFile::exists(thumbPath)) {
            createAnimationGif(name, i, 35, 120, 58, 25);
        }
    }
}

} // namespace Trisuka::Core
