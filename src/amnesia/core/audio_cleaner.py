from __future__ import annotations

import logging
import subprocess
from pathlib import Path

import noisereduce as nr
import numpy as np
from scipy.io import wavfile

from amnesia.core.config import get_settings
from amnesia.core.exceptions import AudioProcessingError

logger = logging.getLogger(__name__)

TARGET_SR = 16000
PEAK_DBFS = -3.0

# All ffmpeg-decodable containers we explicitly support (incl. m4a family)
SUPPORTED_AUDIO_EXTS: set[str] = {
    ".mp3",
    ".wav",
    ".m4a",
    ".m4b",
    ".mp4",
    ".aac",
    ".ogg",
    ".oga",
    ".flac",
    ".webm",
    ".wma",
    ".opus",
    ".aiff",
    ".aif",
    ".mov",
    ".mkv",
    ".mp2",
    ".3gp",
    ".3g2",
}


def _ffmpeg_threads() -> str:
    settings = get_settings()
    n = max(1, settings.effective_ffmpeg_threads)
    return str(n)


def _ffmpeg_to_wav_pcm16(input_path: Path, output_path: Path) -> None:
    cmd = [
        "ffmpeg",
        "-y",
        "-loglevel",
        "error",
        "-threads",
        _ffmpeg_threads(),
        "-i",
        str(input_path),
        "-ar",
        str(TARGET_SR),
        "-ac",
        "1",
        "-c:a",
        "pcm_s16le",
        str(output_path),
    ]
    result = subprocess.run(cmd, capture_output=True, text=True)
    if result.returncode != 0:
        err = result.stderr.strip() or "unknown error"
        hint = ""
        suffix = input_path.suffix.lower()
        if suffix in {".m4a", ".m4b", ".mp4", ".aac", ".mov"} and "aac" in err.lower():
            hint = " (hint: ffmpeg aac decoder missing — install ffmpeg with aac support)"
        elif suffix in SUPPORTED_AUDIO_EXTS:
            hint = f" (input {suffix} — ensure ffmpeg supports this container)"
        raise AudioProcessingError(f"ffmpeg failed{hint}: {err}")


def _denoise(wav_path: Path) -> tuple[np.ndarray, int]:
    sr, audio = wavfile.read(wav_path)
    if audio.dtype != np.float32:
        audio = audio.astype(np.float32) / np.iinfo(audio.dtype).max
    if audio.ndim > 1:
        audio = audio.mean(axis=1)
    reduced = nr.reduce_noise(y=audio, sr=sr, prop_decrease=0.8)
    return reduced.astype(np.float32), sr


def _normalize_peak(audio: np.ndarray, target_dbfs: float = PEAK_DBFS) -> np.ndarray:
    peak = float(np.max(np.abs(audio))) if audio.size else 0.0
    if peak <= 0.0:
        return audio
    target_amp = 10 ** (target_dbfs / 20.0)
    return audio * (target_amp / peak)


def clean_audio(input_path: Path, output_path: Path) -> Path:
    logger.info("Audio cleaning started: %s", input_path.name)
    tmp_wav = output_path.with_suffix(".raw.wav")
    _ffmpeg_to_wav_pcm16(input_path, tmp_wav)
    denoised, sr = _denoise(tmp_wav)
    normalized = _normalize_peak(denoised)
    pcm = np.clip(normalized, -1.0, 1.0)
    pcm_int16 = (pcm * np.iinfo(np.int16).max).astype(np.int16)
    wavfile.write(output_path, sr, pcm_int16)
    tmp_wav.unlink(missing_ok=True)
    logger.info("Audio cleaning done: %s (%.2fs @ %dHz)", output_path.name, len(pcm_int16) / sr, sr)
    return output_path
