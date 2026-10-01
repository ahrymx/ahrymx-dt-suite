"""Main Textual application for settuings."""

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
from textual.widgets import ContentSwitcher, Footer, Header

from settuings.core.exceptions import WMNotAvailableError
from settuings.core.plugin import get_plugin_registry
from settuings.services.appearance import AppearanceService
from settuings.services.audio import AudioService
from settuings.services.autostart import XdgAutostartManager
from settuings.services.bluetooth import BluetoothService
from settuings.services.network import NetworkService
from settuings.services.power import PowerService
from settuings.services.services import UserServicesManager
from settuings.services.shortcuts import ShortcutManager
from settuings.services.system import SystemService
from settuings.services.xdg_mime import MimeManager, PortalManager, UserDirsManager
from settuings.ui.navigation import (
    DOMAIN_MAP,
    resolve_domain_and_subcat,
)
from settuings.ui.views.appearance import AppearanceView
from settuings.ui.views.audio import AudioView
from settuings.ui.views.bluetooth import BluetoothView
from settuings.ui.views.default_apps import DefaultAppsView
from settuings.ui.views.displays import DisplaysView
from settuings.ui.views.inputs import InputsView
from settuings.ui.views.network import NetworkView
from settuings.ui.views.power import PowerView
from settuings.ui.views.services_view import ServicesView
from settuings.ui.views.shortcuts import ShortcutsView
from settuings.ui.views.startup import StartupView
from settuings.ui.views.system import SystemView
from settuings.ui.views.wm_view import WMView
from settuings.ui.widgets.console_log import ConsoleLogPane, TextualLogHandler
from settuings.ui.widgets.sidebar import Sidebar
from settuings.ui.widgets.status_card import StatusCard
from settuings.ui.widgets.subcat_ribbon import SubCategoryRibbon
from settuings.wm.base import WMBackend
from settuings.wm.registry import get_backend

logger = logging.getLogger(__name__)

CSS_PATH = Path(__file__).parent / "styles" / "settuings.tcss"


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
        Binding("grave", "toggle_console", "Console Log", show=True),
        Binding("[", "prev_subcat", "Prev Tab", show=False),
        Binding("]", "next_subcat", "Next Tab", show=False),
        # 1-5 Domain navigation
        Binding("1", "nav('hardware')", "Hardware", show=False),
        Binding("2", "nav('desktop')", "Desktop", show=False),
        Binding("3", "nav('power_net')", "Power/Net", show=False),
        Binding("4", "nav('workflows')", "Workflows", show=False),
        Binding("5", "nav('system_ops')", "System", show=False),
        # Direct view navigation
        Binding("6", "nav('power')", "Power", show=False),
        Binding("7", "nav('appearance')", "Appearance", show=False),
        Binding("8", "nav('startup')", "Startup", show=False),
        Binding("9", "nav('services')", "Services", show=False),
        Binding("0", "nav('system')", "System", show=False),
    ]

    def __init__(
        self,
        wm_backend: WMBackend | None = None,
        preferred_wm: str | None = None,
        initial_category: str = "displays",
        theme: str | None = None,
    ) -> None:
        super().__init__()
        self.preferred_wm = preferred_wm or os.environ.get("SETTUINGS_WM")
        self.wm = wm_backend or get_backend(self.preferred_wm, fallback_to_mock=True)

        # Initialize generic system services
        self.audio_service = AudioService()
        self.network_service = NetworkService()
        self.bluetooth_service = BluetoothService()
        self.power_service = PowerService()
        self.appearance_service = AppearanceService()
        self.services_manager = UserServicesManager()
        self.autostart_manager = XdgAutostartManager()
        self.mime_manager = MimeManager()
        self.user_dirs_manager = UserDirsManager()
        self.portal_manager = PortalManager()
        self.shortcuts_manager = ShortcutManager()

        saved_tui_theme = self.appearance_service.get_state().tui_theme
        self.theme = theme or os.environ.get("SETTUINGS_THEME") or saved_tui_theme or "tokyo-night"
        self.system_service = SystemService(self.wm)

        # Initialize plugin system
        self.plugin_registry = get_plugin_registry()
        self.plugin_registry.discover_plugins()

        domain_id, subcat_id = resolve_domain_and_subcat(initial_category)
        self._initial_category = subcat_id
        self._domain_active_subcat: dict[str, str] = {
            "hardware": "displays",
            "desktop": "appearance",
            "power_net": "network",
            "workflows": "startup",
            "system_ops": "services",
        }
        self._domain_active_subcat[domain_id] = subcat_id
        self._update_app_title()

    def _update_app_title(self) -> None:
        self.sub_title = f"System Settings  •  {self.wm.display_name}"

    def _create_view(self, view_id: str) -> Widget | None:
        if view_id == "displays":
            return DisplaysView(self.wm, id="displays")
        elif view_id == "wm":
            return WMView(self.wm, id="wm")
        elif view_id == "inputs":
            return InputsView(self.wm, id="inputs")
        elif view_id == "audio":
            return AudioView(self.audio_service, id="audio")
        elif view_id == "network":
            return NetworkView(self.network_service, id="network")
        elif view_id == "bluetooth":
            return BluetoothView(self.bluetooth_service, id="bluetooth")
        elif view_id == "power":
            return PowerView(self.power_service, id="power")
        elif view_id == "appearance":
            return AppearanceView(self.appearance_service, id="appearance")
        elif view_id == "startup":
            return StartupView(self.wm, self.autostart_manager, id="startup")
        elif view_id == "default_apps":
            return DefaultAppsView(
                self.mime_manager, self.user_dirs_manager, self.portal_manager, id="default_apps"
            )
        elif view_id == "shortcuts":
            return ShortcutsView(self.shortcuts_manager, id="shortcuts")
        elif view_id == "services":
            return ServicesView(self.services_manager, id="services")
        elif view_id == "system":
            return SystemView(self.system_service, id="system")

        plugin_view = self.plugin_registry.create_view_for(view_id, self)
        if plugin_view is not None:
            return plugin_view
        return None

    def compose(self) -> ComposeResult:
        yield Header(show_clock=True)
        has_bat = self.power_service.get_state().battery_present
        yield Sidebar(
            current_category=self._initial_category,
            has_battery=has_bat,
            wm_name=self.wm.display_name,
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
            yield ConsoleLogPane(id="console-log-pane")
        yield Footer()

    def on_sidebar_category_selected(self, event: Sidebar.CategorySelected) -> None:
        self.action_nav(event.category_id)

    def on_sub_category_ribbon_sub_category_selected(
        self, event: SubCategoryRibbon.SubCategorySelected
    ) -> None:
        self.action_nav(event.subcategory_id)

    def on_sub_category_ribbon_toggle_collapse_requested(
        self, event: SubCategoryRibbon.ToggleCollapseRequested
    ) -> None:
        self.action_toggle_collapse_all()

    def action_nav(self, category_id: str) -> None:
        domain_id, subcat_id = resolve_domain_and_subcat(category_id)
        if category_id in DOMAIN_MAP:
            subcat_id = self._domain_active_subcat.get(domain_id, subcat_id)
        else:
            self._domain_active_subcat[domain_id] = subcat_id

        try:
            switcher = self.query_one("#main-content", ContentSwitcher)
            try:
                switcher.get_child_by_id(subcat_id)
            except NoMatches:
                view_widget = self._create_view(subcat_id)
                if view_widget is not None:
                    switcher.mount(view_widget)
            switcher.current = subcat_id
        except Exception:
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

    def action_toggle_collapse_all(self) -> None:
        """Toggle collapsed state of all StatusCards in the current view."""
        switcher = self.query_one("#main-content", ContentSwitcher)
        if not switcher.current:
            return
        try:
            current_view = switcher.query_one(f"#{switcher.current}")
            cards = list(current_view.query(StatusCard))
            if not cards:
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
        self.action_nav(new_subcat)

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
        self.action_nav(new_subcat)

    def action_reload_wm(self) -> None:
        res = self.wm.workspaces.reload_config()
        if res.success:
            self.notify(f"Reloaded {self.wm.display_name} config", severity="information")
        else:
            self.notify(f"Reload error: {res.error}", severity="error")

    def action_toggle_backend(self) -> None:
        target = "sway" if self.wm.name == "mock" else "mock"
        self._switch_backend(target)

    def on_system_view_backend_switch_requested(
        self, event: SystemView.BackendSwitchRequested
    ) -> None:
        self._switch_backend(event.target_backend)

    def _switch_backend(self, target_backend: str) -> None:
        try:
            new_wm = get_backend(target_backend, fallback_to_mock=(target_backend == "mock"))
            self.wm = new_wm
            self.system_service = SystemService(self.wm)
            self._update_app_title()

            try:
                self.query_one("#displays", DisplaysView).update_wm_backend(self.wm)
            except Exception:
                pass
            try:
                self.query_one("#wm", WMView).update_wm_backend(self.wm)
            except Exception:
                pass
            try:
                self.query_one("#inputs", InputsView).update_wm_backend(self.wm)
            except Exception:
                pass
            try:
                self.query_one("#startup", StartupView).update_wm_backend(self.wm)
            except Exception:
                pass
            try:
                self.query_one("#system", SystemView).update_system_service(self.system_service)
            except Exception:
                pass
            try:
                self.query_one("#app-sidebar", Sidebar).update_wm_name(self.wm.display_name)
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

    def on_mount(self) -> None:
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

    def action_toggle_console(self) -> None:
        """Toggle the console log pane between minimized and expanded."""
        try:
            pane = self.query_one("#console-log-pane", ConsoleLogPane)
            pane.toggle_collapse()
        except Exception:
            pass

