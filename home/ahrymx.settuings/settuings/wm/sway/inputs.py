"""Sway implementation of input peripherals management (keyboards, touchpads, mice)."""

from __future__ import annotations

import logging
from typing import TYPE_CHECKING

from settuings.core.models import (
    DeviceType,
    InputDevice,
    WMCommandResult,
)
from settuings.wm.base import WMInputsManager
from settuings.wm.sway.managed import ManagedConf

if TYPE_CHECKING:
    from pathlib import Path

    from settuings.wm.sway.ipc import SwayIPCClient

logger = logging.getLogger(__name__)


def _parse_input_blocks(lines: list[str]) -> dict[str, dict[str, str]]:
    """Parse Sway input configuration blocks and single-line directives.

    Returns a dict mapping target (e.g. 'type:keyboard', 'type:touchpad',
    'type:pointer', or specific device identifier) to property key-value pairs.
    """
    blocks: dict[str, dict[str, str]] = {}
    current_target: str | None = None
    depth = 0

    for line in lines:
        stripped = line.strip()
        if not stripped or stripped.startswith("#"):
            continue

        if current_target is None:
            # Check for block start: input <target> {
            if stripped.startswith("input ") and "{" in stripped:
                header = stripped.split("{")[0].strip()
                parts = header.split(None, 1)
                if len(parts) == 2:
                    current_target = parts[1].strip().strip("\"'")
                    depth = stripped.count("{") - stripped.count("}")
                    if current_target not in blocks:
                        blocks[current_target] = {}
                continue

            # Check for single-line directive: input <target> <key> <val>
            if stripped.startswith("input "):
                parts = stripped.split()
                if len(parts) >= 4:
                    target = parts[1].strip("\"'")
                    key = parts[2]
                    val = " ".join(parts[3:]).strip("\"'")
                    if target not in blocks:
                        blocks[target] = {}
                    blocks[target][key] = val
            continue

        # Inside a block
        depth += stripped.count("{") - stripped.count("}")
        if depth <= 0:
            current_target = None
            continue

        if "{" not in stripped and "}" not in stripped:
            parts = stripped.split(None, 1)
            if len(parts) == 2:
                key = parts[0].strip()
                val = parts[1].strip().strip("\"'")
                blocks[current_target][key] = val

    return blocks


class SwayInputsManager(WMInputsManager):
    """Manages input devices via Sway IPC and persists settings to settuings-inputs.conf."""

    def __init__(
        self,
        ipc: SwayIPCClient,
        managed_conf: ManagedConf | None = None,
        sway_config_path: Path | None = None,
    ):
        self._ipc = ipc
        self._managed_conf = managed_conf
        self.sway_config_path = sway_config_path
        self._saved_blocks = self._read_saved_input_config()

    def _read_saved_input_config(self) -> dict[str, dict[str, str]]:
        """Read saved input configuration, overlaying managed conf on top of main sway config."""
        blocks: dict[str, dict[str, str]] = {}

        if self.sway_config_path and self.sway_config_path.exists():
            try:
                sys_lines = self.sway_config_path.read_text(encoding="utf-8").splitlines()
                for tgt, kv in _parse_input_blocks(sys_lines).items():
                    blocks[tgt] = dict(kv)
            except Exception as exc:
                logger.debug("Failed reading sway config for inputs: %s", exc)

        if self._managed_conf and self._managed_conf.exists():
            try:
                managed_lines = self._managed_conf.read()
                for tgt, kv in _parse_input_blocks(managed_lines).items():
                    if tgt not in blocks:
                        blocks[tgt] = {}
                    blocks[tgt].update(kv)
            except Exception as exc:
                logger.debug("Failed reading managed input config: %s", exc)

        return blocks

    def _persist_inputs(self) -> None:
        """Write all configured input blocks into settuings-inputs.conf atomically."""
        if not self._managed_conf:
            return

        if "type:keyboard" in self._saved_blocks and "xkb_layout" not in self._saved_blocks["type:keyboard"]:
            self._saved_blocks["type:keyboard"]["xkb_layout"] = '"us"'

        lines: list[str] = []
        priority = {"type:keyboard": 0, "type:touchpad": 1, "type:pointer": 2}
        sorted_targets = sorted(
            self._saved_blocks.keys(),
            key=lambda t: (priority.get(t, 99), t),
        )

        for target in sorted_targets:
            props = self._saved_blocks[target]
            if not props:
                continue
            lines.append(f"input {target} {{")
            for k, v in sorted(props.items()):
                lines.append(f"    {k} {v}")
            lines.append("}")
            lines.append("")

        if lines and lines[-1] == "":
            lines.pop()

        try:
            self._managed_conf.write(lines)
        except Exception as exc:
            logger.debug("Failed writing managed input config: %s", exc)

    def get_inputs(self) -> list[InputDevice]:
        """Fetch input devices from Sway IPC and overlay persisted configurations."""
        try:
            raw_inputs = self._ipc.get_inputs()
        except Exception as exc:
            logger.debug("Failed fetching raw inputs from Sway IPC: %s", exc)
            raw_inputs = []

        saved_blocks = self._read_saved_input_config()
        for tgt, kv in saved_blocks.items():
            if tgt not in self._saved_blocks:
                self._saved_blocks[tgt] = {}
            self._saved_blocks[tgt].update(kv)

        devices: list[InputDevice] = []

        for raw in raw_inputs:
            identifier = raw.get("identifier", "")
            name = raw.get("name", "Unknown Device")
            raw_type = raw.get("type", "unknown").lower()

            valid_types = {
                "keyboard",
                "pointer",
                "touchpad",
                "touch",
                "tablet_pad",
                "tablet_tool",
                "switch",
                "unknown",
            }
            dev_type: DeviceType = raw_type if raw_type in valid_types else "unknown"

            # Check saved configs for this device
            props: dict[str, str] = {}
            if "*" in self._saved_blocks:
                props.update(self._saved_blocks["*"])
            type_key = f"type:{dev_type}"
            if type_key in self._saved_blocks:
                props.update(self._saved_blocks[type_key])
            if identifier in self._saved_blocks:
                props.update(self._saved_blocks[identifier])

            libinput = raw.get("libinput", {}) or {}

            tap = None
            if "tap" in props:
                tap = props["tap"].lower() in ("enabled", "true", "yes", "1")
            elif "tap" in libinput:
                tap = libinput.get("tap") == "enabled"

            natural_scroll = None
            if "natural_scroll" in props:
                natural_scroll = props["natural_scroll"].lower() in ("enabled", "true", "yes", "1")
            elif "natural_scroll" in libinput:
                natural_scroll = libinput.get("natural_scroll") == "enabled"

            accel_speed = None
            if "pointer_accel" in props:
                try:
                    accel_speed = float(props["pointer_accel"])
                except ValueError:
                    pass
            if accel_speed is None:
                accel_speed = libinput.get("accel_speed")

            accel_profile = props.get("accel_profile") or libinput.get("accel_profile")

            repeat_delay = None
            if "repeat_delay" in props:
                try:
                    repeat_delay = int(props["repeat_delay"])
                except ValueError:
                    pass
            if repeat_delay is None:
                repeat_delay = raw.get("repeat_delay")

            repeat_rate = None
            if "repeat_rate" in props:
                try:
                    repeat_rate = int(props["repeat_rate"])
                except ValueError:
                    pass
            if repeat_rate is None:
                repeat_rate = raw.get("repeat_rate")

            tap_and_drag = libinput.get("drag") == "enabled" if "drag" in libinput else None
            drag_lock = libinput.get("drag_lock") == "enabled" if "drag_lock" in libinput else None
            middle_emulation = (
                libinput.get("middle_emulation") == "enabled"
                if "middle_emulation" in libinput
                else None
            )
            xkb_layouts = raw.get("xkb_layout_names", []) or []
            active_layout = raw.get("xkb_active_layout_name", "")

            devices.append(
                InputDevice(
                    identifier=identifier,
                    name=name,
                    type=dev_type,
                    vendor=raw.get("vendor", 0),
                    product=raw.get("product", 0),
                    tap_to_click=tap,
                    natural_scroll=natural_scroll,
                    accel_speed=accel_speed,
                    accel_profile=accel_profile,
                    repeat_delay=repeat_delay,
                    repeat_rate=repeat_rate,
                    xkb_layout_names=xkb_layouts,
                    xkb_active_layout_name=active_layout,
                    tap_and_drag=tap_and_drag,
                    drag_lock=drag_lock,
                    middle_emulation=middle_emulation,
                )
            )

        # Fallback synthetic devices if no raw IPC devices detected
        if not devices and self._saved_blocks:
            if "type:keyboard" in self._saved_blocks:
                kb = self._saved_blocks["type:keyboard"]
                devices.append(
                    InputDevice(
                        identifier="type:keyboard",
                        name="All Keyboards",
                        type="keyboard",
                        repeat_delay=int(kb.get("repeat_delay", 400)),
                        repeat_rate=int(kb.get("repeat_rate", 30)),
                    )
                )

        return devices

    def _execute(self, cmd: str) -> WMCommandResult:
        try:
            res_list = self._ipc.run_command(cmd)
            for item in res_list:
                if isinstance(item, dict) and not item.get("success", True):
                    err_msg = item.get("error", "Unknown error from Sway")
                    return WMCommandResult(success=False, command=cmd, error=err_msg)
            return WMCommandResult(success=True, command=cmd)
        except Exception as e:
            logger.error("Failed to execute Sway input command '%s': %s", cmd, e)
            return WMCommandResult(success=False, command=cmd, error=str(e))

    def set_tap_to_click(self, identifier: str, enabled: bool) -> WMCommandResult:
        val = "enabled" if enabled else "disabled"
        res = self._execute(f'input "{identifier}" tap {val}')
        if res.success:
            target = identifier if identifier.startswith("type:") else "type:touchpad"
            if target not in self._saved_blocks:
                self._saved_blocks[target] = {}
            self._saved_blocks[target]["tap"] = val
            self._persist_inputs()
        return res

    def set_natural_scroll(self, identifier: str, enabled: bool) -> WMCommandResult:
        val = "enabled" if enabled else "disabled"
        res = self._execute(f'input "{identifier}" natural_scroll {val}')
        if res.success:
            target = identifier if identifier.startswith("type:") else "type:touchpad"
            if target not in self._saved_blocks:
                self._saved_blocks[target] = {}
            self._saved_blocks[target]["natural_scroll"] = val
            self._persist_inputs()
        return res

    def set_pointer_accel(self, identifier: str, speed: float) -> WMCommandResult:
        clamped = max(-1.0, min(1.0, speed))
        res = self._execute(f'input "{identifier}" pointer_accel {clamped:.2f}')
        if res.success:
            target = (
                identifier
                if identifier.startswith("type:")
                else ("type:touchpad" if "touchpad" in identifier.lower() else "type:pointer")
            )
            if target not in self._saved_blocks:
                self._saved_blocks[target] = {}
            self._saved_blocks[target]["pointer_accel"] = f"{clamped:.2f}"
            self._persist_inputs()
        return res

    def set_accel_profile(self, identifier: str, profile: str) -> WMCommandResult:
        res = self._execute(f'input "{identifier}" accel_profile {profile}')
        if res.success:
            target = (
                identifier
                if identifier.startswith("type:")
                else ("type:touchpad" if "touchpad" in identifier.lower() else "type:pointer")
            )
            if target not in self._saved_blocks:
                self._saved_blocks[target] = {}
            self._saved_blocks[target]["accel_profile"] = profile
            self._persist_inputs()
        return res

    def set_keyboard_repeat(self, identifier: str, delay_ms: int, rate_hz: int) -> WMCommandResult:
        cmd = f'input "{identifier}" repeat_delay {delay_ms}; input "{identifier}" repeat_rate {rate_hz}'
        if identifier != "type:keyboard":
            cmd += f'; input "type:keyboard" repeat_delay {delay_ms}; input "type:keyboard" repeat_rate {rate_hz}'
        cmd += '; seat * keyboard_grouping none; seat * keyboard_grouping smart'
        res = self._execute(cmd)
        if res.success:
            if "type:keyboard" not in self._saved_blocks:
                self._saved_blocks["type:keyboard"] = {}
            self._saved_blocks["type:keyboard"]["repeat_delay"] = str(delay_ms)
            self._saved_blocks["type:keyboard"]["repeat_rate"] = str(rate_hz)
            self._persist_inputs()
        return res

    def set_keyboard_layout(self, identifier: str, layout: str) -> WMCommandResult:
        clean_layout = layout.strip().strip("\"'")
        cmd = f'input "{identifier}" xkb_layout "{clean_layout}"'
        if identifier != "type:keyboard":
            cmd += f'; input "type:keyboard" xkb_layout "{clean_layout}"'
        cmd += '; seat * keyboard_grouping none; seat * keyboard_grouping smart'
        res = self._execute(cmd)
        if res.success:
            if "type:keyboard" not in self._saved_blocks:
                self._saved_blocks["type:keyboard"] = {}
            self._saved_blocks["type:keyboard"]["xkb_layout"] = f'"{clean_layout}"'
            self._persist_inputs()
        return res
