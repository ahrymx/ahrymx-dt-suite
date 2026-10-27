"""Modal dialogs for adding and editing startup commands and XDG autostart entries."""

from __future__ import annotations

from typing import Any

from textual.app import ComposeResult
from textual.binding import Binding
from textual.containers import Container, Horizontal, Vertical
from textual.screen import ModalScreen
from textual.widgets import Button, Input, Label, Select

import settuings.ui.layouts as _layouts  # noqa: F401
from settuings.services.autostart import XdgAutostartEntry
from settuings.wm.sway.startup import StartupEntry


class StartupCommandDialog(ModalScreen[dict[str, Any] | None]):
    """Modal dialog for adding or editing a Sway exec / exec_always startup command."""

    DEFAULT_CSS = """
    StartupCommandDialog {
        align: center middle;
        background: rgba(0, 0, 0, 0.7);
    }
    #dialog-container {
        width: 70;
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

    def __init__(
        self,
        entry: StartupEntry | None = None,
        index: int | None = None,
        id: str | None = None,
    ) -> None:
        super().__init__(id=id)
        self.entry = entry
        self.index = index
        self.is_edit = entry is not None

    def compose(self) -> ComposeResult:
        with Container(id="dialog-container"):
            if self.is_edit:
                yield Label("✏️   Edit Sway Startup Command", id="dialog-title")
                yield Label("Modify the command or execution mode in settuings-startup.conf.", id="dialog-hint")
            else:
                yield Label("➕  Add Sway Startup Command", id="dialog-title")
                yield Label("Define a command executed when Sway starts.", id="dialog-hint")

            with Vertical(classes="dialog-field-row"):
                yield Label("Command to execute:", classes="dialog-field-label")
                cmd_val = self.entry.cmd if self.entry else ""
                yield Input(
                    value=cmd_val,
                    placeholder="e.g. waybar, mako, or ~/.config/sway/scripts/idle.sh",
                    id="input-startup-cmd",
                    classes="dialog-input",
                )

            with Vertical(classes="dialog-field-row"):
                yield Label("Execution Type:", classes="dialog-field-label")
                exec_val = self.entry.exec_type if self.entry else "exec"
                options = [
                    ("exec (run once when Sway starts)", "exec"),
                    ("exec_always (run on start & every reload)", "exec_always"),
                ]
                yield Select(options, value=exec_val, id="sel-startup-type", allow_blank=False)

            with Horizontal(id="dialog-actions-row"):
                yield Button("Save", variant="success", id="btn-dialog-save")
                yield Button("Cancel", variant="default", id="btn-dialog-cancel")

    def action_cancel(self) -> None:
        self.dismiss(None)

    def on_button_pressed(self, event: Button.Pressed) -> None:
        if event.button.id == "btn-dialog-cancel":
            self.dismiss(None)
        elif event.button.id == "btn-dialog-save":
            cmd = self.query_one("#input-startup-cmd", Input).value.strip()
            if not cmd:
                self.notify("Command cannot be empty.", severity="error")
                return
            exec_type = str(self.query_one("#sel-startup-type", Select).value)
            self.dismiss(
                {
                    "is_edit": self.is_edit,
                    "index": self.index,
                    "entry": StartupEntry(cmd=cmd, exec_type=exec_type),
                }
            )


class XdgAutostartDialog(ModalScreen[dict[str, Any] | None]):
    """Modal dialog for adding a new XDG Autostart application launcher."""

    DEFAULT_CSS = """
    XdgAutostartDialog {
        align: center middle;
        background: rgba(0, 0, 0, 0.7);
    }
    #dialog-container {
        width: 70;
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

    def __init__(
        self,
        entry: XdgAutostartEntry | None = None,
        id: str | None = None,
    ) -> None:
        super().__init__(id=id)
        self.entry = entry
        self.is_edit = entry is not None

    def compose(self) -> ComposeResult:
        with Container(id="dialog-container"):
            if self.is_edit:
                yield Label("✏️   Edit XDG Autostart Entry", id="dialog-title")
                yield Label("Modify user autostart entry (~/.config/autostart).", id="dialog-hint")
            else:
                yield Label("➕  Add XDG Autostart Entry", id="dialog-title")
                yield Label("Creates an autostart desktop file in ~/.config/autostart.", id="dialog-hint")

            with Vertical(classes="dialog-field-row"):
                yield Label("Application Name:", classes="dialog-field-label")
                name_val = self.entry.name if self.entry else ""
                yield Input(
                    value=name_val,
                    placeholder="e.g. Discord, Nextcloud, Flameshot",
                    id="input-xdg-name",
                    classes="dialog-input",
                )

            with Vertical(classes="dialog-field-row"):
                yield Label("Exec Command:", classes="dialog-field-label")
                exec_val = self.entry.exec_cmd if self.entry else ""
                yield Input(
                    value=exec_val,
                    placeholder="e.g. discord --start-minimized",
                    id="input-xdg-exec",
                    classes="dialog-input",
                )

            with Vertical(classes="dialog-field-row"):
                yield Label("Description / Comment (optional):", classes="dialog-field-label")
                comm_val = self.entry.comment if self.entry else ""
                yield Input(
                    value=comm_val,
                    placeholder="e.g. Messaging client",
                    id="input-xdg-comment",
                    classes="dialog-input",
                )

            with Horizontal(id="dialog-actions-row"):
                yield Button("Save", variant="success", id="btn-dialog-save")
                yield Button("Cancel", variant="default", id="btn-dialog-cancel")

    def action_cancel(self) -> None:
        self.dismiss(None)

    def on_button_pressed(self, event: Button.Pressed) -> None:
        if event.button.id == "btn-dialog-cancel":
            self.dismiss(None)
        elif event.button.id == "btn-dialog-save":
            name = self.query_one("#input-xdg-name", Input).value.strip()
            exec_cmd = self.query_one("#input-xdg-exec", Input).value.strip()
            comment = self.query_one("#input-xdg-comment", Input).value.strip()
            if not name:
                self.notify("Application name cannot be empty.", severity="error")
                return
            if not exec_cmd:
                self.notify("Exec command cannot be empty.", severity="error")
                return
            self.dismiss(
                {
                    "is_edit": self.is_edit,
                    "entry": XdgAutostartEntry(
                        name=name,
                        exec_cmd=exec_cmd,
                        comment=comment,
                        enabled=self.entry.enabled if self.entry else True,
                        is_user_owned=True,
                        desktop_file=self.entry.desktop_file if self.entry else None,
                    ),
                }
            )
