"""Unit tests for MimeManager and PortalManager."""

from __future__ import annotations

from pathlib import Path
from unittest.mock import MagicMock

from settuings.services.xdg_mime import MimeManager, PortalManager


def test_mime_manager_roles():
    mgr = MimeManager(application_dirs=[])
    roles = mgr.roles()
    assert "browser" in roles
    assert "terminal" in roles
    assert "file-manager" in roles
    assert "text-editor" in roles
    assert mgr.role_label("browser") == "Web Browser"
    assert mgr.mime_for_role("browser") == "x-scheme-handler/http"


def test_mime_manager_scan_apps(tmp_path: Path):
    app_dir = tmp_path / "applications"
    app_dir.mkdir()

    # Browser desktop entry
    (app_dir / "firefox.desktop").write_text(
        """[Desktop Entry]
Type=Application
Name=Firefox Web Browser
Exec=firefox %u
MimeType=text/html;x-scheme-handler/http;x-scheme-handler/https;
""",
        encoding="utf-8",
    )

    # Terminal emulator desktop entry
    (app_dir / "alacritty.desktop").write_text(
        """[Desktop Entry]
Type=Application
Name=Alacritty
Exec=alacritty
Categories=System;TerminalEmulator;
""",
        encoding="utf-8",
    )

    mgr = MimeManager(application_dirs=[app_dir])

    # Test browser apps
    browser_apps = mgr.list_apps_for("browser")
    assert len(browser_apps) == 1
    assert browser_apps[0].name == "Firefox Web Browser"
    assert browser_apps[0].desktop_file == "firefox.desktop"

    # Test terminal apps
    terminal_apps = mgr.list_apps_for("terminal")
    assert len(terminal_apps) == 1
    assert terminal_apps[0].name == "Alacritty"
    assert terminal_apps[0].desktop_file == "alacritty.desktop"


def test_mime_manager_get_and_set(monkeypatch):
    mgr = MimeManager(application_dirs=[])

    # Mock subprocess.run for xdg-mime
    mock_run = MagicMock()
    mock_run.return_value.returncode = 0
    mock_run.return_value.stdout = "firefox.desktop\n"
    monkeypatch.setattr("subprocess.run", mock_run)
    monkeypatch.setattr("shutil.which", lambda cmd: "/usr/bin/xdg-mime")

    default_browser = mgr.get_default("browser")
    assert default_browser == "firefox.desktop"

    ok = mgr.set_default("browser", "chromium.desktop")
    assert ok is True
    mock_run.assert_called_with(
        ["xdg-mime", "default", "chromium.desktop", "x-scheme-handler/http"],
        capture_output=True,
        text=True,
        timeout=2.0,
    )


def test_portal_manager(tmp_path: Path):
    conf_path = tmp_path / "sway-portals.conf"
    pm = PortalManager(portals_conf_path=conf_path)

    assert not conf_path.exists()
    status = pm.check_prerequisites()
    assert status["portals_conf"] is False

    pm.create_portals_conf()
    assert conf_path.exists()
    assert "default=gtk" in conf_path.read_text()
