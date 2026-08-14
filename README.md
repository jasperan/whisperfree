# 🎙️ Whisper Free

A **local, private Wispr Flow-style voice dictation app**. Hold a hotkey, speak, release — your words are transcribed **on your own machine** by [faster-whisper](https://github.com/SYSTRAN/faster-whisper), smartly formatted, copied to the clipboard and pasted into whatever app has focus.

> **Privacy first:** 100% offline. No cloud, no account, no audio ever leaves your computer.

![platforms](https://img.shields.io/badge/platforms-Windows%20%7C%20Linux%20%7C%20macOS-lightgrey)
![license](https://img.shields.io/badge/license-MIT-blue)

---

## What it does (the Wispr Flow feature set)

| Feature | Whisper Free |
|---|---|
| **Push-to-talk dictation** | Hold **Right Ctrl**, speak, release → text appears in the focused window |
| **Toggle dictation** | Tap **Ctrl+Shift+Space** → keep talking; auto-stops after ~0.8 s of silence |
| **Command mode** | Hold **Ctrl+Alt+Space**, say *"press enter"* / *"undo"* → action executes |
| **Spoken punctuation** | Say *"comma"*, *"period"*, *"question mark"*, *"new line"*… |
| **Smart formatting** | Sentence capitalization, auto-period, `five five five` → `555-1234`, `jasper at example dot com` → `jasper@example.com` |
| **Clipboard** | Every dictation is copied to the clipboard (auto-paste into the active window, or copy-only mode) |
| **Cancel** | Press **Esc** during recording to discard |
| **100+ languages** | Any Whisper language, or auto-detect |
| **History** | Last 50 dictations in the UI, with copy buttons |

## Quick start

### Option A — Windows executable (recommended)

1. Grab **`whisperfree.exe`** from the [latest release](https://github.com/jasperan/whisperfree/releases) (or the *Build Windows Executable* [Actions artifact](https://github.com/jasperan/whisperfree/actions)).
2. Run it. First dictation downloads the model (~460 MB for `small`, cached locally).
3. Hold **Right Ctrl**, speak, release. Done.

### Option B — Run from source (any OS)

```bash
git clone https://github.com/jasperan/whisperfree.git
cd whisperfree
python -m venv .venv
source .venv/bin/activate            # Windows: .venv\Scripts\activate
pip install -r requirements.txt

python run.py                        # GUI (falls back to CLI without a display)
python run.py --cli                  # terminal mode
python run.py --file speech.wav      # one-shot transcription of any audio file
```

> Linux note: `sudo apt install libportaudio2` is needed for mic capture.
> macOS note: grant Microphone permission in System Settings.

### Build the Windows executable yourself

```bat
build.bat          :: produces dist\whisperfree.exe
```

or let CI do it — push a tag `v0.1.0` and the workflow attaches `whisperfree.exe` to a GitHub Release.

## Hotkeys (all configurable)

| Action | Default | Notes |
|---|---|---|
| Dictate (hold) | `Right Ctrl` | release to transcribe & paste |
| Toggle dictation | `Ctrl+Shift+Space` | VAD auto-stop; tap again to stop |
| Command mode (hold) | `Ctrl+Alt+Space` | speak a command, release |
| Cancel | `Esc` | during recording |

## Command mode

Hold the command hotkey and say:

`press enter` · `press tab` · `press escape` · `press backspace` · `press delete` · `press up/down/left/right` · `undo` · `redo` · `copy` · `paste` · `select all` · `delete that` · `new line` · `new paragraph` · `save` · `search`

## Spoken punctuation

`comma` `period` `question mark` `exclamation point` `colon` `semicolon` `new line` `new paragraph` `open/close quote` `open/close paren` `dash` `hyphen` `underscore` `at sign` `percent sign` `dollar sign` `hash` `asterisk` `slash` `backslash` `apostrophe` `equals` `plus sign` `minus sign`

## Configuration

Settings live in `~/.whisperfree/config.json` (editable from the UI):

```jsonc
{
  "model_size": "small",        // tiny | base | small | medium | large-v3
  "language": "auto",           // or "en", "es", "de", "ja", …
  "device": "auto",             // auto | cpu | cuda (falls back to CPU)
  "compute_type": "int8",       // int8 (CPU) | float16 (GPU)
  "auto_paste": true,           // paste into the focused window
  "copy_only": false,           // clipboard only, no paste
  "smart_punctuation": true,    // spoken punctuation + capitalization
  "auto_period": true,          // append "." when missing
  "ptt_key": "ctrl_r",          // hold to dictate
  "toggle_key": "ctrl+shift+space",
  "command_key": "ctrl+alt+space",
  "silence_after_ms": 800,      // toggle-mode endpoint
  "history_size": 50
}
```

Override at runtime: `python run.py --model base --language en --device cpu`

## How it works

```
[mic] --sounddevice--> [16 kHz mono float32]
        ├─ PTT: record while hotkey held
        └─ toggle: Silero VAD endpointing (bundled with faster-whisper)
                          │
                          ▼
[faster-whisper (CTranslate2)]  ──▶  raw text
                          │
                          ▼
[smart formatting]  punctuation words → symbols · digits · emails · phones
                          │
                          ▼
[clipboard + paste]  pyperclip copy → pynput Ctrl+V into focused window
```

Threads: keyboard listener (pynput) · audio capture · transcription worker · action worker. The model downloads once from Hugging Face and caches locally.

## Development

```bash
pip install -r requirements-dev.txt
python -m pytest tests -q          # 37 unit tests (fast, no audio needed)
python run.py --file testdata/dictation1.wav   # e2e transcription test
```

Project layout:

```
whisperfree/
├── whisperfree/
│   ├── app.py          # state machine, hotkeys, pipeline
│   ├── audio.py        # capture, PTT, VAD endpointing
│   ├── transcriber.py  # lazy faster-whisper wrapper
│   ├── postprocess.py  # punctuation / formatting / commands
│   ├── actions.py      # clipboard + keyboard simulation
│   ├── ui.py           # tkinter control panel
│   ├── cli.py          # headless / one-shot mode
│   └── config.py       # JSON settings
├── tests/              # unit tests
├── whisperfree.spec    # PyInstaller spec (onefile)
├── build.bat           # Windows build script
└── .github/workflows/build-windows.yml   # CI → whisperfree.exe
```

## Roadmap

- [ ] Streaming (transcribe while speaking, like Flow)
- [ ] "Backtrack" — spoken correction of the last utterance
- [ ] Context awareness (detect focused app, adapt formatting)
- [ ] Custom transform prompts (LLM polish, optional local LLM)
- [ ] Auto-start on login

## Disclaimer

Independent, unofficial project. Not affiliated with Wispr Flow. Wispr Flow is a trademark of Wispr AI, Inc. This project exists for users who want the same workflow with **full local privacy**.

## License

[MIT](LICENSE)
