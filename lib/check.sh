#!/usr/bin/env bash
#
# lib/check.sh -- the shape every package's check.sh has.
#
# A check script verifies the REPOSITORY: that the files a package ships are
# there, parse, and agree with each other, before anything has to use them. It
# is not a test suite (package.meta's `test:` field names that) and it does not
# look at an installed machine (`install.sh --status` does that).
#
# The contract, which lib/tests/test_check_contract.sh enforces:
#
#   - aggregate, never `set -e`: every check runs, so one failure does not hide
#     the rest, and the exit status is the summary rather than whichever check
#     tripped first
#   - --quiet prints problems only
#   - the last line is exactly "N error(s), M warning(s)"
#   - exit non-zero if N > 0; warnings never fail a run
#
# Sourced by each package's check.sh, which walks up for it the same way
# install.sh walks up for lib/common.sh. Runs standalone; bootstrap and ./check
# are both optional.
#
# NOT to be sourced alongside lib/common.sh. Both define `say` and `warn`, and
# they mean different things: common.sh's warn goes to stderr and counts
# nothing, this one's counts a warning. No check script needs the installer
# library, so the collision is documented rather than worked around with a
# prefix on forty call sites.

# shellcheck shell=bash

CHK_ERRORS=0
CHK_WARNINGS=0
CHK_QUIET=0

#=============================================================================
# Reporting
#
# ok and the headings are silenced by --quiet; warn and bad never are. That is
# what --quiet is for: a clean run says one line, a dirty one says why.
#=============================================================================

say()   { [ "$CHK_QUIET" -eq 1 ] || printf '%s\n' "$*"; }
head_() { [ "$CHK_QUIET" -eq 1 ] || printf '\n%s\n' "$*"; }
ok()    { [ "$CHK_QUIET" -eq 1 ] || printf '  ok    %s\n' "$*"; }
skip()  { [ "$CHK_QUIET" -eq 1 ] || printf '  skip  %s\n' "$*"; }
warn()  { printf '  warn  %s\n' "$*"; CHK_WARNINGS=$((CHK_WARNINGS + 1)); }
bad()   { printf '  FAIL  %s\n' "$*"; CHK_ERRORS=$((CHK_ERRORS + 1)); }

# The last line, and the exit status. Called as `chk_summary` at the end of
# every check script, and nothing may print after it.
chk_summary() {
    printf '\n%d error(s), %d warning(s)\n' "$CHK_ERRORS" "$CHK_WARNINGS"
    [ "$CHK_ERRORS" -eq 0 ]
}

#=============================================================================
# Arguments
#
# A package may define chk_help before calling chk_parse_args to say more; the
# default is true of all six and is better than six copies of it.
#=============================================================================

chk_help() {
    cat <<-EOF
	./check.sh -- verify this package's files before anything has to use them.

	  ./check.sh            run every check
	  ./check.sh --quiet    report problems only
	  ./check.sh --help     this

	Exits non-zero if anything failed. Warnings do not fail the run.
	EOF
}

chk_parse_args() {
    while [ $# -gt 0 ]; do
        case "$1" in
            -q|--quiet) CHK_QUIET=1 ;;
            -h|--help)  chk_help; exit 0 ;;
            *)
                # Ignoring it would mean a typo'd --quite prints everything and
                # says nothing about why.
                printf 'unknown option: %s\n\n' "$1" >&2
                chk_help >&2
                exit 2
                ;;
        esac
        shift
    done
}

#=============================================================================
# The checks every package repeats
#
# Each takes a path relative to the package, reports one line, and counts.
#=============================================================================

# chk_file PATH [why it is required] -- it exists and is a regular file.
chk_file() {
    if [ -f "$1" ]; then
        ok "$1"
    elif [ $# -gt 1 ]; then
        bad "$1 is missing ($2)"
    else
        bad "$1 is missing"
    fi
}

# chk_exec PATH -- it exists and is executable. A config file that lost its
# +x is harmless; a launcher that did is a package that does not run.
chk_exec() {
    if [ ! -f "$1" ]; then
        bad "$1 is missing"
    elif [ -x "$1" ]; then
        ok "$1 is executable"
    else
        bad "$1 is not executable"
    fi
}

# chk_bash_syntax PATH -- parses as bash, without running a line of it.
chk_bash_syntax() {
    local err
    if [ ! -f "$1" ]; then
        bad "$1 is missing"
    elif err="$(bash -n -- "$1" 2>&1)"; then
        ok "$1 parses"
    else
        bad "$1: $(printf '%s' "$err" | tail -1)"
    fi
}

# chk_python_syntax PATH -- compiles, which is not the same as importing: no
# module of the package's own is loaded and nothing is executed.
chk_python_syntax() {
    local err
    if [ ! -f "$1" ]; then
        bad "$1 is missing"
    elif ! command -v python3 >/dev/null 2>&1; then
        skip "$1 not compiled (no python3)"
    elif err="$(python3 -c 'import sys; compile(open(sys.argv[1]).read(), sys.argv[1], "exec")' "$1" 2>&1)"; then
        ok "$1 compiles"
    else
        bad "$1: $(printf '%s' "$err" | tail -1)"
    fi
}

# chk_json PATH -- parses as strict JSON.
chk_json() {
    local err
    if [ ! -f "$1" ]; then
        bad "$1 is missing"
    elif ! command -v python3 >/dev/null 2>&1; then
        skip "$1 not parsed (no python3)"
    elif err="$(python3 -c 'import json,sys; json.load(open(sys.argv[1]))' "$1" 2>&1)"; then
        ok "$1 parses"
    else
        bad "$1: $(printf '%s' "$err" | tail -1)"
    fi
}

# chk_toml PATH -- parses as TOML. tomllib is standard from Python 3.11, which
# Debian 13 has.
chk_toml() {
    local err
    if [ ! -f "$1" ]; then
        bad "$1 is missing"
    elif ! command -v python3 >/dev/null 2>&1; then
        skip "$1 not parsed (no python3)"
    elif err="$(python3 -c 'import sys,tomllib; tomllib.load(open(sys.argv[1],"rb"))' "$1" 2>&1)"; then
        ok "$1 parses"
    else
        bad "$1: $(printf '%s' "$err" | tail -1)"
    fi
}

#=============================================================================
# Reading a script's own options
#
# Two packages ship a second file that calls their main script with flags -- a
# .desktop file with Actions, a Makefile wrapping install.sh -- and that pair
# rots in silence: the script is edited, the caller is not, and the result is a
# menu entry or a `make install` that does nothing.
#=============================================================================

# chk_case_flags FILE -- the option spellings FILE's `case` arms accept, one per
# line.
#
# Read from lines whose first non-blank character is a `-` and which contain a
# `)`: that is a case arm, whether its body is on the same line or the next. The
# pattern is split on `|`, an `=*` suffix is dropped so `--out=*` reads as
# `--out`, and a token is kept only if it looks like an option on its own. That
# last filter is what discards a line of help text like
# `-v, --verbose  Show more (verbose)`, which matches the same shape and comes
# out as one long unusable token.
#
# Deliberately generous: this is used to check a CALLER against a script, so
# being too willing to believe a flag exists can only make that check milder,
# never wrong.
chk_case_flags() {
    sed -nE 's/^[[:space:]]*(-[^)]*)\).*$/\1/p' -- "$1" \
        | tr '|' '\n' \
        | sed 's/^[[:space:]]*//; s/[[:space:]]*$//' \
        | sed 's/=\*$//' \
        | grep -xE -- '-{1,2}[A-Za-z0-9][A-Za-z0-9-]*' \
        | sort -u
}

# chk_uncomment FILE -- FILE with shell comments removed, for asking whether it
# really uses something rather than merely mentions it. The cut is from a '#'
# that starts a line or follows whitespace; a '#' inside a string on the same
# line would truncate it, which makes this miss a use, never invent one.
chk_uncomment() {
    sed -E 's/(^|[[:space:]])#.*$//' -- "$1"
}

# A trap worth naming, because it bit while this file was being written.
#
# `some_command | grep -q PATTERN` is WRONG in a script with `set -o pipefail`,
# which every check script here has. grep -q exits the instant it matches; if the
# left-hand side has not finished writing by then, its next write gets EPIPE, it
# dies with SIGPIPE and exits 141, and pipefail makes 141 the status of the whole
# pipeline. So the test fails *because* the pattern matched -- and matched early.
#
# It is a race between the producer finishing and the consumer leaving, not a
# question of size, so it does not reproduce on demand and it does not fail
# everywhere at once. Measured, in one loop over one 18K file: a pattern first
# matching at line 20 gave 141, two patterns first matching near the end gave 0.
#
# Use a herestring or a process substitution instead: `grep -q P <<< "$text"`
# or `grep -q P < <(cmd)`. Neither is a pipeline, so pipefail cannot see it.

#=============================================================================
# Finding this file from a package
#
# Copied into each check.sh rather than solved here, for the obvious reason:
# this file cannot help a script that has not found it yet. The idiom is the
# one install.sh uses, walking up rather than counting directories, so a
# package that moves keeps working.
#=============================================================================
