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
META_REPO="$SCRATCH"
for _scope in $META_ROOTS; do mkdir -p "$SCRATCH/$_scope"; done

# mkpkg NAME <<'EOF' ... EOF            -- in home/, the common case
# mkpkg SCOPE/NAME <<'EOF' ... EOF      -- in a named scope
#
# A bare name goes under home/ because most of these fixtures are testing the
# parser, where the scope is beside the point. The ones testing scope say so.
mkpkg() {
    local path="$1"
    case "$path" in */*) ;; *) path="home/$path" ;; esac
    mkdir -p "$META_REPO/$path"
    cat > "$META_REPO/$path/package.meta"
}

# Where mkpkg put it, for the assertions that pass meta_load a directory.
pdir() {
    case "$1" in */*) printf '%s/%s\n' "$META_REPO" "$1" ;;
                   *) printf '%s/home/%s\n' "$META_REPO" "$1" ;; esac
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

succeeds "meta_load accepts a well-formed file" meta_load "$(pdir waybar)"
meta_load "$(pdir waybar)" >/dev/null 2>&1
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

# A value may contain colons: the split is on the FIRST one only.
mkpkg colons <<'EOF'
name: colons
summary: see https://example.com/x -- a bar: and a colon
EOF
meta_load "$(pdir colons)" >/dev/null 2>&1
is "value keeps later colons" "see https://example.com/x -- a bar: and a colon" "$META_summary"

# Whitespace around key and value is trimmed; an empty value is empty.
mkpkg spaces <<'EOF'
   name   :    spaces
summary:
EOF
meta_load "$(pdir spaces)" >/dev/null 2>&1
is "key and value are trimmed" "spaces" "$META_name"
is "an empty value is empty"   ""       "$META_summary"

# Last assignment wins, and meta_reset clears a value the next file omits.
mkpkg twice <<'EOF'
name: twice
summary: first
summary: second
EOF
meta_load "$(pdir twice)" >/dev/null 2>&1
is "a repeated key takes the last value" "second" "$META_summary"
mkpkg bare <<'EOF'
name: bare
EOF
meta_load "$(pdir bare)" >/dev/null 2>&1
is "a key absent from this file is cleared" "" "$META_summary"

# A final line with no trailing newline is still read.
mkdir -p "$META_REPO/home/nonewline"
printf 'name: nonewline\nsummary: last line unterminated' \
    > "$META_REPO/home/nonewline/package.meta"
meta_load "$(pdir nonewline)" >/dev/null 2>&1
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
meta_load "$(pdir hostile)" >/dev/null 2>&1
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
fails "a file with no name: is rejected" meta_load "$(pdir noname)"

mkpkg mismatch <<'EOF'
name: something-else
EOF
fails "name not matching the directory is rejected" meta_load "$(pdir mismatch)"

fails "a directory with no package.meta is rejected" \
    meta_load "$(pdir does-not-exist)"

# An unknown key is a warning, not a failure: a package.meta written for a
# newer bootstrap must still be readable by an older one.
mkpkg future <<'EOF'
name: future
summary: kept
flavour: a key this version does not know
not a key value line at all
EOF
succeeds "an unknown key and a junk line are tolerated" \
    meta_load "$(pdir future)"
meta_load "$(pdir future)" >/dev/null 2>&1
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

mkdir -p "$META_REPO/home/not-a-package"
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
# Scope
#
# Scope is derived from the directory, never parsed, so these are the checks
# that a package cannot claim to be something it is not.
#
# Mutant measured: replacing the `case " $META_ROOTS "` arm in meta_load with a
# bare `META_scope="$parent"` -- so any parent directory is accepted -- turns 1
# red, the out-of-scope package. Only one, because every other fixture here is
# in a real scope and a permissive check answers those identically. That is the
# shape worth knowing about: this block's other five checks would all pass with
# the validation gone.
#============================================================================

mkpkg system/sys-thing <<'EOF'
name: sys-thing
EOF
meta_load "$(pdir system/sys-thing)" >/dev/null 2>&1
is "scope comes from the directory" "system" "$META_scope"

meta_load "$(pdir waybar)" >/dev/null 2>&1
is "a home package reports home" "home" "$META_scope"

# `scope:` is not a key, so writing one is an unknown-key warning and cannot
# change the answer. This is the check that the derivation is not overridable.
mkpkg liar <<'EOF'
name: liar
scope: system
EOF
meta_load "$(pdir liar)" >/dev/null 2>&1
is "a package cannot declare its own scope" "home" "$META_scope"

mkdir -p "$META_REPO/elsewhere/stray"
printf 'name: stray\n' > "$META_REPO/elsewhere/stray/package.meta"
fails "a package outside every scope is rejected" \
    meta_load "$META_REPO/elsewhere/stray"

is "meta_scope_of reads the scope without loading" \
   "system" "$(meta_scope_of sys-thing)"

#============================================================================
# meta_dir and meta_resolve
#============================================================================

is "meta_dir finds a package in home"   "$META_REPO/home/waybar"        "$(meta_dir waybar)"
is "meta_dir finds a package in system" "$META_REPO/system/sys-thing"   "$(meta_dir sys-thing)"
fails "meta_dir refuses an absent name" meta_dir no-such-thing

mkpkg ahrymx.dotted <<'EOF'
name: ahrymx.dotted
EOF
is "meta_resolve passes a full name through" \
   "ahrymx.dotted" "$(meta_resolve ahrymx.dotted)"
is "meta_resolve expands the part after the dot" \
   "ahrymx.dotted" "$(meta_resolve dotted)"
fails "meta_resolve refuses a name that matches nothing" meta_resolve nope

# Two packages whose subject is the same: the short form must refuse rather
# than pick. This is the whole reason resolution is a function and not a
# ${x#*.} at each call site. Mutant measured: returning hits[0] on ambiguity
# turns 2 red.
mkpkg system/debian.dotted <<'EOF'
name: debian.dotted
EOF
fails "meta_resolve refuses an ambiguous short name" meta_resolve dotted
out="$( (meta_resolve dotted) 2>&1 )"
if [ -n "${out##*ahrymx.dotted*}" ] || [ -n "${out##*debian.dotted*}" ]; then
    no "an ambiguous short name names both candidates" \
       "both names in the message" "$out"
else
    ok
fi

#============================================================================
# Phase ordering
#
# The phase comes from the scope and outranks `needs`.
#
# Mutants measured: deleting the _meta_order_by_phase call turns 1 red -- the
# three-scope check below, and only that one. "a home package may need a
# system one" passes either way, because the DFS already emits a dependency
# before the thing that needs it; it is not evidence of a phase at all, which
# is why the three-scope check names its packages in the wrong order on
# purpose. Removing the gradient `die` turns 1 red.
#============================================================================

mkpkg home/needs-sys <<'EOF'
name: needs-sys
needs: sys-thing
EOF
meta_order needs-sys >/dev/null 2>&1
is "a home package may need a system one" \
   "sys-thing needs-sys" "${MO_ORDER[*]}"

# Named home-first, so only the phase partition can produce this order.
mkpkg tools/a-tool <<'EOF'
name: a-tool
EOF
meta_order a-tool base sys-thing >/dev/null 2>&1
is "system comes before home, and home before tools" \
   "sys-thing base a-tool" "${MO_ORDER[*]}"

# The gradient only points one way: a system package needing a home one asks
# for the user's files before root has run, which no order can deliver.
mkpkg system/backwards <<'EOF'
name: backwards
needs: base
EOF
fails "a system package cannot need a home one" meta_order backwards
out="$( (meta_order backwards) 2>&1 )"
if [ -n "${out##*cannot need*}" ]; then
    no "the gradient error says what is wrong" "'cannot need'" "$out"
else
    ok
fi

#============================================================================
# meta_list / meta_list_grouped
#============================================================================

is "meta_list takes a scope" "a-tool" "$(meta_list tools | tr '\n' ' ' | sed 's/ $//')"

# Grouped output must be ordered by area, or a caller that prints a heading
# when the area changes prints the same heading twice -- which --list did, with
# `terminal` appearing above and below `control` and `desktop`. Mutant
# measured: dropping the `| sort` turns 1 red.
mkpkg grouped/x 2>/dev/null <<'EOF' || true
name: x
EOF
mkdir -p "$META_REPO/home/g-one" "$META_REPO/home/g-two" "$META_REPO/home/g-three"
printf 'name: g-one\narea: zulu\n'   > "$META_REPO/home/g-one/package.meta"
printf 'name: g-two\narea: alpha\n'  > "$META_REPO/home/g-two/package.meta"
printf 'name: g-three\narea: zulu\n' > "$META_REPO/home/g-three/package.meta"
grouped="$(meta_list_grouped home | grep '^g-' | tr '\n' ' ')"
is "meta_list_grouped puts one area's packages together" \
   "g-two g-one g-three " "$grouped"

#============================================================================
# The real packages in this repo must all parse, and must sort
#============================================================================

META_REPO="$REPO"
real_fail=0
while IFS= read -r pkg; do
    meta_load "$(meta_dir "$pkg")" >/dev/null 2>&1 || real_fail=1
done < <(meta_list)
is "every package.meta in this repo parses" 0 "$real_fail"

if [ -n "$(meta_list)" ]; then
    # shellcheck disable=SC2046  # intentional split: one argument per package
    succeeds "every package in this repo sorts" meta_order $(meta_list)
fi

# The naming convention, over the real tree: <subdomain>.<subject>, lowercase,
# exactly one dot, hyphens inside segments. Checked here rather than in a
# conformance test because it is a property of the name, which is this file's
# subject. A leading dot is the one that matters most -- meta_list globs */*/
# and would not see the package at all -- so it is checked against the
# directories directly, not through meta_list, which cannot see them either.
bad_names=""
while IFS= read -r pkg; do
    case "$pkg" in
        *.*.*)                  bad_names="$bad_names $pkg(two dots)" ;;
        *[!a-z0-9.-]*)           bad_names="$bad_names $pkg(not lowercase)" ;;
        .*)                      bad_names="$bad_names $pkg(leading dot)" ;;
        *.)                      bad_names="$bad_names $pkg(trailing dot)" ;;
        -*|*-)                   bad_names="$bad_names $pkg(edge hyphen)" ;;
        *.*)                     : ;;
        *)                      bad_names="$bad_names $pkg(no dot)" ;;
    esac
done < <(meta_list)
is "every package name is <subdomain>.<subject>" "" "$bad_names"

hidden=""
for _scope in $META_ROOTS; do
    for _d in "$REPO/$_scope"/.*/; do
        [ -f "$_d/package.meta" ] || continue
        hidden="$hidden $(basename -- "${_d%/}")"
    done
done
is "no package directory is hidden from the glob" "" "$hidden"

# A name must be unique across scopes: meta_dir returns the first match, so a
# duplicate would shadow silently rather than fail.
dupes="$(meta_list | sort | uniq -d | tr '\n' ' ')"
is "no package name appears in two scopes" "" "$dupes"

printf '\n%d passed, %d failed\n' "$PASS" "$FAIL"
[ "$FAIL" -eq 0 ]
