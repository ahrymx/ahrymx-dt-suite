"""The statistics page: what it counts, and what it refuses to do about it.

Three things are asserted because each is invisible when wrong:

* **A zero is not a blank.** A shell at a prompt costs 0.0% of a CPU and a
  `podman stats` that could not read a cgroup has nothing to say, and a page
  that drew both as `0` would look correct. The two are pinned separately.
* **The containers survive the figures failing.** Rootless `podman stats`
  wants cgroups v2 with the controllers delegated; without them the containers
  run and list perfectly well. A page that blanked for it would hide what is
  running because it could not say what it cost.
* **A highlight does not re-read.** Filling a `DataTable` announces row 0, so a
  page that re-read on `RowHighlighted` reads forever. The announcement is
  refused at the source and the count of arrivals is what proves it
  (`ui_helpers.watch_highlights`).

And one that is the whole point of the page replacing the one before it: the
only act here is Stop. There is no build, no prune and no rebuild -- those have
homes, and a fourth door onto a rebuild is how two pages come to disagree about
what a rebuild is.

Mutants planted one at a time, the suite run, the file restored, the count
recorded. Baseline: **797 passing, 0 failing** -- the round-7 suite less
`test_installer.py`. The three rows repaired below were re-measured against
**800**, which is the suite with their repairs in it.

    views/stats.py: an unreadable figure is drawn as a zero         1
    views/stats.py: an unbuilt environment's cell is a zero size    1
    views/stats.py: the fill is not prevented from announcing       1
    views/stats.py: a highlight rebuilds the page                   1
    views/stats.py: Stop acts without confirming                    1
    views/stats.py: a cancelled dialog stops anyway                 1
    views/stats.py: the summary counts the first row only           1
    views/stats.py: the reserved mark replaces the name             1
    views/stats.py: Refresh does not read again                     1
    views/stats.py: the page holds only the composite service       1 (801)
    views/stats.py: the missing-figures line is drawn per row       0 -> 1 (800)
    views/stats.py: the cursor is not restored after a fill         0 -> 1 (800)
    views/stats.py: the row index is trusted rather than clamped    0 -> 1 (800)
    views/stats.py: the deleted Stop disable put back               0

**The three zeros are three different ways a page about one container proves
nothing**, and the fourth row is the code they cost.

The service-by-reference row is not a zero and is here for a different
reason: it is a **latent defect this page inherited and then did not ship.**
The page it replaced held only its composite service, and
`DevpodsView.forget_probes` finds a page's readers by scanning `vars(self)`
for a `_load_state` -- which a composite does not have. So Refresh took a
fresh `podman stats` sample while the walk of the root and the engine probe
stayed as they were first read, on the one page whose entire subject is what
is there now. The fix is two attributes; what makes it testable is creating
an environment on disk between two reads.

`{len(unknown)} of {len(unknown)}` for the missing-figures line is this
package's second meeting with the same shape: the page this replaced said
"could not tell for 2 of 2" and its mutant measured zero because every row was
unknown, and the repair there was a vault whose rows disagree. Both tests here
failed the whole sample too. The repair is a `podman stats` that answers for
one of two containers, which is also the state a host with a lost cgroup is
actually in.

The cursor restore and the clamp are a pair, and both were invisible for the
same reason: **no test rebuilt the page with the cursor anywhere but row 0.**
Every other test moves the cursor and then acts, and a rebuild is the only
thing that can lose it. One test now refreshes with the cursor on row 1 and
presses Stop; the other stops the row the cursor is on with a podman that then
forgets it, so the list gets shorter under an index pointing past its end.

The last row is the only one measured by *adding* code, and it reads as a
proof: `disabled=self._highlighted() is None` on the Stop button, which is
where this page started, changes nothing at all. The button is drawn only
after the card has returned for an empty list, and `_row` is clamped into the
list it indexes, so the expression cannot be true. A `_refresh_stop_button`
that answered to it went with it. The clamp is the half with the test, and the
row stays so the disable is not put back.
"""

from __future__ import annotations

import json

from fake_podman import STATS_KEY, CannedPodman
from textual.widgets import Button, DataTable, Static
from ui_helpers import answer_dialog, press_button, wait_built, watch_highlights

from devpods.services.engine import _Ran
from devpods.ui.app import DevpodsApp
from devpods.ui.views.stats import StatsView

SIZE = (140, 45)

#: What `fixtures/images.json` says env-a's image costs, as the page says it.
ENV_A_IMAGE = "413 MB"


def an_app(root, engine=None, **kwargs) -> DevpodsApp:
    app = DevpodsApp(root=root, initial_category="stats", **kwargs)
    app.engine = engine or CannedPodman()
    return app


def page_text(view) -> str:
    return "\n".join(str(widget.render()) for widget in view.query(Static))


def rows_of(view, selector: str) -> list[list[str]]:
    table = view.query_one(selector, DataTable)
    return [
        [str(cell) for cell in table.get_row_at(index)]
        for index in range(table.row_count)
    ]


def ps(*containers: dict) -> dict[str, str]:
    """A `podman ps -a` answer, from the fields the page actually reads."""
    return {
        "ps -a --format json": json.dumps([
            {
                "Id": container.get("id", "ff00"),
                "Names": [container["name"]],
                "Image": container.get("image", "localhost/devpod-env-a:latest"),
                "ImageID": container.get(
                    "image_id",
                    "9f1bcb2a3c4d5e6f7a8b9c0d1e2f3a4b5c6d7e8f9a0b1c2d3e4f5a6b7c8d9e0f",
                ),
                "State": container.get("state", "running"),
                "Status": "Up 3 minutes",
            }
            for container in containers
        ])
    }


class StoppingPodman(CannedPodman):
    """A `CannedPodman` that forgets a container once it has been stopped.

    The canned table is fixed, so a stop against it leaves `podman ps` saying
    the container is still up -- which is the one state the cursor tests cannot
    use. What they are about is the list getting SHORTER under a cursor that is
    already in it.
    """

    def __init__(self, *args: object, **kwargs: object) -> None:
        super().__init__(*args, **kwargs)  # type: ignore[arg-type]
        self.stopped: set[str] = set()

    def _run(self, args: list[str], timeout: float):
        ran = super()._run(args, timeout)
        if args[:1] == ["stop"] and len(args) > 1:
            self.stopped.add(args[1])
        elif args[:2] == ["ps", "-a"] and self.stopped and ran.stdout:
            kept = [
                entry
                for entry in json.loads(ran.stdout)
                if entry["Names"][0] not in self.stopped
            ]
            return _Ran(ok=True, stdout=json.dumps(kept))
        return ran


# -- podman is not here ------------------------------------------------------


async def test_a_missing_podman_is_a_panel_and_no_tables(root):
    engine = CannedPodman(available=False, unavailable_reason="podman is not installed")
    app = an_app(root, engine)
    async with app.run_test(size=SIZE) as pilot:
        view = await wait_built(app, pilot)
        assert "podman is not installed" in page_text(view)
        assert len(view.query("#table-vault")) == 0
        assert len(view.query("#table-live")) == 0
        assert len(view.query("#btn-engine-recheck")) == 1


# -- the vault ---------------------------------------------------------------


async def test_the_vault_table_counts_every_environment(root):
    app = an_app(root)
    async with app.run_test(size=SIZE) as pilot:
        view = await wait_built(app, pilot)
        rows = rows_of(view, "#table-vault")
        assert [row[0] for row in rows] == ["env-a", "ENV-B"]
        assert rows[0][1] == ENV_A_IMAGE
        assert rows[0][2] == "2"


async def test_an_environment_with_no_image_says_not_built_rather_than_a_size(root):
    """Two states in this cell, and a third that was deleted for being unreachable.

    "no recipe" was drafted beside "not built". A directory with no recipe in
    it is not an environment -- `DiscoveryService._read_environments` skips it
    -- so no row could ever carry it.
    """
    app = an_app(root)
    async with app.run_test(size=SIZE) as pilot:
        view = await wait_built(app, pilot)
        assert rows_of(view, "#table-vault")[1][1] == "not built"
        assert "no recipe" not in page_text(view)


async def test_the_summary_line_totals_the_table_under_it(root):
    app = an_app(root)
    async with app.run_test(size=SIZE) as pilot:
        view = await wait_built(app, pilot)
        text = page_text(view)
        assert "2 environments" in text
        assert "1 built" in text
        assert ENV_A_IMAGE in text
        assert "2 workspaces" in text
        assert "1 up, 1 stopped" in text


async def test_the_summary_says_the_figure_is_devpods_images_and_not_the_disk(root):
    """Two pages, two figures, one word -- and a reader concluding one is broken.

    `podman system df` on the Reclaim page counts the bases, the layer cache
    and everything else on the machine. This counts the images devpods built.
    They will not agree and are not meant to, so the page says which it is.
    """
    app = an_app(root)
    async with app.run_test(size=SIZE) as pilot:
        view = await wait_built(app, pilot)
        text = page_text(view)
        assert "devpods' own images only" in text
        assert "Reclaim" in text


async def test_an_empty_vault_shows_discoverys_reason_and_the_door_out(root, tmp_path):
    app = an_app(tmp_path / "empty")
    async with app.run_test(size=SIZE) as pilot:
        view = await wait_built(app, pilot)
        assert "empty" in page_text(view)
        assert len(view.query("#btn-new-env")) == 1
        assert len(view.query("#table-vault")) == 0


async def test_the_agent_environment_is_named_as_devpods_own(root_with_agent):
    from devpods.core.agent import AGENT_MARK

    app = an_app(root_with_agent)
    async with app.run_test(size=SIZE) as pilot:
        view = await wait_built(app, pilot)
        # In the table cell, not in a Static: the mark belongs to the row it
        # names, as it does on the three pages that share `env_list.py`.
        named = [row[0] for row in rows_of(view, "#table-vault")]
        assert f"devpods-agent ({AGENT_MARK})" in named


# -- what is running ---------------------------------------------------------


async def test_the_running_container_is_listed_with_its_figures(root):
    app = an_app(root)
    async with app.run_test(size=SIZE) as pilot:
        view = await wait_built(app, pilot)
        rows = rows_of(view, "#table-live")
        assert len(rows) == 1
        assert rows[0][0] == "devpod-env-a-my_project"
        assert rows[0][1] == "env-a"
        assert rows[0][2] == "2.4%"
        assert rows[0][3].startswith("310 MB / ")
        assert rows[0][4] == "18"


async def test_a_true_zero_is_drawn_as_a_zero(root):
    """An idle shell. The figure is 0.0%, and that is a reading."""
    engine = CannedPodman({
        STATS_KEY: '[{"name": "devpod-env-a-my_project", "cpu_percent": "0.00%",'
        ' "mem_usage": "0B / 31.2GB", "pids": "1"}]',
    })
    app = an_app(root, engine)
    async with app.run_test(size=SIZE) as pilot:
        view = await wait_built(app, pilot)
        row = rows_of(view, "#table-live")[0]
        assert row[2] == "0.0%"
        assert row[3].startswith("0 B / ")
        assert row[4] == "1"


async def test_a_figure_podman_could_not_read_is_drawn_as_a_dash(root):
    """The other half of the same decision, and the reason for the optionals."""
    engine = CannedPodman({
        STATS_KEY: '[{"name": "devpod-env-a-my_project", "cpu_percent": "--",'
        ' "mem_usage": "-- / --", "pids": ""}]',
    })
    app = an_app(root, engine)
    async with app.run_test(size=SIZE) as pilot:
        view = await wait_built(app, pilot)
        row = rows_of(view, "#table-live")[0]
        assert row[2] == "—"
        assert row[3] == "—"
        assert row[4] == "—"


async def test_the_containers_are_listed_when_the_figures_cannot_be_read(root):
    engine = CannedPodman({STATS_KEY: _Ran(ok=False, reason="cgroups v2 required")})
    app = an_app(root, engine)
    async with app.run_test(size=SIZE) as pilot:
        view = await wait_built(app, pilot)
        assert len(rows_of(view, "#table-live")) == 1
        text = page_text(view)
        assert "No figures for 1 of 1" in text
        assert "cgroups v2 required" in text


async def test_one_reason_is_said_once_however_many_rows_share_it(root):
    """The cause is one thing the host either does or does not do.

    A copy of it beside every container is the same sentence three times.
    """
    engine = CannedPodman({
        **ps(
            {"name": "devpod-env-a-my_project"},
            {"name": "devpod-env-a-other", "id": "ff01"},
        ),
        STATS_KEY: _Ran(ok=False, reason="cgroups v2 required"),
    })
    app = an_app(root, engine)
    async with app.run_test(size=SIZE) as pilot:
        view = await wait_built(app, pilot)
        text = page_text(view)
        assert text.count("cgroups v2 required") == 1
        assert "No figures for 2 of 2" in text


async def test_the_count_is_of_the_rows_that_have_no_figures(root):
    """Added after measurement: `{len(unknown)} of {len(unknown)}` killed nothing.

    Both of the tests above fail the whole sample, so the count and the total
    are one number and the mutant prints the right sentence. This is the second
    time this package has met that: the page this replaced had a "could not
    tell for 2 of 2" line whose mutant measured zero for exactly this reason,
    and the repair there was a vault whose rows disagree. Here the disagreement
    is podman's -- a host can lose the cgroup for one container and not for
    another, which is why the figures are per row in the first place.
    """
    engine = CannedPodman({
        **ps(
            {"name": "devpod-env-a-my_project"},
            {"name": "devpod-env-a-other", "id": "ff01"},
        ),
        STATS_KEY: '[{"name": "devpod-env-a-my_project", "cpu_percent": "2.40%"}]',
    })
    app = an_app(root, engine)
    async with app.run_test(size=SIZE) as pilot:
        view = await wait_built(app, pilot)
        rows = rows_of(view, "#table-live")
        assert [row[2] for row in rows] == ["2.4%", "\u2014"]
        assert "No figures for 1 of 2" in page_text(view)


async def test_nothing_running_says_why_the_page_is_usually_empty(root):
    """A launch replaces devpods with the container, so this is the normal state.

    Said rather than left blank: a reader looking at an empty table wants to
    know whether it is broken or whether that is what their machine looks like.
    """
    engine = CannedPodman({"ps -a --format json": "[]"})
    app = an_app(root, engine)
    async with app.run_test(size=SIZE) as pilot:
        view = await wait_built(app, pilot)
        assert "Nothing of devpods' is up" in page_text(view)
        assert len(view.query("#table-live")) == 0
        assert len(view.query("#btn-stats-stop")) == 0


async def test_somebody_elses_container_is_not_offered_a_stop_button(root):
    engine = CannedPodman({
        **ps({"name": "postgres", "image": "docker.io/library/postgres:16",
              "image_id": "abcdef"}),
    })
    app = an_app(root, engine)
    async with app.run_test(size=SIZE) as pilot:
        view = await wait_built(app, pilot)
        assert "postgres" not in page_text(view)
        assert len(view.query("#btn-stats-stop")) == 0


async def test_a_container_we_cannot_place_shows_a_dash_for_its_environment(root):
    """Ours by name, unattributable by image, and still stoppable."""
    engine = CannedPodman({
        **ps({"name": "devpod-gone-proj", "image": "localhost/devpod-gone:latest",
              "image_id": "abcdef"}),
    })
    app = an_app(root, engine)
    async with app.run_test(size=SIZE) as pilot:
        view = await wait_built(app, pilot)
        row = rows_of(view, "#table-live")[0]
        assert row[0] == "devpod-gone-proj"
        assert row[1] == "—"
        assert view.query_one("#btn-stats-stop", Button).disabled is False


# -- reading again -----------------------------------------------------------


async def test_refresh_reads_the_machine_again(root):
    """The page's door onto what `r` does, and the reason there is no timer.

    This package has no timers, reactives or polling anywhere -- a page that
    re-read every few seconds would put a `podman stats` sample on the event
    loop forever for a number nobody is watching.
    """
    engine = CannedPodman()
    app = an_app(root, engine)
    async with app.run_test(size=SIZE) as pilot:
        await wait_built(app, pilot)
        before = sum(1 for call in engine.calls if call[:1] == ["stats"])
        await press_button(app, pilot, "#btn-stats-refresh")
        await wait_built(app, pilot)
        after = sum(1 for call in engine.calls if call[:1] == ["stats"])
        assert after > before


async def test_refresh_re_reads_the_vault_and_not_only_podman(root):
    """The page holds its services by reference, and this is why.

    `forget_probes` scans the view for anything with a `_load_state`, and the
    composite `StatsService` has none -- so a page that held only it would
    take a fresh `podman stats` sample on every Refresh while answering from
    the first walk of the root for ever. The counted half of the card would
    then be stale on the one page whose subject is what is there now, and
    nothing on screen would say so. The page this replaced had exactly that.
    """
    app = an_app(root)
    async with app.run_test(size=SIZE) as pilot:
        view = await wait_built(app, pilot)
        assert [row[0] for row in rows_of(view, "#table-vault")] == ["env-a", "ENV-B"]
        (root / "env-c" / "workspaces").mkdir(parents=True)
        (root / "env-c" / "Containerfile").write_text(
            "FROM debian:trixie-slim\n", encoding="utf-8"
        )
        await press_button(app, pilot, "#btn-stats-refresh")
        view = await wait_built(app, pilot)
        assert "env-c" in [row[0] for row in rows_of(view, "#table-vault")]
        assert "3 environments" in page_text(view)


async def test_moving_the_cursor_does_not_read_anything_again(root, monkeypatch):
    """Filling a `DataTable` announces row 0, so this would read forever.

    What `prevent(DataTable.RowHighlighted)` buys is not a different end state;
    it is that the handler is never entered for a move nobody made. The count
    of arrivals is the only way to tell the wrapper from its absence.
    """
    heard = watch_highlights(monkeypatch, StatsView)
    engine = CannedPodman({
        **ps(
            {"name": "devpod-env-a-my_project"},
            {"name": "devpod-env-a-other", "id": "ff01"},
        ),
    })
    app = an_app(root, engine)
    async with app.run_test(size=SIZE) as pilot:
        view = await wait_built(app, pilot)
        assert heard == []
        before = sum(1 for call in engine.calls if call[:1] == ["stats"])
        view.query_one("#table-live", DataTable).cursor_coordinate = (1, 0)
        await pilot.pause()
        assert heard == ["table-live"]
        after = sum(1 for call in engine.calls if call[:1] == ["stats"])
        assert after == before


async def test_the_cursor_survives_a_refresh(root):
    """Added after measurement: dropping the cursor restore killed nothing.

    Every other test that moves the cursor then acts does so without a rebuild
    in between, and a rebuild is the only thing that can lose it -- the body is
    thrown away and the table filled again from row 0. What the restore keeps is
    the agreement between `_row`, which the refused announcement makes
    authoritative, and the row the reader can see under the arrow key.
    """
    engine = CannedPodman({
        **ps(
            {"name": "devpod-env-a-my_project"},
            {"name": "devpod-env-a-other", "id": "ff01"},
        ),
        "stop": "ok\n",
    })
    app = an_app(root, engine)
    async with app.run_test(size=SIZE) as pilot:
        view = await wait_built(app, pilot)
        view.query_one("#table-live", DataTable).cursor_coordinate = (1, 0)
        await pilot.pause()
        await press_button(app, pilot, "#btn-stats-refresh")
        view = await wait_built(app, pilot)
        assert view.query_one("#table-live", DataTable).cursor_row == 1
        await press_button(app, pilot, "#btn-stats-stop")
        await answer_dialog(app, pilot, "#btn-dialog-yes")
        assert ["stop", "devpod-env-a-other"] in engine.calls


async def test_the_cursor_lands_somewhere_real_when_the_list_gets_shorter(root):
    """Added after measurement: the clamp in `_live_card` killed nothing either.

    Stopping the last row is the gesture that shortens the list under the
    cursor, and nothing else on this page can: the rows come from
    `podman ps`. An index left past the end makes `_highlighted()` answer
    None under a button that is always enabled -- so the second Stop below is
    the assertion that matters. It is a press that would do nothing and say
    nothing, which is the one failure a reader cannot tell from a slow podman.
    """
    engine = StoppingPodman({
        **ps(
            {"name": "devpod-env-a-my_project"},
            {"name": "devpod-env-a-other", "id": "ff01"},
        ),
        "stop": "ok\n",
    })
    app = an_app(root, engine)
    async with app.run_test(size=SIZE) as pilot:
        view = await wait_built(app, pilot)
        view.query_one("#table-live", DataTable).cursor_coordinate = (1, 0)
        await pilot.pause()
        await press_button(app, pilot, "#btn-stats-stop")
        await answer_dialog(app, pilot, "#btn-dialog-yes")
        view = await wait_built(app, pilot)
        assert [row[0] for row in rows_of(view, "#table-live")] == [
            "devpod-env-a-my_project"
        ]
        assert view.query_one("#table-live", DataTable).cursor_row == 0
        await press_button(app, pilot, "#btn-stats-stop")
        await answer_dialog(app, pilot, "#btn-dialog-yes")
        assert ["stop", "devpod-env-a-my_project"] in engine.calls


# -- the one act -------------------------------------------------------------


async def test_stopping_asks_first_and_says_what_is_lost(root):
    app = an_app(root)
    async with app.run_test(size=SIZE) as pilot:
        await wait_built(app, pilot)
        await press_button(app, pilot, "#btn-stats-stop")
        text = "\n".join(str(w.render()) for w in app.screen.query(Static))
        assert "devpod-env-a-my_project" in text
        assert "--rm" in text


async def test_a_cancelled_dialog_stops_nothing(root):
    engine = CannedPodman()
    app = an_app(root, engine)
    async with app.run_test(size=SIZE) as pilot:
        await wait_built(app, pilot)
        await press_button(app, pilot, "#btn-stats-stop")
        await answer_dialog(app, pilot, "#btn-dialog-no")
        assert not any(call[:1] == ["stop"] for call in engine.calls)


async def test_confirming_stops_the_highlighted_container(root):
    engine = CannedPodman({
        **ps(
            {"name": "devpod-env-a-my_project"},
            {"name": "devpod-env-a-other", "id": "ff01"},
        ),
        "stop": "ok\n",
    })
    app = an_app(root, engine)
    async with app.run_test(size=SIZE) as pilot:
        view = await wait_built(app, pilot)
        view.query_one("#table-live", DataTable).cursor_coordinate = (1, 0)
        await pilot.pause()
        await press_button(app, pilot, "#btn-stats-stop")
        await answer_dialog(app, pilot, "#btn-dialog-yes")
        assert ["stop", "devpod-env-a-other"] in engine.calls


async def test_the_page_offers_no_build_prune_or_rebuild(root):
    """The reason this page replaced the one before it, pinned as an absence.

    A rebuild lives beside the build it is one flag away from, on the Launch
    page. Disk is the Reclaim page's. A second door onto either is how two
    pages come to disagree about what pressing it does.
    """
    app = an_app(root)
    async with app.run_test(size=SIZE) as pilot:
        view = await wait_built(app, pilot)
        ids = [button.id or "" for button in view.query(Button)]
        assert not [name for name in ids if "build" in name or "prune" in name]
        assert sorted(ids) == ["btn-stats-refresh", "btn-stats-stop"]
