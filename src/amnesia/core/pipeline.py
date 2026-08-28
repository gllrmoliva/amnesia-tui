from __future__ import annotations

import json
import logging
import tempfile
import uuid
from collections.abc import Callable
from datetime import date
from pathlib import Path

from amnesia.core.audio_cleaner import SUPPORTED_AUDIO_EXTS, clean_audio
from amnesia.core.config import get_settings
from amnesia.core.extractor import build_context
from amnesia.core.llm.factory import get_llm_provider
from amnesia.core.pdf_renderer import render_pdf
from amnesia.core.schemas import ActaConfig, ActaData

logger = logging.getLogger(__name__)

# Callback receives (current_step, total_steps, message)
ProgressCallback = Callable[[int, int, str], None]


def _notify_progress(progress: ProgressCallback | None, cur: int, total: int, msg: str) -> None:
    if progress is None:
        return
    try:
        progress(cur, total, msg)
    except TypeError:
        # Fallback for callers expecting single string arg
        try:
            progress(f"Step {cur}/{total}: {msg}")  # type: ignore[call-arg]
        except Exception:
            logger.exception("progress callback failed")
    except Exception:
        logger.exception("progress callback failed")


def _suffix_from_filename(name: str | None) -> str:
    if not name or "." not in name:
        return ""
    return "." + name.rsplit(".", 1)[-1].lower()


def _render_context(config: ActaConfig, acta_data: ActaData) -> dict:
    return {
        "titulo": config.titulo,
        "organizacion": config.organizacion,
        "fecha": config.fecha,
        "asistentes": config.asistentes,
        "secretario": config.secretario,
        "moderador": config.moderador,
        "department": config.department,
        "page_size": config.page_size,
        "temas_tratados": [t.model_dump() for t in acta_data.temas_tratados],
        "tareas": [t.model_dump() for t in acta_data.tareas],
        "acuerdos": [a.model_dump() for a in acta_data.acuerdos],
    }


def _apply_cpu_governor() -> None:
    import os

    settings = get_settings()
    threads = settings.effective_ffmpeg_threads
    cores = os.cpu_count() or 1
    if settings.transcription_workers > cores:
        logger.warning(
            "TRANSCRIPTION_WORKERS=%d exceeds cpu_count=%d. "
            "Either lower workers or add cores — the event loop will starve.",
            settings.transcription_workers,
            cores,
        )
    for var in ("OMP_NUM_THREADS", "MKL_NUM_THREADS", "OPENBLAS_NUM_THREADS"):
        os.environ.setdefault(var, str(threads))
    os.environ.setdefault("OPENMP_SCHEDULE", "static")
    logger.info(
        "CPU governor: cores=%d workers=%d OMP/MKL/OPENBLAS threads=%d",
        cores,
        settings.transcription_workers,
        threads,
    )


def run_pipeline(
    *,
    audio_path: Path,
    out_dir: Path,
    config: ActaConfig,
    acta_id: str | None = None,
    transcript_text: str | None = None,
    acta_data_override: ActaData | None = None,
    llm_model: str | None = None,
    progress: ProgressCallback | None = None,
    create_history: bool = True,
) -> dict:
    """Run full pipeline: clean → transcribe → extract → render.
    If transcript_text is provided, skip cleaning/transcription.
    If acta_data_override is provided, skip LLM extraction.
    Returns paths dict. Writes PDF to out_dir only; transcript/json stored in history.

    progress callback receives (current_step, total_steps, message) in English,
    e.g. (1, 4, "Cleaning audio").
    """
    _apply_cpu_governor()
    settings = get_settings()
    if not settings.openrouter_api_key and acta_data_override is None and transcript_text is None:
        # Only require key if we will call LLM
        # For --review with override we don't need it; otherwise raise
        pass

    acta_id = acta_id or uuid.uuid4().hex[:8]
    fecha_str = config.fecha.isoformat() if isinstance(config.fecha, date) else str(config.fecha)
    out_dir.mkdir(parents=True, exist_ok=True)

    pdf_path = out_dir / f"acta-{fecha_str}-{acta_id}.pdf"

    # Determine total steps for progress reporting (no percentages, just steps)
    has_audio_phase = transcript_text is None
    has_extract_phase = acta_data_override is None
    # rendering always happens
    if has_audio_phase and has_extract_phase:
        total_steps = 4  # clean, transcribe, extract, render
    elif has_audio_phase and not has_extract_phase:
        total_steps = 3  # clean, transcribe, render (rare)
    elif not has_audio_phase and has_extract_phase:
        total_steps = 2  # extract, render
    else:
        total_steps = 1  # render only

    cur = 0

    # Step 1: transcript
    if transcript_text is not None:
        text = transcript_text
        logger.info("Using provided transcript %d chars", len(text))
    else:
        # clean + transcribe — two steps
        from amnesia.core.transcription.faster_whisper_engine import get_faster_whisper_engine

        engine = get_faster_whisper_engine()
        suffix = (audio_path.suffix or ".bin").lower()
        if suffix not in SUPPORTED_AUDIO_EXTS and suffix != ".bin":
            logger.warning(
                "Unsupported audio extension %r — trying ffmpeg anyway (supported: %s)",
                suffix,
                ", ".join(sorted(SUPPORTED_AUDIO_EXTS)),
            )
        with tempfile.TemporaryDirectory(prefix="amnesia-") as td:
            td_path = Path(td)
            in_path = td_path / f"input{suffix}"
            # copy audio bytes
            in_path.write_bytes(audio_path.read_bytes())
            cleaned_path = td_path / "cleaned.wav"
            cur += 1
            _notify_progress(progress, cur, total_steps, "Cleaning audio")
            clean_audio(in_path, cleaned_path)
            cur += 1
            _notify_progress(progress, cur, total_steps, "Transcribing")
            transcript_obj = engine.transcribe(cleaned_path)
        text = transcript_obj.text or ""
        logger.info("Transcript %d chars", len(text))

    # Step 2: extract
    if acta_data_override is not None:
        acta_data = acta_data_override
    else:
        cur += 1
        _notify_progress(progress, cur, total_steps, "Extracting with AI")
        provider = get_llm_provider(model=llm_model)
        ctx = build_context(text, config)
        acta_data = provider.extract_acta_data(ctx)
        logger.info("Acta extraction done: %d temas", len(acta_data.temas_tratados))

    # Step 3: render PDF
    cur += 1
    _notify_progress(progress, cur, total_steps, "Rendering PDF")
    render_ctx = _render_context(config, acta_data)
    pdf_bytes = render_pdf(render_ctx)
    pdf_path.write_bytes(pdf_bytes)
    logger.info("PDF written to %s", pdf_path)

    # Persist to history (internal) — PDF already in out_dir, transcript/json in history dir
    transcript_history_path: str | None = None
    json_history_path: str | None = None
    if create_history:
        try:
            from amnesia.core import history as history_mod

            # Determine original audio for history copy (only if real audio phase)
            hist_audio: Path | None = audio_path if has_audio_phase else None
            # If hist_audio is dummy (e.g., transcript_path passed as audio_path), skip copy if suffix .txt/.json
            if hist_audio and hist_audio.suffix.lower() in {".txt", ".json"}:
                hist_audio = None
            entry = history_mod.create_entry(
                entry_id=acta_id,
                audio_path=hist_audio,
                out_pdf=pdf_path,
                transcript_text=text,
                acta_data=acta_data,
                config=config,
                llm_model=llm_model,
            )
            transcript_history_path = entry.transcript_path
            json_history_path = entry.json_path
        except Exception:
            logger.exception("Failed to create history entry %s", acta_id)

    return {
        "pdf": str(pdf_path),
        "transcript": transcript_history_path or "",
        "json": json_history_path or "",
        "acta_id": acta_id,
        "history_id": acta_id,
    }


def run_edit_transcript(
    *,
    transcript_path: Path,
    out_dir: Path,
    config: ActaConfig,
    acta_id: str | None = None,
    llm_model: str | None = None,
    progress: ProgressCallback | None = None,
) -> dict:
    text = transcript_path.read_text(encoding="utf-8")
    return run_pipeline(
        audio_path=transcript_path,  # dummy, not used when transcript_text provided
        out_dir=out_dir,
        config=config,
        acta_id=acta_id,
        transcript_text=text,
        llm_model=llm_model,
        progress=progress,
    )


def run_review(
    *,
    json_path: Path,
    out_dir: Path,
    config: ActaConfig,
    acta_id: str | None = None,
    progress: ProgressCallback | None = None,
) -> dict:
    data = json.loads(json_path.read_text(encoding="utf-8"))
    acta_data = ActaData.model_validate(data)
    # Need transcript for pipeline but not used when override provided; create dummy transcript
    transcript_text = ""
    # Try to find transcript.txt sibling
    sibling_transcript = json_path.parent / "transcript.txt"
    if sibling_transcript.exists():
        transcript_text = sibling_transcript.read_text(encoding="utf-8")
    return run_pipeline(
        audio_path=json_path,
        out_dir=out_dir,
        config=config,
        acta_id=acta_id,
        transcript_text=transcript_text,
        acta_data_override=acta_data,
        progress=progress,
    )


def retranscribe_entry(
    *,
    entry_id: str,
    llm_model: str | None = None,
    progress: ProgressCallback | None = None,
) -> dict:
    """Re-transcribe audio for existing history entry, mutating original.
    Uses stored audio copy, re-runs clean+transcribe+extract+render, overwrites entry.
    """
    from amnesia.core import history as history_mod

    meta = history_mod.get_entry(entry_id)
    if meta is None:
        raise FileNotFoundError(f"History entry not found: {entry_id}")
    audio_copy = Path(meta.audio_path)
    if not audio_copy.exists():
        raise FileNotFoundError(f"Original audio not found for entry {entry_id}: {audio_copy}")
    config = meta.config
    orig_pdf = Path(meta.out_pdf)
    out_dir = (
        orig_pdf.parent if orig_pdf.parent.exists() else get_settings().effective_default_output_dir
    )
    out_dir.mkdir(parents=True, exist_ok=True)

    _apply_cpu_governor()
    # Steps: clean, transcribe, extract, render — then update history in place
    from amnesia.core.transcription.faster_whisper_engine import get_faster_whisper_engine

    engine = get_faster_whisper_engine()
    suffix = audio_copy.suffix.lower() or ".bin"
    _notify_progress(progress, 1, 4, "Cleaning audio")
    with tempfile.TemporaryDirectory(prefix="amnesia-re-") as td:
        td_path = Path(td)
        in_path = td_path / f"input{suffix}"
        in_path.write_bytes(audio_copy.read_bytes())
        cleaned_path = td_path / "cleaned.wav"
        clean_audio(in_path, cleaned_path)
        _notify_progress(progress, 2, 4, "Transcribing")
        transcript_obj = engine.transcribe(cleaned_path)
    text = transcript_obj.text or ""
    _notify_progress(progress, 3, 4, "Extracting with AI")
    model_to_use = llm_model or meta.llm_model or get_settings().openrouter_model
    provider = get_llm_provider(model=model_to_use)
    ctx = build_context(text, config)
    acta_data = provider.extract_acta_data(ctx)
    _notify_progress(progress, 4, 4, "Rendering PDF")
    pdf_bytes = render_pdf(_render_context(config, acta_data))
    # Overwrite pdf at same path (keep id)
    pdf_path = out_dir / f"acta-{config.fecha.isoformat()}-{entry_id}.pdf"
    # If orig pdf had different fecha, keep original path to avoid orphan; use orig_pdf if exists
    target_pdf = orig_pdf if orig_pdf.parent == out_dir else pdf_path
    # Ensure target is the entry's out_pdf (update meta to new path if fecha changed)
    if target_pdf != orig_pdf and orig_pdf.exists():
        import contextlib

        with contextlib.suppress(Exception):
            orig_pdf.unlink()
    target_pdf.write_bytes(pdf_bytes)
    # Update history entry in place
    history_mod.update_entry(
        entry_id,
        transcript_text=text,
        acta_data=acta_data,
        config=config,
        out_pdf_bytes=pdf_bytes,
        llm_model=model_to_use,
    )
    # Also ensure meta out_pdf updated if path changed
    if str(target_pdf) != meta.out_pdf:
        # update again with new pdf path
        ent = history_mod.get_entry(entry_id)
        if ent:
            # manually patch out_pdf via update
            history_mod.update_entry(entry_id, out_pdf_bytes=pdf_bytes)
            # force out_pdf string via direct meta edit? update_entry keeps old out_pdf; need to handle path change
            # So rewrite meta directly
            try:
                import json as _json

                mpath = history_mod._entry_dir(entry_id) / "meta.json"
                data = _json.loads(mpath.read_text(encoding="utf-8"))
                data["out_pdf"] = str(target_pdf)
                mpath.write_text(_json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
                # also update index
                raw = history_mod._read_index()
                for e in raw:
                    if e.get("id") == entry_id:
                        e["out_pdf"] = str(target_pdf)
                history_mod._write_index(raw)
            except Exception:
                logger.exception("Failed to update pdf path for %s", entry_id)

    logger.info("Retranscribed entry %s -> %s", entry_id, target_pdf)
    return {"pdf": str(target_pdf), "acta_id": entry_id, "history_id": entry_id}


def regenerate_entry(
    *,
    entry_id: str,
    llm_model: str | None = None,
    progress: ProgressCallback | None = None,
) -> dict:
    """Re-generate AI extraction for existing entry (mutates original).
    Uses stored transcript, re-runs LLM with new model, re-renders PDF.
    """
    from amnesia.core import history as history_mod

    meta = history_mod.get_entry(entry_id)
    if meta is None:
        raise FileNotFoundError(f"History entry not found: {entry_id}")
    transcript_text = (
        Path(meta.transcript_path).read_text(encoding="utf-8")
        if Path(meta.transcript_path).exists()
        else ""
    )
    if not transcript_text:
        raise ValueError(f"No transcript found for entry {entry_id}")
    config = meta.config
    orig_pdf = Path(meta.out_pdf)
    out_dir = (
        orig_pdf.parent if orig_pdf.parent.exists() else get_settings().effective_default_output_dir
    )
    out_dir.mkdir(parents=True, exist_ok=True)

    _apply_cpu_governor()
    _notify_progress(progress, 1, 2, "Extracting with AI")
    model_to_use = llm_model or meta.llm_model or get_settings().openrouter_model
    provider = get_llm_provider(model=model_to_use)
    ctx = build_context(transcript_text, config)
    acta_data = provider.extract_acta_data(ctx)
    _notify_progress(progress, 2, 2, "Rendering PDF")
    pdf_bytes = render_pdf(_render_context(config, acta_data))
    target_pdf = orig_pdf
    target_pdf.write_bytes(pdf_bytes)
    history_mod.update_entry(
        entry_id,
        acta_data=acta_data,
        out_pdf_bytes=pdf_bytes,
        llm_model=model_to_use,
    )
    logger.info("Regenerated entry %s with model %s", entry_id, model_to_use)
    return {"pdf": str(target_pdf), "acta_id": entry_id, "history_id": entry_id}


def save_edited_entry(
    *,
    entry_id: str,
    transcript_text: str | None = None,
    config: ActaConfig | None = None,
    acta_data: ActaData | None = None,
) -> dict:
    """Save manually edited entry and re-render PDF without LLM.

    All text entries (config + acta_data + transcript) can be edited granulary.
    Re-renders PDF via WeasyPrint and updates history in place.
    """
    from amnesia.core import history as history_mod

    meta = history_mod.get_entry(entry_id)
    if meta is None:
        raise FileNotFoundError(f"History entry not found: {entry_id}")

    # Use provided or fallback to existing
    new_config = config or meta.config
    new_acta = acta_data or meta.acta_data
    # Transcript: if None, keep existing file content
    if transcript_text is None:
        tpath = Path(meta.transcript_path)
        transcript_text = tpath.read_text(encoding="utf-8") if tpath.exists() else ""

    # Validate via pydantic (already validated if passed as model, but re-validate)
    new_config = ActaConfig.model_validate(
        new_config.model_dump() if isinstance(new_config, ActaConfig) else new_config
    )
    new_acta = ActaData.model_validate(
        new_acta.model_dump() if isinstance(new_acta, ActaData) else new_acta
    )

    # Render PDF
    pdf_bytes = render_pdf(_render_context(new_config, new_acta))
    orig_pdf = Path(meta.out_pdf)
    orig_pdf.parent.mkdir(parents=True, exist_ok=True)
    orig_pdf.write_bytes(pdf_bytes)

    # Update history
    updated = history_mod.update_entry(
        entry_id,
        transcript_text=transcript_text,
        acta_data=new_acta,
        config=new_config,
        out_pdf_bytes=pdf_bytes,
    )
    if updated is None:
        raise RuntimeError(f"Failed to update entry {entry_id}")
    logger.info(
        "Edited entry %s saved — %d temas, %d tareas, %d acuerdos",
        entry_id,
        len(new_acta.temas_tratados),
        len(new_acta.tareas),
        len(new_acta.acuerdos),
    )
    return {
        "pdf": str(orig_pdf),
        "acta_id": entry_id,
        "history_id": entry_id,
        "transcript": str(updated.transcript_path),
        "json": str(updated.json_path),
    }
