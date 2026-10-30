"""The page that owns a block inside a file it does not own.

Every assertion here is about one of the refusals the page is built around,
because the thing that can go wrong on this page is not a widget failing to
draw -- it is devpods writing over a line somebody wrote by hand.

* **A file whose markers are not one pair is a refusal.** The page names the
  lines and the file can still be opened in an editor. Writing the block would
  mean choosing which pair is real, and the wrong choice destroys work that has
  no copy.
* **Adopting backs the file up first, and keeps the user's lines.** Asserted as
  a byte comparison, not as "the lines are in there somewhere".
* **The answers are a window, so a block from unsaved answers cannot exist.**
  That used to be the first invariant on this list and it had six tests: typing
  made a draft, the draft disabled the write, the warning said why, the preview
  followed the draft, discarding went back to the file, and the draft did not
  follow you to another environment. All six are gone, and not because they
  stopped mattering -- because `dialogs/answers.py` made the state they guarded
  impossible. There is no moment when fields and a block are on screen
  together. What is left is one test that the page has no answer fields at all,
  which is the invariant stated as a fact about the page rather than as six
  behaviours of a draft.

* **The page's own editor is the file, and a save that touched devpods' lines
  is refused.** The card shows the Containerfile off the disk -- markers and
  all -- read-only until `Edit`, and the save compares the block it is about to
  write with the block that is there. Anything different inside the markers is
  refused by line number and nothing is written, which puts the module's one
  invariant where the only new way to break it is. A file whose markers were
  already unreadable has no block to protect and saves freely: that is the case
  this page could not fix at all before.
* **The editor is as tall as the terminal allows.** It is the last widget of
  the last card, so its height is a fraction of what the page does not want
  rather than a number -- asserted as edges and as a difference between two
  terminal heights, never as a count of rows, because what fits depends on how
  far the count above it wraps. The one number is the card's minimum, and what
  it buys is a scrollbar instead of a card with no file in it.

The dialogs are answered by pressing the button a person would press, which is
what makes the test about the gesture rather than about the callback.

Mutants planted one at a time, the suite run, the file restored, the count
recorded. Baseline: **531 passing, 0 failing**. Rows marked
with a dagger are this round's and were measured against that suite; the rest
are Phase-3 numbers against **431**, the suite less `test_installer.py`, which
no mutant in a Python file can reach -- a count is a fact about a suite at a
moment.

    containerfile.py: the saved answers are not written †                             5 failures
    containerfile.py: adopting acts without asking                                    4
    containerfile.py: the migrate door is not offered for a legacy conf †             3
    containerfile.py: the migration runs without showing the report                   3
    answers.py: Cancel saves the fields anyway †                                      1
    answers.py: escape is not cancel †                                                1
    answers.py: the harvest starts from a fresh spec, not the one opened with †       1
    answers.py: the package count is read off the record, not the fields †            1
    confirm.py: escape means yes                                                      1
    confirm.py: the dialog focuses the destructive answer                             1
    containerfile.py: adopting does not back the file up                              1
    containerfile.py: the Block column calls an unpaired marker written †             1
    containerfile.py: the recipe card is the first environment's, not the cursor's †  1
    containerfile.py: the refusal card is not drawn                                   1
    containerfile.py: the refusal is drawn and the preview too †                      1
    migrate.py: the report drops the unmigratable lines                               1

**Six rows went away with the draft, and one more with the chip row.** The
largest count this file ever carried was 8, for `a draft is recorded without
comparing it to the file`, and it is gone along with `the block write is
enabled with a draft unsaved`, `_refresh_draft_controls stops disabling the
write`, `choosing another environment keeps the draft`, `the preview is
rendered from the file's answers` and `saving leaves the draft in place` --
which was this file's one zero, an equivalent mutant the comparison beside it
would have done anyway. A mutant with nothing to mutate is not a surviving
mutant: `dialogs/answers.py` deleted the state, and what replaces those rows
is a cancel, an escape and a save, measured on the window.

`env_chooser.py: a chip carries no environment name` went the same way. The
shared list's rows are measured once, in `test_ui_launch.py`, because the
widget is shared by three pages and a row per page would be the same fact
counted three times.

**Five rows went away with the raw window**, in round 3: `the raw editor's
text is not written back`, `Save comes back with nothing`, `Cancel writes the
editor's text`, `escape is not cancel` and `the editor refuses to close on a
file it dislikes`. Nothing in devpods reads or writes the whole file any more
-- the door hands the path to the reader's own editor and re-reads what comes
back -- so there is no text to carry, no Save to come back empty, and no
escape to get wrong. Those five are not zeros and they are not repairs: the
code they were about does not exist, which is the only honest way a row leaves
a table. Round 3's own four rows are at the bottom of this docstring.

**No row in this file measures zero**, and four of them did before the tests
were repaired. Three are the escape key, on each of the two windows this page
opened at the time and on the add-a-mount window that shares their shape:
asserting that nothing was written is also true of a window that ignores escape
and stays open, so each now asserts that the screen came back. (One of those
three windows is the raw editor, retired above; the repair is still on record
because the shape it fixed is the shape the other two have.) The fourth is the
answers window's package count, which nothing read -- it is computed from the
fields rather than from the record the window was handed, and the test that
types in the package field and reads the line is what says so.

**Two rows went away with the tool-set chips**, in round 5: `a ticked chip
changes colour but not its label` and `tools are written in reverse drawing
order`. Four chips and a package field on one card were two questions whose
answers both ended up in the same `RUN`, so the chips are gone and the field is
the only way to ask. One of the two is worth keeping on record for the trap it
named. It was first written as `tools are written in the set's order, not the
drawing order`, building the list from a `set` -- and `list({"python",
"node"})` comes out in the drawing order often enough, hash order being
different per process, that the row measured zero with nothing wrong in the
code. **A mutant whose outcome is a coin toss measures nothing**, which is why
it was replaced by `reverse drawing order` rather than repaired, and that is
the lesson that outlives both the chips and the sets.

**The UX round's fifteen** are the editor on the page. Measured against
**563** -- the suite less `test_installer.py` -- except the last two rows,
which were measured zero first and re-measured against **566** once the tests
that catch them existed.

    containerfile.py: the card previews the rendered block again        7 failures
    containerfile.py: the preview is writable                          4
    containerfile.py: the re-render count is not drawn                  2
    containerfile.py: a save that changed the block is written anyway   2
    containerfile.py: the preview can be focused                        1
    containerfile.py: the refusal does not name the lines               1
    containerfile.py: a file with no block is refused too               1
    containerfile.py: a refused save loses what was typed               1
    containerfile.py: the draft is not remembered                       1
    containerfile.py: the draft follows you to another environment      1
    containerfile.py: a saved file stays in edit mode                   1
    containerfile.py: the write button is offered mid-edit              1
    containerfile.py: the editor is never given the cursor              1
    containerfile.py: Cancel keeps the draft                            1 (566)
    devpods.tcss: the page editor is as tall as the window's            1 (566)

**Seven for previewing the rendered block again** is the round in one number:
the card's content changed, and almost every assertion about this page reads
something off it.

**The two zeros were both a thing nobody asserted about a page that passed.**
`Cancel keeps the draft` leaves `_draft` and `_refusal` set while clearing
`_editing`, and the draft half is unobservable by construction -- `_shown_text`
reads it only while editing, and `_begin_edit` drops it. The refusal half is
not: a cancelled edit after a refused save left a `field-error` on a preview of
a file that was, by then, exactly what is on disk. No test refused a save and
then cancelled, so
`test_cancelling_after_a_refusal_takes_the_refusal_with_it` is the repair. The
other was the editor's height, which only mattered once: with the buttons moved
above the file, twenty rows no longer pushed them off the screen, and what it
does push off is the bottom of the file. That is asserted now as a region
inside the screen's, which is the arithmetic the number was chosen by.

**The fill round's seven** are that height becoming a fraction. Measured
against **572**.

    containerfile.py: the file card is composed without -fill        4 failures
    devpods.tcss: the file card is not a fraction                    3
    devpods.tcss: the page editor is fourteen rows again             2
    devpods.tcss: the body is clamped to the viewport                1
    devpods.tcss: the file card has no minimum                       1
    devpods.tcss: the minimum is on the editor instead of the card   1
    devpods.tcss: a collapsed card keeps its fraction                1

`fourteen rows again` is the round undone -- the height this page shipped with
until now -- and it fails the two tests that are about growth rather than about
fit, which is the distinction the round is.

`the body is clamped`, `no minimum` and `the minimum is on the editor` are one
decision measured three ways, and all three are caught by
`test_a_terminal_too_short_for_the_card_scrolls_to_it_instead` -- which is why
that test asserts four things about one page instead of being three tests.
Two of them fail the same assertion, `card.region.height == 20`: a fraction does
not grow for its contents, so a minimum on the editor does nothing for the box
that clips it, and the card is one row tall either way (at 80 columns the
editor was drawn three rows below the card's own bottom edge). The third fails
`virtual_size > region`: a body clamped to the viewport never offers a
scrollbar at all, because the view's virtual size is then the body's own
region, measured at 15 rows against a viewport of 17.

**The one zero was a rule, and the rule went rather than the test.**
`Collapsible`'s own `Contents` sits between the card and the editor, and it was
given `height: 1fr` on the same reasoning as the card -- a fraction of `auto`
is nothing. Setting it back to `auto` changed no assertion in the suite, and
measuring the geometry at six terminal sizes said why: the editor fills either
way, and the explicit fraction's only effect was to end the file one row above
the card's bottom edge rather than flush with it. A rule whose whole effect is
one row of air it did not mean to take is deleted, not asserted.
**Round 3's four** are the door out. Measured against **603**.

    containerfile.py: the page is not re-read after the editor exits   2 failures
    containerfile.py: the door does not name the editor                1
    containerfile.py: the door is not drawn when there is no editor     1
    containerfile.py: an open draft survives the press                  1

The highest of the four is the re-read, which is the half of the door that is
not about leaving: devpods cannot know what the editor did, so a page that kept
showing what it read before the press would be showing a file that may no
longer exist in that form. It fails both the test that watches the text change
under an editor that writes, and the test that presses the button with a draft
open -- a draft is dropped by the press, and the page it comes back to is the
file.

`the door is not drawn when there is no editor` is the one that looks like
tidiness and is not. The page this door is on is the page that refuses saves,
so a box with no `$EDITOR` would lose the one control that exists to get past a
refusal exactly when it is the control that is needed. Pressing a door that
cannot open is how the reader finds out what is missing, which is a sentence
naming `$EDITOR`; a button that was simply absent says nothing at all.

**Round 4's seven** are the base image becoming a list. The first four were
measured against **614**, the three stylesheet rows against **615** -- the
suite with the geometry test that catches them in it.

    answers.py: the harvest keeps the base it opened with        1 failure
    answers.py: the base list offers a blank row                 1
    containerfile.py: an unsupported base is not named           1
    containerfile.py: every base is named as unsupported         1
    devpods.tcss: the base list is Textual's full-width control  1 (615)
    devpods.tcss: the base list keeps its heavier border         1 (615)
    devpods.tcss: the focused list is bordered by Textual        1 (615)

**Two of the three stylesheet rows measured zero first, and both zeros were
the same mistake in two states.** A `Select` is three rules here, not one:
the width, the resting border and the focused border. The window opens with
the base list focused, so a test that read the border once read the focused
one -- and the mutant that drops the resting rule changed nothing it could
see. Reading it again with the focus moved to the field below fixed that and
left the second zero: the app's stylesheet outranks a widget's `DEFAULT_CSS`,
so dropping the *focused* rule does not hand the control back to Textual's
`tall` border, it leaves the resting `round` in place. What a focused control
actually loses is its colour, which is the one thing the edge type cannot
say. Both are now read off the same widget in both states, which is why one
test holds four assertions rather than being three tests about one card.

**One row went away with the field**: `an emptied base field is written as an
empty FROM`, which measured 1. There is no field to empty. `base` was free text
validated as "empty means the default", and the test that proved it typed two
spaces into the box -- a mechanism, and a test, that the `Select` deletes
rather than repairs. Like the five the raw window took with it, this is not a
zero and not a repair: the state it guarded cannot be reached, and the write it
guarded against cannot be made. What replaces it is the pair above, the list
being the list and the page saying when the file disagrees with it.

The two halves of that warning are both here because a warning has two ways to
be wrong, and only one of them is about the environment it is drawn for. A page
that never draws it leaves an `alpine:3.20` unremarked; a page that always
draws it tells every reader their own default is wrong. Neither half is
measured by the other.

**Round 5's two** are the package field becoming the window's only open
question. Measured against **623** -- the suite with the width test in it.

    answers.py: the package field shares the row with its label  1 failure
    answers.py: the package count waits for the save             1
    containerfile.py: the editor door stays for devpods' own     1 (308)
    containerfile.py: Edit/Write block stay for devpods' own     1 (308)
    containerfile.py: an old recipe reads as current             1 (308)
    containerfile.py: Re-render writes nothing                   1 (308)
    containerfile.py: answers not told the base is fixed         1 (308)
    answers.py: the fixed base is not what is saved              1 (308)
    env_list.py: the reserved environment is listed like any other 1 (308)
    env_list.py: the mark replaces the name instead of following it 1 (308)

The width is a fact about the question and not about the card: the base and the
container user have a fixed set or a short word for an answer, so they sit in
the capped column beside their labels, and a package list has neither. The
mutant puts the field back in that column, which is the shape the card had when
the chips were doing the asking -- and a 36-column box is where the beginning
of a list scrolls out of sight while the end of it is still being typed. The
test anchors the field to the count line under it, which is the body's own
width, because "wider than the user box" would also pass a box one column
wider.

The two `env_list.py` rows came from `test_ui_launch.py` (round 6, measured
against 770) when Launch stopped listing devpods' own environment, and were
re-measured here. The second is the one worth reading: `add_row(...,
key=env.name)` keys on the real name, so a NAME column that *replaced* the name
with the mark would still select correctly -- it would just stop saying which
environment is devpods' own.

The rows marked `(308)` were measured in the devpods-agent restriction round
against the six files that import what they mutate (`test_agent`,
`test_agent_service`, `test_ui_agent`, `test_ui_containerfile`,
`test_ui_launch`, `test_ui_mounts`: 308 passing, under xdist).
"""

from __future__ import annotations

from pathlib import Path

import tomllib
from fake_podman import CannedPodman
from textual.widgets import Button, DataTable, Input, Label, Select, Static, TextArea
from ui_helpers import (
    answer_dialog,
    choose_env,
    dialog_text,
    open_dialog,
    press_button,
    wait_built,
)

from devpods.core.agent import AGENT_ENV_NAME, agent_recipe, agent_spec
from devpods.core.containerfile import (
    MARKER_CLOSE,
    MARKER_OPEN,
    SUPPORTED_BASES,
    packages_for,
    render,
    splice,
)
from devpods.core.models import DEFAULT_BASE_IMAGE, EnvironmentSpec, Outcome
from devpods.ui.app import DevpodsApp
from devpods.ui.dialogs.answers import AnswersDialog
from devpods.ui.widgets.env_list import EnvironmentList
from devpods.ui.widgets.status_card import StatusCard

SIZE = (140, 45)


def _spec_with_packages(*packages: str) -> EnvironmentSpec:
    """A spec that differs from the window's record by its package list alone."""
    return EnvironmentSpec(apt_packages=list(packages))

USER_LINES = """\
# Mine.
COPY --chown=dev:dev requirements.txt /tmp/

ENV EDITOR=nvim
"""

A_TOML = """\
container_user = "dev"
auto_mount_credentials = true
base = "debian:trixie-slim"
apt_packages = ["jq"]
"""


def an_app(root, **kwargs) -> DevpodsApp:
    app = DevpodsApp(root=root, initial_category="containerfile", **kwargs)
    app.engine = CannedPodman()
    return app


def env_dir(root: Path) -> Path:
    return root / "env-a"


def recipe(root: Path) -> Path:
    return env_dir(root) / "Containerfile"


def text_of(widget) -> str:
    return str(widget.render())


def page_text(view) -> str:
    return "\n".join(text_of(label) for label in view.query(Label))


def card_titles(view) -> list[str]:
    return [str(card.title) for card in view.query(StatusCard)]


def row_cells(view) -> dict[str, list[str]]:
    """The environment list as plain strings, keyed by the name in column one."""
    table = view.query_one("#table-environments", EnvironmentList)
    rows = {}
    for key in table.rows:
        cells = [str(cell) for cell in table.get_row(key)]
        rows[cells[0]] = cells
    return rows


# -- the answers, which are a window now -------------------------------------


async def test_the_page_draws_no_answer_fields(root):
    """The invariant, as a fact about the page.

    A block rendered from answers that disagree with `devpods.toml` was the
    thing six tests used to guard. It cannot happen when the fields are not on
    the page at all, so this is the assertion that replaces them.
    """
    (env_dir(root) / "devpods.toml").write_text(A_TOML, encoding="utf-8")
    app = an_app(root)
    async with app.run_test(size=SIZE) as pilot:
        view = await wait_built(app, pilot)
        assert not view.query(Input)
        assert view.query("#editor-recipe")
        assert view.query("#btn-answers-open")


async def test_the_answers_window_shows_what_the_toml_holds(root):
    (env_dir(root) / "devpods.toml").write_text(A_TOML, encoding="utf-8")
    app = an_app(root)
    async with app.run_test(size=SIZE) as pilot:
        await wait_built(app, pilot)
        dialog = await open_dialog(app, pilot, "#btn-answers-open")
        assert dialog.query_one("#select-answers-base", Select).value == "debian:trixie-slim"
        assert dialog.query_one("#input-answers-user", Input).value == "dev"
        assert dialog.query_one("#input-answers-apt", Input).value == "jq"


async def test_a_file_that_still_names_tool_sets_arrives_as_its_packages(root):
    """The window is where a reader meets the expansion, so it is asserted here.

    Named sets were a second way to ask for packages beside the list, and the
    two of them on one card read as two questions. Removing the control is not
    removing what somebody already asked for: a `devpods.toml` that still says
    `tools` arrives with those packages in the list, in front of its own, which
    is the order `packages_for` used to put them in -- so the block the file
    renders does not change on the way through.
    """
    (env_dir(root) / "devpods.toml").write_text(
        'tools = ["python"]\napt_packages = ["jq"]\n', encoding="utf-8"
    )
    app = an_app(root)
    async with app.run_test(size=SIZE) as pilot:
        await wait_built(app, pilot)
        dialog = await open_dialog(app, pilot, "#btn-answers-open")
        assert (
            dialog.query_one("#input-answers-apt", Input).value
            == "python3, python3-venv, python3-pip, jq"
        )
        await answer_dialog(app, pilot, "#btn-answers-save")
        await wait_built(app, pilot)
    written = tomllib.loads((env_dir(root) / "devpods.toml").read_text(encoding="utf-8"))
    assert written["apt_packages"] == ["python3", "python3-venv", "python3-pip", "jq"]
    # And the key itself is gone, because nothing writes it: a saved file that
    # kept it would expand the same packages again on every read after that.
    assert "tools" not in written


async def test_saving_the_answers_writes_the_toml(root):
    app = an_app(root)
    async with app.run_test(size=SIZE) as pilot:
        await wait_built(app, pilot)
        dialog = await open_dialog(app, pilot, "#btn-answers-open")
        dialog.query_one("#input-answers-user", Input).value = "ahrymx"
        await pilot.pause()
        await answer_dialog(app, pilot, "#btn-answers-save")
        await wait_built(app, pilot)
    written = (env_dir(root) / "devpods.toml").read_text(encoding="utf-8")
    assert 'container_user = "ahrymx"' in written


async def test_cancelling_the_answers_window_writes_nothing(root):
    (env_dir(root) / "devpods.toml").write_text(A_TOML, encoding="utf-8")
    app = an_app(root)
    async with app.run_test(size=SIZE) as pilot:
        await wait_built(app, pilot)
        dialog = await open_dialog(app, pilot, "#btn-answers-open")
        dialog.query_one("#select-answers-base", Select).value = "debian:bookworm-slim"
        await pilot.pause()
        await answer_dialog(app, pilot, "#btn-answers-cancel")
        await wait_built(app, pilot)
    assert (env_dir(root) / "devpods.toml").read_text(encoding="utf-8") == A_TOML


async def test_escape_is_cancel_on_the_answers_window(root):
    # Both halves, and the first one is why: a window that ignored escape would
    # also write nothing, so "the toml is unchanged" passes whether escape is
    # bound or not. Measured -- the mutant that unbinds it survived until the
    # screen assertion was added.
    (env_dir(root) / "devpods.toml").write_text(A_TOML, encoding="utf-8")
    app = an_app(root)
    async with app.run_test(size=SIZE) as pilot:
        await wait_built(app, pilot)
        dialog = await open_dialog(app, pilot, "#btn-answers-open")
        dialog.query_one("#select-answers-base", Select).value = "debian:bookworm-slim"
        await pilot.pause()
        await pilot.press("escape")
        await wait_built(app, pilot)
        assert not isinstance(app.screen, AnswersDialog)
    assert (env_dir(root) / "devpods.toml").read_text(encoding="utf-8") == A_TOML


async def test_the_window_asks_for_packages_once(root):
    """No chips. The list is the only way to ask for a package.

    Stated as a fact about the window rather than as the behaviour of the
    control that is gone -- the shape this file already uses for the draft the
    answers window deleted. Four chips and a box on one card meant two
    questions whose answers both ended up in the same `RUN`.
    """
    (env_dir(root) / "devpods.toml").write_text(A_TOML, encoding="utf-8")
    app = an_app(root)
    async with app.run_test(size=SIZE) as pilot:
        await wait_built(app, pilot)
        dialog = await open_dialog(app, pilot, "#btn-answers-open")
        assert not dialog.query(".chip")
        assert [b.id for b in dialog.query(Button)] == [
            "btn-answers-cancel",
            "btn-answers-save",
        ]
        assert "Tool set" not in dialog_text(dialog)


async def test_the_package_count_follows_the_typing(root):
    """The one visible consequence inside the window has to answer the field.

    Read off a spec harvested from the fields as they stand, not off the record
    the window was opened with -- which is a distinction nothing else in this
    file can see, because every other assertion is about what reaches the disk.
    """
    app = an_app(root)
    async with app.run_test(size=SIZE) as pilot:
        await wait_built(app, pilot)
        dialog = await open_dialog(app, pilot, "#btn-answers-open")
        before = str(dialog.query_one("#answers-packages", Static).render())
        dialog.query_one("#input-answers-apt", Input).value = "pkg-config, jq"
        await pilot.pause()
        after = str(dialog.query_one("#answers-packages", Static).render())
        assert before != after
        assert after.startswith(
            f"{len(packages_for(_spec_with_packages('pkg-config', 'jq')))} apt"
        )
        # And nothing on disk until Save: the window is the draft.
        assert not (env_dir(root) / "devpods.toml").exists()
        await answer_dialog(app, pilot, "#btn-answers-save")
        await wait_built(app, pilot)
    # Read back through `tomllib`, not as a substring: `tomli_w` writes a
    # multi-line array, so a string assertion tests the writer's formatting
    # rather than the answer. In the order typed -- the file is read and
    # diffed by a person, and a list that sorts itself is a diff per save.
    written = tomllib.loads((env_dir(root) / "devpods.toml").read_text(encoding="utf-8"))
    assert written["apt_packages"] == ["pkg-config", "jq"]


async def test_saving_the_build_answers_keeps_the_run_ones(root):
    """The window asks about three things and must not drop the other three.

    The mounts and the credential flag belong to the Mounts page. A window
    that built a fresh `EnvironmentSpec` from its own fields would silently
    unmount somebody's `~/.ssh` the first time they changed a base image.
    """
    (env_dir(root) / "devpods.toml").write_text(
        'container_user = "dev"\n'
        "auto_mount_credentials = false\n"
        "[[mounts]]\n"
        'source = "$HOME/.ssh"\n'
        'target = "/home/dev/.ssh"\n'
        'options = "z,ro"\n',
        encoding="utf-8",
    )
    app = an_app(root)
    async with app.run_test(size=SIZE) as pilot:
        await wait_built(app, pilot)
        dialog = await open_dialog(app, pilot, "#btn-answers-open")
        dialog.query_one("#select-answers-base", Select).value = "debian:bookworm-slim"
        await pilot.pause()
        await answer_dialog(app, pilot, "#btn-answers-save")
        await wait_built(app, pilot)
    written = tomllib.loads((env_dir(root) / "devpods.toml").read_text(encoding="utf-8"))
    assert written["base"] == "debian:bookworm-slim"
    assert written["auto_mount_credentials"] is False
    assert written["mounts"] == [
        {"source": "$HOME/.ssh", "target": "/home/dev/.ssh", "options": "z,ro"}
    ]


async def test_the_base_field_offers_what_devpods_renders_for_and_nothing_else(root):
    """The rows are `SUPPORTED_BASES`, and there is no field to type into.

    The absent `Input` is half the assertion. `base` used to be free text whose
    only validation was "empty means the default", so `alpine:3.20` saved
    cleanly and rendered a block that dies on its own first `RUN` -- the
    template is apt and `useradd` throughout, and nothing about an image
    reference says whether that is true of it.
    """
    (env_dir(root) / "devpods.toml").write_text(A_TOML, encoding="utf-8")
    app = an_app(root)
    async with app.run_test(size=SIZE) as pilot:
        await wait_built(app, pilot)
        dialog = await open_dialog(app, pilot, "#btn-answers-open")
        assert not dialog.query("#input-answers-base")
        select = dialog.query_one("#select-answers-base", Select)
        assert [value for _, value in select._options] == list(SUPPORTED_BASES)


async def test_the_package_field_is_as_wide_as_the_window(root):
    """The one open question is not in the column the fixed ones share.

    The base and the user are a list and a field with a fixed set or a short
    word for an answer, so they sit in a capped column beside their labels. A
    package list is neither: it is as long as the person's toolchain, and in a
    36-column box the beginning of it scrolls out of sight while they are still
    typing the end. So it gets its label above it and the width of the window.
    Anchored to the count under it, which is the body's own width -- asserting
    "wider than the user box" would also pass a box one column wider.
    """
    (env_dir(root) / "devpods.toml").write_text(A_TOML, encoding="utf-8")
    app = an_app(root)
    async with app.run_test(size=SIZE) as pilot:
        await wait_built(app, pilot)
        dialog = await open_dialog(app, pilot, "#btn-answers-open")
        apt = dialog.query_one("#input-answers-apt", Input)
        user = dialog.query_one("#input-answers-user", Input)
        line = dialog.query_one("#answers-packages", Static)
        assert (apt.region.x, apt.region.width) == (line.region.x, line.region.width)
        assert apt.region.width > user.region.width
        # And the label is above it rather than beside it, so the row holds
        # the field alone.
        assert apt.region.y > dialog.query_one("#input-answers-user").region.y
        labels = [str(label.render()) for label in dialog.query(".field-label")]
        assert labels == ["Base image", "Container user", "Extra apt packages"]


async def test_the_base_list_is_the_size_of_the_boxes_under_it(root):
    """A list and a field on one card are the same question in two shapes.

    Textual's `Select` is full width with a heavier border than anything else
    on a card, so without a rule of its own the base question is twice as wide
    as the field under it and starts in a different column -- which reads as a
    different kind of question rather than as a question whose answers happen
    to be a fixed set. Asserted as regions, because the rule is a width.
    """
    (env_dir(root) / "devpods.toml").write_text(A_TOML, encoding="utf-8")
    app = an_app(root)
    async with app.run_test(size=SIZE) as pilot:
        await wait_built(app, pilot)
        dialog = await open_dialog(app, pilot, "#btn-answers-open")
        base = dialog.query_one("#select-answers-base", Select)
        user = dialog.query_one("#input-answers-user", Input)
        assert (base.region.width, base.region.height) == (
            user.region.width,
            user.region.height,
        )
        assert base.region.x == user.region.x
        # The border too, and on the child that draws it: Textual's own is
        # `tall`, which is a heavier box than every other control in the
        # program. The edge type rather than the colour, which is blended.
        drawn = dialog.query_one("SelectCurrent")
        assert drawn.styles.border_top[0] == user.styles.border_top[0] == "solid"
        focused_colour = drawn.styles.border_top[1]
        # Read again with the list NOT focused, which is the state the resting
        # rule is about. The window opens with the base focused and the focused
        # rule is a second one -- measured: with only the focused reading, a
        # mutant dropping the resting border changed nothing any test could
        # see, and with only the edge type, a mutant dropping the focused
        # border changed nothing either. The app's stylesheet outranks a
        # widget's `DEFAULT_CSS`, so what Textual would do on focus never
        # arrives; what is left to lose is the colour, which is the whole point
        # of a focused control.
        user.focus()
        await pilot.pause()
        assert not base.has_focus
        resting = dialog.query_one("SelectCurrent").styles.border_top
        assert resting[0] == "solid"
        assert resting[1] != focused_colour


async def test_a_base_the_file_already_names_is_kept_by_a_save_that_ignores_it(root):
    """What the file says is what the file keeps, even when devpods disagrees.

    The window is opened on an off-list base and saved without touching it. An
    `alpine:3.20` rewritten to the default on open would change a build nobody
    asked to change, and the reader would find out by watching their image get
    rebuilt -- so the row is offered, marked, and left alone. The toml is the
    proof rather than the screen: the field showing `alpine:3.20` is the other
    test, and a window that showed it and saved the default would pass that one.
    """
    (env_dir(root) / "devpods.toml").write_text('base = "alpine:3.20"\n', encoding="utf-8")
    app = an_app(root)
    async with app.run_test(size=SIZE) as pilot:
        await wait_built(app, pilot)
        dialog = await open_dialog(app, pilot, "#btn-answers-open")
        assert dialog.query_one("#select-answers-base", Select).value == "alpine:3.20"
        await answer_dialog(app, pilot, "#btn-answers-save")
        await wait_built(app, pilot)
    written = tomllib.loads((env_dir(root) / "devpods.toml").read_text(encoding="utf-8"))
    assert written["base"] == "alpine:3.20"


async def test_the_card_counts_what_the_saved_answers_would_render(root):
    """The one line on the card that is not the file, and a saved change moves it.

    The card used to draw the rendered block itself, which is the thing the
    editor replaced: what survives of "this is what devpods would write" is the
    arithmetic -- the lines and the package count -- and it is still read off
    the record rather than off the file.
    """
    (env_dir(root) / "devpods.toml").write_text('container_user = "dev"\n', encoding="utf-8")
    bare = len(packages_for(EnvironmentSpec()))
    with_python = len(packages_for(_spec_with_packages("python3", "python3-venv")))
    assert bare != with_python
    app = an_app(root)
    async with app.run_test(size=SIZE) as pilot:
        view = await wait_built(app, pilot)
        assert f"installing {bare} apt package(s)" in page_text(view)
        dialog = await open_dialog(app, pilot, "#btn-answers-open")
        dialog.query_one("#input-answers-apt", Input).value = "python3, python3-venv"
        await pilot.pause()
        await answer_dialog(app, pilot, "#btn-answers-save")
        view = await wait_built(app, pilot)
        assert f"installing {with_python} apt package(s)" in page_text(view)
    # And the recipe itself is untouched: a count is not a write.
    assert "python3-venv" not in recipe(root).read_text(encoding="utf-8")


# -- writing the block -------------------------------------------------------


async def test_writing_the_block_replaces_it_and_keeps_the_user_lines(root):
    before = splice(USER_LINES, render(EnvironmentSpec(base="alpine:3.20")))
    recipe(root).write_text(before, encoding="utf-8")
    (env_dir(root) / "devpods.toml").write_text(A_TOML, encoding="utf-8")
    app = an_app(root)
    async with app.run_test(size=SIZE) as pilot:
        await wait_built(app, pilot)
        await press_button(app, pilot, "#btn-block-write")
        await wait_built(app, pilot)
    after = recipe(root).read_text(encoding="utf-8")
    assert "FROM debian:trixie-slim" in after
    assert "alpine:3.20" not in after
    # Byte for byte, blank line included.
    assert USER_LINES.rstrip("\n") in after
    assert after.count(MARKER_OPEN) == 1


async def test_adopting_a_file_backs_it_up_and_puts_the_block_first(root):
    recipe(root).write_text(USER_LINES, encoding="utf-8")
    app = an_app(root)
    async with app.run_test(size=SIZE) as pilot:
        view = await wait_built(app, pilot)
        # No block yet, so the control is Adopt rather than Write.
        assert not view.query("#btn-block-write")
        await press_button(app, pilot, "#btn-block-adopt")
        await answer_dialog(app, pilot, "#btn-dialog-yes")
        await wait_built(app, pilot)
    after = recipe(root).read_text(encoding="utf-8")
    assert after.startswith(MARKER_OPEN)
    assert after.index(MARKER_CLOSE) < after.index("COPY --chown=dev:dev")
    backups = list(env_dir(root).glob("Containerfile.bak.*"))
    assert len(backups) == 1
    assert backups[0].read_text(encoding="utf-8") == USER_LINES


async def test_cancelling_the_adopt_writes_nothing(root):
    recipe(root).write_text(USER_LINES, encoding="utf-8")
    app = an_app(root)
    async with app.run_test(size=SIZE) as pilot:
        await wait_built(app, pilot)
        await press_button(app, pilot, "#btn-block-adopt")
        await answer_dialog(app, pilot, "#btn-dialog-no")
        await wait_built(app, pilot)
    assert recipe(root).read_text(encoding="utf-8") == USER_LINES
    assert not list(env_dir(root).glob("Containerfile.bak.*"))


async def test_a_from_of_theirs_below_the_block_is_reported(root):
    # podman takes the last FROM as the final stage, so this one wins over the
    # base image devpods rendered -- and nothing else in the program could say so.
    recipe(root).write_text(
        splice("FROM alpine\n", render(EnvironmentSpec())), encoding="utf-8"
    )
    app = an_app(root)
    async with app.run_test(size=SIZE) as pilot:
        view = await wait_built(app, pilot)
        assert "FROM outside the block" in page_text(view)
        assert "podman uses the last one" in page_text(view)


async def test_a_base_devpods_does_not_render_for_is_named_on_the_page(root):
    """The page, not only the window, because the page is what is read first.

    An environment devpods did not make arrives here with whatever base its
    `devpods.toml` names, and the answers window may never be opened at all.
    The two halves are asserted together: the base, so the line is about this
    file, and what it costs, which is that the block below it is apt either way.
    """
    (env_dir(root) / "devpods.toml").write_text('base = "alpine:3.20"\n', encoding="utf-8")
    app = an_app(root)
    async with app.run_test(size=SIZE) as pilot:
        view = await wait_built(app, pilot)
        text = page_text(view)
        assert "alpine:3.20 is not a base devpods renders for" in text
        assert "installs with apt" in text


async def test_a_supported_base_says_nothing_about_itself(root):
    # The other half, and the half a mutant that always warns would pass: the
    # line is a warning, so a page that carried it for `debian:trixie-slim`
    # would be telling every reader their own default is wrong.
    (env_dir(root) / "devpods.toml").write_text(A_TOML, encoding="utf-8")
    app = an_app(root)
    async with app.run_test(size=SIZE) as pilot:
        view = await wait_built(app, pilot)
        assert "is not a base devpods renders for" not in page_text(view)


async def test_escape_is_no_on_the_adopt_dialog(root):
    # The destructive answer is never what a stray keypress does. Escape and
    # Cancel are the same answer, and both have to be.
    recipe(root).write_text(USER_LINES, encoding="utf-8")
    app = an_app(root)
    async with app.run_test(size=SIZE) as pilot:
        await wait_built(app, pilot)
        await press_button(app, pilot, "#btn-block-adopt")
        await pilot.pause()
        await pilot.press("escape")
        await wait_built(app, pilot)
    assert recipe(root).read_text(encoding="utf-8") == USER_LINES


async def test_the_dialog_focuses_cancel_rather_than_the_act(root):
    # Enter lands on Cancel. Reaching the thing that writes to a file somebody
    # else wrote takes a deliberate movement.
    recipe(root).write_text(USER_LINES, encoding="utf-8")
    app = an_app(root)
    async with app.run_test(size=SIZE) as pilot:
        await wait_built(app, pilot)
        await press_button(app, pilot, "#btn-block-adopt")
        await pilot.pause()
        focused = app.screen.focused
        assert focused is not None and focused.id == "btn-dialog-no"
        buttons = [b.id for b in app.screen.query(Button)]
        assert buttons.index("btn-dialog-no") < buttons.index("btn-dialog-yes")


# -- the refusal -------------------------------------------------------------


async def test_two_blocks_is_a_refusal_that_names_the_lines(root):
    block = render(EnvironmentSpec())
    recipe(root).write_text(f"{block}\n{block}\n", encoding="utf-8")
    app = an_app(root)
    async with app.run_test(size=SIZE) as pilot:
        view = await wait_built(app, pilot)
        text = page_text(view)
        assert "2 opening" in text
        assert str(len(block.splitlines()) + 1) in text
        # And no way to write over it from here.
        assert not view.query("#btn-block-write")
        assert not view.query("#btn-block-adopt")
        # The way out is the file itself: the page's own editor, which is
        # unrestricted on a file with no block devpods can find, and the door
        # to the reader's own editor, which is on the list and so is there
        # whatever the recipe card says.
        assert view.query("#editor-recipe")
        assert view.query("#btn-recipe-external")


async def test_the_refusal_is_in_the_card_named_after_the_file(root):
    # The card title is how the reader knows which of the two sections is
    # refusing: the list above it is fine, the recipe below it is not.
    block = render(EnvironmentSpec())
    recipe(root).write_text(f"{block}\n{block}\n", encoding="utf-8")
    app = an_app(root)
    async with app.run_test(size=SIZE) as pilot:
        view = await wait_built(app, pilot)
        assert "Containerfile in env-a" in card_titles(view)
        assert "Environment" in card_titles(view)


async def test_the_block_column_says_whether_the_markers_are_there(root):
    # The one fact this page acts on, for every environment at once. env-a has
    # a devpods block, ENV-B has a plain FROM.
    recipe(root).write_text(splice(USER_LINES, render(EnvironmentSpec())), encoding="utf-8")
    app = an_app(root)
    async with app.run_test(size=SIZE) as pilot:
        view = await wait_built(app, pilot)
        rows = row_cells(view)
        assert rows["env-a"][2] == "written"
        assert rows["ENV-B"][2] == "none"


async def test_a_file_whose_markers_are_not_a_pair_says_so_in_the_column(root):
    block = render(EnvironmentSpec())
    recipe(root).write_text(f"{block}\n{block}\n", encoding="utf-8")
    app = an_app(root)
    async with app.run_test(size=SIZE) as pilot:
        view = await wait_built(app, pilot)
        assert row_cells(view)["env-a"][2] == "markers?"


# -- the door out of devpods -------------------------------------------------


async def test_the_door_out_is_named_after_the_editor_it_will_start(root, monkeypatch):
    """The button says what pressing it does, which is leave.

    It replaced a window called `Open Containerfile…`, and an ellipsis on this
    one would be a lie: nothing opens in devpods. Naming the editor is also the
    only warning worth giving before a key press suspends the interface.
    """
    monkeypatch.setenv("EDITOR", "cat")
    recipe(root).write_text(USER_LINES, encoding="utf-8")
    app = an_app(root)
    async with app.run_test(size=SIZE) as pilot:
        view = await wait_built(app, pilot)
        assert str(view.query_one("#btn-recipe-external", Button).label) == "Open in cat"
        assert not view.query("#btn-raw-open")


async def test_pressing_it_hands_the_recipe_to_that_editor(root, monkeypatch, no_editor):
    # The path, not the text: devpods does not read the file, pass it along and
    # write it back any more -- the editor is given the file itself, which is
    # what makes it an escape from a page that refuses some saves.
    monkeypatch.setenv("EDITOR", "cat")
    recipe(root).write_text(USER_LINES, encoding="utf-8")
    app = an_app(root)
    async with app.run_test(size=SIZE) as pilot:
        await wait_built(app, pilot)
        await press_button(app, pilot, "#btn-recipe-external")
        await wait_built(app, pilot)
    assert no_editor == [["cat", str(recipe(root))]]
    assert recipe(root).read_text(encoding="utf-8") == USER_LINES


async def test_the_page_shows_what_the_editor_left(root, monkeypatch):
    """The file is read again when the editor exits, because it may be anything.

    devpods has no idea what the editor did -- that is the point of the door --
    so the page cannot keep showing what it read before.
    """
    monkeypatch.setenv("EDITOR", "cat")
    recipe(root).write_text(USER_LINES, encoding="utf-8")
    edited = "FROM alpine\n# edited elsewhere\n"

    def editor_writes(app, argv, path):
        Path(path).write_text(edited, encoding="utf-8")
        return Outcome(ok=True, message="edited")

    monkeypatch.setattr("devpods.services.editor.run_editor", editor_writes)
    app = an_app(root)
    async with app.run_test(size=SIZE) as pilot:
        await wait_built(app, pilot)
        await press_button(app, pilot, "#btn-recipe-external")
        view = await wait_built(app, pilot)
        assert editor(view).text == edited


async def test_the_open_draft_goes_with_the_press(root, monkeypatch):
    # The editor writes the same file the draft was typed against, so keeping
    # the draft would leave text on screen belonging to a version that no
    # longer exists -- the same rule the window had, for the same reason.
    monkeypatch.setenv("EDITOR", "cat")
    on_disk = splice(USER_LINES, render(EnvironmentSpec()))
    recipe(root).write_text(on_disk, encoding="utf-8")
    app = an_app(root)
    async with app.run_test(size=SIZE) as pilot:
        view = await wait_built(app, pilot)
        view = await start_editing(app, pilot, view)
        editor(view).text = f"{on_disk}# typed here\n"
        await press_button(app, pilot, "#btn-recipe-external")
        view = await wait_built(app, pilot)
        assert editor(view).text == on_disk
        assert view.query("#btn-recipe-edit")


async def test_a_box_with_no_editor_says_so_and_changes_nothing(root, monkeypatch):
    """A door that cannot open is still drawn, and pressing it says why.

    The alternative is drawing no button, which on this page means the one
    control that exists to get out of a refusal disappears exactly when the
    box it is on is the problem. The reason names `$EDITOR`, which is the thing
    the reader can do something about.
    """
    monkeypatch.delenv("EDITOR", raising=False)
    monkeypatch.delenv("VISUAL", raising=False)
    monkeypatch.setattr("devpods.services.editor.shutil.which", lambda name: None)
    recipe(root).write_text(USER_LINES, encoding="utf-8")
    app = an_app(root)
    async with app.run_test(size=SIZE) as pilot:
        view = await wait_built(app, pilot)
        button = view.query_one("#btn-recipe-external", Button)
        assert str(button.label) == "Open in an editor"
        await press_button(app, pilot, "#btn-recipe-external")
        await wait_built(app, pilot)
    assert recipe(root).read_text(encoding="utf-8") == USER_LINES


# -- the legacy conf ---------------------------------------------------------


async def test_a_legacy_conf_is_offered_for_migration(root):
    (env_dir(root) / "devpods.conf").write_text(
        'CONTAINER_USERNAME="dev"\nEXTRA_MOUNTS+=("-v" "$HOME/.ssh:/home/dev/.ssh:z")\n',
        encoding="utf-8",
    )
    app = an_app(root)
    async with app.run_test(size=SIZE) as pilot:
        view = await wait_built(app, pilot)
        # The notice is a line under the list rather than a card of its own:
        # the Config column already says which file the answers are in, and
        # this is the button that changes it.
        assert "devpods.conf" in page_text(view)
        assert row_cells(view)["env-a"][3] == "devpods.conf (legacy)"
        await press_button(app, pilot, "#btn-migrate")
        await pilot.pause()
        # The report is shown BEFORE anything is written: these two lines are
        # the ones that would be lost if it were not.
        dialog_text = "\n".join(str(label.render()) for label in app.screen.query(Label))
        assert "/home/dev/.ssh" in dialog_text
        assert not (env_dir(root) / "devpods.toml").exists()
        await answer_dialog(app, pilot, "#btn-migrate-yes")
        await wait_built(app, pilot)
    assert (env_dir(root) / "devpods.toml").is_file()
    assert (env_dir(root) / "devpods.conf.migrated").is_file()
    assert not (env_dir(root) / "devpods.conf").exists()


async def test_declining_the_migration_leaves_the_conf_alone(root):
    conf = env_dir(root) / "devpods.conf"
    conf.write_text('CONTAINER_USERNAME="dev"\n', encoding="utf-8")
    app = an_app(root)
    async with app.run_test(size=SIZE) as pilot:
        await wait_built(app, pilot)
        await press_button(app, pilot, "#btn-migrate")
        await answer_dialog(app, pilot, "#btn-migrate-no")
        await wait_built(app, pilot)
    assert conf.is_file()
    assert not (env_dir(root) / "devpods.toml").exists()


async def test_the_unmigratable_lines_are_listed_before_the_button(root):
    (env_dir(root) / "devpods.conf").write_text(
        'EXTRA_MOUNTS+=("-v" "$WORKTREE/src:/src:z")\nif true; then :; fi\n',
        encoding="utf-8",
    )
    app = an_app(root)
    async with app.run_test(size=SIZE) as pilot:
        await wait_built(app, pilot)
        await press_button(app, pilot, "#btn-migrate")
        await pilot.pause()
        dialog_text = "\n".join(str(label.render()) for label in app.screen.query(Label))
        assert "$WORKTREE/src:/src:z" in dialog_text
        assert "if true; then :; fi" in dialog_text


# -- the environment this page is on -----------------------------------------


async def test_moving_the_cursor_tells_the_app(root):
    app = an_app(root)
    async with app.run_test(size=SIZE) as pilot:
        view = await wait_built(app, pilot)
        view = await choose_env(app, pilot, view, "ENV-B")
        assert app.selected_env == "ENV-B"
        assert view._env_name == "ENV-B"


async def test_the_window_is_for_the_environment_under_the_cursor(root):
    # The window is handed the selected environment's spec, so moving the
    # cursor and then opening it has to show the other one's answers.
    (env_dir(root) / "devpods.toml").write_text(A_TOML, encoding="utf-8")
    (root / "ENV-B" / "devpods.toml").write_text('base = "alpine:3.20"\n', encoding="utf-8")
    app = an_app(root)
    async with app.run_test(size=SIZE) as pilot:
        view = await wait_built(app, pilot)
        view = await choose_env(app, pilot, view, "ENV-B")
        dialog = await open_dialog(app, pilot, "#btn-answers-open")
        assert dialog.query_one("#select-answers-base", Select).value == "alpine:3.20"


async def test_the_recipe_card_follows_the_cursor(root):
    recipe(root).write_text(splice(USER_LINES, render(EnvironmentSpec())), encoding="utf-8")
    app = an_app(root)
    async with app.run_test(size=SIZE) as pilot:
        view = await wait_built(app, pilot)
        assert "Containerfile in env-a" in card_titles(view)
        view = await choose_env(app, pilot, view, "ENV-B")
        assert "Containerfile in ENV-B" in card_titles(view)
        # ENV-B has no devpods block, so the control is Adopt rather than Write.
        assert view.query("#btn-block-adopt")
        assert not view.query("#btn-block-write")


async def test_an_empty_root_says_so_rather_than_drawing_nothing(root, tmp_path):
    empty = tmp_path / "empty"
    empty.mkdir()
    app = an_app(empty)
    async with app.run_test(size=SIZE) as pilot:
        view = await wait_built(app, pilot)
        assert "No environments" in card_titles(view)
        assert str(empty) in page_text(view)


# -- the editor on the page --------------------------------------------------


def editor(view) -> TextArea:
    return view.query_one("#editor-recipe", TextArea)


async def start_editing(app, pilot, view):
    """Press Edit and come back with the page rebuilt around a writable editor."""
    await press_button(app, pilot, "#btn-recipe-edit")
    return await wait_built(app, pilot)


async def test_the_card_shows_the_file_off_the_disk(root):
    """Not the block that would be rendered -- the file, markers and all.

    The distinction is the whole of the change: a card showing a re-render
    answers "what does devpods.toml say", and the reader arrived asking what is
    in their Containerfile.
    """
    on_disk = splice(USER_LINES, render(EnvironmentSpec()))
    recipe(root).write_text(on_disk, encoding="utf-8")
    app = an_app(root)
    async with app.run_test(size=SIZE) as pilot:
        view = await wait_built(app, pilot)
        assert editor(view).text == on_disk
        assert MARKER_OPEN in editor(view).text
        assert "COPY --chown=dev:dev requirements.txt /tmp/" in editor(view).text


async def test_the_preview_is_read_only_and_keeps_the_pages_letters(root):
    """A preview nobody can focus, because a focused `TextArea` eats letters.

    `n`, `r`, `e` and `q` are the app's own bindings, and a page that stole
    them merely by drawing a file would be a page you could not leave by
    keyboard.
    """
    recipe(root).write_text(USER_LINES, encoding="utf-8")
    app = an_app(root)
    async with app.run_test(size=SIZE) as pilot:
        view = await wait_built(app, pilot)
        assert editor(view).read_only is True
        assert editor(view).can_focus is False
        editor(view).focus()
        await pilot.pause()
        assert app.screen.focused is not editor(view)
        await pilot.press("x")
        assert editor(view).text == USER_LINES


async def test_edit_makes_it_writable_focused_and_swaps_the_buttons(root):
    recipe(root).write_text(USER_LINES, encoding="utf-8")
    app = an_app(root)
    async with app.run_test(size=SIZE) as pilot:
        view = await wait_built(app, pilot)
        assert view.query("#btn-block-adopt")
        view = await start_editing(app, pilot, view)
        assert editor(view).read_only is False
        assert editor(view).can_focus is True
        assert app.screen.focused is editor(view)
        assert view.query("#btn-recipe-save")
        assert view.query("#btn-recipe-cancel")
        # Adopting while a draft is on screen would be two writers on one file
        # in one gesture.
        assert not list(view.query("#btn-block-adopt").results())
        assert not list(view.query("#btn-recipe-edit").results())


async def test_saving_writes_the_lines_outside_the_block(root):
    on_disk = splice(USER_LINES, render(EnvironmentSpec()))
    recipe(root).write_text(on_disk, encoding="utf-8")
    mine = on_disk.replace("ENV EDITOR=nvim", "ENV EDITOR=nvim\nENV PAGER=less")
    app = an_app(root)
    async with app.run_test(size=SIZE) as pilot:
        view = await wait_built(app, pilot)
        view = await start_editing(app, pilot, view)
        editor(view).text = mine
        await press_button(app, pilot, "#btn-recipe-save")
        view = await wait_built(app, pilot)
        # Saved, and back to a preview.
        assert editor(view).read_only is True
    assert recipe(root).read_text(encoding="utf-8") == mine


async def test_a_save_that_changes_a_line_inside_the_block_is_refused(root):
    """The invariant, enforced where the editor is the new way to break it."""
    on_disk = splice(USER_LINES, render(EnvironmentSpec()))
    recipe(root).write_text(on_disk, encoding="utf-8")
    lines = len(render(EnvironmentSpec()).splitlines())
    app = an_app(root)
    async with app.run_test(size=SIZE) as pilot:
        view = await wait_built(app, pilot)
        view = await start_editing(app, pilot, view)
        editor(view).text = on_disk.replace("ca-certificates", "nothing-of-the-kind")
        await press_button(app, pilot, "#btn-recipe-save")
        view = await wait_built(app, pilot)
        text = page_text(view)
        assert f"Lines 1-{lines} are inside the devpods block" in text
        assert "Nothing was written" in text
        # Still editing, with what was typed still there to take back out.
        assert editor(view).read_only is False
        assert "nothing-of-the-kind" in editor(view).text
    assert recipe(root).read_text(encoding="utf-8") == on_disk


async def test_a_save_that_deletes_the_block_is_refused_too(root):
    # Not a special case in the code and deliberately not one here: "the block
    # is gone" and "a line in the block changed" are the same comparison.
    on_disk = splice(USER_LINES, render(EnvironmentSpec()))
    recipe(root).write_text(on_disk, encoding="utf-8")
    app = an_app(root)
    async with app.run_test(size=SIZE) as pilot:
        view = await wait_built(app, pilot)
        view = await start_editing(app, pilot, view)
        editor(view).text = USER_LINES
        await press_button(app, pilot, "#btn-recipe-save")
        view = await wait_built(app, pilot)
        assert "inside the devpods block" in page_text(view)
    assert recipe(root).read_text(encoding="utf-8") == on_disk


async def test_a_file_with_no_block_can_be_saved_however_you_like(root):
    # There is nothing of devpods' in it, so there is nothing to protect.
    recipe(root).write_text(USER_LINES, encoding="utf-8")
    app = an_app(root)
    async with app.run_test(size=SIZE) as pilot:
        view = await wait_built(app, pilot)
        view = await start_editing(app, pilot, view)
        editor(view).text = "FROM alpine:3.20\nRUN apk add git\n"
        await press_button(app, pilot, "#btn-recipe-save")
        await wait_built(app, pilot)
    assert recipe(root).read_text(encoding="utf-8") == "FROM alpine:3.20\nRUN apk add git\n"


async def test_an_unreadable_pair_of_markers_can_be_repaired_on_the_page(root):
    """The case the page could not fix at all without the window.

    A file devpods cannot read has no block it can protect, so the editor is
    unrestricted on exactly the files where a restriction would be a trap.
    """
    block = render(EnvironmentSpec())
    recipe(root).write_text(f"{block}\n{block}\n", encoding="utf-8")
    app = an_app(root)
    async with app.run_test(size=SIZE) as pilot:
        view = await wait_built(app, pilot)
        # The refusal and the file, together: the refusal says which lines, and
        # the editor is where they are.
        assert "2 opening" in page_text(view)
        assert editor(view).text == f"{block}\n{block}\n"
        view = await start_editing(app, pilot, view)
        editor(view).text = f"{block}\n"
        await press_button(app, pilot, "#btn-recipe-save")
        view = await wait_built(app, pilot)
        assert row_cells(view)["env-a"][2] == "written"
    assert recipe(root).read_text(encoding="utf-8") == f"{block}\n"


async def test_cancel_puts_the_file_back_and_writes_nothing(root):
    recipe(root).write_text(USER_LINES, encoding="utf-8")
    app = an_app(root)
    async with app.run_test(size=SIZE) as pilot:
        view = await wait_built(app, pilot)
        view = await start_editing(app, pilot, view)
        editor(view).text = "FROM alpine\n"
        await press_button(app, pilot, "#btn-recipe-cancel")
        view = await wait_built(app, pilot)
        assert editor(view).text == USER_LINES
        assert editor(view).read_only is True
        assert view.query("#btn-recipe-edit")
    assert recipe(root).read_text(encoding="utf-8") == USER_LINES


async def test_a_draft_survives_the_next_rebuild_of_the_page(root):
    """The one piece of unsaved state the page holds, and why it holds it.

    This page rebuilds on nearly everything, and each rebuild builds a new
    `TextArea`. Without the draft the first redraw during an edit would revert
    what was typed to what is on disk, silently.
    """
    recipe(root).write_text(USER_LINES, encoding="utf-8")
    app = an_app(root)
    async with app.run_test(size=SIZE) as pilot:
        view = await wait_built(app, pilot)
        view = await start_editing(app, pilot, view)
        editor(view).text = "FROM alpine\n# half typed"
        await pilot.pause()
        view.rebuild()
        view = await wait_built(app, pilot)
        assert editor(view).text == "FROM alpine\n# half typed"
        assert editor(view).read_only is False


async def test_a_draft_does_not_follow_you_to_another_environment(root):
    # Text typed against one Containerfile seeded into another environment's
    # editor is how somebody else's FROM ends up in it.
    recipe(root).write_text(USER_LINES, encoding="utf-8")
    app = an_app(root)
    async with app.run_test(size=SIZE) as pilot:
        view = await wait_built(app, pilot)
        view = await start_editing(app, pilot, view)
        editor(view).text = "FROM alpine\n# half typed"
        await pilot.pause()
        await choose_env(app, pilot, view, "ENV-B")
        view = await wait_built(app, pilot)
        assert editor(view).text == "FROM debian:trixie-slim\n"
        assert editor(view).read_only is True
    assert recipe(root).read_text(encoding="utf-8") == USER_LINES


async def test_cancelling_after_a_refusal_takes_the_refusal_with_it(root):
    """A refusal is about a save, so it cannot outlive the edit.

    Left behind, it is a `field-error` on a preview of a file that is by then
    exactly what is on disk -- the page telling you it refused something about
    text nobody can see any more.
    """
    on_disk = splice(USER_LINES, render(EnvironmentSpec()))
    recipe(root).write_text(on_disk, encoding="utf-8")
    app = an_app(root)
    async with app.run_test(size=SIZE) as pilot:
        view = await wait_built(app, pilot)
        view = await start_editing(app, pilot, view)
        editor(view).text = on_disk.replace("ca-certificates", "nothing-of-the-kind")
        await press_button(app, pilot, "#btn-recipe-save")
        view = await wait_built(app, pilot)
        assert "inside the devpods block" in page_text(view)

        await press_button(app, pilot, "#btn-recipe-cancel")
        view = await wait_built(app, pilot)
        assert "inside the devpods block" not in page_text(view)
        assert editor(view).text == on_disk
    assert recipe(root).read_text(encoding="utf-8") == on_disk


async def test_the_editor_fits_on_the_screen_with_the_card_it_is_in(root):
    """The file ends where the card does, whatever the terminal is.

    This was the arithmetic behind a fixed fourteen rows -- the editor sits
    under a card title and a count that wraps, in a page that also holds the
    environment list, and the window's editor is twenty rows, which here put
    the bottom of the file off the screen. The height is a fraction now, so the
    claim is the same one stated about any terminal rather than about this one,
    and a fixed height of the window's size still breaks it.
    """
    recipe(root).write_text(splice(USER_LINES, render(EnvironmentSpec())), encoding="utf-8")
    app = an_app(root)
    async with app.run_test(size=SIZE) as pilot:
        view = await wait_built(app, pilot)
        screen = app.screen.region
        assert screen.contains_region(editor(view).region), editor(view).region
        assert screen.contains_region(view.query_one("#btn-recipe-edit", Button).region)


def fill_card(view) -> StatusCard:
    """The card the stylesheet hands the leftover room to."""
    return view.query("StatusCard.-fill").first()


async def test_the_editor_runs_to_the_bottom_of_the_page(root):
    """What "all the free room" means, as an edge and not as a number.

    The editor is the last thing in the last card, so the bottom of the file
    and the bottom of the page are a row apart -- the card's own padding -- and
    there is nothing to scroll to.
    """
    recipe(root).write_text(splice(USER_LINES, render(EnvironmentSpec())), encoding="utf-8")
    app = an_app(root)
    async with app.run_test(size=SIZE) as pilot:
        view = await wait_built(app, pilot)
        card = fill_card(view)
        assert card.region.contains_region(editor(view).region), editor(view).region
        assert card.region.bottom - editor(view).region.bottom <= 2
        assert view.region.bottom - card.region.bottom <= 2
        assert not view.show_vertical_scrollbar


async def test_a_taller_terminal_is_a_taller_editor(root):
    """Row for row: every line the terminal gains is a line of the file.

    The point of a fraction rather than a bigger number. Measured as a
    difference and not as two heights, because what the heights are depends on
    how far the count above the editor wraps, and that is the page's business.
    """
    recipe(root).write_text(splice(USER_LINES, render(EnvironmentSpec())), encoding="utf-8")
    heights = []
    for rows in (45, 60):
        app = an_app(root)
        async with app.run_test(size=(SIZE[0], rows)) as pilot:
            view = await wait_built(app, pilot)
            heights.append(editor(view).region.height)
    assert heights[1] - heights[0] == 15, heights


async def test_a_terminal_too_short_for_the_card_scrolls_to_it_instead(root):
    """The honest answer when there is no free room: twenty rows and a scrollbar.

    A fraction does not grow for its contents, so the minimum is on the card and
    the page is what gives: the body outgrows the viewport, the view offers a
    scrollbar, and the editor is whatever is left inside a card that is all
    there. Without the minimum the card shrinks to the chrome and the file
    disappears; with the minimum on the editor instead, the card stays small and
    the editor is drawn outside it.
    """
    recipe(root).write_text(splice(USER_LINES, render(EnvironmentSpec())), encoding="utf-8")
    app = an_app(root)
    async with app.run_test(size=(SIZE[0], 24)) as pilot:
        view = await wait_built(app, pilot)
        card = fill_card(view)
        assert card.region.height == 20
        assert card.region.contains_region(editor(view).region), editor(view).region
        assert editor(view).region.height >= 8
        assert view.virtual_size.height > view.region.height
        assert view.show_vertical_scrollbar


async def test_a_collapsed_file_card_is_one_row_again(root):
    """Folding the card takes its share of the page with it.

    A card given a fraction of the page keeps it while its contents are hidden,
    which is a title on top of nineteen empty rows.
    """
    recipe(root).write_text(splice(USER_LINES, render(EnvironmentSpec())), encoding="utf-8")
    app = an_app(root)
    async with app.run_test(size=SIZE) as pilot:
        view = await wait_built(app, pilot)
        card = fill_card(view)
        assert card.region.height > 10

        card.collapsed = True
        await pilot.pause()
        assert card.region.height == 2


# -- devpods' own environment -------------------------------------------------


def agent_app(root_with_agent) -> DevpodsApp:
    app = an_app(root_with_agent)
    app.selected_env = AGENT_ENV_NAME
    return app


async def test_the_reserved_environment_is_listed_as_devpods_own(root_with_agent):
    """Decision 1's "marked in the lists", on the one list page that still has it.

    The mark is on the NAME column rather than a column of its own, and the row
    is still keyed on the real name, which is what `Chosen.name_chosen` reads.
    """
    app = an_app(root_with_agent)
    async with app.run_test(size=SIZE) as pilot:
        view = await wait_built(app, pilot)
        table = view.query_one("#table-environments", DataTable)
        names = [str(table.get_row_at(i)[0]) for i in range(table.row_count)]
        assert f"{AGENT_ENV_NAME} (devpods' own)" in names


async def test_devpods_own_recipe_offers_answers_and_rerender_only(root_with_agent):
    """No Edit, no Adopt, no Write block, no door out to an editor."""
    app = agent_app(root_with_agent)
    async with app.run_test(size=SIZE) as pilot:
        view = await wait_built(app, pilot)
        for gone in ("#btn-recipe-edit", "#btn-recipe-external", "#btn-block-write",
                     "#btn-block-adopt"):
            assert len(view.query(gone)) == 0, gone
        assert len(view.query("#btn-answers-open")) == 1
        # Current, so there is nothing to re-render.
        assert view.query_one("#btn-agent-rerender", Button).disabled
        assert not view.query_one("#editor-recipe", TextArea).can_focus


async def test_an_out_of_date_recipe_says_so_and_rerender_puts_devpods_back(root_with_agent):
    recipe = root_with_agent / AGENT_ENV_NAME / "Containerfile"
    recipe.write_text(recipe.read_text(encoding="utf-8") + "RUN echo mine\n", encoding="utf-8")
    app = agent_app(root_with_agent)
    async with app.run_test(size=SIZE) as pilot:
        view = await wait_built(app, pilot)
        assert any("out of date" in str(label.render()) for label in view.query(Label))
        await press_button(app, pilot, "#btn-agent-rerender")
        await wait_built(app, pilot)
        assert recipe.read_text(encoding="utf-8") == agent_recipe(agent_spec())


async def test_the_answers_window_fixes_devpods_own_base(root_with_agent):
    """The base is drawn, not offered, and a save writes the default whatever was there."""
    toml = root_with_agent / AGENT_ENV_NAME / "devpods.toml"
    toml.write_text(
        toml.read_text(encoding="utf-8").replace(DEFAULT_BASE_IMAGE, "ubuntu:24.04"),
        encoding="utf-8",
    )
    app = agent_app(root_with_agent)
    async with app.run_test(size=SIZE) as pilot:
        await wait_built(app, pilot)
        screen = await open_dialog(app, pilot, "#btn-answers-open")
        assert len(screen.query("#select-answers-base")) == 0
        assert DEFAULT_BASE_IMAGE in str(screen.query_one("#answers-fixed-base", Label).render())
        await answer_dialog(app, pilot, "#btn-answers-save")
        await wait_built(app, pilot)
        assert tomllib.loads(toml.read_text(encoding="utf-8"))["base"] == DEFAULT_BASE_IMAGE
