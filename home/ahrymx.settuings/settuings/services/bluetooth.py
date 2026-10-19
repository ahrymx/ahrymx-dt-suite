"""Bluetooth service managing adapters, pairing, and connections via bluetoothctl."""

from __future__ import annotations

import logging
import os
import re
import select
import shutil
import subprocess
import time
from typing import Callable

from settuings.core.models import BluetoothDevice, BluetoothState
from settuings.services.lazy import LazyState

logger = logging.getLogger(__name__)


def _clean_str(text: str) -> str:
    """Strip ANSI escape sequences from output."""
    return re.sub(r"\x1b\[[0-9;]*[a-zA-Z]", "", text).strip()


_MOCK_PAIRED_DEVICES: list[BluetoothDevice] = [
    BluetoothDevice(
        mac="88:C9:E8:12:34:56",
        name="Sony WH-1000XM4",
        alias="Sony WH-1000XM4",
        icon="audio-headphones",
        connected=True,
        paired=True,
        trusted=True,
        battery_percent=85,
        rssi=-52,
    ),
    BluetoothDevice(
        mac="00:1B:66:82:11:22",
        name="Logitech MX Master 3",
        alias="Logitech MX Master 3",
        icon="input-mouse",
        connected=True,
        paired=True,
        trusted=True,
        battery_percent=90,
        rssi=-48,
    ),
    BluetoothDevice(
        mac="DC:2C:26:99:44:11",
        name="Keychron K2 Keyboard",
        alias="Keychron K2",
        icon="input-keyboard",
        connected=False,
        paired=True,
        trusted=True,
        battery_percent=None,
        rssi=None,
    ),
]

_MOCK_DISCOVERED_DEVICES: list[BluetoothDevice] = [
    BluetoothDevice(
        mac="74:42:8B:55:22:90",
        name="Pixel 8 Pro",
        alias=None,
        icon="phone",
        connected=False,
        paired=False,
        trusted=False,
        battery_percent=None,
        rssi=-68,
    ),
    BluetoothDevice(
        mac="94:DB:56:11:33:77",
        name="Galaxy Buds2 Pro",
        alias=None,
        icon="audio-headphones",
        connected=False,
        paired=False,
        trusted=False,
        battery_percent=None,
        rssi=-75,
    ),
]


class BluetoothService:
    """Manages Bluetooth controllers, pairing, and peripherals using bluetoothctl."""

    # Reading the state walks /sys/class/bluetooth and /sys/class/rfkill, and
    # then calls bluetoothctl; deferred to the first read (services/lazy.py).
    _state = LazyState()

    def __init__(
        self,
        sys_bluetooth_dir: str = "/sys/class/bluetooth",
        sys_rfkill_dir: str = "/sys/class/rfkill",
        mock: bool = False,
    ):
        self._sys_bluetooth_dir = sys_bluetooth_dir
        self._sys_rfkill_dir = sys_rfkill_dir
        self._mock = mock
        self._bluetoothctl_path = shutil.which("bluetoothctl")
        self._has_bluetoothctl = (self._bluetoothctl_path is not None) and not mock

        self._last_update: float = 0.0

        if self._mock:
            self._state = self._init_mock_state()
        else:
            self._state = BluetoothState()

    def _load_state(self) -> None:
        if self._mock:
            return
        self._check_hardware()
        logger.info(
            "BluetoothService probed (bluetoothctl=%s, adapter=%s)",
            self._has_bluetoothctl,
            self._state.has_adapter,
        )

    def _init_mock_state(self) -> BluetoothState:
        paired = [d.model_copy() for d in _MOCK_PAIRED_DEVICES]
        connected = [d for d in paired if d.connected]
        discovered = [d.model_copy() for d in _MOCK_DISCOVERED_DEVICES]
        return BluetoothState(
            has_adapter=True,
            adapter_name="hci0",
            adapter_mac="00:1A:7D:DA:71:0A",
            powered=True,
            discovering=False,
            discoverable=False,
            pairable=True,
            backend_installed=True,
            backend_path="/usr/bin/bluetoothctl",
            connected_devices=connected,
            paired_devices=paired,
            discovered_devices=discovered,
        )

    def get_state(self, force_refresh: bool = False) -> BluetoothState:
        if not self._mock:
            now = time.monotonic()
            if force_refresh or (now - self._last_update > 3.0):
                self._check_hardware()
                if self._has_bluetoothctl:
                    self._update_from_bluetoothctl()
                self._last_update = now
        return self._state

    def _check_hardware(self) -> None:
        """Inspect /sys/class/bluetooth and /sys/class/rfkill for physical adapters."""
        has_adapter = False
        adapter_name = None

        if os.path.exists(self._sys_bluetooth_dir):
            try:
                entries = [d for d in os.listdir(self._sys_bluetooth_dir) if d.startswith("hci")]
                if entries:
                    has_adapter = True
                    adapter_name = sorted(entries)[0]
            except OSError:
                pass

        powered = False
        if os.path.exists(self._sys_rfkill_dir):
            try:
                for rfk in os.listdir(self._sys_rfkill_dir):
                    rfk_path = os.path.join(self._sys_rfkill_dir, rfk)
                    type_file = os.path.join(rfk_path, "type")
                    if os.path.isfile(type_file):
                        with open(type_file, "r", encoding="utf-8") as f:
                            if f.read().strip().lower() == "bluetooth":
                                has_adapter = True
                                state_file = os.path.join(rfk_path, "state")
                                if os.path.isfile(state_file):
                                    with open(state_file, "r", encoding="utf-8") as sf:
                                        powered = sf.read().strip() == "1"
            except Exception:
                pass

        self._state.has_adapter = has_adapter
        if adapter_name:
            self._state.adapter_name = adapter_name
        self._state.backend_installed = self._has_bluetoothctl
        self._state.backend_path = self._bluetoothctl_path
        if not self._has_bluetoothctl:
            self._state.powered = powered

    def _update_from_bluetoothctl(self) -> None:
        """Query bluetoothctl show and bluetoothctl devices for real state."""
        try:
            # 1. Inspect Controller details
            res_show = subprocess.run(
                ["bluetoothctl", "show"],
                capture_output=True,
                text=True,
                timeout=2.5,
            )
            clean_show = _clean_str(res_show.stdout)
            if res_show.returncode == 0 and "Controller" in clean_show:
                self._state.has_adapter = True
                for line in clean_show.splitlines():
                    stripped = line.strip()
                    if stripped.startswith("Controller"):
                        parts = stripped.split()
                        if len(parts) >= 2:
                            self._state.adapter_mac = parts[1]
                    elif stripped.startswith("Name:"):
                        self._state.adapter_name = stripped.split(":", 1)[1].strip()
                    elif stripped.startswith("Powered:"):
                        self._state.powered = "yes" in stripped.lower()
                    elif stripped.startswith("Discovering:"):
                        self._state.discovering = "yes" in stripped.lower()
                    elif stripped.startswith("Discoverable:"):
                        self._state.discoverable = "yes" in stripped.lower()
                    elif stripped.startswith("Pairable:"):
                        self._state.pairable = "yes" in stripped.lower()

            mac_pattern = re.compile(
                r"Device\s+([0-9A-Fa-f]{2}(?::[0-9A-Fa-f]{2}){5})(?:\s+(.*))?"
            )

            # 2. Get known paired devices
            paired_macs: set[str] = set()
            res_paired = subprocess.run(
                ["bluetoothctl", "paired-devices"],
                capture_output=True,
                text=True,
                timeout=2.5,
            )
            for line in _clean_str(res_paired.stdout).splitlines():
                m = mac_pattern.search(line)
                if m:
                    paired_macs.add(m.group(1).upper())

            # 3. Get known connected devices
            connected_macs: set[str] = set()
            try:
                res_connected = subprocess.run(
                    ["bluetoothctl", "devices", "Connected"],
                    capture_output=True,
                    text=True,
                    timeout=2.5,
                )
                for line in _clean_str(res_connected.stdout).splitlines():
                    m = mac_pattern.search(line)
                    if m:
                        connected_macs.add(m.group(1).upper())
            except Exception:
                pass

            # 4. Get all devices known to BlueZ
            all_devices: dict[str, str] = {}
            res_devices = subprocess.run(
                ["bluetoothctl", "devices"],
                capture_output=True,
                text=True,
                timeout=2.5,
            )
            for line in _clean_str(res_devices.stdout).splitlines():
                m = mac_pattern.search(line)
                if m:
                    dev_mac = m.group(1).upper()
                    dev_name = (m.group(2) or "Unknown Device").strip()
                    all_devices[dev_mac] = dev_name

            for pm in paired_macs:
                if pm not in all_devices:
                    all_devices[pm] = "Paired Device"
            for cm in connected_macs:
                if cm not in all_devices:
                    all_devices[cm] = "Connected Device"

            # 5. Query details for each device and classify
            paired_list: list[BluetoothDevice] = []
            connected_list: list[BluetoothDevice] = []
            discovered_list: list[BluetoothDevice] = []
            for mac, name in all_devices.items():
                is_paired = mac in paired_macs
                is_conn = mac in connected_macs
                if is_paired or is_conn:
                    dev = self._get_device_info(mac, default_name=name, is_paired=is_paired)
                    dev.paired = is_paired
                    dev.connected = is_conn
                    paired_list.append(dev)
                    if dev.connected:
                        connected_list.append(dev)
                else:
                    discovered_list.append(
                        BluetoothDevice(
                            mac=mac,
                            name=name,
                            paired=False,
                            connected=False,
                            icon="bluetooth",
                        )
                    )

            self._state.paired_devices = paired_list
            self._state.connected_devices = connected_list
            self._state.discovered_devices = discovered_list
        except Exception as e:
            logger.debug("Failed updating Bluetooth state via bluetoothctl: %s", e)

    def _get_device_info(
        self, mac: str, default_name: str, is_paired: bool = False
    ) -> BluetoothDevice:
        """Query info for a specific Bluetooth device."""
        name = default_name
        alias = None
        icon = "bluetooth"
        connected = False
        trusted = False
        blocked = False
        battery = None
        rssi = None

        try:
            res_info = subprocess.run(
                ["bluetoothctl", "info", mac],
                capture_output=True,
                text=True,
                timeout=2.0,
            )
            clean_info = _clean_str(res_info.stdout)
            for line in clean_info.splitlines():
                stripped = line.strip()
                if stripped.startswith("Name:"):
                    name = stripped.split(":", 1)[1].strip()
                elif stripped.startswith("Alias:"):
                    alias = stripped.split(":", 1)[1].strip()
                elif stripped.startswith("Icon:"):
                    icon = stripped.split(":", 1)[1].strip()
                elif stripped.startswith("Connected:"):
                    connected = "yes" in stripped.lower()
                elif stripped.startswith("Paired:"):
                    is_paired = is_paired or ("yes" in stripped.lower())
                elif stripped.startswith("Bonded:"):
                    if "yes" in stripped.lower():
                        is_paired = True
                elif stripped.startswith("Trusted:"):
                    trusted = "yes" in stripped.lower()
                elif stripped.startswith("Blocked:"):
                    blocked = "yes" in stripped.lower()
                elif stripped.startswith("RSSI:"):
                    try:
                        rssi = int(stripped.split(":", 1)[1].strip())
                    except ValueError:
                        pass
                elif "battery percentage" in stripped.lower():
                    m = re.search(r"\((\d+)\)", stripped) or re.search(r":\s*(\d+)%?", stripped)
                    if m:
                        battery = int(m.group(1))
        except Exception:
            pass

        return BluetoothDevice(
            mac=mac,
            name=name,
            alias=alias,
            icon=icon,
            connected=connected,
            paired=is_paired,
            trusted=trusted,
            blocked=blocked,
            battery_percent=battery,
            rssi=rssi,
        )

    def set_power(self, enabled: bool) -> bool:
        """Power on or off the Bluetooth adapter."""
        self._state.powered = enabled
        val = "on" if enabled else "off"
        logger.info("Setting Bluetooth adapter power to %s", val.upper())
        if not enabled:
            self._state.discovering = False
            for d in self._state.connected_devices:
                d.connected = False
            self._state.connected_devices = []

        if self._has_bluetoothctl:
            try:
                logger.info("Executing: bluetoothctl power %s", val)
                res = subprocess.run(
                    ["bluetoothctl", "power", val],
                    capture_output=True,
                    text=True,
                    timeout=3.0,
                )
                if res.returncode == 0:
                    logger.info("Bluetooth adapter power is now %s", val.upper())
                    return True
                logger.error("bluetoothctl power %s failed: %s", val, res.stderr or res.stdout)
                return False
            except Exception as e:
                logger.error("bluetoothctl power error: %s", e)
                return False
        if self._mock:
            logger.info("[MOCK] Bluetooth adapter power set to %s", val.upper())
        return True

    def set_discoverable(self, enabled: bool) -> bool:
        """Set adapter discoverability."""
        self._state.discoverable = enabled
        val = "on" if enabled else "off"
        logger.info("Setting Bluetooth discoverable: %s", val.upper())
        if self._has_bluetoothctl:
            try:
                logger.info("Executing: bluetoothctl discoverable %s", val)
                res = subprocess.run(
                    ["bluetoothctl", "discoverable", val],
                    capture_output=True,
                    text=True,
                    timeout=3.0,
                )
                return res.returncode == 0
            except Exception as e:
                logger.error("bluetoothctl discoverable error: %s", e)
                return False
        if self._mock:
            logger.info("[MOCK] Discoverable set to %s", val.upper())
        return True

    def set_pairable(self, enabled: bool) -> bool:
        """Set adapter pairability."""
        self._state.pairable = enabled
        val = "on" if enabled else "off"
        logger.info("Setting Bluetooth pairable: %s", val.upper())
        if self._has_bluetoothctl:
            try:
                logger.info("Executing: bluetoothctl pairable %s", val)
                res = subprocess.run(
                    ["bluetoothctl", "pairable", val],
                    capture_output=True,
                    text=True,
                    timeout=3.0,
                )
                return res.returncode == 0
            except Exception as e:
                logger.error("bluetoothctl pairable error: %s", e)
                return False
        if self._mock:
            logger.info("[MOCK] Pairable set to %s", val.upper())
        return True

    def start_scan(self, timeout: float = 5.0) -> bool:
        """Scan for nearby Bluetooth devices."""
        self._state.discovering = True
        logger.info("Starting Bluetooth scan (timeout: %.1fs)...", timeout)
        if self._has_bluetoothctl:
            try:
                timeout_arg = str(max(1, int(timeout)))
                logger.info("Executing: bluetoothctl --timeout %s scan on", timeout_arg)
                subprocess.run(
                    ["bluetoothctl", "--timeout", timeout_arg, "scan", "on"],
                    capture_output=True,
                    text=True,
                    timeout=timeout + 2.0,
                )
                self._state.discovering = False
                self._update_from_bluetoothctl()
                logger.info("Bluetooth scan completed. Found %d devices.", len(self._state.discovered_devices))
                return True
            except Exception as e:
                logger.error("bluetoothctl scan error: %s", e)
                self._state.discovering = False
                return False

        if self._mock:
            self._state.discovering = False
            logger.info("[MOCK] Bluetooth scan completed. Found %d devices nearby.", len(self._state.discovered_devices))
            return True
        return False

    def stop_scan(self) -> bool:
        """Stop active discovery."""
        self._state.discovering = False
        logger.info("Stopping Bluetooth discovery scan...")
        if self._has_bluetoothctl:
            try:
                res = subprocess.run(
                    ["bluetoothctl", "scan", "off"],
                    capture_output=True,
                    text=True,
                    timeout=2.0,
                )
                return res.returncode == 0
            except Exception as e:
                logger.debug("bluetoothctl scan off error: %s", e)
                return False
        return True

    def connect_device(self, mac: str) -> bool:
        """Connect to a paired Bluetooth device."""
        logger.info("Connecting to Bluetooth device %s...", mac)
        if self._has_bluetoothctl:
            try:
                logger.info("Executing: bluetoothctl connect %s", mac)
                res = subprocess.run(
                    ["bluetoothctl", "connect", mac],
                    capture_output=True,
                    text=True,
                    timeout=10.0,
                )
                clean_out = _clean_str(f"{res.stdout} {res.stderr}")
                # Wait briefly (0.5s) to verify connection stays alive
                time.sleep(0.5)
                info_dev = self._get_device_info(mac, default_name="Device")

                if info_dev.connected:
                    logger.info("Connected successfully to %s", mac)
                    self._update_from_bluetoothctl()
                    return True
                elif res.returncode == 0 or "successful" in clean_out.lower():
                    logger.warning(
                        "Device %s connected briefly but disconnected. "
                        "If this is a keyboard, ensure it is properly paired before connecting.",
                        mac,
                    )
                    self._update_from_bluetoothctl()
                    return False
                else:
                    logger.error("Failed connecting to %s: %s", mac, clean_out.strip())
                    self._update_from_bluetoothctl()
                    return False
            except Exception as e:
                logger.error("bluetoothctl connect error: %s", e)
                return False

        if self._mock:
            for d in self._state.paired_devices:
                if d.mac == mac:
                    d.connected = True
                    if d not in self._state.connected_devices:
                        self._state.connected_devices.append(d)
                    logger.info("[MOCK] Connected successfully to %s (%s)", d.display_name, mac)
                    return True
        return False

    def disconnect_device(self, mac: str) -> bool:
        """Disconnect from a connected Bluetooth device."""
        logger.info("Disconnecting from Bluetooth device %s...", mac)
        if self._has_bluetoothctl:
            try:
                logger.info("Executing: bluetoothctl disconnect %s", mac)
                res = subprocess.run(
                    ["bluetoothctl", "disconnect", mac],
                    capture_output=True,
                    text=True,
                    timeout=5.0,
                )
                if res.returncode == 0 or "successful" in res.stdout.lower():
                    logger.info("Disconnected successfully from %s", mac)
                    self._update_from_bluetoothctl()
                    return True
                logger.error("Failed disconnecting from %s: %s", mac, res.stdout or res.stderr)
                return False
            except Exception as e:
                logger.error("bluetoothctl disconnect error: %s", e)
                return False

        if self._mock:
            for d in self._state.paired_devices:
                if d.mac == mac:
                    d.connected = False
            self._state.connected_devices = [
                d for d in self._state.connected_devices if d.mac != mac
            ]
            logger.info("[MOCK] Disconnected from %s", mac)
            return True
        return False

    def _pair_with_agent(
        self, mac: str, on_passkey: Callable[[str], None] | None = None
    ) -> tuple[bool, str]:
        """Pair with a device using bluetoothctl inside a pty with an active agent."""
        import pty

        try:
            master, slave = pty.openpty()
            proc = subprocess.Popen(
                ["bluetoothctl"],
                stdin=slave,
                stdout=slave,
                stderr=slave,
                close_fds=True,
            )
            os.close(slave)
            has_pty = True
        except Exception as e:
            logger.debug("Failed to initialize pty for bluetoothctl: %s. Using pipe fallback.", e)
            proc = subprocess.Popen(
                ["bluetoothctl"],
                stdin=subprocess.PIPE,
                stdout=subprocess.PIPE,
                stderr=subprocess.STDOUT,
                text=True,
                bufsize=1,
            )
            has_pty = False
            master = -1

        def send_cmd(text: str) -> None:
            if has_pty:
                try:
                    os.write(master, text.encode())
                except OSError:
                    pass
            elif proc.stdin:
                try:
                    proc.stdin.write(text)
                    proc.stdin.flush()
                except OSError:
                    pass

        time.sleep(0.1)
        send_cmd("power on\n")
        time.sleep(0.1)
        send_cmd("agent KeyboardDisplay\n")
        time.sleep(0.1)
        send_cmd("default-agent\n")
        time.sleep(0.1)
        send_cmd(f"pair {mac}\n")

        start_time = time.time()
        timeout = 25.0
        buffer = ""
        success = False
        reason = "Timeout"

        try:
            while time.time() - start_time < timeout:
                if proc.poll() is not None:
                    break

                chunk = ""
                if has_pty:
                    r, _, _ = select.select([master], [], [], 0.3)
                    if r:
                        try:
                            raw = os.read(master, 2048)
                            if raw:
                                chunk = raw.decode("utf-8", errors="replace")
                        except OSError:
                            break
                else:
                    if proc.stdout:
                        r, _, _ = select.select([proc.stdout.fileno()], [], [], 0.3)
                        if r:
                            chunk = proc.stdout.readline()

                if not chunk:
                    continue

                clean_chunk = _clean_str(chunk)
                buffer += clean_chunk

                # 1. Auto-confirm prompts like: Confirm passkey 123456 (yes/no) or Authorize service (yes/no)
                if "(yes/no)" in clean_chunk.lower() or "confirm passkey" in clean_chunk.lower():
                    logger.info("Bluetooth agent auto-confirming prompt: %s", clean_chunk.strip())
                    send_cmd("yes\n")

                # 2. Capture and log passkey: Passkey: 123456 or PIN code: 123456
                passkey_match = re.search(r"passkey:?\s*(\d{4,6})", clean_chunk, re.IGNORECASE) or re.search(
                    r"PIN code:?\s*(\d+)", clean_chunk, re.IGNORECASE
                )
                if passkey_match:
                    code = passkey_match.group(1)
                    logger.warning(
                        "🔑 [PASSKEY] Code: %s — Type these %d digits on your Bluetooth keyboard and press ENTER!",
                        code,
                        len(code),
                    )
                    if on_passkey:
                        try:
                            on_passkey(code)
                        except Exception:
                            pass

                # 3. Success check
                if (
                    "pairing successful" in buffer.lower()
                    or f"device {mac.lower()} paired: yes" in buffer.lower()
                    or f"device {mac.upper()} paired: yes" in buffer
                ):
                    logger.info("Bluetoothctl reports pairing successful for %s", mac)
                    success = True
                    reason = "Pairing successful"
                    send_cmd(f"trust {mac}\n")
                    time.sleep(0.5)
                    break

                # 4. Already exists
                if "alreadyexists" in buffer.lower() or "already exists" in buffer.lower():
                    logger.info("Device %s already paired in BlueZ.", mac)
                    success = True
                    reason = "AlreadyExists"
                    send_cmd(f"trust {mac}\n")
                    time.sleep(0.5)
                    break

                # 5. Authentication Failed
                if "authenticationfailed" in buffer.lower() or "authentication failed" in buffer.lower():
                    logger.error("BlueZ reports AuthenticationFailed for %s", mac)
                    logger.error(
                        "Troubleshooting for Keychron / Bluetooth keyboards:\n"
                        "  1. Put keyboard in ACTIVE pairing mode: Hold Fn + 1 (or 2/3) for 4s until indicator blinks RAPIDLY (not slow blinking).\n"
                        "  2. Reset keyboard Bluetooth slot: Hold Fn + Z + J for 4s to reset Keychron memory.\n"
                        "  3. In SettUings, click 'Clear Stale Cache' to purge old BlueZ device entries."
                    )
                    success = False
                    reason = "AuthenticationFailed"
                    break

                # 6. Authentication Canceled or Timeout
                if "authenticationcanceled" in buffer.lower() or "authentication canceled" in buffer.lower():
                    logger.error("BlueZ reports AuthenticationCanceled for %s", mac)
                    success = False
                    reason = "AuthenticationCanceled"
                    break
                if "authenticationtimeout" in buffer.lower() or "authentication timeout" in buffer.lower():
                    logger.error("BlueZ reports AuthenticationTimeout for %s (passkey was not entered in time)", mac)
                    success = False
                    reason = "AuthenticationTimeout"
                    break

                # 7. Other fatal failure
                if "failed to pair" in buffer.lower() and "alreadyexists" not in buffer.lower():
                    logger.error("Failed to pair with %s: %s", mac, clean_chunk.strip())
                    success = False
                    reason = clean_chunk.strip()
                    break
        finally:
            send_cmd("quit\n")
            time.sleep(0.2)
            if has_pty and master >= 0:
                try:
                    os.close(master)
                except OSError:
                    pass
            try:
                proc.terminate()
                proc.wait(timeout=1.0)
            except Exception:
                pass

        return success, reason

    def pair_device(
        self, mac: str, on_passkey: Callable[[str], None] | None = None
    ) -> bool:
        """Pair with and trust a discovered device using an active BlueZ agent."""
        logger.info("Pairing with Bluetooth device %s...", mac)
        if self._has_bluetoothctl:
            ok, reason = self._pair_with_agent(mac, on_passkey=on_passkey)
            if ok:
                logger.info("Pairing succeeded for %s (%s). Allowing connection to settle...", mac, reason)
                subprocess.run(["bluetoothctl", "trust", mac], check=False, timeout=3.0)
                # Wait 1.0s before connecting so NVRAM key exchange settles
                time.sleep(1.0)
                self.connect_device(mac)
                self._update_from_bluetoothctl()
                return True
            else:
                self._update_from_bluetoothctl()
                return False

        if self._mock:
            for d in list(self._state.discovered_devices):
                if d.mac == mac:
                    d.paired = True
                    d.trusted = True
                    d.connected = True
                    self._state.discovered_devices = [
                        x for x in self._state.discovered_devices if x.mac != mac
                    ]
                    if d not in self._state.paired_devices:
                        self._state.paired_devices.append(d)
                    if d not in self._state.connected_devices:
                        self._state.connected_devices.append(d)
                    logger.info("[MOCK] Successfully paired, trusted, and connected %s (%s)", d.display_name, mac)
                    return True
        return False

    def remove_device(self, mac: str) -> bool:
        """Unpair and remove a Bluetooth device."""
        logger.info("Removing / unpairing device %s...", mac)
        if self._has_bluetoothctl:
            try:
                logger.info("Executing: bluetoothctl remove %s", mac)
                res = subprocess.run(
                    ["bluetoothctl", "remove", mac],
                    capture_output=True,
                    text=True,
                    timeout=5.0,
                )
                if res.returncode == 0 or "successful" in res.stdout.lower() or "not available" in res.stdout.lower():
                    logger.info("Successfully removed device %s", mac)
                    self._update_from_bluetoothctl()
                    return True
                logger.error("Failed to remove device %s: %s", mac, res.stdout or res.stderr)
                return False
            except Exception as e:
                logger.error("bluetoothctl remove error: %s", e)
                return False

        if self._mock:
            self._state.paired_devices = [d for d in self._state.paired_devices if d.mac != mac]
            self._state.connected_devices = [
                d for d in self._state.connected_devices if d.mac != mac
            ]
            self._state.discovered_devices = [
                d for d in self._state.discovered_devices if d.mac != mac
            ]
            logger.info("[MOCK] Successfully removed device %s", mac)
            return True
        return False

    def clear_unpaired_cache(self) -> int:
        """Remove all stale unpaired & disconnected devices from BlueZ cache.

        Returns the number of devices removed.
        """
        logger.info("Clearing stale unpaired Bluetooth devices...")
        removed_count = 0
        if self._has_bluetoothctl:
            stale_macs = [
                d.mac for d in self._state.discovered_devices if not d.paired and not d.connected
            ]
            for mac in stale_macs:
                try:
                    res = subprocess.run(
                        ["bluetoothctl", "remove", mac],
                        capture_output=True,
                        text=True,
                        timeout=3.0,
                    )
                    if res.returncode == 0 or "successful" in res.stdout.lower():
                        removed_count += 1
                except Exception as e:
                    logger.debug("Failed to remove stale device %s: %s", mac, e)
            self._update_from_bluetoothctl()
            logger.info("Cleared %d stale Bluetooth devices.", removed_count)
            return removed_count

        if self._mock:
            removed_count = len(self._state.discovered_devices)
            self._state.discovered_devices = []
            logger.info("[MOCK] Cleared %d stale discovered devices.", removed_count)
            return removed_count
        return 0

    def trust_device(self, mac: str, trusted: bool = True) -> bool:
        """Trust or untrust a Bluetooth device."""
        cmd = "trust" if trusted else "untrust"
        logger.info("%sing device %s...", cmd.capitalize(), mac)
        if self._has_bluetoothctl:
            try:
                logger.info("Executing: bluetoothctl %s %s", cmd, mac)
                res = subprocess.run(
                    ["bluetoothctl", cmd, mac],
                    capture_output=True,
                    text=True,
                    timeout=3.0,
                )
                if res.returncode == 0:
                    logger.info("Device %s trust updated to %s", mac, trusted)
                    return True
                logger.error("Failed to update trust for %s: %s", mac, res.stderr or res.stdout)
                return False
            except Exception as e:
                logger.error("bluetoothctl %s error: %s", cmd, e)
                return False

        if self._mock:
            for d in self._state.paired_devices:
                if d.mac == mac:
                    d.trusted = trusted
                    logger.info("[MOCK] Device %s trust set to %s", mac, trusted)
                    return True
        return False
