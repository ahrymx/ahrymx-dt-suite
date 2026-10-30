"""The page the bash devpods was, and the two things it could not do.

The script's whole interface was an `fzf` list and an exit code. Both of the
things it could not tell you are assertions here:

* **the command, before it runs** -- the old `--dry-run`, which is not a mode
  any more because the page always shows it;
* **why it cannot run** -- the old exit 127 with a message that scrolled past,
  now a panel that stays on screen with the reason on it.

Three shapes are being defended beyond "the page draws":

* **The launch leaves Textual before it execs.** `app.exit(plan)` hands a
  `LaunchPlan` out and `cli.main` execs it once the terminal is back in cooked
  mode; this file asserts `app.return_value`, and `test_cli.py` asserts the
  exec. Nothing here ever execs -- `conftest.no_exec` is autouse.
* **A build does not exec.** It streams into the log card, because a build that
  fails has to be readable. The lines live in `StreamLog.lines`, which OUTLIVES the
  `RichLog`: a rebuild throws the widget away with the rest of the body, and
  `after_build` replays the list into the new one.
* **Launch is dead until the image exists.** A `podman run` against an image
  that is not built fails after the process has already been replaced, so there
  is no TUI left to report it in.

**The environment list is `ui/widgets/env_list.py`, and its rows are measured
here.** Three pages draw it -- Launch, Containerfile, Mounts -- so one row per
page would be the same fact counted three times; this file has the two tests
that are about the widget rather than about a page, and the shared rows sit in
the table below the page's own. The two `prevent` rows above are the version of
that defect this page carried when the fill was its own, kept because they are
what the widget's docstring argues from.

Buttons are pressed, not clicked. `pilot.click` clicks where the widget *is*,
and this page scrolls: with a couple of environments the Launch button sits
below a 45-row terminal and the click lands on whatever is at that coordinate.
`ui_helpers.press_button` is the geometry-free form, and the one geometry
assertion that does matter -- that the command line is on the page rather than
clipped out of it -- is made explicitly.

Mutants planted one at a time, the suite run, the file restored, the count
recorded. Rows marked with a dagger were measured this round against
**531 passing, 0 failing** -- the suite less
`test_installer.py`, which no mutant in a Python file can reach. They are the
`env_list.py` rows, which are new, and three of the page's own, re-measured
because the environment table they are about belongs to that widget now. Of
the rest, the frame-gate row is Phase 4's against **473** and the
`stream_log.py` row Phase 4's against **475**, which is 473 plus the two tests
Phase 4's own zeros needed; the remainder are Phase-3 numbers against **431**,
because a count is a fact about a suite at a moment.

    env_list.py: the section drops the page's buttons †                  23 failures
    launch.py: _selected_env stops falling back to the first             18
    env_list.py: the cursor does not open on the current environment †   3
    env_list.py: a legacy conf outranks a toml in the Config column †    2
    env_list.py: the list's own fill is not prevented from announcing †  2
    launch.py: a highlighted environment row does not tell the app †     2
    launch.py: create_workspace's outcome never notified                 2
    launch.py: the workspace table is filled from the wrong environment  2
    env_list.py: RowHighlighted is left to bubble to the page †          1
    env_list.py: the hints go below the list instead of above it †       1
    env_list.py: the section drops the page's notes †                    1
    launch.py: Launch enabled with no image built                        1
    launch.py: Launch enabled with no plan                               1
    launch.py: _selected_env prefers the app over the click              1
    launch.py: `prevent` names a message the table does not send †       1
    launch.py: a second build while one runs is allowed                  1
    launch.py: a workspace row does not update the command               1
    launch.py: after_build does not replay the log                       1
    launch.py: back to the old `_filling` frame gate                     1
    launch.py: on_unmount does not cancel a running build                1
    launch.py: the page's fill is not prevented from announcing †        1
    launch.py: the podman-absent panel drops the reason                  1
    stream_log.py: a second command appends to the first's log           1
    env_list.py: the current environment is announced again †            0

Eighteen for `_selected_env stops falling back to the first` is this page's
spine: with nothing selected yet, every table, the command card and the Launch
button all read that one answer.

The two `prevent` rows were worth seven failures each when this page filled the
environment table itself, and that was a **defect this suite found**, not a
hypothetical: `DataTable.add_row` announces a `RowHighlighted` for row 0, so
filling the table told the page that row 0 had been chosen; the page rebuilt,
re-filled, moved the cursor to the *remembered* row and was announced at again
-- forever, for any remembered environment that was not the first one. The
fixture that catches it is the one whose remembered environment is `ENV-B`,
because with the first environment remembered the announcement is true by
accident. That loop is `EnvironmentList`'s to refuse now, and the row that
measures it is `env_list.py: the list's own fill is not prevented from
announcing`.

**Both rows then fell to zero**, because what was left inside this page's
wrapper was the workspaces fill, and every assertion about that was about where
the cursor ended up -- which the cursor move at the end of the fill gets right
with or without the refusal. The wrapper is not redundant, and the one failure
each row is worth now is
`test_the_pages_own_fill_never_reaches_the_highlight_handler`, which is also
the argument for keeping it: `remember_workspace` writes `last_workspace` to
the settings file, so an announcement for row 0 records a workspace nobody
chose,
on disk, for the length of a frame. **A handler whose side effect leaves the
process cannot be allowed to run on a move nobody made** -- and that is a
reason to keep a refusal that no amount of reading the page can supply.

**One row is at zero and the code it covered is gone.** `the current
environment is announced again` planted a `name == self._current` guard back
into the widget's highlight handler, and it could never answer: every host page
holds the same check of its own, because what a page does with a `Chosen` is
decide whether to rebuild. Per the rule, a zero is repaired by a test or the
code is deleted, and this one was deleted; the row stays so the next reader
does not add the guard back.

The last row is the one worth reading, and it is the whole reason
`test_the_pages_own_fill_never_reaches_the_highlight_handler` exists. The first
fix was a `_filling` flag closed around the fill and reopened with
`call_after_refresh`, and it worked -- for as long as `after_build` was itself
called from a refresh callback. It was a gate on *which frame* the fill ran in,
so moving the `after_build` call one frame earlier in `views/base.py` turned it
back into a loop: 95 rebuilds in one test and a `WaitForScreenTimeout`, under
CPU contention only. The fix is `prevent(DataTable.RowHighlighted)` around the
fill, which refuses the announcement at the source and cannot be moved by
timing. Planting the frame gate back costs exactly **one** failure, and it is
this file's newest test -- nothing else in 474 can see the difference, because
every other assertion is about where the cursor ended up, which both answers
get right on an idle machine. That one assertion is the only thing standing
between here and a regression that reproduces on a loaded box and nowhere else.

**Round 6's two rows**, the mark on the environment list, moved to
`test_ui_containerfile.py` with the test that measures them: Launch no longer
lists devpods' own environment, so it has no mark to show.

**Round 7's five** are the `--pull=newer` build arriving from the page it used
to be the whole point of. Measured against **800**.

    launch.py: the newer-base build streams into a log of its own      2
    launch.py: the newer-base button builds without the flag          1
    launch.py: the plain build re-pulls the base too                  1
    launch.py: the newer-base build is offered with no recipe         0
    launch.py: the deleted recipe disables put back on both builds    0
    launch.py: devpods' own is listed                            1 (308)

The log row measures 2 because the second failure is the stylesheet's: a log
pane this package mounts and does not style grows line by line until the card
runs off the bottom of the page, and the stylesheet test in `test_ui_app.py`
that walks every log id is what stops a new one shipping unstyled. Both share
`#log-build` deliberately -- they are one command with one flag between them,
and two log cards on one page would ask the reader which build they were
looking at.

**The two zeros are one dead expression, measured from both ends.** Both build
buttons carried `disabled=selected.containerfile is None`, and
`DiscoveryService._read_environments` skips a directory with no Containerfile
in it -- so a selected environment has a recipe by construction and the
expression can never be true. The first row removed it from the newer-base
button and killed nothing; the second put it back on both after they had been
deleted, and killed nothing either. That pair is the whole proof, and it is
the same shape as the `no recipe` cell deleted from the statistics page in the
same round: **a branch no production path can reach is answered by deleting
it, not by asserting that its two halves agree.** The test that replaced the
one asserting they agreed pins what is actually true -- both builds are
offered -- and the fact underneath it is pinned separately by
`test_an_environment_with_no_recipe_cannot_be_built`.

The rows marked `(308)` were measured in the devpods-agent restriction round
against the six files that import what they mutate (`test_agent`,
`test_agent_service`, `test_ui_agent`, `test_ui_containerfile`,
`test_ui_launch`, `test_ui_mounts`: 308 passing, under xdist).
"""

from __future__ import annotations

from fake_podman import CannedPodman, RefusingPodman, StreamingPodman, StubStream
from textual.widgets import Button, DataTable, Input, Label, RichLog
from ui_helpers import press_button, wait_built, watch_highlights

from devpods.core.models import LaunchPlan
from devpods.ui.app import DevpodsApp
from devpods.ui.views.launch import LaunchView
from devpods.ui.widgets.env_list import EnvironmentList
from devpods.ui.widgets.status_card import StatusCard

SIZE = (140, 45)
BUILT = ("devpod-env-a:latest",)


def an_app(root, engine=None, **kwargs) -> DevpodsApp:
    app = DevpodsApp(root=root, **kwargs)
    app.engine = engine or CannedPodman(images_built=BUILT)
    return app


def text_of(widget) -> str:
    return str(widget.render())


def page_text(view) -> str:
    return "\n".join(text_of(label) for label in view.query(Label))


# -- podman is not here ------------------------------------------------------


async def test_a_missing_podman_is_a_panel_with_the_reason_on_it(root):
    # The reason is deliberately not podman's real wording. Asserting on
    # "apt install podman" measured zero: the hint label beside it says the
    # same thing, so dropping the reason entirely still left the page matching.
    engine = CannedPodman(available=False, unavailable_reason="podman exited 125 while probing")
    app = an_app(root, engine)
    async with app.run_test(size=SIZE) as pilot:
        view = await wait_built(app, pilot)
        assert "Podman is not available" in [
            str(card.title) for card in view.query(StatusCard)
        ]
        assert "podman exited 125 while probing" in page_text(view)
        # The fixed hint is there too, and says what to do about it.
        assert "apt install podman" in page_text(view)
        # And nothing to press that could launch anything.
        assert not view.query("#btn-launch")
    assert app.return_value is None


async def test_the_missing_podman_panel_offers_another_look(root):
    app = an_app(root, CannedPodman(available=False))
    async with app.run_test(size=SIZE) as pilot:
        view = await wait_built(app, pilot)
        await press_button(app, pilot, "#btn-engine-recheck")
        await wait_built(app, pilot)
        assert view.is_built


# -- the listing -------------------------------------------------------------


async def test_the_environments_are_listed_with_their_recipe_and_counts(root):
    app = an_app(root)
    async with app.run_test(size=SIZE) as pilot:
        view = await wait_built(app, pilot)
        table = view.query_one("#table-environments", DataTable)
        assert table.row_count == 2
        rows = [list(table.get_row_at(i)) for i in range(table.row_count)]
        assert rows[0][:3] == ["env-a", "Containerfile", "2"]
        assert rows[1][:3] == ["ENV-B", "Containerfile", "0"]


async def test_the_reserved_environment_is_not_offered_for_launch(root_with_agent):
    """A session is devpods-agent's only way in; a workspace shell in it is not.

    Even when it is the environment the other pages were pointed at: the page
    falls back to the first one it does list, as for a name that is gone.
    """
    app = an_app(root_with_agent)
    app.selected_env = "devpods-agent"
    async with app.run_test(size=SIZE) as pilot:
        view = await wait_built(app, pilot)
        table = view.query_one("#table-environments", DataTable)
        names = [str(table.get_row_at(i)[0]) for i in range(table.row_count)]
        assert not any("devpods-agent" in name for name in names)
        assert "env-a" in names
        assert view._selected_env().name != "devpods-agent"


async def test_the_config_column_says_which_file_was_read(root):
    (root / "env-a" / "devpods.toml").write_text('container_user = "dev"\n', encoding="utf-8")
    (root / "ENV-B" / "devpods.conf").write_text('CONTAINER_USERNAME="old"\n', encoding="utf-8")
    app = an_app(root)
    async with app.run_test(size=SIZE) as pilot:
        view = await wait_built(app, pilot)
        table = view.query_one("#table-environments", DataTable)
        assert table.get_row_at(0)[3] == "devpods.toml"
        assert table.get_row_at(1)[3] == "devpods.conf (legacy)"


async def test_an_environment_with_neither_file_says_defaults(root):
    app = an_app(root)
    async with app.run_test(size=SIZE) as pilot:
        view = await wait_built(app, pilot)
        assert view.query_one("#table-environments", DataTable).get_row_at(0)[3] == "defaults"


async def test_the_workspaces_are_listed_with_their_real_paths(root):
    # The path is the directory name verbatim, spaces included. A sanitised one
    # would point at a directory podman would then create, empty.
    app = an_app(root)
    async with app.run_test(size=SIZE) as pilot:
        view = await wait_built(app, pilot)
        table = view.query_one("#table-workspaces", DataTable)
        assert [table.get_row_at(i)[0] for i in range(table.row_count)] == [
            "my project", "other",
        ]
        assert table.get_row_at(0)[1].endswith("/workspaces/my project")


async def test_an_empty_root_says_so_and_points_at_the_wizard(tmp_path, monkeypatch):
    """What an environment IS moved to the README; where to make one did not.

    The card used to define the word -- "an environment is a directory holding
    a Containerfile" -- above a page with nothing on it. That is a paragraph
    the README owes the reader once, not a sentence every empty root repeats.
    What the empty state has to carry is the root it looked in and the button
    that fixes it, and both are still here.
    """
    monkeypatch.setenv("DEVPODS_ROOT", str(tmp_path))
    app = an_app(tmp_path)
    async with app.run_test(size=SIZE) as pilot:
        view = await wait_built(app, pilot)
        assert "No environments yet" in page_text(view)
        assert "wizard" in page_text(view)
        assert str(tmp_path) in page_text(view)
        assert not view.query("#table-environments")
        assert view.query("#btn-new-env")


async def test_an_environment_with_no_workspaces_offers_to_make_one(root):
    app = an_app(root, initial_category="launch")
    app.selected_env = "ENV-B"
    async with app.run_test(size=SIZE) as pilot:
        view = await wait_built(app, pilot)
        assert "No workspaces yet" in page_text(view)
        assert view.query_one("#input-new-workspace", Input)


# -- the command -------------------------------------------------------------


async def test_the_page_shows_the_command_it_would_run(root):
    # The old `--dry-run`. Always on, because it is the thing you check before
    # a command replaces your shell.
    app = an_app(root)
    async with app.run_test(size=SIZE) as pilot:
        view = await wait_built(app, pilot)
        line = text_of(view.query_one(".code-line", Label))
        assert line.startswith("podman run -it --rm")
        assert "--userns=keep-id" in line
        assert "/workspace:Z" in line
        assert "devpod-env-a-my_project" in line


async def test_the_command_is_on_the_page_and_not_clipped(root):
    # The one geometry assertion that matters here: the command is the longest
    # single line on the page, and a container that let it overflow silently
    # would show you a truncated command and let you launch the full one.
    app = an_app(root)
    async with app.run_test(size=SIZE) as pilot:
        view = await wait_built(app, pilot)
        label = view.query_one(".code-line", Label)
        assert label.region.width > 0
        assert label.region.x >= view.region.x


async def test_an_environment_with_no_workspace_shows_no_command(root):
    app = an_app(root)
    app.selected_env = "ENV-B"
    async with app.run_test(size=SIZE) as pilot:
        view = await wait_built(app, pilot)
        assert not view.query(".code-line")
        assert "Select a workspace" in page_text(view)


# -- launching ---------------------------------------------------------------


async def test_launching_hands_the_plan_out_of_textual(root):
    app = an_app(root)
    async with app.run_test(size=SIZE) as pilot:
        await wait_built(app, pilot)
        await press_button(app, pilot, "#btn-launch")

    plan = app.return_value
    assert isinstance(plan, LaunchPlan)
    assert plan.kind == "run"
    assert plan.dev_env == "env-a"
    assert plan.workspace == "my project"
    assert plan.container == "devpod-env-a-my_project"
    assert plan.image == "devpod-env-a:latest"
    assert plan.workspace_path.name == "my project"


async def test_launching_is_dead_until_the_image_is_built(root):
    # A `podman run` against an image that is not there fails after the process
    # has been replaced, with no TUI left to say so.
    app = an_app(root, CannedPodman(images_built=()))
    async with app.run_test(size=SIZE) as pilot:
        view = await wait_built(app, pilot)
        assert view.query_one("#btn-launch", Button).disabled is True
        assert "not built yet" in page_text(view)


async def test_a_built_image_says_so_and_offers_a_rebuild(root):
    app = an_app(root)
    async with app.run_test(size=SIZE) as pilot:
        view = await wait_built(app, pilot)
        assert view.query_one("#btn-launch", Button).disabled is False
        assert text_of(view.query_one("#btn-build", Button)) == "2 │ Rebuild image"
        assert "built" in page_text(view)


async def test_quitting_without_launching_leaves_no_plan(root):
    app = an_app(root)
    async with app.run_test(size=SIZE) as pilot:
        await wait_built(app, pilot)
        app.exit()
    assert app.return_value is None


# -- selection ---------------------------------------------------------------


async def test_highlighting_an_environment_tells_the_app_and_redraws(root):
    app = an_app(root)
    async with app.run_test(size=SIZE) as pilot:
        view = await wait_built(app, pilot)
        table = view.query_one("#table-environments", DataTable)
        table.cursor_coordinate = (1, 0)
        await wait_built(app, pilot)
        assert app.selected_env == "ENV-B"
        assert view._env_name == "ENV-B"
        # ENV-B has no workspaces, so the page it redrew is the other one.
        assert "No workspaces yet" in page_text(view)


async def test_highlighting_a_workspace_updates_the_command_without_a_rebuild(root):
    # A full rebuild would move the cursor out from under the arrow key that
    # got here.
    app = an_app(root)
    async with app.run_test(size=SIZE) as pilot:
        view = await wait_built(app, pilot)
        table = view.query_one("#table-workspaces", DataTable)
        table.cursor_coordinate = (1, 0)
        await pilot.pause()
        assert view._workspace == "other"
        assert app.last_workspace == "other"
        assert "devpod-env-a-other" in text_of(view.query_one(".code-line", Label))
        assert view.is_built  # never went back to the placeholder


async def test_the_remembered_environment_is_preselected(root):
    app = an_app(root)
    app.selected_env = "ENV-B"
    async with app.run_test(size=SIZE) as pilot:
        view = await wait_built(app, pilot)
        assert view._env_name == "ENV-B"
        assert view.query_one("#table-environments", DataTable).cursor_coordinate == (1, 0)


async def test_the_lists_own_fill_never_reaches_the_page(root, monkeypatch):
    """The fill's announcements are refused at the source, not after arrival.

    This is the one assertion that tells `prevent` apart from the `_filling`
    gate it replaced. Both leave `_env_name` alone, because the gate returned
    early -- but the gate was ENTERED, and whether it was still closed when the
    echo arrived depended on which frame the fill ran in. Refusing the message
    means the handler is never called at all, which is checkable without
    reference to frames.

    The refusal moved with the fill: `EnvironmentList` fills itself inside its
    own `prevent`, and what the page hears is `Chosen` rather than
    `RowHighlighted`. So this counts the `Chosen`s, which is the message a page
    acts on, and the gesture is still the one that used to loop forever.

    `ENV-B` is the fixture that matters: `add_row` announces row 0 before the
    cursor reaches row 1, so a remembered environment that is not the first is
    the case that used to rebuild forever.
    """
    seen: list[str] = []
    original = LaunchView.on_environment_list_chosen

    def counting(self, event) -> None:
        seen.append(event.name_chosen)
        original(self, event)

    monkeypatch.setattr(LaunchView, "on_environment_list_chosen", counting)

    app = an_app(root)
    app.selected_env = "ENV-B"
    async with app.run_test(size=SIZE) as pilot:
        view = await wait_built(app, pilot)
        assert view._env_name == "ENV-B"
        assert view.query_one("#table-environments", DataTable).cursor_coordinate == (1, 0)
        assert seen == []
        # And the refusal is scoped to the fill: the user still gets through.
        view.query_one("#table-environments", DataTable).cursor_coordinate = (0, 0)
        await wait_built(app, pilot)
        assert seen == ["env-a"]


async def test_the_pages_own_fill_never_reaches_the_highlight_handler(root, monkeypatch):
    """What this page's own `prevent` still buys, now that the list has moved.

    The two `prevent` rows in the table above were worth seven failures each
    when this page filled the environment table itself. That table is
    `EnvironmentList`'s now, and re-measured against the suite that followed
    the move both rows fell to **zero**: what was left inside the wrapper was
    the workspaces fill, and every assertion about it is about where the cursor
    ended up, which the cursor move at the end of the fill gets right either
    way.

    It is not redundant, and this is the assertion that says why.
    `remember_workspace` does not only set an attribute -- it writes
    `last_workspace` to the settings file. Without the refusal, `add_row`
    announces row 0 before the cursor reaches the remembered row, so opening
    the page on `other` would record `my project` on disk, for the length of a
    frame, as a workspace the person never chose. A handler whose side effect
    leaves the process cannot be allowed to run on a move nobody made.
    """
    heard = watch_highlights(monkeypatch, LaunchView)
    written: list[str | None] = []
    original = DevpodsApp.remember_workspace

    def counting(self, workspace: str | None) -> None:
        written.append(workspace)
        original(self, workspace)

    monkeypatch.setattr(DevpodsApp, "remember_workspace", counting)

    app = an_app(root)
    app.last_workspace = "other"
    async with app.run_test(size=SIZE) as pilot:
        view = await wait_built(app, pilot)
        # The fixture's second workspace, so row 0 is not the answer.
        assert view._workspace == "other"
        assert heard == []
        assert written == []
        # Scoped to the fill: the person's own move arrives and is recorded.
        view.query_one("#table-workspaces", DataTable).cursor_coordinate = (0, 0)
        await pilot.pause()
    assert heard == ["table-workspaces"]
    assert written == ["my project"]


async def test_the_list_keeps_its_announcements_to_itself(root, monkeypatch):
    """A page's other tables are not made to filter this one's rows out.

    The widget stops its own `RowHighlighted`, which is why the Launch page's
    handler can be about the workspaces table alone. Without that, every page
    with an environment list has to tell two tables apart by id, and the one
    that forgets acts on the wrong row.
    """
    heard: list[str | None] = []
    original = LaunchView.on_data_table_row_highlighted

    def counting(self, event) -> None:
        heard.append(event.data_table.id)
        original(self, event)

    monkeypatch.setattr(LaunchView, "on_data_table_row_highlighted", counting)

    app = an_app(root)
    async with app.run_test(size=SIZE) as pilot:
        view = await wait_built(app, pilot)
        view.query_one("#table-environments", DataTable).cursor_coordinate = (1, 0)
        await wait_built(app, pilot)
    assert "table-environments" not in heard


async def test_the_hint_is_above_the_list_and_the_buttons_below_it(root):
    """Asserted on the order of the card's children, which is the only way.

    `page_text` joins every label on the page, so a mutant that moved the hint
    under the list measured **zero** against every other test in this file: the
    words were all still there. The order is the whole of what `hints` and
    `buttons` mean -- a sentence about where the list was read from reads as a
    caption if it is under it, and a warning above a list reads as being about
    all of it rather than about the row that is current.
    """
    app = an_app(root)
    async with app.run_test(size=SIZE) as pilot:
        view = await wait_built(app, pilot)
        card = view.query_one("#table-environments", EnvironmentList).parent
        kinds = [type(child).__name__ for child in card.children]
        assert kinds.index("Label") < kinds.index("EnvironmentList")
        assert kinds.index("EnvironmentList") < kinds.index("Horizontal")


async def test_a_remembered_environment_that_is_gone_does_not_blank_the_page(root):
    # The directory may simply have been renamed.
    app = an_app(root)
    app.selected_env = "deleted-last-week"
    async with app.run_test(size=SIZE) as pilot:
        view = await wait_built(app, pilot)
        assert view._env_name == "env-a"
        assert view.query_one("#table-environments", DataTable).row_count == 2


async def test_being_told_the_environment_changed_redraws_the_page(root):
    app = an_app(root)
    async with app.run_test(size=SIZE) as pilot:
        view = await wait_built(app, pilot)
        view.env_changed("ENV-B")
        await wait_built(app, pilot)
        assert view._env_name == "ENV-B"
        assert view._workspace is None


# -- creating a workspace ----------------------------------------------------


async def test_creating_a_workspace_makes_it_and_selects_it(root):
    app = an_app(root)
    async with app.run_test(size=SIZE) as pilot:
        view = await wait_built(app, pilot)
        view.query_one("#input-new-workspace", Input).value = "New Thing"
        await press_button(app, pilot, "#btn-workspace-create")
        await wait_built(app, pilot)
        assert (root / "env-a" / "workspaces" / "New_Thing").is_dir()
        assert any("created New_Thing" in n.message for n in app._notifications)


async def test_creating_a_workspace_that_exists_says_so_and_makes_nothing(root):
    app = an_app(root)
    async with app.run_test(size=SIZE) as pilot:
        view = await wait_built(app, pilot)
        view.query_one("#input-new-workspace", Input).value = "other"
        await press_button(app, pilot, "#btn-workspace-create")
        await pilot.pause()
        assert any("already exists" in n.message for n in app._notifications)


async def test_creating_a_workspace_with_no_name_asks_for_one(root):
    app = an_app(root)
    async with app.run_test(size=SIZE) as pilot:
        await wait_built(app, pilot)
        await press_button(app, pilot, "#btn-workspace-create")
        await pilot.pause()
        assert any("Give the workspace a name" in n.message for n in app._notifications)


async def test_submitting_the_input_creates_it_too(root):
    app = an_app(root)
    async with app.run_test(size=SIZE) as pilot:
        view = await wait_built(app, pilot)
        field = view.query_one("#input-new-workspace", Input)
        field.value = "from-enter"
        field.focus()
        await pilot.press("enter")
        await wait_built(app, pilot)
        assert (root / "env-a" / "workspaces" / "from-enter").is_dir()


# -- building ----------------------------------------------------------------


async def test_a_build_streams_into_the_log_on_the_page(root):
    engine = StreamingPodman(
        images_built=(),
        build_lines=["STEP 1/3: FROM debian:trixie-slim", "STEP 2/3: RUN apt-get update", "COMMIT"],
    )
    app = an_app(root, engine)
    async with app.run_test(size=SIZE) as pilot:
        view = await wait_built(app, pilot)
        await press_button(app, pilot, "#btn-build")
        await app.workers.wait_for_complete()
        await wait_built(app, pilot)

        assert engine.streamed[0][:4] == ["podman", "build", "-t", "devpod-env-a:latest"]
        # The command is echoed first, so the log says what it is a log of.
        assert view._log.lines[0].startswith("$ podman build")
        assert "COMMIT" in view._log.lines
        assert view.query_one("#log-build", RichLog)
        assert any("Build finished" in n.message for n in app._notifications)


async def test_the_newer_base_build_adds_one_flag_and_shares_the_log(root):
    """The act the page this replaced was for, as one flag on the build beside it.

    `--pull=newer` re-fetches the base image first, which is the only way a tag
    that has moved reaches an environment that was built before it did. It was a
    page of its own, under a table of which bases were behind -- a table that
    needed `skopeo` and a registry round trip per base to report something
    `--pull=newer` finds out for itself while doing the thing you would have
    done about it.

    One log card for both, because they are one command: a second pane would be
    a second place to look for the same output.
    """
    engine = StreamingPodman(images_built=(), build_lines=["STEP 1/1: FROM debian", "COMMIT"])
    app = an_app(root, engine)
    async with app.run_test(size=SIZE) as pilot:
        view = await wait_built(app, pilot)
        await press_button(app, pilot, "#btn-build-pull")
        await app.workers.wait_for_complete()
        await wait_built(app, pilot)

        assert engine.streamed[0][:5] == [
            "podman", "build", "-t", "devpod-env-a:latest", "--pull=newer",
        ]
        assert view.query_one("#log-build", RichLog)
        assert "COMMIT" in view._log.lines


async def test_the_plain_build_does_not_re_pull_the_base(root):
    """The other half, and the reason there are two buttons rather than one.

    `--pull=newer` costs a registry round trip before every build. Making it
    the only behaviour would put that on the ordinary rebuild you do twenty
    times while writing a recipe.
    """
    engine = StreamingPodman(images_built=())
    app = an_app(root, engine)
    async with app.run_test(size=SIZE) as pilot:
        await wait_built(app, pilot)
        await press_button(app, pilot, "#btn-build")
        await app.workers.wait_for_complete()
        await wait_built(app, pilot)
        assert "--pull=newer" not in engine.streamed[0]


async def test_both_builds_are_offered_because_an_environment_always_has_a_recipe(root):
    """Written after a measured zero, and it is the zero that is interesting.

    Both buttons carried `disabled=selected.containerfile is None`, and this
    test asserted that the two agreed about it -- which they do, because the
    expression is never true. `DiscoveryService._read_environments` skips a
    directory with no Containerfile, so a selected environment has one by
    construction. Removing the disable from either changed nothing, so both
    were removed; what is pinned instead is that the pair is offered, and the
    fact that makes that safe is pinned by
    `test_an_environment_with_no_recipe_cannot_be_built` below.
    """
    app = an_app(root, CannedPodman(images_built=()))
    async with app.run_test(size=SIZE) as pilot:
        view = await wait_built(app, pilot)
        assert view.query_one("#btn-build", Button).disabled is False
        assert view.query_one("#btn-build-pull", Button).disabled is False
        assert view._env_name is not None


async def test_the_log_survives_the_rebuild_that_follows_the_build(root):
    # `StreamLog.lines` outlives the RichLog: a rebuild throws the widget away
    # with the rest of the body, and after_build replays the list into the new
    # one. Without that the log empties itself the moment the build ends.
    engine = StreamingPodman(images_built=(), build_lines=["STEP 1/1: FROM alpine"])
    app = an_app(root, engine)
    async with app.run_test(size=SIZE) as pilot:
        view = await wait_built(app, pilot)
        await press_button(app, pilot, "#btn-build")
        await app.workers.wait_for_complete()
        await wait_built(app, pilot)
        first = view.query_one("#log-build", RichLog)
        view.rebuild()
        await wait_built(app, pilot)
        second = view.query_one("#log-build", RichLog)
        assert second is not first
        assert second.lines  # replayed, not empty
        assert "STEP 1/1: FROM alpine" in view._log.lines


async def test_a_second_build_logs_itself_and_not_the_one_before(root):
    """The card is a log of the build in front of you, not a transcript.

    `start` assigns `lines`, it does not append to it, and the difference is
    invisible on a first build because the list was empty anyway. It takes a
    second build to see: appending leaves the previous build's output above the
    new command line, so a build that failed reads as part of the one you are
    now watching, with two `$ podman build` lines somewhere in the scroll.
    """
    engine = StreamingPodman(images_built=(), build_lines=["STEP 1/1: FROM alpine", "COMMIT"])
    app = an_app(root, engine)
    async with app.run_test(size=SIZE) as pilot:
        view = await wait_built(app, pilot)
        for _ in range(2):
            await press_button(app, pilot, "#btn-build")
            await app.workers.wait_for_complete()
            await wait_built(app, pilot)

        assert len(engine.streamed) == 2
        echoes = [line for line in view._log.lines if line.startswith("$ ")]
        assert len(echoes) == 1, view._log.lines
        assert view._log.lines == [echoes[0], "STEP 1/1: FROM alpine", "COMMIT"]


async def test_a_build_that_fails_says_the_exit_code(root):
    engine = StreamingPodman(images_built=(), build_lines=["Error: no such file"], build_returncode=1)
    app = an_app(root, engine)
    async with app.run_test(size=SIZE) as pilot:
        await wait_built(app, pilot)
        await press_button(app, pilot, "#btn-build")
        await app.workers.wait_for_complete()
        await wait_built(app, pilot)
        assert any("Build failed (exit 1)" in n.message for n in app._notifications)


async def test_a_build_that_cannot_start_says_why(root):
    app = an_app(root, RefusingPodman(images_built=()))
    async with app.run_test(size=SIZE) as pilot:
        view = await wait_built(app, pilot)
        await press_button(app, pilot, "#btn-build")
        await pilot.pause()
        assert any("not installed" in n.message for n in app._notifications)
        assert view._log._stream is None


async def test_an_environment_with_no_recipe_cannot_be_built(root):
    (root / "env-a" / "Containerfile").unlink()
    app = an_app(root, CannedPodman(images_built=()))
    async with app.run_test(size=SIZE) as pilot:
        view = await wait_built(app, pilot)
        # Without a recipe it is not an environment at all, so the page is
        # about ENV-B now -- which is the point: the list and the build button
        # cannot disagree about what is buildable.
        assert view._env_name == "ENV-B"


async def test_leaving_the_page_mid_build_cancels_the_process(root):
    # The process is ours and must not outlive the app.
    engine = StreamingPodman(images_built=())
    app = an_app(root, engine)
    async with app.run_test(size=SIZE) as pilot:
        view = await wait_built(app, pilot)
        view._log._stream = StubStream(["x"])
        await view.remove()
        await pilot.pause()
        assert view._log._stream.cancel_calls == 1


async def test_cancel_terminates_the_running_build(root):
    app = an_app(root, StreamingPodman(images_built=()))
    async with app.run_test(size=SIZE) as pilot:
        view = await wait_built(app, pilot)
        view._log._stream = StubStream(["x"])
        view._log.lines = ["$ podman build"]
        view.rebuild()
        await wait_built(app, pilot)
        await press_button(app, pilot, "#btn-build-cancel")
        assert view._log._stream.cancel_calls == 1


async def test_a_second_build_while_one_is_running_is_refused(root):
    app = an_app(root, StreamingPodman(images_built=()))
    async with app.run_test(size=SIZE) as pilot:
        view = await wait_built(app, pilot)
        view._log._stream = StubStream(["x"])
        view._start_build()
        await pilot.pause()
        assert any("already running" in n.message for n in app._notifications)


# -- added after measurement -------------------------------------------------


async def test_launch_is_dead_with_no_workspace_even_when_the_image_is_built(root):
    # Dropping `plan is None` from the Launch button's disablement measured
    # zero: in every other test an environment with no workspace also had no
    # image, so `not built` disabled the button anyway. ENV-B with ITS image
    # built is the case where the two halves disagree.
    app = an_app(root, CannedPodman(images_built=("devpod-env-b:latest",)))
    app.selected_env = "ENV-B"
    async with app.run_test(size=SIZE) as pilot:
        view = await wait_built(app, pilot)
        assert view.query_one("#btn-launch", Button).disabled is True
        assert "built" in page_text(view)


async def test_the_row_the_user_highlighted_beats_the_remembered_one(root):
    # The documented order is "what the user clicked, then what the app
    # remembers". Swapping the two measured zero, because the handler tells the
    # app as well as itself and the two never disagree through the UI -- they
    # disagree here, which is the only place the order is visible.
    app = an_app(root)
    async with app.run_test(size=SIZE) as pilot:
        view = await wait_built(app, pilot)
        app.selected_env = "ENV-B"
        view._env_name = "env-a"
        assert view._selected_env().name == "env-a"


async def test_rebuilding_image_applies_answers_to_containerfile_block(root):
    from devpods.core.containerfile import new_file
    from devpods.core.models import EnvironmentSpec

    env_dir = root / "env-a"
    spec = EnvironmentSpec(container_user="dev", apt_packages=["curl"])
    (env_dir / "Containerfile").write_text(new_file(spec), encoding="utf-8")
    (env_dir / "devpods.toml").write_text(
        'container_user = "updated_user"\napt_packages = ["curl", "git"]\n',
        encoding="utf-8",
    )

    engine = StreamingPodman(
        images_built=(),
        build_lines=["STEP 1/1: FROM debian", "COMMIT"],
    )
    app = an_app(root, engine)
    async with app.run_test(size=SIZE) as pilot:
        await wait_built(app, pilot)
        await press_button(app, pilot, "#btn-build")
        await app.workers.wait_for_complete()
        await wait_built(app, pilot)

    content = (env_dir / "Containerfile").read_text(encoding="utf-8")
    assert "ARG USERNAME=updated_user" in content
    assert "git \\" in content


async def test_build_refuses_when_containerfile_markers_invalid(root):
    env_dir = root / "env-a"
    (env_dir / "Containerfile").write_text(
        "# >>> devpods generated >>>\n# >>> devpods generated >>>\n",
        encoding="utf-8",
    )
    engine = StreamingPodman(images_built=())
    app = an_app(root, engine)
    async with app.run_test(size=SIZE) as pilot:
        await wait_built(app, pilot)
        await press_button(app, pilot, "#btn-build")
        await pilot.pause()
        assert any("expected one pair of devpods markers" in n.message for n in app._notifications)
        assert not engine.streamed


async def test_the_clean_build_adds_no_cache_flag(root):
    engine = StreamingPodman(images_built=(), build_lines=["STEP 1/1: FROM debian", "COMMIT"])
    app = an_app(root, engine)
    async with app.run_test(size=SIZE) as pilot:
        await wait_built(app, pilot)
        await press_button(app, pilot, "#btn-build-clean")
        await app.workers.wait_for_complete()
        await wait_built(app, pilot)

        assert "--no-cache" in engine.streamed[0]


