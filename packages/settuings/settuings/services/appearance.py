"""Appearance service managing themes, dark mode, cursor, and fonts.

Features adapted from SwayDesk:
- On-disk theme discovery (/usr/share/themes, ~/.local/share/themes, Flatpak dirs)
- On-disk icon theme discovery (/usr/share/icons, ~/.local/share/icons)
- Dual-layer persistence: ~/.config/gtk-3.0/settings.ini & gtk-4.0/settings.ini
- Live sync via gsettings (org.gnome.desktop.interface) for Wayland & Flatpak apps
"""

from __future__ import annotations

import configparser
import json
import logging
import shutil
import subprocess
from pathlib import Path

from settuings.core.models import AppearanceState

logger = logging.getLogger(__name__)

_GTK3_SETTINGS = Path("~/.config/gtk-3.0/settings.ini").expanduser()
_GTK4_SETTINGS = Path("~/.config/gtk-4.0/settings.ini").expanduser()
_GTK_SECTION = "Settings"
_APP_SETTINGS_JSON = Path("~/.config/settuings/settings.json").expanduser()

_THEME_DIRS = [
    Path("/usr/share/themes"),
    Path("~/.local/share/themes").expanduser(),
    Path("~/.themes").expanduser(),
    Path("/run/host/usr/share/themes"),
    Path("/var/lib/flatpak/exports/share/themes"),
    Path("~/.local/share/flatpak/exports/share/themes").expanduser(),
]

_ICON_DIRS = [
    Path("/usr/share/icons"),
    Path("~/.local/share/icons").expanduser(),
    Path("~/.icons").expanduser(),
    Path("/run/host/usr/share/icons"),
]


class AppearanceService:
    """Manages visual preferences, GTK themes, and fonts with filesystem discovery."""

    def __init__(self):
        self._has_gsettings = shutil.which("gsettings") is not None
        self._state = AppearanceState(
            dark_mode=True,
            gtk_theme="Adwaita-dark",
            icon_theme="Papirus-Dark",
            cursor_theme="Adwaita",
            cursor_size=24,
            font_name="JetBrains Mono",
            font_size=11.0,
        )
        self._load_from_disk_or_gsettings()

    def _load_from_disk_or_gsettings(self) -> None:
        """Read current GTK settings from settings.ini or gsettings."""
        # Try GTK4 first, then GTK3
        for path in (_GTK4_SETTINGS, _GTK3_SETTINGS):
            if path.exists():
                try:
                    parser = configparser.ConfigParser()
                    parser.read(path, encoding="utf-8")
                    if _GTK_SECTION in parser:
                        sec = parser[_GTK_SECTION]
                        if "gtk-theme-name" in sec:
                            self._state.gtk_theme = sec["gtk-theme-name"]
                        if "gtk-icon-theme-name" in sec:
                            self._state.icon_theme = sec["gtk-icon-theme-name"]
                        if "gtk-cursor-theme-name" in sec:
                            self._state.cursor_theme = sec["gtk-cursor-theme-name"]
                        if "gtk-cursor-theme-size" in sec:
                            self._state.cursor_size = int(sec["gtk-cursor-theme-size"])
                        if "gtk-font-name" in sec:
                            font_val = sec["gtk-font-name"]
                            parts = font_val.rsplit(" ", 1)
                            if len(parts) == 2 and parts[1].replace(".", "").isdigit():
                                self._state.font_name = parts[0]
                                self._state.font_size = float(parts[1])
                            else:
                                self._state.font_name = font_val
                        break
                except Exception as e:
                    logger.debug("Failed reading GTK ini %s: %s", path, e)

        # Check gsettings for color scheme
        if self._has_gsettings:
            try:
                res = subprocess.run(
                    ["gsettings", "get", "org.gnome.desktop.interface", "color-scheme"],
                    capture_output=True,
                    text=True,
                    timeout=1.0,
                )
                val = res.stdout.strip().strip("'\"")
                if val:
                    self._state.dark_mode = "dark" in val
            except Exception:
                pass

        # Load persisted TUI theme if saved
        if _APP_SETTINGS_JSON.exists():
            try:
                data = json.loads(_APP_SETTINGS_JSON.read_text(encoding="utf-8"))
                if "tui_theme" in data and isinstance(data["tui_theme"], str):
                    self._state.tui_theme = data["tui_theme"]
            except Exception as e:
                logger.debug("Failed reading settings.json for tui_theme: %s", e)

    def get_state(self) -> AppearanceState:
        return self._state

    def get_available_themes(self) -> list[str]:
        """Scan system directories for installed GTK themes."""
        builtin = ["Adwaita", "Adwaita-dark", "HighContrast"]
        installed: set[str] = set()
        for base in _THEME_DIRS:
            if not base.is_dir():
                continue
            try:
                for d in base.iterdir():
                    if d.is_dir() and ((d / "gtk-3.0").is_dir() or (d / "gtk-4.0").is_dir()):
                        installed.add(d.name)
            except Exception:
                continue

        result = [t for t in builtin if t not in installed] + sorted(installed)
        return result or ["Adwaita-dark", "Adwaita"]

    def get_available_icon_themes(self) -> list[str]:
        """Scan system directories for installed icon themes."""
        icons: set[str] = set()
        for base in _ICON_DIRS:
            if not base.is_dir():
                continue
            try:
                for d in base.iterdir():
                    if d.is_dir() and (d / "index.theme").is_file():
                        # Exclude cursor-only themes
                        try:
                            content = (d / "index.theme").read_text(encoding="utf-8")
                            if "Directories=" in content:
                                icons.add(d.name)
                        except Exception:
                            icons.add(d.name)
            except Exception:
                continue
        return sorted(icons) or ["Adwaita", "Papirus-Dark", "hicolor"]

    def get_available_cursor_themes(self) -> list[str]:
        """Scan system directories for installed cursor themes."""
        cursors: set[str] = set()
        for base in _ICON_DIRS:
            if not base.is_dir():
                continue
            try:
                for d in base.iterdir():
                    if d.is_dir() and (d / "cursors").is_dir():
                        cursors.add(d.name)
            except Exception:
                continue
        return sorted(cursors) or ["Adwaita", "default"]

    def _write_ini_files(self) -> None:
        """Persist settings to ~/.config/gtk-3.0/settings.ini & gtk-4.0/settings.ini."""
        for path in (_GTK3_SETTINGS, _GTK4_SETTINGS):
            try:
                path.parent.mkdir(parents=True, exist_ok=True)
                parser = configparser.ConfigParser()
                if path.exists():
                    parser.read(path, encoding="utf-8")
                if _GTK_SECTION not in parser:
                    parser[_GTK_SECTION] = {}

                sec = parser[_GTK_SECTION]
                sec["gtk-theme-name"] = self._state.gtk_theme
                sec["gtk-icon-theme-name"] = self._state.icon_theme
                sec["gtk-cursor-theme-name"] = self._state.cursor_theme
                sec["gtk-cursor-theme-size"] = str(self._state.cursor_size)
                sec["gtk-font-name"] = f"{self._state.font_name} {self._state.font_size:.0f}"

                with path.open("w", encoding="utf-8") as f:
                    parser.write(f)
            except Exception as e:
                logger.debug("Failed writing GTK settings to %s: %s", path, e)

    def set_dark_mode(self, dark: bool) -> None:
        self._state.dark_mode = dark
        if dark and not self._state.gtk_theme.endswith("-dark"):
            # If standard adwaita, switch to dark variant
            if self._state.gtk_theme == "Adwaita":
                self._state.gtk_theme = "Adwaita-dark"
        elif not dark and self._state.gtk_theme == "Adwaita-dark":
            self._state.gtk_theme = "Adwaita"

        self._write_ini_files()
        if self._has_gsettings:
            scheme = "'prefer-dark'" if dark else "'prefer-light'"
            try:
                subprocess.run(
                    ["gsettings", "set", "org.gnome.desktop.interface", "color-scheme", scheme],
                    check=False,
                    timeout=1.0,
                )
            except Exception as e:
                logger.debug("gsettings set color-scheme error: %s", e)

    def set_tui_theme(self, theme: str) -> None:
        self._state.tui_theme = theme
        try:
            _APP_SETTINGS_JSON.parent.mkdir(parents=True, exist_ok=True)
            existing: dict[str, object] = {}
            if _APP_SETTINGS_JSON.exists():
                try:
                    existing = json.loads(_APP_SETTINGS_JSON.read_text(encoding="utf-8"))
                except Exception:
                    existing = {}
            existing["tui_theme"] = theme
            _APP_SETTINGS_JSON.write_text(json.dumps(existing, indent=2), encoding="utf-8")
        except Exception as e:
            logger.debug("Failed saving tui_theme to settings.json: %s", e)

    def set_gtk_theme(self, theme: str) -> None:
        self._state.gtk_theme = theme
        self._write_ini_files()
        if self._has_gsettings:
            try:
                subprocess.run(
                    ["gsettings", "set", "org.gnome.desktop.interface", "gtk-theme", f"'{theme}'"],
                    check=False,
                    timeout=1.0,
                )
            except Exception as e:
                logger.debug("gsettings set gtk-theme error: %s", e)

    def set_icon_theme(self, theme: str) -> None:
        self._state.icon_theme = theme
        self._write_ini_files()
        if self._has_gsettings:
            try:
                subprocess.run(
                    ["gsettings", "set", "org.gnome.desktop.interface", "icon-theme", f"'{theme}'"],
                    check=False,
                    timeout=1.0,
                )
            except Exception as e:
                logger.debug("gsettings set icon-theme error: %s", e)

    def set_cursor_theme(self, theme: str) -> None:
        self._state.cursor_theme = theme
        self._write_ini_files()
        if self._has_gsettings:
            try:
                subprocess.run(
                    [
                        "gsettings",
                        "set",
                        "org.gnome.desktop.interface",
                        "cursor-theme",
                        f"'{theme}'",
                    ],
                    check=False,
                    timeout=1.0,
                )
            except Exception as e:
                logger.debug("gsettings set cursor-theme error: %s", e)

    def set_cursor_size(self, size: int) -> None:
        self._state.cursor_size = max(16, min(64, size))
        self._write_ini_files()
        if self._has_gsettings:
            try:
                subprocess.run(
                    ["gsettings", "set", "org.gnome.desktop.interface", "cursor-size", str(size)],
                    check=False,
                    timeout=1.0,
                )
            except Exception as e:
                logger.debug("gsettings set cursor-size error: %s", e)

    def set_font_size(self, size: float) -> None:
        self._state.font_size = max(8.0, min(24.0, size))
        self._write_ini_files()
        if self._has_gsettings:
            try:
                subprocess.run(
                    [
                        "gsettings",
                        "set",
                        "org.gnome.desktop.interface",
                        "font-name",
                        f"'{self._state.font_name} {self._state.font_size:.0f}'",
                    ],
                    check=False,
                    timeout=1.0,
                )
            except Exception as e:
                logger.debug("gsettings set font-name error: %s", e)
