"""The agent environment: what it is, what it is told, and what comes back.

devpods can build an environment from four screens of answers and hand one file
to `$EDITOR`. What it could not do is help you decide what belongs in a recipe.
This module is the pure half of that: the reserved environment's own spec and
recipe, the brief the session is started with, and the reader for whatever the
session wrote.

**It is an environment like any other.** Not an image devpods hides inside
itself: a directory under the containers root with a Containerfile and a
`devpods.toml`, created on demand, so Build, Reclaim and the Statistics page's
counting all act on it with no code that knows it is special. The only thing that marks it out is the name, which is why the name is
one literal here and is refused everywhere a person could type it.

**The container writes nothing devpods reads back as an answer.** The roots are
mounted read-only and the session's one writable path is the drop, so the
session can propose a recipe and cannot apply one: every write still goes
through `DiscoveryService`, which backs up, refuses a file whose markers are not
a single pair, and re-renders devpods' own block. `applied_recipe` is this
module's share of that -- it is deliberately thin, and the renderer it delegates
to is the only one.

Pure in the sense `core/containerfile.py` is: no subprocess, no writes, no
environment reads. The argv for the session lives in `core/plan.py` with every
other argv devpods runs; the acts live in `services/agent.py`.
"""

from __future__ import annotations

from collections.abc import Iterable
from pathlib import Path

from pydantic import BaseModel, Field

from devpods.core.containerfile import (
    MARKER_CLOSE,
    MARKER_OPEN,
    from_lines_outside_block,
    has_from,
    render,
    rerendered,
    splice,
)
from devpods.core.models import DEFAULT_BASE_IMAGE, Environment, EnvironmentSpec

#: The reserved directory, and the one copy of that string in the package --
#: `check.sh` keeps it that way, because a second copy is a second answer to
#: "which directory is ours".
AGENT_ENV_NAME = "devpods-agent"

#: How the environment lists mark it. "devpods' own" rather than "reserved":
#: what a reader needs to know is whose it is, not that it is unavailable.
AGENT_MARK = "devpods' own"

#: What the container sees. The roots read-only, the drop writable, and the drop
#: is also the session's working directory -- which is why the brief can be a
#: `CLAUDE.md` sitting in it rather than something passed on a command line.
ENVS_TARGET = "/envs"
OUT_TARGET = "/out"
BRIEF_NAME = "CLAUDE.md"
DROP_RECIPE = "Containerfile"

#: The host sign-in a session keeps. `.claude` is the directory the credentials
#: live in; `.claude.json` beside it is the first-run state, and without it every
#: `--rm` session starts back at the onboarding prompts. Named here rather than
#: taken from `CREDENTIAL_DIRS`, which is a different question: that is "which
#: assistants may a workspace reuse a login for", and this is one assistant and
#: one file it needs.
CLAUDE_DIR = ".claude"
CLAUDE_STATE = ".claude.json"

#: The user the agent image runs as. Its own, not the reader's: this container
#: never mounts a workspace, so there is nothing whose ownership has to match.
AGENT_USER = "dev"

#: The Node line the CLI is installed on, and the only part of it that is
#: pinned. The patch floats, so a rebuild picks up the line's security releases
#: the way `--pull=newer` picks up the base image's.
#:
#: **Not apt's node, and that is the whole point.** Debian trixie ships node
#: 20.19.2; `@anthropic-ai/claude-code` declares `engines: node >=22`. apt's
#: node therefore *installs* the CLI -- npm prints `EBADENGINE` and carries on --
#: and then runs it on a runtime its own package says is unsupported. Measured
#: on a real build on 2026-10-24, which is what this constant exists because of.
AGENT_NODE_MAJOR = "24"

#: The CLI the session hands the terminal to, and the package it comes from.
AGENT_CLI = "claude"
AGENT_CLI_PACKAGE = "@anthropic-ai/claude-code"

#: Below the markers in the agent environment's Containerfile.
#:
#: **No substitution by the renderer, deliberately.** `ARG USERNAME` is declared
#: inside the generated block and the template is a single stage, so `$USERNAME`
#: is still in scope down here -- which means this is a constant beside
#: `NEW_FILE_SKELETON` rather than a second template with its own field registry
#: to keep in step.
#:
#: **Raw**, because a Containerfile is shell: `\` ends every continued line and
#: `\.` is a regex of grep's. A plain f-string would read both as its own
#: escapes and join the `RUN` into one line.
#:
#: The root-and-back pair is not decoration: `Containerfile.tmpl` ends on
#: `USER $USERNAME`, so the hand-written region starts unprivileged, and both
#: the write to `/usr/local` and the global npm install would fail without it.
#:
#: `curl` and `ca-certificates` are not asked for here because
#: `containerfile.ALWAYS_INSTALL` already carries them -- `test_agent.py` pins
#: that, since trimming that tuple would break this recipe and nothing else.
AGENT_TAIL = rf"""# devpods writes the whole of this file, this half included: change the
# answers on the Containerfile page instead, and a build puts it back. The
# agent environment is still a devpods environment -- Build, Reclaim and
# Statistics see it -- with a fixed base and no other recipe of its own.
USER root

# Node from nodejs.org rather than from apt. Debian's node is older than the
# engine the CLI below declares, and npm says so and installs it anyway, which
# leaves a working image running an unsupported runtime. The checksum is from
# the same listing the filename came out of, so it catches a truncated
# download rather than a bad mirror.
ARG NODE_MAJOR={AGENT_NODE_MAJOR}
RUN set -eux; \
    case "$(dpkg --print-architecture)" in \
        amd64) node_arch=x64 ;; \
        arm64) node_arch=arm64 ;; \
        *) echo "devpods: no node build for this architecture" >&2; exit 1 ;; \
    esac; \
    cd /tmp; \
    dist="https://nodejs.org/dist/latest-v$NODE_MAJOR.x"; \
    curl -fsSLO "$dist/SHASUMS256.txt"; \
    tarball="$(grep -o "node-v[0-9.]*-linux-$node_arch\.tar\.gz" SHASUMS256.txt | head -n 1)"; \
    curl -fsSLO "$dist/$tarball"; \
    grep -F "$tarball" SHASUMS256.txt | sha256sum -c -; \
    tar -xzf "$tarball" -C /usr/local --strip-components=1 \
        --exclude CHANGELOG.md --exclude LICENSE --exclude README.md; \
    rm -f "$tarball" SHASUMS256.txt; \
    /usr/local/bin/node --version

# `--allow-scripts` names the one package whose install script may run, and it
# is not optional dressing: the published wrapper ships a 500-byte placeholder
# at bin/claude.exe, and the postinstall is what replaces it with the native
# binary for this platform. npm 11 still runs the script and warns that it is
# not covered by an allow-list; a version that enforces the warning would
# leave the placeholder, which exits 1 saying the binary is not installed. The
# `--version` is the proof, and it is run by the bare name on purpose: that is
# what `plan.session_argv` hands the container, so this asserts the same
# lookup the session will do. The image exists to run this one program, so a
# build that cannot is a failed build and not a surprise at session time.
RUN npm install -g --allow-scripts={AGENT_CLI_PACKAGE} {AGENT_CLI_PACKAGE} \
    && {AGENT_CLI} --version
USER $USERNAME
WORKDIR {OUT_TARGET}
"""

_RESERVED = f"{AGENT_ENV_NAME} is devpods' own environment; the Agent page makes it."


def is_agent_env(name: str) -> bool:
    """Whether `name` names the reserved environment.

    Case-insensitively, because `DiscoveryService.resolve` is: if `DevPods-Agent`
    resolves to the reserved directory then it has to be refused as the reserved
    directory, or the refusal is one a person can walk around by shifting a key.
    """
    return name.strip().lower() == AGENT_ENV_NAME


def reserved_name_problem(directory: str) -> str | None:
    """Why a new environment may not be called this, or None.

    Takes the **sanitised directory name**, because that is what would be
    created -- refusing what was typed would let `devpods agent` through to make
    exactly the directory this refuses.

    It is the only refusal of the name, and `create_environment` deliberately
    has none: making that directory is `AgentService.ensure_environment`'s whole
    job, so a refusal down there would refuse devpods itself.
    """
    return _RESERVED if is_agent_env(directory) else None


def agent_spec() -> EnvironmentSpec:
    """The answers the agent environment is built from.

    A function, not a module constant: a shared model with a mutable
    `apt_packages` list is one object every caller could append to, and the one
    that did would change what every later build installs.

    **It asks for no packages of its own.** It used to ask apt for `nodejs` and
    `npm`, and that is the line the EBADENGINE warning came from; what the
    recipe needs now is `curl` and `ca-certificates`, which every generated
    block installs anyway. Node itself is the tail's business, because the
    version this image needs is not one apt has.
    """
    return EnvironmentSpec(
        container_user=AGENT_USER,
        auto_mount_credentials=True,
        base=DEFAULT_BASE_IMAGE,
    )


def pinned(spec: EnvironmentSpec) -> EnvironmentSpec:
    """`spec` with the base devpods builds the agent on, whatever the file says.

    **The base is not an answer for this environment.** The tail installs node
    with `dpkg --print-architecture`, `curl` and `tar`, and the block above it
    with apt, so the one base it is written and tested against is the one it
    gets. A copy, so the caller's record still says what `devpods.toml` says.
    """
    return spec.model_copy(update={"base": DEFAULT_BASE_IMAGE}, deep=True)


def agent_recipe(
    spec: EnvironmentSpec, *, uid: int | None = None, gid: int | None = None
) -> str:
    """The whole Containerfile for the agent environment.

    **devpods owns all of it**, not only the block: the base is pinned, the
    tail is `AGENT_TAIL`, and the answers that remain -- the container user and
    the extra packages -- go through the ordinary renderer. So a recipe on disk
    that differs from this is out of date, not customised, and a build writes
    this over it (`AgentService.build_argv`).

    `splice` for the reason `new_file` uses it: where the block goes is a rule
    with one home ("first, because `FROM` has to"), and a recipe assembled by
    concatenating here would be a second answer to it.
    """
    return splice(AGENT_TAIL, render(pinned(spec), uid=uid, gid=gid))


def ordinary(environments: Iterable[Environment]) -> list[Environment]:
    """The environments a person works in: every one but devpods' own.

    The pages whose controls do nothing for the agent environment list these --
    Launch (its only way in is a session), Mounts (a session's mounts are
    `plan.session_mounts`, which reads no `devpods.toml` mount and no
    `persist_home`), and the Agent page's Choose environment (devpods writes
    its recipe, so a session proposing one would propose nothing).
    """
    return [env for env in environments if not env.reserved]


class SessionBrief(BaseModel):
    """What one session is for. Rendered into the `CLAUDE.md` it starts with."""

    #: Every environment visible under `/envs`, so the brief can say what is
    #: there rather than leaving the agent to go and look.
    envs: list[str] = Field(default_factory=list)
    #: The environment this session is about.
    target: str = ""
    #: Whether `target` does not exist yet -- a new environment from the wizard
    #: rather than a revision of one that is already there.
    new_environment: bool = False
    #: The reader's own sentence, verbatim.
    wanted: str = ""
    #: The block devpods will own, rendered, so the brief can quote the thing it
    #: is telling the agent not to edit.
    block: str = ""


class Drop(BaseModel):
    """One `Containerfile` the session left behind."""

    dev_env: str
    path: Path
    text: str = ""
    lines: int = 0
    #: Whether `dev_env` is an environment on disk. A drop for one that is not
    #: is shown and not applied: the directory name is the agent's only way of
    #: saying who a revision is for, and a typo in it must not land somewhere.
    known: bool = False
    #: Why it cannot be applied, in the words of whatever refused it.
    reason: str | None = None

    @property
    def applicable(self) -> bool:
        return self.known and self.reason is None


class DropFile(BaseModel):
    """Any one file in the drop, as the Dropped files table lists it.

    A wider net than `Drop`: that is the contract (one recipe per environment
    directory), this is everything on disk, so the brief and whatever else a
    session left can be read, edited and trashed. A row that *is* a revision
    carries its `Drop`, and Apply asks that rather than deciding twice.
    """

    #: Relative to the drop root, `/`-separated whatever the host says.
    rel: str
    path: Path
    size: int = 0
    modified: float = 0.0
    #: `recipe` for `<env>/Containerfile`, `brief` for the root `CLAUDE.md`.
    kind: str = "file"
    drop: Drop | None = None

    @property
    def applicable(self) -> bool:
        return self.drop is not None and self.drop.applicable


class AgentReadiness(BaseModel):
    """How far the agent environment is from being able to run a session."""

    has_env: bool = False
    has_image: bool = False
    image: str = ""
    #: The first thing in the way, named. None when a session can start.
    reason: str | None = None


def brief_text(brief: SessionBrief) -> str:
    """The `CLAUDE.md` a session starts with.

    One record in, one string out, so the contract has exactly one reader and
    the suite can pin its sentences. What it has to carry is everything the
    session cannot find out for itself: that the roots are read-only, that there
    is one output path, that the block between the markers is devpods' and gets
    re-rendered whatever is written into it, and -- the one a capable agent will
    otherwise assume its way past -- that there is no podman in here, so a
    recipe written in this container has not been built and cannot be.
    """
    listed = "\n".join(f"- `{name}`" for name in brief.envs) or "- (none yet)"
    target = brief.target or "(not named)"
    whose = (
        f"`{target}` does not exist yet: this session is how its recipe gets written."
        if brief.new_environment
        else f"`{target}` already exists, and `{ENVS_TARGET}/{target}` is its directory."
    )
    wanted = brief.wanted.strip() or "(nothing was typed; ask.)"

    return f"""\
# devpods agent session

You are running inside a container devpods built and started. devpods itself is
suspended and will come back when you exit. Your job is to write a build recipe
-- a Containerfile -- with the person you are talking to.

## Where things are

- `{ENVS_TARGET}` is every devpods environment's directory, **mounted
  read-only**. Read any recipe in here for reference; you cannot change one.
- `{OUT_TARGET}` is the only writable place, and it is your working directory.
- `~/.claude` is the host's, so a sign-in here is kept for next time.

## The one output

Write the finished recipe to:

    {OUT_TARGET}/<environment>/{DROP_RECIPE}

One file per environment, and **the directories already under `{OUT_TARGET}` are
the only environments you may write for** -- devpods made them for this session.
Nothing else in `{OUT_TARGET}` is read. When you exit, devpods lists what came
back and the person applies it.

## Who owns which half of the file

Everything between these two lines is devpods':

    {MARKER_OPEN}
    {MARKER_CLOSE}

Write the whole file, markers included, and put your own work **below the
closing marker**. devpods re-renders everything between the markers from
`devpods.toml`, so anything you write inside them is lost. The block for this
environment is:

```dockerfile
{brief.block}
```

## Two rules that break a build

1. **Do not add a `FROM` of your own.** podman takes the last `FROM` as the
   final stage, so devpods' base would silently not be the one that runs.
2. **The block leaves you as a non-root user.** Anything installed globally has
   to `USER root` first and switch back afterwards.

## What you cannot do here

There is no podman in this container, on purpose. **You cannot build or test
what you write**, so do not say you have. The person builds it on the Launch
page afterwards and reads the build log there; if it fails, they start another
session and you fix it.

## This session

{whose}

Environments under `{ENVS_TARGET}`:

{listed}

What the person asked for:

> {wanted}
"""


def drop_dir(base: Path, dev_env: str) -> Path:
    """The directory a session writes `dev_env`'s revision into."""
    return base / dev_env


def drop_recipe(base: Path, dev_env: str) -> Path:
    """The one path the drop contract names."""
    return drop_dir(base, dev_env) / DROP_RECIPE


def stray_from_lines(text: str) -> list[int]:
    """`FROM` lines of the agent's own, by line number in `text`.

    The same question the adopt dialog asks, under a name the Agent page and the
    wizard can both use, so one vocabulary covers "somebody else's Containerfile"
    and "the one that just came back from a session".
    """
    return from_lines_outside_block(text)


def applied_recipe(
    text: str, spec: EnvironmentSpec, *, uid: int | None = None, gid: int | None = None
) -> tuple[str, str | None]:
    """What a revision becomes on disk, or the reason it becomes nothing.

    Thin on purpose. Two refusals of its own -- there is nothing in it, and
    there is no `FROM` in it anywhere, which between them cover a session that
    wrote a stub or a note instead of a recipe -- and then **`rerendered`**,
    which is the one write path: it checks the markers, renders devpods' block
    from `spec`, and splices. So the block that ships is always devpods', never
    the agent's copy of it, however faithfully it was reproduced.

    A revision with no markers at all is **not** refused. `splice` puts the
    block first and keeps the agent's lines below it, which is exactly the
    adopt case the package already handles and warns about.
    """
    if not text.strip():
        return "", "that revision has nothing in it"
    if not has_from(text):
        return "", "that revision has no FROM line, so it is not a Containerfile"
    return rerendered(text, spec, uid=uid, gid=gid)
