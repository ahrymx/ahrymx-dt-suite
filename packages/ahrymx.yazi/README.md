# ahrymx.yazi

My [Yazi](https://github.com/sxyazi/yazi) setup: config, keymap, and the plugins it depends
on, in one repo.

The shape of it is one idea — **direct keys for what the fingers know, menus for the long
tail.** Around a dozen bindings do the work; everything else lives behind `,`, which opens
a list of groups, each group a menu of actions.

## Install

```sh
git clone https://github.com/ahrymx/ahrymx.yazi
cd ahrymx.yazi
./install.sh
```

Symlinks `init.lua`, `keymap.toml` and every plugin into your Yazi config directory
(`$YAZI_CONFIG_HOME`, else `$XDG_CONFIG_HOME/yazi`, else `~/.config/yazi`), so edits in the
repo take effect without reinstalling. Anything already there is moved aside to
`<name>.bak.<timestamp>` — nothing is overwritten.

```sh
./install.sh --dry-run     # print what would happen, touch nothing
./install.sh --copy        # copy instead of symlink
./install.sh --target DIR  # somewhere other than the default
./install.sh --uninstall   # remove the links it made
```

`--uninstall` only removes symlinks pointing back into this repo; a copied install, or a
file you wrote yourself, is reported and left alone.

## Layout

```
yazi.toml       Yazi itself — linemode, openers, sorting
init.lua        plugin configuration — no keys
keymap.toml     every binding
install.sh
check.sh        verify the repo before Yazi has to
yazi-plugins/   one directory per plugin, installed into <config>/plugins/
```

Run `./check.sh` after editing any of it. It compiles every Lua file, resolves every
`plugin` name and `require()` against what's actually in `yazi-plugins/`, catches a
`setup()` call on a plugin that doesn't define one, finds duplicate bindings, and parses
the TOML — the failures Yazi otherwise reports as a dialog at startup or as a key that
silently does nothing.

The Lua compile needs a compiler on `$PATH` (`lua`, `luac`, or Python's `lupa`), and it is
worth installing one. Yazi embeds its own Lua and compiles an on-demand plugin only when
that plugin is first invoked, so a syntax error in one surfaces as a task that never
finishes and an "unfinished tasks, quit anyway?" prompt — no file, no line, no error.
`init.lua` requires every plugin for the same reason: a load failure then arrives as a
startup dialog that names it.

## Keys

| Key | Does |
| --- | --- |
| `,` | Groups — View, Files, Go, Bookmarks, Defaults, Tabs, Projects, Actions |
| `b` | Bookmarks — bookmark here, unbookmark, go |
| `\` | Move the preview under the file list |
| `<C-c>` / `<C-x>` / `<C-v>` | Copy / cut / paste file(s) |
| `r` | Rename, cursor before the extension |
| `<Delete>` | Trash file(s) |
| `<Enter>` | Open with… — the opener picker |
| `<S-Enter>` / `o` | Open with the default application |
| `<C-y>` | Copy file(s) to the Wayland clipboard |
| `<C-e>` | Custom actions, browsed by category |
| `<C-Enter>` | Custom actions that fit this file — or write one |
| `<C-a>` | Select all |
| `[` | Previous tab |
| `]` | Next tab, or create one if you're on the last |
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
| [ahrymx-defaults](yazi-plugins/ahrymx-defaults.yazi) | Pick which installed app opens a file type, via `xdg-mime` |
| [ahrymx-projects](yazi-plugins/ahrymx-projects.yazi) | Save, load and merge sets of tabs. Fork of `projects` |
| ahrymx-actions | Context-aware custom shell actions, stored in `actions.toml` |
| [ahrymx-smart-tab](yazi-plugins/ahrymx-smart-tab.yazi) | Next tab, or create one. Fork of `smart-tab` |
| [ahrymx-confirm-open](yazi-plugins/ahrymx-confirm-open.yazi) | Confirmation before opening a pile of files. Fork of `confirm-open` |
| [ahrymx-confirm-quit](yazi-plugins/ahrymx-confirm-quit.yazi) | Confirmation before quitting with tabs open. Fork of `confirm-quit` |
| [ahrymx-wl-clipboard](yazi-plugins/ahrymx-wl-clipboard.yazi) | Copies files to the Wayland clipboard as `text/uri-list`. Fork of `wl-clipboard` |

## Requirements

- Yazi 26.x
- [wl-clipboard](https://github.com/bugaevc/wl-clipboard) for `<C-y>`

## Openers

`yazi.toml` ships with the generic openers only — `$EDITOR`, `xdg-open`, reveal. Per-type
applications come from `ahrymx-defaults` rather than being written by hand:

1. `,d` → `[s]`, pick the application. That points `xdg-open` at it system-wide, so it
   applies outside Yazi too.
2. `,d` → `[y]` writes `openers.generated.toml` from every default you've set.
3. Paste its two blocks into `yazi.toml` — the rules go in the marked region inside
   `prepend_rules`.

Step 3 is only needed for what `xdg-open` can't express: `block = true` for a terminal
program that must take over the terminal, `orphan = true` for a GUI app that should outlive
Yazi.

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
