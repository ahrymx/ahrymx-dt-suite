"""Keybinding management for Sway adapted from SwayDesk.

Reads, validates, and manages ``bindsym`` / ``bindcode`` directives.
Persists managed overrides in ``settuings-keybinds.conf``.

Sway rule: Later bindings for the same key combination override earlier ones.
Therefore, writing ``bindsym <combo> nop`` in the managed conf cleanly silences/disables
a system binding without modifying the user's primary sway configuration file.
"""

from __future__ import annotations

import logging
import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import Literal

from settuings.core.models import WMCommandResult
from settuings.wm.sway.managed import ManagedConf

logger = logging.getLogger(__name__)

BindTag = Literal["system", "managed", "overridden", "disabled"]

_RE_BINDSYM = re.compile(
    r"^(?P<type>bindsym|bindcode)"
    r"(?P<flags>(?:\s+--[\w-]+)*)"
    r"\s+(?P<combo>\S+)"
    r"\s+(?P<action>.+)$"
)

_KNOWN_MODS: frozenset[str] = frozenset(
    {
        "Mod1",
        "Mod2",
        "Mod3",
        "Mod4",
        "Mod5",
        "Shift",
        "Control",
        "Ctrl",
        "Alt",
        "Super",
        "Hyper",
        "Lock",
    }
)

_SWAY_BUILTIN_COMMANDS: frozenset[str] = frozenset(
    {
        "exec",
        "exec_always",
        "workspace",
        "kill",
        "fullscreen",
        "floating",
        "split",
        "splith",
        "splitv",
        "layout",
        "focus",
        "move",
        "resize",
        "gaps",
        "border",
        "reload",
        "exit",
        "scratchpad",
        "sticky",
        "opacity",
        "title_format",
        "inhibit_idle",
        "nop",
        "mode",
        "mark",
        "unmark",
        "swap",
        "rename",
        "show_marks",
        "bar",
        "seat",
        "input",
        "output",
        "assign",
        "for_window",
        "default_border",
        "default_floating_border",
        "hide_edge_borders",
        "focus_follows_mouse",
        "mouse_warping",
        "focus_wrapping",
        "workspace_auto_back_and_forth",
    }
)


def normalize_action(action: str) -> str:
    """Ensure shell commands are prefixed with 'exec' for Sway.

    If the command does not start with a known built-in Sway compositor directive
    (such as workspace, kill, fullscreen, or nop), it must be prefixed with 'exec'
    so Sway executes it via /bin/sh instead of trying to parse it as an internal command.
    """
    act = action.strip()
    if not act:
        return act
    first_token = act.split()[0].lower()
    if first_token not in _SWAY_BUILTIN_COMMANDS:
        return f"exec {act}"
    return act


@dataclass
class Keybinding:
    """Represents a single Sway keybinding."""

    combo: str
    action: str
    bind_type: str = "bindsym"
    flags: list[str] = field(default_factory=list)
    description: str = ""
    tag: BindTag = "system"

    @property
    def serialised(self) -> str:
        parts = [self.bind_type]
        if self.flags:
            parts.extend(self.flags)
        parts.extend([self.combo, self.action])
        return " ".join(parts)

    @property
    def is_disabled(self) -> bool:
        return self.tag == "disabled" or self.action.strip() == "nop"

    @property
    def is_settuings_managed(self) -> bool:
        """True if managed or overridden by Settuings (stored in settuings-keybinds.conf)."""
        return self.tag in ("managed", "overridden", "disabled")

    @property
    def category(self) -> str:
        """Infer friendly category from action command."""
        act = self.action.lower()
        if "workspace" in act:
            return "Workspaces"
        if any(k in act for k in ["focus", "move"]):
            return "Navigation & Window"
        if any(k in act for k in ["split", "layout", "floating", "fullscreen"]):
            return "Layout & Sizing"
        if any(k in act for k in ["exec pactl", "exec wpctl", "volume", "brightness"]):
            return "Media & Hardware"
        if any(k in act for k in ["kill", "reload", "exit"]):
            return "Session & Compositor"
        if "exec" in act:
            return "Applications & Launchers"
        return "Custom"


class KeybindingManager:
    """Reads system keybindings and manages overrides via settuings-keybinds.conf."""

    def __init__(
        self,
        managed: ManagedConf,
        sway_config_path: Path | None = None,
        record_cmd_fn=None,
    ) -> None:
        self._managed = managed
        self._sway_config_path = sway_config_path or Path("~/.config/sway/config").expanduser()
        self._record_cmd = record_cmd_fn

    def read_keybindings(self) -> list[Keybinding]:
        """Read keybindings from system config and managed conf, merging state."""
        bindings_map: dict[str, Keybinding] = {}

        # 1. Read baseline from system config
        if self._sway_config_path.exists():
            try:
                lines = self._sway_config_path.read_text(encoding="utf-8").splitlines()
                desc = ""
                for line in lines:
                    stripped = line.strip()
                    if stripped.startswith("#"):
                        desc = stripped.lstrip("#").strip()
                        continue
                    m = _RE_BINDSYM.match(stripped)
                    if m:
                        kb = Keybinding(
                            combo=m.group("combo"),
                            action=m.group("action").strip(),
                            bind_type=m.group("type"),
                            flags=[f for f in m.group("flags").split() if f],
                            description=desc,
                            tag="system",
                        )
                        bindings_map[kb.combo] = kb
                        desc = ""
            except Exception as e:
                logger.debug("Failed reading system sway config: %s", e)

        # 2. Overlay managed conf
        managed_lines = self._managed.read()
        desc = ""
        for line in managed_lines:
            stripped = line.strip()
            if stripped.startswith("#"):
                desc = stripped.lstrip("#").strip()
                continue
            m = _RE_BINDSYM.match(stripped)
            if m:
                combo = m.group("combo")
                action = m.group("action").strip()
                tag: BindTag = "disabled" if action == "nop" else "managed"
                if combo in bindings_map and tag != "disabled":
                    tag = "overridden"

                kb = Keybinding(
                    combo=combo,
                    action=action,
                    bind_type=m.group("type"),
                    flags=[f for f in m.group("flags").split() if f],
                    description=desc
                    or (bindings_map[combo].description if combo in bindings_map else ""),
                    tag=tag,
                )
                bindings_map[combo] = kb
                desc = ""

        return sorted(bindings_map.values(), key=lambda b: (b.category, b.combo))

    def set_binding_enabled(self, original: Keybinding, enabled: bool) -> WMCommandResult:
        """Enable or disable a binding (using sway's 'nop' override mechanism)."""
        managed_list = self._read_managed_only()

        # Remove any existing managed entry for this combo
        managed_list = [b for b in managed_list if b.combo != original.combo]

        if not enabled:
            # Add a 'nop' override
            disabled_binding = Keybinding(
                combo=original.combo,
                action="nop",
                bind_type=original.bind_type,
                flags=original.flags,
                description=f"Disabled: {original.description or original.action}",
                tag="disabled",
            )
            managed_list.append(disabled_binding)

        self._write_managed(managed_list)
        res = WMCommandResult(
            success=True,
            command=f"bindsym {original.combo} {'nop' if not enabled else original.action}",
        )
        if self._record_cmd:
            self._record_cmd(res)
        return res

    def set_custom_binding(self, combo: str, action: str, description: str = "") -> WMCommandResult:
        """Add or update a custom keybinding."""
        managed_list = self._read_managed_only()
        managed_list = [b for b in managed_list if b.combo != combo]

        norm_action = normalize_action(action)
        kb = Keybinding(
            combo=combo,
            action=norm_action,
            bind_type="bindsym",
            description=description,
            tag="managed",
        )
        managed_list.append(kb)
        self._write_managed(managed_list)
        res = WMCommandResult(success=True, command=f"bindsym {combo} {norm_action}")
        if self._record_cmd:
            self._record_cmd(res)
        return res

    def delete_custom_binding(self, combo: str) -> WMCommandResult:
        """Delete a managed or overridden keybinding from settuings-keybinds.conf."""
        managed_list = self._read_managed_only()
        new_list = [b for b in managed_list if b.combo != combo]
        self._write_managed(new_list)
        res = WMCommandResult(success=True, command=f"unbindsym {combo}")
        if self._record_cmd:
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
        """Update an existing managed keybinding."""
        managed_list = self._read_managed_only()
        managed_list = [b for b in managed_list if b.combo not in (old_combo, new_combo)]

        act = "nop" if not enabled else normalize_action(new_action)
        tag: BindTag = "disabled" if not enabled else "managed"
        kb = Keybinding(
            combo=new_combo,
            action=act,
            bind_type="bindsym",
            description=new_description,
            tag=tag,
        )
        managed_list.append(kb)
        self._write_managed(managed_list)
        res = WMCommandResult(success=True, command=f"bindsym {new_combo} {act}")
        if self._record_cmd:
            self._record_cmd(res)
        return res

    def _read_managed_only(self) -> list[Keybinding]:
        out: list[Keybinding] = []
        desc = ""
        for line in self._managed.read():
            stripped = line.strip()
            if stripped.startswith("#"):
                desc = stripped.lstrip("#").strip()
                continue
            m = _RE_BINDSYM.match(stripped)
            if m:
                combo = m.group("combo")
                action = m.group("action").strip()
                tag: BindTag = "disabled" if action == "nop" else "managed"
                out.append(
                    Keybinding(
                        combo=combo,
                        action=action,
                        bind_type=m.group("type"),
                        flags=[f for f in m.group("flags").split() if f],
                        description=desc,
                        tag=tag,
                    )
                )
                desc = ""
        return out

    def _write_managed(self, bindings: list[Keybinding]) -> None:
        lines: list[str] = []
        for b in bindings:
            if b.description:
                lines.append(f"# {b.description}")
            lines.append(b.serialised)
        self._managed.write(lines)
