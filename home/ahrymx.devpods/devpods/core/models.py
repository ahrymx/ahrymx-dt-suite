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
    build (`base`, `apt_packages`) are derived from this one record --
    which is what makes the generated Containerfile block re-renderable rather
    than editable.
    """

    container_user: str = ""
    auto_mount_credentials: bool = True
    aliases: bool = True
    claude_accounts: list[str] = Field(default_factory=list)
    base: str = DEFAULT_BASE_IMAGE
    # No `tools`. Named sets were a second way to ask for packages beside this
    # list, and the two of them on one card read as two different questions --
    # a file that still has the key is expanded into this list when it is read
    # (`config.RETIRED_TOOL_SETS`), so nothing an image already has is lost.
    apt_packages: list[str] = Field(default_factory=list)
    mounts: list[Mount] = Field(default_factory=list)
    # Whether `<env>/home/` is mounted as the container home, so what the
    # container writes there outlives it -- every launch is `--rm`. A run
    # answer like the two above it and not a build one: nothing in the
    # generated block changes, which is why turning it on does not mean a
    # rebuild. Off by default, because mounting a home over the one the
    # image made hides the shell config the image put there, and an
    # environment that has never been seeded would get a barer container
    # than it had before devpods learned this trick.
    persist_home: bool = False


class Environment(BaseModel):
    """One directory under the root that holds a build recipe."""

    name: str
    path: Path
    containerfile: Path | None = None
    spec: EnvironmentSpec = Field(default_factory=EnvironmentSpec)
    has_toml: bool = False
    has_legacy_conf: bool = False
    workspaces: list[str] = Field(default_factory=list)
    # Whether this is devpods' own environment -- the agent's. Set by discovery
    # as it reads the directory, never by this model: the answer lives in
    # `core/agent.py`, which imports this file, so asking it from here would be
    # a cycle. Everything that acts on an environment acts on this one too; the
    # flag exists so the lists can say whose it is.
    reserved: bool = False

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


class ContainerStats(BaseModel):
    """One row of `podman stats --no-stream`, as figures rather than as text.

    **Every field is optional, and `None` is not zero.** A development shell
    sitting at a prompt genuinely costs 0.0% of a CPU, and a `podman stats`
    that could not read a cgroup genuinely has nothing to say; a page that drew
    both as `0` would be reporting the second as the first. `format.or_dash`
    and `format.or_unknown` already draw that distinction, and this is the
    record that lets them.
    """

    id: str = ""
    name: str = ""
    cpu_percent: float | None = None
    mem_bytes: int | None = None
    mem_limit: int | None = None
    mem_percent: float | None = None
    net_in: int | None = None
    net_out: int | None = None
    block_in: int | None = None
    block_out: int | None = None
    pids: int | None = None


class RunningContainer(BaseModel):
    """A container of devpods' own, and what it is costing right now.

    Composed rather than flattened, for the reason the statistics page's
    predecessor composed its own row: `container` is what `podman ps` said, `stats` is what `podman stats`
    said, and they are two commands that can disagree about whether they can
    answer. `stats` is `None` when the second one could not, and
    `figures_reason` is why -- carried on the row rather than returned beside
    the list, so a read that produced rows never also produces a reason and the
    page can keep treating "there is a reason" and "there are no rows" as one
    case.

    `dev_env` is empty for a container devpods named but cannot attribute: a
    rebuild moves the tag, and a container that was already running keeps the
    image id the tag has left behind, so nothing claims it. It is still ours
    and still stoppable, which is the whole reason the field is allowed to be
    empty rather than the row being dropped.
    """

    container: ContainerInfo
    dev_env: str = ""
    stats: ContainerStats | None = None
    figures_reason: str = ""


class EnvironmentStats(BaseModel):
    """One environment, counted.

    `image_size` is `None` for an environment whose image is not built, which
    is not a size of zero: there is no image, so there is nothing to report.
    `built` says the same thing as a bool because a table cell and a total
    want it in different shapes.

    **No `has_recipe`.** It was here for one frame, to let the table say "no
    recipe" rather than "not built" for an environment whose Containerfile had
    gone. It can never be false: `DiscoveryService._read_environments` skips a
    directory with no recipe in it, so an environment without one is not an
    environment and never reaches this record. The field and the branch that
    read it are gone rather than kept as a state nothing can produce.
    """

    dev_env: str
    reserved: bool = False
    image: str = ""
    built: bool = False
    image_size: int | None = None
    workspaces: int = 0
    containers: int = 0
    running: int = 0


class VaultTotals(BaseModel):
    """The one line above the table, derived from the rows under it.

    A model with a constructor rather than a handful of sums in the view, so
    the summary can be read back by a test without a running application --
    and so the view cannot come to disagree with the table it sits over.

    `image_bytes` counts devpods' OWN environment images and nothing else. It
    is deliberately NOT what podman holds on disk: the base images every
    environment is built from, the layer cache and anything else on the machine
    are the Reclaim page's subject, and two pages printing two different
    figures under one word is how a reader concludes one of them is broken.
    """

    environments: int = 0
    built: int = 0
    image_bytes: int = 0
    workspaces: int = 0
    containers: int = 0
    running: int = 0

    @property
    def stopped(self) -> int:
        return max(0, self.containers - self.running)

    @classmethod
    def of(cls, rows: list[EnvironmentStats]) -> "VaultTotals":
        return cls(
            environments=len(rows),
            built=sum(1 for row in rows if row.built),
            image_bytes=sum(row.image_size or 0 for row in rows),
            workspaces=sum(row.workspaces for row in rows),
            containers=sum(row.containers for row in rows),
            running=sum(row.running for row in rows),
        )
