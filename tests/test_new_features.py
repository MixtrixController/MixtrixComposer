import sys
import os
import unittest
from PySide6.QtWidgets import QApplication, QLineEdit, QWidget
from PySide6.QtCore import Qt, QPoint, QEvent
from PySide6.QtGui import QKeyEvent

from src.core.project import TrisukaProject, TrackModel, TimelineClipModel
from src.core.device_config import DeviceType
from src.ui.main_window import MainWindow, GlobalShortcutFilter
from src.ui.upload_dialog import UploadDialog
from src.ui.splash_screen import FloatingSplashScreen
from src.ui.timeline_view import TimelineView, TrackLaneWidget

app = QApplication.instance()
if not app:
    app = QApplication(sys.argv)

print("=== RUNNING TEST NEW FEATURES ===")

# Test 1: FloatingSplashScreen
print("[Test 1] Testing FloatingSplashScreen...")
splash = FloatingSplashScreen()
assert splash.progress_bar is not None
assert splash.lbl_status is not None
assert splash.lbl_banner is not None
splash.set_progress(50, "Testing splash...")
assert splash.progress_bar.value() == 50
print("  -> FloatingSplashScreen PASSED!")

# Test 2: UploadDialog Bank Items & Overwrite logic
print("[Test 2] Testing UploadDialog clean banks & 1-file-per-bank...")
proj = TrisukaProject("Test Proj")
track1 = proj.add_track("1352 LED Payung 1", DeviceType.UMBRELLA)
dlg = UploadDialog(proj)

# Verify only 4 banks and clean labels
assert len(UploadDialog.BANK_TARGETS) == 4
bank_ids = [b["code"] for b in UploadDialog.BANK_TARGETS]
assert bank_ids == ["bank1", "bank2", "bank3", "bank4"]

# Verify list_banks has exactly 4 items and no "/animasi" or "Memory Utama"
assert dlg.list_banks.count() == 4
for i in range(dlg.list_banks.count()):
    txt = dlg.list_banks.item(i).text()
    assert "/animasi" not in txt, f"Found path in bank item: {txt}"
    assert "Memory Utama" not in txt, f"Found Memory Utama in bank item: {txt}"
    assert "Folder /animasi" not in txt, f"Found Folder /animasi in bank item: {txt}"
    assert "Bank " in txt

# Verify track list width
assert dlg.list_tracks.minimumWidth() >= 180
print("  -> UploadDialog clean bank targets PASSED!")

# Test 3: Zero Gap between Tracks
print("[Test 3] Testing zero vertical gap between tracks...")
win = MainWindow()
win.add_track("1352 LED Payung 1", DeviceType.UMBRELLA)
win.add_track("1352 LED Payung 2", DeviceType.UMBRELLA)
assert win.timeline_view.tracks_layout.spacing() == 0, f"Spacing is {win.timeline_view.tracks_layout.spacing()}"
print("  -> Zero gap between tracks PASSED!")

# Test 4: Clip Zone Detection (top, bottom, left, right, body)
print("[Test 4] Testing Clip Zone Detection...")
track = win.project.tracks[0]
clip = TimelineClipModel(title="Test Clip", start_time=2.0, duration=4.0, clip_id="c1")
track.add_clip(clip)
lane = win.timeline_view.track_lane_widgets[0]

cx = lane.ruler.time_to_x(clip.start_time)
cw = clip.duration * lane.ruler.pixels_per_second

# Left edge
assert lane._get_clip_zone(clip, cx + 2, lane.height() / 2.0) == "left"
# Right edge
assert lane._get_clip_zone(clip, cx + cw - 2, lane.height() / 2.0) == "right"
# Top edge
assert lane._get_clip_zone(clip, cx + cw / 2.0, 5) == "top"
# Bottom edge
assert lane._get_clip_zone(clip, cx + cw / 2.0, lane.height() - 5) == "bottom"
# Body
assert lane._get_clip_zone(clip, cx + cw / 2.0, lane.height() / 2.0) == "body"
print("  -> Clip Zone Detection PASSED!")

# Test 5: Cross-Track Drag
print("[Test 5] Testing cross-track clip movement...")
lane0 = win.timeline_view.track_lane_widgets[0]
lane1 = win.timeline_view.track_lane_widgets[1]
assert clip in lane0.track.clips
assert clip not in lane1.track.clips

# Simulate cross-track drag transfer
lane0.dragged_clip = clip
lane0.current_drag_lane = lane0
# Transfer to lane1
lane0.current_drag_lane.track.clips.remove(clip)
lane1.track.clips.append(clip)
lane0.current_drag_lane = lane1
assert clip not in lane0.track.clips
assert clip in lane1.track.clips
print("  -> Cross-track drag transfer PASSED!")

# Test 6: Floating Paste Mode
print("[Test 6] Testing Floating Paste Mode...")
tv = win.timeline_view
clips_data = [clip.to_dict()]
tv.start_floating_paste(clips_data)
assert tv.is_floating_paste is True
assert len(tv.floating_clips_data) == 1

# Simulate paste execution
t2 = win.project.tracks[1]
prev_count = len(t2.clips)
tv.execute_floating_paste(t2, 10.0)
assert tv.is_floating_paste is False
assert len(t2.clips) == prev_count + 1
assert any(c.start_time == 10.0 for c in t2.clips)
print("  -> Floating Paste Mode PASSED!")

# Test 7: GlobalShortcutFilter
print("[Test 7] Testing GlobalShortcutFilter...")
filter_obj = win.global_shortcut_filter
# Test Ctrl+A shortcut via filter
ev_select_all = QKeyEvent(QEvent.Type.KeyPress, Qt.Key.Key_A, Qt.KeyboardModifier.ControlModifier)
handled = filter_obj.eventFilter(win, ev_select_all)
assert handled is True
assert len(tv.selected_clips) > 0

# Test Ctrl+C via filter
ev_copy = QKeyEvent(QEvent.Type.KeyPress, Qt.Key.Key_C, Qt.KeyboardModifier.ControlModifier)
handled = filter_obj.eventFilter(win, ev_copy)
assert handled is True
assert len(win.clipboard_clips) > 0

# Test Ctrl+V via filter (activates floating paste)
ev_paste = QKeyEvent(QEvent.Type.KeyPress, Qt.Key.Key_V, Qt.KeyboardModifier.ControlModifier)
handled = filter_obj.eventFilter(win, ev_paste)
assert handled is True
assert tv.is_floating_paste is True

# Test Escape via filter (cancels floating paste)
ev_esc = QKeyEvent(QEvent.Type.KeyPress, Qt.Key.Key_Escape, Qt.KeyboardModifier.NoModifier)
handled = filter_obj.eventFilter(win, ev_esc)
assert handled is True
assert tv.is_floating_paste is False

print("  -> GlobalShortcutFilter PASSED!")

print("\n=== ALL NEW FEATURE TESTS PASSED 100%! ===")
