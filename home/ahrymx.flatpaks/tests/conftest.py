"""Shared fixtures, and the nets the whole suite stands on.

Three things a test run must never touch, each replaced for every test:

* **The real flatpak.** `no_real_flatpak` replaces `subprocess.run` and
  `subprocess.Popen` inside `services/flatpak.py` with a refusal. A test that
  reached them without a fake would otherwise run `flatpak update` on the
  developer's machine. Tests of the plumbing itself patch them again, and a
  later patch wins.
* **The real override files.** `isolated_flatpak_dirs` points
  `FLATPAK_USER_DIR`, `FLATPAK_SYSTEM_DIR` and `XDG_STATE_HOME` at `tmp_path`,
  so a Save in a test writes there and not to `~/.local/share/flatpak`.
* **The real settings file**, for the same reason devpods' conftest gives.
"""

from __future__ import annotations

from pathlib import Path

import pytest

import flatpaks.core.settings as settings_module


class RealFlatpakReached(AssertionError):
    pass


@pytest.fixture(autouse=True)
def no_real_flatpak(monkeypatch):
    """Refuse every subprocess the flatpak service would start. Autouse."""

    def refuse(*args, **kwargs):
        raise RealFlatpakReached(f"a test reached the real flatpak: {args[0] if args else kwargs}")

    monkeypatch.setattr("flatpaks.services.flatpak.subprocess.run", refuse)
    monkeypatch.setattr("flatpaks.services.flatpak.subprocess.Popen", refuse)


@pytest.fixture(autouse=True)
def isolated_flatpak_dirs(tmp_path, monkeypatch) -> dict[str, Path]:
    """Every flatpak directory this package reads or writes, under tmp_path. Autouse."""
    dirs = {
        "user": tmp_path / "user-flatpak",
        "system": tmp_path / "system-flatpak",
        "state": tmp_path / "state",
    }
    monkeypatch.setenv("FLATPAK_USER_DIR", str(dirs["user"]))
    monkeypatch.setenv("FLATPAK_SYSTEM_DIR", str(dirs["system"]))
    monkeypatch.setenv("XDG_STATE_HOME", str(dirs["state"]))
    return dirs


@pytest.fixture(autouse=True)
def isolated_settings(tmp_path, monkeypatch):
    """Point the settings file at tmp_path. Autouse."""
    path = tmp_path / "settings" / "settings.toml"
    monkeypatch.setattr(settings_module, "SETTINGS_PATH", path)
    return path


@pytest.fixture
def user_overrides(isolated_flatpak_dirs) -> Path:
    """The user overrides directory, created."""
    path = isolated_flatpak_dirs["user"] / "overrides"
    path.mkdir(parents=True, exist_ok=True)
    return path


@pytest.fixture
def system_overrides(isolated_flatpak_dirs) -> Path:
    """The system overrides directory, created."""
    path = isolated_flatpak_dirs["system"] / "overrides"
    path.mkdir(parents=True, exist_ok=True)
    return path


@pytest.fixture
def backups(isolated_flatpak_dirs) -> Path:
    return isolated_flatpak_dirs["state"] / "flatpaks" / "backups"


@pytest.fixture
def make_app():
    """A `FlatpaksApp` with a canned flatpak in place before any page exists.

    `responses` and `available` go to `CannedFlatpak`; the fake is on the app
    as `app.flatpak`, so a test reads `app.flatpak.calls` and `.streamed`.
    """
    from fake_flatpak import CannedFlatpak

    from flatpaks.ui.app import FlatpaksApp

    def build(initial: str = "apps", **fake_args):
        app = FlatpaksApp(initial_category=initial)
        app.flatpak = CannedFlatpak(**fake_args)
        return app

    return build
