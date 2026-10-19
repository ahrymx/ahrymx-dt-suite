#!/usr/bin/env bash
#
# wf-record-yad — verify the repo before a desktop menu has to.
#
# This package is one shell script plus a .desktop file that calls it with
# flags. The two drift apart silently: an action whose Exec names a flag the
# script dropped shows up in the applications menu, launches, and does nothing.
#
#   ./check.sh            run every check
#   ./check.sh --quiet    report problems only
#
# Deliberately not `set -e`: every check runs, and the exit status is the
# summary rather than whichever check tripped first. Reporting, --quiet and the
# summary line come from lib/check.sh, which all six packages share.
#
# Proved to bite -- each of these was planted, the script went red, and the
# file was put back:
#   - a desktop Exec= flag the script no longer handles
#   - an Actions= entry with no matching [Desktop Action] section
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

DESKTOP="wf-record-yad.desktop"

#==============================================================================
head_ "Packaging"
#==============================================================================

for f in wf-record-yad "$DESKTOP" install.sh README.md tests/test_wf_record.sh; do
    chk_file "$f"
done

# The .desktop Exec line names the binary with no path, so it has to be found on
# PATH and be runnable; the installer places it with +x, and it can only do that
# if the file in the checkout has it.
chk_exec wf-record-yad
chk_exec install.sh

#==============================================================================
head_ "Shell syntax"
#==============================================================================

chk_bash_syntax wf-record-yad
chk_bash_syntax install.sh
chk_bash_syntax tests/test_wf_record.sh

#==============================================================================
head_ "Desktop entry"
#
# Required keys first. A .desktop file missing Type or Exec is not shown at all,
# which looks exactly like the installer not having run.
#==============================================================================

if [ ! -f "$DESKTOP" ]; then
    skip "desktop entry not read (it is missing)"
else
    if grep -qx '\[Desktop Entry\]' <<< "$(head -1 "$DESKTOP")"; then
        ok "starts with [Desktop Entry]"
    else
        bad "$DESKTOP does not start with [Desktop Entry]"
    fi

    for key in Name Exec Type Icon; do
        if grep -qE "^$key=." "$DESKTOP"; then
            ok "$key is set"
        else
            bad "$DESKTOP has no $key"
        fi
    done

    if grep -qx 'Type=Application' "$DESKTOP"; then
        ok "Type=Application"
    else
        bad "$DESKTOP must be Type=Application to appear in a menu"
    fi

    #==========================================================================
    head_ "Desktop actions"
    #
    # Every action listed in Actions= needs its own [Desktop Action X] section,
    # and every flag an Exec passes needs to be one the script still accepts.
    # This is the pair that rots: the script is edited, the menu is not.
    #==========================================================================

    actions="$(grep -m1 '^Actions=' "$DESKTOP" | cut -d= -f2- | tr ';' ' ')"
    if [ -z "$actions" ]; then
        warn "no Actions= line; the menu will have no right-click entries"
    else
        for a in $actions; do
            if grep -qx "\[Desktop Action $a\]" "$DESKTOP"; then
                ok "action $a has a section"
            else
                bad "Actions= lists $a but there is no [Desktop Action $a] section"
            fi
        done
    fi

    # A section nobody lists is dead weight, and the menu will not show it.
    while IFS= read -r section; do
        name="${section#\[Desktop Action }"
        name="${name%\]}"
        case " $actions " in
            *" $name "*) ;;
            *) warn "[Desktop Action $name] is defined but not listed in Actions=" ;;
        esac
    done < <(grep -o '^\[Desktop Action [A-Za-z0-9_-]*\]' "$DESKTOP")

    # Every Exec must name this package's binary, and every flag it passes must
    # be one the script handles.
    #
    handled=" $(chk_case_flags wf-record-yad | tr '\n' ' ') "

    if [ "$handled" = "  " ]; then
        bad "no option could be read out of wf-record-yad's argument parsing"
    fi

    while IFS= read -r exec_line; do
        read -r -a words <<< "${exec_line#Exec=}"
        [ "${#words[@]}" -gt 0 ] || continue

        if [ "${words[0]}" != "wf-record-yad" ]; then
            bad "$exec_line does not run wf-record-yad"
            continue
        fi

        unknown=""
        for flag in "${words[@]:1}"; do
            case "$flag" in
                -*)
                    case "$handled" in
                        *" $flag "*) ;;
                        *) unknown="$unknown $flag" ;;
                    esac
                    ;;
            esac
        done

        if [ -z "$unknown" ]; then
            ok "$exec_line"
        else
            bad "$exec_line passes$unknown, which wf-record-yad does not handle"
        fi
    done < <(grep '^Exec=' "$DESKTOP")
fi

#==============================================================================
head_ "Dependencies"
#
# Warned, never failed: the repo is correct on a machine where the recorder is
# not installed yet, which is every machine for the first few minutes.
#==============================================================================

for dep in wf-recorder yad; do
    if command -v "$dep" >/dev/null 2>&1; then
        ok "$dep is installed"
    else
        warn "$dep is not installed; wf-record-yad cannot record without it"
    fi
done

#==============================================================================

chk_summary
