"""Sway keybindings: the shortcut table, and the overrides settuings adds.

Split out of WMView, which held this alongside gaps, borders, focus policy, the
IPC log and the live workspace list -- five topics on one page, of which this
one was two thirds of the code. A shortcut table is not a window-drawing
setting, and the only thing it shared with them was a scroll position.

It is also the one view with no cards: it is a single table, and it gets the
whole page (see `build`).

It does not touch the IPC log: that widget lives on the Layout page now, and a
page re-reads `get_command_history()` when you enter it, so the log is current
when you go and look at it rather than being poked from here.
"""

from __future__ import annotations

import logging
from typing import TYPE_CHECKING

from textual.app import ComposeResult
from textual.containers import Horizontal
from textual.widgets import Button, DataTable, Label, Switch

from settuings.ui.dialogs.keybinding_dialog import KeybindingDialog
from settuings.ui.views.base import SettuingsView

if TYPE_CHECKING:
    from settuings.wm.base import WMBackend

logger = logging.getLogger(__name__)


class WMKeysView(SettuingsView):
    """Keyboard shortcut view for the active window manager."""

    view_title = "Keybindings & Shortcuts"
    view_subtitle = "The compositor's shortcuts, and the overrides settuings puts on top"

    def __init__(self, wm_backend: WMBackend, id: str | None = None) -> None:
        super().__init__(id=id)
        self.wm = wm_backend
        # The user's filter, not the compositor's: it survives a rebuild, and
        # build() draws the switch from it.
        self._hide_defaults = False

    def update_wm_backend(self, new_wm: WMBackend) -> None:
        """Take a different backend and read the whole view from it again."""
        self.wm = new_wm
        self.rebuild()

    def build(self) -> ComposeResult:
        # No StatusCard. Every other view is several cards and the collapse is
        # how you get past the one you are not using; this view is one table,
        # and wrapping it cost a title row saying what the heading above
        # already says, two columns of indent, and a fold that could only ever
        # hide the whole page. The table takes the height that is left instead
        # -- see `#wm_keys` in settuings.tcss -- so the list is as long as the
        # terminal allows and scrolls inside itself.
        with Horizontal(classes="actions-row"):
            yield Button("Add Shortcut", variant="success", id="btn-kb-add")
            yield Button("Edit Shortcut", variant="primary", id="btn-kb-edit")
            yield Button(
                "Toggle Shortcut (nop override)", variant="default", id="btn-kb-toggle"
            )
            yield Button("Delete Shortcut", variant="error", id="btn-kb-delete")
            yield Button("Refresh Shortcuts", variant="default", id="btn-kb-refresh")
        with Horizontal(classes="field-row"):
            yield Label("Hide sway defaults:", classes="field-label")
            yield Switch(value=self._hide_defaults, id="sw-hide-defaults")
            yield Label("", id="kb-count-label")
        kb_table = DataTable(id="table-keybindings")
        kb_table.cursor_type = "row"
        kb_table.zebra_stripes = True
        yield kb_table

    def after_build(self) -> None:
        self._refresh_keybindings_table()

    def _refresh_keybindings_table(self, select_combo: str | None = None) -> None:
        """Read the shortcuts and draw them.

        A failure here is reported on the page itself. It used to be swallowed,
        and the result was a table with its headings and no rows -- which reads
        as "this machine has no keyboard shortcuts" rather than as "something
        went wrong reading them", and is indistinguishable from a page that
        never finished loading.
        """
        try:
            table = self.query_one("#table-keybindings", DataTable)
            prev_combo = select_combo or self._get_selected_keybinding_combo()
            table.clear(columns=True)
            table.add_columns("Key Combo", "Action", "Category", "Source", "Status", "Description")

            hide_defaults = self._hide_defaults

            if self.wm.keybindings:
                all_bindings = self.wm.keybindings.read_keybindings()
                sys_count = sum(1 for b in all_bindings if b.tag == "system")
                settuings_count = len(all_bindings) - sys_count

                if hide_defaults:
                    bindings = [b for b in all_bindings if b.tag != "system"]
                else:
                    bindings = all_bindings

                for b in bindings:
                    stat_str = (
                        "[bold red]Disabled (nop)[/]" if b.is_disabled else "[bold green]Active[/]"
                    )
                    source_str = (
                        "[dim]sway config[/]"
                        if b.tag == "system"
                        else (
                            "[bold yellow]override[/]"
                            if b.tag == "overridden"
                            else (
                                "[bold red]nop override[/]"
                                if b.tag == "disabled"
                                else "[bold cyan]settuings[/]"
                            )
                        )
                    )
                    table.add_row(
                        b.combo,
                        b.action,
                        b.category,
                        source_str,
                        stat_str,
                        b.description or "",
                        key=b.combo,
                    )

                if prev_combo:
                    for idx, b in enumerate(bindings):
                        if b.combo == prev_combo:
                            table.move_cursor(row=idx, column=0)
                            break

                try:
                    count_lbl = self.query_one("#kb-count-label", Label)
                    if hide_defaults:
                        count_lbl.update(
                            f"Showing {len(bindings)} Settuings shortcuts ({sys_count} defaults hidden)"
                        )
                    else:
                        count_lbl.update(
                            f"Showing all {len(bindings)} shortcuts ({sys_count} defaults, {settuings_count} Settuings)"
                        )
                except Exception:
                    pass
            else:
                self._say_why_empty("This backend does not report keybindings.")
        except Exception as error:
            logger.exception("Could not read the keybindings")
            self._say_why_empty(f"Could not read the keybindings: {error}")

    def _say_why_empty(self, message: str) -> None:
        """Put the reason where the rows would have been."""
        try:
            self.query_one("#kb-count-label", Label).update(f"[bold red]{message}[/]")
        except Exception:
            logger.error("%s", message)

    def _get_selected_keybinding_combo(self) -> str | None:
        try:
            table = self.query_one("#table-keybindings", DataTable)
            if table.row_count > 0 and table.cursor_coordinate is not None:
                row_key, _ = table.coordinate_to_cell_key(table.cursor_coordinate)
                return str(row_key.value) if hasattr(row_key, "value") else str(row_key)
        except Exception:
            pass
        return None

    def on_button_pressed(self, event: Button.Pressed) -> None:
        btn_id = event.button.id
        if btn_id == "btn-kb-refresh":
            self._refresh_keybindings_table()
            self.app.notify("Refreshed keybindings", severity="information")
        elif btn_id == "btn-kb-add":
            self.app.push_screen(KeybindingDialog(binding=None), self._handle_dialog_result)
        elif btn_id == "btn-kb-edit":
            self._open_edit_dialog()
        elif btn_id == "btn-kb-delete":
            combo = self._get_selected_keybinding_combo()
            if not combo:
                self.app.notify("Select a keybinding row from the table first", severity="warning")
                return
            if self.wm.keybindings:
                bindings = {b.combo: b for b in self.wm.keybindings.read_keybindings()}
                target = bindings.get(combo)
                if target:
                    if target.tag == "system":
                        self.app.notify(
                            "Cannot delete system default bindings from sway config. Use Toggle (nop) to disable it.",
                            severity="warning",
                        )
                        return
                    self.wm.keybindings.delete_custom_binding(combo)
                    self.wm.workspaces.reload_config()
                    self.app.notify(
                        f"Deleted Settuings shortcut {combo} (Sway reloaded)",
                        severity="information",
                    )
                    self._refresh_keybindings_table()
        elif btn_id == "btn-kb-toggle":
            combo = self._get_selected_keybinding_combo()
            if not combo:
                self.app.notify("Select a keybinding row from the table first", severity="warning")
                return
            if self.wm.keybindings:
                bindings = {b.combo: b for b in self.wm.keybindings.read_keybindings()}
                target = bindings.get(combo)
                if target:
                    new_state = target.is_disabled
                    self.wm.keybindings.set_binding_enabled(target, new_state)
                    self.wm.workspaces.reload_config()
                    self.app.notify(
                        f"{'Enabled' if new_state else 'Disabled (nop override)'} {combo} (Sway reloaded)",
                        severity="information",
                    )
                    self._refresh_keybindings_table(select_combo=combo)

    def on_switch_changed(self, event: Switch.Changed) -> None:
        if event.switch.id == "sw-hide-defaults":
            self._hide_defaults = event.value
            self._refresh_keybindings_table()

    def on_data_table_row_selected(self, event: DataTable.RowSelected) -> None:
        if event.data_table.id == "table-keybindings":
            self._open_edit_dialog()

    def _open_edit_dialog(self) -> None:
        combo = self._get_selected_keybinding_combo()
        if not combo:
            self.app.notify("Select a keybinding row from the table first", severity="warning")
            return
        if self.wm.keybindings:
            bindings = {b.combo: b for b in self.wm.keybindings.read_keybindings()}
            target = bindings.get(combo)
            if target:
                self.app.push_screen(
                    KeybindingDialog(binding=target),
                    self._handle_dialog_result,
                )

    def _handle_dialog_result(self, result: dict | None) -> None:
        if not result or not self.wm.keybindings:
            return
        action = result.get("action")
        if action == "add":
            combo = result["combo"]
            cmd = result["command"]
            desc = result.get("description", "")
            self.wm.keybindings.set_custom_binding(combo=combo, action=cmd, description=desc)
            self.wm.workspaces.reload_config()
            self.app.notify(
                f"Added shortcut {combo} -> {cmd} (Sway reloaded)", severity="information"
            )
            self._refresh_keybindings_table(select_combo=combo)
        elif action == "delete":
            combo = result["combo"]
            self.wm.keybindings.delete_custom_binding(combo)
            self.wm.workspaces.reload_config()
            self.app.notify(
                f"Deleted Settuings shortcut {combo} (Sway reloaded)", severity="information"
            )
            self._refresh_keybindings_table()
        elif action == "edit_system_nop":
            binding = result["binding"]
            new_state = result["enabled"]
            if binding.is_disabled == new_state:
                self.wm.keybindings.set_binding_enabled(binding, new_state)
                self.wm.workspaces.reload_config()
                self.app.notify(
                    f"{'Enabled' if new_state else 'Disabled (nop override)'} {binding.combo} (Sway reloaded)",
                    severity="information",
                )
                self._refresh_keybindings_table(select_combo=binding.combo)
        elif action == "edit":
            old_combo = result["old_combo"]
            combo = result["combo"]
            cmd = result["command"]
            desc = result.get("description", "")
            enabled = result.get("enabled", True)
            self.wm.keybindings.edit_custom_binding(
                old_combo=old_combo,
                new_combo=combo,
                new_action=cmd,
                new_description=desc,
                enabled=enabled,
            )
            self.wm.workspaces.reload_config()
            self.app.notify(f"Updated shortcut {combo} (Sway reloaded)", severity="information")
            self._refresh_keybindings_table(select_combo=combo)
