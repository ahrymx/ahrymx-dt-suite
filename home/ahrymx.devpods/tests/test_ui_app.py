"""The application shell: chrome, navigation, and the seams the pages hang on.

Four contracts, each of which has a failure mode that a passing import does not
catch:

* **The stylesheet parses.** `layout: wrap` is a CUSTOM layout registered by
  `devpods/ui/layouts.py`, imported for its side effect. Without that import the
  stylesheet does not parse and the app does not start at all -- which is how
  this was found, and why `test_the_app_opens_at_all` is the first test here.
* **Every menu row leads to a page that exists, and every page is reachable.**
  `navigation.DOMAINS` draws the menu and `app._VIEW_SPECS` builds the pages; a
  row in one and not the other is a click that does nothing, which is the one
  failure `navigation.py` can cause.
* **Nothing is built until it is needed.** Constructing the app builds no
  service and imports no page. The `_LazyService` descriptor is the test seam
  that follows from that, and `app.engine = CannedPodman()` before `run_test`
  is how every UI test here puts a podman in place.
* **Startup says nothing.** A notification on open means a page failed to
  build, and in a terminal a toast on every launch trains you to ignore them.

Mutants planted one at a time, the suite run, the file restored, the count
recorded. **Every row was re-measured in Phase 3** against a baseline of
**431 passing, 0 failing** -- the suite less `test_installer.py`, which no
mutant in a Python file can reach. The stylesheet row was added in Phase 4 and
measured against 475; none of the rows above it is killed by the test that
raised the baseline, which reads two files off the disk and never opens the
app.

    app.py: both `layouts` side-effect imports removed               178 failures
    app.py: `launch` dropped from _VIEW_SPECS                         42
    navigation.py: the Reclaim row's id is not the one app.py has      22
    app.py: _update_engine_label never called                          2
    app.py: select_env does not tell the mounted views                 2
    app.py: the Images menu has no number key                          2
    app.py: two number keys open the same menu                         2
    app.py: _show_view returns True when the mount failed              1
    app.py: _step_subcat steps without wrapping                        1
    navigation.py: resolve_domain_and_subcat raises on an unknown id   1
    app.py: select_env does not write the settings file                1
    app.py: toggle_collapse_all notifies nothing when no cards         1
    subcat_ribbon.py: the active pill is not marked                    1
    subcat_ribbon.py: the ribbon loses its description                 1
    subcat_ribbon.py: a menu's pills are not grouped by menu           1
    devpods.tcss: the rebuild log pane has no rule                     1
    app.py: action_nav ignores `exact`                                 0
    app.py: either `layouts` import removed, alone                     0

The two large counts are both "the app does not start". Without `layout: wrap`
registered the stylesheet fails to parse and `App.CSS_PATH` raises before the
first frame; without `launch` in `_VIEW_SPECS` there is no page to open and
every test that enters one fails. Neither is subtle, and both are the kind of
thing a refactor removes as an unused import.

Twenty-two for one renamed id is the third: `navigation.py` and `_VIEW_SPECS`
are two tables that have to agree on the same string, and a page whose menu row
says `reclaim-gone` while the app registers `reclaim` is a row you can click
and nothing happens. The count is the whole of `test_ui_reclaim.py` plus the
navigation tests here, which is the argument for `check.sh` asserting the two
tables name the same pages rather than trusting a reader to notice.

The missing row is the one that mattered most. `SubCategoryRibbon` used to
remove its pills and mount new ones on every navigation, which hangs the test
harness rather than failing an assertion -- see
`test_the_ribbon_marks_the_page_without_rebuilding_its_pills`, which asserts
widget identity for that reason. It is not in the table because it is not a
mutant: it was the behaviour, and planting it back costs four
`WaitForScreenTimeout`s and two minutes a run.

**Two zeros are on record rather than repaired.**

* **Either `layouts` import removed, alone.** The layout has to be registered
  once, and two modules import it for that side effect -- `ui/app.py` and
  `ui/views/base.py`. Removing one leaves the other doing the job, so the
  mutant is unobservable by construction. Removing **both** is the first row of
  the table, at 178: the registration is tested, the redundancy is not, and the
  comment on each import is what keeps the second one from being tidied away.
* **`action_nav` ignoring `exact`.** Re-measured in Phase 2 and still zero,
  which corrects what this entry said in Phase 1: the flag is not about
  multi-page domains. `exact` is read only on the branch
  `not exact and category_id in DOMAIN_MAP`, so it changes an answer only when
  a **domain id** arrives from a caller that means the page -- and that is the
  same string twice, which navigation rule 2 permits and no domain spends. Page
  ids take the other branch whatever `exact` says, which is why three pages in
  one menu did not make the mutant observable. It will bite the first time a
  domain is registered sharing its id with its own first page; until then the
  zero is a fact about the menu, not about the test.

**One zero was repaired by a second menu existing.** `a menu's pills are not
grouped by menu` measured zero through Phase 2 and is in the table at 1 now.
`update_active` sets the `active` class on the group belonging to the menu you
are in and the stylesheet draws only that one, so a mutant that activates every
group changed nothing while `Environments` was the only menu with pills: every
assertion about *which* menu's pills are showing had one candidate. Phase 3
registers `images` with three pages of its own, and
`test_only_the_menu_you_are_in_shows_its_pills` is the assertion that became
possible to write. It is the clearest case in this package for the rule that a
zero is written down rather than deleted: the test was not wrong, the vault was
too small, and the row was waiting for a page that had not been built yet.
"""

from __future__ import annotations

import re
from pathlib import Path

import pytest
from fake_podman import CannedPodman
from textual.widgets import Button, ContentSwitcher, Label
from ui_helpers import enter_view, wait_built

from devpods import ui as ui_package
from devpods.core.settings import read_settings
from devpods.ui import navigation
from devpods.ui.app import _SERVICE_SPECS, _VIEW_SPECS, DevpodsApp
from devpods.ui.views.base import DevpodsView
from devpods.ui.widgets.sidebar import Sidebar
from devpods.ui.widgets.status_card import StatusCard
from devpods.ui.widgets.subcat_ribbon import SubCategoryRibbon

SIZE = (140, 45)


def an_app(root, **kwargs) -> DevpodsApp:
    app = DevpodsApp(root=root, **kwargs)
    # Before run_test, so the page that reads it is built against the fake.
    app.engine = CannedPodman(images_built=())
    return app


# -- the shell ---------------------------------------------------------------


async def test_the_app_opens_at_all(root):
    # If `devpods/ui/layouts.py` is not imported the stylesheet fails to parse
    # with `layout: wrap` invalid, and this is where that is caught: the error
    # arrives from inside run_test, not from importing anything.
    app = an_app(root)
    async with app.run_test(size=SIZE) as pilot:
        await wait_built(app, pilot)
        assert app.title == "devpods"
        assert app.query_one("#main-content", ContentSwitcher).current == "launch"


async def test_the_subtitle_says_which_root_is_being_read(root):
    app = an_app(root)
    async with app.run_test(size=SIZE) as pilot:
        await wait_built(app, pilot)
        assert app.sub_title == str(root)


async def test_startup_emits_no_notifications(root):
    # A toast on open means a page failed to build. In a terminal, one on every
    # launch trains you to ignore all of them.
    app = an_app(root)
    async with app.run_test(size=SIZE) as pilot:
        await wait_built(app, pilot)
        await pilot.pause()
        assert len(app._notifications) == 0, [n.message for n in app._notifications]


async def test_the_sidebar_footer_reports_the_engine(root):
    # The one piece of chrome that is a reading of the machine, asked for after
    # the first paint rather than during compose.
    app = an_app(root)
    app.engine = CannedPodman(version="5.4.1")
    async with app.run_test(size=SIZE) as pilot:
        await wait_built(app, pilot)
        await pilot.pause()
        sidebar = app.query_one("#app-sidebar", Sidebar)
        label = sidebar.query_one("#sidebar-engine-label")
        assert "5.4.1" in str(label.render())


async def test_the_sidebar_footer_says_when_podman_is_missing(root):
    app = an_app(root)
    app.engine = CannedPodman(available=False)
    async with app.run_test(size=SIZE) as pilot:
        await wait_built(app, pilot)
        await pilot.pause()
        label = app.query_one("#app-sidebar", Sidebar).query_one("#sidebar-engine-label")
        assert "not found" in str(label.render())


# -- the menu and the pages behind it ----------------------------------------


def test_every_menu_row_leads_to_a_page_that_exists():
    # The rule navigation.py states and this is the enforcement of: pages are
    # added to the menu as they are implemented, never in advance.
    missing = [page for page in navigation.navigable_view_ids() if page not in _VIEW_SPECS]
    assert missing == [], f"menu rows with no page behind them: {missing}"


def test_every_page_is_reachable_from_the_menu():
    orphans = [page for page in _VIEW_SPECS if page not in navigation.navigable_view_ids()]
    assert orphans == [], f"pages nothing can navigate to: {orphans}"


def test_every_page_declares_services_the_app_actually_has():
    for page, (_module, _klass, dependencies) in _VIEW_SPECS.items():
        for name in dependencies:
            assert name in _SERVICE_SPECS or name == "root", f"{page} wants {name!r}"


def test_every_log_pane_the_views_mount_is_styled():
    """`StreamLog` is one widget per page, and its id is the whole of its look.

    One rule in the stylesheet names every log id, because three declarations
    is how three mountings of one widget come to look different. The cost of
    that choice is this test: a fourth call site with a fresh id gets a
    `RichLog` with no height, which Textual sizes to its content -- a card that
    grows line by line through a `podman build` until it has pushed the rest of
    the page off the bottom. Nothing raises and no query fails, so the only
    reader who would catch it is one who had the stylesheet open.
    """
    ui_dir = Path(ui_package.__file__).parent
    mounted = sorted(
        {
            found
            for path in (ui_dir / "views").glob("*.py")
            for found in re.findall(r'log_id="([^"]+)"', path.read_text())
        }
    )
    # Without this the test passes by finding nothing, which is what it would
    # do if `log_id=` were ever renamed or passed positionally.
    assert len(mounted) >= 2, f"this test has stopped finding log panes: {mounted}"

    stylesheet = (ui_dir / "styles" / "devpods.tcss").read_text()
    unstyled = [
        name
        for name in mounted
        # Not a plain substring test: `#log-build` is a prefix of a longer id
        # that would answer for it, and a rule for the wrong widget is not a
        # rule for this one.
        if not re.search(rf"#{re.escape(name)}(?![A-Za-z0-9_-])", stylesheet)
    ]
    assert unstyled == [], f"log panes with no rule in the stylesheet: {unstyled}"


async def test_every_page_opens(root):
    app = an_app(root)
    async with app.run_test(size=SIZE) as pilot:
        await wait_built(app, pilot)
        switcher = app.query_one("#main-content", ContentSwitcher)
        for page in navigation.navigable_view_ids():
            view = await enter_view(app, pilot, page)
            assert switcher.current == page
            assert view is not None and view.is_built


async def test_a_domain_opens_its_first_page(root):
    app = an_app(root)
    async with app.run_test(size=SIZE) as pilot:
        await wait_built(app, pilot)
        await enter_view(app, pilot, "environments")
        assert app.query_one("#main-content", ContentSwitcher).current == "launch"


async def test_an_unknown_id_opens_the_app_rather_than_failing_it(root):
    # A stale `last_env`-style setting, or a binding for a page that has since
    # been renamed. The menu must still come up.
    app = DevpodsApp(root=root, initial_category="no-such-page")
    app.engine = CannedPodman(images_built=())
    async with app.run_test(size=SIZE) as pilot:
        await wait_built(app, pilot)
        assert app.query_one("#main-content", ContentSwitcher).current == "launch"


def test_there_is_one_number_key_per_menu_row_in_order():
    """The bindings and the sidebar are two lists that have to agree.

    A number key is bound per row "in the order they are drawn", which is a
    claim about two files. Without this, registering a menu row and forgetting
    its binding is a key that silently does nothing -- and binding one for a row
    that does not exist yet is worse, because `resolve_domain_and_subcat` falls
    back to the first page of the first domain, so the key looks like a misfire
    rather than an unimplemented menu.
    """
    bound = [
        binding.action
        for binding in DevpodsApp.BINDINGS
        if str(binding.key).isdigit()
    ]
    assert bound == [f"nav('{domain.id}')" for domain in navigation.DOMAINS]


async def test_each_number_key_navigates_to_its_own_menu(root):
    app = an_app(root)
    async with app.run_test(size=SIZE) as pilot:
        await wait_built(app, pilot)
        switcher = app.query_one("#main-content", ContentSwitcher)
        for index, domain in enumerate(navigation.DOMAINS, start=1):
            await pilot.press(str(index))
            await wait_built(app, pilot)
            assert switcher.current == domain.subcategories[0].id


async def test_stepping_tabs_wraps_within_the_domain(root):
    # Stepping stays inside the menu you are in and comes back round: `]` off
    # the last page lands on the first, `[` off the first lands on the last.
    # Both directions are asserted because a modulo that works forwards and
    # goes negative backwards is the mistake this catches.
    pages = [page.id for page in navigation.DOMAIN_MAP["environments"].subcategories]
    app = an_app(root)
    async with app.run_test(size=SIZE) as pilot:
        await wait_built(app, pilot)
        switcher = app.query_one("#main-content", ContentSwitcher)
        for expected in pages[1:] + pages[:1]:
            app.action_next_subcat()
            await wait_built(app, pilot)
            assert switcher.current == expected
        app.action_prev_subcat()
        await wait_built(app, pilot)
        assert switcher.current == pages[-1]


async def test_the_ribbon_marks_the_page_without_rebuilding_its_pills(root):
    """The regression test for a hang, so it asserts object identity.

    The first version of `SubCategoryRibbon` removed its pills and mounted new
    ones on every navigation. That is dead code while a menu has one page and a
    defect the moment it has two: `Pilot._wait_for_screen` snapshots the widgets
    on screen, asks each to run a callback, and waits for all of them -- and a
    widget removed before it gets there never answers, so every navigation test
    in this file timed out at once with nothing on screen to explain it.

    `id()` is therefore the assertion. "The right pill is marked" passes just as
    well against a ribbon that rebuilt itself, which is the version that hangs.
    """
    app = an_app(root)
    async with app.run_test(size=SIZE) as pilot:
        await wait_built(app, pilot)
        ribbon = app.query_one("#subcat-ribbon", SubCategoryRibbon)
        # Every multi-page menu's pills, not just the one on screen: they are
        # all composed once, up front, and the others are hidden by a class.
        expected = {
            f"pill-{page.id}"
            for domain in navigation.DOMAINS
            if len(domain.subcategories) > 1
            for page in domain.subcategories
        }
        pills = {b.id: b for b in ribbon.query(".ribbon-pill").results(Button)}
        assert set(pills) == expected
        identities = {pill_id: id(button) for pill_id, button in pills.items()}

        for domain in navigation.DOMAINS:
            for page in domain.subcategories:
                await enter_view(app, pilot, page.id)
                now = {b.id: b for b in ribbon.query(".ribbon-pill").results(Button)}
                assert {k: id(v) for k, v in now.items()} == identities
                if f"pill-{page.id}" not in expected:
                    continue  # a one-page menu draws no pill to mark
                assert now[f"pill-{page.id}"].has_class("-active")
                assert [
                    pill_id for pill_id, button in now.items() if button.has_class("-active")
                ] == [f"pill-{page.id}"]


async def test_only_the_menu_you_are_in_shows_its_pills(root):
    """The pills of the other menus are composed and hidden, not mounted later.

    Two multi-page menus is what makes this observable: with one, every group
    could be marked active and the screen would look identical. The assertion
    is on the `active` class rather than on `display`, because the stylesheet is
    what hides a group -- `.pill-group { display: none }` -- and a test that
    read the computed style would be asserting Textual's CSS engine rather than
    this widget's one line of behaviour.
    """
    app = an_app(root)
    async with app.run_test(size=SIZE) as pilot:
        await wait_built(app, pilot)
        ribbon = app.query_one("#subcat-ribbon", SubCategoryRibbon)
        multi = [d for d in navigation.DOMAINS if len(d.subcategories) > 1]
        assert len(multi) > 1, "this test needs two multi-page menus to mean anything"

        for domain in multi:
            await enter_view(app, pilot, domain.subcategories[0].id)
            active = [
                group.id
                for group in ribbon.query(".pill-group").results()
                if group.has_class("active")
            ]
            assert active == [f"pills-{domain.id}"]


async def test_the_ribbon_says_what_the_page_is_for(root):
    # The description under the pills comes from the menu record, so a page
    # registered without one shows an empty strip rather than the wrong text.
    app = an_app(root)
    async with app.run_test(size=SIZE) as pilot:
        await wait_built(app, pilot)
        await enter_view(app, pilot, "mounts")
        description = app.query_one("#ribbon-description", Label)
        assert str(description.render()) == navigation.SUBCAT_MAP["mounts"].description


async def test_a_page_in_the_table_that_cannot_be_built_says_so(root, monkeypatch):
    # Named in _VIEW_SPECS and not loadable is a broken build, not a missing
    # page -- and the menu row for it is on screen, so clicking it has to do
    # something visible.
    app = an_app(root)
    async with app.run_test(size=SIZE) as pilot:
        await wait_built(app, pilot)
        monkeypatch.setitem(_VIEW_SPECS, "broken", ("no_such_module", "Nope", ()))
        assert app._show_view("broken") is False
        await pilot.pause()
        assert any("broken" in n.message for n in app._notifications)


# -- services ----------------------------------------------------------------


def test_constructing_the_app_builds_no_service(root):
    app = DevpodsApp(root=root)
    assert "__service_discovery" not in app.__dict__
    assert "__service_engine" not in app.__dict__


def test_a_service_is_built_once_and_kept(root):
    app = DevpodsApp(root=root)
    first = app.discovery
    assert app.discovery is first


def test_a_service_can_be_replaced_by_assignment(root):
    # The seam every UI test here uses.
    app = DevpodsApp(root=root)
    fake = CannedPodman()
    app.engine = fake
    assert app.engine is fake


def test_deleting_a_service_forgets_it(root):
    # How `discovery` is told the root it walked is no longer the root.
    app = DevpodsApp(root=root)
    first = app.discovery
    del app.discovery
    assert app.discovery is not first


def test_the_discovery_service_is_handed_the_app_s_root(root):
    app = DevpodsApp(root=root)
    assert app.discovery.root == root


# -- the shared selection ----------------------------------------------------


async def test_selecting_an_environment_is_remembered_across_sessions(root, isolated_settings):
    app = an_app(root)
    async with app.run_test(size=SIZE) as pilot:
        await wait_built(app, pilot)
        app.select_env("ENV-B")
        assert app.selected_env == "ENV-B"
    assert read_settings().last_env == "ENV-B"

    # A second app reads it back at construction, which is the whole of the
    # mechanism: the app seeds `selected_env` from the settings file and the
    # pages ask the app rather than the file. Not opened here -- two Textual
    # apps alive at once share one active-app context, and the second one's
    # mounts land in the first one's.
    assert an_app(root).selected_env == "ENV-B"


async def test_selecting_an_environment_tells_the_pages_that_are_mounted(root):
    # The Containerfile page behind you must not be left showing the previous
    # environment's recipe.
    app = an_app(root)
    told: list[str | None] = []
    async with app.run_test(size=SIZE) as pilot:
        view = await wait_built(app, pilot)
        monkey = type(view)
        original = monkey.env_changed
        monkey.env_changed = lambda self, name: told.append(name)
        try:
            app.select_env("ENV-B")
        finally:
            monkey.env_changed = original
    assert told == ["ENV-B"]


async def test_selecting_the_environment_already_selected_changes_nothing(root):
    app = an_app(root)
    async with app.run_test(size=SIZE) as pilot:
        await wait_built(app, pilot)
        app.select_env("env-a")
        told: list[str | None] = []
        app._tell_views = lambda hook, *args: told.append(hook)
        app.select_env("env-a")
        assert told == []


async def test_remembering_a_workspace_writes_it_down(root, isolated_settings):
    app = an_app(root)
    async with app.run_test(size=SIZE) as pilot:
        await wait_built(app, pilot)
        app.remember_workspace("my project")
    assert read_settings().last_workspace == "my project"


async def test_a_hook_that_raises_does_not_take_the_app_down(root):
    # _tell_views reaches whatever pages are mounted, and one of them failing
    # must not stop the others being told.
    app = an_app(root)
    async with app.run_test(size=SIZE) as pilot:
        view = await wait_built(app, pilot)
        monkey = type(view)
        original = monkey.env_changed
        monkey.env_changed = lambda self, name: (_ for _ in ()).throw(RuntimeError("x"))
        try:
            app.select_env("ENV-B")
        finally:
            monkey.env_changed = original
        assert app.selected_env == "ENV-B"


# -- the page-wide keys ------------------------------------------------------


async def test_refresh_reads_the_machine_again(root):
    app = an_app(root)
    async with app.run_test(size=SIZE) as pilot:
        view = await wait_built(app, pilot)
        assert view.is_built
        app.action_refresh_view()
        # Not built again until the next refresh: the frame goes out first and
        # podman is asked afterwards. That ordering is the point of the split.
        assert view.is_built is False
        await wait_built(app, pilot)
        assert view.is_built


async def test_toggling_sections_collapses_every_card_on_the_page(root):
    app = an_app(root)
    async with app.run_test(size=SIZE) as pilot:
        view = await wait_built(app, pilot)
        cards = list(view.query(StatusCard))
        assert cards, "the launch page should have drawn cards"
        app.action_toggle_collapse_all()
        assert all(card.collapsed for card in cards)
        app.action_toggle_collapse_all()
        assert not any(card.collapsed for card in cards)


async def test_toggling_sections_on_a_page_with_none_says_why_it_did_nothing(root):
    # The key is global, so silence would read as broken.
    app = an_app(root)
    async with app.run_test(size=SIZE) as pilot:
        view = await wait_built(app, pilot)
        await view.query(StatusCard).remove()
        await pilot.pause()
        app.action_toggle_collapse_all()
        await pilot.pause()
        assert any("no sections" in n.message for n in app._notifications)


# -- the theme ---------------------------------------------------------------


@pytest.mark.parametrize(
    ("variable", "expected"),
    [("gruvbox", "gruvbox"), ("", "tokyo-night")],
)
async def test_the_theme_comes_from_the_environment_then_the_default(
    root, monkeypatch, variable, expected
):
    if variable:
        monkeypatch.setenv("DEVPODS_THEME", variable)
    else:
        monkeypatch.delenv("DEVPODS_THEME", raising=False)
    app = an_app(root)
    assert app.theme == expected


async def test_the_pages_are_devpods_views(root):
    # `_tell_views` and `action_refresh_view` both find pages by type rather
    # than by id, so a page that is not one is a page nothing can reach.
    app = an_app(root)
    async with app.run_test(size=SIZE) as pilot:
        await wait_built(app, pilot)
        views = list(app.query(DevpodsView))
        assert views and all(isinstance(v, DevpodsView) for v in views)
