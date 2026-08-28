from __future__ import annotations

import json
from datetime import date
from pathlib import Path
from unittest.mock import patch

import pytest

from amnesia_tui.services.runner import (
    build_acta_config,
    discover_departments,
    parse_asistentes,
    parse_fecha,
    run_from_form,
)
from amnesia_tui.widgets.asistentes_input import format_asistentes, parse_asistentes_input


def test_discover_departments_contains_placeholders() -> None:
    depts = discover_departments()
    assert "Célula de Capacitación" in depts
    assert "Célula de Infraestructura" in depts
    assert "Célula de Proyecto" in depts
    assert "Célula de Difusión" in depts
    assert len(depts) >= 4


def test_parse_asistentes_variants() -> None:
    assert parse_asistentes("") == []
    assert parse_asistentes(None) == []  # type: ignore[arg-type]
    assert parse_asistentes("Alice, Bob") == ["Alice", "Bob"]
    assert parse_asistentes("Alice,  , Bob") == ["Alice", "Bob"]
    assert parse_asistentes('["Alice","Bob"]') == ["Alice", "Bob"]
    assert parse_asistentes_input("Alice, Bob") == ["Alice", "Bob"]
    assert format_asistentes(["Alice", "Bob"]) == "Alice, Bob"


def test_parse_fecha() -> None:
    assert parse_fecha("2026-05-05") == date(2026, 5, 5)
    assert parse_fecha("05-05-2026") == date(2026, 5, 5)
    assert parse_fecha("") == date.today()
    assert parse_fecha(None) == date.today()  # type: ignore[arg-type]


def test_build_acta_config_defaults() -> None:
    cfg = build_acta_config(
        titulo=None, fecha=None, asistentes_raw=None, department=None, page_size=None
    )
    assert cfg.titulo == "ACTA DE REUNIÓN"
    assert cfg.organizacion == "GIIA"
    assert cfg.department in discover_departments()
    assert cfg.page_size == "letter"
    assert cfg.asistentes == []


def test_build_acta_config_with_values() -> None:
    cfg = build_acta_config(
        titulo="My Acta",
        fecha="2026-05-05",
        asistentes_raw="Alice, Bob",
        department="Célula de Infraestructura",
        page_size="a4",
    )
    # Titulo is always fixed per spec
    assert cfg.titulo == "ACTA DE REUNIÓN"
    assert cfg.fecha == date(2026, 5, 5)
    assert cfg.asistentes == ["Alice", "Bob"]
    assert cfg.department == "Célula de Infraestructura"
    assert cfg.page_size == "a4"


def test_build_acta_config_legacy_dept_maps() -> None:
    cfg = build_acta_config(
        titulo="My Acta",
        fecha="2026-05-05",
        asistentes_raw="Alice, Bob",
        department="dept2",
        page_size="a4",
    )
    assert cfg.department == "Célula de Infraestructura"


def test_run_from_form_full_mocked(tmp_path: Path) -> None:
    audio = tmp_path / "audio.mp3"
    audio.write_bytes(b"fake")
    out = tmp_path / "out"

    with (
        patch("amnesia_tui.services.runner.run_pipeline") as mock_run,
    ):
        mock_run.return_value = {"pdf": str(out / "acta.pdf"), "transcript": "t", "json": "j"}
        result = run_from_form(
            audio_path=audio,
            out_dir=out,
            titulo="T",
            fecha="2026-05-05",
            asistentes_raw="Alice, Bob",
            department="Célula de Capacitación",
            page_size="letter",
            model="",
        )
        assert result["pdf"] == str(out / "acta.pdf")
        mock_run.assert_called_once()
        kwargs = mock_run.call_args.kwargs
        assert kwargs["config"].department == "Célula de Capacitación"
        assert kwargs["config"].asistentes == ["Alice", "Bob"]


def test_run_from_form_with_model_override(tmp_path: Path) -> None:
    audio = tmp_path / "audio.mp3"
    audio.write_bytes(b"fake")
    out = tmp_path / "out"

    with patch("amnesia_tui.services.runner.run_pipeline") as mock_run:
        mock_run.return_value = {"pdf": "p", "transcript": "t", "json": "j"}
        run_from_form(
            audio_path=audio,
            out_dir=out,
            titulo="T",
            fecha="2026-05-05",
            asistentes_raw="",
            department="Célula de Capacitación",
            page_size="letter",
            model="custom-model",
        )
        # Should patch settings and call run_pipeline
        assert mock_run.called


def test_run_from_form_missing_audio_raises(tmp_path: Path) -> None:
    with pytest.raises(FileNotFoundError):
        run_from_form(
            audio_path=Path("/nonexistent/audio.mp3"),
            out_dir=tmp_path,
            titulo="T",
            fecha="2026-05-05",
            asistentes_raw="",
            department="Célula de Capacitación",
            page_size="letter",
            model="",
        )


def test_run_from_form_edit_transcript(tmp_path: Path) -> None:
    out = tmp_path / "out"
    out.mkdir()
    (out / "transcript.txt").write_text("edited transcript")
    with patch("amnesia_tui.services.runner.run_edit_transcript") as mock:
        mock.return_value = {"pdf": "p", "json": "j"}
        run_from_form(
            audio_path=None,
            out_dir=out,
            titulo="T",
            fecha="2026-05-05",
            asistentes_raw="",
            department="Célula de Capacitación",
            page_size="letter",
            model="",
            edit_transcript=True,
        )
        mock.assert_called_once()


def test_run_from_form_review(tmp_path: Path) -> None:
    out = tmp_path / "out"
    out.mkdir()
    (out / "acta.json").write_text(json.dumps({"temas_tratados": [], "tareas": [], "acuerdos": []}))
    (out / "transcript.txt").write_text("hello")
    with patch("amnesia_tui.services.runner.run_review") as mock:
        mock.return_value = {"pdf": "p", "json": "j"}
        run_from_form(
            audio_path=None,
            out_dir=out,
            titulo="T",
            fecha="2026-05-05",
            asistentes_raw="",
            department="Célula de Capacitación",
            page_size="letter",
            model="",
            review=True,
        )
        mock.assert_called_once()


@pytest.mark.asyncio
async def test_tui_app_form_widgets() -> None:
    from amnesia_tui.app import AmnesiaTUIApp

    app = AmnesiaTUIApp()
    async with app.run_test() as pilot:
        await pilot.pause()
        # Required selectors per task — main form minimal
        dept = app.query_one("#department")
        assert dept is not None
        opts = [v for _, v in dept._options] if hasattr(dept, "_options") else []
        assert "Célula de Capacitación" in opts or dept.value == "Célula de Capacitación"
        assert "Célula de Difusión" in opts or "Célula de Difusión" in str(dept.value)

        audio = app.query_one("#audio")
        assert audio is not None

        asist = app.query_one("#asistentes")
        assert asist is not None
        assert "Alice" in asist.placeholder or "comma" in asist.placeholder.lower()

        fecha = app.query_one("#fecha")
        assert fecha is not None

        # Run button
        run_btn = app.query_one("#run")
        assert run_btn is not None
        # Config and History buttons (new spec)
        cfg_btn = app.query_one("#config")
        assert cfg_btn is not None
        hist_btn = app.query_one("#history")
        assert hist_btn is not None

        # Titulo is always fixed, not editable in main form
        with pytest.raises(Exception):
            app.query_one("#titulo")
        # Page size and model are now in Config screen, not main form
        with pytest.raises(Exception):
            app.query_one("#page_size")
        with pytest.raises(Exception):
            app.query_one("#model")
        with pytest.raises(Exception):
            app.query_one("#outdir")


@pytest.mark.asyncio
async def test_tui_app_config_screen_widgets() -> None:
    from amnesia_tui.screens.config_screen import ConfigScreen

    screen = ConfigScreen()
    # Use app to host screen
    from amnesia_tui.app import AmnesiaTUIApp

    app = AmnesiaTUIApp()
    async with app.run_test() as pilot:
        await pilot.pause()
        app.push_screen(screen)
        await pilot.pause()
        # Check config fields exist
        assert screen.query_one("#cfg_model") is not None
        assert screen.query_one("#cfg_page_size") is not None
        assert screen.query_one("#cfg_whisper_model") is not None
        assert screen.query_one("#cfg_outdir") is not None
        assert screen.query_one("#cfg_department") is not None
        assert screen.query_one("#cfg_api_key") is not None
        app.pop_screen()
        await pilot.pause()


@pytest.mark.asyncio
async def test_tui_app_validation_no_audio() -> None:
    from amnesia_tui.app import AmnesiaTUIApp

    app = AmnesiaTUIApp()
    async with app.run_test() as pilot:
        await pilot.pause()
        # Direct validation should return error for missing audio
        data = app._collect_form()
        err = app._validate(data)
        assert err is not None
        assert "Audio" in err or "audio" in err.lower()
        # After setting audio, no error
        app.query_one("#audio").value = __file__
        data2 = app._collect_form()
        err2 = app._validate(data2)
        assert err2 is None


def test_tui_main_help(capsys) -> None:
    import sys

    from amnesia_tui.main import run

    orig = sys.argv[:]
    try:
        sys.argv = ["amnesia-tui", "--help"]
        run()
        out = capsys.readouterr().out
        assert "Amnesia TUI" in out
        assert "department" in out.lower() or "template" in out.lower()
        assert "audio" in out.lower()
        assert "asistentes" in out.lower() or "asistente" in out.lower()
        assert "model" in out.lower()
    finally:
        sys.argv = orig
