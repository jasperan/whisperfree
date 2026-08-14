"""VAD and audio logic tests (synthetic audio, no hardware needed)."""

import numpy as np
import pytest

from whisperfree.audio import SpeechDetector
from whisperfree.config import Config


def _make_audio(speech_ms=1500, silence_ms=500, sr=16000):
    """Synthetic audio: quiet noise, then a loud tone, then silence."""
    noise = np.random.default_rng(0).normal(0, 0.001, int(sr * 0.2))
    tone = 0.3 * np.sin(2 * np.pi * 440 * np.arange(int(sr * speech_ms / 1000)) / sr)
    silence = np.zeros(int(sr * silence_ms / 1000))
    return np.concatenate([noise, tone, silence]).astype(np.float32)


def test_energy_vad_detects_tone():
    cfg = Config()
    det = SpeechDetector(cfg, backend="energy")
    audio = _make_audio()
    end = det.last_speech_end_sample(audio)
    # Speech ends around start_of_tone + tone_length
    expected = int(0.2 * 16000) + int(1.5 * 16000)
    assert abs(end - expected) < 0.05 * 16000
    assert end > 0


def test_energy_vad_pure_silence():
    cfg = Config()
    det = SpeechDetector(cfg, backend="energy")
    audio = np.zeros(16000, dtype=np.float32)
    assert det.last_speech_end_sample(audio) == 0


def test_silero_vad_detects_speech():
    cfg = Config()
    det = SpeechDetector(cfg, backend="silero")
    audio = _make_audio(speech_ms=1500, silence_ms=300)
    end = det.last_speech_end_sample(audio)
    assert end > 0
    assert end <= len(audio)


def test_silero_vad_silence():
    cfg = Config()
    det = SpeechDetector(cfg, backend="silero")
    audio = 0.001 * np.random.default_rng(1).normal(size=16000).astype(np.float32)
    # Tiny noise should not register as speech (below VAD threshold)
    end = det.last_speech_end_sample(audio)
    assert end == 0 or end < 1000


def test_list_devices_returns_list():
    from whisperfree.audio import list_devices

    devs = list_devices()
    assert isinstance(devs, list)  # may be empty on headless machines
