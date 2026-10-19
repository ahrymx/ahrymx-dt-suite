"""Audio and Sound configuration view."""

from __future__ import annotations

import re
from typing import TYPE_CHECKING

from textual.app import ComposeResult
from textual.containers import Horizontal
from textual.widgets import Button, Label, Select, Switch

from settuings.ui.views.base import SettuingsView
from settuings.ui.widgets.status_card import StatusCard
from settuings.ui.widgets.value_stepper import ValueStepper

if TYPE_CHECKING:
    from settuings.services.audio import AudioService


class AudioView(SettuingsView):
    """Audio output and input configuration view."""

    view_title = "Audio & Sound"
    view_subtitle = "Master volume, microphone levels, and the active devices"

    def __init__(self, audio_service: AudioService, id: str | None = None) -> None:
        super().__init__(id=id)
        self.service = audio_service
        self._loaded_select_values: dict[str, str] = {}
        self._app_stepper_to_stream_id: dict[str, str] = {}
        self._app_switch_to_stream_id: dict[str, str] = {}
        self._app_stream_names: dict[str, str] = {}

    def build(self) -> ComposeResult:
        state = self.service.get_state()
        self._app_stepper_to_stream_id.clear()
        self._app_switch_to_stream_id.clear()
        self._app_stream_names.clear()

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

            with Horizontal(classes="actions-row"):
                yield Button("Test Sound", variant="primary", id="btn-test-sound")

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

        with StatusCard("App Audio Controls", id="card-app-audio"):
            if not state.app_streams:
                yield Label("No applications are currently playing audio.", classes="field-hint")
                with Horizontal(classes="actions-row"):
                    yield Button("Refresh Apps", variant="default", id="btn-refresh-apps")
            else:
                for stream in state.app_streams:
                    clean_id = re.sub(r"[^a-zA-Z0-9_-]", "_", stream.id)
                    stepper_id = f"stepper-app-vol-{clean_id}"
                    switch_id = f"sw-app-mute-{clean_id}"
                    self._app_stepper_to_stream_id[stepper_id] = stream.id
                    self._app_switch_to_stream_id[switch_id] = stream.id
                    self._app_stream_names[stream.id] = stream.name

                    if stream.description and stream.description.lower() != stream.name.lower():
                        with Horizontal(classes="value-row"):
                            yield Label(f"{stream.name}:", classes="field-label")
                            yield Label(stream.description, classes="field-value")

                    yield ValueStepper(
                        title=f"{stream.name} Volume",
                        value=float(stream.volume),
                        min_value=0,
                        max_value=100,
                        step=5,
                        unit="%",
                        presets=[0, 25, 50, 75, 100],
                        id=stepper_id,
                    )

                    with Horizontal(classes="field-row"):
                        yield Label(f"Mute {stream.name}:", classes="field-label")
                        yield Switch(value=stream.is_muted, id=switch_id)

                with Horizontal(classes="actions-row"):
                    yield Button("Refresh Apps", variant="default", id="btn-refresh-apps")

    def on_value_stepper_changed(self, event: ValueStepper.Changed) -> None:
        if event.stepper.id == "stepper-master-vol":
            self.service.set_master_volume(int(event.value))
        elif event.stepper.id == "stepper-input-vol":
            self.service.set_input_volume(int(event.value))
        elif event.stepper.id and event.stepper.id in self._app_stepper_to_stream_id:
            stream_id = self._app_stepper_to_stream_id[event.stepper.id]
            self.service.set_app_volume(stream_id, int(event.value))

    def on_switch_changed(self, event: Switch.Changed) -> None:
        if event.switch.id == "sw-master-mute":
            self.service.set_master_mute(event.value)
            self.app.notify(f"Master audio {'muted' if event.value else 'unmuted'}")
        elif event.switch.id == "sw-input-mute":
            self.service.set_input_mute(event.value)
            self.app.notify(f"Microphone {'muted' if event.value else 'unmuted'}")
        elif event.switch.id and event.switch.id in self._app_switch_to_stream_id:
            stream_id = self._app_switch_to_stream_id[event.switch.id]
            self.service.set_app_mute(stream_id, event.value)
            name = self._app_stream_names.get(stream_id, "Application")
            self.app.notify(f"{name} {'muted' if event.value else 'unmuted'}")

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
            self.app.notify("Playing test chime", severity="information")
        elif event.button.id == "btn-refresh-apps":
            self.service.get_state(force_refresh=True)
            self.rebuild()
            self.app.notify("Refreshed application audio streams")
