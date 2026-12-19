<p align="center">
  <img src="docs/screenshots/01-idle.png" alt="Whisper Free — dark control panel" width="460"/>
</p>

<h1 align="center">🎙️ Whisper Free</h1>

<p align="center">
  <b>Local, private, Wispr-Flow-style voice dictation.</b><br/>
  Hold a hotkey · speak · release — your words are transcribed <b>on your own machine</b>,
  smartly formatted, copied to the clipboard and pasted into the focused app.
</p>

<p align="center">
  <a href="https://github.com/jasperan/whisperfree/releases"><img src="https://img.shields.io/badge/download-whisperfree.exe-7C5CFF?style=for-the-badge"/></a>
  <a href="https://github.com/jasperan/whisperfree/blob/main/LICENSE"><img src="https://img.shields.io/badge/license-MIT-blue?style=for-the-badge"/></a>
  <a href="https://github.com/jasperan/whisperfree/actions"><img src="https://img.shields.io/github/actions/workflow/status/jasperan/whisperfree/build-windows.yml?label=Windows%20build&style=for-the-badge"/></a>
</p>

<p align="center">
  <b>100% offline.</b> No cloud, no account, no audio ever leaves your computer. 🔒
</p>

---

## ✨ What it does

| Feature | How |
|---|---|
| **Push-to-talk** | Hold **Right Ctrl**, speak, release → text appears in the focused window |
| **Toggle dictation** | Tap **Ctrl+Shift+Space** → keep talking; auto-stops after ~0.8 s of silence |
| **Command mode** | Hold **Ctrl+Alt+Space**, say *"press enter"* / *"undo"* → the action executes |
| **Spoken punctuation** | Say *"comma"*, *"period"*, *"question mark"*, *"new line"*… |
| **Smart formatting** | Auto-capitalization, auto-period, `five five five` → `555-1234`, `jasper at example dot com` → `jasper@example.com` |
| **Clipboard + paste** | Every dictation lands on the clipboard and is pasted for you (or copy-only mode) |
| **Live mic meter** | The status card shows a real-time level bar while you record |
| **Cancel** | Press **Esc** during recording to discard |
| **Best-in-class ASR** | NVIDIA Parakeet TDT 0.6B v3 by default (25 European languages, auto-detect), Parakeet v2 for English, Whisper large-v3-turbo for 99 languages |
| **Multilingual** | 25 European languages with auto-detect (Parakeet), or 99 Whisper languages |
| **History** | Last 50 dictations in the UI, with copy buttons |

### 🧠 Choosing a model

| Model id | Languages | Speed | Use it when |
|---|---|---|---|
| `parakeet-tdt-0.6b-v3` (default) | 25 European languages, auto-detect | very fast on CPU | Best speed/accuracy for most users |
| `parakeet-tdt-0.6b-v2` | English | very fast on CPU | Best English accuracy |
| `large-v3-turbo` | 99 languages | fast (GPU recommended) | Non-European languages (ja, ko, zh, hi, …) |
| `distil-large-v3.5` | English | fast | Lightweight English via Whisper |
| `large-v3`, `medium`, `small`, `base`, `tiny` | 99 languages | slow → very fast | Legacy Whisper sizes |

Parakeet only covers European languages (bg hr cs da nl en et fi fr de el hu it lv lt mt pl pt ro sk sl es sv ru uk). Selecting another language (e.g. `ja`) with a Parakeet model shows an error asking you to switch to `large-v3-turbo`. Models: [Parakeet v3](https://huggingface.co/nvidia/parakeet-tdt-0.6b-v3), [Parakeet v2](https://huggingface.co/nvidia/parakeet-tdt-0.6b-v2), [large-v3-turbo](https://huggingface.co/openai/whisper-large-v3-turbo), [distil-large-v3.5](https://huggingface.co/distil-whisper/distil-large-v3.5).

## 🖼️ States at a glance

<p align="center">
  <img src="docs/screenshots/states-strip.png" alt="Whisper Free states: idle, recording, transcribing, command, error" width="820"/>
</p>

*idle · recording (with live level meter) · transcribing · command mode · error*

## 🚀 Quick start

### Option A — Windows executable (recommended)

1. Grab **`whisperfree.exe`** from the [latest release](https://github.com/jasperan/whisperfree/releases) (or the *Build Windows Executable* [Actions artifact](https://github.com/jasperan/whisperfree/actions)).
2. Run it. The first dictation downloads the default Parakeet TDT v3 model (~640 MB, int8) and caches it locally.
3. Hold **Right Ctrl**, speak, release. Done.

### Option B — Run from source (Windows / Linux / macOS)

```bash
git clone https://github.com/jasperan/whisperfree.git
cd whisperfree
python -m venv .venv
source .venv/bin/activate            # Windows: .venv\Scripts\activate
pip install -r requirements.txt

python run.py                        # dark GUI (auto-falls back to CLI without a display)
python run.py --cli                  # terminal mode
python run.py --file speech.wav      # one-shot transcription of any audio file
```

> **Linux note:** `sudo apt install libportaudio2` is needed for mic capture.
> **macOS note:** grant Microphone permission in System Settings.

### Build the Windows executable yourself

```bat
build.bat          :: produces dist\whisperfree.exe
```

or let CI do it — push a tag (`git tag v0.1.0 && git push origin v0.1.0`) and the workflow attaches `whisperfree.exe` to a GitHub Release.

## 📖 Documentation

- **[Usage guide](docs/USAGE.md)** — hotkeys, command mode, spoken punctuation, configuration reference, troubleshooting
- **[Development](docs/DEVELOPMENT.md)** — architecture, testing, packaging, CI

## 🧰 Tech stack

| Layer | Choice |
|---|---|
| Transcription | [onnx-asr](https://github.com/istupakov/onnx-asr) + ONNX Runtime for Parakeet ([v3](https://huggingface.co/nvidia/parakeet-tdt-0.6b-v3), [v2](https://huggingface.co/nvidia/parakeet-tdt-0.6b-v2)); [faster-whisper](https://github.com/SYSTRAN/faster-whisper) (CTranslate2) for Whisper ([large-v3-turbo](https://huggingface.co/openai/whisper-large-v3-turbo), [distil-large-v3.5](https://huggingface.co/distil-whisper/distil-large-v3.5)) — all on-device |
| Voice-activity detection | Silero VAD (toggle-mode auto-stop; segments long audio for Parakeet) |
| Audio capture | sounddevice / PortAudio, 16 kHz mono float32 |
| UI | [customtkinter](https://github.com/TomSchimansky/CustomTkinter) dark theme (`#16161A` + `#7C5CFF`) |
| Hotkeys & input injection | pynput |
| Clipboard | pyperclip (+ tkinter fallback) |
| Packaging | PyInstaller onefile + GitHub Actions (Windows) |

## 🧪 Quality

- **59 unit tests** — punctuation, formatting, commands, config, model/language validation, VAD, UI meter, app pipeline
- End-to-end transcription verified on real audio (piper-TTS fixtures) with Parakeet v3/v2, `large-v3-turbo`, `distil-large-v3.5` and `tiny`/`base`/`small`
- CUDA detection with automatic CPU fallback when the GPU runtime is broken
- CI builds and smoke-tests the Windows exe on every tag

## 🗺️ Roadmap

- [ ] Streaming (transcribe while speaking, like Flow)
- [ ] "Backtrack" — spoken correction of the last utterance
- [ ] Context awareness (detect the focused app, adapt formatting)
- [ ] Custom transform prompts (optional local LLM polish)
- [ ] Auto-start on login

## ⚠️ Disclaimer

Independent, unofficial project. Not affiliated with Wispr Flow. Wispr Flow is a trademark of Wispr AI, Inc. This project exists for users who want the same workflow with **full local privacy**.

## 📄 License

[MIT](LICENSE)
