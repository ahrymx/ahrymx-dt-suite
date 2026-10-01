"""Startup and autostart configuration view for Sway commands and XDG autostart."""

from __future__ import annotations

from typing import TYPE_CHECKING

from textual.app import ComposeResult
from textual.containers import Horizontal, Vertical, VerticalScroll
from textual.widgets import Button, DataTable, Label

from settuings.services.autostart import XdgAutostartEntry, XdgAutostartManager
from settuings.ui.dialogs.startup_dialog import StartupCommandDialog, XdgAutostartDialog
from settuings.ui.widgets.status_card import StatusCard
from settuings.wm.sway.startup import StartupEntry

if TYPE_CHECKING:
    from settuings.wm.base import WMBackend


class StartupView(VerticalScroll):
    """Configuration view for Sway startup directives and XDG desktop autostart."""

    DEFAULT_CSS = """
    StartupView {
        padding: 1 2;
        height: 1fr;
    }
    StartupView .field-hint {
        color: $text-muted;
        margin-bottom: 1;
    }
    StartupView .actions-row {
        height: 3;
        margin-top: 1;
        align: left middle;
    }
    StartupView .actions-row Button {
        margin-right: 2;
    }
    StartupView #table-sway-startup {
        height: 9;
        min-height: 6;
        margin-bottom: 1;
    }
    StartupView #table-xdg-autostart {
        height: 9;
        min-height: 6;
        margin-bottom: 1;
    }
    """

    def __init__(
        self,
        wm_backend: WMBackend,
        autostart_manager: XdgAutostartManager | None = None,
        id: str | None = None,
    ) -> None:
        super().__init__(id=id)
        self.wm = wm_backend
        self.autostart_mgr = autostart_manager or XdgAutostartManager()
        self._sway_entries: list[StartupEntry] = []
        self._xdg_entries: list[XdgAutostartEntry] = []

    def update_wm_backend(self, wm_backend: WMBackend) -> None:
        self.wm = wm_backend
        self._refresh_sway_table()

    def compose(self) -> ComposeResult:
        with Vertical(classes="view-header"):
            yield Label("🚀  Startup & Autostart", classes="view-heading")
            yield Label(
                "Manage programs and scripts launched automatically when Sway or your desktop session starts",
                classes="view-subheading",
            )

        with StatusCard("Sway Startup Directives"):
            yield Label(
                "Commands managed in settuings-startup.conf. "
                "'exec' runs once on startup; 'exec_always' re-executes on config reloads.",
                classes="field-hint",
            )
            yield DataTable(id="table-sway-startup", cursor_type="row")
            with Horizontal(classes="actions-row", id="sway-actions-row"):
                yield Button("+ Add Command", variant="success", id="btn-sway-add")
                yield Button("Edit", variant="primary", id="btn-sway-edit")
                yield Button("Delete", variant="error", id="btn-sway-delete")
                yield Button("▲ Move Up", id="btn-sway-up")
                yield Button("▼ Move Down", id="btn-sway-down")
                yield Button("Reload Sway", id="btn-sway-reload")

        with StatusCard("XDG Autostart Applications"):
            yield Label(
                "Desktop entries in ~/.config/autostart (and /etc/xdg/autostart). "
                "Disabling a system entry creates a local override.",
                classes="field-hint",
            )
            yield DataTable(id="table-xdg-autostart", cursor_type="row")
            with Horizontal(classes="actions-row", id="xdg-actions-row"):
                yield Button("+ Add App", variant="success", id="btn-xdg-add")
                yield Button("Toggle Enabled", variant="primary", id="btn-xdg-toggle")
                yield Button("Delete / Disable", variant="error", id="btn-xdg-delete")
                yield Button("Refresh", id="btn-xdg-refresh")

    def on_mount(self) -> None:
        table_sway = self.query_one("#table-sway-startup", DataTable)
        table_sway.add_columns("#", "Type", "Command")

        table_xdg = self.query_one("#table-xdg-autostart", DataTable)
        table_xdg.add_columns("Application", "Exec Command", "Status", "Source")

        self._refresh_sway_table()
        self._refresh_xdg_table()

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

    def _refresh_xdg_table(self, select_name: str | None = None) -> None:
        table = self.query_one("#table-xdg-autostart", DataTable)
        table.clear()
        self._xdg_entries = self.autostart_mgr.read_all()

        target_row = 0
        for idx, entry in enumerate(self._xdg_entries):
            status = "[bold green]Enabled[/bold green]" if entry.enabled else "[bold red]Disabled[/bold red]"
            source = "User (~/.config)" if entry.is_user_owned else "System (/etc)"
            key_name = entry.desktop_file.name if entry.desktop_file else entry.name
            table.add_row(entry.display_name, entry.exec_cmd, status, source, key=key_name)
            if select_name and key_name == select_name:
                target_row = idx

        if self._xdg_entries:
            table.cursor_coordinate = (target_row, 0)

    def _get_selected_sway_index(self) -> int | None:
        table = self.query_one("#table-sway-startup", DataTable)
        if not self._sway_entries or table.row_count == 0:
            return None
        row_idx = table.cursor_coordinate.row
        if 0 <= row_idx < len(self._sway_entries):
            return row_idx
        return None

    def _get_selected_xdg_entry(self) -> XdgAutostartEntry | None:
        table = self.query_one("#table-xdg-autostart", DataTable)
        if not self._xdg_entries or table.row_count == 0:
            return None
        row_idx = table.cursor_coordinate.row
        if 0 <= row_idx < len(self._xdg_entries):
            return self._xdg_entries[row_idx]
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

        elif btn_id == "btn-xdg-add":
            self.app.push_screen(
                XdgAutostartDialog(entry=None),
                self._handle_xdg_dialog_result,
            )
        elif btn_id == "btn-xdg-toggle":
            entry = self._get_selected_xdg_entry()
            if entry is None:
                self.app.notify("Select an XDG autostart entry first.", severity="warning")
                return
            new_state = not entry.enabled
            self.autostart_mgr.set_enabled(entry, enabled=new_state)
            self.app.notify(
                f"{'Enabled' if new_state else 'Disabled'} {entry.display_name}",
                severity="information",
            )
            key_name = entry.desktop_file.name if entry.desktop_file else None
            self._refresh_xdg_table(select_name=key_name)
        elif btn_id == "btn-xdg-delete":
            entry = self._get_selected_xdg_entry()
            if entry is None:
                self.app.notify("Select an XDG autostart entry to delete/disable.", severity="warning")
                return
            self.autostart_mgr.remove(entry)
            self.app.notify(
                f"Removed/disabled autostart entry: {entry.display_name}",
                severity="information",
            )
            self._refresh_xdg_table()
        elif btn_id == "btn-xdg-refresh":
            self._refresh_xdg_table()
            self.app.notify("Refreshed XDG autostart list.", severity="information")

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

    def _handle_xdg_dialog_result(self, result: dict | None) -> None:
        if not result:
            return
        entry: XdgAutostartEntry = result["entry"]
        self.autostart_mgr.add(entry)
        self.app.notify(f"Created XDG autostart entry: {entry.display_name}", severity="information")
        self._refresh_xdg_table(select_name=entry.desktop_file.name if entry.desktop_file else None)
