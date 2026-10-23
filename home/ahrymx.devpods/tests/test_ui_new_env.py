"""The new-environment wizard: four steps, then two files and a directory.

What is being defended beyond "the modal opens":

* **Every dead end is a door.** Four pages used to say *make one somewhere
  else*, and the thing they pointed at -- `create_environment` -- had no caller
  in the interface at all. So the doors are tested as a set, by walking every
  page with an empty vault: a page that loses its button loses the only way in
  that it has.
* **The standing door.** A wizard you can reach only by having no environments
  is a wizard you can use once, so the Containerfile page keeps one with
  environments present.
* **`n` opens the wizard, and is still a letter.** It has to work from a page
  with nothing on it -- the state a first-time reader starts in, and the one
  where no button is reachable by tab -- and typing it into a field has to
  type it. Both halves are asserted. The second turns out to be Textual's
  guarantee rather than the binding's: a focused `Input`'s keys are dropped
  from the binding chain before anything is matched, so even `priority=True`
  cannot take the letter away. The table below has the measurement.
* **Nothing is written until Create.** Each refusal is checked on the step that
  can still fix it, the review is read from the same `_spec` the writer uses,
  and the vault is asserted empty right up to the press.
* **A failure keeps the answers.** Three screens of typing are not thrown away
  because the name was taken between the first step and the last; the dialog
  stays open with the reason on its own line.

The steps are shown and hidden rather than mounted on demand, so the tests read
`display` rather than counting widgets -- and that is also why `_spec` can be
read at any step: the values are still in the widgets that hold them.

Mutants planted one at a time, the suite run, the file restored, the count
recorded. Baseline: **516 passing, 0 failing** -- the suite less
`test_installer.py`, which no mutant in a Python file can reach.

    new_env.py:  every step shows at once                               8 failures
    new_env.py:  the last step advances off the end, never creating     6
    new_env.py:  a refusal is reported and the step advances anyway     6
    new_env.py:  the name is not checked                                4
    new_env.py:  the credentials chip does not reach the spec           2
    new_env.py:  the review is built from defaults, not the answers     2
    new_env.py:  escape no longer cancels                               2
    new_env.py:  Back goes nowhere                                      1
    new_env.py:  Back advances instead                                  1
    new_env.py:  the last step's button still says Next                 1
    new_env.py:  the case-insensitive collision is missed               1
    new_env.py:  an existing plain directory is accepted                1
    new_env.py:  a mount with one end is written                        1
    new_env.py:  a relative mount target is accepted                    1
    new_env.py:  the chips are read in sorted order, not drawing order  1
    new_env.py:  a failed create dismisses the wizard anyway            1
    new_env.py:  the name echo is not refreshed while typing            1
    app.py:      the shared button id is not handled                    6
    app.py:      the `n` binding is gone                                2
    app.py:      the wizard does not select what it made                1
    app.py:      the wizard lands nowhere                               1
    app.py:      the `n` binding takes priority over a text field       0

**Three measured zero, and two of them were guards that cannot run.** Reading
Textual's source to find out why is what this round's zeros bought:

* **`priority=True` on the `n` binding changes nothing**, and the row is left
  at zero because the mutant is equivalent. `Screen._binding_chain`
  (`textual/screen.py:408`) builds the chain from the focused widget's
  ancestors and then drops every key that widget says it consumes
  (`check_consume_key`), which for an `Input` is every printable character --
  and it does that **before** `App._check_bindings(key, priority=True)` walks
  it. So a letter bound on the app cannot be taken away from a text field,
  flag or no flag. `test_the_binding_does_not_take_n_away_from_a_field` stays,
  because what a reader needs defended is that `n` is a letter in every box in
  the program; it just cannot tell the flag from its absence.
* **The guard against a second wizard was deleted**, not repaired. A
  `ModalScreen` truncates the binding chain at itself
  (`_modal_binding_chain`, screen.py:449), so `n` never reaches the app while
  the wizard is up and the branch was unreachable.
  `test_a_second_n_does_not_stack_a_second_wizard` is kept as the statement of
  that fact, which is the only reason the guard could go.
* **A mount with one end** could not be seen through the buttons at all:
  `_mount_problem` refuses the step, so no screen can be left half filled.
  Tested as the function's own contract instead -- see
  `test_a_half_filled_mount_is_never_in_the_record` -- in the shape
  `test_containerfile.py` already uses for `rerendered`'s refusal.

Two rows at 1 that needed the fixture chosen rather than written: the
case-insensitive collision takes a name differing from `ENV-B` in case alone,
because any other name `create_environment` would refuse anyway one step
later; and the chips take a tick set whose drawing order is not alphabetical.
`TOOL_SETS` is drawn `build, python, node, search`, so any set without both
`python` and `node` in it reads the same either way.
"""

from __future__ import annotations

from pathlib import Path

import pytest
from fake_podman import CannedPodman
from textual.widgets import Button, Input, Label, Static
from ui_helpers import wait_built

from devpods.core.containerfile import MARKER_CLOSE, MARKER_OPEN, NEW_FILE_SKELETON
from devpods.ui.app import DevpodsApp
from devpods.ui.dialogs.new_env import NewEnvironmentDialog

SIZE = (140, 45)

#: Every page that draws a door onto the wizard. Four, not five: the Local
#: images page used to have one because its dead end was "no environment to
#: give a base image to", and that surface was removed -- the page is podman's
#: disk now and an empty root is not its problem.
DOORS = ("containerfile", "launch", "mounts", "updates")

#: The pages that keep the door when environments exist. Three of the four:
#: every environment section carries one, and Updates is a report whose door
#: is the empty-state card's.
STANDING = ("containerfile", "launch", "mounts")


@pytest.fixture
def bare(tmp_path, monkeypatch) -> Path:
    """A DEVPODS_ROOT that exists and holds nothing.

    Not the `root` fixture with its environments removed: the Updates door is
    drawn only when there are none, and a root that does not exist at all is a
    different page again -- discovery reports the reason and the Updates card
    shows it instead of the hint.
    """
    base = tmp_path / "containers"
    base.mkdir()
    monkeypatch.setenv("DEVPODS_ROOT", str(base))
    return base


def an_app(root, category="containerfile", **kwargs) -> DevpodsApp:
    app = DevpodsApp(root=root, initial_category=category, **kwargs)
    app.engine = CannedPodman()
    return app


async def open_wizard(app, pilot) -> NewEnvironmentDialog:
    """Open the wizard the way the app does, and wait for its first step."""
    app.action_new_environment()
    await pilot.pause()
    screen = app.screen
    assert isinstance(screen, NewEnvironmentDialog)
    return screen


def shown(dialog: NewEnvironmentDialog) -> list[int]:
    return [i for i in range(4) if dialog.query_one(f"#wizard-step-{i}").display]


def title_of(dialog: NewEnvironmentDialog) -> str:
    return str(dialog.query_one("#wizard-title", Label).render())


def error_of(dialog: NewEnvironmentDialog) -> str:
    return str(dialog.query_one("#wizard-error", Label).render())


def fill(dialog: NewEnvironmentDialog, widget_id: str, value: str) -> None:
    dialog.query_one(f"#{widget_id}", Input).value = value


async def press(dialog: NewEnvironmentDialog, pilot, selector: str) -> None:
    dialog.query_one(selector, Button).press()
    await pilot.pause()


async def advance(dialog: NewEnvironmentDialog, pilot, times: int = 1) -> None:
    for _ in range(times):
        await press(dialog, pilot, "#btn-wizard-next")


def chip(dialog: NewEnvironmentDialog, name: str) -> Button:
    for button in dialog.query(".tool-chip").results(Button):
        if button.name == name:
            return button
    raise AssertionError(f"no chip for {name}")


# -- the doors ---------------------------------------------------------------


@pytest.mark.parametrize("category", DOORS)
async def test_every_page_with_nothing_on_it_opens_the_wizard(bare, category):
    app = an_app(bare, category)
    async with app.run_test(size=SIZE) as pilot:
        view = await wait_built(app, pilot)
        buttons = [b.id for b in view.query(Button)]
        assert "btn-new-env" in buttons, f"{category} has no door onto the wizard"
        app.query_one("#btn-new-env", Button).press()
        await pilot.pause()
        assert isinstance(app.screen, NewEnvironmentDialog)


@pytest.mark.parametrize("category", STANDING)
async def test_a_page_with_an_environment_list_keeps_its_door(root, category):
    # The standing doors. Updates is the only one that is on an empty page
    # only: it has no environment section, so it has no actions row to sit in.
    app = an_app(root, category)
    async with app.run_test(size=SIZE) as pilot:
        view = await wait_built(app, pilot)
        assert "btn-new-env" in [b.id for b in view.query(Button)]
        app.query_one("#btn-new-env", Button).press()
        await pilot.pause()
        assert isinstance(app.screen, NewEnvironmentDialog)


async def test_the_n_binding_opens_the_wizard(bare):
    app = an_app(bare)
    async with app.run_test(size=SIZE) as pilot:
        await wait_built(app, pilot)
        await pilot.press("n")
        await pilot.pause()
        assert isinstance(app.screen, NewEnvironmentDialog)


async def test_the_binding_does_not_take_n_away_from_a_field(root):
    # The letter wins, and this is the assertion that says so -- it cannot say
    # why, because the reason is Textual's: a focused widget's consumed keys
    # leave the binding chain before any binding is matched, so `n` stays a
    # letter even with `priority=True` on it (measured; see the table above).
    # What would break this is a binding somewhere that is NOT a key the field
    # consumes being added to the same action, or the wizard being opened from
    # a key handler instead.
    # On the Launch page, whose workspace name is now the app's only field
    # outside a dialog apart from the Registry search. The Containerfile
    # page's answers moved into a window, so it has no field to focus.
    app = an_app(root, "launch")
    async with app.run_test(size=SIZE) as pilot:
        view = await wait_built(app, pilot)
        field = view.query_one("#input-new-workspace", Input)
        field.focus()
        field.value = ""
        await pilot.pause()
        await pilot.press("n")
        await pilot.pause()
        assert not isinstance(app.screen, NewEnvironmentDialog)
        assert field.value == "n"


async def test_a_second_n_does_not_stack_a_second_wizard(bare):
    """The fact that let `action_new_environment`'s own guard be deleted.

    A `ModalScreen` truncates the binding chain at itself, so the app's `n` is
    unreachable while the wizard is up. The guard that used to check for this
    measured zero; this is what keeps the fact asserted rather than assumed,
    and if Textual ever changed it the guard would have to come back.
    """
    app = an_app(bare)
    async with app.run_test(size=SIZE) as pilot:
        await wait_built(app, pilot)
        await pilot.press("n")
        await pilot.pause()
        await pilot.press("n")
        await pilot.pause()
        wizards = [s for s in app.screen_stack if isinstance(s, NewEnvironmentDialog)]
        assert len(wizards) == 1
        await pilot.press("escape")
        await pilot.pause()
        assert not isinstance(app.screen, NewEnvironmentDialog)


# -- moving between the steps ------------------------------------------------


async def test_one_step_shows_at_a_time_and_the_title_counts_them(bare):
    app = an_app(bare)
    async with app.run_test(size=SIZE) as pilot:
        dialog = await open_wizard(app, pilot)
        assert shown(dialog) == [0]
        assert "1 of 4" in title_of(dialog)
        assert "What it is called" in title_of(dialog)
        fill(dialog, "input-wizard-name", "thing")
        await advance(dialog, pilot)
        assert shown(dialog) == [1]
        assert "2 of 4" in title_of(dialog)
        await advance(dialog, pilot, 2)
        assert shown(dialog) == [3]
        assert "4 of 4" in title_of(dialog)


async def test_back_is_refused_on_the_first_step_and_keeps_the_answers(bare):
    app = an_app(bare)
    async with app.run_test(size=SIZE) as pilot:
        dialog = await open_wizard(app, pilot)
        assert dialog.query_one("#btn-wizard-back", Button).disabled
        fill(dialog, "input-wizard-name", "thing")
        fill(dialog, "input-wizard-workspace", "first")
        await advance(dialog, pilot)
        assert not dialog.query_one("#btn-wizard-back", Button).disabled
        fill(dialog, "input-wizard-base", "ubuntu:24.04")
        await press(dialog, pilot, "#btn-wizard-back")
        assert shown(dialog) == [0]
        assert dialog.query_one("#input-wizard-name", Input).value == "thing"
        assert dialog.query_one("#input-wizard-workspace", Input).value == "first"
        await advance(dialog, pilot)
        assert dialog.query_one("#input-wizard-base", Input).value == "ubuntu:24.04"


async def test_the_last_step_asks_to_create_rather_than_to_go_on(bare):
    app = an_app(bare)
    async with app.run_test(size=SIZE) as pilot:
        dialog = await open_wizard(app, pilot)
        fill(dialog, "input-wizard-name", "thing")
        next_button = dialog.query_one("#btn-wizard-next", Button)
        assert str(next_button.label) == "Next"
        await advance(dialog, pilot, 3)
        assert str(next_button.label) == "Create"
        assert next_button.variant == "success"


async def test_the_name_echo_says_what_the_directory_and_the_image_will_be(bare):
    # Both differ from what is typed, and both are names the reader meets
    # again -- in `podman images` and in the path they cd into.
    app = an_app(bare)
    async with app.run_test(size=SIZE) as pilot:
        dialog = await open_wizard(app, pilot)
        echo = dialog.query_one("#wizard-name-echo", Static)
        assert str(echo.render()) == ""
        dialog.query_one("#input-wizard-name", Input).value = "My Project"
        await pilot.pause()
        text = str(echo.render())
        assert "My_Project" in text
        assert "devpod-my_project:latest" in text


async def test_the_packages_line_names_what_arrives_whatever_is_ticked(bare):
    app = an_app(bare)
    async with app.run_test(size=SIZE) as pilot:
        dialog = await open_wizard(app, pilot)
        fill(dialog, "input-wizard-name", "thing")
        await advance(dialog, pilot)
        line = dialog.query_one("#wizard-packages", Static)
        assert "python3" in str(line.render())
        chip(dialog, "python").press()
        await pilot.pause()
        text = str(line.render())
        assert "python3" not in text
        # `ALWAYS_INSTALL` arrives whatever is ticked, which is the whole
        # reason this line is here: otherwise `git` gets asked for again below.
        assert "git" in text


# -- what it refuses, on the step that can still fix it ----------------------


async def test_a_nameless_environment_is_refused_and_the_step_stays(bare):
    app = an_app(bare)
    async with app.run_test(size=SIZE) as pilot:
        dialog = await open_wizard(app, pilot)
        await advance(dialog, pilot)
        assert shown(dialog) == [0]
        assert "name" in error_of(dialog).lower()


async def test_a_name_with_nothing_in_it_to_name_a_directory_after_is_refused(bare):
    app = an_app(bare)
    async with app.run_test(size=SIZE) as pilot:
        dialog = await open_wizard(app, pilot)
        fill(dialog, "input-wizard-name", "...")
        await advance(dialog, pilot)
        assert shown(dialog) == [0]
        assert "nothing in it" in error_of(dialog)


async def test_a_name_that_differs_only_in_case_is_refused(root):
    # The vault holds `ENV-B`, and `resolve` matches case-insensitively: both
    # names are the same environment, so the second create would fail on a
    # directory that exists -- three steps later.
    app = an_app(root)
    async with app.run_test(size=SIZE) as pilot:
        dialog = await open_wizard(app, pilot)
        fill(dialog, "input-wizard-name", "env-b")
        await advance(dialog, pilot)
        assert shown(dialog) == [0]
        assert "already exists" in error_of(dialog)


async def test_a_directory_that_is_not_an_environment_is_refused(root):
    # `not-an-env` holds no recipe, so discovery does not list it -- but the
    # directory is there, and writing into it would adopt whatever is in it.
    app = an_app(root)
    async with app.run_test(size=SIZE) as pilot:
        dialog = await open_wizard(app, pilot)
        fill(dialog, "input-wizard-name", "not-an-env")
        await advance(dialog, pilot)
        assert shown(dialog) == [0]
        assert "not an environment" in error_of(dialog)


async def test_a_mount_needs_both_ends_or_neither(bare):
    app = an_app(bare)
    async with app.run_test(size=SIZE) as pilot:
        dialog = await open_wizard(app, pilot)
        fill(dialog, "input-wizard-name", "thing")
        await advance(dialog, pilot, 2)
        assert shown(dialog) == [2]
        fill(dialog, "input-wizard-source", "$HOME/code")
        await advance(dialog, pilot)
        assert shown(dialog) == [2]
        assert "source and a target" in error_of(dialog)
        fill(dialog, "input-wizard-target", "/code")
        await advance(dialog, pilot)
        assert shown(dialog) == [3]


async def test_a_half_filled_mount_is_never_in_the_record(bare):
    """The guard inside `_spec`, tested through the promise it makes.

    Unreachable through the interface: `_mount_problem` refuses the step, so
    no screen can be left with one end of a mount filled in, and a mutant
    that wrote the half measured **zero** against every test that went through
    the buttons. It is checked here because this is the function that promises
    it -- everything written to a file comes from `_spec`, and a `Mount` with
    an empty target would reach `podman run -v 'x:'`.
    """
    app = an_app(bare)
    async with app.run_test(size=SIZE) as pilot:
        dialog = await open_wizard(app, pilot)
        fill(dialog, "input-wizard-name", "thing")
        await advance(dialog, pilot, 2)
        fill(dialog, "input-wizard-source", "$HOME/code")
        assert dialog._spec().mounts == []
        fill(dialog, "input-wizard-source", "")
        fill(dialog, "input-wizard-target", "/code")
        assert dialog._spec().mounts == []
        fill(dialog, "input-wizard-source", "$HOME/code")
        assert [m.spec for m in dialog._spec().mounts] == ["$HOME/code:/code:z"]


async def test_a_relative_mount_target_is_refused(bare):
    # podman takes a relative target as a NAMED VOLUME and mounts something
    # else entirely, so this is refused here rather than by the engine.
    app = an_app(bare)
    async with app.run_test(size=SIZE) as pilot:
        dialog = await open_wizard(app, pilot)
        fill(dialog, "input-wizard-name", "thing")
        await advance(dialog, pilot, 2)
        fill(dialog, "input-wizard-source", "$HOME/code")
        fill(dialog, "input-wizard-target", "code")
        await advance(dialog, pilot)
        assert shown(dialog) == [2]
        assert "absolute path" in error_of(dialog)


# -- the review --------------------------------------------------------------


async def test_the_review_says_what_will_be_written_and_nothing_is_yet(bare):
    app = an_app(bare)
    async with app.run_test(size=SIZE) as pilot:
        dialog = await open_wizard(app, pilot)
        fill(dialog, "input-wizard-name", "My Project")
        fill(dialog, "input-wizard-workspace", "first")
        await advance(dialog, pilot, 3)
        review = str(dialog.query_one("#wizard-review", Static).render())
        assert str(bare / "My_Project") in review
        assert "devpod-my_project:latest" in review
        assert "debian:trixie-slim" in review
        assert "python, search" in review
        assert "dev (the default)" in review
        assert "mounted when present" in review
        assert "first" in review
        assert list(bare.iterdir()) == []


async def test_the_review_reads_the_answers_rather_than_the_defaults(bare):
    app = an_app(bare)
    async with app.run_test(size=SIZE) as pilot:
        dialog = await open_wizard(app, pilot)
        fill(dialog, "input-wizard-name", "thing")
        await advance(dialog, pilot)
        fill(dialog, "input-wizard-base", "ubuntu:24.04")
        chip(dialog, "python").press()
        await advance(dialog, pilot)
        fill(dialog, "input-wizard-user", "coder")
        await press(dialog, pilot, "#btn-wizard-credentials")
        await advance(dialog, pilot)
        review = str(dialog.query_one("#wizard-review", Static).render())
        assert "ubuntu:24.04" in review
        assert "python" not in review
        assert "coder" in review
        assert "not mounted" in review


# -- creating ----------------------------------------------------------------


async def test_create_writes_the_recipe_the_answers_and_the_first_workspace(bare):
    app = an_app(bare)
    async with app.run_test(size=SIZE) as pilot:
        dialog = await open_wizard(app, pilot)
        fill(dialog, "input-wizard-name", "My Project")
        fill(dialog, "input-wizard-workspace", "first")
        await advance(dialog, pilot, 4)
        await pilot.pause()
        assert not isinstance(app.screen, NewEnvironmentDialog)

    made = bare / "My_Project"
    assert sorted(p.name for p in made.iterdir()) == [
        "Containerfile",
        "devpods.toml",
        "workspaces",
    ]
    assert [p.name for p in (made / "workspaces").iterdir()] == ["first"]
    toml = (made / "devpods.toml").read_text(encoding="utf-8")
    assert 'base = "debian:trixie-slim"' in toml
    assert '"python"' in toml and '"search"' in toml
    # The header is how a devpods toml is told from a hand-written one.
    assert toml.startswith("# devpods environment configuration.")


async def test_the_new_recipe_is_a_generated_block_and_a_region_left_to_hand(bare):
    app = an_app(bare)
    async with app.run_test(size=SIZE) as pilot:
        dialog = await open_wizard(app, pilot)
        fill(dialog, "input-wizard-name", "thing")
        await advance(dialog, pilot, 4)
        await pilot.pause()

    text = (bare / "thing" / "Containerfile").read_text(encoding="utf-8")
    # The block goes first because `FROM` has to, and the hand-written region
    # below it is comments: a new environment builds before anything is edited.
    assert text.index(MARKER_OPEN) < text.index(MARKER_CLOSE)
    assert text.index(MARKER_CLOSE) < text.index(NEW_FILE_SKELETON.splitlines()[0])
    below = text.split(MARKER_CLOSE, 1)[1]
    assert [line for line in below.splitlines() if line and not line.startswith("#")] == []
    assert "FROM debian:trixie-slim" in text


async def test_the_ticks_and_the_boxes_reach_the_file(bare):
    app = an_app(bare)
    async with app.run_test(size=SIZE) as pilot:
        dialog = await open_wizard(app, pilot)
        fill(dialog, "input-wizard-name", "thing")
        await advance(dialog, pilot)
        fill(dialog, "input-wizard-base", "ubuntu:24.04")
        fill(dialog, "input-wizard-apt", "htop, jq")
        # `node` before `build`, which is the opposite of the order they are
        # drawn in AND not alphabetical either: `python` is already ticked and
        # sits between them, so the list below can only come out right if it
        # was read off the chips in drawing order.
        chip(dialog, "node").press()
        chip(dialog, "build").press()
        await advance(dialog, pilot)
        fill(dialog, "input-wizard-user", "coder")
        await press(dialog, pilot, "#btn-wizard-credentials")
        fill(dialog, "input-wizard-source", "$HOME/code")
        fill(dialog, "input-wizard-target", "/code")
        fill(dialog, "input-wizard-options", "ro")
        await advance(dialog, pilot, 2)
        await pilot.pause()

    made = bare / "thing"
    toml = (made / "devpods.toml").read_text(encoding="utf-8")
    assert 'base = "ubuntu:24.04"' in toml
    assert 'container_user = "coder"' in toml
    assert "auto_mount_credentials = false" in toml
    assert 'source = "$HOME/code"' in toml
    assert 'target = "/code"' in toml
    assert 'options = "ro"' in toml
    recipe = (made / "Containerfile").read_text(encoding="utf-8")
    assert "FROM ubuntu:24.04" in recipe
    assert "nodejs" in recipe and "build-essential" in recipe
    assert "python3" in recipe
    assert "htop" in recipe and "jq" in recipe
    # Drawing order, not click order: two environments asked for the same sets
    # get the same file, so a diff between them says something.
    tools = toml.split("tools = [", 1)[1].split("]", 1)[0]
    assert [line.strip().strip('",') for line in tools.strip().splitlines()] == [
        "build",
        "python",
        "node",
        "search",
    ]


async def test_creating_lands_on_the_recipe_page_with_the_new_one_selected(bare):
    # The whole point of handing the Environment back: the caller's only job is
    # deciding where you end up, and the directory is not named what was typed.
    app = an_app(bare, "launch")
    async with app.run_test(size=SIZE) as pilot:
        await wait_built(app, pilot)
        dialog = await open_wizard(app, pilot)
        fill(dialog, "input-wizard-name", "My Project")
        await advance(dialog, pilot, 4)
        view = await wait_built(app, pilot)
        assert app.selected_env == "My_Project"
        assert app.query_one("#main-content").current == "containerfile"
        assert view is not None
        assert any("created My_Project" in n.message for n in app._notifications)


async def test_a_workspace_that_could_not_be_made_is_not_a_failure(bare):
    # The environment is there and it builds, and the Launch page makes
    # workspaces as its day job. Failing here would send the reader looking
    # for an environment that exists.
    app = an_app(bare)
    async with app.run_test(size=SIZE) as pilot:
        dialog = await open_wizard(app, pilot)
        fill(dialog, "input-wizard-name", "thing")
        fill(dialog, "input-wizard-workspace", "...")
        await advance(dialog, pilot, 4)
        await pilot.pause()
        assert not isinstance(app.screen, NewEnvironmentDialog)
        assert any("no first workspace" in (n.title or "") for n in app._notifications)

    assert (bare / "thing" / "Containerfile").is_file()
    assert list((bare / "thing" / "workspaces").iterdir()) == []


async def test_a_name_taken_after_the_first_step_keeps_the_wizard_open(bare):
    # The answers are on the screens behind the error line, and the usual
    # cause is one step back.
    app = an_app(bare)
    async with app.run_test(size=SIZE) as pilot:
        dialog = await open_wizard(app, pilot)
        fill(dialog, "input-wizard-name", "thing")
        fill(dialog, "input-wizard-base", "ubuntu:24.04")
        await advance(dialog, pilot, 3)
        (bare / "thing").mkdir()
        await advance(dialog, pilot)
        assert isinstance(app.screen, NewEnvironmentDialog)
        assert "already exists" in error_of(dialog)
        await press(dialog, pilot, "#btn-wizard-back")
        await press(dialog, pilot, "#btn-wizard-back")
        assert dialog.query_one("#input-wizard-base", Input).value == "ubuntu:24.04"

    assert list((bare / "thing").iterdir()) == []


@pytest.mark.parametrize("answer", ["escape", "cancel"])
async def test_leaving_the_wizard_writes_nothing(bare, answer):
    app = an_app(bare)
    async with app.run_test(size=SIZE) as pilot:
        dialog = await open_wizard(app, pilot)
        fill(dialog, "input-wizard-name", "thing")
        await advance(dialog, pilot, 3)
        if answer == "escape":
            await pilot.press("escape")
        else:
            await press(dialog, pilot, "#btn-wizard-cancel")
        await pilot.pause()
        assert not isinstance(app.screen, NewEnvironmentDialog)
        assert app.selected_env is None or app.selected_env != "thing"

    assert list(bare.iterdir()) == []
