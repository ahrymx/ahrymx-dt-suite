"""Window Manager (Sway) behavior, gaps, borders, and workspace view."""

from __future__ import annotations

from typing import TYPE_CHECKING

from textual.app import ComposeResult
from textual.containers import Horizontal, Vertical, VerticalScroll
from textual.widgets import Button, DataTable, Label, Select, Static, Switch

from settuings.ui.dialogs.keybinding_dialog import KeybindingDialog
from settuings.ui.widgets.status_card import StatusCard
from settuings.ui.widgets.value_stepper import ValueStepper

if TYPE_CHECKING:
    from settuings.wm.base import WMBackend


class WMView(VerticalScroll):
    """Compositor behavior and window manager view."""

    DEFAULT_CSS = """
    WMView {
        padding: 1 2;
        height: 1fr;
    }
    WMView .field-row {
        height: 3;
        align: left middle;
        margin-bottom: 1;
    }
    WMView .field-label {
        width: 24;
        height: 3;
        content-align: left middle;
        color: $text-muted;
    }
    WMView .field-control {
        width: 38;
    }
    WMView #wm-actions-row {
        height: 3;
        margin-top: 1;
        align: left middle;
    }
    WMView #wm-actions-row Button {
        margin-right: 2;
    }
    WMView #kb-actions-row {
        height: 3;
        margin-bottom: 1;
        align: left middle;
    }
    WMView #kb-actions-row Button {
        margin-right: 2;
    }
    WMView #table-workspaces {
        height: auto;
        min-height: 5;
        max-height: 8;
        margin-bottom: 1;
    }
    WMView #table-keybindings {
        height: 11;
        min-height: 8;
        margin-bottom: 1;
    }
    WMView #kb-filter-row {
        height: 3;
        align: left middle;
        margin-bottom: 1;
    }
    WMView #kb-filter-row .field-label {
        width: auto;
        margin-right: 1;
    }
    WMView #kb-filter-row #kb-count-label {
        color: $text-muted;
        margin-left: 2;
    }
    WMView #log-command-history {
        height: auto;
        min-height: 5;
        background: $surface;
        border: round $surface-lighten-1;
        padding: 0 1;
    }
    """

    def __init__(self, wm_backend: WMBackend, id: str | None = None) -> None:
        super().__init__(id=id)
        self.wm = wm_backend
        self._loaded_select_values: dict[str, str] = {}

    def compose(self) -> ComposeResult:
        with Vertical(classes="view-header"):
            yield Label("🪟  Window Manager Settings", classes="view-heading")
            yield Label(
                "Tweak window gaps, borders, focus policy, and keyboard shortcuts",
                classes="view-subheading",
            )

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
            with Horizontal(id="wm-actions-row", classes="action-row"):
                yield Button("Reload WM Config", variant="warning", id="btn-wm-reload")
                yield Button("Apply All Settings", variant="success", id="btn-wm-apply")
            yield Static("Recent IPC commands executed will appear here.", id="log-command-history")

        with StatusCard("Keybindings & Shortcuts"):
            with Horizontal(id="kb-actions-row", classes="action-row"):
                yield Button("Add Shortcut", variant="success", id="btn-kb-add")
                yield Button("Edit Shortcut", variant="primary", id="btn-kb-edit")
                yield Button(
                    "Toggle Shortcut (nop override)", variant="default", id="btn-kb-toggle"
                )
                yield Button("Delete Shortcut", variant="error", id="btn-kb-delete")
                yield Button("Refresh Shortcuts", variant="default", id="btn-kb-refresh")
            with Horizontal(id="kb-filter-row"):
                yield Label("Hide Defaults (sway config):", classes="field-label")
                yield Switch(value=False, id="sw-hide-defaults")
                yield Label("", id="kb-count-label")
            kb_table = DataTable(id="table-keybindings")
            kb_table.cursor_type = "row"
            kb_table.zebra_stripes = True
            yield kb_table

        with StatusCard("Active Workspaces"):
            table = DataTable(id="table-workspaces")
            table.cursor_type = "row"
            table.zebra_stripes = True
            yield table

    def on_mount(self) -> None:
        self._refresh_workspaces_table()
        self._refresh_keybindings_table()
        self._update_log_history()

    def _refresh_workspaces_table(self) -> None:
        try:
            table = self.query_one("#table-workspaces", DataTable)
            table.clear(columns=True)
            table.add_columns("ID", "Name", "Output", "Status")
            workspaces = self.wm.workspaces.get_workspaces()
            for ws in workspaces:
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

    def _refresh_keybindings_table(self, select_combo: str | None = None) -> None:
        try:
            table = self.query_one("#table-keybindings", DataTable)
            prev_combo = select_combo or self._get_selected_keybinding_combo()
            table.clear(columns=True)
            table.add_columns("Key Combo", "Action", "Category", "Source", "Status", "Description")

            hide_defaults = False
            try:
                hide_defaults = self.query_one("#sw-hide-defaults", Switch).value
            except Exception:
                pass

            if self.wm.keybindings:
                all_bindings = self.wm.keybindings.read_keybindings()
                sys_count = sum(1 for b in all_bindings if b.tag == "system")
                settuings_count = len(all_bindings) - sys_count

                if hide_defaults:
                    bindings = [b for b in all_bindings if b.tag != "system"]
                else:
                    bindings = all_bindings

                for b in bindings:
                    stat_str = (
                        "[bold red]Disabled (nop)[/]" if b.is_disabled else "[bold green]Active[/]"
                    )
                    source_str = (
                        "[dim]sway config[/]"
                        if b.tag == "system"
                        else (
                            "[bold yellow]override[/]"
                            if b.tag == "overridden"
                            else (
                                "[bold red]nop override[/]"
                                if b.tag == "disabled"
                                else "[bold cyan]settuings[/]"
                            )
                        )
                    )
                    table.add_row(
                        b.combo,
                        b.action,
                        b.category,
                        source_str,
                        stat_str,
                        b.description or "",
                        key=b.combo,
                    )

                if prev_combo:
                    for idx, b in enumerate(bindings):
                        if b.combo == prev_combo:
                            table.move_cursor(row=idx, column=0)
                            break

                try:
                    count_lbl = self.query_one("#kb-count-label", Label)
                    if hide_defaults:
                        count_lbl.update(
                            f"Showing {len(bindings)} Settuings shortcuts ({sys_count} defaults hidden)"
                        )
                    else:
                        count_lbl.update(
                            f"Showing all {len(bindings)} shortcuts ({sys_count} defaults, {settuings_count} Settuings)"
                        )
                except Exception:
                    pass
        except Exception:
            pass

    def _get_selected_keybinding_combo(self) -> str | None:
        try:
            table = self.query_one("#table-keybindings", DataTable)
            if table.row_count > 0 and table.cursor_coordinate is not None:
                row_key, _ = table.coordinate_to_cell_key(table.cursor_coordinate)
                return str(row_key.value) if hasattr(row_key, "value") else str(row_key)
        except Exception:
            pass
        return None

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
            self._refresh_workspaces_table()
            self._refresh_keybindings_table()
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
        elif btn_id == "btn-kb-refresh":
            self._refresh_keybindings_table()
            self.app.notify("Refreshed keybindings", severity="information")
        elif btn_id == "btn-kb-add":
            self.app.push_screen(KeybindingDialog(binding=None), self._handle_dialog_result)
        elif btn_id == "btn-kb-edit":
            self._open_edit_dialog()
        elif btn_id == "btn-kb-delete":
            combo = self._get_selected_keybinding_combo()
            if not combo:
                self.app.notify("Select a keybinding row from the table first", severity="warning")
                return
            if self.wm.keybindings:
                bindings = {b.combo: b for b in self.wm.keybindings.read_keybindings()}
                target = bindings.get(combo)
                if target:
                    if target.tag == "system":
                        self.app.notify(
                            "Cannot delete system default bindings from sway config. Use Toggle (nop) to disable it.",
                            severity="warning",
                        )
                        return
                    self.wm.keybindings.delete_custom_binding(combo)
                    self.wm.workspaces.reload_config()
                    self.app.notify(
                        f"Deleted Settuings shortcut {combo} (Sway reloaded)",
                        severity="information",
                    )
                    self._refresh_keybindings_table()
                    self._update_log_history()
        elif btn_id == "btn-kb-toggle":
            combo = self._get_selected_keybinding_combo()
            if not combo:
                self.app.notify("Select a keybinding row from the table first", severity="warning")
                return
            if self.wm.keybindings:
                bindings = {b.combo: b for b in self.wm.keybindings.read_keybindings()}
                target = bindings.get(combo)
                if target:
                    new_state = target.is_disabled
                    self.wm.keybindings.set_binding_enabled(target, new_state)
                    self.wm.workspaces.reload_config()
                    self.app.notify(
                        f"{'Enabled' if new_state else 'Disabled (nop override)'} {combo} (Sway reloaded)",
                        severity="information",
                    )
                    self._refresh_keybindings_table(select_combo=combo)
                    self._update_log_history()

    def on_switch_changed(self, event: Switch.Changed) -> None:
        if event.switch.id == "sw-hide-defaults":
            self._refresh_keybindings_table()

    def on_data_table_row_selected(self, event: DataTable.RowSelected) -> None:
        if event.data_table.id == "table-keybindings":
            self._open_edit_dialog()

    def _open_edit_dialog(self) -> None:
        combo = self._get_selected_keybinding_combo()
        if not combo:
            self.app.notify("Select a keybinding row from the table first", severity="warning")
            return
        if self.wm.keybindings:
            bindings = {b.combo: b for b in self.wm.keybindings.read_keybindings()}
            target = bindings.get(combo)
            if target:
                self.app.push_screen(
                    KeybindingDialog(binding=target),
                    self._handle_dialog_result,
                )

    def _handle_dialog_result(self, result: dict | None) -> None:
        if not result or not self.wm.keybindings:
            return
        action = result.get("action")
        if action == "add":
            combo = result["combo"]
            cmd = result["command"]
            desc = result.get("description", "")
            self.wm.keybindings.set_custom_binding(combo=combo, action=cmd, description=desc)
            self.wm.workspaces.reload_config()
            self.app.notify(
                f"Added shortcut {combo} -> {cmd} (Sway reloaded)", severity="information"
            )
            self._refresh_keybindings_table(select_combo=combo)
            self._update_log_history()
        elif action == "delete":
            combo = result["combo"]
            self.wm.keybindings.delete_custom_binding(combo)
            self.wm.workspaces.reload_config()
            self.app.notify(
                f"Deleted Settuings shortcut {combo} (Sway reloaded)", severity="information"
            )
            self._refresh_keybindings_table()
            self._update_log_history()
        elif action == "edit_system_nop":
            binding = result["binding"]
            new_state = result["enabled"]
            if binding.is_disabled == new_state:
                self.wm.keybindings.set_binding_enabled(binding, new_state)
                self.wm.workspaces.reload_config()
                self.app.notify(
                    f"{'Enabled' if new_state else 'Disabled (nop override)'} {binding.combo} (Sway reloaded)",
                    severity="information",
                )
                self._refresh_keybindings_table(select_combo=binding.combo)
                self._update_log_history()
        elif action == "edit":
            old_combo = result["old_combo"]
            combo = result["combo"]
            cmd = result["command"]
            desc = result.get("description", "")
            enabled = result.get("enabled", True)
            self.wm.keybindings.edit_custom_binding(
                old_combo=old_combo,
                new_combo=combo,
                new_action=cmd,
                new_description=desc,
                enabled=enabled,
            )
            self.wm.workspaces.reload_config()
            self.app.notify(f"Updated shortcut {combo} (Sway reloaded)", severity="information")
            self._refresh_keybindings_table(select_combo=combo)
            self._update_log_history()

    def update_wm_backend(self, new_wm: WMBackend) -> None:
        """Update active WM backend and refresh view widgets."""
        self.wm = new_wm
        try:
            self.query_one(".wm-badge", Static).update(f"[{self.wm.display_name}]")
            self._refresh_workspaces_table()
            self._refresh_keybindings_table()
            self._update_log_history()
        except Exception:
            pass
