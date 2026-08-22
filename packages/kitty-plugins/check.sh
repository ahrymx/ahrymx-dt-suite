#!/usr/bin/env bash
# ==============================================================================
# Kitty Keybindings Manager - Health & Test Verification Script
# ==============================================================================

set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
cd "$SCRIPT_DIR"

echo "========================================================"
echo "🐱 Kitty Keybindings Manager - Test & Sanity Checks"
echo "========================================================"

echo ""
echo "1. Checking Python environment..."
python3 --version

echo ""
echo "2. Running Python Unit Test Suite..."
python3 -m unittest discover -s tests -v

echo ""
echo "3. Testing CLI Commands with sample config..."
python3 keybindings.py --config examples/sample_kitty.conf list > /dev/null
echo "  ✓ 'list' command works"

python3 keybindings.py --config examples/sample_kitty.conf search "tab" > /dev/null
echo "  ✓ 'search' command works"

python3 keybindings.py --config examples/sample_kitty.conf check > /dev/null || true
echo "  ✓ 'check' (conflict detector) works"

python3 keybindings.py --config examples/sample_kitty.conf export -f json > /dev/null
echo "  ✓ 'export' (JSON) works"

python3 keybindings.py --config examples/sample_kitty.conf export -f markdown > /dev/null
echo "  ✓ 'export' (Markdown) works"

python3 keybindings.py --config examples/sample_kitty.conf export -f html > /dev/null
echo "  ✓ 'export' (HTML) works"

python3 keybindings.py --config examples/sample_kitty.conf presets list > /dev/null
echo "  ✓ 'presets list' works"

echo ""
echo "========================================================"
echo "🎉 ALL CHECKS PASSED SUCCESSFULLY!"
echo "========================================================"
