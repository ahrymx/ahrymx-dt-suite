"""Tests for BluetoothService state assembly from bluetoothctl output.

Regression cover for a bug where _update_from_bluetoothctl appended to
paired_list / connected_list / discovered_list without ever initialising them.
The resulting NameError was swallowed by the method's own `except Exception`
into a logger.debug call, so the device lists silently stayed empty and nothing
reported why.
"""

from __future__ import annotations

from unittest.mock import MagicMock

from settuings.services.bluetooth import BluetoothService

PAIRED_MAC = "AA:BB:CC:DD:EE:01"
CONNECTED_MAC = "AA:BB:CC:DD:EE:02"
DISCOVERED_MAC = "AA:BB:CC:DD:EE:03"

_SHOW = """Controller AA:BB:CC:00:00:00 (public)
\tName: testhost
\tPowered: yes
\tDiscoverable: no
\tPairable: yes
"""

_INFO = {
    PAIRED_MAC: "\tName: Keyboard\n\tIcon: input-keyboard\n\tPaired: yes\n\tConnected: no\n",
    CONNECTED_MAC: "\tName: Headset\n\tIcon: audio-headset\n\tPaired: yes\n\tConnected: yes\n",
}


def _fake_run(cmd, **_kwargs):
    """Stand in for the bluetoothctl calls the service makes."""
    res = MagicMock()
    res.returncode = 0
    res.stderr = ""
    args = cmd[1:] if cmd and cmd[0] == "bluetoothctl" else cmd

    if args == ["show"]:
        res.stdout = _SHOW
    elif args == ["paired-devices"]:
        res.stdout = f"Device {PAIRED_MAC} Keyboard\nDevice {CONNECTED_MAC} Headset\n"
    elif args == ["devices", "Connected"]:
        res.stdout = f"Device {CONNECTED_MAC} Headset\n"
    elif args == ["devices"]:
        res.stdout = (
            f"Device {PAIRED_MAC} Keyboard\n"
            f"Device {CONNECTED_MAC} Headset\n"
            f"Device {DISCOVERED_MAC} Speaker\n"
        )
    elif len(args) == 2 and args[0] == "info":
        res.stdout = _INFO.get(args[1], "")
    else:
        res.stdout = ""
    return res


def _service(monkeypatch) -> BluetoothService:
    monkeypatch.setattr("subprocess.run", _fake_run)
    monkeypatch.setattr("shutil.which", lambda cmd: "/usr/bin/bluetoothctl")
    svc = BluetoothService()
    svc._bluetoothctl_path = "/usr/bin/bluetoothctl"
    return svc


def test_paired_and_connected_devices_populate(monkeypatch):
    """The three device lists must actually be filled, not silently left empty."""
    svc = _service(monkeypatch)
    svc._update_from_bluetoothctl()
    state = svc._state

    paired = {d.mac for d in state.paired_devices}
    connected = {d.mac for d in state.connected_devices}

    assert PAIRED_MAC in paired, "a paired device must appear in paired_devices"
    assert CONNECTED_MAC in connected, "a connected device must appear in connected_devices"
    # A connected device is also paired, so it belongs in both lists.
    assert CONNECTED_MAC in paired


def test_unpaired_device_is_discovered_not_paired(monkeypatch):
    """A device known to BlueZ but neither paired nor connected is 'discovered'."""
    svc = _service(monkeypatch)
    svc._update_from_bluetoothctl()
    state = svc._state

    discovered = {d.mac for d in state.discovered_devices}
    paired = {d.mac for d in state.paired_devices}

    assert DISCOVERED_MAC in discovered
    assert DISCOVERED_MAC not in paired


def test_device_details_come_from_bluetoothctl_info(monkeypatch):
    """Names and icons are read from `bluetoothctl info`, not just the device list."""
    svc = _service(monkeypatch)
    svc._update_from_bluetoothctl()

    by_mac = {d.mac: d for d in svc._state.paired_devices}
    assert by_mac[CONNECTED_MAC].name == "Headset"
    assert by_mac[CONNECTED_MAC].icon == "audio-headset"
    assert by_mac[CONNECTED_MAC].connected is True
    assert by_mac[PAIRED_MAC].connected is False
