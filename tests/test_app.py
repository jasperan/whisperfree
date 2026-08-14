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
