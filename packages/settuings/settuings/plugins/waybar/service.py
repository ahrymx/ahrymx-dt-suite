"""Service for inspecting, modifying, and reloading Waybar configurations."""

from __future__ import annotations

import json
import logging
import os
import re
import shutil
import subprocess
from dataclasses import dataclass
from pathlib import Path

logger = logging.getLogger(__name__)

_DEFAULT_USER_WAYBAR_DIR = Path("~/.config/waybar").expanduser()
_DEFAULT_USER_CONFIG = _DEFAULT_USER_WAYBAR_DIR / "config.jsonc"
_ALT_USER_CONFIG = _DEFAULT_USER_WAYBAR_DIR / "config"

def _find_waybar_package_dir() -> Path | None:
    """Locate this repo's packages/waybar directory, if we are running from a checkout.

    Used only to seed a user's Waybar config with the assets this repo ships.
    Returns None for an installed copy, where those assets are not available --
    callers must treat the seeding step as optional.

    SETTUINGS_WAYBAR_PACKAGE_DIR overrides the search.
    """
    override = os.environ.get("SETTUINGS_WAYBAR_PACKAGE_DIR")
    if override:
        candidate = Path(override).expanduser()
        return candidate if (candidate / "config.jsonc").is_file() else None

    # Walk up looking for packages/waybar rather than counting parents: an
    # installed copy sits at an unrelated depth inside site-packages, so a
    # fixed parents[N] silently resolves to a path that does not exist.
    here = Path(__file__).resolve()
    for parent in here.parents:
        candidate = parent / "packages" / "waybar"
        if (candidate / "config.jsonc").is_file():
            return candidate
    return None


_PACKAGE_WAYBAR_DIR = _find_waybar_package_dir()


def _package_asset(*parts: str) -> Path | None:
    """A file shipped in packages/waybar, or None when unavailable."""
    if _PACKAGE_WAYBAR_DIR is None:
        return None
    candidate = _PACKAGE_WAYBAR_DIR.joinpath(*parts)
    return candidate if candidate.is_file() else None


@dataclass
class WaybarState:
    """Current configuration state of Waybar."""

    position: str = "top"  # "top" | "bottom"
    height: int = 34
    floating: bool = True  # Has margins / island styling
    clock_format_24h: bool = True
    clock_show_date: bool = False
    terminal_runner: str = "auto"
    show_settuings_launcher: bool = True
    show_workspaces: bool = True
    show_window_title: bool = True
    show_clock: bool = True
    show_hardware: bool = True
    show_network: bool = True
    show_pulseaudio: bool = True
    show_bluetooth: bool = True
    show_battery: bool = True
    show_tray: bool = True
    show_power: bool = True
    show_wf_record: bool = True
    is_running: bool = False


class WaybarConfigService:
    """Reads, updates, and persists Waybar JSONC configurations."""

    def __init__(self, target_config_path: Path | None = None) -> None:
        self.target_path = target_config_path or _DEFAULT_USER_CONFIG

    def resolve_source_path(self) -> Path | None:
        """Find an existing config file to read from."""
        if self.target_path.is_file():
            return self.target_path
        if self.target_path == _DEFAULT_USER_CONFIG:
            if _ALT_USER_CONFIG.is_file():
                return _ALT_USER_CONFIG
            packaged_config = _package_asset("config.jsonc")
            if packaged_config is not None:
                return packaged_config
        return None

    def _strip_comments(self, content: str) -> str:
        """Remove JSONC comments (// and /* */)."""
        single_stripped = re.sub(r"//.*$", "", content, flags=re.MULTILINE)
        multi_stripped = re.sub(r"/\*.*?\*/", "", single_stripped, flags=re.DOTALL)
        return multi_stripped

    def read_raw_dict(self) -> dict:
        """Load Waybar configuration dictionary."""
        src = self.resolve_source_path()
        if src and src.is_file():
            try:
                raw_text = src.read_text(encoding="utf-8")
                cleaned = self._strip_comments(raw_text)
                return json.loads(cleaned)
            except Exception as exc:
                logger.warning("Failed parsing Waybar config from %s: %s", src, exc)
        return self._default_dict()

    def _default_dict(self) -> dict:
        return {
            "layer": "top",
            "position": "top",
            "height": 38,
            "margin-top": 6,
            "margin-left": 16,
            "margin-right": 24,
            "margin-bottom": 0,
            "spacing": 4,
            "modules-left": ["custom/settuings", "sway/workspaces", "sway/window"],
            "modules-center": ["clock"],
            "modules-right": [
                "custom/wf-record",
                "group/hardware",
                "network",
                "pulseaudio",
                "bluetooth",
                "battery",
                "tray",
                "group/power",
            ],
            "custom/wf-record": {
                "format": "{}",
                "return-type": "json",
                "exec": "wf-record-yad --waybar",
                "interval": 2,
                "on-click": "wf-record-yad",
                "on-click-right": "wf-record-yad --stop",
                "on-click-middle": "wf-record-yad --window",
                "tooltip": True,
            },
            "tray": {
                "icon-size": 22,
                "spacing": 12,
            },
            "custom/settuings": {
                "format": "⚙",
                "tooltip": True,
                "tooltip-format": "SettUings Control Center",
                "on-click": "settuings-launch",
            },
            "clock": {
                "format": "  {:%H:%M}",
            },
            "group/hardware": {
                "orientation": "inherit",
                "drawer": {
                    "transition-duration": 500,
                    "children-class": "hardware-submodule",
                    "transition-left-to-right": True,
                },
                "spacing": 4,
                "modules": [
                    "custom/cpu",
                    "memory",
                    "disk",
                    "network#io",
                ],
            },
            "custom/cpu": {
                "exec": "$HOME/.config/waybar/scripts/cpu-sensors.py",
                "return-type": "json",
                "interval": 2,
                "format": "{}",
                "tooltip": True,
                "on-click-right": "settuings-launch --view system",
            },
            "memory": {
                "interval": 3,
                "format": "󰍛  {percentage}%",
                "states": {"warning": 75, "critical": 90},
                "tooltip": True,
                "tooltip-format": "RAM: {used:0.1f}GiB / {total:0.1f}GiB ({percentage}%)\nSwap: {swapUsed:0.1f}GiB / {swapTotal:0.1f}GiB ({swapPercentage}%)\n• Right-click: System Diagnostics",
                "on-click-right": "settuings-launch --view system",
            },
            "disk": {
                "interval": 30,
                "format": "󰋊  {percentage_used}%",
                "path": "/",
                "tooltip": True,
                "tooltip-format": "Disk Root (/): {used} / {total} ({percentage_used}% used)\nFree: {free}\n• Right-click: System Diagnostics",
                "on-click-right": "settuings-launch --view system",
            },
            "network#io": {
                "interval": 2,
                "format": "󰛴  {bandwidthDownBytes}   󰛵  {bandwidthUpBytes}",
                "format-disconnected": "󰲜  Offline",
                "tooltip": True,
                "tooltip-format": "Network Traffic\nInterface: {ifname}\nDownload: {bandwidthDownBytes}\nUpload: {bandwidthUpBytes}\n• Right-click: Network Settings",
                "on-click-right": "settuings-launch --view network",
            },
            "group/power": {
                "orientation": "inherit",
                "drawer": {
                    "transition-duration": 500,
                    "children-class": "power-submodule",
                    "transition-left-to-right": False,
                },
                "spacing": 6,
                "modules": [
                    "custom/power",
                    "custom/quit",
                    "custom/lock",
                    "custom/suspend",
                    "custom/reboot",
                ],
            },
            "custom/power": {
                "format": "󰐥",
                "tooltip": True,
                "tooltip-format": "Power & Session Menu",
            },
            "custom/quit": {
                "format": "󰗼",
                "tooltip-format": "Log Out",
                "on-click": "swaymsg exit",
            },
            "custom/lock": {
                "format": "󰌾",
                "tooltip-format": "Lock Screen",
                "on-click": "swaylock -f || loginctl lock-session",
            },
            "custom/suspend": {
                "format": "󰤄",
                "tooltip-format": "Suspend",
                "on-click": "systemctl suspend",
            },
            "custom/reboot": {
                "format": "󰜉",
                "tooltip-format": "Reboot",
                "on-click": "systemctl reboot",
            },
        }

    def is_running(self) -> bool:
        """Check if waybar process or user systemd service is active."""
        # Check systemctl --user
        if shutil.which("systemctl"):
            try:
                res = subprocess.run(
                    ["systemctl", "--user", "is-active", "waybar.service"],
                    capture_output=True,
                    text=True,
                    timeout=1.0,
                )
                if res.stdout.strip() == "active":
                    return True
            except Exception:
                pass

        # Check pgrep
        if shutil.which("pgrep"):
            try:
                res = subprocess.run(
                    ["pgrep", "-x", "waybar"],
                    capture_output=True,
                    timeout=1.0,
                )
                return res.returncode == 0
            except Exception:
                pass
        return False

    def get_state(self) -> WaybarState:
        """Parse current Waybar config into WaybarState."""
        data = self.read_raw_dict()
        state = WaybarState()
        state.is_running = self.is_running()

        state.position = str(data.get("position", "top")).lower()
        if state.position not in ("top", "bottom"):
            state.position = "top"

        try:
            state.height = int(data.get("height", 34))
        except (ValueError, TypeError):
            state.height = 34

        m_top = data.get("margin-top", 0)
        m_left = data.get("margin-left", 0)
        state.floating = bool(m_top or m_left)

        # Read module presence
        left = data.get("modules-left", [])
        center = data.get("modules-center", [])
        right = data.get("modules-right", [])
        all_modules = set(left + center + right)

        state.show_settuings_launcher = "custom/settuings" in all_modules
        state.show_workspaces = "sway/workspaces" in all_modules
        state.show_window_title = "sway/window" in all_modules
        state.show_clock = "clock" in all_modules
        state.show_hardware = "group/hardware" in all_modules or "custom/cpu" in all_modules
        state.show_network = "network" in all_modules
        state.show_pulseaudio = "pulseaudio" in all_modules
        state.show_bluetooth = "bluetooth" in all_modules
        state.show_battery = "battery" in all_modules
        state.show_tray = "tray" in all_modules
        state.show_power = "group/power" in all_modules or "custom/power" in all_modules
        state.show_wf_record = "custom/wf-record" in all_modules

        # Clock format inspection
        clock_cfg = data.get("clock", {})
        clock_fmt = clock_cfg.get("format", "")
        state.clock_format_24h = "%H" in clock_fmt
        state.clock_show_date = "%b" in clock_fmt or "%B" in clock_fmt or "%d" in clock_fmt

        return state

    def save_state(self, state: WaybarState) -> tuple[bool, str]:
        """Apply state to config dictionary and write to target path atomically."""
        data = self.read_raw_dict()

        data["position"] = state.position
        data["height"] = max(20, min(60, state.height))

        if state.floating:
            data["margin-top"] = 6
            data["margin-left"] = 16
            data["margin-right"] = 24
            data["margin-bottom"] = 0
        else:
            data["margin-top"] = 0
            data["margin-left"] = 0
            data["margin-right"] = 0
            data["margin-bottom"] = 0

        # Reconstruct modules-left
        new_left = []
        if state.show_settuings_launcher:
            new_left.append("custom/settuings")
        if state.show_workspaces:
            new_left.append("sway/workspaces")
        if state.show_window_title:
            new_left.append("sway/window")
        data["modules-left"] = new_left

        # Reconstruct modules-center
        new_center = []
        if state.show_clock:
            new_center.append("clock")
        data["modules-center"] = new_center

        # Reconstruct modules-right
        new_right = []
        if state.show_wf_record:
            new_right.append("custom/wf-record")
            if "custom/wf-record" not in data:
                data["custom/wf-record"] = {
                    "format": "{}",
                    "return-type": "json",
                    "exec": "wf-record-yad --waybar",
                    "interval": 2,
                    "on-click": "wf-record-yad",
                    "on-click-right": "wf-record-yad --stop",
                    "on-click-middle": "wf-record-yad --window",
                    "tooltip": True,
                }
        if state.show_hardware:
            new_right.append("group/hardware")
            if "group/hardware" not in data:
                data["group/hardware"] = {
                    "orientation": "inherit",
                    "drawer": {
                        "transition-duration": 500,
                        "children-class": "hardware-submodule",
                        "transition-left-to-right": True,
                    },
                    "spacing": 4,
                    "modules": [
                        "custom/cpu",
                        "memory",
                        "disk",
                        "network#io",
                    ],
                }
            if "custom/cpu" not in data:
                data["custom/cpu"] = {
                    "exec": "$HOME/.config/waybar/scripts/cpu-sensors.py",
                    "return-type": "json",
                    "interval": 2,
                    "format": "{}",
                    "tooltip": True,
                    "on-click-right": "settuings-launch --view system",
                }
            if "memory" not in data:
                data["memory"] = {
                    "interval": 3,
                    "format": "󰍛  {percentage}%",
                    "states": {"warning": 75, "critical": 90},
                    "tooltip": True,
                    "tooltip-format": "RAM: {used:0.1f}GiB / {total:0.1f}GiB ({percentage}%)\nSwap: {swapUsed:0.1f}GiB / {swapTotal:0.1f}GiB ({swapPercentage}%)\n• Right-click: System Diagnostics",
                    "on-click-right": "settuings-launch --view system",
                }
            if "disk" not in data:
                data["disk"] = {
                    "interval": 30,
                    "format": "󰋊  {percentage_used}%",
                    "path": "/",
                    "tooltip": True,
                    "tooltip-format": "Disk Root (/): {used} / {total} ({percentage_used}% used)\nFree: {free}\n• Right-click: System Diagnostics",
                    "on-click-right": "settuings-launch --view system",
                }
            if "network#io" not in data:
                data["network#io"] = {
                    "interval": 2,
                    "format": "󰛴  {bandwidthDownBytes}   󰛵  {bandwidthUpBytes}",
                    "format-disconnected": "󰲜  Offline",
                    "tooltip": True,
                    "tooltip-format": "Network Traffic\nInterface: {ifname}\nDownload: {bandwidthDownBytes}\nUpload: {bandwidthUpBytes}\n• Right-click: Network Settings",
                    "on-click-right": "settuings-launch --view network",
                }
        if state.show_network:
            new_right.append("network")
        if state.show_pulseaudio:
            new_right.append("pulseaudio")
        if state.show_bluetooth:
            new_right.append("bluetooth")
        if state.show_battery:
            new_right.append("battery")
        if state.show_tray:
            new_right.append("tray")
        if state.show_power:
            new_right.append("group/power")
            if "group/power" not in data:
                data["group/power"] = {
                    "orientation": "inherit",
                    "drawer": {
                        "transition-duration": 500,
                        "children-class": "power-submodule",
                        "transition-left-to-right": False,
                    },
                    "modules": [
                        "custom/power",
                        "custom/quit",
                        "custom/lock",
                        "custom/suspend",
                        "custom/reboot",
                    ],
                }
            if "custom/power" not in data:
                data["custom/power"] = {
                    "format": "󰐥",
                    "tooltip": True,
                    "tooltip-format": "Power & Session Menu",
                }
            if "custom/quit" not in data:
                data["custom/quit"] = {
                    "format": "󰗼",
                    "tooltip-format": "Log Out",
                    "on-click": "swaymsg exit",
                }
            if "custom/lock" not in data:
                data["custom/lock"] = {
                    "format": "󰌾",
                    "tooltip-format": "Lock Screen",
                    "on-click": "swaylock -f || loginctl lock-session",
                }
            if "custom/suspend" not in data:
                data["custom/suspend"] = {
                    "format": "󰤄",
                    "tooltip-format": "Suspend",
                    "on-click": "systemctl suspend",
                }
            if "custom/reboot" not in data:
                data["custom/reboot"] = {
                    "format": "󰜉",
                    "tooltip-format": "Reboot",
                    "on-click": "systemctl reboot",
                }
        data["modules-right"] = new_right

        # Update clock format
        if "clock" not in data:
            data["clock"] = {}
        time_part = "%H:%M" if state.clock_format_24h else "%I:%M %p"
        if state.clock_show_date:
            data["clock"]["format"] = f"  {{:{time_part}  %a %b %d}}"
        else:
            data["clock"]["format"] = f"  {{:{time_part}}}"
        if "format-alt" not in data["clock"]:
            data["clock"]["format-alt"] = "󰃭  {:%A, %B %d, %Y (%H:%M:%S)}"

        # User configurations must always be saved to target_path (~/.config/waybar/config.jsonc)
        # rather than the repository's starter templates.
        target = self.target_path

        # If target is a symlink, remove the symlink so we write an independent local config file
        # in ~/.config/waybar/ instead of modifying repository source templates.
        try:
            if target.is_symlink():
                target.unlink()
        except OSError:
            pass

        # Write atomically
        try:
            target.parent.mkdir(parents=True, exist_ok=True)

            # Ensure style.css exists in target directory if available in package
            style_target = target.parent / "style.css"
            if not style_target.exists():
                package_style = _package_asset("style.css")
                if package_style is not None:
                    shutil.copy2(package_style, style_target)
                    logger.info("Initialized Waybar style from %s to %s", package_style, style_target)

            # Ensure scripts/cpu-sensors.py exists in target directory
            scripts_target_dir = target.parent / "scripts"
            scripts_target_dir.mkdir(parents=True, exist_ok=True)
            cpu_script_target = scripts_target_dir / "cpu-sensors.py"
            if not cpu_script_target.exists():
                package_script = _package_asset("scripts", "cpu-sensors.py")
                if package_script is not None:
                    shutil.copy2(package_script, cpu_script_target)
                    try:
                        cpu_script_target.chmod(0o755)
                    except OSError:
                        pass
                    logger.info("Initialized cpu-sensors script from %s to %s", package_script, cpu_script_target)

            tmp_path = target.with_suffix(".tmp")
            content = json.dumps(data, indent=4, ensure_ascii=False) + "\n"
            tmp_path.write_text(content, encoding="utf-8")
            tmp_path.replace(target)

            # Ensure 'config' symlink points to 'config.jsonc' for Waybar versions expecting 'config'
            alt_config = target.parent / "config"
            if alt_config != target:
                try:
                    if alt_config.is_symlink():
                        alt_config.unlink()
                        alt_config.symlink_to(target.name)
                    elif not alt_config.exists():
                        alt_config.symlink_to(target.name)
                except OSError:
                    pass

            logger.info("Saved Waybar config to %s", target)
            return True, f"Saved configuration to {target}"
        except Exception as exc:
            logger.error("Failed saving Waybar config: %s", exc)
            return False, f"Save failed: {exc}"


    def reload_waybar(self) -> tuple[bool, str]:
        """Dispatch live reload signal (SIGUSR2) to running Waybar."""
        # 1. Try pkill -SIGUSR2 waybar
        if shutil.which("pkill"):
            try:
                res = subprocess.run(
                    ["pkill", "-SIGUSR2", "waybar"],
                    capture_output=True,
                    text=True,
                    timeout=2.0,
                )
                if res.returncode == 0:
                    return True, "Waybar reloaded successfully (SIGUSR2)."
            except Exception as e:
                logger.debug("pkill -SIGUSR2 failed: %s", e)

        # 2. Try systemctl --user restart/reload
        if shutil.which("systemctl"):
            try:
                res = subprocess.run(
                    ["systemctl", "--user", "reload-or-restart", "waybar.service"],
                    capture_output=True,
                    text=True,
                    timeout=3.0,
                )
                if res.returncode == 0:
                    return True, "Waybar systemd service reloaded successfully."
            except Exception:
                pass

        return False, "Waybar process not found or signal failed (is Waybar running?)."

    def restart_service(self) -> tuple[bool, str]:
        """Restart Waybar user service via systemd or restart standalone process."""
        # 1. Try systemctl --user restart waybar.service
        if shutil.which("systemctl"):
            try:
                res = subprocess.run(
                    ["systemctl", "--user", "restart", "waybar.service"],
                    capture_output=True,
                    text=True,
                    timeout=3.0,
                )
                if res.returncode == 0:
                    return True, "Waybar service restarted via systemctl."
            except Exception as exc:
                logger.debug("Failed systemctl restart: %s", exc)

        # 2. Try standalone process restart
        if shutil.which("pkill"):
            try:
                subprocess.run(["pkill", "-x", "waybar"], capture_output=True, timeout=2.0)
                import time
                time.sleep(0.2)
                for _ in range(8):
                    check = subprocess.run(["pgrep", "-x", "waybar"], capture_output=True)
                    if check.returncode != 0:
                        break
                    time.sleep(0.05)
                if shutil.which("waybar"):
                    subprocess.Popen(
                        ["waybar"],
                        stdout=subprocess.DEVNULL,
                        stderr=subprocess.DEVNULL,
                        start_new_session=True,
                    )
                    return True, "Waybar process restarted."
            except Exception as exc:
                logger.debug("Failed process restart: %s", exc)

        # Fallback to reload signal
        return self.reload_waybar()
