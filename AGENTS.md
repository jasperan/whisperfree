# Whisper Free
Local push-to-talk dictation (tkinter UI, faster-whisper / onnx-asr Parakeet, pynput hotkeys, clipboard paste).
Test: `.venv/bin/python -m pytest tests -q` (no mic, model, display or network needed; fake `Transcriber`/`ActionRunner` like tests/test_app.py).
Run: `python run.py --file testdata/dictation1.wav` (downloads a model once).
- Audio and model work run on worker threads, UI mutations only on the tkinter mainloop; hotkey callbacks must not block.
- `smart_format` step order is load-bearing: emails run before punctuation words turn "dot" into ".", digits before phone grouping.
- Add a case to tests/test_postprocess.py for every new formatting rule or spoken command.
