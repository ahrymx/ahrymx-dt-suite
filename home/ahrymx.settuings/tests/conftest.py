"""Test fixtures for settuings test suite."""

from __future__ import annotations

from pathlib import Path

import pytest

import settuings.core.settings_file as settings_module


@pytest.fixture(autouse=True)
def isolated_settings(tmp_path, monkeypatch) -> Path:
    """Point the settings file at tmp_path so tests never touch ~/.config/settuings/settings.json."""
    path = tmp_path / "settings" / "settings.json"
    monkeypatch.setattr(settings_module, "SETTINGS_PATH", path)
    return path
