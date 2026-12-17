#!/usr/bin/env bash
#
# settuings — verify the repo before a virtualenv has to.
#
# This is the one package that is installed by building something rather than by
# placing files, so the failures it has are packaging failures: a stylesheet that
# does not ship, an entry point that names a function nobody wrote, a generated
# launcher whose marker no longer matches what the uninstaller looks for. All of
# them are quiet, and all of them are visible here without pip, a venv, or
# textual.
#
#   ./check.sh            run every check
#   ./check.sh --quiet    report problems only
#
# This does NOT run the test suite. package.meta names it in `test:` and ./check
# runs it as its own step -- it takes a minute, which is not what a check script
# is for.
#
# Deliberately not `set -e`: every check runs, and the exit status is the
# summary rather than whichever check tripped first. Reporting, --quiet and the
# summary line come from lib/check.sh, which all six packages share.
#
# Proved to bite -- each of these was planted, the script went red, and the
# file was put back:
#   - package-data that stops covering .tcss
#   - an entry point naming a function nobody wrote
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

PKG="settuings"

#==============================================================================
head_ "Packaging"
#==============================================================================

for f in install.sh settuings-run README.md pyproject.toml MANIFEST.in \
         "$PKG/__init__.py" "$PKG/__main__.py" "$PKG/cli.py"; do
    chk_file "$f"
done

chk_exec install.sh
chk_exec settuings-run
chk_exec diagnose.sh

chk_bash_syntax install.sh
chk_bash_syntax settuings-run
chk_bash_syntax diagnose.sh
chk_toml pyproject.toml

#==============================================================================
head_ "Python"
#
# Compiled, not imported: importing would need textual, pydantic and a venv,
# and the point of a check script is to run on a machine that has none of them.
# A compile still catches every syntax error in all of it, including the modules
# the tests never reach.
#==============================================================================

if ! command -v python3 >/dev/null 2>&1; then
    skip "nothing compiled (no python3)"
else
    mapfile -t py_files < <(find "$PKG" -name '*.py' -not -path '*/__pycache__/*' | sort)
    if [ "${#py_files[@]}" -eq 0 ]; then
        bad "no Python files found under $PKG/"
    else
        failed=""
        for f in "${py_files[@]}"; do
            err="$(python3 -c 'import sys; compile(open(sys.argv[1]).read(), sys.argv[1], "exec")' "$f" 2>&1)" \
                || failed="$failed$f: $(printf '%s' "$err" | tail -1)
"
        done
        if [ -z "$failed" ]; then
            ok "${#py_files[@]} module(s) compile"
        else
            while IFS= read -r line; do
                [ -n "$line" ] && bad "$line"
            done <<< "$failed"
        fi
    fi
fi

#==============================================================================
head_ "Package data"
#
# A .tcss that is not declared as package data installs fine from the checkout
# and is missing from a wheel, so the app starts unstyled on another machine and
# nowhere else. Both declarations have to cover every data file: pyproject's
# package-data for a wheel, MANIFEST.in for an sdist.
#==============================================================================

mapfile -t data_files < <(find "$PKG" -type f \
    \( -name '*.tcss' -o -name '*.css' -o -name '*.json' \) \
    -not -path '*/__pycache__/*' | sort)

if [ "${#data_files[@]}" -eq 0 ]; then
    warn "no .tcss, .css or .json data files found under $PKG/"
else
    ok "${#data_files[@]} data file(s)"

    pyproject_src="$(cat pyproject.toml)"
    manifest_src="$(cat MANIFEST.in)"

    for f in "${data_files[@]}"; do
        ext=".${f##*.}"
        if grep -qF -- "*$ext" <<< "$pyproject_src"; then
            ok "pyproject declares $ext data"
        else
            bad "$f will not ship: pyproject.toml's package-data does not cover $ext"
        fi
        if grep -qF -- "*$ext" <<< "$manifest_src"; then
            ok "MANIFEST.in includes $ext"
        else
            bad "$f will not ship in an sdist: MANIFEST.in does not cover $ext"
        fi
    done

    # The stylesheet is braces all the way down, like CSS, and an unbalanced one
    # makes textual refuse to start.
    for f in "${data_files[@]}"; do
        case "$f" in
            *.tcss|*.css)
                opens="$(tr -cd '{' < "$f" | wc -c)"
                closes="$(tr -cd '}' < "$f" | wc -c)"
                if [ "$opens" -eq "$closes" ] && [ "$opens" -gt 0 ]; then
                    ok "$f has $opens balanced block(s)"
                else
                    bad "$f has mismatched braces: $opens '{' vs $closes '}'"
                fi
                ;;
            *.json) chk_json "$f" ;;
        esac
    done
fi

#==============================================================================
head_ "Entry points"
#
# pyproject's [project.scripts] is what makes `settuings` a command inside the
# venv the installer builds. It names a module and a function, and nothing
# checks either until the install is finished and the launcher does not work.
#==============================================================================

entry="$(sed -n '/^\[project.scripts\]/,/^\[/p' pyproject.toml \
          | grep -E '^[A-Za-z0-9_-]+[[:space:]]*=' | head -1)"

if [ -z "$entry" ]; then
    bad "pyproject.toml declares no [project.scripts] entry point"
else
    target="$(printf '%s' "$entry" | cut -d= -f2- | tr -d ' "'"'"'')"
    module="${target%%:*}"
    func="${target#*:}"
    modfile="$(printf '%s' "$module" | tr '.' '/').py"

    if [ -f "$modfile" ]; then
        ok "$module is $modfile"
        if grep -qE "^[[:space:]]*(def|async def)[[:space:]]+$func\b" "$modfile"; then
            ok "$modfile defines $func()"
        else
            bad "the entry point names $target but $modfile defines no $func()"
        fi
    else
        bad "the entry point names module $module, but $modfile does not exist"
    fi
fi

#==============================================================================
head_ "The installer's markers"
#
# install.sh writes three files from heredocs and recognises them later by one
# line each. A marker that no longer appears in what the heredoc produces turns
# the uninstaller into a no-op: the file is there, it is ours, and the test for
# "ours" says no. It has to be a line an OLD version emitted too, or upgrading
# strands whatever the old one wrote.
#==============================================================================

marker_value() {  # marker_value NAME -- the literal string it is set to
    grep -E "^$1=" install.sh | head -1 | cut -d= -f2- | sed 's/^"//; s/"$//'
}

# Every marker reaches the file it marks by interpolation -- the heredocs say
# ${LAUNCHER_MARKER}, never the words -- so the literal string appears exactly
# once in this source and counting it proves nothing. What has to be true is that
# the variable is used at least twice after its assignment: once to declare the
# ownership test (its payload row) and once inside the content that gets written.
# One use means a marker that is looked for and never written, or written and
# never looked for, and both make the uninstaller a no-op.
install_src="$(chk_uncomment install.sh)"

for name in LAUNCHER_MARKER DESKTOP_MARKER HELPER_MARKER; do
    if [ -z "$(marker_value "$name")" ]; then
        bad "install.sh no longer defines $name"
        continue
    fi

    uses="$(grep -cE '\$\{?'"$name"'\b' <<< "$install_src")"
    if [ "$uses" -ge 2 ]; then
        ok "$name is both declared and written ($uses uses)"
    else
        bad "$name is used $uses time(s): it is either never written into the generated file, or never used to recognise it"
    fi
done

# Each of the three heredocs goes through write_file, which takes the marker as
# its second argument and clears the destination through lib_backup_generated
# before writing. Without that argument, `cat >` FOLLOWS a symlink sitting at
# the destination and overwrites whatever it points at -- a file this repo was
# never asked about -- while reporting success. The install side of this package
# is the one thing no golden trace covers (it builds a venv), so the agreement
# between write_file's callers and its signature is checked here instead.
calls="$(grep -cE '(^|[^_[:alnum:]])write_file ' <<< "$install_src")"
guarded="$(grep -cE '(^|[^_[:alnum:]])write_file +"[^"]+" +"\$\{?[A-Z_]*MARKER' <<< "$install_src")"
if [ "$calls" -eq 0 ]; then
    skip "install.sh no longer writes any file from a heredoc"
elif [ "$calls" -eq "$guarded" ]; then
    ok "all $calls heredoc writes name their marker, so each clears its destination first"
else
    bad "$((calls - guarded)) of $calls write_file calls pass no marker: a symlink at the destination would be written through"
fi

# The shipped desktop template and the generated one have to agree on the line
# the uninstaller matches, or a machine installed from the template is not
# recognised by this installer.
if [ -f "$PKG.desktop" ]; then
    value="$(marker_value DESKTOP_MARKER)"
    if [ -n "$value" ] && grep -qxF -- "$value" "$PKG.desktop"; then
        ok "$PKG.desktop carries the marker the uninstaller looks for"
    else
        bad "$PKG.desktop does not contain $value"
    fi
else
    skip "no $PKG.desktop template shipped"
fi

#==============================================================================
head_ "Dependencies"
#
# python3-venv is the one that is easy to miss: python3 is present on every
# Debian and `python3 -m venv` still fails without it, which is the first thing
# this installer does.
#==============================================================================

if command -v python3 >/dev/null 2>&1; then
    ok "python3 is installed"
    if python3 -c 'import venv, ensurepip' 2>/dev/null; then
        ok "python3 can create a virtualenv"
    else
        warn "python3 -m venv will fail; install python3-venv"
    fi
else
    warn "python3 is not installed; nothing here can be built"
fi

#==============================================================================

chk_summary
