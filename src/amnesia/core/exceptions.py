from __future__ import annotations


class AppError(Exception):
    status_code: int = 500
    code: str = "internal_error"

    def __init__(self, message: str, *, status_code: int | None = None, code: str | None = None):
        super().__init__(message)
        self.message = message
        if status_code is not None:
            self.status_code = status_code
        if code is not None:
            self.code = code


class AudioProcessingError(AppError):
    status_code = 422
    code = "audio_processing_error"


class TranscriptionError(AppError):
    status_code = 502
    code = "transcription_error"


class ExtractionError(AppError):
    status_code = 502
    code = "extraction_error"


class RenderError(AppError):
    status_code = 500
    code = "render_error"


class ConfigurationError(AppError):
    status_code = 400
    code = "configuration_error"


__all__ = [
    "AppError",
    "AudioProcessingError",
    "ConfigurationError",
    "ExtractionError",
    "RenderError",
    "TranscriptionError",
]
