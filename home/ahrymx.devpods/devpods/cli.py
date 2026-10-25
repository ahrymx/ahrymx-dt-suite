"""Entry point: open the TUI, and exec whatever it decided on.

`devpods` takes no arguments beyond the two argparse gives us. Every flag the
bash tool had -- `--list`, `-r`, `--dry-run`, the `--` passthrough -- is now a
thing you can see and do on a page, which is the whole point of the rewrite;
`--dry-run` in particular is not a mode any more, because the command is always
shown before it is run.

**The exec is here, not in the app.** `App.exit(plan)` ends the event loop, and
`app.run()` returns only after Textual has put the terminal back: cooked mode,
alternate screen off, mouse reporting off. Exec-ing from inside a view would
hand the container a terminal still in Textual's mode -- a shell that cannot
echo, in a screen that cannot scroll. So the TUI's answer comes back as
`app.return_value` and the process is replaced from here, at the top of the
stack, with nothing of Textual left running.
"""

from __future__ import annotations

import argparse
import os
import sys
import time
import traceback
from pathlib import Path

from devpods import __version__
from devpods.core.models import LaunchPlan


def parse_args(args: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        prog="devpods",
        description=(
            "A Textual TUI for the opinionated rootless-podman dev environment: "
            "Containerfiles, mounts, images and statistics, and a shell inside one."
        ),
        epilog=(
            "devpods takes no other options: everything the old shell script had "
            "flags for is a page in the interface. DEVPODS_ROOT still overrides "
            "the configured root."
        ),
    )
    parser.add_argument(
        "--version",
        action="version",
        version=f"devpods {__version__}",
    )
    return parser.parse_args(args)


def _crash_log_dir() -> Path:
    """Where a crash report goes.

    Honours XDG_DATA_HOME, and the generated launcher in install.sh derives the
    same path -- a launcher printing a report from one directory while the app
    writes to another is worse than no report. Deliberately not the installer's
    --app-dir, which can be a system path the user running the app cannot
    write to.
    """
    base = os.environ.get("XDG_DATA_HOME") or str(Path.home() / ".local" / "share")
    return Path(base) / "devpods"


def _report_crash(tb: str) -> None:
    sys.stderr.write(f"\n⚡ devpods encountered an unhandled error:\n{tb}\n")
    try:
        log_dir = _crash_log_dir()
        log_dir.mkdir(parents=True, exist_ok=True)
        crash_file = log_dir / "crash.log"
        crash_file.write_text(
            f"Timestamp: {time.strftime('%Y-%m-%d %H:%M:%S')}\n\n{tb}\n",
            encoding="utf-8",
        )
        sys.stderr.write(f"Crash report saved to: {crash_file}\n")
    except Exception:
        # Reporting the crash must not become the crash.
        pass


def _exec(plan: LaunchPlan) -> int:
    """Replace this process with the plan's command. Returns only on failure.

    `os.execvp` is patched in the suite and the argv asserted there, which is
    where the old `--dry-run` assertions live now.
    """
    try:
        os.execvp(plan.argv[0], plan.argv)
    except OSError as error:
        # 127 is what a shell returns for a command it could not execute, and
        # what the bash devpods exited with when podman was missing. The argv
        # is printed because at this point the TUI is gone and this line is the
        # only thing left to read.
        sys.stderr.write(f"devpods: could not run {plan.argv[0]}: {error}\n")
        sys.stderr.write(f"devpods: {plan.shell_line}\n")
        return 127
    return 127  # unreachable: execvp either replaces the process or raises


def main(args: list[str] | None = None) -> int:
    parse_args(args)

    # Imported here rather than at module scope so `--version` and `--help`
    # cost no Textual import at all.
    from devpods.ui.app import DevpodsApp

    try:
        app = DevpodsApp()
        app.run()
    except Exception:
        _report_crash(traceback.format_exc())
        return 1

    if app.return_code not in (0, None):
        exception = getattr(app, "_exception", None)
        if exception is not None:
            tb = "".join(
                traceback.format_exception(type(exception), exception, exception.__traceback__)
            )
        else:
            tb = f"Textual exited abnormally with return_code {app.return_code}"
        _report_crash(tb)
        return app.return_code or 1

    plan = app.return_value
    if plan is None:
        # Quit without launching anything. Not an error.
        return 0
    return _exec(plan)


if __name__ == "__main__":
    sys.exit(main())
