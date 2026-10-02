#!/usr/bin/env bash
# ==============================================================================
# Waybar Taskbar Package Validator
# Verifies JSONC syntax, CSS formatting, and script executable permissions
# ==============================================================================

# Deliberately not `set -e`: every check runs and the summary is the verdict.
# Reporting, --quiet and the summary line come from lib/check.sh.
#
# Proved to bite -- each of these was planted, the script went red, and the
# file was put back:
#   - style.css left with an unclosed block
#
set -uo pipefail

REPO="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)"
cd -- "$REPO" || exit 1

# Walk up for the shared library rather than assuming a depth, so this keeps
# working if the package moves. Runs standalone; ./check is not required.
REPO_ROOT="$REPO"
while [ "$REPO_ROOT" != / ] && [ ! -f "$REPO_ROOT/lib/check.sh" ]; do
    REPO_ROOT="$(dirname -- "$REPO_ROOT")"
done
if [ ! -f "$REPO_ROOT/lib/check.sh" ]; then
    printf 'error: cannot find lib/check.sh above %s\n' "$REPO" >&2
    exit 1
fi
# shellcheck source-path=SCRIPTDIR/../..
# shellcheck source=lib/check.sh
. "$REPO_ROOT/lib/check.sh"

chk_parse_args "$@"

# ------------------------------------------------------------------------------
head_ "File Integrity"
# ------------------------------------------------------------------------------
for f in config.jsonc style.css install.sh README.md \
          scripts/settuings-launch.sh scripts/cpu-sensors.py; do
    chk_file "$f"
done

# The bar calls these by path, so a lost +x is a module that silently shows
# nothing rather than an error anyone sees.
for f in install.sh scripts/settuings-launch.sh scripts/cpu-sensors.py; do
    chk_exec "$f"
done

# ------------------------------------------------------------------------------
head_ "JSONC Syntax Verification"
# ------------------------------------------------------------------------------
# The heredoc sits between the `if` and its `then`, which is legal and is
# what lets the exit status be tested directly instead of through $?.
if ! command -v python3 >/dev/null 2>&1; then
    skip "config.jsonc not parsed (no python3)"
elif ! jsonc_err="$(python3 - << 'EOF'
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

except Exception as exc:
    print(f"JSONC parsing failed: {exc}")
    sys.exit(1)
EOF
)"; then
    bad "config.jsonc: $(printf '%s' "$jsonc_err" | tail -1)"
else
    ok "config.jsonc is valid JSONC and contains required modules"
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

chk_summary
