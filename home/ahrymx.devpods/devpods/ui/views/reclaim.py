"""What podman is using on disk, and what it can give back.

One rule shapes this page: **the figure comes before the act.** Every prune
button says how many bytes `podman system df` thinks are reclaimable, and the
confirmation repeats it, because that number is the entire reason anybody
presses the button. A prune that reclaims nothing is an operation you would not
have asked for, so a kind with nothing to reclaim has its button disabled with
the zero shown rather than hidden.

`podman system df` reports Images, Containers and Local Volumes. It does **not**
report the build cache, which is why the third button has no figure next to it
and says so: `podman builder prune` is the only way to find out, and a page that
printed a blank where a number goes reads as a page that failed to read.

Volumes are in the table and have no button, which is deliberate rather than
unfinished. devpods mounts host directories; it never creates a named volume,
so a volume podman is holding belongs to something else on this machine and its
contents are somebody's data. Showing the figure answers "where did the disk
go"; offering to delete it would be devpods pruning a neighbour's work.

Two sizes per row, and they are not the same question. *Size* is what that
category occupies; *Reclaimable* is the part of it nothing is using. An image a
container is on is in Size and not in Reclaimable, and a prune never touches
it -- which is what the detail line on each dialog says, because "prune
images" sounds like it might.
"""

from __future__ import annotations

import logging

from textual.app import ComposeResult
from textual.containers import Horizontal
from textual.widgets import Button, DataTable, Label

from devpods.core.models import DiskUsage
from devpods.services.engine import PodmanService
from devpods.ui.dialogs.confirm import ConfirmDialog
from devpods.ui.format import human_bytes, or_dash
from devpods.ui.views.base import DevpodsView
from devpods.ui.widgets.status_card import StatusCard

logger = logging.getLogger(__name__)

#: One row per prune: the kind `engine.prune` knows, the button's id, the
#: `podman system df` Type the figure comes from (empty when df does not report
#: it), the word the page uses, and what the dialog promises is kept.
_KINDS: tuple[tuple[str, str, str, str, str], ...] = (
    (
        "images",
        "btn-prune-images",
        "Images",
        "Images",
        "Only images nothing is using are removed. An image a container is on, "
        "or that another image is built from, is kept.",
    ),
    (
        "containers",
        "btn-prune-containers",
        "Containers",
        "Containers",
        "Only stopped containers are removed. devpods launches with `--rm`, so "
        "these are usually somebody else's.",
    ),
    (
        "cache",
        "btn-prune-cache",
        "",
        "Build cache",
        "Removes the layer cache `podman build` keeps. Nothing you can run is "
        "removed; the next build of each environment is slower once.",
    ),
)


class ReclaimView(DevpodsView):
    """`podman system df`, and a prune per category with its figure."""

    view_title = "Reclaim"
    view_subtitle = "What podman is using, and what it can give back"

    def __init__(
        self, engine: PodmanService | None = None, id: str | None = None
    ) -> None:
        super().__init__(id=id)
        self.engine = engine or PodmanService()
        self._rows: list[DiskUsage] = []

    # -- the page -------------------------------------------------------------

    def build(self) -> ComposeResult:
        state = self.engine.get_state()
        if not state.available:
            with StatusCard("Podman is not available"):
                yield Label(or_dash(state.unavailable_reason), classes="field-error")
                yield Label(
                    "Install podman with `sudo apt install podman`, then press "
                    "r to look again.",
                    classes="field-hint",
                )
                yield Button("Look again", variant="primary", id="btn-engine-recheck")
            return

        self._rows, reason = self.engine.disk_usage()

        with StatusCard("Disk usage"):
            if reason is not None:
                yield Label(reason, classes="field-error")
            elif not self._rows:
                yield Label(
                    "podman system df reported nothing, which means podman is "
                    "holding nothing at all yet.",
                    classes="field-hint",
                )
            else:
                yield Label(
                    "Size is what the category occupies; Reclaimable is the "
                    "part of it nothing is using.",
                    classes="field-hint",
                )
                yield DataTable(id="table-df", cursor_type="row")
                total = sum(row.reclaimable for row in self._rows)
                yield Label(
                    f"{human_bytes(total)} reclaimable in total.",
                    classes="field-hint",
                )

        with StatusCard("Reclaim"):
            yield Label(
                "Each figure is podman's own, read just now. The build cache "
                "has no figure: `podman system df` does not report it.",
                classes="field-hint",
            )
            for kind, button_id, df_type, label, _ in _KINDS:
                reclaimable = self._reclaimable(df_type) if df_type else None
                with Horizontal(classes="actions-row"):
                    yield Button(
                        self._button_label(label, reclaimable),
                        variant="error" if reclaimable else "default",
                        id=button_id,
                        # Nothing to reclaim is not an error and not a hidden
                        # control: the zero is the answer, and the button says
                        # it while refusing to act on it. The cache has no
                        # figure, so it is never disabled.
                        disabled=reclaimable == 0,
                    )

    @staticmethod
    def _button_label(label: str, reclaimable: int | None) -> str:
        if reclaimable is None:
            return f"Prune {label.lower()} (no figure)"
        return f"Prune {label.lower()} ({human_bytes(reclaimable)})"

    def after_build(self) -> None:
        if not self._rows:
            return
        try:
            table = self.query_one("#table-df", DataTable)
        except Exception:
            return
        table.add_columns("Kind", "Total", "Active", "Size", "Reclaimable")
        for row in self._rows:
            table.add_row(
                row.kind,
                str(row.total),
                str(row.active),
                human_bytes(row.size),
                human_bytes(row.reclaimable),
            )

    # -- readings -------------------------------------------------------------

    def _reclaimable(self, df_type: str) -> int:
        """Reclaimable bytes for one `podman system df` Type, 0 if unreported.

        Matched case-insensitively: the field is podman's own wording ("Images",
        "Local Volumes") and a comparison that depended on its capitalisation
        would silently report zero for every category the day it changed.
        """
        for row in self._rows:
            if row.kind.strip().lower() == df_type.strip().lower():
                return row.reclaimable
        return 0

    # -- events ---------------------------------------------------------------

    def on_button_pressed(self, event: Button.Pressed) -> None:
        if event.button.id == "btn-engine-recheck":
            self.rebuild()
            return
        for kind, button_id, df_type, label, kept in _KINDS:
            if event.button.id == button_id:
                self._confirm_prune(kind, df_type, label, kept)
                return

    # -- actions --------------------------------------------------------------

    def _confirm_prune(self, kind: str, df_type: str, label: str, kept: str) -> None:
        reclaimable = self._reclaimable(df_type) if df_type else None
        figure = (
            f"{human_bytes(reclaimable)} is what podman says it can reclaim."
            if reclaimable is not None
            else "podman system df does not report the build cache, so there "
            "is no figure to show first."
        )
        self.app.push_screen(
            ConfirmDialog(
                f"Prune {label.lower()}?",
                f"{figure} {kept}",
                confirm_label="Prune",
                destructive=True,
            ),
            lambda answer: self._prune_answered(kind, bool(answer)),
        )

    def _prune_answered(self, kind: str, confirmed: bool) -> None:
        if not confirmed:
            return
        outcome = self.engine.prune(kind)
        detail = (outcome.detail or "").strip()
        self.notify(
            f"{outcome.message}: {detail}" if outcome.ok and detail else outcome.message,
            severity="information" if outcome.ok else "error",
        )
        self.rebuild()
