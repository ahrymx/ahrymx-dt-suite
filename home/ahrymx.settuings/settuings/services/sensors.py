"""Temperatures and fan speeds, from lm-sensors when it is there and from the
kernel's own hwmon nodes when it is not.

`sensors -j` is preferred because lm-sensors knows the chip-specific labels --
"Package id 0", "Tctl", "Composite" -- that sysfs leaves as `temp1`. It is not
required: `/sys/class/hwmon` carries the same readings on any kernel, so this
page works on a machine where nobody has installed lm-sensors, which is most
fresh installs.

This duplicates work that `home/ahrymx.waybar/scripts/cpu-sensors.py` also does,
and that is correct rather than an oversight. The waybar script is installed on
its own into `~/.config/waybar/scripts` and is run by the bar with nothing but
python3 on its PATH -- it cannot import settuings, and packages in this repo do
not reach into each other's internals. The shared thing is the kernel
interface, not the code.
"""

from __future__ import annotations

import json
import logging
import shutil
import subprocess
import time
from collections import Counter
from pathlib import Path
from typing import Any

from settuings.core.models import SensorReading, SensorState
from settuings.services.lazy import LazyState

logger = logging.getLogger(__name__)

_TTL_SECONDS = 3.0
_SENSORS_TIMEOUT = 2.0

HWMON_ROOT = "/sys/class/hwmon"

# Chips whose "temperature" is not a temperature anybody wants on a
# diagnostics page: acpitz on many boards reads a constant 27.8, and the
# virtual thermal zones duplicate readings the real chips already gave.
_BORING_CHIPS = {"acpitz"}

# A threshold outside this range is not a threshold. NVMe controllers report a
# per-sensor `temp2_max` of 65261.8 °C -- an unset 16-bit field in Kelvin that
# the kernel converts faithfully -- and printing "82.8 / 65261.8" next to a
# reading makes the real limits beside it look equally made up.
_PLAUSIBLE_C = (-50.0, 250.0)


def _read_text(path: Path) -> str | None:
    try:
        return path.read_text(encoding="utf-8", errors="replace").strip() or None
    except OSError:
        return None


def _read_float(path: Path) -> float | None:
    raw = _read_text(path)
    if raw is None:
        return None
    try:
        return float(raw)
    except ValueError:
        return None


def _plausible(celsius: float | None) -> float | None:
    """A temperature threshold, or None when the chip left the field unset."""
    if celsius is None:
        return None
    low, high = _PLAUSIBLE_C
    return celsius if low <= celsius <= high else None


class SensorService:
    """Every temperature and fan reading the machine offers."""

    # One `sensors -j` subprocess, or a walk of /sys/class/hwmon; deferred to
    # the first read of the state (services/lazy.py).
    _state = LazyState()

    def __init__(self, hwmon_root: str = HWMON_ROOT, prefer_lm_sensors: bool = True) -> None:
        self._hwmon_root = Path(hwmon_root)
        self._prefer_lm_sensors = prefer_lm_sensors
        self._last_update = time.monotonic()
        self._state = SensorState()

    def _load_state(self) -> None:
        self._state = self._probe()
        self._last_update = time.monotonic()

    def get_state(self, force_refresh: bool = False) -> SensorState:
        """The readings as last taken, re-probing when they have gone stale.

        Touching the attribute first runs the deferred probe, so a service
        built and then read a minute later probes once and not twice.
        """
        state = self._state
        now = time.monotonic()
        if force_refresh or (now - self._last_update > _TTL_SECONDS):
            state = self._state = self._probe()
            self._last_update = now
        return state

    def _probe(self) -> SensorState:
        if self._prefer_lm_sensors and shutil.which("sensors") is not None:
            readings = self._from_lm_sensors()
            if readings:
                return SensorState(readings=readings, source="lm-sensors")

        readings = self._from_hwmon()
        if readings:
            return SensorState(readings=readings, source="hwmon")

        reason = (
            "no hwmon chip reported a temperature or a fan"
            if self._hwmon_root.exists()
            else f"{self._hwmon_root} does not exist on this kernel"
        )
        return SensorState(unavailable_reason=reason)

    # -- lm-sensors -----------------------------------------------------------

    def _from_lm_sensors(self) -> list[SensorReading]:
        try:
            result = subprocess.run(
                ["sensors", "-j"],
                capture_output=True,
                text=True,
                timeout=_SENSORS_TIMEOUT,
            )
        except (OSError, subprocess.SubprocessError) as exc:
            logger.debug("sensors -j failed: %s", exc)
            return []
        try:
            doc = json.loads(result.stdout or "{}")
        except ValueError as exc:
            # lm-sensors has shipped versions that emit trailing commas, which
            # is why a parse failure falls through to hwmon rather than being
            # reported as "no sensors".
            logger.debug("sensors -j is not valid JSON: %s", exc)
            return []
        return _parse_lm_sensors(doc)

    # -- hwmon ----------------------------------------------------------------

    def _from_hwmon(self) -> list[SensorReading]:
        try:
            chips = sorted(self._hwmon_root.glob("hwmon*"))
        except OSError as exc:
            logger.debug("Cannot list %s: %s", self._hwmon_root, exc)
            return []

        # Three NVMe controllers all call themselves "nvme", and three
        # identical chip headings over three different temperatures is a table
        # nobody can read. The device the hwmon node links to is what tells
        # them apart, and it is only worth showing when it has to be.
        found: list[tuple[str, str | None, Path]] = []
        for chip_dir in chips:
            name = _read_text(chip_dir / "name") or chip_dir.name
            if name in _BORING_CHIPS:
                continue
            found.append((name, _hwmon_device_name(chip_dir), chip_dir))

        repeated = Counter(name for name, _, _ in found)
        readings: list[SensorReading] = []
        for name, device, chip_dir in found:
            chip = name if repeated[name] == 1 or not device else f"{name} ({device})"
            readings.extend(_hwmon_chip(chip_dir, chip))
        return readings


def _hwmon_chip(chip_dir: Path, chip: str) -> list[SensorReading]:
    """One chip's temperature and fan channels.

    A chip with no `temp*_input` and no `fan*_input` contributes nothing --
    plenty of hwmon nodes are voltage or power monitors, and an empty chip
    heading is worse than no heading.
    """
    readings: list[SensorReading] = []
    try:
        inputs = sorted(chip_dir.glob("temp*_input")) + sorted(chip_dir.glob("fan*_input"))
    except OSError:
        return readings

    for path in inputs:
        channel = path.name.rsplit("_", 1)[0]
        is_fan = channel.startswith("fan")
        raw = _read_float(path)
        if raw is None:
            continue
        label = _read_text(chip_dir / f"{channel}_label") or channel
        if is_fan:
            readings.append(
                SensorReading(chip=chip, label=label, kind="fan", value=raw, unit="RPM")
            )
            continue
        high = _read_float(chip_dir / f"{channel}_max")
        crit = _read_float(chip_dir / f"{channel}_crit")
        readings.append(
            SensorReading(
                chip=chip,
                label=label,
                kind="temp",
                # hwmon reports milli-degrees; lm-sensors reports degrees.
                value=round(raw / 1000.0, 1),
                unit="°C",
                high=_plausible(None if high is None else round(high / 1000.0, 1)),
                critical=_plausible(None if crit is None else round(crit / 1000.0, 1)),
            )
        )
    return readings


def _parse_lm_sensors(doc: Any) -> list[SensorReading]:
    """`sensors -j` as a flat list of readings.

    The shape is chip -> feature -> subfeature -> number, where the subfeature
    names are the hwmon ones (`temp1_input`, `fan2_input`, `temp1_crit`) and
    the feature name is the label lm-sensors knows for the channel. "Adapter"
    is a string sitting at feature level, which is why the type is tested
    rather than assumed.
    """
    if not isinstance(doc, dict):
        return []
    readings: list[SensorReading] = []
    for chip, features in doc.items():
        if not isinstance(features, dict) or chip.split("-")[0] in _BORING_CHIPS:
            continue
        for label, subfeatures in features.items():
            if not isinstance(subfeatures, dict):
                continue
            for name, value in subfeatures.items():
                if not isinstance(value, (int, float)) or isinstance(value, bool):
                    continue
                if name.startswith("temp") and name.endswith("_input"):
                    channel = name.rsplit("_", 1)[0]
                    readings.append(
                        SensorReading(
                            chip=chip,
                            label=label,
                            kind="temp",
                            value=round(float(value), 1),
                            unit="°C",
                            high=_plausible(_number(subfeatures.get(f"{channel}_max"))),
                            critical=_plausible(_number(subfeatures.get(f"{channel}_crit"))),
                        )
                    )
                elif name.startswith("fan") and name.endswith("_input"):
                    readings.append(
                        SensorReading(
                            chip=chip, label=label, kind="fan", value=float(value), unit="RPM"
                        )
                    )
    return readings


def _hwmon_device_name(chip_dir: Path) -> str | None:
    """What the hwmon node is attached to, e.g. "nvme1" for /sys/class/nvme/nvme1."""
    try:
        return chip_dir.joinpath("device").resolve(strict=True).name or None
    except OSError:
        return None


def _number(value: Any) -> float | None:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return None
    return round(float(value), 1)
