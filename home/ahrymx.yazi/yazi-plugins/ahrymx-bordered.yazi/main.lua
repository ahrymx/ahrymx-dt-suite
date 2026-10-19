--- @since 26.5.6

-- ahrymx-bordered.yazi
--
-- full-border with the layout assumptions taken out. Upstream draws the frame
-- as if Tab:layout() always produced Yazi's stock three full-height columns, so
-- a plugin that reshapes the tab - ahrymx-preview parking the preview under the
-- file list, for one - gets a frame that never closes: the rail between the
-- panes stops a row short, a stray "┴" hangs in open space below it, and the
-- pane underneath is a second box in the terminal's default colour.
--
-- Here the frame follows the chunks the layout actually produced.

local function setup(_, opts)
    local border_type = opts and opts.type or ui.Border.ROUNDED
    local rounded = border_type == ui.Border.ROUNDED

    local old_build = Tab.build
    local old_redraw = Tab.redraw

    -- Whether we can draw after the children (see Tab.redraw at the bottom).
    local deferred = type(old_redraw) == "function"

    -- How far the box below the panes reaches into them: 0 when it starts on
    -- the first row under the panes, 1 when it takes their last row. Only the
    -- children know, and they are built after us - but a layout doesn't change
    -- between frames, so last frame's answer is right bar the single frame
    -- after a toggle, and it's the padding below that needs it.
    local overlap = 0

    -- A single cell of border. Whoever draws a cell last owns its symbol, and
    -- an unstyled element inherits the colour already in the cell - which is
    -- why upstream's joins match the frame on the tab's own border rows and
    -- come out grey anywhere else. So: always style.
    local function cell(x, y, symbol, style)
        return ui.Bar(ui.Edge.TOP):area(ui.Rect { x = x, y = y, w = 1, h = 1 }):symbol(symbol):style(style)
    end

    -- The columns Rails draws on: the two edges of the "current" chunk. An edge
    -- landing on the frame itself carries no rail, and neither does a chunk a
    -- layout collapsed to zero width - so neither gets a join.
    local function rail_cols(area, chunks)
        local cur, cols = chunks[2], {}
        if not cur or cur.w <= 0 or cur.h <= 0 then
            return cols
        end

        for _, x in ipairs { cur.x, cur.right - 1 } do
            if x > area.x and x < area.right - 1 and x ~= cols[1] then
                cols[#cols + 1] = x
            end
        end
        return cols
    end

    -- One past the last row of the file panes: the tab's bottom, unless the
    -- layout parked something underneath them.
    local function panes_bottom(area, chunks)
        local bottom
        for _, c in ipairs(chunks) do
            if c.w > 0 and c.h > 0 and (not bottom or c.bottom > bottom) then
                bottom = c.bottom
            end
        end
        return bottom or area.bottom
    end

    -- The row a full-width box below the panes starts on, if one is there. Both
    -- conventions are in the wild: on `split`, or a row into the panes on the
    -- row upstream always left blank. Join to whichever the plugin picked.
    local function seam_row(area, children, split)
        for _, child in ipairs(children or {}) do
            local a = child._area
            if a and a.x == area.x and a.w == area.w and a.bottom == area.bottom then
                if a.y == split or a.y == split - 1 then
                    return a.y
                end
            end
        end
        return split
    end

    -- Everything a plain rectangle around the tab can't express.
    local function frame_joins(f, children)
        local area, style = f.area, f.style
        local out = {}
        if (th.mgr.border_symbol or "│") ~= "│" then
            return out -- the theme isn't drawing box-drawing rails; nothing to join
        end

        local cols = rail_cols(area, f.chunks)
        for _, x in ipairs(cols) do
            out[#out + 1] = cell(x, area.y, "┬", style)
        end

        if not f.split then
            for _, x in ipairs(cols) do
                out[#out + 1] = cell(x, area.bottom - 1, "┴", style)
            end
            return out
        end

        -- The panes end above the tab's bottom border, so they need a closing
        -- line of their own. It doubles as the top of the box below, which is
        -- the whole point: one seam, drawn once, instead of a rail dangling
        -- over a box that starts a row later.
        local seam = children and seam_row(area, children, f.split) or f.split
        out[#out + 1] = ui.Bar(ui.Edge.TOP)
            :area(ui.Rect { x = area.x, y = seam, w = area.w, h = 1 })
            :symbol("─")
            :style(style)

        out[#out + 1] = cell(area.x, seam, "├", style)
        out[#out + 1] = cell(area.right - 1, seam, "┤", style)
        for _, x in ipairs(cols) do
            out[#out + 1] = cell(x, seam, "┴", style)
        end

        -- That box covers the tab's bottom corners too, and its border type is
        -- unlikely to be ours. Restate them.
        out[#out + 1] = cell(area.x, area.bottom - 1, rounded and "╰" or "└", style)
        out[#out + 1] = cell(area.right - 1, area.bottom - 1, rounded and "╯" or "┘", style)

        overlap = f.split - seam
        return out
    end

    Tab.build = function(self, ...)
        local area, chunks = self._area, self._chunks

        local bottom = panes_bottom(area, chunks)
        local split = bottom > area.y and bottom < area.bottom - 1 and bottom or nil

        -- Keep pane content off the frame, but only where a pane actually meets
        -- it. Upstream reserves a row at the bottom regardless, which costs a
        -- row of files and leaves the rail a row short of the line below it
        -- whenever the panes end early - unless the box down there is one of
        -- the layouts that claims that row for its own top border.
        local padded = {}
        for i, c in ipairs(chunks) do
            local top = c.y == area.y and 1 or 0
            local bot = c.bottom == area.bottom and 1 or (split and overlap or 0)
            padded[i] = c.h > top + bot and c:pad(ui.Pad(top, 0, bot, 0)) or c
        end
        self._chunks = padded

        local style = th.mgr.border_style
        self._frame = { area = area, chunks = chunks, split = split, style = style }

        local base = { ui.Border(ui.Edge.ALL):area(area):type(border_type):style(style) }
        if not deferred then
            for _, e in ipairs(frame_joins(self._frame)) do
                base[#base + 1] = e
            end
        end
        self._base = ya.list_merge(self._base or {}, base)

        old_build(self, ...)
    end

    -- `_base` is drawn before the children, so a plugin owning the region below
    -- the panes paints its own box - corners, colour and all - over the seam.
    -- Drawing the joins here instead settles the frame after everyone else, and
    -- is also the only point where the children can be asked where they are.
    if deferred then
        Tab.redraw = function(self, ...)
            local elements = old_redraw(self, ...)
            if not self._frame then
                return elements
            end
            return ya.list_merge(elements, frame_joins(self._frame, self._children or {}))
        end
    end
end

return { setup = setup }
