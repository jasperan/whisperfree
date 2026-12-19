"""Transcriber language validation (no model is ever loaded)."""

import pytest

from whisperfree import transcriber as tr
from whisperfree.config import Config


def _tx(model, language, monkeypatch):
    def boom(*a, **k):
        raise AssertionError("model must not be loaded")

    monkeypatch.setattr(tr, "WhisperModel", boom)
    monkeypatch.setattr(tr, "onnx_asr", None)
    cfg = Config()
    cfg.model_size, cfg.language = model, language
    return tr.Transcriber(cfg)


@pytest.mark.parametrize("model", ["parakeet-tdt-0.6b-v3", "parakeet-tdt-0.6b-v2", "distil-large-v3.5"])
def test_unsupported_language_names_a_supporting_model(model, monkeypatch):
    t = _tx(model, "ja", monkeypatch)
    with pytest.raises(RuntimeError, match="large-v3-turbo"):
        t.transcribe(b"unused")
    assert not t.is_loaded


def test_v2_rejects_language_v3_supports(monkeypatch):
    with pytest.raises(RuntimeError, match="does not support"):
        _tx("parakeet-tdt-0.6b-v2", "de", monkeypatch).load()


def test_auto_language_passes_validation(monkeypatch):
    # Validation passes, so we reach the (stubbed-out) engine import guard.
    with pytest.raises(RuntimeError, match="onnx-asr is not installed"):
        _tx("parakeet-tdt-0.6b-v2", "auto", monkeypatch).load()


def test_model_size_snapshot_detects_ui_change(monkeypatch):
    t = _tx("small", "auto", monkeypatch)
    t._cfg.model_size = "tiny"
    assert t.model_size == "small"
