#!/usr/bin/env bash
#
# Tests for `opt-in: yes` in package.meta -- the key that keeps a package out
# of every broad selection, so `./bootstrap --all` on an upgrade cannot put a
# shipped file back over one the user has edited (ahrymx.sway's
# ~/.config/sway/config).
#
# Its own fixture tree rather than another row in test_menu.sh's: that file
# addresses rows by number, and one more package renumbers all of them.
#
# Mutants run, with the number of checks each turns red. Measured, not
# estimated:
#
#   3  meta_list_broad stops skipping opt-in packages -- --all, --scope and
#      --list's install order all reach it again
#   1  the menu stops unticking an opt-in row
#   1  meta_list_broad skips opt-in packages for --uninstall too -- an
#      `--uninstall --all` would leave it installed
#   1  meta_load stops refusing an opt-in value other than yes/no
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
mkdir -p "$FAKE/system" "$FAKE/home" "$FAKE/tools" "$HOMEDIR" "$SCRATCH/bin"

# A regular user, whatever UID the suite runs under: bootstrap refuses the home
# scope as root, and CI runs as root.
cat > "$SCRATCH/bin/id" <<'EOF'
#!/usr/bin/env bash
if [ "${1-}" = "-u" ]; then printf '1000\n'; exit 0; fi
exec /usr/bin/id "$@"
EOF
chmod +x "$SCRATCH/bin/id"
PATH="$SCRATCH/bin:$PATH"

# mkfake NAME [OPT-IN] -- a home package whose installer answers --status and
# --dry-run and does nothing else.
mkfake() {
    local name="$1" optin="${2-}"
    mkdir -p "$FAKE/home/$name"
    {
        printf 'name: %s\narea: desktop\nsummary: the %s fixture\n' "$name" "$name"
        printf 'install: install.sh\nuninstall-args: --uninstall\n'
        [ -z "$optin" ] || printf 'opt-in: %s\n' "$optin"
    } > "$FAKE/home/$name/package.meta"
    cat > "$FAKE/home/$name/install.sh" <<EOF
#!/usr/bin/env bash
for a in "\$@"; do
    case "\$a" in
        --status)
            printf 'status: absent (0 of 1 installed)\n'
            exit 1 ;;
    esac
done
printf 'ran $name %s\n' "\$*"
EOF
}

mkfake plain
mkfake edited yes

boot() {  # boot ARGS... -- run bootstrap against the fixture tree
    OUT="$(BOOTSTRAP_REPO="$FAKE" HOME="$HOMEDIR" "$REPO/bootstrap" --no-deps "$@" 2>&1)"
    RC=$?
}

#============================================================================
# Broad selections pass it over
#============================================================================

boot --dry-run --all
is "--all succeeds" 0 "$RC"
has "--all installs the ordinary package" "ran plain"
hasnt "--all passes the opt-in package over" "ran edited"

boot --dry-run --scope home
hasnt "--scope passes the opt-in package over" "ran edited"

boot --list
has "--list marks it" "opt-in:  not in --all"
has "--list names it under the --all order" "Opt-in, installed only when named: edited"
# The --all order line is the one after its heading.
OUT="$(grep -A1 '^Install order for --all:' <<< "$OUT")"
hasnt "--list's --all order leaves it out" "edited"

#============================================================================
# Naming it, and removing it
#============================================================================

boot --dry-run edited
has "naming it installs it" "ran edited"

boot --dry-run --uninstall --all
has "--uninstall --all reaches it" "ran edited --uninstall"

#============================================================================
# The menu starts it unticked, and says why
#============================================================================

OUT="$(printf 'q\n' | BOOTSTRAP_REPO="$FAKE" HOME="$HOMEDIR" \
       "$REPO/bootstrap" --menu --no-deps 2>&1)"
# The tick character on a named row, as drawn -- test_menu.sh's helper.
tick_of() {  # tick_of NAME
    grep -E "^ *[0-9]+\) \[.\] $1 " <<< "$OUT" | tail -1 \
        | sed 's/^[^[]*\[\(.\)\].*/\1/'
}
is "the opt-in row starts unticked" " " "$(tick_of edited)"
is "an ordinary row still starts ticked" "x" "$(tick_of plain)"
has "the opt-in row says why" "opt-in, replaces a file you edit"

#============================================================================
# A value that is neither yes nor no
#============================================================================

mkfake typo maybe
boot --dry-run --all
has "an unknown opt-in value is warned about" "opt-in must be 'yes' or 'no'"
has "and read as no, so --all still installs it" "ran typo"

printf '%d passed, %d failed\n' "$PASS" "$FAIL"
[ "$FAIL" -eq 0 ]
