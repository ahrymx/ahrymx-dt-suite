"""Tests for core data models."""

from settuings.core.models import (
    AppAudioStream,
    AudioState,
    BorderConfig,
    DisplayMode,
    GapsConfig,
    InputDevice,
    NetworkState,
    Output,
    OutputApplyConfig,
    OutputPosition,
    PowerState,
    SystemInfo,
    WifiNetwork,
    Workspace,
)


def test_display_mode():
    mode = DisplayMode(width=1920, height=1080, refresh_rate=60.0)
    assert mode.label == "1920x1080 @ 60.0Hz"
    assert mode.matches(1920, 1080, 60.0)
    assert not mode.matches(2560, 1440)
    assert not mode.matches(1920, 1080, 144.0)


def test_output_model():
    output = Output(
        name="eDP-1",
        make="LG",
        model="Panel",
        current_mode=DisplayMode(width=1920, height=1080, refresh_rate=60.0),
        scale=1.25,
        position=OutputPosition(x=0, y=0),
    )
    assert output.resolution_label == "1920x1080"
    assert "eDP-1 (LG Panel)" in output.display_title
    assert output.scale == 1.25


def test_output_apply_config():
    cfg = OutputApplyConfig(
        name="DP-1",
        enabled=True,
        width=2560,
        height=1440,
        refresh_rate=144.0,
        scale=1.0,
        pos_x=1920,
        pos_y=0,
    )
    assert cfg.name == "DP-1"
    assert cfg.width == 2560
    assert cfg.refresh_rate == 144.0


def test_input_device_model():
    dev = InputDevice(
        identifier="2:7:SynPS/2_Synaptics_TouchPad",
        name="SynPS/2 Synaptics TouchPad",
        type="touchpad",
        tap_to_click=True,
        natural_scroll=True,
        accel_speed=0.2,
    )
    assert dev.type == "touchpad"
    assert dev.tap_to_click is True
    assert dev.natural_scroll is True


def test_wm_config_models():
    gaps = GapsConfig(inner=12, outer=6)
    assert gaps.inner == 12
    assert gaps.outer == 6

    border = BorderConfig(style="pixel", thickness=3)
    assert border.style == "pixel"
    assert border.thickness == 3

    ws = Workspace(num=1, name="1", visible=True, focused=True, urgent=False, output="eDP-1")
    assert ws.focused is True
    assert ws.output == "eDP-1"


def test_services_models():
    stream = AppAudioStream(
        id="1",
        name="Firefox",
        description="YouTube",
        volume=80,
        is_muted=False,
    )
    assert stream.id == "1"
    assert stream.name == "Firefox"
    assert stream.volume == 80
    assert stream.is_muted is False

    audio = AudioState(master_volume=75, is_muted=False, app_streams=[stream])
    assert audio.master_volume == 75
    assert len(audio.app_streams) == 1
    assert audio.app_streams[0].name == "Firefox"

    wifi = WifiNetwork(ssid="TestNet", signal=80)
    assert wifi.signal_bars == "▂▄▆█"

    net = NetworkState(active_ssid="TestNet", ip_address="192.168.1.50")
    assert net.active_ssid == "TestNet"

    power = PowerState(battery_percent=90, is_charging=True)
    assert power.battery_percent == 90

    sys_info = SystemInfo(
        hostname="dev-box",
        os_name="Arch Linux",
        kernel="6.8.0",
        architecture="x86_64",
        uptime="2h",
        cpu_model="AMD Ryzen",
        cpu_cores=8,
        cpu_usage_pct=15.0,
        ram_used_mb=4096,
        ram_total_mb=16384,
        wm_name="Sway",
        wm_version="1.9",
        wm_backend_name="sway",
    )
    assert sys_info.ram_percent == 25.0
