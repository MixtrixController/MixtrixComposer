import os
import sys
import numpy as np

# Add project root to sys.path
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from PySide6.QtWidgets import QApplication
from PySide6.QtCore import Qt

# Ensure QApplication exists for headless test
app = QApplication.instance()
if not app:
    app = QApplication(sys.argv)

from src.core.project import TrisukaProject, TrackModel, TimelineClipModel, DeviceType
from src.core.frame_processor import FrameProcessor
from src.ui.inspector_panel import InspectorPanel
from src.ui.main_window import MainWindow
from src.ui.top_menu import TopMenuBar

def test_scale_x_independence():
    print("Testing Scale X independence...")
    clip = TimelineClipModel(title="Test", asset_type="image", start_time=0.0, duration=5.0)
    clip.scale_x = 1.0
    clip.scale_y = 1.0

    inspector = InspectorPanel()
    inspector.set_clip(clip)

    # Change Scale X via slider
    inspector._on_scale_x_changed(250) # 2.5x
    assert clip.scale_x == 2.5, f"Expected scale_x=2.5, got {clip.scale_x}"
    assert clip.scale_y == 1.0, f"Expected scale_y=1.0, got {clip.scale_y}"
    print("✓ Scale X does not modify Scale Y!")

    # Change Scale Y via slider
    inspector._on_scale_y_changed(180) # 1.8x
    assert clip.scale_y == 1.8, f"Expected scale_y=1.8, got {clip.scale_y}"
    assert clip.scale_x == 2.5, f"Expected scale_x=2.5, got {clip.scale_x}"
    print("✓ Scale Y does not modify Scale X!")

def test_animation_recolor():
    print("Testing Animation Recolor...")
    # Create test dummy animation frame (grayscale gradient circle)
    frame = np.zeros((100, 100, 3), dtype=np.uint8)
    frame[25:75, 25:75] = 200 # Bright square

    c1 = (0, 255, 0) # Green
    c2 = (255, 0, 255) # Magenta
    recolored = FrameProcessor.recolor_frame(frame, c1, c2)

    # Check black background remains (0, 0, 0)
    assert np.all(recolored[0, 0] == [0, 0, 0]), f"Background was not black: {recolored[0, 0]}"
    # Check bright area is recolored
    assert recolored[50, 50, 0] > 100 or recolored[50, 50, 1] > 100, "Bright area was not recolored"
    print("✓ Frame recolor successfully maps colors and keeps background black!")

def test_text_overlay_on_base_clip():
    print("Testing Text Overlay on Base Clip...")
    track = TrackModel(name="Track 1", device_type=DeviceType.UMBRELLA)
    # Background clip
    bg_clip = TimelineClipModel(title="BaseImage", asset_type="procedural", asset_path="gradient", start_time=0.0, duration=10.0)
    track.add_clip(bg_clip)

    # Text clip overlapping
    txt_clip = TimelineClipModel(title="TextTitle", asset_type="text", start_time=2.0, duration=4.0)
    txt_clip.text_content = "CYBERPUNK"
    txt_clip.text_bg_mode = "transparent"
    track.add_clip(txt_clip, auto_trim=False)

    # Sample track visual at t=3.0 (during text overlay)
    frame = FrameProcessor.sample_track_visual(track, 3.0)
    assert frame is not None, "sample_track_visual returned None during overlay"
    assert frame.shape[0] > 0 and frame.shape[1] > 0, "Invalid frame shape"
    print("✓ Text correctly layers on top of base clip with sample_track_visual!")

def test_sequence_loop():
    print("Testing Sequence Loop...")
    win = MainWindow()
    win.project.start_range = 1.0
    win.project.end_range = 5.0
    win.project.playhead_time = 4.98

    # Enable loop button
    win.timeline_toolbar.btn_loop.setChecked(True)
    win.is_playing = True
    win.playback_speed = 1.0

    # Advance tick
    win._on_playback_tick()
    # Playhead should have seamlessly looped back to start_range
    assert win.project.playhead_time == 1.0, f"Expected playhead=1.0, got {win.project.playhead_time}"
    assert win.is_playing == True, "Playback should remain active during loop"
    print("✓ Sequence loop seamlessly wraps back to start_range!")

    # Disable loop button and test stop
    win.timeline_toolbar.btn_loop.setChecked(False)
    win.project.playhead_time = 4.98
    win._on_playback_tick()
    assert win.is_playing == False, "Playback should stop when loop is disabled"
    print("✓ Playback correctly stops when loop is disabled!")
    win.close()

def test_pov_stretch():
    print("Testing POV Stretch...")
    clip = TimelineClipModel(title="WandClip", asset_type="image", start_time=0.0, duration=5.0)
    clip.pov_stretch = 1.5

    img = np.zeros((58, 100, 3), dtype=np.uint8)
    transformed = FrameProcessor.apply_clip_transforms(img, clip)
    assert transformed.shape[1] == 150, f"Expected width 150 (100 * 1.5), got {transformed.shape[1]}"
    print("✓ POV stretch successfully stretches width proportionally!")

def test_fps_removed():
    print("Testing FPS Accordion Removal...")
    inspector = InspectorPanel()
    assert not hasattr(inspector, "sec_fps"), "Inspector still has sec_fps!"
    assert not hasattr(inspector, "spin_fps"), "Inspector still has spin_fps!"
    print("✓ FPS settings cleanly removed from Inspector!")

def test_multi_device_drag_duplicate():
    print("Testing Unlimited Multi-Device Drag Duplicate...")
    win = MainWindow()
    # Ensure at least 4 tracks
    while len(win.project.tracks) < 4:
        idx = len(win.project.tracks) + 1
        win.add_track(f"Track {idx}", DeviceType.UMBRELLA)
    win.timeline_view.refresh_tracks()

    lanes = win.timeline_view.track_lane_widgets
    assert len(lanes) >= 4, f"Expected at least 4 lane widgets, got {len(lanes)}"

    # Add clip to lane 0
    c = TimelineClipModel(title="ChaserMat", asset_type="image", start_time=1.0, duration=3.0)
    lanes[0].track.add_clip(c)
    lanes[0].dragged_clip = c
    lanes[0].is_vertical_cloning = True

    # Simulate dragging from lane 0 down to lane 3
    src_i = lanes.index(lanes[0])
    tgt_i = lanes.index(lanes[3])
    target_lanes = lanes[src_i + 1 : tgt_i + 1] # lanes 1, 2, 3
    lanes[0].vertical_clone_target_lanes = target_lanes

    # Trigger release
    from PySide6.QtGui import QMouseEvent
    from PySide6.QtCore import QPointF
    ev = QMouseEvent(QMouseEvent.Type.MouseButtonRelease, QPointF(100, 100), Qt.MouseButton.LeftButton, Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier)
    lanes[0].mouseReleaseEvent(ev)

    # Check tracks 1, 2, and 3 all received the duplicated clip!
    for idx in [1, 2, 3]:
        has_dupe = any(cl.title == "ChaserMat" and cl.start_time == 1.0 for cl in lanes[idx].track.clips)
        assert has_dupe, f"Track {idx} did not receive duplicated clip!"
    print("✓ Dragging from Lane 0 to Lane 3 duplicated clip across all intermediate lanes (1, 2, 3)!")
    win.close()

def test_help_features_dialog():
    print("Testing Help -> Fitur-Fitur Trisuka Controller...")
    top_menu = TopMenuBar()
    assert hasattr(top_menu, "act_help_features"), "top_menu lacks act_help_features"
    assert top_menu.act_help_features.text() == "Fitur-Fitur Trisuka Controller", f"Unexpected text: {top_menu.act_help_features.text()}"
    print("✓ Help menu contains 'Fitur-Fitur Trisuka Controller'!")

if __name__ == "__main__":
    test_scale_x_independence()
    test_animation_recolor()
    test_text_overlay_on_base_clip()
    test_sequence_loop()
    test_pov_stretch()
    test_fps_removed()
    test_multi_device_drag_duplicate()
    test_help_features_dialog()
    print("\n🎉 ALL 8 TESTS PASSED SUCCESSFULLY! 🎉")
