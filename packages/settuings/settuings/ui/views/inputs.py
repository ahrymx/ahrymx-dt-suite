"""Peripherals view managing touchpads, keyboards, and mice."""

from __future__ import annotations

from typing import Any, TYPE_CHECKING

from textual.app import ComposeResult
from textual.containers import Horizontal, Vertical, VerticalScroll
from textual.widgets import Label, Select, Switch

from settuings.core.models import InputDevice
from settuings.ui.widgets.status_card import StatusCard
from settuings.ui.widgets.value_stepper import ValueStepper

if TYPE_CHECKING:
    from settuings.wm.base import WMBackend

KEYBOARD_LAYOUTS: list[tuple[str, str]] = [
    ("English (US)", "us"),
    ("English (UK)", "gb"),
    ("German (DE)", "de"),
    ("French (FR)", "fr"),
    ("Spanish (ES)", "es"),
    ("Italian (IT)", "it"),
    ("Japanese (JP)", "jp"),
    ("Portuguese (BR)", "br"),
    ("Portuguese (PT)", "pt"),
    ("Swedish (SE)", "se"),
    ("Norwegian (NO)", "no"),
    ("Danish (DK)", "dk"),
    ("Finnish (FI)", "fi"),
    ("Polish (PL)", "pl"),
    ("Russian (RU)", "ru"),
]


def _resolve_active_layout(active_name: str | None) -> str:
    if not active_name:
        return "us"
    name_clean = active_name.strip().strip("\"'").lower()
    for label, code in KEYBOARD_LAYOUTS:
        if code == name_clean or code in name_clean or label.lower() in name_clean:
            return code
    return name_clean


class InputsView(VerticalScroll):
    """Input devices configuration view."""

    DEFAULT_CSS = """
    InputsView {
        padding: 1 2;
        height: 1fr;
    }
    InputsView .field-row {
        height: 3;
        align: left middle;
        margin-bottom: 1;
    }
    InputsView .field-label {
        width: 24;
        height: 3;
        content-align: left middle;
        color: $text-muted;
    }
    InputsView .field-control {
        width: 38;
    }
    """

    def __init__(self, wm_backend: WMBackend, id: str | None = None) -> None:
        super().__init__(id=id)
        self.wm = wm_backend
        self._touchpad: InputDevice | None = None
        self._keyboard: InputDevice | None = None
        self._pointer: InputDevice | None = None
        self._loaded_select_values: dict[str, Any] = {}

    def compose(self) -> ComposeResult:
        devices = self.wm.inputs.get_inputs()
        for d in devices:
            if d.type == "touchpad" and not self._touchpad:
                self._touchpad = d
            elif d.type == "keyboard" and not self._keyboard:
                self._keyboard = d
            elif d.type == "pointer" and not self._pointer:
                self._pointer = d

        if not self._keyboard:
            self._keyboard = InputDevice(
                identifier="type:keyboard",
                name="All Keyboards",
                type="keyboard",
                repeat_delay=400,
                repeat_rate=30,
            )

        with Vertical(classes="view-header"):
            yield Label("⌨   Input Devices & Peripherals", classes="view-heading")
            yield Label(
                "Configure keyboard repeat rates, touchpad gestures, and mouse speed",
                classes="view-subheading",
            )

        # Touchpad Card
        with StatusCard(f"Touchpad ({self._touchpad.name if self._touchpad else 'Not Detected'})"):
            with Horizontal(classes="field-row"):
                yield Label("Tap to Click:", classes="field-label")
                yield Switch(
                    value=bool(self._touchpad.tap_to_click if self._touchpad else True),
                    id="sw-touchpad-tap",
                )

            with Horizontal(classes="field-row"):
                yield Label("Natural Scrolling:", classes="field-label")
                yield Switch(
                    value=bool(self._touchpad.natural_scroll if self._touchpad else True),
                    id="sw-touchpad-natural",
                )

            yield ValueStepper(
                title="Touchpad Acceleration Speed",
                value=float(
                    self._touchpad.accel_speed
                    if self._touchpad and self._touchpad.accel_speed is not None
                    else 0.2
                ),
                min_value=-1.0,
                max_value=1.0,
                step=0.1,
                is_float=True,
                presets=[-0.5, 0.0, 0.2, 0.5],
                id="stepper-touchpad-accel",
            )

        # Keyboard Card
        with StatusCard(f"Keyboard ({self._keyboard.name if self._keyboard else 'Standard'})"):
            yield ValueStepper(
                title="Repeat Delay (time before repeating starts)",
                value=float(
                    self._keyboard.repeat_delay
                    if self._keyboard and self._keyboard.repeat_delay
                    else 400
                ),
                min_value=100,
                max_value=1000,
                step=25,
                unit="ms",
                presets=[150, 250, 400, 600],
                id="stepper-kbd-delay",
            )

            yield ValueStepper(
                title="Repeat Rate (repeats per second)",
                value=float(
                    self._keyboard.repeat_rate
                    if self._keyboard and self._keyboard.repeat_rate
                    else 30
                ),
                min_value=5,
                max_value=200,
                step=5,
                unit="Hz",
                presets=[25, 50, 75, 100],
                id="stepper-kbd-rate",
            )

            with Horizontal(classes="field-row"):
                yield Label("Keyboard Layout:", classes="field-label")
                layout_options = list(KEYBOARD_LAYOUTS)
                cur_layout = _resolve_active_layout(
                    self._keyboard.xkb_active_layout_name if self._keyboard else None
                )
                if not any(code == cur_layout for _, code in layout_options):
                    layout_options.insert(0, (f"Custom ({cur_layout})", cur_layout))
                self._loaded_select_values["sel-kbd-layout"] = cur_layout
                yield Select(
                    layout_options,
                    value=cur_layout,
                    id="sel-kbd-layout",
                    classes="field-control",
                    allow_blank=False,
                )

        # Mouse / Pointer Card
        with StatusCard(
            f"Mouse / Pointer ({self._pointer.name if self._pointer else 'Standard Mouse'})"
        ):
            yield ValueStepper(
                title="Pointer Sensitivity",
                value=float(
                    self._pointer.accel_speed
                    if self._pointer and self._pointer.accel_speed is not None
                    else 0.0
                ),
                min_value=-1.0,
                max_value=1.0,
                step=0.1,
                is_float=True,
                presets=[-0.5, 0.0, 0.5],
                id="stepper-mouse-accel",
            )

            with Horizontal(classes="field-row"):
                yield Label("Acceleration Profile:", classes="field-label")
                profiles = [("Adaptive (Dynamic speed)", "adaptive"), ("Flat (1:1 Raw)", "flat")]
                cur_prof = (
                    self._pointer.accel_profile
                    if self._pointer and self._pointer.accel_profile
                    else "adaptive"
                )
                self._loaded_select_values["sel-mouse-profile"] = cur_prof
                yield Select(
                    profiles, value=cur_prof, id="sel-mouse-profile", classes="field-control"
                )

    def on_switch_changed(self, event: Switch.Changed) -> None:
        sw_id = event.switch.id
        if sw_id == "sw-touchpad-tap" and self._touchpad:
            self.wm.inputs.set_tap_to_click(self._touchpad.identifier, event.value)
            self._touchpad.tap_to_click = event.value
            self.app.notify(f"Tap-to-click {'enabled' if event.value else 'disabled'}")
        elif sw_id == "sw-touchpad-natural" and self._touchpad:
            self.wm.inputs.set_natural_scroll(self._touchpad.identifier, event.value)
            self._touchpad.natural_scroll = event.value
            self.app.notify(f"Natural scroll {'enabled' if event.value else 'disabled'}")

    def on_value_stepper_changed(self, event: ValueStepper.Changed) -> None:
        stepper_id = event.stepper.id
        if stepper_id == "stepper-touchpad-accel" and self._touchpad:
            self.wm.inputs.set_pointer_accel(self._touchpad.identifier, event.value)
            self._touchpad.accel_speed = event.value
        elif stepper_id == "stepper-mouse-accel" and self._pointer:
            self.wm.inputs.set_pointer_accel(self._pointer.identifier, event.value)
            self._pointer.accel_speed = event.value
        elif stepper_id in ("stepper-kbd-delay", "stepper-kbd-rate") and self._keyboard:
            delay = int(self.query_one("#stepper-kbd-delay", ValueStepper).value)
            rate = int(self.query_one("#stepper-kbd-rate", ValueStepper).value)
            self.wm.inputs.set_keyboard_repeat(self._keyboard.identifier, delay, rate)
            self._keyboard.repeat_delay = delay
            self._keyboard.repeat_rate = rate

    def on_select_changed(self, event: Select.Changed) -> None:
        if not event.select.id or self._loaded_select_values.get(event.select.id) == event.value:
            return
        self._loaded_select_values[event.select.id] = event.value

        if (
            event.select.id == "sel-mouse-profile"
            and self._pointer
            and isinstance(event.value, str)
        ):
            self.wm.inputs.set_accel_profile(self._pointer.identifier, event.value)
            self._pointer.accel_profile = event.value
        elif (
            event.select.id == "sel-kbd-layout"
            and self._keyboard
            and isinstance(event.value, str)
        ):
            self.wm.inputs.set_keyboard_layout(self._keyboard.identifier, event.value)
            self._keyboard.xkb_active_layout_name = event.value
            self.app.notify(f"Keyboard layout set to {event.value}")

    def update_wm_backend(self, new_wm: WMBackend) -> None:
        """Update active WM backend."""
        self.wm = new_wm
