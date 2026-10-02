# 📊 Waybar Main Taskbar (with SettUings Shortcuts)

## What it is

A modern, floating pill / capsule **Waybar taskbar** designed for Debian 13 (Trixie) and Sway, featuring integrated interactive shortcut links to the [SettUings](../settuings) system control center.

```
+-------------------------------------------------------------------------------------------------------------------------+
|  [ ⚙ | 1  2  3 | Window Title ]          [ 󰥔 14:30 ]          [ 󰤨 Home | 󰕾 80% | 󰂯 | 󰁹 95% | [ 󰐥 󰗼 󰌾 󰤄 󰜉 ] ]  |
+-------------------------------------------------------------------------------------------------------------------------+
```

## Install

From this package directory:

```bash
./install.sh
```

That copies the configs into `~/.config/waybar`, installs the launcher helpers
into `~/.local/bin`, and reloads a running bar with `SIGUSR2`. Anything already
in place is backed up to `<name>.bak.<timestamp>` first.

Unlike the other packages in this repo, waybar **copies** by default. A bar you
edit in the checkout and reload is the unusual case, not the normal one; pass
`--link` if that is what you want.

## Flags

```
./install.sh              install (copy) configs into ~/.config/waybar
./install.sh --link       symlink configs instead of copying
./install.sh --dry-run    preview actions without modifying anything
./install.sh --uninstall  remove files/links created by this script
./install.sh --target DIR install into custom directory
./install.sh --bin-dir DIR install launcher into custom bin dir
./install.sh --status     report whether each destination is installed
./install.sh --payload    list what this package would place
./install.sh -h|--help    this
```

## What it places

```
~/.config/waybar/config.jsonc          the bar
~/.config/waybar/style.css             its styling
~/.config/waybar/config                -> config.jsonc (Waybar reads either name)
~/.config/waybar/scripts/cpu-sensors.py
~/.local/bin/settuings-launch          terminal wrapper the modules call on click
~/.local/bin/waybar-cpu-sensors        the same sensor script, under its old name
```

`./install.sh --payload` prints this list for the paths you are actually using,
and it is the same declaration install, uninstall and `--status` all read, so it
cannot drift from what the script does.

Two of those rows exist only because of history. The `~/.local/bin` copy keeps
the name `waybar-cpu-sensors` across the `.sh` → `.py` rename so a bar that
already calls it keeps working, and uninstall also reclaims the old
`scripts/cpu-sensors.sh` name so an older install is not left orphaned.

`settuings`' own Waybar plugin writes into `~/.config/waybar` as well — it is
the one deliberate overlap in this repo, it is covered by
`lib/tests/test_waybar_asset_paths.sh`, and the root README explains it.

## Dependencies

```bash
sudo apt update
sudo apt install waybar fonts-font-awesome fonts-firacode
```

`waybar` is required; nothing displays without it. The installer also reports
these as missing if they are not there, and the bar degrades module by module
rather than failing: `wf-record-yad` (its own package in this repo),
`settuings` (likewise), `sensors` from `lm-sensors`, and `jq`.

## Uninstall

```bash
./install.sh --uninstall
```

Removes only what the payload above declares, and only where a file is still
ours — a copy whose bytes we recognise, or a link that points into this
checkout. Anything you edited is reported as kept rather than removed.

## Tests

```bash
./check.sh                  # verify this package's files: JSONC, CSS, permissions
python3 -m pytest -q tests  # the unit tests
```

`./check.sh` parses `config.jsonc` and asserts the modules the style sheet and
the SettUings plugin expect are actually defined. `./check` at the repo root
runs both of these, for this package and every other.

---

## Features

- **Modern Floating Island Aesthetic**:
  - Translucent dark slate glass capsules (`rgba(26, 27, 38, 0.88)` / Tokyo Night & Catppuccin Mocha color palette).
  - Subtle borders with soft glow on hover.
  - Active workspace pills with bold accent highlighting.
- **Direct SettUings Shortcuts**:
  - **Quick Launcher (`⚙`)**: Left-click opens SettUings; right-click jumps to Appearance & Themes.
  - **Workspaces**: Right-click opens Window Manager settings (`settuings --view wm`).
  - **Network Indicator (`󰤨`)**: Click opens Network settings (`settuings --view network`).
  - **Volume & Audio (`󰕾`)**: Left-click toggles mute; right-click opens Audio settings (`settuings --view audio`); scroll adjusts volume.
  - **Bluetooth Indicator (`󰂯`)**: Click opens Bluetooth settings (`settuings --view bluetooth`).
  - **Battery Indicator (`󰁹`)**: Click opens Power & Battery settings (`settuings --view power`).
  - **Clock & Calendar (`󰥔`)**: Left-click expands rich calendar; right-click opens System Diagnostics (`settuings --view system`).
  - **System Tray (`tray`)**: Generously spaced (`icon-size: 22px`, `spacing: 12px`) with hover states for background app indicators.
  - **Power & Session Group Drawer (`group/power`)**:
    - **Drawer Activator (`󰐥`)**: Non-interactable handle to prevent misclicks; hover expands action buttons.
    - **Log Out (`󰗼`)**: Left-click exits Sway session (`swaymsg exit`).
    - **Lock Screen (`󰌾`)**: Left-click triggers screen lock (`swaylock`).
    - **Suspend (`󰤄`)**: Left-click puts system to sleep (`systemctl suspend`).
    - **Reboot (`󰜉`)**: Left-click reboots machine (`systemctl reboot`).
- **Smart Terminal Wrapper (`settuings-launch.sh`)**:
  - Automatically launches SettUings in the user's active/preferred terminal emulator (`kitty`, `foot`, `ghostty`, `alacritty`, `gnome-terminal`).
- **Configurable via SettUings Plugin**:
  - Seamlessly adjust bar placement, height, floating island mode, visible modules, and clock formats directly from the SettUings TUI.

## Live reloading

To reload Waybar after configuration changes:

```bash
pkill -SIGUSR2 waybar
```

Or restart the user systemd service:

```bash
systemctl --user restart waybar.service
```

## Configuration via SettUings

Launch SettUings into the Waybar taskbar configuration view:

```bash
settuings --view waybar
```

From this view you can:
- Change bar position between **Top** and **Bottom**.
- Adjust bar height with the **Height Stepper**.
- Toggle between **Floating Pill** and **Edge-to-Edge** layouts.
- Enable or disable individual modules (Network, Audio, Bluetooth, Battery, Tray, etc.).
- Switch between 24-hour and 12-hour clock formats.
- Save and reload Waybar with a single click.
