#!/usr/bin/env bash
#
# diagnose.sh -- find out why settuings opens and closes at once, in one run.
#
#   home/ahrymx.settuings/diagnose.sh            run it in a terminal (kitty)
#   home/ahrymx.settuings/diagnose.sh --out FILE write the report there instead
#
# Writes one report file and prints its path; carry that file back instead of
# copying commands and answers across by hand. Nothing is installed, changed or
# removed. Each run of the app is stopped after a few seconds if it is still up,
# so the whole thing takes well under a minute and needs no key pressed.
#
# Deliberately independent of the code it is diagnosing: it does not import
# settuings to find out about settuings, and it does not trust the copy of the
# repo it sits in -- a copy off a USB stick already arrived with empty lib/
# files once, and a damaged settuings source would install the same way.
#
# Sections of the report:
#   1  where this is running: distro, terminal, session, locale
#   2  the copy of the repo: git status, empty / NUL-filled / unparseable files
#   3  the install: launcher, venv Python, Textual, installed copy vs source
#   4  three timed runs -- settuings, settuings --demo, a minimal Textual app --
#      each under a probe that records when the app starts, who asks it to
#      exit (with the stack), and how it ended
#
# Not `set -e`: every section runs even when an earlier one finds the problem.

set -uo pipefail

HERE="$(cd -- "$(dirname -- "$(readlink -f -- "${BASH_SOURCE[0]}")")" && pwd)"
REPO_ROOT="$(cd -- "$HERE/../.." && pwd)"

APP_DIR="${SETTUINGS_APP_DIR:-${XDG_DATA_HOME:-$HOME/.local/share}/settuings}"
BIN_DIR="${SETTUINGS_BIN_DIR:-$HOME/.local/bin}"
VENV_PY="$APP_DIR/venv/bin/python"
# How long a run may stay up before it counts as "starts and keeps running".
HOLD="${DIAGNOSE_HOLD:-4}"

OUT="$REPO_ROOT/settuings-diagnose-$(hostname 2>/dev/null || echo host)-$(date +%Y%m%d-%H%M%S).txt"

while [ $# -gt 0 ]; do
    case "$1" in
        --out)   OUT="${2-}"; [ -n "$OUT" ] || { echo "--out needs a file" >&2; exit 2; }; shift ;;
        --out=*) OUT="${1#*=}" ;;
        -h|--help) sed -n '2,25p' "${BASH_SOURCE[0]}" | sed 's/^# \{0,1\}//'; exit 0 ;;
        *) printf 'unknown option: %s\n' "$1" >&2; exit 2 ;;
    esac
    shift
done

: > "$OUT" || { echo "cannot write $OUT" >&2; exit 1; }

r()    { printf '%s\n' "$*" >> "$OUT"; }
sect() { r ""; r "=== $* ==="; printf '  %s\n' "$*"; }
cmd()  {  # cmd LABEL COMMAND... -- the command's output, indented, into the report
    r "--- $1"
    shift
    { "$@" 2>&1 || printf '[exit %s]\n' "$?"; } | sed 's/^/    /' >> "$OUT"
}

printf 'settuings diagnose -> %s\n' "$OUT"
if [ ! -t 0 ] || [ ! -t 1 ]; then
    printf 'warning: not attached to a terminal; the app runs below cannot start properly.\n' >&2
    printf '         run this from kitty (or any terminal), not from a pipe or a menu.\n' >&2
fi

#==============================================================================
sect "1  Where this is running"
#==============================================================================
r "date:        $(date -Is)"
r "host:        $(hostname 2>/dev/null)"
r "os:          $(. /etc/os-release 2>/dev/null; printf '%s' "${PRETTY_NAME:-?}")"
r "kernel:      $(uname -r)"
r "repo:        $REPO_ROOT"
r "tty:         $(tty 2>/dev/null) size $(stty size 2>/dev/null)"
for v in TERM COLORTERM TERM_PROGRAM KITTY_WINDOW_ID WAYLAND_DISPLAY SWAYSOCK \
         XDG_CURRENT_DESKTOP XDG_SESSION_TYPE DISPLAY LANG LC_ALL SHELL PATH; do
    r "$(printf '%-12s %s' "$v:" "${!v-<unset>}")"
done
cmd "locale" locale
command -v kitty >/dev/null 2>&1 && cmd "kitty --version" kitty --version
cmd "python3 --version" python3 --version

#==============================================================================
sect "2  The copy of the repo"
#==============================================================================
if [ -d "$REPO_ROOT/.git" ] && command -v git >/dev/null 2>&1; then
    cmd "git HEAD" git -C "$REPO_ROOT" log -1 --format='%h %s'
    # Modified files nobody edited are what a bad copy looks like.
    cmd "git status (M = differs from the commit)" git -C "$REPO_ROOT" status --short
else
    r "--- no .git (or no git): integrity read from the files alone"
fi

# A copy cut short leaves files empty, or full of NUL bytes where the data
# never arrived; either one is a file Python or bash reads without complaint
# or fails on in a way that names something else entirely.
python3 -I - "$REPO_ROOT" >> "$OUT" 2>&1 <<'PY'
import pathlib, sys
root = pathlib.Path(sys.argv[1])
dirs = [root / "lib", root / "bootstrap", root / "home/ahrymx.settuings/settuings",
        root / "home/ahrymx.settuings/install.sh", root / "home/ahrymx.settuings/pyproject.toml"]
files = []
for d in dirs:
    files += [d] if d.is_file() else [p for p in d.rglob("*") if p.is_file()
                                      and "__pycache__" not in p.parts and p.suffix != ".pyc"]
bad = 0
for p in sorted(files):
    data = p.read_bytes()
    rel = p.relative_to(root)
    if not data:
        print(f"    EMPTY      {rel}"); bad += 1
    elif b"\x00" in data:
        at = data.index(b"\0")
        print(f"    NUL BYTES  {rel} (from byte {at} of {len(data)})"); bad += 1
    elif p.suffix == ".py":
        try:
            compile(data, str(rel), "exec")
        except SyntaxError as e:
            print(f"    SYNTAX     {rel}: {e.msg} at line {e.lineno}"); bad += 1
print(f"--- {len(files)} files read, {bad} damaged")
PY

#==============================================================================
sect "3  The install"
#==============================================================================
r "app dir:     $APP_DIR"
r "launcher:    $BIN_DIR/settuings"
r "on PATH as:  $(command -v settuings 2>/dev/null || echo '<not on PATH>')"
if [ -f "$BIN_DIR/settuings" ]; then
    cmd "launcher contents" cat "$BIN_DIR/settuings"
else
    r "--- launcher missing"
fi

if [ ! -x "$VENV_PY" ]; then
    r "--- venv python missing: $VENV_PY"
    r "    nothing below can run; reinstall with ./bootstrap settuings"
else
    cmd "venv python" "$VENV_PY" -c 'import sys; print(sys.version)'
    # The question the launcher really asks. An empty file imports without a
    # word, so `import textual` proves nothing; importing a NAME from it does.
    cmd "does it import (no output = yes)" "$VENV_PY" -I -c \
        'from textual.app import App; from settuings.cli import main'
    # A venv written and then lost to a power cut keeps every file and none of
    # their contents. Empty __init__.py files are normal, so the count alone is
    # not the verdict; the files named after it are the ones that must not be.
    python3 -I - "$APP_DIR/venv" >> "$OUT" 2>&1 <<'PY'
import pathlib, sys
venv = pathlib.Path(sys.argv[1])
files = [p for p in venv.rglob("*") if p.is_file() and not p.is_symlink()]
empty = [p for p in files if p.stat().st_size == 0]
nul = [p for p in files if p.stat().st_size and b"\0" in p.read_bytes()[:65536] and p.suffix in (".py", "")]
print(f"--- venv files: {len(files)}, empty: {len(empty)}, NUL-filled text: {len(nul)}")
site = next(venv.glob("lib/python3*/site-packages"), None)
key = [venv / "bin/settuings"]
if site:
    key += [site / "settuings/cli.py", site / "settuings/ui/app.py",
            site / "textual/app.py", site / "rich/console.py", site / "pip/__main__.py"]
for p in key:
    if not p.exists():
        state = "missing"
    elif p.stat().st_size == 0:
        state = "EMPTY"
    elif b"\0" in p.read_bytes()[:65536]:
        state = "NUL BYTES"
    else:
        state = f"{p.stat().st_size} bytes"
    print(f"    {state:<12} {p.relative_to(venv)}")
PY
    cmd "packages" "$VENV_PY" -m pip list --disable-pip-version-check
    # pip installs a copy, not a link, so the venv can hold something other
    # than what the repo says -- an older install, or a damaged one.
    INSTALLED="$("$VENV_PY" -I -c 'import settuings, os; print(os.path.dirname(settuings.__file__))' 2>/dev/null)"
    r "--- installed package: ${INSTALLED:-<cannot import settuings>}"
    if [ -n "$INSTALLED" ]; then
        cmd "installed copy vs repo source (no output = identical)" \
            diff -rq -x __pycache__ -x '*.pyc' "$REPO_ROOT/home/ahrymx.settuings/settuings" "$INSTALLED"
    fi
fi
[ -f "$APP_DIR/crash.log" ] && cmd "crash.log (app dir)" cat "$APP_DIR/crash.log"

#==============================================================================
sect "4  Timed runs"
#==============================================================================
# The probe. It wraps Textual's App.run and App.exit before anything else
# imports them, so whatever asks the app to stop is caught with its stack, and
# it notes how main() and the process ended. After HOLD seconds a run still up
# is asked to exit by the probe itself, which the report marks as such.
PROBE="$(mktemp)"
trap 'rm -f "$PROBE"' EXIT
cat > "$PROBE" <<'PY'
import atexit, faulthandler, os, sys, threading, time, traceback

report = open(os.environ["DIAG_REPORT"], "a", buffering=1)
hold = float(os.environ["DIAG_HOLD"])
mode = os.environ["DIAG_MODE"]
t0 = time.monotonic()
stopping_by_probe = False
app_started = False

def log(*a):
    print("    [%5.2fs]" % (time.monotonic() - t0), *a, file=report)

faulthandler.enable(report)
atexit.register(lambda: log("process exiting"))

real_exit = sys.exit
def sys_exit_spy(code=None):
    log("sys.exit(%r) from:" % (code,))
    report.write("".join("        " + l for l in traceback.format_stack()[:-1]))
    real_exit(code)
sys.exit = sys_exit_spy

try:
    import textual, textual.app as ta
    log("textual", textual.__version__, "from", os.path.dirname(textual.__file__))
    ta.App
except BaseException:
    # Raised before any app could start, so nothing below would say why.
    log("VERDICT: Textual itself cannot be imported from this venv:")
    report.write(traceback.format_exc())
    real_exit(1)

real_run, real_app_exit = ta.App.run, ta.App.exit

def exit_spy(self, *a, **k):
    who = "the probe (still running after %ss: it works)" % hold if stopping_by_probe else "the app"
    log("App.exit%r requested by %s%s" % (a, who, "" if stopping_by_probe else ", from:"))
    if not stopping_by_probe:
        report.write("".join("        " + l for l in traceback.format_stack()[:-1]))
    return real_app_exit(self, *a, **k)

def run_spy(self, *a, **k):
    global app_started
    app_started = True
    log("App.run start:", type(self).__name__)
    def stop():
        global stopping_by_probe
        stopping_by_probe = True
        try:
            self.call_from_thread(self.exit)
        except Exception as e:
            log("probe could not stop the app:", repr(e))
    timer = threading.Timer(hold, stop)
    timer.daemon = True
    timer.start()
    try:
        result = real_run(self, *a, **k)
    except BaseException as e:
        log("App.run raised", repr(e))
        report.write(traceback.format_exc())
        raise
    finally:
        timer.cancel()
        # The app has given the terminal back; what settuings prints from here
        # on (its own crash message) belongs in the report.
        sys.stderr = report
    log("App.run returned %r: return_code=%r, _exception=%r, driver=%s" % (
        result, self.return_code, getattr(self, "_exception", None),
        type(getattr(self, "_driver", None)).__name__))
    if not stopping_by_probe:
        log("VERDICT: the app ended by itself %.2fs after starting" % (time.monotonic() - t0))
    else:
        log("VERDICT: the app stayed up; stopped by the probe")
    return result

ta.App.exit, ta.App.run = exit_spy, run_spy

def main():
    if mode == "minimal":
        from textual.widgets import Static
        class Minimal(ta.App):
            def compose(self):
                yield Static("diagnose: minimal Textual app")
        Minimal().run()
        return
    import settuings.cli as cli
    log("settuings from", os.path.dirname(cli.__file__))
    argv = ["--demo"] if mode == "demo" else []
    log("main(%r) start" % (argv,))
    rc = cli.main(argv)
    log("main returned %r" % (rc,))
    if not app_started:
        log("VERDICT: main() returned without ever starting the app")

try:
    main()
except BaseException:
    log("raised out of main:")
    report.write(traceback.format_exc())
    raise
PY

run_mode() {  # run_mode MODE -- one timed run under the probe
    local mode="$1" tlog rc
    tlog="$(mktemp)"
    r ""
    r "--- run: $mode"
    if [ ! -x "$VENV_PY" ]; then
        r "    skipped: no venv python"
        return
    fi
    printf '  running %s (up to %ss)...\n' "$mode" "$HOLD"
    # stderr stays on the terminal: Textual draws the app on stderr, so sending
    # it to a file would run every app blind. The probe writes errors to the
    # report itself.
    # --foreground: without it timeout puts the app in a background process
    # group, and the first thing Textual does -- set up the terminal -- stops
    # it with SIGTTOU. Every app then "hangs", which is a fault of this script.
    DIAG_REPORT="$OUT" DIAG_HOLD="$HOLD" DIAG_MODE="$mode" TEXTUAL_LOG="$tlog" \
        timeout --foreground "$((HOLD + 15))" "$VENV_PY" -X faulthandler "$PROBE"
    rc=$?
    # A run killed mid-frame can leave the terminal in the app's screen with no
    # cursor. Put it back so the next run, and the shell, are usable.
    printf '\033[?1049l\033[?25h\033[0m' 2>/dev/null
    stty sane 2>/dev/null
    r "    exit code $rc$( [ "$rc" -eq 124 ] && echo ' (hard timeout: the app hung)')"
    r "    Textual log: $(wc -l < "$tlog" 2>/dev/null || echo 0) lines; last 15:"
    tail -15 "$tlog" 2>/dev/null | sed 's/^/        /' >> "$OUT"
    rm -f "$tlog"
}

run_mode normal
run_mode demo
run_mode minimal

r ""
r "=== end ==="
printf '\nDone. Report: %s\n' "$OUT"
printf 'Copy it to the stick, then run sync before unplugging.\n'
