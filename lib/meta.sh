#!/usr/bin/env bash
#
# lib/meta.sh -- read <scope>/<pkg>/package.meta, and order packages by their
# scope and their declared dependencies.
#
# Sourced by ./bootstrap. Expects lib/common.sh to have been sourced first
# (it uses warn/die).
#
# The format is declarative data, not shell:
#
#   # comment, and blank lines, are ignored
#   name: ahrymx.waybar
#   area: desktop
#   needs: ahrymx.settuings ahrymx.wf-record-yad
#   deps: waybar fonts-font-awesome
#
# A package lives in exactly one scope directory, and the directory is the
# only thing that says which:
#
#   system/   writes /etc and runs the package manager. Needs root. Copy-only.
#             Declares itself irreversible: no --uninstall.
#   home/     writes the user's own files. Never root. Reversible.
#   tools/    copied to ~/Programs/<name>, invoked by hand. Never root.
#
# `scope` is therefore DERIVED (META_scope, set by meta_load from the parent
# directory) and never declared. A package that could put `scope: home` in its
# own metadata could write /etc while claiming not to; one that is found under
# home/ cannot. It is the same reasoning that makes `name:` have to equal the
# directory name -- two answers to one question is one answer too many.
#
# Grammar: a line is split on its FIRST colon; the key must be one this file
# knows; the value is taken literally to end of line and trimmed. No quoting,
# no continuations, no interpolation, no substitution.
#
# It is data rather than a sourced bash file for one reason: `--list` has to
# read the metadata of every package, and sourcing would mean *executing*
# every package's file to print a table. One stray line would take the
# listing down, and nothing would stop metadata drifting into logic.

# Keys this file recognises. A line with any other key is a warning, not a
# failure -- a newer package.meta should still be readable by an older
# bootstrap. This list is also what makes the eval below safe: only a name
# matched here is ever assigned to.
META_KEYS="name summary area surface needs deps deps-optional install install-args uninstall-args check test opt-in"

# The scope directories, in phase order -- which is also install order:
# everything under system/ before everything under home/ before tools/.
# Overridable only so lib/tests can point this at a scratch tree.
META_ROOTS="${BOOTSTRAP_ROOTS:-system home tools}"

# A key may contain '-', which a shell variable name may not, so the variable
# is the key with '-' replaced by '_': deps-optional -> $META_deps_optional.
meta_var() { printf 'META_%s' "${1//-/_}"; }

meta_reset() {
    local key
    for key in $META_KEYS; do
        eval "$(meta_var "$key")=''"
    done
    # Defaults, applied before parsing so a file may leave them out. Every
    # META_* variable is assigned through the eval above or here and read by
    # ./bootstrap, neither of which shellcheck can follow.
    # shellcheck disable=SC2034
    META_install="install.sh"
    # shellcheck disable=SC2034
    META_surface="any"
    # shellcheck disable=SC2034
    META_opt_in="no"
    # Derived by meta_load from the directory, never parsed from the file.
    # Cleared here so a failed load cannot leave the previous package's scope
    # standing -- which is the one way a read could place a package in the
    # wrong phase.
    # shellcheck disable=SC2034
    META_scope=""
}

# meta_load DIR -- parse DIR/package.meta into the META_* globals.
meta_load() {
    local dir="$1" file="$1/package.meta"
    local line key val lineno=0 ok=1

    meta_reset

    if [ ! -f "$file" ]; then
        warn "$dir has no package.meta"
        return 1
    fi

    # `|| [ -n "$line" ]` so a final line without a trailing newline is read.
    while IFS= read -r line || [ -n "$line" ]; do
        lineno=$((lineno + 1))

        # Blank, whitespace-only, and comment lines.
        case "${line#"${line%%[![:space:]]*}"}" in
            ''|'#'*) continue ;;
        esac

        case "$line" in
            *:*) ;;
            *)
                warn "$file:$lineno: not 'key: value' -- ignored"
                continue
                ;;
        esac

        key="${line%%:*}"
        val="${line#*:}"
        # Trim whitespace from both ends of each half.
        key="${key#"${key%%[![:space:]]*}"}"
        key="${key%"${key##*[![:space:]]}"}"
        val="${val#"${val%%[![:space:]]*}"}"
        val="${val%"${val##*[![:space:]]}"}"

        case " $META_KEYS " in
            *" $key "*) ;;
            *)
                warn "$file:$lineno: unknown key '$key' -- ignored"
                continue
                ;;
        esac

        # The right-hand side is the LITERAL \$val, so the value is expanded
        # once, by this assignment, and never a second time. Writing
        # eval "x=$val" instead would execute whatever the file contained.
        eval "$(meta_var "$key")=\$val"
    done < "$file"

    if [ -z "$META_name" ]; then
        warn "$file: no 'name:' key"
        ok=0
    elif [ "$META_name" != "$(basename -- "$dir")" ]; then
        warn "$file: name '$META_name' does not match directory '$(basename -- "$dir")'"
        ok=0
    fi

    # Scope comes from the directory the package was found in, which is why it
    # is read here rather than parsed above: there is no line in the file that
    # could disagree with it.
    local parent
    parent="$(basename -- "$(dirname -- "$dir")")"
    case " $META_ROOTS " in
        *" $parent "*) META_scope="$parent" ;;
        *)
            warn "$file: '$parent' is not a scope ($META_ROOTS)"
            ok=0
            ;;
    esac

    case "$META_opt_in" in
        yes|no) ;;
        *)
            warn "$file: opt-in must be 'yes' or 'no', not '$META_opt_in' -- read as 'no'"
            META_opt_in="no"
            ;;
    esac

    [ "$ok" -eq 1 ]
}

# meta_opt_in NAME -- true when NAME says `opt-in: yes`.
#
# An opt-in package is one a broad selection must not reach: it replaces a file
# the user is expected to edit afterwards (ahrymx.sway's ~/.config/sway/config),
# so re-running `--all` on a machine that has it would put the shipped copy back
# over their edits every time. The backup would keep the edits, but nobody
# wants to fish them out of a .bak after every upgrade. So --all, --scope and
# the menu's starting ticks all pass it over, and naming it is how it is asked
# for. Loads metadata, so do not call it from inside a walk holding META_*.
meta_opt_in() {
    meta_load "$(meta_dir "$1")" >/dev/null 2>&1 || return 1
    [ "$META_opt_in" = yes ]
}

#=============================================================================
# Finding a package
#
# A name is resolved by searching the scopes in order, so every caller says
# "ahrymx.waybar" and nothing outside this file composes a package path. That
# is the whole reason the three scopes cost so little: they are one function.
#=============================================================================

# meta_dir NAME -- print the directory holding NAME. Returns 1 if there is none.
meta_dir() {
    local root
    for root in $META_ROOTS; do
        [ -f "$META_REPO/$root/$1/package.meta" ] || continue
        printf '%s\n' "$META_REPO/$root/$1"
        return 0
    done
    return 1
}

meta_exists() { meta_dir "$1" >/dev/null 2>&1; }

# meta_scope_of NAME -- print the scope NAME lives in, or nothing.
# Path work only: it does not load metadata, so it is safe to call from
# inside a walk that is already holding META_* globals.
meta_scope_of() {
    local dir
    dir="$(meta_dir "$1")" || return 1
    basename -- "$(dirname -- "$dir")"
}

# meta_list [SCOPE...] -- every package holding a package.meta, in phase order
# and name-sorted within a phase. Prints names, one per line.
meta_list() {
    local roots="${*:-$META_ROOTS}" root dir
    for root in $roots; do
        for dir in "$META_REPO/$root"/*/; do
            [ -f "$dir/package.meta" ] || continue
            basename -- "${dir%/}"
        done
    done
}

# meta_list_grouped SCOPE -- SCOPE's packages ordered by area, then by name.
#
# Separate from meta_list because the two answer different questions. meta_list
# gives install order, which is data. This gives display order, which is
# presentation -- and the callers that draw an area heading only when it
# changes need their input sorted by area or they print the same heading twice.
# (They did: `terminal` appeared twice in --list, with `control` and `desktop`
# between the two halves.)
#
# Areas are ordered alphabetically rather than by a central list. An area is a
# free-text field with no behaviour attached, so a registry of them would be a
# second place to update for no answer it could give that sorting cannot.
meta_list_grouped() {
    local pkg
    while IFS= read -r pkg; do
        meta_load "$META_REPO/$1/$pkg" >/dev/null 2>&1
        printf '%s\t%s\n' "${META_area:-misc}" "$pkg"
    done < <(meta_list "$1") | sort | cut -f2
}

# meta_area_of NAME -- print NAME's area. Loads metadata, so do not call it
# from inside a walk that is holding META_* globals.
meta_area_of() {
    meta_load "$(meta_dir "$1")" >/dev/null 2>&1 || return 1
    printf '%s\n' "${META_area:-misc}"
}

# meta_resolve ARG -- ARG as a full package name.
#
# A name is <subdomain>.<subject> and the subdomain is the same for everything
# in this repo, so `./bootstrap waybar` has to keep working: an argument
# matches a full name, or the segment after the dot when exactly one package
# has it. Two matches is an error naming both rather than a guess -- the day a
# debian.waybar sits beside ahrymx.waybar, picking one silently is the worst
# available answer.
meta_resolve() {
    local arg="$1" pkg matches=()

    if meta_exists "$arg"; then printf '%s\n' "$arg"; return 0; fi

    while IFS= read -r pkg; do
        [ "${pkg#*.}" = "$arg" ] && matches+=("$pkg")
    done < <(meta_list)

    case "${#matches[@]}" in
        1) printf '%s\n' "${matches[0]}"; return 0 ;;
        0) warn "no such package: $arg"; return 1 ;;
        *) warn "'$arg' is ambiguous: ${matches[*]}"; return 1 ;;
    esac
}

#=============================================================================
# Ordering
#
# Two levels, and they are not the same kind of fact.
#
# PHASE comes from the scope directory: everything under system/ is installed
# before anything under home/, because a home package may reasonably expect
# the system packages to be there and the reverse is never true. It is a
# property of the privilege gradient, not of any package's opinion.
#
# WITHIN a phase, order comes from `needs`, resolved by depth-first search,
# rather than from an integer field: an explicit order rots on every insertion
# and says the same thing twice.
#
# So the DFS runs first over the whole graph, then its output is partitioned by
# phase. Partitioning after the walk rather than walking per-phase is what
# keeps a cross-phase `needs` edge legal: ahrymx.waybar may need a system
# package, and the edge is satisfied by the phase order without the walk
# having to know about scopes at all.
#=============================================================================

# meta_order PKG... -- fills MO_ORDER with PKG... plus everything they need,
# dependencies before the packages that need them, earlier phases first.
meta_order() {
    _MO_DONE=" "
    _MO_STACK=" "
    MO_ORDER=()
    local pkg
    for pkg in "$@"; do
        _meta_visit "$pkg" || return 1
    done
    _meta_order_by_phase
}

# Stable partition of MO_ORDER by scope, in META_ROOTS order. Stable, so the
# dependency order the walk just established survives inside each phase.
_meta_order_by_phase() {
    local root pkg sorted=()
    for root in $META_ROOTS; do
        for pkg in "${MO_ORDER[@]}"; do
            [ "$(meta_scope_of "$pkg")" = "$root" ] && sorted+=("$pkg")
        done
    done
    MO_ORDER=("${sorted[@]}")
}

_meta_visit() {
    local pkg="$1" needs n

    case "$_MO_DONE" in *" $pkg "*) return 0 ;; esac
    case "$_MO_STACK" in
        *" $pkg "*)
            die "dependency cycle through '$pkg':${_MO_STACK% } $pkg"
            ;;
    esac

    if ! meta_exists "$pkg"; then
        warn "no such package: $pkg"
        return 1
    fi

    _MO_STACK="$_MO_STACK$pkg "
    meta_load "$(meta_dir "$pkg")" || return 1

    # meta_load writes globals, so the recursion below overwrites $META_needs
    # before this package's own list has been walked. `for n in $needs`
    # expands its word list once, so reading the global directly happens to
    # work today -- measured, not assumed. The snapshot is kept because that
    # safety is a property of the loop construct and not of this function:
    # rewrite the loop as `while read` and the global would be read again on
    # every iteration, mid-recursion.
    # shellcheck disable=SC2154  # assigned by meta_load's eval
    needs="$META_needs"
    local scope="$META_scope"

    for n in $needs; do
        if ! meta_exists "$n"; then
            die "$pkg needs '$n', which is not a package in $META_REPO"
        fi
        # The privilege gradient only points one way. A home package needing a
        # system one is ordinary and the phase order satisfies it. A system
        # package needing a home one asks for the user's files to be in place
        # before root has run, which the phase order can never deliver -- so it
        # is a repo error rather than something to warn about and proceed past.
        if [ "$scope" = system ] && [ "$(meta_scope_of "$n")" != system ]; then
            die "$pkg is a system package and cannot need '$n', which is not"
        fi
        _meta_visit "$n" || return 1
    done

    _MO_STACK="${_MO_STACK%"$pkg "}"
    _MO_DONE="$_MO_DONE$pkg "
    MO_ORDER+=("$pkg")
}
