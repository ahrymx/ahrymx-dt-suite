#!/usr/bin/env bash
# ==============================================================================
# wf-record-yad Package Installer
#
# Installs or links wf-record-yad into ~/.local/bin (or custom --bin-dir)
# and installs the .desktop launcher into ~/.local/share/applications
#
# Usage:
#   ./install.sh                  symlink binary and desktop entry (default: link)
#   ./install.sh --copy           copy instead of symlinking
#   ./install.sh --dry-run        preview actions without modifying anything
#   ./install.sh --uninstall      remove files/links created by this script
#   ./install.sh --bin-dir DIR    install binary into custom directory
#   ./install.sh --desktop-dir DIR install desktop file into custom directory
# ==============================================================================

set -euo pipefail

REPO="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)"

mode="link"
dry=0
uninstall=0
bin_dir="${HOME}/.local/bin"
desktop_dir="${XDG_DATA_HOME:-$HOME/.local/share}/applications"

say()  { printf '%s\n' "$*"; }
warn() { printf 'warning: %s\n' "$*" >&2; }
die()  { printf 'error: %s\n' "$*" >&2; exit 1; }

usage() {
    cat <<-EOF
	wf-record-yad Package Installer

	  ./install.sh                  install (symlink) binary and desktop entry
	  ./install.sh --link           symlink binary and desktop entry (default)
	  ./install.sh --copy           copy instead of symlinking
	  ./install.sh --dry-run        preview actions without modifying anything
	  ./install.sh --uninstall      remove files/links created by this script
	  ./install.sh --bin-dir DIR    install binary into custom directory (default: ~/.local/bin)
	  ./install.sh --desktop-dir DIR install desktop file into custom directory

	Existing files are backed up to <name>.bak.<timestamp> before replacement.
	EOF
}

REPO_ROOT="$(cd -- "$REPO/../.." && pwd)"

points_into_repo() {
    [ -L "$1" ] || return 1
    case "$(readlink -- "$1")" in
        "$REPO_ROOT"/*) return 0 ;;
        *) return 1 ;;
    esac
}

run() {
    if [ "$dry" -eq 1 ]; then
        printf '  would: %s\n' "$*"
    else
        "$@"
    fi
}

while [ $# -gt 0 ]; do
    case "$1" in
        --copy)        mode=copy ;;
        --link)        mode="link" ;;
        --uninstall)   uninstall=1 ;;
        -n|--dry-run)  dry=1 ;;
        --bin-dir)     bin_dir="${2-}"; [ -n "$bin_dir" ] || die "--bin-dir needs a directory"; shift ;;
        --bin-dir=*)   bin_dir="${1#*=}" ;;
        --desktop-dir) desktop_dir="${2-}"; [ -n "$desktop_dir" ] || die "--desktop-dir needs a directory"; shift ;;
        --desktop-dir=*) desktop_dir="${1#*=}" ;;
        -h|--help)     usage; exit 0 ;;
        *)             printf 'unknown option: %s\n\n' "$1" >&2; usage >&2; exit 2 ;;
    esac
    shift
done

stamp="$(date +%Y%m%d-%H%M%S)"

# ==============================================================================
# Uninstall Mode
# ==============================================================================
if [ "$uninstall" -eq 1 ]; then
    say "Uninstalling wf-record-yad from $bin_dir and $desktop_dir..."
    removed=0
    kept=0

    bin_dest="$bin_dir/wf-record-yad"
    if [ -e "$bin_dest" ] || [ -L "$bin_dest" ]; then
        if points_into_repo "$bin_dest"; then
            run rm -f "$bin_dest"
            say "  removed $bin_dest"
            removed=$((removed + 1))
        else
            say "  kept $bin_dest (not linked to this repo)"
            kept=$((kept + 1))
        fi
    fi

    desktop_dest="$desktop_dir/wf-record-yad.desktop"
    if [ -e "$desktop_dest" ] || [ -L "$desktop_dest" ]; then
        if points_into_repo "$desktop_dest"; then
            run rm -f "$desktop_dest"
            say "  removed $desktop_dest"
            removed=$((removed + 1))
        else
            say "  kept $desktop_dest (not linked to this repo)"
            kept=$((kept + 1))
        fi
    fi

    say "Uninstall finished: $removed removed, $kept kept."
    exit 0
fi

# ==============================================================================
# Install / Link Mode
# ==============================================================================
say "Installing wf-record-yad (mode: $mode)..."
run mkdir -p "$bin_dir"
run mkdir -p "$desktop_dir"

install_file() {
    local src="$1"
    local dest="$2"

    if [ -e "$dest" ] || [ -L "$dest" ]; then
        if points_into_repo "$dest"; then
            run rm -f "$dest"
        else
            say "  backing up existing $dest to ${dest}.bak.$stamp"
            run mv "$dest" "${dest}.bak.$stamp"
        fi
    fi

    if [ "$mode" = "link" ]; then
        say "  linking $dest -> $src"
        run ln -s "$src" "$dest"
    else
        say "  copying $src -> $dest"
        run cp "$src" "$dest"
    fi
}

install_file "$REPO/wf-record-yad" "$bin_dir/wf-record-yad"
run chmod +x "$bin_dir/wf-record-yad"

if [ -f "$REPO/wf-record-yad.desktop" ]; then
    install_file "$REPO/wf-record-yad.desktop" "$desktop_dir/wf-record-yad.desktop"
fi

say "wf-record-yad installation complete!"
say "Binary installed at: $bin_dir/wf-record-yad"
