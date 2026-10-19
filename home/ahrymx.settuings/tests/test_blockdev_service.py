"""BlockDeviceService: the drive list, the removable split, and the four actions.

The enumeration half runs against captured `lsblk --json` output, including the
real shapes the host this was written on actually produces: the trailing-space
padding on `model`, empty `mountpoints` lists, and a `[SWAP]` entry that is not
a path.

Every action is driven through a patched `subprocess.run` **and** a patched
`shutil.which`, because the service asks `which` first -- the lesson
`test_storage_service.py` records. None of these paths could be run for real
where this was written: that container has no udisks2, no udev and no seat. So
what is checked here is the contract rather than the effect: that a refusal is
reported with udisks2' own words, that nothing invents a mount point it was not
told, and that a privileged action is never attempted.

Three rules this file exists to defend:

* **The system this is running from is not actionable.** `/`, the paths it
  needs, and every filesystem on the disk carrying them: no mount, no unmount,
  and no `udisksctl` call built for them at all. The refusal lives here rather
  than only in the greyed button, because a disabled button is a courtesy and
  this is a promise -- see `refusal_for`.
* **A mount point is parsed, never guessed.** udisks2 appends `_1` on a label
  collision, so a path built from the label is right until two sticks share
  one. A mount whose sentence cannot be read says "Mounted" and leaves
  `mountpoint` None rather than reporting somewhere nothing is.
* **`link_mountpoint` only ever writes a symlink.** A real file or directory in
  the way is left alone and reported, because `~/mnt/backup` already being a
  directory means this is the wrong name, not the wrong file.

Mutants applied, suite run, files restored. Counts measured, not guessed:

    _DISK_TYPES widened to include loop                        3 failures
    `removable` reduced to `rm` alone                          2
    a non-zero udisksctl exit treated as success               2
    stderr summarised instead of kept verbatim                 2
    _clean stops stripping, so a padded model keeps its spaces 1
    _mountpoints_of drops the singular `mountpoint` spelling   1
    the _MOUNTED_AT regex keeps udisksctl's trailing period    1
    real_mountpoints stops filtering `[SWAP]`                  1
    link_mountpoint overwrites a real directory                1
    a link name is slash-stripped instead of refused           1
    units_of offers a partitioned disk's own node too          1
    mount() guesses /run/media/$USER/<label> when unparsable   1
    --no-user-interaction dropped from the udisksctl call      1
    set_mount_base accepts a relative path                     1
    the which() guard on udisksctl dropped                     1
    the read reason no longer outranks the action reason       1

Run against this file and `test_models.py` together, since the removable split
and the swap filter live in the model.

The guard on the running system, and LUKS, measured separately against this
file and `test_ui_block_devices.py` together -- the service refuses and the
buttons grey out from one answer, so a mutant has to be measured against both:

    _locate never finds anything, so nothing is ever refused    7 failures
    the mountpoint-level guard removed                          3
    unmount stops asking for a refusal                          3
    the reason is never shown beside the dead button            3
    the disk-level guard removed entirely                       2
    carries_root asks the disk and not its partitions           2
    mount stops asking for a refusal                            2
    the Unmount button ignores the refusal                      2
    PROTECTED_MOUNTPOINTS narrowed to `/` alone                 1
    the Mount button ignores the refusal                        1
    every LUKS container counts as locked                       1
    has_children never recorded, so unlocked reads as locked    1
    the stale note is not cleared when the selection moves       1

The last one measured 0 until it had a test, and it is the one worth keeping a
note about: two correct rules produced a wrong page between them. An action's
message is kept across the rebuild that follows the action (so the rebuild does
not wipe it), and the refusal for a protected row is shown in that same place.
Press anything, then select `/`, and the stale message sat exactly where "this
is your system disk" needed to be. The fix is that moving the selection forgets
the note -- a note is about a drive, not about the page.

Two of those were real defects, found by the assertion rather than by the
mutant -- the test was written, failed, and the code was wrong:

* **the read reason no longer outranks the action reason.** With neither tool
  installed the page reported "install udisks2" when the actual problem was
  that nothing could be enumerated at all, sending you after the wrong
  package. The comment in `_load_state` had said the right thing and the
  condition under it did the opposite.
* **a link name is slash-stripped instead of refused.** `strip("/")` turned a
  link name of `/abs` into `abs`, quietly making a link somewhere the caller
  never asked for. A name is one path component or it is refused; it is never
  reinterpreted.

`--no-user-interaction dropped` measures 1 and stays at 1 deliberately: the
flag's real consequence is a TUI hanging on an authentication prompt that has
nowhere to draw, which no unit test can observe. The assertion is that the flag
is in the argv, which is the most a test can say about it.
"""

from __future__ import annotations

import os
import subprocess
from pathlib import Path

import pytest

from settuings.core import settings_file
from settuings.services import blockdev as blockdev_module
from settuings.services.blockdev import (
    DEFAULT_MOUNT_BASE,
    MOUNT_BASE_KEY,
    BlockDeviceService,
    parse_lsblk,
)
from settuings.ui.views.drives import units_of

# Three NVMe disks as the host really reports them, plus a USB stick that
# reports rm=false and hotplug=true -- which is the case the removable test
# exists for, and is what most USB SSDs actually do.
REAL_SHAPE = """
{
   "blockdevices": [
      {"name":"nvme0n1","path":"/dev/nvme0n1","type":"disk","size":1000204886016,
       "fstype":null,"label":null,"uuid":null,"mountpoints":[],"rm":false,"ro":false,
       "hotplug":false,"tran":"nvme","model":"Samsung SSD 980 1TB                     ",
       "vendor":null,
       "children":[
          {"name":"nvme0n1p1","path":"/dev/nvme0n1p1","type":"part","size":1073741824,
           "fstype":"vfat","label":"EFI","uuid":"1234-ABCD","mountpoints":["/boot/efi"],
           "rm":false,"ro":false,"hotplug":false,"tran":"nvme","model":null,"vendor":null},
          {"name":"nvme0n1p2","path":"/dev/nvme0n1p2","type":"part","size":17179869184,
           "fstype":"swap","label":null,"uuid":"beef","mountpoints":["[SWAP]"],
           "rm":false,"ro":false,"hotplug":false,"tran":"nvme","model":null,"vendor":null},
          {"name":"nvme0n1p3","path":"/dev/nvme0n1p3","type":"part","size":981949190144,
           "fstype":"ext4","label":"root","uuid":"cafe","mountpoints":["/"],
           "rm":false,"ro":false,"hotplug":false,"tran":"nvme","model":null,"vendor":null}
       ]},
      {"name":"sdb","path":"/dev/sdb","type":"disk","size":15728640000,
       "fstype":null,"label":null,"uuid":null,"mountpoints":[],"rm":false,"ro":false,
       "hotplug":true,"tran":"usb","model":"SanDisk Ultra       ","vendor":"SanDisk ",
       "children":[
          {"name":"sdb1","path":"/dev/sdb1","type":"part","size":15727591424,
           "fstype":"vfat","label":"BACKUP","uuid":"5566-7788","mountpoints":[null],
           "rm":false,"ro":false,"hotplug":true,"tran":"usb","model":null,"vendor":null}
       ]},
      {"name":"loop0","path":"/dev/loop0","type":"loop","size":12345,
       "mountpoints":["/snap/core/1"],"rm":false,"ro":true,"hotplug":false}
   ]
}
"""


# A stick that is mounted, which REAL_SHAPE deliberately has not got: the
# captured host had nothing removable attached. Needed because the only mounted
# rows in REAL_SHAPE are the system's own, and those are exactly the rows the
# page now refuses to act on -- so "Unmount is offered for a mounted drive"
# cannot be asserted against it at all.
MOUNTED_STICK = """
{
   "blockdevices": [
      {"name":"sdb","path":"/dev/sdb","type":"disk","size":15728640000,
       "fstype":null,"mountpoints":[],"rm":true,"ro":false,"hotplug":true,"tran":"usb",
       "model":"SanDisk Ultra","vendor":"SanDisk",
       "children":[
          {"name":"sdb1","path":"/dev/sdb1","type":"part","size":15727591424,
           "fstype":"vfat","label":"BACKUP","uuid":"5566-7788",
           "mountpoints":["/run/media/ahrymx/BACKUP"],
           "rm":true,"ro":false,"hotplug":true,"tran":"usb"}
       ]}
   ]
}
"""

# `/` inside a LUKS container on an LVM volume, which is what a stock encrypted
# Debian install looks like. The point is that `carries_root` has to see through
# two levels of nesting: nothing on nvme0n1 is itself mounted at `/`, and the
# partition that holds the system reports `crypto_LUKS`, not a filesystem.
ROOT_INSIDE_LUKS = """
{
   "blockdevices": [
      {"name":"nvme0n1","path":"/dev/nvme0n1","type":"disk","size":512110190592,
       "fstype":null,"mountpoints":[],"rm":false,"ro":false,"hotplug":false,"tran":"nvme",
       "model":"WDC PC SN730","vendor":null,
       "children":[
          {"name":"nvme0n1p1","path":"/dev/nvme0n1p1","type":"part","size":536870912,
           "fstype":"vfat","label":"EFI","mountpoints":["/boot/efi"],
           "rm":false,"ro":false,"hotplug":false},
          {"name":"nvme0n1p2","path":"/dev/nvme0n1p2","type":"part","size":511573319680,
           "fstype":"crypto_LUKS","label":null,"uuid":"luks-uuid","mountpoints":[null],
           "rm":false,"ro":false,"hotplug":false,
           "children":[
              {"name":"vg-root","path":"/dev/mapper/vg-root","type":"lvm","size":500000000000,
               "fstype":"ext4","label":"root","mountpoints":["/"],
               "rm":false,"ro":false,"hotplug":false}
           ]}
       ]},
      {"name":"sdb","path":"/dev/sdb","type":"disk","size":64000000000,
       "fstype":null,"mountpoints":[],"rm":true,"ro":false,"hotplug":true,"tran":"usb",
       "model":"Samsung BAR","vendor":"Samsung",
       "children":[
          {"name":"sdb1","path":"/dev/sdb1","type":"part","size":63999000000,
           "fstype":"crypto_LUKS","label":null,"uuid":"stick-luks","mountpoints":[null],
           "rm":true,"ro":false,"hotplug":true}
       ]}
   ]
}
"""


class Result:
    def __init__(self, returncode=0, stdout="", stderr=""):
        self.returncode, self.stdout, self.stderr = returncode, stdout, stderr


@pytest.fixture
def settings_in_tmp(tmp_path, monkeypatch):
    """settuings' own settings file, pointed somewhere harmless."""
    monkeypatch.setattr(settings_file, "SETTINGS_PATH", tmp_path / "settings.json")
    return tmp_path


@pytest.fixture
def service(monkeypatch, settings_in_tmp):
    """A service reading REAL_SHAPE, with both tools present."""
    monkeypatch.setattr(blockdev_module.shutil, "which", lambda tool: f"/usr/bin/{tool}")
    monkeypatch.setattr(
        blockdev_module.subprocess, "run", lambda *a, **k: Result(stdout=REAL_SHAPE)
    )
    return BlockDeviceService()


# -- the list ---------------------------------------------------------------


def test_loop_devices_are_not_drives():
    """A machine with snaps has a dozen, and Unmount on one breaks a program."""
    disks = parse_lsblk(REAL_SHAPE)
    assert [d.node for d in disks] == ["nvme0n1", "sdb"]


def test_a_usb_stick_reporting_rm_false_is_still_removable():
    """RM is not set on most USB storage. HOTPLUG and TRAN are why."""
    disks = {d.node: d for d in parse_lsblk(REAL_SHAPE)}
    stick = disks["sdb"]

    assert stick.rm is False
    assert stick.removable is True
    assert stick.kind == "USB"
    assert disks["nvme0n1"].removable is False
    assert disks["nvme0n1"].kind == "NVMe"


def test_the_split_is_removable_against_everything_else(service):
    state = service.get_state()
    assert [d.node for d in state.removable] == ["sdb"]
    assert [d.node for d in state.fixed] == ["nvme0n1"]


def test_a_padded_model_is_stripped_and_an_empty_one_is_none():
    """lsblk pads `model` to the width of the SCSI inquiry field."""
    disks = {d.node: d for d in parse_lsblk(REAL_SHAPE)}
    assert disks["sdb"].model == "SanDisk Ultra"
    assert disks["sdb"].vendor == "SanDisk"
    assert disks["nvme0n1"].vendor is None


def test_swap_is_not_offered_as_something_to_mount():
    """`[SWAP]` is not a path, and Mount on a swap partition cannot succeed."""
    disks = {d.node: d for d in parse_lsblk(REAL_SHAPE)}
    root = disks["nvme0n1"]
    swap = next(p for p in root.partitions if p.node == "nvme0n1p2")

    assert swap.is_swap is True
    assert swap.real_mountpoints == []
    assert swap.is_mounted is False
    assert "nvme0n1p2" not in [p.node for p in root.mountable_partitions]


def test_both_spellings_of_the_mountpoints_column_are_read():
    """lsblk gained plural `mountpoints` in 2.37 and kept the singular."""
    plural = parse_lsblk(
        '{"blockdevices":[{"name":"sda","path":"/dev/sda","type":"disk",'
        '"mountpoints":["/mnt/a","/mnt/b"]}]}'
    )
    singular = parse_lsblk(
        '{"blockdevices":[{"name":"sda","path":"/dev/sda","type":"disk",'
        '"mountpoint":"/mnt/a"}]}'
    )
    assert plural[0].mountpoints == ["/mnt/a", "/mnt/b"]
    assert singular[0].mountpoints == ["/mnt/a"]
    # `[null]` is what some versions report for an unmounted device.
    assert parse_lsblk(REAL_SHAPE)[1].partitions[0].mountpoints == []


def test_a_nested_child_is_flattened_beside_its_holder():
    """A LUKS container's inner filesystem must not be lost one level down."""
    disks = parse_lsblk(
        '{"blockdevices":[{"name":"sdc","path":"/dev/sdc","type":"disk","hotplug":true,'
        '"children":[{"name":"sdc1","path":"/dev/sdc1","type":"part","fstype":"crypto_LUKS",'
        '"children":[{"name":"dm-0","path":"/dev/mapper/vault","type":"crypt",'
        '"fstype":"ext4","mountpoints":["/vault"]}]}]}]}'
    )
    assert [p.node for p in disks[0].partitions] == ["sdc1", "dm-0"]
    inner = disks[0].partitions[1]
    assert inner.path == "/dev/mapper/vault"
    assert inner.is_mounted is True


def test_unparsable_lsblk_output_is_empty_not_an_exception():
    assert parse_lsblk("not json") == []
    assert parse_lsblk("") == []
    assert parse_lsblk("[]") == []
    assert parse_lsblk('{"blockdevices":null}') == []


def test_a_missing_lsblk_is_a_named_reason(monkeypatch, settings_in_tmp):
    monkeypatch.setattr(blockdev_module.shutil, "which", lambda tool: None)
    state = BlockDeviceService().get_state()

    assert state.disks == []
    assert "util-linux" in state.action_unavailable_reason


def test_a_missing_udisksctl_leaves_the_list_and_names_the_gap(monkeypatch, settings_in_tmp):
    """The list is the free half. It must never go blank for want of udisks2."""
    monkeypatch.setattr(
        blockdev_module.shutil,
        "which",
        lambda tool: None if tool == "udisksctl" else f"/usr/bin/{tool}",
    )
    monkeypatch.setattr(
        blockdev_module.subprocess, "run", lambda *a, **k: Result(stdout=REAL_SHAPE)
    )
    state = BlockDeviceService().get_state()

    assert [d.node for d in state.disks] == ["nvme0n1", "sdb"]
    assert state.action_source is None
    assert "udisks2" in state.action_unavailable_reason


def test_udisks2_present_is_reported_as_the_action_source(service):
    state = service.get_state()
    assert state.action_source == "udisks2"
    assert state.action_unavailable_reason is None


# -- what a row is ----------------------------------------------------------


def test_a_partitioned_disk_contributes_its_partitions_not_itself():
    """Mount on the whole-disk node of a partitioned drive fails every time."""
    disks = {d.node: d for d in parse_lsblk(REAL_SHAPE)}
    rows = units_of(disks["nvme0n1"])
    assert [u.path for u in rows] == ["/dev/nvme0n1p1", "/dev/nvme0n1p3"]


def test_a_whole_disk_filesystem_is_its_own_row():
    """How plenty of USB sticks and every optical disc are formatted."""
    disks = parse_lsblk(
        '{"blockdevices":[{"name":"sdd","path":"/dev/sdd","type":"disk","rm":true,'
        '"fstype":"vfat","label":"STICK","size":4096,"mountpoints":[]}]}'
    )
    (row,) = units_of(disks[0])
    assert row.partition is None
    assert row.path == "/dev/sdd"
    assert row.is_mounted is False


def test_an_unformatted_stick_is_still_listed():
    """You want to see it before you go and format it."""
    disks = parse_lsblk(
        '{"blockdevices":[{"name":"sde","path":"/dev/sde","type":"disk","rm":true,'
        '"size":4096,"mountpoints":[]}]}'
    )
    (row,) = units_of(disks[0])
    assert row.fstype is None


# -- what the page refuses to touch -----------------------------------------
#
# The ask was "the / drive and partitions cannot be unmounted or attempted".
# Refusal lives in the service, not only in the greyed button, so these are
# asserted on the service: a disabled button is a courtesy, and the thing that
# has to hold is that no udisksctl call is ever built for these devices.


def _no_action_service(monkeypatch, shape):
    """A service over `shape` that records every subprocess it runs."""
    calls = []

    def fake_run(cmd, **kwargs):
        calls.append(cmd)
        return Result(stdout=shape if cmd[:1] == ["lsblk"] else "")

    monkeypatch.setattr(blockdev_module.shutil, "which", lambda tool: f"/usr/bin/{tool}")
    monkeypatch.setattr(blockdev_module.subprocess, "run", fake_run)
    return BlockDeviceService(), calls


def test_the_root_filesystem_cannot_be_unmounted(monkeypatch, settings_in_tmp):
    service, calls = _no_action_service(monkeypatch, REAL_SHAPE)
    outcome = service.unmount("/dev/nvme0n1p3")

    assert outcome.ok is False
    assert "cannot be mounted or unmounted" in outcome.message
    # Named by its mount point, not by its disk: both reasons are true of this
    # row and the more specific one wins, because "mounted at /" is the fact
    # that makes the refusal obvious rather than merely correct.
    assert "mounted at /" in (outcome.detail or "")
    # The whole point: not refused by udisksctl, refused before it is called.
    assert [call for call in calls if call[:1] == ["udisksctl"]] == []


def test_every_partition_on_the_system_disk_is_refused(monkeypatch, settings_in_tmp):
    """`/boot/efi` is on the same drive as `/`, and is the same mistake."""
    service, calls = _no_action_service(monkeypatch, REAL_SHAPE)

    for path in ("/dev/nvme0n1p1", "/dev/nvme0n1p3", "/dev/nvme0n1"):
        assert service.unmount(path).ok is False, path
        assert service.mount(path).ok is False, path
    assert [call for call in calls if call[:1] == ["udisksctl"]] == []


def test_a_removable_drive_is_not_refused(monkeypatch, settings_in_tmp):
    """The guard has to be narrow, or it is just a broken page."""
    service, calls = _no_action_service(monkeypatch, REAL_SHAPE)

    assert service.refusal_for("/dev/sdb1", "mount") is None
    service.mount("/dev/sdb1")
    assert [call[:2] for call in calls if call[:1] == ["udisksctl"]] == [
        ["udisksctl", "mount"]
    ]


def test_root_is_found_through_lvm_inside_luks(monkeypatch, settings_in_tmp):
    """Nothing on the system disk is mounted at `/` -- its grandchild is.

    A stock encrypted Debian install: GPT partition, LUKS container, LVM
    volume, and only the volume carries `/`. A guard that asked the partitions
    alone would offer Unmount on the container holding the running system.
    """
    service, calls = _no_action_service(monkeypatch, ROOT_INSIDE_LUKS)

    assert service.unmount("/dev/mapper/vg-root").ok is False
    assert service.unmount("/dev/nvme0n1p2").ok is False
    assert service.unmount("/dev/nvme0n1p1").ok is False
    assert [call for call in calls if call[:1] == ["udisksctl"]] == []
    # And the stick on the same machine is still actionable.
    assert service.refusal_for("/dev/sdb1", "unmount") is None


def test_an_unknown_path_is_not_refused(monkeypatch, settings_in_tmp):
    """A selection can name a drive that has just been pulled out.

    Inventing a refusal for a path the page cannot find would report "this is
    your system disk" about a stick that is already in somebody's pocket.
    """
    service, _calls = _no_action_service(monkeypatch, REAL_SHAPE)
    assert service.refusal_for("/dev/sdz9", "unmount") is None


# -- LUKS -------------------------------------------------------------------


def test_a_locked_luks_container_refuses_mount_and_says_how_to_unlock(
    monkeypatch, settings_in_tmp
):
    """crypto_LUKS is a container, and `udisksctl mount` on it cannot work.

    It has an `fstype`, so it is a row like any other and `lsblk` gives no
    hint that mounting it is impossible. The only thing that distinguishes a
    locked container from an unlocked one is whether anything is nested under
    it, which is why `has_children` is carried through the flatten.
    """
    service, calls = _no_action_service(monkeypatch, ROOT_INSIDE_LUKS)
    outcome = service.mount("/dev/sdb1")

    assert outcome.ok is False
    assert "locked LUKS container" in outcome.message
    assert "udisksctl unlock -b /dev/sdb1" in (outcome.detail or "")
    assert [call for call in calls if call[:1] == ["udisksctl"]] == []


def test_an_unlocked_container_s_filesystem_is_ordinary(monkeypatch, settings_in_tmp):
    """Unlock it by hand and the page needs no special case for it.

    The mapper device appears as its own row with a real filesystem on it, and
    mounts like anything else -- which is why unlocking is the only piece
    missing, not a whole separate feature.
    """
    shape = ROOT_INSIDE_LUKS.replace(
        '''{"name":"sdb1","path":"/dev/sdb1","type":"part","size":63999000000,
           "fstype":"crypto_LUKS","label":null,"uuid":"stick-luks","mountpoints":[null],
           "rm":true,"ro":false,"hotplug":true}''',
        '''{"name":"sdb1","path":"/dev/sdb1","type":"part","size":63999000000,
           "fstype":"crypto_LUKS","label":null,"uuid":"stick-luks","mountpoints":[null],
           "rm":true,"ro":false,"hotplug":true,
           "children":[
              {"name":"luks-stick","path":"/dev/mapper/luks-stick","type":"crypt",
               "size":63900000000,"fstype":"ext4","label":"VAULT","mountpoints":[null],
               "rm":true,"ro":false,"hotplug":true}
           ]}''',
    )
    service, calls = _no_action_service(monkeypatch, shape)

    # The container itself: unlocked now, so no longer refused for being locked.
    assert service.refusal_for("/dev/sdb1", "mount") is None
    assert service.refusal_for("/dev/sdb1", "unlock") is not None
    # And the filesystem inside it is a row of its own that mounts normally.
    assert service.refusal_for("/dev/mapper/luks-stick", "mount") is None
    service.mount("/dev/mapper/luks-stick")
    assert [call[:2] for call in calls if call[:1] == ["udisksctl"]] == [
        ["udisksctl", "mount"]
    ]


def test_unlock_pipes_passphrase_over_stdin_and_reports_cleartext_node(
    monkeypatch, settings_in_tmp
):
    """Passphrase goes to `--key-file /dev/stdin`, never argv and never disk."""
    calls: list[tuple[list[str], str | None]] = []

    def fake_run(cmd, **kwargs):
        calls.append((cmd, kwargs.get("input")))
        if cmd[:1] == ["lsblk"]:
            return Result(stdout=ROOT_INSIDE_LUKS)
        return Result(stdout="Unlocked /dev/sdb1 as /dev/dm-0.\n")

    monkeypatch.setattr(blockdev_module.shutil, "which", lambda tool: f"/usr/bin/{tool}")
    monkeypatch.setattr(blockdev_module.subprocess, "run", fake_run)
    outcome = BlockDeviceService().unlock("/dev/sdb1", "correct-horse-battery-staple")

    assert outcome.ok is True
    assert outcome.mountpoint == "/dev/dm-0"
    assert outcome.message == "Unlocked as /dev/dm-0"
    udisks = [(cmd, stdin) for cmd, stdin in calls if cmd[:1] == ["udisksctl"]]
    assert len(udisks) == 1
    cmd, stdin = udisks[0]
    assert cmd == [
        "udisksctl",
        "unlock",
        "-b",
        "/dev/sdb1",
        "--key-file",
        "/dev/stdin",
        "--no-user-interaction",
    ]
    assert stdin == "correct-horse-battery-staple"
    assert all("correct-horse-battery-staple" not in arg for arg in cmd)


def test_unlock_refuses_non_luks_system_disk_and_empty_passphrase(
    monkeypatch, settings_in_tmp
):
    service, calls = _no_action_service(monkeypatch, ROOT_INSIDE_LUKS)

    # Empty passphrase on a locked LUKS stick is refused before udisksctl runs.
    empty = service.unlock("/dev/sdb1", "")
    assert empty.ok is False
    assert "passphrase" in (empty.detail or "").lower()

    # System disk LUKS container is refused.
    sys_luks = service.unlock("/dev/nvme0n1p2", "secret")
    assert sys_luks.ok is False
    assert "cannot be mounted or unmounted" in sys_luks.message

    # Ordinary vfat partition on the system disk or removable stick is refused.
    plain_service, plain_calls = _no_action_service(monkeypatch, REAL_SHAPE)
    not_luks = plain_service.unlock("/dev/sdb1", "secret")
    assert not_luks.ok is False
    assert "not a LUKS container" in not_luks.message

    assert [c for c in calls if c[:1] == ["udisksctl"]] == []
    assert [c for c in plain_calls if c[:1] == ["udisksctl"]] == []


def test_lock_locks_unlocked_luks_container_and_refuses_when_child_is_mounted(
    monkeypatch, settings_in_tmp
):
    unlocked_shape = ROOT_INSIDE_LUKS.replace(
        '''{"name":"sdb1","path":"/dev/sdb1","type":"part","size":63999000000,
           "fstype":"crypto_LUKS","label":null,"uuid":"stick-luks","mountpoints":[null],
           "rm":true,"ro":false,"hotplug":true}''',
        '''{"name":"sdb1","path":"/dev/sdb1","type":"part","size":63999000000,
           "fstype":"crypto_LUKS","label":null,"uuid":"stick-luks","mountpoints":[null],
           "rm":true,"ro":false,"hotplug":true,
           "children":[
              {"name":"luks-stick","path":"/dev/mapper/luks-stick","type":"crypt",
               "size":63900000000,"fstype":"ext4","label":"VAULT","mountpoints":[null],
               "rm":true,"ro":false,"hotplug":true}
           ]}''',
    )
    service, calls = _no_action_service(monkeypatch, unlocked_shape)

    # Calling lock on either the container (/dev/sdb1) or its child (/dev/mapper/luks-stick)
    # locks the backing LUKS container (/dev/sdb1).
    outcome = service.lock("/dev/mapper/luks-stick")
    assert outcome.ok is True
    assert outcome.message == "Locked sdb1"
    udisks = [c for c in calls if c[:1] == ["udisksctl"]]
    assert udisks == [["udisksctl", "lock", "-b", "/dev/sdb1", "--no-user-interaction"]]

    # While the child is mounted, locking is refused until it is unmounted.
    mounted_shape = unlocked_shape.replace(
        '"label":"VAULT","mountpoints":[null]',
        '"label":"VAULT","mountpoints":["/run/media/u/VAULT"]',
    )
    mounted_service, mounted_calls = _no_action_service(monkeypatch, mounted_shape)
    refused = mounted_service.lock("/dev/sdb1")
    assert refused.ok is False
    assert "cannot be locked while luks-stick is mounted" in refused.message
    assert [c for c in mounted_calls if c[:1] == ["udisksctl"]] == []


# -- mount and unmount ------------------------------------------------------


def test_mount_reports_the_path_udisks2_chose(monkeypatch, settings_in_tmp):
    calls = []

    def fake_run(cmd, **kwargs):
        calls.append(cmd)
        return Result(stdout="Mounted /dev/sdb1 at /run/media/ahrymx/BACKUP.\n")

    monkeypatch.setattr(blockdev_module.shutil, "which", lambda tool: f"/usr/bin/{tool}")
    monkeypatch.setattr(blockdev_module.subprocess, "run", fake_run)
    outcome = BlockDeviceService().mount("/dev/sdb1")

    assert outcome.ok is True
    # The trailing period belongs to udisksctl's sentence, not to the path.
    assert outcome.mountpoint == "/run/media/ahrymx/BACKUP"
    assert "/run/media/ahrymx/BACKUP" in outcome.message
    # `mount` reads the drives before it acts, because refusing to touch the
    # system disk means first knowing which disk this is -- so the udisksctl
    # call is not the first subprocess, only the first one that changes
    # anything. Asserted by shape rather than by index for that reason.
    udisks = [call for call in calls if call[:1] == ["udisksctl"]]
    assert len(udisks) == 1
    assert udisks[0][:2] == ["udisksctl", "mount"]
    assert "--no-user-interaction" in udisks[0]


def test_a_mount_whose_sentence_cannot_be_read_invents_no_path(monkeypatch, settings_in_tmp):
    """Better to say "Mounted" than to report somewhere nothing is."""
    monkeypatch.setattr(blockdev_module.shutil, "which", lambda tool: f"/usr/bin/{tool}")
    monkeypatch.setattr(
        blockdev_module.subprocess, "run", lambda *a, **k: Result(stdout="Done.\n")
    )
    outcome = BlockDeviceService().mount("/dev/sdb1")

    assert outcome.ok is True
    assert outcome.mountpoint is None
    assert outcome.message == "Mounted"


def test_a_polkit_refusal_is_reported_in_its_own_words(monkeypatch, settings_in_tmp):
    """That sentence is what separates "not removable" from "no active seat"."""
    refusal = (
        "Error mounting /dev/nvme0n1p3: GDBus.Error:org.freedesktop.UDisks2.Error.NotAuthorized: "
        "Not authorized to perform operation "
        "(polkit authority: org.freedesktop.udisks2.filesystem-mount-system)"
    )
    monkeypatch.setattr(blockdev_module.shutil, "which", lambda tool: f"/usr/bin/{tool}")
    monkeypatch.setattr(
        blockdev_module.subprocess, "run", lambda *a, **k: Result(1, "", refusal)
    )
    outcome = BlockDeviceService().mount("/dev/nvme0n1p3")

    assert outcome.ok is False
    assert outcome.detail == refusal
    assert "filesystem-mount-system" in outcome.detail
    assert outcome.mountpoint is None


def test_unmount_reports_success_and_failure_distinctly(monkeypatch, settings_in_tmp):
    monkeypatch.setattr(blockdev_module.shutil, "which", lambda tool: f"/usr/bin/{tool}")
    monkeypatch.setattr(
        blockdev_module.subprocess, "run", lambda *a, **k: Result(stdout="Unmounted /dev/sdb1.")
    )
    assert BlockDeviceService().unmount("/dev/sdb1").ok is True

    monkeypatch.setattr(
        blockdev_module.subprocess, "run", lambda *a, **k: Result(1, "", "target is busy")
    )
    bad = BlockDeviceService().unmount("/dev/sdb1")
    assert bad.ok is False
    assert bad.detail == "target is busy"


def test_a_timeout_is_an_outcome_not_an_exception(monkeypatch, settings_in_tmp):
    def boom(*args, **kwargs):
        raise subprocess.TimeoutExpired(cmd="udisksctl", timeout=25.0)

    monkeypatch.setattr(blockdev_module.shutil, "which", lambda tool: f"/usr/bin/{tool}")
    monkeypatch.setattr(blockdev_module.subprocess, "run", boom)
    outcome = BlockDeviceService().mount("/dev/sdb1")

    assert outcome.ok is False
    assert "did not finish" in outcome.detail


def test_no_action_is_attempted_without_udisksctl(monkeypatch, settings_in_tmp):
    calls = []
    monkeypatch.setattr(blockdev_module.shutil, "which", lambda tool: None)
    monkeypatch.setattr(
        blockdev_module.subprocess, "run", lambda *a, **k: calls.append(a) or Result()
    )
    outcome = BlockDeviceService().mount("/dev/sdb1")

    assert outcome.ok is False
    assert calls == []
    assert "udisks2" in outcome.detail


# -- the mount base ---------------------------------------------------------


def test_the_default_base_is_under_the_home_directory(service):
    assert service.mount_base == Path(DEFAULT_MOUNT_BASE).expanduser()
    assert service.get_state().link_base == str(Path(DEFAULT_MOUNT_BASE).expanduser())


def test_the_base_is_stored_as_typed_so_it_stays_portable(service, settings_in_tmp):
    """`~` expanded on read, not on write: two machines, two usernames."""
    assert service.set_mount_base("~/drives").ok is True
    assert settings_file.read_settings()[MOUNT_BASE_KEY] == "~/drives"
    assert service.mount_base == Path("~/drives").expanduser()


def test_a_relative_base_is_refused(service):
    """It would land wherever settuings happened to be started from."""
    outcome = service.set_mount_base("mnt")
    assert outcome.ok is False
    assert "absolute" in outcome.message
    assert MOUNT_BASE_KEY not in settings_file.read_settings()


def test_an_empty_base_is_refused(service):
    assert service.set_mount_base("   ").ok is False


# -- linking ----------------------------------------------------------------


@pytest.fixture
def linkable(service, tmp_path):
    """A service whose base is a tmp dir, and a mounted filesystem to link."""
    service.set_mount_base(str(tmp_path / "mnt"))
    mounted = tmp_path / "run" / "media" / "u" / "BACKUP"
    mounted.mkdir(parents=True)
    return service, mounted


def test_a_link_is_made_and_listed(linkable):
    service, mounted = linkable
    outcome = service.link_mountpoint(str(mounted))

    assert outcome.ok is True
    link = service.mount_base / "BACKUP"
    assert link.is_symlink()
    assert os.readlink(link) == str(mounted)
    assert service.links() == [("BACKUP", str(mounted))]


def test_a_link_name_can_be_chosen(linkable):
    service, mounted = linkable
    assert service.link_mountpoint(str(mounted), "photos").ok is True
    assert (service.mount_base / "photos").is_symlink()


def test_relinking_replaces_a_stale_link(linkable):
    """Re-plugging the same stick lands it at a new /run/media path."""
    service, mounted = linkable
    service.link_mountpoint(str(mounted), "stick")
    elsewhere = mounted.parent / "BACKUP_1"
    elsewhere.mkdir()
    assert service.link_mountpoint(str(elsewhere), "stick").ok is True
    assert os.readlink(service.mount_base / "stick") == str(elsewhere)


def test_a_real_directory_in_the_way_is_left_alone(linkable):
    """That is somebody's data. The wrong name, not the wrong file."""
    service, mounted = linkable
    occupied = service.mount_base
    occupied.mkdir(parents=True, exist_ok=True)
    (occupied / "backup").mkdir()
    (occupied / "backup" / "keep.txt").write_text("mine", encoding="utf-8")

    outcome = service.link_mountpoint(str(mounted), "backup")

    assert outcome.ok is False
    assert (occupied / "backup").is_dir()
    assert not (occupied / "backup").is_symlink()
    assert (occupied / "backup" / "keep.txt").read_text(encoding="utf-8") == "mine"


def test_a_link_name_cannot_escape_the_base(linkable):
    service, mounted = linkable
    for name in ("../evil", "..", ".", "a/b", "/abs"):
        assert service.link_mountpoint(str(mounted), name).ok is False, name


def test_linking_something_unmounted_is_refused(linkable):
    service, _mounted = linkable
    assert service.link_mountpoint("").ok is False
    assert service.link_mountpoint("run/media/x").ok is False
    assert service.link_mountpoint("/nowhere/at/all").ok is False


def test_unlink_removes_only_symlinks(linkable):
    service, mounted = linkable
    service.link_mountpoint(str(mounted), "stick")
    assert service.unlink_mountpoint("stick").ok is True
    assert not (service.mount_base / "stick").exists()

    (service.mount_base / "real").mkdir()
    outcome = service.unlink_mountpoint("real")
    assert outcome.ok is False
    assert (service.mount_base / "real").is_dir()


def test_a_dangling_link_is_listed_rather_than_hidden(linkable):
    """It is the row whose Remove button you want."""
    service, mounted = linkable
    service.link_mountpoint(str(mounted), "gone")
    mounted.rmdir()
    assert service.links() == [("gone", str(mounted))]


def test_links_on_a_base_that_does_not_exist_is_empty(service, tmp_path):
    service.set_mount_base(str(tmp_path / "never-made"))
    assert service.links() == []
