"""UI-related unit tests (no display / no hardware needed)."""

import numpy as np
import pytest

from whisperfree.ui import scale_level


def test_scale_level_zero():
    assert scale_level(0.0) == 0.0


def test_scale_level_speech_range():
    # typical speech RMS 0.01-0.2 maps to a visible middle-of-meter fill
    assert 0.0 < scale_level(0.01) < 1.0
    assert scale_level(0.1) == pytest.approx(0.5)
    assert scale_level(0.2) == pytest.approx(1.0)


def test_scale_level_clamps():
    assert scale_level(-1.0) == 0.0
    assert scale_level(5.0) == 1.0
    assert scale_level(0.5) == 1.0


def test_recorder_level_from_chunk():
    """The audio callback path that feeds the meter (pure computation)."""
    from whisperfree.audio import AudioRecorder
    from whisperfree.config import Config

    rec = AudioRecorder(Config())
    chunk = np.zeros(1600, dtype=np.float32)
    rec._callback(chunk, 0, None, None)  # not recording -> no level
    assert rec.last_level == 0.0

    rec._recording = True
    tone = (0.2 * np.sin(np.linspace(0, 40, 1600))).astype(np.float32)
    rec._callback(tone, 0, None, None)
    assert rec.last_level > 0.01
    assert scale_level(rec.last_level) > 0.0
