"""Command-line entry point for rsynctui."""

from __future__ import annotations

import argparse
import sys
from collections.abc import Sequence

from rsynctui import __version__


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="rsynctui",
        description="Space-conservative Textual TUI frontend for rsync",
    )
    parser.add_argument(
        "-V",
        "--version",
        action="version",
        version=f"rsynctui {__version__}",
    )
    parser.add_argument(
        "--tab",
        choices=("profiles", "plan_diff", "monitor", "history", "connections"),
        default="profiles",
        help="Initial tab to open (default: profiles)",
    )
    parser.add_argument(
        "--config-dir",
        default=None,
        help="Override configuration directory (default: ~/.config/ahrymx.rsynctui)",
    )
    parser.add_argument(
        "--theme",
        default=None,
        help="Textual color theme (default: tokyo-night)",
    )
    return parser


def main(argv: Sequence[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)

    from rsynctui.ui.app import RsyncTuiApp

    app = RsyncTuiApp(
        config_dir=args.config_dir,
        initial_tab=args.tab,
        theme=args.theme,
    )
    app.run()
    return 0


if __name__ == "__main__":
    sys.exit(main())
