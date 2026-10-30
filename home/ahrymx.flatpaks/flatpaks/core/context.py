"""A sandbox context: what one metadata or override file says, and the merge.

This is `FlatpakContext` from flatpak's `common/flatpak-context.c`, in the
parts this tool shows: the four name lists, filesystems, persistent paths, the
environment and the two bus policies. The rules are flatpak's, read from its
source rather than guessed:

* A list item `x` grants, `!x` revokes, and a later layer's word on `x`
  replaces an earlier one's (`flatpak_permissions_merge`).
* A filesystem is `path`, `path:ro`, `path:rw`, `path:create` or `!path`.
  `!host:reset` (stored as `host-reset`) also throws away every filesystem the
  layers below granted (`flatpak_context_merge`).
* An environment variable set to nothing, or named in `unset-environment`, is
  unset.
* Persistent paths only accumulate.

**What is not understood is kept, not dropped.** A list item this model cannot
read -- flatpak's newer conditional `if:x11:!has-wayland`, or a name added
after this was written -- is carried in `extra` and written back exactly as it
was. Saving the form must never delete a line the form could not show.
"""

from __future__ import annotations

from dataclasses import dataclass, field

from flatpaks.core.keyfile import KeyFile, split_list
from flatpaks.core.permissions import FILESYSTEMS, PERSISTENT, TOGGLE_KEYS

CONTEXT = "Context"
ENVIRONMENT = "Environment"
SESSION_BUS = "Session Bus Policy"
SYSTEM_BUS = "System Bus Policy"
UNSET_ENV = "unset-environment"

HOST_RESET = "host-reset"


@dataclass
class Context:
    """One layer: a metadata file, or one override file."""

    toggles: dict[str, dict[str, bool]] = field(
        default_factory=lambda: {key: {} for key in TOGGLE_KEYS}
    )
    extra: dict[str, list[str]] = field(default_factory=dict)
    filesystems: dict[str, str] = field(default_factory=dict)
    persistent: list[str] = field(default_factory=list)
    environment: dict[str, str | None] = field(default_factory=dict)
    session_bus: dict[str, str] = field(default_factory=dict)
    system_bus: dict[str, str] = field(default_factory=dict)

    def copy(self) -> Context:
        return Context(
            toggles={k: dict(v) for k, v in self.toggles.items()},
            extra={k: list(v) for k, v in self.extra.items()},
            filesystems=dict(self.filesystems),
            persistent=list(self.persistent),
            environment=dict(self.environment),
            session_bus=dict(self.session_bus),
            system_bus=dict(self.system_bus),
        )

    def is_empty(self) -> bool:
        return not (
            any(self.toggles.values())
            or any(self.extra.values())
            or self.filesystems
            or self.persistent
            or self.environment
            or self.session_bus
            or self.system_bus
        )


# -- tokens ------------------------------------------------------------------


def _split_mode(token: str) -> tuple[str, str]:
    """`path` and the suffix after its first unescaped `:`."""
    index = 0
    while index < len(token):
        if token[index] == "\\":
            index += 2
            continue
        if token[index] == ":":
            return token[:index], token[index + 1 :]
        index += 1
    return token, ""


def parse_filesystem(token: str) -> tuple[str, str] | None:
    """`(path, mode)` for one filesystems item, or None if it cannot be read."""
    negated = token.startswith("!")
    path, suffix = _split_mode(token[1:] if negated else token)
    if not path:
        return None
    if negated:
        if suffix == "reset" and path == "host":
            return HOST_RESET, "none"
        return path, "none"
    if suffix in ("", "rw"):
        return path, "rw"
    if suffix in ("ro", "create"):
        return path, suffix
    return None


def filesystem_token(path: str, mode: str) -> str:
    if path == HOST_RESET:
        return "!host:reset"
    if mode == "none":
        return f"!{path}"
    if mode == "rw":
        return path
    return f"{path}:{mode}"


# -- reading -----------------------------------------------------------------


def _read_toggles(items: list[str]) -> tuple[dict[str, bool], list[str]]:
    granted: dict[str, bool] = {}
    extra: list[str] = []
    for item in items:
        if ":" in item:
            extra.append(item)
        elif item.startswith("!"):
            granted[item[1:]] = False
        else:
            granted[item] = True
    return granted, extra


def _read_filesystems(items: list[str]) -> tuple[dict[str, str], list[str]]:
    paths: dict[str, str] = {}
    extra: list[str] = []
    for item in items:
        parsed = parse_filesystem(item)
        if parsed is None:
            extra.append(item)
        else:
            paths[parsed[0]] = parsed[1]
    return paths, extra


def read_context(keyfile: KeyFile) -> Context:
    """The layer a key file describes. Groups it does not know are ignored."""
    context = Context()
    for key in TOGGLE_KEYS:
        items = keyfile.get_list(CONTEXT, key) or []
        context.toggles[key], extra = _read_toggles(items)
        if extra:
            context.extra[key] = extra
    filesystems, extra = _read_filesystems(keyfile.get_list(CONTEXT, FILESYSTEMS) or [])
    context.filesystems = filesystems
    if extra:
        context.extra[FILESYSTEMS] = extra
    context.persistent = keyfile.get_list(CONTEXT, PERSISTENT) or []
    for key in keyfile.keys(ENVIRONMENT):
        value = keyfile.get(ENVIRONMENT, key)
        context.environment[key] = value or None
    for name in keyfile.get_list(CONTEXT, UNSET_ENV) or []:
        context.environment[name] = None
    for key in keyfile.keys(SESSION_BUS):
        context.session_bus[key] = keyfile.get(SESSION_BUS, key) or "none"
    for key in keyfile.keys(SYSTEM_BUS):
        context.system_bus[key] = keyfile.get(SYSTEM_BUS, key) or "none"
    return context


def parse_context(text: str) -> Context:
    return read_context(KeyFile(text))


# -- writing -----------------------------------------------------------------


def _toggle_items(granted: dict[str, bool], extra: list[str]) -> list[str]:
    return [name if on else f"!{name}" for name, on in granted.items()] + list(extra)


def _write_list(keyfile: KeyFile, key: str, items: list[str], unchanged: bool) -> None:
    if unchanged:
        return
    if items:
        keyfile.set_list(CONTEXT, key, items)
    else:
        keyfile.remove(CONTEXT, key)


def _write_group(keyfile: KeyFile, group: str, old: dict, new: dict, render) -> None:
    for key in old:
        if key not in new:
            keyfile.remove(group, key)
    for key, value in new.items():
        if key in old and old[key] == value:
            continue
        keyfile.set(group, key, render(value))


def write_context(keyfile: KeyFile, context: Context) -> KeyFile:
    """Make `keyfile` say `context`, touching only the keys that differ.

    Compared by meaning, not by text: `home` and `home:rw` are one grant, so a
    file that says `home:rw` is left saying it unless the grant itself changed.
    """
    before = read_context(keyfile)
    for key in TOGGLE_KEYS:
        new_extra = context.extra.get(key, [])
        same = (
            before.toggles.get(key, {}) == context.toggles.get(key, {})
            and before.extra.get(key, []) == new_extra
        )
        _write_list(keyfile, key, _toggle_items(context.toggles.get(key, {}), new_extra), same)

    fs_extra = context.extra.get(FILESYSTEMS, [])
    same = before.filesystems == context.filesystems and before.extra.get(FILESYSTEMS, []) == fs_extra
    items = [filesystem_token(p, m) for p, m in context.filesystems.items()] + fs_extra
    _write_list(keyfile, FILESYSTEMS, items, same)

    _write_list(keyfile, PERSISTENT, list(context.persistent), before.persistent == context.persistent)

    if before.environment != context.environment:
        # Unset variables go in both places, as flatpak itself writes them:
        # an older flatpak reads the empty value, a newer one the list.
        _write_group(keyfile, ENVIRONMENT, before.environment, context.environment, lambda v: v or "")
        unset = [k for k, v in context.environment.items() if v is None]
        old_unset = split_list(keyfile.raw(CONTEXT, UNSET_ENV) or "")
        _write_list(keyfile, UNSET_ENV, unset, old_unset == unset)

    _write_group(keyfile, SESSION_BUS, before.session_bus, context.session_bus, str)
    _write_group(keyfile, SYSTEM_BUS, before.system_bus, context.system_bus, str)
    return keyfile


# -- merging -----------------------------------------------------------------


def merge(layers: list[Context]) -> Context:
    """The context flatpak runs an app with, lowest layer first."""
    result = Context()
    for layer in layers:
        for key in TOGGLE_KEYS:
            result.toggles.setdefault(key, {}).update(layer.toggles.get(key, {}))
        for key, items in layer.extra.items():
            result.extra.setdefault(key, []).extend(i for i in items if i not in result.extra.get(key, []))
        if HOST_RESET in layer.filesystems:
            result.filesystems.clear()
        result.filesystems.update(layer.filesystems)
        for path in layer.persistent:
            if path not in result.persistent:
                result.persistent.append(path)
        result.environment.update(layer.environment)
        result.session_bus.update(layer.session_bus)
        result.system_bus.update(layer.system_bus)
    return result
