"""
Device configurations for MixTrix Composer:
- LED Payung: 1.352 LEDs (33 Rows: P1=23 rows/990 LED, P2=10 rows/362 LED, 4.056 bytes/frame, 25 FPS)
- Leviwand: 58 LEDs Vertical POV Wand Array (174 bytes/slice, 25 FPS, Dual-Format 240 columns)
- Kostum LED: 320 LEDs Full-Body Dancer Suit (960 bytes/frame, 25 FPS, legs + waist + 2D torso grid + arms + visor)
"""

import math
from enum import Enum
from typing import List, Tuple
import numpy as np

class DeviceType(Enum):
    UMBRELLA = "umbrella"
    UMBRELLA_V1 = "umbrella_v1"
    LEVIWAND = "leviwand"
    COSTUME = "costume"


def is_umbrella_device(dev_type) -> bool:
    """Returns True for both default Payung (1,352 LED) and Payung V1 (1,832 LED) — shared Umbrella group."""
    return dev_type in (DeviceType.UMBRELLA, DeviceType.UMBRELLA_V1)

class UmbrellaDeviceConfig:
    NAME = "Payung"
    DEFAULT_TRACK_NAME = "Payung 1"
    FPS = 25
    TOTAL_ROWS = 33
    TOTAL_LEDS = 1352
    BYTES_PER_FRAME = TOTAL_LEDS * 3  # 4056 bytes

    # 33 baris: P1 = 23 baris (990 LED), P2 = 10 baris (362 LED)
    ROW_COUNTS: List[int] = [
        17, 21, 27, 33, 35, 37, 39, 41, 43, 45, 
        47, 49, 49, 51, 51, 51, 51, 51, 50, 51, 
        52, 50, 49, 47, 47, 45, 43, 40, 36, 34, 
        29, 23, 18
    ]

    @classmethod
    def get_led_positions(cls) -> List[Tuple[float, float, int, int, bool]]:
        """
        Returns list of (normalized_x, normalized_y, row_idx, col_idx, is_reversed)
        for all 1,352 LEDs in 33 rows center-aligned.
        normalized_x and normalized_y are in range [-1.0, 1.0].
        """
        positions = []
        max_cols = max(cls.ROW_COUNTS) # 52
        y_step = 2.0 / (cls.TOTAL_ROWS - 1)

        for row_idx, num_leds in enumerate(cls.ROW_COUNTS):
            # Row 0 is the wide bottom rim (-1.0), Row 32 is the narrow top apex (+1.0)
            y = -1.0 + row_idx * y_step  # bottom to top (-1.0 to +1.0, right-side up)
            # Center-aligned x positions
            if num_leds > 1:
                row_width_ratio = num_leds / max_cols
                x_step = (2.0 * row_width_ratio) / (num_leds - 1)
                x_start = -row_width_ratio
            else:
                x_step = 0
                x_start = 0

            # Zig-zag: even row (0, 2, ...) left-to-right; odd row (1, 3, ...) right-to-left
            is_odd = (row_idx % 2 == 1)
            cols = range(num_leds)
            if is_odd:
                cols = list(reversed(cols))

            for col in cols:
                x = x_start + col * x_step
                positions.append((x, y, row_idx, col, is_odd))

        return positions


class UmbrellaV1DeviceConfig:
    """
    LED Payung V1 Geometry (25 visual rows, 1,060 active LEDs + 48 dead turnaround LEDs = 1,108 physical LEDs):
    - P1 (GPIO 2, 554 physical LEDs, index 0..553):
      Row 1 (center-left, 24 active + 2 dead) goes center->left, then zig-zags DOWN to Row 13 (bottom 23 active, 0 dead).
    - P2 (GPIO 4, 554 physical LEDs, index 554..1107):
      Row 1 (center-right, 24 active + 2 dead) goes center->right, then zig-zags UP to Row 13 (top 23 active, 0 dead).
    - Center hub virtual gap = 4 LEDs between P1 Row 1 & P2 Row 1 (24 + 4 + 24 = 52 cols).
    """
    NAME = "Payung V1"
    DEFAULT_TRACK_NAME = "Payung V1 1"
    FPS = 25
    TOTAL_ROWS = 25
    NUM_P1 = 554
    NUM_P2 = 554
    TOTAL_LEDS = NUM_P1 + NUM_P2          # 1,108 physical LEDs
    ACTIVE_LEDS = 1060
    BYTES_PER_FRAME = TOTAL_LEDS * 3      # 3,324 bytes/frame
    HUB_GAP_LEDS = 4
    MAX_COLS = 52

    # 13 rows per channel (Row 1 = center half-row 24 active; Rows 2..12 = full + 2 dead; Row 13 = edge 23 active, 0 dead)
    CHANNEL_ACTIVE_ROWS: List[int] = [
        24, 52, 52, 51, 50, 49, 47, 44, 40, 37, 34, 27, 23,
    ]
    CHANNEL_DEAD_PER_ROW: List[int] = [2] * 12 + [0]

    _CACHED_POSITIONS = None
    _CACHED_DEAD_MASK = None

    @classmethod
    def get_led_positions(cls) -> List[Tuple[float, float, int, int, bool]]:
        """
        Returns list of (normalized_x, normalized_y, visual_row_idx, col_idx, is_reversed)
        for all 1,108 physical LEDs (P1 indices 0..553, P2 indices 554..1107).
        normalized_x and normalized_y are in [-1.0, 1.0] (y=-1 bottom, y=+1 top, x=-1 left, x=+1 right).
        """
        if cls._CACHED_POSITIONS is not None:
            return cls._CACHED_POSITIONS

        positions: List[Tuple[float, float, int, int, bool]] = []
        dead_flags: List[bool] = []
        dx = 2.0 / float(cls.MAX_COLS - 1)  # col 0 -> -1.0, col 51 -> +1.0
        max_r = max(1, len(cls.CHANNEL_ACTIVE_ROWS) - 1)  # 12

        # --- Channel P1 (indices 0..553): Center-Left -> zig-zag DOWN to Bottom ---
        for r_idx, n_act in enumerate(cls.CHANNEL_ACTIVE_ROWS):
            dead_cnt = int(cls.CHANNEL_DEAD_PER_ROW[r_idx])
            y = -float(r_idx) / float(max_r)  # r_idx=0 -> 0.0 (center), r_idx=12 -> -1.0 (bottom)
            vis_row = max_r - r_idx           # visual row 12 (center) down to 0 (bottom)
            if r_idx == 0:
                # Center-left 24 LEDs: physical direction center -> left
                row1_total = n_act * 2 + cls.HUB_GAP_LEDS
                x_row1_start = -((row1_total - 1) * 0.5) * dx
                for col in range(n_act - 1, -1, -1):
                    x = x_row1_start + col * dx
                    positions.append((x, y, vis_row, col, True))
                    dead_flags.append(False)
                for _ in range(dead_cnt):
                    positions.append((x_row1_start, y, vis_row, 0, True))
                    dead_flags.append(True)
            else:
                # r_idx=1 (Row 2) left->right, r_idx=2 (Row 3) right->left, ..., r_idx=12 (Row 13) right->left
                is_rev = (r_idx % 2 == 0)
                x_start = -((n_act - 1) * 0.5) * dx
                cols = list(range(n_act - 1, -1, -1)) if is_rev else list(range(n_act))
                last_x = x_start
                for col in cols:
                    x = x_start + col * dx
                    last_x = x
                    positions.append((x, y, vis_row, col, is_rev))
                    dead_flags.append(False)
                for _ in range(dead_cnt):
                    positions.append((last_x, y, vis_row, cols[-1], is_rev))
                    dead_flags.append(True)

        # --- Channel P2 (indices 554..1107): Center-Right -> zig-zag UP to Top ---
        for r_idx, n_act in enumerate(cls.CHANNEL_ACTIVE_ROWS):
            dead_cnt = int(cls.CHANNEL_DEAD_PER_ROW[r_idx])
            y = float(r_idx) / float(max_r)   # r_idx=0 -> 0.0 (center), r_idx=12 -> +1.0 (top)
            vis_row = max_r + r_idx           # visual row 12 (center) up to 24 (top)
            if r_idx == 0:
                # Center-right 24 LEDs: physical direction center -> right
                row1_total = n_act * 2 + cls.HUB_GAP_LEDS
                x_row1_start = -((row1_total - 1) * 0.5) * dx
                col_offset = n_act + cls.HUB_GAP_LEDS
                last_x_r1 = x_row1_start + (col_offset + n_act - 1) * dx
                for k in range(n_act):
                    col = col_offset + k
                    x = x_row1_start + col * dx
                    positions.append((x, y, vis_row, col, False))
                    dead_flags.append(False)
                for _ in range(dead_cnt):
                    positions.append((last_x_r1, y, vis_row, col_offset + n_act - 1, False))
                    dead_flags.append(True)
            else:
                # r_idx=1 (Row 2) right->left, r_idx=2 (Row 3) left->right, ..., r_idx=12 (Row 13) left->right
                is_rev = (r_idx % 2 == 1)
                x_start = -((n_act - 1) * 0.5) * dx
                cols = list(range(n_act - 1, -1, -1)) if is_rev else list(range(n_act))
                last_x = x_start
                for col in cols:
                    x = x_start + col * dx
                    last_x = x
                    positions.append((x, y, vis_row, col, is_rev))
                    dead_flags.append(False)
                for _ in range(dead_cnt):
                    positions.append((last_x, y, vis_row, cols[-1], is_rev))
                    dead_flags.append(True)

        cls._CACHED_POSITIONS = positions
        cls._CACHED_DEAD_MASK = np.array(dead_flags, dtype=bool)
        return positions

    @classmethod
    def get_dead_mask(cls) -> np.ndarray:
        """Returns boolean mask of length 1,108 where True marks the 48 physical turnaround dead LEDs."""
        if cls._CACHED_DEAD_MASK is None:
            cls.get_led_positions()
        return cls._CACHED_DEAD_MASK


class LeviwandDeviceConfig:
    NAME = "Leviwand"
    DEFAULT_TRACK_NAME = "Leviwand 1"
    FPS = 25
    TOTAL_LEDS = 58
    BYTES_PER_FRAME = TOTAL_LEDS * 3  # 174 bytes

    # Dual-Format POV specifications
    ORBIT_COLUMNS = 120
    SPIN_COLUMNS = 120
    DUAL_FORMAT_TOTAL_COLUMNS = 240  # 120 Orbit + 120 Spin 360

    @classmethod
    def get_led_positions(cls) -> List[Tuple[float, float, int]]:
        """
        Returns list of (normalized_x, normalized_y, led_index)
        for 58 LEDs in a vertical array, top (y=1.0) to bottom (y=-1.0).
        """
        positions = []
        y_step = 2.0 / (cls.TOTAL_LEDS - 1)
        for i in range(cls.TOTAL_LEDS):
            y = 1.0 - i * y_step
            positions.append((0.0, y, i))
        return positions


class CostumeDeviceConfig:
    """Full-body 320-LED Opsi C Techwear Dance Crew volumetric suit geometry (1.84m human scale)."""
    NAME = "Kostum"
    DEFAULT_TRACK_NAME = "Kostum 1"
    FPS = 25
    TOTAL_LEDS = 320
    BYTES_PER_FRAME = TOTAL_LEDS * 3  # 960 bytes
    PHYS_W = 0.98
    PHYS_H = 1.84
    PHYS_D = 0.34

    @staticmethod
    def _lerp_line(
        x0: float, y0: float, x1: float, y1: float, count: int
    ) -> List[Tuple[float, float]]:
        if count <= 1:
            return [(x0, y0)]
        out: List[Tuple[float, float]] = []
        for i in range(count):
            u = i / float(count - 1)
            out.append((x0 + (x1 - x0) * u, y0 + (y1 - y0) * u))
        return out

    @classmethod
    def _build_led_layout(cls) -> Tuple[List[Tuple[float, float, int]], List[float]]:
        """
        Builds synchronized 2D normalized positions `(nx, ny, idx)` and 3D depth `nd in [-1, 1]`
        where `-1.0` faces the audience (-Y) for Opsi C Techwear Dance Crew (320 LEDs).
        """
        pts: List[Tuple[float, float]] = []
        nds: List[float] = []

        def _add_pts(xy_list: List[Tuple[float, float]], depth_fn):
            for x, y in xy_list:
                pts.append((x, y))
                nds.append(float(depth_fn(x, y)))

        # 1. Left Cargo Pants Leg (48): outer seam (16) + inner seam (12) + 3 cargo leg bands (7+7+6=20)
        _add_pts(cls._lerp_line(-0.31, -0.95, -0.29, -0.12, 16), lambda x, y: -0.22)
        _add_pts(cls._lerp_line(-0.10, -0.14, -0.13, -0.95, 12), lambda x, y: -0.38)
        for y_b, cnt_b, x0_b, x1_b in ((-0.30, 7, -0.29, -0.11), (-0.54, 7, -0.30, -0.11), (-0.76, 6, -0.30, -0.12)):
            def _leg_l_d(x, y, cx=(x0_b + x1_b) * 0.5, hw=max(0.05, abs(x1_b - x0_b) * 0.5)):
                u = max(-1.0, min(1.0, (x - cx) / hw))
                return -0.84 * math.sqrt(max(0.08, 1.0 - 0.72 * u * u))
            _add_pts(cls._lerp_line(x0_b, y_b, x1_b, y_b, cnt_b), _leg_l_d)

        # 2. Right Cargo Pants Leg (48): inner seam (12) + outer seam (16) + 3 cargo leg bands (7+7+6=20)
        _add_pts(cls._lerp_line(0.13, -0.95, 0.10, -0.14, 12), lambda x, y: -0.38)
        _add_pts(cls._lerp_line(0.29, -0.12, 0.31, -0.95, 16), lambda x, y: -0.22)
        for y_b, cnt_b, x0_b, x1_b in ((-0.30, 7, 0.11, 0.29), (-0.54, 7, 0.11, 0.30), (-0.76, 6, 0.12, 0.30)):
            def _leg_r_d(x, y, cx=(x0_b + x1_b) * 0.5, hw=max(0.05, abs(x1_b - x0_b) * 0.5)):
                u = max(-1.0, min(1.0, (x - cx) / hw))
                return -0.84 * math.sqrt(max(0.08, 1.0 - 0.72 * u * u))
            _add_pts(cls._lerp_line(x0_b, y_b, x1_b, y_b, cnt_b), _leg_r_d)

        # 3. Glowing Hoodie Waist Hem Belt (20)
        _waist_d = lambda x, y: -0.82 * math.cos(max(-1.2, min(1.2, (x / 0.30) * 1.05)))
        _add_pts(cls._lerp_line(-0.29, -0.05, -0.03, -0.05, 10), _waist_d)
        _add_pts(cls._lerp_line(0.03, -0.05, 0.29, -0.05, 10), _waist_d)

        # 4. Hoodie Dual-Zipper + Twin Chest Equalizer Matrix (96):
        #    Dual center zipper (20) + Left EQ 6 cols (38) + Right EQ 6 cols (38)
        _chest_d = lambda x, y: -0.90 * math.cos(max(-1.1, min(1.1, (x / 0.33) * 0.90))) - max(0.0, (y - 0.15) * 0.08)
        _add_pts(cls._lerp_line(-0.025, -0.01, -0.025, 0.50, 10), _chest_d)
        _add_pts(cls._lerp_line(0.025, 0.50, 0.025, -0.01, 10), _chest_d)
        left_eq_cols = (
            (-0.270, 6), (-0.230, 7), (-0.190, 8), (-0.150, 6), (-0.110, 5), (-0.075, 6),
        )
        for col_idx, (cx_e, cnt_e) in enumerate(left_eq_cols):
            top_e = 0.13 + (cnt_e - 1) * 0.048
            if col_idx % 2 == 0:
                _add_pts(cls._lerp_line(cx_e, 0.13, cx_e, top_e, cnt_e), _chest_d)
            else:
                _add_pts(cls._lerp_line(cx_e, top_e, cx_e, 0.13, cnt_e), _chest_d)
        right_eq_cols = (
            (0.075, 6), (0.110, 5), (0.150, 6), (0.190, 8), (0.230, 7), (0.270, 6),
        )
        for col_idx, (cx_e, cnt_e) in enumerate(right_eq_cols):
            top_e = 0.13 + (cnt_e - 1) * 0.048
            if col_idx % 2 == 0:
                _add_pts(cls._lerp_line(cx_e, 0.13, cx_e, top_e, cnt_e), _chest_d)
            else:
                _add_pts(cls._lerp_line(cx_e, top_e, cx_e, 0.13, cnt_e), _chest_d)

        # 5. Left Hoodie Sleeve Stripes + Cuff (38, strictly nx <= -0.34)
        _add_pts(cls._lerp_line(-0.34, 0.50, -0.77, 0.02, 16), lambda x, y: -0.06 - (1.0 - max(0.0, min(1.0, (y - 0.02) / 0.48))) * 0.58)
        _add_pts(cls._lerp_line(-0.73, -0.03, -0.35, 0.41, 14), lambda x, y: -0.26 - (1.0 - max(0.0, min(1.0, (y + 0.03) / 0.44))) * 0.52)
        _add_pts(cls._lerp_line(-0.78, 0.01, -0.71, -0.04, 8), lambda x, y: -0.66)

        # 6. Right Hoodie Sleeve Stripes + Cuff (38, strictly nx >= +0.34)
        _add_pts(cls._lerp_line(0.34, 0.50, 0.77, 0.02, 16), lambda x, y: -0.06 - (1.0 - max(0.0, min(1.0, (y - 0.02) / 0.48))) * 0.58)
        _add_pts(cls._lerp_line(0.73, -0.03, 0.35, 0.41, 14), lambda x, y: -0.26 - (1.0 - max(0.0, min(1.0, (y + 0.03) / 0.44))) * 0.52)
        _add_pts(cls._lerp_line(0.71, -0.04, 0.78, 0.01, 8), lambda x, y: -0.66)

        # 7. 3D Sculpted Neon Hood Rim (20) + Cyber Mask Goggle Visor (12) = 32 LEDs (all ny >= 0.58)
        for i in range(20):
            ang = math.pi * (-0.35 + (1.70 * i) / 19.0)
            hx = 0.20 * math.cos(ang)
            hy = max(0.58, 0.77 + 0.19 * math.sin(ang))
            hd = -0.82 + 0.22 * max(0.0, math.sin(ang))
            pts.append((hx, hy))
            nds.append(hd)
        for vx, _vy in cls._lerp_line(-0.13, 0.79, 0.13, 0.79, 12):
            u_v = vx / 0.13
            vy = 0.79 - 0.02 * (1.0 - u_v * u_v)
            pts.append((vx, vy))
            nds.append(-0.56 - 0.08 * (1.0 - u_v * u_v))

        pos_list = [(nx, ny, idx) for idx, (nx, ny) in enumerate(pts[:cls.TOTAL_LEDS])]
        return pos_list, nds[:cls.TOTAL_LEDS]

    @classmethod
    def get_led_positions(cls) -> List[Tuple[float, float, int]]:
        """Returns 320 `(nx, ny, led_index)` positions for Opsi C Techwear Dance Crew."""
        pos_list, _ = cls._build_led_layout()
        return pos_list

    @classmethod
    def get_led_3d_depth(cls) -> List[float]:
        """Returns 320 normalized depth offsets `nd in [-1, 1]` (`-1` = front facing audience)."""
        _, nds = cls._build_led_layout()
        return nds

    @classmethod
    def get_silhouette_polygon(cls) -> List[Tuple[float, float]]:
        """28-point Opsi C Techwear Hoodie + Baggy Cargo Pants + Boots outline `(nx, ny)`."""
        return [
            (-0.14, 0.99), (0.14, 0.99), (0.24, 0.91), (0.25, 0.72),
            (0.19, 0.59), (0.41, 0.53), (0.58, 0.30), (0.81, 0.02),
            (0.68, -0.07), (0.37, 0.31), (0.33, -0.06), (0.35, -0.38),
            (0.37, -0.52), (0.34, -0.78), (0.35, -0.99), (0.11, -0.99),
            (0.08, -0.55), (0.04, -0.14), (-0.04, -0.14), (-0.08, -0.55),
            (-0.11, -0.99), (-0.35, -0.99), (-0.34, -0.78), (-0.37, -0.52),
            (-0.35, -0.38), (-0.33, -0.06), (-0.37, 0.31), (-0.68, -0.07),
            (-0.81, 0.02), (-0.58, 0.30), (-0.41, 0.53), (-0.19, 0.59),
            (-0.25, 0.72), (-0.24, 0.91),
        ]

    @classmethod
    def get_volumetric_3d_mesh(cls) -> Tuple[np.ndarray, List[Tuple[Tuple[int, ...], str, Tuple[float, float, float]]]]:
        """
        Builds a closed faceted 3D volumetric Techwear Dancer mesh in meters:
        `x` in `[-0.49, +0.49]`, `y` in `[-0.18, +0.18]` (`-y` faces audience), `z` in `[0.0, 1.84]`.
        Returns `(verts_float32, faces)` where each face is `(vert_indices, role, normal_xyz)`.
        """
        verts: List[Tuple[float, float, float]] = []
        faces: List[Tuple[Tuple[int, ...], str, Tuple[float, float, float]]] = []

        def _add_tube(rings: List[Tuple[float, float, float, float, float]], segs: int, role: str, cap_end: bool = True):
            ring_starts: List[int] = []
            for cx, cy, cz, rx, ry in rings:
                start_idx = len(verts)
                ring_starts.append(start_idx)
                for k in range(segs):
                    ang = (2.0 * math.pi * k) / float(segs)
                    verts.append((cx + rx * math.cos(ang), cy + ry * math.sin(ang), cz))
            for r_i in range(len(ring_starts) - 1):
                s0 = ring_starts[r_i]
                s1 = ring_starts[r_i + 1]
                for k in range(segs):
                    kn = (k + 1) % segs
                    quad = (s0 + k, s0 + kn, s1 + kn, s1 + k)
                    p0 = verts[quad[0]]
                    p1 = verts[quad[1]]
                    p3 = verts[quad[3]]
                    ux, uy, uz = p1[0] - p0[0], p1[1] - p0[1], p1[2] - p0[2]
                    vx, vy, vz = p3[0] - p0[0], p3[1] - p0[1], p3[2] - p0[2]
                    nx = uy * vz - uz * vy
                    ny = uz * vx - ux * vz
                    nz = ux * vy - uy * vx
                    nlen = math.sqrt(nx * nx + ny * ny + nz * nz) or 1.0
                    faces.append((quad, role, (nx / nlen, ny / nlen, nz / nlen)))
            if cap_end and ring_starts:
                s_top = ring_starts[-1]
                faces.append((tuple(s_top + k for k in range(segs)), role, (0.0, 0.0, 1.0)))

        # Left & Right Boots + Baggy Cargo Pants Legs
        for sign in (-1.0, 1.0):
            # Boot base -> ankle cuff (6-gon)
            _add_tube([
                (sign * 0.145, -0.025, 0.00, 0.068, 0.105),
                (sign * 0.140, -0.018, 0.14, 0.064, 0.075),
            ], 6, "boot", cap_end=False)
            # Cargo pants shin -> cargo knee -> hip (8-gon)
            _add_tube([
                (sign * 0.140, -0.015, 0.14, 0.066, 0.072),
                (sign * 0.135, -0.010, 0.50, 0.082, 0.088),
                (sign * 0.125, -0.005, 0.72, 0.084, 0.090),
                (sign * 0.115, 0.000, 0.88, 0.086, 0.095),
            ], 8, "fabric", cap_end=False)

        # Techwear Hoodie Torso (waist hem -> mid chest -> broad shoulders -> collar)
        _add_tube([
            (0.0, 0.00, 0.86, 0.185, 0.115),
            (0.0, -0.01, 1.15, 0.205, 0.132),
            (0.0, 0.00, 1.41, 0.225, 0.130),
            (0.0, 0.00, 1.50, 0.125, 0.105),
        ], 8, "fabric", cap_end=True)

        # Left & Right Hoodie Sleeves (shoulder -> elbow -> forward cuffed wrist)
        for sign in (-1.0, 1.0):
            _add_tube([
                (sign * 0.215, 0.00, 1.40, 0.068, 0.072),
                (sign * 0.355, -0.045, 1.16, 0.062, 0.066),
                (sign * 0.455, -0.105, 0.92, 0.050, 0.054),
            ], 6, "fabric", cap_end=True)

        # 3D Sculpted Hood Outer Shell + Recessed Dark Mask/Visor Shield
        _add_tube([
            (0.0, 0.00, 1.48, 0.125, 0.120),
            (0.0, 0.005, 1.64, 0.135, 0.148),
            (0.0, 0.010, 1.77, 0.115, 0.132),
            (0.0, 0.020, 1.84, 0.065, 0.075),
        ], 8, "fabric", cap_end=True)

        # Front dark recessed hood interior & cyber goggle visor plate (-Y facing audience)
        hi0 = len(verts)
        verts.extend([
            (-0.082, -0.108, 1.54),
            (0.082, -0.108, 1.54),
            (0.092, -0.115, 1.73),
            (-0.092, -0.115, 1.73),
        ])
        faces.append(((hi0, hi0 + 1, hi0 + 2, hi0 + 3), "hood_inner", (0.0, -1.0, 0.0)))

        vi0 = len(verts)
        verts.extend([
            (-0.078, -0.118, 1.63),
            (0.078, -0.118, 1.63),
            (0.084, -0.122, 1.69),
            (-0.084, -0.122, 1.69),
        ])
        faces.append(((vi0, vi0 + 1, vi0 + 2, vi0 + 3), "visor", (0.0, -1.0, 0.0)))

        return np.array(verts, dtype=np.float32), faces
