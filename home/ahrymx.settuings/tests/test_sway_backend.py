"""Unit tests for Sway backend modules (outputs, inputs, config, backend)."""

from unittest.mock import MagicMock

from settuings.core.models import OutputApplyConfig
from settuings.wm.sway.backend import SwayBackend
from settuings.wm.sway.config import SwayWorkspaceManager
from settuings.wm.sway.inputs import SwayInputsManager
from settuings.wm.sway.ipc import SwayIPCClient
from settuings.wm.sway.outputs import SwayOutputsManager


def test_sway_outputs_parsing():
    mock_ipc = MagicMock(spec=SwayIPCClient)
    mock_ipc.get_outputs.return_value = [
        {
            "name": "eDP-1",
            "make": "BOE",
            "model": "0x0934",
            "serial": "0x00000000",
            "active": True,
            "primary": True,
            "scale": 1.25,
            "transform": "normal",
            "current_mode": {"width": 1920, "height": 1080, "refresh": 60000},
            "rect": {"x": 0, "y": 0, "width": 1920, "height": 1080},
            "modes": [
                {"width": 1920, "height": 1080, "refresh": 60000},
                {"width": 1600, "height": 900, "refresh": 60000},
            ],
            "focused": True,
        }
    ]

    manager = SwayOutputsManager(mock_ipc)
    outputs = manager.get_outputs()

    assert len(outputs) == 1
    out = outputs[0]
    assert out.name == "eDP-1"
    assert out.scale == 1.25
    assert out.current_mode is not None
    assert out.current_mode.width == 1920
    assert out.current_mode.refresh_rate == 60.0
    assert len(out.available_modes) == 2


def test_sway_outputs_apply_config():
    mock_ipc = MagicMock(spec=SwayIPCClient)
    mock_ipc.run_command.return_value = [{"success": True}]
    manager = SwayOutputsManager(mock_ipc)

    cfg = OutputApplyConfig(
        name="DP-1",
        enabled=True,
        width=2560,
        height=1440,
        refresh_rate=144.0,
        scale=1.5,
        pos_x=1920,
        pos_y=0,
        transform="normal",
    )
    res = manager.apply_output_config(cfg)
    assert res.success is True

    # Verify command sent to IPC
    mock_ipc.run_command.assert_called_once()
    cmd = mock_ipc.run_command.call_args[0][0]
    assert "output DP-1 enable" in cmd
    assert "output DP-1 mode 2560x1440@144.0Hz" in cmd
    assert "output DP-1 scale 1.50" in cmd
    assert "output DP-1 pos 1920 0" in cmd


def test_sway_inputs_parsing_and_commands():
    mock_ipc = MagicMock(spec=SwayIPCClient)
    mock_ipc.get_inputs.return_value = [
        {
            "identifier": "2:7:SynPS/2_Synaptics_TouchPad",
            "name": "SynPS/2 Synaptics TouchPad",
            "type": "touchpad",
            "libinput": {
                "tap": "enabled",
                "natural_scroll": "disabled",
                "accel_speed": 0.25,
            },
        },
        {
            "identifier": "1:1:AT_Translated_Set_2_keyboard",
            "name": "AT Translated Set 2 keyboard",
            "type": "keyboard",
            "repeat_delay": 500,
            "repeat_rate": 33,
            "xkb_layout_names": ["English (US)"],
            "xkb_active_layout_name": "English (US)",
        },
    ]
    mock_ipc.run_command.return_value = [{"success": True}]

    manager = SwayInputsManager(mock_ipc)
    inputs = manager.get_inputs()
    assert len(inputs) == 2
    assert inputs[0].type == "touchpad"
    assert inputs[0].tap_to_click is True
    assert inputs[0].natural_scroll is False

    # Test setting tap to click
    res = manager.set_tap_to_click("2:7:SynPS/2_Synaptics_TouchPad", False)
    assert res.success is True
    mock_ipc.run_command.assert_called_with('input "2:7:SynPS/2_Synaptics_TouchPad" tap disabled')

    # Test setting keyboard repeat
    res = manager.set_keyboard_repeat("1:1:AT_Translated_Set_2_keyboard", 300, 40)
    assert res.success is True
    call_arg = mock_ipc.run_command.call_args[0][0]
    assert "repeat_delay 300" in call_arg
    assert "repeat_rate 40" in call_arg
    assert "seat * keyboard_grouping smart" in call_arg

    # Test setting keyboard layout
    res = manager.set_keyboard_layout("1:1:AT_Translated_Set_2_keyboard", "us")
    assert res.success is True
    call_arg_layout = mock_ipc.run_command.call_args[0][0]
    assert 'input "type:keyboard" xkb_layout "us"' in call_arg_layout
    assert "seat * keyboard_grouping none" in call_arg_layout
    assert "seat * keyboard_grouping smart" in call_arg_layout


def test_sway_workspace_manager():
    mock_ipc = MagicMock(spec=SwayIPCClient)
    mock_ipc.get_workspaces.return_value = [
        {
            "num": 1,
            "name": "1",
            "visible": True,
            "focused": True,
            "urgent": False,
            "output": "eDP-1",
        },
        {
            "num": 2,
            "name": "2",
            "visible": False,
            "focused": False,
            "urgent": False,
            "output": "eDP-1",
        },
    ]
    mock_ipc.run_command.return_value = [{"success": True}]

    manager = SwayWorkspaceManager(mock_ipc)
    ws = manager.get_workspaces()
    assert len(ws) == 2
    assert ws[0].focused is True

    # Test setting gaps
    res = manager.set_gaps(inner=15, outer=8)
    assert res.success is True
    call_arg = mock_ipc.run_command.call_args[0][0]
    assert "gaps inner all set 15" in call_arg
    assert "gaps outer all set 8" in call_arg

    # Test reload
    res = manager.reload_config()
    assert res.success is True
    mock_ipc.run_command.assert_called_with("reload")

    # Test setting borders
    res_borders = manager.set_borders(style="pixel", thickness=3)
    assert res_borders.success is True
    assert manager.get_borders().style == "pixel"
    assert manager.get_borders().thickness == 3
    # Check commands executed: default_border + default_floating_border, and live [tiling] / [floating] border
    calls = [c[0][0] for c in mock_ipc.run_command.call_args_list]
    assert any("default_border pixel 3" in c and "default_floating_border pixel 3" in c for c in calls)
    assert any("[tiling] border pixel 3" in c for c in calls)
    assert any("[floating] border pixel 3" in c for c in calls)

    # Test setting focus follows mouse
    res_focus = manager.set_focus_follows_mouse("no")
    assert res_focus.success is True
    assert manager.get_focus_follows_mouse() == "no"
    calls = [c[0][0] for c in mock_ipc.run_command.call_args_list]
    assert any("focus_follows_mouse no" in c for c in calls)

    # Test setting focus follows mouse with fallback reload on failure
    def mock_fail_focus(cmd: str):
        if "focus_follows_mouse" in cmd:
            return [{"success": False, "error": "Unknown command"}]
        return [{"success": True}]

    mock_ipc.run_command.side_effect = mock_fail_focus
    res_fallback = manager.set_focus_follows_mouse("always")
    assert res_fallback.success is True
    assert "reload" in res_fallback.command
    assert manager.get_focus_follows_mouse() == "always"


def test_sway_backend_instantiation():
    backend = SwayBackend()
    assert backend.name == "sway"
    assert "Sway" in backend.display_name


def _hdr_sysfs(tmp_path, connector="card1-DP-1", hdr=True):
    """Build a fake DRM sysfs tree with (or without) an HDR-capable EDID."""
    from tests.test_edid import _colorimetry_block, _cta_block, _edid, _hdr_metadata_block

    drm = tmp_path / "drm"
    conn = drm / connector
    conn.mkdir(parents=True)
    blocks = [_colorimetry_block(0xC0 if hdr else 0x00)]
    if hdr:
        blocks.append(_hdr_metadata_block(0x05, 0x01, bytes([0x53, 0x53, 0x2E])))
    (conn / "edid").write_bytes(_edid(_cta_block(*blocks)))
    return drm


def _ipc_for_version(major=1, minor=11, patch=0):
    mock_ipc = MagicMock(spec=SwayIPCClient)
    mock_ipc.get_version.return_value = {"major": major, "minor": minor, "patch": patch}
    mock_ipc.run_command.return_value = [{"success": True}]
    return mock_ipc


def test_hdr_capability_comes_from_edid_not_the_compositor(tmp_path):
    """An HDR10 panel reads as HDR10 even on a Sway that never mentions HDR."""
    mock_ipc = _ipc_for_version(1, 10, 1)
    mock_ipc.get_outputs.return_value = [
        {
            "name": "DP-1",
            "make": "LG Electronics",
            "active": True,
            "current_mode": {"width": 3440, "height": 1440, "refresh": 100000},
            "rect": {"x": 0, "y": 0, "width": 3440, "height": 1440},
        }
    ]
    manager = SwayOutputsManager(mock_ipc, drm_root=_hdr_sysfs(tmp_path))
    out = manager.get_outputs()[0]

    assert out.hdr_supported is True
    assert out.hdr_eotfs == ["HDR10"]
    assert out.hdr_bt2020 is True
    assert out.hdr_max_luminance_nits == 302
    assert out.hdr_enabled is False
    assert out.hdr_label == "Off · HDR10 · BT.2020 · 302 nits"

    # The control is advisory-only on older Sway: the command is still attempted.
    assert manager.supports_hdr is True
    assert manager.supports_render_bit_depth is True
    assert manager.hdr_advisory() == "may need Sway 1.11+ (running 1.10.1)"

    assert manager.set_output_hdr("DP-1", True).success is True
    assert mock_ipc.run_command.call_args[0][0] == "output DP-1 hdr on"


def test_hdr_unknown_when_edid_unreadable(tmp_path):
    mock_ipc = _ipc_for_version()
    mock_ipc.get_outputs.return_value = [{"name": "DP-9", "active": True}]
    manager = SwayOutputsManager(mock_ipc, drm_root=tmp_path / "empty")
    out = manager.get_outputs()[0]

    assert out.hdr_supported is None
    assert out.hdr_label == "Off · display capability unknown (no EDID)"


def test_hdr_state_read_from_compositor(tmp_path):
    mock_ipc = _ipc_for_version()
    mock_ipc.get_outputs.return_value = [
        {"name": "DP-1", "active": True, "hdr": "on", "render_bit_depth": 10}
    ]
    manager = SwayOutputsManager(mock_ipc, drm_root=_hdr_sysfs(tmp_path))
    out = manager.get_outputs()[0]

    assert out.hdr_enabled is True
    assert out.render_bit_depth == "10"
    assert out.hdr_label == "On, 10-bit · HDR10 · BT.2020 · 302 nits"


def test_hdr_enabled_implies_capability_when_edid_says_otherwise(tmp_path):
    """A panel actively scanning out HDR is capable, whatever its EDID claims."""
    mock_ipc = _ipc_for_version()
    mock_ipc.get_outputs.return_value = [{"name": "DP-1", "active": True, "hdr": True}]
    manager = SwayOutputsManager(mock_ipc, drm_root=_hdr_sysfs(tmp_path, hdr=False))
    assert manager.get_outputs()[0].hdr_supported is True


def test_sway_outputs_hdr_commands(tmp_path):
    mock_ipc = _ipc_for_version()
    manager = SwayOutputsManager(mock_ipc, drm_root=_hdr_sysfs(tmp_path))
    assert manager.supports_hdr is True

    assert manager.set_output_hdr("DP-1", True).success is True
    assert mock_ipc.run_command.call_args[0][0] == "output DP-1 hdr on"

    assert manager.set_output_hdr("DP-1", False).success is True
    assert mock_ipc.run_command.call_args[0][0] == "output DP-1 hdr off"

    assert manager.set_output_render_bit_depth("DP-1", "10").success is True
    assert mock_ipc.run_command.call_args[0][0] == "output DP-1 render_bit_depth 10"


def test_apply_config_sends_hdr_as_its_own_command(tmp_path):
    """HDR is never chained: an unknown sub-command would fail the whole batch."""
    mock_ipc = _ipc_for_version()
    manager = SwayOutputsManager(mock_ipc, drm_root=_hdr_sysfs(tmp_path))

    cfg = OutputApplyConfig(name="DP-1", enabled=True, hdr=True, render_bit_depth="10")
    assert manager.apply_output_config(cfg).success is True

    batch, hdr_cmd = (call[0][0] for call in mock_ipc.run_command.call_args_list)
    assert "output DP-1 render_bit_depth 10" in batch
    assert "hdr" not in batch
    assert hdr_cmd == "output DP-1 hdr on"


def test_apply_config_reports_a_refused_hdr_without_losing_the_rest(tmp_path):
    """A compositor that rejects HDR must not make the other changes look failed."""
    mock_ipc = _ipc_for_version(1, 10, 1)
    mock_ipc.run_command.side_effect = [
        [{"success": True}],
        [{"success": False, "error": "Invalid output subcommand: hdr."}],
    ]
    manager = SwayOutputsManager(mock_ipc, drm_root=_hdr_sysfs(tmp_path))

    res = manager.apply_output_config(
        OutputApplyConfig(name="DP-1", enabled=True, scale=1.0, hdr=True)
    )
    assert res.success is False
    assert "display settings applied" in (res.error or "")
    assert "Invalid output subcommand: hdr." in (res.error or "")

    batch = mock_ipc.run_command.call_args_list[0][0][0]
    assert "output DP-1 scale 1.00" in batch


def test_sway_persist_managed_config_includes_hdr(tmp_path):
    mock_ipc = _ipc_for_version()
    mock_ipc.get_outputs.return_value = [
        {
            "name": "DP-1",
            "active": True,
            "hdr": True,
            "render_bit_depth": 10,
            "current_mode": {"width": 3840, "height": 2160, "refresh": 144000},
            "rect": {"x": 0, "y": 0, "width": 3840, "height": 2160},
        }
    ]
    managed = MagicMock()
    manager = SwayOutputsManager(
        mock_ipc, managed_conf=managed, drm_root=_hdr_sysfs(tmp_path)
    )
    manager.persist_managed_config()

    line = managed.write.call_args[0][0][0]
    assert "render_bit_depth 10" in line
    assert "hdr on" in line


def test_sway_outputs_adaptive_sync_parsing(tmp_path):
    mock_ipc = _ipc_for_version()
    mock_ipc.get_outputs.return_value = [
        {"name": "DP-1", "active": True, "adaptive_sync_status": "enabled"},
        {"name": "DP-2", "active": True, "adaptive_sync_status": "disabled"},
        {"name": "eDP-1", "active": True, "adaptive_sync_status": "unsupported"},
    ]
    manager = SwayOutputsManager(mock_ipc, drm_root=tmp_path / "empty")
    outputs = manager.get_outputs()

    assert outputs[0].adaptive_sync_status == "enabled"
    assert outputs[0].adaptive_sync_enabled is True
    assert outputs[0].adaptive_sync_supported is True
    assert outputs[0].adaptive_sync_label == "Enabled"

    assert outputs[1].adaptive_sync_status == "disabled"
    assert outputs[1].adaptive_sync_enabled is False
    assert outputs[1].adaptive_sync_supported is True
    assert outputs[1].adaptive_sync_label == "Disabled (Available)"

    assert outputs[2].adaptive_sync_status == "unsupported"
    assert outputs[2].adaptive_sync_enabled is False
    assert outputs[2].adaptive_sync_supported is False
    assert outputs[2].adaptive_sync_label == "Unsupported by display / GPU"


def test_sway_outputs_adaptive_sync_commands(tmp_path):
    mock_ipc = _ipc_for_version()
    manager = SwayOutputsManager(mock_ipc, drm_root=tmp_path / "empty")
    assert manager.supports_adaptive_sync is True

    assert manager.set_output_adaptive_sync("DP-1", True).success is True
    assert mock_ipc.run_command.call_args[0][0] == "output DP-1 adaptive_sync on"

    assert manager.set_output_adaptive_sync("DP-1", False).success is True
    assert mock_ipc.run_command.call_args[0][0] == "output DP-1 adaptive_sync off"


def test_apply_config_sends_adaptive_sync_and_reports_refusal(tmp_path):
    mock_ipc = _ipc_for_version()
    mock_ipc.run_command.side_effect = [
        [{"success": True}],
        [{"success": False, "error": "Failed to set adaptive sync"}],
    ]
    manager = SwayOutputsManager(mock_ipc, drm_root=tmp_path / "empty")

    res = manager.apply_output_config(
        OutputApplyConfig(name="eDP-1", enabled=True, scale=1.0, adaptive_sync=True)
    )
    assert res.success is False
    assert "display settings applied" in (res.error or "")
    assert "Adaptive Sync was refused" in (res.error or "")
    assert "Failed to set adaptive sync" in (res.error or "")

    batch, as_cmd = (call[0][0] for call in mock_ipc.run_command.call_args_list)
    assert "output eDP-1 scale 1.00" in batch
    assert as_cmd == "output eDP-1 adaptive_sync on"


def test_sway_persist_managed_config_includes_adaptive_sync(tmp_path):
    mock_ipc = _ipc_for_version()
    mock_ipc.get_outputs.return_value = [
        {
            "name": "DP-2",
            "active": True,
            "adaptive_sync_status": "enabled",
            "current_mode": {"width": 3440, "height": 1440, "refresh": 100000},
            "rect": {"x": 0, "y": 0, "width": 3440, "height": 1440},
        }
    ]
    managed = MagicMock()
    manager = SwayOutputsManager(
        mock_ipc, managed_conf=managed, drm_root=tmp_path / "empty"
    )
    manager.persist_managed_config()

    line = managed.write.call_args[0][0][0]
    assert "adaptive_sync on" in line
