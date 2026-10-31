"""Global Settings: the form over `overrides/global`, and who it changes.

Mutants planted one at a time, the whole suite run under xdist (175 passing),
the file restored, the failures in this file recorded. A mutant that
fails tests in several files is listed in each. `0 -> n` was a survivor
until the test that now catches it was written.

    app.py: pill not routed                                            1
    app_list.py: system apps under User                                1
    effective.py: revoked toggles count as grants                      3
    effective.py: the app override sits under the global one           2
    effective.py: toggles compared by what the file says               1
    flatpak.py: system apps sort first                                 1
    global_settings.py: a chip does not choose the app                 1
    global_settings.py: global has portals                             1
    global_settings.py: no apps card                                   3
    global_settings.py: the affects line ignores the user global       3
    global_settings.py: the apps card arrives open                     1
    overrides.py: save writes to the system directory                  1
    permission_form.py: Global's portals card is back                  1
    permission_form.py: global rows say default                        1
    permission_form.py: the cycle skips revoke                         1
    subcat_ribbon.py: ribbon pill posts nothing                        1
    subcat_ribbon.py: tab groups never hidden                          1
"""

from __future__ import annotations

from textual.widgets import Button, Label
from ui_helpers import answer_dialog, card_titles, press_button, wait_built

from flatpaks.services.overrides import GLOBAL
from flatpaks.ui.widgets.permission_form import PermissionForm


def _toggle(view, key, value) -> Button:
    form = view.query_one(PermissionForm)
    widget_id = next(i for i, row in form._rows.items() if row.kind == "toggle" and (row.key, row.value) == (key, value))
    return view.query_one(f"#{widget_id}", Button)


def _global_chips(view) -> list[str]:
    return [str(b.label) for b in view.query("#card-global-apps Button.chip")]


def _affects(view) -> str:
    return str(view.query_one("#global-affects", Label).render())


async def test_untouched_rows_are_not_set_and_nothing_is_changed(make_app, user_overrides):
    app = make_app("global")
    async with app.run_test(size=(160, 60)) as pilot:
        view = await wait_built(app, pilot, "global")
        assert str(_toggle(view, "shared", "network").label) == "not set"
        assert _affects(view) == "Changes no app's permissions right now."
        assert str(view.query_one("#global-path", Label).render()) == str(user_overrides / GLOBAL)
        assert view.query_one("#btn-global-reset", Button).disabled


async def test_save_writes_the_global_file_and_names_who_it_changes(make_app, user_overrides):
    app = make_app("global")
    async with app.run_test(size=(160, 60)) as pilot:
        view = await wait_built(app, pilot, "global")
        network = _toggle(view, "shared", "network")
        network.press()
        network.press()
        await pilot.pause()
        assert str(network.label) == "revoke"
        await press_button(app, pilot, "#btn-global-save")
        await wait_built(app, pilot, "global")
        assert (user_overrides / GLOBAL).read_text() == "[Context]\nshared=!network;\n"
        assert _affects(view) == "Changes 2 apps right now."
        assert _global_chips(view) == ["Firefox", "GNU Image Manipulation Program"]
        assert not view.query_one("#btn-global-reset", Button).disabled


async def test_an_apps_own_override_wins_over_the_global_one(make_app, user_overrides):
    (user_overrides / GLOBAL).write_text("[Context]\nshared=!network;\n")
    (user_overrides / "org.mozilla.firefox").write_text("[Context]\nshared=network;\n")
    app = make_app("global")
    async with app.run_test(size=(160, 60)) as pilot:
        view = await wait_built(app, pilot, "global")
        assert _affects(view) == "Changes 1 app right now."
        assert _global_chips(view) == ["GNU Image Manipulation Program"]


async def test_the_system_global_override_is_shown_beneath(make_app, system_overrides):
    (system_overrides / GLOBAL).write_text("[Context]\ndevices=!dri;\n")
    app = make_app("global")
    async with app.run_test(size=(160, 60)) as pilot:
        view = await wait_built(app, pilot, "global")
        dri = _toggle(view, "devices", "dri")
        assert str(dri.label) == "default · off"
        assert "off from system global" in str(dri.parent.children[2].render())


async def test_remove_asks_then_backs_up_and_removes(make_app, user_overrides, backups):
    (user_overrides / GLOBAL).write_text("[Context]\nshared=!network;\n")
    app = make_app("global")
    async with app.run_test(size=(160, 60)) as pilot:
        await wait_built(app, pilot, "global")
        await press_button(app, pilot, "#btn-global-reset")
        await answer_dialog(app, pilot, "#btn-dialog-yes")
        view = await wait_built(app, pilot, "global")
        assert not (user_overrides / GLOBAL).exists()
        assert [p.read_text() for p in backups.iterdir()] == ["[Context]\nshared=!network;\n"]
        assert _affects(view) == "Changes no app's permissions right now."


async def test_on_the_global_form_everything_in_force_is_marked(make_app, user_overrides, system_overrides):
    (system_overrides / GLOBAL).write_text("[Context]\ndevices=!dri;\nshared=network;\n")
    (user_overrides / GLOBAL).write_text("[Context]\nsockets=!x11;\n")
    app = make_app("global")
    async with app.run_test(size=(160, 60)) as pilot:
        view = await wait_built(app, pilot, "global")
        form = view.query_one(PermissionForm)
        marked = [
            row.value for widget_id, row in form._rows.items()
            if view.query_one(f"#{widget_id}").parent.has_class("-changed")
        ]
        # A revoke of what no app is given by default changes nothing.
        assert marked == ["network"]


async def test_the_global_form_has_the_same_tabs_and_no_portal_answers(make_app):
    from textual.widgets import ContentSwitcher, DataTable

    app = make_app("global")
    async with app.run_test(size=(160, 60)) as pilot:
        view = await wait_built(app, pilot, "global")
        assert view.query_one("#perm-tabs", ContentSwitcher).current == "tab-overview"
        assert app.query_one("#tabs-global").display and not app.query_one("#tabs-apps").display
        await press_button(app, pilot, "#ptab-global--tab-socket")
        await pilot.pause()
        assert view.query_one("#perm-tabs", ContentSwitcher).current == "tab-socket"
        assert not view.query("#card-perm-portals")  # the store has no global answer
        assert not [c for c in app.flatpak.calls if c[1].startswith("permission-")]
        table = view.query_one("#table-perm-effective", DataTable)
        assert [str(c.label) for c in table.columns.values()] == ["Permission", "Group", "From"]


async def test_the_apps_it_changes_are_folded_chips_that_open_the_app(make_app, user_overrides):
    (user_overrides / GLOBAL).write_text("[Context]\nshared=!network;\n")
    (user_overrides / "org.mozilla.firefox").write_text("[Context]\nshared=network;\n")
    app = make_app("global")
    async with app.run_test(size=(160, 60)) as pilot:
        view = await wait_built(app, pilot, "global")
        assert view.query_one("#card-global-apps").collapsed
        await press_button(app, pilot, "#btn-open-app-0")
        apps = await wait_built(app, pilot, "apps")
        assert app.selected_app == "system/org.gimp.GIMP"
        assert card_titles(apps)[0] == "GNU Image Manipulation Program"


async def test_no_app_changed_means_no_apps_card(make_app):
    app = make_app("global")
    async with app.run_test(size=(160, 60)) as pilot:
        view = await wait_built(app, pilot, "global")
        assert not view.query("#card-global-apps")
