#!/usr/bin/env bash
#
# check.sh -- verify this tool's own files, on the shared reporting contract.
#
# A tool has no install logic of its own to check (lib/install-tool.sh is
# checked once, by lib/tests/test_install_tool.sh), so what is left is whether
# the payload is actually there and whether the page is self-contained. The
# second is the one worth checking: this page is opened from a file:// URL with
# no network, so a remote <script> or <link> would leave it silently broken.

set -uo pipefail

HERE="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)"
cd -- "$HERE" || exit 1

REPO_ROOT="$HERE"
while [ "$REPO_ROOT" != / ] && [ ! -f "$REPO_ROOT/lib/check.sh" ]; do
    REPO_ROOT="$(dirname -- "$REPO_ROOT")"
done
# shellcheck source-path=SCRIPTDIR/../..
# shellcheck source=lib/check.sh
. "$REPO_ROOT/lib/check.sh"

chk_parse_args "$@"

PAGE=payload/nftables-generator.html

chk_file install.sh
chk_file package.meta
chk_file "$PAGE"
chk_exec install.sh
chk_bash_syntax install.sh

# Self-contained: no external resource this page could fail to load offline.
#
# Split by consequence rather than lumped together. A remote <script> is fatal
# -- the page is opened from a file:// URL with no network, and a generator
# whose logic never arrives silently produces nothing. A remote stylesheet or
# font is cosmetic: the fallback stack renders, it just renders plainer. One
# verdict for both would either excuse a broken tool or fail a working one.
bad_remote="$(grep -nEo '<script[^>]+src="https?://[^"]*"' "$PAGE" || true)"
if [ -z "$bad_remote" ]; then
    ok "$PAGE loads no remote scripts"
else
    bad "$PAGE loads remote scripts, which will not arrive from file://:"
    printf '%s\n' "$bad_remote" | sed 's/^/      /'
fi

soft_remote="$(grep -nEo '<link[^>]+href="https?://[^"]*"' "$PAGE" || true)"
if [ -z "$soft_remote" ]; then
    ok "$PAGE loads no remote stylesheets"
else
    warn "$PAGE loads remote stylesheets; offline it falls back to local fonts:"
    printf '%s\n' "$soft_remote" | sed 's/^/      /'
fi

# The page is the whole tool; an empty one would install cleanly and do nothing.
if [ -s "$PAGE" ] && grep -qi '<html' "$PAGE"; then
    ok "$PAGE looks like an HTML document"
else
    bad "$PAGE is empty or not HTML"
fi

chk_summary
