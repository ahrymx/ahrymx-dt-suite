#!/usr/bin/env bash
# ==============================================================================
# Waybar Taskbar Installer
#
# Installs or links the Waybar taskbar configuration into ~/.config/waybar
# and installs the settuings-launch helper script into ~/.local/bin
#
# Usage:
#   ./install.sh              copy configs into ~/.config/waybar
#   ./install.sh --link       symlink instead of copying
#   ./install.sh --dry-run    preview actions without modifying anything
#   ./install.sh --uninstall  remove links/files created by this script
#   ./install.sh --target DIR install into custom directory
#   ./install.sh --status     report whether each destination is installed
#   ./install.sh --payload    list what this package would place
# ==============================================================================

set -euo pipefail

REPO="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)"
SCRIPTS_SRC="$REPO/scripts"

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

# Waybar defaults to copy, unlike the other packages: a bar you edit in the
# repo and reload is the unusual case, not the normal one. Do not "unify" this
# -- it changes what a plain re-run does on an existing machine.
LIB_MODE=copy

# Links may point anywhere in the checkout, and
# a link of ours is reclaimed rather than backed up -- both as before.
lib_set_owner_root "$REPO_ROOT"
# shellcheck disable=SC2034  # read by lib/common.sh, which shellcheck cannot follow
LIB_REPLACE_OWNED_LINKS=1

target=""
bin_dir="${HOME}/.local/bin"

usage() {
    cat <<-EOF
	Waybar Taskbar Package Installer

	  ./install.sh              install (copy) configs into ~/.config/waybar
	  ./install.sh --link       symlink configs instead of copying
	  ./install.sh --dry-run    preview actions without modifying anything
	  ./install.sh --uninstall  remove files/links created by this script
	  ./install.sh --target DIR install into custom directory
	  ./install.sh --bin-dir DIR install launcher into custom bin dir
	  ./install.sh --status     report whether each destination is installed
	  ./install.sh --payload    list what this package would place
	  ./install.sh -h|--help    this

	Existing configs are backed up to <name>.bak.<timestamp> before replacement.
	EOF
}

lib_parse_common_args "$@"
set -- "${LIB_ARGS_REST[@]}"

while [ $# -gt 0 ]; do
    case "$1" in
        --target)    target="${2-}"; [ -n "$target" ] || die "--target needs a directory"; shift ;;
        --target=*)  target="${1#*=}" ;;
        --bin-dir)   bin_dir="${2-}"; [ -n "$bin_dir" ] || die "--bin-dir needs a directory"; shift ;;
        --bin-dir=*) bin_dir="${1#*=}" ;;
        -h|--help)   usage; exit 0 ;;
        *)           printf 'unknown option: %s\n\n' "$1" >&2; usage >&2; exit 2 ;;
    esac
    shift
done

if [ -z "$target" ]; then
    target="${XDG_CONFIG_HOME:-$HOME/.config}/waybar"
fi

# ==============================================================================
# What this package owns
#
# Stated once, in the order it is installed; removal walks it backwards.
#
# Two rows exist only because of history and are worth reading as such. The
# bin_dir copy of cpu-sensors keeps the name waybar-cpu-sensors across the
# .sh -> .py rename, so a bar that already calls it keeps working; and the
# legacy row reclaims the name this script used to install under $target, so an
# existing install is not orphaned by that rename. Both shapes of the old name
# are reclaimed: a copy, because its bytes still equal the renamed source, and a
# link, because readlink reports a path under this repo even though that path no
# longer exists. settuings' waybar plugin also seeds that file, so it can be
# there without this installer having put it there.
# ==============================================================================
PAYLOAD=(
    "file|$REPO/config.jsonc|$target/config.jsonc"
    "file|$REPO/style.css|$target/style.css"

    # Waybar reads either "config" or "config.jsonc", so the former points at
    # the latter and both names work. Relative on purpose, so it survives the
    # directory being moved -- and that relative target is exactly why this
    # needs a link row rather than a file row.
    "link|config.jsonc|$target/config"

    "file|$SCRIPTS_SRC/settuings-launch.sh|$bin_dir/settuings-launch"
    "file|$SCRIPTS_SRC/cpu-sensors.py|$target/scripts/cpu-sensors.py"
    "file|$SCRIPTS_SRC/cpu-sensors.py|$bin_dir/waybar-cpu-sensors"

    "legacy|$SCRIPTS_SRC/cpu-sensors.py|$target/scripts/cpu-sensors.sh"
)

lib_payload_modes waybar

# ==============================================================================
# Uninstall Mode
# ==============================================================================
if [ "$LIB_UNINSTALL" -eq 1 ]; then
    say "Uninstalling Waybar taskbar configs linked from $REPO..."
    lib_payload_remove
    lib_report_removal
    exit 0
fi

# ==============================================================================
# Install / Link Mode
# ==============================================================================
say "Installing Waybar taskbar to $target (mode: $LIB_MODE)..."
run mkdir -p -- "$target"
run mkdir -p -- "$target/scripts"
run mkdir -p -- "$bin_dir"

lib_payload_install

# The payload places the files; these three are the ones that have to be
# executable afterwards.
run chmod +x "$bin_dir/settuings-launch"
run chmod +x "$target/scripts/cpu-sensors.py"
run chmod +x "$bin_dir/waybar-cpu-sensors"

#==============================================================================
# What the bar expects to find on the system
#
# config.jsonc calls wf-record-yad and settuings-launch from its modules, and
# settuings-launch needs settuings itself. This installer used to reach into
# ../wf-record-yad and install that package's binary on its behalf, which put
# a copy over the symlink wf-record-yad's own installer had just made and
# meant installing waybar quietly installed something else. It is a declared
# `needs` in package.meta now, so wf-record-yad installs itself and the only
# job left here is to say what is missing.
#==============================================================================

say "Dependencies:"
missing=0
need_cmd waybar "required; nothing will display without it" || missing=$((missing + 1))
need_cmd wf-record-yad \
    "needed by the custom/wf-record module; install the wf-record-yad package" || true
need_cmd settuings \
    "needed by settuings-launch, which several modules call on click" || true
need_cmd sensors "needed by the cpu-sensors module; install lm-sensors" || true
need_cmd jq      "needed by some module scripts" || true
if [ "$missing" -eq 0 ]; then
    say "  all required dependencies present"
fi

say "Waybar taskbar installation complete!"
if [ "$LIB_DRY" -eq 0 ] && command -v pkill >/dev/null 2>&1 && pgrep -x waybar >/dev/null 2>&1; then
    say "Reloading running Waybar instance (SIGUSR2)..."
    pkill -SIGUSR2 waybar 2>/dev/null || true
else
    say "To reload running Waybar: pkill -SIGUSR2 waybar"
fi
