#!/usr/bin/env bash
#
# devpods — verify the repo before a container has to.
#
# Three pairs of files here have to agree with each other, and each disagrees
# silently: the example config sets variables the script may no longer read, the
# Makefile passes flags install.sh may no longer accept, and the help text names
# environment variables nothing may look at any more.
#
#   ./check.sh            run every check
#   ./check.sh --quiet    report problems only
#
# This does NOT run the test suite. package.meta names it in `test:` and ./check
# runs it as its own step.
#
# Deliberately not `set -e`: every check runs, and the exit status is the
# summary rather than whichever check tripped first. Reporting, --quiet and the
# summary line come from lib/check.sh, which all six packages share.
#
# Proved to bite -- each of these was planted, the script went red, and the
# file was put back:
#   - an example-config variable the script never reads
#   - a flag the Makefile passes that install.sh refuses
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

#==============================================================================
head_ "Packaging"
#==============================================================================

for f in payload/devpods install.sh README.md Makefile payload/devpods.conf.example \
         tests/test_devpods.sh; do
    chk_file "$f"
done

# devpods is installed as an executable on PATH, so it has to be one here.
chk_exec payload/devpods
chk_exec install.sh

#==============================================================================
head_ "Shell syntax"
#
# devpods.conf.example is included: it is `source`d at launch, so a typo in it
# is a syntax error inside the tool rather than in a config parser.
#==============================================================================

chk_bash_syntax payload/devpods
chk_bash_syntax install.sh
chk_bash_syntax tests/test_devpods.sh
chk_bash_syntax payload/devpods.conf.example

#==============================================================================
head_ "It runs"
#
# --help and --version must work on a machine with no podman and no fzf: they
# are what someone reads to find out they need them.
#==============================================================================

for flag in --help --version; do
    if out="$(env -u DEVPODS_ROOT timeout 20 bash payload/devpods "$flag" 2>&1)"; then
        if [ -n "$out" ]; then
            ok "devpods $flag"
        else
            bad "devpods $flag printed nothing"
        fi
    else
        bad "devpods $flag exited non-zero: $(printf '%s' "$out" | tail -1)"
    fi
done

#==============================================================================
head_ "The example config and the script"
#
# Every variable devpods.conf.example sets or shows how to extend has to be one
# devpods actually reads. A renamed variable leaves the example telling people
# to write a line that does nothing.
#==============================================================================

# Read once, and not through a pipe: see the note in lib/check.sh about
# `cmd | grep -q` under pipefail. That is not a hypothetical here -- it is where
# the note came from, and it failed for one variable out of three.
DEVPODS_SRC="$(chk_uncomment payload/devpods)"

# reads_var NAME -- devpods reads $NAME somewhere that is not a comment.
reads_var() {
    grep -qE '\$\{?'"$1"'\b' <<< "$DEVPODS_SRC"
}

conf_vars="$(sed -E 's/^#[[:space:]]*//' payload/devpods.conf.example \
              | grep -oE '^[A-Z_][A-Z0-9_]*\+?=' \
              | sed 's/+\?=$//' | sort -u)"

if [ -z "$conf_vars" ]; then
    bad "no variables could be read out of devpods.conf.example"
else
    for v in $conf_vars; do
        if reads_var "$v"; then
            ok "$v is read by devpods"
        else
            bad "devpods.conf.example sets $v, which devpods never reads"
        fi
    done
fi

#==============================================================================
head_ "The Makefile and the installer"
#
# The Makefile is a thin wrapper over install.sh for distro packaging. Every
# option it passes has to be one install.sh still accepts, or `make install`
# fails on a machine nobody tested.
#==============================================================================

make_flags="$(grep -F './install.sh' Makefile \
               | grep -oE -- '--[a-z][a-z-]+' | sort -u)"

# Asked, not parsed. Several of the flags install.sh accepts are handled by
# lib/common.sh rather than by a case arm in the file -- --uninstall is one --
# so reading its source would call them unknown. --payload goes first so the
# installer answers it and exits before any flag that wants a value can eat it,
# and a flag that then dies for want of its value is still proof it is known.
SCRATCH_HOME="$(mktemp -d)"
trap 'rm -rf "$SCRATCH_HOME"' EXIT

installer_accepts() {
    local out
    out="$(HOME="$SCRATCH_HOME" bash install.sh --payload "$1" 2>&1)"
    ! grep -qi 'unknown option' <<< "$out"
}

if [ -z "$make_flags" ]; then
    warn "the Makefile no longer calls install.sh"
else
    for flag in $make_flags; do
        if installer_accepts "$flag"; then
            ok "install.sh accepts $flag"
        else
            bad "the Makefile passes $flag, which install.sh does not accept"
        fi
    done
fi

#==============================================================================
head_ "Documented environment variables"
#
# The help text lists DEVPODS_* overrides. One that nothing reads is a line of
# documentation that will be believed.
#==============================================================================

help_vars="$(timeout 20 bash payload/devpods --help 2>/dev/null \
              | grep -oE '\bDEVPODS_[A-Z0-9_]+' | sort -u)"

if [ -z "$help_vars" ]; then
    warn "the help text names no DEVPODS_* variables"
else
    for v in $help_vars; do
        if reads_var "$v"; then
            ok "$v is read"
        else
            bad "the help text documents $v, which devpods never reads"
        fi
    done
fi

#==============================================================================
head_ "Dependencies"
#
# Warned, never failed: the repo is correct on a machine that has not installed
# podman yet.
#==============================================================================

for dep in podman fzf; do
    if command -v "$dep" >/dev/null 2>&1; then
        ok "$dep is installed"
    else
        warn "$dep is not installed; devpods cannot launch a container without it"
    fi
done

#==============================================================================

chk_summary
