"""Where the environments live, and how that answer is reached.

Three sources, highest first: the `DEVPODS_ROOT` environment variable, the
remembered answer in `~/.config/devpods/settings.toml`, then
`~/Projects/containers`. The variable outranks the file so a one-off root can be
exported for one run without the TUI writing it down.
"""

from __future__ import annotations

import os
from pathlib import Path

DEFAULT_ROOT = "~/Projects/containers"

WORKSPACES_DIR = "workspaces"
CONTAINERFILE_NAMES = ("Containerfile", "Dockerfile")
CONFIG_NAME = "devpods.toml"
LEGACY_CONFIG_NAME = "devpods.conf"


def expand(path: str | Path) -> Path:
    """`~` and `$VAR` resolved, and nothing else.

    Not `resolve()`: a symlinked root is a legitimate way to put environments on
    another disk, and resolving it would make every path the TUI shows differ
    from the one the user typed.
    """
    return Path(os.path.expandvars(os.path.expanduser(str(path))))


def root_from_env() -> Path | None:
    """The root `DEVPODS_ROOT` asks for, if it asks for one."""
    raw = os.environ.get("DEVPODS_ROOT", "").strip()
    return expand(raw) if raw else None


def workspaces_dir(root: Path, dev_env: str) -> Path:
    return root / dev_env / WORKSPACES_DIR


def containerfile_in(env_dir: Path) -> Path | None:
    """The build recipe in `env_dir`, by the two names podman accepts."""
    for name in CONTAINERFILE_NAMES:
        candidate = env_dir / name
        if candidate.is_file():
            return candidate
    return None


#: devpods' own directory at runtime -- not an environment's, and not the
#: installer's --app-dir, which can be a system path the user running the app
#: cannot write to. `cli._crash_log_dir()` derives the same answer for the same
#: reason, and the generated launcher in install.sh derives it a third time.
DATA_DIR_NAME = "devpods"
AGENT_DIR_NAME = "agent"
DROP_DIR_NAME = "out"


def data_dir() -> Path:
    """`$XDG_DATA_HOME/devpods`, or `~/.local/share/devpods`."""
    base = os.environ.get("XDG_DATA_HOME") or str(Path.home() / ".local" / "share")
    return Path(base) / DATA_DIR_NAME


def agent_dir() -> Path:
    """Everything the agent environment needs that is not the environment."""
    return data_dir() / AGENT_DIR_NAME


def agent_out_dir() -> Path:
    """The drop: where a session writes, and the only place devpods reads it.

    **Outside the containers root**, which is the whole point. The root is
    mounted read-only so a session cannot reach past a recipe into the files
    beside it, which means the one writable path has to be somewhere else --
    and devpods already owns this directory at runtime.
    """
    return agent_dir() / DROP_DIR_NAME
