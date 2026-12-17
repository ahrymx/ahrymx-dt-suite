#!/usr/bin/env bash
# ==============================================================================
# kitty-plugins — install the keybindings kitten into your Kitty config.
#
#   ./install.sh              symlink the kitten into your kitty config dir
#   ./install.sh --copy       copy instead, for machines you don't develop on
#   ./install.sh --dry-run    print what would happen, touch nothing
#   ./install.sh --uninstall  remove the kitten and the kitty.conf block
#   ./install.sh --target DIR use a kitty config dir other than the default
#   ./install.sh --key KEY    bind a different key (default: ctrl+shift+k)
#   ./install.sh --status     report whether each destination is installed
#   ./install.sh --payload    list what this package would place
#
# The block also maps Ctrl+Shift+numpad-/ to new_tab and Ctrl+Shift+numpad-*
# to close_tab.
#
# kitty.conf is edited only inside a marker-delimited block, so uninstall can
# take out exactly its own lines, and anything already in place is moved aside
# to <name>.bak.<timestamp> rather than overwritten.
# ==============================================================================

set -euo pipefail

SCRIPT_DIR="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)"

# Walk up for the shared library rather than assuming a depth, so this keeps
# working if the package moves. Runs standalone; bootstrap is not required.
REPO_ROOT="$SCRIPT_DIR"
while [ "$REPO_ROOT" != / ] && [ ! -f "$REPO_ROOT/lib/common.sh" ]; do
    REPO_ROOT="$(dirname -- "$REPO_ROOT")"
done
if [ ! -f "$REPO_ROOT/lib/common.sh" ]; then
    printf 'error: cannot find lib/common.sh above %s\n' "$SCRIPT_DIR" >&2
    exit 1
fi
# shellcheck source-path=SCRIPTDIR/../..
# shellcheck source=lib/common.sh
. "$REPO_ROOT/lib/common.sh"

lib_set_owner_root "$REPO_ROOT"
# shellcheck disable=SC2034  # read by lib/common.sh, which shellcheck cannot follow
LIB_REPLACE_OWNED_LINKS=1

BLOCK_NAME="kitty-plugins"
DEFAULT_KEY="ctrl+shift+k"

key="$DEFAULT_KEY"
target=""

usage() {
    cat <<-EOF
	kitty-plugins — install the keybindings kitten into your Kitty config.

	  ./install.sh              symlink the kitten into your kitty config dir
	  ./install.sh --copy       copy instead
	  ./install.sh --dry-run    print what would happen, touch nothing
	  ./install.sh --uninstall  remove the kitten and the kitty.conf block
	  ./install.sh --target DIR use a kitty config dir other than the default
	  ./install.sh --key KEY    bind a different key (default: $DEFAULT_KEY)
	  ./install.sh --status     report whether each destination is installed
	  ./install.sh --payload    list what this package would place
	  ./install.sh -h|--help    this

	kitty.conf is edited only inside a marker-delimited block, so uninstall
	removes exactly its own lines and nothing you wrote.
	EOF
}

lib_parse_common_args "$@"
set -- "${LIB_ARGS_REST[@]}"

while [ $# -gt 0 ]; do
    case "$1" in
        --target)   target="${2-}"; [ -n "$target" ] || die "--target needs a directory"; shift ;;
        --target=*) target="${1#*=}" ;;
        --key)      key="${2-}"; [ -n "$key" ] || die "--key needs a key combination"; shift ;;
        --key=*)    key="${1#*=}" ;;
        -h|--help)  usage; exit 0 ;;
        *)          printf 'unknown option: %s\n\n' "$1" >&2; usage >&2; exit 2 ;;
    esac
    shift
done

# Kitty's own resolution order.
if [ -z "$target" ]; then
    target="${KITTY_CONFIG_DIRECTORY:-${XDG_CONFIG_HOME:-$HOME/.config}/kitty}"
fi

kittens_dir="$target/kittens"
kitten_dest="$kittens_dir/keybindings"
conf="$target/kitty.conf"

# Earlier versions appended two bare lines with no way to find them again, so
# there was nothing for an uninstall to remove. Clean those up wherever we see
# them, which is how an existing install migrates to the managed block.
LEGACY_HEADER='# === Kitty Keybindings Manager Plugin ==='
remove_legacy_mapping() {
    [ -f "$conf" ] || return 0
    grep -qxF -- "$LEGACY_HEADER" "$conf" || return 0

    if [ "$LIB_DRY" -eq 1 ]; then
        say "  would: remove the pre-managed-block mapping from $conf"
        return 0
    fi
    lib_backup_copy "$conf"
    local tmp="$conf.kitty-plugins-tmp.$$"
    awk -v hdr="$LEGACY_HEADER" '
        $0 == hdr { skip = 1; next }
        skip && $0 ~ /kittens\/keybindings\/keybindings\.py/ { skip = 0; next }
        { skip = 0; print }
    ' "$conf" > "$tmp"
    mv -- "$tmp" "$conf"
    say "  removed the pre-managed-block mapping from $conf"
}

# ==============================================================================
# What this package owns
#
# Two destinations: a kitten directory of its own, and a marker-delimited block
# inside kitty.conf, which is the user's file and stays the user's file.
#
# remove_legacy_mapping is deliberately not a row. It is not a destination this
# package owns -- it is a text fixup inside somebody else's file, applied on both
# install and uninstall, and the awk above is the whole of its logic.
# ==============================================================================
PAYLOAD=(
    "dir|$SCRIPT_DIR|$kitten_dest"
    "block|$BLOCK_NAME|$conf"
)

lib_payload_modes ahrymx.kitty-plugins

# ==============================================================================
# Uninstall
# ==============================================================================
if [ "$LIB_UNINSTALL" -eq 1 ]; then
    say "Removing kitty-plugins from $target"

    lib_payload_remove
    remove_legacy_mapping

    lib_report_removal
    exit 0
fi

# ==============================================================================
# Install
# ==============================================================================
say "Installing kitty-plugins ($LIB_MODE) into $target"
if [ "$LIB_DRY" -eq 1 ]; then
    say "(dry run — nothing will be written)"
fi

run mkdir -p -- "$kittens_dir"

# Places the kitten directory; the block row is written below, because only this
# package knows what goes in it. The old installer used `ln -sfn` here, which
# replaced whatever was at this path without a word; install_file backs it up.
lib_payload_install

# Only if it is actually needed: this is a file in the repo, not in the target,
# and an installer should not write to its own checkout for no reason.
if [ ! -x "$SCRIPT_DIR/keybindings.py" ]; then
    run chmod +x "$SCRIPT_DIR/keybindings.py"
fi

remove_legacy_mapping
# The tab keys ride in the same block: they are the user's own (numpad / opens
# a tab, numpad * closes one), and a fresh machine without them sent the keys
# through to the shell, which printed the unclaimed key's tail as ";6u".
lib_block_install "$BLOCK_NAME" "$conf" \
    "map $key kitten kittens/keybindings/keybindings.py
map ctrl+shift+kp_divide   new_tab
map ctrl+shift+kp_multiply close_tab"

# ==============================================================================
# What the kitten expects to find on the system
# ==============================================================================
say "Dependencies:"
missing=0
need_cmd python3 "required; the kitten is a Python script" || missing=$((missing + 1))
need_cmd kitty   "required to run the kitten at all" || missing=$((missing + 1))
# As in waybar and devpods: a header with nothing under it reads as truncated.
if [ "$missing" -eq 0 ]; then
    say "  all required dependencies present"
fi

say
say "Done."
say "  Press $key in Kitty to open the Keybindings Manager."
say "  Ctrl+Shift+numpad / opens a tab, Ctrl+Shift+numpad * closes it (Ctrl+Shift+F5 reloads the config)."
say "  Standalone CLI: python3 $SCRIPT_DIR/keybindings.py list"
