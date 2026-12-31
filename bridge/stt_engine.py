"""Optional local English speech recognizer."""
from __future__ import annotations

import asyncio
import logging
import time
from typing import Optional

logger = logging.getLogger("signal-voice.stt")


class SttEngine:
    def __init__(self, model: str = "large-v3", language: str = "en",
                 device: str = "cuda", compute_type: str = "float16",
                 beam_size: int = 3, vad_filter: bool = True):
        self.model_name = model
        self.language = language
        self.device = device
        self.compute_type = compute_type
        self.beam_size = beam_size
        self.vad_filter = vad_filter
        self._model = None
        self._lock = asyncio.Lock()
        self.total_calls = 0
        self.total_ms = 0.0

    def _load(self):
        from faster_whisper import WhisperModel
        logger.info('loading STT model')
        t0 = time.monotonic()
        self._model = WhisperModel(self.model_name, device=self.device, local_files_only=True,
                                   compute_type=self.compute_type)
        logger.info("Recognizer ready in %.1fs", time.monotonic() - t0)

    async def warmup(self) -> None:
        async with self._lock:
            if self._model is None:
                await asyncio.to_thread(self._load)

    async def transcribe(self, pcm_16k: bytes, sample_rate: int = 16000) -> Optional[str]:
        """Transcribe int16 mono PCM. Returns text or None if empty/silence."""
        if self._model is None:
            await self.warmup()
        async with self._lock:
            return await asyncio.to_thread(self._transcribe_sync, pcm_16k, sample_rate)

    def _transcribe_sync(self, pcm_16k: bytes, sample_rate: int) -> Optional[str]:
        import numpy as np
        audio = np.frombuffer(pcm_16k, dtype=np.int16).astype(np.float32) / 32768.0
        if sample_rate != 16000:
            # Simple linear resample; PipeWire normally hands us 16k already.
            n_target = int(len(audio) * 16000 / sample_rate)
            idx = np.linspace(0, len(audio) - 1, n_target)
            audio = np.interp(idx, np.arange(len(audio)), audio).astype(np.float32)
        if len(audio) < 2560:  # 160 ms at the resampled 16 kHz rate
            return None
        # Include the endpoint's lead and tail. A one-second command was
        # 1.3-1.7 s here, and went through a second speech detector.
        short = len(audio) <= 40000
        options = {"temperature": 0.0} if short else {}
        if short:
            # Capture already required sustained speech. Give Whisper context
            # at both edges and avoid losing a brief word to a second VAD.
            if np.std(audio) < 0.002:
                return None
            audio = np.pad(audio, (3200, 4800))
        t0 = time.monotonic()
        segments, info = self._model.transcribe(
            audio, language=self.language, beam_size=self.beam_size,
            vad_filter=self.vad_filter and not short, condition_on_previous_text=False,
            no_speech_threshold=0.6, **options)
        text = " ".join(seg.text.strip() for seg in segments
                        if not short or (seg.no_speech_prob < 0.6 and seg.avg_logprob > -1.0)).strip()
        elapsed_ms = (time.monotonic() - t0) * 1000
        self.total_calls += 1
        self.total_ms += elapsed_ms
        logger.info('Voice adapter event')
        return text or None

    @property
    def busy(self) -> bool:
        return self._lock.locked()

    @property
    def avg_ms(self) -> float:
        return self.total_ms / self.total_calls if self.total_calls else 0.0
