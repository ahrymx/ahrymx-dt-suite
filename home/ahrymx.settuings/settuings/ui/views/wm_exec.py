"""Sway startup directives: the `exec` and `exec_always` half of session startup.

Split out of StartupView, which used to hold this and XDG autostart in one
page. They are two different systems that happen to both start programs: this
one is the compositor's, lives in settuings-startup.conf, and means nothing
under a different window manager -- which is why it belongs under Window
Manager, beside Displays and Inputs, rather than under Apps.
"""

from __future__ import annotations

from typing import TYPE_CHECKING

from textual.app import ComposeResult
from textual.containers import Horizontal
from textual.widgets import Button, DataTable, Label

from settuings.ui.dialogs.startup_dialog import StartupCommandDialog
from settuings.ui.views.base import SettuingsView
from settuings.ui.widgets.status_card import StatusCard
from settuings.wm.sway.startup import StartupEntry

if TYPE_CHECKING:
    from settuings.wm.base import WMBackend


class WMExecView(SettuingsView):
    """Configuration view for the compositor's startup directives."""

    view_title = "Startup Programs"
    view_subtitle = "Commands the window manager runs with your session"

    def __init__(
        self,
        wm_backend: WMBackend,
        id: str | None = None,
    ) -> None:
        super().__init__(id=id)
        self.wm = wm_backend
        self._sway_entries: list[StartupEntry] = []

    def update_wm_backend(self, wm_backend: WMBackend) -> None:
        """Take a different backend and read the whole view from it again."""
        self.wm = wm_backend
        self.rebuild()

    def build(self) -> ComposeResult:
        with StatusCard("Sway Startup Directives"):
            yield Label(
                "Commands managed in settuings-startup.conf. "
                "'exec' runs once on startup; 'exec_always' re-executes on config reloads.",
                classes="field-hint",
            )
            yield DataTable(id="table-sway-startup", cursor_type="row")
            with Horizontal(classes="actions-row"):
                yield Button("+ Add Command", variant="success", id="btn-sway-add")
                yield Button("Edit", variant="primary", id="btn-sway-edit")
                yield Button("Delete", variant="error", id="btn-sway-delete")
                yield Button("▲ Move Up", id="btn-sway-up")
                yield Button("▼ Move Down", id="btn-sway-down")
                yield Button("Reload Sway", id="btn-sway-reload")

    def after_build(self) -> None:
        table_sway = self.query_one("#table-sway-startup", DataTable)
        table_sway.add_columns("#", "Type", "Command")
        self._refresh_sway_table()

    def _refresh_sway_table(self, select_idx: int | None = None) -> None:
        table = self.query_one("#table-sway-startup", DataTable)
        table.clear()
        self._sway_entries = []

        if not self.wm.startup:
            return

        self._sway_entries = self.wm.startup.read_config()
        for idx, entry in enumerate(self._sway_entries):
            type_styled = f"[bold cyan]{entry.exec_type}[/bold cyan]"
            table.add_row(str(idx + 1), type_styled, entry.cmd, key=str(idx))

        if self._sway_entries:
            target_row = 0
            if select_idx is not None and 0 <= select_idx < len(self._sway_entries):
                target_row = select_idx
            table.cursor_coordinate = (target_row, 0)

    def _get_selected_sway_index(self) -> int | None:
        table = self.query_one("#table-sway-startup", DataTable)
        if not self._sway_entries or table.row_count == 0:
            return None
        row_idx = table.cursor_coordinate.row
        if 0 <= row_idx < len(self._sway_entries):
            return row_idx
        return None

    def on_button_pressed(self, event: Button.Pressed) -> None:
        btn_id = event.button.id

        if btn_id == "btn-sway-add":
            self.app.push_screen(
                StartupCommandDialog(entry=None),
                self._handle_sway_dialog_result,
            )
        elif btn_id == "btn-sway-edit":
            idx = self._get_selected_sway_index()
            if idx is None:
                self.app.notify("Select a Sway command from the table first.", severity="warning")
                return
            self.app.push_screen(
                StartupCommandDialog(entry=self._sway_entries[idx], index=idx),
                self._handle_sway_dialog_result,
            )
        elif btn_id == "btn-sway-delete":
            idx = self._get_selected_sway_index()
            if idx is None:
                self.app.notify("Select a Sway command to delete.", severity="warning")
                return
            entry = self._sway_entries[idx]
            if self.wm.startup:
                res = self.wm.startup.remove(entry.cmd)
                if res.success:
                    self.app.notify(f"Removed '{entry.cmd}' from startup.", severity="information")
                    self._refresh_sway_table()
                else:
                    self.app.notify(f"Failed to remove: {res.error}", severity="error")
        elif btn_id == "btn-sway-up":
            idx = self._get_selected_sway_index()
            if idx is not None and self.wm.startup:
                res = self.wm.startup.move_up(idx)
                if res.success:
                    self._refresh_sway_table(select_idx=max(0, idx - 1))
        elif btn_id == "btn-sway-down":
            idx = self._get_selected_sway_index()
            if idx is not None and self.wm.startup:
                res = self.wm.startup.move_down(idx)
                if res.success:
                    self._refresh_sway_table(select_idx=min(len(self._sway_entries) - 1, idx + 1))
        elif btn_id == "btn-sway-reload":
            res = self.wm.workspaces.reload_config()
            if res.success:
                self.app.notify("Reloaded Sway config.", severity="information")
            else:
                self.app.notify(f"Reload failed: {res.error}", severity="error")

    def _handle_sway_dialog_result(self, result: dict | None) -> None:
        if not result or not self.wm.startup:
            return
        entry: StartupEntry = result["entry"]
        is_edit: bool = result["is_edit"]
        idx: int | None = result["index"]

        if is_edit and idx is not None:
            res = self.wm.startup.edit(idx, entry)
        else:
            res = self.wm.startup.add(entry)

        if res.success:
            self.app.notify(f"Saved Sway startup directive: {entry.serialised}", severity="information")
            self._refresh_sway_table()
        else:
            self.app.notify(f"Error: {res.error}", severity="error")
