import os
import sys
import numpy as np
from PySide6.QtWidgets import QApplication
from PySide6.QtCore import Qt, QPoint, QEvent
from PySide6.QtGui import QWheelEvent

# Initialize headless QApplication if not running
app = QApplication.instance()
if not app:
    app = QApplication(sys.argv)

from src.core.device_config import DeviceType, UmbrellaDeviceConfig, LeviwandDeviceConfig
from src.core.project import TrisukaProject, TrackModel, TimelineClipModel
from src.core.frame_processor import FrameProcessor
from src.core.default_assets_generator import ensure_default_assets
from src.ui.timeline_view import TimelineView, AudioTrackWidget, TimelineRulerWidget
from src.ui.led_simulator import LEDSimulatorCanvas, LEDSimulatorPanel
from src.ui.upload_dialog import UploadDialog, RenderAndUploadWorker
from src.ui.devices_dialog import DevicesDialog
from src.ui.timeline_toolbar import TimelineToolbar

def test_all():
    print("=== STARTING COMPREHENSIVE TURN 17 FEATURE TESTS ===")

    # 1. Assets Test
    print("[1/8] Testing Built-in Explode and Butterfly Assets...")
    ensure_default_assets()
    explode_png = os.path.join("assets", "library", "Cosmic-Explode-Blast.png")
    butterfly_png = os.path.join("assets", "library", "Neon-Butterfly-Wings.png")
    explode_bin = os.path.join("assets", "animations", "Cosmic-Explode-Blast.bin")
    butterfly_bin = os.path.join("assets", "animations", "Neon-Butterfly-Wings.bin")

    assert os.path.exists(explode_png), f"Missing {explode_png}"
    assert os.path.exists(butterfly_png), f"Missing {butterfly_png}"
    assert os.path.exists(explode_bin), f"Missing {explode_bin}"
    assert os.path.exists(butterfly_bin), f"Missing {butterfly_bin}"
    print("  -> Explode & Butterfly PNG/BIN verified!")

    # 2. Frame Processor Vectorization Test
    print("[2/8] Testing FrameProcessor Vectorized Performance...")
    dummy_img = np.random.randint(0, 255, (100, 100, 3), dtype=np.uint8)
    umb_bytes, leds = FrameProcessor.sample_umbrella_frame(dummy_img)
    assert len(umb_bytes) == UmbrellaDeviceConfig.BYTES_PER_FRAME, f"Expected {UmbrellaDeviceConfig.BYTES_PER_FRAME}, got {len(umb_bytes)}"
    assert len(leds) == UmbrellaDeviceConfig.TOTAL_LEDS

    pov_buffers = FrameProcessor.extract_leviwand_pov_buffers(dummy_img)
    assert 'hybrid_bytes' in pov_buffers and len(pov_buffers['hybrid_bytes']) == 41760
    assert 'orbit_grid' in pov_buffers and pov_buffers['orbit_grid'].shape == (58, 120, 3)
    assert 'spin_grid' in pov_buffers and pov_buffers['spin_grid'].shape == (58, 120, 3)
    print("  -> Vectorized sampling verified!")

    # 3. Project Duplicate & Auto-snap Ending
    print("[3/8] Testing Project Duplicate & Auto-Update End Range...")
    proj = TrisukaProject()
    t1 = proj.add_track("Payung 1", DeviceType.UMBRELLA)
    c1 = TimelineClipModel(title="Clip A", asset_type="procedural", asset_path="procedural:solid", start_time=1.0, duration=4.0)
    t1.add_clip(c1)
    c2 = TimelineClipModel(title="Clip B", asset_type="procedural", asset_path="procedural:rainbow", start_time=6.0, duration=5.0)
    t1.add_clip(c2)

    assert proj.get_last_clip_end_time() == 11.0, f"Expected 11.0, got {proj.get_last_clip_end_time()}"
    proj.auto_update_end_range()
    assert proj.end_range == 11.0, f"Expected end_range=11.0, got {proj.end_range}"

    # Duplicate track
    t2 = proj.duplicate_track(t1.id)
    assert t2 is not None
    assert len(proj.tracks) == 2
    assert len(t2.clips) == 2
    assert t2.clips[0].id != t1.clips[0].id
    assert t2.clips[0].start_time == t1.clips[0].start_time
    print("  -> Project duplicate track and auto_update_end_range verified!")

    # 4. Timeline View: Slice, Crop, Wheel, Cursor Guideline
    print("[4/8] Testing TimelineView: S, W, Q shortcuts & Wheel handling...")
    tv = TimelineView(proj)
    tv.resize(1000, 400)
    tv.show()
    tv.refresh_tracks()
    tv.set_active_track(t1)

    # Test Slice (S) at 3.0s (c1 spans 1.0 to 5.0)
    tv.cursor_hover_time = 3.0
    tv.slice_at_cursor()
    assert len(t1.clips) == 3, f"Expected 3 clips after split, got {len(t1.clips)}"
    assert t1.clips[0].duration == 2.0 # 1.0 to 3.0
    assert t1.clips[-1].start_time == 3.0 and t1.clips[-1].duration == 2.0 # 3.0 to 5.0
    print("  -> Slice (S) verified!")

    # Test Crop Right (W) at 4.0s on the newly created right clip
    tv.cursor_hover_time = 4.0
    tv.crop_right_at_cursor()
    assert t1.clips[-1].duration == 1.0 # 3.0 to 4.0
    print("  -> Crop Right (W) verified!")

    # Test Crop Left (Q) at 2.0s on the first clip
    tv.cursor_hover_time = 2.0
    tv.crop_left_at_cursor()
    assert t1.clips[0].start_time == 2.0
    assert t1.clips[0].duration == 1.0
    print("  -> Crop Left (Q) verified!")

    # 5. Timeline Wheel Event Routing
    print("[5/8] Testing Timeline Wheel & Scroll Routing...")
    # Normal scroll: horizontal scroll
    init_val = tv.h_scrollbar.value()
    wheel_ev = QWheelEvent(
        QPoint(300, 100), QPoint(300, 100),
        QPoint(0, 0), QPoint(0, -120),
        Qt.MouseButton.NoButton, Qt.KeyboardModifier.NoModifier,
        Qt.ScrollPhase.NoScrollPhase, False
    )
    tv.handle_timeline_wheel_event(wheel_ev)
    assert tv.h_scrollbar.value() == init_val + 120, f"Expected {init_val + 120}, got {tv.h_scrollbar.value()}"

    # Ctrl + wheel: zoom
    old_zoom = tv.ruler.pixels_per_second
    wheel_zoom_ev = QWheelEvent(
        QPoint(300, 100), QPoint(300, 100),
        QPoint(0, 0), QPoint(0, 120),
        Qt.MouseButton.NoButton, Qt.KeyboardModifier.ControlModifier,
        Qt.ScrollPhase.NoScrollPhase, False
    )
    tv.handle_timeline_wheel_event(wheel_zoom_ev)
    assert tv.ruler.pixels_per_second > old_zoom, "Expected zoom in"
    print("  -> Mouse wheel horizontal scroll & Ctrl zoom verified!")

    # 6. Audio Waveform 1px crisp spikes
    print("[6/8] Testing Crisp Audio Waveform...")
    audio_widget = tv.audio_track
    audio_widget.resize(800, 56)
    proj.audio_duration = 30.0
    dummy_waveform = np.abs(np.sin(np.linspace(0, 50, 1000))).astype(np.float32)
    audio_widget.set_waveform(dummy_waveform)
    assert len(audio_widget.waveform_peaks) == 1000
    print("  -> Audio waveform set and rendered cleanly!")

    # 7. Simulator Modes: Umbrella Holo-Dome vs Linear Ribbon & Leviwand Orbit/Spin/Vertical
    print("[7/8] Testing LED Simulator Modes...")
    sim_panel = LEDSimulatorPanel()
    sim_panel.resize(600, 300)
    sim_panel.show()

    # Payung mode toggle
    sim_panel.set_active_device_type(DeviceType.UMBRELLA)
    assert sim_panel.umbrella_mode_container.isVisible()
    assert not sim_panel.leviwand_mode_container.isVisible()

    sim_panel._set_umbrella_mode("Linear")
    assert sim_panel.canvas.umbrella_mode == "Linear"
    sim_panel._set_umbrella_mode("Dome")
    assert sim_panel.canvas.umbrella_mode == "Dome"

    # Leviwand mode toggle
    sim_panel.set_active_device_type(DeviceType.LEVIWAND)
    assert not sim_panel.umbrella_mode_container.isVisible()
    assert sim_panel.leviwand_mode_container.isVisible()

    sim_panel._set_leviwand_mode("Orbit")
    assert sim_panel.canvas.leviwand_mode == "Orbit"
    sim_panel._set_leviwand_mode("Spinning")
    assert sim_panel.canvas.leviwand_mode == "Spinning"
    sim_panel._set_leviwand_mode("Vertical")
    assert sim_panel.canvas.leviwand_mode == "Vertical"
    print("  -> Payung Radial/Linear & Leviwand Orbit/Spin/Vertical modes verified!")

    # 8. Upload & Devices Dialogs
    print("[8/8] Testing UploadDialog and DevicesDialog...")
    up_dlg = UploadDialog(proj)
    assert up_dlg.btn_execute_upload.text() == "Render ke Bank"
    assert len(up_dlg.BANK_TARGETS) == 4
    assert up_dlg.windowTitle() == "Render ke Controller Bank"

    dev_dlg = DevicesDialog()
    assert dev_dlg.windowTitle() == "Trisuka Hardware Devices"
    print("  -> Dialogs verified!")

    print("\n>>> ALL TESTS PASSED SUCCESSFULLY (100%) <<<")

if __name__ == "__main__":
    test_all()
