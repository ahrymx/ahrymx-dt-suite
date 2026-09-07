# 📊 Waybar Main Taskbar (with SettUings Shortcuts)

A modern, floating pill / capsule **Waybar taskbar** designed for Debian 13 (Trixie) and Sway, featuring integrated interactive shortcut links to the [SettUings](file:///workspace/linux_configs_n_scripts/packages/settuings) system control center.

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

---

## Desktop Layout

```
+-------------------------------------------------------------------------------------------------------------------------+
|  [ ⚙ | 1  2  3 | Window Title ]          [ 󰥔 14:30 ]          [ 󰤨 Home | 󰕾 80% | 󰂯 | 󰁹 95% | [ 󰐥 󰗼 󰌾 󰤄 󰜉 ] ]  |
+-------------------------------------------------------------------------------------------------------------------------+
```

---

## Installation

### Prerequisites (Debian 13)

Install Waybar and recommended Nerd Fonts:

```bash
sudo apt update
sudo apt install waybar fonts-font-awesome fonts-firacode
```

### Install Taskbar Configs

From this package directory:

```bash
# Symlink into ~/.config/waybar (Recommended for live edits)
./install.sh

# Or copy files directly
./install.sh --copy

# Preview actions without modifying disk
./install.sh --dry-run

# Uninstall and remove links
./install.sh --uninstall
```

Existing configurations in `~/.config/waybar/` are automatically backed up to `<name>.bak.<timestamp>`.

---

## Verification

Verify configuration syntax and scripts before running:

```bash
./check.sh
```

---

## Live Reloading

To reload Waybar after configuration changes:

```bash
pkill -SIGUSR2 waybar
```

Or restart the user systemd service:

```bash
systemctl --user restart waybar.service
```

---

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
