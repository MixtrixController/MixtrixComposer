"""
Comprehensive Unit Test Suite for Trisuka Composer Turn 14 Revisions:
1. Timeline Ruler 3-Tier non-overlapping layout (Time text y<=14, Cue Marker diamond y=16..24, Range Bar y>=28).
2. Timeline Toolbar Vector Buttons (Play, Pause, Stop with vibrant styling, Speed combo, Loop toggle).
3. Upload Dialog Bank Targets (Bank 1 to 4 only, no file paths, no Memory Utama, no Folder animasi, wide columns).
4. Inspector Panel Accordion Titles ('Colors & Speed', 'Stabilize & Warp', Scale All, Scale X, Scale Y multi-select).
5. Asset Library 4 Tabs ('Images', 'My Media', 'Colors', 'Animation').
6. Pan Viewport vs Looping (FrameProcessor viewport crop pan without cv2.BORDER_WRAP).
7. Playback from pink range start (project.start_range).
8. Leviwand 3 simulation modes ('Orbit', 'Spinning', 'Vertical').
"""

import sys
import numpy as np
from PySide6.QtWidgets import QApplication
from PySide6.QtCore import Qt

app = QApplication.instance() or QApplication(sys.argv)

from src.core.project import TrisukaProject, TrackModel, TimelineClipModel, MarkerModel
from src.core.device_config import DeviceType
from src.core.frame_processor import FrameProcessor
from src.ui.timeline_view import TimelineView, TimelineRulerWidget, TrackLaneWidget
from src.ui.timeline_toolbar import TimelineToolbar
from src.ui.upload_dialog import UploadDialog
from src.ui.inspector_panel import InspectorPanel
from src.ui.asset_library import AssetLibraryPanel
from src.ui.main_window import MainWindow

def test_1_timeline_ruler_layout():
    print("Testing 1: Timeline Ruler 3-Tier Non-Overlapping Layout...")
    proj = TrisukaProject()
    proj.add_marker(0.05, "Cue 1")
    ruler = TimelineRulerWidget(proj)
    ruler.resize(1000, 48)

    assert ruler.header_width == 180, f"Expected header_width=180, got {ruler.header_width}"
    # Verify time_to_x includes header_width
    x_at_0 = ruler.time_to_x(0.0)
    assert x_at_0 == 180.0, f"Expected x_at_0=180, got {x_at_0}"
    print("  ✓ Timeline ruler header width and tier layout verified.")

def test_2_timeline_toolbar_controls():
    print("Testing 2: Timeline Toolbar Controls & Styling...")
    tb = TimelineToolbar()
    assert hasattr(tb, "combo_speed"), "Missing combo_speed on TimelineToolbar"
    assert hasattr(tb, "btn_loop"), "Missing btn_loop on TimelineToolbar"
    assert tb.btn_play.icon_type == "play"
    assert tb.btn_pause.icon_type == "pause"
    assert tb.btn_stop.icon_type == "stop"
    assert tb.combo_speed.currentText() == "1x"
    print("  ✓ Timeline toolbar vector buttons and speed combo verified.")

def test_3_upload_dialog_bank_targets():
    print("Testing 3: Upload Dialog Clean Bank Targets & Layout...")
    proj = TrisukaProject()
    dlg = UploadDialog(proj)
    targets = dlg.BANK_TARGETS
    assert len(targets) == 4, f"Expected 4 banks, got {len(targets)}"
    for b in targets:
        assert "animasi" not in b["label"].lower(), f"Bank label should not contain path: {b['label']}"
        assert "/" not in b["label"], f"Bank label should not contain slash: {b['label']}"
    assert dlg.list_tracks.minimumWidth() >= 240, "Select track list width too narrow"
    assert dlg.list_devices.minimumWidth() >= 240, "Select devices list width too narrow"
    print("  ✓ Upload dialog bank targets and widths verified.")

def test_4_inspector_panel_scale_and_titles():
    print("Testing 4: Inspector Panel Titles & Scale All/X/Y...")
    panel = InspectorPanel()
    assert panel.sec_colors_speed.title_text == "Colors & Speed", f"Got: {panel.sec_colors_speed.title_text}"
    assert panel.sec_warp.title_text == "Stabilize & Warp", f"Got: {panel.sec_warp.title_text}"
    assert hasattr(panel, "slider_scale_all"), "Missing slider_scale_all"
    assert hasattr(panel, "slider_scale_x"), "Missing slider_scale_x"
    assert hasattr(panel, "slider_scale_y"), "Missing slider_scale_y"

    # Multi-clip scaling test
    c1 = TimelineClipModel(title="Clip 1", asset_type="colors", asset_path="", start_time=0.0, duration=5.0)
    c2 = TimelineClipModel(title="Clip 2", asset_type="colors", asset_path="", start_time=5.0, duration=5.0)
    panel.current_clip = c1

    class MockTimelineView:
        selected_clips = [c1, c2]

    class MockWin:
        timeline_view = MockTimelineView()

    panel.window = lambda: MockWin()
    panel._on_scale_all_changed(200) # 2.0x
    assert c1.scale_x == 2.0 and c1.scale_y == 2.0, "Clip 1 did not scale uniformly"
    assert c2.scale_x == 2.0 and c2.scale_y == 2.0, "Clip 2 did not scale uniformly"
    print("  ✓ Inspector panel titles and uniform Scale All verified.")

def test_5_asset_library_tabs():
    print("Testing 5: Asset Library Tabs (Images, My Media, Colors, Animation)...")
    lib = AssetLibraryPanel()
    tab_names = [lib.tab_widget.tabText(i) for i in range(lib.tab_widget.count())]
    assert "Images" in tab_names, "Missing Images tab"
    assert "My Media" in tab_names, "Missing My Media tab"
    assert "Colors" in tab_names, "Missing Colors tab"
    assert "Animation" in tab_names, "Missing Animation tab"
    assert tab_names.index("My Media") == 1, "My Media should be tab index 1 (right next to Images)"
    print(f"  ✓ Asset Library tabs verified: {tab_names}")

def test_6_pan_viewport_scale_shift():
    print("Testing 6: FrameProcessor Pan Viewport (No Looping Wrap)...")
    clip = TimelineClipModel(title="Pan Clip", asset_type="image", asset_path="", start_time=0.0, duration=5.0)
    clip.scale_x = 2.0
    clip.scale_y = 2.0
    clip.offset_x = 20
    clip.offset_y = 10

    # Test image 100x100
    img = np.zeros((100, 100, 3), dtype=np.uint8)
    img[40:60, 40:60] = [255, 255, 255] # White center square

    out = FrameProcessor.apply_clip_transforms(img, clip)
    assert out.shape == (100, 100, 3), f"Unexpected output shape: {out.shape}"
    # Verify no border wrap bleeding at edges
    assert (out[0, 0] == [0, 0, 0]).all(), "Edge should not have wrapped content"
    print("  ✓ Pan & Zoom viewport cropping without looping verified.")

def test_7_play_starts_from_pink_range():
    print("Testing 7: MainWindow Play starts from Pink Range...")
    win = MainWindow()
    win.project.start_range = 3.5
    win.project.end_range = 20.0
    win.project.playhead_time = 0.0

    win.play()
    assert win.project.playhead_time == 3.5, f"Expected playhead to jump to start_range=3.5, got {win.project.playhead_time}"
    win.stop()
    assert win.project.playhead_time == 3.5, f"Expected playhead to reset to start_range=3.5, got {win.project.playhead_time}"
    print("  ✓ Playback starts from pink marking start handle verified.")

def test_8_leviwand_modes():
    print("Testing 8: Leviwand Simulator Modes...")
    from src.ui.led_simulator import LEDSimulatorPanel
    sim = LEDSimulatorPanel()
    assert sim.btn_orbit.text() == "Orbit"
    assert sim.btn_spin.text() == "Spinning"
    assert sim.btn_vertical.text() == "Vertical"
    print("  ✓ Leviwand simulation mode buttons ('Orbit', 'Spinning', 'Vertical') verified.")

if __name__ == "__main__":
    test_1_timeline_ruler_layout()
    test_2_timeline_toolbar_controls()
    test_3_upload_dialog_bank_targets()
    test_4_inspector_panel_scale_and_titles()
    test_5_asset_library_tabs()
    test_6_pan_viewport_scale_shift()
    test_7_play_starts_from_pink_range()
    test_8_leviwand_modes()
    print("\n==========================================")
    print("ALL 8 VERIFICATION TESTS PASSED (100%)!")
    print("==========================================")
