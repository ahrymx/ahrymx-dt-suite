# linux_configs_n_scripts

The userspace layer I install on a personal machine straight after the OS:
file manager config, terminal keybindings, a status bar, a screen recorder, a
settings TUI, and per-project dev containers.

Target is **Debian 13 (trixie) with sway**. It detects other distributions and
tells you what to install by hand rather than guessing — see
[Adding a distribution](#adding-a-distribution).

```sh
git clone https://github.com/ahrymx/ahrymx-dt-suite.git && cd ahrymx-dt-suite
./bootstrap                     # pick from a checklist
./bootstrap --list              # what is here and what it needs
./bootstrap --dry-run --all     # the whole plan, writing nothing
./bootstrap --all               # do it
./bootstrap --status            # what is on this machine already
```

**No git yet?** A fresh Debian install has `curl` but not always `git`. Fetch
the whole repo as one archive and run `bootstrap` from inside it:

```sh
curl -fsSL https://github.com/ahrymx/ahrymx-dt-suite/archive/refs/heads/main.tar.gz | tar -xz
cd ahrymx-dt-suite-main
./bootstrap
```

Two things to know about it:

- **Download the archive, never `bootstrap` alone.** `bootstrap` loads
  everything from `lib/` beside it, so a lone copy fetched with
  `curl -O …/bootstrap`, or piped into `curl … | bash`, has nothing to load and
  stops with "is not inside a checkout of this repo".
- **The archive is a snapshot, not a clone.** It has no `.git`, so there is no
  `git pull` later, and some packages (yazi, wf-record-yad) install as links
  into the folder they were run from, so it cannot just be deleted. To move to
  a clone once `git` is installed (`sudo apt install git`): run
  `./bootstrap --uninstall --all` inside `ahrymx-dt-suite-main`, delete it,
  then clone and run `./bootstrap` from the clone. Uninstall only removes
  files that are still ours, so anything you edited stays.

The archive is only downloadable while the GitHub repo is public. While it is
private, use `git clone git@github.com:ahrymx/ahrymx-dt-suite.git` with an SSH
key, or copy the folder over and run `sync` before unplugging the stick.

Run with no arguments it draws a checklist: every package grouped by scope
and area, with the ones that need root unticked and marked, a line saying
whether your password will be asked for, and `[d]ry-run`, `[i]nstall` and
`[q]uit`:

```
== system ==  !! ROOT: writes /etc and runs apt. Not reversible.
   1) [ ] !! ahrymx.sway-session    ...
== home ==  your own files, reversible with --uninstall
   2) [x] ahrymx.waybar             Floating pill status bar for sway
          2 dep(s) missing
...
4 selected · root: not required

[1-7] toggle   [a]ll  [n]one   [s]ystem [h]ome [t]ools section
[d]ry-run       [i]nstall        [q]uit
```

It is numbered rows and single letters rather than a boxed TUI for the same
reason the rest of this is pure shell: `bootstrap` itself needs nothing
installed first. It does not use `make`, `python3`, `whiptail` or `tput` —
measured, it runs `--dry-run --all` to completion and exits 0 on a `PATH` with
no `python3` at all. It reads stdin rather than `/dev/tty`, so the menu is
drivable from a pipe and therefore testable:
`printf '1\ni\n' | ./bootstrap --menu`. The *packages* have system
dependencies, which it reports (see
[How installing works](#how-installing-works)).

## What is in it

Three scopes, by what part of the system a package writes to. The scope is the
directory, and it is the only thing that says which — see
[Scopes](#scopes).

### `system/` — needs root

Nothing yet. `system/README.md` is the contract the first package has to hold,
written down before there is one. `ahrymx.sway-session` and `ahrymx.nftables`
are what it is shaped for.

### `home/` — your own files, reversible

| Package | Area | What it does | Needs | System packages | Surface |
| --- | --- | --- | --- | --- | --- |
| `ahrymx.settuings` | control | Terminal UI for system, audio, network and window manager settings | — | `python3`, `python3-venv`, `fonts-noto-color-emoji`; optional `pulseaudio-utils`, `wireplumber`, `bluez`, `network-manager`, `libglib2.0-bin` | any |
| `ahrymx.waybar` | desktop | Floating pill status bar for sway, wired to settuings | `ahrymx.settuings`, `ahrymx.wf-record-yad` | `waybar`, `fonts-jetbrains-mono`, `fonts-font-awesome` (icon font shipped); optional `lm-sensors`, `jq` | wayland |
| `ahrymx.usb-notify` | desktop | Desktop notifications when a removable drive is plugged in or pulled out | — | `python3`, `libnotify-bin`, `udev`, `util-linux`; optional `systemd` | any |
| `ahrymx.wf-record-yad` | desktop | Screen recording front end for wf-recorder, with a yad dialog | — | `wf-recorder`, `yad`; optional `slurp`, `jq`, `pulseaudio-utils`, `wl-clipboard`, `libnotify-bin` | wayland |
| `ahrymx.kitty-plugins` | terminal | Kitty keybindings browser, as a kitten bound to a hotkey | — | `kitty`, `python3` | any |
| `ahrymx.yazi` | terminal | Yazi file manager config, keymap, theme and eleven plugins | — | `yazi`; optional `wl-clipboard` | any |
| `ahrymx.devpods` | devel | Textual TUI for rootless-podman development containers | — | `podman`, `python3`, `python3-venv`; optional `skopeo` | any |
| `ahrymx.rsynctui` | control | Space-conservative Textual TUI frontend for rsync profiles, diffs, monitoring and connection diagnostics | — | `rsync`, `python3`, `python3-venv`; optional `openssh-client` | any |
| `ahrymx.sway` | desktop | sway config wired to waybar and settuings (opt-in: not in `--all`) | — | `sway`; optional `waybar`, `kitty`, `fuzzel`, `pulseaudio-utils`, `brightnessctl`, `playerctl`, `grim` | any |
| `ahrymx.flatpaks` | control | Textual TUI for Flatpak permissions, updates and a permission overview | — | `flatpak`, `python3`, `python3-venv` | any |

### `tools/` — copied to `~/Programs`, invoked by hand

| Package | Area | What it does | Needs | System packages | Surface |
| --- | --- | --- | --- | --- | --- |
| `ahrymx.nftables-generator` | network | Browser page that builds an nftables ruleset from a few answers | — | — | any |

Each row is read from that package's `package.meta`, which is also what
`bootstrap` reads — there is no second list.

**`yazi` is not packaged in Debian 13.** `bootstrap --list` says so and points
at the releases page and the `cargo install` line instead of trying.

## Scopes

A package lives in exactly one scope directory, and nothing else says which:

| | `system/` | `home/` | `tools/` |
| --- | --- | --- | --- |
| root | yes, `sudo` per command | **never** | never |
| in `--all` | no, opt in by name | yes, unless `opt-in: yes` | yes |
| `--dry-run`, `--status` | required | required | required |
| `--uninstall` | not offered | required | required |
| `--link` mode | forbidden | allowed | allowed |
| own `install.sh` | yes | yes | no — one shared |

**Scope is derived, never declared.** `META_scope` comes from the parent
directory in `meta_load`, and `scope:` is not a `package.meta` key — writing
one is an unknown-key warning that changes no answer. A package that could
declare `scope: home` could write `/etc` while claiming not to; one that is
*found* under `home/` cannot. It is the same reasoning that makes `name:` have
to equal the directory name: two answers to one question is one answer too
many.

**Phase outranks `needs`.** Everything in `system/` installs before everything
in `home/`, before `tools/`; `needs` orders packages within a phase. So
`ahrymx.waybar` may need a system package and the phase order satisfies it,
while a system package needing a `home` one is a repo error — it asks for the
user's files to be in place before root has run, which no order can deliver.

**Running the `home` scope as root is refused outright.** Every installer would
succeed and leave root-owned files in a `~/.config` the user then cannot
rewrite, and nothing later would report it. The reverse mistake — the system
scope without root — needs no guard, because apt and `/etc` both fail loudly.

## Naming

```
<subdomain>.<subject>
```

Exactly one dot. Lowercase alphanumerics and hyphens inside each segment, never
touching the dot. The subdomain says whose variant this is; `ahrymx` for
everything here.

Almost all of this repo is a wrapper around something upstream, and the dot is
what keeps the two apart *in a repo where both can be named*: `deps: waybar` is
the Debian package, `name: ahrymx.waybar` is our config for it. Those used to be
the same literal string in two namespaces that happened not to overlap. The day
`system/` apt-installs waybar, they would have.

Three prohibitions, each mechanical rather than aesthetic:

- **Never a leading dot.** `meta_list` globs `*/*/`, which does not match
  dotfiles, so `.ahrymx-waybar` would be silently invisible to `bootstrap` and
  `./check` — no error, just absent. Pytest skips dot-prefixed directories too.
  `lib/tests/test_meta.sh` checks this against the directories themselves, not
  through `meta_list`, which by definition cannot see them.
- **Never `*`, `?` or `[`.** Membership is tested as
  `case " ${MO_ORDER[*]} " in *" $pkg "*)`, with the name interpolated into the
  *pattern*. A dot is literal in a glob so dots are safe there; a glob
  metacharacter is not.
- **Exactly one dot**, so `${name%%.*}` and `${name#*.}` split it with no
  parser.

**Short names work.** `./bootstrap waybar` and `./check waybar` resolve to
`ahrymx.waybar`, because the subdomain is the same for everything here and
retyping it buys nothing. Two packages sharing a subject makes the short form an
error naming both candidates, rather than a guess.

**The name is repo-internal.** It is what `package.meta` says and what
`bootstrap` takes as an argument. Nothing on disk is renamed:
`home/ahrymx.waybar` still installs into `~/.config/waybar/`,
`home/ahrymx.settuings` still ships the `settuings` module and the
`settuings-run` binary, and `tools/ahrymx.nftables-generator` installs to
`~/Programs/nftables-generator` — in your own home there is no upstream
nftables generator to be confused with, and the prefix would be noise in a
path you type.

**Surface does not gate installation.** You install waybar from a TTY minutes
after the OS finished, long before sway has ever run; if `surface: wayland`
blocked that, `./bootstrap --all` on a fresh box would skip a third of the
repo. It gates `--check` only, which cannot verify a bar with no compositor.

## Unified and independent

**Independent** means each package installs, checks and uninstalls with no
`bootstrap`, carries its own README and tests, and never touches another
package's files. It does **not** mean a package can be copied out of the
checkout: `install.sh` walks up for `lib/common.sh` and stops with an error if
it is gone. The *payloads* are standalone — `wf-record-yad` is one file you can
put on a USB stick, `ahrymx.yazi` is Lua that Yazi reads directly — but the
installers are not.

**Unified** is the contract, not the content:

- the same flags, so `--dry-run`, `--uninstall`, `--status` and `--payload`
  mean the same thing everywhere, whichever package you are standing in
- the same reports: a `check.sh` whose last line is `N error(s), M warning(s)`,
  and an installer that ends by saying what it kept and what it removed
- the same payload model: one declaration per package, from which install,
  uninstall, `--status` and `--payload` are all derived
- the same README shape — **what it is · install · flags · what it places ·
  dependencies · uninstall · tests**, in that order, as the first seven
  sections. Everything a package wants to say beyond that follows after, in its
  own voice and under its own headings.

Those are all enforced rather than asked for. `lib/tests/test_installer_flags.sh`
asks every installer every flag, `lib/tests/test_check_contract.sh` holds every
check script to one contract, `lib/tests/test_readme_shape.sh` reads the seven
sections and compares the Flags section against `install.sh --help` and the
Tests section against `package.meta`, and
`lib/tests/test_no_cross_package.sh` fails if one package's payload or code
names another package's directory — see
[How installing works](#how-installing-works) for the one overlap that is
declared rather than forbidden, and why.

## How installing works

Every package has its own `install.sh` and stays independently usable:

```sh
cd home/ahrymx.waybar && ./install.sh --dry-run
```

`bootstrap` adds ordering, dependency reporting, the checklist, and one place
to say "all of it". It is not a prerequisite for anything.

**The scope decides most of it.** `home/` packages place files under the user's
own directories and are reversible; `tools/` packages have no installer of
their own — `lib/install-tool.sh` copies `payload/` to `~/Programs/<subject>`
for all of them; `system/` packages write outside the home directory, ask for
`sudo` per command, and are not offered an `--uninstall`. See
[Scopes](#scopes).

**Link or copy.** `ahrymx.yazi`, `ahrymx.kitty-plugins`, `ahrymx.usb-notify` and
`ahrymx.wf-record-yad` default to symlinking out of the checkout, so editing a
file here takes effect immediately. `ahrymx.waybar` and the `tools/` package
default to copying — a tool in `~/Programs` should keep working when the
checkout moves. Where there is a choice, the default is overridable per run with
`--copy` or `--link`, spelled the same way everywhere.

Two packages have no choice to offer. `ahrymx.settuings` and `ahrymx.devpods`
build a virtualenv and generate their launcher from a heredoc, so there is
nothing to copy and nothing to symlink. Both **refuse** `--copy` and `--link`
non-zero, naming both flags, rather than accepting one and quietly doing the
other thing — which is the only form of this the conformance tests can tell
apart from a flag that works.

**Nothing is overwritten.** Anything already at a destination is moved to
`<name>.bak.<timestamp>` first. Re-running is a no-op: a destination whose
content already matches its source is left alone rather than backed up again,
so `.bak` files do not accumulate. (They used to, unboundedly — six more per
run in waybar's default mode.) For a directory that is the whole tree compared
against its source, which `tools/` was the first thing to need: both other
`dir` destinations default to `--link`, so the first copy-mode directory
payload in the repo was also the first to find that the equality test only
spoke for files.

**Everything is reversible, outside `system/`.** `--uninstall` on any
installer, or `./bootstrap --uninstall <pkg>`, removes what that package put in
place and reports anything it finds that it did not create:

```
Uninstall finished: 14 removed, 0 kept.
```

"Kept" means a file at one of our destinations that is not ours — you wrote
it, or edited the copy we placed. Those are named and left alone. The one
contract every installer here holds to is that **it does not delete anything
it did not create.** `system/` is the exception and says so in its own
`README.md`: apt transactions and `/etc` edits do not have an inverse that is
safe to offer as a flag, so no system package declares `uninstall-args` and
`bootstrap --uninstall` skips it rather than pretending.

**You can ask what is in place.** `--status` on any installer, or
`./bootstrap --status`, names every destination the package owns and whether
it is `installed`, `absent`, or there but `modified`:

```
ahrymx.wf-record-yad: partially installed
    installed file   ~/.local/bin/wf-record-yad
    absent    file   ~/.local/share/applications/wf-record-yad.desktop
```

It writes nothing, needs no `--dry-run`, and exits 0 when everything is in
place, 1 when none of it is, and 2 for anything in between — so it can gate a
re-run in a script. `--payload` is the same list of destinations with the
source each one comes from in place of its state — what the package *would*
place, answerable on a machine where none of it is. `bootstrap --list` carries
the one-word version of the same answer per package, and so does each row of
the checklist.

Both modes are derived from one declaration per installer, the same one its
install and uninstall walk. That is what stops `--status` claiming something
`--uninstall` then refuses to remove.

**Nothing a `tools/` package places is put on `$PATH`.** It is copied to
`~/Programs/<subject>` and invoked from there:
`~/Programs/nftables-generator/index.html`. A tool you run by hand needs no
symlink and no managed rc block, and a path you type is a smaller thing to be
wrong about than an rc file somebody else also edits.

`devpods` is the worked example of why that is a scope rule and not a repo
rule. It lived here, was copied to `~/Programs/devpods`, and had its
`~/.local/bin` symlink and managed `~/.bashrc` block deleted by the move. It
has since become a Textual TUI, moved to `home/`, and writes a generated
launcher to `~/.local/bin/devpods` again — because a `home/` package is
installed rather than copied, and an application you launch from a desktop
entry has to be on `$PATH`. It still writes nothing to your shell
configuration: a generated file carrying a marker is reclaimable, and a block
inside a file somebody else also edits is the thing that was not.

**No package touches another package's files.** `ahrymx.waybar` needs
`ahrymx.settuings` and `ahrymx.wf-record-yad` at runtime, so `package.meta`
says `needs:` and `bootstrap` installs them first — it does not install them
*for* them, which it used to, putting a copy over the symlink
`ahrymx.wf-record-yad`'s own installer had just made.

There is one deliberate overlap, and it is one file. `ahrymx.waybar`'s config is
generated: the package ships `config.base.jsonc` and replaces it on every
update, `ahrymx.settuings` writes only your answers to
`~/.config/waybar/settuings.jsonc` and never touches anything else in that
directory, and `waybar-config` merges the two into the `config.jsonc` the bar
reads. The merge may only *subtract* a module, which is what lets a module
`ahrymx.settuings` has never heard of survive a Save — and what lets an update
land without discarding a single answer.

So the shared path is the answers file, and three things about it are
cross-package: `ahrymx.settuings` declares it, so uninstall takes back what the
running program wrote; `ahrymx.waybar` declares no row for it, so an update
cannot overwrite it; and both sides compute the same path from the same XDG
rules in two different languages. `lib/tests/test_waybar_asset_paths.sh` holds
all three, end to end with no stubs — it installs `ahrymx.waybar` into a
scratch `HOME`, saves through `ahrymx.settuings`' real service, and reads the
generated config back to check that the drawer `ahrymx.settuings` knows nothing
about is still on the bar.

One file is edited rather than placed — `kitty.conf`, for
`ahrymx.kitty-plugins`' key mapping. It gets a delimited block:

```
# >>> kitty-plugins (managed by linux_configs_n_scripts) >>>
map ctrl+shift+k kitten kittens/keybindings/keybindings.py
# <<< kitty-plugins (managed by linux_configs_n_scripts) <<<
```

so uninstall removes exactly those lines and nothing you wrote. Known
cosmetic wart: if our block was all a file ever held, uninstall leaves it as a
zero-byte file next to its `.bak`. Removing a file we might not have created
would need a record of having created it.

**System dependencies are reported, not installed.** `bootstrap` prints what
is missing and the exact `apt-get` line; `--install-deps` opts in to running
it. A tool that installs system packages as a side effect of being run is hard
to trust and impossible to dry-run, so the privileged step is explicit. The
same reasoning is why `system/` is not in `--all`: it has to be asked for by
name, with `--with-system`, or ticked in the checklist.

**Root is asked for once, or refused.** If anything selected is a system
package, `bootstrap` names them and runs `sudo -v` up front, so no installer
stops halfway through its own output to ask — never under `--dry-run`, because
a dry run that prompts for a password is not a dry run. The opposite mistake is
refused outright: running `bootstrap` *as* root with a `home/` or `tools/`
package selected exits 2 without writing anything, because every installer
would succeed and leave root-owned files in a `~/.config` the user then cannot
rewrite, and nothing later would report it.

## `./check`

One command for every verification in the repo — shellcheck, ruff, the shared
library's own tests, the conformance tests that hold every package to one
contract, and each package's `check.sh` and test suite:

```
$ ./check
Lint:
  shellcheck (46 files)        ok      12s
  ruff                         ok      0s  All checks passed!
Library:
  lib/meta                     ok      4s  61 passed, 0 failed
  lib/pkgmgr                   ok      0s  46 passed, 0 failed
  lib/payload                  ok      2s  178 passed, 0 failed
  lib/install-tool             ok      1s  49 passed, 0 failed
  bootstrap/status             ok      3s  41 passed, 0 failed
  bootstrap/menu               ok      27s  61 passed, 0 failed
  conformance/flags            ok      9s  273 passed, 0 failed
  conformance/isolation        ok      3s  27 passed, 0 failed
  conformance/conflicts        ok      1s  15 passed, 0 failed
  conformance/waybar assets    ok      2s  34 passed, 0 failed, 0 skipped
  conformance/check.sh         ok      11s  181 passed, 0 failed
  conformance/readmes          ok      2s  203 passed, 0 failed
  installer traces             ok      14s  installer traces: all 8 match
Packages:
  ahrymx.devpods check         ok      0s  0 error(s), 2 warning(s)
  ahrymx.devpods test          ok      132s  550 passed in 130.59s (0:02:10)
  ahrymx.kitty-plugins check   ok      0s  0 error(s), 0 warning(s)
  ahrymx.kitty-plugins test    ok      0s  42 passed in 0.06s
  ahrymx.settuings check       ok      1s  0 error(s), 0 warning(s)
  ahrymx.settuings test        ok      70s  313 passed in 69.51s (0:01:09)
  ahrymx.usb-notify check      ok      0s  0 error(s), 1 warning(s)
  ahrymx.usb-notify test       ok      1s  24 passed in 0.01s
  ahrymx.waybar check          ok      0s  0 error(s), 0 warning(s)
  ahrymx.waybar test           ok      1s  79 passed in 1.58s
  ahrymx.wf-record-yad check   ok      0s  0 error(s), 2 warning(s)
  ahrymx.wf-record-yad test    ok      22s  Test Results: 51 passed, 0 failed
  ahrymx.yazi check            ok      0s  0 error(s), 1 warning(s)
  ahrymx.nftables-generator check ok      0s  0 error(s), 1 warning(s)

29 passed, 0 skipped. All checks green.
```

A step's output is shown only when it fails. `./check <pkg>...` narrows it and
takes short names (`./check waybar`), `-v` streams everything, and `--strict`
makes a missing linter a failure instead of a skip (CI uses that). The
`Packages:` steps come out in scope order, so the list reads the way
`bootstrap` would install it.

**`installer traces`** is the one worth knowing about. `lib/tests/` records a
golden transcript per installer — the dry run, a real install into a scratch
`HOME`, a re-install, an install over a pre-existing real file and a foreign
symlink, and the uninstall of each — then byte-compares. It is what makes
changing an installer a checkable operation instead of a hope. Re-record
deliberately with `lib/tests/test_installers.sh --update`, and read the diff:
every line of it is a behaviour change. There is one trace per package, the
`tools/` one included: `tools/` packages share a single installer, but each
drives it with its own `package.meta` and its own payload, so a trace of one
says nothing about the next. `system/` has none, because a trace of it would
need root.

**The `conformance/` steps** are the ones that keep eight packages feeling like
one repo. They ask every installer every shared flag, hold every `check.sh` to
one reporting contract, read the seven sections of every README, assert no
package's payload or code reaches into another package's directory, and prove
no two packages would write to the same destination — each derived from
`package.meta` and the payload declarations, so a new package is covered the
moment it is added rather than when somebody remembers to extend a list.

That last property is also the one that fails quietly, and it did here.
`test_waybar_asset_paths.sh` guarded itself with `meta_exists settuings`, which
was true while packages lived in one flat directory named after their subject
and became false the day the scopes and the subdomain landed — so the whole
file skipped itself and `./check` reported it as a green step with no counts
beside it. Four real failures were waiting behind it. A skip is the one verdict
a test file cannot report on itself, so the guards that used to skip now fail,
and `conf_run` refuses a name that does not resolve instead of `cd`-ing into an
empty string.

## `./diagnose`

```sh
./diagnose settuings     # or flatpaks, devpods, rsynctui
```

For when one of the Textual apps opens and closes at once, or flashes a Python
error, on a machine you cannot easily copy output off. Run it in a terminal
there; it writes one file, `<app>-diagnose-<host>-<time>.txt` at the repo root
(`--out FILE` to choose), changes nothing, and needs no key pressed. Bring the
file back instead of typing commands across.

1. **Where it ran:** distro, terminal, session, locale, kitty and Python.
2. **The copy of the repo:** `git status` if there is a `.git`, and any empty,
   NUL-filled or unparseable file in `lib/` or the app's source — what a copy
   off a USB stick pulled too early looks like.
3. **The install:** the launcher, whether the venv imports the app (with the
   error if not), empty or NUL-filled files in the venv, the installed copy
   against the source, and the crash log.
4. **Timed runs:** the app, settuings' `--demo`, and a minimal Textual app, each
   under a probe around Textual's `App.run` and `App.exit`. Every run ends in a
   verdict — stayed up, ended by itself (with the stack of whatever asked it
   to), crashed on an exception (with the traceback), or `main()` returned
   before the app started. A run still up after four seconds counts as working.

It does not import the app to describe the app, since that code is the suspect.

## Adding a package

**Pick the scope first**, because it decides most of what follows: `system/` if
it writes outside the user's home, `tools/` if it is a thing you copy and
invoke by hand, `home/` otherwise. Then name it `ahrymx.<subject>` — see
[Naming](#naming).

A `tools/` package is the short version: a `package.meta`, a `payload/`
directory holding what should land in `~/Programs/<subject>/`, and a four-line
`install.sh` that sources `lib/install-tool.sh`. Copy
`tools/ahrymx.nftables-generator/install.sh`; it has nothing in it to change.
No payload declaration, no golden trace, and `--dry-run`, `--status`,
`--payload`, `--uninstall` and the backup rules all arrive already written.

For `home/` and `system/`:

1. `<scope>/ahrymx.<subject>/` with an `install.sh`. Source the shared library
   so you get `--dry-run`, `--copy/--link`, `--uninstall`, backups and the
   ownership rules for free:

   ```sh
   REPO_ROOT="$SCRIPT_DIR"
   while [ "$REPO_ROOT" != / ] && [ ! -f "$REPO_ROOT/lib/common.sh" ]; do
       REPO_ROOT="$(dirname -- "$REPO_ROOT")"
   done
   . "$REPO_ROOT/lib/common.sh"
   ```

   The walk-up is so the package can move between scopes without the path
   breaking, and so the installer still works when run directly.

2. `<scope>/ahrymx.<subject>/package.meta`:

   ```
   name: ahrymx.<subject>       # must equal the directory name
   area: desktop                # menu grouping only: no behaviour
   summary: one line
   surface: any | wayland
   needs: ahrymx.other ...      # install-order edges, within the phase
   deps: logical-package ...    # system packages, logical names only
   deps-optional: ...
   install: install.sh
   uninstall-args: --uninstall  # leave out in system/: it is irreversible
   check: check.sh
   test: python3 -m pytest -q tests
   opt-in: yes                  # optional; see below
   ```

   There is no `scope:` key — that comes from the directory, see
   [Scopes](#scopes). `area:` is free text with nothing attached to it; a wrong
   one costs you a misfiled menu row and nothing else, which is why it is a
   field rather than a registry. Missing, it groups under `misc`.

   `opt-in: yes` keeps a package out of `--all` and `--scope`, and starts it
   unticked in the menu; it is installed when named, or when something
   selected `needs` it. It is for a package whose file the user edits after
   installing it — `ahrymx.sway` and its `~/.config/sway/config` — where a
   routine `--all` would otherwise put the shipped copy back every time.
   `--uninstall --all` still reaches it, because removal only takes files that
   are byte-for-byte ours. Missing, it is `no`.

   It is data, not shell: `bootstrap --list` must be able to read every
   package's metadata without executing nine files. `#` and blank lines are
   ignored, the first `:` splits key from value, and an unknown key is a
   warning.

3. `check.sh`, sourcing `lib/check.sh` the same way. Report with
   `ok`/`warn`/`bad`, end with `chk_summary`, and do not `set -e` — every check
   runs, and the summary is the verdict. Check the things nothing else will: two
   files that have to agree with each other, a path one file names and another
   has to provide. Split verdicts by consequence, not by neatness —
   `ahrymx.nftables-generator` fails on a remote `<script>` and only warns on a
   remote stylesheet, because one breaks the tool offline and the other just
   renders plainer.

4. `README.md` in the house shape — **what it is · install · flags · what it
   places · dependencies · uninstall · tests**, in that order, as the first
   seven `##` sections, then whatever else the package wants to say.
   `lib/tests/test_readme_shape.sh` checks the order, and also that the Flags
   section names every flag `install.sh --help` names and the Tests section
   gives `package.meta`'s test command verbatim.

5. Record its golden trace: add a profile to `lib/tests/installer-trace.sh`
   and run `lib/tests/test_installers.sh --update`. Not for `tools/` — one
   trace covers the shared installer — and not for `system/`, which cannot be
   traced without root.

6. `./check` picks it up from `package.meta`. Nothing else to register, in any
   scope.

## Adding a distribution

One file. `lib/pkgmgr.sh` maps `ID` and `ID_LIKE` from `/etc/os-release` to a
backend name, and only `apt` is implemented — `pacman` and `dnf` are
registered and fail with a clear message listing the logical package names to
install by hand. To implement one:

- add the distro's id to the mapping in `pkg_detect`
- give `pkg_install_cmd` and `pkg_is_installed` a branch for the backend
- translate logical names to that distro's names in `pkg_distro_name`, which
  is currently the identity function

Logical names live centrally, not in each `package.meta`, which is the whole
point of the seam: a new distribution touches one file.

`/etc/os-release` is parsed, never sourced. Sourcing it executes it, and it
leaks `ID` between reads, so an unrecognised distribution silently inherits
the previous one's backend.

## Layout

```
bootstrap              pick from a checklist, or install everything in order
check                  run every verification
diagnose               one-file report on why a Textual app will not stay open
lib/common.sh          installer library: modes, backups, ownership, uninstall
lib/meta.sh            package.meta parser, the scope resolver, the sort
lib/pkgmgr.sh          os-release detection and the apt backend
lib/menu.sh            the checklist bootstrap draws when given nothing to do
lib/install-tool.sh    the one installer every tools/ package shares
lib/tests/             the library's tests and the golden installer traces
system/<pkg>/          needs root. /etc, units, apt. Opt in by name.
home/<pkg>/            the user's own files. install.sh + package.meta + the package
tools/<pkg>/           payload/ copied to ~/Programs/<subject>, invoked by hand
```

There is no `packages/` and no `scripts/`. The first was three different
things at once — a contract boundary, the `--all` selection set, and the
discovery surface — so a system installer could not go in it without joining
`--all` and inheriting a reversibility contract it cannot hold. The second was
"odds and ends that are not packages", which is an admission that the taxonomy
had no slot for its one file; `tools/` is that slot, named for a rule instead
of for a leftover.

## Licence

MIT, except the eleven plugins under `home/ahrymx.yazi/yazi-plugins/`,
which carry their own so each stays independently publishable.
