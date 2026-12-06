"""
Procedural animation and transition generator for MixTrix Composer:
- Solid Color
- Two-Color Gradient (Horizontal / Vertical / Radial)
- Rainbow Flow Spectrum
- Flashing Strobe (with speed & color)
- Moving Matrix Dots (with speed & color)
- Sinusoidal Pulse Wave (with speed & color)
- Expanding Concentric Rings (Small to Large)
- Multi-frequency Plasma Waves
- Transitions: Fade In, Fade Out, Crossfade
"""

import numpy as np
import cv2
import math
from typing import Tuple

class ProceduralGenerator:
    @staticmethod
    def generate_solid(width=400, height=200, color=(0, 229, 255)) -> np.ndarray:
        """Generates a solid color image (RGB)."""
        if isinstance(width, (tuple, list)):
            color = tuple(width)
            width = 400
            height = 200
        img = np.zeros((height, width, 3), dtype=np.uint8)
        img[:] = color
        return img

    @staticmethod
    def generate_gradient(width=400, height=200, color1=(0, 229, 255), color2=(213, 0, 249), vertical=False) -> np.ndarray:
        """Generates smooth gradient from color1 to color2 (NumPy vectorized)."""
        c1 = np.array(color1, dtype=np.float32)
        c2 = np.array(color2, dtype=np.float32)

        if vertical:
            t = np.linspace(0.0, 1.0, max(1, height), dtype=np.float32)[:, None, None]
            row = np.clip((1.0 - t) * c1 + t * c2, 0, 255).astype(np.uint8)
            return np.broadcast_to(row, (height, width, 3)).copy()
        else:
            t = np.linspace(0.0, 1.0, max(1, width), dtype=np.float32)[None, :, None]
            col = np.clip((1.0 - t) * c1 + t * c2, 0, 255).astype(np.uint8)
            return np.broadcast_to(col, (height, width, 3)).copy()

    @staticmethod
    def generate_rainbow(width=400, height=200, phase=0.0) -> np.ndarray:
        """Generates full spectrum rainbow moving with phase (NumPy vectorized)."""
        hsv_row = np.empty((1, width, 3), dtype=np.uint8)
        x = np.arange(width, dtype=np.float32)
        hsv_row[0, :, 0] = (((x / max(1, width)) * 180.0 + phase * 180.0) % 180.0).astype(np.uint8)
        hsv_row[0, :, 1] = 255
        hsv_row[0, :, 2] = 255
        rgb_row = cv2.cvtColor(hsv_row, cv2.COLOR_HSV2RGB)
        return np.broadcast_to(rgb_row, (height, width, 3)).copy()

    @staticmethod
    def generate_flash(width=400, height=200, bar_width=30, color=(0, 229, 255), color2=(0, 0, 0), speed=1.0, t=0.0) -> np.ndarray:
        """Generates full solid color strobe / blinking (blink on-off)."""
        is_on = (int(t * speed * 6.0) % 2 == 0)
        img = np.zeros((height, width, 3), dtype=np.uint8)
        if is_on:
            img[:] = color
        else:
            img[:] = color2
        return img

    @staticmethod
    def generate_dots(width=400, height=200, dot_spacing=14, color=(0, 229, 255), speed=1.0, t=0.0) -> np.ndarray:
        """Generates rhythmic solid staccato blink beat pattern."""
        step = int(t * speed * 8.0) % 8
        is_on = (step in (0, 2, 4))
        img = np.zeros((height, width, 3), dtype=np.uint8)
        if is_on:
            img[:] = color
        return img

    @staticmethod
    def generate_pulse(width=400, height=200, color=(0, 229, 255), speed=1.0, t=0.0) -> np.ndarray:
        """Generates full solid color smooth breathing / pulsing brightness."""
        intensity = 0.5 * (1.0 + math.sin(t * speed * 3.0 * math.pi))
        c = (
            int(np.clip(color[0] * intensity, 0, 255)),
            int(np.clip(color[1] * intensity, 0, 255)),
            int(np.clip(color[2] * intensity, 0, 255))
        )
        img = np.zeros((height, width, 3), dtype=np.uint8)
        img[:] = c
        return img

    @staticmethod
    def generate_expanding_rings(width=400, height=200, color=(0, 229, 255), color2=(213, 0, 249), speed=1.0, t=0.0) -> np.ndarray:
        """Generates concentric rings expanding from center outward (small to large)."""
        img = np.zeros((height, width, 3), dtype=np.uint8)
        cx, cy = width // 2, height // 2
        max_r = max(width, height)
        num_rings = 6
        for r_idx in range(num_rings):
            prog = ((t * speed * 1.5 + r_idx / float(num_rings)) % 1.0)
            r = int(prog * max_r)
            fade = 1.0 - prog
            c1_fade = (int(color[0] * fade), int(color[1] * fade), int(color[2] * fade))
            c2_fade = (int(color2[0] * fade), int(color2[1] * fade), int(color2[2] * fade))
            cv2.circle(img, (cx, cy), r, c1_fade, 3)
            if r > 4:
                cv2.circle(img, (cx, cy), r - 4, c2_fade, 2)
        return img

    _PLASMA_GRID_CACHE = {}

    @staticmethod
    def generate_plasma_wave(width=400, height=200, color1=(0, 229, 255), color2=(213, 0, 249), speed=1.0, t=0.0) -> np.ndarray:
        """Generates smooth multi-frequency plasma field (15x faster float32 120x60 supersampled grid)."""
        w_s, h_s = 120, 60
        grid = ProceduralGenerator._PLASMA_GRID_CACHE.get((w_s, h_s))
        if grid is None:
            x_m = np.linspace(0, 4 * np.pi, w_s, dtype=np.float32)
            y_m = np.linspace(0, 2 * np.pi, h_s, dtype=np.float32)
            grid = np.meshgrid(x_m, y_m)
            ProceduralGenerator._PLASMA_GRID_CACHE[(w_s, h_s)] = grid
        xx, yy = grid
        phase = float(t * speed * 3.0)
        v1 = np.sin(xx + phase)
        v2 = np.sin(10.0 * (xx * math.sin(phase * 0.5) + yy * math.cos(phase / 3.0)) + phase)
        cx = xx + 0.5 * math.sin(phase * 0.2)
        cy = yy + 0.5 * math.cos(phase / 3.0)
        v3 = np.sin(np.sqrt(100.0 * (cx * cx + cy * cy) + 1.0) + phase)
        norm = ((v1 + v2 + v3) * (1.0 / 6.0) + 0.5)[:, :, None]

        c1 = np.array(color1, dtype=np.float32)
        c2 = np.array(color2, dtype=np.float32)
        small = np.clip((1.0 - norm) * c1 + norm * c2, 0.0, 255.0).astype(np.uint8)
        if width == w_s and height == h_s:
            return small
        return cv2.resize(small, (width, height), interpolation=cv2.INTER_LINEAR)

    @staticmethod
    def generate_jellyfish(width=400, height=200, speed=1.0, t=0.0) -> np.ndarray:
        """Generates dynamic bioluminescent jellyfish pulsing with flowing tentacles."""
        img = np.zeros((height, width, 3), dtype=np.uint8)
        cx = width // 2
        pulse = math.sin(t * speed * 3.5)
        cy = 65 + int(10 * pulse)
        rx = 55 + int(12 * pulse)
        ry = 36 + int(8 * math.cos(t * speed * 3.5))

        # 1. Translucent glowing bell / dome
        cv2.ellipse(img, (cx, cy), (rx, ry), 0, 180, 360, (0, 229, 255), 3, cv2.LINE_AA)
        cv2.ellipse(img, (cx, cy), (max(10, rx - 6), max(6, ry - 6)), 0, 180, 360, (213, 0, 249), 2, cv2.LINE_AA)
        cv2.ellipse(img, (cx, cy), (max(6, rx - 14), max(4, ry - 12)), 0, 180, 360, (0, 230, 118), 1, cv2.LINE_AA)

        # 2. Flowing undulating tentacles
        tentacle_offsets = [-40, -28, -14, 0, 14, 28, 40]
        for idx, x_off in enumerate(tentacle_offsets):
            pts = []
            base_x = cx + x_off
            base_y = cy
            for seg_y in range(base_y, min(height, base_y + 110), 4):
                wave = math.sin((seg_y * 0.08) - (t * speed * 6.0) + (idx * 0.8))
                amp = 8.0 + 4.0 * math.sin(idx)
                cur_x = int(base_x + wave * amp)
                pts.append([cur_x, seg_y])
            if len(pts) > 1:
                t_color = (0, 229, 255) if idx % 2 == 0 else (213, 0, 249)
                cv2.polylines(img, [np.array(pts, dtype=np.int32)], False, t_color, 2, cv2.LINE_AA)
        return img

    @staticmethod
    def generate_butterfly(width=400, height=200, speed=1.0, t=0.0) -> np.ndarray:
        """Generates fluttering neon butterfly with flapping 3D wings."""
        img = np.zeros((height, width, 3), dtype=np.uint8)
        cx, cy = width // 2, height // 2
        flap = max(0.12, abs(math.cos(t * speed * 7.0)))

        # Wing span dimensions
        w_span = int(75 * flap)
        h_upper = 55
        h_lower = 40

        # Upper Left Wing
        cv2.ellipse(img, (cx - int(w_span * 0.55), cy - 16), (int(w_span * 0.5), h_upper), -25, 0, 360, (0, 229, 255), 2, cv2.LINE_AA)
        cv2.ellipse(img, (cx - int(w_span * 0.55), cy - 16), (int(w_span * 0.35), int(h_upper * 0.7)), -25, 0, 360, (213, 0, 249), -1, cv2.LINE_AA)

        # Upper Right Wing
        cv2.ellipse(img, (cx + int(w_span * 0.55), cy - 16), (int(w_span * 0.5), h_upper), 25, 0, 360, (0, 229, 255), 2, cv2.LINE_AA)
        cv2.ellipse(img, (cx + int(w_span * 0.55), cy - 16), (int(w_span * 0.35), int(h_upper * 0.7)), 25, 0, 360, (213, 0, 249), -1, cv2.LINE_AA)

        # Lower Left Wing
        cv2.ellipse(img, (cx - int(w_span * 0.45), cy + 28), (int(w_span * 0.4), h_lower), 30, 0, 360, (0, 230, 118), 2, cv2.LINE_AA)
        cv2.ellipse(img, (cx - int(w_span * 0.45), cy + 28), (int(w_span * 0.25), int(h_lower * 0.65)), 30, 0, 360, (255, 170, 0), -1, cv2.LINE_AA)

        # Lower Right Wing
        cv2.ellipse(img, (cx + int(w_span * 0.45), cy + 28), (int(w_span * 0.4), h_lower), -30, 0, 360, (0, 230, 118), 2, cv2.LINE_AA)
        cv2.ellipse(img, (cx + int(w_span * 0.45), cy + 28), (int(w_span * 0.25), int(h_lower * 0.65)), -30, 0, 360, (255, 170, 0), -1, cv2.LINE_AA)

        # Slender Body & Antennae
        cv2.ellipse(img, (cx, cy + 4), (4, 38), 0, 0, 360, (255, 255, 255), -1, cv2.LINE_AA)
        cv2.line(img, (cx, cy - 34), (cx - 18, cy - 54), (0, 229, 255), 2, cv2.LINE_AA)
        cv2.line(img, (cx, cy - 34), (cx + 18, cy - 54), (0, 229, 255), 2, cv2.LINE_AA)
        cv2.circle(img, (cx - 18, cy - 54), 3, (255, 255, 255), -1, cv2.LINE_AA)
        cv2.circle(img, (cx + 18, cy - 54), 3, (255, 255, 255), -1, cv2.LINE_AA)
        return img

    @staticmethod
    def generate_shockwave(width=400, height=200, speed=1.0, t=0.0) -> np.ndarray:
        """Generates high-energy expanding supersonic shockwave rings."""
        img = np.zeros((height, width, 3), dtype=np.uint8)
        cx, cy = width // 2, height // 2
        max_dist = math.hypot(cx, cy)
        phase = (t * speed * 1.6) % 1.0

        r1 = int(phase * max_dist * 0.85)
        fade1 = 1.0 - phase
        thick1 = max(2, int(14 * fade1))
        cv2.circle(img, (cx, cy), r1, (int(0 * fade1), int(229 * fade1), int(255 * fade1)), thick1, cv2.LINE_AA)
        if r1 > 6:
            cv2.circle(img, (cx, cy), r1 - 4, (int(213 * fade1), 0, int(249 * fade1)), max(1, thick1 // 2), cv2.LINE_AA)

        # Secondary Echo Ring
        phase2 = (phase + 0.5) % 1.0
        r2 = int(phase2 * max_dist * 0.85)
        fade2 = 1.0 - phase2
        thick2 = max(1, int(10 * fade2))
        cv2.circle(img, (cx, cy), r2, (int(0 * fade2), int(230 * fade2), int(118 * fade2)), thick2, cv2.LINE_AA)
        return img

    @staticmethod
    def generate_explode(width=400, height=200, speed=1.0, t=0.0) -> np.ndarray:
        """Generates explosive particle burst outward with trailing embers."""
        img = np.zeros((height, width, 3), dtype=np.uint8)
        cx, cy = width // 2, height // 2
        phase = (t * speed * 2.0) % 1.0
        fade = max(0.0, 1.0 - phase)

        # Central flash
        if phase < 0.25:
            flash_r = int((0.25 - phase) * 80)
            cv2.circle(img, (cx, cy), flash_r, (255, 255, 255), -1, cv2.LINE_AA)

        # Radial sparks
        num_particles = 28
        for i in range(num_particles):
            angle = i * (2.0 * math.pi / float(num_particles)) + math.sin(i * 3.7) * 0.2
            v_mod = 0.7 + 0.6 * ((i * 13) % 7) / 7.0
            dist = phase * 180.0 * v_mod
            px = int(cx + math.cos(angle) * dist)
            py = int(cy + math.sin(angle) * dist)

            tail_dist = max(0.0, dist - 18.0)
            tx = int(cx + math.cos(angle) * tail_dist)
            ty = int(cy + math.sin(angle) * tail_dist)

            p_color = (
                int(255 * fade),
                int((160 + 95 * math.sin(i)) * fade),
                int(40 * fade)
            )
            if 0 <= px < width and 0 <= py < height:
                cv2.line(img, (tx, ty), (px, py), p_color, 2, cv2.LINE_AA)
                cv2.circle(img, (px, py), max(1, int(3 * fade)), (255, 255, 255), -1, cv2.LINE_AA)
        return img

    @staticmethod
    def generate_fade(fade_type: str, color1=(0, 229, 255), color2=(213, 0, 249), progress: float = 0.5, width=400, height=200) -> np.ndarray:
        """Generates transition frames: fade_in, fade_out, crossfade."""
        prog = min(1.0, max(0.0, float(progress)))
        img = np.zeros((height, width, 3), dtype=np.uint8)

        if fade_type == "fade_in":
            # 0% to 100% brightness of color1
            c = (int(color1[0] * prog), int(color1[1] * prog), int(color1[2] * prog))
            img[:] = c
        elif fade_type == "fade_out":
            # 100% to 0% brightness of color1
            factor = 1.0 - prog
            c = (int(color1[0] * factor), int(color1[1] * factor), int(color1[2] * factor))
            img[:] = c
        elif fade_type == "crossfade":
            # Linear interpolation from color1 to color2
            c = (
                int((1.0 - prog) * color1[0] + prog * color2[0]),
                int((1.0 - prog) * color1[1] + prog * color2[1]),
                int((1.0 - prog) * color1[2] + prog * color2[2])
            )
            img[:] = c
        else:
            img[:] = color1

        return img

    @staticmethod
    def generate_kaleidoscope(width=400, height=200, color1=(0, 229, 255), color2=(213, 0, 249), speed=1.0, t=0.0) -> np.ndarray:
        """Generates interactive morphing kaleidoscope symmetry mandala with evolving petals."""
        w_s, h_s = 120, 60
        ys = np.linspace(-1.0, 1.0, h_s, dtype=np.float32)[:, None]
        xs = np.linspace(-1.0, 1.0, w_s, dtype=np.float32)[None, :]
        r = np.sqrt(xs * xs + ys * ys)
        ang = np.arctan2(ys, xs)

        phase = t * speed * 1.4
        petals = 6.0 + 2.0 * math.sin(phase * 0.45)
        fold = np.abs(np.sin(ang * (petals * 0.5) + phase + r * 3.0 * math.cos(phase * 0.7)))
        rings = 0.5 + 0.5 * np.sin(r * 14.0 - phase * 3.2 + fold * 2.5)
        mix = np.clip(fold * 0.65 + rings * 0.35, 0.0, 1.0)
        spark = np.power(np.clip(fold * rings, 0.0, 1.0), 4.0)

        c1 = np.array(color1, dtype=np.float32)
        c2 = np.array(color2, dtype=np.float32)
        small = np.clip(
            (1.0 - mix[:, :, None]) * c1 + mix[:, :, None] * c2 + spark[:, :, None] * 140.0,
            0.0, 255.0
        ).astype(np.uint8)
        small = (small.astype(np.float32) * np.clip(1.15 - r[:, :, None] * 0.35, 0.2, 1.0)).astype(np.uint8)
        return cv2.resize(small, (width, height), interpolation=cv2.INTER_LINEAR)

    @staticmethod
    def generate_fireworks(width=400, height=200, color1=(0, 229, 255), color2=(213, 0, 249), speed=1.0, t=0.0) -> np.ndarray:
        """Generates sequential multi-burst fireworks with gravity arcs and shifting launch zones."""
        img = np.zeros((height, width, 3), dtype=np.uint8)
        c1 = (int(color1[0]), int(color1[1]), int(color1[2]))
        c2 = (int(color2[0]), int(color2[1]), int(color2[2]))
        gold = (255, 225, 110)

        base_t = t * max(0.1, speed) * 0.95
        for b in range(3):
            lt = base_t + b * 0.37
            idx = int(math.floor(lt))
            ph = lt - idx
            # Deterministic non-monotonous burst anchor per shell cycle
            cx = int(width * (0.20 + 0.60 * (((idx * 73 + b * 41) % 100) / 100.0)))
            cy = int(height * (0.25 + 0.42 * (((idx * 37 + b * 67) % 100) / 100.0)))

            if ph < 0.22:
                # Rising rocket trail
                rise_u = ph / 0.22
                ry = int(height - (height - cy) * rise_u)
                cv2.line(img, (cx, min(height - 1, ry + 16)), (cx, ry), gold, 2, cv2.LINE_AA)
                cv2.circle(img, (cx, ry), 3, (255, 255, 255), -1, cv2.LINE_AA)
            else:
                burst_u = (ph - 0.22) / 0.78
                fade = max(0.0, (1.0 - burst_u) ** 1.3)
                col_base = c1 if (idx + b) % 2 == 0 else c2
                num_sparks = 22
                for s in range(num_sparks):
                    ang = (s / float(num_sparks)) * 2.0 * math.pi + math.sin(idx + s) * 0.18
                    spd_r = 0.65 + 0.55 * (((s * 17 + idx) % 10) / 10.0)
                    dist = (burst_u ** 0.72) * min(width, height) * 0.62 * spd_r
                    grav = (burst_u * burst_u) * 38.0
                    px = int(cx + math.cos(ang) * dist)
                    py = int(cy + math.sin(ang) * dist + grav)
                    tail_dist = max(0.0, dist - 14.0 * (1.0 - burst_u * 0.5))
                    tx = int(cx + math.cos(ang) * tail_dist)
                    ty = int(cy + math.sin(ang) * tail_dist + grav * 0.85)
                    col = col_base if s % 3 != 0 else gold
                    sc = (int(col[0] * fade), int(col[1] * fade), int(col[2] * fade))
                    if 0 <= px < width and 0 <= py < height:
                        cv2.line(img, (tx, ty), (px, py), sc, 2, cv2.LINE_AA)
                        if burst_u < 0.65:
                            cv2.circle(img, (px, py), 2, (int(255 * fade), int(255 * fade), int(255 * fade)), -1)
        return img

    @staticmethod
    def generate_aurora(width=400, height=200, color1=(0, 229, 255), color2=(213, 0, 249), speed=1.0, t=0.0) -> np.ndarray:
        """Generates layered shimmering Aurora Borealis curtains with prism highlights."""
        w_s, h_s = 120, 60
        x = np.linspace(0.0, 2.0 * math.pi, w_s, dtype=np.float32)[None, :]
        y = np.linspace(0.0, 1.0, h_s, dtype=np.float32)[:, None]
        p = t * speed * 1.3

        ribbon1 = np.sin(x * 1.7 + p + np.sin(x * 0.6 - p * 0.5) * 1.4)
        ribbon2 = np.cos(x * 2.3 - p * 1.25 + y * 2.5)
        band_y = 0.48 + 0.22 * ribbon1 + 0.12 * ribbon2
        curtain = np.exp(-((y - band_y) ** 2) / 0.045)
        shimmer = 0.65 + 0.35 * np.sin(x * 5.0 - p * 2.7 + y * 4.0)
        blend = np.clip(0.5 + 0.5 * np.sin(x * 1.1 + p * 0.8 + y * 2.0), 0.0, 1.0)

        c1 = np.array(color1, dtype=np.float32)
        c2 = np.array(color2, dtype=np.float32)
        hi = np.array((80.0, 255.0, 210.0), dtype=np.float32)
        rgb = (1.0 - blend[:, :, None]) * c1 + blend[:, :, None] * c2
        rgb = rgb * 0.8 + hi * (0.25 * np.maximum(0.0, ribbon2[:, :, None]))
        small = np.clip(rgb * curtain[:, :, None] * shimmer[:, :, None] * 1.35, 0.0, 255.0).astype(np.uint8)
        return cv2.resize(small, (width, height), interpolation=cv2.INTER_LINEAR)

    @staticmethod
    def generate_spiral_dna(width=400, height=200, color1=(0, 229, 255), color2=(213, 0, 249), speed=1.0, t=0.0) -> np.ndarray:
        """Generates double-helix laser ribbons + diagonal energy scan nodes."""
        img = np.zeros((height, width, 3), dtype=np.uint8)
        c1 = (int(color1[0]), int(color1[1]), int(color1[2]))
        c2 = (int(color2[0]), int(color2[1]), int(color2[2]))
        cy = height // 2
        amp = height * 0.36
        phase = t * speed * 3.2

        pts1, pts2 = [], []
        cols = 28
        for i in range(cols + 1):
            u = i / float(cols)
            px = int(u * (width - 1))
            w_ang = u * 3.0 * math.pi - phase
            y1 = int(cy + math.sin(w_ang) * amp)
            y2 = int(cy - math.sin(w_ang) * amp)
            pts1.append([px, y1])
            pts2.append([px, y2])
            if i % 2 == 0:
                depth = 0.35 + 0.65 * abs(math.cos(w_ang))
                r_col = (int(255 * depth), int(255 * depth), int(255 * depth))
                cv2.line(img, (px, y1), (px, y2), r_col, 1, cv2.LINE_AA)
                cv2.circle(img, (px, y1), 3, c1, -1, cv2.LINE_AA)
                cv2.circle(img, (px, y2), 3, c2, -1, cv2.LINE_AA)

        cv2.polylines(img, [np.array(pts1, dtype=np.int32)], False, c1, 3, cv2.LINE_AA)
        cv2.polylines(img, [np.array(pts2, dtype=np.int32)], False, c2, 3, cv2.LINE_AA)
        return img

    @staticmethod
    def generate_equalizer(width=400, height=200, color1=(0, 229, 255), color2=(213, 0, 249), speed=1.0, t=0.0) -> np.ndarray:
        """Generates bouncing multi-band spectrum equalizer bars with floating peak caps."""
        img = np.zeros((height, width, 3), dtype=np.uint8)
        num_bars = 16
        gap = 4
        bar_w = max(4, (width - gap * (num_bars + 1)) // num_bars)
        p = t * speed * 4.5

        for b in range(num_bars):
            u = b / float(max(1, num_bars - 1))
            val = (
                0.45 * abs(math.sin(p + b * 0.65))
                + 0.35 * abs(math.cos(p * 1.4 - b * 0.9))
                + 0.20 * abs(math.sin(p * 2.3 + b * 1.3))
            )
            bar_h = max(8, int(min(0.95, val) * (height - 16)))
            x0 = gap + b * (bar_w + gap)
            x1 = min(width - 2, x0 + bar_w)
            y0 = height - bar_h - 4
            y1 = height - 4

            bar_col = (
                int((1.0 - u) * color1[0] + u * color2[0]),
                int((1.0 - u) * color1[1] + u * color2[1]),
                int((1.0 - u) * color1[2] + u * color2[2]),
            )
            cv2.rectangle(img, (x0, y0), (x1, y1), bar_col, -1)
            # Crisp peak cap floating above each bar
            cap_y = max(4, y0 - 6)
            cv2.rectangle(img, (x0, cap_y), (x1, cap_y + 3), (255, 255, 255), -1)
        return img

    @staticmethod
    def generate_meteor_rain(width=400, height=200, color1=(0, 229, 255), color2=(213, 0, 249), speed=1.0, t=0.0) -> np.ndarray:
        """Generates diagonal shooting meteor shower with multi-color tapered glowing tails."""
        img = np.zeros((height, width, 3), dtype=np.uint8)
        c1 = (int(color1[0]), int(color1[1]), int(color1[2]))
        c2 = (int(color2[0]), int(color2[1]), int(color2[2]))
        num_meteors = 14
        base_t = t * max(0.1, speed)

        for i in range(num_meteors):
            lane_speed = 0.65 + 0.55 * ((i * 7) % 5) / 4.0
            ph = (base_t * lane_speed + (i * 0.193)) % 1.0
            start_x = ((i * 83) % (width + 80)) - 20
            head_x = int(start_x - ph * 130) % width
            head_y = int(ph * (height + 40)) - 20
            col = c1 if i % 2 == 0 else c2

            segments = 7
            for seg in range(segments):
                f = 1.0 - (seg / float(segments))
                sx1 = int(head_x + seg * 7)
                sy1 = int(head_y - seg * 5)
                sx2 = int(head_x + (seg + 1) * 7)
                sy2 = int(head_y - (seg + 1) * 5)
                if 0 <= sy1 < height or 0 <= sy2 < height:
                    sc = (int(col[0] * f), int(col[1] * f), int(col[2] * f))
                    cv2.line(img, (sx1 % width, max(0, min(height - 1, sy1))), (sx2 % width, max(0, min(height - 1, sy2))), sc, max(1, int(3 * f)), cv2.LINE_AA)
            if 0 <= head_y < height:
                cv2.circle(img, (head_x, head_y), 3, (255, 255, 255), -1, cv2.LINE_AA)
        return img

    @staticmethod
    def generate_fade_in_thumbnail(width=120, height=80) -> np.ndarray:
        """Thumbnail showing black fading to magenta/cyan with 'A'."""
        img = np.zeros((height, width, 3), dtype=np.uint8)
        for x in range(width):
            alpha = x / max(1, width - 1)
            img[:, x] = (int(0 * alpha), int(229 * alpha), int(255 * alpha))
        cv2.putText(img, "IN", (width // 3 - 8, 2 * height // 3), cv2.FONT_HERSHEY_DUPLEX, 1.1, (255, 255, 255), 2)
        return img

    @staticmethod
    def generate_fade_out_thumbnail(width=120, height=80) -> np.ndarray:
        """Thumbnail showing cyan/magenta fading to black with 'OUT'."""
        img = np.zeros((height, width, 3), dtype=np.uint8)
        for x in range(width):
            alpha = 1.0 - (x / max(1, width - 1))
            img[:, x] = (int(213 * alpha), 0, int(249 * alpha))
        cv2.putText(img, "OUT", (width // 4, 2 * height // 3), cv2.FONT_HERSHEY_DUPLEX, 1.0, (255, 255, 255), 2)
        return img

    @staticmethod
    def generate_crossfade_thumbnail(width=120, height=80) -> np.ndarray:
        """Thumbnail showing diagonal split with cyan and magenta."""
        img = np.zeros((height, width, 3), dtype=np.uint8)
        for y in range(height):
            for x in range(width):
                if x + y < (width + height) // 2:
                    img[y, x] = (0, 229, 255) # cyan
                else:
                    img[y, x] = (213, 0, 249) # magenta
        cv2.putText(img, "A", (width // 5, 2 * height // 3), cv2.FONT_HERSHEY_DUPLEX, 1.2, (10, 10, 10), 2)
        cv2.putText(img, "B", (3 * width // 5, 2 * height // 3), cv2.FONT_HERSHEY_DUPLEX, 1.2, (255, 255, 255), 2)
        return img

    @staticmethod
    def generate_text_thumbnail(width=120, height=80) -> np.ndarray:
        """Thumbnail for animated text asset card."""
        img = np.full((height, width, 3), 16, dtype=np.uint8)
        # Background subtle grid
        for gy in range(0, height, 16):
            cv2.line(img, (0, gy), (width, gy), (26, 34, 48), 1)
        for gx in range(0, width, 16):
            cv2.line(img, (gx, 0), (gx, height), (26, 34, 48), 1)
        cv2.putText(img, "TEXT", (18, 52), cv2.FONT_HERSHEY_DUPLEX, 1.1, (0, 229, 255), 2, cv2.LINE_AA)
        return img

    @staticmethod
    def generate_countdown(start_num: int = 3, color=(0, 229, 255), accent=(213, 0, 249), t: float = 0.0, duration: float = 4.0, width=200, height=200) -> np.ndarray:
        """Generates a crisp circular stage countdown (e.g., 3 -> 2 -> 1 -> GO!) with neon pulse ring."""
        img = np.zeros((height, width, 3), dtype=np.uint8)
        n_steps = max(2, int(start_num) + 1)
        step_dur = max(0.25, float(duration) / float(n_steps))
        step_idx = min(n_steps - 1, max(0, int(t / step_dur)))
        sub_p = (t % step_dur) / step_dur

        rem = int(start_num) - step_idx
        label = str(rem) if rem > 0 else "GO!"
        cx, cy = width // 2, height // 2

        # Outer pulsing ring synced to each countdown tick
        ring_r = int(round((min(width, height) * 0.44) * (0.72 + 0.28 * (1.0 - sub_p))))
        ring_alpha = max(0.2, 1.0 - sub_p * 0.75)
        r_col = tuple(int(c * ring_alpha) for c in accent)
        cv2.circle(img, (cx, cy), max(8, ring_r), r_col, 6, cv2.LINE_AA)

        # Big bold centered countdown digit / GO!
        scale = 3.2 if len(label) == 1 else 1.85
        scale *= (1.18 - 0.25 * sub_p)
        thickness = max(4, int(round(scale * 2.4)))
        (tw, th), _ = cv2.getTextSize(label, cv2.FONT_HERSHEY_DUPLEX, scale, thickness)
        tx = cx - tw // 2
        ty = cy + th // 2
        txt_col = tuple(int(min(255, c * (0.75 + 0.25 * (1.0 - sub_p)))) for c in color)
        cv2.putText(img, label, (tx, ty), cv2.FONT_HERSHEY_DUPLEX, scale, txt_col, thickness, cv2.LINE_AA)
        return img

    @staticmethod
    def generate_banner_text(text: str = "MixTrix", color=(0, 229, 255), accent=(213, 0, 249), anim: str = "pulse", speed: float = 1.0, t: float = 0.0, width=200, height=200) -> np.ndarray:
        """Generates animated bold stage text (pulse / spin / scroll) centered on circular canopy."""
        img = np.zeros((height, width, 3), dtype=np.uint8)
        msg = (text or "MixTrix").strip() or "MixTrix"
        cx, cy = width // 2, height // 2
        base_scale = max(0.65, min(2.2, 7.5 / max(3, len(msg))))
        pulse = 1.0 + 0.14 * np.sin(t * speed * 6.0)
        sc = base_scale * (pulse if anim == "pulse" else 1.0)
        thk = max(2, int(round(sc * 2.5)))
        (tw, th), _ = cv2.getTextSize(msg, cv2.FONT_HERSHEY_DUPLEX, sc, thk)

        if anim == "scroll":
            span = width + tw + 30
            tx = int(width - ((t * speed * 95.0) % span))
            ty = cy + th // 2
            cv2.putText(img, msg, (tx, ty), cv2.FONT_HERSHEY_DUPLEX, sc, color, thk, cv2.LINE_AA)
        else:
            tx = cx - tw // 2
            ty = cy + th // 2
            # Subtle outer glow ring
            cv2.circle(img, (cx, cy), int(min(width, height) * 0.45), tuple(int(c * 0.45) for c in accent), 3, cv2.LINE_AA)
            cv2.putText(img, msg, (tx, ty), cv2.FONT_HERSHEY_DUPLEX, sc, color, thk, cv2.LINE_AA)
            if anim == "spin":
                ang = (t * speed * 65.0) % 360.0
                M = cv2.getRotationMatrix2D((cx, cy), -ang, 1.0)
                img = cv2.warpAffine(img, M, (width, height), flags=cv2.INTER_LINEAR, borderValue=(0, 0, 0))
        return img

    # ------------------------------------------------------------------
    # Editable Geometric Shockwaves & Interactive Procedural Shaders
    # ------------------------------------------------------------------
    @staticmethod
    def _det_rand01(seed_val: float) -> float:
        """Deterministic fast pseudo-random float in [0, 1)."""
        x = math.sin(seed_val * 12.9898 + 78.233) * 43758.5453
        return x - math.floor(x)

    @staticmethod
    def _blend_rgb(c1: tuple, c2: tuple, mix: float, intensity: float = 1.0) -> Tuple[int, int, int]:
        m = max(0.0, min(1.0, float(mix)))
        i = max(0.0, min(1.5, float(intensity)))
        return (
            int(min(255, ((1.0 - m) * c1[0] + m * c2[0]) * i)),
            int(min(255, ((1.0 - m) * c1[1] + m * c2[1]) * i)),
            int(min(255, ((1.0 - m) * c1[2] + m * c2[2]) * i)),
        )

    @staticmethod
    def _draw_shape_ring(
        img: np.ndarray,
        cx: int,
        cy: int,
        radius: float,
        shape: str,
        angle_deg: float,
        col: Tuple[int, int, int],
        thickness: int,
        vertex_glow: bool = True,
    ):
        """Draws an anti-aliased circle or N-gon (square/triangle/hexagon) with optional corner glints."""
        r = max(2, int(round(radius)))
        th = max(1, int(thickness))
        sh = (shape or "square").lower()
        sides_map = {"triangle": 3, "square": 4, "hexagon": 6}
        if sh not in sides_map:
            if abs(angle_deg) > 1.5:
                rx = max(2, r)
                ry = max(2, int(round(r * 0.72)))
                cv2.ellipse(img, (cx, cy), (rx, ry), float(angle_deg), 0, 360, col, th, cv2.LINE_AA)
                if vertex_glow and r > 8:
                    ang_r = math.radians(angle_deg)
                    hx = int(round(cx + math.cos(ang_r) * rx))
                    hy = int(round(cy + math.sin(ang_r) * rx))
                    cv2.circle(img, (hx, hy), max(2, th + 1), (255, 255, 255), -1, cv2.LINE_AA)
            else:
                cv2.circle(img, (cx, cy), r, col, th, cv2.LINE_AA)
            return

        n_sides = sides_map[sh]
        base_off = -math.pi * 0.5 if sh == "triangle" else (-math.pi * 0.25 if sh == "square" else 0.0)
        ang0 = math.radians(angle_deg) + base_off
        pts = np.array(
            [
                [
                    int(round(cx + math.cos(ang0 + k * (2.0 * math.pi / n_sides)) * radius)),
                    int(round(cy + math.sin(ang0 + k * (2.0 * math.pi / n_sides)) * radius)),
                ]
                for k in range(n_sides)
            ],
            dtype=np.int32,
        ).reshape((-1, 1, 2))
        cv2.polylines(img, [pts], True, col, th, cv2.LINE_AA)
        if vertex_glow and radius > 10 and max(col) > 40:
            flare_col = tuple(min(255, int(c * 0.65 + 90)) for c in col)
            vr = max(1, min(4, th))
            for pt in pts:
                px_v, py_v = int(pt[0, 0]), int(pt[0, 1])
                if 0 <= px_v < img.shape[1] and 0 <= py_v < img.shape[0]:
                    cv2.circle(img, (px_v, py_v), vr, flare_col, -1, cv2.LINE_AA)

    @staticmethod
    def generate_geometric_shockwave(
        width=400,
        height=200,
        shape: str = "square",
        color1=(0, 229, 255),
        color2=(213, 0, 249),
        speed: float = 1.0,
        t: float = 0.0,
        echo_count: int = 4,
        tilt_deg: float = 0.0,
        random_tilt: bool = False,
        center_x: float = 0.5,
        center_y: float = 0.5,
    ) -> np.ndarray:
        """Editable geometric shockwave (square / triangle / circle / hexagon) with echo count, tilt & random tilt."""
        img = np.zeros((height, width, 3), dtype=np.uint8)
        cx = int(round(max(0.05, min(0.95, float(center_x))) * (width - 1)))
        cy = int(round(max(0.05, min(0.95, float(center_y))) * (height - 1)))
        max_r = max(
            math.hypot(cx, cy),
            math.hypot(width - 1 - cx, cy),
            math.hypot(cx, height - 1 - cy),
            math.hypot(width - 1 - cx, height - 1 - cy),
        ) * 0.96

        echo_n = max(1, min(8, int(echo_count)))
        base_rate = float(t) * max(0.05, float(speed)) * 1.15
        shapes_cycle = ("square", "triangle", "circle", "hexagon")

        # Subtle center spark core
        core_pulse = 0.5 + 0.5 * math.sin(base_rate * 2.0 * math.pi)
        core_r = max(2, int(round(min(width, height) * (0.04 + 0.03 * core_pulse))))
        core_col = ProceduralGenerator._blend_rgb(color1, (255, 255, 255), 0.35, 0.45 + 0.45 * core_pulse)
        cv2.circle(img, (cx, cy), core_r, core_col, -1, cv2.LINE_AA)

        for idx in range(echo_n):
            raw_prog = base_rate + (idx / float(echo_n))
            burst_id = int(math.floor(raw_prog))
            prog = raw_prog - burst_id
            radius = max(3.0, prog * max_r)
            fade = max(0.0, (1.0 - prog) ** 0.72)

            if shape == "mixed":
                cur_shape = shapes_cycle[(burst_id + idx) % len(shapes_cycle)]
            else:
                cur_shape = shape

            if random_tilt:
                rnd = ProceduralGenerator._det_rand01(burst_id * 17.3 + idx * 5.9 + 1.1)
                ang = float(tilt_deg) + (rnd * 180.0 - 90.0) + (prog * (42.0 if idx % 2 == 0 else -42.0))
            else:
                ang = float(tilt_deg) + (idx * (12.0 if cur_shape != "circle" else 0.0))

            c_outer = ProceduralGenerator._blend_rgb(color2, color1, 0.25, fade * 0.55)
            c_main = ProceduralGenerator._blend_rgb(color1, color2, idx / float(max(1, echo_n)), fade)
            c_hot = ProceduralGenerator._blend_rgb(c_main, (255, 255, 255), 0.35, fade * 0.85)

            thick = max(2, int(round((7.5 - prog * 3.5) * (height / 200.0))))
            # Outer soft glow shell
            ProceduralGenerator._draw_shape_ring(
                img, cx, cy, radius + 3.0, cur_shape, ang, c_outer, max(2, thick + 3), vertex_glow=False
            )
            # Crisp main geometric wavefront
            ProceduralGenerator._draw_shape_ring(
                img, cx, cy, radius, cur_shape, ang, c_main, thick, vertex_glow=True
            )
            # Thin bright inner accent edge
            if radius > 10:
                ProceduralGenerator._draw_shape_ring(
                    img, cx, cy, radius - max(2.0, thick * 0.7), cur_shape, ang, c_hot, 1, vertex_glow=False
                )
        return img

    @staticmethod
    def generate_corner_laser_xbeam(
        width=400,
        height=200,
        color1=(0, 229, 255),
        color2=(213, 0, 249),
        speed: float = 1.0,
        t: float = 0.0,
        echo_count: int = 4,
        tilt_deg: float = 0.0,
        random_tilt: bool = False,
        center_x: float = 0.5,
        center_y: float = 0.5,
    ) -> np.ndarray:
        """Sweeping corner X-laser beams paired with nested geometric laser frames."""
        img = ProceduralGenerator.generate_geometric_shockwave(
            width=width,
            height=height,
            shape="square",
            color1=color1,
            color2=color2,
            speed=speed * 0.9,
            t=t,
            echo_count=max(1, min(6, echo_count)),
            tilt_deg=tilt_deg,
            random_tilt=random_tilt,
            center_x=center_x,
            center_y=center_y,
        )
        cx = int(round(max(0.05, min(0.95, float(center_x))) * (width - 1)))
        cy = int(round(max(0.05, min(0.95, float(center_y))) * (height - 1)))
        ray_len = int(math.hypot(width, height) * 1.1)
        beam_n = max(2, min(8, int(echo_count) * 2))
        base_phase = float(t) * max(0.05, float(speed)) * 1.25
        for b_idx in range(beam_n):
            frac = b_idx / float(beam_n)
            if random_tilt:
                jit = (ProceduralGenerator._det_rand01(math.floor(base_phase * 2.0) * 11.0 + b_idx) - 0.5) * 45.0
            else:
                jit = 0.0
            ang = math.radians(float(tilt_deg) + jit + frac * 180.0 + math.sin(base_phase * 2.0 + b_idx) * 22.0)
            dx = int(round(math.cos(ang) * ray_len))
            dy = int(round(math.sin(ang) * ray_len))
            pulse = 0.55 + 0.45 * math.sin(base_phase * 4.0 + b_idx * 1.3)
            b_col = ProceduralGenerator._blend_rgb(color1, color2, (b_idx % 2), pulse)
            cv2.line(img, (cx - dx, cy - dy), (cx + dx, cy + dy), b_col, max(1, int(height / 75)), cv2.LINE_AA)
        return img

    @staticmethod
    def generate_interactive_ripple(
        width=400,
        height=200,
        shape: str = "mixed",
        color1=(0, 229, 255),
        color2=(213, 0, 249),
        speed: float = 1.0,
        t: float = 0.0,
        echo_count: int = 4,
        tilt_deg: float = 0.0,
        random_tilt: bool = False,
        center_x: float = 0.5,
        center_y: float = 0.5,
        auto_hop: bool = False,
    ) -> np.ndarray:
        """Interactive epicenter ripple: follows user touch coords (or hops randomly per cycle)."""
        cx_n = float(center_x)
        cy_n = float(center_y)
        rate = float(t) * max(0.05, float(speed)) * 1.1
        if auto_hop:
            hop_id = int(math.floor(rate))
            # Smooth quantized epicenter jumps within stage margins
            cx_n = 0.18 + 0.64 * ProceduralGenerator._det_rand01(hop_id * 31.7 + 3.1)
            cy_n = 0.20 + 0.60 * ProceduralGenerator._det_rand01(hop_id * 53.3 + 7.9)

        img = ProceduralGenerator.generate_geometric_shockwave(
            width=width,
            height=height,
            shape=shape,
            color1=color1,
            color2=color2,
            speed=speed,
            t=t,
            echo_count=echo_count,
            tilt_deg=tilt_deg,
            random_tilt=random_tilt,
            center_x=cx_n,
            center_y=cy_n,
        )
        # Draw subtle interactive reticle flare at active touch epicenter
        px = int(round(max(0.05, min(0.95, cx_n)) * (width - 1)))
        py = int(round(max(0.05, min(0.95, cy_n)) * (height - 1)))
        ret_col = ProceduralGenerator._blend_rgb(color1, (255, 255, 255), 0.45, 0.9)
        r_cross = max(4, int(min(width, height) * 0.045))
        cv2.circle(img, (px, py), r_cross, ret_col, 1, cv2.LINE_AA)
        cv2.line(img, (px - r_cross - 3, py), (px + r_cross + 3, py), ret_col, 1, cv2.LINE_AA)
        cv2.line(img, (px, py - r_cross - 3), (px, py + r_cross + 3), ret_col, 1, cv2.LINE_AA)
        return img

    @staticmethod
    def generate_beat_reactor(
        width=400,
        height=200,
        shape: str = "triangle",
        color1=(0, 229, 255),
        color2=(213, 0, 249),
        speed: float = 1.0,
        t: float = 0.0,
        echo_count: int = 4,
        tilt_deg: float = 0.0,
        random_tilt: bool = False,
        center_x: float = 0.5,
        center_y: float = 0.5,
    ) -> np.ndarray:
        """Beat-synced nested geometric reactor with bottom spectrum bars."""
        img = np.zeros((height, width, 3), dtype=np.uint8)
        cx = int(round(max(0.10, min(0.90, float(center_x))) * (width - 1)))
        cy = int(round(max(0.15, min(0.80, float(center_y))) * (height - 1)))
        rate = float(t) * max(0.05, float(speed)) * 1.6
        beat_id = int(math.floor(rate))
        beat_frac = rate - beat_id
        kick = (1.0 - beat_frac) ** 1.8

        echo_n = max(1, min(8, int(echo_count)))
        max_r = min(width, height) * (0.34 + 0.16 * kick)
        for idx in range(echo_n):
            scale_k = 0.28 + 0.72 * ((idx + 1) / float(echo_n))
            rad = max(5.0, max_r * scale_k)
            if random_tilt:
                ang = float(tilt_deg) + (ProceduralGenerator._det_rand01(beat_id * 19.1 + idx * 7.3) * 140.0 - 70.0)
            else:
                ang = float(tilt_deg) + (idx * 15.0 * (1 if idx % 2 == 0 else -1))
            fade = 0.45 + 0.55 * kick * (1.0 - idx * (0.4 / max(1, echo_n)))
            col = ProceduralGenerator._blend_rgb(color1, color2, idx / float(max(1, echo_n)), fade)
            ProceduralGenerator._draw_shape_ring(
                img, cx, cy, rad, shape, ang, col, max(2, int(height / 70)), vertex_glow=True
            )

        # Bottom spectrum visualizer bars driven by the same beat impulse
        n_bars = 24
        bar_w = max(2, (width - 16) // n_bars - 2)
        gap = max(3, width // n_bars)
        start_x = max(4, (width - n_bars * gap) // 2)
        for bi in range(n_bars):
            dist_c = 1.0 - abs((bi / float(n_bars - 1)) * 2.0 - 1.0)
            bar_env = max(0.08, kick * (0.45 + 0.55 * dist_c) * (0.65 + 0.35 * math.sin(rate * 6.0 + bi * 0.9)))
            bh = max(3, int(round(height * 0.28 * bar_env)))
            bx = start_x + bi * gap
            bcol = ProceduralGenerator._blend_rgb(color1, color2, bi / float(max(1, n_bars - 1)), 0.75 + 0.25 * kick)
            cv2.rectangle(img, (bx, height - 2 - bh), (min(width - 1, bx + bar_w), height - 2), bcol, -1)
        return img

    @staticmethod
    def _get_calibrate_geometry(device_type: str = "umbrella"):
        """
        Returns `(n_rows, max_cols, row_spans)` matching the exact physical row & per-row LED counts
        of the target device (`umbrella`, `umbrella_v1`, `leviwand`, `costume`).
        Each entry in `row_spans` is `(x_left_norm, x_right_norm, dx_norm)` for row `r in [0..n_rows-1]`
        where `r=0` is bottom and `r=n_rows-1` is top, and `x_norm in [0..1]` (0=left, 1=right).
        """
        dt = str(getattr(device_type, "value", device_type) or "umbrella").strip().lower()
        from .device_config import UmbrellaDeviceConfig, UmbrellaV1DeviceConfig, LeviwandDeviceConfig

        if dt == "umbrella_v1":
            n_rows = UmbrellaV1DeviceConfig.TOTAL_ROWS  # 25 visual rows
            max_cols = UmbrellaV1DeviceConfig.MAX_COLS  # 52
            dx_norm = 1.0 / float(max_cols - 1)
            ch_rows = UmbrellaV1DeviceConfig.CHANNEL_ACTIVE_ROWS
            mid_r = len(ch_rows) - 1
            spans = []
            for vis_r in range(n_rows):
                if vis_r == mid_r:
                    # Center hub row: 24 left + 4 hub gap + 24 right = 52 cols
                    n_act = ch_rows[0] * 2 + UmbrellaV1DeviceConfig.HUB_GAP_LEDS
                elif vis_r < mid_r:
                    n_act = ch_rows[mid_r - vis_r]
                else:
                    n_act = ch_rows[vis_r - mid_r]
                half_span = ((n_act - 1) * 0.5) * dx_norm
                spans.append((0.5 - half_span, 0.5 + half_span, dx_norm))
            return n_rows, max_cols, spans

        if dt == "leviwand":
            n_rows = LeviwandDeviceConfig.TOTAL_LEDS  # 58 vertical LEDs
            return n_rows, 1, [(0.0, 1.0, 1.0)] * n_rows

        if dt == "costume":
            n_rows = 32
            max_cols = 24
            dx_norm = 1.0 / float(max_cols - 1)
            return n_rows, max_cols, [(0.0, 1.0, dx_norm)] * n_rows

        # Default: Payung (33 rows, 1,352 LEDs, max 52 cols)
        row_counts = UmbrellaDeviceConfig.ROW_COUNTS
        n_rows = len(row_counts)
        max_cols = max(row_counts)
        spans = []
        for n_act in row_counts:
            width_ratio = float(n_act) / float(max_cols)
            x_left = (1.0 - width_ratio) * 0.5
            x_right = (1.0 + width_ratio) * 0.5
            dx_norm = (x_right - x_left) / float(max(1, n_act - 1))
            spans.append((x_left, x_right, dx_norm))
        return n_rows, max_cols, spans

    @staticmethod
    def _paint_row_edge_markers(img: np.ndarray, row_map: np.ndarray, row_spans, active_rows, is_1d_vertical: bool):
        """Marks exact first-LED (White) & last-LED (Yellow) of each active row using device's true per-row LED count."""
        h, w = img.shape[:2]
        if is_1d_vertical:
            n_rows = len(row_spans)
            if 0 in active_rows:
                img[row_map == 0, :, :] = (255, 255, 0)
            if (n_rows - 1) in active_rows:
                img[row_map == (n_rows - 1), :, :] = (255, 255, 255)
            return
        wf = float(max(1, w - 1))
        for r in active_rows:
            x_l, x_r, dx = row_spans[r]
            mask_y = (row_map == r)
            if not np.any(mask_y):
                continue
            half_px = max(1.0, 0.55 * dx * wf)
            cx_l = x_l * wf
            cx_r = x_r * wf
            lx0 = max(0, int(math.floor(cx_l - half_px)))
            lx1 = min(w, int(math.ceil(cx_l + half_px)) + 1)
            rx0 = max(0, int(math.floor(cx_r - half_px)))
            rx1 = min(w, int(math.ceil(cx_r + half_px)) + 1)
            img[mask_y, lx0:lx1, :] = (255, 255, 255)
            img[mask_y, rx0:rx1, :] = (255, 255, 0)

    @staticmethod
    def generate_calibrate_static(width=240, height=240, device_type: str = "umbrella", rows: int = 0) -> np.ndarray:
        """
        Static per-row LED Calibration Image (diam per baris):
        Automatically matches the target device's exact row count and per-row LED pixel count.
        Every LED row has a crisp alternating R/G/B stripe with exact first-LED=White & last-LED=Yellow.
        """
        h = max(2, int(height))
        w = max(2, int(width))
        n_rows, max_cols, row_spans = ProceduralGenerator._get_calibrate_geometry(device_type)
        if rows and int(rows) >= 2 and int(rows) != n_rows:
            n_rows = int(rows)
            row_spans = [(0.0, 1.0, 1.0 / max(1, max_cols - 1))] * n_rows

        py = np.arange(h, dtype=np.float32)
        row_map = np.clip(np.rint((1.0 - py / float(h - 1)) * float(n_rows - 1)).astype(np.int32), 0, n_rows - 1)
        palette = np.array([[255, 0, 0], [0, 255, 0], [0, 0, 255]], dtype=np.uint8)
        img = np.broadcast_to(palette[row_map % 3][:, None, :], (h, w, 3)).copy()
        ProceduralGenerator._paint_row_edge_markers(
            img, row_map, row_spans, range(n_rows), is_1d_vertical=(max_cols <= 1)
        )
        return img

    @staticmethod
    def generate_calibrate(
        width=240, height=240, rows: int = 0, speed: float = 1.0, t: float = 0.0, device_type: str = "umbrella"
    ) -> np.ndarray:
        """
        Animated LED Row & Wiring Calibration pattern matching exact device row & per-row pixel counts:
        - Phase 1 (0..50%): Single horizontal row sweep bottom->top (R/G/B cycle, exact first-LED=White, last-LED=Yellow)
        - Phase 2 (50..78%): All-rows alternating R/G/B horizontal stripes shifting 1 row per step
        - Phase 3 (78..100%): Exact 1-LED-column vertical white sweep left->right + cyan center row
        """
        h = max(2, int(height))
        w = max(2, int(width))
        n_rows, max_cols, row_spans = ProceduralGenerator._get_calibrate_geometry(device_type)
        if rows and int(rows) >= 2 and int(rows) != n_rows:
            n_rows = int(rows)
            row_spans = [(0.0, 1.0, 1.0 / max(1, max_cols - 1))] * n_rows

        img = np.zeros((h, w, 3), dtype=np.uint8)
        py = np.arange(h, dtype=np.float32)
        row_map = np.clip(np.rint((1.0 - py / float(h - 1)) * float(n_rows - 1)).astype(np.int32), 0, n_rows - 1)
        palette = np.array([[255, 0, 0], [0, 255, 0], [0, 0, 255]], dtype=np.uint8)
        u = ((float(t) * max(0.05, float(speed))) / 12.0) % 1.0
        is_1d = (max_cols <= 1)

        if u < 0.50:
            # Phase 1: Single-row scan bottom (row 0) -> top (row n_rows-1)
            active_row = int((u / 0.50) * n_rows) % n_rows
            mask_y = (row_map == active_row)
            img[mask_y, :, :] = palette[active_row % 3]
            ProceduralGenerator._paint_row_edge_markers(img, row_map, row_spans, (active_row,), is_1d_vertical=is_1d)
        elif u < 0.78:
            # Phase 2: All-rows alternating R / G / B horizontal stripes (scrolling 1 row per step)
            shift = int(((u - 0.50) / 0.28) * 16.0)
            img[:, :, :] = palette[(row_map + shift) % 3][:, None, :]
            ProceduralGenerator._paint_row_edge_markers(img, row_map, row_spans, range(n_rows), is_1d_vertical=is_1d)
        else:
            # Phase 3: Exact 1-LED-column vertical sweep left->right + cyan center reference row
            center_row = n_rows // 2
            img[row_map == center_row, :, :] = (0, 200, 255)
            prog = (u - 0.78) / 0.22
            if is_1d:
                active_r = int(prog * n_rows) % n_rows
                img[row_map == active_r, :, :] = (255, 255, 255)
            else:
                col_idx = int(prog * max_cols) % max_cols
                cx = int(round((col_idx / float(max(1, max_cols - 1))) * (w - 1)))
                half_bw = max(1, int(round(0.55 * (w - 1) / float(max(1, max_cols - 1)))))
                x0 = max(0, cx - half_bw)
                x1 = min(w, cx + half_bw + 1)
                img[:, x0:x1, :] = (255, 255, 255)

        return img


