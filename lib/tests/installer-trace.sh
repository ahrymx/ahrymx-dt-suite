#!/usr/bin/env bash
#
# Emit a normalised, reproducible trace of what a package's installer does.
#
#   lib/tests/installer-trace.sh <package> [scratch_dir]
#
# The trace has four sections:
#
#   DRYRUN     the --dry-run transcript, if the installer supports one
#   INSTALL    the filesystem, after one install
#   REINSTALL  the filesystem, after a second identical install
#   UNINSTALL  the filesystem, after --uninstall
#
# REINSTALL exists to pin down idempotency: an installer that backs up a
# destination it has already written leaves a fresh <name>.bak.<timestamp>
# behind on every run, and the only way to see that is to run it twice.
#
# Absolute paths and timestamps are rewritten to placeholders so two runs on
# two machines compare equal.

set -uo pipefail

REPO="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/../.." && pwd)"
pkg=${1:?usage: installer-trace.sh <package> [scratch_dir]}
scratch=${2:-$(mktemp -d)}

PKG_DIR="$REPO/packages/$pkg"
[ -d "$PKG_DIR" ] || { printf 'no such package: %s\n' "$pkg" >&2; exit 2; }

# ---------------------------------------------------------------------------
# Normalisation: the scratch root, the repo root and backup timestamps all
# vary between runs and must not appear in a golden file.
# ---------------------------------------------------------------------------
normalise() {
    sed -e "s|$scratch|@SCRATCH@|g" \
        -e "s|$REPO|@REPO@|g" \
        -e 's|\.bak\.[0-9]\{8\}-[0-9]\{6\}|.bak.@STAMP@|g' \
        -e 's|[0-9]\{8\}-[0-9]\{6\}|@STAMP@|g'
}

# A stable picture of a directory tree: type, path, and symlink target.
snapshot() {
    if [ ! -d "$1" ]; then
        printf '  (nothing)\n'
        return
    fi
    find "$1" -mindepth 1 \( -type f -o -type d -o -type l \) \
        -printf '%y %p -> %l\n' 2>/dev/null \
        | sed 's/ -> $//' \
        | normalise \
        | LC_ALL=C sort
}

# ---------------------------------------------------------------------------
# Per-package invocation. Each case sets:
#   INSTALL_ARGS / UNINSTALL_ARGS  flags for this installer's spelling
#   SUPPORTS_DRYRUN / SUPPORTS_UNINSTALL
#   TRACE_DIRS                     the directories worth snapshotting
# ---------------------------------------------------------------------------
HOME_DIR="$scratch/home"
mkdir -p "$HOME_DIR"

SUPPORTS_DRYRUN=1
SUPPORTS_UNINSTALL=1
UNINSTALL_ARGS=(--uninstall)

case "$pkg" in
    ahrymx.yazi)
        INSTALL_ARGS=(--target "$scratch/config/yazi")
        UNINSTALL_ARGS=(--uninstall --target "$scratch/config/yazi")
        TRACE_DIRS=("$scratch/config")
        ;;
    waybar)
        INSTALL_ARGS=(--target "$scratch/config/waybar" --bin-dir "$scratch/bin")
        UNINSTALL_ARGS=(--uninstall --target "$scratch/config/waybar" --bin-dir "$scratch/bin")
        TRACE_DIRS=("$scratch/config" "$scratch/bin")
        ;;
    wf-record-yad)
        INSTALL_ARGS=(--bin-dir "$scratch/bin" --desktop-dir "$scratch/applications")
        UNINSTALL_ARGS=(--uninstall --bin-dir "$scratch/bin" --desktop-dir "$scratch/applications")
        TRACE_DIRS=("$scratch/bin" "$scratch/applications")
        ;;
    devpods)
        # No --dry-run. Edits a shell rc file, so it needs a scratch HOME.
        INSTALL_ARGS=(--bin-dir "$scratch/bin")
        UNINSTALL_ARGS=(--uninstall --bin-dir "$scratch/bin")
        SUPPORTS_DRYRUN=0
        TRACE_DIRS=("$scratch/bin" "$HOME_DIR")
        ;;
    kitty-plugins)
        # No flags at all today: target comes from the environment, and there
        # is no dry-run and no uninstall. Both become intended additions later.
        INSTALL_ARGS=()
        SUPPORTS_DRYRUN=0
        SUPPORTS_UNINSTALL=0
        TRACE_DIRS=("$scratch/config")
        ;;
    settuings)
        # Deliberately not traced: its installer builds a Python venv, which is
        # slow, needs the network, and is not what this harness is guarding.
        printf 'PACKAGE %s\nNOT-TRACED builds a venv; see lib/tests/README.md\n' "$pkg"
        exit 0
        ;;
    *)
        printf 'no trace recipe for package: %s\n' "$pkg" >&2
        exit 2
        ;;
esac

run_installer() {
    env -i \
        PATH="/usr/local/bin:/usr/bin:/bin" \
        HOME="$HOME_DIR" \
        XDG_CONFIG_HOME="$scratch/config" \
        XDG_DATA_HOME="$scratch/data" \
        XDG_STATE_HOME="$scratch/state" \
        KITTY_CONFIG_DIRECTORY="$scratch/config/kitty" \
        TERM=dumb NO_COLOR=1 \
        bash "$PKG_DIR/install.sh" "$@" 2>&1
}

snapshot_all() {
    local d
    for d in "${TRACE_DIRS[@]}"; do
        printf '  [%s]\n' "$(printf '%s' "$d" | normalise)"
        snapshot "$d" | sed 's/^/    /'
    done
}

printf 'PACKAGE %s\n' "$pkg"

printf '\n== DRYRUN ==\n'
if [ "$SUPPORTS_DRYRUN" -eq 1 ]; then
    run_installer --dry-run "${INSTALL_ARGS[@]}" | normalise | sed 's/^/  /'
    printf '  [filesystem after dry-run]\n'
    snapshot_all | sed 's/^/  /'
else
    printf '  UNSUPPORTED\n'
fi

printf '\n== INSTALL ==\n'
run_installer "${INSTALL_ARGS[@]}" >/dev/null 2>&1
snapshot_all

printf '\n== REINSTALL ==\n'
run_installer "${INSTALL_ARGS[@]}" >/dev/null 2>&1
snapshot_all

printf '\n== UNINSTALL ==\n'
if [ "$SUPPORTS_UNINSTALL" -eq 1 ]; then
    run_installer "${UNINSTALL_ARGS[@]}" >/dev/null 2>&1
    snapshot_all
else
    printf '  UNSUPPORTED\n'
fi
