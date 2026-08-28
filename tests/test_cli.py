from __future__ import annotations

from pathlib import Path
from unittest.mock import patch

from typer.testing import CliRunner

from amnesia.core.schemas import ActaData
from amnesia_cli.main import app

runner = CliRunner()


def test_help_shows_run() -> None:
    result = runner.invoke(app, ["--help"])
    assert result.exit_code == 0
    assert "run" in result.output


def test_run_help_shows_flags() -> None:
    result = runner.invoke(app, ["run", "--help"])
    assert result.exit_code == 0
    assert "--dept" in result.output
    assert "--out" in result.output
    assert "--edit-transcript" in result.output
    assert "--review" in result.output


def test_run_review_missing_json_fails(tmp_path: Path) -> None:
    result = runner.invoke(app, ["run", "--review", "--out", str(tmp_path)])
    assert result.exit_code == 1
    assert "acta.json not found" in result.output


def test_run_edit_transcript_missing_fails(tmp_path: Path) -> None:
    result = runner.invoke(app, ["run", "--edit-transcript", "--out", str(tmp_path)])
    assert result.exit_code == 1
    assert "transcript.txt not found" in result.output


def test_run_review_success(tmp_path: Path) -> None:
    acta = ActaData(
        temas_tratados=[{"titulo": "T", "descripcion": "D"}],
        tareas=[{"descripcion": "task"}],
        acuerdos=[{"titulo": "A", "descripcion": "D"}],
    )
    jpath = tmp_path / "acta.json"
    jpath.write_text(acta.model_dump_json(indent=2))
    (tmp_path / "transcript.txt").write_text("hello")

    with patch(
        "amnesia_cli.main.run_review", return_value={"pdf": str(tmp_path / "out.pdf")}
    ) as mock:
        result = runner.invoke(app, ["run", "--review", "--out", str(tmp_path)])
        assert result.exit_code == 0
        mock.assert_called_once()


def test_run_edit_transcript_success(tmp_path: Path) -> None:
    (tmp_path / "transcript.txt").write_text("hola transcript")
    with patch(
        "amnesia_cli.main.run_edit_transcript", return_value={"pdf": "x", "json": "y"}
    ) as mock:
        result = runner.invoke(app, ["run", "--edit-transcript", "--out", str(tmp_path)])
        assert result.exit_code == 0
        mock.assert_called_once()


def test_run_full_pipeline_mocked(tmp_path: Path) -> None:
    audio = tmp_path / "audio.mp3"
    audio.write_bytes(b"fake audio")
    out = tmp_path / "out"
    with patch(
        "amnesia_cli.main.run_pipeline", return_value={"pdf": "p", "transcript": "t", "json": "j"}
    ) as mock:
        result = runner.invoke(
            app, ["run", str(audio), "--dept", "Célula de Capacitación", "--out", str(out)]
        )
        assert result.exit_code == 0
        mock.assert_called_once()
        kwargs = mock.call_args.kwargs
        assert kwargs["config"].department == "Célula de Capacitación"


def test_run_full_pipeline_legacy_dept(tmp_path: Path) -> None:
    audio = tmp_path / "audio.mp3"
    audio.write_bytes(b"fake audio")
    out = tmp_path / "out"
    with patch(
        "amnesia_cli.main.run_pipeline", return_value={"pdf": "p", "transcript": "t", "json": "j"}
    ) as mock:
        result = runner.invoke(app, ["run", str(audio), "--dept", "dept1", "--out", str(out)])
        assert result.exit_code == 0
        mock.assert_called_once()
        kwargs = mock.call_args.kwargs
        assert kwargs["config"].department == "Célula de Capacitación"
