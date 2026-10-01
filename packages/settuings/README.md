# settuings

A modern, modular **Textual TUI for Linux System Settings** with a pluggable Window Manager architecture.

Built with design patterns and domain knowledge adapted from [SwayDesk](file:///workspace/SwayDesk/) (a GTK4/Adwaita settings suite), reimagined as a lightweight, terminal-native application that runs anywhere.

---

## Architecture & SwayDesk Inheritance

`settuings` separates window manager-specific features (displays, workspaces, gaps, borders, keybindings, input peripherals) from generic Linux subsystems (audio, networking, power, appearance, systemd services, diagnostics).

```
settuings/
├── core/                   # Pydantic data models & exceptions
├── wm/                     # Pluggable Window Manager Abstraction Layer
│   ├── base.py             # ABCs: WMBackend, WMOutputsManager, WMInputsManager, WMWorkspaceManager
│   ├── registry.py         # Dynamic backend discovery and auto-detection
│   ├── sway/               # Full Sway implementation (adapted from SwayDesk)
│   │   ├── backend.py      # SwayBackend
│   │   ├── ipc.py          # Native UNIX domain socket i3-ipc binary client + swaymsg fallback
│   │   ├── managed.py      # Atomic managed configuration fragments & include injection
│   │   ├── outputs.py      # Output & display management with DPI scale suggestion
│   │   ├── inputs.py       # Touchpad, keyboard, and mouse controls
│   │   ├── config.py       # Gaps, borders, focus-follows-mouse, reload
│   │   └── keybindings.py  # Keybinding parser, categories, and 'nop' disable overrides
│   └── mock/               # In-memory simulated Sway environment for non-Sway systems
├── services/               # Generic Linux system services (WM-agnostic)
│   ├── appearance.py       # On-disk theme/icon discovery + GTK3/4 INI & gsettings sync
│   ├── edid.py             # DRM EDID parsing: HDR static metadata & BT.2020 colorimetry
│   ├── audio.py            # PipeWire (wpctl) / PulseAudio (pactl)
│   ├── network.py          # NetworkManager (nmcli)
│   ├── power.py            # powerprofilesctl / upower / sysfs
│   ├── services.py         # Systemd user services manager (systemctl --user)
│   └── system.py           # Host diagnostics & runtime info
└── ui/                     # Textual TUI layer
    ├── app.py              # SettuiApp main application
    ├── styles/             # Textual CSS styles (settuings.tcss)
    ├── widgets/            # DisplayLayoutCanvas, ValueStepper, Sidebar, StatusCard
    └── views/              # Displays, WM, Inputs, Audio, Network, Power, Appearance, Services, System
```

---

## Features Adapted from SwayDesk

1. **Atomic Managed Config System ([`managed.py`](file:///workspace/settuings/settuings/wm/sway/managed.py))**
   - Directives are written atomically into fragments under `~/.config/sway/settuings/*.conf` (`settuings-outputs.conf`, `settuings-inputs.conf`, `settuings-appearance.conf`, `settuings-keybinds.conf`).
   - Automatically and idempotently injects `include ~/.config/sway/settuings/*.conf` into `~/.config/sway/config`.
   - Preserves user configurations, macros, and comments while persisting GUI/TUI changes across reboots.

2. **Keybinding Management & Overrides ([`keybindings.py`](file:///workspace/settuings/settuings/wm/sway/keybindings.py))**
   - Parses `bindsym` and `bindcode` directives with flags (`--release`, `--locked`).
   - Categorizes shortcuts: Workspaces, Navigation, Layout, Launchers, Media, Session, Custom.
   - Disables system keybindings cleanly by writing `bindsym <combo> nop` to the managed config without modifying the user's primary config.

3. **Display DPI Scale Suggestion ([`outputs.py`](file:///workspace/settuings/settuings/wm/sway/outputs.py))**
   - Computes physical display DPI from physical screen size (`physical_size` in mm) and pixel resolution:
     - `< 120` DPI → `1.0x`
     - `120 - 149` DPI → `1.25x`
     - `150 - 199` DPI → `1.5x`
     - `200+` DPI → `2.0x`
   - Validates display configs to ensure at least one monitor remains active.

4. **HDR & Wide Colour Gamut ([`edid.py`](file:///workspace/settuings/settuings/services/edid.py), [`outputs.py`](file:///workspace/settuings/settuings/wm/sway/outputs.py))**
   - The *Selected Display Settings* card exposes per-output HDR status, an HDR (HDR10/WCG) toggle, and a colour bit depth selector (8-bit SDR / 10-bit).
   - **Display capability comes from the panel's EDID, not the compositor.** `/sys/class/drm/<card>-<connector>/edid` is parsed for the CTA-861 HDR Static Metadata block (ST 2084 = HDR10, HLG) and Colorimetry block (BT.2020), yielding e.g. `HDR10 · BT.2020 · 302 nits`. This works on any compositor, including ones that never report HDR.
   - **The compositor is the arbiter, not a version check.** The HDR directive is always attempted; the Sway version only adds an advisory note (`may need Sway 1.11+ (running 1.10.1)`) and never disables the control. `output <name> hdr on|off` is sent as its own command rather than chained, so a compositor that rejects it cannot make the resolution, scale, and transform changes report failure — the refusal is surfaced with Sway's own error text instead.
   - Writes `render_bit_depth 10` before `hdr on`, since HDR scanout requires at least 10 bits per channel; both are persisted into `settuings-outputs.conf`.
   - An unreadable EDID reports *unknown* rather than *unsupported*, so a missing probe is never mistaken for an SDR panel.

5. **Filesystem Theme, Icon, and Cursor Discovery ([`appearance.py`](file:///workspace/settuings/settuings/services/appearance.py))**
   - Scans `/usr/share/themes`, `~/.local/share/themes`, `~/.themes`, Flatpak host paths, and `/usr/share/icons`.
   - Dual-writes to `~/.config/gtk-3.0/settings.ini` and `gtk-4.0/settings.ini`.
   - Live synchronization via `gsettings` (`org.gnome.desktop.interface`) for Wayland and Flatpak apps.

6. **Systemd User Services & Daemons ([`services.py`](file:///workspace/settuings/settuings/services/services.py))**
   - Inspects and controls user services without requiring D-Bus (`systemctl --user`).
   - View, start, stop, restart, enable, and disable background daemons (`pipewire`, `wireplumber`, `waybar`, `mako`, `swayidle`, `swaybg`, `xdg-desktop-portal`).

---

## Installation & Usage

### Interactive Installer (Recommended)

Run the installer script, which prompts for custom installation paths via CLI:

```bash
# Launch interactive installer
./install.sh

# Or non-interactive install using defaults (~/.local/bin and ~/.local/share/settuings)
./install.sh -y

# Custom paths can also be provided directly
./install.sh --bin-dir ~/bin --app-dir ~/.local/share/settuings

# Uninstall at any time
./install.sh --uninstall
```

### Manual / Developer Setup

```bash
# Install in editable mode
pip install -e /workspace/settuings

# Run with auto-detection (uses Sway if running, else Mock)
settuings

# Force Sway backend
settuings --wm sway

# Run in simulated demo mode
settuings --demo

# Open directly into a specific category view
settuings --view wm
settuings --view displays
settuings --view services
settuings --view audio

# Check registered backends
settuings --list-backends
```

### Keybindings

- `q`: Quit
- `r`: Reload Window Manager config (`swaymsg reload`)
- `m`: Toggle active WM backend (Sway ⇄ Mock)
- `e`: Toggle Expand / Collapse all section cards in current view
- `[` / `]`: Switch to previous / next sub-category tab
- `1` – `5`: Jump to primary domains (Hardware, Desktop, Power/Net, Workflows, System)
- `Tab` / `Shift+Tab`: Navigate controls

### Interactive Prototype

An interactive standalone HTML mockup demonstrating the modernized 5-domain navigation, sub-category ribbon, and collapsible cards is available at:
- `settuings_redesign.html`

### Running Tests

```bash
cd /workspace/settuings
python3 -m pytest -o pythonpath=.
```
