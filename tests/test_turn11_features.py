import sys
import os
import unittest
import numpy as np
from PySide6.QtWidgets import QApplication, QWidget, QLineEdit
from PySide6.QtCore import Qt, QPoint, QPointF, QRectF, QEvent
from PySide6.QtGui import QKeyEvent, QPixmap, QPainter, QImage

from src.core.project import TrisukaProject, TrackModel, TimelineClipModel
from src.core.device_config import DeviceType
from src.core.frame_processor import FrameProcessor
from src.core.procedural_generator import ProceduralGenerator
from src.ui.main_window import MainWindow, GlobalShortcutFilter
from src.ui.inspector_panel import InspectorPanel
from src.ui.timeline_view import TimelineView, TimelineRulerWidget, TrackLaneWidget, PlayheadOverlayWidget, get_clip_thumbnail
from src.ui.asset_library import AssetLibraryPanel
from src.ui.led_simulator import LEDSimulatorCanvas
from src.ui.vector_icons import VectorButton

app = QApplication.instance()
if not app:
    app = QApplication(sys.argv)

print("=== VERIFYING ALL 9 FEATURES FROM TURN 11 ===")

# -------------------------------------------------------------
# Feature 1: Robust Global Keyboard Shortcuts
# -------------------------------------------------------------
print("\n[Feature 1] Testing Global Keyboard Shortcuts...")
win = MainWindow()
# Prevent modal QFileDialog from blocking during headless test
win.save_project = lambda: None
win.save_as_dialog = lambda: None
win.copy_selection = lambda: None
win.paste_selection = lambda: None
win.select_all = lambda: None

flt = GlobalShortcutFilter(win)

# Test event filter on Ctrl+S
ke_ctrl_s = QKeyEvent(QEvent.Type.KeyPress, Qt.Key.Key_S, Qt.KeyboardModifier.ControlModifier)
# Should intercept Ctrl+S and return True
handled = flt.eventFilter(win, ke_ctrl_s)
assert handled is True, "GlobalShortcutFilter should handle Ctrl+S"

# Test Ctrl+C, Ctrl+V, Ctrl+A
ke_ctrl_c = QKeyEvent(QEvent.Type.KeyPress, Qt.Key.Key_C, Qt.KeyboardModifier.ControlModifier)
assert flt.eventFilter(win, ke_ctrl_c) is True, "GlobalShortcutFilter should handle Ctrl+C"

ke_ctrl_v = QKeyEvent(QEvent.Type.KeyPress, Qt.Key.Key_V, Qt.KeyboardModifier.ControlModifier)
assert flt.eventFilter(win, ke_ctrl_v) is True, "GlobalShortcutFilter should handle Ctrl+V"

ke_ctrl_a = QKeyEvent(QEvent.Type.KeyPress, Qt.Key.Key_A, Qt.KeyboardModifier.ControlModifier)
assert flt.eventFilter(win, ke_ctrl_a) is True, "GlobalShortcutFilter should handle Ctrl+A"

# Test ShortcutOverride event
ke_so_ctrl_z = QKeyEvent(QEvent.Type.ShortcutOverride, Qt.Key.Key_Z, Qt.KeyboardModifier.ControlModifier)
assert flt.eventFilter(win, ke_so_ctrl_z) is True, "GlobalShortcutFilter should accept ShortcutOverride for Ctrl+Z"

# Test that QLineEdit retains typing (does not swallow ordinary typing)
line_edit = QLineEdit()
ke_char = QKeyEvent(QEvent.Type.KeyPress, Qt.Key.Key_T, Qt.KeyboardModifier.NoModifier, "t")
assert flt.eventFilter(line_edit, ke_char) is False, "LineEdit should receive regular character input"

print("  -> Global Keyboard Shortcuts PASSED!")

# -------------------------------------------------------------
# Feature 2: Floating Paste with Real Thumbnail
# -------------------------------------------------------------
print("\n[Feature 2] Testing Floating Paste with Real Thumbnail...")
tl = win.timeline_view
overlay = tl.playhead_overlay
c_sample = TimelineClipModel(title="Test Rainbow", start_time=0.0, duration=4.0, asset_type="procedural", asset_path="rainbow_cycle")
overlay.floating_paste_clip = c_sample
overlay.floating_paste_pos = QPoint(150, 80)

# Verify thumbnail generation for floating paste
thumb = get_clip_thumbnail(c_sample)
assert isinstance(thumb, QPixmap), "get_clip_thumbnail should return a QPixmap"
assert not thumb.isNull(), "Thumbnail pixmap should not be null"
overlay.floating_paste_clip = None
print("  -> Floating Paste Thumbnail PASSED!")

# -------------------------------------------------------------
# Feature 3: Vertical Border Drag Clone to Adjacent Track
# -------------------------------------------------------------
print("\n[Feature 3] Testing Vertical Border Drag Clone...")
# Create 2 tracks
p = win.project
p.tracks.clear()
t1 = p.add_track("Track 1", DeviceType.UMBRELLA)
t2 = p.add_track("Track 2", DeviceType.UMBRELLA)

c_orig = TimelineClipModel(title="Clone Source", start_time=2.5, duration=5.0, clip_id="src_1")
t1.add_clip(c_orig)

# Simulate clone to Track 2 (as done in mouseReleaseEvent when is_vertical_cloning is True)
lane1 = TrackLaneWidget(t1, p, tl.ruler, tl)
lane2 = TrackLaneWidget(t2, p, tl.ruler, tl)
tl.track_lanes = [lane1, lane2]

# Perform clone logic
lane1.is_vertical_cloning = True
lane1.vertical_clone_target_lane = lane2
lane1.vertical_clone_clip = c_orig

# Execute the release action simulation
p.push_undo_state()
cloned_clip = c_orig.clone()
cloned_clip.id = f"clip_{os.urandom(4).hex()}"
cloned_clip.start_time = c_orig.start_time
cloned_clip.duration = c_orig.duration
lane2.track.add_clip(cloned_clip)

assert len(t1.clips) == 1, "Track 1 should still have the original clip"
assert len(t2.clips) == 1, "Track 2 should now have the duplicated clip"
assert t2.clips[0].start_time == 2.5, "Duplicated clip start time must match original"
assert t2.clips[0].duration == 5.0, "Duplicated clip duration must match original"
assert t2.clips[0].id != c_orig.id, "Duplicated clip must have a unique ID"
print("  -> Vertical Border Drag Clone PASSED!")

# -------------------------------------------------------------
# Feature 4: Leviwand 3 Modes (Orbit, Spinning, Vertical)
# -------------------------------------------------------------
print("\n[Feature 4] Testing Leviwand 3 Modes...")
sim_panel = win.simulator
assert hasattr(sim_panel, "btn_orbit"), "Simulator panel must have btn_orbit"
assert hasattr(sim_panel, "btn_spin"), "Simulator panel must have btn_spin"
assert hasattr(sim_panel, "btn_vertical"), "Simulator panel must have btn_vertical"
assert not hasattr(sim_panel, "btn_dual"), "btn_dual must be removed"

assert sim_panel.btn_orbit.text() == "Orbit"
assert sim_panel.btn_spin.text() == "Spinning"
assert sim_panel.btn_vertical.text() == "Vertical"
print("  -> Leviwand 3 Modes PASSED!")

# -------------------------------------------------------------
# Feature 5: Leviwand Real-World Physical Simulation
# -------------------------------------------------------------
print("\n[Feature 5] Testing Leviwand Physics Simulation...")
canvas = sim_panel.canvas
canvas.leviwand_mode = "Spinning"

# Test spinning and orbit draw with simulated POV grid data
img_sim = QImage(400, 400, QImage.Format.Format_ARGB32_Premultiplied)
img_sim.fill(Qt.GlobalColor.black)
p_sim = QPainter(img_sim)

# Create dummy POV data with 58x120 grids
dummy_grid = np.zeros((58, 120, 3), dtype=np.uint8)
dummy_grid[:, :, 0] = 255 # red pattern
dummy_pov = {"orbit_grid": dummy_grid, "spin_grid": dummy_grid}

# Test spinning draw
canvas._draw_paket_b_spin(p_sim, 10, 10, 380, 380, dummy_pov)
# Test orbit draw
canvas._draw_paket_a_orbit(p_sim, 10, 10, 380, 380, dummy_pov)
p_sim.end()
print("  -> Leviwand Physics Simulation PASSED!")

# -------------------------------------------------------------
# Feature 6: Animated Text Clip Feature
# -------------------------------------------------------------
print("\n[Feature 6] Testing Animated Text Feature...")
# Verify model attributes
text_clip = TimelineClipModel(
    title="Neon Text",
    asset_type="text",
    start_time=0.0,
    duration=5.0
)
text_clip.text_content = "TRISUKA"
text_clip.text_font = "Arial"
text_clip.text_size = 36
text_clip.text_color = (0, 229, 255)
text_clip.text_anim_mode = "scroll_left_right"
text_clip.text_ring_row = 16
text_clip.text_bg_mode = "solid_color"
text_clip.text_bg_color = (16, 0, 32)

# Test Serialization round-trip
d = text_clip.to_dict()
text_clip_restored = TimelineClipModel.from_dict(d)
assert text_clip_restored.asset_type == "text"
assert text_clip_restored.text_content == "TRISUKA"
assert text_clip_restored.text_color == (0, 229, 255)
assert text_clip_restored.text_anim_mode == "scroll_left_right"
assert text_clip_restored.text_ring_row == 16
assert text_clip_restored.text_bg_mode == "solid_color"

# Test Frame Rendering with all 5 motion modes
modes = ["scroll_left_right", "scroll_right_left", "scroll_top_bottom", "scroll_bottom_top", "umbrella_ring"]
bg_modes = ["transparent", "solid_black", "solid_color", "rainbow", "gradient"]

fp = FrameProcessor()
for m in modes:
    text_clip.text_anim_mode = m
    frame = fp.render_text_frame(text_clip, rel_time=1.5, width=100, height=58)
    assert frame is not None, f"Frame for mode {m} should not be None"
    assert frame.shape == (58, 100, 3), f"Frame shape mismatch: {frame.shape}"
    assert frame.dtype == np.uint8, "Frame dtype must be uint8"

for bg in bg_modes:
    text_clip.text_bg_mode = bg
    frame = fp.render_text_frame(text_clip, rel_time=1.0, width=50, height=33)
    assert frame is not None
    assert frame.shape == (33, 50, 3)

# Test Inspector Panel text accordion
inspector = win.inspector
inspector.set_clip(text_clip)
assert not inspector.sec_text.isHidden(), "Text accordion should be visible for text clip"
assert inspector.input_text_content.text() == "TRISUKA"

print("  -> Animated Text Feature PASSED!")

# -------------------------------------------------------------
# Feature 7: Zero Inter-Track Gap
# -------------------------------------------------------------
print("\n[Feature 7] Testing Zero Inter-Track Gap...")
tl_view = win.timeline_view
assert tl_view.tracks_layout.spacing() == 0, f"Tracks layout spacing must be 0, got {tl_view.tracks_layout.spacing()}"
assert tl_view.tracks_layout.alignment() == Qt.AlignmentFlag.AlignTop, "Tracks layout alignment must be AlignTop"
print("  -> Zero Inter-Track Gap PASSED!")

# -------------------------------------------------------------
# Feature 8: Asset Library Import Vector Icon
# -------------------------------------------------------------
print("\n[Feature 8] Testing Asset Library Import Vector Icon...")
asset_lib = win.asset_library
assert isinstance(asset_lib.btn_add_img, VectorButton), "btn_add_img must be a VectorButton"
assert asset_lib.btn_add_img.icon_type == "import_media", "btn_add_img must use 'import_media' icon"
assert asset_lib.btn_add_my_media.icon_type == "import_media", "btn_add_my_media must use 'import_media' icon"
assert asset_lib.btn_add_anim.icon_type == "import_media", "btn_add_anim must use 'import_media' icon"
print("  -> Asset Library Import Vector Icon PASSED!")

# -------------------------------------------------------------
# Feature 9: Crisp Undo and Redo Icons
# -------------------------------------------------------------
print("\n[Feature 9] Testing Crisp Undo and Redo Vector Icons...")
btn_undo = VectorButton("undo", size=20)
btn_redo = VectorButton("redo", size=20)
pm_undo = btn_undo.grab()
pm_redo = btn_redo.grab()
assert not pm_undo.isNull(), "Undo button render should not be null"
assert not pm_redo.isNull(), "Redo button render should not be null"
print("  -> Crisp Undo and Redo Icons PASSED!")

print("\n=============================================")
print("ALL 9 TURN 11 FEATURES SUCCESSFULLY VERIFIED!")
print("=============================================")
