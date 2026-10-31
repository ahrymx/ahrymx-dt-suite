"""Overview: every permission in effect, and the apps that hold it.

In effect means after every layer -- metadata, the global overrides, the app's
own -- because a permission an app asks for and your override revokes is not
one it holds, and one you granted it is. Broad grants (see core/permissions.py)
are tagged, and so are changed ones: held by at least one app whose own
metadata does not ask for it. That is the form's `▌` mark, by the same rule
(`effective.baseline`): what the app gets against what it shipped with. The
filter shows either kind alone.

Highlighting a row redraws the "Held by" card beside the table in place,
without reading flatpak again: the table is built from one pass over every app,
and a cursor move should not repeat it. Each app in that card is a one-row chip
that opens it on the Apps page. The two cards sit side by side, and stack when
the page is narrower than `STACK_BELOW`: the table needs its width more than
the list does. The table's columns are fitted to its width (Permission takes
what the fixed ones leave), so a narrow page crops a long path rather than
pushing Group, Apps and Tag off the edge.
"""

from __future__ import annotations

from dataclasses import dataclass, field

from textual import on
from textual.app import ComposeResult
from textual.containers import Horizontal, Vertical
from textual.widgets import Button, DataTable, Label, Select

from flatpaks.core.context import parse_context
from flatpaks.core.effective import Grant, baseline, effective, grants
from flatpaks.core.models import InstalledApp
from flatpaks.services.flatpak import FlatpakService
from flatpaks.services.overrides import OverrideStore
from flatpaks.ui.format import NO_FLATPAK
from flatpaks.ui.views.base import FlatpaksView
from flatpaks.ui.widgets.fitted_table import FittedTable
from flatpaks.ui.widgets.status_card import StatusCard

ALL = "all"
BROAD = "broad"
CHANGED = "changed"
#: The page width, in cells, under which "Held by" goes below the table: the
#: table needs about 75 to show every column with a readable Permission, and
#: "Held by" takes 35 beside it.
STACK_BELOW = 110
#: The fixed columns, and the floor under Permission.
FIXED_COLUMNS = [("group", "Group", 11), ("apps", "Apps", 4), ("tag", "Tag", 14)]
PERMISSION_MIN = 20


@dataclass
class Holding:
    """One permission, and who holds it."""

    grant: Grant
    apps: list[InstalledApp] = field(default_factory=list)
    #: The apps for which it is broad. Usually all of them or none; `x11` is
    #: the exception, broad only where the app has no Wayland socket.
    broad_for: set[str] = field(default_factory=set)
    #: The apps that hold it without their metadata asking for it.
    changed_for: set[str] = field(default_factory=set)

    @property
    def broad(self) -> bool:
        return bool(self.broad_for)

    @property
    def changed(self) -> bool:
        return bool(self.changed_for)

    @property
    def tags(self) -> str:
        return ", ".join(t for t, on in ((BROAD, self.broad), (CHANGED, self.changed)) if on)


def holdings(flatpak: FlatpakService, overrides: OverrideStore) -> list[Holding]:
    """Every permission any app holds, broad first, then by how many hold it."""
    apps, _ = flatpak.apps()
    table: dict[str, Holding] = {}
    for app in apps:
        text, _ = flatpak.metadata(app)
        layers = overrides.layers(app, parse_context(text or ""))
        shipped = {g.id for g in grants(baseline(layers))}
        for grant in grants(effective(layers)):
            holding = table.setdefault(grant.id, Holding(grant))
            holding.apps.append(app)
            if grant.broad:
                holding.broad_for.add(app.key)
            if grant.id not in shipped:
                holding.changed_for.add(app.key)
    return sorted(table.values(), key=lambda h: (not h.broad, -len(h.apps), h.grant.id))


class OverviewView(FlatpaksView):
    view_title = "Overview"

    def __init__(self, flatpak: FlatpakService, overrides: OverrideStore, id: str | None = None) -> None:
        super().__init__(id=id)
        self.flatpak = flatpak
        self.overrides = overrides
        self._filter = ALL
        self._holdings: list[Holding] = []
        self._shown: list[Holding] = []
        self._cursor: str | None = None
        self._open: dict[str, str] = {}

    def build(self) -> ComposeResult:
        if not self.flatpak.get_state().available:
            with StatusCard("Flatpak", id="card-no-flatpak"):
                yield Label(NO_FLATPAK, classes="field-warning")
            return
        self._holdings = holdings(self.flatpak, self.overrides)
        self._shown = [
            h for h in self._holdings
            if self._filter == ALL or (h.broad if self._filter == BROAD else h.changed)
        ]
        apps, _ = self.flatpak.apps()
        with Horizontal(id="overview-columns"):
            with StatusCard("Permissions in effect", id="card-overview"):
                broad = sum(1 for h in self._holdings if h.broad)
                changed = sum(1 for h in self._holdings if h.changed)
                yield Label(
                    f"{len(self._holdings)} permissions held across {len(apps)} apps; "
                    f"{broad} of them broad, {changed} changed by overrides.",
                    id="overview-summary",
                    classes="field-hint",
                )
                with Horizontal(classes="actions-row"):
                    yield Select(
                        [("All permissions", ALL), ("Broad only", BROAD), ("Changed by overrides", CHANGED)],
                        value=self._filter,
                        allow_blank=False,
                        id="select-overview-filter",
                    )
                yield FittedTable(self._fill_table, id="table-permissions", cursor_type="row", zebra_stripes=True)
            with StatusCard("Held by", id="card-overview-apps"):
                yield Vertical(id="overview-apps")

    def after_build(self) -> None:
        self._stack()
        self._fill_table()
        self._draw_apps()

    def _fill_table(self) -> None:
        try:
            table = self.query_one("#table-permissions", DataTable)
        except Exception:
            return
        # Each column pads one cell either side; one more for the scrollbar.
        rest = table.size.width - sum(w for _, _, w in FIXED_COLUMNS) - 2 * (len(FIXED_COLUMNS) + 1) - 2
        with self.prevent(DataTable.RowHighlighted):
            table.clear(columns=True)
            for key, title, width in [("permission", "Permission", max(PERMISSION_MIN, rest))] + FIXED_COLUMNS:
                table.add_column(title, width=width, key=key)
            for holding in self._shown:
                table.add_row(
                    holding.grant.label,
                    holding.grant.group,
                    str(len(holding.apps)),
                    holding.tags,
                    key=holding.grant.id,
                )
            ids = [h.grant.id for h in self._shown]
            if self._cursor in ids:
                table.move_cursor(row=ids.index(self._cursor))

    def on_resize(self) -> None:
        self._stack()

    def _stack(self) -> None:
        try:
            columns = self.query_one("#overview-columns", Horizontal)
        except Exception:
            return
        columns.set_class(0 < self.size.width < STACK_BELOW, "-stacked")

    def _current(self) -> Holding | None:
        if not self._shown:
            return None
        ids = [h.grant.id for h in self._shown]
        if self._cursor in ids:
            return self._shown[ids.index(self._cursor)]
        return self._shown[0]

    def _draw_apps(self) -> None:
        try:
            box = self.query_one("#overview-apps", Vertical)
        except Exception:
            return
        box.remove_children()
        self._open = {}
        holding = self._current()
        if holding is None:
            box.mount(Label("No app holds a permission that matches the filter.", classes="field-hint"))
            return
        widgets = [Label(f"{holding.grant.label} · {holding.grant.id}", classes="field-hint")]
        if holding.broad and len(holding.broad_for) < len(holding.apps):
            widgets.append(Label("⚠ marks the apps for which it is broad.", classes="field-hint"))
        # A fresh parent per draw: `remove_children` has not finished when the
        # new chips mount, and ids are unique per parent, so chips mounted
        # straight into `box` would collide with the ones on their way out.
        chips = Vertical(classes="chip-list")
        buttons = []
        for index, app in enumerate(holding.apps):
            button_id = f"btn-open-app-{index}"
            self._open[button_id] = app.key
            # The mark leads: a name too long for the column is clipped at its end.
            mark = "⚠ " if app.key in holding.broad_for else ""
            chip = Button(f"{mark}{app.label}", id=button_id, classes="chip")
            chip.tooltip = f"{app.label} · {app.app_id} -- open it on Apps"
            buttons.append(chip)
        widgets.append(chips)
        box.mount_all(widgets)
        chips.mount_all(buttons)

    def on_data_table_row_highlighted(self, event: DataTable.RowHighlighted) -> None:
        if event.data_table.id != "table-permissions" or event.row_key is None:
            return
        self._cursor = event.row_key.value
        self._draw_apps()

    @on(Select.Changed, "#select-overview-filter")
    def _filter_changed(self, event: Select.Changed) -> None:
        if event.value == self._filter:
            return
        self._filter = str(event.value)
        self.rebuild()

    def on_button_pressed(self, event: Button.Pressed) -> None:
        key = self._open.get(event.button.id or "")
        if key is None:
            return
        event.stop()
        self.app.select_app(key)
        self.app.action_nav("apps")
