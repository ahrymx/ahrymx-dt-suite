"""The Agent page: four questions, and the one act it will not take alone.

What is defended here beyond "the page draws":

* **A refusal is drawn, not discovered.** With no agent environment the page
  offers the door that makes one; with one but no image it says build it first
  and Start session is disabled with the reason above it. Nothing on this page
  is a button that fails when pressed.
* **The session is a suspension, not a stream.** The build below it IS streamed
  -- it is the fourth `StreamLog` call site -- so the two have to be told apart:
  a build reaches `stream()`, a session reaches the patched seam, and neither
  reaches the other.
* **The page's own fill never announces.** `after_build` fills inside
  `prevent(DataTable.RowHighlighted)`, so the cursor it restores is not
  mistaken for the reader moving, and a highlight records the row **without
  rebuilding** -- `views/mounts.py` carries the long version of why.
* **Applying asks first, and applies the row under the cursor.** One press per
  environment, never a batch, and the detail names the backup, the re-render,
  and a `FROM` of the agent's own when the revision has one.

The session seam is patched autouse by `tests/conftest.py`; `no_session` is the
list of calls, and `session_writes` is a session that writes a revision before
it returns. The drop lives in a tmp directory because the real one is under
`$XDG_DATA_HOME`, and a page test that read it would read the box's own.

Mutants planted one at a time, the suite run, the file restored, the count
recorded. Baseline: **769 passing, 0 failing**
-- the suite less `test_installer.py`, which no mutant in a Python file can
reach.

    agent.py (view): applying acts on the first row, not the cursor  2 failures
    agent.py (view): the page's fill is not prevented from announcing 1
    agent.py (view): a highlighted row rebuilds the page             1
    agent.py (view): Start is offered with no image                  1
    agent.py (view): the preview is read from the box it draws       1
    agent.py (view): applying acts without the dialog's answer       1
    agent.py (view): Cancel does not reach the stream                1
    agent.py (view): leaving the page mid-build orphans it           1
    agent.py (view): the stray FROM is not named on the confirmation 1
    agent.py (view): the copy button is wired to Cancel beside it   3 (777)
    agent.py (view): the copy button is taken away while it runs    1 (777)
    stream_log.py: copy takes the last line instead of the log      1 (777)

Nearly every row is a 1, and that is a fact about the page rather than about
the suite: this page has one of everything -- one environment card, one
session, one log, one drop table, one act apiece -- so each mistake has
exactly one assertion that can see it. Round 7's statistics page is the other
side of that coin and worth reading beside this file: a page with one of
everything is also a page whose counts and totals are the same number, and
three of its mutants measured zero for exactly that reason.

**`the preview is read from the box it draws` is a defect this suite found, not
a mutant invented against it.** The card used to build its command line from
`_brief()`, which reads `#input-agent-target` -- a widget that does not exist
yet while `build()` is running. So `session_command` was answered with an empty
target, refused, and the card drew **nothing at all**: no command, and no
reason either. The fix is to resolve the preview from the environment in hand
and leave the act reading the live box, and this row is what keeps the two
apart.

**`a highlighted row rebuilds the page` is measured by widget identity**, not
by state: the cursor restore reaches the same place either way, so the only
thing that can tell a record from a rebuild is whether the table is the same
object. The repo learnt that on the page the Statistics one replaced, where
the same row measured zero first.
"""

from __future__ import annotations

from pathlib import Path

import pytest
from fake_podman import StreamingPodman, StubStream
from textual.widgets import Button, DataTable, Input, Label, Select
from ui_helpers import (
    answer_dialog,
    dialog_text,
    open_dialog,
    press_button,
    wait_built,
    watch_highlights,
)

from devpods.core.agent import AGENT_ENV_NAME, DROP_RECIPE
from devpods.core.containerfile import MARKER_CLOSE, MARKER_OPEN
from devpods.services.agent import AgentService
from devpods.ui.app import DevpodsApp
from devpods.ui.format import NO_PODMAN
from devpods.ui.views.agent import AgentView

SIZE = (140, 45)
AGENT_IMAGE = f"devpod-{AGENT_ENV_NAME}:latest"


def an_app(root: Path, base: Path, engine=None, selected_env: str | None = None) -> DevpodsApp:
    """The app on the Agent page, with a fake engine and a tmp drop."""
    app = DevpodsApp(root=root, initial_category="agent")
    app.selected_env = selected_env
    app.engine = engine or StreamingPodman(images_built=(AGENT_IMAGE,))
    # `base` is an argument on the service for exactly this: the real drop is
    # under `$XDG_DATA_HOME`, and a page test that read it would read the box's.
    app.agent = AgentService(engine=app.engine, discovery=app.discovery, base=base)
    return app


def text_of(widget) -> str:
    return str(widget.render())


def page_text(view) -> str:
    return "\n".join(text_of(label) for label in view.query(Label))


def rows_of(table: DataTable) -> list[list[str]]:
    return [
        [str(cell) for cell in table.get_row_at(index)] for index in range(table.row_count)
    ]


def write_drop(base: Path, dev_env: str, text: str) -> Path:
    directory = base / dev_env
    directory.mkdir(parents=True, exist_ok=True)
    path = directory / DROP_RECIPE
    path.write_text(text, encoding="utf-8")
    return path


@pytest.fixture
def drop(tmp_path) -> Path:
    """The drop root the page is pointed at. Not created: the page makes it."""
    return tmp_path / "drop"


# -- podman is not here ------------------------------------------------------


async def test_a_missing_podman_is_a_panel_and_no_session_card(root, drop):
    """The page cannot answer one of its four questions without podman.

    So it asks none of them: no Create button either, because the environment
    it would make could not be built.
    """
    app = an_app(root, drop, StreamingPodman(available=False))
    async with app.run_test(size=SIZE) as pilot:
        view = await wait_built(app, pilot)
        text = page_text(view)
        assert "podman is not installed (apt install podman)" in text
        assert NO_PODMAN in text
        assert len(view.query("#btn-agent-session")) == 0
        assert len(view.query("#btn-agent-create")) == 0


# -- the environment ---------------------------------------------------------


async def test_with_no_environment_the_page_offers_the_door_that_makes_one(root, drop):
    app = an_app(root, drop)
    async with app.run_test(size=SIZE) as pilot:
        view = await wait_built(app, pilot)
        text = page_text(view)
        assert AGENT_ENV_NAME in text
        assert "not here yet" in text
        assert str(root) in text
        assert len(view.query("#btn-agent-create")) == 1
        assert len(view.query("#btn-agent-build")) == 0


async def test_creating_the_environment_writes_it_and_redraws(root, drop):
    """One press, and the page is about the next question instead.

    No confirmation: it makes a directory that was not there, which is the
    Launch page's own standard for an act that takes nothing away.
    """
    app = an_app(root, drop)
    async with app.run_test(size=SIZE) as pilot:
        view = await wait_built(app, pilot)
        await press_button(app, pilot, "#btn-agent-create")
        view = await wait_built(app, pilot)
        assert (root / AGENT_ENV_NAME / DROP_RECIPE).is_file()
        assert len(view.query("#btn-agent-create")) == 0
        assert len(view.query("#btn-agent-build")) == 1


async def test_an_unbuilt_environment_says_so_and_offers_build(root_with_agent, drop):
    app = an_app(root_with_agent, drop, StreamingPodman(images_built=()))
    async with app.run_test(size=SIZE) as pilot:
        view = await wait_built(app, pilot)
        text = page_text(view)
        assert f"{AGENT_IMAGE}: not built yet" in text
        assert text_of(view.query_one("#btn-agent-build", Button)) == "1 │ Build image"


async def test_a_built_environment_offers_a_rebuild(root_with_agent, drop):
    app = an_app(root_with_agent, drop)
    async with app.run_test(size=SIZE) as pilot:
        view = await wait_built(app, pilot)
        assert f"{AGENT_IMAGE}: built" in page_text(view)
        assert text_of(view.query_one("#btn-agent-build", Button)) == "1 │ Rebuild image"


async def test_the_card_says_its_recipe_is_an_ordinary_one(root_with_agent, drop):
    """Decision 1's whole point, in one line on the card.

    The agent environment is a devpods environment: its Containerfile is on the
    Containerfile page and a reader may edit it there like any other.
    """
    app = an_app(root_with_agent, drop)
    async with app.run_test(size=SIZE) as pilot:
        view = await wait_built(app, pilot)
        assert "Containerfile page" in page_text(view)


# -- the build ---------------------------------------------------------------


async def test_building_streams_rather_than_running(root_with_agent, drop):
    """The fourth `StreamLog` call site, and it behaves like the other three."""
    engine = StreamingPodman(images_built=(AGENT_IMAGE,))
    app = an_app(root_with_agent, drop, engine)
    async with app.run_test(size=SIZE) as pilot:
        await wait_built(app, pilot)
        await press_button(app, pilot, "#btn-agent-build")
        view = await wait_built(app, pilot)
        assert engine.streamed
        assert engine.streamed[0][:2] == ["podman", "build"]
        assert AGENT_IMAGE in engine.streamed[0]
        assert len(view.query("#log-agent-build")) == 1


async def test_the_build_log_is_not_on_the_page_until_there_is_one(root_with_agent, drop):
    app = an_app(root_with_agent, drop)
    async with app.run_test(size=SIZE) as pilot:
        view = await wait_built(app, pilot)
        assert len(view.query("#log-agent-build")) == 0


async def test_cancel_terminates_the_running_build(root_with_agent, drop):
    app = an_app(root_with_agent, drop)
    async with app.run_test(size=SIZE) as pilot:
        view = await wait_built(app, pilot)
        view._log._stream = StubStream(["x"])
        view._log.lines = ["$ podman build"]
        view.rebuild()
        await wait_built(app, pilot)
        await press_button(app, pilot, "#btn-agent-build-cancel")
        assert view._log._stream.cancel_calls == 1


async def test_copy_puts_the_whole_log_on_the_clipboard(root_with_agent, drop):
    """What a failing build is for: the lines, not the part that fits.

    Taken from `lines`, so a log longer than the card -- or wider, since the
    `RichLog` does not wrap -- copies whole. `App.copy_to_clipboard` keeps what
    it sent in `app.clipboard`, which is the only place a test can read it: the
    sending itself is an escape sequence out of the terminal.
    """
    app = an_app(root_with_agent, drop)
    async with app.run_test(size=SIZE) as pilot:
        view = await wait_built(app, pilot)
        view._log.lines = ["$ podman build", "STEP 11/13: RUN npm install -g", "a" * 400]
        view.rebuild()
        await wait_built(app, pilot)
        await press_button(app, pilot, "#btn-agent-build-copy")
        assert app.clipboard == "$ podman build\nSTEP 11/13: RUN npm install -g\n" + "a" * 400


async def test_copy_is_offered_while_the_build_is_still_running(root_with_agent, drop):
    """Unlike Cancel, it is never disabled -- and a running build is when it is wanted.

    The card is not drawn without output at all, so there is no state in which
    the button is on the page and has nothing to copy.
    """
    app = an_app(root_with_agent, drop)
    async with app.run_test(size=SIZE) as pilot:
        view = await wait_built(app, pilot)
        view._log._stream = StubStream(["x"])
        view._log.lines = ["$ podman build"]
        view.rebuild()
        await wait_built(app, pilot)
        assert not view.query_one("#btn-agent-build-copy", Button).disabled
        assert view.query_one("#btn-agent-build-cancel", Button).disabled is False
        await press_button(app, pilot, "#btn-agent-build-copy")
        assert app.clipboard == "$ podman build"


async def test_leaving_the_page_mid_build_cancels_the_process(root_with_agent, drop):
    """The process is devpods' and must not outlive the app.

    Removal, not navigation: the app keeps built pages in a `ContentSwitcher`,
    so navigating away unmounts nothing. What `on_unmount` is really for is the
    app's own shutdown, which is what `test_ui_app.py` pins about the
    switcher.
    """
    app = an_app(root_with_agent, drop)
    async with app.run_test(size=SIZE) as pilot:
        view = await wait_built(app, pilot)
        view._log._stream = StubStream(["x"])
        await view.remove()
        await pilot.pause()
        assert view._log._stream.cancel_calls == 1


# -- the session -------------------------------------------------------------


async def test_the_session_card_says_what_the_container_sees(root_with_agent, drop):
    app = an_app(root_with_agent, drop)
    async with app.run_test(size=SIZE) as pilot:
        view = await wait_built(app, pilot)
        text = page_text(view)
        assert "/envs" in text
        assert "read-only" in text
        assert "/out" in text
        assert "~/.claude" in text


async def test_the_command_is_shown_before_it_is_run(root_with_agent, drop):
    """As the Launch page shows its own. A suspension is worth seeing first.

    Drawn from the environment in hand, not from the box on the card: `build()`
    runs before that Input is mounted, so a preview that read it would be a
    refusal of the page's own making. Measured -- it drew nothing at all.
    """
    app = an_app(root_with_agent, drop, selected_env="env-a")
    async with app.run_test(size=SIZE) as pilot:
        view = await wait_built(app, pilot)
        lines = [
            text_of(label) for label in view.query(Label) if "podman run" in text_of(label)
        ]
        assert len(lines) == 1
        assert f"{root_with_agent}:/envs:ro" in lines[0]
        assert lines[0].endswith("claude")


async def test_with_nothing_in_hand_the_card_says_to_name_one(root_with_agent, drop):
    """The refusal is drawn, and the box that answers it is right above it.

    Start stays enabled, deliberately: the target is a live Input and the page
    does not rebuild per keystroke, so a button disabled on it would still be
    disabled after the reader typed. Every refusal a reader cannot fix from
    this card disables it instead.
    """
    app = an_app(root_with_agent, drop, selected_env=None)
    async with app.run_test(size=SIZE) as pilot:
        view = await wait_built(app, pilot)
        assert "name it first" in page_text(view)
        assert not view.query_one("#btn-agent-session", Button).disabled


async def test_with_no_image_start_is_refused_with_the_reason_beside_it(root_with_agent, drop):
    """The refusal is resolved before the button is drawn, not when it is pressed."""
    app = an_app(root_with_agent, drop, StreamingPodman(images_built=()))
    async with app.run_test(size=SIZE) as pilot:
        view = await wait_built(app, pilot)
        assert view.query_one("#btn-agent-session", Button).disabled
        assert "not built yet" in page_text(view)
        assert not any("podman run" in text_of(label) for label in view.query(Label))


async def test_the_target_is_prefilled_from_the_environment_in_hand(root_with_agent, drop):
    """The page has no environment list of its own, so it starts from the app's.

    Which is the one the reader has been working on everywhere else -- and it
    is still an `Input`, because a session may be about a new environment that
    is not in any list yet.
    """
    app = an_app(root_with_agent, drop, selected_env="ENV-B")
    async with app.run_test(size=SIZE) as pilot:
        view = await wait_built(app, pilot)
        assert view.query_one("#input-agent-target", Input).value == "ENV-B"


async def test_starting_a_session_suspends_and_reads_the_drop(
    root_with_agent, drop, session_writes
):
    calls = session_writes(drop, "env-a", "FROM debian:trixie-slim\nRUN echo new\n")
    app = an_app(root_with_agent, drop, selected_env="env-a")
    async with app.run_test(size=SIZE) as pilot:
        view = await wait_built(app, pilot)
        await press_button(app, pilot, "#btn-agent-session")
        view = await wait_built(app, pilot)
        assert len(calls) == 1
        assert rows_of(view.query_one("#table-drops", DataTable))[0][0] == "env-a"


async def test_a_session_with_nothing_named_is_not_started(root_with_agent, drop, no_session):
    """A session is about one environment: that is what makes the drop a path."""
    app = an_app(root_with_agent, drop, selected_env="")
    async with app.run_test(size=SIZE) as pilot:
        view = await wait_built(app, pilot)
        view.query_one("#input-agent-target", Input).value = "  "
        await press_button(app, pilot, "#btn-agent-session")
        await pilot.pause()
        assert no_session == []


async def test_what_the_reader_types_reaches_the_brief(root_with_agent, drop):
    """The wanted line is the person's own sentence, verbatim.

    Read off the page at the moment the session starts, not stored -- so what
    is in the box is what the agent is told.
    """
    app = an_app(root_with_agent, drop, selected_env="env-a")
    async with app.run_test(size=SIZE) as pilot:
        view = await wait_built(app, pilot)
        view.query_one("#input-agent-wanted", Input).value = "rust and ripgrep"
        await press_button(app, pilot, "#btn-agent-session")
        await wait_built(app, pilot)
        assert "rust and ripgrep" in (drop / "CLAUDE.md").read_text(encoding="utf-8")


# -- what came back ----------------------------------------------------------


async def test_an_empty_drop_names_the_path_a_session_writes(root_with_agent, drop):
    app = an_app(root_with_agent, drop)
    async with app.run_test(size=SIZE) as pilot:
        view = await wait_built(app, pilot)
        assert "/out/<environment>/Containerfile" in page_text(view)
        assert len(view.query("#table-drops")) == 0


async def test_a_revision_is_a_row_with_its_length_and_state(root_with_agent, drop):
    write_drop(drop, "env-a", "FROM debian:trixie-slim\nRUN echo one\n")
    app = an_app(root_with_agent, drop)
    async with app.run_test(size=SIZE) as pilot:
        view = await wait_built(app, pilot)
        assert rows_of(view.query_one("#table-drops", DataTable)) == [["env-a", "2", "ready"]]
        assert not view.query_one("#btn-drop-apply", Button).disabled


async def test_a_revision_that_cannot_be_applied_says_why_in_the_row_and_below_it(
    root_with_agent, drop
):
    """Twice, and on purpose: the cell is the list, the line is the reason.

    A state cell wide enough for the whole sentence would push the table off a
    narrow terminal, so the row carries as much as fits and the line below the
    table carries all of it.
    """
    write_drop(drop, "env-typo", "FROM debian:trixie-slim\n")
    app = an_app(root_with_agent, drop)
    async with app.run_test(size=SIZE) as pilot:
        view = await wait_built(app, pilot)
        rows = rows_of(view.query_one("#table-drops", DataTable))
        assert rows[0][0] == "env-typo"
        assert rows[0][2] != "ready"
        assert "no environment of that name" in page_text(view)
        assert view.query_one("#btn-drop-apply", Button).disabled
        # Removable, though: a revision nobody can apply is exactly the one a
        # reader wants out of the way.
        assert not view.query_one("#btn-drop-remove", Button).disabled


async def test_the_pages_own_fill_announces_nothing(root_with_agent, drop, monkeypatch):
    """`prevent(DataTable.RowHighlighted)` around the fill, and the only way to

    tell the wrapper from its absence is to count arrivals: the cursor restore
    reaches the same end state either way.
    """
    heard = watch_highlights(monkeypatch, AgentView)
    write_drop(drop, "env-a", "FROM debian:trixie-slim\n")
    write_drop(drop, "ENV-B", "FROM debian:trixie-slim\n")
    app = an_app(root_with_agent, drop)
    async with app.run_test(size=SIZE) as pilot:
        await wait_built(app, pilot)
        assert heard == []


async def test_a_highlight_records_the_row_without_rebuilding(root_with_agent, drop):
    """The repo's rule, and the assertion that can see it: widget identity.

    A page that rebuilt here would throw the table away and mount another --
    with the cursor back at the top, under the arrow key that just moved it.
    """
    write_drop(drop, "env-a", "FROM debian:trixie-slim\n")
    write_drop(drop, "ENV-B", "# not a recipe\n")
    app = an_app(root_with_agent, drop)
    async with app.run_test(size=SIZE) as pilot:
        view = await wait_built(app, pilot)
        table = view.query_one("#table-drops", DataTable)
        table.cursor_coordinate = (1, 0)
        await pilot.pause()
        assert view._row == 1
        assert view.query_one("#table-drops", DataTable) is table
        # And the one thing that does answer to the cursor has answered.
        assert view.query_one("#btn-drop-apply", Button).disabled


# -- applying ----------------------------------------------------------------


async def test_applying_asks_first_and_names_what_it_will_do(root_with_agent, drop):
    write_drop(drop, "env-a", "FROM debian:trixie-slim\nRUN echo new\n")
    app = an_app(root_with_agent, drop)
    async with app.run_test(size=SIZE) as pilot:
        await wait_built(app, pilot)
        screen = await open_dialog(app, pilot, "#btn-drop-apply")
        text = dialog_text(screen)
        assert "env-a" in text
        assert "Containerfile.bak" in text
        assert "devpods.toml" in text
        # Nothing has happened yet.
        assert not list((root_with_agent / "env-a").glob("Containerfile.bak.*"))


async def test_a_refused_confirmation_leaves_the_recipe_alone(root_with_agent, drop):
    write_drop(drop, "env-a", "FROM debian:trixie-slim\nRUN echo new\n")
    before = (root_with_agent / "env-a" / DROP_RECIPE).read_text(encoding="utf-8")
    app = an_app(root_with_agent, drop)
    async with app.run_test(size=SIZE) as pilot:
        await wait_built(app, pilot)
        await open_dialog(app, pilot, "#btn-drop-apply")
        await answer_dialog(app, pilot, "#btn-dialog-no")
        await wait_built(app, pilot)
        assert (root_with_agent / "env-a" / DROP_RECIPE).read_text(encoding="utf-8") == before


async def test_a_confirmed_apply_writes_the_rerendered_recipe(root_with_agent, drop):
    write_drop(drop, "env-a", "FROM debian:trixie-slim\nRUN echo new\n")
    app = an_app(root_with_agent, drop)
    async with app.run_test(size=SIZE) as pilot:
        await wait_built(app, pilot)
        await open_dialog(app, pilot, "#btn-drop-apply")
        await answer_dialog(app, pilot, "#btn-dialog-yes")
        await wait_built(app, pilot)
        written = (root_with_agent / "env-a" / DROP_RECIPE).read_text(encoding="utf-8")
        assert MARKER_OPEN in written and MARKER_CLOSE in written
        assert "RUN echo new" in written
        assert list((root_with_agent / "env-a").glob("Containerfile.bak.*"))
        # Kept: it is the only copy of what the session said.
        assert (drop / "env-a" / DROP_RECIPE).is_file()


async def test_applying_acts_on_the_highlighted_row_not_the_first(root_with_agent, drop):
    """One press per environment, never a batch -- and never the wrong one."""
    write_drop(drop, "ENV-B", "FROM debian:trixie-slim\nRUN echo bee\n")
    write_drop(drop, "env-a", "FROM debian:trixie-slim\nRUN echo ay\n")
    app = an_app(root_with_agent, drop)
    async with app.run_test(size=SIZE) as pilot:
        view = await wait_built(app, pilot)
        rows = rows_of(view.query_one("#table-drops", DataTable))
        second = rows[1][0]
        view.query_one("#table-drops", DataTable).cursor_coordinate = (1, 0)
        await pilot.pause()
        await open_dialog(app, pilot, "#btn-drop-apply")
        assert second in dialog_text(app.screen)
        await answer_dialog(app, pilot, "#btn-dialog-yes")
        await wait_built(app, pilot)
        other = "env-a" if second == "ENV-B" else "ENV-B"
        assert "echo" in (root_with_agent / second / DROP_RECIPE).read_text(encoding="utf-8")
        assert "echo" not in (root_with_agent / other / DROP_RECIPE).read_text(encoding="utf-8")


async def test_a_revision_with_a_from_of_its_own_is_warned_about_on_the_dialog(
    root_with_agent, drop
):
    """It builds. It just does not build what the block says.

    podman takes the last `FROM` as the final stage, so this is a warning on
    the confirmation rather than a refusal -- the person decides.
    """
    write_drop(
        drop,
        "env-a",
        f"{MARKER_OPEN}\nFROM debian:trixie-slim\n{MARKER_CLOSE}\nFROM alpine\nRUN echo hi\n",
    )
    app = an_app(root_with_agent, drop)
    async with app.run_test(size=SIZE) as pilot:
        await wait_built(app, pilot)
        screen = await open_dialog(app, pilot, "#btn-drop-apply")
        text = dialog_text(screen)
        assert "FROM of its own" in text
        assert "final stage" in text


# -- removing ----------------------------------------------------------------


async def test_removing_asks_first_and_says_the_environment_is_untouched(
    root_with_agent, drop
):
    write_drop(drop, "env-a", "FROM debian:trixie-slim\n")
    app = an_app(root_with_agent, drop)
    async with app.run_test(size=SIZE) as pilot:
        await wait_built(app, pilot)
        screen = await open_dialog(app, pilot, "#btn-drop-remove")
        text = dialog_text(screen)
        assert "only copy" in text
        assert "not touched" in text


async def test_a_confirmed_remove_takes_the_revision_and_not_the_recipe(
    root_with_agent, drop
):
    write_drop(drop, "env-a", "FROM debian:trixie-slim\n")
    app = an_app(root_with_agent, drop)
    async with app.run_test(size=SIZE) as pilot:
        await wait_built(app, pilot)
        await open_dialog(app, pilot, "#btn-drop-remove")
        await answer_dialog(app, pilot, "#btn-dialog-yes")
        view = await wait_built(app, pilot)
        assert not (drop / "env-a").exists()
        assert (root_with_agent / "env-a" / DROP_RECIPE).is_file()
        assert len(view.query("#table-drops")) == 0


# -- claude alias selection --------------------------------------------------


async def test_agent_environment_has_select_alias_button(root_with_agent, drop):
    """The agent environment card offers selecting an alias."""
    app = an_app(root_with_agent, drop)
    async with app.run_test(size=SIZE) as pilot:
        view = await wait_built(app, pilot)
        assert view.query_one("#btn-agent-alias", Button) is not None
        assert "Claude alias: default (claude)" in page_text(view)


async def test_select_alias_dialog_updates_alias_and_command(
    root_with_agent, drop, monkeypatch, tmp_path
):
    """Choosing an account updates settings, the alias label, and the session preview."""
    claude_dir = tmp_path / ".claude"
    claude_dir.mkdir(parents=True)
    gm_dir = claude_dir / "gm"
    gm_dir.mkdir()
    (gm_dir / ".claude.json").write_text("{}", encoding="utf-8")

    monkeypatch.setenv("HOME", str(tmp_path))

    from devpods.core.settings import read_settings

    app = an_app(root_with_agent, drop, selected_env="env-a")
    async with app.run_test(size=SIZE) as pilot:
        view = await wait_built(app, pilot)
        assert "CLAUDE_CONFIG_DIR" not in page_text(view)

        dialog = await open_dialog(app, pilot, "#btn-agent-alias")
        select = dialog.query_one("#select-agent-alias", Select)
        select.value = "gm"
        await answer_dialog(app, pilot, "#btn-dialog-select")
        view = await wait_built(app, pilot)

        assert read_settings().agent_alias == "gm"
        assert "Claude alias: claude-gm" in page_text(view)
        text = page_text(view)
        assert "CLAUDE_CONFIG_DIR=/home/dev/.claude/gm" in text
        assert "XDG_CONFIG_HOME=/home/dev/.claude/gm/.config" in text


async def test_session_starts_with_selected_alias(
    root_with_agent, drop, no_session, monkeypatch, tmp_path
):
    """Starting a session includes the alias environment variables and mount."""
    claude_dir = tmp_path / ".claude"
    claude_dir.mkdir(parents=True)
    ol_dir = claude_dir / "ol"
    ol_dir.mkdir()
    (ol_dir / ".claude.json").write_text("{}", encoding="utf-8")

    monkeypatch.setenv("HOME", str(tmp_path))

    from devpods.core.settings import update_settings

    update_settings(agent_alias="ol")

    app = an_app(root_with_agent, drop, selected_env="env-a")
    async with app.run_test(size=SIZE) as pilot:
        view = await wait_built(app, pilot)
        assert "Claude alias: claude-ol" in page_text(view)
        await press_button(app, pilot, "#btn-agent-session")
        assert len(no_session) == 1
        argv = no_session[0]
        assert "CLAUDE_CONFIG_DIR=/home/dev/.claude/ol" in argv
        assert "XDG_CONFIG_HOME=/home/dev/.claude/ol/.config" in argv
        expected_mount = f"{ol_dir / '.claude.json'}:/home/dev/.claude.json:z"
        assert expected_mount in argv


async def test_select_alias_dialog_cancel_keeps_current(root_with_agent, drop):
    """Cancelling the dialog preserves the existing alias setting."""
    from devpods.core.settings import read_settings, update_settings

    update_settings(agent_alias="")

    app = an_app(root_with_agent, drop)
    async with app.run_test(size=SIZE) as pilot:
        view = await wait_built(app, pilot)
        assert "Claude alias: default (claude)" in page_text(view)

        await open_dialog(app, pilot, "#btn-agent-alias")
        await answer_dialog(app, pilot, "#btn-dialog-cancel")
        view = await wait_built(app, pilot)

        assert read_settings().agent_alias == ""
        assert "Claude alias: default (claude)" in page_text(view)


async def test_select_alias_dialog_escape_cancels(root_with_agent, drop):
    """Escape key dismisses the select alias dialog without changes."""
    app = an_app(root_with_agent, drop)
    async with app.run_test(size=SIZE) as pilot:
        await wait_built(app, pilot)
        await open_dialog(app, pilot, "#btn-agent-alias")
        assert len(app.screen_stack) == 2
        await pilot.press("escape")
        await pilot.pause()
        assert len(app.screen_stack) == 1


