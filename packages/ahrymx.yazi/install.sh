#!/usr/bin/env bash
#
# ahrymx.yazi — install the Yazi config and plugins in this repo.
#
#   ./install.sh              symlink everything into your Yazi config dir
#   ./install.sh --copy       copy instead, for machines you don't develop on
#   ./install.sh --dry-run    print what would happen, touch nothing
#   ./install.sh --uninstall  remove the links this script made
#
# Anything already in place is moved aside to <name>.bak.<timestamp> rather
# than overwritten.

set -euo pipefail

REPO="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)"
PLUGIN_SRC="$REPO/yazi-plugins"
CONFIG_FILES=(init.lua keymap.toml yazi.toml theme.toml)

mode=link
dry=0
uninstall=0
target=""

say()  { printf '%s\n' "$*"; }
warn() { printf 'warning: %s\n' "$*" >&2; }
die()  { printf 'error: %s\n' "$*" >&2; exit 1; }

usage() {
	cat <<-EOF
		ahrymx.yazi — install the Yazi config and plugins in this repo.

		  ./install.sh              symlink everything into your Yazi config dir
		  ./install.sh --copy       copy instead, for machines you don't develop on
		  ./install.sh --dry-run    print what would happen, touch nothing
		  ./install.sh --uninstall  remove the links this script made
		  ./install.sh --target DIR install somewhere other than the default

		Anything already in place is moved aside to <name>.bak.<timestamp>
		rather than overwritten.
	EOF
}

# True only for a symlink whose target sits inside this repo.
points_into_repo() {
	[ -L "$1" ] || return 1
	case "$(readlink -- "$1")" in
		"$REPO"/*) return 0 ;;
		*) return 1 ;;
	esac
}

# Echo every mutation, and skip it under --dry-run.
run() {
	if [ "$dry" -eq 1 ]; then
		printf '  would: %s\n' "$*"
	else
		"$@"
	fi
}

while [ $# -gt 0 ]; do
	case "$1" in
		--copy)      mode=copy ;;
		--link)      mode=link ;;
		--uninstall) uninstall=1 ;;
		-n|--dry-run) dry=1 ;;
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
stamp="$(date +%Y%m%d-%H%M%S)"

[ -d "$PLUGIN_SRC" ] || die "no yazi-plugins/ next to this script — is $REPO the repo root?"

#==============================================================================
# Uninstall
#
# Only ever removes symlinks that point back into this repo. A copied install,
# or a file you wrote yourself, is reported and left alone — this script does
# not delete anything it didn't create.
#==============================================================================

if [ "$uninstall" -eq 1 ]; then
	say "Removing links into $REPO from $target"
	removed=0
	kept=0

	for path in "$target"/* "$plugins_dir"/*; do
		[ -e "$path" ] || [ -L "$path" ] || continue

		if points_into_repo "$path"; then
			run rm -f -- "$path"
			say "  removed $path"
			removed=$((removed + 1))
		fi
	done

	for name in "${CONFIG_FILES[@]}"; do
		path="$target/$name"
		if [ -e "$path" ] && [ ! -L "$path" ]; then
			warn "$path is a real file, not a link — left in place"
			kept=$((kept + 1))
		fi
	done

	say "Removed $removed link(s); left $kept file(s) alone."
	exit 0
fi

#==============================================================================
# Install
#==============================================================================

# Move an existing destination out of the way, unless it is already our link.
backup() {
	local dest=$1 src=$2

	if [ -L "$dest" ] && [ "$(readlink -- "$dest")" = "$src" ]; then
		run rm -f -- "$dest"
		return 0
	fi

	[ -e "$dest" ] || [ -L "$dest" ] || return 0

	local bak="$dest.bak.$stamp"
	say "  backing up $(basename -- "$dest") -> $(basename -- "$bak")"
	run mv -- "$dest" "$bak"
}

place() {
	local src=$1 dest=$2

	backup "$dest" "$src"
	if [ "$mode" = copy ]; then
		run cp -R -- "$src" "$dest"
	else
		run ln -s -- "$src" "$dest"
	fi
	say "  $(basename -- "$dest")"
}

say "Installing ahrymx.yazi ($mode) into $target"
if [ "$dry" -eq 1 ]; then
	say "(dry run — nothing will be written)"
fi

run mkdir -p -- "$plugins_dir"

say "Config:"
found=0
for name in "${CONFIG_FILES[@]}"; do
	[ -e "$REPO/$name" ] || continue
	place "$REPO/$name" "$target/$name"
	found=$((found + 1))
done
[ "$found" -gt 0 ] || warn "no config files found in $REPO"

say "Plugins:"
count=0
for src in "$PLUGIN_SRC"/*.yazi; do
	[ -d "$src" ] || continue
	place "$src" "$plugins_dir/$(basename -- "$src")"
	count=$((count + 1))
done
[ "$count" -gt 0 ] || warn "no *.yazi directories in $PLUGIN_SRC"

#==============================================================================
# What the config expects to find on the system
#==============================================================================

command -v yazi >/dev/null 2>&1 || warn "yazi is not on \$PATH"
command -v wl-copy >/dev/null 2>&1 || warn "wl-copy is not on \$PATH — ahrymx-wl-clipboard needs wl-clipboard"

say
say "Done. $count plugin(s), $found config file(s)."
if [ "$mode" = link ]; then
	say "Edits in $REPO take effect immediately; no reinstall needed."
fi
