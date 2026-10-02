# linux_configs_n_scripts

The userspace layer I install on a personal machine straight after the OS:
file manager config, terminal keybindings, a status bar, a screen recorder, a
settings TUI, and per-project dev containers.

Target is **Debian 13 (trixie) with sway**. It detects other distributions and
tells you what to install by hand rather than guessing — see
[Adding a distribution](#adding-a-distribution).

```sh
git clone <this repo> && cd linux_configs_n_scripts
./bootstrap --list              # what is here and what it needs
./bootstrap --dry-run --all     # the whole plan, writing nothing
./bootstrap --all               # do it
./bootstrap --status            # what is on this machine already
```

`bootstrap` itself needs nothing installed first: it is pure shell and does
not use `make` or `python3` — measured, it runs `--dry-run --all` to
completion and exits 0 on a `PATH` with no `python3` at all. The *packages*
have system dependencies, which it reports (see
[How installing works](#how-installing-works)).

## What is in it

| Package | What it does | Needs | System packages | Surface |
| --- | --- | --- | --- | --- |
| `ahrymx.yazi` | Yazi file manager config, keymap, theme and eleven plugins | — | `yazi`; optional `wl-clipboard` | any |
| `devpods` | Podman-backed per-project development containers | — | `podman`, `fzf` | any |
| `kitty-plugins` | Kitty keybindings browser, as a kitten bound to a hotkey | — | `kitty`, `python3` | any |
| `settuings` | Terminal UI for system, audio, network and window manager settings | — | `python3`, `python3-venv`; optional `pulseaudio-utils`, `wireplumber`, `bluez`, `network-manager`, `libglib2.0-bin` | any |
| `waybar` | Floating pill status bar for sway, wired to settuings | `settuings`, `wf-record-yad` | `waybar`, `fonts-font-awesome`; optional `lm-sensors`, `jq` | wayland |
| `wf-record-yad` | Screen recording front end for wf-recorder, with a yad dialog | — | `wf-recorder`, `yad`; optional `slurp`, `jq`, `pulseaudio-utils`, `wl-clipboard`, `libnotify-bin` | wayland |

Each row is read from that package's `package.meta`, which is also what
`bootstrap` reads — there is no second list.

**`yazi` is not packaged in Debian 13.** `bootstrap --list` says so and points
at the releases page and the `cargo install` line instead of trying.

**Surface does not gate installation.** You install waybar from a TTY minutes
after the OS finished, long before sway has ever run; if `surface: wayland`
blocked that, `./bootstrap --all` on a fresh box would skip a third of the
repo. It gates `--check` only, which cannot verify a bar with no compositor.

## How installing works

Every package has its own `install.sh` and stays independently usable:

```sh
cd packages/waybar && ./install.sh --dry-run
```

`bootstrap` adds ordering, dependency reporting, and one place to say "all of
it". It is not a prerequisite for anything.

**Link or copy.** `ahrymx.yazi`, `kitty-plugins`, `settuings` and
`wf-record-yad` default to symlinking out of the checkout, so editing a file
here takes effect immediately. `devpods` and `waybar` default to copying.
Either default can be overridden per run (`--copy`, `--link`, and `devpods`
spells it `--symlink`).

**Nothing is overwritten.** Anything already at a destination is moved to
`<name>.bak.<timestamp>` first. Re-running is a no-op: a destination whose
content already matches its source is left alone rather than backed up again,
so `.bak` files do not accumulate. (They used to, unboundedly — six more per
run in waybar's default mode.)

**Everything is reversible.** `--uninstall` on any installer, or
`./bootstrap --uninstall <pkg>`, removes what that package put in place and
reports anything it finds that it did not create:

```
Uninstall finished: 14 removed, 0 kept.
```

"Kept" means a file at one of our destinations that is not ours — you wrote
it, or edited the copy we placed. Those are named and left alone. The one
contract every installer here holds to is that **it does not delete anything
it did not create.**

**You can ask what is in place.** `--status` on any installer, or
`./bootstrap --status`, names every destination the package owns and whether
it is `installed`, `absent`, or there but `modified`:

```
wf-record-yad: partially installed
    installed file   ~/.local/bin/wf-record-yad
    absent    file   ~/.local/share/applications/wf-record-yad.desktop
```

It writes nothing, needs no `--dry-run`, and exits 0 when everything is in
place, 1 when none of it is, and 2 for anything in between — so it can gate a
re-run in a script. `--payload` is the same list of destinations with the
source each one comes from in place of its state — what the package *would*
place, answerable on a machine where none of it is. `bootstrap --list` carries
the one-word version of the same answer per package.

Both modes are derived from one declaration per installer, the same one its
install and uninstall walk. That is what stops `--status` claiming something
`--uninstall` then refuses to remove.

**No package touches another package's files.** `waybar` needs `settuings` and
`wf-record-yad` at runtime, so `package.meta` says `needs:` and `bootstrap`
installs them first — it does not install them *for* them, which it used to,
putting a copy over the symlink `wf-record-yad`'s own installer had just made.

There is one deliberate overlap. `settuings` is a settings TUI you may have
without this checkout, and when you save a Waybar config through it, it seeds
`style.css` and `scripts/cpu-sensors.py` next to the config it writes — each
behind an "only if absent" guard, so it fills in only what `waybar`'s installer
has not already placed. That is a running program and an installer sharing a
directory, not two installers fighting over it, and both sides are held to the
same paths by `lib/tests/test_waybar_asset_paths.sh`, which runs the plugin's
save into a scratch directory and compares what appears against what `waybar
--payload` declares. A rename on either side fails that test; before it existed,
a half-done rename left a file nothing would ever remove.

Two files are edited rather than placed — `~/.bashrc` (devpods' PATH line) and
`kitty.conf` (kitty-plugins' key mapping). Both get a delimited block:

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
to trust and impossible to dry-run, so the privileged step is explicit.

## `./check`

One command for every verification in the repo — shellcheck, ruff, the shared
library's own tests, and each package's `check.sh` and test suite:

```
$ ./check
Lint:
  shellcheck (25 files)        ok      4s
  ruff                         ok      0s  All checks passed!
Library:
  lib/meta                     ok      0s  40 passed, 0 failed
  lib/pkgmgr                   ok      0s  46 passed, 0 failed
  installer traces             ok      1s  installer traces: all 6 match
Packages:
  ahrymx.yazi check            ok      0s  0 error(s), 1 warning(s)
  devpods test                 ok      0s  All tests passed successfully!
  kitty-plugins check          ok      1s
  kitty-plugins test           ok      0s  42 passed in 0.10s
  settuings test               ok      67s  123 passed in 65.58s
  waybar check                 ok      0s  Validation complete: 0 error(s)
  waybar test                  ok      0s  6 passed in 0.05s
  wf-record-yad test           ok      20s  Test Results: 51 passed, 0 failed

13 passed, 0 skipped. All checks green.
```

A step's output is shown only when it fails. `./check <pkg>...` narrows it,
`-v` streams everything, and `--strict` makes a missing linter a failure
instead of a skip (CI uses that).

**`installer traces`** is the one worth knowing about. `lib/tests/` records a
golden transcript per installer — the dry run, a real install into a scratch
`HOME`, a re-install, an install over a pre-existing real file and a foreign
symlink, and the uninstall of each — then byte-compares. It is what makes
changing an installer a checkable operation instead of a hope. Re-record
deliberately with `lib/tests/test_installers.sh --update`, and read the diff:
every line of it is a behaviour change.

## Adding a package

1. `packages/<name>/` with an `install.sh`. Source the shared library so you
   get `--dry-run`, `--copy/--link`, `--uninstall`, backups and the ownership
   rules for free:

   ```sh
   REPO_ROOT="$SCRIPT_DIR"
   while [ "$REPO_ROOT" != / ] && [ ! -f "$REPO_ROOT/lib/common.sh" ]; do
       REPO_ROOT="$(dirname -- "$REPO_ROOT")"
   done
   . "$REPO_ROOT/lib/common.sh"
   ```

   The walk-up is so the package can move without the path breaking, and so
   the installer still works when run directly.

2. `packages/<name>/package.meta`:

   ```
   name: <name>                 # must equal the directory name
   summary: one line
   surface: any | wayland
   needs: other-package ...     # install-order edges
   deps: logical-package ...    # system packages, logical names only
   deps-optional: ...
   install: install.sh
   uninstall-args: --uninstall
   check: check.sh
   test: python3 -m pytest -q tests
   ```

   It is data, not shell: `bootstrap --list` must be able to read every
   package's metadata without executing six files. `#` and blank lines are
   ignored, the first `:` splits key from value, and an unknown key is a
   warning.

3. Record its golden trace: add a profile to `lib/tests/installer-trace.sh`
   and run `lib/tests/test_installers.sh --update`.

4. `./check` picks it up from `package.meta`. Nothing else to register.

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
bootstrap              install everything, in dependency order
check                  run every verification
lib/common.sh          installer library: modes, backups, ownership, uninstall
lib/meta.sh            package.meta parser and the dependency sort
lib/pkgmgr.sh          os-release detection and the apt backend
lib/tests/             the library's tests and the golden installer traces
packages/<pkg>/        install.sh + package.meta + the package itself
scripts/               odds and ends that are not packages
```

## Licence

MIT, except the eleven plugins under `packages/ahrymx.yazi/yazi-plugins/`,
which carry their own so each stays independently publishable.
