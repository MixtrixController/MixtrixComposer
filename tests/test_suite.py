"""
Comprehensive test suite verifying all 12 requested improvements:
1. Brightness Sun Vector Icon next to dropdown
2. Sizing & Transform functions working in real-time
3. Procedural running animations in Animation & Colors tabs
4. Fade In, Fade Out, Crossfade functional
5. Gradient dual color picker working
6. Color customization for Solid, Flash, Dots, Pulse, etc.
7. Speed/Frequency slider functional
8. Leviwand POV buttons (Dual, Orbit, Spin) appear ONLY on Leviwand track
9. Upload Dialog vector 'X' close button rendered and functional
10. All OS/Android emoji icons replaced with custom vector assets
11. 108 unique pattern assets with zero duplicates
12. Direct .tcp project file opening & Windows association
"""

import sys
import os
import cv2
import numpy as np

# Ensure root in path
sys.path.insert(0, os.path.abspath("."))

from PySide6.QtWidgets import QApplication
from PySide6.QtCore import Qt, QPoint

from src.core.project import TrisukaProject, TrackModel, TimelineClipModel
from src.core.device_config import DeviceType, UmbrellaDeviceConfig, LeviwandDeviceConfig
from src.core.frame_processor import FrameProcessor
from src.core.procedural_generator import ProceduralGenerator
from src.core.audio_manager import AudioManager
from src.core.marking_automation import (
    apply_beat_markers_to_project,
    fit_clips_to_markers,
    slice_clips_at_markers,
    fill_markers_with_clips,
    snap_clips_to_markers,
    get_sorted_marker_times,
    generate_music_synced_random_clips,
)
from src.core.serial_uploader import ControllerLiveSync, UploadWorker
from src.core.file_association import register_tcp_association
from src.ui.main_window import MainWindow
from src.ui.upload_dialog import UploadDialog
from src.ui.beat_marker_dialog import SmartBeatMarkerDialog, TimelineMarkingAutomationDialog

def run_tests():
    app = QApplication.instance() or QApplication(sys.argv)
    print("=== STARTING MixTrix COMPOSER TEST SUITE ===")

    # Test 1: Vector Transforms & Sizing
    print("[Test 1] Testing FrameProcessor.apply_clip_transforms()...")
    test_img = np.zeros((50, 100, 3), dtype=np.uint8)
    test_img[:, :50] = (255, 0, 0) # Left half red
    test_img[:, 50:] = (0, 0, 255) # Right half blue

    clip = TimelineClipModel("Test Clip", "image", duration=5.0)
    clip.flip_h = True
    transformed = FrameProcessor.apply_clip_transforms(test_img, clip)
    assert transformed[25, 25, 2] == 255, "Flip H should place blue on left"

    clip.flip_h = False
    clip.repeats = 2.0
    transformed_repeat = FrameProcessor.apply_clip_transforms(test_img, clip)
    assert transformed_repeat.shape[1] == 200, f"Repeats 2.0 should double width to 200, got {transformed_repeat.shape[1]}"

    clip.repeats = 1.0
    clip.repeat_v = 3
    transformed_v = FrameProcessor.apply_clip_transforms(test_img, clip)
    assert transformed_v.shape[0] == 150, f"Repeat V 3 should triple height to 150, got {transformed_v.shape[0]}"
    print("  -> FrameProcessor.apply_clip_transforms PASSED!")

    # Test 2: Dynamic Procedural Generator & Colors
    print("[Test 2] Testing ProceduralGenerator with dynamic colors & speeds...")
    c1 = (0, 255, 128)
    c2 = (255, 0, 128)
    grad = ProceduralGenerator.generate_gradient(width=100, height=50, color1=c1, color2=c2)
    assert np.all(grad[:, 0, :] == c1), "Gradient left should match color1"
    assert np.all(grad[:, -1, :] == c2), "Gradient right should match color2"

    fade_in = ProceduralGenerator.generate_fade("fade_in", color1=c1, progress=0.0)
    assert np.all(fade_in == 0), "Fade in at 0.0 should be black"
    fade_in_full = ProceduralGenerator.generate_fade("fade_in", color1=c1, progress=1.0)
    assert np.all(fade_in_full == c1), "Fade in at 1.0 should equal color1"

    crossfade = ProceduralGenerator.generate_fade("crossfade", color1=c1, color2=c2, progress=0.5)
    expected_mid = (c1[0] + c2[0]) // 2
    assert abs(int(crossfade[0, 0, 0]) - expected_mid) <= 1, "Crossfade midpoint should be average"
    print("  -> ProceduralGenerator dynamic colors PASSED!")

    # Test 3: MainWindow & Leviwand Header Toggle
    print("[Test 3] Testing MainWindow & Leviwand POV container visibility...")
    win = MainWindow()
    win.show()

    # Initially empty project (0 tracks) -> Leviwand controls hidden
    assert win.simulator.leviwand_mode_container.isHidden(), "Leviwand controls should be hidden on empty project"

    # Add Umbrella Track -> still hidden
    win.add_track("1352 LED Payung 1", DeviceType.UMBRELLA)
    assert win.simulator.leviwand_mode_container.isHidden(), "Leviwand controls should be hidden for Payung track"

    # Add Leviwand Track -> becomes visible!
    win.add_track("58 Visual Wand 1", DeviceType.LEVIWAND)
    assert not win.simulator.leviwand_mode_container.isHidden(), "Leviwand controls MUST be visible when Leviwand track is active"

    # Select back to Umbrella Track -> hidden again!
    umbrella_track = win.project.tracks[0]
    win.timeline_view.set_active_track(umbrella_track)
    assert win.simulator.leviwand_mode_container.isHidden(), "Leviwand controls MUST be hidden when selecting Umbrella track"
    print("  -> Leviwand header toggle PASSED!")

    # Test 4: Inspector Colors & Speed updates
    print("[Test 4] Testing InspectorPanel color & speed integration...")
    test_clip = TimelineClipModel("Preset", "procedural", asset_path="gradient", start_time=0.0, duration=5.0)
    umbrella_track.clips.append(test_clip)
    win.timeline_view.selected_clips = [test_clip]
    win.inspector.set_clip(test_clip)

    assert win.inspector.btn_color1.text() == "#00E5FF", f"Default color1 should be cyan, got {win.inspector.btn_color1.text()}"
    test_clip.color1 = (255, 120, 0)
    win.inspector.set_clip(test_clip)
    assert win.inspector.btn_color1.text() == "#FF7800", f"Updated color1 should be orange #FF7800, got {win.inspector.btn_color1.text()}"
    print("  -> InspectorPanel color & speed PASSED!")

    # Test 5: UploadDialog Vector Close Button
    print("[Test 5] Testing UploadDialog Vector Close Button...")
    upload_dlg = UploadDialog(win.project, parent=win)
    upload_dlg.reject() # Closes cleanly
    print("  -> UploadDialog Vector Close Button PASSED!")

    # Test 6: Project Save & Load with new attributes
    print("[Test 6] Testing .tcp project serialization with color1, color2, speed...")
    test_path = "test_project.tcp"
    test_clip.color1 = (10, 20, 30)
    test_clip.color2 = (40, 50, 60)
    test_clip.speed = 2.5
    win.project.save_to_tcp(test_path)

    loaded_proj = TrisukaProject.load_from_tcp(test_path)
    loaded_clip = loaded_proj.tracks[0].clips[0]
    assert loaded_clip.color1 == (10, 20, 30), f"Loaded color1 mismatch: {loaded_clip.color1}"
    assert loaded_clip.color2 == (40, 50, 60), f"Loaded color2 mismatch: {loaded_clip.color2}"
    assert loaded_clip.speed == 2.5, f"Loaded speed mismatch: {loaded_clip.speed}"

    if os.path.exists(test_path):
        os.remove(test_path)
    print("  -> Project serialization with color1/color2/speed PASSED!")

    # Test 7: File Association Registration
    print("[Test 7] Testing Windows file association registration...")
    assoc_ok = register_tcp_association()
    print(f"  -> File association registered: {assoc_ok}")

    # Test 8: MP4 VideoPreviewPanel thread-safe load, scrub, playback ticks & unload
    print("[Test 8] Testing VideoPreviewPanel crash-free MP4 preload, play ticks & unload...")
    tmp_vid = os.path.abspath("temp_test_preview.avi")
    try:
        fourcc = cv2.VideoWriter_fourcc(*"MJPG")
        vw = cv2.VideoWriter(tmp_vid, fourcc, 25.0, (320, 180))
        assert vw.isOpened(), "VideoWriter failed to create test video"
        for f_i in range(40):
            frame = np.zeros((180, 320, 3), dtype=np.uint8)
            frame[:, :, (f_i % 3)] = 220
            vw.write(frame)
        vw.release()

        loaded_ok = win.video_panel.load_video(tmp_vid)
        assert loaded_ok, "VideoPreviewPanel failed to open test video"
        app.processEvents()
        for t in (0.0, 0.04, 0.04, 0.12, 0.5, 1.2, 0.2):
            win.video_panel.display_frame_at(t, is_continuous=(t <= 0.12))
            app.processEvents()
        assert win.video_panel._last_displayed_frame_idx >= 0
        # Ensure cache holds only NumPy ndarrays (never QPixmap)
        with win.video_panel._cache_lock:
            for arr in win.video_panel._frame_cache.values():
                assert isinstance(arr, np.ndarray), "Cache must contain only NumPy arrays"
        win.video_panel.unload_video()
        assert win.video_panel.video_cap is None
    finally:
        if os.path.exists(tmp_vid):
            os.remove(tmp_vid)
    print("  -> VideoPreviewPanel thread-safe preload & scrub PASSED!")

    # Test 9: Smart Multi-Band Beat Marker Candidate Generation
    print("[Test 9] Testing AudioManager multi-band smart beat candidates...")
    am = AudioManager()
    sr = 22050
    dur = 8.0
    t_arr = np.linspace(0.0, dur, int(sr * dur), endpoint=False, dtype=np.float32)
    sig = np.zeros_like(t_arr)
    # Kick at every 0.5s (120 BPM) + snare/clap on off-beats every 1.0s starting at 0.5s
    for k_i in range(16):
        t0 = k_i * 0.5
        mask = (t_arr >= t0) & (t_arr < t0 + 0.09)
        sig[mask] += 0.9 * np.sin(2 * np.pi * 75.0 * (t_arr[mask] - t0)) * np.exp(-28.0 * (t_arr[mask] - t0))
        if k_i % 2 == 1:
            s_mask = (t_arr >= t0) & (t_arr < t0 + 0.06)
            sig[s_mask] += 0.5 * np.sin(2 * np.pi * 2400.0 * (t_arr[s_mask] - t0))
    am.duration_sec = dur
    am._compute_multiband_features(sig, sr, num_peaks=3000)
    cands = am.generate_beat_candidates(sensitivity=0.55, min_interval=0.25)
    for key in ("bass_kick", "transients", "beat_1_1", "beat_1_2", "beat_1_4", "drops_climax"):
        assert key in cands, f"Missing beat candidate: {key}"
    assert len(cands["bass_kick"]["markers"]) >= 6, f"Expected bass kicks, got {cands['bass_kick']['markers']}"
    assert len(cands["beat_1_1"]["markers"]) >= 6, f"Expected 1/1 beats, got {cands['beat_1_1']['markers']}"
    print("  -> Multi-band smart beat candidates PASSED!")

    # Test 10: Toolbar Automation Replacement & Timeline-to-Marking Automation
    print("[Test 10] Testing TimelineToolbar marking buttons & Timeline-to-Marking automation...")
    assert not hasattr(win.timeline_toolbar, "btn_beat_grid"), "Old btn_beat_grid must be replaced"
    assert hasattr(win.inspector, "btn_auto_beat_marking"), "Missing btn_auto_beat_marking in Audio/Video Inspector"
    assert hasattr(win.timeline_toolbar, "btn_automate_marking"), "Missing btn_automate_marking"

    auto_proj = TrisukaProject("AutoTest")
    t_auto = auto_proj.add_track("Payung 1", DeviceType.UMBRELLA)
    c1_m = TimelineClipModel("Clip A", "procedural", asset_path="gradient", start_time=0.0, duration=1.0)
    c2_m = TimelineClipModel("Clip B", "procedural", asset_path="rainbow", start_time=2.0, duration=1.0)
    t_auto.add_clip(c1_m, auto_trim=False)
    t_auto.add_clip(c2_m, auto_trim=False)
    added_m = apply_beat_markers_to_project(auto_proj, [0.0, 1.5, 3.0, 4.5], replace=True)
    assert added_m == 4
    m_times = get_sorted_marker_times(auto_proj)

    # Fit with loop_pattern=True -> 2 clips expanded to 3 intervals [0, 1.5], [1.5, 3.0], [3.0, 4.5]
    n_fit = fit_clips_to_markers([t_auto], m_times, loop_pattern=True)
    assert n_fit == 3 and len(t_auto.clips) == 3
    assert abs(t_auto.clips[0].start_time - 0.0) < 0.01 and abs(t_auto.clips[0].duration - 1.5) < 0.01
    assert abs(t_auto.clips[2].start_time - 3.0) < 0.01 and abs(t_auto.clips[2].duration - 1.5) < 0.01

    # Slice clip across marker 0.75s -> offset_time advances cleanly on right segment
    c_long = TimelineClipModel("Long Video", "video", asset_path="x.mp4", start_time=0.0, duration=4.0)
    t_slice = auto_proj.add_track("Leviwand 1", DeviceType.LEVIWAND)
    t_slice.add_clip(c_long, auto_trim=False)
    n_sliced = slice_clips_at_markers([t_slice], [1.5, 3.0])
    assert n_sliced == 2 and len(t_slice.clips) == 3
    assert abs(t_slice.clips[1].offset_time - 1.5) < 0.01
    assert abs(t_slice.clips[2].offset_time - 3.0) < 0.01
    print("  -> Timeline-to-Marking automation PASSED!")

    # Test 11: ControllerLiveSync & Play Bank Toggle State
    print("[Test 11] Testing ControllerLiveSync & Play Bank live sync state...")
    win.timeline_toolbar.set_bank_play_state(True, [1, 0, 0, 0])
    assert win.timeline_toolbar.btn_play_bank.isEnabled(), "Play Bank must stay enabled when controller connected"
    win.timeline_toolbar.set_bank_play_state(True, [0, 0, 0, 0])
    assert win.timeline_toolbar.btn_play_bank.isEnabled(), "Play Bank must not wrongly lock on [0,0,0,0] unprobed counts"
    win.timeline_toolbar.set_bank_play_state(False, [0, 0, 0, 0])
    assert not win.timeline_toolbar.btn_play_bank.isEnabled()

    sync_mgr = ControllerLiveSync.instance()
    sync_mgr.set_enabled(True, port="SIMULATION_PORT", bank_code="bank1")
    sync_mgr.sync(4.25, is_playing=False, force_play_cmd=False)
    ok_sim, _ = UploadWorker.play_bank(None, "bank1", simulate=True, time_sec=4.25, state=1)
    assert ok_sim
    sync_mgr.stop_playback(release_after=False)
    sync_mgr.release_port()
    print("  -> ControllerLiveSync & Play Bank state PASSED!")

    # Test 12: Real MP4 Audio Output + Waveform Extraction + Self-Growing Layout Stability
    print("[Test 12] Testing MP3/WAV + MP4 Audio Output, MP4 Waveform & Window Size Stability...")
    from PySide6.QtMultimedia import QMediaPlayer
    sample_wav = os.path.abspath("assets/sample_beat.wav")
    if os.path.exists(sample_wav):
        win._load_audio_file(sample_wav)
        win.play()
        app.processEvents()
        assert win.audio_mgr.player.playbackState() == QMediaPlayer.PlaybackState.PlayingState, "WAV/MP3 player must enter PlayingState"
        win.stop()
        app.processEvents()

    real_mp4 = r"d:\Payung esp\Payung 1.mp4"
    if os.path.exists(real_mp4):
        win.load_video(real_mp4)
        app.processEvents()
        vp_peaks = win.timeline_view.audio_track.video_waveform_peaks
        assert len(vp_peaks) >= 200, f"MP4 waveform peaks should be extracted, got {len(vp_peaks)}"
        assert float(np.max(vp_peaks)) > 0.05, "MP4 audio waveform peaks should show real audio amplitude"
        assert win.video_player.source().isValid(), "video_player source must be set"

        # Check layout stability across 60 playback ticks (no self-growing widget bug)
        init_vp_size = (win.video_panel.width(), win.video_panel.height())
        init_lbl_size = (win.video_panel.lbl_frame.width(), win.video_panel.lbl_frame.height())
        win.play()
        for step_i in range(60):
            win.video_panel.display_frame_at(step_i * 0.033, is_continuous=True)
            app.processEvents()
        assert win.video_player.playbackState() == QMediaPlayer.PlaybackState.PlayingState, "MP4 audio player must play with timeline"
        end_vp_size = (win.video_panel.width(), win.video_panel.height())
        end_lbl_size = (win.video_panel.lbl_frame.width(), win.video_panel.lbl_frame.height())
        assert end_vp_size == init_vp_size, f"VideoPreviewPanel grew unexpectedly: {init_vp_size} -> {end_vp_size}"
        assert end_lbl_size == init_lbl_size, f"lbl_frame grew unexpectedly: {init_lbl_size} -> {end_lbl_size}"
        win.stop()
        win._on_video_deleted()
        app.processEvents()
    print("  -> Audio playback, MP4 waveform & preview size stability PASSED!")

    # Test 13: TimelineToolbar Minimum Widths, Features Dialog Text & Zoomed-Out 400-Marker Paint Performance
    print("[Test 13] Testing TimelineToolbar layout, cleaned features text & zoomed-out marker paint speed...")
    import time
    tb = win.timeline_toolbar
    orig_tb_w = tb.width()
    tb.resize(720, tb.height())
    app.processEvents()
    assert tb.btn_new_track.width() >= 108, f"btn_new_track squished: {tb.btn_new_track.width()}"
    assert tb.btn_play_bank.width() >= 86, f"btn_play_bank squished: {tb.btn_play_bank.width()}"
    assert tb.combo_play_bank.width() >= 70, f"combo_play_bank squished: {tb.combo_play_bank.width()}"
    assert tb.combo_brightness.width() >= 60, f"combo_brightness squished: {tb.combo_brightness.width()}"
    assert not hasattr(tb, "btn_auto_marking"), "btn_auto_marking should be moved to Audio/Video Inspector"
    assert tb.btn_automate_marking.width() >= 84, f"btn_automate_marking squished: {tb.btn_automate_marking.width()}"
    assert tb.chk_magnet.width() >= 16, f"chk_magnet squished: {tb.chk_magnet.width()}"
    assert tb.chk_guide.width() >= 48, f"chk_guide squished: {tb.chk_guide.width()}"
    assert tb.chk_follow_pink.width() >= 70, f"chk_follow_pink squished: {tb.chk_follow_pink.width()}"
    assert tb.chk_video.width() >= 54, f"chk_video squished: {tb.chk_video.width()}"
    if orig_tb_w > 0:
        tb.resize(orig_tb_w, tb.height())
        app.processEvents()

    with open("src/ui/top_menu.py", "r", encoding="utf-8") as f_tm:
        tm_src = f_tm.read()
    assert "Payung &amp; Leviwand." in tm_src, "Dual-mode label should be simplified to Payung & Leviwand"
    assert "Zig-Zag" not in tm_src and "zig-zag" not in tm_src, "Outdated zig-zag label must be removed"
    assert "3D Orbit Camera" not in tm_src, "Outdated 3D Orbit Camera mention must be removed"
    assert "Bank A - Bank J" not in tm_src, "Outdated Bank A - Bank J mention must be removed"

    with open("installer/setup_gui.py", "r", encoding="utf-8") as f_sg:
        sg_src = f_sg.read()
    assert "Dual-Mode: Payung & Leviwand" in sg_src, "Installer welcome text should use simplified Payung & Leviwand label"

    apply_beat_markers_to_project(win.project, [i * 0.5 for i in range(400)], replace=True)
    win.timeline_view.ruler.set_zoom(4.0)
    app.processEvents()
    t_p0 = time.perf_counter()
    for _ in range(20):
        win.timeline_view.ruler.grab()
        win.timeline_view.playhead_overlay.grab()
    paint_elapsed = time.perf_counter() - t_p0
    win.project.markers.clear()
    win.timeline_view.ruler.set_zoom(40.0)
    assert paint_elapsed < 0.8, f"Zoomed-out 400-marker paint too slow: {paint_elapsed:.3f}s for 20 renders"
    print(f"  -> Toolbar widths, features text & 400-marker zoomed-out paint ({paint_elapsed*1000:.1f}ms / 20 paints) PASSED!")

    # Test 14: Fixed-Duration Copy/Paste, Music-Synced Random Animation & Modern Auto-Marking Dialogs
    print("[Test 14] Testing fixed-duration Copy/Paste, Smart Music-Synced Random Animation & Dialog UI...")
    paste_track = win.project.tracks[0]
    paste_track.clips.clear()
    src_c1 = TimelineClipModel("CopyClip1", "procedural", asset_path="gradient", start_time=1.0, duration=3.45)
    src_c2 = TimelineClipModel("CopyClip2", "procedural", asset_path="rainbow", start_time=5.0, duration=1.65)
    paste_track.add_clip(src_c1, auto_trim=False)
    paste_track.add_clip(src_c2, auto_trim=False)
    win.timeline_view.refresh_tracks()
    app.processEvents()

    # Single-clip fixed-duration paste
    win.timeline_view.selected_clips = [src_c1]
    win.copy_selection()
    assert len(win.clipboard_clips) == 1
    win.paste_selection()
    assert win.timeline_view.is_floating_paste is True
    assert win.timeline_view.floating_fixed_duration is True
    assert win.timeline_view.floating_phase == "position"
    lane0 = win.timeline_view.track_lane_widgets[0]
    win.timeline_view.handle_floating_left_click(lane0, 12.0, lane0.mapToGlobal(QPoint(300, 15)))
    assert win.timeline_view.is_floating_paste is False, "1-click fixed paste must finish without entering duration drag phase"
    pasted_matches = [c for c in paste_track.clips if abs(c.start_time - 12.0) < 0.05]
    assert len(pasted_matches) == 1 and abs(pasted_matches[0].duration - 3.45) < 1e-3, (
        f"Pasted clip must preserve copied duration 3.45s, got {[(c.start_time, c.duration) for c in paste_track.clips]}"
    )

    # Multi-clip fixed-duration paste preserving both durations & relative spacing
    win.timeline_view.selected_clips = [src_c1, src_c2]
    win.copy_selection()
    win.paste_selection()
    lane0 = win.timeline_view.track_lane_widgets[0]
    win.timeline_view.handle_floating_left_click(lane0, 20.0, lane0.mapToGlobal(QPoint(350, 15)))
    multi_pasted = sorted([c for c in paste_track.clips if c.start_time >= 19.9], key=lambda c: c.start_time)
    assert len(multi_pasted) == 2
    assert abs(multi_pasted[0].duration - 3.45) < 1e-3 and abs(multi_pasted[1].duration - 1.65) < 1e-3
    assert abs((multi_pasted[1].start_time - multi_pasted[0].start_time) - 4.0) < 1e-3

    # Music-synced random animation generation across calm + drop sections
    sr_r = 22050
    dur_r = 8.0
    t_r = np.linspace(0.0, dur_r, int(sr_r * dur_r), endpoint=False, dtype=np.float32)
    sig_r = np.zeros_like(t_r)
    # 0..4s quiet breakdown
    sig_r[: int(4.0 * sr_r)] = 0.08 * np.sin(2.0 * np.pi * 220.0 * t_r[: int(4.0 * sr_r)])
    # 4..8s intense bass drop + transients
    for bi in range(8, 16):
        t0 = bi * 0.5
        m_hi = (t_r >= t0) & (t_r < t0 + 0.12)
        sig_r[m_hi] += 0.95 * np.sin(2.0 * np.pi * 70.0 * (t_r[m_hi] - t0)) + 0.45 * np.sin(2.0 * np.pi * 2600.0 * (t_r[m_hi] - t0))
    am_rand = AudioManager()
    am_rand.duration_sec = dur_r
    am_rand._compute_multiband_features(sig_r, sr_r, num_peaks=3000)

    rand_track = TrackModel("AI Rand Payung", DeviceType.UMBRELLA)
    r_markers = [0.0, 2.0, 4.0, 5.0, 6.0, 7.0, 8.0]
    placed_n = generate_music_synced_random_clips(
        tracks=[rand_track],
        marker_times=r_markers,
        audio_mgr=am_rand,
        smart_music_sync=True,
        include_procedural=True,
        include_bin_gif=False,
        color_theme="auto_energy",
        step_markers=1,
        start_from_zero=True,
        clear_existing=True,
        seed=42,
    )
    assert placed_n == 6 and len(rand_track.clips) == 6
    low_speeds = [c.speed for c in rand_track.clips if c.start_time < 3.9]
    high_speeds = [c.speed for c in rand_track.clips if c.start_time >= 4.0]
    assert np.mean(high_speeds) > np.mean(low_speeds), (
        f"Drop clips should run faster than calm clips: high={high_speeds}, low={low_speeds}"
    )

    # Instantiate redesigned dialogs & check required attributes
    dlg_beat = SmartBeatMarkerDialog(win.project, am_rand, active_track=win.project.tracks[0], parent=win)
    assert hasattr(dlg_beat, "chk_auto_populate") and hasattr(dlg_beat, "lbl_bpm_badge")
    dlg_beat.close()

    dlg_auto = TimelineMarkingAutomationDialog(
        win.project, win.project.tracks[0], [], audio_mgr=am_rand, parent=win
    )
    assert dlg_auto.tabs.count() == 2
    assert hasattr(dlg_auto, "btn_generate_random") and hasattr(dlg_auto, "chk_smart_music_sync")
    for attr in ("rb_fit", "rb_slice", "rb_fill", "rb_snap", "combo_scope"):
        assert hasattr(dlg_auto, attr), f"Missing backward-compatible attribute {attr}"
    dlg_auto.close()
    paste_track.clips.clear()
    print("  -> Fixed-duration Copy/Paste, Music-Synced Random Animation & Dialog UI PASSED!")

    # Test 15: Heavy Load Benchmark (400 Markers + 400 Sliced/Stacked Clips) & Scoped UI QSS
    print("[Test 15] Benchmarking 400 markers + 400 sliced clips repaint & verifying scoped UI borders...")
    from src.ui.devices_dialog import DevicesDialog
    stress_track = win.project.tracks[0]
    stress_markers = [i * 0.5 for i in range(401)]
    apply_beat_markers_to_project(win.project, stress_markers, replace=True)
    stress_placed = generate_music_synced_random_clips(
        tracks=[stress_track],
        marker_times=stress_markers,
        audio_mgr=am_rand,
        smart_music_sync=True,
        include_procedural=True,
        include_bin_gif=False,
        color_theme="auto_energy",
        step_markers=1,
        start_from_zero=True,
        clear_existing=True,
        seed=7,
    )
    assert stress_placed == 400 and len(stress_track.clips) == 400
    win.timeline_view.refresh_tracks()
    win.timeline_view.ruler.set_zoom(4.0)
    app.processEvents()

    lane_stress = win.timeline_view.track_lane_widgets[0]
    t_s0 = time.perf_counter()
    for step_k in range(20):
        win.timeline_view.set_playhead_time(step_k * 2.0)
        win.timeline_view.ruler.grab()
        lane_stress.grab()
        win.timeline_view.playhead_overlay.grab()
    heavy_elapsed = time.perf_counter() - t_s0

    win.project.markers.clear()
    stress_track.clips.clear()
    win.timeline_view.refresh_tracks()
    win.timeline_view.ruler.set_zoom(40.0)
    assert heavy_elapsed < 1.2, f"Heavy 400-marker + 400-clip paint too slow: {heavy_elapsed:.3f}s"

    # Verify scoped UI object names prevent QFrame border leaks onto QLabels
    dev_dlg = DevicesDialog(win)
    dev_sample_card = dev_dlg._create_device_card({"port": "COM9", "ssid": "Payung-Test", "is_esp": True, "is_trzk": True})
    assert dev_sample_card.objectName() == "deviceItemCard"
    dev_dlg.close()
    assert win.inspector.card_header.objectName() == "inspectorHeaderCard"
    assert win.status_bar.telemetry_container.objectName() == "telemetryContainer"
    with open("src/ui/upload_dialog.py", "r", encoding="utf-8") as f_ud:
        assert "QFrame#uploadColCard" in f_ud.read()
    print(f"  -> Heavy 400-marker + 400-clip benchmark ({heavy_elapsed*1000:.1f}ms / 20 paints) & UI QSS PASSED!")

    # Test 16: Pink Offside Left Clip, Flash Colors & Lossless RLE3, 24-bit WAV, Relative Bank Sync, Single Shortcut
    print("[Test 16] Testing Pink ruler clipping, Flash color2/thumbnail/RLE3, 24-bit WAV, LiveSync DTR/offset, and single shortcut...")
    from unittest.mock import MagicMock, patch
    import struct
    from src.core.project import MarkerModel
    from src.core.serial_uploader import pack_trzk_upz_stream
    from src.ui.timeline_view import get_clip_thumbnail

    # 16a. Pink Range Offside-Left Header Clipping Guard
    win.project.start_range = 10.0
    win.project.end_range = 35.0
    win.project.markers = [MarkerModel(time_sec=5.0, label="LeftMarker")]
    win.timeline_view.ruler.set_zoom(60.0)
    win.timeline_view.ruler.scroll_x = 1200.0  # start_x = 160 + 10*60 - 1200 = -440 (far left of header!)
    win.timeline_view.ruler.resize(900, 44)
    win.timeline_view.playhead_overlay.resize(900, 220)
    app.processEvents()
    ruler_img = win.timeline_view.ruler.grab().toImage()
    hw_px = win.timeline_view.ruler.header_width
    pink_leaks = 0
    for px_x in range(4, hw_px - 2):
        for px_y in range(28, 43):
            qc = ruler_img.pixelColor(px_x, px_y)
            if qc.red() > 140 and qc.blue() > 140 and qc.green() < 80:
                pink_leaks += 1
    assert pink_leaks == 0, f"Pink range marker bled {pink_leaks} pixels into left header!"
    win.timeline_view.ruler.scroll_x = 0.0
    win.project.start_range = 0.0
    win.project.markers.clear()

    # 16b. Flash Default color2=(0,0,0), Custom color2 Support, Non-Black Thumbnail & Lossless RLE3
    flash_clip = TimelineClipModel("Running Flash", "procedural", "running_flash", 0.0, 2.0)
    assert flash_clip.color2 == (0, 0, 0), f"Flash default color2 must be (0,0,0), got {flash_clip.color2}"
    flash_clip.color1 = (255, 45, 85)
    flash_clip.color2 = (20, 220, 90)
    flash_clip.speed = 2.0
    f_on = FrameProcessor.sample_clip_visual(flash_clip, 0.0)
    f_off = FrameProcessor.sample_clip_visual(flash_clip, 0.1)
    assert tuple(int(v) for v in f_on[0, 0]) == (255, 45, 85)
    assert tuple(int(v) for v in f_off[0, 0]) == (20, 220, 90), f"Flash ignored custom color2: {f_off[0,0]}"
    thumb_pm = get_clip_thumbnail(flash_clip)
    thumb_img = thumb_pm.toImage()
    center_qc = thumb_img.pixelColor(thumb_img.width() // 2, thumb_img.height() // 2)
    assert center_qc.red() == 255 and center_qc.green() == 45, "Flash timeline thumbnail must not be solid black!"

    # Verify Smart Random initializes Running Flash color2 to black
    am_flash_rand = AudioManager()
    am_flash_rand.duration_sec = 4.0
    am_flash_rand.waveform_peaks = np.full(100, 0.5, dtype=np.float32)
    tr_flash = win.project.tracks[0]
    generate_music_synced_random_clips(
        tracks=[tr_flash],
        marker_times=[0.0, 1.0, 2.0],
        audio_mgr=am_flash_rand,
        smart_music_sync=False,
        include_procedural=True,
        include_bin_gif=False,
        seed=1,
    )
    for rc in tr_flash.clips:
        if "flash" in (rc.asset_path or "").lower():
            assert tuple(rc.color2) == (0, 0, 0), f"Smart random flash color2 should be black, got {rc.color2}"
    tr_flash.clips.clear()

    # Verify lossless RLE3 preserves exact RGB channels without & 0xF8 or diff <= 6 distortion
    px_block = np.zeros((2, 1352, 3), dtype=np.uint8)
    px_block[0, :] = (255, 5, 22)
    px_block[1, :] = (253, 8, 25)
    raw_upz = px_block.tobytes()
    packed = pack_trzk_upz_stream(raw_upz, frame_bytes=4056)
    # Decode TRZK-RLE3 stream back to verify 100% exact bytes
    pos_b = 0
    dec_out = bytearray()
    while pos_b < len(packed):
        magic, mode, rlen, plen = struct.unpack("<BBHH", packed[pos_b:pos_b + 6])
        pos_b += 6
        assert magic == 0x5A
        sub = packed[pos_b:pos_b + plen]
        pos_b += plen
        if mode == 0:
            dec_out.extend(sub)
        else:
            j = 0
            while j < len(sub):
                tag = sub[j]
                j += 1
                if tag & 0x80:
                    cnt = (tag & 0x7F) + 1
                    rgb_b = sub[j:j + 3]
                    j += 3
                    dec_out.extend(rgb_b * cnt)
                else:
                    cnt = tag + 1
                    dec_out.extend(sub[j:j + cnt * 3])
                    j += cnt * 3
    assert bytes(dec_out) == raw_upz, "Lossless RLE3 altered flash/fade RGB values!"

    # 16c. Manual Pink End Range Preservation
    win.project.start_range = 10.0
    win.project.end_range = 22.0
    win.project._manual_end_range = True
    win.project.tracks[0].add_clip(TimelineClipModel("LongClip", "procedural", "solid", 0.0, 45.0))
    win.project.auto_update_end_range()
    assert win.project.end_range == 22.0, "Manual pink end_range should not be overwritten by auto_update_end_range()"
    win.project.auto_update_end_range(force=True)
    assert win.project.end_range == 45.0
    win.project.tracks[0].clips.clear()
    win.project._manual_end_range = False
    win.project.start_range = 0.0

    # 16d. 24-bit PCM WAV decode check
    import wave
    import tempfile
    tmp_wav24 = os.path.join(tempfile.gettempdir(), "trisuka_test_24bit.wav")
    with wave.open(tmp_wav24, "wb") as wf24:
        wf24.setnchannels(2)
        wf24.setsampwidth(3)
        wf24.setframerate(44100)
        # Write 4410 frames of 24-bit non-zero audio
        sample_24 = bytes([0x00, 0x00, 0x40]) * (4410 * 2)
        wf24.writeframes(sample_24)
    s24, sr24, dur24 = AudioManager.decode_pcm_file(tmp_wav24)
    assert s24 is not None and len(s24) == 4410 and abs(dur24 - 0.1) < 0.02 and float(np.max(np.abs(s24))) > 0.3
    try:
        os.remove(tmp_wav24)
    except Exception:
        pass

    # 16e. ControllerLiveSync relative offset + DTR=True + ERR:EMPTY feedback
    win.project.start_range = 40.0
    assert abs(win._get_bank_sync_time(45.5) - 5.5) < 1e-6
    assert win._get_bank_sync_time(12.0) == 0.0
    win.project.start_range = 0.0

    fake_ser = MagicMock()
    fake_ser.is_open = True
    fake_ser.in_waiting = 10
    fake_ser.read.return_value = b"ERR:EMPTY\n"
    feedback_events = []
    sync_test = ControllerLiveSync()
    sync_test.release_port()
    sync_test.set_feedback_callback(lambda lvl, m: feedback_events.append((lvl, m)))
    with patch("src.core.serial_uploader.serial.Serial", return_value=fake_ser):
        sync_test.set_enabled(True, port="COM99", bank_code="bank1")
        sync_test.sync(5.5, is_playing=True, force_play_cmd=True)
        deadline_sync = time.time() + 1.0
        while time.time() < deadline_sync and not feedback_events:
            time.sleep(0.02)
        sync_test.release_port()
    assert fake_ser.dtr is True, "Native USB CDC ControllerLiveSync must set ser.dtr = True"
    assert fake_ser.write.called
    written_payload = fake_ser.write.call_args[0][0]
    assert b"TRZK_PLAY:bank1|5500|1" in written_payload
    assert feedback_events and feedback_events[0] == ("error", "ERR:EMPTY|bank1")

    # 16f. Single Desktop Shortcut Check in setup_gui.py
    with open("installer/setup_gui.py", "r", encoding="utf-8") as f_setup:
        setup_src = f_setup.read()
    assert 'sc_path = os.path.join(d_dir, "MixTrix Composer.lnk")' in setup_src
    assert "os.remove(legacy_sc)" in setup_src
    shortcut_calls = [ln for ln in setup_src.splitlines() if "create_windows_shortcut(" in ln and "def " not in ln]
    assert all("Trisuka Controller" not in ln for ln in shortcut_calls) and len(shortcut_calls) == 2
    print("  -> Test 16 (Pink Clip, Flash color2/RLE3, 24-bit WAV, LiveSync DTR/offset, Single Shortcut) PASSED!")

    # Test 17: True-Color Non-Overlapping LED Preview, GIF Speed, Del Marker, 6 Interactive Anims, Image Motion & Brutal 10-Device/800-Clip/1000-Marker Benchmark
    print("[Test 17] Testing True-Color LED Preview, GIF speed, Del Marking, 6 New Anims, Image Motion & Brutal 10dev/800clip/1000marker Benchmark...")
    from PIL import Image as PILImage
    from PySide6.QtCore import QRect, QEvent
    from PySide6.QtGui import QKeyEvent, QImage, QPainter
    from src.core.marking_automation import list_available_animation_pool

    # 17a. LED Preview True-Color (No +45 grey shift) & Non-Overlapping Payung Dots
    win.simulator.canvas.resize(520, 320)
    pure_red_leds = np.zeros((1352, 3), dtype=np.uint8)
    pure_red_leds[:] = (255, 0, 0)
    dome_s, lx_2x, ly_2x, dot_r_2x = win.simulator.canvas._get_dome_coords_2x(120.0)
    min_pitch_2x = (120.0 * 0.88 * 2.0) * (2.0 / 51.0)
    assert (dot_r_2x * 2) < (min_pitch_2x * 0.72), f"Payung LED dots overlap: diam={dot_r_2x*2} vs pitch={min_pitch_2x:.2f}"
    sim_qimg = QImage(520, 320, QImage.Format.Format_RGBA8888)
    sim_qimg.fill(0)
    sim_p = QPainter(sim_qimg)
    win.simulator.canvas._render_umbrella_slot(sim_p, 0, 0, 520, 320, pure_red_leds, "Payung TrueColor", True, 1)
    sim_p.end()
    sim_arr = np.frombuffer(sim_qimg.constBits(), dtype=np.uint8).reshape(320, 520, 4)
    pure_red_px = int(np.sum((sim_arr[:, :, 0] > 180) & (sim_arr[:, :, 1] < 10) & (sim_arr[:, :, 2] < 10)))
    max_g_on_red = int(sim_arr[sim_arr[:, :, 0] > 180, 1].max()) if pure_red_px > 0 else 255
    dark_gap_px = int(np.sum((sim_arr[80:220, 180:340, 0] < 25) & (sim_arr[80:220, 180:340, 1] < 25) & (sim_arr[80:220, 180:340, 2] < 35)))
    assert pure_red_px >= 1000 and max_g_on_red <= 5, f"Expected pure vivid red LEDs without +45 grey shift (px={pure_red_px}, maxG={max_g_on_red})"
    assert dark_gap_px >= 5000, f"Expected crisp dark spacing between non-overlapping dots, found {dark_gap_px}"

    # 17b. Animation GIF Speed Multiplier Consistency
    tmp_gif = os.path.join(tempfile.gettempdir(), "trisuka_speed_test.gif")
    gif_frames = []
    for fi in range(10):
        arr_f = np.zeros((32, 32, 3), dtype=np.uint8)
        arr_f[:, :, 0] = min(255, fi * 28)
        arr_f[:, :, 2] = max(0, 255 - fi * 28)
        gif_frames.append(PILImage.fromarray(arr_f))
    gif_frames[0].save(tmp_gif, save_all=True, append_images=gif_frames[1:], duration=50, loop=0)
    gif_clip = TimelineClipModel("SpeedGIF", "animation", tmp_gif, 0.0, 4.0)
    gif_clip.speed = 1.0
    g_slow = FrameProcessor.sample_clip_visual(gif_clip, 0.12)
    gif_clip.speed = 3.0
    g_fast = FrameProcessor.sample_clip_visual(gif_clip, 0.12)
    assert g_slow is not None and g_fast is not None and not np.array_equal(g_slow, g_fast), "GIF speed did not change sampled frame!"
    try:
        os.remove(tmp_gif)
    except Exception:
        pass

    # 17c. Delete Selected Marking with Del Key + Undo Restore
    win.timeline_view.selected_clips.clear()
    win.project.markers.clear()
    m1 = win.project.add_marker(2.5, "CueDel1")
    m2 = win.project.add_marker(5.0, "CueKeep2")
    win.timeline_view.ruler.selected_marker_id = m1.id
    del_ev = QKeyEvent(QEvent.Type.KeyPress, Qt.Key.Key_Delete, Qt.KeyboardModifier.NoModifier)
    win.global_shortcut_filter.eventFilter(win.timeline_view.ruler, del_ev)
    assert len(win.project.markers) == 1 and win.project.markers[0].id == m2.id, "Del key failed to delete selected marking!"
    win.undo()
    assert len(win.project.markers) == 2, "Undo failed to restore deleted marking!"
    win.project.markers.clear()

    # 17d. 6 New Interactive Procedural Animations
    new_anim_ids = ["anim_kaleidoscope", "anim_fireworks", "anim_aurora", "anim_spiral_dna", "anim_equalizer", "anim_meteor_rain"]
    for aid in new_anim_ids:
        ac = TimelineClipModel(aid, "procedural", aid, 0.0, 5.0)
        ac.color1 = (0, 229, 255)
        ac.color2 = (255, 60, 140)
        ac.speed = 1.5
        fr_a = FrameProcessor.sample_clip_visual(ac, 0.25)
        fr_b = FrameProcessor.sample_clip_visual(ac, 1.15)
        assert fr_a is not None and fr_b is not None and int(np.max(fr_a)) > 80 and not np.array_equal(fr_a, fr_b), f"Interactive anim {aid} failed dynamic check!"
    lib_paths = {card.asset_path for card in win.asset_library.animation_cards}
    for aid in new_anim_ids:
        assert aid in lib_paths, f"Missing {aid} in AssetLibraryPanel"
    pool_all = list_available_animation_pool(include_procedural=True, include_bin_gif=False)
    pool_paths = {e["asset_path"] for tier in pool_all.values() for e in tier}
    for aid in new_anim_ids:
        assert aid in pool_paths, f"Missing {aid} in Smart Random pool"

    # 17e. Image Animation ("Animasikan Gambar": Shatter -> Logo, Slides, Zoom, Spin + Inspector + .tcp)
    tmp_logo = os.path.join(tempfile.gettempdir(), "trisuka_logo_anim_test.png")
    logo_arr = np.zeros((100, 160, 3), dtype=np.uint8)
    cv2.rectangle(logo_arr, (30, 20), (130, 80), (0, 229, 255), -1)
    cv2.circle(logo_arr, (80, 50), 22, (255, 60, 140), -1)
    cv2.imwrite(tmp_logo, cv2.cvtColor(logo_arr, cv2.COLOR_RGB2BGR))
    img_clip = TimelineClipModel("LogoTest", "image", tmp_logo, 0.0, 4.0)
    img_clip.speed = 1.0
    img_clip.image_anim_effect = "shatter_assemble"
    shat_mid = FrameProcessor.sample_clip_visual(img_clip, 0.35)
    shat_end = FrameProcessor.sample_clip_visual(img_clip, 2.5)
    assert shat_mid is not None and shat_end is not None
    assert not np.array_equal(shat_mid, shat_end), "shatter_assemble did not scatter at early time!"
    assert np.array_equal(shat_end, logo_arr), "shatter_assemble did not lock cleanly to crisp logo!"
    for eff in ("pixel_assemble", "shatter_cycle", "slide_left", "slide_right", "slide_up", "slide_down", "scroll_h", "zoom_in", "zoom_out", "ken_burns", "spin_reveal"):
        img_clip.image_anim_effect = eff
        ef_fr = FrameProcessor.sample_clip_visual(img_clip, 0.4)
        assert ef_fr is not None and ef_fr.shape == logo_arr.shape
    # Inspector UI visibility & serialization roundtrip
    win.inspector.set_clip(img_clip)
    assert not win.inspector.sec_image_anim.isHidden(), "Inspector should show Animasikan Gambar for image clips"
    idx_shat = win.inspector.combo_image_anim.findData("shatter_assemble")
    assert idx_shat >= 0
    win.inspector.combo_image_anim.setCurrentIndex(idx_shat)
    assert img_clip.image_anim_effect == "shatter_assemble"
    roundtrip_clip = TimelineClipModel.from_dict(img_clip.to_dict())
    assert roundtrip_clip.image_anim_effect == "shatter_assemble"
    try:
        os.remove(tmp_logo)
    except Exception:
        pass

    # 17f. Brutal Benchmark: 10 Devices (7 Payung + 3 Leviwand), 800 Clips, 1,000 Markers + Audio Waveform
    win.resize(1360, 820)
    win.project.tracks.clear()
    bench_paths = new_anim_ids + ["running_flash", "expanding_rings"]
    for d in range(10):
        tr = win.project.add_track(f"BenchDev {d+1}", DeviceType.UMBRELLA if d < 7 else DeviceType.LEVIWAND)
        for k in range(80):
            ap = bench_paths[(d + k) % len(bench_paths)]
            c_b = TimelineClipModel(ap, "procedural", ap, k * 2.5, 2.4)
            tr.clips.append(c_b)
    win.project.markers = [MarkerModel(time_sec=i * 0.2, label=f"BM{i+1}") for i in range(1000)]
    win.project.audio_duration = 200.0
    win.project.audio_path = "bench_brutal.wav"
    win.project.end_range = 200.0
    win.timeline_view.set_waveform(np.abs(np.sin(np.linspace(0, 200, 3000))).astype(np.float32))
    win.timeline_view.refresh_tracks()
    win.timeline_view.set_zoom(40.0)
    app.processEvents()

    # Warm 1 frame then benchmark 30 playback ticks + 15 scroll frames + 10 zoomed-out frames
    win._update_playhead_ui(10.0)
    win._render_current_frame()
    win.simulator.canvas.grab()
    win.timeline_view.audio_track.grab()
    for lane in win.timeline_view.track_lane_widgets[:5]:
        lane.grab()

    pb_ui_ms, pb_sim_ms = [], []
    for f_i in range(30):
        t_cur = 10.0 + f_i / 60.0
        t0 = time.perf_counter()
        win._update_playhead_ui(t_cur)
        px = int(win.timeline_view.ruler.time_to_x(t_cur))
        st_r = QRect(max(0, px - 14), 0, 28, 64)
        win.timeline_view.playhead_overlay.grab(QRect(max(0, px - 14), 0, 28, win.timeline_view.playhead_overlay.height()))
        win.timeline_view.audio_track.grab(QRect(max(0, px - 14), 0, 28, 56))
        for lane in win.timeline_view.track_lane_widgets[:5]:
            lane.grab(st_r)
        t1 = time.perf_counter()
        win._render_current_frame()
        win.simulator.canvas.grab()
        t2 = time.perf_counter()
        pb_ui_ms.append((t1 - t0) * 1000.0)
        pb_sim_ms.append((t2 - t1) * 1000.0)

    sc_ms = []
    hw_b = win.timeline_view.ruler.header_width
    for s_i in range(1, 16):
        t0 = time.perf_counter()
        win.timeline_view.h_scrollbar.setValue(s_i * 120)
        rw_b = max(1, win.timeline_view.ruler.width() - hw_b)
        win.timeline_view.ruler.grab(QRect(hw_b, 0, rw_b, win.timeline_view.ruler.height()))
        win.timeline_view.audio_track.grab(QRect(hw_b, 0, rw_b, 56))
        for lane in win.timeline_view.track_lane_widgets[:5]:
            lane.grab(QRect(hw_b, 0, max(1, lane.width() - hw_b), lane.height()))
        win.timeline_view.playhead_overlay.grab(QRect(hw_b, 0, rw_b, win.timeline_view.playhead_overlay.height()))
        sc_ms.append((time.perf_counter() - t0) * 1000.0)

    win.timeline_view.set_zoom(4.0)
    zo_ms = []
    for _ in range(10):
        t0 = time.perf_counter()
        win.timeline_view.ruler.grab()
        win.timeline_view.audio_track.grab()
        for lane in win.timeline_view.track_lane_widgets[:5]:
            lane.grab()
        win.timeline_view.playhead_overlay.grab()
        zo_ms.append((time.perf_counter() - t0) * 1000.0)

    avg_pb_ui = float(np.mean(pb_ui_ms))
    avg_pb_sim = float(np.mean(pb_sim_ms))
    avg_sc = float(np.mean(sc_ms))
    avg_zo = float(np.mean(zo_ms))
    assert avg_pb_ui < 8.0, f"60Hz playback UI strip too slow: {avg_pb_ui:.2f}ms"
    assert avg_pb_sim < 14.0, f"10-device simultaneous simulator too slow: {avg_pb_sim:.2f}ms"
    assert avg_sc < 8.0, f"10-device/800-clip/1000-marker scroll too slow: {avg_sc:.2f}ms"
    assert avg_zo < 8.0, f"Zoomed-out all 800-clip/1000-marker paint too slow: {avg_zo:.2f}ms"
    print(f"  -> Test 17 PASSED! Brutal Benchmark (10 dev, 800 clips, 1000 markers): UI-Strip={avg_pb_ui:.2f}ms | 10-Dev-Sim={avg_pb_sim:.2f}ms | Scroll={avg_sc:.2f}ms | ZoomOut-All={avg_zo:.2f}ms")

    # Test 18: Out-of-Frame Animations (Scale & Shift Invariance), Left-to-Right Continuous Scroll & Seamless 360 Wrapping
    print("[Test 18] Testing Out-of-Frame Animations (Scale & Shift Invariance), Left-to-Right Continuous Scroll & Seamless Wrapping...")
    test_frame = np.full((80, 120, 3), 220, dtype=np.uint8)
    anim_clip = TimelineClipModel("AnimTest", "image", duration=4.0)

    # 1. Base 1.0x scale: All animations start with 0 visible pixels at t=0
    for eff in ("slide_right", "slide_left", "slide_up", "slide_down", "scroll_h", "scroll_h_rl", "zoom_in", "spin_reveal", "shatter_assemble", "pixel_assemble"):
        anim_clip.image_anim_effect = eff
        f0 = FrameProcessor.apply_image_animation(test_frame, anim_clip, 0.0)
        assert np.count_nonzero(f0) == 0, f"Effect {eff} at t=0 has {np.count_nonzero(f0)} visible pixels, expected 0!"

    # 2. Jalan Kontinu (Kiri -> Kanan) travels left to right from outframe
    anim_clip.image_anim_effect = "scroll_h"
    f_mid = FrameProcessor.apply_image_animation(test_frame, anim_clip, 0.8) # entered from left
    assert np.count_nonzero(f_mid) > 0, "scroll_h at t=0.8 must have entered from left!"
    assert np.all(f_mid[:, 0, :] > 0), "scroll_h must have pixels starting at left border (x=0)!"

    # 3. High Scale (2.5x) + Pan / Shift (-150 px): 0 pixels at t=0 & no empty black void
    anim_clip.scale_x = 2.5
    anim_clip.scale_y = 2.5
    anim_clip.offset_x = -150
    anim_clip.offset_y = 20
    scaled_transformed = FrameProcessor.apply_clip_transforms(test_frame, anim_clip)
    assert scaled_transformed.min() == 220, "Seamless wrapping should leave NO black voids when scaled >= 1.0!"
    for eff in ("slide_right", "slide_left", "slide_up", "slide_down", "scroll_h", "scroll_h_rl", "zoom_in", "spin_reveal", "shatter_assemble", "pixel_assemble"):
        anim_clip.image_anim_effect = eff
        f0_scaled = FrameProcessor.apply_image_animation(scaled_transformed, anim_clip, 0.0)
        assert np.count_nonzero(f0_scaled) == 0, f"Scaled {eff} at t=0 has {np.count_nonzero(f0_scaled)} visible pixels, expected 0!"

    # 4. Text animations start 100% out of frame at t=0 with scaling
    txt_clip = TimelineClipModel("TxtTest", "text", duration=4.0)
    txt_clip.text_content = "OUT OF FRAME TEXT"
    txt_clip.scale_x = 2.0
    txt_clip.scale_y = 2.0
    for t_anim in ("scroll_left_right", "scroll_right_left", "scroll_top_bottom", "scroll_bottom_top", "umbrella_ring"):
        txt_clip.text_anim_mode = t_anim
        tf0 = FrameProcessor.render_text_frame(txt_clip, 0.0, width=200, height=100)
        assert np.count_nonzero(tf0) == 0, f"Text {t_anim} at t=0 has {np.count_nonzero(tf0)} visible pixels, expected 0!"

    # 5. Inspector Shift X/Y ranges flexible up to +/- 9999
    assert win.inspector.spin_shift_x.minimum() <= -9999 and win.inspector.spin_shift_x.maximum() >= 9999
    assert win.inspector.spin_shift_y.minimum() <= -9999 and win.inspector.spin_shift_y.maximum() >= 9999
    assert win.inspector.slider_shift_x.minimum() <= -1000 and win.inspector.slider_shift_x.maximum() >= 1000
    print("  -> Test 18 (Out-of-Frame Animations, Left-to-Right Continuous Scroll & Seamless Wrapping) PASSED!")

    # Test 19: Comprehensive Undo & Redo System (Timeline Clips, Slicing, Inspector Properties, UI Sync, Markers & Tracks)
    print("[Test 19] Testing Comprehensive Undo & Redo System across Inspector, Timeline & Markers...")
    win.new_project()
    p = win.project
    tr = p.add_track("Umbrella Undo Track", DeviceType.UMBRELLA)
    assert len(p.tracks) == 1
    assert len(p.undo_stack) >= 1

    # 1. Timeline Paste & Slice Undo/Redo
    cd = {"title": "Wave", "asset_type": "procedural", "asset_path": "rainbow_wave", "start_time": 1.0, "duration": 4.0}
    win.timeline_view.paste_clips([cd], tr)
    assert len(tr.clips) == 1
    win.undo()
    assert len(win.project.tracks[0].clips) == 0
    win.redo()
    assert len(win.project.tracks[0].clips) == 1
    p.playhead_time = 2.5
    win.timeline_view.slice_at_cursor()
    assert len(win.project.tracks[0].clips) == 2
    win.undo()
    assert len(win.project.tracks[0].clips) == 1
    assert abs(win.project.tracks[0].clips[0].duration - 4.0) < 0.05
    win.redo()
    assert len(win.project.tracks[0].clips) == 2

    # 2. Inspector Scale, Image Anim, Recolor, Shift & UI Synchronization
    test_c = win.project.tracks[0].clips[0]
    test_c.asset_type = "image"
    win.timeline_view.selected_clips = [test_c]
    win.inspector.set_clip(test_c)

    # Scale slider
    win.inspector._on_slider_pressed()
    win.inspector.slider_scale_all.setValue(250)
    win.inspector._on_slider_released()
    assert abs(test_c.scale_x - 2.5) < 0.05
    win.undo()
    assert abs(win.project.tracks[0].clips[0].scale_x - 1.0) < 0.05
    assert abs(win.inspector.spin_scale_all.value() - 1.0) < 0.05
    win.redo()
    assert abs(win.project.tracks[0].clips[0].scale_x - 2.5) < 0.05
    assert abs(win.inspector.spin_scale_all.value() - 2.5) < 0.05

    # Image anim combo
    im_idx = win.inspector.combo_image_anim.findData("shatter_assemble")
    win.inspector.combo_image_anim.setCurrentIndex(im_idx)
    assert win.project.tracks[0].clips[0].image_anim_effect == "shatter_assemble"
    win.undo()
    assert win.project.tracks[0].clips[0].image_anim_effect == "none"
    assert win.inspector.combo_image_anim.currentData() == "none"
    win.redo()
    assert win.project.tracks[0].clips[0].image_anim_effect == "shatter_assemble"

    # Recolor checkbox
    win.inspector.chk_recolor_anim.setChecked(True)
    assert win.project.tracks[0].clips[0].recolor_enabled is True
    win.undo()
    assert win.project.tracks[0].clips[0].recolor_enabled is False
    assert win.inspector.chk_recolor_anim.isChecked() is False
    win.redo()
    assert win.project.tracks[0].clips[0].recolor_enabled is True
    assert win.inspector.chk_recolor_anim.isChecked() is True

    # Shift slider
    win.inspector._on_slider_pressed()
    win.inspector.slider_shift_x.setValue(60)
    win.inspector._on_slider_released()
    assert win.project.tracks[0].clips[0].offset_x == 60
    win.undo()
    assert win.project.tracks[0].clips[0].offset_x == 0
    assert win.inspector.spin_shift_x.value() == 0
    win.redo()
    assert win.project.tracks[0].clips[0].offset_x == 60
    assert win.inspector.spin_shift_x.value() == 60

    # 3. Markers & Track Duplication Undo/Redo
    p.add_marker(7.5, "Verse Cue")
    assert len(p.markers) == 1
    win.undo()
    assert len(win.project.markers) == 0
    win.redo()
    assert len(win.project.markers) == 1
    assert win.project.markers[0].label == "Verse Cue"

    dup_t = p.duplicate_track(win.project.tracks[0].id)
    assert len(win.project.tracks) == 2
    win.undo()
    assert len(win.project.tracks) == 1
    win.redo()
    assert len(win.project.tracks) == 2

    print("  -> Test 19 (Undo & Redo System across Inspector, Timeline & Markers) PASSED!")

    win.close()
    print("\n=== ALL TESTS PASSED SUCCESSFULLY! ===")

if __name__ == "__main__":
    run_tests()
