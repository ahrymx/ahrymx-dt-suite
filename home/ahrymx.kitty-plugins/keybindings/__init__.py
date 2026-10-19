"""
Kitty Keybindings Manager Plugin.
A comprehensive manager, interactive TUI navigator, conflict detector,
and cheatsheet exporter for Kitty terminal keybindings.
"""

from .actions import ACTION_CATALOG, get_action_info
from .conflicts import Conflict, ConflictDetector, ConflictSeverity, ConflictType
from .exporter import export_html, export_json, export_markdown, export_text_table
from .parser import Binding, ConfigParser, ConfigWriter, normalize_key
from .presets import Preset, PresetManager
from .tui import KeybindingsTUI

__version__ = "1.0.0"
__all__ = [
    "Binding",
    "ConfigParser",
    "ConfigWriter",
    "normalize_key",
    "Conflict",
    "ConflictDetector",
    "ConflictSeverity",
    "ConflictType",
    "Preset",
    "PresetManager",
    "export_markdown",
    "export_html",
    "export_json",
    "export_text_table",
    "ACTION_CATALOG",
    "get_action_info",
    "KeybindingsTUI",
]
