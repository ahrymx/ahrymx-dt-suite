"""Unit tests for system services (Audio, Network, Power, Appearance, System)."""

from settuings.services.appearance import AppearanceService
from settuings.services.audio import AudioService
from settuings.services.bluetooth import BluetoothService
from settuings.services.network import NetworkService
from settuings.services.power import PowerService
from settuings.services.system import SystemService
from settuings.wm.mock.backend import MockWMBackend


def test_audio_service():
    srv = AudioService(mock=True)
    state = srv.get_state()
    assert state.master_volume >= 0
    assert len(state.output_devices) >= 1
    assert len(state.input_devices) >= 1

    srv.set_master_volume(85)
    assert srv.get_state().master_volume == 85

    srv.set_master_mute(True)
    assert srv.get_state().is_muted is True

    srv.set_input_volume(75)
    assert srv.get_state().input_volume == 75

    srv.set_input_mute(True)
    assert srv.get_state().input_muted is True

    # Test device switching
    second_sink = srv.get_state().output_devices[1].id
    srv.set_active_output(second_sink)
    assert srv.get_state().active_output_id == second_sink

    second_source = srv.get_state().input_devices[1].id
    srv.set_active_input(second_source)
    assert srv.get_state().active_input_id == second_source

    # Test app stream controls
    assert len(srv.get_state().app_streams) == 3
    first_stream = srv.get_state().app_streams[0]
    assert first_stream.name == "Firefox"
    assert first_stream.volume == 85

    srv.set_app_volume(first_stream.id, 45)
    assert srv.get_state().app_streams[0].volume == 45

    srv.set_app_mute(first_stream.id, True)
    assert srv.get_state().app_streams[0].is_muted is True

    srv.move_app_to_sink(first_stream.id, "sink-2")
    assert srv.get_state().app_streams[0].sink_id == "sink-2"


def test_audio_service_pactl_json_parsing():
    srv = AudioService(mock=True)

    # Simulate pactl json matching the user's PulseAudio / pavucontrol screenshot
    sample_sinks_json = [
        {
            "index": 1,
            "name": "alsa_output.usb-Creative_Technology_Pebble_V3-00.analog-stereo",
            "description": "Pebble V3 Analog Stereo",
            "mute": False,
            "volume": {
                "front-left": {"value": 22938, "value_percent": "35%", "db": "-27.43 dB"},
                "front-right": {"value": 22938, "value_percent": "35%", "db": "-27.43 dB"},
            },
            "properties": {
                "device.description": "Pebble V3 Analog Stereo",
                "device.product.name": "Pebble V3",
            },
        },
        {
            "index": 2,
            "name": "alsa_output.usb-Generic_USB_Audio-00.analog-stereo",
            "description": "USB Audio Speakers",
            "mute": False,
            "volume": {
                "front-left": {"value": 58982, "value_percent": "90%", "db": "-2.75 dB"},
                "front-right": {"value": 58982, "value_percent": "90%", "db": "-2.75 dB"},
            },
            "properties": {
                "device.description": "USB Audio Speakers",
                "device.product.name": "USB Audio",
            },
        },
    ]

    default_sink = "alsa_output.usb-Generic_USB_Audio-00.analog-stereo"
    sinks = srv._parse_pactl_json_devices(sample_sinks_json, is_sink=True, default_id=default_sink)
    assert len(sinks) == 2
    assert sinks[0].name == "Pebble V3 Analog Stereo"
    assert sinks[0].volume == 35
    assert sinks[0].is_default is False

    assert sinks[1].name == "USB Audio Speakers"
    assert sinks[1].volume == 90
    assert sinks[1].is_default is True

    # Test source filtering: monitors should be excluded
    sample_sources_json = [
        {
            "index": 1,
            "name": "alsa_output.usb-Generic_USB_Audio-00.analog-stereo.monitor",
            "description": "Monitor of USB Audio Speakers",
            "mute": False,
            "volume": {"front": {"value_percent": "100%"}},
            "properties": {"device.class": "monitor"},
        },
        {
            "index": 2,
            "name": "alsa_input.pci-0000_00_1f.3.analog-stereo",
            "description": "Built-in Microphone",
            "mute": False,
            "volume": {"front": {"value_percent": "80%"}},
            "properties": {"device.class": "sound"},
        },
    ]
    sources = srv._parse_pactl_json_devices(
        sample_sources_json, is_sink=False, default_id="alsa_input.pci-0000_00_1f.3.analog-stereo"
    )
    assert len(sources) == 1
    assert sources[0].name == "Built-in Microphone"
    assert sources[0].volume == 80


def test_audio_service_pactl_plain_parsing():
    srv = AudioService(mock=True)

    plain_text_sinks = """
Sink #1
\tState: SUSPENDED
\tName: alsa_output.usb-Creative_Technology_Pebble_V3-00.analog-stereo
\tDescription: Pebble V3 Analog Stereo
\tMute: no
\tVolume: front-left: 22938 /  35% / -27.43 dB,   front-right: 22938 /  35% / -27.43 dB
\tProperties:
\t\tdevice.description = "Pebble V3 Analog Stereo"

Sink #2
\tState: RUNNING
\tName: alsa_output.usb-Generic_USB_Audio-00.analog-stereo
\tDescription: USB Audio Speakers
\tMute: no
\tVolume: front-left: 58982 /  90% / -2.75 dB,   front-right: 58982 /  90% / -2.75 dB
\tProperties:
\t\tdevice.description = "USB Audio Speakers"
"""
    sinks = srv._parse_pactl_plain_devices(
        plain_text_sinks, is_sink=True, default_id="alsa_output.usb-Generic_USB_Audio-00.analog-stereo"
    )
    assert len(sinks) == 2
    assert sinks[0].name == "Pebble V3 Analog Stereo"
    assert sinks[0].volume == 35
    assert sinks[0].is_default is False

    assert sinks[1].name == "USB Audio Speakers"
    assert sinks[1].volume == 90
    assert sinks[1].is_default is True


def test_audio_service_wpctl_parsing():
    srv = AudioService(mock=True)

    wpctl_status = """
Audio
 ├─ Devices:
 │      40. Built-in Audio                      [alsa]
 │      41. Creative Pebble V3                  [alsa]
 │  
 ├─ Sinks:
 │      48. USB Audio Speakers                  [vol: 0.90]
 │  *   49. Pebble V3 Analog Stereo             [vol: 0.35]
 │  
 ├─ Sink endpoints:
 │  
 ├─ Sources:
 │  *   50. Built-in Audio Microphone           [vol: 0.80]
 │  
 ├─ Filters:
 │  
 └─ Streams:
"""
    sinks, sources = srv._parse_wpctl_status(wpctl_status)
    assert len(sinks) == 2
    assert sinks[0].name == "USB Audio Speakers"
    assert sinks[0].volume == 90
    assert sinks[0].is_default is False

    assert sinks[1].name == "Pebble V3 Analog Stereo"
    assert sinks[1].volume == 35
    assert sinks[1].is_default is True

    assert len(sources) == 1
    assert sources[0].name == "Built-in Audio Microphone"
    assert sources[0].volume == 80
    assert sources[0].is_default is True


def test_audio_service_pactl_json_sink_inputs_parsing():
    srv = AudioService(mock=True)

    sample_inputs_json = [
        {
            "index": 12,
            "name": "Playback Stream",
            "mute": False,
            "volume": {
                "front-left": {"value": 52428, "value_percent": "80%", "db": "-5.80 dB"},
                "front-right": {"value": 52428, "value_percent": "80%", "db": "-5.80 dB"},
            },
            "sink": 1,
            "properties": {
                "application.name": "Firefox",
                "application.process.binary": "firefox",
                "media.name": "AudioCallbackDriver",
                "application.icon_name": "firefox",
            },
        },
        {
            "index": 15,
            "name": "Spotify Stream",
            "mute": True,
            "volume": {
                "front-left": {"value": 39321, "value_percent": "60%", "db": "-10.0 dB"},
                "front-right": {"value": 39321, "value_percent": "60%", "db": "-10.0 dB"},
            },
            "sink": 2,
            "properties": {
                "application.name": "Spotify",
                "application.process.binary": "spotify",
                "media.name": "Music",
            },
        },
    ]

    streams = srv._parse_pactl_json_sink_inputs(sample_inputs_json)
    assert len(streams) == 2

    assert streams[0].id == "12"
    assert streams[0].name == "Firefox"
    assert streams[0].description == "AudioCallbackDriver"
    assert streams[0].volume == 80
    assert streams[0].is_muted is False
    assert streams[0].sink_id == "1"

    assert streams[1].id == "15"
    assert streams[1].name == "Spotify"
    assert streams[1].volume == 60
    assert streams[1].is_muted is True
    assert streams[1].sink_id == "2"


def test_audio_service_pactl_plain_sink_inputs_parsing():
    srv = AudioService(mock=True)

    plain_inputs = """
Sink Input #42
\tDriver: PipeWire
\tOwner Module: n/a
\tClient: 123
\tSink: 1
\tSample Specification: float32le 2ch 48000Hz
\tChannel Map: front-left,front-right
\tFormat: pcm
\tCorked: no
\tMute: no
\tVolume: front-left: 58982 /  90% / -2.75 dB,   front-right: 58982 /  90% / -2.75 dB
\tBuffer Latency: 0 usec
\tSink Latency: 0 usec
\tResample method: PipeWire
\tProperties:
\t\tmedia.name = "YouTube"
\t\tapplication.name = "Firefox"
\t\tapplication.icon_name = "firefox"
\t\tapplication.process.binary = "firefox"

Sink Input #43
\tDriver: PipeWire
\tOwner Module: n/a
\tClient: 124
\tSink: 2
\tSample Specification: float32le 2ch 48000Hz
\tChannel Map: front-left,front-right
\tFormat: pcm
\tCorked: no
\tMute: yes
\tVolume: front-left: 32768 /  50% / -18.06 dB,   front-right: 32768 /  50% / -18.06 dB
\tBuffer Latency: 0 usec
\tSink Latency: 0 usec
\tResample method: PipeWire
\tProperties:
\t\tmedia.name = "Voice Chat"
\t\tapplication.name = "Discord"
\t\tapplication.icon_name = "discord"
"""

    streams = srv._parse_pactl_plain_sink_inputs(plain_inputs)
    assert len(streams) == 2

    assert streams[0].id == "42"
    assert streams[0].name == "Firefox"
    assert streams[0].description == "YouTube"
    assert streams[0].volume == 90
    assert streams[0].is_muted is False
    assert streams[0].sink_id == "1"

    assert streams[1].id == "43"
    assert streams[1].name == "Discord"
    assert streams[1].description == "Voice Chat"
    assert streams[1].volume == 50
    assert streams[1].is_muted is True
    assert streams[1].sink_id == "2"


def test_audio_service_wpctl_streams_parsing():
    srv = AudioService(mock=True)

    wpctl_status = """
Audio
 ├─ Devices:
 │      40. Built-in Audio                      [alsa]
 │  
 ├─ Sinks:
 │  *   48. USB Audio Speakers                  [vol: 0.90]
 │  
 ├─ Sources:
 │  *   50. Built-in Audio Microphone           [vol: 0.80]
 │  
 └─ Streams:
        101. Firefox                                [vol: 0.85]
        102. Spotify                                [vol: 0.70 MUTED]
"""

    streams = srv._parse_wpctl_streams(wpctl_status)
    assert len(streams) == 2
    assert streams[0].id == "101"
    assert streams[0].name == "Firefox"
    assert streams[0].volume == 85
    assert streams[0].is_muted is False

    assert streams[1].id == "102"
    assert streams[1].name == "Spotify"
    assert streams[1].volume == 70
    assert streams[1].is_muted is True


def test_audio_service_filters_duplicate_firefox_corked_audiostream():
    srv = AudioService(mock=True)

    # Recreate the exact scenario from user's screenshot:
    # Firefox has a corked dummy "AudioStream" and an active "This explains everything.. - YouTube" stream
    inputs_with_duplicate = [
        {
            "index": 42,
            "corked": True,
            "mute": False,
            "volume": {"mono": {"value_percent": "100%"}},
            "properties": {
                "application.name": "Firefox",
                "media.name": "AudioStream",
            },
        },
        {
            "index": 43,
            "corked": False,
            "mute": False,
            "volume": {"mono": {"value_percent": "100%"}},
            "properties": {
                "application.name": "Firefox",
                "media.name": "This explains everything.. - YouTube",
            },
        },
    ]

    streams = srv._parse_pactl_json_sink_inputs(inputs_with_duplicate)
    assert len(streams) == 1
    assert streams[0].id == "43"
    assert streams[0].name == "Firefox"
    assert streams[0].description == "This explains everything.. - YouTube"
    assert streams[0].volume == 100
    assert streams[0].is_corked is False


def test_network_service():
    srv = NetworkService()
    state = srv.get_state()
    assert state.connected in (True, False)
    assert state.connection_type in ("ethernet", "wifi", "none")
    if state.connected:
        assert state.connection_label
        assert state.ip_address is not None

    # Test mock network service for wifi operations
    mock_srv = NetworkService(mock=True)
    m_state = mock_srv.get_state()
    assert m_state.has_wifi is True
    assert m_state.connected is True
    assert m_state.connection_type == "wifi"

    mock_srv.set_wifi_enabled(False)
    assert mock_srv.get_state().wifi_enabled is False

    mock_srv.set_wifi_enabled(True)
    wifis = mock_srv.scan_wifis()
    assert len(wifis) > 0

    ok = mock_srv.connect_wifi(wifis[0].ssid)
    assert ok is True


def test_network_service_hardware_detection(tmp_path):
    # 1. Simulate a system with only wired Ethernet
    sys_net = tmp_path / "sys_net"
    sys_net.mkdir()
    eth0 = sys_net / "eth0"
    eth0.mkdir()
    (eth0 / "operstate").write_text("up\n")
    (eth0 / "carrier").write_text("1\n")

    # Mock route table with default route on eth0 (gw 192.168.1.1 -> hex 0101a8c0)
    proc_route = tmp_path / "route"
    proc_route.write_text(
        "Iface\tDestination\tGateway\tFlags\tRefCnt\tUse\tMetric\tMask\tMTU\tWindow\tIRTT\n"
        "eth0\t00000000\t0101A8C0\t0003\t0\t0\t100\t00000000\t0\t0\t0\n"
    )

    resolv = tmp_path / "resolv.conf"
    resolv.write_text("nameserver 1.1.1.1\nnameserver 8.8.8.8\n")

    srv = NetworkService(
        sys_net_dir=str(sys_net),
        proc_route_path=str(proc_route),
        resolv_conf_path=str(resolv),
    )
    state = srv.get_state()
    assert state.has_wifi is False
    assert state.wifi_enabled is False
    assert state.connected is True
    assert state.connection_type == "ethernet"
    assert state.interface_name == "eth0"
    assert state.gateway == "192.168.1.1"
    assert state.dns_servers == ["1.1.1.1", "8.8.8.8"]
    assert "Wired Ethernet (eth0)" in state.connection_label
    assert srv.scan_wifis() == []
    assert srv.connect_wifi("AnySSID") is False

    # 2. Simulate adding a Wi-Fi adapter (wlan0 with wireless dir)
    wlan0 = sys_net / "wlan0"
    wlan0.mkdir()
    (wlan0 / "wireless").mkdir()
    (wlan0 / "operstate").write_text("down\n")

    srv_wifi = NetworkService(
        sys_net_dir=str(sys_net),
        proc_route_path=str(proc_route),
        resolv_conf_path=str(resolv),
    )
    state_wifi = srv_wifi.get_state()
    assert state_wifi.has_wifi is True
    assert state_wifi.wifi_enabled is True


def test_power_service():
    srv = PowerService()
    state = srv.get_state()
    # On desktop/container with no battery, battery_present is False
    assert state.battery_present is False
    assert state.power_plugged is True
    assert state.time_remaining is None

    ok = srv.set_profile("performance")
    assert ok is True
    assert srv.get_state().current_profile == "performance"


def test_power_service_hardware_detection(tmp_path):
    # Simulate a laptop with BAT0
    sys_power = tmp_path / "power_supply"
    sys_power.mkdir()
    bat0 = sys_power / "BAT0"
    bat0.mkdir()
    (bat0 / "type").write_text("Battery\n")
    (bat0 / "capacity").write_text("78\n")
    (bat0 / "status").write_text("Discharging\n")

    # Also simulate a wireless mouse (should be ignored)
    mouse = sys_power / "hidpp_battery_0"
    mouse.mkdir()
    (mouse / "type").write_text("Battery\n")
    (mouse / "scope").write_text("Device\n")
    (mouse / "capacity").write_text("55\n")

    srv = PowerService(sys_power_dir=str(sys_power))
    state = srv.get_state()
    assert state.battery_present is True
    assert state.battery_percent == 78
    assert state.is_charging is False
    assert state.power_plugged is False


def test_power_service_idle_backend():
    # Real system test
    srv = PowerService()
    state = srv.get_state()
    assert isinstance(state.idle_backend_installed, bool)
    if state.idle_backend_installed:
        assert state.idle_backend in ("swayidle", "hypridle")
        assert state.idle_backend_path is not None
    else:
        assert state.idle_backend is None

    # Test override with swayidle
    srv_sway = PowerService(idle_backend="swayidle")
    state_sway = srv_sway.get_state()
    assert state_sway.idle_backend == "swayidle"
    assert state_sway.idle_backend_installed is True
    assert "/usr/bin/swayidle" in (state_sway.idle_backend_path or "")

    # Test override with none
    srv_none = PowerService(idle_backend="none")
    state_none = srv_none.get_state()
    assert state_none.idle_backend is None
    assert state_none.idle_backend_installed is False
    assert state_none.idle_backend_path is None


def test_power_service_zero_never_timeouts():
    srv = PowerService()
    srv.set_screen_off_timeout(0)
    assert srv.get_state().screen_off_timeout_min == 0

    srv.set_suspend_timeout(0)
    assert srv.get_state().suspend_timeout_min == 0

    # Reset to normal values
    srv.set_screen_off_timeout(10)
    srv.set_suspend_timeout(30)
    assert srv.get_state().screen_off_timeout_min == 10
    assert srv.get_state().suspend_timeout_min == 30


def test_value_stepper_zero_never():
    from settuings.ui.widgets.value_stepper import ValueStepper

    stepper = ValueStepper(
        title="Screen timeout",
        value=10.0,
        min_value=0.0,
        max_value=60.0,
        step=5.0,
        unit=" min",
        zero_label="Never",
        presets=[0, 5, 10, 15],
    )
    assert stepper._format_value() == "10 min"
    stepper.value = 0.0
    assert stepper.value == 0.0
    assert stepper._format_value() == "Never"


def test_appearance_service():
    srv = AppearanceService()
    state = srv.get_state()
    assert state.dark_mode in (True, False)

    srv.set_dark_mode(False)
    assert srv.get_state().dark_mode is False

    srv.set_gtk_theme("Nordic")
    assert srv.get_state().gtk_theme == "Nordic"


def test_system_service():
    wm = MockWMBackend()
    srv = SystemService(wm)
    info = srv.get_system_info()
    assert info.hostname
    assert info.os_name
    assert info.wm_backend_name == "mock"
    assert info.is_mock is True


def test_bluetooth_service_mock():
    srv = BluetoothService(mock=True)
    state = srv.get_state()
    assert state.has_adapter is True
    assert state.backend_installed is True
    assert state.powered is True
    assert len(state.paired_devices) > 0
    assert len(state.discovered_devices) > 0
    assert len(state.connected_devices) > 0

    # Test toggling power
    srv.set_power(False)
    state = srv.get_state()
    assert state.powered is False
    assert len(state.connected_devices) == 0

    srv.set_power(True)
    assert srv.get_state().powered is True

    # Test discoverable / pairable toggles
    srv.set_discoverable(True)
    assert srv.get_state().discoverable is True
    srv.set_pairable(False)
    assert srv.get_state().pairable is False

    # Test scan
    ok_scan = srv.start_scan(timeout=1.0)
    assert ok_scan is True

    # Test connect / disconnect
    paired_mac = state.paired_devices[0].mac
    srv.disconnect_device(paired_mac)
    assert any(d.mac == paired_mac and not d.connected for d in srv.get_state().paired_devices)

    srv.connect_device(paired_mac)
    assert any(d.mac == paired_mac and d.connected for d in srv.get_state().paired_devices)

    # Test trust toggle
    srv.trust_device(paired_mac, trusted=False)
    assert any(d.mac == paired_mac and not d.trusted for d in srv.get_state().paired_devices)
    srv.trust_device(paired_mac, trusted=True)
    assert any(d.mac == paired_mac and d.trusted for d in srv.get_state().paired_devices)

    # Test pair discovered device
    disc_mac = state.discovered_devices[0].mac
    srv.pair_device(disc_mac)
    state = srv.get_state()
    assert any(d.mac == disc_mac for d in state.paired_devices)
    assert not any(d.mac == disc_mac for d in state.discovered_devices)

    # Test remove device
    srv.remove_device(disc_mac)
    state = srv.get_state()
    assert not any(d.mac == disc_mac for d in state.paired_devices)

    # Test remove from discovered devices
    rem_disc_mac = state.discovered_devices[0].mac
    srv.remove_device(rem_disc_mac)
    assert not any(d.mac == rem_disc_mac for d in srv.get_state().discovered_devices)

    # Test clear_unpaired_cache
    cleared = srv.clear_unpaired_cache()
    assert cleared >= 0
    assert len(srv.get_state().discovered_devices) == 0


def test_bluetooth_service_hardware_detection(tmp_path):
    sys_bt = tmp_path / "sys_bt"
    sys_bt.mkdir()
    hci0 = sys_bt / "hci0"
    hci0.mkdir()

    sys_rfkill = tmp_path / "sys_rfkill"
    sys_rfkill.mkdir()
    rfk0 = sys_rfkill / "rfkill0"
    rfk0.mkdir()
    (rfk0 / "type").write_text("bluetooth\n")
    (rfk0 / "state").write_text("1\n")

    srv = BluetoothService(
        sys_bluetooth_dir=str(sys_bt),
        sys_rfkill_dir=str(sys_rfkill),
    )
    state = srv.get_state()
    assert state.has_adapter is True
    assert state.adapter_name == "hci0"
    assert state.powered is True

    # Empty dirs -> no adapter
    empty_bt = tmp_path / "empty_bt"
    empty_bt.mkdir()
    empty_rfk = tmp_path / "empty_rfk"
    empty_rfk.mkdir()
    srv_empty = BluetoothService(
        sys_bluetooth_dir=str(empty_bt),
        sys_rfkill_dir=str(empty_rfk),
    )
    state_empty = srv_empty.get_state()
    assert state_empty.has_adapter is False

