"""
Audio Manager for MixTrix Composer:
- High-Definition Audio Loading and Waveform Extraction (WAV / MP3 / M4A / FLAC / MP4 Audio)
- Multi-Band Beat Analysis (Bass/Kick, Snare/Transients, Tempo BPM, Musical Drops)
- Real-time audio playback synchronization using QtMultimedia
"""

import os
import sys
import wave
import struct
import numpy as np
from typing import Optional, List, Tuple, Dict, Any
from PySide6.QtCore import QObject, Signal, QUrl, QEventLoop, QTimer
from PySide6.QtMultimedia import QMediaPlayer, QAudioOutput, QAudioDecoder, QAudioFormat, QMediaDevices


class AudioManager(QObject):
    position_changed = Signal(float)  # emits current audio position in seconds
    playback_ended = Signal()
    waveform_updated = Signal()
    audio_device_changed = Signal(str)  # emits new default audio device description

    def __init__(self, parent=None):
        super().__init__(parent)
        self.player = QMediaPlayer(self)
        self._media_devices = QMediaDevices(self)
        default_dev = QMediaDevices.defaultAudioOutput()
        self.audio_output = QAudioOutput(default_dev, self) if not default_dev.isNull() else QAudioOutput(self)
        self._active_device_id: bytes = bytes(default_dev.id()) if not default_dev.isNull() else b""
        self.player.setAudioOutput(self.audio_output)
        self.audio_output.setVolume(1.0)

        self.current_file: Optional[str] = None
        self.duration_sec: float = 0.0
        self.waveform_peaks: np.ndarray = np.zeros(0, dtype=np.float32)
        self.bass_peaks: np.ndarray = np.zeros(0, dtype=np.float32)
        self.transient_peaks: np.ndarray = np.zeros(0, dtype=np.float32)
        self.onset_peaks: np.ndarray = np.zeros(0, dtype=np.float32)
        self._onset_100hz: np.ndarray = np.zeros(0, dtype=np.float32)
        self.estimated_bpm: float = 120.0
        self.first_beat_offset: float = 0.0
        self._want_playing: bool = False
        self._pending_seek_ms: Optional[int] = None

        self.player.positionChanged.connect(self._on_player_position_changed)
        self.player.playbackStateChanged.connect(self._on_player_state_changed)
        self.player.durationChanged.connect(self._on_player_duration_changed)
        self.player.mediaStatusChanged.connect(self._on_media_status_changed)

        # Auto hot-swap audio output when headset / Bluetooth / USB speaker is plugged or unplugged
        self._media_devices.audioOutputsChanged.connect(self._on_audio_outputs_changed)
        self._device_retry_timer = QTimer(self)
        self._device_retry_timer.setSingleShot(True)
        self._device_retry_timer.timeout.connect(lambda: self._sync_default_audio_device(force=False))
        # Lightweight fallback watcher for Realtek 3.5mm jack-sense switches on Windows
        self._device_watch_timer = QTimer(self)
        self._device_watch_timer.setInterval(1500)
        self._device_watch_timer.timeout.connect(lambda: self._sync_default_audio_device(force=False))
        self._device_watch_timer.start()

    def _on_audio_outputs_changed(self):
        """Triggered immediately by OS when audio endpoints are added/removed/changed."""
        self._sync_default_audio_device(force=False)
        # Windows often promotes a newly plugged headset to default ~200-350ms later
        self._device_retry_timer.start(300)

    def _sync_default_audio_device(self, force: bool = False):
        """Rebinds QAudioOutput to the current OS default output device seamlessly."""
        try:
            new_dev = QMediaDevices.defaultAudioOutput()
            if new_dev.isNull():
                return
            new_id = bytes(new_dev.id())
            if not force and new_id == self._active_device_id:
                return

            self._active_device_id = new_id
            was_playing = (
                self.player.playbackState() == QMediaPlayer.PlaybackState.PlayingState
                or self._want_playing
            )
            pos_ms = self.player.position()
            vol = self.audio_output.volume() if self.audio_output is not None else 1.0
            muted = self.audio_output.isMuted() if self.audio_output is not None else False

            old_out = self.audio_output
            new_out = QAudioOutput(new_dev, self)
            new_out.setVolume(vol)
            new_out.setMuted(muted)
            self.audio_output = new_out
            self.player.setAudioOutput(new_out)
            if old_out is not None:
                old_out.deleteLater()

            if was_playing and self.current_file:
                if pos_ms > 0:
                    self.player.setPosition(pos_ms)
                self.player.play()

            self.audio_device_changed.emit(new_dev.description() or "Default Audio")
        except Exception as e:
            print("Audio device hot-swap warning:", e)

    def is_loaded(self) -> bool:
        return bool(self.current_file and os.path.exists(self.current_file))

    def _on_media_status_changed(self, status):
        if status in (QMediaPlayer.MediaStatus.LoadedMedia, QMediaPlayer.MediaStatus.BufferedMedia):
            if self._pending_seek_ms is not None:
                pos = self._pending_seek_ms
                self._pending_seek_ms = None
                self.player.setPosition(pos)
            if self._want_playing and self.player.playbackState() != QMediaPlayer.PlaybackState.PlayingState:
                self.player.play()

    def _on_player_duration_changed(self, dur_ms: int):
        if self.current_file and dur_ms > 0:
            player_dur = dur_ms / 1000.0
            if self.duration_sec <= 0.1 or abs(self.duration_sec - player_dur) > 0.5:
                self.duration_sec = player_dur

    def load_audio(self, file_path: str) -> bool:
        """
        Loads an audio file, calculates waveform & multi-band beat features,
        and ensures QMediaPlayer transitions to LoadedMedia ready for instant playback.
        """
        if not os.path.exists(file_path):
            return False

        self._want_playing = False
        self._pending_seek_ms = None
        self.player.stop()
        self.current_file = file_path
        if self.audio_output.volume() <= 0.0:
            self.audio_output.setVolume(1.0)
        self.player.setSource(QUrl.fromLocalFile(file_path))

        # Generate waveform & beat data (spins Qt loop for MP3/M4A, or fast WAV path)
        self._extract_waveform(file_path)

        # Wait briefly if FFmpeg backend is still finishing async LoadingMedia -> LoadedMedia
        if self.player.mediaStatus() == QMediaPlayer.MediaStatus.LoadingMedia:
            wait_loop = QEventLoop()
            wait_timer = QTimer()
            wait_timer.setSingleShot(True)

            def _check_loaded(st):
                if st != QMediaPlayer.MediaStatus.LoadingMedia and wait_loop.isRunning():
                    wait_loop.quit()

            self.player.mediaStatusChanged.connect(_check_loaded)
            wait_timer.timeout.connect(wait_loop.quit)
            wait_timer.start(400)
            try:
                wait_loop.exec()
            finally:
                wait_timer.stop()
                try:
                    self.player.mediaStatusChanged.disconnect(_check_loaded)
                except Exception:
                    pass

        if self.duration_sec <= 0.1 and self.player.duration() > 0:
            self.duration_sec = self.player.duration() / 1000.0
        return True

    @staticmethod
    def decode_pcm_file(file_path: str, timeout_ms: int = 10000) -> Tuple[Optional[np.ndarray], int, float]:
        """
        Safely decodes an audio (WAV/MP3/M4A/AAC/FLAC) or video (MP4/MKV/MOV) file
        into mono float32 PCM samples normalized to [-1, 1].
        Always stops QAudioDecoder and disconnects signals before returning to prevent Qt/WMF crashes.
        Returns (samples, sample_rate, duration_sec).
        """
        samples: Optional[np.ndarray] = None
        sample_rate: int = 44100
        duration_sec: float = 0.0

        if not file_path or not os.path.exists(file_path):
            return None, sample_rate, duration_sec

        # 1. Fast direct path for WAV files
        if file_path.lower().endswith(".wav"):
            try:
                is_float32_wav = False
                with open(file_path, "rb") as raw_f:
                    hdr = raw_f.read(64)
                    fmt_pos = hdr.find(b"fmt ")
                    if fmt_pos >= 0 and fmt_pos + 10 <= len(hdr):
                        audio_fmt = struct.unpack_from("<H", hdr, fmt_pos + 8)[0]
                        is_float32_wav = (audio_fmt == 3)

                with wave.open(file_path, "rb") as wf:
                    channels = wf.getnchannels()
                    sampwidth = wf.getsampwidth()
                    sample_rate = wf.getframerate()
                    nframes = wf.getnframes()
                    if sample_rate > 0:
                        duration_sec = nframes / float(sample_rate)

                    raw_frames = wf.readframes(nframes)
                    if sampwidth == 2:
                        raw_arr = np.frombuffer(raw_frames, dtype=np.int16)
                        samples = raw_arr.astype(np.float32) / 32768.0
                    elif sampwidth == 1:
                        raw_arr = np.frombuffer(raw_frames, dtype=np.uint8)
                        samples = (raw_arr.astype(np.float32) - 128.0) / 128.0
                    elif sampwidth == 3:
                        # 24-bit little-endian signed PCM
                        b = np.frombuffer(raw_frames, dtype=np.uint8).reshape(-1, 3)
                        vals = (
                            b[:, 0].astype(np.int32)
                            | (b[:, 1].astype(np.int32) << 8)
                            | (b[:, 2].astype(np.int8).astype(np.int32) << 16)
                        )
                        samples = vals.astype(np.float32) / 8388608.0
                    elif sampwidth == 4 and is_float32_wav:
                        raw_arr = np.frombuffer(raw_frames, dtype=np.float32)
                        samples = np.nan_to_num(raw_arr, nan=0.0, posinf=1.0, neginf=-1.0)
                    elif sampwidth == 4:
                        raw_arr = np.frombuffer(raw_frames, dtype=np.int32)
                        samples = raw_arr.astype(np.float32) / 2147483648.0
                    else:
                        samples = None

                    if channels > 1 and samples is not None and len(samples) >= channels:
                        samples = samples[::channels]
                    if samples is not None and len(samples) > 0:
                        return np.ascontiguousarray(samples, dtype=np.float32), sample_rate, duration_sec
            except Exception:
                samples = None

        # 2. Fast, rock-solid FFmpeg pipe decoder (MP3, M4A, AAC, FLAC, OGG, MP4)
        #    Avoids nested Qt QEventLoop re-entrancy crashes and works reliably in Nuitka builds!
        try:
            import subprocess
            import shutil as _shutil
            ffmpeg_bin = _shutil.which("ffmpeg")
            if not ffmpeg_bin:
                # Also check beside executable, MSYS2, or bundled imageio-ffmpeg (for M4A/AAC/MP3 on any PC!)
                exe_dir = os.path.dirname(os.path.abspath(sys.executable)) if hasattr(os, "path") else ""
                argv_dir = os.path.dirname(os.path.abspath(sys.argv[0])) if getattr(sys, "argv", None) else ""
                for cand in (
                    os.path.join(argv_dir, "ffmpeg.exe"),
                    os.path.join(exe_dir, "ffmpeg.exe"),
                    os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))), "ffmpeg.exe"),
                    r"C:\msys64\ucrt64\bin\ffmpeg.exe",
                    r"C:\ffmpeg\bin\ffmpeg.exe",
                ):
                    if cand and os.path.exists(cand):
                        ffmpeg_bin = cand
                        break
            if not ffmpeg_bin:
                try:
                    import imageio_ffmpeg
                    ffmpeg_bin = imageio_ffmpeg.get_ffmpeg_exe()
                except Exception:
                    ffmpeg_bin = None
            if ffmpeg_bin:
                ff_sr = 8000
                cmd = [
                    ffmpeg_bin, "-v", "error", "-i", file_path,
                    "-vn", "-ac", "1", "-ar", str(ff_sr),
                    "-f", "f32le", "pipe:1",
                ]
                cf = subprocess.CREATE_NO_WINDOW if os.name == "nt" else 0
                proc = subprocess.run(
                    cmd,
                    stdout=subprocess.PIPE,
                    stderr=subprocess.PIPE,
                    timeout=max(5.0, timeout_ms / 1000.0),
                    creationflags=cf,
                )
                if proc.returncode == 0 and proc.stdout and len(proc.stdout) >= 16:
                    usable = (len(proc.stdout) // 4) * 4
                    arr = np.frombuffer(proc.stdout[:usable], dtype=np.float32)
                    arr = np.nan_to_num(arr, nan=0.0, posinf=1.0, neginf=-1.0)
                    if len(arr) > 0:
                        return np.ascontiguousarray(arr, dtype=np.float32), ff_sr, len(arr) / float(ff_sr)
        except Exception:
            pass

        # 3. Fallback Universal QAudioDecoder path (if ffmpeg is unavailable)
        decoder = QAudioDecoder()
        try:
            req_fmt = QAudioFormat()
            req_fmt.setSampleRate(22050)
            req_fmt.setChannelCount(1)
            req_fmt.setSampleFormat(QAudioFormat.SampleFormat.Int16)
            decoder.setAudioFormat(req_fmt)
        except Exception:
            pass

        loop = QEventLoop()
        timer = QTimer()
        timer.setSingleShot(True)
        chunks: List[np.ndarray] = []
        sample_rate = 22050
        channels = 1

        def on_buffer():
            nonlocal sample_rate, channels
            try:
                buf = decoder.read()
                if buf.isValid():
                    raw = bytes(buf.constData())
                    if len(raw) > 0:
                        fmt = buf.format()
                        if fmt.sampleRate() > 0:
                            sample_rate = fmt.sampleRate()
                        if fmt.channelCount() > 0:
                            channels = fmt.channelCount()
                        s_fmt = fmt.sampleFormat()

                        if s_fmt == QAudioFormat.SampleFormat.Float:
                            usable = (len(raw) // 4) * 4
                            arr = np.frombuffer(raw[:usable], dtype=np.float32) if usable > 0 else np.zeros(0, dtype=np.float32)
                        elif s_fmt == QAudioFormat.SampleFormat.Int32:
                            usable = (len(raw) // 4) * 4
                            arr = (np.frombuffer(raw[:usable], dtype=np.int32).astype(np.float32) / 2147483648.0) if usable > 0 else np.zeros(0, dtype=np.float32)
                        elif s_fmt == QAudioFormat.SampleFormat.UInt8:
                            arr = (np.frombuffer(raw, dtype=np.uint8).astype(np.float32) - 128.0) / 128.0
                        else:
                            usable = (len(raw) // 2) * 2
                            arr = (np.frombuffer(raw[:usable], dtype=np.int16).astype(np.float32) / 32768.0) if usable > 0 else np.zeros(0, dtype=np.float32)

                        if channels > 1 and len(arr) >= channels:
                            arr = arr[::channels]
                        if len(arr) > 0:
                            chunks.append(arr.copy())
            except Exception:
                pass

        def on_done(*_args):
            if loop.isRunning():
                loop.quit()

        decoder.bufferReady.connect(on_buffer)
        decoder.finished.connect(on_done)
        decoder.error.connect(on_done)
        timer.timeout.connect(on_done)

        try:
            decoder.setSource(QUrl.fromLocalFile(file_path))
            decoder.start()
            timer.start(max(300, int(timeout_ms)))
            loop.exec()
        except Exception:
            pass
        finally:
            try:
                timer.stop()
            except Exception:
                pass
            try:
                decoder.stop()
            except Exception:
                pass
            for sig, slot in (
                (decoder.bufferReady, on_buffer),
                (decoder.finished, on_done),
                (decoder.error, on_done),
                (timer.timeout, on_done),
            ):
                try:
                    sig.disconnect(slot)
                except Exception:
                    pass

        if chunks:
            samples = np.concatenate(chunks).astype(np.float32)
            if len(samples) > 0 and sample_rate > 0:
                duration_sec = len(samples) / float(sample_rate)
            return np.ascontiguousarray(samples, dtype=np.float32), sample_rate, duration_sec

        return None, sample_rate, 0.0

    @staticmethod
    def _bin_max(arr: np.ndarray, num_bins: int) -> np.ndarray:
        n = len(arr)
        if n == 0 or num_bins <= 0:
            return np.zeros(0, dtype=np.float32)
        if n >= num_bins:
            cs = n // num_bins
            out = np.max(arr[:num_bins * cs].reshape(num_bins, cs), axis=1)
        else:
            xp = np.linspace(0.0, 1.0, n)
            xq = np.linspace(0.0, 1.0, num_bins)
            out = np.interp(xq, xp, arr)
        mx = float(np.max(out)) if len(out) > 0 else 1.0
        if mx > 1e-5:
            out = out / mx
        return np.clip(out.astype(np.float32), 0.0, 1.0)

    @staticmethod
    def _estimate_bpm_and_offset(onset_100hz: np.ndarray) -> Tuple[float, float]:
        """Estimates song BPM (75..175) and aligned first-beat phase offset using 100 Hz onset autocorrelation."""
        n = len(onset_100hz)
        if n < 300:
            return 120.0, 0.0

        # Use up to middle 90 seconds if very long for crisp & ultra-fast autocorrelation
        if n > 9000:
            mid = n // 2
            sig = onset_100hz[mid - 4500 : mid + 4500]
        else:
            sig = onset_100hz
        sig = sig - float(np.mean(sig))
        if float(np.max(np.abs(sig))) < 1e-4:
            return 120.0, 0.0

        # FFT-based autocorrelation in O(N log N) (< 5ms)
        fft_len = 1 << int(np.ceil(np.log2(len(sig) * 2)))
        f = np.fft.rfft(sig, n=fft_len)
        acf = np.fft.irfft(f * np.conj(f), n=fft_len)[:len(sig)]

        best_bpm = 120.0
        best_score = -1e9
        # Check integer + half BPMs in musical dance range 78..168 BPM
        for bpm_x2 in range(156, 337):
            bpm = bpm_x2 * 0.5
            period_bins = (60.0 / bpm) * 100.0
            score = 0.0
            for mult, w in ((1, 1.0), (2, 0.65), (4, 0.45)):
                lag = int(round(period_bins * mult))
                if 20 <= lag < len(acf):
                    score += w * float(acf[lag])
            # Mild prior toward 115-135 BPM dance music when harmonic scores tie
            octave_bias = 1.0 + 0.08 * np.exp(-((bpm - 125.0) / 28.0) ** 2)
            score *= octave_bias
            if score > best_score:
                best_score = score
                best_bpm = bpm

        # Phase alignment: find first_beat_offset in [0, beat_sec) maximizing onset sum
        beat_sec = 60.0 / best_bpm
        beat_bins = beat_sec * 100.0
        n_steps = max(10, int(round(beat_bins)))
        best_phase = 0.0
        best_phase_score = -1.0
        total_beats = int(n / beat_bins)
        if total_beats >= 2:
            k_arr = np.arange(total_beats, dtype=np.float64)
            for p_step in range(n_steps):
                phase_bins = p_step * (beat_bins / n_steps)
                idxs = np.clip(np.round(phase_bins + k_arr * beat_bins).astype(np.int32), 0, n - 1)
                # Small +/-10ms tolerance around each beat
                idxs_m = np.clip(idxs - 1, 0, n - 1)
                idxs_p = np.clip(idxs + 1, 0, n - 1)
                val = float(np.sum(np.maximum(onset_100hz[idxs], np.maximum(onset_100hz[idxs_m], onset_100hz[idxs_p]))))
                if val > best_phase_score:
                    best_phase_score = val
                    best_phase = phase_bins / 100.0

        return float(best_bpm), float(best_phase)

    def _compute_multiband_features(self, samples: np.ndarray, sample_rate: int, num_peaks: int = 3000):
        """Computes full, low-bass (<160Hz), sharp-transient (>1.5kHz), novelty onset & BPM."""
        n = len(samples)
        if n == 0:
            self.waveform_peaks = np.zeros(num_peaks, dtype=np.float32)
            self.bass_peaks = np.zeros(num_peaks, dtype=np.float32)
            self.transient_peaks = np.zeros(num_peaks, dtype=np.float32)
            self.onset_peaks = np.zeros(num_peaks, dtype=np.float32)
            self._onset_100hz = np.zeros(0, dtype=np.float32)
            return

        abs_samples = np.abs(samples).astype(np.float32)
        self.waveform_peaks = self._bin_max(abs_samples, num_peaks)

        # Low-pass moving average (< ~160 Hz) for Kick & Bass Drops
        win_low = max(4, int(sample_rate / 160))
        if n > win_low * 4:
            cs = np.cumsum(samples.astype(np.float64), dtype=np.float64)
            low_sig = np.empty(n, dtype=np.float32)
            low_sig[:win_low] = np.abs(samples[:win_low]) * 0.2
            low_sig[win_low:] = np.abs((cs[win_low:] - cs[:-win_low]) / float(win_low))
            self.bass_peaks = self._bin_max(low_sig, num_peaks)
        else:
            self.bass_peaks = self.waveform_peaks.copy()

        # High-frequency derivative (> ~1.5 kHz) for Snare / Clap / Hi-hat Transients
        high_sig = np.abs(np.diff(samples, prepend=samples[0])).astype(np.float32)
        self.transient_peaks = self._bin_max(high_sig, num_peaks)

        # Positive spectral/amplitude onset novelty envelope
        d_full = np.maximum(0.0, np.diff(self.waveform_peaks, prepend=self.waveform_peaks[0]))
        d_bass = np.maximum(0.0, np.diff(self.bass_peaks, prepend=self.bass_peaks[0]))
        d_trans = np.maximum(0.0, np.diff(self.transient_peaks, prepend=self.transient_peaks[0]))
        onset = (0.45 * d_full + 0.35 * d_bass + 0.20 * d_trans).astype(np.float32)
        omx = float(np.max(onset)) if len(onset) > 0 else 1.0
        if omx > 1e-5:
            onset /= omx
        self.onset_peaks = np.clip(onset, 0.0, 1.0)

        # Fixed 100 Hz onset envelope for tempo/phase grid precision
        dur = self.duration_sec if self.duration_sec > 0 else (n / float(max(1, sample_rate)))
        n_100 = max(50, int(round(dur * 100.0)))
        env_100 = self._bin_max(abs_samples, n_100)
        bass_100 = self._bin_max(low_sig if n > win_low * 4 else abs_samples, n_100)
        on100 = np.maximum(0.0, np.diff(env_100, prepend=env_100[0])) * 0.55 + np.maximum(0.0, np.diff(bass_100, prepend=bass_100[0])) * 0.45
        m100 = float(np.max(on100)) if len(on100) > 0 else 1.0
        if m100 > 1e-5:
            on100 = on100 / m100
        self._onset_100hz = np.ascontiguousarray(on100, dtype=np.float32)
        self.estimated_bpm, self.first_beat_offset = self._estimate_bpm_and_offset(self._onset_100hz)

    def get_reactive_envelope(self) -> np.ndarray:
        """
        Builds a full-dynamic-range (0.0 .. 1.0) audio reactive envelope responding to
        BOTH deep bass (<160 Hz) AND crisp high notes / snare / vocal transients (>1.5 kHz).
        """
        bass = self.bass_peaks
        high = self.transient_peaks
        wave = self.waveform_peaks
        if bass is None or len(bass) == 0:
            return wave if (wave is not None and len(wave) > 0) else np.zeros(0, dtype=np.float32)
        n = len(bass)
        if high is not None and len(high) == n:
            # Normalize bass & high independently so both kick drops and high notes trigger full punch
            b_p98 = float(np.percentile(bass, 98)) or 1.0
            h_p98 = float(np.percentile(high, 98)) or 1.0
            b_norm = np.clip(bass / max(1e-5, b_p98), 0.0, 1.0)
            h_norm = np.clip(high / max(1e-5, h_p98), 0.0, 1.0)
            comb = np.maximum(b_norm, h_norm * 0.92).astype(np.float32)
        else:
            b_p98 = float(np.percentile(bass, 98)) or 1.0
            comb = np.clip(bass / max(1e-5, b_p98), 0.0, 1.0).astype(np.float32)
        return comb

    def _extract_waveform(self, file_path: str, num_peaks: int = 3000):
        """
        Extracts high-resolution waveform & multi-band beat features from WAV, MP3, M4A, or FLAC.
        """
        try:
            samples, sr, dur = self.decode_pcm_file(file_path, timeout_ms=8000)
            if samples is not None and len(samples) > 0:
                if dur > 0:
                    self.duration_sec = dur
                self._compute_multiband_features(samples, sr, num_peaks=num_peaks)
            else:
                self.waveform_peaks = np.zeros(num_peaks, dtype=np.float32)
                self.bass_peaks = np.zeros(num_peaks, dtype=np.float32)
                self.transient_peaks = np.zeros(num_peaks, dtype=np.float32)
                self.onset_peaks = np.zeros(num_peaks, dtype=np.float32)
                self._onset_100hz = np.zeros(0, dtype=np.float32)
                if self.duration_sec <= 0:
                    self.duration_sec = 60.0
        except Exception as e:
            print("Waveform extract error:", e)
            self.waveform_peaks = np.zeros(num_peaks, dtype=np.float32)
            if self.duration_sec <= 0:
                self.duration_sec = 60.0

        self.waveform_updated.emit()

    @staticmethod
    def _pick_adaptive_peaks(
        env: np.ndarray,
        duration_sec: float,
        sensitivity: float,
        min_interval: float,
        global_floor: float = 0.12,
    ) -> List[float]:
        """
        Strongest-first non-maximum suppressed adaptive peak picker.
        Adapts threshold locally (~1.5s window) so both quiet intros and loud choruses detect clean hits.
        """
        n = len(env)
        if n < 5 or duration_sec <= 0:
            return []

        pts_per_sec = n / float(duration_sec)
        min_dist = max(2, int(round(pts_per_sec * max(0.08, min_interval))))

        # Local baseline mean over ~1.4s sliding window
        win = max(5, int(round(pts_per_sec * 1.4))) | 1
        kernel = np.ones(win, dtype=np.float32) / float(win)
        local_mean = np.convolve(env, kernel, mode="same")

        # sensitivity 0.1..0.95 -> lower multiplier gives more peaks
        sens_clamped = max(0.05, min(0.98, float(sensitivity)))
        boost = (1.0 - sens_clamped) * 0.45 + 0.04
        adaptive_thresh = np.maximum(global_floor * (1.2 - sens_clamped * 0.7), local_mean + boost)

        is_peak = (env[1:-1] >= adaptive_thresh[1:-1]) & (env[1:-1] >= env[:-2]) & (env[1:-1] > env[2:])
        cand_indices = np.where(is_peak)[0] + 1
        if len(cand_indices) == 0:
            return []

        # Sort strongest-first for accurate NMS without pre-transient bias
        strengths = env[cand_indices]
        order = np.argsort(-strengths)
        occupied = np.zeros(n, dtype=bool)
        selected: List[int] = []
        for pos in order:
            idx = int(cand_indices[pos])
            lo = max(0, idx - min_dist)
            hi = min(n, idx + min_dist + 1)
            if not np.any(occupied[lo:hi]):
                occupied[idx] = True
                selected.append(idx)

        selected.sort()
        return [round(float(idx) / pts_per_sec, 3) for idx in selected]

    def generate_beat_candidates(
        self,
        sensitivity: float = 0.55,
        min_interval: float = 0.25,
        fallback_peaks: Optional[np.ndarray] = None,
        fallback_duration: float = 0.0,
    ) -> Dict[str, Dict[str, Any]]:
        """
        Generates 6 distinct musical beat marker candidates so the user can inspect
        counts, positions, and pick which rhythm style fits their show choreography best.
        Works with loaded audio OR fallback video soundtrack peaks.
        """
        peaks = self.waveform_peaks
        bass = self.bass_peaks
        trans = self.transient_peaks
        onset = self.onset_peaks
        dur = self.duration_sec
        bpm = self.estimated_bpm if self.estimated_bpm > 0 else 120.0
        phase = self.first_beat_offset

        if (peaks is None or len(peaks) < 10 or dur <= 0) and fallback_peaks is not None and len(fallback_peaks) >= 10 and fallback_duration > 0:
            peaks = np.asarray(fallback_peaks, dtype=np.float32)
            dur = float(fallback_duration)
            # Derive synthetic bass/transient approximations from fallback video envelope
            bass = np.convolve(peaks, np.ones(5, dtype=np.float32) / 5.0, mode="same")
            onset = np.maximum(0.0, np.diff(peaks, prepend=peaks[0])).astype(np.float32)
            om = float(np.max(onset)) if len(onset) > 0 else 1.0
            if om > 1e-5:
                onset /= om
            trans = onset
            bpm, phase = 120.0, 0.0

        if peaks is None or len(peaks) < 10 or dur <= 0:
            return {}

        # Adjust global sensitivity smoothly
        sens = max(0.05, min(0.98, float(sensitivity)))
        min_iv = max(0.10, float(min_interval))

        # 1. Bass & Kick Drum (Low-end punch)
        bass_src = bass if len(bass) == len(peaks) else peaks
        bass_comb = np.clip(0.65 * bass_src + 0.35 * onset, 0.0, 1.0)
        bass_markers = self._pick_adaptive_peaks(bass_comb, dur, sens, max(0.18, min_iv), global_floor=0.20)

        # 2. Snare, Clap & Sharp Transients
        trans_src = trans if len(trans) == len(peaks) else onset
        trans_comb = np.clip(0.55 * trans_src + 0.45 * onset, 0.0, 1.0)
        trans_markers = self._pick_adaptive_peaks(trans_comb, dur, sens, max(0.15, min_iv), global_floor=0.18)

        # 3. Tempo-locked Beat Grid Helper (1/1, 1/2, 1/4 Bar) snapped to real audio attacks
        beat_period = 60.0 / max(60.0, min(200.0, bpm))
        pts_per_sec = len(onset) / dur
        snap_win = min(0.09, beat_period * 0.22)

        def build_grid(mult: int, min_gap: float) -> List[float]:
            step_sec = beat_period * mult
            res: List[float] = []
            t = phase
            last_t = -999.0
            while t < dur - 0.05:
                # Snap slightly to local strongest onset around expected beat grid
                lo_idx = max(0, int((t - snap_win) * pts_per_sec))
                hi_idx = min(len(onset) - 1, int((t + snap_win) * pts_per_sec))
                if hi_idx > lo_idx:
                    sub = onset[lo_idx : hi_idx + 1] + 0.4 * bass_src[lo_idx : hi_idx + 1]
                    best_rel = int(np.argmax(sub))
                    snapped_t = (lo_idx + best_rel) / pts_per_sec
                    # Only include beat if section isn't complete silence (< 0.03 energy)
                    env_val = float(np.max(peaks[lo_idx : hi_idx + 1]))
                else:
                    snapped_t = t
                    env_val = 1.0
                if env_val > (0.04 if sens >= 0.45 else 0.12) and (snapped_t - last_t) >= max(min_gap, step_sec * 0.65):
                    res.append(round(float(snapped_t), 3))
                    last_t = snapped_t
                t += step_sec
            return res

        beat_1_1 = build_grid(1, min_iv)
        beat_1_2 = build_grid(2, max(min_iv, 0.45))
        beat_1_4 = build_grid(4, max(min_iv, 0.90))

        # 4. Macro Drops & Climax Transitions (Slow moving contrast jumps)
        win_slow = max(15, int(pts_per_sec * 3.0)) | 1
        win_fast = max(5, int(pts_per_sec * 0.45)) | 1
        avg_slow = np.convolve(peaks, np.ones(win_slow, dtype=np.float32) / win_slow, mode="same")
        avg_fast = np.convolve(peaks, np.ones(win_fast, dtype=np.float32) / win_fast, mode="same")
        drop_novelty = np.clip((avg_fast - avg_slow) * 2.2 + 0.35 * peaks, 0.0, 1.0)
        drops_markers = self._pick_adaptive_peaks(
            drop_novelty, dur, max(0.25, sens * 0.9), max(1.6, min_iv * 2.0), global_floor=0.28
        )

        def avg_iv_of(lst: List[float]) -> float:
            if len(lst) < 2:
                return 0.0
            return round((lst[-1] - lst[0]) / (len(lst) - 1), 2)

        return {
            "bass_kick": {
                "id": "bass_kick",
                "title": "🥁 Ketukan Bass & Kick (Low-End Punch)",
                "desc": "Mengikuti hentakan bass & kick drum utama lagu (paling kuat untuk efek ganti warna/pola).",
                "markers": bass_markers,
                "bpm": round(bpm, 1),
                "avg_interval": avg_iv_of(bass_markers),
            },
            "transients": {
                "id": "transients",
                "title": "⚡ Aksen Snare, Clap & Ritme Tajam",
                "desc": "Mendeteksi aksen perkusi frekuensi tinggi (snare, clap, ketukan ritmis tajam).",
                "markers": trans_markers,
                "bpm": round(bpm, 1),
                "avg_interval": avg_iv_of(trans_markers),
            },
            "beat_1_1": {
                "id": "beat_1_1",
                "title": f"🎵 Ketukan Penuh 1/1 Beat (~{bpm:.0f} BPM)",
                "desc": "Grid ketukan tempo penuh yang terkunci presisi pada setiap beat musik.",
                "markers": beat_1_1,
                "bpm": round(bpm, 1),
                "avg_interval": avg_iv_of(beat_1_1),
            },
            "beat_1_2": {
                "id": "beat_1_2",
                "title": f"🎶 Ketukan Sedang 1/2 Beat (~{bpm/2:.0f} BPM)",
                "desc": "Setiap 2 ketukan — ideal untuk perpindahan klip/animasi agar tidak terlalu cepat.",
                "markers": beat_1_2,
                "bpm": round(bpm, 1),
                "avg_interval": avg_iv_of(beat_1_2),
            },
            "beat_1_4": {
                "id": "beat_1_4",
                "title": "🏛️ Awal Bar Utama 1/4 Bar (Downbeat)",
                "desc": "Setiap 4 ketukan (1 bar musik) — cocok untuk perpindahan adegan atau segmen koreografi.",
                "markers": beat_1_4,
                "bpm": round(bpm, 1),
                "avg_interval": avg_iv_of(beat_1_4),
            },
            "drops_climax": {
                "id": "drops_climax",
                "title": "🔥 Drop Energi & Puncak Klimaks",
                "desc": "Hanya menandai lonjakan energi besar, drop reff, dan klimaks musik.",
                "markers": drops_markers,
                "bpm": round(bpm, 1),
                "avg_interval": avg_iv_of(drops_markers),
            },
        }

    def detect_beat_drops(self, threshold: float = 0.45, min_gap_sec: float = 0.20) -> List[float]:
        """
        Detects musical transients, kick-drum beats, and drops.
        Returns a list of timestamps in seconds.
        """
        if len(self.waveform_peaks) < 10 or self.duration_sec <= 0:
            return []
        try:
            pts_per_sec = len(self.waveform_peaks) / self.duration_sec
            min_dist = max(2, int(pts_per_sec * max(0.08, float(min_gap_sec))))
            try:
                from scipy.signal import find_peaks
                peaks, _ = find_peaks(self.waveform_peaks, height=threshold, distance=min_dist, prominence=0.12)
                timestamps = [round(float(p) / pts_per_sec, 3) for p in peaks]
                return timestamps
            except (ImportError, Exception):
                data = self.waveform_peaks
                n = len(data)
                if n < 3:
                    return []
                is_peak = (data[1:-1] > threshold) & (data[1:-1] > data[:-2]) & (data[1:-1] >= data[2:])
                peak_indices = np.where(is_peak)[0] + 1
                filtered_peaks = []
                last_idx = -min_dist
                for idx in peak_indices:
                    if idx - last_idx >= min_dist:
                        filtered_peaks.append(idx)
                        last_idx = idx
                return [round(float(p) / pts_per_sec, 3) for p in filtered_peaks]
        except Exception as e:
            print("Beat detection error:", e)
            return []

    def play(self, start_pos_sec: float = 0.0, audio_start_sec: float = 0.0):
        self._sync_default_audio_device(force=False)
        if self.current_file:
            rel_time = start_pos_sec - audio_start_sec
            eff_dur = self.duration_sec if self.duration_sec > 0.1 else (
                self.player.duration() / 1000.0 if self.player.duration() > 0 else 3600.0
            )
            if 0.0 <= rel_time < eff_dur:
                target_ms = max(0, int(rel_time * 1000))
                self._want_playing = True
                if self.player.mediaStatus() == QMediaPlayer.MediaStatus.LoadingMedia:
                    self._pending_seek_ms = target_ms
                elif abs(self.player.position() - target_ms) > 40:
                    self.player.setPosition(target_ms)
                self.player.play()
            else:
                self._want_playing = False
                self.player.pause()

    def pause(self):
        self._want_playing = False
        self.player.pause()

    def stop(self):
        self._want_playing = False
        self._pending_seek_ms = None
        self.player.stop()

    def seek(self, pos_sec: float, audio_start_sec: float = 0.0):
        if self.current_file:
            rel_time = pos_sec - audio_start_sec
            eff_dur = self.duration_sec if self.duration_sec > 0.1 else (
                self.player.duration() / 1000.0 if self.player.duration() > 0 else 3600.0
            )
            if 0.0 <= rel_time < eff_dur:
                target_ms = max(0, int(rel_time * 1000))
                if self.player.mediaStatus() == QMediaPlayer.MediaStatus.LoadingMedia:
                    self._pending_seek_ms = target_ms
                else:
                    self.player.setPosition(target_ms)
            else:
                self._want_playing = False
                self.player.pause()

    def unload_audio(self):
        self._want_playing = False
        self._pending_seek_ms = None
        self.player.stop()
        self.player.setSource(QUrl())
        self.current_file = None
        self.duration_sec = 0.0
        self.waveform_peaks = np.zeros(0, dtype=np.float32)
        self.bass_peaks = np.zeros(0, dtype=np.float32)
        self.transient_peaks = np.zeros(0, dtype=np.float32)
        self.onset_peaks = np.zeros(0, dtype=np.float32)
        self._onset_100hz = np.zeros(0, dtype=np.float32)
        self.estimated_bpm = 120.0
        self.first_beat_offset = 0.0

    def _on_player_position_changed(self, pos_ms: int):
        self.position_changed.emit(pos_ms / 1000.0)

    def _on_player_state_changed(self, state):
        if state == QMediaPlayer.PlaybackState.StoppedState:
            self.playback_ended.emit()
