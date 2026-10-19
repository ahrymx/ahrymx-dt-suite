"""Read, write, create, and delete .desktop application shortcut files.

Adapted from SwayDesk:
Sources:
- User: ~/.local/share/applications/ (full CRUD, user-owned)
- System: /usr/share/applications/ etc. (read-only; editing creates a user override)
"""

from __future__ import annotations

import configparser
import logging
import re
from dataclasses import dataclass
from pathlib import Path

logger = logging.getLogger(__name__)

_SECTION = "Desktop Entry"

_FIELD_TO_KEY = {
    "name": "Name",
    "exec_cmd": "Exec",
    "icon": "Icon",
    "comment": "Comment",
    "categories": "Categories",
}

_DEFAULT_USER_DIR = Path("~/.local/share/applications").expanduser()

_DEFAULT_SYSTEM_DIRS: list[Path] = [
    Path("/usr/share/applications"),
    Path("/usr/local/share/applications"),
    Path("/var/lib/flatpak/exports/share/applications"),
    Path("~/.local/share/flatpak/exports/share/applications").expanduser(),
]


@dataclass
class DesktopEntry:
    """A single .desktop application shortcut."""

    path: Path
    name: str = ""
    exec_cmd: str = ""
    icon: str = ""
    comment: str = ""
    categories: str = ""
    terminal: bool = False
    no_display: bool = False
    entry_type: str = "Application"
    user_base_dir: Path = _DEFAULT_USER_DIR

    @property
    def is_user_owned(self) -> bool:
        try:
            self.path.relative_to(self.user_base_dir)
            return True
        except ValueError:
            return False

    @property
    def display_name(self) -> str:
        return self.name or self.path.stem

    @property
    def source_label(self) -> str:
        return "User" if self.is_user_owned else "System"


class ShortcutManager:
    """CRUD manager for .desktop application shortcut files."""

    def __init__(
        self,
        user_dir: Path | None = None,
        system_dirs: list[Path] | None = None,
    ) -> None:
        self.user_dir = user_dir or _DEFAULT_USER_DIR
        self.system_dirs = system_dirs if system_dirs is not None else _DEFAULT_SYSTEM_DIRS

    def list_user(self) -> list[DesktopEntry]:
        """Return all Application entries from the user applications dir."""
        return self._scan(self.user_dir)

    def list_system(self) -> list[DesktopEntry]:
        """Return all Application entries from system dirs, deduplicated by filename."""
        seen: set[str] = set()
        result: list[DesktopEntry] = []
        for d in self.system_dirs:
            for entry in self._scan(d):
                if entry.path.name not in seen:
                    result.append(entry)
                    seen.add(entry.path.name)
        return sorted(result, key=lambda e: e.display_name.lower())

    def list_all(self) -> list[DesktopEntry]:
        """Return merged user and system entries, with user entries taking precedence."""
        user_entries = {e.path.name: e for e in self.list_user()}
        system_entries = {e.path.name: e for e in self.list_system()}

        # Merge: user entries override system entries of the same filename
        merged = dict(system_entries)
        merged.update(user_entries)
        return sorted(merged.values(), key=lambda e: e.display_name.lower())

    def read(self, path: Path) -> DesktopEntry:
        """Parse path into a DesktopEntry."""
        parser = _make_parser()
        parser.read(path, encoding="utf-8")
        sec = parser[_SECTION] if _SECTION in parser else {}
        return DesktopEntry(
            path=path,
            name=sec.get("Name", ""),
            exec_cmd=sec.get("Exec", ""),
            icon=sec.get("Icon", ""),
            comment=sec.get("Comment", ""),
            categories=sec.get("Categories", ""),
            terminal=_to_bool(sec.get("Terminal", "false")),
            no_display=_to_bool(sec.get("NoDisplay", "false")),
            entry_type=sec.get("Type", "Application"),
            user_base_dir=self.user_dir,
        )

    def write(self, entry: DesktopEntry) -> Path:
        """Write entry to disk.

        If entry is user-owned, overwrites in place.
        If entry is system-owned, creates a user override at ~/.local/share/applications/<basename>.
        """
        dest = entry.path if entry.is_user_owned else self.user_dir / entry.path.name
        self.user_dir.mkdir(parents=True, exist_ok=True)
        _write_file(entry, dest)
        entry.path = dest
        entry.user_base_dir = self.user_dir
        logger.info("ShortcutManager.write: %s", dest)
        return dest

    def create(self, entry: DesktopEntry) -> Path:
        """Create a new .desktop file in the user directory."""
        if entry.path == Path(".") or not entry.path.name:
            safe = "".join(
                c if c.isalnum() or c in "-_" else "-" for c in entry.name.lower()
            ).strip("-")
            entry.path = self.user_dir / f"settuings-{safe or 'app'}.desktop"
            idx = 1
            while entry.path.exists():
                entry.path = self.user_dir / f"settuings-{safe or 'app'}-{idx}.desktop"
                idx += 1

        self.user_dir.mkdir(parents=True, exist_ok=True)
        _write_file(entry, entry.path)
        entry.user_base_dir = self.user_dir
        logger.info("ShortcutManager.create: %s", entry.path)
        return entry.path

    def delete(self, path: Path) -> bool:
        """Delete a user-owned .desktop file. Refuses to delete system files."""
        try:
            path.relative_to(self.user_dir)
        except ValueError:
            logger.warning("ShortcutManager.delete: refused — not user-owned: %s", path)
            return False

        if not path.exists():
            return False
        path.unlink()
        logger.info("ShortcutManager.delete: removed %s", path)
        return True

    def _scan(self, directory: Path) -> list[DesktopEntry]:
        if not directory.is_dir():
            return []
        entries: list[DesktopEntry] = []
        for path in sorted(directory.glob("*.desktop")):
            try:
                entry = self.read(path)
                if entry.entry_type == "Application":
                    entries.append(entry)
            except Exception as exc:
                logger.debug("_scan: skipping %s: %s", path.name, exc)
        return entries


def _make_parser() -> configparser.RawConfigParser:
    p = configparser.RawConfigParser(interpolation=None)
    p.optionxform = str
    return p


def _to_bool(val: str) -> bool:
    return val.strip().lower() in ("true", "1", "yes")


def _strip_echoed_key(field_name: str, value: str) -> str:
    key = _FIELD_TO_KEY.get(field_name)
    if not key or not value:
        return value
    pattern = re.compile(rf"^\s*{re.escape(key)}\s*=\s*", re.IGNORECASE)
    return pattern.sub("", value, count=1)


def _write_file(entry: DesktopEntry, dest: Path) -> None:
    name = _strip_echoed_key("name", entry.name)
    exec_cmd = _strip_echoed_key("exec_cmd", entry.exec_cmd)
    icon = _strip_echoed_key("icon", entry.icon)
    comment = _strip_echoed_key("comment", entry.comment)
    categories = _strip_echoed_key("categories", entry.categories)

    parser = _make_parser()
    parser[_SECTION] = {}
    sec = parser[_SECTION]
    sec["Type"] = entry.entry_type or "Application"
    sec["Name"] = name
    if exec_cmd:
        sec["Exec"] = exec_cmd
    if icon:
        sec["Icon"] = icon
    if comment:
        sec["Comment"] = comment
    if categories:
        sec["Categories"] = categories
    sec["Terminal"] = "true" if entry.terminal else "false"
    sec["NoDisplay"] = "true" if entry.no_display else "false"

    tmp = dest.with_suffix(".tmp")
    with tmp.open("w", encoding="utf-8") as fh:
        parser.write(fh, space_around_delimiters=False)
    tmp.replace(dest)
