#!/usr/bin/env bash
#
# Conformance: every installer in the repo speaks the same flags.
#
# This is the test that keeps the packages unified later, rather than this
# round being a one-time tidy. The packages are discovered from package.meta,
# not listed here, so a package added next year is held to the contract without
# anyone remembering to add it.
#
# The contract, stated as a contract:
#
#   REQUIRED of every installer
#     -n and --dry-run        preview; writes nothing at all
#     --uninstall             remove what it placed
#     --status                report state; writes nothing
#     --payload               list destinations; writes nothing
#     -h and --help           same text, exit 0, naming the flags above
#     an unknown option       rejected non-zero, on stderr, naming the option
#
#   REQUIRED of an installer that has a link-or-copy distinction
#     --copy and --link       honoured
#
#   REQUIRED of one that does not
#     --copy and --link       REFUSED, with a message naming both, rather than
#                             accepted and silently ignored. settuings is the
#                             one: it builds a virtualenv and writes its
#                             launcher from a heredoc, so there is nothing to
#                             symlink, and taking --link quietly would be a lie
#                             about what happened.
#
#   Which of those two a package is, is read from its own payload rather than
#   named here: `file` and `dir` are the two kinds install_file places, and
#   they are the only kinds the mode means anything to. A package with one has
#   a distinction and must honour the flags; a package with none does not and
#   must refuse them. `link` rows do not count -- a literal link target is
#   symlinked whichever mode is in force.
#
#   ALLOWED: a package's own extra flags. Supporting the core set is required;
#   having extras is not forbidden. That is the unified-but-independent line,
#   drawn explicitly. No package has any at the moment -- devpods' -s/--symlink
#   and -u were the ones this file used to protect, and they went with the
#   installer that read them when devpods became a tools/ package. The note
#   near the bottom of this file records that, because "the extras were
#   deleted for uniformity" and "the feature they configured is gone" are
#   different events and only the second is allowed.
#
# A departure from the plan this round was written from, which said every
# installer must *accept* --copy and --link: settuings refusing them with a
# reason is better than accepting them and doing neither, so the contract above
# admits both answers and forbids only the third -- silence.
#
# Mutants run, with the number of checks each turns red:
#   92  drop --payload from the shared parser
#   24  drop --status from the shared parser
#   10  drop -n, keeping --dry-run
#   10  stop settuings answering --payload/--status before it prompts
#    2  stop settuings refusing --copy/--link
#    2  have waybar ignore an unknown option in silence
#    2  have waybar's --dry-run write one file
#    2  delete devpods' -s alias
#    1  drop --payload from kitty-plugins' help
#    1  have ahrymx.yazi's -h print different text from --help
#    1  declare one of wf-record-yad's destinations relative
#
# Deliberately no `set -e`: every check runs, so one failure does not hide the
# rest.

# Every META_* variable is assigned by meta_load's eval, which shellcheck
# cannot follow, so each read looks unassigned to it.
# shellcheck disable=SC2154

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

OUT=""
ERR=""
RC=0

mapfile -t PACKAGES < <(meta_list)
is "there are packages to test" 1 "$([ "${#PACKAGES[@]}" -gt 0 ] && echo 1 || echo 0)"

# Said once, so "accepted" and "refused" are not two spellings of the same
# thing further down. An installer refusing a flag must SAY so; one that exits
# non-zero in silence is as bad as one that ignores it.
# A herestring, not a pipe: grep -q leaving early can SIGPIPE its producer, and
# under pipefail that failure reads as "no match". See the note in lib/check.sh.
says() { grep -qF -- "$1" <<< "$OUT
$ERR"; }

#============================================================================
# --payload: the shape every other test reads
#============================================================================

for pkg in "${PACKAGES[@]}"; do
    conf_run "$pkg" --payload
    is "$pkg --payload: exit 0" 0 "$RC"
    is "$pkg --payload: heading" "$pkg would place:" \
        "$(printf '%s\n' "$OUT" | head -1)"

    mapfile -t dests < <(conf_payload_dests "$pkg")
    is "$pkg --payload: declares at least one destination" 1 \
        "$([ "${#dests[@]}" -gt 0 ] && echo 1 || echo 0)"

    # A relative destination would be resolved against whatever directory the
    # installer happened to be run from, which is the one thing a declared
    # payload is supposed to remove from the picture.
    relative=""
    for d in ${dests[@]+"${dests[@]}"}; do
        case "$d" in /*) ;; *) relative="$relative $d" ;; esac
    done
    is "$pkg --payload: every destination is absolute" "" "$relative"
done

#============================================================================
# --status: a verdict and an exit code from the agreed set
#============================================================================

for pkg in "${PACKAGES[@]}"; do
    conf_run "$pkg" --status
    is "$pkg --status: heading" "$pkg install state:" \
        "$(printf '%s\n' "$OUT" | head -1)"
    is "$pkg --status: says status:" 1 \
        "$(printf '%s\n' "$OUT" | grep -cE '^status: (installed|absent|partial|nothing declared)' | head -1)"
    case "$RC" in
        0|1|2) ok ;;
        *) no "$pkg --status: exit code is one of 0, 1, 2" "0|1|2" "$RC" ;;
    esac
done

#============================================================================
# The required flags are all accepted
#
# Probed in company with --payload, which every installer answers before it
# does anything: that makes the probe a question about parsing, not an install.
#============================================================================

for pkg in "${PACKAGES[@]}"; do
    for flag in -n --dry-run --uninstall --status --payload; do
        conf_run "$pkg" "$flag" --payload
        is "$pkg accepts $flag" 0 "$RC"
        if says "nknown"; then
            no "$pkg: $flag is not rejected as unknown" "accepted" "$OUT$ERR"
        else
            ok
        fi
    done
done

#============================================================================
# --copy and --link: honoured, or refused with a reason. Never ignored.
#============================================================================

for pkg in "${PACKAGES[@]}"; do
    mapfile -t placed < <(conf_payload_rows "$pkg" \
                          | awk '$1 == "file" || $1 == "dir" { print $1 }')

    for flag in --copy --link; do
        conf_run "$pkg" "$flag" --payload

        if says "nknown"; then
            no "$pkg: $flag is not an unknown option" \
               "honoured, or refused with a reason" "$OUT$ERR"
        elif [ "${#placed[@]}" -gt 0 ]; then
            # It places files, so the mode means something and must be taken.
            is "$pkg honours $flag" 0 "$RC"
        elif [ "$RC" -eq 0 ]; then
            no "$pkg: $flag accepted although it places no file or dir" \
               "refused, with a reason" "accepted silently"
        elif says "--copy" && says "--link"; then
            ok   # refused, and it said which flags and why
        else
            no "$pkg: $flag refused without naming --copy and --link" \
               "a message naming both" "$OUT$ERR"
        fi
    done
done

#============================================================================
# -h and --help
#============================================================================

for pkg in "${PACKAGES[@]}"; do
    conf_run "$pkg" -h
    is "$pkg -h: exit 0" 0 "$RC"
    short="$OUT"
    is "$pkg -h: says something" 1 "$([ -n "$short" ] && echo 1 || echo 0)"

    conf_run "$pkg" --help
    is "$pkg --help: exit 0" 0 "$RC"
    is "$pkg --help: same text as -h" "$short" "$OUT"

    # Help that does not mention a flag is help that does not tell you the
    # contract exists.
    for flag in --dry-run --uninstall --status --payload --help; do
        if says "$flag"; then ok
        else no "$pkg --help: mentions $flag" "named in the help" "$OUT"; fi
    done

    # The mode flags only have to appear in the help of a package that has
    # modes, by the same payload rule as above. settuings refuses them, and
    # help that advertised them would be wrong.
    mapfile -t placed < <(conf_payload_rows "$pkg" \
                          | awk '$1 == "file" || $1 == "dir" { print $1 }')
    conf_run "$pkg" --help
    if [ "${#placed[@]}" -gt 0 ]; then
        if says "--copy" || says "--link"; then ok
        else no "$pkg --help: names its link-or-copy flag" \
                "--copy or --link" "$OUT"; fi
    else
        ok   # nothing to advertise
    fi
done

#============================================================================
# An unknown option is rejected, out loud, on stderr
#
# Silently ignoring one is how `--target` went to the wrong installer for a
# whole afternoon. The exit code is NOT pinned: five of these use 2 and
# settuings uses 1, and unifying that would be churn for no reader's benefit.
#============================================================================

for pkg in "${PACKAGES[@]}"; do
    conf_run "$pkg" --definitely-not-a-real-flag
    if [ "$RC" -eq 0 ]; then
        no "$pkg: an unknown option is rejected" "non-zero" "0"
    else
        ok
    fi
    if grep -qF -- "--definitely-not-a-real-flag" <<< "$ERR"; then ok
    else no "$pkg: names the offending option on stderr" \
            "--definitely-not-a-real-flag in stderr" "$ERR"; fi
done

#============================================================================
# The read-only modes write nothing
#
# lib/common.sh refuses to write while --status or --payload is unanswered, so
# this is belt and braces -- but --dry-run has no such guard, and it is the
# flag a nervous person reaches for first.
#============================================================================

snapshot() { find "$(conf_home)" 2>/dev/null | sort; }

for pkg in "${PACKAGES[@]}"; do
    for flag in --payload --status --dry-run; do
        mkdir -p "$(conf_home)"
        before="$(snapshot)"
        conf_run "$pkg" "$flag"
        is "$pkg $flag: writes nothing" "$before" "$(snapshot)"
    done
done

#============================================================================
# Extras used to be allowed here, and devpods' were protected
#
# devpods spelled --symlink/-s/-u/-n before the shared library existed, and
# this file asserted those kept working: the contract is a floor, not a
# ceiling, and deleting a flag in the name of uniformity breaks a machine to
# make a table tidier.
#
# They are gone because the feature they configured is. devpods is a tools/
# package now -- payload/ copied to ~/Programs/devpods, nothing put on $PATH --
# so there is no bin directory to point -b at and no symlink mode to pick. The
# flags were removed with the installer that read them, not in the name of
# uniformity, which is the one reason the note above accepts.
#
# What replaced the coverage: every tools/ installer is asked every shared flag
# by the loops above, through lib/install-tool.sh, and lib/tests/
# test_install_tool.sh holds that one implementation to the payload contract.
#============================================================================

printf '\n%d passed, %d failed\n' "$PASS" "$FAIL"
[ "$FAIL" -eq 0 ]
