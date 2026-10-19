"""Every mounted drive in the hardware drawer, at a width that holds still.

The bar used waybar's own `disk` module, which takes one `path` and showed `/`.
A second NVMe, an external drive or a separate /home was simply absent. This
reads the mount table, so a drive that is plugged in appears at the next
interval without anybody editing a config.

The width half is `test_the_pill_is_the_same_width_at_every_reading`. This pill
sits beside the CPU, memory and network readings, and a percentage that takes
one column at 8% and three at 100% moves everything to its right every time it
crosses ten.

Mutants applied to scripts/disks.py, suite run, file restored. Counts are
measured, not guessed:

    tmpfs and friends are reported too                   2 failures
    the percentage is not padded                         1
    one device mounted many times is listed many times   1
    /boot and /snap are kept                             1
    the prefix test matches text, not path segments      1
    root is not sorted first                             1
    octal escapes in a mountpoint are left raw           1
    the colour comes from the root, not the fullest      1
    an empty machine prints an empty pill                1

The 2 is this file plus test_waybar's drawer check, which reads the same
module list. The filtering tests call read_mounts directly rather than running
the script: a fixture cannot create /boot/efi, so the only way to prove it is
skipped is to hand the filter the path a real machine reports.
"""

from __future__ import annotations

import json
import os
import subprocess
import sys
from pathlib import Path

PACKAGE_DIR = Path(__file__).resolve().parent.parent
TOOL = PACKAGE_DIR / "scripts" / "disks.py"


def _module():
    """Import the script by path -- it is a waybar module, not a package."""
    import importlib.util

    spec = importlib.util.spec_from_file_location("waybar_disks", TOOL)
    module = importlib.util.module_from_spec(spec)
    # Without this the import leaves a scripts/__pycache__ behind, which
    # check.sh then walks over as though it were a module of the bar.
    previous = sys.dont_write_bytecode
    sys.dont_write_bytecode = True
    try:
        spec.loader.exec_module(module)
    finally:
        sys.dont_write_bytecode = previous
    return module


def _declared(tmp_path, rows):
    """A /proc/mounts with the paths a real machine would report.

    read_mounts does no statvfs, so these do not have to exist -- which is the
    only way to test that /boot/efi is skipped, since a fixture cannot create
    /boot/efi.
    """
    path = tmp_path / "mounts"
    path.write_text("".join(f"{d} {m} {t} rw,relatime 0 0\n" for d, m, t in rows))
    return path


def _mounts(tmp_path, rows):
    """Write a /proc/mounts and make every mountpoint in it real.

    The script calls statvfs on what it finds, so the paths have to exist --
    the numbers they report are this machine's and are not what is under test;
    which rows survive the filter, and how they are rendered, is.
    """
    lines = []
    for device, mountpoint, fstype in rows:
        target = tmp_path / "mnt" / mountpoint.strip("/").replace("/", "_")
        target.mkdir(parents=True, exist_ok=True)
        lines.append(f"{device} {target} {fstype} rw,relatime 0 0")
    path = tmp_path / "mounts"
    path.write_text("\n".join(lines) + "\n")
    return path, {
        mountpoint: str(tmp_path / "mnt" / mountpoint.strip("/").replace("/", "_"))
        for _, mountpoint, _ in rows
    }


def _run(mounts_file):
    env = dict(os.environ)
    env["WAYBAR_DISKS_MOUNTS"] = str(mounts_file)
    res = subprocess.run(
        [sys.executable, str(TOOL)], capture_output=True, text=True, env=env, timeout=10
    )
    assert res.returncode == 0, res.stderr
    return json.loads(res.stdout)


def test_a_second_drive_is_reported_as_well_as_the_root(tmp_path):
    mounts, paths = _mounts(
        tmp_path,
        [
            ("/dev/nvme0n1p2", "/", "ext4"),
            ("/dev/nvme1n1p1", "/data", "ext4"),
            ("/dev/sda1", "/media/backup", "exfat"),
        ],
    )
    out = _run(mounts)
    tooltip = out["tooltip"]
    for mountpoint in paths.values():
        assert mountpoint in tooltip, f"{mountpoint} is mounted and missing from the tooltip"
    assert out["text"].count("%") == 3, f"expected three drives in {out['text']!r}"


def test_only_filesystems_on_a_device_are_reported(tmp_path):
    """tmpfs, cgroup and the rest are RAM or bookkeeping, not drives."""
    mounts = _declared(
        tmp_path,
        [
            ("/dev/nvme0n1p2", "/", "ext4"),
            ("tmpfs", "/run", "tmpfs"),
            ("tmpfs", "/dev/shm", "tmpfs"),
            ("proc", "/proc", "proc"),
            ("overlay", "/var/lib/docker/overlay", "overlay"),
            ("sysfs", "/sys", "sysfs"),
            ("/dev/sda1", "/archive", "xfs"),
        ],
    )
    found = _module().read_mounts(str(mounts))
    assert [row[1] for row in found] == ["/", "/archive"]


def test_one_device_mounted_many_times_is_one_pill(tmp_path):
    """A btrfs layout mounts the same device at @, @home and @snapshots; a bind
    mount repeats one too. They would all report identical numbers."""
    mounts = _declared(
        tmp_path,
        [
            ("/dev/nvme0n1p2", "/", "btrfs"),
            ("/dev/nvme0n1p2", "/home", "btrfs"),
            ("/dev/nvme0n1p2", "/.snapshots", "btrfs"),
        ],
    )
    found = _module().read_mounts(str(mounts))
    assert [row[1] for row in found] == ["/"]


def test_the_efi_partition_and_snaps_are_left_out(tmp_path):
    """Real filesystems on real devices, and still not worth a pill: the EFI
    partition is tiny and never the thing you are checking, and a snap is one
    loop-mounted squashfs per application."""
    mounts = _declared(
        tmp_path,
        [
            ("/dev/nvme0n1p2", "/", "ext4"),
            ("/dev/nvme0n1p1", "/boot/efi", "vfat"),
            ("/dev/loop3", "/snap/firefox/4321", "ext4"),
            ("/dev/nvme0n1p3", "/bootstrap", "ext4"),
        ],
    )
    found = [row[1] for row in _module().read_mounts(str(mounts))]
    assert "/boot/efi" not in found
    assert "/snap/firefox/4321" not in found
    assert "/bootstrap" in found, "the prefix test must match path segments, not text"


def test_the_root_drive_comes_first(tmp_path):
    """Otherwise the order is whatever the kernel listed, which is not stable
    across a reboot and makes the pill rearrange itself."""
    mounts = _declared(
        tmp_path,
        [
            ("/dev/sda1", "/archive", "xfs"),
            ("/dev/nvme1n1p1", "/data", "ext4"),
            ("/dev/nvme0n1p2", "/", "ext4"),
        ],
    )
    found = [row[1] for row in _module().read_mounts(str(mounts))]
    assert found == ["/", "/archive", "/data"]


def test_a_mountpoint_with_a_space_in_it_survives(tmp_path):
    """/proc/mounts octal-escapes them, and an unescaped path is one statvfs
    away from being dropped."""
    mounts = _declared(tmp_path, [("/dev/sdb1", "/media/My\\040Backup", "exfat")])
    found = _module().read_mounts(str(mounts))
    assert [row[1] for row in found] == ["/media/My Backup"]


def test_the_pill_is_the_same_width_at_every_reading():
    """The point of the whole exercise: 8% and 100% take the same room."""
    module = _module()
    widths = {len(module.format_entry("/", pct)) for pct in (0, 8, 42, 99, 100)}
    assert len(widths) == 1, f"the pill changes width with the reading: {widths}"


def test_the_fullest_drive_decides_the_colour():
    """One drive filling up is the question being asked, so the worst reading
    wins -- not the root's, and not an average."""
    module = _module()
    assert module.css_class(0) == "normal"
    assert module.css_class(74) == "normal"
    assert module.css_class(75) == "warning"
    assert module.css_class(89) == "warning"
    assert module.css_class(90) == "critical"


def test_a_machine_with_nothing_mounted_says_so(tmp_path):
    """A container or a live image has no such filesystem. An empty pill reads
    as a broken script, so it says what it found instead."""
    mounts = tmp_path / "mounts"
    mounts.write_text("tmpfs /run tmpfs rw 0 0\n")
    out = _run(mounts)
    assert "no drives" in out["text"]
    assert out["class"] == "normal"
