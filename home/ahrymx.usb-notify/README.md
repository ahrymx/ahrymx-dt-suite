# usb-notify

## What it is

A small daemon that puts a desktop notification on screen when a removable
drive is plugged in or pulled out.

A sway desktop has no file manager sitting in the background, so nothing
notices a USB stick arriving. This notices. It does not mount anything —
mounting is a decision and this is an announcement, and the two belong apart.
Settuings' **Block Devices** menu is where the mounting lives; the notification
exists to tell you to go and look.

It watches the kernel's own device events through `udevadm monitor --udev`,
asks `lsblk` what the device is, and calls `notify-send`. It runs as a
**systemd user service**, needs no root at any point, and is reversible.

**Why udev and not udisks2.** Both would work, and udisks2 would even give
nicer names — but watching the system bus with `busctl monitor` needs root,
which would turn a desktop notifier into a privileged service. `udevadm
monitor --udev` is readable by any user. The cost is that udev's events are
about *kernel* devices, so the names are looked up with `lsblk` afterwards
rather than arriving with the event.

**Why `--udev` and not the default.** `udevadm monitor` prints every event
twice: once as `KERNEL`, when the kernel announces it, and once as `UDEV`,
after the rules have run. Only the second has had its symlinks and properties
applied, and only the second is late enough for `lsblk` to answer about the
device. Watching both would notify twice for one stick.

**One stick is one notification.** Plugging a drive in fires a udev event for
the disk and one for every partition on it, all within milliseconds. A disk
that has just been announced is not announced again for a couple of seconds,
because announcing each event is the behaviour that makes people turn a
notifier off.

**Only removable media.** The same three-way test settuings makes, for the same
measured reason: `RM` is not set on most USB SSDs, `HOTPLUG` catches those, and
`TRAN=usb` catches an enclosure that reports neither. An NVMe drive appearing
is not news.

## Install

```sh
./install.sh                    # symlink the daemon, write the unit
./install.sh --enable           # and enable and start the service
./install.sh --dry-run          # show what would happen, change nothing
```

Installing does **not** enable the service. The unit is written and left
alone, because starting a background daemon is a thing to opt into rather than
something an install does to you. To start it afterwards:

```sh
systemctl --user daemon-reload
systemctl --user enable --now usb-notify.service
```

Before trusting it to a service, check the pieces by hand:

```sh
usb-notify --list                 # the removable drives attached right now
usb-notify --test-notification    # prove the desktop can show one
usb-notify --verbose              # run in the foreground, log every event
```

## Flags

```
./install.sh                  install (symlink) the daemon and write the unit
./install.sh --link           symlink the daemon (default)
./install.sh --copy           copy instead of symlinking
./install.sh --dry-run        preview actions without modifying anything
./install.sh --uninstall      remove files/links created by this script
./install.sh --enable         also enable and start the user service
./install.sh --bin-dir DIR    install the daemon into a custom directory (default: ~/.local/bin)
./install.sh --unit-dir DIR   install the unit into a custom directory
./install.sh --status         report whether each destination is installed
./install.sh --payload        list what this package would place
./install.sh -h|--help        this
```

Existing files are backed up to `<name>.bak.<timestamp>` before replacement.

The daemon's own flags:

```
usb-notify                        watch for drives (what the service runs)
usb-notify --list                 print the removable drives attached now, notify nothing
usb-notify --test-notification    send one notification and exit
usb-notify --verbose              log every event, including the ignored ones
```

## What it places

```sh
./install.sh --payload
```

Two destinations:

| Kind | Where | What |
| --- | --- | --- |
| `file` | `~/.local/bin/usb-notify` | the daemon — a symlink into this checkout, or a copy under `--copy` |
| `gen` | `~/.config/systemd/user/usb-notify.service` | the unit, generated |

The unit is **generated** rather than shipped because its `ExecStart` names
`--bin-dir`, which is a flag. A shipped unit file would be correct right up
until somebody passed `--bin-dir`, and would then point at a daemon that is not
there. `check.sh` holds the two to each other.

`WantedBy=default.target`, not `graphical-session.target`: binding to the
graphical session would be tidier, but sway does not start that target unless
something tells it to, and a notifier that silently never runs is worse than
one that starts a few seconds early. `After=` still orders it behind the
session when there is one.

Nothing is written outside `$HOME`, nothing is added to `$PATH` that was not
already there, and `/etc/fstab` is never touched.

## Dependencies

| Package | Why |
| --- | --- |
| `python3` | the daemon. Standard library only — no venv, no pip |
| `udev` | `udevadm monitor`, the event source |
| `util-linux` | `lsblk`, which says what a device is |
| `libnotify-bin` | `notify-send`, which puts it on screen |

Optional:

| Package | Why |
| --- | --- |
| `systemd` | only to run it as a service. The daemon runs fine in a terminal without it |

`udev` and `util-linux` are part of any Debian base system, so the one worth
checking is `libnotify-bin` — without it the daemon starts, watches, and
announces nothing. It says so in its log when that happens.

A **notification daemon** also has to be running for anything to appear on
screen: mako, dunst, swaync. That is not a package dependency because it is a
choice, and `usb-notify --test-notification` is how you find out whether yours
is working.

## Uninstall

```sh
./install.sh --uninstall
```

Stops and disables the service first, then removes both destinations, then
reloads systemd. That order matters: removing the unit while the service is
running leaves systemd holding a service whose unit file is gone, which keeps
running until the next logout and reports as `not-found` the whole time.

Only files this package placed are removed. A copy whose bytes still match the
source, and a symlink that points into this checkout, are both recognised as
ours; anything else is left where it is.

## Tests

```sh
bash check.sh                   # verify the repo
python3 -m pytest -q tests      # the daemon's own tests
```

`check.sh` verifies the repository: that the files are there and parse, that
the generated unit's `ExecStart` names the path the payload installs, that the
unit carries the marker uninstall looks for, that every declared dependency is
documented here, and — where there is a `udevadm` to ask — that
`udevadm monitor --udev` still prints the lines the daemon's regex expects.

The test suite covers the decisions: which events are ignored, that one stick
produces exactly one notification, that a removal of something never seen says
nothing, that seeding announces nothing by itself, and what the text reads
like. It does **not** prove that `udevadm` prints what is expected — that is
`check.sh`'s job on a machine that has one, and the regex skips a line it
cannot read rather than crashing on it.

## What it cannot do

Worth knowing before you rely on it:

- **It will not notify about a drive that was already attached when it
  started.** It records what is present so that pulling that drive out is
  recognised, but it announces nothing at startup — a daemon that popped one
  notification per attached disk every time the session began would be noise.
- **It needs to run inside the desktop session.** `notify-send` talks to the
  session bus, so a service started before `DBUS_SESSION_BUS_ADDRESS` exists
  has nowhere to send anything. It warns once when that is the case and
  `Restart=on-failure` brings it back.
- **A drive pulled out without being unmounted is still announced**, because
  the announcement comes from udev and not from the filesystem. The data loss
  that may go with it is not something this can prevent or report.
