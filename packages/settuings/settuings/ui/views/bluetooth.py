"""Bluetooth configuration and device management view."""

from __future__ import annotations

import logging
from typing import TYPE_CHECKING

from textual.app import ComposeResult
from textual.containers import Horizontal, Vertical, VerticalScroll
from textual.widgets import Button, DataTable, Label, Static, Switch

from settuings.ui.widgets.status_card import StatusCard

if TYPE_CHECKING:
    from settuings.services.bluetooth import BluetoothService

logger = logging.getLogger(__name__)


class BluetoothView(VerticalScroll):
    """Bluetooth connection, discovery, and peripheral management view."""

    DEFAULT_CSS = """
    BluetoothView {
        padding: 1 2;
        height: 1fr;
    }
    BluetoothView .field-row {
        height: 3;
        align: left middle;
        margin-bottom: 1;
    }
    BluetoothView .field-label {
        width: 24;
        height: 3;
        content-align: left middle;
        color: $text-muted;
    }
    BluetoothView .field-control {
        width: 44;
    }
    BluetoothView .bt-notice {
        height: auto;
        margin-bottom: 1;
        color: $text-muted;
    }
    BluetoothView .bt-warning {
        color: $warning;
    }
    BluetoothView .action-row {
        height: 3;
        align: left middle;
        margin-bottom: 1;
    }
    BluetoothView .action-row Button {
        margin-right: 1;
    }
    BluetoothView #table-paired-devices, BluetoothView #table-discovered-devices {
        height: auto;
        min-height: 6;
        margin-bottom: 1;
    }
    """

    def __init__(self, bluetooth_service: BluetoothService, id: str | None = None) -> None:
        super().__init__(id=id)
        self.service = bluetooth_service

    def compose(self) -> ComposeResult:
        state = self.service.get_state()

        with Vertical(classes="view-header"):
            yield Label("ᛒ  Bluetooth Settings", classes="view-heading")
            yield Label(
                "Manage Bluetooth controllers, pair accessories, and connect audio and input devices",
                classes="view-subheading",
            )

        with StatusCard("Bluetooth Controller & Radio"):
            if not state.backend_installed:
                yield Label(
                    "⚠️  bluetoothctl (BlueZ) is not installed in PATH. "
                    "Install the bluez package to manage Bluetooth devices.",
                    classes="bt-notice bt-warning",
                )
            elif not state.has_adapter:
                yield Label(
                    "ℹ  No physical Bluetooth adapter detected on this system.",
                    classes="bt-notice",
                )

            with Horizontal(classes="field-row"):
                yield Label("Adapter Controller:", classes="field-label")
                if state.has_adapter:
                    dev_str = state.adapter_name or "hci0"
                    if state.adapter_mac:
                        dev_str += f" ({state.adapter_mac})"
                    yield Static(f"[bold green]{dev_str}[/]", id="lbl-bt-adapter", classes="field-control")
                else:
                    yield Static("[dim]No adapter detected[/]", id="lbl-bt-adapter", classes="field-control")

            with Horizontal(classes="field-row"):
                yield Label("Backend Utility:", classes="field-label")
                if state.backend_installed:
                    path_str = f" ({state.backend_path})" if state.backend_path else ""
                    yield Static(f"[bold green]● bluetoothctl{path_str}[/]", id="lbl-bt-backend", classes="field-control")
                else:
                    yield Static("[bold red]⚠ bluetoothctl not found[/]", id="lbl-bt-backend", classes="field-control")

            with Horizontal(classes="field-row"):
                yield Label("Bluetooth Radio:", classes="field-label")
                yield Switch(
                    value=state.powered,
                    id="sw-bt-power",
                    disabled=not state.backend_installed,
                )

            with Horizontal(classes="field-row"):
                yield Label("Discoverable:", classes="field-label")
                yield Switch(
                    value=state.discoverable,
                    id="sw-bt-discoverable",
                    disabled=not state.powered or not state.backend_installed,
                )

            with Horizontal(classes="field-row"):
                yield Label("Pairable:", classes="field-label")
                yield Switch(
                    value=state.pairable,
                    id="sw-bt-pairable",
                    disabled=not state.powered or not state.backend_installed,
                )

        with StatusCard("Paired & Connected Devices"):
            with Horizontal(classes="action-row"):
                yield Button("Connect", id="btn-bt-connect", variant="success", disabled=not state.powered)
                yield Button("Disconnect", id="btn-bt-disconnect", variant="warning", disabled=not state.powered)
                yield Button("Remove / Unpair", id="btn-bt-remove", variant="error", disabled=not state.powered)
                yield Button("Trust Device", id="btn-bt-trust", variant="primary", disabled=not state.powered)
                yield Button("Refresh 🔄", id="btn-bt-refresh-paired", variant="default", disabled=not state.powered)

            table_paired = DataTable(id="table-paired-devices")
            table_paired.cursor_type = "row"
            table_paired.zebra_stripes = True
            yield table_paired

        with StatusCard("Available & Discovered Devices"):
            with Horizontal(classes="action-row"):
                yield Button("Scan for Devices 🔄", id="btn-bt-scan", variant="primary", disabled=not state.powered)
                yield Button("Pair & Connect", id="btn-bt-pair", variant="success", disabled=not state.powered)
                yield Button("Connect", id="btn-bt-connect-disc", variant="default", disabled=not state.powered)
                yield Button("Remove / Forget ✕", id="btn-bt-remove-disc", variant="error", disabled=not state.powered)
                yield Button("Clear Stale Cache 🗑", id="btn-bt-clear-stale", variant="default", disabled=not state.powered)

            table_discovered = DataTable(id="table-discovered-devices")
            table_discovered.cursor_type = "row"
            table_discovered.zebra_stripes = True
            yield table_discovered

    def on_mount(self) -> None:
        logger.info("Bluetooth manager view loaded.")
        self._refresh_tables()

    def _refresh_tables(self) -> None:
        self._refresh_paired_table()
        self._refresh_discovered_table()

    def _refresh_paired_table(self) -> None:
        try:
            table = self.query_one("#table-paired-devices", DataTable)
            table.clear(columns=True)
            table.add_columns("Type", "Device Name", "MAC Address", "Status", "Paired", "Battery", "Trusted")
            state = self.service.get_state()
            devices = state.paired_devices
            if not devices:
                msg = "No paired devices" if state.powered else "Bluetooth is turned off"
                table.add_row("—", msg, "—", "—", "—", "—", "—")
                return
            for d in devices:
                status = "[bold green]● Connected[/]" if d.connected else "[dim]Disconnected[/]"
                paired_str = "[bold green]✓ Paired[/]" if d.paired else "[bold yellow]⚠ Unpaired[/]"
                bat = f"{d.battery_percent}%" if d.battery_percent is not None else "—"
                trusted = "✓ Trusted" if d.trusted else "—"
                table.add_row(
                    d.icon_symbol,
                    d.display_name,
                    d.mac,
                    status,
                    paired_str,
                    bat,
                    trusted,
                    key=d.mac,
                )
        except Exception:
            pass

    def _refresh_discovered_table(self) -> None:
        try:
            table = self.query_one("#table-discovered-devices", DataTable)
            table.clear(columns=True)
            table.add_columns("Type", "Device Name", "MAC Address", "Signal", "Status")
            state = self.service.get_state()
            devices = state.discovered_devices
            if not devices:
                msg = "No nearby devices found (click Scan)" if state.powered else "Bluetooth is turned off"
                table.add_row("—", msg, "—", "—", "—")
                return
            for d in devices:
                sig = f"{d.rssi} dBm" if d.rssi is not None else "—"
                status = "Ready to pair"
                table.add_row(
                    d.icon_symbol,
                    d.display_name,
                    d.mac,
                    sig,
                    status,
                    key=d.mac,
                )
        except Exception:
            pass

    def on_switch_changed(self, event: Switch.Changed) -> None:
        logger.info("Switch %s changed to %s", event.switch.id, event.value)
        if event.switch.id == "sw-bt-power":
            self.service.set_power(event.value)
            self.app.notify(f"Bluetooth radio {'enabled' if event.value else 'disabled'}")
            self._update_controls_state()
            self._refresh_tables()
        elif event.switch.id == "sw-bt-discoverable":
            self.service.set_discoverable(event.value)
            self.app.notify(f"Discoverable {'enabled' if event.value else 'disabled'}")
        elif event.switch.id == "sw-bt-pairable":
            self.service.set_pairable(event.value)
            self.app.notify(f"Pairable {'enabled' if event.value else 'disabled'}")

    def _update_controls_state(self) -> None:
        state = self.service.get_state()
        try:
            self.query_one("#sw-bt-discoverable", Switch).disabled = not state.powered
            self.query_one("#sw-bt-pairable", Switch).disabled = not state.powered
            self.query_one("#btn-bt-connect", Button).disabled = not state.powered
            self.query_one("#btn-bt-disconnect", Button).disabled = not state.powered
            self.query_one("#btn-bt-remove", Button).disabled = not state.powered
            self.query_one("#btn-bt-trust", Button).disabled = not state.powered
            self.query_one("#btn-bt-refresh-paired", Button).disabled = not state.powered
            self.query_one("#btn-bt-scan", Button).disabled = not state.powered
            self.query_one("#btn-bt-pair", Button).disabled = not state.powered
            self.query_one("#btn-bt-connect-disc", Button).disabled = not state.powered
            self.query_one("#btn-bt-remove-disc", Button).disabled = not state.powered
            self.query_one("#btn-bt-clear-stale", Button).disabled = not state.powered
        except Exception:
            pass

    def _get_selected_mac(self, table_id: str) -> str | None:
        try:
            table = self.query_one(f"#{table_id}", DataTable)
            if table.cursor_coordinate is not None:
                row_key, _ = table.coordinate_to_cell_key(table.cursor_coordinate)
                val = str(row_key.value) if hasattr(row_key, "value") else str(row_key)
                if val and ":" in val:
                    return val
        except Exception:
            pass
        return None

    def on_button_pressed(self, event: Button.Pressed) -> None:
        btn_id = event.button.id
        if btn_id == "btn-bt-scan":
            logger.info("Bluetooth discovery scan initiated by user")
            self.app.notify("Scanning for nearby Bluetooth devices...", severity="information")
            self.service.start_scan(timeout=3.0)
            self._refresh_discovered_table()
        elif btn_id == "btn-bt-refresh-paired":
            logger.info("Manual refresh of Bluetooth paired devices requested")
            self.service.refresh()
            self._refresh_tables()
            self.app.notify("Bluetooth devices refreshed", severity="information")
        elif btn_id == "btn-bt-connect":
            mac = self._get_selected_mac("table-paired-devices")
            if not mac:
                self.app.notify("Select a paired device to connect", severity="warning")
                return
            logger.info("Connect requested for device %s", mac)
            ok = self.service.connect_device(mac)
            if ok:
                self.app.notify(f"Connected to {mac}!", severity="information")
            else:
                self.app.notify(f"Failed to connect to {mac}", severity="error")
            self._refresh_tables()
        elif btn_id == "btn-bt-disconnect":
            mac = self._get_selected_mac("table-paired-devices")
            if not mac:
                self.app.notify("Select a device to disconnect", severity="warning")
                return
            logger.info("Disconnect requested for device %s", mac)
            ok = self.service.disconnect_device(mac)
            if ok:
                self.app.notify(f"Disconnected from {mac}", severity="information")
            else:
                self.app.notify(f"Failed to disconnect from {mac}", severity="error")
            self._refresh_tables()
        elif btn_id == "btn-bt-remove":
            mac = self._get_selected_mac("table-paired-devices")
            if not mac:
                self.app.notify("Select a device to remove", severity="warning")
                return
            logger.info("Remove requested for device %s", mac)
            ok = self.service.remove_device(mac)
            if ok:
                self.app.notify(f"Removed device {mac}", severity="information")
            else:
                self.app.notify(f"Failed to remove {mac}", severity="error")
            self._refresh_tables()
        elif btn_id == "btn-bt-trust":
            mac = self._get_selected_mac("table-paired-devices")
            if not mac:
                self.app.notify("Select a device to trust", severity="warning")
                return
            # Toggle trust
            state = self.service.get_state()
            dev = next((d for d in state.paired_devices if d.mac == mac), None)
            new_trust = not dev.trusted if dev else True
            logger.info("Trust toggle requested for device %s (new value: %s)", mac, new_trust)
            ok = self.service.trust_device(mac, trusted=new_trust)
            if ok:
                self.app.notify(f"Device {mac} {'trusted' if new_trust else 'untrusted'}")
            self._refresh_tables()
        elif btn_id == "btn-bt-pair":
            mac = self._get_selected_mac("table-discovered-devices")
            if not mac:
                self.app.notify("Select an available device to pair", severity="warning")
                return
            logger.info("Pair requested for device %s", mac)
            self.app.notify(f"Pairing with {mac}...", severity="information")
            ok = self.service.pair_device(
                mac,
                on_passkey=lambda code: self.app.notify(
                    f"Passkey: {code} — Type on keyboard & press Enter!",
                    severity="warning",
                    timeout=15.0,
                ),
            )
            if ok:
                self.app.notify(f"Successfully paired with {mac}!", severity="information")
            else:
                self.app.notify(f"Pairing failed for {mac}. See console log below.", severity="error")
            self._refresh_tables()
        elif btn_id == "btn-bt-connect-disc":
            mac = self._get_selected_mac("table-discovered-devices")
            if not mac:
                self.app.notify("Select a device to connect", severity="warning")
                return
            logger.info("Direct connect requested for discovered device %s", mac)
            self.app.notify(f"Connecting to {mac}...", severity="information")
            ok = self.service.connect_device(mac)
            if ok:
                self.app.notify(f"Connected to {mac}!", severity="information")
            else:
                self.app.notify(f"Failed to connect to {mac}", severity="error")
            self._refresh_tables()
        elif btn_id == "btn-bt-remove-disc":
            mac = self._get_selected_mac("table-discovered-devices")
            if not mac:
                self.app.notify("Select a device to remove", severity="warning")
                return
            logger.info("Remove requested for discovered device %s", mac)
            ok = self.service.remove_device(mac)
            if ok:
                self.app.notify(f"Removed device {mac}", severity="information")
            else:
                self.app.notify(f"Failed to remove {mac}", severity="error")
            self._refresh_tables()
        elif btn_id == "btn-bt-clear-stale":
            logger.info("Clear stale cache requested by user")
            count = self.service.clear_unpaired_cache()
            self.app.notify(f"Cleared {count} stale device(s) from cache", severity="information")
            self._refresh_tables()
