"""Unit tests for SettUings plugin architecture."""

import pytest
from textual.widget import Widget
from textual.widgets import Label

from settuings.core.plugin import PluginBase, PluginInfo, PluginRegistry
from settuings.ui.navigation import DOMAIN_MAP, SUBCAT_MAP, SUBCAT_TO_DOMAIN, resolve_domain_and_subcat


class DummyPlugin(PluginBase):
    info = PluginInfo(
        id="dummy_test_plugin",
        name="Dummy Plugin",
        version="0.1.0",
        domain_id="desktop",
        subcat_id="dummy_subcat",
        subcat_label="🧩  Dummy Test",
        subcat_icon="🧩",
        subcat_description="Test description",
    )

    def create_view(self, app) -> Widget:
        return Label("Dummy View", id="dummy_subcat")


def test_plugin_registration():
    registry = PluginRegistry()
    plugin = DummyPlugin()

    # Register
    assert registry.register(plugin) is True
    # Duplicate registration should return False
    assert registry.register(plugin) is False

    assert registry.get("dummy_test_plugin") is plugin
    assert plugin in registry.list_plugins()

    # Verify navigation integration
    assert "dummy_subcat" in SUBCAT_MAP
    assert SUBCAT_TO_DOMAIN["dummy_subcat"] == "desktop"

    domain_id, subcat_id = resolve_domain_and_subcat("dummy_subcat")
    assert domain_id == "desktop"
    assert subcat_id == "dummy_subcat"

    # View instantiation
    view = registry.create_view_for("dummy_subcat", app=None)
    assert isinstance(view, Label)


def test_plugin_unregistration():
    registry = PluginRegistry()
    plugin = DummyPlugin()
    registry.register(plugin)

    assert registry.unregister("dummy_test_plugin") is True
    assert registry.get("dummy_test_plugin") is None
    assert registry.unregister("nonexistent") is False


def test_builtin_waybar_discovery():
    registry = PluginRegistry()
    registry.discover_plugins()

    waybar_plugin = registry.get("waybar")
    assert waybar_plugin is not None
    assert waybar_plugin.info.name == "Waybar Taskbar"
    assert waybar_plugin.info.domain_id == "desktop"
    assert waybar_plugin.info.subcat_id == "waybar"

    # Verify navigation has waybar
    domain_id, subcat_id = resolve_domain_and_subcat("waybar")
    assert domain_id == "desktop"
    assert subcat_id == "waybar"
