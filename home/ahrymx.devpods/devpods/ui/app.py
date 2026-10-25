"""The devpods application shell: chrome, navigation, and lazily-built pages.

Structurally this is `settuings/ui/app.py` with devpods' nouns, and the reasons
for its three odd shapes carry over unchanged:

* **Views and services are named by string, not imported.** Starting the app
  imports no page and builds no service, so `devpods --version` and a plain
  launch both cost one import of Textual and nothing else. A page costs its
  import the first time you open it.
* **`_LazyService` descriptors** are the only place a service is constructed,
  and assignment replaces one -- which is how a test puts a fake podman in
  place before the page that reads it exists.
* **`_show_view` returns a bool**, and the one-shot late-mount retry is why a
  page does not need double-clicking to appear.

One thing is devpods' own. `selected_env` lives here rather than on a view,
because the environment you are working on is shared by every page that is not
the launcher: the Containerfile you edit, the mounts you add and the image you
rebuild are all *that* environment's. It is remembered in the settings file, so
reopening the app returns you to it.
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
from textual.widgets import Button, ContentSwitcher, Footer, Header, Label

import devpods.ui.layouts as _layouts  # noqa: F401  (registers `layout: wrap`)
from devpods.core.models import Environment
from devpods.core.settings import read_settings, resolve_root, update_settings
from devpods.ui.dialogs.new_env import NewEnvironmentDialog
from devpods.ui.navigation import (
    DOMAIN_MAP,
    DOMAINS,
    resolve_domain_and_subcat,
)
from devpods.ui.views.base import DevpodsView
from devpods.ui.widgets.sidebar import Sidebar
from devpods.ui.widgets.status_card import StatusCard
from devpods.ui.widgets.subcat_ribbon import SubCategoryRibbon

logger = logging.getLogger(__name__)

CSS_PATH = Path(__file__).parent / "styles" / "devpods.tcss"

# Page id -> (module under devpods.ui.views, class, app attributes to pass).
#
# Pages appear here as they are built, never in advance: an id in this table
# with no module behind it is a menu row whose click can only fail, and the
# menu is drawn from `navigation.DOMAINS`, which is held to the same rule.
_VIEW_SPECS: dict[str, tuple[str, str, tuple[str, ...]]] = {
    "launch": ("launch", "LaunchView", ("discovery", "engine")),
    "containerfile": ("containerfile", "ContainerfileView", ("discovery",)),
    # The engine for one act: the Mounts page seeds a container home out of the
    # environment's own image, so it has to know whether that image is built.
    "mounts": ("mounts", "MountsView", ("discovery", "engine")),
    # No discovery: the Local images page is about podman's disk. It used to
    # take it for the card that set an environment's base image, which is a
    # Containerfile answer and now lives only there.
    "local": ("images", "ImagesView", ("engine",)),
    "registry": ("registry", "RegistryView", ("engine",)),
    "reclaim": ("reclaim", "ReclaimView", ("engine",)),
    "stats": ("stats", "StatsView", ("stats",)),
    "agent": ("agent", "AgentView", ("agent",)),
}

# Service attribute -> (module, class, app attributes to pass). Read only by
# the `_LazyService` descriptors below.
_SERVICE_SPECS: dict[str, tuple[str, str, tuple[str, ...]]] = {
    "discovery": ("devpods.services.discovery", "DiscoveryService", ("root",)),
    "engine": ("devpods.services.engine", "PodmanService", ()),
    # Takes the other two, so the page gets one service rather than two and the
    # question "whose container is this" is answered in one place.
    "stats": ("devpods.services.stats", "StatsService", ("engine", "discovery")),
    # Same two, same order: the agent environment is read from the vault
    # and built by the engine like any other.
    "agent": ("devpods.services.agent", "AgentService", ("engine", "discovery")),
}


class _LazyService:
    """A service built on first use, and replaceable by assignment.

    Assignment is the test seam: `app.engine = FakePodman()` before the page
    that reads it is ever built. Deletion forgets the instance, so the next
    read builds a fresh one -- which is how `discovery` is told that the root
    directory it walked is no longer the root.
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


class DevpodsApp(App):
    """Textual TUI for the opinionated rootless-podman dev environment."""

    TITLE = "devpods"
    CSS_PATH = CSS_PATH

    BINDINGS: ClassVar[list[Binding]] = [
        Binding("q", "quit", "Quit", show=True),
        Binding("r", "refresh_view", "Refresh", show=True),
        Binding("e", "toggle_collapse_all", "Toggle Sections", show=True),
        # Shown in the footer because it is the one act that is not reachable
        # from the page you are on when the vault is empty -- which is the
        # state a first-time reader starts in.
        # Not `priority=True`, and it would make no difference if it were:
        # `Screen._binding_chain` drops any key the focused widget says it
        # consumes (`check_consume_key`) BEFORE the priority pass runs, so a
        # letter bound here can never be taken away from an `Input`. Measured:
        # the whole suite passes with the flag on.
        Binding("n", "new_environment", "New Env", show=True),
        Binding("[", "prev_subcat", "Prev Tab", show=False),
        Binding("]", "next_subcat", "Next Tab", show=False),
        # Not shown in the footer: the chevron on the column is the gesture,
        # and this is a shortcut for it. A footer entry for every shortcut is
        # how the footer stops being readable.
        Binding("ctrl+b", "toggle_sidebar", "Menu", show=False),
        # One key per sidebar row, in the order they are drawn. Bound only for
        # the rows that exist: a number key that resolves to the first page of
        # the first domain because its own domain is not registered yet would
        # look like a misfire rather than an unimplemented menu.
        Binding("1", "nav('environments')", "Environments", show=False),
        Binding("2", "nav('images')", "Images", show=False),
        Binding("3", "nav('stats')", "Statistics", show=False),
        Binding("4", "nav('agent')", "Agent", show=False),
    ]

    discovery = _LazyService()
    engine = _LazyService()
    stats = _LazyService()
    agent = _LazyService()

    def __init__(
        self,
        root: Path | None = None,
        initial_category: str = "launch",
        theme: str | None = None,
    ) -> None:
        super().__init__()
        settings = read_settings()

        # The root is resolved once, here, and handed to DiscoveryService by
        # `_LazyService`. `DEVPODS_ROOT` still wins over the settings file --
        # `resolve_root` is where that order lives.
        self.root = root or resolve_root()

        # The environment every non-launcher page acts on. A name, not an
        # `Environment`: the object is whatever the current walk of the root
        # found, and a page that held yesterday's instance would be editing a
        # directory that may have been renamed.
        self.selected_env: str | None = settings.last_env or None
        self.last_workspace: str | None = settings.last_workspace or None

        self.theme = theme or os.environ.get("DEVPODS_THEME") or settings.theme or "tokyo-night"

        domain_id, subcat_id = resolve_domain_and_subcat(initial_category)
        self._initial_category = subcat_id
        self._initial_domain = domain_id
        self._domain_active_subcat: dict[str, str] = {
            domain.id: domain.subcategories[0].id for domain in DOMAINS
        }
        self._domain_active_subcat[domain_id] = subcat_id
        # The drawer opens in the state it was last left in. Read here and
        # handed to `Sidebar` by `compose`, so the widget never reads settings.
        self._sidebar_collapsed = settings.sidebar_collapsed

        # Pages that were a frame early once. See _show_view.
        self._shown_late: set[str] = set()
        self.sub_title = str(self.root)

    # -- what the pages ask of the app ---------------------------------------

    def select_env(self, name: str | None) -> None:
        """Make `name` the environment the other pages act on, and remember it.

        Pages that are already mounted are told, rather than left to notice on
        their next rebuild: switching environment while the Containerfile page
        is behind you must not leave it showing the previous one's recipe.
        """
        if name == self.selected_env:
            return
        self.selected_env = name
        update_settings(last_env=name or "")
        self._tell_views("env_changed", name)

    def remember_workspace(self, workspace: str | None) -> None:
        self.last_workspace = workspace
        update_settings(last_workspace=workspace or "")

    def _create_view(self, view_id: str) -> Widget | None:
        """Build one page, importing its module and its services on the way."""
        spec = _VIEW_SPECS.get(view_id)
        if spec is None:
            logger.error("Page %r is in the menu but not in _VIEW_SPECS", view_id)
            return None

        module_name, class_name, dependencies = spec
        from importlib import import_module

        try:
            view_class = getattr(import_module(f"devpods.ui.views.{module_name}"), class_name)
            args = [getattr(self, name) for name in dependencies]
            return view_class(*args, id=view_id)
        except Exception:
            # Named in _VIEW_SPECS and not loadable is a broken build, not a
            # missing page. Said out loud, because the menu row for it is on
            # screen and clicking it has to do something.
            logger.exception(
                "Page %r could not be built from devpods.ui.views.%s:%s",
                view_id, module_name, class_name,
            )
            return None

    # -- chrome ---------------------------------------------------------------

    def compose(self) -> ComposeResult:
        # Two rows, inside one docked container, because two widgets docked to
        # the same edge do not stack -- they overlap, and the later one paints
        # over the earlier. Measured: a `Label` docked top after `Header` took
        # row zero and the header vanished under it.
        with Vertical(id="app-header"):
            yield Header(show_clock=False)
            yield Label(self._menu_line(self._initial_domain), id="header-menu")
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

    @staticmethod
    def _menu_line(domain_id: str) -> str:
        """The header's second row: which menu you are in.

        It is in the header because the drawer can take that word off the
        screen altogether -- collapsed, the menu you are in is an icon and a
        highlight, and the column that used to spell it out is the one with no
        room left. Under `sub_title`, which is the environment root, the two
        rows read as where you are: which root, then which menu. The pages of
        the menu are the tab strip's job and are not repeated here.
        """
        domain = DOMAIN_MAP.get(domain_id)
        return f"{domain.icon}  {domain.label}" if domain else ""

    def _mark_drawer(self, collapsed: bool) -> None:
        """Tell the header how wide the column beside it is.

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
        # machine, and it is cheap: `shutil.which` plus one `podman info`. It
        # is asked for here rather than in `compose` so the first frame is not
        # waiting on a subprocess.
        self.call_after_refresh(self._update_engine_label)

    def _update_engine_label(self) -> None:
        state = self.engine.get_state()
        if state.available:
            label = f"podman {state.version}" if state.version else "podman"
        else:
            label = "podman: not found"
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

        try:
            self.query_one("#header-menu", Label).update(self._menu_line(domain_id))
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
            # A return visit. The widgets are still there, but the images, the
            # containers and the workspaces all move while you are elsewhere,
            # so entering is a fresh reading.
            if isinstance(view, DevpodsView):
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
        switcher = self.query_one("#main-content", ContentSwitcher)
        current = switcher.current or self._initial_category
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
        if isinstance(view, DevpodsView):
            view.rebuild()
        self._update_engine_label()

    def on_button_pressed(self, event: Button.Pressed) -> None:
        """One door for the button that five pages draw.

        Every page that can be empty yields a `btn-new-env`, and not one of
        them handles it: a `Button.Pressed` nobody stops arrives here, so the
        wizard has a single caller rather than five identical branches that
        could drift. The pages' own handlers still run first -- they stop only
        the buttons that are theirs.
        """
        if event.button.id == "btn-new-env":
            event.stop()
            self.action_new_environment()

    def action_new_environment(self) -> None:
        """Open the setup wizard.

        There is deliberately no guard against a second one: `n` cannot reach
        this while the wizard is up. A `ModalScreen` truncates the binding
        chain at itself (`Screen._modal_binding_chain`), so the app's own
        bindings are unreachable from inside a modal -- and the guard that
        used to be here measured **zero**, which is what sent me to read why.
        `test_a_second_n_does_not_stack_a_second_wizard` is what keeps that
        fact asserted rather than assumed.
        """
        self.push_screen(
            NewEnvironmentDialog(self.discovery, self.agent), self._environment_made
        )

    def _environment_made(self, environment: Environment | None) -> None:
        """Land on what the wizard made, or stay put if it was cancelled.

        The wizard reports the write itself -- it is the thing that did it --
        so all that is left here is the two steps only the app can take:
        making it the selected environment everywhere, and opening the page
        whose own subject is the half that is still hand-written.
        """
        if environment is None:
            return
        self.select_env(environment.name)
        self.action_nav("containerfile")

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
        for view in self.query(DevpodsView):
            method = getattr(view, hook, None)
            if method is None:
                continue
            try:
                method(*args)
            except Exception:
                logger.exception("%s.%s failed", type(view).__name__, hook)
