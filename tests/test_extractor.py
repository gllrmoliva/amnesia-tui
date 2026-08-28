from __future__ import annotations

from datetime import date

from amnesia.core.extractor import build_context, merge_with_manual
from amnesia.core.schemas import ActaConfig, ActaData


def _extracted() -> ActaData:
    return ActaData(
        temas_tratados=[{"titulo": "Tema", "descripcion": "Desc"}],
        tareas=[{"descripcion": "Tarea"}],
        acuerdos=[{"titulo": "Acuerdo", "descripcion": "Desc"}],
        secretario_detectado="Detected Sec",
        moderador_detectado="Detected Mod",
        asistentes_detectados=["A", "B"],
    )


def test_merge_uses_manual_attendees_over_detected() -> None:
    cfg = ActaConfig(
        titulo="T",
        organizacion="O",
        fecha=date(2026, 5, 5),
        asistentes=["Manual Uno", "Manual Dos"],
    )
    merged = merge_with_manual(_extracted(), cfg)
    assert merged["asistentes"] == ["Manual Uno", "Manual Dos"]
    assert merged["secretario"] == "Detected Sec"
    assert merged["moderador"] == "Detected Mod"


def test_merge_uses_manual_secretary_when_present() -> None:
    cfg = ActaConfig(
        titulo="T",
        organizacion="O",
        fecha=date(2026, 5, 5),
        asistentes=[],
        secretario="Manual Sec",
    )
    merged = merge_with_manual(_extracted(), cfg)
    assert merged["secretario"] == "Manual Sec"


def test_build_context_uses_no_provisto_for_empty() -> None:
    cfg = ActaConfig(titulo="T", organizacion="GIIA", fecha=date(2026, 5, 5), asistentes=[])
    ctx = build_context("hola transcript", cfg)
    assert ctx.manual_secretary == ""
    assert ctx.manual_moderator == ""
    assert ctx.manual_attendees == []
    assert ctx.organization == "GIIA"
    assert ctx.cell_name == "T"
    # prompts will convert to (no provisto)
    from amnesia.core.llm.prompts import build_user_prompt

    prompt = build_user_prompt(ctx)
    assert "(no provisto)" in prompt
    assert "GIIA" in prompt


def test_build_context_passes_secretary_moderator() -> None:
    cfg = ActaConfig(
        titulo="Celula",
        organizacion="GIIA",
        fecha=date(2026, 5, 5),
        asistentes=["Alice"],
        secretario="Bob",
        moderador="Carol",
    )
    ctx = build_context("text", cfg)
    assert ctx.manual_secretary == "Bob"
    assert ctx.manual_moderator == "Carol"
    assert ctx.manual_attendees == ["Alice"]
