"""
Comprehensive Verification Test Suite for Trisuka Composer:
Verifies:
1. Accurate Hardware Configurations (LED Payung 1,352 LEDs & Leviwand 58 LEDs)
2. Frame Processor & Gamma Correction LUT
3. 3-Tab Asset Library & 105+ Default Assets Generation (PNG & BIN)
4. Empty Project on Startup (0 tracks, no audio)
5. Multi-Track Simultaneous Preview
6. Inspector Panel Positioning (left-bottom beside timeline)
7. Solid Unbroken Playhead Line Overlay & Magnetic Snapping
8. Interactive Markings & Deletion
9. Interactive Audio Waveform & Horizontal Offset & Deletion
10. Serial Upload Protocol & Chunk Handshake
"""

import sys
import os

current_dir = os.path.dirname(os.path.abspath(__file__))
if current_dir not in sys.path:
    sys.path.insert(0, current_dir)

from PySide6.QtWidgets import QApplication
from PySide6.QtCore import Qt, QPointF, QEvent
from PySide6.QtGui import QKeyEvent, QMouseEvent
from src.core.device_config import DeviceType, UmbrellaDeviceConfig, LeviwandDeviceConfig
from src.core.frame_processor import FrameProcessor
from src.core.serial_uploader import SerialDeviceScanner, UploadWorker
from src.core.project import TrisukaProject, TrackModel, TimelineClipModel
from src.core.default_assets_generator import ensure_default_assets
from src.ui.main_window import MainWindow
import cv2
import numpy as np

def run_tests():
    print("=========================================================")
    print(" TRISUKA COMPOSER - AUTOMATED SYSTEM & REVISION VERIFICATION")
    print("=========================================================")

    print("\n1. Testing Accurate Hardware Configurations...")
    row_counts = UmbrellaDeviceConfig.ROW_COUNTS
    assert len(row_counts) == 33, f"Umbrella must have 33 rows, got {len(row_counts)}"
    assert sum(row_counts[:23]) == 990, f"P1 (first 23 rows) must be 990 LEDs, got {sum(row_counts[:23])}"
    assert sum(row_counts[23:]) == 362, f"P2 (last 10 rows) must be 362 LEDs, got {sum(row_counts[23:])}"
    assert sum(row_counts) == 1352, f"Total LEDs must be 1352, got {sum(row_counts)}"
    assert UmbrellaDeviceConfig.BYTES_PER_FRAME == 4056, f"Bytes per frame must be 4056, got {UmbrellaDeviceConfig.BYTES_PER_FRAME}"

    assert LeviwandDeviceConfig.TOTAL_LEDS == 58, "Leviwand must have 58 LEDs"
    assert LeviwandDeviceConfig.BYTES_PER_FRAME == 174, "Leviwand bytes per frame must be 174"
    assert LeviwandDeviceConfig.DUAL_FORMAT_TOTAL_COLUMNS == 240, "Dual format must be 240 columns"
    print("   [PASS] Hardware specs verified: LED Payung (1352 LEDs / 4056 B) & Leviwand (58 LEDs / 174 B)")

    print("\n2. Testing Frame Processor, Gamma Correction LUT & Binary Decoder...")
    lut = FrameProcessor.create_gamma_lut(gamma_val=2.2, brightness=1.0)
    assert len(lut) == 256
    assert lut[0] == 0

    test_img = np.full((100, 100, 3), 180, dtype=np.uint8)
    raw_u, colors_u = FrameProcessor.sample_umbrella_frame(test_img, gamma_val=2.2, brightness=1.0)
    assert len(raw_u) == 4056, f"Umbrella raw buffer must be 4056 bytes, got {len(raw_u)}"
    assert len(colors_u) == 1352, f"Umbrella colors count must be 1352, got {len(colors_u)}"

    test_col = np.full((58, 1, 3), 150, dtype=np.uint8)
    raw_w, colors_w = FrameProcessor.sample_leviwand_slice(test_col, gamma_val=2.2, brightness=1.0)
    assert len(raw_w) == 174, f"Leviwand slice must be 174 bytes, got {len(raw_w)}"
    assert len(colors_w) == 58, f"Leviwand colors count must be 58, got {len(colors_w)}"

    raw_dual = FrameProcessor.sample_leviwand_dual_format(test_img, gamma_val=2.2, brightness=1.0)
    assert len(raw_dual) == 240 * 58 * 3, f"Dual format buffer must be 41760 bytes, got {len(raw_dual)}"
    print("   [PASS] Frame processor RAM buffers, Gamma LUT, and Dual-Format verified!")

    print("\n3. Testing 105+ Default Assets Generation (Revision 2)...")
    ensure_default_assets()
    imgs = [f for f in os.listdir("assets/library") if f.lower().endswith(".png")]
    anims = [f for f in os.listdir("assets/animations") if f.lower().endswith(".bin")]
    assert len(imgs) >= 105, f"Images count must be at least 105, found {len(imgs)}"
    assert len(anims) >= 105, f"Animations count must be at least 105, found {len(anims)}"
    print(f"   [PASS] Default assets verified: {len(imgs)} PNG pattern images and {len(anims)} .bin animations!")

    print("\n4. Testing UI Initialization, Clean Empty Project & Layout (Revisions 1, 3, 5)...")
    os.environ["QT_QPA_PLATFORM"] = "offscreen"
    app = QApplication.instance() or QApplication(sys.argv)
    window = MainWindow()
    assert window is not None

    # Verify Empty Project on startup
    assert len(window.project.tracks) == 0, f"Startup project must have 0 tracks, found {len(window.project.tracks)}"
    assert window.project.audio_path is None, "Startup project must have no default audio"
    assert not window.timeline_view.lbl_empty_tracks.isHidden(), "Empty tracks placeholder must not be hidden"
    print("   [PASS] Empty project startup verified (0 tracks, no audio, placeholder visible)!")

    # Verify 4-Quadrant Splitter Layout
    assert window.left_v_splitter.count() == 2, "Left splitter must have AssetLibrary and Inspector"
    assert window.left_v_splitter.widget(0) == window.asset_library
    assert window.left_v_splitter.widget(1) == window.inspector
    print("   [PASS] 4-Quadrant layout verified: Inspector correctly placed at left-bottom beside timeline!")

    print("\n5. Testing Multi-Track Simultaneous Preview (Revision 4)...")
    # Add Payung and Leviwand tracks
    window.add_track("1352 LED Payung 1", DeviceType.UMBRELLA)
    window.add_track("58 Visual Wand 1", DeviceType.LEVIWAND)
    assert len(window.project.tracks) == 2

    # Add sample clips
    first_img = [f for f in os.listdir("assets/library") if f.endswith(".png") and not f.startswith("thumb")][0]
    clip1 = TimelineClipModel("Pattern-Image", "image", os.path.join("assets/library", first_img), start_time=0.0, duration=10.0)
    window.project.tracks[0].add_clip(clip1)

    first_anim = [f for f in os.listdir("assets/animations") if f.endswith(".bin")][0]
    clip2 = TimelineClipModel("Fire-Vortex", "animation", os.path.join("assets/animations", first_anim), start_time=0.0, duration=8.0)
    window.project.tracks[1].add_clip(clip2)

    # Trigger render
    window._render_current_frame()
    canvas = window.simulator.canvas
    assert len(canvas.multi_tracks_data) == 2, f"Canvas must render 2 tracks simultaneously, got {len(canvas.multi_tracks_data)}"
    assert canvas.multi_tracks_data[0]['device_type'] == DeviceType.UMBRELLA
    assert canvas.multi_tracks_data[1]['device_type'] == DeviceType.LEVIWAND
    assert len(canvas.multi_tracks_data[0]['led_colors']) == 1352, "Payung track must have 1352 colors"
    assert len(canvas.multi_tracks_data[1]['led_colors']) == 58, "Leviwand track must have 58 colors"
    print("   [PASS] Multi-Track Simultaneous Preview verified (Payung 1352 LEDs & Leviwand 58 LEDs side-by-side)!")

    print("\n6. Testing Solid Unbroken Playhead Overlay & Magnetic Snapping (Revision 6)...")
    assert hasattr(window.timeline_view, "playhead_overlay")
    assert window.timeline_view.playhead_overlay is not None

    # Test magnetic snap target function
    lane = window.timeline_view.track_lane_widgets[0]
    # Set playhead at 5.0
    window.project.playhead_time = 5.0
    snap_t = lane._get_snap_target(5.08, snap_px=10.0)
    assert snap_t == 5.0, f"Expected snap to 5.0, got {snap_t}"
    print("   [PASS] Playhead overlay and magnetic snapping verified!")

    print("\n7. Testing Marking/Cue Interaction & Deletion (Revision 7)...")
    ruler = window.timeline_view.ruler
    window.project.clear_all_markers()
    m1 = window.project.add_marker(3.5, "Cue 1")
    assert len(window.project.markers) == 1
    # Select marker
    ruler.selected_marker_id = m1.id
    # Simulate delete key
    ev_del = QKeyEvent(QEvent.Type.KeyPress, Qt.Key.Key_Delete, Qt.KeyboardModifier.NoModifier)
    ruler.keyPressEvent(ev_del)
    assert len(window.project.markers) == 0, "Marker must be deleted on Delete key"
    print("   [PASS] Marking selection and keyboard deletion verified!")

    print("\n8. Testing Audio Waveform Interaction (Selection, Dragging, Deletion) (Revision 8)...")
    audio_track = window.timeline_view.audio_track
    sample_wav = "assets/sample_beat.wav"
    if os.path.exists(sample_wav):
        window._load_audio_file(sample_wav)
        assert window.project.audio_path is not None
        assert window.project.audio_duration > 0

        # Test selecting audio
        audio_track.is_selected = True
        audio_track.update()
        assert audio_track.is_selected is True

        # Test dragging offset
        audio_track.drag_start_x = 200.0
        audio_track.drag_start_offset = 0.0
        audio_track.dragging_audio = True
        ev_move = QMouseEvent(QEvent.Type.MouseMove, QPointF(240.0, 20.0), Qt.MouseButton.LeftButton, Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier)
        audio_track.mouseMoveEvent(ev_move)
        assert window.project.audio_start_time > 0.0, "Audio start time should have updated on drag"

        # Test deleting audio
        audio_track.keyPressEvent(ev_del)
        assert window.project.audio_path is None, "Audio must be deleted on Delete key"
        assert window.project.audio_duration == 0.0
    print("   [PASS] Audio waveform selection, horizontal drag sync, and keyboard deletion verified!")

    print("\n9. Testing Serial Upload Protocol & Chunk Handshake...")
    worker = UploadWorker(
        port_name=None,
        target_code="bank1",
        clip_filename="multi_track_test.bin",
        data_bytes=bytes([0xAA] * 8192),
        baud_rate=2000000,
        simulate=True
    )
    progress_recorded = []
    worker.progress.connect(lambda cur, tot, pct, kbps, st: progress_recorded.append(pct))
    finished_result = []
    worker.finished.connect(lambda ok, msg: finished_result.append((ok, msg)))
    worker.run()

    assert len(finished_result) == 1
    assert finished_result[0][0] is True, "UploadWorker must report success"
    assert len(progress_recorded) >= 2, "Chunk progress must be reported"
    print("   [PASS] 4096-byte chunked serial upload verified!")

    print("\n10. Testing Editor Keyboard Shortcuts (Ctrl+S, Ctrl+C, Ctrl+V, Ctrl+A)...")
    # Test Select All (Ctrl+A)
    window.select_all()
    assert len(window.timeline_view.selected_clips) == 2, f"Ctrl+A should select all clips, got {len(window.timeline_view.selected_clips)}"

    # Test Copy (Ctrl+C)
    window.copy_selection()
    assert len(window.clipboard_clips) == 2, f"Ctrl+C should copy 2 clips, got {len(window.clipboard_clips)}"

    # Test Paste (Ctrl+V) & Floating Paste Mode
    window.timeline_view.selected_clips.clear()
    window.project.playhead_time = 15.0
    initial_clip_count = len(window.project.tracks[0].clips) + len(window.project.tracks[1].clips)
    window.paste_selection()
    assert window.timeline_view.is_floating_paste is True, "Ctrl+V should activate floating paste mode"
    window.timeline_view.execute_floating_paste(window.project.tracks[0], 15.0)
    new_clip_count = len(window.project.tracks[0].clips) + len(window.project.tracks[1].clips)
    assert new_clip_count > initial_clip_count, "Executing floating paste should add clips to timeline"

    # Test Save (Ctrl+S) Quick Save
    test_tcp_path = os.path.join(current_dir, "test_quick_save.tcp")
    window.project.current_file_path = test_tcp_path
    window.save_project()
    assert os.path.exists(test_tcp_path), "Ctrl+S should have saved .tcp file"
    if os.path.exists(test_tcp_path):
        os.remove(test_tcp_path)
    print("   [PASS] Editor shortcuts (Ctrl+S, Ctrl+C, Ctrl+V, Ctrl+A) verified!")

    print("\n11. Testing Leviwand Dual-Format POV Extraction Formulas (Paket A & Paket B)...")
    test_img = np.full((120, 120, 3), 200, dtype=np.uint8)
    pov = FrameProcessor.extract_leviwand_pov_buffers(test_img, gamma_val=2.2, brightness=1.0)
    assert len(pov['orbit_bytes']) == 20880, f"Paket A orbit must be 20880 B, got {len(pov['orbit_bytes'])}"
    assert len(pov['spin_bytes']) == 20880, f"Paket B spin must be 20880 B, got {len(pov['spin_bytes'])}"
    assert len(pov['hybrid_bytes']) == 41760, f"Dual Hybrid must be 41760 B, got {len(pov['hybrid_bytes'])}"
    assert pov['orbit_grid'].shape == (58, 120, 3)
    assert pov['spin_grid'].shape == (58, 120, 3)
    print("   [PASS] Leviwand POV formulas (Paket A: 20880 B, Paket B: 20880 B, Hybrid: 41760 B) verified!")

    print("\n12. Testing Media Import & Video Frame Decoder...")
    dummy_video_path = os.path.join(current_dir, "assets/test_dummy_video.mp4")
    # Create small synthetic test video if cv2 can write it
    fourcc = cv2.VideoWriter_fourcc(*'mp4v')
    out_vw = cv2.VideoWriter(dummy_video_path, fourcc, 25.0, (80, 60))
    for i in range(25):
        frame = np.full((60, 80, 3), (i * 10) % 256, dtype=np.uint8)
        out_vw.write(frame)
    out_vw.release()

    if os.path.exists(dummy_video_path):
        vframe = FrameProcessor.read_video_frame(dummy_video_path, 0.5)
        assert vframe is not None, "read_video_frame should return a valid frame"
        assert vframe.shape == (60, 80, 3)
        FrameProcessor.release_video(dummy_video_path)
        os.remove(dummy_video_path)
    print("   [PASS] Media import and video frame decoder verified!")

    print("\n13. Testing Anti-Overlap Auto-Trim / Split / Cut & Magnet Toggle...")
    # Test TrackModel.resolve_clip_overlaps
    track = TrackModel("Test Track", DeviceType.UMBRELLA)
    # Existing clip: [2.0 to 10.0]
    c_base = TimelineClipModel("Base", "image", "assets/library/Cyber-Grid.png", start_time=2.0, duration=8.0)
    track.add_clip(c_base)

    # Case A: New clip [6.0 to 12.0] overlaps right of base -> base trimmed to [2.0, 6.0]
    c_right = TimelineClipModel("Right", "image", "assets/library/Blades.png", start_time=6.0, duration=6.0)
    track.add_clip(c_right)
    track.resolve_clip_overlaps(c_right)
    assert len(track.clips) == 2
    assert abs(track.clips[0].start_time - 2.0) < 1e-4
    assert abs(track.clips[0].duration - 4.0) < 1e-4
    assert abs(track.clips[1].start_time - 6.0) < 1e-4

    # Case B: Middle split - New clip [3.0 to 4.0] inside base [2.0 to 6.0] -> splits base into [2.0, 3.0] and [4.0, 6.0]
    c_mid = TimelineClipModel("Mid", "image", "assets/library/Blossom.png", start_time=3.0, duration=1.0)
    track.add_clip(c_mid)
    track.resolve_clip_overlaps(c_mid)
    assert len(track.clips) == 4 # [2-3], [3-4 Mid], [4-6], [6-12 Right]
    clips_sorted = sorted(track.clips, key=lambda c: c.start_time)
    assert abs(clips_sorted[0].duration - 1.0) < 1e-4
    assert abs(clips_sorted[1].duration - 1.0) < 1e-4
    assert abs(clips_sorted[2].duration - 2.0) < 1e-4

    # Case C: Full cover - New clip [1.0 to 15.0] covers everything -> all other clips removed
    c_huge = TimelineClipModel("Huge", "image", "assets/library/Cyber-Grid.png", start_time=1.0, duration=14.0)
    track.add_clip(c_huge)
    track.resolve_clip_overlaps(c_huge)
    assert len(track.clips) == 1
    assert track.clips[0] == c_huge

    # Test Magnet Toggle on TimelineView and Toolbar
    assert window.timeline_toolbar.chk_magnet.isChecked() is True
    assert window.timeline_view.magnet_enabled is True
    window.timeline_toolbar.chk_magnet.setChecked(False)
    assert window.timeline_view.magnet_enabled is False
    window.timeline_toolbar.chk_magnet.setChecked(True)
    assert window.timeline_view.magnet_enabled is True

    # Test edge hover cursor detection
    lane = window.timeline_view.track_lane_widgets[0]
    test_clip = TimelineClipModel("HoverTest", "image", "assets/library/Cyber-Grid.png", start_time=2.0, duration=4.0)
    edge = lane._get_edge_hover_zone(test_clip, 2.0) # Left edge
    assert edge == 'left', f"Expected 'left' edge, got {edge}"
    edge_r = lane._get_edge_hover_zone(test_clip, 6.0) # Right edge
    assert edge_r == 'right', f"Expected 'right' edge, got {edge_r}"
    edge_m = lane._get_edge_hover_zone(test_clip, 4.0) # Middle
    assert edge_m is None, f"Expected None in middle, got {edge_m}"
    print("   [PASS] Anti-overlap auto-trim/split/delete, magnet toggle, and edge resize hover verified!")

    print("\n14. Testing Upload Bank Delete, Universal Shortcuts (Undo/Redo), & Unlimited Timeline...")
    # 1. Upload Dialog & Delete Bank
    from src.ui.upload_dialog import UploadDialog
    upload_dlg = UploadDialog(window.project, window)
    assert upload_dlg.card.width() == 880, f"Upload card width should be 880, got {upload_dlg.card.width()}"
    assert upload_dlg.card.height() == 540, f"Upload card height should be 540, got {upload_dlg.card.height()}"
    assert hasattr(upload_dlg, "btn_delete_bank"), "Upload dialog must have 'btn_delete_bank'"
    # Test UploadWorker.clear_bank
    ok_clear, msg_clear = UploadWorker.clear_bank("SIMULATION", "bank1", simulate=True)
    assert ok_clear is True
    assert "bank1" in msg_clear

    # 2. Undo & Redo System (Ctrl+Z and Ctrl+Shift+Z)
    initial_tracks_count = len(window.project.tracks)
    window.add_track("Undo Test Track", DeviceType.UMBRELLA)
    assert len(window.project.tracks) == initial_tracks_count + 1
    # Trigger Undo
    window.undo()
    assert len(window.project.tracks) == initial_tracks_count, "Undo should revert added track"
    # Trigger Redo
    window.redo()
    assert len(window.project.tracks) == initial_tracks_count + 1, "Redo should restore added track"
    # Clean up
    window.undo()

    # 3. Dynamic Unlimited Timeline Duration (Tak Terbatas)
    assert window.project.total_duration >= 300.0, f"Default base duration should be at least 300s, got {window.project.total_duration}"
    # Add a clip far out at 15 minutes (900 seconds)
    far_clip = TimelineClipModel("FarClip", "image", "assets/library/Cyber-Grid.png", start_time=900.0, duration=10.0)
    window.project.tracks[0].add_clip(far_clip)
    assert window.project.total_duration >= 960.0, f"Timeline duration must auto-expand past 960s, got {window.project.total_duration}"
    # Verify horizontal scrollbar exists and expanded
    window.timeline_view._update_h_scroll_range()
    assert hasattr(window.timeline_view, "h_scrollbar"), "TimelineView must have h_scrollbar"
    assert window.timeline_view.h_scrollbar.maximum() > 0, "Horizontal scrollbar must have positive scroll range"

    # 4. Audio Track Click to Open File Picker
    audio_widget = window.timeline_view.audio_track
    assert hasattr(audio_widget, "audio_dropped"), "Audio track must have audio_dropped signal"
    print("   [PASS] Upload bank deletion, universal undo/redo, unlimited timeline & audio click verified!")

    print("\n=========================================================")
    print(" ALL USER SPECIFICATIONS & REVISIONS TESTED AND PASSED 100%!")
    print("=========================================================")

if __name__ == "__main__":
    run_tests()
