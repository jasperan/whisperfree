"""Tkinter control panel — status, settings, transcript history.

Falls back gracefully: if no display is available the app still runs
headless via the CLI layer.
"""

from __future__ import annotations

import logging
import queue
import threading
import time
from typing import Optional

import tkinter as tk
from tkinter import messagebox, ttk

from . import APP_NAME, __version__
from .config import LANGUAGES, MODEL_SIZES, Config

log = logging.getLogger(__name__)

_STATUS_COLORS = {
    "idle": "#3a3a3a",
    "recording_ptt": "#2e7d32",
    "recording_toggle": "#2e7d32",
    "transcribing": "#f57c00",
    "command": "#1565c0",
    "loading_model": "#6a1b9a",
    "error": "#c62828",
}


class ControlPanel:
    def __init__(self, app, cfg: Config):
        self.app = app
        self.cfg = cfg
        self._events: queue.Queue = queue.Queue()

        self.root = tk.Tk()
        self.root.title(f"{APP_NAME} v{__version__}")
        self.root.resizable(False, False)
        self.root.protocol("WM_DELETE_WINDOW", self._hide)
        self.root.attributes("-topmost", True)

        self._build()
        self._wire_app_callbacks()

        # tkinter clipboard fallback for the action runner
        self.app.runner.set_tk_root(self.root)
        self.root.after(100, self._drain_events)

    # ------------------------------------------------------------------ #

    def _build(self) -> None:
        pad = {"padx": 10, "pady": 4}
        main = ttk.Frame(self.root, padding=10)
        main.grid(sticky="nsew")

        # Status
        self.status_var = tk.StringVar(value="Starting…")
        self.status_label = tk.Label(
            main, textvariable=self.status_var, font=("Segoe UI", 11, "bold"),
            fg=_STATUS_COLORS["idle"], anchor="w", justify="left", wraplength=430,
        )
        self.status_label.grid(row=0, column=0, columnspan=2, sticky="ew", pady=(0, 8))

        # Transcript history
        self.history_text = tk.Text(main, height=10, width=60, wrap="word", state="disabled")
        self.history_text.grid(row=1, column=0, columnspan=2, sticky="ew", pady=(0, 6))
        scroll = ttk.Scrollbar(main, command=self.history_text.yview)
        scroll.grid(row=1, column=2, sticky="ns")
        self.history_text.configure(yscrollcommand=scroll.set)

        btns = ttk.Frame(main)
        btns.grid(row=2, column=0, columnspan=2, sticky="ew")
        ttk.Button(btns, text="Copy last", command=self._copy_last).pack(side="left", padx=(0, 6))
        ttk.Button(btns, text="Copy all", command=self._copy_all).pack(side="left", padx=(0, 6))
        ttk.Button(btns, text="Clear", command=self._clear_history).pack(side="left", padx=(0, 6))
        ttk.Button(btns, text="Toggle dictation", command=self.app._toggle).pack(side="left")
        ttk.Button(btns, text="Cancel (Esc)", command=self.app.cancel_recording).pack(side="right")

        # Settings
        settings = ttk.LabelFrame(main, text="Settings", padding=8)
        settings.grid(row=3, column=0, columnspan=3, sticky="ew", pady=(10, 0))

        row = 0
        ttk.Label(settings, text="Model:").grid(row=row, column=0, sticky="w")
        self.model_var = tk.StringVar(value=self.cfg.model_size)
        ttk.Combobox(
            settings, textvariable=self.model_var, values=MODEL_SIZES, width=12, state="readonly"
        ).grid(row=row, column=1, sticky="w", padx=(6, 12))
        self.model_var.trace_add("write", self._on_setting_change)

        ttk.Label(settings, text="Language:").grid(row=row, column=2, sticky="w")
        self.lang_var = tk.StringVar(value=self.cfg.language)
        ttk.Combobox(
            settings, textvariable=self.lang_var,
            values=[code for code, _ in LANGUAGES], width=10, state="readonly",
        ).grid(row=row, column=3, sticky="w", padx=(6, 12))
        self.lang_var.trace_add("write", self._on_setting_change)

        ttk.Label(settings, text="Device:").grid(row=row, column=4, sticky="w")
        self.device_var = tk.StringVar(value=self.cfg.device)
        ttk.Combobox(
            settings, textvariable=self.device_var,
            values=["auto", "cpu", "cuda"], width=7, state="readonly",
        ).grid(row=row, column=5, sticky="w", padx=(6, 0))
        self.device_var.trace_add("write", self._on_setting_change)

        row += 1
        self.paste_var = tk.BooleanVar(value=self.cfg.auto_paste and not self.cfg.copy_only)
        ttk.Checkbutton(
            settings, text="Auto-paste into focused window", variable=self.paste_var,
            command=self._on_setting_change,
        ).grid(row=row, column=0, columnspan=2, sticky="w")

        self.smart_var = tk.BooleanVar(value=self.cfg.smart_punctuation)
        ttk.Checkbutton(
            settings, text="Smart punctuation (say 'comma', 'period'…)", variable=self.smart_var,
            command=self._on_setting_change,
        ).grid(row=row, column=2, columnspan=3, sticky="w")

        # Hotkeys
        hotkeys = ttk.LabelFrame(main, text="Hotkeys (editable, saved on change)", padding=8)
        hotkeys.grid(row=4, column=0, columnspan=3, sticky="ew", pady=(8, 0))
        self.hotkey_vars: dict[str, tk.StringVar] = {}
        labels = [
            ("ptt_key", "Dictate (hold):"),
            ("toggle_key", "Toggle (tap):"),
            ("command_key", "Command (hold):"),
        ]
        for i, (key, label) in enumerate(labels):
            ttk.Label(hotkeys, text=label).grid(row=i, column=0, sticky="w", padx=(0, 6))
            var = tk.StringVar(value=getattr(self.cfg, key))
            self.hotkey_vars[key] = var
            ttk.Entry(hotkeys, textvariable=var, width=22).grid(
                row=i, column=1, sticky="w", padx=(0, 10)
            )
            var.trace_add("write", self._on_setting_change)

        footer = ttk.Frame(main)
        footer.grid(row=5, column=0, columnspan=3, sticky="ew", pady=(10, 0))
        ttk.Label(footer, text="100% local — audio never leaves this machine.").pack(side="left")
        ttk.Button(footer, text="Quit", command=self._quit).pack(side="right")

    def _wire_app_callbacks(self) -> None:
        self.app.on_state = lambda s: self._events.put(("state", s))
        self.app.on_status = lambda s: self._events.put(("status", s))
        self.app.on_transcript = lambda t: self._events.put(("transcript", t))
        self.app.on_history = lambda h: self._events.put(("history", h))
        self.app.on_error = lambda e: self._events.put(("error", e))

    # ------------------------------------------------------------------ #
    # Event pump (runs on tk mainloop thread)
    # ------------------------------------------------------------------ #

    def _drain_events(self) -> None:
        try:
            while True:
                kind, payload = self._events.get_nowait()
                if kind == "state":
                    self.status_label.configure(fg=_STATUS_COLORS.get(payload, "#3a3a3a"))
                elif kind == "status":
                    self.status_var.set(payload)
                elif kind == "transcript":
                    self._append(f"▶ {payload}")
                elif kind == "history":
                    if payload.kind == "command":
                        self._append(f"⚡ {payload.text}")
                    elif payload.kind == "error":
                        self._append(f"✖ {payload.text}")
                elif kind == "error":
                    self._append(f"✖ {payload}")
        except queue.Empty:
            pass
        self.root.after(100, self._drain_events)

    def _append(self, line: str) -> None:
        self.history_text.configure(state="normal")
        self.history_text.insert("end", line + "\n")
        self.history_text.see("end")
        self.history_text.configure(state="disabled")

    # ------------------------------------------------------------------ #

    def _on_setting_change(self, *_args) -> None:
        try:
            self.cfg.model_size = self.model_var.get()
            self.cfg.language = self.lang_var.get()
            self.cfg.device = self.device_var.get()
            self.cfg.auto_paste = self.paste_var.get()
            self.cfg.copy_only = not self.paste_var.get()
            for key, var in self.hotkey_vars.items():
                setattr(self.cfg, key, var.get().strip())
            self.cfg.save()
            # Model size change -> force reload on next use
            if self.app.transcriber.model_size != self.cfg.model_size:
                self.app.transcriber = self.app.transcriber.__class__(self.cfg)
        except Exception as exc:
            log.warning("settings change failed: %s", exc)

    def _copy_last(self) -> None:
        text = self.history_text.get("1.0", "end").strip()
        if text:
            self.app.runner.copy(text.split("\n")[-1])

    def _copy_all(self) -> None:
        self.app.runner.copy(self.history_text.get("1.0", "end").strip())

    def _clear_history(self) -> None:
        self.history_text.configure(state="normal")
        self.history_text.delete("1.0", "end")
        self.history_text.configure(state="disabled")

    def _hide(self) -> None:
        self.root.withdraw()
        self.status_var.set("Still running in background (relaunch to reopen).")

    def _quit(self) -> None:
        try:
            self.app.stop()
        finally:
            self.root.destroy()

    # ------------------------------------------------------------------ #

    def run(self) -> None:
        self.root.mainloop()
