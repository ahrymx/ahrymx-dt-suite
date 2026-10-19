#!/usr/bin/env bash
#
# Conformance: settuings' Waybar plugin and waybar's installer agree about the
# one file they share.
#
# They used to share several. settuings would seed style.css and the
# cpu-sensors script beside the config it wrote, each behind an
# `if not exists()` guard, and this test asserted that every path it seeded was
# a path waybar's installer declared. That overlap is gone: waybar now ships a
# base config and a generator, settuings writes only the answers, and the
# generator merges the two. So there is exactly one shared path left --
#
#     ~/.config/waybar/settuings.jsonc
#
# -- and three things have to be true about it that no single-package test can
# see. settuings' installer has to declare it, so uninstall takes back what the
# plugin wrote at runtime. waybar's installer has to declare NO row for it, so
# an update cannot overwrite it. And the plugin has to write it at the path
# waybar's generator reads, which is the one that cannot be checked by reading
# either side: both sides compute it, from the same XDG rules, in two languages.
#
# The failure this test exists for is the one the whole generated-config design
# exists to prevent, and it is silent on both sides. settuings saves, reports
# success, and a module it has never heard of -- the apps drawer, say --
# disappears from the bar. Or the installer updates, reports success, and every
# answer is gone. Neither package can tell: one holds the modules, the other
# holds the answers, and only together do they make the file waybar reads.
#
# So this is behavioural end to end, with no stubs anywhere: waybar's real
# installer into a scratch HOME, then settuings' real service against it,
# then the real generator, and the generated config is read back and looked at.
# The stubbed version of this lives in home/ahrymx.settuings/tests, deliberately --
# that suite must pass on a machine that has no waybar package at all.
#
# Mutants run, with the number of checks each turns red:
#    5  have the plugin write its answers to config.jsonc (the old behaviour)
#    5  make waybar's installer declare settuings.jsonc as a file row
#    3  have the generator rebuild the module lists instead of filtering them
#    2  have the plugin look for the generator only on $PATH
#    1  drop the app row from settuings' payload
#    1  make config.jsonc a file row again
#    1  point waybar's config alias at config.json
#
# That last pair is worth reading, because one check each is all they are worth
# and it took the measurement to see why. Making config.jsonc a `file` row does
# not lose the answers: the payload copies the base over the config and then the
# installer regenerates it, so the content comes back. What it costs is a
# .bak.<timestamp> on every single update, and an uninstall that deletes the
# config without asking whether we generated it -- so "nothing was backed up"
# is the one check, and it is the right one. The gen row's other half, ownership
# by marker, is covered generically in lib/tests/test_payload.sh.
#
# Deliberately no `set -e`: every check runs.

# shellcheck disable=SC2154  # META_* come from meta_load's eval

set -uo pipefail

HERE="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)"
REPO="$(cd -- "$HERE/../.." && pwd)"

# shellcheck source-path=SCRIPTDIR/../..
# shellcheck source=lib/common.sh
. "$REPO/lib/common.sh"
# shellcheck source=lib/meta.sh
. "$REPO/lib/meta.sh"

META_REPO="$REPO"

PASS=0
FAIL=0
SKIP=0

ok() { PASS=$((PASS + 1)); }
no() {
    FAIL=$((FAIL + 1))
    printf 'FAIL: %s\n' "$1" >&2
    [ $# -lt 3 ] || printf '  expected: %s\n  actual:   %s\n' "$2" "$3" >&2
}
is() { if [ "$2" = "$3" ]; then ok; else no "$1" "$2" "$3"; fi; }
has() { case "$2" in *"$3"*) ok ;; *) no "$1" "contains $3" "$2" ;; esac; }
hasnt() { case "$2" in *"$3"*) no "$1" "without $3" "$2" ;; *) ok ;; esac; }

CONF_SCRATCH="$(mktemp -d)"
trap 'rm -rf "$CONF_SCRATCH"' EXIT
# shellcheck source=lib/tests/conformance.sh
. "$HERE/conformance.sh"

PLUGIN="$REPO/home/ahrymx.settuings/settuings/plugins/waybar/service.py"

# Full names, not short ones. `meta_exists settuings` was true when packages
# lived in one flat directory named after their subject, and became false the
# day the scopes landed and the subdomain went on -- so this whole file skipped
# itself and ./check reported it as a green step with no counts beside it. A
# skip that is indistinguishable from a pass is the one failure mode a test
# file cannot report, so the names here are the names package.meta states.
if ! meta_exists ahrymx.settuings || ! meta_exists ahrymx.waybar; then
    printf 'FAIL: ahrymx.settuings and ahrymx.waybar must both exist\n' >&2
    exit 1
fi
if [ ! -f "$PLUGIN" ]; then
    no "settuings still has a waybar plugin at the documented path" \
       "$PLUGIN" "missing"
    printf '\n%d passed, %d failed\n' "$PASS" "$FAIL"
    exit 1
fi
if ! command -v python3 >/dev/null 2>&1; then
    printf 'skipped: python3 is not installed\n'
    exit 0
fi

#============================================================================
# A machine with waybar installed on it
#
# Its own HOME, separate from conf_home: everything else in this directory
# only probes (--payload, --status, --dry-run) and shares one scratch home on
# the strength of that, and this writes. XDG is redirected as well as HOME
# because the installers honour XDG, so a HOME-only override would install
# into the real config directory.
#============================================================================

WB_HOME="$CONF_SCRATCH/machine"
WB_CONF="$WB_HOME/.config/waybar"
WB_BIN="$WB_HOME/.local/bin"
GEN_CONFIG="$WB_CONF/config.jsonc"
ANSWERS="$WB_CONF/settuings.jsonc"

wb_install() {
    ( cd "$REPO/home/ahrymx.waybar" \
      && HOME="$WB_HOME" \
         XDG_CONFIG_HOME="$WB_HOME/.config" \
         XDG_DATA_HOME="$WB_HOME/.local/share" \
         XDG_STATE_HOME="$WB_HOME/.local/state" \
         bash install.sh "$@" ) > "$CONF_SCRATCH/install.out" 2>&1
}

mkdir -p "$WB_HOME"
if wb_install --bin-dir "$WB_BIN"; then ok
else no "waybar's installer runs into a scratch HOME" "exit 0" \
        "$(tail -3 "$CONF_SCRATCH/install.out")"; fi

if [ -f "$GEN_CONFIG" ]; then ok
else no "it generates the config waybar reads" "$GEN_CONFIG" "missing"; fi

has "the generated config is stamped as generated" \
    "$(head -1 "$GEN_CONFIG" 2>/dev/null)" "generated by waybar-config"

is "and it wrote no answers file, because those are not its to write" \
   0 "$([ -e "$ANSWERS" ] && echo 1 || echo 0)"

#============================================================================
# Reading the generated config back
#
# Flattened to one line per module list so the checks below can be plain string
# containment. Every assertion about the bar's contents goes through here, so a
# JSON shape change shows up once.
#============================================================================

cat > "$CONF_SCRATCH/lists.py" <<'PY'
import json
import re
import sys

text = re.sub(r"//.*$", "", open(sys.argv[1], encoding="utf-8").read(), flags=re.M)
data = json.loads(text)
for key in ("modules-left", "modules-center", "modules-right"):
    print(key + "\t" + " ".join(data.get(key, [])))
for key in sorted(k for k in data if k.startswith("group/")):
    print(key + "\t" + " ".join(data[key].get("modules", [])))
PY

wb_read_lists() {
    if ! python3 "$CONF_SCRATCH/lists.py" "$GEN_CONFIG" > "$CONF_SCRATCH/lists.out" 2>&1; then
        no "the generated config parses as JSON" "parsed" "$(cat "$CONF_SCRATCH/lists.out")"
        return 1
    fi
    ok
}
wb_list() { awk -F'\t' -v k="$1" '$1 == k { print $2 }' "$CONF_SCRATCH/lists.out"; }

wb_read_lists

#============================================================================
# The one shared path, as each side declares it
#
# Compared relative to its own HOME: the two installers run against different
# scratch homes, and what has to agree is the path under it.
#============================================================================

conf_payload_rows ahrymx.settuings > "$CONF_SCRATCH/settuings.rows"
is "settuings answers --payload" 0 "$RC"

# Narrowed to the waybar directory, because settuings declares a second app
# row for its own crash log and both are correct.
declared_answers="$(awk -v base="$(conf_home)/" \
    '$1 == "app" && index($2, base) == 1 { print substr($2, length(base) + 1) }' \
    "$CONF_SCRATCH/settuings.rows" | grep waybar)"
is "settuings declares the answers file, so uninstall takes it back" \
   ".config/waybar/settuings.jsonc" "$declared_answers"

conf_payload_rows ahrymx.waybar > "$CONF_SCRATCH/waybar.rows"
is "waybar answers --payload" 0 "$RC"

is "waybar declares no row for the answers file, so an update cannot touch it" \
   "" "$(grep -c 'settuings\.jsonc' "$CONF_SCRATCH/waybar.rows" | grep -v '^0$')"

# What the plugin computes, in Python, from the same XDG rules. The only way to
# ask it is to ask it.
plugin_answers="$(HOME="$WB_HOME" XDG_CONFIG_HOME="$WB_HOME/.config" \
    python3 - "$REPO/home/ahrymx.settuings" "$WB_HOME" <<'PY' 2>&1
import pathlib
import sys

# The package directory and the home are passed in: this script arrives on
# stdin, so __file__ is "<stdin>" and anything resolved from it would silently
# mean "whatever directory the test ran from".
sys.path.insert(0, sys.argv[1])
home = pathlib.Path(sys.argv[2])

from settuings.plugins.waybar.service import WaybarConfigService

print(WaybarConfigService().answers_path.relative_to(home))
PY
)"
is "and the plugin writes it at the path the other two declare" \
   ".config/waybar/settuings.jsonc" "$plugin_answers"

#============================================================================
# A save through settuings, on that machine
#
# $PATH is deliberately NOT extended with the scratch bin directory here, so
# the generator is found by the plugin's fallback -- the copy the installer puts
# beside the config. That fallback is the whole reason a --target install can be
# driven from settuings at all, and nothing else exercises it.
#============================================================================

cat > "$CONF_SCRATCH/save.py" <<'PY'
import pathlib
import sys

sys.path.insert(0, sys.argv[1])
config = pathlib.Path(sys.argv[2])

from settuings.plugins.waybar.service import WaybarConfigService

svc = WaybarConfigService(target_config_path=config)
state = svc.get_state()
# Flipped the way the view flips them: read the state off the machine, change
# the switches named on the command line, hand the whole thing back.
for pair in sys.argv[3:]:
    field, _, value = pair.partition("=")
    setattr(state, field, value == "on")
saved, message = svc.save_state(state)
print(message)
if not saved:
    sys.exit(1)
PY

wb_save() {
    HOME="$WB_HOME" XDG_CONFIG_HOME="$WB_HOME/.config" \
        python3 "$CONF_SCRATCH/save.py" \
            "$REPO/home/ahrymx.settuings" "$GEN_CONFIG" "$@" \
            > "$CONF_SCRATCH/save.out" 2>&1
}

if wb_save show_bluetooth=off; then ok
else no "the plugin's save finds the generator beside the config" \
        "saved" "$(cat "$CONF_SCRATCH/save.out")"; fi

is "it wrote the answers file" 1 "$([ -f "$ANSWERS" ] && echo 1 || echo 0)"
has "and the answer it was given is in it" "$(cat "$ANSWERS" 2>/dev/null)" "bluetooth"

#----------------------------------------------------------------------------
# The regression the design exists to prevent
#
# settuings has never heard of group/apps or custom/shutdown. Under the old
# rebuild-from-a-known-list save, both vanished from the bar here, config
# still valid, no error anywhere. The answers may only subtract.
#----------------------------------------------------------------------------

wb_read_lists
has "the generated config is still stamped as generated after a save" \
    "$(head -1 "$GEN_CONFIG" 2>/dev/null)" "generated by waybar-config"

hasnt "the module the user hid is gone" "$(wb_list modules-right)" "bluetooth"
has   "the modules beside it are not" "$(wb_list modules-right)" "pulseaudio"

has "a drawer settuings knows nothing about survives the save" \
    "$(wb_list modules-left)" "group/apps"
is  "with its children in order" \
    "custom/apps custom/settuings custom/wf-record-launch" "$(wb_list group/apps)"
has "the power drawer survives it too" "$(wb_list modules-right)" "group/power"
has "including the shutdown action inside it" \
    "$(wb_list group/power)" "custom/shutdown"
is  "and the centre keeps the order the stylesheet depends on" \
    "custom/wf-record clock" "$(wb_list modules-center)"

#----------------------------------------------------------------------------
# Un-hiding puts it back where it was
#
# This run takes the $PATH route instead -- the installed `waybar-config` --
# because that is what a real machine does, and the two routes must agree.
# Position, not just presence: a rebuild would put bluetooth wherever its list
# happened to say, and the only evidence against that is where the base had it.
#
# Something else is hidden in the same breath, and not for variety: with no
# names left to hide the generator returns before it touches a list, so a
# rebuild would be in the one state where it cannot be told from a filter.
#----------------------------------------------------------------------------

expected_right="$(python3 "$CONF_SCRATCH/lists.py" "$WB_CONF/config.base.jsonc" \
                  | awk -F'\t' '$1 == "modules-right" { print $2 }' \
                  | tr ' ' '\n' | grep -vx tray | tr '\n' ' ' | sed 's/ $//')"

if PATH="$WB_BIN:$PATH" wb_save show_bluetooth=on show_tray=off; then ok
else no "the plugin's save finds the generator on \$PATH" \
        "saved" "$(cat "$CONF_SCRATCH/save.out")"; fi

wb_read_lists
is "un-hiding a module puts it back where the base had it" \
   "$expected_right" "$(wb_list modules-right)"

#============================================================================
# An update does not discard the answers
#
# The other direction of the same contract, and the one a `file` row for
# config.jsonc would break: re-running the installer must leave the answers
# alone, rebuild the config from them, and -- because nothing it owns differs
# from what it placed -- back nothing up.
#============================================================================

wb_save show_bluetooth=off show_tray=on
answers_before="$(cat "$ANSWERS")"

if wb_install --bin-dir "$WB_BIN"; then ok
else no "waybar's installer re-runs over itself" "exit 0" \
        "$(tail -3 "$CONF_SCRATCH/install.out")"; fi

is "the answers are byte-for-byte what settuings wrote" \
   "$answers_before" "$(cat "$ANSWERS" 2>/dev/null)"
has "and it says so, rather than silently keeping them" \
    "$(cat "$CONF_SCRATCH/install.out")" "keeping your settuings answers"

wb_read_lists
hasnt "the generated config still reflects them" "$(wb_list modules-right)" "bluetooth"

is "nothing was backed up, because nothing of ours differed" \
   "" "$(find "$WB_CONF" "$WB_BIN" -name '*.bak.*' 2>/dev/null | tr '\n' ' ' | sed 's/ $//')"

( cd "$REPO/home/ahrymx.waybar" \
  && HOME="$WB_HOME" XDG_CONFIG_HOME="$WB_HOME/.config" \
     bash install.sh --bin-dir "$WB_BIN" --status ) > "$CONF_SCRATCH/status.out" 2>&1
has "and --status reads the generated config as installed" \
    "$(cat "$CONF_SCRATCH/status.out")" "installed"

#============================================================================
# The config alias points where both sides think it does
#
# waybar declares a `link` row with a relative target; the generator repairs
# the same symlink. If those ever disagree the bar reads one file and gets
# edited in the other.
#============================================================================

declared_target="$(awk -v d="$(conf_home)/.config/waybar/config" \
    '$1 == "link" && $2 == d { print $4 }' "$CONF_SCRATCH/waybar.rows")"
is "the config alias is declared relative, so the directory can be moved" \
   "config.jsonc" "$declared_target"
is "and that is where the generator leaves it after a save" \
   "config.jsonc" "$(readlink "$WB_CONF/config" 2>/dev/null)"

printf '\n%d passed, %d failed, %d skipped\n' "$PASS" "$FAIL" "$SKIP"
[ "$FAIL" -eq 0 ]
