"""Network & Wi-Fi configuration view."""

from __future__ import annotations

from typing import TYPE_CHECKING

from textual.app import ComposeResult
from textual.containers import Horizontal, Vertical, VerticalScroll
from textual.widgets import Button, DataTable, Label, Static, Switch

from settuings.ui.widgets.status_card import StatusCard

if TYPE_CHECKING:
    from settuings.services.network import NetworkService


class NetworkView(VerticalScroll):
    """Network connection and Wi-Fi view."""

    DEFAULT_CSS = """
    NetworkView {
        padding: 1 2;
        height: 1fr;
    }
    NetworkView .field-row {
        height: 3;
        align: left middle;
        margin-bottom: 1;
    }
    NetworkView .field-label {
        width: 24;
        height: 3;
        content-align: left middle;
        color: $text-muted;
    }
    NetworkView .field-control {
        width: 44;
    }
    NetworkView .wifi-notice {
        margin-bottom: 1;
        color: $text-muted;
    }
    NetworkView #table-wifis {
        height: auto;
        min-height: 8;
        margin-bottom: 1;
    }
    """

    def __init__(self, network_service: NetworkService, id: str | None = None) -> None:
        super().__init__(id=id)
        self.service = network_service

    def compose(self) -> ComposeResult:
        state = self.service.get_state()

        with Vertical(classes="view-header"):
            heading = "📶  Network & Wi-Fi Settings" if state.has_wifi else "🌐  Network Settings"
            yield Label(heading, classes="view-heading")
            subheading = (
                "Manage wireless interfaces, scan access points, and review network configuration"
                if state.has_wifi
                else "Review wired Ethernet interface, connection status, and IP configuration"
            )
            yield Label(subheading, classes="view-subheading")

        status_card_title = (
            "Wireless Radio & Connection Status" if state.has_wifi else "Network Connection Status"
        )
        with StatusCard(status_card_title):
            if state.has_wifi:
                with Horizontal(classes="field-row"):
                    yield Label("Wi-Fi Radio:", classes="field-label")
                    yield Switch(value=state.wifi_enabled, id="sw-wifi-radio")
            else:
                with Horizontal(classes="field-row"):
                    yield Label("Wi-Fi Hardware:", classes="field-label")
                    yield Static(
                        "[dim yellow]Not Detected (Wired Ethernet only)[/]",
                        classes="field-control",
                    )

            with Horizontal(classes="field-row"):
                yield Label("Active Connection:", classes="field-label")
                conn_name = state.connection_label
                yield Static(
                    f"[bold green]{conn_name}[/]" if state.connected else "[dim]Disconnected[/]",
                    id="lbl-active-conn",
                    classes="field-control",
                )

            if state.interface_name:
                with Horizontal(classes="field-row"):
                    yield Label("Interface:", classes="field-label")
                    yield Static(state.interface_name, id="lbl-iface", classes="field-control")

            with Horizontal(classes="field-row"):
                yield Label("IPv4 Address:", classes="field-label")
                yield Static(state.ip_address or "N/A", id="lbl-ip-addr", classes="field-control")

            with Horizontal(classes="field-row"):
                yield Label("Default Gateway:", classes="field-label")
                yield Static(state.gateway or "N/A", id="lbl-gateway", classes="field-control")

            if state.dns_servers:
                with Horizontal(classes="field-row"):
                    yield Label("DNS Servers:", classes="field-label")
                    dns_text = ", ".join(state.dns_servers)
                    yield Static(dns_text, id="lbl-dns", classes="field-control")

        wifi_card_title = "Available Wi-Fi Networks" if state.has_wifi else "Wi-Fi Configuration"
        with StatusCard(wifi_card_title):
            if not state.has_wifi:
                yield Label(
                    "ℹ  No wireless network adapter detected on this system. "
                    "Connection is active via wired Ethernet.",
                    classes="wifi-notice",
                )
            with Horizontal(classes="field-row"):
                yield Button(
                    "Scan Networks 🔄",
                    id="btn-scan-wifi",
                    variant="primary",
                    disabled=not state.has_wifi,
                )
                yield Button(
                    "Connect to Selected",
                    id="btn-connect-wifi",
                    variant="success",
                    disabled=not state.has_wifi,
                )

            table = DataTable(id="table-wifis")
            table.cursor_type = "row"
            table.zebra_stripes = True
            yield table

    def on_mount(self) -> None:
        self._refresh_wifi_table()

    def _refresh_wifi_table(self) -> None:
        try:
            table = self.query_one("#table-wifis", DataTable)
            table.clear(columns=True)
            table.add_columns("SSID", "Signal", "Security", "Status")
            wifis = self.service.scan_wifis()
            if not wifis:
                msg = (
                    "No Wi-Fi adapter detected"
                    if not self.service.get_state().has_wifi
                    else "No networks found"
                )
                table.add_row("—", "—", "—", msg)
                return
            for w in wifis:
                status = "● Connected" if w.connected else ""
                table.add_row(
                    w.ssid, f"{w.signal_bars} ({w.signal}%)", w.security, status, key=w.ssid
                )
        except Exception:
            pass

    def on_switch_changed(self, event: Switch.Changed) -> None:
        if event.switch.id == "sw-wifi-radio":
            self.service.set_wifi_enabled(event.value)
            self.app.notify(f"Wi-Fi radio {'enabled' if event.value else 'disabled'}")
            self._update_status_display()
            self._refresh_wifi_table()

    def _update_status_display(self) -> None:
        state = self.service.get_state()
        try:
            conn_name = state.connection_label
            self.query_one("#lbl-active-conn", Static).update(
                f"[bold green]{conn_name}[/]" if state.connected else "[dim]Disconnected[/]"
            )
        except Exception:
            pass

    def on_button_pressed(self, event: Button.Pressed) -> None:
        if event.button.id == "btn-scan-wifi":
            if not self.service.get_state().has_wifi:
                self.app.notify("No Wi-Fi adapter detected on this system", severity="warning")
            else:
                self.app.notify("Scanning for Wi-Fi networks...", severity="information")
            self._refresh_wifi_table()
        elif event.button.id == "btn-connect-wifi":
            if not self.service.get_state().has_wifi:
                self.app.notify("No Wi-Fi adapter detected", severity="warning")
                return
            table = self.query_one("#table-wifis", DataTable)
            if table.cursor_coordinate is not None:
                row_key, _ = table.coordinate_to_cell_key(table.cursor_coordinate)
                ssid = str(row_key.value) if hasattr(row_key, "value") else str(row_key)
                if ssid and ssid != "—":
                    ok = self.service.connect_wifi(ssid)
                    if ok:
                        self.app.notify(f"Connected to {ssid}!", severity="information")
                    else:
                        self.app.notify(f"Failed to connect to {ssid}", severity="error")
                    self._update_status_display()
                    self._refresh_wifi_table()
