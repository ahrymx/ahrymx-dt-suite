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
        assert view.query("#preview-block")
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
        assert "FROM debian:trixie-slim" in text_of(view.query_one("#preview-block", Static))
    written = tomllib.loads((env_dir(root) / "devpods.toml").read_text(encoding="utf-8"))
    assert written["base"] == "debian:trixie-slim"


async def test_the_preview_is_rendered_from_the_saved_answers(root):
    # The preview is the block that WOULD be written, so a saved change has to
    # show up in it.
    (env_dir(root) / "devpods.toml").write_text('container_user = "dev"\n', encoding="utf-8")
    app = an_app(root)
    async with app.run_test(size=SIZE) as pilot:
        view = await wait_built(app, pilot)
        assert "python3-venv" not in text_of(view.query_one("#preview-block", Static))
        dialog = await open_dialog(app, pilot, "#btn-answers-open")
        next(b for b in dialog.query(Button) if b.name == "python").press()
        await pilot.pause()
        await answer_dialog(app, pilot, "#btn-answers-save")
        view = await wait_built(app, pilot)
        assert "python3-venv" in text_of(view.query_one("#preview-block", Static))
    # And the recipe itself is untouched: the preview is not a write.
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
