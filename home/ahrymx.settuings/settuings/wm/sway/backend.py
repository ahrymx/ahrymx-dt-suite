"""Sway Window Manager Backend implementation."""

from __future__ import annotations

from collections.abc import Sequence

from settuings.core.models import WMCommandResult
from settuings.wm.base import (
    WMBackend,
    WMInputsManager,
    WMOutputsManager,
    WMWorkspaceManager,
)
from settuings.wm.sway.config import SwayWorkspaceManager
from settuings.wm.sway.inputs import SwayInputsManager
from settuings.wm.sway.ipc import SwayIPCClient
from settuings.wm.sway.keybindings import KeybindingManager
from settuings.wm.sway.managed import ManagedConfSet
from settuings.wm.sway.outputs import SwayOutputsManager
from settuings.wm.sway.startup import SwayStartupManager


class SwayBackend(WMBackend):
    """Full Sway window manager backend implementation."""

    def __init__(self, socket_path: str | None = None):
        self._ipc = SwayIPCClient(socket_path=socket_path)
        self._managed = ManagedConfSet(ipc=self._ipc)
        try:
            self._managed.inject_includes()
        except Exception:
            pass

        self._history: list[WMCommandResult] = []

        self._outputs = SwayOutputsManager(self._ipc, managed_conf=self._managed.outputs)
        self._inputs = SwayInputsManager(
            self._ipc,
            managed_conf=self._managed.inputs,
            sway_config_path=self._managed.sway_config_path,
        )
        self._workspaces = SwayWorkspaceManager(
            self._ipc,
            managed_conf=self._managed.appearance,
            sway_config_path=self._managed.sway_config_path,
            record_cmd_fn=self._record_command,
        )
        self._keybindings = KeybindingManager(
            self._managed.keybinds,
            sway_config_path=self._managed.sway_config_path,
            record_cmd_fn=self._record_command,
        )
        self._startup = SwayStartupManager(
            self._managed.startup,
            record_cmd_fn=self._record_command,
        )

    def _record_command(self, result: WMCommandResult) -> None:
        self._history.append(result)

    @property
    def managed(self) -> ManagedConfSet:
        return self._managed

    @property
    def keybindings(self) -> KeybindingManager:
        return self._keybindings

    @property
    def startup(self) -> SwayStartupManager | None:
        return getattr(self, "_startup", None)

    @property
    def name(self) -> str:
        return "sway"

    @property
    def display_name(self) -> str:
        return "Sway (Wayland i3-compatible)"

    def is_available(self) -> bool:
        return self._ipc.is_available()

    def get_version(self) -> str:
        try:
            ver_dict = self._ipc.get_version()
            human_readable = ver_dict.get("human_readable", "")
            if human_readable:
                return human_readable
            major = ver_dict.get("major", 1)
            minor = ver_dict.get("minor", 0)
            patch = ver_dict.get("patch", 0)
            return f"sway version {major}.{minor}.{patch}"
        except Exception:
            return "sway (unknown version)"

    @property
    def outputs(self) -> WMOutputsManager:
        return self._outputs

    @property
    def inputs(self) -> WMInputsManager:
        return self._inputs

    @property
    def workspaces(self) -> WMWorkspaceManager:
        return self._workspaces

    def get_command_history(self) -> Sequence[WMCommandResult]:
        return tuple(self._history)
