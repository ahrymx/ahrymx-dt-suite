"""Network service managing Wi-Fi, Ethernet, and connection state (NetworkManager / nmcli / sysfs)."""

from __future__ import annotations

import logging
import os
import shutil
import socket
import subprocess
import time

from settuings.core.models import NetworkState, WifiNetwork
from settuings.services.lazy import LazyState

logger = logging.getLogger(__name__)

_MOCK_AVAILABLE_WIFIS: list[WifiNetwork] = [
    WifiNetwork(
        ssid="Home-WiFi-5G",
        signal=95,
        security="WPA2/WPA3",
        connected=True,
        in_use=True,
        bssid="A4:91:B1:20:9C:10",
    ),
    WifiNetwork(
        ssid="Home-WiFi-2.4G",
        signal=88,
        security="WPA2",
        connected=False,
        in_use=False,
        bssid="A4:91:B1:20:9C:11",
    ),
    WifiNetwork(
        ssid="CoffeeShop_Guest",
        signal=62,
        security="Open",
        connected=False,
        in_use=False,
        bssid="D0:21:F9:88:14:02",
    ),
    WifiNetwork(
        ssid="Office-Enterprise",
        signal=55,
        security="WPA2-Enterprise",
        connected=False,
        in_use=False,
        bssid="34:E1:D1:44:90:3A",
    ),
    WifiNetwork(
        ssid="NeighborNet",
        signal=30,
        security="WPA2",
        connected=False,
        in_use=False,
        bssid="00:11:22:33:44:55",
    ),
]


class NetworkService:
    """Network configuration service supporting sysfs/procfs auto-detection and nmcli."""

    # Reading the state walks /sys/class/net and may call nmcli; deferred to the
    # first read, as in services/lazy.py.
    _state = LazyState()

    def __init__(
        self,
        sys_net_dir: str = "/sys/class/net",
        proc_route_path: str = "/proc/net/route",
        resolv_conf_path: str = "/etc/resolv.conf",
        mock: bool = False,
    ):
        self._sys_net_dir = sys_net_dir
        self._proc_route_path = proc_route_path
        self._resolv_conf_path = resolv_conf_path
        self._mock = mock
        self._has_nmcli = False if mock else (shutil.which("nmcli") is not None)

        self._last_update: float = 0.0

        if self._mock:
            self._state = self._init_mock_state()
        else:
            self._state = NetworkState()

    def _load_state(self) -> None:
        if self._mock:
            return
        self._detect_system_network()
        if self._has_nmcli:
            self._update_from_nmcli()
        self._last_update = time.monotonic()

    def _init_mock_state(self) -> NetworkState:
        return NetworkState(
            has_wifi=True,
            wifi_enabled=True,
            connected=True,
            connection_type="wifi",
            interface_name="wlan0",
            active_ssid="Home-WiFi-5G",
            ip_address="192.168.1.142",
            gateway="192.168.1.1",
            dns_servers=["1.1.1.1", "8.8.8.8"],
            available_wifis=[w.model_copy() for w in _MOCK_AVAILABLE_WIFIS],
        )

    def get_state(self, force_refresh: bool = False) -> NetworkState:
        if not self._mock:
            now = time.monotonic()
            if force_refresh or (now - self._last_update > 3.0):
                self._detect_system_network()
                if self._has_nmcli:
                    self._update_from_nmcli()
                self._last_update = now
        return self._state

    def _detect_system_network(self) -> None:
        has_wifi = False
        default_iface = None
        default_gw = None
        active_iface = None
        is_connected = False

        # 1. Parse route table for default gateway and active interface
        if os.path.exists(self._proc_route_path):
            try:
                with open(self._proc_route_path, "r", encoding="utf-8") as f:
                    for line in f.readlines()[1:]:
                        parts = line.strip().split()
                        if len(parts) >= 3 and parts[1] == "00000000":
                            default_iface = parts[0]
                            gw_hex = parts[2]
                            try:
                                gw_bytes = bytes.fromhex(gw_hex)[::-1]
                                default_gw = socket.inet_ntoa(gw_bytes)
                            except Exception:
                                pass
                            break
            except Exception as e:
                logger.debug("Failed reading route table: %s", e)

        # 2. Inspect network interfaces in sys_net_dir
        if os.path.exists(self._sys_net_dir):
            try:
                entries = [d for d in os.listdir(self._sys_net_dir) if d != "lo"]
            except OSError:
                entries = []

            for iface in entries:
                iface_dir = os.path.join(self._sys_net_dir, iface)
                is_wireless = (
                    os.path.exists(os.path.join(iface_dir, "wireless"))
                    or os.path.exists(os.path.join(iface_dir, "phy80211"))
                )
                if is_wireless:
                    has_wifi = True

                operstate = ""
                operstate_file = os.path.join(iface_dir, "operstate")
                if os.path.exists(operstate_file):
                    try:
                        with open(operstate_file, "r", encoding="utf-8") as f:
                            operstate = f.read().strip().lower()
                    except OSError:
                        pass

                carrier = False
                carrier_file = os.path.join(iface_dir, "carrier")
                if os.path.exists(carrier_file):
                    try:
                        with open(carrier_file, "r", encoding="utf-8") as f:
                            carrier = f.read().strip() == "1"
                    except OSError:
                        pass

                if operstate == "up" or carrier:
                    if not active_iface:
                        active_iface = iface
                    if iface == default_iface:
                        active_iface = iface

        if default_iface:
            active_iface = default_iface

        if active_iface:
            is_connected = True
            iface_dir = os.path.join(self._sys_net_dir, active_iface)
            is_active_wireless = (
                os.path.exists(os.path.join(iface_dir, "wireless"))
                or os.path.exists(os.path.join(iface_dir, "phy80211"))
            )
            conn_type = "wifi" if is_active_wireless else "ethernet"
        else:
            conn_type = "none"

        ip_addr = self._detect_local_ip()
        dns_servers = self._detect_dns_servers()

        self._state.has_wifi = has_wifi
        self._state.wifi_enabled = has_wifi
        self._state.connected = is_connected
        self._state.connection_type = conn_type
        self._state.interface_name = active_iface
        self._state.gateway = default_gw
        self._state.ip_address = ip_addr
        self._state.dns_servers = dns_servers
        if not has_wifi:
            self._state.active_ssid = None
            self._state.available_wifis = []

    def _detect_local_ip(self) -> str | None:
        try:
            with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
                s.settimeout(0.5)
                s.connect(("1.1.1.1", 80))
                return s.getsockname()[0]
        except Exception:
            return None

    def _detect_dns_servers(self) -> list[str]:
        servers: list[str] = []
        if os.path.exists(self._resolv_conf_path):
            try:
                with open(self._resolv_conf_path, "r", encoding="utf-8") as f:
                    for line in f:
                        line = line.strip()
                        if line.startswith("nameserver") and len(line.split()) >= 2:
                            ns = line.split()[1]
                            if ns not in servers:
                                servers.append(ns)
            except Exception as e:
                logger.debug("Failed reading resolv.conf: %s", e)
        return servers

    def _update_from_nmcli(self) -> None:
        try:
            res_dev = subprocess.run(
                ["nmcli", "-t", "-f", "DEVICE,TYPE,STATE", "device"],
                capture_output=True,
                text=True,
                timeout=1.5,
            )
            if res_dev.returncode == 0:
                has_nmcli_wifi = False
                for line in res_dev.stdout.splitlines():
                    parts = line.strip().split(":")
                    if len(parts) >= 2 and parts[1].lower() == "wifi":
                        has_nmcli_wifi = True
                        break
                self._state.has_wifi = has_nmcli_wifi

            if self._state.has_wifi:
                res_radio = subprocess.run(
                    ["nmcli", "radio", "wifi"],
                    capture_output=True,
                    text=True,
                    timeout=1.5,
                )
                self._state.wifi_enabled = "enabled" in res_radio.stdout.strip().lower()
            else:
                self._state.wifi_enabled = False

            res_conn = subprocess.run(
                ["nmcli", "-t", "-f", "TYPE,NAME,DEVICE", "connection", "show", "--active"],
                capture_output=True,
                text=True,
                timeout=1.5,
            )
            lines = [line for line in res_conn.stdout.splitlines() if line.strip()]
            if lines:
                self._state.connected = True
                first = lines[0].split(":")
                if len(first) >= 2:
                    raw_type = first[0].lower()
                    if "wireless" in raw_type or "wifi" in raw_type:
                        self._state.connection_type = "wifi"
                        self._state.active_ssid = first[1]
                    else:
                        self._state.connection_type = "ethernet"
                        self._state.active_ssid = None
                    if len(first) >= 3 and first[2]:
                        self._state.interface_name = first[2]
        except Exception as e:
            logger.debug("Failed running nmcli: %s", e)

    def set_wifi_enabled(self, enabled: bool) -> None:
        if not self._state.has_wifi and not self._mock:
            self._state.wifi_enabled = False
            return

        self._state.wifi_enabled = enabled
        if not enabled and self._state.connection_type == "wifi":
            self._state.connected = False
            self._state.active_ssid = None

        if self._has_nmcli:
            val = "on" if enabled else "off"
            try:
                subprocess.run(
                    ["nmcli", "radio", "wifi", val],
                    check=False,
                    timeout=2.0,
                )
            except Exception as e:
                logger.error("nmcli radio wifi error: %s", e)

    def scan_wifis(self) -> list[WifiNetwork]:
        if not self._state.has_wifi and not self._mock:
            self._state.available_wifis = []
            return []

        if self._mock:
            return self._state.available_wifis

        if self._has_nmcli:
            try:
                res = subprocess.run(
                    [
                        "nmcli",
                        "-t",
                        "-f",
                        "IN-USE,SSID,SIGNAL,SECURITY,BSSID",
                        "device",
                        "wifi",
                        "list",
                    ],
                    capture_output=True,
                    text=True,
                    timeout=4.0,
                )
                wifis: list[WifiNetwork] = []
                for line in res.stdout.splitlines():
                    parts = line.split(":")
                    if len(parts) >= 5 and parts[1]:
                        in_use = parts[0] == "*"
                        ssid = parts[1]
                        sig = int(parts[2]) if parts[2].isdigit() else 50
                        sec = parts[3] or "Open"
                        bssid = parts[4]
                        wifis.append(
                            WifiNetwork(
                                ssid=ssid,
                                signal=sig,
                                security=sec,
                                connected=in_use,
                                in_use=in_use,
                                bssid=bssid,
                            )
                        )
                if wifis:
                    self._state.available_wifis = wifis
            except Exception as e:
                logger.debug("Failed scanning wifi with nmcli: %s", e)

        return self._state.available_wifis

    def connect_wifi(self, ssid: str, password: str | None = None) -> bool:
        if not self._state.has_wifi and not self._mock:
            return False

        if self._has_nmcli:
            cmd = ["nmcli", "device", "wifi", "connect", ssid]
            if password:
                cmd.extend(["password", password])
            try:
                res = subprocess.run(cmd, capture_output=True, text=True, timeout=10.0)
                if res.returncode == 0:
                    self._state.connected = True
                    self._state.connection_type = "wifi"
                    self._state.active_ssid = ssid
                    return True
                return False
            except Exception as e:
                logger.error("Failed connecting to wifi: %s", e)
                return False

        if self._mock:
            self._state.connected = True
            self._state.connection_type = "wifi"
            self._state.active_ssid = ssid
            for net in self._state.available_wifis:
                net.connected = net.ssid == ssid
                net.in_use = net.ssid == ssid
            return True

        return False

