"""Modal dialog to select a Claude Code alias for the agent environment session."""

from __future__ import annotations

from typing import ClassVar

from textual.app import ComposeResult
from textual.binding import Binding
from textual.containers import Horizontal, Vertical
from textual.screen import ModalScreen
from textual.widgets import Button, Label, Select


class SelectAliasDialog(ModalScreen[str | None]):
    """Select a Claude Code alias / account profile for the agent session."""

    BINDINGS: ClassVar[list[Binding]] = [
        Binding("escape", "cancel", "Cancel", show=False),
    ]

    def __init__(self, accounts: list[str], current: str = "") -> None:
        super().__init__()
        self._accounts = accounts
        self._current = current

    def compose(self) -> ComposeResult:
        options: list[tuple[str, str]] = [("default (claude)", "")]
        for acc in self._accounts:
            options.append((f"claude-{acc}", acc))
        valid_values = {v for _, v in options}
        selected = self._current if self._current in valid_values else ""

        with Vertical(classes="dialog"):
            yield Label("Select Claude Code account alias", classes="dialog-question")
            yield Label(
                "Chooses which account profile the agent environment launches with.",
                classes="field-hint",
            )
            yield Label("Alias", classes="field-label")
            yield Select(
                options,
                value=selected,
                allow_blank=False,
                id="select-agent-alias",
            )
            with Horizontal(classes="actions-row"):
                yield Button("Cancel", id="btn-dialog-cancel")
                yield Button("Select", variant="primary", id="btn-dialog-select")

    def on_mount(self) -> None:
        self.query_one("#select-agent-alias", Select).focus()

    def action_cancel(self) -> None:
        self.dismiss(None)

    def on_button_pressed(self, event: Button.Pressed) -> None:
        event.stop()
        if event.button.id == "btn-dialog-cancel":
            self.dismiss(None)
        elif event.button.id == "btn-dialog-select":
            selected = self.query_one("#select-agent-alias", Select).value
            self.dismiss(str(selected) if selected is not None else "")
