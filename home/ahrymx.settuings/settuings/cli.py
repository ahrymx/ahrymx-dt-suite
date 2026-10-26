"""CLI entry point for settuings."""

from __future__ import annotations

import argparse
import os
import sys
import time
import traceback
from pathlib import Path

from settuings import __version__
from settuings.core.plugin import get_plugin_registry
from settuings.ui.app import SettuiApp
from settuings.ui.navigation import (
    LEGACY_VIEW_IDS,
    SECTION_LABELS,
    SECTION_ORDER,
    domains_in_section,
    navigable_view_ids,
)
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
    # Deliberately not an argparse `choices` list. A plugin adds pages, and
    # which plugins exist is only known after discovery -- which happens long
    # after arguments are parsed. The closed list that used to be here named
    # every page literally, so it was wrong twice: it listed five domain ids
    # that no longer exist, and it could never have listed a user plugin's
    # page. `main` validates against what navigation actually resolves.
    parser.add_argument(
        "--view",
        default="displays",
        metavar="VIEW",
        help="Initial view to display on startup (--list-views for the ids)",
    )
    parser.add_argument(
        "--list-views",
        action="store_true",
        help="List the views --view accepts, plugins included, and exit",
    )
    parser.add_argument(
        "--list-backends",
        action="store_true",
        help="List available window manager backends and exit",
    )
    parser.add_argument(
        "--collapsed",
        "--drawer",
        action="store_true",
        default=None,
        dest="collapsed",
        help="Start with navigation sidebar collapsed into icon drawer",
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


def _print_views() -> None:
    """The menu, as --view ids, grouped the way the left column groups it."""
    for section in SECTION_ORDER:
        domains = domains_in_section(section)
        if not domains:
            continue
        print(f"\n{SECTION_LABELS[section]}")
        for domain in domains:
            print(f"  {domain.id:<16} {domain.subtitle}")
            if len(domain.subcategories) < 2:
                continue
            for subcat in domain.subcategories:
                print(f"    {subcat.id:<14} {subcat.description}")
    print("\nAlso accepted (older names):")
    for old, target in sorted(LEGACY_VIEW_IDS.items()):
        print(f"  {old:<16} -> {target}")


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

    # Plugins register pages, so what --view accepts is not known until they
    # have been found. Discovery imports and does not query the machine, and
    # the registry is a singleton, so the app constructing itself later finds
    # this work already done rather than repeating it.
    get_plugin_registry().discover_plugins()

    if parsed.list_views:
        _print_views()
        return 0

    if parsed.view not in navigable_view_ids():
        sys.stderr.write(
            f"settuings: unknown view {parsed.view!r}\n"
            "Run 'settuings --list-views' for the accepted ids.\n"
        )
        return 2

    try:
        wm_choice = "mock" if parsed.demo else parsed.wm
        app = SettuiApp(
            preferred_wm=wm_choice,
            initial_category=parsed.view,
            sidebar_collapsed=parsed.collapsed,
        )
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
    except Exception:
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
