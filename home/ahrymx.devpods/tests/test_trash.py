"""Trashing a file: `gio` when it is there, the freedesktop home trash when not.

What is defended is restorability. A trashed file with no `.trashinfo` beside
it is a file a file manager cannot put back, so the fallback is tested on the
record it writes as well as on where the file went -- and two files of one name
must not overwrite each other in the trash.

Mutants planted one at a time, the four agent test files run (146 passing --
the only files that import this module), the file restored, the count recorded.

    trash.py: gio is never asked                                     2 (146)
    trash.py: no .trashinfo record                                   1 (146)
    trash.py: a same-name file overwrites                            1 (146)
    trash.py: gio's refusal is reported as done                      1 (146)
    trash.py: Path= is not URL-quoted                           0 -> 1 (146)

**The zero was a name that quotes to itself.** `Containerfile` URL-quotes to
`Containerfile`, so a record written with the bare path matched the assertion
exactly. The test now trashes `my notes.md`, whose space becomes `%20`.
"""

from __future__ import annotations

from pathlib import Path
from urllib.parse import quote

import pytest

from devpods.services import trash as trash_module
from devpods.services.trash import trash


class Completed:
    def __init__(self, returncode: int, stderr: str = "") -> None:
        self.returncode = returncode
        self.stderr = stderr


@pytest.fixture
def data(tmp_path, monkeypatch) -> Path:
    """`$XDG_DATA_HOME` in a tmp dir, and no `gio`: the fallback path."""
    where = tmp_path / "data"
    monkeypatch.setenv("XDG_DATA_HOME", str(where))
    monkeypatch.setattr(trash_module.shutil, "which", lambda name: None)
    return where


def a_file(tmp_path: Path, name: str = "Containerfile", text: str = "FROM x\n") -> Path:
    directory = tmp_path / "drop" / "env-a"
    directory.mkdir(parents=True, exist_ok=True)
    path = directory / name
    path.write_text(text, encoding="utf-8")
    return path


def test_without_gio_the_file_goes_to_the_home_trash(tmp_path, data):
    path = a_file(tmp_path)
    outcome = trash(path)
    assert outcome.ok
    assert not path.exists()
    assert (data / "Trash" / "files" / "Containerfile").read_text(encoding="utf-8") == "FROM x\n"


def test_the_fallback_writes_a_record_a_file_manager_can_restore_from(tmp_path, data):
    # A space in the name, because `Path=` is a URL-quoted path and a name
    # without one quotes to itself -- the assertion could not tell.
    path = a_file(tmp_path, name="my notes.md")
    trash(path)
    record = (data / "Trash" / "info" / "my notes.md.trashinfo").read_text(encoding="utf-8")
    lines = record.splitlines()
    assert lines[0] == "[Trash Info]"
    assert lines[1] == f"Path={quote(str(path.absolute()))}"
    assert "%20" in lines[1]
    assert lines[2].startswith("DeletionDate=")
    assert len(lines[2]) == len("DeletionDate=2026-10-30T12:00:00")


def test_a_second_file_of_the_same_name_does_not_overwrite_the_first(tmp_path, data):
    trash(a_file(tmp_path, text="one\n"))
    trash(a_file(tmp_path, text="two\n"))
    files = data / "Trash" / "files"
    assert (files / "Containerfile").read_text(encoding="utf-8") == "one\n"
    assert (files / "Containerfile.2").read_text(encoding="utf-8") == "two\n"
    assert (data / "Trash" / "info" / "Containerfile.2.trashinfo").is_file()


def test_a_missing_file_is_a_report_not_an_exception(tmp_path, data):
    outcome = trash(tmp_path / "nothing")
    assert not outcome.ok
    assert not (data / "Trash").exists()


def test_with_gio_the_file_is_handed_to_it(tmp_path, monkeypatch):
    calls: list[list[str]] = []
    monkeypatch.setattr(trash_module.shutil, "which", lambda name: "/usr/bin/gio")

    def run(argv, **_):
        calls.append(argv)
        return Completed(0)

    monkeypatch.setattr(trash_module.subprocess, "run", run)
    path = a_file(tmp_path)
    assert trash(path).ok
    assert calls == [["/usr/bin/gio", "trash", str(path)]]


def test_a_gio_that_refuses_is_reported_with_what_it_said(tmp_path, monkeypatch):
    monkeypatch.setattr(trash_module.shutil, "which", lambda name: "/usr/bin/gio")
    monkeypatch.setattr(
        trash_module.subprocess, "run", lambda argv, **_: Completed(1, "no trash here\n")
    )
    outcome = trash(a_file(tmp_path))
    assert not outcome.ok
    assert outcome.detail == "no trash here"
