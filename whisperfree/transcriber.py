"""Transcription: lazy wrapper over two local engines.

- "whisper":  faster-whisper (CTranslate2)
- "parakeet": NVIDIA Parakeet TDT via onnx-asr (ONNX Runtime, no torch)

The model is downloaded from Hugging Face on first use and cached locally.
Everything stays on-device — no audio is ever sent anywhere.
"""

from __future__ import annotations

import logging
import threading
from typing import Callable, Optional

import numpy as np

from .config import MODELS, Config, ModelSpec

log = logging.getLogger(__name__)

try:
    from faster_whisper import WhisperModel, decode_audio
except Exception as exc:  # pragma: no cover - import guard
    WhisperModel = None
    decode_audio = None
    log.warning("faster-whisper unavailable: %s", exc)


try:
    import onnx_asr
except Exception as exc:  # pragma: no cover - import guard
    onnx_asr = None
    log.warning("onnx-asr unavailable: %s", exc)

# Parakeet handles roughly 20-30 s per call; longer audio is VAD-segmented.
_PARAKEET_MAX_SECONDS = 20


class Transcriber:
    """Thread-safe lazy ASR wrapper; the engine is chosen by the model spec."""

    def __init__(self, cfg: Config):
        self._cfg = cfg
        # Snapshot: the UI mutates cfg in place, so compare against what this
        # instance was built for to detect a model change.
        self._model_id = cfg.model_size
        self._model = None
        self._vad = None  # parakeet only: Silero VAD for long audio / vad_filter
        self._lock = threading.Lock()
        self._loading = False

    @property
    def model_size(self) -> str:
        return self._model_id

    @property
    def is_loaded(self) -> bool:
        return self._model is not None

    @property
    def _spec(self) -> ModelSpec:
        return MODELS[self._model_id]

    def _check_language(self) -> None:
        spec, lang = self._spec, self._cfg.language
        if lang == "auto" or spec.languages is None or lang in spec.languages:
            return
        raise RuntimeError(
            f"Model '{spec.id}' does not support language '{lang}'. "
            "Choose 'large-v3-turbo' (99 languages) or set the language to 'auto'."
        )

    def load(self, progress: Optional[Callable[[str], None]] = None) -> None:
        """Load the model if not already loaded (blocks; safe to call once)."""
        self._check_language()
        if self._model is not None:
            return
        with self._lock:
            if self._model is not None:
                return
            self._loading = True
            try:
                if self._spec.engine == "parakeet":
                    self._load_parakeet(progress)
                else:
                    self._load_whisper(progress)
                if progress:
                    progress("Model ready.")
            finally:
                self._loading = False

    def _load_whisper(self, progress) -> None:
        if WhisperModel is None:
            raise RuntimeError(
                "faster-whisper is not installed. Run: pip install faster-whisper"
            )
        cfg, spec = self._cfg, self._spec
        device = cfg.device
        if device == "auto":
            device = "cuda" if self._cuda_available() else "cpu"
        compute = cfg.compute_type
        if device == "cuda" and compute == "int8":
            compute = "float16"
        if progress:
            progress(
                f"Loading {spec.id} (faster-whisper, {device}/{compute}) "
                f"— first run downloads ~{spec.download_mb} MB…"
            )
        log.info("Loading faster-whisper %s on %s (%s)", spec.id, device, compute)
        kwargs = dict(device=device, compute_type=compute)
        if cfg.cpu_threads and cfg.cpu_threads > 0:
            kwargs["cpu_threads"] = cfg.cpu_threads
        try:
            self._model = WhisperModel(spec.repo, **kwargs)
            if device != "cpu":
                # Probe with a tiny inference: some CUDA setups load
                # fine but fail at runtime (missing libcublas etc.)
                probe = np.zeros(int(0.3 * cfg.sample_rate), dtype=np.float32)
                for _ in self._model.transcribe(probe, beam_size=1, vad_filter=False):
                    pass
        except Exception as exc:
            if device != "cpu":
                log.warning(
                    "%s load on %s failed (%s); falling back to CPU", spec.id, device, exc
                )
                self._model = WhisperModel(spec.repo, device="cpu", compute_type="int8")
            else:
                raise

    def _load_parakeet(self, progress) -> None:
        if onnx_asr is None:
            raise RuntimeError(
                "onnx-asr is not installed. Run: pip install 'onnx-asr[cpu,hub]'"
            )
        import onnxruntime as ort

        cfg, spec = self._cfg, self._spec
        has_cuda = "CUDAExecutionProvider" in ort.get_available_providers()
        use_cuda = cfg.device != "cpu" and has_cuda
        if cfg.device == "cuda" and not has_cuda:
            log.warning(
                "CUDA requested but onnxruntime has no CUDAExecutionProvider; using CPU"
            )
        opts = ort.SessionOptions()
        if cfg.cpu_threads and cfg.cpu_threads > 0:
            opts.intra_op_num_threads = cfg.cpu_threads

        def load(cuda: bool):
            providers = ["CUDAExecutionProvider", "CPUExecutionProvider"] if cuda else ["CPUExecutionProvider"]
            return (
                onnx_asr.load_model(
                    spec.repo, quantization=None if cuda else "int8",
                    sess_options=opts, providers=providers,
                ),
                onnx_asr.load_vad("silero", sess_options=opts, providers=["CPUExecutionProvider"]),
            )

        if progress:
            progress(
                f"Loading {spec.id} (onnx-asr, {'cuda' if use_cuda else 'cpu'}) "
                f"— first run downloads ~{spec.download_mb} MB…"
            )
        log.info("Loading onnx-asr %s (cuda=%s)", spec.id, use_cuda)
        try:
            self._model, self._vad = load(use_cuda)
        except Exception as exc:
            if not use_cuda:
                raise
            log.warning("%s load on CUDA failed (%s); falling back to CPU", spec.id, exc)
            self._model, self._vad = load(False)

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
        if self._spec.engine == "parakeet":
            return self._transcribe_parakeet(audio, vad_filter)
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

    def _transcribe_parakeet(self, audio: np.ndarray | str, vad_filter: bool) -> str:
        cfg = self._cfg
        if isinstance(audio, str):
            audio = self.load_audio(audio)
        audio = np.asarray(audio, dtype=np.float32)
        if len(audio) > _PARAKEET_MAX_SECONDS * cfg.sample_rate:
            vad_filter = True
        if not vad_filter:
            return self._model.recognize(audio, sample_rate=cfg.sample_rate).strip()
        segments = self._model.with_vad(
            self._vad,
            threshold=cfg.vad_threshold,
            min_speech_duration_ms=cfg.min_speech_ms,
            min_silence_duration_ms=min(cfg.silence_after_ms, 900),
            max_speech_duration_s=_PARAKEET_MAX_SECONDS,
        ).recognize(audio, sample_rate=cfg.sample_rate)
        return " ".join(t for t in (seg.text.strip() for seg in segments) if t)

    @staticmethod
    def load_audio(path: str) -> np.ndarray:
        """Decode any audio/video file to float32 mono 16 kHz."""
        if decode_audio is None:
            raise RuntimeError(
                "faster-whisper is not installed (needed to decode audio). "
                "Run: pip install faster-whisper"
            )
        return decode_audio(path)
