"""Appearance, themes, fonts, and styling view."""

from __future__ import annotations

from typing import TYPE_CHECKING, Any

from textual.app import ComposeResult
from textual.containers import Horizontal, Vertical, VerticalScroll
from textual.widgets import Label, Select, Switch

from settuings.ui.widgets.status_card import StatusCard
from settuings.ui.widgets.value_stepper import ValueStepper

if TYPE_CHECKING:
    from settuings.services.appearance import AppearanceService


class AppearanceView(VerticalScroll):
    """Appearance and desktop themes view."""

    DEFAULT_CSS = """
    AppearanceView {
        padding: 1 2;
        height: 1fr;
    }
    AppearanceView .field-row {
        height: 3;
        align: left middle;
        margin-bottom: 1;
    }
    AppearanceView .field-label {
        width: 24;
        height: 3;
        content-align: left middle;
        color: $text-muted;
    }
    AppearanceView .field-control {
        width: 38;
    }
    """

    def __init__(self, appearance_service: AppearanceService, id: str | None = None) -> None:
        super().__init__(id=id)
        self.service = appearance_service
        self._loaded_select_values: dict[str, Any] = {}

    def compose(self) -> ComposeResult:
        state = self.service.get_state()

        with Vertical(classes="view-header"):
            yield Label("🎨  Appearance & Desktop Themes", classes="view-heading")
            yield Label(
                "Customize TUI color theme, GTK application styles, icon packs, cursors, and fonts",
                classes="view-subheading",
            )

        with StatusCard("Theme & Color Scheme"):
            with Horizontal(classes="field-row"):
                yield Label("TUI Theme:", classes="field-label")
                tui_themes = [
                    ("Tokyo Night (Modern Slate)", "tokyo-night"),
                    ("Catppuccin Mocha (Pastel Dark)", "catppuccin-mocha"),
                    ("Nord (Arctic Ice)", "nord"),
                    ("Dracula (Vampire Dark)", "dracula"),
                    ("Gruvbox (Retro Warm)", "gruvbox"),
                    ("Flexoki (E-Paper Dark)", "flexoki"),
                    ("Textual Classic Dark", "textual-dark"),
                ]
                current_tui = getattr(self.app, "theme", state.tui_theme)
                self._loaded_select_values["sel-tui-theme"] = current_tui
                yield Select(
                    tui_themes,
                    value=current_tui,
                    id="sel-tui-theme",
                    classes="field-control",
                )

            with Horizontal(classes="field-row"):
                yield Label("Dark Mode:", classes="field-label")
                yield Switch(value=state.dark_mode, id="sw-dark-mode")

            with Horizontal(classes="field-row"):
                yield Label("GTK Theme:", classes="field-label")
                themes = [
                    ("Adwaita Dark", "Adwaita-dark"),
                    ("Adwaita Light", "Adwaita"),
                    ("Nordic", "Nordic"),
                    ("Catppuccin Mocha", "Catppuccin-Mocha"),
                    ("Dracula", "Dracula"),
                ]
                self._loaded_select_values["sel-gtk-theme"] = state.gtk_theme
                yield Select(
                    themes, value=state.gtk_theme, id="sel-gtk-theme", classes="field-control"
                )

            with Horizontal(classes="field-row"):
                yield Label("Icon Theme:", classes="field-label")
                icons = [
                    ("Papirus Dark", "Papirus-Dark"),
                    ("Papirus Light", "Papirus-Light"),
                    ("Adwaita", "Adwaita"),
                    ("Breeze", "breeze"),
                ]
                self._loaded_select_values["sel-icon-theme"] = state.icon_theme
                yield Select(
                    icons, value=state.icon_theme, id="sel-icon-theme", classes="field-control"
                )

        with StatusCard("Cursor & Typography"):
            yield ValueStepper(
                title="Cursor Pointer Size",
                value=float(state.cursor_size),
                min_value=16,
                max_value=48,
                step=4,
                unit="px",
                presets=[16, 24, 32, 48],
                id="stepper-cursor-size",
            )

            yield ValueStepper(
                title="System Font Size",
                value=float(state.font_size),
                min_value=8.0,
                max_value=24.0,
                step=0.5,
                unit="pt",
                is_float=True,
                presets=[9.0, 10.0, 11.0, 12.0, 14.0],
                id="stepper-font-size",
            )

    def on_switch_changed(self, event: Switch.Changed) -> None:
        if event.switch.id == "sw-dark-mode":
            self.service.set_dark_mode(event.value)
            self.app.notify(f"Theme switched to {'Dark' if event.value else 'Light'} mode")

    def on_select_changed(self, event: Select.Changed) -> None:
        if not event.select.id or self._loaded_select_values.get(event.select.id) == event.value:
            return
        self._loaded_select_values[event.select.id] = event.value

        if event.select.id == "sel-tui-theme" and isinstance(event.value, str):
            self.app.theme = event.value
            self.service.set_tui_theme(event.value)
            self.app.notify(f"TUI theme switched to {event.value}", severity="information")
        elif event.select.id == "sel-gtk-theme" and isinstance(event.value, str):
            self.service.set_gtk_theme(event.value)
            self.app.notify(f"GTK theme set to {event.value}")
        elif event.select.id == "sel-icon-theme" and isinstance(event.value, str):
            self.service.set_icon_theme(event.value)
            self.app.notify(f"Icon theme set to {event.value}")

    def on_value_stepper_changed(self, event: ValueStepper.Changed) -> None:
        if event.stepper.id == "stepper-cursor-size":
            self.service.set_cursor_size(int(event.value))
        elif event.stepper.id == "stepper-font-size":
            self.service.set_font_size(float(event.value))
