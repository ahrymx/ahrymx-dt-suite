#!/usr/bin/env bash
# ==============================================================================
# settuings-launch: Smart launcher for SettUings from Waybar shortcuts
# Automatically detects available terminal emulator and launches SettUings
#
# SETTUINGS_BIN overrides how settuings is invoked. It is word-split on
# purpose, so a module form works:
#
#   SETTUINGS_BIN="python3 -m settuings.cli" settuings-launch
#
# in which case PYTHONPATH must already point at the package.
# ==============================================================================

set -euo pipefail

# How to run settuings, as an array: the command may be several words, and an
# array is the only way to carry that without relying on word-splitting at
# every call site.
SETTUINGS_EXEC=()

find_settuings() {
    if [ -n "${SETTUINGS_BIN:-}" ]; then
        # Deliberate split: SETTUINGS_BIN may be "python3 -m settuings.cli".
        read -r -a SETTUINGS_EXEC <<<"$SETTUINGS_BIN"
        return
    fi
    if command -v settuings >/dev/null 2>&1; then
        SETTUINGS_EXEC=(settuings)
        return
    fi
    if [ -x "${HOME}/.local/bin/settuings" ]; then
        SETTUINGS_EXEC=("${HOME}/.local/bin/settuings")
        return
    fi
    if [ -x "${HOME}/.local/share/settuings/venv/bin/settuings" ]; then
        SETTUINGS_EXEC=("${HOME}/.local/share/settuings/venv/bin/settuings")
        return
    fi
    # Nothing installed. Use the bare name so the terminal opens and reports
    # "command not found", which is actionable, rather than this script dying
    # with no window ever appearing.
    SETTUINGS_EXEC=(settuings)
}

# The terminal the user pinned in settuings' own settings; empty means auto.
conf_term=""
read_configured_term() {
    local conf_file="${HOME}/.config/settuings/settings.json"
    [ -f "$conf_file" ] || return 0
    command -v jq >/dev/null 2>&1 || return 0
    conf_term="$(jq -r '.terminal_runner // empty' "$conf_file" 2>/dev/null || true)"
}

# True when no terminal is pinned, so auto-detection applies.
term_is_auto() {
    [ -z "$conf_term" ] || [ "$conf_term" = "auto" ]
}

# Detect terminal emulator command
detect_term_cmd() {
    local args=("$@")

    # 1. Kitty
    if [ "$conf_term" = "kitty" ] || term_is_auto; then
        local kitty_bin=""
        if [ -x "${HOME}/.local/kitty.app/bin/kitty" ]; then
            kitty_bin="${HOME}/.local/kitty.app/bin/kitty"
        elif [ -x "${HOME}/.local/bin/kitty" ]; then
            kitty_bin="${HOME}/.local/bin/kitty"
        elif command -v kitty >/dev/null 2>&1; then
            kitty_bin="$(command -v kitty)"
        fi
        if [ -n "$kitty_bin" ]; then
            exec "$kitty_bin" --class=settuings -T "settuings" "${SETTUINGS_EXEC[@]}" "${args[@]}"
        fi
    fi

    # 2. Foot
    if [ "$conf_term" = "foot" ] || { term_is_auto && command -v foot >/dev/null 2>&1; }; then
        if command -v foot >/dev/null 2>&1; then
            exec foot --app-id=settuings -T "settuings" -e "${SETTUINGS_EXEC[@]}" "${args[@]}"
        fi
    fi

    # 3. Ghostty
    if [ "$conf_term" = "ghostty" ] || { term_is_auto && command -v ghostty >/dev/null 2>&1; }; then
        if command -v ghostty >/dev/null 2>&1; then
            exec ghostty --class=settuings -e "${SETTUINGS_EXEC[@]}" "${args[@]}"
        fi
    fi

    # 4. Alacritty
    if [ "$conf_term" = "alacritty" ] || { term_is_auto && command -v alacritty >/dev/null 2>&1; }; then
        if command -v alacritty >/dev/null 2>&1; then
            exec alacritty --class settuings,settuings -T "settuings" -e "${SETTUINGS_EXEC[@]}" "${args[@]}"
        fi
    fi

    # 5. WezTerm
    if command -v wezterm >/dev/null 2>&1; then
        exec wezterm start --class settuings -- "${SETTUINGS_EXEC[@]}" "${args[@]}"
    fi

    # 6. Generic Wayland / X11 terminal fallbacks
    if command -v gnome-terminal >/dev/null 2>&1; then
        exec gnome-terminal -- "${SETTUINGS_EXEC[@]}" "${args[@]}"
    elif command -v xterm >/dev/null 2>&1; then
        exec xterm -T "settuings" -e "${SETTUINGS_EXEC[@]}" "${args[@]}"
    elif command -v x-terminal-emulator >/dev/null 2>&1; then
        exec x-terminal-emulator -e "${SETTUINGS_EXEC[@]}" "${args[@]}"
    else
        echo "Error: No supported terminal emulator found to launch SettUings." >&2
        exit 1
    fi
}

find_settuings
read_configured_term
detect_term_cmd "$@"
