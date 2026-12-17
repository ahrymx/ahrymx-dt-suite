# 🐱 Kitty Keybindings Manager (Linux Kitten Plugin)

## What it is

A powerful, full-featured keybindings manager, interactive TUI navigator, conflict detector, and cheatsheet exporter for the **Kitty Terminal Emulator** on Linux.

It runs two ways: as a Kitty *kitten* on a hotkey (an overlay window inside Kitty), and as a
standalone CLI for scripting.

## Install

From this package directory:

```bash
./install.sh
```

This links the plugin into `~/.config/kitty/kittens/keybindings` and adds the shortcut to
`~/.config/kitty/kitty.conf`, inside a delimited block so that `./install.sh --uninstall`
can remove exactly those lines again:

```text
# >>> kitty-plugins (managed by linux_configs_n_scripts) >>>
map ctrl+shift+k kitten kittens/keybindings/keybindings.py
# <<< kitty-plugins (managed by linux_configs_n_scripts) <<<
```

`kitty.conf` is backed up to `kitty.conf.bak.<timestamp>` before it is touched. `--key`
binds something other than `ctrl+shift+k`, which is a real collision risk; `--dry-run` shows
the whole thing without writing.

You can also skip the installer and point `kitten` straight at the checkout — the relative
path above only works because the installer places the files under the Kitty config
directory:

```conf
map ctrl+shift+k kitten /path/to/linux_configs_n_scripts/home/ahrymx.kitty-plugins/keybindings.py
```

## Flags

```
./install.sh              symlink the kitten into your kitty config dir
./install.sh --copy       copy instead
./install.sh --dry-run    print what would happen, touch nothing
./install.sh --uninstall  remove the kitten and the kitty.conf block
./install.sh --target DIR use a kitty config dir other than the default
./install.sh --key KEY    bind a different key (default: ctrl+shift+k)
./install.sh --status     report whether each destination is installed
./install.sh --payload    list what this package would place
./install.sh -h|--help    this
```

## What it places

```
~/.config/kitty/kittens/keybindings    this package, linked (or copied)
~/.config/kitty/kitty.conf             one marked block holding the map lines
```

The block holds three mappings: the kitten on Ctrl+Shift+K (or `--key`), and the tab
keys — Ctrl+Shift+numpad `/` opens a tab (`new_tab`), Ctrl+Shift+numpad `*` closes it
(`close_tab`). Without them a fresh kitty passes those keys to the shell, which prints
`;6u`. Uninstall takes the whole block out and leaves the rest of `kitty.conf` alone.

`./install.sh --payload` prints the list for the paths you are actually using. It is the
same declaration install, uninstall and `--status` all read, so it cannot drift from what
the script does.

## Dependencies

- Kitty (the kitten is loaded by Kitty itself)
- `python3` — the standard library only; `curses` comes with it

```bash
sudo apt install kitty python3
```

## Uninstall

```bash
./install.sh --uninstall
```

Removes the kitten directory and the marked block, and nothing else in `kitty.conf`. A file
you edited is reported as kept rather than removed.

## Tests

```bash
./check.sh                  # verify this package's files
python3 -m pytest -q tests  # the test suite
```

`./check.sh` deliberately does **not** run the tests — `./check` at the repo root runs both
as separate steps. What it checks is what Kitty cannot tell you: that every module compiles,
that the CLI runs against the shipped sample config, that every preset file appears in
`presets list`, and that the path in the `kitty.conf` map line is a file this package ships.
A broken kitten shows up as a hotkey that does nothing — no traceback, no message, nothing
in the journal — so all of it is worth catching beforehand.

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

## 📁 Directory Structure

```text
home/ahrymx.kitty-plugins/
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
├── check.sh                    # Verifies this package's own files
├── LICENSE                     # MIT License
└── README.md                   # Complete documentation
```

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

## 📄 License

MIT License. See [LICENSE](LICENSE) for details.
