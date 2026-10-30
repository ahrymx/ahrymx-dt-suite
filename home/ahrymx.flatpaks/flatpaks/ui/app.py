"""The flatpaks application shell: chrome, navigation, and lazily-built pages.

Copied from `home/ahrymx.devpods/devpods/ui/app.py` (itself
`settuings/ui/app.py` with other nouns), not imported: each package in this
repo installs into its own virtualenv and stands alone. The reasons for its
three odd shapes carry over unchanged:

* **Views and services are named by string, not imported.** Starting the app
  imports no page and builds no service, so `flatpaks --version` and a plain
  launch both cost one import of Textual and nothing else.
* **`_LazyService` descriptors** are the only place a service is constructed,
  and assignment replaces one -- which is how a test puts a fake flatpak in
  place before the page that reads it exists.
* **`_show_view` returns a bool**, and the one-shot late-mount retry is why a
  page does not need double-clicking to appear.

One thing is flatpaks' own. `selected_app` lives here rather than on the Apps
page, because the Overview's jump to an app has to land on it, and a jump that
told a page that might not be built yet would be lost. It is an
`InstalledApp.key`, remembered in the settings file.
"""

from __future__ import annotations

import logging
import os
from pathlib import Path
from typing import ClassVar

from textual.app import App, ComposeResult
from textual.binding import Binding
from textual.containers import Vertical
from textual.css.query import NoMatches
from textual.widget import Widget
from textual.widgets import ContentSwitcher, Footer

import flatpaks.ui.layouts as _layouts  # noqa: F401  (registers `layout: wrap`)
from flatpaks.core.settings import read_settings, update_settings
from flatpaks.ui.dialogs.confirm import ConfirmDialog
from flatpaks.ui.navigation import (
    DOMAIN_MAP,
    DOMAINS,
    resolve_domain_and_subcat,
)
from flatpaks.ui.views.base import FlatpaksView
from flatpaks.ui.widgets.permission_form import PermissionForm
from flatpaks.ui.widgets.sidebar import Sidebar
from flatpaks.ui.widgets.status_card import StatusCard
from flatpaks.ui.widgets.subcat_ribbon import SubCategoryRibbon

logger = logging.getLogger(__name__)

CSS_PATH = Path(__file__).parent / "styles" / "flatpaks.tcss"

# Page id -> (module under flatpaks.ui.views, class, app attributes to pass).
#
# Pages appear here as they are built, never in advance: an id in this table
# with no module behind it is a menu row whose click can only fail, and the
# menu is drawn from `navigation.DOMAINS`, which is held to the same rule.
_VIEW_SPECS: dict[str, tuple[str, str, tuple[str, ...]]] = {
    "apps": ("apps", "AppsView", ("flatpak", "overrides")),
    "upgrades": ("upgrades", "UpgradesView", ("flatpak", "appstream")),
    "global": ("global_settings", "GlobalSettingsView", ("flatpak", "overrides")),
    "overview": ("overview", "OverviewView", ("flatpak", "overrides")),
}

# Service attribute -> (module, class, app attributes to pass). Read only by
# the `_LazyService` descriptors below.
_SERVICE_SPECS: dict[str, tuple[str, str, tuple[str, ...]]] = {
    "flatpak": ("flatpaks.services.flatpak", "FlatpakService", ()),
    "overrides": ("flatpaks.services.overrides", "OverrideStore", ()),
    "appstream": ("flatpaks.services.appstream", "AppStreamReader", ()),
}


class _LazyService:
    """A service built on first use, and replaceable by assignment.

    Assignment is the test seam: `app.flatpak = FakeFlatpak()` before the page
    that reads it is ever built. Deletion forgets the instance, so the next
    read builds a fresh one.
    """

    def __set_name__(self, owner: type, name: str) -> None:
        self._name = name
        self._slot = f"__service_{name}"

    def __get__(self, obj: object, objtype: type | None = None) -> object:
        if obj is None:
            return self
        existing = obj.__dict__.get(self._slot)
        if existing is None:
            module_name, class_name, deps = _SERVICE_SPECS[self._name]
            from importlib import import_module

            args = [getattr(obj, dep) for dep in deps]
            existing = getattr(import_module(module_name), class_name)(*args)
            obj.__dict__[self._slot] = existing
            logger.debug("Built %s on first use", class_name)
        return existing

    def __set__(self, obj: object, value: object) -> None:
        obj.__dict__[self._slot] = value

    def __delete__(self, obj: object) -> None:
        obj.__dict__.pop(self._slot, None)


class FlatpaksApp(App):
    """Textual TUI for Flatpak permissions, upgrades and overrides."""

    TITLE = "flatpaks"
    CSS_PATH = CSS_PATH

    BINDINGS: ClassVar[list[Binding]] = [
        Binding("q", "quit", "Quit", show=True),
        Binding("r", "refresh_view", "Refresh", show=True),
        Binding("e", "toggle_collapse_all", "Toggle Sections", show=True),
        Binding("[", "prev_subcat", "Prev Tab", show=False),
        Binding("]", "next_subcat", "Next Tab", show=False),
        Binding("ctrl+b", "toggle_sidebar", "Menu", show=False),
        Binding("slash", "focus_filter", "Filter", show=False),
        # One key per sidebar row, in the order they are drawn.
        Binding("1", "nav('apps')", "Apps", show=False),
        Binding("2", "nav('upgrades')", "Upgrades", show=False),
        Binding("3", "nav('global')", "Global", show=False),
        Binding("4", "nav('overview')", "Overview", show=False),
    ]

    flatpak = _LazyService()
    overrides = _LazyService()
    appstream = _LazyService()

    def __init__(self, initial_category: str = "apps", theme: str | None = None) -> None:
        super().__init__()
        settings = read_settings()

        # The app every page that is about one app acts on. A key, not an
        # `InstalledApp`: see core/models.py.
        self.selected_app: str | None = settings.last_app or None

        self.theme = theme or os.environ.get("FLATPAKS_THEME") or settings.theme or "tokyo-night"

        domain_id, subcat_id = resolve_domain_and_subcat(initial_category)
        self._initial_category = subcat_id
        self._initial_domain = domain_id
        self._domain_active_subcat: dict[str, str] = {
            domain.id: domain.subcategories[0].id for domain in DOMAINS
        }
        self._domain_active_subcat[domain_id] = subcat_id
        self._sidebar_collapsed = settings.sidebar_collapsed

        # Pages that were a frame early once. See _show_view.
        self._shown_late: set[str] = set()

    # -- what the pages ask of the app ---------------------------------------

    def select_app(self, key: str | None) -> None:
        """Make `key` the app the Apps page shows, and remember it.

        Mounted pages are told rather than left to notice on their next
        rebuild, so a jump from the Overview lands on the app it named.
        """
        if key == self.selected_app:
            return
        self.selected_app = key
        update_settings(last_app=key or "")
        self._tell_views("app_changed", key)

    def _create_view(self, view_id: str) -> Widget | None:
        """Build one page, importing its module and its services on the way."""
        spec = _VIEW_SPECS.get(view_id)
        if spec is None:
            logger.error("Page %r is in the menu but not in _VIEW_SPECS", view_id)
            return None

        module_name, class_name, dependencies = spec
        from importlib import import_module

        try:
            view_class = getattr(import_module(f"flatpaks.ui.views.{module_name}"), class_name)
            args = [getattr(self, name) for name in dependencies]
            return view_class(*args, id=view_id)
        except Exception:
            # Named in _VIEW_SPECS and not loadable is a broken build, not a
            # missing page. Said out loud, because the menu row for it is on
            # screen and clicking it has to do something.
            logger.exception(
                "Page %r could not be built from flatpaks.ui.views.%s:%s",
                view_id, module_name, class_name,
            )
            return None

    # -- chrome ---------------------------------------------------------------

    def compose(self) -> ComposeResult:
        yield Sidebar(
            current_category=self._initial_category,
            collapsed=self._sidebar_collapsed,
            id="app-sidebar",
        )
        with Vertical(id="right-window"):
            yield SubCategoryRibbon(
                initial_category=self._initial_category,
                id="subcat-ribbon",
            )
            initial_view = self._create_view(self._initial_category)
            with ContentSwitcher(initial=self._initial_category, id="main-content"):
                if initial_view is not None:
                    yield initial_view
        yield Footer()

    def _mark_drawer(self, collapsed: bool) -> None:
        """Tell the screen and views how wide the column beside them is.

        `Header`'s left padding is there to keep its centred title clear of the
        menu column, so it has to come off with the column: a drawer is
        nineteen columns narrower, and a title padded for the wide one sits
        visibly right of centre in exactly the state the drawer exists for. The
        class goes on the screen because `#app-header` is not inside `Sidebar`
        and no selector reaches sideways.
        """
        try:
            self.screen.set_class(collapsed, "-drawer")
        except Exception:
            pass

    def on_mount(self) -> None:
        self._mark_drawer(self._sidebar_collapsed)
        # The engine label is the one piece of chrome that is a reading of the
        # machine, and it is cheap: `shutil.which` plus one `flatpak --version`.
        # Asked for here rather than in `compose` so the first frame is not
        # waiting on a subprocess.
        self.call_after_refresh(self._update_engine_label)

    def _update_engine_label(self) -> None:
        state = self.flatpak.get_state()
        if state.available:
            label = f"flatpak {state.version}" if state.version else "flatpak"
        else:
            label = "flatpak: not found"
        try:
            self.query_one("#app-sidebar", Sidebar).update_footer(label, state.available)
        except Exception:
            pass

    def on_sidebar_collapse_toggled(self, event: Sidebar.CollapseToggled) -> None:
        # The write lives here rather than in the widget: the widget draws, the
        # app owns the settings file. It arrives only from the chevron or the
        # key -- `Sidebar.set_collapsed` says why a first draw must not post.
        self._sidebar_collapsed = event.collapsed
        self._mark_drawer(event.collapsed)
        update_settings(sidebar_collapsed=event.collapsed)

    def action_toggle_sidebar(self) -> None:
        """Collapse the menu column to icons, or open it again."""
        try:
            self.query_one("#app-sidebar", Sidebar).toggle_collapsed()
        except Exception:
            pass

    # -- navigation -----------------------------------------------------------

    def on_sidebar_category_selected(self, event: Sidebar.CategorySelected) -> None:
        self.action_nav(event.category_id)

    def on_sub_category_ribbon_sub_category_selected(
        self, event: SubCategoryRibbon.SubCategorySelected
    ) -> None:
        # A tab names the page it is: never the menu's remembered one.
        self.action_nav(event.subcat_id, exact=True)

    def on_sub_category_ribbon_page_tab_selected(
        self, event: SubCategoryRibbon.PageTabSelected
    ) -> None:
        form = self._page_form(event.page_id)
        if form is not None:
            form.show_tab(event.tab_id)

    def on_permission_form_tab_changed(self, event: PermissionForm.TabChanged) -> None:
        view = next((a for a in event.form.ancestors if isinstance(a, FlatpaksView)), None)
        if view is None or not view.id:
            return
        try:
            self.query_one("#subcat-ribbon", SubCategoryRibbon).mark_tab(view.id, event.tab)
        except Exception:
            pass

    def _page_form(self, page_id: str) -> PermissionForm | None:
        """The permission form on page `page_id`, if it is built and has one."""
        try:
            switcher = self.query_one("#main-content", ContentSwitcher)
            return switcher.get_child_by_id(page_id).query_one("#permission-form", PermissionForm)
        except Exception:
            return None

    def action_nav(self, category_id: str, exact: bool = False) -> None:
        """Navigate to a menu row, or to one page of it.

        `exact` separates the two intents that arrive here and cannot be told
        apart from the id alone. A sidebar row means *that menu, where I left
        it*; a tab, an arrow key or a retry means *that page*. They are
        identical whenever a domain shares an id with its own first page --
        which navigation.py rule 2 permits -- and without `exact` the
        remembered-page branch wins, making that page unreachable.
        """
        domain_id, subcat_id = resolve_domain_and_subcat(category_id)
        if not exact and category_id in DOMAIN_MAP:
            subcat_id = self._domain_active_subcat.get(domain_id, subcat_id)
        else:
            self._domain_active_subcat[domain_id] = subcat_id

        if not self._show_view(subcat_id):
            # The chrome is deliberately left alone: a highlighted tab whose
            # page never appeared is the symptom this return exists to avoid.
            return

        try:
            sidebar = self.query_one("#app-sidebar", Sidebar)
            sidebar.select_category(domain_id)
            sidebar._current_category = subcat_id
        except Exception:
            pass

        try:
            self.query_one("#subcat-ribbon", SubCategoryRibbon).update_active(domain_id, subcat_id)
        except Exception:
            pass


    def _show_view(self, view_id: str) -> bool:
        """Put `view_id` on screen, building it if this is its first visit.

        Returns whether it is now the page being shown. Each failure says which
        step it was, because a page that cannot be built must not be a click
        that silently does nothing.
        """
        try:
            switcher = self.query_one("#main-content", ContentSwitcher)
        except Exception:
            logger.exception("No content area to show %r in", view_id)
            return False

        # Asking for the page already showing is not entering it. The sidebar
        # and the ribbon each report a selection more than once while the app
        # settles, and `select_category` reports one back, so this runs several
        # times for one screen -- and a page must not re-read the machine
        # because a highlight moved.
        if switcher.current == view_id:
            return True

        try:
            view = switcher.get_child_by_id(view_id)
        except NoMatches:
            view_widget = self._create_view(view_id)
            if view_widget is None:
                self.notify(
                    f"The {view_id} page could not be opened. See the log.",
                    severity="error",
                )
                return False
            try:
                switcher.mount(view_widget)
            except Exception:
                logger.exception("Could not mount the %r page", view_id)
                self.notify(f"The {view_id} page could not be opened", severity="error")
                return False
        else:
            # A return visit. The widgets are still there, but installs,
            # updates and override files all move while you are elsewhere,
            # so entering is a fresh reading.
            if isinstance(view, FlatpaksView):
                view.entered()

        try:
            switcher.current = view_id
        except Exception:
            # ContentSwitcher raises for an id it holds no child for, and a
            # mount that has not landed yet holds none -- so this is a page one
            # frame early. Ask again after the next refresh rather than letting
            # the click do nothing; a second click is what used to make such a
            # page appear. Once per page: a page that cannot be shown on the
            # second attempt is broken rather than early.
            if view_id not in self._shown_late:
                self._shown_late.add(view_id)
                logger.info("The %r page was not ready to show; trying again next frame", view_id)
                self.call_after_refresh(self.action_nav, view_id, True)
                return False
            logger.exception("Built the %r page but could not show it", view_id)
            self.notify(f"The {view_id} page could not be shown", severity="error")
            return False
        self._shown_late.discard(view_id)
        return True

    def action_prev_subcat(self) -> None:
        self._step_subcat(-1)

    def action_next_subcat(self) -> None:
        self._step_subcat(1)

    def _step_subcat(self, delta: int) -> None:
        """Step the permission form's tabs when the page has one, else the page's own.

        Every domain here has one page, so the form's tabs are what `[` and `]`
        reach on Apps and Global Settings.
        """
        switcher = self.query_one("#main-content", ContentSwitcher)
        current = switcher.current or self._initial_category
        form = self._page_form(current)
        if form is not None:
            form.step_tab(delta)
            return
        domain_id, _ = resolve_domain_and_subcat(current)
        domain = DOMAIN_MAP.get(domain_id)
        if domain is None:
            return
        subcats = [s.id for s in domain.subcategories]
        index = subcats.index(current) if current in subcats else 0
        self.action_nav(subcats[(index + delta) % len(subcats)], exact=True)

    # -- page-wide actions ----------------------------------------------------

    def action_refresh_view(self) -> None:
        """Read the machine again for the page on screen."""
        try:
            switcher = self.query_one("#main-content", ContentSwitcher)
            if not switcher.current:
                return
            view = switcher.get_child_by_id(switcher.current)
        except Exception:
            return
        if isinstance(view, FlatpaksView):
            self._unless_unsaved([view], "Read the machine again?", view.rebuild)
        self._update_engine_label()

    def action_focus_filter(self) -> None:
        """`/`: the page's filter box, on a page that has one.

        On the app rather than the page, because a page's binding answers only
        while focus is inside it, and on arrival focus is in the menu.
        """
        try:
            switcher = self.query_one("#main-content", ContentSwitcher)
            view = switcher.get_child_by_id(switcher.current or "")
        except Exception:
            return
        action = getattr(view, "action_focus_filter", None)
        if action is not None:
            action()

    async def action_quit(self) -> None:
        """Quit, asking first when a page holds edits that are not saved."""
        views = list(self.query(FlatpaksView).results(FlatpaksView))
        self._unless_unsaved(views, "Quit flatpaks?", self.exit)

    def _unless_unsaved(self, views: list[FlatpaksView], title: str, go) -> None:
        """Run `go`, or ask first when any of `views` holds unsaved edits it would lose."""
        changes = sum(view.unsaved() for view in views)
        if not changes:
            go()
            return
        self.push_screen(
            ConfirmDialog(
                title,
                f"{changes} unsaved change{'' if changes == 1 else 's'} would be lost: "
                "they have not been written to the override file.",
                confirm_label="Discard",
                destructive=True,
            ),
            lambda yes: go() if yes else None,
        )

    def action_toggle_collapse_all(self) -> None:
        try:
            switcher = self.query_one("#main-content", ContentSwitcher)
            if not switcher.current:
                return
            cards = list(switcher.get_child_by_id(switcher.current).query(StatusCard))
        except Exception:
            return
        if not cards:
            # A page can legitimately have no cards. The key is global, so it
            # says why it did nothing rather than appearing broken.
            self.notify("This page has no sections to collapse", severity="information")
            return
        target = any(not card.collapsed for card in cards)
        for card in cards:
            card.collapsed = target
        self.notify(
            "Collapsed all sections" if target else "Expanded all sections",
            severity="information",
        )

    def _tell_views(self, hook: str, *args: object) -> None:
        """Call `hook(*args)` on every mounted page that has one.

        Asking the widgets rather than naming ids means a page that grows a
        dependency is covered by having the hook, and a page the user has never
        opened is not built just to be told.
        """
        for view in self.query(FlatpaksView):
            method = getattr(view, hook, None)
            if method is None:
                continue
            try:
                method(*args)
            except Exception:
                logger.exception("%s.%s failed", type(view).__name__, hook)
