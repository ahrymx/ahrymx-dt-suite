"""Block Devices, PCI Devices: what is on the bus, grouped by what it is.

The reference page for "what hardware is in this machine" -- the `lspci` you
would otherwise run in a terminal, read back as a table you can arrow through.
It is the read-only half of this menu; the Drives tab beside it is the half
that does things.

It is **not** Diagnostics' Hardware tab, which is a different question with a
different answer: that one shows CPU model, memory pressure, fan speeds and
temperatures -- live numbers about how the machine is doing. This shows the
fixed inventory of the PCI bus and which kernel module claimed each entry,
which is what you look at when something is not working at all.

Grouped by base class, with storage, serial bus and network first, because
those are what somebody opening this page is nearly always looking for. The
group names come from the PCI spec rather than from `pci.ids`, so the grouping
and the order are the same with or without `pciutils` installed -- a page that
re-sorted itself depending on which packages were present would be worse than
one with fewer names. When `lspci` is missing, the Device column holds the hex
ids and the line under the table says what to install.
"""

from __future__ import annotations

import logging
from typing import TYPE_CHECKING

from textual.app import ComposeResult
from textual.containers import Horizontal
from textual.widgets import Button, DataTable, Label, Static

from settuings.ui.format import DASH, or_dash
from settuings.ui.views.base import SettuingsView
from settuings.ui.widgets.status_card import StatusCard

if TYPE_CHECKING:
    from settuings.core.models import PciDevice
    from settuings.services.pci import PciService

logger = logging.getLogger(__name__)


class PciView(SettuingsView):
    """Every device on the PCI bus, and the driver bound to it."""

    view_title = "PCI Devices"
    view_subtitle = "Everything on the bus, and which kernel module claimed it"

    def __init__(self, pci_service: PciService, id: str | None = None) -> None:
        super().__init__(id=id)
        self.service = pci_service
        # The user's choice, so it lives here and survives the rebuild.
        self._selected_slot: str | None = None

    def build(self) -> ComposeResult:
        with StatusCard("Hardware"):
            table = DataTable(id="table-pci")
            table.cursor_type = "row"
            table.zebra_stripes = True
            yield table
            yield Label("", id="lbl-pci-source")

        with StatusCard("Selected Device"):
            yield Static("", id="lbl-pci-detail")

        with Horizontal(classes="actions-row"):
            yield Button("Refresh", variant="default", id="btn-refresh-pci")

    def after_build(self) -> None:
        self._refresh_table()

    # -- the table ------------------------------------------------------------

    def _refresh_table(self) -> None:
        try:
            table = self.query_one("#table-pci", DataTable)
            table.clear(columns=True)
            table.add_columns("Slot", "Class", "Device", "IDs", "Driver")

            state = self.service.get_state()
            # A group heading would need a row that is not a device, and a
            # DataTable row that cannot be selected is a trap for the arrow
            # keys. The Class column carries the grouping instead, and the sort
            # keeps each class together -- so the heading is implicit and every
            # row is still a real device.
            for group_name, devices in self.service.grouped():
                for device in devices:
                    table.add_row(
                        device.short_slot,
                        group_name,
                        _device_cell(device),
                        device.ids,
                        or_dash(device.driver),
                        key=device.slot,
                    )

            if not state.devices:
                self._set_source(
                    "No PCI devices found under /sys/bus/pci/devices. "
                    "On a virtual machine or a container there may genuinely be none.",
                    problem=True,
                )
            elif state.name_source is not None:
                self._set_source(
                    f"{len(state.devices)} devices · names from {state.name_source}",
                    problem=False,
                )
            else:
                self._set_source(
                    f"{len(state.devices)} devices from the kernel. "
                    "Vendor and device names are unavailable: "
                    + (state.name_unavailable_reason or "nothing answered")
                    + ".",
                    problem=True,
                )

            self._restore_cursor(table, state.devices)
            self._show_detail(self._selected_device(state.devices))
        except Exception as error:
            logger.exception("Could not read the PCI bus")
            self._set_source(f"Could not read the PCI bus: {error}", problem=True)

    def _ordered(self) -> list[PciDevice]:
        """The devices in the order the table drew them."""
        return [device for _group, devices in self.service.grouped() for device in devices]

    def _restore_cursor(self, table: DataTable, devices: list[PciDevice]) -> None:
        ordered = self._ordered()
        if self._selected_slot is None and ordered:
            self._selected_slot = ordered[0].slot
        for index, device in enumerate(ordered):
            if device.slot == self._selected_slot:
                table.move_cursor(row=index, column=0)
                return

    def _selected_device(self, devices: list[PciDevice]) -> PciDevice | None:
        for device in devices:
            if device.slot == self._selected_slot:
                return device
        ordered = self._ordered()
        return ordered[0] if ordered else None

    def _set_source(self, message: str, problem: bool) -> None:
        try:
            label = self.query_one("#lbl-pci-source", Label)
        except Exception:
            logger.error("%s", message)
            return
        label.update(f"[bold red]{message}[/]" if problem else f"[dim]{message}[/]")

    # -- the detail block -----------------------------------------------------

    def _show_detail(self, device: PciDevice | None) -> None:
        try:
            target = self.query_one("#lbl-pci-detail", Static)
        except Exception:
            return
        target.update(_detail_text(device))

    def on_data_table_row_highlighted(self, event: DataTable.RowHighlighted) -> None:
        if event.data_table.id != "table-pci":
            return
        key = getattr(event.row_key, "value", event.row_key)
        if key is None:
            return
        self._selected_slot = str(key)
        self._show_detail(self._selected_device(self.service.get_state().devices))

    def on_data_table_row_selected(self, event: DataTable.RowSelected) -> None:
        if event.data_table.id != "table-pci":
            return
        key = getattr(event.row_key, "value", event.row_key)
        self._selected_slot = None if key is None else str(key)
        self._show_detail(self._selected_device(self.service.get_state().devices))

    def on_button_pressed(self, event: Button.Pressed) -> None:
        if event.button.id == "btn-refresh-pci":
            # The rebuild forgets the probe and reads the bus again, so there
            # is nothing to ask the service for first.
            self.rebuild()
            self.app.notify("Re-read the PCI bus", severity="information")


def _device_cell(device: PciDevice) -> str:
    """What to call a device, with as much of a name as could be resolved.

    Three states, and they are deliberately distinguishable: both names, the
    device name alone, or an em dash. Never a vendor name standing in for a
    device name -- "Intel Corporation" in a Device column reads as a resolved
    answer, and it is half of one.
    """
    if device.device_name and device.vendor_name:
        return f"{device.vendor_name} {device.device_name}"
    if device.device_name:
        return device.device_name
    return DASH


def _detail_text(device: PciDevice | None) -> str:
    """Everything sysfs holds about the selected device, as one block."""
    if device is None:
        return "[dim]No device selected.[/]"

    name = _device_cell(device)
    head = f"[bold]{device.short_slot}[/]"
    if name != DASH:
        head += f" — {name}"

    lines = [
        head,
        "",
        f"{'Slot':<18}{device.slot}",
        f"{'Vendor':<18}{device.vendor_hex}  {or_dash(device.vendor_name)}",
        f"{'Device':<18}{device.device_hex}  {or_dash(device.device_name)}",
        f"{'Class':<18}0x{device.class_code:06x}",
        f"{'Revision':<18}{or_dash(device.revision, fmt=lambda v: f'0x{v:02x}')}",
        f"{'Driver':<18}{or_dash(device.driver)}",
    ]
    if device.driver is None:
        lines.extend(
            [
                "",
                "[dim]No driver is bound to this device. That is normal for some "
                "bridges and signal-processing entries, and is the thing to look "
                "at for anything else.[/]",
            ]
        )
    return "\n".join(lines)
