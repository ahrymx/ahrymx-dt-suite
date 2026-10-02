#!/usr/bin/env bash
#
# lib/meta.sh -- read packages/<pkg>/package.meta, and order packages by their
# declared dependencies.
#
# Sourced by ./bootstrap. Expects lib/common.sh to have been sourced first
# (it uses warn/die).
#
# The format is declarative data, not shell:
#
#   # comment, and blank lines, are ignored
#   name: waybar
#   needs: settuings wf-record-yad
#   deps: waybar fonts-font-awesome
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
META_KEYS="name summary surface optional needs deps deps-optional install install-args uninstall-args check test"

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
    META_optional="no"
    # shellcheck disable=SC2034
    META_surface="any"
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

    [ "$ok" -eq 1 ]
}

# meta_list -- every package directory holding a package.meta, in name order.
# Prints names, one per line.
meta_list() {
    local dir
    for dir in "$META_PACKAGES"/*/; do
        [ -f "$dir/package.meta" ] || continue
        basename -- "${dir%/}"
    done
}

meta_exists() { [ -f "$META_PACKAGES/$1/package.meta" ]; }

#=============================================================================
# Ordering
#
# Install order comes from `needs`, resolved by depth-first search, rather
# than from an integer field: an explicit order rots on every insertion and
# says the same thing twice.
#=============================================================================

# meta_order PKG... -- fills MO_ORDER with PKG... plus everything they need,
# dependencies before the packages that need them.
meta_order() {
    _MO_DONE=" "
    _MO_STACK=" "
    MO_ORDER=()
    local pkg
    for pkg in "$@"; do
        _meta_visit "$pkg" || return 1
    done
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
    meta_load "$META_PACKAGES/$pkg" || return 1

    # meta_load writes globals, so the recursion below overwrites $META_needs
    # before this package's own list has been walked. `for n in $needs`
    # expands its word list once, so reading the global directly happens to
    # work today -- measured, not assumed. The snapshot is kept because that
    # safety is a property of the loop construct and not of this function:
    # rewrite the loop as `while read` and the global would be read again on
    # every iteration, mid-recursion.
    # shellcheck disable=SC2154  # assigned by meta_load's eval
    needs="$META_needs"

    for n in $needs; do
        if ! meta_exists "$n"; then
            die "$pkg needs '$n', which is not a package in $META_PACKAGES"
        fi
        _meta_visit "$n" || return 1
    done

    _MO_STACK="${_MO_STACK%"$pkg "}"
    _MO_DONE="$_MO_DONE$pkg "
    MO_ORDER+=("$pkg")
}
