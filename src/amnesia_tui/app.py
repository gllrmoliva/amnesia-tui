from __future__ import annotations

import contextlib
import logging
from datetime import date
from pathlib import Path
from typing import ClassVar

from textual.app import App, ComposeResult
from textual.containers import Horizontal, Vertical, VerticalScroll
from textual.widgets import (
    Button,
    Footer,
    Header,
    Input,
    Label,
    LoadingIndicator,
    ProgressBar,
    RichLog,
    Select,
    Static,
)

from amnesia.core.config import get_settings
from amnesia_tui.services.runner import build_acta_config, discover_departments
from amnesia_tui.widgets.asistentes_input import format_asistentes

logger = logging.getLogger(__name__)

_LEGACY_MAP = {
    "dept1": "Célula de Capacitación",
    "dept2": "Célula de Infraestructura",
    "dept3": "Célula de Proyecto",
    "dept4": "Célula de Difusión",
}


class AmnesiaTUIApp(App):
    CSS = """
    Screen {
        layout: vertical;
        layers: base overlay;
    }
    #form {
        height: auto;
        padding: 1 2;
        border: solid $primary;
        margin: 1 2;
    }
    #title {
        text-align: center;
        text-style: bold;
        color: $primary;
        margin: 1 0;
    }
    .row {
        height: 3;
        margin: 1 0;
    }
    .label {
        width: 18;
        content-align: right middle;
        margin-right: 1;
    }
    Input, Select {
        width: 1fr;
    }
    #asistentes, #audio {
        width: 1fr;
    }
    #buttons {
        height: auto;
        align: center middle;
        margin-top: 1;
    }
    #buttons Button {
        margin: 0 1;
    }
    #log {
        height: 12;
        border: solid $secondary;
        margin: 1 2;
        padding: 1;
    }
    #status {
        height: 3;
        margin: 1 2;
        text-align: center;
    }
    #overlay {
        layer: overlay;
        width: 100%;
        height: 100%;
        align: center middle;
        background: $background 70%;
        display: none;
    }
    #overlay_content {
        width: 60;
        min-width: 40;
        max-width: 85;
        height: auto;
        align: center middle;
        background: $surface;
        border: thick $primary;
        padding: 2 4;
    }
    #overlay_text {
        width: 1fr;
        height: 3;
        content-align: center middle;
        text-align: center;
        text-style: bold;
        color: $text;
        background: $surface;
        margin-top: 1;
    }
    #overlay_detail {
        width: 1fr;
        height: auto;
        text-align: center;
        color: $text-muted;
        margin-top: 1;
    }
    #progress {
        height: 1;
        margin: 1 0;
        width: 1fr;
    }
    #loader {
        height: 3;
        width: 1fr;
        content-align: center middle;
    }
    """

    BINDINGS: ClassVar[list[tuple[str, str, str]]] = [
        ("q", "quit", "Quit"),
        ("ctrl+s", "open_config", "Config"),
        ("ctrl+h", "open_history", "History"),
        ("ctrl+r", "run_pipeline", "Run"),
    ]

    def __init__(self, **kwargs):
        super().__init__(**kwargs)
        self._departments = discover_departments()
        self._settings = get_settings()
        self._pipeline_running = False
        self._last_browse_dir: Path = Path.cwd()

    def compose(self) -> ComposeResult:
        yield Header(show_clock=False)
        yield Static("Amnesia TUI — GIIA audio → acta PDF", id="title")
        with VerticalScroll():
            with Vertical(id="form"):
                # Department / template (per-acta, default from config)
                with Horizontal(classes="row"):
                    yield Label("Template (dept):", classes="label")
                    _dept_val = _LEGACY_MAP.get(
                        self._settings.department, self._settings.department
                    )
                    yield Select(
                        options=[(d, d) for d in self._departments],
                        value=_dept_val if _dept_val in self._departments else self._departments[0],
                        id="department",
                        allow_blank=False,
                    )
                # Audio
                with Horizontal(classes="row"):
                    yield Label("Audio file:", classes="label")
                    yield Input(placeholder="path/to/audio.m4a / .mp3 / .wav", id="audio")
                    yield Button("Browse", id="browse", variant="default")
                # Fecha
                with Horizontal(classes="row"):
                    yield Label("Fecha:", classes="label")
                    yield Input(
                        value=date.today().isoformat(),
                        placeholder="YYYY-MM-DD",
                        id="fecha",
                    )
                # Asistentes
                with Horizontal(classes="row"):
                    yield Label("Asistentes:", classes="label")
                    yield Input(
                        placeholder="Alice, Bob, Carol  (comma-separated)",
                        id="asistentes",
                    )

                with Horizontal(id="buttons"):
                    yield Button("Run pipeline", id="run", variant="primary")
                    yield Button("History", id="history", variant="default")
                    yield Button("Config", id="config", variant="default")

            yield Static("", id="status")
            yield RichLog(id="log", highlight=True, markup=True)
        with Vertical(id="overlay"), Vertical(id="overlay_content"):
            yield LoadingIndicator(id="loader")
            yield Static("Step 1/4: Cleaning audio...", id="overlay_text")
            yield ProgressBar(id="progress", total=4, show_eta=False)
            yield Static("", id="overlay_detail")
        yield Footer()

    def on_mount(self) -> None:
        self.query_one("#overlay").display = False
        self.query_one("#log").write("[dim]Ready — fill the form and press Run[/]")
        self.query_one("#log").write(
            f"[dim]Output dir (config): {self._settings.effective_default_output_dir}  Page: {self._settings.page_size}  Model: {self._settings.openrouter_model}[/]"
        )

    def action_open_config(self) -> None:
        self._open_config()

    def action_open_history(self) -> None:
        self._open_history()

    def action_run_pipeline(self) -> None:
        self._trigger_run()

    def on_button_pressed(self, event: Button.Pressed) -> None:
        btn = event.button.id
        if btn == "run":
            self._trigger_run()
        elif btn == "config":
            self._open_config()
        elif btn == "history":
            self._open_history()
        elif btn == "browse":
            self._browse_audio()

    def _open_config(self) -> None:
        from amnesia_tui.screens.config_screen import ConfigScreen

        def _on_close(saved: bool | None) -> None:
            # Reload settings
            get_settings.cache_clear()
            self._settings = get_settings()
            # Update department default in form if needed? Keep current selection, but hint
            self.query_one("#log", RichLog).write(
                f"[dim]Config reloaded — output={self._settings.effective_default_output_dir} page={self._settings.page_size} model={self._settings.openrouter_model} whisp={self._settings.whisper_model}/{self._settings.whisper_language}[/]"
            )
            # Update department Select default if current not set? Not auto-change user selection
            self.notify("Config reloaded" if saved else "Config closed", timeout=2)

        self.push_screen(ConfigScreen(), _on_close)

    def _open_history(self) -> None:
        from amnesia_tui.screens.history_screen import HistoryScreen

        self.push_screen(HistoryScreen())

    def _browse_audio(self) -> None:
        from amnesia_tui.screens.file_picker import FilePickerScreen

        inp = self.query_one("#audio", Input)
        raw = inp.value.strip() if inp.value else ""
        start: Path
        if raw:
            p = Path(raw).expanduser()
            if not p.is_absolute():
                p = (Path.cwd() / p).resolve()
            if p.exists():
                if p.is_file():
                    start = p.parent
                elif p.is_dir():
                    start = p
                else:
                    start = self._last_browse_dir
            else:
                parent = p.parent
                start = parent if parent.exists() and parent.is_dir() else self._last_browse_dir
        else:
            start = self._last_browse_dir

        if not start.exists() or not start.is_dir():
            start = Path.cwd()

        self._last_browse_dir = start

        def _on_pick(path: Path | None) -> None:
            if path is None:
                return
            if path.is_dir():
                self._last_browse_dir = path
                self.notify(f"Selected directory: {path} — select a file", timeout=3)
                return
            inp.value = str(path)
            self._last_browse_dir = path.parent if path.parent.exists() else path
            self.notify(f"Selected: {path}", timeout=3)

        self.push_screen(FilePickerScreen(start_dir=start), _on_pick)

    def _collect_form(self) -> dict:
        def _val(selector: str) -> str:
            try:
                w = self.query_one(selector)
                if isinstance(w, Input):
                    return w.value.strip()
                if isinstance(w, Select):
                    return str(w.value or "").strip()
            except Exception:
                return ""
            return ""

        return {
            "department": _val("#department"),
            "audio": _val("#audio"),
            "fecha": _val("#fecha"),
            "asistentes": _val("#asistentes"),
        }

    def _validate(self, data: dict, *args, **kwargs) -> str | None:
        if not data.get("audio"):
            return "Audio file is required"
        p = Path(data["audio"])
        if not p.exists():
            return f"Audio file not found: {p}"
        if data.get("fecha"):
            try:
                from amnesia_tui.services.runner import parse_fecha

                parse_fecha(data["fecha"])
            except Exception:
                return f"Invalid fecha: {data['fecha']!r} (expected YYYY-MM-DD)"
        dept = data.get("department", "")
        dept_canonical = _LEGACY_MAP.get(dept, dept)
        if dept_canonical not in self._departments and dept not in self._departments:
            return f"Unknown department: {data.get('department')}"
        return None

    def _trigger_run(self) -> None:
        if self._pipeline_running:
            self.notify("Pipeline already running", severity="warning")
            return
        data = self._collect_form()
        err = self._validate(data)
        if err:
            self.query_one("#status", Static).update(f"[red]{err}[/]")
            self.query_one("#log", RichLog).write(f"[red]Validation: {err}[/]")
            self.notify(err, severity="error")
            return

        # Build ActaConfig for preview (titulo fixed, page_size from config)
        try:
            cfg = build_acta_config(
                fecha=data["fecha"],
                asistentes_raw=data["asistentes"],
                department=data["department"],
            )
        except Exception as e:
            self.query_one("#status", Static).update(f"[red]Config error: {e}[/]")
            return

        self._pipeline_running = True
        self.query_one("#overlay").display = True
        total_steps = 4
        initial_msg = "Step 1/4: Cleaning audio..."

        try:
            prog = self.query_one("#progress", ProgressBar)
            prog.update(total=total_steps, progress=0)
        except Exception as e:
            logger.exception("progress bar init failed: %s", e)
            self.query_one("#log", RichLog).write(f"[red]Progress bar error: {e}[/]")
        try:
            self.query_one("#overlay_text", Static).update(initial_msg)
        except Exception as e:
            logger.exception("overlay_text init failed: %s", e)
        try:
            self.query_one("#overlay_detail", Static).update(
                f"dept={cfg.department}\nmodel={self._settings.openrouter_model}\naudio={data['audio']}"
            )
        except Exception as e:
            logger.exception("overlay_detail init failed: %s", e)
        out_str = str(self._settings.effective_default_output_dir)
        self.query_one("#status", Static).update(
            f"[yellow]Running — dept={cfg.department} model={self._settings.openrouter_model}...[/]"
        )
        log = self.query_one("#log", RichLog)
        log.write(
            f"[cyan]Run: dept={cfg.department} audio={data['audio']} asistentes={format_asistentes(cfg.asistentes)}[/]"
        )
        log.write(f"[dim]Fecha={cfg.fecha} Page={cfg.page_size} Out={out_str}[/]")
        log.write(f"[dim]{initial_msg}[/]")

        def _worker() -> None:
            from amnesia_tui.services.runner import run_from_form

            audio_path = Path(data["audio"]) if data["audio"] else None

            def _progress_cb(cur: int, total: int, msg: str) -> None:
                self.call_from_thread(self._on_progress, cur, total, msg)

            try:
                result = run_from_form(
                    audio_path=audio_path,
                    fecha=data["fecha"],
                    asistentes_raw=data["asistentes"],
                    department=data["department"],
                    progress=_progress_cb,
                )
                self.call_from_thread(self._on_success, result)
            except Exception as e:
                self.call_from_thread(self._on_error, e)

        self.run_worker(_worker, exclusive=True, thread=True)

    def _on_progress(self, cur: int, total: int, msg: str) -> None:
        text = f"Step {cur}/{total}: {msg}..."
        try:
            self.query_one("#overlay_text", Static).update(text)
        except Exception as e:
            logger.exception(
                "overlay_text update failed cur=%d total=%d msg=%r: %s", cur, total, msg, e
            )
        try:
            prog = self.query_one("#progress", ProgressBar)
            prog.update(total=total, progress=cur)
        except Exception as e:
            logger.exception("progress bar update failed: %s", e)
        with contextlib.suppress(Exception):
            self.query_one("#status", Static).update(f"[yellow]{text}[/]")
        with contextlib.suppress(Exception):
            self.query_one("#log", RichLog).write(f"[dim]{text}[/]")
        logger.info("TUI progress %s", text)

    def _on_success(self, result: dict) -> None:
        self._pipeline_running = False
        with contextlib.suppress(Exception):
            prog = self.query_one("#progress", ProgressBar)
            prog.update(progress=prog.total)
        self.query_one("#overlay").display = False
        pdf = result.get("pdf", "?")
        self.query_one("#status", Static).update(f"[green]Done — PDF: {pdf}[/]")
        log = self.query_one("#log", RichLog)
        log.write(f"[green]Success: {result}[/]")
        self.notify(f"Done: {pdf}", timeout=5)

    def _on_error(self, e: Exception) -> None:
        self._pipeline_running = False
        self.query_one("#overlay").display = False
        msg = f"{type(e).__name__}: {e}"
        self.query_one("#status", Static).update(f"[red]{msg}[/]")
        self.query_one("#log", RichLog).write(f"[red]Error: {msg}[/]")
        self.notify(msg, severity="error", timeout=8)
