# ahrymx-defaults.yazi

A [Yazi](https://github.com/sxyazi/yazi) plugin for choosing which installed application
opens a file type — pick from a menu instead of hand-writing `mimeapps.list` or opener
rules.

```
[s] Set default for image/png (now: imv) ── app list ── set
[a] Choose from every installed app ─────── app list ── set
[y] Export a Yazi opener block
```

It goes through the same XDG database Yazi already uses: `xdg-mime default` writes your
choice into `mimeapps.list`, `xdg-open` honours it, and `xdg-open` is what Yazi's default
opener runs. **The change lands without editing `yazi.toml` at all** — and it applies
everywhere else on the system too, which is usually what you want.

## Requirements

- Linux, or anything else following the freedesktop spec
- `xdg-utils` — `xdg-mime` does the querying and setting

`xdg-mime` can query and set but cannot enumerate, so the app list itself comes from
`mimeinfo.cache` in your XDG data directories, falling back to reading the `MimeType=`
line of every installed `.desktop` when no cache has been generated.

## Installation

```sh
# Linux
git clone https://github.com/ahrymx/ahrymx-defaults.yazi ~/.config/yazi/plugins/ahrymx-defaults.yazi
```

## Configuration

```toml
[[mgr.prepend_keymap]]
on   = ["<C-e>", "d"]
run  = "plugin ahrymx-defaults"
desc = "Default apps"
```

Each action also takes an argument, if one deserves its own key:

```toml
run = "plugin ahrymx-defaults -- set"     # hovered file's type, registered apps
run = "plugin ahrymx-defaults -- all"     # ... from every installed app
run = "plugin ahrymx-defaults -- export"  # write the Yazi opener block
```

## How it behaves

- **The menu names the type it is about to change and what opens it now** — `Set default
  for image/png (now: imv)`. Setting the wrong type is the only real failure mode here, so
  it's on screen before you commit.
- **Apps are listed with their `Exec` line**, current default first and marked. Entries
  flagged `NoDisplay` or `Hidden` are left out — they aren't meant to be user-facing.
- **The result is verified by re-reading the database**, not by trusting an exit status.
  If `xdg-mime` didn't take, you get an error rather than a false confirmation.
- **`[a]` exists for when the registered list is wrong or empty** — plenty of applications
  don't declare a `MimeType` they handle perfectly well.

## How it runs things

Yazi runs a plugin as a task that lives until its entry returns, so a child process that
never exits shows up as a menu that never closes and an "unfinished tasks, quit anyway?"
prompt on the way out. Every command here is therefore run as:

```sh
timeout 5 <cmd> >$tmpfile 2>/dev/null </dev/null
```

`</dev/null` because Yazi holds the terminal in raw mode — a child that reads stdin blocks
forever and eats the keystrokes meant for the menu. `2>/dev/null` because inherited stderr
scribbles over the TUI. `timeout` because anything can wedge, and five seconds is cheaper
than quitting Yazi to clear it.

Output goes to a file rather than through a pipe, and that one is the subtle one: reading a
pipe waits for end-of-file, which is not the same as waiting for the command. Any helper
`xdg-mime` leaves behind it — a dbus launcher, a portal — inherits the write end and holds
it open long after `timeout` has killed everything `timeout` can see. The read then never
returns, which is exactly a task that outlives its menu. A file has no writer to wait on.

The app list is read through Yazi's own `fs.read_dir` and indexed once per invocation, so
enumerating a few hundred applications costs one pass over each directory instead of a
dozen probes per app. Nothing times *that* out — it isn't a process — so it has to be cheap
rather than merely bounded.

## Exporting a Yazi opener block

`xdg-open` can't express everything Yazi can: a terminal editor needs `block = true` so it
takes over the terminal, and a GUI app wants `orphan = true` so it outlives Yazi. `[y]`
reads back every default you've set and writes them as `openers.generated.toml` in your
Yazi config directory:

```toml
[opener]
text_plain = [
  { run = 'nvim "$@"', desc = "Neovim", block = true },
]

[open]
prepend_rules = [
  { mime = "text/plain", use = [ "text_plain" ] },
]
```

Paste what you want into `yazi.toml`. `Terminal=true` in the `.desktop` becomes `block`,
everything else becomes `orphan`, and the `.desktop` field codes (`%f`, `%U`, …) become
Yazi's `"$0"` and `"$@"`.

The file is regenerated whole on each export, so it's always a single valid document —
don't edit it in place.

## License

This plugin is MIT-licensed. For more information check the [LICENSE](LICENSE) file.
