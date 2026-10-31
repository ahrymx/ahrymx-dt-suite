"""Layers and grants: which overrides an app runs with, and what they add up to.

The layer order is flatpak's (`flatpak_dir_load_deployed`): system overrides
for a system-installed app only, user overrides for every app.

Mutants planted one at a time, the whole suite run under xdist (161 passing),
the file restored, the failures in this file recorded. A mutant that
fails tests in several files is listed in each. `0 -> n` was a survivor
until the test that now catches it was written.

    context.py: rw written with its suffix                             1
    effective.py: a none policy counts as a grant                      1
    effective.py: a revoke counts as different from an absence (fs)    1
    effective.py: a user app sees system overrides                     1
    effective.py: diff reports nothing removed                         1
    effective.py: env compared without the unset sentinel              0 -> 1
    effective.py: persistent never departs                             1
    effective.py: revoked toggles count as grants                      1
    effective.py: the app override sits under the global one           4
    effective.py: the source is the first layer, not the last          0 -> 1
    effective.py: toggles compared by what the file says               1
    effective.py: x11 never broad                                      1
    permissions.py: home is not broad                                  2
"""

from __future__ import annotations

from fake_flatpak import fixture

from flatpaks.core.context import parse_context
from flatpaks.core.effective import (
    METADATA,
    SYSTEM_APP,
    USER_APP,
    USER_GLOBAL,
    app_layers,
    diff,
    effective,
    grants,
    source_of,
    toggle_source,
)


def _layers(system_install: bool, **texts: str):
    contexts = {
        name: parse_context(texts.get(name, ""))
        for name in ("system_global", "system_app", "user_global", "user_app")
    }
    return app_layers(parse_context(texts.get("metadata", "")), system_install=system_install, **contexts)


def test_a_user_app_never_sees_system_overrides():
    layers = _layers(False, metadata="[Context]\nsockets=x11;\n", system_app="[Context]\nsockets=!x11;\n")
    assert [layer.name for layer in layers] == [METADATA, USER_GLOBAL, USER_APP]
    assert effective(layers).toggles["sockets"]["x11"] is True


def test_a_system_app_gets_system_then_user_overrides():
    layers = _layers(
        True,
        metadata="[Context]\nsockets=x11;\n",
        system_app="[Context]\nsockets=!x11;\n",
        user_app="[Context]\nsockets=x11;\n",
    )
    assert effective(layers).toggles["sockets"]["x11"] is True
    assert toggle_source(layers, "sockets", "x11") == USER_APP
    layers.pop()
    assert effective(layers).toggles["sockets"]["x11"] is False
    assert toggle_source(layers, "sockets", "x11") == SYSTEM_APP


def test_the_source_is_the_last_layer_that_says_anything():
    layers = _layers(
        False,
        user_global="[Environment]\nEDITOR=vi\n",
        user_app="[Environment]\nEDITOR=nano\n",
    )
    assert source_of(layers, lambda c: "EDITOR" in c.environment) == USER_APP
    assert source_of(layers, lambda c: "PAGER" in c.environment) is None


def test_the_app_override_wins_over_the_global_one():
    layers = _layers(False, user_global="[Context]\nshared=!network;\n", user_app="[Context]\nshared=network;\n")
    assert effective(layers).toggles["shared"]["network"] is True


def test_grants_list_only_what_is_on():
    context = parse_context("[Context]\nsockets=wayland;!pulseaudio;\nfilesystems=!home;xdg-music:ro;\n")
    assert [g.id for g in grants(context)] == ["sockets=wayland", "filesystems=xdg-music:ro"]


def test_broad_grants_are_tagged():
    context = parse_context(
        "[Context]\nsockets=session-bus;wayland;\ndevices=all;dri;\nfeatures=devel;\n"
        "filesystems=home:ro;xdg-music;\n\n[Session Bus Policy]\norg.freedesktop.Flatpak=talk\n"
    )
    broad = {g.id for g in grants(context) if g.broad}
    assert broad == {
        "sockets=session-bus",
        "devices=all",
        "features=devel",
        "filesystems=home:ro",
        "session-bus:talk=org.freedesktop.Flatpak",
    }


def test_x11_is_broad_only_without_wayland():
    alone = grants(parse_context("[Context]\nsockets=x11;\n"))
    paired = grants(parse_context("[Context]\nsockets=x11;wayland;\n"))
    assert alone[0].broad and "(no Wayland)" in alone[0].label
    assert not paired[0].broad


def test_a_toggles_group_is_its_form_section():
    assert grants(parse_context("[Context]\nshared=network;\n"))[0].group == "Share"


def test_a_revoked_bus_name_is_not_a_grant():
    context = parse_context("[System Bus Policy]\norg.a.B=none\norg.c.D=talk\n")
    assert [g.id for g in grants(context)] == ["system-bus:talk=org.c.D"]


def test_diff_names_what_an_update_adds_and_removes():
    added, removed = diff(parse_context(fixture("metadata-firefox")), parse_context(fixture("remote-metadata-firefox")))
    assert [g.id for g in added] == ["filesystems=home"]
    assert added[0].broad
    assert [g.id for g in removed] == ["sockets=pcsc"]


def test_departs_compares_what_the_app_gets_not_what_the_file_says():
    from flatpaks.core.context import Context
    from flatpaks.core.effective import departs

    base = parse_context(
        "[Context]\nsockets=x11;\nfilesystems=home;\npersistent=.x;\n"
        "[Environment]\nA=1\n[Session Bus Policy]\norg.a.B=talk\n"
    )
    same = parse_context("[Context]\nsockets=x11;!pcsc;\nfilesystems=home:rw;!/opt;\npersistent=.x;\n"
                         "[Environment]\nA=1\n[Session Bus Policy]\norg.a.B=talk\norg.c.D=none\n")
    for kind, key, name in (("toggle", "sockets", "x11"), ("toggle", "sockets", "pcsc"), ("fs", "", "home"),
                            ("fs", "", "/opt"), ("persistent", "", ".x"), ("env", "", "A"),
                            ("bus", "session", "org.a.B"), ("bus", "session", "org.c.D")):
        assert not departs(base, same, kind, key, name), (kind, name)
    other = parse_context("[Context]\nsockets=!x11;\nfilesystems=home:ro;\npersistent=.y;\n"
                          "[Environment]\nA=\n[Session Bus Policy]\norg.a.B=own\n")
    for kind, key, name in (("toggle", "sockets", "x11"), ("fs", "", "home"), ("persistent", "", ".x"),
                            ("persistent", "", ".y"), ("env", "", "A"), ("bus", "session", "org.a.B")):
        assert departs(base, other, kind, key, name), (kind, name)
    assert departs(Context(), base, "bus", "system", "org.a.B") is False
    # Unsetting a variable the app never set still changes its environment,
    # and so does a new value for one it did.
    assert departs(Context(), parse_context("[Context]\nunset-environment=B;\n"), "env", "", "B")
    assert departs(base, parse_context("[Environment]\nA=2\n"), "env", "", "A")
