"""
Unit tests for Kitty actions catalog and categorization.
"""

import unittest

from keybindings.actions import (
    ACTION_CATALOG,
    CATEGORY_CLIPBOARD,
    CATEGORY_HINTS,
    CATEGORY_WINDOW,
    get_action_info,
)


class TestActions(unittest.TestCase):
    def test_catalog_contains_standard_actions(self):
        self.assertIn("new_window", ACTION_CATALOG)
        self.assertIn("new_tab", ACTION_CATALOG)
        self.assertIn("copy_to_clipboard", ACTION_CATALOG)
        self.assertIn("next_layout", ACTION_CATALOG)
        self.assertIn("load_config_file", ACTION_CATALOG)

    def test_get_action_info_builtin(self):
        info = get_action_info("new_window")
        self.assertEqual(info.name, "new_window")
        self.assertEqual(info.category, CATEGORY_WINDOW)

    def test_get_action_info_kitten(self):
        info = get_action_info("kitten hints --type path")
        self.assertEqual(info.category, CATEGORY_HINTS)
        self.assertIn("hints", info.description.lower())

    def test_get_action_info_clipboard(self):
        info = get_action_info("copy_to_clipboard")
        self.assertEqual(info.category, CATEGORY_CLIPBOARD)


if __name__ == "__main__":
    unittest.main()
