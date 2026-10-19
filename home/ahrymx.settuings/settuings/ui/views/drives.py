"""Block Devices, Drives: mount, unmount, and give a drive a stable path.

The doing half of this menu. Two tables, because the split is the question
people actually ask:

* **Removable Media** -- the USB stick you just plugged in, an SD card, an
  optical disc. Things that come and go, and the only things `udisks2` will
  mount for you without a password.
* **Internal Drives** -- the NVMe and SATA disks that are part of the machine.
  Listed because leaving them out would make the page look broken on a desktop
  with no stick in it, and because a second internal disk you keep unmounted is
  a real thing to want to mount.

A row is a **mountable unit**, not a device: a disk's partitions if it has
any, and the disk itself if it does not -- a stick formatted whole-disk, or a
CD. Swap is left out: offering Mount on a swap partition builds a call that
cannot succeed.

Three things act on the selected row, and the third is the one that needs
explaining:

* **Mount** / **Unmount** -- straight to `udisksctl`. No password for
  removable media in an active local session, which is the whole reason this
  page is not a sudo prompt.
* **Link here** -- `udisks2` chooses the mount point (`/run/media/$USER/…`)
  and there is no unprivileged way to tell it otherwise. So this makes a
  **symlink** from a directory you choose to wherever it went, which is a
  stable path you can `cd` to and script against. The page says it is a
  symlink, in those words, because calling it "setting the mount point" would
  be a lie about what is on disk.

Every action reports through `app.notify`, and a failure shows `udisksctl`'s
own stderr unedited -- when polkit refuses, its sentence names the action it
denied, and that is the only thing that distinguishes "not removable" from
"this session is not active".

The page is rebuilt after every action rather than patched, because a mount
changes the row it was called on, the links list, and whether Unmount is the
sensible button -- and a rebuild re-reads `lsblk`, which is the one source of
truth for all three.
"""

from __future__ import annotations

import logging
from typing import TYPE_CHECKING

from textual.app import ComposeResult
from textual.containers import Horizontal
from textual.widgets import Button, DataTable, Input, Label, Static

from settuings.ui.dialogs.luks_dialog import LuksUnlockDialog
from settuings.ui.format import DASH, human_bytes, or_dash
from settuings.ui.views.base import SettuingsView
from settuings.ui.widgets.status_card import StatusCard

if TYPE_CHECKING:
    from settuings.core.models import BlockDisk, BlockPartition, MountOutcome
    from settuings.services.blockdev import BlockDeviceService

logger = logging.getLogger(__name__)

_REMOVABLE_TABLE = "table-removable"
_FIXED_TABLE = "table-fixed"


class MountableUnit:
    """One row: a filesystem you could mount, and the disk it sits on.

    `partition` is None for a disk with no partition table -- a whole-disk
    filesystem, which is how plenty of USB sticks and every optical disc are
    formatted. Both cases carry the same four questions (path, size,
    filesystem, where it is mounted), so they answer them through one type
    rather than through two branches at every call site.
    """

    def __init__(self, disk: BlockDisk, partition: BlockPartition | None) -> None:
        self.disk = disk
        self.partition = partition

    @property
    def path(self) -> str:
        return self.partition.path if self.partition else self.disk.path

    @property
    def node(self) -> str:
        return self.partition.node if self.partition else self.disk.node

    @property
    def depth(self) -> int:
        return self.partition.depth if self.partition else 0

    @property
    def parent_node(self) -> str | None:
        return self.partition.parent_node if self.partition else None

    @property
    def parent_path(self) -> str | None:
        return self.partition.parent_path if self.partition else None

    @property
    def display_node(self) -> str:
        if self.depth <= 0:
            return self.node
        return f"{'  ' * (self.depth - 1)}└─ {self.node}"

    @property
    def size_bytes(self) -> int | None:
        return self.partition.size_bytes if self.partition else self.disk.size_bytes

    @property
    def fstype(self) -> str | None:
        return self.partition.fstype if self.partition else None

    @property
    def label(self) -> str | None:
        return self.partition.label if self.partition else None

    @property
    def mountpoints(self) -> list[str]:
        source = self.partition if self.partition else self.disk
        return [point for point in source.mountpoints if point.startswith("/")]

    @property
    def is_mounted(self) -> bool:
        return bool(self.mountpoints)

    @property
    def mountpoint(self) -> str | None:
        return self.mountpoints[0] if self.mountpoints else None

    @property
    def read_only(self) -> bool:
        source = self.partition if self.partition else self.disk
        return source.read_only

    @property
    def is_luks(self) -> bool:
        return self.partition is not None and self.partition.is_luks

    @property
    def is_locked_luks(self) -> bool:
        return self.partition is not None and self.partition.is_locked_luks

    @property
    def luks_container(self) -> BlockPartition | None:
        if self.partition is None:
            return None
        by_path = {p.path: p for p in self.disk.partitions}
        current: BlockPartition | None = self.partition
        visited: set[str] = set()
        while current is not None and current.path not in visited:
            visited.add(current.path)
            if current.is_luks:
                return current
            current = by_path.get(current.parent_path) if current.parent_path else None
        return None

    @property
    def is_unlocked_luks(self) -> bool:
        container = self.luks_container
        return container is not None and container.is_unlocked_luks


def units_of(disk: BlockDisk) -> list[MountableUnit]:
    """The mountable rows a disk contributes.

    A disk with partitions contributes its partitions and never itself: the
    whole-disk node of a partitioned drive has no filesystem, and Mount on it
    fails every time. A disk with none contributes itself, because then it is
    the filesystem -- and it is offered even with no `fstype`, since an
    unformatted stick is exactly the thing somebody wants to see listed before
    they go and format it.
    """
    if disk.partitions:
        return [MountableUnit(disk, part) for part in disk.mountable_partitions]
    return [MountableUnit(disk, None)]


class DrivesView(SettuingsView):
    """Mount and unmount drives, and give one a stable path under ~/mnt."""

    view_title = "Drives"
    view_subtitle = "Mount, unmount, and give a drive a path that does not move"

    def __init__(self, blockdev_service: BlockDeviceService, id: str | None = None) -> None:
        super().__init__(id=id)
        self.service = blockdev_service
        # The user's choices, so they live here and survive the rebuild.
        self._selected_path: str | None = None
        self._link_name: str = ""
        # What the last action said, kept here so the rebuild that follows the
        # action does not erase it -- see `_report`.
        self._last_note: tuple[str, bool] | None = None

    def build(self) -> ComposeResult:
        state = self.service.get_state()

        with StatusCard("Removable Media"):
            table = DataTable(id=_REMOVABLE_TABLE)
            table.cursor_type = "row"
            table.zebra_stripes = True
            yield table
            yield Label("", id="lbl-removable-note")

        with StatusCard("Internal Drives"):
            yield Label(
                "The drive carrying / is listed but not actionable: Mount and "
                "Unmount are disabled for every filesystem on it, and the "
                "reason appears under Selected.",
                classes="field-hint",
            )
            table = DataTable(id=_FIXED_TABLE)
            table.cursor_type = "row"
            table.zebra_stripes = True
            yield table

        with StatusCard("Selected"):
            yield Static("", id="lbl-drive-detail")
            with Horizontal(classes="actions-row"):
                yield Button("Mount", variant="primary", id="btn-mount")
                yield Button("Unmount", variant="warning", id="btn-unmount")
                yield Button("Unlock", variant="primary", id="btn-unlock")
                yield Button("Link here", variant="default", id="btn-link")
            yield Label("", id="lbl-action-note")

        with StatusCard("Mount Points"):
            yield Label(
                "udisks2 picks where a filesystem is mounted and cannot be told "
                "otherwise without root, so a mount point here is a symlink from a "
                "directory you choose to wherever the drive landed. A stable path "
                "to cd to; not a mount, and nothing is written to /etc/fstab.",
                classes="field-hint",
            )
            with Horizontal(classes="field-row"):
                yield Label("Link directory:", classes="field-label")
                yield Input(
                    value=state.link_base,
                    placeholder="~/mnt",
                    id="input-mount-base",
                    classes="field-control",
                )
            with Horizontal(classes="field-row"):
                yield Label("Link name:", classes="field-label")
                yield Input(
                    value=self._link_name,
                    placeholder="the drive's label, if you leave this empty",
                    id="input-link-name",
                    classes="field-control",
                )
            with Horizontal(classes="actions-row"):
                yield Button("Save Directory", variant="primary", id="btn-save-base")
            yield Static("", id="lbl-links")

        with Horizontal(classes="actions-row"):
            yield Button("Refresh", variant="default", id="btn-refresh-drives")

    def after_build(self) -> None:
        self._refresh_tables()
        self._refresh_links()
        if self._last_note is not None:
            message, problem = self._last_note
            self._set_note(message, problem=problem)

    # -- the tables -----------------------------------------------------------

    def _refresh_tables(self) -> None:
        try:
            state = self.service.get_state()
            self._fill(_REMOVABLE_TABLE, [u for d in state.removable for u in units_of(d)])
            self._fill(_FIXED_TABLE, [u for d in state.fixed for u in units_of(d)])

            note = self.query_one("#lbl-removable-note", Label)
            if state.action_unavailable_reason:
                note.update(
                    "[bold red]Mounting is unavailable: "
                    + state.action_unavailable_reason
                    + "[/]"
                )
            elif not state.removable:
                note.update(
                    "[dim]Nothing removable is plugged in. Plug a drive in and press "
                    "Refresh -- or let the notifier tell you.[/]"
                )
            else:
                note.update(
                    f"[dim]Mounting through {state.action_source}, "
                    "no password needed for removable media.[/]"
                )

            self._restore_cursor()
            self._show_detail()
        except Exception as error:
            logger.exception("Could not read the drives")
            self._set_note(f"Could not read the drives: {error}", problem=True)

    def _fill(self, table_id: str, units: list[MountableUnit]) -> None:
        table = self.query_one(f"#{table_id}", DataTable)
        table.clear(columns=True)
        table.add_columns("Device", "Size", "Filesystem", "Label", "Mounted at")
        for unit in units:
            table.add_row(
                unit.display_node,
                human_bytes(unit.size_bytes),
                or_dash(unit.fstype),
                or_dash(unit.label),
                _mounted_cell(unit),
                key=unit.path,
            )

    def _all_units(self) -> list[MountableUnit]:
        state = self.service.get_state()
        return [
            unit
            for disk in [*state.removable, *state.fixed]
            for unit in units_of(disk)
        ]

    def _selected_unit(self) -> MountableUnit | None:
        units = self._all_units()
        for unit in units:
            if unit.path == self._selected_path:
                return unit
        # Default to the first removable row rather than the first row overall:
        # this page is opened because something was plugged in, and an action
        # aimed by default at an internal disk is the wrong default to have.
        return units[0] if units else None

    def _restore_cursor(self) -> None:
        unit = self._selected_unit()
        if unit is None:
            return
        self._selected_path = unit.path
        for table_id in (_REMOVABLE_TABLE, _FIXED_TABLE):
            table = self.query_one(f"#{table_id}", DataTable)
            for index, key in enumerate(table.rows):
                if getattr(key, "value", key) == unit.path:
                    table.move_cursor(row=index, column=0)
                    return

    # -- the detail block and the buttons -------------------------------------

    def _show_detail(self) -> None:
        try:
            target = self.query_one("#lbl-drive-detail", Static)
        except Exception:
            return
        unit = self._selected_unit()
        target.update(_detail_text(unit))

        state = self.service.get_state()
        can_act = state.action_source is not None and unit is not None

        # Asked of the service rather than decided here, so the greyed button
        # and the refusal behind it are the same sentence -- see
        # `BlockDeviceService.refusal_for`.
        mount_refusal = (
            self.service.refusal_for(unit.path, "mount") if unit is not None else None
        )
        unmount_refusal = (
            self.service.refusal_for(unit.path, "unmount") if unit is not None else None
        )
        unlock_refusal = (
            self.service.refusal_for(unit.path, "unlock") if unit is not None else None
        )
        lock_refusal = (
            self.service.refusal_for(unit.path, "lock") if unit is not None else None
        )

        # Disabled rather than hidden, so the row does not reflow as the
        # selection moves and the reason stays readable above it.
        self._set_enabled(
            "btn-mount",
            bool(
                can_act
                and unit
                and not unit.is_mounted
                and not unit.is_luks
                and mount_refusal is None
            ),
        )
        self._set_enabled(
            "btn-unmount",
            bool(can_act and unit and unit.is_mounted and unmount_refusal is None),
        )
        is_unlocked = bool(unit is not None and unit.is_unlocked_luks)
        self._set_unlock_button(
            lock_mode=is_unlocked,
            enabled=bool(
                can_act
                and unit
                and (
                    (is_unlocked and lock_refusal is None)
                    or (not is_unlocked and unit.is_locked_luks and unlock_refusal is None)
                )
            ),
        )
        # Link is left alone: it makes a symlink in a directory of the user's
        # own and touches neither the device nor its mount, so there is nothing
        # for it to break on a system disk.
        self._set_enabled("btn-link", bool(unit is not None and unit.is_mounted))

        # The reason a button is dead, said once, where the buttons are. Only
        # when the last action has not left something more specific to say:
        # a refusal the user just read beats a standing explanation.
        if self._last_note is None:
            if unit and unit.is_mounted:
                refusal = unmount_refusal
            elif unit and unit.is_luks and unit.is_unlocked_luks and lock_refusal is not None:
                refusal = lock_refusal
            else:
                refusal = mount_refusal
            if refusal is not None:
                self._set_note(f"{refusal.message}. {refusal.detail or ''}".strip(),
                               problem=True)
            else:
                self._set_note("", problem=False)

    def _set_unlock_button(self, *, lock_mode: bool, enabled: bool) -> None:
        try:
            button = self.query_one("#btn-unlock", Button)
            button.label = "Lock" if lock_mode else "Unlock"
            button.variant = "warning" if lock_mode else "primary"
            button.disabled = not enabled
        except Exception:
            return

    def _set_enabled(self, button_id: str, enabled: bool) -> None:
        try:
            self.query_one(f"#{button_id}", Button).disabled = not enabled
        except Exception:
            return

    def _refresh_links(self) -> None:
        try:
            target = self.query_one("#lbl-links", Static)
        except Exception:
            return
        links = self.service.links()
        if not links:
            target.update(f"[dim]No links in {self.service.mount_base} yet.[/]")
            return
        lines = [f"[bold]Links in {self.service.mount_base}[/]", ""]
        for name, destination in links:
            lines.append(f"{name:<20} → {destination or DASH}")
        target.update("\n".join(lines))

    def _set_note(self, message: str, problem: bool) -> None:
        try:
            label = self.query_one("#lbl-action-note", Label)
        except Exception:
            logger.error("%s", message)
            return
        label.update(f"[bold red]{message}[/]" if problem else f"[dim]{message}[/]")

    def _report(self, outcome: MountOutcome) -> None:
        """Say what happened, on the page and in a toast.

        Both, deliberately: the toast is what you see, and the line on the page
        is what is still there when you look back at it -- and the detail is
        often a whole sentence from polkit, which a toast truncates.
        """
        message = outcome.message + (f" — {outcome.detail}" if outcome.detail else "")
        # Remembered before it is drawn: an action is followed by a rebuild,
        # which throws this label away and makes a new empty one. Writing it
        # only to the widget meant the page erased its own answer -- and the
        # answer is the half of this that is still there after the toast has
        # faded.
        self._last_note = (message, not outcome.ok)
        self._set_note(message, problem=not outcome.ok)
        self.app.notify(
            outcome.message,
            severity="information" if outcome.ok else "error",
        )

    def _act(self, outcome: MountOutcome) -> None:
        """Report an action, and re-read only if it changed anything.

        A refusal changed nothing on disk, so rebuilding after one would read
        `lsblk` again to draw the identical table -- and would cost a redraw of
        the page you are reading the refusal on.
        """
        self._report(outcome)
        if outcome.ok:
            self.rebuild()

    def _on_unlock_passphrase(self, device_path: str, passphrase: str | None) -> None:
        if passphrase is None:
            return
        self._act(self.service.unlock(device_path, passphrase))

    # -- events ---------------------------------------------------------------

    def on_data_table_row_highlighted(self, event: DataTable.RowHighlighted) -> None:
        if event.data_table.id not in (_REMOVABLE_TABLE, _FIXED_TABLE):
            return
        # A DataTable highlights its first row as the rows are added, whether
        # anybody is looking at it or not -- so with two tables on this page,
        # the second one to fill would steal the selection and leave the Mount
        # and Unmount buttons aimed at an internal drive. Only the table the
        # user is actually in may move the selection; the build's own choice
        # is made by `_restore_cursor` and must survive both tables filling.
        if not event.data_table.has_focus:
            return
        key = getattr(event.row_key, "value", event.row_key)
        if key is None:
            return
        self._select(str(key))

    def on_data_table_row_selected(self, event: DataTable.RowSelected) -> None:
        if event.data_table.id not in (_REMOVABLE_TABLE, _FIXED_TABLE):
            return
        key = getattr(event.row_key, "value", event.row_key)
        if key is None:
            return
        self._select(str(key))

    def _select(self, path: str) -> None:
        """Move the selection, and forget what the last action said.

        The note is about a drive, not about the page: once the selection has
        moved off the row an action was run on, "Mounted at /run/media/..."
        describes something you are no longer looking at -- and it would sit on
        top of the reason the buttons are greyed out for the row you ARE
        looking at, which is the one thing that row needs to say.
        """
        if path != self._selected_path:
            self._last_note = None
        self._selected_path = path
        self._show_detail()

    def on_input_changed(self, event: Input.Changed) -> None:
        # Remembered on the view so a rebuild after an action does not wipe a
        # name that was typed but not yet used.
        if event.input.id == "input-link-name":
            self._link_name = event.value

    def on_button_pressed(self, event: Button.Pressed) -> None:
        button = event.button.id
        if button == "btn-refresh-drives":
            self.rebuild()
            self.app.notify("Re-read the drives", severity="information")
            return

        if button == "btn-save-base":
            value = self.query_one("#input-mount-base", Input).value
            outcome = self.service.set_mount_base(value)
            self._report(outcome)
            if outcome.ok:
                self.rebuild()
            return

        unit = self._selected_unit()
        if unit is None:
            self._set_note("Nothing is selected.", problem=True)
            return

        if button == "btn-mount":
            self._act(self.service.mount(unit.path))
        elif button == "btn-unmount":
            self._act(self.service.unmount(unit.path))
        elif button == "btn-unlock":
            if unit.is_unlocked_luks:
                container = unit.luks_container
                outcome = self.service.lock(unit.path)
                if outcome.ok and container is not None:
                    self._selected_path = container.path
                self._act(outcome)
                return
            refusal = self.service.refusal_for(unit.path, "unlock")
            if refusal is not None:
                self._act(refusal)
                return
            self.app.push_screen(
                LuksUnlockDialog(unit.path),
                lambda passphrase, path=unit.path: self._on_unlock_passphrase(
                    path, passphrase
                ),
            )
        elif button == "btn-link":
            if unit.mountpoint is None:
                self._set_note(
                    f"{unit.node} is not mounted, so there is nothing to link to yet.",
                    problem=True,
                )
                return
            name = self.query_one("#input-link-name", Input).value
            self._act(self.service.link_mountpoint(unit.mountpoint, name))


def _mounted_cell(unit: MountableUnit) -> str:
    points = unit.mountpoints
    if not points:
        return DASH
    if len(points) == 1:
        return points[0]
    return f"{points[0]}  (+{len(points) - 1})"


def _detail_text(unit: MountableUnit | None) -> str:
    if unit is None:
        return "[dim]No drive selected.[/]"

    disk = unit.disk
    identity = " ".join(part for part in (disk.vendor, disk.model) if part)
    head = f"[bold]{unit.path}[/]"
    if identity:
        head += f" — {identity}"

    facts = [
        f"{'On disk':<16}{disk.node}  ({disk.kind}, "
        f"{'removable' if disk.removable else 'internal'})",
    ]
    if unit.parent_path:
        facts.append(f"{'Container':<16}{unit.parent_path}")
    facts.extend(
        [
            f"{'Size':<16}{human_bytes(unit.size_bytes)}",
            f"{'Filesystem':<16}{or_dash(unit.fstype)}",
            f"{'Label':<16}{or_dash(unit.label)}",
        ]
    )
    if unit.partition is not None and unit.partition.uuid:
        facts.append(f"{'UUID':<16}{unit.partition.uuid}")
    if unit.is_mounted:
        facts.append(f"{'Mounted at':<16}" + ", ".join(unit.mountpoints))
    else:
        facts.append(f"{'Mounted at':<16}{DASH}")
    if unit.read_only:
        facts.append(f"{'Read only':<16}yes")

    lines = [head, "", *facts]
    if unit.fstype is None and not unit.is_mounted:
        lines.extend(
            [
                "",
                "[dim]No filesystem was detected here, so there is nothing to "
                "mount. An unformatted drive, or one holding a filesystem this "
                "kernel does not recognise.[/]",
            ]
        )
    return "\n".join(lines)
