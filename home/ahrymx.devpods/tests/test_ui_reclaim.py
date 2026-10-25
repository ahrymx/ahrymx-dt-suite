"""`podman system df`, and the prune buttons that quote it.

One rule is worth a file of tests: **the figure comes before the act.** The
number of bytes podman says it can reclaim is the entire reason anybody presses
a prune button, so it is on the button, it is repeated in the confirmation
before anything happens, and a kind with nothing to reclaim says zero with the
button disabled rather than disappearing. Each of those is pinned separately,
because each is a different way for the page to stop answering the question.

Two further things are asserted because they are invisible when wrong:

* **Size and Reclaimable are different questions**, and a page that showed one
  twice would look right. An image a container is on is in Size and not in
  Reclaimable, and the dialog says so in words.
* **The build cache has no figure at all.** `podman system df` does not report
  it, so its button says "no figure" rather than "0 B" -- a zero there would be
  a claim, and it would wrongly disable the one prune that always has something
  to do.

Mutants planted one at a time, the suite run, the file restored, the count
recorded. Baseline: **431 passing, 0 failing** -- the Phase-3 suite less
`test_installer.py`, which no mutant in a Python file can reach. Phase 4 took
the suite to 475 and re-measured only the rows it added, so these are the
Phase-3 numbers: a count is a fact about a suite at a moment.

    reclaim.py: the figure is not on the button                      5 failures
    reclaim.py: the figure is the size, not what is reclaimable      5
    reclaim.py: nothing to reclaim is still offered                  3
    reclaim.py: the build cache is disabled for having no figure     3
    reclaim.py: the dialog does not say what is kept                 2
    reclaim.py: the build cache's button claims zero                 1
    reclaim.py: the dialog does not say the figure                   1
    reclaim.py: a cancelled dialog prunes anyway                     1
    reclaim.py: every button prunes images                           1
    reclaim.py: a failed prune is reported as a reclaim              1
    reclaim.py: the figures are not read again after a prune         1
    reclaim.py: the df Type is matched case-sensitively              1
    reclaim.py: a category df did not report is not zero             1
    reclaim.py: the total is the first row's figure                  1
    reclaim.py: the total adds up the sizes                          1
    reclaim.py: the table's Size column shows what is reclaimable    1
    reclaim.py: a df that would not answer shows no reason           1

The two fives are the page. Take the figure off the buttons and there is
nothing to decide with; put the category's *size* there instead of its
reclaimable part and every button overstates what pressing it would free -- by
494 MB against 81.6 MB in the fixtures, which is the difference between "this
is where the disk went" and "this is what you can have back". They are the same
count because the same five assertions read the label.

Three for the disabled button and three for the build cache are the two halves
of one decision. `disabled=reclaimable == 0` has to be an identity against
zero, not a truth test: `not reclaimable` reads the same for every kind df
reports and wrongly disables the cache, whose figure is `None` because `podman
system df` does not report it at all. A mutant in each direction, because the
expression is small enough that either is a plausible edit.

Two sizes per row, and the mutant that copies one into the other's column
measures 1: the table is the only place both appear at once, so it is the only
place the mistake is visible. The rest of the page reads Reclaimable alone.

No mutant in this file measures zero.
"""

from __future__ import annotations

import json

from fake_podman import CannedPodman
from textual.widgets import Button, DataTable, Static
from ui_helpers import answer_dialog, press_button, wait_built

from devpods.services.engine import _Ran
from devpods.ui.app import DevpodsApp
from devpods.ui.widgets.status_card import StatusCard

SIZE = (140, 45)

#: The figures in `fixtures/system-df.json`, as the page says them.
IMAGES_RECLAIMABLE = "81.6 MB"
CONTAINERS_RECLAIMABLE = "8.2 kB"


def an_app(root, engine=None, **kwargs) -> DevpodsApp:
    app = DevpodsApp(root=root, initial_category="reclaim", **kwargs)
    app.engine = engine or CannedPodman({"image prune": "deleted\n"})
    return app


def page_text(view) -> str:
    return "\n".join(str(widget.render()) for widget in view.query(Static))


def rows_of(view) -> list[list[str]]:
    table = view.query_one("#table-df", DataTable)
    return [
        [str(cell) for cell in table.get_row_at(index)]
        for index in range(table.row_count)
    ]


def label_of(view, selector: str) -> str:
    return str(view.query_one(selector, Button).label)


def df(**figures: tuple[int, int]) -> dict[str, str]:
    """A `system df` answer with the given (size, reclaimable) per Type."""
    types = {"images": "Images", "containers": "Containers", "volumes": "Local Volumes"}
    return {
        "system df --format json": json.dumps(
            [
                {
                    "Type": types[key],
                    "Total": 1,
                    "Active": 1,
                    "Size": "x",
                    "RawSize": size,
                    "Reclaimable": "x",
                    "RawReclaimable": reclaimable,
                }
                for key, (size, reclaimable) in figures.items()
            ]
        )
    }


def dialog_text(app) -> str:
    return "\n".join(str(widget.render()) for widget in app.screen.query(Static))


# -- podman is not here ------------------------------------------------------


async def test_a_missing_podman_is_a_panel_and_no_prune_buttons(root):
    engine = CannedPodman(available=False, unavailable_reason="podman is not installed")
    app = an_app(root, engine)
    async with app.run_test(size=SIZE) as pilot:
        view = await wait_built(app, pilot)
        assert "podman is not installed" in page_text(view)
        assert len(view.query("#btn-prune-images")) == 0
        assert len(view.query("#table-df")) == 0


# -- what podman is holding --------------------------------------------------


async def test_the_table_is_what_system_df_reported(root):
    app = an_app(root)
    async with app.run_test(size=SIZE) as pilot:
        view = await wait_built(app, pilot)
        rows = rows_of(view)
        assert [row[0] for row in rows] == ["Images", "Containers", "Local Volumes"]
        assert rows[0][1:3] == ["3", "1"]
        # Size and Reclaimable are different numbers, and this is the row where
        # a page that showed one of them twice would be caught.
        assert rows[0][3] == "494 MB"
        assert rows[0][4] == IMAGES_RECLAIMABLE


async def test_the_total_is_every_category_added_up(root):
    # Figures chosen so the sum is nothing any single row says and nothing the
    # sizes add up to either. `fixtures/system-df.json` cannot show this: its
    # containers figure is small enough that the total rounds to the images
    # one, so a total that forgot to add would print the same string.
    app = an_app(root, CannedPodman(df(images=(1, 100_000_000), containers=(2, 200_000_000))))
    async with app.run_test(size=SIZE) as pilot:
        view = await wait_built(app, pilot)
        assert "300 MB reclaimable in total" in page_text(view)


async def test_volumes_are_shown_and_cannot_be_pruned_from_here(root):
    # Deliberate: devpods never creates a named volume, so one podman is
    # holding is somebody else's data. The figure answers where the disk went.
    app = an_app(root)
    async with app.run_test(size=SIZE) as pilot:
        view = await wait_built(app, pilot)
        assert "Local Volumes" in [row[0] for row in rows_of(view)]
        assert len(view.query("#btn-prune-volumes")) == 0


async def test_a_df_that_could_not_be_read_shows_the_reason(root):
    engine = CannedPodman(
        {"system df --format json": _Ran(ok=False, reason="podman: unexpected EOF")}
    )
    app = an_app(root, engine)
    async with app.run_test(size=SIZE) as pilot:
        view = await wait_built(app, pilot)
        assert "unexpected EOF" in page_text(view)
        assert len(view.query("#table-df")) == 0
        # The buttons are still there -- a df that would not answer is not a
        # reason to take away the prune that would fix the disk.
        assert view.query_one("#btn-prune-images", Button)


async def test_an_empty_df_says_podman_is_holding_nothing(root):
    app = an_app(root, CannedPodman({"system df --format json": "[]"}))
    async with app.run_test(size=SIZE) as pilot:
        view = await wait_built(app, pilot)
        assert "podman holds nothing yet" in page_text(view)
        assert len(view.query("#table-df")) == 0


# -- the figure on the button ------------------------------------------------


async def test_each_button_carries_its_own_figure(root):
    app = an_app(root)
    async with app.run_test(size=SIZE) as pilot:
        view = await wait_built(app, pilot)
        assert label_of(view, "#btn-prune-images") == f"Prune images ({IMAGES_RECLAIMABLE})"
        assert (
            label_of(view, "#btn-prune-containers")
            == f"Prune containers ({CONTAINERS_RECLAIMABLE})"
        )


async def test_the_build_cache_button_says_there_is_no_figure(root):
    # Not "0 B": a zero is a claim, and it would disable the one prune that
    # always has something to do.
    app = an_app(root)
    async with app.run_test(size=SIZE) as pilot:
        view = await wait_built(app, pilot)
        assert label_of(view, "#btn-prune-cache") == "Prune build cache (no figure)"
        assert not view.query_one("#btn-prune-cache", Button).disabled
        # The card carries the same fact in the words it has room for.
        assert "The build cache has none" in page_text(view)


async def test_a_kind_with_nothing_to_reclaim_shows_the_zero_and_refuses(root):
    app = an_app(root, CannedPodman(df(images=(494406860, 0), containers=(16400, 8200))))
    async with app.run_test(size=SIZE) as pilot:
        view = await wait_built(app, pilot)
        button = view.query_one("#btn-prune-images", Button)
        assert str(button.label) == "Prune images (0 B)"
        assert button.disabled
        # The other kind is unaffected: disabling is per figure, not per page.
        assert not view.query_one("#btn-prune-containers", Button).disabled


async def test_a_category_df_did_not_report_counts_as_nothing_to_reclaim(root):
    app = an_app(root, CannedPodman(df(containers=(16400, 8200))))
    async with app.run_test(size=SIZE) as pilot:
        view = await wait_built(app, pilot)
        button = view.query_one("#btn-prune-images", Button)
        assert str(button.label) == "Prune images (0 B)"
        assert button.disabled


async def test_podmans_own_capitalisation_is_not_what_the_figure_depends_on(root):
    # The Type field is podman's wording. A comparison that kept its case would
    # report zero for every category the day podman wrote "images".
    engine = CannedPodman(
        {
            "system df --format json": json.dumps(
                [
                    {
                        "Type": "images",
                        "Total": 1,
                        "Active": 0,
                        "RawSize": 100,
                        "RawReclaimable": 81579212,
                    }
                ]
            )
        }
    )
    app = an_app(root, engine)
    async with app.run_test(size=SIZE) as pilot:
        view = await wait_built(app, pilot)
        assert label_of(view, "#btn-prune-images") == f"Prune images ({IMAGES_RECLAIMABLE})"


# -- the figure before the act -----------------------------------------------


async def test_pruning_asks_first_with_the_figure_in_the_question(root):
    app = an_app(root)
    async with app.run_test(size=SIZE) as pilot:
        await wait_built(app, pilot)
        await press_button(app, pilot, "#btn-prune-images")
        text = dialog_text(app)
        assert "Prune images?" in text
        assert f"{IMAGES_RECLAIMABLE} is what podman says it can reclaim" in text
        # And what survives it, because "prune images" sounds like it might not.
        assert "An image a container is on" in text
        assert not any(call[:2] == ["image", "prune"] for call in app.engine.calls)
        await answer_dialog(app, pilot, "#btn-dialog-no")


async def test_the_cache_dialog_says_why_it_has_no_figure(root):
    app = an_app(root)
    async with app.run_test(size=SIZE) as pilot:
        await wait_built(app, pilot)
        await press_button(app, pilot, "#btn-prune-cache")
        text = dialog_text(app)
        assert "no figure to show first" in text
        assert "the next build of each environment is slower once" in text
        await answer_dialog(app, pilot, "#btn-dialog-no")


async def test_cancelling_prunes_nothing(root):
    app = an_app(root)
    async with app.run_test(size=SIZE) as pilot:
        await wait_built(app, pilot)
        await press_button(app, pilot, "#btn-prune-images")
        await answer_dialog(app, pilot, "#btn-dialog-no")
        assert not any(call[:2] == ["image", "prune"] for call in app.engine.calls)


async def test_confirming_runs_the_prune_for_that_kind_and_says_what_it_said(root):
    app = an_app(root, CannedPodman({"image prune": "81.6MB reclaimed\n"}))
    async with app.run_test(size=SIZE) as pilot:
        await wait_built(app, pilot)
        await press_button(app, pilot, "#btn-prune-images")
        await answer_dialog(app, pilot, "#btn-dialog-yes")
        assert ["image", "prune", "--force"] in app.engine.calls
        assert any("81.6MB reclaimed" in n.message for n in app._notifications)


async def test_each_button_prunes_its_own_kind(root):
    app = an_app(root, CannedPodman({"container prune": "", "builder prune": ""}))
    async with app.run_test(size=SIZE) as pilot:
        await wait_built(app, pilot)
        await press_button(app, pilot, "#btn-prune-containers")
        await answer_dialog(app, pilot, "#btn-dialog-yes")
        await press_button(app, pilot, "#btn-prune-cache")
        await answer_dialog(app, pilot, "#btn-dialog-yes")
        assert ["container", "prune", "--force"] in app.engine.calls
        assert ["builder", "prune", "--force"] in app.engine.calls
        assert not any(call[:2] == ["image", "prune"] for call in app.engine.calls)


async def test_a_prune_that_failed_is_an_error_not_a_reclaim(root):
    engine = CannedPodman(
        {"image prune": _Ran(ok=False, reason="layer is in use by another container")}
    )
    app = an_app(root, engine)
    async with app.run_test(size=SIZE) as pilot:
        await wait_built(app, pilot)
        await press_button(app, pilot, "#btn-prune-images")
        await answer_dialog(app, pilot, "#btn-dialog-yes")
        failures = [n for n in app._notifications if n.severity == "error"]
        assert failures and "could not prune images" in failures[-1].message


async def test_the_page_is_read_again_after_a_prune(root):
    # The figures are stale the instant the prune returns; a page that kept
    # them would offer to reclaim bytes that are already gone.
    class Reclaiming(CannedPodman):
        def _run(self, args, timeout):
            if args[:2] == ["image", "prune"]:
                self.responses["system df --format json"] = json.dumps(
                    [{"Type": "Images", "Total": 1, "Active": 1,
                      "RawSize": 100, "RawReclaimable": 0}]
                )
            return super()._run(args, timeout)

    app = an_app(root, Reclaiming())
    async with app.run_test(size=SIZE) as pilot:
        view = await wait_built(app, pilot)
        await press_button(app, pilot, "#btn-prune-images")
        await answer_dialog(app, pilot, "#btn-dialog-yes")
        await wait_built(app, pilot)
        assert str(view.query_one("#btn-prune-images", Button).label) == "Prune images (0 B)"
        assert view.query_one("#btn-prune-images", Button).disabled


# -- the page itself ---------------------------------------------------------


async def test_the_page_has_both_cards_and_the_sizes_are_explained(root):
    app = an_app(root)
    async with app.run_test(size=SIZE) as pilot:
        view = await wait_built(app, pilot)
        assert [str(card.title) for card in view.query(StatusCard)] == [
            "Disk usage",
            "Reclaim",
        ]
        assert "Reclaimable is the part of Size nothing is using" in page_text(view)
