# ahrymx.sway

## What it is

This repo's sway config, so that a fresh machine comes up with the rest of the repo
already wired in: waybar instead of swaybar, settuings' settings included last so they
win, kitty on `$mod+Return`, fuzzel on `$mod+d`, and the volume, brightness and media
keys bound once each, working on the lock screen too.

It is the one **opt-in** package. `./bootstrap --all` and `--scope home` pass it over and
the menu shows it unticked, because the file it places is one you are expected to edit
afterwards: re-running `--all` on an upgrade must not put the shipped copy back over your
changes. You ask for it by name.

## Install

From the repo root:

```bash
./bootstrap sway
```

or from this package directory:

```bash
./install.sh
```

Copies `config` to `~/.config/sway/config`. Whatever was there is moved to
`config.bak.<date>-<time>` first (for example `config.bak.20261216-143005`), so nothing is
lost. Installing again with the shipped file already in place backs nothing up. Reload sway
with `$mod+Shift+c` to pick it up.

## Flags

`install.sh`:

```
./install.sh              install (copy) the config into ~/.config/sway
./install.sh --link       symlink it instead of copying
./install.sh --copy       copy it (the default; here for symmetry)
./install.sh --dry-run    preview actions without modifying anything
./install.sh --uninstall  remove it and restore the newest backup
./install.sh --target DIR install into a custom directory
./install.sh --status     report whether each destination is installed
./install.sh --payload    list what this package would place
./install.sh -h|--help    this
```

`--link` sends your edits into the checkout instead of your own copy; copy is the default
for that reason.

## What it places

```
~/.config/sway/config    the config
```

`./install.sh --payload` prints the list for the paths you are actually using. Not placed and
never removed: `~/.config/sway/settuings/`, which settuings writes, and the `config.bak.*`
backups, which are yours. Once you edit the config, `--status` reports it as `modified`.

## Dependencies

| Package | Purpose | Required |
| :--- | :--- | :--- |
| `sway` | the compositor this configures | **Yes** |
| `waybar` | the bar it starts (configured by `ahrymx.waybar`) | Recommended |
| `kitty` | terminal on `$mod+Return` | Optional |
| `fuzzel` | launcher on `$mod+d` | Optional |
| `pulseaudio-utils` | `pactl`, for the volume keys | Optional |
| `brightnessctl` | brightness keys | Optional |
| `playerctl` | media keys | Optional |
| `grim` | the Print key | Optional |

```bash
sudo apt install sway waybar kitty fuzzel pulseaudio-utils brightnessctl playerctl grim
```

## Uninstall

```bash
./install.sh --uninstall
```

Removes the config only if it is still byte-for-byte the shipped one, then moves the newest
`config.bak.*` back into its place, so sway returns to what you had before. An edited config
is kept, and then no backup is restored.

## Tests

```bash
./check.sh    # verify the shipped config
```

Checks that there is no `bar { }` block, that waybar is started, that the settuings include
is the last include, that no key is bound twice and that every `$variable` is set. With sway
installed it also runs `sway --validate` on the file.
