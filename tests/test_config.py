"""Config persistence tests."""

import json

import pytest

from whisperfree.config import DEFAULT_MODEL, Config


def test_defaults_sane():
    cfg = Config()
    assert cfg.model_size == DEFAULT_MODEL == "parakeet-tdt-0.6b-v3"
    assert cfg.silence_after_ms >= 200
    assert cfg.history_size >= 5


def test_roundtrip(tmp_path, monkeypatch):
    monkeypatch.setenv("WHISPERFREE_CONFIG_DIR", str(tmp_path))
    cfg = Config()
    cfg.model_size = "base"
    cfg.auto_paste = False
    cfg.ptt_key = "ctrl_l"
    cfg.save()

    loaded = Config.load()
    assert loaded.model_size == "base"
    assert loaded.auto_paste is False
    assert loaded.ptt_key == "ctrl_l"
    assert tmp_path.joinpath("config.json").exists()


def test_corrupt_config_falls_back_to_defaults(tmp_path, monkeypatch):
    monkeypatch.setenv("WHISPERFREE_CONFIG_DIR", str(tmp_path))
    tmp_path.joinpath("config.json").write_text("{not valid json!!")
    cfg = Config.load()
    assert cfg.model_size == DEFAULT_MODEL


def test_unknown_keys_ignored(tmp_path, monkeypatch):
    monkeypatch.setenv("WHISPERFREE_CONFIG_DIR", str(tmp_path))
    tmp_path.joinpath("config.json").write_text(
        json.dumps({"model_size": "medium", "bogus_key": 42})
    )
    cfg = Config.load()
    assert cfg.model_size == "medium"
    assert not hasattr(cfg, "bogus_key")


def test_sanitize_clamps_values():
    cfg = Config()
    cfg.silence_after_ms = 10
    cfg.history_size = 100000
    cfg.vad_threshold = 5.0
    cfg.sanitize()
    assert cfg.silence_after_ms == 200
    assert cfg.history_size == 500
    assert cfg.vad_threshold == 0.9


def test_unknown_saved_model_falls_back_but_legacy_id_survives(tmp_path, monkeypatch):
    monkeypatch.setenv("WHISPERFREE_CONFIG_DIR", str(tmp_path))
    path = tmp_path / "config.json"
    path.write_text(json.dumps({"model_size": "small"}))
    assert Config.load().model_size == "small"
    path.write_text(json.dumps({"model_size": "no-such-model"}))
    assert Config.load().model_size == DEFAULT_MODEL
