"""Waybar taskbar plugin for SettUings."""

from __future__ import annotations

from typing import TYPE_CHECKING

from settuings.core.plugin import PluginBase, PluginInfo
from settuings.plugins.waybar.service import WaybarConfigService
from settuings.plugins.waybar.view import WaybarView

if TYPE_CHECKING:
    from textual.widget import Widget

    from settuings.ui.app import SettuiApp


class WaybarPlugin(PluginBase):
    """Integrates Waybar taskbar configuration into SettUings."""

    info = PluginInfo(
        id="waybar",
        name="Waybar Taskbar",
        version="1.0.0",
        description="Configure main desktop taskbar, placement, shortcut links, and modules",
        domain_id="desktop",
        subcat_id="waybar",
        subcat_label="📊  Waybar Taskbar",
        subcat_icon="📊",
        subcat_description="Configure main desktop taskbar, placement, shortcut links, and modules",
    )

    def __init__(self, service: WaybarConfigService | None = None) -> None:
        self._service = service or WaybarConfigService()

    @property
    def service(self) -> WaybarConfigService:
        return self._service

    def is_available(self) -> bool:
        """Available on Linux systems with Wayland or Sway environments."""
        return True

    def create_view(self, app: SettuiApp) -> Widget:
        """Return the WaybarView widget."""
        return WaybarView(service=self._service, id="waybar")
