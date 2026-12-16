# 📊 Waybar Main Taskbar (with SettUings Shortcuts)

## What it is

A flat, squared **Waybar taskbar** for Debian 13 (Trixie) and Sway, with interactive shortcut links into the [SettUings](../settuings) system control center.

Each module is a card: 2 px corners, one hairline border, no drop shadow and no glow. The foreground is monochrome — a module does not own a colour. The accent marks what is active and nothing else, and colour appears only when something has a state worth interrupting you for: charging, low, critical, recording, destructive. [The look](#the-look) says what that means for a module you add later.

```
+-------------------------------------------------------------------------------------------------------------------------+
|  [ 󰀻 | 1  2  3 | Window Title ]         [ 󰥔 14:30 ]         [ 󰤨 Home | 󰕾 80% | 󰂯 | 󰁹 95% | [ 󰀄 ] ]  |
+-------------------------------------------------------------------------------------------------------------------------+
```

There are four drawers: `󰀻` apps on the left (SettUings, screen recorder),
`󰂯` / `󰂱` Bluetooth on the right (connected peripherals), the CPU readout (which
opens onto memory, disk and network throughput), and `󰀄` session on the far right
(log out, lock, suspend, reboot, shutdown). **Click a handle to open one, click
again to close it.** A handle carries no action of its own — the actions live
inside, where a misclick cannot reach them, and shutdown sits at the far end from
the handle.

"No action" means **no press binding at all**, not merely no `on-click`.
Waybar connects a module's own button-press handler if any press binding is
configured — right, middle and the side buttons included, plus an `actions`
object — and that handler consumes every button whether or not the one pressed
matched anything (`AModule::handleUserEvent`, which ends `return true`). The
group's `click-to-reveal` listens on its own event box, outside the child's, so
it never sees the click. The hardware drawer was dead this way: its handle kept
a `on-click-right: settuings-launch --view system` through the move to click.
That right-click now lives on the memory and disk pills inside the drawer,
where it was already. Release bindings are the exception — a different signal —
but there is no reason to want one. While a recording is running the centre
clock transforms into a blinking `● REC (MM:SS)` alarm pill.

Click rather than hover is deliberate. A hover-opened drawer expands whenever
the pointer crosses the bar on the way somewhere else, which in the session
drawer's case puts five actions under a moving cursor. Waybar has no
hover-delay option in any released version — `reveal-delay` was merged upstream
on 2026-07-03, which is after 0.15.0 — so `drawer.click-to-reveal` is the whole
mechanism, and it is supported by the 0.12.0 that Debian 13 ships. `check.sh`
requires it of every drawer, so one added later cannot quietly go back to
hover.

## Install

From this package directory:

```bash
./install.sh
```

That copies the configs into `~/.config/waybar`, installs the launcher helpers
into `~/.local/bin`, generates the config the bar reads, and restarts a running
bar. Anything already in place is backed up to
`<name>.bak.<timestamp>` first.

Re-running it is how you update, and it keeps whatever you have set in
SettUings — see [the generated config](#the-generated-config) below.
`--reset-config` is the one flag that throws those answers away.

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
./install.sh --font-dir DIR install the icon font into custom font dir
./install.sh --copy       copy configs (the default; here for symmetry)
./install.sh --status     report whether each destination is installed
./install.sh --payload    list what this package would place
./install.sh --reset-config  remove your SettUings answers, then generate
./install.sh -h|--help    this
```

## What it places

```
~/.config/waybar/config.base.jsonc     ours: the bar's structure. Replaced every install.
~/.config/waybar/config.jsonc          the bar, generated from the base and your answers
~/.config/waybar/style.css             its styling
~/.config/waybar/config                -> config.jsonc (Waybar reads either name)
~/.config/waybar/scripts/cpu-sensors.py
~/.config/waybar/scripts/disks.py
~/.config/waybar/scripts/waybar-config.py
~/.config/waybar/scripts/audio-cycle.py
~/.config/waybar/scripts/clock.py
~/.config/waybar/scripts/bluetooth-devices.py
~/.config/waybar/scripts/removable-drives.py
~/.local/bin/settuings-launch          terminal wrapper the modules call on click
~/.local/bin/waybar-cpu-sensors        the same sensor script, under its old name
~/.local/bin/waybar-config             the generator, so SettUings can call it
~/.local/bin/waybar-audio-cycle        output switcher the audio module calls
~/.local/bin/waybar-clock              dynamic clock and recording timer module
~/.local/bin/waybar-bluetooth          bluetooth drawer devices module
~/.local/bin/waybar-removable-drives   removable USB and LUKS drive manager module
~/.local/share/fonts/SymbolsNerdFont-Regular.ttf   the bar's icons (see below)
```

**The icon font is shipped with the package.** Nearly every icon on the bar —
network, battery, power, the tray, bluetooth, the clock — is a Nerd Fonts
Material Design glyph, at code points from U+F0000 up. Debian packages no Nerd
Font, and `fonts-font-awesome` has none of these, so without it a fresh machine
draws empty boxes. `fonts/SymbolsNerdFont-Regular.ttf` is the symbols-only font
from Nerd Fonts v3.4.0 (MIT, `fonts/LICENSE-nerd-fonts`); the installer places
it and refreshes the font cache, and `./check.sh` fails if the bar ever uses an
icon the font does not have.

`~/.config/waybar/settuings.jsonc` is **not** in that list and never will be: it
is yours, and no installer here writes or removes it. SettUings writes it;
`./install.sh --reset-config` is the only thing in this package that deletes it,
and it says so when it does.

`./install.sh --payload` prints this list for the paths you are actually using,
and it is the same declaration install, uninstall and `--status` all read, so it
cannot drift from what the script does.

Two of those rows exist only because of history. The `~/.local/bin` copy keeps
the name `waybar-cpu-sensors` across the `.sh` → `.py` rename so a bar that
already calls it keeps working, and uninstall also reclaims the old
`scripts/cpu-sensors.sh` name so an older install is not left orphaned.

`settuings`' own Waybar plugin writes one file into this directory — the answers
above. It is the one deliberate overlap in this repo, it is covered end to end
by `lib/tests/test_waybar_asset_paths.sh`, and the root README explains it.

## Dependencies

```bash
sudo apt update
sudo apt install waybar fonts-jetbrains-mono fonts-font-awesome
```

`waybar` is required; nothing displays without it. `fonts-jetbrains-mono` is the
bar's text font, which its widths are measured against. The icon font is not
an apt package at all; the installer places it (see
[What it places](#what-it-places)). The installer also reports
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

`./check.sh` parses `config.jsonc` and asserts that every module any list or
drawer names is actually defined, that each drawer has something in it, and that
no drawer handle is clickable. `./check` at the repo root runs both of these, for
this package and every other.

---

## The generated config

The file Waybar reads is not shipped. It is made, on every install, out of two:

```
home/ahrymx.waybar/config.jsonc   ->  ~/.config/waybar/config.base.jsonc   ours
                                   ~/.config/waybar/settuings.jsonc     yours
                                                  |
                                          waybar-config generate
                                                  v
                                   ~/.config/waybar/config.jsonc        generated
```

The base holds the structure: which modules exist, what they do, which drawer
they live in, and in what order. It is replaced on every update, so a new module
or a fixed icon reaches a machine that has been running this for a year.

The answers hold only what SettUings asks you: position, height, floating or
edge-to-edge, the clock format, and which modules to leave out. They are never
touched by an installer.

The merge rule is **filter, never rebuild**. The base decides what is on the bar
and in what order; an answer can only *subtract* a module and set those few
values. That one rule is the whole design:

- an update cannot discard your settings, because it does not write that file;
- a Save cannot discard a module, because it cannot write the module lists —
  so a drawer added to the base after SettUings was last touched stays on your
  bar;
- and nothing has to keep a second copy of the config in step with the first,
  which is what used to drift.

The generated file carries `// generated by waybar-config` as its first line.
That marker is how `--uninstall` knows it may remove it: edit it by hand and
uninstall reports it as kept instead. Editing it is still the wrong place to
edit — the next install regenerates it — so change `config.base.jsonc` for
structure, or SettUings for answers.

To regenerate by hand, or after editing the base:

```bash
waybar-config generate      # merge base + answers into config.jsonc
waybar-config reset         # discard the answers, then merge
```

## The look

Three rules, and every line of `style.css` is downstream of them:

1. **A module is a card.** 2 px radius, one hairline border, a flat surface. No
   capsule, no drop shadow, no coloured glow.
2. **The foreground is monochrome.** A module does not own a colour. It is
   `@fg`, or `@fg-dim` when it is secondary (the window title), or `@fg-off`
   when it is switched off (muted, disconnected, disabled).
3. **Colour means state.** `@accent` marks what is *active* — the focused
   workspace, a connected radio, a charging battery — and `@warn` / `@alarm`
   appear when something wants attention. Nowhere else.

The palette is declared once, at the top of the sheet, with GTK's
`@define-color`. Adding a module? Give it the card rule and no colour; it earns
one the day it has a state worth interrupting someone for.

`tests/test_waybar.py` holds all three: a radius that creeps back up, a shadow
or glow that returns, a module that claims a resting colour, or an accent that
spreads past what is active each fail a test by name.

The centre is a single custom module (`custom/clock` / `waybar-clock`) rather
than two modules joined by a CSS sibling rule. waybar sets the CSS name on each
module's label and wraps every label in its own event box, so two modules' ids
are never siblings and no combinator joins them — GTK3 supports `~` and `+`,
but there is nothing for them to reach, and no `:has()` to climb back out.
Having one streaming worker render the clock when idle and `● REC (MM:SS)` when
capturing switches the centre cleanly without sibling rules.
`test_no_sibling_rules_between_modules` fails if such a rule comes back.

## Features

- **Flat squared cards**:
  - One hairline border, 2 px corners, no shadow and no glow (Tokyo Night palette).
  - Hover is one step lighter, with a brighter hairline — that is the whole interaction vocabulary. Hover never opens anything; a drawer waits for a click.
  - The active workspace is the only filled thing on the bar.
- **Direct SettUings Shortcuts**:
  - **Apps Drawer (`󰀻`)**: Handle with no action of its own; click expands the app shortcuts.
    - **Quick Launcher (`⚙`)**: Left-click opens SettUings; right-click jumps to Appearance & Themes.
    - **Screen Recorder (`󰕧`)**: Left-click starts `wf-record-yad`. While recording, the centre clock transforms into a blinking `● REC (MM:SS)` alarm pill.
  - **Hardware Drawer (`group/hardware`)**:
    - **CPU & Sensors (`󰍛`)**: the handle, and the one pill that stays visible. It has no click of its own; clicking opens the drawer, clicking again closes it. Its tooltip carries the temperature and sensor breakdown.
    - **Memory, Drives, Network I/O**: inside the drawer. Right-click Memory for System Diagnostics (`settuings --view system`), and Drives for its Storage tab (`settuings --view storage`) — the page with the drive table and the SMART log.
    - **Drives (`󰋊`)** is `scripts/disks.py`, not waybar's `disk` module: that module takes a single `path`, so the bar reported `/` and nothing else. This reads the mount table, so every real filesystem appears — a second NVMe, an external drive, a separate `/home` — and one plugged in shows up at the next interval without anybody editing a config. tmpfs, proc, overlay and the rest are left out (they are RAM or bookkeeping), a device mounted several times counts once (btrfs subvolumes, bind mounts), and `/boot`, `/snap` and the Nix store are skipped. The pill takes the colour of the **fullest** drive.

- **Readings that hold still**: every number in the drawer is padded to its widest form, so the pills do not resize as the values change and shove everything to their right.
  - `{percentage:>3}%` for memory — one column at 8%, three at 100%, otherwise.
  - `{bandwidthDownBytes:=}` for network I/O. `=` is waybar's fixed-width spec for byte rates (`include/util/format.hpp`): it left-aligns the number and pads where the `k`/`M` prefix would go, so `8.0  B/s` and `123.4kB/s` are both nine columns and the unit stays in one place. A bare `{bandwidthDownBytes}` is what made the pill jump every time the rate crossed a power of ten.
  - `cpu-sensors.py` and `disks.py` pad their own numbers, since their text is not a waybar format string.
  - This is exact rather than approximate because the bar's font is JetBrains Mono.
  - **Workspaces**: Right-click opens the page that lists them, beside the monitors
    they sit on (`settuings --view displays`).
  - **Removable Drives Drawer (`group/removable-drives`)**: Automatically hides when no removable USB drives are attached, and appears as a compact handle `󱊞  USB (N)` when removable media are plugged in. Clicking the handle expands the drawer to reveal interactive pills for managing partitions via a floating `yad` dialog (unlock LUKS containers, mount, unmount) and opening SettUings Storage (`settuings --view storage`).
  - **Network Indicator (`󰤨`)**: Click opens Network settings (`settuings --view network`).
  - **Volume & Audio (`󰕾`)**: Left-click toggles mute; **middle-click moves the sound to the next output device**; right-click opens Audio settings (`settuings --view audio`); scroll adjusts volume. On a mouse with side buttons, back and forward step through the devices in either direction.
    - The switch moves every stream that is already playing, not just the default: otherwise the bar would say "Headphones" while the sound carried on out of the speakers.
    - It is middle-click and not Shift+click because Waybar dispatches on the mouse button alone — `on-click` carries no modifier state, so there is no Shift+click to bind (0.12.0).
    - `waybar-audio-cycle next|prev` does the work, through `pactl` where it exists and `wpctl` otherwise — the same order SettUings' own audio service uses. `--dry-run` names the device it would pick.
  - **Bluetooth Drawer (`group/bluetooth`)**: Left-click the handle (`󰂯` / `󰂱`) expands the drawer to reveal each connected peripheral (`󰋋` headset, `󰍽` mouse, `󰌌` keyboard, etc.) with battery percentages; left-click any device opens Bluetooth settings (`settuings --view bluetooth`).
  - **Battery Indicator (`󰁹`)**: Click opens Power & Battery settings (`settuings --view power`).
  - **Dynamic Clock & Recording Timer (`󰥔`)**: Displays time when idle with a Pango calendar tooltip (left-click toggles full date/seconds format). While capturing with `wf-record-yad`, transforms into `● REC (MM:SS)` (left-click stops recording). Right-click opens System Diagnostics (`settuings --view system`).
  - **System Tray (`tray`)**: Generously spaced (`icon-size: 22px`, `spacing: 12px`) with hover states for background app indicators.
  - **Power & Session Group Drawer (`group/power`)**:
    - **Drawer Activator (`󰀄`)**: Handle with no action of its own, to prevent misclicks; click expands the action buttons, and a second click closes them. It is a session glyph, not a power one — the handle no longer looks like the button it hides.
    - **Log Out (`󰗼`)**: Left-click exits Sway session (`swaymsg exit`).
    - **Lock Screen (`󰌾`)**: Left-click triggers screen lock (`swaylock`).
    - **Suspend (`󰤄`)**: Left-click puts system to sleep (`systemctl suspend`).
    - **Reboot (`󰜉`)**: Left-click reboots machine (`systemctl reboot`).
    - **Shut Down (`󰐥`)**: Left-click powers off (`systemctl poweroff`). Last in the drawer, which the leftward animation puts furthest from the handle.
- **Smart Terminal Wrapper (`settuings-launch.sh`)**:
  - Automatically launches SettUings in the user's active/preferred terminal emulator (`kitty`, `foot`, `ghostty`, `alacritty`, `gnome-terminal`).
- **Configurable via SettUings Plugin**:
  - Seamlessly adjust bar placement, height, floating island mode, visible modules, and clock formats directly from the SettUings TUI — and keep them across updates. See [the generated config](#the-generated-config).

## Restarting Waybar

To restart Waybar after configuration changes:

```bash
systemctl --user restart waybar.service || (pkill -x waybar && waybar &)
```

Avoid sending `SIGUSR2` (`pkill -SIGUSR2 waybar`). In Waybar 0.12.0, reloading via `SIGUSR2` leaks GDK display monitor signals, causing duplicate stacked bars to spawn when displays are powered off and on (DPMS/sleep). Full process restart is recommended.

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
