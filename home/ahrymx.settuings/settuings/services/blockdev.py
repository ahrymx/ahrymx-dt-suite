"""Drives: what is attached, and the four things you can do to one.

Same two-source split as `PciService` and the SMART reader, for the same
reason -- the free source answers the question, the optional one acts on it:

1. **`lsblk --json --bytes`** -- every disk and partition, with size, label,
   filesystem, mount points and the three flags that decide whether something
   is removable. `util-linux`, so it is on every Debian box; no root, no
   daemon. This is the whole list, and it is what the page draws.
2. **`udisksctl`** -- mounting and unmounting. `udisks2` carries a polkit rule
   that lets an **active local session** mount removable media without a
   password, which is the entire reason this page can exist without asking for
   root. When `udisks2` is not installed the list still draws and the action
   buttons say why they are disabled.

**The system this is running from is not actionable.** The filesystem at `/`,
the paths it needs (`/boot`, `/boot/efi`, `/usr`, `/var`, `/etc`), and every
other filesystem on the disk carrying them: Mount and Unmount are both refused,
and no `udisksctl` call is built. `/` is found at any depth, so an encrypted
install with `/` on an LVM volume inside a LUKS container is recognised by the
disk underneath it. This is not a security boundary -- nothing here is
privileged and `umount` is a shell away -- it is the same promise as the rest
of the page: an action is offered only when it can succeed and is a thing
somebody meant. See `refusal_for`.

**A locked LUKS container cannot be mounted, and settuings cannot unlock one.**
`crypto_LUKS` is a container format, so `lsblk` reports an `fstype` and the row
looks mountable while `udisksctl mount` on it can only fail. Unlocking needs a
passphrase, and this service runs `udisksctl` with `--no-user-interaction`
precisely so that it can never prompt for one -- so the row says what to run
(`udisksctl unlock -b <device>`) instead of offering a button that cannot work.
Unlock it by hand and nothing special is needed afterwards: the filesystem
inside appears as its own row and mounts from here like any other.

**Nothing here is privileged, and nothing here edits `/etc/fstab`.** A row in
fstab is a system-wide, reboot-surviving claim on a device, and writing one
needs root -- that was the explicit choice for this page: session only. The
cost is real and worth stating plainly: **udisks2 picks the mount point.** It
mounts at `/run/media/$USER/<label>`, and there is no unprivileged way to tell
it otherwise, because choosing an arbitrary target is exactly the privilege
`mount` reserves. So "set up a mount point" here means
`link_mountpoint()`: a **symlink** from a directory you do choose (`~/mnt` by
default, stored in settuings' own settings file) to wherever udisks2 put the
filesystem. A stable path you can `cd` to and script against, which is what
the mount point was wanted for -- but a symlink, not a mount target, and it is
labelled as one on screen.

**`udisksctl` is driven as a subprocess, not over D-Bus.** The D-Bus route
means a `UDisks2.Filesystem.Mount` call with an options dict, an object path
built from the device node, and error strings pulled out of
`org.freedesktop.UDisks2.Error.*`; the CLI already does all of that and prints
the mount point it chose. Its **stderr is kept unedited** in
`MountOutcome.detail`, because when polkit refuses it names the action that
was denied, and that sentence is the only thing that tells you whether the
answer is "plug it into a seat" or "this device is not removable".

None of the `udisksctl` paths could be exercised where this was written --
that container has no udisks2, no udev and no seat -- so every one of them is
written to fail into a named reason rather than an exception, and the tests
drive them through a patched `subprocess.run`. The `lsblk` parsing *was*
checked against real output from the host this runs on, including the
trailing-space padding on `model` and the empty `mountpoints` lists.
"""

from __future__ import annotations

import json
import logging
import os
import re
import shutil
import subprocess
from pathlib import Path
from typing import Any

from settuings.core.models import (
    BlockDeviceState,
    BlockDisk,
    BlockPartition,
    MountOutcome,
)
from settuings.core.settings_file import read_setting, update_settings
from settuings.services.lazy import LazyState

logger = logging.getLogger(__name__)

LSBLK_COLUMNS = (
    "NAME,PATH,TYPE,SIZE,FSTYPE,LABEL,UUID,MOUNTPOINTS,RM,RO,HOTPLUG,TRAN,MODEL,VENDOR"
)

MOUNT_BASE_KEY = "block_devices_mount_base"
"""Where `link_mountpoint` puts its symlinks. In settuings' own settings.json."""

DEFAULT_MOUNT_BASE = "~/mnt"

_LSBLK_TIMEOUT = 5.0
_UDISKS_TIMEOUT = 25.0
"""Generous: spinning up a sleeping USB disk and running fsck on a dirty
filesystem both happen inside this one call, and a timeout here would report a
failure for a mount that then succeeds."""

# `Mounted /dev/sdb1 at /run/media/ahrymx/BACKUP.` -- the trailing period is
# part of udisksctl's sentence, not of the path.
_MOUNTED_AT = re.compile(r"\bat\s+(?P<path>/\S+?)\.?\s*$")
# `Unlocked /dev/sdb1 as /dev/dm-0.`
_UNLOCKED_AS = re.compile(r"\bas\s+(?P<path>/\S+?)\.?\s*$")

# Top-level lsblk entries this page shows. `loop` is left out on purpose: a
# machine with snaps or a mounted ISO has a dozen of them, none of which anyone
# would call a drive, and offering Unmount on one is offering to break a
# running program. `rom` is in, because an optical drive is removable storage
# and is exactly what the removable/internal split is for.
_DISK_TYPES = frozenset({"disk", "rom"})


def _clean(value: Any) -> str | None:
    """A string lsblk field, or None when it is absent or blank.

    `model` comes back space-padded to the width of the SCSI inquiry field
    (`"CT1000P3PSSD8                           "`, measured on the host), so
    everything is stripped; a field that was only padding becomes None rather
    than an empty string, so the UI's `or_dash` has something to test.
    """
    if value is None:
        return None
    text = str(value).strip()
    return text or None


def _mountpoints_of(node: dict[str, Any]) -> list[str]:
    """Mount points, from either spelling of the column.

    lsblk gained plural `mountpoints` in util-linux 2.37 and keeps the singular
    `mountpoint` as well; a device may legitimately be mounted in several
    places, so the plural is preferred and the singular is the fallback. Nulls
    inside the list are dropped -- an unmounted device reports `[null]` from
    some versions rather than `[]`.
    """
    raw = node.get("mountpoints")
    if isinstance(raw, list):
        return [str(point) for point in raw if point]
    single = node.get("mountpoint")
    return [str(single)] if single else []


def _int_or_none(value: Any) -> int | None:
    if isinstance(value, bool) or value is None:
        return None
    try:
        return int(value)
    except (TypeError, ValueError):
        return None


def parse_lsblk(payload: str) -> list[BlockDisk]:
    """`lsblk --json` output as disks, each with its partitions.

    A partition's own `children` are flattened into the same list, so an LVM
    physical volume or a LUKS container's inner filesystem appears beside its
    holder rather than being lost one level down. Depth is not tracked: what
    the page offers to mount is a path with a filesystem on it, and that is
    true at any depth.
    """
    try:
        data = json.loads(payload)
    except (TypeError, ValueError) as error:
        logger.debug("unparsable lsblk output: %s", error)
        return []
    if not isinstance(data, dict):
        return []

    disks: list[BlockDisk] = []
    for node in data.get("blockdevices") or []:
        if not isinstance(node, dict):
            continue
        if str(node.get("type") or "") not in _DISK_TYPES:
            continue
        disks.append(
            BlockDisk(
                node=str(node.get("name") or ""),
                path=str(node.get("path") or ""),
                size_bytes=_int_or_none(node.get("size")),
                model=_clean(node.get("model")),
                vendor=_clean(node.get("vendor")),
                rm=bool(node.get("rm")),
                hotplug=bool(node.get("hotplug")),
                transport=_clean(node.get("tran")),
                read_only=bool(node.get("ro")),
                mountpoints=_mountpoints_of(node),
                partitions=list(_partitions_of(node)),
            )
        )
    return disks


def _partitions_of(node: dict[str, Any]) -> list[BlockPartition]:
    found: list[BlockPartition] = []

    def _walk(
        children: list[Any],
        parent_node: str | None = None,
        parent_path: str | None = None,
        depth: int = 0,
    ) -> None:
        for child in children:
            if not isinstance(child, dict):
                continue
            c_node = str(child.get("name") or "")
            c_path = str(child.get("path") or "")
            grand = child.get("children") or []
            found.append(
                BlockPartition(
                    node=c_node,
                    path=c_path,
                    size_bytes=_int_or_none(child.get("size")),
                    fstype=_clean(child.get("fstype")),
                    label=_clean(child.get("label")),
                    uuid=_clean(child.get("uuid")),
                    read_only=bool(child.get("ro")),
                    mountpoints=_mountpoints_of(child),
                    has_children=bool(grand),
                    parent_node=parent_node,
                    parent_path=parent_path,
                    depth=depth,
                )
            )
            if grand:
                _walk(
                    list(grand),
                    parent_node=c_node,
                    parent_path=c_path,
                    depth=depth + 1,
                )

    _walk(list(node.get("children") or []))
    return found


class BlockDeviceService:
    """The attached drives, and mount/unmount/link against them."""

    _state = LazyState()

    def __init__(self) -> None:
        self._state = BlockDeviceState()

    # -- the probe -----------------------------------------------------------

    def _load_state(self) -> None:
        disks, read_reason = self._read_lsblk()
        source, action_reason = self._action_backend()
        if read_reason:
            # Having no list at all outranks having no way to act on one: a
            # page that says "install udisks2" when the real problem is that
            # nothing could be enumerated sends you after the wrong package.
            action_reason = read_reason
        self._state = BlockDeviceState(
            disks=disks,
            action_source=source,
            action_unavailable_reason=action_reason,
            link_base=str(self.mount_base),
        )

    def _read_lsblk(self) -> tuple[list[BlockDisk], str | None]:
        if shutil.which("lsblk") is None:
            return [], "lsblk is not installed (apt install util-linux)"
        try:
            result = subprocess.run(
                ["lsblk", "--json", "--bytes", "-o", LSBLK_COLUMNS],
                capture_output=True,
                text=True,
                timeout=_LSBLK_TIMEOUT,
                check=False,
            )
        except (OSError, subprocess.SubprocessError) as error:
            return [], f"lsblk could not be run: {error}"
        if result.returncode != 0:
            detail = (result.stderr or "").strip() or f"exit {result.returncode}"
            return [], f"lsblk failed: {detail}"
        return parse_lsblk(result.stdout), None

    def _action_backend(self) -> tuple[str | None, str | None]:
        """Whether mounting is available, and why not when it is not."""
        if shutil.which("udisksctl") is None:
            return None, "udisksctl is not installed (apt install udisks2)"
        return "udisks2", None

    def get_state(self) -> BlockDeviceState:
        """The drives, read on the first ask.

        No TTL: plugging a stick in is an event, not a drift, and it reaches
        this page two ways that both re-read from scratch -- the notifier's
        desktop notification tells you to look, and arriving at the page (or
        pressing Refresh, or finishing a mount) rebuilds the view, which calls
        `forget_probes()`. A clock would add a third path that fires when
        nothing has changed.
        """
        return self._state

    # -- where the symlinks go -----------------------------------------------

    @property
    def mount_base(self) -> Path:
        """The directory `link_mountpoint` puts its symlinks in.

        Read from disk every time rather than cached in the state, because the
        setter writes it and the page's own field shows it; one source beats
        keeping two in step. `~` is expanded here and stored unexpanded, so the
        settings file stays portable between machines with different usernames.
        """
        raw = read_setting(MOUNT_BASE_KEY, DEFAULT_MOUNT_BASE, expect=str)
        text = (raw or "").strip() or DEFAULT_MOUNT_BASE
        return Path(text).expanduser()

    def set_mount_base(self, value: str) -> MountOutcome:
        """Point future symlinks somewhere else. Moves nothing already made."""
        text = (value or "").strip()
        if not text:
            return MountOutcome(ok=False, message="A mount-point directory is needed")
        candidate = Path(text).expanduser()
        if not candidate.is_absolute():
            return MountOutcome(
                ok=False,
                message="The mount-point directory must be an absolute path",
                detail=f"{text} is relative, and would land wherever settuings was started from",
            )
        if not update_settings({MOUNT_BASE_KEY: text}):
            return MountOutcome(
                ok=False, message="Could not save the mount-point directory"
            )
        self._state.link_base = str(candidate)
        return MountOutcome(
            ok=True, message=f"New links will be made in {candidate}", mountpoint=str(candidate)
        )

    # -- what this page will not do ------------------------------------------

    def refusal_for(self, device_path: str, verb: str) -> MountOutcome | None:
        """Why `verb` is not offered for `device_path`, or None if it is.

        One answer, asked twice: the view asks it to decide whether a button is
        greyed out, and `mount`/`unmount` ask it again before running anything.
        A disabled button cannot be pressed, so the second ask looks redundant
        -- it is not. `--view drives` is not the only caller of this service,
        the buttons are enabled from a state read that is already a moment old
        by the time anybody clicks, and a refusal that lives only in the UI is
        one keyboard binding away from not existing. Two call sites, one
        sentence, so they cannot drift into disagreeing.

        Returns a `MountOutcome` rather than a string so the action can hand it
        straight back as its own result, and the view can show `.message` as
        the reason the button is dead.
        """
        disk, partition = self._locate(device_path)
        if disk is None:
            # Not a device this page knows about. Saying nothing is right:
            # inventing a refusal for an unknown path would refuse the paths a
            # stale selection names, which is a drive that was just unplugged.
            return None

        name = Path(device_path).name
        reason = disk.protected_reason
        if partition is not None and partition.protected_mountpoint:
            reason = (
                f"{name} is mounted at {partition.protected_mountpoint}, "
                "which the running system needs"
            )
        if reason:
            return MountOutcome(
                ok=False,
                message=f"{name} cannot be mounted or unmounted from here",
                detail=(
                    f"{reason}. This page acts on drives you attach, not on the "
                    "system it is running from -- unmounting one of these takes "
                    "the machine down with it. Use the command line, and mean it."
                ),
            )

        if verb == "mount" and partition is not None and partition.is_locked_luks:
            return MountOutcome(
                ok=False,
                message=f"{name} is a locked LUKS container, so there is nothing to mount yet",
                detail=(
                    "crypto_LUKS is a container, not a filesystem: it has to be "
                    "unlocked before anything inside it can be mounted. Press "
                    f"Unlock (or run `udisksctl unlock -b {device_path}`) to open "
                    "it; the filesystem inside it then appears as its own row and "
                    "mounts from here like any other."
                ),
            )
        if verb == "unlock":
            if partition is None or not partition.is_luks:
                return MountOutcome(
                    ok=False,
                    message=f"{name} is not a LUKS container",
                    detail="Only a crypto_LUKS partition can be unlocked.",
                )
            if not partition.is_locked_luks:
                return MountOutcome(
                    ok=False,
                    message=f"{name} is already unlocked",
                    detail="The filesystem inside it is already open as its own row.",
                )
        if verb == "lock":
            container = self._luks_container_of(disk, partition)
            if container is None:
                return MountOutcome(
                    ok=False,
                    message=f"{name} is not a LUKS container",
                    detail="Only an unlocked crypto_LUKS container can be locked.",
                )
            if container.is_locked_luks:
                return MountOutcome(
                    ok=False,
                    message=f"{container.node} is already locked",
                    detail="There is no open cleartext device to lock.",
                )
            for child in self._descendants_of(disk, container):
                if child.is_mounted:
                    return MountOutcome(
                        ok=False,
                        message=(
                            f"{container.node} cannot be locked while "
                            f"{child.node} is mounted"
                        ),
                        detail=(
                            f"Unmount {child.node} ({child.mountpoint}) first, "
                            f"then lock {container.node}."
                        ),
                    )
        return None

    def _luks_container_of(
        self, disk: BlockDisk, partition: BlockPartition | None
    ) -> BlockPartition | None:
        """The LUKS container partition for `partition` (itself or an ancestor on `disk`)."""
        if partition is None:
            return None
        by_path = {p.path: p for p in disk.partitions}
        current: BlockPartition | None = partition
        visited: set[str] = set()
        while current is not None and current.path not in visited:
            visited.add(current.path)
            if current.is_luks:
                return current
            current = by_path.get(current.parent_path) if current.parent_path else None
        return None

    def _descendants_of(
        self, disk: BlockDisk, container: BlockPartition
    ) -> list[BlockPartition]:
        """Every partition on `disk` nested inside `container`."""
        descendants: list[BlockPartition] = []
        holder_paths = {container.path}
        for part in disk.partitions:
            if part.parent_path in holder_paths:
                descendants.append(part)
                holder_paths.add(part.path)
        return descendants

    def _locate(self, device_path: str) -> tuple[BlockDisk | None, BlockPartition | None]:
        """The disk and partition a path names, or (None, None)."""
        for disk in self.get_state().disks:
            if disk.path == device_path:
                return disk, None
            for partition in disk.partitions:
                if partition.path == device_path:
                    return disk, partition
        return None, None

    # -- the actions ---------------------------------------------------------

    def mount(self, partition_path: str) -> MountOutcome:
        """Mount a partition, letting udisks2 choose where.

        The mount point in the outcome is parsed out of udisksctl's own
        sentence rather than guessed from the label: udisks2 appends `_1` on a
        collision and substitutes characters a path cannot hold, so a guessed
        path is right until two sticks share a label.
        """
        refusal = self.refusal_for(partition_path, "mount")
        if refusal is not None:
            return refusal
        outcome = self._udisks("mount", partition_path, "could not be mounted")
        if outcome.ok:
            match = _MOUNTED_AT.search(outcome.detail or "")
            if match:
                outcome.mountpoint = match.group("path")
                outcome.message = f"Mounted at {outcome.mountpoint}"
            else:
                # Mounted, but we cannot say where. Better than claiming a path.
                outcome.message = "Mounted"
        return outcome

    def unmount(self, partition_path: str) -> MountOutcome:
        refusal = self.refusal_for(partition_path, "unmount")
        if refusal is not None:
            return refusal
        outcome = self._udisks("unmount", partition_path, "could not be unmounted")
        if outcome.ok:
            outcome.message = "Unmounted"
        return outcome

    def unlock(self, partition_path: str, passphrase: str) -> MountOutcome:
        """Unlock a locked LUKS container by feeding its passphrase over stdin.

        `udisksctl unlock` does not read a passphrase from bare stdin without a
        controlling tty, and passing a passphrase in argv exposes it to `ps`.
        `--key-file /dev/stdin` makes `udisksctl` read the bytes piped to its
        standard input without touching the disk or argv.
        """
        refusal = self.refusal_for(partition_path, "unlock")
        if refusal is not None:
            return refusal
        if not passphrase:
            return MountOutcome(
                ok=False,
                message=f"{Path(partition_path).name} could not be unlocked",
                detail="A passphrase is needed to unlock a LUKS container",
            )
        outcome = self._udisks(
            "unlock", partition_path, "could not be unlocked", passphrase=passphrase
        )
        if outcome.ok:
            match = _UNLOCKED_AS.search(outcome.detail or "")
            if match:
                outcome.mountpoint = match.group("path")
                outcome.message = f"Unlocked as {outcome.mountpoint}"
            else:
                outcome.message = "Unlocked"
        return outcome

    def lock(self, partition_path: str) -> MountOutcome:
        """Lock an unlocked LUKS container (whether called on the container or its child)."""
        refusal = self.refusal_for(partition_path, "lock")
        if refusal is not None:
            return refusal
        disk, partition = self._locate(partition_path)
        container = self._luks_container_of(disk, partition) if disk is not None else None
        target_path = container.path if container is not None else partition_path
        outcome = self._udisks("lock", target_path, "could not be locked")
        if outcome.ok:
            outcome.message = f"Locked {Path(target_path).name}"
        return outcome

    def _udisks(
        self,
        verb: str,
        device: str,
        failure: str,
        *,
        passphrase: str | None = None,
    ) -> MountOutcome:
        if shutil.which("udisksctl") is None:
            return MountOutcome(
                ok=False,
                message=f"{Path(device).name} {failure}",
                detail="udisksctl is not installed (apt install udisks2)",
            )
        cmd = ["udisksctl", verb, "-b", device]
        if passphrase is not None:
            cmd.extend(["--key-file", "/dev/stdin"])
        cmd.append("--no-user-interaction")
        try:
            result = subprocess.run(
                cmd,
                input=passphrase,
                capture_output=True,
                text=True,
                timeout=_UDISKS_TIMEOUT,
                check=False,
            )
        except subprocess.TimeoutExpired:
            return MountOutcome(
                ok=False,
                message=f"{Path(device).name} {failure}",
                detail=f"udisksctl {verb} did not finish within {_UDISKS_TIMEOUT:.0f}s",
            )
        except (OSError, subprocess.SubprocessError) as error:
            return MountOutcome(
                ok=False, message=f"{Path(device).name} {failure}", detail=str(error)
            )

        output = (result.stdout or "").strip()
        problem = (result.stderr or "").strip()
        if result.returncode != 0:
            # Unedited: a polkit refusal names the action it denied, and that
            # sentence is the difference between "not a removable device" and
            # "this session is not active".
            return MountOutcome(
                ok=False,
                message=f"{Path(device).name} {failure}",
                detail=problem or output or f"exit {result.returncode}",
            )
        return MountOutcome(ok=True, message="Done", detail=output or None)

    # `--no-user-interaction` is deliberate. Without it udisksctl will try to
    # authenticate interactively, and this is a TUI with no agent attached: the
    # prompt would go nowhere and the call would hang until the timeout. With
    # it, a device that genuinely needs a password fails immediately and says
    # so, which is an answer the screen can show.

    def link_mountpoint(self, mountpoint: str, name: str = "") -> MountOutcome:
        """Make `<mount base>/<name>` point at an already-mounted filesystem.

        This is the "set up a mount point" action, and it is a symlink. See the
        module docstring: udisks2 chooses the real target, and overriding that
        needs the privilege this page does not take.

        An existing symlink at the same name is replaced -- re-plugging the
        same stick lands it at a new `/run/media` path when a sibling took the
        old one, and a stale link is worse than none. A real file or directory
        there is never touched: that is somebody's data, and `~/mnt/backup`
        being a real directory means this is the wrong name, not the wrong
        file.
        """
        source = Path(mountpoint)
        if not mountpoint or not source.is_absolute():
            return MountOutcome(
                ok=False,
                message="A mounted filesystem is needed before it can be linked",
                detail=f"{mountpoint!r} is not an absolute path",
            )
        if not source.is_dir():
            return MountOutcome(
                ok=False,
                message="Nothing is mounted there to link",
                detail=f"{mountpoint} is not a directory",
            )

        # Stripped of whitespace only. Stripping slashes as well would turn
        # `/etc` into `etc` and make the link somewhere the caller did not ask
        # for -- quietly reinterpreting a name is worse than refusing it.
        link_name = (name or source.name).strip()
        if not link_name or "/" in link_name or link_name in {".", ".."}:
            return MountOutcome(
                ok=False,
                message="That link name cannot be used",
                detail=f"{link_name!r} must be a single path component",
            )

        base = self.mount_base
        link = base / link_name
        try:
            base.mkdir(parents=True, exist_ok=True)
            if link.is_symlink():
                link.unlink()
            elif link.exists():
                return MountOutcome(
                    ok=False,
                    message=f"{link} already exists",
                    detail="It is a real file or directory, so it was left alone. Pick another name.",
                )
            os.symlink(source, link)
        except OSError as error:
            return MountOutcome(
                ok=False, message=f"Could not link {link}", detail=str(error)
            )
        return MountOutcome(
            ok=True, message=f"{link} → {source}", mountpoint=str(link)
        )

    def unlink_mountpoint(self, name: str) -> MountOutcome:
        """Remove a symlink `link_mountpoint` made. Only ever a symlink."""
        link_name = (name or "").strip()
        if not link_name or "/" in link_name or link_name in {".", ".."}:
            return MountOutcome(ok=False, message="That link name cannot be used")
        link = self.mount_base / link_name
        if not link.is_symlink():
            return MountOutcome(
                ok=False,
                message=f"{link} is not a link this made",
                detail="Only symlinks are removed here, never a real file or directory.",
            )
        try:
            link.unlink()
        except OSError as error:
            return MountOutcome(ok=False, message=f"Could not remove {link}", detail=str(error))
        return MountOutcome(ok=True, message=f"Removed {link}")

    def links(self) -> list[tuple[str, str]]:
        """The symlinks under the mount base, as (name, where it points).

        A link whose target has gone -- the stick was pulled -- is listed with
        its dangling target rather than hidden, because that is the row whose
        Remove button you want.
        """
        base = self.mount_base
        found: list[tuple[str, str]] = []
        try:
            entries = sorted(base.iterdir())
        except OSError:
            return found
        for entry in entries:
            if entry.is_symlink():
                try:
                    found.append((entry.name, os.readlink(entry)))
                except OSError:
                    found.append((entry.name, ""))
        return found
