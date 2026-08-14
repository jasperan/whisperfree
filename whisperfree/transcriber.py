"""Transcription: lazy faster-whisper wrapper.

The model is downloaded from Hugging Face on first use and cached locally.
Everything stays on-device — no audio is ever sent anywhere.
"""

from __future__ import annotations

import logging
import threading
from typing import Callable, Optional

import numpy as np

from .config import Config

log = logging.getLogger(__name__)

try:
    from faster_whisper import WhisperModel, decode_audio
except Exception as exc:  # pragma: no cover - import guard
    WhisperModel = None
    decode_audio = None
    log.warning("faster-whisper unavailable: %s", exc)


class Transcriber:
    """Thread-safe lazy Whisper wrapper."""

    def __init__(self, cfg: Config):
        self._cfg = cfg
        self._model: Optional[WhisperModel] = None
        self._lock = threading.Lock()
        self._loading = False

    @property
    def model_size(self) -> str:
        return self._cfg.model_size

    @property
    def is_loaded(self) -> bool:
        return self._model is not None

    def load(self, progress: Optional[Callable[[str], None]] = None) -> None:
        """Load the model if not already loaded (blocks; safe to call once)."""
        if self._model is not None:
            return
        with self._lock:
            if self._model is not None:
                return
            if WhisperModel is None:
                raise RuntimeError(
                    "faster-whisper is not installed. Run: pip install faster-whisper"
                )
            self._loading = True
            try:
                cfg = self._cfg
                device = cfg.device
                if device == "auto":
                    device = "cuda" if self._cuda_available() else "cpu"
                compute = cfg.compute_type
                if device == "cuda" and compute == "int8":
                    compute = "float16"
                if progress:
                    progress(
                        f"Loading {cfg.model_size} model "
                        f"({device}/{compute}) — first run downloads it…"
                    )
                log.info(
                    "Loading faster-whisper %s on %s (%s)", cfg.model_size, device, compute
                )
                kwargs = dict(device=device, compute_type=compute)
                if cfg.cpu_threads and cfg.cpu_threads > 0:
                    kwargs["cpu_threads"] = cfg.cpu_threads
                try:
                    self._model = WhisperModel(cfg.model_size, **kwargs)
                    if device != "cpu":
                        # Probe with a tiny inference: some CUDA setups load
                        # fine but fail at runtime (missing libcublas etc.)
                        probe = np.zeros(int(0.3 * cfg.sample_rate), dtype=np.float32)
                        for _ in self._model.transcribe(
                            probe, beam_size=1, vad_filter=False
                        ):
                            pass
                except Exception as exc:
                    if device != "cpu":
                        log.warning(
                            "%s load on %s failed (%s); falling back to CPU",
                            cfg.model_size, device, exc,
                        )
                        self._model = WhisperModel(
                            cfg.model_size, device="cpu", compute_type="int8"
                        )
                    else:
                        raise
                if progress:
                    progress("Model ready.")
            finally:
                self._loading = False

    @staticmethod
    def _cuda_available() -> bool:
        try:
            import ctranslate2

            return ctranslate2.get_cuda_device_count() > 0
        except Exception:
            return False

    def transcribe(
        self,
        audio: np.ndarray | str,
        vad_filter: bool = True,
    ) -> str:
        """Transcribe float32 mono 16 kHz audio (or a path to a media file)."""
        self.load()
        segments, _info = self._model.transcribe(
            audio,
            language=None if self._cfg.language == "auto" else self._cfg.language,
            vad_filter=vad_filter,
            vad_parameters=dict(
                threshold=self._cfg.vad_threshold,
                min_silence_duration_ms=min(self._cfg.silence_after_ms, 900),
            ),
            beam_size=1,
        )
        return "".join(seg.text for seg in segments).strip()

    @staticmethod
    def load_audio(path: str) -> np.ndarray:
        """Decode any audio/video file to float32 mono 16 kHz."""
        return decode_audio(path)
