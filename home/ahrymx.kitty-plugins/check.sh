#!/usr/bin/env bash
#
# kitty-plugins — verify the repo before Kitty has to.
#
# A kitten is loaded by Kitty, not by a shell, and a broken one shows up as a
# hotkey that does nothing: no traceback, no message, nothing in the journal.
# Everything here is checkable beforehand.
#
#   ./check.sh            run every check
#   ./check.sh --quiet    report problems only
#
# This does NOT run the unit tests. package.meta names them in `test:`, ./check
# runs them as their own step, and a check script that ran them too would make
# every failure appear twice and every run take twice as long.
#
# Deliberately not `set -e`: every check runs, and the exit status is the
# summary rather than whichever check tripped first. Reporting, --quiet and the
# summary line come from lib/check.sh, which all six packages share.
#
# Proved to bite -- each of these was planted, the script went red, and the
# file was put back:
#   - a preset file renamed out from under `presets list`
#
set -uo pipefail

REPO="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)"
cd -- "$REPO" || exit 1

# Walk up for the shared library rather than assuming a depth, so this keeps
# working if the package moves. Runs standalone; ./check is not required.
REPO_ROOT="$REPO"
while [ "$REPO_ROOT" != / ] && [ ! -f "$REPO_ROOT/lib/check.sh" ]; do
    REPO_ROOT="$(dirname -- "$REPO_ROOT")"
done
if [ ! -f "$REPO_ROOT/lib/check.sh" ]; then
    printf 'error: cannot find lib/check.sh above %s\n' "$REPO" >&2
    exit 1
fi
# shellcheck source-path=SCRIPTDIR/../..
# shellcheck source=lib/check.sh
. "$REPO_ROOT/lib/check.sh"

chk_parse_args "$@"

SAMPLE="examples/sample_kitty.conf"

#==============================================================================
head_ "Packaging"
#==============================================================================

for f in keybindings.py install.sh README.md LICENSE pyproject.toml \
         keybindings/__init__.py "$SAMPLE"; do
    chk_file "$f"
done

# keybindings.py is what kitty.conf's `map ... kitten` line names, so Kitty
# runs it directly.
chk_exec keybindings.py
chk_exec install.sh

#==============================================================================
head_ "Python"
#
# Compiled, not imported: a syntax error in a module the kitten only reaches on
# one code path is still a hotkey that does nothing.
#==============================================================================

chk_python_syntax keybindings.py
for f in keybindings/*.py; do
    chk_python_syntax "$f"
done

#==============================================================================
head_ "The CLI, against the sample config"
#
# The sample config is shipped precisely so these can run without reading
# anyone's real kitty.conf. `check` reports conflicts and exits non-zero when it
# finds them, which is its job, so its status is not the thing being tested
# here -- that it runs at all is.
#==============================================================================

if ! command -v python3 >/dev/null 2>&1; then
    skip "CLI not exercised (no python3)"
elif [ ! -f "$SAMPLE" ]; then
    skip "CLI not exercised ($SAMPLE is missing)"
else
    cli() {  # cli LABEL ARGS...
        local label="$1" err
        shift
        if err="$(python3 keybindings.py --config "$SAMPLE" "$@" 2>&1 >/dev/null)"; then
            ok "$label"
        else
            bad "$label failed: $(printf '%s' "$err" | tail -1)"
        fi
    }

    cli "list"              list
    cli "search"            search tab
    cli "export --format json"     export -f json
    cli "export --format markdown" export -f markdown
    cli "export --format html"     export -f html
    cli "presets list"      presets list

    # The conflict detector is expected to exit non-zero on a config that has
    # conflicts, so only a crash counts against it.
    conflict_out="$(python3 keybindings.py --config "$SAMPLE" check 2>&1)"
    conflict_rc=$?
    if [ "$conflict_rc" -le 1 ]; then
        ok "check (conflict detector)"
    else
        bad "check (conflict detector) crashed: $(printf '%s' "$conflict_out" | tail -1)"
    fi

    #==========================================================================
    head_ "Presets"
    #
    # A preset file nobody can select is a file that will rot unnoticed, and the
    # listing is built by scanning a directory -- so a rename breaks the pairing
    # in exactly one direction and in silence.
    #==========================================================================

    listed="$(python3 keybindings.py --config "$SAMPLE" presets list 2>/dev/null)"
    found=0
    for f in presets/*.conf; do
        [ -f "$f" ] || continue
        found=$((found + 1))
        name="$(basename -- "$f" .conf)"
        if grep -qF -- "$name" <<< "$listed"; then
            ok "preset $name is listed"
        else
            bad "presets/$name.conf is shipped but 'presets list' does not offer it"
        fi
    done
    [ "$found" -gt 0 ] || warn "no preset files in presets/"
fi

#==============================================================================
head_ "kitty.conf integration"
#
# install.sh writes one marker-delimited block into the user's kitty.conf. The
# line it writes has to name the kitten by the path it is installed under, or
# the hotkey points at nothing.
#==============================================================================

mapfile -t block_lines < <(grep -n 'kitten kittens/' install.sh || true)
if [ "${#block_lines[@]}" -eq 0 ]; then
    bad "install.sh no longer writes a 'kitten kittens/...' map line"
else
    bad_path=""
    for line in "${block_lines[@]}"; do
        # The path as kitty will read it, relative to its config dir.
        rel="$(printf '%s\n' "$line" | grep -oE 'kittens/[A-Za-z0-9_./-]+' | head -1)"
        # kittens/<dest dir>/<path inside this package>. The middle component is
        # the installer's choice of destination name; the rest has to be a file
        # here, at the same relative path.
        inner="${rel#kittens/}"
        inner="${inner#*/}"
        [ -f "$inner" ] || bad_path="$bad_path $rel"
    done
    if [ -z "$bad_path" ]; then
        ok "the map line names a file this package ships"
    else
        bad "install.sh maps$bad_path, which is not a file in this package"
    fi
fi

#==============================================================================

chk_summary
