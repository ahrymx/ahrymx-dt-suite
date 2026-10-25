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

One row at 1 needed the fixture chosen rather than written: the
case-insensitive collision takes a name differing from `ENV-B` in case alone,
because any other name `create_environment` would refuse anyway one step
later. A second one did the same -- `the chips are read in sorted order, not
drawing order`, which needed a tick set whose drawing order was not
alphabetical -- and it went away with the tool-set chips in round 5. The chip
left on the step is a single toggle, so there is no order to get wrong.

**Round 4's three** are the base image becoming a list. Measured against
**614**.

    new_env.py: the wizard writes the default, not the chosen base  2 failures
    new_env.py: the base list offers a blank row                    1
    new_env.py: the wizard starts on no base in particular           0

**The zero is an equivalent mutant, and only under the list's order.** A
`Select` with `allow_blank=False` starts on its first option, and the first
option is `DEFAULT_BASE_IMAGE` -- so dropping `value=DEFAULT_BASE_IMAGE`
changes nothing today. It is kept rather than deleted because the thing it
agrees with is the *order of a tuple in another module*: put
`debian:bookworm-slim` first in `SUPPORTED_BASES` and the wizard without that
argument would open on bookworm, which
`test_the_wizard_offers_the_bases_devpods_renders_for_and_starts_on_one`
asserts against by name. The test is not vacuous; the mutant is invisible to
it. That is the one case where a zero buys an argument for keeping a line: the
line says what the wizard means, and the day the list is reordered it is the
difference between the default and whatever is now at the top.

`allow_blank` is the other half of the same field and it bites, because a blank
row is a base of `""`, which renders `FROM ` and fails at step one -- the
failure the whole round is about, arriving by a different door.

**Round 6's six** are the route split: the steps stopped being positions and
became names, and a second route of a different length hangs off two chips on
the step that was already there. Measured against **769**.

    new_env.py: the chips do not switch the route                9 failures
    new_env.py: the revision is written verbatim                 3
    new_env.py: the AI route is offered with no agent image      2
    new_env.py: the reserved name is not checked                 1
    new_env.py: Create is not refused with an empty drop         1
    new_env.py: switching route keeps the step index         0 -> 1

**The nine is the id rename paying for itself.** A chip that does not switch
`_route` leaves the reader on the manual route while the chips say otherwise,
and because `shown()` now reads step **ids** rather than `range(4)`, every test
that walks a route sees it. Under the old positional spine the same mistake
would have shown up as "step 1 of 3 is the image step", which is a sentence no
assertion was making.

**The zero is a guard no gesture can reach, repaired as a contract.** Both
routes start on the name step, so `_step` is already 0 whenever a chip can be
pressed, and dropping the reset changed nothing a reader can do. What the line
is standing in front of is an index into a route that just changed length -- on
the AI route, a step that does not exist -- so it is kept and asserted by
calling `_choose_route` from the run step, the way `_mount_problem` and
`applied_recipe` are tested as functions rather than through buttons.

**One claim this round deliberately does not make.** `reserved_name_problem`
takes the **directory** that would be created rather than what was typed, and
that is not measurable from the wizard: `workspace_dirname` never turns
anything else into `devpods-agent` -- a space becomes `_`, and so does
punctuation -- so both spellings of the check agree on every string this box
can produce. The test asserts the half that is visible, which is that the
refusal is case-insensitive, and says so.

**Round 7's two** are the fourth door, and one of them is planted in this
file rather than in the package. Measured against **801**.

    views/stats.py: the empty vault card loses its wizard door   2
    test_ui_new_env.py: DOORS names a page id the app has lost   0

**A page id in a test is a string the navigator will forgive.** `DOORS` still
read `"updates"` after round 7 renamed that page, and nothing failed:
`resolve_domain_and_subcat` answers an unknown id with the first page of the
first domain, so `test_every_page_with_nothing_on_it_opens_the_wizard` walked
Launch twice and never opened the fourth door at all. The zero above is the
measurement of that -- a mutant against this file's own constant, which is the
only place the blind spot lives. With the id corrected, taking the door off the
statistics page's empty card costs 2: this file's walk, and the statistics
page's own assertion that an empty vault offers a way out. **A parametrised
walk over page ids needs a mutant on the list of ids, not only on the pages.**

**Round 5's one** is the package field, which in this window is the step's own
summary of itself. Measured against **623**.

    new_env.py: the packages line waits for the next step  1 failure

The wizard's box is for the packages that arrive *on top of* the four
`ALWAYS_INSTALL` names, and the line under it is the only place that sum is
shown before the environment exists. With the tool-set chips gone it is also
the only thing on the step that answers a keystroke, which is why it is
measured here rather than left to the review step: a review that is right about
a field nobody got feedback from is a review of a guess.
"""

from __future__ import annotations

from pathlib import Path

import pytest
from fake_podman import CannedPodman
from textual.widgets import Button, DataTable, Input, Label, Select, Static
from ui_helpers import wait_built

from devpods.core.agent import AGENT_ENV_NAME
from devpods.core.containerfile import (
    MARKER_CLOSE,
    MARKER_OPEN,
    NEW_FILE_SKELETON,
    SUPPORTED_BASES,
)
from devpods.core.models import DEFAULT_BASE_IMAGE
from devpods.ui.app import DevpodsApp
from devpods.ui.dialogs import new_env
from devpods.ui.dialogs.new_env import NewEnvironmentDialog

SIZE = (140, 45)

#: Every page that draws a door onto the wizard. Four, not five: the Local
#: images page used to have one because its dead end was "no environment to
#: give a base image to", and that surface was removed -- the page is podman's
#: disk now and an empty root is not its problem.
#:
#: `"updates"` stood here until round 7 renamed that page, and the rename was
#: invisible: `resolve_domain_and_subcat` answers an unknown id with the first
#: page of the first domain, so this walked Launch twice and never opened the
#: fourth door at all. **A page id in a test is a string the navigator will
#: silently forgive.**
DOORS = ("containerfile", "launch", "mounts", "stats")

#: The pages that keep the door when environments exist. Three of the four:
#: every environment section carries one, and Statistics is a report whose
#: door is the empty-state card's.
STANDING = ("containerfile", "launch", "mounts")


@pytest.fixture
def bare(tmp_path, monkeypatch) -> Path:
    """A DEVPODS_ROOT that exists and holds nothing.

    Not the `root` fixture with its environments removed: the Statistics
    page's door is drawn only when there are none, and a root that does not
    exist at all is a different page again -- discovery reports the reason and
    that card shows it instead of the hint.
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


def shown(dialog: NewEnvironmentDialog) -> list[str]:
    """Which steps are visible, by id.

    Ids, not indices: the wizard has two routes of different lengths, so an
    index means a different question on each -- and the union of the steps is
    composed either way, which is what makes "exactly one is showing" the
    thing worth asserting.
    """
    return [
        step.id
        for step in new_env._ALL_STEPS
        if dialog.query_one(f"#wizard-step-{step.id}").display
    ]


def title_of(dialog: NewEnvironmentDialog) -> str:
    return str(dialog.query_one("#wizard-title", Label).render())


def error_of(dialog: NewEnvironmentDialog) -> str:
    return str(dialog.query_one("#wizard-error", Label).render())


def fill(dialog: NewEnvironmentDialog, widget_id: str, value: str) -> None:
    dialog.query_one(f"#{widget_id}", Input).value = value


def choose_base(dialog: NewEnvironmentDialog, value: str) -> None:
    """The base is a list, not a box, so `fill` cannot answer this one."""
    dialog.query_one("#select-wizard-base", Select).value = value


def base_of(dialog: NewEnvironmentDialog) -> str:
    return str(dialog.query_one("#select-wizard-base", Select).value)


async def press(dialog: NewEnvironmentDialog, pilot, selector: str) -> None:
    dialog.query_one(selector, Button).press()
    await pilot.pause()


async def advance(dialog: NewEnvironmentDialog, pilot, times: int = 1) -> None:
    for _ in range(times):
        await press(dialog, pilot, "#btn-wizard-next")


def chip(dialog: NewEnvironmentDialog, name: str) -> Button:
    for button in dialog.query(".chip").results(Button):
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
    # The standing doors. Statistics is the only one that is on an empty page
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
        assert shown(dialog) == ["name"]
        assert "1 of 4" in title_of(dialog)
        assert "What it is called" in title_of(dialog)
        fill(dialog, "input-wizard-name", "thing")
        await advance(dialog, pilot)
        assert shown(dialog) == ["image"]
        assert "2 of 4" in title_of(dialog)
        await advance(dialog, pilot, 2)
        assert shown(dialog) == ["review"]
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
        choose_base(dialog, "debian:bookworm-slim")
        await press(dialog, pilot, "#btn-wizard-back")
        assert shown(dialog) == ["name"]
        assert dialog.query_one("#input-wizard-name", Input).value == "thing"
        assert dialog.query_one("#input-wizard-workspace", Input).value == "first"
        await advance(dialog, pilot)
        assert base_of(dialog) == "debian:bookworm-slim"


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


async def test_the_packages_line_names_what_arrives_whatever_is_typed(bare):
    app = an_app(bare)
    async with app.run_test(size=SIZE) as pilot:
        dialog = await open_wizard(app, pilot)
        fill(dialog, "input-wizard-name", "thing")
        await advance(dialog, pilot)
        line = dialog.query_one("#wizard-packages", Static)
        # `ALWAYS_INSTALL` arrives whatever is typed, which is the whole
        # reason this line is here: otherwise `git` gets asked for again in
        # the box above it.
        assert "git" in str(line.render())
        assert "python3" not in str(line.render())
        fill(dialog, "input-wizard-apt", "python3")
        await pilot.pause()
        text = str(line.render())
        assert "python3" in text
        assert "git" in text


async def test_the_wizard_offers_the_bases_devpods_renders_for_and_starts_on_one(bare):
    """A new environment cannot be created on a base devpods has no template for.

    The wizard is the one writer with no existing file to respect, so its list
    is `SUPPORTED_BASES` exactly -- there is no off-list row to carry here --
    and it starts on the default rather than on nothing, because a blank base
    would be a refusal on a question whose answer is almost always the same.
    """
    app = an_app(bare)
    async with app.run_test(size=SIZE) as pilot:
        dialog = await open_wizard(app, pilot)
        fill(dialog, "input-wizard-name", "thing")
        await advance(dialog, pilot)
        assert not dialog.query("#input-wizard-base")
        select = dialog.query_one("#select-wizard-base", Select)
        assert [value for _, value in select._options] == list(SUPPORTED_BASES)
        assert base_of(dialog) == DEFAULT_BASE_IMAGE


# -- what it refuses, on the step that can still fix it ----------------------


async def test_a_nameless_environment_is_refused_and_the_step_stays(bare):
    app = an_app(bare)
    async with app.run_test(size=SIZE) as pilot:
        dialog = await open_wizard(app, pilot)
        await advance(dialog, pilot)
        assert shown(dialog) == ["name"]
        assert "name" in error_of(dialog).lower()


async def test_a_name_with_nothing_in_it_to_name_a_directory_after_is_refused(bare):
    app = an_app(bare)
    async with app.run_test(size=SIZE) as pilot:
        dialog = await open_wizard(app, pilot)
        fill(dialog, "input-wizard-name", "...")
        await advance(dialog, pilot)
        assert shown(dialog) == ["name"]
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
        assert shown(dialog) == ["name"]
        assert "already exists" in error_of(dialog)


async def test_a_directory_that_is_not_an_environment_is_refused(root):
    # `not-an-env` holds no recipe, so discovery does not list it -- but the
    # directory is there, and writing into it would adopt whatever is in it.
    app = an_app(root)
    async with app.run_test(size=SIZE) as pilot:
        dialog = await open_wizard(app, pilot)
        fill(dialog, "input-wizard-name", "not-an-env")
        await advance(dialog, pilot)
        assert shown(dialog) == ["name"]
        assert "not an environment" in error_of(dialog)


async def test_a_mount_needs_both_ends_or_neither(bare):
    app = an_app(bare)
    async with app.run_test(size=SIZE) as pilot:
        dialog = await open_wizard(app, pilot)
        fill(dialog, "input-wizard-name", "thing")
        await advance(dialog, pilot, 2)
        assert shown(dialog) == ["run"]
        fill(dialog, "input-wizard-source", "$HOME/code")
        await advance(dialog, pilot)
        assert shown(dialog) == ["run"]
        assert "source and a target" in error_of(dialog)
        fill(dialog, "input-wizard-target", "/code")
        await advance(dialog, pilot)
        assert shown(dialog) == ["review"]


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
        assert shown(dialog) == ["run"]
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
        choose_base(dialog, "debian:bookworm-slim")
        fill(dialog, "input-wizard-apt", "htop")
        await advance(dialog, pilot)
        fill(dialog, "input-wizard-user", "coder")
        await press(dialog, pilot, "#btn-wizard-credentials")
        await advance(dialog, pilot)
        review = str(dialog.query_one("#wizard-review", Static).render())
        assert "debian:bookworm-slim" in review
        assert "htop" in review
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
    # An environment asked for nothing in particular gets nothing in
    # particular: the four standing packages are the Containerfile's, not an
    # answer, so the record of the answers is an empty list.
    assert "apt_packages = []" in toml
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


async def test_the_boxes_reach_the_file(bare):
    app = an_app(bare)
    async with app.run_test(size=SIZE) as pilot:
        dialog = await open_wizard(app, pilot)
        fill(dialog, "input-wizard-name", "thing")
        await advance(dialog, pilot)
        choose_base(dialog, "debian:bookworm-slim")
        # Not alphabetical and not sorted: the file is read and diffed by a
        # person, so the list has to come out in the order it was typed.
        fill(dialog, "input-wizard-apt", "nodejs, htop, jq")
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
    assert 'base = "debian:bookworm-slim"' in toml
    assert 'container_user = "coder"' in toml
    assert "auto_mount_credentials = false" in toml
    assert 'source = "$HOME/code"' in toml
    assert 'target = "/code"' in toml
    assert 'options = "ro"' in toml
    recipe = (made / "Containerfile").read_text(encoding="utf-8")
    assert "FROM debian:bookworm-slim" in recipe
    assert "nodejs" in recipe and "htop" in recipe and "jq" in recipe
    packages = toml.split("apt_packages = [", 1)[1].split("]", 1)[0]
    assert [line.strip().strip('",') for line in packages.strip().splitlines()] == [
        "nodejs",
        "htop",
        "jq",
    ]
    assert "tools" not in toml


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
        choose_base(dialog, "debian:bookworm-slim")
        await advance(dialog, pilot, 3)
        (bare / "thing").mkdir()
        await advance(dialog, pilot)
        assert isinstance(app.screen, NewEnvironmentDialog)
        assert "already exists" in error_of(dialog)
        await press(dialog, pilot, "#btn-wizard-back")
        await press(dialog, pilot, "#btn-wizard-back")
        assert base_of(dialog) == "debian:bookworm-slim"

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


# -- round 6: the two routes -------------------------------------------------


@pytest.fixture(autouse=True)
def wizard_drop(tmp_path, monkeypatch) -> Path:
    """Where a session started from the wizard would write.

    Autouse, and not optional: `AgentService` otherwise answers from
    `$XDG_DATA_HOME`, so a wizard test would read -- and `prepare` would write
    -- the drop belonging to the box the suite runs on.
    """
    where = tmp_path / "wizard-drop"
    monkeypatch.setattr("devpods.services.agent.agent_out_dir", lambda: where)
    return where


def an_agent_app(root, category="containerfile") -> DevpodsApp:
    """An app whose agent environment is there and built, so the AI route is open."""
    app = DevpodsApp(root=root, initial_category=category)
    app.engine = CannedPodman(images_built=(f"devpod-{AGENT_ENV_NAME}:latest",))
    return app


def route_reason(dialog: NewEnvironmentDialog) -> str:
    return str(dialog.query_one("#wizard-route-reason", Static).render())


async def test_the_wizard_opens_on_the_manual_route(root_with_agent):
    """Four steps, as it always had.

    The fork costs the manual route nothing but two chips on a step it already
    draws -- which is why it is not a screen of its own.
    """
    app = an_agent_app(root_with_agent)
    async with app.run_test(size=SIZE) as pilot:
        dialog = await open_wizard(app, pilot)
        assert dialog._route == new_env.MANUAL
        assert shown(dialog) == ["name"]
        assert "1 of 4" in title_of(dialog)


async def test_the_ai_chip_switches_which_questions_come_next(root_with_agent):
    app = an_agent_app(root_with_agent)
    async with app.run_test(size=SIZE) as pilot:
        dialog = await open_wizard(app, pilot)
        await press(dialog, pilot, "#btn-wizard-route-ai")
        assert dialog._route == new_env.AI
        assert shown(dialog) == ["name"]
        assert "1 of 3" in title_of(dialog)
        assert "create with AI" in str(
            dialog.query_one("#btn-wizard-route-ai", Button).label
        )


async def test_each_route_shows_its_own_steps_in_order_and_only_its_own(root_with_agent):
    """The union is composed once and hidden, so this is about `display`.

    And it is the assertion the id rename was for: an index means a different
    question on each route, so the sequence has to be read by name.
    """
    app = an_agent_app(root_with_agent)
    async with app.run_test(size=SIZE) as pilot:
        dialog = await open_wizard(app, pilot)
        fill(dialog, "input-wizard-name", "thing")
        seen = [shown(dialog)]
        for _ in range(3):
            await advance(dialog, pilot)
            seen.append(shown(dialog))
        assert seen == [["name"], ["image"], ["run"], ["review"]]

        await press(dialog, pilot, "#btn-wizard-back")
        await press(dialog, pilot, "#btn-wizard-back")
        await press(dialog, pilot, "#btn-wizard-back")
        await press(dialog, pilot, "#btn-wizard-route-ai")
        fill(dialog, "input-wizard-wanted", "rust")
        ai_seen = [shown(dialog)]
        for _ in range(1):
            await advance(dialog, pilot)
            ai_seen.append(shown(dialog))
        assert ai_seen == [["name"], ["brief"]]


async def test_switching_route_starts_the_new_one_at_its_first_step(root_with_agent):
    """Both routes start on the name step, which is where the reader is.

    Asserted as `_choose_route`'s own contract, from a step the chips are not
    drawn on, because through the chips it cannot be seen: they live on the
    name step, so `_step` is already 0 whenever one can be pressed, and
    dropping the reset measured **zero** against every gesture a reader can
    make. What the line is standing in front of is an index into a route that
    just changed length -- on the shorter route, a step that does not exist --
    so it is kept, and this is the test that can tell it from its absence.
    """
    app = an_agent_app(root_with_agent)
    async with app.run_test(size=SIZE) as pilot:
        dialog = await open_wizard(app, pilot)
        fill(dialog, "input-wizard-name", "thing")
        await advance(dialog, pilot, 2)
        assert shown(dialog) == ["run"]
        dialog._choose_route(new_env.AI)
        await pilot.pause()
        assert dialog._step == 0
        assert shown(dialog) == ["name"]


async def test_with_no_agent_image_the_ai_chip_is_drawn_disabled_with_the_reason(
    root_with_agent,
):
    """Named before it is offered, and the reason says where to fix it.

    The Agent page is the one that builds the image, so the refusal points
    there rather than describing a state.
    """
    app = DevpodsApp(root=root_with_agent, initial_category="containerfile")
    app.engine = CannedPodman(images_built=())
    async with app.run_test(size=SIZE) as pilot:
        dialog = await open_wizard(app, pilot)
        assert dialog.query_one("#btn-wizard-route-ai", Button).disabled
        assert "not built yet" in route_reason(dialog)
        assert not dialog.query_one("#btn-wizard-route-manual", Button).disabled


async def test_with_no_agent_environment_the_reason_names_the_page_that_makes_one(root):
    app = an_app(root)
    async with app.run_test(size=SIZE) as pilot:
        dialog = await open_wizard(app, pilot)
        assert dialog.query_one("#btn-wizard-route-ai", Button).disabled
        assert AGENT_ENV_NAME in route_reason(dialog)


async def test_the_reserved_name_is_refused_however_it_is_cased(root_with_agent):
    """devpods' own environment is not a name a reader may take.

    Refused on the step that can still fix it, in the one sentence that also
    says where that environment comes from instead.

    Cased, because that is the half of the rule the wizard can see. The other
    half -- that the check reads the **directory** that would be made rather
    than what was typed -- is not observable from here: `workspace_dirname`
    never turns anything else into `devpods-agent` (a space becomes `_`, and
    punctuation does too), so the two spellings of the check agree on every
    input this box can produce. It is asserted as the function's own contract
    in `test_agent.py`, the shape `_mount_problem` already uses.
    """
    app = an_agent_app(root_with_agent)
    async with app.run_test(size=SIZE) as pilot:
        dialog = await open_wizard(app, pilot)
        fill(dialog, "input-wizard-name", "DEVPODS-AGENT")
        await advance(dialog, pilot)
        assert shown(dialog) == ["name"]
        assert AGENT_ENV_NAME in error_of(dialog)
        assert "Agent page" in error_of(dialog)


async def test_the_brief_step_states_the_defaults_rather_than_asking_again(root_with_agent):
    """Decision 4: the conversation is where the detail goes.

    This route never shows the image or run steps, so the brief step says what
    the hidden widgets still hold -- and the answers window is where they
    change afterwards.
    """
    app = an_agent_app(root_with_agent)
    async with app.run_test(size=SIZE) as pilot:
        dialog = await open_wizard(app, pilot)
        fill(dialog, "input-wizard-name", "thing")
        await press(dialog, pilot, "#btn-wizard-route-ai")
        await advance(dialog, pilot)
        assert shown(dialog) == ["brief"]
        stated = str(dialog.query_one("#wizard-brief-base", Static).render())
        assert DEFAULT_BASE_IMAGE in stated
        assert len(dialog.query("#select-wizard-base")) == 1  # composed, not shown


async def test_the_brief_step_refuses_an_empty_sentence(root_with_agent):
    app = an_agent_app(root_with_agent)
    async with app.run_test(size=SIZE) as pilot:
        dialog = await open_wizard(app, pilot)
        fill(dialog, "input-wizard-name", "thing")
        await press(dialog, pilot, "#btn-wizard-route-ai")
        await advance(dialog, pilot)
        await advance(dialog, pilot)
        assert shown(dialog) == ["brief"]
        assert "what this environment is for" in error_of(dialog).lower()


async def test_the_drop_step_shows_the_command_before_a_session_runs(root_with_agent):
    app = an_agent_app(root_with_agent)
    async with app.run_test(size=SIZE) as pilot:
        dialog = await open_wizard(app, pilot)
        fill(dialog, "input-wizard-name", "thing")
        await press(dialog, pilot, "#btn-wizard-route-ai")
        await advance(dialog, pilot)
        fill(dialog, "input-wizard-wanted", "rust")
        await advance(dialog, pilot)
        assert shown(dialog) == ["drop"]
        assert "podman run" in str(dialog.query_one("#wizard-drop-state", Static).render())


async def test_create_is_refused_until_something_came_back(root_with_agent, no_session):
    """A session that talked about a recipe and did not write one.

    Which is the likeliest failure of the whole route, so the refusal names the
    path the session was told to write, and nothing is created.
    """
    app = an_agent_app(root_with_agent)
    async with app.run_test(size=SIZE) as pilot:
        dialog = await open_wizard(app, pilot)
        fill(dialog, "input-wizard-name", "thing")
        await press(dialog, pilot, "#btn-wizard-route-ai")
        await advance(dialog, pilot)
        fill(dialog, "input-wizard-wanted", "rust")
        await advance(dialog, pilot)
        await press(dialog, pilot, "#btn-wizard-session")
        await advance(dialog, pilot)
        assert isinstance(app.screen, NewEnvironmentDialog)
        assert "Nothing came back" in error_of(dialog)
        assert "/out/thing/Containerfile" in error_of(dialog)
        assert not (root_with_agent / "thing").exists()


async def test_a_session_fills_the_drop_step_and_create_writes_the_environment(
    root_with_agent, wizard_drop, session_writes
):
    """The whole route, end to end, with the session faked at the seam.

    What it asserts is the handover: a revision devpods did not write becomes
    an environment devpods did, and the block in it is devpods'.
    """
    session_writes(wizard_drop, "thing", "FROM debian:trixie-slim\nRUN echo agentic\n")
    app = an_agent_app(root_with_agent)
    async with app.run_test(size=SIZE) as pilot:
        dialog = await open_wizard(app, pilot)
        fill(dialog, "input-wizard-name", "thing")
        await press(dialog, pilot, "#btn-wizard-route-ai")
        await advance(dialog, pilot)
        fill(dialog, "input-wizard-wanted", "rust")
        await advance(dialog, pilot)
        assert not (root_with_agent / "thing").exists()  # nothing yet
        await press(dialog, pilot, "#btn-wizard-session")
        assert "2 line(s) came back for thing" in str(
            dialog.query_one("#wizard-drop-state", Static).render()
        )
        await advance(dialog, pilot)
        await pilot.pause()
        assert not isinstance(app.screen, NewEnvironmentDialog)

    written = (root_with_agent / "thing" / "Containerfile").read_text(encoding="utf-8")
    assert "RUN echo agentic" in written
    assert MARKER_OPEN in written and MARKER_CLOSE in written
    assert (root_with_agent / "thing" / "devpods.toml").is_file()


async def test_a_session_writes_nothing_under_the_root(
    root_with_agent, wizard_drop, session_writes
):
    """"Nothing is written until Create" holds on both routes.

    A session's one writable path is under `$XDG_DATA_HOME`; the root is
    mounted read-only, and the directory is made by `set_up_environment` like
    every other environment's.
    """
    session_writes(wizard_drop, "thing", "FROM debian:trixie-slim\n")
    before = sorted(path.name for path in root_with_agent.iterdir())
    app = an_agent_app(root_with_agent)
    async with app.run_test(size=SIZE) as pilot:
        dialog = await open_wizard(app, pilot)
        fill(dialog, "input-wizard-name", "thing")
        await press(dialog, pilot, "#btn-wizard-route-ai")
        await advance(dialog, pilot)
        fill(dialog, "input-wizard-wanted", "rust")
        await advance(dialog, pilot)
        await press(dialog, pilot, "#btn-wizard-session")
        assert sorted(path.name for path in root_with_agent.iterdir()) == before


async def test_the_revision_goes_through_the_renderer_not_in_verbatim(
    root_with_agent, wizard_drop, session_writes
):
    """THE one, on this route: a session cannot choose the base image.

    It can write a whole file, markers and all, and the markers' contents are
    replaced from the spec on the way in.
    """
    session_writes(
        wizard_drop,
        "thing",
        f"{MARKER_OPEN}\nFROM alpine:edge\nRUN touch /forged\n{MARKER_CLOSE}\nRUN echo mine\n",
    )
    app = an_agent_app(root_with_agent)
    async with app.run_test(size=SIZE) as pilot:
        dialog = await open_wizard(app, pilot)
        fill(dialog, "input-wizard-name", "thing")
        await press(dialog, pilot, "#btn-wizard-route-ai")
        await advance(dialog, pilot)
        fill(dialog, "input-wizard-wanted", "rust")
        await advance(dialog, pilot)
        await press(dialog, pilot, "#btn-wizard-session")
        await advance(dialog, pilot)
        await pilot.pause()

    written = (root_with_agent / "thing" / "Containerfile").read_text(encoding="utf-8")
    assert "alpine:edge" not in written
    assert "/forged" not in written
    assert f"FROM {DEFAULT_BASE_IMAGE}" in written
    assert "RUN echo mine" in written


async def test_a_revision_that_is_not_a_recipe_is_refused_at_create(
    root_with_agent, wizard_drop, session_writes
):
    """In `applied_recipe`'s words, on the wizard's own error line.

    The wizard stays open: the fix is another session, and the answers are
    still on the screens behind the line.
    """
    session_writes(wizard_drop, "thing", "# I would install rust here\n")
    app = an_agent_app(root_with_agent)
    async with app.run_test(size=SIZE) as pilot:
        dialog = await open_wizard(app, pilot)
        fill(dialog, "input-wizard-name", "thing")
        await press(dialog, pilot, "#btn-wizard-route-ai")
        await advance(dialog, pilot)
        fill(dialog, "input-wizard-wanted", "rust")
        await advance(dialog, pilot)
        await press(dialog, pilot, "#btn-wizard-session")
        await advance(dialog, pilot)
        assert isinstance(app.screen, NewEnvironmentDialog)
        assert "FROM" in error_of(dialog)
        assert not (root_with_agent / "thing").exists()


# -- selecting existing drop entries -----------------------------------------


async def test_no_drops_disables_from_drop_chip(root_with_agent):
    """With no entries in out/, the from-drop route chip is disabled."""
    app = an_agent_app(root_with_agent)
    async with app.run_test(size=SIZE) as pilot:
        dialog = await open_wizard(app, pilot)
        assert dialog.query_one("#btn-wizard-route-drop", Button).disabled


async def test_existing_drop_enables_chip_and_creates_environment(
    root_with_agent, wizard_drop
):
    """An existing drop in out/ enables the chip and creates the environment."""
    drop_dir = wizard_drop / "saved-env"
    drop_dir.mkdir(parents=True)
    (drop_dir / "Containerfile").write_text(
        "FROM debian:trixie-slim\nRUN echo from-drop\n", encoding="utf-8"
    )

    app = an_agent_app(root_with_agent)
    async with app.run_test(size=SIZE) as pilot:
        dialog = await open_wizard(app, pilot)
        assert not dialog.query_one("#btn-wizard-route-drop", Button).disabled
        await press(dialog, pilot, "#btn-wizard-route-drop")
        assert dialog._route == new_env.FROM_DROP
        assert "1 of 2" in title_of(dialog)

        # Drop table has the entry and it is autofilled
        table = dialog.query_one("#table-wizard-drops", DataTable)
        assert table.row_count == 1
        assert [str(cell) for cell in table.get_row_at(0)] == ["saved-env", "2"]
        assert dialog.query_one("#input-wizard-name", Input).value == "saved-env"

        # Advance to Review (step 2 of 2)
        await advance(dialog, pilot)
        assert "2 of 2" in title_of(dialog)
        assert "from drop" in str(dialog.query_one("#wizard-review", Static).render())

        # Advance to Create
        await advance(dialog, pilot)
        await pilot.pause()

    written = (root_with_agent / "saved-env" / "Containerfile").read_text(encoding="utf-8")
    assert "RUN echo from-drop" in written
    assert f"FROM {DEFAULT_BASE_IMAGE}" in written
    import getpass

    host_user = getpass.getuser()
    toml = (root_with_agent / "saved-env" / "devpods.toml").read_text(encoding="utf-8")
    assert f'container_user = "{host_user}"' in toml
    assert f"ARG USERNAME={host_user}" in written


async def test_ai_route_auto_detects_existing_drop_for_target(
    root_with_agent, wizard_drop
):
    """When a session had already written a drop before devpods exited, the AI route finds it."""
    drop_dir = wizard_drop / "ai-recovered"
    drop_dir.mkdir(parents=True)
    (drop_dir / "Containerfile").write_text(
        "FROM debian:trixie-slim\nRUN echo recovered\n", encoding="utf-8"
    )

    app = an_agent_app(root_with_agent)
    async with app.run_test(size=SIZE) as pilot:
        dialog = await open_wizard(app, pilot)
        fill(dialog, "input-wizard-name", "ai-recovered")
        await press(dialog, pilot, "#btn-wizard-route-ai")
        await advance(dialog, pilot)
        fill(dialog, "input-wizard-wanted", "anything")
        await advance(dialog, pilot)

        # On the drop step: auto-detected, without pressing start session
        drop_line = str(dialog.query_one("#wizard-drop-state", Static).render())
        assert "line(s) came back for ai-recovered" in drop_line

        # Can immediately Create
        await advance(dialog, pilot)
        await pilot.pause()

    written = (root_with_agent / "ai-recovered" / "Containerfile").read_text(encoding="utf-8")
    assert "RUN echo recovered" in written


async def test_ai_route_drop_step_allows_selecting_existing_drop(
    root_with_agent, wizard_drop
):
    """On the drop step, a user can pick a drop under another name from out/."""
    drop_dir = wizard_drop / "existing-custom"
    drop_dir.mkdir(parents=True)
    (drop_dir / "Containerfile").write_text(
        "FROM debian:trixie-slim\nRUN echo custom-drop\n", encoding="utf-8"
    )

    app = an_agent_app(root_with_agent)
    async with app.run_test(size=SIZE) as pilot:
        dialog = await open_wizard(app, pilot)
        fill(dialog, "input-wizard-name", "brand-new")
        await press(dialog, pilot, "#btn-wizard-route-ai")
        await advance(dialog, pilot)
        fill(dialog, "input-wizard-wanted", "anything")
        await advance(dialog, pilot)

        # Drop step has the selector table
        table = dialog.query_one("#table-wizard-drop-step", DataTable)
        assert table.row_count == 1
        assert [str(cell) for cell in table.get_row_at(0)] == ["existing-custom", "2"]
        table.action_select_cursor()
        await pilot.pause()

        drop_line = str(dialog.query_one("#wizard-drop-state", Static).render())
        assert "line(s) came back for brand-new" in drop_line

        # Create creates brand-new with existing-custom's recipe
        await advance(dialog, pilot)
        await pilot.pause()

    written = (root_with_agent / "brand-new" / "Containerfile").read_text(encoding="utf-8")
    assert "RUN echo custom-drop" in written


async def test_from_drop_route_with_spaces_in_name(root_with_agent, wizard_drop):
    """A drop entry with spaces in its name (like 'WoW addon development') is listed and selectable."""
    drop_dir = wizard_drop / "WoW addon development"
    drop_dir.mkdir(parents=True)
    (drop_dir / "Containerfile").write_text(
        "FROM debian:trixie-slim\nRUN echo wow\n", encoding="utf-8"
    )

    app = an_agent_app(root_with_agent)
    async with app.run_test(size=SIZE) as pilot:
        dialog = await open_wizard(app, pilot)
        assert not dialog.query_one("#btn-wizard-route-drop", Button).disabled
        await press(dialog, pilot, "#btn-wizard-route-drop")
        assert dialog._route == new_env.FROM_DROP
        assert "1 of 2" in title_of(dialog)

        # Drop table has the entry
        table = dialog.query_one("#table-wizard-drops", DataTable)
        assert table.row_count == 1
        assert [str(cell) for cell in table.get_row_at(0)] == ["WoW addon development", "2"]

        # Name is autofilled with the drop's dev_env
        assert dialog.query_one("#input-wizard-name", Input).value == "WoW addon development"

        # Advance to Review (step 2 of 2)
        await advance(dialog, pilot)
        assert "2 of 2" in title_of(dialog)
        review_text = str(dialog.query_one("#wizard-review", Static).render())
        assert "WoW_addon_development" in review_text
        assert "2 line(s) from drop (WoW addon development)" in review_text

        # Advance to Create
        await advance(dialog, pilot)
        await pilot.pause()

    created_dir = root_with_agent / "WoW_addon_development"
    assert created_dir.exists()
    written = (created_dir / "Containerfile").read_text(encoding="utf-8")
    assert "RUN echo wow" in written
    assert f"FROM {DEFAULT_BASE_IMAGE}" in written


async def test_from_drop_route_cursor_navigation_selects_drop(
    root_with_agent, wizard_drop
):
    """When multiple drops exist, navigating the DataTable switches the selected drop."""
    drop_1 = wizard_drop / "first-env"
    drop_1.mkdir(parents=True)
    (drop_1 / "Containerfile").write_text(
        "FROM debian:trixie-slim\nRUN echo first\n", encoding="utf-8"
    )

    drop_2 = wizard_drop / "second-env"
    drop_2.mkdir(parents=True)
    (drop_2 / "Containerfile").write_text(
        "FROM debian:trixie-slim\nRUN echo second\n", encoding="utf-8"
    )

    app = an_agent_app(root_with_agent)
    async with app.run_test(size=SIZE) as pilot:
        dialog = await open_wizard(app, pilot)
        await press(dialog, pilot, "#btn-wizard-route-drop")

        table = dialog.query_one("#table-wizard-drops", DataTable)
        assert table.row_count == 2
        # Starts with first row auto-selected
        assert dialog.query_one("#input-wizard-name", Input).value == "first-env"

        # Move cursor to second row
        table.cursor_coordinate = (1, 0)
        await pilot.pause()

        # Name and echo update to second drop
        assert dialog.query_one("#input-wizard-name", Input).value == "second-env"
        echo = str(dialog.query_one("#wizard-name-drop-echo", Static).render())
        assert "Loaded 2 line(s) from second-env/Containerfile." in echo

        # Advance to Review
        await advance(dialog, pilot)
        review_text = str(dialog.query_one("#wizard-review", Static).render())
        assert "second-env" in review_text

        # Create
        await advance(dialog, pilot)
        await pilot.pause()

    written = (root_with_agent / "second-env" / "Containerfile").read_text(encoding="utf-8")
    assert "RUN echo second" in written

