# ahrymx.yazi

## What it is

My [Yazi](https://github.com/sxyazi/yazi) setup: config, keymap, and the plugins it depends
on, in one package.

The shape of it is one idea — **direct keys for what the fingers know, menus for the long
tail.** Around a dozen bindings do the work; everything else lives behind `'`, which opens
a list of groups, each group a menu of actions.

## Install

From this package directory:

```sh
./install.sh
```

Symlinks `init.lua`, `keymap.toml`, `yazi.toml` and every plugin into your Yazi config
directory (`$YAZI_CONFIG_HOME`, else `$XDG_CONFIG_HOME/yazi`, else `~/.config/yazi`), so
edits in the repo take effect without reinstalling. Anything already there is moved aside
to `<name>.bak.<timestamp>` — nothing is overwritten.

`install.sh` needs `lib/common.sh` from the repo root, so run it where it sits; it does not
work as a directory copied out of the checkout.

## Flags

```
./install.sh              symlink everything into your Yazi config dir
./install.sh --copy       copy instead, for machines you don't develop on
./install.sh --dry-run    print what would happen, touch nothing
./install.sh --uninstall  remove the links this script made
./install.sh --target DIR install somewhere other than the default
./install.sh --status     report whether each destination is installed
./install.sh --payload    list what this package would place
./install.sh -h|--help    this
```

## What it places

```
<config>/init.lua
<config>/keymap.toml
<config>/yazi.toml
<config>/plugins/ahrymx-*.yazi      one directory per plugin, eleven of them
```

`./install.sh --payload` prints the list with the paths you are actually using. It is the
same declaration that install, uninstall and `--status` all read, so it cannot drift from
what the script does.

`actions.toml` and `bookmarks.toml` are deliberately **not** in that list — see Notes.

## Dependencies

- Yazi 26.x
- [wl-clipboard](https://github.com/bugaevc/wl-clipboard) for `<C-y>`
- a Lua compiler on `$PATH` (`lua`, `luac`, or Python's `lupa`) — not needed to run, but
  `./check.sh` cannot check syntax without one, and the reason is in Tests

## Uninstall

```sh
./install.sh --uninstall
```

Only removes symlinks pointing back into this repo; a copied install whose bytes still
match is reclaimed too, but a file you wrote yourself is reported and left alone.

## Tests

```sh
./check.sh
```

There are no unit tests here — a Yazi config is checked by being parsed, which is what this
does, and it is worth running after editing any of it. It compiles every Lua file, resolves
every `plugin` name and `require()` against what's actually in `yazi-plugins/`, catches a
`setup()` call on a plugin that doesn't define one, finds duplicate bindings, and parses
the TOML — the failures Yazi otherwise reports as a dialog at startup or as a key that
silently does nothing.

The Lua compile needs a compiler on `$PATH` (`lua`, `luac`, or Python's `lupa`), and it is
worth installing one. Yazi embeds its own Lua and compiles an on-demand plugin only when
that plugin is first invoked, so a syntax error in one surfaces as a task that never
finishes and an "unfinished tasks, quit anyway?" prompt — no file, no line, no error.
`init.lua` requires every plugin for the same reason: a load failure then arrives as a
startup dialog that names it.

---

## Layout

```
yazi.toml       Yazi itself — linemode, openers, sorting
init.lua        plugin configuration — no keys
keymap.toml     every binding
install.sh
check.sh        verify the repo before Yazi has to
yazi-plugins/   one directory per plugin, installed into <config>/plugins/
```

## Keys

| Key | Does |
| --- | --- |
| `'` | Groups — View, Files, Go, Bookmarks, Defaults, Tabs, Projects, Actions |
| `b` | Bookmarks — bookmark here, unbookmark, go |
| `\` | Move the preview under the file list |
| `<C-c>` / `<C-x>` / `<C-v>` | Copy / cut / paste file(s) |
| `r` | Rename, cursor before the extension |
| `<Delete>` | Trash file(s) |
| `<Enter>` | Open with… — the opener picker |
| `<S-Enter>` / `o` | Open with the default application |
| `<C-y>` | Copy file(s) to the Wayland clipboard |
| `<C-e>` | Custom actions menu — new, list by file type, edit actions.toml |
| `<C-Enter>` | Custom actions that fit this file — or write one |
| `<C-a>` | Select all |
| `[` | Previous tab |
| `]` | Next tab, or create one if you're on the last |
| `{` / `<S-[>` | Move tab left |
| `}` / `<S-]>` | Move tab right |
| `<C-w>` | Close tab |
| `<C-q>` / `q` | Quit, asking first if tabs are open |

File operations are Windows-style. Yazi's own `y` / `x` / `p` / `d` still work — these are
prepended alongside them, not instead of them — and `c` is deliberately left alone as the
copy-the-*name* prefix (`cc` path, `cd` dirname, `cf` filename, `cn` name without
extension). `<Esc>`, not `<C-c>`, is still what cancels.

Everything is `prepend_keymap`, so Yazi's defaults survive except where a key is
deliberately taken over.

## Groups

Groups are data in `init.lua` — a label, and rows whose `run` takes the same syntax as
`keymap.toml`:

```lua
{ on = "v", label = "View", items = {
    { on = ".", run = "hidden toggle",                    desc = "Hidden files" },
    {           run = "sort mtime --reverse --dir-first", desc = "Sort: modified" },
} },
```

Sticky groups (the default) stay open after an action, so you can toggle hidden files,
change the linemode and re-sort in one visit; `<Esc>` steps back to the group list and
again to close. Every group except `View` sets `sticky = false`, because you go there to
do one thing. A row that hands off to another plugin closes the menu either way.

Accelerators are assigned from each label unless pinned with `on`, and are stable between
openings.

## Plugins

| Plugin | What it does |
| --- | --- |
| [ahrymx-bordered](yazi-plugins/ahrymx-bordered.yazi) | Full border that follows the actual tab layout. Fork of `full-border` |
| [ahrymx-preview](yazi-plugins/ahrymx-preview.yazi) | Toggles the preview pane to underneath the file list |
| [ahrymx-groups](yazi-plugins/ahrymx-groups.yazi) | Groups of actions behind one key, with sticky menus |
| [ahrymx-bookmarks](yazi-plugins/ahrymx-bookmarks.yazi) | Directory bookmarks filed under categories |
| [ahrymx-defaults](yazi-plugins/ahrymx-defaults.yazi) | Change what `[opener]` (open, reveal) and `[editor]` (edit) use in `yazi.toml` |
| [ahrymx-projects](yazi-plugins/ahrymx-projects.yazi) | Save, load and merge sets of tabs. Fork of `projects` |
| ahrymx-actions | Context-aware custom shell actions, stored in `actions.toml` |
| [ahrymx-smart-tab](yazi-plugins/ahrymx-smart-tab.yazi) | Next tab, or create one; move tab with shift + bracket. Fork of `smart-tab` |
| [ahrymx-confirm-open](yazi-plugins/ahrymx-confirm-open.yazi) | Confirmation before opening a pile of files. Fork of `confirm-open` |
| [ahrymx-confirm-quit](yazi-plugins/ahrymx-confirm-quit.yazi) | Confirmation before quitting with tabs open. Fork of `confirm-quit` |
| [ahrymx-wl-clipboard](yazi-plugins/ahrymx-wl-clipboard.yazi) | Copies files to the Wayland clipboard as `text/uri-list`. Fork of `wl-clipboard` |

## Openers

`yazi.toml` ships with default openers (`edit`, `open`, `reveal`) managed via `ahrymx-defaults`:

1. `'d` → `[e]` to choose your default text editor (Neovim, Vim, Helix, Micro, Nano, VS Code, Zed, Sublime, Emacs, or custom).
2. `'d` → `[o]` to choose your default file opener (`xdg-open`, `gio open`, Thunar, Nautilus, Dolphin, or custom).
3. `'d` → `[r]` to configure folder reveal command.
4. Changes are written directly to `yazi.toml` (`block = true` for terminal apps, `orphan = true` for GUI apps) and take effect immediately.

## Notes

- **`actions.toml` and `bookmarks.toml` are not in this repo.** Both are read from your
  config directory and rewritten as you add entries, so they stay machine-local. Point
  `actions_path` / `bookmarks_path` in `init.lua` somewhere else if you'd rather track
  them.
- **The size + mtime linemode is not the default.** `yazi.toml` sets the built-in
  `linemode = "size"`, so the `m` prefix and the View group can switch it for certain. The
  two-column version is a custom `Linemode:size_and_mtime()` in `init.lua` plus
  `linemode = "size_and_mtime"` — reliable as a starting value, less so as something to
  toggle to.
- **Paths in the `Go` group are mine.** `~/Projects`, `~/Downloads` — edit them in
  `init.lua`.
- **Closing a tab goes through `close`, not `tab_close`.** `tab_close` takes an index, and
  a group row is a fixed string with no way to ask which tab you're on; `close` acts on the
  current one.
