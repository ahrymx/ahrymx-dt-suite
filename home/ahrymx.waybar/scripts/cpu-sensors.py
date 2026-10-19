#!/usr/bin/env python3
"""Hardware CPU & Sensor Monitor for Waybar.

Queries CPU utilization from /proc/stat and hardware temperatures/fans
from the 'sensors' (lm-sensors) package, with fallback to sysfs hwmon.
Outputs JSON for Waybar custom module.
"""

from __future__ import annotations

import json
import os
import shutil
import subprocess
import time

STATE_FILE = "/tmp/waybar_cpu_prev"


def get_cpu_times() -> tuple[float, float] | None:
    try:
        with open("/proc/stat", "r", encoding="utf-8") as f:
            line = f.readline()
        if not line.startswith("cpu "):
            return None
        parts = [float(x) for x in line.split()[1:]]
        # idle = idle (col 4) + iowait (col 5)
        idle = parts[3] + (parts[4] if len(parts) > 4 else 0.0)
        total = sum(parts)
        return idle, total
    except Exception:
        return None


def format_text(usage: int, cpu_temp: int | None, therm_icon: str | None) -> str:
    """The pill's text, the same width whatever the numbers are.

    This is a drawer handle, so it is on screen permanently, and a reading
    that takes one column at 9% and three at 100% shoves the clock and
    everything right of it sideways twice a second. The bar's font is
    JetBrains Mono, so padding to the widest case is exact rather than
    approximate: three columns covers 0..100, and the same for a temperature.
    """
    if cpu_temp is None or therm_icon is None:
        return f"  {usage:>3}%"
    return f"  {usage:>3}%   {therm_icon}  {cpu_temp:>3}°C"


def get_cpu_usage() -> int:
    current = get_cpu_times()
    if not current:
        return 0
    idle, total = current

    usage = 0.0
    has_prev = False

    if os.path.exists(STATE_FILE):
        try:
            with open(STATE_FILE, "r", encoding="utf-8") as f:
                content = f.read().strip().split()
                if len(content) >= 2:
                    prev_idle, prev_total = float(content[0]), float(content[1])
                    d_idle = idle - prev_idle
                    d_total = total - prev_total
                    if d_total > 0:
                        usage = max(0.0, min(100.0, (1.0 - d_idle / d_total) * 100.0))
                        has_prev = True
        except Exception:
            pass

    if not has_prev:
        # First run: take a 60ms sample for an instant initial reading
        time.sleep(0.06)
        next_times = get_cpu_times()
        if next_times:
            next_idle, next_total = next_times
            d_idle = next_idle - idle
            d_total = next_total - total
            if d_total > 0:
                usage = max(0.0, min(100.0, (1.0 - d_idle / d_total) * 100.0))
            idle, total = next_idle, next_total

    try:
        with open(STATE_FILE, "w", encoding="utf-8") as f:
            f.write(f"{idle} {total}\n")
    except Exception:
        pass

    return int(round(usage))


def get_sensors_info() -> tuple[int | None, list[str]]:
    cpu_temp: int | None = None
    breakdown_lines: list[str] = []

    # 1. Try lm-sensors command
    if shutil.which("sensors"):
        try:
            res = subprocess.run(
                ["sensors", "-j"],
                capture_output=True,
                text=True,
                timeout=1.2,
            )
            if res.returncode == 0 and res.stdout.strip():
                data = json.loads(res.stdout)
                for chip, sensors in data.items():
                    chip_lower = chip.lower()
                    is_cpu_chip = any(
                        k in chip_lower for k in ("coretemp", "k10temp", "zenpower", "cpu")
                    )
                    for s_name, s_vals in sensors.items():
                        if not isinstance(s_vals, dict):
                            continue
                        for k, v in s_vals.items():
                            if "input" in k:
                                val = float(v)
                                if is_cpu_chip and cpu_temp is None:
                                    cpu_temp = int(round(val))
                                # Format breakdown lines for tooltip
                                if is_cpu_chip and "package" in s_name.lower():
                                    breakdown_lines.append(f"• CPU Package: {val:.1f}°C")
                                elif is_cpu_chip and "core" in s_name.lower():
                                    breakdown_lines.append(f"• {s_name}: {val:.1f}°C")
                                elif any(g in chip_lower for g in ("amdgpu", "nouveau", "nvidia", "gpu")):
                                    if s_name.lower() in ("edge", "junction", "temp1"):
                                        breakdown_lines.append(f"• GPU ({s_name}): {val:.1f}°C")
                                elif "nvme" in chip_lower and s_name.lower() == "composite":
                                    breakdown_lines.append(f"• NVMe Storage: {val:.1f}°C")
        except Exception:
            pass

    # 2. Sysfs fallback if cpu_temp not detected via sensors
    if cpu_temp is None:
        hwmon_dir = "/sys/class/hwmon"
        if os.path.isdir(hwmon_dir):
            for h in sorted(os.listdir(hwmon_dir)):
                h_path = os.path.join(hwmon_dir, h)
                name_file = os.path.join(h_path, "name")
                chip_name = ""
                if os.path.isfile(name_file):
                    try:
                        with open(name_file, "r", encoding="utf-8") as f:
                            chip_name = f.read().strip().lower()
                    except Exception:
                        pass

                is_cpu = any(k in chip_name for k in ("coretemp", "k10temp", "zenpower", "cpu"))
                if is_cpu:
                    try:
                        for entry in sorted(os.listdir(h_path)):
                            if entry.startswith("temp") and entry.endswith("_input"):
                                val_file = os.path.join(h_path, entry)
                                with open(val_file, "r", encoding="utf-8") as f:
                                    raw = int(f.read().strip())
                                    if raw > 0:
                                        cpu_temp = int(round(raw / 1000.0))
                                        break
                    except Exception:
                        pass
                if cpu_temp is not None:
                    break

    # 3. Thermal zone fallback
    if cpu_temp is None and os.path.isdir("/sys/class/thermal"):
        for tz in sorted(os.listdir("/sys/class/thermal")):
            if tz.startswith("thermal_zone"):
                temp_file = os.path.join("/sys/class/thermal", tz, "temp")
                if os.path.isfile(temp_file):
                    try:
                        with open(temp_file, "r", encoding="utf-8") as f:
                            raw = int(f.read().strip())
                            if raw > 0:
                                cpu_temp = int(round(raw / 1000.0))
                                break
                    except Exception:
                        pass

    return cpu_temp, breakdown_lines


def main() -> None:
    usage = get_cpu_usage()
    cpu_temp, breakdown = get_sensors_info()

    # Thermometer icon and status class based on temperatures / load
    if cpu_temp is not None:
        if cpu_temp >= 80:
            therm_icon = ""
            css_class = "critical"
        elif cpu_temp >= 70:
            therm_icon = ""
            css_class = "warning"
        elif cpu_temp >= 55:
            therm_icon = ""
            css_class = "normal"
        else:
            therm_icon = ""
            css_class = "normal"
        text = format_text(usage, cpu_temp, therm_icon)
    else:
        text = format_text(usage, None, None)
        css_class = "critical" if usage >= 85 else ("warning" if usage >= 70 else "normal")

    tooltip_lines = [
        "<b>Hardware Monitor (lm-sensors)</b>",
        f"• CPU Utilization: <b>{usage}%</b>",
    ]
    if cpu_temp is not None:
        tooltip_lines.append(f"• CPU Temperature: <b>{cpu_temp}°C</b>")

    if breakdown:
        tooltip_lines.append("\n<b>Sensors Breakdown:</b>")
        tooltip_lines.extend(breakdown[:8])

    # No right-click line, and no right-click binding in config.jsonc either.
    # This module is the hardware drawer's handle, and waybar connects a
    # module's own button-press handler if ANY press binding is configured --
    # that handler returns true for every button, so a left-click here would
    # be swallowed and the drawer would never open. System Diagnostics is on
    # the memory and disk pills inside the drawer, and on the clock.
    tooltip_lines.append("\n<i>Click: Expand Hardware Tray (RAM, Disks, Network IO)</i>")

    output = {
        "text": text,
        "tooltip": "\n".join(tooltip_lines),
        "class": css_class,
        "percentage": usage,
    }
    print(json.dumps(output, ensure_ascii=False))


if __name__ == "__main__":
    main()
