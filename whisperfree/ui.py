"""Tkinter/customtkinter control panel — dark, modern, Wispr-Flow-like.

Renders the app state (idle / recording / transcribing / command / …) in a
status card with a live mic-level meter, keeps transcript history in a styled
card, and exposes settings + hotkeys. Falls back to a built-in dark-blue
theme if the custom theme file is unavailable (e.g. mis-packaged binary).

The headless/CLI path never imports this module.
"""

from __future__ import annotations

import logging
import math
import queue
import sys
from pathlib import Path

try:
    import customtkinter as ctk
except Exception as exc:  # pragma: no cover
    ctk = None
    log = logging.getLogger(__name__)
    log.warning("customtkinter unavailable: %s", exc)

import tkinter as tk

from . import APP_NAME, __version__
from .config import LANGUAGES, MODEL_SIZES, Config

log = logging.getLogger(__name__)


def _theme_candidates() -> list[Path]:
    """Possible locations of the custom theme (source tree vs frozen bundle)."""
    here = Path(__file__).resolve().parent
    meipass = Path(getattr(sys, "_MEIPASS", ""))
    return [
        here / "assets" / "theme.json",
        meipass / "whisperfree" / "assets" / "theme.json",
    ]

# ---- palette -------------------------------------------------------------- #
WINDOW_BG = "#16161A"
CARD_BG = "#1E1E24"
CARD_BORDER = "#2A2A33"
FIELD_BG = "#121216"
ACCENT = "#7C5CFF"
ACCENT_HOVER = "#6A4DF0"
TEXT = "#EDEDF2"
MUTED = "#9A9AA8"

_STATUS_COLORS = {
    "idle": MUTED,
    "recording_ptt": "#4ADE80",
    "recording_toggle": "#4ADE80",
    "transcribing": "#F59E0B",
    "command": "#60A5FA",
    "loading_model": "#A78BFA",
    "error": "#F87171",
}
_TAG_COLORS = {
    "dictation": "#C4B5FD",
    "command": "#60A5FA",
    "error": "#F87171",
}


def _setup_ctk() -> None:
    """Force dark appearance and load the custom theme (with fallback)."""
    ctk.set_appearance_mode("dark")
    for candidate in _theme_candidates():
        if candidate.exists():
            try:
                ctk.set_default_color_theme(str(candidate))
                return
            except Exception:
                continue
    log.warning("custom theme unavailable, using dark-blue")
    ctk.set_default_color_theme("dark-blue")


def _font(size: int = 11, bold: bool = False) -> "ctk.CTkFont":
    return ctk.CTkFont(family="Segoe UI", size=size, weight="bold" if bold else "normal")


def scale_level(rms: float) -> float:
    """Map an audio RMS level to a 0..1 meter value (speech is ~0.005-0.2)."""
    return min(1.0, max(0.0, rms * 5.0))


class ControlPanel:
    def __init__(self, app, cfg: Config):
        if ctk is None:  # pragma: no cover
            raise RuntimeError("customtkinter is not installed")
        self.app = app
        self.cfg = cfg
        self._events: queue.Queue = queue.Queue()
        self._state = "idle"
        self._pulse_t = 0.0
        self._bar_level = 0.0

        _setup_ctk()
        self.root = ctk.CTk()
        self.root.title(f"{APP_NAME}")
        self.root.resizable(False, False)
        self.root.attributes("-topmost", True)
        self.root.protocol("WM_DELETE_WINDOW", self._hide)

        self._build()
        self._wire_app_callbacks()

        # tkinter clipboard fallback for the action runner (CTk is a Tk)
        self.app.runner.set_tk_root(self.root)
        self.root.after(60, self._drain_events)
        self.root.after(50, self._tick_level)
        self.root.after(90, self._tick_pulse)

    # ------------------------------------------------------------------ #
    # Layout
    # ------------------------------------------------------------------ #

    def _build(self) -> None:
        root = self.root
        root.configure(fg_color=WINDOW_BG)

        main = ctk.CTkFrame(root, fg_color=WINDOW_BG, corner_radius=0)
        main.pack(fill="both", expand=True, padx=14, pady=10)

        # ---- header -------------------------------------------------- #
        header = ctk.CTkFrame(main, fg_color="transparent", corner_radius=0)
        header.pack(fill="x", pady=(0, 10))
        self.dot_canvas = tk.Canvas(
            header, width=14, height=14, bg=WINDOW_BG, highlightthickness=0
        )
        self.dot_canvas.pack(side="left", padx=(0, 7))
        ctk.CTkLabel(
            header, text=APP_NAME, font=_font(14, bold=True), text_color=TEXT
        ).pack(side="left")
        ctk.CTkLabel(
            header, text=f"v{__version__}", font=_font(10), text_color=MUTED
        ).pack(side="left", padx=(6, 0))
        ctk.CTkButton(
            header, text="—", width=26, height=22, corner_radius=6,
            fg_color="transparent", hover_color=CARD_BORDER,
            text_color=MUTED, command=self._hide, font=_font(12, bold=True),
        ).pack(side="right")

        # ---- status card --------------------------------------------- #
        status = ctk.CTkFrame(main, corner_radius=12, fg_color=CARD_BG)
        status.pack(fill="x", pady=(0, 8))
        self.status_var = tk.StringVar(value="Starting…")
        self.status_label = ctk.CTkLabel(
            status, textvariable=self.status_var, font=_font(12, bold=True),
            text_color=TEXT, anchor="w", justify="left", wraplength=330,
        )
        self.status_label.pack(fill="x", padx=14, pady=(10, 4))
        self.level_bar = ctk.CTkProgressBar(status, height=6, corner_radius=3)
        self.level_bar.set(0)
        self.level_bar.pack(fill="x", padx=14, pady=(0, 10))

        # ---- transcript card ----------------------------------------- #
        transcript = ctk.CTkFrame(main, corner_radius=12, fg_color=CARD_BG)
        transcript.pack(fill="both", expand=True, pady=(0, 8))
        ctk.CTkLabel(
            transcript, text="Transcript", font=_font(10, bold=True),
            text_color=MUTED, anchor="w",
        ).pack(fill="x", padx=14, pady=(10, 4))
        self.history_text = ctk.CTkTextbox(
            transcript, height=170, wrap="word", font=_font(11),
            fg_color=FIELD_BG, border_color=CARD_BORDER, border_width=1,
            corner_radius=10,
        )
        self.history_text.pack(fill="both", expand=True, padx=14, pady=(0, 12))
        self.history_text.configure(state="disabled")
        try:  # colored history lines (internal Text widget tags)
            for tag, color in _TAG_COLORS.items():
                self.history_text._textbox.tag_config(tag, foreground=color)
        except Exception:
            pass

        # ---- actions -------------------------------------------------- #
        actions = ctk.CTkFrame(main, fg_color="transparent", corner_radius=0)
        actions.pack(fill="x", pady=(0, 10))
        for text, cmd, primary in (
            ("Copy last", self._copy_last, False),
            ("Copy all", self._copy_all, False),
            ("Clear", self._clear_history, False),
            ("Toggle dictation", self.app._toggle, True),
        ):
            ctk.CTkButton(
                actions, text=text, command=cmd, width=92, height=30,
                font=_font(11, bold=True),
                fg_color=ACCENT if primary else CARD_BORDER,
                hover_color=ACCENT_HOVER if primary else "#33333F",
                text_color="#FFFFFF" if primary else TEXT,
            ).pack(side="left", padx=(0, 6))

        # ---- settings -------------------------------------------------- #
        settings = ctk.CTkFrame(main, corner_radius=12, fg_color=CARD_BG)
        settings.pack(fill="x", pady=(0, 10))
        ctk.CTkLabel(
            settings, text="Settings", font=_font(10, bold=True),
            text_color=MUTED, anchor="w",
        ).pack(fill="x", padx=14, pady=(10, 6))

        grid = ctk.CTkFrame(settings, fg_color="transparent", corner_radius=0)
        grid.pack(fill="x", padx=14, pady=(0, 6))

        def combo_row(row, label, values, attr, width=88):
            ctk.CTkLabel(
                grid, text=label, font=_font(10), text_color=MUTED, anchor="w"
            ).grid(row=row, column=0, sticky="w", padx=(0, 8), pady=3)
            combo = ctk.CTkComboBox(
                grid, values=values, width=width, height=28, font=_font(10),
                dropdown_font=_font(10), state="readonly",
                command=lambda _v: self._on_setting_change(),
            )
            combo.set(getattr(self.cfg, attr))
            combo.grid(row=row, column=1, sticky="w", pady=3)
            return combo

        self.model_combo = combo_row(0, "Model", MODEL_SIZES, "model_size", 84)
        self.lang_combo = combo_row(0, "Lang", [c for c, _ in LANGUAGES], "language", 70)
        self.device_combo = combo_row(1, "Device", ["auto", "cpu", "cuda"], "device", 70)

        self.paste_var = tk.BooleanVar(value=self.cfg.auto_paste and not self.cfg.copy_only)
        ctk.CTkCheckBox(
            grid, text="Auto-paste into focused window", variable=self.paste_var,
            command=self._on_setting_change, font=_font(10), checkbox_width=18,
            checkbox_height=18,
        ).grid(row=2, column=0, columnspan=3, sticky="w", pady=3)

        self.smart_var = tk.BooleanVar(value=self.cfg.smart_punctuation)
        ctk.CTkCheckBox(
            grid, text='Smart punctuation  ("comma", "period"…)', variable=self.smart_var,
            command=self._on_setting_change, font=_font(10), checkbox_width=18,
            checkbox_height=18,
        ).grid(row=3, column=0, columnspan=3, sticky="w", pady=3)

        # hotkeys
        ctk.CTkLabel(
            settings, text="Hotkeys", font=_font(10, bold=True),
            text_color=MUTED, anchor="w",
        ).pack(fill="x", padx=14, pady=(0, 4))
        hotkeys = ctk.CTkFrame(settings, fg_color="transparent", corner_radius=0)
        hotkeys.pack(fill="x", padx=14, pady=(0, 4))
        self.hotkey_vars: dict[str, tk.StringVar] = {}
        labels = [
            ("ptt_key", "Dictate (hold)"),
            ("toggle_key", "Toggle (tap)"),
            ("command_key", "Command (hold)"),
        ]
        for i, (key, label) in enumerate(labels):
            ctk.CTkLabel(
                hotkeys, text=label, font=_font(10), text_color=MUTED, anchor="w",
            ).grid(row=i, column=0, sticky="w", padx=(0, 8), pady=2)
            var = tk.StringVar(value=getattr(self.cfg, key))
            var.trace_add("write", self._on_setting_change)
            self.hotkey_vars[key] = var
            ctk.CTkEntry(
                hotkeys, textvariable=var, width=160, height=26, font=_font(10),
            ).grid(row=i, column=1, sticky="w", pady=2)

        # ---- footer ----------------------------------------------------- #
        footer = ctk.CTkFrame(main, fg_color="transparent", corner_radius=0)
        footer.pack(fill="x")
        ctk.CTkLabel(
            footer, text="100% local — audio never leaves this machine.",
            font=_font(10), text_color=MUTED,
        ).pack(side="left")
        ctk.CTkButton(
            footer, text="Cancel", width=72, height=28, font=_font(10),
            fg_color=CARD_BORDER, hover_color="#33333F", text_color=TEXT,
            command=self.app.cancel_recording,
        ).pack(side="right", padx=(6, 0))
        ctk.CTkButton(
            footer, text="Quit", width=72, height=28, font=_font(10),
            fg_color="#B3261E", hover_color="#8F1F18",
            command=self._quit,
        ).pack(side="right")

        self._draw_dot()
        self.root.update_idletasks()
        self._center()

    def _center(self) -> None:
        self.root.update_idletasks()
        w, h = self.root.winfo_width(), self.root.winfo_height()
        x = (self.root.winfo_screenwidth() - w) // 2
        y = (self.root.winfo_screenheight() - h) // 3
        self.root.geometry(f"+{max(0, x)}+{max(0, y)}")

    # ------------------------------------------------------------------ #
    # Status dot + level meter animation
    # ------------------------------------------------------------------ #

    def _draw_dot(self, radius: int = 5) -> None:
        c = self.dot_canvas
        c.delete("all")
        color = _STATUS_COLORS.get(self._state, MUTED)
        cx, cy = 7, 7
        if self._state in ("recording_ptt", "recording_toggle"):
            # soft halo pulse while listening
            halo = radius + 2 + int(1.5 * (0.5 + 0.5 * math.sin(self._pulse_t)))
            c.create_oval(
                cx - halo, cy - halo, cx + halo, cy + halo,
                fill=color, stipple="gray50", outline="",
            )
        c.create_oval(cx - radius, cy - radius, cx + radius, cy + radius, fill=color, outline="")

    def _tick_pulse(self) -> None:
        self._pulse_t += 0.35
        if self._state in ("recording_ptt", "recording_toggle"):
            self._draw_dot()
        self.root.after(90, self._tick_pulse)

    def _tick_level(self) -> None:
        """Poll the recorder's RMS level into the meter (smoothed)."""
        raw = getattr(self.app.recorder, "last_level", 0.0)
        target = scale_level(raw)
        # ease toward target
        self._bar_level += (target - self._bar_level) * 0.45
        if self._bar_level < 0.01:
            self._bar_level = 0.0
        self.level_bar.set(self._bar_level)
        self.root.after(50, self._tick_level)

    # ------------------------------------------------------------------ #
    # Event pump (runs on tk mainloop thread)
    # ------------------------------------------------------------------ #

    def _wire_app_callbacks(self) -> None:
        self.app.on_state = lambda s: self._events.put(("state", s))
        self.app.on_status = lambda s: self._events.put(("status", s))
        self.app.on_transcript = lambda t: self._events.put(("transcript", t))
        self.app.on_history = lambda h: self._events.put(("history", h))
        self.app.on_error = lambda e: self._events.put(("error", e))

    def _drain_events(self) -> None:
        try:
            while True:
                kind, payload = self._events.get_nowait()
                if kind == "state":
                    self._state = payload
                    self._draw_dot()
                elif kind == "status":
                    self.status_var.set(payload)
                elif kind == "transcript":
                    self._append(f"▶ {payload}", "dictation")
                elif kind == "history":
                    if payload.kind == "command":
                        self._append(f"⚡ {payload.text}", "command")
                    elif payload.kind == "error":
                        self._append(f"✖ {payload.text}", "error")
                    elif payload.kind == "dictation":
                        self._append(f"▶ {payload.text}", "dictation")
                elif kind == "error":
                    self._append(f"✖ {payload}", "error")
        except queue.Empty:
            pass
        self.root.after(60, self._drain_events)

    def _append(self, line: str, tag: str = "dictation") -> None:
        self.history_text.configure(state="normal")
        self.history_text.insert("end", line + "\n", tag)
        self.history_text.see("end")
        self.history_text.configure(state="disabled")

    # ------------------------------------------------------------------ #

    def _on_setting_change(self, *_args) -> None:
        try:
            self.cfg.model_size = self.model_combo.get()
            self.cfg.language = self.lang_combo.get()
            self.cfg.device = self.device_combo.get()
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

    def _quit(self) -> None:
        try:
            self.app.stop()
        finally:
            self.root.destroy()

    # ------------------------------------------------------------------ #

    def run(self) -> None:
        self.root.mainloop()
