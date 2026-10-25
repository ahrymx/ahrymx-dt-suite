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

WORKSPACE_TARGET = "/workspace"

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
) -> LaunchPlan:
    """A fresh container for `workspace`.

    `--rm`, as the bash devpods did: the workspace is on the host, so a stopped
    container holds nothing worth keeping, and leaving one behind is how the next
    launch ends up re-attaching to yesterday's image.
    """
    image = image_name(dev_env)
    container = container_name(dev_env, workspace)
    # A mount devpods refused to expand is left out: handing podman a literal
    # `$FOO/x` makes it create that directory rather than fail. See
    # `Mount.unusable`; the Mounts page is where it is reported.
    mounts = [m for m in spec.mounts if not m.unusable] + credential_mounts(spec, home)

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
    # onboarding prompts. Mounted only when the host has one, because podman
    # would otherwise create a DIRECTORY of that name and the CLI would find a
    # directory where it wants a file.
    first_run = base / CLAUDE_STATE
    if first_run.is_file():
        mounts.append(
            Mount(
                source=str(first_run),
                target=f"/home/{container_user}/{CLAUDE_STATE}",
                options="z",
                label="claude first-run state",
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
        "-w", OUT_TARGET,
        "--name", container_name(AGENT_ENV_NAME, stamp),
    ]
    for mount in session_mounts(root, out_dir, container_user, home=home):
        argv += ["-v", mount.spec]
    # The CLI by name, not the image's default: the template sets no CMD, so the
    # image would land in a shell, and handing the terminal to the real thing is
    # the whole decision.
    argv += [image, AGENT_CLI]
    return argv
