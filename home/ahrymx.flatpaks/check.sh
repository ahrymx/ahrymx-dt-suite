#!/usr/bin/env bash
#
# flatpaks -- verify the package before a virtualenv has to.
#
# Trimmed from home/ahrymx.flatpaks/check.sh. flatpaks is installed the same way
# -- a venv, a generated launcher, a desktop entry -- so it fails the same quiet
# packaging ways: a stylesheet the wheel leaves out, an entry point naming a
# function nobody wrote, a marker the uninstaller no longer finds. Plus the
# suite's house rules, and two properties of this package no test can see.
#
#   ./check.sh            run every check
#   ./check.sh --quiet    report problems only
#
# This does NOT run the test suite. package.meta names it in `test:` and ./check
# runs it as its own step.
#
# MEASURED. Each mutant below was planted, ./check.sh was run, and the file was
# restored. Baseline is `0 error(s), 1 warning(s)` on a box with no flatpak.
#
#   mutant                                              result
#   --------------------------------------------------  ----------------------
#   pyproject loses its packages.find include           1 error(s)
#   package-data stops covering .tcss                   1 error(s)
#   MANIFEST.in stops covering .tcss                    1 error(s)
#   a brace removed from the stylesheet                 1 error(s)
#   a module stops compiling                            1 error(s)
#   a .txt file under flatpaks/                         1 error(s)
#   the entry point names a missing function            1 error(s)
#   install.sh loses a marker definition                1 error(s)
#   a write_file call drops its marker                  1 error(s)
#   the desktop file loses its marker                   1 error(s)
#   a second module imports subprocess                  1 error(s)
#   the flatpak service loses its door                  1 error(s)
#   a page re-reads on a set_interval                   1 error(s)
#   a test file loses its mutant table                  1 error(s)
#   the fixtures README stops saying "not captured"     1 error(s)
#   the autouse net loses its autouse                   1 error(s)
#   the autouse net stops patching Popen                1 error(s)
#
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
cd "$SCRIPT_DIR" || exit 1

# Walk up for the shared library rather than assuming a depth, so this keeps
# working if the package moves. Runs standalone; ./check is not required.
REPO_ROOT="$SCRIPT_DIR"
while [ "$REPO_ROOT" != / ] && [ ! -f "$REPO_ROOT/lib/check.sh" ]; do
    REPO_ROOT="$(dirname -- "$REPO_ROOT")"
done
if [ ! -f "$REPO_ROOT/lib/check.sh" ]; then
    printf 'error: cannot find lib/check.sh above %s\n' "$SCRIPT_DIR" >&2
    exit 1
fi
# shellcheck source-path=SCRIPTDIR/../..
# shellcheck source=lib/check.sh
. "$REPO_ROOT/lib/check.sh"

chk_parse_args "$@"

PKG="flatpaks"

chk_parse_args "$@"

PKG="flatpaks"

#==============================================================================
head_ "Packaging"
#==============================================================================

for f in install.sh flatpaks-run README.md pyproject.toml MANIFEST.in \
         package.meta flatpaks.desktop \
         "$PKG/__init__.py" "$PKG/__main__.py" "$PKG/cli.py"; do
    chk_file "$f"
done

chk_exec install.sh
chk_exec flatpaks-run

chk_bash_syntax install.sh
chk_bash_syntax flatpaks-run
chk_toml pyproject.toml

#==============================================================================
head_ "Python"
#
# Compiled, not imported: importing would need textual, pydantic and a venv, and
# the point of a check script is to run on a machine that has none of them. A
# compile still catches every syntax error in all of it, including the modules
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

    # Every Python file must end in .py. ./check picks shell files by SHEBANG,
    # not extension, and runs ruff over *.py -- so a `#!/usr/bin/env python3`
    # file with no extension escapes both linters at once. The repo has been
    # bitten by the mirror of this.
    mapfile -t stray < <(
        find "$PKG" -type f -not -name '*.py' -not -path '*/__pycache__/*' \
             -not -name '*.tcss' | sort
    )
    if [ "${#stray[@]}" -eq 0 ]; then
        ok "every file under $PKG/ is a .py, or a .tcss"
    else
        for f in "${stray[@]}"; do
            bad "$f is neither .py nor .tcss: ruff and shellcheck would both skip it"
        done
    fi
fi

#==============================================================================
head_ "Package data"
#
# A .tcss that is not declared as package data installs fine from the checkout
# and is missing from a wheel, so the app starts unstyled on another machine
# and nowhere else. pyproject's package-data covers a wheel, MANIFEST.in an
# sdist, and both have to.
#==============================================================================

pyproject_src="$(cat pyproject.toml)"
manifest_src="$(cat MANIFEST.in)"

# Without it, setuptools' flat-layout discovery also offers tests/ as a
# top-level package.
if grep -qF 'include = ["flatpaks*"]' <<< "$pyproject_src"; then
    ok "pyproject declares which packages exist"
else
    bad "pyproject.toml has no [tool.setuptools.packages.find] include for flatpaks*"
fi

mapfile -t style_files < <(find "$PKG" -type f -name '*.tcss' -not -path '*/__pycache__/*' | sort)
if [ "${#style_files[@]}" -eq 0 ]; then
    bad "no .tcss found under $PKG/: the app has no stylesheet"
else
    ok "${#style_files[@]} stylesheet(s)"
    if grep -qF -- '*.tcss' <<< "$pyproject_src"; then
        ok "pyproject declares .tcss data"
    else
        bad "the stylesheet will not ship: pyproject.toml's package-data does not cover .tcss"
    fi
    if grep -qF -- '*.tcss' <<< "$manifest_src"; then
        ok "MANIFEST.in includes .tcss"
    else
        bad "the stylesheet will not ship in an sdist: MANIFEST.in does not cover .tcss"
    fi
    # Unbalanced braces make textual refuse to start, with a
    # StylesheetParseError before the first frame.
    for f in "${style_files[@]}"; do
        opens="$(tr -cd '{' < "$f" | wc -c)"
        closes="$(tr -cd '}' < "$f" | wc -c)"
        if [ "$opens" -eq "$closes" ] && [ "$opens" -gt 0 ]; then
            ok "$f has $opens balanced block(s)"
        else
            bad "$f has mismatched braces: $opens '{' vs $closes '}'"
        fi
    done
fi

#==============================================================================
head_ "Entry points"
#
# pyproject's [project.scripts] is what makes `flatpaks` a command inside the venv
# the installer builds. It names a module and a function, and nothing checks
# either until the install is finished and the launcher does not work.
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
head_ "The installer"
#
# install.sh writes three files from heredocs and recognises them later by one
# line each. A marker that no longer appears in what the heredoc produces turns
# the uninstaller into a no-op: the file is there, it is ours, and the test for
# "ours" says no.
#==============================================================================

install_src="$(chk_uncomment install.sh)"

marker_value() {  # marker_value NAME -- the literal string it is set to
    grep -E "^$1=" install.sh | head -1 | cut -d= -f2- | sed 's/^"//; s/"$//'
}

# Every marker reaches the file it marks by interpolation -- the heredocs say
# ${LAUNCHER_MARKER}, never the words -- so the literal string appears once in
# this source and counting it proves nothing. What has to be true is that the
# variable is USED at least twice after its assignment: once to declare the
# ownership test (its payload row) and once inside the content that gets
# written. One use means a marker that is looked for and never written, or
# written and never looked for, and both make the uninstaller a no-op.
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

# Each heredoc goes through write_file, which takes the marker as its second
# argument and clears the destination through lib_backup_generated before
# writing. Without that argument, `cat >` FOLLOWS a symlink sitting at the
# destination and overwrites whatever it points at -- a file this repo was never
# asked about -- while reporting success.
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
# flatpak is a warning, never an error: this check has to pass in CI's Debian
# container, which does not have it, and the package installs fine without it.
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

if command -v flatpak >/dev/null 2>&1; then
    ok "flatpak is installed"
else
    warn "flatpak is not installed; flatpaks can be installed but has no apps to show"
fi

#==============================================================================
head_ "One door, and no clock"
#
# Two properties of the whole package that no test can see.
#
# Every command flatpaks runs goes through services/flatpak.py, and the suite's
# net (below) is a replacement of `subprocess` in THAT module. A second module
# that imported subprocess would be outside the net: a test reaching it would
# run the real flatpak -- `flatpak update`, on a developer's machine -- and pass.
#
# And nothing polls. Pages read when they are opened; a `set_interval`
# re-reading flatpak would cost a subprocess every tick on a machine left
# running, and would pass every test.
#==============================================================================

mapfile -t doors < <(grep -rlE --include='*.py' '^[[:space:]]*(import subprocess|from subprocess )' "$PKG" | sort)
if [ "${doors[*]}" = "$PKG/services/flatpak.py" ]; then
    ok "only services/flatpak.py starts a process"
elif [ "${#doors[@]}" -eq 0 ]; then
    bad "nothing under $PKG/ imports subprocess: services/flatpak.py has lost its door"
else
    for f in "${doors[@]}"; do
        [ "$f" = "$PKG/services/flatpak.py" ] || bad "$f imports subprocess: it is outside the suite's net"
    done
fi

timers=$(grep -rIn --exclude-dir=__pycache__ -e 'set_interval' -e 'set_timer' "$PKG"/ | wc -l)
if [ "$timers" -eq 0 ]; then
    ok "nothing in flatpaks polls on a timer"
else
    bad "$timers timer call(s) under $PKG/: pages read when opened, and a timer is how that stops being true"
fi

#==============================================================================
head_ "The suite says what it pins"
#
# Every test file's docstring carries a mutant table that was MEASURED, because
# a test proves nothing until a mutant has been measured against it. The
# fixtures are hand-written (there is no flatpak on the development box or in
# CI) and have to say so, or they read as captured.
#==============================================================================

for file in tests/test_*.py; do
    [ -f "$file" ] || continue
    if grep -q 'Mutants planted' "$file" && ! grep -q 'filled in after measurement' "$file"; then
        ok "$(basename "$file") carries a measured mutant table"
    else
        bad "$(basename "$file") has no measured mutant table: a test proves nothing until a mutant has been measured against it"
    fi
done

# The AUTOUSE fixture, and both seams inside it: run for the plumbing reads,
# Popen for the streamed update -- the one that changes the machine.
if [ -f tests/conftest.py ]; then
    net="$(grep -A 9 'def no_real_flatpak' tests/conftest.py)"
    if grep -B 1 'def no_real_flatpak' tests/conftest.py | grep -q 'autouse=True' \
        && grep -qF 'flatpaks.services.flatpak.subprocess.run' <<< "$net" \
        && grep -qF 'flatpaks.services.flatpak.subprocess.Popen' <<< "$net"; then
        ok "the suite refuses the real flatpak for every test"
    else
        bad "tests/conftest.py has no autouse no_real_flatpak replacing subprocess.run and .Popen in flatpaks.services.flatpak: a test could run the real flatpak"
    fi
else
    bad "tests/conftest.py is missing"
fi

if [ -f tests/fixtures/README.md ]; then
    if grep -q 'not captured' tests/fixtures/README.md; then
        ok "the flatpak fixtures say they were written rather than captured"
    else
        bad "tests/fixtures/README.md no longer says the fixtures are hand-written"
    fi
else
    bad "tests/fixtures/README.md is missing: hand-written fixtures have to say so"
fi

#==============================================================================

chk_summary
