"""Modal dialog for adding, viewing, and editing keybindings."""

from __future__ import annotations

from typing import Any

from textual.app import ComposeResult
from textual.binding import Binding
from textual.containers import Container, Horizontal, Vertical
from textual.screen import ModalScreen
from textual.widgets import Button, Input, Label, Static, Switch

import settuings.ui.layouts as _layouts  # noqa: F401
from settuings.wm.sway.keybindings import Keybinding, normalize_action


class KeybindingDialog(ModalScreen[dict[str, Any] | None]):
    """Modal dialog for adding and editing keybindings.

    Editing is restricted for system defaults (from sway config),
    except for the 'nop' toggle (which works on all keybindings).
    """

    DEFAULT_CSS = """
    KeybindingDialog {
        align: center middle;
        background: rgba(0, 0, 0, 0.7);
    }

    #dialog-container {
        width: 72;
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

    .dialog-field-hint {
        width: 1fr;
        height: auto;
        color: $text-muted;
    }

    .dialog-input {
        background: $surface;
        border: round $surface-lighten-2 50%;
        color: $text;
        height: 3;
        margin-top: 0;
    }

    .dialog-input:focus {
        border: round $primary;
        color: $primary-lighten-2;
    }

    .dialog-input.-disabled {
        opacity: 50%;
        border: round $surface-lighten-1 30%;
    }

    #dialog-system-warning {
        width: 1fr;
        height: auto;
        background: $surface-lighten-1 15%;
        border-left: thick $warning;
        color: $warning-lighten-1;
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
        binding: Keybinding | None = None,
        id: str | None = None,
    ) -> None:
        super().__init__(id=id)
        self.binding = binding
        self.is_edit = binding is not None
        self.is_system = bool(binding and binding.tag == "system")
        self._customizing_override = False

    def compose(self) -> ComposeResult:
        with Container(id="dialog-container"):
            if not self.is_edit:
                yield Label("➕  Add Keybinding", id="dialog-title")
                yield Label(
                    "Define a new shortcut combination and command to execute.",
                    id="dialog-hint",
                )
            elif self.is_system:
                yield Label("🔒  Keybinding Details (System Default)", id="dialog-title")
                yield Label(
                    "This binding is defined in your main Sway config (~/.config/sway/config).",
                    id="dialog-hint",
                )
                yield Static(
                    "Sway config defaults cannot have their shortcut or command modified directly.\n"
                    "However, you can toggle them active/disabled (via 'nop' override) or create an override.",
                    id="dialog-system-warning",
                )
            else:
                yield Label("✏️   Edit Keybinding", id="dialog-title")
                yield Label(
                    "Modify this Settuings-managed key combination or command.",
                    id="dialog-hint",
                )

            with Vertical(classes="dialog-field-row"):
                yield Label("Shortcut Combination:", classes="dialog-field-label")
                combo_val = self.binding.combo if self.binding else ""
                yield Input(
                    value=combo_val,
                    placeholder="e.g. Mod4+Return, Mod1+Shift+t",
                    id="input-dialog-combo",
                    disabled=self.is_system,
                    classes="dialog-input" + (" -disabled" if self.is_system else ""),
                )

            with Vertical(classes="dialog-field-row"):
                yield Label("Command / Action:", classes="dialog-field-label")
                act_val = ""
                if self.binding:
                    act_val = "" if self.binding.action.strip() == "nop" else self.binding.action
                yield Input(
                    value=act_val,
                    placeholder="e.g. exec alacritty, or grim -g (auto-prefixed with exec)",
                    id="input-dialog-action",
                    disabled=self.is_system,
                    classes="dialog-input" + (" -disabled" if self.is_system else ""),
                )
                yield Label(
                    "Shell commands (e.g. grim, firefox) are automatically prefixed with 'exec'.",
                    classes="dialog-field-hint",
                )

            with Vertical(classes="dialog-field-row"):
                yield Label("Description (optional):", classes="dialog-field-label")
                desc_val = self.binding.description if self.binding else ""
                yield Input(
                    value=desc_val,
                    placeholder="e.g. Launch Terminal",
                    id="input-dialog-desc",
                    disabled=self.is_system,
                    classes="dialog-input" + (" -disabled" if self.is_system else ""),
                )

            if self.is_edit:
                with Horizontal(id="dialog-switch-row"):
                    yield Label("Enabled (nop override when off):", id="dialog-switch-label")
                    yield Switch(
                        value=not (self.binding.is_disabled if self.binding else False),
                        id="sw-dialog-enabled",
                    )

            with Horizontal(id="dialog-actions-row"):
                if self.is_system:
                    yield Button(
                        "Override in Settuings", variant="primary", id="btn-dialog-override"
                    )
                    yield Button("Save (Toggle nop)", variant="success", id="btn-dialog-save")
                elif self.is_edit:
                    yield Button("Delete", variant="error", id="btn-dialog-delete")
                    yield Button("Save Changes", variant="success", id="btn-dialog-save")
                else:
                    yield Button("Add Shortcut", variant="success", id="btn-dialog-save")
                yield Button("Cancel", variant="default", id="btn-dialog-cancel")

    def action_cancel(self) -> None:
        self.dismiss(None)

    def on_button_pressed(self, event: Button.Pressed) -> None:
        btn_id = event.button.id
        if btn_id == "btn-dialog-cancel":
            self.dismiss(None)
        elif btn_id == "btn-dialog-delete" and self.binding:
            self.dismiss({"action": "delete", "combo": self.binding.combo})
        elif btn_id == "btn-dialog-override" and self.binding:
            # Unlock fields so user can customize this system binding as an override
            self._customizing_override = True
            self.is_system = False
            inp_combo = self.query_one("#input-dialog-combo", Input)
            inp_action = self.query_one("#input-dialog-action", Input)
            inp_desc = self.query_one("#input-dialog-desc", Input)
            inp_combo.disabled = False
            inp_action.disabled = False
            inp_desc.disabled = False
            inp_combo.remove_class("-disabled")
            inp_action.remove_class("-disabled")
            inp_desc.remove_class("-disabled")
            event.button.display = False
            save_btn = self.query_one("#btn-dialog-save", Button)
            save_btn.label = "Save Override"
            self.query_one("#dialog-title", Label).update(
                "✏️   Customize Keybinding (Settuings Override)"
            )
            self.query_one("#dialog-hint", Label).update(
                "This will save an override in settuings-keybinds.conf without altering sway config."
            )
            try:
                self.query_one("#dialog-system-warning", Static).display = False
            except Exception:
                pass
            self.notify(
                "Inputs unlocked. You can now edit the shortcut or command.", severity="information"
            )
        elif btn_id == "btn-dialog-save":
            self._handle_save()

    def _handle_save(self) -> None:
        if self.is_system and not self._customizing_override:
            # System defaults: only nop toggle state is updated
            sw = self.query_one("#sw-dialog-enabled", Switch)
            self.dismiss(
                {
                    "action": "edit_system_nop",
                    "binding": self.binding,
                    "enabled": sw.value,
                }
            )
            return

        # Settuings entry (new, edited, or converted override)
        combo = self.query_one("#input-dialog-combo", Input).value.strip()
        raw_action = self.query_one("#input-dialog-action", Input).value.strip()
        desc = self.query_one("#input-dialog-desc", Input).value.strip()

        if not combo:
            self.notify("Shortcut combination cannot be empty.", severity="error")
            return
        if not raw_action:
            self.notify("Command / action cannot be empty.", severity="error")
            return

        action = normalize_action(raw_action)

        enabled = True
        try:
            enabled = self.query_one("#sw-dialog-enabled", Switch).value
        except Exception:
            pass

        if not self.is_edit:
            self.dismiss(
                {
                    "action": "add",
                    "combo": combo,
                    "command": action,
                    "description": desc,
                    "enabled": enabled,
                }
            )
        else:
            old_combo = self.binding.combo if self.binding else combo
            self.dismiss(
                {
                    "action": "edit",
                    "old_combo": old_combo,
                    "combo": combo,
                    "command": action,
                    "description": desc,
                    "enabled": enabled,
                }
            )
