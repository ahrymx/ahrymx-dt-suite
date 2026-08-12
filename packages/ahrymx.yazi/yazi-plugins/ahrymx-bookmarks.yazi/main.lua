--- @since 26.5.6

-- ahrymx-bookmarks.yazi
--
-- One key, three things: bookmark where you are, remove one, or go to one.
-- Bookmarks are filed under categories you name as you go.
--
--   [b] bookmark this directory -> pick a category (or type a new one)
--   [u] unbookmark              -> category -> pick one, confirm, repeat
--   [g] go to bookmark          -> category -> pick one
--
-- The list lives in bookmarks.toml in your Yazi config directory, in the same
-- hand-editable shape custom-actions uses for actions.toml:
--
--   ["projects"]
--   "ahrymx.yazi" = "/home/you/Projects/ahrymx.yazi"

local KEY_POOL = "asdfghjklqwertyuiopzxcvbnm1234567890"
local HEADER = "# Managed by the ahrymx-bookmarks plugin.\n"
    .. "# One section per category; \"label\" = \"path\".\n"

--=============================================================================
-- Small helpers
--=============================================================================

local function notify(content, level)
    ya.notify {
        title   = "Bookmarks",
        content = content,
        level   = level or "info",
        timeout = level == "error" and 6 or 3.5,
    }
end

local function trim(s) return (tostring(s or ""):gsub("^%s+", ""):gsub("%s+$", "")) end

local function pad(s, n)
    s = tostring(s or "")
    return #s >= n and s or s .. string.rep(" ", n - #s)
end

local function truncate(s, n)
    s = tostring(s or "")
    return #s <= n and s or "…" .. s:sub(#s - n + 2)
end

local function getenv(name)
    local ok, v = pcall(os.getenv, name)
    return ok and v or nil
end

local function home() return getenv("HOME") or getenv("USERPROFILE") end

local function expand(path)
    local h = home()
    if h and path:sub(1, 1) == "~" then return h .. path:sub(2) end
    return path
end

-- Paths are long and mostly prefix; the interesting half is the tail.
local function shorten(path)
    local h = home()
    if h and path:sub(1, #h) == h then return "~" .. path:sub(#h + 1) end
    return path
end

local function basename(path)
    return (tostring(path):match("([^/\\]+)[/\\]*$")) or tostring(path)
end

local function parent(path)
    return (tostring(path):match("^(.*)[/\\][^/\\]+[/\\]*$")) or ""
end

local ESCAPES = { n = "\n", t = "\t", r = "\r", ["\\"] = "\\", ['"'] = '"' }

local function unquote(raw)
    raw = trim(raw)
    if raw:sub(1, 1) ~= '"' then return raw end

    local out, i = {}, 2
    while i <= #raw do
        local c = raw:sub(i, i)
        if c == "\\" then
            local n = raw:sub(i + 1, i + 1)
            out[#out + 1] = ESCAPES[n] or n
            i = i + 2
        elseif c == '"' then
            break
        else
            out[#out + 1] = c
            i = i + 1
        end
    end
    return table.concat(out)
end

local function quote(s)
    s = tostring(s or "")
        :gsub("\\", "\\\\")
        :gsub('"', '\\"')
        :gsub("\n", "\\n")
        :gsub("\t", "\\t")
        :gsub("\r", "")
    return '"' .. s .. '"'
end

-- Plugin args moved from `entry(self, args)` to `entry(self, job)` in 25.x.
local function first_arg(job)
    if type(job) ~= "table" then return nil end
    if type(job.args) == "table" then return job.args[1] end
    return job[1]
end

--=============================================================================
-- The sync side: `cx` and the plugin's settings only exist over there.
--=============================================================================

local get_cwd = ya.sync(function()
    return tostring(cx.active.current.cwd)
end)

local get_path = ya.sync(function(state)
    return state.bookmarks_path
end)

local function bookmarks_path()
    local custom = get_path()
    if custom and #custom > 0 then return expand(custom) end

    local dir = getenv("YAZI_CONFIG_HOME")
    if not dir or #dir == 0 then
        local xdg = getenv("XDG_CONFIG_HOME")
        if xdg and #xdg > 0 then
            dir = xdg .. "/yazi"
        else
            local h = home()
            dir = h and (h .. "/.config/yazi") or "."
        end
    end
    return dir .. "/bookmarks.toml"
end

--=============================================================================
-- Storage
--=============================================================================

local function by_category_then_label(a, b)
    if a.category ~= b.category then return a.category:lower() < b.category:lower() end
    return a.label:lower() < b.label:lower()
end

local function load_bookmarks(file)
    local f = io.open(file, "r")
    if not f then return {} end

    local out, category = {}, nil
    for line in f:lines() do
        if not line:match("^%s*#") and trim(line) ~= "" then
            local section = line:match("^%s*%[%s*(.-)%s*%]%s*$")
            if section then
                category = unquote(section)
            elseif category then
                -- Quoted key first, so a label containing "=" survives.
                local k, v = line:match('^%s*("[^"]*")%s*=%s*(.+)$')
                if not k then k, v = line:match("^%s*([^=%s][^=]-)%s*=%s*(.+)$") end
                if k then
                    out[#out + 1] = { category = category, label = unquote(k), path = unquote(v) }
                end
            end
        end
    end

    f:close()
    table.sort(out, by_category_then_label)
    return out
end

-- Rewritten whole, which normalises formatting and drops comments — the price
-- of being editable from inside Yazi.
local function save_bookmarks(file, list)
    table.sort(list, by_category_then_label)

    local f, err = io.open(file, "w")
    if not f then return false, err end

    f:write(HEADER)
    local current
    for _, b in ipairs(list) do
        if b.category ~= current then
            current = b.category
            f:write("\n[", quote(current), "]\n")
        end
        f:write(quote(b.label), " = ", quote(b.path), "\n")
    end

    f:close()
    return true
end

-- A bookmarked directory can be renamed or deleted from outside Yazi. fs.cha is
-- the right way to ask; io.open covers builds where it isn't there. Either can
-- be wrong about an odd path, so a bookmark is only ever marked, never dropped.
local function exists(path)
    local ok, cha = pcall(function() return fs.cha(Url(path)) end)
    if ok then return cha ~= nil end

    local f = io.open(path, "r")
    if f then
        f:close()
        return true
    end
    return false
end

local function categories_of(list)
    local seen, out = {}, {}
    for _, b in ipairs(list) do
        if not seen[b.category] then
            seen[b.category] = true
            out[#out + 1] = b.category
        end
    end
    table.sort(out, function(a, b) return a:lower() < b:lower() end)
    return out
end

local function in_category(list, category)
    local out = {}
    for _, b in ipairs(list) do
        if b.category == category then out[#out + 1] = b end
    end
    return out
end

--=============================================================================
-- Prompts
--=============================================================================

-- ya.input has drifted twice: `position` became `pos`, and the return went from
-- (value, event) to a receiver you :recv(). custom-actions carries the same
-- shim; probing both keeps this plugin standalone.
local INPUT_POS_KEY = nil

local function ask(title, value)
    local order = INPUT_POS_KEY and { INPUT_POS_KEY } or { "pos", "position" }
    local a, b, last_err

    for _, key in ipairs(order) do
        local ok, r1, r2 = pcall(function()
            local o = { title = title, value = value }
            o[key] = { "center", w = 50 }
            return ya.input(o)
        end)
        if ok then
            INPUT_POS_KEY, a, b, last_err = key, r1, r2, nil
            break
        end
        last_err = r1
    end

    if last_err then
        notify("ya.input failed: " .. tostring(last_err), "error")
        return nil
    end
    if a == nil then return nil end

    if type(a) == "string" then
        if b ~= nil and b ~= 1 then return nil end
        return a
    end

    local ok, got, event = pcall(function() return a:recv() end)
    if not ok then
        notify("ya.input receiver failed: " .. tostring(got), "error")
        return nil
    end
    if event ~= nil and event ~= 1 then return nil end
    return got
end

local function confirm(title, body)
    local ok, yes = pcall(ya.confirm, {
        pos   = { "center", w = 60, h = 10 },
        title = title,
        body  = body,
    })
    if not ok then
        notify("ya.confirm failed: " .. tostring(yes), "error")
        return false
    end
    return yes and true or false
end

--=============================================================================
-- Menus
--=============================================================================

-- One accelerator per row: the key you pinned, else the first free letter of
-- the label, else the next from the pool. Deterministic for a given menu.
local function assign_keys(rows)
    local used = {}
    for _, row in ipairs(rows) do
        if type(row.on) == "string" and row.on ~= "" and not used[row.on] then
            used[row.on], row.key = true, row.on
        end
    end

    for _, row in ipairs(rows) do
        local c = row.key or tostring(row.desc):lower():match("%a")
        if c and not used[c] then
            used[c], row.key = true, c
        end
    end

    local i = 1
    for _, row in ipairs(rows) do
        while not row.key and i <= #KEY_POOL do
            local c = KEY_POOL:sub(i, i)
            i = i + 1
            if not used[c] then used[c], row.key = true, c end
        end
    end

    local out = {}
    for _, row in ipairs(rows) do
        if row.key then out[#out + 1] = row end
    end
    return out
end

-- Returns the chosen row, or nil on Esc — which every caller reads as "back".
local function pick(rows)
    local cands = {}
    for i, row in ipairs(rows) do
        cands[i] = { on = row.key, desc = string.format("[%s] %s", row.key, row.desc) }
    end

    local ok, idx = pcall(ya.which, { cands = cands })
    if not ok then
        notify("ya.which failed: " .. tostring(idx), "error")
        return nil
    end
    return idx and rows[idx] or nil
end

local function pick_category(list, allow_new)
    local rows = {}
    for _, category in ipairs(categories_of(list)) do
        local n = #in_category(list, category)
        rows[#rows + 1] = {
            desc = string.format("%s%d", pad(category, 20), n),
            category = category,
        }
    end

    if allow_new then
        rows[#rows + 1] = { on = "n", desc = "New category…", new = true }
    end
    if #rows == 0 then
        notify("No bookmarks yet — [b] here first")
        return nil
    end

    local row = pick(assign_keys(rows))
    if not row then return nil end
    if not row.new then return row.category end

    local name = trim(ask("New category") or "")
    return name ~= "" and name or nil
end

local function pick_bookmark(list, category)
    local rows = {}
    for _, b in ipairs(in_category(list, category)) do
        rows[#rows + 1] = {
            desc = (exists(b.path) and "  " or "✕ ") .. pad(b.label, 22) .. truncate(shorten(b.path), 44),
            bookmark = b,
        }
    end
    if #rows == 0 then return nil end

    local row = pick(assign_keys(rows))
    return row and row.bookmark or nil
end

--=============================================================================
-- The three things it does
--=============================================================================

local function add(file)
    local cwd = get_cwd()
    if not cwd or cwd == "" then
        return notify("No current directory", "warn")
    end

    local list = load_bookmarks(file)
    local category = pick_category(list, true)
    if not category then return end

    for _, b in ipairs(list) do
        if b.category == category and b.path == cwd then
            return notify(string.format("Already bookmarked in %s as %s", category, b.label))
        end
    end

    -- Two directories can share a name, so a clash keeps its parent for company.
    local label = basename(cwd)
    for _, b in ipairs(list) do
        if b.category == category and b.label == label then
            label = string.format("%s (%s)", label, basename(parent(cwd)))
            break
        end
    end

    list[#list + 1] = { category = category, label = label, path = cwd }

    local ok, err = save_bookmarks(file, list)
    if not ok then
        return notify(string.format("Could not write %s: %s", file, tostring(err)), "error")
    end
    notify(string.format("Bookmarked %s in %s", label, category))
end

local function remove(file)
    local list = load_bookmarks(file)
    if #list == 0 then
        return notify("No bookmarks yet")
    end

    local category = pick_category(list, false)
    if not category then return end

    -- Stays open: deleting several in one visit is the common case. Esc leaves.
    while true do
        local victim = pick_bookmark(list, category)
        if not victim then return end

        if confirm("Delete bookmark?", string.format("%s\n%s", victim.label, shorten(victim.path))) then
            for i, b in ipairs(list) do
                if b == victim then
                    table.remove(list, i)
                    break
                end
            end

            local ok, err = save_bookmarks(file, list)
            if not ok then
                return notify(string.format("Could not write %s: %s", file, tostring(err)), "error")
            end
            notify(string.format("Removed %s", victim.label))

            if #in_category(list, category) == 0 then
                return -- nothing left in here to delete
            end
        end
    end
end

local function rename(file)
    local list = load_bookmarks(file)
    if #list == 0 then
        return notify("No bookmarks yet")
    end

    local category = pick_category(list, false)
    if not category then return end

    local chosen = pick_bookmark(list, category)
    if not chosen then return end

    local label = trim(ask("Rename bookmark", chosen.label) or "")
    if label == "" or label == chosen.label then return end

    for _, b in ipairs(list) do
        if b ~= chosen and b.category == category and b.label == label then
            return notify(string.format("%s already uses that name in %s", b.label, category), "warn")
        end
    end

    chosen.label = label

    local ok, err = save_bookmarks(file, list)
    if not ok then
        return notify(string.format("Could not write %s: %s", file, tostring(err)), "error")
    end
    notify(string.format("Renamed to %s", label))
end

local function goto_(file)
    local list = load_bookmarks(file)
    if #list == 0 then
        return notify("No bookmarks yet")
    end

    local category = pick_category(list, false)
    if not category then return end

    local chosen = pick_bookmark(list, category)
    if not chosen then return end

    -- ya.mgr_emit/ya.manager_emit were later renamed to ya.emit.
    local emit = ya.mgr_emit or ya.manager_emit or ya.emit
    emit("cd", { chosen.path })
end

--=============================================================================
-- Entry point
--=============================================================================

local ACTIONS = { add = add, remove = remove, rename = rename, goto_ = goto_ }
local ALIASES = {
    b = "add", u = "remove", r = "rename", g = "goto_",
    bookmark = "add", unbookmark = "remove", go = "goto_", ["goto"] = "goto_",
}

return {
    setup = function(state, opts)
        state.bookmarks_path = opts and opts.bookmarks_path or nil
    end,

    -- `plugin ahrymx-bookmarks` opens the menu; `-- add`, `-- remove` and
    -- `-- go` skip straight to one of them, for a key of their own.
    entry = function(_, job)
        -- Without this boundary a Lua error inside a menu just closes it, which
        -- is impossible to tell apart from a cancelled prompt.
        local ok, err = pcall(function()
            local file = bookmarks_path()
            local arg = first_arg(job)

            if arg then
                local action = ACTIONS[ALIASES[tostring(arg)] or tostring(arg)]
                if not action then
                    return notify(string.format("No such action: %s", tostring(arg)), "warn")
                end
                return action(file)
            end

            local row = pick(assign_keys {
                { on = "b", desc = "Bookmark this directory", act = add },
                { on = "u", desc = "Unbookmark",              act = remove },
                { on = "r", desc = "Rename a bookmark",       act = rename },
                { on = "g", desc = "Go to bookmark",          act = goto_ },
            })
            if row then row.act(file) end
        end)

        if not ok then
            if ya.err then pcall(ya.err, "ahrymx-bookmarks: " .. tostring(err)) end
            notify(tostring(err), "error")
        end
    end,
}
