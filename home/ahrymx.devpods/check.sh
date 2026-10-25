#!/usr/bin/env bash
#
# devpods -- verify the package before a virtualenv has to.
#
# devpods is installed by building something rather than by placing files, so
# the failures it has are packaging failures: a stylesheet that does not ship, a
# template the app reads at runtime and the wheel left out, an entry point
# naming a function nobody wrote, a generated launcher whose marker no longer
# matches what the uninstaller looks for. All of them are quiet, and all of them
# are visible here without pip, a venv, textual or podman.
#
#   ./check.sh            run every check
#   ./check.sh --quiet    report problems only
#
# This does NOT run the test suite. package.meta names it in `test:` and ./check
# runs it as its own step.
#
# Deliberately not `set -e`: every check runs, and the exit status is the
# summary rather than whichever check tripped first. Reporting, --quiet and the
# summary line come from lib/check.sh, which every package shares.
#
# MEASURED. Each mutant below was planted, ./check.sh was run, and the file was
# restored. Baseline is `0 error(s), 1 warning(s)` on a box with no podman.
# A check proves nothing until a mutant has been measured against it.
#
#   mutant                                              result
#   --------------------------------------------------  ----------------------
#   package-data stops covering .tcss                   1 error(s)
#   pyproject loses its packages.find include           1 error(s)
#   install.sh loses lib_set_owner_root                 1 error(s)
#   toml example documents a key nothing reads          1 error(s)
#   legacy/devpods deleted                              1 error(s)
#   install.sh stops reclaiming the old tree            1 error(s)
#   a write_file call drops its marker                  1 error(s)
#   a brace removed from the stylesheet                 1 error(s)
#   a test file loses its mutant table                  1 error(s)
#   the fixtures README stops saying "not captured"     1 error(s)
#   conftest stops replacing os.execvp                  1 error(s)
#   the template uses a placeholder render() omits      2 error(s)
#   render() passes a field the template ignores        1 error(s)
#   a stray brace added to the template                 1 error(s)
#   the autouse session net is removed                  1 error(s)
#   the autouse net patches the wrong seam              1 error(s)
#   the agent tail stops naming the CLI package         1 error(s)
#   the agent tail stops giving root back               1 error(s)
#   devpods-agent is spelled out twice                  1 error(s)
#   podman stats asked without --no-stream              1 error(s)
#   a page re-reads on a set_interval                   1 error(s)
#   the autouse seed net loses its autouse              1 error(s)
#   the autouse seed net is removed entirely            1 error(s)
#
# The two that matter most are the ones that are otherwise invisible: without
# packages.find the wheel refuses to build at all (legacy/ reads as a second
# top-level package), and without lib_set_owner_root the first legacy reclaim
# on an upgraded machine dies instead of running.
#
# Five of them are about the suite rather than the package, and are here
# because nothing else can enforce them: a new test file with no measured table,
# hand-written fixtures that stop admitting it, an autouse replacement for
# os.execvp whose absence turns a test run into a `podman run`, the autouse
# replacement for the agent session, whose absence hands the test runner's
# terminal to a container, and the autouse replacement for the home seed.
#
# The seed's net is the quietest of the three container seams and that is the
# argument for checking it here. The other two announce themselves when they
# are missing -- an exec replaces the test runner, a session raises
# `SuspendNotSupported` under the headless driver -- while a seed on a box with
# podman simply works: it starts a container and copies an image's home into a
# directory under `tmp_path`, and nothing in the output says so. Both halves of
# the rule are measured, the autouse removed and the fixture renamed away.
#
# The agent session's check looks INSIDE the autouse fixture, because a plain
# grep for the seam's name measured 0: `session_writes` installs the same seam
# on request, so the string is in the file with the net itself removed.
#
# The last two of those suite-and-package rules are about a command that does
# not come back and a page that never stops asking, and neither is reachable
# from a test. `podman stats` without `--no-stream` repaints a table until
# something kills it, and this engine's reads are synchronous -- so the fake
# cannot show it, and what the suite notices if the flag goes is only that the
# canned answer is filed under the full argv. A `set_interval` is worse: it
# would pass every test, because a timer that fires once a page is open costs
# nothing a test waits for and everything on a machine left running.
#
# The last three are the Containerfile template against the renderer that
# formats it. They are here and not in the suite because `render()` cannot be
# imported without pydantic, so on a machine holding only the checkout this
# script is the only thing that can notice a template placeholder nobody passes
# -- and that one is a KeyError on the first open of the page, not a wrong
# answer. Two errors rather than one: an unknown placeholder is also a declared
# field the template no longer uses.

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

PKG="devpods"

#==============================================================================
head_ "Packaging"
#==============================================================================

for f in install.sh devpods-run README.md pyproject.toml MANIFEST.in \
         package.meta devpods.desktop \
         "$PKG/__init__.py" "$PKG/__main__.py" "$PKG/cli.py"; do
    chk_file "$f"
done

chk_exec install.sh
chk_exec devpods-run

chk_bash_syntax install.sh
chk_bash_syntax devpods-run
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
             -not -name '*.tcss' -not -path "$PKG/templates/*" | sort
    )
    if [ "${#stray[@]}" -eq 0 ]; then
        ok "every file under $PKG/ is a .py, a .tcss or a template"
    else
        for f in "${stray[@]}"; do
            bad "$f is neither .py, .tcss nor a template: ruff and shellcheck would both skip it"
        done
    fi
fi

#==============================================================================
head_ "Package data"
#
# A .tcss or a template that is not declared as package data installs fine from
# the checkout and is missing from a wheel, so the app starts unstyled -- or
# cannot render a Containerfile -- on another machine and nowhere else. Both
# declarations have to cover every data file: pyproject's package-data for a
# wheel, MANIFEST.in for an sdist.
#==============================================================================

pyproject_src="$(cat pyproject.toml)"
manifest_src="$(cat MANIFEST.in)"

# Without this directive setuptools' flat-layout discovery finds two top-level
# package candidates -- devpods and legacy -- and refuses to build at all.
# legacy/ cannot go away: it is the fingerprint install.sh compares the
# tools/-era install against.
if grep -qF 'include = ["devpods*"]' <<< "$pyproject_src"; then
    ok "pyproject declares which packages exist, so legacy/ cannot break the build"
else
    bad "pyproject.toml has no [tool.setuptools.packages.find] include: the wheel will not build while legacy/ exists"
fi

mapfile -t style_files < <(find "$PKG" -type f -name '*.tcss' -not -path '*/__pycache__/*' | sort)
mapfile -t tmpl_files < <(find "$PKG/templates" -type f 2>/dev/null | sort)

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

    # The stylesheet is braces all the way down, like CSS, and an unbalanced one
    # makes textual refuse to start -- the app dies before its first frame with
    # a StylesheetParseError, not with a layout that looks wrong.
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

if [ "${#tmpl_files[@]}" -eq 0 ]; then
    bad "no templates found under $PKG/templates/"
else
    ok "${#tmpl_files[@]} template(s)"
    if grep -qF -- 'templates/*' <<< "$pyproject_src"; then
        ok "pyproject declares templates as data"
    else
        bad "the templates will not ship: pyproject.toml's package-data does not cover templates/*"
    fi
    if grep -qF -- 'templates' <<< "$manifest_src"; then
        ok "MANIFEST.in includes templates"
    else
        bad "the templates will not ship in an sdist: MANIFEST.in does not cover them"
    fi
fi

#==============================================================================
head_ "The shipped examples agree with the code that reads them"
#
# Two files document a format to the user: templates/devpods.toml.example and
# templates/devpods.conf.legacy.example. An example documenting a key nothing
# reads is worse than no example -- the person writes it, it does nothing, and
# there is no error anywhere. These carry forward the two checks the deleted
# bash suite had, which held the old devpods.conf.example to the same rule.
#==============================================================================

toml_example="$PKG/templates/devpods.toml.example"
if [ ! -f "$toml_example" ]; then
    bad "$toml_example is missing"
elif [ ! -f "$PKG/core/config.py" ] || [ ! -f "$PKG/core/models.py" ]; then
    bad "$PKG/core/config.py or models.py is missing; cannot check the example"
else
    # Top-level keys, plus the [[mounts]] field names. The reader is
    # EnvironmentSpec (models.py) by way of model_validate, so a key is "read"
    # when it is a field there.
    spec_src="$(cat "$PKG/core/models.py")"
    mapfile -t example_keys < <(
        grep -E '^[a-z_]+[[:space:]]*=' "$toml_example" | cut -d= -f1 | tr -d ' ' | sort -u
    )
    if [ "${#example_keys[@]}" -eq 0 ]; then
        bad "$toml_example declares no keys at all"
    else
        unread=""
        for key in "${example_keys[@]}"; do
            grep -qE "^[[:space:]]*$key:" <<< "$spec_src" || unread="$unread $key"
        done
        if [ -z "$unread" ]; then
            ok "all ${#example_keys[@]} keys in the toml example are fields devpods reads"
        else
            bad "$toml_example documents key(s) nothing reads:$unread"
        fi
    fi

    # And the example has to parse, or the first person to copy it gets a
    # TOMLDecodeError from a file we shipped.
    chk_toml "$toml_example"
fi

conf_example="$PKG/templates/devpods.conf.legacy.example"
if [ ! -f "$conf_example" ]; then
    bad "$conf_example is missing"
else
    config_src="$(cat "$PKG/core/config.py")"
    # Assignments and array appends, commented-out ones included: the example
    # documents EXTRA_MOUNTS as a comment, and a reader that stopped
    # recognising it would leave every such line reported as unmigratable.
    mapfile -t conf_vars < <(
        grep -oE '^#? *[A-Z_]+(\+?=)' "$conf_example" \
            | tr -d '#+= ' | sort -u
    )
    if [ "${#conf_vars[@]}" -eq 0 ]; then
        bad "$conf_example documents no variables at all"
    else
        unknown=""
        for var in "${conf_vars[@]}"; do
            grep -qF -- "$var" <<< "$config_src" || unknown="$unknown $var"
        done
        if [ -z "$unknown" ]; then
            ok "all ${#conf_vars[@]} variables in the legacy example are ones the reader knows"
        else
            bad "$conf_example documents variable(s) the legacy reader ignores:$unknown"
        fi
    fi
fi

#==============================================================================
head_ "The Containerfile template agrees with the renderer"
#
# `render()` does `_template().format(**fields)`, which is the one place in
# devpods where a mismatch between a shipped file and the code is a crash rather
# than a wrong answer: a `{placeholder}` the renderer does not pass raises
# KeyError the moment somebody opens the Containerfile page, and a stray `{`
# raises ValueError. Neither is reachable without textual installed, so neither
# is reachable from the test suite on a machine that only has the checkout.
#
# Both directions are checked. A field passed but never used is not a crash --
# it is an answer on the page that reaches nothing, which is worse.
#==============================================================================

tmpl="$PKG/templates/Containerfile.tmpl"
cf_src_file="$PKG/core/containerfile.py"

if [ ! -f "$tmpl" ]; then
    bad "$tmpl is missing: the Containerfile page cannot render anything"
elif [ ! -f "$cf_src_file" ]; then
    bad "$cf_src_file is missing; cannot check the template"
else
    mapfile -t placeholders < <(
        grep -oE '\{[A-Za-z_][A-Za-z0-9_]*\}' "$tmpl" | tr -d '{}' | sort -u
    )
    mapfile -t declared < <(
        sed -n 's/^_TEMPLATE_FIELDS = (\(.*\))$/\1/p' "$cf_src_file" \
            | tr ',' '\n' | tr -d ' "' | grep -v '^$' | sort -u
    )

    if [ "${#declared[@]}" -eq 0 ]; then
        bad "$cf_src_file declares no _TEMPLATE_FIELDS; the template cannot be checked"
    elif [ "${#placeholders[@]}" -eq 0 ]; then
        bad "$tmpl holds no {placeholder} at all: every block would render identically"
    else
        missing=""
        for name in "${placeholders[@]}"; do
            printf '%s\n' "${declared[@]}" | grep -qxF "$name" || missing="$missing $name"
        done
        if [ -z "$missing" ]; then
            ok "all ${#placeholders[@]} template placeholder(s) are fields render() passes"
        else
            bad "$tmpl uses placeholder(s) render() does not pass:$missing (KeyError on first render)"
        fi

        unused=""
        for name in "${declared[@]}"; do
            printf '%s\n' "${placeholders[@]}" | grep -qxF "$name" || unused="$unused $name"
        done
        if [ -z "$unused" ]; then
            ok "every field render() passes is used by the template"
        else
            bad "render() passes field(s) the template ignores:$unused (an answer that reaches nothing)"
        fi

        # A `{` that is not a placeholder: str.format raises ValueError on it,
        # and the only brace a Containerfile wants is ${VAR}, which is a shell
        # expansion podman does and not one Python should see.
        braces="$(tr -cd '{' < "$tmpl" | wc -c)"
        if [ "$braces" -eq "${#placeholders[@]}" ]; then
            ok "$tmpl has no brace that is not a placeholder"
        else
            bad "$tmpl has $braces '{' for ${#placeholders[@]} placeholder(s): str.format would raise on the rest"
        fi
    fi
fi

#==============================================================================
head_ "Entry points"
#
# pyproject's [project.scripts] is what makes `devpods` a command inside the venv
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

# devpods has legacy payload rows, and their ownership test asks whether a
# symlink points into this repo -- which dies rather than guess if the library
# was never told where the repo is. settuings' installer needs no such call
# because every one of its rows is gen, tree or app; copying it without this
# line is how the first reclaim on an upgraded machine would die.
if grep -qE '^[[:space:]]*lib_set_owner_root ' <<< "$install_src"; then
    ok "install.sh sets the owner root before any ownership test"
else
    bad "install.sh never calls lib_set_owner_root: its legacy rows will die with 'points_into_repo called before lib_set_owner_root'"
fi

#==============================================================================
head_ "The legacy fingerprint"
#
# legacy/ holds the 0.1.0 bash devpods and its example conf, kept for one
# purpose: install.sh compares ~/Programs/devpods against this tree to decide
# whether the tools/-era install is ours to remove. Delete a file here and the
# comparison silently stops matching -- the old install is then kept forever,
# reported as "locally modified", by us.
#==============================================================================

for f in legacy/devpods legacy/devpods.conf.example; do
    if [ -f "$f" ]; then
        ok "$f is present as a reclaim fingerprint"
    else
        bad "$f is missing: install.sh can no longer recognise the tools/-era install"
    fi
done

if grep -qF 'lib_remove_dir_if_ours' <<< "$install_src"; then
    ok "install.sh compares the old install tree-against-tree"
else
    bad "install.sh no longer reclaims ~/Programs/devpods: a copy or a symlink there would be orphaned"
fi

#==============================================================================
head_ "Dependencies"
#
# python3-venv is the one that is easy to miss: python3 is present on every
# Debian and `python3 -m venv` still fails without it, which is the first thing
# this installer does. podman is a warning, never an error -- this check has to
# pass in CI's Debian container, which deliberately does not have it.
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

if command -v podman >/dev/null 2>&1; then
    ok "podman is installed"
else
    warn "podman is not installed; devpods can be installed but cannot build or run a container"
fi

#==============================================================================
head_ "The suite says what it pins"
#
# Not the suite itself -- package.meta names it in `test:` and ./check runs it
# as its own step. This is the house rule about it, which nothing else can
# enforce: every test file's docstring carries a mutant table that was MEASURED
# (mutant planted, suite run, file restored, count recorded), because a test
# proves nothing until a mutant has been measured against it. A new test file
# that skips the table is the one way the rule quietly stops applying.
#
# A fixture directory of hand-written JSON needs its own sentence for the same
# reason: captured real output is this repo's house style, these could not be
# captured (no podman on the development box, none in CI's Debian container),
# and a fixture that does not say so reads as captured.
#==============================================================================

for file in tests/test_*.py; do
    [ -f "$file" ] || continue
    if grep -q 'Mutants planted' "$file"; then
        ok "$(basename "$file") carries a measured mutant table"
    else
        bad "$(basename "$file") has no mutant table: a test proves nothing until a mutant has been measured against it"
    fi
done

if [ -f tests/conftest.py ]; then
    if grep -q 'os.execvp' tests/conftest.py; then
        ok "the suite replaces os.execvp for every test"
    else
        bad "tests/conftest.py no longer replaces os.execvp: a test that reaches the launch path would replace the test runner"
    fi
    # The second seam of the same kind, and the worse one: unpatched, a test
    # that pressed Start session suspends the interface and hands the test
    # runner's terminal to `podman run -it`.
    #
    # The AUTOUSE fixture specifically, not the string anywhere in the file:
    # `session_writes` installs the same seam on request, so a plain grep for
    # it passes with the net itself removed -- measured, it did.
    if grep -q 'def no_session' tests/conftest.py \
        && grep -B 1 'def no_session' tests/conftest.py | grep -q 'autouse=True' \
        && grep -A 14 'def no_session' tests/conftest.py | grep -q 'devpods.services.agent.run_session'; then
        ok "the suite replaces the agent session for every test"
    else
        bad "tests/conftest.py has no autouse no_session replacing devpods.services.agent.run_session: a test that started a session would run a container under the test runner"
    fi
    # The third, and the quietest. `seed_home` does not suspend anything and
    # does not exec: on a box with podman it would simply succeed -- start a
    # container and copy an image's home into a directory under tmp_path -- so
    # nothing in the output would say a test had run one. A METHOD rather than
    # a module function, so the net is on the class; `CannedPodman` overrides
    # it on the subclass, which is what keeps the fake's recording intact.
    if grep -q 'def no_seed' tests/conftest.py \
        && grep -B 1 'def no_seed' tests/conftest.py | grep -q 'autouse=True' \
        && grep -A 14 'def no_seed' tests/conftest.py \
            | grep -q 'PodmanService.seed_home'; then
        ok "the suite replaces the home seed for every test"
    else
        bad "tests/conftest.py has no autouse no_seed replacing PodmanService.seed_home: a test that pressed Seed would start a container under the test runner"
    fi
else
    bad "tests/conftest.py is missing"
fi

# The agent image's one reason to exist, and the one line pair that lets it
# build. Both are silent failures: an image with no CLI has nothing to hand the
# terminal to, and a global npm install as the non-root user the generated
# block leaves behind fails the build on a recipe nobody hand-edits.
if [ -f devpods/core/agent.py ]; then
    if grep -q '@anthropic-ai/claude-code' devpods/core/agent.py; then
        ok "the agent image installs the CLI it exists to run"
    else
        bad "devpods/core/agent.py no longer names @anthropic-ai/claude-code: the agent image would build with nothing to run"
    fi
    # -xF, so neither grep nor shellcheck has to be argued with about the `$`:
    # whole line, fixed string. The disable says whose dollar it is.
    # shellcheck disable=SC2016
    if grep -qxF 'USER root' devpods/core/agent.py \
        && grep -qxF 'USER $USERNAME' devpods/core/agent.py; then
        ok "the agent tail takes root for the install and gives it back"
    else
        bad "devpods/core/agent.py's tail no longer switches to root and back: the npm install fails the build, or the image runs as root"
    fi
    # One answer to "which directory is ours". A second copy is a second
    # answer, and the one a reader edits is a coin toss.
    agent_literals=$(grep -rIo --exclude-dir=__pycache__ "devpods-agent" devpods/ | wc -l)
    if [ "$agent_literals" -eq 1 ]; then
        ok "devpods-agent is spelled out exactly once under devpods/"
    else
        bad "devpods-agent appears $agent_literals times under devpods/: a second copy is a second answer to which directory is ours"
    fi
else
    bad "devpods/core/agent.py is missing"
fi

# `podman stats` without `--no-stream` NEVER EXITS: it repaints a table until it
# is interrupted. Every read in `services/engine.py` is synchronous, so the one
# that lost the flag would hang the interface on the frame the page opened --
# and no test can see it, because the fake answers from a table and never
# blocks. This is the only command in the package with that property.
if [ -f devpods/services/engine.py ]; then
    if grep -q '"stats", "--no-stream"' devpods/services/engine.py; then
        ok "podman stats is asked with --no-stream"
    else
        bad "devpods/services/engine.py asks podman stats without --no-stream: that command never exits, and the read is synchronous"
    fi
else
    bad "devpods/services/engine.py is missing"
fi

# No timers, reactives or polling anywhere. That is a property of the whole
# package rather than of one page -- `services/engine.py` states it and names
# the single exception, a streamed build on a worker thread -- and the
# statistics page is where it would be broken first, by making a figure move on
# its own. A `set_interval` on the event loop re-reading podman costs a
# subprocess every tick, forever, for a number nobody is watching.
timers=$(grep -rIn --exclude-dir=__pycache__ -e 'set_interval' -e 'set_timer' devpods/ | wc -l)
if [ "$timers" -eq 0 ]; then
    ok "nothing in devpods polls on a timer"
else
    bad "$timers timer call(s) under devpods/: this package reads when a page is opened and has no polling, and a timer is how that stops being true"
fi

if [ -f tests/fixtures/README.md ]; then
    if grep -q 'not captured' tests/fixtures/README.md; then
        ok "the podman fixtures say they were written rather than captured"
    else
        bad "tests/fixtures/README.md no longer says the fixtures are hand-written"
    fi
else
    bad "tests/fixtures/README.md is missing: hand-written fixtures have to say so"
fi

#==============================================================================

chk_summary
