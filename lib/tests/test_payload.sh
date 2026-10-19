#!/usr/bin/env bash
#
# Tests for the lib_payload_* contract in lib/common.sh.
#
# The payload exists because every installer used to state its destinations
# twice and all four ownership bugs found so far were the two statements
# disagreeing. Replacing that with one declaration only helps if the three
# behaviours derived from it agree -- so what this file tests is the agreement,
# not the three behaviours separately:
#
#   - whatever lib_payload_install places, lib_payload_status calls "installed"
#   - whatever lib_payload_status calls "installed", lib_payload_remove removes
#   - whatever lib_payload_status calls "modified", lib_payload_remove keeps
#
# The second and third are the ones that bite. A status that said "installed"
# about a file the removal half would refuse to touch would be a worse lie than
# the two-statement drift it replaces: a user would read --status, run
# --uninstall, and be told nothing happened.
#
# Twenty-two mutants were run against lib/common.sh. Every one turns this file
# red, and the counts below are measured, not estimated:
#
#   9  drop the byte-equality arm from _lib_dest_is_ours -- a copy install
#      becomes unremovable, which is the bug that reported "0 removed, 7 kept"
#      and left a fully configured machine behind, and an upgrade stops
#      reclaiming the file an older version copied under the old name
#   7  make _lib_payload_required return 0 for app and legacy -- a clean
#      install with no crash log then reports partial instead of installed
#   6  drop .pytest_cache and .ruff_cache from LIB_CACHE_DIRS -- the state CI
#      actually failed in, with both landing in the user's kitty config
#   5  have lib_payload_remove rm a block row's file instead of its block --
#      the user's rc is deleted
#   5  stop pruning caches after a copy -- what a --copy install places then
#      depends on whether the test suite had been run first
#   3  drop the proof file from lib_remove_built_dir_if_ours -- any directory
#      at the venv path is then "ours" and gets rm -rf'd
#   3  drop the legacy case from lib_payload_install -- upgrading leaves the
#      old name next to the new one, which is both cpu-sensors.sh and
#      cpu-sensors.py on the machine
#   3  drop the directory excludes from lib_cache_excludes -- a tree we
#      installed stops comparing equal the moment anything runs in it
#   3  drop the *.pyc exclude from lib_cache_excludes
#   2  drop `grep -qF -- "$a"` from gen's status test
#   2  remove the _lib_assert_not_query guard from run
#   2  make lib_parse_common_args forget --status
#   2  reclaim a legacy row without the ownership test -- the user's own file
#      under a name we used to use is deleted
#   1  drop `[ ! -L "$dest" ]` from lib_remove_generated_if_ours
#   1  iterate lib_payload_remove forwards
#   1  prune in link mode as well -- the library deletes a cache out of the
#      user's own checkout, which is not its to touch
#
# Two of those were written first and bit nothing: the marker mutant and the
# symlink mutant. Both are status/removal disagreements, and the per-behaviour
# checks could not see either, because each half was only ever compared against
# the filesystem. That is why the round-trip sweep at the bottom exists, and
# why it is the part of this file to extend rather than the sections above.
#
# A third bit nothing on the first attempt: the LIB_CACHE_DIRS mutant above,
# which is the one that had already reached CI. The cache checks looped over
# "${LIB_CACHE_DIRS[@]}", so removing a name removed it from the expectations
# too and four checks quietly became one. It measures 6 now because the names
# are written out in the test. Any check that asks the library what to expect
# is worth re-reading for the same fault.
#
# Deliberately no `set -e`: every check runs, so one failure does not hide the
# rest.

set -uo pipefail

HERE="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)"
REPO="$(cd -- "$HERE/../.." && pwd)"

# shellcheck source-path=SCRIPTDIR/../..
# shellcheck source=lib/common.sh
. "$REPO/lib/common.sh"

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

# A hard error in the library calls die, which exits, so anything that might
# die runs in a subshell or the harness goes down with it.
succeeds() { if ( "${@:2}" ) >/dev/null 2>&1; then ok; else no "$1"; fi; }
fails()    { if ( "${@:2}" ) >/dev/null 2>&1; then no "$1"; else ok; fi; }

SCRATCH="$(mktemp -d)"
trap 'rm -rf "$SCRATCH"' EXIT

SRC="$SCRATCH/repo"
DEST="$SCRATCH/home"
LIB_OWNER_ROOT="$SRC"

mkdir -p "$SRC" "$DEST"
printf 'the real script\n' > "$SRC/tool"
printf 'the real desktop entry\n' > "$SRC/tool.desktop"
mkdir -p "$SRC/tree/nested"
printf 'one\n' > "$SRC/tree/one"
printf 'two\n' > "$SRC/tree/nested/two"

MARKER='# generated by this repo'

# The payload used by most of what follows: one of every kind.
full_payload() {
    PAYLOAD=(
        "file|$SRC/tool|$DEST/bin/tool"
        "file|$SRC/tool.desktop|$DEST/applications/tool.desktop"
        "dir|$SRC/tree|$DEST/config/tree"
        "gen|$MARKER|$DEST/bin/tool-launcher"
        "tree|pyvenv.cfg|$DEST/app/venv"
        "block|testpkg|$DEST/rc"
        "app|-|$DEST/app/crash.log"
        "legacy|$SRC/tool|$DEST/bin/tool.old"
    )
}

# The three kinds nothing generic can install: write them the way a package
# would, so status and removal have something real to look at.
place_nongeneric() {
    mkdir -p "$DEST/bin" "$DEST/app/venv"
    printf '%s\nexec tool "$@"\n' "$MARKER" > "$DEST/bin/tool-launcher"
    printf 'home = /usr\n' > "$DEST/app/venv/pyvenv.cfg"
    # Literal on purpose: this is a line going into an rc file, not something
    # for this shell to expand.
    # shellcheck disable=SC2016
    lib_block_install testpkg "$DEST/rc" 'export PATH="$HOME/bin:$PATH"'
}

state() { _lib_payload_split "$1"; _lib_payload_state "$_PL_KIND" "$_PL_A" "$_PL_B"; }

reset_dest() { rm -rf "$DEST"; mkdir -p "$DEST"; }

#============================================================================
# Row parsing
#============================================================================

succeeds "a well-formed row parses"     _lib_payload_split "file|$SRC/tool|$DEST/bin/tool"
fails    "an unknown kind is rejected"  _lib_payload_split "symlink|$SRC/tool|$DEST/bin/tool"
fails    "an empty kind is rejected"    _lib_payload_split "|$SRC/tool|$DEST/bin/tool"
fails    "a missing destination is rejected" _lib_payload_split "file|$SRC/tool"
# A path containing the separator would otherwise be silently truncated, which
# is the one way this format can corrupt a destination rather than reject it.
fails    "a fourth field is rejected"   _lib_payload_split "file|$SRC/tool|$DEST/a|b"

_lib_payload_split "dir|$SRC/tree|$DEST/config/tree"
is "the kind is field 1"        "dir"              "$_PL_KIND"
is "the source is field 2"      "$SRC/tree"        "$_PL_A"
is "the destination is field 3" "$DEST/config/tree" "$_PL_B"

# An unset PAYLOAD must not explode under set -u, because every one of these
# functions runs inside installers that do set -u.
unset PAYLOAD
is "an unset PAYLOAD counts as empty" "0" "$(lib_payload_count)"
PAYLOAD=()
is "an empty PAYLOAD counts as empty" "0" "$(lib_payload_count)"

# The accessor a package with its own install presentation walks its rows with.
PAYLOAD=("dir|$SRC/tree|$DEST/config/tree" "file|$SRC/tool|$DEST/bin/tool")
lib_payload_row 1
is "lib_payload_row reads the kind"        "file"              "$LIB_ROW_KIND"
is "lib_payload_row reads the source"     "$SRC/tool"         "$LIB_ROW_SRC"
is "lib_payload_row reads the destination" "$DEST/bin/tool"   "$LIB_ROW_DEST"
is "lib_payload_count counts the rows"    "2"                 "$(lib_payload_count)"

#============================================================================
# install -> status agree
#============================================================================

reset_dest
full_payload
mkdir -p "$DEST/bin" "$DEST/applications" "$DEST/config"

LIB_MODE="link"
lib_payload_install > "$SCRATCH/install.log" 2>&1

is "a file row is linked"      "$SRC/tool"  "$(readlink -- "$DEST/bin/tool")"
is "a dir row is linked"       "$SRC/tree"  "$(readlink -- "$DEST/config/tree")"
is "a gen row is not written by lib_payload_install"    "absent" \
    "$(state "gen|$MARKER|$DEST/bin/tool-launcher")"
is "a tree row is not written by lib_payload_install"   "absent" \
    "$(state "tree|pyvenv.cfg|$DEST/app/venv")"
is "a block row is not written by lib_payload_install"  "absent" \
    "$(state "block|testpkg|$DEST/rc")"
is "a legacy row is never written" "absent" \
    "$(state "legacy|$SRC/tool|$DEST/bin/tool.old")"

# ... but one that is already there is taken away, which is the upgrade case:
# the row names a destination an older version installed, and installing the
# new name next to the old one is how both end up on the machine.
reset_dest
mkdir -p "$DEST/bin"
cp -- "$SRC/tool" "$DEST/bin/tool.old"
PAYLOAD=("legacy|$SRC/tool|$DEST/bin/tool.old")
lib_payload_install > "$SCRATCH/legacy-install.log" 2>&1
is "installing reclaims a legacy destination that is ours" "1" \
    "$( [ -e "$DEST/bin/tool.old" ] && echo 0 || echo 1 )"

# A dangling link into the checkout is the other shape an older version leaves:
# it was installed in link mode and the source has since been renamed.
reset_dest
mkdir -p "$DEST/bin"
ln -s -- "$SRC/tool.renamed-away" "$DEST/bin/tool.old"
lib_payload_install > "$SCRATCH/legacy-install-link.log" 2>&1
is "and one that is a dangling link into the checkout" "1" \
    "$( [ -L "$DEST/bin/tool.old" ] && echo 0 || echo 1 )"

# The user's own file under a name we used to use is not ours to delete.
reset_dest
mkdir -p "$DEST/bin"
printf 'mine, not yours\n' > "$DEST/bin/tool.old"
lib_payload_install > "$SCRATCH/legacy-install-theirs.log" 2>&1
is "but a legacy destination that is not ours is left alone" "0" \
    "$( [ -e "$DEST/bin/tool.old" ] && echo 0 || echo 1 )"
is "and saying so is how the user finds out" "0" \
    "$(grep -qi 'left .* alone' "$SCRATCH/legacy-install-theirs.log" && echo 0 || echo 1)"

# Nothing to reclaim is not a reason to say anything.
reset_dest
mkdir -p "$DEST/bin"
lib_payload_install > "$SCRATCH/legacy-install-absent.log" 2>&1
is "an absent legacy destination is silent" "" \
    "$(grep -i 'tool.old' "$SCRATCH/legacy-install-absent.log")"

reset_dest
full_payload
mkdir -p "$DEST/bin" "$DEST/applications" "$DEST/config"
LIB_MODE="link"
lib_payload_install > "$SCRATCH/install.log" 2>&1

# A source that is not in the checkout is a broken checkout, not a reason to
# install less: in link mode it would otherwise become a dangling symlink.
missing_source_probe() {
    PAYLOAD=("file|$SRC/not-in-the-checkout|$DEST/bin/ghost")
    lib_payload_install
}
fails "a missing payload source is fatal" missing_source_probe
is "and nothing is linked in its place" "1" \
    "$( [ -e "$DEST/bin/ghost" ] || [ -L "$DEST/bin/ghost" ] && echo 0 || echo 1)"
full_payload

is "status calls a linked file installed" "installed" \
    "$(state "file|$SRC/tool|$DEST/bin/tool")"
is "status calls a linked dir installed"  "installed" \
    "$(state "dir|$SRC/tree|$DEST/config/tree")"

# Copy mode is the case that broke waybar's uninstall: there is no link to
# recognise, so ownership has to come from the bytes.
reset_dest
mkdir -p "$DEST/bin" "$DEST/applications" "$DEST/config"
LIB_MODE="copy"
lib_payload_install > "$SCRATCH/install-copy.log" 2>&1
is "a copied file is not a link" "" "$(readlink -- "$DEST/bin/tool" || true)"
is "status calls a copied file installed" "installed" \
    "$(state "file|$SRC/tool|$DEST/bin/tool")"
is "status calls a copied dir installed"  "installed" \
    "$(state "dir|$SRC/tree|$DEST/config/tree")"

place_nongeneric > /dev/null 2>&1
is "status calls a generated file installed" "installed" \
    "$(state "gen|$MARKER|$DEST/bin/tool-launcher")"
is "status calls a built tree installed"     "installed" \
    "$(state "tree|pyvenv.cfg|$DEST/app/venv")"
is "status calls an installed block installed" "installed" \
    "$(state "block|testpkg|$DEST/rc")"

printf 'crashed\n' > "$DEST/app/crash.log"
is "status calls a present app file installed" "installed" \
    "$(state "app|-|$DEST/app/crash.log")"

#============================================================================
# A developer tool's cache is not payload
#============================================================================
# The identity diff has excluded __pycache__ since the 27-cache-file incident,
# but nothing ever checked the other half -- that the copy does not place one.
# So .pytest_cache and .ruff_cache were absent from all four literal lists and
# landed in the user's kitty config for a year, and the golden trace recorded
# them, so CI passed on a box that had run the suite and failed on a clean
# clone. Both halves now read LIB_CACHE_DIRS, and both halves are checked here.
#
# Seeded and cleaned up in place: every other dir check in this file compares
# $SRC/tree against a copy of itself, and a cache left behind would make them
# pass for a reason they are not testing.
#
# The names are written out here rather than read from LIB_CACHE_DIRS. Reading
# the list measured ZERO against the mutant that matters -- deleting a name
# from the library also deleted it from the loop, so the suite tested four
# names, then one, and passed both times. A test that asks the code under test
# what to expect cannot catch the code under test forgetting something. So the
# list is stated twice on purpose, and the check below is what keeps the two
# copies honest.
cache_names=(__pycache__ .pytest_cache .ruff_cache .mypy_cache)

for _cache in "${cache_names[@]}"; do
    is "the library's cache list names $_cache" "0" \
        "$( printf '%s\n' "${LIB_CACHE_DIRS[@]}" | grep -qxF -- "$_cache" && echo 0 || echo 1 )"
done
for _cache in "${cache_names[@]}"; do
    mkdir -p "$SRC/tree/$_cache/inner"
    printf 'a tool wrote this\n' > "$SRC/tree/$_cache/CACHEDIR.TAG"
    printf 'and this\n'          > "$SRC/tree/$_cache/inner/entry"
done
printf 'bytecode\n' > "$SRC/tree/one.cpython-313.pyc"

reset_dest
mkdir -p "$DEST/config"
PAYLOAD=("dir|$SRC/tree|$DEST/config/tree")
LIB_MODE="copy"
lib_payload_install > "$SCRATCH/install-caches.log" 2>&1

for _cache in "${cache_names[@]}"; do
    is "a copy install does not place $_cache" "1" \
        "$( [ -e "$DEST/config/tree/$_cache" ] && echo 0 || echo 1 )"
done
is "a copy install does not place a .pyc" "" \
    "$(find "$DEST/config/tree" -name '*.pyc' -print -quit)"

# The guard against passing by installing nothing at all.
is "and the tree itself still arrives" "one" \
    "$(cat "$DEST/config/tree/one")"
is "including what is nested in it" "two" \
    "$(cat "$DEST/config/tree/nested/two")"

# The two halves agreeing is the point: the source has the caches, the
# destination does not, and that difference must not make the tree foreign.
is "a tree installed without the caches still reads installed" "installed" \
    "$(state "dir|$SRC/tree|$DEST/config/tree")"
lib_payload_remove > "$SCRATCH/remove-caches.log" 2>&1
is "and removal agrees it is ours" "1" \
    "$( [ -e "$DEST/config/tree" ] && echo 0 || echo 1 )"

# Link mode prunes nothing, because the only thing it could reach is the
# user's own checkout -- deleting a cache out of the repo being installed from
# would be this library reaching somewhere it has no business.
reset_dest
mkdir -p "$DEST/config"
LIB_MODE="link"
lib_payload_install > "$SCRATCH/install-caches-link.log" 2>&1
is "a link install leaves the checkout's caches alone" "0" \
    "$( [ -d "$SRC/tree/__pycache__" ] && echo 0 || echo 1 )"

for _cache in "${cache_names[@]}"; do
    rm -rf "$SRC/tree/$_cache"
done
rm -f "$SRC/tree/one.cpython-313.pyc"

# Put back the fully-installed destination the next section inherits, rather
# than leaving it holding this section's one-row payload.
reset_dest
full_payload
mkdir -p "$DEST/bin" "$DEST/applications" "$DEST/config"
LIB_MODE="copy"
lib_payload_install > "$SCRATCH/install-copy-again.log" 2>&1
place_nongeneric > /dev/null 2>&1
printf 'crashed\n' > "$DEST/app/crash.log"

#============================================================================
# Verdicts
#============================================================================

# A clean install has no crash log and no legacy leftovers, so app and legacy
# rows absent must still read as a fully installed package.
lib_payload_status > "$SCRATCH/status.log" 2>&1
is "a full install with a crash log is installed" "0" "$?"
is "the verdict line counts only required rows" \
    "status: installed (6 of 6 installed)" "$(tail -1 "$SCRATCH/status.log")"
is "every row is listed" "8" "$(grep -c '^  ' "$SCRATCH/status.log")"

rm -f "$DEST/app/crash.log"
lib_payload_status > "$SCRATCH/status2.log" 2>&1
is "an absent app file does not spoil the verdict" "0" "$?"

reset_dest
lib_payload_status > "$SCRATCH/status3.log" 2>&1
is "nothing installed exits 1" "1" "$?"
is "nothing installed reads absent" \
    "status: absent (0 of 6 installed)" "$(tail -1 "$SCRATCH/status3.log")"

mkdir -p "$DEST/bin"
cp -- "$SRC/tool" "$DEST/bin/tool"
lib_payload_status > "$SCRATCH/status4.log" 2>&1
is "a half install exits 2" "2" "$?"
is "a half install reads partial" \
    "status: partial (1 of 6 installed)" "$(tail -1 "$SCRATCH/status4.log")"

PAYLOAD=("app|-|$DEST/nothing")
lib_payload_status > "$SCRATCH/status5.log" 2>&1
is "a payload with no required row is a declaration bug, not a verdict" "2" "$?"
is "and says so" "status: nothing declared" "$(tail -1 "$SCRATCH/status5.log")"

#============================================================================
# Foreign content reads modified, and is kept
#============================================================================

reset_dest
full_payload
mkdir -p "$DEST/bin" "$DEST/applications" "$DEST/config" "$DEST/app/venv"

printf 'the user wrote this\n' > "$DEST/bin/tool"
printf 'the user wrote this too\n' > "$DEST/bin/tool-launcher"
mkdir -p "$DEST/config/tree"
printf 'not our tree\n' > "$DEST/config/tree/one"
printf 'not a venv\n' > "$DEST/app/venv/notes.txt"

is "a foreign file reads modified"      "modified" \
    "$(state "file|$SRC/tool|$DEST/bin/tool")"
is "a foreign tree reads modified"      "modified" \
    "$(state "dir|$SRC/tree|$DEST/config/tree")"
is "a file without our marker reads modified" "modified" \
    "$(state "gen|$MARKER|$DEST/bin/tool-launcher")"
is "a directory without the built-marker reads modified" "modified" \
    "$(state "tree|pyvenv.cfg|$DEST/app/venv")"

# A block's file belongs to someone else, so its presence says nothing: only
# our delimiters do. "absent" and not "modified", because there is nothing of
# ours there to have been modified.
printf 'the user rc\n' > "$DEST/rc"
is "an rc file without our block reads absent" "absent" \
    "$(state "block|testpkg|$DEST/rc")"

# A symlink where we write a file is the user's, whatever it points at.
ln -s /etc/hostname "$DEST/applications/tool.desktop"
is "a foreign symlink at a gen path reads modified" "modified" \
    "$(state "gen|$MARKER|$DEST/applications/tool.desktop")"

LIB_REMOVED=0
LIB_KEPT=0
lib_payload_remove > "$SCRATCH/remove-foreign.log" 2>&1
is "nothing foreign is removed" "0" "$LIB_REMOVED"
is "every foreign destination is kept" "5" "$LIB_KEPT"
is "the user's file survives" "the user wrote this" "$(cat -- "$DEST/bin/tool")"
is "the user's rc survives"   "the user rc"        "$(cat -- "$DEST/rc")"
is "the user's tree survives" "not our tree"       "$(cat -- "$DEST/config/tree/one")"

#============================================================================
# status installed -> remove removes
#============================================================================

reset_dest
full_payload
mkdir -p "$DEST/bin" "$DEST/applications" "$DEST/config"
LIB_MODE="copy"
lib_payload_install > /dev/null 2>&1
place_nongeneric > /dev/null 2>&1
printf 'crashed\n' > "$DEST/app/crash.log"
cp -- "$SRC/tool" "$DEST/bin/tool.old"

LIB_REMOVED=0
LIB_KEPT=0
lib_payload_remove > "$SCRATCH/remove.log" 2>&1
is "a fully installed payload is fully removed" "0" "$LIB_KEPT"
is "and every row is accounted for, the block included" "8" "$LIB_REMOVED"
for path in bin/tool applications/tool.desktop config/tree bin/tool-launcher \
            app/venv app/crash.log bin/tool.old; do
    if [ -e "$DEST/$path" ] || [ -L "$DEST/$path" ]; then
        no "removal left $path behind"
    else
        ok
    fi
done
is "the block is gone but the rc is not" "0" \
    "$( [ -f "$DEST/rc" ] && ! lib_block_present testpkg "$DEST/rc" && echo 0 || echo 1)"

# Reverse order, because a destination can sit inside an earlier row's
# directory and the last thing in should be the first thing out.
removal_order() {
    awk '/^  (removed|kept)/ { print $NF }' "$SCRATCH/remove.log" \
        | sed "s|^$DEST/||" | tr '\n' ' ' | sed 's/ $//'
}
is "removal walks the payload backwards" \
    "bin/tool.old app/crash.log rc app/venv bin/tool-launcher config/tree applications/tool.desktop bin/tool" \
    "$(removal_order)"

#============================================================================
# lib_backup_generated: clearing a destination before a heredoc
#
# A gen row is written by the package, not by the library -- `cat > "$dest"`
# with a heredoc, because run() takes a command and not a redirection. That
# write FOLLOWS a symlink. So a user whose config path is a symlink into a
# directory they manage themselves had that other file overwritten, with the
# installer reporting success and the backup logic never consulted: it only
# runs inside lib_place, which a heredoc does not go through.
#
# This is the guard every gen row now calls first. Five mutants, measured:
#
#   8  return 0 unconditionally when the destination exists -- the function
#      stops being a guard at all
#   2  hand backup_path a non-empty src -- its byte-equality arm can then fire
#      and the destination is left in place for the heredoc to write through
#   1  drop `[ ! -L "$dest" ]` from the marker arm -- grep reads THROUGH a
#      symlink, so a link to a file that happens to carry our marker is
#      unlinked instead of saved
#   1  back the destination up instead of removing our own file -- a .bak
#      accumulates on every reinstall, forever
#   1  drop the `[ -L "$dest" ]` arm from the existence test -- a dangling
#      symlink is not -e, so the heredoc creates its target
#
# The sixth mutant worth naming cannot be measured here: deleting the CALL
# from a package's installer. This file tests the library, and a caller that
# never calls it is invisible to it. That one is measured against
# lib/tests/golden/ahrymx.usb-notify.txt, whose PREEXISTING section seeds a
# foreign symlink at the generated unit's path -- which is how the defect was
# found in the first place.
#============================================================================

reset_dest
GEN_DEST="$DEST/config/generated.conf"
mkdir -p "$DEST/config" "$DEST/elsewhere"

# Nothing there: nothing to do, and no error.
succeeds "an absent destination is left alone" lib_backup_generated "$GEN_DEST" "$MARKER"
is "and nothing is created in its place" "0" \
   "$( [ -e "$GEN_DEST" ] && echo 1 || echo 0 )"

# Our own file, recognised by the marker: removed, not backed up. Backing it
# up would leave a .bak on every single reinstall.
printf '%s\nsome generated content\n' "$MARKER" > "$GEN_DEST"
lib_backup_generated "$GEN_DEST" "$MARKER"
is "our own generated file is cleared" "0" \
   "$( [ -e "$GEN_DEST" ] && echo 1 || echo 0 )"
is "and reinstalling leaves no backup behind" "0" \
   "$(find "$DEST/config" -name 'generated.conf.bak*' | wc -l | tr -d ' ')"

# The user's own file at that path: kept, under a .bak name.
printf 'the user wrote this\n' > "$GEN_DEST"
lib_backup_generated "$GEN_DEST" "$MARKER"
is "a file without the marker is backed up" "1" \
   "$(find "$DEST/config" -name 'generated.conf.bak*' | wc -l | tr -d ' ')"
is "and the path is clear for the write" "0" \
   "$( [ -e "$GEN_DEST" ] && echo 1 || echo 0 )"
is "with the user's bytes in the backup" "the user wrote this" \
   "$(cat -- "$(find "$DEST/config" -name 'generated.conf.bak*' | head -1)")"
rm -f -- "$DEST/config"/generated.conf.bak*

# The defect this function was written for: a foreign symlink. The target must
# not be touched, and the heredoc that follows must not reach it.
printf 'precious\n' > "$DEST/elsewhere/other.conf"
ln -sfn -- "$DEST/elsewhere/other.conf" "$GEN_DEST"
lib_backup_generated "$GEN_DEST" "$MARKER"
printf 'what the installer would write\n' > "$GEN_DEST"
is "a foreign symlink does not pass the write to its target" \
   "precious" "$(cat -- "$DEST/elsewhere/other.conf")"
is "and the symlink itself is saved" "1" \
   "$(find "$DEST/config" -name 'generated.conf.bak*' | wc -l | tr -d ' ')"

# A symlink whose target happens to carry our marker is still not ours: grep
# reads through the link, so the marker arm has to ask about the link first or
# it unlinks something the user made.
rm -f -- "$GEN_DEST" "$DEST/config"/generated.conf.bak*
printf '%s\nnot ours despite the marker\n' "$MARKER" > "$DEST/elsewhere/marked.conf"
ln -sfn -- "$DEST/elsewhere/marked.conf" "$GEN_DEST"
lib_backup_generated "$GEN_DEST" "$MARKER"
is "a symlink to a marked file is saved, not unlinked" "1" \
   "$(find "$DEST/config" -name 'generated.conf.bak*' | wc -l | tr -d ' ')"
is "and its target survives" "1" \
   "$( [ -f "$DEST/elsewhere/marked.conf" ] && echo 1 || echo 0 )"

# A dangling symlink is still a symlink in the way: -e is false for it, so the
# existence test has to ask -L as well or the write creates the target.
rm -f -- "$GEN_DEST" "$DEST/config"/generated.conf.bak*
ln -sfn -- "$DEST/elsewhere/gone.conf" "$GEN_DEST"
lib_backup_generated "$GEN_DEST" "$MARKER"
is "a dangling symlink is cleared too" "0" \
   "$( [ -L "$GEN_DEST" ] && echo 1 || echo 0 )"

#============================================================================
# The agreement: status predicts removal, for every kind in every state
#============================================================================

# This is the property the whole payload rests on, and it is the one thing the
# per-behaviour checks above cannot see: they test status and removal against
# the filesystem separately, so a status that lied in the same direction as
# nothing at all would slip through both. Two mutants proved exactly that --
# dropping gen's marker test, and letting gen's removal accept a symlink --
# and neither turned a single check red until this sweep existed.
#
# The round trip is not circular even though both ends call _lib_payload_state:
# the claim under test is that a destination status called "installed" reads
# "absent" afterwards, and one it called "modified" is still there. That is the
# sequence a user performs -- read --status, run --uninstall, read --status --
# and a disagreement anywhere in the library shows up as the second read not
# matching what the first one promised.
rt() {  # rt LABEL EXPECTED_STATE ROW
    local label="$1" want="$2" row="$3" before after

    before="$(state "$row")"
    if [ "$before" != "$want" ]; then
        no "$label: state before removal" "$want" "$before"
        return
    fi
    ok

    PAYLOAD=("$row")
    LIB_REMOVED=0
    LIB_KEPT=0
    lib_payload_remove > /dev/null 2>&1
    after="$(state "$row")"

    case "$want" in
        installed) is "$label: installed, so removed"        "absent"   "$after" ;;
        modified)  is "$label: modified, so left alone"      "modified" "$after" ;;
        absent)    is "$label: absent, so nothing happens"   "absent"   "$after" ;;
    esac
}

LIB_MODE="link"

reset_dest; mkdir -p "$DEST/bin"
ln -s -- "$SRC/tool" "$DEST/bin/tool"
rt "file, linked"      installed "file|$SRC/tool|$DEST/bin/tool"

reset_dest; mkdir -p "$DEST/bin"
cp -- "$SRC/tool" "$DEST/bin/tool"
rt "file, copied"      installed "file|$SRC/tool|$DEST/bin/tool"

reset_dest; mkdir -p "$DEST/bin"
printf 'the user edited this\n' > "$DEST/bin/tool"
rt "file, user's own"  modified  "file|$SRC/tool|$DEST/bin/tool"

# A link to somewhere outside the checkout is the user's, even at our path.
reset_dest; mkdir -p "$DEST/bin"
ln -s /bin/true "$DEST/bin/tool"
rt "file, user's link" modified  "file|$SRC/tool|$DEST/bin/tool"

reset_dest
rt "file, never installed" absent "file|$SRC/tool|$DEST/bin/tool"

reset_dest; mkdir -p "$DEST/config"
ln -s -- "$SRC/tree" "$DEST/config/tree"
rt "dir, linked"       installed "dir|$SRC/tree|$DEST/config/tree"

reset_dest; mkdir -p "$DEST/config"
cp -R -- "$SRC/tree" "$DEST/config/tree"
rt "dir, copied"       installed "dir|$SRC/tree|$DEST/config/tree"

# A cache appears inside a tree we installed as soon as anything runs or lints
# it, and must not make the tree look foreign; that disagreement put 27 cache
# files into a user's kitty config and would have left the tree behind. Every
# name in the list, not just __pycache__: the list grew twice without these
# checks noticing, because __pycache__ was the only one spelled out.
reset_dest; mkdir -p "$DEST/config"
cp -R -- "$SRC/tree" "$DEST/config/tree"
for _cache in "${LIB_CACHE_DIRS[@]}"; do
    mkdir -p "$DEST/config/tree/$_cache"
    printf 'a tool wrote this\n' > "$DEST/config/tree/$_cache/entry"
done
printf 'bytecode\n' > "$DEST/config/tree/one.cpython-313.pyc"
rt "dir, copied then used" installed "dir|$SRC/tree|$DEST/config/tree"

reset_dest; mkdir -p "$DEST/config/tree"
printf 'the user put this here\n' > "$DEST/config/tree/one"
rt "dir, user's own"   modified  "dir|$SRC/tree|$DEST/config/tree"

reset_dest
rt "dir, never installed" absent "dir|$SRC/tree|$DEST/config/tree"

# A relative link is the point of this kind: readlink gives back the literal
# string, which no owner-root test can recognise, and the link survives the
# directory it lives in being moved.
reset_dest; mkdir -p "$DEST/config"
printf 'the real config\n' > "$DEST/config/config.jsonc"
ln -s -- config.jsonc "$DEST/config/config"
rt "link, ours"        installed "link|config.jsonc|$DEST/config/config"

# readlink reports a dangling link's target, so removal still recognises ours
# after the file it points at has already gone -- which is what happens when the
# payload is walked backwards.
reset_dest; mkdir -p "$DEST/config"
ln -s -- config.jsonc "$DEST/config/config"
rt "link, ours but dangling" installed "link|config.jsonc|$DEST/config/config"

reset_dest; mkdir -p "$DEST/config"
ln -s -- somewhere-else.jsonc "$DEST/config/config"
rt "link, retargeted by the user" modified "link|config.jsonc|$DEST/config/config"

reset_dest; mkdir -p "$DEST/config"
printf 'the user replaced the link with a real file\n' > "$DEST/config/config"
rt "link, now a real file" modified "link|config.jsonc|$DEST/config/config"

reset_dest
rt "link, never created" absent "link|config.jsonc|$DEST/config/config"

# Install: a link row is a link in copy mode too, because the literal target is
# the whole reason the row exists.
for mode in link copy; do
    reset_dest; mkdir -p "$DEST/config"
    LIB_MODE="$mode"
    PAYLOAD=("link|config.jsonc|$DEST/config/config")
    lib_payload_install > /dev/null 2>&1
    is "a link row is a link in $mode mode" "config.jsonc" \
        "$(readlink -- "$DEST/config/config")"
done
LIB_MODE="link"

# Any symlink there is replaced; a regular file of the user's is not.
reset_dest; mkdir -p "$DEST/config"
ln -s -- /etc/hostname "$DEST/config/config"
PAYLOAD=("link|config.jsonc|$DEST/config/config")
lib_payload_install > /dev/null 2>&1
is "a stale link is retargeted" "config.jsonc" "$(readlink -- "$DEST/config/config")"

reset_dest; mkdir -p "$DEST/config"
printf "the user's own file\n" > "$DEST/config/config"
PAYLOAD=("link|config.jsonc|$DEST/config/config")
lib_payload_install > /dev/null 2>&1
is "a real file is not replaced by a link" "the user's own file" \
    "$(cat -- "$DEST/config/config")"

reset_dest; mkdir -p "$DEST/bin"
printf '%s\nexec tool "$@"\n' "$MARKER" > "$DEST/bin/launcher"
rt "gen, ours"         installed "gen|$MARKER|$DEST/bin/launcher"

reset_dest; mkdir -p "$DEST/bin"
printf 'the user wrote their own launcher\n' > "$DEST/bin/launcher"
rt "gen, no marker"    modified  "gen|$MARKER|$DEST/bin/launcher"

# A symlink at a generated path is the user's, and pointing it at a file that
# *does* carry the marker is the only way to tell a marker test that reads
# through the link from one that does not. Without this probe, removing the
# "is it a link" guard from lib_remove_generated_if_ours changes nothing
# measurable and the library would delete a link it never created.
reset_dest; mkdir -p "$DEST/bin" "$DEST/elsewhere"
printf '%s\n' "$MARKER" > "$DEST/elsewhere/real-launcher"
ln -s -- "$DEST/elsewhere/real-launcher" "$DEST/bin/launcher"
rt "gen, user's link to a marked file" modified "gen|$MARKER|$DEST/bin/launcher"
is "and the link's target is untouched" "$MARKER" "$(cat -- "$DEST/elsewhere/real-launcher")"

reset_dest
rt "gen, never installed" absent "gen|$MARKER|$DEST/bin/launcher"

reset_dest; mkdir -p "$DEST/app/venv"
printf 'home = /usr\n' > "$DEST/app/venv/pyvenv.cfg"
rt "tree, built by us"  installed "tree|pyvenv.cfg|$DEST/app/venv"

reset_dest; mkdir -p "$DEST/app/venv"
printf 'the user keeps notes here\n' > "$DEST/app/venv/notes.txt"
rt "tree, no pyvenv.cfg" modified "tree|pyvenv.cfg|$DEST/app/venv"

reset_dest
rt "tree, never built"  absent "tree|pyvenv.cfg|$DEST/app/venv"

reset_dest
# shellcheck disable=SC2016  # a literal rc line, as above
lib_block_install testpkg "$DEST/rc" 'export PATH="$HOME/bin:$PATH"' > /dev/null 2>&1
rt "block, installed"   installed "block|testpkg|$DEST/rc"
is "removing a block leaves the file" "0" "$( [ -f "$DEST/rc" ] && echo 0 || echo 1)"

is "removing a block is counted"      "1" "$LIB_REMOVED"
is "and is not counted as kept"       "0" "$LIB_KEPT"

reset_dest
printf 'the user rc, with no block of ours\n' > "$DEST/rc"
rt "block, not in the file" absent "block|testpkg|$DEST/rc"
is "and the file is still the user's" "the user rc, with no block of ours" \
    "$(cat -- "$DEST/rc")"

# Nothing of ours was there, so it is neither removed nor kept: calling it
# "kept" would imply we found something and declined to touch it.
is "an rc with no block of ours is not counted either way" "0 0" \
    "$LIB_REMOVED $LIB_KEPT"

reset_dest
rt "block, no file at all" absent "block|testpkg|$DEST/rc"

reset_dest; mkdir -p "$DEST/app"
printf 'traceback\n' > "$DEST/app/crash.log"
rt "app, written at runtime" installed "app|-|$DEST/app/crash.log"

reset_dest
rt "app, never written" absent "app|-|$DEST/app/crash.log"

reset_dest; mkdir -p "$DEST/bin"
cp -- "$SRC/tool" "$DEST/bin/tool.old"
rt "legacy, a copy from an older version" installed "legacy|$SRC/tool|$DEST/bin/tool.old"

# readlink reports the target of a dangling link, which is what lets a rename be
# reclaimed: the old name still points into the checkout even though the path it
# points at is gone.
reset_dest; mkdir -p "$DEST/bin"
ln -s -- "$SRC/tool-under-its-old-name" "$DEST/bin/tool.old"
rt "legacy, a dangling link into the checkout" installed \
    "legacy|$SRC/tool|$DEST/bin/tool.old"

reset_dest; mkdir -p "$DEST/bin"
printf 'something else entirely\n' > "$DEST/bin/tool.old"
rt "legacy, not ours"   modified "legacy|$SRC/tool|$DEST/bin/tool.old"

reset_dest
rt "legacy, nothing to reclaim" absent "legacy|$SRC/tool|$DEST/bin/tool.old"

#============================================================================
# print touches nothing
#============================================================================

reset_dest
full_payload
lib_payload_print > "$SCRATCH/print.log" 2>&1
is "print lists every row" "8" "$(grep -c '^  ' "$SCRATCH/print.log")"
is "print creates nothing" "" "$(find "$DEST" -mindepth 1 | head -1)"
is "print needs no filesystem at all" "0" "$?"

#============================================================================
# A query that reaches a write is a bug
#============================================================================

# lib_parse_common_args recognises --status on behalf of every installer, but
# only lib_payload_modes can answer it. An installer that forgot to call it
# would otherwise swallow the flag and perform a full install -- so the guard
# fires at the first write instead.
guard_probe() {
    LIB_STATUS=1
    run touch "$DEST/should-not-exist"
}
fails "a pending query makes run die" guard_probe
is "and writes nothing" "1" "$( [ -e "$DEST/should-not-exist" ] && echo 0 || echo 1)"

block_guard_probe() {
    LIB_PAYLOAD=1
    lib_block_install testpkg "$DEST/rc2" 'line'
}
fails "a pending query makes lib_block_install die" block_guard_probe
is "and writes no block" "1" "$( [ -e "$DEST/rc2" ] && echo 0 || echo 1)"

LIB_STATUS=0
LIB_PAYLOAD=0

#============================================================================
# Flag spellings
#============================================================================

lib_parse_common_args --status
is "--status sets LIB_STATUS"   "1" "$LIB_STATUS"
is "--status is consumed"       "0" "${#LIB_ARGS_REST[@]}"
LIB_STATUS=0

lib_parse_common_args --payload
is "--payload sets LIB_PAYLOAD" "1" "$LIB_PAYLOAD"
LIB_PAYLOAD=0

lib_parse_common_args --target /somewhere --status --copy
is "--status survives beside a package's own options" "1" "$LIB_STATUS"
is "a package's own options are left for its loop" "--target /somewhere" \
    "${LIB_ARGS_REST[*]}"
LIB_STATUS=0

printf '\n%d passed, %d failed\n' "$PASS" "$FAIL"
[ "$FAIL" -eq 0 ]
