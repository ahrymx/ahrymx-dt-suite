# ahrymx-confirm-open.yazi

A [Yazi](https://github.com/sxyazi/yazi) plugin to show a confirmation popup when
opening a large number of files.

Forked from [walldmtd/confirm-open.yazi](https://github.com/walldmtd/confirm-open.yazi).

![preview.png](assets/preview.png)

Have you ever been selecting files, and gone to open one without thinking,
only to end up with about 100 windows popping up at once?

I have. One too many times. This is meant to prevent that.

## Installation

```sh
# Linux/macOS
git clone https://github.com/ahrymx/ahrymx-confirm-open.yazi ~/.config/yazi/plugins/ahrymx-confirm-open.yazi
# Windows
git clone https://github.com/ahrymx/ahrymx-confirm-open.yazi %AppData%\yazi\config\plugins\ahrymx-confirm-open.yazi
```

## Usage

Add this to your `keymap.toml`:

```toml
prepend_keymap = [
    { on = "<Enter>",   run = "plugin ahrymx-confirm-open",           desc = "Open with…" },
    { on = "<S-Enter>", run = "plugin ahrymx-confirm-open -- direct", desc = "Open with the default application" },
    { on = "o",         run = "plugin ahrymx-confirm-open -- direct", desc = "Open with the default application" },
]
```

Without an argument the plugin opens Yazi's opener picker (`open --interactive`); with
`-- direct` it opens with the file type's first opener. Both paths go through the same
count confirmation — choosing one application from the picker still opens every selected
file with it.

A hovered directory is walked into either way, rather than being handed to an opener,
which is the one thing binding `<Enter>` to `open --interactive` outright would break.

By default, the popup will show when opening at least 10 files at once.
You can change this by calling the setup function in `init.lua`:

```lua
-- setup() is only needed if you want to change the threshold value
require("ahrymx-confirm-open"):setup({
    threshold = 10 -- Change as desired
})
```

## License

MIT. Forked from `confirm-open.yazi`, © 2026 walldmtd — see [LICENSE](LICENSE).
