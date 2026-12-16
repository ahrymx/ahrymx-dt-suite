#!/usr/bin/env bash
#
# lib/menu.sh -- the checklist ./bootstrap shows when it is given nothing to do.
# Sourced by ./bootstrap, after lib/common.sh and lib/meta.sh.
#
# Pure shell, no whiptail, no dialog, no tput. bootstrap's one hard promise is
# that it runs on a Debian box that has just finished installing, before
# anything else is on it; a menu that needs a package installed first would
# take that away for a nicer-looking list. So: numbered rows and single-letter
# commands, which every terminal can draw and a pipe can drive.
#
# It reads STDIN rather than /dev/tty, which is what makes it testable:
#
#     printf '1\nd\n' | ./bootstrap
#
# would tick the first row and dry-run it. Reading /dev/tty would have made
# this the one part of the repo with no way to assert on it.
#
# What it sets, for bootstrap to act on:
#   MENU_PICKED   the selected package names
#   MENU_ACTION   install | dry-run | quit

# Every META_* variable is assigned by meta_load's eval, which shellcheck
# cannot follow, so each read looks unassigned to it. Same directive as
# ./bootstrap and ./check carry, for the same reason.
# shellcheck disable=SC2154
#
# MENU_ACTION and MENU_PICKED are read by ./bootstrap, which sources this file;
# from in here they only ever look written.
# shellcheck disable=SC2034

MENU_PICKED=()
MENU_ACTION="quit"

# Parallel arrays, index 0..n-1, in the order rows are drawn.
_MENU_NAME=()
_MENU_SCOPE=()
_MENU_AREA=()
_MENU_SUMMARY=()
_MENU_TICK=()

# Build the rows once. Metadata, install state and missing dependency counts
# are all read here rather than per redraw: a redraw happens on every keypress
# and runs every installer's --status, which is six subprocesses nobody asked
# for.
_MENU_STATE=()
_MENU_MISSING=()
_MENU_OPTIN=()

menu_build() {
    local scope pkg n=0 missing

    for scope in $META_ROOTS; do
        while IFS= read -r pkg; do
            meta_load "$(meta_dir "$pkg")" || continue

            _MENU_NAME[n]="$pkg"
            _MENU_SCOPE[n]="$scope"
            _MENU_AREA[n]="${META_area:-misc}"
            _MENU_SUMMARY[n]="$META_summary"

            # system/ starts unticked. Everything else starts ticked. The
            # asymmetry is the whole point: a desktop install is a thing you
            # say yes to, not a thing you forget to say no to.
            if [ "$scope" = system ]; then _MENU_TICK[n]=0; else _MENU_TICK[n]=1; fi
            # An opt-in package replaces a file the user edits; see
            # meta_opt_in in lib/meta.sh. Unticked, and said so on its row.
            _MENU_OPTIN[n]="$META_opt_in"
            [ "$META_opt_in" = no ] || _MENU_TICK[n]=0

            pkg_state "$pkg"
            _MENU_STATE[n]="$STATE_WORD"

            if [ "$DEPS_MODE" = "skip" ] || ! pkg_backend_implemented; then
                _MENU_MISSING[n]=-1
            else
                # shellcheck disable=SC2086  # intentional split into arguments
                missing="$(pkg_missing $META_deps | grep -c . || true)"
                _MENU_MISSING[n]="$missing"
            fi

            n=$((n + 1))
        done < <(meta_list_grouped "$scope")
    done

    [ "$n" -gt 0 ]
}

# The closure of what is ticked: everything ticked, plus everything those need.
# Recomputed on each draw so the `+needs` note and the install are never two
# different answers.
_MENU_CLOSURE=()
_menu_closure() {
    local i picked=()
    for i in "${!_MENU_NAME[@]}"; do
        [ "${_MENU_TICK[i]}" -eq 1 ] && picked+=("${_MENU_NAME[i]}")
    done
    _MENU_CLOSURE=()
    [ "${#picked[@]}" -gt 0 ] || return 0
    meta_order "${picked[@]}" >/dev/null 2>&1 || return 0
    _MENU_CLOSURE=("${MO_ORDER[@]}")
}

_menu_in_closure() {
    local n
    for n in ${_MENU_CLOSURE[@]+"${_MENU_CLOSURE[@]}"}; do
        [ "$n" = "$1" ] && return 0
    done
    return 1
}

_menu_draw() {
    local i scope="" area="" mark tick state extra

    _menu_closure

    printf '\n%s -- %s, %s backend\n' \
        "$(basename -- "$META_REPO")" "$PKG_DISTRO" "$PKG_BACKEND"

    for i in "${!_MENU_NAME[@]}"; do
        if [ "${_MENU_SCOPE[i]}" != "$scope" ]; then
            scope="${_MENU_SCOPE[i]}"
            area=""
            printf '\n== %s ==  %s\n' "$scope" "$(scope_blurb "$scope")"
        fi
        if [ "${_MENU_AREA[i]}" != "$area" ]; then
            area="${_MENU_AREA[i]}"
            printf '   %s\n' "$area"
        fi

        if [ "${_MENU_TICK[i]}" -eq 1 ]; then
            tick="x"
        elif _menu_in_closure "${_MENU_NAME[i]}"; then
            # Not ticked, but something ticked needs it. Shown as a tick of a
            # different shape, because it IS going to be installed and a bare
            # [ ] next to it would be a lie.
            tick="+"
        else
            tick=" "
        fi

        [ "${_MENU_SCOPE[i]}" = system ] && mark="!! " || mark=""

        state=""
        case "${_MENU_STATE[i]}" in
            installed)       state="installed" ;;
            "not installed") state="" ;;
            *)               state="${_MENU_STATE[i]}" ;;
        esac

        extra=""
        [ "${_MENU_MISSING[i]}" -gt 0 ] 2>/dev/null \
            && extra="${_MENU_MISSING[i]} dep(s) missing"
        [ "${_MENU_OPTIN[i]}" = no ] \
            || extra="opt-in, replaces a file you edit${extra:+ · $extra}"

        printf '  %2d) [%s] %s%-26s %s\n' \
            "$((i + 1))" "$tick" "$mark" "${_MENU_NAME[i]}" "${_MENU_SUMMARY[i]}"
        [ -z "$state$extra" ] || printf '           %s\n' \
            "$(printf '%s' "$state${state:+${extra:+ · }}$extra")"
    done

    _menu_summary_line
    printf '\n[1-%d] toggle   [a]ll  [n]one   [s]ystem [h]ome [t]ools section\n' \
        "${#_MENU_NAME[@]}"
    printf '[d]ry-run       [i]nstall        [q]uit\n'
    printf '> '
}

# The line that answers "what is about to happen to this machine", including
# the one thing someone needs to know before pressing i.
_menu_summary_line() {
    local n roots=0
    for n in ${_MENU_CLOSURE[@]+"${_MENU_CLOSURE[@]}"}; do
        [ "$(meta_scope_of "$n")" = system ] && roots=$((roots + 1))
    done

    printf '\n%d selected' "${#_MENU_CLOSURE[@]}"
    if [ "$roots" -gt 0 ]; then
        printf ' · root: sudo will be asked for (%d system package(s))\n' "$roots"
    else
        printf ' · root: not required\n'
    fi
}

_menu_toggle_scope() {
    local scope="$1" i any=0 to
    for i in "${!_MENU_NAME[@]}"; do
        [ "${_MENU_SCOPE[i]}" = "$scope" ] || continue
        [ "${_MENU_TICK[i]}" -eq 1 ] && any=1
    done
    [ "$any" -eq 1 ] && to=0 || to=1
    for i in "${!_MENU_NAME[@]}"; do
        [ "${_MENU_SCOPE[i]}" = "$scope" ] && _MENU_TICK[i]="$to"
    done
}

_menu_set_all() {
    local i
    for i in "${!_MENU_NAME[@]}"; do _MENU_TICK[i]="$1"; done
}

# menu_run -- draw, read, repeat. Returns 0 with MENU_ACTION and MENU_PICKED
# set, or 1 if there was nothing to show.
menu_run() {
    local reply i

    menu_build || { warn "no packages found in $META_REPO"; return 1; }

    while :; do
        _menu_draw
        if ! IFS= read -r reply; then
            # EOF. Not an error -- a piped selection that ends without saying
            # `i` or `d` has said "do nothing", and that is a legitimate thing
            # for a test or a script to say.
            printf '\n'
            MENU_ACTION="quit"
            return 0
        fi

        case "$reply" in
            q|Q|quit) MENU_ACTION="quit";   return 0 ;;
            a|A)      _menu_set_all 1 ;;
            n|N)      _menu_set_all 0 ;;
            s|S)      _menu_toggle_scope system ;;
            h|H)      _menu_toggle_scope home ;;
            t|T)      _menu_toggle_scope tools ;;
            d|D)      MENU_ACTION="dry-run"; break ;;
            i|I)      MENU_ACTION="install"; break ;;
            '')       : ;;
            *)
                # Several numbers on one line is allowed: "1 3 5" is three
                # toggles, which is what anybody typing fast will do anyway.
                for i in $reply; do
                    case "$i" in
                        ''|*[!0-9]*) warn "not a row number: $i"; continue ;;
                    esac
                    if [ "$i" -lt 1 ] || [ "$i" -gt "${#_MENU_NAME[@]}" ]; then
                        warn "no row $i"
                        continue
                    fi
                    if [ "${_MENU_TICK[i - 1]}" -eq 1 ]; then
                        _MENU_TICK[i - 1]=0
                    else
                        _MENU_TICK[i - 1]=1
                    fi
                done
                ;;
        esac
    done

    _menu_closure
    MENU_PICKED=(${_MENU_CLOSURE[@]+"${_MENU_CLOSURE[@]}"})
    if [ "${#MENU_PICKED[@]}" -eq 0 ]; then
        say "Nothing selected."
        MENU_ACTION="quit"
    fi
    return 0
}
