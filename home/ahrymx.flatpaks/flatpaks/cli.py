"""Entry point: open the TUI.

Shaped after `home/ahrymx.devpods/devpods/cli.py`, without its exec: flatpaks
hands nothing back to the shell when it quits, so the TUI's return value is not
read.
"""

from __future__ import annotations

import argparse
import os
import sys
import time
import traceback
from pathlib import Path

from flatpaks import __version__


def parse_args(args: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        prog="flatpaks",
        description=(
            "A Textual TUI for Flatpak: per-app and global permission overrides, "
            "pending upgrades and what they change, and who holds which permission."
        ),
        epilog="flatpaks writes user overrides only; system overrides are shown, never written.",
    )
    parser.add_argument("--version", action="version", version=f"flatpaks {__version__}")
    return parser.parse_args(args)


def _crash_log_dir() -> Path:
    """Where a crash report goes. The launcher in install.sh derives the same path."""
    base = os.environ.get("XDG_DATA_HOME") or str(Path.home() / ".local" / "share")
    return Path(base) / "flatpaks"


def _report_crash(tb: str) -> None:
    sys.stderr.write(f"\n⚡ flatpaks encountered an unhandled error:\n{tb}\n")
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


def main(args: list[str] | None = None) -> int:
    parse_args(args)

    # Imported here so `--version` and `--help` cost no Textual import.
    from flatpaks.ui.app import FlatpaksApp

    try:
        app = FlatpaksApp()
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
    return 0


if __name__ == "__main__":
    sys.exit(main())
