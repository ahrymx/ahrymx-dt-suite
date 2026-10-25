"""The names podman is given, derived from the names you typed.

Three separate sanitisings, which is not redundancy: a workspace *directory* on
the host may hold capitals, an OCI image tag may not, and a container name is
built from both. The bash devpods did all three with its own `sed` call and the
three differed; they are one place now, and `tests/test_naming.py` pins the
example the old suite pinned -- `ENV-A` + `my project` -> `devpod-env-a-my_project`.

And three readings back the other way, because a page that shows you what is
running has to say *whose* it is. `is_image_of` and `env_of_container` answer
that from a reference and from a container name; `is_devpods_container` answers
only "ours", for the case where nothing else can. None of the three is a
parser: each is handed the names it is choosing between, since a sanitised
name has thrown away what it would need to be inverted.
"""

from __future__ import annotations

import re
from collections.abc import Iterable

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


#: What podman prefixes an image it built here with. `podman build -t
#: devpod-env-a:latest` stores the image as `localhost/devpod-env-a:latest`,
#: so a reference read back off `podman images` or `podman ps` is never
#: string-equal to the name devpods asked for. Both fixtures in
#: `tests/fixtures/` carry the prefix, because podman put it there.
LOCAL_PREFIX = "localhost/"


def is_image_of(reference: str, dev_env: str) -> bool:
    """Whether `reference` is the image `dev_env` builds to.

    Two spellings and no more. A bare `devpod-env-a:latest` is what devpods
    asked for; `localhost/devpod-env-a:latest` is what podman stored. A
    `myregistry.io/devpod-env-a:latest` is somebody else's image that happens
    to share a name, so it is not this environment's and this says no -- which
    is why the prefix is compared rather than stripped.
    """
    want = image_name(dev_env)
    return reference == want or reference == f"{LOCAL_PREFIX}{want}"


def env_of_container(name: str, candidates: Iterable[str]) -> str:
    """Which of `candidates` a container called `name` runs for, or `""`.

    The inverse of `container_name`, and it has to be handed the candidates
    because it is not invertible on its own: `env_tag` and `workspace_dirname`
    both flatten to the same characters, so `devpod-a-b-c` is environment `a`
    holding workspace `b-c` and environment `a-b` holding workspace `c`, and
    the string cannot say which. **The longest matching environment wins**,
    which is a tie-break and not an answer -- the caller asks the image id
    first, and only falls back here for a container whose image has been
    rebuilt out from under it.
    """
    best = ""
    for candidate in candidates:
        if name.startswith(f"{IMAGE_PREFIX}-{env_tag(candidate)}-") and len(
            candidate
        ) > len(best):
            best = candidate
    return best


def is_devpods_container(name: str) -> bool:
    """Whether devpods named this container.

    The last resort when an image id matches nothing, which is the ordinary
    state of a container whose environment has been rebuilt since it started:
    the id it runs on is no longer the one its tag points at, so no environment
    claims it. Without this it would vanish from the page while still running,
    and the one control that would deal with it -- Stop -- would be unreachable.
    """
    return name.startswith(f"{IMAGE_PREFIX}-")
