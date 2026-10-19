"""Core data models for settuings.

Defines Pydantic models for window managers, displays, input devices,
audio, network, power, appearance, and system diagnostics.
"""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, Field

# -----------------------------------------------------------------------------
# Display & Output Models
# -----------------------------------------------------------------------------


class DisplayMode(BaseModel):
    """Represents a display resolution and refresh rate."""

    width: int
    height: int
    refresh_rate: float  # In Hz, e.g. 60.0 or 143.98

    @property
    def label(self) -> str:
        """Formatted label, e.g. '1920x1080 @ 60 Hz'."""
        return f"{self.width}x{self.height} @ {self.refresh_rate:.1f}Hz"

    def matches(self, width: int, height: int, rate: float | None = None) -> bool:
        if self.width != width or self.height != height:
            return False
        if rate is not None and abs(self.refresh_rate - rate) > 0.5:
            return False
        return True


class OutputPosition(BaseModel):
    """Coordinates of display output in virtual desktop space."""

    x: int = 0
    y: int = 0


OutputTransform = Literal[
    "normal", "90", "180", "270", "flipped", "flipped-90", "flipped-180", "flipped-270"
]

# Bits per colour channel used for rendering and scanout ('render_bit_depth' in Sway).
RenderBitDepth = Literal["8", "10"]


class Output(BaseModel):
    """Represents a physical or virtual monitor/display output."""

    name: str
    make: str = "Unknown"
    model: str = "Generic Display"
    serial: str = ""
    active: bool = True
    primary: bool = False
    current_mode: DisplayMode | None = None
    available_modes: list[DisplayMode] = Field(default_factory=list)
    position: OutputPosition = Field(default_factory=OutputPosition)
    scale: float = 1.0
    transform: OutputTransform = "normal"
    adaptive_sync_status: str = "disabled"
    # None means 'could not be determined' (no readable EDID, no compositor info).
    hdr_supported: bool | None = None
    hdr_enabled: bool = False
    hdr_eotfs: list[str] = Field(default_factory=list)
    hdr_bt2020: bool = False
    hdr_max_luminance_nits: int | None = None
    render_bit_depth: RenderBitDepth = "8"
    focused: bool = False

    @property
    def resolution_label(self) -> str:
        if self.current_mode:
            return f"{self.current_mode.width}x{self.current_mode.height}"
        return "Unknown"

    @property
    def hdr_capability_label(self) -> str:
        """What the panel advertises, independent of compositor state."""
        if self.hdr_supported is None:
            return "display capability unknown (no EDID)"
        if not self.hdr_supported:
            return "not advertised by display EDID"
        parts = [" / ".join(self.hdr_eotfs) or "HDR"]
        if self.hdr_bt2020:
            parts.append("BT.2020")
        if self.hdr_max_luminance_nits:
            parts.append(f"{self.hdr_max_luminance_nits} nits")
        return " · ".join(parts)

    @property
    def hdr_label(self) -> str:
        """Human-readable HDR status, e.g. 'Off · HDR10 · BT.2020 · 302 nits'."""
        state = f"On, {self.render_bit_depth}-bit" if self.hdr_enabled else "Off"
        return f"{state} · {self.hdr_capability_label}"

    @property
    def display_title(self) -> str:
        if self.make and self.make != "Unknown":
            return f"{self.name} ({self.make} {self.model})"
        return f"{self.name} ({self.model})"


class OutputApplyConfig(BaseModel):
    """Configuration changes to apply to an output."""

    name: str
    enabled: bool = True
    width: int | None = None
    height: int | None = None
    refresh_rate: float | None = None
    scale: float | None = None
    pos_x: int | None = None
    pos_y: int | None = None
    transform: OutputTransform | None = None
    hdr: bool | None = None
    render_bit_depth: RenderBitDepth | None = None


# -----------------------------------------------------------------------------
# Input Device Models
# -----------------------------------------------------------------------------

DeviceType = Literal[
    "keyboard",
    "pointer",
    "touchpad",
    "touch",
    "tablet_pad",
    "tablet_tool",
    "switch",
    "unknown",
]


class InputDevice(BaseModel):
    """Represents an input device (keyboard, mouse, touchpad, etc.)."""

    identifier: str
    name: str
    type: DeviceType
    vendor: int = 0
    product: int = 0
    tap_to_click: bool | None = None
    natural_scroll: bool | None = None
    accel_speed: float | None = None  # -1.0 to 1.0
    accel_profile: Literal["adaptive", "flat", "none"] | None = None
    repeat_delay: int | None = None  # ms, e.g. 500
    repeat_rate: int | None = None  # Hz, e.g. 25
    xkb_layout_names: list[str] = Field(default_factory=list)
    xkb_active_layout_name: str = ""
    tap_and_drag: bool | None = None
    drag_lock: bool | None = None
    middle_emulation: bool | None = None


# -----------------------------------------------------------------------------
# Window Manager Settings Models
# -----------------------------------------------------------------------------


class GapsConfig(BaseModel):
    """Inner and outer window gaps."""

    inner: int = 10
    outer: int = 5


BorderStyle = Literal["none", "pixel", "normal"]


class BorderConfig(BaseModel):
    """Window border style and thickness."""

    style: BorderStyle = "pixel"
    thickness: int = 2


FocusFollowsMouse = Literal["yes", "no", "always"]


class Workspace(BaseModel):
    """Workspace representation."""

    num: int
    name: str
    visible: bool = False
    focused: bool = False
    urgent: bool = False
    output: str = ""
    windows_count: int = 0


class WMCommandResult(BaseModel):
    """Result of an IPC command sent to the window manager."""

    success: bool
    command: str
    error: str | None = None


# -----------------------------------------------------------------------------
# Audio Models
# -----------------------------------------------------------------------------


class AudioDevice(BaseModel):
    """Represents an audio endpoint (sink or source)."""

    id: str
    name: str
    description: str
    is_default: bool = False
    volume: int = 50  # 0 to 100
    is_muted: bool = False
    is_sink: bool = True  # True: Output (speaker/headphones), False: Input (microphone)


class AppAudioStream(BaseModel):
    """Represents an application audio playback stream (sink input)."""

    id: str
    name: str
    description: str = ""
    volume: int = 100  # 0 to 100
    is_muted: bool = False
    is_corked: bool = False
    icon: str = ""
    sink_id: str = ""


class AudioState(BaseModel):
    """Aggregated audio status."""

    master_volume: int = 65
    is_muted: bool = False
    input_volume: int = 80
    input_muted: bool = False
    output_devices: list[AudioDevice] = Field(default_factory=list)
    input_devices: list[AudioDevice] = Field(default_factory=list)
    active_output_id: str = ""
    active_input_id: str = ""
    app_streams: list[AppAudioStream] = Field(default_factory=list)


# -----------------------------------------------------------------------------
# Network Models
# -----------------------------------------------------------------------------


class WifiNetwork(BaseModel):
    """A scanned Wi-Fi network."""

    ssid: str
    signal: int = 70  # 0 to 100
    security: str = "WPA2"
    connected: bool = False
    in_use: bool = False
    bssid: str = ""

    @property
    def signal_bars(self) -> str:
        if self.signal >= 75:
            return "▂▄▆█"
        if self.signal >= 50:
            return "▂▄▆_"
        if self.signal >= 25:
            return "▂▄__"
        return "▂___"


class NetworkState(BaseModel):
    """Overall network status."""

    has_wifi: bool = False
    wifi_enabled: bool = False
    connected: bool = False
    connection_type: str = "none"  # "wifi", "ethernet", "none"
    interface_name: str | None = None
    active_ssid: str | None = None
    ip_address: str | None = None
    gateway: str | None = None
    dns_servers: list[str] = Field(default_factory=list)
    available_wifis: list[WifiNetwork] = Field(default_factory=list)

    @property
    def connection_label(self) -> str:
        """Formatted human-readable connection description."""
        if not self.connected:
            return "Disconnected"
        if self.connection_type == "wifi" and self.active_ssid:
            return f"Wi-Fi ({self.active_ssid})"
        if self.connection_type == "ethernet":
            if self.interface_name:
                return f"Wired Ethernet ({self.interface_name})"
            return "Wired Ethernet"
        return "Connected"


# -----------------------------------------------------------------------------
# Bluetooth Models
# -----------------------------------------------------------------------------


class BluetoothDevice(BaseModel):
    """Represents a paired, connected, or discovered Bluetooth device."""

    mac: str
    name: str = "Unknown Device"
    alias: str | None = None
    icon: str = "bluetooth"
    connected: bool = False
    paired: bool = False
    trusted: bool = False
    blocked: bool = False
    battery_percent: int | None = None
    rssi: int | None = None

    @property
    def display_name(self) -> str:
        return self.alias or self.name or self.mac

    @property
    def icon_symbol(self) -> str:
        icon_lower = (self.icon or "").lower()
        name_lower = (self.name or "").lower()
        if (
            "audio" in icon_lower
            or "head" in icon_lower
            or "headphone" in name_lower
            or "wh-" in name_lower
            or "buds" in name_lower
            or "airpods" in name_lower
        ):
            return "🎧"
        if "mouse" in icon_lower or "mouse" in name_lower or "darkstar" in name_lower or "trackball" in name_lower or "pointer" in name_lower:
            return "🖱️"
        if "keyboard" in icon_lower or "keyboard" in name_lower or "keychron" in name_lower or "key" in name_lower or "kb" in name_lower:
            return "⌨️"
        if "phone" in icon_lower or "phone" in name_lower:
            return "📱"
        if "gamepad" in icon_lower or "controller" in name_lower or "joystick" in name_lower:
            return "🎮"
        return "ᛒ"


class BluetoothState(BaseModel):
    """Overall Bluetooth subsystem status."""

    has_adapter: bool = False
    adapter_name: str | None = None
    adapter_mac: str | None = None
    powered: bool = False
    discovering: bool = False
    discoverable: bool = False
    pairable: bool = True
    backend_installed: bool = False
    backend_path: str | None = None
    connected_devices: list[BluetoothDevice] = Field(default_factory=list)
    paired_devices: list[BluetoothDevice] = Field(default_factory=list)
    discovered_devices: list[BluetoothDevice] = Field(default_factory=list)


# -----------------------------------------------------------------------------
# Power Models
# -----------------------------------------------------------------------------

PowerProfile = Literal["power-saver", "balanced", "performance"]


class PowerState(BaseModel):
    """Battery and power management status."""

    battery_present: bool = False
    battery_percent: int = 100
    is_charging: bool = False
    power_plugged: bool = True
    time_remaining: str | None = None
    current_profile: PowerProfile = "balanced"
    available_profiles: list[PowerProfile] = Field(
        default_factory=lambda: ["power-saver", "balanced", "performance"]
    )
    screen_off_timeout_min: int = 10
    suspend_timeout_min: int = 30
    idle_backend: str | None = None
    idle_backend_installed: bool = False
    idle_backend_path: str | None = None


# -----------------------------------------------------------------------------
# Appearance Models
# -----------------------------------------------------------------------------


class AppearanceState(BaseModel):
    """Theme, fonts, and visual settings."""

    dark_mode: bool = True
    tui_theme: str = "tokyo-night"
    gtk_theme: str = "Adwaita-dark"
    icon_theme: str = "Papirus-Dark"
    cursor_theme: str = "Adwaita"
    cursor_size: int = 24
    font_name: str = "JetBrains Mono"
    font_size: float = 11.0


# -----------------------------------------------------------------------------
# System Info Models
# -----------------------------------------------------------------------------


class SystemInfo(BaseModel):
    """Machine specs and diagnostics.

    Every reading the machine might not answer for is **optional**, and a
    missing one stays `None`. This used to be the opposite: `SystemService`
    fell back to `mem_total_mb = 16384`, `mem_avail_mb = 8192` and
    `cpu_usage_pct = 12.5`, so a host whose /proc/meminfo could not be read
    showed a perfectly plausible "8192MB / 16384MB (50%)" and nothing said it
    was invented. A diagnostics page that guesses is worse than one that says
    it does not know, so the views render `None` as "unknown" or "—".
    """

    hostname: str
    os_name: str
    kernel: str
    architecture: str
    uptime: str
    cpu_model: str | None = None
    cpu_cores: int | None = None
    cpu_usage_pct: float | None = None
    # One entry per logical CPU, in /proc/stat order. Empty until two reads
    # have happened, or on the single sampled first read.
    cpu_per_core_pct: list[float] = Field(default_factory=list)
    load_avg: tuple[float, float, float] | None = None
    ram_used_mb: int | None = None
    ram_total_mb: int | None = None
    swap_used_mb: int | None = None
    swap_total_mb: int | None = None
    wm_name: str = ""
    wm_version: str = ""
    wm_backend_name: str = ""
    is_mock: bool = False
    # Boot & firmware. `secure_boot` is None when efivars does not carry the
    # variable, which is not the same answer as False.
    firmware: str | None = None
    secure_boot: bool | None = None
    kernel_cmdline: str | None = None
    failed_units: list[str] = Field(default_factory=list)
    failed_units_read: bool = False

    @property
    def ram_percent(self) -> float | None:
        if self.ram_used_mb is None or not self.ram_total_mb:
            return None
        return (self.ram_used_mb / self.ram_total_mb) * 100

    @property
    def swap_percent(self) -> float | None:
        if self.swap_used_mb is None or not self.swap_total_mb:
            return None
        return (self.swap_used_mb / self.swap_total_mb) * 100


# -----------------------------------------------------------------------------
# Sensor Models
# -----------------------------------------------------------------------------


class SensorReading(BaseModel):
    """One temperature or fan reading from one chip."""

    chip: str
    label: str
    kind: Literal["temp", "fan"]
    value: float
    unit: str = "°C"
    # The thresholds the chip itself advertises, when it does.
    high: float | None = None
    critical: float | None = None

    @property
    def display(self) -> str:
        if self.kind == "fan":
            return f"{self.value:.0f} {self.unit}"
        return f"{self.value:.1f}{self.unit}"


class SensorState(BaseModel):
    """Every reading the machine offered, and where they came from."""

    readings: list[SensorReading] = Field(default_factory=list)
    source: str | None = None
    unavailable_reason: str | None = None


# -----------------------------------------------------------------------------
# Storage & SMART Models
# -----------------------------------------------------------------------------


class SmartHealth(BaseModel):
    """A drive's SMART health log.

    Every number is optional and a missing one is `None`, never 0: "zero media
    errors" and "this source did not report media errors" are opposite
    readings, and a drive showing a confident 0 for a counter nobody read is
    the one failure mode this page must not have.
    """

    percent_used: int | None = None
    available_spare_pct: int | None = None
    power_on_hours: int | None = None
    power_cycles: int | None = None
    data_written_bytes: int | None = None
    data_read_bytes: int | None = None
    media_errors: int | None = None
    unsafe_shutdowns: int | None = None
    error_log_entries: int | None = None
    # udisks2 reports this as an array of warning names ("spare", "temperature",
    # "degraded"), not a bitfield, so the empty list is a healthy drive and
    # `None` is a drive nobody asked. Those are different answers.
    critical_warnings: list[str] | None = None
    temperature_c: float | None = None
    selftest_status: str | None = None
    # Seconds since the source last refreshed the log, when it says.
    updated_age_s: float | None = None

    @property
    def healthy(self) -> bool | None:
        """Whether nothing in the log is complaining. None when unknown."""
        if self.critical_warnings is None:
            return None
        return not self.critical_warnings


class StorageDevice(BaseModel):
    """One whole-disk block device, what it is, and what it mounts."""

    node: str  # "nvme0n1", "sda"
    model: str | None = None
    serial: str | None = None
    firmware: str | None = None
    size_bytes: int | None = None
    rotational: bool | None = None
    removable: bool = False
    link_state: str | None = None
    temperature_c: float | None = None
    mountpoints: list[str] = Field(default_factory=list)
    smart: SmartHealth | None = None

    @property
    def kind(self) -> str:
        if self.node.startswith("nvme"):
            return "NVMe"
        if self.rotational is False:
            return "SSD"
        if self.rotational is True:
            return "HDD"
        return "Disk"


class StorageState(BaseModel):
    """The drives, and whether anything could read their SMART logs."""

    devices: list[StorageDevice] = Field(default_factory=list)
    # "udisks2", "smartctl", or None when neither answered.
    smart_source: str | None = None
    smart_unavailable_reason: str | None = None
