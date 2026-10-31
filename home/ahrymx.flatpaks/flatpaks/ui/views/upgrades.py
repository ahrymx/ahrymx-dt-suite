"""Upgrades: what is waiting, what it would change, and the update itself.

The table is `flatpak remote-ls --updates` for both installations. Choosing a
row (Enter or a click) reads that update's details from the remote -- versions,
sizes, the commit subject, any end-of-life notice -- and, for an app, compares
the metadata it would install with the metadata installed now. **The
permission diff is the point of this page**: an update that starts asking for
`home` says so here, before it is installed, which `flatpak update` does not.

Details are read on a choice, not on a cursor move, because each one is two
round trips to the remote; and they are kept per row until the page is
entered again, so going back to a row costs nothing.

**Check permissions** asks the same question of every app update at once, on
a worker thread, and fills the Permissions column as each answer lands: `—`
for no change, `+2 −1`, and `⚠` when an added grant is broad. It runs when
pressed, never on arrival: each row is a round trip to the remote, and a page
that phoned every remote whenever it was opened would be slow to open for
the sake of a column nobody asked for. A diff is read once per reading,
whichever asked first -- the check or a row's Details.

The table's columns fit the page: Version and Download are as wide as their
widest value, Name takes the rest, and the widths are worked out again on
every resize (a `DataTable` learns its width only after layout). The
installation is a dim suffix on the name, and only when both installations
have updates waiting; otherwise it is the same word on every row.

Updates stream through the copied `StreamLog`, one installation per command:
flatpak takes `--user` or `--system`, not both, so "update all" is a button
per installation that has something waiting.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from functools import partial

from rich.text import Text
from textual.app import ComposeResult
from textual.containers import Horizontal, Vertical
from textual.widgets import Button, DataTable, Label, RichLog, Static

from flatpaks.core.context import parse_context
from flatpaks.core.effective import Grant, diff
from flatpaks.core.models import SYSTEM, USER, Release, RemoteInfo, Update
from flatpaks.services.appstream import AppStreamReader
from flatpaks.services.flatpak import FlatpakService
from flatpaks.ui.format import DASH, NO_FLATPAK, or_dash
from flatpaks.ui.views.base import FlatpaksView
from flatpaks.ui.widgets.fitted_table import FittedTable
from flatpaks.ui.widgets.keybind_button import KeybindButton
from flatpaks.ui.widgets.status_card import StatusCard
from flatpaks.ui.widgets.stream_log import StreamLog


@dataclass
class Details:
    """What the remote said about one update."""

    info: RemoteInfo | None = None
    info_reason: str | None = None
    added: list[Grant] = field(default_factory=list)
    removed: list[Grant] = field(default_factory=list)
    diff_reason: str | None = None
    releases: list[Release] = field(default_factory=list)


#: A permission diff: added, removed, and why there is none.
PermissionDiff = tuple[list[Grant], list[Grant], str | None]

#: The fixed columns' widths, and the floor under Name.
DOWNLOAD_WIDTH = 9
PERMS_WIDTH = 11
NAME_MIN = 16
VERSION_MAX = 28


def perms_cell(result: PermissionDiff | None, checking: bool) -> str:
    """What the Permissions column says for one update."""
    if result is None:
        return "…" if checking else ""
    added, removed, reason = result
    if reason:
        return "?"
    if not added and not removed:
        return "—"
    parts = ([f"+{len(added)}"] if added else []) + ([f"−{len(removed)}"] if removed else [])
    return " ".join(parts) + (" ⚠" if any(g.broad for g in added) else "")


class UpgradesView(FlatpaksView):
    view_title = "Upgrades"

    def __init__(self, flatpak: FlatpakService, appstream: AppStreamReader, id: str | None = None) -> None:
        super().__init__(id=id)
        self.flatpak = flatpak
        self.appstream = appstream
        self._updates: list[Update] = []
        self._installed: dict[str, str] = {}
        self._cursor: str | None = None
        self._chosen: str | None = None
        self._details: dict[str, Details] = {}
        self._diffs: dict[str, PermissionDiff] = {}
        self._checking: set[str] = set()
        #: Which reading a check's answers belong to: one that lands after a
        #: fresh reading is for updates that may no longer be waiting.
        self._reading = 0
        self._log = StreamLog(self, engine=flatpak, log_id="log-update", noun="Update", group="update")

    def entered(self) -> None:
        self._details = {}
        self._diffs = {}
        self._checking = set()
        self._reading += 1
        super().entered()

    # -- drawing -------------------------------------------------------------

    def build(self) -> ComposeResult:
        if not self.flatpak.get_state().available:
            with StatusCard("Flatpak", id="card-no-flatpak"):
                yield Label(NO_FLATPAK, classes="field-warning")
            return
        self._updates, reason = self.flatpak.updates()
        apps, _ = self.flatpak.apps()
        self._installed = {f"{a.installation}/{a.app_id}": a.version for a in apps}
        installations = {u.installation for u in self._updates}
        with StatusCard("Pending updates", id="card-updates"):
            if reason:
                yield Label(f"Not every installation could be asked: {reason}", classes="field-warning")
            if not self._updates:
                yield Label("Everything is up to date.", id="updates-none", classes="field-hint")
            else:
                yield FittedTable(self.fill_table, id="table-updates", cursor_type="row", zebra_stripes=True)
            with Horizontal(classes="actions-row"):
                yield KeybindButton(
                    "Update selected", key="1", variant="primary", id="btn-update-one",
                    disabled=not self._updates or self._log.running,
                )
                yield KeybindButton(
                    "Check permissions", key="2", id="btn-check-perms",
                    disabled=not self._unchecked() or bool(self._checking),
                )
                if USER in installations:
                    yield KeybindButton("Update all (user)", key="3", id="btn-update-user", disabled=self._log.running)
                if installations - {USER}:
                    yield KeybindButton("Update all (system)", key="4", id="btn-update-system", disabled=self._log.running)
        if self._updates:
            with StatusCard("Details", id="card-update-details"):
                yield Vertical(id="update-details")
        if self._log.has_output:
            with StatusCard("Update log", id="card-update-log"):
                yield RichLog(id="log-update", wrap=False, highlight=False)
                with Horizontal(classes="actions-row"):
                    if self._log.running:
                        yield Button("Cancel", variant="error", id="btn-update-cancel")
                    yield Button("Copy log", id="btn-update-copy")

    def after_build(self) -> None:
        self._log.replay()
        self.fill_table()
        self._draw_details()

    def fill_table(self) -> None:
        """The rows, under columns fitted to the table's width now."""
        try:
            table = self.query_one("#table-updates", DataTable)
        except Exception:
            return
        with self.prevent(DataTable.RowHighlighted):
            table.clear(columns=True)
            for key, title, width in self._columns(table.size.width):
                table.add_column(title, width=width, key=key)
            for update in self._updates:
                table.add_row(
                    self._name_cell(update),
                    self._versions(update),
                    or_dash(update.download_size),
                    self._perms(update),
                    key=update.key,
                )
            keys = [u.key for u in self._updates]
            if self._cursor in keys:
                table.move_cursor(row=keys.index(self._cursor))

    def _columns(self, width: int) -> list[tuple[str, str, int]]:
        version = min(VERSION_MAX, max([len("Version")] + [len(self._versions(u)) for u in self._updates]))
        download = max([DOWNLOAD_WIDTH] + [len(or_dash(u.download_size)) for u in self._updates])
        fixed = [("version", "Version", version), ("download", "Download", download), ("perms", "Permissions", PERMS_WIDTH)]
        # Each column pads one cell either side; one more for the scrollbar.
        rest = width - sum(w for _, _, w in fixed) - 2 * (len(fixed) + 1) - 2
        return [("name", "Name", max(NAME_MIN, rest))] + fixed

    def _name_cell(self, update: Update) -> Text:
        cell = Text(update.label)
        if update.is_runtime:
            cell.append(" runtime", style="dim")
        if len({u.installation for u in self._updates}) > 1:
            cell.append(f" · {update.installation}", style="dim")
        return cell

    def _perms(self, update: Update) -> str:
        if update.is_runtime:
            return ""
        return perms_cell(self._diffs.get(update.key), update.key in self._checking)

    def _versions(self, update: Update) -> str:
        installed = self._installed.get(f"{update.installation}/{update.app_id}", "")
        new = update.version or DASH
        return f"{installed} → {new}" if installed else new

    def _selected(self) -> Update | None:
        keys = [u.key for u in self._updates]
        if self._cursor in keys:
            return self._updates[keys.index(self._cursor)]
        return self._updates[0] if self._updates else None

    # -- details -------------------------------------------------------------

    def _read_diff(self, update: Update) -> PermissionDiff:
        """What `update` would add and remove. Two reads; safe on a worker thread."""
        old, old_reason = self.flatpak.installed_metadata(update)
        new, new_reason = self.flatpak.remote_metadata(update)
        if old is None or new is None:
            return [], [], old_reason or new_reason or "the metadata could not be read"
        added, removed = diff(parse_context(old), parse_context(new))
        return added, removed, None

    def _read_details(self, update: Update) -> Details:
        details = Details()
        details.info, details.info_reason = self.flatpak.remote_info(update)
        if update.is_runtime:
            details.diff_reason = "A runtime carries no permissions of its own."
        else:
            if update.key not in self._diffs:
                self._diffs[update.key] = self._read_diff(update)
                self._show_perms(update)
            details.added, details.removed, details.diff_reason = self._diffs[update.key]
            installed = self._installed.get(f"{update.installation}/{update.app_id}", "")
            details.releases = self.appstream.releases(update, installed)
        return details

    def _draw_details(self) -> None:
        try:
            box = self.query_one("#update-details", Vertical)
        except Exception:
            return
        box.remove_children()
        update = self._chosen_update()
        if update is None:
            box.mount(Label("Press Enter on an update to read its details from the remote.", classes="field-hint"))
            return
        details = self._details[update.key]
        widgets: list = [Label(f"{update.label} · {update.ref}", classes="field-label-wide")]
        info = details.info
        if info is not None:
            installed = self._installed.get(f"{update.installation}/{update.app_id}", "")
            widgets.append(
                Label(
                    f"Version {or_dash(installed)} → {or_dash(info.version or update.version)} · "
                    f"download {or_dash(info.download or update.download_size)} · "
                    f"installed {or_dash(info.installed_size)} · {or_dash(info.date)}",
                    classes="field-hint",
                )
            )
            if info.subject:
                widgets.append(Label(f"Commit: {info.subject}", classes="field-hint"))
            if info.eol:
                widgets.append(Label(f"End of life: {info.eol}", classes="field-warning", id="update-eol"))
            if info.eol_rebase:
                widgets.append(Label(f"Replaced by: {info.eol_rebase}", classes="field-warning"))
        elif details.info_reason:
            widgets.append(Label(f"remote-info failed: {details.info_reason}", classes="field-error"))
        if details.diff_reason:
            widgets.append(Label(details.diff_reason, classes="field-hint", id="update-diff-none"))
        elif not details.added and not details.removed:
            widgets.append(Label("No permission changes.", classes="field-hint", id="update-diff-none"))
        else:
            for grant in details.added:
                tag = "  ⚠ broad" if grant.broad else ""
                widgets.append(Label(f"+ {grant.label} ({grant.id}){tag}", classes="diff-added"))
            for grant in details.removed:
                widgets.append(Label(f"- {grant.label} ({grant.id})", classes="diff-removed"))
        for release in details.releases:
            head = f"Release {release.version}" + (f" · {release.date}" if release.date else "")
            widgets.append(Label(head, classes="field-label-wide"))
            if release.notes:
                widgets.append(Static(release.notes, classes="code-block"))
        box.mount_all(widgets)

    def _chosen_update(self) -> Update | None:
        if self._chosen is None or self._chosen not in self._details:
            return None
        return next((u for u in self._updates if u.key == self._chosen), None)

    def on_data_table_row_highlighted(self, event: DataTable.RowHighlighted) -> None:
        if event.data_table.id == "table-updates" and event.row_key is not None:
            self._cursor = event.row_key.value

    def on_data_table_row_selected(self, event: DataTable.RowSelected) -> None:
        if event.data_table.id != "table-updates" or event.row_key is None:
            return
        self._cursor = event.row_key.value
        update = self._selected()
        if update is None:
            return
        if update.key not in self._details:
            self._details[update.key] = self._read_details(update)
        self._chosen = update.key
        self._draw_details()

    # -- the permission check ------------------------------------------------

    def _unchecked(self) -> list[Update]:
        return [u for u in self._updates if not u.is_runtime and u.key not in self._diffs]

    def _check_permissions(self) -> None:
        todo = self._unchecked()
        if not todo or self._checking:
            return
        self._checking = {u.key for u in todo}
        self._set_check_disabled(True)
        for update in todo:
            self._show_perms(update)
        self.run_worker(partial(self._check_on_thread, todo, self._reading), thread=True, group="perm-check")

    def _check_on_thread(self, todo: list[Update], reading: int) -> None:
        for update in todo:
            result = self._read_diff(update)
            self.app.call_from_thread(self._checked, update, result, reading)

    def _checked(self, update: Update, result: PermissionDiff, reading: int) -> None:
        if reading != self._reading:
            return
        self._diffs.setdefault(update.key, result)
        self._checking.discard(update.key)
        self._show_perms(update)
        if not self._checking:
            self._set_check_disabled(not self._unchecked())

    def _show_perms(self, update: Update) -> None:
        try:
            self.query_one("#table-updates", DataTable).update_cell(update.key, "perms", self._perms(update))
        except Exception:
            pass

    def _set_check_disabled(self, disabled: bool) -> None:
        try:
            self.query_one("#btn-check-perms", Button).disabled = disabled
        except Exception:
            pass

    # -- acts ----------------------------------------------------------------

    def on_button_pressed(self, event: Button.Pressed) -> None:
        button_id = event.button.id
        if button_id == "btn-check-perms":
            event.stop()
            self._check_permissions()
        elif button_id == "btn-update-one":
            event.stop()
            update = self._selected()
            if update is not None:
                self._log.start(self.flatpak.update_argv(update.installation, [update.ref]))
        elif button_id in ("btn-update-user", "btn-update-system"):
            event.stop()
            if button_id == "btn-update-user":
                self._log.start(self.flatpak.update_argv(USER, []))
            else:
                # Custom installations are listed as their own name; system is
                # the one `remote-ls --system` reported, which is all this asks.
                self._log.start(self.flatpak.update_argv(SYSTEM, []))
        elif button_id == "btn-update-cancel":
            event.stop()
            self._log.cancel()
        elif button_id == "btn-update-copy":
            event.stop()
            self._log.copy()
