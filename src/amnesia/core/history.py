from __future__ import annotations

import contextlib
import json
import logging
import shutil
import threading
from datetime import UTC, date, datetime
from pathlib import Path
from typing import Any

from pydantic import BaseModel, Field

from amnesia.core.config import get_settings
from amnesia.core.schemas import ActaConfig, ActaData

logger = logging.getLogger(__name__)

_lock = threading.RLock()


class HistoryEntryMeta(BaseModel):
    id: str
    created_at: datetime
    updated_at: datetime
    audio_filename: str | None = None
    audio_path: str  # history_dir/<id>/input.ext
    out_pdf: str
    transcript_path: str
    json_path: str
    config: ActaConfig
    acta_data: ActaData
    whisper_model: str
    whisper_language: str
    whisper_device: str
    whisper_compute_type: str
    llm_model: str

    # for listing convenience
    @property
    def department(self) -> str:
        return self.config.department

    @property
    def fecha(self) -> date:
        return self.config.fecha

    @property
    def asistentes(self) -> list[str]:
        return self.config.asistentes


# Light summary for table
class HistorySummary(BaseModel):
    id: str
    created_at: datetime
    updated_at: datetime
    audio_filename: str | None = None
    department: str
    fecha: date
    asistentes: list[str] = Field(default_factory=list)
    llm_model: str
    whisper_model: str
    whisper_language: str
    out_pdf: str
    transcript_path: str
    json_path: str
    audio_path: str


def _history_root() -> Path:
    return get_settings().effective_history_dir


def _index_path() -> Path:
    return _history_root() / "history.json"


def _entry_dir(entry_id: str) -> Path:
    return _history_root() / entry_id


def _atomic_write_text(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + ".tmp")
    tmp.write_text(text, encoding="utf-8")
    tmp.replace(path)


def _atomic_write_bytes(path: Path, data: bytes) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + ".tmp")
    tmp.write_bytes(data)
    tmp.replace(path)


def _read_index() -> list[dict[str, Any]]:
    p = _index_path()
    if not p.exists():
        return []
    try:
        data = json.loads(p.read_text(encoding="utf-8"))
        if isinstance(data, list):
            return data
        return []
    except Exception:
        logger.exception("Failed to read history index %s", p)
        return []


def _write_index(entries: list[dict[str, Any]]) -> None:
    p = _index_path()
    text = json.dumps(entries, ensure_ascii=False, indent=2, default=str)
    with _lock:
        _atomic_write_text(p, text)


def _summary_from_meta(meta: dict[str, Any]) -> dict[str, Any]:
    # meta is HistoryEntryMeta dict with config nested
    cfg = meta.get("config", {})
    return {
        "id": meta["id"],
        "created_at": meta["created_at"],
        "updated_at": meta["updated_at"],
        "audio_filename": meta.get("audio_filename"),
        "department": cfg.get("department", meta.get("department", "")),
        "fecha": cfg.get("fecha", meta.get("fecha", "")),
        "asistentes": cfg.get("asistentes", []),
        "llm_model": meta.get("llm_model", ""),
        "whisper_model": meta.get("whisper_model", ""),
        "whisper_language": meta.get("whisper_language", ""),
        "out_pdf": meta.get("out_pdf", ""),
        "transcript_path": meta.get("transcript_path", ""),
        "json_path": meta.get("json_path", ""),
        "audio_path": meta.get("audio_path", ""),
    }


def list_entries(limit: int | None = None) -> list[HistorySummary]:
    raw = _read_index()

    # sort by updated_at/created_at desc
    def _key(e: dict[str, Any]) -> str:
        return str(e.get("updated_at") or e.get("created_at") or "")

    raw_sorted = sorted(raw, key=_key, reverse=True)
    if limit is not None:
        raw_sorted = raw_sorted[:limit]
    out: list[HistorySummary] = []
    for d in raw_sorted:
        try:
            # fecha may be string
            fecha_val = d.get("fecha")
            if isinstance(fecha_val, str):
                with contextlib.suppress(Exception):
                    fecha_val = date.fromisoformat(fecha_val)
            # ensure datetime strings are parsed
            for k in ("created_at", "updated_at"):
                if isinstance(d.get(k), str):
                    with contextlib.suppress(Exception):
                        d[k] = datetime.fromisoformat(d[k].replace("Z", "+00:00"))
            d["fecha"] = fecha_val
            out.append(HistorySummary.model_validate(d))
        except Exception:
            logger.exception("Failed to parse history entry %s", d.get("id"))
            continue
    return out


def get_entry(entry_id: str) -> HistoryEntryMeta | None:
    entry_dir = _entry_dir(entry_id)
    meta_path = entry_dir / "meta.json"
    if not meta_path.exists():
        # try fallback to index
        for e in _read_index():
            if e.get("id") == entry_id:
                # try to reconstruct from index + files
                pass
        return None
    try:
        data = json.loads(meta_path.read_text(encoding="utf-8"))
        # data contains config, acta_data, etc
        # Ensure config fecha parsed
        return HistoryEntryMeta.model_validate(data)
    except Exception:
        logger.exception("Failed to read entry %s", entry_id)
        return None


def delete_entry(entry_id: str) -> bool:
    entry_dir = _entry_dir(entry_id)
    # Find pdf path before deleting meta
    meta = get_entry(entry_id)
    pdf_to_remove: Path | None = None
    if meta and meta.out_pdf:
        pdf_to_remove = Path(meta.out_pdf)
    # Remove dir
    if entry_dir.exists():
        try:
            shutil.rmtree(entry_dir)
        except Exception:
            logger.exception("Failed to remove entry dir %s", entry_dir)
            return False
    # Remove pdf if it exists and is inside default output dir (don't delete arbitrary)
    if pdf_to_remove and pdf_to_remove.exists():
        try:
            pdf_to_remove.unlink()
        except Exception:
            logger.warning("Failed to delete pdf %s", pdf_to_remove)
    # Update index
    with _lock:
        raw = _read_index()
        new_raw = [e for e in raw if e.get("id") != entry_id]
        if len(new_raw) != len(raw):
            _write_index(new_raw)
            return True
        # id not in index but dir removed
        return entry_dir.exists() is False


def create_entry(
    *,
    entry_id: str,
    audio_path: Path | None,
    out_pdf: Path,
    transcript_text: str,
    acta_data: ActaData,
    config: ActaConfig,
    whisper_model: str | None = None,
    whisper_language: str | None = None,
    whisper_device: str | None = None,
    whisper_compute_type: str | None = None,
    llm_model: str | None = None,
) -> HistoryEntryMeta:
    settings = get_settings()
    root = _history_root()
    entry_dir = root / entry_id
    entry_dir.mkdir(parents=True, exist_ok=True)

    now = datetime.now(UTC).isoformat()

    # Copy audio if provided
    stored_audio_path: Path
    audio_filename: str | None = None
    if audio_path and audio_path.exists() and audio_path.is_file():
        suffix = audio_path.suffix or ".bin"
        stored_audio_path = entry_dir / f"input{suffix}"
        try:
            shutil.copyfile(audio_path, stored_audio_path)
            audio_filename = audio_path.name
        except Exception:
            logger.exception("Failed to copy audio %s", audio_path)
            stored_audio_path = stored_audio_path  # will be missing
    else:
        # No audio (e.g., transcript-only flow)
        stored_audio_path = entry_dir / "input.bin"
        if audio_path:
            audio_filename = audio_path.name if isinstance(audio_path, Path) else str(audio_path)

    transcript_path = entry_dir / "transcript.txt"
    json_path = entry_dir / "acta.json"
    meta_path = entry_dir / "meta.json"

    # Write transcript and json
    transcript_path.write_text(transcript_text or "", encoding="utf-8")
    json_path.write_text(acta_data.model_dump_json(indent=2), encoding="utf-8")

    # Resolve whisper/model defaults from settings if not provided
    ws_model = whisper_model or settings.whisper_model
    ws_lang = whisper_language or settings.whisper_language
    ws_device = whisper_device or settings.whisper_device
    ws_compute = whisper_compute_type or settings.whisper_compute_type
    model = llm_model or settings.openrouter_model

    meta_dict: dict[str, Any] = {
        "id": entry_id,
        "created_at": now,
        "updated_at": now,
        "audio_filename": audio_filename,
        "audio_path": str(stored_audio_path),
        "out_pdf": str(out_pdf),
        "transcript_path": str(transcript_path),
        "json_path": str(json_path),
        "config": config.model_dump(mode="json"),
        "acta_data": acta_data.model_dump(mode="json"),
        "whisper_model": ws_model,
        "whisper_language": ws_lang,
        "whisper_device": ws_device,
        "whisper_compute_type": ws_compute,
        "llm_model": model,
    }
    # Ensure date serialization is isoformat (pydantic already)
    _atomic_write_text(meta_path, json.dumps(meta_dict, ensure_ascii=False, indent=2))

    # Update index
    with _lock:
        raw = _read_index()
        summary = _summary_from_meta(meta_dict)
        # Remove existing if same id (should not happen for create)
        raw = [e for e in raw if e.get("id") != entry_id]
        raw.append(summary)
        # sort before write (newest last, but list_entries will sort)
        _write_index(raw)

    return HistoryEntryMeta.model_validate(meta_dict)


def update_entry(
    entry_id: str,
    *,
    transcript_text: str | None = None,
    acta_data: ActaData | None = None,
    config: ActaConfig | None = None,
    out_pdf_bytes: bytes | None = None,
    whisper_model: str | None = None,
    whisper_language: str | None = None,
    whisper_device: str | None = None,
    whisper_compute_type: str | None = None,
    llm_model: str | None = None,
) -> HistoryEntryMeta | None:
    meta = get_entry(entry_id)
    if meta is None:
        return None
    entry_dir = _entry_dir(entry_id)
    transcript_path = Path(meta.transcript_path)
    json_path = Path(meta.json_path)
    meta_path = entry_dir / "meta.json"

    # Update files in place
    if transcript_text is not None:
        transcript_path.write_text(transcript_text, encoding="utf-8")
    else:
        transcript_text = (
            transcript_path.read_text(encoding="utf-8") if transcript_path.exists() else ""
        )

    if acta_data is not None:
        json_path.write_text(acta_data.model_dump_json(indent=2), encoding="utf-8")
    else:
        # keep existing
        try:
            acta_data = ActaData.model_validate(json.loads(json_path.read_text(encoding="utf-8")))
        except Exception:
            acta_data = meta.acta_data

    if config is not None:
        meta.config = config
    else:
        config = meta.config

    if out_pdf_bytes is not None:
        out_pdf_path = Path(meta.out_pdf)
        out_pdf_path.parent.mkdir(parents=True, exist_ok=True)
        out_pdf_path.write_bytes(out_pdf_bytes)

    # Update whisper/model if provided
    if whisper_model:
        meta.whisper_model = whisper_model
    if whisper_language:
        meta.whisper_language = whisper_language
    if whisper_device:
        meta.whisper_device = whisper_device
    if whisper_compute_type:
        meta.whisper_compute_type = whisper_compute_type
    if llm_model:
        meta.llm_model = llm_model

    now = datetime.now(UTC)
    meta.updated_at = now
    # Keep created_at
    # Update acta_data internal
    meta.acta_data = acta_data
    # Need to update transcript? Not stored in meta except via file, but keep file path
    # Write meta
    meta_dict = {
        "id": meta.id,
        "created_at": meta.created_at.isoformat()
        if isinstance(meta.created_at, datetime)
        else str(meta.created_at),
        "updated_at": now.isoformat(),
        "audio_filename": meta.audio_filename,
        "audio_path": str(meta.audio_path),
        "out_pdf": str(meta.out_pdf),
        "transcript_path": str(meta.transcript_path),
        "json_path": str(meta.json_path),
        "config": config.model_dump(mode="json"),
        "acta_data": acta_data.model_dump(mode="json"),
        "whisper_model": meta.whisper_model,
        "whisper_language": meta.whisper_language,
        "whisper_device": meta.whisper_device,
        "whisper_compute_type": meta.whisper_compute_type,
        "llm_model": meta.llm_model,
    }
    _atomic_write_text(meta_path, json.dumps(meta_dict, ensure_ascii=False, indent=2))

    # Update index
    with _lock:
        raw = _read_index()
        # Replace summary
        new_raw: list[dict[str, Any]] = []
        found = False
        for e in raw:
            if e.get("id") == entry_id:
                new_raw.append(_summary_from_meta(meta_dict))
                found = True
            else:
                new_raw.append(e)
        if not found:
            new_raw.append(_summary_from_meta(meta_dict))
        _write_index(new_raw)

    return HistoryEntryMeta.model_validate(meta_dict)


def get_recent_models(limit: int = 5) -> list[str]:
    entries = list_entries(limit=50)
    seen: list[str] = []
    for e in entries:
        m = e.llm_model
        if m and m not in seen:
            seen.append(m)
        if len(seen) >= limit:
            break
    # Also include current settings model if not in list
    cur = get_settings().openrouter_model
    if cur and cur not in seen and len(seen) < limit:
        seen.append(cur)
    return seen[:limit]


def get_transcript(entry_id: str) -> str | None:
    meta = get_entry(entry_id)
    if not meta:
        return None
    p = Path(meta.transcript_path)
    if not p.exists():
        return None
    return p.read_text(encoding="utf-8")


def get_acta_data(entry_id: str) -> ActaData | None:
    meta = get_entry(entry_id)
    if not meta:
        return None
    return meta.acta_data


def copy_audio_to_history(audio_path: Path, entry_id: str) -> Path:
    """Utility to copy audio into history entry dir (used externally)."""
    entry_dir = _entry_dir(entry_id)
    entry_dir.mkdir(parents=True, exist_ok=True)
    suffix = audio_path.suffix or ".bin"
    dest = entry_dir / f"input{suffix}"
    shutil.copyfile(audio_path, dest)
    return dest
