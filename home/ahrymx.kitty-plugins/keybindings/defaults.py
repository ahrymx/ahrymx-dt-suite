"""
Complete database of Kitty default keybindings.
Reflected from official Kitty documentation and standard defaults.
"""

from typing import Dict, List

# List of all default key mappings in Kitty terminal emulator
DEFAULT_KEYBINDINGS: List[Dict[str, str]] = [
    # Clipboard
    {"key": "ctrl+shift+c", "action": "copy_to_clipboard", "description": "Copy selection to clipboard"},
    {"key": "ctrl+shift+v", "action": "paste_from_clipboard", "description": "Paste from clipboard"},
    {"key": "ctrl+shift+s", "action": "paste_from_selection", "description": "Paste from primary selection"},
    {"key": "ctrl+shift+o", "action": "pass_selection_to_program", "description": "Pass selection to program"},

    # Window Management
    {"key": "ctrl+shift+enter", "action": "new_window", "description": "Open new window in tab"},
    {"key": "ctrl+shift+n", "action": "new_os_window", "description": "Open new OS window"},
    {"key": "ctrl+shift+w", "action": "close_window", "description": "Close active window"},
    {"key": "ctrl+shift+]", "action": "next_window", "description": "Focus next window"},
    {"key": "ctrl+shift+[", "action": "previous_window", "description": "Focus previous window"},
    {"key": "ctrl+shift+f", "action": "move_window_forward", "description": "Move window forward"},
    {"key": "ctrl+shift+b", "action": "move_window_backward", "description": "Move window backward"},
    {"key": "ctrl+shift+`", "action": "move_window_to_top", "description": "Move window to top/main position"},
    {"key": "ctrl+shift+r", "action": "start_resizing_window", "description": "Start resizing window"},
    {"key": "ctrl+shift+1", "action": "first_window", "description": "Focus 1st window"},
    {"key": "ctrl+shift+2", "action": "second_window", "description": "Focus 2nd window"},
    {"key": "ctrl+shift+3", "action": "third_window", "description": "Focus 3rd window"},
    {"key": "ctrl+shift+4", "action": "fourth_window", "description": "Focus 4th window"},
    {"key": "ctrl+shift+5", "action": "fifth_window", "description": "Focus 5th window"},
    {"key": "ctrl+shift+6", "action": "sixth_window", "description": "Focus 6th window"},
    {"key": "ctrl+shift+7", "action": "seventh_window", "description": "Focus 7th window"},
    {"key": "ctrl+shift+8", "action": "eighth_window", "description": "Focus 8th window"},
    {"key": "ctrl+shift+9", "action": "ninth_window", "description": "Focus 9th window"},
    {"key": "ctrl+shift+0", "action": "tenth_window", "description": "Focus 10th window"},
    {"key": "ctrl+shift+f7", "action": "focus_visible_window", "description": "Focus visible window visually"},
    {"key": "ctrl+shift+f8", "action": "swap_with_window", "description": "Swap with visible window"},

    # Tab Management
    {"key": "ctrl+shift+t", "action": "new_tab", "description": "Create new tab"},
    {"key": "ctrl+shift+q", "action": "close_tab", "description": "Close active tab"},
    {"key": "ctrl+shift+right", "action": "next_tab", "description": "Switch to next tab"},
    {"key": "ctrl+shift+left", "action": "previous_tab", "description": "Switch to previous tab"},
    {"key": "ctrl+shift+.", "action": "move_tab_forward", "description": "Move tab forward in bar"},
    {"key": "ctrl+shift+,", "action": "move_tab_backward", "description": "Move tab backward in bar"},
    {"key": "ctrl+shift+alt+t", "action": "set_tab_title", "description": "Set title of active tab"},

    # Layout Management
    {"key": "ctrl+shift+l", "action": "next_layout", "description": "Switch to next layout"},

    # Font Sizes
    {"key": "ctrl+shift+equal", "action": "change_font_size all +2.0", "description": "Increase font size"},
    {"key": "ctrl+shift+plus", "action": "change_font_size all +2.0", "description": "Increase font size"},
    {"key": "ctrl+shift+minus", "action": "change_font_size all -2.0", "description": "Decrease font size"},
    {"key": "ctrl+shift+backspace", "action": "change_font_size all 0", "description": "Reset font size to default"},

    # Scrolling
    {"key": "ctrl+shift+up", "action": "scroll_line_up", "description": "Scroll up 1 line"},
    {"key": "ctrl+shift+down", "action": "scroll_line_down", "description": "Scroll down 1 line"},
    {"key": "ctrl+shift+k", "action": "scroll_line_up", "description": "Scroll up 1 line"},
    {"key": "ctrl+shift+j", "action": "scroll_line_down", "description": "Scroll down 1 line"},
    {"key": "ctrl+shift+page_up", "action": "scroll_page_up", "description": "Scroll up 1 page"},
    {"key": "ctrl+shift+page_down", "action": "scroll_page_down", "description": "Scroll down 1 page"},
    {"key": "ctrl+shift+home", "action": "scroll_home", "description": "Scroll to top of buffer"},
    {"key": "ctrl+shift+end", "action": "scroll_end", "description": "Scroll to bottom of buffer"},
    {"key": "ctrl+shift+h", "action": "show_scrollback", "description": "Open scrollback in pager"},
    {"key": "ctrl+shift+z", "action": "scroll_to_prompt -1", "description": "Scroll to previous prompt"},
    {"key": "ctrl+shift+x", "action": "scroll_to_prompt 1", "description": "Scroll to next prompt"},

    # Hints & Kittens
    {"key": "ctrl+shift+e", "action": "open_url_with_hints", "description": "Open URL with hints"},
    {"key": "ctrl+shift+p>f", "action": "kitten hints --type path --program -", "description": "Insert path hint"},
    {"key": "ctrl+shift+p>l", "action": "kitten hints --type line --program -", "description": "Insert line hint"},
    {"key": "ctrl+shift+p>w", "action": "kitten hints --type word --program -", "description": "Insert word hint"},
    {"key": "ctrl+shift+p>h", "action": "kitten hints --type hash --program -", "description": "Insert hash hint"},
    {"key": "ctrl+shift+p>n", "action": "kitten hints --type linenum", "description": "Open file at line number"},
    {"key": "ctrl+shift+u", "action": "kitten unicode_input", "description": "Open Unicode input helper"},

    # Miscellaneous & Debug
    {"key": "ctrl+shift+f5", "action": "load_config_file", "description": "Reload kitty configuration"},
    {"key": "ctrl+shift+f6", "action": "debug_config", "description": "Show kitty configuration debug info"},
    {"key": "ctrl+shift+escape", "action": "kitty_shell window", "description": "Open interactive Kitty shell"},
    {"key": "ctrl+shift+delete", "action": "clear_terminal reset active", "description": "Reset terminal"},
    {"key": "opt+cmd+s", "action": "toggle_macos_secure_keyboard_entry", "description": "Toggle secure keyboard entry (macOS)"},
]
