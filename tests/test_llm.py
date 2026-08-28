from __future__ import annotations

import json
from unittest.mock import MagicMock, patch

import pytest

from amnesia.core.config import Settings
from amnesia.core.exceptions import ExtractionError
from amnesia.core.llm.base import ExtractionContext
from amnesia.core.llm.factory import OPENROUTER_BASE_URL, get_llm_provider
from amnesia.core.llm.openai_compatible_provider import OpenAICompatibleProvider
from amnesia.core.llm.prompts import SYSTEM_PROMPT, build_user_prompt


def _settings() -> Settings:
    return Settings(
        openrouter_api_key="test-key",
        openrouter_model="meta-llama/llama-3.1-8b-instruct:free",
    )


def test_factory_returns_openrouter() -> None:
    s = _settings()
    with patch("amnesia.core.llm.factory.get_settings", return_value=s):
        provider = get_llm_provider(provider="openrouter")
        assert isinstance(provider, OpenAICompatibleProvider)
        assert provider._client.base_url.host == "openrouter.ai"
        assert provider._model == s.openrouter_model


def test_factory_rejects_other_providers() -> None:
    s = _settings()
    with patch("amnesia.core.llm.factory.get_settings", return_value=s):
        with pytest.raises(ExtractionError, match="only openrouter"):
            get_llm_provider(provider="openai")
        with pytest.raises(ExtractionError, match="only openrouter"):
            get_llm_provider(provider="anthropic")
        with pytest.raises(ExtractionError, match="only openrouter"):
            get_llm_provider(provider="ollama")
        with pytest.raises(ExtractionError, match="only openrouter"):
            get_llm_provider(provider="llamacpp")


def test_factory_defaults_to_openrouter_when_none() -> None:
    s = _settings()
    with patch("amnesia.core.llm.factory.get_settings", return_value=s):
        provider = get_llm_provider(provider=None)
        assert isinstance(provider, OpenAICompatibleProvider)


def test_factory_uses_per_acta_model() -> None:
    s = _settings()
    with patch("amnesia.core.llm.factory.get_settings", return_value=s):
        provider = get_llm_provider(provider="openrouter", model="custom-model")
        assert provider._model == "custom-model"


def test_openrouter_base_url_constant() -> None:
    assert OPENROUTER_BASE_URL == "https://openrouter.ai/api/v1"


def test_system_prompt_is_spanish_json_only() -> None:
    assert "EXCLUSIVAMENTE" in SYSTEM_PROMPT
    assert "JSON" in SYSTEM_PROMPT
    assert "español" in SYSTEM_PROMPT.lower() or "espa" in SYSTEM_PROMPT.lower()


def test_build_user_prompt_no_provisto() -> None:
    ctx = ExtractionContext(
        transcript="hola mundo",
        organization="GIIA",
        cell_name="ACTA",
        manual_attendees=[],
        manual_secretary="",
        manual_moderator="",
    )
    prompt = build_user_prompt(ctx)
    assert "(no provisto)" in prompt
    assert "GIIA" in prompt
    assert "hola mundo" in prompt


def test_provider_extract_acta_data_success() -> None:
    s = Settings(openrouter_api_key="k", openrouter_model="m")
    with patch("amnesia.core.llm.openai_compatible_provider.get_settings", return_value=s):
        provider = OpenAICompatibleProvider(base_url=OPENROUTER_BASE_URL, api_key="k", model="m")
        fake_resp = MagicMock()
        fake_resp.choices = [
            MagicMock(
                message=MagicMock(
                    content=json.dumps(
                        {
                            "temas_tratados": [{"titulo": "T", "descripcion": "D"}],
                            "tareas": [{"descripcion": "Do"}],
                            "acuerdos": [{"titulo": "A", "descripcion": "D"}],
                            "secretario_detectado": None,
                            "moderador_detectado": None,
                            "asistentes_detectados": ["Alice"],
                        }
                    )
                )
            )
        ]
        provider._client.chat.completions.create = MagicMock(return_value=fake_resp)
        ctx = ExtractionContext(
            transcript="transcript text",
            organization="GIIA",
            cell_name="ACTA",
            manual_attendees=[],
            manual_secretary="",
            manual_moderator="",
        )
        acta = provider.extract_acta_data(ctx)
        assert len(acta.temas_tratados) == 1
        assert acta.temas_tratados[0].titulo == "T"
        # Verify response_format json_object was used
        call_kwargs = provider._client.chat.completions.create.call_args.kwargs
        assert call_kwargs["response_format"] == {"type": "json_object"}
        assert call_kwargs["model"] == "m"


def test_provider_raises_on_invalid_json() -> None:
    s = Settings(openrouter_api_key="k", openrouter_model="m")
    with patch("amnesia.core.llm.openai_compatible_provider.get_settings", return_value=s):
        provider = OpenAICompatibleProvider(base_url=OPENROUTER_BASE_URL, api_key="k", model="m")
        fake_resp = MagicMock()
        fake_resp.choices = [MagicMock(message=MagicMock(content="not json"))]
        provider._client.chat.completions.create = MagicMock(return_value=fake_resp)
        ctx = ExtractionContext(
            transcript="x",
            organization="GIIA",
            cell_name="ACTA",
            manual_attendees=[],
            manual_secretary="",
            manual_moderator="",
        )
        with pytest.raises(ExtractionError, match="invalid JSON"):
            provider.extract_acta_data(ctx)


def test_provider_requires_api_key() -> None:
    s = Settings(openrouter_api_key="", openrouter_model="m")
    with (
        patch("amnesia.core.llm.openai_compatible_provider.get_settings", return_value=s),
        pytest.raises(ExtractionError, match="API_KEY"),
    ):
        OpenAICompatibleProvider(base_url=OPENROUTER_BASE_URL, api_key="", model="m")
