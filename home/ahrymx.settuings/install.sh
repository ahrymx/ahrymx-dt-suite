#!/usr/bin/env bash
# ==============================================================================
# SettUings - Interactive Linux System Settings Installer
# ==============================================================================

set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"

# Walk up for the shared library rather than assuming a depth. Runs
# standalone; bootstrap is not required.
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

# Color definitions
BOLD="\033[1m"
GREEN="\033[0;32m"
YELLOW="\033[0;33m"
BLUE="\033[0;34m"
CYAN="\033[0;36m"
RED="\033[0;31m"
DIM="\033[2m"
RESET="\033[0m"

# printf with the colour as %b and the message as %s, rather than echo -e on the
# whole line. echo -e interprets backslash escapes everywhere, including in the
# message -- and the messages here carry paths that came from --app-dir or from a
# prompt, so a backslash in one was being read as an escape. Keeping the format
# and the data apart is the fix, and it means a message is always data: the three
# call sites that wanted emphasis build their markup with printf first.
#
# warn and error go to stderr, like the shared library's warn and die. A warning
# on stdout lands in the data of anything that reads this installer's output.
log_info()    { printf '%bℹ%b  %s\n' "$BLUE"   "$RESET" "$*"; }
log_success() { printf '%b✓%b  %s\n' "$GREEN"  "$RESET" "$*"; }
log_warn()    { printf '%b⚠%b  %s\n' "$YELLOW" "$RESET" "$*" >&2; }
log_error()   { printf '%b✗%b  %s\n' "$RED"    "$RESET" "$*" >&2; }

# For a message that genuinely contains markup around a value.
emph() { printf '%b%s%b' "$BOLD" "$1" "$RESET"; }

# Write stdin to a file, or say what would be written. The generated launcher
# and desktop entry are heredocs, so they cannot go through run(), which takes
# a command rather than a redirection. stdin is consumed either way, otherwise
# a skipped write would leave the heredoc for the shell to choke on.
#
# MARKER is this file's gen-row marker, and the destination is cleared through
# lib_backup_generated before the write. Without that, `cat >` follows a
# symlink already at the destination and writes through to its target -- a file
# somebody else owns, overwritten, with the install reporting success. Found by
# ahrymx.usb-notify's golden trace and fixed in all three places at once.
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
  -n, --dry-run           Print what would happen and touch nothing (implies -y)
                          Every option above also accepts --opt=VALUE
  --uninstall             Uninstall SettUings using configured/prompted paths
  --status                Report whether each destination is installed
  --payload               List what this package would place
  -h, --help              Show this help message

Examples:
  ./install.sh                      # Interactive install with path prompts
  ./install.sh -y                   # Non-interactive install using standard defaults
  ./install.sh --bin-dir ~/bin      # Custom binary location
  ./install.sh --dry-run            # Show the whole plan without building anything
  ./install.sh --uninstall          # Remove installed files
  ./install.sh --status             # Say what is installed, change nothing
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

# Check if running in a non-interactive pipe
if [ ! -t 0 ]; then
    NON_INTERACTIVE="true"
fi

# Parse CLI arguments.
#
# The shared parser takes the five flags every installer in this repo spells the
# same way -- --uninstall, --dry-run, --status, --payload and the mode pair -- and
# leaves everything else in LIB_ARGS_REST for the loop below. DO_UNINSTALL is
# gone with it: LIB_UNINSTALL is the one every other package already reads.
#
# --copy and --link are refused rather than ignored. This package builds a
# virtualenv and writes its launcher from a heredoc, so there is nothing to
# symlink; accepting --link silently would be a lie about what happened.
lib_parse_common_args "$@"
set -- "${LIB_ARGS_REST[@]}"

if [ "$LIB_MODE_GIVEN" -eq 1 ]; then
    log_error "--copy and --link mean nothing here: settuings builds a virtualenv"
    log_error "and generates its launcher, so there is nothing to symlink."
    exit 1
fi

# A dry run must not prompt: there is nothing to confirm when nothing will be
# written, and it has to be usable from a script. Same for the query modes.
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
# OWNERSHIP
#
# --uninstall takes its paths from the caller: --app-dir is whatever was typed
# at the prompt or passed on the command line. So it can be pointed at a
# directory this installer never created, and the rest of this repo's
# installers answer that case with "kept (not installed by this repo)".
#
# Nothing here is a symlink into the checkout, so points_into_repo cannot
# help: the launcher, the desktop entry and the uninstall helper are all
# generated. Each is recognised by a line this script puts in it, and the venv
# by pyvenv.cfg, which is the file both python3 -m venv and uv write.
#
# All three markers are lines the generated files already carried before this
# check existed, so an install made by an older version of this script is
# still recognised as ours and still gets cleaned up.
# ------------------------------------------------------------------------------
LAUNCHER_MARKER="# SettUings System Control Center Launcher"
DESKTOP_MARKER="Name=System Settings (settuings)"
HELPER_MARKER="Uninstalling SettUings..."

# Every one of those tests is now a payload row, so this installer states its
# destinations once like the other five, and generated_is_ours, remove_generated
# and remove_crash_log are gone. The kinds map exactly onto what each thing is:
#
#   gen   the three files this script writes from a heredoc, each recognised
#         by the marker line above
#   tree  the venv, recognised by pyvenv.cfg
#   app   the crash log, and the waybar answers file -- neither is written by
#         this script; the app writes both while it runs
#
# Called once the three paths are known, which happens at a different point in
# each mode: from flags in a query, from prompts otherwise.
build_payload() {
    PAYLOAD=(
        "gen|$LAUNCHER_MARKER|${BIN_DIR}/settuings"
        "gen|$DESKTOP_MARKER|${DESKTOP_DIR}/settuings.desktop"
        "tree|pyvenv.cfg|${APP_DIR}/venv"
        "gen|$HELPER_MARKER|${APP_DIR}/uninstall.sh"
        "app|-|${APP_DIR}/crash.log"
    )

    # settuings/cli.py's crash handler deliberately writes under
    # $XDG_DATA_HOME/settuings and NOT --app-dir, and its docstring says why:
    # --app-dir can be /opt/settuings for a system-wide install, which the user
    # running the app cannot write to. So the two are the same path for a default
    # install and different for every other one, and both have to be looked at.
    XDG_CRASH_LOG="${XDG_DATA_HOME:-$HOME/.local/share}/settuings/crash.log"
    if [ "$XDG_CRASH_LOG" != "${APP_DIR}/crash.log" ]; then
        PAYLOAD+=("app|-|$XDG_CRASH_LOG")
    fi

    # The Waybar view writes its answers here, beside waybar's own config, and
    # waybar's generator reads them. It is deliberately not waybar's row to
    # claim: waybar never writes this file, and an installer that removed a
    # file it never wrote would be the one rule in this repo nothing breaks.
    # It is ours by the same reasoning as the crash log -- the app made it.
    PAYLOAD+=("app|-|${XDG_CONFIG_HOME:-$HOME/.config}/waybar/settuings.jsonc")
}

# ------------------------------------------------------------------------------
# QUERY MODES
#
# --status and --payload answer from the payload, so they need the three paths
# and nothing else. They take them from flags or defaults and never prompt: a
# question about the machine should not ask the operator questions back, and it
# has to be usable from a script. No banner either, for the same reason.
# ------------------------------------------------------------------------------
if [ "$LIB_STATUS" -eq 1 ] || [ "$LIB_PAYLOAD" -eq 1 ]; then
    [ -n "$BIN_DIR" ]     || BIN_DIR="$DEFAULT_BIN_DIR"
    [ -n "$APP_DIR" ]     || APP_DIR="$DEFAULT_APP_DIR"
    [ -n "$DESKTOP_DIR" ] || DESKTOP_DIR="$DEFAULT_DESKTOP_DIR"
    build_payload
    lib_payload_modes ahrymx.settuings
fi

# ------------------------------------------------------------------------------
# UNINSTALL MODE
# ------------------------------------------------------------------------------
if [ "$LIB_UNINSTALL" -eq 1 ]; then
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
    build_payload
    lib_payload_remove

    # The application directory is taken apart piece by piece -- by the payload
    # rows above -- rather than rm -rf'd whole, so anything else in it (notes, a
    # file the user dropped in, a mistyped --app-dir pointing somewhere real)
    # survives and the directory itself goes only once it is empty.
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

# ------------------------------------------------------------------------------
# INSTALL MODE: GATHER PATHS
# ------------------------------------------------------------------------------
print_banner

# Nothing will ask, under -y, so do not tell them to press Enter. bootstrap
# always passes -y, which made this the line almost everyone saw.
if [ "${NON_INTERACTIVE}" != "true" ]; then
    echo -e "Configure target installation paths. Press ${BOLD}Enter${RESET} to accept defaults."
    echo ""
fi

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
printf '%bInstallation Summary:%b\n' "$BOLD" "$RESET"
# Every value on these lines came from a flag or a prompt, so it goes through %s.
summary_row() { printf '  %b•%b %-22s %b%s%b\n' "$DIM" "$RESET" "$1" "$CYAN" "$2" "$RESET"; }
summary_row "Executable Launcher:" "${BIN_DIR}/settuings"
summary_row "Application & Venv:" "${APP_DIR}"
if [ "${INSTALL_DESKTOP}" = "true" ]; then
    summary_row "Desktop Entry:" "${DESKTOP_DIR}/settuings.desktop"
    summary_row "Terminal Command:" "${TERM_EXEC}"
else
    printf '  %b•%b %-22s %b(disabled)%b\n' \
        "$DIM" "$RESET" "Desktop Entry:" "$DIM" "$RESET"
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
run mkdir -p "${BIN_DIR}"
run mkdir -p "${APP_DIR}"
if [ "${INSTALL_DESKTOP}" = "true" ]; then
    run mkdir -p "${DESKTOP_DIR}"
fi

VENV_PATH="${APP_DIR}/venv"

# Does the venv run settuings? Asked by name, not by file presence: an install
# cut short by a power loss left every file in a venv in place and empty, and
# an empty file imports without error -- `import textual` worked, `from
# textual.app import App` cannot. The empty bin/settuings that went with it
# exited 0 on every launch, so settuings "opened and closed instantly".
venv_runs() {
    "${VENV_PATH}/bin/python" -c 'from textual.app import App; from settuings.cli import main' \
        >/dev/null 2>&1
}
# pip is only used by the python3 -m venv strategy below. An empty pip runs,
# prints nothing and exits 0, so "installed" would be reported over nothing.
venv_pip_runs() {
    "${VENV_PATH}/bin/python" -m pip --version 2>/dev/null | grep -q '^pip '
}

# Throw away setuptools' intermediate tree before building anything.
#
# pip builds a local directory in place, and setuptools' build_py copies a
# source file into build/lib only when the source is NEWER than the copy
# already there. So any build/lib file with a future-ish timestamp is copied
# into every wheel from here on, whatever the source says. That is not
# hypothetical: a test harness that restored files with shutil.copy2 (which
# keeps the original mtime) left six sources older than their build/lib
# copies, and three reinstalls in a row shipped the stale code. Deleting the
# tree costs a few seconds of rebuild and removes the whole failure mode.
if [ "$LIB_DRY" -eq 1 ]; then
    # Said whether or not one is there: a dry run that mentions this only when
    # the tree happens to exist makes its own transcript depend on the state of
    # the checkout, and lib/tests/golden/settuings.trace would alternate.
    echo "  would: remove stale build tree ${SCRIPT_DIR}/build"
else
    rm -rf -- "${SCRIPT_DIR}/build" "${SCRIPT_DIR}"/*.egg-info
fi

# A venv that is there but does not run is rebuilt rather than reused: both
# strategies below install INTO an existing venv, and neither repairs files it
# believes are already in place.
if [ "$LIB_DRY" -eq 0 ] && [ -d "${VENV_PATH}" ]; then
    if ! venv_runs || { ! command -v uv >/dev/null 2>&1 && ! venv_pip_runs; }; then
        log_warn "The virtual environment at ${VENV_PATH} does not run (damaged or incomplete); rebuilding it."
        rm -rf -- "${VENV_PATH}"
    fi
fi

# Building the venv is the one step a dry run cannot usefully simulate: it
# downloads, compiles and takes a minute. Name the strategy that would be
# used and move on, so the rest of the plan is still printed.
if [ "$LIB_DRY" -eq 1 ]; then
    if command -v uv >/dev/null 2>&1; then
        echo "  would: create virtual environment with uv at ${VENV_PATH}"
        echo "  would: uv pip install settuings from ${SCRIPT_DIR}"
    else
        echo "  would: create virtual environment with python3 -m venv at ${VENV_PATH}"
        echo "  would: pip install settuings from ${SCRIPT_DIR}"
    fi

# Strategy A: Use uv if available (ultra-fast, isolated)
elif command -v uv >/dev/null 2>&1; then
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

# Proof the install runs, before a launcher is written that points at it.
if [ "$LIB_DRY" -eq 0 ] && ! venv_runs; then
    log_error "settuings was installed into ${VENV_PATH} but does not import:"
    "${VENV_PATH}/bin/python" -c 'from textual.app import App; from settuings.cli import main' 2>&1 \
        | tail -5 | sed 's/^/    /'
    log_info "Remove ${VENV_PATH} and run this installer again."
    exit 1
fi

# ------------------------------------------------------------------------------
# CREATE LAUNCHER SCRIPT
# ------------------------------------------------------------------------------
LAUNCHER_PATH="${BIN_DIR}/settuings"
log_info "Creating launcher executable at ${LAUNCHER_PATH}..."

write_file "${LAUNCHER_PATH}" "${LAUNCHER_MARKER}" << LAUNCHER_EOF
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

run chmod +x "${LAUNCHER_PATH}"
[ "$LIB_DRY" -eq 1 ] || log_success "Executable created: ${LAUNCHER_PATH}"

# ------------------------------------------------------------------------------
# CREATE DESKTOP ENTRY
# ------------------------------------------------------------------------------
if [ "${INSTALL_DESKTOP}" = "true" ]; then
    DESKTOP_PATH="${DESKTOP_DIR}/settuings.desktop"
    log_info "Creating desktop entry at ${DESKTOP_PATH}..."

    write_file "${DESKTOP_PATH}" "${DESKTOP_MARKER}" << DESKTOP_EOF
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

    if [ "$LIB_DRY" -eq 0 ]; then
        chmod +x "${DESKTOP_PATH}" 2>/dev/null || true
        if command -v update-desktop-database >/dev/null 2>&1; then
            update-desktop-database "${DESKTOP_DIR}" 2>/dev/null || true
        fi
        log_success "Desktop entry created: ${DESKTOP_PATH}"
    fi
fi

# ------------------------------------------------------------------------------
# GENERATE UNINSTALL HELPER
# ------------------------------------------------------------------------------
UNINSTALL_HELPER="${APP_DIR}/uninstall.sh"

# With --no-desktop there is no DESKTOP_DIR, and the helper used to be rendered
# with the two desktop lines anyway: "/settuings.desktop" as a path, and
# update-desktop-database "". Nothing was deleted, because the marker test still
# held, but it printed a line about a file in / that this installer had never
# been near. The lines are now interpolated in or left out.
if [ -n "${DESKTOP_DIR}" ]; then
    DESKTOP_LINES="remove_generated \"${DESKTOP_DIR}/settuings.desktop\" \"${DESKTOP_MARKER}\" \"desktop entry\""
    DESKTOP_DB_LINES="if command -v update-desktop-database >/dev/null 2>&1; then
    update-desktop-database \"${DESKTOP_DIR}\" 2>/dev/null || true
fi
"
else
    DESKTOP_LINES=""
    DESKTOP_DB_LINES=""
fi

# This helper exists so SettUings can be removed without the checkout, so it
# cannot source lib/common.sh. It therefore carries its own copy of the
# ownership policy in the UNINSTALL MODE block above, and the two must agree:
# remove only what carries our marker, take the app directory apart rather
# than rm -rf it, and remove the directory itself only once it is empty.
write_file "${UNINSTALL_HELPER}" "${HELPER_MARKER}" << UNINSTALL_EOF
#!/usr/bin/env bash
# SettUings uninstall helper, generated by install.sh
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
# Same two paths as the installer's uninstall block, for the same reason.
XDG_CRASH_LOG="\${XDG_DATA_HOME:-\$HOME/.local/share}/settuings/crash.log"
if [ "\$XDG_CRASH_LOG" != "${APP_DIR}/crash.log" ] && [ -f "\$XDG_CRASH_LOG" ]; then
    rm -f -- "\$XDG_CRASH_LOG"
    echo "  removed crash log: \$XDG_CRASH_LOG"
fi

${DESKTOP_DB_LINES}
# Last, because it deletes the script that is running. bash has already read
# this file, so removing it here is safe.
rm -f -- "${UNINSTALL_HELPER}"
if rmdir -- "${APP_DIR}" 2>/dev/null; then
    echo "  removed application directory: ${APP_DIR}"
else
    echo "  kept ${APP_DIR} (not empty; it holds files this installer did not create)"
fi

echo "SettUings uninstalled successfully."
UNINSTALL_EOF
run chmod +x "${UNINSTALL_HELPER}"

# ------------------------------------------------------------------------------
# POST-INSTALL CHECKS
# ------------------------------------------------------------------------------
echo ""
if [ "$LIB_DRY" -eq 1 ]; then
    log_success "Dry run complete -- nothing was written."
else
    log_success "SettUings successfully installed!"
fi
echo ""

# Verify launcher execution. Skipped on a dry run: the launcher was not
# written, and executing a leftover one from an earlier install would be a
# real side effect in a mode that promises none.
#
# Judged by what it prints, not by its exit code: an empty bin/settuings in a
# damaged venv exits 0 too, and this line used to call that "working properly".
if [ "$LIB_DRY" -eq 0 ]; then
    if "${LAUNCHER_PATH}" --list-backends 2>/dev/null | grep -q 'Registered Window Manager Backends'; then
        log_success "Verified executable: ${LAUNCHER_PATH} is working properly."
    else
        log_warn "${LAUNCHER_PATH} --list-backends did not answer; run it by hand to see why."
    fi
fi

# The menu and page icons are emoji (🔋 🔊 🖥 🪟 ...). A fresh Debian install has
# no emoji font, and the terminal then draws every one as an empty box -- the
# app works, it just looks broken. Asked of fontconfig by code point: U+1F50B
# is the battery, one of the icons, and any colour emoji font has it.
if [ "$LIB_DRY" -eq 0 ] && command -v fc-list >/dev/null 2>&1 \
        && [ -z "$(fc-list ':charset=1f50b' family 2>/dev/null)" ]; then
    log_warn "No emoji font is installed, so settuings' icons will show as boxes."
    log_info "Install one: sudo apt install fonts-noto-color-emoji"
fi

# PATH check
case ":${PATH}:" in
    *:"${BIN_DIR}":*)
        log_info "Run '$(emph settuings)' from any terminal to launch."
        ;;
    *)
        log_warn "Note: $(emph "$BIN_DIR") is not in your current PATH."
        printf '  Add it to your shell configuration (e.g. %b~/.bashrc%b or %b~/.zshrc%b):\n' \
            "$CYAN" "$RESET" "$CYAN" "$RESET"
        # $PATH is literal: it is the line the user is being told to paste.
        # shellcheck disable=SC2016
        printf '    %bexport PATH="%s:$PATH"%b\n' "$BOLD" "${BIN_DIR}" "$RESET"
        echo ""
        log_info "You can run it directly with: $(emph "$LAUNCHER_PATH")"
        ;;
esac

echo ""
printf '%bTo uninstall at any time, run:%b %b%s%b or %b./install.sh --uninstall%b\n' \
    "$DIM" "$RESET" "$CYAN" "${UNINSTALL_HELPER}" "$RESET" "$CYAN" "$RESET"
echo ""
