"""Abstract Base Classes for Window Manager Backends.

This architecture decouples the settings UI and high-level controllers
from specific window managers. Adding support for Hyprland, i3, River, KWin, etc.
only requires implementing these interfaces.
"""

from __future__ import annotations

from abc import ABC, abstractmethod
from collections.abc import Sequence
from typing import Any

from settuings.core.models import (
    BorderConfig,
    BorderStyle,
    FocusFollowsMouse,
    GapsConfig,
    InputDevice,
    Output,
    OutputApplyConfig,
    OutputTransform,
    RenderBitDepth,
    WMCommandResult,
    Workspace,
)


class WMOutputsManager(ABC):
    """Abstract interface for managing display monitors/outputs."""

    @abstractmethod
    def get_outputs(self) -> list[Output]:
        """Fetch all connected outputs and their current status."""

    @abstractmethod
    def apply_output_config(self, config: OutputApplyConfig) -> WMCommandResult:
        """Apply a batch or single configuration change to an output."""

    @abstractmethod
    def set_output_enabled(self, name: str, enabled: bool) -> WMCommandResult:
        """Enable or disable an output display."""

    @abstractmethod
    def set_output_mode(
        self, name: str, width: int, height: int, refresh_rate: float | None = None
    ) -> WMCommandResult:
        """Set output resolution and optional refresh rate."""

    @abstractmethod
    def set_output_scale(self, name: str, scale: float) -> WMCommandResult:
        """Set scaling factor for HiDPI/fractional scaling."""

    @abstractmethod
    def set_output_position(self, name: str, x: int, y: int) -> WMCommandResult:
        """Set output layout coordinate in virtual space."""

    @abstractmethod
    def set_output_transform(self, name: str, transform: OutputTransform) -> WMCommandResult:
        """Set output orientation / rotation."""

    # -- Optional HDR / wide colour gamut controls ---------------------------
    # Backends that cannot drive HDR inherit these and report it cleanly
    # instead of raising, so the UI stays usable on every window manager.

    supports_adaptive_sync: bool = False
    """Whether this backend implements Adaptive Sync / VRR control."""

    supports_hdr: bool = False
    """Whether this backend implements the HDR commands at all."""

    supports_render_bit_depth: bool = False
    """Whether this backend implements bits-per-colour-channel control."""

    def set_output_adaptive_sync(self, name: str, enabled: bool) -> WMCommandResult:
        """Enable or disable Adaptive Sync / VRR output."""
        return WMCommandResult(
            success=False,
            command=f"output {name} adaptive_sync {'on' if enabled else 'off'}",
            error="Adaptive sync control is not supported by this window manager backend",
        )

    def hdr_advisory(self) -> str | None:
        """Advisory note about HDR on this compositor, or None when there is none.

        Advisory only: it is shown next to the control but never disables it.
        Whether a directive is accepted is the compositor's answer to give, and
        its error text is reported verbatim when it refuses.
        """
        return None

    def set_output_hdr(self, name: str, enabled: bool) -> WMCommandResult:
        """Enable or disable High Dynamic Range output."""
        return WMCommandResult(
            success=False,
            command=f"output {name} hdr {'on' if enabled else 'off'}",
            error="HDR control is not supported by this window manager backend",
        )

    def set_output_render_bit_depth(self, name: str, depth: RenderBitDepth) -> WMCommandResult:
        """Set bits per colour channel used for rendering and scanout (8 or 10)."""
        return WMCommandResult(
            success=False,
            command=f"output {name} render_bit_depth {depth}",
            error="Render bit depth control is not supported by this window manager backend",
        )


class WMInputsManager(ABC):
    """Abstract interface for managing input peripherals."""

    @abstractmethod
    def get_inputs(self) -> list[InputDevice]:
        """Fetch all detected input devices and their current options."""

    @abstractmethod
    def set_tap_to_click(self, identifier: str, enabled: bool) -> WMCommandResult:
        """Enable or disable tap-to-click on touchpad."""

    @abstractmethod
    def set_natural_scroll(self, identifier: str, enabled: bool) -> WMCommandResult:
        """Enable or disable natural scrolling (reverse scroll)."""

    @abstractmethod
    def set_pointer_accel(self, identifier: str, speed: float) -> WMCommandResult:
        """Set pointer acceleration speed (-1.0 to 1.0)."""

    @abstractmethod
    def set_accel_profile(self, identifier: str, profile: str) -> WMCommandResult:
        """Set pointer acceleration profile (e.g. 'adaptive', 'flat')."""

    @abstractmethod
    def set_keyboard_repeat(self, identifier: str, delay_ms: int, rate_hz: int) -> WMCommandResult:
        """Set keyboard repeat delay (ms) and rate (Hz)."""

    @abstractmethod
    def set_keyboard_layout(self, identifier: str, layout: str) -> WMCommandResult:
        """Set keyboard layout (e.g. 'us', 'gb', 'de') and persist configuration."""


class WMWorkspaceManager(ABC):
    """Abstract interface for managing workspaces and compositor behavior."""

    @abstractmethod
    def get_workspaces(self) -> list[Workspace]:
        """Fetch active workspaces and window counts."""

    @abstractmethod
    def get_gaps(self) -> GapsConfig:
        """Get current inner and outer gaps."""

    @abstractmethod
    def set_gaps(self, inner: int | None = None, outer: int | None = None) -> WMCommandResult:
        """Set inner and/or outer gaps."""

    @abstractmethod
    def get_borders(self) -> BorderConfig:
        """Get current window border settings."""

    @abstractmethod
    def set_borders(self, style: BorderStyle, thickness: int = 2) -> WMCommandResult:
        """Set default window border style and thickness."""

    @abstractmethod
    def get_focus_follows_mouse(self) -> FocusFollowsMouse:
        """Get focus-follows-mouse policy."""

    @abstractmethod
    def set_focus_follows_mouse(self, mode: FocusFollowsMouse) -> WMCommandResult:
        """Set focus-follows-mouse policy ('yes', 'no', 'always')."""

    @abstractmethod
    def reload_config(self) -> WMCommandResult:
        """Reload the window manager's configuration file."""


class WMBackend(ABC):
    """Abstract Base Class for a Window Manager Backend.

    Provides high-level properties and sub-managers for outputs, inputs,
    and workspaces.
    """

    @property
    @abstractmethod
    def name(self) -> str:
        """Machine-friendly identifier, e.g. 'sway', 'hyprland', 'mock'."""

    @property
    @abstractmethod
    def display_name(self) -> str:
        """Human-friendly display name, e.g. 'Sway (Wayland)'."""

    @abstractmethod
    def is_available(self) -> bool:
        """Check if this WM backend is currently running and reachable."""

    @abstractmethod
    def get_version(self) -> str:
        """Return the window manager's version string."""

    @property
    @abstractmethod
    def outputs(self) -> WMOutputsManager:
        """Sub-manager for displays and outputs."""

    @property
    @abstractmethod
    def inputs(self) -> WMInputsManager:
        """Sub-manager for keyboards, touchpads, and mice."""

    @property
    @abstractmethod
    def workspaces(self) -> WMWorkspaceManager:
        """Sub-manager for workspaces and compositor settings."""

    @property
    def keybindings(self) -> Any | None:
        """Optional keybinding manager."""
        return None

    @property
    def startup(self) -> Any | None:
        """Optional startup manager for window manager startup directives."""
        return None

    @abstractmethod
    def get_command_history(self) -> Sequence[WMCommandResult]:
        """Return history of commands executed by this backend."""
