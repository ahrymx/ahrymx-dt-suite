"""The notifier: what it says, when it says it, and when it stays quiet.

Nothing here touches udev, systemd or a notification daemon, because none of
the three exists in the environment this was written in -- a container with no
seat. The daemon was built so that is possible: `Watcher` takes the stream, the
device lookup, the inventory and the clock as arguments, and `main()` is the
only thing that builds the real ones.

What that does and does not prove is worth being plain about. It proves the
*decisions*: which events are ignored, what one stick produces, what a removal
of something unknown does, what the text reads like. It does not prove that
`udevadm monitor --udev` prints the lines `EVENT_RE` expects -- that is
checked by `check.sh` against a live `udevadm` when there is one, and the
regex is written to skip a line it cannot read rather than crash on it.

The rule this file exists to defend: **one stick is one notification.**
Plugging a drive in fires a udev event for the disk and one for every
partition on it, all within milliseconds. Announcing each would mean three
notifications for one action, which is the behaviour that makes people turn a
notifier off.

Eleven mutants applied to usb-notify, suite run, file restored. Measured:

    `removable` reduced to `rm` alone                               6 failures
    `remove` notifies for a device that was never seen              4
    the coalescing window dropped, so every partition announces     2
    the subsystem check dropped                                     1
    seed() does nothing, so a removal cannot be recognised          1
    seed() stops filtering by kind, so a partition is remembered    1
    the parent is not consulted, so a partition names itself        1
    EVENT_RE accepts KERNEL lines as well as UDEV                   1
    a `change` event treated as an `add`                            1
    an exception in handle() ends the loop                          1
    describe() drops the label                                      1

Three of those measured 0 first, and all three were this file's fault rather
than the mutant's:

  - **The subsystem check.** The fixture held nothing but block devices, so
    deleting the check changed no answer: the net event named `eth0`, the fake
    inventory had no `eth0`, and the event was dropped one line further on for
    a different reason. The fixture has a USB ethernet dongle in it now --
    hotplug, named, describable, not a drive -- which is the only shape that
    can tell the check from its absence.

  - **seed()'s `kind == "disk"` filter.** Every `present=` tuple listed disks
    only, which is not what `lsblk_all()` answers; it lists partitions too.
    With a partition in the inventory, dropping the filter makes one stick
    coming out announce twice, which is the removal half of the rule below.

  - **EVENT_RE's `UDEV` anchor.** Here the mutant was wrong and the test was
    nearly right: udevadm writes `KERNEL[1000.1]` with no space and
    `UDEV  [1000.1]` with two, so a widened regex that still required
    whitespace matched neither more nor less than before. The test now tries
    both spellings and the corrected mutant bites.
"""

from __future__ import annotations

import pytest

# A stick going in: the disk, then its one partition, then udev's `change`
# event for the disk. Three lines, one thing happening.
STICK_IN = [
    "UDEV  [1000.100000] add      /devices/pci0000:00/0000:00:14.0/usb2/2-1/block/sdb (block)",
    "UDEV  [1000.140000] add      /devices/pci0000:00/0000:00:14.0/usb2/2-1/block/sdb/sdb1 (block)",
    "UDEV  [1000.180000] change   /devices/pci0000:00/0000:00:14.0/usb2/2-1/block/sdb (block)",
]

STICK_OUT = [
    "UDEV  [2000.100000] remove   /devices/pci0000:00/0000:00:14.0/usb2/2-1/block/sdb/sdb1 (block)",
    "UDEV  [2000.140000] remove   /devices/pci0000:00/0000:00:14.0/usb2/2-1/block/sdb (block)",
]


@pytest.fixture
def world(un):
    """A fake machine: one USB stick and one internal NVMe drive.

    The stick reports `rm=False, hotplug=True, tran="usb"`, which is what a
    real USB SSD reports and is the case the removable test exists for.
    """
    stick = un.Device(
        name="sdb", path="/dev/sdb", kind="disk", size_bytes=15728640000,
        rm=False, hotplug=True, transport="usb", model="Ultra", vendor="SanDisk",
    )
    partition = un.Device(
        name="sdb1", path="/dev/sdb1", kind="part", size_bytes=15727591424,
        rm=False, hotplug=True, transport="usb", label="BACKUP", fstype="vfat",
        parent="sdb",
    )
    internal = un.Device(
        name="nvme0n1", path="/dev/nvme0n1", kind="disk", size_bytes=1000204886016,
        rm=False, hotplug=False, transport="nvme", model="Samsung SSD 980 1TB",
    )
    # A USB ethernet dongle. It is in here because it passes every test the
    # daemon makes about a device -- hotplug, a model, describable -- and is
    # not a block device, so it is the only thing that can tell the subsystem
    # check from its absence. Without it, deleting that check changed no
    # result in this file, measured.
    dongle = un.Device(
        name="eth0", path="/dev/eth0", kind="disk",
        rm=False, hotplug=True, transport="usb", model="AX88179", vendor="ASIX",
    )
    return {"sdb": stick, "sdb1": partition, "nvme0n1": internal, "eth0": dongle}


class Recorder:
    """Stands in for notify-send, and remembers what it was told."""

    def __init__(self):
        self.sent = []

    def __call__(self, summary, body, icon):
        self.sent.append((summary, body, icon))
        return True


def watcher_for(un, world, *, present=(), clock=None):
    """A Watcher wired to the fake machine.

    `present` is what the inventory reports, and it is spelled the way
    `lsblk_all()` answers: every device, partitions included. seed() is what
    decides which of them are worth remembering, so handing it only disks
    would be testing it against its own conclusion.
    """
    recorder = Recorder()
    ticks = iter(clock) if clock is not None else None
    return recorder, un.Watcher(
        notifier=recorder,
        describe=lambda node: world.get(node),
        inventory=lambda: [world[name] for name in present],
        clock=(lambda: next(ticks)) if ticks is not None else (lambda: 1000.0),
    )


# -- parsing ----------------------------------------------------------------


def test_a_udev_line_is_read_into_an_event(un):
    event = un.parse_event(STICK_IN[1])
    assert event.action == "add"
    assert event.subsystem == "block"
    assert event.node == "sdb1"


def test_kernel_lines_are_not_events(un):
    """`udevadm monitor` prints each event twice without --udev. One notify.

    Both spellings, because udevadm writes `KERNEL[1000.1]` with no space and
    `UDEV  [1000.1]` with two: a regex widened to accept the first would not
    be caught by a test that only tried the second, and the mutant written
    against the earlier version of this test slipped through for exactly that
    reason.
    """
    for line in (
        "KERNEL[1000.1] add /devices/x/block/sdb (block)",
        "KERNEL  [1000.1] add /devices/x/block/sdb (block)",
    ):
        assert un.parse_event(line) is None


def test_the_banner_and_blank_lines_are_not_events(un):
    """udevadm prints three lines of preamble before the first event."""
    for line in (
        "monitor will print the received events for:",
        "UDEV - the event which udev sends out after rule processing",
        "",
        "   ",
        "garbage",
    ):
        assert un.parse_event(line) is None, line


def test_a_devpath_with_a_trailing_slash_still_names_the_device(un):
    event = un.parse_event("UDEV  [1.0] add /devices/x/block/sdb/ (block)")
    assert event.node == "sdb"


# -- one stick, one notification --------------------------------------------


def test_one_stick_going_in_is_one_notification(un, world):
    """Three events arrive. Announcing each is what makes people turn it off."""
    recorder, watcher = watcher_for(un, world)
    watcher.run(STICK_IN)

    assert len(recorder.sent) == 1
    summary, body, _icon = recorder.sent[0]
    assert summary == "Removable drive connected"
    assert "SanDisk Ultra" in body


def test_the_notification_names_the_drive_not_the_partition(un, world):
    """A partition's model is blank; the drive's is what you recognise."""
    recorder, watcher = watcher_for(un, world)
    # Only the partition event, so the disk has to be looked up through PKNAME.
    watcher.run([STICK_IN[1]])

    (_summary, body, _icon) = recorder.sent[0]
    assert "SanDisk Ultra" in body
    assert "14.6 GB" in body


def test_a_second_stick_later_is_announced_again(un, world):
    """The window suppresses one stick's own events, not the next stick."""
    recorder, watcher = watcher_for(un, world, clock=[1000.0, 1000.0, 9999.0])
    watcher.handle(un.parse_event(STICK_IN[0]))
    watcher.handle(un.parse_event(STICK_IN[1]))  # inside the window
    watcher.handle(un.parse_event(STICK_IN[0]))  # long after
    assert len(recorder.sent) == 2


def test_an_internal_drive_says_nothing(un, world):
    """The point of the page is removable media. An NVMe is not news."""
    recorder, watcher = watcher_for(un, world)
    watcher.handle(un.parse_event(
        "UDEV  [1.0] add /devices/pci0000:00/0000:04:00.0/nvme/nvme0/nvme0n1 (block)"
    ))
    assert recorder.sent == []


def test_a_change_event_is_not_an_arrival(un, world):
    """udev emits `change` when a disc is inserted and on every partition edit."""
    recorder, watcher = watcher_for(un, world)
    watcher.handle(un.parse_event(STICK_IN[2]))
    assert recorder.sent == []


def test_an_event_from_another_subsystem_is_ignored(un, world):
    """A USB NIC is hotplug, named, and describable. It is still not a drive."""
    recorder, watcher = watcher_for(un, world)
    watcher.handle(un.parse_event("UDEV  [1.0] add /devices/x/net/eth0 (net)"))
    assert recorder.sent == []


def test_a_device_lsblk_cannot_describe_says_nothing(un, world):
    """It was pulled out between the event and the lookup. Ordinary, not an error."""
    recorder, watcher = watcher_for(un, {})
    watcher.handle(un.parse_event(STICK_IN[0]))
    assert recorder.sent == []


# -- removal, which can only be known from what was remembered ---------------


def test_a_stick_coming_out_is_announced_once(un, world):
    recorder, watcher = watcher_for(un, world)
    watcher.run(STICK_IN)
    recorder.sent.clear()
    watcher.run(STICK_OUT)

    assert len(recorder.sent) == 1
    summary, body, _icon = recorder.sent[0]
    assert summary == "Removable drive removed"
    assert "SanDisk Ultra" in body


def test_removing_something_never_seen_says_nothing(un, world):
    """A removal names a node that no longer exists: nothing can be asked."""
    recorder, watcher = watcher_for(un, world)
    watcher.run(STICK_OUT)
    assert recorder.sent == []


def test_a_drive_already_plugged_in_can_still_be_removed(un, world):
    """Without seeding, the first thing after a restart cannot be recognised."""
    recorder, watcher = watcher_for(un, world, present=("sdb", "sdb1", "nvme0n1"))
    watcher.run(STICK_OUT)

    assert len(recorder.sent) == 1
    assert recorder.sent[0][0] == "Removable drive removed"


def test_seeding_announces_nothing_by_itself(un, world):
    """Starting the daemon must not pop a notification per attached drive."""
    recorder, watcher = watcher_for(un, world, present=("sdb", "sdb1", "nvme0n1"))
    watcher.run([])
    assert recorder.sent == []


def test_removing_an_internal_drive_says_nothing(un, world):
    recorder, watcher = watcher_for(un, world, present=("sdb", "sdb1", "nvme0n1"))
    watcher.handle(un.parse_event(
        "UDEV  [1.0] remove /devices/pci0000:00/0000:04:00.0/nvme/nvme0/nvme0n1 (block)"
    ))
    assert recorder.sent == []


# -- the words --------------------------------------------------------------


def test_a_description_is_vendor_model_size_and_label(un, world):
    assert world["sdb"].describe() == "SanDisk Ultra · 14.6 GB"
    # A partition carries no model of its own, so it falls back to its path --
    # which is why `_added` looks the parent up before describing anything.
    assert world["sdb1"].describe() == "/dev/sdb1 · 14.6 GB · “BACKUP”"


def test_a_nameless_drive_falls_back_to_its_device_path(un):
    bare = un.Device(name="sdc", path="/dev/sdc", kind="disk", rm=True)
    assert bare.describe() == "/dev/sdc"


def test_a_filesystem_stands_in_for_a_missing_label(un):
    unlabelled = un.Device(
        name="sdc1", path="/dev/sdc1", kind="part", rm=True, fstype="ext4", size_bytes=1024
    )
    assert "ext4" in unlabelled.describe()


def test_sizes_read_the_way_a_person_reads_them(un):
    assert un.human_bytes(512) == "512 B"
    assert un.human_bytes(15728640000) == "14.6 GB"
    assert un.human_bytes(1000204886016) == "931.5 GB"


# -- the parent lookup ------------------------------------------------------


def test_a_partitions_disk_comes_from_pkname_not_from_its_name(un):
    """`sr0` is a disk whose name ends in a digit. Stripping digits is wrong."""
    optical = un.Device(name="sr0", path="/dev/sr0", kind="rom", rm=True)
    partition = un.Device(name="nvme0n1p1", path="/dev/nvme0n1p1", kind="part", parent="nvme0n1")
    assert optical.disk == "sr0"
    assert partition.disk == "nvme0n1"


def test_lsblk_output_is_parsed_flat(un):
    devices = un.parse_lsblk(
        '{"blockdevices":[{"name":"sdb","path":"/dev/sdb","type":"disk","hotplug":true,'
        '"model":"Ultra              ","children":['
        '{"name":"sdb1","path":"/dev/sdb1","type":"part","pkname":"sdb","label":"BACKUP"}]}]}'
    )
    assert [d.name for d in devices] == ["sdb", "sdb1"]
    # The SCSI inquiry field is space-padded; lsblk passes the padding through.
    assert devices[0].model == "Ultra"
    assert devices[1].parent == "sdb"


def test_unparsable_lsblk_output_is_empty_not_an_exception(un):
    assert un.parse_lsblk("not json") == []
    assert un.parse_lsblk("") == []
    assert un.parse_lsblk('{"blockdevices":null}') == []


# -- the loop survives a bad event ------------------------------------------


def test_one_bad_event_does_not_end_the_daemon(un, world):
    """A notifier that dies on an odd device stops notifying about every other."""
    calls = {"n": 0}

    def explode(node):
        calls["n"] += 1
        if calls["n"] == 1:
            raise RuntimeError("lsblk went mad")
        return world.get(node)

    recorder = Recorder()
    watcher = un.Watcher(
        notifier=recorder,
        describe=explode,
        inventory=lambda: [],
        clock=lambda: 1000.0,
    )
    watcher.run([STICK_IN[0], STICK_IN[1]])

    assert len(recorder.sent) == 1
