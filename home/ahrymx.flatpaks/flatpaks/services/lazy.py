"""Deferred first probe for a service's state.

Copied from `home/ahrymx.devpods/devpods/services/lazy.py`, itself a copy of
`home/ahrymx.settuings/settuings/services/lazy.py`, deliberately and
not imported: flatpaks installs into its own virtualenv, and importing across
packages would make it depend on settuings being installed as well. The repo's
rule is that each package stands alone. Fixes belong in every copy.

What follows is that file's own prose, unedited, examples included -- it
describes settuings' services rather than flatpaks'. Keeping it word for word
is what makes the two copies diffable, which is how a fix in one is found to
be missing from the other.

Every service in this package answers questions about the live system, and
answering costs something: a `pactl` or `bluetoothctl` call, a walk of
/sys/class, a gsettings round trip. Those used to run in the constructor, so
building a service queried the machine -- and the app built all eleven of them
before it drew its first frame. Opening Displays paid for Bluetooth.

`LazyState` moves that first probe to the first *read* of the state. A
constructor sets the defaults it wants and returns; the service is then free,
and the probe happens when something actually asks. Because the descriptor
guards the attribute itself rather than one accessor, a setter that reaches
straight for ``self._state.volume`` loads it too, and no method can forget.

Usage:

    class ThingService:
        _state = LazyState()

        def __init__(self) -> None:
            self._state = ThingState()      # defaults; no probe

        def _load_state(self) -> None:       # the one-off probe
            self._state.value = read_the_system()

A write before the first read -- a plain ``self._state = ...`` -- stores the
value without probing, which is what makes the constructor cheap. Writing a
whole new state object after loading is fine too; the probe has already run and
does not run again.
"""

from __future__ import annotations

from typing import Any


class LazyState:
    """A service attribute whose first read runs the service's `_load_state`."""

    def __set_name__(self, owner: type, name: str) -> None:
        # Two private slots per descriptor, named after the attribute, so a
        # service may hold more than one and they cannot collide.
        self._value_slot = f"__lazy_{name}"
        self._loaded_slot = f"__lazy_{name}_loaded"

    def __get__(self, obj: Any, objtype: type | None = None) -> Any:
        if obj is None:
            return self
        if not obj.__dict__.get(self._loaded_slot):
            # Marked before the call, not after: _load_state reads and writes
            # this same attribute, and would otherwise recurse forever.
            obj.__dict__[self._loaded_slot] = True
            obj._load_state()
        return obj.__dict__.get(self._value_slot)

    def __set__(self, obj: Any, value: Any) -> None:
        obj.__dict__[self._value_slot] = value

    def is_loaded(self, obj: Any) -> bool:
        """Whether the probe has run. For tests and for logging, not for logic."""
        return bool(obj.__dict__.get(self._loaded_slot))


def forget_state(service: object) -> bool:
    """Forget what `service` read, so its next read asks the machine again.

    `LazyState` loads once and keeps the answer, which is what makes a service
    cheap to hold. It also makes it stale: the volume you set from a Waybar
    click, the network that dropped while you were in another menu. Entering a
    settings screen is exactly the moment to stop trusting an old answer, so
    the view says this before it draws.

    Every `LazyState` on the service's class is forgotten -- a service with two
    of them has both re-read, since a half-fresh screen is the harder thing to
    reason about. Returns whether there was anything to forget, for logging.
    """
    forgot = False
    for klass in type(service).__mro__:
        for name, attr in vars(klass).items():
            if isinstance(attr, LazyState):
                if service.__dict__.pop(f"__lazy_{name}_loaded", None):
                    forgot = True
    return forgot
