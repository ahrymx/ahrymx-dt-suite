#!/usr/bin/env bash

for f in init.lua keymap.toml yazi.toml; do
  echo "=== ~/.config/yazi/$f ==="
  cat "$HOME/.config/yazi/$f" 2>/dev/null || echo "(not found)"
  echo ""
done
