#!/usr/bin/env bash
# ==============================================================================
# devpods -- installer for the Textual TUI
#
# Modelled on home/ahrymx.settuings/install.sh, because devpods is now the same
# kind of thing: a Python app that gets a virtualenv of its own, a generated
# launcher on $PATH, a desktop entry, and a generated uninstall helper so it can
# be removed without this checkout.
#
# It also reclaims the install that the `tools/` era left behind -- devpods used
# to be copied to ~/Programs/devpods and invoked by hand. See
# reclaim_old_install.
# ==============================================================================

set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"

# Walk up for the shared library rather than assuming a depth. Runs standalone;
# bootstrap is not required.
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

# Required before anything can ask whether a destination is ours: the ownership
# test for a link is "does readlink point inside this repo", and
# points_into_repo dies rather than guess if it was never told where the repo
# is. settuings' installer never calls this and does not need to -- every one
# of its rows is gen, tree or app, which are recognised by a marker or by
# pyvenv.cfg. devpods has legacy rows, and those go through the link-or-bytes
# test, so without this line the first reclaim would die.
lib_set_owner_root "$REPO_ROOT"

BOLD="\033[1m"
GREEN="\033[0;32m"
YELLOW="\033[0;33m"
BLUE="\033[0;34m"
CYAN="\033[0;36m"
RED="\033[0;31m"
DIM="\033[2m"
RESET="\033[0m"

# printf with the colour as %b and the message as %s, never echo -e on a whole
# line: these messages carry paths that came from a flag or a prompt, and
# echo -e would read a backslash in one as an escape. warn and error go to
# stderr, like the shared library's.
log_info()    { printf '%bℹ%b  %s\n' "$BLUE"   "$RESET" "$*"; }
log_success() { printf '%b✓%b  %s\n' "$GREEN"  "$RESET" "$*"; }
log_warn()    { printf '%b⚠%b  %s\n' "$YELLOW" "$RESET" "$*" >&2; }
log_error()   { printf '%b✗%b  %s\n' "$RED"    "$RESET" "$*" >&2; }

emph() { printf '%b%s%b' "$BOLD" "$1" "$RESET"; }

# Write stdin to a file, or say what would be written. The launcher, the desktop
# entry and the uninstall helper are heredocs, so they cannot go through run(),
# which takes a command rather than a redirection. stdin is consumed either
# way, otherwise a skipped write leaves the heredoc for the shell to choke on.
#
# The destination is cleared through lib_backup_generated before the write:
# without that, `cat >` follows a symlink already sitting at the destination and
# writes through to its target -- somebody else's file, overwritten, with the
# install reporting success.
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

# A leading ~ only, unlike a blanket substitution of every ~ in the string: a
# path may legitimately contain one (a backup file, a directory someone named
# oddly), and only the first character means "my home".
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

# The terminal the desktop entry launches devpods in. A TUI has to be given one:
# a .desktop with Terminal=false and no emulator in Exec starts nothing visible.
detect_terminal() {
    local kitty_bin=""
    if [ -x "${HOME}/.local/kitty.app/bin/kitty" ]; then
        kitty_bin="${HOME}/.local/kitty.app/bin/kitty"
    elif command -v kitty >/dev/null 2>&1; then
        kitty_bin="$(command -v kitty)"
    fi
    if [ -n "$kitty_bin" ]; then
        # kitty takes --class, not --app-id, and runs the program without -e.
        echo "${kitty_bin} --class=devpods -T \"devpods\""
    elif command -v foot >/dev/null 2>&1; then
        echo 'foot --app-id=devpods -T "devpods" -e'
    elif command -v ghostty >/dev/null 2>&1; then
        echo 'ghostty --class=devpods -e'
    elif command -v alacritty >/dev/null 2>&1; then
        echo 'alacritty --class devpods,devpods -T "devpods" -e'
    elif command -v wezterm >/dev/null 2>&1; then
        echo 'wezterm start --class devpods --'
    elif command -v gnome-terminal >/dev/null 2>&1; then
        echo 'gnome-terminal --'
    else
        echo 'xterm -e'
    fi
}

print_banner() {
    printf '%b⚡ devpods%b -- development containers, rootless\n\n' "$BOLD" "$RESET"
}

usage() {
    cat << USAGE
Usage: ./install.sh [OPTIONS]

Installer for devpods, a Textual TUI for rootless-podman development
environments. Prompts for target paths unless told not to.

Options:
  --bin-dir <PATH>        Path for the launcher (default: ~/.local/bin)
  --app-dir <PATH>        Path for the virtualenv and app data
                          (default: ~/.local/share/devpods)
  --desktop-dir <PATH>    Path for the .desktop entry
                          (default: ~/.local/share/applications)
  --terminal <CMD>        Terminal command prefix for the desktop entry
  --no-desktop            Skip the desktop entry
  -y, --yes               Non-interactive: accept the defaults without asking
  -n, --dry-run           Print what would happen and touch nothing (implies -y)
                          Every option above also accepts --opt=VALUE
      --uninstall         Remove what this installer created
      --status            Report whether each destination is installed
      --payload           List what this package would place
  -h, --help              Show this help message

Examples:
  ./install.sh                      # interactive, with path prompts
  ./install.sh -y                   # non-interactive, standard defaults
  ./install.sh --dry-run            # the whole plan, writing nothing
  ./install.sh --uninstall          # remove it
  ./install.sh --status             # say what is installed, change nothing
USAGE
}

if [ "${EUID}" -eq 0 ]; then
    DEFAULT_BIN_DIR="/usr/local/bin"
    DEFAULT_APP_DIR="/opt/devpods"
    DEFAULT_DESKTOP_DIR="/usr/share/applications"
else
    DEFAULT_BIN_DIR="${HOME}/.local/bin"
    DEFAULT_APP_DIR="${HOME}/.local/share/devpods"
    DEFAULT_DESKTOP_DIR="${HOME}/.local/share/applications"
fi

DEFAULT_TERM_EXEC="$(detect_terminal)"

BIN_DIR=""
APP_DIR=""
DESKTOP_DIR=""
TERM_EXEC=""
INSTALL_DESKTOP="true"
NON_INTERACTIVE="false"

[ -t 0 ] || NON_INTERACTIVE="true"

# The shared parser takes the flags every installer in this repo spells the same
# way and leaves the rest in LIB_ARGS_REST.
#
# --copy and --link are refused rather than ignored, and both are named so the
# message matches what was typed: this package builds a virtualenv and writes
# its launcher from a heredoc, so there is nothing to copy or symlink, and
# accepting either silently would be a lie about what happened.
lib_parse_common_args "$@"
set -- "${LIB_ARGS_REST[@]}"

if [ "$LIB_MODE_GIVEN" -eq 1 ]; then
    log_error "--copy and --link mean nothing here: devpods builds a virtualenv"
    log_error "and generates its launcher, so there is nothing to copy or symlink."
    exit 1
fi

# A dry run must not prompt -- there is nothing to confirm when nothing will be
# written -- and the query modes must be usable from a script.
if [ "$LIB_DRY" -eq 1 ] || [ "$LIB_STATUS" -eq 1 ] || [ "$LIB_PAYLOAD" -eq 1 ]; then
    NON_INTERACTIVE="true"
fi

while [[ $# -gt 0 ]]; do
    case "$1" in
        --bin-dir)
            [ -n "${2-}" ] || die "--bin-dir needs a directory"
            BIN_DIR="$(expand_path "$2")"; shift 2 ;;
        --bin-dir=*)
            BIN_DIR="$(expand_path "${1#*=}")"; shift ;;
        --app-dir)
            [ -n "${2-}" ] || die "--app-dir needs a directory"
            APP_DIR="$(expand_path "$2")"; shift 2 ;;
        --app-dir=*)
            APP_DIR="$(expand_path "${1#*=}")"; shift ;;
        --desktop-dir)
            [ -n "${2-}" ] || die "--desktop-dir needs a directory"
            DESKTOP_DIR="$(expand_path "$2")"; shift 2 ;;
        --desktop-dir=*)
            DESKTOP_DIR="$(expand_path "${1#*=}")"; shift ;;
        --terminal)
            [ -n "${2-}" ] || die "--terminal needs a command"
            TERM_EXEC="$2"; shift 2 ;;
        --terminal=*)
            TERM_EXEC="${1#*=}"; shift ;;
        --no-desktop)
            INSTALL_DESKTOP="false"; shift ;;
        -y|--yes)
            NON_INTERACTIVE="true"; shift ;;
        -h|--help)
            usage; exit 0 ;;
        *)
            log_error "Unknown argument: $1"
            usage
            exit 1 ;;
    esac
done

prompt_value() {
    local label="$1" default="$2" answer=""
    if [ "${NON_INTERACTIVE}" = "true" ]; then
        printf '%s' "$default"
        return 0
    fi
    printf '%b?%b %s [%b%s%b]: ' "$CYAN" "$RESET" "$label" "$DIM" "$default" "$RESET" >&2
    read -r answer || answer=""
    [ -n "$answer" ] || answer="$default"
    printf '%s' "$(expand_path "$answer")"
}

prompt_confirm() {
    local label="$1" default="$2" answer=""
    if [ "${NON_INTERACTIVE}" = "true" ]; then
        printf '%s' "$default"
        return 0
    fi
    printf '%b?%b %s [%b%s/n%b]: ' "$CYAN" "$RESET" "$label" "$DIM" "$default" "$RESET" >&2
    read -r answer || answer=""
    [ -n "$answer" ] || answer="$default"
    case "$answer" in
        [Yy]*) printf 'y' ;;
        *)     printf 'n' ;;
    esac
}

# The marker lines. Each identifies a file this installer generated, and
# ownership of a gen row is exactly "does the file still carry this line".
LAUNCHER_MARKER="# devpods launcher, generated by install.sh"
DESKTOP_MARKER="Name=Dev Containers (devpods)"
HELPER_MARKER="Uninstalling devpods..."

# Where the tools/-era install put devpods: a copy of payload/ at
# ~/Programs/devpods, or -- under --link -- a symlink to it.
OLD_PROGRAMS_DIR="${HOME}/Programs/devpods"

#------------------------------------------------------------------------------
# PAYLOAD
#
#   gen     the three files written from a heredoc here, each recognised by its
#           marker line
#   tree    the virtualenv, recognised by pyvenv.cfg
#   gen     the uninstall helper
#   app     the crash log, which this script never writes -- cli.py writes it
#           when the app falls over
#   legacy  the two files an older, tools/-era devpods installed. Declared only
#           when one of them is actually there: a row may only be claimed when
#           the package owns it, and a permanently-absent row makes --status
#           read "partially installed" forever. The repo learned that from
#           devpods' own $PATH block.
#------------------------------------------------------------------------------
build_payload() {
    PAYLOAD=(
        "gen|$LAUNCHER_MARKER|${BIN_DIR}/devpods"
        "gen|$DESKTOP_MARKER|${DESKTOP_DIR}/devpods.desktop"
        "tree|pyvenv.cfg|${APP_DIR}/venv"
        "gen|$HELPER_MARKER|${APP_DIR}/uninstall.sh"
        "app|-|${APP_DIR}/crash.log"
    )

    # cli.py's crash handler deliberately writes under $XDG_DATA_HOME/devpods
    # and NOT --app-dir, and its docstring says why: --app-dir can be
    # /opt/devpods for a system-wide install, which the user running the app
    # cannot write to. The two are the same path for a default install and
    # different for every other one, so both have to be looked at.
    XDG_CRASH_LOG="${XDG_DATA_HOME:-$HOME/.local/share}/devpods/crash.log"
    if [ "$XDG_CRASH_LOG" != "${APP_DIR}/crash.log" ]; then
        PAYLOAD+=("app|-|$XDG_CRASH_LOG")
    fi

    # The agent session's brief. `app`, like the crash log, because devpods
    # writes it at runtime rather than placing it -- so it is removed by the
    # uninstaller and left out of "installed", and a machine that has never
    # started a session still reads fully installed.
    #
    # ONLY the brief. The revisions beside it in that directory are what an
    # agent session produced, and an uninstall that removed them would remove
    # somebody's work -- the same reason this installer leaves workspaces alone.
    AGENT_BRIEF="${XDG_DATA_HOME:-$HOME/.local/share}/devpods/agent/out/CLAUDE.md"
    PAYLOAD+=("app|-|$AGENT_BRIEF")

    if [ -e "$OLD_PROGRAMS_DIR" ] || [ -L "$OLD_PROGRAMS_DIR" ]; then
        PAYLOAD+=(
            "legacy|${SCRIPT_DIR}/legacy/devpods|${OLD_PROGRAMS_DIR}/devpods"
            "legacy|${SCRIPT_DIR}/legacy/devpods.conf.example|${OLD_PROGRAMS_DIR}/devpods.conf.example"
        )
    fi
}

# Take back what the tools/-era install left at ~/Programs/devpods.
#
# This runs BEFORE the legacy payload rows, and the order is the whole point.
# `lib_remove_dir_if_ours` answers for the two shapes that install could leave:
# a directory, which it compares tree-against-tree with legacy/ and removes
# whole, and a symlink, which it recognises by readlink pointing into this repo
# -- which is why the dangling link a deleted payload/ leaves behind is still
# reclaimable. Running it after the file rows would have emptied the directory
# first, so the tree comparison would fail and it would be kept as "locally
# modified" -- by us.
#
# If the tree does NOT match (the user edited their copy), it says so and keeps
# it, and the two legacy rows then reclaim whichever single file still matches.
# Neither mechanism alone covers both cases.
#
# legacy/ holds the 0.1.0 bash devpods for exactly this comparison. It is dead
# code kept as a fingerprint, which is why it is in legacy/ rather than beside
# the package's own sources.
reclaim_old_install() {
    [ -e "$OLD_PROGRAMS_DIR" ] || [ -L "$OLD_PROGRAMS_DIR" ] || return 0
    log_info "An older devpods is installed at ${OLD_PROGRAMS_DIR}; reclaiming it"
    lib_remove_dir_if_ours "$OLD_PROGRAMS_DIR" "${SCRIPT_DIR}/legacy"
}

#------------------------------------------------------------------------------
# QUERY MODES
#
# --status and --payload answer from the payload, so they need the three paths
# and nothing else. They take them from flags or defaults and never prompt: a
# question about the machine must not ask the operator questions back. No
# banner either, for the same reason.
#------------------------------------------------------------------------------
if [ "$LIB_STATUS" -eq 1 ] || [ "$LIB_PAYLOAD" -eq 1 ]; then
    [ -n "$BIN_DIR" ]     || BIN_DIR="$DEFAULT_BIN_DIR"
    [ -n "$APP_DIR" ]     || APP_DIR="$DEFAULT_APP_DIR"
    [ -n "$DESKTOP_DIR" ] || DESKTOP_DIR="$DEFAULT_DESKTOP_DIR"
    build_payload
    lib_payload_modes ahrymx.devpods
fi

#------------------------------------------------------------------------------
# UNINSTALL
#------------------------------------------------------------------------------
if [ "$LIB_UNINSTALL" -eq 1 ]; then
    print_banner
    printf '%bUninstall devpods%b\n\n' "$BOLD" "$RESET"
    [ -z "$BIN_DIR" ]     && BIN_DIR="$(prompt_value "Launcher directory" "$DEFAULT_BIN_DIR")"
    [ -z "$APP_DIR" ]     && APP_DIR="$(prompt_value "Application directory" "$DEFAULT_APP_DIR")"
    [ -z "$DESKTOP_DIR" ] && DESKTOP_DIR="$(prompt_value "Desktop entry directory" "$DEFAULT_DESKTOP_DIR")"

    CONFIRM="$(prompt_confirm "Remove devpods?" "y")"
    if [ "$CONFIRM" != "y" ]; then
        log_warn "Uninstall canceled."
        exit 0
    fi

    echo ""
    build_payload
    reclaim_old_install
    lib_payload_remove

    # The application directory is taken apart row by row rather than rm -rf'd,
    # so anything else in it -- a note, a mistyped --app-dir pointing somewhere
    # real -- survives, and the directory goes only once it is empty.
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

#------------------------------------------------------------------------------
# INSTALL: paths
#------------------------------------------------------------------------------
print_banner

# Nothing will ask under -y, so do not tell them to press Enter. bootstrap
# always passes -y, which makes that the line almost everyone would see.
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
# Every value on these lines came from a flag or a prompt, so it goes through %s.
summary_row() { printf '  %b•%b %-22s %b%s%b\n' "$DIM" "$RESET" "$1" "$CYAN" "$2" "$RESET"; }
summary_row "Launcher:" "${BIN_DIR}/devpods"
summary_row "Virtualenv & data:" "${APP_DIR}"
if [ "${INSTALL_DESKTOP}" = "true" ]; then
    summary_row "Desktop entry:" "${DESKTOP_DIR}/devpods.desktop"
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

#------------------------------------------------------------------------------
# INSTALL: do it
#------------------------------------------------------------------------------
build_payload
reclaim_old_install

log_info "Creating directories..."
run mkdir -p "${BIN_DIR}"
run mkdir -p "${APP_DIR}"
if [ "${INSTALL_DESKTOP}" = "true" ]; then
    run mkdir -p "${DESKTOP_DIR}"
fi

VENV_PATH="${APP_DIR}/venv"

# Throw away setuptools' intermediate tree before building anything.
#
# pip builds in place, and setuptools' build_py copies a source file into
# build/lib only when the source is NEWER than the copy already there. So any
# build/lib file with a future-ish timestamp is shipped in every wheel from
# here on, whatever the source says. Not hypothetical: a harness that restored
# files with shutil.copy2 (which keeps the original mtime) left six sources
# older than their build/lib copies, and three reinstalls in a row shipped the
# stale code.
if [ "$LIB_DRY" -eq 1 ]; then
    # Said whether or not one is there. A dry run that mentions this only when
    # the tree happens to exist makes its own transcript depend on the state of
    # the checkout, and the golden trace would alternate.
    echo "  would: remove stale build tree ${SCRIPT_DIR}/build"
else
    rm -rf -- "${SCRIPT_DIR}/build" "${SCRIPT_DIR}"/*.egg-info
fi

# Building the venv is the one step a dry run cannot usefully simulate: it
# downloads, compiles, and takes a minute. Name the strategy and move on, so
# the rest of the plan still gets printed.
if [ "$LIB_DRY" -eq 1 ]; then
    if command -v uv >/dev/null 2>&1; then
        echo "  would: create virtual environment with uv at ${VENV_PATH}"
        echo "  would: uv pip install devpods from ${SCRIPT_DIR}"
    else
        echo "  would: create virtual environment with python3 -m venv at ${VENV_PATH}"
        echo "  would: pip install devpods from ${SCRIPT_DIR}"
    fi
elif command -v uv >/dev/null 2>&1; then
    log_info "Creating virtual environment using uv at ${VENV_PATH}..."
    uv venv --allow-existing "${VENV_PATH}"
    log_info "Installing devpods and its dependencies..."
    uv pip install --no-cache --python "${VENV_PATH}/bin/python" \
        --reinstall-package devpods "${SCRIPT_DIR}"
else
    log_info "Creating virtual environment using python3 -m venv at ${VENV_PATH}..."
    VENV_OUT=$(python3 -m venv "${VENV_PATH}" 2>&1) || VENV_ERR=$?

    if [ -n "${VENV_ERR:-}" ] || [ ! -f "${VENV_PATH}/bin/pip" ]; then
        rm -rf "${VENV_PATH}"
        log_error "Virtual environment creation failed."
        # A herestring, not `echo "$VENV_OUT" | grep -q`: under pipefail a
        # pipeline whose reader exits early on a match can return 141, so the
        # grep succeeding is what fails the script. lib/check.sh records the
        # measurement.
        if grep -q "ensurepip" <<< "${VENV_OUT}"; then
            log_warn "python3-venv is missing ensurepip on Debian/Ubuntu."
            log_info "Install it with: sudo apt install python3-venv"
        else
            echo "${VENV_OUT}"
        fi
        exit 1
    fi

    log_info "Upgrading pip and installing devpods..."
    "${VENV_PATH}/bin/pip" install -q --upgrade pip
    "${VENV_PATH}/bin/pip" install --no-cache-dir -q --force-reinstall --no-deps "${SCRIPT_DIR}"
    "${VENV_PATH}/bin/pip" install --no-cache-dir -q "${SCRIPT_DIR}"
fi

#------------------------------------------------------------------------------
# LAUNCHER
#------------------------------------------------------------------------------
LAUNCHER_PATH="${BIN_DIR}/devpods"
log_info "Creating launcher at ${LAUNCHER_PATH}..."

# `exec`, deliberately: devpods replaces itself with `podman run` when you
# confirm a launch, so this process must not be sitting between your shell and
# the container holding a wrapper open. That also means there is no exit code to
# inspect afterwards on a successful launch -- the crash-report branch below is
# reachable only when devpods itself fails before exec'ing, which is exactly
# when a report exists to print.
write_file "${LAUNCHER_PATH}" "${LAUNCHER_MARKER}" << LAUNCHER_EOF
#!/usr/bin/env bash
${LAUNCHER_MARKER}
if [ ! -x "${VENV_PATH}/bin/devpods" ]; then
    echo "devpods: ${VENV_PATH} is missing or incomplete; reinstall devpods." >&2
    exit 1
fi
exec "${VENV_PATH}/bin/devpods" "\$@"
LAUNCHER_EOF

run chmod +x "${LAUNCHER_PATH}"
[ "$LIB_DRY" -eq 1 ] || log_success "Launcher created: ${LAUNCHER_PATH}"

#------------------------------------------------------------------------------
# DESKTOP ENTRY
#------------------------------------------------------------------------------
if [ "${INSTALL_DESKTOP}" = "true" ]; then
    DESKTOP_PATH="${DESKTOP_DIR}/devpods.desktop"
    log_info "Creating desktop entry at ${DESKTOP_PATH}..."

    write_file "${DESKTOP_PATH}" "${DESKTOP_MARKER}" << DESKTOP_EOF
[Desktop Entry]
${DESKTOP_MARKER}
GenericName=Development Containers
Comment=Launch and manage rootless Podman development environments
Exec=${TERM_EXEC} ${LAUNCHER_PATH}
Icon=utilities-terminal
Terminal=false
Type=Application
Categories=Development;System;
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

#------------------------------------------------------------------------------
# UNINSTALL HELPER
#------------------------------------------------------------------------------
UNINSTALL_HELPER="${APP_DIR}/uninstall.sh"

# With --no-desktop there is no DESKTOP_DIR, and rendering the helper with the
# desktop lines anyway would print a line about a file in / that this installer
# has never been near. Interpolated in, or left out.
if [ -n "${DESKTOP_DIR}" ]; then
    DESKTOP_LINES="remove_generated \"${DESKTOP_DIR}/devpods.desktop\" \"${DESKTOP_MARKER}\" \"desktop entry\""
    DESKTOP_DB_LINES="if command -v update-desktop-database >/dev/null 2>&1; then
    update-desktop-database \"${DESKTOP_DIR}\" 2>/dev/null || true
fi
"
else
    DESKTOP_LINES=""
    DESKTOP_DB_LINES=""
fi

# This helper exists so devpods can be removed without the checkout, so it
# cannot source lib/common.sh. It therefore carries its own copy of the
# ownership policy from the uninstall block above, and the two must agree:
# remove only what carries our marker, take the app directory apart rather than
# rm -rf it, and remove the directory itself only once it is empty.
#
# It deliberately says nothing about ~/Programs/devpods: reclaiming that needs
# the legacy/ tree to compare against, which lives in the checkout this helper
# exists to do without.
write_file "${UNINSTALL_HELPER}" "${HELPER_MARKER}" << UNINSTALL_EOF
#!/usr/bin/env bash
# devpods uninstall helper, generated by install.sh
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
XDG_CRASH_LOG="\${XDG_DATA_HOME:-\$HOME/.local/share}/devpods/crash.log"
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

echo "devpods uninstalled."
UNINSTALL_EOF
run chmod +x "${UNINSTALL_HELPER}"

#------------------------------------------------------------------------------
# POST-INSTALL
#------------------------------------------------------------------------------
echo ""
if [ "$LIB_DRY" -eq 1 ]; then
    log_success "Dry run complete -- nothing was written."
else
    log_success "devpods installed."
fi
echo ""

# Verify the launcher. Skipped on a dry run: it was not written, and running a
# leftover one from an earlier install would be a real side effect in a mode
# that promises none. --version is the only safe probe -- it neither reads the
# machine nor opens the TUI.
if [ "$LIB_DRY" -eq 0 ] && "${LAUNCHER_PATH}" --version >/dev/null 2>&1; then
    log_success "Verified: ${LAUNCHER_PATH} runs."
fi

if [ "$LIB_DRY" -eq 0 ] && ! command -v podman >/dev/null 2>&1; then
    log_warn "podman is not installed, so devpods cannot build or run anything yet."
    log_info "Install it with: sudo apt install podman"
fi

case ":${PATH}:" in
    *:"${BIN_DIR}":*)
        log_info "Run '$(emph devpods)' from any terminal."
        ;;
    *)
        log_warn "Note: $(emph "$BIN_DIR") is not in your current PATH."
        printf '  Add it to your shell configuration (e.g. %b~/.bashrc%b):\n' "$CYAN" "$RESET"
        # $PATH is literal here: it is the line the user is being told to paste.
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
