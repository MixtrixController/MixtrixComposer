"""
Default Assets Generator for MixTrix Composer:
Generates 108+ completely UNIQUE pattern images and 108+ .bin animations with thumbnails.
Zero duplicates - every pattern uses distinct mathematical formulas, seed parameters,
color palettes, and geometric structures.

Categories:
1. Expanding Rings & Concentric Ripples (Lingkaran kecil ke besar)
2. Sacred Geometry & Rotating Mandalas (Mandala simetris & kelopak berputar)
3. Deep Multi-frequency Plasma Waves (Plasma dinamis lembut)
4. Cyber Wave & Audio Spectrum VU (Waveform & spectrum visualizer)
5. Batik Geometric & Cultural Fractals (Mega Mendung, Kawung, Parang Modern)
6. Hypnotic Vortex, Tunnels & Spirals
7. Laser Scanner, Strobe & Particle Energy FX
8. Smooth Spectrum All-Colour (Hanya 2 variasi halus)
"""

import os
import math
import struct
import shutil
import numpy as np
import cv2
from typing import Tuple, List

# 108 Distinct, Creative Titles for Images & Animations
PATTERN_NAMES = [
    # 1. Expanding Rings & Concentric Ripples (Lingkaran dari kecil ke besar)
    "Concentric Echo Rings", "Pulsing Ripple Wave", "Supernova Shockwave", "Hypersonic Sound Ring",
    "Orbital Resonance Core", "Quantum Wavefront", "Target Radar Beacon", "Expanding Corona Ring",
    "Hydro Drop Ripple", "Gravity Well Pulse", "Tachyon Burst Ring", "Aura Sphere Expansion",

    # 2. Sacred Geometry & Mandalas (Mandala & Geometri Suci)
    "Sacred Lotus Mandala", "Twelve Petal Star Mandala", "Metatron Matrix Cube", "Flower of Life Geometry",
    "Sri Yantra Triangles", "Celestial Sun Wheel", "Golden Ratio Nautilus", "Hexagonal Crystal Blossom",
    "Merkaba Energy Field", "Vortex Octagram Star", "Harmonic Chladni Pattern", "Sacred Knot Mandala",

    # 3. Dynamic Plasma Waves (Multi-frequency Plasma)
    "Cyan Plasma Currents", "Cyber Magenta Field", "Deep Space Nebula Wave", "Solar Prominence Plasma",
    "Bioluminescent Tide", "Electric Storm Plasma", "Liquid Mercury Flow", "Aurora Borealis Wave",
    "Quantum Foam Fluctuation", "Dark Energy Drift", "Superheated Ion Stream", "Plasma Filament Flare",

    # 4. Cyber Wave & Audio Spectrum (Audio VU & Frekuensi)
    "Equalizer Bar Peaks", "Bouncing VU Frequency", "Oscilloscope Waveform", "Sonic Laser Interference",
    "Digital Sound Horizon", "Acoustic Beat Nodes", "Cybernetic Subwoofer", "Harmonic Audio Ribbon",
    "Stereo Spectrum Waves", "Bass Pulse Shockwave", "Synthwave Rhythm Bars", "Ultrasonic Echo Field",

    # 5. Batik Geometric & Modern Cultural Fractals
    "Mega Mendung Cloud Drift", "Kawung Golden Symmetry", "Parang Rusak Geometric", "Truntum Starfield",
    "Batik Fractal Lace", "Sekar Jagad Harmony", "Tambal Batik Mosaic", "Nitik Dot Matrix Batik",
    "Nusantara Cyber Loom", "Wayang Silhouette Wave", "Keris Flame Damascene", "Songket Gold Weave",

    # 6. Hypnotic Vortex, Tunnels & Spirals
    "Infinite Cyber Tunnel", "Time Warp Vortex", "Event Horizon Swirl", "Double Helix Twist",
    "Optical Moire Spiral", "Hypercube 4D Tesseract", "Chroma Spiral Tunnel", "Fibonacci Spiral Galaxy",
    "Kaleidoscope Tunnel", "Wormhole Singularity", "Centrifugal Light Swirl", "Vortex Pinwheel",

    # 7. Laser Scanner & Particle FX
    "Dual Laser Fan Sweep", "Crosshair Targeting HUD", "Particle Accelerator Ring", "Strobe Chaser Cannon",
    "Matrix Digital Phosphor", "Subatomic Electron Orbits", "Tachyon Laser Beams", "Photon Torpedo Arc",
    "Superconductor Magnetic Flux", "Neon Shuriken Blades", "Arc Reactor Core", "Laser Grid Matrix",

    # 8. Organic & Elemental Nature
    "Campfire Flame Dance", "Volcanic Lava Veins", "Lightning Branch Arc", "Ocean Wave Crest",
    "Tornado Funnel Twist", "Glacier Ice Shimmer", "Blizzard Snowflake Drift", "Desert Dune Ripples",
    "Biolum Jellyfish Glow", "Dragon Scale Armor", "Dragonfly Wings Iridescence", "Firefly Night Swarm",

    # 9. Clean Aesthetic & Smooth Spectrum (Hanya variasi halus, no spam RGB)
    "Smooth Spectrum Flow", "All Colour Prismatic Ribbon", "Neon Horizon Sunset", "Midnight Cyberpunk Grid",
    "Monochrome Diamond Pulse", "Emerald Crystal Lattice", "Amethyst Quartz Shimmer", "Sapphire Flow Wave",
    "Cobalt Cyan Ribbon", "Ruby Ember Glow", "Amber Solar Radiance", "Obsidian Glass Fracture",

    # 10. Special Particle & Bioluminescent FX (Requirement: Explode & Butterfly)
    "Cosmic Explode Blast", "Neon Butterfly Wings"
]

def generate_pattern_frame(index: int, width: int = 120, height: int = 58, t: float = 0.25) -> np.ndarray:
    """
    Renders a mathematically unique, aesthetic LED visual frame based on index.
    Zero duplicates - every single pattern formula is 100% distinct across all 108 patterns.
    Right-side up (facing UP), seamlessly looped across frame 0 to frame N.
    """
    img = np.zeros((height, width, 3), dtype=np.uint8)
    cx, cy = width / 2.0, height / 2.0
    category = index // 12
    sub = index % 12
    t = float(t) % 1.0
    TWO_PI = 2.0 * math.pi

    # Coordinate grid: Y=+1.0 is TOP (row 0), Y=-1.0 is BOTTOM (row height-1)
    # Angle: +pi/2 (+90 deg) is UP (towards row 0 / top of screen)
    x_coords = np.linspace(-1.0, 1.0, width)
    y_coords = np.linspace(1.0, -1.0, height)
    xx, yy = np.meshgrid(x_coords, y_coords)
    dist = np.sqrt(xx**2 + yy**2) + 1e-5
    angle = np.arctan2(yy, xx)

    if category == 0:
        # Category 0: Expanding Rings & Concentric Ripples (12 distinct formulas)
        if sub == 0:
            # Concentric Echo Rings: smooth sine rings expanding
            val = np.sin((dist * 18.0 - t * TWO_PI * 2)) * 0.5 + 0.5
            img[..., 0] = np.clip(val * 40, 0, 255).astype(np.uint8)
            img[..., 1] = np.clip(val * 229, 0, 255).astype(np.uint8)
            img[..., 2] = np.clip(val * 255, 0, 255).astype(np.uint8)
        elif sub == 1:
            # Dual Offset Ripples: two interfering centers
            d1 = np.sqrt((xx - 0.35)**2 + yy**2)
            d2 = np.sqrt((xx + 0.35)**2 + yy**2)
            val = (np.sin(d1 * 20.0 - t * TWO_PI * 2) + np.sin(d2 * 20.0 - t * TWO_PI * 2)) * 0.25 + 0.5
            img[..., 0] = np.clip(val * 213, 0, 255).astype(np.uint8)
            img[..., 1] = np.clip(val * 80, 0, 255).astype(np.uint8)
            img[..., 2] = np.clip(val * 249, 0, 255).astype(np.uint8)
        elif sub == 2:
            # Supernova Shockwave: expanding high-energy ring with smooth cyclic fade
            t_ring = (t % 1.0)
            ring_r = t_ring * 1.35
            fade = max(0.0, 1.0 - t_ring)
            r_diff = np.abs(dist - ring_r)
            spike = np.cos(angle * 16.0) * 0.05
            ring = np.exp(-((r_diff + spike) ** 2) / 0.015) * fade
            img[..., 0] = np.clip(ring * 255, 0, 255).astype(np.uint8)
            img[..., 1] = np.clip(ring * 180, 0, 255).astype(np.uint8)
            img[..., 2] = np.clip(ring * 40, 0, 255).astype(np.uint8)
        elif sub == 3:
            # Hypersonic Sound Ring: elliptical Mach wave compression
            ellip_dist = np.sqrt((xx * 0.6)**2 + (yy * 1.4)**2)
            val = np.sin(ellip_dist * 22.0 - t * TWO_PI * 2) * 0.5 + 0.5
            img[..., 0] = np.clip(val * 0, 0, 255).astype(np.uint8)
            img[..., 1] = np.clip(val * 230, 0, 255).astype(np.uint8)
            img[..., 2] = np.clip(val * 118, 0, 255).astype(np.uint8)
        elif sub == 4:
            # Concentric Square Diamond Rings
            diamond = np.maximum(np.abs(xx), np.abs(yy))
            val = np.sin(diamond * 18.0 - t * TWO_PI * 2) * 0.5 + 0.5
            img[..., 0] = np.clip(val * 255, 0, 255).astype(np.uint8)
            img[..., 1] = np.clip(val * 128, 0, 255).astype(np.uint8)
            img[..., 2] = np.clip(val * 255, 0, 255).astype(np.uint8)
        elif sub == 5:
            # Hexagonal Expanding Wavefront
            hex_d = np.maximum(np.abs(xx) * 0.866 + np.abs(yy) * 0.5, np.abs(yy))
            val = np.sin(hex_d * 20.0 - t * TWO_PI * 2) * 0.5 + 0.5
            img[..., 0] = np.clip(val * 0, 0, 255).astype(np.uint8)
            img[..., 1] = np.clip(val * 255, 0, 255).astype(np.uint8)
            img[..., 2] = np.clip(val * 200, 0, 255).astype(np.uint8)
        elif sub == 6:
            # Radar Beacon: smooth 360-degree sweep beam + rings
            beam = (np.sin(angle - t * TWO_PI) > 0.94).astype(float) * 0.8
            rings = np.sin(dist * 16.0) * 0.3 + 0.3
            val = np.clip(beam + rings, 0, 1.0)
            img[..., 0] = np.clip(val * 30, 0, 255).astype(np.uint8)
            img[..., 1] = np.clip(val * 255, 0, 255).astype(np.uint8)
            img[..., 2] = np.clip(val * 60, 0, 255).astype(np.uint8)
        elif sub == 7:
            # Coronal Plasma Flare Ring
            noise = np.sin(angle * 7.0 + t * TWO_PI) * 0.08
            r_diff = np.abs(dist - (0.55 + noise))
            val = np.exp(-(r_diff**2) / 0.02)
            img[..., 0] = np.clip(val * 255, 0, 255).astype(np.uint8)
            img[..., 1] = np.clip(val * 100, 0, 255).astype(np.uint8)
            img[..., 2] = np.clip(val * 0, 0, 255).astype(np.uint8)
        elif sub == 8:
            # Hydro Droplet Impact: multiple centered rings
            d3 = np.sqrt(xx**2 + (yy - 0.2)**2)
            val = np.sin(d3 * 26.0 - t * TWO_PI * 2) * np.exp(-d3 * 1.5)
            val = np.clip(val * 0.8 + 0.2, 0, 1.0)
            img[..., 0] = np.clip(val * 40, 0, 255).astype(np.uint8)
            img[..., 1] = np.clip(val * 180, 0, 255).astype(np.uint8)
            img[..., 2] = np.clip(val * 255, 0, 255).astype(np.uint8)
        elif sub == 9:
            # Gravitational Lensing Pulse
            val = np.sin(np.sqrt(dist) * 16.0 - t * TWO_PI * 2) * 0.5 + 0.5
            img[..., 0] = np.clip(val * 180, 0, 255).astype(np.uint8)
            img[..., 1] = np.clip(val * 0, 0, 255).astype(np.uint8)
            img[..., 2] = np.clip(val * 220, 0, 255).astype(np.uint8)
        elif sub == 10:
            # Tachyon Strobe Dash Rings
            dash = np.sin(angle * 24.0) > 0.0
            ring = np.sin(dist * 20.0 - t * TWO_PI * 3) > 0.4
            val = (dash & ring).astype(float)
            img[..., 0] = np.clip(val * 255, 0, 255).astype(np.uint8)
            img[..., 1] = np.clip(val * 255, 0, 255).astype(np.uint8)
            img[..., 2] = np.clip(val * 255, 0, 255).astype(np.uint8)
        else:
            # Aura Sphere Expansion
            pulse = math.sin(t * TWO_PI) * 0.2 + 0.6
            val = np.clip(1.0 - (dist / pulse), 0, 1.0) ** 1.8
            img[..., 0] = np.clip(val * 0, 0, 255).astype(np.uint8)
            img[..., 1] = np.clip(val * 229, 0, 255).astype(np.uint8)
            img[..., 2] = np.clip(val * 255, 0, 255).astype(np.uint8)

    elif category == 1:
        # Category 1: Sacred Geometry & Mandalas (12 distinct formulas, integer cyclic rotations)
        rot_ang = t * (1 + (sub % 3)) * TWO_PI
        rad_max = min(width, height) * 0.44
        if sub == 0:
            # 8-Petal Sacred Lotus
            for p in range(8):
                a = rot_ang + (p * math.pi / 4.0)
                px = int(cx + math.cos(a) * rad_max * 0.5)
                py = int(cy - math.sin(a) * rad_max * 0.5)
                cv2.circle(img, (px, py), int(rad_max * 0.4), (0, 229, 255), 1, cv2.LINE_AA)
            cv2.circle(img, (int(cx), int(cy)), int(rad_max * 0.2), (255, 128, 255), 1, cv2.LINE_AA)
        elif sub == 1:
            # 12-Petal Star Mandala
            for p in range(12):
                a = rot_ang + (p * math.pi / 6.0)
                px = int(cx + math.cos(a) * rad_max * 0.7)
                py = int(cy - math.sin(a) * rad_max * 0.7)
                cv2.line(img, (int(cx), int(cy)), (px, py), (213, 0, 249), 1, cv2.LINE_AA)
                cv2.circle(img, (px, py), 4, (0, 230, 118), -1)
        elif sub == 2:
            # Metatron Matrix Cube
            for p in range(6):
                a = rot_ang + (p * math.pi / 3.0)
                px = int(cx + math.cos(a) * rad_max * 0.6)
                py = int(cy - math.sin(a) * rad_max * 0.6)
                cv2.circle(img, (px, py), int(rad_max * 0.3), (255, 215, 0), 1, cv2.LINE_AA)
                for q in range(6):
                    qa = rot_ang + (q * math.pi / 3.0)
                    qx = int(cx + math.cos(qa) * rad_max * 0.6)
                    qy = int(cy - math.sin(qa) * rad_max * 0.6)
                    cv2.line(img, (px, py), (qx, qy), (0, 180, 255), 1, cv2.LINE_AA)
        elif sub == 3:
            # Flower of Life
            for p in range(6):
                a = rot_ang + (p * math.pi / 3.0)
                px = int(cx + math.cos(a) * rad_max * 0.4)
                py = int(cy - math.sin(a) * rad_max * 0.4)
                cv2.circle(img, (px, py), int(rad_max * 0.4), (0, 229, 255), 1, cv2.LINE_AA)
            cv2.circle(img, (int(cx), int(cy)), int(rad_max * 0.4), (255, 255, 255), 1, cv2.LINE_AA)
            cv2.circle(img, (int(cx), int(cy)), int(rad_max * 0.8), (0, 230, 118), 1, cv2.LINE_AA)
        elif sub == 4:
            # Sri Yantra Triangles (Upright facing upward)
            for k in range(5):
                s = rad_max * (0.8 - k * 0.14)
                inv = -1 if k % 2 == 1 else 1
                p1 = (int(cx), int(cy - s * inv))
                p2 = (int(cx - s * 0.866), int(cy + s * 0.5 * inv))
                p3 = (int(cx + s * 0.866), int(cy + s * 0.5 * inv))
                col = (255, 60 + k * 40, 120 + k * 30)
                cv2.polylines(img, [np.array([p1, p2, p3])], True, col, 1, cv2.LINE_AA)
        elif sub == 5:
            # Celestial Sun Wheel
            for r in range(16):
                a = rot_ang + (r * 2.0 * math.pi / 16.0)
                tip_r = rad_max * (0.85 + 0.12 * math.sin(a * 4.0))
                px = int(cx + math.cos(a) * tip_r)
                py = int(cy - math.sin(a) * tip_r)
                cv2.line(img, (int(cx), int(cy)), (px, py), (255, 180, 0), 1, cv2.LINE_AA)
            cv2.circle(img, (int(cx), int(cy)), int(rad_max * 0.35), (255, 80, 0), 2, cv2.LINE_AA)
        elif sub == 6:
            # Golden Ratio Nautilus Spiral
            spiral_pts = []
            for deg in range(0, 720, 10):
                th = math.radians(deg) + rot_ang
                r = (deg / 720.0) * rad_max * 0.85
                px = int(cx + math.cos(th) * r)
                py = int(cy - math.sin(th) * r)
                spiral_pts.append((px, py))
            cv2.polylines(img, [np.array(spiral_pts)], False, (0, 229, 255), 2, cv2.LINE_AA)
        elif sub == 7:
            # Hexagonal Crystal Blossom
            for h in range(6):
                a = rot_ang + (h * math.pi / 3.0)
                for branch in [0.3, 0.6, 0.9]:
                    bx = int(cx + math.cos(a) * rad_max * branch)
                    by = int(cy - math.sin(a) * rad_max * branch)
                    cv2.circle(img, (bx, by), 3, (160, 240, 255), -1)
                px = int(cx + math.cos(a) * rad_max)
                py = int(cy - math.sin(a) * rad_max)
                cv2.line(img, (int(cx), int(cy)), (px, py), (255, 255, 255), 1, cv2.LINE_AA)
        elif sub == 8:
            # Merkaba Energy Field
            s = rad_max * 0.75
            t1 = np.array([(int(cx), int(cy - s)), (int(cx - s * 0.866), int(cy + s * 0.5)), (int(cx + s * 0.866), int(cy + s * 0.5))])
            t2 = np.array([(int(cx), int(cy + s)), (int(cx - s * 0.866), int(cy - s * 0.5)), (int(cx + s * 0.866), int(cy - s * 0.5))])
            cv2.polylines(img, [t1], True, (0, 229, 255), 2, cv2.LINE_AA)
            cv2.polylines(img, [t2], True, (213, 0, 249), 2, cv2.LINE_AA)
        elif sub == 9:
            # Vortex Octagram Star
            for o in range(8):
                a1 = rot_ang + (o * math.pi / 4.0)
                a2 = rot_ang + ((o + 3) * math.pi / 4.0)
                p1 = (int(cx + math.cos(a1) * rad_max * 0.8), int(cy - math.sin(a1) * rad_max * 0.8))
                p2 = (int(cx + math.cos(a2) * rad_max * 0.8), int(cy - math.sin(a2) * rad_max * 0.8))
                cv2.line(img, p1, p2, (0, 230, 118), 1, cv2.LINE_AA)
        elif sub == 10:
            # Chladni Nodal Resonance Pattern
            chladni = np.sin(xx * 6.0) * np.sin(yy * 6.0) - np.cos(xx * 6.0 + t * TWO_PI) * np.cos(yy * 6.0 + t * TWO_PI)
            val = (np.abs(chladni) < 0.25).astype(float)
            img[..., 0] = np.clip(val * 240, 0, 255).astype(np.uint8)
            img[..., 1] = np.clip(val * 180, 0, 255).astype(np.uint8)
            img[..., 2] = np.clip(val * 255, 0, 255).astype(np.uint8)
        else:
            # Sacred Knot Weave
            knot = np.sin(3.0 * angle + rot_ang) * 0.3 + 0.6
            r_diff = np.abs(dist - knot)
            val = np.exp(-(r_diff**2) / 0.02)
            img[..., 0] = np.clip(val * 255, 0, 255).astype(np.uint8)
            img[..., 1] = np.clip(val * 215, 0, 255).astype(np.uint8)
            img[..., 2] = np.clip(val * 0, 0, 255).astype(np.uint8)

    elif category == 2:
        # Category 2: Dynamic Plasma Waves (12 distinct formulas, seamless phase loop)
        phase = t * (1 + (sub % 3)) * TWO_PI
        k1 = 2.0 + (sub % 4) * 0.8
        k2 = 3.0 + (sub // 3) * 0.7
        if sub % 4 == 0:
            v = np.sin(xx * k1 + phase) + np.sin(yy * k2 - phase) + np.cos(dist * 6.0)
        elif sub % 4 == 1:
            v = np.sin(xx * k1 * 1.5 + yy * k2) + np.sin(angle * 4.0 + phase)
        elif sub % 4 == 2:
            v = np.cos(dist * 10.0 - phase * 1.5) + np.sin(xx * 3.0) * np.cos(yy * 3.0)
        else:
            v = np.sin((xx + yy) * 4.0 + phase) * np.cos((xx - yy) * 4.0 - phase)

        norm = (v - v.min()) / max(1e-5, (v.max() - v.min()))
        r_mult = [0.1, 0.9, 0.4, 1.0, 0.0, 0.8, 0.7, 0.2, 0.5, 0.3, 1.0, 0.8][sub]
        g_mult = [0.9, 0.2, 0.8, 0.6, 0.8, 0.9, 0.8, 0.9, 0.5, 0.1, 0.5, 0.4][sub]
        b_mult = [1.0, 0.9, 1.0, 0.1, 1.0, 0.3, 0.9, 0.4, 0.9, 0.7, 0.2, 0.9][sub]
        img[..., 0] = np.clip(norm * 255 * r_mult, 0, 255).astype(np.uint8)
        img[..., 1] = np.clip(norm * 255 * g_mult, 0, 255).astype(np.uint8)
        img[..., 2] = np.clip(norm * 255 * b_mult, 0, 255).astype(np.uint8)

    elif category == 3:
        # Category 3: Cyber Wave & Audio Spectrum (12 distinct formulas, bars rise UP)
        num_bars = 14 + (sub % 7) * 3
        bar_w = max(2, width // num_bars)
        for b in range(num_bars):
            freq = math.sin((b / float(num_bars)) * (math.pi * (1.5 + sub * 0.3)) + t * TWO_PI * 2 + sub)
            bh = int(abs(freq) * (height * 0.85)) + 3
            bx = b * bar_w
            for y_seg in range(bh):
                py = height - 1 - y_seg # Rises from bottom (height-1) UPWARDS
                if 0 <= py < height and bx + bar_w - 1 < width:
                    frac = y_seg / float(max(1, bh))
                    if sub % 3 == 0:
                        c = (int(frac * 255), int((1 - frac) * 230), 200)
                    elif sub % 3 == 1:
                        c = (int(255 * frac), int(120 * frac), int(255 * (1 - frac)))
                    else:
                        c = (int(20 + 200 * (1 - frac)), int(255 * frac), int(100 + 155 * frac))
                    img[py, bx:bx + bar_w - 1] = c

    elif category == 4:
        # Category 4: Batik & Cultural Fractals (Mega Mendung arching UP, seamless tile)
        if sub == 0:
            # Mega Mendung Cloud Drift: curved clouds arching UPWARDS (180 to 360 deg)
            for layer in range(5):
                ly = int(height * 0.2 * layer + math.sin(t * TWO_PI + layer) * 5)
                col = (0, 100 + layer * 30, 180 + layer * 15)
                dx = int((t % 1.0) * 24.0)
                for bx in range(-24, width + 24, 24):
                    cv2.ellipse(img, (bx + dx, ly), (18, 10), 0, 180, 360, col, -1)
        elif sub == 1:
            # Kawung 4-lobed fruit with gentle cyclic pulse
            pulse = math.sin(t * TWO_PI) * 2
            cs = 20
            for kx in range(0, width + cs, cs):
                for ky in range(0, height + cs, cs):
                    cv2.ellipse(img, (kx, ky), (int(8 + pulse), 4), 45, 0, 360, (212, 175, 55), 1)
                    cv2.ellipse(img, (kx, ky), (int(8 + pulse), 4), -45, 0, 360, (0, 229, 255), 1)
        elif sub == 2:
            # Parang Rusak 45-degree diagonal waves
            diag = (xx + yy) * 12.0 + t * TWO_PI * 2
            val = (np.sin(diag) > 0.3).astype(float)
            img[..., 0] = (val * 180).astype(np.uint8)
            img[..., 1] = (val * 130).astype(np.uint8)
            img[..., 2] = (val * 60).astype(np.uint8)
        else:
            # Truntum / Batik Lace geometry varied by sub
            freq = 6.0 + sub
            pat = np.sin(xx * freq + t * TWO_PI) * np.sin(yy * freq - t * TWO_PI)
            val = (pat > 0.2).astype(float)
            col_b = (sub * 20) % 255
            col_g = (150 + sub * 10) % 255
            col_r = (200 - sub * 15) % 255
            img[..., 0] = (val * col_r).astype(np.uint8)
            img[..., 1] = (val * col_g).astype(np.uint8)
            img[..., 2] = (val * col_b).astype(np.uint8)

    elif category == 5:
        # Category 5: Vortex, Tunnels & Spirals (Integer full 2pi rotation speed)
        arms = 1 + (sub % 5)
        twist = 4.0 + sub * 1.2
        speed = t * (1 + (sub % 4)) * TWO_PI
        spiral_val = np.sin(angle * arms + twist / (dist + 0.08) - speed)
        mask = (spiral_val > 0.05).astype(np.float32)
        palettes = [
            (0, 229, 255), (213, 0, 249), (0, 230, 118), (255, 170, 0),
            (255, 60, 100), (120, 120, 255), (255, 230, 40), (0, 255, 200),
            (200, 100, 255), (255, 120, 180), (100, 220, 255), (255, 255, 255)
        ]
        c = palettes[sub]
        img[..., 0] = np.clip(mask * c[0] * (1.1 - dist * 0.4), 0, 255).astype(np.uint8)
        img[..., 1] = np.clip(mask * c[1] * (1.1 - dist * 0.4), 0, 255).astype(np.uint8)
        img[..., 2] = np.clip(mask * c[2] * (1.1 - dist * 0.4), 0, 255).astype(np.uint8)

    elif category == 6:
        # Category 6: Laser Scanner & Particle FX (Beams shooting UP, seamless loops)
        if sub == 0:
            # Dual Laser Fan Sweep from bottom emitter shooting UP
            a1 = t * TWO_PI
            a2 = math.pi - t * TWO_PI
            cv2.line(img, (int(cx), height - 1), (int(cx + math.cos(a1) * width), 0), (0, 229, 255), 2)
            cv2.line(img, (int(cx), height - 1), (int(cx + math.cos(a2) * width), 0), (213, 0, 249), 2)
        elif sub == 1:
            # Tactical HUD Reticle (Full 360 degree rotation)
            rot_hud = t * TWO_PI
            cv2.circle(img, (int(cx), int(cy)), 18, (0, 230, 118), 1)
            dx = math.cos(rot_hud) * 28
            dy = math.sin(rot_hud) * 28
            cv2.line(img, (int(cx - dx), int(cy - dy)), (int(cx + dx), int(cy + dy)), (0, 230, 118), 1)
            cv2.line(img, (int(cx + dy), int(cy - dx)), (int(cx - dy), int(cy + dx)), (0, 230, 118), 1)
        elif sub == 2:
            # Particle Accelerator Cyclotron (Seamless 2-turn orbits)
            orbit_r = 22
            for p in range(4):
                pa = t * TWO_PI * 2 + p * (math.pi / 2.0)
                px = int(cx + math.cos(pa) * orbit_r)
                py = int(cy - math.sin(pa) * orbit_r)
                cv2.circle(img, (px, py), 3, (255, 255, 255), -1)
            cv2.circle(img, (int(cx), int(cy)), orbit_r, (0, 229, 255), 1)
        elif sub == 3:
            # Matrix Falling Rain (Seamless modulo height)
            for col_i in range(0, width, 6):
                drop_y = int((col_i * 7 + (t % 1.0) * height * 2) % height)
                cv2.line(img, (col_i, max(0, drop_y - 12)), (col_i, drop_y), (0, 240, 100), 1)
                img[drop_y, col_i] = [200, 255, 200]
        else:
            # Laser grids & particle tracks varied per sub (Vertical beams rising UP)
            n_lines = 3 + (sub % 5)
            span = width / float(n_lines)
            for l_i in range(n_lines):
                lx = int((span * l_i + (t % 1.0) * span) % width)
                col = (sub * 25 % 255, 200, 255 - sub * 20 % 255)
                cv2.line(img, (lx, 0), (lx, height), col, 1)

    elif category == 7:
        # Category 7: Elemental & Organic Nature (Flame, wave, jellyfish facing UP)
        if sub == 0:
            # Campfire Flame Dance: upward flickering flame tongues rising from bottom
            for fx in range(width):
                flame_h = int(abs(math.sin(fx * 0.18 + t * TWO_PI * 2)) * (height * 0.75))
                for fy in range(flame_h):
                    py = height - 1 - fy
                    c = (255, int(180 * (1 - fy / max(1, flame_h))), 0)
                    img[py, fx] = c
        elif sub == 1:
            # Volcanic Lava Veins: glowing cracks
            lava = np.abs(np.sin(xx * 8.0 + np.cos(yy * 8.0 + t * TWO_PI)))
            val = (lava < 0.25).astype(float)
            img[..., 0] = (val * 255).astype(np.uint8)
            img[..., 1] = (val * 60).astype(np.uint8)
            img[..., 2] = 0
        elif sub == 2:
            # Lightning Branch Arc: jagged electrical discharge
            pts = [(0, int(cy))]
            for x_p in range(10, width, 10):
                pts.append((x_p, int(cy - math.sin(x_p * 0.3 + t * TWO_PI * 2) * 16)))
            cv2.polylines(img, [np.array(pts)], False, (180, 220, 255), 2)
            cv2.polylines(img, [np.array(pts)], False, (255, 255, 255), 1)
        elif sub == 3:
            # Ocean Wave Crest: rolling curl of blue sea with crest on TOP
            for x_p in range(width):
                wy = int(cy + math.sin(x_p * 0.08 - t * TWO_PI * 2) * 12 + math.cos(x_p * 0.16) * 4)
                for y_p in range(wy, height):
                    img[y_p, x_p] = (0, 140 + int(y_p * 1.5) % 115, 240)
        elif sub == 4:
            # Tornado Funnel Twist (Wide at sky/top, narrow at ground/bottom)
            for y_p in range(height):
                fw = int(((height - 1 - y_p) / float(height)) * 25) + 3
                fx = int(cx + math.sin(y_p * 0.12 + t * TWO_PI * 2) * 18)
                cv2.line(img, (fx - fw, y_p), (fx + fw, y_p), (160, 180, 205), 1)
        elif sub == 5:
            # Glacier Ice Shimmer: crystalline fissures
            ice = np.sin(xx * 14.0 + yy * 8.0 + t * TWO_PI) * np.cos(yy * 14.0 - xx * 8.0 - t * TWO_PI)
            val = (ice > 0.4).astype(float)
            img[..., 0] = (val * 120).astype(np.uint8)
            img[..., 1] = (val * 220).astype(np.uint8)
            img[..., 2] = (val * 255).astype(np.uint8)
        elif sub == 6:
            # Blizzard Snowflake Drift (Seamless modulo)
            for s_i in range(35):
                sx = int((s_i * 19 + (t % 1.0) * width) % width)
                sy = int((s_i * 23 + math.sin(t * TWO_PI + s_i) * 12) % height)
                cv2.circle(img, (sx, sy), 1 + (s_i % 2), (240, 250, 255), -1)
        elif sub == 7:
            # Desert Dune Ripples
            dune = np.sin(yy * 12.0 + np.sin(xx * 4.0 + t * TWO_PI)) * 0.5 + 0.5
            img[..., 0] = (dune * 240).astype(np.uint8)
            img[..., 1] = (dune * 160).astype(np.uint8)
            img[..., 2] = (dune * 60).astype(np.uint8)
        elif sub == 8:
            # Biolum Jellyfish Dome (Bell arches UP, tentacles hang DOWN towards bottom)
            jx = int(cx + math.sin(t * TWO_PI) * 20)
            jy = int(cy * 0.65) # Dome positioned near top
            # Ellipse 180 to 360 deg arches UPWARDS in OpenCV
            cv2.ellipse(img, (jx, jy), (22, 14), 0, 180, 360, (0, 229, 255), 2, cv2.LINE_AA)
            cv2.ellipse(img, (jx, jy), (15, 9), 0, 180, 360, (213, 0, 249), 1, cv2.LINE_AA)
            for ten in range(-14, 18, 5):
                wave = int(math.sin(t * TWO_PI * 2 + ten * 0.4) * 6)
                cv2.line(img, (jx + ten, jy), (jx + ten + wave, height - 3), (213, 0, 249), 1)
        elif sub == 9:
            # Dragon Scale Armor: overlapping scales
            pulse = math.sin(t * TWO_PI)
            scale_s = 14
            for sy in range(0, height + scale_s, scale_s):
                for sx in range(0, width + scale_s, scale_s):
                    offset_x = (sy // scale_s) * (scale_s // 2)
                    cv2.ellipse(img, (sx + offset_x, sy), (7, 10), 0, 0, 180, (0, int(180 + pulse * 40), 100), 1)
        elif sub == 10:
            # Dragonfly Wing Iridescence
            mesh = (np.sin(xx * 25.0 + t * TWO_PI) > 0.8) | (np.sin(yy * 25.0 - t * TWO_PI) > 0.8)
            val = mesh.astype(float)
            img[..., 0] = (val * 140).astype(np.uint8)
            img[..., 1] = (val * 240).astype(np.uint8)
            img[..., 2] = (val * 200).astype(np.uint8)
        else:
            # Firefly Night Swarm
            for ff in range(25):
                fx = int((ff * 29 + math.sin(t * TWO_PI + ff) * 15) % width)
                fy = int((ff * 17 + math.cos(t * TWO_PI + ff) * 10) % height)
                bright = int((math.sin(t * TWO_PI * 2 + ff * 2) * 0.5 + 0.5) * 255)
                cv2.circle(img, (fx, fy), 2, (bright, bright, 40), -1)

    elif category == 8:
        # Category 8: Aesthetic Spectra & Gemstones (12 distinct formulas, seamless 1-period flow)
        flow = (t % 1.0)
        if sub == 0:
            # Smooth Full Spectrum Flow
            for x in range(width):
                hue = int(((x / float(width)) * 180 + flow * 180) % 180)
                img[:, x] = cv2.cvtColor(np.uint8([[[hue, 220, 240]]]), cv2.COLOR_HSV2RGB)[0, 0]
        elif sub == 1:
            # Double Prismatic Ribbon
            ribbon1 = np.sin(xx * 6.0 + flow * TWO_PI) * 0.4
            ribbon2 = np.cos(xx * 6.0 - flow * TWO_PI) * 0.4
            for x in range(width):
                y1 = int(cy - ribbon1[0, x] * height)
                y2 = int(cy - ribbon2[0, x] * height)
                if 0 <= y1 < height: cv2.circle(img, (x, y1), 3, (0, 229, 255), -1)
                if 0 <= y2 < height: cv2.circle(img, (x, y2), 3, (255, 60, 220), -1)
        elif sub == 2:
            # Synthwave Neon Sunset
            for y_p in range(height):
                frac = y_p / float(height)
                img[y_p, :] = (int(255 * (1 - frac)), int(80 * frac), int(220 * frac))
        elif sub == 3:
            # Midnight Cyberpunk Grid
            grid = (np.abs(np.sin(xx * 16.0 + t * TWO_PI)) < 0.1) | (np.abs(np.sin(yy * 16.0 - t * TWO_PI)) < 0.1)
            val = grid.astype(float)
            img[..., 0] = (val * 20).astype(np.uint8)
            img[..., 1] = (val * 180).astype(np.uint8)
            img[..., 2] = (val * 255).astype(np.uint8)
        else:
            # Gemstone crystals (Diamond, Emerald, Amethyst, Sapphire, etc.)
            gem_colors = [
                (240, 240, 255), (0, 220, 110), (180, 80, 240), (20, 120, 255),
                (0, 220, 255), (255, 40, 60), (255, 180, 20), (140, 40, 200)
            ]
            gc = gem_colors[sub - 4]
            facet = np.sin(xx * 12.0 + yy * 8.0 + t * TWO_PI) * np.sin(yy * 12.0 - xx * 8.0 - t * TWO_PI)
            val = (facet * 0.5 + 0.5) ** 1.5
            img[..., 0] = np.clip(val * gc[0], 0, 255).astype(np.uint8)
            img[..., 1] = np.clip(val * gc[1], 0, 255).astype(np.uint8)
            img[..., 2] = np.clip(val * gc[2], 0, 255).astype(np.uint8)

    else:
        # Category 9 / Special FX: Explode & Butterfly (Facing UP, seamless loop)
        if index == 108: # Cosmic Explode Blast (Supernova particle explosion outward)
            t_exp = t % 1.0
            exp_radius = t_exp * 1.5
            fade = max(0.0, 1.0 - t_exp)
            ring_w = 0.16
            ring_mask = np.exp(-((dist - exp_radius) ** 2) / (2.0 * (ring_w ** 2))) * fade
            sparks = (np.abs(np.sin(angle * 16.0 + t_exp * TWO_PI * 2)) ** 4.0) * np.exp(-dist * 1.5) * fade
            core = np.exp(-(dist ** 2) / (0.15 + t_exp * 0.4)) * (1.0 - t_exp)
            intensity = np.clip(ring_mask * 1.4 + sparks * 0.9 + core * 1.6, 0.0, 1.0)
            img[..., 0] = np.clip(intensity * 255, 0, 255).astype(np.uint8)
            img[..., 1] = np.clip(intensity * (180.0 * fade), 0, 255).astype(np.uint8)
            img[..., 2] = np.clip(intensity * (50.0 * fade), 0, 255).astype(np.uint8)
        else: # Neon Butterfly Wings (Bioluminescent fluttering butterfly curve facing UP)
            flutter = 1.0 + 0.25 * np.sin(t * TWO_PI * 3)
            # Mathematical butterfly curve: upper wings face UP at angle=+pi/2
            bf_r = (np.exp(np.cos(angle)) - 2.0 * np.cos(4.0 * angle) + (np.sin(angle / 12.0) ** 5)) * 0.35 * flutter
            wing_dist = np.abs(dist - bf_r)
            wing_glow = np.exp(-(wing_dist ** 2) / 0.04)
            veins = np.sin(dist * 24.0 - angle * 6.0 + t * TWO_PI * 2) * 0.5 + 0.5
            v_comb = np.clip(wing_glow * (0.6 + 0.4 * veins), 0.0, 1.0)
            img[..., 0] = np.clip(v_comb * (220 * (np.sin(angle * 2.0) * 0.5 + 0.5)), 0, 255).astype(np.uint8)
            img[..., 1] = np.clip(v_comb * 240, 0, 255).astype(np.uint8)
            img[..., 2] = np.clip(v_comb * 255, 0, 255).astype(np.uint8)

    return img

def create_animation_gif(name: str, index: int, num_frames: int = 35, width: int = 120, height: int = 58, fps: int = 25):
    """Generates animated GIF and companion thumbnail for built-in animation library."""
    from PIL import Image
    frames_pil = []
    first_frame_bgr = None

    for f in range(num_frames):
        t_norm = f / float(num_frames)
        rgb_frame = generate_pattern_frame(index, width=width, height=height, t=t_norm)
        frames_pil.append(Image.fromarray(rgb_frame))
        if f == 0:
            first_frame_bgr = cv2.cvtColor(rgb_frame, cv2.COLOR_RGB2BGR)

    return frames_pil, first_frame_bgr

def create_animation_binary(name: str, index: int, num_frames: int = 35, width: int = 120, height: int = 58, fps: int = 25) -> Tuple[bytes, np.ndarray]:
    """Generates TRZK binary animation with 16-byte header and companion thumbnail."""
    magic = b"TRZK"
    flags = 0
    reserved = 0
    header = struct.pack("<4sHHHHHH", magic, width, height, num_frames, fps, flags, reserved)

    frames_bytes = bytearray()
    first_frame_bgr = None

    for f in range(num_frames):
        t_norm = f / float(num_frames)
        rgb_frame = generate_pattern_frame(index, width=width, height=height, t=t_norm)
        frames_bytes.extend(rgb_frame.tobytes())
        if f == 0:
            first_frame_bgr = cv2.cvtColor(rgb_frame, cv2.COLOR_RGB2BGR)

    full_binary = header + bytes(frames_bytes)
    return full_binary, first_frame_bgr

FEATURED_MOTION_PACKS = [
    ("MixTrix Neon Pulse", "Mixtrix-Neon-Pulse.mp4"),
    ("MixTrix Vortex Sweep", "Mixtrix-Vortex-Sweep.mp4"),
    ("Shockwave Cyan Burst", "Shockwave-Cyan-Burst.mp4"),
    ("Shockwave Gold Supernova", "Shockwave-Gold-Supernova.mp4"),
    ("Shockwave Dual Impact", "Shockwave-Dual-Impact.mp4"),
    ("Shockwave Square Matrix", "Shockwave-Square-Matrix.mp4"),
    ("Shockwave Triangle Delta", "Shockwave-Triangle-Delta.mp4"),
    ("Shockwave Hexagon Prism", "Shockwave-Hexagon-Prism.mp4"),
    ("Corner Laser X-Beam", "Corner-Laser-XBeam.mp4"),
]


def _render_featured_motion_frame(pack_key: str, t_norm: float, width: int = 480, height: int = 270) -> np.ndarray:
    """Renders crisp 480x270 RGB frames for built-in MixTrix & Shockwave animated MP4 packs."""
    t = float(t_norm) % 1.0
    TWO_PI = 2.0 * math.pi
    x = np.linspace(-1.0, 1.0, width, dtype=np.float32)
    y = np.linspace(-0.5625, 0.5625, height, dtype=np.float32)
    xx, yy = np.meshgrid(x, y)
    r = np.sqrt(xx * xx + yy * yy) + 1e-5
    ang = np.arctan2(yy, xx)

    img_f = np.zeros((height, width, 3), dtype=np.float32)

    if pack_key == "Mixtrix-Neon-Pulse.mp4":
        # Concentric cyber energy rings + sweeping horizon + pulsing MIXTRIX wordmark
        ring_wave = np.sin(r * 16.0 - t * TWO_PI * 3.0) * 0.5 + 0.5
        env = np.exp(-((r - 0.52) ** 2) / 0.14)
        img_f[..., 0] = env * (28.0 + 180.0 * (ring_wave ** 2))
        img_f[..., 1] = env * (110.0 * ring_wave)
        img_f[..., 2] = env * (185.0 + 70.0 * np.cos(t * TWO_PI * 2.0))
        horizon = np.exp(-((yy - 0.25) ** 2) / 0.0025) * (0.55 + 0.45 * np.sin(t * TWO_PI * 2.0))
        img_f[..., 0] += horizon * 40.0
        img_f[..., 1] += horizon * 225.0
        img_f[..., 2] += horizon * 255.0
        rgb = np.clip(img_f, 0, 255).astype(np.uint8)
        # Neon MIXTRIX Typography (sized so full wordmark fits cleanly inside central 1:1 Payung zone)
        txt = "MIXTRIX"
        font = cv2.FONT_HERSHEY_DUPLEX
        sc, th = 2.0, 5
        (tw, th_px), _ = cv2.getTextSize(txt, font, sc, th)
        tx = int((width - tw) * 0.5)
        ty = int((height + th_px) * 0.5) - 6
        glow = np.zeros((height, width), dtype=np.uint8)
        cv2.putText(glow, txt, (tx, ty), font, sc, 255, th + 10, cv2.LINE_AA)
        glow_blur = cv2.GaussianBlur(glow, (21, 21), 6.0).astype(np.float32) / 255.0
        pulse = 0.72 + 0.28 * math.sin(t * TWO_PI * 2.0)
        sweep_x = np.clip(1.0 - np.abs(xx - (math.sin(t * TWO_PI) * 0.85)) * 2.2, 0.0, 1.0)
        rgb = np.clip(
            rgb.astype(np.float32)
            + glow_blur[..., None] * np.stack([
                (20.0 + 215.0 * (1.0 - sweep_x)) * pulse,
                (190.0 * sweep_x + 40.0) * pulse,
                np.full_like(sweep_x, 255.0 * pulse),
            ], axis=-1),
            0, 255,
        ).astype(np.uint8)
        core = np.zeros((height, width), dtype=np.uint8)
        cv2.putText(core, txt, (tx, ty), font, sc, 255, 4, cv2.LINE_AA)
        rgb[core > 80] = (235, 252, 255)
        return rgb

    if pack_key == "Mixtrix-Vortex-Sweep.mp4":
        spiral = np.sin(ang * 5.0 - r * 14.0 + t * TWO_PI * 2.0) * 0.5 + 0.5
        beam = np.exp(-((np.sin(ang * 2.0 + t * TWO_PI)) ** 2) / 0.08) * np.exp(-r * 0.7)
        img_f[..., 0] = (spiral * 190.0 + beam * 240.0) * np.exp(-r * 0.45)
        img_f[..., 1] = (beam * 220.0 + spiral * 75.0) * np.exp(-r * 0.45)
        img_f[..., 2] = (spiral * 255.0 + beam * 255.0) * np.exp(-r * 0.35)
        rgb = np.clip(img_f, 0, 255).astype(np.uint8)
        txt = "MIXTRIX"
        font = cv2.FONT_HERSHEY_DUPLEX
        sc, th = 1.95, 5
        (tw, th_px), _ = cv2.getTextSize(txt, font, sc, th)
        tx = int((width - tw) * 0.5)
        ty = int((height + th_px) * 0.5)
        glow = np.zeros((height, width), dtype=np.uint8)
        cv2.putText(glow, txt, (tx, ty), font, sc, 255, th + 8, cv2.LINE_AA)
        glow_b = cv2.GaussianBlur(glow, (19, 19), 5.0).astype(np.float32) / 255.0
        rgb = np.clip(
            rgb.astype(np.float32) + glow_b[..., None] * np.array([224.0, 90.0, 255.0], dtype=np.float32),
            0, 255,
        ).astype(np.uint8)
        core = np.zeros((height, width), dtype=np.uint8)
        cv2.putText(core, txt, (tx, ty), font, sc, 255, 3, cv2.LINE_AA)
        rgb[core > 80] = (240, 255, 255)
        return rgb

    if pack_key == "Shockwave-Cyan-Burst.mp4":
        # Triple staggered expanding shockwave rings + central plasma ignition
        total_intensity = np.zeros_like(r)
        magenta_trail = np.zeros_like(r)
        for ph_off in (0.0, 0.333, 0.666):
            p_t = (t + ph_off) % 1.0
            rad = p_t * 1.18
            fade = max(0.0, 1.0 - p_t * 0.85)
            ring = np.exp(-((r - rad) ** 2) / (0.0045 + p_t * 0.005)) * fade
            ripple = np.exp(-((r - max(0.0, rad - 0.08)) ** 2) / 0.014) * fade * 0.65
            total_intensity += ring * (1.1 + 0.25 * np.cos(ang * 12.0 + t * TWO_PI))
            magenta_trail += ripple
        core_flash = np.exp(-(r * r) / 0.018) * (0.45 + 0.55 * (0.5 + 0.5 * math.sin(t * TWO_PI * 3.0)))
        img_f[..., 0] = core_flash * 160.0 + magenta_trail * 215.0 + total_intensity * 25.0
        img_f[..., 1] = core_flash * 245.0 + total_intensity * 230.0 + magenta_trail * 55.0
        img_f[..., 2] = core_flash * 255.0 + total_intensity * 255.0 + magenta_trail * 255.0
        return np.clip(img_f, 0, 255).astype(np.uint8)

    if pack_key == "Shockwave-Gold-Supernova.mp4":
        total_w = np.zeros_like(r)
        outer_halo = np.zeros_like(r)
        for ph_off in (0.0, 0.5):
            p_t = (t + ph_off) % 1.0
            rad = p_t * 1.20
            fade = max(0.0, 1.0 - p_t * 0.82)
            spikes = 1.0 + 0.32 * (np.cos(ang * 16.0 - t * TWO_PI * 2.0) ** 2)
            total_w += np.exp(-((r - rad) ** 2) / 0.005) * fade * spikes
            outer_halo += np.exp(-((r - rad) ** 2) / 0.025) * fade * 0.55
        core = np.exp(-(r * r) / 0.022) * (0.55 + 0.45 * math.sin(t * TWO_PI * 2.0))
        img_f[..., 0] = core * 255.0 + total_w * 255.0 + outer_halo * 220.0
        img_f[..., 1] = core * 235.0 + total_w * 195.0 + outer_halo * 90.0
        img_f[..., 2] = core * 145.0 + total_w * 45.0 + outer_halo * 20.0
        return np.clip(img_f, 0, 255).astype(np.uint8)

    if pack_key == "Shockwave-Square-Matrix.mp4":
        from .procedural_generator import ProceduralGenerator
        return ProceduralGenerator.generate_geometric_shockwave(
            width=width, height=height, shape="square",
            color1=(0, 229, 255), color2=(168, 85, 247),
            speed=1.0 / 1.15, t=t * 2.0, echo_count=5, tilt_deg=0.0, random_tilt=True,
        )

    if pack_key == "Shockwave-Triangle-Delta.mp4":
        from .procedural_generator import ProceduralGenerator
        return ProceduralGenerator.generate_geometric_shockwave(
            width=width, height=height, shape="triangle",
            color1=(240, 55, 215), color2=(0, 229, 255),
            speed=1.0 / 1.15, t=t * 2.0, echo_count=5, tilt_deg=0.0, random_tilt=True,
        )

    if pack_key == "Shockwave-Hexagon-Prism.mp4":
        from .procedural_generator import ProceduralGenerator
        return ProceduralGenerator.generate_geometric_shockwave(
            width=width, height=height, shape="hexagon",
            color1=(45, 245, 195), color2=(56, 189, 248),
            speed=1.0 / 1.15, t=t * 2.0, echo_count=5, tilt_deg=15.0, random_tilt=False,
        )

    if pack_key == "Corner-Laser-XBeam.mp4":
        from .procedural_generator import ProceduralGenerator
        return ProceduralGenerator.generate_corner_laser_xbeam(
            width=width, height=height,
            color1=(255, 195, 30), color2=(0, 229, 255),
            speed=1.0 / 1.15, t=t * 2.0, echo_count=4, tilt_deg=0.0, random_tilt=False,
        )

    # Shockwave-Dual-Impact.mp4 (Colliding left cyan & right magenta shockwaves!)
    d_l = np.sqrt((xx + 0.48) ** 2 + yy ** 2) + 1e-5
    d_r = np.sqrt((xx - 0.48) ** 2 + yy ** 2) + 1e-5
    w_l = np.zeros_like(r)
    w_r = np.zeros_like(r)
    for ph_off in (0.0, 0.5):
        p_t = (t + ph_off) % 1.0
        rad = p_t * 1.35
        fade = max(0.0, 1.0 - p_t * 0.80)
        w_l += np.exp(-((d_l - rad) ** 2) / 0.0055) * fade
        w_r += np.exp(-((d_r - rad) ** 2) / 0.0055) * fade
    seam_spark = np.exp(-(xx * xx) / 0.006) * (0.4 + 0.6 * (0.5 + 0.5 * np.sin(yy * 14.0 - t * TWO_PI * 4.0)))
    img_f[..., 0] = w_r * 255.0 + w_l * 20.0 + seam_spark * 210.0
    img_f[..., 1] = w_l * 235.0 + w_r * 55.0 + seam_spark * 225.0
    img_f[..., 2] = w_l * 255.0 + w_r * 245.0 + seam_spark * 255.0
    return np.clip(img_f, 0, 255).astype(np.uint8)


def ensure_featured_motion_assets(force_regenerate: bool = False):
    """Generates built-in MixTrix & Shockwave 480x270 25fps MP4 packs + crisp thumbnails in assets/animations/."""
    from .path_utils import get_resource_path
    anim_dir = get_resource_path("assets/animations")
    thumb_dir = get_resource_path("assets/animations/thumbnails")
    try:
        os.makedirs(anim_dir, exist_ok=True)
        os.makedirs(thumb_dir, exist_ok=True)
    except Exception:
        return

    fps = 25
    n_frames = 150  # 6.0s seamless loop at 25 FPS
    w, h = 480, 270
    for title, fname in FEATURED_MOTION_PACKS:
        mp4_path = os.path.join(anim_dir, fname)
        thumb_path = os.path.join(thumb_dir, os.path.splitext(fname)[0] + ".png")
        need_vid = force_regenerate or (not os.path.exists(mp4_path)) or (os.path.getsize(mp4_path) < 1024)
        need_thm = force_regenerate or (not os.path.exists(thumb_path))
        if not need_vid and not need_thm:
            continue
        try:
            vw = cv2.VideoWriter(mp4_path, cv2.VideoWriter_fourcc(*"mp4v"), float(fps), (w, h)) if need_vid else None
            if vw is not None and not vw.isOpened():
                vw = None
            total = n_frames if vw is not None else 1
            for fi in range(total):
                tn = (fi % 50) / 50.0 if vw is not None else 0.30
                rgb = _render_featured_motion_frame(fname, tn, width=w, height=h)
                bgr = cv2.cvtColor(rgb, cv2.COLOR_RGB2BGR)
                if vw is not None:
                    vw.write(bgr)
                if need_thm and fi == min(15, total - 1):
                    thm = cv2.resize(bgr, (192, 108), interpolation=cv2.INTER_AREA)
                    cv2.imwrite(thumb_path, thm)
                    need_thm = False
            if vw is not None:
                vw.release()
        except Exception as e:
            print(f"[FeaturedMotion] Warning generating {fname}: {e}")


def ensure_default_assets(force_regenerate: bool = False):
    """
    Cleans any existing duplicate assets and generates all 110 distinct pattern images
    and 110 .gif animations with high quality thumbnails.
    """
    from .path_utils import get_resource_path
    lib_dir = get_resource_path("assets/library")
    anim_dir = get_resource_path("assets/animations")
    thumb_dir = get_resource_path("assets/animations/thumbnails")
    lib_thumb_dir = get_resource_path("assets/library/thumbnails")

    try:
        os.makedirs(lib_dir, exist_ok=True)
        os.makedirs(anim_dir, exist_ok=True)
        os.makedirs(thumb_dir, exist_ok=True)
        os.makedirs(lib_thumb_dir, exist_ok=True)
    except Exception as e:
        print(f"[AssetGenerator] Notice on creating asset directories: {e}")

    existing_imgs = [f for f in os.listdir(lib_dir) if f.lower().endswith(".png")]
    existing_anims = [f for f in os.listdir(anim_dir) if f.lower().endswith(".gif")]

    if force_regenerate or len(existing_imgs) < len(PATTERN_NAMES) or len(existing_anims) < len(PATTERN_NAMES):
        print(f"[AssetGenerator] Cleaning old duplicates and generating {len(PATTERN_NAMES)} unique assets (.gif animations)...")

        # Remove old generated assets to ensure 0 duplicates
        for fname in os.listdir(lib_dir):
            if fname.lower().endswith(".png"):
                try: os.remove(os.path.join(lib_dir, fname))
                except Exception: pass
        for fname in os.listdir(anim_dir):
            if fname.lower().endswith((".bin", ".gif")):
                try: os.remove(os.path.join(anim_dir, fname))
                except Exception: pass

        # 1. Generate 110 Unique High-Resolution Images (400x100) & Thumbnails
        for i, name in enumerate(PATTERN_NAMES):
            clean_name = name.replace(" ", "-") + ".png"
            out_path = os.path.join(lib_dir, clean_name)
            thumb_path = os.path.join(lib_thumb_dir, clean_name)

            img_rgb = generate_pattern_frame(i, width=400, height=100, t=0.25)
            img_bgr = cv2.cvtColor(img_rgb, cv2.COLOR_RGB2BGR)
            cv2.imwrite(out_path, img_bgr)

            thumb_bgr = cv2.resize(img_bgr, (80, 60), interpolation=cv2.INTER_AREA)
            cv2.imwrite(thumb_path, thumb_bgr)

        # 2. Generate 110 Unique .gif Animations (120x58, 25 FPS) & Thumbnails
        for i, name in enumerate(PATTERN_NAMES):
            clean_name = name.replace(" ", "-") + ".gif"
            out_gif = os.path.join(anim_dir, clean_name)
            out_thumb = os.path.join(thumb_dir, name.replace(" ", "-") + ".png")

            frames_pil, thumb_bgr = create_animation_gif(name, i, num_frames=35, width=120, height=58, fps=25)
            if frames_pil:
                frames_pil[0].save(
                    out_gif,
                    save_all=True,
                    append_images=frames_pil[1:],
                    duration=int(round(1000.0 / 25.0)),
                    loop=0
                )
            if thumb_bgr is not None:
                cv2.imwrite(out_thumb, thumb_bgr)

        print(f"[AssetGenerator] Successfully generated {len(PATTERN_NAMES)} images and {len(PATTERN_NAMES)} GIF animations.")

    ensure_featured_motion_assets(force_regenerate=force_regenerate)

if __name__ == "__main__":
    ensure_default_assets(force_regenerate=True)
