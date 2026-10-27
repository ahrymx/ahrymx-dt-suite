"""Modal dialog for unlocking a LUKS container via udisksctl."""

from __future__ import annotations

from textual.app import ComposeResult
from textual.binding import Binding
from textual.containers import Container, Horizontal, Vertical
from textual.screen import ModalScreen
from textual.widgets import Button, Input, Label

import settuings.ui.layouts as _layouts  # noqa: F401


class LuksUnlockDialog(ModalScreen[str | None]):
    """Prompt for a LUKS passphrase to unlock an encrypted block device."""

    DEFAULT_CSS = """
    LuksUnlockDialog {
        align: center middle;
        background: rgba(0, 0, 0, 0.7);
    }
    #dialog-container {
        width: 68;
        max-width: 95%;
        height: auto;
        background: $surface;
        border: round $primary;
        padding: 1 2;
    }
    #dialog-title {
        width: 1fr;
        height: auto;
        text-style: bold;
        color: $primary-lighten-2;
        margin-bottom: 0;
    }
    #dialog-hint {
        width: 1fr;
        height: auto;
        color: $text-muted;
        margin-bottom: 1;
    }
    .dialog-field-row {
        height: auto;
        margin-bottom: 1;
    }
    .dialog-field-label {
        width: 1fr;
        height: auto;
        color: $text;
        text-style: bold;
        margin-bottom: 0;
    }
    .dialog-input {
        background: $surface;
        border: round $surface-lighten-2 50%;
        color: $text;
        height: 3;
    }
    .dialog-input:focus {
        border: round $primary;
        color: $primary-lighten-2;
    }
    #dialog-actions-row {
        layout: wrap;
        height: auto;
        min-height: 1;
        align: right top;
        margin-top: 1;
    }
    #dialog-actions-row Button {
        margin-left: 1;
    }
    """

    BINDINGS = [
        Binding("escape", "cancel", "Cancel", show=False),
    ]

    def __init__(self, device_path: str, id: str | None = None) -> None:
        super().__init__(id=id)
        self.device_path = device_path

    def compose(self) -> ComposeResult:
        with Container(id="dialog-container"):
            yield Label(f"Unlock {self.device_path}", id="dialog-title")
            yield Label(
                "Enter the LUKS passphrase. It is sent to udisksctl over stdin "
                "(--key-file /dev/stdin) and is never written to disk.",
                id="dialog-hint",
            )
            with Vertical(classes="dialog-field-row"):
                yield Label("Passphrase:", classes="dialog-field-label")
                yield Input(
                    password=True,
                    placeholder="LUKS passphrase",
                    id="input-luks-passphrase",
                    classes="dialog-input",
                )
            with Horizontal(id="dialog-actions-row"):
                yield Button("Unlock", variant="primary", id="btn-dialog-unlock")
                yield Button("Cancel", variant="default", id="btn-dialog-cancel")

    def on_mount(self) -> None:
        self.query_one("#input-luks-passphrase", Input).focus()

    def action_cancel(self) -> None:
        self.dismiss(None)

    def _submit(self) -> None:
        passphrase = self.query_one("#input-luks-passphrase", Input).value
        if not passphrase:
            self.notify("Passphrase cannot be empty.", severity="error")
            return
        self.dismiss(passphrase)

    def on_input_submitted(self, event: Input.Submitted) -> None:
        if event.input.id == "input-luks-passphrase":
            self._submit()

    def on_button_pressed(self, event: Button.Pressed) -> None:
        if event.button.id == "btn-dialog-cancel":
            self.dismiss(None)
        elif event.button.id == "btn-dialog-unlock":
            self._submit()
