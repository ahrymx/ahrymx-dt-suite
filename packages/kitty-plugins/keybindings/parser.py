"""
Parser and writer for Kitty terminal keybindings and configuration files.
Handles kitty.conf syntax, include directives, chords, key modes, and comments preservation.
"""

import os
import re
import shutil
from dataclasses import dataclass, field
from pathlib import Path
from typing import Dict, List, Optional, Set, Tuple

from .actions import get_action_info, CATEGORY_CUSTOM
from .defaults import DEFAULT_KEYBINDINGS


MODIFIER_ORDER = ["ctrl", "alt", "shift", "super", "cmd", "opt"]

MODIFIER_ALIASES = {
    "control": "ctrl",
    "option": "alt",
    "opt": "alt",
    "command": "cmd",
    "meta": "super",
    "windows": "super",
    "win": "super",
}

KEY_ALIASES = {
    "leftbracket": "[",
    "rightbracket": "]",
    "bracketleft": "[",
    "bracketright": "]",
    "left_bracket": "[",
    "right_bracket": "]",
    "grave": "`",
    "return": "enter",
    "esc": "escape",
    "kp_enter": "enter",
}


@dataclass
class Binding:
    key: str
    action: str
    category: str = CATEGORY_CUSTOM
    description: str = ""
    file_path: Optional[str] = None
    line_number: int = 0
    mode: Optional[str] = None
    is_default: bool = False
    is_custom: bool = False
    is_disabled: bool = False
    raw_line: str = ""
    signature: str = ""

    @property
    def is_chord(self) -> bool:
        return ">" in self.key

    @property
    def display_key(self) -> str:
        if self.mode:
            return f"[{self.mode}] {self.key}"
        return self.key


def normalize_single_chord(combo: str) -> str:
    """Normalizes a single key combination (e.g. 'shift+ctrl+c' -> 'ctrl+shift+c', '^c' -> 'ctrl+c')."""
    combo = combo.strip()
    if not combo:
        return ""
    
    parts = combo.split("+")
    # Clean up empty strings or whitespace
    parts = [p.strip() for p in parts if p.strip()]
    if not parts:
        return combo.lower()
    
    mods = []
    key = []
    
    for i, part in enumerate(parts):
        lowered = part.lower()

        # Handle caret notation (e.g. ^c, ^[, ^], ^@, ^?)
        if lowered.startswith("^") and len(lowered) == 2:
            caret_char = lowered[1]
            if caret_char == "?":
                key.append("backspace")
            elif caret_char == "@":
                mods.append("ctrl")
                key.append("space")
            else:
                mods.append("ctrl")
                canonical_k = KEY_ALIASES.get(caret_char, caret_char)
                key.append(canonical_k)
            continue

        canonical_mod = MODIFIER_ALIASES.get(lowered, lowered)
        
        # If it's the last element and not a standard modifier, it's the key
        if i == len(parts) - 1 and canonical_mod not in ["ctrl", "alt", "shift", "super", "cmd"]:
            canonical_k = KEY_ALIASES.get(lowered, lowered)
            key.append(canonical_k)
        elif canonical_mod in ["ctrl", "alt", "shift", "super", "cmd"]:
            mods.append(canonical_mod)
        else:
            canonical_k = KEY_ALIASES.get(lowered, lowered)
            key.append(canonical_k)
            
    # Sort modifiers according to standard order
    sorted_mods = sorted(
        set(mods),
        key=lambda m: MODIFIER_ORDER.index(m) if m in MODIFIER_ORDER else 99
    )
    
    all_parts = sorted_mods + key
    return "+".join(all_parts)


def normalize_key(key: str) -> str:
    """
    Normalizes a full key string which may contain chords separated by '>'
    (e.g., 'ctrl+shift+p > f' -> 'ctrl+shift+p>f').
    """
    chords = [c.strip() for c in key.split(">") if c.strip()]
    if not chords:
        return key.strip().lower()
    normalized_chords = [normalize_single_chord(c) for c in chords]
    return ">".join(normalized_chords)


def find_kitty_config_dir() -> Path:
    """Locate the Kitty configuration directory."""
    if "KITTY_CONFIG_DIRECTORY" in os.environ:
        p = Path(os.environ["KITTY_CONFIG_DIRECTORY"]).expanduser().resolve()
        if p.exists():
            return p
            
    xdg = os.environ.get("XDG_CONFIG_HOME")
    if xdg:
        p = Path(xdg).expanduser().resolve() / "kitty"
        if p.exists():
            return p
            
    p = Path("~/.config/kitty").expanduser().resolve()
    return p


def find_kitty_config_file() -> Optional[Path]:
    """Find main kitty.conf file."""
    config_dir = find_kitty_config_dir()
    main_conf = config_dir / "kitty.conf"
    if main_conf.exists():
        return main_conf
        
    system_conf = Path("/etc/xdg/kitty/kitty.conf")
    if system_conf.exists():
        return system_conf
        
    return None


class ConfigParser:
    """Parses Kitty config files and merges with defaults."""

    def __init__(self, config_file: Optional[Path] = None):
        self.config_file = config_file or find_kitty_config_file()
        self.config_dir = (
            self.config_file.parent if self.config_file else find_kitty_config_dir()
        )
        self.clear_all = False
        self.parsed_files: Set[str] = set()

    def parse_file(
        self, file_path: Path, visited: Optional[Set[str]] = None
    ) -> List[Binding]:
        """Recursively parses a kitty config file and resolved include directives."""
        if visited is None:
            visited = set()
            
        real_path = str(file_path.resolve())
        if real_path in visited:
            return []
        visited.add(real_path)
        
        if not file_path.exists():
            return []
            
        bindings: List[Binding] = []
        
        try:
            with open(file_path, "r", encoding="utf-8", errors="replace") as f:
                lines = f.readlines()
        except OSError:
            return []

        for line_num, line in enumerate(lines, start=1):
            line_str = line.strip()
            
            # Check for comments or empty lines
            if not line_str or line_str.startswith("#"):
                continue
                
            # Handle includes: 'include filename.conf' or 'glob:include *.conf'
            if line_str.startswith("include "):
                include_arg = line_str[len("include "):].strip()
                # Resolve include path relative to current config file's dir or config_dir
                inc_path = Path(include_arg).expanduser()
                if not inc_path.is_absolute():
                    inc_path = file_path.parent / inc_path
                bindings.extend(self.parse_file(inc_path, visited))
                continue
                
            if line_str.startswith("glob:include "):
                glob_arg = line_str[len("glob:include "):].strip()
                base_dir = file_path.parent
                for matched in base_dir.glob(glob_arg):
                    bindings.extend(self.parse_file(matched, visited))
                continue

            # Handle map --clear-all
            if re.match(r"^map\s+--clear-all", line_str):
                self.clear_all = True
                continue

            # Handle key mappings: 'map [options] <key> <action>'
            if line_str.startswith("map "):
                binding = self._parse_map_line(line_str, str(file_path), line_num)
                if binding:
                    bindings.append(binding)

        return bindings

    def _parse_map_line(
        self, line_str: str, file_path: str, line_num: int
    ) -> Optional[Binding]:
        """Parses a single 'map ...' line."""
        tokens = line_str.split()
        if len(tokens) < 3:
            return None
            
        idx = 1
        mode = None
        
        # Check options like --mode <mode> or --new-mode <mode>
        while idx < len(tokens) and tokens[idx].startswith("--"):
            opt = tokens[idx]
            if opt in ["--mode", "--new-mode"] and idx + 1 < len(tokens):
                mode = tokens[idx + 1]
                idx += 2
            else:
                idx += 1
                
        if idx >= len(tokens) - 1:
            return None
            
        key_raw = tokens[idx]
        action_raw = " ".join(tokens[idx + 1:])
        
        normalized = normalize_key(key_raw)
        action_info = get_action_info(action_raw)
        
        is_disabled = action_raw.strip() == "no_op"
        
        return Binding(
            key=normalized,
            action=action_raw,
            category=action_info.category,
            description=action_info.description,
            file_path=file_path,
            line_number=line_num,
            mode=mode,
            is_default=False,
            is_custom=True,
            is_disabled=is_disabled,
            raw_line=line_str,
            signature=action_info.signature,
        )

    def load_all_bindings(self) -> List[Binding]:
        """
        Loads all keybindings (merged defaults + user custom configs).
        Preserves user overrides and identifies conflicts/shadows.
        """
        user_bindings: List[Binding] = []
        if self.config_file and self.config_file.exists():
            user_bindings = self.parse_file(self.config_file)

        # Dictionary keyed by (mode, normalized_key)
        merged: Dict[Tuple[Optional[str], str], Binding] = {}

        # 1. Populate defaults if not clear_all
        if not self.clear_all:
            for item in DEFAULT_KEYBINDINGS:
                norm_k = normalize_key(item["key"])
                act_info = get_action_info(item["action"])
                b = Binding(
                    key=norm_k,
                    action=item["action"],
                    category=act_info.category,
                    description=item.get("description", act_info.description),
                    file_path=None,
                    line_number=0,
                    mode=None,
                    is_default=True,
                    is_custom=False,
                    is_disabled=False,
                    raw_line=f"map {item['key']} {item['action']}",
                    signature=act_info.signature,
                )
                merged[(None, norm_k)] = b

        # 2. Overlay user bindings
        for ub in user_bindings:
            key_tuple = (ub.mode, ub.key)
            merged[key_tuple] = ub

        # Return sorted list (by category, then key)
        result = list(merged.values())
        result.sort(key=lambda b: (b.category, b.key))
        return result


class ConfigWriter:
    """Safely adds, modifies, and deletes keybindings in kitty configuration files."""

    def __init__(self, target_file: Optional[Path] = None):
        self.target_file = target_file or find_kitty_config_file()
        if not self.target_file:
            config_dir = find_kitty_config_dir()
            try:
                config_dir.mkdir(parents=True, exist_ok=True)
            except OSError:
                pass
            self.target_file = config_dir / "kitty.conf"

    def _create_backup(self) -> Optional[Path]:
        """Creates a .bak backup of the configuration file before editing."""
        if not self.target_file or not self.target_file.exists():
            return None
        backup_path = self.target_file.with_suffix(self.target_file.suffix + ".bak")
        shutil.copy2(self.target_file, backup_path)
        return backup_path

    def add_or_update_binding(
        self,
        key: str,
        action: str,
        mode: Optional[str] = None,
        description: Optional[str] = None,
    ) -> bool:
        """
        Adds or updates a keybinding in target kitty.conf.
        If the key already exists in the file, its action is replaced.
        Otherwise, it is appended under a Keybindings section.
        """
        norm_key = normalize_key(key)
        self._create_backup()

        lines = []
        if self.target_file.exists():
            with open(self.target_file, "r", encoding="utf-8", errors="replace") as f:
                lines = f.readlines()
        else:
            try:
                self.target_file.parent.mkdir(parents=True, exist_ok=True)
            except Exception:
                pass

        new_map_line = f"map {f'--mode {mode} ' if mode else ''}{norm_key} {action}\n"
        
        # Regex to match existing mapping for this key and mode
        found = False
        new_lines = []
        
        for line in lines:
            stripped = line.strip()
            if stripped.startswith("map "):
                # Check if this line is mapping the exact key/mode
                tokens = stripped.split()
                line_mode = None
                idx = 1
                while idx < len(tokens) and tokens[idx].startswith("--"):
                    if tokens[idx] in ["--mode", "--new-mode"] and idx + 1 < len(tokens):
                        line_mode = tokens[idx + 1]
                        idx += 2
                    else:
                        idx += 1
                if idx < len(tokens):
                    line_key = normalize_key(tokens[idx])
                    if line_key == norm_key and line_mode == mode:
                        # Replace line
                        if description:
                            new_lines.append(f"# {description}\n")
                        new_lines.append(new_map_line)
                        found = True
                        continue
            new_lines.append(line)

        if not found:
            # Append to file
            if new_lines and not new_lines[-1].endswith("\n"):
                new_lines.append("\n")
            if not any("Keybindings" in l for l in new_lines):
                new_lines.append("\n# === Keybindings Managed by Kitty Keybindings Plugin ===\n")
            if description:
                new_lines.append(f"# {description}\n")
            new_lines.append(new_map_line)

        with open(self.target_file, "w", encoding="utf-8") as f:
            f.writelines(new_lines)
            
        return True

    def remove_binding(
        self, key: str, mode: Optional[str] = None, comment_out: bool = True
    ) -> bool:
        """Removes or comments out a keybinding in target file."""
        norm_key = normalize_key(key)
        if not self.target_file.exists():
            return False

        self._create_backup()
        with open(self.target_file, "r", encoding="utf-8", errors="replace") as f:
            lines = f.readlines()

        new_lines = []
        found = False

        for line in lines:
            stripped = line.strip()
            if stripped.startswith("map "):
                tokens = stripped.split()
                line_mode = None
                idx = 1
                while idx < len(tokens) and tokens[idx].startswith("--"):
                    if tokens[idx] in ["--mode", "--new-mode"] and idx + 1 < len(tokens):
                        line_mode = tokens[idx + 1]
                        idx += 2
                    else:
                        idx += 1
                if idx < len(tokens):
                    line_key = normalize_key(tokens[idx])
                    if line_key == norm_key and line_mode == mode:
                        found = True
                        if comment_out:
                            new_lines.append(f"# [Unbound] {line.lstrip()}")
                        continue
            new_lines.append(line)

        if not found and not comment_out:
            # If it wasn't explicitly mapped in user conf, we can disable it with no_op
            new_lines.append(f"\nmap {f'--mode {mode} ' if mode else ''}{norm_key} no_op\n")

        with open(self.target_file, "w", encoding="utf-8") as f:
            f.writelines(new_lines)

        return True

    def disable_binding(self, key: str, mode: Optional[str] = None) -> bool:
        """Sets keybinding action to no_op."""
        return self.add_or_update_binding(key, "no_op", mode=mode, description="Disabled keybinding")


MODIFIER_NAMES = {
    "ctrl", "control", "alt", "opt", "option", "shift", "super", "cmd", "command", "meta", "win", "windows"
}


def matches_binding(query: str, b: Binding) -> bool:
    """
    Evaluates whether a binding matches a search query.
    Distinguishes between specific key combinations (e.g. 'ctrl+shift+s')
    and natural text/action queries (e.g. 'new window', 'scroll').
    Prevents single-letter keys from loosely matching substrings in descriptions.
    """
    if not query:
        return True

    clean = query.strip().lower()
    if not clean:
        return True

    query_parts = re.split(r"[+\s>]+", clean)
    query_parts = [p.strip() for p in query_parts if p.strip()]

    has_modifier = any(p in MODIFIER_NAMES for p in query_parts)
    has_plus = "+" in clean or ">" in clean or "-" in clean

    # 1. Key Combination Match
    if has_modifier or has_plus:
        try:
            norm_q = normalize_key(clean.replace(" ", "+").replace("-", "+"))
            # Exact key match
            if b.key == norm_q or b.display_key.lower() == norm_q:
                return True
            # Chord prefix match (e.g. "ctrl+b" matches "ctrl+b>c")
            if b.key.startswith(norm_q + ">"):
                return True
            # Modifier-only search (e.g. "ctrl+shift" or "alt+shift")
            if clean in ["ctrl", "alt", "shift", "super", "cmd", "ctrl+shift", "ctrl+alt", "alt+shift", "ctrl+super"]:
                b_mods = b.key.split("+")[:-1]
                q_mods = clean.split("+")
                if all(m in b_mods for m in q_mods):
                    return True
        except Exception:
            pass

        # If user explicitly searched for a key combo with '+' or modifiers, do NOT match loose words
        if has_plus and (has_modifier or len(query_parts) >= 2):
            return False

    # 2. Exact match in key or action
    if clean == b.key or clean == b.action.lower():
        return True

    # 3. Word-level token search for actions, descriptions, categories, and key names
    b_words: Set[str] = set()

    # Add key tokens
    b_words.add(b.key.lower())
    for k_part in re.split(r"[+>]+", b.key.lower()):
        if k_part:
            b_words.add(k_part)
            if k_part == "[":
                b_words.update(["leftbracket", "bracketleft"])
            elif k_part == "]":
                b_words.update(["rightbracket", "bracketright"])
            elif k_part == "\\":
                b_words.add("backslash")
            elif k_part == "`":
                b_words.add("grave")

    # Add action words
    for a_part in re.split(r"[_\-\s=]+", b.action.lower()):
        if a_part:
            b_words.add(a_part)
    b_words.add(b.action.lower())

    # Add description words
    if b.description:
        for d_part in re.split(r"[\s,.\-_/()]+", b.description.lower()):
            if d_part:
                b_words.add(d_part)

    # Add category words
    if b.category:
        for c_part in re.split(r"[\s&/]+", b.category.lower()):
            if c_part:
                b_words.add(c_part)

    # Add mode words
    if b.mode:
        b_words.add(b.mode.lower())

    # Check query tokens
    query_tokens = [t for t in re.split(r"[\s,]+", clean) if t]
    if not query_tokens:
        return False

    for tok in query_tokens:
        # If token is a single character, require exact word match to avoid substring noise
        if len(tok) == 1:
            if tok not in b_words:
                return False
        else:
            if not any(tok in w for w in b_words):
                return False

    return True

