# -*- mode: python ; coding: utf-8 -*-
"""PyInstaller spec for Whisper Free (one-file, windowed on Windows)."""

import os

from PyInstaller.utils.hooks import collect_data_files, collect_submodules

# faster-whisper loads its Silero VAD model from package assets at runtime
import faster_whisper

_FW_ASSETS = os.path.join(os.path.dirname(faster_whisper.__file__), "assets")
# our custom dark theme, located next to ui.py at runtime
_THEME_DIR = os.path.join(
    os.path.abspath(SPECPATH), "whisperfree", "assets"
)

block_cipher = None

a = Analysis(
    ["run.py"],
    pathex=[],
    binaries=[],
    datas=[
        (_FW_ASSETS, "faster_whisper/assets"),
        (_THEME_DIR, "whisperfree/assets"),
    ]
    # onnx-asr ships its mel/resampler preprocessor .onnx graphs as package data
    + collect_data_files("onnx_asr"),
    hiddenimports=[
        # faster-whisper / ctranslate2 stack
        "faster_whisper",
        "faster_whisper.vad",
        "ctranslate2",
        "tokenizers",
        "onnxruntime",
        "av",
        # Parakeet stack (onnx-asr + Hugging Face model download)
        *collect_submodules("onnx_asr"),
        "huggingface_hub",
        # audio
        "sounddevice",
        "_sounddevice_data",
        # keyboard / clipboard
        "pynput.keyboard._win32",
        "pynput.keyboard._xorg",
        "pynput.mouse._win32",
        "pynput.mouse._xorg",
        "pyperclip",
        # UI
        "customtkinter",
        "tkinter",
    ],
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=["pytest", "piper", "tests"],
    win_no_prefer_redirects=False,
    win_private_assemblies=False,
    cipher=block_cipher,
    noarchive=False,
)

pyz = PYZ(a.pure, a.zipped_data, cipher=block_cipher)

exe = EXE(
    pyz,
    a.scripts,
    a.binaries,  # onefile: everything bundled into the executable
    a.datas,
    [],
    name="whisperfree",
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=True,
    console=False,  # windowed app (no console) on Windows
    disable_windowed_traceback=False,
    icon=None,
)
