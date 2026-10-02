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
        lib_prune_caches "$2"
    fi
}

# Byte-compiled Python is not part of any package's payload.
#
# lib_remove_dir_if_ours already excludes __pycache__ and *.pyc from the
# identity test it uses to decide whether an installed tree is ours, so the
# two halves of this library disagreed: the copy put caches in, the removal
# refused to look at them. kitty-plugins is the package that shows it -- a
# --copy install placed 27 cache entries in the user's kitty config, named
# after the interpreter AND the test runner that produced them
# (__pycache__/test_cli.cpython-313-pytest-9.1.1.pyc), so what landed there
# depended on whether the suite had been run and under which pytest. An
# installed tree should not have that property, and a golden trace recording
# it is a false CI failure waiting for the first clean clone.
#
# The prune is after the copy because cp has no --exclude and rsync is not
# installed on a bare Debian; find and rm are essential packages, so this
# needs no dependency decision. In link mode there is nothing to do -- the
# symlink does not duplicate the caches, and they stay regenerable in the
# checkout where they belong.
lib_prune_caches() {
    local dest="$1"

    # A dry run copied nothing, so there is nothing to prune and nothing to
    # say about it. Returning before the `find` also keeps the dry-run
    # transcript free of a step that never happens.
    [ "$LIB_DRY" -eq 1 ] && return 0
    [ -d "$dest" ] || return 0

    find "$dest" -depth -type d -name __pycache__ -exec rm -r -f -- '{}' + 2>/dev/null || true
    find "$dest" -type f -name '*.pyc' -delete 2>/dev/null || true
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
# Managed blocks inside files the user also owns
#
# Two packages need to add lines to a file that is not theirs -- devpods to a
# shell rc, kitty-plugins to kitty.conf -- and both previously appended with no
# way to find their own lines again, so --uninstall could not undo them. A
# delimited block solves both: it is findable, replaceable, and removable
# without touching a single line the user wrote.
#
# The transformation is a fixed point on purpose: strip our block, drop trailing
# blank lines, then append one blank line and the block. Re-running produces a
# byte-identical file, so there is nothing to back up and nothing accumulates --
# the same trap the .bak growth in backup_path was. The only thing it normalises
# is blank lines at end of file.
#==============================================================================

lib_block_begin() { printf '# >>> %s (managed by linux_configs_n_scripts) >>>' "$1"; }
lib_block_end()   { printf '# <<< %s (managed by linux_configs_n_scripts) <<<' "$1"; }

# True when FILE already contains NAME's block.
lib_block_present() {
    local name="$1" file="$2"
    [ -f "$file" ] || return 1
    grep -qxF -- "$(lib_block_begin "$name")" "$file"
}

# stdin -> stdout, with NAME's block and trailing blank lines removed.
_lib_block_strip() {
    local begin end
    begin="$(lib_block_begin "$1")"
    end="$(lib_block_end "$1")"
    awk -v b="$begin" -v e="$end" '
        $0 == b { inblock = 1; next }
        $0 == e { inblock = 0; next }
        !inblock { print }
    ' | awk '
        # Hold blank lines back and only emit them if real content follows, so
        # trailing blanks disappear but interior ones survive.
        /^[[:space:]]*$/ { pending = pending $0 "\n"; next }
        { printf "%s", pending; pending = ""; print }
    '
}

# Copy FILE aside once per run, leaving the original in place.
#
# Unlike backup_path, which moves a destination out of the way, this is for a
# file we are about to edit in place and must not take away -- a shell rc, a
# kitty.conf. The "once per run" matters: a single install can touch the same
# file twice (install the managed block, then strip a legacy mapping), and
# because every backup in a run shares LIB_STAMP, a second copy would overwrite
# the first and leave a .bak holding an intermediate state rather than what the
# user started with.
lib_backup_copy() {
    local file="$1" bak="$1.bak.$LIB_STAMP"

    [ -f "$file" ] || return 0
    if [ -e "$bak" ]; then
        return 0
    fi
    if [ "$LIB_DRY" -eq 1 ]; then
        say "  would: back up $file to $bak"
        return 0
    fi
    say "  backing up existing $file to $bak"
    cp -p -- "$file" "$bak"
}

# Put CONTENT inside NAME's block in FILE, adding or replacing it.
# Does nothing at all when the file already says exactly this.
lib_block_install() {
    local name="$1" file="$2" content="$3"
    local desired tmp

    if [ -f "$file" ]; then
        desired="$(_lib_block_strip "$name" < "$file")"
        if [ -n "$desired" ]; then
            # One blank line between the user's last line and our block.
            desired="$desired"$'\n\n'
        fi
    else
        desired=""
    fi
    desired="$desired$(lib_block_begin "$name")"$'\n'"$content"$'\n'"$(lib_block_end "$name")"

    if [ -f "$file" ] && [ "$desired" = "$(cat -- "$file")" ]; then
        say "  $name block in $file is already current"
        return 0
    fi

    if [ "$LIB_DRY" -eq 1 ]; then
        if lib_block_present "$name" "$file"; then
            say "  would: replace the $name block in $file"
        else
            say "  would: add a $name block to $file"
        fi
        printf '%s\n' "$content" | sed 's/^/    | /'
        return 0
    fi

    # Back up only when there is something of the user's to lose.
    lib_backup_copy "$file"

    tmp="$file.lib-tmp.$$"
    printf '%s\n' "$desired" > "$tmp"
    mv -- "$tmp" "$file"
    say "  wrote the $name block to $file"
}

# Take NAME's block back out of FILE, leaving everything else alone.
lib_block_remove() {
    local name="$1" file="$2" desired tmp

    if [ ! -f "$file" ]; then
        return 0
    fi
    if ! lib_block_present "$name" "$file"; then
        say "  no $name block in $file"
        return 0
    fi

    if [ "$LIB_DRY" -eq 1 ]; then
        say "  would: remove the $name block from $file"
        return 0
    fi

    desired="$(_lib_block_strip "$name" < "$file")"
    lib_backup_copy "$file"

    tmp="$file.lib-tmp.$$"
    if [ -n "$desired" ]; then
        printf '%s\n' "$desired" > "$tmp"
    else
        : > "$tmp"
    fi
    mv -- "$tmp" "$file"
    say "  removed the $name block from $file"
}

#==============================================================================
# Uninstalling
#==============================================================================

# Remove DEST if it is one of ours, and account for it either way.
#
#   lib_remove_if_ours DEST [SRC]
#
# DEST is ours when it is a symlink into LIB_OWNER_ROOT, or -- when SRC is
# given -- a regular file whose bytes are identical to SRC.
#
# That second case is not a nicety. A package installed in copy mode leaves no
# link to recognise, so a points_into_repo-only test calls every one of its own
# files foreign: waybar's --uninstall after a default install reported
# "0 removed, 7 kept" and left the machine fully configured. Byte equality is
# the right test because it preserves the contract exactly -- a file the user
# has edited is no longer identical, so it is kept, and a file we copied and
# they never touched is ours to remove.
lib_remove_if_ours() {
    local dest="$1" src="${2-}"

    [ -e "$dest" ] || [ -L "$dest" ] || return 0

    local ours=1
    if points_into_repo "$dest"; then
        :
    elif [ -n "$src" ] && [ ! -L "$dest" ] && [ -f "$dest" ] && [ -f "$src" ] \
        && cmp -s -- "$src" "$dest"; then
        :
    else
        ours=0
    fi

    if [ "$ours" -eq 1 ]; then
        run rm -f -- "$dest"
        say "  removed $dest"
        LIB_REMOVED=$((LIB_REMOVED + 1))
    else
        say "  kept $dest (not installed by this repo, or locally modified)"
        LIB_KEPT=$((LIB_KEPT + 1))
    fi
}

# For a package whose uninstall loop is its own (ahrymx.yazi globs a directory
# rather than naming destinations), so it can still report one total.
# The directory form of lib_remove_if_ours: a tree we copied and the user has
# not modified is ours.
#
# Kept separate rather than folded into lib_remove_if_ours because recursive
# deletion of a directory under someone's config is the most dangerous thing in
# this library, and it should not hide inside the function people reach for by
# habit. The guard is a full tree comparison, so a single edited byte anywhere
# in the tree means it is kept.
#
# __pycache__ is excluded because running a Python kitten creates it inside the
# installed copy; without that, a tree we did install would never compare equal
# once it had been used.
lib_remove_dir_if_ours() {
    local dest="$1" src="$2"

    [ -d "$dest" ] || [ -L "$dest" ] || return 0

    # A symlink is handled by the file path: it is a link, not a tree.
    if [ -L "$dest" ]; then
        lib_remove_if_ours "$dest"
        return 0
    fi

    if [ -d "$src" ] && diff -rq --exclude=__pycache__ --exclude='*.pyc' \
        -- "$src" "$dest" >/dev/null 2>&1; then
        run rm -r -f -- "$dest"
        say "  removed $dest"
        LIB_REMOVED=$((LIB_REMOVED + 1))
    else
        say "  kept $dest (not installed by this repo, or locally modified)"
        LIB_KEPT=$((LIB_KEPT + 1))
    fi
}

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
