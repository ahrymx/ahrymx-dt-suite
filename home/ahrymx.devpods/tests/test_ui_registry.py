"""Searching the registries, and the pull that streams out of it.

Two things here are not obvious from the page and are what the tests are for.

* **An empty results table has three meanings**, and they are three different
  sentences: nothing has been searched for yet, the search found nothing, or
  the search could not be made. A page that drew a blank table for all three
  would be a page you cannot act on -- the first wants a term, the second wants
  a different term, and the third wants a network.
* **A search answers with repositories, not with tags.** `podman search debian`
  gives `docker.io/library/debian`, and pulling that fetches `:latest`. The
  page says the tag it is about to use rather than pretending the search chose
  one, and a name that already carries a tag is pulled as it stands.

The pull is driven the way `test_ui_launch.py` drives a build: `StreamingPodman`
hands back a `StubStream` instead of a process, `app.workers.wait_for_complete`
waits for the thread, and the lines are read off `StreamLog.lines`, which outlives
the `RichLog` a rebuild throws away.

Mutants planted one at a time, the suite run, the file restored, the count
recorded. Baseline: **431 passing, 0 failing** -- the Phase-3 suite less
`test_installer.py`, which no mutant in a Python file can reach. Phase 4 took
the suite to 475 and re-measured only the rows it added, so these are the
Phase-3 numbers: a count is a fact about a suite at a moment.

    app.py:      Registry and Reclaim swapped in the view registry   43 failures
    registry.py: Search reads the remembered term, not the box       19
    registry.py: the highlighted row is not recorded                  3
    registry.py: the pull's lines are not kept for a rebuild          3
    registry.py: the searched term is not remembered                  2
    registry.py: a tag is looked for in the whole reference           1
    registry.py: the implied tag is appended to a tagged name too     1
    registry.py: a term is not stripped                              1
    registry.py: an empty term is searched for                        1
    registry.py: enter in the box does nothing                        1
    registry.py: a new search keeps the old cursor                    1
    registry.py: the page opens as though it had already searched     1
    registry.py: a page not searched looks like one that found none   1
    registry.py: a search that could not be made shows no reason      1
    registry.py: Pull stays enabled while a pull runs                 1
    registry.py: a second pull while one runs is allowed              1
    registry.py: a finished pull is never let go of                   1
    registry.py: a pull that could not start is not said              1
    registry.py: a failed pull does not say the exit code             1
    registry.py: a cancelled pull is reported as a failure            1
    registry.py: Cancel is not wired up                               1
    registry.py: leaving the page orphans the pull                    1
    registry.py: after_build does not replay the pull log             1

Forty-three for two swapped lines in `_VIEW_SPECS` is every test in this file
and every test in `test_ui_reclaim.py`: each page builds and works perfectly,
behind the other one's menu row. It is the largest count Phase 3 produced and
the cheapest mistake to make, which is the argument for the two tables --
`navigation.py` and `_VIEW_SPECS` -- being checked against each other rather
than read side by side.

Nineteen for `_field` reading the remembered term instead of the box is what
every test here does: type into `#input-search`, press Search. A page that
answered from `self._term` would search for the empty string every time, which
is the shape of a box that looks like it works and never does.

One for `a new search keeps the old cursor` is the row worth reading twice. The
obvious test for it -- search, move to row 2, search again, check the cursor --
measured **zero**, because filling a `DataTable` announces a `RowHighlighted`
for row 0 and resets `_row` whether the page asks or not. The search that tells
the two apart is one that finds nothing: no table, no announcement, so a
remembered row 2 is still row 2.
`test_a_search_that_found_nothing_also_resets_the_cursor` is that test, and it
is the same Textual mechanism as the Launch page's row-highlight gate seen from
the other side -- there the row-0 announcement caused a defect, here it hid one.

No mutant in this file measures zero.
"""

from __future__ import annotations

import json

from fake_podman import CannedPodman, RefusingPodman, StreamingPodman, StubStream
from textual.widgets import Button, DataTable, Input, RichLog, Static
from ui_helpers import press_button, wait_built

from devpods.services.engine import _Ran
from devpods.ui.app import DevpodsApp

SIZE = (140, 45)

DEBIAN_HIT = "docker.io/library/debian"
BITNAMI_HIT = "docker.io/bitnami/debian-base-buildpack"


def an_app(root, engine=None, **kwargs) -> DevpodsApp:
    app = DevpodsApp(root=root, initial_category="registry", **kwargs)
    app.engine = engine or StreamingPodman()
    return app


def page_text(view) -> str:
    return "\n".join(str(widget.render()) for widget in view.query(Static))


def rows_of(view) -> list[list[str]]:
    table = view.query_one("#table-hits", DataTable)
    return [
        [str(cell) for cell in table.get_row_at(index)]
        for index in range(table.row_count)
    ]


async def search_for(app, pilot, view, term: str) -> None:
    """Type a term and press Search, the way a person would."""
    view.query_one("#input-search", Input).value = term
    await press_button(app, pilot, "#btn-search")
    await wait_built(app, pilot)


# -- podman is not here ------------------------------------------------------


async def test_a_missing_podman_is_a_panel_with_the_reason_on_it(root):
    engine = CannedPodman(available=False, unavailable_reason="podman exited 125 while probing")
    app = an_app(root, engine)
    async with app.run_test(size=SIZE) as pilot:
        view = await wait_built(app, pilot)
        assert "podman exited 125 while probing" in page_text(view)
        assert len(view.query("#input-search")) == 0
        assert view.query_one("#btn-engine-recheck", Button)


# -- the three empty tables --------------------------------------------------


async def test_nothing_searched_for_yet_says_so(root):
    app = an_app(root)
    async with app.run_test(size=SIZE) as pilot:
        view = await wait_built(app, pilot)
        assert "Nothing searched for yet" in page_text(view)
        assert len(view.query("#table-hits")) == 0
        # And nothing was asked of podman: a page that searched on open would
        # cross the network to show you an answer you did not ask for.
        assert not any(call[:1] == ["search"] for call in app.engine.calls)


async def test_a_search_that_found_nothing_says_which_registries_were_asked(root):
    app = an_app(root, StreamingPodman({"search --format json": "[]"}))
    async with app.run_test(size=SIZE) as pilot:
        view = await wait_built(app, pilot)
        await search_for(app, pilot, view, "nosuchimage")
        text = page_text(view)
        assert "No image called 'nosuchimage'" in text
        # Which registries, in two places that each say it once: the result
        # says the search was configured rather than universal, and the Search
        # card above it names the file. The result used to explain the file
        # too, which is the sentence the README now owns.
        assert "in the configured registries" in text
        assert "/etc/containers/registries.conf" in text
        assert len(view.query("#table-hits")) == 0


async def test_a_search_that_could_not_be_made_shows_the_reason(root):
    engine = StreamingPodman(
        {
            "search --format json": _Ran(
                ok=False, reason="dial tcp: lookup registry-1.docker.io: no such host"
            )
        }
    )
    app = an_app(root, engine)
    async with app.run_test(size=SIZE) as pilot:
        view = await wait_built(app, pilot)
        await search_for(app, pilot, view, "debian")
        assert "no such host" in page_text(view)
        assert len(view.query("#table-hits")) == 0


async def test_an_empty_search_asks_for_a_term_and_crosses_no_network(root):
    app = an_app(root)
    async with app.run_test(size=SIZE) as pilot:
        await wait_built(app, pilot)
        await press_button(app, pilot, "#btn-search")
        assert any("Type something" in n.message for n in app._notifications)
        assert not any(call[:1] == ["search"] for call in app.engine.calls)


# -- results -----------------------------------------------------------------


async def test_a_search_fills_the_table_with_what_the_registry_said(root):
    app = an_app(root)
    async with app.run_test(size=SIZE) as pilot:
        view = await wait_built(app, pilot)
        await search_for(app, pilot, view, "debian")
        rows = rows_of(view)
        assert [row[0] for row in rows] == [DEBIAN_HIT, BITNAMI_HIT]
        assert [row[1] for row in rows] == ["4871", "0"]
        # `Official` arrives as "[OK]" or "", not as a bool: an empty string is
        # truthy nowhere here, and the column says yes or nothing.
        assert [row[2] for row in rows] == ["yes", "—"]
        assert rows[0][3].startswith("Debian is a Linux distribution")


async def test_the_term_that_was_searched_for_stays_in_the_box(root):
    # The person's answers survive a rebuild; podman's are read again.
    app = an_app(root)
    async with app.run_test(size=SIZE) as pilot:
        view = await wait_built(app, pilot)
        await search_for(app, pilot, view, "debian")
        view.rebuild()
        await wait_built(app, pilot)
        assert view.query_one("#input-search", Input).value == "debian"
        assert rows_of(view)[0][0] == DEBIAN_HIT


async def test_enter_in_the_box_searches(root):
    app = an_app(root)
    async with app.run_test(size=SIZE) as pilot:
        view = await wait_built(app, pilot)
        field = view.query_one("#input-search", Input)
        field.value = "debian"
        app.set_focus(field)
        await pilot.press("enter")
        await wait_built(app, pilot)
        assert rows_of(view)[0][0] == DEBIAN_HIT


async def test_the_term_reaches_podman_with_the_limit(root):
    app = an_app(root)
    async with app.run_test(size=SIZE) as pilot:
        view = await wait_built(app, pilot)
        await search_for(app, pilot, view, "debian")
        searches = [call for call in app.engine.calls if call[0] == "search"]
        assert searches[-1][-1] == "debian"
        assert "--limit" in searches[-1]


async def test_a_term_is_stripped_before_it_is_searched_for(root):
    # A trailing space is not part of a repository name, and a registry that
    # was asked for one answers nothing rather than correcting it.
    app = an_app(root)
    async with app.run_test(size=SIZE) as pilot:
        view = await wait_built(app, pilot)
        await search_for(app, pilot, view, "  debian  ")
        searches = [call for call in app.engine.calls if call[0] == "search"]
        assert searches[-1][-1] == "debian"


async def test_a_new_search_starts_at_the_first_result(root):
    # Row 2 of the last search is not row 2 of this one; a remembered cursor
    # would pull whatever happened to be in that position.
    hits = json.dumps([{"Name": "docker.io/other/thing", "Description": "x", "Stars": 1}])
    engine = StreamingPodman()
    app = an_app(root, engine)
    async with app.run_test(size=SIZE) as pilot:
        view = await wait_built(app, pilot)
        await search_for(app, pilot, view, "debian")
        view.query_one("#table-hits", DataTable).cursor_coordinate = (1, 0)
        await pilot.pause()
        engine.responses["search --format json"] = hits
        await search_for(app, pilot, view, "other")
        assert view._row == 0
        await press_button(app, pilot, "#btn-hit-pull")
        await app.workers.wait_for_complete()
        await wait_built(app, pilot)
        assert engine.streamed == [["podman", "pull", "docker.io/other/thing:latest"]]


async def test_a_search_that_found_nothing_also_resets_the_cursor(root):
    """The one case where the page has to reset the row itself.

    Filling a `DataTable` announces a `RowHighlighted` for row 0, so a search
    that *has* results resets the cursor whether the page asks for it or not --
    which is why the test above measured zero against a mutant that deleted the
    reset. A search that finds nothing draws no table and makes no
    announcement, so this is the search after which a remembered row 2 would
    still be row 2.
    """
    engine = StreamingPodman()
    app = an_app(root, engine)
    async with app.run_test(size=SIZE) as pilot:
        view = await wait_built(app, pilot)
        await search_for(app, pilot, view, "debian")
        view.query_one("#table-hits", DataTable).cursor_coordinate = (1, 0)
        await pilot.pause()
        assert view._row == 1
        engine.responses["search --format json"] = "[]"
        await search_for(app, pilot, view, "nosuchimage")
        assert view._row == 0


async def test_highlighting_a_result_does_not_rebuild_the_page(root):
    app = an_app(root)
    async with app.run_test(size=SIZE) as pilot:
        view = await wait_built(app, pilot)
        await search_for(app, pilot, view, "debian")
        table = view.query_one("#table-hits", DataTable)
        before = (id(table), table.row_count)
        table.cursor_coordinate = (1, 0)
        await pilot.pause()
        now = view.query_one("#table-hits", DataTable)
        assert (id(now), now.row_count) == before
        assert view._row == 1


# -- pulling -----------------------------------------------------------------


async def test_a_bare_repository_name_is_pulled_as_latest(root):
    engine = StreamingPodman(build_lines=["Trying to pull …", "Writing manifest", "Storing"])
    app = an_app(root, engine)
    async with app.run_test(size=SIZE) as pilot:
        view = await wait_built(app, pilot)
        await search_for(app, pilot, view, "debian")
        await press_button(app, pilot, "#btn-hit-pull")
        await app.workers.wait_for_complete()
        await wait_built(app, pilot)

        assert engine.streamed == [["podman", "pull", f"{DEBIAN_HIT}:latest"]]
        assert view._log.lines[0] == f"$ podman pull {DEBIAN_HIT}:latest"
        assert "Storing" in view._log.lines
        assert view.query_one("#log-pull", RichLog)
        assert any("Pull finished" in n.message for n in app._notifications)


async def test_a_name_that_already_has_a_tag_is_pulled_as_it_stands(root):
    hits = json.dumps(
        [
            {
                "Name": "docker.io/library/debian:trixie-slim",
                "Description": "already tagged",
                "Stars": 1,
                "Official": "[OK]",
            }
        ]
    )
    engine = StreamingPodman({"search --format json": hits})
    app = an_app(root, engine)
    async with app.run_test(size=SIZE) as pilot:
        view = await wait_built(app, pilot)
        await search_for(app, pilot, view, "debian")
        await press_button(app, pilot, "#btn-hit-pull")
        await app.workers.wait_for_complete()
        await wait_built(app, pilot)
        assert engine.streamed == [["podman", "pull", "docker.io/library/debian:trixie-slim"]]


async def test_a_port_in_a_registry_host_is_not_mistaken_for_a_tag(root):
    # `localhost:5000/mine` has a colon in it and no tag. Splitting on the last
    # `/` first is what tells the two apart; splitting on the colon alone would
    # pull `localhost` and leave the port as the tag.
    hits = json.dumps(
        [{"Name": "localhost:5000/mine", "Description": "a local registry", "Stars": 0}]
    )
    engine = StreamingPodman({"search --format json": hits})
    app = an_app(root, engine)
    async with app.run_test(size=SIZE) as pilot:
        view = await wait_built(app, pilot)
        await search_for(app, pilot, view, "mine")
        await press_button(app, pilot, "#btn-hit-pull")
        await app.workers.wait_for_complete()
        await wait_built(app, pilot)
        assert engine.streamed == [["podman", "pull", "localhost:5000/mine:latest"]]


async def test_the_highlighted_row_is_the_one_that_is_pulled(root):
    engine = StreamingPodman()
    app = an_app(root, engine)
    async with app.run_test(size=SIZE) as pilot:
        view = await wait_built(app, pilot)
        await search_for(app, pilot, view, "debian")
        view.query_one("#table-hits", DataTable).cursor_coordinate = (1, 0)
        await pilot.pause()
        await press_button(app, pilot, "#btn-hit-pull")
        await app.workers.wait_for_complete()
        await wait_built(app, pilot)
        assert engine.streamed == [["podman", "pull", f"{BITNAMI_HIT}:latest"]]


async def test_the_pull_log_survives_the_rebuild_that_follows_it(root):
    engine = StreamingPodman(build_lines=["Getting image source signatures"])
    app = an_app(root, engine)
    async with app.run_test(size=SIZE) as pilot:
        view = await wait_built(app, pilot)
        await search_for(app, pilot, view, "debian")
        await press_button(app, pilot, "#btn-hit-pull")
        await app.workers.wait_for_complete()
        await wait_built(app, pilot)
        first = view.query_one("#log-pull", RichLog)
        view.rebuild()
        await wait_built(app, pilot)
        second = view.query_one("#log-pull", RichLog)
        assert second is not first
        assert second.lines  # replayed, not empty
        assert "Getting image source signatures" in view._log.lines


async def test_a_pull_that_failed_says_the_exit_code(root):
    engine = StreamingPodman(
        build_lines=["Error: initializing source: unauthorized"], build_returncode=125
    )
    app = an_app(root, engine)
    async with app.run_test(size=SIZE) as pilot:
        view = await wait_built(app, pilot)
        await search_for(app, pilot, view, "debian")
        await press_button(app, pilot, "#btn-hit-pull")
        await app.workers.wait_for_complete()
        await wait_built(app, pilot)
        assert any("Pull failed (exit 125)" in n.message for n in app._notifications)
        assert "unauthorized" in "\n".join(view._log.lines)


async def test_a_pull_that_cannot_start_says_why(root):
    app = an_app(root, RefusingPodman())
    async with app.run_test(size=SIZE) as pilot:
        view = await wait_built(app, pilot)
        await search_for(app, pilot, view, "debian")
        await press_button(app, pilot, "#btn-hit-pull")
        await pilot.pause()
        assert any("not installed" in n.message for n in app._notifications)
        assert view._log._stream is None


async def test_a_second_pull_while_one_is_running_is_refused(root):
    app = an_app(root)
    async with app.run_test(size=SIZE) as pilot:
        view = await wait_built(app, pilot)
        await search_for(app, pilot, view, "debian")
        view._log._stream = StubStream(["x"])
        view._start_pull()
        await pilot.pause()
        assert any("already running" in n.message for n in app._notifications)


async def test_cancel_terminates_the_running_pull(root):
    app = an_app(root)
    async with app.run_test(size=SIZE) as pilot:
        view = await wait_built(app, pilot)
        await search_for(app, pilot, view, "debian")
        view._log._stream = StubStream(["x"])
        view._log.lines = ["$ podman pull x"]
        view.rebuild()
        await wait_built(app, pilot)
        await press_button(app, pilot, "#btn-pull-cancel")
        assert view._log._stream.cancel_calls == 1


async def test_leaving_the_page_mid_pull_cancels_the_process(root):
    # The process is ours and must not outlive the app.
    app = an_app(root)
    async with app.run_test(size=SIZE) as pilot:
        view = await wait_built(app, pilot)
        view._log._stream = StubStream(["x"])
        await view.remove()
        await pilot.pause()
        assert view._log._stream.cancel_calls == 1


async def test_the_pull_button_is_disabled_while_a_pull_runs(root):
    # The refusal below is the guard; this is the control that means nobody
    # reaches it. Both, because a disabled button is the only one of the two a
    # person ever sees.
    app = an_app(root)
    async with app.run_test(size=SIZE) as pilot:
        view = await wait_built(app, pilot)
        await search_for(app, pilot, view, "debian")
        view._log._stream = StubStream(["x"])
        view.rebuild()
        await wait_built(app, pilot)
        assert view.query_one("#btn-hit-pull", Button).disabled


async def test_a_second_pull_after_the_first_finished_is_allowed(root):
    # The refusal is "one at a time", not "one per visit": a page that forgot
    # to let go of the finished stream would never pull again.
    engine = StreamingPodman()
    app = an_app(root, engine)
    async with app.run_test(size=SIZE) as pilot:
        view = await wait_built(app, pilot)
        await search_for(app, pilot, view, "debian")
        await press_button(app, pilot, "#btn-hit-pull")
        await app.workers.wait_for_complete()
        await wait_built(app, pilot)
        assert view._log._stream is None
        await press_button(app, pilot, "#btn-hit-pull")
        await app.workers.wait_for_complete()
        await wait_built(app, pilot)
        assert len(engine.streamed) == 2


async def test_a_cancelled_pull_says_cancelled_rather_than_failed(root):
    # A cancelled process exits non-zero, so the returncode alone would report
    # the person's own Cancel as a failure.
    app = an_app(root)
    async with app.run_test(size=SIZE) as pilot:
        view = await wait_built(app, pilot)
        stream = StubStream(["x"], returncode=130)
        stream.cancel()
        view._log._stream = stream
        view._log._finished(stream)
        await pilot.pause()
        assert any("Pull cancelled" in n.message for n in app._notifications)
        assert not any("Pull failed" in n.message for n in app._notifications)
