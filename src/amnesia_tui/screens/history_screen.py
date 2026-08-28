from __future__ import annotations

import contextlib
from pathlib import Path
from typing import ClassVar

from textual.app import ComposeResult
from textual.containers import Horizontal, Vertical, VerticalScroll
from textual.screen import ModalScreen
from textual.widgets import Button, DataTable, Input, Label, Select, Static, TextArea


class _TemaEditRow(Vertical):
    """Row widget for tema — titulo + descripcion with break-lines wrap."""

    def __init__(self, titulo: str = "", descripcion: str = "", **kwargs) -> None:
        super().__init__(classes="tema_row", **kwargs)
        self.titulo_area = TextArea(
            text=titulo, soft_wrap=True, show_line_numbers=False, classes="row_titulo"
        )
        self.descripcion_area = TextArea(
            text=descripcion, soft_wrap=True, show_line_numbers=False, classes="row_desc"
        )
        self.del_btn = Button("Delete", variant="error", classes="delete_btn")
        self._idx = 0

    def compose(self) -> ComposeResult:
        yield Label("Tema — título:", classes="row_label")
        yield self.titulo_area
        yield Label("Descripción:", classes="row_label")
        yield self.descripcion_area
        yield self.del_btn


class _TareaEditRow(Vertical):
    """Row widget for tarea — descripcion."""

    def __init__(self, descripcion: str = "", **kwargs) -> None:
        super().__init__(classes="tarea_row", **kwargs)
        self.descripcion_area = TextArea(
            text=descripcion, soft_wrap=True, show_line_numbers=False, classes="row_tarea_desc"
        )
        self.del_btn = Button("Delete", variant="error", classes="delete_btn")

    def compose(self) -> ComposeResult:
        yield Label("Tarea — descripción:", classes="row_label")
        yield self.descripcion_area
        yield self.del_btn


class _AcuerdoEditRow(Vertical):
    """Row widget for acuerdo — titulo + descripcion."""

    def __init__(self, titulo: str = "", descripcion: str = "", **kwargs) -> None:
        super().__init__(classes="acuerdo_row", **kwargs)
        self.titulo_area = TextArea(
            text=titulo, soft_wrap=True, show_line_numbers=False, classes="row_titulo"
        )
        self.descripcion_area = TextArea(
            text=descripcion, soft_wrap=True, show_line_numbers=False, classes="row_desc"
        )
        self.del_btn = Button("Delete", variant="error", classes="delete_btn")

    def compose(self) -> ComposeResult:
        yield Label("Acuerdo — título:", classes="row_label")
        yield self.titulo_area
        yield Label("Descripción:", classes="row_label")
        yield self.descripcion_area
        yield self.del_btn


class EntryDetailScreen(ModalScreen[bool]):
    """Granular editable entry view — all text entries with line-wrapping editors."""

    BINDINGS: ClassVar[list[tuple[str, str, str]]] = [
        ("escape", "dismiss", "Close"),
        ("ctrl+s", "save", "Save"),
    ]

    DEFAULT_CSS = """
    EntryDetailScreen {
        align: center middle;
    }
    #detail_dialog {
        width: 90%;
        max-width: 110;
        height: 90%;
        max-height: 44;
        min-height: 24;
        background: $surface;
        border: thick $primary;
        padding: 1 2;
    }
    #detail_title {
        text-align: center;
        text-style: bold;
        color: $primary;
        margin-bottom: 1;
    }
    #detail_scroll {
        height: 1fr;
        min-height: 8;
    }
    #detail_meta {
        height: auto;
        margin: 1 0;
        color: $text-muted;
    }
    .section_label {
        text-style: bold;
        color: $primary;
        margin-top: 1;
        margin-bottom: 1;
    }
    .cfg_row {
        height: auto;
        margin: 1 0;
    }
    .cfg_label {
        width: 18;
        content-align: right middle;
        margin-right: 1;
    }
    Input, Select {
        width: 1fr;
    }
    TextArea {
        width: 1fr;
    }
    #edit_titulo {
        height: 3;
        min-height: 3;
    }
    #edit_organizacion {
        height: 3;
        min-height: 3;
    }
    #edit_asistentes {
        height: 6;
        min-height: 4;
        border: solid $secondary;
    }
    #edit_transcript {
        height: 10;
        min-height: 6;
        max-height: 14;
        border: solid $secondary;
        margin: 1 0;
    }
    .tema_row {
        height: auto;
        border: solid $primary 30%;
        padding: 1;
        margin: 1 0;
    }
    .tarea_row {
        height: auto;
        border: solid $secondary 30%;
        padding: 1;
        margin: 1 0;
    }
    .acuerdo_row {
        height: auto;
        border: solid $accent 30%;
        padding: 1;
        margin: 1 0;
    }
    .row_titulo {
        height: 3;
        min-height: 3;
        border: solid $primary;
        margin-bottom: 1;
    }
    .row_desc {
        height: 6;
        min-height: 4;
        border: solid $secondary;
    }
    .row_tarea_desc {
        height: 5;
        min-height: 4;
        border: solid $secondary;
    }
    .row_label {
        margin-bottom: 1;
        color: $text-muted;
    }
    #temas_container, #tareas_container, #acuerdos_container {
        height: auto;
        margin: 1 0;
    }
    #detail_buttons {
        height: 3;
        align: center middle;
        margin-top: 1;
    }
    #detail_buttons Button {
        margin: 0 1;
    }
    .add_btn {
        margin: 1 0;
    }
    .delete_btn {
        margin-left: 1;
    }
    """

    def __init__(self, entry_id: str, **kwargs) -> None:
        super().__init__(**kwargs)
        self.entry_id = entry_id
        self._meta = None
        self._transcript_text: str = ""
        self._tema_rows: list[dict] = []
        self._tarea_rows: list[dict] = []
        self._acuerdo_rows: list[dict] = []
        self._saving = False

    def action_dismiss(self) -> None:
        self.dismiss(False)

    def action_save(self) -> None:
        self._do_save()

    def compose(self) -> ComposeResult:
        from amnesia.core import history as history_mod

        meta = history_mod.get_entry(self.entry_id)
        self._meta = meta
        if not meta:
            with Vertical(id="detail_dialog"):
                yield Static(f"Entry not found: {self.entry_id}", id="detail_title")
                with Horizontal(id="detail_buttons"):
                    yield Button("Close", id="detail_close", variant="primary")
            return
        # Preload transcript for initial TextArea value
        try:
            tpath = Path(meta.transcript_path)
            self._transcript_text = tpath.read_text(encoding="utf-8") if tpath.exists() else ""
        except Exception:
            self._transcript_text = ""
        with Vertical(id="detail_dialog"):
            yield Static(
                f"Entry {meta.id} — {meta.config.department} — {meta.config.fecha}",
                id="detail_title",
            )
            with VerticalScroll(id="detail_scroll"):
                yield Static(
                    f"Created: {meta.created_at}  Updated: {meta.updated_at}\n"
                    f"Whisper: {meta.whisper_model}/{meta.whisper_language} ({meta.whisper_device}, {meta.whisper_compute_type})  LLM: {meta.llm_model}\n"
                    f"Audio: {meta.audio_path}\n"
                    f"PDF: {meta.out_pdf}",
                    id="detail_meta",
                )
                # Config section — all text entries visible with wrapping editors
                yield Label(
                    "Config — all text editable (break lines wrap):", classes="section_label"
                )
                with Horizontal(classes="cfg_row"):
                    yield Label("Título:", classes="cfg_label")
                    yield TextArea(
                        text=meta.config.titulo,
                        soft_wrap=True,
                        show_line_numbers=False,
                        id="edit_titulo",
                    )
                with Horizontal(classes="cfg_row"):
                    yield Label("Organización:", classes="cfg_label")
                    yield TextArea(
                        text=meta.config.organizacion,
                        soft_wrap=True,
                        show_line_numbers=False,
                        id="edit_organizacion",
                    )
                with Horizontal(classes="cfg_row"):
                    yield Label("Fecha (YYYY-MM-DD):", classes="cfg_label")
                    yield Input(
                        value=meta.config.fecha.isoformat(),
                        placeholder="YYYY-MM-DD",
                        id="edit_fecha",
                    )
                with Horizontal(classes="cfg_row"):
                    yield Label("Department:", classes="cfg_label")
                    # Provide initial options to satisfy Select validation; updated in on_mount
                    try:
                        from amnesia_tui.services.runner import discover_departments as _disc

                        _initial_depts = _disc()
                    except Exception:
                        _initial_depts = [
                            "Célula de Capacitación",
                            "Célula de Infraestructura",
                            "Célula de Proyecto",
                            "Célula de Difusión",
                        ]
                    # Ensure current dept is in options
                    if meta.config.department not in _initial_depts:
                        _initial_depts = sorted(set(_initial_depts) | {meta.config.department})
                    yield Select(
                        options=[(d, d) for d in _initial_depts],
                        value=meta.config.department
                        if meta.config.department in _initial_depts
                        else _initial_depts[0],
                        id="edit_department",
                        allow_blank=False,
                    )
                with Horizontal(classes="cfg_row"):
                    yield Label("Page size:", classes="cfg_label")
                    yield Select(
                        options=[("letter", "letter"), ("a4", "a4"), ("oficio", "oficio")],
                        value=meta.config.page_size,
                        id="edit_page_size",
                        allow_blank=False,
                    )
                with Horizontal(classes="cfg_row"):
                    yield Label("Asistentes:", classes="cfg_label")
                    # Show one per line for break-lines visibility
                    asist_text = "\n".join(meta.config.asistentes) if meta.config.asistentes else ""
                    yield TextArea(
                        text=asist_text,
                        soft_wrap=True,
                        show_line_numbers=False,
                        id="edit_asistentes",
                    )
                yield Label(
                    "Asistentes hint: one per line or comma-separated — break lines wrap",
                    classes="row_label",
                )

                yield Label(
                    "Transcript (full, editable, break lines wrap):", classes="section_label"
                )
                yield TextArea(
                    text=self._transcript_text,
                    soft_wrap=True,
                    show_line_numbers=True,
                    id="edit_transcript",
                )

                yield Label(
                    "Temas tratados (título + descripción, editable, wrap):",
                    classes="section_label",
                )
                yield Vertical(id="temas_container")
                yield Button("Add Tema", id="add_tema", variant="default", classes="add_btn")

                yield Label("Tareas (descripción, editable, wrap):", classes="section_label")
                yield Vertical(id="tareas_container")
                yield Button("Add Tarea", id="add_tarea", variant="default", classes="add_btn")

                yield Label(
                    "Acuerdos (título + descripción, editable, wrap):", classes="section_label"
                )
                yield Vertical(id="acuerdos_container")
                yield Button("Add Acuerdo", id="add_acuerdo", variant="default", classes="add_btn")

            with Horizontal(id="detail_buttons"):
                yield Button("Save", id="detail_save", variant="primary")
                yield Button("Cancel", id="detail_cancel", variant="default")
                yield Button("Open PDF", id="detail_open_pdf", variant="default")

    def on_mount(self) -> None:
        if not self._meta:
            return
        # Setup Select options
        try:
            from amnesia_tui.services.runner import discover_departments

            depts = discover_departments()
            sel = self.query_one("#edit_department", Select)
            sel.set_options([(d, d) for d in depts])
            # set value
            cur = self._meta.config.department
            if cur in depts:
                sel.value = cur
            elif depts:
                sel.value = depts[0]
        except Exception:
            pass
        # Populate tema/tarea/acuerdo rows
        try:
            temas_cont = self.query_one("#temas_container", Vertical)
            for t in self._meta.acta_data.temas_tratados:
                self._add_tema_row(t.titulo, t.descripcion, mount_to=temas_cont)
            if not self._meta.acta_data.temas_tratados:
                self._add_tema_row("", "", mount_to=temas_cont)
        except Exception:
            pass
        try:
            tareas_cont = self.query_one("#tareas_container", Vertical)
            for ta in self._meta.acta_data.tareas:
                self._add_tarea_row(ta.descripcion, mount_to=tareas_cont)
            if not self._meta.acta_data.tareas:
                self._add_tarea_row("", mount_to=tareas_cont)
        except Exception:
            pass
        try:
            acuerdos_cont = self.query_one("#acuerdos_container", Vertical)
            for ac in self._meta.acta_data.acuerdos:
                self._add_acuerdo_row(ac.titulo, ac.descripcion, mount_to=acuerdos_cont)
            if not self._meta.acta_data.acuerdos:
                self._add_acuerdo_row("", "", mount_to=acuerdos_cont)
        except Exception:
            pass

    # Row helpers — use custom row widgets with compose to allow wrapping editors
    def _add_tema_row(
        self, titulo: str = "", descripcion: str = "", mount_to: Vertical | None = None
    ) -> None:
        if mount_to is None:
            try:
                mount_to = self.query_one("#temas_container", Vertical)
            except Exception:
                return
        assert mount_to is not None
        row = _TemaEditRow(titulo=titulo, descripcion=descripcion)
        # Keep reference for collect/delete
        self._tema_rows.append(row)  # type: ignore[arg-type]
        mount_to.mount(row)

    def _add_tarea_row(self, descripcion: str = "", mount_to: Vertical | None = None) -> None:
        if mount_to is None:
            try:
                mount_to = self.query_one("#tareas_container", Vertical)
            except Exception:
                return
        assert mount_to is not None
        row = _TareaEditRow(descripcion=descripcion)
        self._tarea_rows.append(row)  # type: ignore[arg-type]
        mount_to.mount(row)

    def _add_acuerdo_row(
        self, titulo: str = "", descripcion: str = "", mount_to: Vertical | None = None
    ) -> None:
        if mount_to is None:
            try:
                mount_to = self.query_one("#acuerdos_container", Vertical)
            except Exception:
                return
        assert mount_to is not None
        row = _AcuerdoEditRow(titulo=titulo, descripcion=descripcion)
        self._acuerdo_rows.append(row)  # type: ignore[arg-type]
        mount_to.mount(row)

    def _collect(self):
        """Collect and validate all editable fields. Returns (config, acta_data, transcript)."""
        from datetime import date

        from amnesia.core.schemas import ActaConfig, ActaData

        # Config fields
        try:
            titulo = self.query_one("#edit_titulo", TextArea).text.strip() or "ACTA DE REUNIÓN"
        except Exception:
            titulo = "ACTA DE REUNIÓN"
        try:
            organizacion = self.query_one("#edit_organizacion", TextArea).text.strip() or "GIIA"
        except Exception:
            organizacion = "GIIA"
        try:
            fecha_raw = self.query_one("#edit_fecha", Input).value.strip()
        except Exception:
            fecha_raw = ""
        # Parse fecha — support YYYY-MM-DD and DD-MM-YYYY
        fecha_val: date
        if not fecha_raw:
            if self._meta:
                fecha_val = self._meta.config.fecha
            else:
                from datetime import date as _d

                fecha_val = _d.today()
        else:
            try:
                fecha_val = date.fromisoformat(fecha_raw)
            except ValueError:
                try:
                    from datetime import datetime as _dt

                    fecha_val = _dt.strptime(fecha_raw, "%d-%m-%Y").date()
                except Exception as e:
                    raise ValueError(f"Invalid fecha {fecha_raw!r}, expected YYYY-MM-DD") from e
        try:
            asist_raw = self.query_one("#edit_asistentes", TextArea).text
        except Exception:
            asist_raw = ""
        # Parse asistentes: support JSON list, comma, and newline
        asistentes: list[str] = []
        raw_stripped = asist_raw.strip()
        if raw_stripped:
            if raw_stripped.startswith("["):
                import json

                try:
                    data = json.loads(raw_stripped)
                    if isinstance(data, list):
                        asistentes = [str(s).strip() for s in data if str(s).strip()]
                    else:
                        raise ValueError
                except Exception:
                    # fallback to split
                    asistentes = []
                    for line in asist_raw.splitlines():
                        for part in line.split(","):
                            s = part.strip()
                            if s:
                                asistentes.append(s)
            else:
                for line in asist_raw.splitlines():
                    for part in line.split(","):
                        s = part.strip()
                        if s:
                            asistentes.append(s)
        try:
            department = str(
                self.query_one("#edit_department", Select).value
                or (self._meta.config.department if self._meta else "Célula de Capacitación")
            )
        except Exception:
            department = self._meta.config.department if self._meta else "Célula de Capacitación"
        try:
            page_size = str(
                self.query_one("#edit_page_size", Select).value
                or (self._meta.config.page_size if self._meta else "letter")
            )
        except Exception:
            page_size = self._meta.config.page_size if self._meta else "letter"
        try:
            transcript = self.query_one("#edit_transcript", TextArea).text
        except Exception:
            transcript = self._transcript_text

        config = ActaConfig(
            titulo=titulo,
            organizacion=organizacion,
            fecha=fecha_val,
            asistentes=asistentes,
            secretario=self._meta.config.secretario if self._meta else "",
            moderador=self._meta.config.moderador if self._meta else "",
            department=department,
            page_size=page_size,  # type: ignore[arg-type]
        )

        # ActaData lists — all text visible with break lines (TextArea soft_wrap)
        temas = []
        for row in list(self._tema_rows):
            try:
                # Support both old dict and new widget attribute access
                if isinstance(row, dict):
                    t = row.get("titulo").text.strip() if row.get("titulo") else ""  # type: ignore[union-attr]
                    d = row.get("descripcion").text if row.get("descripcion") else ""  # type: ignore[union-attr]
                else:
                    t = row.titulo_area.text.strip() if hasattr(row, "titulo_area") else ""
                    d = row.descripcion_area.text if hasattr(row, "descripcion_area") else ""
                d = d.strip() if isinstance(d, str) else ""
            except Exception:
                continue
            if not t and not d:
                continue  # empty row -> skip (treated as deleted)
            if not t:
                raise ValueError("Tema titulo is required (empty titulo with description)")
            temas.append({"titulo": t, "descripcion": d})

        tareas = []
        for row in list(self._tarea_rows):
            try:
                if isinstance(row, dict):
                    d = row.get("descripcion").text if row.get("descripcion") else ""  # type: ignore[union-attr]
                else:
                    d = row.descripcion_area.text if hasattr(row, "descripcion_area") else ""
                d = d.strip() if isinstance(d, str) else ""
            except Exception:
                continue
            if not d:
                continue
            tareas.append({"descripcion": d})

        acuerdos = []
        for row in list(self._acuerdo_rows):
            try:
                if isinstance(row, dict):
                    t = row.get("titulo").text.strip() if row.get("titulo") else ""  # type: ignore[union-attr]
                    d = row.get("descripcion").text if row.get("descripcion") else ""  # type: ignore[union-attr]
                else:
                    t = row.titulo_area.text.strip() if hasattr(row, "titulo_area") else ""
                    d = row.descripcion_area.text if hasattr(row, "descripcion_area") else ""
                d = d.strip() if isinstance(d, str) else ""
            except Exception:
                continue
            if not t and not d:
                continue
            if not t:
                raise ValueError("Acuerdo titulo is required")
            acuerdos.append({"titulo": t, "descripcion": d})

        acta_data = ActaData(temas_tratados=temas, tareas=tareas, acuerdos=acuerdos)
        # Preserve detected fields
        if self._meta:
            acta_data.secretario_detectado = self._meta.acta_data.secretario_detectado
            acta_data.moderador_detectado = self._meta.acta_data.moderador_detectado
            acta_data.asistentes_detectados = self._meta.acta_data.asistentes_detectados

        return config, acta_data, transcript

    def _do_save(self) -> None:
        if self._saving:
            self.notify("Already saving...", severity="warning")
            return
        try:
            config, acta_data, transcript = self._collect()
        except Exception as e:
            self.notify(f"Validation: {e}", severity="error", timeout=6)
            return
        self._saving = True
        with contextlib.suppress(Exception):
            self.query_one("#detail_save", Button).disabled = True
        self.notify("Saving and re-rendering PDF...", timeout=3)

        app = self.app
        entry_screen = self

        def _worker() -> None:
            from amnesia_tui.services.runner import save_edited_history_entry

            try:
                result = save_edited_history_entry(
                    entry_screen.entry_id,
                    transcript_text=transcript,
                    config=config,
                    acta_data=acta_data,
                )
                try:
                    app.call_from_thread(entry_screen._on_save_success, result)
                except Exception:
                    with contextlib.suppress(Exception):
                        app.call_from_thread(
                            app.notify, f"Saved — PDF: {result.get('pdf')}", timeout=4
                        )
            except Exception as e:
                try:
                    app.call_from_thread(entry_screen._on_save_error, e)
                except Exception:
                    with contextlib.suppress(Exception):
                        app.call_from_thread(
                            app.notify, f"Save failed: {e}", severity="error", timeout=8
                        )

        app.run_worker(_worker, exclusive=False, thread=True)

    def _on_save_success(self, result: dict) -> None:
        self._saving = False
        with contextlib.suppress(Exception):
            self.query_one("#detail_save", Button).disabled = False
        # If detached, fallback to app notify (worker already handles via captured app)
        try:
            if not self.is_attached:
                with contextlib.suppress(Exception):
                    self.app.notify(f"Saved — PDF: {result.get('pdf')}", timeout=4)
                return
        except Exception:
            return
        try:
            self.notify(f"Saved — PDF: {result.get('pdf')}", timeout=4)
        except Exception:
            with contextlib.suppress(Exception):
                self.app.notify(f"Saved — PDF: {result.get('pdf')}", timeout=4)
        with contextlib.suppress(Exception):
            self.dismiss(True)

    def _on_save_error(self, e: Exception) -> None:
        self._saving = False
        with contextlib.suppress(Exception):
            self.query_one("#detail_save", Button).disabled = False
        try:
            if not self.is_attached:
                with contextlib.suppress(Exception):
                    self.app.notify(f"Save failed: {e}", severity="error", timeout=8)
                return
        except Exception:
            return
        try:
            self.notify(f"Save failed: {e}", severity="error", timeout=8)
        except Exception:
            with contextlib.suppress(Exception):
                self.app.notify(f"Save failed: {e}", severity="error", timeout=8)

    def on_button_pressed(self, event: Button.Pressed) -> None:
        bid = event.button.id
        if bid == "detail_close" or bid == "detail_cancel":
            self.dismiss(False)
        elif bid == "detail_save":
            self._do_save()
        elif bid == "detail_open_pdf":
            import subprocess
            import sys

            from amnesia.core import history as history_mod

            meta = history_mod.get_entry(self.entry_id)
            if meta and Path(meta.out_pdf).exists():
                try:
                    if sys.platform.startswith("linux"):
                        subprocess.Popen(["xdg-open", meta.out_pdf])
                    elif sys.platform == "darwin":
                        subprocess.Popen(["open", meta.out_pdf])
                    else:
                        subprocess.Popen(["start", meta.out_pdf], shell=True)
                    self.notify(f"Opening {meta.out_pdf}")
                except Exception as e:
                    self.notify(f"Open failed: {e}", severity="error")
            else:
                self.notify("PDF not found", severity="error")
        elif bid == "add_tema":
            self._add_tema_row("", "")
        elif bid == "add_tarea":
            self._add_tarea_row("", "")
        elif bid == "add_acuerdo":
            self._add_acuerdo_row("", "")
        else:
            # Check delete buttons by identity (supports both dict and widget rows)
            for row in list(self._tema_rows):
                del_btn = (
                    row.get("del_btn") if isinstance(row, dict) else getattr(row, "del_btn", None)
                )  # type: ignore[union-attr]
                if event.button is del_btn:
                    try:
                        # row is widget itself for new type, or container dict for old
                        target = row.get("container") if isinstance(row, dict) else row  # type: ignore[union-attr]
                        target.remove()  # type: ignore[union-attr]
                    except Exception:
                        with contextlib.suppress(Exception):
                            target = row.get("container") if isinstance(row, dict) else row  # type: ignore[union-attr]
                            target.remove()  # type: ignore[union-attr]
                    with contextlib.suppress(Exception):
                        self._tema_rows.remove(row)  # type: ignore[arg-type]
                    return
            for row in list(self._tarea_rows):
                del_btn = (
                    row.get("del_btn") if isinstance(row, dict) else getattr(row, "del_btn", None)
                )  # type: ignore[union-attr]
                if event.button is del_btn:
                    try:
                        target = row.get("container") if isinstance(row, dict) else row  # type: ignore[union-attr]
                        target.remove()  # type: ignore[union-attr]
                    except Exception:
                        pass
                    with contextlib.suppress(Exception):
                        self._tarea_rows.remove(row)  # type: ignore[arg-type]
                    return
            for row in list(self._acuerdo_rows):
                del_btn = (
                    row.get("del_btn") if isinstance(row, dict) else getattr(row, "del_btn", None)
                )  # type: ignore[union-attr]
                if event.button is del_btn:
                    try:
                        target = row.get("container") if isinstance(row, dict) else row  # type: ignore[union-attr]
                        target.remove()  # type: ignore[union-attr]
                    except Exception:
                        pass
                    with contextlib.suppress(Exception):
                        self._acuerdo_rows.remove(row)  # type: ignore[arg-type]
                    return


class ModelPromptScreen(ModalScreen[str | None]):
    BINDINGS: ClassVar[list[tuple[str, str, str]]] = [("escape", "dismiss", "Cancel")]

    DEFAULT_CSS = """
    ModelPromptScreen {
        align: center middle;
    }
    #model_dialog {
        width: 70;
        height: auto;
        background: $surface;
        border: thick $primary;
        padding: 2 3;
    }
    #model_title {
        text-align: center;
        text-style: bold;
        color: $primary;
        margin-bottom: 1;
    }
    #model_buttons {
        height: 3;
        align: center middle;
        margin-top: 1;
    }
    #model_buttons Button {
        margin: 0 1;
    }
    """

    def __init__(
        self, title: str, default_model: str, recent: list[str] | None = None, **kwargs
    ) -> None:
        super().__init__(**kwargs)
        self._title = title
        self._default = default_model
        self._recent = recent or []

    def compose(self) -> ComposeResult:
        with Vertical(id="model_dialog"):
            yield Static(self._title, id="model_title")
            if self._recent:
                yield Static(f"Recent: {', '.join(self._recent[:3])}", id="model_recent")
            yield Input(value=self._default, placeholder="openrouter model slug", id="model_input")
            with Horizontal(id="model_buttons"):
                yield Button("Confirm", id="model_confirm", variant="primary")
                yield Button("Cancel", id="model_cancel", variant="default")

    def on_button_pressed(self, event: Button.Pressed) -> None:
        if event.button.id == "model_confirm":
            val = self.query_one("#model_input", Input).value.strip()
            self.dismiss(val if val else None)
        elif event.button.id == "model_cancel":
            self.dismiss(None)

    def on_input_submitted(self, event: Input.Submitted) -> None:
        if event.input.id == "model_input":
            val = event.value.strip()
            self.dismiss(val if val else None)

    def action_dismiss(self) -> None:
        self.dismiss(None)


class HistoryScreen(ModalScreen[None]):
    BINDINGS: ClassVar[list[tuple[str, str, str]]] = [("escape", "dismiss", "Close")]

    DEFAULT_CSS = """
    HistoryScreen {
        align: center middle;
    }
    #history_dialog {
        width: 90%;
        max-width: 98;
        height: 90%;
        max-height: 42;
        min-height: 20;
        background: $surface;
        border: thick $primary;
        padding: 1 2;
    }
    #history_title {
        text-align: center;
        text-style: bold;
        color: $primary;
        margin-bottom: 1;
    }
    #history_table {
        height: 1fr;
        min-height: 6;
        border: solid $secondary;
        margin-bottom: 1;
    }
    #history_buttons {
        height: 3;
        align: center middle;
    }
    #history_buttons Button {
        margin: 0 1;
    }
    #history_buttons2 {
        height: 3;
        align: center middle;
        margin-top: 1;
    }
    #history_buttons2 Button {
        margin: 0 1;
    }
    #history_detail {
        height: auto;
        margin-bottom: 1;
        color: $text-muted;
        text-align: center;
    }
    """

    def __init__(self, **kwargs) -> None:
        super().__init__(**kwargs)
        self._selected_id: str | None = None

    def action_dismiss(self) -> None:
        self.dismiss(None)

    def compose(self) -> ComposeResult:
        with Vertical(id="history_dialog"):
            yield Static("History — previous transcriptions", id="history_title")
            yield DataTable(id="history_table", cursor_type="row", zebra_stripes=True)
            yield Static(
                "Select a row, then use buttons. Enter = View — Esc to Close", id="history_detail"
            )
            with Horizontal(id="history_buttons"):
                yield Button("View", id="hist_view", variant="primary")
                yield Button("Regenerate AI", id="hist_regen", variant="default")
                yield Button("Retranscribe", id="hist_retrans", variant="default")
            with Horizontal(id="history_buttons2"):
                yield Button("Delete", id="hist_delete", variant="error")
                yield Button("Refresh", id="hist_refresh", variant="default")
                yield Button("Close", id="hist_close", variant="default")

    def on_mount(self) -> None:
        table = self.query_one("#history_table", DataTable)
        table.add_columns("ID", "Fecha", "Department", "Asistentes", "LLM model", "PDF")
        self._load()

    def _load(self) -> None:
        from amnesia.core import history as history_mod

        table = self.query_one("#history_table", DataTable)
        table.clear()
        entries = history_mod.list_entries(limit=100)
        if not entries:
            self.query_one("#history_detail", Static).update("No history yet — run a pipeline.")
            return
        self.query_one("#history_detail", Static).update(
            f"{len(entries)} entries — most recent first"
        )
        for e in entries:
            asist = ", ".join(e.asistentes[:3]) if e.asistentes else "-"
            if len(e.asistentes) > 3:
                asist += f" +{len(e.asistentes) - 3}"
            table.add_row(e.id, str(e.fecha), e.department, asist, e.llm_model, e.out_pdf, key=e.id)
        # Select first row
        if entries:
            try:
                table.move_cursor(row=0)
                self._selected_id = entries[0].id
            except Exception:
                pass

    def on_data_table_row_highlighted(self, event: DataTable.RowHighlighted) -> None:
        # row_key is the key we set
        with contextlib.suppress(Exception):
            self._selected_id = str(event.row_key.value) if event.row_key else None
        # Also try to get via cursor
        if not self._selected_id:
            with contextlib.suppress(Exception):
                table = self.query_one("#history_table", DataTable)
                idx = table.cursor_row
                if idx is not None and idx >= 0:
                    pass

    def on_data_table_row_selected(self, event: DataTable.RowSelected) -> None:
        with contextlib.suppress(Exception):
            self._selected_id = str(event.row_key.value) if event.row_key else None
        # Enter = view
        self._do_view()

    def _require_selection(self) -> str | None:
        if self._selected_id:
            return self._selected_id
        # Try to derive from table cursor
        with contextlib.suppress(Exception):
            table = self.query_one("#history_table", DataTable)
            coord = table.cursor_coordinate
            if coord is not None:
                row_key, _ = table.coordinate_to_cell_key(coord)
                if row_key:
                    return str(row_key.value)
        # Fallback: first entry
        from amnesia.core import history as history_mod

        entries = history_mod.list_entries(limit=1)
        if entries:
            return entries[0].id
        return None

    def on_button_pressed(self, event: Button.Pressed) -> None:
        bid = event.button.id
        if bid == "hist_close":
            self.dismiss(None)
        elif bid == "hist_refresh":
            self._load()
        elif bid == "hist_view":
            self._do_view()
        elif bid == "hist_delete":
            self._do_delete()
        elif bid == "hist_regen":
            self._do_regen()
        elif bid == "hist_retrans":
            self._do_retrans()

    def _do_view(self) -> None:
        sel = self._require_selection()
        if not sel:
            self.notify("No entry selected", severity="warning")
            return

        def _on_close(saved: bool | None) -> None:
            if saved:
                self.notify(f"Entry {sel} saved — reloaded", timeout=3)
                self._load()

        self.app.push_screen(EntryDetailScreen(entry_id=sel), _on_close)

    def _do_delete(self) -> None:
        sel = self._require_selection()
        if not sel:
            self.notify("No entry selected", severity="warning")
            return

        def _confirm_delete(do_delete: bool | None) -> None:
            if not do_delete:
                return
            from amnesia.core import history as history_mod

            ok = history_mod.delete_entry(sel)
            if ok:
                self.notify(f"Deleted {sel}", timeout=3)
                self._load()
            else:
                self.notify(f"Delete failed {sel}", severity="error")

        # Simple confirm via ModelPrompt? Use a confirm screen
        from textual.containers import Horizontal as H  # noqa: N817
        from textual.containers import Vertical as V  # noqa: N817
        from textual.screen import ModalScreen
        from textual.widgets import Button as Btn
        from textual.widgets import Static as St

        class ConfirmScreen(ModalScreen[bool]):
            BINDINGS: ClassVar[list[tuple[str, str, str]]] = [("escape", "dismiss", "Cancel")]

            DEFAULT_CSS = """
            ConfirmScreen { align: center middle; }
            #confirm_dialog { width: 60; height: auto; background: $surface; border: thick $error; padding: 2 3; }
            #confirm_title { text-align: center; text-style: bold; color: $error; }
            #confirm_buttons { height: 3; align: center middle; margin-top: 1; }
            #confirm_buttons Button { margin: 0 1; }
            """

            def __init__(self, entry_id: str, **kw) -> None:
                super().__init__(**kw)
                self.eid = entry_id

            def compose(self) -> ComposeResult:
                with V(id="confirm_dialog"):
                    yield St(
                        f"Delete entry {self.eid}?\nThis removes audio, transcript, json and PDF.",
                        id="confirm_title",
                    )
                    with H(id="confirm_buttons"):
                        yield Btn("Delete", id="c_delete", variant="error")
                        yield Btn("Cancel", id="c_cancel", variant="default")

            def on_button_pressed(self, event: Btn.Pressed) -> None:
                if event.button.id == "c_delete":
                    self.dismiss(True)
                else:
                    self.dismiss(False)

            def action_dismiss(self) -> None:
                self.dismiss(False)

        self.app.push_screen(ConfirmScreen(sel), _confirm_delete)

    def _do_regen(self) -> None:
        sel = self._require_selection()
        if not sel:
            self.notify("No entry selected", severity="warning")
            return
        from amnesia.core import history as history_mod
        from amnesia.core.config import get_settings

        meta = history_mod.get_entry(sel)
        if not meta:
            self.notify(f"Entry not found {sel}", severity="error")
            return
        recent = history_mod.get_recent_models(limit=5)
        default_model = meta.llm_model or get_settings().openrouter_model

        def _on_model(model: str | None) -> None:
            if model is None:
                return
            self.notify(f"Regenerating {sel} with {model}...", timeout=4)
            # Capture app while screen is still attached — worker outlives screen.
            app = self.app
            history_screen = self

            def _worker() -> None:
                from amnesia_tui.services.runner import regenerate_history_entry

                def _prog(cur: int, total: int, msg: str) -> None:
                    # Need to post to main thread? We can just log
                    pass

                try:
                    result = regenerate_history_entry(sel, llm_model=model, progress=_prog)
                    try:
                        app.call_from_thread(
                            history_screen._on_regen_success, result, sel
                        )
                    except Exception:
                        # Screen may have been dismissed; fallback to app-level notify
                        with contextlib.suppress(Exception):
                            app.call_from_thread(
                                app.notify, f"Done {sel}: {result.get('pdf')}", timeout=5
                            )
                except Exception as e:
                    try:
                        app.call_from_thread(history_screen._on_regen_error, e)
                    except Exception:
                        with contextlib.suppress(Exception):
                            app.call_from_thread(
                                app.notify, f"Error: {e}", severity="error", timeout=8
                            )

            app.run_worker(_worker, exclusive=False, thread=True)

        self.app.push_screen(
            ModelPromptScreen(
                title=f"Regenerate AI for {sel} — choose model",
                default_model=default_model,
                recent=recent,
            ),
            _on_model,
        )

    def _do_retrans(self) -> None:
        sel = self._require_selection()
        if not sel:
            self.notify("No entry selected", severity="warning")
            return
        from amnesia.core import history as history_mod
        from amnesia.core.config import get_settings

        meta = history_mod.get_entry(sel)
        if not meta:
            self.notify(f"Entry not found {sel}", severity="error")
            return
        if not Path(meta.audio_path).exists():
            self.notify("Original audio missing — cannot retranscribe", severity="error")
            return
        recent = history_mod.get_recent_models(limit=5)
        default_model = meta.llm_model or get_settings().openrouter_model

        def _on_model(model: str | None) -> None:
            if model is None:
                return
            self.notify(f"Retranscribing {sel} with model {model}...", timeout=4)
            app = self.app
            history_screen = self

            def _worker() -> None:
                from amnesia_tui.services.runner import retranscribe_history_entry

                try:
                    result = retranscribe_history_entry(
                        sel, llm_model=model, progress=lambda c, t, m: None
                    )
                    try:
                        app.call_from_thread(history_screen._on_regen_success, result, sel)
                    except Exception:
                        with contextlib.suppress(Exception):
                            app.call_from_thread(
                                app.notify, f"Done {sel}: {result.get('pdf')}", timeout=5
                            )
                except Exception as e:
                    try:
                        app.call_from_thread(history_screen._on_regen_error, e)
                    except Exception:
                        with contextlib.suppress(Exception):
                            app.call_from_thread(
                                app.notify, f"Error: {e}", severity="error", timeout=8
                            )

            app.run_worker(_worker, exclusive=False, thread=True)

        self.app.push_screen(
            ModelPromptScreen(
                title=f"Retranscribe {sel} — model for extract",
                default_model=default_model,
                recent=recent,
            ),
            _on_model,
        )

    def _on_regen_success(self, result: dict, sel: str) -> None:
        # If screen was dismissed while worker ran, fallback to app-level notify
        try:
            if not self.is_attached:
                with contextlib.suppress(Exception):
                    self.app.notify(f"Done {sel}: {result.get('pdf')}", timeout=5)
                return
        except Exception:
            return
        try:
            self.notify(f"Done {sel}: {result.get('pdf')}", timeout=5)
        except Exception:
            with contextlib.suppress(Exception):
                self.app.notify(f"Done {sel}: {result.get('pdf')}", timeout=5)
        with contextlib.suppress(Exception):
            self._load()

    def _on_regen_error(self, e: Exception) -> None:
        try:
            if not self.is_attached:
                with contextlib.suppress(Exception):
                    self.app.notify(f"Error: {e}", severity="error", timeout=8)
                return
        except Exception:
            return
        try:
            self.notify(f"Error: {e}", severity="error", timeout=8)
        except Exception:
            with contextlib.suppress(Exception):
                self.app.notify(f"Error: {e}", severity="error", timeout=8)
