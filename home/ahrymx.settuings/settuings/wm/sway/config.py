"""Sway implementation of workspace and window manager configuration."""

from __future__ import annotations

import logging
import re
from pathlib import Path
from typing import TYPE_CHECKING

from settuings.core.models import (
    BorderConfig,
    BorderStyle,
    FocusFollowsMouse,
    GapsConfig,
    WMCommandResult,
    Workspace,
)
from settuings.wm.base import WMWorkspaceManager
from settuings.wm.sway.managed import ManagedConf, resolve_conf_dir, resolve_sway_config_path

if TYPE_CHECKING:
    from settuings.wm.sway.ipc import SwayIPCClient

logger = logging.getLogger(__name__)


class SwayWorkspaceManager(WMWorkspaceManager):
    """Manages Sway workspaces, gaps, borders, and reload with managed conf persistence."""

    def __init__(
        self,
        ipc: SwayIPCClient,
        managed_conf: ManagedConf | None = None,
        sway_config_path: Path | None = None,
        record_cmd_fn=None,
    ):
        self._ipc = ipc
        self.sway_config_path = sway_config_path or resolve_sway_config_path(ipc)
        if managed_conf is not None:
            self._managed_conf = managed_conf
        else:
            conf_dir = resolve_conf_dir(self.sway_config_path)
            self._managed_conf = ManagedConf("settuings-appearance.conf", conf_dir)
        self._record_cmd = record_cmd_fn
        self._cached_gaps = GapsConfig(inner=10, outer=5)
        self._cached_borders = BorderConfig(style="pixel", thickness=2)
        self._cached_focus: FocusFollowsMouse = "yes"
        self._load_saved_config()

    def _load_saved_config(self) -> None:
        """Load appearance settings from main sway config and managed conf."""
        all_lines: list[str] = []
        if self.sway_config_path and self.sway_config_path.exists():
            try:
                all_lines.extend(self.sway_config_path.read_text(encoding="utf-8").splitlines())
            except Exception as e:
                logger.debug("Failed reading sway config for workspace manager: %s", e)

        if self._managed_conf and self._managed_conf.exists():
            try:
                all_lines.extend(self._managed_conf.read())
            except Exception as e:
                logger.debug("Failed reading managed appearance config: %s", e)

        for line in all_lines:
            stripped = line.strip()
            if not stripped or stripped.startswith("#"):
                continue

            m_gaps_in = re.match(r"^gaps\s+inner(?:\s+all\s+set)?\s+(\d+)$", stripped)
            if m_gaps_in:
                self._cached_gaps.inner = int(m_gaps_in.group(1))

            m_gaps_out = re.match(r"^gaps\s+outer(?:\s+all\s+set)?\s+(\d+)$", stripped)
            if m_gaps_out:
                self._cached_gaps.outer = int(m_gaps_out.group(1))

            m_border = re.match(
                r"^(?:default_border|default_floating_border)\s+(none|pixel|normal)(?:\s+(\d+))?$",
                stripped,
            )
            if m_border:
                st = m_border.group(1)
                th = int(m_border.group(2) or (0 if st == "none" else 2))
                self._cached_borders = BorderConfig(style=st, thickness=th)  # type: ignore

            m_focus = re.match(r"^focus_follows_mouse\s+(yes|no|always)$", stripped)
            if m_focus:
                self._cached_focus = m_focus.group(1)  # type: ignore

    def _persist_appearance(self) -> None:
        """Write appearance settings to settuings-appearance.conf."""
        if not self._managed_conf:
            return

        lines: list[str] = [
            f"gaps inner {self._cached_gaps.inner}",
            f"gaps outer {self._cached_gaps.outer}",
        ]
        if self._cached_borders.style == "none":
            lines.append("default_border none")
            lines.append("default_floating_border none")
        else:
            lines.append(
                f"default_border {self._cached_borders.style} {self._cached_borders.thickness}"
            )
            lines.append(
                f"default_floating_border {self._cached_borders.style} {self._cached_borders.thickness}"
            )
        lines.append(f"focus_follows_mouse {self._cached_focus}")

        try:
            self._managed_conf.write(lines)
        except Exception as e:
            logger.debug("Failed writing managed appearance config: %s", e)

    def get_workspaces(self) -> list[Workspace]:
        raw_workspaces = self._ipc.get_workspaces()
        workspaces: list[Workspace] = []

        for raw in raw_workspaces:
            num = raw.get("num", 0)
            name = str(raw.get("name", str(num)))
            visible = bool(raw.get("visible", False))
            focused = bool(raw.get("focused", False))
            urgent = bool(raw.get("urgent", False))
            output = str(raw.get("output", ""))

            workspaces.append(
                Workspace(
                    num=num,
                    name=name,
                    visible=visible,
                    focused=focused,
                    urgent=urgent,
                    output=output,
                )
            )

        return sorted(workspaces, key=lambda w: w.num)

    def _execute(self, cmd: str, ignore_no_matching: bool = False) -> WMCommandResult:
        try:
            res_list = self._ipc.run_command(cmd)
            for item in res_list:
                if isinstance(item, dict) and not item.get("success", True):
                    err_msg = item.get("error", "Unknown error from Sway")
                    if ignore_no_matching and "no matching" in err_msg.lower():
                        continue
                    res = WMCommandResult(success=False, command=cmd, error=err_msg)
                    if self._record_cmd:
                        self._record_cmd(res)
                    return res
            res = WMCommandResult(success=True, command=cmd)
            if self._record_cmd:
                self._record_cmd(res)
            return res
        except Exception as e:
            logger.error("Failed to execute Sway config command '%s': %s", cmd, e)
            res = WMCommandResult(success=False, command=cmd, error=str(e))
            if self._record_cmd:
                self._record_cmd(res)
            return res

    def get_gaps(self) -> GapsConfig:
        return self._cached_gaps

    def set_gaps(self, inner: int | None = None, outer: int | None = None) -> WMCommandResult:
        commands: list[str] = []
        if inner is not None:
            clamped_inner = max(0, min(100, inner))
            commands.append(f"gaps inner all set {clamped_inner}")
            self._cached_gaps.inner = clamped_inner

        if outer is not None:
            clamped_outer = max(0, min(100, outer))
            commands.append(f"gaps outer all set {clamped_outer}")
            self._cached_gaps.outer = clamped_outer

        if not commands:
            return WMCommandResult(success=True, command="noop")

        res = self._execute("; ".join(commands))
        self._persist_appearance()
        return res

    def get_borders(self) -> BorderConfig:
        return self._cached_borders

    def set_borders(self, style: BorderStyle, thickness: int = 2) -> WMCommandResult:
        clamped_thickness = max(0, min(20, thickness))
        if style == "none":
            default_cmd = "default_border none; default_floating_border none"
            border_spec = "none"
        elif style == "pixel":
            default_cmd = (
                f"default_border pixel {clamped_thickness}; "
                f"default_floating_border pixel {clamped_thickness}"
            )
            border_spec = f"pixel {clamped_thickness}"
        else:
            default_cmd = (
                f"default_border normal {clamped_thickness}; "
                f"default_floating_border normal {clamped_thickness}"
            )
            border_spec = f"normal {clamped_thickness}"

        # 1. Update defaults for newly created containers
        res = self._execute(default_cmd)

        # 2. Update existing open windows immediately (both tiling and floating).
        # We explicitly target [tiling] and [floating] because they are supported
        # across all Sway and i3 versions ([all] is only supported in Sway >= 1.11).
        self._execute(f"[tiling] border {border_spec}", ignore_no_matching=True)
        self._execute(f"[floating] border {border_spec}", ignore_no_matching=True)

        self._cached_borders = BorderConfig(style=style, thickness=clamped_thickness)
        self._persist_appearance()
        return res

    def get_focus_follows_mouse(self) -> FocusFollowsMouse:
        return self._cached_focus

    def set_focus_follows_mouse(self, mode: FocusFollowsMouse) -> WMCommandResult:
        self._cached_focus = mode
        self._persist_appearance()
        res = self._execute(f"focus_follows_mouse {mode}")
        if not res.success:
            reload_res = self.reload_config()
            if reload_res.success:
                return WMCommandResult(
                    success=True, command=f"focus_follows_mouse {mode} (via reload)"
                )
        return res

    def reload_config(self) -> WMCommandResult:
        """Reload sway configuration file."""
        return self._execute("reload")
