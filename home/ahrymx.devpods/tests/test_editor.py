"""Which editor the one door out of devpods opens, and what it says when there is none.

The whole point of `services/editor.py` is that it answers a *question* -- "is
there an editor, and what is it called?" -- before anything is run. The button
on the Containerfile page is drawn from that answer, and so is the message when
the press cannot do anything. So the resolution order is the thing under test
here, and the subprocess is almost an afterthought.

The order is `$VISUAL`, `$EDITOR`, then Debian's own answers (`sensible-editor`,
`editor`) and finally the editors a box has anyway. The two rules worth a test
each: a variable is honoured **as written**, flags included, because
`EDITOR="code -w"` is a real setting; and a variable naming something that is
not there is a **named reason**, never a silent fall through to `nano` -- the
reader who set it is the only person who can fix it, and they cannot fix what
they are not told.

`run_editor` is the suite's seam and is patched autouse by `tests/conftest.py`,
so the three tests that exercise it hold the real function, captured at import
before any fixture can replace the module attribute.

Mutants planted one at a time, the suite run, the file restored, the count
recorded. Baseline: **603 passing, 0 failing** -- the suite less
`test_installer.py`, which no mutant in a Python file can reach.

    editor.py: a variable naming nothing ends the search               9 failures
    editor.py: the whole variable, flags and all, has to be on PATH    3
    editor.py: a fallback is returned as the path which answered       3
    editor.py: $EDITOR is asked before $VISUAL                        2
    editor.py: a variable off PATH falls through to the fallbacks      2
    editor.py: nano is tried before the system editor                 2
    editor.py: the button is named after the whole command            1
    editor.py: a non-zero exit is reported as a success               1
    editor.py: the interface is not suspended                         1
    editor.py: the file is passed before the editor's own flags        1
    editor.py: an editor that cannot be run raises                    1
    editor.py: the strip-and-test before shlex.split is put back      0

**Nine for one `continue`** is the spread worth reading. Turning it into a
`break` ends the variable search at the first variable that names nothing --
which, on a box where `$EDITOR` is set and `$VISUAL` is not, is the *normal*
case: the search gives up before it reaches the variable that has the answer.
So it is not a corner the tests here had to go looking for; it is every test on
this page and the Containerfile page that names an editor and then expects to
be told about it.

**The zero is the reason a line is gone, not a hole.** `editor_command` used to
read the variable, strip it, test for empty, and then split it. `shlex.split`
answers `[]` for unset, for empty and for whitespace alike, so the strip and
the test said what the split already said. Putting them back changes no
assertion in the suite, and no input can tell the two spellings apart --
including `"   "` and `" ed "`, the two the strip was written for. So the row
is on record as the measurement that justified **deleting** the lines, which is
the other half of the rule: a measured zero is repaired by a test or by taking
the code away.

Three of these rows are about the door being a *question* before it is an act.
`a variable off PATH falls through to the fallbacks` is the mistake that hurts
most quietly -- somebody's `$EDITOR` is ignored, `nano` opens, and nothing says
why -- and the row beside it, `the whole variable, flags and all, has to be on
PATH`, is the opposite mistake: `EDITOR="code -w"` resolving to nothing because
`code -w` is not a file.
"""

from __future__ import annotations

from pathlib import Path

import pytest

import devpods.services.editor as editor_module
from devpods.services.editor import edit_file, editor_command, editor_name

#: The real thing, held before `no_editor` swaps the module attribute out.
real_run_editor = editor_module.run_editor


@pytest.fixture(autouse=True)
def no_variables(monkeypatch):
    """No editor comes from the box the suite runs on. Every test says its own."""
    monkeypatch.delenv("VISUAL", raising=False)
    monkeypatch.delenv("EDITOR", raising=False)


@pytest.fixture
def nothing_on_path(monkeypatch):
    """An empty PATH, so a fallback can only be found when a test puts it there."""
    monkeypatch.setattr(editor_module.shutil, "which", lambda name: None)


def only(*names: str):
    """A `which` that finds these names and nothing else."""
    return lambda name: f"/usr/bin/{name}" if name in names else None


class FakeApp:
    """An app whose `suspend()` records that it was entered."""

    def __init__(self):
        self.suspended = 0

    def suspend(self):
        app = self

        class Suspension:
            def __enter__(self):
                app.suspended += 1

            def __exit__(self, *_):
                return False

        return Suspension()


class Completed:
    def __init__(self, returncode: int):
        self.returncode = returncode


# -- which editor ------------------------------------------------------------


def test_visual_is_asked_before_editor(monkeypatch):
    # POSIX's own order: VISUAL is the full-screen editor, and a file is a
    # full-screen job. Both set is the only case that can tell them apart.
    monkeypatch.setenv("VISUAL", "nvim")
    monkeypatch.setenv("EDITOR", "ed")
    monkeypatch.setattr(editor_module.shutil, "which", only("nvim", "ed"))
    assert editor_command() == (["nvim"], None)


def test_editor_is_used_when_visual_is_not_set(monkeypatch):
    monkeypatch.setenv("EDITOR", "ed")
    monkeypatch.setattr(editor_module.shutil, "which", only("ed"))
    assert editor_command() == (["ed"], None)


def test_an_empty_variable_is_not_an_answer(monkeypatch):
    """`VISUAL=` is how a shell profile unsets one, and it names no editor.

    Treating it as an answer would be a reason -- "$VISUAL is set to , which is
    not on PATH" -- for something the reader did on purpose.
    """
    monkeypatch.setenv("VISUAL", "   ")
    monkeypatch.setenv("EDITOR", "ed")
    monkeypatch.setattr(editor_module.shutil, "which", only("ed"))
    assert editor_command() == (["ed"], None)


def test_a_variable_keeps_its_flags(monkeypatch):
    # `EDITOR="code -w"` is the setting that makes a GUI editor usable from a
    # terminal at all: without -w the command returns before the file is saved.
    monkeypatch.setenv("EDITOR", "code -w")
    monkeypatch.setattr(editor_module.shutil, "which", only("code"))
    assert editor_command() == (["code", "-w"], None)


def test_only_the_first_word_has_to_exist(monkeypatch):
    """`which` is asked about the program, never about the flags.

    A `-w` is not a file on PATH, and asking about the whole string would refuse
    every editor that takes an argument.
    """
    monkeypatch.setenv("EDITOR", "code -w --new-window")
    calls: list[str] = []

    def which(name: str):
        calls.append(name)
        return "/usr/bin/code" if name == "code" else None

    monkeypatch.setattr(editor_module.shutil, "which", which)
    assert editor_command() == (["code", "-w", "--new-window"], None)
    assert calls == ["code"]


def test_a_variable_off_path_is_a_named_reason(monkeypatch):
    """Not a fall through to nano, and not an exception either.

    The reason names the variable and the program, because those two facts are
    the whole of what the reader has to change.
    """
    monkeypatch.setenv("EDITOR", "mcedit")
    monkeypatch.setattr(editor_module.shutil, "which", only("nano", "vi"))
    argv, reason = editor_command()
    assert argv == []
    assert reason is not None
    assert "$EDITOR" in reason
    assert "mcedit" in reason
    assert "nano" not in reason


def test_visual_off_path_does_not_fall_through_to_editor(monkeypatch):
    # Same rule one variable up: a broken $VISUAL is a mistake to report, not a
    # reason to quietly use the other variable and leave somebody puzzled.
    monkeypatch.setenv("VISUAL", "mcedit")
    monkeypatch.setenv("EDITOR", "ed")
    monkeypatch.setattr(editor_module.shutil, "which", only("ed"))
    argv, reason = editor_command()
    assert argv == []
    assert reason is not None
    assert "$VISUAL" in reason


def test_with_no_variables_the_system_editor_wins(monkeypatch):
    """`sensible-editor` before `nano`, because it is what the reader configured.

    Debian's alternatives system is the box's own answer to this question. The
    plain names after it are only there for a box that has no answer.
    """
    monkeypatch.setattr(editor_module.shutil, "which", only("sensible-editor", "nano", "vi"))
    assert editor_command() == (["sensible-editor"], None)


def test_the_fallbacks_are_tried_in_order(monkeypatch):
    monkeypatch.setattr(editor_module.shutil, "which", only("nano", "vi"))
    assert editor_command() == (["nano"], None)
    monkeypatch.setattr(editor_module.shutil, "which", only("vi"))
    assert editor_command() == (["vi"], None)


def test_a_fallback_is_run_by_name(monkeypatch):
    # Not by the absolute path `which` answered with: the name is what the
    # button says and what the terminal would have run, and resolving it twice
    # is how a PATH change between the draw and the press gets ignored.
    monkeypatch.setattr(editor_module.shutil, "which", lambda name: f"/opt/weird/bin/{name}")
    argv, reason = editor_command()
    assert reason is None
    assert argv == ["sensible-editor"]


def test_a_box_with_nothing_says_what_to_do(nothing_on_path):
    """The one reason that is not about a mistake, so it has to be about a fix.

    `$EDITOR` is named because setting it is the answer that needs no root, and
    installing one is named because it is the answer when there is nothing to
    set it to.
    """
    argv, reason = editor_command()
    assert argv == []
    assert reason is not None
    assert "$EDITOR" in reason
    assert "nano" in reason


# -- what the button is called -----------------------------------------------


def test_the_name_is_the_program_without_its_path(monkeypatch):
    monkeypatch.setenv("EDITOR", "/usr/local/bin/nvim")
    monkeypatch.setattr(editor_module.shutil, "which", lambda name: name)
    assert editor_name() == "nvim"


def test_the_name_is_the_program_without_its_flags(monkeypatch):
    # "Open in code -w" is not a button label.
    monkeypatch.setenv("EDITOR", "code -w")
    monkeypatch.setattr(editor_module.shutil, "which", only("code"))
    assert editor_name() == "code"


def test_no_editor_has_no_name(nothing_on_path):
    assert editor_name() is None


# -- running it --------------------------------------------------------------


def test_a_press_with_no_editor_runs_nothing(nothing_on_path, no_editor, tmp_path):
    outcome = edit_file(FakeApp(), tmp_path / "Containerfile")
    assert not outcome.ok
    assert "$EDITOR" in outcome.message
    assert no_editor == []


def test_a_press_with_an_editor_hands_it_the_file(monkeypatch, no_editor, tmp_path):
    monkeypatch.setenv("EDITOR", "nano")
    monkeypatch.setattr(editor_module.shutil, "which", only("nano"))
    path = tmp_path / "Containerfile"
    outcome = edit_file(FakeApp(), path)
    assert outcome.ok
    assert no_editor == [["nano", str(path)]]


def test_the_interface_is_suspended_while_the_editor_has_the_terminal(monkeypatch, tmp_path):
    """Both programs drawing on one terminal is the failure this prevents.

    Textual owns the screen until it is told not to, so an editor started under
    a running app paints into a window being repainted over it.
    """
    app = FakeApp()
    inside: list[int] = []

    def run(argv, check=False):
        inside.append(app.suspended)
        return Completed(0)

    monkeypatch.setattr(editor_module.subprocess, "run", run)
    outcome = real_run_editor(app, ["nano"], tmp_path / "Containerfile")
    assert outcome.ok
    assert inside == [1]
    assert "nano" in outcome.message


def test_a_bad_exit_is_reported_and_is_not_a_failed_write(monkeypatch, tmp_path):
    """`:cq` in vim exits 1, and the file may well have been saved first.

    So the message says what happened and says the file was re-read: devpods
    has no way to know what the editor did, and claiming nothing was written
    would be a guess.
    """
    monkeypatch.setattr(editor_module.subprocess, "run", lambda argv, check=False: Completed(3))
    outcome = real_run_editor(FakeApp(), ["nano"], tmp_path / "Containerfile")
    assert not outcome.ok
    assert "3" in outcome.message
    assert "re-read" in outcome.message


def test_an_editor_that_cannot_be_run_is_a_report_not_a_traceback(monkeypatch, tmp_path):
    """Including the one case the headless driver gives us: suspending refused.

    A page is still on screen when this returns, so it has to return. The
    reader gets a notification naming the editor; the traceback goes to the log.
    """

    def explode(argv, check=False):
        raise OSError("Exec format error")

    monkeypatch.setattr(editor_module.subprocess, "run", explode)
    outcome = real_run_editor(FakeApp(), ["nano"], tmp_path / "Containerfile")
    assert not outcome.ok
    assert "nano" in outcome.message
    assert "Exec format error" in outcome.message


def test_the_path_reaches_the_editor_as_its_last_word(monkeypatch, tmp_path):
    # After the flags, which is where a file argument goes.
    seen: list[list[str]] = []
    monkeypatch.setattr(
        editor_module.subprocess,
        "run",
        lambda argv, check=False: (seen.append(argv), Completed(0))[1],
    )
    path = tmp_path / "Containerfile"
    real_run_editor(FakeApp(), ["code", "-w"], path)
    assert seen == [["code", "-w", str(path)]]


def test_a_relative_path_is_not_resolved_by_this_layer(monkeypatch, tmp_path):
    """The caller owns the path; this layer passes along what it was given.

    The page hands over `env.path / env.recipe_name`, which is already absolute,
    and a second resolution here would only differ when the process has moved.
    """
    seen: list[list[str]] = []
    monkeypatch.setattr(
        editor_module.subprocess,
        "run",
        lambda argv, check=False: (seen.append(argv), Completed(0))[1],
    )
    real_run_editor(FakeApp(), ["nano"], Path("Containerfile"))
    assert seen == [["nano", "Containerfile"]]
