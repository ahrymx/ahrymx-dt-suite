"""How the compositor draws windows: gaps, borders, focus, and the IPC log.

Three things used to share this page with those: the keybinding table (now
`wm_keys.py`) and the live workspace list (now a card on the Displays page,
where the outputs those workspaces sit on are already drawn). What is left is
one topic -- the geometry of a window -- plus the Apply/Reload pair, which stays
here because it reads the steppers and selects above it.
"""

from __future__ import annotations

from typing import TYPE_CHECKING

from textual.app import ComposeResult
from textual.containers import Horizontal
from textual.widgets import Button, Label, Select, Static

from settuings.ui.views.base import SettuingsView
from settuings.ui.widgets.status_card import StatusCard
from settuings.ui.widgets.value_stepper import ValueStepper

if TYPE_CHECKING:
    from settuings.wm.base import WMBackend


class WMView(SettuingsView):
    """Compositor behavior and window manager view."""

    view_title = "Window Layout"
    view_subtitle = "Gaps, borders, and focus policy"

    def __init__(self, wm_backend: WMBackend, id: str | None = None) -> None:
        super().__init__(id=id)
        self.wm = wm_backend
        self._loaded_select_values: dict[str, str] = {}

    def build(self) -> ComposeResult:
        gaps = self.wm.workspaces.get_gaps()
        borders = self.wm.workspaces.get_borders()
        focus = self.wm.workspaces.get_focus_follows_mouse()

        with StatusCard("Window Gaps & Margins"):
            yield ValueStepper(
                title="Inner Window Gaps (between windows)",
                value=float(gaps.inner),
                min_value=0,
                max_value=64,
                step=2,
                unit="px",
                presets=[0, 5, 10, 15, 20],
                id="stepper-gaps-inner",
            )
            yield ValueStepper(
                title="Outer Window Gaps (screen edges)",
                value=float(gaps.outer),
                min_value=0,
                max_value=64,
                step=2,
                unit="px",
                presets=[0, 5, 10, 15, 20],
                id="stepper-gaps-outer",
            )

        with StatusCard("Borders & Focus Policy"):
            with Horizontal(classes="field-row"):
                yield Label("Default Border Style:", classes="field-label")
                border_styles = [
                    ("Pixel (Minimal)", "pixel"),
                    ("Normal (Titlebar)", "normal"),
                    ("None (Borderless)", "none"),
                ]
                self._loaded_select_values["sel-border-style"] = borders.style
                yield Select(
                    border_styles,
                    value=borders.style,
                    id="sel-border-style",
                    classes="field-control",
                )

            yield ValueStepper(
                title="Border Thickness",
                value=float(borders.thickness),
                min_value=1,
                max_value=10,
                step=1,
                unit="px",
                presets=[1, 2, 3, 4],
                id="stepper-border-thickness",
            )

            with Horizontal(classes="field-row"):
                yield Label("Focus Follows Mouse:", classes="field-label")
                focus_options = [
                    ("Yes (Focus under mouse)", "yes"),
                    ("No (Click to focus)", "no"),
                    ("Always (Force focus)", "always"),
                ]
                self._loaded_select_values["sel-focus-mode"] = focus
                yield Select(
                    focus_options, value=focus, id="sel-focus-mode", classes="field-control"
                )

        with StatusCard("Compositor Actions & IPC Log"):
            with Horizontal(classes="actions-row"):
                yield Button("Reload WM Config", variant="warning", id="btn-wm-reload")
                yield Button("Apply All Settings", variant="success", id="btn-wm-apply")
            yield Static("Recent IPC commands executed will appear here.", id="log-command-history")

    def after_build(self) -> None:
        self._update_log_history()

    def _update_log_history(self) -> None:
        try:
            log_widget = self.query_one("#log-command-history", Static)
            history = self.wm.get_command_history()
            if not history:
                log_widget.update("No IPC commands executed yet.")
                return
            recent = list(history)[-5:]
            lines = []
            for item in recent:
                icon = "✓" if item.success else "✗"
                color = "green" if item.success else "red"
                lines.append(f"[{color}]{icon} {item.command}[/{color}]")
            log_widget.update("\n".join(lines))
        except Exception:
            pass

    def on_value_stepper_changed(self, event: ValueStepper.Changed) -> None:
        stepper_id = event.stepper.id
        if stepper_id == "stepper-gaps-inner":
            self.wm.workspaces.set_gaps(inner=int(event.value))
            self._update_log_history()
        elif stepper_id == "stepper-gaps-outer":
            self.wm.workspaces.set_gaps(outer=int(event.value))
            self._update_log_history()
        elif stepper_id == "stepper-border-thickness":
            sel_style = self.query_one("#sel-border-style", Select).value
            if isinstance(sel_style, str):
                res = self.wm.workspaces.set_borders(style=sel_style, thickness=int(event.value))  # type: ignore
                self._update_log_history()
                if res.success:
                    self.app.notify(f"Border thickness set to {int(event.value)}px", severity="information")
                else:
                    self.app.notify(f"Border thickness error: {res.error}", severity="error")

    def on_select_changed(self, event: Select.Changed) -> None:
        if not event.select.id or not isinstance(event.value, str):
            return
        if event.value == self._loaded_select_values.get(event.select.id):
            return
        self._loaded_select_values[event.select.id] = event.value

        select_id = event.select.id
        if select_id == "sel-border-style":
            thick = int(self.query_one("#stepper-border-thickness", ValueStepper).value)
            res = self.wm.workspaces.set_borders(style=event.value, thickness=thick)  # type: ignore
            self._update_log_history()
            if res.success:
                self.app.notify(f"Border style set to {event.value}", severity="information")
            else:
                self.app.notify(f"Border style error: {res.error}", severity="error")
        elif select_id == "sel-focus-mode":
            res = self.wm.workspaces.set_focus_follows_mouse(mode=event.value)  # type: ignore
            self._update_log_history()
            if res.success:
                self.app.notify(f"Focus policy set to {event.value}", severity="information")
            else:
                self.app.notify(f"Focus policy error: {res.error}", severity="error")

    def on_button_pressed(self, event: Button.Pressed) -> None:
        btn_id = event.button.id
        if btn_id == "btn-wm-reload":
            res = self.wm.workspaces.reload_config()
            if res.success:
                self.app.notify("Reloaded window manager configuration", severity="information")
            else:
                self.app.notify(f"Reload failed: {res.error}", severity="error")
            self._update_log_history()
        elif btn_id == "btn-wm-apply":
            inner = int(self.query_one("#stepper-gaps-inner", ValueStepper).value)
            outer = int(self.query_one("#stepper-gaps-outer", ValueStepper).value)
            style = str(self.query_one("#sel-border-style", Select).value)
            thick = int(self.query_one("#stepper-border-thickness", ValueStepper).value)
            focus = str(self.query_one("#sel-focus-mode", Select).value)

            self.wm.workspaces.set_gaps(inner=inner, outer=outer)
            self.wm.workspaces.set_borders(style=style, thickness=thick)  # type: ignore
            self.wm.workspaces.set_focus_follows_mouse(mode=focus)  # type: ignore
            reload_res = self.wm.workspaces.reload_config()
            if reload_res.success:
                self.app.notify("Applied window manager parameters & reloaded config", severity="information")
            else:
                self.app.notify("Applied window manager parameters", severity="information")
            self._update_log_history()

    def update_wm_backend(self, new_wm: WMBackend) -> None:
        """Take a different backend and read the whole view from it again.

        A backend swap changes every answer on this screen -- the gaps, the
        borders, the focus policy, the command log -- so it is the one case
        where redrawing the lot is also the simplest thing to do.
        """
        self.wm = new_wm
        self.rebuild()
