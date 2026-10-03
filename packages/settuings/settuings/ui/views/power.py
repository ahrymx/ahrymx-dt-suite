"""Power management and battery configuration view."""

from __future__ import annotations

from typing import TYPE_CHECKING

from textual.app import ComposeResult
from textual.containers import Horizontal
from textual.widgets import Button, Label, ProgressBar, Select, Static

from settuings.ui.views.base import SettuingsView
from settuings.ui.widgets.status_card import StatusCard
from settuings.ui.widgets.value_stepper import ValueStepper

if TYPE_CHECKING:
    from settuings.services.power import PowerService


class PowerView(SettuingsView):
    """Power and battery settings view."""

    view_title = "Power & Battery"
    view_subtitle = "Power profiles, display sleep, and idle timeouts"

    def __init__(self, power_service: PowerService, id: str | None = None) -> None:
        super().__init__(id=id)
        self.service = power_service
        self._loaded_select_values: dict[str, str] = {}

    def build(self) -> ComposeResult:
        state = self.service.get_state()

        if state.battery_present:
            with StatusCard("Battery Status"):
                with Horizontal(classes="value-row"):
                    yield Label("Battery Charge:", classes="field-label")
                    yield ProgressBar(total=100, show_eta=False, id="bat-meter")
                    chg_str = "Charging" if state.is_charging else "On battery"
                    yield Static(
                        f"{state.battery_percent}% ({chg_str})",
                        id="lbl-bat-info",
                        classes="field-value",
                    )

                with Horizontal(classes="value-row"):
                    yield Label("Time Remaining:", classes="field-label")
                    yield Static(
                        state.time_remaining or "Calculating...",
                        id="lbl-bat-time",
                        classes="field-value",
                    )
        else:
            with StatusCard("Power Source"):
                with Horizontal(classes="value-row"):
                    yield Label("Power Source:", classes="field-label")
                    yield Static(
                        "AC mains (desktop, no battery)", classes="field-value"
                    )

                with Horizontal(classes="value-row"):
                    yield Label("Battery Status:", classes="field-label")
                    yield Static("No internal battery detected", classes="field-value")

        with StatusCard("Performance & Energy Profile"):
            with Horizontal(classes="field-row"):
                yield Label("Power Profile:", classes="field-label")
                profiles = [
                    ("Performance (maximum speed)", "performance"),
                    ("Balanced (standard)", "balanced"),
                    ("Power saver (extends battery)", "power-saver"),
                ]
                self._loaded_select_values["sel-power-profile"] = state.current_profile
                yield Select(
                    profiles,
                    value=state.current_profile,
                    id="sel-power-profile",
                    classes="field-control",
                )

        with StatusCard("Display & Sleep Timeouts"):
            with Horizontal(classes="value-row"):
                yield Label("Idle Backend:", classes="field-label")
                if state.idle_backend_installed:
                    backend_desc = f"[bold green]● {state.idle_backend}[/]"
                    if state.idle_backend_path:
                        backend_desc += f" [dim]({state.idle_backend_path})[/]"
                    yield Static(backend_desc, id="lbl-idle-backend", classes="field-value")
                else:
                    yield Static(
                        "[bold red]⚠ Not Installed[/] [dim yellow](swayidle / hypridle)[/]",
                        id="lbl-idle-backend",
                        classes="field-value",
                    )

            if not state.idle_backend_installed:
                yield Label(
                    "No idle management backend installed (neither 'swayidle' nor 'hypridle' found in PATH).\n"
                    "   Timeout values will be saved to your settuings profile, but an idle daemon must be installed to enforce them.",
                    classes="idle-backend-notice idle-backend-warning",
                )
            else:
                yield Label(
                    f"ℹ  Idle timeouts are managed via '{state.idle_backend}'. Saving updates your idle configuration.",
                    classes="idle-backend-notice idle-backend-info",
                )

            yield ValueStepper(
                title="Turn off display after idle",
                value=float(state.screen_off_timeout_min),
                min_value=0,
                max_value=60,
                step=5,
                unit=" min",
                zero_label="Never",
                presets=[0, 5, 10, 15, 30],
                id="stepper-screen-timeout",
            )

            yield ValueStepper(
                title="Suspend system after idle",
                value=float(state.suspend_timeout_min),
                min_value=0,
                max_value=120,
                step=5,
                unit=" min",
                zero_label="Never",
                presets=[0, 15, 30, 60, 90],
                id="stepper-suspend-timeout",
            )

        with Horizontal(classes="actions-row"):
            yield Button("Save Power Settings", variant="success", id="btn-save-power")

    def after_build(self) -> None:
        state = self.service.get_state()
        if state.battery_present:
            try:
                bar = self.query_one("#bat-meter", ProgressBar)
                bar.progress = state.battery_percent
            except Exception:
                pass

    def on_select_changed(self, event: Select.Changed) -> None:
        if not event.select.id or not isinstance(event.value, str):
            return
        if event.value == self._loaded_select_values.get(event.select.id):
            return
        self._loaded_select_values[event.select.id] = event.value

        if event.select.id == "sel-power-profile":
            self.service.set_profile(event.value)  # type: ignore
            self.app.notify(f"Power profile set to {event.value}")

    def on_value_stepper_changed(self, event: ValueStepper.Changed) -> None:
        if event.stepper.id == "stepper-screen-timeout":
            self.service.set_screen_off_timeout(int(event.value))
        elif event.stepper.id == "stepper-suspend-timeout":
            self.service.set_suspend_timeout(int(event.value))

    def on_button_pressed(self, event: Button.Pressed) -> None:
        if event.button.id == "btn-save-power":
            try:
                screen_timeout = int(self.query_one("#stepper-screen-timeout", ValueStepper).value)
                suspend_timeout = int(
                    self.query_one("#stepper-suspend-timeout", ValueStepper).value
                )
                self.service.set_screen_off_timeout(screen_timeout)
                self.service.set_suspend_timeout(suspend_timeout)
                state = self.service.get_state()
                if state.idle_backend_installed:
                    self.app.notify(
                        f"Power & idle settings saved via {state.idle_backend}",
                        severity="information",
                    )
                else:
                    self.app.notify(
                        "Timeouts saved to profile (no idle daemon installed to enforce them)",
                        severity="warning",
                    )
            except Exception:
                pass

