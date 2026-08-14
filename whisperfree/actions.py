"""Output actions: clipboard copy, paste simulation, keyboard shortcuts.

All keyboard simulation goes through pynput; on platforms where that fails
(e.g. headless Linux) the runner degrades to printing the intended action so
the rest of the pipeline still works.
"""

from __future__ import annotations

import logging
import threading
import time

log = logging.getLogger(__name__)

try:
    import pyperclip

    _HAS_PYPERCLIP = True
except Exception:  # pragma: no cover
    pyperclip = None
    _HAS_PYPERCLIP = False

try:
    from pynput.keyboard import Controller as KeyController, Key

    _HAS_PYNPUT = True
except Exception:  # pragma: no cover
    KeyController = None
    Key = None
    _HAS_PYNPUT = False

# Command name -> (modifier list, key)
_COMMAND_KEYS: dict[str, tuple[list, str]] = {
    "enter": ([], "enter"),
    "tab": ([], "tab"),
    "escape": ([], "esc"),
    "space": ([], "space"),
    "backspace": ([], "backspace"),
    "delete": ([], "delete"),
    "arrow_up": ([], "up"),
    "arrow_down": ([], "down"),
    "arrow_left": ([], "left"),
    "arrow_right": ([], "right"),
    "undo": (["ctrl"], "z"),
    "redo": (["ctrl"], "y"),
    "copy": (["ctrl"], "c"),
    "paste": (["ctrl"], "v"),
    "select_all": (["ctrl"], "a"),
    "save": (["ctrl"], "s"),
    "find": (["ctrl"], "f"),
    "delete_last": (["ctrl"], "z"),  # undo the paste
    "new_line": ([], "enter"),
    "new_paragraph": ([], "enter"),
}


class ActionRunner:
    """Clipboard + keyboard simulation, with graceful degradation."""

    def __init__(self, cli_fallback: bool = True):
        self.cli_fallback = cli_fallback
        self._controller = KeyController() if _HAS_PYNPUT else None
        self._keyboard_ok = True
        self._clipboard_tk = None

    # ------------------------------------------------------------------ #

    @property
    def keyboard_available(self) -> bool:
        return self._controller is not None

    def set_tk_root(self, root) -> None:
        """Allow tkinter-based clipboard as a fallback when available."""
        self._clipboard_tk = root

    def copy(self, text: str) -> bool:
        """Copy text to the system clipboard. Returns success."""
        if not text:
            return True
        if _HAS_PYPERCLIP:
            try:
                pyperclip.copy(text)
                return True
            except Exception as exc:
                log.debug("pyperclip failed: %s", exc)
        if self._clipboard_tk is not None:
            try:
                root = self._clipboard_tk
                root.clipboard_clear()
                root.clipboard_append(text)
                root.update()
                return True
            except Exception as exc:
                log.debug("tk clipboard failed: %s", exc)
        if self.cli_fallback:
            print(f"[clipboard] {text}")
        return False

    # ------------------------------------------------------------------ #

    def _press_combo(self, modifiers: list[str], key: str) -> bool:
        if self._controller is None or not self._keyboard_ok:
            return False
        try:
            ctrl = getattr(Key, "ctrl") if "ctrl" in modifiers else None
            with self._controller.pressed(ctrl) if ctrl else _null_ctx():
                k = getattr(Key, key, key)
                self._controller.press(k)
                self._controller.release(k)
            return True
        except Exception as exc:
            log.warning("keyboard simulation failed: %s", exc)
            self._keyboard_ok = False
            return False

    def paste(self) -> bool:
        """Simulate Ctrl+V."""
        ok = self._press_combo(["ctrl"], "v")
        if not ok and self.cli_fallback:
            print("[paste] Ctrl+V")
        return ok

    def execute_command(self, command: str) -> bool:
        """Execute a canonical command from postprocess.parse_command()."""
        if command == "new_paragraph":
            self._press_combo([], "enter")
            return self._press_combo([], "enter")
        spec = _COMMAND_KEYS.get(command)
        if spec is None:
            if self.cli_fallback:
                print(f"[command] {command}")
            return False
        return self._press_combo(*spec)


class _null_ctx:
    def __enter__(self):
        return None

    def __exit__(self, *a):
        return False
