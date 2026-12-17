#!/usr/bin/env python3
"""
Kitty Keybindings Manager Kitten.
Entry point for Kitty kitten plugin execution as well as standalone CLI/TUI.
"""

import sys
from pathlib import Path
from typing import Any, List, Optional

# Ensure package is in sys.path when invoked directly.
#
# Not __file__: kitty runs a custom kitten by compiling its source and exec'ing
# it in a fresh dict holding only __name__, so __file__ is undefined there and
# the kitten died on Ctrl+Shift+K with "name '__file__' is not defined". The
# path kitty compiled it under is on the code object either way.
PLUGIN_DIR = Path(sys._getframe().f_code.co_filename).resolve().parent
if str(PLUGIN_DIR) not in sys.path:
    sys.path.insert(0, str(PLUGIN_DIR))

from keybindings.cli import main as cli_main
from keybindings.tui import KeybindingsTUI


def main(args: List[str]) -> Optional[str]:
    """
    Main entry point when launched as a Kitty Kitten (or direct python invocation).
    This function runs in the kitten process overlay.
    """
    # If invoked with subcommands (e.g. ['kitten', 'list']), pass to CLI
    cli_args = args[1:] if len(args) > 1 and args[0].endswith("keybindings.py") else args[1:]

    if cli_args and cli_args[0] not in ["tui"]:
        ret = cli_main(cli_args)
        return "done" if ret == 0 else "error"

    # Otherwise launch full interactive Curses TUI
    try:
        tui = KeybindingsTUI()
        tui.run()
        return "reload_config"
    except Exception as e:
        print(f"Error launching Keybindings TUI: {e}", file=sys.stderr)
        return None


def handle_result(args: List[str], answer: Optional[str], target_window_id: int, boss: Any) -> None:
    """
    Kitten result handler that runs inside Kitty's main process.
    Allows live reloading config in memory after changes.
    """
    if not answer or not boss:
        return

    if answer == "reload_config":
        try:
            # Reload Kitty's configuration live in the running instance
            if hasattr(boss, "load_config_file"):
                boss.load_config_file()
            elif hasattr(boss, "load_config_file_from_path"):
                boss.load_config_file_from_path()
        except Exception:
            pass


if __name__ == "__main__":
    sys.exit(cli_main(sys.argv[1:]))
