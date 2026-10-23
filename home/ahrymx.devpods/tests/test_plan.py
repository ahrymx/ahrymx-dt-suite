"""The podman argv, which is where the old `--dry-run` assertions live.

`core/plan.py` is pure: an `EnvironmentSpec` in, an argv list out, no
subprocess, no writes. That is what lets the Launch view show the command before
it becomes the process, and it is why these assertions can be exact rather than
"contains podman".

Four shapes carried over from the bash devpods unchanged, each for a reason that
is invisible if you only read the flag:

* `--userns=keep-id` -- rootless uid mapping, without which files written in the
  container arrive on the host owned by a subuid;
* `/workspace:Z` -- a PRIVATE SELinux label, so one container owns its workspace;
* credential directories `:z` -- SHARED, because several containers read the
  same tokens. The two differ by one character and relabel the host directory
  either way, so they are asserted separately;
* `-w /workspace` -- the shell starts in the project, not in `/`.

And one negative that needs a test of its own: **building a plan creates
nothing.** The bash `--dry-run` grew a test for exactly this after it was found
making the workspace directory as a side effect of describing it.

Mutants planted one at a time, the suite run, the file restored, the count
recorded. Baseline: **431 passing, 0 failing** -- the Phase-3 suite less
`test_installer.py`, which no mutant in a Python file can reach. Phase 4 took
the suite to 475 and re-measured only the rows it added, so these are the
Phase-3 numbers: a count is a fact about a suite at a moment.

    plan.py: credential_mounts mounts a missing directory   6 failures
    plan.py: the workspace mounted `:z` instead of `:Z`     4
    plan.py: `--rm` dropped                                 3
    plan.py: `--userns=keep-id` dropped                     3
    plan.py: `-w /workspace` dropped                        2
    plan.py: credential mounts given `:Z`                   2
    plan.py: credential_mounts ignores container_user       1
    plan.py: exec_plan execs bash with no sh fallback       1
    plan.py: run_plan creates the workspace directory       1
    plan.py: unusable mounts no longer filtered out         1

Both credential counts rose in Phase 2, and the extra failures are not in this
file: the Mounts page lists the credential mounts a plan derives, so
`test_ui_mounts.py::test_the_credential_mounts_are_shown_as_what_they_resolve_to`
now catches both, and `..._nothing_to_mount_is_said_rather_than_shown_as_an_empty_list`
catches the first as well. A count is a fact about a suite at a moment, and this
is what that looks like: the mutants did not change and neither did `plan.py`.

`run_plan creates the workspace directory` is the only mutant here that makes a
plan *do* something, and one test catches it: the one that builds a plan into a
`tmp_path` and then asserts the directory is still not there. A plan is
arithmetic on strings, and that test is what keeps it so.
"""

from __future__ import annotations

from pathlib import Path

import pytest

from devpods.core.models import EnvironmentSpec, Mount
from devpods.core.plan import (
    WORKSPACE_TARGET,
    build_argv,
    credential_mounts,
    exec_plan,
    run_plan,
)


@pytest.fixture
def spec() -> EnvironmentSpec:
    return EnvironmentSpec(container_user="dev")


def test_the_run_argv_in_full(tmp_path, spec, monkeypatch):
    # No TERM in the environment, so the defaults are what is asserted; the
    # host's own TERM is read when it has one, which the next test covers.
    monkeypatch.delenv("TERM", raising=False)
    monkeypatch.delenv("COLORTERM", raising=False)
    plan = run_plan("env-a", "my project", tmp_path / "my project", spec, home=tmp_path / "home")

    assert plan.argv == [
        "podman", "run", "-it", "--rm",
        "--userns=keep-id",
        "-e", "TERM=xterm-256color",
        "-e", "COLORTERM=truecolor",
        "-v", f"{tmp_path / 'my project'}:/workspace:Z",
        "-w", "/workspace",
        "--name", "devpod-env-a-my_project",
        "devpod-env-a:latest",
    ]


def test_the_host_terminal_wins_when_it_says_one(tmp_path, spec, monkeypatch):
    monkeypatch.setenv("TERM", "kitty")
    monkeypatch.setenv("COLORTERM", "24bit")
    argv = run_plan("env-a", "p", tmp_path / "p", spec, home=tmp_path / "nohome").argv
    assert "TERM=kitty" in argv
    assert "COLORTERM=24bit" in argv


def test_the_workspace_is_labelled_private(tmp_path, spec):
    # :Z, capital. One container owns its workspace; :z would share the label
    # with every other container that mounted it.
    plan = run_plan("env-a", "p", tmp_path / "p", spec, home=tmp_path / "nohome")
    assert f"{tmp_path / 'p'}:{WORKSPACE_TARGET}:Z" in plan.argv


def test_credentials_are_labelled_shared(tmp_path, spec):
    # :z, lower case. Several containers read the same tokens, and a private
    # relabel would take them away from the host's own assistant.
    home = tmp_path / "home"
    (home / ".claude").mkdir(parents=True)
    mounts = credential_mounts(spec, home)
    assert [m.spec for m in mounts] == [f"{home / '.claude'}:/home/dev/.claude:z"]


def test_credentials_need_a_container_user(tmp_path):
    # The target is /home/<user>/.claude: with no user there is no path to aim
    # at, so the mount is left out rather than guessed at.
    home = tmp_path / "home"
    (home / ".claude").mkdir(parents=True)
    assert credential_mounts(EnvironmentSpec(container_user=""), home) == []


def test_credentials_can_be_turned_off(tmp_path, spec):
    home = tmp_path / "home"
    (home / ".claude").mkdir(parents=True)
    spec.auto_mount_credentials = False
    assert credential_mounts(spec, home) == []


def test_a_credential_directory_that_is_absent_is_not_mounted(tmp_path, spec):
    # podman would create it, and an empty ~/.claude inside the container reads
    # as "signed out" rather than as "not mounted".
    home = tmp_path / "home"
    home.mkdir()
    assert credential_mounts(spec, home) == []


def test_a_mount_devpods_refused_to_expand_is_left_out(tmp_path, spec):
    # Handing podman a literal `$FOO/x` does not fail: it creates a host
    # directory called `$FOO` and mounts that. See Mount.unusable.
    spec.mounts = [
        Mount(source="/srv/data", target="/data", options="ro"),
        Mount(source="$FOO/x", target="/x", unusable=True, reason="holds $FOO"),
    ]
    plan = run_plan("env-a", "p", tmp_path / "p", spec, home=tmp_path / "nohome")
    assert "/srv/data:/data:ro" in plan.argv
    assert not any("$FOO" in arg for arg in plan.argv)
    assert [m.target for m in plan.mounts] == ["/data"]


def test_building_a_plan_creates_nothing(tmp_path, spec):
    # The regression the bash --dry-run grew a test for.
    workspace = tmp_path / "never-made"
    plan = run_plan("env-a", "never-made", workspace, spec, home=tmp_path / "nohome")
    assert not workspace.exists()
    assert str(workspace) in plan.shell_line


def test_the_shell_line_is_the_argv_quoted(tmp_path, spec):
    plan = run_plan("env-a", "my project", tmp_path / "my project", spec, home=tmp_path / "nohome")
    assert "'" in plan.shell_line  # the space in the path forces a quote
    assert plan.shell_line.startswith("podman run -it --rm")


def test_exec_plan_probes_for_bash_and_falls_back_to_sh(tmp_path, spec):
    # One `sh -c`, not two attempts: a failed first attempt would print
    # podman's own error above the shell that then worked.
    plan = exec_plan("env-a", "p", tmp_path / "p", spec)
    assert plan.argv[:4] == ["podman", "exec", "-it", "devpod-env-a-p"]
    assert plan.argv[4:6] == ["/bin/sh", "-c"]
    assert "/bin/bash" in plan.argv[6] and "/bin/sh" in plan.argv[6]
    assert plan.kind == "exec"


def test_build_argv_is_a_plain_build_by_default(tmp_path):
    argv = build_argv("devpod-x:latest", tmp_path / "Containerfile", tmp_path)
    assert argv == [
        "podman", "build", "-t", "devpod-x:latest",
        "-f", str(tmp_path / "Containerfile"), str(tmp_path),
    ]


def test_build_argv_takes_pull_newer_and_no_cache():
    argv = build_argv(
        "devpod-x:latest", Path("/e/Containerfile"), Path("/e"),
        pull_newer=True, no_cache=True,
    )
    assert "--pull=newer" in argv
    assert "--no-cache" in argv
    # The flags go before -f, because podman build takes the context last.
    assert argv.index("--pull=newer") < argv.index("-f")
