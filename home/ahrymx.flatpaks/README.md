# flatpaks

## What it is

A Textual TUI for Flatpak, styled like devpods. It does what Flatseal does,
editing each app's permission overrides, and adds three things Flatseal
doesn't have:

- **Apps** shows the installed apps grouped under User and System, with the
  permission form for the chosen one. Long names wrap, so the list stays
  narrow. Runtimes are left out, because they have no
  permissions to edit. An app you have overridden is marked `✎`. A wrapped
  name's second line is indented, so it reads as part of the line above. The
  box above the list narrows it by name or app id as you type: `/` jumps
  there, `Escape` clears it.
- **Upgrades** lists pending updates from both installations. Press Enter on a
  row to read what the remote says about it: the version and size, any
  end-of-life notice, the release notes when the remote publishes AppStream,
  and **the permissions the update would add or remove**. That comes from
  comparing the installed metadata with the new commit's, before anything is
  installed. `flatpak update` doesn't show you that. **Check permissions**
  asks that of every app update at once, in the background, and fills the
  table's Permissions column: `—` for no change, `+2 −1`, and `⚠` when an
  added grant is broad. It runs only when you press it, because each row is a
  round trip to the remote. The installation shows after a name only when
  both installations have updates waiting.
- **Global Settings** is the same form over Flatpak's own global override,
  `~/.local/share/flatpak/overrides/global`. That's the file
  `flatpak override --user` writes when no app is named. It applies to every
  app, including ones installed later. An app's own override still wins over
  it. The line at the top counts the apps it changes right now, and the
  folded card under it names them; each name opens the app on Apps.
- **Overview** has one row per permission in effect, with the apps that hold
  it beside the table (below it on a narrow page). Broad grants (`host`,
  `home`, all devices, the session or system bus, `devel`, X11 without
  Wayland) are tagged, and so are changed ones: held by an app whose own
  metadata doesn't ask for it, the same rule as the form's marks. The filter
  shows either kind alone. Each app opens it on Apps.

**The form is tabbed by category**, the same on Apps and Global Settings. The
tabs are pills in the header, where devpods puts its pages; pressing one changes
what the form shows without leaving the page, so the chosen app and any unsaved
changes stay put:

| Tab | Holds |
| --- | --- |
| Overview | a read-only table of every permission in effect, with its group and the layer it comes from; on Apps, `+` marks one added since install and `−` one the app shipped with that is gone. Then the portal answers (Apps only), the environment variables, and any items kept as written |
| Share | network, IPC |
| Socket | X11 (and its fallback), Wayland, PulseAudio, the D-Bus sockets, the SSH and GPG agents, smart cards, printing |
| Device | GPU, input, USB, virtualization, shared memory, all devices |
| Allow | flatpak's `features`: devel, multiarch, bluetooth, canbus, per-app `/dev/shm` |
| Filesystem | the named locations, your own paths, and the persistent directories |
| Bus | session and system bus names |

`[` and `]` step through the tabs. The open tab stays open when you add a
row, and when you move to another app.

**Portal answers** are on the app's Overview: running in the background,
notifications, the camera, location, screenshots, realtime priority and
GameMode. They aren't in the override file. xdg-desktop-portal keeps them in
its permission store, and flatpaks reads and writes them with
`flatpak permission-show`, `permission-set` and `permission-remove`. Default
means nothing is stored, so the portal asks the first time. A value the form
has no word for is shown "as stored" and left alone unless you pick another.
The store has no global answer, so Global Settings has no portals. The
microphone and speaker entries that flatpak lists aren't offered, because no
portal reads them.

**Each setting has three states.** A row can be *default*, *grant* or *revoke*,
and pressing it moves to the next. In the default state the row shows what
the layers below give the app (`default · on`) and names the layer the answer
comes from: the app's own metadata, the global override, or a system override.
Without that state you couldn't tell "the app asks for this" from "I granted
this". **Reset** removes the override, so the app goes back to its own
metadata.

When a layer other than the app's own metadata decides a row, the row names
it (`on from user global`). A row the app decides says nothing more, because
`default · on` already says it. The raw key and the whole story are in the
row's tooltip.

**Settings changed since install are marked** with a bar down the row's left
edge and a bold name. A setting is changed when the app gets something
different from what its metadata asks for, whichever layer did it: your
override, the global one, or a system one. The comparison is by what the app
gets, not by what a file says: an override that grants what the app already
asks for, or revokes what it never asked for, changes nothing and isn't marked.
The mark follows unsaved edits too, so it shows what the app will get once you
save. On Global Settings, where no app's defaults apply, every setting in
force is marked.

**Unsaved edits aren't thrown away without asking.** Leaving a page and
coming back keeps your draft: a page is only read again on arrival when it
holds nothing unsaved. `r`, `q`, and choosing another app (here or from
Overview) each ask before dropping a draft.

**Only user overrides are written.** System overrides
(`/var/lib/flatpak/overrides`) are read and shown, but never changed, so root is
never needed. A user override applies to a system-installed app too, because
flatpak reads user overrides for every app.

**Effective means after every layer**, in flatpak's own order (from
`flatpak_dir_load_deployed`):

1. the app's metadata
2. the system global override, then the system app override (system installs only)
3. the user global override
4. the user app override

`x` grants, `!x` revokes, and a higher layer's word replaces a lower one's.
`!host:reset` clears every filesystem below it. Persistent paths accumulate
across layers.

**Writes go straight to the keyfile**, the way Flatseal does it.
`flatpak override` can't remove a single key: `--reset` removes all of them. So
the command line can't say "back to the app default". Each write:

- touches only the keys whose meaning changed, so your comments, unknown keys
  and spellings (`home:rw` stays `home:rw`) survive
- is atomic (a temporary file, then `rename`)
- copies the old file first to `~/.local/state/flatpaks/backups/<id>.<stamp>`

A file left with no keys is removed rather than written empty, because no file
is how flatpak spells "no override".

The keys:

| Key | Does |
| --- | --- |
| `1`–`4` | open Apps, Upgrades, Global Settings, Overview (or press the page's own numbered button when it has one) |
| `[` / `]` | the previous or next tab of the permission form (the header's pills) |
| `/` | the app filter on Apps |
| `e` | fold or unfold every card on the page |
| `r` | read the machine again |
| `ctrl+b` | fold the sidebar |
| `q` | quit |

On Apps and Global Settings the numbered buttons are Save, Discard and
Reset. Save on Apps writes the override file, then each portal answer you
changed, one `permission-set` or `permission-remove` apiece. A portal that
fails is named in its own notice and doesn't undo the file. On Upgrades they're Update selected, Check permissions, Update all (user)
and Update all (system). Updates stream into a log card, one installation per command, as
`flatpak update --user|--system -y --noninteractive [ref]`. A system update may
still ask polkit for a password. That prompt comes from flatpak, not from
flatpaks.

## Install

From this package directory:

```bash
./install.sh
```

It asks where to put three things, then builds a virtualenv and installs
flatpaks into it:

| What | Default |
| --- | --- |
| launcher | `~/.local/bin/flatpaks` |
| virtualenv and app data | `~/.local/share/flatpaks` |
| desktop entry | `~/.local/share/applications/flatpaks.desktop` |

`./install.sh -y` accepts every default without asking, which is what
`bootstrap` does.

`install.sh` needs `lib/common.sh` from the repo root, so run it where it sits.
It walks up to find it, and doesn't work as a single file copied out of the
checkout. The virtualenv it builds, and flatpaks inside it, are standalone.

`./flatpaks-run` is the development path: an editable virtualenv in this
checkout, so an edit here is live the next time you run it.

## Flags

```
    --bin-dir PATH       Path for the launcher (default: ~/.local/bin)
    --app-dir PATH       Path for the virtualenv and app data
    --desktop-dir PATH   Path for the .desktop entry
    --terminal CMD       Terminal command prefix for the desktop entry
    --no-desktop         Skip the desktop entry
-y, --yes                Non-interactive: accept the defaults without asking
-n, --dry-run            Print what would happen and touch nothing (implies -y)
                         Every option above also accepts --opt=VALUE
    --uninstall          Remove what this installer created
    --status             Report whether each destination is installed
    --payload            List what this package would place
-h, --help               Show this help message
```

`--copy` and `--link` are refused rather than ignored. This package builds a
virtualenv and writes its launcher from a heredoc, so there's nothing to copy
or symlink.

The application itself takes no options beyond `--help` and `--version`.

## What it places

`./install.sh --payload` is the answer. It's derived from the one declaration in
`install.sh` that install, uninstall and `--status` are all derived from:

```
gen    ~/.local/bin/flatpaks                            (generated launcher)
gen    ~/.local/share/applications/flatpaks.desktop     (generated)
tree   ~/.local/share/flatpaks/venv                     (built; proved by pyvenv.cfg)
gen    ~/.local/share/flatpaks/uninstall.sh             (generated)
app    ~/.local/share/flatpaks/crash.log                (written by the program)
```

When run as root, the first four rows move to `/usr/local/bin`,
`/usr/share/applications` and `/opt/flatpaks`. The `app` row stays under
`$XDG_DATA_HOME/flatpaks` for the reason devpods' README gives.

The program also writes two things the installer doesn't claim:

- `~/.config/flatpaks/settings.toml`, which holds the last app, the theme and
  the folded sidebar
- the override backups under `~/.local/state/flatpaks/backups/`, which are
  copies of your own files

The override files themselves (`~/.local/share/flatpak/overrides/`) belong to
flatpak, and the installer has never heard of them. Nothing is written to your
shell configuration.

## Dependencies

| Package | Why |
| --- | --- |
| `flatpak` | every list, every read and every update, and the portal answers (`flatpak permission-*`, which needs a session bus) |
| `python3` | the application |
| `python3-venv` | `python3 -m venv`, the first thing the installer does |

`textual`, `rich`, `pydantic` and `tomli-w` are Python dependencies, installed
into the virtualenv. They aren't apt packages and aren't in `package.meta`.

flatpaks runs without flatpak installed. It starts, and each page says flatpak
isn't installed. Global Settings still edits `overrides/global`, which is just a
file.

## Uninstall

```bash
./install.sh --uninstall
```

`--uninstall -y` skips the confirmation, which is what `bootstrap` passes.

Or, without this checkout, use the helper the installer generated:

```bash
~/.local/share/flatpaks/uninstall.sh
```

Both remove only what carries this installer's marker, and take the
application directory apart row by row. The directory itself is removed only
once it's empty.

Neither touches your overrides, their backups, or the settings file. Removing
flatpaks leaves every app with the permissions you gave it.

## Tests

```bash
./check.sh                      # the package agrees with itself
python3 -m pytest -q tests      # the suite (pytest-xdist: -n auto)
```

`check.sh` runs without pip, a virtualenv, textual or flatpak. It covers the
packaging, plus two properties no test can see:

- **One door.** Only `services/flatpak.py` starts a process, because the
  suite's net replaces `subprocess` in that module and nowhere else.
- **No clock.** Nothing polls on a timer.

Its header carries its measured mutant table.

The suite never reaches the real flatpak. An autouse fixture replaces
`subprocess.run` and `Popen` in the service with a refusal, and points
`FLATPAK_USER_DIR`, `FLATPAK_SYSTEM_DIR` and `XDG_STATE_HOME` at `tmp_path`, so
a Save in a test can't write your overrides. `tests/fake_flatpak.py` answers
from fixtures. There's no flatpak on the development box or in CI, so the
fixtures are hand-written from flatpak's documented output shapes rather than
captured. `tests/fixtures/README.md` says so, and gives the commands to capture
real ones.

Every test file's docstring carries a measured mutant table: each mutant
planted, the whole suite run, the file restored. 203 rows across 14 files, from 159 distinct
mutants: a mutant that fails tests in several files is a row in each. Every
one is caught but one, an equivalent mutant that its row explains. 11 rows read
`0 -> n`: mutants that once survived, each caught by the test written
for it. The sweep runs on copies of the package, so a sweep that is stopped part
way can't leave a mutant in the tree. `check.sh`'s header holds its own
table: 17 mutants, each one error.

## How it is put together

```
flatpaks/
  core/      keyfile.py      a GLib keyfile kept as its lines, so a write changes only what it must
             permissions.py  the vocabulary: Flatseal's labels, sections and the broad set; one source
             portals.py      the permission store's portals and their words, from xdg-desktop-portal's source
             context.py      a keyfile's permission groups as data; write by meaning; merge
             effective.py    layers in flatpak's order, grants, the upgrade diff
  services/  flatpak.py      the one subprocess door
             overrides.py    read both directories, write the user one: backup, atomic
             appstream.py    release notes from the remote's catalogue on disk
  ui/        views/          apps, upgrades, global_settings, overview
             widgets/        app_list, permission_form (shared by Apps and Global Settings),
                             fitted_table (columns sized to the page, again on every resize)
```

The chrome is copied from devpods rather than imported, because each package
in this repo stands alone: the sidebar, header, view base, status card,
keybind button, stream log, confirm dialog and stylesheet. Each copied file
names its source.
