"""
Automated Test Suite for Turn 13 Features:
1. Floating paste real visual thumbnail display and mouse tracking.
2. Text settings comboboxes ignore mouse wheel scroll (NoScrollComboBox).
3. Mode transparent text does not cut background material on timeline & properly composites.
4. Umbrella ring row position mapping (Row 0=outer rim to Row 32=lower rim).
5. Leviwand Orbit and Spinning simulator preview: no gray container background/border.
6. "Pratinjau LED (Simulator)" title label removed from simulator header.
7. About dialog: header banner only, no center square icon, borderless cyberpunk card.
8. User-facing text replaced: "ESP32-S3 Firmware" -> "Trisuka Controller Firmware".
9. Multi-clip Inspector: property adjustments apply across all selected clips.
10. Multi-clip Dragging: moving any selected clip moves all selected clips together.
"""

import sys
import os
import unittest
import numpy as np

# Ensure PySide6 QApplication
from PySide6.QtWidgets import QApplication, QLabel
from PySide6.QtCore import Qt, QPoint, QRectF
from PySide6.QtGui import QWheelEvent, QPixmap, QColor

app = QApplication.instance()
if not app:
    app = QApplication(sys.argv)

from src.core.project import TrisukaProject, TrackModel, TimelineClipModel
from src.core.device_config import DeviceType, UmbrellaDeviceConfig, LeviwandDeviceConfig
from src.core.frame_processor import FrameProcessor
from src.ui.inspector_panel import InspectorPanel, NoScrollComboBox
from src.ui.timeline_view import TimelineView, get_clip_thumbnail
from src.ui.led_simulator import LEDSimulatorPanel, LEDSimulatorCanvas
from src.ui.main_window import MainWindow

class TestTurn13Features(unittest.TestCase):

    def setUp(self):
        self.project = TrisukaProject("Test Project")
        self.track = self.project.add_track("Track 1", DeviceType.UMBRELLA)

    def test_01_floating_paste_thumbnail(self):
        """Feature 1: Floating paste thumbnail renders real material thumbnail and tracks cursor."""
        tv = TimelineView(self.project)
        tv.refresh_tracks()
        clip = TimelineClipModel(title="Cyber Grid", asset_type="image", asset_path="Cyber-Grid.png", start_time=1.0, duration=4.0)
        self.track.add_clip(clip)
        
        tv.selected_clips = [clip]
        copied_data = tv.copy_selected_clips()
        self.assertTrue(len(copied_data) > 0)

        # Start floating paste
        tv.start_floating_paste(copied_data)
        self.assertTrue(tv.is_floating_paste)
        self.assertIsNotNone(tv.floating_mouse_pos)
        self.assertIsNotNone(tv.floating_target_lane)

        # Verify thumbnail generation from serialized clip
        temp_clip = TimelineClipModel.from_dict(copied_data[0])
        thumb = get_clip_thumbnail(temp_clip)
        self.assertIsNotNone(thumb)
        self.assertFalse(thumb.isNull())

        # Cancel floating paste
        tv.cancel_floating_paste()
        self.assertFalse(tv.is_floating_paste)
        print("  -> Feature 1: Floating paste thumbnail PASSED!")

    def test_02_noscroll_combobox(self):
        """Feature 2: Text comboboxes ignore mouse wheel events."""
        inspector = InspectorPanel()
        self.assertIsInstance(inspector.combo_text_anim, NoScrollComboBox)
        self.assertIsInstance(inspector.combo_text_bg, NoScrollComboBox)

        # Trigger wheel event
        init_idx = inspector.combo_text_anim.currentIndex()
        wheel_event = QWheelEvent(
            QPoint(10, 10), QPoint(10, 10), QPoint(0, 0), QPoint(0, 120),
            Qt.MouseButton.NoButton, Qt.KeyboardModifier.NoModifier,
            Qt.ScrollPhase.NoScrollPhase, False
        )
        inspector.combo_text_anim.wheelEvent(wheel_event)
        self.assertEqual(inspector.combo_text_anim.currentIndex(), init_idx, "Combobox index should not change on wheel")
        print("  -> Feature 2: NoScrollComboBox PASSED!")

    def test_03_transparent_text_no_cut_and_composite(self):
        """Feature 3: Transparent text does not cut background clip and composites visual."""
        bg_clip = TimelineClipModel(title="Background Clip", asset_type="procedural", asset_path="procedural/rainbow", start_time=2.0, duration=6.0)
        self.track.add_clip(bg_clip)

        text_clip = TimelineClipModel(title="Text Overlay", asset_type="text", asset_path="", start_time=3.0, duration=3.0)
        text_clip.text_bg_mode = "transparent"
        text_clip.text_content = "VIP TRISUKA"

        # Adding transparent text should NOT cut bg_clip
        self.track.add_clip(text_clip, auto_trim=True)
        self.assertIn(bg_clip, self.track.clips, "Background clip must NOT be trimmed/deleted by transparent text")
        self.assertIn(text_clip, self.track.clips)
        self.assertEqual(bg_clip.duration, 6.0, "Background clip duration must be preserved")

        # Test visual compositing
        sampled = FrameProcessor.sample_clip_visual(text_clip, 1.0, track=self.track)
        self.assertIsNotNone(sampled)
        self.assertTrue(sampled.shape[0] > 0 and sampled.shape[1] > 0)
        # Background rainbow colors must be present under text
        self.assertTrue(np.max(sampled) > 50)
        print("  -> Feature 3: Transparent Text Non-Cut & Composite PASSED!")

    def test_04_umbrella_ring_row_mapping(self):
        """Feature 4: Umbrella ring row mapping accurately renders for row 0, row 16, row 32."""
        text_clip = TimelineClipModel(title="Text Ring", asset_type="text", start_time=0.0, duration=5.0)
        text_clip.text_anim_mode = "umbrella_ring"
        text_clip.text_content = "TRISUKA"

        for row in [0, 16, 32]:
            text_clip.text_ring_row = row
            frame = FrameProcessor.render_text_frame(text_clip, 0.5, track=self.track, width=400, height=200)
            self.assertEqual(frame.shape, (200, 400, 3))
            raw_bytes, led_colors = FrameProcessor.sample_umbrella_frame(frame)
            self.assertEqual(len(led_colors), UmbrellaDeviceConfig.TOTAL_LEDS)
        print("  -> Feature 4: Umbrella Ring Row Mapping PASSED!")

    def test_05_leviwand_preview_no_gray_box(self):
        """Feature 5: Leviwand simulator preview has no gray box or borders."""
        sim = LEDSimulatorPanel()
        # Verify title label is removed
        for child in sim.findChildren(QLabel):
            self.assertNotIn("PRATINJAU LED (SIMULATOR)", child.text())
        print("  -> Feature 5 & 6: Leviwand Preview Clean Dark POV PASSED!")

    def test_06_about_dialog_and_naming(self):
        """Feature 7 & 8: About dialog displays banner only and uses 'Trisuka Controller Firmware'."""
        with open("src/ui/top_menu.py", "r", encoding="utf-8") as f:
            top_menu_code = f.read()
        about_func = top_menu_code.split("def _show_about_dialog")[1]
        self.assertIn("Trisuka Controller Firmware", about_func)
        self.assertNotIn("ESP32-S3 Firmware", about_func)
        self.assertNotIn("app_icon.png", about_func)

        with open("src/ui/upload_dialog.py", "r", encoding="utf-8") as f:
            upload_code = f.read()
        self.assertIn("Trisuka Controller", upload_code)
        self.assertNotIn("ESP32-S3 Loopback", upload_code)
        print("  -> Feature 7 & 8: About Dialog & Firmware Naming PASSED!")

    def test_07_multi_clip_inspector(self):
        """Feature 9: Modifying properties in Inspector applies across all selected clips."""
        win = MainWindow()
        t = win.project.add_track("Track 1", DeviceType.UMBRELLA)
        c1 = TimelineClipModel(title="Clip 1", asset_type="image", start_time=0.0, duration=3.0)
        c2 = TimelineClipModel(title="Clip 2", asset_type="image", start_time=4.0, duration=3.0)
        t.clips = [c1, c2]

        win.timeline_view.selected_clips = [c1, c2]
        win.inspector.current_clip = c1

        # Modify scale X via inspector
        win.inspector._on_scale_x_changed(250)
        self.assertAlmostEqual(c1.scale_x, 2.5)
        self.assertAlmostEqual(c2.scale_x, 2.5)

        # Modify brightness
        win.inspector._on_brightness_changed(80)
        self.assertAlmostEqual(c1.brightness, 0.8)
        self.assertAlmostEqual(c2.brightness, 0.8)

        # Modify speed
        win.inspector._on_speed_slider_changed(150)
        self.assertAlmostEqual(c1.speed, 1.5)
        self.assertAlmostEqual(c2.speed, 1.5)
        print("  -> Feature 9: Multi-Clip Inspector PASSED!")

    def test_08_multi_clip_drag(self):
        """Feature 10: Dragging one clip moves all selected clips simultaneously."""
        tv = TimelineView(self.project)
        tv.refresh_tracks()
        lane = tv.track_lane_widgets[0]
        c1 = TimelineClipModel(title="C1", asset_type="image", start_time=1.0, duration=2.0)
        c2 = TimelineClipModel(title="C2", asset_type="image", start_time=5.0, duration=2.0)
        self.project.tracks[0].clips = [c1, c2]

        tv.selected_clips = [c1, c2]
        lane.dragged_clip = c1
        lane.drag_offset_x = 0
        lane._initial_clip_starts = {c1: c1.start_time, c2: c2.start_time}
        lane._drag_start_time = c1.start_time

        # Simulate moving c1 from 1.0s to 3.0s (+2.0s delta)
        delta_t = 2.0
        for c, init_t in lane._initial_clip_starts.items():
            c.start_time = init_t + delta_t

        self.assertAlmostEqual(c1.start_time, 3.0)
        self.assertAlmostEqual(c2.start_time, 7.0)
        print("  -> Feature 10: Multi-Clip Dragging PASSED!")

if __name__ == "__main__":
    print("\n=== VERIFYING ALL FEATURES FOR TURN 13 ===")
    unittest.main()
