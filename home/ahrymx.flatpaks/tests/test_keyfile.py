"""The key file editor: what it keeps, what it changes, and its escapes.

The property that matters most is the first test: a file read and dumped with
no edit comes back byte for byte. Everything this tool writes goes through
this module, and an override file is the user's -- a comment they left in it,
or a group flatpak added after this was written, must survive a Save.

Mutants planted one at a time, the whole suite run under xdist (161 passing),
the file restored, the failures in this file recorded. A mutant that
fails tests in several files is listed in each. `0 -> n` was a survivor
until the test that now catches it was written.

    keyfile.py: a list item's escaped ; splits it                      1
    keyfile.py: a new key goes first in its group                      1
    keyfile.py: a repeated key is not collapsed on write               1
    keyfile.py: an emptied group stays                                 1
    keyfile.py: empty list items are kept                              0 -> 1
    keyfile.py: the trailing newline is always added                   2
"""

from __future__ import annotations

from fake_flatpak import fixture

from flatpaks.core.keyfile import KeyFile, join_list, split_list, unescape

ODD = """# written by hand
[Context]
sockets=x11;wayland;
# keep this
filesystems=home:ro;

[Some Future Group]
Key With Spaces = value;with;semicolons
"""


def test_an_unedited_file_dumps_byte_for_byte():
    for text in (ODD, fixture("metadata-firefox"), "[Context]\nshared=network;", ""):
        assert KeyFile(text).dump() == text


def test_a_changed_key_keeps_its_line_and_everything_around_it():
    keyfile = KeyFile(ODD)
    keyfile.set_list("Context", "sockets", ["wayland"])
    assert keyfile.dump() == ODD.replace("sockets=x11;wayland;", "sockets=wayland;")


def test_a_new_key_goes_after_the_groups_last_key_not_after_its_blank_line():
    keyfile = KeyFile(ODD)
    keyfile.set_list("Context", "devices", ["dri"])
    assert "filesystems=home:ro;\ndevices=dri;\n\n[Some Future Group]" in keyfile.dump()


def test_a_new_group_is_separated_by_one_blank_line():
    keyfile = KeyFile("[Context]\nshared=network;\n")
    keyfile.set("Environment", "FOO", "bar")
    assert keyfile.dump() == "[Context]\nshared=network;\n\n[Environment]\nFOO=bar\n"


def test_a_new_file_starts_with_its_group():
    keyfile = KeyFile("")
    keyfile.set_list("Context", "sockets", ["!x11"])
    assert keyfile.dump() == "[Context]\nsockets=!x11;\n"


def test_removing_the_last_key_of_a_group_removes_the_group_and_its_gap():
    keyfile = KeyFile("[Context]\nshared=network;\n\n[Environment]\nFOO=bar\n")
    keyfile.remove("Environment", "FOO")
    assert keyfile.dump() == "[Context]\nshared=network;\n"


def test_a_group_holding_a_comment_is_kept_when_its_keys_go():
    keyfile = KeyFile("[Context]\n# mine\nsockets=x11;\n")
    keyfile.remove("Context", "sockets")
    assert keyfile.dump() == "[Context]\n# mine\n"
    assert keyfile.is_empty()


def test_keys_are_case_sensitive_and_spaces_round_the_equals_are_read():
    keyfile = KeyFile(ODD)
    assert keyfile.get("Some Future Group", "Key With Spaces") == "value;with;semicolons"
    assert keyfile.get("context", "sockets") is None


def test_a_repeated_key_reads_the_last_and_a_set_leaves_one():
    keyfile = KeyFile("[Context]\nsockets=x11;\nsockets=wayland;\n")
    assert keyfile.get_list("Context", "sockets") == ["wayland"]
    keyfile.set_list("Context", "sockets", ["pulseaudio"])
    assert keyfile.dump() == "[Context]\nsockets=pulseaudio;\n"


def test_list_escapes_round_trip():
    items = ["a;b", " leading", "back\\slash", "plain"]
    raw = join_list(items)
    assert raw == "a\\;b;\\sleading;back\\\\slash;plain;"
    assert split_list(raw) == items


def test_a_list_without_its_trailing_separator_still_reads():
    assert split_list("x11;wayland") == ["x11", "wayland"]


def test_empty_list_items_are_not_items():
    # `sockets=x11;;wayland;` is two sockets, not three: an empty one would
    # reach the form as a row called "".
    assert split_list("x11;;wayland;") == ["x11", "wayland"]
    assert split_list(";") == []


def test_single_values_unescape():
    assert unescape("a\\nb\\tc\\sd") == "a\nb\tc d"


def test_a_missing_trailing_newline_is_kept_missing():
    keyfile = KeyFile("[Context]\nshared=network;")
    keyfile.set_list("Context", "shared", ["ipc"])
    assert keyfile.dump() == "[Context]\nshared=ipc;"
