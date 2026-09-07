# ahrymx-actions.yazi

Simple, ordered custom shell actions for [Yazi](https://github.com/sxyazi/yazi).

Actions live in `actions.toml` and are managed through a clean 3-part menu:
```text
actions = {
    new(name, command, type, mode),
    list(shows available file types, selection file type to show the list, then edit/delete),
    edit actions.toml(uses default editor)
}
```

## Installation

```sh
# Linux/macOS
git clone https://github.com/ahrymx/ahrymx-actions.yazi ~/.config/yazi/plugins/ahrymx-actions.yazi
# Windows
git clone https://github.com/ahrymx/ahrymx-actions.yazi %AppData%\yazi\config\plugins\ahrymx-actions.yazi
```

## Configuration

```lua
-- init.lua (optional custom path)
require("ahrymx-actions"):setup {
    -- actions_path = "~/.config/yazi/actions.toml",
}
```

```toml
# keymap.toml
[[mgr.prepend_keymap]]
on   = "<C-e>"
run  = "plugin ahrymx-actions"
desc = "Actions menu"

[[mgr.prepend_keymap]]
on   = "<C-Enter>"
run  = "plugin ahrymx-actions -- context"
desc = "Actions for this file"
```

## Entry points

| Invocation | Does |
| --- | --- |
| `plugin ahrymx-actions` | Main menu: `[n]` New, `[l]` List, `[e]` Edit actions.toml |
| `plugin ahrymx-actions -- new` | Directly create a new action `new(name, command, type, mode)` |
| `plugin ahrymx-actions -- list` | Directly browse available file types → actions → edit/delete/run |
| `plugin ahrymx-actions -- edit` | Open `actions.toml` in the default editor |
| `plugin ahrymx-actions -- context` | Show actions matching the currently hovered file |

## Actions Workflow

### 1. `new(name, command, type, mode)`
Prompts for four fields:
1. **Name**: Descriptive label (e.g. `Convert to WebP`).
2. **Command**: Shell command to execute (e.g. `magick $0 ${0%.*}.webp`).
   - `$0`: The hovered file.
   - `$@`: All selected files.
3. **Type**: File extension or category (e.g. `py`, `media`, `png`, `dir`, or `*` for all files).
4. **Mode**: Execution mode selected via interactive popup:
   - `[b] block`: Hands over terminal (interactive / TUI apps like `micro`, scripts with terminal output).
   - `[r] run`: Executes immediately in the background (non-blocking).
   - `[o] orphan`: Detached process (keeps running after Yazi exits, great for GUI apps).
   - `[p] prompt`: Opens Yazi's shell prompt with the command pre-filled for editing.

### 2. `list(file types → actions → edit/delete)`
1. **Available file types**: Shows all unique types configured in `actions.toml` with action counts.
2. **Action list**: Selecting a file type displays its configured actions along with execution mode `[block]`/`[run]`.
3. **Action menu**: Selecting an action offers:
   - `[r] Run`: Executes the command according to its configured mode.
   - `[e] Edit`: Edit `name`, `command`, `type`, or `mode`.
   - `[d] Delete`: Confirm and remove the action.

### 3. `edit actions.toml`
Opens `actions.toml` using your configured default editor:
- Reads `[opener] edit` from `yazi.toml` (configured via `ahrymx-defaults`).
- Falls back to `$EDITOR`, `$VISUAL`, or `micro`.

## `actions.toml`

```toml
# actions.toml — Managed by ahrymx-actions
# Placeholders: $0 = hovered file, $@ = selected files

[convert-to-webp]
name = "Convert to WebP"
command = "magick $0 ${0%.*}.webp"
type = "media"
mode = "run"

[format-black]
name = "Format with Black"
command = "black $0"
type = "py"
mode = "block"
```

Backwards-compatible: existing entries using `desc`, `cmd`, and `category`/`ext` continue to work.

## License

MIT.
