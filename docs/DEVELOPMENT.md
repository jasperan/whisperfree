# Development

## Architecture

```
[mic] --sounddevice--> [16 kHz mono float32]
        ├─ PTT: record while hotkey held
        └─ toggle: Silero VAD endpointing
                          │
                          ▼
[engine: onnx-asr (Parakeet) | faster-whisper (Whisper)]  ──▶  raw text
                          │
                          ▼
[smart formatting]  emails → punctuation words → spaces → digits → phones
                          │
                          ▼
[clipboard + paste]  pyperclip copy → pynput Ctrl+V into focused window
```

### Threading model

| Thread | Role |
|---|---|
| tkinter mainloop (UI) | event pump, level meter, status dot |
| pynput listener | global hotkeys, PTT hold detection |
| audio capture / VAD loop | recording + toggle endpointing |
| worker | transcription (CPU-bound) + command execution |

Communication is a small `queue.Queue` of `(kind, payload)` events drained by the UI at 60 ms — the UI thread never touches audio or the model.

### Module map

| Module | Responsibility |
|---|---|
| `whisperfree/app.py` | state machine (`idle → recording → transcribing`), hotkey dispatch, pipeline |
| `whisperfree/audio.py` | `AudioRecorder` (PTT/toggle), `SpeechDetector` (Silero + energy fallback), `last_level` RMS for the UI meter |
| `whisperfree/transcriber.py` | lazy ASR wrapper; dispatches by `ModelSpec.engine` to faster-whisper (CTranslate2) or onnx-asr (ONNX Runtime, Parakeet; Silero VAD segments long audio); CUDA probe with CPU fallback; rejects languages the model doesn't support |
| `whisperfree/postprocess.py` | punctuation map, number/email/phone formatting, command parsing |
| `whisperfree/actions.py` | `ActionRunner`: clipboard + pynput keyboard simulation |
| `whisperfree/ui.py` | customtkinter `ControlPanel`, dark theme (`whisperfree/assets/theme.json`) |
| `whisperfree/cli.py` | argparse entry point; GUI ↔ CLI fallback |
| `whisperfree/config.py` | `Config` dataclass, JSON persistence in `~/.whisperfree`; `MODELS` registry of `ModelSpec` entries (`MODEL_IDS`, `DEFAULT_MODEL`) |

### Adding a model

Add one `ModelSpec` entry to `MODELS` in `whisperfree/config.py` (`id`, `engine` = `"whisper"` or `"parakeet"`, `repo` = name passed to the engine loader, `languages` = frozenset or `None` for all Whisper languages, `download_mb`, `summary`). The CLI `--model` choices, UI dropdown and `sanitize()` all derive from the registry. Engines: [faster-whisper](https://github.com/SYSTRAN/faster-whisper), [onnx-asr](https://github.com/istupakov/onnx-asr).

## Testing

```bash
pip install -r requirements-dev.txt
python -m pytest tests -q          # 45 tests, no mic/model/hardware needed
```

| File | Covers |
|---|---|
| `tests/test_postprocess.py` | punctuation, numbers, emails, phones, dedupe, commands |
| `tests/test_config.py` | persistence, sanitization, corrupt-config recovery |
| `tests/test_audio.py` | Silero + energy VAD on synthetic audio |
| `tests/test_app.py` | dictation/command pipeline with mocked transcriber + runner |
| `tests/test_ui.py` | level-meter scaling, recorder RMS path |

End-to-end transcription (downloads a model once):

```bash
python run.py --file testdata/dictation1.wav
```

Regenerate the audio fixtures with `scripts/make_test_audio.sh` (requires `piper-tts`).

### Visual QA (headless)

```bash
xvfb-run -a -s "-screen 0 1280x900x24" python scripts/ui_preview.py
```

Drives the real UI through every state with fake mic levels and writes
screenshots to `docs/screenshots/` — no microphone or model required.

## Packaging

### Windows executable (PyInstaller onefile)

```bat
build.bat
```

The `whisperfree.spec` bundles:
- faster-whisper's Silero VAD assets (`faster_whisper/assets`) and onnx-asr's data files
- the custom theme (`whisperfree/assets/theme.json` → `_MEIPASS/whisperfree/assets`)
- hidden imports for ctranslate2/onnxruntime/pynput platform backends/customtkinter

### CI

`.github/workflows/build-windows.yml` (windows-latest):

1. installs `requirements-dev.txt`
2. runs the unit tests
3. builds `dist/whisperfree.exe`
4. smoke-tests it (`--version`, `--list-devices`)
5. uploads the artifact; on `v*` tags also attaches it to a GitHub Release

Trigger manually from the Actions tab, or push a tag: `git tag v0.1.0 && git push origin v0.1.0`.

> The workflow needs `permissions: contents: write` (already set) so it can
> create releases. The exe is ~100 MB — it lives on the Release, never in git.

## Contributing

1. Fork + branch.
2. Keep the pipeline thread-safe: audio/model work goes on worker threads, UI mutations on the mainloop.
3. Add tests for any new formatting rule or command — `tests/test_postprocess.py` is the pattern.
4. Verify with `python -m pytest tests -q`, `python run.py --file <wav>`, and the xvfb visual QA.
5. Open a PR. Tagged builds publish the Windows exe automatically.
