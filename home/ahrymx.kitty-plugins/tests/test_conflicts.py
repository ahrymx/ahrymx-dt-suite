"""
Unit tests for keybinding conflicts and validation detector.
"""

import unittest

from keybindings.conflicts import ConflictDetector, ConflictSeverity, ConflictType
from keybindings.parser import Binding


class TestConflictDetector(unittest.TestCase):
    def test_duplicate_detection(self):
        b1 = Binding(key="ctrl+shift+n", action="new_window", is_custom=True, file_path="kitty.conf", line_number=1)
        b2 = Binding(key="ctrl+shift+n", action="new_os_window", is_custom=True, file_path="kitty.conf", line_number=5)

        detector = ConflictDetector([b1, b2])
        conflicts = detector.analyze()

        dup_conflicts = [c for c in conflicts if c.conflict_type == ConflictType.DUPLICATE]
        self.assertEqual(len(dup_conflicts), 1)
        self.assertEqual(dup_conflicts[0].severity, ConflictSeverity.ERROR)
        self.assertEqual(dup_conflicts[0].key, "ctrl+shift+n")

    def test_chord_shadow_detection(self):
        b1 = Binding(key="ctrl+a", action="new_window", is_custom=True)
        b2 = Binding(key="ctrl+a>c", action="new_tab", is_custom=True)

        detector = ConflictDetector([b1, b2])
        conflicts = detector.analyze()

        shadow_conflicts = [c for c in conflicts if c.conflict_type == ConflictType.SHADOW]
        self.assertEqual(len(shadow_conflicts), 1)
        self.assertEqual(shadow_conflicts[0].key, "ctrl+a")

    def test_terminal_collision_warning(self):
        b1 = Binding(key="ctrl+c", action="new_window", is_custom=True)

        detector = ConflictDetector([b1])
        conflicts = detector.analyze()

        term_conflicts = [c for c in conflicts if c.conflict_type == ConflictType.TERMINAL_COLLISION]
        self.assertEqual(len(term_conflicts), 1)
        self.assertEqual(term_conflicts[0].key, "ctrl+c")

    def test_safe_ctrl_c_exception(self):
        b1 = Binding(key="ctrl+c", action="copy_and_clear_or_interrupt", is_custom=True)
        detector = ConflictDetector([b1])
        conflicts = detector.analyze()

        term_conflicts = [c for c in conflicts if c.conflict_type == ConflictType.TERMINAL_COLLISION]
        self.assertEqual(len(term_conflicts), 0)

    def test_invalid_action_warning(self):
        b1 = Binding(key="ctrl+shift+z", action="not_a_real_kitty_action", is_custom=True)
        detector = ConflictDetector([b1])
        conflicts = detector.analyze()

        invalid_conflicts = [c for c in conflicts if c.conflict_type == ConflictType.INVALID_ACTION]
        self.assertEqual(len(invalid_conflicts), 1)


if __name__ == "__main__":
    unittest.main()
