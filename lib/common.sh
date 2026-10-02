#!/usr/bin/env bash
#
# common.sh — the logic every installer in this repo was carrying its own copy
# of. Source it; do not run it.
#
#   _here="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)"
#   _root="$_here"
#   while [ "$_root" != / ] && [ ! -f "$_root/lib/common.sh" ]; do
#       _root="$(dirname -- "$_root")"
#   done
#   [ -f "$_root/lib/common.sh" ] || { echo "cannot find lib/common.sh" >&2; exit 1; }
#   # shellcheck source=../../lib/common.sh
#   . "$_root/lib/common.sh"
#
# The reference implementation is packages/ahrymx.yazi/install.sh, and its
# contract is the one this file exists to make repo-wide:
#
#     this script does not delete anything it didn't create.
#
# Deliberately does NOT set -e/-u/-o pipefail. Some callers want them and some
# do not (ahrymx.yazi/check.sh and waybar/check.sh aggregate failures on
# purpose), and a sourced file silently changing its caller's error handling is
# how you get a script that stops halfway through an install without saying so.

#==============================================================================
# State
#
# Every knob is `${X:-default}` so a caller can set its own policy *before*
# sourcing, and so sourcing twice is harmless.
#==============================================================================

# Set by lib_parse_common_args, read by run / install_file.
LIB_DRY="${LIB_DRY:-0}"
LIB_UNINSTALL="${LIB_UNINSTALL:-0}"

# link or copy. The default differs per package on purpose: ahrymx.yazi and
# wf-record-yad default to link (you develop on them), waybar defaults to copy.
# A caller that wants copy assigns LIB_MODE=copy before sourcing or after.
LIB_MODE="${LIB_MODE:-link}"

# One timestamp per run, so a single invocation's backups sort together.
LIB_STAMP="${LIB_STAMP:-$(date +%Y%m%d-%H%M%S)}"

# The directory that points_into_repo tests against: "ours" means a symlink
# whose target is under here. This is a per-package choice and NOT a detail to
# unify -- ahrymx.yazi scopes to its own package directory, waybar and
# wf-record-yad scope to the repo root. Widening a package's scope silently
# widens what its --uninstall deletes.
LIB_OWNER_ROOT="${LIB_OWNER_ROOT:-}"

# How backup_path treats a destination that is already a symlink of ours:
#
#   0  (default, ahrymx.yazi's rule) only a link pointing at exactly the file
#      we are about to install is reclaimed. Anything else -- including a link
#      into our own tree aimed somewhere unexpected -- is moved aside, because
#      we did not necessarily put it there.
#
#   1  (waybar's and wf-record-yad's rule) any link satisfying
#      points_into_repo is removed without a backup.
#
# The two installers that want 1 already behave that way; the flag keeps that
# difference visible instead of quietly picking one.
LIB_REPLACE_OWNED_LINKS="${LIB_REPLACE_OWNED_LINKS:-0}"

# Counters for the "N removed, M kept" line every uninstall prints.
LIB_REMOVED=0
LIB_KEPT=0

#==============================================================================
# Output
#==============================================================================

say()  { printf '%s\n' "$*"; }
warn() { printf 'warning: %s\n' "$*" >&2; }
die()  { printf 'error: %s\n' "$*" >&2; exit 1; }

#==============================================================================
# Locating things
#==============================================================================

# The directory of the script that called us, symlinks unresolved.
#
# Unresolved is the point: an installer invoked through a symlink still means
# the checkout it lives in, not wherever the link sits. (Resolving is what put
# wf-record-yad's state file inside the git repo.)
lib_script_dir() {
    cd -- "$(dirname -- "${BASH_SOURCE[1]}")" && pwd
}

# The repo root, found by walking up for lib/common.sh.
#
# Replaces the fixed-depth "$REPO/../.." that waybar and wf-record-yad used,
# which silently resolves to the wrong directory the moment a package moves or
# gains a subdirectory.
lib_repo_root() {
    local dir="${1:-$(cd -- "$(dirname -- "${BASH_SOURCE[1]}")" && pwd)}"
    while [ "$dir" != / ] && [ ! -f "$dir/lib/common.sh" ]; do
        dir="$(dirname -- "$dir")"
    done
    [ -f "$dir/lib/common.sh" ] || die "cannot find the repo root above ${1:-$PWD}"
    printf '%s\n' "$dir"
}

# Declare what this package owns. Pass the package dir for per-package
# ownership, or the repo root for repo-wide.
lib_set_owner_root() {
    [ -n "${1-}" ] || die "lib_set_owner_root needs a directory"
    LIB_OWNER_ROOT="$1"
}

# True only for a symlink whose target sits inside LIB_OWNER_ROOT.
#
# Everything the uninstallers delete passes through here, so it is intentionally
# narrow: a real file is never ours, and neither is a link pointing elsewhere.
points_into_repo() {
    [ -n "$LIB_OWNER_ROOT" ] || die "points_into_repo called before lib_set_owner_root"
    [ -L "$1" ] || return 1
    case "$(readlink -- "$1")" in
        "$LIB_OWNER_ROOT"/*) return 0 ;;
        *) return 1 ;;
    esac
}

#==============================================================================
# Doing things
#==============================================================================

# Echo every mutation, and skip it under --dry-run.
#
# Every write in every installer goes through this, which is what makes
# --dry-run trustworthy rather than aspirational.
run() {
    if [ "$LIB_DRY" -eq 1 ]; then
        printf '  would: %s\n' "$*"
    else
        "$@"
    fi
}

# Warn-only dependency check. Installing the config for a tool you have not
# installed yet is a legitimate thing to do on a fresh machine, so this never
# fails the install.
need_cmd() {
    local cmd="$1" hint="${2-}"
    command -v "$cmd" >/dev/null 2>&1 && return 0
    if [ -n "$hint" ]; then
        warn "$cmd is not on \$PATH -- $hint"
    else
        warn "$cmd is not on \$PATH"
    fi
    return 1
}

# Clear DEST so SRC can be installed there, preserving anything we did not put
# there ourselves.
#
#   our exact link already         -> unlink, we are about to recreate it
#   our link (LIB_REPLACE_OWNED..) -> unlink
#   nothing there                  -> nothing to do
#   anything else                  -> moved to DEST.bak.<stamp>
backup_path() {
    local dest=$1 src=$2

    if [ -L "$dest" ] && [ "$(readlink -- "$dest")" = "$src" ]; then
        run rm -f -- "$dest"
        return 0
    fi

    if [ "$LIB_REPLACE_OWNED_LINKS" -eq 1 ] && points_into_repo "$dest"; then
        run rm -f -- "$dest"
        return 0
    fi

    [ -e "$dest" ] || [ -L "$dest" ] || return 0

    # A copy install re-run with nothing changed used to back up every
    # destination against itself, so each run in a new second left another
    # <name>.bak.<timestamp> behind, forever: measured at 0 -> 6 -> 6 -> 12
    # files across four runs of waybar's installer in its default copy mode.
    # (Runs 2 and 3 collapsed only because they shared a one-second date
    # stamp.) There is nothing to preserve when the bytes already match.
    #
    # Symlinks are excluded deliberately: a link we do not own that happens to
    # resolve to identical content is still the user's link, and losing it
    # would change where their edits go. Directories are excluded because cmp
    # cannot speak for a tree.
    if [ ! -L "$dest" ] && [ -f "$dest" ] && [ -f "$src" ] && cmp -s -- "$src" "$dest"; then
        run rm -f -- "$dest"
        return 0
    fi

    local bak="$dest.bak.$LIB_STAMP"
    say "  backing up existing $dest to $bak"
    run mv -- "$dest" "$bak"
}

# The placement step on its own: no backup, no announcement. Exists so that a
# package which prints its own progress (ahrymx.yazi lists bare names under
# Config:/Plugins: headers, which reads far better for fourteen items) does not
# need its own copy of the link-or-copy decision.
#
# cp -R because ahrymx.yazi places plugin *directories*; for a regular file it
# is identical to plain cp.
lib_link_or_copy() {
    if [ "$LIB_MODE" = link ]; then
        run ln -s -- "$1" "$2"
    else
        run cp -R -- "$1" "$2"
    fi
}

# Put SRC at DEST, per LIB_MODE, backing up whatever was there, announcing
# itself as it goes.
install_file() {
    local src="$1" dest="$2"

    backup_path "$dest" "$src"

    if [ "$LIB_MODE" = link ]; then
        say "  linking $dest -> $src"
    else
        say "  copying $src -> $dest"
    fi
    lib_link_or_copy "$src" "$dest"
}

#==============================================================================
# Uninstalling
#==============================================================================

# Remove DEST if it is one of ours, and account for it either way.
lib_remove_if_ours() {
    local dest="$1"

    [ -e "$dest" ] || [ -L "$dest" ] || return 0

    if points_into_repo "$dest"; then
        run rm -f -- "$dest"
        say "  removed $dest"
        LIB_REMOVED=$((LIB_REMOVED + 1))
    else
        say "  kept $dest (not linked to this repo)"
        LIB_KEPT=$((LIB_KEPT + 1))
    fi
}

# For a package whose uninstall loop is its own (ahrymx.yazi globs a directory
# rather than naming destinations), so it can still report one total.
lib_removed() { LIB_REMOVED=$((LIB_REMOVED + 1)); }
lib_kept()    { LIB_KEPT=$((LIB_KEPT + 1)); }

lib_report_removal() {
    say "Uninstall finished: $LIB_REMOVED removed, $LIB_KEPT kept."
}

#==============================================================================
# Argument parsing
#==============================================================================

# Consume the flags all the installers share and leave the rest in
# LIB_ARGS_REST for the caller's own loop:
#
#   lib_parse_common_args "$@"
#   set -- "${LIB_ARGS_REST[@]}"
#
# Both --opt VAL and --opt=VAL forms of a package's own options survive here
# untouched; this function only recognises its own flags.
lib_parse_common_args() {
    LIB_ARGS_REST=()
    while [ $# -gt 0 ]; do
        case "$1" in
            --copy)       LIB_MODE="copy" ;;
            --link)       LIB_MODE="link" ;;
            --uninstall)  LIB_UNINSTALL=1 ;;
            -n|--dry-run) LIB_DRY=1 ;;
            *)            LIB_ARGS_REST+=("$1") ;;
        esac
        shift
    done
}
