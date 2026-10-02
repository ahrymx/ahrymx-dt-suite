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
# Uninstall Mode
# ==============================================================================
if [ "$LIB_UNINSTALL" -eq 1 ]; then
    say "Uninstalling Waybar taskbar configs linked from $REPO..."

    # dest <- src, so a copy install can be recognised by content. Without
    # the source, every copied file looks foreign and nothing is removed.
    lib_remove_if_ours "$target/config.jsonc"            "$REPO/config.jsonc"
    lib_remove_if_ours "$target/style.css"               "$REPO/style.css"
    lib_remove_if_ours "$target/scripts/cpu-sensors.py"  "$SCRIPTS_SRC/cpu-sensors.py"
    lib_remove_if_ours "$bin_dir/settuings-launch"       "$SCRIPTS_SRC/settuings-launch.sh"
    lib_remove_if_ours "$bin_dir/waybar-cpu-sensors"     "$SCRIPTS_SRC/cpu-sensors.py"

    # The name this script used to install, so an existing install is not
    # orphaned by the rename. Both shapes are reclaimed: a copy, because the
    # content is byte-identical to the renamed source, and a link, because
    # readlink still reports a path under this repo even though that path no
    # longer exists. settuings' waybar plugin also seeded this file, so it can
    # be here without waybar's installer having put it here.
    lib_remove_if_ours "$target/scripts/cpu-sensors.sh"  "$SCRIPTS_SRC/cpu-sensors.py"

    # $target/config is the relative link we create ourselves. readlink gives
    # "config.jsonc", which no owner-root test can recognise, so it needs its
    # own check rather than being quietly left behind forever.
    if [ -L "$target/config" ] && [ "$(readlink -- "$target/config")" = "config.jsonc" ]; then
        run rm -f -- "$target/config"
        say "  removed $target/config"
        lib_removed
    elif [ -e "$target/config" ] || [ -L "$target/config" ]; then
        say "  kept $target/config (not created by this repo)"
        lib_kept
    fi

    lib_report_removal
    exit 0
fi

# ==============================================================================
# Install / Link Mode
# ==============================================================================
say "Installing Waybar taskbar to $target (mode: $LIB_MODE)..."
run mkdir -p -- "$target"
run mkdir -p -- "$bin_dir"

install_file "$REPO/config.jsonc" "$target/config.jsonc"
install_file "$REPO/style.css" "$target/style.css"

# Waybar reads either "config" or "config.jsonc"; point the former at the
# latter so both names work. This one is a relative link on purpose, so it
# survives the directory being moved, which is why it does not go through
# install_file.
if [ -e "$target/config" ] || [ -L "$target/config" ]; then
    if points_into_repo "$target/config" || [ -L "$target/config" ]; then
        run rm -f -- "$target/config"
    fi
fi
if [ ! -e "$target/config" ] && [ ! -L "$target/config" ]; then
    say "  linking $target/config -> config.jsonc"
    run ln -s -- config.jsonc "$target/config"
fi

# Install settuings-launch script
launcher_src="$SCRIPTS_SRC/settuings-launch.sh"
if [ -f "$launcher_src" ]; then
    install_file "$launcher_src" "$bin_dir/settuings-launch"
    run chmod +x "$bin_dir/settuings-launch"
fi

# Install hardware cpu-sensors script. The installed name in $bin_dir stays
# waybar-cpu-sensors across the .sh -> .py rename, so an existing bar that
# calls it keeps working.
cpu_sensor_src="$SCRIPTS_SRC/cpu-sensors.py"
if [ -f "$cpu_sensor_src" ]; then
    run mkdir -p -- "$target/scripts"
    install_file "$cpu_sensor_src" "$target/scripts/cpu-sensors.py"
    run chmod +x "$target/scripts/cpu-sensors.py"
    install_file "$cpu_sensor_src" "$bin_dir/waybar-cpu-sensors"
    run chmod +x "$bin_dir/waybar-cpu-sensors"
fi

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
