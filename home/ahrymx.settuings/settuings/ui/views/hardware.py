"""System Diagnostics, Hardware: the CPU, the memory, and how hot it all is.

Split out of the Overview page, where it was one card reading "CPU Load
(approx): 19.6%" -- a number derived from the load average, which is not CPU
utilisation at all. `SystemService` measures it from `/proc/stat` now, per core
as well as overall, so there is enough here to be its own page: utilisation,
load averages against the core count, RAM and swap, and every temperature and
fan the machine will admit to.

The per-core meters are text rather than sixteen `ProgressBar` widgets. A
sixteen-widget grid rebuilt every two seconds is a layout problem, and the
thing being communicated is a shape across all the cores at once, which reads
better as one block than as a column of bars.
"""

from __future__ import annotations

import logging
from typing import TYPE_CHECKING

from textual import events
from textual.app import ComposeResult
from textual.containers import Horizontal
from textual.widgets import Button, DataTable, Label, ProgressBar, Static

from settuings.ui.format import or_dash, or_unknown, percent_bar
from settuings.ui.views.base import SettuingsView
from settuings.ui.widgets.status_card import StatusCard

if TYPE_CHECKING:
    from settuings.services.sensors import SensorService
    from settuings.services.system import SystemService

logger = logging.getLogger(__name__)

# Per-core meters, up to this many to a row when the window is wide enough,
# and fewer on narrower windows so a row never wraps mid-bar.
_CORES_PER_ROW = 4
_CORE_CELL_WIDTH = 20
_CORE_CELL_GAP = 2


class HardwareView(SettuingsView):
    """CPU utilisation, memory pressure, temperatures and fans."""

    view_title = "CPU, Memory & Sensors"
    view_subtitle = "Utilisation measured from /proc/stat, and every chip that reports a reading"

    def __init__(
        self,
        system_service: SystemService,
        sensor_service: SensorService,
        id: str | None = None,
    ) -> None:
        super().__init__(id=id)
        self.service = system_service
        self.sensors = sensor_service
        self._last_per_core: list[float] = []

    def build(self) -> ComposeResult:
        info = self.service.get_system_info()
        self._last_per_core = list(info.cpu_per_core_pct or [])

        with StatusCard("Processor"):
            with Horizontal(classes="value-row"):
                yield Label("Model:", classes="field-label")
                yield Static(or_unknown(info.cpu_model), classes="field-value")

            with Horizontal(classes="value-row"):
                yield Label("Logical Cores:", classes="field-label")
                yield Static(or_unknown(info.cpu_cores), classes="field-value")

            with Horizontal(classes="value-row"):
                yield Label("Utilisation:", classes="field-label")
                yield ProgressBar(total=100, show_eta=False, id="cpu-bar")
                yield Static(
                    or_unknown(info.cpu_usage_pct, suffix="%", fmt=lambda v: f"{v:.1f}"),
                    id="lbl-cpu-usage",
                    classes="field-value",
                )

            with Horizontal(classes="value-row"):
                yield Label("Load Average:", classes="field-label")
                yield Static(_load_text(info.load_avg, info.cpu_cores), classes="field-value")

            yield Static(_per_core_text(self._last_per_core, self._cores_per_row()), id="lbl-cpu-cores")

        with StatusCard("Memory"):
            with Horizontal(classes="value-row"):
                yield Label("RAM:", classes="field-label")
                yield ProgressBar(total=100, show_eta=False, id="ram-bar")
                yield Static(
                    _memory_text(info.ram_used_mb, info.ram_total_mb, info.ram_percent),
                    id="lbl-ram-txt",
                    classes="field-value",
                )

            with Horizontal(classes="value-row"):
                yield Label("Swap:", classes="field-label")
                yield ProgressBar(total=100, show_eta=False, id="swap-bar")
                yield Static(
                    _memory_text(info.swap_used_mb, info.swap_total_mb, info.swap_percent),
                    id="lbl-swap-txt",
                    classes="field-value",
                )

        with StatusCard("Temperatures & Fans"):
            table = DataTable(id="table-sensors")
            table.cursor_type = "row"
            table.zebra_stripes = True
            yield table
            yield Label("", id="lbl-sensor-source")

        with Horizontal(classes="actions-row"):
            yield Button("Refresh Readings", variant="default", id="btn-refresh-hardware")

    def after_build(self) -> None:
        info = self.service.get_system_info()
        self._last_per_core = list(info.cpu_per_core_pct or [])
        self._set_bar("#cpu-bar", info.cpu_usage_pct)
        self._set_bar("#ram-bar", info.ram_percent)
        self._set_bar("#swap-bar", info.swap_percent)
        self._refresh_per_core_display()
        self._refresh_sensor_table()

    def on_resize(self, _event: events.Resize) -> None:
        self._refresh_per_core_display()

    def _cores_per_row(self) -> int:
        try:
            lbl = self.query_one("#lbl-cpu-cores", Static)
            avail = lbl.content_region.width
        except Exception:
            avail = 0
        if avail <= 0:
            avail = (self.size.width - 8) if self.size.width > 0 else 0
        if avail <= 0:
            return _CORES_PER_ROW
        cols = (avail + _CORE_CELL_GAP) // (_CORE_CELL_WIDTH + _CORE_CELL_GAP)
        return max(1, min(_CORES_PER_ROW, cols))

    def _refresh_per_core_display(self) -> None:
        try:
            lbl = self.query_one("#lbl-cpu-cores", Static)
            lbl.update(_per_core_text(self._last_per_core, self._cores_per_row()))
        except Exception:
            pass

    def _set_bar(self, selector: str, percent: float | None) -> None:
        """Move one meter, leaving it at nothing when there is no reading.

        A `ProgressBar` has no "unknown" position, so the number beside it is
        what says so; the bar is left empty rather than parked somewhere
        plausible.
        """
        try:
            bar = self.query_one(selector, ProgressBar)
        except Exception:
            return
        bar.progress = 0.0 if percent is None else max(0.0, min(100.0, percent))

    def _refresh_sensor_table(self) -> None:
        """Draw the readings, or say on the page why there are none.

        Reported where the rows would have been, not swallowed: a table with
        headings and no rows reads as "this machine has no thermal sensors",
        which is a claim, and almost always the wrong one.
        """
        try:
            table = self.query_one("#table-sensors", DataTable)
            table.clear(columns=True)
            table.add_columns("Chip", "Sensor", "Reading", "High", "Critical")

            state = self.sensors.get_state()
            for reading in state.readings:
                value = reading.display
                if (
                    reading.kind == "temp"
                    and reading.critical is not None
                    and reading.value >= reading.critical
                ):
                    value = f"[bold red]{value}[/]"
                elif (
                    reading.kind == "temp"
                    and reading.high is not None
                    and reading.value >= reading.high
                ):
                    value = f"[bold yellow]{value}[/]"
                table.add_row(
                    reading.chip,
                    reading.label,
                    value,
                    or_dash(reading.high, suffix="°C"),
                    or_dash(reading.critical, suffix="°C"),
                    # Chip and label together are what identifies a channel;
                    # three NVMe controllers all have a "Composite".
                    key=f"{reading.chip}/{reading.label}",
                )

            if state.readings:
                self._set_source(
                    f"{len(state.readings)} readings from {state.source}",
                    problem=False,
                )
            else:
                self._set_source(
                    state.unavailable_reason or "No chip reported a temperature or a fan",
                    problem=True,
                )
        except Exception as error:
            logger.exception("Could not read the sensors")
            self._set_source(f"Could not read the sensors: {error}", problem=True)

    def _set_source(self, message: str, problem: bool) -> None:
        try:
            label = self.query_one("#lbl-sensor-source", Label)
        except Exception:
            logger.error("%s", message)
            return
        label.update(f"[bold red]{message}[/]" if problem else f"[dim]{message}[/]")

    def on_button_pressed(self, event: Button.Pressed) -> None:
        if event.button.id == "btn-refresh-hardware":
            self.rebuild()
            self.app.notify("Refreshed hardware readings", severity="information")

    def update_system_service(self, new_service: SystemService) -> None:
        """Take a different service and read the whole view from it again."""
        self.service = new_service
        self.rebuild()


def _load_text(load: tuple[float, float, float] | None, cores: int | None) -> str:
    """1/5/15 minute load, and what it means against the core count."""
    if load is None:
        return "unknown"
    text = " / ".join(f"{value:.2f}" for value in load)
    if not cores:
        return text
    # The comparison is the whole value of a load average: 3.1 is busy on two
    # cores and idle on sixteen.
    return f"{text}   [dim]across {cores} cores[/]"


def _memory_text(used_mb: int | None, total_mb: int | None, percent: float | None) -> str:
    if used_mb is None or total_mb is None:
        return "unknown"
    if total_mb == 0:
        # A machine with no swap at all, which is a fact rather than a gap.
        return "none configured"
    return f"{used_mb:,}MB / {total_mb:,}MB ({percent or 0:.1f}%)"


def _per_core_text(per_core: list[float], cols: int = _CORES_PER_ROW) -> str:
    """The per-core meters as one block of text, up to four to a row."""
    if not per_core:
        return "[dim]Per-core utilisation needs a second reading; it appears on the next refresh.[/]"
    cols = max(1, cols)
    cells = [f"{index:>2} {percent_bar(value / 100.0)} {value:>5.1f}%"
             for index, value in enumerate(per_core)]
    rows = [
        "  ".join(cells[start : start + cols])
        for start in range(0, len(cells), cols)
    ]
    return "\n".join(rows)
