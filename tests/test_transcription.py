from __future__ import annotations

import os
from unittest.mock import MagicMock, patch

from amnesia.core.config import Settings
from amnesia.core.transcription.faster_whisper_engine import (
    FasterWhisperEngine,
    get_faster_whisper_engine,
)


def _mock_settings(
    workers: int = 2,
    whisper_num_workers: int | None = None,
    whisper_cpu_threads: int | None = None,
) -> Settings:
    return Settings(
        transcription_workers=workers,
        whisper_num_workers=whisper_num_workers,
        whisper_cpu_threads=whisper_cpu_threads,
    )


def test_engine_passes_num_workers_to_whisper_model() -> None:
    settings = _mock_settings(workers=2)
    with (
        patch(
            "amnesia.core.transcription.faster_whisper_engine.get_settings", return_value=settings
        ),
        patch("amnesia.core.transcription.faster_whisper_engine.WhisperModel") as mock_model,
    ):
        mock_model.return_value = MagicMock()
        FasterWhisperEngine()
        assert mock_model.call_count == 1
        kwargs = mock_model.call_args.kwargs
        assert kwargs["num_workers"] == 2


def test_engine_uses_explicit_whisper_num_workers_override() -> None:
    settings = _mock_settings(workers=2, whisper_num_workers=4)
    with (
        patch(
            "amnesia.core.transcription.faster_whisper_engine.get_settings", return_value=settings
        ),
        patch("amnesia.core.transcription.faster_whisper_engine.WhisperModel") as mock_model,
    ):
        mock_model.return_value = MagicMock()
        FasterWhisperEngine()
        kwargs = mock_model.call_args.kwargs
        assert kwargs["num_workers"] == 4


def test_engine_falls_back_to_transcription_workers_when_override_unset() -> None:
    settings = _mock_settings(workers=3, whisper_num_workers=None)
    with (
        patch(
            "amnesia.core.transcription.faster_whisper_engine.get_settings", return_value=settings
        ),
        patch("amnesia.core.transcription.faster_whisper_engine.WhisperModel") as mock_model,
    ):
        mock_model.return_value = MagicMock()
        FasterWhisperEngine()
        kwargs = mock_model.call_args.kwargs
        assert kwargs["num_workers"] == 3


def test_cpu_threads_auto_caps_to_cores_minus_one() -> None:
    cores = os.cpu_count() or 1
    settings = _mock_settings(workers=2, whisper_cpu_threads=None)
    expected = max(1, (cores - 1) // 2)
    with (
        patch(
            "amnesia.core.transcription.faster_whisper_engine.get_settings", return_value=settings
        ),
        patch("amnesia.core.transcription.faster_whisper_engine.WhisperModel") as mock_model,
    ):
        mock_model.return_value = MagicMock()
        FasterWhisperEngine()
        kwargs = mock_model.call_args.kwargs
        assert kwargs["cpu_threads"] == expected
        assert kwargs["cpu_threads"] * settings.transcription_workers <= cores


def test_cpu_threads_explicit_override_wins() -> None:
    settings = _mock_settings(workers=2, whisper_cpu_threads=4)
    with (
        patch(
            "amnesia.core.transcription.faster_whisper_engine.get_settings", return_value=settings
        ),
        patch("amnesia.core.transcription.faster_whisper_engine.WhisperModel") as mock_model,
    ):
        mock_model.return_value = MagicMock()
        FasterWhisperEngine()
        kwargs = mock_model.call_args.kwargs
        assert kwargs["cpu_threads"] == 4


def test_cpu_threads_floor_is_one_with_many_workers() -> None:
    settings = _mock_settings(workers=1000, whisper_cpu_threads=None)
    with (
        patch(
            "amnesia.core.transcription.faster_whisper_engine.get_settings", return_value=settings
        ),
        patch("amnesia.core.transcription.faster_whisper_engine.WhisperModel") as mock_model,
    ):
        mock_model.return_value = MagicMock()
        FasterWhisperEngine()
        kwargs = mock_model.call_args.kwargs
        assert kwargs["cpu_threads"] >= 1


def test_transcribe_does_not_hold_a_lock() -> None:
    import inspect

    from amnesia.core.transcription import faster_whisper_engine as mod

    src = inspect.getsource(mod.FasterWhisperEngine.transcribe)
    assert "with self._lock" not in src
    assert "self._lock" not in src


def test_get_faster_whisper_engine_cache() -> None:
    get_faster_whisper_engine.cache_clear()
    assert get_faster_whisper_engine.cache_info().currsize == 0
    # Don't actually instantiate to avoid model load; just check cache API exists
