"""Shared fixtures, and the one safety net the whole suite depends on.

`devpods.cli._exec` calls `os.execvp`, which REPLACES the running process. In a
test run that process is pytest. A test that reaches the exec path without
patching it would not fail -- it would turn the test runner into a `podman run`
and take the rest of the suite with it, which looks like a hang or a truncated
report rather than an error.

So `no_exec` is autouse: every test gets `os.execvp` replaced by a recorder, and
a test that wants to assert on the argv asks for `no_exec` itself -- it is the
list of calls -- instead of patching anything. Opting out is deliberate and has to be written.

`no_editor` is the same net for `services/editor.py`, which suspends the
interface and runs the reader's `$EDITOR` in the terminal. Unpatched, a test
that pressed that button would raise `SuspendNotSupported` under the headless
driver -- and would stop the suite inside an editor under a real one.

`no_session` is the third, for `services/agent.py`, and it is the one with the
worst failure: that seam suspends the interface and runs `podman run -it` on the
agent image. Unpatched it is `SuspendNotSupported` under the headless driver and
a container holding the test runner's terminal under a real one.

`no_seed` is the fourth, for `PodmanService.seed_home`. That one does not
suspend anything, which is exactly why it needs a net: on a box with podman it
would quietly succeed, start a container and copy an image's home into a
directory under `tmp_path`. It is patched on the CLASS rather than as a module
function because it is a method; `CannedPodman` overrides it on the subclass, so
the fake still records what it was asked to do and this stays a net under the
tests that do not use one.
"""

from __future__ import annotations

from pathlib import Path

import pytest

import devpods.core.settings as settings_module
from devpods.core.models import Outcome


@pytest.fixture(autouse=True)
def no_exec(monkeypatch):
    """Record every exec instead of performing one. Autouse; see the module docstring."""
    calls: list[list[str]] = []

    def recorder(file: str, argv: list[str]) -> None:
        calls.append([file, *argv])

    monkeypatch.setattr("devpods.cli.os.execvp", recorder)
    return calls


@pytest.fixture(autouse=True)
def no_editor(monkeypatch):
    """Record every editor launch instead of performing one. Autouse.

    The same net as `no_exec`, for the same reason: `services/editor.py`
    suspends the interface and runs `$EDITOR` in the terminal, and a test that
    reached it under the headless driver would raise `SuspendNotSupported` --
    or, under a real driver, stop the suite inside `vi`. A test that wants to
    assert on what was opened asks for `no_editor`, which IS the list of calls.
    """
    calls: list[list[str]] = []

    def recorder(app, argv: list[str], path) -> Outcome:
        calls.append([*argv, str(path)])
        return Outcome(ok=True, message=f"{path.name} was opened in {argv[0]}.")

    monkeypatch.setattr("devpods.services.editor.run_editor", recorder)
    return calls


@pytest.fixture(autouse=True)
def no_seed(monkeypatch):
    """Record every home seed instead of running one. Autouse; see above."""
    calls: list[list[str]] = []

    def recorder(self, argv: list[str]) -> Outcome:
        calls.append(list(argv))
        return Outcome(ok=True, message="copied the image's home")

    monkeypatch.setattr("devpods.services.engine.PodmanService.seed_home", recorder)
    return calls


@pytest.fixture(autouse=True)
def no_session(monkeypatch):
    """Record every agent session instead of running one. Autouse.

    The third net, and the one that matters most: unpatched, a test that pressed
    Start session would `podman run -it` the agent image with the test runner's
    terminal attached. A test that wants to assert on the argv asks for
    `no_session`, which IS the list of calls.
    """
    calls: list[list[str]] = []

    def recorder(app, argv: list[str]) -> Outcome:
        calls.append(list(argv))
        return Outcome(ok=True, message="the session ended; the drop was read.")

    monkeypatch.setattr("devpods.services.agent.run_session", recorder)
    return calls


@pytest.fixture
def session_writes(monkeypatch):
    """A session that writes a revision into the drop before it returns.

    The shape of every interesting agent test: what the drop holds afterwards
    is the only thing devpods knows about a session, so a fake that writes the
    file IS the fake. `returncode` stands in for a session that exited badly
    and wrote anyway, which the service has to read regardless.
    """

    def install(out_dir: Path, dev_env: str, text: str, *, ok: bool = True):
        calls: list[list[str]] = []

        def recorder(app, argv: list[str]) -> Outcome:
            calls.append(list(argv))
            target = out_dir / dev_env
            target.mkdir(parents=True, exist_ok=True)
            (target / "Containerfile").write_text(text, encoding="utf-8")
            if ok:
                return Outcome(ok=True, message="the session ended; the drop was read.")
            return Outcome(ok=False, message="the session exited 1; the drop was read anyway.")

        monkeypatch.setattr("devpods.services.agent.run_session", recorder)
        return calls

    return install


@pytest.fixture(autouse=True)
def isolated_settings(tmp_path, monkeypatch):
    """Point the settings file at tmp_path.

    `SETTINGS_PATH` is module-level precisely so this can happen. Without it a
    test that opens the app would read -- and `update_settings` would WRITE --
    the real `~/.config/devpods/settings.toml`, so running the suite would
    change which environment the user's own devpods opens on.
    """
    path = tmp_path / "settings" / "settings.toml"
    monkeypatch.setattr(settings_module, "SETTINGS_PATH", path)
    return path


@pytest.fixture
def root(tmp_path, monkeypatch) -> Path:
    """A DEVPODS_ROOT with two environments, one of which has workspaces.

    `ENV-B` is capitalised and `my project` has a space on purpose: those are
    the two cases where the host directory name and the OCI reference have to
    disagree, and where a path that went through the reference sanitiser would
    point at a directory that does not exist.
    """
    base = tmp_path / "containers"
    for env, workspaces in (("env-a", ["my project", "other"]), ("ENV-B", [])):
        directory = base / env
        (directory / "workspaces").mkdir(parents=True)
        (directory / "Containerfile").write_text("FROM debian:trixie-slim\n", encoding="utf-8")
        for workspace in workspaces:
            (directory / "workspaces" / workspace).mkdir()
    # A directory with no recipe in it is not an environment.
    (base / "not-an-env").mkdir()
    monkeypatch.setenv("DEVPODS_ROOT", str(base))
    return base


@pytest.fixture
def agent_base(tmp_path) -> Path:
    """The drop root an `AgentService` is handed instead of `<root>/devpods-agent/out`.

    Not created: the service makes it when a session is prepared, and a test
    that found it already there could not tell that it does.
    """
    return tmp_path / "agent-out"


@pytest.fixture
def root_with_agent(root) -> Path:
    """`root`, plus devpods' own environment already set up in it."""
    from devpods.core.agent import AGENT_ENV_NAME, agent_recipe, agent_spec
    from devpods.core.config import spec_to_toml

    spec = agent_spec()
    directory = root / AGENT_ENV_NAME
    (directory / "workspaces").mkdir(parents=True)
    (directory / "Containerfile").write_text(agent_recipe(spec), encoding="utf-8")
    (directory / "devpods.toml").write_text(spec_to_toml(spec), encoding="utf-8")
    return root
