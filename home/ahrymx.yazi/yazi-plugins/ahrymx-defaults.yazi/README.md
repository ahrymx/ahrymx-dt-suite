# ahrymx-defaults.yazi

A [Yazi](https://github.com/sxyazi/yazi) plugin for quickly changing what `[opener]` (e.g. `open`, `reveal`) and the `[editor]` (`edit`) use in `yazi.toml`.

```
[e] Default Editor (edit = Neovim)
[o] Default Opener (open = xdg-open)
[r] Reveal in file manager (reveal = xdg-open)
```

Instead of hand-editing `yazi.toml`, you can pick your preferred text editor (Neovim, Vim, Helix, Micro, Nano, VS Code, Zed, Sublime Text, Emacs, or custom) and default system opener (xdg-open, gio open, Thunar, Nautilus, Dolphin, or custom) from an interactive menu.

## Features

- **Editor Switcher (`[e]`):** Select from popular terminal/GUI editors or enter custom commands. Terminal editors are automatically set to `block = true`, and GUI editors to `orphan = true`.
- **Opener Switcher (`[o]`):** Select what generic files open with (e.g., `xdg-open`, `gio open`, or GUI file manager).
- **Reveal Switcher (`[r]`):** Configure how folders are revealed in external tools.
- **Auto-writes `yazi.toml`:** Changes are persisted cleanly to your `yazi.toml` configuration.

## Installation

```sh
git clone https://github.com/ahrymx/ahrymx-defaults.yazi ~/.config/yazi/plugins/ahrymx-defaults.yazi
```

## Configuration

In `init.lua`:
```lua
require("ahrymx-defaults"):setup()
```

In `keymap.toml`:
```toml
[[mgr.prepend_keymap]]
on   = [ "<C-e>", "d" ]
run  = "plugin ahrymx-defaults"
desc = "Default apps & editor"
```

Or bind specific actions directly:
```toml
run = "plugin ahrymx-defaults -- edit"    # Choose default editor
run = "plugin ahrymx-defaults -- open"    # Choose default opener
run = "plugin ahrymx-defaults -- reveal"  # Choose reveal command
```

## License

This plugin is MIT-licensed. For more information check the [LICENSE](LICENSE) file.

