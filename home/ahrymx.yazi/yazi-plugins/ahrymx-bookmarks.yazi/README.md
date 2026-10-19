# ahrymx-bookmarks.yazi

A [Yazi](https://github.com/sxyazi/yazi) bookmark manager behind a single key. Bookmarks
are filed under categories you name as you go.

```
b ─┬─ [b] Bookmark this directory ── category ──────────── saved
   ├─ [u] Unbookmark ─────────────── category ── pick ── confirm ── (repeats)
   ├─ [r] Rename a bookmark ──────── category ── pick ── new name
   └─ [g] Go to bookmark ─────────── category ── pick ── cd
```

`<Esc>` steps back out of any level.

## Installation

```sh
# Linux/macOS
git clone https://github.com/ahrymx/ahrymx-bookmarks.yazi ~/.config/yazi/plugins/ahrymx-bookmarks.yazi
# Windows
git clone https://github.com/ahrymx/ahrymx-bookmarks.yazi %AppData%\yazi\config\plugins\ahrymx-bookmarks.yazi
```

## Configuration

`keymap.toml`:

```toml
[[mgr.prepend_keymap]]
on   = "b"
run  = "plugin ahrymx-bookmarks"
desc = "Bookmarks"
```

`init.lua`, only if you want the list somewhere other than `bookmarks.toml` in your Yazi
config directory:

```lua
require("ahrymx-bookmarks"):setup {
    bookmarks_path = "~/.config/yazi/bookmarks.toml",
}
```

Each action can also have a key of its own:

```toml
[[mgr.prepend_keymap]]
on   = ["b", "g"]
run  = "plugin ahrymx-bookmarks -- go"
desc = "Go to a bookmark"
```

`add`, `remove`, `rename` and `go` are the argument names (`b`, `u`, `r`, `g` work too).

## How it behaves

- **Bookmarking** takes the directory you're in, labelled with its name. Two directories in
  one category sharing a name is fine — the second keeps its parent's name for company.
  Bookmarking a directory already in that category tells you so instead of duplicating it.
- **Category choice** lists the categories in use plus `[n] New category…`, which prompts.
  The first bookmark you make necessarily creates one.
- **Removing** stays open after each delete, since clearing out several at once is the
  common case; `<Esc>` leaves. Every delete asks first — `<Enter>` confirms.
- **A bookmark whose directory has gone** is marked `✕` in the list rather than dropped —
  a path can be missing because a drive isn't mounted, not only because it was deleted.
  Renaming and removing still work on it.
- **Menus are the same popup** which-key uses, so they pick up the `[which]` section of
  your `theme.toml`. Accelerators come from each label and are stable between openings.

## The file

`bookmarks.toml`, in the same hand-editable shape `custom-actions` uses:

```toml
# Managed by the ahrymx-bookmarks plugin.
# One section per category; "label" = "path".

["projects"]
"ahrymx.yazi" = "/home/you/Projects/ahrymx.yazi"
"yazi" = "/home/you/Projects/yazi"

["media"]
"Pictures" = "/home/you/Pictures"
```

Edit it by hand whenever you like — it's read fresh every time the menu opens. Saving
rewrites the whole file, so comments and hand-formatting don't survive a change made from
inside Yazi.

## License

This plugin is MIT-licensed. For more information check the [LICENSE](LICENSE) file.
