from __future__ import annotations

import os
import tomllib
from functools import lru_cache
from pathlib import Path
from typing import Any, Literal

from pydantic_settings import BaseSettings, SettingsConfigDict

# Repo root for default amnesia.toml (two levels up from this file: src/amnesia/core/config.py -> src/amnesia -> src -> root)
_DEFAULT_TOML = Path(__file__).resolve().parents[3] / "amnesia.toml"


def _load_toml_dict(path: Path) -> dict[str, Any]:
    if not path.exists():
        return {}
    try:
        return tomllib.loads(path.read_text(encoding="utf-8"))
    except Exception:
        return {}


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=None,
        env_file_encoding="utf-8",
        case_sensitive=False,
        extra="ignore",
    )

    app_name: str = "AmnesIA"
    log_level: str = "INFO"

    # OpenRouter (only provider)
    openrouter_api_key: str = ""
    openrouter_model: str = "meta-llama/llama-3.1-8b-instruct:free"

    # Whisper — CLI defaults base+es, overridable
    whisper_model: str = "base"
    whisper_language: str = "es"
    whisper_device: Literal["auto", "cpu", "cuda"] = "auto"
    whisper_compute_type: str = "int8"
    whisper_cpu_threads: int | None = None
    whisper_num_workers: int | None = None
    transcription_workers: int = 2

    # Acta metadata
    organization: str = "GIIA"
    department: str = "Célula de Capacitación"
    page_size: Literal["a4", "letter", "oficio"] = "letter"

    # Output / history
    default_output_dir: str = "./output"
    history_dir: str | None = None

    # LLM tuning
    llm_temperature: float = 0.2
    llm_max_tokens: int = 4000

    pdf_base_url: str = "http://localhost:8000"

    @property
    def effective_whisper_num_workers(self) -> int:
        if self.whisper_num_workers is not None and self.whisper_num_workers > 0:
            return self.whisper_num_workers
        return self.transcription_workers

    @property
    def effective_whisper_cpu_threads(self) -> int:
        if self.whisper_cpu_threads is not None and self.whisper_cpu_threads > 0:
            return self.whisper_cpu_threads
        cores = os.cpu_count() or 1
        return max(1, (cores - 1) // max(1, self.transcription_workers))

    @property
    def effective_ffmpeg_threads(self) -> int:
        return self.effective_whisper_cpu_threads

    @property
    def effective_history_dir(self) -> Path:
        if self.history_dir:
            p = Path(self.history_dir).expanduser()
            if not p.is_absolute():
                p = (Path.cwd() / p).resolve()
            return p
        # XDG_DATA_HOME or ~/.local/share
        xdg = os.environ.get("XDG_DATA_HOME")
        base = Path(xdg).expanduser() if xdg else Path.home() / ".local" / "share"
        return base / "amnesia" / "runs"

    @property
    def effective_default_output_dir(self) -> Path:
        p = Path(self.default_output_dir).expanduser()
        if not p.is_absolute():
            p = (Path.cwd() / p).resolve()
        return p

    @classmethod
    def settings_customise_sources(
        cls,
        settings_cls,
        init_settings,
        env_settings,
        dotenv_settings,
        file_secret_settings,
    ):
        # Insert TOML source between env and dotenv: priority init > env > toml > dotenv > secrets
        # We implement a simple TOML source that reads amnesia.toml from CWD and repo root.
        def toml_settings() -> dict[str, Any]:
            # Highest priority within toml: CWD amnesia.toml wins over repo root
            data: dict[str, Any] = {}
            # repo root file first (lower priority)
            data.update(_load_toml_dict(_DEFAULT_TOML))
            # CWD file overrides
            cwd_toml = Path.cwd() / "amnesia.toml"
            if cwd_toml.resolve() != _DEFAULT_TOML.resolve():
                data.update(_load_toml_dict(cwd_toml))
            return data

        return (init_settings, env_settings, toml_settings, dotenv_settings, file_secret_settings)


def _toml_escape(s: str) -> str:
    return s.replace("\\", "\\\\").replace('"', '\\"')


def save_settings(path: Path, settings: Settings) -> None:
    """Write Settings to TOML file."""
    lines = ["# Amnesia CLI config — generated"]
    lines.append(f'openrouter_api_key = "{_toml_escape(settings.openrouter_api_key)}"')
    lines.append(f'openrouter_model = "{_toml_escape(settings.openrouter_model)}"')
    lines.append(f'whisper_model = "{_toml_escape(settings.whisper_model)}"')
    lines.append(f'whisper_language = "{_toml_escape(settings.whisper_language)}"')
    lines.append(f'whisper_device = "{_toml_escape(settings.whisper_device)}"')
    lines.append(f'whisper_compute_type = "{_toml_escape(settings.whisper_compute_type)}"')
    lines.append(f'organization = "{_toml_escape(settings.organization)}"')
    lines.append(f'department = "{_toml_escape(settings.department)}"')
    lines.append(f'page_size = "{_toml_escape(settings.page_size)}"')
    lines.append(f'default_output_dir = "{_toml_escape(settings.default_output_dir)}"')
    if settings.history_dir is not None:
        lines.append(f'history_dir = "{_toml_escape(settings.history_dir)}"')
    # optional tuning
    if settings.whisper_cpu_threads is not None:
        lines.append(f"whisper_cpu_threads = {settings.whisper_cpu_threads}")
    if settings.whisper_num_workers is not None:
        lines.append(f"whisper_num_workers = {settings.whisper_num_workers}")
    lines.append(f"transcription_workers = {settings.transcription_workers}")
    lines.append(f"llm_temperature = {settings.llm_temperature}")
    lines.append(f"llm_max_tokens = {settings.llm_max_tokens}")
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    return Settings()
