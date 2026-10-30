"""Portal permissions: what an app may do through xdg-desktop-portal.

These are not in an override file. They live in the permission store, a
D-Bus service on the session bus, and flatpak's CLI reads and writes it:
`flatpak permission-show APP`, `permission-set TABLE ID APP PERM...` and
`permission-remove TABLE ID APP`. There is no global row in the store, so
Global Settings has no portals.

Each portal reads one table/id pair and its own vocabulary, taken from
xdg-desktop-portal's source (`shared/xdp-types.h`, `xdp-permissions.c`,
`location.c`, `gamemode.c`) rather than guessed:

* Most read a tristate: the first stored word is `yes`, `no` or `ask`.
* Location stores `ACCURACY,timestamp`; `NONE` is a refusal and any other
  accuracy is access, so allowing writes `EXACT 0`.
* GameMode allows unless `no` is stored.

`devices/microphone` and `devices/speakers` are in flatpak's list of known
ids, but no portal reads them, so they are not offered: a control that does
nothing is worse than none.

Not set is the install default: the portal asks the first time, or does what
its backend does. A portal row is changed since install whenever it is set.
"""

from __future__ import annotations

from dataclasses import dataclass

NOT_SET = "default"
#: A stored value this vocabulary has no word for. Shown, never written back
#: unless the reader picks something else.
KEPT = "kept"


@dataclass(frozen=True)
class Portal:
    key: str
    table: str
    id: str
    label: str
    #: The words the form offers, each with what it stores.
    choices: tuple[tuple[str, tuple[str, ...]], ...]

    def choice_of(self, stored: list[str]) -> str:
        """The word for a stored value: `NOT_SET` for none, `KEPT` for one it cannot name."""
        if not stored:
            return NOT_SET
        if self.key == "location":
            return "deny" if stored[0] == "NONE" else "allow"
        if self.key == "gamemode":
            return "deny" if "no" in stored else "allow"
        for word, perms in self.choices:
            if stored[0] == perms[0]:
                return word
        return KEPT

    def perms_of(self, word: str) -> tuple[str, ...]:
        return dict(self.choices)[word]


_TRISTATE = (("allow", ("yes",)), ("deny", ("no",)), ("ask", ("ask",)))
_BINARY = (("allow", ("yes",)), ("deny", ("no",)))

PORTALS: tuple[Portal, ...] = (
    Portal("background", "background", "background", "Run in the background", _TRISTATE),
    Portal("notification", "notifications", "notification", "Send notifications", _TRISTATE),
    Portal("camera", "devices", "camera", "Use the camera", _TRISTATE),
    Portal("location", "location", "location", "See your location", (("allow", ("EXACT", "0")), ("deny", ("NONE", "0")))),
    Portal("screenshot", "screenshot", "screenshot", "Take screenshots", _TRISTATE),
    Portal("realtime", "realtime", "realtime", "Run with realtime priority", _TRISTATE),
    Portal("gamemode", "gamemode", "gamemode", "Use GameMode", _BINARY),
)
PORTAL_MAP = {p.key: p for p in PORTALS}
_BY_ENTRY = {(p.table, p.id): p for p in PORTALS}


@dataclass
class PortalState:
    """One app's portal answers: the word per portal, and the raw value for `KEPT`."""

    words: dict[str, str]
    raw: dict[str, str]

    def copy(self) -> PortalState:
        return PortalState(dict(self.words), dict(self.raw))


def parse_permissions(stdout: str, app_id: str) -> PortalState:
    """`flatpak permission-show APP` piped: Table, Object, App, Permissions, Data, tab-separated."""
    words = {p.key: NOT_SET for p in PORTALS}
    raw: dict[str, str] = {}
    for line in stdout.splitlines():
        cells = line.split("\t")
        if len(cells) < 4 or cells[2].strip() != app_id:
            continue
        portal = _BY_ENTRY.get((cells[0].strip(), cells[1].strip()))
        if portal is None:
            continue
        stored = [p.strip() for p in cells[3].split(",") if p.strip()]
        words[portal.key] = portal.choice_of(stored)
        raw[portal.key] = ",".join(stored)
    return PortalState(words, raw)


def portal_changes(saved: PortalState, draft: PortalState) -> list[str]:
    """The portal keys whose word the draft changes."""
    return [key for key in PORTAL_MAP if saved.words.get(key) != draft.words.get(key)]
