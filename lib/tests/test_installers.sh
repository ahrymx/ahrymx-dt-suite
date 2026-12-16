#!/usr/bin/env bash
#
# Differential test: every installer must behave exactly as it did before the
# shared library existed.
#
#   lib/tests/test_installers.sh            compare against the golden traces
#   lib/tests/test_installers.sh --update   re-record the goldens
#   lib/tests/test_installers.sh <pkg>...   only these packages
#
# Re-record ONLY for a change you meant to make, and say in the commit message
# which lines moved and why. The whole value of this harness is that an
# unexplained diff is a regression.

set -uo pipefail

HERE="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)"
GOLDEN="$HERE/golden"
TRACE="$HERE/installer-trace.sh"

ALL=(ahrymx.yazi ahrymx.waybar ahrymx.sway ahrymx.wf-record-yad ahrymx.devpods ahrymx.flatpaks ahrymx.kitty-plugins ahrymx.usb-notify ahrymx.settuings ahrymx.nftables-generator)

update=0
pkgs=()
for arg in "$@"; do
    case "$arg" in
        --update) update=1 ;;
        -h|--help) sed -n '2,14p' "${BASH_SOURCE[0]}" | sed 's/^# \{0,1\}//'; exit 0 ;;
        -*) printf 'unknown option: %s\n' "$arg" >&2; exit 2 ;;
        *) pkgs+=("$arg") ;;
    esac
done
[ "${#pkgs[@]}" -gt 0 ] || pkgs=("${ALL[@]}")

mkdir -p "$GOLDEN"
fail=0

for pkg in "${pkgs[@]}"; do
    golden="$GOLDEN/$pkg.trace"
    actual="$(mktemp)"

    if ! bash "$TRACE" "$pkg" > "$actual" 2>&1; then
        printf '  ERROR  %-16s trace script failed\n' "$pkg"
        sed 's/^/           /' "$actual"
        fail=$((fail + 1))
        rm -f "$actual"
        continue
    fi

    if [ "$update" -eq 1 ]; then
        if [ -f "$golden" ] && cmp -s "$actual" "$golden"; then
            printf '  same   %-16s\n' "$pkg"
        else
            cp "$actual" "$golden"
            printf '  RECORD %-16s\n' "$pkg"
        fi
    elif [ ! -f "$golden" ]; then
        printf '  MISSING %-15s no golden; run with --update\n' "$pkg"
        fail=$((fail + 1))
    elif cmp -s "$actual" "$golden"; then
        printf '  ok     %-16s\n' "$pkg"
    else
        printf '  FAIL   %-16s behaviour changed:\n' "$pkg"
        diff -u "$golden" "$actual" | sed 's/^/           /' | head -60
        fail=$((fail + 1))
    fi
    rm -f "$actual"
done

printf '\n'
if [ "$fail" -eq 0 ]; then
    printf 'installer traces: all %d match\n' "${#pkgs[@]}"
else
    printf 'installer traces: %d of %d differ\n' "$fail" "${#pkgs[@]}"
fi
[ "$fail" -eq 0 ]
