"""
Unit tests for cheatsheet exporters (Markdown, HTML, JSON, Text).
"""

import json
import unittest

from keybindings.exporter import export_html, export_json, export_markdown, export_text_table
from keybindings.parser import Binding


class TestExporter(unittest.TestCase):
    def setUp(self):
        self.bindings = [
            Binding(key="ctrl+shift+c", action="copy_to_clipboard", category="Clipboard & Selection", description="Copy text", is_default=True),
            Binding(key="ctrl+shift+enter", action="new_window_with_cwd", category="Window Management", description="New window in cwd", is_custom=True),
            Binding(key="ctrl+shift+w", action="no_op", category="Window Management", description="Disabled close", is_disabled=True),
        ]

    def test_export_markdown(self):
        md = export_markdown(self.bindings)
        self.assertIn("# 🐱 Kitty Keybindings Cheatsheet", md)
        self.assertIn("copy_to_clipboard", md)
        self.assertIn("new_window_with_cwd", md)
        self.assertIn("⚡ Custom", md)
        self.assertIn("🚫 Disabled", md)

    def test_export_html(self):
        html = export_html(self.bindings)
        self.assertIn("<!DOCTYPE html>", html)
        self.assertIn("Kitty Keybindings Reference", html)
        self.assertIn("copy_to_clipboard", html)
        self.assertIn("<table", html)
        self.assertIn("searchInput", html)

    def test_export_json(self):
        json_str = export_json(self.bindings)
        data = json.loads(json_str)
        self.assertIn("metadata", data)
        self.assertIn("bindings", data)
        self.assertEqual(data["metadata"]["total_count"], 3)
        self.assertEqual(len(data["bindings"]), 3)

    def test_export_text_table(self):
        table = export_text_table(self.bindings)
        self.assertIn("KEY COMBINATION", table)
        self.assertIn("copy_to_clipboard", table)


if __name__ == "__main__":
    unittest.main()
