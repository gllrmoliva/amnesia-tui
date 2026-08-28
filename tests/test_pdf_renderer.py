from __future__ import annotations

import threading
import time
from datetime import date
from typing import Literal

import pytest

from amnesia.core.pdf_renderer import render_html, render_pdf
from amnesia.core.schemas import ActaConfig


def _config(page_size: Literal["a4", "letter", "oficio"] = "letter") -> ActaConfig:
    return ActaConfig(
        titulo="ACTA DE REUNIÓN – Célula de Capacitación",
        organizacion="GIIA",
        fecha=date(2026, 5, 5),
        asistentes=["Carlos Álvarez", "Valentín Álvarez"],
        secretario="",
        moderador="",
        department="Célula de Capacitación",
        page_size=page_size,
    )


def _ctx(page_size: Literal["a4", "letter", "oficio"] = "letter") -> dict:
    cfg = _config(page_size)
    return {
        "titulo": cfg.titulo,
        "organizacion": cfg.organizacion,
        "fecha": cfg.fecha,
        "asistentes": cfg.asistentes,
        "secretario": cfg.secretario,
        "moderador": cfg.moderador,
        "department": cfg.department,
        "page_size": cfg.page_size,
        "temas_tratados": [],
        "tareas": [],
        "acuerdos": [],
    }


def test_render_html_includes_attendees() -> None:
    cfg = _config()
    context = {
        "titulo": cfg.titulo,
        "organizacion": cfg.organizacion,
        "fecha": cfg.fecha,
        "asistentes": cfg.asistentes,
        "secretario": cfg.secretario,
        "moderador": cfg.moderador,
        "department": cfg.department,
        "page_size": cfg.page_size,
        "temas_tratados": [{"titulo": "Tema A", "descripcion": "Desc A"}],
        "tareas": [{"descripcion": "Tarea 1"}],
        "acuerdos": [{"titulo": "Acuerdo 1", "descripcion": "Desc 1"}],
    }
    html = render_html(context)
    assert "Carlos Álvarez" in html
    assert "TEMAS TRATADOS" in html
    assert "ACUERDOS" in html
    assert "TAREAS" in html


def test_render_pdf_starts_with_pdf_magic() -> None:
    context = _ctx()
    pdf = render_pdf(context)
    assert pdf[:4] == b"%PDF"
    assert len(pdf) > 1000


@pytest.mark.parametrize(
    ("page_size", "expected"),
    [
        ("a4", "size: A4"),
        ("letter", "size: letter"),
        ("oficio", "size: 215.9mm 342.9mm"),
    ],
)
def test_render_html_respects_page_size(
    page_size: Literal["a4", "letter", "oficio"], expected: str
) -> None:
    cfg = _config(page_size=page_size)
    context = {
        "titulo": cfg.titulo,
        "organizacion": cfg.organizacion,
        "fecha": cfg.fecha,
        "asistentes": cfg.asistentes,
        "secretario": cfg.secretario,
        "moderador": cfg.moderador,
        "department": cfg.department,
        "page_size": cfg.page_size,
        "temas_tratados": [],
        "tareas": [],
        "acuerdos": [],
    }
    html = render_html(context)
    assert expected in html


def test_render_pdf_serialises_concurrent_calls() -> None:
    ctx = _ctx()
    single_start = time.perf_counter()
    single_pdf = render_pdf(ctx)
    single_dur = time.perf_counter() - single_start
    assert single_pdf[:4] == b"%PDF"

    n = 3
    results: list[bytes] = [b""] * n

    def worker(i: int) -> None:
        results[i] = render_pdf(ctx)

    threads = [threading.Thread(target=worker, args=(i,)) for i in range(n)]
    t0 = time.perf_counter()
    for t in threads:
        t.start()
    for t in threads:
        t.join()
    parallel_dur = time.perf_counter() - t0

    assert all(r[:4] == b"%PDF" for r in results)
    assert parallel_dur >= single_dur * (n - 1) * 0.6, (
        f"Parallel calls ({parallel_dur:.2f}s) too fast vs single ({single_dur:.2f}s); lock not serialising"
    )


def test_render_html_hides_secretario_when_empty() -> None:
    cfg = _config()
    ctx = {
        "titulo": cfg.titulo,
        "organizacion": cfg.organizacion,
        "fecha": cfg.fecha,
        "asistentes": cfg.asistentes,
        "secretario": "",
        "moderador": "",
        "department": cfg.department,
        "page_size": cfg.page_size,
        "temas_tratados": [],
        "tareas": [],
        "acuerdos": [],
    }
    html = render_html(ctx)
    # secretario/moderador lines are conditionally rendered {% if secretario %}
    assert "Secretario" not in html
    assert "Moderador" not in html


def test_render_html_with_logos_department() -> None:
    # Célula de Capacitación has placeholder pngs
    ctx = _ctx()
    html = render_html(ctx)
    # Should embed data:image/png;base64 or hide placeholder, but not error
    assert "header-logos" in html


def test_render_html_with_all_departments() -> None:
    for dept in [
        "Célula de Capacitación",
        "Célula de Infraestructura",
        "Célula de Proyecto",
        "Célula de Difusión",
    ]:
        cfg = ActaConfig(
            titulo="ACTA",
            organizacion="GIIA",
            fecha=date(2026, 5, 5),
            asistentes=[],
            department=dept,
            page_size="letter",
        )
        ctx = {
            "titulo": cfg.titulo,
            "organizacion": cfg.organizacion,
            "fecha": cfg.fecha,
            "asistentes": cfg.asistentes,
            "secretario": "",
            "moderador": "",
            "department": cfg.department,
            "page_size": cfg.page_size,
            "temas_tratados": [],
            "tareas": [],
            "acuerdos": [],
        }
        html = render_html(ctx)
        assert "header-logos" in html


def test_render_lock_exists() -> None:
    import amnesia.core.pdf_renderer as mod

    assert hasattr(mod, "_render_lock")
    assert isinstance(mod._render_lock, type(threading.Lock()))
