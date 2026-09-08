#!/usr/bin/env bash
# ==============================================================================
# Waybar Taskbar Installer
#
# Installs or links the Waybar taskbar configuration into ~/.config/waybar
# and installs the settuings-launch helper script into ~/.local/bin
#
# Usage:
#   ./install.sh              symlink configs into ~/.config/waybar
#   ./install.sh --copy       copy instead of symlinking
#   ./install.sh --dry-run    preview actions without modifying anything
#   ./install.sh --uninstall  remove links/files created by this script
#   ./install.sh --target DIR install into custom directory
# ==============================================================================

set -euo pipefail

REPO="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)"
SCRIPTS_SRC="$REPO/scripts"

mode=copy
dry=0
uninstall=0
target=""
bin_dir="${HOME}/.local/bin"

say()  { printf '%s\n' "$*"; }
warn() { printf 'warning: %s\n' "$*" >&2; }
die()  { printf 'error: %s\n' "$*" >&2; exit 1; }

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
        --copy)       mode=copy ;;
        --link)       mode="link" ;;
        --uninstall)  uninstall=1 ;;
        -n|--dry-run) dry=1 ;;
        --target)     target="${2-}"; [ -n "$target" ] || die "--target needs a directory"; shift ;;
        --target=*)   target="${1#*=}" ;;
        --bin-dir)    bin_dir="${2-}"; [ -n "$bin_dir" ] || die "--bin-dir needs a directory"; shift ;;
        --bin-dir=*)  bin_dir="${1#*=}" ;;
        -h|--help)    usage; exit 0 ;;
        *)            printf 'unknown option: %s\n\n' "$1" >&2; usage >&2; exit 2 ;;
    esac
    shift
done

if [ -z "$target" ]; then
    target="${XDG_CONFIG_HOME:-$HOME/.config}/waybar"
fi

stamp="$(date +%Y%m%d-%H%M%S)"

# ==============================================================================
# Uninstall Mode
# ==============================================================================
if [ "$uninstall" -eq 1 ]; then
    say "Uninstalling Waybar taskbar configs linked from $REPO..."
    removed=0
    kept=0

    for file in "config.jsonc" "config" "style.css" "scripts/cpu-sensors.sh"; do
        dest="$target/$file"
        if [ -e "$dest" ] || [ -L "$dest" ]; then
            if points_into_repo "$dest"; then
                run rm -f "$dest"
                say "  removed $dest"
                removed=$((removed + 1))
            else
                say "  kept $dest (not linked to this repo)"
                kept=$((kept + 1))
            fi
        fi
    done

    for bin_file in "settuings-launch" "waybar-cpu-sensors" "wf-record-yad"; do
        launcher="$bin_dir/$bin_file"
        if [ -e "$launcher" ] || [ -L "$launcher" ]; then
            if points_into_repo "$launcher"; then
                run rm -f "$launcher"
                say "  removed $launcher"
                removed=$((removed + 1))
            else
                say "  kept $launcher (not linked to this repo)"
                kept=$((kept + 1))
            fi
        fi
    done

    say "Uninstall finished: $removed removed, $kept kept."
    exit 0
fi

# ==============================================================================
# Install / Link Mode
# ==============================================================================
say "Installing Waybar taskbar to $target (mode: $mode)..."
run mkdir -p "$target"
run mkdir -p "$bin_dir"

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

install_file "$REPO/config.jsonc" "$target/config.jsonc"
install_file "$REPO/style.css" "$target/style.css"

# Ensure $target/config points to config.jsonc
if [ -e "$target/config" ] || [ -L "$target/config" ]; then
    if points_into_repo "$target/config" || [ -L "$target/config" ]; then
        run rm -f "$target/config"
    fi
fi
if [ ! -e "$target/config" ] && [ ! -L "$target/config" ]; then
    say "  linking $target/config -> config.jsonc"
    run ln -s config.jsonc "$target/config"
fi

# Install settuings-launch script
launcher_src="$SCRIPTS_SRC/settuings-launch.sh"
if [ -f "$launcher_src" ]; then
    install_file "$launcher_src" "$bin_dir/settuings-launch"
    run chmod +x "$bin_dir/settuings-launch"
fi

# Install hardware cpu-sensors script
cpu_sensor_src="$SCRIPTS_SRC/cpu-sensors.sh"
if [ -f "$cpu_sensor_src" ]; then
    run mkdir -p "$target/scripts"
    install_file "$cpu_sensor_src" "$target/scripts/cpu-sensors.sh"
    run chmod +x "$target/scripts/cpu-sensors.sh"
    install_file "$cpu_sensor_src" "$bin_dir/waybar-cpu-sensors"
    run chmod +x "$bin_dir/waybar-cpu-sensors"
fi

# Install wf-record-yad launcher if package is present in repo
wf_record_src="$REPO/../wf-record-yad/wf-record-yad"
if [ -f "$wf_record_src" ]; then
    install_file "$wf_record_src" "$bin_dir/wf-record-yad"
    run chmod +x "$bin_dir/wf-record-yad"
fi

say "Waybar taskbar installation complete!"
if [ "$dry" -eq 0 ]; then
    if command -v pkill >/dev/null 2>&1 && pgrep -x waybar >/dev/null 2>&1; then
        say "Reloading running Waybar instance (SIGUSR2)..."
        pkill -SIGUSR2 waybar 2>/dev/null || true
    else
        say "To reload running Waybar: pkill -SIGUSR2 waybar"
    fi
else
    say "To reload running Waybar: pkill -SIGUSR2 waybar"
fi
