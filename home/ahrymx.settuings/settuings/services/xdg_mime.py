"""XDG desktop portals, MIME default applications, and user directory management.

Adapted from SwayDesk:
1. MimeManager: query and configure default apps for 8 well-known roles
   using xdg-mime and freedesktop .desktop directory scanning.
2. UserDirsManager: manage ~/.config/user-dirs.dirs with $HOME expansion.
3. PortalManager: check and fix xdg-desktop-portal integration on Sway.
"""

from __future__ import annotations

import configparser
import logging
import os
import re
import shutil
import subprocess
from dataclasses import dataclass
from pathlib import Path
from typing import Any

logger = logging.getLogger(__name__)

MIME_ROLES: dict[str, str] = {
    "browser": "x-scheme-handler/http",
    "terminal": "application/x-terminal-emulator",
    "file-manager": "inode/directory",
    "image-viewer": "image/png",
    "pdf-viewer": "application/pdf",
    "text-editor": "text/plain",
    "video-player": "video/mp4",
    "archive-manager": "application/zip",
}

ROLE_LABELS: dict[str, str] = {
    "browser": "Web Browser",
    "terminal": "Terminal Emulator",
    "file-manager": "File Manager",
    "text-editor": "Text Editor",
    "image-viewer": "Image Viewer",
    "pdf-viewer": "PDF Viewer",
    "video-player": "Video Player",
    "archive-manager": "Archive Manager",
}

_DEFAULT_APP_DIRS: list[Path] = [
    Path("/usr/share/applications"),
    Path("/usr/local/share/applications"),
    Path("~/.local/share/applications").expanduser(),
    Path("/var/lib/flatpak/exports/share/applications"),
    Path("~/.local/share/flatpak/exports/share/applications").expanduser(),
]


@dataclass
class DesktopApp:
    """A .desktop application that can handle a role or MIME type."""

    name: str
    desktop_file: str  # e.g. "firefox.desktop"
    icon: str = ""
    comment: str = ""


class MimeManager:
    """Query and set per-role MIME default applications."""

    def __init__(self, application_dirs: list[Path] | None = None) -> None:
        self.app_dirs = application_dirs if application_dirs is not None else _DEFAULT_APP_DIRS

    @staticmethod
    def roles() -> list[str]:
        return list(MIME_ROLES.keys())

    @staticmethod
    def role_label(role: str) -> str:
        return ROLE_LABELS.get(role, role.title())

    @staticmethod
    def mime_for_role(role: str) -> str | None:
        return MIME_ROLES.get(role)

    def get_default(self, role: str) -> str:
        """Return the desktop-file name or command set as default for role."""
        mime = MIME_ROLES.get(role)
        if not mime:
            return ""

        if shutil.which("xdg-mime"):
            try:
                res = subprocess.run(
                    ["xdg-mime", "query", "default", mime],
                    capture_output=True,
                    text=True,
                    timeout=2.0,
                )
                if res.returncode == 0 and res.stdout.strip():
                    return res.stdout.strip()
            except Exception as e:
                logger.debug("xdg-mime query error: %s", e)

        if role == "terminal":
            return os.environ.get("TERMINAL", "")

        return ""

    def set_default(self, role: str, desktop_file: str) -> bool:
        """Set desktop_file as the default handler for role."""
        mime = MIME_ROLES.get(role)
        if not mime:
            logger.warning("set_default: unknown role %r", role)
            return False

        if not shutil.which("xdg-mime"):
            logger.warning("set_default: xdg-mime binary not found on PATH")
            return False

        try:
            res = subprocess.run(
                ["xdg-mime", "default", desktop_file, mime],
                capture_output=True,
                text=True,
                timeout=2.0,
            )
            return res.returncode == 0
        except Exception as e:
            logger.warning("xdg-mime default failed: %s", e)
            return False

    def list_apps_for(self, role: str) -> list[DesktopApp]:
        """Return installed applications that can handle role."""
        if role == "terminal":
            return self._scan_terminal_apps()

        mime = MIME_ROLES.get(role)
        if not mime:
            return []

        return self._scan_desktop_files(mime)

    def _scan_terminal_apps(self) -> list[DesktopApp]:
        apps: list[DesktopApp] = []
        seen: set[str] = set()

        for app_dir in self.app_dirs:
            if not app_dir.is_dir():
                continue
            for path in sorted(app_dir.glob("*.desktop")):
                if path.name in seen:
                    continue
                info = _parse_desktop_info(path)
                if info and "TerminalEmulator" in info.get("categories", ""):
                    apps.append(
                        DesktopApp(
                            name=info.get("name", path.stem),
                            desktop_file=path.name,
                            icon=info.get("icon", ""),
                            comment=info.get("comment", ""),
                        )
                    )
                    seen.add(path.name)

        return sorted(apps, key=lambda a: a.name.lower())

    def _scan_desktop_files(self, mime: str) -> list[DesktopApp]:
        apps: list[DesktopApp] = []
        seen: set[str] = set()

        for app_dir in self.app_dirs:
            if not app_dir.is_dir():
                continue
            for path in sorted(app_dir.glob("*.desktop")):
                if path.name in seen:
                    continue
                info = _parse_desktop_info(path)
                if info is None:
                    continue
                mimetypes = info.get("mimetypes", [])
                if any(m == mime or (m.endswith("/*") and mime.startswith(m[:-1])) for m in mimetypes):
                    apps.append(
                        DesktopApp(
                            name=info.get("name", path.stem),
                            desktop_file=path.name,
                            icon=info.get("icon", ""),
                            comment=info.get("comment", ""),
                        )
                    )
                    seen.add(path.name)

        return sorted(apps, key=lambda a: a.name.lower())


# ------------------------------------------------------------------
# UserDirsManager
# ------------------------------------------------------------------

_USER_DIRS_FILE = Path("~/.config/user-dirs.dirs").expanduser()

XDG_DIR_KEYS: list[str] = [
    "XDG_DESKTOP_DIR",
    "XDG_DOCUMENTS_DIR",
    "XDG_DOWNLOAD_DIR",
    "XDG_MUSIC_DIR",
    "XDG_PICTURES_DIR",
    "XDG_VIDEOS_DIR",
    "XDG_TEMPLATES_DIR",
    "XDG_PUBLICSHARE_DIR",
]

_XDG_DEFAULTS: dict[str, str] = {
    "XDG_DESKTOP_DIR": "$HOME/Desktop",
    "XDG_DOCUMENTS_DIR": "$HOME/Documents",
    "XDG_DOWNLOAD_DIR": "$HOME/Downloads",
    "XDG_MUSIC_DIR": "$HOME/Music",
    "XDG_PICTURES_DIR": "$HOME/Pictures",
    "XDG_VIDEOS_DIR": "$HOME/Videos",
    "XDG_TEMPLATES_DIR": "$HOME/Templates",
    "XDG_PUBLICSHARE_DIR": "$HOME/Public",
}


class UserDirsManager:
    """Read and write the 8 standard XDG user directories."""

    def __init__(self, user_dirs_path: Path | None = None) -> None:
        self.path = user_dirs_path or _USER_DIRS_FILE

    def read(self) -> dict[str, str]:
        """Parse ~/.config/user-dirs.dirs and return {KEY: expanded_path}."""
        result: dict[str, str] = dict(_XDG_DEFAULTS)
        home = str(Path.home())

        if not self.path.exists():
            return {k: v.replace("$HOME", home) for k, v in result.items()}

        try:
            for line in self.path.read_text(encoding="utf-8").splitlines():
                line = line.strip()
                if not line or line.startswith("#"):
                    continue
                m = re.match(r'^(XDG_\w+_DIR)="(.+)"$', line)
                if m:
                    key, val = m.group(1), m.group(2)
                    result[key] = val
        except Exception as e:
            logger.warning("Failed reading user-dirs.dirs: %s", e)

        return {k: v.replace("$HOME", home) for k, v in result.items()}

    def write(self, dirs: dict[str, str]) -> None:
        """Write user directories to ~/.config/user-dirs.dirs with $HOME placeholders."""
        home = str(Path.home())
        lines = [
            "# Settuings — XDG user directories",
            "# Managed by settuings control center.",
            "",
        ]
        for key in XDG_DIR_KEYS:
            val = dirs.get(key, _XDG_DEFAULTS.get(key, ""))
            val_placeholder = val.replace(home, "$HOME")
            lines.append(f'{key}="{val_placeholder}"')

        self.path.parent.mkdir(parents=True, exist_ok=True)
        tmp = self.path.with_suffix(".tmp")
        tmp.write_text("\n".join(lines) + "\n", encoding="utf-8")
        tmp.replace(self.path)

        if shutil.which("xdg-user-dirs-update"):
            try:
                subprocess.run(["xdg-user-dirs-update"], check=False, timeout=2.0)
            except Exception as e:
                logger.debug("xdg-user-dirs-update failed: %s", e)

    @staticmethod
    def default_dirs() -> dict[str, str]:
        return dict(_XDG_DEFAULTS)


# ------------------------------------------------------------------
# PortalManager
# ------------------------------------------------------------------

_PORTALS_CONF_DIR = Path("~/.config/xdg-desktop-portal").expanduser()
_PORTALS_CONF_PATH = _PORTALS_CONF_DIR / "sway-portals.conf"

_PORTAL_CONF_CONTENT = """[preferred]
default=gtk
org.freedesktop.impl.portal.Screenshot=gtk
org.freedesktop.impl.portal.ScreenCast=gtk
org.freedesktop.impl.portal.FileChooser=gtk
org.freedesktop.impl.portal.Notification=gtk
"""


class PortalManager:
    """Check and fix XDG desktop portals for Sway/Wayland."""

    def __init__(self, portals_conf_path: Path | None = None) -> None:
        self.conf_path = portals_conf_path or _PORTALS_CONF_PATH

    def check_prerequisites(self) -> dict[str, bool]:
        return {
            "gsettings_binary": shutil.which("gsettings") is not None,
            "portal_gtk_installed": self._check_gtk_installed(),
            "portal_running": self._check_portal_running(),
            "portals_conf": self.conf_path.exists(),
        }

    def create_portals_conf(self) -> None:
        self.conf_path.parent.mkdir(parents=True, exist_ok=True)
        self.conf_path.write_text(_PORTAL_CONF_CONTENT, encoding="utf-8")
        logger.info("Created portals config at %s", self.conf_path)

    def restart_portal_services(self) -> bool:
        svcs = ["xdg-desktop-portal.service", "xdg-desktop-portal-gtk.service"]
        results = []
        for svc in svcs:
            try:
                res = subprocess.run(
                    ["systemctl", "--user", "restart", svc],
                    capture_output=True,
                    timeout=3.0,
                )
                results.append(res.returncode == 0)
            except Exception:
                results.append(False)
        return all(results)

    def fix_all(self) -> dict[str, bool]:
        status = self.check_prerequisites()
        if not status["portals_conf"]:
            self.create_portals_conf()
        if not status["portal_running"]:
            self.restart_portal_services()
        return self.check_prerequisites()

    @staticmethod
    def _check_gtk_installed() -> bool:
        search_dirs = [
            Path("/usr/lib/systemd/user"),
            Path("/usr/share/systemd/user"),
            Path("/lib/systemd/user"),
        ]
        return any((d / "xdg-desktop-portal-gtk.service").exists() for d in search_dirs)

    @staticmethod
    def _check_portal_running() -> bool:
        try:
            res = subprocess.run(
                ["systemctl", "--user", "is-active", "xdg-desktop-portal.service"],
                capture_output=True,
                text=True,
                timeout=2.0,
            )
            return res.returncode == 0 and res.stdout.strip() == "active"
        except Exception:
            return False


# ------------------------------------------------------------------
# Internal helpers
# ------------------------------------------------------------------


def _parse_desktop_info(path: Path) -> dict[str, Any] | None:
    try:
        parser = configparser.RawConfigParser(interpolation=None)
        parser.optionxform = str
        parser.read(path, encoding="utf-8")
    except Exception:
        return None

    section = "Desktop Entry"
    if section not in parser:
        return None

    sec = parser[section]
    if sec.get("Type", "") != "Application":
        return None
    if sec.get("NoDisplay", "false").lower() in {"true", "1"}:
        return None

    raw_mimes = sec.get("MimeType", "")
    mimetypes = [m.strip() for m in raw_mimes.split(";") if m.strip()]

    return {
        "name": sec.get("Name", path.stem),
        "icon": sec.get("Icon", ""),
        "comment": sec.get("Comment", ""),
        "mimetypes": mimetypes,
        "categories": sec.get("Categories", ""),
    }
