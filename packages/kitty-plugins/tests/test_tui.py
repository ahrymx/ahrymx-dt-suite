"""
Unit tests for KeybindingsTUI methods, filtering, and modals.
"""

import curses
import tempfile
import unittest
from pathlib import Path
from unittest.mock import MagicMock, patch

from keybindings.tui import KeybindingsTUI, prompt_text_input


class TestTUI(unittest.TestCase):
    def setUp(self):
        self.test_dir = tempfile.TemporaryDirectory()
        self.conf_path = Path(self.test_dir.name) / "kitty.conf"
        self.conf_path.write_text(
            "map ctrl+t new_tab\nmap ctrl+shift+enter launch --cwd=current\n",
            encoding="utf-8",
        )
        self.tui = KeybindingsTUI(self.conf_path)

    def tearDown(self):
        self.test_dir.cleanup()

    def test_filter_by_category(self):
        self.tui.category_idx = self.tui.categories.index("Tab Management")
        self.tui._apply_filters()
        for b in self.tui.filtered_bindings:
            self.assertEqual(b.category, "Tab Management")

    def test_filter_by_search_query(self):
        self.tui.category_idx = 0  # All
        self.tui.search_query = "launch"
        self.tui._apply_filters()
        self.assertGreater(len(self.tui.filtered_bindings), 0)
        for b in self.tui.filtered_bindings:
            self.assertIn("launch", f"{b.key} {b.action} {b.description}".lower())

    @patch("keybindings.tui.prompt_text_input")
    @patch("curses.color_pair", return_value=0)
    def test_modal_add_edit_new_binding(self, mock_cp, mock_prompt):
        mock_win = MagicMock()
        mock_win.getmaxyx.return_value = (30, 100)
        mock_prompt.side_effect = [
            "ctrl+alt+t",          # key
            "new_tab_with_cwd",    # action
            "",                    # mode
        ]

        with patch("curses.newwin", return_value=mock_win):
            self.tui._modal_add_edit(mock_win, is_edit=False)

        # Verify new binding was added to conf
        content = self.conf_path.read_text(encoding="utf-8")
        self.assertIn("ctrl+alt+t", content)
        self.assertIn("new_tab_with_cwd", content)

    @patch("keybindings.tui.prompt_text_input")
    @patch("curses.color_pair", return_value=0)
    def test_modal_add_edit_existing_binding(self, mock_cp, mock_prompt):
        self.tui.selected_idx = 0
        mock_win = MagicMock()
        mock_win.getmaxyx.return_value = (30, 100)
        mock_prompt.side_effect = [
            "ctrl+t",
            "new_tab_with_cwd",
            "",
        ]

        with patch("curses.newwin", return_value=mock_win):
            self.tui._modal_add_edit(mock_win, is_edit=True)

        content = self.conf_path.read_text(encoding="utf-8")
        self.assertIn("ctrl+t", content)

    @patch("curses.color_pair", return_value=0)
    def test_modal_delete_custom(self, mock_cp):
        # Select custom binding ctrl+t
        self.tui.category_idx = self.tui.categories.index("Custom Only")
        self.tui._apply_filters()
        self.tui.selected_idx = 0
        mock_win = MagicMock()
        mock_win.getmaxyx.return_value = (30, 100)
        mock_win.getch.return_value = ord("y")

        with patch("curses.newwin", return_value=mock_win):
            self.tui._modal_delete(mock_win)
        self.assertIn("Removed custom mapping", self.tui.status_message)

    @patch("curses.color_pair", return_value=0)
    def test_modal_delete_default_disables_with_noop(self, mock_cp):
        # Search for ctrl+shift+s (Default binding)
        self.tui.category_idx = 0
        self.tui.search_query = "ctrl+shift+s"
        self.tui._apply_filters()
        self.tui.selected_idx = 0

        mock_win = MagicMock()
        mock_win.getmaxyx.return_value = (30, 100)
        mock_win.getch.return_value = ord("y")

        with patch("curses.newwin", return_value=mock_win):
            self.tui._modal_delete(mock_win)

        self.assertIn("Disabled built-in key", self.tui.status_message)
        content = self.conf_path.read_text(encoding="utf-8")
        self.assertIn("ctrl+shift+s no_op", content)

    def test_prompt_text_input_with_arrow_keys(self):
        mock_win = MagicMock()
        mock_win.getmaxyx.return_value = (10, 50)
        # Type "ab", Left arrow (KEY_LEFT), "x", Enter
        mock_win.getch.side_effect = [
            ord("a"),
            ord("b"),
            curses.KEY_LEFT,
            ord("x"),
            10,  # Enter
        ]

        res = prompt_text_input(mock_win, 0, 0, 40, "")
        # Cursor moved left before "b", so inserting "x" produces "axb"
        self.assertEqual(res, "axb")

    def test_prompt_text_input_escape_cancels(self):
        mock_win = MagicMock()
        mock_win.getmaxyx.return_value = (10, 50)
        # Type 'a', then press Escape (27), then getch returns -1 for nodelay
        mock_win.getch.side_effect = [
            ord("a"),
            27,  # Escape
            -1,  # nodelay poll -> no trailing sequence
        ]

        res = prompt_text_input(mock_win, 0, 0, 40, "")
        # Pressing Escape cancels and returns None
        self.assertIsNone(res)


if __name__ == "__main__":
    unittest.main()
