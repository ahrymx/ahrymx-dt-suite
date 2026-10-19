"""Plugin abstraction and discovery system for settuings."""

from __future__ import annotations

import abc
import importlib.util
import logging
from dataclasses import dataclass
from pathlib import Path
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from textual.widget import Widget

    from settuings.ui.app import SettuiApp

logger = logging.getLogger(__name__)

USER_PLUGINS_DIR = Path("~/.config/settuings/plugins").expanduser()


@dataclass(frozen=True)
class PluginInfo:
    """Plugin metadata descriptor.

    A plugin gets **its own row in the left column**, under PLUGINS & BACKENDS,
    which is the point of that section: what a plugin configures is not part of
    the machine, it is a program that happens to be installed. `domain_id` is
    therefore the plugin's own id by default.

    Naming an *existing* domain in `domain_id` still works and means the older
    thing: add this page as one more tab inside that menu.
    """

    id: str
    name: str
    version: str = "1.0.0"
    description: str = ""
    domain_id: str = ""
    domain_label: str = ""
    subcat_id: str = ""
    subcat_label: str = ""
    subcat_icon: str = "🧩"
    subcat_description: str = ""

    def __post_init__(self) -> None:
        if not self.domain_id:
            object.__setattr__(self, "domain_id", self.id)
        if not self.subcat_id:
            object.__setattr__(self, "subcat_id", self.id)
        if not self.subcat_label:
            # No icon: a page's label is drawn as a tab, and tabs are text only
            # so that five of them fit. The icon goes on the sidebar row below.
            object.__setattr__(self, "subcat_label", self.name)
        if not self.domain_label:
            object.__setattr__(self, "domain_label", f"{self.subcat_icon}  {self.name}")


class PluginBase(abc.ABC):
    """Abstract Base Class for SettUings plugins."""

    info: PluginInfo

    def is_available(self) -> bool:
        """Check if this plugin can run in the current environment."""
        return True

    @abc.abstractmethod
    def create_view(self, app: SettuiApp) -> Widget:
        """Instantiate and return the Textual View for this plugin."""
        raise NotImplementedError

    def on_load(self, app: SettuiApp) -> None:
        """Called when plugin is loaded into the application."""
        pass

    def on_unload(self, app: SettuiApp) -> None:
        """Called when plugin is unloaded or app shuts down."""
        pass


class PluginRegistry:
    """Registry managing plugin discovery, registration, and view creation."""

    def __init__(self) -> None:
        self._plugins: dict[str, PluginBase] = {}

    def register(self, plugin: PluginBase) -> bool:
        """Register a plugin instance and attach its subcategory into navigation."""
        p_id = plugin.info.id
        if p_id in self._plugins:
            logger.debug("Plugin %s is already registered.", p_id)
            return False

        from settuings.ui import navigation as nav
        from settuings.ui.navigation import (
            DOMAIN_MAP,
            SECTION_BACKENDS,
            DomainCategory,
            SubCategory,
            register_domain,
            register_subcat,
        )

        self._plugins[p_id] = plugin
        info = plugin.info
        subcat = SubCategory(
            id=info.subcat_id,
            label=info.subcat_label,
            icon=info.subcat_icon,
            description=info.subcat_description or info.description,
        )

        if info.domain_id in DOMAIN_MAP:
            # An explicit, existing domain: the plugin asked to be one more tab
            # inside a menu that is already there.
            register_subcat(info.domain_id, subcat)
        else:
            register_domain(
                DomainCategory(
                    id=info.domain_id,
                    label=info.domain_label,
                    icon=info.subcat_icon,
                    subtitle=info.description,
                    section=SECTION_BACKENDS,
                    subcategories=[subcat],
                )
            )

        # The postcondition, not the return value of whichever call ran. Both
        # registration calls refuse work that is already done, and navigation is
        # module-global while a registry is not -- so a second registry asking
        # for the same plugin gets False from a call that has nothing to do and
        # is nonetheless correctly registered. What matters is whether the menu
        # now points at this plugin's page.
        claimed = nav.SUBCAT_TO_DOMAIN.get(info.subcat_id) == info.domain_id
        if not claimed:
            # Registration still stands -- the plugin is loaded and its view can
            # be built by id -- but nothing in the menu points at it, so say so
            # rather than shipping a plugin that silently never appears.
            logger.warning(
                "Plugin %s has no navigation entry: id %r is already taken",
                p_id,
                info.domain_id,
            )
        logger.info("Registered plugin: %s (%s)", info.name, p_id)
        return True

    def unregister(self, plugin_id: str) -> bool:
        """Unregister a plugin."""
        if plugin_id in self._plugins:
            del self._plugins[plugin_id]
            return True
        return False

    def get(self, plugin_id: str) -> PluginBase | None:
        return self._plugins.get(plugin_id)

    def list_plugins(self) -> list[PluginBase]:
        return list(self._plugins.values())

    def create_view_for(self, view_id: str, app: SettuiApp) -> Widget | None:
        """Find a plugin providing view_id and instantiate its view."""
        for plugin in self._plugins.values():
            if plugin.info.subcat_id == view_id or plugin.info.id == view_id:
                return plugin.create_view(app)
        return None

    def discover_plugins(self) -> None:
        """Discover built-in and user plugins."""
        # 1. Built-in plugins
        try:
            from settuings.plugins.waybar import WaybarPlugin

            self.register(WaybarPlugin())
        except Exception as exc:
            logger.debug("Built-in WaybarPlugin discovery error: %s", exc)

        # 2. User plugins from ~/.config/settuings/plugins/*.py
        if USER_PLUGINS_DIR.is_dir():
            for p_file in sorted(USER_PLUGINS_DIR.glob("*.py")):
                if p_file.name.startswith(("_", ".")):
                    continue
                try:
                    spec = importlib.util.spec_from_file_location(
                        f"settuings_ext_{p_file.stem}", p_file
                    )
                    if spec and spec.loader:
                        mod = importlib.util.module_from_spec(spec)
                        spec.loader.exec_module(mod)
                        for attr in dir(mod):
                            obj = getattr(mod, attr)
                            if (
                                isinstance(obj, type)
                                and issubclass(obj, PluginBase)
                                and obj is not PluginBase
                            ):
                                self.register(obj())
                except Exception as exc:
                    logger.warning("Failed to load user plugin %s: %s", p_file, exc)


# Global singleton instance
_registry = PluginRegistry()


def get_plugin_registry() -> PluginRegistry:
    return _registry
