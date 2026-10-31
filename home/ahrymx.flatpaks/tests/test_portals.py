"""Portal answers: the permission store's words, read and written.

The vocabulary is xdg-desktop-portal's (`xdp-permissions.c`, `location.c`,
`gamemode.c`); `fixtures/permission-show-firefox.tsv` is hand-written, not
captured; see fixtures/README.md.

Mutants planted one at a time, the whole suite run under xdist (175 passing),
the file restored, the failures in this file recorded. A mutant that
fails tests in several files is listed in each. `0 -> n` was a survivor
until the test that now catches it was written.

    flatpak.py: failures dropped                                       1
    flatpak.py: read failure ignored                                   1
    flatpak.py: remove→set                                             1
    portals.py: changes all keys                                       1
    portals.py: gamemode any no                                        1
    portals.py: kept→default                                           1
    portals.py: location NONE                                          1
    portals.py: other app kept                                         1
    portals.py: unknown portal kept                                    1
"""

from __future__ import annotations

from fake_flatpak import CannedFlatpak, fixture, refused

from flatpaks.core.models import USER, InstalledApp
from flatpaks.core.portals import KEPT, NOT_SET, PORTAL_MAP, parse_permissions, portal_changes
from flatpaks.services.flatpak import FlatpakService

FIREFOX = InstalledApp(app_id="org.mozilla.firefox", installation=USER)


def test_the_store_is_read_for_this_app_only():
    state = parse_permissions(fixture("permission-show-firefox.tsv"), "org.mozilla.firefox")
    assert state.words == {
        "background": "deny",
        "notification": "allow",
        "camera": KEPT,
        "location": "allow",
        "screenshot": NOT_SET,
        "realtime": NOT_SET,
        "gamemode": NOT_SET,
    }
    assert state.raw["camera"] == "maybe"
    assert "screenshot" not in state.raw


def test_location_and_gamemode_have_their_own_words():
    location, gamemode = PORTAL_MAP["location"], PORTAL_MAP["gamemode"]
    assert location.choice_of(["NONE", "0"]) == "deny"
    assert location.choice_of(["CITY", "1698000000"]) == "allow"
    assert gamemode.choice_of(["yes"]) == "allow"
    assert gamemode.choice_of(["ask", "no"]) == "deny"
    assert PORTAL_MAP["camera"].choice_of(["ask"]) == "ask"
    assert PORTAL_MAP["camera"].choice_of([]) == NOT_SET


def test_short_or_foreign_lines_are_skipped():
    text = "notifications\tnotification\n" "devices\tspeakers\torg.mozilla.firefox\tyes\t0x00\n"
    assert set(parse_permissions(text, "org.mozilla.firefox").words.values()) == {NOT_SET}


def test_changes_are_the_keys_whose_word_moved():
    saved = parse_permissions(fixture("permission-show-firefox.tsv"), "org.mozilla.firefox")
    draft = saved.copy()
    draft.words["realtime"] = "deny"
    draft.words["background"] = NOT_SET
    assert portal_changes(saved, draft) == ["background", "realtime"]
    assert saved.words["realtime"] == NOT_SET


def test_argv_sets_with_the_portals_own_words_or_removes():
    argv = FlatpakService.portal_argv
    assert argv("a.b.C", PORTAL_MAP["location"], "allow") == [
        "flatpak", "permission-set", "location", "location", "a.b.C", "EXACT", "0",
    ]
    assert argv("a.b.C", PORTAL_MAP["notification"], "ask") == [
        "flatpak", "permission-set", "notifications", "notification", "a.b.C", "ask",
    ]
    assert argv("a.b.C", PORTAL_MAP["camera"], NOT_SET) == [
        "flatpak", "permission-remove", "devices", "camera", "a.b.C",
    ]


def test_the_read_asks_the_store_and_a_failure_is_a_reason():
    fake = CannedFlatpak()
    state, reason = fake.portals(FIREFOX)
    assert reason is None and state.words["notification"] == "allow"
    assert fake.calls == [["flatpak", "permission-show", "org.mozilla.firefox"]]
    _, reason = CannedFlatpak({"permission-show org.mozilla.firefox": refused("no bus")}).portals(FIREFOX)
    assert reason == "no bus"
    _, reason = CannedFlatpak(available=False).portals(FIREFOX)
    assert reason.startswith("flatpak is not installed")


def test_set_portals_reports_each_failure_by_name():
    fake = CannedFlatpak({"permission-set realtime": refused("denied")})
    assert fake.set_portals("a.b.C", {"realtime": "deny", "gamemode": "allow"}) == [
        "Run with realtime priority: denied"
    ]
    assert [c[2] for c in fake.calls] == ["realtime", "gamemode"]
