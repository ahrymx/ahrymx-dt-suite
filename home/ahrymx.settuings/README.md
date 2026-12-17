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
sudo apt install python3 python3-venv fonts-noto-color-emoji
```

`fonts-noto-color-emoji` is for the icons: the menu and every page heading use
emoji (🔋 🔊 🖥 🪟 …), and a fresh Debian install has no font with them, so the
terminal draws empty boxes. The installer warns when no emoji font is found.

`python3-venv` is the one people are missing: without it the installer cannot build the
environment, and `./check.sh` warns about exactly that. Everything the TUI drives is
optional and detected at runtime — `wpctl`/`pactl` for audio, `nmcli` for network,
`bluetoothctl` for Bluetooth, `powerprofilesctl`/`upower` for power, `gsettings` for live
theme sync, `lspci` from `pciutils` for PCI device names, `udisksctl` from `udisks2` for
mounting and for SMART — and each view says so rather than failing when its tool is
absent.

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

## When it opens and closes at once

```bash
home/ahrymx.settuings/diagnose.sh
```

Run it from a terminal on the machine where it happens. It writes one report,
`settuings-diagnose-<host>-<time>.txt` at the repo root (`--out FILE` to put it
elsewhere), and changes nothing. The report covers:

1. the terminal, session and locale it ran in;
2. whether this copy of the repo is damaged: `git status`, and any empty,
   NUL-filled or unparseable file in `lib/` or the settuings source, which is
   what a copy off a USB stick pulled too early looks like;
3. the install: the launcher, the venv's Python and Textual, and whether the
   installed copy still matches the source;
4. three timed runs (settuings, `settuings --demo`, and a minimal Textual app),
   each with a verdict: stayed up, ended by itself (with the stack of whatever
   asked it to exit), or returned before the app started.

A run still up after four seconds counts as working and is stopped, so it needs
no keys pressed. It does not import settuings to describe settuings, because
that code is the suspect.

## Usage

```bash
# Run with auto-detection (uses Sway if running, else Mock)
settuings

# Force Sway backend
settuings --wm sway

# Run in simulated demo mode
settuings --demo

# Open directly into a specific page
settuings --view displays
settuings --view wm_exec
settuings --view services
settuings --view audio

# What --view accepts, plugin pages included
settuings --list-views

# Check registered backends
settuings --list-backends
```

### The menu

The left column is two sections, and which one a menu is in says who answers
for it:

```
PLUGINS & BACKENDS
  🪟  Window Manager  (5)     Backend  [ Sway ] [ Mock ]
                              Displays | Inputs | Layout | Keybindings | Startup
  📊  Waybar Taskbar          registered by a plugin, not built in

SYSTEM
  🎨  Appearance & Theme      🔋  Power & Battery
  🔊  Audio & Sound           ⚙   Services & Daemons
  📶  Network & Wi-Fi         🚀  Apps & Defaults  (3)
  ᛒ  Bluetooth                💿  Devices  (2)
                              PCI Devices | Drives
                              ℹ   System Diagnostics  (3)
                              Overview | Hardware | Storage
```

Everything in the first section is served by something swappable, so those
menus — and only those — carry a **Backend** row above their tabs: it shows
which implementation the pages below it are configuring, and clicking another
one switches every open page over to it. (`m` does the same from the keyboard.)
Everything in the second section talks to the one system that is there, and has
nothing to choose.

**Keybindings has no cards.** It is a single table, so it gets the page: the
list is as tall as the terminal allows and scrolls inside itself, with the
column headings staying put. In a card it spent a row on a title repeating the
heading above it, two columns on indent, and offered a fold that could only hide
the whole page.

Each tab is one topic, which took some undoing: Layout used to be five
unrelated cards, and was where the keybinding table, the live workspace list and
the compositor's startup commands all happened to live. Those are now
**Keybindings**, a card on **Displays** (the workspaces are listed beside the
monitors they sit on), and **Startup**. What stayed on Layout is the geometry of
a window — gaps, borders, focus policy — plus Apply/Reload and the IPC log,
which report on the commands those controls send.

Five tabs only just fit: at 140 columns they need 72 of the 85 that row can
spare, and with an icon each and the menu's name beside them they needed 89.
That is why a tab is a word with no icon, and why a menu with tabs is not also
named on that row — the highlighted row in the left column already names it.
Below about 128 columns they scroll, with the active one always dragged into
view, because the scrollbar is hidden and a tab you cannot see is not a tab.

A plugin gets its own row in the first section rather than being filed inside a
built-in menu, which is why Waybar appears beside Window Manager rather than
under Appearance. A plugin can still ask to be one more tab inside an existing
menu by naming it in `PluginInfo.domain_id`.

Four ids this menu used to go by — `desktop`, `power_net`, `workflows`,
`system_ops` — are still accepted by `--view`, as are all the page ids.
`settuings --list-views` prints the lot. There was a fifth: `hardware`, which
aliased Displays back when the left column had a HARDWARE row holding displays
and inputs. It is now Diagnostics' own CPU/memory/sensors tab, so
`--view hardware` opens the page that is actually called that.

### Devices

Two tabs: what is attached to the bus, and what you can mount.

- **PCI Devices** — every device on the PCI bus, grouped by class, with its
  slot, vendor and device ids, and the driver bound to it.
- **Drives** — the attached drives in two tables, **removable** and
  **internal**, with mount and unmount for the first and a mount-point link
  for either.

**The device list comes from sysfs, and only the names come from `lspci`.**
`/sys/bus/pci/devices` gives the slot, the class and the numeric ids on every
machine. Turning `8086:a0ed` into "Intel Corporation Alder Lake-P PCH USB" needs
`pci.ids`, which ships with `pciutils`; without it the table draws in full with
the ids in place of the names, and the line under it says which package supplies
them. The class *names* never come from `lspci` either — they are the PCI
specification's own table, so which group a device is filed under, and the order
the groups appear in, do not change depending on what is installed.

**Mounting is `udisks2`, so no password and no root.** Its polkit policy
distinguishes mounting removable media from mounting a system disk, and grants
the first to an **active local session** without a password — which is the
entire reason this page can exist without asking for root. The second it does
not grant, and this page does not prompt: it runs `udisksctl` with
`--no-user-interaction` and shows the refusal **unedited**, because polkit names
the action it denied and that sentence is the only thing that tells you whether
the answer is "plug it into a seat" or "this device is not removable". Which
actions a given udisks2 grants is its policy file's business, not this page's —
nothing here hardcodes an action name or predicts the verdict.

**udisks2 picks the mount point, not this page.** It mounts at
`/run/media/$USER/<label>`, and nothing here edits `/etc/fstab` — a persistent
mount is a root-owned system file and this package never writes one. "Set up a
mount point" therefore means a **symlink** into a base directory you choose
(`~/mnt` by default, stored in `~/.config/settuings/settings.json`), pointing at
wherever udisks2 actually mounted the drive. The links survive a reboot; the
mount itself does not.

**The drive you booted from cannot be mounted or unmounted here.** The
filesystem at `/`, the paths it needs (`/boot`, `/boot/efi`, `/usr`, `/var`,
`/etc`) and every other filesystem on the same disk have both buttons greyed
out, with the reason shown under Selected. The whole disk and not just the one
partition, because pulling an EFI partition out from under a running system is
the same mistake one row further down. `/` is found at any depth, so an
encrypted install with `/` on an LVM volume inside a LUKS container is
recognised by the disk underneath it. The refusal is in the service, not only
in the button: no `udisksctl` call is built for those devices at all. It is not
a privilege boundary — `umount` is a shell away — it is the page declining to
offer an action that would take the machine down.

The cost, stated plainly: a spare data partition on the system disk is also
read-only to this page. That is the cheaper half of the trade, and mounting it
would have needed an admin password from udisks2 anyway.

**LUKS: a locked container is listed, and settuings will not unlock it.**
`crypto_LUKS` is a container format, not a filesystem, so `lsblk` reports an
`fstype` and the row looks mountable while `udisksctl mount` on it can only
fail. Unlocking needs a passphrase, and this page runs `udisksctl` with
`--no-user-interaction` precisely so it can never prompt for one — so Mount is
greyed and the row tells you what to run:

```bash
udisksctl unlock -b /dev/sdb1     # then press Refresh
```

After that nothing special is needed: the filesystem inside appears as its own
row and mounts from here like any other drive. The missing piece is only the
passphrase prompt — udisks2 grants `encrypted-unlock` to an active local
session for removable media the same way it grants mounting, so an unprivileged
unlock is possible; it needs a password field on this page and a passphrase fed
to `udisksctl` on stdin.

**Removable is three tests, not one.** `RM` is not set on most USB SSDs, so
`HOTPLUG` catches those, and `TRAN=usb` catches an enclosure that reports
neither. A drive matching any of the three is removable.

`pciutils` and `udisks2` are both in `deps-optional`: each tab draws without
its tool and says what it is missing.

### System Diagnostics

Three tabs, because the machine says more about itself than one page holds:

- **Overview** — hostname, OS, kernel, uptime; firmware (UEFI or BIOS), Secure
  Boot, failed systemd units, the kernel command line; and which WM backend
  answered.
- **Hardware** — CPU model and core count, utilisation measured from
  `/proc/stat` (per core, not derived from the load average), load averages
  against the core count, RAM and swap, and every temperature and fan reading
  the machine offers. `lm-sensors` gives the chips their proper labels;
  without it the readings come straight from `/sys/class/hwmon`.
- **Storage** — every whole disk the kernel can see, with model, capacity,
  mountpoints and live temperature, plus the selected drive's SMART log:
  power-on hours, wear, data written and read, spare blocks, error counts.

**Nothing on these pages is invented.** A reading that could not be taken shows
as `unknown` in a field or `—` in a table cell, never as a plausible number.
That is a deliberate reversal: the old page answered an unreadable
`/proc/meminfo` with a confident "8192MB / 16384MB (50%)" that was a constant
in the source.

**SMART needs a privilege, and the page degrades rather than failing.** Reading
an NVMe health log is an admin passthrough command, which settuings does not
have and does not ask for. It tries, in order:

1. **udisks2** over the system bus, via `busctl`. Its polkit policy marks
   `org.freedesktop.udisks2.nvme-smart-update` as `allow_active`, so an active
   local session refreshes a SMART log with **no password at all** — and
   reading the log udisks2 has already cached needs no authorisation. This is
   why `apt install udisks2` is the recommended way to get the health columns.
2. **`smartctl --json`** from `smartmontools`, which answers when settuings is
   running as root. `sudo settuings --view storage` therefore shows more than
   `settuings --view storage` does.
3. **Neither** — the drives table still draws in full from the kernel, the
   SMART columns read `—`, and the line under the table names what is missing
   and how to fix it.

Both are in `deps-optional`: the page works without either.

### Keybindings

- `q`: Quit
- `r`: Reload Window Manager config (`swaymsg reload`)
- `m`: Toggle active WM backend (Sway ⇄ Mock)
- `e`: Toggle Expand / Collapse all section cards in current view. A page that
  is one thing rather than a column of cards — Keybindings — says so instead
- `[` / `]`: Switch to previous / next sub-category tab
- `1` – `9`: Jump to a menu, in the order the left column lists them
  (Window Manager, Appearance, Audio, Network, Bluetooth, Power, Services,
  Apps, Diagnostics). Plugin rows get no key: which ones exist depends on
  what is installed, so a fixed key would mean two different things on two
  machines.
- `Tab` / `Shift+Tab`: Navigate controls

### Developer setup

```bash
# Install in editable mode, instead of through install.sh
pip install -e .
```

### Interactive Prototype

An interactive standalone HTML mockup of the sub-category ribbon and collapsible
cards is available at:
- `settuings_redesign.html`

It still shows the earlier five-domain left column, before plugins and backends
were split off from the system menus.

## Architecture & SwayDesk Inheritance

`settuings` separates window manager-specific features (displays, workspaces, gaps, borders, keybindings, input peripherals) from generic Linux subsystems (audio, networking, power, appearance, systemd services, diagnostics). The left column says so out loud: that split is the PLUGINS & BACKENDS / SYSTEM division described under [The menu](#the-menu), and it is what decides whether a menu offers a backend to choose.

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
    ├── navigation.py       # The menu: sections, domains, pages, and --view id resolution
    └── views/              # Displays, WM, Inputs, Audio, Network, Power, Appearance, Services, System
        ├── wm_view.py      # Window layout: gaps, borders, focus, Apply/Reload, IPC log
        ├── wm_keys.py      # Keybindings & shortcuts -- its own page, not a card on Layout
        ├── wm_exec.py      # The compositor's exec directives
        ├── startup.py      # XDG autostart -- the other half of what used to be one page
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
