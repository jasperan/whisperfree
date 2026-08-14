"""Audio capture: push-to-talk recording and VAD-driven toggle dictation.

Uses sounddevice (PortAudio). Endpoint detection in toggle mode uses the
Silero VAD shipped inside faster-whisper, with an energy fallback.
"""

from __future__ import annotations

import logging
import threading
import time
from typing import Callable, Optional

import numpy as np

from .config import Config

log = logging.getLogger(__name__)

try:
    import sounddevice as sd
except Exception as exc:  # pragma: no cover - import guard
    sd = None
    log.warning("sounddevice unavailable: %s", exc)


def _silero_vad():
    """Lazily import faster-whisper's bundled Silero VAD helpers."""
    from faster_whisper.vad import get_speech_timestamps, get_vad_model, VadOptions

    return get_speech_timestamps, get_vad_model, VadOptions


class SpeechDetector:
    """Detects whether speech is present in a mono float32 buffer."""

    def __init__(self, cfg: Config, backend: str = "silero"):
        self.cfg = cfg
        self.backend = backend
        self._silero_model = None
        self._lock = threading.Lock()

    def _ensure_silero(self):
        if self._silero_model is None:
            _, get_vad_model, _ = _silero_vad()
            self._silero_model = get_vad_model()

    def last_speech_end_sample(self, audio: np.ndarray) -> int:
        """Return the sample index where speech was last detected (0 = none)."""
        if audio is None or len(audio) < 160:  # < 10 ms: not enough data
            return 0
        if self.backend == "silero":
            try:
                with self._lock:
                    self._ensure_silero()
                    _, _, VadOptions = _silero_vad()
                    opts = VadOptions(
                        threshold=self.cfg.vad_threshold,
                        min_speech_duration_ms=50,
                        min_silence_duration_ms=200,
                        speech_pad_ms=30,
                    )
                    stamps = get_speech_timestamps(audio, opts, 16000)
                if stamps:
                    return int(stamps[-1]["end"])
                return 0
            except Exception:
                pass  # fall through to energy backend
        return self._energy_last_speech(audio)

    @staticmethod
    def _energy_last_speech(audio: np.ndarray) -> int:
        """Adaptive energy VAD: RMS over 30 ms frames vs noise floor."""
        frame = 480  # 30 ms @ 16 kHz
        if len(audio) < frame:
            return 0
        n = len(audio) // frame
        frames = audio[: n * frame].reshape(n, frame)
        rms = np.sqrt(np.mean(frames**2, axis=1) + 1e-12)
        # Noise floor = 20th percentile; speech threshold above it
        floor = np.percentile(rms, 20)
        threshold = max(floor * 3.0, 0.004)
        speech = np.where(rms > threshold)[0]
        if len(speech) == 0:
            return 0
        return int((speech[-1] + 1) * frame)


class AudioRecorder:
    """Records mono float32 @ 16 kHz. Supports PTT and VAD toggle modes."""

    def __init__(self, cfg: Config):
        self.cfg = cfg
        self._stream: Optional["sd.InputStream"] = None
        self._chunks: list[np.ndarray] = []
        self._chunk_lock = threading.Lock()
        self._recording = False
        self._toggle_stop = threading.Event()
        self.last_level: float = 0.0  # RMS of the most recent audio chunk (UI meter)

    # ------------------------------------------------------------------ #

    def _open_stream(self) -> None:
        if sd is None:
            raise RuntimeError(
                "sounddevice/PortAudio not available. "
                "On Linux: sudo apt install libportaudio2 ; pip install sounddevice"
            )
        if self._stream is None:
            self._stream = sd.InputStream(
                samplerate=self.cfg.sample_rate,
                channels=1,
                dtype="float32",
                device=self.cfg.audio_device,
                blocksize=1600,  # 100 ms
                callback=self._callback,
            )
            self._stream.start()

    def _callback(self, indata, _frames, _time_info, _status) -> None:
        if not self._recording:
            return
        chunk = np.asarray(indata, dtype=np.float32).reshape(-1)
        chunk = np.nan_to_num(chunk, copy=False)
        chunk = np.clip(chunk, -1.0, 1.0)
        self.last_level = float(np.sqrt(np.mean(chunk**2) + 1e-12))
        with self._chunk_lock:
            self._chunks.append(chunk)

    def _take_audio(self) -> np.ndarray:
        with self._chunk_lock:
            chunks, self._chunks = self._chunks, []
        if not chunks:
            return np.zeros(0, dtype=np.float32)
        return np.concatenate(chunks) if len(chunks) > 1 else chunks[0]

    # ------------------------------------------------------------------ #
    # Push-to-talk
    # ------------------------------------------------------------------ #

    def start_ptt(self) -> None:
        self._open_stream()
        self._recording = True
        with self._chunk_lock:
            self._chunks.clear()

    def stop_ptt(self) -> np.ndarray:
        self._recording = False
        self.last_level = 0.0
        return self._take_audio()

    # ------------------------------------------------------------------ #
    # Toggle mode with VAD auto-stop
    # ------------------------------------------------------------------ #

    def start_toggle(self, on_utterance: Callable[[np.ndarray], None]) -> threading.Thread:
        """Begin toggle dictation in a worker thread.

        The thread records until speech has been absent for
        `cfg.silence_after_ms`, then delivers the utterance via callback
        and keeps listening (continuous dictation). Stop with stop_toggle().
        """
        self._toggle_stop.clear()
        self._open_stream()
        self._recording = True
        thread = threading.Thread(
            target=self._toggle_loop, args=(on_utterance,), daemon=True, name="toggle-vad"
        )
        thread.start()
        return thread

    def _toggle_loop(self, on_utterance: Callable[[np.ndarray], None]) -> None:
        detector = SpeechDetector(self.cfg)
        while not self._toggle_stop.is_set():
            time.sleep(0.15)
            audio = self._take_audio()
            if len(audio) == 0:
                continue
            end = detector.last_speech_end_sample(audio)
            min_samples = int(self.cfg.min_speech_ms / 1000 * self.cfg.sample_rate)
            if len(audio) < min_samples:
                continue
            silence = (len(audio) - end) / self.cfg.sample_rate
            if silence >= self.cfg.silence_after_ms / 1000:
                # Trim to last speech end (+ small pad) and emit
                pad = int(0.3 * self.cfg.sample_rate)
                cut = min(len(audio), max(int(end) + pad, min_samples))
                utterance = audio[:cut]
                self._recording = False
                try:
                    on_utterance(utterance)
                finally:
                    self._recording = True

    def stop_toggle(self) -> np.ndarray:
        """Stop toggle dictation, returning any pending audio."""
        self._toggle_stop.set()
        self._recording = False
        self.last_level = 0.0
        return self._take_audio()

    def cancel(self) -> None:
        """Drop any in-progress recording without delivering it."""
        self._recording = False
        self.last_level = 0.0
        with self._chunk_lock:
            self._chunks.clear()

    def close(self) -> None:
        self.cancel()
        if self._stream is not None:
            try:
                self._stream.stop()
                self._stream.close()
            except Exception:
                pass
            self._stream = None


def list_devices() -> list[str]:
    """Human-readable input devices, for --list-devices."""
    if sd is None:
        return ["PortAudio not available"]
    try:
        out = []
        for i, d in enumerate(sd.query_devices()):
            if d.get("max_input_channels", 0) > 0:
                out.append(f"{i}: {d['name']}")
        return out
    except Exception as exc:
        return [f"error: {exc}"]
