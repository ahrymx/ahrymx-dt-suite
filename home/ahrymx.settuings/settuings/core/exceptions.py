"""Custom exception classes for settuings."""


class SettuiError(Exception):
    """Base exception for settuings."""


class WMError(SettuiError):
    """Base exception for window manager interactions."""


class WMNotAvailableError(WMError):
    """Raised when the requested window manager is not running or available."""


class WMCommandError(WMError):
    """Raised when a window manager IPC command fails."""

    def __init__(self, command: str, error: str):
        super().__init__(f"WM command failed: {command} -> {error}")
        self.command = command
        self.error = error


class ServiceError(SettuiError):
    """Raised when a system service interaction fails."""
