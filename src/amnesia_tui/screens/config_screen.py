from __future__ import annotations

from pathlib import Path

from textual.app import ComposeResult
from textual.containers import Horizontal, Vertical, VerticalScroll
from textual.screen import ModalScreen
from textual.widgets import Button, Input, Label, Select, Static

from amnesia.core.config import get_settings, save_settings


class ConfigScreen(ModalScreen[bool]):
    """Modal config editor — all non-per-acta settings.

    Edits: openrouter_api_key/model, whisper_*, default_output_dir, department default, page_size.
    Writes to local amnesia.toml (CWD or repo root) and clears Settings cache.
    """

    DEFAULT_CSS = """
    ConfigScreen {
        align: center middle;
    }
    #config_dialog {
        width: 90;
        max-width: 90;
        height: 32;
        min-height: 24;
        background: $surface;
        border: thick $primary;
        padding: 1 2;
    }
    #config_title {
        text-align: center;
        text-style: bold;
        color: $primary;
        margin-bottom: 1;
    }
    .cfg_row {
        height: 3;
        margin: 1 0;
    }
    .cfg_label {
        width: 22;
        content-align: right middle;
        margin-right: 1;
    }
    Input, Select {
        width: 1fr;
    }
    #cfg_buttons {
        height: 3;
        align: center middle;
        margin-top: 1;
    }
    #cfg_buttons Button {
        margin: 0 1;
    }
    #cfg_scroll {
        height: 1fr;
    }
    """

    def __init__(self, **kwargs) -> None:
        super().__init__(**kwargs)
        self._settings = get_settings()

    def compose(self) -> ComposeResult:
        with Vertical(id="config_dialog"):
            yield Static("Config — defaults (local amnesia.toml)", id="config_title")
            with VerticalScroll(id="cfg_scroll"):
                with Horizontal(classes="cfg_row"):
                    yield Label("OpenRouter API key:", classes="cfg_label")
                    yield Input(
                        value=self._settings.openrouter_api_key,
                        placeholder="sk-or-v1-...",
                        password=True,
                        id="cfg_api_key",
                    )
                with Horizontal(classes="cfg_row"):
                    yield Label("OpenRouter model:", classes="cfg_label")
                    yield Input(
                        value=self._settings.openrouter_model,
                        id="cfg_model",
                        placeholder="meta-llama/llama-3.1-8b-instruct:free",
                    )
                with Horizontal(classes="cfg_row"):
                    yield Label("Department default:", classes="cfg_label")
                    yield Select(
                        options=[
                            ("Célula de Capacitación", "Célula de Capacitación"),
                            ("Célula de Infraestructura", "Célula de Infraestructura"),
                            ("Célula de Proyecto", "Célula de Proyecto"),
                            ("Célula de Difusión", "Célula de Difusión"),
                        ],
                        value=self._settings.department,
                        id="cfg_department",
                        allow_blank=False,
                    )
                with Horizontal(classes="cfg_row"):
                    yield Label("Page size:", classes="cfg_label")
                    yield Select(
                        options=[("letter", "letter"), ("a4", "a4"), ("oficio", "oficio")],
                        value=self._settings.page_size,
                        id="cfg_page_size",
                        allow_blank=False,
                    )
                with Horizontal(classes="cfg_row"):
                    yield Label("Default output dir:", classes="cfg_label")
                    yield Input(
                        value=self._settings.default_output_dir,
                        id="cfg_outdir",
                        placeholder="./output",
                    )
                    yield Button("Browse", id="cfg_browse_outdir", variant="default")
                with Horizontal(classes="cfg_row"):
                    yield Label("Whisper model:", classes="cfg_label")
                    yield Select(
                        options=[
                            ("base", "base"),
                            ("tiny", "tiny"),
                            ("small", "small"),
                            ("medium", "medium"),
                            ("large", "large"),
                        ],
                        value=self._settings.whisper_model,
                        id="cfg_whisper_model",
                        allow_blank=False,
                    )
                with Horizontal(classes="cfg_row"):
                    yield Label("Whisper language:", classes="cfg_label")
                    yield Input(value=self._settings.whisper_language, id="cfg_whisper_lang")
                with Horizontal(classes="cfg_row"):
                    yield Label("Device:", classes="cfg_label")
                    yield Select(
                        options=[("auto", "auto"), ("cpu", "cpu"), ("cuda", "cuda")],
                        value=self._settings.whisper_device,
                        id="cfg_device",
                        allow_blank=False,
                    )
                with Horizontal(classes="cfg_row"):
                    yield Label("Compute type:", classes="cfg_label")
                    yield Input(value=self._settings.whisper_compute_type, id="cfg_compute")
                with Horizontal(classes="cfg_row"):
                    yield Label("History dir:", classes="cfg_label")
                    yield Input(
                        value=self._settings.history_dir or "",
                        placeholder="~/.local/share/amnesia/runs (default)",
                        id="cfg_history_dir",
                    )
            with Horizontal(id="cfg_buttons"):
                yield Button("Save", id="cfg_save", variant="primary")
                yield Button("Cancel", id="cfg_cancel", variant="default")

    def on_button_pressed(self, event: Button.Pressed) -> None:
        if event.button.id == "cfg_cancel":
            self.dismiss(False)
        elif event.button.id == "cfg_save":
            self._save()
        elif event.button.id == "cfg_browse_outdir":
            self._browse_outdir()

    def _browse_outdir(self) -> None:
        from amnesia_tui.screens.file_picker import FilePickerScreen

        cur = self.query_one("#cfg_outdir", Input).value.strip() or str(Path.cwd() / "output")
        p = Path(cur).expanduser()
        if not p.is_absolute():
            p = (Path.cwd() / p).resolve()
        start = p if p.exists() and p.is_dir() else Path.cwd()
        if p.is_file():
            start = p.parent

        def _on_pick(path: Path | None) -> None:
            if path is None:
                return
            # If file picked, use its parent
            target = path if path.is_dir() else path.parent
            self.query_one("#cfg_outdir", Input).value = str(target)

        self.app.push_screen(
            FilePickerScreen(start_dir=start, title="Select output directory"), _on_pick
        )

    def _save(self) -> None:
        try:
            s = get_settings()
            # Collect values
            api_key = self.query_one("#cfg_api_key", Input).value.strip()
            model = self.query_one("#cfg_model", Input).value.strip() or s.openrouter_model
            dept = str(self.query_one("#cfg_department", Select).value or s.department)
            page_size = str(self.query_one("#cfg_page_size", Select).value or s.page_size)
            outdir = self.query_one("#cfg_outdir", Input).value.strip() or s.default_output_dir
            whisper_model = str(
                self.query_one("#cfg_whisper_model", Select).value or s.whisper_model
            )
            whisper_lang = (
                self.query_one("#cfg_whisper_lang", Input).value.strip() or s.whisper_language
            )
            device = str(self.query_one("#cfg_device", Select).value or s.whisper_device)
            compute = self.query_one("#cfg_compute", Input).value.strip() or s.whisper_compute_type
            history_dir = self.query_one("#cfg_history_dir", Input).value.strip() or None
            # Build new settings object to validate
            from amnesia.core.config import Settings

            new = Settings(
                openrouter_api_key=api_key,
                openrouter_model=model,
                whisper_model=whisper_model,
                whisper_language=whisper_lang,
                whisper_device=device,  # type: ignore[arg-type]
                whisper_compute_type=compute,
                organization=s.organization,
                department=dept,
                page_size=page_size,  # type: ignore[arg-type]
                default_output_dir=outdir,
                history_dir=history_dir,
                whisper_cpu_threads=s.whisper_cpu_threads,
                whisper_num_workers=s.whisper_num_workers,
                transcription_workers=s.transcription_workers,
                llm_temperature=s.llm_temperature,
                llm_max_tokens=s.llm_max_tokens,
            )
            # Write to local amnesia.toml in CWD (or repo root if CWD file doesn't exist? Choose CWD)
            toml_path = Path.cwd() / "amnesia.toml"
            # If repo root amnesia.toml exists and CWD is repo root's child? Keep simple: write to CWD amnesia.toml
            save_settings(toml_path, new)
            get_settings.cache_clear()
            # Also clear whisper engine cache if whisper changed
            if (
                whisper_model != s.whisper_model
                or device != s.whisper_device
                or compute != s.whisper_compute_type
                or whisper_lang != s.whisper_language
            ):
                try:
                    from amnesia.core.transcription.faster_whisper_engine import (
                        reset_faster_whisper_engine,
                    )

                    reset_faster_whisper_engine()
                except Exception:
                    pass
            self.notify(f"Config saved to {toml_path}", timeout=3)
            self.dismiss(True)
        except Exception as e:
            self.notify(f"Save failed: {e}", severity="error", timeout=5)
