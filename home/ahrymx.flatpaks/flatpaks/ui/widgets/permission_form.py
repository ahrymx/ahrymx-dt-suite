"""The permission form: one override file, drawn against what lies beneath it.

Shared by the Apps page (an app's user override, over its metadata, the global
overrides and -- for a system app -- the system ones) and the Global Settings
page (the user global override, over the system global one). The difference is
the layers it is handed, and one word: what an untouched row is called.

**Every setting has three states, not two.** A row is *default* -- this file
says nothing, and what the layers beneath say stands -- or *grant*, or
*revoke*. The default state names what it would be (`default · on`) and the
hint beside it names which layer decided, so "the app asks for this" and "I
granted this" never look the same. A filesystem row has more states, because
a grant has a mode: default, read/write, read-only, create, revoked.

**What it holds.** `saved` is the file as it is on disk; `draft` is that plus
the reader's changes. Neither is written here: the page owns Save and Reset,
and is told through `Changed` whenever the draft moves, so it can say how many
changes are waiting. A cycle button is relabelled in place; adding or removing
a row is a `recompose`, which redraws this widget and nothing around it.

**Tabs by category.** Overview first: a read-only table of everything in
effect, then the Environment and, on Apps, the portal answers, which are the
two settings with no category of their own. Then one tab per kind of grant:
Share, Socket, Device, Allow (flatpak's `features`), Filesystem (with the
persistent directories) and Bus (both of them). The tab strip is not here: it
is the ribbon at the top of the window, where devpods draws its pages, and the
form holds only a `ContentSwitcher`. The app routes a pill to `show_tab`, and
`TabChanged` tells the ribbon which pill to light. A tab's pill is its
heading, so a tab with one list draws no card to say its name again. The open
tab survives a redraw, because a recompose would otherwise put the reader back
on Overview after every add.

**Portals** are not in the override file: they are the permission store's,
written through `flatpak permission-set` (see `core/portals.py`). The form
holds their draft beside the context's, and the page writes both on Save.

Widget ids are row numbers, not names: a filesystem path or a bus name is full
of characters an id may not hold, and `_rows` maps each id back to what it is.
"""

from __future__ import annotations

import re
from dataclasses import dataclass

from textual.app import ComposeResult
from textual.containers import Horizontal, Vertical
from textual.message import Message
from textual.widgets import Button, ContentSwitcher, DataTable, Input, Label, Select

from flatpaks.core.context import HOST_RESET, Context, merge
from flatpaks.core.effective import (
    METADATA,
    USER_APP,
    USER_GLOBAL,
    Layer,
    baseline,
    departs,
    effective,
    filesystem_source,
    grants,
    source_of,
    toggle_source,
)
from flatpaks.core.permissions import (
    BUS_POLICIES,
    DEVICES,
    FEATURES,
    FILESYSTEM_TOKENS,
    FS_MODE_LABELS,
    SHARED,
    SOCKETS,
    TOGGLE_SECTIONS,
    filesystem_label,
    toggle_label,
    toggles_for,
)
from flatpaks.core.portals import KEPT, NOT_SET, PORTALS, PortalState, portal_changes
from flatpaks.ui.navigation import FORM_TABS
from flatpaks.ui.widgets.status_card import StatusCard

DEFAULT = "default"

#: The toggle key each toggle tab lists. The tabs themselves, their order and
#: their pills, are `navigation.FORM_TABS`.
_TOGGLE_TABS = {"tab-share": SHARED, "tab-socket": SOCKETS, "tab-device": DEVICES, "tab-allow": FEATURES}
TAB_IDS = [tab.id for tab in FORM_TABS]
#: A toggle tab's card title: flatpak's own word for the section ("Features"
#: under the Allow pill), which says something the pill does not.
_SECTION_TITLE = {key: title for title, key in TOGGLE_SECTIONS}

#: What a filesystem path may look like (`flatpak_context_parse_filesystem`):
#: a special token, an XDG directory, or a path under `~/` or `/`.
_SPECIAL = {"home", "host", "host-etc", "host-os", "host-root"}
_ENV_NAME = re.compile(r"^[A-Za-z_][A-Za-z0-9_]*$")
_BUS_NAME = re.compile(r"^[A-Za-z_-][A-Za-z0-9_-]*(\.[A-Za-z_-][A-Za-z0-9_-]*)+(\.\*)?$")


def filesystem_refusal(path: str) -> str | None:
    """Why `path` cannot be a filesystems item, or None."""
    if not path:
        return "Name a path first"
    if path in _SPECIAL or path.startswith("xdg-"):
        return None
    if not (path.startswith("/") or path.startswith("~/")):
        return "A path starts with / or ~/, or is home, host, host-os, host-etc or xdg-…"
    if path.rstrip("/") == "" or path == "~/":
        return "Use host rather than /, and home rather than ~/"
    if ".." in path.split("/"):
        return "A path cannot contain .."
    if ";" in path or ":" in path:
        return "A path cannot contain ; or :"
    return None


def persistent_refusal(path: str) -> str | None:
    if not path:
        return "Name a directory first"
    if path.startswith("/") or path.startswith("~"):
        return "A persistent directory is relative to your home: .mozilla, not ~/.mozilla"
    if ".." in path.split("/"):
        return "A path cannot contain .."
    return None


def bus_refusal(name: str) -> str | None:
    if not name:
        return "Name a bus name first"
    if not _BUS_NAME.match(name):
        return "A bus name is dotted, like org.freedesktop.Notifications or org.kde.*"
    return None


@dataclass
class _Row:
    kind: str
    key: str
    value: str


class PermissionForm(Vertical):
    """The cards of one override file, and the draft the reader is making."""

    class Changed(Message):
        """The draft moved. `changes` counts the rows that differ from disk."""

        def __init__(self, form: PermissionForm, changes: int) -> None:
            super().__init__()
            self.form = form
            self.changes = changes

    class TabChanged(Message):
        """The open tab moved. The ribbon lights its pill."""

        def __init__(self, form: PermissionForm, tab: str) -> None:
            super().__init__()
            self.form = form
            self.tab = tab

    def __init__(
        self,
        below: list[Layer],
        saved: Context,
        *,
        global_layer: bool = False,
        portals: PortalState | None = None,
        portal_reason: str | None = None,
        tab: str = "",
        id: str | None = None,
    ) -> None:
        super().__init__(id=id, classes="permission-form")
        self._below = below
        self._inherited = effective(below)
        self._baseline = baseline(below)
        self.saved = saved
        self.draft = saved.copy()
        self._global = global_layer
        self._rows: dict[str, _Row] = {}
        #: None on Global Settings: the permission store has no global row.
        self.saved_portals = portals
        self.draft_portals = portals.copy() if portals is not None else None
        self._portal_reason = portal_reason
        self.tab = tab if tab in TAB_IDS else TAB_IDS[0]

    # -- what the page asks --------------------------------------------------

    @property
    def changes(self) -> int:
        """How many settings the draft changes. Zero means Save has nothing to do."""
        return _count_changes(self.saved, self.draft) + len(self.portal_changes)

    @property
    def portal_changes(self) -> dict[str, str]:
        """The portal answers the draft changes, each with its new word."""
        if self.saved_portals is None or self.draft_portals is None:
            return {}
        return {
            key: self.draft_portals.words[key]
            for key in portal_changes(self.saved_portals, self.draft_portals)
        }

    async def discard(self) -> None:
        self.draft = self.saved.copy()
        if self.saved_portals is not None:
            self.draft_portals = self.saved_portals.copy()
        await self._redraw()

    def show_tab(self, tab: str) -> None:
        """Open `tab`, one of `TAB_IDS`; anything else is ignored."""
        if tab not in TAB_IDS:
            return
        self.tab = tab
        self.query_one("#perm-tabs", ContentSwitcher).current = tab
        # Not stopped by anyone: the page remembers the tab, so the next app
        # opens on it, and the app lights the ribbon's pill.
        self.post_message(self.TabChanged(self, tab))

    def step_tab(self, delta: int) -> None:
        """Open the next tab (`delta` 1) or the previous one (-1), wrapping."""
        index = TAB_IDS.index(self.tab) if self.tab in TAB_IDS else 0
        self.show_tab(TAB_IDS[(index + delta) % len(TAB_IDS)])

    # -- drawing -------------------------------------------------------------

    def compose(self) -> ComposeResult:
        self._rows = {}
        with ContentSwitcher(initial=self.tab, id="perm-tabs"):
            for tab_id in TAB_IDS:
                key = _TOGGLE_TABS.get(tab_id)
                with Vertical(id=tab_id, classes="perm-tab"):
                    if key is not None:
                        with StatusCard(_SECTION_TITLE[key], id=f"card-perm-{key}"):
                            for value in self._toggle_values(key):
                                yield from self._toggle_row(key, value)
                    elif tab_id == "tab-overview":
                        yield from self._overview()
                    elif tab_id == "tab-filesystem":
                        with StatusCard("Filesystems", id="card-perm-filesystems"):
                            yield from self._filesystems()
                        with StatusCard("Persistent directories", id="card-perm-persistent"):
                            yield from self._persistent()
                    else:
                        for bus, bus_title in (("session", "Session bus"), ("system", "System bus")):
                            with StatusCard(bus_title, id=f"card-perm-{bus}-bus"):
                                yield from self._bus(bus)

    def _overview(self) -> ComposeResult:
        with StatusCard("In effect", id="card-perm-effective"):
            yield Label(
                "Everything this app gets, after every layer. + was added since install and − "
                "was removed. Change a row on its own tab."
                if not self._global
                else "Everything this override adds up to. Change a row on its own tab.",
                classes="field-hint",
            )
            yield DataTable(id="table-perm-effective", cursor_type="none", zebra_stripes=True)
        if self.draft_portals is not None or self._portal_reason:
            with StatusCard("Portals", id="card-perm-portals"):
                yield from self._portals()
        elif self._global:
            with StatusCard("Portals", id="card-perm-portals"):
                yield Label(
                    "Portal answers are kept per app, in the permission store, which has no "
                    "global answer. Set them on the app's own Overview.",
                    classes="field-hint",
                )
        with StatusCard("Environment", id="card-perm-environment"):
            yield from self._environment()
        kept = [f"{key}: {item}" for key, items in self.draft.extra.items() for item in items]
        if kept:
            with StatusCard("Kept as written", id="card-perm-extra"):
                yield Label(
                    "Items this form cannot read. They are written back exactly as they are.",
                    classes="field-hint",
                )
                for line in kept:
                    yield Label(line, classes="perm-line")

    def _overview_columns(self, width: int) -> list[tuple[str, int]]:
        """Group and From are fixed; Permission takes what is left of `width`.

        So the table fits the form at any terminal width: a long path is
        cropped rather than pushing Group and From off the edge.
        """
        fixed = [("Group", 11), ("From", 13)] if self._global else [("", 1), ("Group", 11), ("From", 13)]
        # Each column pads one cell either side; one more for the scrollbar.
        rest = width - sum(w for _, w in fixed) - 2 * (len(fixed) + 1) - 2
        columns = [("Permission", max(16, rest))] + [c for c in fixed if c[0]]
        return columns if self._global else [("", 1)] + columns

    def overview_rows(self) -> list[tuple[str, ...]]:
        """The table's rows: every grant in effect, then (Apps) what install had that is gone.

        On Apps the first cell says how the row stands against install: `+`
        added, `−` removed (and in effect no longer, so it has no source).
        """
        layers = [layer.context for layer in self._below] + [self.draft]
        names = [layer.name for layer in self._below] + [USER_GLOBAL if self._global else USER_APP]
        now = merge(layers)
        shipped = {g.id for g in grants(self._baseline)}
        rows: list[tuple[str, ...]] = []
        held = set()
        for grant in grants(now):
            held.add(grant.id)
            source = "below"
            for name, context in zip(names, layers):
                if any(g.id == grant.id for g in grants(context)):
                    source = name
            row = (grant.label, grant.group, source)
            if not self._global:
                row = ("" if grant.id in shipped else "+", *row)
            rows.append(row)
        if not self._global:
            for grant in grants(self._baseline):
                if grant.id not in held:
                    rows.append(("−", grant.label, grant.group, "—"))
        return rows

    def _fill_overview(self) -> None:
        try:
            table = self.query_one("#table-perm-effective", DataTable)
        except Exception:
            return
        table.clear(columns=True)
        for title, width in self._overview_columns(table.size.width):
            table.add_column(title, width=width)
        for row in self.overview_rows():
            table.add_row(*row)

    def _portals(self) -> ComposeResult:
        if self._portal_reason:
            yield Label(f"The permission store could not be read: {self._portal_reason}", classes="field-warning")
            return
        assert self.draft_portals is not None
        yield Label(
            "Asked through xdg-desktop-portal and kept in its permission store, not the override "
            "file. Default lets the portal ask the first time.",
            classes="field-hint",
        )
        for portal in PORTALS:
            word = self.draft_portals.words.get(portal.key, NOT_SET)
            options = [("default", NOT_SET)] + [(choice, choice) for choice, _ in portal.choices]
            if word == KEPT:
                options.append((f"as stored: {self.draft_portals.raw.get(portal.key, '?')}", KEPT))
            with Horizontal(classes="perm-row -tall"):
                yield Select(
                    options,
                    value=word,
                    allow_blank=False,
                    id=self._row_id("portal", "portal", portal.key),
                    classes="perm-select",
                )
                yield Label(portal.label, classes="perm-label")
                yield Label(f"{portal.table}/{portal.id}", classes="perm-hint")

    def _row_id(self, kind: str, key: str = "", value: str = "") -> str:
        widget_id = f"perm-{kind}-{len(self._rows)}"
        self._rows[widget_id] = _Row(kind, key, value)
        return widget_id

    def _toggle_values(self, key: str) -> list[str]:
        values = [t.value for t in toggles_for(key)]
        for context in [layer.context for layer in self._below] + [self.draft]:
            for value in context.toggles.get(key, {}):
                if value not in values:
                    values.append(value)
        return values

    def _source_text(self, source: str | None, on: bool) -> str:
        if source is None:
            return "not asked for"
        return f"{'on' if on else 'off'} from {source}"

    def _toggle_row(self, key: str, value: str) -> ComposeResult:
        inherited = self._inherited.toggles.get(key, {}).get(value, False)
        source = toggle_source(self._below, key, value)
        state = self.draft.toggles.get(key, {}).get(value)
        with Horizontal(classes="perm-row -toggle"):
            yield Button(
                self._toggle_word(state, inherited, source),
                id=self._row_id("toggle", key, value),
                classes=f"perm-state {_state_class(state)}",
            )
            label = Label(toggle_label(key, value), classes="perm-label")
            label.tooltip = f"{key}={value} · {self._source_text(source, inherited)}"
            yield label
            yield Label(self._toggle_hint(source, inherited), classes="perm-hint")

    def _toggle_hint(self, source: str | None, on: bool) -> str:
        """The layer that decided a row, when it is not the app's own metadata.

        "default · on" already says what the app asks for; the hint is for
        the cases worth reading -- the global override, a system one -- and an
        empty one leaves the label room. The token and the whole story are in
        the label's tooltip.
        """
        if source is None or source == METADATA:
            return ""
        return f"{'on' if on else 'off'} from {source}"

    def _toggle_word(self, state: bool | None, inherited: bool, source: str | None) -> str:
        if state is True:
            return "grant"
        if state is False:
            return "revoke"
        if self._global and source is None:
            return "not set"
        return f"default · {'on' if inherited else 'off'}"

    def _filesystems(self) -> ComposeResult:
        paths = [token for token, _ in FILESYSTEM_TOKENS]
        for path in list(self._inherited.filesystems) + list(self.draft.filesystems):
            if path not in paths and path != HOST_RESET:
                paths.append(path)
        options = [(self._fs_default_word(), DEFAULT)] + [
            (FS_MODE_LABELS[mode], mode) for mode in ("rw", "ro", "create", "none")
        ]
        for path in paths:
            inherited = self._inherited.filesystems.get(path)
            source = filesystem_source(self._below, path)
            hint = (
                f"{FS_MODE_LABELS[inherited]} from {source}"
                if inherited and source
                else "not asked for"
            )
            if path in dict(FILESYSTEM_TOKENS):
                hint = f"{path} · {hint}"
            with Horizontal(classes="perm-row -tall"):
                yield Select(
                    options,
                    value=self.draft.filesystems.get(path, DEFAULT),
                    allow_blank=False,
                    id=self._row_id("fs", "filesystems", path),
                    classes="perm-select",
                )
                yield Label(filesystem_label(path), classes="perm-label")
                yield Label(hint, classes="perm-hint")
        with Horizontal(classes="actions-row"):
            yield Input(placeholder="~/Games, /mnt/data, xdg-music", id="input-fs-new")
            yield Select(
                [(FS_MODE_LABELS[m], m) for m in ("rw", "ro", "create", "none")],
                value="rw",
                allow_blank=False,
                id="select-fs-new",
            )
            yield Button("Add path", id="btn-fs-add")

    def _fs_default_word(self) -> str:
        return "not set" if self._global else "default"

    def _from(self, has) -> str:
        return f"from {source_of(self._below, has) or 'below'}"

    def _inherited_lines(self, lines: list[tuple[str, bool]]) -> ComposeResult:
        for line, changed in lines:
            yield Label(line, classes="perm-line perm-inherited" + (" -changed" if changed else ""))

    def _persistent(self) -> ComposeResult:
        mine = set(self.draft.persistent)
        yield from self._inherited_lines(
            [
                (
                    f"~/{p} · {self._from(lambda c, p=p: p in c.persistent)}",
                    departs(self._baseline, self._inherited, "persistent", "persistent", p),
                )
                for p in self._inherited.persistent
                if p not in mine
            ]
        )
        for path in self.draft.persistent:
            with Horizontal(classes="perm-row"):
                yield Button("Remove", id=self._row_id("persist-remove", "persistent", path), classes="perm-small")
                yield Label(f"~/{path}", classes="perm-label")
        with Horizontal(classes="actions-row"):
            yield Input(placeholder=".mozilla", id="input-persist-new")
            yield Button("Add directory", id="btn-persist-add")

    def _environment(self) -> ComposeResult:
        for name, value in self._inherited.environment.items():
            if name in self.draft.environment:
                continue
            shown = f"{name}={value}" if value is not None else f"{name} unset"
            with Horizontal(classes="perm-row"):
                yield Button("Unset", id=self._row_id("env-unset", "environment", name), classes="perm-small")
                source = self._from(lambda c, n=name: n in c.environment)
                yield Label(f"{shown} · {source}", classes="perm-line perm-inherited")
        for name, value in self.draft.environment.items():
            shown = f"{name}={value}" if value is not None else f"{name} unset"
            with Horizontal(classes="perm-row"):
                yield Button("Remove", id=self._row_id("env-remove", "environment", name), classes="perm-small")
                yield Label(shown, classes="perm-label")
        with Horizontal(classes="actions-row"):
            yield Input(placeholder="NAME=value", id="input-env-new")
            yield Button("Set", id="btn-env-set")
            yield Button("Unset", id="btn-env-unset")

    def _bus(self, bus: str) -> ComposeResult:
        mine = self._policies(self.draft, bus)
        below = self._policies(self._inherited, bus)
        yield from self._inherited_lines(
            [
                (
                    f"{policy} {name} · {self._from(lambda c, n=name: n in self._policies(c, bus))}",
                    departs(self._baseline, self._inherited, "bus", bus, name),
                )
                for name, policy in below.items()
                if name not in mine
            ]
        )
        options = [(policy, policy) for policy in BUS_POLICIES]
        for name, policy in mine.items():
            with Horizontal(classes="perm-row -tall"):
                yield Select(
                    options,
                    value=policy if policy in BUS_POLICIES else "talk",
                    allow_blank=False,
                    id=self._row_id(f"{bus}-policy", bus, name),
                    classes="perm-select",
                )
                yield Label(name, classes="perm-label")
                yield Button("Remove", id=self._row_id(f"{bus}-remove", bus, name), classes="perm-small")
        with Horizontal(classes="actions-row"):
            yield Input(placeholder="org.freedesktop.Notifications", id=f"input-{bus}-new")
            yield Select(options, value="talk", allow_blank=False, id=f"select-{bus}-new")
            yield Button("Add name", id=f"btn-{bus}-add")

    @staticmethod
    def _policies(context: Context, bus: str) -> dict[str, str]:
        return context.session_bus if bus == "session" else context.system_bus

    # -- changes -------------------------------------------------------------

    def _changed(self) -> None:
        self._mark()
        self._fill_overview()
        self.post_message(self.Changed(self, self.changes))

    def on_mount(self) -> None:
        self._mark()
        self._fill_overview()

    def on_resize(self) -> None:
        # The table's width is known only after layout, and changes with the terminal.
        self.call_after_refresh(self._fill_overview)

    #: A row's kind, as `departs` names the setting it shows.
    _SETTING = {"toggle": "toggle", "fs": "fs", "persist-remove": "persistent", "env-remove": "env", "env-unset": "env"}

    def _mark(self) -> None:
        """Mark each row whose setting is no longer what the app shipped with.

        Against the draft, so an edit is marked before it is saved: the mark
        answers "what will this app get", and Save is what makes it so.
        """
        now = merge([layer.context for layer in self._below] + [self.draft])
        for widget_id, row in self._rows.items():
            try:
                widget = self.query_one(f"#{widget_id}")
            except Exception:
                continue
            assert widget.parent is not None
            if row.kind == "portal":
                # Not set is the install default, so any answer is a change.
                assert self.draft_portals is not None
                widget.parent.set_class(self.draft_portals.words.get(row.value) != NOT_SET, "-changed")
                continue
            kind = self._SETTING.get(row.kind) or ("bus" if row.kind.endswith(("-policy", "-remove")) else None)
            if kind is None:
                continue
            widget.parent.set_class(departs(self._baseline, now, kind, row.key, row.value), "-changed")

    async def _redraw(self) -> None:
        await self.recompose()
        self._changed()

    async def on_button_pressed(self, event: Button.Pressed) -> None:
        button_id = event.button.id or ""
        row = self._rows.get(button_id)
        if row is None and not button_id.startswith(("btn-fs-", "btn-persist-", "btn-env-", "btn-session-", "btn-system-")):
            return
        event.stop()
        if row is not None and row.kind == "toggle":
            self._cycle(event.button, row)
            return
        if row is not None:
            self._remove(row)
            await self._redraw()
            return
        if self._add(button_id):
            await self._redraw()

    def _cycle(self, button: Button, row: _Row) -> None:
        """default → grant → revoke → default, relabelled where it stands."""
        granted = self.draft.toggles.setdefault(row.key, {})
        state = granted.get(row.value)
        nxt = True if state is None else (False if state is True else None)
        if nxt is None:
            granted.pop(row.value, None)
        else:
            granted[row.value] = nxt
        inherited = self._inherited.toggles.get(row.key, {}).get(row.value, False)
        source = toggle_source(self._below, row.key, row.value)
        button.label = self._toggle_word(nxt, inherited, source)
        for cls in ("-default", "-grant", "-revoke"):
            button.remove_class(cls)
        button.add_class(_state_class(nxt))
        self._changed()

    def _remove(self, row: _Row) -> None:
        if row.kind == "persist-remove":
            self.draft.persistent = [p for p in self.draft.persistent if p != row.value]
        elif row.kind == "env-remove":
            self.draft.environment.pop(row.value, None)
        elif row.kind == "env-unset":
            self.draft.environment[row.value] = None
        elif row.kind.endswith("-remove"):
            self._policies(self.draft, row.key).pop(row.value, None)

    def _refuse(self, reason: str) -> bool:
        self.app.notify(reason, severity="warning")
        return False

    def _take(self, input_id: str) -> str:
        return self.query_one(f"#{input_id}", Input).value.strip()

    def _add(self, button_id: str) -> bool:
        if button_id == "btn-fs-add":
            path = self._take("input-fs-new")
            reason = filesystem_refusal(path)
            if reason:
                return self._refuse(reason)
            mode = self.query_one("#select-fs-new", Select).value
            self.draft.filesystems[path] = str(mode)
            return True
        if button_id == "btn-persist-add":
            path = self._take("input-persist-new").rstrip("/")
            reason = persistent_refusal(path)
            if reason:
                return self._refuse(reason)
            if path not in self.draft.persistent:
                self.draft.persistent.append(path)
            return True
        if button_id in ("btn-env-set", "btn-env-unset"):
            text = self._take("input-env-new")
            name, _, value = text.partition("=")
            name = name.strip()
            if not _ENV_NAME.match(name):
                return self._refuse("Name the variable: NAME=value, or NAME to unset")
            if button_id == "btn-env-set":
                if not value:
                    return self._refuse("Give it a value, NAME=value; Unset is the other button")
                self.draft.environment[name] = value
            else:
                self.draft.environment[name] = None
            return True
        for bus in ("session", "system"):
            if button_id == f"btn-{bus}-add":
                name = self._take(f"input-{bus}-new")
                reason = bus_refusal(name)
                if reason:
                    return self._refuse(reason)
                policy = self.query_one(f"#select-{bus}-new", Select).value
                self._policies(self.draft, bus)[name] = str(policy)
                return True
        return False  # pragma: no cover - every add button is matched above

    def on_select_changed(self, event: Select.Changed) -> None:
        row = self._rows.get(event.select.id or "")
        if row is None:
            return
        event.stop()
        value = str(event.value)
        if row.kind == "portal":
            assert self.draft_portals is not None
            self.draft_portals.words[row.value] = value
        elif row.kind == "fs":
            if value == DEFAULT:
                self.draft.filesystems.pop(row.value, None)
            else:
                self.draft.filesystems[row.value] = value
        else:
            self._policies(self.draft, row.key)[row.value] = value
        self._changed()


def _state_class(state: bool | None) -> str:
    return "-default" if state is None else ("-grant" if state else "-revoke")


def _count_changes(saved: Context, draft: Context) -> int:
    """Settings that differ, counted one per row the reader would see change."""
    count = 0
    for key in set(saved.toggles) | set(draft.toggles):
        a, b = saved.toggles.get(key, {}), draft.toggles.get(key, {})
        count += sum(1 for v in set(a) | set(b) if a.get(v) != b.get(v))
    for a, b in (
        (saved.filesystems, draft.filesystems),
        (saved.environment, draft.environment),
        (saved.session_bus, draft.session_bus),
        (saved.system_bus, draft.system_bus),
    ):
        count += sum(1 for k in set(a) | set(b) if a.get(k, "\0") != b.get(k, "\0"))
    count += len(set(saved.persistent) ^ set(draft.persistent))
    return count
