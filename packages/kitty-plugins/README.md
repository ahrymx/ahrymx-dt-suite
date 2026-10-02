# 🐱 Kitty Keybindings Manager (Linux Kitten Plugin)

A powerful, full-featured keybindings manager, interactive TUI navigator, conflict detector, and cheatsheet exporter for the **Kitty Terminal Emulator** on Linux.

---

## ✨ Features

- 🖥️ **Interactive Terminal UI (TUI)**: Beautiful, responsive curses-based navigator for browsing all Kitty default keybindings and user customizations categorized into tabs.
- ⚡ **Native Kitty Kitten Integration**: Run directly inside Kitty as an overlay via `Ctrl+Shift+K` with automatic in-memory config reload (`boss.load_config_file()`).
- 🔍 **Instant Search & Real-Time Filtering**: Search across key combinations (`ctrl+shift`, `f1`, `alt`), action names (`split`, `new_tab`), descriptions, or modes.
- ⚠️ **Conflict & Shadow Detection**: Automatically identifies:
  - Duplicate key mappings in `kitty.conf` and `include` files
  - Chord prefix shadowing (e.g. `ctrl+a` blocking `ctrl+a>c`)
  - Risky terminal shell overrides (e.g. `ctrl+c`, `ctrl+d`, `ctrl+z`)
  - Unknown action typos
- ✍️ **Direct Keybinding Editor**: Easily add or modify keybindings by typing the shortcut (e.g. `ctrl+shift+t`, `alt+enter`, `ctrl+[`, `ctrl+b>c`) and action command.
- 🎛️ **Built-in Workflow Presets**:
  - `tmux`: Tmux-style prefix chords (`Ctrl+B` for splits, tabs, zoom)
  - `vim_nav`: Vim-style window navigation (`Alt+H/J/K/L`)
  - `i3_sway`: Tiling window manager shortcuts (`Alt+Enter`, `Alt+1..9`)
  - `macos`: Mac Command-key shortcuts (`Cmd+T`, `Cmd+W`, `Cmd+C`, `Cmd+V`)
  - `default`: Reset to standard Kitty defaults
- 📄 **Multi-Format Cheatsheet Exporter**:
  - **Interactive HTML**: Self-contained, responsive, dark/light themed page with client-side live search and key badges.
  - **Markdown (`.md`)**: GitHub-flavored formatted tables grouped by category.
  - **JSON (`.json`)**: Machine-readable export for external tooling.
  - **Plain Text / Terminal Table**: Clean ASCII formatted table.
- 🛡️ **Safe Configuration Editor**: Adds, edits, or disables (`no_op`) keybindings while preserving user comments and generating `.bak` backups.

---

## 📁 Directory Structure

```text
packages/kitty-plugins/
├── keybindings.py              # Main kitten entry point (Kitten overlay & standalone CLI)
├── keybindings/                # Core Python package
│   ├── __init__.py             # Package exports & version info
│   ├── actions.py              # Catalog of all Kitty actions, descriptions & signatures
│   ├── defaults.py             # Official Kitty default keybindings database
│   ├── parser.py               # Config parser, normalizer, and safe config writer
│   ├── conflicts.py            # Conflict, chord shadow & validation engine
│   ├── presets.py              # Preset profiles manager (Tmux, Vim, i3, macOS)
│   ├── exporter.py             # Markdown, HTML, JSON, and Text cheatsheet generators
│   ├── tui.py                  # Full-featured interactive Curses TUI
│   └── cli.py                  # CLI argument parser and command handlers
├── presets/                    # Standalone preset configuration files
│   ├── tmux.conf               # Tmux prefix chord bindings
│   ├── vim_nav.conf            # Vim navigation split bindings
│   ├── i3_sway.conf            # i3/Sway tiling WM bindings
│   └── macos.conf              # macOS Command key bindings
├── examples/                   # Example configs and generated cheatsheets
│   ├── sample_kitty.conf       # Sample configuration demonstrating mappings
│   ├── sample_cheatsheet.html  # Interactive HTML cheatsheet preview
│   └── sample_cheatsheet.md    # Markdown cheatsheet preview
├── tests/                      # Full automated test suite
│   ├── test_parser.py
│   ├── test_conflicts.py
│   ├── test_actions.py
│   ├── test_presets.py
│   ├── test_exporter.py
│   ├── test_tui.py
│   └── test_cli.py
├── install.sh                  # One-line installer / symlinker for Kitty
├── check.sh                    # Automated verification & test runner
├── LICENSE                     # MIT License
└── README.md                   # Complete documentation
```

---

## 🚀 Quick Start & Installation

### Option 1: Automated Install
Run the installer script:
```bash
./install.sh
```

This will link the plugin into `~/.config/kitty/kittens/keybindings` and add the shortcut to `~/.config/kitty/kitty.conf`, inside a delimited block so that `./install.sh --uninstall` can remove exactly those lines again:

```text
# >>> kitty-plugins (managed by linux_configs_n_scripts) >>>
map ctrl+shift+k kitten kittens/keybindings/keybindings.py
# <<< kitty-plugins (managed by linux_configs_n_scripts) <<<
```

`kitty.conf` is backed up to `kitty.conf.bak.<timestamp>` before it is
touched. `--key` binds something other than `ctrl+shift+k`, which is a real
collision risk; `--dry-run` shows the whole thing without writing.

### Option 2: Manual Mapping in `kitty.conf`
Point `kitten` straight at the checkout — the relative path above only works
because Option 1 places the files under the kitty config directory:

```conf
map ctrl+shift+k kitten /path/to/linux_configs_n_scripts/packages/kitty-plugins/keybindings.py
```

---

## 🎮 Interactive TUI Guide

Launch the TUI inside Kitty with `Ctrl+Shift+K` or from the terminal:
```bash
python3 keybindings.py
```

### Key Controls in TUI:
| Key | Action |
|:---|:---|
| `j` / `Down` | Move selection down |
| `k` / `Up` | Move selection up |
| `h` / `Left`, `l` / `Right` | Switch category tabs (All, Window, Tab, Layout, Clipboard, etc.) |
| `Tab` | Cycle next category tab |
| `/` (Slash) | Open instant Search input |
| `a` / `+` | Add new keybinding (enter key combination & action) |
| `e` / `Enter` | Edit selected keybinding |
| `d` / `Delete` | Unbind / Delete selected keybinding |
| `p` | Open Presets Manager (Tmux, Vim, i3, macOS, Default) |
| `x` | Export Cheatsheet (HTML, Markdown, JSON) |
| `r` | Reload Kitty configuration |
| `?` / `H` | Open Help guide |
| `q` / `Esc` | Clear search filter or Exit TUI |

---

## 💻 CLI Commands

The plugin can also be used as a standalone command-line utility for scripting and automation:

### 1. List Keybindings
```bash
# List all active keybindings
python3 keybindings.py list

# List only custom / user-defined keybindings
python3 keybindings.py list --custom-only

# Filter by category
python3 keybindings.py list --category "Window Management"

# Output as JSON
python3 keybindings.py list --json
```

### 2. Search Keybindings
```bash
python3 keybindings.py search "split"
python3 keybindings.py search "ctrl+shift"
```

### 3. Check for Conflicts & Sanity
```bash
python3 keybindings.py check
```

### 4. Add / Modify Keybinding
```bash
python3 keybindings.py add "ctrl+shift+z" "toggle_layout stack" --description "Zoom active window"
python3 keybindings.py add "alt+enter" "launch --location=vsplit --cwd=current"
```

### 5. Remove / Disable Keybinding
```bash
# Comment out / remove
python3 keybindings.py remove "ctrl+shift+z"

# Disable by mapping to no_op
python3 keybindings.py remove "ctrl+shift+w" --disable-only
```

### 6. Export Cheatsheets
```bash
# Export interactive HTML cheatsheet
python3 keybindings.py export -f html -o kitty-cheatsheet.html

# Export Markdown documentation
python3 keybindings.py export -f markdown -o kitty-cheatsheet.md

# Export JSON
python3 keybindings.py export -f json -o kitty-cheatsheet.json
```

### 7. Manage Presets
```bash
# List available presets
python3 keybindings.py presets list

# Apply a preset (e.g. tmux, vim_nav, i3_sway, macos)
python3 keybindings.py presets apply tmux

# Save current custom bindings as a new preset
python3 keybindings.py presets save my_custom --name "My Custom Profile" --description "Custom setup"
```

---

## 🧪 Running Tests & Verification

Run the test suite and sanity checks:
```bash
./check.sh
```
or via unittest:
```bash
python3 -m unittest discover -s tests -v
```

---

## 📄 License

MIT License. See [LICENSE](LICENSE) for details.
