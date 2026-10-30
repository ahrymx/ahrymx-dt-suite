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
#: The container home, when an environment keeps one. Beside `workspaces/`
#: and named for what it is from the host: the files are yours, on your disk,
#: in the directory the recipe is in.
HOME_DIR = "home"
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


def home_dir(env_dir: Path) -> Path:
    """The container home for one environment, whether or not it exists.

    Takes the environment directory rather than `(root, name)` like
    `workspaces_dir` above: every caller of this one already holds an
    `Environment`, and the pure mount builder in `core/plan.py` is handed a
    directory because it is not allowed to know what the root is.
    """
    return env_dir / HOME_DIR


def containerfile_in(env_dir: Path) -> Path | None:
    """The build recipe in `env_dir`, by the two names podman accepts."""
    for name in CONTAINERFILE_NAMES:
        candidate = env_dir / name
        if candidate.is_file():
            return candidate
    return None


#: The agent's drop, inside the agent environment's own directory beside its
#: `workspaces/` and `home/`. See `drop_root`.
DROP_DIR_NAME = "out"


def drop_root(env_dir: Path) -> Path:
    """The drop: where a session writes, and the only place devpods reads it.

    Takes the environment directory, as `home_dir` does, because the drop is
    one more thing the agent environment keeps beside its recipe. It sits
    *inside* the containers root, which is mounted read-only into a session at
    `/envs`; the writable `/out` mount is a second, narrower mount of this one
    directory, and its relabel reaches nothing but the drop -- no workspace is
    under it.
    """
    return env_dir / DROP_DIR_NAME
