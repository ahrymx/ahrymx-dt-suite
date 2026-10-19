"""Window Manager Backend Registry and Detection.

Allows runtime detection and swapping of WM backends (Sway, Mock, Hyprland, etc.).
"""

from __future__ import annotations

import logging
import os
import shutil

from settuings.core.exceptions import WMNotAvailableError
from settuings.wm.base import WMBackend
from settuings.wm.mock.backend import MockWMBackend
from settuings.wm.sway.backend import SwayBackend

logger = logging.getLogger(__name__)

# Registry mapping backend identifier to class
_BACKENDS: dict[str, type[WMBackend]] = {
    "sway": SwayBackend,
    "mock": MockWMBackend,
}


def register_backend(name: str, backend_cls: type[WMBackend]) -> None:
    """Register a new window manager backend class."""
    _BACKENDS[name.lower()] = backend_cls
    logger.info("Registered WM backend: %s (%s)", name, backend_cls.__name__)


def list_registered_backends() -> list[str]:
    """Return list of all registered backend names."""
    return list(_BACKENDS.keys())


def detect_backend() -> str:
    """Detect the currently running window manager from the environment."""
    # 1. Check explicit environment override
    env_override = os.environ.get("SETTUINGS_WM", "").lower()
    if env_override and env_override in _BACKENDS:
        return env_override

    # 2. Check for Sway socket or environment
    if os.environ.get("SWAYSOCK"):
        return "sway"

    desktop = os.environ.get("XDG_CURRENT_DESKTOP", "").lower()
    session = os.environ.get("DESKTOP_SESSION", "").lower()
    if "sway" in desktop or "sway" in session:
        return "sway"

    # 3. Check if swaymsg can reach a compositor
    if shutil.which("swaymsg"):
        try:
            temp_backend = SwayBackend()
            if temp_backend.is_available():
                return "sway"
        except Exception:
            pass

    # 4. Fallback to mock backend
    return "mock"


def get_backend(name: str | None = None, fallback_to_mock: bool = True, **kwargs) -> WMBackend:
    """Get an instantiated WM backend.

    Args:
        name: Name of backend ('sway', 'mock', 'auto', etc.). If None or 'auto',
              detects automatically.
        fallback_to_mock: If the requested or detected backend is not available,
                          fall back to MockWMBackend instead of raising.
        **kwargs: Passed to the backend constructor.

    Returns:
        Instantiated WMBackend.
    """
    target = name.lower() if name and name != "auto" else detect_backend()

    if target not in _BACKENDS:
        available = ", ".join(_BACKENDS.keys())
        raise WMNotAvailableError(
            f"Unknown WM backend '{target}'. Registered backends: {available}"
        )

    backend_cls = _BACKENDS[target]
    backend = backend_cls(**kwargs)

    if not backend.is_available():
        if fallback_to_mock and target != "mock":
            logger.warning(
                "WM backend '%s' is not reachable. Falling back to 'mock' backend.",
                target,
            )
            return MockWMBackend()
        raise WMNotAvailableError(
            f"WM backend '{target}' is not running or not reachable in this environment."
        )

    return backend
