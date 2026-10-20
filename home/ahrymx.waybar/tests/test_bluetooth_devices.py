"""Tests for Waybar's Bluetooth devices drawer script (`scripts/bluetooth-devices.py`)."""

from __future__ import annotations

import importlib.util
import json
import subprocess
import sys
import xml.etree.ElementTree as ET
from pathlib import Path

PACKAGE_DIR = Path(__file__).resolve().parent.parent
TOOL = PACKAGE_DIR / "scripts" / "bluetooth-devices.py"


def _load_module():
    spec = importlib.util.spec_from_file_location("bluetooth_devices", TOOL)
    assert spec is not None and spec.loader is not None
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


bt_dev = _load_module()


def test_render_all_no_devices():
    res = bt_dev.render_all([])
    assert res["class"] == "disconnected"
    assert "No devices" in res["text"]
    assert "󰂲" in res["text"]
    assert "Bluetooth Settings" in res["tooltip"]
    # Verify valid Pango XML
    ET.fromstring(f"<markup>{res['tooltip']}</markup>")


def test_render_all_devices():
    devices = [
        {
            "mac": "88:C9:E8:12:34:56",
            "name": "Sony WH-1000XM4",
            "alias": "Sony WH-1000XM4",
            "icon": "audio-headphones",
            "battery": 85,
        },
        {
            "mac": "00:1B:66:82:11:22",
            "name": "Logitech MX Master 3",
            "alias": "Logitech MX Master 3",
            "icon": "input-mouse",
            "battery": 90,
        },
    ]
    res = bt_dev.render_all(devices)
    assert res["class"] == "connected"
    assert "󰋋" in res["text"]
    assert "Sony WH-1000XM4 (85%)" in res["text"]
    assert "󰍽" in res["text"]
    assert "Logitech MX Master 3 (90%)" in res["text"]
    assert "88:C9:E8:12:34:56" in res["tooltip"]
    assert "00:1B:66:82:11:22" in res["tooltip"]
    ET.fromstring(f"<markup>{res['tooltip']}</markup>")


def test_render_slot():
    devices = [
        {
            "mac": "88:C9:E8:12:34:56",
            "name": "Sony WH-1000XM4",
            "alias": "Sony WH-1000XM4",
            "icon": "audio-headphones",
            "battery": 85,
        },
        {
            "mac": "00:1B:66:82:11:22",
            "name": "Logitech MX Master 3",
            "alias": "Logitech MX Master 3",
            "icon": "input-mouse",
            "battery": None,
        },
    ]

    # Slot 1: first device
    s1 = bt_dev.render_slot(devices, 1)
    assert s1["class"] == "connected"
    assert "Sony WH-1000XM4 (85%)" in s1["text"]
    ET.fromstring(f"<markup>{s1['tooltip']}</markup>")

    # Slot 2: second device (no battery)
    s2 = bt_dev.render_slot(devices, 2)
    assert s2["class"] == "connected"
    assert "Logitech MX Master 3" in s2["text"]
    assert "(None%)" not in s2["text"]
    ET.fromstring(f"<markup>{s2['tooltip']}</markup>")

    # Slot 3: absent -> empty JSON
    s3 = bt_dev.render_slot(devices, 3)
    assert s3 == {}

    # Empty devices list: slot 1 shows "No devices", slot 2 is empty
    assert bt_dev.render_slot([], 1)["class"] == "disconnected"
    assert bt_dev.render_slot([], 2) == {}


def test_icon_mapping():
    assert bt_dev.icon_for({"icon": "audio-headphones"}) == "󰋋"
    assert bt_dev.icon_for({"icon": "audio-headset"}) == "󰋋"
    assert bt_dev.icon_for({"icon": "input-mouse"}) == "󰍽"
    assert bt_dev.icon_for({"icon": "input-keyboard"}) == "󰌌"
    assert bt_dev.icon_for({"icon": "input-gaming"}) == "󰊴"
    assert bt_dev.icon_for({"icon": "phone"}) == "󰄜"
    assert bt_dev.icon_for({"icon": "unknown-device"}) == "󰂱"
    assert bt_dev.icon_for({}) == "󰂱"


def test_tooltip_pango_safety():
    devices = [
        {
            "mac": "AA:BB:CC:DD:EE:FF",
            "name": "Headphones & Microphone",
            "alias": "Audio & Video <Pro>",
            "icon": "audio-headphones",
            "battery": 50,
        }
    ]
    res = bt_dev.render_all(devices)
    # Must be valid Pango XML without unescaped & or < >
    ET.fromstring(f"<markup>{res['tooltip']}</markup>")
    slot_res = bt_dev.render_slot(devices, 1)
    ET.fromstring(f"<markup>{slot_res['tooltip']}</markup>")


def test_cli_execution():
    res = subprocess.run(
        [sys.executable, str(TOOL)],
        capture_output=True,
        text=True,
        timeout=5.0,
    )
    assert res.returncode == 0
    data = json.loads(res.stdout)
    assert "text" in data
    assert "tooltip" in data
    assert "class" in data


def test_parse_device_info_battery(monkeypatch):
    """Ensure battery percentages in hex and decimal are parsed correctly."""
    from unittest.mock import MagicMock

    mock_outputs = {
        # Parentheses format with hex (e.g., 0x5a = 90)
        "Device AA:BB:CC:11:22:33\n\tName: Keychron K4 HE\n\tAlias: Keychron K4 HE\n\tIcon: input-keyboard\n\tBattery Percentage: 0x5a (90)\n": 90,
        # 100% in parens
        "Device AA:BB:CC:11:22:44\n\tName: Mouse\n\tBattery Percentage: 0x64 (100)\n": 100,
        # Hex without parens (0x4b = 75)
        "Device AA:BB:CC:11:22:55\n\tName: Headset\n\tBattery Percentage: 0x4b\n": 75,
        # Plain percentage
        "Device AA:BB:CC:11:22:66\n\tName: Earbuds\n\tBattery Percentage: 85%\n": 85,
        # Decimal without percent sign
        "Device AA:BB:CC:11:22:77\n\tName: Controller\n\tBattery Percentage: 42\n": 42,
        # Actual 0%
        "Device AA:BB:CC:11:22:88\n\tName: Dead Device\n\tBattery Percentage: 0x00 (0)\n": 0,
        # No battery reported
        "Device AA:BB:CC:11:22:99\n\tName: Cable Adapter\n": None,
    }

    for stdout_text, expected_battery in mock_outputs.items():
        mock_run = MagicMock(return_value=MagicMock(returncode=0, stdout=stdout_text))
        monkeypatch.setattr(subprocess, "run", mock_run)
        info = bt_dev.parse_device_info("AA:BB:CC:DD:EE:FF")
        assert info["battery"] == expected_battery, (
            f"Failed for output: {stdout_text!r}, expected {expected_battery}, got {info['battery']}"
        )

