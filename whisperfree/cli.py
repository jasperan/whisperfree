"""Headless / developer CLI.

`python run.py`            -> GUI (falls back to CLI without a display)
`python run.py --cli`      -> terminal-only mode (hotkeys still work if available)
`python run.py --file x.wav` -> one-shot transcription of a media file (no hotkeys)
`python run.py --list-devices`
"""

from __future__ import annotations

import argparse
import logging
import sys
import threading

from . import APP_NAME, __version__
from .audio import list_devices
from .config import Config
from .postprocess import smart_format


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(
        prog="whisperfree", description=f"{APP_NAME} — local Wispr-Flow-style dictation"
    )
    p.add_argument("--cli", action="store_true", help="force terminal mode (no GUI)")
    p.add_argument("--file", metavar="PATH", help="transcribe a media file and exit")
    p.add_argument("--command-file", metavar="PATH", help="treat the file as a spoken command")
    p.add_argument("--list-devices", action="store_true", help="list audio input devices")
    p.add_argument("--model", choices=["tiny", "base", "small", "medium", "large-v3"])
    p.add_argument("--language", default=None, help="whisper language code, or 'auto'")
    p.add_argument("--device", choices=["auto", "cpu", "cuda"])
    p.add_argument("--no-hotkeys", action="store_true", help="disable global hotkeys")
    p.add_argument("--verbose", action="store_true")
    p.add_argument("--version", action="version", version=f"%(prog)s {__version__}")
    return p


def _apply_overrides(cfg: Config, args: argparse.Namespace) -> Config:
    if args.model:
        cfg.model_size = args.model
    if args.language:
        cfg.language = args.language
    if args.device:
        cfg.device = args.device
    return cfg


def run_cli(cfg: Config, args: argparse.Namespace) -> int:
    from .actions import ActionRunner
    from .app import WhisperFreeApp

    runner = ActionRunner(cli_fallback=True)
    app = WhisperFreeApp(cfg, runner=runner)

    print(f"{APP_NAME} v{__version__} — CLI mode (Ctrl+C to quit)")
    print(f"Model: {cfg.model_size} | Language: {cfg.language} | Device: {cfg.device}")
    print(f"Hotkeys: hold [{cfg.ptt_key}] dictate · tap [{cfg.toggle_key}] toggle · hold [{cfg.command_key}] command")
    print()

    app.on_status = lambda s: print(f"  · {s}")
    app.on_transcript = lambda t: print(f"\n  ▶ {t}\n")
    app.on_error = lambda e: print(f"\n  ✖ {e}\n")

    if args.no_hotkeys:
        print("Hotkeys disabled. Use Ctrl+C to quit.")
        try:
            while True:
                import time

                time.sleep(1)
        except KeyboardInterrupt:
            return 0

    app.start()
    try:
        while True:
            import time

            time.sleep(1)
    except KeyboardInterrupt:
        print("\nShutting down…")
    finally:
        app.stop()
    return 0


def main(argv=None) -> int:
    args = build_parser().parse_args(argv)
    logging.basicConfig(
        level=logging.DEBUG if args.verbose else logging.WARNING,
        format="%(levelname)s %(name)s: %(message)s",
    )

    cfg = _apply_overrides(Config.load(), args)

    if args.list_devices:
        for line in list_devices():
            print(line)
        return 0

    if args.file or args.command_file:
        from .app import WhisperFreeApp

        app = WhisperFreeApp(cfg, runner=__import__("whisperfree.actions", fromlist=["ActionRunner"]).ActionRunner(cli_fallback=True))
        path = args.command_file or args.file
        mode = "command" if args.command_file else "dictation"
        try:
            result = app.transcribe_file(path, mode=mode)
            print(result)
            return 0
        except Exception as exc:
            print(f"error: {exc}", file=sys.stderr)
            return 1

    # GUI mode
    if not args.cli and _display_available():
        try:
            from .app import WhisperFreeApp
            from .ui import ControlPanel

            app = WhisperFreeApp(cfg)
            panel = ControlPanel(app, cfg)
            app.start()
            panel.run()
            return 0
        except Exception as exc:
            print(f"GUI failed ({exc}); falling back to CLI.", file=sys.stderr)

    return run_cli(cfg, args)


def _display_available() -> bool:
    import os

    return bool(os.environ.get("DISPLAY") or os.environ.get("WAYLAND_DISPLAY"))


if __name__ == "__main__":
    raise SystemExit(main())
