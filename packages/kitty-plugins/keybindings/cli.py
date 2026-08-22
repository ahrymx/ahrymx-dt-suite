"""
Command Line Interface (CLI) for Kitty Keybindings Manager.
Provides commands for listing, searching, validating, modifying, exporting, and managing presets.
"""

import argparse
import sys
from pathlib import Path
from typing import List, Optional

from .conflicts import ConflictDetector, ConflictSeverity
from .exporter import export_html, export_json, export_markdown, export_text_table
from .parser import (
    ConfigParser,
    ConfigWriter,
    find_kitty_config_file,
    matches_binding,
    normalize_key,
)
from .presets import PresetManager
from .tui import KeybindingsTUI


def build_parser() -> argparse.ArgumentParser:
    """Builds the CLI argument parser."""
    parser = argparse.ArgumentParser(
        prog="kitty-keybindings",
        description="🐱 Advanced Keybindings Manager and Navigator for Kitty Terminal",
    )
    parser.add_argument(
        "-c", "--config", type=Path, help="Path to kitty.conf file (default: auto-detected)"
    )

    subparsers = parser.add_subparsers(dest="command", help="Available subcommands")

    # Subcommand: tui (default if no subcommand given)
    subparsers.add_parser("tui", help="Launch interactive Terminal User Interface (TUI)")

    # Subcommand: list
    p_list = subparsers.add_parser("list", help="List active keybindings")
    p_list.add_argument(
        "-c", "--custom-only", action="store_true", help="Show only custom/overridden bindings"
    )
    p_list.add_argument("--category", type=str, help="Filter by category name")
    p_list.add_argument("--json", action="store_true", help="Output in JSON format")

    # Subcommand: search
    p_search = subparsers.add_parser("search", help="Search keybindings by shortcut, action, or description")
    p_search.add_argument("query", type=str, help="Search term (e.g. 'ctrl+shift', 'split', 'tab')")
    p_search.add_argument("--json", action="store_true", help="Output in JSON format")

    # Subcommand: check
    p_check = subparsers.add_parser("check", help="Detect duplicate bindings, shadowed chords, and conflicts")
    p_check.add_argument("--json", action="store_true", help="Output in JSON format")

    # Subcommand: add
    p_add = subparsers.add_parser("add", help="Add or update a keybinding in kitty.conf")
    p_add.add_argument("key", type=str, help="Key combination (e.g. 'ctrl+shift+n' or 'ctrl+b>c')")
    p_add.add_argument("action", type=str, help="Kitty action command (e.g. 'new_window_with_cwd')")
    p_add.add_argument("-m", "--mode", type=str, default=None, help="Optional modal keyboard mode")
    p_add.add_argument("-d", "--description", type=str, default=None, help="Optional description comment")

    # Subcommand: remove
    p_rm = subparsers.add_parser("remove", help="Remove or unbind a keybinding")
    p_rm.add_argument("key", type=str, help="Key combination to unbind")
    p_rm.add_argument("-m", "--mode", type=str, default=None, help="Optional modal keyboard mode")
    p_rm.add_argument(
        "--disable-only", action="store_true", help="Map key to no_op instead of removing"
    )

    # Subcommand: export
    p_exp = subparsers.add_parser("export", help="Export keybindings cheatsheet")
    p_exp.add_argument(
        "-f",
        "--format",
        choices=["markdown", "html", "json", "text"],
        default="markdown",
        help="Export format (default: markdown)",
    )
    p_exp.add_argument("-o", "--output", type=Path, help="Output destination file")

    # Subcommand: presets
    p_pres = subparsers.add_parser("presets", help="Manage keybinding preset configurations")
    p_pres_sub = p_pres.add_subparsers(dest="preset_action", help="Preset actions")
    p_pres_sub.add_parser("list", help="List all available presets")
    
    p_pres_apply = p_pres_sub.add_parser("apply", help="Apply a preset to kitty configuration")
    p_pres_apply.add_argument("preset_id", type=str, help="Preset identifier (e.g. tmux, vim_nav, i3_sway, macos, default)")

    p_pres_save = p_pres_sub.add_parser("save", help="Save current custom bindings as a new preset")
    p_pres_save.add_argument("preset_id", type=str, help="Preset identifier")
    p_pres_save.add_argument("--name", type=str, required=True, help="Display name for preset")
    p_pres_save.add_argument("--description", type=str, default="", help="Description")

    return parser


def main(argv: Optional[List[str]] = None) -> int:
    """CLI entry point."""
    parser = build_parser()
    args = parser.parse_args(argv)

    # Default to TUI if no subcommand is passed and stdin is a tty
    if not args.command:
        if sys.stdin.isatty():
            tui = KeybindingsTUI(args.config)
            tui.run()
            return 0
        else:
            args.command = "list"

    cfg_parser = ConfigParser(args.config)
    cfg_writer = ConfigWriter(args.config)
    cfg_dir = args.config.parent if args.config else None
    preset_mgr = PresetManager(cfg_dir)

    if args.command == "tui":
        tui = KeybindingsTUI(args.config)
        tui.run()
        return 0

    elif args.command == "list":
        bindings = cfg_parser.load_all_bindings()
        if args.custom_only:
            bindings = [b for b in bindings if b.is_custom]
        if args.category:
            bindings = [b for b in bindings if b.category.lower() == args.category.lower()]

        if args.json:
            print(export_json(bindings))
        else:
            print(export_text_table(bindings))
        return 0

    elif args.command == "search":
        bindings = cfg_parser.load_all_bindings()
        results = [b for b in bindings if matches_binding(args.query, b)]

        if args.json:
            print(export_json(results))
        else:
            if not results:
                print(f"No keybindings matched '{args.query}'")
            else:
                print(f"Found {len(results)} matches for '{args.query}':\n")
                print(export_text_table(results))
        return 0

    elif args.command == "check":
        bindings = cfg_parser.load_all_bindings()
        detector = ConflictDetector(bindings)
        conflicts = detector.analyze()

        if args.json:
            print(export_json(bindings, conflicts))
        else:
            if not conflicts:
                print("✨ All keybindings are healthy! No conflicts or shadowing detected.")
                return 0

            print(f"⚠️  Found {len(conflicts)} potential conflict(s):\n")
            for c in conflicts:
                badge = "🔴 ERROR" if c.severity == ConflictSeverity.ERROR else "🟡 WARN "
                print(f"  [{badge}] Key '{c.key}': {c.message}")
                for b in c.bindings:
                    src = f"{b.file_path}:{b.line_number}" if b.file_path else "defaults"
                    print(f"       -> {b.action:<25} ({src})")
                print()
        return 0

    elif args.command == "add":
        norm_key = normalize_key(args.key)
        cfg_writer.add_or_update_binding(
            norm_key, args.action, mode=args.mode, description=args.description
        )
        mode_str = f" in mode '{args.mode}'" if args.mode else ""
        print(f"✅ Successfully mapped '{norm_key}' to '{args.action}'{mode_str} in {cfg_writer.target_file}")
        return 0

    elif args.command == "remove":
        norm_key = normalize_key(args.key)
        if args.disable_only:
            cfg_writer.disable_binding(norm_key, mode=args.mode)
            print(f"🚫 Disabled '{norm_key}' (mapped to no_op) in {cfg_writer.target_file}")
        else:
            cfg_writer.remove_binding(norm_key, mode=args.mode, comment_out=True)
            print(f"🗑️ Removed/unbound '{norm_key}' in {cfg_writer.target_file}")
        return 0

    elif args.command == "export":
        bindings = cfg_parser.load_all_bindings()
        conflicts = ConflictDetector(bindings).analyze()

        if args.format == "markdown":
            output = export_markdown(bindings, conflicts)
        elif args.format == "html":
            output = export_html(bindings, conflicts)
        elif args.format == "json":
            output = export_json(bindings, conflicts)
        else:
            output = export_text_table(bindings)

        if args.output:
            args.output.parent.mkdir(parents=True, exist_ok=True)
            args.output.write_text(output, encoding="utf-8")
            print(f"📄 Cheatsheet exported to: {args.output.resolve()}")
        else:
            print(output)
        return 0

    elif args.command == "presets":
        if args.preset_action == "list" or not args.preset_action:
            presets = preset_mgr.list_presets()
            print("Available Keybinding Presets:\n")
            for p in presets:
                print(f"  • {p.id:<14} : {p.name} - {p.description}")
            print("\nApply a preset with: kitty-keybindings presets apply <preset_id>")
            return 0

        elif args.preset_action == "apply":
            success = preset_mgr.apply_preset(args.preset_id, cfg_writer.target_file)
            if success:
                print(f"✨ Successfully applied preset '{args.preset_id}' to {cfg_writer.target_file}")
                return 0
            else:
                print(f"❌ Preset '{args.preset_id}' not found.")
                return 1

        elif args.preset_action == "save":
            out_path = preset_mgr.export_current_as_preset(
                preset_id=args.preset_id,
                name=args.name,
                description=args.description,
                source_file=cfg_parser.config_file,
            )
            print(f"💾 Saved current custom keybindings as preset to: {out_path}")
            return 0

    return 0


if __name__ == "__main__":
    sys.exit(main())
