#!/usr/bin/env python3
"""Whisper Free dev launcher.

    python run.py            # GUI (or CLI fallback without a display)
    python run.py --cli      # terminal mode
    python run.py --file speech.wav   # one-shot transcription
"""

from whisperfree.cli import main

if __name__ == "__main__":
    raise SystemExit(main())
