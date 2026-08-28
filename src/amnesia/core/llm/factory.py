from __future__ import annotations

from amnesia.core.config import get_settings
from amnesia.core.exceptions import ExtractionError
from amnesia.core.llm.base import LLMProvider
from amnesia.core.llm.openai_compatible_provider import OpenAICompatibleProvider

OPENROUTER_BASE_URL = "https://openrouter.ai/api/v1"


def get_llm_provider(provider: str | None = None, model: str | None = None) -> LLMProvider:
    settings = get_settings()
    chosen = provider or "openrouter"
    if chosen != "openrouter":
        raise ExtractionError(f"Unknown LLM provider: {chosen} (only openrouter supported)")
    return OpenAICompatibleProvider(
        base_url=OPENROUTER_BASE_URL,
        api_key=settings.openrouter_api_key,
        model=model or settings.openrouter_model,
    )
