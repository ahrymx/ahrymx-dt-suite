# ahrymx-actions.yazi

Context-aware shell actions for [Yazi](https://github.com/sxyazi/yazi). You write a command
once, say what kind of file it's for, and it shows up in a menu whenever you're on one.

Actions live in `actions.toml` and are written from inside Yazi — there's no config file to
hand-edit unless you want to.

## Installation

```sh
# Linux/macOS
git clone https://github.com/ahrymx/ahrymx-actions.yazi ~/.config/yazi/plugins/ahrymx-actions.yazi
# Windows
git clone https://github.com/ahrymx/ahrymx-actions.yazi %AppData%\yazi\config\plugins\ahrymx-actions.yazi
```

## Configuration

```lua
-- init.lua — setup is only needed to move the file
require("ahrymx-actions"):setup {
    -- actions_path = "~/.config/yazi/actions.toml",
}
```

```toml
# keymap.toml
[[mgr.prepend_keymap]]
on   = "<C-e>"
run  = "plugin ahrymx-actions"
desc = "Custom actions, by category"

[[mgr.prepend_keymap]]
on   = "<C-Enter>"
run  = "plugin ahrymx-actions -- context"
desc = "Actions for this file"
```

## Entry points

| Invocation | Does |
| --- | --- |
| `plugin ahrymx-actions` | Browse by category → command → what to do with it |
| `plugin ahrymx-actions -- context` | Flat list of only what fits the hovered file |
| `plugin ahrymx-actions -- edit-config` | Open `actions.toml` in `$EDITOR` |
| `plugin ahrymx-actions -- doctor` | Report which `ya.input` shape this Yazi build wants |

The context list always ends in a row offering to write a new action — including when
nothing matched, which is the most likely moment to want one.

## Writing an action

`[n]` in either menu starts the form. It asks for a name, the command, when it applies, and
how to run it, seeding what it can from the file you're on: hover a `.mkv` and the new
action arrives pre-filled for `media`.

Commands take Yazi's shell placeholders:

| | |
| --- | --- |
| `$0` | the hovered file |
| `$@` | every selected file |
| `$1`, `$2`, … | the nth selected file |

Commands run in the current directory, so `.` is where you are.

### Run modes

The mode decides what happens to your terminal, and it's the setting people get wrong:

| Mode | Behaviour | For |
| --- | --- | --- |
| `prompt` | Opens Yazi's shell prompt with the command filled in, editable | anything you tweak per run |
| `run` | Runs immediately in the background | quick, quiet commands |
| `block` | Runs immediately and hands over the terminal | anything with a TUI — editors, `htop`, `less` |
| `orphan` | Detaches; survives Yazi exiting | GUI applications |

Yazi spells "run it without asking" as `shell --confirm`, which reads like the opposite of
what it does — hence the names here. `confirm` and `async` are accepted as aliases for
`run`, and an empty mode means `prompt`.

## When an action shows up

An action appears in the context list when every filter it sets matches:

| Field | Matches when |
| --- | --- |
| `category` | the file is `media`, `docs`, `code` or `archive` — see below |
| `ext` | its extension is in this comma-separated list |
| `is_dir` | `true` for directories only, `false` for files only |
| `dir` | the current directory's path contains this string (`~` expanded) |

Set none of them and the action applies everywhere. `ext` beats `category` when you need
something narrower than "media".

Categories are four deliberately wide buckets, matched by extension:

- **media** — images, video, audio
- **docs** — text, config, PDFs, office files
- **code** — scripts, source, executables
- **archive** — compressed files, disk images, packages, and directories

Older category names (`image`, `video`, `audio`, `text`, `script`, `binary`) are mapped onto
these on load, so an old `actions.toml` keeps working.

## Menus

Accelerators are assigned when the menu is drawn — first free letter of the command's name,
then from a pool — so a command is identified by its name and never by a key you have to
invent. They're stable between openings of the same menu. `n` is held back for "new
action", and `,` / `.` for paging once a category outgrows one screen.

The `recent` bucket is a view over the actions you run most, by count and recency, rather
than a category of its own.

## `actions.toml`

```toml
# Managed by the ahrymx-actions plugin.
# Placeholders: $0 = hovered file, $@ = selected files, $n = nth selected.

[convert-to-webp]
desc = "Convert to WebP"
cmd = "magick $0 ${0%.*}.webp"
mode = "run"
category = "media"
ext = ""
dir = ""
is_dir = ""
runs = "12"
last_run = "1786000000"
```

The section name is the action's id. `runs` and `last_run` are bookkeeping for the `recent`
bucket and are rewritten as you use it.

Editing and deleting rewrite the whole file, which normalises formatting and drops
comments; adding appends, so hand-written comments survive until the first edit.

The file is `$YAZI_CONFIG_HOME/actions.toml`, else `$XDG_CONFIG_HOME/yazi/actions.toml`,
else `~/.config/yazi/actions.toml` — override with `actions_path`.

## License

This plugin is MIT-licensed. For more information check the [LICENSE](LICENSE) file.
