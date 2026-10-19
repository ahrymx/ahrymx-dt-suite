#!/usr/bin/env bash
#
# ahrymx.devpods -- installed by the shared tools installer.
#
# Everything this does lives in lib/install-tool.sh: payload/ is copied to
# ~/Programs/devpods and nothing is put on $PATH. This file exists so the tool
# stays independently installable (cd here and run it) and so package.meta's
# `install: install.sh` means the same thing in every scope.
#
# It used to be a 400-line installer that put devpods on $PATH via a managed
# ~/.bashrc block. tools/ is the scope for things you copy and invoke by hand,
# so that whole mechanism -- and the eight tests that held it -- went with it.
# `git log` has them if the PATH block is ever wanted back.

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
