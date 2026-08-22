"""
Conflict and validation engine for Kitty keybindings.
Detects duplicate mappings, chord shadows, shell collisions, and invalid actions.
"""

from dataclasses import dataclass, field
from enum import Enum
from typing import Dict, List, Optional, Set

from .actions import ACTION_CATALOG
from .parser import Binding, normalize_key


class ConflictSeverity(Enum):
    INFO = "info"
    WARNING = "warning"
    ERROR = "error"


class ConflictType(Enum):
    DUPLICATE = "duplicate"
    SHADOW = "shadow"
    TERMINAL_COLLISION = "terminal_collision"
    INVALID_ACTION = "invalid_action"
    UNBOUND_WARNING = "unbound_warning"


@dataclass
class Conflict:
    key: str
    conflict_type: ConflictType
    severity: ConflictSeverity
    message: str
    affected_bindings: List[Binding] = field(default_factory=list)
    suggestion: str = ""


# Critical terminal keys that should not normally be overridden unless intended
CRITICAL_TERMINAL_KEYS = {
    "ctrl+c": ("SIGINT (Interrupt program)", "Use copy_and_clear_or_interrupt instead of overriding directly"),
    "ctrl+d": ("EOF / Exit shell", "Be cautious overriding Ctrl+D"),
    "ctrl+z": ("SIGTSTP (Suspend background)", "Be cautious overriding Ctrl+Z"),
    "ctrl+l": ("Clear screen (readline)", "Overriding Ctrl+L interferes with shell clear"),
    "ctrl+r": ("History search (fzf/readline)", "Overriding Ctrl+R interferes with terminal history search"),
    "ctrl+w": ("Erase word backward (readline)", "Overriding Ctrl+W prevents deleting word in shell"),
    "ctrl+u": ("Clear line backward (readline)", "Overriding Ctrl+U interferes with prompt editing"),
}


class ConflictDetector:
    """Analyzes a collection of keybindings and reports conflicts."""

    def __init__(self, bindings: List[Binding]):
        self.bindings = bindings

    def analyze(self) -> List[Conflict]:
        """Runs all conflict and sanity checks."""
        conflicts: List[Conflict] = []
        conflicts.extend(self._check_duplicates())
        conflicts.extend(self._check_chord_shadows())
        conflicts.extend(self._check_terminal_collisions())
        conflicts.extend(self._check_invalid_actions())
        return conflicts

    def _check_duplicates(self) -> List[Conflict]:
        """Checks if the same key combination is mapped to multiple distinct actions in user files."""
        key_map: Dict[str, List[Binding]] = {}
        for b in self.bindings:
            if not b.is_custom:
                continue
            key_id = f"[{b.mode or 'default'}] {b.key}"
            key_map.setdefault(key_id, []).append(b)

        conflicts = []
        for key_id, group in key_map.items():
            if len(group) > 1:
                actions = {b.action for b in group}
                if len(actions) > 1:
                    conflicts.append(
                        Conflict(
                            key=group[0].key,
                            conflict_type=ConflictType.DUPLICATE,
                            severity=ConflictSeverity.ERROR,
                            message=f"Key combo '{group[0].key}' is mapped to {len(group)} different actions in configuration.",
                            affected_bindings=group,
                            suggestion=f"Remove duplicate mapping in {', '.join(b.file_path or 'conf' for b in group)}",
                        )
                    )
        return conflicts

    def _check_chord_shadows(self) -> List[Conflict]:
        """
        Checks for prefix chord shadowing.
        Example: 'ctrl+a' and 'ctrl+a>c' mapped in the same mode.
        """
        mode_keys: Dict[Optional[str], Set[str]] = {}
        binding_by_key: Dict[str, Binding] = {}

        for b in self.bindings:
            if b.is_disabled:
                continue
            mode_keys.setdefault(b.mode, set()).add(b.key)
            binding_by_key[f"[{b.mode}] {b.key}"] = b

        conflicts = []
        for mode, keys in mode_keys.items():
            key_list = sorted(list(keys))
            for i, k1 in enumerate(key_list):
                for k2 in key_list[i + 1:]:
                    # Check if k1 is a prefix chord of k2 (e.g. k1 = 'ctrl+a', k2 = 'ctrl+a>c')
                    if k2.startswith(k1 + ">"):
                        b1 = binding_by_key.get(f"[{mode}] {k1}")
                        b2 = binding_by_key.get(f"[{mode}] {k2}")
                        affected = [b for b in [b1, b2] if b]
                        conflicts.append(
                            Conflict(
                                key=k1,
                                conflict_type=ConflictType.SHADOW,
                                severity=ConflictSeverity.WARNING,
                                message=f"Key '{k1}' shadows chord '{k2}'. Kitty will experience delay waiting for chord.",
                                affected_bindings=affected,
                                suggestion=f"Consider using a different prefix key or distinct modifier for chord.",
                            )
                        )
        return conflicts

    def _check_terminal_collisions(self) -> List[Conflict]:
        """Checks for collisions with essential shell/CLI keybindings."""
        conflicts = []
        for b in self.bindings:
            if not b.is_custom or b.is_disabled:
                continue
            if b.key in CRITICAL_TERMINAL_KEYS:
                desc, advice = CRITICAL_TERMINAL_KEYS[b.key]
                if b.key == "ctrl+c" and "copy_and_clear_or_interrupt" in b.action:
                    continue  # This is the safe idiom for ctrl+c
                conflicts.append(
                    Conflict(
                        key=b.key,
                        conflict_type=ConflictType.TERMINAL_COLLISION,
                        severity=ConflictSeverity.WARNING,
                        message=f"Key '{b.key}' overrides default terminal shortcut: {desc}",
                        affected_bindings=[b],
                        suggestion=advice,
                    )
                )
        return conflicts

    def _check_invalid_actions(self) -> List[Conflict]:
        """Checks if an action name is unknown or likely a typo."""
        conflicts = []
        for b in self.bindings:
            if not b.is_custom or b.is_disabled:
                continue
            tokens = b.action.strip().split()
            if not tokens:
                continue
            action_name = tokens[0]
            if (
                action_name not in ACTION_CATALOG
                and not action_name.startswith("kitten")
                and not action_name.startswith("combine")
                and not action_name.startswith("send_text")
                and not action_name.startswith("launch")
                and not action_name.startswith("no_op")
                and not action_name.startswith("remote_control")
            ):
                conflicts.append(
                    Conflict(
                        key=b.key,
                        conflict_type=ConflictType.INVALID_ACTION,
                        severity=ConflictSeverity.WARNING,
                        message=f"Unrecognized action '{action_name}'. Possible typo or custom extension.",
                        affected_bindings=[b],
                        suggestion="Check spelling against standard Kitty action catalog.",
                    )
                )
        return conflicts
