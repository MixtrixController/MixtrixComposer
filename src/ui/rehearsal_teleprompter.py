"""
Stage Teleprompter — Dancer Rehearsal Monitor for MixTrix Composer:
Full-screenable studio monitor synchronized with MainWindow playback:
- Exact movement timing synced 1:1 with StageBlockingEngine yellow transition gaps [prev.end .. curr.start]
- Steady dancer cues without beat-by-beat flickering or preset names (DIAM / SIAP PINDAH / PINDAH)
- Flexible count formatting (1 Ketukan, 1×2, 1×4, 1×8, 2×8, ...)
- Full Multi-Language support (Indonesian & English via src.core.i18n.tr)
- Fast & lightweight 720p MP4 export with audio for WhatsApp/phone dancer rehearsal
- Rock-solid Space Play/Pause even in Fullscreen (NoFocus buttons + window QShortcut)
"""

import math
import os
import shutil
import subprocess
import sys
import time
from typing import Any, Dict, List, Optional, Tuple

from PySide6.QtCore import Qt, QPointF, QRectF, QSize, QTimer
from PySide6.QtGui import QColor, QFont, QImage, QKeyEvent, QKeySequence, QPainter, QPen, QPolygonF, QShortcut
from PySide6.QtWidgets import (
    QApplication,
    QDialog,
    QFileDialog,
    QFrame,
    QHBoxLayout,
    QLabel,
    QMessageBox,
    QProgressDialog,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from ..core.blocking import StageBlockingEngine
from ..core.i18n import tr
from .vector_icons import make_ui_icon, make_vector_pixmap

_DANCER_COLORS = [
    "#38bdf8", "#f472b6", "#34d399", "#fbbf24", "#a78bfa",
    "#fb7185", "#22d3ee", "#f97316", "#4ade80", "#e879f9",
]


def _fmt_dance_beats(raw_beats: float) -> str:
    """Snaps raw beat counts cleanly to natural dancer phrasing (1 Ketukan, 1×2, 1×4, 1×8, 1×8 + 1×4, 2×8, ...)."""
    rb = max(0.5, float(raw_beats))
    if rb < 1.4:
        return tr("1 Ketukan", "1 Count")
    if rb < 2.8:
        return "1×2"
    if rb < 5.2:
        return "1×4"
    if rb < 6.6:
        return tr("6 Ketukan", "6 Counts")
    if rb < 9.5:
        return "1×8"
    b = int(round(rb))
    q, r = divmod(b, 8)
    if r <= 1:
        return f"{q}×8"
    if r == 7:
        return f"{q + 1}×8"
    if r in (2, 3):
        return f"{q}×8 + 1×2"
    return f"{q}×8 + 1×4"


def evaluate_teleprompter_state(project, bpm: float, t: float) -> Dict[str, Any]:
    """
    Computes exact Stage Teleprompter state at time `t`, synced 1:1 with StageBlockingEngine:
    - Movement ("PINDAH ...") occurs ONLY during the yellow transition gap [prev.end_time .. curr.start_time].
    - Preparation ("SIAP PINDAH ...") occurs right before prev.end_time (up to 1×8 or hold length).
    - Holding ("DIAM ...") occurs inside any formation box before preparation or after arriving at the last formation.
    """
    beat_sec = 60.0 / max(40.0, float(bpm or 120.0))
    tracks = list(getattr(project, "tracks", None) or [])
    tids = [tr_m.id for tr_m in tracks]
    formations = sorted(getattr(project, "blocking_formations", None) or [], key=lambda f: f.start_time)
    pos_map = StageBlockingEngine.sample_positions_at(formations, tids, t) if tids else {}

    # Active cue marker
    markers = sorted(getattr(project, "markers", None) or [], key=lambda m: m.time_sec)
    cur_marker = None
    for m in markers:
        if m.time_sec <= t + 0.05:
            cur_marker = m
    cue_txt = f"{cur_marker.label}  •  {bpm:.0f} BPM" if cur_marker else f"{bpm:.0f} BPM"

    dancers = []
    for idx, tr_m in enumerate(tracks):
        xyz = pos_map.get(tr_m.id, ((idx - (len(tracks) - 1) * 0.5) * 1.4, 0.0, 1.8, 0.0))
        dancers.append((tr_m.id, tr_m.name, float(xyz[0]), float(xyz[1]), _DANCER_COLORS[idx % len(_DANCER_COLORS)]))

    next_targets: Dict[str, Tuple[float, float]] = {}
    show_arrows = False

    if not formations:
        return {
            "dancers": dancers,
            "next_targets": next_targets,
            "show_arrows": False,
            "cue_txt": cue_txt,
            "state": "empty",
            "icon_kind": "teleprompter",
            "icon_col": "#38bdf8",
            "bg": "#0b1528",
            "border": "#26395c",
            "text_col": "#94a3b8",
            "font_px": 14,
            "banner_text": tr(
                "Tambahkan Blocking 3D di timeline untuk panduan hitungan penari",
                "Add 3D Stage Blocking on the timeline for dancer 8-count cues",
            ),
        }

    # Build list of real transition gaps [prev.end_time .. curr.start_time]
    # (exact same intervals where StageBlockingEngine interpolates dancer movement!)
    transitions = []
    for i in range(len(formations) - 1):
        prev_f = formations[i]
        curr_f = formations[i + 1]
        ts = float(prev_f.end_time)
        te = float(curr_f.start_time)
        if te > ts + 1e-3:
            transitions.append((ts, te, prev_f, curr_f))

    # 1. Check if `t` is currently inside an active movement gap [ts .. te)
    for ts, te, _prev_f, curr_f in transitions:
        if ts - 1e-4 <= t < te - 1e-4:
            show_arrows = True
            for tid in tids:
                pt = curr_f.positions.get(tid)
                if isinstance(pt, dict):
                    next_targets[tid] = (float(pt.get("x", 0.0)), float(pt.get("y", 0.0)))
            move_beats = max(0.5, (te - ts) / beat_sec)
            move_str = _fmt_dance_beats(move_beats)
            return {
                "dancers": dancers,
                "next_targets": next_targets,
                "show_arrows": True,
                "cue_txt": cue_txt,
                "state": "moving",
                "icon_kind": "bolt",
                "icon_col": "#f472b6",
                "bg": "#3b0724",
                "border": "#ec4899",
                "text_col": "#fce7f3",
                "font_px": 22,
                "banner_text": tr(f"PINDAH {move_str}", f"MOVE {move_str}"),
            }

    # 2. Otherwise dancers are HOLDING — find the next upcoming transition gap (ts > t)
    nxt_trans = next(((ts, te, pf, cf) for ts, te, pf, cf in transitions if ts > t + 1e-4), None)
    if nxt_trans is not None:
        ts, _te, prev_f, curr_f = nxt_trans
        dt_to_move = max(0.0, ts - t)
        beats_left = max(1, int(math.ceil(dt_to_move / beat_sec)))
        hold_beats = max(0.5, max(0.0, ts - float(prev_f.start_time)) / beat_sec)
        prep_beats = min(8.0, hold_beats)

        if beats_left <= int(math.ceil(prep_beats)):
            show_arrows = True
            for tid in tids:
                pt = curr_f.positions.get(tid)
                if isinstance(pt, dict):
                    next_targets[tid] = (float(pt.get("x", 0.0)), float(pt.get("y", 0.0)))
            prep_str = _fmt_dance_beats(prep_beats)
            return {
                "dancers": dancers,
                "next_targets": next_targets,
                "show_arrows": True,
                "cue_txt": cue_txt,
                "state": "prep",
                "icon_kind": "warning",
                "icon_col": "#fbbf24",
                "bg": "#422006",
                "border": "#f59e0b",
                "text_col": "#fef3c7",
                "font_px": 21,
                "banner_text": tr(f"SIAP PINDAH BLOCKING {prep_str}", f"READY TO MOVE {prep_str}"),
            }
        else:
            bars8_left = max(2, int(math.ceil(beats_left / 8.0)))
            return {
                "dancers": dancers,
                "next_targets": next_targets,
                "show_arrows": False,
                "cue_txt": cue_txt,
                "state": "hold",
                "icon_kind": "check",
                "icon_col": "#34d399",
                "bg": "#0c1b2e",
                "border": "#0284c7",
                "text_col": "#e0f2fe",
                "font_px": 20,
                "banner_text": tr(
                    f"DIAM   •   Pindah Blocking dalam {bars8_left}×8",
                    f"HOLD   •   Move Blocking in {bars8_left}×8",
                ),
            }

    # 3. No more upcoming transitions -> Final Hold
    return {
        "dancers": dancers,
        "next_targets": next_targets,
        "show_arrows": False,
        "cue_txt": cue_txt,
        "state": "final_hold",
        "icon_kind": "check",
        "icon_col": "#34d399",
        "bg": "#0c1b2e",
        "border": "#0284c7",
        "text_col": "#e0f2fe",
        "font_px": 20,
        "banner_text": tr("DIAM DI POSISI", "HOLD POSITION"),
    }


def paint_stage_map(
    p: QPainter,
    rect: QRectF,
    dancers: List[Tuple[str, str, float, float, str]],
    next_targets: Dict[str, Tuple[float, float]],
    show_arrows: bool,
    stage_w: float = 10.0,
    stage_d: float = 6.0,
):
    """Shared crisp top-down stage map painter (used by both live widget & fast MP4 exporter)."""
    w, h = rect.width(), rect.height()
    margin_x = max(20.0, w * 0.04)
    margin_y = 30.0
    stage_rect = QRectF(
        rect.left() + margin_x,
        rect.top() + margin_y,
        max(60.0, w - 2.0 * margin_x),
        max(60.0, h - 2.0 * margin_y),
    )

    def _to_px(x_m: float, y_m: float) -> QPointF:
        nx = 0.5 + (x_m / max(2.0, stage_w))
        ny = 0.5 - (y_m / max(2.0, stage_d))
        return QPointF(stage_rect.left() + nx * stage_rect.width(), stage_rect.top() + ny * stage_rect.height())

    # Stage border & grid
    p.setPen(QPen(QColor("#1e3054"), 1.6))
    p.setBrush(QColor("#0b1222"))
    p.drawRoundedRect(stage_rect, 14.0, 14.0)

    p.setPen(QPen(QColor(34, 54, 92, 115), 1.0, Qt.PenStyle.DotLine))
    for i in range(1, 10):
        gx = stage_rect.left() + (stage_rect.width() * i) / 10.0
        p.drawLine(QPointF(gx, stage_rect.top()), QPointF(gx, stage_rect.bottom()))
    for j in range(1, 6):
        gy = stage_rect.top() + (stage_rect.height() * j) / 6.0
        p.drawLine(QPointF(stage_rect.left(), gy), QPointF(stage_rect.right(), gy))

    # Center stage crosshair
    p.setPen(QPen(QColor(56, 189, 248, 45), 1.2, Qt.PenStyle.DashLine))
    cx_s = stage_rect.center().x()
    cy_s = stage_rect.center().y()
    p.drawLine(QPointF(cx_s, stage_rect.top() + 8), QPointF(cx_s, stage_rect.bottom() - 8))
    p.drawLine(QPointF(stage_rect.left() + 8, cy_s), QPointF(stage_rect.right() - 8, cy_s))

    # Backstage & Audience labels
    f_lbl = QFont("Inter", 10, QFont.Weight.Bold)
    f_lbl.setLetterSpacing(QFont.SpacingType.AbsoluteSpacing, 2.2)
    p.setFont(f_lbl)
    p.setPen(QColor("#64748b"))
    p.drawText(
        QRectF(stage_rect.left(), rect.top() + 4, stage_rect.width(), 22),
        Qt.AlignmentFlag.AlignCenter,
        tr("BELAKANG PANGGUNG  •  BACKSTAGE", "BACKSTAGE  •  UPSTAGE"),
    )
    p.setPen(QColor("#38bdf8"))
    p.drawText(
        QRectF(stage_rect.left(), stage_rect.bottom() + 4, stage_rect.width(), 22),
        Qt.AlignmentFlag.AlignCenter,
        tr("ARAH PENONTON  •  FRONT STAGE", "AUDIENCE  •  DOWNSTAGE"),
    )

    # Movement arrows
    if show_arrows and next_targets:
        for tid, _name, x, y, col_hex in dancers:
            tgt = next_targets.get(tid)
            if not tgt:
                continue
            tx, ty = tgt
            if math.hypot(tx - x, ty - y) < 0.20:
                continue
            p0 = _to_px(x, y)
            p1 = _to_px(tx, ty)
            col = QColor(col_hex)
            col.setAlpha(215)
            p.setPen(QPen(col, 2.6, Qt.PenStyle.DashLine))
            p.drawLine(p0, p1)

            p.setPen(QPen(col, 1.5, Qt.PenStyle.DashLine))
            p.setBrush(QColor(col.red(), col.green(), col.blue(), 36))
            p.drawEllipse(p1, 16.0, 16.0)

            ang = math.atan2(p1.y() - p0.y(), p1.x() - p0.x())
            ah = 11.5
            a1 = QPointF(p1.x() - ah * math.cos(ang - 0.42), p1.y() - ah * math.sin(ang - 0.42))
            a2 = QPointF(p1.x() - ah * math.cos(ang + 0.42), p1.y() - ah * math.sin(ang + 0.42))
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(col)
            p.drawPolygon(QPolygonF([p1, a1, a2]))

    # Dancer badges
    rad = max(18.0, min(28.0, min(stage_rect.width(), stage_rect.height()) * 0.06))
    f_num = QFont("Inter", int(round(rad * 0.65)), QFont.Weight.ExtraBold)
    f_name = QFont("Inter", 9, QFont.Weight.Bold)
    for idx, (_tid, name, x, y, col_hex) in enumerate(dancers):
        pt = _to_px(x, y)
        c = QColor(col_hex)
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QColor(c.red(), c.green(), c.blue(), 55))
        p.drawEllipse(pt, rad * 1.40, rad * 1.40)
        p.setPen(QPen(QColor("#ffffff"), 2.0))
        p.setBrush(c)
        p.drawEllipse(pt, rad, rad)
        p.setFont(f_num)
        p.setPen(QColor("#060a14"))
        p.drawText(QRectF(pt.x() - rad, pt.y() - rad, rad * 2, rad * 2), Qt.AlignmentFlag.AlignCenter, str(idx + 1))
        p.setFont(f_name)
        p.setPen(QColor("#e2e8f0"))
        p.drawText(QRectF(pt.x() - 56, pt.y() + rad + 4, 112, 18), Qt.AlignmentFlag.AlignCenter, name[:15])


def render_teleprompter_frame(img: QImage, project, bpm: float, t: float) -> QImage:
    """Renders a crisp 720p Stage Teleprompter frame directly into `img` (RGB888) for ultra-fast MP4 export."""
    w, h = float(img.width()), float(img.height())
    st = evaluate_teleprompter_state(project, bpm, t)
    img.fill(QColor("#050811"))
    p = QPainter(img)
    p.setRenderHint(QPainter.RenderHint.Antialiasing, True)

    # Top HUD bar
    hud_r = QRectF(20, 14, w - 40, 62)
    p.setPen(QPen(QColor("#1f3052"), 1.4))
    p.setBrush(QColor("#0c1324"))
    p.drawRoundedRect(hud_r, 11, 11)

    p.drawPixmap(34, 30, make_vector_pixmap("teleprompter", 28, "#38bdf8"))
    mins = int(max(0.0, t) // 60)
    secs = max(0.0, t) % 60.0
    p.setFont(QFont("Consolas", 26, QFont.Weight.Bold))
    p.setPen(QColor("#38bdf8"))
    p.drawText(QRectF(74, 14, 240, 62), Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignLeft, f"{mins:02d}:{secs:05.2f}")

    p.setFont(QFont("Inter", 13, QFont.Weight.Bold))
    p.setPen(QColor("#94a3b8"))
    p.drawText(
        QRectF(320, 14, w - 640, 62),
        Qt.AlignmentFlag.AlignCenter,
        str(getattr(project, "name", "MixTrix Rehearsal") or "MixTrix Rehearsal").upper(),
    )

    p.setFont(QFont("Inter", 13, QFont.Weight.Bold))
    p.setPen(QColor("#e0f2fe"))
    p.drawText(QRectF(w - 300, 14, 266, 62), Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignRight, st["cue_txt"])

    # Steady Alert Banner
    ban_r = QRectF(20, 86, w - 40, 56)
    p.setPen(QPen(QColor(st["border"]), 2.0))
    p.setBrush(QColor(st["bg"]))
    p.drawRoundedRect(ban_r, 11, 11)
    p.setFont(QFont("Inter", st["font_px"], QFont.Weight.ExtraBold))
    p.setPen(QColor(st["text_col"]))
    p.drawText(ban_r, Qt.AlignmentFlag.AlignCenter, st["banner_text"])

    # Stage Map
    map_r = QRectF(10, 148, w - 20, h - 158)
    paint_stage_map(p, map_r, st["dancers"], st["next_targets"], st["show_arrows"])
    p.end()
    return img


class _StageMapCanvas(QWidget):
    """Top-down interactive dancer position map with live movement arrows to next formation."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setMinimumHeight(340)
        self.dancers: List[Tuple[str, str, float, float, str]] = []
        self.next_targets: Dict[str, Tuple[float, float]] = {}
        self.show_arrows: bool = False

    def update_positions(self, dancers, next_targets, show_arrows: bool):
        self.dancers = dancers
        self.next_targets = next_targets
        self.show_arrows = show_arrows
        self.update()

    def paintEvent(self, event):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        p.fillRect(self.rect(), QColor("#060a14"))
        paint_stage_map(p, QRectF(self.rect()), self.dancers, self.next_targets, self.show_arrows)
        p.end()


def _resolve_ffmpeg_exe() -> Optional[str]:
    app_dir = os.path.dirname(os.path.abspath(sys.executable)) if getattr(sys, "frozen", False) else os.getcwd()
    local_ff = os.path.join(app_dir, "ffmpeg.exe")
    if os.path.exists(local_ff):
        return local_ff
    ff = shutil.which("ffmpeg")
    if ff:
        return ff
    try:
        import imageio_ffmpeg
        return imageio_ffmpeg.get_ffmpeg_exe()
    except Exception:
        return None


class RehearsalTeleprompterDialog(QDialog):
    """Fullscreen-ready Stage Teleprompter Monitor with crisp vector icons, fast MP4 export & full ID/EN support."""

    def __init__(self, main_window, parent=None):
        super().__init__(parent or main_window)
        self.mw = main_window
        self.setWindowTitle(tr("Stage Teleprompter — Monitor Latihan Penari", "Stage Teleprompter — Dancer Rehearsal Monitor"))
        self.setWindowIcon(make_ui_icon("teleprompter", 20, "#38bdf8"))
        self.resize(1040, 700)
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        self.setStyleSheet("""
            QDialog { background-color: #050811; color: #f8fafc; }
            QFrame#hudBar { background: #0c1324; border: 1px solid #1f3052; border-radius: 11px; }
            QFrame#alertBanner { background: #0d1a30; border: 2px solid #0284c7; border-radius: 11px; }
            QPushButton { background: #111b30; color: #e2e8f0; border: 1px solid #263a60; border-radius: 8px; padding: 8px 16px; font-weight: 700; font-size: 12px; }
            QPushButton:hover { border-color: #38bdf8; color: #ffffff; background: #162440; }
        """)

        lay = QVBoxLayout(self)
        lay.setContentsMargins(18, 14, 18, 14)
        lay.setSpacing(10)

        # Top HUD Bar: Monitor Icon + Timecode + Cue/BPM Pill
        hud = QFrame(self)
        hud.setObjectName("hudBar")
        top_row = QHBoxLayout(hud)
        top_row.setContentsMargins(14, 10, 14, 10)
        top_row.setSpacing(12)

        ic_mon = QLabel(hud)
        ic_mon.setPixmap(make_vector_pixmap("teleprompter", 28, "#38bdf8"))
        top_row.addWidget(ic_mon)

        self.lbl_time = QLabel("00:00.00", hud)
        self.lbl_time.setStyleSheet("font-size: 34px; font-weight: 800; color: #38bdf8; font-family: Consolas, monospace; background: transparent;")
        top_row.addWidget(self.lbl_time)

        top_row.addStretch()

        cue_wrap = QHBoxLayout()
        cue_wrap.setSpacing(7)
        ic_cue = QLabel(hud)
        ic_cue.setPixmap(make_vector_pixmap("bolt", 16, "#38bdf8"))
        cue_wrap.addWidget(ic_cue)
        self.lbl_cue = QLabel("120 BPM", hud)
        self.lbl_cue.setMinimumWidth(145)
        self.lbl_cue.setAlignment(Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignLeft)
        self.lbl_cue.setStyleSheet("font-size: 13.5px; font-weight: 800; color: #e0f2fe; background: transparent; padding-right: 4px;")
        cue_wrap.addWidget(self.lbl_cue)
        self.cue_frame = QFrame(hud)
        self.cue_frame.setObjectName("cueBox")
        self.cue_frame.setStyleSheet(
            "QFrame#cueBox { background: #101d36; border: 1px solid #263f6e; border-radius: 8px; padding: 4px 12px; } "
            "QFrame#cueBox QLabel { border: none; background: transparent; }"
        )
        self.cue_frame.setLayout(cue_wrap)
        top_row.addWidget(self.cue_frame)

        lay.addWidget(hud)

        # Steady Status Banner with Vector Icon
        self.banner_frame = QFrame(self)
        self.banner_frame.setObjectName("alertBanner")
        self.banner_frame.setFixedHeight(56)
        b_lay = QHBoxLayout(self.banner_frame)
        b_lay.setContentsMargins(16, 4, 16, 4)
        b_lay.setSpacing(10)
        b_lay.addStretch()
        self.lbl_banner_icon = QLabel(self.banner_frame)
        self.lbl_banner_icon.setPixmap(make_vector_pixmap("target", 22, "#38bdf8"))
        self.lbl_banner_icon.setStyleSheet("background: transparent;")
        b_lay.addWidget(self.lbl_banner_icon)
        self.lbl_banner = QLabel(
            tr("Siap Latihan — Tekan SPACE untuk Mulai / Jeda", "Ready to Rehearse — Press SPACE to Play / Pause"),
            self.banner_frame,
        )
        self.lbl_banner.setStyleSheet("font-size: 19px; font-weight: 800; color: #e0f2fe; background: transparent;")
        b_lay.addWidget(self.lbl_banner)
        b_lay.addStretch()
        lay.addWidget(self.banner_frame)

        # Live Top-Down Stage Position Map
        self.stage_map = _StageMapCanvas(self)
        lay.addWidget(self.stage_map, 1)

        # Bottom Transport Bar (NoFocus on every button so Space NEVER clicks Fullscreen/Close!)
        bot = QHBoxLayout()
        bot.setSpacing(8)
        self.btn_play = QPushButton(tr("Mulai (Space)", "Play (Space)"), self)
        self.btn_play.setIcon(make_ui_icon("play_sm", 16, "#ffffff"))
        self.btn_play.setIconSize(QSize(16, 16))
        self.btn_play.setStyleSheet(
            "background: qlineargradient(x1:0,y1:0,x2:1,y2:0,stop:0 #0284c7,stop:1 #7c3aed); "
            "border: 1px solid #38bdf8; color: #ffffff; border-radius: 8px; padding: 9px 20px; font-weight: 800; font-size: 12.5px;"
        )
        self.btn_play.clicked.connect(self._toggle_play)
        bot.addWidget(self.btn_play)

        self.btn_rew = QPushButton(tr("Mundur 5d", "Rewind 5s"), self)
        self.btn_rew.setIcon(make_ui_icon("rewind_sm", 15, "#38bdf8"))
        self.btn_rew.setIconSize(QSize(15, 15))
        self.btn_rew.clicked.connect(self._rewind_5s)
        bot.addWidget(self.btn_rew)

        self.btn_stop = QPushButton(tr("Berhenti", "Stop"), self)
        self.btn_stop.setIcon(make_ui_icon("stop_sm", 14, "#fb7185"))
        self.btn_stop.setIconSize(QSize(14, 14))
        self.btn_stop.clicked.connect(lambda: self.mw.stop() if hasattr(self.mw, "stop") else None)
        bot.addWidget(self.btn_stop)

        bot.addStretch()

        self.btn_export = QPushButton(tr("Export MP4 Cepat", "Fast Export MP4"), self)
        self.btn_export.setIcon(make_ui_icon("camera", 15, "#34d399"))
        self.btn_export.setIconSize(QSize(15, 15))
        self.btn_export.setStyleSheet(
            "background: #0d2b24; color: #6ee7b7; border: 1px solid #10b981; border-radius: 8px; padding: 8px 16px; font-weight: 800; font-size: 12px;"
        )
        self.btn_export.clicked.connect(self._export_mp4_fast)
        bot.addWidget(self.btn_export)

        self.btn_fs = QPushButton(tr("Layar Penuh (F11)", "Fullscreen (F11)"), self)
        self.btn_fs.setIcon(make_ui_icon("fullscreen", 15, "#38bdf8"))
        self.btn_fs.setIconSize(QSize(15, 15))
        self.btn_fs.clicked.connect(self._toggle_fullscreen)
        bot.addWidget(self.btn_fs)

        self.btn_close = QPushButton(tr("Tutup (Esc)", "Close (Esc)"), self)
        self.btn_close.setIcon(make_ui_icon("close_sm", 14, "#94a3b8"))
        self.btn_close.setIconSize(QSize(14, 14))
        self.btn_close.clicked.connect(self.close)
        bot.addWidget(self.btn_close)

        for _b in (self.btn_play, self.btn_rew, self.btn_stop, self.btn_export, self.btn_fs, self.btn_close):
            _b.setFocusPolicy(Qt.FocusPolicy.NoFocus)
            _b.setCursor(Qt.CursorShape.PointingHandCursor)

        lay.addLayout(bot)

        # Window-scoped shortcuts so Space ALWAYS toggles Play/Pause even in Fullscreen!
        self._sc_space = QShortcut(QKeySequence(Qt.Key.Key_Space), self)
        self._sc_space.setContext(Qt.ShortcutContext.WidgetWithChildrenShortcut)
        self._sc_space.activated.connect(self._toggle_play)

        self._sc_f11 = QShortcut(QKeySequence(Qt.Key.Key_F11), self)
        self._sc_f11.setContext(Qt.ShortcutContext.WidgetWithChildrenShortcut)
        self._sc_f11.activated.connect(self._toggle_fullscreen)

        self._sc_left = QShortcut(QKeySequence(Qt.Key.Key_Left), self)
        self._sc_left.setContext(Qt.ShortcutContext.WidgetWithChildrenShortcut)
        self._sc_left.activated.connect(self._rewind_5s)

        # Detect BPM once from audio_manager if available
        self.bpm = 120.0
        try:
            from ..core.marking_automation import analyze_song_summary
            s = analyze_song_summary(
                audio_mgr=getattr(self.mw, "audio_manager", None),
                fallback_peaks=getattr(self.mw.project, "audio_peaks", None),
                fallback_duration=float(getattr(self.mw.project, "audio_duration", 0.0) or 0.0),
            )
            if s.get("bpm"):
                self.bpm = float(s["bpm"])
        except Exception:
            pass

        self._last_banner_state = ""
        self._last_playing_state = None
        self._timer = QTimer(self)
        self._timer.setInterval(33)
        self._timer.timeout.connect(self._refresh_hud)
        self._timer.start()
        self._refresh_hud()

    def _toggle_play(self):
        if getattr(self.mw, "is_playing", False):
            self.mw.pause()
        else:
            self.mw.play()

    def _rewind_5s(self):
        t = max(0.0, float(self.mw.project.playhead_time) - 5.0)
        if hasattr(self.mw, "seek"):
            self.mw.seek(t)
        else:
            self.mw.project.playhead_time = t

    def _toggle_fullscreen(self):
        if self.isFullScreen():
            self.showNormal()
            self.btn_fs.setText(tr("Layar Penuh (F11)", "Fullscreen (F11)"))
            self.btn_fs.setIcon(make_ui_icon("fullscreen", 15, "#38bdf8"))
        else:
            self.showFullScreen()
            self.btn_fs.setText(tr("Keluar Layar Penuh (F11)", "Exit Fullscreen (F11)"))
            self.btn_fs.setIcon(make_ui_icon("exit_fullscreen", 15, "#38bdf8"))
        self.setFocus()

    def keyPressEvent(self, event: QKeyEvent):
        if event.key() == Qt.Key.Key_Space:
            self._toggle_play()
            event.accept()
            return
        if event.key() == Qt.Key.Key_F11:
            self._toggle_fullscreen()
            event.accept()
            return
        if event.key() == Qt.Key.Key_Left:
            self._rewind_5s()
            event.accept()
            return
        super().keyPressEvent(event)

    def _set_banner_style(self, state: str, icon_kind: str, icon_col: str, bg: str, border: str, text_col: str, font_px: int):
        if self._last_banner_state != state:
            self._last_banner_state = state
            self.lbl_banner_icon.setPixmap(make_vector_pixmap(icon_kind, 22, icon_col))
            self.banner_frame.setStyleSheet(
                f"QFrame#alertBanner {{ background: {bg}; border: 2px solid {border}; border-radius: 11px; }}"
            )
            self.lbl_banner.setStyleSheet(
                f"font-size: {font_px}px; font-weight: 800; color: {text_col}; background: transparent;"
            )

    def _refresh_hud(self):
        proj = self.mw.project
        t = max(0.0, float(getattr(proj, "playhead_time", 0.0)))
        mins = int(t // 60)
        secs = t % 60.0
        self.lbl_time.setText(f"{mins:02d}:{secs:05.2f}")

        is_pl = bool(getattr(self.mw, "is_playing", False))
        if is_pl != self._last_playing_state:
            self._last_playing_state = is_pl
            if is_pl:
                self.btn_play.setText(tr("Jeda (Space)", "Pause (Space)"))
                self.btn_play.setIcon(make_ui_icon("pause_sm", 15, "#ffffff"))
            else:
                self.btn_play.setText(tr("Mulai (Space)", "Play (Space)"))
                self.btn_play.setIcon(make_ui_icon("play_sm", 16, "#ffffff"))

        st = evaluate_teleprompter_state(proj, self.bpm, t)
        if self.lbl_cue.text() != st["cue_txt"]:
            self.lbl_cue.setText(st["cue_txt"])
            self.lbl_cue.adjustSize()
            if hasattr(self, "cue_frame") and self.cue_frame.layout():
                self.cue_frame.layout().activate()
        self._set_banner_style(
            st["state"], st["icon_kind"], st["icon_col"], st["bg"], st["border"], st["text_col"], st["font_px"]
        )
        if self.lbl_banner.text() != st["banner_text"]:
            self.lbl_banner.setText(st["banner_text"])
            self.lbl_banner.adjustSize()
            if self.banner_frame.layout():
                self.banner_frame.layout().activate()
        self.stage_map.update_positions(st["dancers"], st["next_targets"], st["show_arrows"])

    def _export_mp4_fast(self):
        """Ultra-fast, lightweight 720p @ 20 FPS MP4 export (with audio) for dancer phone rehearsal."""
        proj = self.mw.project
        if getattr(self.mw, "is_playing", False):
            self.mw.pause()

        ff = _resolve_ffmpeg_exe()
        if not ff:
            QMessageBox.warning(
                self,
                tr("FFmpeg Tidak Ditemukan", "FFmpeg Not Found"),
                tr("FFmpeg diperlukan untuk export MP4.", "FFmpeg is required for MP4 export."),
            )
            return

        default_dir = os.path.join(os.path.expanduser("~"), "Videos", "Mixtrix")
        try:
            os.makedirs(default_dir, exist_ok=True)
        except Exception:
            default_dir = ""
        from ..core.path_utils import get_last_dialog_dir, remember_dialog_dir
        base_n = f"{getattr(proj, 'name', 'MixTrix')}_teleprompter_720p.mp4"
        def_path = get_last_dialog_dir("export", base_n)
        out_path, _ = QFileDialog.getSaveFileName(
            self,
            tr("Export Video Teleprompter (.mp4 Ringan)", "Export Teleprompter Video (Lightweight .mp4)"),
            def_path,
            "MP4 Video (*.mp4)",
        )
        if not out_path:
            return
        remember_dialog_dir(out_path, "export")
        if not out_path.lower().endswith(".mp4"):
            out_path += ".mp4"

        st_t = max(0.0, float(getattr(proj, "start_range", 0.0) or 0.0))
        en_t = max(st_t + 1.0, float(getattr(proj, "end_range", 0.0) or float(getattr(proj, "audio_duration", 15.0) or 15.0)))
        vid_w, vid_h = 1280, 720
        fps = 20
        num_frames = max(1, int(round((en_t - st_t) * fps)))

        audio_path = str(getattr(proj, "audio_path", "") or "")
        has_audio = bool(audio_path and os.path.exists(audio_path))
        audio_off = max(0.0, st_t - float(getattr(proj, "audio_start_time", 0.0) or 0.0))

        cmd = [
            ff, "-y",
            "-f", "rawvideo", "-vcodec", "rawvideo",
            "-pix_fmt", "rgb24", "-s", f"{vid_w}x{vid_h}", "-r", str(fps),
            "-i", "pipe:0",
        ]
        if has_audio:
            cmd += ["-ss", f"{audio_off:.3f}", "-i", audio_path]
        cmd += [
            "-c:v", "libx264", "-preset", "ultrafast", "-crf", "28",
            "-tune", "stillimage", "-pix_fmt", "yuv420p", "-movflags", "+faststart",
        ]
        if has_audio:
            cmd += ["-c:a", "aac", "-b:a", "128k", "-shortest"]
        cmd.append(out_path)

        prog = QProgressDialog(
            tr("Menyiapkan export MP4 ringan...", "Preparing lightweight MP4 export..."),
            tr("Batal", "Cancel"),
            0,
            num_frames,
            self,
        )
        prog.setWindowTitle(tr("Export Teleprompter MP4", "Export Teleprompter MP4"))
        prog.setWindowModality(Qt.WindowModality.WindowModal)
        prog.setMinimumDuration(0)
        prog.setValue(0)

        cflags = subprocess.CREATE_NO_WINDOW if sys.platform == "win32" else 0
        proc = None
        cancelled = False
        t0 = time.perf_counter()
        try:
            proc = subprocess.Popen(cmd, stdin=subprocess.PIPE, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE, creationflags=cflags)
            img = QImage(vid_w, vid_h, QImage.Format.Format_RGB888)
            row_bytes = vid_w * 3
            for fi in range(num_frames):
                if prog.wasCanceled():
                    cancelled = True
                    break
                cur_t = st_t + (fi / float(fps))
                render_teleprompter_frame(img, proj, self.bpm, cur_t)
                bpl = img.bytesPerLine()
                raw = img.bits().tobytes()
                if bpl == row_bytes:
                    proc.stdin.write(raw)
                else:
                    for y in range(vid_h):
                        proc.stdin.write(raw[y * bpl : y * bpl + row_bytes])
                if fi % 10 == 0 or fi == num_frames - 1:
                    el = max(0.05, time.perf_counter() - t0)
                    fps_cur = (fi + 1) / el
                    rem = max(0.0, (num_frames - fi - 1) / max(1.0, fps_cur))
                    prog.setLabelText(
                        tr(
                            f"Export Teleprompter 720p ({fi+1}/{num_frames})  •  {fps_cur:.0f} FPS  •  Sisa ~{int(round(rem))}d",
                            f"Exporting Teleprompter 720p ({fi+1}/{num_frames})  •  {fps_cur:.0f} FPS  •  ETA ~{int(round(rem))}s",
                        )
                    )
                    prog.setValue(fi + 1)
                    QApplication.processEvents()
            if proc.stdin:
                proc.stdin.close()
            proc.wait(timeout=30)
        except Exception as exc:
            QMessageBox.critical(self, tr("Export Gagal", "Export Failed"), str(exc))
            return
        finally:
            prog.close()
            if cancelled and proc is not None:
                try:
                    proc.terminate()
                except Exception:
                    pass
                try:
                    if os.path.exists(out_path):
                        os.remove(out_path)
                except Exception:
                    pass

        if not cancelled and os.path.exists(out_path):
            mb = os.path.getsize(out_path) / (1024.0 * 1024.0)
            el_tot = time.perf_counter() - t0
            QMessageBox.information(
                self,
                tr("Export Selesai", "Export Complete"),
                tr(
                    f"Video Teleprompter berhasil disimpan ({mb:.1f} MB dalam {el_tot:.1f} detik):\n{out_path}",
                    f"Teleprompter video saved ({mb:.1f} MB in {el_tot:.1f}s):\n{out_path}",
                ),
            )

    def closeEvent(self, event):
        if self._timer.isActive():
            self._timer.stop()
        super().closeEvent(event)
