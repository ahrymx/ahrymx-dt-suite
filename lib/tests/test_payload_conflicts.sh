#!/usr/bin/env bash
#
# Conformance: no two packages claim the same destination.
#
# Every installer here promises not to delete anything it did not create. Two
# packages owning one path breaks that promise in a way no single installer can
# see: the second install backs up the first's file and replaces it, and the
# first uninstall then removes a file the second believes it owns. The reports
# stay cheerful throughout.
#
# All six are asked with ONE scratch HOME, which is the only way the comparison
# means anything -- ask each with its own and every path differs by
# construction.
#
# Two separate claims are tested:
#
#   Destinations, across packages. A path may appear once in the whole repo.
#
#   Destinations, within one package. A path twice in one payload is a
#   different bug with the same cause: the backward uninstall walk would reach
#   it twice, and the second visit reports "kept" on a file the first already
#   removed. The one legitimate repetition is a `legacy` row reclaiming an older
#   version's name, which by definition is not also a current destination --
#   so the rule holds there too.
#
# Nesting is checked as well as equality: a `dir` row owning a tree that
# another package's `file` row writes into is the same collision wearing a
# different path.
#
# Mutants run, with the number of checks each turns red:
#    2  give wf-record-yad's desktop row devpods' destination
#    2  repeat one of waybar's rows inside its own payload
#    1  make kitty-plugins' dir row own the tree settuings installs into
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

mapfile -t PACKAGES < <(meta_list)
is "there are packages to test" 1 "$([ "${#PACKAGES[@]}" -gt 0 ] && echo 1 || echo 0)"

#============================================================================
# Collect every claim: one "DEST PKG KIND" line per payload row
#============================================================================

CLAIMS="$CONF_SCRATCH/claims"
: > "$CLAIMS"

for pkg in "${PACKAGES[@]}"; do
    rows="$(conf_payload_rows "$pkg")"
    is "$pkg: --payload answered" 1 "$([ -n "$rows" ] && echo 1 || echo 0)"
    printf '%s\n' "$rows" \
        | awk -v p="$pkg" 'NF >= 2 { print $2, p, $1 }' >> "$CLAIMS"
done

claim_count="$(wc -l < "$CLAIMS")"
is "claims were collected" 1 "$([ "$claim_count" -gt 0 ] && echo 1 || echo 0)"

#============================================================================
# The same destination twice, in any two packages or in one
#============================================================================

dupes="$(awk '{ print $1 }' "$CLAIMS" | sort | uniq -d)"
if [ -z "$dupes" ]; then
    ok
else
    detail=""
    while IFS= read -r d; do
        detail="$detail
  $d claimed by: $(awk -v d="$d" '$1 == d { printf "%s(%s) ", $2, $3 }' "$CLAIMS")"
    done <<< "$dupes"
    no "no destination is claimed twice" "each path claimed once" "$detail"
fi

#============================================================================
# One package's dir row containing another package's destination
#
# A tree is removed wholesale when it is ours, so anything inside it goes with
# it -- including a file a different package put there and still believes in.
#============================================================================

nested=""
while read -r dest owner kind; do
    [ "$kind" = dir ] || continue
    while read -r other_dest other_owner _; do
        [ "$other_owner" = "$owner" ] && continue
        case "$other_dest" in
            "$dest"/*) nested="$nested [$other_owner:$other_dest inside $owner:$dest]" ;;
        esac
    done < "$CLAIMS"
done < "$CLAIMS"
is "no package's destination sits inside another's tree" "" "$nested"

#============================================================================
# The same, under non-default destinations
#
# Every installer takes a flag that moves where it writes, and two packages can
# agree on nothing by default and collide the moment one is redirected. The
# shared bin dir is the realistic case: four of these install an executable
# there, and --bin-dir is how someone with ~/bin instead of ~/.local/bin uses
# this repo at all.
#============================================================================

SHARED_BIN="$CONF_SCRATCH/shared-bin"
: > "$CONF_SCRATCH/claims-bin"

for pkg in "${PACKAGES[@]}"; do
    # Not every package has --bin-dir; the ones that do must not collide in it.
    conf_run "$pkg" --bin-dir "$SHARED_BIN" --payload
    [ "$RC" -eq 0 ] || continue
    printf '%s\n' "$OUT" | grep -E '^  [a-z]+ +[^ ]' \
        | awk -v p="$pkg" 'NF >= 2 { print $2, p, $1 }' >> "$CONF_SCRATCH/claims-bin"
done

# Not vacuous: a check for duplicates among nothing passes forever. At least
# two packages must actually have been redirected into that one directory.
sharers="$(awk -v b="$SHARED_BIN/" 'index($1, b) == 1 { print $2 }' \
           "$CONF_SCRATCH/claims-bin" | sort -u | wc -l)"
is "at least two packages write into the shared bin dir" 1 \
    "$([ "$sharers" -ge 2 ] && echo 1 || echo 0)"

bin_dupes="$(awk '{ print $1 }' "$CONF_SCRATCH/claims-bin" | sort | uniq -d)"
if [ -z "$bin_dupes" ]; then
    ok
else
    detail=""
    while IFS= read -r d; do
        detail="$detail
  $d claimed by: $(awk -v d="$d" '$1 == d { printf "%s(%s) ", $2, $3 }' "$CONF_SCRATCH/claims-bin")"
    done <<< "$bin_dupes"
    no "no collision when every package shares one --bin-dir" \
       "each path claimed once" "$detail"
fi

#============================================================================
# The harness itself: a planted duplicate must be caught
#
# Without this, every check above passes just as well on an empty claims file,
# and the suite would go green the day --payload stopped printing rows.
#============================================================================

planted="$CONF_SCRATCH/planted"
cp "$CLAIMS" "$planted"
head -1 "$CLAIMS" >> "$planted"
planted_dupes="$(awk '{ print $1 }' "$planted" | sort | uniq -d)"
is "a planted duplicate is detected" 1 \
    "$([ -n "$planted_dupes" ] && echo 1 || echo 0)"

printf '\n%d passed, %d failed\n' "$PASS" "$FAIL"
[ "$FAIL" -eq 0 ]
