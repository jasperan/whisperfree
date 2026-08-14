#!/usr/bin/env python3
"""Visual preview / QA harness for the Whisper Free UI (dev tool).

Runs the real ControlPanel under X (e.g. xvfb-run), drives it through the
main app states with fake mic levels and history entries, and captures
screenshots into docs/screenshots/. Used to verify look & feel and to
generate the README banner — no microphone or model needed.

    xvfb-run -a -s "-screen 0 1280x900x24" python scripts/ui_preview.py
"""

from __future__ import annotations

import os
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from PIL import ImageGrab  # noqa: E402

from whisperfree.actions import ActionRunner  # noqa: E402
from whisperfree.app import HistoryEntry, WhisperFreeApp  # noqa: E402
from whisperfree.config import Config  # noqa: E402
from whisperfree.ui import ControlPanel  # noqa: E402

OUT_DIR = Path(__file__).resolve().parent.parent / "docs" / "screenshots"


class SilentRunner(ActionRunner):
    """No clipboard/keyboard side effects during preview."""

    def copy(self, text):  # noqa: D102
        return True

    def paste(self):  # noqa: D102
        return True

    def execute_command(self, command):  # noqa: D102
        return True


def grab(name: str) -> None:
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    img = ImageGrab.grab()
    # crop to the window bounding box (tight, for docs)
    a = __import__("numpy").asarray(img.convert("RGB"))
    mask = a.sum(axis=2) > 30
    rows = __import__("numpy").where(mask.any(axis=1))[0]
    cols = __import__("numpy").where(mask.any(axis=0))[0]
    if len(rows) and len(cols):
        img = img.crop((int(cols.min()), int(rows.min()), int(cols.max()) + 1, int(rows.max()) + 1))
    path = OUT_DIR / f"{name}.png"
    img.save(path)
    print(f"saved {path} ({img.size})")


def pump(root, seconds: float) -> None:
    """Run the tk mainloop for a few seconds."""
    end = time.time() + seconds
    while time.time() < end:
        root.update()
        time.sleep(0.02)


def main() -> None:
    os.environ.setdefault("WHISPERFREE_CONFIG_DIR", str(Path.home() / ".whisperfree-preview"))

    cfg = Config()
    cfg.show_ui = True
    app = WhisperFreeApp(cfg, runner=SilentRunner())

    # Fake the audio level without a mic
    class FakeRecorder:
        last_level = 0.0

        def close(self):
            pass

        def cancel(self):
            pass

    app.recorder = FakeRecorder()

    panel = ControlPanel(app, cfg)
    root = panel.root

    # 1. idle
    app.set_state("idle")
    app.on_status("Ready. Hold Right-Ctrl and speak, or press Ctrl+Shift+Space.")
    pump(root, 0.4)
    grab("01-idle")

    # 2. recording with a live level meter
    app.set_state("recording_ptt")
    app.on_status("Listening… (release to transcribe, Esc to cancel)")
    for _ in range(40):
        FakeRecorder.last_level = 0.04 + 0.05 * abs(__import__("math").sin(_ * 0.6))
        pump(root, 0.05)
    grab("02-recording")

    # 3. history + transcribing state
    app.set_state("transcribing")
    app.on_status("Transcribing…")
    app._add_history(HistoryEntry("dictation", "Hello, this is a test of Whisper Free."))
    app._add_history(HistoryEntry("dictation", "My email is jasper@example.com and my phone is 555-1234."))
    pump(root, 0.5)
    grab("03-transcribing")

    # 4. command mode with history
    app.set_state("command")
    app.on_status("Command mode — say e.g. 'press enter', 'undo'…")
    app._add_history(HistoryEntry("command", "press enter"))
    pump(root, 0.4)
    grab("04-command")

    # 5. error state
    app.set_state("error")
    app.on_status("Transcription failed: model download interrupted")
    app._add_history(HistoryEntry("error", "Transcription failed: model download interrupted"))
    pump(root, 0.4)
    grab("05-error")

    panel._quit()


if __name__ == "__main__":
    main()
