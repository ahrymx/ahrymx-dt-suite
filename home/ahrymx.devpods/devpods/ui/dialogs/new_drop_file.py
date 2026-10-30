"""Name a new file in the agent's drop.

The window only collects a path. `AgentService.make_file` decides whether it
can be made, and every refusal is drawn here so the person can fix the path
without the window closing: an empty name, an absolute path, `..`, or a file
that is already there.
"""

from __future__ import annotations

from collections.abc import Callable
from pathlib import Path
from typing import ClassVar

from textual.app import ComposeResult
from textual.binding import Binding
from textual.containers import Horizontal, Vertical
from textual.screen import ModalScreen
from textual.widgets import Button, Input, Label

from devpods.core.models import Outcome


class NewDropFileDialog(ModalScreen[Path | None]):
    """Ask for a path relative to the drop, and make it. Dismisses with the path."""

    BINDINGS: ClassVar[list[Binding]] = [
        Binding("escape", "cancel", "Cancel", show=False),
    ]

    def __init__(
        self,
        base: str,
        suggestion: str,
        make: Callable[[str], tuple[Outcome, Path | None]],
    ) -> None:
        super().__init__()
        self._base = base
        self._suggestion = suggestion
        self._make = make

    def compose(self) -> ComposeResult:
        with Vertical(classes="dialog"):
            yield Label("Make a file in the drop", classes="dialog-question")
            yield Label(f"Relative to {self._base}.", classes="field-hint")
            yield Label("Path", classes="field-label")
            yield Input(value=self._suggestion, id="input-drop-file")
            yield Label("", id="dialog-error", classes="field-error")
            with Horizontal(classes="actions-row"):
                yield Button("Cancel", id="btn-dialog-cancel")
                yield Button("Make", variant="primary", id="btn-dialog-make")

    def on_mount(self) -> None:
        self.query_one("#input-drop-file", Input).focus()

    def action_cancel(self) -> None:
        self.dismiss(None)

    def on_input_submitted(self, event: Input.Submitted) -> None:
        event.stop()
        self._submit()

    def on_button_pressed(self, event: Button.Pressed) -> None:
        event.stop()
        if event.button.id == "btn-dialog-cancel":
            self.dismiss(None)
        elif event.button.id == "btn-dialog-make":
            self._submit()

    def _submit(self) -> None:
        outcome, made = self._make(self.query_one("#input-drop-file", Input).value)
        if made is None:
            self.query_one("#dialog-error", Label).update(outcome.message)
            return
        self.dismiss(made)
