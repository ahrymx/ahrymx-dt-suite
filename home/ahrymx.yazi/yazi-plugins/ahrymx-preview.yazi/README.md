# ahrymx-preview.yazi

A [Yazi](https://github.com/sxyazi/yazi) plugin with a single keybind that moves the preview
pane from the right side to underneath the file list.

Toggling it off restores Yazi's default three-column layout.

## Installation

```sh
# Windows
git clone https://github.com/ahrymx/ahrymx-preview.yazi %AppData%\yazi\config\plugins\ahrymx-preview.yazi
# Linux/macOS
git clone https://github.com/ahrymx/ahrymx-preview.yazi ~/.config/yazi/plugins/ahrymx-preview.yazi
```

## Configuration

Add this to your `keymap.toml`:

```toml
[[mgr.prepend_keymap]]
on   = "\\"
run  = "plugin ahrymx-preview"
desc = "Toggle preview underneath"
```

Optionally set the list/preview height split in your `init.lua` (defaults to `{ 1, 1 }`):

```lua
require("ahrymx-preview"):setup {
    ratio = { 2, 1 }, -- list gets 2/3 of the height, preview 1/3
}
```

## License

MIT
