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
