"""
Unit tests for keybindings parser, normalizer, and config writer.
"""

import tempfile
import unittest
from pathlib import Path

from keybindings.parser import (
    Binding,
    ConfigParser,
    ConfigWriter,
    normalize_key,
    normalize_single_chord,
)


class TestKeyNormalizer(unittest.TestCase):
    def test_single_key_normalization(self):
        self.assertEqual(normalize_single_chord("ctrl+shift+c"), "ctrl+shift+c")
        self.assertEqual(normalize_single_chord("shift+ctrl+c"), "ctrl+shift+c")
        self.assertEqual(normalize_single_chord("SHIFT+CTRL+C"), "ctrl+shift+c")
        self.assertEqual(normalize_single_chord("alt+ctrl+t"), "ctrl+alt+t")

    def test_modifier_aliases(self):
        self.assertEqual(normalize_single_chord("control+c"), "ctrl+c")
        self.assertEqual(normalize_single_chord("option+t"), "alt+t")
        self.assertEqual(normalize_single_chord("opt+t"), "alt+t")
        self.assertEqual(normalize_single_chord("command+q"), "cmd+q")
        self.assertEqual(normalize_single_chord("win+e"), "super+e")
        self.assertEqual(normalize_single_chord("meta+f"), "super+f")

    def test_chord_normalization(self):
        self.assertEqual(normalize_key("ctrl+b > c"), "ctrl+b>c")
        self.assertEqual(normalize_key("shift+ctrl+p > f"), "ctrl+shift+p>f")
        self.assertEqual(normalize_key("ctrl+a > ctrl+b > c"), "ctrl+a>ctrl+b>c")

    def test_bracket_and_symbol_aliases(self):
        self.assertEqual(normalize_single_chord("ctrl+leftbracket"), "ctrl+[")
        self.assertEqual(normalize_single_chord("ctrl+bracketleft"), "ctrl+[")
        self.assertEqual(normalize_single_chord("ctrl+rightbracket"), "ctrl+]")
        self.assertEqual(normalize_single_chord("ctrl+shift+leftbracket"), "ctrl+shift+[")
        self.assertEqual(normalize_single_chord("ctrl+shift+["), "ctrl+shift+[")

    def test_caret_notation_conversion(self):
        self.assertEqual(normalize_single_chord("^c"), "ctrl+c")
        self.assertEqual(normalize_single_chord("^t"), "ctrl+t")
        self.assertEqual(normalize_single_chord("^["), "ctrl+[")
        self.assertEqual(normalize_single_chord("^]"), "ctrl+]")
        self.assertEqual(normalize_single_chord("shift+^c"), "ctrl+shift+c")
        self.assertEqual(normalize_single_chord("shift+^["), "ctrl+shift+[")
        self.assertEqual(normalize_single_chord("^?"), "backspace")
        self.assertEqual(normalize_single_chord("^@"), "ctrl+space")


class TestSearchMatcher(unittest.TestCase):
    def test_multi_token_and_action_search(self):
        from keybindings.parser import matches_binding
        b1 = Binding(
            key="ctrl+shift+enter",
            action="new_window_with_cwd",
            category="Window Management",
            description="Open new window with current directory",
        )
        b2 = Binding(
            key="ctrl+shift+[",
            action="previous_window",
            category="Window Management",
            description="Switch focus to previous window",
        )
        b3 = Binding(
            key="ctrl+shift+t",
            action="new_tab",
            category="Tab Management",
            description="Create new tab",
        )

        # Multi-word query with spaces matching underscores in action
        self.assertTrue(matches_binding("new window", b1))
        self.assertTrue(matches_binding("window cwd", b1))
        self.assertTrue(matches_binding("new window with cwd", b1))

        # Query with key aliases
        self.assertTrue(matches_binding("leftbracket", b2))
        self.assertTrue(matches_binding("ctrl+shift+leftbracket", b2))
        self.assertTrue(matches_binding("prev window", b2))

        # Query with dashes / spaces in key
        self.assertTrue(matches_binding("ctrl-shift-t", b3))
        self.assertTrue(matches_binding("ctrl shift t", b3))
        self.assertTrue(matches_binding("new tab", b3))

        # Negative checks
        self.assertFalse(matches_binding("font size", b1))
        self.assertFalse(matches_binding("clipboard", b3))

    def test_specific_key_search_does_not_overmatch(self):
        from keybindings.parser import matches_binding
        b_enter = Binding(key="ctrl+shift+enter", action="new_window", description="Open window in stack")
        b_t = Binding(key="ctrl+shift+t", action="new_tab", description="Create new tab in session")
        b_s = Binding(key="ctrl+shift+s", action="show_scrollback", description="Browse scrollback buffer")

        # Searching for "ctrl+shift+s" MUST only match b_s, and NOT b_enter or b_t even though they have ctrl/shift and 's' in description!
        self.assertTrue(matches_binding("ctrl+shift+s", b_s))
        self.assertFalse(matches_binding("ctrl+shift+s", b_enter))
        self.assertFalse(matches_binding("ctrl+shift+s", b_t))

        # Searching for "ctrl+shift+t"
        self.assertTrue(matches_binding("ctrl+shift+t", b_t))
        self.assertFalse(matches_binding("ctrl+shift+t", b_s))
        self.assertFalse(matches_binding("ctrl+shift+t", b_enter))


class TestConfigParser(unittest.TestCase):
    def setUp(self):
        self.test_dir = tempfile.TemporaryDirectory()
        self.conf_path = Path(self.test_dir.name) / "kitty.conf"

    def tearDown(self):
        self.test_dir.cleanup()

    def test_parse_simple_config(self):
        content = """
# Test Kitty Config
map ctrl+shift+enter new_window_with_cwd
map ctrl+shift+t new_tab
map --mode resize h resize_window narrower
map ctrl+shift+w no_op
"""
        self.conf_path.write_text(content, encoding="utf-8")
        parser = ConfigParser(self.conf_path)
        bindings = parser.parse_file(self.conf_path)

        self.assertEqual(len(bindings), 4)

        b0 = bindings[0]
        self.assertEqual(b0.key, "ctrl+shift+enter")
        self.assertEqual(b0.action, "new_window_with_cwd")
        self.assertTrue(b0.is_custom)
        self.assertFalse(b0.is_disabled)

        b2 = bindings[2]
        self.assertEqual(b2.mode, "resize")
        self.assertEqual(b2.key, "h")
        self.assertEqual(b2.action, "resize_window narrower")

        b3 = bindings[3]
        self.assertTrue(b3.is_disabled)

    def test_parse_includes(self):
        inc_path = Path(self.test_dir.name) / "extra.conf"
        inc_path.write_text("map alt+t new_tab\n", encoding="utf-8")

        main_content = f"include {inc_path.name}\nmap ctrl+n new_os_window\n"
        self.conf_path.write_text(main_content, encoding="utf-8")

        parser = ConfigParser(self.conf_path)
        bindings = parser.parse_file(self.conf_path)

        keys = [b.key for b in bindings]
        self.assertIn("alt+t", keys)
        self.assertIn("ctrl+n", keys)

    def test_load_all_bindings_merges_defaults(self):
        self.conf_path.write_text("map ctrl+shift+enter launch --cwd=current\n", encoding="utf-8")
        parser = ConfigParser(self.conf_path)
        all_b = parser.load_all_bindings()

        # Check that default count is large and custom override replaced the default action
        self.assertGreater(len(all_b), 30)
        found = [b for b in all_b if b.key == "ctrl+shift+enter"]
        self.assertEqual(len(found), 1)
        self.assertEqual(found[0].action, "launch --cwd=current")
        self.assertTrue(found[0].is_custom)


class TestConfigWriter(unittest.TestCase):
    def setUp(self):
        self.test_dir = tempfile.TemporaryDirectory()
        self.conf_path = Path(self.test_dir.name) / "kitty.conf"
        self.conf_path.write_text("# Initial config\nmap ctrl+t new_tab\n", encoding="utf-8")
        self.writer = ConfigWriter(self.conf_path)

    def tearDown(self):
        self.test_dir.cleanup()

    def test_add_new_binding(self):
        self.writer.add_or_update_binding("ctrl+shift+n", "new_os_window")
        content = self.conf_path.read_text(encoding="utf-8")
        self.assertIn("map ctrl+shift+n new_os_window", content)

    def test_update_existing_binding(self):
        self.writer.add_or_update_binding("ctrl+t", "new_tab_with_cwd")
        content = self.conf_path.read_text(encoding="utf-8")
        self.assertIn("map ctrl+t new_tab_with_cwd", content)
        self.assertEqual(content.count("ctrl+t"), 1)

    def test_remove_binding(self):
        self.writer.remove_binding("ctrl+t", comment_out=True)
        content = self.conf_path.read_text(encoding="utf-8")
        self.assertIn("# [Unbound] map ctrl+t new_tab", content)

    def test_disable_binding(self):
        self.writer.disable_binding("ctrl+t")
        content = self.conf_path.read_text(encoding="utf-8")
        self.assertIn("map ctrl+t no_op", content)


if __name__ == "__main__":
    unittest.main()
