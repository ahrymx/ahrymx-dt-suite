"""Contexts: reading a file's permissions, writing them back, and the merge.

The merge rules are flatpak's own, read from `common/flatpak-context.c`; the
tests name the function each one comes from.

Mutants planted one at a time, the whole suite run under xdist (161 passing),
the file restored, the failures in this file recorded. A mutant that
fails tests in several files is listed in each. `0 -> n` was a survivor
until the test that now catches it was written.

    context.py: !host:reset read as a plain revoke                     2
    context.py: :create read as unknown                                1
    context.py: merge ignores host:reset                               1
    context.py: persistent paths replace instead of accumulating       1
    context.py: rw written with its suffix                             1
    context.py: unchanged lists are rewritten                          1
    context.py: unset variables skip unset-environment                 1
    keyfile.py: a new key goes first in its group                      2
"""

from __future__ import annotations

from fake_flatpak import fixture

from flatpaks.core.context import (
    Context,
    merge,
    parse_context,
    parse_filesystem,
    read_context,
    write_context,
)
from flatpaks.core.keyfile import KeyFile


def test_the_fixture_metadata_reads_into_every_part():
    context = parse_context(fixture("metadata-firefox"))
    assert context.toggles["sockets"] == {
        "x11": True, "wayland": True, "pulseaudio": True, "pcsc": True, "cups": True,
    }
    assert context.toggles["devices"] == {"all": True}
    assert context.filesystems == {"xdg-download": "rw", "/run/.heim_org.h5l.kcm-socket": "rw"}
    assert context.persistent == [".mozilla"]
    assert context.session_bus == {"org.freedesktop.FileManager1": "talk", "org.a11y.Bus": "talk"}
    assert context.system_bus == {"org.freedesktop.NetworkManager": "talk"}


def test_a_negated_name_is_a_revocation():
    context = parse_context("[Context]\nsockets=!x11;wayland;\n")
    assert context.toggles["sockets"] == {"x11": False, "wayland": True}


def test_filesystem_modes():
    assert parse_filesystem("home") == ("home", "rw")
    assert parse_filesystem("home:rw") == ("home", "rw")
    assert parse_filesystem("xdg-music:ro") == ("xdg-music", "ro")
    assert parse_filesystem("~/Games:create") == ("~/Games", "create")
    assert parse_filesystem("!host") == ("host", "none")
    assert parse_filesystem("!host:reset") == ("host-reset", "none")
    assert parse_filesystem("home:bogus") is None


def test_environment_reads_values_and_both_spellings_of_unset():
    context = parse_context(
        "[Context]\nunset-environment=GONE;\n\n[Environment]\nFOO=bar\nEMPTY=\n"
    )
    assert context.environment == {"FOO": "bar", "EMPTY": None, "GONE": None}


def test_what_the_model_cannot_read_is_kept_and_written_back():
    text = "[Context]\nsockets=if:x11:!has-wayland;wayland;\nfilesystems=home:bogus;xdg-music;\n"
    context = parse_context(text)
    assert context.extra == {"sockets": ["if:x11:!has-wayland"], "filesystems": ["home:bogus"]}
    context.toggles["sockets"]["pulseaudio"] = True
    context.filesystems["xdg-videos"] = "ro"
    written = write_context(KeyFile(text), context).dump()
    assert "sockets=wayland;pulseaudio;if:x11:!has-wayland;" in written
    assert "filesystems=xdg-music;xdg-videos:ro;home:bogus;" in written


def test_writing_an_unchanged_context_changes_nothing_even_where_the_spelling_differs():
    text = "[Context]\nfilesystems=home:rw;\nsockets=x11;\n"
    assert write_context(KeyFile(text), read_context(KeyFile(text))).dump() == text


def test_write_touches_only_the_keys_that_changed():
    text = fixture("metadata-firefox")
    context = parse_context(text)
    context.toggles["sockets"]["x11"] = False
    written = write_context(KeyFile(text), context).dump()
    assert written == text.replace("sockets=x11;", "sockets=!x11;")


def test_emptying_a_list_removes_its_key():
    text = "[Context]\nsockets=x11;\nshared=network;\n"
    context = parse_context(text)
    context.toggles["sockets"] = {}
    assert write_context(KeyFile(text), context).dump() == "[Context]\nshared=network;\n"


def test_unset_variables_are_written_in_both_places():
    context = Context()
    context.environment = {"FOO": "bar", "GONE": None}
    written = write_context(KeyFile(""), context).dump()
    assert "[Environment]\nFOO=bar\nGONE=\n" in written
    assert "unset-environment=GONE;" in written


def test_bus_policies_are_written_per_name():
    text = "[Session Bus Policy]\norg.a.B=talk\norg.c.D=own\n"
    context = parse_context(text)
    context.session_bus.pop("org.c.D")
    context.session_bus["org.e.F"] = "see"
    assert write_context(KeyFile(text), context).dump() == (
        "[Session Bus Policy]\norg.a.B=talk\norg.e.F=see\n"
    )


def test_merge_a_later_layer_replaces_an_earlier_ones_word():
    """`flatpak_permissions_merge`: the override's `!x11` wins over the metadata."""
    base = parse_context("[Context]\nsockets=x11;wayland;\n")
    over = parse_context("[Context]\nsockets=!x11;pulseaudio;\n")
    assert merge([base, over]).toggles["sockets"] == {
        "x11": False, "wayland": True, "pulseaudio": True,
    }


def test_merge_host_reset_drops_every_filesystem_below_it():
    """`flatpak_context_merge`: host-reset clears the parent's filesystems first."""
    base = parse_context("[Context]\nfilesystems=home;xdg-music;\n")
    over = parse_context("[Context]\nfilesystems=!host:reset;xdg-videos;\n")
    assert merge([base, over]).filesystems == {"host-reset": "none", "xdg-videos": "rw"}


def test_merge_persistent_accumulates_and_environment_replaces():
    base = parse_context("[Context]\npersistent=.a;\n\n[Environment]\nX=1\n")
    over = parse_context("[Context]\npersistent=.b;.a;\n\n[Environment]\nX=2\n")
    merged = merge([base, over])
    assert merged.persistent == [".a", ".b"]
    assert merged.environment == {"X": "2"}


def test_copy_is_deep():
    context = parse_context(fixture("metadata-firefox"))
    other = context.copy()
    other.toggles["sockets"]["x11"] = False
    other.persistent.append(".x")
    assert context.toggles["sockets"]["x11"] is True
    assert context.persistent == [".mozilla"]
