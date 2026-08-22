"""
Database of Kitty Terminal Actions, categories, parameter descriptions, and documentation.
"""

from dataclasses import dataclass
from typing import Dict, List, Optional


@dataclass
class ActionDef:
    name: str
    category: str
    description: str
    signature: str = ""
    example: str = ""
    doc_url: str = ""


# Standard Categories
CATEGORY_WINDOW = "Window Management"
CATEGORY_TAB = "Tab Management"
CATEGORY_LAYOUT = "Layout Management"
CATEGORY_CLIPBOARD = "Clipboard & Selection"
CATEGORY_SCROLL = "Scrolling & History"
CATEGORY_FONT = "Font & Appearance"
CATEGORY_HINTS = "Hints & Kittens"
CATEGORY_MODES = "Modal & Chords"
CATEGORY_SHELL = "Shell & Utilities"
CATEGORY_CUSTOM = "Custom / Other"

ALL_CATEGORIES = [
    CATEGORY_WINDOW,
    CATEGORY_TAB,
    CATEGORY_LAYOUT,
    CATEGORY_CLIPBOARD,
    CATEGORY_SCROLL,
    CATEGORY_FONT,
    CATEGORY_HINTS,
    CATEGORY_MODES,
    CATEGORY_SHELL,
    CATEGORY_CUSTOM,
]

# Complete Catalog of Kitty Actions
ACTION_CATALOG: Dict[str, ActionDef] = {
    # Window Management
    "new_window": ActionDef(
        name="new_window",
        category=CATEGORY_WINDOW,
        description="Open a new window in the active tab",
        signature="new_window [arguments...]",
        example="map ctrl+shift+enter new_window",
    ),
    "new_window_with_cwd": ActionDef(
        name="new_window_with_cwd",
        category=CATEGORY_WINDOW,
        description="Open a new window with the current working directory",
        signature="new_window_with_cwd",
        example="map ctrl+shift+n new_window_with_cwd",
    ),
    "new_os_window": ActionDef(
        name="new_os_window",
        category=CATEGORY_WINDOW,
        description="Open a new OS (top-level desktop) window",
        signature="new_os_window [cwd]",
        example="map ctrl+shift+n new_os_window",
    ),
    "close_window": ActionDef(
        name="close_window",
        category=CATEGORY_WINDOW,
        description="Close the currently active window",
        signature="close_window",
        example="map ctrl+shift+w close_window",
    ),
    "close_window_with_confirmation": ActionDef(
        name="close_window_with_confirmation",
        category=CATEGORY_WINDOW,
        description="Close the active window with confirmation if a process is running",
        signature="close_window_with_confirmation [ignore-shell]",
        example="map ctrl+shift+w close_window_with_confirmation",
    ),
    "next_window": ActionDef(
        name="next_window",
        category=CATEGORY_WINDOW,
        description="Focus the next window in the current tab",
        signature="next_window",
        example="map ctrl+shift+] next_window",
    ),
    "previous_window": ActionDef(
        name="previous_window",
        category=CATEGORY_WINDOW,
        description="Focus the previous window in the current tab",
        signature="previous_window",
        example="map ctrl+shift+[ previous_window",
    ),
    "move_window_forward": ActionDef(
        name="move_window_forward",
        category=CATEGORY_WINDOW,
        description="Move the active window forward in window order",
        signature="move_window_forward",
        example="map ctrl+shift+f move_window_forward",
    ),
    "move_window_backward": ActionDef(
        name="move_window_backward",
        category=CATEGORY_WINDOW,
        description="Move the active window backward in window order",
        signature="move_window_backward",
        example="map ctrl+shift+b move_window_backward",
    ),
    "move_window_to_top": ActionDef(
        name="move_window_to_top",
        category=CATEGORY_WINDOW,
        description="Move the active window to the top / main position",
        signature="move_window_to_top",
        example="map ctrl+shift+` move_window_to_top",
    ),
    "start_resizing_window": ActionDef(
        name="start_resizing_window",
        category=CATEGORY_WINDOW,
        description="Enter interactive window resizing mode",
        signature="start_resizing_window",
        example="map ctrl+shift+r start_resizing_window",
    ),
    "reset_window_sizes": ActionDef(
        name="reset_window_sizes",
        category=CATEGORY_WINDOW,
        description="Reset all window sizes to their default equal distribution",
        signature="reset_window_sizes",
        example="map ctrl+shift+backspace reset_window_sizes",
    ),
    "focus_visible_window": ActionDef(
        name="focus_visible_window",
        category=CATEGORY_WINDOW,
        description="Visually pick and focus any window using letter hints",
        signature="focus_visible_window",
        example="map ctrl+shift+f7 focus_visible_window",
    ),
    "swap_with_window": ActionDef(
        name="swap_with_window",
        category=CATEGORY_WINDOW,
        description="Visually pick another window to swap positions with",
        signature="swap_with_window",
        example="map ctrl+shift+f8 swap_with_window",
    ),
    "detach_window": ActionDef(
        name="detach_window",
        category=CATEGORY_WINDOW,
        description="Detach the active window into a new tab or OS window",
        signature="detach_window [tab|os_window]",
        example="map ctrl+shift+d detach_window",
    ),
    "first_window": ActionDef(
        name="first_window",
        category=CATEGORY_WINDOW,
        description="Focus the 1st window in the active tab",
        signature="first_window",
        example="map ctrl+shift+1 first_window",
    ),
    "second_window": ActionDef(
        name="second_window",
        category=CATEGORY_WINDOW,
        description="Focus the 2nd window in the active tab",
        signature="second_window",
        example="map ctrl+shift+2 second_window",
    ),
    "third_window": ActionDef(
        name="third_window",
        category=CATEGORY_WINDOW,
        description="Focus the 3rd window in the active tab",
        signature="third_window",
        example="map ctrl+shift+3 third_window",
    ),
    "fourth_window": ActionDef(
        name="fourth_window",
        category=CATEGORY_WINDOW,
        description="Focus the 4th window in the active tab",
        signature="fourth_window",
        example="map ctrl+shift+4 fourth_window",
    ),
    "fifth_window": ActionDef(
        name="fifth_window",
        category=CATEGORY_WINDOW,
        description="Focus the 5th window in the active tab",
        signature="fifth_window",
        example="map ctrl+shift+5 fifth_window",
    ),
    "sixth_window": ActionDef(
        name="sixth_window",
        category=CATEGORY_WINDOW,
        description="Focus the 6th window in the active tab",
        signature="sixth_window",
        example="map ctrl+shift+6 sixth_window",
    ),
    "seventh_window": ActionDef(
        name="seventh_window",
        category=CATEGORY_WINDOW,
        description="Focus the 7th window in the active tab",
        signature="seventh_window",
        example="map ctrl+shift+7 seventh_window",
    ),
    "eighth_window": ActionDef(
        name="eighth_window",
        category=CATEGORY_WINDOW,
        description="Focus the 8th window in the active tab",
        signature="eighth_window",
        example="map ctrl+shift+8 eighth_window",
    ),
    "ninth_window": ActionDef(
        name="ninth_window",
        category=CATEGORY_WINDOW,
        description="Focus the 9th window in the active tab",
        signature="ninth_window",
        example="map ctrl+shift+9 ninth_window",
    ),
    "tenth_window": ActionDef(
        name="tenth_window",
        category=CATEGORY_WINDOW,
        description="Focus the 10th window in the active tab",
        signature="tenth_window",
        example="map ctrl+shift+0 tenth_window",
    ),
    "nth_window": ActionDef(
        name="nth_window",
        category=CATEGORY_WINDOW,
        description="Focus the N-th window in the active tab",
        signature="nth_window <number>",
        example="map ctrl+shift+1 nth_window 1",
    ),
    "neighboring_window": ActionDef(
        name="neighboring_window",
        category=CATEGORY_WINDOW,
        description="Focus neighboring window in the given direction (left/right/up/down)",
        signature="neighboring_window <left|right|up|down>",
        example="map alt+h neighboring_window left",
    ),
    "move_window": ActionDef(
        name="move_window",
        category=CATEGORY_WINDOW,
        description="Move the active window in the given direction (left/right/up/down)",
        signature="move_window <left|right|up|down>",
        example="map alt+shift+h move_window left",
    ),
    "resize_window": ActionDef(
        name="resize_window",
        category=CATEGORY_WINDOW,
        description="Resize active window (narrower, wider, taller, shorter, reset)",
        signature="resize_window <narrower|wider|taller|shorter|reset> [delta]",
        example="map ctrl+alt+left resize_window narrower 2",
    ),
    "layout_action": ActionDef(
        name="layout_action",
        category=CATEGORY_LAYOUT,
        description="Perform layout-specific action (e.g. rotate in splits layout)",
        signature="layout_action <rotate|bias|...>",
        example="map ctrl+shift+r layout_action rotate",
    ),
    "toggle_macos_secure_keyboard_entry": ActionDef(
        name="toggle_macos_secure_keyboard_entry",
        category=CATEGORY_SHELL,
        description="Toggle secure keyboard entry on macOS",
        signature="toggle_macos_secure_keyboard_entry",
        example="map opt+cmd+s toggle_macos_secure_keyboard_entry",
    ),
    "launch": ActionDef(
        name="launch",
        category=CATEGORY_WINDOW,
        description="Launch a program in a new window, tab, or overlay",
        signature="launch [--type=...] [--cwd=...] [--location=...] [command...]",
        example="map ctrl+shift+enter launch --cwd=current",
    ),

    # Tab Management
    "new_tab": ActionDef(
        name="new_tab",
        category=CATEGORY_TAB,
        description="Create a new tab",
        signature="new_tab [title] [cwd]",
        example="map ctrl+shift+t new_tab",
    ),
    "new_tab_with_cwd": ActionDef(
        name="new_tab_with_cwd",
        category=CATEGORY_TAB,
        description="Create a new tab in the current working directory",
        signature="new_tab_with_cwd",
        example="map ctrl+shift+t new_tab_with_cwd",
    ),
    "close_tab": ActionDef(
        name="close_tab",
        category=CATEGORY_TAB,
        description="Close the active tab",
        signature="close_tab",
        example="map ctrl+shift+q close_tab",
    ),
    "next_tab": ActionDef(
        name="next_tab",
        category=CATEGORY_TAB,
        description="Switch to the next tab",
        signature="next_tab",
        example="map ctrl+shift+right next_tab",
    ),
    "previous_tab": ActionDef(
        name="previous_tab",
        category=CATEGORY_TAB,
        description="Switch to the previous tab",
        signature="previous_tab",
        example="map ctrl+shift+left previous_tab",
    ),
    "move_tab_forward": ActionDef(
        name="move_tab_forward",
        category=CATEGORY_TAB,
        description="Move current tab forward in tab bar",
        signature="move_tab_forward",
        example="map ctrl+shift+. move_tab_forward",
    ),
    "move_tab_backward": ActionDef(
        name="move_tab_backward",
        category=CATEGORY_TAB,
        description="Move current tab backward in tab bar",
        signature="move_tab_backward",
        example="map ctrl+shift+, move_tab_backward",
    ),
    "set_tab_title": ActionDef(
        name="set_tab_title",
        category=CATEGORY_TAB,
        description="Set the title of the active tab (or open prompt if empty)",
        signature="set_tab_title [title]",
        example="map ctrl+shift+alt+t set_tab_title",
    ),
    "goto_tab": ActionDef(
        name="goto_tab",
        category=CATEGORY_TAB,
        description="Jump directly to tab index N",
        signature="goto_tab <1-based index>",
        example="map ctrl+shift+1 goto_tab 1",
    ),
    "detach_tab": ActionDef(
        name="detach_tab",
        category=CATEGORY_TAB,
        description="Detach active tab into a new OS window",
        signature="detach_tab",
        example="map ctrl+shift+d detach_tab",
    ),

    # Layout Management
    "next_layout": ActionDef(
        name="next_layout",
        category=CATEGORY_LAYOUT,
        description="Switch to the next window layout",
        signature="next_layout",
        example="map ctrl+shift+l next_layout",
    ),
    "last_used_layout": ActionDef(
        name="last_used_layout",
        category=CATEGORY_LAYOUT,
        description="Toggle back to the previous layout (e.g. stack zoom toggle)",
        signature="last_used_layout",
        example="map ctrl+shift+z toggle_layout stack",
    ),
    "goto_layout": ActionDef(
        name="goto_layout",
        category=CATEGORY_LAYOUT,
        description="Switch to a specific window layout (splits, stack, tall, fat, grid)",
        signature="goto_layout <layout_name>",
        example="map ctrl+shift+s goto_layout stack",
    ),
    "toggle_layout": ActionDef(
        name="toggle_layout",
        category=CATEGORY_LAYOUT,
        description="Toggle between a specific layout (like stack) and previous layout",
        signature="toggle_layout <layout_name>",
        example="map ctrl+shift+z toggle_layout stack",
    ),

    # Clipboard & Selection
    "copy_to_clipboard": ActionDef(
        name="copy_to_clipboard",
        category=CATEGORY_CLIPBOARD,
        description="Copy selected text to system clipboard",
        signature="copy_to_clipboard",
        example="map ctrl+shift+c copy_to_clipboard",
    ),
    "paste_from_clipboard": ActionDef(
        name="paste_from_clipboard",
        category=CATEGORY_CLIPBOARD,
        description="Paste text from system clipboard into terminal",
        signature="paste_from_clipboard",
        example="map ctrl+shift+v paste_from_clipboard",
    ),
    "paste_from_selection": ActionDef(
        name="paste_from_selection",
        category=CATEGORY_CLIPBOARD,
        description="Paste text from primary selection buffer",
        signature="paste_from_selection",
        example="map ctrl+shift+s paste_from_selection",
    ),
    "copy_and_clear_or_interrupt": ActionDef(
        name="copy_and_clear_or_interrupt",
        category=CATEGORY_CLIPBOARD,
        description="Copy selection if text is selected, otherwise send interrupt (Ctrl+C)",
        signature="copy_and_clear_or_interrupt",
        example="map ctrl+c copy_and_clear_or_interrupt",
    ),
    "copy_to_buffer": ActionDef(
        name="copy_to_buffer",
        category=CATEGORY_CLIPBOARD,
        description="Copy selection into a named buffer",
        signature="copy_to_buffer <name>",
        example="map ctrl+shift+y copy_to_buffer a",
    ),
    "paste_from_buffer": ActionDef(
        name="paste_from_buffer",
        category=CATEGORY_CLIPBOARD,
        description="Paste from a named buffer",
        signature="paste_from_buffer <name>",
        example="map ctrl+shift+p paste_from_buffer a",
    ),
    "pass_selection_to_program": ActionDef(
        name="pass_selection_to_program",
        category=CATEGORY_CLIPBOARD,
        description="Pass the active selection to an external program stdin",
        signature="pass_selection_to_program [program]",
        example="map ctrl+shift+o pass_selection_to_program",
    ),

    # Scrolling & History
    "scroll_line_up": ActionDef(
        name="scroll_line_up",
        category=CATEGORY_SCROLL,
        description="Scroll scrollback buffer up by one line",
        signature="scroll_line_up",
        example="map ctrl+shift+up scroll_line_up",
    ),
    "scroll_line_down": ActionDef(
        name="scroll_line_down",
        category=CATEGORY_SCROLL,
        description="Scroll scrollback buffer down by one line",
        signature="scroll_line_down",
        example="map ctrl+shift+down scroll_line_down",
    ),
    "scroll_page_up": ActionDef(
        name="scroll_page_up",
        category=CATEGORY_SCROLL,
        description="Scroll scrollback buffer up by one page",
        signature="scroll_page_up",
        example="map ctrl+shift+page_up scroll_page_up",
    ),
    "scroll_page_down": ActionDef(
        name="scroll_page_down",
        category=CATEGORY_SCROLL,
        description="Scroll scrollback buffer down by one page",
        signature="scroll_page_down",
        example="map ctrl+shift+page_down scroll_page_down",
    ),
    "scroll_home": ActionDef(
        name="scroll_home",
        category=CATEGORY_SCROLL,
        description="Scroll to the beginning of scrollback history",
        signature="scroll_home",
        example="map ctrl+shift+home scroll_home",
    ),
    "scroll_end": ActionDef(
        name="scroll_end",
        category=CATEGORY_SCROLL,
        description="Scroll to the end (bottom) of scrollback history",
        signature="scroll_end",
        example="map ctrl+shift+end scroll_end",
    ),
    "show_scrollback": ActionDef(
        name="show_scrollback",
        category=CATEGORY_SCROLL,
        description="Open current scrollback history in pager (e.g. less or vim)",
        signature="show_scrollback",
        example="map ctrl+shift+h show_scrollback",
    ),
    "scroll_to_prompt": ActionDef(
        name="scroll_to_prompt",
        category=CATEGORY_SCROLL,
        description="Scroll to the previous/next shell prompt marker",
        signature="scroll_to_prompt <1|-1>",
        example="map ctrl+shift+z scroll_to_prompt -1",
    ),

    # Font & Appearance
    "change_font_size": ActionDef(
        name="change_font_size",
        category=CATEGORY_FONT,
        description="Increase, decrease, or reset terminal font size",
        signature="change_font_size [all|current] <+N|-N|N|0>",
        example="map ctrl+shift+equal change_font_size all +2.0",
    ),
    "set_font_size": ActionDef(
        name="set_font_size",
        category=CATEGORY_FONT,
        description="Set terminal font size directly",
        signature="set_font_size <size_in_pt>",
        example="map ctrl+shift+0 set_font_size 12.0",
    ),
    "set_background_opacity": ActionDef(
        name="set_background_opacity",
        category=CATEGORY_FONT,
        description="Dynamically adjust background opacity / transparency",
        signature="set_background_opacity <+N|-N|N>",
        example="map ctrl+shift+a>m set_background_opacity +0.1",
    ),

    # Hints & Kittens
    "kitten": ActionDef(
        name="kitten",
        category=CATEGORY_HINTS,
        description="Run a kitten extension (e.g., hints, unicode_input, diff, keybindings)",
        signature="kitten <kitten_name_or_path> [arguments...]",
        example="map ctrl+shift+e kitten hints",
    ),
    "open_url_with_hints": ActionDef(
        name="open_url_with_hints",
        category=CATEGORY_HINTS,
        description="Highlight and open URLs in browser with letter hints",
        signature="open_url_with_hints",
        example="map ctrl+shift+e open_url_with_hints",
    ),

    # Modal & Keyboard Modes
    "push_keyboard_mode": ActionDef(
        name="push_keyboard_mode",
        category=CATEGORY_MODES,
        description="Enter a custom modal keybinding mode",
        signature="push_keyboard_mode <mode_name>",
        example="map f1 push_keyboard_mode resize",
    ),
    "pop_keyboard_mode": ActionDef(
        name="pop_keyboard_mode",
        category=CATEGORY_MODES,
        description="Exit the current modal keybinding mode",
        signature="pop_keyboard_mode",
        example="map esc pop_keyboard_mode",
    ),
    "set_keyboard_mode": ActionDef(
        name="set_keyboard_mode",
        category=CATEGORY_MODES,
        description="Switch to a specified modal keybinding mode",
        signature="set_keyboard_mode <mode_name>",
        example="map ctrl+a set_keyboard_mode tmux",
    ),

    # Shell, Signals & Utility
    "clear_terminal": ActionDef(
        name="clear_terminal",
        category=CATEGORY_SHELL,
        description="Clear terminal screen and/or scrollback buffer",
        signature="clear_terminal <reset|scrollback|clear> [active|all]",
        example="map ctrl+shift+k clear_terminal scrollback active",
    ),
    "kitty_shell": ActionDef(
        name="kitty_shell",
        category=CATEGORY_SHELL,
        description="Open the interactive Kitty shell / REPL",
        signature="kitty_shell [window|tab|overlay]",
        example="map ctrl+shift+escape kitty_shell window",
    ),
    "load_config_file": ActionDef(
        name="load_config_file",
        category=CATEGORY_SHELL,
        description="Reload Kitty configuration files live without restarting",
        signature="load_config_file [path]",
        example="map ctrl+shift+f5 load_config_file",
    ),
    "debug_config": ActionDef(
        name="debug_config",
        category=CATEGORY_SHELL,
        description="Open debug information showing loaded kitty.conf and defaults",
        signature="debug_config",
        example="map ctrl+shift+f6 debug_config",
    ),
    "send_text": ActionDef(
        name="send_text",
        category=CATEGORY_SHELL,
        description="Send raw text or escape sequences to the active program",
        signature="send_text <all|application|normal> <text_or_hex>",
        example=r'map ctrl+shift+g send_text all \x07',
    ),
    "combine": ActionDef(
        name="combine",
        category=CATEGORY_SHELL,
        description="Execute multiple actions sequentially separated by colons",
        signature="combine : <action1> : <action2>",
        example="map ctrl+shift+t combine : new_tab : set_tab_title Work",
    ),
    "signal_child": ActionDef(
        name="signal_child",
        category=CATEGORY_SHELL,
        description="Send POSIX signal (SIGTERM, SIGINT, SIGUSR1) to child process",
        signature="signal_child <SIGNAME>",
        example="map ctrl+shift+sig signal_child SIGTERM",
    ),
    "close_shared_ssh_connections": ActionDef(
        name="close_shared_ssh_connections",
        category=CATEGORY_SHELL,
        description="Close all master SSH connections created by kitty",
        signature="close_shared_ssh_connections",
        example="map ctrl+shift+s close_shared_ssh_connections",
    ),
    "no_op": ActionDef(
        name="no_op",
        category=CATEGORY_SHELL,
        description="Disable the key binding (no action performed)",
        signature="no_op",
        example="map ctrl+shift+w no_op",
    ),
}


def get_action_info(action_line: str) -> ActionDef:
    """Extracts base action name and returns ActionDef or a generic ActionDef."""
    parts = action_line.strip().split()
    if not parts:
        return ActionDef(name="", category=CATEGORY_CUSTOM, description="Empty action")
    
    base_name = parts[0]
    
    # Check if kitten
    if base_name == "kitten" and len(parts) > 1:
        kitten_name = parts[1]
        desc = f"Run kitten '{kitten_name}'"
        if kitten_name == "hints":
            desc = "Open hints mode to select and act on on-screen text"
        elif kitten_name == "unicode_input":
            desc = "Open Unicode character search and insertion prompt"
        elif kitten_name == "diff":
            desc = "Open side-by-side terminal diff tool"
        elif kitten_name == "keybindings" or "keybindings" in kitten_name:
            desc = "Open Kitty Keybindings Manager"
        return ActionDef(
            name=f"kitten {kitten_name}",
            category=CATEGORY_HINTS,
            description=desc,
            signature=f"kitten {kitten_name} [args...]",
            example=action_line,
        )
    
    if base_name in ACTION_CATALOG:
        catalog_def = ACTION_CATALOG[base_name]
        return catalog_def
    
    return ActionDef(
        name=base_name,
        category=CATEGORY_CUSTOM,
        description=f"Custom action: {action_line}",
        signature=action_line,
        example=action_line,
    )
