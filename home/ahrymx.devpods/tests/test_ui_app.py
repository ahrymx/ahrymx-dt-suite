"""The application shell: chrome, navigation, and the seams the pages hang on.

Five contracts, each of which has a failure mode that a passing import does not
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
* **The chrome says each thing once, and gets out of the way.** The root is the
  window's subtitle and nothing else; the page's name is the active tab and
  nothing else; the page and tab context is in the ribbon and the menu
  column's highlight; and that column collapses to a drawer of icons that is
  remembered across runs. Each of those is a row or a column given back to the
  page, and each has a way of coming back that nothing else would notice -- a
  heading re-added by the next view written by copying its neighbour, a
  `view_subtitle` that draws nothing and reads like a declaration, a second
  widget docked to an edge that already has one.
* **A card says one line.** Every hint and warning the interface draws is read
  out of the source and measured, because the explanation that grows is the one
  on a page nothing in the suite opens. The reasoning those lines used to carry
  is the README's job; a card has room for *what* and none for *why*.
* **A menu row is a three-line tile in both states.** The icon over its words,
  or the icon alone between two blank lines. Both the content and the height
  are asserted, and off the drawn list rather than off a prompt: a stylesheet
  can make an option taller without changing a character of its text.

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

**The drawer round's sixteen** were measured against **545** -- the suite less
`test_installer.py`, before the last row's test existed.

    sidebar.py: a drawer row keeps its full label                      3
    app.py: the toggle does not write the settings file                2
    sidebar.py: the chevron never flips                                1
    sidebar.py: the brand keeps its word in a drawer                   1
    sidebar.py: the drawer keeps its section headings                  1
    sidebar.py: the highlight is not put back after the relabel        1
    sidebar.py: set_collapsed announces its own state                  1
    sidebar.py: the drawer keeps the full engine label                 1
    sidebar.py: the root label is back in the footer                   1
    app.py: the sidebar is not handed the remembered state             1
    app.py: the drawer has no key                                      1
    devpods.tcss: the drawer is not narrow                             1
    devpods.tcss: the drawer keeps the engine card                     1
    base.py: the page heading block is back                            1
    mounts.py: a view_subtitle comes back                              1
    sidebar.py: the relabel is not refused                             1 (546)

**The last row measured zero first**, and it is the same zero
`ui_helpers.watch_highlights` was written for. Putting the highlight back after
the relabel lands on the domain the list was already on, so the guard at the
top of `Sidebar.on_option_list_option_highlighted` swallows the announcement
whether or not the refill was refused: every end state agrees with the mutant.
What does not agree is whether the handler is **entered** for a move nobody
made, so the repair counts arrivals --
`test_the_relabel_never_reaches_the_sidebars_own_handler` -- and that test is
why the row is measured against 546 rather than 545.

**The UX round's thirteen** were measured against **563**, the suite less
`test_installer.py`. The padding row measured zero first and was re-measured
against **566**; the last three rows were planted after it, against **568**.

    sidebar.py: a menu row is the icon beside its words                3
    sidebar.py: a drawer row is the bare icon                          3
    sidebar.py: the two states draw rows of different heights          3
    sidebar.py: a row with a page count gets a fourth line             2
    devpods.tcss: the menu rows are not centred                        1
    devpods.tcss: the header block has room for one row                1
    app.py: the header's menu row never changes                        1
    app.py: the header's two rows are two docks                        1
    app.py: the header's menu row opens empty                          1
    devpods.tcss: the option tiles are padded vertically               1 (566)
    devpods.tcss: the header keeps its wide padding in a drawer         2 (568)
    app.py: the header does not notice the drawer                       1 (568)
    app.py: a remembered drawer is not marked on open                   1 (568)
    registry.py: one log card ships without the copy button             1 (777)

**`the header's two rows are two docks`** is the round's one measured surprise,
and it is why that row is in the table rather than in a comment. Two widgets
docked to the same edge do not stack, they overlap: the first version of the
header put the menu `Label` on row zero and the header underneath it, with
every assertion about the label's own text still passing. What catches it is
where the two end up, which is what
`test_the_header_menu_is_a_second_row_and_not_an_overlay` asserts.

The last three are one thing: **both header rows are padded by the width of
the column beside them**, so the padding comes off with the column. A title
padded for a thirty-column menu sits visibly right of centre in exactly the
state the drawer exists for -- and the class that carries it goes on the
*screen*, because nothing in a stylesheet can see sideways from `#app-header`
to `Sidebar.-collapsed`. Being a remembered state, it also has the drawer's own
rule: handed over and drawn on open, never noticed on the first gesture.

**The zero was vertical padding on a tile.** It is honoured -- the rows were
all still there, one row lower -- so nothing about any prompt changed and the
tile quietly became four rows with its air in the wrong place. Repaired by
asserting the list's `virtual_size`, which is the tile rule measured where it
is drawn. The same probe found the trap that is NOT in the code: an option
taller than a list sized to its own content renders blank, on an auto-height
`OptionList`. This one is `1fr`, so it does not bite, and the first draft of
this file's comment said it did -- a claim that was true of a nine-line probe
and false of the widget it was written about.

The first table's two large counts are both "the app does not start". Without `layout: wrap`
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

**Round 3's one row** is the wording rule. Measured against **603**.

    launch.py: the root hint explains what an environment is again   2 failures

Both failures are in this file, and that is the point of there being two tests
for one rule: the limit catches the hint, and the scan's own non-vacuity check
catches it a second time because it asserts that this exact constant is among
what was read. A scan that silently stopped following module constants would
take the first test's teeth out without failing anything, and the hint that is
written once at the top of a view file is exactly the hint most likely to be
the long one.
"""

from __future__ import annotations

import ast
import re
from pathlib import Path

import pytest
from fake_podman import CannedPodman
from textual.widgets import Button, ContentSwitcher, Label, OptionList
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


def test_every_log_card_offers_to_copy_what_is_in_it():
    """A log is read on one page and pasted somewhere else, on all four of them.

    The sibling of the test above, and the same reasoning: the card is drawn by
    each page, so a page can quietly be the one without the button. Nothing
    fails -- the log is still there and still scrolls -- and the person finds
    out by reaching for a button that exists on the page they used last.
    """
    ui_dir = Path(ui_package.__file__).parent
    hosts = [
        path
        for path in sorted((ui_dir / "views").glob("*.py"))
        if "log_id=" in path.read_text()
    ]
    assert len(hosts) >= 2, f"this test has stopped finding log panes: {hosts}"

    missing = [
        path.name
        for path in hosts
        # Both halves: the button is what is seen, and the branch is what makes
        # it do anything. A button with no branch is silent when pressed.
        if "Copy log" not in path.read_text() or "self._log.copy()" not in path.read_text()
    ]
    assert missing == [], f"log cards with no working copy button: {missing}"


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


# -- the drawer --------------------------------------------------------------


def menu_labels(app) -> list[str]:
    """What each menu row reads as, in order. Row text, not ids."""
    option_list = app.query_one("#app-sidebar", Sidebar).query_one("#sidebar-list", OptionList)
    return [str(option_list.get_option_at_index(i).prompt) for i in range(option_list.option_count)]


def highlighted_id(app) -> str | None:
    option_list = app.query_one("#app-sidebar", Sidebar).query_one("#sidebar-list", OptionList)
    index = option_list.highlighted
    return None if index is None else option_list.get_option_at_index(index).id


async def test_the_menu_collapses_to_a_drawer_of_icons(root):
    # The width alone is not the collapse: at nine columns a row that still
    # said "Environments  (3)" would read as a clipped word, not an icon. The
    # labels are swapped with it.
    app = an_app(root)
    async with app.run_test(size=SIZE) as pilot:
        await wait_built(app, pilot)
        assert any("Environments" in label for label in menu_labels(app))
        sidebar = app.query_one("#app-sidebar", Sidebar)
        assert sidebar.outer_size.width > 20

        await pilot.pause()
        app.query_one("#btn-sidebar-collapse", Button).press()
        await pilot.pause()

        # The point of the whole thing: columns given back to the page. Bounded
        # rather than exact, because the drawer's width is a stylesheet answer
        # and an icon plus its padding is what it has to be.
        assert sidebar.outer_size.width < 12
        assert sidebar.collapsed
        assert sidebar.has_class("-collapsed")
        labels = menu_labels(app)
        assert labels, "the drawer has no rows at all"
        assert not any("Environments" in label for label in labels), labels
        # Icons: short, and every one of them non-empty. Stripped, because a
        # row is a three-line tile and two of those lines are the air around
        # the icon -- see `test_a_drawer_row_is_the_icon_alone_in_its_tile`.
        assert all(0 < len(label.strip()) <= 2 for label in labels), labels


async def test_the_drawer_drops_the_words_around_the_rows_too(root):
    app = an_app(root)
    async with app.run_test(size=SIZE) as pilot:
        await wait_built(app, pilot)
        sidebar = app.query_one("#app-sidebar", Sidebar)
        sidebar.toggle_collapsed()
        await pilot.pause()

        assert str(sidebar.query_one("#sidebar-app-title", Label).render()) == ""
        assert str(sidebar.query_one("#btn-sidebar-collapse", Button).label) == "»"
        assert sidebar.query_one("#sidebar-app-subtitle", Label).display is False


async def test_working_the_chevron_again_brings_the_words_back(root):
    app = an_app(root)
    async with app.run_test(size=SIZE) as pilot:
        await wait_built(app, pilot)
        sidebar = app.query_one("#app-sidebar", Sidebar)
        for _ in range(2):
            app.query_one("#btn-sidebar-collapse", Button).press()
            await pilot.pause()

        assert sidebar.collapsed is False
        assert not sidebar.has_class("-collapsed")
        assert any("Environments" in label for label in menu_labels(app))
        assert str(sidebar.query_one("#btn-sidebar-collapse", Button).label) == "«"


def test_a_drawer_drops_the_section_headings_and_renumbers_the_rows(monkeypatch):
    """The half of the relabel the real menu cannot show yet.

    A section heading is a word, which is exactly what does not fit in nine
    columns, so the drawer leaves them out -- and every row under one then moves
    up, which is why `_options` rebuilds `_row_of` instead of trusting the map
    `compose` built. Today `populated_sections()` returns one section and
    headings are never drawn at all, so the only way to measure either half is
    to hand the widget a two-section menu. The same shape as
    `a menu's pills are not grouped by menu`: the test was not wrong, the menu
    was too small.
    """
    import devpods.ui.widgets.sidebar as sidebar_module
    from devpods.ui.navigation import DomainCategory

    monkeypatch.setattr(
        sidebar_module,
        "DOMAINS",
        [
            DomainCategory(id="one", label="One", icon="1", subtitle="", section="main"),
            DomainCategory(id="two", label="Two", icon="2", subtitle="", section="extra"),
        ],
    )
    monkeypatch.setattr(sidebar_module, "SECTION_LABELS", {"main": "Main", "extra": "Extra"})
    monkeypatch.setattr(sidebar_module, "populated_sections", lambda: ["main", "extra"])

    sidebar = Sidebar()
    assert [str(option.prompt) for option in sidebar._options()] == [
        "Main",
        "1\nOne\n",
        "Extra",
        "2\nTwo\n",
    ]
    assert sidebar._row_of == {"one": 1, "two": 3}

    sidebar._collapsed = True
    assert [str(option.prompt) for option in sidebar._options()] == ["\n1\n", "\n2\n"]
    assert sidebar._row_of == {"one": 0, "two": 1}


async def test_collapsing_does_not_navigate_anywhere(root):
    """The one way a relabel can go wrong, and the reason for the refusal.

    Refilling the list announces a highlight, and an announcement is how the
    sidebar asks the app to navigate -- so a collapse that let it through would
    send you to whichever row the refilled list landed on. The drawer also has
    no section headings, so the rows below one move up: the highlight has to
    follow the domain rather than the index it was on.
    """
    app = an_app(root)
    async with app.run_test(size=SIZE) as pilot:
        await enter_view(app, pilot, "stats")
        assert highlighted_id(app) == "stats"
        where = app.query_one("#main-content", ContentSwitcher).current

        app.query_one("#app-sidebar", Sidebar).toggle_collapsed()
        await pilot.pause()
        await pilot.pause()

        assert highlighted_id(app) == "stats"
        assert app.query_one("#main-content", ContentSwitcher).current == where


async def test_the_relabel_never_reaches_the_sidebars_own_handler(root, monkeypatch):
    """What the refusal buys, which is not a different end state.

    Putting the highlight back lands on the same domain the list was already
    on, so the guard at the top of `on_option_list_option_highlighted` would
    swallow the announcement anyway: with the refusal and without it, the app
    ends up on the same page. The difference is whether the handler is entered
    for a move nobody made -- the same measurement `ui_helpers.watch_highlights`
    makes for the three pages that fill a `DataTable`, and the only one that
    can tell `prevent` from its absence. Without it the mutant measured zero
    against the whole suite.
    """
    heard: list[str | None] = []
    original = Sidebar.on_option_list_option_highlighted

    def counting(self, event):
        heard.append(event.option.id)
        original(self, event)

    monkeypatch.setattr(Sidebar, "on_option_list_option_highlighted", counting)

    app = an_app(root)
    async with app.run_test(size=SIZE) as pilot:
        await enter_view(app, pilot, "images")
        sidebar = app.query_one("#app-sidebar", Sidebar)
        heard.clear()

        sidebar.toggle_collapsed()
        await pilot.pause()
        await pilot.pause()
        assert heard == []

        # And the person's own move still arrives, so the refusal is not the
        # handler being unreachable.
        sidebar.query_one("#sidebar-list", OptionList).highlighted = 0
        await pilot.pause()
        assert heard == ["environments"]


async def test_the_drawer_is_remembered_across_runs(root, isolated_settings):
    app = an_app(root)
    async with app.run_test(size=SIZE) as pilot:
        await wait_built(app, pilot)
        app.query_one("#btn-sidebar-collapse", Button).press()
        await pilot.pause()
    assert read_settings().sidebar_collapsed is True

    # Constructed, not opened: two Textual apps alive at once share one
    # active-app context. The second app reads the file the way it reads
    # `last_env`, and hands the answer to the widget.
    assert an_app(root)._sidebar_collapsed is True


async def test_a_drawer_that_was_remembered_opens_as_one(root, isolated_settings):
    isolated_settings.parent.mkdir(parents=True, exist_ok=True)
    isolated_settings.write_text("sidebar_collapsed = true\n", encoding="utf-8")
    app = an_app(root)
    async with app.run_test(size=SIZE) as pilot:
        await wait_built(app, pilot)
        sidebar = app.query_one("#app-sidebar", Sidebar)
        assert sidebar.collapsed
        assert sidebar.has_class("-collapsed")
        assert not any("Environments" in label for label in menu_labels(app))


async def test_opening_the_app_never_writes_the_drawer_state(root, monkeypatch):
    """A first draw that announced its own state would write every machine's.

    The widget is handed the state and draws it; only the chevron and the key
    post the message the app writes on. Without that split, every launch
    rewrites the settings file with the value it just read -- harmless until
    the day a default changes, and invisible either way, which is why it is
    asserted rather than reasoned about.
    """
    written: list[object] = []
    import devpods.ui.app as app_module

    real = app_module.update_settings
    monkeypatch.setattr(
        app_module,
        "update_settings",
        lambda **changes: (
            written.append(changes["sidebar_collapsed"])
            if "sidebar_collapsed" in changes
            else None
        )
        or real(**changes),
    )

    app = an_app(root)
    async with app.run_test(size=SIZE) as pilot:
        await wait_built(app, pilot)
        await pilot.pause()
        assert written == []

        app.query_one("#app-sidebar", Sidebar).toggle_collapsed()
        await pilot.pause()
        assert written == [True]


async def test_the_key_works_the_drawer_too(root):
    app = an_app(root)
    async with app.run_test(size=SIZE) as pilot:
        await wait_built(app, pilot)
        await pilot.press("ctrl+b")
        await pilot.pause()
        assert app.query_one("#app-sidebar", Sidebar).collapsed


async def test_the_drawer_spends_no_row_on_a_podman_that_answered(root):
    # `podman 5.4.1` does not fit in nine columns, and it is a fact you go and
    # look up rather than one you watch.
    app = an_app(root)
    app.engine = CannedPodman(version="5.4.1")
    async with app.run_test(size=SIZE) as pilot:
        await wait_built(app, pilot)
        await pilot.pause()
        sidebar = app.query_one("#app-sidebar", Sidebar)
        assert sidebar.query_one("#sidebar-footer-box").display is True
        sidebar.toggle_collapsed()
        await pilot.pause()
        assert sidebar.query_one("#sidebar-footer-box").display is False


async def test_the_drawer_keeps_a_mark_for_a_podman_that_did_not(root):
    # `podman: not found` is the reason nothing on any page will work, so this
    # is the one thing the drawer still spends a row on.
    #
    # Its own app, rather than a second half of the test above: the collapse is
    # remembered in the settings file within a test as well as across runs, so
    # a second app in one test opens collapsed and `toggle_collapsed` expands
    # it. That cost an hour once.
    app = an_app(root)
    app.engine = CannedPodman(available=False)
    async with app.run_test(size=SIZE) as pilot:
        await wait_built(app, pilot)
        await pilot.pause()
        sidebar = app.query_one("#app-sidebar", Sidebar)
        sidebar.toggle_collapsed()
        await pilot.pause()
        assert sidebar.query_one("#sidebar-footer-box").display is True
        assert str(sidebar.query_one("#sidebar-engine-label", Label).render()) == "⚠"


async def test_the_sidebar_does_not_repeat_the_root(root):
    # The root is in the header, across the whole width -- see
    # `test_the_subtitle_says_which_root_is_being_read`. A second copy in the
    # bottom card cost four rows of a 30-column column to say it again.
    app = an_app(root)
    async with app.run_test(size=SIZE) as pilot:
        await wait_built(app, pilot)
        sidebar = app.query_one("#app-sidebar", Sidebar)
        assert list(sidebar.query("#sidebar-root-label")) == []
        box = sidebar.query_one("#sidebar-footer-box")
        # Every label in the card, rather than the card's own render: a
        # container renders nothing, so asking it would have been an assertion
        # that passes against any contents at all.
        footer = " ".join(str(label.render()) for label in box.query(Label))
        assert str(root) not in footer


# -- what a page opens with --------------------------------------------------


async def test_a_page_opens_with_its_content_and_no_heading_of_its_own(root):
    """The tab strip names the page; the page does not name itself again.

    Every view used to compose a heading and a subtitle above its body, and
    both were already on screen two rows up: the ribbon's active pill is the
    title and its description line is the subtitle. Six of the seven subtitles
    were character-for-character the description `navigation.py` already had.
    What they cost was four rows at the top of every page.
    """
    app = an_app(root)
    async with app.run_test(size=SIZE) as pilot:
        for page in ("launch", "mounts", "images", "stats"):
            view = await enter_view(app, pilot, page)
            assert view is not None
            assert list(view.query(".view-header")) == [], page
            assert list(view.query(".view-heading")) == [], page
            # The body is the only thing the frame holds, so the first card of
            # the page is the first thing under the ribbon.
            assert [child.id for child in view.children] == [None], page
            assert list(view.children) == [view._body], page


def test_no_view_declares_a_subtitle_the_ribbon_already_draws():
    """The seven subtitles are gone from the source, not merely unused.

    A `view_subtitle` left on a class draws nothing now, which is exactly how
    one comes back: the next page is written by copying the one beside it, and
    a dead attribute that reads like a declaration is the thing that gets
    copied. `view_title` stays -- the placeholder and the error card say it.
    """
    views_dir = Path(ui_package.__file__).parent / "views"
    offenders = sorted(
        path.name for path in views_dir.glob("*.py") if "view_subtitle" in path.read_text()
    )
    assert offenders == [], offenders
    # Without this the test passes by looking in the wrong directory.
    assert sum("view_title" in p.read_text() for p in views_dir.glob("*.py")) >= 7


# -- one short line per card -------------------------------------------------


HINT_LIMIT = 100

#: What makes a string a hint: the class that draws it under a card's title, or
#: the `hints=` a shared section is handed. A confirm dialog's body is NOT one
#: -- a window whose whole job is the sentence before a destructive act has the
#: room, and that is where the detail a card gives up is allowed to live.
HINT_CLASSES = ("field-hint", "field-warning")


def measure(node: ast.AST, constants: dict[str, str]) -> str | None:
    """The text of a hint as the source gives it, or None when it cannot be read.

    A module constant is followed to its value, `.format()` is measured on the
    template it is called on, and an f-string is measured on its literal parts
    -- what an interpolation comes to is not a fact about the source, and a
    hint written to hold a path is not long because the path is.
    """
    if isinstance(node, ast.Constant):
        return node.value if isinstance(node.value, str) else None
    if isinstance(node, ast.Name):
        return constants.get(node.id)
    if isinstance(node, ast.JoinedStr):
        pieces = []
        for part in node.values:
            if isinstance(part, ast.Constant) and isinstance(part.value, str):
                pieces.append(part.value)
            elif isinstance(part, ast.FormattedValue):
                # A constant interpolated into a sentence is still part of the
                # sentence -- it is how a note shared by two cards is written.
                pieces.append(measure(part.value, constants) or "")
        return "".join(pieces)
    if isinstance(node, ast.BinOp) and isinstance(node.op, ast.Add):
        left, right = measure(node.left, constants), measure(node.right, constants)
        return (left or "") + (right or "") if (left or right) else None
    if isinstance(node, ast.Call):
        # `_ROOT_HINT.format(root=...)`: the template is the thing written.
        if isinstance(node.func, ast.Attribute) and node.func.attr == "format":
            return measure(node.func.value, constants)
    return None


def module_constants(tree: ast.Module) -> dict[str, str]:
    found: dict[str, str] = {}
    for node in tree.body:
        targets = (
            node.targets
            if isinstance(node, ast.Assign)
            else [node.target] if isinstance(node, ast.AnnAssign) else []
        )
        value = measure(node.value, found) if getattr(node, "value", None) else None
        for target in targets:
            if isinstance(target, ast.Name) and value is not None:
                found[target.id] = value
    return found


def hint_literals() -> list[tuple[str, str]]:
    """Every hint and warning the interface draws, with the file it is in.

    Read out of the source rather than off a drawn page, because the hint that
    grows is the one on a page nothing in the suite opens.
    """
    found: list[tuple[str, str]] = []
    for path in sorted((Path(ui_package.__file__).parent).rglob("*.py")):
        tree = ast.parse(path.read_text(encoding="utf-8"))
        constants = module_constants(tree)
        for node in ast.walk(tree):
            if not isinstance(node, ast.Call):
                continue
            name = (
                node.func.attr
                if isinstance(node.func, ast.Attribute)
                else getattr(node.func, "id", "")
            )
            texts: list[ast.AST] = []
            if name in {"Label", "Static"} and node.args:
                classes = next(
                    (kw.value for kw in node.keywords if kw.arg == "classes"), None
                )
                drawn = measure(classes, constants) if classes is not None else None
                if drawn and any(cls in drawn for cls in HINT_CLASSES):
                    texts.append(node.args[0])
            for keyword in node.keywords:
                # A shared section is handed its host page's hints as a list.
                if keyword.arg == "hints" and isinstance(keyword.value, ast.List):
                    texts.extend(keyword.value.elts)
            for text in texts:
                read = measure(text, constants)
                if read:
                    found.append((path.name, read))
    return found


def test_a_card_says_its_one_line_and_leaves_the_rest_to_the_readme():
    """No hint or warning on a card runs past a line of a narrow terminal.

    The reasoning behind a page -- why /workspace is mounted by every launch,
    what the markers in the Containerfile are for, why a mount devpods cannot
    expand is left out of a launch -- belongs in the README, which is where
    somebody goes to understand the program. A card has room to say *what* and
    no room to say *why*: at eighty columns a hundred characters is already two
    rows, and three paragraphs of explanation above a control push the control
    itself under the fold.

    A hundred rather than eighty, because the limit is on the source and a hint
    is written to be read at the width devpods is actually used at. The longest
    one left is 91 characters, so this has no slack worth growing into.
    """
    offenders = sorted(
        (len(text), file, text) for file, text in hint_literals() if len(text) > HINT_LIMIT
    )
    assert offenders == [], offenders


def test_the_scan_is_looking_at_the_hints_and_not_at_an_empty_list():
    # The guard the test above cannot carry: a scan that matched nothing, or
    # that walked the wrong directory, or that followed none of the constants a
    # hint is written as, is a rule nobody is keeping. Each number is a fact
    # about the source, re-measured when it fails.
    literals = hint_literals()
    assert len(literals) >= 45, len(literals)
    assert max(len(text) for _, text in literals) > 60
    assert {file for file, _ in literals} >= {"launch.py", "mounts.py", "containerfile.py"}
    # The two hints that are module constants, reached only through a name and
    # a `.format()` -- without that the scan silently skips every page whose
    # standing hint is written once at the top of the file.
    assert ("launch.py", "Environments under {root}.") in literals
    assert any(
        file == "mounts.py" and "/workspace is mounted by every launch." in text
        for file, text in literals
    )


# -- the menu tiles ----------------------------------------------------------


def row_lines(label: str) -> list[str]:
    """One menu row's prompt, as the lines it draws."""
    return label.split("\n")


async def test_a_menu_row_is_its_icon_over_its_words(root):
    """Expanded, a row is three lines: the icon, the label, and air.

    The icon was beside the words and is above them now, which is the part of
    this that is only a layout -- and the part that is not is the third line.
    Without it the tiles read as a paragraph of centred text rather than as
    three things you can point at.
    """
    app = an_app(root)
    async with app.run_test(size=SIZE) as pilot:
        await wait_built(app, pilot)
        rows = [row_lines(label) for label in menu_labels(app)]
        assert rows, "the menu has no rows"
        for lines in rows:
            assert len(lines) == 3, lines
            assert lines[2] == "", lines
        environments = next(lines for lines in rows if "Environments" in lines[1])
        assert environments[0] == "\U0001f4e6"
        assert environments[1] == "Environments  (3)"


async def test_a_drawer_row_is_the_icon_alone_in_its_tile(root):
    """Collapsed, the same three lines are a blank, the icon, and a blank.

    A terminal cannot scale a glyph, so this is the whole of "a larger icon":
    the tile around it grows, the highlight paints all three rows, and the icon
    sits in the middle of them.
    """
    app = an_app(root)
    async with app.run_test(size=SIZE) as pilot:
        await wait_built(app, pilot)
        app.query_one("#app-sidebar", Sidebar).toggle_collapsed()
        await pilot.pause()
        rows = [row_lines(label) for label in menu_labels(app)]
        assert rows
        for lines in rows:
            assert len(lines) == 3, lines
            assert lines[0] == "" and lines[2] == "", lines
            assert 0 < len(lines[1]) <= 2, lines


async def test_working_the_chevron_never_changes_a_rows_height(root):
    """The rule both states are written to, as the thing it protects.

    A collapse that made every row shorter would move every row under the
    cursor, in the one gesture that is supposed to change nothing but the width
    of the column.
    """
    app = an_app(root)
    async with app.run_test(size=SIZE) as pilot:
        await wait_built(app, pilot)
        before = [len(row_lines(label)) for label in menu_labels(app)]
        app.query_one("#app-sidebar", Sidebar).toggle_collapsed()
        await pilot.pause()
        after = [len(row_lines(label)) for label in menu_labels(app)]
        assert before == after == [3] * len(before)


async def test_the_rows_are_centred_by_the_list_and_not_by_the_option(root):
    """Where the centring has to live, because the other place is ignored.

    `text-align` on `.option-list--option` does nothing -- measured -- so the
    tiles are centred by a property of the list itself.
    """
    app = an_app(root)
    async with app.run_test(size=SIZE) as pilot:
        await wait_built(app, pilot)
        option_list = app.query_one("#sidebar-list", OptionList)
        assert option_list.styles.text_align == "center"
        # Drawn, not merely declared: the icon is in the middle of the row.
        line = "".join(segment.text for segment in option_list.render_line(0))
        assert line.strip() == "\U0001f4e6"
        assert line.startswith("   ") and line.endswith("   ")


async def test_the_tiles_are_three_rows_where_they_are_drawn(root):
    """The tile's height is a fact about the list, not about a string.

    `_label_for` returns three lines and a stylesheet can still make each
    option taller: vertical padding on `.option-list--option` is honoured, pads
    both edges, and would leave an expanded tile four rows with its air above
    the icon instead of under the label. Nothing about a prompt would change,
    which is why this is measured off the drawn list.
    """
    app = an_app(root)
    async with app.run_test(size=SIZE) as pilot:
        await wait_built(app, pilot)
        option_list = app.query_one("#sidebar-list", OptionList)
        rows = len(menu_labels(app))
        # The row COUNT is the menu's, read from the record that draws it: this
        # test is about how tall one tile is, and pinning the number of menus
        # here would make every new one a failure of the tile's height.
        assert rows == len(navigation.DOMAINS), menu_labels(app)
        assert option_list.virtual_size.height == rows * 3


# -- header bar removal and ribbon context -----------------------------------


async def test_header_bar_removed_and_ribbon_docks_at_top(root):
    """Verify that header bar is removed to save space and views dock at row 0."""
    app = an_app(root)
    async with app.run_test(size=SIZE) as pilot:
        await wait_built(app, pilot)
        # Header bar is removed from the DOM
        assert len(app.query("#app-header")) == 0
        assert len(app.query("#header-menu")) == 0

        # Sidebar and right-window are flush at top (row 0)
        assert app.query_one("#app-sidebar").region.y == 0
        assert app.query_one("#right-window").region.y == 0
        assert app.query_one(SubCategoryRibbon).region.y == 0


async def test_the_ribbon_provides_page_and_tab_context(root):
    """The ribbon provides tab pills for multi-page domains and breadcrumb for single-page."""
    app = an_app(root)
    async with app.run_test(size=SIZE) as pilot:
        await wait_built(app, pilot)
        # Initially in environments (launch)
        assert app.query_one("#pill-launch").has_class("-active")
        assert app.query_one("#ribbon-breadcrumb", Label).has_class("no-crumb")

        # Navigate to images domain
        app.action_nav("images")
        await pilot.pause()
        assert app.query_one("#pill-local").has_class("-active")

        # Navigate to reclaim tab in images domain
        app.action_nav("reclaim", exact=True)
        await pilot.pause()
        assert app.query_one("#pill-reclaim").has_class("-active")

        # Navigate to single-page domain (statistics)
        app.action_nav("stats")
        await pilot.pause()
        crumb = app.query_one("#ribbon-breadcrumb", Label)
        assert not crumb.has_class("no-crumb")
        assert "Statistics" in str(crumb.content)

        # Navigate to single-page domain (agent)
        app.action_nav("agent")
        await pilot.pause()
        crumb = app.query_one("#ribbon-breadcrumb", Label)
        assert not crumb.has_class("no-crumb")
        assert "Agent" in str(crumb.content)


async def test_the_drawer_collapses_sidebar_and_marks_screen(root):
    """Collapsing the sidebar narrows it from 32 columns to 7 and sets -drawer."""
    app = an_app(root)
    async with app.run_test(size=SIZE) as pilot:
        await wait_built(app, pilot)
        sidebar = app.query_one("#app-sidebar", Sidebar)
        assert sidebar.outer_size.width == 32
        assert not app.screen.has_class("-drawer")

        sidebar.toggle_collapsed()
        await pilot.pause()
        assert sidebar.outer_size.width == 7
        assert app.screen.has_class("-drawer")


async def test_a_remembered_drawer_opens_collapsed(root):
    """A remembered collapsed state opens with sidebar narrow and -drawer marked."""
    app = an_app(root)
    async with app.run_test(size=SIZE) as pilot:
        await wait_built(app, pilot)
        app.query_one("#btn-sidebar-collapse", Button).press()
        await pilot.pause()
    assert read_settings().sidebar_collapsed is True

    again = an_app(root)
    async with again.run_test(size=SIZE) as pilot:
        await wait_built(again, pilot)
        assert again.query_one("#app-sidebar", Sidebar).outer_size.width == 7
        assert again.screen.has_class("-drawer")


async def test_collapsed_brand_box_aligns_with_header_ribbon(root):
    """Collapsed brand box and ribbon both render at height 3, forming a flush hairline."""
    app = an_app(root)
    async with app.run_test(size=SIZE) as pilot:
        await wait_built(app, pilot)
        sidebar = app.query_one("#app-sidebar", Sidebar)
        if not sidebar.collapsed:
            sidebar.toggle_collapsed()
            await pilot.pause()

        brand_box = app.query_one("#sidebar-brand-box")
        ribbon = app.query_one("#subcat-ribbon")
        assert brand_box.region.height == 3
        assert ribbon.region.height == 3
        assert brand_box.region.y == 0
        assert ribbon.region.y == 0
