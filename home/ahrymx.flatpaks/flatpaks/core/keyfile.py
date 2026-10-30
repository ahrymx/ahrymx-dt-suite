"""A GLib key file, read and edited without losing what we did not touch.

Flatpak's override files and an app's `metadata` are GLib key files: `[Group]`
headers, `key=value` lines, `#` comments, and list values separated by `;`.
Python's `configparser` is close and wrong: it lower-cases keys, rejects a
repeated key, treats `;` as a comment, and rewrites the whole file -- comments
gone, order changed -- on every save.

So this keeps the file as its lines. A read parses them; an edit replaces,
appends or deletes exactly the line it is about; `dump()` joins them back. A
file we read and wrote without changing a key comes back byte for byte, which
is the property `tests/test_keyfile.py` holds it to. A key we did change keeps
its place in the group.

Escapes follow `g_key_file_parse_value_as_string` and its list form: `\\s`,
`\\n`, `\\t`, `\\r`, `\\\\`, and `\\;` inside a list item.
"""

from __future__ import annotations

import re

_GROUP = re.compile(r"^\[(?P<name>[^\[\]]+)\]\s*$")
_ESCAPES = {"s": " ", "n": "\n", "t": "\t", "r": "\r", "\\": "\\", ";": ";"}


class _Group:
    """One `[header]` and the lines under it, comments and blanks included."""

    def __init__(self, name: str | None, header: str | None) -> None:
        self.name = name
        self.header = header
        self.lines: list[str] = []

    def find(self, key: str) -> int | None:
        for index, line in enumerate(self.lines):
            if _key_of(line) == key:
                return index
        return None

    def has_keys(self) -> bool:
        return any(_key_of(line) is not None for line in self.lines)


def _key_of(line: str) -> str | None:
    stripped = line.lstrip()
    if not stripped or stripped.startswith("#") or "=" not in stripped:
        return None
    return stripped.split("=", 1)[0].strip()


def _value_of(line: str) -> str:
    return line.split("=", 1)[1].lstrip()


def unescape(raw: str) -> str:
    """A single string value, as GLib would hand it back."""
    out: list[str] = []
    chars = iter(raw)
    for char in chars:
        if char == "\\":
            nxt = next(chars, "")
            out.append(_ESCAPES.get(nxt, nxt))
        else:
            out.append(char)
    return "".join(out)


def split_list(raw: str) -> list[str]:
    """A list value: split at each unescaped `;`, then unescape each item.

    GLib writes a trailing `;`, so the empty item after it is not an item.
    """
    items: list[str] = []
    current: list[str] = []
    chars = iter(raw)
    for char in chars:
        if char == "\\":
            current.append(char + next(chars, ""))
        elif char == ";":
            items.append(unescape("".join(current)))
            current = []
        else:
            current.append(char)
    if current:
        items.append(unescape("".join(current)))
    return [item for item in items if item != ""]


def _escape(value: str, *, in_list: bool) -> str:
    out = value.replace("\\", "\\\\").replace("\n", "\\n").replace("\t", "\\t")
    out = out.replace("\r", "\\r")
    if in_list:
        out = out.replace(";", "\\;")
    if out.startswith(" "):
        out = "\\s" + out[1:]
    return out


def join_list(items: list[str]) -> str:
    """The value `g_key_file_set_string_list` would write, trailing `;` and all."""
    return "".join(_escape(item, in_list=True) + ";" for item in items)


class KeyFile:
    """The lines of a key file, editable one key at a time."""

    def __init__(self, text: str = "") -> None:
        self._trailing_newline = text.endswith("\n") or text == ""
        self._groups: list[_Group] = [_Group(None, None)]
        for line in text.splitlines():
            match = _GROUP.match(line.strip())
            if match:
                self._groups.append(_Group(match.group("name"), line))
            else:
                self._groups[-1].lines.append(line)

    # -- reading -------------------------------------------------------------

    def _group(self, name: str) -> _Group | None:
        # The last one wins, as it does in GLib for a repeated header.
        found = None
        for group in self._groups:
            if group.name == name:
                found = group
        return found

    def groups(self) -> list[str]:
        return [g.name for g in self._groups if g.name is not None]

    def has_group(self, name: str) -> bool:
        return self._group(name) is not None

    def keys(self, group: str) -> list[str]:
        found = self._group(group)
        if found is None:
            return []
        keys: list[str] = []
        for line in found.lines:
            key = _key_of(line)
            if key is not None and key not in keys:
                keys.append(key)
        return keys

    def raw(self, group: str, key: str) -> str | None:
        """The value exactly as written, escapes and all. The last line wins."""
        found = self._group(group)
        if found is None:
            return None
        value = None
        for line in found.lines:
            if _key_of(line) == key:
                value = _value_of(line)
        return value

    def get(self, group: str, key: str) -> str | None:
        raw = self.raw(group, key)
        return None if raw is None else unescape(raw)

    def get_list(self, group: str, key: str) -> list[str] | None:
        raw = self.raw(group, key)
        return None if raw is None else split_list(raw)

    # -- editing -------------------------------------------------------------

    def set_raw(self, group: str, key: str, raw: str) -> None:
        """Write `key=raw`, in place if the key exists, else at the group's end."""
        line = f"{key}={raw}"
        found = self._group(group)
        if found is None:
            previous = self._groups[-1]
            if previous.name is not None or any(x.strip() for x in previous.lines):
                if not previous.lines or previous.lines[-1].strip():
                    previous.lines.append("")
            found = _Group(group, f"[{group}]")
            self._groups.append(found)
        index = found.find(key)
        if index is not None:
            # Drop any repeats below, so the line we write is the one read back.
            found.lines = [
                x for i, x in enumerate(found.lines) if i <= index or _key_of(x) != key
            ]
            found.lines[index] = line
            return
        # After the last key line, so a blank line separating this group from
        # the next one stays where it was.
        insert_at = 0
        for i, existing in enumerate(found.lines):
            if existing.strip():
                insert_at = i + 1
        found.lines.insert(insert_at, line)

    def set(self, group: str, key: str, value: str) -> None:
        self.set_raw(group, key, _escape(value, in_list=False))

    def set_list(self, group: str, key: str, items: list[str]) -> None:
        self.set_raw(group, key, join_list(items))

    def remove(self, group: str, key: str) -> None:
        """Delete the key. A group left with no keys and no comments goes too."""
        found = self._group(group)
        if found is None:
            return
        found.lines = [x for x in found.lines if _key_of(x) != key]
        if not found.has_keys() and not any(x.strip() for x in found.lines):
            index = self._groups.index(found)
            del self._groups[index]
            previous = self._groups[index - 1]
            if index == len(self._groups):
                # It was the last group: the blank line that separated it from
                # the one before is now trailing.
                while previous.lines and not previous.lines[-1].strip():
                    previous.lines.pop()

    def is_empty(self) -> bool:
        return not any(g.has_keys() for g in self._groups)

    # -- writing -------------------------------------------------------------

    def dump(self) -> str:
        lines: list[str] = []
        for group in self._groups:
            if group.header is not None:
                lines.append(group.header)
            lines.extend(group.lines)
        if not lines:
            return ""
        text = "\n".join(lines)
        return text + "\n" if self._trailing_newline else text
