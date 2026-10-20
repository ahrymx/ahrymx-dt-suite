#!/usr/bin/env python3
"""Query connected Bluetooth devices for Waybar's Bluetooth drawer.

Waybar's native bluetooth module acts as the drawer handle, showing controller
status. This script powers the drawer's child module(s), displaying each
currently connected peripheral with its type icon and battery percentage.

Clicking any revealed device launches SettUings at the Bluetooth tab.
"""

from __future__ import annotations

import argparse
import html
import json
import re
import shutil
import subprocess
import sys

# Map BlueZ device Icon/Class property to Nerd Font icons
ICON_MAP = {
    "audio-headphones": "󰋋",
    "audio-headset": "󰋋",
    "audio-card": "󰋋",
    "input-mouse": "󰍽",
    "input-keyboard": "󰌌",
    "input-gaming": "󰊴",
    "phone": "󰄜",
}
DEFAULT_ICON = "󰂱"

MAC_RE = re.compile(r"^Device\s+([0-9A-Fa-f]{2}(?::[0-9A-Fa-f]{2}){5})\s+(.*)$")


def parse_device_info(mac: str) -> dict[str, str | int | None]:
    """Inspect bluetoothctl info <mac> for alias, icon, and battery percentage."""
    info: dict[str, str | int | None] = {
        "mac": mac,
        "name": mac,
        "alias": mac,
        "icon": None,
        "battery": None,
    }

    try:
        res = subprocess.run(
            ["bluetoothctl", "info", mac],
            capture_output=True,
            text=True,
            timeout=2.0,
        )
    except (subprocess.SubprocessError, OSError):
        return info

    if res.returncode != 0:
        return info

    # Strip ANSI escape codes if any
    clean_out = re.sub(r"\x1b\[[0-9;]*[a-zA-Z]", "", res.stdout)
    for line in clean_out.splitlines():
        line = line.strip()
        if line.startswith("Name:"):
            info["name"] = line.split(":", 1)[1].strip()
        elif line.startswith("Alias:"):
            info["alias"] = line.split(":", 1)[1].strip()
        elif line.startswith("Icon:"):
            info["icon"] = line.split(":", 1)[1].strip()
        elif "Battery Percentage:" in line:
            # Format: 'Battery Percentage: 0x5a (90)' or 'Battery Percentage: 85%' or 'Battery Percentage: 0x5a'
            m_parens = re.search(r"\((\d+)\)", line)
            if m_parens:
                info["battery"] = int(m_parens.group(1))
            else:
                m_hex = re.search(r"0x([0-9a-fA-F]+)", line)
                if m_hex:
                    info["battery"] = int(m_hex.group(1), 16)
                else:
                    m_dec = re.search(r":\s*(\d+)", line)
                    if m_dec:
                        info["battery"] = int(m_dec.group(1))

    return info


def get_connected_devices() -> list[dict[str, str | int | None]]:
    """Return a list of all currently connected Bluetooth devices."""
    if not shutil.which("bluetoothctl"):
        return []

    try:
        res = subprocess.run(
            ["bluetoothctl", "devices", "Connected"],
            capture_output=True,
            text=True,
            timeout=2.5,
        )
    except (subprocess.SubprocessError, OSError):
        return []

    if res.returncode != 0:
        return []

    clean_out = re.sub(r"\x1b\[[0-9;]*[a-zA-Z]", "", res.stdout)
    devices: list[dict[str, str | int | None]] = []

    for line in clean_out.splitlines():
        m = MAC_RE.match(line.strip())
        if m:
            mac = m.group(1).upper()
            dev = parse_device_info(mac)
            devices.append(dev)

    return devices


def icon_for(device: dict[str, str | int | None]) -> str:
    icon_key = device.get("icon")
    if isinstance(icon_key, str) and icon_key in ICON_MAP:
        return ICON_MAP[icon_key]
    return DEFAULT_ICON


def format_single_device(device: dict[str, str | int | None]) -> str:
    icon = icon_for(device)
    name = device.get("alias") or device.get("name") or device.get("mac") or "Device"
    battery = device.get("battery")
    if battery is not None:
        return f"{icon}  {name} ({battery}%)"
    return f"{icon}  {name}"


def build_tooltip(devices: list[dict[str, str | int | None]]) -> str:
    if not devices:
        return "No connected Bluetooth devices\n• Left-click: Open Bluetooth Settings"

    lines = ["<b>Connected Devices</b>"]
    for dev in devices:
        name = html.escape(str(dev.get("alias") or dev.get("name") or dev.get("mac")))
        mac = html.escape(str(dev.get("mac")))
        battery = dev.get("battery")
        bat_str = f"    Battery: {battery}%\n" if battery is not None else ""
        lines.append(f"• <b>{name}</b> ({mac})\n{bat_str}".rstrip())

    lines.append("\n<i>• Left-click: Open Bluetooth Settings</i>")
    return "\n".join(lines)


def render_all(devices: list[dict[str, str | int | None]]) -> dict[str, str]:
    if not devices:
        return {
            "text": "󰂲  No devices",
            "tooltip": "No connected Bluetooth devices\n• Left-click: Open Bluetooth Settings",
            "class": "disconnected",
        }

    parts = [format_single_device(d) for d in devices]
    text = "   ".join(parts)
    return {
        "text": text,
        "tooltip": build_tooltip(devices),
        "class": "connected",
    }


def render_slot(devices: list[dict[str, str | int | None]], slot: int) -> dict[str, str]:
    idx = slot - 1
    if idx < 0:
        return {}

    if not devices:
        if slot == 1:
            return {
                "text": "󰂲  No devices",
                "tooltip": "No connected Bluetooth devices\n• Left-click: Open Bluetooth Settings",
                "class": "disconnected",
            }
        return {}

    if idx < len(devices):
        dev = devices[idx]
        text = format_single_device(dev)
        name = html.escape(str(dev.get("alias") or dev.get("name") or dev.get("mac")))
        mac = html.escape(str(dev.get("mac")))
        battery = dev.get("battery")
        bat_line = f"Battery: {battery}%\n" if battery is not None else ""
        tooltip = (
            f"<b>{name}</b>\n"
            f"{bat_line}"
            f"Address: {mac}\n"
            f"• Left-click: Open Bluetooth Settings"
        )
        return {
            "text": text,
            "tooltip": tooltip,
            "class": "connected",
        }

    return {}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--slot",
        type=int,
        default=0,
        help="Display only the N-th connected device (1-based index). If 0, display all devices.",
    )
    args = parser.parse_args(argv)

    devices = get_connected_devices()
    if args.slot > 0:
        payload = render_slot(devices, args.slot)
    else:
        payload = render_all(devices)

    print(json.dumps(payload, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    sys.exit(main())
