#!/usr/bin/env bash
#
# Emit a normalised, reproducible trace of what a package's installer does.
#
#   lib/tests/installer-trace.sh <package> [scratch_dir]
#
# Sections:
#
#   DRYRUN       the --dry-run transcript, and proof it wrote nothing
#   INSTALL      transcript and filesystem after one install
#   REINSTALL    transcript and filesystem after a second identical install
#   UNINSTALL    transcript and filesystem after --uninstall
#   PREEXISTING  the safety contract, in its own scratch tree: a real file and
#                a foreign symlink are seeded at destinations the installer
#                wants, and we record what happens to them
#
# REINSTALL exists to pin down idempotency: an installer that backs up a
# destination it has already written leaves a fresh <name>.bak.<timestamp>
# behind on every run, and the only way to see that is to run it twice.
#
# PREEXISTING exists because the backup logic is the only thing standing
# between a re-run and someone's real config, and a clean-scratch install
# never reaches it. "this script does not delete anything it didn't create"
# is the claim; this section is the evidence.
#
# Absolute paths and timestamps are rewritten to placeholders so two runs on
# two machines compare equal.

set -uo pipefail

REPO="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/../.." && pwd)"
pkg=${1:?usage: installer-trace.sh <package> [scratch_dir]}
scratch=${2:-$(mktemp -d)}

# Sourced for meta_dir alone: this script is handed a package NAME and the
# scopes are the only thing that knows where that lives. common.sh comes first
# because meta.sh uses its warn/die.
# shellcheck source-path=SCRIPTDIR/../..
# shellcheck source=lib/common.sh
. "$REPO/lib/common.sh"
# shellcheck source=lib/meta.sh
. "$REPO/lib/meta.sh"
META_REPO="$REPO"

PKG_DIR="$(meta_dir "$pkg")" \
    || { printf 'no such package: %s\n' "$pkg" >&2; exit 2; }
[ -d "$PKG_DIR" ] || { printf 'no such package: %s\n' "$pkg" >&2; exit 2; }

# ---------------------------------------------------------------------------
# Normalisation: the scratch root, the repo root and backup timestamps all
# vary between runs and must not appear in a golden file.
# ---------------------------------------------------------------------------
normalise() {
    # 1. Strip ANSI colour. It is presentation, not behaviour, and these
    #    installers emit it regardless of NO_COLOR/TERM (worth fixing
    #    separately -- it was offered as its own change and declined).
    # 2. Rewrite the varying paths and timestamps.
    #
    # There used to be a third arm here collapsing a `==> Checking
    # Dependencies:` block, which the bash devpods printed with the local fzf
    # version in it. Nothing emits that string any more, and a dead arm in a
    # normaliser is worse than no arm: the next installer to print that header
    # would have its output silently swallowed instead of diffed.
    sed -e 's/\x1b\[[0-9;]*[A-Za-z]//g' \
        -e "s|$scratch|@SCRATCH@|g" \
        -e "s|$REPO|@REPO@|g" \
        -e 's|\.bak\.[0-9]\{8\}-[0-9]\{6\}|.bak.@STAMP@|g' \
        -e 's|[0-9]\{8\}-[0-9]\{6\}|@STAMP@|g' \
    | awk '
        # 3. A dependency report says which tools this machine
        #    happens to have: jq is in /usr/bin here and absent from
        #    debian:trixie-slim, so the number of warning lines is a property
        #    of the host, not of the installer. A whole run of them collapses
        #    to one marker, so a report that disappears entirely is still a
        #    diff while its contents are not.
        /^[[:space:]]*warning: [^ ]+ is not on \$PATH/ ||
        /^[[:space:]]*all required dependencies present[[:space:]]*$/ {
            if (!in_report) {
                # The whole line, indentation included: a warning goes to
                # stderr unindented while "all present" is a say() with two
                # spaces, and that difference is itself host-dependent.
                print "@HOST-DEPENDENCY-REPORT@"
                in_report = 1
            }
            next
        }
        { in_report = 0; print }
    '
}

# A stable picture of a directory tree: type, path, and symlink target.
snapshot() {
    if [ ! -d "$1" ]; then
        printf '  (nothing)\n'
        return
    fi
    find "$1" -mindepth 1 \( -type f -o -type d -o -type l \) \
        -printf '%y %p -> %l\n' 2>/dev/null \
        | sed 's/ -> $//' \
        | normalise \
        | LC_ALL=C sort
}

# Some installers consult the running system. pgrep is stubbed to always fail
# so that waybar's "reload the running bar" branch is not a function of
# whether the machine running the tests happens to have waybar up.
STUB_BIN="$scratch/stub-bin"
mkdir -p "$STUB_BIN"
printf '#!/bin/sh\nexit 1\n' > "$STUB_BIN/pgrep"
chmod +x "$STUB_BIN/pgrep"

# uv is stubbed present so settuings' installer always reports the same venv
# strategy. PATH shadowing can make a command appear, never disappear, so the
# deterministic choice is the one that is always found. Nothing in the trace
# executes it: settuings' install side is not run here (SUPPORTS_INSTALL=0),
# and no other package consults uv.
printf '#!/bin/sh\nexit 0\n' > "$STUB_BIN/uv"
chmod +x "$STUB_BIN/uv"

# ---------------------------------------------------------------------------
# Per-package invocation, parameterised by a base directory so the clean
# sequence and the preexisting-files scenario get independent trees.
#
# Sets: INSTALL_ARGS, UNINSTALL_ARGS, TRACE_DIRS, HOME_DIR, and for
# PREEXISTING the destinations to seed (empty = section skipped).
# ---------------------------------------------------------------------------
SUPPORTS_DRYRUN=1
SUPPORTS_UNINSTALL=1
# --status is answered from a package's PAYLOAD, so only a package that has one
# can be asked. The flag defaults off and each package turns it on in the commit
# that gives it a payload, which keeps each golden moving exactly once.
SUPPORTS_STATUS=0
# An installer whose install side cannot run here (settuings builds a Python
# venv: slow, needs the network) still has an uninstall side worth pinning,
# and it is the half that deletes things. Such a package sets this to 0 and
# provides seed_installed(), which fabricates the layout an install would
# have left, so --uninstall can be traced without ever building anything.
SUPPORTS_INSTALL=1

# The subject: the package name without the repo-internal `ahrymx.` prefix, and
# so the name of the app directory, the launcher and the crash-log directory for
# a venv-shaped package. Derived rather than declared -- it was three hardcoded
# "settuings" strings in the SUPPORTS_INSTALL=0 sections until devpods became
# the second package to take that path, at which point those sections were
# seeding files in a directory its uninstall never looks at, and the golden
# recorded a scenario that tested nothing.
subject="${pkg#ahrymx.}"

# Most of these installers can either symlink or copy, and the sequences above
# only ever exercise whichever is the default. That matters for uninstall:
# recognising "we installed this" is a different test for a symlink (does it
# point into the checkout?) than for a copy (is it byte-identical to the
# source?), and an installer can get one right and the other wrong. Each
# package sets the flag that selects its non-default mode.
OTHER_MODE_ARGS=()

configure() {
    local base="$1"

    HOME_DIR="$base/home"
    XDG_CONFIG="$base/config"
    XDG_DATA="$base/data"
    XDG_STATE="$base/state"
    mkdir -p "$HOME_DIR"

    SEED_REAL=""
    SEED_FOREIGN=""
    # A second foreign link, for a package whose most dangerous destination is
    # not the one SEED_FOREIGN already covers. waybar has two: a payload row
    # placed by the library, and a `gen` row written by a heredoc, which is a
    # different code path with a different guard. Both links point at the same
    # file, so "foreign file still intact" answers for either.
    SEED_FOREIGN2=""
    OTHER_MODE_ARGS=()
    UNINSTALL_ARGS=(--uninstall)

    case "$pkg" in
        ahrymx.yazi)
            SUPPORTS_STATUS=1
            OTHER_MODE_ARGS=(--copy)
            INSTALL_ARGS=(--target "$base/config/yazi")
            UNINSTALL_ARGS=(--uninstall --target "$base/config/yazi")
            TRACE_DIRS=("$base/config")
            SEED_REAL="$base/config/yazi/init.lua"
            SEED_FOREIGN="$base/config/yazi/keymap.toml"
            ;;
        ahrymx.waybar)
            SUPPORTS_STATUS=1
            OTHER_MODE_ARGS=(--link)
            INSTALL_ARGS=(--target "$base/config/waybar" --bin-dir "$base/bin" \
                          --font-dir "$base/data/fonts")
            UNINSTALL_ARGS=(--uninstall --target "$base/config/waybar" --bin-dir "$base/bin" \
                            --font-dir "$base/data/fonts")
            TRACE_DIRS=("$base/config" "$base/bin" "$base/data")
            SEED_REAL="$base/config/waybar/style.css"
            SEED_FOREIGN="$base/bin/settuings-launch"
            # The generated config: written by a heredoc, not by lib_place,
            # so the payload's backup rules do not apply to it.
            SEED_FOREIGN2="$base/config/waybar/config.jsonc"
            ;;
        ahrymx.sway)
            SUPPORTS_STATUS=1
            OTHER_MODE_ARGS=(--link)
            INSTALL_ARGS=(--target "$base/config/sway")
            UNINSTALL_ARGS=(--uninstall --target "$base/config/sway")
            TRACE_DIRS=("$base/config")
            # The one destination, and the case the package exists for: a
            # config of the user's own, moved to config.bak.<stamp> and put
            # back by the uninstall.
            SEED_REAL="$base/config/sway/config"
            ;;
        ahrymx.wf-record-yad)
            SUPPORTS_STATUS=1
            OTHER_MODE_ARGS=(--copy)
            INSTALL_ARGS=(--bin-dir "$base/bin" --desktop-dir "$base/applications")
            UNINSTALL_ARGS=(--uninstall --bin-dir "$base/bin" --desktop-dir "$base/applications")
            TRACE_DIRS=("$base/bin" "$base/applications")
            SEED_REAL="$base/bin/wf-record-yad"
            SEED_FOREIGN="$base/applications/wf-record-yad.desktop"
            ;;
        ahrymx.usb-notify)
            SUPPORTS_STATUS=1
            OTHER_MODE_ARGS=(--copy)
            INSTALL_ARGS=(--bin-dir "$base/bin" --unit-dir "$base/config/systemd/user")
            UNINSTALL_ARGS=(--uninstall --bin-dir "$base/bin" \
                            --unit-dir "$base/config/systemd/user")
            TRACE_DIRS=("$base/bin" "$base/config")
            SEED_REAL="$base/bin/usb-notify"
            # The unit is a gen row, so the foreign seed goes there: a file
            # with no marker in it is not ours, and the trace is where that
            # distinction is recorded.
            SEED_FOREIGN="$base/config/systemd/user/usb-notify.service"
            ;;
        ahrymx.devpods)
            # devpods was a tools/ package and this profile traced
            # lib/install-tool.sh through it. It is a home/ package now -- a
            # Textual TUI with a virtualenv -- so it is traced the way
            # ahrymx.settuings is, and lib/install-tool.sh is covered by
            # ahrymx.nftables-generator below instead.
            #
            # Install is not traced: it builds a Python venv, which is slow and
            # needs the network. Uninstall is, because it is the half that
            # removes things, and seed_installed() can fabricate its input.
            SUPPORTS_INSTALL=0
            SUPPORTS_STATUS=1
            # --copy and --link are refused by this installer, so there is no
            # other mode to trace: OTHER_MODE_ARGS stays empty.
            #
            # --terminal is passed so detect_terminal's answer, which depends on
            # which terminal emulators the host has, stays out of the golden.
            INSTALL_ARGS=(-y --bin-dir "$base/bin" --app-dir "$base/data/devpods" \
                          --desktop-dir "$base/applications" --terminal "foot -e")
            UNINSTALL_ARGS=(--uninstall -y --bin-dir "$base/bin" \
                            --app-dir "$base/data/devpods" \
                            --desktop-dir "$base/applications")
            TRACE_DIRS=("$base/bin" "$base/data" "$base/applications")
            ;;
        ahrymx.flatpaks)
            # Trimmed from devpods' installer, so traced the same way and for
            # the same reasons: install builds a venv (slow, needs the
            # network), uninstall is the half that removes things, and
            # --terminal keeps the host's emulators out of the golden.
            SUPPORTS_INSTALL=0
            SUPPORTS_STATUS=1
            INSTALL_ARGS=(-y --bin-dir "$base/bin" --app-dir "$base/data/flatpaks" \
                          --desktop-dir "$base/applications" --terminal "foot -e")
            UNINSTALL_ARGS=(--uninstall -y --bin-dir "$base/bin" \
                            --app-dir "$base/data/flatpaks" \
                            --desktop-dir "$base/applications")
            TRACE_DIRS=("$base/bin" "$base/data" "$base/applications")
            ;;
        ahrymx.nftables-generator)
            # The tools/ trace. This profile is devpods' old one, renamed: it
            # exercises lib/install-tool.sh, the one installer the whole scope
            # shares, and the scope would otherwise have no golden at all now
            # that devpods has left it. One trace covers the mechanism; a
            # second tool would record the same transcript with a different
            # name in it.
            #
            # A tools/ package touches nothing but its own directory under
            # ~/Programs, so the snapshot is that directory alone.
            SUPPORTS_STATUS=1
            OTHER_MODE_ARGS=(--link)
            INSTALL_ARGS=(--programs-dir "$base/programs")
            UNINSTALL_ARGS=(--uninstall --programs-dir "$base/programs")
            TRACE_DIRS=("$base/programs")
            # A dir row, so the seed is a file inside the installed tree.
            SEED_REAL="$base/programs/nftables-generator/nftables-generator.html"
            ;;
        ahrymx.kitty-plugins)
            SUPPORTS_STATUS=1
            OTHER_MODE_ARGS=(--copy)
            INSTALL_ARGS=(--target "$base/config/kitty")
            UNINSTALL_ARGS=(--uninstall --target "$base/config/kitty")
            TRACE_DIRS=("$base/config")
            # kitty.conf is edited in place rather than replaced, so seeding it
            # exercises the managed block; the kitten path exercises the
            # directory install that used to be a silent ln -sfn.
            SEED_REAL="$base/config/kitty/kitty.conf"
            SEED_FOREIGN="$base/config/kitty/kittens/keybindings"
            ;;
        ahrymx.settuings)
            # Install is not traced -- it builds a Python venv, which is slow
            # and needs the network. Uninstall is, because it is the half that
            # runs rm -rf on a directory the user named, and seed_installed()
            # can fabricate its input without a venv.
            SUPPORTS_INSTALL=0
            SUPPORTS_STATUS=1
            # --terminal is passed so detect_terminal's answer, which depends
            # on which terminal emulators the host has, stays out of the golden.
            INSTALL_ARGS=(-y --bin-dir "$base/bin" --app-dir "$base/data/settuings" \
                          --desktop-dir "$base/applications" --terminal "foot -e")
            UNINSTALL_ARGS=(--uninstall -y --bin-dir "$base/bin" \
                            --app-dir "$base/data/settuings" \
                            --desktop-dir "$base/applications")
            TRACE_DIRS=("$base/bin" "$base/data" "$base/applications")
            ;;
        *)
            printf 'no trace recipe for package: %s\n' "$pkg" >&2
            exit 2
            ;;
    esac
}

# Fabricate the tree an install would have left behind, for a package whose
# install side cannot run here. The point is not fidelity to the real venv --
# it is that every path --uninstall touches exists, with recognisable content,
# so the golden records what survives and what does not.
seed_installed() {
    local base="$1"

    case "$pkg" in
        ahrymx.settuings)
            # What a real install leaves: a venv (pyvenv.cfg is the marker
            # python3 -m venv and uv both write), the console script pip put
            # in it, the generated launcher, the generated uninstall helper
            # and the desktop entry. The app payload lives inside the venv's
            # site-packages, not beside it, so there is no settuings/ here.
            local app="$base/data/settuings"
            mkdir -p "$app/venv/bin" "$base/bin" "$base/applications"
            printf 'home = /usr/bin\nversion = 3.13.5\n' > "$app/venv/pyvenv.cfg"
            printf '#!/usr/bin/env python3\nprint("stub")\n' > "$app/venv/bin/settuings"
            chmod +x "$app/venv/bin/settuings"
            printf '#!/usr/bin/env python3\nstub\n' > "$app/venv/bin/python"
            chmod +x "$app/venv/bin/python"
            # The marker line the real launcher carries; uninstall keys on it.
            {
                printf '#!/usr/bin/env bash\n'
                printf '# SettUings System Control Center Launcher\n'
                printf '"%s/venv/bin/settuings" "$@"\n' "$app"
            } > "$base/bin/settuings"
            chmod +x "$base/bin/settuings"
            # Carries the line uninstall keys on, which helpers generated
            # before the ownership check also carry.
            printf '#!/usr/bin/env bash\necho "Uninstalling SettUings..."\n' \
                > "$app/uninstall.sh"
            chmod +x "$app/uninstall.sh"
            printf '[Desktop Entry]\nName=System Settings (settuings)\nExec=%s/bin/settuings\n' \
                "$base" > "$base/applications/settuings.desktop"
            ;;
        ahrymx.devpods)
            # The same shape as settuings', for the same reason: a venv proved
            # by pyvenv.cfg, the console script pip put in it, and the three
            # generated files, each carrying the exact marker line its own
            # ownership test greps for. A marker that drifts here would make
            # this trace pass while the real uninstall became a no-op, so these
            # strings are the ones in install.sh verbatim.
            local dapp="$base/data/devpods"
            mkdir -p "$dapp/venv/bin" "$base/bin" "$base/applications"
            printf 'home = /usr/bin\nversion = 3.13.5\n' > "$dapp/venv/pyvenv.cfg"
            printf '#!/usr/bin/env python3\nprint("stub")\n' > "$dapp/venv/bin/devpods"
            chmod +x "$dapp/venv/bin/devpods"
            printf '#!/usr/bin/env python3\nstub\n' > "$dapp/venv/bin/python"
            chmod +x "$dapp/venv/bin/python"
            {
                printf '#!/usr/bin/env bash\n'
                printf '# devpods launcher, generated by install.sh\n'
                printf 'exec "%s/venv/bin/devpods" "$@"\n' "$dapp"
            } > "$base/bin/devpods"
            chmod +x "$base/bin/devpods"
            printf '#!/usr/bin/env bash\necho "Uninstalling devpods..."\n' \
                > "$dapp/uninstall.sh"
            chmod +x "$dapp/uninstall.sh"
            printf '[Desktop Entry]\nName=Dev Containers (devpods)\nExec=%s/bin/devpods\n' \
                "$base" > "$base/applications/devpods.desktop"
            ;;
        ahrymx.flatpaks)
            # devpods' seed with flatpaks' three marker lines, verbatim from
            # its install.sh, for the reason devpods' comment gives.
            local fapp="$base/data/flatpaks"
            mkdir -p "$fapp/venv/bin" "$base/bin" "$base/applications"
            printf 'home = /usr/bin\nversion = 3.13.5\n' > "$fapp/venv/pyvenv.cfg"
            printf '#!/usr/bin/env python3\nprint("stub")\n' > "$fapp/venv/bin/flatpaks"
            chmod +x "$fapp/venv/bin/flatpaks"
            printf '#!/usr/bin/env python3\nstub\n' > "$fapp/venv/bin/python"
            chmod +x "$fapp/venv/bin/python"
            {
                printf '#!/usr/bin/env bash\n'
                printf '# flatpaks launcher, generated by install.sh\n'
                printf 'exec "%s/venv/bin/flatpaks" "$@"\n' "$fapp"
            } > "$base/bin/flatpaks"
            chmod +x "$base/bin/flatpaks"
            printf '#!/usr/bin/env bash\necho "Uninstalling flatpaks..."\n' \
                > "$fapp/uninstall.sh"
            chmod +x "$fapp/uninstall.sh"
            printf '[Desktop Entry]\nName=Flatpak Permissions (flatpaks)\nExec=%s/bin/flatpaks\n' \
                "$base" > "$base/applications/flatpaks.desktop"
            ;;
    esac
}

# A backup filename carries a wall-clock stamp, and lib_backup_copy skips a
# backup whose file already exists -- which is right (it is what stops a .bak
# accumulating within one run) but makes this harness a race. A trace runs an
# install and then an uninstall as two processes, each taking its own stamp from
# date(1). Land both in the same second and the uninstall's backup is skipped;
# straddle the boundary and it is not, so one extra line and one extra .bak
# appear in the trace. kitty-plugins failed 2 runs in 30 this way, and 0 in 30
# a few minutes earlier, with nothing relevant changed between them.
#
# So the clock is replaced by a counter: one tick per installer invocation,
# formatted to look exactly like a real stamp so the normaliser still folds it
# to @STAMP@. Distinct ticks mean the goldens record the case a real user
# actually gets -- install today, uninstall next week -- rather than whichever
# side of a second boundary the test machine happened to be on.
#
# The counter lives in a file because transcript() calls run_installer inside a
# command substitution, and a variable incremented in a subshell is lost.
TRACE_CLOCK="$scratch/.trace-clock"

trace_stamp() {
    local n=1
    [ -f "$TRACE_CLOCK" ] && n=$(( $(cat "$TRACE_CLOCK") + 1 ))
    printf '%s' "$n" > "$TRACE_CLOCK"
    printf '20200101-%06d' "$n"
}

run_installer() {
    env -i \
        LIB_STAMP="$(trace_stamp)" \
        PATH="$STUB_BIN:/usr/local/bin:/usr/bin:/bin" \
        HOME="$HOME_DIR" \
        XDG_CONFIG_HOME="$XDG_CONFIG" \
        XDG_DATA_HOME="$XDG_DATA" \
        XDG_STATE_HOME="$XDG_STATE" \
        KITTY_CONFIG_DIRECTORY="$XDG_CONFIG/kitty" \
        TERM=dumb NO_COLOR=1 \
        bash "$PKG_DIR/install.sh" "$@" 2>&1
}

# Transcript, indented and normalised. Exit status is reported rather than
# fatal: an installer that starts failing is a diff, not a dead harness.
transcript() {
    local out status
    out="$(run_installer "$@")"
    status=$?
    printf '%s\n' "$out" | normalise | sed 's/^/    /'
    [ "$status" -eq 0 ] || printf '    [exit %d]\n' "$status"
}

# One --status reading, labelled. The exit code is part of what is pinned here:
# 0 installed, 1 absent, 2 partial, and transcript() prints a non-zero one.
status_report() {
    printf '  [%s]\n' "$1"
    if [ "$SUPPORTS_STATUS" -eq 1 ]; then
        transcript --status "${INSTALL_ARGS[@]}"
    else
        printf '    UNSUPPORTED\n'
    fi
}

snapshot_all() {
    local d
    for d in "${TRACE_DIRS[@]}"; do
        printf '  [%s]\n' "$(printf '%s' "$d" | normalise)"
        snapshot "$d" | sed 's/^/    /'
    done
}

printf 'PACKAGE %s\n' "$pkg"

#============================================================================
# The clean sequence: nothing is in the way of anything.
#============================================================================
configure "$scratch/clean"

printf '\n== DRYRUN ==\n'
if [ "$SUPPORTS_DRYRUN" -eq 1 ]; then
    transcript --dry-run "${INSTALL_ARGS[@]}"
    printf '  [filesystem after dry-run]\n'
    snapshot_all | sed 's/^/  /'
else
    printf '  UNSUPPORTED\n'
fi

#----------------------------------------------------------------------------
# Packages whose install side cannot run here get their own, shorter sequence:
# uninstall against a fabricated install, then uninstall against a tree this
# repo never touched. Those are the two cases where it deletes.
#----------------------------------------------------------------------------
if [ "$SUPPORTS_INSTALL" -eq 0 ]; then
    printf '\n== INSTALL ==\n'
    printf '  UNSUPPORTED (builds a Python venv; uninstall is traced below)\n'

    printf '\n== UNINSTALL-SEEDED ==\n'
    configure "$scratch/installed"
    seed_installed "$scratch/installed"
    printf '  [seeded as if installed]\n'
    snapshot_all | sed 's/^/  /'
    printf '  [uninstall transcript]\n'
    transcript "${UNINSTALL_ARGS[@]}"
    printf '  [filesystem]\n'
    snapshot_all | sed 's/^/  /'

    # The app dir is passed in by the caller, so --uninstall must cope with
    # being pointed at a directory full of someone else's files. Nothing here
    # was put there by this repo.
    printf '\n== UNINSTALL-FOREIGN ==\n'
    configure "$scratch/foreign"
    mkdir -p "$scratch/foreign/data/$subject/notes" "$scratch/foreign/bin"
    printf 'my own notes, not yours\n' > "$scratch/foreign/data/$subject/notes/keep.txt"
    printf 'a binary this repo has nothing to do with\n' > "$scratch/foreign/bin/$subject"
    printf '  [seeded]\n'
    snapshot_all | sed 's/^/  /'
    printf '  [uninstall transcript]\n'
    transcript "${UNINSTALL_ARGS[@]}"
    printf '  [filesystem -- must be unchanged from seeded]\n'
    snapshot_all | sed 's/^/  /'

    # The crash log is the one thing under the app dir that the installer did
    # not create: the app's own crash handler writes it, and both settuings and
    # devpods deliberately write under $XDG_DATA_HOME/<subject> rather than
    # --app-dir, because --app-dir can be /opt/<subject> for a system-wide
    # install, which the user running the app cannot write to.
    #
    # For a default install those two are the same directory, and that is all
    # the section above can trace, because the harness points --app-dir at
    # $XDG_DATA_HOME/settuings. So XDG_DATA_HOME is moved here to split them,
    # which is the configuration where looking only in --app-dir left the
    # real crash log behind after a successful-looking uninstall.
    printf '\n== UNINSTALL-SPLIT-CRASH-LOG ==\n'
    configure "$scratch/split"
    XDG_DATA="$scratch/split/xdg"
    TRACE_DIRS+=("$XDG_DATA")
    seed_installed "$scratch/split"
    mkdir -p "$XDG_DATA/$subject"
    printf 'written by the app, under XDG_DATA_HOME\n' \
        > "$XDG_DATA/$subject/crash.log"
    printf 'written by the app, under the app dir\n' \
        > "$scratch/split/data/$subject/crash.log"
    printf '  [seeded, with a crash log in each of the two locations]\n'
    snapshot_all | sed 's/^/  /'
    printf '  [uninstall transcript]\n'
    transcript "${UNINSTALL_ARGS[@]}"
    printf '  [filesystem -- both crash logs must be gone]\n'
    snapshot_all | sed 's/^/  /'

    # Same readings as the full sequence below, minus the ones that need an
    # install to have run: against a fabricated install, and against a tree this
    # repo never touched.
    printf '\n== STATUS ==\n'
    if [ "$SUPPORTS_STATUS" -eq 0 ]; then
        printf '  UNSUPPORTED (no payload yet)\n'
    else
        configure "$scratch/status-seeded"
        seed_installed "$scratch/status-seeded"
        status_report "against a fabricated install"

        configure "$scratch/status-foreign"
        mkdir -p "$scratch/status-foreign/bin"
        printf 'a binary this repo has nothing to do with\n' \
            > "$scratch/status-foreign/bin/settuings"
        status_report "over a binary of the user's at @SCRATCH@/status-foreign/bin/settuings"

        printf '  [and what it would place]\n'
        transcript --payload "${INSTALL_ARGS[@]}"
    fi
    exit 0
fi

printf '\n== INSTALL ==\n'
transcript "${INSTALL_ARGS[@]}"
snapshot_all

printf '\n== REINSTALL ==\n'
transcript "${INSTALL_ARGS[@]}"
snapshot_all

printf '\n== UNINSTALL ==\n'
if [ "$SUPPORTS_UNINSTALL" -eq 1 ]; then
    transcript "${UNINSTALL_ARGS[@]}"
    snapshot_all
else
    printf '  UNSUPPORTED\n'
fi

#============================================================================
# --status: the removal ownership test, read out instead of acted on.
#
# On its own base directory, with its own cycle, so the readings can be read as
# a sequence rather than interleaved into the sections above -- and so adding
# this section moves no line of any of them.
#
# The last reading is the one worth having. A status that called a file of the
# user's "installed" would be a worse lie than the drift the payload replaces:
# they would read --status, run --uninstall, and be told nothing happened.
#============================================================================
printf '\n== STATUS ==\n'
if [ "$SUPPORTS_STATUS" -eq 0 ]; then
    printf '  UNSUPPORTED (no payload yet)\n'
else
    configure "$scratch/status"
    status_report "before anything is installed"

    run_installer "${INSTALL_ARGS[@]}" > /dev/null 2>&1
    status_report "after a clean install"

    run_installer "${INSTALL_ARGS[@]}" > /dev/null 2>&1
    status_report "after installing again"

    if [ "$SUPPORTS_UNINSTALL" -eq 1 ]; then
        run_installer "${UNINSTALL_ARGS[@]}" > /dev/null 2>&1
        status_report "after uninstalling"
    fi

    # A file of the user's sitting at one of our destinations, with nothing else
    # installed: one row modified, the rest absent, so the verdict is partial.
    configure "$scratch/status-modified"
    if [ -n "$SEED_REAL" ]; then
        mkdir -p "$(dirname -- "$SEED_REAL")"
        printf 'the user wrote this and means to keep it\n' > "$SEED_REAL"
        status_report "over a file of the user's at $(printf '%s' "$SEED_REAL" | normalise)"
    fi

    printf '  [and what it would place]\n'
    transcript --payload "${INSTALL_ARGS[@]}"
fi

#============================================================================
# The safety contract: a real file and a foreign symlink are already sitting
# where the installer wants to write.
#
# Expected, and what the golden should show:
#   - the real file is moved to <name>.bak.<stamp>, contents intact
#   - the foreign symlink is likewise moved aside, never followed
#   - on uninstall neither is restored, but neither is deleted either, and
#     the foreign link is reported as kept
#============================================================================
# Seed every declared foreign link at one target, and say so.
seed_foreign_links() {
    local target="$1" link
    for link in "$SEED_FOREIGN" "$SEED_FOREIGN2"; do
        [ -n "$link" ] || continue
        mkdir -p "$(dirname -- "$link")"
        ln -sfn -- "$target" "$link"
        printf '    l %s -> %s\n' \
            "$(printf '%s' "$link" | normalise)" \
            "$(printf '%s' "$target" | normalise)"
    done
}

printf '\n== PREEXISTING ==\n'
configure "$scratch/seeded"

if [ -z "$SEED_REAL" ] && [ -z "$SEED_FOREIGN" ] && [ -z "$SEED_FOREIGN2" ]; then
    printf '  UNSUPPORTED (no backup contract yet)\n'
    exit 0
fi

SEED_TEXT='do not eat me'
foreign_target="$scratch/seeded/elsewhere/other.conf"
mkdir -p "$(dirname -- "$foreign_target")"
printf 'a file this repo has nothing to do with\n' > "$foreign_target"

printf '  [seeded]\n'
if [ -n "$SEED_REAL" ]; then
    mkdir -p "$(dirname -- "$SEED_REAL")"
    printf '%s\n' "$SEED_TEXT" > "$SEED_REAL"
    printf '    f %s (content: %s)\n' "$(printf '%s' "$SEED_REAL" | normalise)" "$SEED_TEXT"
fi
seed_foreign_links "$foreign_target"

printf '  [install transcript]\n'
transcript "${INSTALL_ARGS[@]}"
printf '  [filesystem]\n'
snapshot_all | sed 's/^/  /'

printf '  [backed-up contents]\n'
found_bak=0
while IFS= read -r bak; do
    found_bak=1
    printf '    %s: %s\n' \
        "$(printf '%s' "$bak" | normalise)" \
        "$(head -c 120 -- "$bak" 2>/dev/null | tr '\n' ' ' | sed 's/ *$//')"
done < <(find "$scratch/seeded" -name '*.bak.*' -type f 2>/dev/null | LC_ALL=C sort)
# A dangling-or-foreign symlink backup is not -type f, so list those too.
while IFS= read -r bak; do
    found_bak=1
    printf '    %s -> %s\n' \
        "$(printf '%s' "$bak" | normalise)" \
        "$(readlink -- "$bak" | normalise)"
done < <(find "$scratch/seeded" -name '*.bak.*' -type l 2>/dev/null | LC_ALL=C sort)
[ "$found_bak" -eq 1 ] || printf '    (nothing was backed up)\n'

if [ "$SUPPORTS_UNINSTALL" -eq 1 ]; then
    printf '  [uninstall transcript]\n'
    transcript "${UNINSTALL_ARGS[@]}"
    printf '  [filesystem]\n'
    snapshot_all | sed 's/^/  /'
fi

printf '  [foreign file still intact]\n'
if cmp -s <(printf 'a file this repo has nothing to do with\n') "$foreign_target"; then
    printf '    yes\n'
else
    printf '    NO -- the installer wrote through a symlink it did not own\n'
fi

#============================================================================
# The other half of the contract: --uninstall run against files the installer
# never put there. Nothing should be removed, and everything should be
# reported as kept. Reaching this branch needs a tree that was seeded but
# never installed into, which is why it is its own scenario.
#============================================================================
printf '\n== UNINSTALL-FOREIGN ==\n'
if [ "$SUPPORTS_UNINSTALL" -eq 0 ]; then
    printf '  UNSUPPORTED\n'
    exit 0
fi

configure "$scratch/foreign"
foreign_target2="$scratch/foreign/elsewhere/other.conf"
mkdir -p "$(dirname -- "$foreign_target2")"
printf 'a file this repo has nothing to do with\n' > "$foreign_target2"

printf '  [seeded]\n'
if [ -n "$SEED_REAL" ]; then
    mkdir -p "$(dirname -- "$SEED_REAL")"
    printf '%s\n' "$SEED_TEXT" > "$SEED_REAL"
    printf '    f %s\n' "$(printf '%s' "$SEED_REAL" | normalise)"
fi
seed_foreign_links "$foreign_target2"

printf '  [uninstall transcript]\n'
transcript "${UNINSTALL_ARGS[@]}"
printf '  [filesystem -- must be unchanged from seeded]\n'
snapshot_all | sed 's/^/  /'

#============================================================================
# The same install and uninstall, in the mode the sequences above do not use.
#
# This is where a uninstaller that only knows how to recognise one of the two
# shapes shows up: it installs cleanly and then reports every file as "not
# installed by this repo" and leaves it on disk.
#============================================================================
printf '\n== UNINSTALL-OTHER-MODE ==\n'
if [ "${#OTHER_MODE_ARGS[@]}" -eq 0 ]; then
    printf '  UNSUPPORTED (only one install mode)\n'
    exit 0
fi

configure "$scratch/othermode"
printf '  [install transcript: %s]\n' "${OTHER_MODE_ARGS[*]}"
transcript "${INSTALL_ARGS[@]}" "${OTHER_MODE_ARGS[@]}"
printf '  [filesystem]\n'
snapshot_all | sed 's/^/  /'
printf '  [uninstall transcript]\n'
transcript "${UNINSTALL_ARGS[@]}" "${OTHER_MODE_ARGS[@]}"
printf '  [filesystem -- nothing of ours should be left]\n'
snapshot_all | sed 's/^/  /'
