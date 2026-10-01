"""Power and Battery management service."""

from __future__ import annotations

import json
import logging
import os
import shutil
import subprocess
from pathlib import Path

from settuings.core.models import PowerProfile, PowerState

logger = logging.getLogger(__name__)

_APP_SETTINGS_JSON = Path("~/.config/settuings/settings.json").expanduser()


class PowerService:
    """Manages power profiles and battery state."""

    def __init__(
        self,
        sys_power_dir: str = "/sys/class/power_supply",
        idle_backend: str | None = None,
    ):
        self._sys_power = sys_power_dir
        self._idle_backend_override = idle_backend
        self._has_powerprofilesctl = shutil.which("powerprofilesctl") is not None
        self._state = PowerState(
            battery_present=False,
            battery_percent=100,
            is_charging=False,
            power_plugged=True,
            time_remaining=None,
            current_profile="balanced",
            available_profiles=["power-saver", "balanced", "performance"],
            screen_off_timeout_min=10,
            suspend_timeout_min=30,
        )
        if _APP_SETTINGS_JSON.exists():
            try:
                data = json.loads(_APP_SETTINGS_JSON.read_text(encoding="utf-8"))
                if "screen_off_timeout_min" in data:
                    self._state.screen_off_timeout_min = int(data["screen_off_timeout_min"])
                if "suspend_timeout_min" in data:
                    self._state.suspend_timeout_min = int(data["suspend_timeout_min"])
            except Exception as e:
                logger.debug("Failed reading power settings from settings.json: %s", e)
        self._check_hardware()
        self._check_idle_backend()

    def _check_hardware(self) -> None:
        """Inspect /sys/class/power_supply for a real system battery."""
        sys_power = self._sys_power
        self._state.battery_present = False
        self._state.power_plugged = True
        self._state.time_remaining = None

        if not os.path.exists(sys_power):
            return

        try:
            entries = os.listdir(sys_power)
        except OSError:
            return

        # Check for AC mains
        for entry in entries:
            entry_dir = os.path.join(sys_power, entry)
            type_file = os.path.join(entry_dir, "type")
            if os.path.isfile(type_file):
                try:
                    with open(type_file, "r") as f:
                        dev_type = f.read().strip().lower()
                    if dev_type == "mains":
                        online_file = os.path.join(entry_dir, "online")
                        if os.path.isfile(online_file):
                            with open(online_file, "r") as f:
                                self._state.power_plugged = f.read().strip() == "1"
                except Exception:
                    pass

        # Check for actual internal system battery (exclude peripherals like wireless mice)
        for entry in entries:
            entry_dir = os.path.join(sys_power, entry)
            # Skip known wireless peripheral battery prefixes
            if any(
                entry.startswith(pfx)
                for pfx in ("hidpp_battery_", "mouse_", "keyboard_", "sony_controller_")
            ):
                continue

            scope_file = os.path.join(entry_dir, "scope")
            if os.path.isfile(scope_file):
                try:
                    with open(scope_file, "r") as f:
                        if f.read().strip().lower() == "device":
                            # Peripheral device battery, not system/laptop battery
                            continue
                except Exception:
                    pass

            type_file = os.path.join(entry_dir, "type")
            is_battery = entry.startswith("BAT")
            if os.path.isfile(type_file):
                try:
                    with open(type_file, "r") as f:
                        if f.read().strip().lower() == "battery":
                            is_battery = True
                except Exception:
                    pass

            if is_battery:
                capacity_file = os.path.join(entry_dir, "capacity")
                status_file = os.path.join(entry_dir, "status")
                found_battery = False
                if os.path.isfile(capacity_file):
                    try:
                        with open(capacity_file, "r") as f:
                            self._state.battery_percent = int(f.read().strip())
                        found_battery = True
                    except Exception:
                        pass
                if os.path.isfile(status_file):
                    try:
                        with open(status_file, "r") as f:
                            status = f.read().strip().lower()
                            self._state.is_charging = status == "charging"
                            self._state.power_plugged = status in ("charging", "full")
                        found_battery = True
                    except Exception:
                        pass
                if found_battery:
                    self._state.battery_present = True
                    break

    def _check_idle_backend(self) -> None:
        """Detect which idle daemon backend is available to enforce display off and sleep timeouts."""
        if self._idle_backend_override is not None:
            if self._idle_backend_override.lower() in ("none", "false", ""):
                self._state.idle_backend = None
                self._state.idle_backend_installed = False
                self._state.idle_backend_path = None
            else:
                self._state.idle_backend = self._idle_backend_override
                self._state.idle_backend_installed = True
                self._state.idle_backend_path = f"/usr/bin/{self._idle_backend_override}"
            return

        swayidle_path = shutil.which("swayidle")
        if swayidle_path:
            self._state.idle_backend = "swayidle"
            self._state.idle_backend_installed = True
            self._state.idle_backend_path = swayidle_path
            return

        hypridle_path = shutil.which("hypridle")
        if hypridle_path:
            self._state.idle_backend = "hypridle"
            self._state.idle_backend_installed = True
            self._state.idle_backend_path = hypridle_path
            return

        self._state.idle_backend = None
        self._state.idle_backend_installed = False
        self._state.idle_backend_path = None

    def get_state(self) -> PowerState:
        self._check_hardware()
        self._check_idle_backend()
        if self._has_powerprofilesctl:
            try:
                res = subprocess.run(
                    ["powerprofilesctl", "get"],
                    capture_output=True,
                    text=True,
                    timeout=1.0,
                )
                prof = res.stdout.strip()
                if prof in ("power-saver", "balanced", "performance"):
                    self._state.current_profile = prof  # type: ignore
            except Exception as e:
                logger.debug("powerprofilesctl get error: %s", e)
        return self._state

    def set_profile(self, profile: PowerProfile) -> bool:
        self._state.current_profile = profile
        if self._has_powerprofilesctl:
            try:
                subprocess.run(
                    ["powerprofilesctl", "set", profile],
                    check=False,
                    timeout=1.0,
                )
                return True
            except Exception as e:
                logger.error("powerprofilesctl set error: %s", e)
                return False
        return True

    def _save_timeouts(self) -> None:
        try:
            _APP_SETTINGS_JSON.parent.mkdir(parents=True, exist_ok=True)
            existing: dict[str, object] = {}
            if _APP_SETTINGS_JSON.exists():
                try:
                    existing = json.loads(_APP_SETTINGS_JSON.read_text(encoding="utf-8"))
                except Exception:
                    existing = {}
            existing["screen_off_timeout_min"] = self._state.screen_off_timeout_min
            existing["suspend_timeout_min"] = self._state.suspend_timeout_min
            _APP_SETTINGS_JSON.write_text(json.dumps(existing, indent=2), encoding="utf-8")
        except Exception as e:
            logger.debug("Failed saving power timeouts to settings.json: %s", e)

    def _apply_idle_config(self) -> None:
        """Update idle configuration script/file if an idle management backend is installed."""
        if not self._state.idle_backend_installed:
            return

        screen_off_sec = self._state.screen_off_timeout_min * 60
        suspend_sec = self._state.suspend_timeout_min * 60

        if self._state.idle_backend == "swayidle":
            script_path = Path("~/.config/sway/scripts/idle.sh").expanduser()
            try:
                script_path.parent.mkdir(parents=True, exist_ok=True)
                timeout_lines: list[str] = []
                if screen_off_sec > 0:
                    timeout_lines.append(
                        f"  timeout {screen_off_sec} 'swaymsg \"output * power off\"' \\\n"
                        f"  resume 'swaymsg \"output * power on\"' \\"
                    )
                if suspend_sec > 0:
                    timeout_lines.append(
                        f"  timeout {suspend_sec} 'systemctl suspend' \\"
                    )

                if timeout_lines:
                    timeouts_joined = "\n".join(timeout_lines)
                    content = (
                        "#!/bin/sh\n"
                        "# Generated by settuings\n"
                        "# Display & Sleep idle management\n"
                        "killall swayidle 2>/dev/null\n"
                        f"swayidle -w \\\n{timeouts_joined}\n"
                    )
                    content = content.rstrip(" \\\n") + " &\n"
                else:
                    content = (
                        "#!/bin/sh\n"
                        "# Generated by settuings - idle timeouts disabled\n"
                        "killall swayidle 2>/dev/null\n"
                    )
                script_path.write_text(content, encoding="utf-8")
                script_path.chmod(0o755)
            except Exception as e:
                logger.debug("Failed writing swayidle script: %s", e)
        elif self._state.idle_backend == "hypridle":
            config_path = Path("~/.config/hypr/hypridle.conf").expanduser()
            try:
                config_path.parent.mkdir(parents=True, exist_ok=True)
                listeners: list[str] = []
                if screen_off_sec > 0:
                    listeners.append(
                        "listener {\n"
                        f"    timeout = {screen_off_sec}\n"
                        "    on-timeout = hyprctl dispatch dpms off\n"
                        "    on-resume = hyprctl dispatch dpms on\n"
                        "}\n"
                    )
                if suspend_sec > 0:
                    listeners.append(
                        "listener {\n"
                        f"    timeout = {suspend_sec}\n"
                        "    on-timeout = systemctl suspend\n"
                        "}\n"
                    )
                content = (
                    "# Generated by settuings\n"
                    "general {\n"
                    "    lock_cmd = pidof hyprlock || hyprlock\n"
                    "}\n\n"
                    + "\n".join(listeners)
                )
                config_path.write_text(content, encoding="utf-8")
            except Exception as e:
                logger.debug("Failed writing hypridle config: %s", e)

    def set_screen_off_timeout(self, minutes: int) -> None:
        self._state.screen_off_timeout_min = max(0, min(120, minutes))
        self._save_timeouts()
        self._apply_idle_config()

    def set_suspend_timeout(self, minutes: int) -> None:
        self._state.suspend_timeout_min = max(0, min(240, minutes))
        self._save_timeouts()
        self._apply_idle_config()
