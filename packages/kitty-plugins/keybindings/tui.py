import curses
import os
import sys
from pathlib import Path
from typing import List, Optional, Tuple

# Set low escape delay so standalone Escape key responds instantly (25ms instead of 1000ms)
os.environ.setdefault("ESCDELAY", "25")

from .actions import ACTION_CATALOG, ALL_CATEGORIES, get_action_info
from .conflicts import Conflict, ConflictDetector, ConflictSeverity
from .exporter import export_html, export_markdown, export_json
from .parser import (
    Binding,
    ConfigParser,
    ConfigWriter,
    find_kitty_config_file,
    matches_binding,
    normalize_key,
)
from .presets import PresetManager, PRESETS_CATALOG


def prompt_text_input(
    win: "curses.window",
    y: int,
    x: int,
    max_w: int,
    default_text: str = "",
) -> Optional[str]:
    """
    Interactive single-line text editor supporting arrow keys, cursor navigation,
    backspace, delete, home, end, and standard shortcuts (Ctrl+A, Ctrl+E, Ctrl+U).
    Prevents escape sequence artifacts (^[[C, ^[[D) from being inserted on arrow key presses.
    """
    try:
        win.keypad(True)
    except Exception:
        pass
    try:
        curses.noecho()
    except Exception:
        pass
    try:
        curses.curs_set(1)
    except Exception:
        pass

    buf = list(default_text)
    cursor = len(buf)
    view_offset = 0

    while True:
        cursor = max(0, min(cursor, len(buf)))

        # Adjust horizontal scrolling view offset
        if cursor < view_offset:
            view_offset = cursor
        elif cursor >= view_offset + max_w - 1:
            view_offset = cursor - max_w + 2

        visible_chars = buf[view_offset : view_offset + max_w - 1]
        visible_str = "".join(visible_chars)
        padded = visible_str.ljust(max_w - 1)

        try:
            win.addstr(y, x, padded)
            cursor_screen_x = x + (cursor - view_offset)
            win.move(y, cursor_screen_x)
            win.refresh()
        except curses.error:
            pass

        try:
            ch = win.getch()
        except curses.error:
            continue

        # 1. Submission
        if ch in [10, 13, curses.KEY_ENTER]:
            try:
                curses.curs_set(0)
            except Exception:
                pass
            return "".join(buf).strip()

        # 2. Escape / Cancel / Escape Sequences
        elif ch == 27:
            win.nodelay(True)
            seq = []
            try:
                while True:
                    n_ch = win.getch()
                    if n_ch == -1:
                        break
                    seq.append(n_ch)
            finally:
                win.nodelay(False)

            if not seq:
                # Standalone Escape -> Cancel
                try:
                    curses.curs_set(0)
                except Exception:
                    pass
                return None

            # Handle Escape sequence codes for arrows, home, end, delete
            if seq in [[ord("["), ord("D")], [ord("O"), ord("D")]]:  # Left Arrow
                cursor = max(0, cursor - 1)
            elif seq in [[ord("["), ord("C")], [ord("O"), ord("C")]]:  # Right Arrow
                cursor = min(len(buf), cursor + 1)
            elif seq in [[ord("["), ord("H")], [ord("O"), ord("H")], [ord("["), ord("1"), ord("~")]]:  # Home
                cursor = 0
            elif seq in [[ord("["), ord("F")], [ord("O"), ord("F")], [ord("["), ord("4"), ord("~")]]:  # End
                cursor = len(buf)
            elif seq in [[ord("["), ord("3"), ord("~")]]:  # Delete
                if cursor < len(buf):
                    buf.pop(cursor)
            continue

        # 3. Navigation & Editing
        if ch in [curses.KEY_LEFT, 260]:
            cursor = max(0, cursor - 1)
        elif ch in [curses.KEY_RIGHT, 261]:
            cursor = min(len(buf), cursor + 1)
        elif ch in [curses.KEY_HOME, 1, 262]:  # Home / Ctrl+A
            cursor = 0
        elif ch in [curses.KEY_END, 5, 360]:  # End / Ctrl+E
            cursor = len(buf)
        elif ch in [curses.KEY_BACKSPACE, 127, 8, 263]:  # Backspace
            if cursor > 0:
                buf.pop(cursor - 1)
                cursor -= 1
        elif ch in [curses.KEY_DC, 330]:  # Delete
            if cursor < len(buf):
                buf.pop(cursor)
        elif ch == 21:  # Ctrl+U: Clear entire line
            buf.clear()
            cursor = 0
        elif ch == 11:  # Ctrl+K: Delete from cursor to end of line
            buf = buf[:cursor]
        elif 32 <= ch <= 126 or ch > 127:  # Printable character insertion
            try:
                char = chr(ch)
                buf.insert(cursor, char)
                cursor += 1
            except Exception:
                pass


class KeybindingsTUI:
    """Curses-based interactive TUI for Kitty Keybindings."""

    def __init__(self, config_file: Optional[Path] = None):
        self.config_file = config_file or find_kitty_config_file()
        self.parser = ConfigParser(self.config_file)
        self.writer = ConfigWriter(self.config_file)
        cfg_dir = self.config_file.parent if self.config_file else None
        self.preset_mgr = PresetManager(cfg_dir)

        self.all_bindings: List[Binding] = []
        self.conflicts: List[Conflict] = []
        self.filtered_bindings: List[Binding] = []

        self.selected_idx = 0
        self.scroll_offset = 0
        self.category_idx = 0
        self.search_query = ""
        self.status_message = "Ready. Press '?' or 'h' for help."

        self.categories = ["All"] + ALL_CATEGORIES + ["Custom Only", "Conflicts Only"]
        self.reload_data()

    def reload_data(self) -> None:
        """Reloads all bindings and updates conflict analysis."""
        self.all_bindings = self.parser.load_all_bindings()
        self.conflicts = ConflictDetector(self.all_bindings).analyze()
        self._apply_filters()

    def _apply_filters(self) -> None:
        """Filters bindings by active category and search query."""
        cat = self.categories[self.category_idx]
        query = self.search_query.lower().strip()

        # Step 1: Category filter
        if cat == "All":
            subset = list(self.all_bindings)
        elif cat == "Custom Only":
            subset = [b for b in self.all_bindings if b.is_custom]
        elif cat == "Conflicts Only":
            conflict_keys = {c.key for c in self.conflicts}
            subset = [b for b in self.all_bindings if b.key in conflict_keys]
        else:
            subset = [b for b in self.all_bindings if b.category == cat]

        # Step 2: Search query filter
        if query:
            subset = [b for b in subset if matches_binding(query, b)]

        self.filtered_bindings = subset
        if self.selected_idx >= len(self.filtered_bindings):
            self.selected_idx = max(0, len(self.filtered_bindings) - 1)
        self.scroll_offset = 0

    def safe_addstr(
        self,
        win: "curses.window",
        y: int,
        x: int,
        text: str,
        max_len: Optional[int] = None,
        attr: int = 0,
    ) -> None:
        """
        Safely writes a string to a curses window, gracefully ignoring edge/corner errors.
        Prevents bottom-right corner curses ERR exceptions.
        """
        try:
            max_y, max_x = win.getmaxyx()
            if y < 0 or y >= max_y or x < 0 or x >= max_x:
                return

            avail = max_x - x
            # If on the last row of the window, avoid writing the exact bottom-right character
            if y == max_y - 1:
                avail = max(0, avail - 1)

            if avail <= 0:
                return

            to_write = text[:avail] if max_len is None else text[:min(max_len, avail)]
            if not to_write:
                return

            if attr:
                win.addstr(y, x, to_write, attr)
            else:
                win.addstr(y, x, to_write)
        except curses.error:
            pass

    def run(self) -> None:
        """Starts the curses event loop."""
        try:
            curses.wrapper(self._main_loop)
        except KeyboardInterrupt:
            pass

    def _main_loop(self, stdscr: "curses.window") -> None:
        """Main Curses rendering and input loop."""
        curses.curs_set(0)
        curses.use_default_colors()
        self._init_colors()
        if hasattr(curses, "set_escdelay"):
            try:
                curses.set_escdelay(25)
            except Exception:
                pass

        stdscr.keypad(True)
        stdscr.timeout(100)  # Non-blocking input check every 100ms

        while True:
            stdscr.erase()
            max_y, max_x = stdscr.getmaxyx()

            if max_y < 16 or max_x < 60:
                self.safe_addstr(stdscr, 0, 0, "Terminal window too small for TUI (min 60x16)", attr=curses.A_BOLD)
                stdscr.refresh()
                key = stdscr.getch()
                if key in [ord("q"), 27]:
                    break
                continue

            self._draw_header(stdscr, max_x)
            tabs_end_y = self._draw_category_tabs(stdscr, max_x)
            self._draw_bindings_list(stdscr, tabs_end_y + 1, max_y, max_x)
            self._draw_preview_pane(stdscr, max_y, max_x)
            self._draw_status_bar(stdscr, max_y, max_x)

            stdscr.refresh()

            try:
                ch = stdscr.getch()
            except curses.error:
                continue

            if ch == -1:
                continue

            # Navigation
            if ch in [curses.KEY_UP, ord("k")]:
                if self.selected_idx > 0:
                    self.selected_idx -= 1
            elif ch in [curses.KEY_DOWN, ord("j")]:
                if self.selected_idx < len(self.filtered_bindings) - 1:
                    self.selected_idx += 1
            elif ch == curses.KEY_PPAGE:  # Page Up
                self.selected_idx = max(0, self.selected_idx - 10)
            elif ch == curses.KEY_NPAGE:  # Page Down
                self.selected_idx = min(len(self.filtered_bindings) - 1, self.selected_idx + 10)
            elif ch in [curses.KEY_HOME, ord("g")]:
                self.selected_idx = 0
            elif ch in [curses.KEY_END, ord("G")]:
                self.selected_idx = max(0, len(self.filtered_bindings) - 1)

            # Category Tab Navigation
            elif ch in [curses.KEY_LEFT, ord("h")]:
                self.category_idx = (self.category_idx - 1) % len(self.categories)
                self._apply_filters()
            elif ch in [curses.KEY_RIGHT, ord("l")]:
                self.category_idx = (self.category_idx + 1) % len(self.categories)
                self._apply_filters()
            elif ch == ord("\t"):  # Tab
                self.category_idx = (self.category_idx + 1) % len(self.categories)
                self._apply_filters()

            # Actions
            elif ch == ord("/"):
                self._modal_search(stdscr)
                stdscr.touchwin()
            elif ch in [ord("a"), ord("+")]:
                self._modal_add_edit(stdscr, is_edit=False)
                stdscr.touchwin()
            elif ch in [ord("e"), 10, 13]:  # 'e' or Enter
                self._modal_add_edit(stdscr, is_edit=True)
                stdscr.touchwin()
            elif ch in [ord("d"), curses.KEY_DC]:
                self._modal_delete(stdscr)
                stdscr.touchwin()
            elif ch == ord("p"):
                self._modal_presets(stdscr)
                stdscr.touchwin()
            elif ch == ord("x"):
                self._modal_export(stdscr)
                stdscr.touchwin()
            elif ch == ord("r"):
                self.reload_data()
                self.status_message = "🔄 Reloaded Kitty configuration and bindings!"
            elif ch in [ord("?"), ord("H")]:
                self._modal_help(stdscr)
                stdscr.touchwin()
            elif ch in [ord("q"), 27]:  # 'q' or Escape
                if self.search_query:
                    self.search_query = ""
                    self._apply_filters()
                    self.status_message = "Cleared search filter."
                else:
                    break

    def _init_colors(self) -> None:
        """Initializes curses color pairs."""
        if curses.has_colors():
            curses.init_pair(1, curses.COLOR_CYAN, -1)     # Header & Keys
            curses.init_pair(2, curses.COLOR_GREEN, -1)    # Actions
            curses.init_pair(3, curses.COLOR_YELLOW, -1)   # Custom / Badges
            curses.init_pair(4, curses.COLOR_RED, -1)      # Conflicts / Errors
            curses.init_pair(5, curses.COLOR_WHITE, curses.COLOR_BLUE)  # Selection bar
            curses.init_pair(6, curses.COLOR_MAGENTA, -1)  # Modes & Categories
            curses.init_pair(7, curses.COLOR_BLACK, curses.COLOR_WHITE) # Inverted
            curses.init_pair(8, curses.COLOR_BLUE, -1)     # Border / Meta

    def _draw_header(self, stdscr: "curses.window", max_x: int) -> None:
        """Draws top title bar and summary counters."""
        title = " 🐱 Kitty Keybindings Manager "
        stats = f" [Total: {len(self.all_bindings)} | Custom: {sum(1 for b in self.all_bindings if b.is_custom)} | Conflicts: {len(self.conflicts)}] "
        
        header_line = title + " " * max(0, max_x - len(title) - len(stats) - 1) + stats
        self.safe_addstr(stdscr, 0, 0, header_line.ljust(max_x - 1), max_x - 1, curses.color_pair(7) | curses.A_BOLD)

    def _draw_category_tabs(self, stdscr: "curses.window", max_x: int) -> int:
        """Draws horizontal category tabs, wrapping onto new lines instead of clipping."""
        y = 1
        x = 1
        for i, cat in enumerate(self.categories):
            label = f" {cat} "
            if x + len(label) >= max_x - 1 and x > 1:
                y += 1
                x = 1
            if i == self.category_idx:
                self.safe_addstr(stdscr, y, x, label, attr=curses.color_pair(5) | curses.A_BOLD)
            else:
                self.safe_addstr(stdscr, y, x, label, attr=curses.color_pair(1))
            x += len(label) + 1

        if self.search_query:
            q_str = f" [Search: '{self.search_query}'] "
            if x + len(q_str) < max_x - 1:
                self.safe_addstr(stdscr, y, max_x - len(q_str) - 1, q_str, attr=curses.color_pair(3) | curses.A_BOLD)
            else:
                y += 1
                self.safe_addstr(stdscr, y, 1, q_str, attr=curses.color_pair(3) | curses.A_BOLD)

        return y

    def _draw_bindings_list(self, stdscr: "curses.window", start_y: int, max_y: int, max_x: int) -> None:
        """Renders the main table of keybindings with dynamic vertical offset."""
        list_height = max(2, max_y - start_y - 8)

        # Table Header
        hdr_key = "KEY SHORTCUT"
        hdr_action = "ACTION"
        hdr_type = "TYPE"
        hdr_cat = "CATEGORY"

        key_w = 26
        type_w = 12
        cat_w = 22
        action_w = max(10, max_x - key_w - type_w - cat_w - 4)

        header = f" {hdr_key:<{key_w}} {hdr_action:<{action_w}} {hdr_type:<{type_w}} {hdr_cat}"
        self.safe_addstr(stdscr, start_y, 0, header.ljust(max_x - 1), max_x - 1, curses.A_UNDERLINE | curses.color_pair(8))

        if not self.filtered_bindings:
            self.safe_addstr(stdscr, start_y + 2, 4, "No keybindings match the active category / search filter.", attr=curses.A_DIM)
            return

        # Adjust scroll offset
        if self.selected_idx < self.scroll_offset:
            self.scroll_offset = self.selected_idx
        elif self.selected_idx >= self.scroll_offset + list_height:
            self.scroll_offset = self.selected_idx - list_height + 1

        for i in range(list_height):
            idx = self.scroll_offset + i
            if idx >= len(self.filtered_bindings):
                break

            b = self.filtered_bindings[idx]
            y = start_y + 1 + i
            is_selected = (idx == self.selected_idx)

            k_str = b.display_key[:key_w - 1]
            act_str = b.action[:action_w - 1]
            
            b_type = "Disabled" if b.is_disabled else ("Custom" if b.is_custom else "Default")
            cat_str = b.category[:cat_w - 1]

            row_str = f" {k_str:<{key_w}} {act_str:<{action_w}} {b_type:<{type_w}} {cat_str}"

            if is_selected:
                self.safe_addstr(stdscr, y, 0, row_str.ljust(max_x - 1), max_x - 1, curses.color_pair(5) | curses.A_BOLD)
            else:
                # Key
                self.safe_addstr(stdscr, y, 1, k_str, attr=curses.color_pair(1) | curses.A_BOLD)

                # Action
                self.safe_addstr(stdscr, y, key_w + 2, act_str, max_len=action_w, attr=curses.color_pair(2))

                # Type badge
                type_color = curses.color_pair(3) if b.is_custom else curses.color_pair(8)
                if b.is_disabled:
                    type_color = curses.color_pair(4)
                self.safe_addstr(stdscr, y, key_w + action_w + 3, b_type, attr=type_color)

                # Category
                self.safe_addstr(stdscr, y, key_w + action_w + type_w + 4, cat_str, max_len=max(0, max_x - (key_w + action_w + type_w + 5)), attr=curses.color_pair(6))

    def _draw_preview_pane(self, stdscr: "curses.window", max_y: int, max_x: int) -> None:
        """Renders the detail inspector pane at the bottom."""
        pane_y = max_y - 6
        self.safe_addstr(stdscr, pane_y, 0, "─" * (max_x - 1), attr=curses.color_pair(8))

        if not self.filtered_bindings or self.selected_idx >= len(self.filtered_bindings):
            return

        b = self.filtered_bindings[self.selected_idx]

        # Line 1: Key + Description
        desc = b.description or "No description available"
        self.safe_addstr(stdscr, pane_y + 1, 2, f"Key: {b.display_key}", attr=curses.color_pair(1) | curses.A_BOLD)
        self.safe_addstr(win=stdscr, y=pane_y + 1, x=28, text=f"Description: {desc}", max_len=max(0, max_x - 30))

        # Line 2: Action Signature / Command
        self.safe_addstr(stdscr, pane_y + 2, 2, f"Action: {b.action}", max_len=max(0, max_x - 4), attr=curses.color_pair(2))

        # Line 3: Origin & Conflicts
        src = f"Source: {b.file_path}:{b.line_number}" if b.file_path else "Source: Kitty Defaults"
        self.safe_addstr(stdscr, pane_y + 3, 2, src, max_len=36, attr=curses.A_DIM)

        # Check if there is a conflict for this key
        matching_conflicts = [c for c in self.conflicts if c.key == b.key]
        if matching_conflicts:
            c = matching_conflicts[0]
            self.safe_addstr(stdscr, pane_y + 3, 40, f"⚠️ Warning: {c.message}", max_len=max(0, max_x - 42), attr=curses.color_pair(4) | curses.A_BOLD)

    def _draw_status_bar(self, stdscr: "curses.window", max_y: int, max_x: int) -> None:
        """Renders the bottom action bar."""
        bar_y = max_y - 1
        shortcuts = " [/] Search  [a] Add  [e] Edit  [d] Delete  [p] Presets  [x] Export  [r] Reload  [?] Help  [q] Quit "
        self.safe_addstr(stdscr, bar_y, 0, shortcuts.ljust(max_x - 1), max_x - 1, curses.color_pair(7))

        # Status message on line above status bar
        if self.status_message:
            self.safe_addstr(stdscr, max_y - 2, 2, f"ℹ {self.status_message}".ljust(max_x - 4), max_x - 4, curses.color_pair(3))

    # --- Modals and Dialogs ---

    def _modal_search(self, stdscr: "curses.window") -> None:
        """Opens modal search input box with full cursor navigation."""
        max_y, max_x = stdscr.getmaxyx()
        win_h, win_w = 5, min(60, max_x - 4)
        win_y, win_x = (max_y - win_h) // 2, (max_x - win_w) // 2

        win = curses.newwin(win_h, win_w, win_y, win_x)
        win.box()
        self.safe_addstr(win, 0, 2, " Search Keybindings ", attr=curses.color_pair(1) | curses.A_BOLD)
        self.safe_addstr(win, 1, 2, "Type query (Enter: Search, Esc: Cancel, Arrows: Edit):")
        self.safe_addstr(win, 2, 2, "> ")
        win.refresh()

        try:
            query = prompt_text_input(win, 2, 4, win_w - 6, self.search_query)
            if query is not None:
                self.search_query = query
                if query:
                    self.category_idx = 0
                self._apply_filters()
                self.status_message = f"Search filter applied: '{query}' ({len(self.filtered_bindings)} match{'es' if len(self.filtered_bindings) != 1 else ''})" if query else "Search cleared."
        except Exception:
            pass

    def _modal_add_edit(self, stdscr: "curses.window", is_edit: bool = False) -> None:
        """Interactive modal dialog to add or edit a keybinding via direct text typing."""
        target_b = (
            self.filtered_bindings[self.selected_idx]
            if (is_edit and self.filtered_bindings and 0 <= self.selected_idx < len(self.filtered_bindings))
            else None
        )

        default_key = target_b.key if target_b else ""
        default_action = target_b.action if target_b else ""
        default_mode = (target_b.mode or "") if target_b else ""

        max_y, max_x = stdscr.getmaxyx()
        win_h, win_w = 14, min(70, max_x - 4)
        win_y, win_x = (max_y - win_h) // 2, (max_x - win_w) // 2

        win = curses.newwin(win_h, win_w, win_y, win_x)
        win.box()

        title = " Edit Keybinding " if is_edit else " Add New Keybinding "
        self.safe_addstr(win, 0, 2, title, attr=curses.color_pair(3) | curses.A_BOLD)

        self.safe_addstr(win, 2, 2, "1. Key Combination (e.g. ctrl+shift+t, alt+enter, ctrl+b>c):")
        self.safe_addstr(win, 5, 2, "2. Action Command (e.g. new_window, toggle_layout stack):")
        self.safe_addstr(win, 8, 2, "3. Key Mode (Optional, e.g. resize, tmux, or leave blank):")
        self.safe_addstr(win, 11, 2, "[Enter: Next/Save | Esc: Cancel | Arrows: Move Cursor]")
        win.refresh()

        try:
            # Field 1: Key
            key_in = prompt_text_input(win, 3, 4, win_w - 8, default_key)
            if key_in is None:
                self.status_message = "Add/Edit cancelled."
                return

            if not key_in:
                self.status_message = "Operation cancelled: Key combination cannot be empty."
                return

            # Field 2: Action Command
            action_in = prompt_text_input(win, 6, 4, win_w - 8, default_action)
            if action_in is None:
                self.status_message = "Add/Edit cancelled."
                return

            if not action_in:
                self.status_message = "Operation cancelled: Action command cannot be empty."
                return

            # Field 3: Key Mode
            mode_in = prompt_text_input(win, 9, 4, win_w - 8, default_mode)
            if mode_in is None:
                self.status_message = "Add/Edit cancelled."
                return

            norm_k = normalize_key(key_in)
            self.writer.add_or_update_binding(norm_k, action_in, mode=mode_in or None)
            self.reload_data()
            self.status_message = f"✅ Saved keybinding: {norm_k} -> {action_in}"

        except Exception as e:
            self.status_message = f"Error saving binding: {e}"

    def _modal_delete(self, stdscr: "curses.window") -> None:
        """Confirm and delete/unbind the selected keybinding."""
        if not self.filtered_bindings or self.selected_idx >= len(self.filtered_bindings):
            return

        b = self.filtered_bindings[self.selected_idx]
        max_y, max_x = stdscr.getmaxyx()
        win_h, win_w = 8, min(65, max_x - 4)
        win_y, win_x = (max_y - win_h) // 2, (max_x - win_w) // 2

        win = curses.newwin(win_h, win_w, win_y, win_x)
        win.box()
        self.safe_addstr(win, 0, 2, " Confirm Unbind / Remove ", attr=curses.color_pair(4) | curses.A_BOLD)

        if b.is_custom and not b.is_disabled:
            self.safe_addstr(win, 2, 2, f"Remove custom mapping '{b.key}' ({b.action})?")
            self.safe_addstr(win, 3, 2, "This will remove the line from your kitty.conf.")
            self.safe_addstr(win, 5, 2, "Press [y/Enter] to remove, [Esc] to cancel.")
        elif b.is_disabled:
            self.safe_addstr(win, 2, 2, f"Re-enable key '{b.key}'?")
            self.safe_addstr(win, 3, 2, "This removes 'no_op' from kitty.conf (restoring default).")
            self.safe_addstr(win, 5, 2, "Press [y/Enter] to restore, [Esc] to cancel.")
        else:
            # Default built-in keybinding
            self.safe_addstr(win, 2, 2, f"Disable built-in key '{b.key}' ({b.action})?")
            self.safe_addstr(win, 3, 2, "Adds 'map " + b.key + " no_op' to kitty.conf to unbind it.")
            self.safe_addstr(win, 5, 2, "Press [y/Enter] to disable (no_op), [Esc] to cancel.")

        win.refresh()

        ch = win.getch()
        if ch in [ord("y"), ord("Y"), 10, 13]:
            if b.is_custom and not b.is_disabled:
                self.writer.remove_binding(b.key, mode=b.mode, comment_out=True)
                self.reload_data()
                self.status_message = f"🗑️ Removed custom mapping: {b.key}"
            elif b.is_disabled:
                self.writer.remove_binding(b.key, mode=b.mode, comment_out=False)
                self.reload_data()
                self.status_message = f"✨ Restored default for key: {b.key}"
            else:
                self.writer.disable_binding(b.key, mode=b.mode)
                self.reload_data()
                self.status_message = f"🚫 Disabled built-in key: {b.key} (mapped to no_op)"
        else:
            self.status_message = "Delete cancelled."

    def _modal_presets(self, stdscr: "curses.window") -> None:
        """Select and apply keybinding presets."""
        presets = self.preset_mgr.list_presets()
        max_y, max_x = stdscr.getmaxyx()
        win_h, win_w = min(16, max_y - 4), min(70, max_x - 4)
        win_y, win_x = (max_y - win_h) // 2, (max_x - win_w) // 2

        win = curses.newwin(win_h, win_w, win_y, win_x)
        p_idx = 0

        while True:
            win.erase()
            win.box()
            self.safe_addstr(win, 0, 2, " Keybinding Presets ", attr=curses.color_pair(3) | curses.A_BOLD)

            for i, p in enumerate(presets):
                y = 2 + i
                if y >= win_h - 2:
                    break
                is_sel = (i == p_idx)
                line = f" {p.name:<20} - {p.description}"[:win_w - 4]
                if is_sel:
                    self.safe_addstr(win, y, 2, line.ljust(win_w - 4), attr=curses.color_pair(5) | curses.A_BOLD)
                else:
                    self.safe_addstr(win, y, 2, line)

            self.safe_addstr(win, win_h - 2, 2, "[Enter] Apply Preset  [Esc] Cancel")
            win.refresh()

            ch = win.getch()
            if ch in [curses.KEY_UP, ord("k")] and p_idx > 0:
                p_idx -= 1
            elif ch in [curses.KEY_DOWN, ord("j")] and p_idx < len(presets) - 1:
                p_idx += 1
            elif ch in [10, 13]:  # Apply
                chosen = presets[p_idx]
                self.preset_mgr.apply_preset(chosen.id, self.writer.target_file)
                self.reload_data()
                self.status_message = f"✨ Successfully applied preset '{chosen.name}'!"
                break
            elif ch in [ord("q"), 27]:
                break

    def _modal_export(self, stdscr: "curses.window") -> None:
        """Export cheatsheet dialog."""
        max_y, max_x = stdscr.getmaxyx()
        win_h, win_w = 10, min(65, max_x - 4)
        win_y, win_x = (max_y - win_h) // 2, (max_x - win_w) // 2

        win = curses.newwin(win_h, win_w, win_y, win_x)
        win.box()
        self.safe_addstr(win, 0, 2, " Export Keybindings Reference ", attr=curses.color_pair(1) | curses.A_BOLD)

        self.safe_addstr(win, 2, 2, "Choose export format:")
        self.safe_addstr(win, 3, 4, "[1] Markdown Cheatsheet (kitty-keybindings.md)")
        self.safe_addstr(win, 4, 4, "[2] Interactive HTML Page (kitty-keybindings.html)")
        self.safe_addstr(win, 5, 4, "[3] Machine Readable JSON (kitty-keybindings.json)")
        self.safe_addstr(win, 7, 2, "Press 1, 2, 3 or Esc to cancel.")
        win.refresh()

        ch = win.getch()
        out_dir = Path.cwd()
        if ch == ord("1"):
            content = export_markdown(self.all_bindings, self.conflicts)
            out_file = out_dir / "kitty-keybindings.md"
            out_file.write_text(content, encoding="utf-8")
            self.status_message = f"📄 Exported Markdown: {out_file.name}"
        elif ch == ord("2"):
            content = export_html(self.all_bindings, self.conflicts)
            out_file = out_dir / "kitty-keybindings.html"
            out_file.write_text(content, encoding="utf-8")
            self.status_message = f"🌐 Exported HTML Cheatsheet: {out_file.name}"
        elif ch == ord("3"):
            content = export_json(self.all_bindings, self.conflicts)
            out_file = out_dir / "kitty-keybindings.json"
            out_file.write_text(content, encoding="utf-8")
            self.status_message = f"📦 Exported JSON: {out_file.name}"

    def _modal_help(self, stdscr: "curses.window") -> None:
        """Help dialog showing all navigation and features."""
        max_y, max_x = stdscr.getmaxyx()
        win_h, win_w = min(18, max_y - 2), min(72, max_x - 4)
        win_y, win_x = (max_y - win_h) // 2, (max_x - win_w) // 2

        win = curses.newwin(win_h, win_w, win_y, win_x)
        win.box()
        self.safe_addstr(win, 0, 2, " Kitty Keybindings Manager Help ", attr=curses.color_pair(1) | curses.A_BOLD)

        help_lines = [
            ("j / Down, k / Up", "Navigate list up/down"),
            ("h / Left, l / Right, Tab", "Switch Category tabs"),
            ("/ (Slash)", "Live Search key combinations or actions"),
            ("a / +", "Add new keybinding (type key shortcut & command)"),
            ("e / Enter", "Edit selected keybinding"),
            ("d / Delete", "Unbind / Delete selected keybinding"),
            ("p", "Preset Manager (Tmux, Vim, i3, macOS, Default)"),
            ("x", "Export Cheatsheet (Markdown, HTML, JSON)"),
            ("r", "Reload Kitty configuration"),
            ("q / Esc", "Clear search or Exit TUI"),
        ]

        for i, (key_label, desc) in enumerate(help_lines):
            y = 2 + i
            if y >= win_h - 2:
                break
            self.safe_addstr(win, y, 3, f"{key_label:<26}", attr=curses.color_pair(3) | curses.A_BOLD)
            self.safe_addstr(win, y, 30, desc)

        self.safe_addstr(win, win_h - 2, 2, "Press any key to close this help window.")
        win.refresh()
        win.getch()
