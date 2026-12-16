#!/usr/bin/env bash
#
# Tests for ./bootstrap --status, and for the state word --list grew with it.
#
# bootstrap decides none of these verdicts. It reads them from each package's
# own `install.sh --status`, which is the whole point -- the installer is the
# only thing that knows where its files go. So what is tested here is the
# reading, and three of its failure modes are quiet:
#
#   - pkg_state returns its two answers in globals, because a function whose
#     result is read with $(...) runs in a subshell and the rows assigned there
#     never reach the caller. The first version of this printed the word and
#     assigned the rows, and the rows silently vanished. Guarded by asserting a
#     destination line is present, not merely that a verdict is.
#   - an installer that has never heard of --status exits 2 for "unknown
#     option" -- and 2 is also the code for a PARTIAL install, the one verdict
#     that invites someone to re-run an install to finish it. Guarded by a fake
#     package that does exactly that, asserting the words as well as the code.
#   - a package named on the command line must not drag in what it `needs`.
#     `needs` is an install-time edge; waybar being absent says nothing about
#     whether settuings is there.
#
# Fake packages, in a scratch tree, for everything about the reading; the real
# wf-record-yad, installed into a scratch HOME, for the end-to-end agreement
# between a real installer's three verdicts and bootstrap's three exit codes.
#
# Mutants run, with the number of checks each turns red:
#    5  print the rows from a command substitution instead of a global
#    5  make print_state_rows a no-op
#    3  take the verdict from the exit code instead of the printed line
#    2  resolve the named packages through `needs` before asking
#    1  drop install-args from the --status call
#    1  count a name that could not be asked in the tally
#    1  stop a bad name forcing the inconclusive exit code
#    1  drop the state word from --list
#    1  remove the missing-installer guard
#    2  resolve bootstrap's own directory without following the symlink
#    2  drop bootstrap's no-lib/ guard (the symlinked run still passes; the
#       stray copy runs on into "command not found")
#    2  drop the check that each lib file defined its functions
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

# Herestrings, not pipes: grep -q leaving early can SIGPIPE its producer, and
# under pipefail that failure reads as "no match". See the note in lib/check.sh.
has() {  # has LABEL NEEDLE
    if grep -qF -- "$2" <<< "$OUT"; then ok
    else no "$1" "contains: $2" "$OUT"; fi
}

hasnt() {  # hasnt LABEL NEEDLE
    if grep -qF -- "$2" <<< "$OUT"; then
        no "$1" "no mention of: $2" "$OUT"
    else ok; fi
}

SCRATCH="$(mktemp -d)"
trap 'rm -rf "$SCRATCH"' EXIT

# The fake tree is a repo root with scope directories, because that is what
# bootstrap resolves names through now. Every fixture goes in home/: these are
# testing --status, and a fixture in system/ would drop out of --all and change
# what the counts mean.
FAKE="$SCRATCH/fakerepo"
FAKE_HOME="$FAKE/home"
HOMEDIR="$SCRATCH/home"
mkdir -p "$FAKE_HOME" "$FAKE/system" "$FAKE/tools" "$HOMEDIR"

OUT=""
RC=0

# bs ARGS... -- run bootstrap against the fake tree, capturing both streams.
bs() {
    OUT="$(BOOTSTRAP_REPO="$FAKE" HOME="$HOMEDIR" "$REPO/bootstrap" "$@" 2>&1)"
    RC=$?
}

# bs_real ARGS... -- run bootstrap against this repo's own packages, with a
# scratch HOME so a real install can be made and unmade.
bs_real() {
    OUT="$(HOME="$HOMEDIR" XDG_DATA_HOME="$HOMEDIR/.local/share" \
           XDG_CONFIG_HOME="$HOMEDIR/.config" "$REPO/bootstrap" "$@" 2>&1)"
    RC=$?
}

# mkfake NAME VERDICT COUNT -- a package whose installer answers --status the
# way lib/common.sh does, without owning anything.
mkfake() {
    local name="$1" verdict="$2" n="$3"
    mkdir -p "$FAKE_HOME/$name"
    printf 'name: %s\nsummary: fake %s\ninstall: install.sh\n' "$name" "$name" \
        > "$FAKE_HOME/$name/package.meta"
    cat > "$FAKE_HOME/$name/install.sh" <<EOF
#!/usr/bin/env bash
printf '$name install state:\n'
printf '  %-9s file   /nowhere/$name\n' '$verdict'
printf 'status: $verdict ($n of 1 installed)\n'
case "$verdict" in
    installed) exit 0 ;;
    absent)    exit 1 ;;
    *)         exit 2 ;;
esac
EOF
}

#============================================================================
# The three verdicts, and the exit code for each
#============================================================================

mkfake all-there installed 1
bs --status all-there
is  "installed: the word"      "all-there: installed" "$(printf '%s\n' "$OUT" | head -1)"
is  "installed: exit 0"        0 "$RC"
has "installed: the row"       "/nowhere/all-there"

mkfake nothing-there absent 0
rm -rf "$FAKE_HOME/all-there"
bs --status nothing-there
is  "absent: the word"         "nothing-there: not installed" "$(printf '%s\n' "$OUT" | head -1)"
is  "absent: exit 1"           1 "$RC"

mkfake half-there partial 1
rm -rf "$FAKE_HOME/nothing-there"
bs --status half-there
is  "partial: the word"        "half-there: partially installed" "$(printf '%s\n' "$OUT" | head -1)"
is  "partial: exit 2"          2 "$RC"

#============================================================================
# The rows reach the caller
#
# pkg_state's answers are globals for exactly this reason. With the rows
# printed from a command substitution instead, every check above still passes
# and the per-destination detail is gone.
#============================================================================

mkfake rowsy absent 0
rm -rf "$FAKE_HOME/half-there"
bs --status rowsy
has "a destination is named"   "/nowhere/rowsy"
is  "rows are indented under the package" "    absent    file   /nowhere/rowsy" \
    "$(printf '%s\n' "$OUT" | sed -n '2p')"

#============================================================================
# An installer that does not know --status
#
# exit 2 means "partial" from an installer that answered and "unknown option"
# from one that did not. Telling them apart is why the verdict is read from the
# printed `status:` line and not from the code alone.
#============================================================================

mkdir -p "$FAKE_HOME/clueless"
printf 'name: clueless\nsummary: knows no flags\ninstall: install.sh\n' \
    > "$FAKE_HOME/clueless/package.meta"
cat > "$FAKE_HOME/clueless/install.sh" <<'EOF'
#!/usr/bin/env bash
printf 'unknown option: %s\n' "$1" >&2
exit 2
EOF
rm -rf "$FAKE_HOME/rowsy"
bs --status clueless
has   "clueless: says so"            "clueless: does not report state"
hasnt "clueless: not called partial" "partially installed"
hasnt "clueless: not called installed" ": installed"
is    "clueless: exit 2"             2 "$RC"

# A package whose installer file is simply not there.
mkdir -p "$FAKE_HOME/gone"
printf 'name: gone\nsummary: no installer\ninstall: install.sh\n' \
    > "$FAKE_HOME/gone/package.meta"
rm -rf "$FAKE_HOME/clueless"
bs --status gone
has "missing installer: says so" "gone: no installer"
is  "missing installer: exit 2"  2 "$RC"

# An installer with an empty payload. lib/common.sh calls that a declaration
# bug rather than a state of the machine, and bootstrap must not translate it
# into one.
mkdir -p "$FAKE_HOME/empty"
printf 'name: empty\nsummary: declares nothing\ninstall: install.sh\n' \
    > "$FAKE_HOME/empty/package.meta"
cat > "$FAKE_HOME/empty/install.sh" <<'EOF'
#!/usr/bin/env bash
printf 'empty install state:\nstatus: nothing declared\n'
exit 2
EOF
rm -rf "$FAKE_HOME/gone"
bs --status empty
has   "empty payload: says so"          "empty: nothing declared"
hasnt "empty payload: not called absent" ": not installed"
is    "empty payload: exit 2"           2 "$RC"

#============================================================================
# install-args reach the installer
#
# A package whose install-args move a destination must be asked about that
# destination, or --status answers about an install nobody performs.
#============================================================================

mkdir -p "$FAKE_HOME/argsy"
printf 'name: argsy\nsummary: echoes its arguments\ninstall: install.sh\ninstall-args: --bin-dir /opt/elsewhere\n' \
    > "$FAKE_HOME/argsy/package.meta"
cat > "$FAKE_HOME/argsy/install.sh" <<'EOF'
#!/usr/bin/env bash
printf 'argsy install state:\n'
printf '  absent    file   %s\n' "$*"
printf 'status: absent (0 of 1 installed)\n'
exit 1
EOF
rm -rf "$FAKE_HOME/empty"
bs --status argsy
has "install-args are passed through" "--bin-dir /opt/elsewhere --status"

#============================================================================
# Selection
#============================================================================

rm -rf "$FAKE_HOME/argsy"
mkfake leaf installed 1
mkfake trunk installed 1
printf 'needs: leaf\n' >> "$FAKE_HOME/trunk/package.meta"

bs --status
has "no names given: reports every package" "leaf: installed"
has "no names given: and the other one"     "trunk: installed"
is  "no names given: tallies them all"      "2 of 2 installed." \
    "$(printf '%s\n' "$OUT" | tail -1)"

# `needs` is an install-time edge. Asking about trunk is not asking about leaf.
bs --status trunk
has   "a named package is reported"            "trunk: installed"
hasnt "and what it needs is not"               "leaf:"
is    "one of one installed"                   "1 of 1 installed." \
    "$(printf '%s\n' "$OUT" | tail -1)"

# An unknown name warns, forces the inconclusive code, and is kept out of the
# tally: "0 of 2" for one real package and one typo says the wrong thing about
# the machine.
mkfake absentee absent 0
bs --status absentee no-such-thing
has "unknown name: warns"                  "no such package: no-such-thing"
has "unknown name: and says it was skipped" "could not be asked"
is  "unknown name: stays out of the tally"  "0 of 1 installed." \
    "$(printf '%s\n' "$OUT" | sed -n '/installed\.$/p' | tail -1)"
is  "unknown name: exit 2"                  2 "$RC"

#============================================================================
# --list carries the state word
#============================================================================

rm -rf "$FAKE_HOME/absentee" "$FAKE_HOME/trunk"
bs --list --no-deps
# The exact line, indented: a bare grep for "installed" would also match
# "not installed" and the whole point is which of the two it says. Eight spaces
# since --list groups by scope and then by area, so a package's own lines sit
# two levels in.
is  "--list says the state"       "        installed" \
    "$(printf '%s\n' "$OUT" | grep -E '^        (not |partially )?installed$' | head -1)"
has "--list still says deps"      "deps not checked"
is  "--list exits 0"              0 "$RC"

#============================================================================
# --status writes nothing
#
# Guaranteed by lib/common.sh, which refuses to write while the flag is still
# unanswered -- but bootstrap runs six installers to build this report, so it
# is worth asserting at this level too.
#============================================================================

snapshot() { find "$HOMEDIR" | sort; }
before="$(snapshot)"
bs_real --status
after="$(snapshot)"
is "--status left the home directory alone" "$before" "$after"

#============================================================================
# Against a real installer, end to end
#
# The three verdicts have to agree with what is actually on disk, not just with
# a fake that says so.
#============================================================================

real_install() {
    ( cd "$REPO/home/ahrymx.wf-record-yad" \
      && HOME="$HOMEDIR" XDG_DATA_HOME="$HOMEDIR/.local/share" \
         bash install.sh "$@" ) >/dev/null 2>&1
}

bs_real --status wf-record-yad
is "real package, before install: not installed" 1 "$RC"
has "real package, before install: the word" "wf-record-yad: not installed"

real_install
bs_real --status wf-record-yad
is "real package, after install: installed" 0 "$RC"
has "real package, after install: the word" "wf-record-yad: installed"

rm -f "$HOMEDIR/.local/share/applications/wf-record-yad.desktop"
bs_real --status wf-record-yad
is "real package, one destination gone: partial" 2 "$RC"
has "real package, one destination gone: the word" "wf-record-yad: partially installed"
has "real package, one destination gone: names it" "applications/wf-record-yad.desktop"

real_install --uninstall
bs_real --status wf-record-yad
is "real package, after uninstall: not installed" 1 "$RC"

#============================================================================
# Started through a symlink, or as a stray copy
#
# bootstrap and ./check find lib/ beside themselves. Through a symlink on
# $PATH that used to mean the link's own directory: every source line failed,
# and the first two calls died as "pkg_detect: command not found" and
# "menu_run: command not found". The link is followed now, and a copy with no
# checkout around it stops with one sentence instead.
#============================================================================

mkdir -p "$SCRATCH/onpath"
for script in bootstrap check; do
    ln -s "$REPO/$script" "$SCRATCH/onpath/$script"
    cp "$REPO/$script" "$SCRATCH/onpath/$script-copy"
done

OUT="$("$SCRATCH/onpath/bootstrap" --list --no-deps 2>&1)"; RC=$?
is "bootstrap through a symlink runs" 0 "$RC"
has "bootstrap through a symlink finds the real checkout" "Packages in $REPO"
hasnt "bootstrap through a symlink has every function" "command not found"

OUT="$("$SCRATCH/onpath/check" --list 2>&1)"; RC=$?
is "check through a symlink runs" 0 "$RC"
hasnt "check through a symlink has every function" "command not found"

for script in bootstrap check; do
    OUT="$("$SCRATCH/onpath/$script-copy" --list 2>&1)"; RC=$?
    is "a stray copy of $script stops" 1 "$RC"
    has "a stray copy of $script says why" "is not inside a checkout of this repo"
    hasnt "a stray copy of $script stops before calling anything" "command not found"
done

# A checkout whose lib/ is there but whose files came across empty -- a copy
# off a USB stick pulled before it finished writing. Sourcing an empty file is
# silent, so the guard above passes and the run used to die at the first call
# into it, naming a function instead of the file.
mkdir -p "$SCRATCH/emptylib"
cp -r "$REPO/bootstrap" "$REPO/lib" "$SCRATCH/emptylib/"
: > "$SCRATCH/emptylib/lib/pkgmgr.sh"
: > "$SCRATCH/emptylib/lib/menu.sh"
OUT="$("$SCRATCH/emptylib/bootstrap" --list 2>&1)"; RC=$?
is "a checkout with empty lib files stops" 1 "$RC"
has "it names the files that did not load" "did not load: lib/pkgmgr.sh lib/menu.sh"
hasnt "it stops before calling into them" "command not found"

printf '\n%d passed, %d failed\n' "$PASS" "$FAIL"
[ "$FAIL" -eq 0 ]
