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

**Round 6's four** are the agent session's argv, which is the first thing in
this module that is neither a launch nor a build. Measured against **769**.

    plan.py: the roots are mounted :z like everything else        3 failures
    plan.py: the first-run state is mounted whether it exists      3
    plan.py: the session lands in the image's default, not the CLI 3
    plan.py: the session container is not stamped                  1

**The `:z` row is the one that cost the most to get right and shows the least.**
`:z` relabels the source **recursively** to the shared SELinux label, and every
workspace launch in this same module mounts `:Z` -- a private MCS category.
Relabelling the containers root shared would therefore strip that category from
every workspace underneath it, and a container running on one could lose access
to its own files mid-run. Nothing in a test can observe SELinux; what the three
failures observe is the string, which is the only place the decision is
written down besides the comment that explains it.

**Round 8's seven** are the container home and the seed that fills it, measured
against **834**.

    plan.py: the home is mounted :Z like the workspace        2 failures
    plan.py: the seed drops --userns=keep-id                  2
    plan.py: the seed copies the directory, not the contents  2
    plan.py: the home is mounted whether the answer says so   1
    plan.py: the home needs no container user                 1
    plan.py: the home is mounted after the credentials        1
    plan.py: the seed mounts the home over /home/<user>       1

`the home is mounted :Z` is the same decision as the roots' `:z` row above it,
turned the other way round and for the opposite reason. The workspace one
directory up IS private to one container; this directory belongs to the
environment, and two workspaces of one environment can be running at once -- so
a private relabel by the second launch takes the first container's own home
away from it mid-session. Two failures, both of them reading the string,
because that is all a test can see of an SELinux label.

`the seed copies the directory, not the contents` is the `/.` in
`cp -a /home/dev/.`, and what it costs is the whole point of the act: without
it the seeded home holds one directory called `dev` and no `.bashrc` at all.

**No zero in this batch, and one near miss worth recording.** The home-as-a-row
mutant on the Mounts page was written first as an extra element in the table
loop that called `home_mount` -- a function that module does not import -- so it
measured 12 failures by raising `NameError` on every draw. That is a measurement
of a typo, not of a design, so it was rewritten to append a `Mount` built inline
and re-measured at 2. A mutant that breaks the import is not a mutant.
"""

from __future__ import annotations

from pathlib import Path

import pytest

from devpods.core.models import EnvironmentSpec, Mount
from devpods.core.plan import (
    SEED_TARGET,
    WORKSPACE_TARGET,
    build_argv,
    credential_mounts,
    exec_plan,
    home_mount,
    run_plan,
    seed_home_argv,
    session_argv,
    session_mounts,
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


# -- the container home ------------------------------------------------------


def test_the_home_is_mounted_shared_and_not_private(tmp_path, spec):
    # :z, lower case, and this is the assertion the whole design turns on. The
    # workspace one directory up gets :Z because one container owns it; this
    # directory belongs to the ENVIRONMENT, and two workspaces of one
    # environment can be running at once. A private relabel by the second
    # launch strips the first container's category off its own home while it is
    # using it.
    spec.persist_home = True
    mount = home_mount(spec, tmp_path / "env-a")
    assert mount is not None
    assert mount.spec == f"{tmp_path / 'env-a' / 'home'}:/home/dev:z"
    assert mount.options == "z"


def test_the_home_is_not_mounted_until_the_answer_says_so(tmp_path, spec):
    # The directory existing is not the answer: `persist_home` is. A `home/`
    # somebody made by hand changes nothing, which is the difference from
    # `workspaces/`, where the directory IS the definition.
    (tmp_path / "env-a" / "home").mkdir(parents=True)
    assert home_mount(spec, tmp_path / "env-a") is None


def test_the_home_needs_a_container_user(tmp_path):
    # Same reason as the credential mounts: the target is /home/<user>, and
    # there is no path to aim at without one.
    spec = EnvironmentSpec(container_user="", persist_home=True)
    assert home_mount(spec, tmp_path / "env-a") is None


def test_a_launch_mounts_the_home_in_front_of_the_credentials(tmp_path, spec):
    # The order is the nesting: /home/dev/.claude is INSIDE /home/dev. podman
    # sorts by destination depth so the host's sign-in wins either way, but a
    # reader of the command line should meet the parent first.
    home = tmp_path / "home"
    (home / ".claude").mkdir(parents=True)
    spec.persist_home = True
    plan = run_plan(
        "env-a", "p", tmp_path / "p", spec, home=home, env_dir=tmp_path / "env-a"
    )
    assert [m.container_path for m in plan.mounts] == ["/home/dev", "/home/dev/.claude"]
    sources = [plan.argv[index + 1] for index, arg in enumerate(plan.argv) if arg == "-v"]
    assert sources == [
        f"{tmp_path / 'p'}:/workspace:Z",
        f"{tmp_path / 'env-a' / 'home'}:/home/dev:z",
        f"{home / '.claude'}:/home/dev/.claude:z",
    ]


def test_a_launch_with_no_environment_directory_mounts_no_home(tmp_path, spec):
    # `env_dir` is optional, and this is what that costs: a caller that does
    # not pass it gets a correct plan without the home rather than a guess at
    # where the directory might be.
    spec.persist_home = True
    plan = run_plan("env-a", "p", tmp_path / "p", spec, home=tmp_path / "nohome")
    assert [m.container_path for m in plan.mounts] == []


def test_the_seed_copies_out_of_the_image_and_not_over_it(tmp_path):
    # The home is mounted somewhere else entirely while it is seeded. Mounting
    # it at /home/dev would hide the directory being copied, and the copy would
    # be of the empty mount onto itself.
    argv = seed_home_argv("devpod-env-a:latest", tmp_path / "env-a", "dev")
    assert argv == [
        "podman", "run", "--rm",
        "--userns=keep-id",
        "-v", f"{tmp_path / 'env-a' / 'home'}:{SEED_TARGET}:z",
        "devpod-env-a:latest",
        "sh", "-c", f"cp -a /home/dev/. {SEED_TARGET}/",
    ]
    assert SEED_TARGET != "/home/dev"


def test_the_seed_keeps_the_uid_mapping(tmp_path):
    # --userns=keep-id is what makes the result editable afterwards: the
    # container user's uid is the host user's, so the copied files belong to
    # the person. Without it they arrive owned by a subuid and the reader
    # cannot open their own .bashrc.
    assert "--userns=keep-id" in seed_home_argv("i", tmp_path, "dev")


def test_the_seed_takes_the_contents_and_not_the_directory(tmp_path):
    # `cp -a <home>/.` is contents-including-dotfiles. Without the `/.` the
    # copy makes `/devpods-seed/dev/` and the home it seeded holds one
    # directory and no .bashrc.
    command = seed_home_argv("i", tmp_path, "dev")[-1]
    assert command.startswith("cp -a /home/dev/. ")


# -- the agent session -------------------------------------------------------


@pytest.fixture
def session_home(tmp_path) -> Path:
    """A host home with a `~/.claude` in it and no first-run state yet."""
    home = tmp_path / "home"
    (home / ".claude").mkdir(parents=True)
    return home


def test_a_session_sees_the_roots_read_only_and_the_drop_writable(tmp_path, session_home):
    mounts = session_mounts(tmp_path / "containers", tmp_path / "drop", "dev", home=session_home)
    assert [m.target for m in mounts] == ["/envs", "/out", "/home/dev/.claude"]
    assert [m.options for m in mounts] == ["ro", "z", "z"]


def test_the_roots_carry_no_relabel_and_that_is_the_point(tmp_path, session_home):
    """`:z` relabels the source RECURSIVELY to the shared SELinux label.

    Every workspace launch mounts `:Z` -- a private MCS category -- so a
    session that relabelled the root shared would strip that category from
    every workspace under it, and a container running on one could lose access
    to its own files mid-run. The trade is the right way round: a session
    denied reads is recoverable, and somebody's broken workspace is not.
    """
    envs = session_mounts(tmp_path / "containers", tmp_path / "drop", "dev", home=session_home)[0]
    assert envs.options == "ro"
    assert "z" not in envs.options
    assert "Z" not in envs.options


def test_the_sign_in_is_mounted_even_when_the_host_has_not_got_one(tmp_path):
    """Which is why `credential_mounts` cannot answer this.

    That function skips a directory the host lacks, because a workspace that
    does not use an assistant should not grow an empty one. Here the mount is
    the feature: `AgentService.prepare` makes the directory first so a sign-in
    inside the session is kept, and skipping it would mean signing in on every
    run.
    """
    empty = tmp_path / "no-home"
    mounts = session_mounts(tmp_path / "c", tmp_path / "d", "dev", home=empty)
    assert f"{empty}/.claude" in [m.source for m in mounts]


def test_the_first_run_state_is_mounted_only_when_the_host_has_the_file(
    tmp_path, session_home
):
    """A file, not a directory, and podman would make the wrong one.

    `-v` creates a missing source as a DIRECTORY, so mounting it
    unconditionally would hand the CLI a directory where it wants
    `.claude.json` -- which is worse than not having it, because it does not
    heal when the host grows one.
    """
    without = session_mounts(tmp_path / "c", tmp_path / "d", "dev", home=session_home)
    assert "/home/dev/.claude.json" not in [m.target for m in without]
    (session_home / ".claude.json").write_text("{}", encoding="utf-8")
    with_state = session_mounts(tmp_path / "c", tmp_path / "d", "dev", home=session_home)
    assert "/home/dev/.claude.json" in [m.target for m in with_state]
    assert with_state[-1].options == "z"


def test_a_directory_named_like_the_first_run_state_is_not_mounted(tmp_path, session_home):
    """`is_file`, not `exists`: the mistake it guards is already on the box."""
    (session_home / ".claude.json").mkdir()
    mounts = session_mounts(tmp_path / "c", tmp_path / "d", "dev", home=session_home)
    assert "/home/dev/.claude.json" not in [m.target for m in mounts]


def test_the_first_run_state_mounts_alias_claude_json_when_present(tmp_path, session_home):
    """An alias profile's `.claude.json` is mounted when present."""
    alias_dir = session_home / ".claude" / "gm"
    alias_dir.mkdir(parents=True)
    (alias_dir / ".claude.json").write_text("{}", encoding="utf-8")
    mounts = session_mounts(tmp_path / "c", tmp_path / "d", "dev", home=session_home, alias="gm")
    targets = [m.target for m in mounts]
    assert "/home/dev/.claude.json" in targets
    mount = next(m for m in mounts if m.target == "/home/dev/.claude.json")
    assert mount.source == str(alias_dir / ".claude.json")
    assert mount.options == "z"


def test_the_session_argv_with_alias_sets_env_vars(tmp_path, session_home):
    """When an alias is supplied, session_argv exports CLAUDE_CONFIG_DIR and XDG_CONFIG_HOME."""
    argv = session_argv(
        "devpod-devpods-agent:latest",
        root=tmp_path / "c",
        out_dir=tmp_path / "d",
        container_user="dev",
        stamp="20261024-173512",
        home=session_home,
        alias="gm",
    )
    assert "-e" in argv
    assert "CLAUDE_CONFIG_DIR=/home/dev/.claude/gm" in argv
    assert "XDG_CONFIG_HOME=/home/dev/.claude/gm/.config" in argv


def test_the_session_argv_hands_the_terminal_to_the_cli(tmp_path, session_home):
    argv = session_argv(
        "devpod-devpods-agent:latest",
        root=tmp_path / "containers",
        out_dir=tmp_path / "drop",
        container_user="dev",
        stamp="20261024-173512",
        home=session_home,
    )
    assert argv[:5] == ["podman", "run", "-it", "--rm", "--userns=keep-id"]
    # Interactive, so the terminal has to be described to it.
    assert "-e" in argv
    assert any(word.startswith("TERM=") for word in argv)
    # The drop is the working directory, overriding the image's /workspace.
    assert argv[argv.index("-w") + 1] == "/out"
    assert argv[-2:] == ["devpod-devpods-agent:latest", "claude"]


def test_the_session_container_is_named_per_run_so_two_devpods_cannot_collide(
    tmp_path, session_home
):
    """The stamp stands where a workspace name goes: one container per thing.

    And it survives the sanitiser unchanged, which is the only reason a
    timestamp can be used for this.
    """
    argv = session_argv(
        "devpod-devpods-agent:latest",
        root=tmp_path / "c",
        out_dir=tmp_path / "d",
        container_user="dev",
        stamp="20261024-173512",
        home=session_home,
    )
    assert argv[argv.index("--name") + 1] == "devpod-devpods-agent-20261024-173512"


def test_no_workspace_is_mounted_into_a_session(tmp_path, session_home):
    """This container's subject is the recipes, not anybody's code.

    A session that could see a workspace would be a session that could change
    one, and nothing about writing a Containerfile needs it.
    """
    argv = session_argv(
        "devpod-devpods-agent:latest",
        root=tmp_path / "c",
        out_dir=tmp_path / "d",
        container_user="dev",
        stamp="s",
        home=session_home,
    )
    assert WORKSPACE_TARGET not in " ".join(argv)
