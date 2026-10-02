"""CLI entry point for settuings."""

from __future__ import annotations

import argparse
import os
import sys
import time
import traceback
from pathlib import Path

from settuings import __version__
from settuings.ui.app import SettuiApp
from settuings.wm.registry import detect_backend, get_backend, list_registered_backends


def parse_args(args: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        prog="settuings",
        description="A Textual TUI for system settings with pluggable window manager backends (Sway, etc.)",
    )
    parser.add_argument(
        "--wm",
        choices=["auto", "sway", "mock"],
        default="auto",
        help="Select window manager backend (default: auto)",
    )
    parser.add_argument(
        "--mock",
        "--demo",
        action="store_true",
        dest="demo",
        help="Run in demo mode using simulated Sway environment",
    )
    parser.add_argument(
        "--view",
        choices=[
            "displays",
            "wm",
            "inputs",
            "audio",
            "network",
            "bluetooth",
            "power",
            "appearance",
            "startup",
            "default_apps",
            "shortcuts",
            "services",
            "system",
            "waybar",
            "hardware",
            "desktop",
            "power_net",
            "workflows",
            "system_ops",
        ],
        default="displays",
        help="Initial view to display on startup",
    )
    parser.add_argument(
        "--list-backends",
        action="store_true",
        help="List available window manager backends and exit",
    )
    parser.add_argument(
        "--version",
        action="version",
        version=f"settuings {__version__}",
    )
    return parser.parse_args(args)


def _crash_log_dir() -> Path:
    """Where a crash report goes.

    Honours XDG_DATA_HOME. The generated launcher in install.sh derives the
    same path, and the two must not drift: a launcher printing a report from
    one directory while the app writes to another is worse than no report.

    Deliberately not the installer's --app-dir: that can be /opt/settuings for
    a system-wide install, which the user running the app cannot write to.
    """
    base = os.environ.get("XDG_DATA_HOME") or str(Path.home() / ".local" / "share")
    return Path(base) / "settuings"


def main(args: list[str] | None = None) -> int:
    parsed = parse_args(args)

    if parsed.list_backends:
        backends = list_registered_backends()
        detected = detect_backend()
        print("Registered Window Manager Backends:")
        for b in backends:
            marker = "*" if b == detected else " "
            try:
                inst = get_backend(b, fallback_to_mock=False)
                avail = "Available / Active" if inst.is_available() else "Not running"
            except Exception:
                avail = "Not running"
            print(f" {marker} {b:<10} - {avail}")
        print(f"\nAuto-detected runtime backend: {detected}")
        return 0

    try:
        wm_choice = "mock" if parsed.demo else parsed.wm
        app = SettuiApp(preferred_wm=wm_choice, initial_category=parsed.view)
        app.run()
        if app.return_code != 0:
            exc = getattr(app, "_exception", None)
            if exc is not None:
                tb = "".join(traceback.format_exception(type(exc), exc, exc.__traceback__))
            else:
                tb = f"Textual exited abnormally with return_code {app.return_code}"
            sys.stderr.write(f"\n⚡ SettUings encountered an unhandled error:\n{tb}\n")
            try:
                log_dir = _crash_log_dir()
                log_dir.mkdir(parents=True, exist_ok=True)
                crash_file = log_dir / "crash.log"
                crash_file.write_text(f"Timestamp: {time.strftime('%Y-%m-%d %H:%M:%S')}\n\n{tb}\n", encoding="utf-8")
                sys.stderr.write(f"Crash report saved to: {crash_file}\n")
            except Exception:
                pass
            return app.return_code or 1
        return 0
    except Exception as e:
        tb = traceback.format_exc()
        sys.stderr.write(f"\n⚡ SettUings encountered an unhandled error:\n{tb}\n")
        try:
            log_dir = _crash_log_dir()
            log_dir.mkdir(parents=True, exist_ok=True)
            crash_file = log_dir / "crash.log"
            crash_file.write_text(f"Timestamp: {time.strftime('%Y-%m-%d %H:%M:%S')}\n\n{tb}\n", encoding="utf-8")
            sys.stderr.write(f"Crash report saved to: {crash_file}\n")
        except Exception:
            pass
        return 1


if __name__ == "__main__":
    sys.exit(main())
