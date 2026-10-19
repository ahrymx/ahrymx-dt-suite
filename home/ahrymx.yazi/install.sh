#!/usr/bin/env bash
#
# ahrymx.yazi — install the Yazi config and plugins in this repo.
#
#   ./install.sh              symlink everything into your Yazi config dir
#   ./install.sh --copy       copy instead, for machines you don't develop on
#   ./install.sh --dry-run    print what would happen, touch nothing
#   ./install.sh --uninstall  remove the links this script made
#   ./install.sh --status     report whether each destination is installed
#   ./install.sh --payload    list what this package would place
#
# Anything already in place is moved aside to <name>.bak.<timestamp> rather
# than overwritten.

set -euo pipefail

REPO="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)"
PLUGIN_SRC="$REPO/yazi-plugins"
CONFIG_FILES=(init.lua keymap.toml yazi.toml theme.toml)

# Walk up for the shared library rather than assuming a depth, so this keeps
# working if the package moves. Runs standalone; bootstrap is not required.
REPO_ROOT="$REPO"
while [ "$REPO_ROOT" != / ] && [ ! -f "$REPO_ROOT/lib/common.sh" ]; do
	REPO_ROOT="$(dirname -- "$REPO_ROOT")"
done
if [ ! -f "$REPO_ROOT/lib/common.sh" ]; then
	printf 'error: cannot find lib/common.sh above %s\n' "$REPO" >&2
	exit 1
fi
# shellcheck source-path=SCRIPTDIR/../..
# shellcheck source=lib/common.sh
. "$REPO_ROOT/lib/common.sh"

# Ownership is scoped to this package, not the whole checkout: --uninstall
# should only ever reclaim links this package made. LIB_REPLACE_OWNED_LINKS
# stays at its default 0, so only a link pointing at exactly the file we are
# about to install is reclaimed and everything else is moved aside -- this
# script does not delete anything it didn't create.
lib_set_owner_root "$REPO"

target=""

usage() {
	cat <<-EOF
		ahrymx.yazi — install the Yazi config and plugins in this repo.

		  ./install.sh              symlink everything into your Yazi config dir
		  ./install.sh --copy       copy instead, for machines you don't develop on
		  ./install.sh --dry-run    print what would happen, touch nothing
		  ./install.sh --uninstall  remove the links this script made
		  ./install.sh --target DIR install somewhere other than the default
		  ./install.sh --status     report whether each destination is installed
		  ./install.sh --payload    list what this package would place
	  ./install.sh -h|--help    this

		Anything already in place is moved aside to <name>.bak.<timestamp>
		rather than overwritten.
	EOF
}

lib_parse_common_args "$@"
set -- "${LIB_ARGS_REST[@]}"

while [ $# -gt 0 ]; do
	case "$1" in
		--target)    target="${2-}"; [ -n "$target" ] || die "--target needs a directory"; shift ;;
		--target=*)  target="${1#*=}" ;;
		-h|--help)   usage; exit 0 ;;
		*)           printf 'unknown option: %s\n\n' "$1" >&2; usage >&2; exit 2 ;;
	esac
	shift
done

# Yazi's own resolution order.
if [ -z "$target" ]; then
	if [ -n "${YAZI_CONFIG_HOME-}" ]; then
		target="$YAZI_CONFIG_HOME"
	else
		target="${XDG_CONFIG_HOME:-$HOME/.config}/yazi"
	fi
fi

plugins_dir="$target/plugins"

[ -d "$PLUGIN_SRC" ] || die "no yazi-plugins/ next to this script — is $REPO the repo root?"

#==============================================================================
# What this package owns
#
# Fifteen destinations, built by the same two loops that used to drive the
# install directly: four config files and every *.yazi directory in the repo.
# Stated once here, which is what the install loops below now walk.
#
# The config files are gated on existing in the repo, as the install half always
# was. Before the payload the uninstall half was not gated, so the two halves
# disagreed about a config file that had been removed from the repo -- harmless
# today, because all four are present, and exactly the shape of disagreement
# this is here to make impossible.
#
# The leftover sweep at the end of uninstall is not a row and cannot be: it is
# about destinations that are NOT in the payload any more.
#==============================================================================
PAYLOAD=()
for name in "${CONFIG_FILES[@]}"; do
	[ -e "$REPO/$name" ] || continue
	PAYLOAD+=("file|$REPO/$name|$target/$name")
done
for src in "$PLUGIN_SRC"/*.yazi; do
	[ -d "$src" ] || continue
	PAYLOAD+=("dir|$src|$plugins_dir/$(basename -- "$src")")
done

lib_payload_modes ahrymx.yazi

#==============================================================================
# Uninstall
#
# Removes only what this package put here: a symlink pointing back into it, or
# a file or plugin directory byte-identical to its source. Anything you wrote
# or edited yourself is reported and left alone — this script does not delete
# anything it didn't create.
#
# Both shapes have to be handled, because --copy is a supported install mode.
# Testing only the default (link) is how this came to report "Removed 0
# link(s)" after a --copy install and leave eleven plugin directories behind
# without even naming them.
#==============================================================================

if [ "$LIB_UNINSTALL" -eq 1 ]; then
	say "Removing ahrymx.yazi from $target"

	lib_payload_remove

	# Whatever is left pointing into this package: a plugin since removed from
	# the repo, or something an older version of this script placed. Only ever
	# a link — a real file at this point is not ours to touch.
	for path in "$target"/* "$plugins_dir"/*; do
		[ -L "$path" ] || continue
		if points_into_repo "$path"; then
			run rm -f -- "$path"
			say "  removed $path (no longer part of this package)"
			lib_removed
		fi
	done

	lib_report_removal
	exit 0
fi

#==============================================================================
# Install
#==============================================================================

# Fourteen destinations, so this prints bare names under headers rather than
# the library's full-path lines. Placement and backup are the shared ones.
place() {
	local src=$1 dest=$2

	backup_path "$dest" "$src"
	lib_link_or_copy "$src" "$dest"
	say "  $(basename -- "$dest")"
}

say "Installing ahrymx.yazi ($LIB_MODE) into $target"
if [ "$LIB_DRY" -eq 1 ]; then
	say "(dry run — nothing will be written)"
fi

run mkdir -p -- "$plugins_dir"

# Both loops walk the payload rather than rebuilding its sources, so the
# fifteen destinations are stated in exactly one place. The kind is what
# separates them: a config file is a file row, a plugin is a dir row.
say "Config:"
found=0
for ((i = 0; i < $(lib_payload_count); i++)); do
	lib_payload_row "$i"
	[ "$LIB_ROW_KIND" = file ] || continue
	place "$LIB_ROW_SRC" "$LIB_ROW_DEST"
	found=$((found + 1))
done
[ "$found" -gt 0 ] || warn "no config files found in $REPO"

say "Plugins:"
count=0
for ((i = 0; i < $(lib_payload_count); i++)); do
	lib_payload_row "$i"
	[ "$LIB_ROW_KIND" = dir ] || continue
	place "$LIB_ROW_SRC" "$LIB_ROW_DEST"
	count=$((count + 1))
done
[ "$count" -gt 0 ] || warn "no *.yazi directories in $PLUGIN_SRC"

#==============================================================================
# What the config expects to find on the system
#==============================================================================

need_cmd yazi || true
need_cmd wl-copy "ahrymx-wl-clipboard needs wl-clipboard" || true

say
say "Done. $count plugin(s), $found config file(s)."
if [ "$LIB_MODE" = link ]; then
	say "Edits in $REPO take effect immediately; no reinstall needed."
fi
