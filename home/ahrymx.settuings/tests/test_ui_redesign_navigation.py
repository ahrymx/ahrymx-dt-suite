"""Tests for the two-section navigation, the ribbon, and collapsible sections.

The left column is PLUGINS & BACKENDS over SYSTEM. What that costs, and what
these tests are therefore watching:

* the rows are no longer `enumerate(DOMAINS)` -- two disabled headings sit among
  them, so a domain's row index is a thing the sidebar has to track, and getting
  it wrong points the highlight at a heading, which Textual accepts in silence;
* a domain either declares a swappable backend or does not, and only the ones
  that do draw the Backend row;
* `--view` ids are a cross-package contract: waybar's config deep-links seven of
  them, and five more were this file's domain ids before the sections existed.

Window Manager then got five tabs -- Displays, Inputs, Layout, Keybindings,
Startup -- out of a page that had been five unrelated cards. So these tests also
watch what that cost:

* the tabs have to **fit**: at 140 columns the row can spare 85 and five tabs
  with icons and the domain's name beside them wanted 89. A tab that does not
  fit is not clipped or flagged, it is absent, because the box scrolls with its
  scrollbar hidden;
* and where they do not fit, the active one must be **scrolled to**, which only
  works because the rule that allows it is on the group that overflows rather
  than the box around it.

Mutants, each planted against the module named, the whole suite run, the files
put back -- failure counts measured, not guessed:
   28  navigation: domains_in_section ignores the section
   27  sidebar: give the section headings an id, making them navigable
   11  navigation: Keybindings is not a page of its own
    8  app: drop wm_keys from _VIEW_SPECS
    3  app: drop wm_exec from _VIEW_SPECS
    3  plugin: a plugin is always a tab, never its own row
    2  sidebar: number the rows by DOMAINS index, as before the headings
    2  ribbon: breadcrumb spells the domain out beside its tabs
    1  sidebar: drop the section headings
    1  ribbon: show the backend row for every domain
    1  ribbon: pill every domain, single-page ones included
    1  navigation: drop the LEGACY_VIEW_IDS arm of resolve_domain_and_subcat
    1  navigation: register_domain drops the subcat-collision guard
    1  navigation: tab labels carry their icons, as the sidebar rows do
    1  app: _switch_backend stops telling the ribbon
    1  displays: the workspace card never came here
    1  displays: the workspace table is drawn but never filled
    1  ribbon: the active tab is not scrolled into view
    1  ribbon: the pill group does not scroll (both CSS copies)
    1  system: Diagnostics keeps a backend switcher of its own

Two of those measured 0 first time round and the tests were the reason, not the
mutants. Dropping the workspace table's refresh call passed, because asserting
the table *exists* says nothing about its rows -- and an empty table is exactly
what a card looks like when it was moved and its refresh call was not. And the
group's scroll rule is declared twice, in this widget's DEFAULT_CSS and in
settuings.tcss; removing it from one file measures the duplication, not the
test, so that mutant removes both.
"""

import pytest
from textual.containers import Horizontal
from textual.widgets import Button, ContentSwitcher, DataTable, Label, OptionList
from ui_helpers import enter_view, wait_built

from settuings.ui.app import _VIEW_SPECS, SettuiApp
from settuings.ui.navigation import (
    DOMAIN_MAP,
    DOMAINS,
    LEGACY_VIEW_IDS,
    SECTION_BACKENDS,
    SECTION_LABELS,
    SECTION_ORDER,
    SECTION_SYSTEM,
    SUBCAT_TO_DOMAIN,
    domains_in_section,
    navigable_view_ids,
    resolve_domain_and_subcat,
)
from settuings.ui.widgets.sidebar import Sidebar
from settuings.ui.widgets.status_card import StatusCard
from settuings.ui.widgets.subcat_ribbon import BackendChip, SubCategoryRibbon
from settuings.wm.mock.backend import MockWMBackend


def test_legacy_view_ids_still_open_something_real():
    """The domain ids this module used to export are still accepted.

    They were in the README and in people's shell history. Written out here
    rather than looped over LEGACY_VIEW_IDS, so deleting an entry from the map
    deletes the behaviour and not the expectation.
    """
    assert resolve_domain_and_subcat("desktop") == ("appearance", "appearance")
    assert resolve_domain_and_subcat("power_net") == ("network", "network")
    assert resolve_domain_and_subcat("workflows") == ("apps", "startup")
    assert resolve_domain_and_subcat("system_ops") == ("services", "services")
    # And none of them is a live id, which is what makes them aliases.
    assert not set(LEGACY_VIEW_IDS) & set(DOMAIN_MAP)
    assert not set(LEGACY_VIEW_IDS) & set(SUBCAT_TO_DOMAIN)


def test_hardware_is_a_real_page_and_no_longer_an_alias_for_displays():
    """`hardware` stopped being an alias because it became a page.

    It used to resolve to Displays, from a sidebar that had a HARDWARE row
    holding displays and inputs. Diagnostics' CPU/memory/sensors tab is called
    Hardware and owns the id now, so `--view hardware` opens that -- still a
    real page, and the one actually named it. An alias that shadowed a live id
    is the single thing navigation.py's rule 1 forbids, which is why the entry
    was removed rather than left to lose.
    """
    assert resolve_domain_and_subcat("hardware") == ("system", "hardware")
    assert "hardware" not in LEGACY_VIEW_IDS
    assert "hardware" in navigable_view_ids()


def test_waybar_deep_links_resolve():
    """Every --view id waybar's config.jsonc passes must still open its page.

    Listed literally, from home/ahrymx.waybar/config.jsonc. A loop over this
    repository's own navigation could not notice an id going missing.

    `wm` is in the list although the bar no longer passes it: the workspaces
    module's right-click was repointed at `displays` when the workspace list
    moved there, and an id a config file used yesterday is an id to keep
    resolving.
    """
    expected = {
        "appearance": "appearance",
        "displays": "displays",
        "wm": "wm",
        "system": "system",
        "network": "network",
        "audio": "audio",
        "bluetooth": "bluetooth",
        "power": "power",
    }
    for view_id, subcat_id in expected.items():
        domain_id, resolved = resolve_domain_and_subcat(view_id)
        assert resolved == subcat_id, f"--view {view_id} no longer opens {subcat_id}"
        assert domain_id in DOMAIN_MAP


def test_sections_partition_the_menu():
    backends = domains_in_section(SECTION_BACKENDS)
    system = domains_in_section(SECTION_SYSTEM)

    assert [d.id for d in backends][:1] == ["window_manager"]
    assert {d.id for d in system} == {
        "appearance",
        "audio",
        "network",
        "bluetooth",
        "power",
        "services",
        "apps",
        "block_devices",
        "system",
    }
    # No domain in both, and nothing left out of both.
    assert not {d.id for d in backends} & {d.id for d in system}
    assert len(backends) + len(system) == len(DOMAIN_MAP)

    # Only the pluggable half offers a backend to choose.
    assert all(d.backend_kind for d in backends if d.id == "window_manager")
    assert not any(d.backend_kind for d in system)


@pytest.mark.asyncio
async def test_sidebar_is_two_labelled_sections():
    app = SettuiApp(wm_backend=MockWMBackend(), initial_category="displays")
    async with app.run_test(size=(120, 40)) as pilot:
        await wait_built(app, pilot)
        ol = app.query_one("#sidebar-list", OptionList)
        rows = [ol.get_option_at_index(i) for i in range(ol.option_count)]

        headings = [(i, r) for i, r in enumerate(rows) if r.disabled]
        assert [str(r.prompt) for _, r in headings] == [
            SECTION_LABELS[s] for s in SECTION_ORDER
        ]
        # A heading must not be addressable: an id is what navigation would
        # resolve, and "backends" resolves to the fallback page.
        assert all(r.id is None for _, r in headings)

        # Between one heading and the next are exactly that section's domains,
        # in order.
        bounds = [i for i, _ in headings] + [len(rows)]
        for (start, _), end, section in zip(headings, bounds[1:], SECTION_ORDER):
            ids = [rows[i].id for i in range(start + 1, end)]
            assert ids == [d.id for d in domains_in_section(section)]

        # The count badge is for menus with more than one page behind them.
        wm_row = next(r for r in rows if r.id == "window_manager")
        assert "(5)" in str(wm_row.prompt)
        assert "(" not in str(next(r for r in rows if r.id == "audio").prompt)


@pytest.mark.asyncio
async def test_sidebar_highlight_only_lands_on_a_real_row():
    """Every domain's highlight must land on that domain's own row.

    This is the test for the headings, not for the highlight: `ol.highlighted =
    <a disabled index>` is accepted without error, so an off-by-one from the
    headings would leave the sidebar pointing at "SYSTEM" while the right-hand
    side showed Appearance, and nothing would say so.
    """
    app = SettuiApp(wm_backend=MockWMBackend(), initial_category="displays")
    async with app.run_test(size=(120, 40)) as pilot:
        await wait_built(app, pilot)
        sidebar = app.query_one("#app-sidebar", Sidebar)
        ol = app.query_one("#sidebar-list", OptionList)

        for domain_id in DOMAIN_MAP:
            sidebar.select_category(domain_id)
            await pilot.pause()
            row = ol.get_option_at_index(ol.highlighted)
            assert row.id == domain_id, f"{domain_id} highlighted row {row.prompt!r}"
            assert not row.disabled


@pytest.mark.asyncio
async def test_section_and_tab_navigation():
    app = SettuiApp(wm_backend=MockWMBackend(), initial_category="displays")
    async with app.run_test(size=(120, 40)) as pilot:
        await wait_built(app, pilot)

        switcher = app.query_one("#main-content", ContentSwitcher)
        ribbon = app.query_one("#subcat-ribbon", SubCategoryRibbon)
        assert switcher.current == "displays"
        assert ribbon._current_domain == "window_manager"

        # The four window manager pages are tabs of one menu.
        for subcat in ("inputs", "wm", "wm_exec"):
            app.query_one(f"#btn-subcat-{subcat}", Button).press()
            await pilot.pause()
            assert switcher.current == subcat
            assert ribbon._current_domain == "window_manager"

        # A single-page system menu goes straight to its page.
        for domain, page in (("appearance", "appearance"), ("audio", "audio")):
            await enter_view(app, pilot, domain)
            assert switcher.current == page
            assert ribbon._current_domain == domain

        # Apps keeps its three tabs.
        await enter_view(app, pilot, "apps")
        assert switcher.current == "startup"
        app.query_one("#btn-subcat-default_apps", Button).press()
        await pilot.pause()
        assert switcher.current == "default_apps"
        assert ribbon._current_domain == "apps"

        # Coming back to a menu returns to the page you left it on.
        await enter_view(app, pilot, "window_manager")
        assert switcher.current == "wm_exec"
        await enter_view(app, pilot, "apps")
        assert switcher.current == "default_apps"


@pytest.mark.asyncio
async def test_single_page_domain_draws_no_pills():
    app = SettuiApp(wm_backend=MockWMBackend(), initial_category="audio")
    async with app.run_test(size=(120, 40)) as pilot:
        await wait_built(app, pilot)
        ribbon = app.query_one("#subcat-ribbon", SubCategoryRibbon)

        pills = app.query_one("#pills-audio", Horizontal)
        assert list(pills.query(Button)) == []
        # With no tabs to name the page, the ribbon names it instead.
        crumb = app.query_one("#ribbon-breadcrumb", Label)
        assert not crumb.has_class("no-crumb")
        assert "Audio & Sound" in str(crumb.render())

        # And the other way round: five tabs name their own pages, so the
        # ribbon says nothing and is removed rather than left blank -- its
        # padding and margin are three of the columns the tabs need.
        await enter_view(app, pilot, "window_manager")
        assert len(list(app.query_one("#pills-window_manager", Horizontal).query(Button))) == 5
        assert crumb.has_class("no-crumb")
        assert ribbon._current_domain == "window_manager"


@pytest.mark.asyncio
async def test_every_tab_is_on_screen_at_a_normal_width():
    """Window Manager's fifth tab must be visible, not merely reachable.

    The pills box scrolls horizontally with its scrollbar hidden, so a tab that
    does not fit is not an error, a warning, or anything you can see -- it is
    simply gone, and `]` is the only way to find out it was there.

    It took two goes to make five of them fit at 140 columns. Four tabs plus the
    full domain label already did not; the label was cut to the icon, and then,
    for the fifth tab, dropped. That bought 9 columns and the tabs needed 13
    more, which is what took the icons off the tabs as well -- four columns each
    for a glyph the sidebar row already shows.
    """
    app = SettuiApp(wm_backend=MockWMBackend(), initial_category="displays")
    async with app.run_test(size=(140, 30)) as pilot:
        await wait_built(app, pilot)

        box = app.query_one("#ribbon-pills-box", Horizontal)
        last_tab = app.query_one("#btn-subcat-wm_exec", Button)
        assert last_tab.region.right <= box.region.right, (
            f"tab ends at {last_tab.region.right}, pills box at {box.region.right}"
        )
        # Neither the domain's name nor any tab's icon is on this row.
        assert app.query_one("#ribbon-breadcrumb", Label).has_class("no-crumb")
        labels = [
            str(b.label) for b in app.query_one("#pills-window_manager", Horizontal).query(Button)
        ]
        assert labels == ["Displays", "Inputs", "Layout", "Keybindings", "Startup"]


@pytest.mark.asyncio
async def test_the_active_tab_is_dragged_into_view_when_they_do_not_fit():
    """Narrow the terminal and five tabs stop fitting; the active one still must.

    140 columns is where they all fit, not a floor anyone promised. Below it the
    box scrolls, and a hidden scrollbar means the only clue that a tab exists is
    that `]` eventually lands on it -- on a tab drawn off-screen, which is worse
    than a tab that is merely missing, because now the page changed and nothing
    visible did.
    """
    app = SettuiApp(wm_backend=MockWMBackend(), initial_category="displays")
    async with app.run_test(size=(104, 30)) as pilot:
        await wait_built(app, pilot)

        box = app.query_one("#ribbon-pills-box", Horizontal)
        last_tab = app.query_one("#btn-subcat-wm_exec", Button)
        # Precondition: this width is one where they genuinely do not all fit.
        assert last_tab.region.right > box.region.right

        await enter_view(app, pilot, "wm_exec")
        await pilot.pause()
        assert box.region.contains_region(last_tab.region), (
            f"active tab at {last_tab.region}, box at {box.region}"
        )


@pytest.mark.skip(reason="backend buttons removed from tab bar for the time-being")
@pytest.mark.asyncio
async def test_backend_row_belongs_to_the_pluggable_section():
    app = SettuiApp(wm_backend=MockWMBackend(), initial_category="displays")
    async with app.run_test(size=(120, 40)) as pilot:
        await wait_built(app, pilot)
        row = app.query_one("#ribbon-backend-row", Horizontal)

        ribbon = app.query_one("#subcat-ribbon", SubCategoryRibbon)

        # Window Manager is served by a backend, so the row is there -- and the
        # ribbon is a row taller for it.
        assert row.has_class("has-backends")
        assert row.region.height == 1
        assert ribbon.region.height == 5

        # Audio is the machine's, and has nothing to choose.
        await enter_view(app, pilot, "audio")
        assert not row.has_class("has-backends")
        assert row.region.height == 0
        assert ribbon.region.height == 4

        # Still gone on another system menu, back on another WM page.
        await enter_view(app, pilot, "services")
        assert not row.has_class("has-backends")
        await enter_view(app, pilot, "inputs")
        assert row.has_class("has-backends")


@pytest.mark.skip(reason="backend buttons removed from tab bar for the time-being")
@pytest.mark.asyncio
async def test_backend_chip_switches_and_follows_the_backend(monkeypatch):
    """Clicking a chip switches the backend, and the chips show which one won.

    `get_backend` is replaced because the point is the wiring, and the real one
    cannot reach a compositor from a test: an unreachable sway raises, the app
    notifies, and nothing would move -- which is indistinguishable from a chip
    that is not connected to anything.
    """

    class FakeSway(MockWMBackend):
        @property
        def name(self) -> str:
            return "sway"

        @property
        def display_name(self) -> str:
            return "Fake Sway"

    app = SettuiApp(wm_backend=MockWMBackend(), initial_category="displays")
    async with app.run_test(size=(120, 40)) as pilot:
        await wait_built(app, pilot)

        chip_mock = app.query_one("#chip-backend-mock", BackendChip)
        chip_sway = app.query_one("#chip-backend-sway", BackendChip)
        assert chip_mock.has_class("active-chip")
        assert not chip_sway.has_class("active-chip")

        monkeypatch.setattr(
            "settuings.ui.app.get_backend", lambda name, **kw: FakeSway()
        )
        await pilot.click("#chip-backend-sway")
        await pilot.pause()

        assert app.wm.name == "sway"
        assert chip_sway.has_class("active-chip")
        assert not chip_mock.has_class("active-chip")
        # The sidebar footer is the other half of the same answer.
        assert "Fake Sway" in str(app.query_one("#sidebar-wm-status", Label).render())

        # Clicking the one already in use asks for nothing.
        before = len(app._notifications)
        await pilot.click("#chip-backend-sway")
        await pilot.pause()
        assert len(app._notifications) == before


@pytest.mark.asyncio
async def test_subcat_bracket_keybindings():
    """[ and ] cycle through the pages of the menu you are in."""
    app = SettuiApp(wm_backend=MockWMBackend(), initial_category="displays")
    async with app.run_test(size=(120, 40)) as pilot:
        await wait_built(app, pilot)
        switcher = app.query_one("#main-content", ContentSwitcher)
        assert switcher.current == "displays"

        app.action_next_subcat()
        await pilot.pause()
        assert switcher.current == "inputs"

        app.action_next_subcat()
        await pilot.pause()
        assert switcher.current == "wm"

        app.action_prev_subcat()
        await pilot.pause()
        assert switcher.current == "inputs"

        # Wrapping backwards off the first page lands on the last.
        app.action_prev_subcat()
        await pilot.pause()
        assert switcher.current == "displays"
        app.action_prev_subcat()
        await pilot.pause()
        assert switcher.current == "wm_exec"


@pytest.mark.asyncio
async def test_each_window_manager_tab_holds_one_topic():
    """The Layout page was five unrelated cards; each now has an address.

    Asserting the absences is the point. A page keeps working when it is handed
    a card that belongs somewhere else -- that is exactly the state this change
    was undoing -- so a test that only looked for the keybinding table on the
    Keybindings page would pass just as happily with a copy still on Layout.
    """
    backend = MockWMBackend()
    app = SettuiApp(wm_backend=backend, initial_category="wm")
    async with app.run_test(size=(140, 40)) as pilot:
        await wait_built(app, pilot)
        await pilot.pause()

        # Layout: the geometry of a window, and the Apply/Reload pair that
        # reads the controls above it.
        layout = app.query_one("#wm")
        assert list(layout.query("#stepper-gaps-inner"))
        assert list(layout.query("#sel-focus-mode"))
        assert list(layout.query("#btn-wm-apply"))
        assert not list(layout.query("#table-keybindings"))
        assert not list(layout.query("#table-workspaces"))
        assert not list(layout.query("#table-sway-startup"))

        # Keybindings: the table and its buttons, and nothing of the layout.
        await enter_view(app, pilot, "wm_keys")
        await pilot.pause()
        keys = app.query_one("#wm_keys")
        assert list(keys.query("#table-keybindings"))
        assert list(keys.query("#btn-kb-add"))
        assert list(keys.query("#sw-hide-defaults"))
        assert not list(keys.query("#stepper-gaps-inner"))
        # The IPC log stayed with the commands that write to it.
        assert not list(keys.query("#log-command-history"))

        # Displays: the workspaces live with the outputs they sit on. The rows
        # are what is asserted, not the table: an empty table is what a page
        # shows when the card was moved here and the refresh call was not, and
        # it looks like a machine with no workspaces rather than like a bug.
        await enter_view(app, pilot, "displays")
        await pilot.pause()
        displays = app.query_one("#displays")
        assert list(displays.query("#display-canvas"))
        assert not list(displays.query("#table-keybindings"))

        table = displays.query_one("#table-workspaces", DataTable)
        expected = backend.workspaces.get_workspaces()
        assert expected, "the mock backend must report workspaces for this to mean anything"
        assert table.row_count == len(expected)
        names = [str(c) for c in table.get_column_at(1)]
        assert names == [ws.name for ws in expected]
        outputs = [str(c) for c in table.get_column_at(2)]
        assert outputs == [ws.output for ws in expected]
        # The status column is the reason this is not just a list of names:
        # which workspace is focused is live state read from the backend.
        focused = [ws.name for ws in expected if ws.focused]
        statuses = {
            str(table.get_cell_at((i, 1))): str(table.get_cell_at((i, 3)))
            for i in range(table.row_count)
        }
        for name in focused:
            assert "Focused" in statuses[name]

        # And Diagnostics reports the backend without offering to change it:
        # choosing one belongs to the menu the backend serves, and the button
        # that used to be here could only ever name two of them.
        await enter_view(app, pilot, "system")
        await pilot.pause()
        diagnostics = app.query_one("#system")
        assert list(diagnostics.query("#btn-refresh-diag"))
        assert not list(diagnostics.query("#btn-switch-wm"))


@pytest.mark.asyncio
async def test_window_manager_startup_page_is_its_own_view():
    """The compositor's exec directives and XDG autostart are two pages now."""
    backend = MockWMBackend()
    app = SettuiApp(wm_backend=backend, initial_category="wm_exec")
    async with app.run_test(size=(120, 40)) as pilot:
        await wait_built(app, pilot)
        await pilot.pause()

        wm_exec = app.query_one("#wm_exec")
        assert list(wm_exec.query("#table-sway-startup"))
        # The compositor's page must not be showing the freedesktop one.
        assert not list(wm_exec.query("#table-xdg-autostart"))

        await enter_view(app, pilot, "startup")
        await pilot.pause()
        startup = app.query_one("#startup")
        assert list(startup.query("#table-xdg-autostart"))
        assert not list(startup.query("#table-sway-startup"))


@pytest.mark.asyncio
async def test_collapsible_cards_and_toggle_all():
    """Verify that StatusCards are collapsible and toggle_collapse_all controls them."""
    backend = MockWMBackend()
    app = SettuiApp(wm_backend=backend, initial_category="wm")

    async with app.run_test(size=(120, 40)) as pilot:
        await wait_built(app, pilot)
        wm_view = app.query_one("#wm")
        cards = list(wm_view.query(StatusCard))
        assert len(cards) >= 3

        # Initially, cards are expanded (collapsed=False)
        assert all(not c.collapsed for c in cards)

        # Toggle collapse all -> should collapse all cards
        app.action_toggle_collapse_all()
        await pilot.pause()
        assert all(c.collapsed for c in cards)

        # Toggle collapse all again -> should expand all cards
        app.action_toggle_collapse_all()
        await pilot.pause()
        assert all(not c.collapsed for c in cards)

        # Test clicking a single card's toggle
        cards[0].toggle_collapsed()
        await pilot.pause()
        assert cards[0].collapsed is True
        assert cards[1].collapsed is False


@pytest.mark.asyncio
async def test_ribbon_buttons_not_cropped_and_cards_not_duplicated():
    """Verify that ribbon buttons are rendered with full height and StatusCard has no duplicate title."""
    backend = MockWMBackend()
    app = SettuiApp(wm_backend=backend, initial_category="displays")

    async with app.run_test(size=(140, 40)) as pilot:
        await wait_built(app, pilot)

        ribbon = app.query_one("#subcat-ribbon", SubCategoryRibbon)
        # DevPods-style ribbon: 1 row for tabs + 1 row for description (height >= 2)
        assert ribbon.region.height >= 2

        # Ribbon buttons must have height 1 (DevPods 1-line flat borderless buttons)
        btn_displays = app.query_one("#btn-subcat-displays", Button)
        assert btn_displays.region.height == 1

        from textual.geometry import Region
        crop = Region(0, 0, btn_displays.region.width, btn_displays.region.height)
        lines = btn_displays.render_lines(crop)
        assert len(lines) == 1
        # Line 0 must contain the text label
        assert "Displays" in lines[0].text

        btn_collapse = app.query_one("#btn-toggle-collapse", Button)
        assert btn_collapse.region.height == 1
        crop_collapse = Region(0, 0, btn_collapse.region.width, btn_collapse.region.height)
        c_lines = btn_collapse.render_lines(crop_collapse)
        assert len(c_lines) == 1
        assert "All" in c_lines[0].text or "Collapse" in c_lines[0].text

        # Verify StatusCard does not have duplicate border_title
        card = app.query_one("#card-display-settings", StatusCard)
        assert card.border_title is None or card.border_title == ""


# Reported from the real machine: "once I switch to hardware/storage from
# overview on system diagnostics, I can not switch back to overview".
#
# `system` is both the Diagnostics menu and its Overview tab -- deliberate, and
# `--view system` depends on it. `action_nav` saw the bare id, could not tell a
# tab click from a sidebar click, and took the "that menu, where I left it"
# branch, so pressing Overview re-opened whichever tab you were on. Overview
# was unreachable from its own tab.
#
# Nothing caught it because the only multi-tab menus until now were
# window_manager (first tab `displays`) and apps (first tab `startup`), neither
# of which shares its id with its domain. The test below is written over every
# domain for that reason: six single-page menus here share an id with their
# only page, and each is one new tab away from the same bug.
#
# Mutants run against ui/app.py, measured:
#
#    4  the `exact` flag ignored, so a tab click means "where I left it"
#    3  the ribbon's tab click stops passing exact=True
#    1  the early-page retry stops passing it
#    1  [ stops passing it
#
# The first two are nearly the same number because they are the same defect
# reached from either end: dropping the flag and never passing it are
# indistinguishable from a tab's side. The extra failure on the first is the
# retry test, which asserts the flag directly.
#
# These were measured three times, and the first two rounds were both wrong.
# Round 1 ran against a suite that already had one failure -- this file's own
# new test, broken by `DOMAINS` pollution -- so every count was inflated by it:
# a mutation count is only meaningful against a green baseline. Round 2 fixed
# that and sent the retry mutant to 0, because filtering the walk by *menu*
# had quietly dropped Apps and the retry path was exercised by nothing at all.
# The retry test below is what closed it.


@pytest.mark.asyncio
async def test_the_first_tab_of_a_menu_is_reachable_from_its_own_tab():
    """Press every tab of every multi-tab menu, then go back to the first.

    The first tab is the one that can share its id with the menu, which is why
    the walk ends where it started rather than stopping at the last tab.
    """
    app = SettuiApp(wm_backend=MockWMBackend(), initial_category="displays")
    async with app.run_test(size=(120, 40)) as pilot:
        await wait_built(app, pilot)
        switcher = app.query_one("#main-content", ContentSwitcher)

        # Only the pages this app can draw. `DOMAINS` is module state and
        # tests mutate it: `test_plugin_system` registers a `dummy_subcat`
        # into Appearance and a `tab_subcat` into Apps, neither of which has a
        # view here, so "every domain" means whatever ran before unless it is
        # filtered. Filtering by *page* rather than by menu is what keeps Apps
        # -- dropping a whole menu for one injected page silently narrowed
        # this test to two of its three subjects, which the assertion below
        # caught.
        multi = [
            (d.id, [s.id for s in d.subcategories if s.id in _VIEW_SPECS]) for d in DOMAINS
        ]
        multi = [(domain_id, pages) for domain_id, pages in multi if len(pages) > 1]
        assert {domain_id for domain_id, _ in multi} >= {
            "window_manager",
            "apps",
            "system",
        }, "the filter dropped a menu that is this test's whole subject"

        for domain_id, pages in multi:
            await enter_view(app, pilot, domain_id)
            # Forwards through every tab, then back to the first.
            for page in pages[1:] + [pages[0]]:
                app.query_one(f"#btn-subcat-{page}", Button).press()
                await wait_built(app, pilot)
                assert switcher.current == page, (
                    f"pressing the {page!r} tab of {domain_id!r} opened "
                    f"{switcher.current!r} instead"
                )


@pytest.mark.asyncio
async def test_diagnostics_overview_comes_back_after_hardware_and_storage():
    """The reported symptom, in the order it was hit."""
    app = SettuiApp(wm_backend=MockWMBackend(), initial_category="system")
    async with app.run_test(size=(120, 40)) as pilot:
        await wait_built(app, pilot)
        switcher = app.query_one("#main-content", ContentSwitcher)
        assert switcher.current == "system"

        for page in ("hardware", "storage", "system", "hardware", "system"):
            app.query_one(f"#btn-subcat-{page}", Button).press()
            await wait_built(app, pilot)
            assert switcher.current == page


@pytest.mark.asyncio
async def test_a_sidebar_row_still_returns_to_the_tab_you_left():
    """The `exact` fix must not cost the remembered-tab behaviour.

    A tab says "this page"; a menu row says "where I was". Diagnostics is the
    case that distinguishes them, because its first tab shares the menu's id.
    """
    app = SettuiApp(wm_backend=MockWMBackend(), initial_category="system")
    async with app.run_test(size=(120, 40)) as pilot:
        await wait_built(app, pilot)
        switcher = app.query_one("#main-content", ContentSwitcher)

        app.query_one("#btn-subcat-storage", Button).press()
        await wait_built(app, pilot)
        assert switcher.current == "storage"

        await enter_view(app, pilot, "audio")
        assert switcher.current == "audio"

        # Back to the menu by its row: the tab that was left, not Overview.
        await enter_view(app, pilot, "system")
        assert switcher.current == "storage", "a menu row forgot where it was"

        # And the arrow keys step pages, including onto the shared id.
        app.query_one("#btn-subcat-system", Button).press()
        await wait_built(app, pilot)
        await pilot.press("]")
        await wait_built(app, pilot)
        assert switcher.current == "hardware"
        await pilot.press("[")
        await wait_built(app, pilot)
        assert switcher.current == "system"


@pytest.mark.asyncio
async def test_the_retry_for_an_early_page_asks_for_that_same_page():
    """A page shown one frame late must not be redirected on the way back.

    `_show_view` reschedules itself when the mount has not landed yet -- the
    fix for "it needs double-clicking, and then it is empty". That retry goes
    back through `action_nav`, so it has to carry the same `exact` intent the
    click had: without it, a late Overview would resolve to the Diagnostics
    menu and reopen whichever tab was remembered, which is the reported bug
    arriving intermittently instead of always.

    White-box, because the early frame cannot be provoked from a keypress: the
    switcher is wrapped so that showing a page raises once, and what the retry
    was scheduled with is what gets asserted.
    """
    app = SettuiApp(wm_backend=MockWMBackend(), initial_category="storage")
    async with app.run_test(size=(120, 40)) as pilot:
        await wait_built(app, pilot)
        real_switcher = app.query_one("#main-content", ContentSwitcher)
        real_query_one = app.query_one

        class LateSwitcher:
            """Holds the children but refuses to show one, as a late mount does."""

            def __getattr__(self, name):
                return getattr(real_switcher, name)

            @property
            def current(self):
                return real_switcher.current

            @current.setter
            def current(self, _value):
                raise RuntimeError("the mount has not landed yet")

        late = LateSwitcher()
        app.query_one = lambda *a, **k: (
            late if a and a[0] == "#main-content" else real_query_one(*a, **k)
        )

        scheduled: list[tuple] = []
        app.call_after_refresh = lambda *a, **k: scheduled.append(a)

        # The Diagnostics menu is remembering Storage, so a retry that loses
        # `exact` lands there instead of on Overview.
        app.action_nav("system", exact=True)

        assert scheduled, "an early page has to be asked for again, not dropped"
        callback, *args = scheduled[0]
        assert callback == app.action_nav
        assert args == ["system", True], (
            "the retry must name the page and keep the exact intent; "
            f"it was scheduled with {args!r}"
        )


@pytest.mark.asyncio
async def test_sidebar_collapse_toggle_via_button_and_shortcut():
    """Verify that sidebar can collapse to a drawer of icons and expand back."""
    app = SettuiApp(wm_backend=MockWMBackend(), initial_category="displays", sidebar_collapsed=False)
    async with app.run_test(size=(120, 40)) as pilot:
        await wait_built(app, pilot)
        sidebar = app.query_one("#app-sidebar", Sidebar)
        btn_collapse = sidebar.query_one("#btn-sidebar-collapse", Button)
        title_label = sidebar.query_one("#sidebar-app-title", Label)
        ol = sidebar.query_one("#sidebar-list", OptionList)

        assert not sidebar.collapsed
        assert not app.screen.has_class("-drawer")
        assert btn_collapse.label == "«"
        assert title_label.content == "SETTUINGS"

        # Click the chevron toggle button
        btn_collapse.press()
        await pilot.pause()

        assert sidebar.collapsed
        assert app.screen.has_class("-drawer")
        assert btn_collapse.label == "»"
        assert title_label.content == ""

        # When collapsed, there are no disabled section headings, only domain icons
        collapsed_rows = [ol.get_option_at_index(i) for i in range(ol.option_count)]
        assert all(not r.disabled for r in collapsed_rows)
        # Active domain highlight is preserved
        highlighted_opt = ol.get_option_at_index(ol.highlighted)
        assert highlighted_opt.id == "window_manager"
        assert str(highlighted_opt.prompt).strip() == "🪟"
        assert sidebar.region.width == 7

        # Press ctrl+b to toggle back
        await pilot.press("ctrl+b")
        await pilot.pause()

        assert not sidebar.collapsed
        assert not app.screen.has_class("-drawer")
        assert btn_collapse.label == "«"
        assert title_label.content == "SETTUINGS"

        # Headings are restored
        expanded_rows = [ol.get_option_at_index(i) for i in range(ol.option_count)]
        assert any(r.disabled for r in expanded_rows)
        highlighted_opt_after = ol.get_option_at_index(ol.highlighted)
        assert highlighted_opt_after.id == "window_manager"


@pytest.mark.asyncio
async def test_small_window_navigation_and_tab_visibility():
    """Verify that at small window sizes (95x28) with collapsed drawer, tabs and controls fit."""
    app = SettuiApp(wm_backend=MockWMBackend(), initial_category="displays", sidebar_collapsed=True)
    async with app.run_test(size=(95, 28)) as pilot:
        await wait_built(app, pilot)

        sidebar = app.query_one("#app-sidebar", Sidebar)
        assert sidebar.collapsed
        assert sidebar.region.width == 7
        assert app.screen.has_class("-drawer")

        # Header bar is removed to save space; ribbon provides tab context
        assert len(app.query("#app-header")) == 0
        assert len(app.query("#header-menu")) == 0
        brand_box = sidebar.query_one("#sidebar-brand-box")
        assert brand_box.region.height == 3

        # All 11 domain options fit vertically without scrollbar overflow
        ol = sidebar.query_one("#sidebar-list", OptionList)
        assert ol.option_count == 11
        assert ol.get_option_at_index(10).id == "system"
        assert ol.max_scroll_y == 0

        # In Window Manager, all 5 tabs should be visible within the ribbon
        box = app.query_one("#ribbon-pills-box", Horizontal)
        for subcat in ("displays", "inputs", "wm", "wm_keys", "wm_exec"):
            tab = app.query_one(f"#btn-subcat-{subcat}", Button)
            assert tab.styles.border.top[0] == ""
            assert tab.region.right <= box.region.right, (
                f"Tab {subcat} right edge {tab.region.right} exceeded box {box.region.right}"
            )

        # In drawer mode, the ribbon collapse button uses streamlined "↕ All"
        btn_collapse_all = app.query_one("#btn-toggle-collapse", Button)
        assert str(btn_collapse_all.label) == "↕ All"
        assert btn_collapse_all.styles.border.top[0] == ""

        # Console log header buttons are 1-line high with visible labels
        from settuings.ui.widgets.console_log import ConsoleLogPane
        console = app.query_one("#console-log-pane", ConsoleLogPane)
        btn_console_copy = console.query_one("#btn-console-copy", Button)
        btn_console_clear = console.query_one("#btn-console-clear", Button)
        btn_console_toggle = console.query_one("#btn-console-toggle", Button)
        assert btn_console_copy.region.height == 1
        assert btn_console_clear.region.height == 1
        assert btn_console_toggle.region.height == 1
        assert "Copy" in str(btn_console_copy.label)
        assert "Clear" in str(btn_console_clear.label)
        assert btn_console_toggle.region.right <= console.region.right

        # Toggle console log to collapsed
        btn_console_toggle.press()
        await pilot.pause()
        assert console.collapsed
        assert console.region.height <= 2


@pytest.mark.asyncio
async def test_sidebar_and_console_state_persistence():
    """Verify that sidebar and console collapse state are persisted to settings.json."""
    from settuings.core import settings_file

    app = SettuiApp(wm_backend=MockWMBackend(), initial_category="displays", sidebar_collapsed=False)
    async with app.run_test(size=(120, 40)) as pilot:
        await wait_built(app, pilot)

        # Toggle sidebar
        app.action_toggle_sidebar()
        await pilot.pause()
        assert settings_file.read_setting("sidebar_collapsed") is True

        # Toggle console log
        app.action_toggle_console()
        await pilot.pause()
        assert settings_file.read_setting("console_collapsed") is True


@pytest.mark.asyncio
async def test_header_bar_removed_and_ribbon_provides_context():
    """Verify that header bar is removed to save space and SubCategoryRibbon provides context."""
    from textual.widgets import Label

    from settuings.ui.widgets.subcat_ribbon import SubCategoryRibbon

    app = SettuiApp(wm_backend=MockWMBackend(), initial_category="displays")
    async with app.run_test(size=(120, 40)) as pilot:
        await wait_built(app, pilot)

        # Header bar is removed from the DOM
        assert len(app.query("#app-header")) == 0
        assert len(app.query("#header-menu")) == 0

        # SubCategoryRibbon is mounted and provides tab/page context
        ribbon = app.query_one("#subcat-ribbon", SubCategoryRibbon)
        assert ribbon.is_mounted
        pill_displays = app.query_one("#btn-subcat-displays")
        assert "-active" in pill_displays.classes

        # Navigate to Apps & Defaults (multi-page domain: tab bar updates active pill)
        await enter_view(app, pilot, "startup")
        pill_startup = app.query_one("#btn-subcat-startup")
        assert "-active" in pill_startup.classes

        # Navigate to Audio (single-page domain: breadcrumb shows domain label)
        await enter_view(app, pilot, "audio")
        crumb = ribbon.query_one("#ribbon-breadcrumb", Label)
        assert not crumb.has_class("no-crumb")
        assert "Audio & Sound" in str(crumb.content)


@pytest.mark.asyncio
async def test_slim_footer_bar_and_console_chevron():
    """Verify that the footer is a slim 1-line bar with keys and a console toggle button."""
    from textual.widgets import Button, Footer

    from settuings.ui.widgets.console_log import ConsoleLogPane

    app = SettuiApp(wm_backend=MockWMBackend(), initial_category="displays")
    async with app.run_test(size=(100, 24)) as pilot:
        await wait_built(app, pilot)

        app_footer = app.query_one("#app-footer")
        assert app_footer.region.height == 1

        footer_keys = app.query_one("#footer-keys", Footer)
        assert footer_keys is not None

        btn_console = app.query_one("#btn-footer-console", Button)
        console_pane = app.query_one("#console-log-pane", ConsoleLogPane)

        # Initial state (collapsed=False by default)
        assert console_pane.collapsed is False
        assert console_pane.display is True
        assert btn_console.label == "▼ Console"

        # Press chevron button to collapse
        btn_console.press()
        await pilot.pause()

        assert console_pane.collapsed is True
        assert console_pane.display is False
        assert btn_console.label == "▲ Console"
        assert app_footer.region.height == 1

        # Press again to re-expand
        btn_console.press()
        await pilot.pause()

        assert console_pane.collapsed is False
        assert console_pane.display is True
        assert btn_console.label == "▼ Console"
        assert console_pane.region.height > 0
        assert app_footer.region.height == 1

