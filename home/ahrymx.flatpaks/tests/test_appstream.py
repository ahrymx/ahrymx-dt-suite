"""Release notes from a remote's AppStream catalogue.

The catalogue in `fixtures/appstream.xml` is hand-written, not captured; see
fixtures/README.md.

Mutants planted one at a time, the whole suite run under xdist (175 passing),
the file restored, the failures in this file recorded. A mutant that
fails tests in several files is listed in each. `0 -> n` was a survivor
until the test that now catches it was written.

    appstream.py: no cap on releases                                   1
    appstream.py: notes run past the installed version                 1
    appstream.py: the installation does not pick the base              1
"""

from __future__ import annotations

import gzip

from fake_flatpak import FIXTURES

from flatpaks.core.models import SYSTEM, USER, Update
from flatpaks.services.appstream import AppStreamReader, read_releases

FIREFOX = Update(app_id="org.mozilla.firefox", installation=USER, origin="flathub", arch="x86_64")


def _install(base, *, compressed=True):
    active = base / "appstream" / "flathub" / "x86_64" / "active"
    active.mkdir(parents=True)
    data = (FIXTURES / "appstream.xml").read_bytes()
    if compressed:
        (active / "appstream.xml.gz").write_bytes(gzip.compress(data))
    else:
        (active / "appstream.xml").write_bytes(data)


def test_releases_are_read_newest_first_with_their_notes():
    releases = read_releases(FIXTURES / "appstream.xml", "org.mozilla.firefox")
    assert [r.version for r in releases] == ["121.0", "120.0.1", "120.0", "119.0"]
    assert releases[0].date == "2023-12-19"
    assert releases[0].notes == "Firefox 121 brings new features.\n- Wayland by default\n- Faster startup"


def test_an_older_desktop_suffixed_id_is_matched():
    releases = read_releases(FIXTURES / "appstream.xml", "org.gimp.GIMP")
    assert [r.version for r in releases] == ["2.10.38"]
    assert releases[0].date == "2024-05-02"


def test_the_reader_stops_at_the_installed_version(tmp_path):
    _install(tmp_path)
    reader = AppStreamReader(user_base=tmp_path, system_base=tmp_path / "none")
    assert [r.version for r in reader.releases(FIREFOX, "120.0")] == ["121.0", "120.0.1"]


def test_at_most_three_releases_are_shown(tmp_path):
    _install(tmp_path, compressed=False)
    reader = AppStreamReader(user_base=tmp_path, system_base=tmp_path / "none")
    assert len(reader.releases(FIREFOX)) == 3


def test_the_installation_picks_the_base(tmp_path):
    _install(tmp_path / "system")
    reader = AppStreamReader(user_base=tmp_path / "user", system_base=tmp_path / "system")
    assert reader.releases(FIREFOX) == []
    assert reader.releases(FIREFOX.model_copy(update={"installation": SYSTEM}))


def test_no_catalogue_or_a_broken_one_is_no_notes(tmp_path):
    reader = AppStreamReader(user_base=tmp_path, system_base=tmp_path)
    assert reader.releases(FIREFOX) == []
    active = tmp_path / "appstream" / "flathub" / "x86_64" / "active"
    active.mkdir(parents=True)
    (active / "appstream.xml.gz").write_bytes(b"not gzip")
    assert reader.releases(FIREFOX) == []
