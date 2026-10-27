#!/usr/bin/env bash
# ==============================================================================
# rsynctui -- installer for the Textual TUI frontend for rsync
# ==============================================================================

set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"

REPO_ROOT="$SCRIPT_DIR"
while [ "$REPO_ROOT" != / ] && [ ! -f "$REPO_ROOT/lib/common.sh" ]; do
    REPO_ROOT="$(dirname -- "$REPO_ROOT")"
done
if [ ! -f "$REPO_ROOT/lib/common.sh" ]; then
    printf 'error: cannot find lib/common.sh above %s\n' "$SCRIPT_DIR" >&2
    exit 1
fi
# shellcheck source-path=SCRIPTDIR/../..
# shellcheck source=lib/common.sh
. "$REPO_ROOT/lib/common.sh"

lib_set_owner_root "$REPO_ROOT"

BOLD="\033[1m"
GREEN="\033[0;32m"
YELLOW="\033[0;33m"
BLUE="\033[0;34m"
CYAN="\033[0;36m"
RED="\033[0;31m"
DIM="\033[2m"
RESET="\033[0m"

log_info()    { printf '%bℹ%b  %s\n' "$BLUE"   "$RESET" "$*"; }
log_success() { printf '%b✓%b  %s\n' "$GREEN"  "$RESET" "$*"; }
log_warn()    { printf '%b⚠%b  %s\n' "$YELLOW" "$RESET" "$*" >&2; }
log_error()   { printf '%b✗%b  %s\n' "$RED"    "$RESET" "$*" >&2; }

emph() { printf '%b%s%b' "$BOLD" "$1" "$RESET"; }

write_file() {
    local dest="$1" marker="${2-}"
    if [ "$LIB_DRY" -eq 1 ]; then
        cat >/dev/null
        echo "  would: write ${dest}"
        return 0
    fi
    [ -z "$marker" ] || lib_backup_generated "$dest" "$marker"
    cat > "$dest"
}

expand_path() {
    local path="$1" rest
    if [ "$path" = '~' ]; then
        printf '%s' "$HOME"
        return 0
    fi
    rest="${path#'~'/}"
    if [ "$rest" != "$path" ]; then
        printf '%s/%s' "$HOME" "$rest"
        return 0
    fi
    printf '%s' "$path"
}

detect_terminal() {
    local kitty_bin=""
    if [ -x "${HOME}/.local/kitty.app/bin/kitty" ]; then
        kitty_bin="${HOME}/.local/kitty.app/bin/kitty"
    elif command -v kitty >/dev/null 2>&1; then
        kitty_bin="$(command -v kitty)"
    fi
    if [ -n "$kitty_bin" ]; then
        echo "${kitty_bin} --class=rsynctui -T \"rsynctui\""
    elif command -v foot >/dev/null 2>&1; then
        echo 'foot --app-id=rsynctui -T "rsynctui" -e'
    elif command -v ghostty >/dev/null 2>&1; then
        echo 'ghostty --class=rsynctui -e'
    elif command -v alacritty >/dev/null 2>&1; then
        echo 'alacritty --class rsynctui,rsynctui -T "rsynctui" -e'
    elif command -v wezterm >/dev/null 2>&1; then
        echo 'wezterm start --class rsynctui --'
    elif command -v gnome-terminal >/dev/null 2>&1; then
        echo 'gnome-terminal --'
    elif command -v konsole >/dev/null 2>&1; then
        echo 'konsole -e'
    elif command -v xfce4-terminal >/dev/null 2>&1; then
        echo 'xfce4-terminal -T "rsynctui" -x'
    else
        echo 'xterm -T "rsynctui" -e'
    fi
}

print_banner() {
    printf '%b\n  ⇄ rsynctui installer\n  Space-conservative Textual TUI for rsync\n%b\n' \
        "${BOLD}${CYAN}" "${RESET}"
}

usage() {
    cat << 'USAGE'
Usage: ./install.sh [OPTIONS]

Install rsynctui into its own virtualenv and put a launcher on PATH.

Options:
  --bin-dir <PATH>        Where the `rsynctui` launcher goes (default: ~/.local/bin)
  --app-dir <PATH>        Where the virtualenv lives (default: ~/.local/share/rsynctui)
  --desktop-dir <PATH>    Where `rsynctui.desktop` goes (default: ~/.local/share/applications)
  --terminal <CMD>        Terminal prefix for the desktop entry
  --no-desktop            Skip the .desktop file
  -y, --yes               Accept every default without prompting
  -n, --dry-run           Print what would happen and touch nothing (implies -y)
                          Every option above also accepts --opt=VALUE
  --uninstall             Remove what this installer placed
  --status                Report whether each destination is installed
  --payload               List what this package would place
  -h, --help              Show this help message
USAGE
}

if [ "${EUID}" -eq 0 ]; then
    DEFAULT_BIN_DIR="/usr/local/bin"
    DEFAULT_APP_DIR="/opt/rsynctui"
    DEFAULT_DESKTOP_DIR="/usr/share/applications"
else
    DEFAULT_BIN_DIR="${HOME}/.local/bin"
    DEFAULT_APP_DIR="${HOME}/.local/share/rsynctui"
    DEFAULT_DESKTOP_DIR="${HOME}/.local/share/applications"
fi

DEFAULT_TERM_EXEC="$(detect_terminal)"

BIN_DIR=""
APP_DIR=""
DESKTOP_DIR=""
TERM_EXEC=""
INSTALL_DESKTOP="true"
NON_INTERACTIVE="false"

if [ ! -t 0 ]; then
    NON_INTERACTIVE="true"
fi

lib_parse_common_args "$@"
set -- "${LIB_ARGS_REST[@]}"

if [ "$LIB_MODE_GIVEN" -eq 1 ]; then
    log_error "--copy and --link mean nothing here: rsynctui builds a virtualenv"
    log_error "and generates its launcher, so there is nothing to symlink."
    exit 1
fi

if [ "$LIB_DRY" -eq 1 ] || [ "$LIB_STATUS" -eq 1 ] || [ "$LIB_PAYLOAD" -eq 1 ]; then
    NON_INTERACTIVE="true"
fi

while [[ $# -gt 0 ]]; do
    case "$1" in
        --bin-dir)
            [ -n "${2-}" ] || die "--bin-dir needs a directory"
            BIN_DIR="$(expand_path "$2")"
            shift 2
            ;;
        --bin-dir=*)
            BIN_DIR="$(expand_path "${1#*=}")"
            shift
            ;;
        --app-dir)
            [ -n "${2-}" ] || die "--app-dir needs a directory"
            APP_DIR="$(expand_path "$2")"
            shift 2
            ;;
        --app-dir=*)
            APP_DIR="$(expand_path "${1#*=}")"
            shift
            ;;
        --desktop-dir)
            [ -n "${2-}" ] || die "--desktop-dir needs a directory"
            DESKTOP_DIR="$(expand_path "$2")"
            shift 2
            ;;
        --desktop-dir=*)
            DESKTOP_DIR="$(expand_path "${1#*=}")"
            shift
            ;;
        --terminal)
            [ -n "${2-}" ] || die "--terminal needs a command"
            TERM_EXEC="$2"
            shift 2
            ;;
        --terminal=*)
            TERM_EXEC="${1#*=}"
            shift
            ;;
        --no-desktop)
            INSTALL_DESKTOP="false"
            shift
            ;;
        -y|--yes)
            NON_INTERACTIVE="true"
            shift
            ;;
        -h|--help)
            usage
            exit 0
            ;;
        *)
            log_error "Unknown argument: $1"
            usage
            exit 1
            ;;
    esac
done

prompt_value() {
    local prompt_text="$1" default_val="$2" user_val=""
    if [ "${NON_INTERACTIVE}" = "true" ]; then
        printf '%s' "$default_val"
        return
    fi
    printf '%b?%b  %b%s%b [%b%s%b]: ' \
        "$CYAN" "$RESET" "$BOLD" "$prompt_text" "$RESET" "$DIM" "$default_val" "$RESET" >&2
    read -r user_val || true
    [ -n "$user_val" ] || user_val="$default_val"
    expand_path "$user_val"
}

prompt_confirm() {
    local prompt_text="$1" default_val="$2" user_val="" hint="[Y/n]"
    if [ "${NON_INTERACTIVE}" = "true" ]; then
        printf '%s' "$default_val"
        return
    fi
    [ "$default_val" = "n" ] && hint="[y/N]"
    printf '%b?%b  %b%s%b %s: ' \
        "$CYAN" "$RESET" "$BOLD" "$prompt_text" "$RESET" "$hint" >&2
    read -r user_val || true
    user_val="$(printf '%s' "$user_val" | tr '[:upper:]' '[:lower:]')"
    [ -n "$user_val" ] || user_val="$default_val"
    if [[ "$user_val" =~ ^(y|yes)$ ]]; then
        printf 'y'
    else
        printf 'n'
    fi
}

LAUNCHER_MARKER="# rsynctui launcher, generated by install.sh"
DESKTOP_MARKER="Name=Rsync TUI (rsynctui)"
HELPER_MARKER="Uninstalling rsynctui..."

build_payload() {
    PAYLOAD=(
        "gen|$LAUNCHER_MARKER|${BIN_DIR}/rsynctui"
        "tree|pyvenv.cfg|${APP_DIR}/venv"
        "gen|$HELPER_MARKER|${APP_DIR}/uninstall.sh"
        "app||${APP_DIR}/crash.log"
    )
    local xdg_crash="${XDG_DATA_HOME:-$HOME/.local/share}/rsynctui/crash.log"
    if [ "$xdg_crash" != "${APP_DIR}/crash.log" ]; then
        PAYLOAD+=("app||$xdg_crash")
    fi
    if [ "${INSTALL_DESKTOP}" = "true" ] || [ "$LIB_UNINSTALL" -eq 1 ]; then
        [ -z "$DESKTOP_DIR" ] || PAYLOAD+=("gen|$DESKTOP_MARKER|${DESKTOP_DIR}/rsynctui.desktop")
    fi
}

if [ "$LIB_STATUS" -eq 1 ] || [ "$LIB_PAYLOAD" -eq 1 ]; then
    [ -n "$BIN_DIR" ]     || BIN_DIR="$DEFAULT_BIN_DIR"
    [ -n "$APP_DIR" ]     || APP_DIR="$DEFAULT_APP_DIR"
    [ -n "$DESKTOP_DIR" ] || DESKTOP_DIR="$DEFAULT_DESKTOP_DIR"
    build_payload
    lib_payload_modes ahrymx.rsynctui
fi

if [ "$LIB_UNINSTALL" -eq 1 ]; then
    print_banner
    printf '%bUninstall rsynctui%b\n\n' "$BOLD" "$RESET"
    [ -z "$BIN_DIR" ]     && BIN_DIR="$(prompt_value "Launcher directory" "$DEFAULT_BIN_DIR")"
    [ -z "$APP_DIR" ]     && APP_DIR="$(prompt_value "Application directory" "$DEFAULT_APP_DIR")"
    [ -z "$DESKTOP_DIR" ] && DESKTOP_DIR="$(prompt_value "Desktop entry directory" "$DEFAULT_DESKTOP_DIR")"

    CONFIRM="$(prompt_confirm "Remove rsynctui?" "y")"
    if [ "$CONFIRM" != "y" ]; then
        log_warn "Uninstall canceled."
        exit 0
    fi

    echo ""
    build_payload
    lib_payload_remove

    if [ -d "${APP_DIR}" ]; then
        if [ "$LIB_DRY" -eq 1 ]; then
            echo "  would: remove ${APP_DIR} if nothing else is left in it"
        elif rmdir -- "${APP_DIR}" 2>/dev/null; then
            log_success "Removed application directory: ${APP_DIR}"
        else
            log_warn "Kept ${APP_DIR} (not empty; it holds files this installer did not create)"
            lib_kept
        fi
    fi

    if [ "$LIB_DRY" -eq 0 ] && command -v update-desktop-database >/dev/null 2>&1; then
        update-desktop-database "${DESKTOP_DIR}" 2>/dev/null || true
    fi

    echo ""
    lib_report_removal
    exit 0
fi

print_banner

if [ "${NON_INTERACTIVE}" != "true" ]; then
    printf 'Configure target paths. Press %bEnter%b to accept a default.\n\n' "$BOLD" "$RESET"
fi

[ -z "$BIN_DIR" ] && BIN_DIR="$(prompt_value "Install the launcher into" "$DEFAULT_BIN_DIR")"
[ -z "$APP_DIR" ] && APP_DIR="$(prompt_value "Install the virtualenv and app data into" "$DEFAULT_APP_DIR")"

if [ "${INSTALL_DESKTOP}" = "true" ]; then
    WANT_DESKTOP="$(prompt_confirm "Install a desktop menu entry?" "y")"
    if [ "$WANT_DESKTOP" = "y" ]; then
        [ -z "$DESKTOP_DIR" ] && DESKTOP_DIR="$(prompt_value "Desktop entry directory" "$DEFAULT_DESKTOP_DIR")"
        [ -z "$TERM_EXEC" ] && TERM_EXEC="$(prompt_value "Terminal command prefix" "$DEFAULT_TERM_EXEC")"
        TERM_EXEC="$(expand_path "$TERM_EXEC")"
    else
        INSTALL_DESKTOP="false"
    fi
fi
[ -n "$TERM_EXEC" ] || TERM_EXEC="$DEFAULT_TERM_EXEC"

echo ""
printf '%bInstallation summary:%b\n' "$BOLD" "$RESET"
summary_row() { printf '  %b•%b %-22s %b%s%b\n' "$DIM" "$RESET" "$1" "$CYAN" "$2" "$RESET"; }
summary_row "Launcher:" "${BIN_DIR}/rsynctui"
summary_row "Virtualenv & data:" "${APP_DIR}"
if [ "${INSTALL_DESKTOP}" = "true" ]; then
    summary_row "Desktop entry:" "${DESKTOP_DIR}/rsynctui.desktop"
    summary_row "Terminal command:" "${TERM_EXEC}"
else
    printf '  %b•%b %-22s %b(disabled)%b\n' "$DIM" "$RESET" "Desktop entry:" "$DIM" "$RESET"
fi
echo ""

PROCEED="$(prompt_confirm "Proceed?" "y")"
if [ "$PROCEED" != "y" ]; then
    log_warn "Installation canceled."
    exit 0
fi
echo ""

build_payload

log_info "Creating directories..."
run mkdir -p "${BIN_DIR}"
run mkdir -p "${APP_DIR}"
if [ "${INSTALL_DESKTOP}" = "true" ]; then
    run mkdir -p "${DESKTOP_DIR}"
fi

VENV_PATH="${APP_DIR}/venv"

if [ "$LIB_DRY" -eq 1 ]; then
    echo "  would: remove stale build tree ${SCRIPT_DIR}/build"
else
    rm -rf -- "${SCRIPT_DIR}/build" "${SCRIPT_DIR}"/*.egg-info
fi

if [ "$LIB_DRY" -eq 1 ]; then
    if command -v uv >/dev/null 2>&1; then
        echo "  would: create virtual environment with uv at ${VENV_PATH}"
        echo "  would: uv pip install rsynctui from ${SCRIPT_DIR}"
    else
        echo "  would: create virtual environment with python3 -m venv at ${VENV_PATH}"
        echo "  would: pip install rsynctui from ${SCRIPT_DIR}"
    fi
elif command -v uv >/dev/null 2>&1; then
    log_info "Creating virtual environment using uv at ${VENV_PATH}..."
    uv venv --allow-existing "${VENV_PATH}"
    log_info "Installing rsynctui and its dependencies..."
    uv pip install --no-cache --python "${VENV_PATH}/bin/python" \
        --reinstall-package rsynctui "${SCRIPT_DIR}"
else
    log_info "Creating virtual environment using python3 -m venv at ${VENV_PATH}..."
    VENV_OUT=$(python3 -m venv "${VENV_PATH}" 2>&1) || VENV_ERR=$?

    if [ -n "${VENV_ERR:-}" ] || [ ! -f "${VENV_PATH}/bin/pip" ]; then
        rm -rf "${VENV_PATH}"
        log_error "Virtual environment creation failed."
        if grep -q "ensurepip" <<< "${VENV_OUT}"; then
            log_warn "python3-venv is missing ensurepip on Debian/Ubuntu."
            log_info "Install it with: sudo apt install python3-venv"
        else
            echo "${VENV_OUT}"
        fi
        exit 1
    fi

    log_info "Upgrading pip and installing rsynctui..."
    "${VENV_PATH}/bin/pip" install -q --upgrade pip
    "${VENV_PATH}/bin/pip" install --no-cache-dir -q --force-reinstall --no-deps "${SCRIPT_DIR}"
    "${VENV_PATH}/bin/pip" install --no-cache-dir -q "${SCRIPT_DIR}"
fi

LAUNCHER_PATH="${BIN_DIR}/rsynctui"
log_info "Creating launcher at ${LAUNCHER_PATH}..."

write_file "${LAUNCHER_PATH}" "${LAUNCHER_MARKER}" << LAUNCHER_EOF
#!/usr/bin/env bash
${LAUNCHER_MARKER}
if [ ! -x "${VENV_PATH}/bin/rsynctui" ]; then
    echo "rsynctui: ${VENV_PATH} is missing or incomplete; reinstall rsynctui." >&2
    exit 1
fi
exec "${VENV_PATH}/bin/rsynctui" "\$@"
LAUNCHER_EOF

run chmod +x "${LAUNCHER_PATH}"
[ "$LIB_DRY" -eq 1 ] || log_success "Launcher created: ${LAUNCHER_PATH}"

if [ "${INSTALL_DESKTOP}" = "true" ]; then
    DESKTOP_PATH="${DESKTOP_DIR}/rsynctui.desktop"
    log_info "Creating desktop entry at ${DESKTOP_PATH}..."

    write_file "${DESKTOP_PATH}" "${DESKTOP_MARKER}" << DESKTOP_EOF
[Desktop Entry]
${DESKTOP_MARKER}
GenericName=Rsync Synchronization Manager
Comment=Space-conservative Textual TUI frontend for rsync profiles, diffs, monitoring and connection diagnostics
Exec=${TERM_EXEC} ${LAUNCHER_PATH}
Icon=folder-sync
Terminal=false
Type=Application
Categories=System;Utility;FileTools;
StartupNotify=true
DESKTOP_EOF

    if [ "$LIB_DRY" -eq 0 ]; then
        chmod +x "${DESKTOP_PATH}" 2>/dev/null || true
        if command -v update-desktop-database >/dev/null 2>&1; then
            update-desktop-database "${DESKTOP_DIR}" 2>/dev/null || true
        fi
        log_success "Desktop entry created: ${DESKTOP_PATH}"
    fi
fi

UNINSTALL_HELPER="${APP_DIR}/uninstall.sh"

if [ -n "${DESKTOP_DIR}" ]; then
    DESKTOP_LINES="remove_generated \"${DESKTOP_DIR}/rsynctui.desktop\" \"${DESKTOP_MARKER}\" \"desktop entry\""
    DESKTOP_DB_LINES="if command -v update-desktop-database >/dev/null 2>&1; then
    update-desktop-database \"${DESKTOP_DIR}\" 2>/dev/null || true
fi
"
else
    DESKTOP_LINES=""
    DESKTOP_DB_LINES=""
fi

write_file "${UNINSTALL_HELPER}" "${HELPER_MARKER}" << UNINSTALL_EOF
#!/usr/bin/env bash
# rsynctui uninstall helper, generated by install.sh
set -u
echo "${HELPER_MARKER}"

remove_generated() {
    local path="\$1" marker="\$2" what="\$3"
    if [ ! -e "\$path" ] && [ ! -L "\$path" ]; then
        return 0
    fi
    if [ -f "\$path" ] && [ ! -L "\$path" ] && grep -qF -- "\$marker" "\$path" 2>/dev/null; then
        rm -f -- "\$path"
        echo "  removed \$what: \$path"
    else
        echo "  kept \$what: \$path (not created by this installer)"
    fi
}

remove_generated "${LAUNCHER_PATH}" "${LAUNCHER_MARKER}" "launcher"
${DESKTOP_LINES}

if [ -f "${APP_DIR}/venv/pyvenv.cfg" ]; then
    rm -rf -- "${APP_DIR}/venv"
    echo "  removed virtual environment: ${APP_DIR}/venv"
elif [ -e "${APP_DIR}/venv" ]; then
    echo "  kept ${APP_DIR}/venv (no pyvenv.cfg; not a venv this installer built)"
fi

[ -f "${APP_DIR}/crash.log" ] && rm -f -- "${APP_DIR}/crash.log"
XDG_CRASH_LOG="\${XDG_DATA_HOME:-\$HOME/.local/share}/rsynctui/crash.log"
if [ "\$XDG_CRASH_LOG" != "${APP_DIR}/crash.log" ] && [ -f "\$XDG_CRASH_LOG" ]; then
    rm -f -- "\$XDG_CRASH_LOG"
    echo "  removed crash log: \$XDG_CRASH_LOG"
fi

${DESKTOP_DB_LINES}
rm -f -- "${UNINSTALL_HELPER}"
if rmdir -- "${APP_DIR}" 2>/dev/null; then
    echo "  removed application directory: ${APP_DIR}"
else
    echo "  kept ${APP_DIR} (not empty; it holds files this installer did not create)"
fi

echo "rsynctui uninstalled."
UNINSTALL_EOF
run chmod +x "${UNINSTALL_HELPER}"

echo ""
if [ "$LIB_DRY" -eq 1 ]; then
    log_success "Dry run complete -- nothing was written."
else
    log_success "rsynctui installed."
fi
echo ""

if [ "$LIB_DRY" -eq 0 ] && "${LAUNCHER_PATH}" --version >/dev/null 2>&1; then
    log_success "Verified: ${LAUNCHER_PATH} runs."
fi

if [ "$LIB_DRY" -eq 0 ] && ! command -v rsync >/dev/null 2>&1; then
    log_warn "rsync is not installed, so rsynctui cannot run transfers yet."
    log_info "Install it with: sudo apt install rsync"
fi

case ":${PATH}:" in
    *:"${BIN_DIR}":*)
        log_info "Run '$(emph rsynctui)' from any terminal."
        ;;
    *)
        log_warn "Note: $(emph "$BIN_DIR") is not in your current PATH."
        printf '  Add it to your shell configuration (e.g. %b~/.bashrc%b):\n' "$CYAN" "$RESET"
        # shellcheck disable=SC2016
        printf '    %bexport PATH="%s:$PATH"%b\n' "$BOLD" "${BIN_DIR}" "$RESET"
        echo ""
        log_info "Or run it directly: $(emph "$LAUNCHER_PATH")"
        ;;
esac

echo ""
printf '%bTo uninstall:%b %b%s%b or %b./install.sh --uninstall%b\n' \
    "$DIM" "$RESET" "$CYAN" "${UNINSTALL_HELPER}" "$RESET" "$CYAN" "$RESET"
echo ""
