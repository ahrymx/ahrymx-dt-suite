"""Main Textual application for settuings."""

from __future__ import annotations

import logging
import os
from pathlib import Path
from typing import ClassVar

from textual.app import App, ComposeResult
from textual.binding import Binding
from textual.containers import Horizontal, Vertical
from textual.css.query import NoMatches
from textual.widget import Widget
from textual.widgets import Button, ContentSwitcher, Footer, Header, Label

import settuings.ui.layouts as _layouts  # noqa: F401
from settuings.core.exceptions import WMNotAvailableError
from settuings.core.plugin import get_plugin_registry
from settuings.core.settings_file import read_setting, update_settings
from settuings.ui.navigation import (
    DOMAIN_MAP,
    DOMAINS,
    resolve_domain_and_subcat,
)
from settuings.ui.views.base import SettuingsView
from settuings.ui.widgets.console_log import ConsoleLogPane, TextualLogHandler
from settuings.ui.widgets.sidebar import Sidebar
from settuings.ui.widgets.status_card import StatusCard
from settuings.ui.widgets.subcat_ribbon import SubCategoryRibbon
from settuings.wm.base import WMBackend
from settuings.wm.registry import get_backend, list_registered_backends

logger = logging.getLogger(__name__)

CSS_PATH = Path(__file__).parent / "styles" / "settuings.tcss"

# Which service each view needs, and the module and class to build it from.
#
# A string rather than an import, so starting the app imports neither the view
# nor the service behind it. Thirteen views and twelve services used to be
# imported and constructed before the first frame, and six of those services
# queried the machine on the way up -- ten subprocesses before anything was
# drawn. Now a view costs its import the first time you open it, and nothing
# before.
_VIEW_SPECS: dict[str, tuple[str, str, tuple[str, ...]]] = {
    "displays": ("displays", "DisplaysView", ("wm",)),
    "wm": ("wm_view", "WMView", ("wm",)),
    "wm_keys": ("wm_keys", "WMKeysView", ("wm",)),
    "wm_exec": ("wm_exec", "WMExecView", ("wm",)),
    "inputs": ("inputs", "InputsView", ("wm",)),
    "audio": ("audio", "AudioView", ("audio_service",)),
    "network": ("network", "NetworkView", ("network_service",)),
    "bluetooth": ("bluetooth", "BluetoothView", ("bluetooth_service",)),
    "power": ("power", "PowerView", ("power_service",)),
    "appearance": ("appearance", "AppearanceView", ("appearance_service",)),
    "startup": ("startup", "StartupView", ("autostart_manager",)),
    "default_apps": (
        "default_apps",
        "DefaultAppsView",
        ("mime_manager", "user_dirs_manager", "portal_manager"),
    ),
    "shortcuts": ("shortcuts", "ShortcutsView", ("shortcuts_manager",)),
    "services": ("services_view", "ServicesView", ("services_manager",)),
    "pci": ("pci", "PciView", ("pci_service",)),
    "drives": ("drives", "DrivesView", ("blockdev_service",)),
    "system": ("system", "SystemView", ("system_service",)),
    "hardware": ("hardware", "HardwareView", ("system_service", "sensor_service")),
    "storage": ("storage", "StorageView", ("storage_service",)),
}

# Each service: the module it lives in, the class to build, and the attributes
# of the app to pass it. Read by the lazy descriptors below, which are the only
# place a service is built.
_SERVICE_SPECS: dict[str, tuple[str, str, tuple[str, ...]]] = {
    "audio_service": ("settuings.services.audio", "AudioService", ()),
    "network_service": ("settuings.services.network", "NetworkService", ()),
    "bluetooth_service": ("settuings.services.bluetooth", "BluetoothService", ()),
    "power_service": ("settuings.services.power", "PowerService", ()),
    "appearance_service": ("settuings.services.appearance", "AppearanceService", ()),
    "services_manager": ("settuings.services.services", "UserServicesManager", ()),
    "autostart_manager": ("settuings.services.autostart", "XdgAutostartManager", ()),
    "mime_manager": ("settuings.services.xdg_mime", "MimeManager", ()),
    "user_dirs_manager": ("settuings.services.xdg_mime", "UserDirsManager", ()),
    "portal_manager": ("settuings.services.xdg_mime", "PortalManager", ()),
    "shortcuts_manager": ("settuings.services.shortcuts", "ShortcutManager", ()),
    "system_service": ("settuings.services.system", "SystemService", ("wm",)),
    "sensor_service": ("settuings.services.sensors", "SensorService", ()),
    "storage_service": ("settuings.services.storage", "StorageService", ()),
    "pci_service": ("settuings.services.pci", "PciService", ()),
    "blockdev_service": ("settuings.services.blockdev", "BlockDeviceService", ()),
}


def _saved_tui_theme() -> str | None:
    """The TUI theme the user last chose, or None if they never chose one.

    Read straight from our settings file. Going through AppearanceService for
    it would mean discovering every GTK theme on disk and asking gsettings for
    the colour scheme, before the app has drawn anything, to learn one string.
    """
    return read_setting("tui_theme", expect=str)


def _battery_is_present() -> bool:
    """Whether this machine has a system battery, read straight from sysfs.

    The sidebar needs this to decide whether to offer a Power entry, and it
    needs it during compose. Asking PowerService would build it and run its
    whole probe -- powerprofilesctl, the idle daemon, the saved timeouts -- for
    one boolean, on a machine where the user may never open Power at all. Four
    file reads answer the same question.

    `scope: Device` is how the kernel labels a battery that belongs to a
    peripheral, such as a wireless mouse, which is not what the sidebar is
    asking about.
    """
    try:
        for entry in sorted(Path("/sys/class/power_supply").iterdir()):
            try:
                if (entry / "type").read_text(encoding="utf-8").strip() != "Battery":
                    continue
                scope = entry / "scope"
                if scope.exists() and scope.read_text(encoding="utf-8").strip() == "Device":
                    continue
                return True
            except OSError:
                continue
    except OSError:
        return False
    return False


class _LazyService:
    """A service built on first use, and replaceable by assignment.

    Assignment matters: a test puts a different instance in place
    (`app.bluetooth_service = BluetoothService(mock=True)`), and does it before
    the view that reads it exists. Deletion matters for the same reason from
    the other side -- see `__delete__`.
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
        """Forget the instance, so the next read builds a fresh one.

        For a service whose answers depend on something that has changed --
        `system_service` after the WM backend is swapped -- this is how to say
        "that one is stale" without naming the class here and importing it.
        """
        obj.__dict__.pop(self._slot, None)


class SettuiApp(App):
    """Textual TUI for system settings with pluggable window manager backends."""

    TITLE = "settuings"
    theme = "tokyo-night"
    CSS_PATH = CSS_PATH

    BINDINGS: ClassVar[list[Binding]] = [
        Binding("q", "quit", "Quit", show=True),
        Binding("r", "reload_wm", "Reload WM", show=True),
        Binding("m", "toggle_backend", "Toggle Backend", show=True),
        Binding("e", "toggle_collapse_all", "Toggle Sections", show=True),
        Binding("grave", "toggle_console", "Console Log", show=False),
        Binding("ctrl+b", "toggle_sidebar", "Toggle Sidebar", show=False),
        Binding("[", "prev_subcat", "Prev Tab", show=False),
        Binding("]", "next_subcat", "Next Tab", show=False),
        # 1-9: one key per row of the left column, in the order they appear.
        # Plugin rows are deliberately not bound: which ones exist depends on
        # what is installed, so a fixed key would mean something different on
        # two machines.
        Binding("1", "nav('window_manager')", "Window Manager", show=False),
        Binding("2", "nav('appearance')", "Appearance", show=False),
        Binding("3", "nav('audio')", "Audio", show=False),
        Binding("4", "nav('network')", "Network", show=False),
        Binding("5", "nav('bluetooth')", "Bluetooth", show=False),
        Binding("6", "nav('power')", "Power", show=False),
        Binding("7", "nav('services')", "Services", show=False),
        Binding("8", "nav('apps')", "Apps", show=False),
        Binding("9", "nav('system')", "Diagnostics", show=False),
    ]

    # Every service is built on first use. Opening Displays must not cost a
    # Bluetooth probe, and until this was a descriptor it did: the constructor
    # built all eleven, six of which queried the machine on the way up.
    audio_service = _LazyService()
    network_service = _LazyService()
    bluetooth_service = _LazyService()
    power_service = _LazyService()
    appearance_service = _LazyService()
    services_manager = _LazyService()
    autostart_manager = _LazyService()
    mime_manager = _LazyService()
    user_dirs_manager = _LazyService()
    portal_manager = _LazyService()
    shortcuts_manager = _LazyService()
    system_service = _LazyService()
    sensor_service = _LazyService()
    storage_service = _LazyService()
    pci_service = _LazyService()
    blockdev_service = _LazyService()

    def __init__(
        self,
        wm_backend: WMBackend | None = None,
        preferred_wm: str | None = None,
        initial_category: str = "displays",
        theme: str | None = None,
        sidebar_collapsed: bool | None = None,
        console_collapsed: bool | None = None,
    ) -> None:
        super().__init__()
        self.preferred_wm = preferred_wm or os.environ.get("SETTUINGS_WM")
        self.wm = wm_backend or get_backend(self.preferred_wm, fallback_to_mock=True)

        # The saved TUI theme is the one thing that must be known before the
        # first frame, since it decides what that frame looks like. It is read
        # from our own settings file rather than through AppearanceService,
        # which would also go and ask gsettings about GTK themes.
        self.theme = theme or os.environ.get("SETTUINGS_THEME") or _saved_tui_theme() or "tokyo-night"

        self._sidebar_collapsed = (
            sidebar_collapsed
            if sidebar_collapsed is not None
            else (read_setting("sidebar_collapsed", default=False, expect=bool) or False)
        )
        self._console_collapsed = (
            console_collapsed
            if console_collapsed is not None
            else (read_setting("console_collapsed", default=False, expect=bool) or False)
        )

        # Plugins register navigation entries, so discovery has to happen before
        # the sidebar and ribbon are composed. It imports; it does not query.
        self.plugin_registry = get_plugin_registry()
        self.plugin_registry.discover_plugins()

        domain_id, subcat_id = resolve_domain_and_subcat(initial_category)
        self._initial_domain = domain_id
        self._initial_category = subcat_id
        # Which page each menu was last on, so coming back to a menu returns to
        # where you were in it. Seeded from the domains themselves, which is
        # what makes a plugin's own row remembered too -- this used to be five
        # literal pairs, and a sixth menu was simply not in it.
        self._domain_active_subcat: dict[str, str] = {
            domain.id: domain.subcategories[0].id for domain in DOMAINS
        }
        self._domain_active_subcat[domain_id] = subcat_id
        # Pages that were a frame early once. See _show_view.
        self._shown_late: set[str] = set()
        self._update_app_title()

    def _update_app_title(self) -> None:
        main_wm, _ = Sidebar._parse_wm_name(self.wm.display_name)
        self.sub_title = f"System Settings  •  {main_wm}"

    @staticmethod
    def _menu_line(domain_id: str) -> str:
        """The header's second row: which menu you are in."""
        domain = DOMAIN_MAP.get(domain_id)
        if not domain:
            return ""
        if domain.label.startswith(domain.icon):
            return domain.label
        return f"{domain.icon}  {domain.label}"

    def _create_view(self, view_id: str) -> Widget | None:
        """Build one view, importing its module and its services on the way.

        A view is built the first time it is opened and kept afterwards, so this
        runs at most once per view per session. `_VIEW_SPECS` names what each
        one needs; `wm` is the backend itself and the rest are lazy services,
        which is why reading them here is what builds them.
        """
        spec = _VIEW_SPECS.get(view_id)
        if spec is not None:
            module_name, class_name, dependencies = spec
            from importlib import import_module

            try:
                view_class = getattr(
                    import_module(f"settuings.ui.views.{module_name}"), class_name
                )
                args = [getattr(self, name) for name in dependencies]
                return view_class(*args, id=view_id)
            except Exception:
                # Named in _VIEW_SPECS and not loadable is a broken build, not
                # a missing page: a module left out of an install, a service
                # this app does not have. Said out loud, because the menu
                # entry for it is on screen and clicking it has to do
                # something -- it used to do nothing at all, silently.
                logger.exception(
                    "Page %r is in the menu but could not be built from "
                    "settuings.ui.views.%s:%s",
                    view_id, module_name, class_name,
                )
                return None

        try:
            plugin_view = self.plugin_registry.create_view_for(view_id, self)
        except Exception:
            logger.exception("Plugin page %r could not be built", view_id)
            return None
        if plugin_view is not None:
            return plugin_view
        return None

    def compose(self) -> ComposeResult:
        with Vertical(id="app-header"):
            yield Header(show_clock=False)
            yield Label(self._menu_line(self._initial_domain), id="header-menu")
        yield Sidebar(
            current_category=self._initial_category,
            has_battery=_battery_is_present(),
            wm_name=self.wm.display_name,
            collapsed=self._sidebar_collapsed,
            id="app-sidebar",
        )
        with Vertical(id="right-window"):
            yield SubCategoryRibbon(
                initial_category=self._initial_category,
                backends=list_registered_backends(),
                active_backend=self.wm.name,
                id="subcat-ribbon",
            )
            initial_view = self._create_view(self._initial_category)
            with ContentSwitcher(initial=self._initial_category, id="main-content"):
                if initial_view is not None:
                    yield initial_view
            yield ConsoleLogPane(collapsed=self._console_collapsed, id="console-log-pane")
        with Horizontal(id="app-footer"):
            yield Footer(id="footer-keys")
            console_chevron = "▲ Console" if self._console_collapsed else "▼ Console"
            yield Button(console_chevron, id="btn-footer-console")

    def on_sidebar_category_selected(self, event: Sidebar.CategorySelected) -> None:
        self.action_nav(event.category_id)

    def on_sub_category_ribbon_sub_category_selected(
        self, event: SubCategoryRibbon.SubCategorySelected
    ) -> None:
        # A tab names the page it is: never the menu's remembered one.
        self.action_nav(event.subcategory_id, exact=True)

    def on_sub_category_ribbon_backend_selected(
        self, event: SubCategoryRibbon.BackendSelected
    ) -> None:
        self._switch_backend(event.backend_name)

    def on_sub_category_ribbon_toggle_collapse_requested(
        self, event: SubCategoryRibbon.ToggleCollapseRequested
    ) -> None:
        self.action_toggle_collapse_all()

    def action_nav(self, category_id: str, exact: bool = False) -> None:
        """Navigate to a menu or to one page of it.

        `exact` is the difference between the two intents that arrive here, and
        it has to be passed because the id alone cannot carry it. A sidebar row
        means *that menu, where I left it*; a tab, an arrow key or a retry
        means *that page*. They look identical whenever a domain shares its id
        with one of its own pages -- `system` the menu holds `system` the
        Overview tab -- and without `exact` the remembered-page branch wins, so
        clicking Overview re-opened Hardware and Overview became unreachable.

        That sharing is deliberate (navigation.py, rule 2) and `--view system`
        depends on it, so the ambiguity is resolved here rather than by
        renaming the page. Every single-page menu is one new tab away from the
        same bug, which is why this is a parameter and not a special case for
        Diagnostics.
        """
        domain_id, subcat_id = resolve_domain_and_subcat(category_id)
        if not exact and category_id in DOMAIN_MAP:
            subcat_id = self._domain_active_subcat.get(domain_id, subcat_id)
        else:
            self._domain_active_subcat[domain_id] = subcat_id

        if not self._show_view(subcat_id):
            # The chrome is deliberately left alone: a highlighted tab whose
            # page never appeared is the symptom that cost an afternoon.
            return

        try:
            sidebar = self.query_one("#app-sidebar", Sidebar)
            sidebar.select_category(domain_id)
            sidebar._current_category = subcat_id
        except Exception:
            pass

        try:
            ribbon = self.query_one("#subcat-ribbon", SubCategoryRibbon)
            ribbon.update_active(domain_id, subcat_id)
        except Exception:
            pass

        try:
            self.query_one("#header-menu", Label).update(self._menu_line(domain_id))
        except Exception:
            pass

    def _show_view(self, view_id: str) -> bool:
        """Put `view_id` on screen, building it if this is its first visit.

        Returns whether it is now the page being shown. Every failure here used
        to be swallowed by one `except Exception: return`, which is how a page
        that could not be built became a click that did nothing: no page, no
        message, no log line, and a second click behaving differently from the
        first because the half-finished state of the first was still lying
        around. Each step now says which one it was, to the log the Console Log
        pane shows and to the user.
        """
        try:
            switcher = self.query_one("#main-content", ContentSwitcher)
        except Exception:
            logger.exception("No content area to show %r in", view_id)
            return False

        # Asking for the view that is already showing is not entering it. The
        # sidebar and the ribbon both report a selection more than once while
        # the app settles, and `select_category` below reports one back, so
        # this runs several times for the same screen -- and a view must not
        # re-read the system because a highlight moved.
        if switcher.current == view_id:
            return True

        try:
            view = switcher.get_child_by_id(view_id)
        except NoMatches:
            # First visit: the view reads the system from its own mount.
            view_widget = self._create_view(view_id)
            if view_widget is None:
                self.notify(
                    f"The {view_id} page could not be opened. See the console log.",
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
            # A return visit. The widgets are still there, but what they say
            # may not be true any more -- the volume, the access points, the
            # running units all move while you are elsewhere -- so entering is
            # a fresh reading.
            if isinstance(view, SettuingsView):
                view.entered()

        try:
            switcher.current = view_id
        except Exception:
            # ContentSwitcher raises NoMatches for an id it holds no child for,
            # and a mount that has not landed yet holds none -- so this is a
            # page that exists and is one frame early. Ask again after the next
            # refresh, rather than letting the click have done nothing: a
            # second click was what used to make such a page appear, because by
            # then the mount from the first had landed. That is the whole shape
            # of "it needs double-clicking, and then it is empty" -- the second
            # click also hit `entered()`, which empties the body to rebuild it.
            #
            # Once per page. A page that cannot be shown on the second attempt
            # is broken rather than early, and has to say so.
            if view_id not in self._shown_late:
                self._shown_late.add(view_id)
                logger.info(
                    "The %r page was not ready to show; trying again next frame", view_id
                )
                self.call_after_refresh(self.action_nav, view_id, True)
                return False
            logger.exception("Built the %r page but could not show it", view_id)
            self.notify(f"The {view_id} page could not be shown", severity="error")
            return False
        self._shown_late.discard(view_id)
        return True

    def action_toggle_collapse_all(self) -> None:
        """Toggle collapsed state of all StatusCards in the current view."""
        switcher = self.query_one("#main-content", ContentSwitcher)
        if not switcher.current:
            return
        try:
            current_view = switcher.query_one(f"#{switcher.current}")
            cards = list(current_view.query(StatusCard))
            if not cards:
                # A page can have no cards: Keybindings is one table with the
                # page to itself. The button is in the ribbon either way, so it
                # says why it did nothing rather than appearing to be broken.
                self.notify("This page has no sections to collapse", severity="information")
                return
            any_expanded = any(not card.collapsed for card in cards)
            target_collapsed = any_expanded
            for card in cards:
                card.collapsed = target_collapsed
            ribbon = self.query_one("#subcat-ribbon", SubCategoryRibbon)
            ribbon.update_collapse_button(target_collapsed)
            status_str = "Collapsed all sections" if target_collapsed else "Expanded all sections"
            self.notify(status_str, severity="information")
        except Exception:
            pass

    def action_prev_subcat(self) -> None:
        switcher = self.query_one("#main-content", ContentSwitcher)
        cur = switcher.current or "displays"
        domain_id, _ = resolve_domain_and_subcat(cur)
        domain = DOMAIN_MAP.get(domain_id)
        if not domain:
            return
        subcats = [s.id for s in domain.subcategories]
        idx = subcats.index(cur) if cur in subcats else 0
        new_subcat = subcats[(idx - 1) % len(subcats)]
        self.action_nav(new_subcat, exact=True)

    def action_next_subcat(self) -> None:
        switcher = self.query_one("#main-content", ContentSwitcher)
        cur = switcher.current or "displays"
        domain_id, _ = resolve_domain_and_subcat(cur)
        domain = DOMAIN_MAP.get(domain_id)
        if not domain:
            return
        subcats = [s.id for s in domain.subcategories]
        idx = subcats.index(cur) if cur in subcats else 0
        new_subcat = subcats[(idx + 1) % len(subcats)]
        self.action_nav(new_subcat, exact=True)

    def action_reload_wm(self) -> None:
        res = self.wm.workspaces.reload_config()
        if res.success:
            self.notify(f"Reloaded {self.wm.display_name} config", severity="information")
        else:
            self.notify(f"Reload error: {res.error}", severity="error")

    def action_toggle_backend(self) -> None:
        target = "sway" if self.wm.name == "mock" else "mock"
        self._switch_backend(target)

    def _switch_backend(self, target_backend: str) -> None:
        try:
            new_wm = get_backend(target_backend, fallback_to_mock=(target_backend == "mock"))
            self.wm = new_wm
            # Its answers are about the old compositor. Dropping it rather than
            # replacing it keeps the import on first use: if no view wants it,
            # nothing rebuilds it.
            del self.system_service
            self._update_app_title()

            # Whichever views are mounted take the new backend. Asking the
            # widgets rather than naming four ids means a view that grows a
            # dependency on the backend is covered by having the hook, and a
            # view the user has never opened is not built just to be told.
            self._tell_views("update_wm_backend", self.wm)
            self._tell_views("update_system_service", self.system_service)
            try:
                self.query_one("#app-sidebar", Sidebar).update_wm_name(self.wm.display_name)
            except Exception:
                pass
            try:
                self.query_one("#subcat-ribbon", SubCategoryRibbon).update_backend(self.wm.name)
            except Exception:
                pass

            self.notify(
                f"Switched WM Backend to: {self.wm.display_name}",
                severity="information",
            )
        except WMNotAvailableError as e:
            self.notify(f"Cannot switch backend: {e}", severity="warning")
        except Exception as e:
            self.notify(f"Error switching backend: {e}", severity="error")

    def _tell_views(self, hook: str, *args: object) -> None:
        """Call `hook(*args)` on every mounted view that has one."""
        for view in self.query(SettuingsView):
            method = getattr(view, hook, None)
            if method is None:
                continue
            try:
                method(*args)
            except Exception:
                logger.exception("%s.%s failed", type(view).__name__, hook)

    def _mark_drawer(self, collapsed: bool) -> None:
        """Tell the header and views how wide the column beside them is."""
        try:
            self.screen.set_class(collapsed, "-drawer")
        except Exception:
            pass
        try:
            self.query_one(SubCategoryRibbon).update_collapse_button()
        except Exception:
            pass

    def on_mount(self) -> None:
        self._mark_drawer(self._sidebar_collapsed)
        try:
            console_pane = self.query_one("#console-log-pane", ConsoleLogPane)
            self._log_handler = TextualLogHandler(console_pane)
            root_logger = logging.getLogger("settuings")
            root_logger.setLevel(logging.INFO)
            root_logger.addHandler(self._log_handler)
            logger.info("SettUings initialized • WM: %s", self.wm.display_name)
        except Exception:
            self._log_handler = None

    def on_unmount(self) -> None:
        if getattr(self, "_log_handler", None):
            try:
                logging.getLogger("settuings").removeHandler(self._log_handler)
            except Exception:
                pass

    def on_sidebar_collapse_toggled(self, event: Sidebar.CollapseToggled) -> None:
        self._sidebar_collapsed = event.collapsed
        self._mark_drawer(event.collapsed)
        update_settings({"sidebar_collapsed": event.collapsed})

    def action_toggle_sidebar(self) -> None:
        """Collapse the menu column to icons, or open it again."""
        try:
            self.query_one("#app-sidebar", Sidebar).toggle_collapsed()
        except Exception:
            pass

    def on_console_log_pane_collapse_toggled(
        self, event: ConsoleLogPane.CollapseToggled
    ) -> None:
        self._console_collapsed = event.collapsed
        update_settings({"console_collapsed": event.collapsed})
        try:
            btn = self.query_one("#btn-footer-console", Button)
            btn.label = "▲ Console" if event.collapsed else "▼ Console"
        except Exception:
            pass

    def on_button_pressed(self, event: Button.Pressed) -> None:
        if event.button.id == "btn-footer-console":
            event.stop()
            self.action_toggle_console()

    def action_toggle_console(self) -> None:
        """Toggle the console log pane between minimized and expanded."""
        try:
            pane = self.query_one("#console-log-pane", ConsoleLogPane)
            pane.toggle_collapse()
        except Exception:
            pass

