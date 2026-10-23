"""Shared fixtures, and the one safety net the whole suite depends on.

`devpods.cli._exec` calls `os.execvp`, which REPLACES the running process. In a
test run that process is pytest. A test that reaches the exec path without
patching it would not fail -- it would turn the test runner into a `podman run`
and take the rest of the suite with it, which looks like a hang or a truncated
report rather than an error.

So `no_exec` is autouse: every test gets `os.execvp` replaced by a recorder, and
a test that wants to assert on the argv reads `exec_calls` instead of patching
anything. Opting out is deliberate and has to be written.
"""

from __future__ import annotations

from pathlib import Path

import pytest

import devpods.core.settings as settings_module


@pytest.fixture(autouse=True)
def no_exec(monkeypatch):
    """Record every exec instead of performing one. Autouse; see the module docstring."""
    calls: list[list[str]] = []

    def recorder(file: str, argv: list[str]) -> None:
        calls.append([file, *argv])

    monkeypatch.setattr("devpods.cli.os.execvp", recorder)
    return calls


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
