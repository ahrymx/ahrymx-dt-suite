# settuings

## What it is

A modern, modular **Textual TUI for Linux System Settings** with a pluggable Window Manager architecture.

Built with design patterns and domain knowledge adapted from SwayDesk (a GTK4/Adwaita settings suite), reimagined as a lightweight, terminal-native application that runs anywhere.

## Install

From this package directory:

```bash
./install.sh
```

That is the interactive installer: it prompts for each path, then builds a private virtual
environment under `~/.local/share/settuings`, installs the application into it, and writes a
small launcher onto your `$PATH`. `./install.sh -y` takes every default without asking,
which is what `./bootstrap` uses.

Unlike the other packages here, settuings is a Python application rather than a set of
config files, so there is nothing to symlink and `--copy` / `--link` are refused with that
reason. `--dry-run` prints the entire plan — every path, the venv, the generated launcher —
without building anything.

## Flags

```
--bin-dir <PATH>        Path for binary launcher (default: ~/.local/bin)
--app-dir <PATH>        Path for virtual environment & data (default: ~/.local/share/settuings)
--desktop-dir <PATH>    Path for .desktop launcher (default: ~/.local/share/applications)
--terminal <CMD>        Terminal command prefix for desktop launcher
--no-desktop            Skip creating desktop entry (.desktop file)
-y, --yes               Non-interactive mode (accept all defaults without prompting)
-n, --dry-run           Print what would happen and touch nothing (implies -y)
                        Every option above also accepts --opt=VALUE
--uninstall             Uninstall SettUings using configured/prompted paths
--status                Report whether each destination is installed
--payload               List what this package would place
-h, --help              Show this help message
```

## What it places

```
~/.local/bin/settuings                            generated launcher
~/.local/share/applications/settuings.desktop     generated desktop entry
~/.local/share/settuings/venv/                    the virtual environment it builds
~/.local/share/settuings/uninstall.sh             generated, for a checkout-less removal
~/.local/share/settuings/crash.log                written by the program, never by install
~/.config/waybar/settuings.jsonc                  written by the program: your Waybar answers
```

`./install.sh --payload` prints the list for the paths you are actually using. It is the same
declaration install, uninstall and `--status` all read, so it cannot drift from what the
script does — including the distinction above between what the installer generates and what
the running program writes, which is why `--status` does not call a missing `crash.log` a
broken install.

What the *running program* writes is not in that list and is not removed by uninstall: the
managed Sway fragments under `~/.config/sway/settuings/` and the `include` line it adds to
your Sway config. Those are your settings, written when you save them, and the directory is
created by the first save rather than by the installer — `settuings --list-backends` used to
create it merely by being asked which backends exist.

This package's Waybar plugin writes one file in another package's directory:
`~/.config/waybar/settuings.jsonc`, the answers `waybar`'s generator merges into the config
the bar reads. It writes nothing else there — not the config, not the stylesheet — and the
answers only ever *subtract* a module, so a bar module this TUI has never heard of survives
a Save. It is declared above so uninstall takes it back, it is the one deliberate overlap
between two packages in this repo, and both sides of it are asserted by
`lib/tests/test_waybar_asset_paths.sh`.

## Dependencies

```bash
sudo apt install python3 python3-venv
```

`python3-venv` is the one people are missing: without it the installer cannot build the
environment, and `./check.sh` warns about exactly that. Everything the TUI drives is
optional and detected at runtime — `wpctl`/`pactl` for audio, `nmcli` for network,
`bluetoothctl` for Bluetooth, `powerprofilesctl`/`upower` for power, `gsettings` for live
theme sync — and each view says so rather than failing when its tool is absent.

## Uninstall

```bash
./install.sh --uninstall
```

It prompts for the paths, the same way install does; `--uninstall -y` takes the defaults
without asking, which is what `./bootstrap --uninstall` uses. Either way it removes the
launcher, the desktop entry and the application directory.

The generated `~/.local/share/settuings/uninstall.sh` does the same thing without the
checkout, for a machine where this repo is gone.

## Tests

```bash
./check.sh                  # verify this package's files
python3 -m pytest -q tests  # the test suite
```

`./check.sh` compiles every module and then checks the agreements a test suite does not see:
that `pyproject.toml`'s package data and `MANIFEST.in` both cover every data-file extension
shipped, that `[project.scripts]` names a function that exists, and that each marker the
installer writes into a generated file is both declared and used.

From the repo root, `./check settuings` runs both steps, and plain `./check` runs every
package's.

---

## Usage

```bash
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

### Developer setup

```bash
# Install in editable mode, instead of through install.sh
pip install -e .
```

### Interactive Prototype

An interactive standalone HTML mockup demonstrating the modernized 5-domain navigation, sub-category ribbon, and collapsible cards is available at:
- `settuings_redesign.html`

## Architecture & SwayDesk Inheritance

`settuings` separates window manager-specific features (displays, workspaces, gaps, borders, keybindings, input peripherals) from generic Linux subsystems (audio, networking, power, appearance, systemd services, diagnostics).

```
settuings/
├── core/                   # Pydantic data models & exceptions
│   └── settings_file.py    # The one reader and writer of ~/.config/settuings/settings.json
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
│   ├── lazy.py             # LazyState: a service's first probe waits for its first read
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
        └── base.py         # SettuingsView: the header, the deferred load, the error panel
```

### How a menu loads

Every screen in the app is a `SettuingsView`, and the one thing that class is
for is the order in which a menu appears:

1. `compose()` yields the heading and an empty body. It asks no service, so the
   frame goes out immediately.
2. On the next refresh, the subclass's `build()` runs and its widgets are
   mounted into that body. `build()` is where the `wpctl`, `nmcli` or
   `/usr/share/applications` work happens, which is why it happens second.
3. `after_build()` fills in what `build()` yielded -- a `DataTable`'s rows, a
   `ProgressBar`'s value. It runs after each rebuild, which is why it is not
   `on_mount()`: that fires once, while the body is still empty.

Entering a view runs `build()` again, and forgets what its services read first,
so a screen never shows you the volume from the last time you looked. The
consequence for a subclass is that anything the *user* chose -- a search term,
a filter, a selected row -- lives on the view and is drawn from there, while
anything the *machine* said is read fresh.

Services and views are both built on first use (`_SERVICE_SPECS` and
`_VIEW_SPECS` in [`app.py`](settuings/ui/app.py) name them as strings, so
starting the app imports neither), and a service's first probe waits for the
first read of its state ([`lazy.py`](settuings/services/lazy.py)). Together
that is the difference between a cold start that runs ten subprocesses before
drawing anything and one that runs none.

## Features Adapted from SwayDesk

1. **Atomic Managed Config System ([`managed.py`](settuings/wm/sway/managed.py))**
   - Directives are written atomically into fragments under `~/.config/sway/settuings/*.conf` (`settuings-outputs.conf`, `settuings-inputs.conf`, `settuings-appearance.conf`, `settuings-keybinds.conf`).
   - Automatically and idempotently injects `include ~/.config/sway/settuings/*.conf` into `~/.config/sway/config`.
   - Preserves user configurations, macros, and comments while persisting GUI/TUI changes across reboots.

2. **Keybinding Management & Overrides ([`keybindings.py`](settuings/wm/sway/keybindings.py))**
   - Parses `bindsym` and `bindcode` directives with flags (`--release`, `--locked`).
   - Categorizes shortcuts: Workspaces, Navigation, Layout, Launchers, Media, Session, Custom.
   - Disables system keybindings cleanly by writing `bindsym <combo> nop` to the managed config without modifying the user's primary config.

3. **Display DPI Scale Suggestion ([`outputs.py`](settuings/wm/sway/outputs.py))**
   - Computes physical display DPI from physical screen size (`physical_size` in mm) and pixel resolution:
     - `< 120` DPI → `1.0x`
     - `120 - 149` DPI → `1.25x`
     - `150 - 199` DPI → `1.5x`
     - `200+` DPI → `2.0x`
   - Validates display configs to ensure at least one monitor remains active.

4. **HDR & Wide Colour Gamut ([`edid.py`](settuings/services/edid.py), [`outputs.py`](settuings/wm/sway/outputs.py))**
   - The *Selected Display Settings* card exposes per-output HDR status, an HDR (HDR10/WCG) toggle, and a colour bit depth selector (8-bit SDR / 10-bit).
   - **Display capability comes from the panel's EDID, not the compositor.** `/sys/class/drm/<card>-<connector>/edid` is parsed for the CTA-861 HDR Static Metadata block (ST 2084 = HDR10, HLG) and Colorimetry block (BT.2020), yielding e.g. `HDR10 · BT.2020 · 302 nits`. This works on any compositor, including ones that never report HDR.
   - **The compositor is the arbiter, not a version check.** The HDR directive is always attempted; the Sway version only adds an advisory note (`may need Sway 1.11+ (running 1.10.1)`) and never disables the control. `output <name> hdr on|off` is sent as its own command rather than chained, so a compositor that rejects it cannot make the resolution, scale, and transform changes report failure — the refusal is surfaced with Sway's own error text instead.
   - Writes `render_bit_depth 10` before `hdr on`, since HDR scanout requires at least 10 bits per channel; both are persisted into `settuings-outputs.conf`.
   - An unreadable EDID reports *unknown* rather than *unsupported*, so a missing probe is never mistaken for an SDR panel.

5. **Filesystem Theme, Icon, and Cursor Discovery ([`appearance.py`](settuings/services/appearance.py))**
   - Scans `/usr/share/themes`, `~/.local/share/themes`, `~/.themes`, Flatpak host paths, and `/usr/share/icons`.
   - Dual-writes to `~/.config/gtk-3.0/settings.ini` and `gtk-4.0/settings.ini`.
   - Live synchronization via `gsettings` (`org.gnome.desktop.interface`) for Wayland and Flatpak apps.

6. **Systemd User Services & Daemons ([`services.py`](settuings/services/services.py))**
   - Inspects and controls user services without requiring D-Bus (`systemctl --user`).
   - View, start, stop, restart, enable, and disable background daemons (`pipewire`, `wireplumber`, `waybar`, `mako`, `swayidle`, `swaybg`, `xdg-desktop-portal`).
