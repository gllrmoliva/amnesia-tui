from __future__ import annotations

import json
import logging

from openai import OpenAI

from amnesia.core.config import get_settings
from amnesia.core.exceptions import ExtractionError
from amnesia.core.llm.base import ExtractionContext, LLMProvider
from amnesia.core.llm.prompts import SYSTEM_PROMPT, build_user_prompt
from amnesia.core.schemas import ActaData

logger = logging.getLogger(__name__)


class OpenAICompatibleProvider(LLMProvider):
    name = "openai_compatible"

    def __init__(self, base_url: str, api_key: str, model: str) -> None:
        if not base_url:
            raise ExtractionError(
                "OPENAI_COMPATIBLE_BASE_URL is required for the openai_compatible LLM provider"
            )
        if not api_key:
            raise ExtractionError(
                "OPENAI_COMPATIBLE_API_KEY is required for the openai_compatible LLM provider"
            )
        if not model:
            raise ExtractionError(
                "OPENAI_COMPATIBLE_MODEL (or openrouter_model) is required for the "
                "openai_compatible LLM provider"
            )
        settings = get_settings()
        self._client = OpenAI(base_url=base_url, api_key=api_key)
        self._model = model
        self._temperature = settings.llm_temperature
        self._max_tokens = settings.llm_max_tokens

    def extract_acta_data(self, ctx: ExtractionContext) -> ActaData:
        try:
            resp = self._client.chat.completions.create(
                model=self._model,
                temperature=self._temperature,
                max_tokens=self._max_tokens,
                messages=[
                    {"role": "system", "content": SYSTEM_PROMPT},
                    {"role": "user", "content": build_user_prompt(ctx)},
                ],
                response_format={"type": "json_object"},
            )
            content = resp.choices[0].message.content or "{}"
            data = json.loads(content)
            acta = ActaData.model_validate(data)
            logger.info(
                "LLM extraction ok (%s/%s): %d temas, %d tareas, %d acuerdos",
                self.name,
                self._model,
                len(acta.temas_tratados),
                len(acta.tareas),
                len(acta.acuerdos),
            )
            return acta
        except json.JSONDecodeError as e:
            logger.exception(
                "LLM returned invalid JSON (model=%s): %s",
                self._model,
                content if "content" in locals() else "",
            )
            raise ExtractionError(f"LLM returned invalid JSON: {e}") from e
        except Exception as e:
            logger.exception("openai_compatible provider failed (model=%s)", self._model)
            raise ExtractionError(f"openai_compatible provider failed: {e}") from e
