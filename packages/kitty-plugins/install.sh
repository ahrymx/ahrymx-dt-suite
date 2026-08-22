#!/usr/bin/env bash
# ==============================================================================
# Kitty Keybindings Manager - Installation Script
# Installs or symlinks keybindings kitten into Kitty configuration directory.
# ==============================================================================

set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
KITTY_CONFIG_DIR="${KITTY_CONFIG_DIRECTORY:-${XDG_CONFIG_HOME:-$HOME/.config}/kitty}"
KITTENS_DIR="$KITTY_CONFIG_DIR/kittens"
TARGET_FILE="$KITTY_CONFIG_DIR/kitty.conf"

echo "🐱 Installing Kitty Keybindings Manager..."
echo "  Configuration Directory: $KITTY_CONFIG_DIR"

# Create directories
mkdir -p "$KITTY_CONFIG_DIR"
mkdir -p "$KITTENS_DIR"

# Link or copy the plugin into kittens directory
ln -sfn "$SCRIPT_DIR" "$KITTENS_DIR/keybindings"

# Ensure entry point script is executable
chmod +x "$SCRIPT_DIR/keybindings.py"

# Add shortcut to kitty.conf if not already present
MAPPING_LINE="map ctrl+shift+k kitten kittens/keybindings/keybindings.py"

if [ -f "$TARGET_FILE" ]; then
    if grep -q "keybindings.py" "$TARGET_FILE" || grep -q "kittens/keybindings" "$TARGET_FILE"; then
        echo "  ✓ Mapping already exists in $TARGET_FILE"
    else
        echo "" >> "$TARGET_FILE"
        echo "# === Kitty Keybindings Manager Plugin ===" >> "$TARGET_FILE"
        echo "$MAPPING_LINE" >> "$TARGET_FILE"
        echo "  ✓ Added mapping '$MAPPING_LINE' to $TARGET_FILE"
    fi
else
    echo "# === Kitty Keybindings Manager Plugin ===" > "$TARGET_FILE"
    echo "$MAPPING_LINE" >> "$TARGET_FILE"
    echo "  ✓ Created $TARGET_FILE with mapping"
fi

echo ""
echo "✨ Installation complete!"
echo "  • Open Kitty and press Ctrl+Shift+K to launch the Keybindings Manager TUI."
echo "  • Or run standalone CLI: python3 $SCRIPT_DIR/keybindings.py list"
echo "  • Export cheatsheet: python3 $SCRIPT_DIR/keybindings.py export -f html"
