from __future__ import annotations

import json
import logging
import uuid
from datetime import date, datetime
from pathlib import Path
from typing import Annotated

import typer
from typer import Argument, Option

from amnesia.core.config import get_settings
from amnesia.core.pipeline import run_edit_transcript, run_pipeline, run_review
from amnesia.core.schemas import ActaConfig

app = typer.Typer(
    name="amnesia",
    help="Amnesia CLI — GIIA audio → acta PDF pipeline",
    add_completion=False,
    no_args_is_help=True,
)

logger = logging.getLogger(__name__)


def _parse_asistentes(raw: str | None) -> list[str] | None:
    if raw is None:
        return None
    if not raw.strip():
        return []
    # Support comma-separated or JSON list
    if raw.strip().startswith("["):
        try:
            data = json.loads(raw)
            if isinstance(data, list):
                return [str(s).strip() for s in data if str(s).strip()]
        except Exception:
            pass
    return [s.strip() for s in raw.split(",") if s.strip()]


def _resolve_config(
    *,
    titulo: str | None,
    fecha: str | None,
    asistentes: str | None,
    department: str | None,
    page_size: str | None,
    organization: str | None,
) -> ActaConfig:
    settings = get_settings()

    # fecha handling: CLI --fecha overrides, else today
    fecha_val: date
    if fecha:
        try:
            fecha_val = date.fromisoformat(fecha)
        except ValueError:
            # Try dd-mm-yyyy
            try:
                fecha_val = datetime.strptime(fecha, "%d-%m-%Y").date()
            except Exception as e:
                raise typer.BadParameter(f"Invalid --fecha {fecha!r}, expected YYYY-MM-DD") from e
    else:
        fecha_val = date.today()

    asist_list: list[str] = []
    parsed = _parse_asistentes(asistentes)
    if parsed is not None:
        asist_list = parsed

    # Normalize legacy dept ids
    legacy_map = {
        "dept1": "Célula de Capacitación",
        "dept2": "Célula de Infraestructura",
        "dept3": "Célula de Proyecto",
        "dept4": "Célula de Difusión",
    }
    if department in legacy_map:
        department = legacy_map[department]
    # Titulo is always fixed per spec
    _ = titulo  # ignored, kept for compat
    return ActaConfig(
        titulo="ACTA DE REUNIÓN",
        organizacion=organization or settings.organization or "GIIA",
        fecha=fecha_val,
        asistentes=asist_list,
        secretario="",
        moderador="",
        department=department or settings.department or "Célula de Capacitación",
        page_size=page_size or settings.page_size or "letter",  # type: ignore[arg-type]
    )


def _cli_progress(cur: int, total: int, msg: str) -> None:
    typer.echo(f"Step {cur}/{total}: {msg}...")


def _default_out_dir() -> Path:
    try:
        return get_settings().effective_default_output_dir
    except Exception:
        return Path("./output")


@app.command("run")
def run(
    audio: Annotated[
        Path | None,
        Argument(
            help="Path to audio file (mp3/wav/m4a/m4b/mp4/aac/ogg/flac/webm/wma/opus). Not required with --edit-transcript/--review."
        ),
    ] = None,
    dept: Annotated[
        str | None,
        Option(
            "--dept",
            help="Department: 'Célula de Capacitación' | 'Célula de Infraestructura' | 'Célula de Proyecto' | 'Célula de Difusión' (legacy dept1..dept4 still accepted)",
        ),
    ] = None,
    out: Annotated[
        Path | None, Option("--out", "-o", help="Output directory (default from config)")
    ] = None,
    titulo: Annotated[
        str | None,
        Option("--titulo", help="[Deprecated] Titulo always 'ACTA DE REUNIÓN'", hidden=True),
    ] = None,
    fecha: Annotated[str | None, Option("--fecha", help="Override date YYYY-MM-DD")] = None,
    asistentes: Annotated[
        str | None, Option("--asistentes", help="Comma-separated attendees or JSON list")
    ] = None,
    page_size: Annotated[
        str | None, Option("--page-size", help="Page size a4/letter/oficio (default from config)")
    ] = None,
    edit_transcript: Annotated[
        bool, Option("--edit-transcript", help="Re-extract from transcript.txt in --out")
    ] = False,
    review: Annotated[
        bool, Option("--review", help="Re-render PDF from acta.json in --out")
    ] = False,
    transcript_file: Annotated[
        Path | None, Option("--transcript", help="Explicit transcript file for --edit-transcript")
    ] = None,
    json_file: Annotated[
        Path | None, Option("--acta-json", help="Explicit acta.json for --review")
    ] = None,
) -> None:
    """Run audio → acta pipeline.

    Examples:
        amnesia run audio.mp3 --dept "Célula de Capacitación" -o ./output/
        amnesia run audio.mp3 --dept "Célula de Infraestructura" -o ./output/
        amnesia run --edit-transcript -o ./output/
        amnesia run --review -o ./output/
    """
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")
    if out is None:
        out = _default_out_dir()

    # Validate mutually exclusive
    if edit_transcript and review:
        typer.echo("error: --edit-transcript and --review are mutually exclusive", err=True)
        raise typer.Exit(code=2)

    config = _resolve_config(
        titulo=titulo,
        fecha=fecha,
        asistentes=asistentes,
        department=dept,
        page_size=page_size,
        organization=None,
    )

    out.mkdir(parents=True, exist_ok=True)

    if review:
        # Re-render only
        jpath = json_file or (out / "acta.json")
        if not jpath.exists():
            typer.echo(f"error: acta.json not found at {jpath}", err=True)
            raise typer.Exit(code=1)
        # Need acta_id from existing pdf name? Generate new or reuse
        # Try to infer from existing pdf or use uuid
        acta_id = uuid.uuid4().hex[:8]
        # If there's already a pdf, keep its id part? Not critical
        typer.echo(f"Re-rendering PDF from {jpath} with department={config.department}")
        result = run_review(
            json_path=jpath, out_dir=out, config=config, acta_id=acta_id, progress=_cli_progress
        )
        typer.echo(f"PDF re-rendered: {result['pdf']}")
        return

    if edit_transcript:
        tpath = transcript_file or (out / "transcript.txt")
        if not tpath.exists():
            typer.echo(f"error: transcript.txt not found at {tpath}", err=True)
            raise typer.Exit(code=1)
        typer.echo(f"Re-extracting from transcript {tpath} (dept={config.department})")
        result = run_edit_transcript(
            transcript_path=tpath, out_dir=out, config=config, progress=_cli_progress
        )
        typer.echo(f"Done: PDF={result['pdf']}")
        return

    # Normal full pipeline
    if audio is None:
        typer.echo("error: audio file required (or use --edit-transcript/--review)", err=True)
        raise typer.Exit(code=2)
    if not audio.exists():
        typer.echo(f"error: audio file not found: {audio}", err=True)
        raise typer.Exit(code=1)

    typer.echo(f"Running pipeline: audio={audio} dept={config.department} out={out}")
    result = run_pipeline(audio_path=audio, out_dir=out, config=config, progress=_cli_progress)
    typer.echo(f"Done: PDF={result['pdf']} (transcript/json stored in history)")


history_app = typer.Typer(
    name="history", help="View and manage previous transcriptions", no_args_is_help=True
)
config_app = typer.Typer(name="config", help="Show and manage config", no_args_is_help=True)
app.add_typer(history_app)
app.add_typer(config_app)


@history_app.command("list")
def history_list(
    limit: Annotated[int, Option("--limit", "-n", help="Max entries to show")] = 20,
) -> None:
    """List previous transcriptions."""
    from amnesia.core import history as history_mod

    entries = history_mod.list_entries(limit=limit)
    if not entries:
        typer.echo("No history yet.")
        return
    typer.echo(f"{'ID':<10} {'FECHA':<12} {'DEPT':<28} {'MODEL':<35} {'PDF'}")
    typer.echo("-" * 120)
    for e in entries:
        dept_short = (e.department[:26] + "..") if len(e.department) > 28 else e.department
        model_short = (e.llm_model[:33] + "..") if len(e.llm_model) > 35 else e.llm_model
        typer.echo(f"{e.id:<10} {e.fecha!s:<12} {dept_short:<28} {model_short:<35} {e.out_pdf}")


@history_app.command("show")
def history_show(
    entry_id: Annotated[str, Argument(help="History entry ID (8 chars)")],
    transcript: Annotated[bool, Option("--transcript", help="Show transcript")] = False,
    json_out: Annotated[bool, Option("--json", help="Show acta.json")] = False,
) -> None:
    """Show details for a history entry."""
    from amnesia.core import history as history_mod

    meta = history_mod.get_entry(entry_id)
    if not meta:
        # try prefix match
        for e in history_mod.list_entries(limit=1000):
            if e.id.startswith(entry_id):
                meta = history_mod.get_entry(e.id)
                break
    if not meta:
        typer.echo(f"error: entry not found: {entry_id}", err=True)
        raise typer.Exit(code=1)
    if transcript:
        p = Path(meta.transcript_path)
        if p.exists():
            typer.echo(p.read_text(encoding="utf-8"))
        else:
            typer.echo(f"transcript not found: {p}", err=True)
            raise typer.Exit(code=1)
        return
    if json_out:
        p = Path(meta.json_path)
        if p.exists():
            typer.echo(p.read_text(encoding="utf-8"))
        else:
            typer.echo(json.dumps(meta.acta_data.model_dump(), indent=2, ensure_ascii=False))
        return
    typer.echo(f"ID: {meta.id}")
    typer.echo(f"Created: {meta.created_at}  Updated: {meta.updated_at}")
    typer.echo(
        f"Dept: {meta.config.department}  Fecha: {meta.config.fecha}  Page: {meta.config.page_size}"
    )
    typer.echo(
        f"Asistentes: {', '.join(meta.config.asistentes) if meta.config.asistentes else '(none)'}"
    )
    typer.echo(
        f"Whisper: {meta.whisper_model}/{meta.whisper_language} ({meta.whisper_device}, {meta.whisper_compute_type})"
    )
    typer.echo(f"LLM: {meta.llm_model}")
    typer.echo(f"Audio: {meta.audio_path} ({meta.audio_filename})")
    typer.echo(f"Transcript: {meta.transcript_path}")
    typer.echo(f"JSON: {meta.json_path}")
    typer.echo(f"PDF: {meta.out_pdf}")
    try:
        t = (
            Path(meta.transcript_path).read_text(encoding="utf-8")
            if Path(meta.transcript_path).exists()
            else ""
        )
        typer.echo(
            f"\nTranscript preview ({len(t)} chars):\n{t[:800]}{'...' if len(t) > 800 else ''}"
        )
        typer.echo(f"\nActa JSON preview:\n{meta.acta_data.model_dump_json(indent=2)[:1200]}")
    except Exception:
        pass


@history_app.command("delete")
def history_delete(
    entry_id: Annotated[str, Argument(help="History entry ID")],
    force: Annotated[bool, Option("--force", "-f", help="Skip confirmation")] = False,
) -> None:
    """Delete a history entry and its files (audio+transcript+json+pdf)."""
    from amnesia.core import history as history_mod

    # prefix match
    actual_id = entry_id
    meta = history_mod.get_entry(entry_id)
    if not meta:
        for e in history_mod.list_entries(limit=1000):
            if e.id.startswith(entry_id):
                actual_id = e.id
                break
        meta = history_mod.get_entry(actual_id) if actual_id else None
    if not meta:
        typer.echo(f"error: entry not found: {entry_id}", err=True)
        raise typer.Exit(code=1)
    if not force:
        typer.confirm(
            f"Delete entry {actual_id} ({meta.config.department}, {meta.config.fecha})?", abort=True
        )
    ok = history_mod.delete_entry(actual_id)
    if ok:
        typer.echo(f"Deleted {actual_id}")
    else:
        typer.echo(f"Failed to delete {actual_id}", err=True)
        raise typer.Exit(code=1)


@history_app.command("regenerate")
def history_regenerate(
    entry_id: Annotated[str, Argument(help="History entry ID")],
    model: Annotated[
        str | None, Option("--model", help="OpenRouter model to use (overrides entry model)")
    ] = None,
) -> None:
    """Re-generate AI extraction for entry (mutates original, keeps same ID). Uses stored transcript."""
    from amnesia.core.pipeline import regenerate_entry

    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")
    # prefix match
    from amnesia.core import history as history_mod

    actual_id = entry_id
    if not history_mod.get_entry(entry_id):
        for e in history_mod.list_entries(limit=1000):
            if e.id.startswith(entry_id):
                actual_id = e.id
                break
    typer.echo(f"Regenerating entry {actual_id} with model={model or '(keep)'}...")
    result = regenerate_entry(entry_id=actual_id, llm_model=model, progress=_cli_progress)
    typer.echo(f"Done: PDF={result['pdf']}")


@history_app.command("retranscribe")
def history_retranscribe(
    entry_id: Annotated[str, Argument(help="History entry ID")],
    model: Annotated[
        str | None, Option("--model", help="OpenRouter model for re-extract after transcribe")
    ] = None,
) -> None:
    """Re-transcribe audio for entry (mutates original). Uses stored audio copy."""
    from amnesia.core.pipeline import retranscribe_entry

    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")
    from amnesia.core import history as history_mod

    actual_id = entry_id
    if not history_mod.get_entry(entry_id):
        for e in history_mod.list_entries(limit=1000):
            if e.id.startswith(entry_id):
                actual_id = e.id
                break
    typer.echo(f"Retranscribing entry {actual_id}...")
    result = retranscribe_entry(entry_id=actual_id, llm_model=model, progress=_cli_progress)
    typer.echo(f"Done: PDF={result['pdf']}")


@config_app.command("show")
def config_show() -> None:
    """Show current config."""
    s = get_settings()
    typer.echo(f"openrouter_api_key={'***' if s.openrouter_api_key else '(empty)'}")
    typer.echo(f"openrouter_model={s.openrouter_model}")
    typer.echo(f"whisper_model={s.whisper_model}")
    typer.echo(f"whisper_language={s.whisper_language}")
    typer.echo(f"whisper_device={s.whisper_device}")
    typer.echo(f"whisper_compute_type={s.whisper_compute_type}")
    typer.echo(f"organization={s.organization}")
    typer.echo(f"department={s.department}")
    typer.echo(f"page_size={s.page_size}")
    typer.echo(f"default_output_dir={s.default_output_dir} -> {s.effective_default_output_dir}")
    typer.echo(f"history_dir={s.history_dir or '(default)'} -> {s.effective_history_dir}")


@app.callback()
def _callback() -> None:
    pass
