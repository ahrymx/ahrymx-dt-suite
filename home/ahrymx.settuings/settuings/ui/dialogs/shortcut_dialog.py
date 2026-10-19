"""Modal dialog for creating and editing desktop application shortcuts."""

from __future__ import annotations

from pathlib import Path
from typing import Any

from textual.app import ComposeResult
from textual.binding import Binding
from textual.containers import Container, Horizontal, Vertical
from textual.screen import ModalScreen
from textual.widgets import Button, Input, Label, Static, Switch

import settuings.ui.layouts as _layouts  # noqa: F401
from settuings.services.shortcuts import DesktopEntry


class ShortcutDialog(ModalScreen[dict[str, Any] | None]):
    """Modal dialog for creating or customizing a .desktop application launcher."""

    DEFAULT_CSS = """
    ShortcutDialog {
        align: center middle;
        background: rgba(0, 0, 0, 0.7);
    }
    #dialog-container {
        width: 74;
        max-width: 95%;
        height: auto;
        max-height: 90%;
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
    #dialog-system-notice {
        width: 1fr;
        height: auto;
        background: $surface-lighten-1 15%;
        border-left: thick $primary;
        color: $primary-lighten-1;
        padding: 0 1;
        margin-bottom: 1;
    }
    #dialog-switch-row {
        height: auto;
        min-height: 3;
        align: left middle;
        margin-top: 1;
        margin-bottom: 1;
    }
    #dialog-switch-label {
        width: auto;
        height: auto;
        color: $text;
        text-style: bold;
        margin-right: 2;
    }
    #dialog-actions-row {
        layout: wrap;
        height: auto;
        min-height: 3;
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
        entry: DesktopEntry | None = None,
        id: str | None = None,
    ) -> None:
        super().__init__(id=id)
        self.entry = entry
        self.is_edit = entry is not None
        self.is_system = bool(entry and not entry.is_user_owned)

    def compose(self) -> ComposeResult:
        with Container(id="dialog-container"):
            if not self.is_edit:
                yield Label("➕  Create Application Launcher", id="dialog-title")
                yield Label("Create a new .desktop entry in ~/.local/share/applications.", id="dialog-hint")
            elif self.is_system:
                yield Label("✏️   Customize Application Launcher", id="dialog-title")
                yield Label("Creating a user-local override for a system application.", id="dialog-hint")
                yield Static(
                    "This system launcher will be copied to ~/.local/share/applications/ with your edits,\n"
                    "cleanly shadowing the system version without requiring root permissions.",
                    id="dialog-system-notice",
                )
            else:
                yield Label("✏️   Edit Application Launcher", id="dialog-title")
                yield Label("Modify user application launcher (~/.local/share/applications).", id="dialog-hint")

            with Vertical(classes="dialog-field-row"):
                yield Label("Application Name:", classes="dialog-field-label")
                name_val = self.entry.name if self.entry else ""
                yield Input(
                    value=name_val,
                    placeholder="e.g. My Script, SuperApp",
                    id="input-sc-name",
                    classes="dialog-input",
                )

            with Vertical(classes="dialog-field-row"):
                yield Label("Executable Command:", classes="dialog-field-label")
                exec_val = self.entry.exec_cmd if self.entry else ""
                yield Input(
                    value=exec_val,
                    placeholder="e.g. /usr/local/bin/app --gui %u",
                    id="input-sc-exec",
                    classes="dialog-input",
                )

            with Vertical(classes="dialog-field-row"):
                yield Label("Icon Name or Path (optional):", classes="dialog-field-label")
                icon_val = self.entry.icon if self.entry else ""
                yield Input(
                    value=icon_val,
                    placeholder="e.g. utilities-terminal, firefox, or /path/to/icon.png",
                    id="input-sc-icon",
                    classes="dialog-input",
                )

            with Vertical(classes="dialog-field-row"):
                yield Label("Categories (semicolon-separated):", classes="dialog-field-label")
                cat_val = self.entry.categories if self.entry else "Utility;"
                yield Input(
                    value=cat_val,
                    placeholder="e.g. Utility;Development;System;",
                    id="input-sc-categories",
                    classes="dialog-input",
                )

            with Vertical(classes="dialog-field-row"):
                yield Label("Comment / Tooltip:", classes="dialog-field-label")
                comm_val = self.entry.comment if self.entry else ""
                yield Input(
                    value=comm_val,
                    placeholder="e.g. Launch my custom workflow",
                    id="input-sc-comment",
                    classes="dialog-input",
                )

            with Horizontal(id="dialog-switch-row"):
                yield Label("Launch inside terminal:", id="dialog-switch-label")
                yield Switch(value=self.entry.terminal if self.entry else False, id="sw-sc-terminal")

            with Horizontal(id="dialog-actions-row"):
                save_label = "Save Override" if self.is_system else "Save Launcher"
                yield Button(save_label, variant="success", id="btn-dialog-save")
                yield Button("Cancel", variant="default", id="btn-dialog-cancel")

    def action_cancel(self) -> None:
        self.dismiss(None)

    def on_button_pressed(self, event: Button.Pressed) -> None:
        if event.button.id == "btn-dialog-cancel":
            self.dismiss(None)
        elif event.button.id == "btn-dialog-save":
            name = self.query_one("#input-sc-name", Input).value.strip()
            exec_cmd = self.query_one("#input-sc-exec", Input).value.strip()
            icon = self.query_one("#input-sc-icon", Input).value.strip()
            categories = self.query_one("#input-sc-categories", Input).value.strip()
            comment = self.query_one("#input-sc-comment", Input).value.strip()
            terminal = self.query_one("#sw-sc-terminal", Switch).value

            if not name:
                self.notify("Application name cannot be empty.", severity="error")
                return
            if not exec_cmd:
                self.notify("Executable command cannot be empty.", severity="error")
                return

            if categories and not categories.endswith(";"):
                categories += ";"

            updated_entry = DesktopEntry(
                path=self.entry.path if self.entry else Path("."),
                name=name,
                exec_cmd=exec_cmd,
                icon=icon,
                comment=comment,
                categories=categories,
                terminal=terminal,
                no_display=self.entry.no_display if self.entry else False,
            )

            self.dismiss(
                {
                    "is_edit": self.is_edit,
                    "is_system": self.is_system,
                    "entry": updated_entry,
                }
            )
