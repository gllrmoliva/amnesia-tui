from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass

from amnesia.core.schemas import ActaData


@dataclass
class ExtractionContext:
    transcript: str
    organization: str
    cell_name: str
    manual_attendees: list[str]
    manual_secretary: str
    manual_moderator: str


class LLMProvider(ABC):
    name: str = "base"

    @abstractmethod
    def extract_acta_data(self, ctx: ExtractionContext) -> ActaData: ...
