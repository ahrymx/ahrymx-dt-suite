#!/usr/bin/env bash
# =============================================================================
# devpods Installer
# Installs the devpods executable and configures the user's PATH
#
#   ./install.sh                 copy devpods into ~/.local/bin
#   ./install.sh -s|--symlink    symlink it instead
#   ./install.sh -n|--dry-run    print what would happen, touch nothing
#   ./install.sh -u|--uninstall  remove the binary and the PATH line
#   ./install.sh -b|--bin-dir D  install somewhere else
#   ./install.sh --status        report whether each destination is installed
#   ./install.sh --payload       list what this package would place
# =============================================================================
set -euo pipefail

SCRIPT_DIR="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)"
SOURCE_BIN="$SCRIPT_DIR/devpods"

# Walk up for the shared library rather than assuming a depth, so this keeps
# working if the package moves. Runs standalone; bootstrap is not required.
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

# devpods ships one executable and copies it by default, so a stale copy is
# never mistaken for a link of ours.
LIB_MODE="copy"
lib_set_owner_root "$REPO_ROOT"
# shellcheck disable=SC2034  # read by lib/common.sh, which shellcheck cannot follow
LIB_REPLACE_OWNED_LINKS=1

# The name of our managed block in the user's shell rc.
BLOCK_NAME=devpods

# Whether to touch the shell rc at all. Distro packaging (make install with
# DESTDIR) must not write into whichever home the build happens to run as.
manage_path=1

# Target installation directory. INSTALL_DIR is honoured for compatibility.
DEFAULT_BIN_DIR="$HOME/.local/bin"
INSTALL_DIR="${INSTALL_DIR:-$DEFAULT_BIN_DIR}"
INSTALL_DIR="${INSTALL_DIR/#\~/$HOME}"

usage() {
    cat <<-EOF
	devpods installer

	USAGE:
	  ./install.sh [OPTIONS]

	DESCRIPTION:
	  Installs the devpods CLI launcher into your user binary directory
	  (default: ~/.local/bin) and, if that directory is not already on your
	  \$PATH, adds it via a managed block in your shell rc (~/.bashrc,
	  ~/.zshrc or ~/.profile). --uninstall removes both.

	OPTIONS:
	  -s, --symlink        Symlink to the repository script instead of copying
	  -b, --bin-dir DIR    Custom installation directory (default: ~/.local/bin)
	  -n, --dry-run        Print what would happen, change nothing
	      --no-path        Do not touch the shell rc (for distro packaging)
	  -u, --uninstall      Remove devpods and the PATH line it added
	      --status         Report whether each destination is installed
	      --payload        List what this package would place
	  -h, --help           Show this help message
	EOF
    exit 0
}

# -----------------------------------------------------------------------------
# Parse Options
#
# The short forms are what the test suite and the README use, so the shared
# parser runs first for the long forms and the short ones are handled here.
# -----------------------------------------------------------------------------
lib_parse_common_args "$@"
set -- "${LIB_ARGS_REST[@]}"

while [ $# -gt 0 ]; do
    case "$1" in
        -s|--symlink) LIB_MODE="link" ;;
        -n)           LIB_DRY=1 ;;
        -u)           LIB_UNINSTALL=1 ;;
        -b|--bin-dir)
            [ -n "${2:-}" ] || die "Missing directory argument for $1"
            INSTALL_DIR="${2/#\~/$HOME}"
            shift
            ;;
        --bin-dir=*)
            INSTALL_DIR="${1#*=}"
            INSTALL_DIR="${INSTALL_DIR/#\~/$HOME}"
            ;;
        --no-path) manage_path=0 ;;
        -h|--help) usage ;;
        *)
            printf 'error: unknown option: %s\n' "$1" >&2
            printf "Run './install.sh --help' for usage.\n" >&2
            exit 1
            ;;
    esac
    shift
done

NORM_INSTALL_DIR="${INSTALL_DIR%/}"
TARGET_BIN="$NORM_INSTALL_DIR/devpods"

# -----------------------------------------------------------------------------
# Which shell rc to touch
# -----------------------------------------------------------------------------
detect_shell_rc() {
    local shell_name
    shell_name="$(basename -- "${SHELL:-bash}")"

    case "$shell_name" in
        zsh)
            if [ -f "$HOME/.zshrc" ]; then echo "$HOME/.zshrc"
            elif [ -f "$HOME/.zprofile" ]; then echo "$HOME/.zprofile"
            else echo "$HOME/.zshrc"; fi
            ;;
        bash)
            if [ -f "$HOME/.bashrc" ]; then echo "$HOME/.bashrc"
            elif [ -f "$HOME/.bash_profile" ]; then echo "$HOME/.bash_profile"
            elif [ -f "$HOME/.profile" ]; then echo "$HOME/.profile"
            else echo "$HOME/.bashrc"; fi
            ;;
        *)
            if [ -f "$HOME/.profile" ]; then echo "$HOME/.profile"
            elif [ -f "$HOME/.bashrc" ]; then echo "$HOME/.bashrc"
            else echo "$HOME/.profile"; fi
            ;;
    esac
}

is_dir_in_path() {
    local dir="${1%/}"
    case ":$PATH:" in
        *":$dir:"*) return 0 ;;
        *) return 1 ;;
    esac
}

# Earlier versions appended two bare lines with no way to find them again, so
# --uninstall could not undo them. Clean those up wherever we see them.
#
# Sets LEGACY_PATH_REMOVED, which the install path needs rather than wants:
# those lines are usually the reason the install directory is already on $PATH,
# so taking them out without putting the managed block in their place would
# leave the directory off it at the next login.
LEGACY_PATH_MARKER='# Added by devpods installer'

# The question on its own, because the payload asks it too: whether we claim a
# block row depends on whether there is an older install to convert, and that
# has to be answerable without writing anything.
rc_has_legacy_path_lines() {
    local rc="$1"
    [ -f "$rc" ] && grep -qxF -- "$LEGACY_PATH_MARKER" "$rc"
}

LEGACY_PATH_REMOVED=0
remove_legacy_path_lines() {
    local rc="$1"
    rc_has_legacy_path_lines "$rc" || return 0

    LEGACY_PATH_REMOVED=1
    if [ "$LIB_DRY" -eq 1 ]; then
        say "  would: remove the pre-managed-block PATH lines from $rc"
        return 0
    fi
    lib_backup_copy "$rc"
    local tmp="$rc.devpods-tmp.$$"
    awk '
        $0 == marker { skip = 1; next }
        skip && $0 ~ /^export PATH=/ { skip = 0; next }
        { skip = 0; print }
    ' marker="$LEGACY_PATH_MARKER" "$rc" > "$tmp"
    mv -- "$tmp" "$rc"
    say "  removed the pre-managed-block PATH lines from $rc"
}

# -----------------------------------------------------------------------------
# What this package owns
#
# One executable, plus a managed block in whichever shell rc detect_shell_rc
# picks. The rc row is conditional on --no-path, and correctly so: with
# --no-path this package owns nothing in the rc, so there is nothing for
# uninstall to take out and nothing for --status to report.
#
# RC_FILE is resolved here rather than in each branch, so both halves ask the
# same question. detect_shell_rc only stats files and nothing has been written
# yet, so hoisting it changes no answer.
#
# remove_legacy_path_lines is not a row, for the same reason kitty-plugins'
# equivalent is not: it is a text fixup inside the user's file, applied on both
# install and uninstall, and the awk is the whole of it.
# -----------------------------------------------------------------------------
RC_FILE=""
PAYLOAD=("file|$SOURCE_BIN|$TARGET_BIN")
if [ "$manage_path" -eq 1 ]; then
    RC_FILE="$(detect_shell_rc)"
    # Claimed only when there is a block to own. Debian's own ~/.profile puts
    # ~/.local/bin on $PATH when it exists, so on a stock machine the install
    # below correctly writes nothing -- and a row declared anyway made
    # --status report devpods "partially installed" for a block that was never
    # meant to exist, forever, with nothing a re-run could do about it.
    #
    # The three reasons to claim it: we already wrote one (so --uninstall can
    # take it back out), an older version's unnamed lines are there to convert,
    # or the directory is genuinely off $PATH and the install is about to put
    # it on. Every case the install writes in is one of these, so the payload
    # never understates what we own either.
    if lib_block_present "$BLOCK_NAME" "$RC_FILE" \
        || rc_has_legacy_path_lines "$RC_FILE" \
        || ! is_dir_in_path "$NORM_INSTALL_DIR"; then
        PAYLOAD+=("block|$BLOCK_NAME|$RC_FILE")
    fi
fi

lib_payload_modes devpods

# -----------------------------------------------------------------------------
# Uninstall Mode
# -----------------------------------------------------------------------------
if [ "$LIB_UNINSTALL" -eq 1 ]; then
    say "Uninstalling devpods from $NORM_INSTALL_DIR..."

    # Said before the payload is walked, because lib_payload_remove is silent
    # about a destination that was never there, and this is worth saying.
    if [ ! -e "$TARGET_BIN" ] && [ ! -L "$TARGET_BIN" ]; then
        warn "devpods was not found in $NORM_INSTALL_DIR"
    fi

    # The old installer never undid its own PATH edit.
    lib_payload_remove
    if [ "$manage_path" -eq 1 ]; then
        remove_legacy_path_lines "$RC_FILE"
    fi

    lib_report_removal
    exit 0
fi

# -----------------------------------------------------------------------------
# Verification of Source Binary
# -----------------------------------------------------------------------------
[ -f "$SOURCE_BIN" ] || die "devpods binary not found at: $SOURCE_BIN"

say "Installing devpods..."
if [ "$LIB_DRY" -eq 1 ]; then
    say "(dry run — nothing will be written)"
fi

run chmod +x "$SOURCE_BIN"
run mkdir -p -- "$NORM_INSTALL_DIR"

lib_payload_install
run chmod 0755 "$TARGET_BIN"

# -----------------------------------------------------------------------------
# Configure the user's PATH
# -----------------------------------------------------------------------------
if [ "$manage_path" -eq 0 ]; then
    say "  leaving \$PATH alone (--no-path)"
else
    # Before the test below, not after it: on a machine installed by an older
    # version those lines are what put the directory on $PATH, so the test
    # would say "already there", write no block, and leave the install
    # half-migrated -- the shape --status calls partial. Running this on the
    # way in is also what the comment on the payload above promises.
    remove_legacy_path_lines "$RC_FILE"

    if [ "$LEGACY_PATH_REMOVED" -eq 0 ] && is_dir_in_path "$NORM_INSTALL_DIR"; then
        say "  $NORM_INSTALL_DIR is already on your \$PATH"
    else
        lib_block_install "$BLOCK_NAME" "$RC_FILE" "export PATH=\"$NORM_INSTALL_DIR:\$PATH\""
        say "  to activate in this terminal: source $RC_FILE"
    fi
fi

# -----------------------------------------------------------------------------
# Dependency Health Check
# -----------------------------------------------------------------------------
say "Dependencies:"
missing=0
need_cmd podman "required; see https://podman.io/docs/installation" || missing=$((missing + 1))
need_cmd fzf    "required for the interactive menus; see https://github.com/junegunn/fzf#installation" || missing=$((missing + 1))
# A bare "Dependencies:" with nothing under it reads as a section that got cut
# off, not as good news. Say the good news.
if [ "$missing" -eq 0 ]; then
    say "  all required dependencies present"
fi

say "devpods installation complete!"
say "Try running: devpods --help"
