"""SensorService: lm-sensors when it is installed, hwmon when it is not.

Both paths are exercised against fakes, because the readings on this machine
are whatever the container's hardware happens to be doing -- and the point of
the tests is the parsing and the filtering, not the temperature.

Mutants applied to settuings/services/sensors.py, suite run, file restored.
Counts measured, not guessed:

    hwmon readings not divided by 1000                         1 failure
    a chip with no temp*_input or fan*_input still gets a row  1
    the implausible-threshold guard removed                    2
    repeated chip names left ambiguous                         2
    lm-sensors preferred even when `sensors` is absent         1
    a fan reading classified as a temperature                  1
    "Adapter" (a string, not a dict) read as a feature         2

The 2s are this file plus one assertion each in `test_ui_diagnostics`, which
draws the sensor table from a fake hwmon tree of its own.
"""

from __future__ import annotations

import json
import subprocess
from pathlib import Path

from settuings.services.sensors import SensorService

# What `sensors -j` prints on a box with a CPU package sensor and a case fan.
# Note "Adapter": a string sitting where every other value is a dict.
_SENSORS_JSON = {
    "coretemp-isa-0000": {
        "Adapter": "ISA adapter",
        "Package id 0": {
            "temp1_input": 51.0,
            "temp1_max": 84.0,
            "temp1_crit": 100.0,
        },
        "Core 0": {"temp2_input": 42.0, "temp2_max": 84.0, "temp2_crit": 100.0},
    },
    "nct6798-isa-0290": {
        "Adapter": "ISA adapter",
        "fan2": {"fan2_input": 931.0},
        # An unset NVMe-style threshold, which must not be shown.
        "SYSTIN": {"temp1_input": 34.0, "temp1_max": 65261.8},
    },
    "acpitz-acpi-0": {"temp1": {"temp1_input": 27.8}},
}


def _write(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")


def _hwmon_tree(tmp_path: Path) -> Path:
    """Two NVMe controllers both calling themselves "nvme", plus a voltage chip."""
    root = tmp_path / "hwmon"

    for index, (controller, composite) in enumerate(
        (("nvme0", "31850"), ("nvme1", "37850")), start=1
    ):
        chip = root / f"hwmon{index}"
        _write(chip / "name", "nvme\n")
        _write(chip / "temp1_input", f"{composite}\n")
        _write(chip / "temp1_label", "Composite\n")
        _write(chip / "temp1_crit", "84850\n")
        # The unset per-sensor maximum a real NVMe reports.
        _write(chip / "temp2_input", "41850\n")
        _write(chip / "temp2_label", "Sensor 2\n")
        _write(chip / "temp2_max", "65261850\n")
        # What tells the two chips apart: the device each links to.
        device = tmp_path / "sys" / "class" / "nvme" / controller
        device.mkdir(parents=True)
        (chip / "device").symlink_to(device)

    # A power monitor: no temperature, no fan, nothing to say.
    _write(root / "hwmon9" / "name", "BAT0\n")
    _write(root / "hwmon9" / "in0_input", "11800\n")

    # And a fan, to prove a fan is not reported in degrees.
    _write(root / "hwmon4" / "name", "nct6798\n")
    _write(root / "hwmon4" / "fan2_input", "931\n")
    _write(root / "hwmon4" / "fan2_label", "Chassis\n")
    return root


# -- hwmon ---------------------------------------------------------------------


def test_hwmon_readings_are_milli_degrees(tmp_path, monkeypatch):
    """31850 is 31.9 C. Taken raw it is a drive at 31,850 degrees."""
    monkeypatch.setattr("shutil.which", lambda _cmd: None)
    state = SensorService(hwmon_root=str(_hwmon_tree(tmp_path))).get_state()

    assert state.source == "hwmon"
    composites = [r for r in state.readings if r.label == "Composite"]
    assert sorted(r.value for r in composites) == [31.9, 37.9]
    assert all(r.unit == "°C" for r in composites)
    # 84850 milli-degrees. round(84.85, 1) is 84.8: 84.85 has no exact float,
    # and the nearest one is below the midpoint.
    assert all(r.critical == 84.8 for r in composites)


def test_a_chip_with_nothing_to_report_gets_no_rows(tmp_path, monkeypatch):
    """Plenty of hwmon nodes are voltage or power monitors.

    An empty chip heading is worse than no heading: it reads as a sensor that
    failed rather than as a chip that was never a thermometer.
    """
    monkeypatch.setattr("shutil.which", lambda _cmd: None)
    state = SensorService(hwmon_root=str(_hwmon_tree(tmp_path))).get_state()
    assert not [r for r in state.readings if r.chip == "BAT0"]


def test_an_unset_threshold_is_not_shown(tmp_path, monkeypatch):
    """65261.8 is an unset 16-bit field in Kelvin, not a limit.

    Printed beside a reading it makes the real limits next to it look equally
    invented, which is the whole reason it is dropped rather than passed on.
    """
    monkeypatch.setattr("shutil.which", lambda _cmd: None)
    state = SensorService(hwmon_root=str(_hwmon_tree(tmp_path))).get_state()
    sensor_2 = [r for r in state.readings if r.label == "Sensor 2"]
    assert sensor_2, "the fixture declares a temp2 channel"
    assert all(r.high is None for r in sensor_2)


def test_two_chips_with_the_same_name_are_told_apart(tmp_path, monkeypatch):
    """Three NVMe controllers all call themselves "nvme".

    Three identical headings over three different temperatures is a table
    nobody can read, so the device each hwmon node links to is appended -- and
    only when it has to be, which is why the fan chip keeps its plain name.
    """
    monkeypatch.setattr("shutil.which", lambda _cmd: None)
    state = SensorService(hwmon_root=str(_hwmon_tree(tmp_path))).get_state()

    chips = {r.chip for r in state.readings}
    assert "nvme (nvme0)" in chips
    assert "nvme (nvme1)" in chips
    assert "nvme" not in chips
    # One of a kind, so it is not decorated.
    assert "nct6798" in chips


def test_a_fan_is_rpm_and_not_a_temperature(tmp_path, monkeypatch):
    monkeypatch.setattr("shutil.which", lambda _cmd: None)
    state = SensorService(hwmon_root=str(_hwmon_tree(tmp_path))).get_state()

    fans = [r for r in state.readings if r.kind == "fan"]
    assert len(fans) == 1
    assert fans[0].label == "Chassis"
    # Not divided by 1000, and not labelled in degrees.
    assert fans[0].value == 931.0
    assert fans[0].unit == "RPM"
    assert fans[0].display == "931 RPM"


def test_an_absent_hwmon_root_says_so(tmp_path, monkeypatch):
    monkeypatch.setattr("shutil.which", lambda _cmd: None)
    state = SensorService(hwmon_root=str(tmp_path / "nope")).get_state()

    assert state.readings == []
    assert state.source is None
    assert "does not exist" in (state.unavailable_reason or "")


# -- lm-sensors ----------------------------------------------------------------


def _with_sensors(monkeypatch, payload: object) -> None:
    monkeypatch.setattr("shutil.which", lambda cmd: "/usr/bin/sensors" if cmd == "sensors" else None)

    def run(cmd, **_kwargs):
        assert cmd[:2] == ["sensors", "-j"]
        text = payload if isinstance(payload, str) else json.dumps(payload)
        return subprocess.CompletedProcess(cmd, 0, text, "")

    monkeypatch.setattr("subprocess.run", run)


def test_lm_sensors_is_preferred_and_parsed(tmp_path, monkeypatch):
    """It knows the labels sysfs leaves as `temp1`, which is why it wins."""
    _with_sensors(monkeypatch, _SENSORS_JSON)
    state = SensorService(hwmon_root=str(_hwmon_tree(tmp_path))).get_state()

    assert state.source == "lm-sensors"
    by_label = {r.label: r for r in state.readings}
    assert by_label["Package id 0"].value == 51.0
    assert by_label["Package id 0"].high == 84.0
    assert by_label["Package id 0"].critical == 100.0
    # Degrees already, so no division: a /1000 here would read 0.1.
    assert by_label["Core 0"].value == 42.0
    assert by_label["fan2"].kind == "fan"
    assert by_label["fan2"].value == 931.0
    # The same unset threshold, filtered the same way.
    assert by_label["SYSTIN"].high is None
    # "Adapter" is a string where every other value is a dict, and reading it
    # as a feature is a TypeError rather than a missing row.
    assert "Adapter" not in by_label


def test_acpitz_is_left_out_of_both_sources(tmp_path, monkeypatch):
    """It reads a near-constant on most boards and duplicates nothing useful."""
    _with_sensors(monkeypatch, _SENSORS_JSON)
    state = SensorService(hwmon_root=str(_hwmon_tree(tmp_path))).get_state()
    assert not [r for r in state.readings if r.chip.startswith("acpitz")]


def test_unparseable_sensors_output_falls_through_to_hwmon(tmp_path, monkeypatch):
    """lm-sensors has shipped versions whose -j output is not valid JSON.

    Falling through means a machine with a broken `sensors` still gets its
    readings, rather than being told it has no thermal sensors at all.
    """
    _with_sensors(monkeypatch, "{not json,}")
    state = SensorService(hwmon_root=str(_hwmon_tree(tmp_path))).get_state()

    assert state.source == "hwmon"
    assert state.readings


def test_sensors_is_not_run_when_it_is_not_installed(tmp_path, monkeypatch):
    """The `which` guard, which a subprocess mock on its own would hide."""
    ran: list[list[str]] = []
    monkeypatch.setattr("shutil.which", lambda _cmd: None)
    monkeypatch.setattr(
        "subprocess.run",
        lambda cmd, **_k: (ran.append(list(cmd)), subprocess.CompletedProcess(cmd, 0, "", ""))[1],
    )

    state = SensorService(hwmon_root=str(_hwmon_tree(tmp_path))).get_state()
    assert state.source == "hwmon"
    assert ran == []
