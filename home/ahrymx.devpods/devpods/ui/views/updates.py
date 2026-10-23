"""What has moved on without you, and the three things to do about it.

One page rather than three, because the three operations are one question asked
at three depths and the answer to each is the input to the next:

1. **Has the base moved?** The table says `current`, `behind` or `unknown` per
   environment, and `unknown` carries the reason -- a base nobody has pulled and
   a registry nobody can reach are both "I do not know", and they send you to
   different places.
2. **Rebuild on the newer base.** `podman build --pull=newer` for the
   highlighted environment, streaming into the log card, which is the same
   `StreamLog` the Launch and Registry pages use.
3. **Is anything still running on the old image?** A rebuild moves the tag; a
   container keeps the image *id* it started from. Those containers are listed
   with both ids, and the only thing offered is Stop -- the run used `--rm`, so
   a stopped one is gone and the next launch is on the new image. Offering
   "recreate" would recreate nothing.

**Nothing here upgrades anything inside a container.** That was settled before
the package was written and the reason is in `services/updates.py`: the recipe
is the only description of an environment, so a change belongs in the recipe.

Two rules this page keeps, both learnt elsewhere in this package:

* **A highlighted row is recorded and nothing else.** A page that rebuilt on
  `RowHighlighted` rebuilds forever, because filling a `DataTable` announces
  row 0 (`views/mounts.py` carries the long version).
* **The page's own fill refuses to announce.** `after_build` fills inside
  `prevent(DataTable.RowHighlighted)`, so the cursor this page restores is not
  mistaken for the user moving. That makes `_row` and `_stale_row`
  authoritative rather than something the framework resets as a side effect --
  which is why both are clamped in `build()` rather than trusted, since the
  list they index is read again every time.
"""

from __future__ import annotations

import logging

from textual.app import ComposeResult
from textual.containers import Horizontal
from textual.widgets import Button, DataTable, Label, RichLog

from devpods.core.models import Environment, Freshness, StaleContainer
from devpods.services.updates import UpdatesService
from devpods.ui.dialogs.confirm import ConfirmDialog
from devpods.ui.format import or_dash, truncate
from devpods.ui.views.base import DevpodsView
from devpods.ui.widgets.status_card import StatusCard
from devpods.ui.widgets.stream_log import StreamLog

logger = logging.getLogger(__name__)

#: How much of an image id to show. Twelve is what `podman ps` prints, and the
#: comparison behind the table is prefix-wise anyway, so a longer column would
#: be width spent on characters that are never the reason two ids differ.
_ID_WIDTH = 12

_STATE_LABELS = {
    "current": "up to date",
    "behind": "a newer base exists",
    "unknown": "could not tell",
}


class UpdatesView(DevpodsView):
    """Base-image freshness, the rebuild, and containers left behind."""

    view_title = "Updates"
    view_subtitle = "What has moved on without you"

    def __init__(
        self,
        updates: UpdatesService | None = None,
        id: str | None = None,
    ) -> None:
        super().__init__(id=id)
        self.updates = updates or UpdatesService()
        self._rows: list[Freshness] = []
        self._stale: list[StaleContainer] = []
        #: Positions, not names: both tables are thrown away by every rebuild
        #: and both lists are read again, so what survives is where the cursor
        #: was left. Clamped in `build()` -- a list that got shorter would
        #: otherwise index past its end.
        self._row = 0
        self._stale_row = 0
        self._log = StreamLog(
            self,
            engine=self.updates.engine,
            log_id="log-rebuild",
            noun="Rebuild",
            group="rebuild",
            success="Rebuild finished; the environment is on the newer base",
        )

    # -- the page -------------------------------------------------------------

    def build(self) -> ComposeResult:
        state = self.updates.engine.get_state()
        if not state.available:
            with StatusCard("Podman is not available"):
                yield Label(or_dash(state.unavailable_reason), classes="field-error")
                yield Label(
                    "Nothing on this page can be answered without podman. "
                    "Install it with `sudo apt install podman`, then press r.",
                    classes="field-hint",
                )
                yield Button("Look again", variant="primary", id="btn-engine-recheck")
            return

        self._rows, freshness_reason = self.updates.freshness()
        self._row = min(self._row, max(len(self._rows) - 1, 0))

        yield from self._bases_card(freshness_reason)
        yield from self._log_card()
        yield from self._stale_card()

    def _bases_card(self, reason: str | None) -> ComposeResult:
        with StatusCard("Base images"):
            if not self._rows:
                # Every reason the service can give arrives with no rows, and
                # discovery's own wording says which of the four happened --
                # a missing root and an empty one read differently and want
                # different actions.
                yield Label(
                    reason
                    or "No environments to check. Make one and its base is "
                    "checked here from then on.",
                    classes="field-warning" if reason else "field-hint",
                )
                with Horizontal(classes="actions-row"):
                    yield Button(
                        "New environment", variant="primary", id="btn-new-env"
                    )
                return

            yield Label(
                "A tag points at whatever the registry last pushed to it, so "
                "an environment can be built from a base that has since moved.",
                classes="field-hint",
            )
            yield DataTable(id="table-bases", cursor_type="row", zebra_stripes=True)

            unknown = [row for row in self._rows if row.state == "unknown"]
            if unknown:
                # One line rather than one per row: the usual cause is a single
                # missing tool, and five copies of "install skopeo" is noise.
                reasons = sorted({row.reason for row in unknown if row.reason})
                yield Label(
                    "Could not tell for "
                    f"{len(unknown)} of {len(self._rows)}: {'; '.join(reasons)}",
                    classes="field-warning",
                )

            with Horizontal(classes="actions-row"):
                yield Button(
                    "Rebuild on a newer base",
                    variant="primary",
                    id="btn-rebuild",
                    disabled=self._log.running or self._highlighted_env() is None,
                )

    def _log_card(self) -> ComposeResult:
        if not self._log.has_output:
            return
        with StatusCard("Rebuild log"):
            yield RichLog(id="log-rebuild", highlight=False, markup=False, wrap=False)
            with Horizontal(classes="actions-row"):
                yield Button(
                    "Cancel rebuild",
                    variant="error",
                    id="btn-rebuild-cancel",
                    disabled=not self._log.running,
                )

    def _stale_card(self) -> ComposeResult:
        self._stale, reason = self.updates.stale_containers()
        self._stale_row = min(self._stale_row, max(len(self._stale) - 1, 0))

        with StatusCard("Containers on a superseded image"):
            if reason is not None:
                yield Label(reason, classes="field-error")
                return
            if not self._stale:
                yield Label(
                    "Nothing is running on an image its tag has left behind.",
                    classes="field-hint",
                )
                return

            yield Label(
                "A container keeps the image id it started from, however many "
                "times the tag moves. The run used `--rm`, so stopping one is "
                "all there is to do: the next launch builds it again on the "
                "image the tag names now.",
                classes="field-hint",
            )
            yield DataTable(id="table-stale", cursor_type="row", zebra_stripes=True)
            with Horizontal(classes="actions-row"):
                yield Button(
                    "Stop container",
                    variant="error",
                    id="btn-stale-stop",
                    disabled=self._highlighted_stale() is None,
                )

    def after_build(self) -> None:
        # Refused at the source, not gated afterwards: see the module docstring
        # and the long note in `views/base.py`.
        with self.prevent(DataTable.RowHighlighted):
            self._fill()
        self._log.replay()

    def _fill(self) -> None:
        if self._rows:
            table = self.query_one("#table-bases", DataTable)
            table.add_columns("Environment", "Base image", "State", "Detail")
            for row in self._rows:
                table.add_row(
                    row.dev_env,
                    or_dash(row.base),
                    _STATE_LABELS.get(row.state, row.state),
                    self._detail_of(row),
                    key=row.dev_env,
                )
            table.cursor_coordinate = (self._row, 0)

        if self._stale:
            table = self.query_one("#table-stale", DataTable)
            table.add_columns("Container", "Environment", "Running", "Current")
            for row in self._stale:
                table.add_row(
                    row.container.name,
                    row.dev_env,
                    self._short(row.running_image_id),
                    self._short(row.current_image_id),
                    key=row.container.name,
                )
            table.cursor_coordinate = (self._stale_row, 0)

    @staticmethod
    def _detail_of(row: Freshness) -> str:
        """The one cell that says *why*, which is different per state."""
        if row.state == "unknown":
            return truncate(or_dash(row.reason), 48)
        if row.state == "behind":
            return f"registry has {UpdatesView._short(row.remote_digest)}"
        return UpdatesView._short(row.local_digest)

    @staticmethod
    def _short(digest: str) -> str:
        bare = digest.split(":", 1)[-1]
        return bare[:_ID_WIDTH] if bare else "-"

    # -- selection ------------------------------------------------------------

    def _highlighted(self) -> Freshness | None:
        if 0 <= self._row < len(self._rows):
            return self._rows[self._row]
        return None

    def _highlighted_env(self) -> Environment | None:
        """The environment the rebuild would act on, or None.

        A row whose environment has gone from the vault between the freshness
        read and this call resolves to None, and the button is drawn disabled
        rather than offered and then refused.
        """
        row = self._highlighted()
        if row is None:
            return None
        return self.updates.discovery.resolve(row.dev_env)

    def _highlighted_stale(self) -> StaleContainer | None:
        if 0 <= self._stale_row < len(self._stale):
            return self._stale[self._stale_row]
        return None

    # -- events ---------------------------------------------------------------

    def on_data_table_row_highlighted(self, event: DataTable.RowHighlighted) -> None:
        """Record the row. Deliberately not a rebuild -- see the docstring."""
        if event.data_table.id == "table-bases":
            self._row = event.cursor_row
            self._refresh_rebuild_button()
        elif event.data_table.id == "table-stale":
            self._stale_row = event.cursor_row

    def _refresh_rebuild_button(self) -> None:
        """Enable the rebuild for the environment now highlighted.

        Only this button answers to which base row is current, so only this
        button is touched; a rebuild of the page would move the cursor out from
        under the arrow key that got here.
        """
        try:
            button = self.query_one("#btn-rebuild", Button)
        except Exception:
            # No base table on the page: no environments, or podman is absent.
            return
        button.disabled = self._log.running or self._highlighted_env() is None

    def on_button_pressed(self, event: Button.Pressed) -> None:
        button_id = event.button.id
        if button_id == "btn-engine-recheck":
            self.rebuild()
        elif button_id == "btn-rebuild":
            self._start_rebuild()
        elif button_id == "btn-rebuild-cancel":
            self._log.cancel()
        elif button_id == "btn-stale-stop":
            self._confirm_stop()

    # -- the acts -------------------------------------------------------------

    def _start_rebuild(self) -> None:
        env = self._highlighted_env()
        if env is None:
            self.notify("Highlight an environment first", severity="warning")
            return
        argv = UpdatesService.rebuild_argv(env)
        if argv is None:
            self.notify(
                f"{env.name} has no Containerfile to build", severity="error"
            )
            return
        self._log.start(argv)

    def _confirm_stop(self) -> None:
        row = self._highlighted_stale()
        if row is None:
            return
        self.app.push_screen(
            ConfirmDialog(
                f"Stop {row.container.name}?",
                "The run used `--rm`, so the container is removed with it. "
                "Anything inside it that is not in a mounted workspace is "
                "lost, and the next launch starts from the current image.",
                confirm_label="Stop",
                destructive=True,
            ),
            lambda answer: self._stop_answered(row, bool(answer)),
        )

    def _stop_answered(self, row: StaleContainer, confirmed: bool) -> None:
        if not confirmed:
            return
        outcome = self.updates.stop(row.container)
        self.notify(
            outcome.message,
            severity="information" if outcome.ok else "error",
        )
        self.rebuild()

    def on_unmount(self) -> None:
        # A rebuild can be navigated away from. The process is ours and must
        # not outlive the app.
        self._log.cancel()
