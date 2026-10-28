"""Mock Window Manager Backend for testing, demos, and non-Sway environments."""

from __future__ import annotations

from collections.abc import Sequence

from settuings.core.models import (
    BorderConfig,
    BorderStyle,
    DisplayMode,
    FocusFollowsMouse,
    GapsConfig,
    InputDevice,
    Output,
    OutputApplyConfig,
    OutputPosition,
    OutputTransform,
    RenderBitDepth,
    WMCommandResult,
    Workspace,
)
from settuings.wm.base import (
    WMBackend,
    WMInputsManager,
    WMOutputsManager,
    WMWorkspaceManager,
)


class MockOutputsManager(WMOutputsManager):
    """Simulated display output manager."""

    supports_adaptive_sync = True
    supports_hdr = True
    supports_render_bit_depth = True

    def __init__(self, record_cmd_fn):
        self._record_cmd = record_cmd_fn
        self._outputs: dict[str, Output] = {
            "eDP-1": Output(
                name="eDP-1",
                make="Framework",
                model="FRANBMCP01",
                serial="0001",
                active=True,
                primary=True,
                current_mode=DisplayMode(width=2256, height=1504, refresh_rate=60.0),
                available_modes=[
                    DisplayMode(width=2256, height=1504, refresh_rate=60.0),
                    DisplayMode(width=1920, height=1080, refresh_rate=60.0),
                    DisplayMode(width=1680, height=1050, refresh_rate=60.0),
                ],
                position=OutputPosition(x=0, y=0),
                scale=1.5,
                transform="normal",
                adaptive_sync_status="unsupported",
                hdr_supported=False,
                focused=True,
            ),
            "DP-1": Output(
                name="DP-1",
                make="LG Electronics",
                model="27GP850",
                serial="102NTPC6G923",
                active=True,
                primary=False,
                current_mode=DisplayMode(width=2560, height=1440, refresh_rate=144.0),
                available_modes=[
                    DisplayMode(width=2560, height=1440, refresh_rate=144.0),
                    DisplayMode(width=2560, height=1440, refresh_rate=120.0),
                    DisplayMode(width=2560, height=1440, refresh_rate=60.0),
                    DisplayMode(width=1920, height=1080, refresh_rate=144.0),
                ],
                position=OutputPosition(x=1504, y=0),
                scale=1.0,
                transform="normal",
                adaptive_sync_status="enabled",
                hdr_supported=True,
                hdr_enabled=True,
                hdr_eotfs=["HDR10"],
                hdr_bt2020=True,
                hdr_max_luminance_nits=400,
                render_bit_depth="10",
                focused=False,
            ),
            "HDMI-A-1": Output(
                name="HDMI-A-1",
                make="Dell Inc.",
                model="U2720Q",
                serial="7V2N9P2",
                active=False,
                primary=False,
                current_mode=DisplayMode(width=3840, height=2160, refresh_rate=60.0),
                available_modes=[
                    DisplayMode(width=3840, height=2160, refresh_rate=60.0),
                    DisplayMode(width=2560, height=1440, refresh_rate=60.0),
                    DisplayMode(width=1920, height=1080, refresh_rate=60.0),
                ],
                position=OutputPosition(x=4064, y=0),
                scale=1.5,
                transform="normal",
                adaptive_sync_status="disabled",
                hdr_supported=True,
                hdr_eotfs=["HDR10", "HLG"],
                hdr_bt2020=True,
                hdr_max_luminance_nits=400,
                focused=False,
            ),
        }

    def get_outputs(self) -> list[Output]:
        return list(self._outputs.values())

    def apply_output_config(self, config: OutputApplyConfig) -> WMCommandResult:
        out = self._outputs.get(config.name)
        if not out:
            return WMCommandResult(success=False, command="output", error="Output not found")

        cmd_parts = [f"output {config.name}"]
        if not config.enabled:
            out.active = False
            res = WMCommandResult(success=True, command=f"output {config.name} disable")
            self._record_cmd(res)
            return res

        out.active = True
        cmd_parts.append("enable")

        if config.width and config.height:
            rate = config.refresh_rate or (
                out.current_mode.refresh_rate if out.current_mode else 60.0
            )
            out.current_mode = DisplayMode(
                width=config.width, height=config.height, refresh_rate=rate
            )
            cmd_parts.append(f"mode {config.width}x{config.height}@{rate:.1f}Hz")

        if config.scale is not None:
            out.scale = config.scale
            cmd_parts.append(f"scale {config.scale:.2f}")

        if config.pos_x is not None and config.pos_y is not None:
            out.position = OutputPosition(x=config.pos_x, y=config.pos_y)
            cmd_parts.append(f"pos {config.pos_x} {config.pos_y}")

        if config.transform is not None:
            out.transform = config.transform
            cmd_parts.append(f"transform {config.transform}")

        if config.adaptive_sync is not None:
            out.adaptive_sync_status = "enabled" if config.adaptive_sync else "disabled"
            cmd_parts.append(f"adaptive_sync {'on' if config.adaptive_sync else 'off'}")

        if config.render_bit_depth is not None:
            out.render_bit_depth = config.render_bit_depth
            cmd_parts.append(f"render_bit_depth {config.render_bit_depth}")

        if config.hdr is not None:
            out.hdr_enabled = config.hdr
            cmd_parts.append(f"hdr {'on' if config.hdr else 'off'}")

        full_cmd = "; ".join(cmd_parts)
        res = WMCommandResult(success=True, command=full_cmd)
        self._record_cmd(res)
        return res

    def set_output_enabled(self, name: str, enabled: bool) -> WMCommandResult:
        if name in self._outputs:
            self._outputs[name].active = enabled
        cmd = f"output {name} {'enable' if enabled else 'disable'}"
        res = WMCommandResult(success=True, command=cmd)
        self._record_cmd(res)
        return res

    def set_output_mode(
        self, name: str, width: int, height: int, refresh_rate: float | None = None
    ) -> WMCommandResult:
        if name in self._outputs:
            out = self._outputs[name]
            rate = refresh_rate or (out.current_mode.refresh_rate if out.current_mode else 60.0)
            out.current_mode = DisplayMode(width=width, height=height, refresh_rate=rate)
        cmd = f"output {name} mode {width}x{height}" + (
            f"@{refresh_rate:.1f}Hz" if refresh_rate else ""
        )
        res = WMCommandResult(success=True, command=cmd)
        self._record_cmd(res)
        return res

    def set_output_scale(self, name: str, scale: float) -> WMCommandResult:
        if name in self._outputs:
            self._outputs[name].scale = scale
        cmd = f"output {name} scale {scale:.2f}"
        res = WMCommandResult(success=True, command=cmd)
        self._record_cmd(res)
        return res

    def set_output_position(self, name: str, x: int, y: int) -> WMCommandResult:
        if name in self._outputs:
            self._outputs[name].position = OutputPosition(x=x, y=y)
        cmd = f"output {name} pos {x} {y}"
        res = WMCommandResult(success=True, command=cmd)
        self._record_cmd(res)
        return res

    def set_output_transform(self, name: str, transform: OutputTransform) -> WMCommandResult:
        if name in self._outputs:
            self._outputs[name].transform = transform
        cmd = f"output {name} transform {transform}"
        res = WMCommandResult(success=True, command=cmd)
        self._record_cmd(res)
        return res

    def set_output_adaptive_sync(self, name: str, enabled: bool) -> WMCommandResult:
        if name in self._outputs:
            self._outputs[name].adaptive_sync_status = "enabled" if enabled else "disabled"
        cmd = f"output {name} adaptive_sync {'on' if enabled else 'off'}"
        res = WMCommandResult(success=True, command=cmd)
        self._record_cmd(res)
        return res

    def set_output_hdr(self, name: str, enabled: bool) -> WMCommandResult:
        if name in self._outputs:
            self._outputs[name].hdr_enabled = enabled
        cmd = f"output {name} hdr {'on' if enabled else 'off'}"
        res = WMCommandResult(success=True, command=cmd)
        self._record_cmd(res)
        return res

    def set_output_render_bit_depth(self, name: str, depth: RenderBitDepth) -> WMCommandResult:
        if name in self._outputs:
            self._outputs[name].render_bit_depth = depth
        cmd = f"output {name} render_bit_depth {depth}"
        res = WMCommandResult(success=True, command=cmd)
        self._record_cmd(res)
        return res


class MockInputsManager(WMInputsManager):
    """Simulated input device manager."""

    def __init__(self, record_cmd_fn):
        self._record_cmd = record_cmd_fn
        self._inputs: dict[str, InputDevice] = {
            "1:1:AT_Translated_Set_2_keyboard": InputDevice(
                identifier="1:1:AT_Translated_Set_2_keyboard",
                name="AT Translated Set 2 keyboard",
                type="keyboard",
                vendor=1,
                product=1,
                repeat_delay=400,
                repeat_rate=30,
                xkb_layout_names=["English (US)", "German (Standard)", "Spanish (Latin America)"],
                xkb_active_layout_name="English (US)",
            ),
            "2:7:SynPS/2_Synaptics_TouchPad": InputDevice(
                identifier="2:7:SynPS/2_Synaptics_TouchPad",
                name="SynPS/2 Synaptics TouchPad",
                type="touchpad",
                vendor=2,
                product=7,
                tap_to_click=True,
                natural_scroll=True,
                accel_speed=0.2,
                accel_profile="adaptive",
                tap_and_drag=True,
                drag_lock=False,
                middle_emulation=True,
            ),
            "1133:16514:Logitech_MX_Master_3S": InputDevice(
                identifier="1133:16514:Logitech_MX_Master_3S",
                name="Logitech MX Master 3S",
                type="pointer",
                vendor=1133,
                product=16514,
                accel_speed=0.0,
                accel_profile="flat",
                natural_scroll=False,
            ),
        }

    def get_inputs(self) -> list[InputDevice]:
        return list(self._inputs.values())

    def set_tap_to_click(self, identifier: str, enabled: bool) -> WMCommandResult:
        if identifier in self._inputs:
            self._inputs[identifier].tap_to_click = enabled
        cmd = f'input "{identifier}" tap {"enabled" if enabled else "disabled"}'
        res = WMCommandResult(success=True, command=cmd)
        self._record_cmd(res)
        return res

    def set_natural_scroll(self, identifier: str, enabled: bool) -> WMCommandResult:
        if identifier in self._inputs:
            self._inputs[identifier].natural_scroll = enabled
        cmd = f'input "{identifier}" natural_scroll {"enabled" if enabled else "disabled"}'
        res = WMCommandResult(success=True, command=cmd)
        self._record_cmd(res)
        return res

    def set_pointer_accel(self, identifier: str, speed: float) -> WMCommandResult:
        clamped = max(-1.0, min(1.0, speed))
        if identifier in self._inputs:
            self._inputs[identifier].accel_speed = clamped
        cmd = f'input "{identifier}" pointer_accel {clamped:.2f}'
        res = WMCommandResult(success=True, command=cmd)
        self._record_cmd(res)
        return res

    def set_accel_profile(self, identifier: str, profile: str) -> WMCommandResult:
        if identifier in self._inputs:
            self._inputs[identifier].accel_profile = profile  # type: ignore
        cmd = f'input "{identifier}" accel_profile {profile}'
        res = WMCommandResult(success=True, command=cmd)
        self._record_cmd(res)
        return res

    def set_keyboard_repeat(self, identifier: str, delay_ms: int, rate_hz: int) -> WMCommandResult:
        if identifier in self._inputs:
            self._inputs[identifier].repeat_delay = delay_ms
            self._inputs[identifier].repeat_rate = rate_hz
        cmd = f'input "{identifier}" repeat_delay {delay_ms}; input "{identifier}" repeat_rate {rate_hz}'
        res = WMCommandResult(success=True, command=cmd)
        self._record_cmd(res)
        return res

    def set_keyboard_layout(self, identifier: str, layout: str) -> WMCommandResult:
        if identifier in self._inputs:
            self._inputs[identifier].xkb_active_layout_name = layout
        cmd = f'input "{identifier}" xkb_layout "{layout}"'
        res = WMCommandResult(success=True, command=cmd)
        self._record_cmd(res)
        return res


class MockWorkspaceManager(WMWorkspaceManager):
    """Simulated workspace manager."""

    def __init__(self, record_cmd_fn):
        self._record_cmd = record_cmd_fn
        self._gaps = GapsConfig(inner=12, outer=6)
        self._borders = BorderConfig(style="pixel", thickness=2)
        self._focus: FocusFollowsMouse = "yes"
        self._workspaces: list[Workspace] = [
            Workspace(
                num=1,
                name="1: Terminal",
                visible=True,
                focused=True,
                urgent=False,
                output="eDP-1",
                windows_count=3,
            ),
            Workspace(
                num=2,
                name="2: Web",
                visible=True,
                focused=False,
                urgent=False,
                output="DP-1",
                windows_count=2,
            ),
            Workspace(
                num=3,
                name="3: Code",
                visible=False,
                focused=False,
                urgent=False,
                output="DP-1",
                windows_count=4,
            ),
            Workspace(
                num=4,
                name="4: Music",
                visible=False,
                focused=False,
                urgent=False,
                output="eDP-1",
                windows_count=1,
            ),
            Workspace(
                num=5,
                name="5: Chat",
                visible=False,
                focused=False,
                urgent=True,
                output="DP-1",
                windows_count=1,
            ),
        ]

    def get_workspaces(self) -> list[Workspace]:
        return list(self._workspaces)

    def get_gaps(self) -> GapsConfig:
        return self._gaps

    def set_gaps(self, inner: int | None = None, outer: int | None = None) -> WMCommandResult:
        cmds: list[str] = []
        if inner is not None:
            self._gaps.inner = inner
            cmds.append(f"gaps inner all set {inner}")
        if outer is not None:
            self._gaps.outer = outer
            cmds.append(f"gaps outer all set {outer}")
        full_cmd = "; ".join(cmds) or "noop"
        res = WMCommandResult(success=True, command=full_cmd)
        self._record_cmd(res)
        return res

    def get_borders(self) -> BorderConfig:
        return self._borders

    def set_borders(self, style: BorderStyle, thickness: int = 2) -> WMCommandResult:
        self._borders = BorderConfig(style=style, thickness=thickness)
        cmd = f"default_border {style}" + (f" {thickness}" if style != "none" else "")
        res = WMCommandResult(success=True, command=cmd)
        self._record_cmd(res)
        return res

    def get_focus_follows_mouse(self) -> FocusFollowsMouse:
        return self._focus

    def set_focus_follows_mouse(self, mode: FocusFollowsMouse) -> WMCommandResult:
        self._focus = mode
        cmd = f"focus_follows_mouse {mode}"
        res = WMCommandResult(success=True, command=cmd)
        self._record_cmd(res)
        return res

    def reload_config(self) -> WMCommandResult:
        cmd = "reload"
        res = WMCommandResult(success=True, command=cmd)
        self._record_cmd(res)
        return res


class MockKeybindingManager:
    """Simulated keybinding manager for MockWMBackend."""

    def __init__(self, record_cmd_fn):
        from settuings.wm.sway.keybindings import Keybinding

        self._record_cmd = record_cmd_fn
        self._bindings = [
            Keybinding(
                combo="$mod+Return",
                action="exec alacritty",
                description="Launch terminal",
                tag="system",
            ),
            Keybinding(
                combo="$mod+d",
                action="exec wofi --show drun",
                description="Application launcher",
                tag="system",
            ),
            Keybinding(
                combo="$mod+Shift+q",
                action="kill",
                description="Close active window",
                tag="system",
            ),
            Keybinding(
                combo="$mod+f",
                action="fullscreen toggle",
                description="Toggle fullscreen",
                tag="system",
            ),
            Keybinding(
                combo="$mod+Shift+space",
                action="floating toggle",
                description="Toggle floating",
                tag="system",
            ),
            Keybinding(
                combo="$mod+b",
                action="splith",
                description="Split horizontally",
                tag="system",
            ),
            Keybinding(
                combo="$mod+v",
                action="splitv",
                description="Split vertically",
                tag="system",
            ),
            Keybinding(
                combo="$mod+1",
                action="workspace number 1",
                description="Switch to workspace 1",
                tag="system",
            ),
            Keybinding(
                combo="$mod+2",
                action="workspace number 2",
                description="Switch to workspace 2",
                tag="system",
            ),
            Keybinding(
                combo="XF86AudioRaiseVolume",
                action="exec pactl set-sink-volume @DEFAULT_SINK@ +5%",
                description="Volume up",
                tag="system",
            ),
            Keybinding(
                combo="XF86AudioLowerVolume",
                action="exec pactl set-sink-volume @DEFAULT_SINK@ -5%",
                description="Volume down",
                tag="system",
            ),
            Keybinding(
                combo="Mod4+d",
                action="exec wofi --show drun",
                description="Application launcher",
                tag="managed",
            ),
        ]

    def read_keybindings(self):
        return list(self._bindings)

    def set_binding_enabled(self, original, enabled: bool) -> WMCommandResult:
        for b in self._bindings:
            if b.combo == original.combo:
                b.tag = "system" if enabled else "disabled"
                b.action = original.action if enabled else "nop"
        cmd = f"bindsym {original.combo} {'nop' if not enabled else original.action}"
        res = WMCommandResult(success=True, command=cmd)
        self._record_cmd(res)
        return res

    def set_custom_binding(self, combo: str, action: str, description: str = "") -> WMCommandResult:
        from settuings.wm.sway.keybindings import Keybinding

        self._bindings = [b for b in self._bindings if b.combo != combo]
        self._bindings.append(
            Keybinding(combo=combo, action=action, description=description, tag="managed")
        )
        cmd = f"bindsym {combo} {action}"
        res = WMCommandResult(success=True, command=cmd)
        self._record_cmd(res)
        return res

    def delete_custom_binding(self, combo: str) -> WMCommandResult:
        self._bindings = [
            b
            for b in self._bindings
            if not (b.combo == combo and b.tag in ("managed", "overridden", "disabled"))
        ]
        cmd = f"unbindsym {combo}"
        res = WMCommandResult(success=True, command=cmd)
        self._record_cmd(res)
        return res

    def edit_custom_binding(
        self,
        old_combo: str,
        new_combo: str,
        new_action: str,
        new_description: str = "",
        enabled: bool = True,
    ) -> WMCommandResult:
        from settuings.wm.sway.keybindings import Keybinding

        self._bindings = [b for b in self._bindings if b.combo != old_combo]
        act = "nop" if not enabled else new_action
        tag = "disabled" if not enabled else "managed"
        self._bindings.append(
            Keybinding(combo=new_combo, action=act, description=new_description, tag=tag)
        )
        cmd = f"bindsym {new_combo} {act}"
        res = WMCommandResult(success=True, command=cmd)
        self._record_cmd(res)
        return res


class MockStartupManager:
    """Simulated startup manager for Sway exec / exec_always directives."""

    def __init__(self, record_cmd_fn):
        from settuings.wm.sway.startup import StartupEntry

        self._record_cmd = record_cmd_fn
        self._entries: list[StartupEntry] = [
            StartupEntry(cmd="waybar", exec_type="exec"),
            StartupEntry(cmd="mako", exec_type="exec"),
            StartupEntry(cmd="~/.config/sway/scripts/idle.sh", exec_type="exec_always"),
        ]

    def read_config(self):
        return list(self._entries)

    def write_config(self, entries) -> WMCommandResult:
        self._entries = list(entries)
        res = WMCommandResult(
            success=True, command=f"write settuings-startup.conf ({len(entries)} entries)"
        )
        self._record_cmd(res)
        return res

    def add(self, entry) -> WMCommandResult:
        if any(e.cmd == entry.cmd and e.exec_type == entry.exec_type for e in self._entries):
            res = WMCommandResult(
                success=False,
                command=f"add startup entry {entry.serialised}",
                error=f"Startup entry already exists: {entry.cmd!r}",
            )
            self._record_cmd(res)
            return res
        self._entries.append(entry)
        res = WMCommandResult(success=True, command=f"add startup entry {entry.serialised}")
        self._record_cmd(res)
        return res

    def edit(self, index: int, new_entry) -> WMCommandResult:
        if index < 0 or index >= len(self._entries):
            res = WMCommandResult(
                success=False,
                command=f"edit startup entry at index {index}",
                error=f"Index {index} out of range",
            )
            self._record_cmd(res)
            return res
        self._entries[index] = new_entry
        res = WMCommandResult(
            success=True,
            command=f"edit startup entry at index {index} -> {new_entry.serialised}",
        )
        self._record_cmd(res)
        return res

    def remove(self, cmd: str) -> WMCommandResult:
        filtered = [e for e in self._entries if e.cmd != cmd]
        if len(filtered) == len(self._entries):
            res = WMCommandResult(
                success=False,
                command=f"remove startup entry {cmd}",
                error=f"Entry not found: {cmd}",
            )
            self._record_cmd(res)
            return res
        self._entries = filtered
        res = WMCommandResult(success=True, command=f"remove startup entry {cmd}")
        self._record_cmd(res)
        return res

    def move_up(self, index: int) -> WMCommandResult:
        if index <= 0 or index >= len(self._entries):
            res = WMCommandResult(
                success=False,
                command=f"move startup entry at index {index} up",
                error="Cannot move up",
            )
            self._record_cmd(res)
            return res
        self._entries[index - 1], self._entries[index] = self._entries[index], self._entries[index - 1]
        res = WMCommandResult(success=True, command=f"move startup entry at index {index} up")
        self._record_cmd(res)
        return res

    def move_down(self, index: int) -> WMCommandResult:
        if index < 0 or index >= len(self._entries) - 1:
            res = WMCommandResult(
                success=False,
                command=f"move startup entry at index {index} down",
                error="Cannot move down",
            )
            self._record_cmd(res)
            return res
        self._entries[index + 1], self._entries[index] = self._entries[index], self._entries[index + 1]
        res = WMCommandResult(success=True, command=f"move startup entry at index {index} down")
        self._record_cmd(res)
        return res


class MockWMBackend(WMBackend):
    """High-fidelity simulated window manager backend for testing and demos."""

    def __init__(self):
        self._history: list[WMCommandResult] = []
        self._outputs = MockOutputsManager(self._record_command)
        self._inputs = MockInputsManager(self._record_command)
        self._workspaces = MockWorkspaceManager(self._record_command)
        self._keybindings = MockKeybindingManager(self._record_command)
        self._startup = MockStartupManager(self._record_command)

    def _record_command(self, result: WMCommandResult) -> None:
        self._history.append(result)
        if len(self._history) > 100:
            self._history.pop(0)

    @property
    def history(self) -> list[WMCommandResult]:
        return list(self._history)

    @property
    def name(self) -> str:
        return "mock"

    @property
    def display_name(self) -> str:
        return "Mock WM (Simulated Sway)"

    def is_available(self) -> bool:
        return True

    def get_version(self) -> str:
        return "mock-sway 1.9.0-simulated"

    @property
    def outputs(self) -> WMOutputsManager:
        return self._outputs

    @property
    def inputs(self) -> WMInputsManager:
        return self._inputs

    @property
    def workspaces(self) -> WMWorkspaceManager:
        return self._workspaces

    @property
    def keybindings(self) -> MockKeybindingManager:
        return self._keybindings

    @property
    def startup(self) -> MockStartupManager:
        return self._startup

    def get_command_history(self) -> Sequence[WMCommandResult]:
        return tuple(self._history)
