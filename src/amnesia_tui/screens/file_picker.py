from __future__ import annotations

import contextlib
from pathlib import Path

from textual.app import ComposeResult
from textual.containers import Horizontal, Vertical
from textual.screen import ModalScreen
from textual.widgets import Button, DirectoryTree, Input, Label, Static


class FilePickerScreen(ModalScreen[Path | None]):
    """Modal file picker using DirectoryTree.

    * Shows DirectoryTree rooted at `start_dir`
    * Allows navigating filesystem
    * Displays selected path in Input for manual edit
    * Dismisses with selected Path or None
    * Supports last-used directory via caller
    """

    DEFAULT_CSS = """
    FilePickerScreen {
        align: center middle;
    }
    #picker_dialog {
        width: 90;
        height: 30;
        min-width: 60;
        min-height: 20;
        background: $surface;
        border: thick $primary;
        padding: 1 2;
    }
    #picker_title {
        text-align: center;
        text-style: bold;
        color: $primary;
        margin-bottom: 1;
    }
    #picker_tree {
        height: 1fr;
        border: solid $secondary;
        margin-bottom: 1;
    }
    #picker_path {
        width: 1fr;
        margin-bottom: 1;
    }
    #picker_buttons {
        height: 3;
        align: center middle;
    }
    #picker_buttons Button {
        margin: 0 1;
    }
    """

    def __init__(
        self,
        start_dir: Path | str | None = None,
        *,
        title: str = "Select audio file",
        must_exist: bool = False,
        name: str | None = None,
        id: str | None = None,
        classes: str | None = None,
    ) -> None:
        super().__init__(name=name, id=id, classes=classes)
        if start_dir is None:
            start = Path.cwd()
        else:
            start = Path(start_dir)
            # If start is a file, use its parent
            if start.is_file():
                start = start.parent
            # If start doesn't exist or is not dir, fallback to cwd
            if not start.exists() or not start.is_dir():
                # Try parent chain
                p = start
                while p != p.parent and not p.exists():
                    p = p.parent
                start = p if p.exists() and p.is_dir() else Path.cwd()
            # For file picker rooted at directory, use the dir itself
            # If start is a directory with audio file parent case already handled
        self._start_dir = start.resolve() if start.exists() else Path.cwd().resolve()
        self._selected: Path | None = None
        self._title = title
        self._must_exist = must_exist

    def compose(self) -> ComposeResult:
        with Vertical(id="picker_dialog"):
            yield Static(self._title, id="picker_title")
            yield DirectoryTree(str(self._start_dir), id="picker_tree")
            with Horizontal():
                yield Label("Path:", classes="label")
                initial = str(self._selected) if self._selected else str(self._start_dir)
                yield Input(value=initial, placeholder=str(self._start_dir), id="picker_path")
            with Horizontal(id="picker_buttons"):
                yield Button("Select", id="picker_select", variant="primary")
                yield Button("Cancel", id="picker_cancel", variant="default")
                yield Button("Up", id="picker_up", variant="default")

    def on_mount(self) -> None:
        self.query_one("#picker_tree", DirectoryTree).focus()

    def on_directory_tree_file_selected(self, event: DirectoryTree.FileSelected) -> None:
        self._selected = event.path
        with contextlib.suppress(Exception):
            self.query_one("#picker_path", Input).value = str(event.path)

    def on_directory_tree_directory_selected(self, event: DirectoryTree.DirectorySelected) -> None:
        self._selected = event.path
        with contextlib.suppress(Exception):
            self.query_one("#picker_path", Input).value = str(event.path)

    def on_button_pressed(self, event: Button.Pressed) -> None:
        btn = event.button.id
        if btn == "picker_select":
            self._do_select()
        elif btn == "picker_cancel":
            self.dismiss(None)
        elif btn == "picker_up":
            self._go_up()

    def _go_up(self) -> None:
        tree = self.query_one("#picker_tree", DirectoryTree)
        parent = tree.path.parent
        if parent.exists() and parent != tree.path:
            tree.path = str(parent)
            with contextlib.suppress(Exception):
                self.query_one("#picker_path", Input).value = str(parent)
            self._selected = parent

    def _do_select(self) -> None:
        inp = self.query_one("#picker_path", Input)
        raw = inp.value.strip() or str(self._start_dir)
        p = Path(raw).expanduser()
        # If not absolute, resolve relative to start_dir
        if not p.is_absolute():
            p = (self._start_dir / p).resolve()
        else:
            # Expand ~ already, resolve
            with contextlib.suppress(Exception):
                p = p.resolve()
        # If path is directory, dismiss with directory (caller can handle)
        # But for audio picker, if directory selected, we try to keep it as selection; caller expects file.
        # We allow any path; validation happens in main app.
        self.dismiss(p)

    def on_input_submitted(self, event: Input.Submitted) -> None:
        if event.input.id == "picker_path":
            self._do_select()
