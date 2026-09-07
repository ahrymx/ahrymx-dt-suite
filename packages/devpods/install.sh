#!/usr/bin/env bash
# =============================================================================
# devpods Installer
# Installs the devpods executable and configures user's PATH
# =============================================================================
set -euo pipefail

# ANSI color codes
CLR_RESET="\033[0m"
CLR_BOLD="\033[1m"
CLR_RED="\033[1;31m"
CLR_GREEN="\033[1;32m"
CLR_YELLOW="\033[1;33m"
CLR_CYAN="\033[1;36m"

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
SOURCE_BIN="$SCRIPT_DIR/devpods"

# Target installation directory
DEFAULT_BIN_DIR="$HOME/.local/bin"
INSTALL_DIR="${INSTALL_DIR:-$DEFAULT_BIN_DIR}"
# Expand leading tilde if present
INSTALL_DIR="${INSTALL_DIR/#\~/$HOME}"

USE_SYMLINK=false
UNINSTALL=false

show_help() {
    printf "%b\n" \
"${CLR_BOLD}devpods installer${CLR_RESET}

${CLR_BOLD}USAGE:${CLR_RESET}
  ./install.sh [OPTIONS]

${CLR_BOLD}DESCRIPTION:${CLR_RESET}
  Installs the devpods CLI launcher into your user binary directory
  (default: ~/.local/bin) and automatically updates your shell configuration
  (~/.bashrc, ~/.zshrc, or ~/.profile) to ensure devpods is available in \$PATH.

${CLR_BOLD}OPTIONS:${CLR_RESET}
  -s, --symlink        Create a symlink to the repository script instead of copying
  -b, --bin-dir DIR    Custom installation directory (default: ~/.local/bin)
  -u, --uninstall      Remove devpods from the installation directory
  -h, --help           Show this help message"
    exit 0
}

# -----------------------------------------------------------------------------
# Parse Options
# -----------------------------------------------------------------------------
while [[ $# -gt 0 ]]; do
    case "$1" in
        -s|--symlink)
            USE_SYMLINK=true
            shift
            ;;
        -b|--bin-dir)
            if [ -n "${2:-}" ]; then
                INSTALL_DIR="$2"
                INSTALL_DIR="${INSTALL_DIR/#\~/$HOME}"
                shift 2
            else
                echo -e "${CLR_RED}Error:${CLR_RESET} Missing directory argument for $1" >&2
                exit 1
            fi
            ;;
        -u|--uninstall)
            UNINSTALL=true
            shift
            ;;
        -h|--help)
            show_help
            ;;
        *)
            echo -e "${CLR_RED}Error:${CLR_RESET} Unknown option: $1" >&2
            echo "Run './install.sh --help' for usage." >&2
            exit 1
            ;;
    esac
done

# -----------------------------------------------------------------------------
# Uninstall Mode
# -----------------------------------------------------------------------------
if [ "$UNINSTALL" = true ]; then
    TARGET_BIN="$INSTALL_DIR/devpods"
    if [ -e "$TARGET_BIN" ] || [ -L "$TARGET_BIN" ]; then
        rm -f "$TARGET_BIN"
        echo -e "${CLR_GREEN}✓${CLR_RESET} Successfully removed ${CLR_CYAN}$TARGET_BIN${CLR_RESET}"
    else
        echo -e "${CLR_YELLOW}!${CLR_RESET} devpods was not found in ${CLR_CYAN}$INSTALL_DIR${CLR_RESET}"
    fi
    exit 0
fi

# -----------------------------------------------------------------------------
# Verification of Source Binary
# -----------------------------------------------------------------------------
if [ ! -f "$SOURCE_BIN" ]; then
    echo -e "${CLR_RED}Error:${CLR_RESET} devpods binary not found at: ${CLR_CYAN}$SOURCE_BIN${CLR_RESET}" >&2
    exit 1
fi

chmod +x "$SOURCE_BIN"

echo -e "${CLR_BOLD}==> Installing devpods...${CLR_RESET}"

# 1. Create target directory
mkdir -p "$INSTALL_DIR"

TARGET_BIN="$INSTALL_DIR/devpods"

# 2. Install executable (symlink or copy)
if [ "$USE_SYMLINK" = true ]; then
    ln -sf "$SOURCE_BIN" "$TARGET_BIN"
    echo -e "${CLR_GREEN}✓${CLR_RESET} Symlinked ${CLR_CYAN}$SOURCE_BIN${CLR_RESET} -> ${CLR_CYAN}$TARGET_BIN${CLR_RESET}"
else
    cp -p "$SOURCE_BIN" "$TARGET_BIN"
    chmod 0755 "$TARGET_BIN"
    echo -e "${CLR_GREEN}✓${CLR_RESET} Installed binary to ${CLR_CYAN}$TARGET_BIN${CLR_RESET}"
fi

# -----------------------------------------------------------------------------
# Configure User's PATH in Shell RC
# -----------------------------------------------------------------------------
is_dir_in_path() {
    local dir="${1%/}"
    case ":$PATH:" in
        *":$dir:"*) return 0 ;;
        *) return 1 ;;
    esac
}

detect_shell_rc() {
    local shell_name
    shell_name="$(basename "${SHELL:-bash}")"

    case "$shell_name" in
        zsh)
            if [ -f "$HOME/.zshrc" ]; then
                echo "$HOME/.zshrc"
            elif [ -f "$HOME/.zprofile" ]; then
                echo "$HOME/.zprofile"
            else
                echo "$HOME/.zshrc"
            fi
            ;;
        bash)
            if [ -f "$HOME/.bashrc" ]; then
                echo "$HOME/.bashrc"
            elif [ -f "$HOME/.bash_profile" ]; then
                echo "$HOME/.bash_profile"
            elif [ -f "$HOME/.profile" ]; then
                echo "$HOME/.profile"
            else
                echo "$HOME/.bashrc"
            fi
            ;;
        *)
            if [ -f "$HOME/.profile" ]; then
                echo "$HOME/.profile"
            elif [ -f "$HOME/.bashrc" ]; then
                echo "$HOME/.bashrc"
            else
                echo "$HOME/.profile"
            fi
            ;;
    esac
}

NORM_INSTALL_DIR="${INSTALL_DIR%/}"

if is_dir_in_path "$NORM_INSTALL_DIR"; then
    echo -e "${CLR_GREEN}✓${CLR_RESET} Target directory is already in your current \$PATH (${CLR_CYAN}$NORM_INSTALL_DIR${CLR_RESET})"
else
    RC_FILE="$(detect_shell_rc)"
    if [ -f "$RC_FILE" ] && grep -qF "$NORM_INSTALL_DIR" "$RC_FILE" 2>/dev/null; then
        echo -e "${CLR_YELLOW}!${CLR_RESET} ${CLR_CYAN}$NORM_INSTALL_DIR${CLR_RESET} is already configured in ${CLR_CYAN}$RC_FILE${CLR_RESET} (open a new terminal or run: source $RC_FILE)"
    else
        {
            echo ""
            echo "# Added by devpods installer"
            echo "export PATH=\"$NORM_INSTALL_DIR:\$PATH\""
        } >> "$RC_FILE"
        echo -e "${CLR_GREEN}✓${CLR_RESET} Added ${CLR_CYAN}$NORM_INSTALL_DIR${CLR_RESET} to \$PATH in ${CLR_CYAN}$RC_FILE${CLR_RESET}"
        echo -e "  To activate immediately in this terminal, run: ${CLR_YELLOW}source $RC_FILE${CLR_RESET}"
    fi
fi

# -----------------------------------------------------------------------------
# Dependency Health Check
# -----------------------------------------------------------------------------
echo -e "\n${CLR_BOLD}==> Checking Dependencies:${CLR_RESET}"

if command -v podman &>/dev/null; then
    echo -e "  [${CLR_GREEN}✓${CLR_RESET}] podman: $(podman --version 2>/dev/null || echo "detected")"
else
    echo -e "  [${CLR_YELLOW}!${CLR_RESET}] podman is ${CLR_RED}not found${CLR_RESET} in PATH"
    echo -e "      Install instructions: ${CLR_CYAN}https://podman.io/docs/installation${CLR_RESET}"
fi

if command -v fzf &>/dev/null; then
    echo -e "  [${CLR_GREEN}✓${CLR_RESET}] fzf:    $(fzf --version 2>/dev/null || echo "detected")"
else
    echo -e "  [${CLR_YELLOW}!${CLR_RESET}] fzf is ${CLR_RED}not found${CLR_RESET} in PATH (required for interactive menus)"
    echo -e "      Install instructions: ${CLR_CYAN}https://github.com/junegunn/fzf#installation${CLR_RESET}"
fi

echo -e "\n${CLR_GREEN}${CLR_BOLD}devpods installation complete!${CLR_RESET}"
echo -e "Try running: ${CLR_CYAN}devpods --help${CLR_RESET}\n"
