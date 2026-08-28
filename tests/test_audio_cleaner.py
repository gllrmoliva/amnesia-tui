from __future__ import annotations

from pathlib import Path
from unittest.mock import MagicMock, patch

import pytest

from amnesia.core.audio_cleaner import _ffmpeg_threads, _ffmpeg_to_wav_pcm16
from amnesia.core.config import Settings


def _settings(workers: int = 2, ffmpeg_override: int | None = None) -> Settings:
    return Settings(
        transcription_workers=workers,
        whisper_cpu_threads=ffmpeg_override,
    )


def test_ffmpeg_threads_auto_uses_settings() -> None:
    s = _settings(workers=2)
    with patch("amnesia.core.audio_cleaner.get_settings", return_value=s):
        n = int(_ffmpeg_threads())
    assert n >= 1
    assert n * s.transcription_workers <= (
        s.effective_whisper_cpu_threads * s.transcription_workers
    )


def test_ffmpeg_to_wav_pcm16_passes_threads_to_ffmpeg(tmp_path: Path) -> None:
    s = _settings(workers=2)
    with (
        patch("amnesia.core.audio_cleaner.get_settings", return_value=s),
        patch("amnesia.core.audio_cleaner.subprocess.run") as mock_run,
    ):
        mock_run.return_value = MagicMock(returncode=0, stdout="", stderr="")
        in_path = tmp_path / "in.mp3"
        out_path = tmp_path / "out.wav"
        in_path.write_bytes(b"fake")
        _ffmpeg_to_wav_pcm16(in_path, out_path)
        cmd = mock_run.call_args.args[0]
        idx = cmd.index("-threads")
        assert cmd[idx + 1] == _ffmpeg_threads()


def test_ffmpeg_to_wav_pcm16_raises_on_error(tmp_path: Path) -> None:
    from amnesia.core.exceptions import AudioProcessingError

    s = _settings(workers=1)
    with (
        patch("amnesia.core.audio_cleaner.get_settings", return_value=s),
        patch("amnesia.core.audio_cleaner.subprocess.run") as mock_run,
    ):
        mock_run.return_value = MagicMock(returncode=1, stdout="", stderr="bad input")
        in_path = tmp_path / "in.mp3"
        out_path = tmp_path / "out.wav"
        in_path.write_bytes(b"x")
        with pytest.raises(AudioProcessingError):
            _ffmpeg_to_wav_pcm16(in_path, out_path)
