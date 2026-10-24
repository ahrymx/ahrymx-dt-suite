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
    containerfile.py: the raw editor's text is not written back †                     2
    raw_file.py: Save comes back with nothing †                                       2
    answers.py: Cancel saves the fields anyway †                                      1
    answers.py: a ticked chip changes colour but not its label †                      1
    answers.py: an emptied base field is written as an empty FROM †                   1
    answers.py: escape is not cancel †                                                1
    answers.py: the harvest starts from a fresh spec, not the one opened with †       1
    answers.py: the package count is read off the record, not the fields †            1
    answers.py: tools are written in reverse drawing order †                          1
    confirm.py: escape means yes                                                      1
    confirm.py: the dialog focuses the destructive answer                             1
    containerfile.py: adopting does not back the file up                              1
    containerfile.py: the Block column calls an unpaired marker written †             1
    containerfile.py: the recipe card is the first environment's, not the cursor's †  1
    containerfile.py: the refusal card is not drawn                                   1
    containerfile.py: the refusal is drawn and the preview too †                      1
    migrate.py: the report drops the unmigratable lines                               1
    raw_file.py: Cancel writes the editor's text †                                    1
    raw_file.py: escape is not cancel †                                               1
    raw_file.py: the editor refuses to close on a file it dislikes †                  1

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

One more row split in two rather than going away. `the raw editor saves the
file it read` was one mutant while the editor was a card on this page; the
editor is `dialogs/raw_file.py` now, so the window handing its text back and
the page writing that text to the file are two separate things to get wrong,
and they are two rows.

**No row in this file measures zero**, and four of them did before the tests
were repaired. Three are the escape key, on each of the two windows this page
opens and on the add-a-mount window that shares their shape: asserting that
nothing was written is also true of a window that ignores escape and stays
open, so each now asserts that the screen came back. The fourth is the answers
window's package count, which nothing read -- it is computed from the fields
rather than from the record the window was handed, and the test that presses a
chip and reads the line is what says so.

One mutant was replaced rather than repaired, which is a trap worth naming.
`tools are written in the set's order, not the drawing order` built the list
from a `set`, and `list({"python", "node"})` comes out in the drawing order
often enough -- hash order, different per process -- that the row measured zero
with nothing wrong in the code. **A mutant whose outcome is a coin toss
measures nothing.** The row is `tools are written in reverse drawing order`
now, which disagrees with the original every time.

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
"""

from __future__ import annotations

from pathlib import Path

import tomllib
from fake_podman import CannedPodman
from textual.widgets import Button, Input, Label, Static, TextArea
from ui_helpers import (
    answer_dialog,
    choose_env,
    dialog_text,
    open_dialog,
    press_button,
    wait_built,
)

from devpods.core.containerfile import (
    MARKER_CLOSE,
    MARKER_OPEN,
    packages_for,
    render,
    splice,
)
from devpods.core.models import EnvironmentSpec
from devpods.ui.app import DevpodsApp
from devpods.ui.dialogs.answers import AnswersDialog
from devpods.ui.dialogs.raw_file import RawFileDialog
from devpods.ui.widgets.env_list import EnvironmentList
from devpods.ui.widgets.status_card import StatusCard

SIZE = (140, 45)


def _spec_with_tools(*tools: str) -> EnvironmentSpec:
    """A spec that differs from the window's record by its tool sets alone."""
    return EnvironmentSpec(tools=list(tools))

USER_LINES = """\
# Mine.
COPY --chown=dev:dev requirements.txt /tmp/

ENV EDITOR=nvim
"""

A_TOML = """\
container_user = "dev"
auto_mount_credentials = true
base = "debian:trixie-slim"
tools = ["python"]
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
        assert dialog.query_one("#input-answers-base", Input).value == "debian:trixie-slim"
        assert dialog.query_one("#input-answers-user", Input).value == "dev"
        assert dialog.query_one("#input-answers-apt", Input).value == "jq"


async def test_an_unknown_tool_set_is_named_in_the_window(root):
    (env_dir(root) / "devpods.toml").write_text('tools = ["pyhton"]\n', encoding="utf-8")
    app = an_app(root)
    async with app.run_test(size=SIZE) as pilot:
        await wait_built(app, pilot)
        dialog = await open_dialog(app, pilot, "#btn-answers-open")
        assert "pyhton" in dialog_text(dialog)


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
        dialog.query_one("#input-answers-base", Input).value = "ubuntu:24.04"
        await pilot.pause()
        await answer_dialog(app, pilot, "#btn-answers-cancel")
        await wait_built(app, pilot)
    assert (env_dir(root) / "devpods.toml").read_text(encoding="utf-8") == A_TOML


async def test_escape_is_cancel_on_the_file_editor(root):
    # The editor holds a `TextArea`, which is the reason this is asserted
    # separately: a widget that consumed escape would take the dialog's only
    # binding away. It consumes printable keys and leaves escape alone, and
    # `tab_behavior` is "focus" rather than "indent", so neither does it
    # swallow it to move focus.
    recipe(root).write_text(USER_LINES, encoding="utf-8")
    app = an_app(root)
    async with app.run_test(size=SIZE) as pilot:
        await wait_built(app, pilot)
        dialog = await open_dialog(app, pilot, "#btn-raw-open")
        dialog.query_one("#editor-raw", TextArea).text = "FROM alpine\n"
        await pilot.press("escape")
        await wait_built(app, pilot)
        assert not isinstance(app.screen, RawFileDialog)
    assert recipe(root).read_text(encoding="utf-8") == USER_LINES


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
        dialog.query_one("#input-answers-base", Input).value = "ubuntu:24.04"
        await pilot.pause()
        await pilot.press("escape")
        await wait_built(app, pilot)
        assert not isinstance(app.screen, AnswersDialog)
    assert (env_dir(root) / "devpods.toml").read_text(encoding="utf-8") == A_TOML


async def test_a_tool_chip_ticks_in_place_and_is_saved(root):
    app = an_app(root)
    async with app.run_test(size=SIZE) as pilot:
        await wait_built(app, pilot)
        dialog = await open_dialog(app, pilot, "#btn-answers-open")
        chip = next(b for b in dialog.query(Button) if b.name == "python")
        assert "\u2713" not in str(chip.label)
        chip.press()
        await pilot.pause()
        # The tick is in the label and not only in the colour, because a
        # colour is not something a test -- or a colour-blind reader -- can
        # read back.
        chip = next(b for b in dialog.query(Button) if b.name == "python")
        assert "\u2713" in str(chip.label)
        # And nothing on disk until Save: the window is the draft.
        assert not (env_dir(root) / "devpods.toml").exists()
        await answer_dialog(app, pilot, "#btn-answers-save")
        await wait_built(app, pilot)
    # Read back through `tomllib`, not as a substring: `tomli_w` writes a
    # multi-line array, so a string assertion tests the writer's formatting
    # rather than the answer.
    written = tomllib.loads((env_dir(root) / "devpods.toml").read_text(encoding="utf-8"))
    assert written["tools"] == ["python"]


async def test_the_package_count_follows_the_chips(root):
    """The one visible consequence inside the window has to answer the tick.

    Read off a spec harvested from the fields as they stand, not off the record
    the window was opened with -- which is a distinction nothing else in this
    file can see, because every other assertion is about what reaches the disk.
    """
    app = an_app(root)
    async with app.run_test(size=SIZE) as pilot:
        await wait_built(app, pilot)
        dialog = await open_dialog(app, pilot, "#btn-answers-open")
        before = str(dialog.query_one("#answers-packages", Static).render())
        next(b for b in dialog.query(Button) if b.name == "build").press()
        await pilot.pause()
        after = str(dialog.query_one("#answers-packages", Static).render())
        assert before != after
        assert after.startswith(f"{len(packages_for(_spec_with_tools('build')))} apt")


async def test_the_window_saves_in_drawing_order_not_set_order(root):
    # `tools` is written to a file somebody reads and diffs. A list built from
    # a set reorders itself per save; `node` before `build` is the pair that
    # tells the two apart, since TOOL_SETS draws build first.
    app = an_app(root)
    async with app.run_test(size=SIZE) as pilot:
        await wait_built(app, pilot)
        dialog = await open_dialog(app, pilot, "#btn-answers-open")
        for name in ("node", "build"):
            next(b for b in dialog.query(Button) if b.name == name).press()
            await pilot.pause()
        await answer_dialog(app, pilot, "#btn-answers-save")
        await wait_built(app, pilot)
    written = tomllib.loads((env_dir(root) / "devpods.toml").read_text(encoding="utf-8"))
    assert written["tools"] == ["build", "node"]


async def test_saving_the_build_answers_keeps_the_run_ones(root):
    """The window asks about four things and must not drop the other three.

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
        dialog.query_one("#input-answers-base", Input).value = "ubuntu:24.04"
        await pilot.pause()
        await answer_dialog(app, pilot, "#btn-answers-save")
        await wait_built(app, pilot)
    written = tomllib.loads((env_dir(root) / "devpods.toml").read_text(encoding="utf-8"))
    assert written["base"] == "ubuntu:24.04"
    assert written["auto_mount_credentials"] is False
    assert written["mounts"] == [
        {"source": "$HOME/.ssh", "target": "/home/dev/.ssh", "options": "z,ro"}
    ]


async def test_an_emptied_base_field_is_the_default_not_an_empty_from(root):
    (env_dir(root) / "devpods.toml").write_text(A_TOML, encoding="utf-8")
    app = an_app(root)
    async with app.run_test(size=SIZE) as pilot:
        await wait_built(app, pilot)
        dialog = await open_dialog(app, pilot, "#btn-answers-open")
        dialog.query_one("#input-answers-base", Input).value = "  "
        await pilot.pause()
        await answer_dialog(app, pilot, "#btn-answers-save")
        view = await wait_built(app, pilot)
        # The card shows the FILE now, and the file's own first line happens to
        # be `FROM debian:trixie-slim` -- so asserting that string on screen
        # would pass whatever the field was saved as. The record is the proof.
        assert "A re-render from devpods.toml" in page_text(view)
    written = tomllib.loads((env_dir(root) / "devpods.toml").read_text(encoding="utf-8"))
    assert written["base"] == "debian:trixie-slim"


async def test_the_card_counts_what_the_saved_answers_would_render(root):
    """The one line on the card that is not the file, and a saved change moves it.

    The card used to draw the rendered block itself, which is the thing the
    editor replaced: what survives of "this is what devpods would write" is the
    arithmetic -- the lines and the package count -- and it is still read off
    the record rather than off the file.
    """
    (env_dir(root) / "devpods.toml").write_text('container_user = "dev"\n', encoding="utf-8")
    bare = len(packages_for(EnvironmentSpec()))
    with_python = len(packages_for(_spec_with_tools("python")))
    assert bare != with_python
    app = an_app(root)
    async with app.run_test(size=SIZE) as pilot:
        view = await wait_built(app, pilot)
        assert f"installing {bare} apt package(s)" in page_text(view)
        dialog = await open_dialog(app, pilot, "#btn-answers-open")
        next(b for b in dialog.query(Button) if b.name == "python").press()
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
        assert "last FROM" in page_text(view) or "LAST FROM" in page_text(view)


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
        # The way out is the file itself, which is a door on the list and so
        # is there whatever the recipe card says.
        assert view.query("#btn-raw-open")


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


async def test_the_refusal_does_not_stop_the_editor(root):
    block = render(EnvironmentSpec())
    broken = f"{MARKER_OPEN}\n{block}\n"
    recipe(root).write_text(broken, encoding="utf-8")
    app = an_app(root)
    async with app.run_test(size=SIZE) as pilot:
        await wait_built(app, pilot)
        dialog = await open_dialog(app, pilot, "#btn-raw-open")
        assert dialog.query_one("#editor-raw", TextArea).text == broken


async def test_the_editor_writes_what_is_in_it(root):
    recipe(root).write_text(USER_LINES, encoding="utf-8")
    app = an_app(root)
    async with app.run_test(size=SIZE) as pilot:
        await wait_built(app, pilot)
        dialog = await open_dialog(app, pilot, "#btn-raw-open")
        dialog.query_one("#editor-raw", TextArea).text = "FROM alpine\n# whatever I like\n"
        await answer_dialog(app, pilot, "#btn-raw-save")
        await wait_built(app, pilot)
    assert recipe(root).read_text(encoding="utf-8") == "FROM alpine\n# whatever I like\n"


async def test_cancelling_the_editor_writes_nothing(root):
    recipe(root).write_text(USER_LINES, encoding="utf-8")
    app = an_app(root)
    async with app.run_test(size=SIZE) as pilot:
        await wait_built(app, pilot)
        dialog = await open_dialog(app, pilot, "#btn-raw-open")
        dialog.query_one("#editor-raw", TextArea).text = "FROM alpine\n"
        await answer_dialog(app, pilot, "#btn-raw-cancel")
        await wait_built(app, pilot)
    assert recipe(root).read_text(encoding="utf-8") == USER_LINES


async def test_the_editor_does_not_refuse_to_close_on_a_file_it_dislikes(root):
    # The one control that exists to get out of a refusal must not be able to
    # become a trap. Saving a file devpods cannot read is allowed; the page
    # says so afterwards, where there is still a door back in.
    block = render(EnvironmentSpec())
    recipe(root).write_text(USER_LINES, encoding="utf-8")
    app = an_app(root)
    async with app.run_test(size=SIZE) as pilot:
        await wait_built(app, pilot)
        dialog = await open_dialog(app, pilot, "#btn-raw-open")
        dialog.query_one("#editor-raw", TextArea).text = f"{block}\n{block}\n"
        await answer_dialog(app, pilot, "#btn-raw-save")
        view = await wait_built(app, pilot)
        assert "2 opening" in page_text(view)
        assert view.query("#btn-raw-open")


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
        assert dialog.query_one("#input-answers-base", Input).value == "alpine:3.20"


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
    """Fourteen rows is measured rather than chosen.

    The editor sits under a card title and a count that wraps, in a page that
    also holds the environment list -- and the window's editor is twenty rows.
    At twenty here the bottom of the file is off the screen, which is the same
    mistake that moved the editor into a window the first time; the buttons
    above it are the other half of the same arithmetic.
    """
    recipe(root).write_text(splice(USER_LINES, render(EnvironmentSpec())), encoding="utf-8")
    app = an_app(root)
    async with app.run_test(size=SIZE) as pilot:
        view = await wait_built(app, pilot)
        screen = app.screen.region
        assert screen.contains_region(editor(view).region), editor(view).region
        assert screen.contains_region(view.query_one("#btn-recipe-edit", Button).region)
