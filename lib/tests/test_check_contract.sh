#!/usr/bin/env bash
#
# Conformance: every package has a check.sh, and they all behave the same way.
#
# A check script verifies the REPOSITORY -- that the files a package ships are
# there, parse, and agree with each other. It is not the test suite
# (package.meta's `test:` names that) and it does not look at an installed
# machine (`install.sh --status` does that). Three of these did not exist before
# this round and one of the three that did exited at its first failure and
# announced success with a banner.
#
# The contract, which lib/check.sh implements and this enforces:
#
#   - package.meta names it, so ./check and bootstrap --check both find it
#   - it aggregates: no `set -e`, every check runs
#   - --quiet reports problems only, and still ends with the summary
#   - the last line is exactly "N error(s), M warning(s)"
#   - exit non-zero if N > 0; warnings never fail a run
#   - -h and --help print the same thing and exit 0; an unknown option is
#     refused non-zero on stderr
#
# The last two rows of that list cannot be tested by running the six scripts on
# a clean checkout, because on a clean checkout none of them has an error to
# report. They are tested against lib/check.sh directly, which is where the rule
# actually lives.
#
# Mutants run against lib/check.sh, a check script or a package.meta, with the
# number of checks each turns red:
#
#   23  change the wording of the summary line
#   12  make a warning count towards the error total
#   11  stop `bad` incrementing the error total
#    4  drop a check script's chk_parse_args call (so --quiet and -h stop working)
#    3  print something after chk_summary
#    1  add `set -e` to a check script
#    1  let --quiet silence warnings
#    1  remove `check: check.sh` from a package.meta
#    1  take the +x off a check script
#    1  make chk_file pass on a file that is not there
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

SCRATCH="$(mktemp -d)"
trap 'rm -rf "$SCRATCH"' EXIT

OUT=""
ERR=""
RC=0

# run_check PKG ARGS... -- in the package's own directory, with a scratch HOME so
# nothing it probes can read the real one.
run_check() {
    local pkg="$1"
    shift
    mkdir -p "$SCRATCH/home"
    ( cd "$REPO/packages/$pkg" \
      && HOME="$SCRATCH/home" bash check.sh "$@" ) \
      > "$SCRATCH/out" 2> "$SCRATCH/err"
    RC=$?
    OUT="$(cat "$SCRATCH/out")"
    ERR="$(cat "$SCRATCH/err")"
}

last_line() { printf '%s\n' "$1" | grep -vE '^[[:space:]]*$' | tail -1; }

mapfile -t PACKAGES < <(meta_list)
is "there are packages to test" 1 "$([ "${#PACKAGES[@]}" -gt 0 ] && echo 1 || echo 0)"

#============================================================================
# Every package has one, and package.meta says so
#============================================================================

for pkg in "${PACKAGES[@]}"; do
    if meta_load "$META_PACKAGES/$pkg" >/dev/null 2>&1; then ok
    else no "$pkg: package.meta parses" "parses" "does not"; continue; fi

    is "$pkg: package.meta names a check script" "check.sh" "$META_check"
    if [ -f "$REPO/packages/$pkg/check.sh" ]; then ok
    else no "$pkg: check.sh exists" "present" "missing"; fi

    # ./check and bootstrap --check both run it as ./check.sh, so a missing +x
    # is exit 126 and "Permission denied" rather than a check that failed.
    # Three of these shipped without it for about ten minutes.
    if [ -x "$REPO/packages/$pkg/check.sh" ]; then ok
    else no "$pkg: check.sh is executable" "executable" "not executable"; fi
done

#============================================================================
# No `set -e`
#
# The whole point is that one failure does not hide the rest. Read rather than
# inferred: a script that exits early looks identical to a clean one until
# something fails, which is exactly when nobody is reading carefully.
#============================================================================

for pkg in "${PACKAGES[@]}"; do
    file="$REPO/packages/$pkg/check.sh"
    [ -f "$file" ] || continue
    offending="$(grep -nE '^[[:space:]]*set[[:space:]]+-[a-z]*e' -- "$file" || true)"
    is "$pkg/check.sh does not set -e" "" "$offending"
done

#============================================================================
# The summary line, and exit 0 on a clean checkout
#
# This repo is the clean checkout, so every one of them must pass here. A check
# script that cannot go green on the repo it ships with is noise nobody will
# read twice.
#============================================================================

SUMMARY_RE='^[0-9]+ error\(s\), [0-9]+ warning\(s\)$'

for pkg in "${PACKAGES[@]}"; do
    [ -f "$REPO/packages/$pkg/check.sh" ] || continue

    run_check "$pkg"
    is "$pkg/check.sh passes on this checkout" 0 "$RC"

    summary="$(last_line "$OUT")"
    if grep -qE "$SUMMARY_RE" <<< "$summary"; then ok
    else no "$pkg/check.sh ends with the agreed summary" \
            "N error(s), M warning(s)" "$summary"; fi

    is "$pkg/check.sh reports no errors" "0" "${summary%% *}"

    # Nothing may print after the summary, because that is the line ./check
    # picks up and shows on its one-line report.
    is "$pkg/check.sh says nothing after the summary" "$summary" \
        "$(printf '%s\n' "$OUT" | tail -1)"
done

#============================================================================
# --quiet
#============================================================================

for pkg in "${PACKAGES[@]}"; do
    [ -f "$REPO/packages/$pkg/check.sh" ] || continue

    run_check "$pkg" --quiet
    is "$pkg/check.sh --quiet exits 0" 0 "$RC"

    summary="$(last_line "$OUT")"
    if grep -qE "$SUMMARY_RE" <<< "$summary"; then ok
    else no "$pkg/check.sh --quiet still ends with the summary" \
            "N error(s), M warning(s)" "$summary"; fi

    # The point of --quiet: the passing checks go away.
    oks="$(grep -c '^  ok ' <<< "$OUT" || true)"
    is "$pkg/check.sh --quiet prints no ok lines" 0 "$oks"

    # And -q is the same flag.
    quiet_out="$OUT"
    run_check "$pkg" -q
    is "$pkg/check.sh -q means --quiet" "$quiet_out" "$OUT"
done

#============================================================================
# Help, and an unknown option
#============================================================================

for pkg in "${PACKAGES[@]}"; do
    [ -f "$REPO/packages/$pkg/check.sh" ] || continue

    run_check "$pkg" -h
    is "$pkg/check.sh -h exits 0" 0 "$RC"
    short="$OUT"
    is "$pkg/check.sh -h says something" 1 "$([ -n "$short" ] && echo 1 || echo 0)"
    if grep -qF -- "--quiet" <<< "$short"; then ok
    else no "$pkg/check.sh -h mentions --quiet" "named in the help" "$short"; fi

    run_check "$pkg" --help
    is "$pkg/check.sh --help exits 0" 0 "$RC"
    is "$pkg/check.sh --help matches -h" "$short" "$OUT"

    run_check "$pkg" --definitely-not-a-real-flag
    if [ "$RC" -eq 0 ]; then
        no "$pkg/check.sh refuses an unknown option" "non-zero" "0"
    else
        ok
    fi
    if grep -qF -- "--definitely-not-a-real-flag" <<< "$ERR"; then ok
    else no "$pkg/check.sh names the bad option on stderr" \
            "the option, on stderr" "$ERR"; fi
done

#============================================================================
# lib/check.sh itself: the two rules a clean checkout cannot exercise
#
# An error must fail the run and a warning must not, and --quiet must never
# silence either. Tested against the library, because that is where the rule is
# and because forcing a real check script to fail would mean breaking the repo.
#============================================================================

probe() {  # probe BODY -- run BODY in a subshell with lib/check.sh loaded
    ( set -uo pipefail
      # shellcheck source=lib/check.sh
      . "$REPO/lib/check.sh"
      eval "$1" ) > "$SCRATCH/out" 2>&1
    RC=$?
    OUT="$(cat "$SCRATCH/out")"
}

probe 'chk_summary'
is "a clean run exits 0"            0 "$RC"
is "and says so"                    "0 error(s), 0 warning(s)" "$(last_line "$OUT")"

probe 'warn "something is odd"; chk_summary'
is "a warning does not fail the run" 0 "$RC"
is "and is counted"                  "0 error(s), 1 warning(s)" "$(last_line "$OUT")"

probe 'bad "something is broken"; chk_summary'
is "an error fails the run"          1 "$RC"
is "and is counted"                  "1 error(s), 0 warning(s)" "$(last_line "$OUT")"

probe 'bad one; bad two; warn three; chk_summary'
is "they all count"                  "2 error(s), 1 warning(s)" "$(last_line "$OUT")"
is "and any error fails the run"     1 "$RC"

probe 'CHK_QUIET=1; ok "fine"; head_ "Heading"; say "chatter"; chk_summary'
is "--quiet silences ok, headings and chatter" "0 error(s), 0 warning(s)" \
    "$(printf '%s\n' "$OUT" | grep -vE '^[[:space:]]*$' | tr '\n' '|' | sed 's/|$//')"

probe 'CHK_QUIET=1; warn "still said"; bad "also said"; chk_summary'
if grep -qF -- "still said" <<< "$OUT" && grep -qF -- "also said" <<< "$OUT"; then ok
else no "--quiet never silences a warning or an error" \
        "both printed" "$OUT"; fi
is "and the run still fails"         1 "$RC"

#============================================================================
# The library's shared checks
#============================================================================

probe 'cd "'"$SCRATCH"'" && : > present && chk_file present && chk_summary'
is "chk_file passes on a file that is there" 0 "$RC"
probe 'cd "'"$SCRATCH"'" && chk_file absent; chk_summary'
is "chk_file fails on a file that is not"    1 "$RC"

probe 'cd "'"$SCRATCH"'" && : > plain && chk_exec plain; chk_summary'
is "chk_exec fails on a file without +x"     1 "$RC"
probe 'cd "'"$SCRATCH"'" && : > runme && chmod +x runme && chk_exec runme && chk_summary'
is "chk_exec passes once it has +x"          0 "$RC"

probe 'cd "'"$SCRATCH"'" && printf "if true; then\n" > broken.sh && chk_bash_syntax broken.sh; chk_summary'
is "chk_bash_syntax fails on an unfinished if" 1 "$RC"

probe 'cd "'"$SCRATCH"'" && printf "def f(\n" > broken.py && chk_python_syntax broken.py; chk_summary'
is "chk_python_syntax fails on bad Python"     1 "$RC"

probe 'cd "'"$SCRATCH"'" && printf "{\"a\":\n" > broken.json && chk_json broken.json; chk_summary'
is "chk_json fails on truncated JSON"          1 "$RC"

probe 'cd "'"$SCRATCH"'" && printf "a = [1\n" > broken.toml && chk_toml broken.toml; chk_summary'
is "chk_toml fails on broken TOML"             1 "$RC"

# chk_case_flags is what two packages use to check a caller against a script, so
# it has to read real `case` arms, understand an --opt=VALUE arm, and ignore
# prose that happens to end in a bracket.
cat > "$SCRATCH/args.sh" <<'SH'
case "$1" in
    -v|--verbose) ;;
    --out=*) ;;
    *) ;;
esac
# --help                       Show this (prose, not an arm)
SH
probe 'chk_case_flags "'"$SCRATCH"'/args.sh" | tr "\n" " "'
is "chk_case_flags reads the arms and not the prose" "--out --verbose -v " "$OUT"

printf '\n%d passed, %d failed\n' "$PASS" "$FAIL"
[ "$FAIL" -eq 0 ]
