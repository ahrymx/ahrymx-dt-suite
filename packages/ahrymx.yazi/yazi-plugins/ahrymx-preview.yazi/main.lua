--- @since 26.5.6
--- @sync entry

-- nil when inactive; holds the layout state when active.
local pv = nil
local saved = {}

-- Vertical split between the file list and the preview below it.
local ratio = { list = 1, preview = 1 }

-- Minimal component: renders static elements. Needs _id/_area for ui.redraw().
local Overlay = {}
function Overlay:new(id, area, elements)
    return setmetatable({ _id = id, _area = area, _elements = elements or {} }, { __index = self })
end

function Overlay:reflow() return {} end

function Overlay:redraw() return self._elements end

-- Polyfill: Marker lacks reflow(), which crashes Tab:reflow() on resize.
if not Marker.reflow then
    Marker.reflow = function() return {} end
end

-- Keep the user's parent:current proportion, but let them share the whole row
-- now that the preview no longer sits beside them.
local function parent_ratio()
    local ok, r = pcall(function() return rt.mgr.ratio end)
    if ok and type(r) == "table" and tonumber(r.parent) and tonumber(r.current) then
        return r.parent, r.parent + r.current
    end
    return 1, 5
end

local function apply_patch()
    Tab.layout = function(self)
        local vsplit = ui.Layout()
            :direction(ui.Layout.VERTICAL)
            :constraints({
                ui.Constraint.Fill(ratio.list),
                ui.Constraint.Fill(ratio.preview),
            })
            :split(self._area)

        pv.preview_area = vsplit[2]

        local p, all = parent_ratio()

        -- "parent" and "current" share the top half; the third slot (where the
        -- preview normally goes) is collapsed to zero width. Height stays
        -- non-zero so Folder::make's window size isn't clamped to 0.
        self._chunks = ui.Layout()
            :direction(ui.Layout.HORIZONTAL)
            :constraints({
                ui.Constraint.Ratio(p, all),
                ui.Constraint.Fill(1),
                ui.Constraint.Length(0),
            })
            :split(vsplit[1])
    end

    Tab.build = function(self, ...)
        saved.tab_build(self, ...)

        local c = self._chunks
        local pa = pv.preview_area

        self._children = {
            -- Inset horizontally like Yazi's own Tab:build does: without it a
            -- file row paints its background across the whole chunk, over the
            -- frame column on one side and the rail on the other. The vertical
            -- inset already came with the chunks.
            Parent:new(c[1]:pad(ui.Pad.x(1)), self._tab),
            Current:new(c[2]:pad(ui.Pad.x(1)), self._tab),

            Marker:new(c[1], self._tab.parent),
            Marker:new(c[2], self._tab.current),

            Rails:new(c, self._tab), -- draw a rail between "parent" and "current" panels

            Overlay:new("border", pa, { ui.Border(ui.Edge.ALL):area(pa) }),
            Preview:new(pa:pad(ui.Pad(1, 1, 1, 1)), self._tab),
        }
    end
end

local function activate()
    if pv then return end

    saved.tab_layout = Tab.layout
    saved.tab_build = Tab.build

    pv = {}
    apply_patch()

    ui.render()
    ya.emit("peek", { 0 })
end

local function deactivate()
    if not pv then return end

    Tab.layout = saved.tab_layout
    Tab.build = saved.tab_build
    pv = nil
    saved = {}

    ui.render()
    -- Different skip value first forces preview.reset(), which clears protocol
    -- images left on screen; then re-peek from the top.
    ya.emit("peek", { 99999 })
    ya.emit("peek", { 0 })
end

local function entry()
    if pv then deactivate() else activate() end
end

local function setup(_, opts)
    opts = opts or {}
    if type(opts.ratio) == "table" and tonumber(opts.ratio[1]) and tonumber(opts.ratio[2]) then
        ratio = { list = opts.ratio[1], preview = opts.ratio[2] }
    end
end

return { entry = entry, setup = setup }
