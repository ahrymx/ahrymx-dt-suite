"""Modal dialog to name and create a new host Claude account profile.

Scaffolds `~/.claude/<name>/.config/claude-code` and `.claude.json` on the host,
so that when mounted into containers, the profile is ready for use.
"""

from __future__ import annotations

import re
from typing import ClassVar

from textual.app import ComposeResult
from textual.binding import Binding
from textual.containers import Horizontal, Vertical
from textual.screen import ModalScreen
from textual.widgets import Button, Input, Label

from devpods.core.claude import CLAUDE_INTERNAL_DIRS

_NAME_SAFE = re.compile(r"^[a-zA-Z0-9_-]+$")


class AddAccountDialog(ModalScreen[str | None]):
    """Dialog prompting for a new Claude account profile name."""

    BINDINGS: ClassVar[list[Binding]] = [
        Binding("escape", "cancel", "Cancel", show=False),
    ]

    def compose(self) -> ComposeResult:
        with Vertical(classes="dialog"):
            yield Label("Add Claude Code account profile", classes="dialog-question")
            yield Label(
                "Creates ~/.claude/<name>/.config/claude-code on the host for container credential mounts.",
                classes="field-hint",
            )
            yield Label("Account name", classes="field-label")
            yield Input(placeholder="e.g. work, personal", id="input-account-name")
            yield Label("", id="dialog-error", classes="field-error")
            with Horizontal(classes="actions-row"):
                yield Button("Cancel", id="btn-dialog-cancel")
                yield Button("Create", variant="primary", id="btn-dialog-create")

    def on_mount(self) -> None:
        self.query_one("#input-account-name", Input).focus()

    def action_cancel(self) -> None:
        self.dismiss(None)

    def on_input_submitted(self, event: Input.Submitted) -> None:
        event.stop()
        self._submit()

    def on_button_pressed(self, event: Button.Pressed) -> None:
        event.stop()
        if event.button.id == "btn-dialog-cancel":
            self.dismiss(None)
        elif event.button.id == "btn-dialog-create":
            self._submit()

    def _submit(self) -> None:
        name = self.query_one("#input-account-name", Input).value.strip()
        error_label = self.query_one("#dialog-error", Label)
        if not name:
            error_label.update("Account name cannot be empty.")
            return
        if not _NAME_SAFE.match(name):
            error_label.update("Name must be alphanumeric with hyphens or underscores.")
            return
        if name.lower() in CLAUDE_INTERNAL_DIRS:
            error_label.update(f"'{name}' is a reserved internal Claude directory name.")
            return
        error_label.update("")
        self.dismiss(name)
