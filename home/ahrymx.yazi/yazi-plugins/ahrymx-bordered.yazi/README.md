# ahrymx-bordered.yazi

A full border for [Yazi](https://github.com/sxyazi/yazi) that follows the tab layout it is
given, instead of the stock three-column one.

It is a drop-in replacement for [full-border](https://github.com/yazi-rs/plugins/tree/main/full-border.yazi)
— same setup, same look on the default layout — written for setups where another plugin
reshapes the tab, such as [ahrymx-preview](../ahrymx-preview.yazi) moving the preview
underneath the file list. Load one or the other, never both.

## What it fixes

Upstream builds the frame from constants: the panes are assumed to run the full height of
the tab, and the joins are assumed to land on the tab's own border rows. When a layout
plugin ends the panes early, the frame comes apart:

| | full-border | ahrymx-bordered |
| --- | --- | --- |
| Rail between the panes | stops two rows above the box below | runs into the seam and joins it with `┴` |
| Row between them | a stray `┴` hanging in open space | the seam itself |
| Panes' last row | reserved, blank, wasted | a row of files |
| Seam and its corners | whatever the other plugin drew: its border type, `┌`/`┐` ends | the tab's border type, `├`/`┤` ends |
| Colour | joins take the terminal's default fg wherever the frame hasn't already painted the cell | every piece is `th.mgr.border_style` |

Two smaller ones: a chunk collapsed to zero width (how layout plugins hide the preview
slot) no longer gets a rail join, and the "is this edge the frame?" test compares against
the tab's own coordinates rather than assuming the tab starts at column 0.

## Installation

```sh
# Linux/macOS
git clone https://github.com/ahrymx/ahrymx-bordered.yazi ~/.config/yazi/plugins/ahrymx-bordered.yazi
# Windows
git clone https://github.com/ahrymx/ahrymx-bordered.yazi %AppData%\yazi\config\plugins\ahrymx-bordered.yazi
```

## Usage

Add this to your `init.lua`:

```lua
require("ahrymx-bordered"):setup()
```

Or pick the border type:

```lua
require("ahrymx-bordered"):setup {
    -- Available values: ui.Border.PLAIN, ui.Border.ROUNDED
    type = ui.Border.ROUNDED,
}
```

## Writing a layout plugin against it

The panes are the chunks `Tab:layout()` produced. Their height is yours to set, and the
plugin reserves rows out of them only where they actually touch the frame — so if you
hand the panes less than the full height of the tab, every row you gave them holds
content, and the row below them is the seam.

Rows are still yours to inset sideways. Give each pane `:pad(ui.Pad.x(1))` the way Yazi's
own `Tab:build` does, or a file row will paint its background across the full width of the
chunk — over the frame column on one side and the rail on the other, leaving the frame
broken on exactly the rows that hold files.

Draw the box for whatever you put down there starting **on the seam row** — that is,
`chunks[1].bottom` — and its top border shares the line the panes close on:

```lua
Overlay:new("border", pa, { ui.Border(ui.Edge.ALL):area(pa) })
```

The older trick of overlapping a row upwards (`pa.y - 1`) to claim the blank row upstream
left behind is detected and supported: any full-width child of the tab reaching the tab's
bottom is taken as the box below, and the seam snaps to whichever of the two rows it
starts on, with the panes padded to match. It costs the row of files that the seam sits
on, and one frame of lag on the toggle that changes the layout, so prefer the plain form.

Joins are drawn after the children, so drawing your own box over the seam is fine — the
`├`, `┴` and `┤` are restated on top of it, in the tab's border style.

## License

MIT. Derived from `full-border.yazi`, © 2023 yazi-rs — see [LICENSE](LICENSE).
