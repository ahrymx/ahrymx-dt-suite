#!/usr/bin/env bash
#
# Tests for lib/menu.sh -- the checklist ./bootstrap draws when given nothing
# to do -- and for the two privilege guards that only the menu can reach.
#
# The fixture tree has a package in all three scopes, which this repo does not:
# system/ is still empty, so until there is a real system package the root
# banner, prime_sudo's "These need root" line and the refusal that stops a
# user scope running as root are all unreachable from the real tree. They are
# the parts of bootstrap with the worst failure mode in the repo -- a silent
# success that leaves root-owned files in somebody's ~/.config -- so they are
# tested against fixtures now rather than when the first system package lands.
#
# Everything is driven by a pipe:
#
#     printf '1\ni\n' | ./bootstrap --menu --dry-run
#
# which is why menu.sh reads stdin rather than /dev/tty. --menu exists for
# exactly this: no arguments and a terminal means the menu, no arguments and no
# terminal stays an error, and a test has no terminal. Reading /dev/tty would
# have made the menu the one part of the repo with no way to assert on it, and
# the first version of this file found that out -- the menu refused on a pipe,
# which broke the testability it was written for.
#
# Everything privileged is run under --dry-run, with one exception: the
# root-refusal checks, which exit before anything is written and need `id -u`
# to answer 0. A stub `id` earlier on $PATH isolates the suite from whatever
# UID it runs under (such as root in a CI container): normal runs answer 1000
# so the menu behaves as a regular user, and the root-refusal checks set
# MOCK_UID=0 so `id -u` answers 0. It is safe here precisely because the
# answer is a refusal.
#
# Mutants run, with the number of checks each turns red. Measured, not
# estimated:
#
#   5  tick system/ rows by default like every other scope -- a desktop
#      install becomes something you forget to say no to, and the one scope
#      that cannot be undone is the one that runs without being asked for
#   2  make refuse_root_for_user_scopes warn instead of exiting -- every
#      installer then succeeds as root and fills the user's ~/.config with
#      files they cannot rewrite
#   2  let no arguments and no terminal open the menu instead of failing --
#      a script that ran ./bootstrap bare gets an EOF and a silent no-op
#   1  drop the package names from prime_sudo's "These need root" line
#   1  make the summary line always say root is not required
#   1  draw a needed-but-unticked row as a blank [ ] rather than [+]
#
# Three mutants measured zero, each for a reason worth writing down rather
# than a check worth adding:
#
#   - MENU_PICKED set from the ticked rows instead of the closure. bootstrap
#     feeds whatever the menu picked to select_packages, which runs meta_order
#     over it again, so the needed package is pulled back in either way. The
#     closure in menu_run exists for the DRAW and the count, which is what the
#     [+] mutant above measures.
#   - prime_sudo asking for the password under --dry-run. This one does not
#     fail the suite, it HANGS it on a password prompt -- which is the
#     observation, and the reason the guard is a `return 0` before `sudo -v`
#     rather than a flag threaded through it. Measured under `timeout`.
#   - dropping the phase partition from meta_order. _menu_closure hands
#     meta_order the ticked names in row order, and the rows are already drawn
#     scope by scope, so the partition has nothing left to reorder when the
#     selection comes from the menu. The partition is measured in
#     lib/tests/test_meta.sh, which feeds meta_order names in the wrong order
#     on purpose.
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
# under pipefail that failure reads as "no match".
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

FAKE="$SCRATCH/fakerepo"
HOMEDIR="$SCRATCH/home"
RAN="$SCRATCH/ran"
mkdir -p "$FAKE/system" "$FAKE/home" "$FAKE/tools" "$HOMEDIR" "$RAN" "$SCRATCH/bin"

# A stub `id` earlier on $PATH so the menu tests run as a regular user (UID
# 1000) by default, and as root (UID 0) under as_root, regardless of what UID
# the test suite itself was invoked under (e.g. root in a CI container).
cat > "$SCRATCH/bin/id" <<'EOF'
#!/usr/bin/env bash
if [ "${1-}" = "-u" ]; then
    printf '%s\n' "${MOCK_UID-1000}"
    exit 0
fi
exec /usr/bin/id "$@"
EOF
chmod +x "$SCRATCH/bin/id"
PATH="$SCRATCH/bin:$PATH"

# mkfake SCOPE NAME AREA [NEEDS] -- a package whose installer records that it
# ran, answers --status, and owns nothing. Recording the run is what makes
# "d touched nothing" and "i ran these three, in this order" assertable: the
# transcript says what bootstrap intended, the files say what happened.
mkfake() {
    local scope="$1" name="$2" area="$3" needs="${4-}"
    mkdir -p "$FAKE/$scope/$name"
    {
        printf 'name: %s\narea: %s\nsummary: the %s fixture\n' "$name" "$area" "$name"
        printf 'install: install.sh\n'
        [ -z "$needs" ] || printf 'needs: %s\n' "$needs"
    } > "$FAKE/$scope/$name/package.meta"
    cat > "$FAKE/$scope/$name/install.sh" <<EOF
#!/usr/bin/env bash
case "\${1-}" in
    --status)
        printf '$name install state:\n'
        printf '  %-9s file   /nowhere/$name\n' 'absent'
        printf 'status: absent (0 of 1 installed)\n'
        exit 1 ;;
    --dry-run)
        printf 'would install $name\n'
        exit 0 ;;
esac
printf 'installing $name\n'
printf '%s\n' "$name" >> "$RAN/order"
EOF
}

mkfake system sysroot      base
mkfake home   userthing    desktop
mkfake home   userdep      desktop
mkfake home   userneedsdep desktop userdep
mkfake tools  atool        devel

OUT=""
RC=0

# menu KEYS... -- one keypress per argument, fed to the menu on stdin.
menu() {
    local keys="" k
    for k in "$@"; do keys="$keys$k
"; done
    rm -f "$RAN/order"
    OUT="$(printf '%s' "$keys" | BOOTSTRAP_REPO="$FAKE" HOME="$HOMEDIR" \
           "$REPO/bootstrap" --menu --dry-run 2>&1)"
    RC=$?
}

# menu_wet KEYS... -- the same, without --dry-run, so the fixture installers
# actually run and the order file is written. Nothing here is privileged: the
# fixtures write one line each into the scratch directory.
menu_wet() {
    local keys="" k
    for k in "$@"; do keys="$keys$k
"; done
    rm -f "$RAN/order"
    OUT="$(printf '%s' "$keys" | BOOTSTRAP_REPO="$FAKE" HOME="$HOMEDIR" \
           "$REPO/bootstrap" --menu 2>&1)"
    RC=$?
}

ran() {
    [ -f "$RAN/order" ] || return 0
    tr '\n' ' ' < "$RAN/order" | sed 's/ $//'
}

# The tick character on a named row, as drawn. Reads the LAST draw, because a
# keypress redraws and the assertions after one are about what it did.
tick_of() {  # tick_of NAME
    grep -E "^ *[0-9]+\) \[.\] (!! )?$1 " <<< "$OUT" | tail -1 \
        | sed 's/^[^[]*\[\(.\)\].*/\1/'
}

#============================================================================
# It draws at all, on a pipe
#============================================================================

menu q
is "the menu runs without a terminal" 0 "$RC"
has "it draws a row per package" " 1) ["
has "it says nothing was done" "Nothing done."

# No arguments and no terminal is still an error: a script that ran ./bootstrap
# bare has asked for nothing, and quietly doing nothing is the worst answer
# available. --menu is the explicit request; this is the absence of one.
OUT="$(BOOTSTRAP_REPO="$FAKE" HOME="$HOMEDIR" "$REPO/bootstrap" < /dev/null 2>&1)"
RC=$?
is "no arguments and no terminal is an error" 2 "$RC"
has "the error says why" "no terminal to ask on"

#============================================================================
# Scopes, and which rows start ticked
#
# The asymmetry is the point: a desktop install is something you say yes to,
# not something you forget to say no to.
#============================================================================

menu q
has "the system section is drawn"  "== system =="
has "the home section is drawn"    "== home =="
has "the tools section is drawn"   "== tools =="
has "the system blurb warns about root" "!! ROOT: writes /etc"
has "the home blurb says it is reversible" "reversible with --uninstall"
has "the tools blurb says ~/Programs" "copied to ~/Programs"

is "a system row starts unticked" " " "$(tick_of sysroot)"
is "a home row starts ticked"     "x" "$(tick_of userthing)"
is "a tools row starts ticked"    "x" "$(tick_of atool)"
has "a system row is marked"      "!! sysroot"

# The count is the closure, so it is the four user-scope packages and not the
# five rows.
has "the default selection is the user scopes" "4 selected"
has "no root is needed by default" "root: not required"

#============================================================================
# The root banner
#
# Nobody should be able to reach the install from this menu without having been
# told the password will be asked for. It is on the summary line rather than
# only in the scope blurb because the blurb says what the scope IS and this
# says what is about to happen.
#============================================================================

# Row 1 is the only system row: the scopes are drawn in META_ROOTS order and
# sorted by area then name inside each, so the numbering is 1 sysroot,
# 2 userdep, 3 userneedsdep, 4 userthing, 5 atool.
menu 1 q
is "toggling row 1 ticks the system package" "x" "$(tick_of sysroot)"
is "toggling row 1 leaves the home rows alone" "x" "$(tick_of userthing)"
has "ticking a system package says sudo will be asked for" \
    "root: sudo will be asked for (1 system package(s))"

#============================================================================
# Toggling
#============================================================================

# Row 4 rather than row 2: nothing needs userthing, so an untick shows as a
# plain [ ]. Unticking userdep would show [+], because userneedsdep is still
# ticked and the closure is honest about that -- which the needs section below
# is where it belongs.
menu 4 q
is "a number unticks a ticked row" " " "$(tick_of userthing)"

menu "2 3" q
is "several numbers on one line toggle each (first)"  " " "$(tick_of userdep)"
is "several numbers on one line toggle each (second)" " " "$(tick_of userneedsdep)"

menu n q
is "n unticks everything (home)"  " " "$(tick_of userthing)"
is "n unticks everything (tools)" " " "$(tick_of atool)"
has "n leaves nothing selected" "0 selected"

menu a q
is "a ticks everything, system included" "x" "$(tick_of sysroot)"
has "a selects every package" "5 selected"

menu h q
is "h toggles the home section off" " " "$(tick_of userthing)"
is "h leaves the tools section alone" "x" "$(tick_of atool)"

menu s q
is "s toggles the system section on" "x" "$(tick_of sysroot)"

menu t q
is "t toggles the tools section off" " " "$(tick_of atool)"
is "t leaves the home section alone" "x" "$(tick_of userthing)"

menu 9 q
has "a row number out of range is refused" "no row 9"
menu zz q
has "a non-number is refused" "not a row number: zz"

#============================================================================
# `needs`, and the [+] tick
#
# A row that is not ticked but is needed by something that is IS going to be
# installed, so a bare [ ] beside it would be a lie. It is a tick of a
# different shape instead, recomputed from meta_order on every draw so the
# note and the install can never be two different answers.
#============================================================================

menu n 3 q
is "a needed row shows as [+]" "+" "$(tick_of userdep)"
is "the row that needs it is ticked" "x" "$(tick_of userneedsdep)"
has "the closure counts the needed row too" "2 selected"

#============================================================================
# q, EOF, d and i
#============================================================================

menu q
is "q exits 0" 0 "$RC"
is "q installs nothing" "" "$(ran)"

# A piped selection that ends without saying i or d has said "do nothing", and
# that is a legitimate thing for a script to say -- not an error.
menu
is "EOF exits 0" 0 "$RC"
has "EOF does nothing" "Nothing done."

menu n d
has "d with nothing selected says so" "Nothing selected."

menu n 4 d
is "d exits 0" 0 "$RC"
has "d announces a dry run" "dry run -- nothing will be written"
has "d reaches the installer" "would install userthing"
is "d writes nothing" "" "$(ran)"

menu_wet n 4 i
is "i exits 0" 0 "$RC"
is "i runs the selected package" "userthing" "$(ran)"

# Not checked here: that the menu's [i] counts as the confirmation, so the
# "Proceed? [Y/n]" prompt is skipped. The prompt is gated on `[ -t 0 ]` and a
# piped test has no terminal, so an assertion that it is absent passes whether
# ASSUME_YES is set or not -- measured: removing the ASSUME_YES=1 line turns
# nothing red. It is left unasserted rather than asserted vacuously.

# What reaches run_one is system first, then home, then tools, with `needs`
# ordering inside a phase. Ticked tools-first and system-last to show the keys
# do not set the order -- though note that the menu draws its rows scope by
# scope, so this does not measure meta_order's phase partition; test_meta.sh
# does that by handing it names in the wrong order. Read off the dry run's own
# announcement rather than a wet install, because a wet install with a system
# package in it would reach sudo -v and stop for a password.
menu n 5 3 1 d
has "the install runs in phase order" \
    "Installing, in order: sysroot userdep userneedsdep atool"

# The same thing again from the filesystem, for the two user scopes, so the
# order is not only the line bootstrap printed about itself.
menu_wet n 5 3 i
is "the user scopes install in phase order" "userdep userneedsdep atool" "$(ran)"

#============================================================================
# prime_sudo
#
# Under --dry-run, because a dry run that asks for a password is not a dry run.
# That is also the only shape this can be tested in without being root, and the
# line it prints is the one a person needs before pressing i.
#============================================================================

menu n 1 d
has "the system packages are named before anything runs" "These need root: sysroot"
has "a dry run says no password will be asked" "no password asked"
hasnt "a dry run does not ask for the password" "Asking for your password"

menu n 2 d
hasnt "no root line when nothing needs root" "These need root"

#============================================================================
# refuse_root_for_user_scopes
#
# The guard with the worst failure mode in the repo: every installer succeeds,
# the user's ~/.config fills with root-owned files they cannot then rewrite,
# and nothing later reports it. So it is a refusal, not a warning.
#
# A stub `id` is the only way to ask "what would happen as root" without being
# root. It is sound here because the expected answer is an exit before anything
# is written -- and the last check below is what proves that: the fixture
# installers record every run, and after a refusal the record is empty.
#============================================================================

as_root() {
    local keys="" k
    for k in "$@"; do keys="$keys$k
"; done
    rm -f "$RAN/order"
    OUT="$(printf '%s' "$keys" | MOCK_UID=0 \
           BOOTSTRAP_REPO="$FAKE" HOME="$HOMEDIR" "$REPO/bootstrap" --menu 2>&1)"
    RC=$?
}

as_root n 4 i
is "root installing a home package is refused" 2 "$RC"
has "the refusal names the offending packages" "these write the user's own files: userthing"
has "the refusal says what would go wrong" "root-owned files in a home directory"
is "the refusal happens before anything runs" "" "$(ran)"

# The same guard must not stand in the way of the scope that needs root. The
# system fixture is the only thing ticked here, so there is nothing to refuse;
# --dry-run keeps the check about the guard rather than about sudo.
rm -f "$RAN/order"
OUT="$(printf 'n\n1\nd\n' | MOCK_UID=0 BOOTSTRAP_REPO="$FAKE" \
       HOME="$HOMEDIR" "$REPO/bootstrap" --menu --dry-run 2>&1)"
RC=$?
is "root installing only system packages is allowed" 0 "$RC"
hasnt "nothing is refused when every package needs root" "these write the user's own files"

printf '\n%d passed, %d failed\n' "$PASS" "$FAIL"
[ "$FAIL" -eq 0 ]
