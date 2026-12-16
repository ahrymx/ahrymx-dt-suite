#!/usr/bin/env bash
#
# ahrymx.sway — verify the shipped config before sway has to.
#
# A broken sway config is found at the worst moment: at login, where sway
# falls back to its defaults and the bar, the keys and every settuings setting
# are gone. So what can be read statically is read here.
#
#   ./check.sh            run every check
#   ./check.sh --quiet    report problems only
#
# Deliberately not `set -e`: every check runs, and the exit status is the
# summary rather than whichever check tripped first. Reporting, --quiet and the
# summary line come from lib/check.sh, which every package shares.
#
# Proved to bite -- each of these was planted, the script went red, and the
# file was put back:
#   - a second `bindsym XF86AudioMute` without --locked (the duplicate that
#     made sway warn on every reload)
#   - `exec $termm` for `exec $term` (an unset variable sway passes through)
#   - the settuings include moved above `include /etc/sway/config.d/*`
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

CONFIG="config"

#==============================================================================
head_ "Packaging"
#==============================================================================

for f in "$CONFIG" install.sh README.md; do
    chk_file "$f"
done
chk_exec install.sh
chk_bash_syntax install.sh

#==============================================================================
head_ "Config"
#==============================================================================

if [ ! -f "$CONFIG" ]; then
    skip "config not read (it is missing)"
else
    # The config's lines with comments and leading blanks taken off.
    body="$(sed -e 's/^[[:space:]]*//' -e '/^#/d' -e '/^$/d' "$CONFIG")"

    # waybar is the bar. A `bar {` block would start swaybar beside it.
    if grep -q '^bar[[:space:]]*{' <<< "$body"; then
        bad "has a bar { } block; waybar is started instead, so swaybar would draw a second bar"
    else
        ok "no swaybar block"
    fi

    if grep -q '^exec_always .*waybar' <<< "$body"; then
        ok "starts waybar on every load"
    else
        bad "does not start waybar"
    fi

    # settuings' answers have to be read, and read last so they win. Last
    # means after /etc/sway/config.d/*, whose drop-ins come from other
    # packages and would otherwise override what was set in settuings.
    last_include="$(grep '^include ' <<< "$body" | tail -1)"
    if [ "$last_include" = "include ~/.config/sway/settuings/*.conf" ]; then
        ok "settuings include is the last include"
    else
        bad "the last include is not settuings' (it is: ${last_include:-none})"
    fi

    # The same key bound twice is two bindings when the flags differ, and sway
    # warns about it on every reload. Compared on the key alone, with the
    # flags stripped, because that is the case that slipped through.
    dupes="$(grep -E '^bindsym ' <<< "$body" \
        | awk '{ for (i = 2; i <= NF; i++) if ($i !~ /^--/) { print $i; break } }' \
        | sort | uniq -d)"
    if [ -n "$dupes" ]; then
        bad "keys bound more than once: $(tr '\n' ' ' <<< "$dupes")"
    else
        ok "every key is bound once"
    fi

    # A $name sway does not know is passed through literally, so a typo in a
    # variable is a binding that runs "$termm" in silence.
    undefined=""
    while IFS= read -r var; do
        grep -qE "^set \\\$$var( |\$)" <<< "$body" || undefined="$undefined \$$var"
    done < <(grep -v '^set ' <<< "$body" | grep -oE '\$[A-Za-z_][A-Za-z0-9_]*' \
        | sed 's/^\$//' | sort -u)
    if [ -n "$undefined" ]; then
        bad "variables used but never set:$undefined"
    else
        ok "every \$variable is set"
    fi
fi

#==============================================================================
head_ "sway's own parser"
#
# Warned, never failed: the repo is correct on a machine where sway is not
# installed yet, and CI has no sway.
#==============================================================================

if ! command -v sway >/dev/null 2>&1; then
    skip "sway is not installed; config not validated"
elif out="$(sway --validate --config "$CONFIG" 2>&1)"; then
    ok "sway --validate accepts it"
else
    bad "sway --validate rejects it: $(tail -3 <<< "$out")"
fi

#==============================================================================

chk_summary
