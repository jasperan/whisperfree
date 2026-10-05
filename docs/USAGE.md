# Usage Guide

## Hotkeys

| Action | Default | Notes |
|---|---|---|
| Dictate (hold) | `Right Ctrl` | Hold, speak, release → transcribed & pasted |
| Toggle dictation | `Ctrl+Shift+Space` | Tap to start; auto-stops after ~0.8 s of silence; tap again to stop |
| Command mode (hold) | `Ctrl+Alt+Space` | Hold, speak a command, release |
| Cancel | `Esc` | Discard the current recording |

All hotkeys are editable in the **Settings → Hotkeys** section of the UI (or directly in `~/.whisperfree/config.json`). Hotkey syntax: `+`-joined pynput key names, e.g. `ctrl_r`, `ctrl+shift+space`, `alt+space`, `f8`.

> ⚠️ Some combos may collide with other applications. If a hotkey stops working, try a different one.

## Command mode

Hold the command hotkey and say one of these:

| Say | Result |
|---|---|
| `press enter` / `hit return` | Press Enter |
| `press tab` | Press Tab |
| `press escape` / `press esc` | Press Escape |
| `press backspace` / `delete character` | Press Backspace |
| `press delete` | Press Delete |
| `press up` / `down` / `left` / `right` | Arrow key |
| `undo` / `redo` | Ctrl+Z / Ctrl+Y |
| `copy` / `paste` | Ctrl+C / Ctrl+V |
| `select all` | Ctrl+A |
| `delete that` / `scratch that` | Undo the last paste |
| `new line` / `new paragraph` | Enter / Enter twice |
| `save` / `search` | Ctrl+S / Ctrl+F |

You can prefix with "please", "can you", "could you" — the app ignores it.

## Spoken punctuation

Say these while dictating:

`comma` `period` `question mark` `exclamation point` `colon` `semicolon` `new line` `new paragraph` `open quote` `close quote` `open paren` `close paren` `open bracket` `close bracket` `open brace` `close brace` `dash` `hyphen` `underscore` `at sign` `percent sign` `dollar sign` `hash` `hashtag` `asterisk` `star` `slash` `backslash` `apostrophe` `equals` `plus sign` `minus sign`

## Smart formatting

Enabled by default (`smart_punctuation` + `auto_period`). It:

- capitalizes sentence starts and standalone *"i"*
- appends a trailing period when missing
- converts number words to digits: *"five five five one two three four"* → `5551234`
- groups phone-like digit runs: `5551234` → `555-1234`, `4155551234` → `(415) 555-1234`
- formats emails: *"jasper at example dot com"* → `jasper@example.com`
- deduplicates doubled punctuation whisper sometimes emits around spoken punctuation words

## Configuration

Settings live in `~/.whisperfree/config.json` (created on first run; the UI writes to it live).

```jsonc
{
  "model_size": "parakeet-tdt-0.6b-v3", // parakeet-tdt-0.6b-v3 | parakeet-tdt-0.6b-v2 | large-v3-turbo | distil-large-v3.5 | large-v3 | medium | small | base | tiny
  "language": "auto",           // or "en", "es", "de", "ja", "zh", …
  "device": "auto",             // auto | cpu | cuda  (falls back to CPU)
  "compute_type": "int8",       // int8 (CPU) | float16 (GPU)
  "cpu_threads": 0,             // 0 = let the engine decide
  "vad_threshold": 0.5,         // Silero VAD sensitivity (0..1)
  "min_speech_ms": 250,         // min speech before an utterance counts
  "silence_after_ms": 800,      // pause that ends toggle dictation
  "auto_paste": true,           // paste into the focused window
  "copy_only": false,           // clipboard only, no paste
  "smart_punctuation": true,    // spoken punctuation + capitalization
  "auto_period": true,          // append "." when missing
  "history_size": 50,
  "ptt_key": "ctrl_r",          // hold to dictate
  "toggle_key": "ctrl+shift+space",
  "command_key": "ctrl+alt+space",
  "audio_device": null,         // null = system default input
  "sample_rate": 16000
}
```

### Choosing a model

- **`parakeet-tdt-0.6b-v3`** (default): 25 European languages, auto-detect, fast on CPU. [Model card](https://huggingface.co/nvidia/parakeet-tdt-0.6b-v3), runs via [onnx-asr](https://github.com/istupakov/onnx-asr).
- **`parakeet-tdt-0.6b-v2`**: English only, best English accuracy. [Model card](https://huggingface.co/nvidia/parakeet-tdt-0.6b-v2).
- **`large-v3-turbo`**: 99 languages; required for non-European languages such as ja, ko, zh, hi. [Model card](https://huggingface.co/openai/whisper-large-v3-turbo).
- **`distil-large-v3.5`**: fast English-only Whisper. [Model card](https://huggingface.co/distil-whisper/distil-large-v3.5).
- **`large-v3`, `medium`, `small`, `base`, `tiny`**: legacy Whisper sizes (slower or less accurate).

Models are downloaded on first use into the Hugging Face cache (`~/.cache/huggingface`, or `$HF_HOME`). Your saved `model_size` keeps working across upgrades; unknown ids fall back to the default.

Runtime overrides: `python run.py --model base --language en --device cpu`

## CLI / headless mode

```bash
python run.py --cli                 # terminal UI + hotkeys (no window)
python run.py --file speech.wav     # transcribe a file and exit
python run.py --command-file cmd.wav # treat the file as a spoken command
python run.py --list-devices        # list audio input devices
python run.py --no-hotkeys          # disable global hotkeys (logs only)
```

> Note: the packaged `whisperfree.exe` is a windowed (GUI) build — its stdout is
> detached, so one-shot `--file` output is only visible when running from source.

## Troubleshooting

| Problem | Fix |
|---|---|
| "Nothing heard" | Check the mic: `python run.py --list-devices`, then set `audio_device` in config |
| PortAudio error | Windows: reinstall the exe (PortAudio is bundled). Linux: `sudo apt install libportaudio2` |
| First dictation downloads slowly | That's the model download (~640 MB for the default Parakeet v3); afterwards it's cached in the Hugging Face cache (`~/.cache/huggingface`) |
| No speech detected in toggle mode | Lower `vad_threshold` (e.g. 0.3) or raise `silence_after_ms` |
| Slow transcription | Use a Parakeet model, `--model base`/`tiny`, or set `device: cuda` with a GPU |
| Error: language not supported by the selected model | Parakeet v3 covers 25 European languages (v2: English only). For ja, ko, zh, hi, … switch to `large-v3-turbo`: `model_size: "large-v3-turbo"` or `--model large-v3-turbo` |
| CUDA errors | The app auto-falls back to CPU; force it with `device: "cpu"` |
| Hotkeys don't work | Another app may own the combo — change it in Settings |
| Corrupt config | Delete `~/.whisperfree/config.json` — defaults are restored |
