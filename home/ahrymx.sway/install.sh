#!/usr/bin/env bash
# ==============================================================================
# ahrymx.sway Package Installer
#
# Installs this repo's sway config as ~/.config/sway/config. Whatever was there
# is moved to config.bak.<date>-<time> first, so nothing is lost; a re-run with
# the shipped file already in place backs nothing up.
#
# Usage:
#   ./install.sh                  copy the config into ~/.config/sway (default)
#   ./install.sh --link           symlink it instead (edits then land in the repo)
#   ./install.sh --dry-run        preview actions without modifying anything
#   ./install.sh --uninstall      remove it and put the newest backup back
#   ./install.sh --target DIR     install into DIR instead of ~/.config/sway
#   ./install.sh --status         report whether the config is installed
#   ./install.sh --payload        list what this package would place
#
# Opt-in (package.meta): `./bootstrap --all` passes this package over, because
# the file it places is one you are expected to edit, and putting the shipped
# copy back on every upgrade would bury those edits in .bak files. It is
# installed when named -- `./bootstrap sway` -- or ticked in the menu.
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

# Copy by default, like waybar: the config is yours to edit once it is placed,
# and a link would send those edits into the checkout.
LIB_MODE=copy

lib_set_owner_root "$REPO_ROOT"
# shellcheck disable=SC2034  # read by lib/common.sh, which shellcheck cannot follow
LIB_REPLACE_OWNED_LINKS=1

target=""

usage() {
    cat <<-EOF
	ahrymx.sway Package Installer

	  ./install.sh              install (copy) the config into ~/.config/sway
	  ./install.sh --link       symlink it instead of copying
	  ./install.sh --copy       copy it (the default; here for symmetry)
	  ./install.sh --dry-run    preview actions without modifying anything
	  ./install.sh --uninstall  remove it and restore the newest backup
	  ./install.sh --target DIR install into a custom directory
	  ./install.sh --status     report whether each destination is installed
	  ./install.sh --payload    list what this package would place
	  ./install.sh -h|--help    this

	An existing config is moved to config.bak.<date>-<time> before replacement.
	EOF
}

lib_parse_common_args "$@"
set -- "${LIB_ARGS_REST[@]}"

while [ $# -gt 0 ]; do
    case "$1" in
        --target)   target="${2-}"; [ -n "$target" ] || die "--target needs a directory"; shift ;;
        --target=*) target="${1#*=}" ;;
        -h|--help)  usage; exit 0 ;;
        *)          printf 'unknown option: %s\n\n' "$1" >&2; usage >&2; exit 2 ;;
    esac
    shift
done

if [ -z "$target" ]; then
    target="${XDG_CONFIG_HOME:-$HOME/.config}/sway"
fi

# ==============================================================================
# What this package owns
#
# One file. Not the settuings/ directory beside it, which settuings writes, and
# not the backups, which are yours.
# ==============================================================================
PAYLOAD=(
    "file|$REPO/config|$target/config"
)

lib_payload_modes ahrymx.sway

# The newest config.bak.<stamp> in $target, or nothing. LIB_STAMP is
# YYYYMMDD-HHMMSS, so name order is date order.
newest_backup() {
    local bak newest=""
    for bak in "$target"/config.bak.*; do
        [ -e "$bak" ] || [ -L "$bak" ] || continue
        newest="$bak"
    done
    printf '%s' "$newest"
}

# ==============================================================================
# Uninstall Mode
#
# Removing the config leaves sway on /etc/sway/config, which has no waybar and
# no settuings include -- worse than whatever you had before installing. So the
# newest backup goes back in its place. Asked before the removal, not after:
# under --dry-run nothing is removed, and the plan should still say what a real
# run would do.
# ==============================================================================
if [ "$LIB_UNINSTALL" -eq 1 ]; then
    say "Uninstalling ahrymx.sway from $target..."
    restore=""
    if _lib_dest_is_ours "$target/config" "$REPO/config"; then
        restore="$(newest_backup)"
    fi
    lib_payload_remove
    if [ -n "$restore" ]; then
        say "  restoring $restore to $target/config"
        run mv -- "$restore" "$target/config"
    fi
    lib_report_removal
    exit 0
fi

# ==============================================================================
# Install / Link Mode
# ==============================================================================
say "Installing ahrymx.sway (mode: $LIB_MODE)..."
run mkdir -p -- "$target"

lib_payload_install

say "Dependencies:"
need_cmd sway "required; this is its config" || true
need_cmd waybar "the bar this config starts (ahrymx.waybar)" || true
need_cmd kitty "the terminal on \$mod+Return" || true
need_cmd fuzzel "the launcher on \$mod+d" || true
need_cmd pactl "volume keys" || true
need_cmd brightnessctl "brightness keys" || true
need_cmd playerctl "media keys" || true
need_cmd grim "the Print key" || true

say "ahrymx.sway installation complete!"
say "Config installed at: $target/config -- reload sway with \$mod+Shift+c"
