"""Waybar Taskbar configuration view for SettUings."""

from __future__ import annotations

from typing import TYPE_CHECKING, Any

from textual.app import ComposeResult
from textual.containers import Horizontal, Vertical, VerticalScroll
from textual.widgets import Button, Label, Select, Static, Switch

from settuings.plugins.waybar.service import WaybarConfigService, WaybarState
from settuings.ui.widgets.status_card import StatusCard
from settuings.ui.widgets.value_stepper import ValueStepper

if TYPE_CHECKING:
    from settuings.ui.app import SettuiApp


class WaybarView(VerticalScroll):
    """Waybar main taskbar settings and customization view."""

    DEFAULT_CSS = """
    WaybarView {
        padding: 1 2;
        height: 1fr;
    }
    WaybarView .field-row {
        height: 3;
        align: left middle;
        margin-bottom: 1;
    }
    WaybarView .field-label {
        width: 26;
        height: 3;
        content-align: left middle;
        color: $text-muted;
    }
    WaybarView .field-control {
        width: 38;
    }
    WaybarView #waybar-status-row {
        height: 3;
        align: left middle;
        margin-bottom: 1;
    }
    WaybarView #status-pill {
        padding: 0 2;
        height: 1;
        margin-right: 2;
        text-style: bold;
    }
    WaybarView .status-active {
        background: $success 25%;
        color: $success;
        border: round $success;
    }
    WaybarView .status-inactive {
        background: $warning 20%;
        color: $warning;
        border: round $warning;
    }
    WaybarView #waybar-actions-row {
        height: 3;
        margin-top: 1;
        margin-bottom: 1;
        align: left middle;
    }
    WaybarView #waybar-actions-row Button {
        margin-right: 2;
    }
    WaybarView #feedback-msg {
        color: $primary-lighten-1;
        margin-top: 1;
        height: auto;
    }
    """

    def __init__(
        self,
        service: WaybarConfigService | None = None,
        id: str | None = None,
    ) -> None:
        super().__init__(id=id)
        self.service = service or WaybarConfigService()
        self._state: WaybarState = self.service.get_state()

    def compose(self) -> ComposeResult:
        with Vertical(classes="view-header"):
            yield Label("📊  Waybar Taskbar Configuration", classes="view-heading")
            yield Label(
                "Configure desktop taskbar layout, shortcut links, placement, and active modules",
                classes="view-subheading",
            )

        # Status & Overview Card
        with StatusCard("Waybar Process & Status"):
            with Horizontal(id="waybar-status-row"):
                yield Label("Daemon Status:", classes="field-label")
                if self._state.is_running:
                    yield Static("● Active / Running", id="status-pill", classes="status-active")
                else:
                    yield Static("○ Inactive / Not Found", id="status-pill", classes="status-inactive")

        # Placement and Dimensions
        with StatusCard("Bar Geometry & Placement"):
            with Horizontal(classes="field-row"):
                yield Label("Bar Position:", classes="field-label")
                positions = [("Top of Screen", "top"), ("Bottom of Screen", "bottom")]
                yield Select(
                    positions,
                    value=self._state.position,
                    id="sel-position",
                    classes="field-control",
                )

            with Horizontal(classes="field-row"):
                yield Label("Floating Island Layout:", classes="field-label")
                yield Switch(value=self._state.floating, id="sw-floating")

            yield ValueStepper(
                title="Bar Height (pixels)",
                value=float(self._state.height),
                min_value=26,
                max_value=52,
                step=2,
                unit="px",
                presets=[28, 34, 40, 46],
                id="stepper-height",
            )

        # Active Modules & Shortcuts
        with StatusCard("Taskbar Modules & Shortcut Links"):
            with Horizontal(classes="field-row"):
                yield Label("SettUings Launcher (⚙):", classes="field-label")
                yield Switch(value=self._state.show_settuings_launcher, id="sw-mod-settuings")

            with Horizontal(classes="field-row"):
                yield Label("Screen Recorder (wf-record-yad):", classes="field-label")
                yield Switch(value=self._state.show_wf_record, id="sw-mod-wf-record")

            with Horizontal(classes="field-row"):
                yield Label("Sway Workspaces:", classes="field-label")
                yield Switch(value=self._state.show_workspaces, id="sw-mod-workspaces")

            with Horizontal(classes="field-row"):
                yield Label("Active Window Title:", classes="field-label")
                yield Switch(value=self._state.show_window_title, id="sw-mod-window")

            with Horizontal(classes="field-row"):
                yield Label("Clock & Date:", classes="field-label")
                yield Switch(value=self._state.show_clock, id="sw-mod-clock")

            with Horizontal(classes="field-row"):
                yield Label("Hardware Tray (CPU/Sensors):", classes="field-label")
                yield Switch(value=self._state.show_hardware, id="sw-mod-hardware")

            with Horizontal(classes="field-row"):
                yield Label("Network Indicator:", classes="field-label")
                yield Switch(value=self._state.show_network, id="sw-mod-network")

            with Horizontal(classes="field-row"):
                yield Label("Volume & Audio:", classes="field-label")
                yield Switch(value=self._state.show_pulseaudio, id="sw-mod-pulseaudio")

            with Horizontal(classes="field-row"):
                yield Label("Bluetooth Status:", classes="field-label")
                yield Switch(value=self._state.show_bluetooth, id="sw-mod-bluetooth")

            with Horizontal(classes="field-row"):
                yield Label("Battery & Power:", classes="field-label")
                yield Switch(value=self._state.show_battery, id="sw-mod-battery")

            with Horizontal(classes="field-row"):
                yield Label("System Notification Tray:", classes="field-label")
                yield Switch(value=self._state.show_tray, id="sw-mod-tray")

            with Horizontal(classes="field-row"):
                yield Label("Power Drawer & Menu:", classes="field-label")
                yield Switch(value=self._state.show_power, id="sw-mod-power")

        # Clock & Formatting
        with StatusCard("Clock & Display Formats"):
            with Horizontal(classes="field-row"):
                yield Label("24-Hour Clock Format:", classes="field-label")
                yield Switch(value=self._state.clock_format_24h, id="sw-clock-24h")

            with Horizontal(classes="field-row"):
                yield Label("Show Date in Taskbar:", classes="field-label")
                yield Switch(value=self._state.clock_show_date, id="sw-clock-date")

        # Actions & Persistence
        with StatusCard("Actions & Live Reload"):
            with Horizontal(id="waybar-actions-row"):
                yield Button("💾 Save & Reload Waybar", variant="primary", id="btn-save-reload")
                yield Button("🔄 Restart Waybar Service", id="btn-restart-service")
            yield Label("", id="feedback-msg")

    def on_switch_changed(self, event: Switch.Changed) -> None:
        sw_id = event.switch.id
        val = event.value
        if sw_id == "sw-floating":
            self._state.floating = val
        elif sw_id == "sw-mod-settuings":
            self._state.show_settuings_launcher = val
        elif sw_id == "sw-mod-workspaces":
            self._state.show_workspaces = val
        elif sw_id == "sw-mod-window":
            self._state.show_window_title = val
        elif sw_id == "sw-mod-clock":
            self._state.show_clock = val
        elif sw_id == "sw-mod-hardware":
            self._state.show_hardware = val
        elif sw_id == "sw-mod-network":
            self._state.show_network = val
        elif sw_id == "sw-mod-pulseaudio":
            self._state.show_pulseaudio = val
        elif sw_id == "sw-mod-bluetooth":
            self._state.show_bluetooth = val
        elif sw_id == "sw-mod-battery":
            self._state.show_battery = val
        elif sw_id == "sw-mod-tray":
            self._state.show_tray = val
        elif sw_id == "sw-mod-power":
            self._state.show_power = val
        elif sw_id == "sw-clock-24h":
            self._state.clock_format_24h = val
        elif sw_id == "sw-clock-date":
            self._state.clock_show_date = val

    def _sync_state_from_widgets(self) -> None:
        """Force-synchronize state from all on-screen widgets before saving."""
        try:
            stepper = self.query_one("#stepper-height", ValueStepper)
            self._state.height = int(stepper.value)
        except Exception:
            pass

        try:
            pos = self.query_one("#sel-position", Select).value
            if pos:
                self._state.position = str(pos)
        except Exception:
            pass

        sw_mappings = [
            ("sw-floating", "floating"),
            ("sw-mod-settuings", "show_settuings_launcher"),
            ("sw-mod-workspaces", "show_workspaces"),
            ("sw-mod-window", "show_window_title"),
            ("sw-mod-clock", "show_clock"),
            ("sw-mod-hardware", "show_hardware"),
            ("sw-mod-network", "show_network"),
            ("sw-mod-pulseaudio", "show_pulseaudio"),
            ("sw-mod-bluetooth", "show_bluetooth"),
            ("sw-mod-battery", "show_battery"),
            ("sw-mod-tray", "show_tray"),
            ("sw-mod-power", "show_power"),
            ("sw-mod-wf-record", "show_wf_record"),
            ("sw-clock-24h", "clock_format_24h"),
            ("sw-clock-date", "clock_show_date"),
        ]
        for sw_id, attr in sw_mappings:
            try:
                setattr(self._state, attr, bool(self.query_one(f"#{sw_id}", Switch).value))
            except Exception:
                pass

    def on_select_changed(self, event: Select.Changed) -> None:
        if event.select.id == "sel-position" and event.value:
            self._state.position = str(event.value)

    def on_value_stepper_changed(self, event: ValueStepper.Changed) -> None:
        if event.stepper.id == "stepper-height":
            self._state.height = int(event.value)

    def on_button_pressed(self, event: Button.Pressed) -> None:
        btn_id = event.button.id
        feedback = self.query_one("#feedback-msg", Label)

        if btn_id == "btn-save-reload":
            self._sync_state_from_widgets()
            ok, msg = self.service.save_state(self._state)
            if ok:
                # Restart Waybar so that Wayland layer-shell re-creates the surface with the updated height
                r_ok, r_msg = self.service.restart_service()
                feedback.update(f"✓ {msg}  ({r_msg})")
                if hasattr(self.app, "notify"):
                    self.app.notify("Waybar configuration updated & applied", title="Waybar")
            else:
                feedback.update(f"✗ {msg}")

        elif btn_id == "btn-restart-service":
            ok, msg = self.service.restart_service()
            feedback.update(f"{'✓' if ok else 'ℹ'} {msg}")
            if hasattr(self.app, "notify"):
                self.app.notify(msg, title="Waybar Service")
