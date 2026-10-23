"""Search the registries podman is configured for, and pull what you need.

`podman search` answers from `/etc/containers/registries.conf` -- it is not
Docker Hub unless that file says so -- and it answers over the network, which
makes this the one page here whose emptiness has three different meanings: you
have not searched yet, the search found nothing, or the search could not be
made. All three are said in words, because a blank table is the shape all three
would otherwise take.

A pull streams. It is the second long-running command in the program and it is
handled the way `views/launch.py` handles a build: a worker thread reading
`Stream.lines`, `App.call_from_thread` putting each line on screen, the lines
kept in a list so a rebuild can replay them, and the process owned so that
Cancel terminates it rather than orphaning it.

**That pump is deliberately a second copy rather than a shared widget.** The
two differ in what they are started from and what they do when they finish, and
Phase 4 adds a third (a rebuild with `--pull=newer`), which is the point at
which what varies is visible and a `BuildLogPane` can be extracted from three
call sites instead of guessed at from two.

Search terms are not tags. `podman search debian` hands back repository names,
so a pull of one takes `:latest`; the page says so beside the button rather
than inventing a tag the search never offered.
"""

from __future__ import annotations

import logging

from textual.app import ComposeResult
from textual.containers import Horizontal
from textual.widgets import Button, DataTable, Input, Label, RichLog

from devpods.core.models import RegistryHit
from devpods.services.engine import PodmanService
from devpods.ui.format import or_dash, truncate
from devpods.ui.views.base import DevpodsView
from devpods.ui.widgets.status_card import StatusCard
from devpods.ui.widgets.stream_log import StreamLog

logger = logging.getLogger(__name__)

#: What a pull of a bare repository name actually fetches.
_IMPLIED_TAG = "latest"


class RegistryView(DevpodsView):
    """A search box, its results, and a pull that streams."""

    view_title = "Registry"
    view_subtitle = "Search the registries, and pull what you need"

    def __init__(
        self, engine: PodmanService | None = None, id: str | None = None
    ) -> None:
        super().__init__(id=id)
        self.engine = engine or PodmanService()
        #: The person's answers, which survive a rebuild per `views/base.py`.
        self._term = ""
        self._searched = False
        self._hits: list[RegistryHit] = []
        self._reason: str | None = None
        self._row = 0
        # The pull's output and the worker that fills it. The lines outlive
        # the `RichLog`, which a rebuild throws away; see the widget.
        self._log = StreamLog(
            self,
            engine=self.engine,
            log_id="log-pull",
            noun="Pull",
            group="pull",
            success="Pull finished; the image is on the Local page",
        )

    # -- the page -------------------------------------------------------------

    def build(self) -> ComposeResult:
        state = self.engine.get_state()
        if not state.available:
            with StatusCard("Podman is not available"):
                yield Label(or_dash(state.unavailable_reason), classes="field-error")
                yield Label(
                    "A registry search is podman asking the registries it is "
                    "configured for. Install podman with `sudo apt install "
                    "podman`, then press r to look again.",
                    classes="field-hint",
                )
                yield Button("Look again", variant="primary", id="btn-engine-recheck")
            return

        with StatusCard("Search"):
            yield Label(
                "Asks the registries in /etc/containers/registries.conf, over "
                "the network. A name here is a repository, not a tag.",
                classes="field-hint",
            )
            with Horizontal(classes="actions-row"):
                yield Input(
                    value=self._term,
                    placeholder="debian, alpine, python …",
                    id="input-search",
                )
                yield Button("Search", variant="primary", id="btn-search")

        with StatusCard("Results"):
            if self._reason is not None:
                yield Label(self._reason, classes="field-error")
            elif not self._searched:
                yield Label(
                    "Nothing searched for yet. Type a name above and press "
                    "enter.",
                    classes="field-hint",
                )
            elif not self._hits:
                yield Label(
                    f"No image called {self._term!r} in the configured "
                    "registries. A registry that is not in registries.conf is "
                    "not searched, however well known it is.",
                    classes="field-warning",
                )
            else:
                yield DataTable(id="table-hits", cursor_type="row")
                yield Label(
                    f"Pulling takes :{_IMPLIED_TAG} -- search answers with "
                    "repositories, so that is the tag a bare name means. The "
                    "highlighted row is the one that gets pulled.",
                    classes="field-hint",
                )
                with Horizontal(classes="actions-row"):
                    yield Button(
                        "Pull highlighted",
                        variant="success",
                        id="btn-hit-pull",
                        disabled=self._log.running,
                    )

        if self._log.has_output:
            with StatusCard("Pull log"):
                yield RichLog(id="log-pull", highlight=False, markup=False, wrap=False)
                with Horizontal(classes="actions-row"):
                    yield Button(
                        "Cancel pull",
                        variant="error",
                        id="btn-pull-cancel",
                        disabled=not self._log.running,
                    )
                yield Label(
                    "A pulled image appears on the Local page, and can be set "
                    "as an environment's base image from there.",
                    classes="field-hint",
                )

    def after_build(self) -> None:
        if self._hits:
            try:
                table = self.query_one("#table-hits", DataTable)
            except Exception:
                return
            table.add_columns("Name", "Stars", "Official", "Description")
            for hit in self._hits:
                table.add_row(
                    truncate(hit.name, 44),
                    str(hit.stars),
                    "yes" if hit.official else "—",
                    truncate(hit.description, 52),
                )
            row = min(self._row, len(self._hits) - 1)
            if row > 0:
                table.cursor_coordinate = (row, 0)

        # The log outlives the widget: a rebuild throws the RichLog away with
        # the rest of the body, so the lines are replayed from the list.
        self._log.replay()

    # -- events ---------------------------------------------------------------

    def on_data_table_row_highlighted(self, event: DataTable.RowHighlighted) -> None:
        if event.data_table.id == "table-hits":
            self._row = event.cursor_row

    def on_input_submitted(self, event: Input.Submitted) -> None:
        if event.input.id == "input-search":
            self._search(event.value)

    def on_button_pressed(self, event: Button.Pressed) -> None:
        button_id = event.button.id
        if button_id == "btn-engine-recheck":
            self.rebuild()
        elif button_id == "btn-search":
            self._search(self._field())
        elif button_id == "btn-hit-pull":
            self._start_pull()
        elif button_id == "btn-pull-cancel":
            self._log.cancel()

    # -- actions --------------------------------------------------------------

    def _field(self) -> str:
        try:
            return self.query_one("#input-search", Input).value
        except Exception:
            return self._term

    def _highlighted(self) -> RegistryHit | None:
        if not self._hits:
            return None
        return self._hits[min(self._row, len(self._hits) - 1)]

    @staticmethod
    def _pull_reference(hit: RegistryHit) -> str:
        """What a pull of this row actually asks for."""
        return hit.name if ":" in hit.name.rsplit("/", 1)[-1] else f"{hit.name}:{_IMPLIED_TAG}"

    def _search(self, raw: str) -> None:
        term = raw.strip()
        if not term:
            self.notify("Type something to search for", severity="warning")
            return
        self._term = term
        self._row = 0
        self._hits, self._reason = self.engine.search(term)
        self._searched = True
        self.rebuild()

    def _start_pull(self) -> None:
        hit = self._highlighted()
        if hit is None:
            return
        reference = self._pull_reference(hit)
        self._log.start(self.engine.pull_argv(reference))

    def on_unmount(self) -> None:
        # A pull can be navigated away from. The process is ours and must not
        # outlive the app.
        self._log.cancel()
