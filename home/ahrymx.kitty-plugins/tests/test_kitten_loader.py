"""
The kitten loaded the way kitty loads it.

kitty does not import a custom kitten. It reads keybindings.py, compiles it
under its path, puts that directory on sys.path, and exec's it in a dict that
holds only ``__name__ = "kitten"`` -- no ``__file__``. Imported as a module or
run as a script the kitten has a ``__file__``, so only this route showed the
NameError Ctrl+Shift+K raised on a fresh machine.

Mutant measured: PLUGIN_DIR read from ``Path(__file__)`` again turns both
tests red with NameError.
"""

import os
import sys
import tempfile
import unittest
from pathlib import Path

KITTEN = Path(__file__).resolve().parent.parent / "keybindings.py"


def load_like_kitty(path: Path) -> dict:
    """kitty's import_kitten_main_module for a path ending in .py."""
    saved = list(sys.path)
    try:
        sys.path.insert(0, str(path.parent))
        code = compile(path.read_text(encoding="utf-8"), str(path), "exec")
        g = {"__name__": "kitten"}
        exec(code, g)
        return g
    finally:
        sys.path[:] = saved


class TestKittenLoader(unittest.TestCase):
    def test_loads_without_dunder_file(self):
        g = load_like_kitty(KITTEN)
        self.assertNotIn("__file__", g)
        self.assertTrue(callable(g["main"]))
        self.assertTrue(callable(g["handle_result"]))

    def test_finds_its_own_directory_from_elsewhere(self):
        # Run from an unrelated directory, so the plugin directory is found
        # from the compiled path and not from the working directory.
        cwd = os.getcwd()
        with tempfile.TemporaryDirectory() as elsewhere:
            os.chdir(elsewhere)
            try:
                g = load_like_kitty(KITTEN)
            finally:
                os.chdir(cwd)
        self.assertEqual(g["PLUGIN_DIR"], KITTEN.parent)


if __name__ == "__main__":
    unittest.main()
