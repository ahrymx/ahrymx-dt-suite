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
#   ./install.sh --status         report whether each destination is installed
#   ./install.sh --payload        list what this package would place
# ==============================================================================

set -euo pipefail

REPO="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)"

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

# This package's links may point anywhere in the checkout, and a link of ours
# is reclaimed rather than backed up -- both as before the library existed.
lib_set_owner_root "$REPO_ROOT"
# shellcheck disable=SC2034  # read by lib/common.sh, which shellcheck cannot follow
LIB_REPLACE_OWNED_LINKS=1

bin_dir="${HOME}/.local/bin"
desktop_dir="${XDG_DATA_HOME:-$HOME/.local/share}/applications"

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
	  ./install.sh --status         report whether each destination is installed
	  ./install.sh --payload        list what this package would place
	  ./install.sh -h|--help        this

	Existing files are backed up to <name>.bak.<timestamp> before replacement.
	EOF
}

lib_parse_common_args "$@"
set -- "${LIB_ARGS_REST[@]}"

while [ $# -gt 0 ]; do
    case "$1" in
        --bin-dir)       bin_dir="${2-}"; [ -n "$bin_dir" ] || die "--bin-dir needs a directory"; shift ;;
        --bin-dir=*)     bin_dir="${1#*=}" ;;
        --desktop-dir)   desktop_dir="${2-}"; [ -n "$desktop_dir" ] || die "--desktop-dir needs a directory"; shift ;;
        --desktop-dir=*) desktop_dir="${1#*=}" ;;
        -h|--help)       usage; exit 0 ;;
        *)               printf 'unknown option: %s\n\n' "$1" >&2; usage >&2; exit 2 ;;
    esac
    shift
done

# ==============================================================================
# What this package owns
#
# Stated once. Install, uninstall and --status are all derived from it, which is
# what stops the two halves drifting apart -- the failure that left a copy
# install of this very package behind, because the uninstall half had no source
# to compare the bytes against.
# ==============================================================================
PAYLOAD=(
    "file|$REPO/wf-record-yad|$bin_dir/wf-record-yad"
    "file|$REPO/wf-record-yad.desktop|$desktop_dir/wf-record-yad.desktop"
)

lib_payload_modes ahrymx.wf-record-yad

# ==============================================================================
# Uninstall Mode
# ==============================================================================
if [ "$LIB_UNINSTALL" -eq 1 ]; then
    say "Uninstalling wf-record-yad from $bin_dir and $desktop_dir..."
    lib_payload_remove
    lib_report_removal
    exit 0
fi

# ==============================================================================
# Install / Link Mode
# ==============================================================================
say "Installing wf-record-yad (mode: $LIB_MODE)..."
run mkdir -p -- "$bin_dir"
run mkdir -p -- "$desktop_dir"

lib_payload_install

# The payload places the file; only this package needs it to be executable.
run chmod +x "$bin_dir/wf-record-yad"

# ==============================================================================
# What the tool expects to find on the system
#
# Warn-only, never fatal: installing the launcher before the recorder is a
# legitimate thing to do on a machine that is still being set up. The split
# between required and optional follows README.md.
# ==============================================================================
say "Dependencies:"
missing=0
for dep in wf-recorder yad; do
    need_cmd "$dep" "required; wf-record-yad cannot record without it" || missing=$((missing + 1))
done
need_cmd slurp      "needed for region, window and GIF modes" || true
need_cmd jq         "needed for window-snapping mode" || true
need_cmd pactl      "needed for audio capture" || true
need_cmd wl-copy    "optional; copies the saved path to the clipboard" || true
need_cmd notify-send "optional; desktop notifications" || true
if [ "$missing" -eq 0 ]; then
    say "  all required dependencies present"
fi

say "wf-record-yad installation complete!"
say "Binary installed at: $bin_dir/wf-record-yad"
