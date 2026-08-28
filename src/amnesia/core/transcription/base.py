from __future__ import annotations

from abc import ABC, abstractmethod
from pathlib import Path

from pydantic import BaseModel, Field


class TranscriptSegment(BaseModel):
    start: float
    end: float
    text: str


class Transcript(BaseModel):
    language: str
    text: str
    segments: list[TranscriptSegment] = Field(default_factory=list)
    engine: str


class TranscriptionEngine(ABC):
    name: str = "base"

    @abstractmethod
    def transcribe(self, audio_path: Path, language: str | None = None) -> Transcript: ...
