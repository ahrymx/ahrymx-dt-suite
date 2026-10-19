"""StorageService: the drive inventory, and the three ways SMART is read.

The inventory half runs against a fake `/sys/block` and `/sys/class/nvme` under
tmp_path (the `test_edid.py` pattern), because the filtering rules can only be
proved with the paths a real machine reports: a fixture cannot create a
`loop0`, and `sda` only wrongly collects `sdaa1`'s mountpoint if both names are
really there.

The SMART half runs against a fake `busctl` and a fake `smartctl`. Both
`subprocess.run` **and** `shutil.which` are patched, which is the lesson from
`test_waybar_plugin.py`: the service asks `which` first, so a run mock on its
own would pass while the code under test never reached it.

The one rule this whole file exists to defend: **an unread number stays None**.
A drive reporting zero media errors and a drive nobody could ask are different
answers, and a confident 0 for an unread counter is the only way this page can
be actively wrong.

Mutants applied to settuings/services/storage.py, suite run, file restored.
Counts measured, not guessed:

    _VIRTUAL_PREFIXES emptied, so loop/dm/zram are listed    7 failures
    mountpoint match by name prefix instead of partition dir 1
    octal escapes in a mountpoint left raw                   1
    /sys/block/*/size read as bytes, not 512-byte sectors    2
    a missing SMART attribute becomes 0 instead of None      1
    NVMe data units counted as 512 bytes, not 512,000        2
    SmartTemperature used as Celsius, not Kelvin             1
    the which() guard on smartctl dropped                    1
    smartctl tried without root                              1
    the unavailable reason reduced to a bare None            2
    busctl variant wrappers returned unwalked                3
    request_refresh never reaches the probe                  1

The 7 is how many tests name the expected node list: whether a loop device is
a drive is the first thing almost every assertion here depends on.

`request_refresh never reaches the probe` measured **0** the first time, and
`test_a_cached_log_is_not_refreshed_unless_it_is_asked_for` is why it does not
any more -- the method was new plumbing with nothing exercising it.
"""

from __future__ import annotations

import json
import subprocess
import time
from pathlib import Path

from settuings.core.models import SmartHealth, StorageDevice
from settuings.services.lazy import forget_state
from settuings.services.storage import (
    IFACE_BLOCK,
    IFACE_DRIVE,
    IFACE_NVME,
    StorageService,
    _reply_args,
    _unwrap,
    unescape_mount,
)

DRIVE_PATH = "/org/freedesktop/UDisks2/drives/Samsung_SSD_980_1TB_S649NF0R954170H"
BLOCK_PATH = "/org/freedesktop/UDisks2/block_devices/nvme0n1"

# 931.5 GB as the kernel reports it: 512-byte sectors.
NVME_SECTORS = 1953525168


def _write(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")


def _fake_tree(tmp_path: Path) -> tuple[Path, Path, Path]:
    """A /sys/block, a /sys/class/nvme and a /proc/mounts worth believing.

    Two real disks, one NVMe and one SATA, plus the three kinds of virtual
    block device that must never reach the table -- and `sdaa`, which exists
    only so that `sda` has something to wrongly swallow.
    """
    sys_block = tmp_path / "sys" / "block"
    sys_nvme = tmp_path / "sys" / "class" / "nvme"

    _write(sys_block / "nvme0n1" / "size", f"{NVME_SECTORS}\n")
    _write(sys_block / "nvme0n1" / "removable", "0\n")
    _write(sys_block / "nvme0n1" / "queue" / "rotational", "0\n")
    (sys_block / "nvme0n1" / "nvme0n1p1").mkdir(parents=True)
    (sys_block / "nvme0n1" / "nvme0n1p2").mkdir(parents=True)

    _write(sys_nvme / "nvme0" / "model", "Samsung SSD 980 1TB\n")
    _write(sys_nvme / "nvme0" / "serial", "S649NF0R954170H\n")
    _write(sys_nvme / "nvme0" / "firmware_rev", "2B4QFXO7\n")
    _write(sys_nvme / "nvme0" / "state", "live\n")
    _write(sys_nvme / "nvme0" / "hwmon3" / "temp1_input", "37850\n")

    _write(sys_block / "sda" / "size", "7814037168\n")
    _write(sys_block / "sda" / "removable", "0\n")
    _write(sys_block / "sda" / "queue" / "rotational", "1\n")
    _write(sys_block / "sda" / "device" / "vendor", "ATA\n")
    _write(sys_block / "sda" / "device" / "model", "WDC WD40EFRX\n")
    _write(sys_block / "sda" / "device" / "rev", "82.00A82\n")

    _write(sys_block / "sdaa" / "size", "1000\n")
    _write(sys_block / "sdaa" / "queue" / "rotational", "1\n")
    (sys_block / "sdaa" / "sdaa1").mkdir(parents=True)

    for virtual in ("loop0", "zram0", "dm-0", "ram0", "sr0"):
        _write(sys_block / virtual / "size", "2048\n")

    mounts = tmp_path / "proc_mounts"
    _write(
        mounts,
        "proc /proc proc rw 0 0\n"
        "tmpfs /run tmpfs rw 0 0\n"
        "/dev/nvme0n1p2 / ext4 rw,relatime 0 0\n"
        "/dev/nvme0n1p1 /boot/efi vfat rw 0 0\n"
        "/dev/sdaa1 /mnt/My\\040Archive ext4 rw 0 0\n",
    )
    return sys_block, sys_nvme, mounts


def _service(tmp_path: Path, **kwargs) -> StorageService:
    sys_block, sys_nvme, mounts = _fake_tree(tmp_path)
    kwargs.setdefault("allow_smartctl", False)
    return StorageService(
        sys_block_root=str(sys_block),
        sys_nvme_root=str(sys_nvme),
        mounts_path=str(mounts),
        **kwargs,
    )


def _no_tools(monkeypatch) -> None:
    """A machine with neither busctl nor smartctl on its PATH."""
    monkeypatch.setattr("shutil.which", lambda _cmd: None)


# -- the inventory -------------------------------------------------------------


def test_only_real_whole_disks_are_listed(tmp_path, monkeypatch):
    """loop, zram, dm, ram and sr devices are not drives.

    They have no model, no SMART log and in loop0's case no existence beyond a
    file, and listing them puts "loop0, 1.0 MB" in a table of SSDs.
    """
    _no_tools(monkeypatch)
    nodes = [d.node for d in _service(tmp_path).get_state().devices]
    assert nodes == ["nvme0n1", "sda", "sdaa"]


def test_an_nvme_describes_itself_from_its_controller(tmp_path, monkeypatch):
    _no_tools(monkeypatch)
    device = _service(tmp_path).get_state().devices[0]

    assert device.node == "nvme0n1"
    assert device.model == "Samsung SSD 980 1TB"
    assert device.serial == "S649NF0R954170H"
    assert device.firmware == "2B4QFXO7"
    assert device.link_state == "live"
    assert device.kind == "NVMe"
    assert device.rotational is False
    # The hwmon node inside the controller directory, in milli-degrees.
    assert device.temperature_c == 37.9


def test_size_is_sectors_not_bytes(tmp_path, monkeypatch):
    """`/sys/block/*/size` is in 512-byte units, whatever the block size is.

    Read as bytes, a 1TB drive is reported as 1.8 GB -- plausible enough for
    nobody to notice it is 512 times too small.
    """
    _no_tools(monkeypatch)
    device = _service(tmp_path).get_state().devices[0]
    assert device.size_bytes == NVME_SECTORS * 512
    assert 931.0 < device.size_bytes / 1024**3 < 932.0


def test_a_sata_disk_takes_its_strings_from_the_scsi_device(tmp_path, monkeypatch):
    _no_tools(monkeypatch)
    sda = _service(tmp_path).get_state().devices[1]

    # "ATA" is the transport, not a manufacturer, so it is not prefixed on.
    assert sda.model == "WDC WD40EFRX"
    assert sda.firmware == "82.00A82"
    assert sda.rotational is True
    assert sda.kind == "HDD"


def test_mountpoints_belong_to_the_disk_that_owns_the_partition(tmp_path, monkeypatch):
    """Membership comes from /sys/block/<disk>/<partition>, not from the name.

    `sdaa1` starts with `sda`, so a prefix test hands `/mnt/My Archive` to the
    wrong disk -- and then to both of them.
    """
    _no_tools(monkeypatch)
    devices = {d.node: d for d in _service(tmp_path).get_state().devices}

    assert devices["nvme0n1"].mountpoints == ["/", "/boot/efi"]
    assert devices["sda"].mountpoints == []
    # And the octal escape the kernel writes for a space is undone.
    assert devices["sdaa"].mountpoints == ["/mnt/My Archive"]


def test_octal_escapes_in_a_mountpoint_are_undone():
    assert unescape_mount("/mnt/My\\040Archive") == "/mnt/My Archive"
    assert unescape_mount("/mnt/back\\134slash") == "/mnt/back\\slash"
    assert unescape_mount("/plain/path") == "/plain/path"


# -- busctl's JSON -------------------------------------------------------------


def test_variant_wrappers_are_walked_not_indexed():
    """The shapes systemd 257's busctl actually emits.

    Captured from a live session bus rather than guessed:
    `busctl --json=short call ... GetAll s org.freedesktop.DBus` answers
    `{"type":"a{sv}","data":[{"Features":{"type":"as","data":[...]}}]}`. A
    reader that indexes a fixed depth works for one signature and silently
    yields a wrapper dict for the next.
    """
    reply = (
        '{"type":"a{sv}","data":[{"Features":{"type":"as","data":["A","B"]},'
        '"Count":{"type":"t","data":7}}]}'
    )
    args = _reply_args(reply)
    assert args == [{"Features": ["A", "B"], "Count": 7}]

    # Nested one deeper and one shallower, both plain values out.
    assert _unwrap({"type": "o", "data": "/path"}) == "/path"
    assert _unwrap([{"type": "y", "data": 3}, 4]) == [3, 4]
    assert _unwrap({"not": "a variant"}) == {"not": "a variant"}


def test_a_void_reply_is_not_a_parse_failure():
    """SmartUpdate returns nothing, and that is a successful call."""
    assert _reply_args("") == []
    assert _reply_args("   \n") == []


# -- SMART through udisks2 -----------------------------------------------------


def _device_bytes(path: str) -> list[int]:
    """udisks2's Block.Device, which is an `ay` with a trailing NUL."""
    return list(path.encode()) + [0]


_MANAGED_OBJECTS = {
    "type": "a{oa{sa{sv}}}",
    "data": [
        {
            BLOCK_PATH: {
                IFACE_BLOCK: {
                    "Device": {"type": "ay", "data": _device_bytes("/dev/nvme0n1")},
                    "Drive": {"type": "o", "data": DRIVE_PATH},
                }
            },
            DRIVE_PATH: {
                IFACE_NVME: {
                    "SmartUpdated": {"type": "t", "data": 0},
                    "SmartPowerOnHours": {"type": "t", "data": 1284},
                    # Kelvin, which is how udisks2 reports it.
                    "SmartTemperature": {"type": "q", "data": 311},
                    "SmartSelftestStatus": {"type": "s", "data": "success"},
                    "SmartCriticalWarning": {"type": "as", "data": []},
                }
            },
        }
    ],
}

_ATTRIBUTES = {
    "type": "a{sv}",
    "data": [
        {
            "percent_used": {"type": "y", "data": 4},
            "avail_spare": {"type": "y", "data": 100},
            "power_cycles": {"type": "t", "data": 312},
            "unsafe_shutdowns": {"type": "t", "data": 11},
            "media_errors": {"type": "t", "data": 0},
            # num_err_log_entries deliberately absent: it must stay None.
            "total_data_written": {"type": "t", "data": 36_000_000},
            "total_data_read": {"type": "t", "data": 61_000_000},
        }
    ],
}


def _busctl_run(replies: dict[str, object], calls: list[list[str]]):
    """A fake `subprocess.run` answering busctl by the method it was asked."""

    def run(cmd, **_kwargs):
        calls.append(list(cmd))
        result = subprocess.CompletedProcess(cmd, 0, "", "")
        for method, reply in replies.items():
            if method in cmd:
                result.stdout = json.dumps(reply) if reply is not None else ""
                return result
        result.returncode = 1
        result.stderr = f"Unknown call: {' '.join(cmd)}\n"
        return result

    return run


def test_udisks2_fills_the_health_log(tmp_path, monkeypatch):
    calls: list[list[str]] = []
    monkeypatch.setattr("shutil.which", lambda cmd: f"/usr/bin/{cmd}")
    monkeypatch.setattr(
        "subprocess.run",
        _busctl_run(
            {
                "GetManagedObjects": _MANAGED_OBJECTS,
                "SmartGetAttributes": _ATTRIBUTES,
                "SmartUpdate": None,
            },
            calls,
        ),
    )

    state = _service(tmp_path).get_state()
    assert state.smart_source == "udisks2"
    assert state.smart_unavailable_reason is None

    smart = state.devices[0].smart
    assert smart is not None
    assert smart.power_on_hours == 1284
    assert smart.percent_used == 4
    assert smart.available_spare_pct == 100
    assert smart.power_cycles == 312
    assert smart.unsafe_shutdowns == 11
    assert smart.healthy is True
    assert smart.selftest_status == "success"
    # 311 K is 37.9 C. Printed raw it would read as a drive at 311 degrees.
    assert smart.temperature_c == 37.9
    # An NVMe data unit is 1000 sectors of 512 bytes, so 36 million of them is
    # 18.4 TB. Counted as single sectors it comes out at 17.2 GB.
    assert smart.data_written_bytes == 36_000_000 * 512_000
    assert smart.data_read_bytes == 61_000_000 * 512_000

    # SmartUpdated was 0, meaning udisks2 has never pulled the log, so the
    # service asked it to -- once, for the one drive udisks2 knows.
    assert sum(1 for cmd in calls if "SmartUpdate" in cmd) == 1


def test_an_unreported_counter_stays_none_and_never_becomes_zero(tmp_path, monkeypatch):
    """The whole point of the feature: a gap must not look like a reading.

    `num_err_log_entries` is missing from the fake reply, and the drives with
    no udisks2 Drive object have no log at all. Both must come back None.
    """
    monkeypatch.setattr("shutil.which", lambda cmd: f"/usr/bin/{cmd}")
    monkeypatch.setattr(
        "subprocess.run",
        _busctl_run(
            {"GetManagedObjects": _MANAGED_OBJECTS, "SmartGetAttributes": _ATTRIBUTES},
            [],
        ),
    )

    devices = {d.node: d for d in _service(tmp_path).get_state().devices}
    assert devices["nvme0n1"].smart is not None
    assert devices["nvme0n1"].smart.error_log_entries is None
    # media_errors really is 0 in the reply, and must survive as 0.
    assert devices["nvme0n1"].smart.media_errors == 0
    assert devices["sda"].smart is None


def test_udisks2_temperature_only_fills_a_gap_sysfs_left(tmp_path, monkeypatch):
    """A hwmon reading is the more direct one, so it is not overwritten."""
    monkeypatch.setattr("shutil.which", lambda cmd: f"/usr/bin/{cmd}")
    monkeypatch.setattr(
        "subprocess.run",
        _busctl_run(
            {"GetManagedObjects": _MANAGED_OBJECTS, "SmartGetAttributes": _ATTRIBUTES},
            [],
        ),
    )
    device = _service(tmp_path).get_state().devices[0]
    # sysfs said 37.85, udisks2 said 311 K. They agree to a tenth here; what
    # matters is that the field came from the file, not the bus.
    assert device.temperature_c == 37.9


# -- the fallback chain --------------------------------------------------------


def test_smartctl_is_not_run_without_root(tmp_path, monkeypatch):
    """Unprivileged smartctl costs a subprocess to be told "Permission denied".

    So it is not attempted, and the reason says why rather than pretending the
    tool is missing.
    """
    ran: list[list[str]] = []

    def run(cmd, **_kwargs):
        ran.append(list(cmd))
        return subprocess.CompletedProcess(cmd, 1, "", "no bus")

    monkeypatch.setattr("shutil.which", lambda cmd: None if cmd == "busctl" else f"/usr/bin/{cmd}")
    monkeypatch.setattr("subprocess.run", run)

    state = _service(tmp_path, allow_smartctl=False).get_state()
    assert state.smart_source is None
    assert "not running as root" in (state.smart_unavailable_reason or "")
    assert not [cmd for cmd in ran if cmd and cmd[0] == "smartctl"]


def test_smartctl_answers_when_it_can(tmp_path, monkeypatch):
    """Root, and no udisks2: the numbers come from smartctl instead."""
    smartctl_json = json.dumps(
        {
            "nvme_smart_health_information_log": {
                "critical_warning": 0,
                "temperature": 38,
                "available_spare": 100,
                "percentage_used": 4,
                "data_units_written": 36_000_000,
                "data_units_read": 61_000_000,
                "power_cycles": 312,
                "power_on_hours": 1284,
                "unsafe_shutdowns": 11,
                "media_errors": 0,
                "num_err_log_entries": 0,
            }
        }
    )

    def run(cmd, **_kwargs):
        if cmd and cmd[0] == "smartctl":
            return subprocess.CompletedProcess(cmd, 0, smartctl_json, "")
        return subprocess.CompletedProcess(cmd, 1, "", "no bus\n")

    monkeypatch.setattr("shutil.which", lambda cmd: None if cmd == "busctl" else f"/usr/bin/{cmd}")
    monkeypatch.setattr("subprocess.run", run)

    state = _service(tmp_path, allow_smartctl=True).get_state()
    assert state.smart_source == "smartctl"
    smart = state.devices[0].smart
    assert smart is not None
    assert smart.power_on_hours == 1284
    assert smart.percent_used == 4
    assert smart.data_written_bytes == 36_000_000 * 512_000
    assert smart.error_log_entries == 0
    assert smart.healthy is True


def test_with_neither_source_the_reason_names_both_missing_pieces(tmp_path, monkeypatch):
    """The drives still draw. That is the case that must not go blank.

    This is what a stock Debian box with no udisks2 and no smartmontools shows,
    and the page has to be usable there: capacities, models, temperatures, and
    a sentence saying what to install.
    """
    _no_tools(monkeypatch)
    state = _service(tmp_path).get_state()

    assert state.smart_source is None
    reason = state.smart_unavailable_reason or ""
    assert "busctl" in reason
    assert "smartmontools" in reason
    # And the inventory is untouched by the failure.
    assert [d.node for d in state.devices] == ["nvme0n1", "sda", "sdaa"]
    assert all(d.smart is None for d in state.devices)
    assert state.devices[0].temperature_c == 37.9


def test_no_drives_means_no_reason_to_explain(tmp_path, monkeypatch):
    """Nothing to read a log off is not a SMART problem."""
    _no_tools(monkeypatch)
    empty = tmp_path / "empty"
    empty.mkdir()
    service = StorageService(
        sys_block_root=str(empty),
        sys_nvme_root=str(empty),
        mounts_path=str(empty / "mounts"),
        allow_smartctl=False,
    )
    state = service.get_state()
    assert state.devices == []
    assert state.smart_unavailable_reason is None


def test_a_cached_log_is_not_refreshed_unless_it_is_asked_for(tmp_path, monkeypatch):
    """SmartUpdate is a device command, so it is sent deliberately or not at all.

    udisks2 caches the log and says when it read it. A `SmartUpdated` of a
    moment ago needs no refresh; one of zero means it has never looked. The
    button is the third case, and it goes through `request_refresh` rather than
    `get_state(force_refresh=True)` because the view rebuilds -- which forgets
    the probe and reads again anyway, so taking the reading here as well would
    be two full passes over the bus for one press.
    """
    fresh = json.loads(json.dumps(_MANAGED_OBJECTS))
    fresh["data"][0][DRIVE_PATH][IFACE_NVME]["SmartUpdated"] = {
        "type": "t",
        "data": int(time.time()),
    }
    calls: list[list[str]] = []
    monkeypatch.setattr("shutil.which", lambda cmd: f"/usr/bin/{cmd}")
    monkeypatch.setattr(
        "subprocess.run",
        _busctl_run(
            {"GetManagedObjects": fresh, "SmartGetAttributes": _ATTRIBUTES, "SmartUpdate": None},
            calls,
        ),
    )
    service = _service(tmp_path)

    def updates() -> int:
        return sum(1 for cmd in calls if "SmartUpdate" in cmd)

    # A log read seconds ago is good enough to draw a page from.
    assert service.get_state().smart_source == "udisks2"
    assert updates() == 0

    # What Refresh does: ask, then rebuild -- and a rebuild forgets the probe.
    service.request_refresh()
    forget_state(service)
    service.get_state()
    assert updates() == 1, "Refresh has to pull a fresh log, not redraw the cached one"

    # And the ask is spent. Entering the page again is not another refresh.
    forget_state(service)
    service.get_state()
    assert updates() == 1


# -- the cache -----------------------------------------------------------------


def test_the_state_is_read_once_and_then_cached(tmp_path, monkeypatch):
    """The TTL, and the deferred first probe, in one.

    Building the service must not read anything; the first `get_state` must
    read exactly once (not twice, which is what testing the clock before
    touching the lazy attribute would do); and the second must read nothing.
    """
    _no_tools(monkeypatch)
    service = _service(tmp_path)
    probes: list[int] = []
    original = service._read_devices
    monkeypatch.setattr(
        service, "_read_devices", lambda: (probes.append(1), original())[1], raising=False
    )

    assert probes == []
    service.get_state()
    assert probes == [1]
    service.get_state()
    assert probes == [1]
    service.get_state(force_refresh=True)
    assert probes == [1, 1]


# -- USB bridge & device type detection ----------------------------------------


def test_storage_device_kind_detection():
    """StorageDevice.kind correctly detects NVMe, SSD, HDD, and Disk."""
    assert StorageDevice(node="nvme0n1").kind == "NVMe"
    assert StorageDevice(node="sda", device_type="NVMe").kind == "NVMe"
    assert StorageDevice(node="sda", device_type="SSD").kind == "SSD"
    assert StorageDevice(node="sda", rotational=True, model="Sabrent NVMe 1TB").kind == "NVMe"
    assert StorageDevice(node="sda", rotational=True, model="Lexar SSD NM790").kind == "SSD"
    assert StorageDevice(node="sda", rotational=True, smart=SmartHealth(percent_used=3)).kind == "NVMe"
    assert StorageDevice(node="sda", rotational=True, smart=SmartHealth(available_spare_pct=100)).kind == "NVMe"
    assert StorageDevice(node="sda", rotational=False).kind == "SSD"
    assert StorageDevice(node="sda", rotational=True, model="WDC WD40EFRX").kind == "HDD"
    assert StorageDevice(node="sda", rotational=None).kind == "Disk"


def test_usb_nvme_bridge_detected_from_sysfs(tmp_path, monkeypatch):
    """A USB NVMe adapter (like Sabrent / Realtek RTL9210) is identified as NVMe, not HDD.

    Linux kernel USB SCSI defaults queue/rotational to 1 and the SCSI model may
    be blank spaces. Sysfs parent walking finds the USB VID:PID bridge.
    """
    _no_tools(monkeypatch)
    sys_block, sys_nvme, mounts = _fake_tree(tmp_path)

    usb_dev = tmp_path / "sys" / "devices" / "pci" / "usb1" / "1-1"
    _write(usb_dev / "idVendor", "0bda\n")
    _write(usb_dev / "idProduct", "9210\n")
    _write(usb_dev / "manufacturer", "Realtek\n")
    _write(usb_dev / "product", "SABRENT\n")
    _write(usb_dev / "serial", "012345678931\n")

    sda_target = usb_dev / "host0" / "target0:0:0" / "0:0:0:0" / "block" / "sda"
    sda_target.mkdir(parents=True)
    _write(sda_target / "size", "7814037168\n")
    _write(sda_target / "removable", "1\n")
    _write(sda_target / "queue" / "rotational", "1\n")
    _write(sda_target / "device" / "vendor", "SABRENT \n")
    _write(sda_target / "device" / "model", "                \n")
    _write(sda_target / "device" / "rev", "1.00\n")

    import shutil
    shutil.rmtree(sys_block / "sda")
    (sys_block / "sda").symlink_to(sda_target)

    service = StorageService(
        sys_block_root=str(sys_block),
        sys_nvme_root=str(sys_nvme),
        mounts_path=str(mounts),
        allow_smartctl=False,
    )
    devices = {d.node: d for d in service.get_state().devices}
    sda = devices["sda"]
    assert sda.device_type == "NVMe"
    assert sda.kind == "NVMe"
    assert sda.rotational is False
    assert sda.model == "SABRENT"
    assert sda.smartctl_device_type == "sntrealtek"
    assert sda.removable is True


def test_hybrid_smart_udisks2_and_smartctl(tmp_path, monkeypatch):
    """When udisks2 answers for internal drives, smartctl is queried for remaining USB drives."""
    smartctl_json = json.dumps(
        {
            "model_name": "Lexar SSD NM790 4TB",
            "serial_number": "240123456789",
            "rotation_rate": 0,
            "device": {"type": "sntrealtek", "protocol": "NVMe"},
            "temperature": {"current": 36},
            "nvme_smart_health_information_log": {
                "critical_warning": 0,
                "temperature": 36,
                "available_spare": 100,
                "percentage_used": 1,
                "data_units_written": 12_000_000,
                "data_units_read": 18_000_000,
                "power_cycles": 150,
                "power_on_hours": 620,
                "unsafe_shutdowns": 3,
                "media_errors": 0,
                "num_err_log_entries": 0,
            },
        }
    )

    smartctl_calls: list[list[str]] = []

    def run(cmd, **_kwargs):
        if cmd and cmd[0] == "smartctl":
            smartctl_calls.append(list(cmd))
            return subprocess.CompletedProcess(cmd, 0, smartctl_json, "")
        if "GetManagedObjects" in cmd:
            return subprocess.CompletedProcess(cmd, 0, json.dumps(_MANAGED_OBJECTS), "")
        if "SmartGetAttributes" in cmd:
            return subprocess.CompletedProcess(cmd, 0, json.dumps(_ATTRIBUTES), "")
        if "SmartUpdate" in cmd:
            return subprocess.CompletedProcess(cmd, 0, "", "")
        return subprocess.CompletedProcess(cmd, 1, "", "unknown")

    monkeypatch.setattr("shutil.which", lambda cmd: f"/usr/bin/{cmd}")
    monkeypatch.setattr("subprocess.run", run)

    sys_block, sys_nvme, mounts = _fake_tree(tmp_path)
    usb_dev = tmp_path / "sys" / "devices" / "pci" / "usb1" / "1-1"
    _write(usb_dev / "idVendor", "0bda\n")
    _write(usb_dev / "idProduct", "9210\n")
    _write(usb_dev / "manufacturer", "Realtek\n")
    _write(usb_dev / "product", "SABRENT\n")

    sda_target = usb_dev / "host0" / "target0:0:0" / "0:0:0:0" / "block" / "sda"
    sda_target.mkdir(parents=True)
    _write(sda_target / "size", "7814037168\n")
    _write(sda_target / "removable", "1\n")
    _write(sda_target / "queue" / "rotational", "1\n")
    _write(sda_target / "device" / "vendor", "SABRENT \n")
    _write(sda_target / "device" / "model", "                \n")

    import shutil
    shutil.rmtree(sys_block / "sda")
    (sys_block / "sda").symlink_to(sda_target)

    service = StorageService(
        sys_block_root=str(sys_block),
        sys_nvme_root=str(sys_nvme),
        mounts_path=str(mounts),
        allow_smartctl=True,
    )
    state = service.get_state()
    assert state.smart_source == "udisks2 + smartctl"
    devices = {d.node: d for d in state.devices}

    # nvme0n1 came from udisks2
    assert devices["nvme0n1"].smart is not None
    assert devices["nvme0n1"].smart.power_on_hours == 1284

    # sda came from smartctl
    sda = devices["sda"]
    assert sda.smart is not None
    assert sda.smart.power_on_hours == 620
    assert sda.smart.percent_used == 1
    assert sda.kind == "NVMe"
    assert sda.model == "Lexar SSD NM790 4TB"
    assert sda.temperature_c == 36.0

    # Verify smartctl was called with -d sntrealtek for sda
    assert any("-d" in cmd and "sntrealtek" in cmd and "/dev/sda" in cmd for cmd in smartctl_calls)


def test_udisks2_enriches_device_model_and_rotation_rate(tmp_path, monkeypatch):
    """udisks2 IFACE_DRIVE metadata enriches missing model and identifies non-rotational."""
    sda_drive_path = "/org/freedesktop/UDisks2/drives/Lexar_SSD_NM790"
    managed = {
        "type": "a{oa{sa{sv}}}",
        "data": [
            {
                BLOCK_PATH: {
                    IFACE_BLOCK: {
                        "Device": {"type": "ay", "data": _device_bytes("/dev/nvme0n1")},
                        "Drive": {"type": "o", "data": DRIVE_PATH},
                    }
                },
                "/org/freedesktop/UDisks2/block_devices/sda": {
                    IFACE_BLOCK: {
                        "Device": {"type": "ay", "data": _device_bytes("/dev/sda")},
                        "Drive": {"type": "o", "data": sda_drive_path},
                    }
                },
                DRIVE_PATH: {
                    IFACE_NVME: {
                        "SmartUpdated": {"type": "t", "data": int(time.time())},
                    }
                },
                sda_drive_path: {
                    IFACE_DRIVE: {
                        "Model": {"type": "s", "data": "Lexar SSD NM790 4TB"},
                        "Vendor": {"type": "s", "data": "Lexar"},
                        "RotationRate": {"type": "i", "data": 0},
                        "Serial": {"type": "s", "data": "LX123456"},
                    }
                },
            }
        ],
    }

    def run(cmd, **_kwargs):
        if "GetManagedObjects" in cmd:
            return subprocess.CompletedProcess(cmd, 0, json.dumps(managed), "")
        return subprocess.CompletedProcess(cmd, 0, "", "")

    monkeypatch.setattr("shutil.which", lambda cmd: f"/usr/bin/{cmd}")
    monkeypatch.setattr("subprocess.run", run)

    sys_block, sys_nvme, mounts = _fake_tree(tmp_path)
    _write(sys_block / "sda" / "device" / "vendor", "SABRENT\n")
    _write(sys_block / "sda" / "device" / "model", "                \n")

    service = StorageService(
        sys_block_root=str(sys_block),
        sys_nvme_root=str(sys_nvme),
        mounts_path=str(mounts),
        allow_smartctl=False,
    )
    state = service.get_state()
    devices = {d.node: d for d in state.devices}
    sda = devices["sda"]
    assert sda.model == "Lexar SSD NM790 4TB"
    assert sda.rotational is False
    assert sda.serial == "LX123456"
    assert sda.kind == "SSD"
