"""The flatpak service: its parsers, its argv, and its one subprocess door.

The parsers are tested through `CannedFlatpak`, which replaces only `_run`, so
the column splitting, the per-installation loop and the cache are the real
code. The door itself (`_run`, `_probe`, `stream`) is tested by patching
`subprocess` underneath it, which the conftest's net would otherwise refuse.

Mutants planted one at a time, the whole suite run under xdist (161 passing),
the file restored, the failures in this file recorded. A mutant that
fails tests in several files is listed in each. `0 -> n` was a survivor
until the test that now catches it was written.

    flatpak.py: metadata is not cached                                 1
    flatpak.py: short rows are not padded                              0 -> 1
    flatpak.py: stream keeps stdin open                                1
    flatpak.py: system apps sort first                                 2
    flatpak.py: the probe's version is the first word                  1
    flatpak.py: update drops --noninteractive                          1
    flatpak.py: updates ask the user installation only                 2
"""

from __future__ import annotations

import subprocess

from fake_flatpak import LIST_KEY, UPDATES_SYSTEM, CannedFlatpak, fixture, refused

from flatpaks.core.models import SYSTEM, USER, Update
from flatpaks.services import flatpak as flatpak_module
from flatpaks.services.flatpak import (
    FlatpakService,
    installation_flag,
    parse_apps,
    parse_remote_info,
)


def test_apps_are_parsed_user_first_then_by_name():
    apps = parse_apps(fixture("list.tsv"))
    assert [a.key for a in apps] == [
        "user/org.mozilla.firefox",
        "user/com.example.Notes",
        "system/org.gimp.GIMP",
    ]
    firefox = apps[0]
    assert (firefox.name, firefox.version, firefox.origin) == ("Firefox", "120.0", "flathub")


def test_an_empty_version_column_does_not_shift_the_rest():
    notes = parse_apps(fixture("list.tsv"))[1]
    assert notes.version == ""
    assert notes.branch == "stable"
    assert notes.installation == USER


def test_a_row_short_of_columns_reads_the_rest_as_empty():
    # An older flatpak, or a column it has no value for, ends the line early.
    [app] = parse_apps("org.example.Short\tShort\t1.0\n")
    assert (app.app_id, app.name, app.version, app.origin) == ("org.example.Short", "Short", "1.0", "")


def test_the_list_asks_for_apps_and_the_columns_it_reads():
    fake = CannedFlatpak()
    fake.apps()
    assert fake.calls == [
        ["flatpak", "list", "--app",
         "--columns=application,name,version,branch,arch,origin,installation,ref"],
    ]


def test_the_list_is_read_once_per_reading_and_again_after_forgetting():
    from flatpaks.services.lazy import forget_state

    fake = CannedFlatpak()
    fake.apps()
    fake.apps()
    assert len(fake.calls) == 1
    forget_state(fake)
    fake.apps()
    assert len(fake.calls) == 2


def test_metadata_is_asked_of_the_apps_own_installation_and_cached():
    fake = CannedFlatpak()
    gimp = fake.find("system/org.gimp.GIMP")
    text, reason = fake.metadata(gimp)
    fake.metadata(gimp)
    assert reason is None and "filesystems=host;" in text
    asked = [c for c in fake.calls if c[1] == "info"]
    assert asked == [["flatpak", "info", "--system", "--show-metadata", "org.gimp.GIMP"]]


def test_a_failed_list_is_a_reason_not_an_exception():
    fake = CannedFlatpak({LIST_KEY: refused("error: no such installation")})
    apps, reason = fake.apps()
    assert apps == [] and reason == "error: no such installation"


def test_without_flatpak_every_read_says_why():
    fake = CannedFlatpak(available=False)
    assert fake.apps()[1].startswith("flatpak is not installed")
    assert fake.updates()[1].startswith("flatpak is not installed")
    assert fake.calls == []


def test_updates_come_from_both_installations_labelled():
    updates, reason = CannedFlatpak().updates()
    assert reason is None
    assert [(u.app_id, u.installation, u.is_runtime) for u in updates] == [
        ("org.mozilla.firefox", USER, False),
        ("org.freedesktop.Platform", SYSTEM, True),
    ]
    assert updates[0].download_size == "98.1 MB"


def test_one_installation_failing_keeps_the_other():
    updates, reason = CannedFlatpak({UPDATES_SYSTEM: refused("no remotes")}).updates()
    assert [u.installation for u in updates] == [USER]
    assert reason == "system: no remotes"


def test_remote_info_reads_its_fields_including_end_of_life():
    info = parse_remote_info(fixture("remote-info-platform.txt"))
    assert info.version == "23.08.12"
    assert info.download == "35.2 MB"
    assert info.eol.startswith("org.freedesktop.Platform 23.08 is no longer")
    assert info.eol_rebase == "runtime/org.freedesktop.Platform/x86_64/24.08"
    assert "Freedesktop Platform - Runtime platform for applications" not in info.fields


def test_remote_reads_name_the_installation_remote_and_ref():
    fake = CannedFlatpak()
    update = Update(app_id="org.mozilla.firefox", installation=USER, origin="flathub",
                    ref="app/org.mozilla.firefox/x86_64/stable")
    fake.remote_info(update)
    fake.remote_metadata(update)
    assert fake.calls == [
        ["flatpak", "remote-info", "--user", "flathub", "app/org.mozilla.firefox/x86_64/stable"],
        ["flatpak", "remote-info", "--user", "--show-metadata", "flathub",
         "app/org.mozilla.firefox/x86_64/stable"],
    ]


def test_installation_flags():
    assert installation_flag(USER) == "--user"
    assert installation_flag(SYSTEM) == "--system"
    assert installation_flag("extra") == "--installation=extra"


def test_update_argv_is_noninteractive_and_names_the_installation():
    assert FlatpakService.update_argv(SYSTEM, ["runtime/x/y/z"]) == [
        "flatpak", "update", "--system", "-y", "--noninteractive", "runtime/x/y/z",
    ]
    assert FlatpakService.update_argv(USER, []) == ["flatpak", "update", "--user", "-y", "--noninteractive"]


# -- the door ------------------------------------------------------------------


class _Done:
    def __init__(self, returncode=0, stdout="", stderr=""):
        self.returncode, self.stdout, self.stderr = returncode, stdout, stderr


def test_the_probe_reads_the_version(monkeypatch):
    monkeypatch.setattr(flatpak_module.shutil, "which", lambda name: "/usr/bin/flatpak")
    seen = []

    def run(argv, **kwargs):
        seen.append((argv, kwargs))
        return _Done(stdout="Flatpak 1.16.0\n")

    monkeypatch.setattr(flatpak_module.subprocess, "run", run)
    state = FlatpakService().get_state()
    assert state.available and state.version == "1.16.0"
    argv, kwargs = seen[0]
    assert argv == ["flatpak", "--version"]
    assert kwargs["check"] is False and kwargs["capture_output"] is True


def test_no_flatpak_on_the_path_is_named(monkeypatch):
    monkeypatch.setattr(flatpak_module.shutil, "which", lambda name: None)
    state = FlatpakService().get_state()
    assert not state.available and "apt install flatpak" in state.reason


def test_run_turns_failures_into_reasons(monkeypatch):
    service = FlatpakService()

    def timeout(argv, **kwargs):
        raise subprocess.TimeoutExpired(argv, 1)

    monkeypatch.setattr(flatpak_module.subprocess, "run", timeout)
    assert "took longer than" in service._run(["flatpak", "list"], 1).stderr

    monkeypatch.setattr(flatpak_module.subprocess, "run", lambda argv, **kw: _Done(1, "", "boom\n"))
    ran = service._run(["flatpak", "list"], 1)
    assert not ran.ok and ran.stderr == "boom"


def test_stream_merges_stderr_and_closes_stdin(monkeypatch):
    monkeypatch.setattr(flatpak_module.shutil, "which", lambda name: "/usr/bin/flatpak")
    seen = {}

    class Popen:
        def __init__(self, argv, **kwargs):
            seen.update(kwargs, argv=argv)
            self.stdout = iter(["one\n", "two\n"])
            self.returncode = 0

        def wait(self, timeout=None):
            return 0

        def poll(self):
            return 0

    monkeypatch.setattr(flatpak_module.subprocess, "Popen", Popen)
    stream, reason = FlatpakService().stream(["flatpak", "update"])
    assert reason is None
    assert list(stream.lines()) == ["one", "two"]
    assert seen["stderr"] is subprocess.STDOUT and seen["stdin"] is subprocess.DEVNULL
