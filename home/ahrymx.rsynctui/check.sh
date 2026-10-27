#!/usr/bin/env bash
#
# rsynctui -- verify the package before a virtualenv has to.
#
#   ./check.sh            run every check
#   ./check.sh --quiet    report problems only
#
# Deliberately not `set -e`: every check runs, and the exit status is the
# summary rather than whichever check tripped first.

set -uo pipefail

HERE="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)"
cd -- "$HERE" || exit 1

REPO="$HERE"
while [ "$REPO" != / ] && [ ! -f "$REPO/lib/check.sh" ]; do
    REPO="$(dirname -- "$REPO")"
done
if [ ! -f "$REPO/lib/check.sh" ]; then
    printf 'error: cannot find lib/check.sh above %s\n' "$HERE" >&2
    exit 1
fi
# shellcheck source-path=SCRIPTDIR/../..
# shellcheck source=lib/check.sh
. "$REPO/lib/check.sh"

chk_parse_args "$@"

say "rsynctui -- checking files in $HERE"

head_ "Required files:"
chk_file "pyproject.toml"
chk_file "MANIFEST.in"
chk_file "package.meta"
chk_file "README.md"
chk_file "rsynctui.desktop"
chk_exec "install.sh"
chk_exec "rsynctui-run"
chk_exec "check.sh"

head_ "Shell scripts:"
chk_bash_syntax "install.sh"
chk_bash_syntax "rsynctui-run"
chk_bash_syntax "check.sh"

head_ "TOML & Packaging:"
chk_toml "pyproject.toml"

if grep -qF '*.tcss' MANIFEST.in && grep -qF '*.tcss' pyproject.toml; then
    ok ".tcss stylesheet is listed in both MANIFEST.in and pyproject.toml"
else
    bad ".tcss stylesheet must be listed in both MANIFEST.in and pyproject.toml"
fi

if grep -qF 'lib_set_owner_root' install.sh; then
    ok "install.sh sets owner root"
else
    bad "install.sh is missing lib_set_owner_root"
fi

head_ "Python sources:"
while IFS= read -r pyfile; do
    [ -n "$pyfile" ] || continue
    chk_python_syntax "$pyfile"
done < <(find rsynctui tests -name '*.py' 2>/dev/null | sort)

head_ "Stylesheet:"
chk_file "rsynctui/ui/styles/rsynctui.tcss"
if [ -f "rsynctui/ui/styles/rsynctui.tcss" ]; then
    open_braces=$(tr -cd '{' < "rsynctui/ui/styles/rsynctui.tcss" | wc -c)
    close_braces=$(tr -cd '}' < "rsynctui/ui/styles/rsynctui.tcss" | wc -c)
    if [ "$open_braces" -eq "$close_braces" ] && [ "$open_braces" -gt 0 ]; then
        ok "rsynctui.tcss braces are balanced ($open_braces blocks)"
    else
        bad "rsynctui.tcss has unbalanced braces ($open_braces '{' vs $close_braces '}')"
    fi
fi

head_ "System tools:"
if command -v rsync >/dev/null 2>&1; then
    ok "rsync is installed"
else
    warn "rsync is not installed (transfers require rsync)"
fi

chk_summary
