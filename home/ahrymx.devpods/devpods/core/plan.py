"""The podman command lines, built as data and never as a string.

Every argv devpods will run or exec is assembled here, by pure functions over an
`EnvironmentSpec` -- no subprocess, no filesystem writes, no environment reads
beyond `TERM` and `COLORTERM`. That is what lets the Launch view show you the
exact command before it becomes this process, and what lets the suite assert the
command shapes the bash `--dry-run` used to be tested through.

The shapes are the bash devpods', unchanged on purpose: `--userns=keep-id` for
rootless uid mapping, the workspace at `/workspace` with `:Z` (private SELinux
label -- one container owns its workspace), credential directories with `:z`
(shared -- several containers read the same tokens), and a re-attach that probes
for bash and falls back to sh.
"""

from __future__ import annotations

import os
from pathlib import Path

from devpods.core.agent import (
    AGENT_CLI,
    AGENT_ENV_NAME,
    CLAUDE_DIR,
    CLAUDE_STATE,
    ENVS_TARGET,
    OUT_TARGET,
)
from devpods.core.models import (
    CREDENTIAL_DIRS,
    EnvironmentSpec,
    LaunchPlan,
    Mount,
)
from devpods.core.naming import container_name, image_name
from devpods.core.paths import home_dir

WORKSPACE_TARGET = "/workspace"

#: Where the environment's home directory is mounted while it is being
#: seeded, and nowhere else. Not `/home/<user>`: the seed copies OUT of the
#: image's home, so mounting over it would hide the thing being copied and
#: the copy would be of an empty directory onto itself.
SEED_TARGET = "/devpods-seed"

#: What the container is told its terminal is, when the host does not say.
DEFAULT_TERM = "xterm-256color"
DEFAULT_COLORTERM = "truecolor"

#: The re-attach command. A single `sh -c` rather than two attempts, because the
#: first attempt failing would print podman's own error before the second ran.
_SHELL_PROBE = "if [ -x /bin/bash ]; then exec /bin/bash; else exec /bin/sh; fi"


def credential_mounts(spec: EnvironmentSpec, home: Path | None = None) -> list[Mount]:
    """The host AI-assistant credential directories, when they can be mounted.

    Needs a container user: the target is `/home/<user>/.claude`, and there is
    no such path to aim at without one. A directory that does not exist on the
    host is skipped rather than mounted empty -- podman would create it, and an
    empty `~/.claude` inside the container reads as "signed out" rather than as
    "not mounted".
    """
    if not spec.auto_mount_credentials or not spec.container_user:
        return []

    base = home or Path.home()
    mounts: list[Mount] = []
    for name in CREDENTIAL_DIRS:
        source = base / name
        if source.is_dir():
            mounts.append(
                Mount(
                    source=str(source),
                    target=f"/home/{spec.container_user}/{name}",
                    options="z",
                    label="credentials",
                )
            )
    return mounts


def home_mount(spec: EnvironmentSpec, env_dir: Path) -> Mount | None:
    """`<env>/home` as the container home, when the environment keeps one.

    Needs a container user for the same reason `credential_mounts` does:
    the target is `/home/<user>` and there is no path to aim at without
    one.

    **`z`, never `Z`, and that is the one thing here that is not a
    preference.** The workspace gets `:Z` because one container owns one
    workspace; this directory is the environment's, and two workspaces of
    the same environment can be running at once. `:Z` relabels private --
    the second launch would assign its own SELinux category to these files
    and strip the first container's access to its own home mid-session. The
    credential dirs are `:z` for the same reason, and the README records
    the same trap for the agent session's view of the containers root.

    Says nothing about whether the directory exists: this module reads no
    filesystem. podman creates a missing bind source, which is what the
    Mounts page's empty-home warning is about -- an empty home is a
    container with no shell config, and only a page can say so.
    """
    if not spec.persist_home or not spec.container_user:
        return None
    return Mount(
        source=str(home_dir(env_dir)),
        target=f"/home/{spec.container_user}",
        options="z",
        label="persistent home",
    )


def seed_home_argv(image: str, env_dir: Path, container_user: str) -> list[str]:
    """Copy the image's own home into `<env>/home`, once.

    One `podman run` rather than a create/cp/rm sequence: there is no
    container left to clean up if it fails, and the copy happens inside the
    container, where the files are already owned by the user that owns them.

    `--userns=keep-id` is what makes the result editable afterwards. The
    container user's uid is yours, so what lands on the host belongs to you;
    without it the files would be owned by a subuid and you could not open
    your own `.bashrc`. For the same reason the copy is NOT run as root
    inside -- root maps to a subuid that is not you.

    `cp -a <home>/.` is the contents, dotfiles included, which is the whole
    point: `.bashrc` and `.profile` are what `useradd -m` put there, and
    anything a package dropped in the home comes too.
    """
    return [
        "podman", "run", "--rm",
        "--userns=keep-id",
        "-v", f"{home_dir(env_dir)}:{SEED_TARGET}:z",
        image,
        "sh", "-c", f"cp -a /home/{container_user}/. {SEED_TARGET}/",
    ]


def build_argv(
    image: str,
    containerfile: Path,
    env_dir: Path,
    *,
    pull_newer: bool = False,
    no_cache: bool = False,
) -> list[str]:
    """`podman build` for one environment."""
    argv = ["podman", "build", "-t", image]
    if pull_newer:
        argv.append("--pull=newer")
    if no_cache:
        argv.append("--no-cache")
    argv += ["-f", str(containerfile), str(env_dir)]
    return argv


def _terminal_env() -> list[str]:
    term = os.environ.get("TERM") or DEFAULT_TERM
    colorterm = os.environ.get("COLORTERM") or DEFAULT_COLORTERM
    return ["-e", f"TERM={term}", "-e", f"COLORTERM={colorterm}"]


def run_plan(
    dev_env: str,
    workspace: str,
    workspace_path: Path,
    spec: EnvironmentSpec,
    *,
    home: Path | None = None,
    env_dir: Path | None = None,
) -> LaunchPlan:
    """A fresh container for `workspace`.

    `--rm`, as the bash devpods did: the workspace is on the host, so a stopped
    container holds nothing worth keeping, and leaving one behind is how the next
    launch ends up re-attaching to yesterday's image.

    `env_dir` is where `<env>/home` is, and it is optional only because a plan
    for an environment whose directory nobody passed is still a correct plan
    without the home -- `persist_home` is off for every environment that has
    never been asked. Passed, and the mount is `home_mount`'s.
    """
    image = image_name(dev_env)
    container = container_name(dev_env, workspace)
    # A mount devpods refused to expand is left out: handing podman a literal
    # `$FOO/x` makes it create that directory rather than fail. See
    # `Mount.unusable`; the Mounts page is where it is reported.
    mounts = [m for m in spec.mounts if not m.unusable] + credential_mounts(spec, home)
    # The home goes in FRONT of the credential mounts, and the order is not
    # cosmetic: `/home/<user>/.claude` is INSIDE `/home/<user>`, so the two
    # nest. podman sorts its mounts by destination depth before it mounts them,
    # so the host's `~/.claude` wins over whatever is at that path in the
    # environment's home either way -- but a reader of the command line should
    # see the parent first, because that is the order they take effect in.
    persistent = home_mount(spec, env_dir) if env_dir is not None else None
    if persistent is not None:
        mounts = [persistent, *mounts]

    argv = [
        "podman", "run", "-it", "--rm",
        "--userns=keep-id",
        *_terminal_env(),
        "-v", f"{workspace_path}:{WORKSPACE_TARGET}:Z",
        "-w", WORKSPACE_TARGET,
        "--name", container,
    ]
    for mount in mounts:
        argv += ["-v", mount.spec]
    argv.append(image)

    return LaunchPlan(
        kind="run",
        argv=argv,
        dev_env=dev_env,
        workspace=workspace,
        workspace_path=workspace_path,
        image=image,
        container=container,
        mounts=mounts,
    )


def exec_plan(
    dev_env: str,
    workspace: str,
    workspace_path: Path,
    spec: EnvironmentSpec,
) -> LaunchPlan:
    """A shell in the container that is already running for `workspace`."""
    container = container_name(dev_env, workspace)
    return LaunchPlan(
        kind="exec",
        argv=["podman", "exec", "-it", container, "/bin/sh", "-c", _SHELL_PROBE],
        dev_env=dev_env,
        workspace=workspace,
        workspace_path=workspace_path,
        image=image_name(dev_env),
        container=container,
        mounts=list(spec.mounts),
    )


def session_mounts(
    root: Path,
    out_dir: Path,
    container_user: str,
    *,
    home: Path | None = None,
    alias: str = "",
) -> list[Mount]:
    """What an agent session sees: every recipe, one writable path, the sign-in.

    **`credential_mounts` is deliberately not reused.** It answers a different
    question -- which AI-assistant directories a *workspace* container may want,
    all of them, skipping one the host has not got -- and this is one directory
    that has to be mounted whether or not it exists, because a session that
    cannot keep a sign-in is a sign-in on every run. `AgentService.prepare`
    makes it first for the same reason.

    **The roots carry no relabel, and that is load-bearing.** The house style
    would add `:z`, but `:z` relabels the source **recursively** to the shared
    SELinux label, and every workspace is mounted `:Z` -- a private MCS category
    that is the whole point of `:Z`. Relabelling the root shared would strip
    that category from every workspace under it, and a container running on one
    could lose access to its own files mid-run. So: `ro`, no relabel, and on an
    enforcing box the session may be denied reads instead. That is the trade,
    and it is the right way round -- one session that cannot read is recoverable
    and one broken workspace is somebody's work.

    **The drop is inside the root, and its `:z` is still safe.** `out_dir` is
    `<root>/<AGENT_ENV_NAME>/out`, so the session sees it twice: read-only under
    `/envs` and writable at `/out`, a second mount of the one directory. The
    relabel reaches only `out/`, which holds no workspace, so the reason the
    roots carry none does not apply to it.
    """
    base = home or Path.home()
    mounts = [
        Mount(
            source=str(root),
            target=ENVS_TARGET,
            options="ro",
            label="environment roots, read-only",
        ),
        Mount(
            source=str(out_dir),
            target=OUT_TARGET,
            options="z",
            label="the drop",
        ),
        Mount(
            source=str(base / CLAUDE_DIR),
            target=f"/home/{container_user}/{CLAUDE_DIR}",
            options="z",
            label="claude sign-in",
        ),
    ]
    # The sign-in lives under `~/.claude`, but the first-run state is a file in
    # `$HOME` beside it: without it every `--rm` session starts back at the
    # onboarding prompts. If an alias profile is selected, its own `.claude.json`
    # is mounted if present.
    first_run = (base / CLAUDE_DIR / alias / CLAUDE_STATE) if alias else (base / CLAUDE_STATE)
    if first_run.is_file():
        mounts.append(
            Mount(
                source=str(first_run),
                target=f"/home/{container_user}/{CLAUDE_STATE}",
                options="z",
                label=f"claude first-run state ({alias})" if alias else "claude first-run state",
            )
        )
    return mounts


def session_argv(
    image: str,
    *,
    root: Path,
    out_dir: Path,
    container_user: str,
    stamp: str,
    home: Path | None = None,
    alias: str = "",
) -> list[str]:
    """`podman run` for one agent session.

    **Not a `LaunchPlan`.** A plan leaves the TUI through `App.exit()` and is
    `os.execvp`'d by `cli._exec` once Textual has put the terminal back -- which
    is the right shape for landing in a workspace and the wrong one here, where
    devpods has to still be running when the session ends so it can read the
    drop. A third `kind` would make this reachable by that path, so there is
    none: the argv is handed to `services.agent.run_session`, which suspends and
    waits.

    No workspace is mounted. This container's subject is the recipes, and the
    image's own `WORKDIR /workspace` is overridden by `-w {OUT_TARGET}`.

    `stamp` goes where a workspace name goes in `container_name`, because the
    naming rule -- one container per thing being worked on -- is the same rule,
    and two devpods running at once must not collide on one `--name`.
    """
    argv = [
        "podman", "run", "-it", "--rm",
        "--userns=keep-id",
        *_terminal_env(),
    ]
    if alias:
        argv += [
            "-e", f"CLAUDE_CONFIG_DIR=/home/{container_user}/.claude/{alias}",
            "-e", f"XDG_CONFIG_HOME=/home/{container_user}/.claude/{alias}/.config",
        ]
    argv += [
        "-w", OUT_TARGET,
        "--name", container_name(AGENT_ENV_NAME, stamp),
    ]
    for mount in session_mounts(root, out_dir, container_user, home=home, alias=alias):
        argv += ["-v", mount.spec]
    # The CLI by name, not the image's default: the template sets no CMD, so the
    # image would land in a shell, and handing the terminal to the real thing is
    # the whole decision.
    argv += [image, AGENT_CLI]
    return argv
