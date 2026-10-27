"""Modal dialog for creating or renaming a profile organization folder."""

from __future__ import annotations

from textual.app import ComposeResult
from textual.binding import Binding
from textual.containers import Horizontal, Vertical
from textual.screen import ModalScreen
from textual.widgets import Button, Input, Label


class FolderModal(ModalScreen[str | None]):
    """Modal dialog to enter or edit a folder name."""

    BINDINGS = [
        Binding("escape", "cancel", "Cancel", show=False),
    ]

    def __init__(
        self,
        title: str = "New Folder",
        initial_name: str = "",
    ) -> None:
        super().__init__()
        self._title = title
        self._initial_name = initial_name

    def compose(self) -> ComposeResult:
        with Vertical(id="folder-dialog", classes="modal-box"):
            yield Label(self._title, classes="modal-title")
            yield Label("Folder Name:", classes="field-label")
            yield Input(
                value=self._initial_name,
                placeholder="e.g. Backups, Media, Servers, Work",
                id="inp-folder-name",
            )
            with Horizontal(classes="modal-actions"):
                yield Button("Save Folder", id="btn-folder-save", variant="primary")
                yield Button("Cancel", id="btn-folder-cancel")

    def on_button_pressed(self, event: Button.Pressed) -> None:
        if event.button.id == "btn-folder-cancel":
            self.dismiss(None)
        elif event.button.id == "btn-folder-save":
            self._save()

    def on_input_submitted(self, event: Input.Submitted) -> None:
        if event.input.id == "inp-folder-name":
            self._save()

    def _save(self) -> None:
        name = self.query_one("#inp-folder-name", Input).value.strip()
        self.dismiss(name or None)

    def action_cancel(self) -> None:
        self.dismiss(None)
