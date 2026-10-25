"""What the vault holds, and what is running in it.

Two cards, which are the two readings in `services/stats.py` and go stale at
different speeds:

1. **The vault** -- one row per environment: the size of the image it built to,
   how many workspaces it has, how many of its containers are up. With a
   summary line above it, because the question "how much of this machine is
   devpods" is answered by the totals and not by reading a column.
2. **Running now** -- one row per container of devpods' own that is up, with
   the figures `podman stats` gave for it, and the one act on this page: Stop.

**Every figure is from the moment the page was read.** There is no timer, and
that is a decision rather than an omission: this package has no timers,
reactives or polling anywhere (`services/engine.py` says so and says why the
one exception is a streamed build), and a page that re-read podman every few
seconds would put a `podman stats` sample on the event loop forever for a
number nobody is watching. Refresh reads again, and so does `r`.

**A zero is not a blank.** A development shell at a prompt really does cost
0.0% of a CPU; a `podman stats` that could not read a cgroup really has nothing
to say. `format.or_dash` draws the second and the first is drawn as itself,
which is why `ContainerStats` holds optionals rather than defaulting to zero.

Two rules this page keeps, both learnt elsewhere in this package:

* **A highlighted row is recorded and nothing else.** A page that re-read on
  `RowHighlighted` would read forever, because filling a `DataTable` announces
  row 0 (`views/mounts.py` carries the long version).
* **The page's own fill refuses to announce.** `after_build` fills inside
  `prevent(DataTable.RowHighlighted)`, so the cursor this page restores is not
  mistaken for the user moving -- which is what makes `_row` authoritative
  rather than something the framework resets as a side effect, and why it is
  clamped in `build()` rather than trusted, since the list it indexes is read
  again every time.
"""

from __future__ import annotations

import logging

from textual.app import ComposeResult
from textual.containers import Horizontal
from textual.widgets import Button, DataTable, Label

from devpods.core.agent import AGENT_MARK
from devpods.core.models import EnvironmentStats, RunningContainer, VaultTotals
from devpods.services.stats import StatsService
from devpods.ui.dialogs.confirm import ConfirmDialog
from devpods.ui.format import NO_PODMAN, human_bytes, or_dash
from devpods.ui.views.base import DevpodsView
from devpods.ui.widgets.keybind_button import KeybindButton
from devpods.ui.widgets.status_card import StatusCard

logger = logging.getLogger(__name__)


class StatsView(DevpodsView):
    """The vault counted, and what is running in it right now."""

    view_title = "Statistics"

    def __init__(
        self,
        stats: StatsService | None = None,
        id: str | None = None,
    ) -> None:
        super().__init__(id=id)
        self.stats = stats or StatsService()
        # Held by reference, and that is load-bearing rather than tidy:
        # `DevpodsView.forget_probes` scans `vars(self)` for anything with a
        # `_load_state`, and `StatsService` has none -- so a page holding only
        # the composite service would re-read `podman stats` on every Refresh
        # and go on answering from the first walk of the root and the first
        # engine probe. On the one page whose whole subject is what is there
        # NOW, that is the worst place in the app for it. The page this
        # replaced had the bug.
        self.discovery = self.stats.discovery
        self.engine = self.stats.engine
        self._rows: list[EnvironmentStats] = []
        self._live: list[RunningContainer] = []
        #: A position, not a name: the list is read again by every refresh and
        #: what survives is where the cursor was left. Clamped in `build()` --
        #: a list that got shorter would otherwise index past its end.
        self._row = 0

    # -- the page -------------------------------------------------------------

    def build(self) -> ComposeResult:
        state = self.stats.engine.get_state()
        if not state.available:
            with StatusCard("Podman is not available"):
                yield Label(or_dash(state.unavailable_reason), classes="field-error")
                yield Label(NO_PODMAN, classes="field-hint")
                yield Button("Look again", variant="primary", id="btn-engine-recheck")
            return

        self._rows, vault_reason = self.stats.vault()

        yield from self._vault_card(vault_reason)
        yield from self._live_card()

    def _vault_card(self, reason: str | None) -> ComposeResult:
        with StatusCard("The vault"):
            if not self._rows:
                # Every reason the service can give arrives with no rows, and
                # discovery's own wording says which of the four happened --
                # a missing root and an empty one read differently and want
                # different actions.
                yield Label(
                    reason or "No environments to count.",
                    classes="field-warning" if reason else "field-hint",
                )
                with Horizontal(classes="actions-row"):
                    yield KeybindButton(
                        "New environment", key="1", variant="primary", id="btn-new-env"
                    )
                return

            yield Label(self._summary(), classes="field-hint")
            yield DataTable(id="table-vault", cursor_type="row", zebra_stripes=True)
            yield Label(
                "devpods' own images only; the whole disk is the Reclaim page.",
                classes="field-hint",
            )
            with Horizontal(classes="actions-row"):
                yield KeybindButton("Refresh", key="1", variant="primary", id="btn-stats-refresh")

    def _summary(self) -> str:
        """The totals line. One sentence per clause, in the order you ask them."""
        totals = VaultTotals.of(self._rows)
        parts = [
            f"{totals.environments} environment{'' if totals.environments == 1 else 's'}",
            f"{totals.built} built",
            f"{human_bytes(totals.image_bytes)} in images",
            f"{totals.workspaces} workspace{'' if totals.workspaces == 1 else 's'}",
        ]
        if totals.containers:
            parts.append(f"{totals.running} up, {totals.stopped} stopped")
        else:
            # Said rather than left out: no containers at all and none of them
            # running are the same number and not the same sentence.
            parts.append("no containers")
        return " · ".join(parts)

    def _live_card(self) -> ComposeResult:
        self._live, reason = self.stats.live()
        # Clamped rather than trusted, and it is load-bearing: stopping the
        # last row rebuilds the page with a shorter list, and an index left
        # past the end means `_highlighted()` answers None under a button that
        # is always enabled -- a Stop that does nothing and says nothing.
        self._row = min(self._row, max(len(self._live) - 1, 0))

        with StatusCard("Running now"):
            if reason is not None:
                yield Label(reason, classes="field-error")
                return
            if not self._live:
                yield Label(
                    "Nothing of devpods' is up. A launch replaces devpods, so "
                    "these are started elsewhere.",
                    classes="field-hint",
                )
                return

            yield Label(
                "One sample, taken when this page was read.",
                classes="field-hint",
            )
            yield DataTable(id="table-live", cursor_type="row", zebra_stripes=True)

            unknown = [row for row in self._live if row.stats is None]
            if unknown:
                # One line rather than one per row: the cause is one thing the
                # host either does or does not do, and a copy of it beside
                # every container is the same sentence three times.
                reasons = sorted({row.figures_reason for row in unknown if row.figures_reason})
                yield Label(
                    f"No figures for {len(unknown)} of {len(self._live)}"
                    + (f": {'; '.join(reasons)}" if reasons else ""),
                    classes="field-warning",
                )

            with Horizontal(classes="actions-row"):
                # Never disabled, and that is a fact about the clamp at the
                # top of this card and the empty-list return above rather than
                # an oversight: the button is drawn only when there are rows,
                # and `_row` is kept inside the list it indexes -- so there is
                # always a row to stop by the time the button exists. A `disabled=self._highlighted() is
                # None` was written here first and measured **zero**: the
                # expression cannot be true. The clamp is the thing with the
                # test (`…cursor_lands_somewhere_real…`), and it is what this
                # button rests on.
                yield KeybindButton("Stop container", key="1", variant="error", id="btn-stats-stop")

    def after_build(self) -> None:
        # Refused at the source, not gated afterwards: see the module docstring
        # and the long note in `views/base.py`.
        with self.prevent(DataTable.RowHighlighted):
            self._fill()

    def _fill(self) -> None:
        if self._rows:
            table = self.query_one("#table-vault", DataTable)
            table.add_columns("Environment", "Image", "Workspaces", "Up")
            for row in self._rows:
                table.add_row(
                    f"{row.dev_env} ({AGENT_MARK})" if row.reserved else row.dev_env,
                    self._image_cell(row),
                    str(row.workspaces),
                    str(row.running),
                    key=row.dev_env,
                )

        if self._live:
            table = self.query_one("#table-live", DataTable)
            table.add_columns("Container", "Environment", "CPU", "Memory", "PIDs")
            for row in self._live:
                table.add_row(
                    row.container.name,
                    or_dash(row.dev_env),
                    self._cpu_cell(row),
                    self._memory_cell(row),
                    self._pids_cell(row),
                    key=row.container.name,
                )
            table.cursor_coordinate = (self._row, 0)

    # -- cells ----------------------------------------------------------------

    @staticmethod
    def _image_cell(row: EnvironmentStats) -> str:
        """The size, or the words that go where one would.

        Two states and not three. A "no recipe" cell was drafted here, for an
        environment whose Containerfile had gone -- a different thing from one
        that has simply not been built. It cannot happen: a directory with no
        recipe in it is not an environment, so discovery never hands one over.
        See `EnvironmentStats`.
        """
        if row.image_size is not None:
            return human_bytes(row.image_size)
        return "not built"

    @staticmethod
    def _cpu_cell(row: RunningContainer) -> str:
        if row.stats is None or row.stats.cpu_percent is None:
            return or_dash(None)
        return f"{row.stats.cpu_percent:.1f}%"

    @staticmethod
    def _memory_cell(row: RunningContainer) -> str:
        """Used, and the ceiling when podman gave one.

        The limit is the host's whole memory for a container launched without
        one, which is every container devpods launches -- so it is shown as the
        second half of the cell rather than as a column of its own, where it
        would be the same number on every row.
        """
        if row.stats is None or row.stats.mem_bytes is None:
            return or_dash(None)
        used = human_bytes(row.stats.mem_bytes)
        if row.stats.mem_limit is None:
            return used
        return f"{used} / {human_bytes(row.stats.mem_limit)}"

    @staticmethod
    def _pids_cell(row: RunningContainer) -> str:
        if row.stats is None or row.stats.pids is None:
            return or_dash(None)
        return str(row.stats.pids)

    # -- selection ------------------------------------------------------------

    def _highlighted(self) -> RunningContainer | None:
        if 0 <= self._row < len(self._live):
            return self._live[self._row]
        return None

    # -- events ---------------------------------------------------------------

    def on_data_table_row_highlighted(self, event: DataTable.RowHighlighted) -> None:
        """Record the row, and nothing else.

        Not a re-read -- see the module docstring -- and not a button refresh
        either: Stop is drawn only when there is a row to stop, so there is no
        state here for a control to answer to. A `_refresh_stop_button` was
        written and deleted for that reason.
        """
        if event.data_table.id == "table-live":
            self._row = event.cursor_row

    def on_button_pressed(self, event: Button.Pressed) -> None:
        button_id = event.button.id
        if button_id in ("btn-engine-recheck", "btn-stats-refresh"):
            self.rebuild()
        elif button_id == "btn-stats-stop":
            self._confirm_stop()

    # -- the act --------------------------------------------------------------

    def _confirm_stop(self) -> None:
        row = self._highlighted()
        if row is None:
            return
        self.app.push_screen(
            ConfirmDialog(
                f"Stop {row.container.name}?",
                "A launch uses `--rm`, so the container is removed with it. "
                "Anything inside it that is not in a mounted workspace is "
                "lost, and the next launch starts from the current image.",
                confirm_label="Stop",
                destructive=True,
            ),
            lambda answer: self._stop_answered(row, bool(answer)),
        )

    def _stop_answered(self, row: RunningContainer, confirmed: bool) -> None:
        if not confirmed:
            return
        outcome = self.stats.stop(row.container)
        self.notify(
            outcome.message,
            severity="information" if outcome.ok else "error",
        )
        self.rebuild()
