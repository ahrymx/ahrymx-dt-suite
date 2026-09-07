#!/usr/bin/env bash
# ==============================================================================
# settuings-launch: Smart launcher for SettUings from Waybar shortcuts
# Automatically detects available terminal emulator and launches SettUings
# ==============================================================================

set -euo pipefail

# Find settuings binary
find_settuings() {
    if command -v settuings >/dev/null 2>&1; then
        echo "settuings"
        return
    fi
    if [ -x "${HOME}/.local/bin/settuings" ]; then
        echo "${HOME}/.local/bin/settuings"
        return
    fi
    if [ -x "${HOME}/.local/share/settuings/venv/bin/settuings" ]; then
        echo "${HOME}/.local/share/settuings/venv/bin/settuings"
        return
    fi
    # Fallback to python module in current workspace if available
    local ws_pkg="/workspace/linux_configs_n_scripts/packages/settuings"
    if [ -d "$ws_pkg" ]; then
        echo "python3 -m settuings.cli"
        return
    fi
    echo "settuings"
}

# Detect terminal emulator command
detect_term_cmd() {
    local settuings_exec="$1"
    shift
    local args=("$@")

    # Read configured terminal preference if settuings settings.json exists
    local conf_term=""
    local conf_file="${HOME}/.config/settuings/settings.json"
    if [ -f "$conf_file" ] && command -v jq >/dev/null 2>&1; then
        conf_term="$(jq -r '.terminal_runner // empty' "$conf_file" 2>/dev/null || true)"
    fi

    # 1. Kitty
    if [ "$conf_term" = "kitty" ] || [ -z "$conf_term" -o "$conf_term" = "auto" ]; then
        local kitty_bin=""
        if [ -x "${HOME}/.local/kitty.app/bin/kitty" ]; then
            kitty_bin="${HOME}/.local/kitty.app/bin/kitty"
        elif [ -x "${HOME}/.local/bin/kitty" ]; then
            kitty_bin="${HOME}/.local/bin/kitty"
        elif command -v kitty >/dev/null 2>&1; then
            kitty_bin="$(command -v kitty)"
        fi
        if [ -n "$kitty_bin" ]; then
            exec "$kitty_bin" --class=settuings -T "settuings" $settuings_exec "${args[@]}"
        fi
    fi

    # 2. Foot
    if [ "$conf_term" = "foot" ] || ([ "$conf_term" = "auto" -o -z "$conf_term" ] && command -v foot >/dev/null 2>&1); then
        if command -v foot >/dev/null 2>&1; then
            exec foot --app-id=settuings -T "settuings" -e $settuings_exec "${args[@]}"
        fi
    fi

    # 3. Ghostty
    if [ "$conf_term" = "ghostty" ] || ([ "$conf_term" = "auto" -o -z "$conf_term" ] && command -v ghostty >/dev/null 2>&1); then
        if command -v ghostty >/dev/null 2>&1; then
            exec ghostty --class=settuings -e $settuings_exec "${args[@]}"
        fi
    fi

    # 4. Alacritty
    if [ "$conf_term" = "alacritty" ] || ([ "$conf_term" = "auto" -o -z "$conf_term" ] && command -v alacritty >/dev/null 2>&1); then
        if command -v alacritty >/dev/null 2>&1; then
            exec alacritty --class settuings,settuings -T "settuings" -e $settuings_exec "${args[@]}"
        fi
    fi

    # 5. WezTerm
    if command -v wezterm >/dev/null 2>&1; then
        exec wezterm start --class settuings -- $settuings_exec "${args[@]}"
    fi

    # 6. Generic Wayland / X11 terminal fallbacks
    if command -v gnome-terminal >/dev/null 2>&1; then
        exec gnome-terminal -- $settuings_exec "${args[@]}"
    elif command -v xterm >/dev/null 2>&1; then
        exec xterm -T "settuings" -e $settuings_exec "${args[@]}"
    elif command -v x-terminal-emulator >/dev/null 2>&1; then
        exec x-terminal-emulator -e $settuings_exec "${args[@]}"
    else
        echo "Error: No supported terminal emulator found to launch SettUings." >&2
        exit 1
    fi
}

SETTUINGS_EXEC="$(find_settuings)"
detect_term_cmd "$SETTUINGS_EXEC" "$@"
