"""Overview: permissions in effect, the broad tag, the filter and the jump.

Mutants planted one at a time, the whole suite run under xdist (161 passing),
the file restored, the failures in this file recorded. A mutant that
fails tests in several files is listed in each. `0 -> n` was a survivor
until the test that now catches it was written.

    app_list.py: system apps under User                                1
    effective.py: x11 never broad                                      5
    flatpak.py: system apps sort first                                 3
    overview.py: a chip does not open the app                          1
    overview.py: broad not sorted first                                4
    overview.py: chips not marked                                      2
    overview.py: the filter ignored                                    1
"""

from __future__ import annotations

from textual.widgets import Button, ContentSwitcher, DataTable, Label, Select
from ui_helpers import card_titles, press_button, wait_built


def _rows(view) -> list[list[str]]:
    table = view.query_one("#table-permissions", DataTable)
    return [[str(c) for c in table.get_row_at(i)] for i in range(table.row_count)]


def _chips(view) -> list[str]:
    return [str(b.label) for b in view.query("#overview-apps Button")]


async def test_broad_grants_come_first_and_are_tagged(make_app):
    app = make_app("overview")
    async with app.run_test(size=(160, 60)) as pilot:
        view = await wait_built(app, pilot, "overview")
        rows = _rows(view)
        assert [r for r in rows if r[3] == "broad"] == rows[:3]
        assert [r[0] for r in rows[:3]] == ["X11 windowing system", "All devices (webcam, etc.)", "All system files (read/write)"]
        assert str(view.query_one("#overview-summary", Label).render()) == (
            f"{len(rows)} permissions held across 3 apps; 3 of them broad."
        )


async def test_the_held_by_card_marks_only_the_apps_it_is_broad_for(make_app):
    app = make_app("overview")
    async with app.run_test(size=(160, 60)) as pilot:
        view = await wait_built(app, pilot, "overview")
        assert _chips(view) == ["Firefox", "GNU Image Manipulation Program ⚠"]


async def test_moving_the_cursor_redraws_the_card_without_reading_flatpak(make_app):
    app = make_app("overview")
    async with app.run_test(size=(160, 60)) as pilot:
        view = await wait_built(app, pilot, "overview")
        calls = len(app.flatpak.calls)
        view.query_one("#table-permissions", DataTable).move_cursor(row=1)
        await pilot.pause()
        assert _chips(view) == ["Firefox ⚠"]
        assert len(app.flatpak.calls) == calls


async def test_an_override_changes_what_is_held(make_app, user_overrides):
    (user_overrides / "org.gimp.GIMP").write_text("[Context]\nfilesystems=!host;\n")
    app = make_app("overview")
    async with app.run_test(size=(160, 60)) as pilot:
        view = await wait_built(app, pilot, "overview")
        assert "All system files (read/write)" not in [r[0] for r in _rows(view)]


async def test_the_filter_shows_broad_only(make_app):
    app = make_app("overview")
    async with app.run_test(size=(160, 60)) as pilot:
        view = await wait_built(app, pilot, "overview")
        view.query_one("#select-overview-filter", Select).value = "broad"
        view = await wait_built(app, pilot, "overview")
        await pilot.pause()
        assert [r[3] for r in _rows(view)] == ["broad"] * 3


async def test_an_app_chip_opens_it_on_the_apps_page(make_app):
    app = make_app("overview")
    async with app.run_test(size=(160, 60)) as pilot:
        await wait_built(app, pilot, "overview")
        await press_button(app, pilot, "#btn-open-app-1")
        apps = await wait_built(app, pilot, "apps")
        assert app.query_one("#main-content", ContentSwitcher).current == "apps"
        assert card_titles(apps)[0] == "GNU Image Manipulation Program"
        assert isinstance(app.query_one("#btn-app-save"), Button)
