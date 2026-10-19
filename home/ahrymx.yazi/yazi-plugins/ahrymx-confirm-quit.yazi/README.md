# ahrymx-confirm-quit.yazi

A [Yazi](https://github.com/sxyazi/yazi) plugin that stops [quit](https://yazi-rs.github.io/docs/configuration/keymap/#mgr.quit)
from terminating *Yazi* while multiple tabs are open, asking first.

Forked from [jessefarinacci/confirm-quit.yazi](https://github.com/jessefarinacci/confirm-quit.yazi),
itself based on an official [Yazi extension recommendation](https://yazi-rs.github.io/docs/tips#confirm-quit).

## Requirements

- [Yazi](https://github.com/sxyazi/yazi) v26.1.22+

## Installation

```sh
# Linux/macOS
git clone https://github.com/ahrymx/ahrymx-confirm-quit.yazi ~/.config/yazi/plugins/ahrymx-confirm-quit.yazi
# Windows
git clone https://github.com/ahrymx/ahrymx-confirm-quit.yazi %AppData%\yazi\config\plugins\ahrymx-confirm-quit.yazi
```

## Setup

Add this to your `init.lua`:

```lua
require("ahrymx-confirm-quit"):setup()
```

Add this to your `keymap.toml`:

```toml
[[mgr.prepend_keymap]]
desc = "Exit the process"
on = "q"
run = "plugin ahrymx-confirm-quit"
```

## License

MIT. Forked from `confirm-quit.yazi`, © 2026 Jesse Farinacci — see [LICENSE](LICENSE).
