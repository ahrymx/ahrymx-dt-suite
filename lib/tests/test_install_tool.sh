#!/usr/bin/env bash
#
# Tests for lib/install-tool.sh -- the one installer every tools/ package uses.
#
# tools/ exists because devpods and nftables-generator are not configuration:
# they are programs you copy somewhere and invoke by hand. Giving them a scope
# meant they could share an installer instead of each carrying 400 lines, and
# ahrymx.devpods' own suite lost eight tests when it did -- every one of them
# about the $PATH block and the symlink into ~/.local/bin that the scope
# deleted. This file is what replaced them: the contract is now stated once, so
# it is tested once, for all tools rather than for the one that happened to
# have tests.
#
# Everything here drives a *fixture* tool through install.sh as a subprocess,
# with HOME and --programs-dir pointed into a scratch directory. A fixture
# rather than ahrymx.devpods because the subject under test is the installer,
# and a test that reads devpods' payload would fail the day somebody edits
# devpods. The two real packages are swept at the bottom, for the one thing a
# fixture cannot establish: that they actually use this installer.
#
# What is deliberately NOT here: --dry-run transcripts, backup naming, the
# ownership rules and the three payload behaviours. Those belong to
# lib/common.sh and lib/tests/test_payload.sh tests them against one of every
# payload kind. This file tests the wiring -- which row is declared, where it
# points, and what the scope promises on top of the library.
#
# Mutants run against lib/install-tool.sh and the backup_path arm it depends
# on. The counts are measured:
#
#  10  use TOOL_NAME instead of TOOL_SUBJECT for the target -- the install
#      lands in ~/Programs/ahrymx.devpods, a path with repo-internal
#      bookkeeping in a name the user types
#   9  declare the package directory instead of payload/ as the source -- the
#      repo's own plumbing (install.sh, package.meta, tests/) ships into
#      ~/Programs
#   4  drop the tree-equality arm from backup_path -- a re-install backs the
#      payload up against itself, so every run leaves another .bak.<stamp>
#      directory behind. This is the defect the first golden trace of a
#      copy-mode `dir` row found: no package had reached it before, because
#      both other dir rows default to --link and link mode returns from
#      backup_path before any content test.
#   4  default LIB_MODE to link -- a tool stops working when the checkout moves
#   1  drop the `[ -d payload ]` guard -- a tool with no payload installs
#      nothing and says it succeeded
#
# Deliberately no `set -e`: every check runs, so one failure does not hide the
# rest.

set -uo pipefail

HERE="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)"
REPO="$(cd -- "$HERE/../.." && pwd)"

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

has() {  # has LABEL NEEDLE HAYSTACK
    case "$3" in *"$2"*) ok ;; *) no "$1" "contains '$2'" "$3" ;; esac
}

hasnt() {  # hasnt LABEL NEEDLE HAYSTACK
    case "$3" in *"$2"*) no "$1" "no '$2'" "$3" ;; *) ok ;; esac
}

SCRATCH="$(mktemp -d)"
trap 'rm -rf "$SCRATCH"' EXIT

#============================================================================
# The fixture tool
#
# A tools/ package as the scope defines one: a payload/ directory, a
# package.meta, and an install.sh that is the shim every tool copies. The
# siblings of payload/ are there on purpose -- they are what THE RULE says must
# not ship, and a fixture with none of them could not tell whether it does.
#============================================================================

FIXREPO="$SCRATCH/repo"
TOOL="$FIXREPO/tools/ahrymx.fixture"

mkdir -p "$TOOL/payload/data" "$TOOL/tests"
ln -s "$REPO/lib" "$FIXREPO/lib"

printf '#!/bin/sh\necho fixture\n' > "$TOOL/payload/run"
chmod +x "$TOOL/payload/run"
printf 'notes\n' > "$TOOL/payload/data/notes.txt"

printf 'name: ahrymx.fixture\narea: devel\nsummary: a fixture\n' > "$TOOL/package.meta"
printf 'repo plumbing\n' > "$TOOL/check.sh"
printf 'repo plumbing\n' > "$TOOL/README.md"
printf 'repo plumbing\n' > "$TOOL/tests/test_fixture.sh"

# The shim, copied from tools/ahrymx.nftables-generator/install.sh rather than
# written again: if the shim changes shape, this fixture should change with it.
cp "$REPO/tools/ahrymx.nftables-generator/install.sh" "$TOOL/install.sh"
chmod +x "$TOOL/install.sh"

#============================================================================
# Running it
#
# A fresh HOME per run, so "nothing was put on $PATH" is a statement about an
# empty directory rather than about whatever the last check left behind.
#============================================================================

HOMEDIR=""
PROG=""
OUT=""
RC=0

fresh() {
    rm -rf "${SCRATCH:?}/home"
    HOMEDIR="$SCRATCH/home"
    PROG="$HOMEDIR/Programs"
    mkdir -p "$HOMEDIR"
}

# run_tool [ARGS...] -- install.sh with HOME and --programs-dir in the scratch
# home. Output and exit status land in OUT and RC.
run_tool() {
    OUT="$(HOME="$HOMEDIR" bash "$TOOL/install.sh" --programs-dir "$PROG" "$@" 2>&1)"
    RC=$?
}

# Every path under the scratch home, one per line, relative and sorted, with a
# trailing / on directories. This is the form the filesystem assertions compare
# against: a list is readable in a failure message, and `find | sort` is the
# same traversal on every machine.
tree_of() {
    ( cd "$1" 2>/dev/null || return 0
      find . -mindepth 1 \( -type d -printf '%P/\n' -o -printf '%P\n' \) | sort )
}

#============================================================================
# What it declares
#============================================================================

fresh
run_tool --payload
is "--payload exits 0" 0 "$RC"
is "a tool declares exactly one row" 1 \
   "$(printf '%s\n' "$OUT" | grep -c '^  dir ')"
has "the row's source is payload/, not the package directory" \
    "$TOOL/payload" "$OUT"
has "the row's destination is the subject under the programs dir" \
    "$PROG/fixture" "$OUT"

# The subdomain is repo-internal: it tells our variant from upstream in a repo
# where both can be named, and in the user's own home there is no upstream to
# be confused with. ~/Programs/ahrymx.fixture would put our bookkeeping in a
# path they type.
hasnt "the subdomain is not in the installed path" \
      "$PROG/ahrymx.fixture" "$OUT"

#============================================================================
# THE RULE: payload/ is what lands in ~/Programs/<subject>
#============================================================================

fresh
run_tool
is "a copy install succeeds" 0 "$RC"
is "the payload lands under the subject's name" \
   "Programs/
Programs/fixture/
Programs/fixture/data/
Programs/fixture/data/notes.txt
Programs/fixture/run" \
   "$(tree_of "$HOMEDIR")"

# Said again as four named absences, because the list above only fails as a
# whole and the failure message for "the repo's plumbing shipped" should say
# which part of it did.
for plumbing in install.sh check.sh package.meta README.md tests; do
    if [ -e "$PROG/fixture/$plumbing" ]; then
        no "$plumbing does not ship into the programs dir" "absent" "present"
    else
        ok
    fi
done

is "the installed script keeps its mode" "755" \
   "$(stat -c '%a' "$PROG/fixture/run")"

#============================================================================
# Nothing is put on $PATH
#
# This is the whole reason the scope exists, and it is the half of devpods'
# installer that the eight deleted tests were about: a managed ~/.bashrc block
# and a symlink in ~/.local/bin, both of which had to be found again at
# uninstall time. A tool is now invoked at the path it was installed to, so
# there is nothing to find.
#============================================================================

has "the installer says where to run it from" "$PROG/fixture" "$OUT"
# shellcheck disable=SC2016  # the literal text the installer prints
has "the installer says it is not on PATH" 'Not on $PATH by design' "$OUT"

# The install placed Programs/ and nothing else, which the tree above already
# establishes; these name the two files that used to be written, so a
# regression reports the mechanism rather than a diff.
for touched in .bashrc .profile .bash_profile .zshrc .local/bin/fixture; do
    if [ -e "$HOMEDIR/$touched" ]; then
        no "$touched is not written" "absent" "present"
    else
        ok
    fi
done

#============================================================================
# Re-installing an unchanged payload is a no-op
#
# The repo's promise is that .bak files do not accumulate, and this is the
# shape that broke it: backup_path's equality arm was cmp, which cannot speak
# for a tree, so a copy-mode `dir` row backed the payload up against itself on
# every run. Nothing had noticed because the only two dir rows in the repo
# default to --link, and link mode returns from backup_path before any content
# test runs.
#============================================================================

before="$(tree_of "$HOMEDIR")"
run_tool
is "a second identical install succeeds" 0 "$RC"
hasnt "a second identical install does not back anything up" \
      "backing up" "$OUT"
is "a second identical install changes nothing on disk" "$before" \
   "$(tree_of "$HOMEDIR")"

run_tool
run_tool
is "no .bak accumulates across four installs" "" \
   "$(find "$PROG" -maxdepth 1 -name '*.bak.*' | sort | tr '\n' ' ' | sed 's/ $//')"

# The no-op must be an equality test and not a decision never to back up: a
# destination the user has edited is still theirs, and losing it would be the
# worse failure of the two.
printf 'the user edited this\n' > "$PROG/fixture/run"
run_tool
has "a locally modified destination is still backed up" "backing up" "$OUT"
is "the backup holds what the user had" "the user edited this" \
   "$(cat "$PROG"/fixture.bak.*/run)"

#============================================================================
# --link
#
# Copy is the default because a tool in ~/Programs should keep working when the
# checkout moves or goes away. --link is offered for the one case where that is
# not what you want: editing a tool you use every day.
#============================================================================

fresh
run_tool --link
is "a link install succeeds" 0 "$RC"
is "--link points the target back into the checkout" "$TOOL/payload" \
   "$(readlink -- "$PROG/fixture")"

fresh
run_tool
if [ -L "$PROG/fixture" ]; then
    no "copy is the default" "a directory" "a symlink"
else
    ok
fi

#============================================================================
# --dry-run, --status, --uninstall
#
# Each flag's general behaviour is lib/common.sh's and is tested there; what
# these check is that the shared installer wires them to the one row it
# declares, which is the only part tools/ can get wrong.
#============================================================================

fresh
run_tool --dry-run
is "--dry-run exits 0" 0 "$RC"
is "--dry-run writes nothing" "" "$(tree_of "$HOMEDIR")"

fresh
run_tool --status
is "--status on a clean machine exits non-zero" 1 "$RC"
has "--status names the package" "ahrymx.fixture install state:" "$OUT"
has "--status reports the row absent" "absent" "$OUT"

run_tool
run_tool --status
is "--status after an install exits 0" 0 "$RC"
has "--status reports the row installed" "installed" "$OUT"

run_tool --uninstall
is "--uninstall exits 0" 0 "$RC"
has "--uninstall removes the tree it placed" "1 removed, 0 kept" "$OUT"
is "--uninstall leaves the programs dir empty" "Programs/" \
   "$(tree_of "$HOMEDIR")"

# A directory at the target that is not ours is named and kept. The tool's own
# name is a plausible thing for a user to have put there by hand -- it is where
# they would have unpacked a release tarball.
fresh
mkdir -p "$PROG/fixture"
printf 'the users own copy\n' > "$PROG/fixture/run"
run_tool --uninstall
has "--uninstall keeps a tree it did not place" "0 removed, 1 kept" "$OUT"
is "the user's own file survives an uninstall" "the users own copy" \
   "$(cat "$PROG/fixture/run")"

#============================================================================
# A tool with no payload/
#
# Without the guard this is a successful install of nothing: cp has no source,
# the row's destination never appears, and the closing "installed at" line is
# printed anyway. It is a broken package rather than a state of the machine, so
# it fails before writing.
#============================================================================

fresh
mv "$TOOL/payload" "$SCRATCH/payload-parked"
run_tool
if [ "$RC" -eq 0 ]; then
    no "a tool with no payload/ refuses to install" "non-zero" "$RC"
else
    ok
fi
has "the refusal says what is missing" "payload" "$OUT"
is "a tool with no payload/ writes nothing" "" "$(tree_of "$HOMEDIR")"
mv "$SCRATCH/payload-parked" "$TOOL/payload"

#============================================================================
# The default programs dir
#
# Every check above passes --programs-dir, which is what makes them testable
# and also means none of them has read the default. ~/Programs is the path the
# README, both tool READMEs and the scope's contract all name.
#============================================================================

fresh
OUT="$(HOME="$HOMEDIR" bash "$TOOL/install.sh" --payload 2>&1)"
has "the default programs dir is ~/Programs" "$HOMEDIR/Programs/fixture" "$OUT"

#============================================================================
# The real tools/ packages use this installer
#
# The fixture establishes what the shared installer does; this establishes that
# it is the one that runs. A tools/ package that declared its own payload would
# pass every check above and be covered by none of them.
#============================================================================

# shellcheck source=lib/meta.sh
. "$REPO/lib/meta.sh"
META_REPO="$REPO"

tools="$(meta_list tools)"
if [ -z "$tools" ]; then
    no "tools/ is not empty" "at least one package" "none"
else
    ok
fi

while IFS= read -r pkg; do
    [ -n "$pkg" ] || continue
    dir="$(meta_dir "$pkg")"

    if [ -d "$dir/payload" ]; then ok; else
        no "$pkg has a payload/ directory" "present" "absent"
    fi

    if grep -q 'lib/install-tool\.sh' "$dir/install.sh" 2>/dev/null; then ok; else
        no "$pkg installs via lib/install-tool.sh" "sourced" "not sourced"
    fi

    # A tools/ package stating its own PAYLOAD would be declaring a second
    # answer to a question the scope answers once, which is the same fault
    # `scope:` in a package.meta would be.
    if grep -qE '^[[:space:]]*PAYLOAD(\+)?=' "$dir/install.sh" 2>/dev/null; then
        no "$pkg declares no payload of its own" "none" "a PAYLOAD= line"
    else
        ok
    fi
done <<< "$tools"

printf '\n%d passed, %d failed\n' "$PASS" "$FAIL"
[ "$FAIL" -eq 0 ]
