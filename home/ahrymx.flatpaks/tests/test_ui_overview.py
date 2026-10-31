"""Overview: permissions in effect, the broad tag, the filter and the jump.

Mutants planted one at a time, the whole suite run under xdist (175 passing),
the file restored, the failures in this file recorded. A mutant that
fails tests in several files is listed in each. `0 -> n` was a survivor
until the test that now catches it was written.

    app_list.py: system apps under User                                1
    effective.py: baseline is always empty                             3
    effective.py: x11 never broad                                      5
    fitted_table.py: no refit on resize                                1
    flatpak.py: system apps sort first                                 3
    flatpaks.tcss: chips are three rows                                1
    flatpaks.tcss: the chip rule ranks below Button:hover              1
    flatpaks.tcss: the stacked class changes nothing                   2
    overview.py: Permission ignores the width                          1
    overview.py: a chip does not open the app                          1
    overview.py: always stacked                                        1
    overview.py: broad not sorted first                                4
    overview.py: everything is tagged changed                          3
    overview.py: never stacked                                         2
    overview.py: no chip is marked broad                               2
    overview.py: nothing is tagged changed                             1
    overview.py: the broad mark trails the name                        2
    overview.py: the changed filter shows broad                        1
    overview.py: the filter is ignored                                 2
    overview.py: the summary drops the changed count                   1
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
            f"{len(rows)} permissions held across 3 apps; 3 of them broad, 0 changed by overrides."
        )


async def test_the_held_by_card_marks_only_the_apps_it_is_broad_for(make_app):
    app = make_app("overview")
    async with app.run_test(size=(160, 60)) as pilot:
        view = await wait_built(app, pilot, "overview")
        assert _chips(view) == ["Firefox", "⚠ GNU Image Manipulation Program"]


async def test_moving_the_cursor_redraws_the_card_without_reading_flatpak(make_app):
    app = make_app("overview")
    async with app.run_test(size=(160, 60)) as pilot:
        view = await wait_built(app, pilot, "overview")
        calls = len(app.flatpak.calls)
        view.query_one("#table-permissions", DataTable).move_cursor(row=1)
        await pilot.pause()
        assert _chips(view) == ["⚠ Firefox"]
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


async def test_chips_are_one_row_and_keep_their_label_when_hovered_or_focused(make_app):
    app = make_app("overview")
    async with app.run_test(size=(160, 60)) as pilot:
        view = await wait_built(app, pilot, "overview")
        chip = view.query_one("#btn-open-app-0", Button)
        assert chip.region.height == 1
        await pilot.hover("#btn-open-app-0")
        await pilot.pause()
        assert chip.is_mouse_over and chip.styles.border_top[0] in ("", "none")
        await pilot.hover("#table-permissions")
        chip.focus()
        await pilot.pause()
        assert chip.has_focus and chip.styles.border_top[0] in ("", "none")
        assert chip.region.height == 1


async def test_held_by_sits_beside_the_table_and_below_it_when_narrow(make_app):
    app = make_app("overview")
    async with app.run_test(size=(160, 60)) as pilot:
        view = await wait_built(app, pilot, "overview")
        await pilot.pause()
        table, held = view.query_one("#card-overview"), view.query_one("#card-overview-apps")
        assert held.region.x > table.region.x and held.region.y == table.region.y
        await pilot.resize_terminal(100, 60)
        await pilot.pause()
        await pilot.pause()
        assert held.region.y > table.region.y and held.region.x == table.region.x


async def test_the_filter_shows_what_overrides_changed(make_app, user_overrides):
    # Neither app's metadata asks for either grant: one override adds each.
    (user_overrides / "org.mozilla.firefox").write_text("[Context]\nfilesystems=xdg-music;\n")
    (user_overrides / "org.gimp.GIMP").write_text("[Context]\ndevices=kvm;\n")
    app = make_app("overview")
    async with app.run_test(size=(160, 60)) as pilot:
        view = await wait_built(app, pilot, "overview")
        view.query_one("#select-overview-filter", Select).value = "changed"
        view = await wait_built(app, pilot, "overview")
        await pilot.pause()
        rows = _rows(view)
        assert all("changed" in r[3] for r in rows)
        labels = [r[0] for r in rows]
        assert len(labels) == 2 and "xdg-music (read/write)" in labels


async def test_the_table_fits_the_page_with_every_column_showing(make_app):
    app = make_app("overview")
    async with app.run_test(size=(120, 50)) as pilot:
        view = await wait_built(app, pilot, "overview")
        await pilot.pause()
        table = view.query_one("#table-permissions", DataTable)
        widths = {str(k.value): c.width for k, c in table.columns.items()}
        assert sum(widths.values()) + 2 * len(widths) <= table.size.width
        assert widths["permission"] > 20  # it takes what the fixed columns leave
