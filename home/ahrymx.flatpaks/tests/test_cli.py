"""The command line: `--version` and `--help` answer without opening the TUI.

Mutants planted: (filled in after measurement)
"""

from __future__ import annotations

import sys

import pytest

from flatpaks import __version__
from flatpaks.cli import main


def test_version_prints_and_exits(capsys):
    with pytest.raises(SystemExit) as raised:
        main(["--version"])
    assert raised.value.code == 0
    assert capsys.readouterr().out.strip() == f"flatpaks {__version__}"


def test_version_does_not_import_textual(capsys, monkeypatch):
    monkeypatch.delitem(sys.modules, "flatpaks.ui.app", raising=False)
    with pytest.raises(SystemExit):
        main(["--version"])
    assert "flatpaks.ui.app" not in sys.modules


def test_a_crash_is_reported_and_logged(monkeypatch, tmp_path, capsys):
    monkeypatch.setenv("XDG_DATA_HOME", str(tmp_path))

    class Boom:
        def __init__(self, *args, **kwargs):
            raise RuntimeError("the sky fell")

    monkeypatch.setattr("flatpaks.ui.app.FlatpaksApp", Boom)
    assert main([]) != 0
    assert "the sky fell" in (tmp_path / "flatpaks" / "crash.log").read_text()
    assert "Crash report saved to" in capsys.readouterr().err
