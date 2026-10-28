"""Displays and Outputs settings view, and which workspaces are on them.

The Active Workspaces card came from WMView, where it sat under gaps and
borders with nothing to do with either. A workspace row names the output it is
on, and this page is where the outputs are drawn, so the two answer each other:
the canvas says which monitors there are, the table says what is on them.
"""

from __future__ import annotations

from typing import TYPE_CHECKING

from textual.app import ComposeResult
from textual.containers import Horizontal
from textual.widgets import Button, DataTable, Label, Select, Static, Switch

from settuings.core.models import Output, OutputApplyConfig, RenderBitDepth
from settuings.ui.views.base import SettuingsView
from settuings.ui.widgets.display_canvas import DisplayLayoutCanvas
from settuings.ui.widgets.status_card import StatusCard
from settuings.ui.widgets.value_stepper import ValueStepper

if TYPE_CHECKING:
    from settuings.wm.base import WMBackend


class DisplaysView(SettuingsView):
    """Display and monitor configuration view."""

    view_title = "Displays & Output Layout"
    view_subtitle = "Monitor arrangement, resolution, scaling, and the live workspaces"


    BIT_DEPTH_OPTIONS: list[tuple[str, str]] = [
        ("8-bit (SDR)", "8"),
        ("10-bit (HDR / deep colour)", "10"),
    ]

    def __init__(self, wm_backend: WMBackend, id: str | None = None) -> None:
        super().__init__(id=id)
        self.wm = wm_backend
        self._outputs: list[Output] = []
        self._selected_output: Output | None = None

    def build(self) -> ComposeResult:
        self._outputs = self.wm.outputs.get_outputs()
        if self._outputs:
            self._selected_output = self._outputs[0]

        yield DisplayLayoutCanvas(
            outputs=self._outputs,
            selected_name=self._selected_output.name if self._selected_output else None,
            id="display-canvas",
        )

        with StatusCard("Selected Display Settings", id="card-display-settings"):
            with Horizontal(classes="value-row"):
                yield Label("Output Name:", classes="field-label")
                yield Static(
                    self._selected_output.display_title if self._selected_output else "None",
                    id="lbl-display-name",
                    classes="field-value",
                )

            with Horizontal(classes="field-row"):
                yield Label("Enable Display:", classes="field-label")
                yield Switch(
                    value=self._selected_output.active if self._selected_output else True,
                    id="sw-display-enabled",
                )

            with Horizontal(classes="field-row"):
                yield Label("Resolution:", classes="field-label")
                modes = self._get_mode_options()
                current_mode_val = self._get_current_mode_val()
                yield Select(
                    modes, value=current_mode_val, id="sel-display-res", classes="field-control"
                )

            yield ValueStepper(
                title="Display Scale Factor",
                value=self._selected_output.scale if self._selected_output else 1.0,
                min_value=0.5,
                max_value=3.0,
                step=0.25,
                unit="x",
                is_float=True,
                presets=[1.0, 1.25, 1.5, 1.75, 2.0],
                id="stepper-display-scale",
            )

            with Horizontal(classes="field-row"):
                yield Label("Orientation:", classes="field-label")
                transforms = [
                    ("Normal (0°)", "normal"),
                    ("90° Clockwise", "90"),
                    ("180° Inverted", "180"),
                    ("270° Counter-Clockwise", "270"),
                ]
                cur_tf = self._selected_output.transform if self._selected_output else "normal"
                yield Select(
                    transforms, value=cur_tf, id="sel-display-transform", classes="field-control"
                )

            with Horizontal(classes="value-row"):
                yield Label("Adaptive Sync (VRR):", classes="field-label")
                yield Static(
                    self._selected_output.adaptive_sync_label
                    if self._selected_output
                    else "Unknown",
                    id="lbl-display-adaptive-sync-status",
                    classes="field-value",
                )

            with Horizontal(classes="field-row"):
                yield Label("Adaptive Sync:", classes="field-label")
                yield Switch(
                    value=self._selected_output.adaptive_sync_enabled
                    if self._selected_output
                    else False,
                    id="sw-display-adaptive-sync",
                )

            with Horizontal(classes="value-row"):
                yield Label("HDR Status:", classes="field-label")
                yield Static(
                    self._selected_output.hdr_label if self._selected_output else "Unknown",
                    id="lbl-display-hdr-status",
                    classes="field-value",
                )

            with Horizontal(classes="field-row"):
                yield Label("HDR (HDR10 / WCG):", classes="field-label")
                yield Switch(
                    value=self._selected_output.hdr_enabled if self._selected_output else False,
                    id="sw-display-hdr",
                )

            with Horizontal(classes="field-row"):
                yield Label("Colour Bit Depth:", classes="field-label")
                yield Select(
                    self.BIT_DEPTH_OPTIONS,
                    value=self._selected_output.render_bit_depth if self._selected_output else "8",
                    id="sel-display-bitdepth",
                    classes="field-control",
                )

            with Horizontal(classes="actions-row"):
                yield Button("Apply Changes", variant="success", id="btn-apply-display")
                yield Button("Reset", variant="default", id="btn-reset-display")

        with StatusCard("Active Workspaces"):
            table = DataTable(id="table-workspaces")
            table.cursor_type = "row"
            table.zebra_stripes = True
            yield table

    def after_build(self) -> None:
        # The card contents are mounted by the time this runs, so the HDR
        # and Adaptive Sync controls can be brought in line with the backend straight away.
        self._update_adaptive_sync_controls()
        self._update_hdr_controls()
        self._refresh_workspaces_table()

    def _refresh_workspaces_table(self) -> None:
        try:
            table = self.query_one("#table-workspaces", DataTable)
            table.clear(columns=True)
            table.add_columns("ID", "Name", "Output", "Status")
            for ws in self.wm.workspaces.get_workspaces():
                status_parts = []
                if ws.focused:
                    status_parts.append("● Focused")
                elif ws.visible:
                    status_parts.append("○ Visible")
                if ws.urgent:
                    status_parts.append("! Urgent")
                status_str = " | ".join(status_parts) or "Hidden"
                table.add_row(str(ws.num), ws.name, ws.output, status_str)
        except Exception:
            pass

    def _get_mode_options(self) -> list[tuple[str, str]]:
        if not self._selected_output:
            return [("1920x1080 @ 60Hz", "1920x1080@60.0")]
        options: list[tuple[str, str]] = []
        for m in self._selected_output.available_modes:
            val = f"{m.width}x{m.height}@{m.refresh_rate:.1f}"
            options.append((m.label, val))
        if not options and self._selected_output.current_mode:
            m = self._selected_output.current_mode
            val = f"{m.width}x{m.height}@{m.refresh_rate:.1f}"
            options.append((m.label, val))
        if not options:
            options.append(("1920x1080 @ 60Hz", "1920x1080@60.0"))
        return options

    @property
    def _adaptive_sync_capable_backend(self) -> bool:
        """Whether the running compositor supports Adaptive Sync / VRR control."""
        return bool(getattr(self.wm.outputs, "supports_adaptive_sync", False))

    @property
    def _hdr_capable_backend(self) -> bool:
        """Whether the running compositor can switch HDR on an output."""
        return bool(getattr(self.wm.outputs, "supports_hdr", False))

    @property
    def _bit_depth_capable_backend(self) -> bool:
        """Whether the running compositor can set bits per colour channel."""
        return bool(getattr(self.wm.outputs, "supports_render_bit_depth", False))

    def _hdr_advisory(self) -> str | None:
        """Advisory note about HDR on this compositor, shown but never blocking."""
        advisory = getattr(self.wm.outputs, "hdr_advisory", None)
        if advisory is None:
            return None
        try:
            return advisory()
        except Exception:
            return None

    def _get_current_mode_val(self) -> str:
        if self._selected_output and self._selected_output.current_mode:
            m = self._selected_output.current_mode
            return f"{m.width}x{m.height}@{m.refresh_rate:.1f}"
        return "1920x1080@60.0"

    def on_display_layout_canvas_selected(self, event: DisplayLayoutCanvas.Selected) -> None:
        """Handle user selecting a monitor from canvas buttons."""
        name = event.output_name
        for out in self._outputs:
            if out.name == name:
                self._selected_output = out
                self._update_controls_for_selected()
                break

    def _update_controls_for_selected(self) -> None:
        if not self._selected_output:
            return
        try:
            self.query_one("#lbl-display-name", Static).update(self._selected_output.display_title)
            self.query_one("#sw-display-enabled", Switch).value = self._selected_output.active
            self.query_one(
                "#stepper-display-scale", ValueStepper
            ).value = self._selected_output.scale

            sel_res = self.query_one("#sel-display-res", Select)
            modes = self._get_mode_options()
            sel_res.set_options(modes)
            sel_res.value = self._get_current_mode_val()

            sel_tf = self.query_one("#sel-display-transform", Select)
            sel_tf.value = self._selected_output.transform

            self._update_adaptive_sync_controls()
            self._update_hdr_controls()
        except Exception:
            pass

    def _update_adaptive_sync_controls(self) -> None:
        """Sync Adaptive Sync status text and switch with the selection."""
        if not self._selected_output or not self.query("#sw-display-adaptive-sync"):
            return
        status = self.query_one("#lbl-display-adaptive-sync-status", Static)
        sw_as = self.query_one("#sw-display-adaptive-sync", Switch)

        status.update(self._selected_output.adaptive_sync_label)
        with sw_as.prevent(Switch.Changed):
            sw_as.value = self._selected_output.adaptive_sync_enabled
        sw_as.disabled = not self._adaptive_sync_capable_backend

    def _update_hdr_controls(self) -> None:
        """Sync HDR status text, switch, and bit depth with the selection."""
        if not self._selected_output or not self.query("#sw-display-hdr"):
            return
        status = self.query_one("#lbl-display-hdr-status", Static)
        sw_hdr = self.query_one("#sw-display-hdr", Switch)
        sel_depth = self.query_one("#sel-display-bitdepth", Select)

        # The panel's capability plus an advisory note where one applies. The
        # control stays usable: if the compositor refuses the directive, its own
        # error is reported on apply rather than pre-emptively locking the switch.
        label = self._selected_output.hdr_label
        advisory = self._hdr_advisory()
        status.update(f"{label} — {advisory}" if advisory else label)

        with sw_hdr.prevent(Switch.Changed):
            sw_hdr.value = self._selected_output.hdr_enabled
        sel_depth.value = self._selected_output.render_bit_depth

        sw_hdr.disabled = not self._hdr_capable_backend
        sel_depth.disabled = not self._bit_depth_capable_backend

    def on_switch_changed(self, event: Switch.Changed) -> None:
        """HDR scanout needs 10-bit colour, so raise the depth alongside it."""
        if event.switch.id != "sw-display-hdr" or not event.value:
            return
        sel_depth = self.query_one("#sel-display-bitdepth", Select)
        if sel_depth.value != "10":
            sel_depth.value = "10"
            self.app.notify(
                "HDR requires 10-bit colour — bit depth raised to 10-bit",
                severity="information",
            )

    def on_button_pressed(self, event: Button.Pressed) -> None:
        btn_id = event.button.id
        if btn_id == "btn-apply-display":
            self._apply_changes()
        elif btn_id == "btn-reset-display":
            self._reload_outputs()

    def _apply_changes(self) -> None:
        if not self._selected_output:
            return

        sw_enabled = self.query_one("#sw-display-enabled", Switch).value
        scale_val = self.query_one("#stepper-display-scale", ValueStepper).value
        sel_res = self.query_one("#sel-display-res", Select).value
        sel_tf = self.query_one("#sel-display-transform", Select).value
        adaptive_sync_on = self.query_one("#sw-display-adaptive-sync", Switch).value
        hdr_on = self.query_one("#sw-display-hdr", Switch).value
        sel_depth = self.query_one("#sel-display-bitdepth", Select).value
        depth: RenderBitDepth = "10" if sel_depth == "10" else "8"

        width = None
        height = None
        refresh = None
        if sel_res and isinstance(sel_res, str) and "@" in sel_res:
            res_part, rate_part = sel_res.split("@")
            w_str, h_str = res_part.split("x")
            width = int(w_str)
            height = int(h_str)
            refresh = float(rate_part)

        config = OutputApplyConfig(
            name=self._selected_output.name,
            enabled=sw_enabled,
            width=width,
            height=height,
            refresh_rate=refresh,
            scale=scale_val,
            transform=sel_tf if isinstance(sel_tf, str) else "normal",  # type: ignore
            adaptive_sync=adaptive_sync_on if self._adaptive_sync_capable_backend else None,
            hdr=hdr_on if self._hdr_capable_backend else None,
            render_bit_depth=depth if self._bit_depth_capable_backend else None,
        )

        if (
            adaptive_sync_on
            and self._adaptive_sync_capable_backend
            and not self._selected_output.adaptive_sync_supported
        ):
            self.app.notify(
                f"{self._selected_output.name} does not advertise Adaptive Sync — compositor may refuse it",
                severity="warning",
            )

        if hdr_on and self._hdr_capable_backend and self._selected_output.hdr_supported is False:
            self.app.notify(
                f"{self._selected_output.name} does not advertise HDR — it may be ignored",
                severity="warning",
            )

        res = self.wm.outputs.apply_output_config(config)
        if res.success:
            self.app.notify(
                f"Applied display config for {self._selected_output.name}", severity="information"
            )
        else:
            self.app.notify(f"Failed to apply config: {res.error}", severity="error")

        self._reload_outputs()

    def _reload_outputs(self) -> None:
        self._outputs = self.wm.outputs.get_outputs()
        cur_name = self._selected_output.name if self._selected_output else ""
        for out in self._outputs:
            if out.name == cur_name:
                self._selected_output = out
                break
        else:
            if self._outputs:
                self._selected_output = self._outputs[0]

        canvas = self.query_one("#display-canvas", DisplayLayoutCanvas)
        canvas.update_outputs(
            self._outputs, self._selected_output.name if self._selected_output else None
        )
        self._update_controls_for_selected()
        # An output coming or going moves workspaces between monitors, so the
        # table below the canvas is stale the moment the canvas is not.
        self._refresh_workspaces_table()

    def update_wm_backend(self, new_wm: WMBackend) -> None:
        """Take a different backend and read the whole view from it again."""
        self.wm = new_wm
        self.rebuild()
