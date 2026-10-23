"""devpods' own answers: the root to look in, and where you were last time.

Three assertions carry the whole file:

* **Reading never creates.** A machine that has never changed a setting has no
  file, and that is the state the defaults are for -- an installer that wrote
  one on first read would make `--status` on a fresh machine report a file the
  user never asked for.
* **`DEVPODS_ROOT` beats the file.** A one-off root can be exported for one run
  without the TUI writing it down. The file beats the built-in default.
* **A write re-reads first.** Two pages each changing one field must not undo
  each other, which is what happens when a writer serialises a copy it has been
  holding since the page opened.

`SETTINGS_PATH` is module-level so `conftest.py` can point it at `tmp_path`.
Without that redirection running this suite would rewrite the user's own
`~/.config/devpods/settings.toml` -- which is why the fixture is autouse.

Mutants planted one at a time, the suite run, the file restored, the count
recorded. Baseline: **431 passing, 0 failing** -- the Phase-3 suite less
`test_installer.py`, which no mutant in a Python file can reach. Phase 4 took
the suite to 475 and re-measured only the rows it added, so these are the
Phase-3 numbers: a count is a fact about a suite at a moment.

    settings.py: read_settings creates the file it could not read   2 failures
    settings.py: root_from_env ignored by resolve_root              2
    settings.py: update_settings serialises without re-reading      2
    paths.py: a blank DEVPODS_ROOT counts as an answer              1
    settings.py: a malformed file raises instead of defaulting      1
    settings.py: resolve_root stops expanding ~                     1
    settings.py: update_settings writes None over a value           1

`update_settings writes None over a value` measured **zero** until the test
asserted `outcome.ok`. pydantic refuses `None` for a `str` field, so the write
was abandoned, the stored value survived by accident, and the caller was told
the save had failed -- a test that only looked at the stored value could not
tell that apart from working correctly.
"""

from __future__ import annotations

from pathlib import Path

import devpods.core.settings as settings_module
from devpods.core.settings import read_settings, resolve_root, update_settings


def test_an_absent_file_is_the_defaults_and_stays_absent(isolated_settings, monkeypatch):
    monkeypatch.delenv("DEVPODS_ROOT", raising=False)
    settings = read_settings()
    assert settings.root == "~/Projects/containers"
    assert settings.last_env == ""
    assert not isolated_settings.exists()


def test_a_malformed_file_is_the_defaults_rather_than_a_crash(isolated_settings):
    isolated_settings.parent.mkdir(parents=True, exist_ok=True)
    isolated_settings.write_text("root = [unclosed", encoding="utf-8")
    assert read_settings().root == "~/Projects/containers"


def test_a_file_with_the_wrong_types_is_the_defaults(isolated_settings):
    isolated_settings.parent.mkdir(parents=True, exist_ok=True)
    isolated_settings.write_text("recheck_on_open = 'yes please'\n", encoding="utf-8")
    assert read_settings().recheck_on_open is True


def test_a_setting_round_trips(isolated_settings):
    assert update_settings(last_env="env-a").ok
    assert isolated_settings.is_file()
    assert read_settings().last_env == "env-a"


def test_two_changes_do_not_undo_each_other(isolated_settings):
    # Each call re-reads before it serialises. A writer holding a copy from
    # when its page opened would drop the other page's field.
    update_settings(last_env="env-a")
    update_settings(last_workspace="my project")
    settings = read_settings()
    assert (settings.last_env, settings.last_workspace) == ("env-a", "my project")


def test_none_means_leave_it_alone(isolated_settings):
    # The callers pass `name or ""`, and a None arriving from somewhere else
    # must not blank a remembered value.
    #
    # The `assert outcome.ok` is what makes this test bite: passing None
    # through measured zero without it, because pydantic refuses None for a
    # str, the write is abandoned, and the stored value survives by accident
    # while the caller is told the save failed.
    update_settings(last_env="env-a")
    outcome = update_settings(last_env=None, last_workspace="w")
    assert outcome.ok, outcome.detail
    settings = read_settings()
    assert settings.last_env == "env-a"
    assert settings.last_workspace == "w"


def test_an_empty_string_does_clear_a_value(isolated_settings):
    update_settings(last_env="env-a")
    update_settings(last_env="")
    assert read_settings().last_env == ""


def test_a_value_the_model_refuses_is_an_outcome_not_an_exception(isolated_settings):
    outcome = update_settings(recheck_on_open="maybe")
    assert not outcome.ok
    assert "refused" in outcome.message


def test_a_directory_that_cannot_be_written_is_an_outcome(isolated_settings, monkeypatch):
    monkeypatch.setattr(
        settings_module, "SETTINGS_PATH", Path("/proc/devpods-cannot-exist/settings.toml")
    )
    outcome = update_settings(last_env="x")
    assert not outcome.ok
    assert "could not save" in outcome.message


def test_the_environment_variable_beats_the_file(isolated_settings, monkeypatch):
    update_settings(root="/from/the/file")
    monkeypatch.setenv("DEVPODS_ROOT", "/from/the/variable")
    assert resolve_root() == Path("/from/the/variable")


def test_the_file_beats_the_built_in_default(isolated_settings, monkeypatch):
    monkeypatch.delenv("DEVPODS_ROOT", raising=False)
    update_settings(root="/from/the/file")
    assert resolve_root() == Path("/from/the/file")


def test_a_blank_variable_is_not_an_answer(isolated_settings, monkeypatch):
    # `DEVPODS_ROOT=` in a shell profile exports an empty string, which means
    # "unset" to anyone reading it and would otherwise resolve to Path(".").
    monkeypatch.setenv("DEVPODS_ROOT", "   ")
    update_settings(root="/from/the/file")
    assert resolve_root() == Path("/from/the/file")


def test_the_root_is_expanded_but_not_resolved(isolated_settings, monkeypatch):
    # A symlinked root is a legitimate way to put environments on another disk,
    # and resolving it would make every path the TUI shows differ from the one
    # the user typed.
    monkeypatch.delenv("DEVPODS_ROOT", raising=False)
    update_settings(root="~/elsewhere")
    assert resolve_root() == Path.home() / "elsewhere"
