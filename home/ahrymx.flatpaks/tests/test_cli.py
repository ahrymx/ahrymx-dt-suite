"""The command line: `--version` and `--help` answer without opening the TUI.

Mutants planted one at a time, the whole suite run under xdist (175 passing),
the file restored, the failures in this file recorded. A mutant that
fails tests in several files is listed in each. `0 -> n` was a survivor
until the test that now catches it was written.

    cli.py: a crash is not logged                                      1
    cli.py: textual imported at the top                                0 -> 1
"""

from __future__ import annotations

import subprocess
import sys
from pathlib import Path

import pytest

from flatpaks import __version__
from flatpaks.cli import main


def test_version_prints_and_exits(capsys):
    with pytest.raises(SystemExit) as raised:
        main(["--version"])
    assert raised.value.code == 0
    assert capsys.readouterr().out.strip() == f"flatpaks {__version__}"


# Taken at import, before conftest's net replaces both seams.
REAL_RUN, REAL_POPEN = subprocess.run, subprocess.Popen


def test_version_does_not_import_textual(monkeypatch):
    # A fresh interpreter: in this one the suite has imported textual long ago,
    # so a check of sys.modules here could not see an import at the top of cli.
    monkeypatch.setattr(subprocess, "run", REAL_RUN)  # python, not flatpak
    monkeypatch.setattr(subprocess, "Popen", REAL_POPEN)
    probe = (
        "import sys\n"
        "from flatpaks.cli import main\n"
        "try:\n    main(['--version'])\nexcept SystemExit:\n    pass\n"
        "print('textual' in sys.modules)\n"
    )
    ran = subprocess.run([sys.executable, "-c", probe], capture_output=True, text=True,
                         cwd=Path(__file__).parent.parent, check=True)
    assert ran.stdout.splitlines()[-1] == "False"


def test_a_crash_is_reported_and_logged(monkeypatch, tmp_path, capsys):
    monkeypatch.setenv("XDG_DATA_HOME", str(tmp_path))

    class Boom:
        def __init__(self, *args, **kwargs):
            raise RuntimeError("the sky fell")

    monkeypatch.setattr("flatpaks.ui.app.FlatpaksApp", Boom)
    assert main([]) != 0
    assert "the sky fell" in (tmp_path / "flatpaks" / "crash.log").read_text()
    assert "Crash report saved to" in capsys.readouterr().err
