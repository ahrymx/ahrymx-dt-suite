"""The shell: the four menu rows, the keys, the engine label, and the jump.

Mutants planted one at a time, the whole suite run under xdist (161 passing),
the file restored, the failures in this file recorded. A mutant that
fails tests in several files is listed in each. `0 -> n` was a survivor
until the test that now catches it was written.

    app.py: the chosen app is not remembered                           1
    app_list.py: system apps under User                                4
    permission_form.py: form portal changes all                        1
    portals.py: changes all keys                                       1
"""

from __future__ import annotations

from textual.widgets import ContentSwitcher, Label
from ui_helpers import card_titles, enter_view, wait_built

from flatpaks.core.settings import read_settings
from flatpaks.ui.navigation import DOMAINS, navigable_view_ids
from flatpaks.ui.widgets.sidebar import Sidebar


def test_the_menu_is_the_four_pages_in_order():
    assert [d.label for d in DOMAINS] == ["Apps", "Upgrades", "Global Settings", "Overview"]
    assert navigable_view_ids() == ["apps", "upgrades", "global", "overview"]


async def test_every_page_opens(make_app):
    app = make_app()
    async with app.run_test(size=(140, 50)) as pilot:
        for page in navigable_view_ids():
            view = await enter_view(app, pilot, page)
            assert view.id == page
            assert card_titles(view)


async def test_number_keys_navigate(make_app):
    app = make_app()
    async with app.run_test(size=(140, 50)) as pilot:
        await wait_built(app, pilot)
        app.set_focus(None)
        for key, page in (("4", "overview"), ("2", "upgrades"), ("3", "global"), ("1", "apps")):
            await pilot.press(key)
            await wait_built(app, pilot)
            assert app.query_one("#main-content", ContentSwitcher).current == page


async def test_the_sidebar_says_which_flatpak_answered(make_app):
    app = make_app(version="1.16.0")
    async with app.run_test(size=(140, 50)) as pilot:
        await wait_built(app, pilot)
        await pilot.pause()
        label = app.query_one("#sidebar-engine-label", Label)
        assert str(label.render()) == "flatpak 1.16.0"


async def test_without_flatpak_the_sidebar_and_every_page_say_so(make_app):
    app = make_app(available=False)
    async with app.run_test(size=(140, 50)) as pilot:
        await wait_built(app, pilot)
        await pilot.pause()
        assert str(app.query_one("#sidebar-engine-label", Label).render()) == "flatpak: not found"
        assert app.query_one(Sidebar).has_class("-engine-bad")
        for page in ("apps", "upgrades", "overview"):
            view = await enter_view(app, pilot, page)
            assert card_titles(view) == ["Flatpak"]


async def test_select_app_is_remembered(make_app):
    app = make_app()
    async with app.run_test(size=(140, 50)) as pilot:
        await wait_built(app, pilot)
        app.select_app("system/org.gimp.GIMP")
        assert read_settings().last_app == "system/org.gimp.GIMP"
    reopened = make_app()
    assert reopened.selected_app == "system/org.gimp.GIMP"
