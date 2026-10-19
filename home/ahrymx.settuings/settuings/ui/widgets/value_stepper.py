"""Custom ValueStepper widget for intuitive numeric setting adjustments."""

from __future__ import annotations

from collections.abc import Sequence

from textual.app import ComposeResult
from textual.containers import Horizontal
from textual.message import Message
from textual.widget import Widget
from textual.widgets import Button, Label, Static

import settuings.ui.layouts as _layouts  # noqa: F401


class ValueStepper(Widget):
    """An interactive stepper with decrement/increment buttons and optional presets."""

    DEFAULT_CSS = """
    ValueStepper {
        height: auto;
        layout: vertical;
        margin: 0 0 1 0;
    }
    ValueStepper > .stepper-label-row {
        height: auto;
        min-height: 1;
        margin-bottom: 0;
    }
    ValueStepper .stepper-title {
        width: 1fr;
        height: auto;
        text-style: bold;
        color: $text;
    }
    ValueStepper > .stepper-controls-row {
        layout: wrap;
        height: auto;
        min-height: 3;
        align: left top;
    }
    ValueStepper Button.step-btn {
        min-width: 5;
        width: 5;
        height: 3;
        margin-right: 1;
        background: $surface;
        color: $primary-lighten-1;
        border: round $primary 50%;
        text-style: bold;
    }
    ValueStepper Button.step-btn:hover {
        background: $surface-lighten-1;
        color: $primary-lighten-2;
        border: round $primary;
    }
    ValueStepper Button#btn-inc {
        margin-right: 2;
    }
    ValueStepper .stepper-value-badge {
        width: 14;
        height: 3;
        content-align: center middle;
        background: $surface;
        border: round $primary;
        text-style: bold;
        color: $primary-lighten-2;
        margin-right: 1;
    }
    ValueStepper .stepper-preset-btn {
        min-width: 7;
        height: 3;
        margin-right: 1;
        background: $surface;
        color: $text-muted;
        border: round $surface-lighten-2 30%;
        text-style: bold;
    }
    ValueStepper .stepper-preset-btn:hover {
        background: $surface-lighten-1;
        color: $text;
        border: round $primary 60%;
    }
    ValueStepper .stepper-preset-btn.active-preset {
        background: $surface;
        color: $primary-lighten-2;
        border: round $primary;
        text-style: bold;
    }
    ValueStepper .stepper-preset-btn.active-preset:hover {
        background: $surface-lighten-1;
        color: $primary-lighten-2;
        border: round $primary-lighten-1;
    }
    """

    class Changed(Message):
        """Emitted when the value changes."""

        def __init__(self, stepper: ValueStepper, value: float) -> None:
            super().__init__()
            self.stepper = stepper
            self.value = value

    def __init__(
        self,
        title: str,
        value: float = 0.0,
        min_value: float = 0.0,
        max_value: float = 100.0,
        step: float = 1.0,
        unit: str = "",
        is_float: bool = False,
        presets: Sequence[float] | None = None,
        zero_label: str | None = None,
        id: str | None = None,
        classes: str | None = None,
    ) -> None:
        super().__init__(id=id, classes=classes)
        self.title = title
        self._value = value
        self.min_value = min_value
        self.max_value = max_value
        self.step = step
        self.unit = unit
        self.is_float = is_float
        self.presets = presets or []
        self.zero_label = zero_label

    @property
    def value(self) -> float:
        return self._value

    @value.setter
    def value(self, new_val: float) -> None:
        clamped = max(self.min_value, min(self.max_value, new_val))
        if not self.is_float:
            clamped = round(clamped)
        else:
            clamped = round(clamped, 2)
        if self._value != clamped:
            self._value = clamped
            self._update_display()
            self.post_message(self.Changed(self, self._value))

    def _format_value(self) -> str:
        if self.zero_label is not None and abs(self._value) < 0.0001:
            return self.zero_label
        if self.is_float:
            val_str = f"{self._value:.2f}"
        else:
            val_str = str(int(self._value))
        return f"{val_str}{self.unit}"

    def compose(self) -> ComposeResult:
        with Horizontal(classes="stepper-label-row"):
            yield Label(self.title, classes="stepper-title")
        with Horizontal(classes="stepper-controls-row"):
            yield Button("−", id="btn-dec", classes="step-btn")
            yield Static(self._format_value(), id="val-badge", classes="stepper-value-badge")
            yield Button("+", id="btn-inc", classes="step-btn")

            for p in self.presets:
                if self.zero_label is not None and abs(p) < 0.0001:
                    btn_text = self.zero_label
                else:
                    p_label = f"{p:.2f}" if self.is_float else str(int(p))
                    btn_text = f"{p_label}{self.unit}"
                clean_id = str(p).replace(".", "_").replace("-", "neg_")
                yield Button(
                    btn_text,
                    classes="stepper-preset-btn",
                    id=f"preset-{clean_id}",
                )

    def on_mount(self) -> None:
        self._update_display()

    def _update_display(self) -> None:
        try:
            badge = self.query_one("#val-badge", Static)
            badge.update(self._format_value())
            for p in self.presets:
                clean_id = str(p).replace(".", "_").replace("-", "neg_")
                btn = self.query_one(f"#preset-{clean_id}", Button)
                is_active = abs(self._value - p) < 0.001
                btn.set_class(is_active, "active-preset")
        except Exception:
            pass

    def on_button_pressed(self, event: Button.Pressed) -> None:
        event.stop()
        btn_id = event.button.id or ""
        if btn_id == "btn-dec":
            self.value -= self.step
        elif btn_id == "btn-inc":
            self.value += self.step
        elif btn_id.startswith("preset-"):
            try:
                raw_val = btn_id.replace("preset-", "").replace("neg_", "-").replace("_", ".")
                preset_val = float(raw_val)
                self.value = preset_val
            except ValueError:
                pass
