from __future__ import annotations

import logging
import os
from functools import lru_cache
from pathlib import Path

from faster_whisper import WhisperModel

from amnesia.core.config import get_settings
from amnesia.core.exceptions import TranscriptionError
from amnesia.core.transcription.base import Transcript, TranscriptionEngine, TranscriptSegment

logger = logging.getLogger(__name__)


class FasterWhisperEngine(TranscriptionEngine):
    name = "faster_whisper"

    def __init__(self) -> None:
        settings = get_settings()
        device = "auto" if settings.whisper_device == "auto" else settings.whisper_device
        num_workers = settings.effective_whisper_num_workers
        cpu_threads = settings.effective_whisper_cpu_threads
        cores = os.cpu_count() or 1
        logger.info(
            "Loading faster-whisper model=%s device=%s compute_type=%s "
            "num_workers=%d cpu_threads=%d (cores=%d workers=%d)",
            settings.whisper_model,
            device,
            settings.whisper_compute_type,
            num_workers,
            cpu_threads,
            cores,
            settings.transcription_workers,
        )
        self._model = WhisperModel(
            settings.whisper_model,
            device=device,
            compute_type=settings.whisper_compute_type,
            num_workers=num_workers,
            cpu_threads=cpu_threads,
        )
        self._language = settings.whisper_language

    def transcribe(self, audio_path: Path, language: str | None = None) -> Transcript:
        try:
            lang = language or self._language
            segments_iter, info = self._model.transcribe(
                str(audio_path),
                language=lang,
                beam_size=5,
                vad_filter=True,
            )
            segments = [
                TranscriptSegment(start=float(s.start), end=float(s.end), text=s.text.strip())
                for s in segments_iter
            ]
            text = " ".join(s.text for s in segments).strip()
            logger.info(
                "Whisper done lang=%s segments=%d chars=%d",
                info.language,
                len(segments),
                len(text),
            )
            return Transcript(
                language=info.language,
                text=text,
                segments=segments,
                engine=self.name,
            )
        except Exception as e:
            raise TranscriptionError(f"faster-whisper failed: {e}") from e


@lru_cache(maxsize=1)
def get_faster_whisper_engine() -> FasterWhisperEngine:
    return FasterWhisperEngine()


def reset_faster_whisper_engine() -> None:
    get_faster_whisper_engine.cache_clear()
