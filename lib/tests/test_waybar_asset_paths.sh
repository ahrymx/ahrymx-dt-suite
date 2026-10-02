#!/usr/bin/env bash
#
# Conformance: settuings' Waybar plugin and waybar's installer agree about
# which files live where.
#
# This is the one place in the repo where two things write the same paths, and
# it is deliberate. settuings is a settings TUI someone may have without this
# checkout; when they save a Waybar config through it, it seeds style.css and
# the cpu-sensors script alongside the config it writes, each behind an
# `if not exists()` guard, so it only ever fills in what waybar's installer has
# not already placed. Decision for this round: document the overlap and assert
# the agreement, rather than taking the seeding away -- it is what makes the
# plugin useful on a machine where this repo was never cloned.
#
# What makes it worth a test of its own is the shape of the failure. Rename a
# file on one side -- as cpu-sensors.sh -> cpu-sensors.py was -- and nothing
# breaks loudly. The installer places cpu-sensors.py, the plugin seeds
# cpu-sensors.sh because it does not exist, the bar runs whichever its config
# names, and `waybar --uninstall` leaves the other one behind forever, because
# it was never declared. Every other test in this directory passes.
#
# So this one is behavioural on both sides: it RUNS the plugin's save into a
# scratch directory and compares the files that actually appear against the
# destinations waybar's installer actually declares for the same directory.
# Nothing is grepped out of either source, and neither side holds a copy of the
# other's list.
#
# Mutants run, with the number of checks each turns red:
#    2  drop the cpu-sensors row from waybar's payload
#    2  have the plugin seed waybar-style.css instead of style.css
#    1  have the plugin seed cpu-sensors.sh while the installer places .py
#    1  point waybar's config alias at config.json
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

META_PACKAGES="$REPO/packages"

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

CONF_REPO="$REPO"
CONF_SCRATCH="$(mktemp -d)"
trap 'rm -rf "$CONF_SCRATCH"' EXIT
# shellcheck source=lib/tests/conformance.sh
. "$HERE/conformance.sh"

PLUGIN="$REPO/packages/settuings/settuings/plugins/waybar/service.py"

if ! meta_exists settuings || ! meta_exists waybar; then
    printf 'skipped: both settuings and waybar are needed\n'
    exit 0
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
# What the plugin actually seeds
#
# Run its save into an empty directory and look. The plugin finds this repo's
# packages/waybar by walking up for it, and SETTUINGS_WAYBAR_PACKAGE_DIR
# overrides that -- pinned here so the test is about this checkout and not
# about whatever else is above it on disk.
#============================================================================

SEEDED="$CONF_SCRATCH/seeded"
mkdir -p "$SEEDED"

if ! SETTUINGS_WAYBAR_PACKAGE_DIR="$REPO/packages/waybar" \
     python3 - "$SEEDED" "$REPO/packages/settuings" \
         > "$CONF_SCRATCH/seed.out" 2>&1 <<'PY'
import pathlib
import sys

# The package directory is passed in rather than derived: this script arrives on
# stdin, so __file__ is "<stdin>" and anything resolved from it would silently
# mean "whatever directory the test was run from".
root = pathlib.Path(sys.argv[1])
sys.path.insert(0, sys.argv[2])

from settuings.plugins.waybar.service import WaybarConfigService, WaybarState

svc = WaybarConfigService(target_config_path=root / "config.jsonc")
saved, message = svc.save_state(WaybarState())
if not saved:
    sys.exit("save_state refused: " + message)

for p in sorted(root.rglob("*")):
    rel = p.relative_to(root)
    if p.is_symlink():
        print("link", rel, pathlib.Path(p).readlink())
    elif p.is_dir():
        print("dir", rel)
    else:
        print("file", rel)
PY
then
    no "the plugin's save runs" "exit 0" "$(cat "$CONF_SCRATCH/seed.out")"
    printf '\n%d passed, %d failed\n' "$PASS" "$FAIL"
    exit 1
fi
ok

seed_lines="$(cat "$CONF_SCRATCH/seed.out")"
is "the plugin seeded something" 1 "$([ -n "$seed_lines" ] && echo 1 || echo 0)"

#============================================================================
# What waybar's installer declares for the same directory
#============================================================================

conf_run waybar --target "$SEEDED" --bin-dir "$CONF_SCRATCH/bin" --payload
is "waybar answers --payload for that directory" 0 "$RC"

DECLARED="$CONF_SCRATCH/declared"
printf '%s\n' "$OUT" | grep -E '^  [a-z]+ +[^ ]' \
    | awk -v base="$SEEDED/" 'index($2, base) == 1 { print substr($2, length(base) + 1) }' \
    | sort > "$DECLARED"

is "waybar declares files in that directory" 1 \
    "$([ -s "$DECLARED" ] && echo 1 || echo 0)"

#============================================================================
# Every path the plugin writes is one waybar declares
#
# The other direction is NOT required: waybar installs more than the plugin
# seeds, which is correct -- the plugin fills gaps, it does not mirror the
# package.
#============================================================================

undeclared=""
while read -r kind rel _; do
    [ -n "$rel" ] || continue
    # A directory the plugin had to create to put a file in is not itself a
    # claim; the file inside it is, and that is what is checked.
    [ "$kind" = dir ] && continue
    if ! grep -qxF -- "$rel" "$DECLARED"; then
        undeclared="$undeclared $rel"
    fi
done <<< "$seed_lines"

is "every file the plugin seeds is declared by waybar's installer" "" "$undeclared"

# Named individually too, so a failure says which asset drifted rather than
# just that something did. These are the two the plugin copies out of
# packages/waybar; the config and its alias it writes itself.
for rel in style.css scripts/cpu-sensors.py config.jsonc config; do
    seeded_it="$(printf '%s\n' "$seed_lines" | awk -v r="$rel" '$2 == r { print 1 }' | head -1)"
    is "the plugin seeds $rel" 1 "${seeded_it:-0}"
    if grep -qxF -- "$rel" "$DECLARED"; then ok
    else no "waybar's installer declares $rel" "declared" "$(tr '\n' ' ' < "$DECLARED")"; fi
done

#============================================================================
# The config alias points where both sides think it does
#
# waybar declares a `link` row with a relative target; the plugin writes the
# same symlink with target.name. If those ever disagree the bar reads one file
# and gets edited in the other.
#============================================================================

plugin_target="$(printf '%s\n' "$seed_lines" | awk '$1 == "link" && $2 == "config" { print $3 }')"
declared_target="$(printf '%s\n' "$OUT" \
                   | awk -v d="$SEEDED/config" '$1 == "link" && $2 == d { print $4 }')"
is "the config alias agrees on its target" "$plugin_target" "$declared_target"
is "and it is relative, so the directory can be moved" "config.jsonc" "$plugin_target"

#============================================================================
# The assets the plugin copies are still in packages/waybar under those names
#
# _package_asset returns None when a name is wrong, and the seeding step is
# documented as optional -- so a rename on the waybar side would make the
# plugin quietly stop seeding rather than fail.
#============================================================================

for asset in style.css scripts/cpu-sensors.py; do
    if [ -f "$REPO/packages/waybar/$asset" ]; then ok
    else no "packages/waybar still ships $asset" "present" "missing"; fi
done

printf '\n%d passed, %d failed, %d skipped\n' "$PASS" "$FAIL" "$SKIP"
[ "$FAIL" -eq 0 ]
