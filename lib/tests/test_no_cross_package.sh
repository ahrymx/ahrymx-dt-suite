#!/usr/bin/env bash
#
# Conformance: no package reaches into another package's directory.
#
# This is the regression test for the thing `needs` replaced and nothing
# guarded. waybar's installer used to reach into ../wf-record-yad and install
# that package's binary on its behalf -- which put a copy over the symlink
# wf-record-yad's own installer had just made, and meant that installing waybar
# quietly installed something else. package.meta now says `needs:
# wf-record-yad` and bootstrap orders them, so the reach is gone; this is what
# stops it coming back.
#
# Two halves, because neither alone is enough:
#
#   What it DOES. Every `file` and `dir` row of every payload must have its
#   source inside that package's own directory. This is exact -- it reads the
#   installer's own declaration of what it copies and from where, with no
#   guessing -- and it is the half that would have caught the original sin.
#
#   What it SAYS. No install.sh or check.sh mentions another package's
#   directory in a line of code. This catches a reach that never appears in a
#   payload: shelling out to a sibling's installer, sourcing its library,
#   reading its config. Comments are stripped first, because the comment in
#   waybar/install.sh that explains the old behaviour names the very path it no
#   longer touches -- the explanation must stay legal.
#
# The comment stripper is a regular expression, not a shell parser: it cuts
# from the first '#' that starts a line or follows whitespace. A '#' inside a
# quoted string on the same line as a cross-package path would hide it. That is
# a contrived shape, and the payload half above is not fooled by it.
#
# Mutants run, with the number of checks each turns red:
#    2  have waybar install wf-record-yad's binary from a payload row
#    2  have settuings' installer name ../waybar in a variable
#    1  have waybar shell out to wf-record-yad's installer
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

ok() { PASS=$((PASS + 1)); }
no() {
    FAIL=$((FAIL + 1))
    printf 'FAIL: %s\n' "$1" >&2
    [ $# -lt 3 ] || printf '  expected: %s\n  actual:   %s\n' "$2" "$3" >&2
}
is() { if [ "$2" = "$3" ]; then ok; else no "$1" "$2" "$3"; fi; }

CONF_SCRATCH="$(mktemp -d)"
trap 'rm -rf "$CONF_SCRATCH"' EXIT
# shellcheck source=lib/tests/conformance.sh
. "$HERE/conformance.sh"

mapfile -t PACKAGES < <(meta_list)
is "there are packages to test" 1 "$([ "${#PACKAGES[@]}" -gt 0 ] && echo 1 || echo 0)"

#============================================================================
# What it does: every source it copies from is its own
#============================================================================

for pkg in "${PACKAGES[@]}"; do
    dir="$(meta_dir "$pkg")"

    # Only file and dir rows carry a source path. A link row's "source" is a
    # literal link target, which is relative on purpose, and the other kinds
    # have no source at all.
    foreign=""
    while IFS= read -r src; do
        [ -n "$src" ] || continue
        case "$src" in
            "$dir"/*|"$dir") ;;
            *) foreign="$foreign $src" ;;
        esac
    done < <(conf_payload_rows "$pkg" \
             | awk '$1 == "file" || $1 == "dir" { print $4 }')

    is "$pkg: every payload source is its own" "" "$foreign"
done

#============================================================================
# What it says: no code line names another package's directory
#============================================================================

# A path reference to package NAME, as a basic regular expression.
#
# Every package name contains a '.' now -- the <subdomain>.<subject> convention
# -- so the escaping that was here for ahrymx.yazi alone carries the whole set.
# Unescaped, `ahrymx.waybar` as a regex would also match `ahrymxXwaybar`, which
# is the direction that reports a reach nobody made.
#
# The scope is part of the path, and a package can be reached from any of them,
# so every scope is tried rather than the one the package happens to be in: a
# reach written as home/ahrymx.settuings from a tools package is still a reach.
path_pattern() {
    local escaped pat="" scope
    escaped="$(printf '%s' "$1" | sed 's/[.[\*^$]/\\&/g')"
    for scope in $META_ROOTS; do
        pat="$pat$scope/$escaped\\|"
    done
    printf '%s\\.\\./%s' "$pat" "$escaped"
}

# Shell code with comments removed. Cuts from a '#' at the start of a line or
# after whitespace; see the note at the top of this file for what that misses.
code_only() {
    sed -E 's/(^|[[:space:]])#.*$//' -- "$1"
}

for pkg in "${PACKAGES[@]}"; do
    for script in install.sh check.sh; do
        file="$(meta_dir "$pkg")/$script"
        [ -f "$file" ] || continue

        hits=""
        for other in "${PACKAGES[@]}"; do
            [ "$other" = "$pkg" ] && continue
            found="$(code_only "$file" | grep -n -- "$(path_pattern "$other")" || true)"
            [ -z "$found" ] || hits="$hits $script:$found"
        done

        is "$pkg/$script: names no other package's directory" "" "$hits"
    done
done

#============================================================================
# And the one declared exception, stated so it cannot drift into being an
# undeclared one
#
# settuings' Waybar plugin DOES write into waybar's destinations, to seed a
# config for someone who has settuings and not this checkout. That is a
# deliberate overlap between a running program and an installer, not a reach
# between two installers, and the paths are held to agreement by
# test_waybar_asset_paths.sh. It lives in a .py, which the scan above does not
# read -- so assert it is still only there.
#============================================================================

# Full names: a short name resolves on the command line but not here, and
# `meta_exists settuings` silently turned this whole block off when the
# subdomain went on the names.
if ! meta_exists ahrymx.settuings || ! meta_exists ahrymx.waybar; then
    no "ahrymx.settuings and ahrymx.waybar both exist" "both" "at least one absent"
else
    plugin="$REPO/home/ahrymx.settuings/settuings/plugins/waybar/service.py"
    is "the settuings/waybar overlap is still in the plugin, not the installer" 1 \
        "$([ -f "$plugin" ] && echo 1 || echo 0)"

    # The installer itself must be clean of it, which the loop above already
    # asserted; this names the file that is allowed to do it, so a reader of a
    # failure knows where to look.
    found="$(code_only "$REPO/home/ahrymx.settuings/install.sh" \
             | grep -c -- "$(path_pattern ahrymx.waybar)" || true)"
    is "settuings/install.sh does not seed waybar itself" 0 "$found"
fi

printf '\n%d passed, %d failed\n' "$PASS" "$FAIL"
[ "$FAIL" -eq 0 ]
