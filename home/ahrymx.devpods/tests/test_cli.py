"""The entry point, and the exec handoff that replaces this process.

**The exec is the reason this file exists.** `App.exit(plan)` ends the event
loop and `app.run()` returns only after Textual has put the terminal back --
cooked mode, alternate screen off, mouse reporting off. Exec-ing from inside a
view would hand the container a terminal still in Textual's mode: a shell that
cannot echo, in a screen that cannot scroll. So the TUI's answer comes back as
`app.return_value` and the process is replaced from `cli.main`, at the top of
the stack.

`os.execvp` is replaced by a recorder for the whole suite (`conftest.no_exec`,
autouse), which is also the one place the bash `--dry-run` assertions now live:
`--userns=keep-id`, `/workspace:Z`, `-w /workspace`, `devpod-<env>-<proj>`.
`test_plan.py` pins the argv as data; this file pins that the argv is what gets
exec'd.

The autouse recorder is a safety net before it is a seam. Without it a test that
reached this path would not fail -- it would turn pytest into a `podman run` and
take the rest of the run with it, which looks like a hang rather than an error.

Mutants planted one at a time, the suite run, the file restored, the count
recorded. Baseline: **431 passing, 0 failing** -- the Phase-3 suite less
`test_installer.py`, which no mutant in a Python file can reach. Phase 4 took
the suite to 475 and re-measured only the rows it added, so these are the
Phase-3 numbers: a count is a fact about a suite at a moment.

    cli.py: _crash_log_dir ignores XDG_DATA_HOME                       3 failures
    cli.py: _exec passes plan.argv[1:] as argv                         2
    cli.py: main() execs app.return_value without the None check       2
    cli.py: _exec returns 0 when execvp raises                         1
    cli.py: _report_crash lets its own failure propagate               1
    cli.py: parse_args accepts unknown options again                   1
    cli.py: return_code checked as `!= 0`, so None counts as a crash   1
    cli.py: the failed-exec message loses the shell line               1

`_crash_log_dir ignores XDG_DATA_HOME` catching three is the variable being
read in three situations, not three assertions of one thing. The launcher
`install.sh` generates derives the same path from the same variable, and
`check.sh` is what pins that the two agree: a launcher printing a report from
one directory while the app writes to another is worse than no report.
"""

from __future__ import annotations

import subprocess
import sys
from pathlib import Path

import pytest

from devpods import __version__
from devpods.cli import _crash_log_dir, _exec, _report_crash, main, parse_args
from devpods.core.models import EnvironmentSpec
from devpods.core.plan import run_plan


def a_plan(tmp_path):
    return run_plan(
        "ENV-A",
        "my project",
        tmp_path / "ENV-A" / "workspaces" / "my project",
        EnvironmentSpec(container_user="dev"),
        home=tmp_path / "nohome",
    )


# -- arguments ---------------------------------------------------------------


def test_version_is_the_package_version():
    result = subprocess.run(
        [sys.executable, "-m", "devpods", "--version"],
        capture_output=True, text=True, cwd=Path(__file__).parent.parent,
    )
    assert result.returncode == 0
    assert result.stdout.strip() == f"devpods {__version__}"


def test_help_explains_why_there_are_no_other_flags():
    result = subprocess.run(
        [sys.executable, "-m", "devpods", "--help"],
        capture_output=True, text=True, cwd=Path(__file__).parent.parent,
    )
    assert result.returncode == 0
    assert "DEVPODS_ROOT" in result.stdout
    assert "no other options" in result.stdout


def test_the_old_flags_are_gone_and_rejected():
    # Each of these was a flag on the bash devpods. A silently-accepted
    # `--dry-run` would be the worst outcome: it did something once.
    for flag in ("--dry-run", "--list", "-r"):
        with pytest.raises(SystemExit) as raised:
            parse_args([flag])
        assert raised.value.code == 2


def test_nothing_but_the_two_argparse_gives_us():
    namespace = parse_args([])
    assert vars(namespace) == {}


# -- the exec handoff --------------------------------------------------------


def test_the_plan_is_exec_d_as_the_argv_it_is(tmp_path, no_exec):
    plan = a_plan(tmp_path)
    _exec(plan)
    assert len(no_exec) == 1
    program, argv = no_exec[0][0], no_exec[0][1:]
    # execvp takes the program separately AND as argv[0]: a shell started
    # without its own name in argv[0] reports itself as the empty string.
    assert program == "podman"
    assert argv[0] == "podman"
    assert argv == plan.argv


def test_the_exec_d_argv_is_the_bash_dry_run_shape(tmp_path, no_exec):
    # The assertions the deleted `tests/test_devpods.sh` made, re-pinned at the
    # point where they actually take effect.
    _exec(a_plan(tmp_path))
    argv = no_exec[0][1:]
    assert "--userns=keep-id" in argv
    assert "-w" in argv and argv[argv.index("-w") + 1] == "/workspace"
    assert any(arg.endswith(":/workspace:Z") for arg in argv)
    assert argv[argv.index("--name") + 1] == "devpod-env-a-my_project"
    assert argv[-1] == "devpod-env-a:latest"


def test_an_exec_that_fails_exits_127_and_prints_the_command(tmp_path, monkeypatch, capsys):
    # 127 is what a shell returns for a command it could not execute, and what
    # the bash devpods exited with when podman was missing.
    def refuse(file, argv):
        raise OSError(2, "No such file or directory")

    monkeypatch.setattr("devpods.cli.os.execvp", refuse)
    plan = a_plan(tmp_path)
    assert _exec(plan) == 127
    err = capsys.readouterr().err
    assert "could not run podman" in err
    # The TUI is gone by this point: this line is the only thing left to read.
    assert plan.shell_line in err


# -- main --------------------------------------------------------------------


class _FakeApp:
    """Stands in for DevpodsApp: ran, and left an answer or did not."""

    def __init__(self, return_value=None, return_code=0, raises=None):
        self.return_value = return_value
        self.return_code = return_code
        self._raises = raises
        self.ran = False

    def run(self):
        self.ran = True
        if self._raises is not None:
            raise self._raises


def install_app(monkeypatch, app):
    import devpods.ui.app as app_module

    monkeypatch.setattr(app_module, "DevpodsApp", lambda *a, **k: app)
    return app


def test_quitting_without_launching_is_not_an_error(monkeypatch, no_exec):
    app = install_app(monkeypatch, _FakeApp(return_value=None))
    assert main([]) == 0
    assert app.ran
    assert no_exec == []


def test_a_plan_coming_back_is_exec_d(monkeypatch, tmp_path, no_exec):
    install_app(monkeypatch, _FakeApp(return_value=a_plan(tmp_path)))
    main([])
    assert len(no_exec) == 1
    assert no_exec[0][1] == "podman"


def test_a_return_code_of_none_is_a_clean_exit(monkeypatch, no_exec):
    # Textual leaves `return_code` as None when the app exits normally without
    # one; treating that as abnormal would report a crash on every quit.
    install_app(monkeypatch, _FakeApp(return_value=None, return_code=None))
    assert main([]) == 0


def test_a_non_zero_return_code_is_reported_and_returned(monkeypatch, capsys, tmp_path):
    install_app(monkeypatch, _FakeApp(return_value=None, return_code=3))
    monkeypatch.setenv("XDG_DATA_HOME", str(tmp_path / "data"))
    assert main([]) == 3
    assert "unhandled error" in capsys.readouterr().err


def test_an_exception_while_running_becomes_a_crash_report(monkeypatch, capsys, tmp_path):
    monkeypatch.setenv("XDG_DATA_HOME", str(tmp_path / "data"))
    install_app(monkeypatch, _FakeApp(raises=RuntimeError("boom")))
    assert main([]) == 1
    err = capsys.readouterr().err
    assert "boom" in err
    assert "Crash report saved to" in err
    assert (tmp_path / "data" / "devpods" / "crash.log").is_file()


# -- the crash log -----------------------------------------------------------


def test_the_crash_log_honours_xdg_data_home(monkeypatch, tmp_path):
    # The generated launcher derives the same path. A launcher printing a report
    # from one directory while the app writes to another is worse than none.
    monkeypatch.setenv("XDG_DATA_HOME", str(tmp_path / "xdg"))
    assert _crash_log_dir() == tmp_path / "xdg" / "devpods"


def test_the_crash_log_falls_back_to_local_share(monkeypatch, tmp_path):
    monkeypatch.delenv("XDG_DATA_HOME", raising=False)
    monkeypatch.setattr(Path, "home", classmethod(lambda cls: tmp_path))
    assert _crash_log_dir() == tmp_path / ".local" / "share" / "devpods"


def test_the_crash_log_carries_a_timestamp_and_the_traceback(monkeypatch, tmp_path, capsys):
    monkeypatch.setenv("XDG_DATA_HOME", str(tmp_path / "data"))
    _report_crash("Traceback (most recent call last):\n  ValueError: x\n")
    text = (tmp_path / "data" / "devpods" / "crash.log").read_text(encoding="utf-8")
    assert text.startswith("Timestamp: ")
    assert "ValueError: x" in text


def test_reporting_a_crash_never_becomes_the_crash(monkeypatch, capsys):
    # The directory cannot be created. The report still reaches stderr, which
    # is the part that matters when the TUI has already gone.
    monkeypatch.setenv("XDG_DATA_HOME", "/proc/devpods-cannot-exist")
    _report_crash("Traceback: boom\n")
    assert "boom" in capsys.readouterr().err
