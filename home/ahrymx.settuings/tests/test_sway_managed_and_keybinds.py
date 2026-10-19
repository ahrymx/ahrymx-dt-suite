"""Unit tests for ManagedConf and KeybindingManager adapted from SwayDesk."""

from pathlib import Path

from settuings.wm.sway.keybindings import Keybinding, KeybindingManager
from settuings.wm.sway.managed import ManagedConf, ManagedConfSet


def test_constructing_managed_conf_writes_nothing(tmp_path: Path):
    """Building these objects must not touch the user's sway config.

    `settuings --list-backends` constructs the Sway backend, which builds a
    ManagedConfSet; install.sh runs exactly that as its launcher check. Both used
    to leave an empty ~/.config/sway/settuings/ behind -- a directory no payload
    declared, so --status never mentioned it and uninstall never removed it. A
    query may not have a side effect, so the directory is made by the first
    write instead.
    """
    conf_dir = tmp_path / "sway" / "settuings"
    sway_config = tmp_path / "sway" / "config"
    sway_config.parent.mkdir(parents=True)
    sway_config.write_text("set $mod Mod4\n", encoding="utf-8")

    m = ManagedConf("settuings-outputs.conf", conf_dir)
    assert not conf_dir.exists()
    assert not m.exists()
    assert m.read() == []

    mset = ManagedConfSet(conf_dir=conf_dir, sway_config_path=sway_config)
    assert not conf_dir.exists()

    # ...and the first real write makes it, rather than failing because the
    # constructor no longer does.
    mset.outputs.write(["output eDP-1 enable"])
    assert conf_dir.is_dir()
    assert mset.outputs.read() == ["output eDP-1 enable"]


def test_managed_conf_io(tmp_path: Path):
    conf_dir = tmp_path / "settuings"
    m = ManagedConf("test.conf", conf_dir)
    assert not m.exists()

    m.write(["output eDP-1 enable", "output eDP-1 scale 1.5"])
    assert m.exists()

    lines = m.read()
    assert len(lines) == 2
    assert lines[0] == "output eDP-1 enable"
    assert lines[1] == "output eDP-1 scale 1.5"

    m.clear()
    assert m.read() == []


def test_managed_conf_set_injection(tmp_path: Path):
    conf_dir = tmp_path / "settuings"
    sway_config = tmp_path / "config"
    sway_config.write_text("# My sway config\nset $mod Mod4\n", encoding="utf-8")

    mset = ManagedConfSet(conf_dir=conf_dir, sway_config_path=sway_config)
    injected = mset.inject_includes()
    assert injected is True

    # Check content
    text = sway_config.read_text(encoding="utf-8")
    assert "include ~/.config/sway/settuings/*.conf" in text

    # Second injection is a no-op (idempotent)
    injected_again = mset.inject_includes()
    assert injected_again is False


def test_keybinding_model():
    kb = Keybinding(combo="$mod+Return", action="exec alacritty", description="Open terminal")
    assert kb.category == "Applications & Launchers"
    assert not kb.is_disabled
    assert "bindsym $mod+Return exec alacritty" == kb.serialised

    kb_nop = Keybinding(combo="$mod+d", action="nop", tag="disabled")
    assert kb_nop.is_disabled


def test_keybinding_manager(tmp_path: Path):
    conf_dir = tmp_path / "settuings"
    sway_config = tmp_path / "config"
    sway_config.write_text(
        "# Terminal\nbindsym $mod+Return exec foot\n# App launcher\nbindsym $mod+d exec wofi\n",
        encoding="utf-8",
    )

    managed_kb = ManagedConf("settuings-keybinds.conf", conf_dir)
    mgr = KeybindingManager(managed=managed_kb, sway_config_path=sway_config)

    bindings = mgr.read_keybindings()
    assert len(bindings) == 2
    combos = [b.combo for b in bindings]
    assert "$mod+Return" in combos
    assert "$mod+d" in combos

    # Disable $mod+d (writes nop override to managed conf)
    target = next(b for b in bindings if b.combo == "$mod+d")
    res = mgr.set_binding_enabled(target, False)
    assert res.success is True
    assert "nop" in res.command

    # Re-read: $mod+d is now tagged disabled
    updated = mgr.read_keybindings()
    target_updated = next(b for b in updated if b.combo == "$mod+d")
    assert target_updated.is_disabled
    assert target_updated.tag == "disabled"

    # Re-enable $mod+d (removes nop override)
    mgr.set_binding_enabled(target_updated, True)
    final_read = mgr.read_keybindings()
    target_final = next(b for b in final_read if b.combo == "$mod+d")
    assert not target_final.is_disabled

    # Custom keybinding
    mgr.set_custom_binding("$mod+p", "exec flameshot gui", "Screenshot tool")
    after_custom = mgr.read_keybindings()
    assert any(b.combo == "$mod+p" for b in after_custom)


def test_keybinding_manager_delete_and_edit(tmp_path: Path):
    conf_dir = tmp_path / "settuings"
    sway_config = tmp_path / "config"
    sway_config.write_text(
        "# Terminal\nbindsym $mod+Return exec foot\n",
        encoding="utf-8",
    )

    managed_kb = ManagedConf("settuings-keybinds.conf", conf_dir)
    mgr = KeybindingManager(managed=managed_kb, sway_config_path=sway_config)

    # 1. Add custom
    res = mgr.set_custom_binding("$mod+e", "exec thunar", "File manager")
    assert res.success is True
    bindings = mgr.read_keybindings()
    assert any(
        b.combo == "$mod+e" and b.action == "exec thunar" and b.is_settuings_managed
        for b in bindings
    )

    # 2. Edit custom (change combo and action)
    edit_res = mgr.edit_custom_binding(
        old_combo="$mod+e",
        new_combo="$mod+Shift+e",
        new_action="exec pcmanfm",
        new_description="Updated file manager",
    )
    assert edit_res.success is True
    bindings_after_edit = mgr.read_keybindings()
    assert not any(b.combo == "$mod+e" for b in bindings_after_edit)
    edited = next(b for b in bindings_after_edit if b.combo == "$mod+Shift+e")
    assert edited.action == "exec pcmanfm"
    assert edited.description == "Updated file manager"

    # 3. Delete custom
    del_res = mgr.delete_custom_binding("$mod+Shift+e")
    assert del_res.success is True
    bindings_after_del = mgr.read_keybindings()
    assert not any(b.combo == "$mod+Shift+e" for b in bindings_after_del)
    # Original system binding should still exist untouched
    assert any(b.combo == "$mod+Return" for b in bindings_after_del)


def test_sway_inputs_persistence(tmp_path: Path):
    from unittest.mock import MagicMock

    from settuings.wm.sway.inputs import SwayInputsManager
    from settuings.wm.sway.ipc import SwayIPCClient

    conf_dir = tmp_path / "settuings"
    managed_inputs = ManagedConf("settuings-inputs.conf", conf_dir)

    mock_ipc = MagicMock(spec=SwayIPCClient)
    # Sway IPC get_inputs typically does not include repeat_delay/rate
    mock_ipc.get_inputs.return_value = [
        {
            "identifier": "1:1:AT_keyboard",
            "name": "AT keyboard",
            "type": "keyboard",
        },
        {
            "identifier": "2:7:Synaptics_Touchpad",
            "name": "Synaptics Touchpad",
            "type": "touchpad",
            "libinput": {"tap": "disabled", "natural_scroll": "disabled"},
        },
    ]
    mock_ipc.run_command.return_value = [{"success": True}]

    manager = SwayInputsManager(mock_ipc, managed_conf=managed_inputs)
    # Initially none reported by IPC
    inputs = manager.get_inputs()
    assert inputs[0].repeat_delay is None
    assert inputs[0].repeat_rate is None

    # Change settings
    res = manager.set_keyboard_repeat("1:1:AT_keyboard", 250, 50)
    assert res.success is True
    res_layout = manager.set_keyboard_layout("1:1:AT_keyboard", "us")
    assert res_layout.success is True
    manager.set_tap_to_click("2:7:Synaptics_Touchpad", True)
    manager.set_natural_scroll("2:7:Synaptics_Touchpad", True)

    assert managed_inputs.exists()
    content = "\n".join(managed_inputs.read())
    assert "repeat_delay 250" in content
    assert "repeat_rate 50" in content
    assert 'xkb_layout "us"' in content
    assert "tap enabled" in content
    assert "natural_scroll enabled" in content

    # Simulate subsequent launch: new manager reads from the persisted managed conf
    new_manager = SwayInputsManager(mock_ipc, managed_conf=managed_inputs)
    loaded_inputs = new_manager.get_inputs()
    kb = next(i for i in loaded_inputs if i.type == "keyboard")
    tp = next(i for i in loaded_inputs if i.type == "touchpad")

    assert kb.repeat_delay == 250
    assert kb.repeat_rate == 50
    assert tp.tap_to_click is True
    assert tp.natural_scroll is True


def test_sway_appearance_persistence(tmp_path: Path):
    from unittest.mock import MagicMock

    from settuings.wm.sway.config import SwayWorkspaceManager
    from settuings.wm.sway.ipc import SwayIPCClient

    conf_dir = tmp_path / "settuings"
    managed_appearance = ManagedConf("settuings-appearance.conf", conf_dir)

    mock_ipc = MagicMock(spec=SwayIPCClient)
    mock_ipc.get_workspaces.return_value = []
    mock_ipc.run_command.return_value = [{"success": True}]

    wm_mgr = SwayWorkspaceManager(mock_ipc, managed_conf=managed_appearance)
    wm_mgr.set_gaps(inner=18, outer=9)
    wm_mgr.set_borders("pixel", thickness=3)
    wm_mgr.set_focus_follows_mouse("always")

    assert managed_appearance.exists()
    content = "\n".join(managed_appearance.read())
    assert "gaps inner 18" in content
    assert "gaps outer 9" in content
    assert "default_border pixel 3" in content
    assert "default_floating_border pixel 3" in content
    assert "focus_follows_mouse always" in content

    # Check mock ipc received both default and live [tiling] / [floating] border commands
    commands_executed = [c[0][0] for c in mock_ipc.run_command.call_args_list]
    assert any("default_border pixel 3" in c and "default_floating_border pixel 3" in c for c in commands_executed)
    assert any("[tiling] border pixel 3" in c for c in commands_executed)
    assert any("[floating] border pixel 3" in c for c in commands_executed)

    # Test border none
    wm_mgr.set_borders("none")
    content_none = "\n".join(managed_appearance.read())
    assert "default_border none" in content_none
    assert "default_floating_border none" in content_none

    # Simulate next launch: new workspace manager loads from settuings-appearance.conf
    new_wm_mgr = SwayWorkspaceManager(mock_ipc, managed_conf=managed_appearance)
    assert new_wm_mgr.get_gaps().inner == 18
    assert new_wm_mgr.get_gaps().outer == 9
    assert new_wm_mgr.get_borders().style == "none"
    assert new_wm_mgr.get_borders().thickness == 0
    assert new_wm_mgr.get_focus_follows_mouse() == "always"


def test_sway_config_resolution(tmp_path: Path, monkeypatch):
    from unittest.mock import MagicMock

    from settuings.wm.sway.managed import resolve_conf_dir, resolve_sway_config_path

    # Case 1: IPC returns loaded_config_file_name
    custom_conf = tmp_path / "custom_sway.conf"
    custom_conf.write_text("set $mod Mod4\n", encoding="utf-8")
    mock_ipc = MagicMock()
    mock_ipc.get_version.return_value = {"loaded_config_file_name": str(custom_conf)}

    resolved = resolve_sway_config_path(mock_ipc)
    assert resolved == custom_conf
    resolved_dir = resolve_conf_dir(resolved)
    assert resolved_dir == tmp_path / "settuings"

    # Case 2: SWAY_CONFIG environment variable
    env_conf = tmp_path / "env_sway.conf"
    env_conf.write_text("set $mod Mod4\n", encoding="utf-8")
    monkeypatch.setenv("SWAY_CONFIG", str(env_conf))
    assert resolve_sway_config_path(None) == env_conf


def test_sway_border_runtime_error_handling(tmp_path: Path):
    from unittest.mock import MagicMock

    from settuings.wm.sway.config import SwayWorkspaceManager

    conf_dir = tmp_path / "settuings"
    managed_appearance = ManagedConf("settuings-appearance.conf", conf_dir)

    mock_ipc = MagicMock()
    # When criteria border runs without any open windows, Sway returns error: "No matching node."
    def mock_run_command(cmd: str):
        if "[tiling] border" in cmd or "[floating] border" in cmd:
            return [{"success": False, "error": "No matching node."}]
        return [{"success": True}]

    mock_ipc.run_command.side_effect = mock_run_command
    wm_mgr = SwayWorkspaceManager(mock_ipc, managed_conf=managed_appearance)
    res = wm_mgr.set_borders("pixel", thickness=4)
    # Should succeed despite "No matching node." because that simply means no windows are currently open
    assert res.success is True
    assert wm_mgr.get_borders().thickness == 4



def test_appearance_and_power_settings_json_persistence(tmp_path: Path, monkeypatch):
    import settuings.core.settings_file as settings_mod
    from settuings.services.appearance import AppearanceService
    from settuings.services.power import PowerService

    # One patch, because there is one path: both services read and write the
    # same file through settuings.core.settings_file.
    settings_file = tmp_path / "settings.json"
    monkeypatch.setattr(settings_mod, "SETTINGS_PATH", settings_file)

    app_svc = AppearanceService()
    app_svc.set_tui_theme("catppuccin-latte")

    pwr_svc = PowerService(sys_power_dir=str(tmp_path / "nonexistent"))
    pwr_svc.set_screen_off_timeout(15)
    pwr_svc.set_suspend_timeout(45)

    assert settings_file.exists()

    # Re-instantiate services and check they loaded the saved settings
    new_app_svc = AppearanceService()
    assert new_app_svc.get_state().tui_theme == "catppuccin-latte"

    new_pwr_svc = PowerService(sys_power_dir=str(tmp_path / "nonexistent"))
    assert new_pwr_svc.get_state().screen_off_timeout_min == 15
    assert new_pwr_svc.get_state().suspend_timeout_min == 45
