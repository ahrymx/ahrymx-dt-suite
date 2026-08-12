# ahrymx-wl-clipboard.yazi

A [Yazi](https://github.com/sxyazi/yazi) plugin that copies the selected (or hovered) files
to the Wayland system clipboard as a `text/uri-list`, so a paste lands in other applications
as files rather than as text.

Forked from [grappas/wl-clipboard.yazi](https://github.com/grappas/wl-clipboard.yazi), itself
a fork of [orhnk/system-clipboard.yazi](https://github.com/orhnk/system-clipboard.yazi) for
Wayland compositors.

## Requirements

> [!IMPORTANT]
> Needs [wl-clipboard](https://github.com/bugaevc/wl-clipboard) installed and on your `$PATH`.

## Installation

```sh
# Linux/macOS
git clone https://github.com/ahrymx/ahrymx-wl-clipboard.yazi ~/.config/yazi/plugins/ahrymx-wl-clipboard.yazi
# Windows
git clone https://github.com/ahrymx/ahrymx-wl-clipboard.yazi %AppData%\yazi\config\plugins\ahrymx-wl-clipboard.yazi
```

## Configuration

Add this to your `keymap.toml`:

```toml
[[mgr.prepend_keymap]]
on  = "<C-y>"
run = "plugin ahrymx-wl-clipboard"
desc = "Copy file(s) to the system clipboard"
```

> [!TIP]
> To follow Yazi's own yanking behaviour instead of the selection, use `cx.yanked` in place
> of `tab.selected` in `main.lua` (see [#1487](https://github.com/sxyazi/yazi/issues/1487)).

## What the receiving application sees

`wl-copy` advertises one MIME type per invocation, so the format is a choice:

| Argument | Type | Read by |
| --- | --- | --- |
| *(none)* | `x-special/gnome-copied-files` | GTK file managers — Thunar, Nautilus, PCManFM |
| `-- uris` | `text/uri-list` | most other file consumers: browsers, upload dialogs, image viewers |

A file manager's **Paste** stays greyed out on a bare `text/uri-list` — it looks for the
GTK type, which is an action line (`copy`) followed by the URIs. That's why the default is
what it is. Pasting into a text editor gives you the payload as text either way.

```toml
[[mgr.prepend_keymap]]
on  = "<C-y>"
run = "plugin ahrymx-wl-clipboard -- uris"
```

## Checking a copy actually landed

Wayland has no clipboard of its own: the copying client serves the data, and the selection
dies with it. `wl-copy` forks a process that stays alive for exactly this reason, so no
clipboard manager is needed — but it does mean a copy can vanish if that process is killed.

```sh
wl-paste --list-types   # what is on the clipboard right now
wl-paste                # the payload itself
```

If the type is listed, the copy worked and the receiving application is the problem. If
nothing is, the copy didn't survive.

## License

MIT. Forked from `wl-clipboard.yazi`, © 2024 grappas — see [LICENSE](LICENSE).
