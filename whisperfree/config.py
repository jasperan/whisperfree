"""Configuration: dataclass, JSON persistence under ~/.whisperfree/config.json."""

from __future__ import annotations

import json
import os
from dataclasses import asdict, dataclass, fields
from pathlib import Path

CONFIG_DIR_ENV = "WHISPERFREE_CONFIG_DIR"

MODEL_SIZES = ["tiny", "base", "small", "medium", "large-v3"]
LANGUAGES = [
    ("auto", "Auto-detect"),
    ("en", "English"),
    ("es", "Spanish"),
    ("fr", "French"),
    ("de", "German"),
    ("it", "Italian"),
    ("pt", "Portuguese"),
    ("nl", "Dutch"),
    ("ru", "Russian"),
    ("ja", "Japanese"),
    ("ko", "Korean"),
    ("zh", "Chinese"),
    ("hi", "Hindi"),
]


@dataclass
class Config:
    # Transcription
    model_size: str = "small"
    language: str = "auto"            # "auto" or a Whisper language code
    device: str = "auto"              # auto | cpu | cuda
    compute_type: str = "int8"        # int8 (cpu) | float16 (cuda)
    cpu_threads: int = 0              # 0 = let faster-whisper decide
    vad_threshold: float = 0.5        # Silero VAD sensitivity (0..1)
    min_speech_ms: int = 250          # min speech before an utterance counts
    silence_after_ms: int = 800       # pause that ends toggle-mode dictation

    # Behaviour
    auto_paste: bool = True           # paste into the focused window
    copy_only: bool = False           # copy to clipboard, do not paste
    smart_punctuation: bool = True    # sentence capitalization + punctuation words
    auto_period: bool = True          # append "." at end of dictation if missing
    history_size: int = 50

    # Hotkeys (pynput key names / "+"-joined combos)
    ptt_key: str = "ctrl_r"           # hold to dictate
    toggle_key: str = "ctrl+shift+space"   # tap to start/stop (VAD auto-stop)
    command_key: str = "ctrl+alt+space"    # hold, speak a command, release

    # Audio
    audio_device: int | None = None   # None = system default input
    sample_rate: int = 16000

    # UI
    show_ui: bool = True

    # ------------------------------------------------------------------ #

    @classmethod
    def config_dir(cls) -> Path:
        env = os.environ.get(CONFIG_DIR_ENV)
        base = Path(env) if env else Path.home() / ".whisperfree"
        base.mkdir(parents=True, exist_ok=True)
        return base

    @classmethod
    def config_path(cls) -> Path:
        return cls.config_dir() / "config.json"

    @classmethod
    def load(cls) -> "Config":
        cfg = cls()
        path = cls.config_path()
        if path.exists():
            try:
                data = json.loads(path.read_text(encoding="utf-8"))
                valid = {f.name for f in fields(cls)}
                for key, value in data.items():
                    if key in valid:
                        setattr(cfg, key, value)
            except (json.JSONDecodeError, OSError):
                pass  # corrupt config -> defaults
        cfg.sanitize()
        return cfg

    def save(self) -> None:
        self.sanitize()
        try:
            self.config_path().write_text(
                json.dumps(asdict(self), indent=2), encoding="utf-8"
            )
        except OSError:
            pass

    def sanitize(self) -> None:
        if self.model_size not in MODEL_SIZES:
            self.model_size = "small"
        if self.device not in ("auto", "cpu", "cuda"):
            self.device = "auto"
        if self.compute_type not in ("int8", "float16"):
            self.compute_type = "int8"
        self.silence_after_ms = max(200, int(self.silence_after_ms))
        self.min_speech_ms = max(100, int(self.min_speech_ms))
        self.history_size = max(5, min(500, int(self.history_size)))
        self.vad_threshold = max(0.1, min(0.9, float(self.vad_threshold)))
