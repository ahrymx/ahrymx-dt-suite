"""
Preset profiles management for Kitty keybindings.
Includes built-in presets (Tmux, Vim navigation, i3/Sway, macOS, Default) and custom preset exports.
"""

from dataclasses import dataclass
from pathlib import Path
from typing import Dict, List, Optional
import shutil

from .parser import find_kitty_config_dir, ConfigParser, ConfigWriter


@dataclass
class Preset:
    id: str
    name: str
    description: str
    bindings: List[tuple[str, str]]  # list of (key, action)


PRESETS_CATALOG: Dict[str, Preset] = {
    "default": Preset(
        id="default",
        name="Kitty Default",
        description="Standard official Kitty keybindings without extra modifications.",
        bindings=[],
    ),
    "tmux": Preset(
        id="tmux",
        name="Tmux Style",
        description="Tmux-like chord bindings with Ctrl+B prefix for tabs, splits, and zoom.",
        bindings=[
            ("ctrl+b>c", "new_tab"),
            ("ctrl+b>n", "next_tab"),
            ("ctrl+b>p", "previous_tab"),
            ("ctrl+b>&", "close_tab"),
            ("ctrl+b>%", "launch --location=vsplit --cwd=current"),
            ('ctrl+b>"', "launch --location=hsplit --cwd=current"),
            ("ctrl+b>x", "close_window"),
            ("ctrl+b>z", "toggle_layout stack"),
            ("ctrl+b>h", "neighboring_window left"),
            ("ctrl+b>l", "neighboring_window right"),
            ("ctrl+b>k", "neighboring_window up"),
            ("ctrl+b>j", "neighboring_window down"),
            ("ctrl+b>[", "show_scrollback"),
            ("ctrl+b>,", "set_tab_title"),
            ("ctrl+b>1", "goto_tab 1"),
            ("ctrl+b>2", "goto_tab 2"),
            ("ctrl+b>3", "goto_tab 3"),
            ("ctrl+b>4", "goto_tab 4"),
            ("ctrl+b>5", "goto_tab 5"),
        ],
    ),
    "vim_nav": Preset(
        id="vim_nav",
        name="Vim Navigation",
        description="Vim-friendly Alt+H/J/K/L navigation across splits and tabs.",
        bindings=[
            ("alt+h", "neighboring_window left"),
            ("alt+l", "neighboring_window right"),
            ("alt+k", "neighboring_window up"),
            ("alt+j", "neighboring_window down"),
            ("alt+shift+h", "move_window left"),
            ("alt+shift+l", "move_window right"),
            ("alt+shift+k", "move_window up"),
            ("alt+shift+j", "move_window down"),
            ("alt+enter", "launch --location=vsplit --cwd=current"),
            ("alt+shift+enter", "launch --location=hsplit --cwd=current"),
            ("alt+w", "close_window"),
            ("alt+t", "new_tab_with_cwd"),
            ("alt+q", "close_tab"),
            ("alt+[", "previous_tab"),
            ("alt+]", "next_tab"),
            ("alt+z", "toggle_layout stack"),
        ],
    ),
    "i3_sway": Preset(
        id="i3_sway",
        name="i3 / Sway Tiling WM",
        description="Tiling window manager workflow with Alt/Mod4 shortcuts.",
        bindings=[
            ("alt+enter", "new_window_with_cwd"),
            ("alt+shift+q", "close_window"),
            ("alt+v", "launch --location=vsplit --cwd=current"),
            ("alt+s", "launch --location=hsplit --cwd=current"),
            ("alt+f", "toggle_layout stack"),
            ("alt+e", "next_layout"),
            ("alt+1", "goto_tab 1"),
            ("alt+2", "goto_tab 2"),
            ("alt+3", "goto_tab 3"),
            ("alt+4", "goto_tab 4"),
            ("alt+5", "goto_tab 5"),
            ("alt+6", "goto_tab 6"),
            ("alt+7", "goto_tab 7"),
            ("alt+8", "goto_tab 8"),
            ("alt+9", "goto_tab 9"),
            ("alt+shift+1", "detach_window tab"),
            ("alt+r", "start_resizing_window"),
        ],
    ),
    "macos": Preset(
        id="macos",
        name="macOS Style",
        description="Classic Mac Command (Cmd/Super) key combinations.",
        bindings=[
            ("cmd+t", "new_tab_with_cwd"),
            ("cmd+w", "close_tab"),
            ("cmd+shift+w", "close_window"),
            ("cmd+enter", "new_window_with_cwd"),
            ("cmd+c", "copy_to_clipboard"),
            ("cmd+v", "paste_from_clipboard"),
            ("cmd+equal", "change_font_size all +2.0"),
            ("cmd+minus", "change_font_size all -2.0"),
            ("cmd+0", "change_font_size all 0"),
            ("cmd+1", "goto_tab 1"),
            ("cmd+2", "goto_tab 2"),
            ("cmd+3", "goto_tab 3"),
            ("cmd+4", "goto_tab 4"),
            ("cmd+5", "goto_tab 5"),
            ("cmd+shift+[", "previous_tab"),
            ("cmd+shift+]", "next_tab"),
            ("cmd+k", "clear_terminal to_cursor active"),
        ],
    ),
}


class PresetManager:
    """Manages applying, exporting, and listing keybinding presets."""

    def __init__(self, config_dir: Optional[Path] = None):
        self.config_dir = config_dir or find_kitty_config_dir()
        self.presets_dir = self.config_dir / "presets"
        try:
            self.presets_dir.mkdir(parents=True, exist_ok=True)
        except OSError:
            pass

    def list_presets(self) -> List[Preset]:
        """Returns all built-in and user custom presets."""
        presets = list(PRESETS_CATALOG.values())
        
        # Look for user custom .conf presets in presets_dir
        if self.presets_dir.exists():
            for conf_file in self.presets_dir.glob("*.conf"):
                preset_id = conf_file.stem
                if preset_id not in PRESETS_CATALOG:
                    parser = ConfigParser(conf_file)
                    bindings = parser.parse_file(conf_file)
                    pair_list = [(b.key, b.action) for b in bindings]
                    presets.append(
                        Preset(
                            id=preset_id,
                            name=preset_id.replace("_", " ").title(),
                            description=f"User preset loaded from {conf_file.name}",
                            bindings=pair_list,
                        )
                    )
        return presets

    def get_preset(self, preset_id: str) -> Optional[Preset]:
        """Gets a preset by ID."""
        for p in self.list_presets():
            if p.id.lower() == preset_id.lower():
                return p
        return None

    def apply_preset(self, preset_id: str, target_file: Optional[Path] = None) -> bool:
        """Applies a preset to the target kitty.conf or dedicated include file."""
        preset = self.get_preset(preset_id)
        if not preset:
            return False

        writer = ConfigWriter(target_file)
        
        if preset.id == "default":
            # For default, comment out existing custom mappings or clear extra map lines
            return True

        for key, action in preset.bindings:
            writer.add_or_update_binding(
                key=key,
                action=action,
                description=f"Preset: {preset.name}",
            )
        return True

    def export_current_as_preset(
        self, preset_id: str, name: str, description: str, source_file: Optional[Path] = None
    ) -> Path:
        """Exports currently active custom keybindings into a new preset file."""
        parser = ConfigParser(source_file)
        bindings = parser.parse_file(parser.config_file) if parser.config_file else []
        
        out_file = self.presets_dir / f"{preset_id}.conf"
        with open(out_file, "w", encoding="utf-8") as f:
            f.write(f"# Preset: {name}\n# Description: {description}\n\n")
            for b in bindings:
                f.write(f"map {b.key} {b.action}\n")
                
        return out_file
