#!/usr/bin/env bash
#
# ahrymx.nftables-generator -- installed by the shared tools installer.
#
# Everything this does lives in lib/install-tool.sh: payload/ is copied to
# ~/Programs/nftables-generator and nothing is put on $PATH. This file exists
# so the tool stays independently installable (cd here and run it) and so
# package.meta's `install: install.sh` means the same thing in every scope.
set -euo pipefail

TOOL_DIR="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)"

REPO_ROOT="$TOOL_DIR"
while [ "$REPO_ROOT" != / ] && [ ! -f "$REPO_ROOT/lib/install-tool.sh" ]; do
    REPO_ROOT="$(dirname -- "$REPO_ROOT")"
done
if [ ! -f "$REPO_ROOT/lib/install-tool.sh" ]; then
    printf 'error: cannot find lib/install-tool.sh above %s\n' "$TOOL_DIR" >&2
    exit 1
fi

# shellcheck source-path=SCRIPTDIR/../..
# shellcheck source=lib/install-tool.sh
. "$REPO_ROOT/lib/install-tool.sh"
