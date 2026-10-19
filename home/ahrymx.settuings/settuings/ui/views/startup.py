"""XDG autostart: desktop entries the session launches, whatever is running it.

The compositor's own `exec` directives used to share this page and now live in
`wm_exec.py`, under Window Manager. What is left here is the freedesktop
mechanism, which works the same under any window manager, so it sits under Apps
& Defaults with the other desktop-entry pages.
"""

from __future__ import annotations

from textual.app import ComposeResult
from textual.containers import Horizontal
from textual.widgets import Button, DataTable, Label

from settuings.services.autostart import XdgAutostartEntry, XdgAutostartManager
from settuings.ui.dialogs.startup_dialog import XdgAutostartDialog
from settuings.ui.views.base import SettuingsView
from settuings.ui.widgets.status_card import StatusCard


class StartupView(SettuingsView):
    """Configuration view for XDG desktop autostart entries."""

    view_title = "Autostart"
    view_subtitle = "Applications launched when you log in"

    def __init__(
        self,
        autostart_manager: XdgAutostartManager | None = None,
        id: str | None = None,
    ) -> None:
        super().__init__(id=id)
        self.autostart_mgr = autostart_manager or XdgAutostartManager()
        self._xdg_entries: list[XdgAutostartEntry] = []

    def build(self) -> ComposeResult:
        with StatusCard("XDG Autostart Applications"):
            yield Label(
                "Desktop entries in ~/.config/autostart (and /etc/xdg/autostart). "
                "Disabling a system entry creates a local override.",
                classes="field-hint",
            )
            yield DataTable(id="table-xdg-autostart", cursor_type="row")
            with Horizontal(classes="actions-row"):
                yield Button("+ Add App", variant="success", id="btn-xdg-add")
                yield Button("Toggle Enabled", variant="primary", id="btn-xdg-toggle")
                yield Button("Delete / Disable", variant="error", id="btn-xdg-delete")
                yield Button("Refresh", id="btn-xdg-refresh")

    def after_build(self) -> None:
        table_xdg = self.query_one("#table-xdg-autostart", DataTable)
        table_xdg.add_columns("Application", "Exec Command", "Status", "Source")
        self._refresh_xdg_table()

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

        if btn_id == "btn-xdg-add":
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

    def _handle_xdg_dialog_result(self, result: dict | None) -> None:
        if not result:
            return
        entry: XdgAutostartEntry = result["entry"]
        self.autostart_mgr.add(entry)
        self.app.notify(f"Created XDG autostart entry: {entry.display_name}", severity="information")
        self._refresh_xdg_table(select_name=entry.desktop_file.name if entry.desktop_file else None)
