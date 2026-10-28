"""Integration and UI tests for SettuiApp using Textual's test pilot."""

import sys

import pytest
from textual.widgets import ContentSwitcher, Switch
from ui_helpers import enter_view, wait_built

from settuings.ui.app import SettuiApp
from settuings.ui.widgets.display_canvas import DisplayLayoutCanvas
from settuings.ui.widgets.value_stepper import ValueStepper
from settuings.wm.mock.backend import MockWMBackend


@pytest.mark.asyncio
async def test_app_lifecycle_and_switching():
    backend = MockWMBackend()
    app = SettuiApp(wm_backend=backend, initial_category="displays")

    async with app.run_test() as pilot:
        await wait_built(app, pilot)
        # A view paints its header, then reads the system on the next refresh,
        # so its contents are one pause away rather than there on arrival.
        await pilot.pause()
        assert app.title == "settuings"
        switcher = app.query_one("#main-content", ContentSwitcher)
        assert switcher.current == "displays"

        # Check canvas is mounted
        canvas = app.query_one("#display-canvas", DisplayLayoutCanvas)
        assert canvas.selected_name == "eDP-1"

        # Switch monitor via canvas
        canvas.selected_name = "DP-1"
        await pilot.pause()
        assert canvas.selected_name == "DP-1"

        # Navigate to Window Manager view
        await enter_view(app, pilot, "wm")
        assert switcher.current == "wm"

        # Test stepper interaction in WM view
        inner_stepper = app.query_one("#stepper-gaps-inner", ValueStepper)
        old_val = inner_stepper.value
        inner_stepper.value = old_val + 2
        await pilot.pause()
        assert backend.workspaces.get_gaps().inner == int(old_val + 2)

        # Navigate to Inputs view
        await enter_view(app, pilot, "inputs")
        assert switcher.current == "inputs"

        # Navigate to Audio view
        await enter_view(app, pilot, "audio")
        assert switcher.current == "audio"

        # Toggle mute
        sw_mute = app.query_one("#sw-master-mute", Switch)
        sw_mute.value = not sw_mute.value
        await pilot.pause()
        assert app.audio_service.get_state().is_muted == sw_mute.value

        # Navigate to Network view
        await enter_view(app, pilot, "network")
        assert switcher.current == "network"

        # Navigate to Bluetooth view
        await enter_view(app, pilot, "bluetooth")
        assert switcher.current == "bluetooth"

        # Navigate to Power view
        await enter_view(app, pilot, "power")
        assert switcher.current == "power"

        # Navigate to Appearance view
        await enter_view(app, pilot, "appearance")
        assert switcher.current == "appearance"

        # Navigate to System view
        await enter_view(app, pilot, "system")
        assert switcher.current == "system"

        # Test reload action
        app.action_reload_wm()
        await pilot.pause()

        # Test System view button
        from textual.widgets import Button

        app.query_one("#btn-refresh-diag", Button).press()
        await pilot.pause()

        # Test navigate back to displays and apply changes
        await enter_view(app, pilot, "displays")
        app.query_one("#btn-apply-display", Button).press()
        await pilot.pause()

        # Test navigate to wm view and apply changes
        await enter_view(app, pilot, "wm")
        app.query_one("#btn-wm-apply", Button).press()
        await pilot.pause()

        # Test navigate to audio and click test sound
        await enter_view(app, pilot, "audio")
        app.query_one("#btn-test-sound", Button).press()
        await pilot.pause()

        # Test navigate to network and scan
        await enter_view(app, pilot, "network")
        app.query_one("#btn-scan-wifi", Button).press()
        await pilot.pause()

        # Test switching backend to mock
        app._switch_backend("mock")
        await pilot.pause()
        assert app.wm.name == "mock"
        assert switcher.current == "network"

        # Test navigate to services view and refresh
        await enter_view(app, pilot, "services")
        assert switcher.current == "services"
        app.query_one("#btn-srv-refresh", Button).press()
        await pilot.pause()

        # Test navigate to the keybindings view and refresh it
        await enter_view(app, pilot, "wm_keys")
        app.query_one("#btn-kb-refresh", Button).press()
        await pilot.pause()


@pytest.mark.asyncio
async def test_keybindings_view_layout():
    """Verify that keybinding buttons have full height and are not overlapped by DataTable."""
    backend = MockWMBackend()
    app = SettuiApp(wm_backend=backend, initial_category="wm_keys")

    async with app.run_test(size=(120, 50)) as pilot:
        await wait_built(app, pilot)
        btn_toggle = app.query_one("#btn-kb-toggle")
        # The row is whatever holds the buttons. It used to be found by an id
        # that existed only so the stylesheet could name it; the stylesheet
        # names a class now, and a test should not be the reason an id stays.
        kb_row = btn_toggle.parent
        btn_refresh = app.query_one("#btn-kb-refresh")
        table = app.query_one("#table-keybindings")

        assert kb_row.region.height == 2
        assert btn_toggle.region.height == 1
        assert btn_refresh.region.height == 1
        assert btn_refresh.region.right <= kb_row.region.right
        assert table.region.y >= kb_row.region.y + kb_row.region.height


@pytest.mark.asyncio
async def test_appearance_theme_switching():
    """Verify modern theme defaults to tokyo-night and can be switched dynamically."""
    backend = MockWMBackend()
    app = SettuiApp(wm_backend=backend, initial_category="appearance", theme="tokyo-night")

    async with app.run_test(size=(120, 50)) as pilot:
        await wait_built(app, pilot)
        assert app.theme == "tokyo-night"

        from textual.widgets import Select

        sel_tui = app.query_one("#sel-tui-theme", Select)
        sel_tui.value = "catppuccin-mocha"
        await pilot.pause()

        assert app.theme == "catppuccin-mocha"
        assert app.appearance_service.get_state().tui_theme == "catppuccin-mocha"


@pytest.mark.asyncio
async def test_button_and_preset_borders():
    """Verify all button variants and active preset chips render compact 1-line buttons without clipping."""
    from textual.widgets import Button

    backend = MockWMBackend()
    app = SettuiApp(wm_backend=backend, initial_category="displays")

    async with app.run_test(size=(120, 50)) as pilot:
        await wait_built(app, pilot)

        # 1. Selected monitor button on display canvas (primary)
        btn_mon = app.query_one("#mon-btn-eDP-1", Button)
        lines_mon = btn_mon.render_lines(btn_mon.region.at_offset((0, 0)))
        assert len(lines_mon) == 1
        assert "eDP-1" in lines_mon[0].text
        # Ensure high contrast between text fg and bg
        mon_seg = lines_mon[0]._segments[0]
        assert mon_seg.style.color != mon_seg.style.bgcolor

        # 2. Apply Changes button (success)
        btn_apply = app.query_one("#btn-apply-display", Button)
        lines_apply = btn_apply.render_lines(btn_apply.region.at_offset((0, 0)))
        assert len(lines_apply) == 1
        assert "Apply" in lines_apply[0].text

        # 3. Reset button (default)
        btn_reset = app.query_one("#btn-reset-display", Button)
        lines_reset = btn_reset.render_lines(btn_reset.region.at_offset((0, 0)))
        assert len(lines_reset) == 1
        assert "Reset" in lines_reset[0].text

        # 4. Active preset chip in display scale stepper
        stepper = app.query_one("#stepper-display-scale", ValueStepper)
        preset_btn = stepper.query(".stepper-preset-btn.active-preset").first()
        lines_preset = preset_btn.render_lines(preset_btn.region.at_offset((0, 0)))
        assert len(lines_preset) == 1
        preset_seg = lines_preset[0]._segments[0]
        assert preset_seg.style.color != preset_seg.style.bgcolor

        # 5. Keybindings view: Primary toggle. Layout view: Warning reload.
        await enter_view(app, pilot, "wm_keys")
        btn_toggle = app.query_one("#btn-kb-toggle", Button)
        lines_toggle = btn_toggle.render_lines(btn_toggle.region.at_offset((0, 0)))
        assert len(lines_toggle) == 1
        assert "Toggle" in lines_toggle[0].text

        await enter_view(app, pilot, "wm")
        btn_reload = app.query_one("#btn-wm-reload", Button)
        lines_reload = btn_reload.render_lines(btn_reload.region.at_offset((0, 0)))
        assert len(lines_reload) == 1
        assert "Reload" in lines_reload[0].text

        # 6. Navigate to Services view: Error stop button
        await enter_view(app, pilot, "services")
        btn_stop = app.query_one("#btn-srv-stop", Button)
        lines_stop = btn_stop.render_lines(btn_stop.region.at_offset((0, 0)))
        assert len(lines_stop) == 1
        assert "Stop" in lines_stop[0].text


@pytest.mark.asyncio
async def test_inputs_view_repeat_persistence_across_app_launches(tmp_path):
    """Verify that changing keyboard repeat in InputsView persists across app launches."""
    from unittest.mock import MagicMock

    from settuings.wm.sway.backend import SwayBackend
    from settuings.wm.sway.config import SwayWorkspaceManager
    from settuings.wm.sway.inputs import SwayInputsManager
    from settuings.wm.sway.ipc import SwayIPCClient
    from settuings.wm.sway.keybindings import KeybindingManager
    from settuings.wm.sway.managed import ManagedConfSet
    from settuings.wm.sway.outputs import SwayOutputsManager

    conf_dir = tmp_path / "sway" / "settuings"
    sway_config = tmp_path / "sway" / "config"
    sway_config.parent.mkdir(parents=True, exist_ok=True)
    sway_config.write_text("# sway config\n", encoding="utf-8")

    mock_ipc = MagicMock(spec=SwayIPCClient)
    mock_ipc.is_available.return_value = True
    mock_ipc.get_version.return_value = {"human_readable": "1.8.1"}
    mock_ipc.get_inputs.return_value = [
        {
            "identifier": "1:1:AT_Translated_Set_2_keyboard",
            "name": "AT Translated Set 2 keyboard",
            "type": "keyboard",
        }
    ]
    mock_ipc.run_command.return_value = [{"success": True}]

    backend = SwayBackend.__new__(SwayBackend)
    backend._ipc = mock_ipc
    backend._managed = ManagedConfSet(conf_dir=conf_dir, sway_config_path=sway_config)
    backend._outputs = SwayOutputsManager(mock_ipc, managed_conf=backend._managed.outputs)
    backend._inputs = SwayInputsManager(
        mock_ipc, managed_conf=backend._managed.inputs, sway_config_path=sway_config
    )
    backend._workspaces = SwayWorkspaceManager(
        mock_ipc, managed_conf=backend._managed.appearance, sway_config_path=sway_config
    )
    backend._keybindings = KeybindingManager(
        backend._managed.keybinds, sway_config_path=sway_config
    )

    app1 = SettuiApp(wm_backend=backend, initial_category="inputs")
    async with app1.run_test(size=(120, 50)) as pilot:
        await wait_built(app1, pilot)
        delay_stepper = app1.query_one("#stepper-kbd-delay", ValueStepper)
        rate_stepper = app1.query_one("#stepper-kbd-rate", ValueStepper)
        assert delay_stepper.value == 400.0
        assert rate_stepper.value == 30.0

        delay_stepper.value = 250.0
        rate_stepper.value = 50.0
        await pilot.pause()

    # Verify written to managed conf file
    assert backend._managed.inputs.exists()
    content = "\n".join(backend._managed.inputs.read())
    assert "repeat_delay 250" in content
    assert "repeat_rate 50" in content

    # Simulate second app launch with new backend instance
    backend2 = SwayBackend.__new__(SwayBackend)
    backend2._ipc = mock_ipc
    backend2._managed = ManagedConfSet(conf_dir=conf_dir, sway_config_path=sway_config)
    backend2._outputs = SwayOutputsManager(mock_ipc, managed_conf=backend2._managed.outputs)
    backend2._inputs = SwayInputsManager(
        mock_ipc, managed_conf=backend2._managed.inputs, sway_config_path=sway_config
    )
    backend2._workspaces = SwayWorkspaceManager(
        mock_ipc, managed_conf=backend2._managed.appearance, sway_config_path=sway_config
    )
    backend2._keybindings = KeybindingManager(
        backend2._managed.keybinds, sway_config_path=sway_config
    )

    app2 = SettuiApp(wm_backend=backend2, initial_category="inputs")
    async with app2.run_test(size=(120, 50)) as pilot:
        await wait_built(app2, pilot)
        delay_stepper2 = app2.query_one("#stepper-kbd-delay", ValueStepper)
        rate_stepper2 = app2.query_one("#stepper-kbd-rate", ValueStepper)
        assert delay_stepper2.value == 250.0
        assert rate_stepper2.value == 50.0


@pytest.mark.asyncio
async def test_inputs_view_keyboard_layout_selection():
    """Verify that keyboard layout selector is rendered and updates layout."""
    from textual.widgets import Select

    backend = MockWMBackend()
    app = SettuiApp(wm_backend=backend, initial_category="inputs")

    async with app.run_test(size=(120, 50)) as pilot:
        await wait_built(app, pilot)
        sel_layout = app.query_one("#sel-kbd-layout", Select)
        assert sel_layout.value == "us"

        sel_layout.value = "de"
        await pilot.pause()

        # Backend recorded command
        assert any("xkb_layout \"de\"" in cmd.command for cmd in backend.history)


@pytest.mark.asyncio
async def test_keybindings_hide_defaults_toggle():
    backend = MockWMBackend()
    app = SettuiApp(wm_backend=backend, initial_category="wm_keys")

    async with app.run_test(size=(120, 50)) as pilot:
        await wait_built(app, pilot)
        from textual.widgets import DataTable, Label, Switch

        table = app.query_one("#table-keybindings", DataTable)
        sw_hide = app.query_one("#sw-hide-defaults", Switch)
        lbl_count = app.query_one("#kb-count-label", Label)

        # Initially, all 12 shortcuts are shown (11 defaults + 1 managed)
        assert table.row_count == 12
        assert "11 defaults" in str(lbl_count.render())

        # Toggle hide defaults ON
        sw_hide.value = True
        await pilot.pause()

        # Now only the 1 managed shortcut is shown
        assert table.row_count == 1
        assert "11 defaults hidden" in str(lbl_count.render())

        # Toggle hide defaults OFF
        sw_hide.value = False
        await pilot.pause()
        assert table.row_count == 12


@pytest.mark.asyncio
async def test_keybindings_add_dialog():
    backend = MockWMBackend()
    app = SettuiApp(wm_backend=backend, initial_category="wm_keys")

    async with app.run_test(size=(120, 50)) as pilot:
        await wait_built(app, pilot)
        from textual.widgets import Button, DataTable, Input

        from settuings.ui.dialogs.keybinding_dialog import KeybindingDialog

        # Press Add Shortcut button
        app.query_one("#btn-kb-add", Button).press()
        await pilot.pause()

        # Verify modal screen is mounted
        assert isinstance(app.screen, KeybindingDialog)

        # Fill in new shortcut combo and action
        inp_combo = app.screen.query_one("#input-dialog-combo", Input)
        inp_action = app.screen.query_one("#input-dialog-action", Input)
        inp_desc = app.screen.query_one("#input-dialog-desc", Input)

        inp_combo.value = "Mod4+Shift+Return"
        inp_action.value = "exec kitty"
        inp_desc.value = "Launch Kitty"

        # Press save in dialog
        app.screen.query_one("#btn-dialog-save", Button).press()
        await pilot.pause()

        # Modal dismissed, new shortcut present in backend and table
        table = app.query_one("#table-keybindings", DataTable)
        bindings = backend.keybindings.read_keybindings()
        assert any(b.combo == "Mod4+Shift+Return" and b.action == "exec kitty" for b in bindings)
        assert table.row_count == 13


@pytest.mark.asyncio
async def test_keybindings_edit_and_delete_dialog():
    backend = MockWMBackend()
    app = SettuiApp(wm_backend=backend, initial_category="wm_keys")

    async with app.run_test(size=(120, 50)) as pilot:
        await wait_built(app, pilot)
        from textual.widgets import Button, DataTable, Input

        from settuings.ui.dialogs.keybinding_dialog import KeybindingDialog

        table = app.query_one("#table-keybindings", DataTable)

        # Focus table and move cursor to Mod4+d (the managed entry)
        row_keys = [str(k.value) if hasattr(k, "value") else str(k) for k in table.rows.keys()]
        mod4d_idx = row_keys.index("Mod4+d")
        table.move_cursor(row=mod4d_idx, column=0)
        await pilot.pause()

        # Click Edit Shortcut
        app.query_one("#btn-kb-edit", Button).press()
        await pilot.pause()
        assert isinstance(app.screen, KeybindingDialog)

        # Inputs should be editable and populated
        inp_action = app.screen.query_one("#input-dialog-action", Input)
        assert inp_action.disabled is False
        assert inp_action.value == "exec wofi --show drun"

        # Update action
        inp_action.value = "exec rofi -show drun"
        app.screen.query_one("#btn-dialog-save", Button).press()
        await pilot.pause()

        # Verify updated
        updated_kb = next(b for b in backend.keybindings.read_keybindings() if b.combo == "Mod4+d")
        assert updated_kb.action == "exec rofi -show drun"

        # Now delete the managed shortcut
        app.query_one("#btn-kb-delete", Button).press()
        await pilot.pause()
        assert not any(b.combo == "Mod4+d" for b in backend.keybindings.read_keybindings())


@pytest.mark.asyncio
async def test_keybindings_system_default_restrictions():
    backend = MockWMBackend()
    app = SettuiApp(wm_backend=backend, initial_category="wm_keys")

    async with app.run_test(size=(120, 50)) as pilot:
        await wait_built(app, pilot)
        from textual.widgets import Button, DataTable, Input, Switch

        from settuings.ui.dialogs.keybinding_dialog import KeybindingDialog

        table = app.query_one("#table-keybindings", DataTable)

        # Cursor at row 0: Mod4+Return (system default)
        table.move_cursor(row=0, column=0)
        await pilot.pause()

        # Attempting to delete a system default should not remove it
        app.query_one("#btn-kb-delete", Button).press()
        await pilot.pause()
        assert any(b.combo == "$mod+Return" for b in backend.keybindings.read_keybindings())

        # Click Edit on system default
        app.query_one("#btn-kb-edit", Button).press()
        await pilot.pause()
        assert isinstance(app.screen, KeybindingDialog)

        # Combo and action inputs must be disabled (settuings entries only can be edited)
        assert app.screen.query_one("#input-dialog-combo", Input).disabled is True
        assert app.screen.query_one("#input-dialog-action", Input).disabled is True

        # Toggle nop works on all!
        sw = app.screen.query_one("#sw-dialog-enabled", Switch)
        assert sw.disabled is False
        sw.value = False

        app.screen.query_one("#btn-dialog-save", Button).press()
        await pilot.pause()

        # Verify nop override was set
        b = next(b for b in backend.keybindings.read_keybindings() if b.combo == "$mod+Return")
        assert b.is_disabled is True
        assert b.action == "nop"


@pytest.mark.asyncio
async def test_new_views_navigation_and_interactions():
    backend = MockWMBackend()
    app = SettuiApp(wm_backend=backend, initial_category="displays")

    async with app.run_test(size=(120, 50)) as pilot:
        await wait_built(app, pilot)
        from textual.widgets import Button, DataTable, Input, Select

        from settuings.ui.dialogs.startup_dialog import StartupCommandDialog

        # 1. Navigate to the window manager's startup directives. These used
        # to share the Startup page with XDG autostart; they are now their own
        # page under Window Manager, and autostart is checked below.
        await enter_view(app, pilot, "wm_exec")
        # Entering a view for the first time mounts it and then reads the
        # system on the refresh after that, which is two turns, not one.
        await pilot.pause()

        sway_table = app.query_one("#table-sway-startup", DataTable)
        assert sway_table.row_count >= 2

        # Open Add Sway Command dialog
        app.query_one("#btn-sway-add", Button).press()
        await pilot.pause()
        assert isinstance(app.screen, StartupCommandDialog)

        app.screen.query_one("#input-startup-cmd", Input).value = "kitty --hold"
        app.screen.query_one("#btn-dialog-save", Button).press()
        await pilot.pause()

        assert any(e.cmd == "kitty --hold" for e in backend.startup.read_config())

        # 1b. The other half of the old Startup page: XDG autostart entries,
        # which know nothing about the compositor.
        await enter_view(app, pilot, "startup")
        await pilot.pause()
        assert app.query_one("#table-xdg-autostart", DataTable) is not None

        # 2. Navigate to Default Applications view
        await enter_view(app, pilot, "default_apps")

        sel_browser = app.query_one("#sel-role-browser", Select)
        assert sel_browser is not None
        input_downloads = app.query_one("#input-dir-XDG_DOWNLOAD_DIR", Input)
        assert input_downloads.value != ""

        app.query_one("#btn-refresh-portals", Button).press()
        await pilot.pause()

        # 3. Navigate to Shortcuts view
        await enter_view(app, pilot, "shortcuts")

        table_sc = app.query_one("#table-shortcuts", DataTable)
        assert table_sc is not None
        inp_search = app.query_one("#input-search-shortcuts", Input)
        inp_search.value = "nonexistent_query_xyz"
        await pilot.pause()
        assert table_sc.row_count == 0

        inp_search.value = ""
        await pilot.pause()
        assert table_sc.row_count >= 0


@pytest.mark.asyncio
async def test_bluetooth_view():
    backend = MockWMBackend()
    app = SettuiApp(wm_backend=backend, initial_category="bluetooth")
    # Use mock service for predictable UI data
    from settuings.services.bluetooth import BluetoothService
    app.bluetooth_service = BluetoothService(mock=True)

    async with app.run_test(size=(120, 50)) as pilot:
        await wait_built(app, pilot)
        from textual.widgets import Button, DataTable, Switch

        switcher = app.query_one("#main-content", ContentSwitcher)
        assert switcher.current == "bluetooth"

        # Check paired devices table
        bt_view = app.query_one("#bluetooth")
        table_paired = bt_view.query_one("#table-paired-devices", DataTable)
        # Remount / refresh with the mock service
        bt_view.service = app.bluetooth_service
        bt_view._refresh_tables()
        await pilot.pause()

        assert table_paired.row_count == 3

        # Check discovered table
        table_disc = bt_view.query_one("#table-discovered-devices", DataTable)
        assert table_disc.row_count == 2

        # Test scan button
        btn_scan = bt_view.query_one("#btn-bt-scan", Button)
        btn_scan.press()
        await pilot.pause()

        # Test clear stale cache button
        btn_clear_stale = bt_view.query_one("#btn-bt-clear-stale", Button)
        btn_clear_stale.press()
        await pilot.pause()
        assert table_disc.row_count == 1

        # Check that console log captured the actions
        from settuings.ui.widgets.console_log import ConsoleLogPane
        console = app.query_one("#console-log-pane", ConsoleLogPane)
        assert console.entry_count > 0
        assert console.collapsed is False

        # Test toggle console
        app.action_toggle_console()
        await pilot.pause()
        assert console.collapsed is True

        app.action_toggle_console()
        await pilot.pause()
        assert console.collapsed is False

        # Test power toggle
        sw_power = bt_view.query_one("#sw-bt-power", Switch)
        sw_power.value = False
        await pilot.pause()
        assert app.bluetooth_service.get_state().powered is False

        # Test copy console button
        btn_copy = console.query_one("#btn-console-copy", Button)
        btn_copy.press()
        await pilot.pause()
        assert app._clipboard is not None
        assert "[bluetooth]" in app._clipboard

        # Test clear console button
        btn_clear = console.query_one("#btn-console-clear", Button)
        btn_clear.press()
        await pilot.pause()
        assert console.entry_count == 0


@pytest.mark.asyncio
async def test_console_log_pane_standalone():
    import logging

    from textual.app import App, ComposeResult
    from textual.widgets import Button, RichLog

    from settuings.ui.widgets.console_log import ConsoleLogPane, TextualLogHandler

    class ConsoleTestApp(App):
        def compose(self) -> ComposeResult:
            yield ConsoleLogPane(id="test-console")

    app = ConsoleTestApp()
    async with app.run_test() as pilot:
        await wait_built(app, pilot)
        pane = app.query_one("#test-console", ConsoleLogPane)
        rich_log = pane.query_one("#console-rich-log", RichLog)

        # Test direct write_log
        pane.write_log("Informational message", level="INFO", logger_name="settuings.test")
        pane.write_log("Warning message", level="WARNING", logger_name="settuings.test")
        pane.write_log("Error message", level="ERROR", logger_name="settuings.test")
        pane.write_log("Debug message", level="DEBUG", logger_name="settuings.test")
        await pilot.pause()

        assert pane.entry_count == 4
        assert len(rich_log.lines) == 4

        # Test TextualLogHandler
        handler = TextualLogHandler(pane)
        test_logger = logging.getLogger("settuings.custom")
        test_logger.addHandler(handler)
        test_logger.setLevel(logging.INFO)
        test_logger.info("Message via logging handler")
        await pilot.pause()

        assert pane.entry_count == 5

        # Test toggle collapse button
        btn_toggle = pane.query_one("#btn-console-toggle", Button)
        assert pane.collapsed is False
        btn_toggle.press()
        await pilot.pause()
        assert pane.collapsed is True
        assert btn_toggle.label == "▲ Expand"

        btn_toggle.press()
        await pilot.pause()
        assert pane.collapsed is False
        assert btn_toggle.label == "▼ Minimize"

        # Test copy button with logs
        btn_copy = pane.query_one("#btn-console-copy", Button)
        btn_copy.press()
        await pilot.pause()
        assert app._clipboard is not None
        assert "Informational message" in app._clipboard
        assert "Message via logging handler" in app._clipboard

        # Test clear button
        btn_clear = pane.query_one("#btn-console-clear", Button)
        btn_clear.press()
        await pilot.pause()
        assert pane.entry_count == 0
        assert len(rich_log.lines) == 0

        # Test copy when empty
        btn_copy.press()
        await pilot.pause()


@pytest.mark.asyncio
async def test_startup_emits_no_notifications():
    """Verify that launching SettuiApp does not trigger cascade of mount notifications."""
    backend = MockWMBackend()
    app = SettuiApp(wm_backend=backend)
    async with app.run_test() as pilot:
        await wait_built(app, pilot)
        assert len(app._notifications) == 0, f"Expected 0 notifications on launch, got: {[n.message for n in app._notifications]}"


@pytest.mark.asyncio
async def test_audio_view_interaction():
    """Verify that switching audio devices updates volume and mute status."""
    from textual.widgets import Select
    backend = MockWMBackend()
    app = SettuiApp(wm_backend=backend, initial_category="audio")
    async with app.run_test() as pilot:
        await wait_built(app, pilot)
        select_sink = app.query_one("#sel-audio-sink", Select)
        stepper_vol = app.query_one("#stepper-master-vol", ValueStepper)

        # Initially sink-1 (volume 65)
        assert select_sink.value == "sink-1"
        assert int(stepper_vol.value) == 65

        # Switch to sink-2 (Sony WH-1000XM4 with volume 70)
        select_sink.value = "sink-2"
        await pilot.pause()

        assert app.audio_service.get_state().active_output_id == "sink-2"
        assert int(stepper_vol.value) == 70


@pytest.mark.asyncio
async def test_audio_view_app_controls():
    """Verify that app audio controls render and allow adjusting volume and mute."""
    from textual.widgets import Button, Switch

    from settuings.ui.widgets.status_card import StatusCard

    backend = MockWMBackend()
    app = SettuiApp(wm_backend=backend, initial_category="audio")
    async with app.run_test() as pilot:
        await wait_built(app, pilot)

        # 1. Section exists below input microphone
        card = app.query_one("#card-app-audio", StatusCard)
        assert card is not None
        assert card.title_text == "App Audio Controls"

        # 2. Stepper for first stream (Firefox, volume 85)
        stepper_ff = app.query_one("#stepper-app-vol-stream-1", ValueStepper)
        assert stepper_ff is not None
        assert int(stepper_ff.value) == 85

        # Adjust stream volume
        stepper_ff.value = 40
        await pilot.pause()
        assert app.audio_service.get_state().app_streams[0].volume == 40

        # Mute switch for Firefox
        sw_mute = app.query_one("#sw-app-mute-stream-1", Switch)
        assert sw_mute.value is False
        sw_mute.value = True
        await pilot.pause()
        assert app.audio_service.get_state().app_streams[0].is_muted is True

        # Refresh button
        btn_refresh = app.query_one("#btn-refresh-apps", Button)
        btn_refresh.press()
        await pilot.pause()


@pytest.mark.asyncio
async def test_audio_view_app_controls_empty():
    """Verify empty state hint when no streams are playing."""
    from textual.widgets import Label
    backend = MockWMBackend()
    app = SettuiApp(wm_backend=backend, initial_category="audio")
    app.audio_service.get_state().app_streams.clear()
    async with app.run_test() as pilot:
        await wait_built(app, pilot)
        hints = [
            str(label.render())
            for label in app.query(Label)
            if "No applications" in str(label.render())
        ]
        assert len(hints) >= 1







@pytest.mark.asyncio
async def test_displays_view_hdr_controls():
    """HDR switch and bit depth follow the selection and reach the backend."""
    from textual.widgets import Button, Select

    backend = MockWMBackend()
    app = SettuiApp(wm_backend=backend, initial_category="displays")
    async with app.run_test() as pilot:
        await wait_built(app, pilot)

        status = app.query_one("#lbl-display-hdr-status")
        sw_hdr = app.query_one("#sw-display-hdr", Switch)
        sel_depth = app.query_one("#sel-display-bitdepth", Select)

        # eDP-1 is the SDR laptop panel
        assert sw_hdr.value is False
        assert sel_depth.value == "8"
        assert sw_hdr.disabled is False
        assert "not advertised by display EDID" in str(status.content)

        # Selecting the HDR monitor refreshes the controls without notifying
        view = app.query_one("#displays")
        view.on_display_layout_canvas_selected(DisplayLayoutCanvas.Selected("DP-1"))
        await pilot.pause()
        assert sw_hdr.value is True
        assert sel_depth.value == "10"
        assert "On, 10-bit · HDR10 · BT.2020 · 400 nits" in str(status.content)

        # Turning HDR off and applying pushes both directives to the backend
        sw_hdr.value = False
        sel_depth.value = "8"
        await pilot.pause()
        app.query_one("#btn-apply-display", Button).press()
        await pilot.pause()

        dp1 = next(o for o in backend.outputs.get_outputs() if o.name == "DP-1")
        assert dp1.hdr_enabled is False
        assert dp1.render_bit_depth == "8"

        # Re-enabling HDR raises the bit depth to 10-bit on its own
        sw_hdr.value = True
        await pilot.pause()
        assert sel_depth.value == "10"


@pytest.mark.asyncio
async def test_displays_view_hdr_advisory_keeps_control_usable():
    """An advisory about the compositor is shown, but never blocks the toggle."""
    from textual.widgets import Button, Select

    backend = MockWMBackend()
    app = SettuiApp(wm_backend=backend, initial_category="displays")
    async with app.run_test() as pilot:
        await wait_built(app, pilot)

        # Stand in for Sway 1.10.1, which may not accept the hdr directive.
        backend.outputs.hdr_advisory = lambda: "may need Sway 1.11+ (running 1.10.1)"

        view = app.query_one("#displays")
        view.on_display_layout_canvas_selected(DisplayLayoutCanvas.Selected("DP-1"))
        await pilot.pause()

        status = app.query_one("#lbl-display-hdr-status")
        text = str(status.content)
        assert "HDR10 · BT.2020 · 400 nits" in text
        assert "may need Sway 1.11+ (running 1.10.1)" in text

        # Advisory only: both controls stay interactive
        sw_hdr = app.query_one("#sw-display-hdr", Switch)
        assert sw_hdr.disabled is False
        assert app.query_one("#sel-display-bitdepth", Select).disabled is False

        # And the toggle still reaches the backend
        sw_hdr.value = False
        await pilot.pause()
        app.query_one("#btn-apply-display", Button).press()
        await pilot.pause()
        dp1 = next(o for o in backend.outputs.get_outputs() if o.name == "DP-1")
        assert dp1.hdr_enabled is False


@pytest.mark.asyncio
async def test_displays_view_adaptive_sync_controls():
    """Adaptive Sync switch and status follow selection and apply to backend."""
    from textual.widgets import Button

    backend = MockWMBackend()
    app = SettuiApp(wm_backend=backend, initial_category="displays")
    async with app.run_test() as pilot:
        await wait_built(app, pilot)

        status = app.query_one("#lbl-display-adaptive-sync-status")
        sw_as = app.query_one("#sw-display-adaptive-sync", Switch)

        # eDP-1 laptop panel has adaptive_sync_status="unsupported"
        assert sw_as.value is False
        assert sw_as.disabled is False
        assert "Unsupported by display / GPU" in str(status.content)

        # Selecting DP-1 (144Hz monitor) refreshes adaptive sync status to Enabled
        view = app.query_one("#displays")
        view.on_display_layout_canvas_selected(DisplayLayoutCanvas.Selected("DP-1"))
        await pilot.pause()
        assert sw_as.value is True
        assert "Enabled" in str(status.content)

        # Turning Adaptive Sync off and applying updates the backend
        sw_as.value = False
        await pilot.pause()
        app.query_one("#btn-apply-display", Button).press()
        await pilot.pause()

        dp1 = next(o for o in backend.outputs.get_outputs() if o.name == "DP-1")
        assert dp1.adaptive_sync_enabled is False
        assert dp1.adaptive_sync_status == "disabled"
        assert "Disabled (Available)" in str(status.content)

        # Selecting HDMI-A-1 shows Disabled (Available)
        view.on_display_layout_canvas_selected(DisplayLayoutCanvas.Selected("HDMI-A-1"))
        await pilot.pause()
        assert sw_as.value is False
        assert "Disabled (Available)" in str(status.content)


@pytest.mark.asyncio
async def test_a_page_that_cannot_be_built_says_so():
    """A menu entry that leads nowhere must not be a click that does nothing.

    Every failure on the way to a page used to be swallowed by one
    `except Exception: return`: no page, no toast, no log line. The symptom was
    a tab that needed clicking twice and then showed an empty body, because the
    half-finished state of the first click changed what the second one did --
    and there was nothing anywhere to say which step had failed.
    """
    backend = MockWMBackend()
    app = SettuiApp(wm_backend=backend, initial_category="displays")

    async with app.run_test(size=(120, 40)) as pilot:
        await wait_built(app, pilot)
        switcher = app.query_one("#main-content", ContentSwitcher)

        said: list[tuple[str, str]] = []
        app.notify = lambda msg, **kw: said.append((str(msg), kw.get("severity", "")))

        # A page the menu offers and the build cannot supply: a module left out
        # of an install is the real-world shape of this.
        app_module = sys.modules["settuings.ui.app"]
        app_module._VIEW_SPECS["ghost"] = ("no_such_module", "GhostView", ())
        try:
            assert app._create_view("ghost") is None
            assert app._show_view("ghost") is False
        finally:
            del app_module._VIEW_SPECS["ghost"]

        # It said so, and it did not pretend to have gone anywhere.
        assert said, "a page that could not be built must report it"
        assert any("ghost" in msg and sev == "error" for msg, sev in said)
        assert switcher.current == "displays"


@pytest.mark.asyncio
async def test_unreadable_keybindings_are_reported_not_blank():
    """An empty shortcut table must not be how a failed read looks.

    `read_keybindings()` talks to a config file on a real machine, and the
    failure was swallowed: headings, no rows, no explanation, which reads as a
    machine with no keyboard shortcuts.
    """

    class Broken:
        def read_keybindings(self):
            raise OSError("no sway config here")

        def __getattr__(self, name):
            raise AttributeError(name)

    class BrokenKeysBackend(MockWMBackend):
        @property
        def keybindings(self):
            return Broken()

    app = SettuiApp(wm_backend=BrokenKeysBackend(), initial_category="wm_keys")

    async with app.run_test(size=(120, 40)) as pilot:
        await wait_built(app, pilot)
        await pilot.pause()

        # The page is still there -- a bad read is not a broken screen.
        view = app.query_one("#wm_keys")
        assert list(view.query("#table-keybindings"))
        assert view.query_one("#table-keybindings").row_count == 0

        # And it says why it is empty, where the counts would have been.
        label = view.query_one("#kb-count-label")
        text = str(label.content if hasattr(label, "content") else label.render())
        assert "Could not read the keybindings" in text
        assert "no sway config here" in text


@pytest.mark.asyncio
async def test_a_page_mounted_late_still_opens_on_the_first_click():
    """One click must be enough, even when the mount lands a frame later.

    `ContentSwitcher.current` raises for an id it holds no child for, and a
    mount that has not landed yet holds none. That exception used to be
    swallowed whole: the click did nothing, and the *second* click was what
    showed the page -- by then the first click's mount had landed, and the
    second click also ran `entered()`, which empties the body to rebuild it.
    A page that needs clicking twice and is then blank is this bug, so the
    mount being late is simulated here rather than waited for.
    """
    backend = MockWMBackend()
    app = SettuiApp(wm_backend=backend, initial_category="displays")

    async with app.run_test(size=(140, 40)) as pilot:
        await wait_built(app, pilot)
        switcher = app.query_one("#main-content", ContentSwitcher)

        real_mount = switcher.mount
        mounted: list[str] = []

        def late_mount(widget):
            # Lands after this call stack, exactly as a slow mount would.
            mounted.append(str(widget.id))
            app.call_after_refresh(real_mount, widget)

        switcher.mount = late_mount
        app.action_nav("wm_keys")
        for _ in range(10):
            await pilot.pause()
        switcher.mount = real_mount

        assert mounted == ["wm_keys"], "the page should have been built once"
        assert switcher.current == "wm_keys", "one click must be enough"

        view = switcher.get_child_by_id("wm_keys")
        assert view.is_built, "and it must not arrive empty"
        assert view.query_one("#table-keybindings").row_count > 0

        # The ribbon and the sidebar must agree with what is showing.
        ribbon = app.query_one("#subcat-ribbon")
        assert ribbon._current_subcat == "wm_keys"
        assert app.query_one("#btn-subcat-wm_keys").has_class("active-pill")


@pytest.mark.asyncio
async def test_keybindings_table_has_the_page_to_itself():
    """One table, no card, and the height the terminal allows.

    Every other view is a column of cards, and the collapse is how you get past
    the one you are not using. This view is a single table: wrapped in a card it
    spent a row on a title saying what the heading above it already said, two
    columns on indent, and offered a fold that could only hide the whole page --
    while the list itself showed a handful of rows in the middle of an empty
    screen.

    What is measured is that the height comes from the **terminal**, and the two
    near misses are why it is measured that way. A table as tall as its contents
    also reaches the bottom of a page that is as tall as the table, so "it fills
    the page" passes either way; and a `DataTable` left alone is 11 rows tall,
    which clears any fixed threshold a nearly empty table was supposed to fail.
    Only growing the terminal tells them apart: this table grows by exactly what
    the terminal grew, a content-sized one does not move.
    """
    from settuings.ui.widgets.status_card import StatusCard

    class OneShortcut:
        """A machine with a single keybinding, so row count cannot explain height."""

        def __init__(self, inner):
            self._inner = inner

        def read_keybindings(self):
            return list(self._inner.read_keybindings())[:1]

        def __getattr__(self, name):
            return getattr(self._inner, name)

    class SparseBackend(MockWMBackend):
        @property
        def keybindings(self):
            return OneShortcut(MockWMBackend.keybindings.fget(self))

    seen: dict[int, int] = {}
    for rows in (40, 55):
        app = SettuiApp(wm_backend=SparseBackend(), initial_category="wm_keys")
        async with app.run_test(size=(140, rows)) as pilot:
            await wait_built(app, pilot)
            await pilot.pause()

            view = app.query_one("#wm_keys")
            assert not list(view.query(StatusCard)), "this page is one table, not a card"

            body = view._body
            table = app.query_one("#table-keybindings")
            assert table.row_count == 1, "the point of this test is a nearly empty table"

            # It reaches the bottom of the page and does not spill past it, and
            # the page itself does not grow: a heading that scrolls away is a
            # table you cannot read.
            assert table.region.bottom <= body.region.bottom
            assert table.region.height >= body.region.height - 9, (
                f"table {table.region.height} of body {body.region.height}: "
                "the table is not taking the room that is left"
            )
            assert view.max_scroll_y == 0
            seen[rows] = table.region.height

    assert seen[55] - seen[40] == 15, (
        f"table was {seen[40]} tall at 40 rows and {seen[55]} at 55: its height "
        "does not come from the terminal"
    )


@pytest.mark.asyncio
async def test_responsive_wrapping_and_no_clipping_at_window_sizes():
    """Verify buttons, ribbon tabs, and long notes wrap or fit without clipping across window sizes."""
    from textual.widgets import Button, Label

    backend = MockWMBackend()
    app = SettuiApp(wm_backend=backend, initial_category="wm_keys")

    # 118x45 matches 2026-10-19_12-08-32.png where Keybindings buttons and Startup tab clipped.
    async with app.run_test(size=(118, 45)) as pilot:
        await wait_built(app, pilot)
        await pilot.pause()

        # All 5 Window Manager ribbon pills should fit within the ribbon box at 118 columns.
        pills_box = app.query_one("#ribbon-pills-box")
        for sub_id in ("displays", "inputs", "wm", "wm_keys", "wm_exec"):
            pill = app.query_one(f"#btn-subcat-{sub_id}", Button)
            assert pill.region.right <= pills_box.region.right

        # All 5 Keybindings action buttons must wrap within .actions-row rather than clip off-screen.
        btn_refresh = app.query_one("#btn-kb-refresh", Button)
        kb_row = btn_refresh.parent
        assert kb_row.region.height == 2
        for btn in kb_row.query(Button):
            assert btn.region.right <= kb_row.region.right

        # At 157x45 (matching 2026-10-19_12-08-08.png), Keybindings buttons fit on a single row.
        await pilot.resize_terminal(157, 45)
        await pilot.pause()
        assert kb_row.region.height == 1
        for btn in kb_row.query(Button):
            assert btn.region.right <= kb_row.region.right

        # Drives view note labels must take full card width and wrap multi-line text instead of clipping.
        await enter_view(app, pilot, "drives")
        await pilot.pause()
        lbl_rem = app.query_one("#lbl-removable-note", Label)
        lbl_act = app.query_one("#lbl-action-note", Label)
        lbl_rem.update(
            "[bold red]Mounting is unavailable: udisksctl is not installed. "
            "Mounting without a password goes through udisks2 and polkit; install udisks2.[/]"
        )
        lbl_act.update(
            "[bold red]udisksctl is not installed. Mounting without a password goes "
            "through udisks2 and polkit; install udisks2.[/]"
        )
        await pilot.pause()
        assert lbl_rem.region.right <= lbl_rem.parent.content_region.right
        assert lbl_rem.region.height >= 2

        await pilot.resize_terminal(118, 45)
        await pilot.pause()
        for lbl in (lbl_rem, lbl_act):
            assert lbl.region.right <= lbl.parent.content_region.right
            assert lbl.region.height >= 2
