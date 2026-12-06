"""
MixTrix Composer Studio Pro — Full HD (1920x1080) English Video Tutorial Generator.
Captures the real live MixTrix Composer UI invisibly (WA_DontShowOnScreen), drives real
actions across 10 comprehensive chapters with live feature previews for every explanation:
- MixTrix Logo & Header on Opening and Closing ("Create | Synchronize | Perform")
- Umbrella V1 & LED Costume only (zero LED/row counts, zero Calibrate, zero Leviwand)
- Pink/Magenta Render Range explanation
- Animated Drag & Drop + Select All Vertical Duplicate
- Dynamic Inspector tab switching (Clip, Color/FX, 3D Pos, Master) with live LED previews
- 3D Stage Blocking + Stage Teleprompter (F10)
- 3D Drone Showreel Export
- Hardware Devices Manager showcase (Battery, Temp, Memory, Sync CH/Role, WiFi, Identify, OTA)
- Upload Dialog: BOTH Single Controller AND Batch Render / Batch USB Routing
- Optional Canvas Pro Add-On (Contact Admin, no pricing) featuring Stacked 2-Tier blocking
  with MixTrix Header / Logo animation clearly visible across the stacked umbrellas in 2D & 3D!

Output preview: MixTrix_Composer_Tutorial_Preview.mp4
"""

import asyncio
import math
import os
import shutil
import subprocess
import sys
import tempfile
import time
import wave
from typing import Any, Dict, List, Optional, Tuple

import cv2
import edge_tts
import numpy as np

BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if BASE_DIR not in sys.path:
    sys.path.insert(0, BASE_DIR)

from PySide6.QtCore import QPoint, QPointF, QRectF, Qt
from PySide6.QtGui import (
    QColor,
    QFont,
    QImage,
    QLinearGradient,
    QPainter,
    QPainterPath,
    QPen,
    QPolygonF,
    QRadialGradient,
)
from PySide6.QtWidgets import (
    QApplication,
    QCheckBox,
    QComboBox,
    QFrame,
    QGridLayout,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QVBoxLayout,
)

VOICE_NAME = "en-US-AndrewMultilingualNeural"
SAMPLE_RATE = 44100
FPS = 25
VID_W, VID_H = 1920, 1080


def resolve_ffmpeg() -> str:
    ff = shutil.which("ffmpeg")
    if ff:
        return ff
    import imageio_ffmpeg
    return imageio_ffmpeg.get_ffmpeg_exe()


def load_rgba_image(rel_path: str) -> Optional[QImage]:
    p = os.path.join(BASE_DIR, rel_path)
    if not os.path.exists(p):
        return None
    q = QImage(p)
    if q.isNull():
        return None
    q = q.convertToFormat(QImage.Format.Format_ARGB32_Premultiplied)
    q.setDevicePixelRatio(1.0)
    return q


async def _synth_all_segments(texts: List[str], out_paths: List[str]):
    # Lock 100% strictly to VOICE_NAME (en-US-AndrewMultilingualNeural) so VO timbre never changes!
    for idx, (txt, path) in enumerate(zip(texts, out_paths)):
        clean_txt = txt.replace("—", ", ").replace("•", ", ").replace("|", ", ")
        ok = False
        for attempt in range(6):
            try:
                if os.path.exists(path):
                    try:
                        os.remove(path)
                    except OSError:
                        pass
                comm = edge_tts.Communicate(clean_txt, VOICE_NAME, rate="+2%")
                await asyncio.wait_for(comm.save(path), timeout=22.0)
                if os.path.exists(path) and os.path.getsize(path) > 512:
                    ok = True
                    break
            except Exception:
                await asyncio.sleep(0.8 * (attempt + 1))
        if not ok:
            raise RuntimeError(f"Failed to synthesize segment {idx} with {VOICE_NAME}: {clean_txt}")
        await asyncio.sleep(0.18)


def decode_audio_to_stereo_f32(ff_exe: str, path: str, sr: int = SAMPLE_RATE) -> np.ndarray:
    cmd = [
        ff_exe, "-v", "error", "-i", path,
        "-f", "f32le", "-acodec", "pcm_f32le", "-ac", "2", "-ar", str(sr), "pipe:1",
    ]
    cflags = subprocess.CREATE_NO_WINDOW if sys.platform == "win32" else 0
    raw = subprocess.check_output(cmd, creationflags=cflags)
    arr = np.frombuffer(raw, dtype=np.float32).reshape(-1, 2).copy()
    env = np.max(np.abs(arr), axis=1)
    nz = np.flatnonzero(env > 0.006)
    if len(nz) > 100:
        i0 = max(0, int(nz[0]) - int(0.05 * sr))
        i1 = min(len(arr), int(nz[-1]) + int(0.10 * sr))
        arr = arr[i0:i1]
    return arr


def synthesize_ambient_bgm(total_samples: int, sr: int = SAMPLE_RATE) -> np.ndarray:
    """Generates a warm stereo chill-electronic tutorial backsound at 44.1kHz."""
    out_l = np.zeros(total_samples, dtype=np.float32)
    out_r = np.zeros(total_samples, dtype=np.float32)

    chords = [
        (110.00, [220.00, 261.63, 329.63, 392.00, 493.88]),  # Am9
        (87.31,  [174.61, 220.00, 261.63, 329.63, 392.00]),  # Fmaj7
        (130.81, [261.63, 329.63, 392.00, 493.88, 587.33]),  # Cmaj7/9
        (98.00,  [196.00, 246.94, 293.66, 329.63, 392.00]),  # G6
    ]
    chord_dur = 6.0
    chord_samples = int(chord_dur * sr)
    xfade = int(0.45 * sr)

    idx = 0
    c_i = 0
    while idx < total_samples:
        end_i = min(total_samples, idx + chord_samples)
        seg_len = end_i - idx
        ts = np.arange(seg_len, dtype=np.float32) / float(sr)
        bass_f, notes = chords[c_i % len(chords)]

        bpm_hz = 112.0 / 60.0
        pulse = 0.72 + 0.28 * np.sin(2.0 * np.pi * bpm_hz * ts - np.pi * 0.5)
        sub = 0.32 * np.sin(2.0 * np.pi * bass_f * ts) * pulse

        pad_l = sub.copy()
        pad_r = sub.copy()
        for n_idx, nf in enumerate(notes):
            det_l = nf * (1.0 - 0.0018 * (n_idx % 2 + 1))
            det_r = nf * (1.0 + 0.0018 * (n_idx % 2 + 1))
            amp = 0.12 / (1.0 + 0.18 * n_idx)
            pad_l += amp * np.sin(2.0 * np.pi * det_l * ts + n_idx * 0.7)
            pad_r += amp * np.sin(2.0 * np.pi * det_r * ts + n_idx * 1.1)

        step_sec = 60.0 / 112.0 / 2.0
        n_steps = int(math.ceil((seg_len / sr) / step_sec))
        for st_i in range(n_steps):
            s0 = int(st_i * step_sec * sr)
            if s0 >= seg_len:
                break
            s1 = min(seg_len, s0 + int(step_sec * 1.6 * sr))
            ta = np.arange(s1 - s0, dtype=np.float32) / float(sr)
            arp_f = notes[(st_i * 2) % len(notes)] * 2.0
            env_a = np.exp(-ta * 6.5) * 0.075
            tone = np.sin(2.0 * np.pi * arp_f * ta) * env_a
            pan = 0.35 + 0.30 * ((st_i % 3) / 2.0)
            pad_l[s0:s1] += tone * pan
            pad_r[s0:s1] += tone * (1.0 - pan)

        env_c = np.ones(seg_len, dtype=np.float32)
        fl = min(xfade, seg_len // 3)
        if fl > 8:
            env_c[:fl] *= np.linspace(0.0, 1.0, fl, dtype=np.float32)
            env_c[-fl:] *= np.linspace(1.0, 0.0, fl, dtype=np.float32)

        out_l[idx:end_i] += pad_l * env_c
        out_r[idx:end_i] += pad_r * env_c
        idx += chord_samples - fl
        c_i += 1

    bgm = np.stack([out_l, out_r], axis=1)
    peak = float(np.max(np.abs(bgm))) or 1.0
    return (bgm / peak).astype(np.float32)


def build_render_showreel_preview_dialog(parent=None) -> QFrame:
    dlg = QFrame(parent)
    dlg.setFixedSize(500, 355)
    dlg.setObjectName("tutRenderPreview")
    dlg.setStyleSheet("""
        QFrame#tutRenderPreview { background-color: #0b101c; border: 2px solid #38bdf8; border-radius: 14px; }
        QFrame#renderCard { background-color: #111829; border: 1px solid #223252; border-radius: 9px; }
        QLabel { color: #cbd5e1; font-size: 11.5px; background: transparent; }
        QLabel#secTitle { color: #38bdf8; font-size: 10.5px; font-weight: 700; letter-spacing: 0.6px; }
        QComboBox { background: #162036; color: #ffffff; border: 1px solid #2c4066; border-radius: 6px; padding: 6px 10px; font-size: 11px; }
        QCheckBox { color: #e2e8f0; font-size: 11px; spacing: 8px; }
        QPushButton { background: #182338; color: #ffffff; border: 1px solid #2c3e60; border-radius: 6px; padding: 7px 18px; font-weight: bold; }
    """)
    ol = QVBoxLayout(dlg)
    ol.setSpacing(12)
    ol.setContentsMargins(18, 16, 18, 16)

    hdr_row = QHBoxLayout()
    lbl_hdr = QLabel("<b>Render 3D Showreel (.mp4 + Audio)</b>")
    lbl_hdr.setStyleSheet("font-size: 14px; color: #f8fafc;")
    hdr_row.addWidget(lbl_hdr)
    hdr_row.addStretch()
    lbl_badge = QLabel("⚡ Turbo Fast Render")
    lbl_badge.setStyleSheet(
        "background: #0d2b3e; color: #38bdf8; border: 1px solid #0284c7; "
        "border-radius: 10px; padding: 2px 9px; font-size: 10px; font-weight: 700;"
    )
    hdr_row.addWidget(lbl_badge)
    ol.addLayout(hdr_row)

    card_vid = QFrame(dlg)
    card_vid.setObjectName("renderCard")
    gv = QGridLayout(card_vid)
    gv.setContentsMargins(12, 10, 12, 12)
    gv.setHorizontalSpacing(10)
    gv.setVerticalSpacing(9)
    lbl_s1 = QLabel("VIDEO FORMAT & VIRTUAL DRONE CAMERA")
    lbl_s1.setObjectName("secTitle")
    gv.addWidget(lbl_s1, 0, 0, 1, 2)

    gv.addWidget(QLabel("Format & Resolution:"), 1, 0)
    cmb_res = QComboBox(card_vid)
    cmb_res.addItem("9:16 Reels / TikTok Full HD (1080 × 1920)")
    cmb_res.addItem("16:9 Full HD 1080p Cinema (1920 × 1080)")
    gv.addWidget(cmb_res, 1, 1)

    gv.addWidget(QLabel("3D Drone Camera:"), 2, 0)
    cmb_cam = QComboBox(card_vid)
    cmb_cam.addItem("Virtual Drone — Auto Director (Orbit → Crane → Zoom)")
    gv.addWidget(cmb_cam, 2, 1)
    gv.setColumnStretch(1, 1)
    ol.addWidget(card_vid)

    card_ov = QFrame(dlg)
    card_ov.setObjectName("renderCard")
    ov_lay = QVBoxLayout(card_ov)
    ov_lay.setContentsMargins(12, 10, 12, 12)
    ov_lay.setSpacing(7)
    lbl_s2 = QLabel("OVERLAY & CLIENT BRANDING")
    lbl_s2.setObjectName("secTitle")
    ov_lay.addWidget(lbl_s2)
    c1 = QCheckBox("Cinema Opening Slate (2s Title Intro + 2.39:1 Bars)", card_ov)
    c1.setChecked(True)
    c2 = QCheckBox("Show Umbrella / Unit Names (Labels)", card_ov)
    c3 = QCheckBox("Show Title Watermark & Timecode", card_ov)
    c3.setChecked(True)
    ov_lay.addWidget(c1)
    ov_lay.addWidget(c2)
    ov_lay.addWidget(c3)
    ol.addWidget(card_ov)

    btn_row = QHBoxLayout()
    btn_row.addStretch()
    b_cancel = QPushButton("Cancel", dlg)
    b_ok = QPushButton("Render Showreel...", dlg)
    b_ok.setStyleSheet(
        "background: qlineargradient(x1:0,y1:0,x2:1,y2:0,stop:0 #00b8ff,stop:1 #7c4dff); "
        "border: 1px solid #38f6ff; color: #fff; border-radius: 6px; padding: 7px 20px; font-weight: bold;"
    )
    btn_row.addWidget(b_cancel)
    btn_row.addWidget(b_ok)
    ol.addLayout(btn_row)
    return dlg


def normalize_grabbed_qimage(pm) -> QImage:
    dpr = max(1.0, float(pm.devicePixelRatio()))
    q = pm.toImage().convertToFormat(QImage.Format.Format_RGB888)
    q.setDevicePixelRatio(1.0)
    if dpr > 1.01:
        q = q.scaled(
            int(round(q.width() / dpr)),
            int(round(q.height() / dpr)),
            Qt.AspectRatioMode.IgnoreAspectRatio,
            Qt.TransformationMode.SmoothTransformation,
        )
        q.setDevicePixelRatio(1.0)
    return q


def grab_widget_1080p(widget) -> QImage:
    qimg = widget.grab().toImage().convertToFormat(QImage.Format.Format_RGB888)
    qimg.setDevicePixelRatio(1.0)
    if qimg.width() != VID_W or qimg.height() != VID_H:
        qimg = qimg.scaled(VID_W, VID_H, Qt.AspectRatioMode.IgnoreAspectRatio, Qt.TransformationMode.SmoothTransformation)
        qimg.setDevicePixelRatio(1.0)
    return qimg


def draw_cursor(p: QPainter, x: float, y: float, click_pulse: float = 0.0):
    p.save()
    if click_pulse > 0.01:
        rad = 10.0 + 28.0 * click_pulse
        alpha = int(220 * (1.0 - click_pulse))
        p.setPen(QPen(QColor(56, 189, 248, alpha), 2.8))
        p.setBrush(Qt.BrushStyle.NoBrush)
        p.drawEllipse(QPointF(x, y), rad, rad)

    p.setPen(Qt.PenStyle.NoPen)
    p.setBrush(QColor(0, 229, 255, 55))
    p.drawEllipse(QPointF(x + 4, y + 6), 16.0, 16.0)

    poly = QPolygonF([
        QPointF(x, y),
        QPointF(x, y + 26.0),
        QPointF(x + 7.2, y + 20.2),
        QPointF(x + 12.2, y + 30.0),
        QPointF(x + 16.2, y + 28.0),
        QPointF(x + 11.2, y + 18.2),
        QPointF(x + 19.5, y + 18.2),
    ])
    p.setPen(QPen(QColor("#050811"), 2.4, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap, Qt.PenJoinStyle.RoundJoin))
    p.setBrush(QColor("#ffffff"))
    p.drawPolygon(poly)
    p.restore()


def draw_floating_drag_card(p: QPainter, x: float, y: float, title: str, preview_img: Optional[QImage], label_badge: str = "DRAG & DROP"):
    p.save()
    cw, ch = 128.0, 108.0
    card_r = QRectF(x - cw * 0.45, y - ch * 0.35, cw, ch)
    p.setPen(Qt.PenStyle.NoPen)
    p.setBrush(QColor(0, 0, 0, 130))
    p.drawRoundedRect(card_r.translated(5, 7), 10, 10)

    p.setPen(QPen(QColor("#38bdf8"), 2.2))
    p.setBrush(QColor(15, 23, 42, 242))
    p.drawRoundedRect(card_r, 10, 10)

    if preview_img is not None and not preview_img.isNull():
        thumb_r = QRectF(card_r.left() + 8, card_r.top() + 8, cw - 16, 62)
        p.drawImage(thumb_r, preview_img)

    p.setFont(QFont("Inter", 9, QFont.Weight.Bold))
    p.setPen(QColor("#f8fafc"))
    p.drawText(QRectF(card_r.left() + 6, card_r.bottom() - 34, cw - 12, 18), Qt.AlignmentFlag.AlignCenter, title)

    p.setFont(QFont("Inter", 7, QFont.Weight.ExtraBold))
    p.setPen(QColor("#38bdf8"))
    p.drawText(QRectF(card_r.left() + 6, card_r.bottom() - 16, cw - 12, 14), Qt.AlignmentFlag.AlignCenter, label_badge)
    p.restore()


def draw_vertical_dup_ghosts(p: QPainter, x: float, y: float, w: float, lane_ys: List[float], clip_h: float = 54.0):
    p.save()
    for idx, ly in enumerate(lane_ys):
        gx = x + idx * 14.0
        gr = QRectF(gx, ly, w, clip_h)
        p.setPen(QPen(QColor(56, 189, 248, 235), 2.0, Qt.PenStyle.DashLine))
        p.setBrush(QColor(6, 182, 212, 68))
        p.drawRoundedRect(gr, 7, 7)
        p.setFont(QFont("Inter", 9, QFont.Weight.Bold))
        p.setPen(QColor("#e0f2fe"))
        p.drawText(gr.adjusted(10, 0, -8, 0), Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignLeft, "[DUPLICATE] Synced Clip")
    p.restore()


def draw_device_dropdown_popup(p: QPainter, x: float, y: float, highlight_idx: int = 0):
    p.save()
    pw, ph = 220.0, 82.0
    pr = QRectF(x, y, pw, ph)
    p.setPen(Qt.PenStyle.NoPen)
    p.setBrush(QColor(0, 0, 0, 145))
    p.drawRoundedRect(pr.translated(4, 6), 10, 10)

    p.setPen(QPen(QColor("#38bdf8"), 1.6))
    p.setBrush(QColor("#0d1526"))
    p.drawRoundedRect(pr, 9, 9)

    items = ["Umbrella V1", "LED Costume"]
    p.setFont(QFont("Inter", 10, QFont.Weight.Bold))
    for i, label in enumerate(items):
        ir = QRectF(pr.left() + 6, pr.top() + 7 + i * 34, pw - 12, 30)
        if i == highlight_idx:
            p.setPen(QPen(QColor("#38bdf8"), 1.2))
            p.setBrush(QColor(14, 165, 233, 55))
            p.drawRoundedRect(ir, 6, 6)
            p.setPen(QColor("#ffffff"))
        else:
            p.setPen(QColor("#cbd5e1"))
        p.drawText(ir.adjusted(12, 0, -8, 0), Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignLeft, label)
    p.restore()


def draw_spotlight_and_hud(
    frame_img: QImage,
    chapter_num: int,
    total_chapters: int,
    chapter_title: str,
    subtitle: str,
    spotlight_rect: Optional[Tuple[int, int, int, int]],
    callout_label: str,
    cursor_xy: Tuple[float, float],
    click_pulse: float,
    global_prog: float,
    t_sec: float,
    is_pro_badge: bool = False,
):
    p = QPainter(frame_img)
    p.setRenderHint(QPainter.RenderHint.Antialiasing, True)

    if spotlight_rect is not None:
        sx, sy, sw, sh = spotlight_rect
        sr = QRectF(sx, sy, sw, sh)
        outer = QPainterPath()
        outer.addRect(QRectF(0, 0, VID_W, VID_H))
        inner = QPainterPath()
        inner.addRoundedRect(sr.adjusted(-4, -4, 4, 4), 10, 10)
        mask_path = outer.subtracted(inner)
        p.fillPath(mask_path, QColor(4, 7, 15, 115))

        pulse = 0.65 + 0.35 * math.sin(t_sec * 4.5)
        edge_col = QColor("#e879f9") if is_pro_badge else QColor("#38bdf8")
        glow_c = QColor(edge_col.red(), edge_col.green(), edge_col.blue(), int(95 * pulse))
        p.setPen(QPen(glow_c, 6.0))
        p.setBrush(Qt.BrushStyle.NoBrush)
        p.drawRoundedRect(sr.adjusted(-5, -5, 5, 5), 11, 11)

        p.setPen(QPen(edge_col, 2.2))
        p.drawRoundedRect(sr.adjusted(-2, -2, 2, 2), 9, 9)

        if callout_label:
            f_tag = QFont("Inter", 11, QFont.Weight.ExtraBold)
            p.setFont(f_tag)
            fm = p.fontMetrics()
            tw = fm.horizontalAdvance(callout_label) + 26
            th = 28
            tx = max(16.0, min(float(VID_W - tw - 16), float(sx)))
            ty = float(sy - th - 8) if sy >= 48 else float(sy + sh + 8)
            tag_r = QRectF(tx, ty, tw, th)
            grad = QLinearGradient(tag_r.topLeft(), tag_r.topRight())
            if is_pro_badge:
                grad.setColorAt(0.0, QColor("#9333ea"))
                grad.setColorAt(1.0, QColor("#ec4899"))
                p.setPen(QPen(QColor("#f5d0fe"), 1.2))
            else:
                grad.setColorAt(0.0, QColor("#0284c7"))
                grad.setColorAt(1.0, QColor("#7c3aed"))
                p.setPen(QPen(QColor("#7dd3fc"), 1.2))
            p.setBrush(grad)
            p.drawRoundedRect(tag_r, 8, 8)
            p.setPen(QColor("#ffffff"))
            p.drawText(tag_r, Qt.AlignmentFlag.AlignCenter, callout_label)

    # Top-Right Chapter Pill Badge
    chap_str = f"CHAPTER {chapter_num}/{total_chapters}  •  {chapter_title.upper()}"
    f_ch = QFont("Inter", 10, QFont.Weight.Bold)
    f_ch.setLetterSpacing(QFont.SpacingType.AbsoluteSpacing, 0.8)
    p.setFont(f_ch)
    cw_p = p.fontMetrics().horizontalAdvance(chap_str) + 32
    ch_r = QRectF(VID_W - cw_p - 24, 12, cw_p, 30)
    p.setPen(QPen(QColor(232, 121, 249, 200) if is_pro_badge else QColor(56, 189, 248, 180), 1.3))
    p.setBrush(QColor(9, 14, 28, 228))
    p.drawRoundedRect(ch_r, 15, 15)
    p.setPen(QColor("#f5d0fe") if is_pro_badge else QColor("#e0f2fe"))
    p.drawText(ch_r, Qt.AlignmentFlag.AlignCenter, chap_str)

    # Animated Cursor
    draw_cursor(p, cursor_xy[0], cursor_xy[1], click_pulse)

    # Sleek Single-Line Semi-Transparent Subtitle Pill (Timeline stays visible behind it!)
    if subtitle:
        f_sub = QFont("Inter", 14, QFont.Weight.DemiBold)
        p.setFont(f_sub)
        fm_s = p.fontMetrics()
        sub_w = min(1620, max(300, fm_s.horizontalAdvance(subtitle) + 46))
        sub_h = 38
        sub_r = QRectF((VID_W - sub_w) * 0.5, VID_H - sub_h - 18, sub_w, sub_h)
        p.setPen(QPen(QColor(56, 189, 248, 95), 1.1))
        p.setBrush(QColor(6, 10, 22, 132))
        p.drawRoundedRect(sub_r, 19, 19)
        # Subtle text drop-shadow so white single-line caption stays crisp over transparent bg
        p.setPen(QColor(0, 0, 0, 200))
        p.drawText(sub_r.translated(0.0, 1.2), Qt.AlignmentFlag.AlignCenter, subtitle)
        p.setPen(QColor("#f8fafc"))
        p.drawText(sub_r, Qt.AlignmentFlag.AlignCenter, subtitle)

    # Bottom 4px Cyan-Magenta Tutorial Progress Strip
    p.setPen(Qt.PenStyle.NoPen)
    p.setBrush(QColor(15, 23, 42, 190))
    p.drawRect(0, VID_H - 4, VID_W, 4)
    prog_grad = QLinearGradient(0, 0, VID_W, 0)
    prog_grad.setColorAt(0.0, QColor("#06b6d4"))
    prog_grad.setColorAt(0.5, QColor("#8b5cf6"))
    prog_grad.setColorAt(1.0, QColor("#ec4899"))
    p.setBrush(prog_grad)
    p.drawRect(0, VID_H - 4, int(round(VID_W * max(0.0, min(1.0, global_prog)))), 4)
    p.end()


def render_intro_or_outro_card(
    img: QImage,
    is_intro: bool,
    prog: float,
    logo_img: Optional[QImage],
    header_img: Optional[QImage],
):
    p = QPainter(img)
    p.setRenderHint(QPainter.RenderHint.Antialiasing, True)
    p.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform, True)

    fade = min(1.0, prog / 0.18) if prog < 0.18 else (max(0.0, (1.0 - prog) / 0.18) if prog > 0.82 else 1.0)
    alpha = int(round(255 * fade))

    # 1. Deep MixTrix Cyber-Midnight Gradient Base
    bg_grad = QLinearGradient(0, 0, VID_W, VID_H)
    bg_grad.setColorAt(0.0, QColor("#030712"))
    bg_grad.setColorAt(0.5, QColor("#080e22"))
    bg_grad.setColorAt(1.0, QColor("#040611"))
    p.fillRect(0, 0, VID_W, VID_H, bg_grad)

    # 2. Dual Signature Neon Stage Auras (Electric Cyan Left + Hot Magenta Right + Cyber Violet Core)
    p.setPen(Qt.PenStyle.NoPen)
    rg_cyan = QRadialGradient(QPointF(VID_W * 0.23, VID_H * 0.46), 620.0)
    rg_cyan.setColorAt(0.0, QColor(0, 229, 255, int(76 * fade)))
    rg_cyan.setColorAt(0.55, QColor(6, 182, 212, int(26 * fade)))
    rg_cyan.setColorAt(1.0, QColor(0, 0, 0, 0))
    p.setBrush(rg_cyan)
    p.drawRect(0, 0, VID_W, VID_H)

    rg_mag = QRadialGradient(QPointF(VID_W * 0.77, VID_H * 0.50), 620.0)
    rg_mag.setColorAt(0.0, QColor(236, 72, 153, int(78 * fade)))
    rg_mag.setColorAt(0.55, QColor(168, 85, 247, int(28 * fade)))
    rg_mag.setColorAt(1.0, QColor(0, 0, 0, 0))
    p.setBrush(rg_mag)
    p.drawRect(0, 0, VID_W, VID_H)

    rg_core = QRadialGradient(QPointF(VID_W * 0.50, VID_H * 0.34), 420.0)
    rg_core.setColorAt(0.0, QColor(139, 92, 246, int(60 * fade)))
    rg_core.setColorAt(1.0, QColor(0, 0, 0, 0))
    p.setBrush(rg_core)
    p.drawRect(0, 0, VID_W, VID_H)

    # 3. MixTrix LED Pixel Matrix Wings (Left Cyan LED Array + Right Magenta LED Array)
    pitch = 16
    phase = prog * 6.2
    for gx in range(56, 520, pitch):
        col_fade = max(0.0, 1.0 - (gx - 56) / 465.0)
        for gy in range(68, VID_H - 68, pitch):
            wave = 0.5 + 0.5 * math.sin(gx * 0.025 + gy * 0.018 - phase)
            a_led = int((14 + 66 * wave) * col_fade * fade)
            if a_led > 6:
                p.setBrush(QColor(0, 229, 255, a_led))
                p.drawEllipse(QPointF(gx, gy), 2.3, 2.3)

    for gx in range(VID_W - 520, VID_W - 56, pitch):
        col_fade = max(0.0, (gx - (VID_W - 520)) / 465.0)
        for gy in range(68, VID_H - 68, pitch):
            wave = 0.5 + 0.5 * math.sin(-gx * 0.025 + gy * 0.018 - phase)
            a_led = int((14 + 66 * wave) * col_fade * fade)
            if a_led > 6:
                p.setBrush(QColor(232, 121, 249, a_led))
                p.drawEllipse(QPointF(gx, gy), 2.3, 2.3)

    # 4. Cyber-PCB Circuit Traces + Animated Data Pulses (Left Cyan & Right Magenta)
    pcb_paths_left = [
        [(32, 190), (190, 190), (265, 265), (470, 265)],
        [(32, 360), (150, 360), (220, 430), (390, 430)],
        [(32, 740), (210, 740), (285, 665), (490, 665)],
        [(32, 880), (165, 880), (240, 805), (410, 805)],
        [(310, 30), (310, 105), (375, 170), (540, 170)],
    ]
    for idx_t, pts in enumerate(pcb_paths_left):
        poly_l = QPolygonF([QPointF(x, y) for x, y in pts])
        p.setBrush(Qt.BrushStyle.NoBrush)
        p.setPen(QPen(QColor(0, 229, 255, int(75 * fade)), 1.8))
        p.drawPolyline(poly_l)
        ex, ey = pts[-1]
        p.setBrush(QColor("#050914"))
        p.setPen(QPen(QColor(0, 240, 255, int(165 * fade)), 2.0))
        p.drawEllipse(QPointF(ex, ey), 4.8, 4.8)
        # Traveling pulse orb along PCB trace
        u_p = (prog * 1.8 + idx_t * 0.23) % 1.0
        seg_f = u_p * (len(pts) - 1)
        si = min(len(pts) - 2, int(seg_f))
        sf = seg_f - si
        px = pts[si][0] + (pts[si + 1][0] - pts[si][0]) * sf
        py = pts[si][1] + (pts[si + 1][1] - pts[si][1]) * sf
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QColor(0, 240, 255, int(215 * fade)))
        p.drawEllipse(QPointF(px, py), 3.6, 3.6)

        # Mirrored Magenta PCB trace on the right
        r_pts = [(VID_W - x, y) for x, y in pts]
        poly_r = QPolygonF([QPointF(x, y) for x, y in r_pts])
        p.setBrush(Qt.BrushStyle.NoBrush)
        p.setPen(QPen(QColor(236, 72, 153, int(78 * fade)), 1.8))
        p.drawPolyline(poly_r)
        rex, rey = r_pts[-1]
        p.setBrush(QColor("#050914"))
        p.setPen(QPen(QColor(244, 114, 182, int(170 * fade)), 2.0))
        p.drawEllipse(QPointF(rex, rey), 4.8, 4.8)
        rpx = VID_W - px
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QColor(244, 114, 182, int(215 * fade)))
        p.drawEllipse(QPointF(rpx, py), 3.6, 3.6)

    # 5. Subtle Concentric LED Umbrella Dome Rings Behind Centerpiece
    p.setBrush(Qt.BrushStyle.NoBrush)
    for r_i, rad in enumerate((215.0, 295.0, 380.0)):
        p.setPen(QPen(QColor(56, 189, 248, int((36 - r_i * 8) * fade)), 1.2, Qt.PenStyle.DashLine))
        p.drawEllipse(QPointF(VID_W * 0.5, VID_H * 0.34), rad, rad * 0.62)

    # 6. Bottom Equalizer Spectrum Bars (Echoing MixTrix MT Emblem)
    n_bars = 46
    eq_total_w = 720.0
    eq_x0 = (VID_W - eq_total_w) * 0.5
    bar_step = eq_total_w / n_bars
    for bi in range(n_bars):
        u_b = bi / float(max(1, n_bars - 1))
        center_env = math.sin(u_b * math.pi) ** 0.75
        bh = (10.0 + 34.0 * (0.5 + 0.5 * math.sin(prog * 9.0 + bi * 0.55))) * center_env
        bx_i = eq_x0 + bi * bar_step
        r_c = int(0 * (1.0 - u_b) + 236 * u_b)
        g_c = int(229 * (1.0 - u_b) + 72 * u_b)
        b_c = int(255 * (1.0 - u_b) + 185 * u_b)
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QColor(r_c, g_c, b_c, int(88 * fade)))
        p.drawRoundedRect(QRectF(bx_i, VID_H - 54.0 - bh, bar_step * 0.62, bh), 2.0, 2.0)

    # 7. Signature MixTrix Chamfered Cyber-HUD Outer Frame (Cyan -> Violet -> Magenta)
    hud_grad = QLinearGradient(28, 0, VID_W - 28, 0)
    hud_grad.setColorAt(0.0, QColor(0, 240, 255, alpha))
    hud_grad.setColorAt(0.5, QColor(168, 85, 247, alpha))
    hud_grad.setColorAt(1.0, QColor(255, 42, 133, alpha))

    hud_glow_grad = QLinearGradient(28, 0, VID_W - 28, 0)
    hud_glow_grad.setColorAt(0.0, QColor(0, 240, 255, int(64 * fade)))
    hud_glow_grad.setColorAt(0.5, QColor(168, 85, 247, int(52 * fade)))
    hud_glow_grad.setColorAt(1.0, QColor(255, 42, 133, int(64 * fade)))

    m = 30.0
    ch = 32.0
    hud_pts = [
        (m + ch, m), (640, m), (666, m + 18), (VID_W - 666, m + 18), (VID_W - 640, m),
        (VID_W - m - ch, m), (VID_W - m, m + ch),
        (VID_W - m, VID_H - m - ch), (VID_W - m - ch, VID_H - m),
        (VID_W - 600, VID_H - m), (VID_W - 626, VID_H - m - 16), (626, VID_H - m - 16), (600, VID_H - m),
        (m + ch, VID_H - m), (m, VID_H - m - ch),
        (m, m + ch),
    ]
    hud_path = QPainterPath()
    hud_path.moveTo(hud_pts[0][0], hud_pts[0][1])
    for hx_p, hy_p in hud_pts[1:]:
        hud_path.lineTo(hx_p, hy_p)
    hud_path.closeSubpath()

    p.setBrush(Qt.BrushStyle.NoBrush)
    p.setPen(QPen(hud_glow_grad, 9.0, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap, Qt.PenJoinStyle.RoundJoin))
    p.drawPath(hud_path)
    p.setPen(QPen(hud_grad, 2.4, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap, Qt.PenJoinStyle.RoundJoin))
    p.drawPath(hud_path)

    # Heavy Chamfered Corner Brackets (Cyan Top-Left/Bottom-Left, Magenta Top-Right/Bottom-Right)
    p.setPen(QPen(QColor(0, 240, 255, alpha), 5.5, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap))
    p.drawPolyline(QPolygonF([QPointF(m, m + 95), QPointF(m, m + ch), QPointF(m + ch, m), QPointF(m + 145, m)]))
    p.drawPolyline(QPolygonF([QPointF(m, VID_H - m - 95), QPointF(m, VID_H - m - ch), QPointF(m + ch, VID_H - m), QPointF(m + 145, VID_H - m)]))

    p.setPen(QPen(QColor(255, 42, 133, alpha), 5.5, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap))
    p.drawPolyline(QPolygonF([QPointF(VID_W - m - 145, m), QPointF(VID_W - m - ch, m), QPointF(VID_W - m, m + ch), QPointF(VID_W - m, m + 95)]))
    p.drawPolyline(QPolygonF([QPointF(VID_W - m - 145, VID_H - m), QPointF(VID_W - m - ch, VID_H - m), QPointF(VID_W - m, VID_H - m - ch), QPointF(VID_W - m, VID_H - m - 95)]))

    # 8. Centerpiece Official MixTrix Logo & Neon Header Banner
    p.save()
    p.setOpacity(fade)

    if logo_img is not None and not logo_img.isNull():
        logo_sz = 166.0
        lx = (VID_W - logo_sz) * 0.5
        ly = VID_H * 0.115
        logo_r = QRectF(lx, ly, logo_sz, logo_sz)
        # Dual neon aura frame around Logo
        p.setBrush(QColor(7, 13, 28, 220))
        p.setPen(QPen(hud_glow_grad, 8.0))
        p.drawRoundedRect(logo_r.adjusted(-4, -4, 4, 4), 28, 28)
        path_l = QPainterPath()
        path_l.addRoundedRect(logo_r, 24, 24)
        p.save()
        p.setClipPath(path_l)
        p.drawImage(logo_r, logo_img)
        p.restore()
        p.setPen(QPen(hud_grad, 2.5))
        p.setBrush(Qt.BrushStyle.NoBrush)
        p.drawRoundedRect(logo_r, 24, 24)

    if header_img is not None and not header_img.isNull():
        hw = 620.0
        hh = hw * (header_img.height() / float(max(1, header_img.width())))
        hx = (VID_W - hw) * 0.5
        hy = VID_H * 0.295
        p.drawImage(QRectF(hx, hy, hw, hh), header_img)
    p.restore()

    # 9. Kicker Pill, Hero Headline, Neon Divider & Subtitle
    pill_w = 430.0 if is_intro else 490.0
    pill_r = QRectF((VID_W - pill_w) * 0.5, VID_H * 0.485, pill_w, 34.0)
    p.setBrush(QColor(8, 18, 38, int(215 * fade)))
    p.setPen(QPen(hud_grad, 1.6))
    p.drawRoundedRect(pill_r, 17.0, 17.0)

    f_kicker = QFont("Inter", 12, QFont.Weight.Bold)
    f_kicker.setLetterSpacing(QFont.SpacingType.AbsoluteSpacing, 2.8)
    p.setFont(f_kicker)
    p.setPen(QColor(56, 225, 255, alpha))
    from src.core.updater import APP_VERSION
    kicker = f"COMPOSER v{APP_VERSION} STUDIO PRO" if is_intro else "MIXTRIX TECH  •  PRO LED & SHOW STUDIO"
    p.drawText(pill_r, Qt.AlignmentFlag.AlignCenter, kicker)

    f_main = QFont("Inter", 39, QFont.Weight.ExtraBold)
    p.setFont(f_main)
    p.setPen(QColor(248, 250, 252, alpha))
    title = (
        "Complete Getting Started & Pro Workflow Guide"
        if is_intro
        else "Create  |  Synchronize  |  Perform"
    )
    p.drawText(QRectF(80, VID_H * 0.545, VID_W - 160, 64), Qt.AlignmentFlag.AlignCenter, title)

    bw = VID_W * (0.24 + 0.46 * min(1.0, prog * 1.35))
    bx = (VID_W - bw) * 0.5
    line_y = VID_H * 0.628
    p.setPen(QPen(hud_grad, 3.2))
    p.drawLine(QPointF(bx, line_y), QPointF(bx + bw, line_y))

    f_sub = QFont("Inter", 15, QFont.Weight.DemiBold)
    p.setFont(f_sub)
    p.setPen(QColor(186, 205, 232, alpha))
    sub = (
        "Umbrella V1  •  LED Costume  •  Inspector FX  •  3D Blocking  •  Stage Teleprompter  •  Single & Batch Render"
        if is_intro
        else "MixTrix Professional LED & POV Sequencer  •  By Trisuka & Mikail"
    )
    p.drawText(QRectF(80, VID_H * 0.66, VID_W - 160, 40), Qt.AlignmentFlag.AlignCenter, sub)
    p.end()


def split_into_single_line_phrases(text: str, max_chars: int = 74) -> List[Tuple[str, float]]:
    """Splits narration text into crisp 1-line caption chunks with proportional speech timing weights."""
    import re as _re
    raw_clauses = [c.strip() for c in _re.split(r"(?<=[.!?;:])\s+|(?<=,)\s+|(?<=—)\s+", text.strip()) if c.strip()]
    chunks: List[str] = []
    cur = ""
    for cl in raw_clauses:
        if not cur:
            cur = cl
        elif len(cur) + 1 + len(cl) <= max_chars and not cur.endswith((".", "!", "?")):
            cur = f"{cur} {cl}"
        else:
            chunks.append(cur)
            cur = cl

    if cur:
        chunks.append(cur)

    # Further split any long clause > max_chars cleanly on natural word breaks
    final_chunks: List[str] = []
    soft_breaks = {"and", "or", "while", "so", "to", "with", "into", "across", "from", "for", "in", "on", "by"}
    for ch in chunks:
        rest = ch
        while len(rest) > max_chars:
            words = rest.split()
            acc = []
            best_split = -1
            cur_len = 0
            for wi, w in enumerate(words):
                add_l = len(w) + (1 if acc else 0)
                if cur_len + add_l > max_chars and acc:
                    break
                acc.append(w)
                cur_len += add_l
                if wi >= 3 and w.lower() not in soft_breaks and (wi + 1 < len(words) and words[wi + 1].lower() in soft_breaks):
                    best_split = wi + 1
            cut = best_split if (best_split >= 4 and len(" ".join(words[:best_split])) >= max_chars * 0.45) else len(acc)
            cut = max(1, cut)
            final_chunks.append(" ".join(words[:cut]))
            rest = " ".join(words[cut:]).strip()
        if rest:
            final_chunks.append(rest)

    weighted: List[Tuple[str, float]] = []
    for fc in final_chunks:
        w = float(max(4, len(fc)))
        w += 12.0 * sum(1 for c in fc if c in ".!?")
        w += 6.0 * sum(1 for c in fc if c in ",;—:")
        fc_clean = fc.rstrip(",;—:- ").strip()
        if fc_clean:
            weighted.append((fc_clean, w))
    total_w = sum(w for _, w in weighted) or 1.0
    return [(fc, w / total_w) for fc, w in weighted]


def pick_active_phrase(phrases: List[Tuple[str, float]], local_t: float, vo_dur: float) -> str:
    if not phrases or local_t > vo_dur + 0.25:
        return ""
    u = max(0.0, min(0.9999, local_t / max(0.25, vo_dur)))
    acc = 0.0
    for phrase, frac in phrases:
        acc += frac
        if u <= acc:
            return phrase
    return phrases[-1][0]


def main():
    t_all = time.perf_counter()
    ff_exe = resolve_ffmpeg()
    out_mp4 = os.path.join(BASE_DIR, "MixTrix_Composer_Tutorial_Preview.mp4")

    logo_img = load_rgba_image(os.path.join("assets", "icons", "Logo.png"))
    header_img = load_rgba_image(os.path.join("assets", "icons", "header_banner.png"))

    # 10 Comprehensive Chapters in English — ZERO LED counts, ZERO row counts, ZERO Calibrate, ZERO Leviwand
    script_segments = [
        # Chapter 1: Workspace Overview
        (1, "Workspace Overview", "ws_full", "MixTrix Studio Pro Workspace", "center",
         "Welcome to MixTrix Composer Studio Pro, your complete choreography and lighting suite for LED Umbrella V1 and LED Costume productions."),
        (1, "Workspace Overview", "ws_lib", "Media & FX Library", "library",
         "On the top left, the Media Library organizes static Images, your personal Media imports, Colors, Transitions, and real-time Editable Animations."),
        (1, "Workspace Overview", "ws_sim", "Live 2D & 3D Stage Simulator", "simulator",
         "In the center, the Simulator renders every LED dot live in both Standard 2D view and interactive Advance 3D Stage mode."),
        (1, "Workspace Overview", "ws_insp", "Clip & Stage Inspector", "inspector",
         "On the right is the Inspector panel for customizing clip effects, scale, colors, transformations, and stage dimming."),
        (1, "Workspace Overview", "ws_tl", "Multi-Track Device Timeline", "timeline",
         "And along the bottom is your multi-device Timeline, keeping every umbrella and costume cue locked to your music."),

        # Chapter 2: Adding Devices (Umbrella V1 & Costume ONLY)
        (2, "Adding Devices", "dev_menu", "New Device Menu — Umbrella V1 & LED Costume", "toolbar_add",
         "Click Add New Device on the toolbar or open the Device menu to add hardware tracks to your project."),
        (2, "Adding Devices", "dev_v1_list", "Umbrella V1 & LED Costume Tracks", "timeline_headers",
         "Add your Umbrella V1 units and optionally include LED Costume tracks for your dance crew right inside the same timeline."),

        # Chapter 3: Audio & Pink Render Range
        (3, "Audio & Pink Range", "audio_load", "Audio Waveform Track", "audio_lane",
         "Drag an MP3 or WAV song directly onto the Audio lane at the bottom to load its synchronized waveform."),
        (3, "Audio & Pink Range", "pink_range", "Pink Range Bar = Active Render & Upload Zone", "pink_range_bar",
         "Notice the pink range bar and magenta handles along the ruler. This pink range defines your exact active show window. Only clips inside this pink zone will play back, export to 3D Showreel video, or upload to your hardware controllers."),
        (3, "Audio & Pink Range", "audio_markers", "Press 'M' for Beat Cue Markers", "ruler_markers",
         "Press Spacebar to play or pause, and press M on the beat to drop cue markers so aligning transitions to the music is effortless."),

        # Chapter 4: Drag & Drop & Multi-Clip Vertical Duplicate
        (4, "Drag & Drop & Duplicate", "drag_drop_lib", "Drag & Drop From Library to Track", "drag_drop_zone",
         "To build your choreography, simply drag any animation, image, or video card from the library and drop it directly onto a device track, then drag its left or right edge to trim the timing."),
        (4, "Drag & Drop & Duplicate", "clips_vdup", "Select All + Drag Down to Duplicate", "clips_multi",
         "Need the same sequence on your other umbrellas? Press Control A to select all clips, then drag downward from a clip's bottom grip to duplicate every selected clip across all tracks below with optional wave timing."),

        # Chapter 5: Inspector Tabs & Live Previews (Clip, Color/FX, 3D Pos / Transformations, Master)
        (5, "Inspector & Live FX", "insp_tab_clip", "Clip Tab — Scale, Stretch & Repeats", "inspector_tabs",
         "Select any clip to edit it in the Inspector. In the Clip tab, adjust scale, horizontal and vertical stretch, and pattern repeats while watching the simulator update immediately."),
        (5, "Inspector & Live FX", "insp_tab_colorfx", "Color/FX Tab — Recolor, Speed, Audio Reactive & Auto Fade", "inspector_tabs",
         "Switch to the Color FX tab to recolor animations with dual neon palettes, adjust Speed and Audio Reactive pulsing, enable Strobe, balance Brightness and Saturation, or add smooth Auto Fade In and Fade Out."),
        (5, "Inspector & Live FX", "insp_tab_3dpos", "Transformations Tab — Rotation, Shift X/Y & Flip", "inspector_tabs",
         "Switch to the third tab to adjust clip rotation angle, X and Y pixel shifts, and horizontal or vertical flip."),
        (5, "Inspector & Live FX", "insp_tab_master", "Master Tab — Stage Dimmer Presets", "inspector_tabs",
         "Finally, the Master tab gives you instant stage dimmer control with one-click 100 percent, 75 percent, 50 percent, and Blackout buttons across your active range."),

        # Chapter 6: 3D Stage & Blocking Formations
        (6, "3D Stage & Blocking", "stage_3d_init", "Advance 3D Stage Viewport", "simulator",
         "Switch the simulator to Advance 3D Mode to preview your performers on a full volumetric stage with realistic lighting."),
        (6, "3D Stage & Blocking", "stage_3d_form", "Stage Blocking Presets & Transition Gaps", "blocking_lane",
         "On the Stage Blocking track, add formations like V-Formation, Diamond Core, or Stacked Two-Tier, and leave a gap between two blocks to animate smooth stage movement."),

        # Chapter 7: Stage Teleprompter (F10)
        (7, "Stage Teleprompter (F10)", "teleprompter_prep", "Stage Teleprompter — Dancer Monitor (F10)", "modal_center",
         "Press F10 to launch the Stage Teleprompter Monitor for dancer rehearsals, featuring a live top-down stage map and steady count cues without distracting preset labels."),
        (7, "Stage Teleprompter (F10)", "teleprompter_move", "Steady Count Cues & Fast MP4 Export", "modal_center",
         "Before a transition, arrows appear with a steady Ready to Move cue, switching to Move 1 by 8 during the transition. Press Space anytime in Fullscreen to pause, or click Fast Export MP4 for your dancers' phones."),

        # Chapter 8: Hardware Devices, 3D Drone Showreel, Single & Batch USB Render
        (8, "Devices & Render Hardware", "devices_modal", "Devices Manager — Status, Sync, WiFi & OTA", "modal_center",
         "Open the Devices window to inspect every connected controller in real time. Check battery percentage, chip temperature, free memory, active Bank display names, wireless sync channels 1 to 16, Auto-Master failover role, WiFi settings, physical Identify blink, and one-click firmware OTA updates."),
        (8, "Devices & Render Hardware", "render_modal", "Client Showreel 3D — Drone Cameras & 9:16 Reels", "modal_center",
         "To export a client presentation video, open Export 3D Showreel. Turbo Fast Render is always active, with 16 by 9 Cinema and 9 by 16 Reels formats powered by Virtual Drone Auto-Director and Crane cameras."),
        (8, "Devices & Render Hardware", "upload_single_modal", "Single Controller Upload (U)", "modal_center",
         "Press U to open the Upload window. Use Single Controller mode when updating one device at a time: choose your track, pick the connected unit, select Bank 1 to 4, and click Render to Bank."),
        (8, "Devices & Render Hardware", "upload_batch_modal", "Batch USB Routing — Parallel Batch Render", "modal_center",
         "Or switch to Batch USB Routing for Batch Render across your entire rig. MixTrix Composer auto-matches every track to its controller port and streams compressed animations to all units simultaneously."),

        # Chapter 9: Canvas Pro (Paid Add-On — Natural Example Framing + Clear Paid Add-On Info!)
        (9, "Canvas Pro (Paid Add-On)", "canvas_pro_intro", "Canvas Pro (Paid Add-On) — Multi-Device Spatial Mapping", "simulator",
         "Need to project a giant custom logo, text banner, or widescreen video synchronized across all of your devices at once? You can upgrade your studio with the optional Canvas Pro paid add-on."),
        (9, "Canvas Pro (Paid Add-On)", "canvas_pro_header_xform", "Example: Banner, Zoom View, Lock Rig & Transitions", "simulator",
         "For example, here we map a widescreen banner across a Stacked Two-Tier umbrella wall and LED Costume. Scroll with Control to zoom your preview, lock unit positions with Lock Rig, use the top rotation handle, or drop Crossfade and Fade transitions onto Master Canvas."),
        (9, "Canvas Pro (Paid Add-On)", "canvas_pro_logo_wow", "Example: Giant Logo — Keyframes, WOW Motion & How to Order", "simulator",
         "Or drop any brand emblem onto Master Canvas to trigger one-click WOW Motion presets like Stage Fit, Cinema Zoom, Horizon Pan, and Beat Pulse, or build custom keyframe animations. Canvas Pro is available as a paid add-on — contact MixTrix Admin to purchase and activate your license."),
    ]

    print(f"[1/4] Generating Neural Studio English Voiceover ({len(script_segments)} segments with {VOICE_NAME})...")
    tmp_dir = tempfile.mkdtemp(prefix="mixtrix_tut4_")
    vo_cache_dir = os.path.join(tempfile.gettempdir(), "mixtrix_tut_vo_cache_v5_andrew")
    os.makedirs(vo_cache_dir, exist_ok=True)
    vo_mp3_paths = [os.path.join(vo_cache_dir, f"seg_{i:02d}.mp3") for i in range(len(script_segments))]
    missing_idx = [i for i, p in enumerate(vo_mp3_paths) if not (os.path.exists(p) and os.path.getsize(p) > 512)]
    if missing_idx:
        asyncio.run(_synth_all_segments([script_segments[i][5] for i in missing_idx], [vo_mp3_paths[i] for i in missing_idx]))

    seg_audios: List[np.ndarray] = [decode_audio_to_stereo_f32(ff_exe, p, SAMPLE_RATE) for p in vo_mp3_paths]

    intro_dur = 3.2
    outro_dur = 3.4
    timeline_plan: List[Dict[str, Any]] = []
    cur_sec = intro_dur
    total_chapters = 9

    for idx, seg in enumerate(script_segments):
        ch_num, ch_title, scene_key, callout_lbl, zone_key, text = seg
        pcm = seg_audios[idx]
        vo_dur = len(pcm) / float(SAMPLE_RATE)
        next_ch = script_segments[idx + 1][0] if (idx + 1) < len(script_segments) else -1
        pad_after = 0.65 if next_ch != ch_num else 0.35
        seg_dur = vo_dur + pad_after
        timeline_plan.append({
            "idx": idx,
            "ch_num": ch_num,
            "ch_title": ch_title,
            "scene_key": scene_key,
            "callout": callout_lbl,
            "zone": zone_key,
            "text": text,
            "phrases": split_into_single_line_phrases(text, max_chars=74),
            "start": cur_sec,
            "vo_dur": vo_dur,
            "end": cur_sec + seg_dur,
            "pcm": pcm,
        })
        cur_sec += seg_dur

    total_dur = cur_sec + outro_dur
    total_samples = int(round(total_dur * SAMPLE_RATE))
    total_frames = int(round(total_dur * FPS))
    print(f"      Total tutorial duration: {total_dur:.1f}s ({int(total_dur//60)}m {int(total_dur%60)}s, {total_frames} frames @ {FPS} FPS)")

    print("[2/4] Synthesizing stereo ambient backsound & mixing studio audio...")
    bgm = synthesize_ambient_bgm(total_samples, SAMPLE_RATE)
    vo_track = np.zeros((total_samples, 2), dtype=np.float32)
    duck_env = np.full(total_samples, 0.22, dtype=np.float32)

    for item in timeline_plan:
        s0 = int(round(item["start"] * SAMPLE_RATE))
        pcm = item["pcm"]
        s1 = min(total_samples, s0 + len(pcm))
        if s1 > s0:
            vo_track[s0:s1] += pcm[: s1 - s0]
            d0 = max(0, s0 - int(0.18 * SAMPLE_RATE))
            d1 = min(total_samples, s1 + int(0.28 * SAMPLE_RATE))
            duck_env[d0:d1] = 0.105

    k_len = int(0.12 * SAMPLE_RATE)
    kernel = np.ones(k_len, dtype=np.float32) / float(k_len)
    duck_smooth = np.convolve(duck_env, kernel, mode="same")[:, None]

    vo_peak = float(np.max(np.abs(vo_track))) or 1.0
    vo_track = (vo_track / vo_peak) * 0.88

    master_audio = vo_track + bgm * duck_smooth
    fi_n = int(0.6 * SAMPLE_RATE)
    fo_n = int(1.4 * SAMPLE_RATE)
    master_audio[:fi_n] *= np.linspace(0.0, 1.0, fi_n, dtype=np.float32)[:, None]
    master_audio[-fo_n:] *= np.linspace(1.0, 0.0, fo_n, dtype=np.float32)[:, None]
    master_audio = np.clip(master_audio, -0.98, 0.98)

    wav_path = os.path.join(tmp_dir, "tutorial_master_audio.wav")
    with wave.open(wav_path, "wb") as wf:
        wf.setnchannels(2)
        wf.setsampwidth(2)
        wf.setframerate(SAMPLE_RATE)
        wf.writeframes((master_audio * 32767.0).astype(np.int16).tobytes())

    # [3/4] Boot Real MixTrix Composer UI invisibly at 1920x1080 (Canvas STRICTLY HIDDEN in Standard Mode!)
    print("[3/4] Initializing invisible 1920x1080 MixTrix Composer UI scenes (Standard Mode)...")
    import src.core.pro_license as _pro_lic
    _pro_lic._CACHE_LOADED = True
    _pro_lic._CACHED_UNLOCKED = False
    os.environ["MIXTRIX_OWNER_PRO"] = "0"
    _orig_owner_check = _pro_lic.is_owner_pro_enabled
    _tut_pro_unlocked = {"on": False}
    _pro_lic.is_owner_pro_enabled = lambda: bool(_tut_pro_unlocked["on"])
    from PySide6.QtCore import QTimer as _QT
    _QT.singleShot = staticmethod(lambda *a, **k: None)
    app = QApplication.instance() or QApplication(sys.argv)

    from src.core.i18n import set_language, apply_language_to_main_window, translate_widget_tree
    from src.ui.tutorial_dialog import set_dont_show_tutorial, should_show_tutorial_on_startup
    orig_show_tut = should_show_tutorial_on_startup()
    set_dont_show_tutorial(True)
    set_language("en")

    from src.core.blocking import BlockingFormationClip, StageBlockingEngine
    from src.core.device_config import DeviceType
    from src.core.frame_processor import FrameProcessor
    from src.core.procedural_generator import ProceduralGenerator
    from src.core.project import MarkerModel, TimelineClipModel
    from src.ui.asset_library import DraggableAssetCard
    from src.ui.devices_dialog import DevicesDialog
    from src.ui.main_window import MainWindow
    from src.ui.rehearsal_teleprompter import RehearsalTeleprompterDialog
    from src.ui.upload_dialog import UploadDialog

    mw = MainWindow()
    for _tm in mw.findChildren(_QT):
        _tm.stop()
    # Apply full English translations across MainWindow (since QTimer.singleShot was suppressed)
    apply_language_to_main_window(mw)
    translate_widget_tree(mw)
    # Remove internal 'Calibrate' cards and reflow 2-column grids so there is zero empty hole!
    def _strip_calibrate_and_reflow(cards_list, grid_lay):
        if not cards_list or grid_lay is None:
            return
        keep = []
        for _c in list(cards_list):
            grid_lay.removeWidget(_c)
            if "calibrate" in str(getattr(_c, "asset_path", "")).lower() or "calibrate" in str(getattr(_c, "title", "")).lower():
                _c.setVisible(False)
                _c.setParent(None)
            else:
                keep.append(_c)
        cards_list[:] = keep
        for _idx, _c in enumerate(keep):
            grid_lay.addWidget(_c, _idx // 2, _idx % 2)

    _strip_calibrate_and_reflow(getattr(mw.asset_library, "image_cards", []), getattr(mw.asset_library, "grid_images", None))
    _strip_calibrate_and_reflow(getattr(mw.asset_library, "animation_cards", []), getattr(mw.asset_library, "grid_animations", None))
    for _card in mw.asset_library.findChildren(DraggableAssetCard):
        if "calibrate" in str(getattr(_card, "asset_path", "")).lower() or "calibrate" in str(getattr(_card, "title", "")).lower():
            _card.setVisible(False)
    # Keep legacy default Umbrella hidden inside the tutorial preview (per tutorial spec)
    if hasattr(mw, "top_menu") and hasattr(mw.top_menu, "act_add_umbrella"):
        mw.top_menu.act_add_umbrella.setVisible(False)
    if hasattr(mw, "timeline_toolbar") and hasattr(mw.timeline_toolbar, "act_umbrella"):
        mw.timeline_toolbar.act_umbrella.setVisible(False)
    mw.simulator.refresh_owner_pro_visibility()
    mw.setAttribute(Qt.WidgetAttribute.WA_DontShowOnScreen, True)
    mw.resize(VID_W, VID_H)
    mw.show()
    app.processEvents()
    for _tm in mw.findChildren(_QT):
        _tm.stop()

    def _rect_of(w_obj) -> Tuple[int, int, int, int]:
        tl = w_obj.mapTo(mw, QPoint(0, 0))
        return (tl.x(), tl.y(), w_obj.width(), w_obj.height())

    r_lib = _rect_of(mw.asset_library)
    r_sim = _rect_of(mw.simulator)
    r_insp = _rect_of(mw.inspector)
    r_tb = _rect_of(mw.timeline_toolbar)
    r_tv = _rect_of(mw.timeline_view)

    drag_arr = ProceduralGenerator.generate_aurora(width=120, height=70, speed=1.5, t=0.45)
    drag_thumb_qimg = QImage(drag_arr.data, 120, 70, 360, QImage.Format.Format_RGB888).copy()
    drag_thumb_qimg.setDevicePixelRatio(1.0)

    # MixTrix Header & Logo animations for the Canvas Pro Stacked Wall showcase
    mixtrix_header_gif = os.path.join(BASE_DIR, "assets", "animations", "Mixtrix-Header-Sweep.gif")
    if not os.path.exists(mixtrix_header_gif):
        mixtrix_header_gif = os.path.join(BASE_DIR, "assets", "icons", "header_banner.png")
    mixtrix_logo_gif = os.path.join(BASE_DIR, "assets", "animations", "Mixtrix-Logo-Pulse.gif")
    if not os.path.exists(mixtrix_logo_gif):
        mixtrix_logo_gif = os.path.join(BASE_DIR, "assets", "icons", "Logo.png")
    canvas_demo_gids: Dict[str, str] = {}

    zones: Dict[str, Tuple[Optional[Tuple[int, int, int, int]], Tuple[float, float]]] = {
        "center": (None, (VID_W * 0.50, VID_H * 0.48)),
        "library": (r_lib, (r_lib[0] + r_lib[2] * 0.52, r_lib[1] + r_lib[3] * 0.42)),
        "simulator": (r_sim, (r_sim[0] + r_sim[2] * 0.52, r_sim[1] + r_sim[3] * 0.52)),
        "inspector": (r_insp, (r_insp[0] + r_insp[2] * 0.48, r_insp[1] + r_insp[3] * 0.36)),
        "inspector_tabs": (r_insp, (r_insp[0] + 45.0, r_insp[1] + 190.0)),
        "timeline": ((r_tv[0], r_tb[1], r_tv[2], r_tb[3] + r_tv[3]), (r_tv[0] + 480, r_tv[1] + 125)),
        "toolbar_add": ((r_tb[0], r_tb[1], 360, r_tb[3] + 92), (r_tb[0] + 68, r_tb[1] + r_tb[3] + 28)),
        "timeline_headers": ((r_tv[0], r_tv[1] + 28, 220, 260), (r_tv[0] + 105, r_tv[1] + 145)),
        "audio_lane": ((r_tv[0], r_tv[1] + r_tv[3] - 95, r_tv[2], 90), (r_tv[0] + 620, r_tv[1] + r_tv[3] - 45)),
        "pink_range_bar": ((r_tv[0] + 185, r_tb[1], 740, r_tb[3] + 46), (r_tv[0] + 540.0, r_tv[1] + 28.0)),
        "ruler_markers": ((r_tv[0] + 190, r_tv[1], r_tv[2] - 200, 48), (r_tv[0] + 540, r_tv[1] + 22)),
        "drag_drop_zone": ((r_lib[0], r_lib[1], r_lib[2] + 580, r_lib[3] + 220), (r_tv[0] + 420, r_tv[1] + 65)),
        "clips_multi": ((r_tv[0] + 190, r_tv[1] + 36, 860, 225), (r_tv[0] + 460, r_tv[1] + 195)),
        "blocking_lane": ((r_tv[0], r_tv[1] + r_tv[3] - 145, r_tv[2], 54), (r_tv[0] + 520, r_tv[1] + r_tv[3] - 118)),
        "modal_center": ((420, 150, 1080, 760), (960.0, 540.0)),
    }

    render_card = build_render_showreel_preview_dialog()
    render_card.setAttribute(Qt.WidgetAttribute.WA_DontShowOnScreen, True)
    render_card.show()
    app.processEvents()
    render_card_qimg = normalize_grabbed_qimage(render_card.grab())
    render_card.close()

    mock_ports = [
        {
            "port": "COM5", "ssid": "PayungV1_1", "dev_type": "PAYUNG_V1", "is_trzk": True, "is_esp": True,
            "total_leds": 1826, "frame_bytes": 5478, "sd_ready": True,
            "mem_free_mb": 14820, "mem_total_mb": 15190, "battery_pct": 96,
            "temp_c": 37.2, "fw_version": "v0.2.6", "sync_channel": 1, "sync_role": 0,
            "bank_counts": [1, 1, 0, 0], "bank_files": ["Aurora_V1.bin", "Drop_Reactor.bin", "", ""],
        },
        {
            "port": "COM8", "ssid": "PayungV1_2", "dev_type": "PAYUNG_V1", "is_trzk": True, "is_esp": True,
            "total_leds": 1826, "frame_bytes": 5478, "sd_ready": True,
            "mem_free_mb": 14610, "mem_total_mb": 15190, "battery_pct": 98,
            "temp_c": 36.8, "fw_version": "v0.2.6", "sync_channel": 1, "sync_role": 0,
            "bank_counts": [1, 0, 0, 0], "bank_files": ["Laser_Sweep.bin", "", "", ""],
        },
        {
            "port": "COM11", "ssid": "PayungV1_3", "dev_type": "PAYUNG_V1", "is_trzk": True, "is_esp": True,
            "total_leds": 1826, "frame_bytes": 5478, "sd_ready": True,
            "mem_free_mb": 14950, "mem_total_mb": 15190, "battery_pct": 95,
            "temp_c": 36.5, "fw_version": "v0.2.6", "sync_channel": 1, "sync_role": 0,
            "bank_counts": [1, 0, 0, 0], "bank_files": ["Aurora_V1.bin", "", "", ""],
        },
        {
            "port": "COM14", "ssid": "Kostum_1", "dev_type": "COSTUME", "is_trzk": True, "is_esp": True,
            "total_leds": 320, "frame_bytes": 960, "sd_ready": True,
            "mem_free_mb": 15020, "mem_total_mb": 15190, "battery_pct": 92,
            "temp_c": 35.9, "fw_version": "v0.2.6", "sync_channel": 1, "sync_role": 2,
            "bank_counts": [1, 0, 0, 0], "bank_files": ["Suit_Sync.bin", "", "", ""],
        },
    ]

    applied_scene = {"key": None}
    cached_modal_bg: Dict[str, QImage] = {}

    def apply_scene(skey: str):
        if applied_scene["key"] == skey:
            return
        applied_scene["key"] = skey
        proj = mw.project

        if skey == "ws_full":
            mw.simulator.set_advance_mode(False)
            proj.tracks.clear()
            proj.playhead_time = 0.5
            mw._update_all_views()
            if hasattr(mw, "status_bar"):
                mw.status_bar.show_message("Standard 2D Simulator Mode active.")

        elif skey == "dev_menu":
            mw.simulator.set_advance_mode(False)
            mw._update_all_views()

        elif skey == "dev_v1_list":
            proj.tracks.clear()
            mw.add_track("Umbrella V1 1", DeviceType.UMBRELLA_V1)
            mw.add_track("Umbrella V1 2", DeviceType.UMBRELLA_V1)
            mw.add_track("Umbrella V1 3", DeviceType.UMBRELLA_V1)
            mw.add_track("Costume 1", DeviceType.COSTUME)
            # Add ambient starter glow on units so LEDs look vibrant right away
            for ti, trk in enumerate(proj.tracks):
                st_c = TimelineClipModel("Aurora Flow", "procedural", "anim_aurora", 0.0, 24.0)
                st_c.speed = 1.2 + ti * 0.1
                trk.clips = [st_c]
            proj.playhead_time = 1.2
            mw._update_all_views()

        elif skey == "audio_load":
            sample_wav = os.path.join(BASE_DIR, "assets", "sample_beat.wav")
            if os.path.exists(sample_wav):
                proj.audio_path = sample_wav
            proj.audio_duration = 28.0
            # Rich realistic EDM/Pop beat waveform peaks rendered directly onto Timeline Audio Track!
            t_ax = np.linspace(0, 28.0, 2800, dtype=np.float32)
            beat_kick = np.abs(np.sin(t_ax * math.pi * 2.0)) ** 3.0
            phrase_env = np.where((t_ax >= 8.0) & (t_ax <= 22.0), 1.0, 0.58)
            hi_detail = 0.25 * np.abs(np.sin(t_ax * 37.0)) + 0.18 * np.abs(np.cos(t_ax * 61.0))
            proj.audio_peaks = np.clip((0.22 + 0.52 * beat_kick + hi_detail) * phrase_env, 0.06, 0.98).astype(np.float32)
            mw.timeline_view.set_waveform(proj.audio_peaks)
            FrameProcessor.set_audio_bass_envelope(proj.audio_peaks, 28.0, 0.0)
            proj.start_range = 0.0
            proj.end_range = 24.0
            proj.playhead_time = 2.0
            mw._update_all_views()

        elif skey == "pink_range":
            proj.start_range = 2.0
            proj.end_range = 20.0
            mw._update_all_views()

        elif skey == "audio_markers":
            proj.start_range = 0.0
            proj.end_range = 24.0
            proj.markers = [
                MarkerModel(0.0, "Intro", "#38bdf8"),
                MarkerModel(4.0, "Groove", "#22d3ee"),
                MarkerModel(8.0, "Build-Up", "#f59e0b"),
                MarkerModel(12.0, "DROP!", "#f43f5e"),
                MarkerModel(20.0, "Outro", "#a78bfa"),
            ]
            mw._update_all_views()

        elif skey == "drag_drop_lib":
            mw.asset_library.tab_widget.setCurrentIndex(3 if mw.asset_library.tab_widget.count() > 3 else 2)
            for _card in mw.asset_library.findChildren(DraggableAssetCard):
                if "calibrate" in str(getattr(_card, "asset_path", "")).lower() or "calibrate" in str(getattr(_card, "title", "")).lower():
                    _card.setVisible(False)
            c_a = TimelineClipModel("Aurora Flow", "procedural", "anim_aurora", 0.0, 5.5)
            c_b = TimelineClipModel("Laser X-Beam", "procedural", "anim_laser_xbeam", 5.5, 5.5)
            c_c = TimelineClipModel("Beat Reactor", "procedural", "anim_beat_reactor", 11.0, 13.0)
            c_c.recolor_enabled = True
            c_c.color1 = (255, 0, 140)
            c_c.color2 = (0, 240, 255)
            proj.tracks[0].clips = [c_a, c_b, c_c]
            proj.tracks[1].clips = []
            proj.tracks[2].clips = []
            proj.tracks[3].clips = []
            mw.timeline_view.selected_clips = [c_c]
            proj.playhead_time = 2.0
            mw._update_all_views()

        elif skey == "clips_vdup":
            src_clips = proj.tracks[0].clips
            all_sel = list(src_clips)
            for ti in range(1, len(proj.tracks)):
                cloned_row = []
                for sc in src_clips:
                    cl = TimelineClipModel.from_dict(sc.to_dict())
                    cl.start_time = sc.start_time + ti * 0.25
                    cloned_row.append(cl)
                    all_sel.append(cl)
                proj.tracks[ti].clips = cloned_row
            mw.timeline_view.selected_clips = all_sel
            proj.playhead_time = 9.6
            mw._update_all_views()

        elif skey == "insp_tab_clip":
            lead_c = proj.tracks[0].clips[0]
            lead_c.scale_x = 1.25
            lead_c.scale_y = 1.25
            lead_c.repeats = 1.5
            mw.timeline_view.selected_clips = [lead_c]
            mw.inspector.set_clip(lead_c)
            mw.inspector.set_inspector_tab(0)
            zones["inspector_tabs"] = (r_insp, (r_insp[0] + 150.0, r_insp[1] + 290.0))
            proj.playhead_time = 2.4
            mw._update_all_views()

        elif skey == "insp_tab_colorfx":
            lead_c = proj.tracks[0].clips[-1]
            lead_c.recolor_enabled = True
            lead_c.color1 = (0, 245, 255)
            lead_c.color2 = (255, 190, 0)
            lead_c.speed = 1.65
            lead_c.auto_fade_enabled = True
            lead_c.fade_in_dur = 0.8
            lead_c.fade_out_dur = 1.0
            lead_c.audio_reactive = True
            mw.timeline_view.selected_clips = [lead_c]
            mw.inspector.set_clip(lead_c)
            mw.inspector.set_inspector_tab(1)
            zones["inspector_tabs"] = (r_insp, (r_insp[0] + 145.0, r_insp[1] + 315.0))
            proj.playhead_time = 10.2
            mw._update_all_views()

        elif skey == "insp_tab_3dpos":
            lead_c = proj.tracks[0].clips[-1]
            mw.timeline_view.selected_clips = [lead_c]
            mw.inspector.set_clip(lead_c)
            mw.inspector.set_inspector_tab(2)
            zones["inspector_tabs"] = (r_insp, (r_insp[0] + 150.0, r_insp[1] + 280.0))
            proj.playhead_time = 10.6
            mw._update_all_views()

        elif skey == "insp_tab_master":
            lead_c = proj.tracks[0].clips[-1]
            mw.timeline_view.selected_clips = [lead_c]
            mw.inspector.set_clip(lead_c)
            mw.inspector.set_inspector_tab(3)
            zones["inspector_tabs"] = (r_insp, (r_insp[0] + 140.0, r_insp[1] + 260.0))
            proj.playhead_time = 11.0
            mw._update_all_views()

        elif skey in ("stage_3d_init", "stage_3d_form"):
            mw.simulator.set_advance_mode(True)
            mw.simulator.advance_stage.set_viewport_mode("3d")
            tids = [t.id for t in proj.tracks]
            proj.blocking_formations = [
                BlockingFormationClip(name="V-Formation", preset="v_shape", start_time=0.0, duration=8.0, transition_dur=1.5, positions=StageBlockingEngine.generate_formation_positions(tids, "v_shape")),
                BlockingFormationClip(name="Diamond Core", preset="diamond", start_time=12.0, duration=8.0, transition_dur=2.0, positions=StageBlockingEngine.generate_formation_positions(tids, "diamond")),
                BlockingFormationClip(name="Stacked 2-Tier", preset="stacked_2tier", start_time=22.0, duration=6.0, transition_dur=1.5, positions=StageBlockingEngine.generate_formation_positions(tids, "stacked_2tier")),
            ]
            proj._blocking_rev = getattr(proj, "_blocking_rev", 0) + 1
            proj.playhead_time = 9.5 if skey == "stage_3d_form" else 2.5
            mw._update_all_views()
            r_bt = _rect_of(mw.timeline_view.blocking_track) if getattr(mw.timeline_view, "blocking_track", None) else zones["blocking_lane"][0]
            zones["blocking_lane"] = (r_bt, (r_bt[0] + r_bt[2] * 0.45, r_bt[1] + r_bt[3] * 0.5))

        elif skey in ("teleprompter_prep", "teleprompter_move", "devices_modal", "render_modal", "upload_single_modal", "upload_batch_modal"):
            if "base" not in cached_modal_bg:
                cached_modal_bg["base"] = grab_widget_1080p(mw)

            if skey == "devices_modal" and "devices" not in cached_modal_bg:
                dev_dlg = DevicesDialog(parent=None)
                for _tm_d in dev_dlg.findChildren(_QT):
                    _tm_d.stop()
                dev_dlg.setAttribute(Qt.WidgetAttribute.WA_DontShowOnScreen, True)
                try:
                    dev_dlg._render_ports_list(mock_ports)
                    translate_widget_tree(dev_dlg)
                except Exception:
                    pass
                dev_dlg.show()
                app.processEvents()
                cached_modal_bg["devices"] = normalize_grabbed_qimage(dev_dlg.card.grab())
                dev_dlg.close()

            if skey == "upload_single_modal" and "upload_single" not in cached_modal_bg:
                from src.core.serial_uploader import SerialDeviceScanner as _SDS
                _orig_scan = _SDS.scan_ports
                _SDS.scan_ports = staticmethod(lambda *a, **k: list(mock_ports))
                up_s = UploadDialog(proj, parent=None)
                for _tm_u in up_s.findChildren(_QT):
                    _tm_u.stop()
                up_s.setAttribute(Qt.WidgetAttribute.WA_DontShowOnScreen, True)
                up_s.setFixedSize(980, 645)
                try:
                    up_s._scan_devices()
                    up_s._set_dialog_mode("single", user_initiated=True)
                    translate_widget_tree(up_s)
                except Exception as _ex:
                    print("upload_single capture warn:", _ex)
                up_s.show()
                app.processEvents()
                cached_modal_bg["upload_single"] = normalize_grabbed_qimage(up_s.card.grab())
                up_s.close()
                _SDS.scan_ports = _orig_scan

            if skey == "upload_batch_modal" and "upload_batch" not in cached_modal_bg:
                from src.core.serial_uploader import SerialDeviceScanner as _SDS
                _orig_scan = _SDS.scan_ports
                _SDS.scan_ports = staticmethod(lambda *a, **k: list(mock_ports))
                up_b = UploadDialog(proj, parent=None)
                for _tm_u in up_b.findChildren(_QT):
                    _tm_u.stop()
                up_b.setAttribute(Qt.WidgetAttribute.WA_DontShowOnScreen, True)
                up_b.setFixedSize(980, 645)
                try:
                    up_b._scan_devices()
                    up_b._set_dialog_mode("batch", user_initiated=True)
                    up_b._rebuild_routing_table()
                    up_b._auto_match_routing_rows(force=True)
                    translate_widget_tree(up_b)
                except Exception as _ex:
                    print("upload_batch capture warn:", _ex)
                up_b.show()
                app.processEvents()
                cached_modal_bg["upload_batch"] = normalize_grabbed_qimage(up_b.card.grab())
                up_b.close()
                _SDS.scan_ports = _orig_scan

        elif skey in ("canvas_pro_intro", "canvas_pro_header_xform", "canvas_pro_logo_wow"):
            from src.ui.master_canvas_studio import (
                create_master_canvas_group,
                sync_meta_to_group,
                compute_auto_fit_xform,
            )
            from src.ui.v34_dialogs import resync_canvas_clips_with_blocking

            # Temporarily unlock Canvas Pro Add-On for Chapter 9 ONLY!
            _tut_pro_unlocked["on"] = True
            os.environ["MIXTRIX_OWNER_PRO"] = "1"
            mw.simulator.refresh_owner_pro_visibility()
            mw.simulator.set_viewport_stage_mode("canvas")

            if not canvas_demo_gids:
                # Build a 5-Umbrella Stacked 2-Tier Honeycomb Wall (3 bottom + 2 top) + Costume on right
                umb_tracks = [t for t in proj.tracks if t.device_type in (DeviceType.UMBRELLA_V1, DeviceType.UMBRELLA)]
                while len(umb_tracks) < 5:
                    mw.add_track(f"Umbrella V1 {len(umb_tracks)+1}", DeviceType.UMBRELLA_V1)
                    umb_tracks = [t for t in proj.tracks if t.device_type in (DeviceType.UMBRELLA_V1, DeviceType.UMBRELLA)]
                cost_tracks = [t for t in proj.tracks if t.device_type == DeviceType.COSTUME]

                fm_wall = BlockingFormationClip(
                    name="Stacked 2-Tier Wall",
                    preset="stacked_2tier",
                    start_time=0.0,
                    duration=28.0,
                    transition_dur=1.0,
                )
                # Bottom 3 umbrellas: tight side-by-side; Top 2 umbrellas: nestled right over the seams!
                bot_xs = [-1.25, 0.0, 1.25]
                top_xs = [-0.62, 0.62]
                for ui_idx, utrk in enumerate(umb_tracks[:5]):
                    if ui_idx < 3:
                        fm_wall.set_pos(utrk.id, bot_xs[ui_idx], 0.0, 1.15, delay=0.0, facing="front")
                    else:
                        fm_wall.set_pos(utrk.id, top_xs[ui_idx - 3], 0.0, 2.22, delay=0.0, facing="front")
                for ci_idx, ctrk in enumerate(cost_tracks):
                    fm_wall.set_pos(ctrk.id, 2.65 + ci_idx * 1.1, 0.0, 0.90, delay=0.0, facing="front")

                proj.blocking_formations = [fm_wall]
                proj._blocking_rev = getattr(proj, "_blocking_rev", 0) + 1

                # Clear earlier demo clips so Master Canvas owns 0..24s cleanly across every unit
                for trk in proj.tracks:
                    trk.clips.clear()

                hdr_banner_png = os.path.join(BASE_DIR, "assets", "icons", "header_banner.png")
                g_hdr = create_master_canvas_group(
                    proj,
                    {"title": "MixTrix Header", "asset_type": "image", "asset_path": hdr_banner_png},
                    start_time=0.0,
                    force_duration=12.0,
                    target_group="all",
                )
                g_logo = create_master_canvas_group(
                    proj,
                    {"title": "MixTrix Logo Pulse", "asset_type": "video", "asset_path": mixtrix_logo_gif},
                    start_time=12.0,
                    force_duration=12.0,
                    target_group="all",
                )
                create_master_canvas_group(
                    proj,
                    {"title": "Crossfade", "asset_type": "transition", "asset_path": "crossfade", "duration": 2.0},
                    start_time=12.0,
                    target_group="all",
                )
                sx_u, sy_u, ox_u, oy_u = compute_auto_fit_xform(proj, 0.0, 12.0, target_group="umbrella")
                canvas_demo_gids["fit"] = f"{sx_u},{sy_u},{ox_u},{oy_u}"
                if g_hdr:
                    canvas_demo_gids["hdr"] = g_hdr["gid"]
                    sync_meta_to_group(
                        proj,
                        g_hdr["gid"],
                        lambda m, _s, _d: m.update({"scale_x": sx_u + 8, "scale_y": sy_u + 18, "offset_x": ox_u, "offset_y": oy_u, "rotation": 0, "mirror_h": False}),
                    )
                if g_logo:
                    canvas_demo_gids["logo"] = g_logo["gid"]
                    sync_meta_to_group(
                        proj,
                        g_logo["gid"],
                        lambda m, _s, _d: m.update({"scale_x": sx_u + 4, "scale_y": sy_u + 4, "offset_x": ox_u, "offset_y": oy_u, "pulse_enabled": True, "pulse_hz": 1.8}),
                    )
                resync_canvas_clips_with_blocking(proj)

            if hasattr(mw.simulator, "inline_canvas_stage") and mw.simulator.inline_canvas_stage is not None:
                ic = mw.simulator.inline_canvas_stage
                ic.set_split_3d_enabled(True)
                if hasattr(mw.simulator, "btn_split_3d"):
                    mw.simulator.btn_split_3d.blockSignals(True)
                    mw.simulator.btn_split_3d.setChecked(True)
                    mw.simulator.btn_split_3d.blockSignals(False)
                ic.set_active_canvas_group("all", emit_signal=False)
                if hasattr(ic, "live_3d") and hasattr(ic.live_3d, "stage_canvas"):
                    ic.live_3d.stage_canvas.cam_yaw = 0.08
                    ic.live_3d.stage_canvas.cam_pitch = 0.14
                elif hasattr(ic, "live_3d"):
                    ic.live_3d.cam_yaw = 0.08
                    ic.live_3d.cam_pitch = 0.14

            if skey in ("canvas_pro_intro", "canvas_pro_header_xform"):
                proj.playhead_time = 1.6
                if proj.tracks and proj.tracks[0].clips:
                    c0 = proj.tracks[0].clips[0]
                    mw.timeline_view.selected_clips = [c0]
                    mw.inspector.set_inspector_tab(0)
                    mw.inspector.set_clip(c0)
            else:
                proj.playhead_time = 13.6
                if proj.tracks and len(proj.tracks[0].clips) >= 2:
                    c1 = proj.tracks[0].clips[1]
                    mw.timeline_view.selected_clips = [c1]
                    mw.inspector.set_inspector_tab(0)
                    mw.inspector.set_clip(c1)

            mw._update_all_views()

        app.processEvents()

    print(f"[4/4] Rendering {total_frames} Full HD 1080p frames & encoding {os.path.basename(out_mp4)}...")
    cmd_ff = [
        ff_exe, "-y",
        "-f", "rawvideo", "-vcodec", "rawvideo",
        "-pix_fmt", "rgb24", "-s", f"{VID_W}x{VID_H}", "-r", str(FPS),
        "-i", "pipe:0",
        "-i", wav_path,
        "-c:v", "libx264", "-preset", "fast", "-crf", "20",
        "-pix_fmt", "yuv420p", "-c:a", "aac", "-b:a", "192k",
        "-movflags", "+faststart", "-shortest",
        out_mp4,
    ]
    cflags = subprocess.CREATE_NO_WINDOW if sys.platform == "win32" else 0
    proc = subprocess.Popen(cmd_ff, stdin=subprocess.PIPE, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, creationflags=cflags)

    card_img = QImage(VID_W, VID_H, QImage.Format.Format_RGB888)
    card_img.setDevicePixelRatio(1.0)
    tele_dlg_holder: Dict[str, Any] = {"dlg": None}
    cur_xy = [VID_W * 0.5, VID_H * 0.5]
    seg_ptr = 0
    row_bytes = VID_W * 3
    t_render0 = time.perf_counter()

    for fi in range(total_frames):
        t_sec = fi / float(FPS)
        global_prog = fi / float(max(1, total_frames - 1))

        if t_sec < intro_dur:
            render_intro_or_outro_card(card_img, is_intro=True, prog=t_sec / intro_dur, logo_img=logo_img, header_img=header_img)
            out_qimg = card_img
        elif t_sec >= (total_dur - outro_dur):
            render_intro_or_outro_card(card_img, is_intro=False, prog=(t_sec - (total_dur - outro_dur)) / outro_dur, logo_img=logo_img, header_img=header_img)
            out_qimg = card_img
        else:
            while seg_ptr < len(timeline_plan) - 1 and t_sec >= timeline_plan[seg_ptr]["end"]:
                seg_ptr += 1
            seg_info = timeline_plan[seg_ptr]
            skey = seg_info["scene_key"]
            seg_changed = (applied_scene["key"] != skey)
            apply_scene(skey)

            local_t = max(0.0, t_sec - seg_info["start"])
            local_dur = max(0.5, seg_info["end"] - seg_info["start"])
            seg_u = min(1.0, local_t / local_dur)

            if skey in ("teleprompter_prep", "teleprompter_move"):
                if tele_dlg_holder["dlg"] is None:
                    td = RehearsalTeleprompterDialog(mw)
                    for _tm_t in td.findChildren(_QT):
                        _tm_t.stop()
                    td.setAttribute(Qt.WidgetAttribute.WA_DontShowOnScreen, True)
                    td.resize(1120, 680)
                    translate_widget_tree(td)
                    td.show()
                    app.processEvents()
                    tele_dlg_holder["dlg"] = td

                td = tele_dlg_holder["dlg"]
                mw.is_playing = True
                sim_t = (5.6 + (local_t * 0.85) % 2.1) if skey == "teleprompter_prep" else (7.9 + (local_t * 0.95) % 4.0)
                mw.project.playhead_time = sim_t
                td._refresh_hud()
                td.stage_map.repaint()
                tele_im = normalize_grabbed_qimage(td.grab())

                base = cached_modal_bg["base"].copy()
                base.setDevicePixelRatio(1.0)
                p_m = QPainter(base)
                p_m.fillRect(0, 0, VID_W, VID_H, QColor(4, 7, 15, 165))
                ox, oy = (VID_W - tele_im.width()) // 2, (VID_H - tele_im.height()) // 2 - 22
                p_m.setPen(QPen(QColor("#38bdf8"), 2.2))
                p_m.drawRoundedRect(QRectF(ox - 2, oy - 2, tele_im.width() + 4, tele_im.height() + 4), 14, 14)
                p_m.drawImage(ox, oy, tele_im)
                p_m.end()
                if skey == "teleprompter_move" and seg_u > 0.52:
                    # Point cursor directly at the 'Fast Export MP4' button on the bottom bar!
                    zones["modal_center"] = ((ox, oy, tele_im.width(), tele_im.height()), (ox + 770.0, oy + tele_im.height() - 28.0))
                else:
                    zones["modal_center"] = ((ox, oy, tele_im.width(), tele_im.height()), (ox + 680.0, oy + 310.0))
                frame_qimg = base

            elif skey == "devices_modal":
                base = cached_modal_bg["base"].copy()
                base.setDevicePixelRatio(1.0)
                p_m = QPainter(base)
                p_m.fillRect(0, 0, VID_W, VID_H, QColor(4, 7, 15, 165))
                dv_im = cached_modal_bg["devices"]
                ox, oy = (VID_W - dv_im.width()) // 2, (VID_H - dv_im.height()) // 2 - 24
                p_m.setPen(QPen(QColor("#38bdf8"), 2.0))
                p_m.drawRoundedRect(QRectF(ox - 2, oy - 2, dv_im.width() + 4, dv_im.height() + 4), 12, 12)
                p_m.drawImage(ox, oy, dv_im)
                p_m.end()
                zones["modal_center"] = ((ox, oy, dv_im.width(), dv_im.height()), (ox + dv_im.width() * 0.62, oy + dv_im.height() * 0.34))
                frame_qimg = base

            elif skey == "render_modal":
                base = cached_modal_bg["base"].copy()
                base.setDevicePixelRatio(1.0)
                p_m = QPainter(base)
                p_m.fillRect(0, 0, VID_W, VID_H, QColor(4, 7, 15, 165))
                rw, rh = render_card_qimg.width(), render_card_qimg.height()
                sc_img = render_card_qimg.scaled(int(rw * 1.25), int(rh * 1.25), Qt.AspectRatioMode.KeepAspectRatio, Qt.TransformationMode.SmoothTransformation)
                sc_img.setDevicePixelRatio(1.0)
                ox, oy = (VID_W - sc_img.width()) // 2, (VID_H - sc_img.height()) // 2 - 24
                p_m.drawImage(ox, oy, sc_img)
                p_m.end()
                zones["modal_center"] = ((ox, oy, sc_img.width(), sc_img.height()), (ox + sc_img.width() * 0.62, oy + sc_img.height() * 0.36))
                frame_qimg = base

            elif skey in ("upload_single_modal", "upload_batch_modal"):
                base = cached_modal_bg["base"].copy()
                base.setDevicePixelRatio(1.0)
                p_m = QPainter(base)
                p_m.fillRect(0, 0, VID_W, VID_H, QColor(4, 7, 15, 165))
                up_im = cached_modal_bg["upload_single" if skey == "upload_single_modal" else "upload_batch"]
                ox, oy = (VID_W - up_im.width()) // 2, (VID_H - up_im.height()) // 2 - 24
                p_m.setPen(QPen(QColor("#38bdf8"), 2.0))
                p_m.drawRoundedRect(QRectF(ox - 2, oy - 2, up_im.width() + 4, up_im.height() + 4), 12, 12)
                p_m.drawImage(ox, oy, up_im)
                p_m.end()
                zones["modal_center"] = ((ox, oy, up_im.width(), up_im.height()), (ox + up_im.width() * 0.56, oy + up_im.height() * 0.48))
                frame_qimg = base

            else:
                mw.is_playing = True
                # True 1:1 native 25 FPS smooth real-time playback (ZERO frame skipping!)
                nxt_t = float(mw.project.playhead_time) + (1.0 / float(FPS))
                if nxt_t > 21.5:
                    nxt_t = 0.4 + (nxt_t - 21.5)
                mw.project.playhead_time = nxt_t

                # Dynamically animate Inspector & Stage preview effects per tab at full framerate!
                if skey == "insp_tab_colorfx" and mw.project.tracks and mw.project.tracks[0].clips:
                    lc = mw.project.tracks[0].clips[-1]
                    if local_t > 3.0:
                        lc.color1 = (255, 0, 140)
                        lc.color2 = (56, 189, 248)
                        lc.speed = 2.4
                elif skey in ("stage_3d_init", "stage_3d_form") and hasattr(mw.simulator, "advance_stage"):
                    sc_3d = mw.simulator.advance_stage.stage_canvas
                    sc_3d.cam_yaw = math.sin(t_sec * 0.45) * 0.58
                    sc_3d.cam_pitch = 0.24 + 0.10 * math.sin(t_sec * 0.35)
                elif skey in ("canvas_pro_intro", "canvas_pro_header_xform", "canvas_pro_logo_wow") and hasattr(mw.simulator, "inline_canvas_stage"):
                    from src.ui.master_canvas_studio import sync_meta_to_group
                    from src.ui.v34_dialogs import resync_canvas_clips_with_blocking
                    ic = mw.simulator.inline_canvas_stage
                    if hasattr(ic, "live_3d") and hasattr(ic.live_3d, "stage_canvas"):
                        ic.live_3d.stage_canvas.cam_yaw = math.sin(local_t * 0.42) * 0.22
                    elif hasattr(ic, "live_3d"):
                        ic.live_3d.cam_yaw = math.sin(local_t * 0.42) * 0.22
                    if skey == "canvas_pro_intro":
                        mw.project.playhead_time = 0.6 + (local_t * 1.0) % 10.0
                    elif skey == "canvas_pro_header_xform":
                        mw.project.playhead_time = 0.8 + (local_t * 1.0) % 10.0
                        gid_h = canvas_demo_gids.get("hdr")
                        if gid_h:
                            fit_parts = [int(v) for v in canvas_demo_gids.get("fit", "55,55,0,18").split(",")]
                            bx_s, by_s, b_ox, b_oy = fit_parts[0], fit_parts[1], fit_parts[2], fit_parts[3]
                            # Cycle cleanly through Zoom -> Pan -> Rotate -> Mirror right over U1..U5!
                            if seg_u < 0.30:
                                u_z = seg_u / 0.30
                                sc_x = int(round((bx_s + 8) + 34 * math.sin(u_z * math.pi)))
                                sc_y = int(round((by_s + 18) + 34 * math.sin(u_z * math.pi)))
                                ox_v, oy_v, rot_v, mir_v = b_ox, b_oy, 0, False
                            elif seg_u < 0.58:
                                u_p = (seg_u - 0.30) / 0.28
                                sc_x, sc_y = bx_s + 10, by_s + 20
                                ox_v = int(round(b_ox + 22 * math.sin(u_p * 2.0 * math.pi)))
                                oy_v, rot_v, mir_v = b_oy, 0, False
                            elif seg_u < 0.82:
                                u_r = (seg_u - 0.58) / 0.24
                                sc_x, sc_y, ox_v, oy_v = bx_s + 10, by_s + 20, b_ox, b_oy
                                rot_v = int(round(26 * math.sin(u_r * 2.0 * math.pi)))
                                mir_v = False
                            else:
                                sc_x, sc_y, ox_v, oy_v, rot_v, mir_v = bx_s + 8, by_s + 18, b_ox, b_oy, 0, True
                            sync_meta_to_group(
                                mw.project,
                                gid_h,
                                lambda m, _s, _d, sx=sc_x, sy=sc_y, x=ox_v, y=oy_v, r=rot_v, mr=mir_v: m.update(
                                    {"scale_x": sx, "scale_y": sy, "offset_x": x, "offset_y": y, "rotation": r, "mirror_h": mr}
                                ),
                            )
                            resync_canvas_clips_with_blocking(mw.project)
                            if hasattr(mw.inspector, "slider_canvas_zoom"):
                                mw.inspector.slider_canvas_zoom.blockSignals(True)
                                mw.inspector.slider_canvas_zoom.setValue(sc_x)
                                mw.inspector.lbl_canvas_zoom.setText(f"{sc_x}%")
                                mw.inspector.slider_canvas_zoom.blockSignals(False)
                            if hasattr(mw.inspector, "slider_canvas_rot"):
                                mw.inspector.slider_canvas_rot.blockSignals(True)
                                mw.inspector.slider_canvas_rot.setValue(rot_v)
                                mw.inspector.lbl_canvas_rot.setText(f"{rot_v}°")
                                mw.inspector.slider_canvas_rot.blockSignals(False)
                            if hasattr(mw.inspector, "chk_canvas_mirror"):
                                mw.inspector.chk_canvas_mirror.blockSignals(True)
                                mw.inspector.chk_canvas_mirror.setChecked(mir_v)
                                mw.inspector.chk_canvas_mirror.blockSignals(False)
                    else:
                        # MixTrix Logo Pulse (12..24s) with Stage-Fit + Live Keyframe Zoom & Beat Pulse WOW Motion!
                        mw.project.playhead_time = 12.6 + (local_t * 1.0) % 10.5
                        gid_l = canvas_demo_gids.get("logo")
                        if gid_l:
                            fit_parts = [int(v) for v in canvas_demo_gids.get("fit", "55,55,0,18").split(",")]
                            bx_s, b_ox, b_oy = fit_parts[0], fit_parts[2], fit_parts[3]
                            sc_l = int(round((bx_s + 2) + 18 * (0.5 - 0.5 * math.cos(local_t * 1.4))))
                            sync_meta_to_group(
                                mw.project,
                                gid_l,
                                lambda m, _s, _d, sl=sc_l, x=b_ox, y=b_oy: m.update(
                                    {"scale_x": sl, "scale_y": sl, "offset_x": x, "offset_y": y, "pulse_enabled": True, "pulse_hz": 2.0}
                                ),
                            )
                            resync_canvas_clips_with_blocking(mw.project)
                            if hasattr(mw.inspector, "slider_canvas_zoom"):
                                mw.inspector.slider_canvas_zoom.blockSignals(True)
                                mw.inspector.slider_canvas_zoom.setValue(sc_l)
                                mw.inspector.lbl_canvas_zoom.setText(f"{sc_l}%")
                                mw.inspector.slider_canvas_zoom.blockSignals(False)

                t_cur = float(mw.project.playhead_time)
                mw.timeline_toolbar.set_playhead_time(t_cur)
                mw.timeline_view.set_playhead_time(t_cur)
                mw._render_current_frame()
                if seg_changed:
                    translate_widget_tree(mw)
                frame_qimg = grab_widget_1080p(mw)

            spot_rect, tgt_xy = zones.get(seg_info["zone"], (None, (VID_W * 0.5, VID_H * 0.5)))

            if skey == "dev_menu":
                p_ov = QPainter(frame_qimg)
                draw_device_dropdown_popup(p_ov, float(r_tb[0] + 6), float(r_tb[1] + r_tb[3] + 2), highlight_idx=0)
                p_ov.end()
            elif skey == "drag_drop_lib":
                e = 0.5 - 0.5 * math.cos(min(1.0, seg_u * 1.25) * math.pi)
                dx = 155.0 + (540.0 - 155.0) * e
                dy = 310.0 + (r_tv[1] + 72.0 - 310.0) * e - math.sin(e * math.pi) * 65.0
                tgt_xy = (dx, dy)
                cur_xy[0], cur_xy[1] = dx, dy
                p_ov = QPainter(frame_qimg)
                draw_floating_drag_card(p_ov, dx, dy, "Aurora Flow", drag_thumb_qimg, "DRAG & DROP TO TRACK")
                p_ov.end()
            elif skey == "clips_vdup":
                e = 0.5 - 0.5 * math.cos(min(1.0, seg_u * 1.3) * math.pi)
                gx = float(r_tv[0] + 440)
                gy = float(r_tv[1] + 92) + e * 155.0
                tgt_xy = (gx, gy)
                cur_xy[0], cur_xy[1] = gx, gy
                n_ghosts = 1 if e < 0.35 else (2 if e < 0.7 else 3)
                lane_ys = [float(r_tv[1] + 102 + k * 58) for k in range(n_ghosts)]
                p_ov = QPainter(frame_qimg)
                draw_vertical_dup_ghosts(p_ov, float(r_tv[0] + 280), gy, 240.0, lane_ys)
                p_ov.end()
            elif skey in ("canvas_pro_header_xform", "canvas_pro_logo_wow"):
                if skey == "canvas_pro_header_xform":
                    if seg_u < 0.30:
                        feat_lbl = "✦ EXAMPLE BANNER — LIVE ZOOM & VIEWPORT ZOOM"
                        tgt_xy = (float(r_sim[0] + 420), float(r_sim[1] + 58))
                    elif seg_u < 0.58:
                        feat_lbl = "✦ EXAMPLE BANNER — FREE 2D PAN & LOCK RIG"
                        tgt_xy = (float(r_sim[0] + 295), float(r_sim[1] + 58))
                    elif seg_u < 0.82:
                        feat_lbl = "✦ EXAMPLE BANNER — VISUAL ROTATION HANDLE"
                        tgt_xy = (float(r_sim[0] + 250), float(r_sim[1] + 165))
                    else:
                        feat_lbl = "✦ EXAMPLE BANNER — MASTER CANVAS CROSSFADE"
                        tgt_xy = (float(r_tv[0] + 380), float(r_tv[1] + 62))
                else:
                    feat_lbl = "✦ EXAMPLE GIANT LOGO — KEYFRAMES & WOW PULSE"
                    tgt_xy = (float(r_insp[0] + 135), float(r_insp[1] + 268))

                p_ov = QPainter(frame_qimg)
                p_ov.setRenderHint(QPainter.RenderHint.Antialiasing, True)
                f_fb = QFont("Inter", 11, QFont.Weight.Bold)
                p_ov.setFont(f_fb)
                bw_f = max(320.0, float(p_ov.fontMetrics().horizontalAdvance(feat_lbl) + 34))
                bx_f = float(r_sim[0] + (r_sim[2] - bw_f) * 0.5)
                by_f = float(r_sim[1] + r_sim[3] - 42)
                pill_f = QRectF(bx_f, by_f, bw_f, 30.0)
                p_ov.setBrush(QColor(8, 15, 32, 232))
                p_ov.setPen(QPen(QColor("#e879f9"), 1.8))
                p_ov.drawRoundedRect(pill_f, 15.0, 15.0)
                p_ov.setPen(QColor("#f8fafc"))
                p_ov.drawText(pill_f, Qt.AlignmentFlag.AlignCenter, feat_lbl)
                p_ov.end()

            if skey not in ("drag_drop_lib", "clips_vdup"):
                wob_x = math.sin(t_sec * 1.8) * 14.0
                wob_y = math.cos(t_sec * 1.4) * 8.0
                cur_xy[0] += ((tgt_xy[0] + wob_x) - cur_xy[0]) * 0.18
                cur_xy[1] += ((tgt_xy[1] + wob_y) - cur_xy[1]) * 0.18

            click_pulse = (local_t - 0.35) / 0.55 if 0.35 <= local_t <= 0.90 else 0.0
            sub_txt = pick_active_phrase(seg_info["phrases"], local_t, seg_info["vo_dur"])

            draw_spotlight_and_hud(
                frame_qimg,
                chapter_num=seg_info["ch_num"],
                total_chapters=total_chapters,
                chapter_title=seg_info["ch_title"],
                subtitle=sub_txt,
                spotlight_rect=spot_rect,
                callout_label=seg_info["callout"],
                cursor_xy=(cur_xy[0], cur_xy[1]),
                click_pulse=click_pulse,
                global_prog=global_prog,
                t_sec=t_sec,
                is_pro_badge=(skey in ("canvas_pro_intro", "canvas_pro_header_xform", "canvas_pro_logo_wow")),
            )
            out_qimg = frame_qimg

        bpl = out_qimg.bytesPerLine()
        raw = out_qimg.bits().tobytes()
        if bpl == row_bytes:
            proc.stdin.write(raw)
        else:
            for y in range(VID_H):
                proc.stdin.write(raw[y * bpl : y * bpl + row_bytes])

        if (fi + 1) % 250 == 0 or fi == total_frames - 1:
            el = max(0.05, time.perf_counter() - t_render0)
            print(f"      Rendered {fi+1}/{total_frames} frames ({(fi+1)*100.0/total_frames:.0f}%, {(fi+1)/el:.1f} FPS)")

    if proc.stdin:
        proc.stdin.close()
    proc.wait(timeout=60)
    _pro_lic.is_owner_pro_enabled = _orig_owner_check
    os.environ["MIXTRIX_OWNER_PRO"] = "0"
    if tele_dlg_holder["dlg"] is not None:
        tele_dlg_holder["dlg"].close()
    mw.close()
    set_dont_show_tutorial(not orig_show_tut)
    set_language("id")
    shutil.rmtree(tmp_dir, ignore_errors=True)

    size_mb = os.path.getsize(out_mp4) / (1024.0 * 1024.0)
    chap_starts = {}
    for _tp in timeline_plan:
        if _tp["ch_num"] not in chap_starts:
            chap_starts[_tp["ch_num"]] = (round(_tp["start"], 1), _tp["ch_title"])
    print("CHAPTER_STARTS:", chap_starts)
    inst_tut = os.path.join(BASE_DIR, "assets", "tutorials", "mixtrix_tutorial.mp4")
    shutil.copy2(out_mp4, inst_tut)
    print(f"INSTALLED_TUTORIAL -> {inst_tut} ({os.path.getsize(inst_tut) / (1024.0 * 1024.0):.1f} MB)")
    print(f"\nDONE in {time.perf_counter() - t_all:.1f}s -> {out_mp4} ({size_mb:.1f} MB)")


if __name__ == "__main__":
    main()
