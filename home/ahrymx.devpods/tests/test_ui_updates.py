"""The Updates page: three answers, and the two it refuses to guess.

What is being defended beyond "the page draws":

* **`unknown` is a third answer, not a blank.** A base nobody has pulled and a
  registry nobody can reach are both "could not tell", and both say which --
  a page that showed `up to date` for an image it had never compared would be
  worse than one that showed nothing. The summary line counts them once rather
  than repeating one missing tool per row.
* **The page's own fill never announces.** `after_build` fills inside
  `prevent(DataTable.RowHighlighted)`, so the cursor it restores is not
  mistaken for the user moving. Same assertion as `test_ui_launch.py`'s, for
  the same reason, and it is the one that tells this apart from a gate.
* **Stop is the only act offered for a stale container.** The run used `--rm`,
  so there is nothing to recreate, and the dialog says what is lost.

The engine is faked at `image_digest`/`remote_digest`/`containers` rather than
at the command table, because the real `remote_digest` runs `skopeo` when
`shutil.which` finds it -- a canned-command test would pass here and reach a
registry on a machine that has it. `DigestPodman` in `fake_podman.py` is that
seam, and the app's lazy `updates` service picks it up because `app.engine` is
assigned before the page is ever built.

Mutants planted one at a time, the suite run, the file restored, the count
recorded. Baseline: **475 passing, 0 failing** -- the suite less
`test_installer.py`, which no mutant in a Python file can reach.

    updates.py (view): the page's fill is not prevented from announcing  1 failure
    updates.py (view): a highlighted row rebuilds the page              1
    updates.py (view): the unknown summary counts every row             1
    updates.py (view): Stop acts without the dialog's answer            1
    updates.py (view): the rebuild acts on the first row, not the cursor 1
    updates.py (view): the stale table is drawn with no rows            1
    updates.py (view): Cancel does not reach the stream                 1
    updates.py (view): the podman-absent panel drops the reason         1
    updates.py (view): the cursor is not clamped to a shorter list      1
    updates.py (view): leaving the page mid-rebuild orphans it          1

Every row is a 1, which is unusual enough to say why: this page has one of
everything. One table of bases, one log, one stale list, one act apiece -- so
each mutant has exactly one assertion that can see it, and a row at 1 here
means the assertion exists rather than that the suite is thin. Compare
`test_ui_launch.py`, where `_selected_env` is read by four cards and the
corresponding row is 18.

**Two of these rows measured zero first, and both were vacuous for the same
kind of reason: the assertion agreed with the mutant.**

* **A highlighted row rebuilding the page** changed nothing observable, and the
  comment beside the test said it would "rebuild forever". That was a true
  sentence copied from a page where it is true. Here it is **false**: the fill
  is refused at the source by `prevent`, so the rebuild re-fills, announces
  nothing, and settles with the cursor back where it was. Every state
  assertion -- `_row`, `is_built`, the cell contents -- therefore held under the
  mutant. What is actually wrong with rebuilding on an arrow key is that the
  body is thrown away and mounted again, so the repair is **widget identity**:
  `view.query_one("#table-bases", DataTable) is table`. Nothing else can see it.
* **The unknown summary counting every row** was invisible because both
  environments in the `root` fixture sit on one base, so every fixture that
  produced an unknown produced two of them -- and "could not tell for 2 of 2"
  is also what a summary counting every row prints. The repair is a MIXED
  vault, which took moving ENV-B onto a second base. Doing that revealed that
  rewriting its `Containerfile` changes nothing the page reads: the base comes
  from `spec.base`, and the note in `services/updates.py` now says so.
"""

from __future__ import annotations

from fake_podman import DigestPodman, StubStream
from textual.widgets import DataTable, Label
from ui_helpers import press_button, wait_built

from devpods.ui.app import DevpodsApp
from devpods.ui.views.updates import UpdatesView

SIZE = (140, 45)
BASE = "debian:trixie-slim"
LOCAL = "sha256:" + "1" * 64
REMOTE = "sha256:" + "2" * 64
ENV_A_IMAGE = "devpod-env-a:latest"


def an_app(root, engine=None, **kwargs) -> DevpodsApp:
    app = DevpodsApp(root=root, initial_category="updates", **kwargs)
    app.engine = engine or DigestPodman(
        local={BASE: (LOCAL, None)}, remote={BASE: (LOCAL, None)}
    )
    return app


def text_of(widget) -> str:
    return str(widget.render())


def page_text(view) -> str:
    return "\n".join(text_of(label) for label in view.query(Label))


def rows_of(table: DataTable) -> list[list[str]]:
    return [
        [str(cell) for cell in table.get_row_at(index)]
        for index in range(table.row_count)
    ]


def a_container(name: str, image: str, image_id: str):
    from devpods.core.models import ContainerInfo

    return ContainerInfo(
        id=image_id[8:20], name=name, image=image, image_id=image_id, running=True
    )


# -- podman is not here ------------------------------------------------------


async def test_a_missing_podman_is_a_panel_with_the_reason_on_it(root):
    app = an_app(root, DigestPodman(available=False))
    async with app.run_test(size=SIZE) as pilot:
        view = await wait_built(app, pilot)
        text = page_text(view)
        assert "podman is not installed" in text
        assert "Nothing on this page can be answered without podman" in text
        assert len(view.query("#table-bases")) == 0


# -- the base images ---------------------------------------------------------


async def test_a_base_that_has_not_moved_is_up_to_date(root):
    app = an_app(root)
    async with app.run_test(size=SIZE) as pilot:
        view = await wait_built(app, pilot)
        rows = rows_of(view.query_one("#table-bases", DataTable))
        assert len(rows) == 2
        assert {row[1] for row in rows} == {BASE}
        assert {row[2] for row in rows} == {"up to date"}


async def test_a_moved_tag_says_a_newer_base_exists_and_shows_its_digest(root):
    app = an_app(
        root, DigestPodman(local={BASE: (LOCAL, None)}, remote={BASE: (REMOTE, None)})
    )
    async with app.run_test(size=SIZE) as pilot:
        view = await wait_built(app, pilot)
        rows = rows_of(view.query_one("#table-bases", DataTable))
        assert {row[2] for row in rows} == {"a newer base exists"}
        # The short form of the registry's digest, which is what differs.
        assert all("222222222222" in row[3] for row in rows)


async def test_a_base_nobody_can_check_is_unknown_and_says_why(root):
    # The local copy is there; the registry is what cannot be reached.
    app = an_app(root, DigestPodman(local={BASE: (LOCAL, None)}))
    async with app.run_test(size=SIZE) as pilot:
        view = await wait_built(app, pilot)
        rows = rows_of(view.query_one("#table-bases", DataTable))
        assert {row[2] for row in rows} == {"could not tell"}
        assert "install skopeo" in page_text(view)


async def test_the_unknown_summary_counts_the_rows_it_could_not_tell(root):
    """Two environments on two bases, and only one of them unanswerable.

    The vault has to be MIXED for this to assert anything. With both rows
    unknown the count and the total are the same number, so "could not tell for
    2 of 2" is also what a summary that counted every row would print, and the
    assertion agrees with the bug. ENV-B is moved onto a second base, which is
    the only one the registry will not answer for.

    The base is moved by writing a `devpods.toml`, not by editing the
    `Containerfile`: `freshness` reads `spec.base`, which is what `render`
    puts on the generated `FROM` line. Rewriting the recipe by hand changes
    nothing the page reads -- see the note in `services/updates.py`.
    """
    second = "ubuntu:24.04"
    (root / "ENV-B" / "devpods.toml").write_text(f'base = "{second}"\n', encoding="utf-8")
    engine = DigestPodman(
        local={BASE: (LOCAL, None), second: (LOCAL, None)},
        remote={BASE: (LOCAL, None)},
    )
    app = an_app(root, engine)
    async with app.run_test(size=SIZE) as pilot:
        view = await wait_built(app, pilot)
        text = page_text(view)
        assert "Could not tell for 1 of 2" in text
        # Said once and counted, not repeated per row.
        assert text.count("install skopeo") == 1
        states = {row[1]: row[2] for row in rows_of(view.query_one("#table-bases", DataTable))}
        assert states == {BASE: "up to date", second: "could not tell"}


async def test_a_vault_with_nothing_in_it_says_which_of_the_four_it_is(tmp_path, monkeypatch):
    monkeypatch.setenv("DEVPODS_ROOT", str(tmp_path))
    app = an_app(tmp_path)
    async with app.run_test(size=SIZE) as pilot:
        view = await wait_built(app, pilot)
        text = page_text(view)
        # Discovery's own wording, not a flattened "no environments to check".
        assert "no environments in" in text
        assert len(view.query("#table-bases")) == 0


# -- the fill, and the cursor -----------------------------------------------


async def test_the_pages_own_fill_never_reaches_the_highlight_handler(root, monkeypatch):
    """Refused at the source, so the handler is not entered at all.

    The same assertion as the Launch page's, and for the same reason: a gate
    that returned early would still have been entered, and whether it was still
    closed when the echo arrived depended on which frame the fill ran in.
    """
    seen: list[str | None] = []
    original = UpdatesView.on_data_table_row_highlighted

    def counting(self, event) -> None:
        seen.append(event.row_key.value)
        original(self, event)

    monkeypatch.setattr(UpdatesView, "on_data_table_row_highlighted", counting)

    app = an_app(root)
    async with app.run_test(size=SIZE) as pilot:
        view = await wait_built(app, pilot)
        assert seen == []
        # And the refusal is scoped to the fill: the user still gets through.
        view.query_one("#table-bases", DataTable).cursor_coordinate = (1, 0)
        await pilot.pause()
        assert seen == ["ENV-B"]
        assert view._row == 1


async def test_highlighting_a_row_does_not_redraw_the_page(root):
    """The arrow key records a row. It does not rebuild the page.

    Widget identity is the assertion, and it has to be: with the fill refused
    at the source, a page that DID rebuild here would not loop -- the rebuild
    re-fills inside `prevent`, announces nothing, and settles with the cursor
    back where it was. Every state assertion therefore agrees with the mutant.
    What is actually wrong with rebuilding is that the body under the arrow key
    is thrown away and mounted again, which is a visible jump and a lost
    scroll position, and `is` is the only thing that can see it.
    """
    app = an_app(root)
    async with app.run_test(size=SIZE) as pilot:
        view = await wait_built(app, pilot)
        table = view.query_one("#table-bases", DataTable)
        table.cursor_coordinate = (1, 0)
        await pilot.pause()
        assert view._row == 1
        assert view.is_built  # never went back to the placeholder
        assert view.query_one("#table-bases", DataTable) is table


async def test_a_cursor_left_past_the_end_of_a_shorter_list_is_clamped(root):
    app = an_app(root)
    async with app.run_test(size=SIZE) as pilot:
        view = await wait_built(app, pilot)
        view._row = 5
        view.rebuild()
        await wait_built(app, pilot)
        assert view._row == len(view._rows) - 1
        assert view.query_one("#table-bases", DataTable).cursor_coordinate == (1, 0)


# -- the rebuild -------------------------------------------------------------


async def test_the_rebuild_streams_into_the_log_and_pulls_a_newer_base(root):
    engine = DigestPodman(
        local={BASE: (LOCAL, None)},
        remote={BASE: (REMOTE, None)},
        build_lines=["STEP 1/2: FROM debian:trixie-slim", "COMMIT"],
    )
    app = an_app(root, engine)
    async with app.run_test(size=SIZE) as pilot:
        view = await wait_built(app, pilot)
        await press_button(app, pilot, "#btn-rebuild")
        await wait_built(app, pilot)
        assert view._log.lines[0].startswith("$ podman build")
        assert "--pull=newer" in view._log.lines[0]
        assert "COMMIT" in view._log.lines
        assert any("Rebuild finished" in n.message for n in app._notifications)


async def test_the_rebuild_acts_on_the_highlighted_row(root):
    engine = DigestPodman(local={BASE: (LOCAL, None)}, remote={BASE: (REMOTE, None)})
    app = an_app(root, engine)
    async with app.run_test(size=SIZE) as pilot:
        view = await wait_built(app, pilot)
        view.query_one("#table-bases", DataTable).cursor_coordinate = (1, 0)
        await pilot.pause()
        await press_button(app, pilot, "#btn-rebuild")
        await wait_built(app, pilot)
        # ENV-B, not the first row. `env_tag` lowercases and keeps the hyphen.
        assert "devpod-env-b:latest" in view._log.lines[0]


async def test_cancel_terminates_the_running_rebuild(root):
    app = an_app(root)
    async with app.run_test(size=SIZE) as pilot:
        view = await wait_built(app, pilot)
        view._log._stream = StubStream(["x"])
        view._log.lines = ["$ podman build"]
        view.rebuild()
        await wait_built(app, pilot)
        await press_button(app, pilot, "#btn-rebuild-cancel")
        assert view._log._stream.cancel_calls == 1


async def test_leaving_the_page_mid_rebuild_cancels_the_process(root):
    app = an_app(root)
    async with app.run_test(size=SIZE) as pilot:
        view = await wait_built(app, pilot)
        view._log._stream = StubStream(["x"])
        # Navigating does not unmount: the app keeps built pages in a
        # ContentSwitcher. Removal is what `on_unmount` answers to, and the
        # app's own shutdown is the real case.
        await view.remove()
        await pilot.pause()
        assert view._log._stream.cancel_calls == 1


# -- containers left behind --------------------------------------------------


async def test_nothing_behind_says_so_rather_than_drawing_an_empty_table(root):
    app = an_app(root)
    async with app.run_test(size=SIZE) as pilot:
        view = await wait_built(app, pilot)
        assert "Nothing is running on an image its tag has left behind" in page_text(view)
        assert len(view.query("#table-stale")) == 0


async def test_a_container_on_a_superseded_image_is_listed_with_both_ids(root):
    engine = DigestPodman(
        local={BASE: (LOCAL, None)},
        remote={BASE: (LOCAL, None)},
        ids={ENV_A_IMAGE: (REMOTE, None)},
        containers_answer=([a_container("devpod-env-a-my_project", ENV_A_IMAGE, LOCAL)], None),
    )
    app = an_app(root, engine)
    async with app.run_test(size=SIZE) as pilot:
        view = await wait_built(app, pilot)
        rows = rows_of(view.query_one("#table-stale", DataTable))
        assert len(rows) == 1
        assert rows[0][0] == "devpod-env-a-my_project"
        assert rows[0][1] == "env-a"
        assert rows[0][2] == "1" * 12
        assert rows[0][3] == "2" * 12


async def test_stopping_a_container_asks_first_and_says_what_is_lost(root):
    engine = DigestPodman(
        local={BASE: (LOCAL, None)},
        remote={BASE: (LOCAL, None)},
        ids={ENV_A_IMAGE: (REMOTE, None)},
        containers_answer=([a_container("devpod-env-a-my_project", ENV_A_IMAGE, LOCAL)], None),
    )
    app = an_app(root, engine)
    async with app.run_test(size=SIZE) as pilot:
        await wait_built(app, pilot)
        await press_button(app, pilot, "#btn-stale-stop")
        await pilot.pause()
        dialog_text = "\n".join(text_of(label) for label in app.screen.query(Label))
        assert "Stop devpod-env-a-my_project?" in dialog_text
        assert "--rm" in dialog_text
        # Not stopped yet: the question is still on screen.
        assert engine.stopped == []


async def test_answering_no_leaves_the_container_running(root):
    engine = DigestPodman(
        local={BASE: (LOCAL, None)},
        remote={BASE: (LOCAL, None)},
        ids={ENV_A_IMAGE: (REMOTE, None)},
        containers_answer=([a_container("devpod-env-a-my_project", ENV_A_IMAGE, LOCAL)], None),
    )
    app = an_app(root, engine)
    async with app.run_test(size=SIZE) as pilot:
        view = await wait_built(app, pilot)
        view._stop_answered(view._highlighted_stale(), False)
        await pilot.pause()
        assert engine.stopped == []


async def test_answering_yes_stops_it_and_says_so(root):
    engine = DigestPodman(
        local={BASE: (LOCAL, None)},
        remote={BASE: (LOCAL, None)},
        ids={ENV_A_IMAGE: (REMOTE, None)},
        containers_answer=([a_container("devpod-env-a-my_project", ENV_A_IMAGE, LOCAL)], None),
    )
    app = an_app(root, engine)
    async with app.run_test(size=SIZE) as pilot:
        view = await wait_built(app, pilot)
        view._stop_answered(view._highlighted_stale(), True)
        await pilot.pause()
        assert engine.stopped == ["devpod-env-a-my_project"]
        assert any("Stopped devpod-env-a-my_project" in n.message for n in app._notifications)


async def test_a_podman_that_cannot_list_containers_says_why_on_the_card(root):
    engine = DigestPodman(
        local={BASE: (LOCAL, None)},
        remote={BASE: (LOCAL, None)},
        containers_answer=([], "podman ps failed: exit 125"),
    )
    app = an_app(root, engine)
    async with app.run_test(size=SIZE) as pilot:
        view = await wait_built(app, pilot)
        assert "podman ps failed: exit 125" in page_text(view)
        assert len(view.query("#table-stale")) == 0


# -- the menu ----------------------------------------------------------------


async def test_the_page_is_reachable_from_its_number_key(root):
    app = an_app(root)
    async with app.run_test(size=SIZE) as pilot:
        await wait_built(app, pilot)
        app.action_nav("launch")
        await pilot.pause()
        await pilot.press("3")
        view = await wait_built(app, pilot)
        assert isinstance(view, UpdatesView)
