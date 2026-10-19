"""Manage ``exec`` and ``exec_always`` startup commands via the managed conf.

These are sway-native startup directives, distinct from XDG Autostart
entries (handled by ``settuings.services.autostart``).

Generated conf format:
    exec waybar
    exec_always ~/.config/sway/scripts/idle.sh
    exec mako
"""

from __future__ import annotations

import logging
from collections.abc import Callable
from dataclasses import dataclass

from settuings.core.models import WMCommandResult
from settuings.wm.sway.managed import ManagedConf

logger = logging.getLogger(__name__)

_VALID_EXEC_TYPES = frozenset({"exec", "exec_always"})


@dataclass
class StartupEntry:
    """One ``exec`` or ``exec_always`` startup command."""

    cmd: str
    exec_type: str = "exec"  # "exec" | "exec_always"

    def __post_init__(self) -> None:
        if self.exec_type not in _VALID_EXEC_TYPES:
            raise ValueError(
                f"exec_type must be 'exec' or 'exec_always', got {self.exec_type!r}"
            )

    @property
    def serialised(self) -> str:
        """Render to a sway config line."""
        return f"{self.exec_type} {self.cmd}"


class SwayStartupManager:
    """Read and write ``exec`` / ``exec_always`` directives via the managed conf."""

    def __init__(
        self,
        managed: ManagedConf,
        record_cmd_fn: Callable[[WMCommandResult], None] | None = None,
    ) -> None:
        self._managed = managed
        self._record_cmd = record_cmd_fn

    def _record(self, res: WMCommandResult) -> WMCommandResult:
        if self._record_cmd:
            self._record_cmd(res)
        return res

    def read_config(self) -> list[StartupEntry]:
        """Parse the managed conf and return all startup entries."""
        entries: list[StartupEntry] = []
        for line in self._managed.read():
            stripped = line.strip()
            if not stripped or stripped.startswith("#"):
                continue
            entry = _parse_exec_line(stripped)
            if entry:
                entries.append(entry)
        return entries

    def write_config(self, entries: list[StartupEntry]) -> WMCommandResult:
        """Replace the managed startup conf with entries (atomic write)."""
        lines = [e.serialised for e in entries]
        try:
            self._managed.write(lines)
            logger.info("StartupManager: wrote %d startup entry/entries", len(entries))
            return self._record(
                WMCommandResult(
                    success=True,
                    command=f"write settuings-startup.conf ({len(entries)} entries)",
                )
            )
        except Exception as e:
            logger.error("StartupManager: write failed: %s", e)
            return self._record(
                WMCommandResult(
                    success=False,
                    command="write settuings-startup.conf",
                    error=str(e),
                )
            )

    def add(self, entry: StartupEntry) -> WMCommandResult:
        """Append entry to the startup list."""
        current = self.read_config()
        if any(e.cmd == entry.cmd and e.exec_type == entry.exec_type for e in current):
            return self._record(
                WMCommandResult(
                    success=False,
                    command=f"add startup entry {entry.serialised}",
                    error=f"Startup entry already exists: {entry.cmd!r}",
                )
            )
        current.append(entry)
        res = self.write_config(current)
        if res.success:
            return self._record(
                WMCommandResult(
                    success=True,
                    command=f"add startup entry {entry.serialised}",
                )
            )
        return res

    def edit(self, index: int, new_entry: StartupEntry) -> WMCommandResult:
        """Update an existing entry at index."""
        current = self.read_config()
        if index < 0 or index >= len(current):
            return self._record(
                WMCommandResult(
                    success=False,
                    command=f"edit startup entry at index {index}",
                    error=f"Index {index} out of range",
                )
            )
        current[index] = new_entry
        res = self.write_config(current)
        if res.success:
            return self._record(
                WMCommandResult(
                    success=True,
                    command=f"edit startup entry at index {index} -> {new_entry.serialised}",
                )
            )
        return res

    def remove(self, cmd: str) -> WMCommandResult:
        """Remove entry whose cmd matches cmd."""
        current = self.read_config()
        filtered = [e for e in current if e.cmd != cmd]
        if len(filtered) == len(current):
            return self._record(
                WMCommandResult(
                    success=False,
                    command=f"remove startup entry {cmd}",
                    error=f"Entry not found: {cmd}",
                )
            )
        res = self.write_config(filtered)
        if res.success:
            return self._record(
                WMCommandResult(
                    success=True,
                    command=f"remove startup entry {cmd}",
                )
            )
        return res

    def move_up(self, index: int) -> WMCommandResult:
        """Move entry at index up by 1."""
        current = self.read_config()
        if index <= 0 or index >= len(current):
            return self._record(
                WMCommandResult(
                    success=False,
                    command=f"move startup entry at index {index} up",
                    error="Cannot move up",
                )
            )
        current[index - 1], current[index] = current[index], current[index - 1]
        res = self.write_config(current)
        if res.success:
            return self._record(
                WMCommandResult(
                    success=True,
                    command=f"move startup entry at index {index} up",
                )
            )
        return res

    def move_down(self, index: int) -> WMCommandResult:
        """Move entry at index down by 1."""
        current = self.read_config()
        if index < 0 or index >= len(current) - 1:
            return self._record(
                WMCommandResult(
                    success=False,
                    command=f"move startup entry at index {index} down",
                    error="Cannot move down",
                )
            )
        current[index + 1], current[index] = current[index], current[index + 1]
        res = self.write_config(current)
        if res.success:
            return self._record(
                WMCommandResult(
                    success=True,
                    command=f"move startup entry at index {index} down",
                )
            )
        return res


def _parse_exec_line(raw: str) -> StartupEntry | None:
    """Parse a raw sway config line into a StartupEntry, or return None."""
    for exec_type in ("exec_always", "exec"):  # longest prefix first
        if raw.startswith(exec_type + " ") or raw.startswith(exec_type + "\t"):
            cmd = raw[len(exec_type) :].strip()
            if cmd:
                return StartupEntry(cmd=cmd, exec_type=exec_type)
    return None
