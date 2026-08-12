# ahrymx-smart-tab.yazi

A [Yazi](https://github.com/sxyazi/yazi) plugin that makes the tab key 'smart': it switches
to the next tab if there is one, and creates one if there isn't.

Forked from [pakhromov/smart-tab.yazi](https://github.com/pakhromov/smart-tab.yazi).

## Installation

```sh
# Linux/macOS
git clone https://github.com/ahrymx/ahrymx-smart-tab.yazi ~/.config/yazi/plugins/ahrymx-smart-tab.yazi
# Windows
git clone https://github.com/ahrymx/ahrymx-smart-tab.yazi %AppData%\yazi\config\plugins\ahrymx-smart-tab.yazi
```

## Configuration

Add this to your `keymap.toml`:

```toml
[[mgr.prepend_keymap]]
on = "]"
run = "plugin ahrymx-smart-tab"
desc = "Next tab or create new"
```

## License

MIT. Forked from `smart-tab.yazi`, © 2026 Pavel Khromov — see [LICENSE](LICENSE).
