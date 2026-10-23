"""The names podman is given, derived from the names you typed.

Three separate sanitisings, which is not redundancy: a workspace *directory* on
the host may hold capitals, an OCI image tag may not, and a container name is
built from both. The bash devpods did all three with its own `sed` call and the
three differed; they are one place now, and `tests/test_naming.py` pins the
example the old suite pinned -- `ENV-A` + `my project` -> `devpod-env-a-my_project`.
"""

from __future__ import annotations

import re

#: What a host directory name may hold. Capitals survive: it is the user's
#: directory and they named it.
_DIR_SAFE = re.compile(r"[^a-zA-Z0-9_.-]")

#: What an OCI reference may hold. Capitals do not survive -- podman refuses a
#: tag containing them, which is why this is a second expression and not the
#: first one reused.
_REF_SAFE = re.compile(r"[^a-z0-9_.-]")

IMAGE_PREFIX = "devpod"


def workspace_dirname(name: str) -> str:
    """The directory a workspace called `name` gets on the host."""
    return _DIR_SAFE.sub("_", name.strip())


def env_tag(dev_env: str) -> str:
    """An environment name as it appears inside an image reference."""
    return _REF_SAFE.sub("_", dev_env.strip().lower())


def image_name(dev_env: str) -> str:
    """The image an environment builds to."""
    return f"{IMAGE_PREFIX}-{env_tag(dev_env)}:latest"


def container_name(dev_env: str, workspace: str) -> str:
    """The container a workspace runs as.

    Built from the sanitised *directory* name rather than from what was typed,
    so the container of `my project` and the container of `my_project` are the
    same one -- they share a directory, and two containers bind-mounting one
    workspace is the thing this naming exists to prevent.
    """
    project = _REF_SAFE.sub("_", workspace_dirname(workspace).lower())
    return f"{IMAGE_PREFIX}-{env_tag(dev_env)}-{project}"
