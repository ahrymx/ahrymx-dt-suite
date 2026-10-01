"""Window Manager Backends and Interfaces."""

from settuings.wm.base import (
    WMBackend,
    WMInputsManager,
    WMOutputsManager,
    WMWorkspaceManager,
)
from settuings.wm.registry import (
    detect_backend,
    get_backend,
    list_registered_backends,
    register_backend,
)

__all__ = [
    "WMBackend",
    "WMInputsManager",
    "WMOutputsManager",
    "WMWorkspaceManager",
    "detect_backend",
    "get_backend",
    "list_registered_backends",
    "register_backend",
]
