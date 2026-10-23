"""Every data model devpods holds, in one file.

Pydantic rather than dataclasses, for the reason settuings states: these cross
the boundary between a `podman --format json` document and a widget, and the
validation is what stops a renamed JSON field becoming a blank cell three views
away. The exceptions are the navigation records in `devpods/ui/navigation.py`,
which describe the menu rather than the machine and are frozen dataclasses.

`Outcome` is the shape of every answer to a button press. A result object rather
than an exception because each of these is something the user asked for by
pressing a button, and the answer belongs on the page next to the button.
"""

from __future__ import annotations

from datetime import datetime
from pathlib import Path
from typing import Literal

from pydantic import BaseModel, Field

DEFAULT_BASE_IMAGE = "debian:trixie-slim"

#: The host directories whose contents let an AI assistant inside the container
#: reuse the sign-in it already has. Mounted `:z` rather than `:Z` so several
#: containers can read them at once.
CREDENTIAL_DIRS = (".claude", ".gemini")


class Outcome(BaseModel):
    """What happened when the user pressed something."""

    ok: bool
    message: str
    detail: str | None = None


class Mount(BaseModel):
    """One bind mount, as answers rather than as a `-v` string.

    The bash devpods stored these as raw `-v src:dst:opts` argv pairs, which is
    why nothing could show you, change one half of, or validate a mount. Three
    fields instead, and `spec` is the only place the colons are spelled.
    """

    source: str
    target: str
    options: str = "z"
    label: str = ""
    # What `source` and `target` mean on this machine, once `~`, `$HOME` and
    # `$CONTAINER_USERNAME` have been substituted. Empty means "the same as
    # written".
    #
    # Kept BESIDE the written form rather than replacing it, which is what
    # makes a spec read and written back a round trip. Expanding in place would
    # mean the Mounts page saving `/home/you/.ssh` over the `$HOME/.ssh` the
    # person wrote -- a file that then means the wrong thing on any other
    # machine, and whose own shipped example documents the form it just lost.
    resolved_source: str = ""
    resolved_target: str = ""
    # Set when the source or target still holds something devpods refuses to
    # expand -- a `$VAR` it does not know, a command substitution. The mount is
    # kept so the Mounts page can show it and say why, and is left out of every
    # launch: `podman run -v '$FOO/x:/x'` does not fail, it creates a host
    # directory called `$FOO` and mounts that, so the person lands in an empty
    # /workspace-adjacent mount and their files appear to be missing.
    unusable: bool = False
    reason: str = ""

    @property
    def host_path(self) -> str:
        """The source as this machine sees it."""
        return self.resolved_source or self.source

    @property
    def container_path(self) -> str:
        """The target as the container sees it."""
        return self.resolved_target or self.target

    @property
    def spec(self) -> str:
        """What reaches podman. Resolved: podman expands nothing."""
        if not self.options:
            return f"{self.host_path}:{self.container_path}"
        return f"{self.host_path}:{self.container_path}:{self.options}"

    @property
    def written_spec(self) -> str:
        """What the file holds, for showing beside the file's name."""
        if not self.options:
            return f"{self.source}:{self.target}"
        return f"{self.source}:{self.target}:{self.options}"

    @property
    def read_only(self) -> bool:
        return "ro" in self.options.split(",")


class EnvironmentSpec(BaseModel):
    """An environment's `devpods.toml`: everything it is, as answers.

    Both the run (`container_user`, `auto_mount_credentials`, `mounts`) and the
    build (`base`, `tools`, `apt_packages`) are derived from this one record --
    which is what makes the generated Containerfile block re-renderable rather
    than editable.
    """

    container_user: str = ""
    auto_mount_credentials: bool = True
    base: str = DEFAULT_BASE_IMAGE
    tools: list[str] = Field(default_factory=list)
    apt_packages: list[str] = Field(default_factory=list)
    mounts: list[Mount] = Field(default_factory=list)


class Environment(BaseModel):
    """One directory under the root that holds a build recipe."""

    name: str
    path: Path
    containerfile: Path | None = None
    spec: EnvironmentSpec = Field(default_factory=EnvironmentSpec)
    has_toml: bool = False
    has_legacy_conf: bool = False
    workspaces: list[str] = Field(default_factory=list)

    @property
    def recipe_name(self) -> str:
        return self.containerfile.name if self.containerfile else "—"


class LaunchPlan(BaseModel):
    """The argv that replaces this process, and enough to describe it first.

    Carried out of the TUI by `App.exit()` and exec'd by `cli.main` once Textual
    has put the terminal back. Building one creates nothing on disk: a plan that
    made the workspace directory as a side effect is how the bash `--dry-run`
    came to need a test proving it did not.
    """

    kind: Literal["run", "exec"]
    argv: list[str]
    dev_env: str
    workspace: str
    workspace_path: Path
    image: str
    container: str
    mounts: list[Mount] = Field(default_factory=list)

    @property
    def shell_line(self) -> str:
        """The plan as you would have typed it. Display only -- never re-parsed."""
        import shlex

        return shlex.join(self.argv)


class EngineState(BaseModel):
    """Whether podman is here, and what it says it is."""

    available: bool = False
    version: str = ""
    rootless: bool = False
    unavailable_reason: str | None = None


class LocalImage(BaseModel):
    id: str
    repository: str = ""
    tag: str = ""
    size: int = 0
    created: datetime | None = None
    dangling: bool = False
    used_by: list[str] = Field(default_factory=list)

    @property
    def reference(self) -> str:
        if self.dangling or not self.repository:
            return "<none>:<none>"
        return f"{self.repository}:{self.tag or 'latest'}"


class ContainerInfo(BaseModel):
    id: str
    name: str
    image: str = ""
    image_id: str = ""
    running: bool = False
    status: str = ""


class DiskUsage(BaseModel):
    """One row of `podman system df`."""

    kind: str
    total: int = 0
    active: int = 0
    size: int = 0
    reclaimable: int = 0


class RegistryHit(BaseModel):
    """One row of `podman search`."""

    name: str
    description: str = ""
    stars: int = 0
    official: bool = False


class Freshness(BaseModel):
    """Whether an environment's base image has moved on without it."""

    dev_env: str
    base: str
    state: Literal["current", "behind", "unknown"] = "unknown"
    local_digest: str = ""
    remote_digest: str = ""
    reason: str | None = None


class StaleContainer(BaseModel):
    """A container running on an image id its tag no longer points at.

    The run uses `--rm`, so a stopped container does not survive to be recreated:
    the only thing to do with one of these is stop it, after which the next
    launch is on the new image. The view says that rather than offering a
    "recreate" that would recreate nothing.
    """

    container: ContainerInfo
    dev_env: str
    running_image_id: str
    current_image_id: str
