#!/usr/bin/env bash
#
# Tests for lib/pkgmgr.sh -- distro detection and the package-manager seam.
#
# Nothing here touches a real package manager. Detection runs against fixture
# os-release files via $PKG_OS_RELEASE, and the one function that would act
# (pkg_install) is only ever called with LIB_DRY=1, so it prints the command
# it would run instead of running it.
#
# No `set -e`: every check runs so one failure does not hide the rest.

set -uo pipefail

HERE="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)"
REPO="$(cd -- "$HERE/../.." && pwd)"

# shellcheck source-path=SCRIPTDIR/../..
# shellcheck source=lib/common.sh
. "$REPO/lib/common.sh"
# shellcheck source=lib/pkgmgr.sh
. "$REPO/lib/pkgmgr.sh"

PASS=0
FAIL=0
ok() { PASS=$((PASS + 1)); }
no() {
    FAIL=$((FAIL + 1))
    printf 'FAIL: %s\n' "$1" >&2
    [ $# -lt 3 ] || printf '  expected: %s\n  actual:   %s\n' "$2" "$3" >&2
}
is() { if [ "$2" = "$3" ]; then ok; else no "$1" "$2" "$3"; fi; }

SCRATCH="$(mktemp -d)"
trap 'rm -rf "$SCRATCH"' EXIT

# detect_from NAME <<'EOF' ... EOF  -- write a fixture and run pkg_detect
detect_from() {
    PKG_OS_RELEASE="$SCRATCH/os-release.$1"
    cat > "$PKG_OS_RELEASE"
    pkg_detect
}

#============================================================================
# Detection
#============================================================================

detect_from debian <<'EOF'
PRETTY_NAME="Debian GNU/Linux 13 (trixie)"
NAME="Debian GNU/Linux"
VERSION_ID="13"
ID=debian
HOME_URL="https://www.debian.org/"
EOF
is "debian -> apt"        "apt"    "$PKG_BACKEND"
is "debian -> distro id"  "debian" "$PKG_DISTRO"

detect_from ubuntu <<'EOF'
ID=ubuntu
ID_LIKE=debian
EOF
is "ubuntu -> apt" "apt" "$PKG_BACKEND"

# A derivative this file has never heard of still lands on its parent.
detect_from derivative <<'EOF'
ID=some-new-debian-remix
ID_LIKE="debian"
EOF
is "an unknown ID falls back to ID_LIKE"      "apt"                   "$PKG_BACKEND"
is "and keeps its own name as the distro"     "some-new-debian-remix" "$PKG_DISTRO"

detect_from manjaro <<'EOF'
ID=manjaro
ID_LIKE=arch
EOF
is "manjaro -> pacman" "pacman" "$PKG_BACKEND"

detect_from arch <<'EOF'
ID=arch
EOF
is "arch -> pacman" "pacman" "$PKG_BACKEND"

detect_from fedora <<'EOF'
ID=fedora
EOF
is "fedora -> dnf" "dnf" "$PKG_BACKEND"

detect_from rocky <<'EOF'
ID=rocky
ID_LIKE="rhel centos fedora"
EOF
is "rocky -> dnf" "dnf" "$PKG_BACKEND"

# ID wins over ID_LIKE when both are known: a distro that says it is Debian
# but is like Arch is treated as Debian.
detect_from both <<'EOF'
ID=debian
ID_LIKE=arch
EOF
is "ID is preferred over ID_LIKE" "apt" "$PKG_BACKEND"

detect_from quoted <<'EOF'
ID='debian'
EOF
is "single-quoted values are unquoted" "apt" "$PKG_BACKEND"

detect_from unknown <<'EOF'
ID=plan9
EOF
is "an unrecognised distro has no backend" "unknown" "$PKG_BACKEND"
is "but is still named"                    "plan9"   "$PKG_DISTRO"

detect_from empty <<'EOF'
PRETTY_NAME="something with no ID at all"
EOF
is "a file with no ID -> unknown distro" "unknown" "$PKG_DISTRO"
is "a file with no ID -> unknown backend" "unknown" "$PKG_BACKEND"

PKG_OS_RELEASE="$SCRATCH/does-not-exist"
pkg_detect
is "a missing os-release -> unknown" "unknown" "$PKG_BACKEND"

# os-release must be parsed, not sourced. A file that would run a command if
# sourced must not run it.
CANARY="$SCRATCH/canary"
detect_from hostile <<EOF
ID=debian
touch "$CANARY"
EOF
if [ -e "$CANARY" ]; then
    no "os-release must not be sourced (canary file was created)"
else
    ok
fi
is "and the fields are still read" "apt" "$PKG_BACKEND"

#============================================================================
# Logical names and probes
#============================================================================

PKG_BACKEND="apt"
is "a probe defaults to the package's own name" "jq"           "$(pkg_probe jq)"
is "wl-clipboard probes wl-copy"                "wl-copy"      "$(pkg_probe wl-clipboard)"
is "pulseaudio-utils probes pactl"              "pactl"        "$(pkg_probe pulseaudio-utils)"
is "libnotify-bin probes notify-send"           "notify-send"  "$(pkg_probe libnotify-bin)"
is "bluez probes bluetoothctl"                  "bluetoothctl" "$(pkg_probe bluez)"
is "a font package has no probe"                ""             "$(pkg_probe fonts-font-awesome)"
is "python3-venv has no probe"                  ""             "$(pkg_probe python3-venv)"
is "a logical name maps to itself on apt"       "wf-recorder"  "$(pkg_distro_name wf-recorder)"

# A tool installed from somewhere other than the distro must count as present.
# This is the case the probe exists for: dpkg has never heard of it.
STUB="$SCRATCH/stub-bin"
mkdir -p "$STUB"
printf '#!/bin/sh\nexit 0\n' > "$STUB/wl-copy"
chmod +x "$STUB/wl-copy"
if PATH="$STUB:$PATH" pkg_is_installed wl-clipboard; then
    ok
else
    no "a probe command on PATH counts as installed, whatever dpkg says"
fi

is "a package with no probe and no dpkg entry is missing" \
   "definitely-not-a-package" \
   "$(pkg_missing definitely-not-a-package)"

#============================================================================
# Commands, and the unimplemented backends
#============================================================================

PKG_BACKEND="apt"
is "apt install command" "sudo apt-get install -y waybar jq" "$(pkg_install_cmd waybar jq)"
PKG_BACKEND="pacman"
is "pacman install command" "sudo pacman -S --needed waybar jq" "$(pkg_install_cmd waybar jq)"
PKG_BACKEND="dnf"
is "dnf install command" "sudo dnf install -y waybar jq" "$(pkg_install_cmd waybar jq)"
PKG_BACKEND="unknown"
is "no backend, no command" "" "$(pkg_install_cmd waybar jq)"

PKG_BACKEND="apt"
if pkg_backend_implemented; then ok; else no "apt is implemented"; fi
PKG_BACKEND="pacman"
if pkg_backend_implemented; then no "pacman is not implemented yet"; else ok; fi

# Asked to install on a distro with no backend, pkg_install must fail rather
# than guess a command, and must still name what is needed.
PKG_DISTRO="manjaro"
PKG_BACKEND="pacman"
out="$( (LIB_DRY=0 pkg_install waybar jq) 2>&1 )"
status=$?
is "pkg_install fails on an unimplemented backend" 1 "$status"
for want in "no pacman backend yet" "waybar" "jq" "logical names"; do
    if [ -n "${out##*"$want"*}" ]; then
        no "the message mentions '$want'" "a message containing it" "$out"
    else
        ok
    fi
done

#============================================================================
# Not packaged on this distro
#============================================================================

PKG_BACKEND="apt"
hint="$(pkg_unavailable_hint yazi)"
if [ -z "$hint" ]; then
    no "yazi is flagged as not packaged on Debian"
else
    ok
fi
if [ -n "${hint##*github.com/sxyazi/yazi*}" ]; then
    no "the yazi hint says where to get it" "a URL" "$hint"
else
    ok
fi
is "a package that IS in Debian has no hint" "" "$(pkg_unavailable_hint waybar)"
PKG_BACKEND="pacman"
is "the hint is per-distro, and yazi is in the AUR" "" "$(pkg_unavailable_hint yazi)"

# A dry run prints the command and runs nothing; an unavailable package is
# warned about and dropped, and the rest are still installed.
PKG_BACKEND="apt"
out="$( (LIB_DRY=1 pkg_install yazi waybar jq) 2>&1 )"
if [ -n "${out##*"would: sudo apt-get install -y waybar jq"*}" ]; then
    no "a dry run prints the apt command without yazi" \
       "would: sudo apt-get install -y waybar jq" "$out"
else
    ok
fi
if [ -n "${out##*"not packaged in Debian 13"*}" ]; then
    no "a dry run still warns about the unavailable package" "the yazi hint" "$out"
else
    ok
fi
out="$( (LIB_DRY=1 pkg_install yazi) 2>&1 )"
if [ -z "${out##*apt-get*}" ]; then
    no "nothing to install means no apt command at all" "no apt-get" "$out"
else
    ok
fi

#============================================================================
# This machine
#============================================================================

PKG_OS_RELEASE="/etc/os-release"
pkg_detect
if [ "$PKG_BACKEND" = "unknown" ]; then
    printf 'note: this machine (%s) has no implemented backend\n' "$PKG_DISTRO"
else
    printf 'note: detected %s -> %s backend\n' "$PKG_DISTRO" "$PKG_BACKEND"
fi

printf '\n%d passed, %d failed\n' "$PASS" "$FAIL"
[ "$FAIL" -eq 0 ]
