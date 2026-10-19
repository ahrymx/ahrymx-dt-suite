"""Load the daemon, which is an executable with no `.py` on the end.

`usb-notify` is installed into `~/.local/bin` and run as a command, so it is
named the way a command is named -- and that is not an importable module name.
It is loaded here by path instead.

The `sys.modules` line is not optional and is the whole reason this is a
fixture rather than two lines at the top of each test file: `@dataclass` looks
its own class's module up in `sys.modules` to resolve annotations, and a module
executed without being registered there raises `AttributeError: 'NoneType'
object has no attribute '__dict__'` at import time. Measured, not guessed --
that is the error this file was written in response to.
"""

from __future__ import annotations

import importlib.machinery
import importlib.util
import sys
from pathlib import Path

import pytest

DAEMON = Path(__file__).resolve().parent.parent / "usb-notify"


def load_daemon():
    """The daemon as a module object."""
    loader = importlib.machinery.SourceFileLoader("usb_notify", str(DAEMON))
    spec = importlib.util.spec_from_loader("usb_notify", loader)
    assert spec is not None
    module = importlib.util.module_from_spec(spec)
    sys.modules["usb_notify"] = module
    loader.exec_module(module)
    return module


@pytest.fixture(scope="session")
def un():
    return load_daemon()
