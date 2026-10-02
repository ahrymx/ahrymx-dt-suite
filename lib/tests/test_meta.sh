#!/usr/bin/env bash
#
# Tests for lib/meta.sh -- the package.meta parser and the dependency sort.
#
# This is the only new logic in the bootstrap layer that is not a thin wrapper
# around an existing installer, and two of its failure modes are silent:
#
#   - eval "META_$key=$val" instead of eval "META_$key=\$val" executes the
#     file's contents. Tested directly, by putting command substitution in a
#     value and checking it survives as text.
#   - a dependency cycle recurses until the process dies, with no message.
#     Tested on a two-package loop and on a self-dependency; with the check
#     removed, this file does not fail, it hangs.
#
# Both mutants were run. Unquoting the eval's right-hand side turns 12 checks
# red, one of which is the canary file actually being created by a value in a
# package.meta.
#
# Deliberately no `set -e`: every check runs, so one failure does not hide
# the rest.

# Every META_* variable is assigned by meta_load's eval, which shellcheck
# cannot follow, so reading one here always looks unassigned to it.
# shellcheck disable=SC2154

set -uo pipefail

HERE="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)"
REPO="$(cd -- "$HERE/../.." && pwd)"

# shellcheck source-path=SCRIPTDIR/../..
# shellcheck source=lib/common.sh
. "$REPO/lib/common.sh"
# shellcheck source=lib/meta.sh
. "$REPO/lib/meta.sh"

PASS=0
FAIL=0

ok() { PASS=$((PASS + 1)); }
no() {
    FAIL=$((FAIL + 1))
    printf 'FAIL: %s\n' "$1" >&2
    [ $# -lt 3 ] || printf '  expected: %s\n  actual:   %s\n' "$2" "$3" >&2
}

is() {  # is LABEL EXPECTED ACTUAL
    if [ "$2" = "$3" ]; then ok; else no "$1" "$2" "$3"; fi
}

# Both run the command in a subshell: a hard error in the library calls die,
# which exits, and that would take the harness down instead of failing a check.
succeeds() { if ( "${@:2}" ) >/dev/null 2>&1; then ok; else no "$1"; fi; }
fails()    { if ( "${@:2}" ) >/dev/null 2>&1; then no "$1"; else ok; fi; }

SCRATCH="$(mktemp -d)"
trap 'rm -rf "$SCRATCH"' EXIT
META_PACKAGES="$SCRATCH/packages"
mkdir -p "$META_PACKAGES"

# mkpkg NAME <<'EOF' ... EOF
mkpkg() {
    mkdir -p "$META_PACKAGES/$1"
    cat > "$META_PACKAGES/$1/package.meta"
}

#============================================================================
# Parsing
#============================================================================

mkpkg waybar <<'EOF'
# a comment, ignored
name: waybar
summary: Waybar taskbar -- config, styling and sensor helpers

   # an indented comment, also ignored
needs: settuings wf-record-yad
deps: waybar fonts-font-awesome
deps-optional: lm-sensors jq
surface: wayland
uninstall-args: --uninstall
check: check.sh
test: python3 -m pytest -q tests
EOF

succeeds "meta_load accepts a well-formed file" meta_load "$META_PACKAGES/waybar"
meta_load "$META_PACKAGES/waybar" >/dev/null 2>&1
is "name"            "waybar" "$META_name"
is "summary"         "Waybar taskbar -- config, styling and sensor helpers" "$META_summary"
is "needs"           "settuings wf-record-yad" "$META_needs"
is "deps"            "waybar fonts-font-awesome" "$META_deps"
is "deps-optional"   "lm-sensors jq" "$META_deps_optional"
is "surface"         "wayland" "$META_surface"
is "uninstall-args"  "--uninstall" "$META_uninstall_args"
is "check"           "check.sh" "$META_check"
is "test"            "python3 -m pytest -q tests" "$META_test"
is "install defaults to install.sh" "install.sh" "$META_install"
is "optional defaults to no"        "no"         "$META_optional"

# A value may contain colons: the split is on the FIRST one only.
mkpkg colons <<'EOF'
name: colons
summary: see https://example.com/x -- a bar: and a colon
EOF
meta_load "$META_PACKAGES/colons" >/dev/null 2>&1
is "value keeps later colons" "see https://example.com/x -- a bar: and a colon" "$META_summary"

# Whitespace around key and value is trimmed; an empty value is empty.
mkpkg spaces <<'EOF'
   name   :    spaces
summary:
EOF
meta_load "$META_PACKAGES/spaces" >/dev/null 2>&1
is "key and value are trimmed" "spaces" "$META_name"
is "an empty value is empty"   ""       "$META_summary"

# Last assignment wins, and meta_reset clears a value the next file omits.
mkpkg twice <<'EOF'
name: twice
summary: first
summary: second
EOF
meta_load "$META_PACKAGES/twice" >/dev/null 2>&1
is "a repeated key takes the last value" "second" "$META_summary"
mkpkg bare <<'EOF'
name: bare
EOF
meta_load "$META_PACKAGES/bare" >/dev/null 2>&1
is "a key absent from this file is cleared" "" "$META_summary"

# A final line with no trailing newline is still read.
mkdir -p "$META_PACKAGES/nonewline"
printf 'name: nonewline\nsummary: last line unterminated' \
    > "$META_PACKAGES/nonewline/package.meta"
meta_load "$META_PACKAGES/nonewline" >/dev/null 2>&1
is "a file not ending in a newline is fully read" "last line unterminated" "$META_summary"

#============================================================================
# The value is data, never code
#============================================================================

CANARY="$SCRATCH/canary"
mkpkg hostile <<EOF
name: hostile
summary: \$(touch "$CANARY") \`touch "$CANARY"\` \${HOME} ; touch "$CANARY"
deps: a && touch "$CANARY"
EOF
meta_load "$META_PACKAGES/hostile" >/dev/null 2>&1
if [ -e "$CANARY" ]; then
    no "a value must not be executed (canary file was created)"
else
    ok
fi
is "command substitution stays literal" \
   "\$(touch \"$CANARY\") \`touch \"$CANARY\"\` \${HOME} ; touch \"$CANARY\"" \
   "$META_summary"
is "a value is not expanded twice" "a && touch \"$CANARY\"" "$META_deps"

#============================================================================
# Rejection and tolerance
#============================================================================

mkpkg noname <<'EOF'
summary: a package that forgot its name
EOF
fails "a file with no name: is rejected" meta_load "$META_PACKAGES/noname"

mkpkg mismatch <<'EOF'
name: something-else
EOF
fails "name not matching the directory is rejected" meta_load "$META_PACKAGES/mismatch"

fails "a directory with no package.meta is rejected" \
    meta_load "$META_PACKAGES/does-not-exist"

# An unknown key is a warning, not a failure: a package.meta written for a
# newer bootstrap must still be readable by an older one.
mkpkg future <<'EOF'
name: future
summary: kept
flavour: a key this version does not know
not a key value line at all
EOF
succeeds "an unknown key and a junk line are tolerated" \
    meta_load "$META_PACKAGES/future"
meta_load "$META_PACKAGES/future" >/dev/null 2>&1
is "the rest of the file is still parsed" "kept" "$META_summary"

#============================================================================
# Ordering
#
# The graph:
#
#   top -> left  -> base
#       -> right -> base
#
# A diamond, so the checks below cover the three things that can go wrong in
# a DFS: a shared dependency emitted twice, a dependency emitted after the
# package that needs it, and a second branch never walked at all.
#============================================================================

mkpkg base  <<'EOF'
name: base
EOF
mkpkg left  <<'EOF'
name: left
needs: base
EOF
mkpkg right <<'EOF'
name: right
needs: base
EOF
mkpkg top   <<'EOF'
name: top
needs: left right
EOF

succeeds "meta_order resolves a diamond" meta_order top
meta_order top >/dev/null 2>&1
is "a diamond yields each package once, dependencies first" \
   "base left right top" "${MO_ORDER[*]}"

meta_order left right >/dev/null 2>&1
is "a shared dependency of two roots appears once" \
   "base left right" "${MO_ORDER[*]}"

meta_order base >/dev/null 2>&1
is "a package with no needs is just itself" "base" "${MO_ORDER[*]}"

# Cycles must be caught rather than recursed into.
mkpkg loop-a <<'EOF'
name: loop-a
needs: loop-b
EOF
mkpkg loop-b <<'EOF'
name: loop-b
needs: loop-a
EOF
out="$( (meta_order loop-a) 2>&1 )"
if [ -n "${out##*cycle*}" ]; then
    no "a dependency cycle is reported" "a message containing 'cycle'" "$out"
else
    ok
fi

mkpkg self <<'EOF'
name: self
needs: self
EOF
out="$( (meta_order self) 2>&1 )"
if [ -n "${out##*cycle*}" ]; then
    no "a self-dependency is reported as a cycle" "'cycle'" "$out"
else
    ok
fi

mkpkg dangling <<'EOF'
name: dangling
needs: nothing-by-that-name
EOF
fails "needs naming an absent package is an error" meta_order dangling
fails "an absent package named directly is an error" meta_order no-such-thing

#============================================================================
# meta_list / meta_exists
#============================================================================

mkdir -p "$META_PACKAGES/not-a-package"
list="$(meta_list | tr '\n' ' ')"
if [ -z "${list##*not-a-package*}" ]; then
    no "meta_list skips a directory with no package.meta" "no 'not-a-package'" "$list"
else
    ok
fi
if [ -n "${list##*waybar*}" ]; then
    no "meta_list finds a package" "'waybar' in the list" "$list"
else
    ok
fi
succeeds "meta_exists finds a package"      meta_exists waybar
fails    "meta_exists rejects a non-package" meta_exists not-a-package

#============================================================================
# The real packages in this repo must all parse, and must sort
#============================================================================

META_PACKAGES="$REPO/packages"
real_fail=0
while IFS= read -r pkg; do
    meta_load "$META_PACKAGES/$pkg" >/dev/null 2>&1 || real_fail=1
done < <(meta_list)
is "every package.meta in this repo parses" 0 "$real_fail"

if [ -n "$(meta_list)" ]; then
    # shellcheck disable=SC2046  # intentional split: one argument per package
    succeeds "every package in this repo sorts" meta_order $(meta_list)
fi

printf '\n%d passed, %d failed\n' "$PASS" "$FAIL"
[ "$FAIL" -eq 0 ]
