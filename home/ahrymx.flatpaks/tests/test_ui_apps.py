"""The Apps page: the list of apps, the three-state form, Save, Discard and Reset.

Mutants planted one at a time, the whole suite run under xdist (161 passing),
the file restored, the failures in this file recorded. A mutant that
fails tests in several files is listed in each. `0 -> n` was a survivor
until the test that now catches it was written.

    app.py: brackets not to form                                       2
    app.py: a No in the confirm still goes ahead                       2
    app.py: pill not lit                                               3
    app.py: pill not routed                                            2
    app.py: r and q count no unsaved edits                             2
    app.py: / reaches no page                                          1
    app_list.py: the filter loses the highlighted app                  0 -> 1
    app_list.py: an empty installation keeps its heading               2
    app_list.py: the filter is case-sensitive                          1
    app_list.py: the filter ignores the app id                         1
    app_list.py: no edit mark                                          1
    app_list.py: a wrapped name is not indented                        2
    app_list.py: system apps under User                                43
    apps.py: apps failures silent                                      1
    apps.py: apps forgets tab                                          2
    apps.py: apps no portals saved                                     2
    apps.py: apps no tab passed                                        2
    apps.py: Apps reports no unsaved edits                             4
    apps.py: Escape leaves the filter text                             0 -> 1
    apps.py: a jump from Overview drops a draft unasked                1
    apps.py: keeping a draft leaves the jump's app selected            1
    apps.py: Enter in the filter keeps focus there                     0 -> 1
    apps.py: switching apps discards unasked                           1
    base.py: a return visit rebuilds over a draft                      1
    context.py: rw written with its suffix                             1
    context.py: unset variables skip unset-environment                 1
    effective.py: baseline is always empty                             3
    effective.py: persistent never departs                             1
    effective.py: revoked toggles count as grants                      1
    effective.py: the app override sits under the global one           4
    effective.py: toggles compared by what the file says               2
    flatpak.py: failures dropped                                       1
    flatpak.py: read failure ignored                                   1
    flatpak.py: remove→set                                             1
    flatpak.py: system apps sort first                                 16
    flatpaks.tcss: border not important                                2
    flatpaks.tcss: buttons 3 tall                                      2
    flatpaks.tcss: row padding back                                    1
    flatpaks.tcss: tab pills unpadded lost                             1
    keyfile.py: a new key goes first in its group                      2
    overrides.py: save writes to the system directory                  3
    permission_form.py: ../ allowed in a path                          1
    permission_form.py: a relative path allowed                        1
    permission_form.py: added inverted                                 1
    permission_form.py: an edit does not re-mark                       1
    permission_form.py: an undotted bus name allowed                   1
    permission_form.py: discard keeps portals                          0 -> 1
    permission_form.py: form portal changes all                        16
    permission_form.py: form tab not tracked                           2
    permission_form.py: the hint names the app's own metadata          1
    permission_form.py: inherited lines never marked                   0 -> 1
    permission_form.py: legend back                                    1
    permission_form.py: marked against saved, not the draft            1
    permission_form.py: no resize refill                               0 -> 1
    permission_form.py: no toggle card                                 1
    permission_form.py: persistent changes not counted                 2
    permission_form.py: portal mark inverted                           1
    permission_form.py: portal not counted                             3
    permission_form.py: portal select ignored                          3
    permission_form.py: removed rows dropped                           1
    permission_form.py: show_tab no message                            4
    permission_form.py: source first layer                             1
    permission_form.py: step ignores delta                             1
    permission_form.py: tab not restored                               2
    permission_form.py: table not refreshed                            1
    permission_form.py: the cycle skips revoke                         4
    permission_form.py: width not fitted                               2
    portals.py: changes all keys                                       16
    portals.py: kept→default                                           1
    portals.py: other app kept                                         1
    subcat_ribbon.py: crumb on tabbed page                             1
    subcat_ribbon.py: lit class -active                                3
    subcat_ribbon.py: mark_tab lights all                              2
    subcat_ribbon.py: ribbon pill posts nothing                        2
    subcat_ribbon.py: tab groups never hidden                          1
"""

from __future__ import annotations

from textual.widgets import Button, ContentSwitcher, DataTable, Input, Label, Select
from ui_helpers import answer_dialog, card_titles, press_button, wait_built

from flatpaks.ui.views.apps import AppsView
from flatpaks.ui.widgets.app_list import LIST_WIDTH, AppList, wrap_name
from flatpaks.ui.widgets.permission_form import PermissionForm


def _toggle(view, key, value) -> Button:
    form = view.query_one(PermissionForm)
    widget_id = next(i for i, row in form._rows.items() if row.kind == "toggle" and (row.key, row.value) == (key, value))
    return view.query_one(f"#{widget_id}", Button)


def _fs_select(view, path) -> Select:
    form = view.query_one(PermissionForm)
    widget_id = next(i for i, row in form._rows.items() if row.kind == "fs" and row.value == path)
    return view.query_one(f"#{widget_id}", Select)



async def _open(view, pilot, tab):
    view.query_one(PermissionForm).show_tab(tab)
    await pilot.pause()


def _open_tab(view) -> str:
    return view.query_one("#perm-tabs", ContentSwitcher).current


#: No portal answers stored, for a test about the override alone.
NO_PORTALS = {"permission-show org.mozilla.firefox": ""}


def _prompts(view) -> list[str]:
    return [str(o.prompt) for o in view.query_one(AppList).options]


async def _choose(view, pilot, key):
    apps = view.query_one(AppList)
    apps.highlighted = apps.get_option_index(key)
    apps.action_select()
    await pilot.pause()


async def test_the_list_groups_by_installation(make_app):
    app = make_app()
    async with app.run_test(size=(160, 60)) as pilot:
        view = await wait_built(app, pilot, "apps")
        apps = view.query_one(AppList)
        assert _prompts(view) == ["User (2)", "Firefox", "Notes", "System (1)", "GNU Image Manipulation\n  Program"]
        assert [o.disabled for o in apps.options] == [True, False, False, True, False]
        assert apps.keys() == ["user/org.mozilla.firefox", "user/com.example.Notes", "system/org.gimp.GIMP"]


async def test_a_long_name_wraps_instead_of_widening_the_column(make_app):
    app = make_app()
    async with app.run_test(size=(160, 60)) as pilot:
        view = await wait_built(app, pilot, "apps")
        apps = view.query_one(AppList)
        assert apps.region.width == LIST_WIDTH
        assert apps.virtual_size.height > len(apps.options)


async def test_the_first_app_is_shown_and_its_defaults_name_their_source(make_app):
    app = make_app()
    async with app.run_test(size=(160, 60)) as pilot:
        view = await wait_built(app, pilot, "apps")
        assert card_titles(view)[0] == "Firefox"
        x11 = _toggle(view, "sockets", "x11")
        assert str(x11.label) == "default · on"
        assert str(_toggle(view, "sockets", "ssh-auth").label) == "default · off"


async def test_cycling_a_row_counts_a_change_and_enables_save(make_app):
    app = make_app()
    async with app.run_test(size=(160, 60)) as pilot:
        view = await wait_built(app, pilot, "apps")
        save = view.query_one("#btn-app-save", Button)
        assert save.disabled
        x11 = _toggle(view, "sockets", "x11")
        x11.press()
        await pilot.pause()
        assert str(x11.label) == "grant" and x11.has_class("-grant")
        x11.press()
        await pilot.pause()
        assert str(x11.label) == "revoke" and x11.has_class("-revoke")
        assert not save.disabled and str(save.label) == "Save (1 change)"
        x11.press()
        await pilot.pause()
        assert str(x11.label) == "default · on"
        assert save.disabled


async def test_save_writes_the_user_override(make_app, user_overrides):
    app = make_app()
    async with app.run_test(size=(160, 60)) as pilot:
        view = await wait_built(app, pilot, "apps")
        x11 = _toggle(view, "sockets", "x11")
        x11.press()
        x11.press()
        _fs_select(view, "home").value = "ro"
        await pilot.pause()
        await press_button(app, pilot, "#btn-app-save")
        await wait_built(app, pilot, "apps")
        assert (user_overrides / "org.mozilla.firefox").read_text() == (
            "[Context]\nsockets=!x11;\nfilesystems=home:ro;\n"
        )
        assert str(_toggle(view, "sockets", "x11").label) == "revoke"
        assert _prompts(view)[1] == "Firefox ✎"


async def test_a_system_app_saves_to_the_user_directory(make_app, user_overrides, system_overrides):
    (system_overrides / "org.gimp.GIMP").write_text("[Context]\nsockets=!x11;\n")
    app = make_app()
    app.selected_app = "system/org.gimp.GIMP"
    async with app.run_test(size=(160, 60)) as pilot:
        view = await wait_built(app, pilot, "apps")
        x11 = _toggle(view, "sockets", "x11")
        assert str(x11.label) == "default · off"
        assert "off from system override" in str(view.query_one("#" + x11.id).parent.children[2].render())
        x11.press()
        await pilot.pause()
        await press_button(app, pilot, "#btn-app-save")
        await wait_built(app, pilot, "apps")
        assert (user_overrides / "org.gimp.GIMP").read_text() == "[Context]\nsockets=x11;\n"
        assert (system_overrides / "org.gimp.GIMP").read_text() == "[Context]\nsockets=!x11;\n"


async def test_discard_puts_the_form_back(make_app):
    app = make_app()
    async with app.run_test(size=(160, 60)) as pilot:
        view = await wait_built(app, pilot, "apps")
        _toggle(view, "devices", "dri").press()
        await pilot.pause()
        await press_button(app, pilot, "#btn-app-discard")
        await pilot.pause()
        assert str(_toggle(view, "devices", "dri").label) == "default · off"
        assert view.query_one("#btn-app-save", Button).disabled


async def test_reset_asks_then_removes_the_override(make_app, user_overrides, backups):
    (user_overrides / "org.mozilla.firefox").write_text("[Context]\nsockets=!x11;\n")
    app = make_app()
    async with app.run_test(size=(160, 60)) as pilot:
        view = await wait_built(app, pilot, "apps")
        assert not view.query_one("#btn-app-reset", Button).disabled
        await press_button(app, pilot, "#btn-app-reset")
        await answer_dialog(app, pilot, "#btn-dialog-no")
        assert (user_overrides / "org.mozilla.firefox").exists()
        await press_button(app, pilot, "#btn-app-reset")
        await answer_dialog(app, pilot, "#btn-dialog-yes")
        await wait_built(app, pilot, "apps")
        assert not (user_overrides / "org.mozilla.firefox").exists()
        assert len(list(backups.iterdir())) == 1
        assert view.query_one("#btn-app-reset", Button).disabled


async def test_choosing_another_app_with_unsaved_changes_asks_first(make_app):
    app = make_app()
    async with app.run_test(size=(160, 60)) as pilot:
        view = await wait_built(app, pilot, "apps")
        _toggle(view, "devices", "dri").press()
        await pilot.pause()
        await _choose(view, pilot, "system/org.gimp.GIMP")
        assert "Discard 1 unsaved change to Firefox?" in str(app.screen.query_one(Label).render())
        await answer_dialog(app, pilot, "#btn-dialog-no")
        assert card_titles(view)[0] == "Firefox"
        await _choose(view, pilot, "system/org.gimp.GIMP")
        await answer_dialog(app, pilot, "#btn-dialog-yes")
        await wait_built(app, pilot, "apps")
        assert card_titles(view)[0] == "GNU Image Manipulation Program"
        assert app.selected_app == "system/org.gimp.GIMP"


async def test_choosing_an_app_reads_only_its_metadata(make_app):
    app = make_app()
    async with app.run_test(size=(160, 60)) as pilot:
        view = await wait_built(app, pilot, "apps")
        infos = [c for c in app.flatpak.calls if c[1] == "info"]
        assert [c[-1] for c in infos] == ["org.mozilla.firefox"]
        view.query_one(AppList).move_to("user/com.example.Notes")
        await pilot.pause()
        assert [c[-1] for c in app.flatpak.calls if c[1] == "info"] == ["org.mozilla.firefox"]


async def test_adding_a_path_a_directory_a_variable_and_a_bus_name(make_app, user_overrides):
    app = make_app()
    app.selected_app = "user/com.example.Notes"
    async with app.run_test(size=(160, 60)) as pilot:
        view = await wait_built(app, pilot, "apps")
        for input_id, value, button in (
            ("#input-fs-new", "~/Notes", "#btn-fs-add"),
            ("#input-persist-new", ".notes/", "#btn-persist-add"),
            ("#input-env-new", "EDITOR=vim", "#btn-env-set"),
            ("#input-env-new", "NOTES_BACKEND", "#btn-env-unset"),
            ("#input-session-new", "org.freedesktop.Notifications", "#btn-session-add"),
        ):
            view.query_one(input_id, Input).value = value
            await press_button(app, pilot, button)
        assert str(view.query_one("#btn-app-save", Button).label) == "Save (5 changes)"
        await press_button(app, pilot, "#btn-app-save")
        await wait_built(app, pilot, "apps")
        assert (user_overrides / "com.example.Notes").read_text() == (
            "[Context]\nfilesystems=~/Notes;\npersistent=.notes;\nunset-environment=NOTES_BACKEND;\n"
            "\n[Environment]\nEDITOR=vim\nNOTES_BACKEND=\n"
            "\n[Session Bus Policy]\norg.freedesktop.Notifications=talk\n"
        )


async def test_bad_input_is_refused_and_changes_nothing(make_app):
    app = make_app()
    async with app.run_test(size=(160, 60)) as pilot:
        view = await wait_built(app, pilot, "apps")
        for input_id, value, button in (
            ("#input-fs-new", "relative/path", "#btn-fs-add"),
            ("#input-fs-new", "/data/../etc", "#btn-fs-add"),
            ("#input-persist-new", "/abs", "#btn-persist-add"),
            ("#input-env-new", "1BAD=x", "#btn-env-set"),
            ("#input-env-new", "NAME", "#btn-env-set"),
            ("#input-session-new", "nodots", "#btn-session-add"),
        ):
            view.query_one(input_id, Input).value = value
            await press_button(app, pilot, button)
        assert view.query_one(PermissionForm).changes == 0


async def test_removing_a_row_drops_it_from_the_draft(make_app, user_overrides):
    (user_overrides / "org.mozilla.firefox").write_text("[Context]\npersistent=.cache/x;\n")
    app = make_app()
    async with app.run_test(size=(160, 60)) as pilot:
        view = await wait_built(app, pilot, "apps")
        form = view.query_one(PermissionForm)
        remove = next(i for i, row in form._rows.items() if row.kind == "persist-remove")
        await press_button(app, pilot, f"#{remove}")
        assert form.draft.persistent == []
        assert form.changes == 1


async def test_the_jump_from_another_page_lands_on_the_app(make_app):
    app = make_app()
    async with app.run_test(size=(160, 60)) as pilot:
        view = await wait_built(app, pilot, "apps")
        app.select_app("user/com.example.Notes")
        await wait_built(app, pilot, "apps")
        assert card_titles(view)[0] == "Notes"
        assert isinstance(view, AppsView)


async def test_a_hovered_or_focused_state_button_keeps_its_label(make_app):
    """`Button:hover`/`:focus` draw a border, which on a one-row button is the whole row."""
    app = make_app()
    async with app.run_test(size=(160, 60)) as pilot:
        view = await wait_built(app, pilot, "apps")
        x11 = _toggle(view, "sockets", "x11")
        await _open(view, pilot, "tab-socket")
        await pilot.hover(f"#{x11.id}")
        await pilot.pause()
        assert x11.is_mouse_over
        assert x11.styles.border_top[0] in ("", "none")
        await pilot.hover("#btn-app-save")
        x11.focus()
        await pilot.pause()
        assert x11.has_focus and not x11.is_mouse_over
        assert x11.styles.border_top[0] in ("", "none")
        assert x11.content_region.height == 1


def _marked(view) -> list[str]:
    form = view.query_one(PermissionForm)
    marked = []
    for widget_id, row in form._rows.items():
        widget = view.query_one(f"#{widget_id}")
        if widget.parent.has_class("-changed"):
            marked.append(f"{row.kind}:{row.value}")
    marked += [str(line.render()) for line in view.query(".perm-line.-changed")]
    return marked


async def test_settings_changed_since_install_are_marked(make_app, user_overrides):
    (user_overrides / "global").write_text(
        "[Context]\ndevices=dri;\npersistent=.shared;\n\n[Session Bus Policy]\norg.mozilla.firefox_beta=talk\n"
    )
    (user_overrides / "org.mozilla.firefox").write_text(
        "[Context]\nsockets=!x11;\nshared=network;\nfilesystems=xdg-download:ro;\n"
    )
    app = make_app(responses=NO_PORTALS)
    async with app.run_test(size=(160, 60)) as pilot:
        view = await wait_built(app, pilot, "apps")
        # network is granted by the override but the app asks for it anyway:
        # nothing changed. xdg-download went from read/write to read-only.
        assert _marked(view) == [
            "toggle:x11",
            "toggle:dri",
            "fs:xdg-download",
            "~/.shared · from user global",
            "talk org.mozilla.firefox_beta · from user global",
        ]


async def test_the_mark_follows_the_draft_before_a_save(make_app):
    app = make_app(responses=NO_PORTALS)
    async with app.run_test(size=(160, 60)) as pilot:
        view = await wait_built(app, pilot, "apps")
        assert _marked(view) == []
        pcsc = _toggle(view, "sockets", "pcsc")
        pcsc.press()  # grant: the app already asks for it
        await pilot.pause()
        assert _marked(view) == []
        pcsc.press()  # revoke
        await pilot.pause()
        assert _marked(view) == ["toggle:pcsc"]
        _fs_select(view, "home").value = "ro"
        await pilot.pause()
        assert _marked(view) == ["toggle:pcsc", "fs:home"]


# -- tabs ----------------------------------------------------------------------


def _pills(app, page="apps") -> list[str]:
    """The ribbon's tab pills for `page`, as drawn, `*` on the lit one."""
    group = app.query_one(f"#tabs-{page}")
    assert group.display and group.has_class("active")
    return [str(b.label).split(" ", 1)[1] + ("*" if b.has_class("-current") else "") for b in group.query(Button)]


async def _lit(app, pilot, pill: str, page="apps") -> list[str]:
    """The pills once `pill` is lit, or as they stand after a bounded wait.

    The light arrives a few message hops after the switch (form, page, app,
    ribbon), and one `pause` does not always drain them all.
    """
    for _ in range(20):
        if f"{pill}*" in _pills(app, page):
            break
        await pilot.pause()
    return _pills(app, page)


def _pane_of(widget) -> str:
    node = widget
    while not node.has_class("perm-tab"):
        node = node.parent
    return node.id


async def test_the_form_is_tabbed_by_category_and_opens_on_overview(make_app):
    app = make_app()
    async with app.run_test(size=(160, 60)) as pilot:
        view = await wait_built(app, pilot, "apps")
        assert _pills(app) == ["Overview*", "Share", "Socket", "Device", "Allow", "Filesystem", "Bus"]
        assert _open_tab(view) == "tab-overview"
        assert not view.query("Tabs, ContentTabs")  # the strip is the ribbon, not the form
        assert _pane_of(_toggle(view, "shared", "network")) == "tab-share"
        assert _pane_of(_toggle(view, "sockets", "x11")) == "tab-socket"
        assert _pane_of(_toggle(view, "devices", "dri")) == "tab-device"
        assert _pane_of(_toggle(view, "features", "devel")) == "tab-allow"
        assert _pane_of(_fs_select(view, "home")) == "tab-filesystem"
        assert _pane_of(view.query_one("#card-perm-persistent")) == "tab-filesystem"
        assert _pane_of(view.query_one("#card-perm-system-bus")) == "tab-bus"
        for card in ("#card-perm-effective", "#card-perm-portals", "#card-perm-environment"):
            assert _pane_of(view.query_one(card)) == "tab-overview"


async def test_the_open_tab_survives_an_add_and_the_next_app(make_app):
    app = make_app()
    async with app.run_test(size=(160, 60)) as pilot:
        view = await wait_built(app, pilot, "apps")
        await _open(view, pilot, "tab-filesystem")
        view.query_one("#input-fs-new", Input).value = "~/Games"
        await press_button(app, pilot, "#btn-fs-add")
        assert _open_tab(view) == "tab-filesystem"
        await press_button(app, pilot, "#btn-app-discard")
        await _choose(view, pilot, "user/com.example.Notes")
        await wait_built(app, pilot, "apps")
        assert _open_tab(view) == "tab-filesystem"


async def test_brackets_step_the_tabs_and_wrap(make_app):
    app = make_app()
    async with app.run_test(size=(160, 60)) as pilot:
        view = await wait_built(app, pilot, "apps")
        view.query_one("#btn-app-reset").focus()
        await pilot.press("]")
        assert _open_tab(view) == "tab-share"
        await pilot.press("[", "[")
        assert _open_tab(view) == "tab-bus"


def _table(view) -> list[tuple[str, ...]]:
    table = view.query_one("#table-perm-effective", DataTable)
    return [tuple(str(c) for c in table.get_row_at(i)) for i in range(table.row_count)]


async def test_the_overview_table_reads_what_is_in_effect_and_follows_the_draft(make_app, user_overrides):
    # devices=all is what Firefox ships with: the override wins as the source
    # but nothing was added. devel is new.
    (user_overrides / "org.mozilla.firefox").write_text("[Context]\nsockets=!pcsc;\ndevices=all;\nfeatures=devel;\n")
    app = make_app()
    async with app.run_test(size=(160, 60)) as pilot:
        view = await wait_built(app, pilot, "apps")
        rows = _table(view)
        assert ("", "All devices (webcam, etc.)", "Devices", "user override") in rows
        assert [r for r in rows if r[0] == "+"] == [
            ("+", "Development syscalls (ptrace, etc.)", "Features", "user override")
        ]
        assert ("", "Network", "Share", "app") in rows
        assert [r for r in rows if r[0] == "−"] == [("−", "Smart cards", "Sockets", "—")]
        _toggle(view, "shared", "network").press()  # grant: no difference in effect
        _toggle(view, "shared", "network").press()  # revoke
        await pilot.pause()
        rows = _table(view)
        assert ("", "Network", "Share", "app") not in rows
        assert ("−", "Network", "Share", "—") in rows
        assert view.query_one("#table-perm-effective", DataTable).cursor_type == "none"


# -- portals -------------------------------------------------------------------


def _portal(view, key) -> Select:
    form = view.query_one(PermissionForm)
    widget_id = next(i for i, row in form._rows.items() if row.kind == "portal" and row.value == key)
    return view.query_one(f"#{widget_id}", Select)


async def test_portal_answers_are_read_from_the_permission_store(make_app):
    app = make_app()
    async with app.run_test(size=(160, 60)) as pilot:
        view = await wait_built(app, pilot, "apps")
        assert ["permission-show", "org.mozilla.firefox"] in [c[1:] for c in app.flatpak.calls]
        assert _portal(view, "notification").value == "allow"
        assert _portal(view, "background").value == "deny"
        assert _portal(view, "location").value == "allow"
        assert _portal(view, "camera").value == "kept"
        assert _portal(view, "screenshot").value == "default"  # the Notes row is not Firefox's
        assert [k for k in ("notification", "background", "location", "camera", "screenshot")
                if _portal(view, k).parent.has_class("-changed")] == ["notification", "background", "location", "camera"]


async def test_save_writes_only_the_portals_that_changed(make_app, user_overrides):
    app = make_app()
    async with app.run_test(size=(160, 60)) as pilot:
        view = await wait_built(app, pilot, "apps")
        _portal(view, "background").value = "ask"
        _portal(view, "notification").value = "default"
        _portal(view, "location").value = "deny"
        await pilot.pause()
        assert str(view.query_one("#btn-app-save", Button).label) == "Save (3 changes)"
        await press_button(app, pilot, "#btn-app-save")
        await wait_built(app, pilot, "apps")
        written = [c[1:] for c in app.flatpak.calls if c[1].startswith("permission-") and c[1] != "permission-show"]
        assert written == [
            ["permission-set", "background", "background", "org.mozilla.firefox", "ask"],
            ["permission-remove", "notifications", "notification", "org.mozilla.firefox"],
            ["permission-set", "location", "location", "org.mozilla.firefox", "NONE", "0"],
        ]
        assert not (user_overrides / "org.mozilla.firefox").exists()


async def test_a_portal_that_fails_to_save_is_named(make_app):
    from fake_flatpak import refused

    app = make_app(responses={"permission-set": refused("no session bus")})
    async with app.run_test(size=(160, 60)) as pilot:
        view = await wait_built(app, pilot, "apps")
        _portal(view, "realtime").value = "deny"
        await pilot.pause()
        await press_button(app, pilot, "#btn-app-save")
        await pilot.pause()
        messages = [n.message for n in app._notifications]
        assert "Portal not saved: Run with realtime priority: no session bus" in messages


async def test_an_unreadable_permission_store_is_a_reason_not_a_form(make_app):
    from fake_flatpak import refused

    app = make_app(responses={"permission-show org.mozilla.firefox": refused("no session bus")})
    async with app.run_test(size=(160, 60)) as pilot:
        view = await wait_built(app, pilot, "apps")
        card = view.query_one("#card-perm-portals")
        assert not card.query(Select)
        assert any("no session bus" in str(label.render()) for label in card.query(Label))


async def test_the_overview_table_fits_the_form(make_app):
    from flatpaks.ui.widgets.permission_form import PermissionForm as Form

    app = make_app()
    async with app.run_test(size=(120, 50)) as pilot:
        view = await wait_built(app, pilot, "apps")
        await pilot.pause()
        table = view.query_one("#table-perm-effective", DataTable)
        widths = [c.width for c in table.columns.values()]
        assert sum(widths) + 2 * len(widths) <= table.size.width
        assert view.query_one(Form)._overview_columns(200)[1] == ("Permission", 200 - 25 - 8 - 2)


async def test_discard_puts_the_portal_answers_back(make_app):
    app = make_app()
    async with app.run_test(size=(160, 60)) as pilot:
        view = await wait_built(app, pilot, "apps")
        _portal(view, "background").value = "ask"
        await pilot.pause()
        await press_button(app, pilot, "#btn-app-discard")
        await pilot.pause()
        assert _portal(view, "background").value == "deny"
        assert view.query_one(PermissionForm).portal_changes == {}


async def test_the_table_widens_with_the_terminal(make_app):
    app = make_app()
    async with app.run_test(size=(120, 50)) as pilot:
        view = await wait_built(app, pilot, "apps")
        await pilot.pause()
        table = view.query_one("#table-perm-effective", DataTable)
        narrow = list(table.columns.values())[1].width
        await pilot.resize_terminal(170, 50)
        for _ in range(3):
            await pilot.pause()
        assert list(table.columns.values())[1].width > narrow



async def test_a_ribbon_pill_opens_its_section_and_lights_up(make_app):
    app = make_app()
    async with app.run_test(size=(160, 60)) as pilot:
        view = await wait_built(app, pilot, "apps")
        await press_button(app, pilot, "#ptab-apps--tab-device")
        await pilot.pause()
        assert _open_tab(view) == "tab-device"
        assert await _lit(app, pilot, "Device") == ["Overview", "Share", "Socket", "Device*", "Allow", "Filesystem", "Bus"]
        await pilot.press("]")  # the key lights the pill too
        assert "Allow*" in await _lit(app, pilot, "Allow")
        assert not app.query_one("#tabs-global").display


async def test_the_lit_pill_follows_a_rebuild_onto_the_remembered_tab(make_app):
    app = make_app()
    async with app.run_test(size=(160, 60)) as pilot:
        view = await wait_built(app, pilot, "apps")
        await _open(view, pilot, "tab-bus")
        await _choose(view, pilot, "user/com.example.Notes")
        await wait_built(app, pilot, "apps")
        await pilot.pause()
        assert _open_tab(view) == "tab-bus" and (await _lit(app, pilot, "Bus"))[-1] == "Bus*"


async def test_all_seven_pills_fit_the_ribbon_at_120_columns_and_no_crumb(make_app):
    app = make_app()
    async with app.run_test(size=(120, 50)) as pilot:
        await wait_built(app, pilot, "apps")
        strip = app.query_one("#ribbon-tabs").region
        last = list(app.query("#tabs-apps Button"))[-1].region
        assert last.right <= strip.right
        assert app.query_one("#ribbon-breadcrumb").has_class("no-crumb")


# -- surfaces and buttons ----------------------------------------------------


async def test_each_toggle_tab_puts_its_rows_on_a_card_and_there_is_no_legend(make_app):
    from flatpaks.ui.widgets.status_card import StatusCard

    app = make_app()
    async with app.run_test(size=(160, 60)) as pilot:
        view = await wait_built(app, pilot, "apps")
        form = view.query_one(PermissionForm)
        for widget_id, row in form._rows.items():
            if row.kind != "toggle":
                continue
            cards = [a for a in view.query_one(f"#{widget_id}").ancestors if isinstance(a, StatusCard)]
            assert cards and cards[0].id == f"card-perm-{row.key}"
        assert view.query_one("#card-perm-features", StatusCard).title == "Features"
        assert not view.query("#perm-legend")


async def test_numbered_buttons_are_one_row_on_every_page(make_app):
    from flatpaks.ui.widgets.keybind_button import KeybindButton

    app = make_app()
    async with app.run_test(size=(120, 50)) as pilot:
        for page in ("apps", "global", "upgrades"):
            app.action_nav(page)
            view = await wait_built(app, pilot, page)
            buttons = list(view.query(KeybindButton))
            assert buttons, page
            assert {b.region.height for b in buttons} == {1}, page
            if page == "apps":
                # Save, Discard and Reset share one row at 120 columns.
                assert len({b.region.y for b in buttons}) == 1


async def test_save_and_reset_keep_their_labels_when_hovered_or_focused(make_app, user_overrides):
    (user_overrides / "org.mozilla.firefox").write_text("[Context]\nshared=network;\n")
    app = make_app()
    async with app.run_test(size=(160, 60)) as pilot:
        app.action_nav("apps")
        view = await wait_built(app, pilot, "apps")
        _toggle(view, "sockets", "x11").press()
        await pilot.pause()
        for button_id in ("#btn-app-save", "#btn-app-reset"):
            button = view.query_one(button_id, Button)
            assert not button.disabled
            await pilot.hover(button_id)
            await pilot.pause()
            assert button.is_mouse_over
            assert button.styles.border_top[0] in ("", "none") and button.content_region.height == 1
            await pilot.hover("#list-apps")
            button.focus()
            await pilot.pause()
            assert button.has_focus
            assert button.styles.border_top[0] in ("", "none") and button.content_region.height == 1


async def test_a_pressed_pill_stays_lit_after_the_press_flash(make_app):
    """`Button.press()` flashes `-active` and takes it off on a timer.

    The ribbon's own light must not be that class, or it goes dark once the
    flash ends, and the lit pill refuses `action_press`.
    """
    app = make_app()
    async with app.run_test(size=(160, 60)) as pilot:
        await wait_built(app, pilot, "apps")
        pill = app.query_one("#ptab-apps--tab-share", Button)
        pill.press()
        await pilot.pause(pill.active_effect_duration + 0.2)
        assert await _lit(app, pilot, "Share") == ["Overview", "Share*", "Socket", "Device", "Allow", "Filesystem", "Bus"]



# -- the list: wrapping, groups, filter ------------------------------------------


def test_a_wrapped_name_indents_its_continuation_and_keeps_its_mark_last():
    assert wrap_name("ONLYOFFICE Desktop Editors ✎") == "ONLYOFFICE Desktop\n  Editors ✎"
    assert wrap_name("Firefox") == "Firefox"
    for line in wrap_name("GNU Image Manipulation Program ✎").splitlines():
        assert len(line) <= LIST_WIDTH - 5


async def test_an_installation_with_no_apps_draws_no_heading(make_app):
    from fake_flatpak import LIST_KEY, fixture

    system_only = "\n".join(line for line in fixture("list.tsv").splitlines() if "\tsystem\t" in line)
    app = make_app(responses={LIST_KEY: system_only})
    async with app.run_test(size=(160, 60)) as pilot:
        view = await wait_built(app, pilot, "apps")
        prompts = _prompts(view)
        assert prompts[0] == "System (1)" and not any(p.startswith("User") for p in prompts)
        assert None not in view.query_one(AppList).options


async def test_the_filter_narrows_keeps_the_cursor_and_escape_clears_it(make_app):
    app = make_app()
    async with app.run_test(size=(160, 60)) as pilot:
        view = await wait_built(app, pilot, "apps")
        apps = view.query_one(AppList)
        await pilot.press("slash")
        assert view.query_one("#input-app-filter", Input).has_focus
        await pilot.press("f", "i", "r")
        await pilot.pause()
        assert apps.keys() == ["user/org.mozilla.firefox"]
        assert apps.highlighted_key() == "user/org.mozilla.firefox"
        view.query_one("#input-app-filter", Input).value = "GIMP"  # by app id, any case
        await pilot.pause()
        assert apps.keys() == ["system/org.gimp.GIMP"] and _prompts(view)[0] == "System (1)"
        assert apps.highlighted_key() == "system/org.gimp.GIMP"
        view.query_one("#input-app-filter", Input).value = ""
        await pilot.pause()
        apps.move_to("user/com.example.Notes")
        view.query_one("#input-app-filter", Input).value = "o"  # still matches, and is not first
        await pilot.pause()
        assert apps.keys()[0] != "user/com.example.Notes"
        assert apps.highlighted_key() == "user/com.example.Notes"
        view.query_one("#input-app-filter", Input).value = "notes"
        await pilot.pause()
        assert len(apps.keys()) == 1
        view.query_one("#input-app-filter", Input).focus()
        await pilot.press("enter")  # Enter hands the cursor to the list
        assert apps.has_focus
        view.query_one("#input-app-filter", Input).focus()
        await pilot.press("escape")
        await pilot.pause()
        assert view.query_one("#input-app-filter", Input).value == ""
        assert len(apps.keys()) == 3 and apps.has_focus


async def test_the_filter_survives_choosing_an_app(make_app):
    app = make_app()
    async with app.run_test(size=(160, 60)) as pilot:
        view = await wait_built(app, pilot, "apps")
        view.query_one("#input-app-filter", Input).value = "notes"
        await pilot.pause()
        await _choose(view, pilot, "user/com.example.Notes")
        await wait_built(app, pilot, "apps")
        assert view.query_one("#input-app-filter", Input).value == "notes"
        assert view.query_one(AppList).keys() == ["user/com.example.Notes"]


# -- unsaved edits ---------------------------------------------------------------


async def _draft(view, pilot):
    _toggle(view, "sockets", "x11").press()
    await pilot.pause()
    assert view.unsaved() == 1


async def test_refresh_asks_before_dropping_a_draft(make_app):
    app = make_app()
    async with app.run_test(size=(160, 60)) as pilot:
        view = await wait_built(app, pilot, "apps")
        await _draft(view, pilot)
        await pilot.press("r")
        await pilot.pause()
        await answer_dialog(app, pilot, "#btn-dialog-no")
        assert view.unsaved() == 1
        await pilot.press("r")
        await pilot.pause()
        await answer_dialog(app, pilot, "#btn-dialog-yes")
        await wait_built(app, pilot, "apps")
        assert view.unsaved() == 0


async def test_quit_asks_before_dropping_a_draft(make_app):
    app = make_app()
    async with app.run_test(size=(160, 60)) as pilot:
        view = await wait_built(app, pilot, "apps")
        await _draft(view, pilot)
        await pilot.press("q")
        await pilot.pause()
        assert app.screen.query("#btn-dialog-no")
        await answer_dialog(app, pilot, "#btn-dialog-no")
        assert app.is_running and view.unsaved() == 1


async def test_leaving_the_page_and_coming_back_keeps_the_draft(make_app):
    app = make_app()
    async with app.run_test(size=(160, 60)) as pilot:
        view = await wait_built(app, pilot, "apps")
        await _draft(view, pilot)
        app.action_nav("upgrades")
        await wait_built(app, pilot, "upgrades")
        app.action_nav("apps")
        await pilot.pause()
        assert view.unsaved() == 1


async def test_a_jump_from_the_overview_asks_and_keeping_puts_the_app_back(make_app):
    app = make_app()
    async with app.run_test(size=(160, 60)) as pilot:
        view = await wait_built(app, pilot, "apps")
        await _draft(view, pilot)
        app.select_app("system/org.gimp.GIMP")
        await pilot.pause()
        await answer_dialog(app, pilot, "#btn-dialog-no")
        assert app.selected_app == "user/org.mozilla.firefox" and view.unsaved() == 1
        app.select_app("system/org.gimp.GIMP")
        await pilot.pause()
        await answer_dialog(app, pilot, "#btn-dialog-yes")
        await wait_built(app, pilot, "apps")
        assert card_titles(view)[0] == "GNU Image Manipulation Program" and view.unsaved() == 0
        app.select_app("user/org.mozilla.firefox")  # and Firefox's draft really went
        await wait_built(app, pilot, "apps")
        assert card_titles(view)[0] == "Firefox" and view.unsaved() == 0


async def test_a_toggle_hint_names_only_a_layer_other_than_the_app(make_app, user_overrides):
    (user_overrides / "global").write_text("[Context]\ndevices=dri;\n")
    app = make_app()
    async with app.run_test(size=(120, 50)) as pilot:
        view = await wait_built(app, pilot, "apps")
        dri, x11 = _toggle(view, "devices", "dri"), _toggle(view, "sockets", "x11")
        assert str(dri.parent.children[2].render()) == "on from user global"
        assert str(x11.parent.children[2].render()) == ""
        assert str(x11.parent.children[1].tooltip) == "sockets=x11 · on from app"
        await _open(view, pilot, "tab-device")
        hint = dri.parent.children[2]
        assert hint.region.width >= len("on from user global")
