#!/usr/bin/env python3
"""Every mounted drive, for waybar's hardware drawer.

Waybar's own `disk` module takes one `path`, so the bar showed the root
filesystem and nothing else -- a second NVMe, an external drive or a separate
/home was invisible. This reads the mount table instead and reports whatever is
actually mounted, so plugging a drive in makes it appear at the next interval
and no config has to name it.

Width is held still on purpose. The pill sits in a drawer beside the CPU,
memory and network readings, and a percentage that takes one column at 8% and
three at 100% moves everything to its right. The bar's font is JetBrains Mono,
so padding to three columns is exact. The set of drives is what changes the
width now, and that changes when you plug something in rather than every
thirty seconds.
"""

from __future__ import annotations

import json
import os
import sys

# Filesystems that live on a device somebody could fill up. tmpfs, proc,
# cgroup, overlay and the rest are either RAM or bookkeeping, and a bar that
# reports /run at 0% is noise.
REAL_FILESYSTEMS = {
    "bcachefs",
    "btrfs",
    "exfat",
    "ext2",
    "ext3",
    "ext4",
    "f2fs",
    "jfs",
    "nilfs2",
    "ntfs",
    "ntfs3",
    "reiserfs",
    "vfat",
    "xfs",
    "zfs",
}

# The EFI partition is real, tiny, and never the thing you are checking. The
# rest are package-manager machinery: a snap is a loop-mounted squashfs per
# application, which would be twenty pills.
SKIP_PREFIXES = ("/boot", "/snap", "/var/snap", "/var/lib/snapd", "/nix/store")

MOUNTS = os.environ.get("WAYBAR_DISKS_MOUNTS", "/proc/mounts")


def unescape(field: str) -> str:
    """/proc/mounts octal-escapes spaces and backslashes in paths."""
    out = []
    i = 0
    while i < len(field):
        if field[i] == "\\" and i + 3 < len(field) and field[i + 1 : i + 4].isdigit():
            out.append(chr(int(field[i + 1 : i + 4], 8)))
            i += 4
        else:
            out.append(field[i])
            i += 1
    return "".join(out)


def read_mounts(path: str = MOUNTS) -> list[tuple[str, str, str]]:
    """(device, mountpoint, fstype) for every filesystem worth showing.

    A btrfs layout mounts one device at several points (@, @home, @snapshots),
    and a bind mount repeats a device too. Both would report identical numbers,
    so the first mount of a device wins and the rest are dropped.
    """
    seen: set[str] = set()
    found: list[tuple[str, str, str]] = []
    try:
        with open(path, "r", encoding="utf-8") as handle:
            lines = handle.read().splitlines()
    except OSError:
        return []

    for line in lines:
        fields = line.split()
        if len(fields) < 3:
            continue
        device, mountpoint, fstype = (unescape(f) for f in fields[:3])
        if fstype not in REAL_FILESYSTEMS or not device.startswith("/dev/"):
            continue
        if any(mountpoint == p or mountpoint.startswith(p + "/") for p in SKIP_PREFIXES):
            continue
        if device in seen:
            continue
        seen.add(device)
        found.append((device, mountpoint, fstype))

    # Root first, then by mountpoint, so the order is the same on every machine
    # and does not depend on what the kernel happens to list first.
    found.sort(key=lambda row: (row[1] != "/", row[1]))
    return found


def label_for(mountpoint: str) -> str:
    """What to call this drive on a bar with no room for a full path."""
    if mountpoint == "/":
        return "/"
    return os.path.basename(mountpoint.rstrip("/")) or mountpoint


def human(size: float) -> str:
    for unit in ("B", "K", "M", "G", "T"):
        if size < 1024 or unit == "T":
            return f"{size:.0f}{unit}" if unit in ("B", "K") else f"{size:.1f}{unit}"
        size /= 1024
    return f"{size:.1f}T"


def usage(mountpoint: str) -> tuple[int, int, int] | None:
    """(percent used, used bytes, total bytes), or None if it went away.

    A drive can be unplugged between reading the mount table and asking about
    it, and statvfs on a dead mount blocks or raises; either way the answer is
    to leave it out rather than to report zero.
    """
    try:
        stat = os.statvfs(mountpoint)
    except OSError:
        return None
    total = stat.f_blocks * stat.f_frsize
    if total <= 0:
        return None
    # Matching df: capacity is what a non-root user can reach, so the reserve
    # counts as used. f_bfree instead of f_bavail reads 5% emptier than df on
    # a default ext4 and makes people think they have room they do not.
    free = stat.f_bavail * stat.f_frsize
    used = total - stat.f_bfree * stat.f_frsize
    capacity = used + free
    percent = int(round(100 * used / capacity)) if capacity > 0 else 0
    return percent, used, total


def css_class(worst: int) -> str:
    """Matching memory's thresholds, and deliberately not blinking: a full
    disk is not the emergency a pegged CPU is."""
    if worst >= 90:
        return "critical"
    if worst >= 75:
        return "warning"
    return "normal"


def format_entry(label: str, percent: int) -> str:
    """One drive, three columns for the number, whatever the number is."""
    return f"{label} {percent:>3}%"


def main() -> int:
    drives = []
    for device, mountpoint, fstype in read_mounts():
        measured = usage(mountpoint)
        if measured is None:
            continue
        percent, used, total = measured
        drives.append((label_for(mountpoint), mountpoint, device, fstype, percent, used, total))

    if not drives:
        # Not an error: a live CD or a container has no such filesystem. Say so
        # rather than printing an empty pill, which reads as a broken script.
        print(json.dumps({"text": "󰋊  no drives", "tooltip": "No mounted drives to report", "class": "normal"}))
        return 0

    text = "󰋊  " + "  ".join(format_entry(label, pct) for label, _, _, _, pct, _, _ in drives)

    worst = max(pct for _, _, _, _, pct, _, _ in drives)

    lines = ["<b>Drives</b>"]
    for label, mountpoint, device, fstype, percent, used, total in drives:
        lines.append(
            f"• <b>{mountpoint}</b> ({device}, {fstype})\n"
            f"    {human(used)} / {human(total)} — {percent}% used"
        )
    lines.append("\n<i>Right-click: System Diagnostics</i>")

    print(
        json.dumps(
            {
                "text": text,
                "tooltip": "\n".join(lines),
                "class": css_class(worst),
                "percentage": worst,
            }
        )
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
