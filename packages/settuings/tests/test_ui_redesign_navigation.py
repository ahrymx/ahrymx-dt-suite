"""Tests for the modernized 5-domain navigation, sub-category ribbon, and collapsible sections."""

import pytest
from textual.widgets import Button, ContentSwitcher
from ui_helpers import enter_view, wait_built

from settuings.ui.app import SettuiApp
from settuings.ui.widgets.status_card import StatusCard
from settuings.ui.widgets.subcat_ribbon import SubCategoryRibbon
from settuings.wm.mock.backend import MockWMBackend


@pytest.mark.asyncio
async def test_merged_domain_navigation():
    """Verify that the sidebar presents 5 merged domains and maps to active sub-categories."""
    backend = MockWMBackend()
    app = SettuiApp(wm_backend=backend, initial_category="displays")

    async with app.run_test(size=(120, 40)) as pilot:
        await wait_built(app, pilot)

        # Check initial domain is hardware and subcategory is displays
        switcher = app.query_one("#main-content", ContentSwitcher)
        assert switcher.current == "displays"

        ribbon = app.query_one("#subcat-ribbon", SubCategoryRibbon)
        assert ribbon._current_domain == "hardware"
        assert ribbon._current_subcat == "displays"

        # Navigate via subcategory ribbon button to Inputs
        btn_inputs = app.query_one("#btn-subcat-inputs", Button)
        btn_inputs.press()
        await pilot.pause()

        assert switcher.current == "inputs"
        assert ribbon._current_subcat == "inputs"

        # Navigate to Desktop domain
        await enter_view(app, pilot, "desktop")
        assert switcher.current == "appearance"
        assert ribbon._current_domain == "desktop"

        # Navigate to Window Manager subcategory within desktop
        btn_wm = app.query_one("#btn-subcat-wm", Button)
        btn_wm.press()
        await pilot.pause()
        assert switcher.current == "wm"

        # Navigate to Power/Network domain
        await enter_view(app, pilot, "power_net")
        assert switcher.current == "network"
        assert ribbon._current_domain == "power_net"

        # Navigate to Workflows domain
        await enter_view(app, pilot, "workflows")
        assert switcher.current == "startup"
        assert ribbon._current_domain == "workflows"

        # Navigate to Default Applications subcategory within workflows
        btn_def_apps = app.query_one("#btn-subcat-default_apps", Button)
        btn_def_apps.press()
        await pilot.pause()
        assert switcher.current == "default_apps"
        assert ribbon._current_domain == "workflows"
        assert ribbon._current_subcat == "default_apps"

        # Navigate to System domain
        await enter_view(app, pilot, "system_ops")
        assert switcher.current == "services"
        assert ribbon._current_domain == "system_ops"


@pytest.mark.asyncio
async def test_subcat_bracket_keybindings():
    """Verify [ and ] cycle through subcategories within active domain."""
    backend = MockWMBackend()
    app = SettuiApp(wm_backend=backend, initial_category="displays")

    async with app.run_test(size=(120, 40)) as pilot:
        await wait_built(app, pilot)
        switcher = app.query_one("#main-content", ContentSwitcher)
        assert switcher.current == "displays"

        # Next subcat in Hardware: inputs
        app.action_next_subcat()
        await pilot.pause()
        assert switcher.current == "inputs"

        # Next subcat in Hardware: audio
        app.action_next_subcat()
        await pilot.pause()
        assert switcher.current == "audio"

        # Prev subcat in Hardware: back to inputs
        app.action_prev_subcat()
        await pilot.pause()
        assert switcher.current == "inputs"


@pytest.mark.asyncio
async def test_collapsible_cards_and_toggle_all():
    """Verify that StatusCards are collapsible and toggle_collapse_all controls them."""
    backend = MockWMBackend()
    app = SettuiApp(wm_backend=backend, initial_category="wm")

    async with app.run_test(size=(120, 40)) as pilot:
        await wait_built(app, pilot)
        wm_view = app.query_one("#wm")
        cards = list(wm_view.query(StatusCard))
        assert len(cards) >= 3

        # Initially, cards are expanded (collapsed=False)
        assert all(not c.collapsed for c in cards)

        # Toggle collapse all -> should collapse all cards
        app.action_toggle_collapse_all()
        await pilot.pause()
        assert all(c.collapsed for c in cards)

        # Toggle collapse all again -> should expand all cards
        app.action_toggle_collapse_all()
        await pilot.pause()
        assert all(not c.collapsed for c in cards)

        # Test clicking a single card's toggle
        cards[0].toggle_collapsed()
        await pilot.pause()
        assert cards[0].collapsed is True
        assert cards[1].collapsed is False


@pytest.mark.asyncio
async def test_ribbon_buttons_not_cropped_and_cards_not_duplicated():
    """Verify that ribbon buttons are rendered with full height and StatusCard has no duplicate title."""
    backend = MockWMBackend()
    app = SettuiApp(wm_backend=backend, initial_category="displays")

    async with app.run_test(size=(140, 40)) as pilot:
        await wait_built(app, pilot)

        ribbon = app.query_one("#subcat-ribbon", SubCategoryRibbon)
        assert ribbon.region.height >= 4

        # Ribbon buttons must have height 3 (top border, label row, bottom border)
        btn_displays = app.query_one("#btn-subcat-displays", Button)
        assert btn_displays.region.height == 3

        from textual.geometry import Region
        crop = Region(0, 0, btn_displays.region.width, btn_displays.region.height)
        lines = btn_displays.render_lines(crop)
        assert len(lines) == 3
        # Line 1 (middle line) must contain the text label
        assert "Displays" in lines[1].text

        btn_collapse = app.query_one("#btn-toggle-collapse", Button)
        assert btn_collapse.region.height == 3
        crop_collapse = Region(0, 0, btn_collapse.region.width, btn_collapse.region.height)
        c_lines = btn_collapse.render_lines(crop_collapse)
        assert len(c_lines) == 3
        assert "Collapse" in c_lines[1].text

        # Verify StatusCard does not have duplicate border_title
        card = app.query_one("#card-display-settings", StatusCard)
        assert card.border_title is None or card.border_title == ""

