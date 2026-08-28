from __future__ import annotations

import os
from pathlib import Path

from amnesia.core.config import Settings, get_settings


def test_defaults_are_base_and_es(monkeypatch, tmp_path: Path) -> None:
    # Ensure no amnesia.toml interferes (repo root has deepseek model)
    monkeypatch.chdir(tmp_path)
    get_settings.cache_clear()
    # Patch repo-level default toml to non-existent to test pure defaults
    import amnesia.core.config as cfg_mod

    monkeypatch.setattr(cfg_mod, "_DEFAULT_TOML", tmp_path / "nope.toml")
    try:
        s = Settings(_env_file=None)
        assert s.whisper_model == "base"
        assert s.whisper_language == "es"
        assert s.whisper_device == "auto"
        assert s.whisper_compute_type == "int8"
        assert s.organization == "GIIA"
        assert s.page_size == "letter"
        assert s.department == "Célula de Capacitación"
        assert s.openrouter_model == "meta-llama/llama-3.1-8b-instruct:free"
    finally:
        get_settings.cache_clear()


def test_effective_threads_auto() -> None:
    cores = os.cpu_count() or 1
    s = Settings(transcription_workers=2, whisper_cpu_threads=None)
    assert s.effective_whisper_cpu_threads == max(1, (cores - 1) // 2)
    assert s.effective_ffmpeg_threads == s.effective_whisper_cpu_threads


def test_explicit_cpu_threads_override() -> None:
    s = Settings(transcription_workers=2, whisper_cpu_threads=4)
    assert s.effective_whisper_cpu_threads == 4


def test_toml_loading_local(monkeypatch, tmp_path: Path) -> None:
    # Create a toml in cwd
    toml_content = """
openrouter_api_key = "toml-key"
openrouter_model = "toml-model"
whisper_model = "small"
whisper_language = "en"
organization = "GIIA"
department = "Célula de Infraestructura"
page_size = "a4"
"""
    toml_path = tmp_path / "amnesia.toml"
    toml_path.write_text(toml_content)
    monkeypatch.chdir(tmp_path)
    get_settings.cache_clear()
    try:
        s = Settings()
        # TOML should be loaded via custom source
        assert s.openrouter_api_key == "toml-key"
        assert s.openrouter_model == "toml-model"
        assert s.whisper_model == "small"
        assert s.whisper_language == "en"
        assert s.department == "Célula de Infraestructura"
        assert s.page_size == "a4"
    finally:
        get_settings.cache_clear()


def test_env_overrides_toml(monkeypatch, tmp_path: Path) -> None:
    toml_content = 'openrouter_api_key = "toml-key"\n'
    (tmp_path / "amnesia.toml").write_text(toml_content)
    monkeypatch.chdir(tmp_path)
    monkeypatch.setenv("OPENROUTER_API_KEY", "env-key")
    get_settings.cache_clear()
    try:
        s = Settings()
        assert s.openrouter_api_key == "env-key"
    finally:
        get_settings.cache_clear()
        monkeypatch.delenv("OPENROUTER_API_KEY", raising=False)
