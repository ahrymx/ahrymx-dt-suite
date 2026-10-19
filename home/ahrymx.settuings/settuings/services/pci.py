"""What is on the PCI bus, read from sysfs and named by lspci if it is there.

Two sources, and the split is the same one `StorageService` makes for SMART:
the free source answers the question, the optional one makes the answer
readable.

1. **`/sys/bus/pci/devices/<slot>/`** -- every device, with its `class`,
   `vendor`, `device`, `revision` and a `driver` symlink. Unprivileged file
   reading, no tool, no daemon, so this half fills in on any machine. It is
   the whole device list.
2. **`lspci -mm`** -- the vendor and device *names*. sysfs gives hex ids, and
   `8086:43ed` is not a thing anybody recognises; `pciutils` resolves it
   against `/usr/share/misc/pci.ids`. This is the only part that needs a
   package installed, so it is the only part that can be missing, and when it
   is the table shows ids and says why.

That ordering is deliberate and is the opposite of what `lspci`-first would
give: a machine with no `pciutils` would show an empty page, when the kernel
had the device list all along.

**The class name never comes from lspci.** The base class byte is a number
defined by the PCI spec, not by a database, so `_BASE_CLASSES` below is the
whole table and it cannot go stale in a way that matters -- an unknown code
prints as `Class 0x13` rather than guessing. That keeps the grouping (which is
what the page is sorted by) working even when the names are missing, so the
table does not reorder itself depending on whether a package is installed.

`lspci -mm` is a quoted, one-line-per-device format:

    00:1f.3 "Audio device" "Intel Corporation" "Alder Lake PCH Audio" -r11 ...

It is parsed with `shlex.split`, positionally, tolerating a short line, and
only the vendor and device names are taken from it. Nothing here depends on
the field count, because this format was not verified against a live `lspci`
in the environment this was written in -- the sysfs half was.
"""

from __future__ import annotations

import logging
import shlex
import shutil
import subprocess
from pathlib import Path

from settuings.core.models import PciDevice, PciState
from settuings.services.lazy import LazyState

logger = logging.getLogger(__name__)

PCI_DEVICES = Path("/sys/bus/pci/devices")
"""Tests point this at a tmp_path."""

_LSPCI_TIMEOUT = 2.0

# The base class byte, from the PCI spec. Unknown codes are rendered as hex
# rather than dropped: a device with no name is still a device on the bus.
_BASE_CLASSES: dict[int, str] = {
    0x00: "Unclassified",
    0x01: "Mass storage",
    0x02: "Network",
    0x03: "Display",
    0x04: "Multimedia",
    0x05: "Memory",
    0x06: "Bridge",
    0x07: "Communication",
    0x08: "System peripheral",
    0x09: "Input",
    0x0A: "Docking station",
    0x0B: "Processor",
    0x0C: "Serial bus",
    0x0D: "Wireless",
    0x0E: "Intelligent controller",
    0x0F: "Satellite communication",
    0x10: "Encryption",
    0x11: "Signal processing",
    0x12: "Processing accelerator",
    0x13: "Non-essential instrumentation",
    0x40: "Coprocessor",
}

# Sort order for the table: the things somebody is looking for, first. Anything
# not named here sorts after these, by class code, so the order is total and
# does not depend on which names resolved.
_CLASS_ORDER: tuple[int, ...] = (0x01, 0x0C, 0x02, 0x0D, 0x03, 0x04, 0x05, 0x06)


def class_name(base_class: int) -> str:
    """The spec's name for a base class, or its hex code when it has none."""
    return _BASE_CLASSES.get(base_class, f"Class 0x{base_class:02x}")


def _read_hex(path: Path) -> int | None:
    """A sysfs `0x8086` field as an int, or None when it is not readable."""
    try:
        text = path.read_text(encoding="utf-8").strip()
    except OSError:
        return None
    try:
        return int(text, 16)
    except ValueError:
        return None


def _driver_of(device_dir: Path) -> str | None:
    """The bound kernel module, from the `driver` symlink, or None.

    `Path.resolve()` on a missing symlink returns the path itself rather than
    raising, so a device with no driver would otherwise come back named
    "driver" -- which is what a `readlink -f` in a shell gives you too.
    """
    link = device_dir / "driver"
    if not link.is_symlink():
        return None
    try:
        return link.resolve().name
    except OSError:
        return None


def parse_lspci_mm(output: str) -> dict[str, tuple[str | None, str | None]]:
    """Slot -> (vendor name, device name), from `lspci -mm` output.

    Positional and forgiving: fields after the third are revisions, subsystem
    vendor and subsystem device, none of which this page shows. A line that
    does not split into at least four fields contributes nothing rather than
    raising, because one odd line must not cost the other twenty-six their
    names.
    """
    names: dict[str, tuple[str | None, str | None]] = {}
    for line in output.splitlines():
        line = line.strip()
        if not line:
            continue
        try:
            fields = shlex.split(line)
        except ValueError:
            logger.debug("unparsable lspci line: %r", line)
            continue
        if len(fields) < 4:
            continue
        slot, _class_name, vendor, device = fields[0], fields[1], fields[2], fields[3]
        names[slot] = (vendor or None, device or None)
    return names


class PciService:
    """The PCI bus: what is plugged into it and which driver claimed it."""

    _state = LazyState()

    def __init__(self) -> None:
        self._state = PciState()

    # -- the probe -----------------------------------------------------------

    def _load_state(self) -> None:
        devices = self._read_sysfs()
        names, source, reason = self._read_names()

        if names:
            for device in devices:
                # Matched on the short slot: sysfs directory names carry the
                # `0000:` domain and lspci's do not, unless it was asked with
                # -D. Both spellings are tried so either works.
                pair = names.get(device.short_slot) or names.get(device.slot)
                if pair is not None:
                    device.vendor_name, device.device_name = pair

        devices.sort(key=_sort_key)
        self._state = PciState(
            devices=devices,
            name_source=source,
            name_unavailable_reason=reason,
        )

    def _read_sysfs(self) -> list[PciDevice]:
        """Every device under /sys/bus/pci/devices, as far as each is readable.

        A device whose `class`, `vendor` or `device` cannot be read is skipped:
        those three are what the row *is*, and a row of three dashes with a
        slot on it tells nobody anything. A missing revision or driver is a
        gap in a row that still says something, so those stay None.
        """
        devices: list[PciDevice] = []
        try:
            entries = sorted(PCI_DEVICES.iterdir())
        except OSError as error:
            logger.debug("no PCI bus at %s: %s", PCI_DEVICES, error)
            return devices

        for entry in entries:
            if not entry.is_dir():
                continue
            class_code = _read_hex(entry / "class")
            vendor_id = _read_hex(entry / "vendor")
            device_id = _read_hex(entry / "device")
            if class_code is None or vendor_id is None or device_id is None:
                logger.debug("skipping unreadable PCI device %s", entry.name)
                continue
            devices.append(
                PciDevice(
                    slot=entry.name,
                    class_code=class_code,
                    vendor_id=vendor_id,
                    device_id=device_id,
                    revision=_read_hex(entry / "revision"),
                    driver=_driver_of(entry),
                )
            )
        return devices

    def _read_names(self) -> tuple[dict[str, tuple[str | None, str | None]], str | None, str | None]:
        """The lspci name table, or an empty one and the reason it is empty."""
        if shutil.which("lspci") is None:
            return {}, None, "lspci is not installed (apt install pciutils)"
        try:
            result = subprocess.run(
                ["lspci", "-mm"],
                capture_output=True,
                text=True,
                timeout=_LSPCI_TIMEOUT,
                check=False,
            )
        except (OSError, subprocess.SubprocessError) as error:
            return {}, None, f"lspci could not be run: {error}"
        if result.returncode != 0:
            detail = (result.stderr or "").strip() or f"exit {result.returncode}"
            return {}, None, f"lspci failed: {detail}"

        names = parse_lspci_mm(result.stdout)
        if not names:
            return {}, None, "lspci produced nothing this could read"
        return names, "lspci", None

    # -- what the view asks --------------------------------------------------

    def get_state(self) -> PciState:
        """The bus, read once on the first ask.

        No TTL and no `force_refresh`, unlike `SensorService` and
        `AudioService`: those answer questions whose answer changes while you
        watch, and a stale reading is a wrong reading. The PCI bus does not
        change without a reboot, and the one thing that would stale this page
        -- entering it again -- already re-reads it, because `forget_probes()`
        runs on every rebuild. A `force_refresh` here would probe twice for one
        Refresh press, which is the defect `StorageService.request_refresh`
        exists to avoid.
        """
        return self._state

    def grouped(self) -> list[tuple[str, list[PciDevice]]]:
        """The devices as the page draws them: one group per class, in order."""
        groups: dict[int, list[PciDevice]] = {}
        for device in self._state.devices:
            groups.setdefault(device.base_class, []).append(device)
        return [
            (class_name(base), groups[base])
            for base in sorted(groups, key=_class_rank)
        ]


def _class_rank(base_class: int) -> tuple[int, int]:
    """Interesting classes first, then everything else by code."""
    if base_class in _CLASS_ORDER:
        return (0, _CLASS_ORDER.index(base_class))
    return (1, base_class)


def _sort_key(device: PciDevice) -> tuple[tuple[int, int], str]:
    return (_class_rank(device.base_class), device.slot)
