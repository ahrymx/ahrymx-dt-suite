"""Systemd User Services & XDG Autostart management adapted from SwayDesk.

Allows viewing and controlling user background services (pipewire, waybar, mako,
swayidle, etc.) and startup .desktop files via `systemctl --user` without D-Bus.
"""

from __future__ import annotations

import logging
import os
import shutil
import subprocess
from dataclasses import dataclass
from pathlib import Path

logger = logging.getLogger(__name__)

_XDG_AUTOSTART = Path("~/.config/autostart").expanduser()


@dataclass
class UserService:
    """Represents a systemd user service, timer, socket, or target."""

    unit: str
    active: str  # active, inactive, failed
    sub: str  # running, dead, exited, waiting, listening
    enabled: str  # enabled, disabled, static, unknown
    description: str = ""

    @property
    def unit_type(self) -> str:
        """Return the unit type suffix, e.g. 'service', 'timer', 'socket', 'target'."""
        return self.unit.rsplit(".", 1)[-1] if "." in self.unit else ""

    @property
    def is_running(self) -> bool:
        return self.active == "active" and self.sub in ("running", "listening", "waiting", "active")

    @property
    def is_failed(self) -> bool:
        return self.active == "failed"

    @property
    def is_enabled(self) -> bool:
        return self.enabled == "enabled"


class UserServicesManager:
    """Manages systemd user services and XDG autostart."""

    def __init__(
        self,
        user_dirs_path: Path | None = None,
        config_dir: Path | None = None,
    ) -> None:
        # Both injected so a test can point them at a tmp_path instead of the
        # real home: an export that writes to the developer's own ~/Downloads
        # is a test with a side effect.
        self._user_dirs_path = user_dirs_path
        self._config_dir = config_dir or Path("~/.config/settuings").expanduser()
        self._mock_services = [
            UserService(
                "pipewire.service", "active", "running", "enabled", "PipeWire Multimedia Service"
            ),
            UserService(
                "wireplumber.service",
                "active",
                "running",
                "enabled",
                "Session / Policy Manager for PipeWire",
            ),
            UserService(
                "waybar.service", "active", "running", "enabled", "Highly customizable Wayland bar"
            ),
            UserService(
                "mako.service",
                "active",
                "running",
                "enabled",
                "Lightweight Wayland notification daemon",
            ),
            UserService(
                "swayidle.service",
                "active",
                "running",
                "enabled",
                "Idle management daemon for Wayland",
            ),
            UserService(
                "xdg-desktop-portal-wlr.service",
                "active",
                "running",
                "static",
                "Portal backend for wlroots",
            ),
            UserService(
                "xdg-desktop-portal.service",
                "active",
                "running",
                "static",
                "Portal frontend service",
            ),
            UserService("mpd.service", "inactive", "dead", "disabled", "Music Player Daemon"),
            UserService(
                "broken-agent.service", "failed", "failed", "enabled", "Failed desktop agent service"
            ),
            # Sockets
            UserService(
                "pipewire.socket", "active", "listening", "enabled", "PipeWire Multimedia Socket"
            ),
            UserService(
                "pipewire-pulse.socket", "active", "listening", "enabled", "PulseAudio Emulation Socket"
            ),
            UserService(
                "gpg-agent.socket", "active", "listening", "static", "GnuPG Cryptographic Agent Socket"
            ),
            # Timers
            UserService(
                "systemd-tmpfiles-clean.timer", "active", "waiting", "static", "Daily Temporary Files Cleanup Timer"
            ),
            UserService(
                "backup.timer", "active", "waiting", "enabled", "Scheduled User Workspace Backup Timer"
            ),
            UserService(
                "app-cleanup.timer", "inactive", "dead", "disabled", "Periodic App Cache Cleanup Timer"
            ),
            # Targets
            UserService(
                "graphical-session.target", "active", "active", "static", "Current Graphical User Session"
            ),
            UserService(
                "sway-session.target", "active", "active", "static", "Sway Compositor Session Target"
            ),
        ]

    @property
    def _has_systemctl(self) -> bool:
        """Whether `systemctl --user` works here, probed once, on first use.

        The probe is itself a process spawn, so it waits until somebody asks
        about services rather than running while the app is still starting.
        """
        cached = self.__dict__.get("_has_systemctl_cached")
        if cached is None:
            cached = self._check_systemd_user_available()
            self.__dict__["_has_systemctl_cached"] = cached
        return cached

    def _check_systemd_user_available(self) -> bool:
        """Check if systemctl --user is reachable in this environment."""
        if not shutil.which("systemctl"):
            return False
        import os

        if not os.environ.get("XDG_RUNTIME_DIR") and not os.environ.get("DBUS_SESSION_BUS_ADDRESS"):
            return False
        try:
            res = subprocess.run(
                ["systemctl", "--user", "is-system-running"],
                capture_output=True,
                timeout=1.0,
            )
            return res.returncode in (0, 1) and b"Failed to connect" not in res.stderr
        except Exception:
            return False

    def _apply_filters(
        self,
        services: list[UserService],
        filter_type: str = "",
        filter_state: str = "",
        filter_startup: str = "",
        filter_text: str = "",
    ) -> list[UserService]:
        """Apply unit type, active state, startup state, and search text filters."""
        filtered: list[UserService] = []
        ft = filter_type.strip().lower()
        fst = filter_state.strip().lower()
        fsu = filter_startup.strip().lower()
        txt = filter_text.strip().lower()

        for s in services:
            if ft and s.unit_type.lower() != ft:
                continue
            if fst and s.active.lower() != fst:
                continue
            if fsu and s.enabled.lower() != fsu:
                continue
            if txt and (txt not in s.unit.lower() and txt not in s.description.lower()):
                continue
            filtered.append(s)

        return sorted(filtered, key=lambda s: (not s.is_running, s.unit))

    def list_services(
        self,
        filter_type: str = "",
        filter_state: str = "",
        filter_startup: str = "",
        filter_text: str = "",
    ) -> list[UserService]:
        """Fetch filtered list of user systemd services, timers, sockets, and targets."""
        if not self._has_systemctl:
            return self._apply_filters(
                list(self._mock_services),
                filter_type=filter_type,
                filter_state=filter_state,
                filter_startup=filter_startup,
                filter_text=filter_text,
            )

        try:
            # 1. Get unit states
            type_args = [f"--type={filter_type}"] if filter_type else []
            res_units = subprocess.run(
                [
                    "systemctl",
                    "--user",
                    "list-units",
                    *type_args,
                    "--all",
                    "--no-legend",
                    "--plain",
                ],
                capture_output=True,
                text=True,
                timeout=2.0,
            )

            # 2. Get unit enabled states
            res_files = subprocess.run(
                [
                    "systemctl",
                    "--user",
                    "list-unit-files",
                    *type_args,
                    "--no-legend",
                ],
                capture_output=True,
                text=True,
                timeout=2.0,
            )
            enabled_map: dict[str, str] = {}
            for line in res_files.stdout.splitlines():
                parts = line.split()
                if len(parts) >= 2:
                    enabled_map[parts[0]] = parts[1]

            services: list[UserService] = []
            for line in res_units.stdout.splitlines():
                parts = line.split(maxsplit=4)
                if len(parts) >= 4:
                    unit_name = parts[0]
                    load = parts[1]
                    active = parts[2]
                    sub = parts[3]
                    desc = parts[4] if len(parts) > 4 else ""
                    en_state = enabled_map.get(unit_name, "unknown")
                    if load != "not-found":
                        services.append(
                            UserService(
                                unit=unit_name,
                                active=active,
                                sub=sub,
                                enabled=en_state,
                                description=desc,
                            )
                        )

            if services:
                return self._apply_filters(
                    services,
                    filter_type=filter_type,
                    filter_state=filter_state,
                    filter_startup=filter_startup,
                    filter_text=filter_text,
                )
        except Exception as e:
            logger.debug("Failed querying systemctl: %s", e)

        return self._apply_filters(
            list(self._mock_services),
            filter_type=filter_type,
            filter_state=filter_state,
            filter_startup=filter_startup,
            filter_text=filter_text,
        )

    def daemon_reload(self) -> bool:
        """Run systemctl --user daemon-reload."""
        if not self._has_systemctl:
            return True
        try:
            res = subprocess.run(["systemctl", "--user", "daemon-reload"], timeout=5.0)
            return res.returncode == 0
        except Exception:
            return False

    def export_dir(self) -> Path:
        """Where an export lands: the user's Downloads, else settuings' config.

        A CSV is a file the user asked for and then goes looking for, so it
        belongs where downloaded files go, not in a dotfile directory they
        would have to be told about. Downloads is read from
        `~/.config/user-dirs.dirs` rather than hardcoded, because it is
        localised ("Téléchargements") and relocatable, and settuings' own
        Defaults page is one of the things that can move it.

        It has to already exist and be writable. Creating `~/Downloads` on a
        machine that deliberately has none would be inventing the user a
        directory to hold a file they can find either way, so that case falls
        back instead.
        """
        from settuings.services.xdg_mime import UserDirsManager

        try:
            downloads = Path(
                UserDirsManager(self._user_dirs_path).read()["XDG_DOWNLOAD_DIR"]
            ).expanduser()
        except Exception as exc:
            logger.debug("Could not resolve the Downloads directory: %s", exc)
        else:
            if downloads.is_dir() and os.access(downloads, os.W_OK):
                return downloads
            logger.info(
                "%s is not a writable directory; exporting to %s instead",
                downloads,
                self._config_dir,
            )

        self._config_dir.mkdir(parents=True, exist_ok=True)
        return self._config_dir

    def export_csv(self, services: list[UserService], filepath: Path | str | None = None) -> str:
        """Export given services list to CSV, returning absolute path."""
        import csv
        from datetime import datetime

        if filepath is None:
            target = self.export_dir() / "services_export.csv"
        else:
            target = Path(filepath)
            target.parent.mkdir(parents=True, exist_ok=True)

        with open(target, "w", newline="", encoding="utf-8") as f:
            writer = csv.writer(f)
            writer.writerow([f"# Settuings User Services Export - {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}"])
            writer.writerow(["unit", "type", "active", "sub", "enabled", "description"])
            for s in services:
                writer.writerow([s.unit, s.unit_type, s.active, s.sub, s.enabled, s.description])

        return str(target.resolve())

    def start_service(self, unit: str) -> bool:
        if not self._has_systemctl:
            for s in self._mock_services:
                if s.unit == unit:
                    s.active = "active"
                    s.sub = "running"
            return True
        try:
            res = subprocess.run(["systemctl", "--user", "start", unit], timeout=3.0)
            return res.returncode == 0
        except Exception:
            return False

    def stop_service(self, unit: str) -> bool:
        if not self._has_systemctl:
            for s in self._mock_services:
                if s.unit == unit:
                    s.active = "inactive"
                    s.sub = "dead"
            return True
        try:
            res = subprocess.run(["systemctl", "--user", "stop", unit], timeout=3.0)
            return res.returncode == 0
        except Exception:
            return False

    def restart_service(self, unit: str) -> bool:
        if not self._has_systemctl:
            return True
        try:
            res = subprocess.run(["systemctl", "--user", "restart", unit], timeout=3.0)
            return res.returncode == 0
        except Exception:
            return False

    def enable_service(self, unit: str) -> bool:
        if not self._has_systemctl:
            for s in self._mock_services:
                if s.unit == unit:
                    s.enabled = "enabled"
            return True
        try:
            res = subprocess.run(["systemctl", "--user", "enable", unit], timeout=3.0)
            return res.returncode == 0
        except Exception:
            return False

    def disable_service(self, unit: str) -> bool:
        if not self._has_systemctl:
            for s in self._mock_services:
                if s.unit == unit:
                    s.enabled = "disabled"
            return True
        try:
            res = subprocess.run(["systemctl", "--user", "disable", unit], timeout=3.0)
            return res.returncode == 0
        except Exception:
            return False
