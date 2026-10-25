"""devpods' own answers, as opposed to any one environment's.

`~/.config/devpods/settings.toml`: the root to look in, and where you were last
time. One file, one reader, one writer -- `SETTINGS_PATH` is module-level so a
test can point it at `tmp_path`, and reading never creates it. A machine that
has never changed a setting has no file, which is the state the defaults are for.
"""

from __future__ import annotations

import os
from pathlib import Path

import tomli_w
import tomllib
from pydantic import BaseModel, Field

from devpods.core.models import Outcome
from devpods.core.paths import DEFAULT_ROOT, expand, root_from_env


def _default_path() -> Path:
    base = os.environ.get("XDG_CONFIG_HOME") or str(Path.home() / ".config")
    return Path(base) / "devpods" / "settings.toml"


#: Tests point this at a tmp_path.
SETTINGS_PATH = _default_path()


class Settings(BaseModel):
    root: str = DEFAULT_ROOT
    last_env: str = ""
    last_workspace: str = ""
    theme: str = ""
    recheck_on_open: bool = Field(default=True)
    #: Whether the menu column opens as a drawer of icons. Stored because a
    #: narrow terminal is a property of how someone works, not of one run --
    #: and written only when the chevron is worked, never on a first draw.
    sidebar_collapsed: bool = Field(default=False)
    agent_alias: str = Field(default="")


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


def resolve_root() -> Path:
    """Where to look for environments: the variable, then the file, then the default."""
    from_env = root_from_env()
    if from_env is not None:
        return from_env
    return expand(read_settings().root)
