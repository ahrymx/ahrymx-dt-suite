"""
Unit tests for CLI commands.
"""

import io
import json
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from keybindings.cli import main


class TestCLI(unittest.TestCase):
    def setUp(self):
        self.test_dir = tempfile.TemporaryDirectory()
        self.conf_path = Path(self.test_dir.name) / "kitty.conf"
        self.conf_path.write_text("map ctrl+t new_tab\n", encoding="utf-8")

    def tearDown(self):
        self.test_dir.cleanup()

    def test_cli_list_json(self):
        stdout = io.StringIO()
        with patch("sys.stdout", stdout):
            ret = main(["--config", str(self.conf_path), "list", "--json"])
        self.assertEqual(ret, 0)
        data = json.loads(stdout.getvalue())
        self.assertIn("bindings", data)

    def test_cli_search(self):
        stdout = io.StringIO()
        with patch("sys.stdout", stdout):
            ret = main(["--config", str(self.conf_path), "search", "new_tab"])
        self.assertEqual(ret, 0)
        self.assertIn("new_tab", stdout.getvalue())

    def test_cli_add_and_remove(self):
        # Add
        ret = main(["--config", str(self.conf_path), "add", "ctrl+shift+z", "toggle_layout stack"])
        self.assertEqual(ret, 0)
        content = self.conf_path.read_text(encoding="utf-8")
        self.assertIn("ctrl+shift+z toggle_layout stack", content)

        # Remove
        ret = main(["--config", str(self.conf_path), "remove", "ctrl+shift+z"])
        self.assertEqual(ret, 0)
        content_after = self.conf_path.read_text(encoding="utf-8")
        self.assertIn("# [Unbound]", content_after)

    def test_cli_presets_list(self):
        stdout = io.StringIO()
        with patch("sys.stdout", stdout):
            ret = main(["--config", str(self.conf_path), "presets", "list"])
        self.assertEqual(ret, 0)
        self.assertIn("tmux", stdout.getvalue())


if __name__ == "__main__":
    unittest.main()
