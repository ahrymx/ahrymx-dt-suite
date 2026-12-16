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
#   - an icon in config.jsonc the vendored font does not have (U+F5000)
#   - "Symbols Nerd Font" taken out of style.css's font-family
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
# Globbed rather than listed. The list used to be literal, and audio-cycle.py
# was added without anyone noticing it was unchecked -- the same fault the
# group checks below were written out of.
for f in config.jsonc style.css install.sh README.md scripts/*.py scripts/*.sh; do
    chk_file "$f"
done

# The bar calls these by path, so a lost +x is a module that silently shows
# nothing rather than an error anyone sees.
for f in install.sh scripts/*.py scripts/*.sh; do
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

    # Every group is a drawer with children, and every name anything mentions
    # has to resolve. This used to name group/hardware and its four children
    # literally, so a second drawer was unchecked the day it was added -- and a
    # drawer naming a module that does not exist just renders as a gap.
    groups = [k for k in data if k.startswith("group/")]
    if not groups:
        print("FAIL: config.jsonc defines no module groups")
        sys.exit(1)
    for group in groups:
        if "drawer" not in data[group]:
            print(f"FAIL: '{group}' must have 'drawer' configuration")
            sys.exit(1)
        children = data[group].get("modules", [])
        if len(children) < 2:
            print(f"FAIL: '{group}' needs a handle and at least one child")
            sys.exit(1)
        # Every press binding, not just the bare on-click. waybar 0.12.0
        # connects a module's own button-press handler if ANY of these is set,
        # and that handler consumes the event whatever button was pressed, so
        # the group's click-to-reveal never fires. group/hardware was dead this
        # way for a day because its handle kept an on-click-right.
        press_keys = [
            f"on-{n}click{suffix}"
            for n in ("", "double-", "triple-")
            for suffix in ("", "-middle", "-right", "-backward", "-forward")
        ]
        handle_cfg = data.get(children[0], {})
        bound = [k for k in press_keys if isinstance(handle_cfg.get(k), str)]
        if handle_cfg.get("actions"):
            bound.append("actions")
        if bound:
            print(
                f"FAIL: '{children[0]}' is {group}'s handle and must not be clickable "
                f"(binds {', '.join(sorted(bound))}); the drawer will not open"
            )
            sys.exit(1)
        # A drawer opens on a deliberate click, never on hover. Crossing the
        # bar on the way somewhere else used to expand whichever drawer the
        # pointer passed over, which is an animation nobody asked for and, in
        # group/power's case, a set of session actions appearing under a moving
        # cursor. The handle still declares no on-click -- waybar handles the
        # click itself -- so this does not make the handle an action, and the
        # check above still holds.
        if data[group]["drawer"].get("click-to-reveal") is not True:
            print(f"FAIL: '{group}' must set drawer.click-to-reveal to open on click, not hover")
            sys.exit(1)

    named = []
    for key in ("modules-left", "modules-center", "modules-right"):
        named.extend(data[key])
    for group in groups:
        named.extend(data[group].get("modules", []))
    for name in named:
        # sway/* are waybar's own built-ins and are never declared here.
        if name not in data and not name.startswith("sway/"):
            print(f"FAIL: module '{name}' is used but never defined in config.jsonc")
            sys.exit(1)

    # Tooltip markup validation: unescaped & breaks GTK Pango parsing
    import xml.etree.ElementTree as ET
    for mod_name, mod in data.items():
        if isinstance(mod, dict):
            for key, val in mod.items():
                if key.startswith("tooltip-format") and isinstance(val, str):
                    dummy = re.sub(r"\{[^{}]*\}", "test", val)
                    try:
                        ET.fromstring(f"<markup>{dummy}</markup>")
                    except Exception as exc:
                        print(f"FAIL: '{mod_name}.{key}' contains invalid Pango markup: {exc}")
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
head_ "Icon font"
# ------------------------------------------------------------------------------
# The icons are private-use code points, so a glyph the vendored font lacks is
# an empty box on the bar and nothing anywhere else says so. That is how a
# fresh machine came up with no network, battery or power icons: the bar was
# drawn from a font only the author's machine had.
FONT="fonts/SymbolsNerdFont-Regular.ttf"
chk_file "$FONT"
chk_file fonts/LICENSE-nerd-fonts

if grep -q '"Symbols Nerd Font"' style.css; then
    ok "style.css names Symbols Nerd Font"
else
    bad "style.css does not name \"Symbols Nerd Font\" in its font-family"
fi

if ! command -v fc-query >/dev/null 2>&1; then
    skip "fc-query is not installed (fontconfig); glyph coverage not checked"
elif ! command -v python3 >/dev/null 2>&1; then
    skip "python3 is not installed; glyph coverage not checked"
elif [ -f "$FONT" ]; then
    # Every private-use character in what the bar draws, minus those the font
    # maps. fc-query prints the charset as hex ranges: "e000-e00a f0001 ...".
    uncovered="$(fc-query -f '%{charset}' "$FONT" | python3 -I -c '
import sys, pathlib
have = set()
for r in sys.stdin.read().split():
    a, _, b = r.partition("-")
    have.update(range(int(a, 16), int(b or a, 16) + 1))
files = ["config.jsonc", "style.css", *sorted(map(str, pathlib.Path("scripts").glob("*.py")))]
for name in files:
    for ch in sorted(set(pathlib.Path(name).read_text(encoding="utf-8"))):
        o = ord(ch)
        if (0xE000 <= o <= 0xF8FF or o >= 0xF0000) and o not in have:
            print("U+%04X in %s" % (o, name))
')"
    if [ -n "$uncovered" ]; then
        bad "icons the vendored font does not have: $(tr '\n' ';' <<< "$uncovered")"
    else
        ok "every icon on the bar is in $FONT"
    fi
fi

# ------------------------------------------------------------------------------

chk_summary
