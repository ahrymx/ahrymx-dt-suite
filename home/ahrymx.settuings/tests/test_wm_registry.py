"""Tests for WM backend registration and detection."""

import pytest

from settuings.core.exceptions import WMNotAvailableError
from settuings.wm.base import (
    WMBackend,
    WMInputsManager,
    WMOutputsManager,
    WMWorkspaceManager,
)
from settuings.wm.mock.backend import MockWMBackend
from settuings.wm.registry import (
    detect_backend,
    get_backend,
    list_registered_backends,
    register_backend,
)


def test_list_registered_backends():
    backends = list_registered_backends()
    assert "sway" in backends
    assert "mock" in backends


def test_detect_backend_env_override(monkeypatch):
    monkeypatch.setenv("SETTUINGS_WM", "mock")
    assert detect_backend() == "mock"


def test_detect_backend_swaysock(monkeypatch):
    monkeypatch.delenv("SETTUINGS_WM", raising=False)
    monkeypatch.setenv("SWAYSOCK", "/run/user/1000/sway-ipc.sock")
    assert detect_backend() == "sway"


def test_get_backend_mock():
    backend = get_backend("mock")
    assert isinstance(backend, MockWMBackend)
    assert backend.name == "mock"
    assert backend.is_available() is True


def test_get_backend_sway_fallback_to_mock(monkeypatch):
    # In headless container without sway, requesting sway with fallback_to_mock returns mock
    monkeypatch.delenv("SWAYSOCK", raising=False)
    backend = get_backend("sway", fallback_to_mock=True)
    assert isinstance(backend, MockWMBackend)


def test_get_backend_sway_no_fallback_raises(monkeypatch):
    monkeypatch.delenv("SWAYSOCK", raising=False)
    with pytest.raises(WMNotAvailableError):
        get_backend("sway", fallback_to_mock=False)


def test_register_custom_backend():
    class DummyBackend(WMBackend):
        @property
        def name(self) -> str:
            return "dummy"

        @property
        def display_name(self) -> str:
            return "Dummy WM"

        def is_available(self) -> bool:
            return True

        def get_version(self) -> str:
            return "dummy 1.0"

        @property
        def outputs(self) -> WMOutputsManager:
            return None  # type: ignore

        @property
        def inputs(self) -> WMInputsManager:
            return None  # type: ignore

        @property
        def workspaces(self) -> WMWorkspaceManager:
            return None  # type: ignore

        def get_command_history(self):
            return ()

    register_backend("dummy", DummyBackend)
    assert "dummy" in list_registered_backends()
    inst = get_backend("dummy")
    assert inst.name == "dummy"
