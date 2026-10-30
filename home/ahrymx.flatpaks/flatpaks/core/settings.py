"""flatpaks' own answers: the drawer, the theme, and where you were last time.

Copied in shape from `home/ahrymx.devpods/devpods/core/settings.py`: one file
(`~/.config/flatpaks/settings.toml`), one reader, one writer. `SETTINGS_PATH`
is module-level so a test can point it at `tmp_path`, and reading never creates
it. A machine that has never changed a setting has no file, which is the state
the defaults are for.
"""

from __future__ import annotations

import os
from pathlib import Path

import tomli_w
import tomllib
from pydantic import BaseModel, Field

from flatpaks.core.models import Outcome


def _default_path() -> Path:
    base = os.environ.get("XDG_CONFIG_HOME") or str(Path.home() / ".config")
    return Path(base) / "flatpaks" / "settings.toml"


#: Tests point this at a tmp_path.
SETTINGS_PATH = _default_path()


class Settings(BaseModel):
    #: The `InstalledApp.key` the Apps page last showed.
    last_app: str = ""
    theme: str = ""
    #: Whether the menu column opens as a drawer of icons. Written only when the
    #: chevron is worked, never on a first draw.
    sidebar_collapsed: bool = Field(default=False)


def read_settings() -> Settings:
    """What is stored, or the defaults. Never writes, never creates."""
    try:
        data = tomllib.loads(SETTINGS_PATH.read_text(encoding="utf-8"))
    except (OSError, tomllib.TOMLDecodeError):
        return Settings()
    try:
        return Settings.model_validate(data)
    except ValueError:
        return Settings()


def update_settings(**changes: object) -> Outcome:
    """Merge `changes` into the stored settings.

    Re-reads first rather than writing a value it has been holding, so two views
    that each change one field do not undo each other.
    """
    current = read_settings().model_dump()
    current.update({k: v for k, v in changes.items() if v is not None})
    try:
        settings = Settings.model_validate(current)
    except ValueError as error:
        return Outcome(ok=False, message="setting refused", detail=str(error))
    try:
        SETTINGS_PATH.parent.mkdir(parents=True, exist_ok=True)
        SETTINGS_PATH.write_text(tomli_w.dumps(settings.model_dump()), encoding="utf-8")
    except (OSError, TypeError, ValueError) as error:
        return Outcome(ok=False, message="could not save settings", detail=str(error))
    return Outcome(ok=True, message="saved")
