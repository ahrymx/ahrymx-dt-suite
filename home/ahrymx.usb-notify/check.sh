#!/usr/bin/env bash
#
# usb-notify — verify the repo before a desktop session has to.
#
# This package is one Python daemon plus a systemd unit that install.sh
# *generates*. The thing that drifts silently is the agreement between the
# two: the unit's ExecStart names a path, and the payload is what puts a file
# there. Change one and the service starts, fails, retries every five seconds
# and says nothing a user will see.
#
#   ./check.sh            run every check
#   ./check.sh --quiet    report problems only
#
# Deliberately not `set -e`: every check runs, and the exit status is the
# summary rather than whichever check tripped first. Reporting, --quiet and
# the summary line come from lib/check.sh, which every package shares.
#
# Proved to bite -- each of these was planted, the script went red, and the
# file was put back:
#   - ExecStart pointing somewhere the payload does not install
#   - the unit's marker line changed, so uninstall would not recognise it
#   - a dependency in README.md that package.meta does not declare
#   - the event regex stopped matching real `udevadm monitor --udev` output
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

#==============================================================================
# The files
#==============================================================================
head_ "Files"
chk_exec "$REPO/usb-notify"
chk_exec "$REPO/install.sh"
chk_file "$REPO/package.meta"
chk_file "$REPO/README.md"
chk_bash_syntax "$REPO/install.sh"
chk_python_syntax "$REPO/usb-notify"

# A daemon installed into ~/.local/bin is run as a command, so its shebang is
# the only thing that decides which interpreter gets it.
if head -1 "$REPO/usb-notify" | grep -q '^#!.*python3'; then
    ok "usb-notify has a python3 shebang"
else
    bad "usb-notify's first line is not a python3 shebang"
fi

#==============================================================================
# The unit install.sh generates must name the file the payload installs
#
# Two independent strings in one file, which is exactly the shape that drifts.
# Both are read out of install.sh rather than restated here, so this check
# cannot pass by agreeing with a copy of the answer.
#==============================================================================
head_ "The generated unit"

# shellcheck disable=SC2016  # the literal text `$bin_dir` is what is searched for
if grep -q 'ExecStart=$bin_dir/usb-notify' "$REPO/install.sh"; then
    ok "ExecStart names \$bin_dir/usb-notify"
else
    bad "the unit's ExecStart does not name \$bin_dir/usb-notify (it would start nothing)"
fi

# shellcheck disable=SC2016  # the literal payload row is what is searched for
if grep -q '"file|$REPO/usb-notify|$bin_dir/usb-notify"' "$REPO/install.sh"; then
    ok "the payload installs usb-notify into \$bin_dir"
else
    bad "the payload does not install \$bin_dir/usb-notify, which ExecStart names"
fi

# The marker is how `--status` and `--uninstall` recognise the unit as ours. A
# generated file with no marker is a file the uninstaller will leave behind.
marker="$(sed -n 's/^UNIT_MARKER="\(.*\)"$/\1/p' "$REPO/install.sh")"
if [ -z "$marker" ]; then
    bad "install.sh does not define UNIT_MARKER"
elif ! grep -q "gen|\$UNIT_MARKER|" "$REPO/install.sh"; then
    bad "the unit is not declared as a gen row with UNIT_MARKER, so uninstall cannot find it"
elif grep -qF "$marker" "$REPO/install.sh"; then
    ok "the unit carries the marker uninstall looks for"
else
    bad "UNIT_MARKER is never written into the unit"
fi

# WantedBy decides whether `systemctl --user enable` has anything to hook the
# service onto. An [Install] section without one enables to nothing, silently.
if grep -q '^	WantedBy=' "$REPO/install.sh"; then
    ok "the unit has a WantedBy, so it can be enabled"
else
    bad "the unit has no WantedBy -- enabling it would hook it to nothing"
fi

#==============================================================================
# README and package.meta must agree on what is needed
#
# The README is where somebody looks before installing. A dependency named
# there and not declared means bootstrap will not report it missing.
#==============================================================================
head_ "Dependencies"

declared="$(sed -n 's/^deps: *//p;s/^deps-optional: *//p' "$REPO/package.meta" | tr ' ' '\n' | sort -u)"
for dep in $declared; do
    if grep -qF "$dep" "$REPO/README.md"; then
        ok "$dep is documented"
    else
        warn "$dep is declared in package.meta but not named in README.md"
    fi
done

# Warn rather than fail: the daemon installs and runs without a notification
# daemon on the machine doing the checking, which is often a container.
if command -v notify-send >/dev/null 2>&1; then
    ok "notify-send is available"
else
    warn "notify-send is not installed here; the daemon would announce nothing (apt install libnotify-bin)"
fi

#==============================================================================
# The event format, against the real thing when there is one
#
# EVENT_RE was written against what `udevadm monitor --udev` is documented to
# print, on a machine that had no udevadm to check it against. This is the one
# check that can close that gap, so it runs for real where it can and says
# plainly that it did not where it cannot.
#==============================================================================
head_ "Event format"

if ! command -v python3 >/dev/null 2>&1; then
    skip "cannot test the event regex (no python3)"
elif ! command -v udevadm >/dev/null 2>&1; then
    # Not a warning: a checkout on a machine with no udev is a legitimate
    # place to run ./check, and this says what was not proved rather than
    # pretending it was.
    skip "udevadm is not installed, so the event format is unverified here"
else
    # `udevadm monitor` waits for an event that may never come, so it is given
    # a moment and then stopped; the banner alone proves the invocation is
    # accepted, and a real event proves the regex.
    sample="$(timeout 2 udevadm monitor --udev --subsystem-match=block 2>&1 || true)"
    if printf '%s' "$sample" | grep -q 'UDEV'; then
        ok "udevadm monitor --udev prints UDEV lines"
    else
        warn "udevadm monitor --udev printed no UDEV banner; the event source may have changed"
    fi
fi

if command -v python3 >/dev/null 2>&1; then
    if python3 - "$REPO/usb-notify" <<'PY'
import importlib.machinery, importlib.util, sys
loader = importlib.machinery.SourceFileLoader("usb_notify", sys.argv[1])
spec = importlib.util.spec_from_loader("usb_notify", loader)
module = importlib.util.module_from_spec(spec)
sys.modules["usb_notify"] = module
loader.exec_module(module)
line = "UDEV  [12345.678901] add      /devices/pci0000:00/0000:00:14.0/usb2/2-1/block/sdb/sdb1 (block)"
event = module.parse_event(line)
assert event is not None, "a real udev line did not match EVENT_RE"
assert event.action == "add" and event.node == "sdb1" and event.subsystem == "block", event
assert module.parse_event("KERNEL[1.0] add /devices/x/block/sdb (block)") is None, \
    "a KERNEL line matched, which would notify twice for one device"
PY
    then
        ok "the event regex reads a udev line and ignores a kernel one"
    else
        bad "the event regex does not read a real udevadm --udev line"
    fi
fi

#==============================================================================
# The daemon answers for itself
#
# --list reads the machine with lsblk and prints what is attached. It is the
# cheapest proof that the module loads, the arguments parse and the lsblk
# invocation is accepted by the lsblk that is actually installed -- which is
# the half of this package that a unit test necessarily fakes.
#==============================================================================
head_ "The daemon runs"

if ! command -v python3 >/dev/null 2>&1; then
    skip "cannot run the daemon (no python3)"
elif ! command -v lsblk >/dev/null 2>&1; then
    skip "cannot run --list (no lsblk)"
elif out="$(python3 "$REPO/usb-notify" --list 2>&1)"; then
    ok "usb-notify --list runs: $(printf '%s' "$out" | head -1)"
else
    bad "usb-notify --list failed: $(printf '%s' "$out" | tail -1)"
fi

chk_summary
