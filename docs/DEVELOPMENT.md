# Development

Tests: `python -m pytest tests -q`. Regenerate the audio fixtures with `scripts/make_test_audio.sh` (needs `piper-tts`).

Headless UI screenshots (no mic or model; writes `docs/screenshots/`):

```bash
xvfb-run -a -s "-screen 0 1280x900x24" python scripts/ui_preview.py
```

Windows exe: `build.bat` locally, or push a `v*` tag (`git tag v0.1.0 && git push origin v0.1.0`) and CI attaches `dist/whisperfree.exe` (~100 MB) to the GitHub Release. Never commit the exe.
