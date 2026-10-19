"""Drives, capacity, and SMART health.

Three questions, three sources, and the order matters because only the first of
them is free:

1. **What drives are there, and what are they?** `/sys/block` for the whole
   disks, `/sys/class/nvme/nvmeN/` for an NVMe's model, serial, firmware and
   link state, `/sys/block/sdX/device/` for a SATA one, and the `hwmonN`
   directory *inside* the NVMe controller directory for its temperature. All of
   it is unprivileged file reading, so this half of the page draws on any
   machine, with no daemon and no root.
2. **What is mounted where?** `/proc/mounts`, octal-unescaped, matched back to
   a disk through `/sys/block/<disk>/<partition>` so `sda` never collects
   `sdaa1`'s mountpoint.
3. **What does the SMART log say?** This is the part that needs a privilege.
   Reading an NVMe health log is an admin passthrough command: CAP_SYS_ADMIN,
   which settuings does not have and should not ask for.

The third question is answered by trying, in order:

* **udisks2 over the system bus**, through `busctl` (systemd, so always
  present). Its polkit policy marks `org.freedesktop.udisks2.nvme-smart-update`
  as `allow_active: yes`, which means an active local session may refresh a
  SMART log with **no password at all** -- and reading the properties udisks2
  has already cached needs no authorisation whatsoever. This is the only
  password-free route, which is why it is first.
* **`smartctl --json`**, which works when settuings is running as root. That is
  what makes `sudo settuings` show more than `settuings` rather than the same
  thing.
* **Neither**, in which case `StorageState.smart_source` is None and
  `smart_unavailable_reason` says which piece is missing. The drives table
  still draws, with capacities and temperatures, and the SMART columns read
  "--". A page that goes blank because a daemon is stopped is the failure this
  ordering exists to avoid.

**Nothing here invents a number.** Every field of `SmartHealth` is optional and
an unanswered one stays `None`. `SystemService` used to fall back to a
plausible-looking 16GB of RAM when it could not read `/proc/meminfo`, and the
result was a diagnostics page confidently reporting a machine that did not
exist. On this page a `None` renders as "--".

One `busctl` call does the enumeration: `GetManagedObjects` on udisks2's
ObjectManager returns every object with every interface's properties in one
reply, which is three subprocesses fewer per drive than walking it by hand.
"""

from __future__ import annotations

import json
import logging
import os
import re
import shutil
import subprocess
import time
from pathlib import Path
from typing import Any

from settuings.core.models import SmartHealth, StorageDevice, StorageState
from settuings.services.lazy import LazyState

logger = logging.getLogger(__name__)

# SMART counters move on the scale of hours and a bus round trip per drive is
# not free, so this is far longer than the 3.0s network and bluetooth use.
# Pressing Refresh passes force_refresh and ignores it.
_TTL_SECONDS = 10.0
_BUS_TIMEOUT = 2.0
_SMARTCTL_TIMEOUT = 3.0

UDISKS_BUS = "org.freedesktop.UDisks2"
UDISKS_ROOT = "/org/freedesktop/UDisks2"
IFACE_BLOCK = f"{UDISKS_BUS}.Block"
IFACE_DRIVE = f"{UDISKS_BUS}.Drive"
IFACE_NVME = f"{UDISKS_BUS}.NVMe.Controller"
IFACE_ATA = f"{UDISKS_BUS}.Drive.Ata"

# /sys/block holds the whole disks and also every virtual block device the
# kernel invented. None of these has a model number or a SMART log, and listing
# them would put "loop7, 0 bytes" in a table of SSDs.
_VIRTUAL_PREFIXES = ("loop", "ram", "zram", "zd", "dm-", "md", "sr", "fd", "nbd")

# /sys/block/*/size is in 512-byte units whatever the device's logical block
# size is -- it is a kernel ABI, not a property of the disk.
_SECTOR_BYTES = 512
# An NVMe "data unit" is 1000 sectors of 512 bytes, per the NVMe spec's
# Data Units Read/Written fields. Both udisks2 and smartctl report these raw.
_NVME_DATA_UNIT = 512_000

_NVME_NAMESPACE = re.compile(r"^(nvme\d+)n\d+$")

# Known USB-to-NVMe bridge vendor/product pairs mapped to smartctl -d flags
_USB_NVME_BRIDGES: dict[tuple[str, str], str] = {
    # Realtek RTL9210, RTL9210B, RTL9220, RTL9211
    ("0bda", "9210"): "sntrealtek",
    ("0bda", "9220"): "sntrealtek",
    ("0bda", "9211"): "sntrealtek",
    # JMicron JMS583, JMS562, JMS576, JMS578
    ("152d", "0583"): "sntjmicron",
    ("152d", "0562"): "sntjmicron",
    ("152d", "0576"): "sntjmicron",
    ("152d", "0578"): "sntjmicron",
    # ASMedia ASM2362, ASM2364, ASM2464
    ("174c", "2362"): "sntasmedia",
    ("174c", "2364"): "sntasmedia",
    ("174c", "2464"): "sntasmedia",
}


def _find_usb_parent(sys_dir: Path) -> Path | None:
    """Walk up from a block or scsi device sysfs path to find its USB parent directory."""
    try:
        curr = sys_dir.resolve()
    except OSError:
        return None
    for _ in range(12):
        if curr == curr.parent:
            break
        if (curr / "idVendor").is_file() and (curr / "idProduct").is_file():
            return curr
        curr = curr.parent
    return None


# -- small readers -------------------------------------------------------------


def _read_text(path: Path) -> str | None:
    """One stripped line from sysfs, or None if it is not there to read."""
    try:
        value = path.read_text(encoding="utf-8", errors="replace").strip()
    except OSError:
        return None
    return value or None


def _read_int(path: Path) -> int | None:
    value = _read_text(path)
    if value is None:
        return None
    try:
        return int(value)
    except ValueError:
        return None


def unescape_mount(field: str) -> str:
    """Undo the octal escapes /proc/mounts puts in a path.

    The kernel writes a space as `\\040` and a backslash as `\\134`, so a drive
    mounted at `/mnt/My Backup` arrives as `/mnt/My\\040Backup` and would
    otherwise be shown with the escape in it.
    """
    out: list[str] = []
    i = 0
    while i < len(field):
        if field[i] == "\\" and i + 3 < len(field) + 1:
            chunk = field[i + 1 : i + 4]
            if len(chunk) == 3 and all(c in "01234567" for c in chunk):
                out.append(chr(int(chunk, 8)))
                i += 4
                continue
        out.append(field[i])
        i += 1
    return "".join(out)


def _unwrap(value: Any) -> Any:
    """Strip busctl's variant wrappers, however deeply they nest.

    `busctl --json=short` represents every typed value as
    `{"type": "<signature>", "data": <value>}`, and a `a{sv}` therefore arrives
    as a dict of names to those wrappers. Verified against systemd 257:

        {"type":"a{sv}","data":[{"Features":{"type":"as","data":["..."]}}]}

    Walking it rather than indexing it means a version that wraps one layer
    more or one layer fewer still yields the plain value.
    """
    if isinstance(value, dict):
        if set(value) == {"type", "data"}:
            return _unwrap(value["data"])
        return {key: _unwrap(item) for key, item in value.items()}
    if isinstance(value, list):
        return [_unwrap(item) for item in value]
    return value


def _reply_args(stdout: str) -> list[Any]:
    """The reply arguments of one `busctl --json=short call`, unwrapped.

    A call's reply is `{"type": "<signature>", "data": [arg, ...]}` -- `data`
    is the argument *list*, so a method returning a single `a{sv}` puts it at
    `data[0]`.
    """
    if not stdout.strip():
        # A method that returns nothing -- SmartUpdate -- is a successful call
        # with no reply arguments, and must not be read as a parse failure.
        return []
    doc = json.loads(stdout)
    if not isinstance(doc, dict):
        return []
    data = _unwrap(doc.get("data"))
    if isinstance(data, list):
        return data
    return [data]


def _as_int(value: Any) -> int | None:
    if isinstance(value, bool) or value is None:
        return None
    if isinstance(value, (int, float)):
        return int(value)
    return None


def _kelvin_to_c(value: Any) -> float | None:
    """A udisks2 SMART temperature, which is Kelvin, in degrees.

    0 K is how udisks2 says "no reading", not a drive at absolute zero.
    """
    kelvin = _as_int(value)
    if kelvin is None or kelvin <= 0:
        return None
    return round(kelvin - 273.15, 1)


class StorageService:
    """Reads the machine's drives, and their SMART health if anything can."""

    # The probe walks /sys/block and /proc/mounts and then talks to udisks2 over
    # the system bus; deferred to the first read of the state (services/lazy.py)
    # so that holding this service costs nothing.
    _state = LazyState()

    def __init__(
        self,
        sys_block_root: str = "/sys/block",
        sys_nvme_root: str = "/sys/class/nvme",
        mounts_path: str = "/proc/mounts",
        allow_smartctl: bool | None = None,
    ) -> None:
        self._sys_block = Path(sys_block_root)
        self._sys_nvme = Path(sys_nvme_root)
        self._mounts_path = Path(mounts_path)
        # smartctl needs CAP_SYS_ADMIN for the passthrough command, so running
        # it unprivileged costs a subprocess to be told "Permission denied".
        # Tests override this; nothing else should need to.
        self._allow_smartctl = os.geteuid() == 0 if allow_smartctl is None else allow_smartctl
        self._last_update = time.monotonic()
        # Set by request_refresh, read and cleared by the next probe.
        self._force_next = False
        self._state = StorageState()

    # -- the state ------------------------------------------------------------

    def request_refresh(self) -> None:
        """Ask the next probe to pull a fresh log off each controller.

        For the Refresh button, which rebuilds its view -- and a rebuild calls
        `forget_probes()`, so the state is read again anyway. Calling
        `get_state(force_refresh=True)` first and *then* rebuilding would
        therefore probe twice for one press, which is precisely the defect this
        change removed from SystemService. This says "the next one, not now".
        """
        self._force_next = True

    def _load_state(self) -> None:
        self._probe(force_smart_update=self._force_next)
        self._force_next = False
        self._last_update = time.monotonic()

    def get_state(self, force_refresh: bool = False) -> StorageState:
        """The drives as last read, re-probing when the answer has gone stale.

        The attribute is touched first on purpose: that is what runs the
        deferred first probe, and doing it before the staleness test is what
        keeps a service built ten seconds ago from probing twice in a row.
        """
        state = self._state
        now = time.monotonic()
        if force_refresh or (now - self._last_update > _TTL_SECONDS):
            self._probe(force_smart_update=force_refresh or self._force_next)
            self._force_next = False
            self._last_update = now
            state = self._state
        return state

    def _probe(self, force_smart_update: bool = False) -> None:
        devices = self._read_devices()
        state = StorageState(devices=devices)

        smart, source, reason = self._read_smart(devices, force_update=force_smart_update)
        if source is not None:
            for device in state.devices:
                device.smart = smart.get(device.node)
                # udisks2 reports a controller temperature that sysfs may not
                # expose on every kernel, so it is a fallback rather than an
                # override: a hwmon reading is the more direct one.
                if device.temperature_c is None and device.smart is not None:
                    device.temperature_c = device.smart.temperature_c
        state.smart_source = source
        state.smart_unavailable_reason = reason
        self._state = state

    # -- inventory ------------------------------------------------------------

    def _read_devices(self) -> list[StorageDevice]:
        """Every whole disk the kernel can see, from sysfs alone."""
        try:
            entries = sorted(self._sys_block.iterdir(), key=lambda p: p.name)
        except OSError as exc:
            logger.warning("Cannot list %s: %s", self._sys_block, exc)
            return []

        mounts = self._read_mounts()
        devices: list[StorageDevice] = []
        for entry in entries:
            node = entry.name
            if node.startswith(_VIRTUAL_PREFIXES):
                continue
            sectors = _read_int(entry / "size")
            device = StorageDevice(
                node=node,
                size_bytes=None if sectors is None else sectors * _SECTOR_BYTES,
                rotational=_rotational(entry),
                removable=_read_int(entry / "removable") == 1,
                mountpoints=self._mountpoints_for(entry, mounts),
            )
            self._describe(entry, device)
            devices.append(device)
        return devices

    def _describe(self, sys_dir: Path, device: StorageDevice) -> None:
        """Fill in what the device says about itself."""
        namespace = _NVME_NAMESPACE.match(device.node)
        if namespace is not None:
            controller = self._sys_nvme / namespace.group(1)
            device.model = _read_text(controller / "model")
            device.serial = _read_text(controller / "serial")
            device.firmware = _read_text(controller / "firmware_rev")
            device.link_state = _read_text(controller / "state")
            device.temperature_c = _hwmon_temp(controller)
            device.device_type = "NVMe"
            return

        # SATA/USB: check for USB parent device (e.g. USB-to-NVMe/SATA bridge)
        usb_parent = _find_usb_parent(sys_dir)
        usb_vid = (_read_text(usb_parent / "idVendor") or "").lower() if usb_parent else None
        usb_pid = (_read_text(usb_parent / "idProduct") or "").lower() if usb_parent else None
        usb_mfr = _read_text(usb_parent / "manufacturer") if usb_parent else None
        usb_product = _read_text(usb_parent / "product") if usb_parent else None
        usb_serial = _read_text(usb_parent / "serial") if usb_parent else None

        if usb_parent:
            device.removable = True
            bridge_flag = _USB_NVME_BRIDGES.get((usb_vid or "", usb_pid or ""))
            usb_text = f"{usb_mfr or ''} {usb_product or ''}".upper()
            if bridge_flag:
                device.device_type = "NVMe"
                device.rotational = False
                device.smartctl_device_type = bridge_flag
            elif "NVME" in usb_text or "PCIE" in usb_text:
                device.device_type = "NVMe"
                device.rotational = False
                device.smartctl_device_type = "snt"
            elif "SSD" in usb_text:
                device.device_type = "SSD"
                device.rotational = False
                device.smartctl_device_type = "sat"

        # SATA/USB: the SCSI device beneath the disk carries the strings, and
        # there is no temperature there -- a SATA SSD's comes from the
        # `drivetemp` hwmon driver, which is not loaded by default, or from
        # SMART. The SMART pass fills it in when something answers.
        scsi = sys_dir / "device"
        vendor = _read_text(scsi / "vendor")
        model = _read_text(scsi / "model")
        if vendor and model and vendor.lower() not in {"ata", "nvme"}:
            device.model = f"{vendor} {model}"
        elif model:
            device.model = model
        elif vendor and vendor.lower() not in {"ata", "nvme"}:
            device.model = vendor
        elif usb_product:
            if usb_mfr and usb_mfr.lower() not in {"realtek", "jmicron", "asmedia", "generic"}:
                device.model = f"{usb_mfr} {usb_product}"
            else:
                device.model = usb_product

        device.firmware = _read_text(scsi / "rev")
        device.serial = _read_text(scsi / "serial") or usb_serial

    def _read_mounts(self) -> list[tuple[str, str]]:
        """(device basename, mountpoint) for every real device mount."""
        try:
            raw = self._mounts_path.read_text(encoding="utf-8", errors="replace")
        except OSError as exc:
            logger.debug("Cannot read %s: %s", self._mounts_path, exc)
            return []

        mounts: list[tuple[str, str]] = []
        for line in raw.splitlines():
            fields = line.split()
            if len(fields) < 2 or not fields[0].startswith("/dev/"):
                continue
            mounts.append((os.path.basename(fields[0]), unescape_mount(fields[1])))
        return mounts

    def _mountpoints_for(self, sys_dir: Path, mounts: list[tuple[str, str]]) -> list[str]:
        """Where this disk is mounted, whole or by partition.

        Membership is decided by `/sys/block/<disk>/<partition>` existing, not
        by the partition name starting with the disk name: `sda` would
        otherwise collect every mountpoint belonging to `sdaa`.
        """
        node = sys_dir.name
        found: list[str] = []
        for source, mountpoint in mounts:
            if source != node and not (sys_dir / source).is_dir():
                continue
            if mountpoint not in found:
                found.append(mountpoint)
        return found

    # -- SMART ----------------------------------------------------------------

    def _read_smart(
        self, devices: list[StorageDevice], force_update: bool = False
    ) -> tuple[dict[str, SmartHealth], str | None, str | None]:
        """SMART health per device node, the source that answered, and the
        reason nothing did."""
        if not devices:
            return {}, None, None

        health: dict[str, SmartHealth] = {}
        udisks_answered = False
        reasons: list[str] = []

        if shutil.which("busctl") is None:
            reasons.append("busctl is not installed, so udisks2 cannot be asked")
        else:
            try:
                udisks_health = self._smart_from_udisks(devices, force_update=force_update)
            except _SmartUnavailable as exc:
                reasons.append(str(exc))
            else:
                if udisks_health:
                    health.update(udisks_health)
                    udisks_answered = True
                else:
                    reasons.append("udisks2 reported no SMART data for these drives")

        missing_devices = [d for d in devices if d.node not in health]

        smartctl_answered = False
        if missing_devices:
            if shutil.which("smartctl") is None:
                reasons.append("smartmontools is not installed")
            elif not self._allow_smartctl:
                reasons.append("smartctl needs root, and settuings is not running as root")
            else:
                smartctl_health = self._smart_from_smartctl(missing_devices)
                if smartctl_health:
                    health.update(smartctl_health)
                    smartctl_answered = True
                else:
                    reasons.append("smartctl answered for no drive")

        if udisks_answered and smartctl_answered:
            return health, "udisks2 + smartctl", None
        if udisks_answered:
            return health, "udisks2", None
        if smartctl_answered:
            return health, "smartctl", None

        return {}, None, "; ".join(reasons)

    # -- SMART through udisks2 ------------------------------------------------

    def _busctl(self, *args: str, timeout: float = _BUS_TIMEOUT) -> list[Any]:
        """One `busctl --json=short` call, as its unwrapped reply arguments."""
        try:
            result = subprocess.run(
                ["busctl", "--json=short", *args],
                capture_output=True,
                text=True,
                timeout=timeout,
            )
        except (OSError, subprocess.SubprocessError) as exc:
            raise _SmartUnavailable(f"busctl failed: {exc}") from exc
        if result.returncode != 0:
            detail = (result.stderr or "").strip().splitlines()
            message = detail[-1] if detail else f"busctl exited {result.returncode}"
            raise _SmartUnavailable(message)
        try:
            return _reply_args(result.stdout)
        except (ValueError, KeyError) as exc:
            raise _SmartUnavailable(f"could not read busctl's reply: {exc}") from exc

    def _managed_objects(self) -> dict[str, dict[str, Any]]:
        """Every udisks2 object with every interface's properties, in one call.

        `GetManagedObjects` on the ObjectManager is the whole tree at once:
        walking it by hand would be a Drive lookup and a GetAll per block
        device, which on a three-drive box is seven subprocesses instead of one.
        """
        args = self._busctl(
            "call",
            UDISKS_BUS,
            UDISKS_ROOT,
            "org.freedesktop.DBus.ObjectManager",
            "GetManagedObjects",
        )
        objects = args[0] if args else {}
        if not isinstance(objects, dict):
            raise _SmartUnavailable("udisks2 returned no object tree")
        return objects

    def _smart_from_udisks(
        self, devices: list[StorageDevice], force_update: bool = False
    ) -> dict[str, SmartHealth]:
        objects = self._managed_objects()

        # Which drive object each of our block devices belongs to. udisks2's
        # own Block.Device is the authority on the mapping; the object path's
        # last segment happens to be the node name today, and relying on that
        # would break the day it is escaped differently.
        drive_for_node: dict[str, str] = {}
        for path, interfaces in objects.items():
            block = interfaces.get(IFACE_BLOCK) if isinstance(interfaces, dict) else None
            if not isinstance(block, dict):
                continue
            node = _dbus_bytestring(block.get("Device"))
            drive = block.get("Drive")
            if node and isinstance(drive, str) and drive != "/":
                drive_for_node.setdefault(os.path.basename(node), drive)

        health: dict[str, SmartHealth] = {}
        for device in devices:
            drive_path = drive_for_node.get(device.node)
            if drive_path is None:
                continue
            interfaces = objects.get(drive_path)
            if not isinstance(interfaces, dict):
                continue

            # Enrich device metadata from udisks2 Drive interface
            drive_props = interfaces.get(IFACE_DRIVE)
            if isinstance(drive_props, dict):
                self._enrich_device_from_udisks(device, drive_props)

            nvme = interfaces.get(IFACE_NVME)
            if isinstance(nvme, dict):
                reading = self._nvme_health(drive_path, nvme, force_update=force_update)
            elif isinstance(interfaces.get(IFACE_ATA), dict):
                reading = self._ata_health(
                    interfaces[IFACE_ATA], drive_path=drive_path, force_update=force_update
                )
            else:
                continue
            if reading is not None:
                health[device.node] = reading
        return health

    def _enrich_device_from_udisks(
        self, device: StorageDevice, drive_props: dict[str, Any]
    ) -> None:
        """Fill gaps sysfs left in model, serial, or rotation rate."""
        model = drive_props.get("Model")
        if isinstance(model, str) and model.strip():
            if not device.model or device.model.strip() in (device.node, "SABRENT"):
                vendor = drive_props.get("Vendor")
                if isinstance(vendor, str) and vendor.strip() and vendor.lower() not in model.lower():
                    device.model = f"{vendor.strip()} {model.strip()}"
                else:
                    device.model = model.strip()

        serial = drive_props.get("Serial")
        if isinstance(serial, str) and serial.strip():
            if not device.serial or device.serial in ("012345678931", "123456789012") or device.smartctl_device_type:
                device.serial = serial.strip()

        revision = drive_props.get("Revision")
        if isinstance(revision, str) and revision.strip():
            if not device.firmware or device.firmware in ("1.00", "0.00", "1.0") or device.smartctl_device_type:
                device.firmware = revision.strip()

        rate = _as_int(drive_props.get("RotationRate"))
        if rate == 0:
            device.rotational = False
        elif rate is not None and rate > 0:
            device.rotational = True

    def _nvme_health(
        self, drive_path: str, props: dict[str, Any], force_update: bool = False
    ) -> SmartHealth | None:
        updated = _as_int(props.get("SmartUpdated")) or 0
        age = None if updated <= 0 else max(0.0, time.time() - updated)

        # SmartUpdate is a device command, not a read, so it is only sent when
        # there is nothing cached or the user asked for fresh numbers. Its
        # polkit action is allow_active, so an active local session is not
        # prompted; over SSH it fails, and the cached properties still answer.
        if force_update or updated <= 0 or (age is not None and age > _TTL_SECONDS):
            try:
                self._busctl("call", UDISKS_BUS, drive_path, IFACE_NVME, "SmartUpdate", "a{sv}", "0")
            except _SmartUnavailable as exc:
                logger.debug("SmartUpdate refused for %s: %s", drive_path, exc)
            else:
                props = self._drive_props(drive_path, IFACE_NVME) or props
                updated = _as_int(props.get("SmartUpdated")) or 0
                age = None if updated <= 0 else max(0.0, time.time() - updated)

        warnings = props.get("SmartCriticalWarning")
        reading = SmartHealth(
            power_on_hours=_as_int(props.get("SmartPowerOnHours")),
            temperature_c=_kelvin_to_c(props.get("SmartTemperature")),
            selftest_status=props.get("SmartSelftestStatus") or None,
            critical_warnings=[str(w) for w in warnings] if isinstance(warnings, list) else None,
            updated_age_s=age,
        )
        self._add_nvme_attributes(drive_path, reading)
        return reading

    def _add_nvme_attributes(self, drive_path: str, reading: SmartHealth) -> None:
        """Wear, spare, data volumes and error counts, which are not properties.

        A failure here leaves those fields None and keeps the properties that
        did arrive: half a log is still worth drawing, and the fields that are
        missing say so themselves.
        """
        try:
            args = self._busctl(
                "call", UDISKS_BUS, drive_path, IFACE_NVME, "SmartGetAttributes", "a{sv}", "0"
            )
        except _SmartUnavailable as exc:
            logger.debug("SmartGetAttributes refused for %s: %s", drive_path, exc)
            return
        attrs = args[0] if args else {}
        if not isinstance(attrs, dict):
            return

        reading.percent_used = _as_int(attrs.get("percent_used"))
        reading.available_spare_pct = _as_int(attrs.get("avail_spare"))
        reading.power_cycles = _as_int(attrs.get("power_cycles"))
        reading.unsafe_shutdowns = _as_int(attrs.get("unsafe_shutdowns"))
        reading.media_errors = _as_int(attrs.get("media_errors"))
        reading.error_log_entries = _as_int(attrs.get("num_err_log_entries"))
        written = _as_int(attrs.get("total_data_written"))
        read = _as_int(attrs.get("total_data_read"))
        reading.data_written_bytes = None if written is None else written * _NVME_DATA_UNIT
        reading.data_read_bytes = None if read is None else read * _NVME_DATA_UNIT

    def _ata_health(
        self,
        props: dict[str, Any],
        drive_path: str | None = None,
        force_update: bool = False,
    ) -> SmartHealth | None:
        """A SATA drive's health from udisks2's Drive.Ata interface.

        **Unverified on hardware.** This machine has three NVMe drives and no
        SATA one, so this path has only ever run against a fake. It is the same
        interface and the same fallback chain, and the fields it cannot fill
        stay None, so the worst case is a sparser row rather than a wrong one.
        """
        if not props.get("SmartEnabled", True):
            return None
        updated = _as_int(props.get("SmartUpdated")) or 0
        age = None if updated <= 0 else max(0.0, time.time() - updated)

        if drive_path and (force_update or updated <= 0 or (age is not None and age > _TTL_SECONDS)):
            try:
                self._busctl("call", UDISKS_BUS, drive_path, IFACE_ATA, "SmartUpdate", "a{sv}", "0")
            except _SmartUnavailable as exc:
                logger.debug("SmartUpdate refused for %s: %s", drive_path, exc)
            else:
                props = self._drive_props(drive_path, IFACE_ATA) or props
                updated = _as_int(props.get("SmartUpdated")) or 0
                age = None if updated <= 0 else max(0.0, time.time() - updated)

        failing = props.get("SmartFailing")
        seconds = _as_int(props.get("SmartPowerOnSeconds"))
        temperature = props.get("SmartTemperature")
        return SmartHealth(
            power_on_hours=None if seconds is None else seconds // 3600,
            temperature_c=_kelvin_to_c(temperature),
            critical_warnings=None if failing is None else (["failing"] if failing else []),
            error_log_entries=_as_int(props.get("SmartNumBadSectors")),
            updated_age_s=age,
        )

    def _drive_props(self, drive_path: str, interface: str) -> dict[str, Any] | None:
        try:
            args = self._busctl(
                "call",
                UDISKS_BUS,
                drive_path,
                "org.freedesktop.DBus.Properties",
                "GetAll",
                "s",
                interface,
            )
        except _SmartUnavailable:
            return None
        props = args[0] if args else None
        return props if isinstance(props, dict) else None

    # -- SMART through smartctl -----------------------------------------------

    def _smart_from_smartctl(self, devices: list[StorageDevice]) -> dict[str, SmartHealth]:
        health: dict[str, SmartHealth] = {}
        for device in devices:
            candidates: list[str | None] = []
            if device.smartctl_device_type:
                candidates.append(device.smartctl_device_type)
            if (
                device.removable
                or (device.model and "USB" in device.model.upper())
                or device.smartctl_device_type
            ):
                candidates.extend(["snt", "sntrealtek", "sntjmicron", "sntasmedia", "sat", None])
            else:
                candidates.extend([None, "snt", "sat"])

            seen: set[str | None] = set()
            ordered_candidates: list[str | None] = []
            for c in candidates:
                if c not in seen:
                    seen.add(c)
                    ordered_candidates.append(c)

            for flag in ordered_candidates:
                cmd = ["smartctl", "--json=c", "-a"]
                if flag:
                    cmd.extend(["-d", flag])
                cmd.append(f"/dev/{device.node}")

                try:
                    result = subprocess.run(
                        cmd,
                        capture_output=True,
                        text=True,
                        timeout=_SMARTCTL_TIMEOUT,
                    )
                except (OSError, subprocess.SubprocessError) as exc:
                    logger.debug("smartctl failed for %s (%s): %s", device.node, flag, exc)
                    continue

                try:
                    doc = json.loads(result.stdout or "{}")
                except ValueError:
                    continue

                reading = _smartctl_health(doc)
                if reading is not None:
                    health[device.node] = reading
                    self._enrich_device_from_smartctl(device, doc, flag)
                    break

        return health

    def _enrich_device_from_smartctl(
        self, device: StorageDevice, doc: dict[str, Any], flag: str | None
    ) -> None:
        """Update device metadata (model, serial, rotational, device_type) from smartctl identify."""
        if flag:
            device.smartctl_device_type = flag

        model_name = doc.get("model_name")
        if isinstance(model_name, str) and model_name.strip():
            if not device.model or device.model.strip() in (device.node, "SABRENT"):
                device.model = model_name.strip()

        serial = doc.get("serial_number")
        if not device.serial and isinstance(serial, str) and serial.strip():
            device.serial = serial.strip()

        firmware = doc.get("firmware_version")
        if not device.firmware and isinstance(firmware, str) and firmware.strip():
            device.firmware = firmware.strip()

        rot_rate = _as_int(doc.get("rotation_rate"))
        if rot_rate == 0:
            device.rotational = False
        elif rot_rate is not None and rot_rate > 0:
            device.rotational = True

        device_info = doc.get("device")
        protocol = device_info.get("protocol") if isinstance(device_info, dict) else None
        dev_type = device_info.get("type") if isinstance(device_info, dict) else None
        is_nvme = (
            "nvme_smart_health_information_log" in doc
            or (isinstance(protocol, str) and protocol.lower() == "nvme")
            or (isinstance(dev_type, str) and "snt" in dev_type.lower())
        )
        if is_nvme:
            device.device_type = "NVMe"
            device.rotational = False
        elif rot_rate == 0 or (device.model and "SSD" in device.model.upper()):
            if not device.device_type:
                device.device_type = "SSD"
            device.rotational = False


class _SmartUnavailable(Exception):
    """Something between here and the SMART log is missing or refused."""


def _smartctl_health(doc: dict[str, Any]) -> SmartHealth | None:
    """One smartctl --json document as a health reading, NVMe or ATA."""
    log = doc.get("nvme_smart_health_information_log")
    if isinstance(log, dict):
        warning = _as_int(log.get("critical_warning"))
        written = _as_int(log.get("data_units_written"))
        read = _as_int(log.get("data_units_read"))
        return SmartHealth(
            percent_used=_as_int(log.get("percentage_used")),
            available_spare_pct=_as_int(log.get("available_spare")),
            power_on_hours=_as_int(log.get("power_on_hours")),
            power_cycles=_as_int(log.get("power_cycles")),
            data_written_bytes=None if written is None else written * _NVME_DATA_UNIT,
            data_read_bytes=None if read is None else read * _NVME_DATA_UNIT,
            media_errors=_as_int(log.get("media_errors")),
            unsafe_shutdowns=_as_int(log.get("unsafe_shutdowns")),
            error_log_entries=_as_int(log.get("num_err_log_entries")),
            # smartctl gives this one as a bitfield, where udisks2 names the
            # bits. Only "set" and "clear" survive the difference.
            critical_warnings=None if warning is None else (["critical"] if warning else []),
            temperature_c=(
                _as_int(log.get("temperature"))
                if log.get("temperature") is not None
                else _as_int((doc.get("temperature") or {}).get("current"))
            ),
        )

    # ATA: the same fields exist, spread over the attribute table. Unverified
    # on hardware for the same reason as _ata_health.
    if "ata_smart_attributes" not in doc and "power_on_time" not in doc:
        return None
    attributes = {}
    table = (doc.get("ata_smart_attributes") or {}).get("table") or []
    for row in table:
        if isinstance(row, dict) and "id" in row:
            attributes[_as_int(row.get("id"))] = row
    lbas = (attributes.get(241) or {}).get("raw", {}).get("value")
    return SmartHealth(
        power_on_hours=_as_int((doc.get("power_on_time") or {}).get("hours")),
        power_cycles=_as_int(doc.get("power_cycle_count")),
        temperature_c=_as_int((doc.get("temperature") or {}).get("current")),
        # Attribute 241 counts 512-byte logical blocks written.
        data_written_bytes=None if _as_int(lbas) is None else _as_int(lbas) * _SECTOR_BYTES,
        critical_warnings=(
            None
            if doc.get("smart_status") is None
            else ([] if (doc["smart_status"] or {}).get("passed") else ["failing"])
        ),
    )


def _dbus_bytestring(value: Any) -> str | None:
    """udisks2's `ay` device path, which arrives as bytes with a NUL on the end."""
    if isinstance(value, str):
        return value.rstrip("\x00") or None
    if isinstance(value, list):
        try:
            raw = bytes(int(b) for b in value)
        except (TypeError, ValueError):
            return None
        return raw.split(b"\x00", 1)[0].decode("utf-8", "replace") or None
    return None


def _rotational(sys_dir: Path) -> bool | None:
    value = _read_int(sys_dir / "queue" / "rotational")
    return None if value is None else value == 1


def _hwmon_temp(controller: Path) -> float | None:
    """An NVMe controller's temperature, from the hwmon node it links itself.

    The controller directory contains its own `hwmonN`, so there is no matching
    of hwmon `name` files against device names: the link is the answer.
    Composite (`temp1`) is the one the drive reports as its own.
    """
    try:
        nodes = sorted(controller.glob("hwmon*"))
    except OSError:
        return None
    for node in nodes:
        milli = _read_int(node / "temp1_input")
        if milli is not None:
            return round(milli / 1000.0, 1)
    return None
