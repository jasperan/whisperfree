"""App pipeline tests with mocked transcriber + runner (no audio, no network)."""

import numpy as np

from whisperfree.app import WhisperFreeApp
from whisperfree.config import Config
from whisperfree.postprocess import parse_command


class FakeTranscriber:
    def __init__(self, cfg):
        self.cfg = cfg
        self._loading = False
        self.text = "hello world period this is a test"

    @property
    def is_loaded(self):
        return True

    @property
    def model_size(self):
        return self.cfg.model_size

    def transcribe(self, audio, vad_filter=True):
        return self.text

    @staticmethod
    def load_audio(path):
        return np.zeros(16000, dtype=np.float32)


class FakeRunner:
    def __init__(self):
        self.copied = []
        self.pasted = 0
        self.commands = []
        self.keyboard_available = True

    def set_tk_root(self, root):
        pass

    def copy(self, text):
        self.copied.append(text)
        return True

    def paste(self):
        self.pasted += 1
        return True

    def execute_command(self, command):
        self.commands.append(command)
        return True


def _make_app(**cfg_kwargs):
    cfg = Config(**cfg_kwargs)
    runner = FakeRunner()
    app = WhisperFreeApp(cfg, runner=runner)
    app.transcriber = FakeTranscriber(cfg)
    app._running = True  # allow queue processing in tests without full start
    return app, runner


def test_dictation_pipeline_smart_formats_and_pastes():
    app, runner = _make_app()
    audio = np.ones(16000, dtype=np.float32) * 0.01
    statuses = []
    transcripts = []
    app.on_status = statuses.append
    app.on_transcript = transcripts.append

    app._submit_audio(audio, "dictation")
    app._transcribe_job(audio, "dictation")

    assert transcripts == ["Hello world. This is a test."]
    assert runner.copied == ["Hello world. This is a test."]
    assert runner.pasted == 1
    assert len(app.history) == 1
    assert app.history[0].kind == "dictation"


def test_copy_only_mode_no_paste():
    app, runner = _make_app(copy_only=True)
    audio = np.ones(16000, dtype=np.float32) * 0.01
    app._transcribe_job(audio, "dictation")
    assert runner.pasted == 0
    assert runner.copied == ["Hello world. This is a test."]


def test_command_dispatch():
    app, runner = _make_app()
    app.transcriber.text = "press enter"
    app._transcribe_job(np.ones(16000, dtype=np.float32), "command")
    assert runner.commands == ["enter"]


def test_unknown_command_does_not_execute():
    app, runner = _make_app()
    app.transcriber.text = "make me a sandwich"
    app._transcribe_job(np.ones(16000, dtype=np.float32), "command")
    assert runner.commands == []


def test_empty_audio_ignored():
    app, runner = _make_app()
    app._submit_audio(np.zeros(0, dtype=np.float32), "dictation")
    assert runner.copied == []
    assert runner.pasted == 0


def test_error_path_records_history():
    app, runner = _make_app()

    class Boom:
        @property
        def is_loaded(self):
            return True

        @property
        def model_size(self):
            return "small"

        @property
        def _loading(self):
            return False

        def transcribe(self, audio, vad_filter=True):
            raise RuntimeError("boom")

        @staticmethod
        def load_audio(path):
            return np.zeros(16000, dtype=np.float32)

    app.transcriber = Boom()
    app._transcribe_job(np.ones(16000, dtype=np.float32), "dictation")
    assert app.history[-1].kind == "error"


def test_parse_command_roundtrip_known():
    assert parse_command("delete that") == "delete_last"
    assert parse_command("select all") == "select_all"


# --------------------------------------------------------------------------- #
# Hotkey state machine (no hardware)
# --------------------------------------------------------------------------- #

class FakeKey:
    def __init__(self, name=None, char=None):
        if name is not None:
            self.name = name
        if char is not None:
            self.char = char


class FakeRecorder:
    def __init__(self):
        self.calls = []
        self.last_level = 0.0

    def start_ptt(self):
        self.calls.append("start_ptt")

    def stop_ptt(self):
        self.calls.append("stop_ptt")
        return np.zeros(1600, dtype=np.float32)

    def start_toggle(self, cb):
        self.calls.append("start_toggle")
        return None

    def stop_toggle(self):
        self.calls.append("stop_toggle")
        return np.zeros(1600, dtype=np.float32)

    def cancel(self):
        self.calls.append("cancel")

    def close(self):
        self.calls.append("close")


def test_hotkey_spec_matching():
    from whisperfree.app import HotkeySpec

    spec = HotkeySpec("ctrl+shift+space")
    assert spec.matches({"ctrl", "shift", "space"})
    assert not spec.matches({"ctrl", "space"})
    assert not spec.matches(set())
    assert HotkeySpec("ctrl_r").matches({"ctrl_r"})
    assert HotkeySpec("ctrl_r").matches({"ctrl_r", "shift"})  # superset ok


def test_key_normalization():
    from whisperfree.app import _normalize_key_name

    assert _normalize_key_name(FakeKey(name="ctrl_r")) == "ctrl_r"
    assert _normalize_key_name(FakeKey(char="a")) == "a"


def test_ptt_hold_flow():
    app, _runner = _make_app()
    rec = FakeRecorder()
    app.recorder = rec

    app._on_key_press(FakeKey(name="ctrl_r"))
    assert app.state == "recording_ptt"
    assert "start_ptt" in rec.calls

    app._on_key_release(FakeKey(name="ctrl_r"))
    assert "stop_ptt" in rec.calls
    assert app._work_queue.qsize() == 1  # audio submitted for transcription


def test_command_mode_flow():
    app, _runner = _make_app()
    rec = FakeRecorder()
    app.recorder = rec

    for key in ("ctrl", "alt", "space"):
        app._on_key_press(FakeKey(name=key))
    assert app.state == "command"
    assert "start_ptt" in rec.calls

    for key in ("space", "alt", "ctrl"):
        app._on_key_release(FakeKey(name=key))


def test_toggle_flow():
    app, _runner = _make_app()
    rec = FakeRecorder()
    app.recorder = rec

    for key in ("ctrl", "shift", "space"):
        app._on_key_press(FakeKey(name=key))
    assert app.state == "recording_toggle"
    assert "start_toggle" in rec.calls
    for key in ("space", "shift", "ctrl"):
        app._on_key_release(FakeKey(name=key))

    # tap again to stop
    for key in ("ctrl", "shift", "space"):
        app._on_key_press(FakeKey(name=key))
    assert "stop_toggle" in rec.calls
    for key in ("space", "shift", "ctrl"):
        app._on_key_release(FakeKey(name=key))


def test_cancel_recording():
    app, _runner = _make_app()
    rec = FakeRecorder()
    app.recorder = rec
    app._ptt_active = True
    app.set_state("recording_ptt")

    app.cancel_recording()
    assert "cancel" in rec.calls
    assert app.state == "idle"
    assert app._ptt_active is False


def test_ptt_keypress_ignored_while_recording():
    app, _runner = _make_app()
    rec = FakeRecorder()
    app.recorder = rec

    app._on_key_press(FakeKey(name="ctrl_r"))
    app._on_key_press(FakeKey(name="ctrl_r"))  # repeat press is ignored
    assert rec.calls.count("start_ptt") == 1


def test_dictation_that_sounds_like_a_command_is_pasted_not_executed():
    # Only command mode may reach keystroke simulation; spoken "press enter"
    # in dictation mode is text, whatever the transcriber heard.
    app, runner = _make_app()
    app.transcriber.text = "press enter"
    app._transcribe_job(np.ones(16000, dtype=np.float32), "dictation")
    assert runner.commands == []
    assert runner.copied == ["Press enter."]
    assert runner.pasted == 1
