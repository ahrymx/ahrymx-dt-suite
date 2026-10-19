"""Manage XDG Autostart applications (~/.config/autostart/*.desktop).

Standard Freedesktop Autostart Specification:
Applications in ~/.config/autostart/ and /etc/xdg/autostart/ run automatically
on desktop session startup.

To disable a system entry without root privileges, the standard specifies
creating a user-local override with ``Hidden=true``.
"""

from __future__ import annotations

import configparser
import logging
from dataclasses import dataclass
from pathlib import Path

logger = logging.getLogger(__name__)

_DEFAULT_USER_AUTOSTART = Path("~/.config/autostart").expanduser()
_DEFAULT_SYSTEM_AUTOSTART = [Path("/etc/xdg/autostart")]
_DESKTOP_SECTION = "Desktop Entry"


@dataclass
class XdgAutostartEntry:
    """Represents one XDG desktop autostart application."""

    name: str
    exec_cmd: str
    comment: str = ""
    enabled: bool = True
    is_user_owned: bool = True
    desktop_file: Path | None = None

    @property
    def display_name(self) -> str:
        return self.name or (self.desktop_file.stem if self.desktop_file else "Application")


class XdgAutostartManager:
    """Read, create, toggle, and remove XDG Autostart entries."""

    def __init__(
        self,
        user_dir: Path | None = None,
        system_dirs: list[Path] | None = None,
    ) -> None:
        self.user_dir = user_dir or _DEFAULT_USER_AUTOSTART
        self.system_dirs = system_dirs if system_dirs is not None else _DEFAULT_SYSTEM_AUTOSTART

    def read_all(self) -> list[XdgAutostartEntry]:
        """Return all autostart entries, with user entries taking precedence over system ones."""
        entries: dict[str, XdgAutostartEntry] = {}

        # Read system entries first
        for sys_dir in self.system_dirs:
            if not sys_dir.is_dir():
                continue
            for path in sorted(sys_dir.glob("*.desktop")):
                entry = self._parse_file(path, is_user=False)
                if entry:
                    entries[path.name] = entry

        # Read user entries (overriding system entries with identical filename)
        if self.user_dir.is_dir():
            for path in sorted(self.user_dir.glob("*.desktop")):
                entry = self._parse_file(path, is_user=True)
                if entry:
                    entries[path.name] = entry

        return sorted(entries.values(), key=lambda e: e.display_name.lower())

    def _parse_file(self, path: Path, is_user: bool) -> XdgAutostartEntry | None:
        parser = configparser.ConfigParser(interpolation=None)
        parser.optionxform = str
        try:
            parser.read(path, encoding="utf-8")
        except Exception as exc:
            logger.warning("Failed to parse autostart file %s: %s", path, exc)
            return None

        if _DESKTOP_SECTION not in parser:
            return None

        sec = parser[_DESKTOP_SECTION]
        hidden = sec.get("Hidden", "false").strip().lower() in {"true", "1"}
        no_display = sec.get("NoDisplay", "false").strip().lower() in {"true", "1"}
        gnome_enabled = sec.get("X-GNOME-Autostart-enabled", "true").strip().lower() in {"true", "1"}

        enabled = (not hidden) and (not no_display) and gnome_enabled

        return XdgAutostartEntry(
            name=sec.get("Name", path.stem),
            exec_cmd=sec.get("Exec", ""),
            comment=sec.get("Comment", ""),
            enabled=enabled,
            is_user_owned=is_user,
            desktop_file=path,
        )

    def add(self, entry: XdgAutostartEntry) -> Path:
        """Create a new .desktop autostart entry in the user autostart directory."""
        self.user_dir.mkdir(parents=True, exist_ok=True)
        safe_name = "".join(c if c.isalnum() or c in "-_" else "-" for c in entry.name.lower()).strip("-")
        filename = f"{safe_name or 'autostart'}.desktop"
        dest = self.user_dir / filename

        idx = 1
        while dest.exists():
            dest = self.user_dir / f"{safe_name or 'autostart'}-{idx}.desktop"
            idx += 1

        entry.desktop_file = dest
        entry.is_user_owned = True
        self._write_file(dest, entry)
        logger.info("Created autostart entry: %s", dest)
        return dest

    def set_enabled(self, entry: XdgAutostartEntry, enabled: bool) -> None:
        """Toggle autostart status.

        If the entry is system-owned, creates a user override in user_dir
        with the requested enabled state.
        """
        self.user_dir.mkdir(parents=True, exist_ok=True)
        target_path = entry.desktop_file

        if not entry.is_user_owned or target_path is None or not target_path.exists():
            # Create user override
            dest_name = target_path.name if target_path else f"{entry.name.lower()}.desktop"
            target_path = self.user_dir / dest_name
            entry.desktop_file = target_path
            entry.is_user_owned = True

        entry.enabled = enabled
        self._write_file(target_path, entry)
        logger.info("Updated autostart %s: enabled=%s", target_path, enabled)

    def remove(self, entry: XdgAutostartEntry) -> bool:
        """Delete user autostart entry or create a Hidden user override if system-owned."""
        if entry.desktop_file and entry.is_user_owned:
            if entry.desktop_file.exists():
                entry.desktop_file.unlink()
                logger.info("Deleted user autostart file %s", entry.desktop_file)
                return True
            return False

        # System entry: disable it via user override
        self.set_enabled(entry, enabled=False)
        return True

    def _write_file(self, path: Path, entry: XdgAutostartEntry) -> None:
        parser = configparser.ConfigParser(interpolation=None)
        parser.optionxform = str
        if path.exists():
            try:
                parser.read(path, encoding="utf-8")
            except Exception:
                pass

        if _DESKTOP_SECTION not in parser:
            parser[_DESKTOP_SECTION] = {}

        sec = parser[_DESKTOP_SECTION]
        sec["Type"] = "Application"
        sec["Name"] = entry.name
        sec["Exec"] = entry.exec_cmd
        if entry.comment:
            sec["Comment"] = entry.comment
        sec["Hidden"] = "false" if entry.enabled else "true"
        sec["X-GNOME-Autostart-enabled"] = "true" if entry.enabled else "false"

        tmp = path.with_suffix(".tmp")
        with tmp.open("w", encoding="utf-8") as fh:
            parser.write(fh, space_around_delimiters=False)
        tmp.replace(path)
