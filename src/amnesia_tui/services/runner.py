from __future__ import annotations

import json
from collections.abc import Callable
from datetime import date, datetime
from pathlib import Path

from amnesia.core.config import get_settings
from amnesia.core.pipeline import ProgressCallback, run_edit_transcript, run_pipeline, run_review
from amnesia.core.schemas import ActaConfig


def parse_asistentes(raw: str | None) -> list[str]:
    if not raw or not raw.strip():
        return []
    if raw.strip().startswith("["):
        try:
            data = json.loads(raw)
            if isinstance(data, list):
                return [str(s).strip() for s in data if str(s).strip()]
        except Exception:
            pass
    return [s.strip() for s in raw.split(",") if s.strip()]


def parse_fecha(raw: str | None) -> date:
    if not raw or not raw.strip():
        return date.today()
    raw = raw.strip()
    try:
        return date.fromisoformat(raw)
    except ValueError:
        return datetime.strptime(raw, "%d-%m-%Y").date()


def build_acta_config(
    *,
    titulo: str | None = None,
    fecha: str | None = None,
    asistentes_raw: str | None = None,
    department: str | None = None,
    page_size: str | None = None,
    organization: str | None = None,
) -> ActaConfig:
    settings = get_settings()
    fecha_val = parse_fecha(fecha)
    asist_list = parse_asistentes(asistentes_raw)
    dept_val = department or settings.department or "Célula de Capacitación"
    # Normalize legacy names
    dept_val = _LEGACY_DEPT_MAP.get(dept_val, dept_val)
    # Titulo always fixed per spec
    return ActaConfig(
        titulo="ACTA DE REUNIÓN",
        organizacion=organization or settings.organization or "GIIA",
        fecha=fecha_val,
        asistentes=asist_list,
        secretario="",
        moderador="",
        department=dept_val,
        page_size=page_size or settings.page_size or "letter",  # type: ignore[arg-type]
    )


_CANONICAL_DEPARTMENTS = [
    "Célula de Capacitación",
    "Célula de Infraestructura",
    "Célula de Proyecto",
    "Célula de Difusión",
]

# Legacy mapping for backward compatibility (dept1..dept4 -> new names)
_LEGACY_DEPT_MAP = {
    "dept1": "Célula de Capacitación",
    "dept2": "Célula de Infraestructura",
    "dept3": "Célula de Proyecto",
    "dept4": "Célula de Difusión",
}


def discover_departments() -> list[str]:
    """Scan assets/logos/* for department dirs.

    Returns sorted list of department names. Prefers filesystem discovery,
    but normalizes legacy dept1..dept4 names to new canonical names.
    Falls back to canonical list if no dirs found.
    """
    repo_root = Path(__file__).resolve().parents[3]
    candidates = [
        repo_root / "assets" / "logos",
        Path(__file__).resolve().parents[2] / "assets" / "logos",
    ]
    depts: set[str] = set()
    for base in candidates:
        if base.exists():
            for p in base.iterdir():
                if p.is_dir():
                    name = p.name
                    # Map legacy names to canonical if encountered
                    name = _LEGACY_DEPT_MAP.get(name, name)
                    depts.add(name)
    if not depts:
        depts = set(_CANONICAL_DEPARTMENTS)
    # Ensure all canonical are represented even if some dirs missing due to legacy?
    # But if depts contains only some, return as discovered sorted.
    return sorted(depts)


def run_from_form(
    *,
    audio_path: Path | None,
    out_dir: Path | None = None,
    titulo: str | None = None,
    fecha: str | None = None,
    asistentes_raw: str | None = None,
    department: str | None = None,
    page_size: str | None = None,
    model: str | None = None,
    edit_transcript: bool = False,
    review: bool = False,
    progress: ProgressCallback | Callable[[str], None] | None = None,
) -> dict:
    """Thin wrapper for TUI — delegates to core pipeline.
    out_dir defaults to Settings.default_output_dir; titulo fixed; model via pipeline llm_model param.
    """
    settings = get_settings()
    if out_dir is None:
        out_dir = settings.effective_default_output_dir
    else:
        out_dir = Path(out_dir)
    config = build_acta_config(
        titulo=titulo,
        fecha=fecha,
        asistentes_raw=asistentes_raw,
        department=department,
        page_size=page_size,
    )
    out_dir.mkdir(parents=True, exist_ok=True)

    if review:
        jpath = out_dir / "acta.json"
        return run_review(json_path=jpath, out_dir=out_dir, config=config, progress=progress)  # type: ignore[arg-type]
    if edit_transcript:
        tpath = out_dir / "transcript.txt"
        return run_edit_transcript(
            transcript_path=tpath, out_dir=out_dir, config=config, progress=progress
        )  # type: ignore[arg-type]

    if audio_path is None or not audio_path.exists():
        raise FileNotFoundError(f"Audio file not found: {audio_path}")

    # model passed directly to pipeline (no patch needed)
    clean_model = model.strip() if model and model.strip() else None
    return run_pipeline(
        audio_path=audio_path,
        out_dir=out_dir,
        config=config,
        llm_model=clean_model,
        progress=progress,  # type: ignore[arg-type]
    )


def retranscribe_history_entry(
    entry_id: str,
    llm_model: str | None = None,
    progress: ProgressCallback | None = None,
) -> dict:
    from amnesia.core.pipeline import retranscribe_entry

    return retranscribe_entry(entry_id=entry_id, llm_model=llm_model, progress=progress)


def regenerate_history_entry(
    entry_id: str,
    llm_model: str | None = None,
    progress: ProgressCallback | None = None,
) -> dict:
    from amnesia.core.pipeline import regenerate_entry

    return regenerate_entry(entry_id=entry_id, llm_model=llm_model, progress=progress)


def save_edited_history_entry(
    entry_id: str,
    *,
    transcript_text: str | None = None,
    config: ActaConfig | None = None,
    acta_data=None,
) -> dict:
    from amnesia.core.pipeline import save_edited_entry

    return save_edited_entry(
        entry_id=entry_id,
        transcript_text=transcript_text,
        config=config,
        acta_data=acta_data,
    )
