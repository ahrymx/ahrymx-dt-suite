#!/usr/bin/env bash
# ==============================================================================
# Waybar Taskbar Installer
#
# Installs or links the Waybar taskbar configuration into ~/.config/waybar
# and installs the settuings-launch helper script into ~/.local/bin
#
# Usage:
#   ./install.sh              copy configs into ~/.config/waybar
#   ./install.sh --link       symlink instead of copying
#   ./install.sh --dry-run    preview actions without modifying anything
#   ./install.sh --uninstall  remove links/files created by this script
#   ./install.sh --target DIR install into custom directory
#   ./install.sh --status     report whether each destination is installed
#   ./install.sh --payload    list what this package would place
#   ./install.sh --reset-config  discard your settuings answers and start clean
#
# The config waybar reads is generated. config.base.jsonc is ours and is
# replaced every install; settuings.jsonc is yours and is never touched by this
# script; config.jsonc is made from the two and is stamped as generated. That is
# what lets an update land without discarding what you set in settuings.
# ==============================================================================

set -euo pipefail

REPO="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)"
SCRIPTS_SRC="$REPO/scripts"

# Walk up for the shared library rather than assuming a depth, so this keeps
# working if the package moves. Runs standalone; bootstrap is not required.
REPO_ROOT="$REPO"
while [ "$REPO_ROOT" != / ] && [ ! -f "$REPO_ROOT/lib/common.sh" ]; do
    REPO_ROOT="$(dirname -- "$REPO_ROOT")"
done
if [ ! -f "$REPO_ROOT/lib/common.sh" ]; then
    printf 'error: cannot find lib/common.sh above %s\n' "$REPO" >&2
    exit 1
fi
# shellcheck source-path=SCRIPTDIR/../..
# shellcheck source=lib/common.sh
. "$REPO_ROOT/lib/common.sh"

# Waybar defaults to copy, unlike the other packages: a bar you edit in the
# repo and reload is the unusual case, not the normal one. Do not "unify" this
# -- it changes what a plain re-run does on an existing machine.
LIB_MODE=copy

# Links may point anywhere in the checkout, and
# a link of ours is reclaimed rather than backed up -- both as before.
lib_set_owner_root "$REPO_ROOT"
# shellcheck disable=SC2034  # read by lib/common.sh, which shellcheck cannot follow
LIB_REPLACE_OWNED_LINKS=1

target=""
bin_dir="${HOME}/.local/bin"
font_dir="${XDG_DATA_HOME:-$HOME/.local/share}/fonts"
reset_config=0

usage() {
    cat <<-EOF
	Waybar Taskbar Package Installer

	  ./install.sh              install (copy) configs into ~/.config/waybar
	  ./install.sh --link       symlink configs instead of copying
	  ./install.sh --dry-run    preview actions without modifying anything
	  ./install.sh --uninstall  remove files/links created by this script
	  ./install.sh --target DIR install into custom directory
	  ./install.sh --bin-dir DIR install launcher into custom bin dir
	  ./install.sh --font-dir DIR install the icon font into custom font dir
	  ./install.sh --copy       copy configs (the default; here for symmetry)
	  ./install.sh --status     report whether each destination is installed
	  ./install.sh --payload    list what this package would place
	  ./install.sh --reset-config  remove your settuings answers, then generate
	  ./install.sh -h|--help    this

	Existing configs are backed up to <name>.bak.<timestamp> before replacement.

	config.jsonc is generated from config.base.jsonc (ours, replaced every
	install) and settuings.jsonc (yours, never touched). --reset-config removes
	the latter, which is the only thing here that discards your settings.
	EOF
}

lib_parse_common_args "$@"
set -- "${LIB_ARGS_REST[@]}"

while [ $# -gt 0 ]; do
    case "$1" in
        --target)    target="${2-}"; [ -n "$target" ] || die "--target needs a directory"; shift ;;
        --target=*)  target="${1#*=}" ;;
        --bin-dir)   bin_dir="${2-}"; [ -n "$bin_dir" ] || die "--bin-dir needs a directory"; shift ;;
        --bin-dir=*) bin_dir="${1#*=}" ;;
        --font-dir)   font_dir="${2-}"; [ -n "$font_dir" ] || die "--font-dir needs a directory"; shift ;;
        --font-dir=*) font_dir="${1#*=}" ;;
        --reset-config) reset_config=1 ;;
        -h|--help)   usage; exit 0 ;;
        *)           printf 'unknown option: %s\n\n' "$1" >&2; usage >&2; exit 2 ;;
    esac
    shift
done

if [ -z "$target" ]; then
    target="${XDG_CONFIG_HOME:-$HOME/.config}/waybar"
fi

# ==============================================================================
# What this package owns
#
# Stated once, in the order it is installed; removal walks it backwards.
#
# Two rows exist only because of history and are worth reading as such. The
# bin_dir copy of cpu-sensors keeps the name waybar-cpu-sensors across the
# .sh -> .py rename, so a bar that already calls it keeps working; and the
# legacy row reclaims the name this script used to install under $target, so an
# existing install is not orphaned by that rename. Both shapes of the old name
# are reclaimed: a copy, because its bytes still equal the renamed source, and a
# link, because readlink reports a path under this repo even though that path no
# longer exists. On a machine where its bytes have since changed it is reported
# and left, which is the most an ownership test can honestly do.
# ==============================================================================
#
# config.jsonc is a `gen` row, not a file row, and that single change is what
# makes an update non-destructive. A file row is backed up and overwritten on
# every run, which is what used to throw away everything set in settuings. A gen
# row is written by this script instead of by the payload walker, is recognised
# as ours by the marker line the generator stamps into it, and is rebuilt from
# config.base.jsonc plus whatever answers are already on the machine.
# -----------------------------------------------------------------------------
GEN_MARKER="generated by waybar-config"

PAYLOAD=(
    "file|$REPO/config.jsonc|$target/config.base.jsonc"
    "gen|$GEN_MARKER|$target/config.jsonc"
    "file|$REPO/style.css|$target/style.css"

    # Waybar reads either "config" or "config.jsonc", so the former points at
    # the latter and both names work. Relative on purpose, so it survives the
    # directory being moved -- and that relative target is exactly why this
    # needs a link row rather than a file row.
    "link|config.jsonc|$target/config"

    "file|$SCRIPTS_SRC/settuings-launch.sh|$bin_dir/settuings-launch"
    "file|$SCRIPTS_SRC/cpu-sensors.py|$target/scripts/cpu-sensors.py"
    "file|$SCRIPTS_SRC/disks.py|$target/scripts/disks.py"
    "file|$SCRIPTS_SRC/cpu-sensors.py|$bin_dir/waybar-cpu-sensors"
    "file|$SCRIPTS_SRC/waybar-config.py|$target/scripts/waybar-config.py"
    "file|$SCRIPTS_SRC/waybar-config.py|$bin_dir/waybar-config"
    "file|$SCRIPTS_SRC/audio-cycle.py|$target/scripts/audio-cycle.py"
    "file|$SCRIPTS_SRC/audio-cycle.py|$bin_dir/waybar-audio-cycle"
    "file|$SCRIPTS_SRC/clock.py|$target/scripts/clock.py"
    "file|$SCRIPTS_SRC/clock.py|$bin_dir/waybar-clock"
    "file|$SCRIPTS_SRC/bluetooth-devices.py|$target/scripts/bluetooth-devices.py"
    "file|$SCRIPTS_SRC/bluetooth-devices.py|$bin_dir/waybar-bluetooth"
    "file|$SCRIPTS_SRC/removable-drives.py|$target/scripts/removable-drives.py"
    "file|$SCRIPTS_SRC/removable-drives.py|$bin_dir/waybar-removable-drives"

    "legacy|$SCRIPTS_SRC/cpu-sensors.py|$target/scripts/cpu-sensors.sh"

    # Nearly every icon on the bar is a Nerd Fonts Material Design glyph
    # (U+F0000 and up). Debian packages no Nerd Font, and fonts-font-awesome
    # has none of them, so a fresh machine drew empty boxes for the network,
    # battery, power and tray modules. The symbols-only font is vendored
    # (MIT, fonts/LICENSE-nerd-fonts) so the bar is whole offline too;
    # check.sh proves it covers every glyph the bar uses.
    "file|$REPO/fonts/SymbolsNerdFont-Regular.ttf|$font_dir/SymbolsNerdFont-Regular.ttf"
)

lib_payload_modes ahrymx.waybar

# fontconfig caches what is in each font directory; a running waybar only sees
# the icon font after the cache knows about it. Absent fc-cache is not an
# error: fontconfig rescans on its own, just not straight away. Silent, and
# skipped under --dry-run, so a transcript reads the same on a host without
# fontconfig -- the golden traces would otherwise depend on the machine.
refresh_fonts() {
    [ "$LIB_DRY" -eq 0 ] || return 0
    if command -v fc-cache >/dev/null 2>&1; then
        fc-cache -f -- "$font_dir" >/dev/null 2>&1 || true
    fi
}

# ==============================================================================
# Uninstall Mode
# ==============================================================================
if [ "$LIB_UNINSTALL" -eq 1 ]; then
    say "Uninstalling Waybar taskbar configs linked from $REPO..."
    lib_payload_remove
    refresh_fonts
    lib_report_removal
    exit 0
fi

# ==============================================================================
# Install / Link Mode
# ==============================================================================
say "Installing Waybar taskbar to $target (mode: $LIB_MODE)..."
run mkdir -p -- "$target"
run mkdir -p -- "$target/scripts"
run mkdir -p -- "$bin_dir"
run mkdir -p -- "$font_dir"

lib_payload_install
refresh_fonts

# The payload places the files; these are the ones that have to be executable
# afterwards.
run chmod +x "$bin_dir/settuings-launch"
run chmod +x "$target/scripts/cpu-sensors.py"
run chmod +x "$target/scripts/disks.py"
run chmod +x "$bin_dir/waybar-cpu-sensors"
run chmod +x "$target/scripts/waybar-config.py"
run chmod +x "$bin_dir/waybar-config"
run chmod +x "$target/scripts/audio-cycle.py"
run chmod +x "$bin_dir/waybar-audio-cycle"
run chmod +x "$target/scripts/clock.py"
run chmod +x "$bin_dir/waybar-clock"
run chmod +x "$target/scripts/bluetooth-devices.py"
run chmod +x "$bin_dir/waybar-bluetooth"

# ==============================================================================
# The config waybar actually reads
#
# Generated here rather than copied, from the base just installed and whatever
# answers settuings has already written. --reset-config is the one way to lose
# those answers, and it has to say so, because nothing else in this installer
# throws away something the user chose.
# ==============================================================================
answers="$target/settuings.jsonc"
if [ "$reset_config" -eq 1 ]; then
    if [ -e "$answers" ]; then
        say "  discarding your settuings answers: $answers"
    fi
    run rm -f -- "$answers"
elif [ -e "$answers" ]; then
    say "  keeping your settuings answers: $answers"
fi

# Clear the destination before generating, so a symlink the user put there is
# saved rather than lost. waybar-config.py writes to a .tmp and renames, so it
# replaces such a link instead of writing through it -- the target survives,
# but the link is gone and nothing says so, which is the only destination in
# this installer the payload's backup rules never covered. (settuings' heredocs
# are the worse version of the same hole: `cat >` does follow the link.)
# Our own generated file carries GEN_MARKER and is removed rather than backed
# up, so regenerating does not leave a .bak behind on every run.
[ "$LIB_DRY" -eq 1 ] || lib_backup_generated "$target/config.jsonc" "$GEN_MARKER"

if [ "$LIB_DRY" -eq 1 ]; then
    say "  would: generate $target/config.jsonc from config.base.jsonc"
elif ! python3 "$target/scripts/waybar-config.py" generate \
        --base "$target/config.base.jsonc" \
        --answers "$answers" \
        --out "$target/config.jsonc"; then
    die "could not generate $target/config.jsonc"
else
    # Said even though nothing went wrong: this is the one file here that is
    # written by neither a copy nor a link, and a transcript that never mentions
    # it reads as though the bar's config was not installed at all.
    say "  generated $target/config.jsonc from config.base.jsonc"
fi

#==============================================================================
# What the bar expects to find on the system
#
# config.jsonc calls wf-record-yad and settuings-launch from its modules, and
# settuings-launch needs settuings itself. This installer used to reach into
# ../wf-record-yad and install that package's binary on its behalf, which put
# a copy over the symlink wf-record-yad's own installer had just made and
# meant installing waybar quietly installed something else. It is a declared
# `needs` in package.meta now, so wf-record-yad installs itself and the only
# job left here is to say what is missing.
#==============================================================================

say "Dependencies:"
missing=0
need_cmd waybar "required; nothing will display without it" || missing=$((missing + 1))
need_cmd python3 \
    "required; it generates the config and runs the cpu-sensors module" \
    || missing=$((missing + 1))
need_cmd wf-record-yad \
    "needed by the custom/wf-record module; install the wf-record-yad package" || true
need_cmd settuings \
    "needed by settuings-launch, which several modules call on click" || true
need_cmd sensors "needed by the cpu-sensors module; install lm-sensors" || true
# Either one will do -- audio-cycle prefers pactl and falls back to wpctl --
# so this is only worth saying when BOTH are absent.
if ! command -v pactl >/dev/null 2>&1 && ! command -v wpctl >/dev/null 2>&1; then
    need_cmd pactl \
        "needed to switch audio output from the bar; wpctl also works" || true
fi
need_cmd jq      "needed by some module scripts" || true
if [ "$missing" -eq 0 ]; then
    say "  all required dependencies present"
fi

say "Waybar taskbar installation complete!"
if [ "$LIB_DRY" -eq 0 ] && command -v pkill >/dev/null 2>&1 && pgrep -x waybar >/dev/null 2>&1; then
    if command -v systemctl >/dev/null 2>&1 && systemctl --user is-active --quiet waybar.service 2>/dev/null; then
        say "Restarting Waybar service via systemctl..."
        systemctl --user restart waybar.service || true
    else
        say "Restarting running Waybar instance..."
        pkill -x waybar 2>/dev/null || true
        sleep 0.5
        if command -v waybar >/dev/null 2>&1; then
            nohup waybar >/dev/null 2>&1 &
        fi
    fi
else
    say "To restart running Waybar: systemctl --user restart waybar || (pkill -x waybar && waybar &)"
fi
