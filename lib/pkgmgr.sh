#!/usr/bin/env bash
#
# lib/pkgmgr.sh -- the one place that knows about distro package managers.
#
# Only the apt backend is implemented, because Debian is the only distro this
# repo is tested on. pacman and dnf are registered so that running on Arch or
# Fedora produces a useful message with the right package list rather than a
# wrong command or a confusing failure. Adding a distro means filling in one
# backend here and nothing else.
#
# Sourced by ./bootstrap, after lib/common.sh.

# Overridable so detection can be tested against a fixture.
PKG_OS_RELEASE="${PKG_OS_RELEASE:-/etc/os-release}"

PKG_DISTRO="${PKG_DISTRO:-}"
PKG_BACKEND="${PKG_BACKEND:-}"

#=============================================================================
# Detection
#=============================================================================

# pkg_detect -- set PKG_DISTRO and PKG_BACKEND from os-release.
#
# os-release is parsed rather than sourced. It is documented as shell-
# compatible, but sourcing a file to read two fields means executing whatever
# is in it, and a bootstrap script that runs before anything else is the
# wrong place to start making that kind of exception.
pkg_detect() {
    local line id="" id_like=""

    PKG_DISTRO="unknown"
    PKG_BACKEND="unknown"

    [ -r "$PKG_OS_RELEASE" ] || return 0

    while IFS= read -r line || [ -n "$line" ]; do
        case "$line" in
            ID=*)      id="${line#ID=}" ;;
            ID_LIKE=*) id_like="${line#ID_LIKE=}" ;;
        esac
    done < "$PKG_OS_RELEASE"

    # Values may be quoted; ID_LIKE is a space-separated list.
    id="${id%\"}";      id="${id#\"}";      id="${id%\'}";      id="${id#\'}"
    id_like="${id_like%\"}"; id_like="${id_like#\"}"
    id_like="${id_like%\'}"; id_like="${id_like#\'}"

    [ -n "$id" ] && PKG_DISTRO="$id"

    # ID first, then ID_LIKE, so a derivative that names itself still lands on
    # its parent's package manager.
    local candidate
    for candidate in "$id" $id_like; do
        case "$candidate" in
            debian|ubuntu|raspbian|linuxmint|pop|devuan)
                PKG_BACKEND="apt"; return 0 ;;
            arch|archlinux|manjaro|endeavouros)
                PKG_BACKEND="pacman"; return 0 ;;
            fedora|rhel|centos|rocky|almalinux)
                PKG_BACKEND="dnf"; return 0 ;;
        esac
    done

    return 0
}

pkg_backend_implemented() { [ "$PKG_BACKEND" = "apt" ]; }

#=============================================================================
# Logical names
#
# package.meta carries logical names. The mapping to a distro's own names
# lives here, so adding a distro touches one file. For apt almost every
# logical name is already the Debian name, which is why this map is small.
#=============================================================================

# pkg_distro_name LOGICAL -- the package name to pass to the package manager.
#
# Every logical name this repo uses is already its Debian name, so there is
# nothing to translate yet and this is the identity. It is still a function
# rather than nothing, because it is where a `case "$PKG_BACKEND" in` goes the
# first time a distro names something differently -- and because that keeps
# the knowledge in this file instead of in six package.meta files.
pkg_distro_name() { printf '%s' "$1"; }

# pkg_probe LOGICAL -- a command whose presence on $PATH proves this package
# is usable, or nothing when there is no such command.
#
# This exists because several of these tools are commonly installed from
# somewhere other than the distro: kitty from its own installer into
# ~/.local/kitty.app (settuings' own terminal detection looks there), yazi
# from a release tarball or cargo, fzf from git. Asking dpkg alone would tell
# someone to install software they already have.
pkg_probe() {
    case "$1" in
        wl-clipboard)       printf 'wl-copy' ;;
        pulseaudio-utils)   printf 'pactl' ;;
        libnotify-bin)      printf 'notify-send' ;;
        network-manager)    printf 'nmcli' ;;
        libglib2.0-bin)     printf 'gsettings' ;;
        bluez)              printf 'bluetoothctl' ;;
        wireplumber)        printf 'wpctl' ;;
        udev)               printf 'udevadm' ;;
        util-linux)         printf 'lsblk' ;;
        systemd)            printf 'systemctl' ;;
        # No command of their own: a set of files, and a stdlib module.
        fonts-font-awesome) printf '' ;;
        fonts-jetbrains-mono) printf '' ;;
        fonts-noto-color-emoji) printf '' ;;
        python3-venv)       printf '' ;;
        # The common case: the package is named after its command.
        *)                  printf '%s' "$1" ;;
    esac
}

# pkg_unavailable_hint LOGICAL -- why this cannot be installed by the package
# manager on this distro, and what to do instead. Empty when it can.
pkg_unavailable_hint() {
    case "$PKG_BACKEND:$1" in
        apt:yazi)
            printf 'not packaged in Debian 13 -- install a release from %s, or: cargo install --locked yazi-fm yazi-cli' \
                'https://github.com/sxyazi/yazi/releases'
            ;;
        *) printf '' ;;
    esac
}

#=============================================================================
# Queries
#=============================================================================

# pkg_is_installed LOGICAL -- true if the tool is usable, by either test.
pkg_is_installed() {
    local probe
    probe="$(pkg_probe "$1")"
    if [ -n "$probe" ] && command -v "$probe" >/dev/null 2>&1; then
        return 0
    fi
    pkg_backend_is_installed "$(pkg_distro_name "$1")"
}

pkg_backend_is_installed() {
    case "$PKG_BACKEND" in
        apt)
            command -v dpkg-query >/dev/null 2>&1 || return 1
            [ "$(dpkg-query -W -f='${db:Status-Status}' -- "$1" 2>/dev/null)" = "installed" ]
            ;;
        *)
            # No backend: nothing can be confirmed installed, so everything is
            # reported missing and the caller prints a list to install by hand.
            return 1
            ;;
    esac
}

# pkg_missing LOGICAL... -- print, one per line, those that are not installed.
pkg_missing() {
    local logical
    for logical in "$@"; do
        pkg_is_installed "$logical" || printf '%s\n' "$logical"
    done
}

# pkg_install_cmd LOGICAL... -- the one-line command that would install them.
pkg_install_cmd() {
    local names=() logical
    for logical in "$@"; do
        names+=("$(pkg_distro_name "$logical")")
    done
    case "$PKG_BACKEND" in
        apt)    printf 'sudo apt-get install -y %s' "${names[*]}" ;;
        pacman) printf 'sudo pacman -S --needed %s' "${names[*]}" ;;
        dnf)    printf 'sudo dnf install -y %s' "${names[*]}" ;;
        *)      printf '' ;;
    esac
}

#=============================================================================
# Acting
#=============================================================================

# pkg_install LOGICAL... -- install them, honouring $LIB_DRY.
#
# Only ever called when the caller passed --install-deps: installing system
# packages is a privileged, machine-wide action and is not something this repo
# does as a side effect of being run.
pkg_install() {
    [ $# -gt 0 ] || return 0

    if ! pkg_backend_implemented; then
        warn "no $PKG_BACKEND backend yet -- install these by hand:"
        local logical
        for logical in "$@"; do
            printf '    %s\n' "$logical" >&2
        done
        warn "(those are this repo's logical names; on $PKG_DISTRO they may differ)"
        return 1
    fi

    local names=() logical hint
    for logical in "$@"; do
        hint="$(pkg_unavailable_hint "$logical")"
        if [ -n "$hint" ]; then
            warn "$logical: $hint"
            continue
        fi
        names+=("$(pkg_distro_name "$logical")")
    done

    [ "${#names[@]}" -gt 0 ] || return 0

    # Deliberately not quoted into one argument: apt-get takes one package
    # name per argument.
    run sudo apt-get install -y "${names[@]}"
}
