"""The layers one app runs with, and the grants they add up to.

Layer order is flatpak's own (`flatpak_deploy_get_overrides` and
`flatpak_dir_load_deployed` in `common/flatpak-dir.c`): the app's metadata,
then the system global override and the system app override -- **for a
system-installed app only** -- then the user global override and the user app
override, which apply whichever installation the app is in. That asymmetry is
why a system override shows on a system app's page and never on a user one's.

A `Grant` is one permission in effect, named the same way everywhere: the
Overview's rows, the Upgrades diff, the Global page's "affects" line.
"""

from __future__ import annotations

from dataclasses import dataclass

from flatpaks.core.context import HOST_RESET, Context, filesystem_token, merge
from flatpaks.core.permissions import (
    BROAD_BUS_NAMES,
    BROAD_FILESYSTEMS,
    FS_MODE_LABELS,
    SOCKETS,
    TOGGLE_KEYS,
    TOGGLE_MAP,
    TOGGLE_SECTIONS,
    filesystem_label,
    toggle_label,
)

METADATA = "app"
SYSTEM_GLOBAL = "system global"
SYSTEM_APP = "system override"
USER_GLOBAL = "user global"
USER_APP = "user override"


@dataclass
class Layer:
    name: str
    context: Context


def app_layers(
    metadata: Context,
    *,
    system_install: bool,
    system_global: Context,
    system_app: Context,
    user_global: Context,
    user_app: Context,
) -> list[Layer]:
    layers = [Layer(METADATA, metadata)]
    if system_install:
        layers += [Layer(SYSTEM_GLOBAL, system_global), Layer(SYSTEM_APP, system_app)]
    layers += [Layer(USER_GLOBAL, user_global), Layer(USER_APP, user_app)]
    return layers


def effective(layers: list[Layer]) -> Context:
    return merge([layer.context for layer in layers])


def toggle_source(layers: list[Layer], key: str, value: str) -> str | None:
    """The last layer that says anything about `key=value`, or None."""
    found = None
    for layer in layers:
        if value in layer.context.toggles.get(key, {}):
            found = layer.name
    return found


def filesystem_source(layers: list[Layer], path: str) -> str | None:
    found = None
    for layer in layers:
        if HOST_RESET in layer.context.filesystems:
            found = None
        if path in layer.context.filesystems:
            found = layer.name
    return found


@dataclass(frozen=True)
class Grant:
    """One permission in effect."""

    id: str
    label: str
    group: str
    broad: bool = False


#: A toggle's group is its form section's title, so the Overview and the form
#: agree on what "Share" is called.
_GROUP = {key: title for title, key in TOGGLE_SECTIONS}


def source_of(layers: list[Layer], has) -> str | None:
    """The last layer whose context satisfies `has`, or None."""
    found = None
    for layer in layers:
        if has(layer.context):
            found = layer.name
    return found


def grants(context: Context) -> list[Grant]:
    """Every permission `context` grants, in form order."""
    out: list[Grant] = []
    toggles = context.toggles
    wayland = toggles.get(SOCKETS, {}).get("wayland", False)
    for key in TOGGLE_KEYS:
        for value, on in toggles.get(key, {}).items():
            if not on:
                continue
            known = TOGGLE_MAP.get(f"{key}={value}")
            broad = bool(known and known.broad)
            label = toggle_label(key, value)
            if key == SOCKETS and value == "x11" and not wayland:
                # X11 is shared by every X client; with no Wayland socket an
                # app has nothing else to draw with and the whole display open.
                broad = True
                label += " (no Wayland)"
            out.append(Grant(f"{key}={value}", label, _GROUP[key], broad))
    for key, items in context.extra.items():
        for item in items:
            out.append(Grant(f"{key}={item}", f"{item} (kept as written)", _GROUP.get(key, key.capitalize())))
    for path, mode in context.filesystems.items():
        if mode == "none" or path == HOST_RESET:
            continue
        label = f"{filesystem_label(path)} ({FS_MODE_LABELS[mode]})"
        token = filesystem_token(path, mode)
        out.append(Grant(f"filesystems={token}", label, "Filesystems", path in BROAD_FILESYSTEMS))
    for path in context.persistent:
        out.append(Grant(f"persistent={path}", f"~/{path} kept per app", "Persistent"))
    for bus, policies in (("session", context.session_bus), ("system", context.system_bus)):
        for name, policy in policies.items():
            if policy == "none":
                continue
            out.append(
                Grant(
                    f"{bus}-bus:{policy}={name}",
                    f"{policy} {name}",
                    f"{bus.capitalize()} bus",
                    name in BROAD_BUS_NAMES and policy in ("talk", "own"),
                )
            )
    return out


def diff(old: Context, new: Context) -> tuple[list[Grant], list[Grant]]:
    """`(added, removed)` going from `old` to `new`."""
    before = {g.id: g for g in grants(old)}
    after = {g.id: g for g in grants(new)}
    added = [g for gid, g in after.items() if gid not in before]
    removed = [g for gid, g in before.items() if gid not in after]
    return added, removed


# -- since install -------------------------------------------------------------

_UNSET = object()


def baseline(below: list[Layer]) -> Context:
    """What the app shipped with: its metadata, or nothing for the global form."""
    if below and below[0].name == METADATA:
        return below[0].context
    return Context()


def departs(base: Context, now: Context, kind: str, key: str, name: str) -> bool:
    """Whether `now` says something different from `base` about one setting.

    By what the app gets, not by what a file says: a revoke and an absence
    both mean no access, so an override that revokes what the app never asked
    for has changed nothing, and one that grants what it already asks for has
    not either.
    """
    if kind == "toggle":
        return now.toggles.get(key, {}).get(name, False) != base.toggles.get(key, {}).get(name, False)
    if kind == "fs":
        def access(context: Context) -> str | None:
            mode = context.filesystems.get(name)
            return None if mode == "none" else mode

        return access(now) != access(base)
    if kind == "persistent":
        return (name in now.persistent) != (name in base.persistent)
    if kind == "env":
        return now.environment.get(name, _UNSET) != base.environment.get(name, _UNSET)
    if kind == "bus":
        def policy(context: Context) -> str | None:
            found = (context.session_bus if key == "session" else context.system_bus).get(name)
            return None if found == "none" else found

        return policy(now) != policy(base)
    raise ValueError(f"unknown setting kind {kind!r}")
