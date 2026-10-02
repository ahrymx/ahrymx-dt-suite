#!/usr/bin/env bash
# ==============================================================================
# Waybar Taskbar Package Validator
# Verifies JSONC syntax, CSS formatting, and script executable permissions
# ==============================================================================

set -uo pipefail

REPO="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)"
cd -- "$REPO" || exit 1

errors=0
warnings=0
quiet=0

[ "${1-}" = "--quiet" ] && quiet=1

say()   { [ "$quiet" -eq 1 ] || printf '%s\n' "$*"; }
head_() { [ "$quiet" -eq 1 ] || printf '\n%s\n' "$*"; }
ok()    { [ "$quiet" -eq 1 ] || printf '  ok    %s\n' "$*"; }
warn()  { printf '  warn  %s\n' "$*"; warnings=$((warnings + 1)); }
bad()   { printf '  FAIL  %s\n' "$*"; errors=$((errors + 1)); }

# ------------------------------------------------------------------------------
head_ "File Integrity"
# ------------------------------------------------------------------------------
for f in "config.jsonc" "style.css" "install.sh" "README.md" "scripts/settuings-launch.sh" "scripts/cpu-sensors.py"; do
    if [ -f "$f" ]; then
        ok "$f exists"
    else
        bad "Missing required file: $f"
    fi
done

# Check script permissions
for s in "install.sh" "scripts/settuings-launch.sh" "scripts/cpu-sensors.py"; do
    if [ -x "$s" ]; then
        ok "$s is executable"
    else
        bad "$s is not executable"
    fi
done

# ------------------------------------------------------------------------------
head_ "JSONC Syntax Verification"
# ------------------------------------------------------------------------------
# The heredoc sits between the `if` and its `then`, which is legal and is
# what lets the exit status be tested directly instead of through $?.
if ! python3 - << 'EOF'
import sys, re, json

filepath = "config.jsonc"
try:
    with open(filepath, "r", encoding="utf-8") as fh:
        raw = fh.read()

    # Strip single-line comments
    cleaned = re.sub(r'//.*$', '', raw, flags=re.MULTILINE)
    # Strip multi-line comments
    cleaned = re.sub(r'/\*.*?\*/', '', cleaned, flags=re.DOTALL)

    data = json.loads(cleaned)

    # Validate essential structure
    for section in ("modules-left", "modules-center", "modules-right"):
        if section not in data:
            print(f"FAIL: Missing required section '{section}' in config.jsonc")
            sys.exit(1)
        if not isinstance(data[section], list):
            print(f"FAIL: '{section}' must be a list in config.jsonc")
            sys.exit(1)

    # Check custom/settuings module
    if "custom/settuings" not in data:
        print("FAIL: 'custom/settuings' module is not defined in config.jsonc")
        sys.exit(1)

    settuings_mod = data["custom/settuings"]
    if "on-click" not in settuings_mod:
        print("FAIL: 'custom/settuings' must define 'on-click' command")
        sys.exit(1)

    # Check clock formatting syntax
    if "clock" in data:
        clock_fmt = data["clock"].get("format", "")
        if "{%" in clock_fmt:
            print("FAIL: 'clock.format' contains invalid syntax '{%', must use '{:' for strftime")
            sys.exit(1)
        if "{:" not in clock_fmt:
            print("FAIL: 'clock.format' must specify formatting tokens with '{:'")
            sys.exit(1)
        alt_fmt = data["clock"].get("format-alt", "")
        if "{%" in alt_fmt:
            print("FAIL: 'clock.format-alt' contains invalid syntax '{%', must use '{:' for strftime")
            sys.exit(1)

    # Check group/hardware drawer and submodules
    if "group/hardware" not in data:
        print("FAIL: 'group/hardware' must be defined in config.jsonc")
        sys.exit(1)
    hw_group = data["group/hardware"]
    if "drawer" not in hw_group:
        print("FAIL: 'group/hardware' must have 'drawer' configuration")
        sys.exit(1)
    for required_mod in ("custom/cpu", "memory", "disk", "network#io"):
        if required_mod not in hw_group.get("modules", []):
            print(f"FAIL: 'group/hardware.modules' missing required module '{required_mod}'")
            sys.exit(1)
        if required_mod not in data:
            print(f"FAIL: Module '{required_mod}' not defined in config.jsonc")
            sys.exit(1)

    print("  ok    config.jsonc is valid JSONC and contains required modules")
except Exception as exc:
    print(f"  FAIL  JSONC parsing failed: {exc}")
    sys.exit(1)
EOF
then
    errors=$((errors + 1))
fi

# ------------------------------------------------------------------------------
head_ "CSS Syntax Verification"
# ------------------------------------------------------------------------------
if [ -s "style.css" ]; then
    open_braces=$(grep -o '{' style.css | wc -l)
    close_braces=$(grep -o '}' style.css | wc -l)
    if [ "$open_braces" -eq "$close_braces" ] && [ "$open_braces" -gt 0 ]; then
        ok "style.css has matching balanced braces ($open_braces blocks)"
    else
        bad "style.css has mismatched braces: $open_braces '{' vs $close_braces '}'"
    fi
else
    bad "style.css is empty"
fi

# ------------------------------------------------------------------------------
head_ "Summary"
# ------------------------------------------------------------------------------
say "Validation complete: $errors error(s), $warnings warning(s)."
[ $errors -eq 0 ]
