"""Audio and Sound configuration view."""

from __future__ import annotations

from typing import TYPE_CHECKING

from textual.app import ComposeResult
from textual.containers import Horizontal, Vertical, VerticalScroll
from textual.widgets import Button, Label, Select, Switch

from settuings.ui.widgets.status_card import StatusCard
from settuings.ui.widgets.value_stepper import ValueStepper

if TYPE_CHECKING:
    from settuings.services.audio import AudioService


class AudioView(VerticalScroll):
    """Audio output and input configuration view."""

    DEFAULT_CSS = """
    AudioView {
        padding: 1 2;
        height: 1fr;
    }
    AudioView .field-row {
        height: 3;
        align: left middle;
        margin-bottom: 1;
    }
    AudioView .field-label {
        width: 24;
        height: 3;
        content-align: left middle;
        color: $text-muted;
    }
    AudioView .field-control {
        width: 38;
    }
    """

    def __init__(self, audio_service: AudioService, id: str | None = None) -> None:
        super().__init__(id=id)
        self.service = audio_service
        self._loaded_select_values: dict[str, str] = {}

    def compose(self) -> ComposeResult:
        state = self.service.get_state()

        with Vertical(classes="view-header"):
            yield Label("🔊  Audio & Sound Settings", classes="view-heading")
            yield Label(
                "Manage master volume, microphone input levels, and active audio devices",
                classes="view-subheading",
            )

        with StatusCard("Output Volume & Device"):
            with Horizontal(classes="field-row"):
                yield Label("Output Device:", classes="field-label")
                out_opts = [(d.name, d.id) for d in state.output_devices] or [
                    ("Default Output", "default")
                ]
                valid_out_ids = {opt[1] for opt in out_opts}
                out_val = state.active_output_id if state.active_output_id in valid_out_ids else out_opts[0][1]
                self._loaded_select_values["sel-audio-sink"] = out_val
                yield Select(
                    out_opts,
                    value=out_val,
                    id="sel-audio-sink",
                    classes="field-control",
                )

            yield ValueStepper(
                title="Master Output Volume",
                value=float(state.master_volume),
                min_value=0,
                max_value=100,
                step=5,
                unit="%",
                presets=[0, 25, 50, 75, 100],
                id="stepper-master-vol",
            )

            with Horizontal(classes="field-row"):
                yield Label("Mute Output:", classes="field-label")
                yield Switch(value=state.is_muted, id="sw-master-mute")

            with Horizontal(classes="field-row"):
                yield Button("Test Sound 🔔", variant="primary", id="btn-test-sound")

        with StatusCard("Input (Microphone)"):
            with Horizontal(classes="field-row"):
                yield Label("Input Device:", classes="field-label")
                in_opts = [(d.name, d.id) for d in state.input_devices] or [
                    ("Default Input", "default")
                ]
                valid_in_ids = {opt[1] for opt in in_opts}
                in_val = state.active_input_id if state.active_input_id in valid_in_ids else in_opts[0][1]
                self._loaded_select_values["sel-audio-source"] = in_val
                yield Select(
                    in_opts,
                    value=in_val,
                    id="sel-audio-source",
                    classes="field-control",
                )

            yield ValueStepper(
                title="Input Volume",
                value=float(state.input_volume),
                min_value=0,
                max_value=100,
                step=5,
                unit="%",
                presets=[0, 50, 80, 100],
                id="stepper-input-vol",
            )

            with Horizontal(classes="field-row"):
                yield Label("Mute Microphone:", classes="field-label")
                yield Switch(value=state.input_muted, id="sw-input-mute")

    def on_value_stepper_changed(self, event: ValueStepper.Changed) -> None:
        if event.stepper.id == "stepper-master-vol":
            self.service.set_master_volume(int(event.value))
        elif event.stepper.id == "stepper-input-vol":
            self.service.set_input_volume(int(event.value))

    def on_switch_changed(self, event: Switch.Changed) -> None:
        if event.switch.id == "sw-master-mute":
            self.service.set_master_mute(event.value)
            self.app.notify(f"Master audio {'muted' if event.value else 'unmuted'}")
        elif event.switch.id == "sw-input-mute":
            self.service.set_input_mute(event.value)
            self.app.notify(f"Microphone {'muted' if event.value else 'unmuted'}")

    def on_select_changed(self, event: Select.Changed) -> None:
        if not event.select.id or not isinstance(event.value, str):
            return
        if event.value == self._loaded_select_values.get(event.select.id):
            return
        self._loaded_select_values[event.select.id] = event.value

        if event.select.id == "sel-audio-sink":
            self.service.set_active_output(event.value)
            state = self.service.get_state()
            try:
                stepper = self.query_one("#stepper-master-vol", ValueStepper)
                if int(stepper.value) != state.master_volume:
                    stepper.value = float(state.master_volume)
                sw_mute = self.query_one("#sw-master-mute", Switch)
                if sw_mute.value != state.is_muted:
                    sw_mute.value = state.is_muted
            except Exception:
                pass
            self.app.notify("Switched audio output device")
        elif event.select.id == "sel-audio-source":
            self.service.set_active_input(event.value)
            state = self.service.get_state()
            try:
                stepper = self.query_one("#stepper-input-vol", ValueStepper)
                if int(stepper.value) != state.input_volume:
                    stepper.value = float(state.input_volume)
                sw_mute = self.query_one("#sw-input-mute", Switch)
                if sw_mute.value != state.input_muted:
                    sw_mute.value = state.input_muted
            except Exception:
                pass
            self.app.notify("Switched microphone device")

    def on_button_pressed(self, event: Button.Pressed) -> None:
        if event.button.id == "btn-test-sound":
            self.app.bell()
            self.service.play_test_sound()
            self.app.notify("Playing test chime 🔔", severity="information")
