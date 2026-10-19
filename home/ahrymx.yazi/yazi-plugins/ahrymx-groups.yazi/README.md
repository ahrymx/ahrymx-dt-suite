# ahrymx-groups.yazi

A [Yazi](https://github.com/sxyazi/yazi) plugin that collects actions into groups and puts
each group behind a menu, so a long tail of commands costs one keybind instead of one each.

It is additive: it defines no keys of its own beyond the one you bind to it, and changes
nothing about the bindings you already have.

## Why not just `keymap.toml`

Mostly you should — Yazi's built-in which-key already turns any prefixed key sequence into
a menu, and a key you press fifty times a day belongs in `keymap.toml`, not two levels
deep in a menu. This is for the two things that syntax can't express:

- **The menu stays open.** which-key closes on every keypress. A sticky group lets you
  toggle hidden files, change the linemode and re-sort without reopening anything.
- **Groups are data.** One row per action in `init.lua`, instead of a five-line
  `[[mgr.prepend_keymap]]` block each, and no leader-key namespace to keep clear of your
  existing binds.

It renders through `ya.which`, so it is the same popup which-key uses, themed by the
`[which]` section of your `theme.toml`.

## Installation

```sh
# Linux/macOS
git clone https://github.com/ahrymx/ahrymx-groups.yazi ~/.config/yazi/plugins/ahrymx-groups.yazi
# Windows
git clone https://github.com/ahrymx/ahrymx-groups.yazi %AppData%\yazi\config\plugins\ahrymx-groups.yazi
```

## Configuration

In your `init.lua`:

```lua
require("ahrymx-groups"):setup {
    groups = {
        { on = "v", label = "View", hint = "how the list is drawn", items = {
            { on = ".", run = "hidden toggle",                    desc = "Hidden files" },
            {           run = "linemode size",                    desc = "Linemode: size" },
            {           run = "sort mtime --reverse --dir-first", desc = "Sort: modified" },
            {           run = "sort natural --dir-first",         desc = "Sort: natural" },
        } },
        { on = "t", label = "Tabs", sticky = false, items = {
            { run = "plugin ahrymx-smart-tab", desc = "Next tab or create" },
            { run = "tab_close 0",             desc = "Close first tab" },
        } },
        { on = "f", label = "Files", sticky = false, items = {
            { run = "rename --cursor=before_ext",   desc = "Rename" },
            { run = "remove",                       desc = "Trash" },
            { run = "remove --permanently",         desc = "Delete permanently" },
            { run = { "yank --cut", "paste" },      desc = "Cut and paste here" },
        } },
    },
}
```

And in your `keymap.toml`:

```toml
[[mgr.prepend_keymap]]
on   = "'"
run  = "plugin ahrymx-groups"
desc = "Groups"
```

`<Esc>` in a group's menu goes back to the group list; `<Esc>` there closes.

### Group fields

| Field | Meaning |
| --- | --- |
| `label` | Name shown in the group list. |
| `hint` | Optional second column in the group list. |
| `on` | Pin the accelerator. Omit and it's assigned — first free letter of the label, else the next free key — deterministically, so a row keeps its key between openings. |
| `sticky` | Whether the menu stays open after an action. Overrides the global `sticky`, which defaults to `true`. A row invoking another plugin closes the menu regardless — it's about to open a popup of its own, and two of them fighting over the screen helps nobody. |
| `items` | The actions, in the order shown. |

### Item fields

| Field | Meaning |
| --- | --- |
| `run` | A command line, or an array of them run in order. |
| `desc` | Label in the menu. Defaults to `run`. |
| `on` | Same pinning rule as a group's. |

`run` takes the same syntax as `run` in `keymap.toml` — a command name, positional
arguments, and `--flag` / `--key=value` options, with quotes held together. Yazi parses
that string for you in the keymap but not from Lua, so the plugin parses it itself and
hands `ya.emit` the pieces.

### Opening a group directly

A group worth its own key doesn't need the group list:

```toml
[[mgr.prepend_keymap]]
on   = ["'", "v"]
run  = "plugin ahrymx-groups -- v"
desc = "View group"
```

The argument matches a group's `on` first, then its `label`.

## Not to be confused with

`ahrymx-actions` (custom-actions), which is for shell commands you author at runtime,
filtered by the hovered file's type and ranked by how often you run them. This plugin is
the opposite by design: a fixed list of Yazi commands, written once in `init.lua`, with no
context filtering and nothing to keep in sync. They stack fine — give a group a
`{ run = "plugin ahrymx-actions" }` row if you want both behind one key.

## License

This plugin is MIT-licensed. For more information check the [LICENSE](LICENSE) file.
