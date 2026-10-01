"""Systemd User Services & Daemons configuration view."""

from __future__ import annotations

from typing import TYPE_CHECKING

from textual.app import ComposeResult
from textual.containers import Horizontal, Vertical, VerticalScroll
from textual.widgets import Button, DataTable, Input, Label, Select

from settuings.ui.widgets.status_card import StatusCard

if TYPE_CHECKING:
    from settuings.services.services import UserServicesManager

TYPE_OPTIONS = [
    ("All Types", ""),
    ("Services (.service)", "service"),
    ("Timers (.timer)", "timer"),
    ("Sockets (.socket)", "socket"),
    ("Targets (.target)", "target"),
]

STATE_OPTIONS = [
    ("All States", ""),
    ("Active", "active"),
    ("Inactive", "inactive"),
    ("Failed", "failed"),
]

STARTUP_OPTIONS = [
    ("All Startup", ""),
    ("Enabled", "enabled"),
    ("Disabled", "disabled"),
    ("Static", "static"),
]


class ServicesView(VerticalScroll):
    """User services, timers, sockets, and background daemons view with advanced filtering."""

    DEFAULT_CSS = """
    ServicesView {
        padding: 1 2;
        height: 1fr;
    }
    ServicesView #services-filter-row {
        height: 3;
        margin-bottom: 1;
        align: left middle;
    }
    ServicesView #input-services-search {
        width: 1fr;
        min-width: 18;
        height: 3;
        margin-right: 1;
    }
    ServicesView #select-services-type,
    ServicesView #select-services-state,
    ServicesView #select-services-startup {
        width: 18;
        height: 3;
        margin-right: 1;
    }
    ServicesView #btn-services-reset-filters {
        min-width: 8;
        height: 3;
    }
    ServicesView #services-actions-row {
        height: 3;
        margin-bottom: 1;
        align: left middle;
    }
    ServicesView #services-actions-row Button {
        margin-right: 1;
    }
    ServicesView #services-count-label {
        height: 1;
        margin-bottom: 1;
        color: $text-muted;
        text-style: italic;
    }
    ServicesView #table-services {
        height: auto;
        min-height: 14;
        margin-bottom: 1;
    }
    """

    def __init__(self, services_manager: UserServicesManager, id: str | None = None) -> None:
        super().__init__(id=id)
        self.manager = services_manager
        self._search_text: str = ""
        self._type_filter: str = ""
        self._state_filter: str = ""
        self._startup_filter: str = ""

    def compose(self) -> ComposeResult:
        with Vertical(classes="view-header"):
            yield Label("⚙   Session Services & Daemons", classes="view-heading")
            yield Label(
                "Inspect, filter, and control systemd user units, background daemons, timers, and sockets",
                classes="view-subheading",
            )

        with StatusCard("Systemd User Units", id="card-services"):
            with Horizontal(id="services-filter-row"):
                yield Input(placeholder="🔍 Search unit or description…", id="input-services-search")
                yield Select(TYPE_OPTIONS, value="", id="select-services-type", allow_blank=False)
                yield Select(STATE_OPTIONS, value="", id="select-services-state", allow_blank=False)
                yield Select(STARTUP_OPTIONS, value="", id="select-services-startup", allow_blank=False)
                yield Button("Reset", id="btn-services-reset-filters")

            with Horizontal(id="services-actions-row", classes="action-row"):
                yield Button("Start", variant="success", id="btn-srv-start")
                yield Button("Stop", variant="error", id="btn-srv-stop")
                yield Button("Restart", variant="warning", id="btn-srv-restart")
                yield Button("Toggle Enable", variant="primary", id="btn-srv-enable")
                yield Button("Daemon Reload", variant="default", id="btn-srv-reload")
                yield Button("Export CSV", variant="default", id="btn-srv-export")
                yield Button("Refresh", variant="default", id="btn-srv-refresh")

            yield Label("Showing units…", id="services-count-label")

            table = DataTable(id="table-services")
            table.cursor_type = "row"
            table.zebra_stripes = True
            yield table

    def on_mount(self) -> None:
        self._refresh_table()

    def _refresh_table(self) -> None:
        try:
            table = self.query_one("#table-services", DataTable)
            table.clear(columns=True)
            table.add_columns("Unit Name", "Type", "Active State", "Substate", "Startup", "Description")

            all_units = self.manager.list_services()
            filtered = self.manager.list_services(
                filter_type=self._type_filter,
                filter_state=self._state_filter,
                filter_startup=self._startup_filter,
                filter_text=self._search_text,
            )

            # Update count label
            filter_descs: list[str] = []
            if self._search_text:
                filter_descs.append(f'search: "{self._search_text}"')
            if self._type_filter:
                filter_descs.append(f"type: {self._type_filter}")
            if self._state_filter:
                filter_descs.append(f"state: {self._state_filter}")
            if self._startup_filter:
                filter_descs.append(f"startup: {self._startup_filter}")

            filters_str = f"  ({', '.join(filter_descs)})" if filter_descs else ""
            self.query_one("#services-count-label", Label).update(
                f"Showing {len(filtered)} of {len(all_units)} units{filters_str}"
            )

            type_colors = {
                "service": "cyan",
                "timer": "magenta",
                "socket": "blue",
                "target": "yellow",
            }

            for s in filtered:
                t_color = type_colors.get(s.unit_type, "white")
                type_str = f"[{t_color}]{s.unit_type}[/]"

                if s.is_failed:
                    active_str = f"[bold red]✖ {s.active}[/]"
                elif s.is_running:
                    active_str = f"[bold green]● {s.active}[/]"
                elif s.active == "active":
                    active_str = f"[green]● {s.active}[/]"
                else:
                    active_str = f"[dim]○ {s.active}[/]"

                if s.is_enabled:
                    en_str = f"[green]{s.enabled}[/]"
                elif s.enabled == "static":
                    en_str = f"[cyan]{s.enabled}[/]"
                else:
                    en_str = f"[dim]{s.enabled}[/]"

                table.add_row(s.unit, type_str, active_str, s.sub, en_str, s.description, key=s.unit)
        except Exception:
            pass

    def _get_selected_unit(self) -> str | None:
        try:
            table = self.query_one("#table-services", DataTable)
            if table.cursor_coordinate is not None:
                row_key, _ = table.coordinate_to_cell_key(table.cursor_coordinate)
                return str(row_key.value) if hasattr(row_key, "value") else str(row_key)
        except Exception:
            pass
        return None

    def on_input_changed(self, event: Input.Changed) -> None:
        if event.input.id == "input-services-search":
            self._search_text = event.value
            self._refresh_table()

    def on_select_changed(self, event: Select.Changed) -> None:
        if event.select.id == "select-services-type":
            val = str(event.value) if event.value else ""
            if val == self._type_filter:
                return
            self._type_filter = val
            self._refresh_table()
        elif event.select.id == "select-services-state":
            val = str(event.value) if event.value else ""
            if val == self._state_filter:
                return
            self._state_filter = val
            self._refresh_table()
        elif event.select.id == "select-services-startup":
            val = str(event.value) if event.value else ""
            if val == self._startup_filter:
                return
            self._startup_filter = val
            self._refresh_table()

    def on_button_pressed(self, event: Button.Pressed) -> None:
        btn_id = event.button.id

        if btn_id == "btn-services-reset-filters":
            self._search_text = ""
            self._type_filter = ""
            self._state_filter = ""
            self._startup_filter = ""
            try:
                self.query_one("#input-services-search", Input).value = ""
                self.query_one("#select-services-type", Select).value = ""
                self.query_one("#select-services-state", Select).value = ""
                self.query_one("#select-services-startup", Select).value = ""
            except Exception:
                pass
            self._refresh_table()
            self.app.notify("Reset all service filters", severity="information")
            return

        if btn_id == "btn-srv-reload":
            ok = self.manager.daemon_reload()
            self.app.notify(
                "Reloaded systemd user daemon" if ok else "Failed to reload systemd user daemon",
                severity="information" if ok else "error",
            )
            self._refresh_table()
            return

        if btn_id == "btn-srv-export":
            services = self.manager.list_services(
                filter_type=self._type_filter,
                filter_state=self._state_filter,
                filter_startup=self._startup_filter,
                filter_text=self._search_text,
            )
            try:
                path = self.manager.export_csv(services)
                self.app.notify(f"Exported {len(services)} units to {path}", severity="information")
            except Exception as exc:
                self.app.notify(f"Export error: {exc}", severity="error")
            return

        if btn_id == "btn-srv-refresh":
            self._refresh_table()
            self.app.notify("Refreshed user services list", severity="information")
            return

        unit = self._get_selected_unit()
        if not unit:
            self.app.notify("Select a service from the table first", severity="warning")
            return

        if btn_id == "btn-srv-start":
            ok = self.manager.start_service(unit)
            self.app.notify(
                f"{'Started' if ok else 'Failed to start'} {unit}",
                severity="information" if ok else "error",
            )
        elif btn_id == "btn-srv-stop":
            ok = self.manager.stop_service(unit)
            self.app.notify(
                f"{'Stopped' if ok else 'Failed to stop'} {unit}",
                severity="information" if ok else "error",
            )
        elif btn_id == "btn-srv-restart":
            ok = self.manager.restart_service(unit)
            self.app.notify(
                f"{'Restarted' if ok else 'Failed to restart'} {unit}",
                severity="information" if ok else "error",
            )
        elif btn_id == "btn-srv-enable":
            services = {s.unit: s for s in self.manager.list_services()}
            cur = services.get(unit)
            if cur and cur.is_enabled:
                ok = self.manager.disable_service(unit)
                self.app.notify(f"Disabled {unit}", severity="information" if ok else "error")
            else:
                ok = self.manager.enable_service(unit)
                self.app.notify(f"Enabled {unit}", severity="information" if ok else "error")

        self._refresh_table()
