#!/usr/bin/env bash
#
# lib/install-tool.sh -- the installer every package under tools/ shares.
# Source it from tools/<name>/install.sh; do not run it.
#
#   TOOL_DIR="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)"
#   . "$REPO_ROOT/lib/install-tool.sh"
#
# A tool is not installed in the sense the rest of this repo means: nothing is
# put on $PATH, no desktop entry is written, no config is merged. Its directory
# is copied to ~/Programs/<subject>/ and you invoke it from a terminal when you
# want it. That is the whole contract, which is why it can be one file instead
# of one installer per tool.
#
# THE RULE: `payload/` is what lands in ~/Programs/<subject>/.
#
# Everything else in a tool's directory -- install.sh, check.sh, package.meta,
# README.md, tests/ -- is this repo's plumbing and stays here. The split is a
# directory rather than an exclude list because the `dir` payload kind proves
# ownership by comparing the whole tree against its source (lib/common.sh), and
# a filter would mean the thing compared was never the thing copied.
#
# THE NAME: the subdomain is repo-internal.
#
# tools/ahrymx.devpods installs to ~/Programs/devpods, not
# ~/Programs/ahrymx.devpods. `ahrymx.` distinguishes our variant from upstream
# *inside this repo*, where both can be named; in the user's own home there is
# no upstream devpods to be confused with, and the prefix would be noise in a
# path they type by hand.

set -euo pipefail

[ -n "${TOOL_DIR:-}" ] || { printf 'install-tool.sh: TOOL_DIR is not set\n' >&2; exit 1; }

TOOL_NAME="$(basename -- "$TOOL_DIR")"   # ahrymx.devpods
TOOL_SUBJECT="${TOOL_NAME#*.}"           # devpods

REPO_ROOT="$TOOL_DIR"
while [ "$REPO_ROOT" != / ] && [ ! -f "$REPO_ROOT/lib/common.sh" ]; do
    REPO_ROOT="$(dirname -- "$REPO_ROOT")"
done
if [ ! -f "$REPO_ROOT/lib/common.sh" ]; then
    printf 'error: cannot find lib/common.sh above %s\n' "$TOOL_DIR" >&2
    exit 1
fi

# Copy, not link, is the default: a tool in ~/Programs is meant to keep working
# when the checkout moves or goes away. --link is still offered because editing
# a tool you use every day is the one case where pointing back here is what you
# want, and the `dir` payload kind already implements both halves.
LIB_MODE="${LIB_MODE:-copy}"

# shellcheck source=lib/common.sh
. "$REPO_ROOT/lib/common.sh"

lib_set_owner_root "$REPO_ROOT"

programs_dir="${PROGRAMS_DIR:-$HOME/Programs}"

usage() {
    cat <<-EOF
	$TOOL_NAME installer (shared: lib/install-tool.sh)

	  ./install.sh                     copy into \$HOME/Programs/$TOOL_SUBJECT
	  ./install.sh --copy              copy (default)
	  ./install.sh --link              symlink back into this checkout instead
	  ./install.sh --dry-run           preview actions without modifying anything
	  ./install.sh --uninstall         remove what this script created
	  ./install.sh --programs-dir DIR  install under DIR instead of ~/Programs
	  ./install.sh --status            report whether each destination is installed
	  ./install.sh --payload           list what this package would place
	  ./install.sh -h|--help           this

	Nothing is added to \$PATH and no launcher is written: invoke the tool at
	\$HOME/Programs/$TOOL_SUBJECT when you want it.

	Existing files are backed up to <name>.bak.<timestamp> before replacement.
	EOF
}

lib_parse_common_args "$@"
set -- "${LIB_ARGS_REST[@]}"

while [ $# -gt 0 ]; do
    case "$1" in
        --programs-dir)   programs_dir="${2-}"; [ -n "$programs_dir" ] || die "--programs-dir needs a directory"; shift ;;
        --programs-dir=*) programs_dir="${1#*=}" ;;
        -h|--help)        usage; exit 0 ;;
        *)                printf 'unknown option: %s\n\n' "$1" >&2; usage >&2; exit 2 ;;
    esac
    shift
done

[ -d "$TOOL_DIR/payload" ] || die "$TOOL_NAME has no payload/ directory to install"

TARGET="$programs_dir/$TOOL_SUBJECT"

# ==============================================================================
# What this package owns
#
# One row, for every tool there will ever be. The whole reason tools/ costs
# almost no code is that `dir` already carries ownership, backup, --status and
# removal for exactly this shape.
# ==============================================================================
PAYLOAD=("dir|$TOOL_DIR/payload|$TARGET")

lib_payload_modes "$TOOL_NAME"

if [ "$LIB_UNINSTALL" -eq 1 ]; then
    say "Uninstalling $TOOL_NAME from $TARGET..."
    lib_payload_remove
    lib_report_removal
    exit 0
fi

say "Installing $TOOL_NAME (mode: $LIB_MODE)..."
run mkdir -p -- "$programs_dir"

lib_payload_install

say "$TOOL_NAME installed at: $TARGET"
say "Not on \$PATH by design -- run it from there when you need it."
