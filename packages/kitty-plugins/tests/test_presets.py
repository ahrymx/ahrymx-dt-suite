"""
Unit tests for Presets Manager.
"""

import tempfile
import unittest
from pathlib import Path
from keybindings.presets import PresetManager, PRESETS_CATALOG


class TestPresetManager(unittest.TestCase):
    def setUp(self):
        self.test_dir = tempfile.TemporaryDirectory()
        self.cfg_dir = Path(self.test_dir.name)
        self.mgr = PresetManager(self.cfg_dir)

    def tearDown(self):
        self.test_dir.cleanup()

    def test_list_builtin_presets(self):
        presets = self.mgr.list_presets()
        preset_ids = [p.id for p in presets]
        self.assertIn("tmux", preset_ids)
        self.assertIn("vim_nav", preset_ids)
        self.assertIn("i3_sway", preset_ids)
        self.assertIn("macos", preset_ids)

    def test_apply_preset(self):
        target_conf = self.cfg_dir / "kitty.conf"
        target_conf.write_text("# Base config\n", encoding="utf-8")

        success = self.mgr.apply_preset("tmux", target_file=target_conf)
        self.assertTrue(success)

        content = target_conf.read_text(encoding="utf-8")
        self.assertIn("ctrl+b>c", content)
        self.assertIn("ctrl+b>%", content)

    def test_export_current_as_preset(self):
        source_conf = self.cfg_dir / "kitty.conf"
        source_conf.write_text("map ctrl+shift+z toggle_layout stack\n", encoding="utf-8")

        out_path = self.mgr.export_current_as_preset(
            preset_id="custom_zoom",
            name="Custom Zoom Preset",
            description="Toggle zoom layout",
            source_file=source_conf,
        )

        self.assertTrue(out_path.exists())
        saved_text = out_path.read_text(encoding="utf-8")
        self.assertIn("map ctrl+shift+z toggle_layout stack", saved_text)


if __name__ == "__main__":
    unittest.main()
