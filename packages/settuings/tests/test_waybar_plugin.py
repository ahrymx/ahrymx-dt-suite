"""Unit tests for Waybar plugin backend service and view."""

from unittest.mock import MagicMock, patch

import pytest
from textual.app import App, ComposeResult
from ui_helpers import wait_built

from settuings.plugins.waybar import WaybarPlugin
from settuings.plugins.waybar.service import WaybarConfigService
from settuings.plugins.waybar.view import WaybarView


def test_waybar_service_read_defaults(tmp_path):
    nonexistent = tmp_path / "does_not_exist.jsonc"
    service = WaybarConfigService(target_config_path=nonexistent)
    state = service.get_state()

    assert state.position == "top"
    assert state.height == 38
    assert state.floating is True
    assert state.show_settuings_launcher is True
    assert state.show_workspaces is True
    assert state.show_clock is True
    assert state.show_hardware is True
    assert state.clock_format_24h is True


def test_waybar_service_read_and_save(tmp_path):
    cfg_file = tmp_path / "config.jsonc"
    initial_content = """// Initial test config
    {
        "position": "top",
        "height": 30,
        "margin-top": 0,
        "margin-left": 0,
        "modules-left": ["custom/settuings"],
        "modules-center": ["clock"],
        "modules-right": ["network", "pulseaudio"],
        "clock": {
            "format": "󰥔 {:%I:%M %p}"
        }
    }
    """
    cfg_file.write_text(initial_content, encoding="utf-8")

    service = WaybarConfigService(target_config_path=cfg_file)
    state = service.get_state()

    assert state.position == "top"
    assert state.height == 30
    assert state.floating is False
    assert state.clock_format_24h is False
    assert state.show_settuings_launcher is True
    assert state.show_workspaces is False
    assert state.show_hardware is False

    # Modify state
    state.position = "bottom"
    state.height = 38
    state.floating = True
    state.clock_format_24h = True
    state.show_workspaces = True
    state.show_hardware = True
    state.show_battery = True

    ok, msg = service.save_state(state)
    assert ok is True
    assert "Saved configuration" in msg

    # Re-read and verify persistence
    reloaded_state = service.get_state()
    assert reloaded_state.position == "bottom"
    assert reloaded_state.height == 38
    assert reloaded_state.floating is True
    assert reloaded_state.clock_format_24h is True
    assert reloaded_state.show_workspaces is True
    assert reloaded_state.show_hardware is True
    assert reloaded_state.show_battery is True


def test_waybar_service_save_to_new_target_path(tmp_path):
    target = tmp_path / "custom_config_dir" / "config.jsonc"
    service = WaybarConfigService(target_config_path=target)

    state = service.get_state()
    state.height = 36
    ok, msg = service.save_state(state)

    assert ok is True
    assert str(target) in msg
    assert target.is_file()
    assert (tmp_path / "custom_config_dir" / "style.css").is_file()
    assert (tmp_path / "custom_config_dir" / "scripts" / "cpu-sensors.py").is_file()
    assert (tmp_path / "custom_config_dir" / "config").is_symlink()


def test_waybar_service_save_breaks_symlink_to_repo(tmp_path):
    template = tmp_path / "repo_template.jsonc"
    template.write_text('{"height": 30}', encoding="utf-8")
    template_mtime_before = template.stat().st_mtime

    user_cfg = tmp_path / "user_dir" / "config.jsonc"
    user_cfg.parent.mkdir(parents=True, exist_ok=True)
    user_cfg.symlink_to(template)

    service = WaybarConfigService(target_config_path=user_cfg)
    state = service.get_state()
    state.height = 42

    ok, msg = service.save_state(state)
    assert ok is True
    assert str(user_cfg) in msg
    assert user_cfg.is_file()
    assert not user_cfg.is_symlink()
    assert template.stat().st_mtime == template_mtime_before



def test_waybar_service_reload(monkeypatch):
    service = WaybarConfigService()

    with patch("subprocess.run") as mock_run:
        mock_run.return_value = MagicMock(returncode=0, stdout="")
        ok, msg = service.reload_waybar()
        assert ok is True
        assert "SIGUSR2" in msg


def test_waybar_service_is_running(monkeypatch):
    service = WaybarConfigService()

    with patch("subprocess.run") as mock_run:
        mock_run.return_value = MagicMock(returncode=0, stdout="active\n")
        assert service.is_running() is True


def test_waybar_plugin_instance():
    plugin = WaybarPlugin()
    assert plugin.info.id == "waybar"
    assert plugin.info.name == "Waybar Taskbar"
    assert plugin.is_available() is True


@pytest.mark.asyncio
async def test_waybar_view_mount(tmp_path):
    cfg_file = tmp_path / "config.jsonc"
    service = WaybarConfigService(target_config_path=cfg_file)

    class TestApp(App):
        def compose(self) -> ComposeResult:
            yield WaybarView(service=service)

    app = TestApp()
    async with app.run_test() as pilot:
        await wait_built(app, pilot)
        await pilot.pause()  # the view reads its config on the refresh after mount
        view = app.query_one(WaybarView)
        assert view is not None
        assert app.query_one("#sel-position") is not None
        assert app.query_one("#sw-floating") is not None
        assert app.query_one("#stepper-height") is not None
        assert app.query_one("#sw-mod-hardware") is not None
        assert app.query_one("#sw-mod-wf-record") is not None
        assert app.query_one("#btn-save-reload") is not None


def test_waybar_service_wf_record_toggle(tmp_path):
    cfg_file = tmp_path / "config.jsonc"
    service = WaybarConfigService(target_config_path=cfg_file)

    # Defaults have show_wf_record = True
    state = service.get_state()
    assert state.show_wf_record is True

    # Save with show_wf_record = False
    state.show_wf_record = False
    ok, _ = service.save_state(state)
    assert ok is True

    # Re-read and ensure custom/wf-record is absent
    reloaded = service.get_state()
    assert reloaded.show_wf_record is False
    raw = service.read_raw_dict()
    assert "custom/wf-record" not in raw.get("modules-right", [])

    # Save with show_wf_record = True
    state.show_wf_record = True
    ok, _ = service.save_state(state)
    assert ok is True

    # Re-read and ensure custom/wf-record is present
    reloaded2 = service.get_state()
    assert reloaded2.show_wf_record is True
    raw2 = service.read_raw_dict()
    assert "custom/wf-record" in raw2.get("modules-right", [])
    assert "custom/wf-record" in raw2
    assert raw2["custom/wf-record"]["exec"] == "wf-record-yad --waybar"


@pytest.mark.asyncio
async def test_settuings_app_with_waybar_view():
    from settuings.ui.app import SettuiApp

    app = SettuiApp(preferred_wm="mock", initial_category="waybar")
    async with app.run_test():
        view = app.query_one(WaybarView)
        assert view is not None
        assert view.id == "waybar"

