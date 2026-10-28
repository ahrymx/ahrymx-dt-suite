"""Sway implementation of display and output management."""

from __future__ import annotations

import logging
from pathlib import Path
from typing import TYPE_CHECKING, Any

from settuings.core.models import (
    DisplayMode,
    Output,
    OutputApplyConfig,
    OutputPosition,
    OutputTransform,
    RenderBitDepth,
    WMCommandResult,
)
from settuings.services.edid import DRM_ROOT, HdrCapability, probe_hdr_capability
from settuings.wm.base import WMOutputsManager

if TYPE_CHECKING:
    from settuings.wm.sway.ipc import SwayIPCClient

logger = logging.getLogger(__name__)


def _truthy(value: Any) -> bool:
    """Interpret Sway's mixed on/off, enabled/disabled, boolean flags."""
    if isinstance(value, bool):
        return value
    if isinstance(value, str):
        return value.strip().lower() in {"on", "yes", "true", "enabled", "1"}
    return bool(value)


class SwayOutputsManager(WMOutputsManager):
    """Manages Sway outputs via IPC."""

    #: Earliest Sway believed to accept 'output <name> hdr on|off'. Used only to
    #: word an advisory note — the command is always attempted and Sway decides.
    HDR_MIN_VERSION = (1, 11)

    supports_adaptive_sync = True
    supports_hdr = True
    supports_render_bit_depth = True

    def __init__(
        self,
        ipc: SwayIPCClient,
        managed_conf: Any | None = None,
        drm_root: Path = DRM_ROOT,
    ):
        self._ipc = ipc
        self._managed_conf = managed_conf
        self._drm_root = drm_root
        self._hdr_caps: dict[str, HdrCapability | None] = {}

    def _sway_version(self) -> tuple[int, int, int] | None:
        """Read the running Sway version, or None when it cannot be determined."""
        try:
            ver = self._ipc.get_version()
            return (
                int(ver.get("major", 0)),
                int(ver.get("minor", 0)),
                int(ver.get("patch", 0)),
            )
        except Exception as e:
            logger.debug("Could not read Sway version: %s", e)
            return None

    def hdr_advisory(self) -> str | None:
        version = self._sway_version()
        if version is None or version[:2] >= self.HDR_MIN_VERSION:
            return None
        running = ".".join(str(n) for n in version)
        minimum = ".".join(str(n) for n in self.HDR_MIN_VERSION)
        return f"may need Sway {minimum}+ (running {running})"

    def _hdr_capability(self, output_name: str) -> HdrCapability | None:
        """EDID-advertised HDR capability for an output, cached per connector."""
        if output_name not in self._hdr_caps:
            self._hdr_caps[output_name] = probe_hdr_capability(output_name, self._drm_root)
        return self._hdr_caps[output_name]

    def get_outputs(self) -> list[Output]:
        """Fetch outputs from Sway IPC and map to Output models."""
        raw_outputs = self._ipc.get_outputs()
        outputs: list[Output] = []

        for raw in raw_outputs:
            name = raw.get("name", "Unknown")
            make = raw.get("make") or "Unknown"
            model = raw.get("model") or "Generic Display"
            serial = raw.get("serial") or ""
            active = bool(raw.get("active", True))
            primary = bool(raw.get("primary", False))
            scale = float(raw.get("scale", 1.0))
            transform = raw.get("transform", "normal")
            focused = bool(raw.get("focused", False))

            # Current HDR *state* comes from the compositor (Sway reports it from
            # 1.11; older versions omit the key and are always SDR), while HDR
            # *capability* comes from the panel's EDID, which is readable on any
            # compositor. Keeping them apart is what lets an HDR10 monitor be
            # reported as HDR10 even on a Sway that cannot drive it.
            hdr_enabled = _truthy(raw.get("hdr", raw.get("hdr_enabled", False)))
            cap = self._hdr_capability(name)
            hdr_supported = cap.supported if cap is not None else None
            if hdr_supported is False and hdr_enabled:
                # The compositor is scanning out HDR, so the panel clearly takes it.
                hdr_supported = True

            depth_raw = raw.get("render_bit_depth", raw.get("bit_depth", 8))
            render_bit_depth: RenderBitDepth = "10" if str(depth_raw).strip() == "10" else "8"

            raw_as = raw.get("adaptive_sync_status")
            if isinstance(raw_as, bool):
                adaptive_sync_status = "enabled" if raw_as else "disabled"
            else:
                adaptive_sync_status = str(raw_as or "disabled").strip().lower()

            rect = raw.get("rect", {})
            pos = OutputPosition(x=rect.get("x", 0), y=rect.get("y", 0))

            # Parse modes
            raw_modes = raw.get("modes", [])
            modes: list[DisplayMode] = []
            for m in raw_modes:
                w = m.get("width", 0)
                h = m.get("height", 0)
                # Sway refresh is usually in millihertz (e.g. 60000) or Hz
                raw_ref = float(m.get("refresh", 60000))
                ref_hz = raw_ref / 1000.0 if raw_ref > 1000 else raw_ref
                modes.append(DisplayMode(width=w, height=h, refresh_rate=round(ref_hz, 2)))

            current_mode = None
            raw_curr = raw.get("current_mode")
            if raw_curr:
                curr_w = raw_curr.get("width", rect.get("width", 1920))
                curr_h = raw_curr.get("height", rect.get("height", 1080))
                raw_ref = float(raw_curr.get("refresh", 60000))
                curr_ref = raw_ref / 1000.0 if raw_ref > 1000 else raw_ref
                current_mode = DisplayMode(
                    width=curr_w, height=curr_h, refresh_rate=round(curr_ref, 2)
                )
            elif rect.get("width") and rect.get("height"):
                current_mode = DisplayMode(
                    width=rect.get("width"),
                    height=rect.get("height"),
                    refresh_rate=60.0,
                )

            outputs.append(
                Output(
                    name=name,
                    make=make,
                    model=model,
                    serial=serial,
                    active=active,
                    primary=primary,
                    current_mode=current_mode,
                    available_modes=modes,
                    position=pos,
                    scale=scale,
                    transform=transform,
                    adaptive_sync_status=adaptive_sync_status,
                    hdr_supported=hdr_supported,
                    hdr_enabled=hdr_enabled,
                    hdr_eotfs=cap.eotfs if cap else [],
                    hdr_bt2020=cap.bt2020 if cap else False,
                    hdr_max_luminance_nits=cap.max_luminance_nits if cap else None,
                    render_bit_depth=render_bit_depth,
                    focused=focused,
                )
            )

        return outputs

    def _execute(self, cmd: str) -> WMCommandResult:
        try:
            res_list = self._ipc.run_command(cmd)
            for item in res_list:
                if isinstance(item, dict) and not item.get("success", True):
                    err_msg = item.get("error", "Unknown error from Sway")
                    return WMCommandResult(success=False, command=cmd, error=err_msg)
            return WMCommandResult(success=True, command=cmd)
        except Exception as e:
            logger.error("Failed to execute Sway command '%s': %s", cmd, e)
            return WMCommandResult(success=False, command=cmd, error=str(e))

    def set_output_enabled(self, name: str, enabled: bool) -> WMCommandResult:
        action = "enable" if enabled else "disable"
        return self._execute(f"output {name} {action}")

    def set_output_mode(
        self, name: str, width: int, height: int, refresh_rate: float | None = None
    ) -> WMCommandResult:
        if refresh_rate:
            cmd = f"output {name} mode {width}x{height}@{refresh_rate:.1f}Hz"
        else:
            cmd = f"output {name} mode {width}x{height}"
        return self._execute(cmd)

    def set_output_scale(self, name: str, scale: float) -> WMCommandResult:
        return self._execute(f"output {name} scale {scale:.2f}")

    def set_output_position(self, name: str, x: int, y: int) -> WMCommandResult:
        return self._execute(f"output {name} pos {x} {y}")

    def set_output_transform(self, name: str, transform: OutputTransform) -> WMCommandResult:
        return self._execute(f"output {name} transform {transform}")

    def set_output_adaptive_sync(self, name: str, enabled: bool) -> WMCommandResult:
        return self._execute(f"output {name} adaptive_sync {'on' if enabled else 'off'}")

    def set_output_hdr(self, name: str, enabled: bool) -> WMCommandResult:
        return self._execute(f"output {name} hdr {'on' if enabled else 'off'}")

    def set_output_render_bit_depth(self, name: str, depth: RenderBitDepth) -> WMCommandResult:
        return self._execute(f"output {name} render_bit_depth {depth}")

    def apply_output_config(self, config: OutputApplyConfig) -> WMCommandResult:
        """Apply all changes for an output."""
        commands: list[str] = []
        if not config.enabled:
            return self.set_output_enabled(config.name, False)

        commands.append(f"output {config.name} enable")

        if config.width and config.height:
            if config.refresh_rate:
                commands.append(
                    f"output {config.name} mode {config.width}x{config.height}@{config.refresh_rate:.1f}Hz"
                )
            else:
                commands.append(f"output {config.name} mode {config.width}x{config.height}")

        if config.scale is not None:
            commands.append(f"output {config.name} scale {config.scale:.2f}")

        if config.pos_x is not None and config.pos_y is not None:
            commands.append(f"output {config.name} pos {config.pos_x} {config.pos_y}")

        if config.transform is not None:
            commands.append(f"output {config.name} transform {config.transform}")

        # Bit depth is raised before HDR is switched on: HDR scanout needs at
        # least 10 bits per channel, otherwise the compositor rejects it.
        if config.render_bit_depth is not None:
            commands.append(f"output {config.name} render_bit_depth {config.render_bit_depth}")

        # Chain commands with semicolon
        full_cmd = "; ".join(commands)
        res = self._execute(full_cmd)

        # Adaptive Sync is sent separately so an unsupported panel or driver
        # rejection does not make resolution/scale changes appear failed.
        if config.adaptive_sync is not None:
            as_res = self.set_output_adaptive_sync(config.name, config.adaptive_sync)
            if res.success and not as_res.success:
                res = WMCommandResult(
                    success=False,
                    command=as_res.command,
                    error=f"display settings applied, but Adaptive Sync was refused: {as_res.error}",
                )

        # HDR is sent separately, so a compositor that rejects it cannot make the
        # resolution, scale, and transform changes look like they failed too.
        if config.hdr is not None:
            hdr_res = self.set_output_hdr(config.name, config.hdr)
            if res.success and not hdr_res.success:
                res = WMCommandResult(
                    success=False,
                    command=hdr_res.command,
                    error=f"display settings applied, but HDR was refused: {hdr_res.error}",
                )

        # If managed conf is available, persist outputs
        if self._managed_conf:
            try:
                self.persist_managed_config()
            except Exception as e:
                logger.debug("Failed to persist managed output config: %s", e)

        return res

    def suggest_scale(self, output_dict: dict) -> float:
        """Suggest a fractional scale factor computed from physical DPI.

        DPI thresholds (from SwayDesk):
            < 120    -> 1.0x
            120-149  -> 1.25x
            150-199  -> 1.5x
            200+     -> 2.0x
        """
        phys = output_dict.get("physical_size") or {}
        phys_w_mm = phys.get("width", 0) or output_dict.get("physical_width_mm", 0)
        pixel_w = (output_dict.get("current_mode") or {}).get("width", 0)

        if not phys_w_mm or not pixel_w:
            return 1.0

        dpi = pixel_w / (phys_w_mm / 25.4)
        if dpi < 120:
            return 1.0
        if dpi < 150:
            return 1.25
        if dpi < 200:
            return 1.5
        return 2.0

    @staticmethod
    def validate_configs(configs: list[OutputApplyConfig]) -> str | None:
        """Validate proposed set of output configurations."""
        if not configs:
            return "No outputs provided"
        if not any(c.enabled for c in configs):
            return "At least one display must remain enabled"
        return None

    def persist_managed_config(self) -> None:
        """Write current active outputs to settuings-outputs.conf."""
        if not self._managed_conf:
            return
        outputs = self.get_outputs()
        lines: list[str] = []
        for out in outputs:
            if not out.active:
                lines.append(f"output {out.name} disable")
                continue
            parts = [f"output {out.name}"]
            if out.current_mode:
                parts.append(
                    f"mode {out.current_mode.width}x{out.current_mode.height}@{out.current_mode.refresh_rate:.1f}Hz"
                )
            parts.append(f"pos {out.position.x} {out.position.y}")
            parts.append(f"scale {out.scale:.2f}")
            parts.append(f"transform {out.transform}")
            if out.adaptive_sync_enabled:
                parts.append("adaptive_sync on")
            if out.render_bit_depth != "8":
                parts.append(f"render_bit_depth {out.render_bit_depth}")
            if out.hdr_enabled:
                parts.append("hdr on")
            lines.append(" ".join(parts))
        self._managed_conf.write(lines)
