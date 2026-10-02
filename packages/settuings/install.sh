#!/usr/bin/env bash
# ==============================================================================
# SettUings - Interactive Linux System Settings Installer
# ==============================================================================

set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"

# Color definitions
BOLD="\033[1m"
GREEN="\033[0;32m"
YELLOW="\033[0;33m"
BLUE="\033[0;34m"
CYAN="\033[0;36m"
RED="\033[0;31m"
DIM="\033[2m"
RESET="\033[0m"

log_info()    { echo -e "${BLUE}ℹ${RESET}  $*"; }
log_success() { echo -e "${GREEN}✓${RESET}  $*"; }
log_warn()    { echo -e "${YELLOW}⚠${RESET}  $*"; }
log_error()   { echo -e "${RED}✗${RESET}  $*"; }

# Detect default terminal emulator for desktop entry
detect_terminal() {
    local kitty_bin=""
    if [ -x "${HOME}/.local/kitty.app/bin/kitty" ]; then
        kitty_bin="${HOME}/.local/kitty.app/bin/kitty"
    elif [ -x "${HOME}/.local/bin/kitty" ]; then
        kitty_bin="${HOME}/.local/bin/kitty"
    elif command -v kitty >/dev/null 2>&1; then
        kitty_bin="$(command -v kitty)"
    fi

    # Prefer kitty if detected or if running within kitty
    if [ -n "${KITTY_PID:-}" ] || [ -n "${KITTY_WINDOW_ID:-}" ] || [ -n "$kitty_bin" ]; then
        if [ -n "$kitty_bin" ]; then
            echo "${kitty_bin} --class=settuings -T \"settuings\""
            return
        fi
    fi

    if command -v foot >/dev/null 2>&1; then
        echo 'foot --app-id=settuings -T "settuings" -e'
    elif command -v ghostty >/dev/null 2>&1; then
        echo 'ghostty --class=settuings -e'
    elif command -v alacritty >/dev/null 2>&1; then
        echo 'alacritty --class settuings,settuings -T "settuings" -e'
    elif command -v wezterm >/dev/null 2>&1; then
        echo 'wezterm start --class settuings --'
    elif command -v gnome-terminal >/dev/null 2>&1; then
        echo 'gnome-terminal --'
    elif command -v xterm >/dev/null 2>&1; then
        echo 'xterm -T "settuings" -e'
    else
        echo 'foot -e'
    fi
}

expand_path() {
    local p="$1"
    # Replace all ~ with $HOME
    p="${p//\~/$HOME}"
    echo "$p"
}

strip_trailing_binary() {
    local cmd="$1"
    # Do not strip if the trailing word is the title argument to -T or --title
    if [[ "$cmd" =~ (-T|--title)[[:space:]]+[\"']?[^[:space:]]*settuings[^[:space:]]*[\"']?$ ]]; then
        echo "$cmd"
        return
    fi
    # If trailing token is a binary path like /path/to/settuings or ~/bin/settuings or settuings
    echo "$cmd" | sed -E 's|[[:space:]]+(\S*/)?settuings[[:space:]]*$||'
}

print_banner() {
    echo -e "${BOLD}${CYAN}"
    echo "  ⚡ SettUings Installer"
    echo "  Modular System Settings Control Center"
    echo -e "${RESET}"
}

usage() {
    cat << USAGE
Usage: ./install.sh [OPTIONS]

Interactive installer for SettUings. Prompts for target installation paths.

Options:
  --bin-dir <PATH>        Path for binary launcher (default: ~/.local/bin)
  --app-dir <PATH>        Path for virtual environment & data (default: ~/.local/share/settuings)
  --desktop-dir <PATH>    Path for .desktop launcher (default: ~/.local/share/applications)
  --terminal <CMD>        Terminal command prefix for desktop launcher
  --no-desktop            Skip creating desktop entry (.desktop file)
  -y, --yes               Non-interactive mode (accept all defaults without prompting)
  --uninstall             Uninstall SettUings using configured/prompted paths
  -h, --help              Show this help message

Examples:
  ./install.sh                      # Interactive install with path prompts
  ./install.sh -y                   # Non-interactive install using standard defaults
  ./install.sh --bin-dir ~/bin      # Custom binary location
  ./install.sh --uninstall          # Remove installed files
USAGE
}

# Determine default paths based on user privilege
if [ "${EUID}" -eq 0 ]; then
    DEFAULT_BIN_DIR="/usr/local/bin"
    DEFAULT_APP_DIR="/opt/settuings"
    DEFAULT_DESKTOP_DIR="/usr/share/applications"
else
    DEFAULT_BIN_DIR="${HOME}/.local/bin"
    DEFAULT_APP_DIR="${HOME}/.local/share/settuings"
    DEFAULT_DESKTOP_DIR="${HOME}/.local/share/applications"
fi

DEFAULT_TERM_EXEC="$(detect_terminal)"

BIN_DIR=""
APP_DIR=""
DESKTOP_DIR=""
TERM_EXEC=""
INSTALL_DESKTOP="true"
NON_INTERACTIVE="false"
DO_UNINSTALL="false"

# Check if running in a non-interactive pipe
if [ ! -t 0 ]; then
    NON_INTERACTIVE="true"
fi

# Parse CLI arguments
while [[ $# -gt 0 ]]; do
    case "$1" in
        --bin-dir)
            BIN_DIR="$(expand_path "$2")"
            shift 2
            ;;
        --app-dir)
            APP_DIR="$(expand_path "$2")"
            shift 2
            ;;
        --desktop-dir)
            DESKTOP_DIR="$(expand_path "$2")"
            shift 2
            ;;
        --terminal)
            TERM_EXEC="$2"
            shift 2
            ;;
        --no-desktop)
            INSTALL_DESKTOP="false"
            shift
            ;;
        -y|--yes)
            NON_INTERACTIVE="true"
            shift
            ;;
        --uninstall)
            DO_UNINSTALL="true"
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
    local prompt_text="$1"
    local default_val="$2"
    local user_val=""

    if [ "${NON_INTERACTIVE}" = "true" ]; then
        echo "$default_val"
        return
    fi

    echo -ne "${CYAN}?${RESET}  ${BOLD}${prompt_text}${RESET} [${DIM}${default_val}${RESET}]: " >&2
    read -r user_val || true
    if [ -z "$user_val" ]; then
        user_val="$default_val"
    fi
    expand_path "$user_val"
}

prompt_confirm() {
    local prompt_text="$1"
    local default_val="$2"
    local user_val=""

    if [ "${NON_INTERACTIVE}" = "true" ]; then
        echo "$default_val"
        return
    fi

    local hint="[Y/n]"
    [ "$default_val" = "n" ] && hint="[y/N]"

    echo -ne "${CYAN}?${RESET}  ${BOLD}${prompt_text}${RESET} ${hint}: " >&2
    read -r user_val || true
    user_val="$(echo "$user_val" | tr '[:upper:]' '[:lower:]')"
    if [ -z "$user_val" ]; then
        user_val="$default_val"
    fi
    if [[ "$user_val" =~ ^(y|yes)$ ]]; then
        echo "y"
    else
        echo "n"
    fi
}

# ------------------------------------------------------------------------------
# UNINSTALL MODE
# ------------------------------------------------------------------------------
if [ "${DO_UNINSTALL}" = "true" ]; then
    print_banner
    echo -e "${BOLD}Uninstall SettUings${RESET}"
    echo ""
    [ -z "$BIN_DIR" ] && BIN_DIR="$(prompt_value "Binary directory" "$DEFAULT_BIN_DIR")"
    [ -z "$APP_DIR" ] && APP_DIR="$(prompt_value "Application directory" "$DEFAULT_APP_DIR")"
    [ -z "$DESKTOP_DIR" ] && DESKTOP_DIR="$(prompt_value "Desktop applications directory" "$DEFAULT_DESKTOP_DIR")"

    CONFIRM="$(prompt_confirm "Are you sure you want to uninstall SettUings?" "y")"
    if [ "$CONFIRM" != "y" ]; then
        log_warn "Uninstallation canceled."
        exit 0
    fi

    echo ""
    if [ -f "${BIN_DIR}/settuings" ]; then
        rm -f "${BIN_DIR}/settuings"
        log_success "Removed binary: ${BIN_DIR}/settuings"
    fi
    if [ -f "${DESKTOP_DIR}/settuings.desktop" ]; then
        rm -f "${DESKTOP_DIR}/settuings.desktop"
        log_success "Removed desktop entry: ${DESKTOP_DIR}/settuings.desktop"
    fi
    if [ -d "${APP_DIR}" ]; then
        rm -rf "${APP_DIR}"
        log_success "Removed application directory: ${APP_DIR}"
    fi

    if command -v update-desktop-database >/dev/null 2>&1; then
        update-desktop-database "${DESKTOP_DIR}" 2>/dev/null || true
    fi

    echo ""
    log_success "SettUings uninstallation complete!"
    exit 0
fi

# ------------------------------------------------------------------------------
# INSTALL MODE: GATHER PATHS
# ------------------------------------------------------------------------------
print_banner

echo -e "Configure target installation paths. Press ${BOLD}Enter${RESET} to accept defaults."
echo ""

[ -z "$BIN_DIR" ] && BIN_DIR="$(prompt_value "Install executable launcher into" "$DEFAULT_BIN_DIR")"
[ -z "$APP_DIR" ] && APP_DIR="$(prompt_value "Install virtual environment & app data into" "$DEFAULT_APP_DIR")"

if [ "${INSTALL_DESKTOP}" = "true" ]; then
    WANT_DESKTOP="$(prompt_confirm "Install desktop menu entry (.desktop)?" "y")"
    if [ "$WANT_DESKTOP" = "y" ]; then
        [ -z "$DESKTOP_DIR" ] && DESKTOP_DIR="$(prompt_value "Desktop files directory" "$DEFAULT_DESKTOP_DIR")"
        [ -z "$TERM_EXEC" ] && TERM_EXEC="$(prompt_value "Terminal command prefix for desktop launcher (without binary)" "$DEFAULT_TERM_EXEC")"
        # Expand any tildes in the terminal command (desktop files do not shell-expand ~)
        TERM_EXEC="$(expand_path "$TERM_EXEC")"
        # If user pasted the full command including settuings binary, strip trailing binary so it's not duplicated
        TERM_EXEC="$(strip_trailing_binary "$TERM_EXEC")"
        # Sanitize kitty syntax:
        if [[ "$TERM_EXEC" =~ (^|[[:space:]]|/)kitty([[:space:]]|$) ]]; then
            # Kitty uses --class instead of --app-id
            TERM_EXEC="$(echo "$TERM_EXEC" | sed -E 's/--app-id(=|[[:space:]]+)/--class\1/g')"
            # Kitty executes programs directly without -e
            if [[ "$TERM_EXEC" =~ [[:space:]]-e[[:space:]]*$ ]]; then
                TERM_EXEC="$(echo "$TERM_EXEC" | sed -E 's/[[:space:]]+-e[[:space:]]*$//')"
                log_warn "Removed '-e' from kitty launcher (kitty executes programs directly without -e)."
            fi
        fi
    else
        INSTALL_DESKTOP="false"
    fi
fi

echo ""
echo -e "${BOLD}Installation Summary:${RESET}"
echo -e "  ${DIM}•${RESET} Executable Launcher:   ${CYAN}${BIN_DIR}/settuings${RESET}"
echo -e "  ${DIM}•${RESET} Application & Venv:    ${CYAN}${APP_DIR}${RESET}"
if [ "${INSTALL_DESKTOP}" = "true" ]; then
    echo -e "  ${DIM}•${RESET} Desktop Entry:         ${CYAN}${DESKTOP_DIR}/settuings.desktop${RESET}"
    echo -e "  ${DIM}•${RESET} Terminal Command:      ${CYAN}${TERM_EXEC}${RESET}"
else
    echo -e "  ${DIM}•${RESET} Desktop Entry:         ${DIM}(disabled)${RESET}"
fi
echo ""

PROCEED="$(prompt_confirm "Proceed with installation?" "y")"
if [ "$PROCEED" != "y" ]; then
    log_warn "Installation canceled."
    exit 0
fi

echo ""

# ------------------------------------------------------------------------------
# EXECUTE INSTALLATION
# ------------------------------------------------------------------------------
log_info "Creating directories..."
mkdir -p "${BIN_DIR}"
mkdir -p "${APP_DIR}"
[ "${INSTALL_DESKTOP}" = "true" ] && mkdir -p "${DESKTOP_DIR}"

VENV_PATH="${APP_DIR}/venv"

# Strategy A: Use uv if available (ultra-fast, isolated)
if command -v uv >/dev/null 2>&1; then
    log_info "Creating virtual environment using uv at ${VENV_PATH}..."
    uv venv --allow-existing "${VENV_PATH}"
    log_info "Installing settuings package and dependencies..."
    uv pip install --no-cache --python "${VENV_PATH}/bin/python" --reinstall-package settuings "${SCRIPT_DIR}"

# Strategy B: Standard python3 venv
else
    log_info "Creating virtual environment using python3 -m venv at ${VENV_PATH}..."
    VENV_OUT=$(python3 -m venv "${VENV_PATH}" 2>&1) || VENV_ERR=$?

    if [ -n "${VENV_ERR:-}" ] || [ ! -f "${VENV_PATH}/bin/pip" ]; then
        rm -rf "${VENV_PATH}"
        log_error "Virtual environment creation failed."
        if echo "${VENV_OUT}" | grep -q "ensurepip"; then
            log_warn "python3-venv package is missing ensurepip on Debian/Ubuntu."
            log_info "Please install python3-venv: sudo apt install python3-venv"
        else
            echo "${VENV_OUT}"
        fi
        exit 1
    fi

    log_info "Upgrading pip and installing settuings..."
    "${VENV_PATH}/bin/pip" install -q --upgrade pip
    "${VENV_PATH}/bin/pip" install --no-cache-dir -q --force-reinstall --no-deps "${SCRIPT_DIR}"
    "${VENV_PATH}/bin/pip" install --no-cache-dir -q "${SCRIPT_DIR}"
fi

# ------------------------------------------------------------------------------
# CREATE LAUNCHER SCRIPT
# ------------------------------------------------------------------------------
LAUNCHER_PATH="${BIN_DIR}/settuings"
log_info "Creating launcher executable at ${LAUNCHER_PATH}..."

cat << LAUNCHER_EOF > "${LAUNCHER_PATH}"
#!/usr/bin/env bash
# SettUings System Control Center Launcher
"${VENV_PATH}/bin/settuings" "\$@"
EXIT_CODE=\$?
if [ \$EXIT_CODE -ne 0 ]; then
    echo ""
    echo "⚠️  SettUings exited with error code \${EXIT_CODE}."
    CRASH_LOG="\${XDG_DATA_HOME:-\$HOME/.local/share}/settuings/crash.log"
    if [ -f "\$CRASH_LOG" ]; then
        echo ""
        echo "Crash report (\${CRASH_LOG}):"
        echo "--------------------------------------------------"
        cat "\$CRASH_LOG"
        echo "--------------------------------------------------"
    fi
    echo ""
    read -n 1 -s -r -p "Press any key to close..." || true
    echo ""
    exit \$EXIT_CODE
fi
LAUNCHER_EOF

chmod +x "${LAUNCHER_PATH}"
log_success "Executable created: ${LAUNCHER_PATH}"

# ------------------------------------------------------------------------------
# CREATE DESKTOP ENTRY
# ------------------------------------------------------------------------------
if [ "${INSTALL_DESKTOP}" = "true" ]; then
    DESKTOP_PATH="${DESKTOP_DIR}/settuings.desktop"
    log_info "Creating desktop entry at ${DESKTOP_PATH}..."

    cat << DESKTOP_EOF > "${DESKTOP_PATH}"
[Desktop Entry]
Name=System Settings (settuings)
GenericName=System Settings
Comment=Terminal UI for Linux system and window manager settings
Exec=${TERM_EXEC} ${LAUNCHER_PATH}
Icon=preferences-system
Terminal=false
Type=Application
Categories=Settings;System;
StartupNotify=true
DESKTOP_EOF

    chmod +x "${DESKTOP_PATH}" 2>/dev/null || true
    if command -v update-desktop-database >/dev/null 2>&1; then
        update-desktop-database "${DESKTOP_DIR}" 2>/dev/null || true
    fi
    log_success "Desktop entry created: ${DESKTOP_PATH}"
fi

# ------------------------------------------------------------------------------
# GENERATE UNINSTALL HELPER
# ------------------------------------------------------------------------------
UNINSTALL_HELPER="${APP_DIR}/uninstall.sh"
cat << UNINSTALL_EOF > "${UNINSTALL_HELPER}"
#!/usr/bin/env bash
set -e
echo "Uninstalling SettUings..."
rm -f "${LAUNCHER_PATH}"
rm -f "${DESKTOP_DIR}/settuings.desktop"
rm -rf "${APP_DIR}"
if command -v update-desktop-database >/dev/null 2>&1; then
    update-desktop-database "${DESKTOP_DIR}" 2>/dev/null || true
fi
echo "SettUings uninstalled successfully."
UNINSTALL_EOF
chmod +x "${UNINSTALL_HELPER}"

# ------------------------------------------------------------------------------
# POST-INSTALL CHECKS
# ------------------------------------------------------------------------------
echo ""
log_success "SettUings successfully installed!"
echo ""

# Verify launcher execution
if "${LAUNCHER_PATH}" --list-backends >/dev/null 2>&1; then
    log_success "Verified executable: ${LAUNCHER_PATH} is working properly."
fi

# PATH check
case ":${PATH}:" in
    *:"${BIN_DIR}":*)
        log_info "Run '${BOLD}settuings${RESET}' from any terminal to launch."
        ;;
    *)
        log_warn "Note: ${BOLD}${BIN_DIR}${RESET} is not in your current PATH."
        echo -e "  Add it to your shell configuration (e.g. ${CYAN}~/.bashrc${RESET} or ${CYAN}~/.zshrc${RESET}):"
        echo -e "    ${BOLD}export PATH=\"${BIN_DIR}:\$PATH\"${RESET}"
        echo ""
        log_info "You can run it directly with: ${BOLD}${LAUNCHER_PATH}${RESET}"
        ;;
esac

echo ""
echo -e "${DIM}To uninstall at any time, run:${RESET} ${CYAN}${UNINSTALL_HELPER}${RESET} or ${CYAN}./install.sh --uninstall${RESET}"
echo ""
