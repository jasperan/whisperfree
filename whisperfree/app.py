"""Core application: hotkey-driven dictation state machine.

Threads:
  - pynput keyboard listener (hotkeys, PTT hold detection)
  - audio capture / VAD loop
  - transcription worker (faster-whisper, CPU-bound)
  - action worker (clipboard + paste)

The UI (tkinter) or CLI subscribes to events via callbacks.
"""

from __future__ import annotations

import logging
import queue
import threading
from dataclasses import dataclass, field
from typing import Callable, Optional

from .actions import ActionRunner
from .audio import AudioRecorder
from .config import Config
from .postprocess import parse_command, smart_format
from .transcriber import Transcriber

log = logging.getLogger(__name__)

# State machine states
IDLE = "idle"
RECORDING_PTT = "recording_ptt"
RECORDING_TOGGLE = "recording_toggle"
TRANSCRIBING = "transcribing"
RUNNING_COMMAND = "command"
LOADING_MODEL = "loading_model"
ERROR = "error"


@dataclass
class HistoryEntry:
    kind: str  # "dictation" | "command" | "error"
    text: str
    ts: float = field(default_factory=lambda: __import__("time").time())


class HotkeySpec:
    """Parse/validate "+"-joined hotkey strings like 'ctrl+shift+space'."""

    def __init__(self, spec: str):
        self.parts = [p.strip().lower() for p in spec.split("+") if p.strip()]

    def __str__(self) -> str:
        return "+".join(self.parts)

    def matches(self, pressed: set) -> bool:
        return set(self.parts) <= pressed


def _normalize_key_name(key) -> str:
    """pynput key -> stable lowercase name."""
    if hasattr(key, "name"):
        return key.name.lower()
    try:
        return key.char.lower()
    except Exception:
        return str(key).lower()


class WhisperFreeApp:
    """Owns everything; UI/CLI layer calls start()/stop() and listens."""

    def __init__(self, cfg: Config, runner: Optional[ActionRunner] = None):
        self.cfg = cfg
        self.runner = runner or ActionRunner()
        self.transcriber = Transcriber(cfg)
        self.recorder = AudioRecorder(cfg)
        self.history: list[HistoryEntry] = []

        self.state = IDLE
        self._state_lock = threading.Lock()
        self._state_cond = threading.Condition(self._state_lock)

        # Event callbacks
        self.on_status: Callable[[str], None] = lambda s: None
        self.on_state: Callable[[str], None] = lambda s: None
        self.on_transcript: Callable[[str], None] = lambda t: None
        self.on_history: Callable[[HistoryEntry], None] = lambda h: None
        self.on_error: Callable[[str], None] = lambda e: None

        # Hotkeys
        self._key_listener = None
        self._pressed: set = set()
        self._ptt_active = False
        self._command_active = False
        self._toggle_active = False

        # Workers
        self._work_queue: queue.Queue = queue.Queue()
        self._worker: Optional[threading.Thread] = None
        self._running = False

    # ------------------------------------------------------------------ #
    # State helpers
    # ------------------------------------------------------------------ #

    def set_state(self, state: str) -> None:
        with self._state_cond:
            self.state = state
            self._state_cond.notify_all()
        self.on_state(state)

    def _add_history(self, entry: HistoryEntry) -> None:
        self.history.append(entry)
        del self.history[:-self.cfg.history_size]
        self.on_history(entry)

    # ------------------------------------------------------------------ #
    # Lifecycle
    # ------------------------------------------------------------------ #

    def start(self) -> None:
        """Start hotkey listener and worker threads."""
        if self._running:
            return
        self._running = True
        self._worker = threading.Thread(
            target=self._work_loop, daemon=True, name="wf-worker"
        )
        self._worker.start()
        try:
            self._start_keyboard_listener()
        except Exception as exc:
            log.warning("Global hotkeys unavailable: %s", exc)
            self.on_error(f"Hotkeys unavailable: {exc}")
        self.set_state(IDLE)
        self.on_status("Ready. Hold Right-Ctrl and speak, or press Ctrl+Shift+Space.")

    def stop(self) -> None:
        self._running = False
        self._stop_keyboard_listener()
        self.recorder.close()
        if self._worker:
            self._worker.join(timeout=3)

    # ------------------------------------------------------------------ #
    # Keyboard listener
    # ------------------------------------------------------------------ #

    def _start_keyboard_listener(self) -> None:
        from pynput import keyboard

        self._key_listener = keyboard.Listener(
            on_press=self._on_key_press, on_release=self._on_key_release
        )
        self._key_listener.daemon = True
        self._key_listener.start()

    def _stop_keyboard_listener(self) -> None:
        if self._key_listener is not None:
            try:
                self._key_listener.stop()
            except Exception:
                pass
            self._key_listener = None

    def _on_key_press(self, key) -> None:
        name = _normalize_key_name(key)
        with self._state_lock:
            if name in self._pressed:
                return  # key-repeat guard
            self._pressed.add(name)
            toggle = HotkeySpec(self.cfg.toggle_key).matches(self._pressed)
            command = HotkeySpec(self.cfg.command_key).matches(self._pressed)
        try:
            if command and not self._command_active:
                self._begin_command()
            elif toggle and not self._command_active:
                # _toggle() handles both start and stop (tap again to stop)
                self._toggle()
            elif name == self.cfg.ptt_key and not self._command_active:
                self._begin_ptt()
        except Exception as exc:
            log.exception("press handler failed")
            self.on_error(str(exc))

    def _on_key_release(self, key) -> None:
        name = _normalize_key_name(key)
        with self._state_lock:
            self._pressed.discard(name)
        try:
            if name == self.cfg.ptt_key and self._ptt_active:
                self._end_ptt()
        except Exception as exc:
            log.exception("release handler failed")
            self.on_error(str(exc))

    # ------------------------------------------------------------------ #
    # Recording triggers
    # ------------------------------------------------------------------ #

    def _begin_ptt(self) -> None:
        if self.state in (RECORDING_PTT, RECORDING_TOGGLE, TRANSCRIBING):
            return
        self._ptt_active = True
        self._ensure_model_loaded_async()
        self.recorder.start_ptt()
        self.set_state(RECORDING_PTT)
        self.on_status("Listening… (release to transcribe, Esc to cancel)")

    def _end_ptt(self) -> None:
        if not self._ptt_active:
            return
        self._ptt_active = False
        audio = self.recorder.stop_ptt()
        self._submit_audio(audio, mode="dictation")

    def _begin_command(self) -> None:
        if self.state in (RECORDING_PTT, RECORDING_TOGGLE, TRANSCRIBING):
            return
        self._command_active = True
        self._ensure_model_loaded_async()
        self.recorder.start_ptt()
        self.set_state(RUNNING_COMMAND)
        self.on_status("Command mode — say e.g. 'press enter', 'undo'…")

    def _toggle(self) -> None:
        if self._toggle_active:
            self._toggle_active = False
            self.recorder.stop_toggle()
            self.set_state(IDLE)
            self.on_status("Toggle dictation stopped.")
            return
        if self.state in (RECORDING_PTT, TRANSCRIBING):
            return
        self._toggle_active = True
        self._ensure_model_loaded_async()
        self.recorder.start_toggle(self._on_toggle_utterance)
        self.set_state(RECORDING_TOGGLE)
        self.on_status("Toggle listening… (speak; auto-stops on silence, Esc to stop)")

    def _on_toggle_utterance(self, audio) -> None:
        self._submit_audio(audio, mode="dictation")

    # ------------------------------------------------------------------ #
    # Pipeline
    # ------------------------------------------------------------------ #

    def _ensure_model_loaded_async(self) -> None:
        if self.transcriber.is_loaded or self.transcriber._loading:
            return
        self.set_state(LOADING_MODEL)
        self.on_status("Loading model…")

    def _submit_audio(self, audio, mode: str) -> None:
        if audio is None or len(audio) == 0:
            self.set_state(IDLE)
            self.on_status("Nothing heard — try again.")
            return
        self._work_queue.put(("audio", audio, mode))

    def _work_loop(self) -> None:
        while self._running:
            try:
                item = self._work_queue.get(timeout=0.2)
            except queue.Empty:
                continue
            kind = item[0]
            if kind == "audio":
                self._transcribe_job(item[1], item[2])
            elif kind == "command":
                self._command_job(item[1])

    def _transcribe_job(self, audio, mode: str) -> None:
        try:
            self.set_state(TRANSCRIBING)
            self.on_status("Transcribing…")
            raw = self.transcriber.transcribe(audio)
            if mode == "command":
                self._dispatch_command(raw)
                return
            text = smart_format(raw, auto_period=self.cfg.auto_period) if self.cfg.smart_punctuation else raw
            self._deliver_dictation(text, raw)
        except Exception as exc:
            log.exception("transcription failed")
            self.on_error(f"Transcription failed: {exc}")
            self._add_history(HistoryEntry("error", str(exc)))
        finally:
            if not self._toggle_active:
                self.set_state(IDLE)

    def _deliver_dictation(self, text: str, raw: str) -> None:
        self.on_transcript(text)
        self._add_history(HistoryEntry("dictation", text))
        if not text:
            self.on_status("Nothing recognized.")
            return
        ok = self.runner.copy(text)
        if self.cfg.copy_only:
            self.on_status(f"Copied ({len(text)} chars)." if ok else "Copy failed.")
            return
        pasted = self.runner.paste()
        if pasted:
            self.on_status(f"Pasted: {text[:60]}{'…' if len(text) > 60 else ''}")
        elif ok:
            self.on_status("Pasted (clipboard fallback) — text is in the clipboard.")
        else:
            self.on_status("Clipboard unavailable — text printed to console.")

    def _dispatch_command(self, raw: str) -> None:
        command = parse_command(raw)
        if command is None:
            self.on_status(f"Unknown command: {raw[:50]!r}")
            self._add_history(HistoryEntry("error", f"Unknown command: {raw}"))
            return
        self._add_history(HistoryEntry("command", command))
        self.runner.execute_command(command)
        self.on_status(f"Command: {raw.strip()[:60]}")
        # Re-show UI state after command
        self.set_state(IDLE)

    def cancel_recording(self) -> None:
        """Esc handler: drop current audio and return to idle."""
        self.recorder.cancel()
        self._ptt_active = False
        self._command_active = False
        if self._toggle_active:
            self._toggle_active = False
            self.recorder.stop_toggle()
        self.set_state(IDLE)
        self.on_status("Cancelled.")

    # ------------------------------------------------------------------ #

    def transcribe_file(self, path: str, mode: str = "dictation") -> str:
        """One-shot transcription of a media file (used by CLI/--file)."""
        self.set_state(TRANSCRIBING)
        self.on_status(f"Transcribing {path}…")
        audio = self.transcriber.load_audio(path)
        raw = self.transcriber.transcribe(audio)
        if mode == "command":
            cmd = parse_command(raw)
            self.on_status(f"Command: {cmd or raw}")
            return raw
        text = smart_format(raw, auto_period=self.cfg.auto_period) if self.cfg.smart_punctuation else raw
        self._deliver_dictation(text, raw)
        self.set_state(IDLE)
        return text
