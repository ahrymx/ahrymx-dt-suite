"""System Diagnostics, Storage: every drive, and what its SMART log says.

The ask this page exists for is SMART health on the SSDs, which nothing in
settuings could show before. `StorageService` is where the three-way source
fallback lives (udisks2, then smartctl, then a named reason); this page's job
is to make the difference between "zero" and "nobody read it" visible, which it
does in exactly one way: **a value that is None prints as an em dash**, never
as 0 and never as a blank cell.

Two halves, for the two things you come here to find out:

* the **table** -- what drives are in this machine, how big, how hot, how worn.
  It is drawn from sysfs alone, so it still fills in on a box with no udisks2,
  no smartmontools and no root. That is the case that must never go blank.
* the **detail block** for whichever row is selected -- the counters: hours
  powered on, bytes written, spare blocks, error log. These are the ones that
  need a privilege, and the line under the table says which source supplied
  them or what is missing.

The selected node lives on the view, not in the table, because a rebuild
(every two seconds of entering, and every press of Refresh) throws the table
away -- see `views/base.py` on what survives a rebuild and what does not.
"""

from __future__ import annotations

import logging
from typing import TYPE_CHECKING

from textual.app import ComposeResult
from textual.containers import Horizontal
from textual.widgets import Button, DataTable, Label, Static

from settuings.ui.format import DASH, human_bytes, human_count, human_hours, or_dash
from settuings.ui.views.base import SettuingsView
from settuings.ui.widgets.status_card import StatusCard

if TYPE_CHECKING:
    from settuings.core.models import StorageDevice
    from settuings.services.storage import StorageService

logger = logging.getLogger(__name__)


class StorageView(SettuingsView):
    """The drives in this machine, their capacity, and their SMART health."""

    view_title = "Storage & SMART"
    view_subtitle = "Every drive the kernel can see, and the health log of each one"

    def __init__(self, storage_service: StorageService, id: str | None = None) -> None:
        super().__init__(id=id)
        self.service = storage_service
        # The row the user picked. Not a fact about the machine, so it is kept
        # here and the rebuild restores it rather than resetting to the top.
        self._selected_node: str | None = None

    def build(self) -> ComposeResult:
        with StatusCard("Drives"):
            table = DataTable(id="table-drives")
            table.cursor_type = "row"
            table.zebra_stripes = True
            yield table
            yield Label("", id="lbl-smart-source")

        with StatusCard("SMART Health"):
            yield Static("", id="lbl-smart-detail")

        with Horizontal(classes="actions-row"):
            yield Button("Refresh Drives", variant="default", id="btn-refresh-storage")

    def after_build(self) -> None:
        self._refresh_drives_table()

    # -- the table ------------------------------------------------------------

    def _refresh_drives_table(self) -> None:
        """Draw the drives, and say underneath where their health came from.

        A failure is reported on the page rather than swallowed. An empty
        drives table is a claim that this computer has no disks, which is
        never true and is indistinguishable from a page that failed to load.
        """
        try:
            table = self.query_one("#table-drives", DataTable)
            table.clear(columns=True)
            # Mounted last, because it is the only column with no bound on its
            # width: one btrfs disk here carries three mountpoints, and putting
            # it in the middle pushed Wear and Health off the right edge.
            table.add_columns("Device", "Type", "Model", "Size", "Temp", "Wear", "Health", "Mounted")

            state = self.service.get_state()
            for device in state.devices:
                smart = device.smart
                table.add_row(
                    device.node,
                    device.kind,
                    device.model or DASH,
                    human_bytes(device.size_bytes),
                    or_dash(device.temperature_c, suffix="°C", fmt=lambda v: f"{v:.0f}"),
                    or_dash(None if smart is None else smart.percent_used, suffix="%"),
                    _health_cell(device),
                    _mounted_cell(device.mountpoints),
                    key=device.node,
                )

            if not state.devices:
                self._set_source("No block devices found under /sys/block.", problem=True)
            elif state.smart_source is not None:
                read_count = sum(1 for d in state.devices if d.smart is not None)
                total_count = len(state.devices)
                if read_count == total_count:
                    self._set_source(
                        f"SMART read from {state.smart_source} · {total_count} drives",
                        problem=False,
                    )
                else:
                    missing_nodes = [d.node for d in state.devices if d.smart is None]
                    missing_str = ", ".join(missing_nodes)
                    note = (
                        f" · run `sudo settuings` for {missing_str}"
                        if getattr(self.service, "_allow_smartctl", None) is False
                        else ""
                    )
                    self._set_source(
                        f"SMART read from {state.smart_source} ({read_count}/{total_count} drives){note}",
                        problem=False,
                    )
            else:
                self._set_source(
                    "SMART is unavailable: "
                    + (state.smart_unavailable_reason or "nothing answered")
                    + ". The drives above come from the kernel; install udisks2, or run "
                    "`sudo settuings`, for the health log.",
                    problem=True,
                )

            self._restore_cursor(table, state.devices)
            self._show_detail(self._selected_device(state.devices))
        except Exception as error:
            logger.exception("Could not read the drives")
            self._set_source(f"Could not read the drives: {error}", problem=True)

    def _restore_cursor(self, table: DataTable, devices: list[StorageDevice]) -> None:
        if self._selected_node is None and devices:
            self._selected_node = devices[0].node
        for index, device in enumerate(devices):
            if device.node == self._selected_node:
                table.move_cursor(row=index, column=0)
                return

    def _selected_device(self, devices: list[StorageDevice]) -> StorageDevice | None:
        for device in devices:
            if device.node == self._selected_node:
                return device
        return devices[0] if devices else None

    def _set_source(self, message: str, problem: bool) -> None:
        """Put the reason where the rows would have been."""
        try:
            label = self.query_one("#lbl-smart-source", Label)
        except Exception:
            logger.error("%s", message)
            return
        label.update(f"[bold red]{message}[/]" if problem else f"[dim]{message}[/]")

    # -- the detail block -----------------------------------------------------

    def _show_detail(self, device: StorageDevice | None) -> None:
        try:
            target = self.query_one("#lbl-smart-detail", Static)
        except Exception:
            return
        target.update(_detail_text(device))

    def on_data_table_row_selected(self, event: DataTable.RowSelected) -> None:
        if event.data_table.id != "table-drives":
            return
        key = getattr(event.row_key, "value", event.row_key)
        self._selected_node = None if key is None else str(key)
        self._show_detail(self._selected_device(self.service.get_state().devices))

    def on_data_table_row_highlighted(self, event: DataTable.RowHighlighted) -> None:
        # Moving the cursor with the arrow keys is how this table is read, so
        # the detail follows the highlight and not only a deliberate Enter.
        if event.data_table.id != "table-drives":
            return
        key = getattr(event.row_key, "value", event.row_key)
        if key is None:
            return
        self._selected_node = str(key)
        self._show_detail(self._selected_device(self.service.get_state().devices))

    def on_button_pressed(self, event: Button.Pressed) -> None:
        if event.button.id == "btn-refresh-storage":
            # Asked of the rebuild's own read rather than taken now: the
            # rebuild forgets the probe and reads again regardless, so reading
            # here first would mean two full passes over the bus for one press.
            # What this adds over simply entering the page is the SmartUpdate --
            # a fresh log off the controller, not the one udisks2 has cached.
            self.service.request_refresh()
            self.rebuild()
            self.app.notify("Refreshed drives and SMART", severity="information")


def _mounted_cell(mountpoints: list[str]) -> str:
    """Where a drive is mounted, in one cell's worth of room.

    A btrfs disk with subvolumes, or a disk with a separate /home and /boot,
    reports several -- and spelling them all out is what made this the widest
    column on the page. The first one plus a count says the same thing; the
    whole list belongs in the detail block, not in a cell.
    """
    if not mountpoints:
        return DASH
    if len(mountpoints) == 1:
        return mountpoints[0]
    return f"{mountpoints[0]}  (+{len(mountpoints) - 1})"


def _health_cell(device: StorageDevice) -> str:
    """One word for a whole drive's health, or an em dash for no reading."""
    smart = device.smart
    if smart is None:
        return DASH
    healthy = smart.healthy
    if healthy is None:
        return DASH
    if not healthy:
        return "[bold red]" + ", ".join(smart.critical_warnings or ["failing"]) + "[/]"
    if smart.percent_used is not None and smart.percent_used >= 90:
        return "[bold yellow]worn[/]"
    return "[bold green]OK[/]"


def _detail_text(device: StorageDevice | None) -> str:
    """The selected drive's counters, in two columns, as one block of text."""
    if device is None:
        return "[dim]No drive selected.[/]"

    identity = " · ".join(
        part for part in (device.model, device.serial, device.firmware, device.link_state) if part
    )
    head = f"[bold]{device.node}[/]" + (f" — {identity}" if identity else "")

    if device.mountpoints:
        head += "\n[dim]mounted at " + ", ".join(device.mountpoints) + "[/]"

    smart = device.smart
    if smart is None:
        if device.smartctl_device_type or device.removable:
            return (
                f"{head}\n\n[dim]No SMART log for this drive.[/]\n"
                "[dim]USB storage adapters cannot be queried over unprivileged D-Bus (udisks2).\n"
                "Run [bold white]sudo settuings[/] to read SMART health via smartctl passthrough.[/]"
            )
        return (
            f"{head}\n\n[dim]No SMART log for this drive. "
            "The line under the table says what is missing.[/]"
        )

    left = [
        ("Power-on", human_hours(smart.power_on_hours)),
        ("Power cycles", human_count(smart.power_cycles)),
        ("Unsafe shutdowns", human_count(smart.unsafe_shutdowns)),
        ("Spare available", or_dash(smart.available_spare_pct, suffix=" %")),
    ]
    right = [
        ("Data written", human_bytes(smart.data_written_bytes)),
        ("Data read", human_bytes(smart.data_read_bytes)),
        ("Media errors", human_count(smart.media_errors)),
        ("Error log entries", human_count(smart.error_log_entries)),
    ]

    lines = [head, ""]
    for (left_label, left_value), (right_label, right_value) in zip(left, right):
        lines.append(
            f"{left_label:<18}{left_value:>14}    {right_label:<18}{right_value:>14}"
        )

    tail = []
    if smart.selftest_status:
        tail.append(f"self-test: {smart.selftest_status}")
    if smart.updated_age_s is not None:
        tail.append(f"log read {smart.updated_age_s:.0f}s ago")
    if tail:
        lines.extend(["", "[dim]" + " · ".join(tail) + "[/]"])
    return "\n".join(lines)
