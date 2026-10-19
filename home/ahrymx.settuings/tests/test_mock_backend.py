"""Unit tests for MockWMBackend."""

from settuings.core.models import OutputApplyConfig
from settuings.wm.mock.backend import MockWMBackend


def test_mock_backend_outputs():
    backend = MockWMBackend()
    outputs = backend.outputs.get_outputs()
    assert len(outputs) >= 2

    edp = next(o for o in outputs if o.name == "eDP-1")
    assert edp.active is True
    assert edp.primary is True

    # Test applying configuration change
    cfg = OutputApplyConfig(
        name="eDP-1",
        enabled=True,
        scale=2.0,
        pos_x=100,
        pos_y=200,
    )
    res = backend.outputs.apply_output_config(cfg)
    assert res.success is True
    assert "output eDP-1" in res.command

    # Verify updated state
    updated_edp = next(o for o in backend.outputs.get_outputs() if o.name == "eDP-1")
    assert updated_edp.scale == 2.0
    assert updated_edp.position.x == 100
    assert updated_edp.position.y == 200

    # Test command history
    history = backend.get_command_history()
    assert len(history) > 0


def test_mock_backend_inputs():
    backend = MockWMBackend()
    inputs = backend.inputs.get_inputs()
    assert len(inputs) >= 2

    # Toggle natural scroll
    tp_id = "2:7:SynPS/2_Synaptics_TouchPad"
    backend.inputs.set_natural_scroll(tp_id, False)
    tp = next(i for i in backend.inputs.get_inputs() if i.identifier == tp_id)
    assert tp.natural_scroll is False


def test_mock_backend_workspaces_and_gaps():
    backend = MockWMBackend()
    assert len(backend.workspaces.get_workspaces()) > 0

    backend.workspaces.set_gaps(inner=20, outer=10)
    gaps = backend.workspaces.get_gaps()
    assert gaps.inner == 20
    assert gaps.outer == 10

    backend.workspaces.set_borders(style="normal", thickness=4)
    borders = backend.workspaces.get_borders()
    assert borders.style == "normal"
    assert borders.thickness == 4


def test_mock_backend_hdr_controls():
    backend = MockWMBackend()
    assert backend.outputs.supports_hdr is True

    outputs = {o.name: o for o in backend.outputs.get_outputs()}
    # Laptop panel is SDR-only, the LG monitor ships with HDR already on.
    assert outputs["eDP-1"].hdr_supported is False
    assert outputs["DP-1"].hdr_supported is True
    assert outputs["DP-1"].hdr_enabled is True
    assert outputs["DP-1"].render_bit_depth == "10"
    assert outputs["HDMI-A-1"].hdr_supported is True
    assert outputs["HDMI-A-1"].hdr_enabled is False

    # Toggle HDR on a capable output via the dedicated setters
    res = backend.outputs.set_output_hdr("HDMI-A-1", True)
    assert res.success is True
    assert res.command == "output HDMI-A-1 hdr on"
    res = backend.outputs.set_output_render_bit_depth("HDMI-A-1", "10")
    assert res.command == "output HDMI-A-1 render_bit_depth 10"

    hdmi = next(o for o in backend.outputs.get_outputs() if o.name == "HDMI-A-1")
    assert hdmi.hdr_enabled is True
    assert hdmi.render_bit_depth == "10"
    assert hdmi.hdr_label == "On, 10-bit · HDR10 / HLG · BT.2020 · 400 nits"

    # And through a batched apply
    res = backend.outputs.apply_output_config(
        OutputApplyConfig(name="DP-1", enabled=True, hdr=False, render_bit_depth="8")
    )
    assert res.success is True
    assert "hdr off" in res.command
    assert "render_bit_depth 8" in res.command
    dp1 = next(o for o in backend.outputs.get_outputs() if o.name == "DP-1")
    assert dp1.hdr_enabled is False
    assert dp1.render_bit_depth == "8"
    assert dp1.hdr_label == "Off · HDR10 · BT.2020 · 400 nits"
