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
# The reference implementation is home/ahrymx.yazi/install.sh, and its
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

# The two read-only modes, both answered entirely from PAYLOAD. They are
# installer *modes* rather than package.meta fields, because the answer depends
# on --bin-dir and friends: "what does this own?" has no answer until the
# destinations are known, and the installer is the only thing that knows them.
LIB_STATUS="${LIB_STATUS:-0}"
LIB_PAYLOAD="${LIB_PAYLOAD:-0}"

# link or copy. The default differs per package on purpose: ahrymx.yazi and
# wf-record-yad default to link (you develop on them), waybar defaults to copy.
# A caller that wants copy assigns LIB_MODE=copy before sourcing or after.
LIB_MODE="${LIB_MODE:-link}"

# Set when --copy or --link was given explicitly, so a package that has no such
# distinction can refuse the flag rather than silently ignore it. settuings is
# that package: it builds a virtualenv and generates its launcher, so there is
# nothing to symlink and --link would be a lie rather than a no-op.
LIB_MODE_GIVEN="${LIB_MODE_GIVEN:-0}"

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

# A read-only mode that reached a write is a bug, so say which one.
#
# lib_parse_common_args understands --status and --payload on behalf of all six
# installers, but it cannot answer them: the answer needs PAYLOAD, which needs
# the destinations, which are only known after the installer's own flag loop has
# run. So the flags are recognised early and dispatched late, by
# lib_payload_modes -- and an installer that never calls it would otherwise
# swallow --status and perform a full install instead, which is the worst
# possible reading of a query.
#
# Checking here rather than carrying a "this installer supports it" flag means
# the guard costs no API, needs no upkeep, and catches the same mistake in an
# installer written years from now. lib_payload_modes exits, so a correct
# installer never reaches this.
_lib_assert_not_query() {
    if [ "$LIB_STATUS" -eq 1 ] || [ "$LIB_PAYLOAD" -eq 1 ]; then
        die "internal error: --status/--payload was given but never answered;" \
            "this installer must call lib_payload_modes before it writes anything"
    fi
}

# Echo every mutation, and skip it under --dry-run.
#
# Every write in every installer goes through this, which is what makes
# --dry-run trustworthy rather than aspirational.
run() {
    _lib_assert_not_query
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
#   a file whose bytes match SRC   -> removed, not backed up: nothing to keep
#   a tree that compares equal     -> removed, not backed up: nothing to keep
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
    # would change where their edits go.
    if [ ! -L "$dest" ] && [ -f "$dest" ] && [ -f "$src" ] && cmp -s -- "$src" "$dest"; then
        run rm -f -- "$dest"
        return 0
    fi

    # The same claim for a tree. cmp cannot speak for a directory, so this
    # asks the question the removal half already asks: does the whole tree
    # compare equal to its source, ignoring the caches lib_prune_caches takes
    # out? If it does, it is a copy we placed and there is nothing in it to
    # preserve. The rm is recursive rather than a mv because cp -R into an
    # existing directory would nest the source inside it.
    #
    # The file arm above shipped without this and nothing noticed for a while:
    # both packages with `dir` rows default to --link, and link mode returns
    # at the first arm of this function without ever reaching a content test.
    # tools/ made copy the default for a directory payload, and the very first
    # golden trace of one showed a re-install backing the tree up against
    # itself -- the exact growth the file arm exists to stop.
    if [ ! -L "$dest" ] && [ -d "$dest" ] && [ -d "$src" ]; then
        local excludes
        mapfile -t excludes < <(lib_cache_excludes)
        if diff -rq "${excludes[@]}" -- "$src" "$dest" >/dev/null 2>&1; then
            run rm -r -f -- "$dest"
            return 0
        fi
    fi

    local bak="$dest.bak.$LIB_STAMP"
    say "  backing up existing $dest to $bak"
    run mv -- "$dest" "$bak"
}

# Make room for a generated file, before the package writes it.
#
#   lib_backup_generated DEST MARKER
#
# A `gen` row is written by the package itself -- a heredoc, which cannot go
# through run() -- so lib_payload_install skips it and backup_path never runs
# over its destination. That left `cat > "$dest"` to follow whatever was
# already at that path, and a **symlink there sends the write through to its
# target**: somebody else's file, overwritten, with the installer reporting
# success and the link still looking untouched afterwards. Found by
# ahrymx.usb-notify's golden trace, whose PREEXISTING section seeds exactly
# that and recorded the write going somewhere it was not asked to go.
#
# Our own generated file carries the marker, so it is removed rather than
# backed up. Otherwise every reinstall would leave another
# <name>.bak.<timestamp> behind -- the same growth backup_path's byte-equality
# arm exists to stop for copies, which a generated file cannot use because it
# has no source to compare against.
#
# The ownership test is deliberately the same one lib_remove_generated_if_ours
# makes, down to excluding symlinks: a link in the place of a file we write is
# something the user put there, in both directions.
lib_backup_generated() {
    local dest="$1" marker="$2"

    [ -e "$dest" ] || [ -L "$dest" ] || return 0

    if [ ! -L "$dest" ] && [ -f "$dest" ] && grep -qF -- "$marker" "$dest" 2>/dev/null; then
        run rm -f -- "$dest"
        return 0
    fi

    # src is empty on purpose: there is no source file, so the byte-equality
    # and tree-equality arms cannot fire and this backs the destination up.
    backup_path "$dest" ""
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

# A developer tool's cache is not part of any package's payload.
#
# lib_remove_dir_if_ours already excludes these from the identity test it uses
# to decide whether an installed tree is ours, so the two halves of this
# library disagreed: the copy put caches in, the removal refused to look at
# them. kitty-plugins is the package that shows it -- its `dir` row copies the
# whole package directory, so a --copy install placed 27 cache entries in the
# user's kitty config, named after the interpreter AND the test runner that
# produced them (__pycache__/test_cli.cpython-313-pytest-9.1.1.pyc), so what
# landed there depended on whether the suite had been run and under which
# pytest. An installed tree should not have that property, and a golden trace
# recording it is a false CI failure waiting for the first clean clone.
#
# That failure then happened anyway, for .pytest_cache and .ruff_cache: the
# list was written out twice as literal `find` predicates and twice more as
# literal `--exclude=` flags, and the two newer names were added to none of
# the four. So the names live here once, and the three places that must agree
# about them read this array instead of spelling it out. A `dir` row copying a
# package root -- which is where a tool drops its cache -- is the normal case,
# not kitty-plugins being unusual.
#
# Directory names only: *.pyc is handled separately below, because a glob is
# not a directory name and `find -name` needs it as -type f.
LIB_CACHE_DIRS=(__pycache__ .pytest_cache .ruff_cache .mypy_cache)

# The same list as the `--exclude=` flags diff wants, so a caller can compare
# two trees by the same rule the copy places them by. Printed one per line
# because that is what "$(...)" word splitting wants and none of the names
# contain whitespace.
lib_cache_excludes() {
    local name
    for name in "${LIB_CACHE_DIRS[@]}"; do
        printf -- '--exclude=%s\n' "$name"
    done
    printf -- '--exclude=%s\n' '*.pyc'
}

# The prune is after the copy because cp has no --exclude and rsync is not
# installed on a bare Debian; find and rm are essential packages, so this
# needs no dependency decision. In link mode there is nothing to do -- the
# symlink does not duplicate the caches, and they stay regenerable in the
# checkout where they belong.
lib_prune_caches() {
    local dest="$1" name

    # A dry run copied nothing, so there is nothing to prune and nothing to
    # say about it. Returning before the `find` also keeps the dry-run
    # transcript free of a step that never happens.
    [ "$LIB_DRY" -eq 1 ] && return 0
    [ -d "$dest" ] || return 0

    for name in "${LIB_CACHE_DIRS[@]}"; do
        find "$dest" -depth -type d -name "$name" -exec rm -r -f -- '{}' + 2>/dev/null || true
    done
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

    # This one writes with printf and mv, not through run.
    _lib_assert_not_query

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

    # This one writes with printf and mv, not through run.
    _lib_assert_not_query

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

    # Counted like every other removal. Rewriting a file the user also owns is
    # the most invasive thing in this library, so a report line that said
    # "1 removed" while a block had also come out was the one place the tally
    # did not account for everything it had done.
    #
    # A file with no block of ours is neither removed nor kept: there was
    # nothing of ours there, and calling it "kept" would imply we found
    # something and declined to touch it.
    lib_removed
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
# The question on its own, because the install side asks it too -- a legacy row
# is reclaimed during an install, on exactly this test.
_lib_dest_is_ours() {
    local dest="$1" src="${2-}"

    if points_into_repo "$dest"; then
        return 0
    fi
    [ -n "$src" ] && [ ! -L "$dest" ] && [ -f "$dest" ] && [ -f "$src" ] \
        && cmp -s -- "$src" "$dest"
}

lib_remove_if_ours() {
    local dest="$1" src="${2-}"

    [ -e "$dest" ] || [ -L "$dest" ] || return 0

    local ours=1
    _lib_dest_is_ours "$dest" "$src" || ours=0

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
# The caches lib_prune_caches names are excluded because running a Python
# kitten creates one inside the installed copy; without that, a tree we did
# install would never compare equal once it had been used.
lib_remove_dir_if_ours() {
    local dest="$1" src="$2"

    [ -d "$dest" ] || [ -L "$dest" ] || return 0

    # A symlink is handled by the file path: it is a link, not a tree.
    if [ -L "$dest" ]; then
        lib_remove_if_ours "$dest"
        return 0
    fi

    local excludes
    mapfile -t excludes < <(lib_cache_excludes)
    if [ -d "$src" ] && diff -rq "${excludes[@]}" \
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
# Payload: one declaration, three behaviours
#
# Every installer used to state its destinations twice -- once in the install
# half and again in the uninstall half -- and all four ownership bugs found so
# far were the two halves disagreeing. waybar's uninstall named
# scripts/cpu-sensors.sh after install had started writing cpu-sensors.py;
# settuings' uninstall looked for the crash log only under --app-dir; devpods'
# rc block had no removal at all until the block helpers arrived. Each was a
# second mention of a path that someone forgot to change.
#
# So a package declares its destinations once, in an array called PAYLOAD, and
# the uninstall half and the new --status mode are both *derived* from it. The
# install half is derived too for the kinds where that is possible; for the rest
# it writes the same shell variable the row names, so a rename still cannot
# desync the two.
#
#   PAYLOAD=(
#       "file|$REPO/wf-record-yad|$bin_dir/wf-record-yad"
#       "file|$REPO/wf-record-yad.desktop|$desktop_dir/wf-record-yad.desktop"
#   )
#
# A row is KIND|A|B, pipe-separated. The six kinds below are not a design
# sketch: they were read back off every removal site in all six installers, and
# each one exists because some package's ownership test is genuinely different.
#
#   file    A=source, B=destination.
#           Ours when B links into LIB_OWNER_ROOT, or B's bytes equal A's.
#           Installed by lib_payload_install.
#
#   dir     A=source tree, B=destination.
#           Ours when B is a link into LIB_OWNER_ROOT, or the whole tree
#           compares equal to A ignoring byte-compiled Python.
#           Installed by lib_payload_install.
#
#   gen     A=marker line, B=destination.
#           For a file this repo *generates* rather than copies -- a launcher,
#           a .desktop entry, an uninstall helper -- where there is no source
#           to compare against. Ours when B contains the marker and is not a
#           symlink. The package writes B itself (a heredoc), so
#           lib_payload_install skips it.
#
#   tree    A=a path relative to B, B=destination directory.
#           For a directory this repo *builds*: settuings' venv. Ours when
#           B/A exists, which is pyvenv.cfg -- the file both python3 -m venv
#           and uv write, and the cheapest possible proof that a directory is
#           a venv we made rather than something the user put there.
#
#   link    A=the literal link target, B=the destination.
#           For a symlink this repo creates whose target is a string rather
#           than a path into the checkout: waybar's $target/config -> "config.jsonc",
#           relative on purpose so it survives the directory being moved. Not
#           the same as a file row in link mode, whose target is an absolute
#           path into the checkout and which a copy install writes as a copy;
#           a link row is a link in both modes, because the relative name is
#           the point. Ours when readlink says exactly A, which is a test no
#           owner-root check can make -- which is why this destination used to
#           be the one hand-written exception in waybar's uninstall.
#
#   block   A=block name, B=the file it lives in.
#           A delimited region inside a file somebody else owns: a shell rc,
#           kitty.conf. Ours when lib_block_present says so. Removal takes the
#           block out and leaves the file; it never removes the file.
#
#   app     A=unused, B=destination.
#           Something the installed program writes at runtime, which uninstall
#           must still clear: settuings' crash log. No marker is possible and
#           none is needed -- nothing else writes a file by that name there --
#           so it is removed whenever it is present.
#
#   legacy  A=current source, B=a destination an OLDER version installed.
#           Reclaimed on uninstall so an existing install is not orphaned by a
#           rename, and reclaimed on install too, so upgrading does not leave
#           the old name sitting next to the new one. Never written, and never
#           required by --status. The
#           ownership test is file's, which is why the cpu-sensors.sh reclaim
#           works for both shapes: a copy, because its bytes still equal the
#           renamed source, and a link, because readlink reports a path under
#           this repo even when that path no longer exists.
#
# The array is read by name rather than passed, because bash cannot pass an
# array by value and the alternative -- "${PAYLOAD[@]}" at four call sites --
# buys nothing. PAYLOAD is part of the contract; a package sets it before
# calling any lib_payload_* function.
#
# Deliberately NOT done: no interpolation, no package.meta syntax, no DSL. A
# row is built by ordinary shell expansion at the point where $bin_dir is
# already known, so there is nothing to parse and nothing to escape.
#==============================================================================

# Split one row. Sets _PL_KIND, _PL_A, _PL_B.
_lib_payload_split() {
    local row="$1" extra
    IFS='|' read -r _PL_KIND _PL_A _PL_B extra <<< "$row"
    [ -z "$extra" ] || die "payload row has too many fields (a path with a '|'?): $row"
    [ -n "$_PL_KIND" ] || die "payload row has no kind: $row"
    [ -n "$_PL_B" ] || die "payload row has no destination: $row"
    case "$_PL_KIND" in
        file|dir|link|gen|tree|block|app|legacy) : ;;
        *) die "unknown payload kind '$_PL_KIND' in row: $row" ;;
    esac
}

# How many rows. Public, because a package whose install presentation is its own
# still needs to walk its payload rather than restate it.
#
# Guards against an unset or empty PAYLOAD under set -u, which every installer
# sets.
lib_payload_count() {
    if [ -n "${PAYLOAD+x}" ]; then
        printf '%s' "${#PAYLOAD[@]}"
    else
        printf '0'
    fi
}

# Read row INDEX into LIB_ROW_KIND, LIB_ROW_SRC and LIB_ROW_DEST.
#
#   for ((i = 0; i < $(lib_payload_count); i++)); do
#       lib_payload_row "$i"
#       [ "$LIB_ROW_KIND" = file ] || continue
#       ...
#   done
#
# For the package whose install side cannot be the generic one -- ahrymx.yazi
# places fifteen things and prints bare names under headers rather than fifteen
# full-path lines. Walking the payload is still the point: the destinations stay
# stated once, and only the printing is its own.
lib_payload_row() {
    _lib_payload_split "${PAYLOAD[$1]}"
    # shellcheck disable=SC2034  # the three outputs of this function, read by callers
    LIB_ROW_KIND="$_PL_KIND"
    # shellcheck disable=SC2034
    LIB_ROW_SRC="$_PL_A"
    # shellcheck disable=SC2034
    LIB_ROW_DEST="$_PL_B"
}

#------------------------------------------------------------------------------
# Install
#------------------------------------------------------------------------------

# Place every row that has a generic install: file and dir.
#
# gen and tree are written by the package (a heredoc, a venv build) and app is
# written by the program at runtime, so those three are skipped here and still
# carry their weight in the other two behaviours -- the destination is stated
# once even when only one half of it can be generic. legacy is never written
# either, but it is the one skipped kind with something to do on the way in:
# an older version's file is taken away.
# Make DEST a symlink to the literal string WANT.
#
# Any symlink already there is replaced without a backup: either it is ours, or
# it is a link to something this row is about to supersede, and a link costs
# nothing to recreate. A regular file is left alone, because it is the user's --
# which is also why this does not go through install_file: there is no source
# file here to back anything up against.
_lib_payload_install_link() {
    local want="$1" dest="$2"

    if [ -L "$dest" ]; then
        run rm -f -- "$dest"
    fi
    if [ ! -e "$dest" ] && [ ! -L "$dest" ]; then
        say "  linking $dest -> $want"
        run ln -s -- "$want" "$dest"
    fi
}

# A destination an older version of this package installed, met on the way in
# rather than on the way out.
#
# An install cannot write a legacy row -- there is no source for the old name
# any more -- but leaving it is how a machine ends up holding both
# cpu-sensors.sh and cpu-sensors.py, one of which nothing reads. So the row is
# reclaimed here as well, on the same ownership test as the uninstall: a copy
# whose bytes still match the renamed source, or a link into this repo.
# Anything else is the user's own file under a name we used to use, and it is
# named and left.
_lib_payload_reclaim_legacy() {
    local src="$1" dest="$2"

    [ -e "$dest" ] || [ -L "$dest" ] || return 0

    if _lib_dest_is_ours "$dest" "$src"; then
        say "  reclaiming $dest, installed under that name by an older version"
        run rm -f -- "$dest"
    else
        warn "left $dest alone: an older version of this package installed one there, and this is not it"
    fi
}

lib_payload_install() {
    local i
    for ((i = 0; i < $(lib_payload_count); i++)); do
        _lib_payload_split "${PAYLOAD[i]}"
        case "$_PL_KIND" in
            file|dir)
                # A missing source would otherwise become a dangling symlink in
                # link mode and a silent skip in the installers that used to
                # guard each file with [ -f ... ]. It is a broken checkout, so
                # say so once here rather than defending against it per package.
                [ -e "$_PL_A" ] \
                    || die "payload source is missing from the checkout: $_PL_A"
                install_file "$_PL_A" "$_PL_B"
                ;;
            link)     _lib_payload_install_link "$_PL_A" "$_PL_B" ;;
            legacy)   _lib_payload_reclaim_legacy "$_PL_A" "$_PL_B" ;;
            *)        : ;;
        esac
    done
}

#------------------------------------------------------------------------------
# Remove
#------------------------------------------------------------------------------

# A generated file is ours when it still carries the marker we wrote into it.
#
#   lib_remove_generated_if_ours DEST MARKER
#
# A symlink is never ours here: this kind is for files we write, and a link in
# their place is something the user put there.
lib_remove_generated_if_ours() {
    local dest="$1" marker="$2"

    [ -e "$dest" ] || [ -L "$dest" ] || return 0

    if [ ! -L "$dest" ] && [ -f "$dest" ] && grep -qF -- "$marker" "$dest" 2>/dev/null; then
        run rm -f -- "$dest"
        say "  removed $dest"
        lib_removed
    else
        say "  kept $dest (not generated by this repo, or locally modified)"
        lib_kept
    fi
}

# A built directory is ours when it contains the file that proves we built it.
#
#   lib_remove_built_dir_if_ours DEST MARKER_RELATIVE_PATH
lib_remove_built_dir_if_ours() {
    local dest="$1" rel="$2"

    [ -e "$dest" ] || [ -L "$dest" ] || return 0

    if [ ! -L "$dest" ] && [ -d "$dest" ] && [ -f "$dest/$rel" ]; then
        run rm -r -f -- "$dest"
        say "  removed $dest"
        lib_removed
    else
        say "  kept $dest (no $rel; not built by this repo)"
        lib_kept
    fi
}

# A symlink of ours is ours only if it still points where we pointed it.
#
#   lib_remove_link_if_ours DEST WANTED_TARGET
#
# readlink works on a dangling link, so a link whose target has since been
# removed is still recognised -- which matters when removal walks backwards and
# takes the target out first.
lib_remove_link_if_ours() {
    local dest="$1" want="$2"

    [ -e "$dest" ] || [ -L "$dest" ] || return 0

    if [ -L "$dest" ] && [ "$(readlink -- "$dest")" = "$want" ]; then
        run rm -f -- "$dest"
        say "  removed $dest"
        lib_removed
    else
        say "  kept $dest (not installed by this repo, or locally modified)"
        lib_kept
    fi
}

# Something the program wrote at runtime. Present means remove it.
lib_remove_app_file() {
    local dest="$1"

    [ -e "$dest" ] || [ -L "$dest" ] || return 0

    run rm -f -- "$dest"
    say "  removed $dest"
    lib_removed
}

# Take the whole payload back out, last row first.
#
# Reverse order because a row's destination can sit inside an earlier row's
# directory, and the last thing in should be the first thing out. It costs
# nothing when the rows are independent, which they usually are.
lib_payload_remove() {
    local i
    for ((i = $(lib_payload_count) - 1; i >= 0; i--)); do
        _lib_payload_split "${PAYLOAD[i]}"
        case "$_PL_KIND" in
            file|legacy) lib_remove_if_ours "$_PL_B" "$_PL_A" ;;
            dir)         lib_remove_dir_if_ours "$_PL_B" "$_PL_A" ;;
            link)        lib_remove_link_if_ours "$_PL_B" "$_PL_A" ;;
            gen)         lib_remove_generated_if_ours "$_PL_B" "$_PL_A" ;;
            tree)        lib_remove_built_dir_if_ours "$_PL_B" "$_PL_A" ;;
            block)       lib_block_remove "$_PL_A" "$_PL_B" ;;
            app)         lib_remove_app_file "$_PL_B" ;;
        esac
    done
}

#------------------------------------------------------------------------------
# Status
#------------------------------------------------------------------------------

# One row's state: absent, installed, or modified.
#
# "modified" means something is at the destination that this repo did not put
# there, or put there and the user has since changed -- the same question each
# removal helper asks before it refuses to delete. Asking it without deleting
# anything is the only new behaviour in this file: --status is the removal
# ownership test, read out instead of acted on.
_lib_payload_state() {
    local kind="$1" a="$2" b="$3"

    # Only the dir arm reads this, but it is built here so that arm stays a
    # single condition. Not named _PL_* : that prefix belongs to the globals
    # _lib_payload_split writes, and this is a local.
    local excludes=()
    mapfile -t excludes < <(lib_cache_excludes)

    case "$kind" in
        file|legacy)
            if [ ! -e "$b" ] && [ ! -L "$b" ]; then
                printf 'absent'
            elif points_into_repo "$b"; then
                printf 'installed'
            elif [ ! -L "$b" ] && [ -f "$b" ] && [ -f "$a" ] && cmp -s -- "$a" "$b"; then
                printf 'installed'
            else
                printf 'modified'
            fi
            ;;
        link)
            if [ ! -e "$b" ] && [ ! -L "$b" ]; then
                printf 'absent'
            elif [ -L "$b" ] && [ "$(readlink -- "$b")" = "$a" ]; then
                printf 'installed'
            else
                printf 'modified'
            fi
            ;;
        dir)
            if [ ! -e "$b" ] && [ ! -L "$b" ]; then
                printf 'absent'
            elif [ -L "$b" ]; then
                if points_into_repo "$b"; then
                    printf 'installed'
                else
                    printf 'modified'
                fi
            elif [ -d "$a" ] && [ -d "$b" ] \
                && diff -rq "${excludes[@]}" \
                    -- "$a" "$b" >/dev/null 2>&1; then
                printf 'installed'
            else
                printf 'modified'
            fi
            ;;
        gen)
            if [ ! -e "$b" ] && [ ! -L "$b" ]; then
                printf 'absent'
            elif [ ! -L "$b" ] && [ -f "$b" ] && grep -qF -- "$a" "$b" 2>/dev/null; then
                printf 'installed'
            else
                printf 'modified'
            fi
            ;;
        tree)
            if [ ! -e "$b" ] && [ ! -L "$b" ]; then
                printf 'absent'
            elif [ ! -L "$b" ] && [ -d "$b" ] && [ -f "$b/$a" ]; then
                printf 'installed'
            else
                printf 'modified'
            fi
            ;;
        block)
            # The file is somebody else's, so its existence says nothing. Only
            # our block does, and a file without it is "absent" rather than
            # "modified" -- there is nothing of ours there to have modified.
            if [ ! -f "$b" ]; then
                printf 'absent'
            elif lib_block_present "$a" "$b"; then
                printf 'installed'
            else
                printf 'absent'
            fi
            ;;
        app)
            if [ -e "$b" ] || [ -L "$b" ]; then
                printf 'installed'
            else
                printf 'absent'
            fi
            ;;
    esac
}

# Is this kind part of what "installed" means?
#
# app and legacy are not. A crash log exists only if the program crashed, and a
# legacy destination exists only on a machine installed before a rename; a
# package with neither is fully installed. They are still listed, because a
# leftover from an older version is exactly the thing you want --status to
# show you.
_lib_payload_required() {
    case "$1" in
        app|legacy) return 1 ;;
        *)          return 0 ;;
    esac
}

# Print one line per row, then a verdict. Exit status is the verdict:
#
#   0  installed -- every required row is installed
#   1  absent    -- every required row is absent
#   2  partial   -- anything else, including a modified row
#
# Three codes rather than a word on stdout because the common caller is a
# script asking a yes/no question, and `install.sh --status >/dev/null` should
# answer it without parsing anything.
lib_payload_status() {
    local i n required=0 installed=0 absent=0 other=0 state verdict

    n="$(lib_payload_count)"
    for ((i = 0; i < n; i++)); do
        _lib_payload_split "${PAYLOAD[i]}"
        state="$(_lib_payload_state "$_PL_KIND" "$_PL_A" "$_PL_B")"

        if [ "$_PL_KIND" = block ]; then
            printf '  %-9s %-6s %s (block: %s)\n' \
                "$state" "$_PL_KIND" "$_PL_B" "$_PL_A"
        else
            printf '  %-9s %-6s %s\n' "$state" "$_PL_KIND" "$_PL_B"
        fi

        if _lib_payload_required "$_PL_KIND"; then
            required=$((required + 1))
            case "$state" in
                installed) installed=$((installed + 1)) ;;
                absent)    absent=$((absent + 1)) ;;
                *)         other=$((other + 1)) ;;
            esac
        fi
    done

    # A package with no required rows at all is a bug in its declaration, not
    # a state of the machine, so say so rather than claiming either verdict.
    if [ "$required" -eq 0 ]; then
        printf 'status: nothing declared\n'
        return 2
    fi

    if [ "$other" -eq 0 ] && [ "$installed" -eq "$required" ]; then
        verdict=installed
    elif [ "$other" -eq 0 ] && [ "$absent" -eq "$required" ]; then
        verdict=absent
    else
        verdict=partial
    fi
    printf 'status: %s (%d of %d installed)\n' "$verdict" "$installed" "$required"

    case "$verdict" in
        installed) return 0 ;;
        absent)    return 1 ;;
        *)         return 2 ;;
    esac
}

#------------------------------------------------------------------------------
# Print
#------------------------------------------------------------------------------

# What this package would place, without touching the filesystem.
#
# Unlike --dry-run this does not depend on the machine at all: no backups are
# considered, nothing is read. It answers "what does this own?" -- which is the
# question you ask before you let a package near your config, and the question
# the cross-package conflict test asks of all six at once.
lib_payload_print() {
    local i n

    n="$(lib_payload_count)"
    for ((i = 0; i < n; i++)); do
        _lib_payload_split "${PAYLOAD[i]}"
        case "$_PL_KIND" in
            file|dir)
                printf '  %-6s %s <- %s\n' "$_PL_KIND" "$_PL_B" "$_PL_A" ;;
            link)
                printf '  %-6s %s -> %s\n' "$_PL_KIND" "$_PL_B" "$_PL_A" ;;
            gen)
                printf '  %-6s %s (generated)\n' "$_PL_KIND" "$_PL_B" ;;
            tree)
                printf '  %-6s %s (built; proved by %s)\n' "$_PL_KIND" "$_PL_B" "$_PL_A" ;;
            block)
                printf '  %-6s %s (block: %s)\n' "$_PL_KIND" "$_PL_B" "$_PL_A" ;;
            app)
                printf '  %-6s %s (written by the program)\n' "$_PL_KIND" "$_PL_B" ;;
            legacy)
                printf '  %-6s %s (an older version placed this)\n' "$_PL_KIND" "$_PL_B" ;;
        esac
    done
}

#------------------------------------------------------------------------------
# The two read-only modes, dispatched
#------------------------------------------------------------------------------

# Answer --payload or --status and exit; return without doing anything if
# neither was asked for.
#
#   lib_payload_modes "wf-record-yad"
#
# Called by an installer once PAYLOAD is built and before the uninstall/install
# branch. Yes, a library function that exits -- which is worth one line of
# justification: the alternative is five lines of identical branching in each of
# six installers, and the point of this round is that a behaviour common to all
# six has exactly one implementation. A query also outranks --uninstall here, so
# `--status --uninstall` reports and removes nothing rather than removing and
# then reporting on the wreckage.
lib_payload_modes() {
    local name="$1" rc

    if [ "$LIB_PAYLOAD" -eq 1 ]; then
        printf '%s would place:\n' "$name"
        lib_payload_print
        exit 0
    fi

    if [ "$LIB_STATUS" -eq 1 ]; then
        printf '%s install state:\n' "$name"
        lib_payload_status
        rc=$?
        exit "$rc"
    fi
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
            --copy)       LIB_MODE="copy"; LIB_MODE_GIVEN=1 ;;
            --link)       LIB_MODE="link"; LIB_MODE_GIVEN=1 ;;
            --uninstall)  LIB_UNINSTALL=1 ;;
            --status)     LIB_STATUS=1 ;;
            --payload)    LIB_PAYLOAD=1 ;;
            -n|--dry-run) LIB_DRY=1 ;;
            *)            LIB_ARGS_REST+=("$1") ;;
        esac
        shift
    done
}
