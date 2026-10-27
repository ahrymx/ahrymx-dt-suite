"""Unit tests for SettUings plugin architecture."""

from textual.widget import Widget
from textual.widgets import Label

from settuings.core.plugin import PluginBase, PluginInfo, PluginRegistry
from settuings.ui.navigation import (
    DOMAIN_MAP,
    SECTION_BACKENDS,
    SECTION_SYSTEM,
    SUBCAT_MAP,
    SUBCAT_TO_DOMAIN,
    domains_in_section,
    resolve_domain_and_subcat,
)


class DummyPlugin(PluginBase):
    info = PluginInfo(
        id="dummy_test_plugin",
        name="Dummy Plugin",
        version="0.1.0",
        domain_id="appearance",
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

    try:
        # Register
        assert registry.register(plugin) is True
        # Duplicate registration should return False
        assert registry.register(plugin) is False

        assert registry.get("dummy_test_plugin") is plugin
        assert plugin in registry.list_plugins()

        # Verify navigation integration
        assert "dummy_subcat" in SUBCAT_MAP
        assert SUBCAT_TO_DOMAIN["dummy_subcat"] == "appearance"

        domain_id, subcat_id = resolve_domain_and_subcat("dummy_subcat")
        assert domain_id == "appearance"
        assert subcat_id == "dummy_subcat"

        # View instantiation
        view = registry.create_view_for("dummy_subcat", app=None)
        assert isinstance(view, Label)
    finally:
        registry.unregister("dummy_test_plugin")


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
    # Its own row, not a tab inside somebody else's menu.
    assert waybar_plugin.info.domain_id == "waybar"
    assert waybar_plugin.info.subcat_id == "waybar"

    domain_id, subcat_id = resolve_domain_and_subcat("waybar")
    assert domain_id == "waybar"
    assert subcat_id == "waybar"

    # And the row sits in the plugins section, which is the whole point: a
    # taskbar is a program that is installed, not a part of the machine.
    assert DOMAIN_MAP["waybar"].section == SECTION_BACKENDS
    assert DOMAIN_MAP["waybar"] in domains_in_section(SECTION_BACKENDS)


def test_plugin_naming_an_existing_domain_becomes_a_tab_in_it():
    """The older arrangement still works when a plugin asks for it by name."""

    class TabPlugin(PluginBase):
        info = PluginInfo(
            id="tab_test_plugin",
            name="Tab Plugin",
            domain_id="apps",
            subcat_id="tab_subcat",
        )

        def create_view(self, app) -> Widget:
            return Label("Tab View", id="tab_subcat")

    assert PluginRegistry().register(TabPlugin()) is True
    assert resolve_domain_and_subcat("tab_subcat") == ("apps", "tab_subcat")
    assert "tab_subcat" in [s.id for s in DOMAIN_MAP["apps"].subcategories]
    # Joining a menu must not move that menu out of the section it is in.
    assert DOMAIN_MAP["apps"].section == SECTION_SYSTEM


def test_plugin_cannot_shadow_another_menus_page():
    """A domain id that is already somebody else's page is refused, not stolen.

    `resolve_domain_and_subcat` looks at domains before pages, so a domain
    called `shortcuts` would silently take `--view shortcuts` away from the
    Shortcuts page under Apps.
    """

    class ShadowPlugin(PluginBase):
        info = PluginInfo(id="shortcuts", name="Shadow Plugin")

        def create_view(self, app) -> Widget:
            return Label("Shadow View", id="shortcuts")

    registry = PluginRegistry()
    # The plugin still loads -- it is the navigation entry that is refused.
    assert registry.register(ShadowPlugin()) is True
    assert registry.get("shortcuts") is not None
    assert "shortcuts" not in DOMAIN_MAP
    assert resolve_domain_and_subcat("shortcuts") == ("apps", "shortcuts")
