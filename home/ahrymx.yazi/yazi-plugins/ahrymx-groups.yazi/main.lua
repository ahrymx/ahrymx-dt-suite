--- @since 26.5.6

-- ahrymx-groups.yazi
--
-- One key opens a list of groups; a group opens its actions. Yazi's built-in
-- which-key already does this for prefixed keymaps, so this exists for the two
-- things it can't: a menu that stays up while you fire several actions, and
-- groups written as data in init.lua rather than a keymap.toml block per
-- action.
--
-- Purely additive. It defines no keys beyond the one you bind to it, and every
-- binding you already have keeps working.

local KEY_POOL = "asdfghjklqwertyuiopzxcvbnm1234567890"

-- ya.mgr_emit/ya.manager_emit were later renamed to ya.emit, same call shape
-- (command name, args table) — fall back across all three spellings.
local emit = ya.mgr_emit or ya.manager_emit or ya.emit

local function notify(content, level)
    ya.notify {
        title   = "Groups",
        content = content,
        level   = level or "info",
        timeout = level == "error" and 6 or 3.5,
    }
end

local function pad(s, n)
    s = tostring(s or "")
    return #s >= n and s or s .. string.rep(" ", n - #s)
end

-- Plugin args moved from `entry(self, args)` to `entry(self, job)` in 25.x.
local function first_arg(job)
    if type(job) ~= "table" then return nil end
    if type(job.args) == "table" then return job.args[1] end
    return job[1]
end

-- setup() runs in the sync VM and entry() in the async one, so the config only
-- reaches the menu through ya.sync, and only as plain values.
local get_config = ya.sync(function(state)
    return { groups = state.groups or {}, sticky = state.sticky ~= false }
end)

--=============================================================================
-- Command lines
--
-- Yazi parses the `run` string in keymap.toml for you; from Lua it doesn't, so
-- the same syntax is parsed here into the (name, args) pair ya.emit wants.
--=============================================================================

local HOME = os.getenv("HOME") or os.getenv("USERPROFILE")

-- Yazi expands `~` while reading keymap.toml; nothing expands it on the way
-- through ya.emit, so `cd ~/Projects` would land on a literal "~". Positional
-- arguments only — `--pattern=~foo` is not a path. gsub's replacement is a
-- function because a `%` in $HOME would otherwise be read as a capture.
local function expand(token)
    if not HOME or token:sub(1, 1) ~= "~" then return token end
    if token == "~" then return HOME end
    return (token:gsub("^~/", function() return HOME .. "/" end))
end

-- Whitespace-separated, quotes held together: --title="two words" is one token.
local function tokenize(line)
    local out, buf, quote = {}, nil, nil

    for i = 1, #line do
        local c = line:sub(i, i)
        if quote then
            if c == quote then quote = nil else buf = (buf or "") .. c end
        elseif c == '"' or c == "'" then
            quote, buf = c, buf or ""
        elseif c:match("%s") then
            if buf then out[#out + 1], buf = buf, nil end
        else
            buf = (buf or "") .. c
        end
    end

    if buf then out[#out + 1] = buf end
    return out
end

-- "sort mtime --reverse --dir-first" -> "sort", { "mtime", reverse = true, ... }
local function parse(line)
    local tokens = tokenize(line)
    local name = table.remove(tokens, 1)
    if not name then return nil end

    local args = {}
    for i, t in ipairs(tokens) do
        -- Everything past a bare `--` is the argument string of `plugin`.
        -- Whether the bridge wants it as a second positional or as an `args`
        -- option has moved between releases, and an option a command doesn't
        -- know is ignored rather than fatal, so pass it both ways.
        if t == "--" then
            local rest = table.concat(tokens, " ", i + 1)
            args[#args + 1], args.args = rest, rest
            break
        end

        local flag, value = t:match("^%-%-([^=]+)=(.*)$")
        if not flag then flag = t:match("^%-%-(.+)$") end

        if not flag then
            args[#args + 1] = expand(t)
        else
            value = value == nil and true or tonumber(value) or value
            -- Yazi spells options with hyphens, the Lua bridge with
            -- underscores. Same reasoning as above: set both, lose neither.
            args[flag] = value
            args[(flag:gsub("%-", "_"))] = value
        end
    end

    return name, args
end

--=============================================================================
-- Menus
--=============================================================================

-- One accelerator per row: the key you pinned, else the first free letter of
-- the label, else the next key from the pool. Deterministic for a given menu,
-- so a row keeps its key between openings.
local function assign_keys(rows)
    local used = {}
    for _, row in ipairs(rows) do
        -- Two rows pinning the same key would both answer to it; the second
        -- one falls through to the pool instead.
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
            if not used[c] then
                used[c], row.key = true, c
            end
        end
    end

    -- A row with no key can't be a candidate; better to say so than to render
    -- a menu that silently drops entries.
    local out = {}
    for _, row in ipairs(rows) do
        if row.key then out[#out + 1] = row end
    end
    if #out < #rows then
        notify(string.format("%d row(s) left without a key — the pool is full", #rows - #out), "warn")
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

--=============================================================================
-- Running
--=============================================================================

-- A row that invokes another plugin opens a menu of its own. A sticky group
-- would reopen underneath it and the two would fight over the popup, so a row
-- like that closes the group whatever the group's sticky setting says.
local function hands_off(run)
    for _, line in ipairs(run) do
        if line:match("^%s*plugin%s") then return true end
    end
    return false
end

local function run_row(row)
    for _, line in ipairs(row.run) do
        local name, args = parse(line)
        if not name then
            notify(string.format("Nothing to run in %q", row.desc), "warn")
        else
            emit(name, args)
        end
    end
end

-- "done" closes the whole menu, "back" returns to the group list.
local function open_group(group, sticky)
    local rows = {}
    for _, item in ipairs(group.items or {}) do
        local run = type(item.run) == "table" and item.run or { item.run }
        if type(run[1]) == "string" and run[1] ~= "" then
            rows[#rows + 1] = {
                on = item.on,
                desc = item.desc or run[1],
                run = run,
                hands_off = hands_off(run),
            }
        end
    end

    if #rows == 0 then
        notify(string.format("Group %q has no runnable items", group.label or "?"), "warn")
        return "back"
    end

    rows = assign_keys(rows)
    while true do
        local row = pick(rows)
        if not row then return "back" end

        run_row(row)
        if not sticky or row.hands_off then return "done" end
    end
end

local function sticky_of(group, default)
    if group.sticky == nil then return default end
    return group.sticky and true or false
end

local function find_group(groups, arg)
    arg = tostring(arg):lower()
    for _, g in ipairs(groups) do
        if type(g.on) == "string" and g.on:lower() == arg then return g end
    end
    for _, g in ipairs(groups) do
        if type(g.label) == "string" and g.label:lower() == arg then return g end
    end
end

--=============================================================================
-- Entry point
--=============================================================================

return {
    setup = function(state, opts)
        opts = opts or {}
        state.groups = type(opts.groups) == "table" and opts.groups or {}
        state.sticky = opts.sticky ~= false -- sticky unless asked otherwise
    end,

    -- `plugin ahrymx-groups` opens the group list; `plugin ahrymx-groups -- v`
    -- opens that group directly, for a group worth a key of its own.
    entry = function(_, job)
        -- Without this boundary a Lua error inside a menu just closes it, which
        -- is impossible to tell apart from a cancelled prompt.
        local ok, err = pcall(function()
            local cfg = get_config()
            if #cfg.groups == 0 then
                return notify("No groups configured — see the README for the setup() shape", "warn")
            end

            local arg = first_arg(job)
            if arg then
                local group = find_group(cfg.groups, arg)
                if not group then
                    return notify(string.format("No group matches %q", tostring(arg)), "warn")
                end
                return open_group(group, sticky_of(group, cfg.sticky))
            end

            local rows = {}
            for i, group in ipairs(cfg.groups) do
                rows[i] = {
                    on = group.on,
                    desc = pad(group.label or ("Group " .. i), 14) .. (group.hint or ""),
                    group = group,
                }
            end
            rows = assign_keys(rows)

            while true do
                local row = pick(rows)
                if not row then return end
                if open_group(row.group, sticky_of(row.group, cfg.sticky)) == "done" then
                    return
                end
            end
        end)

        if not ok then
            if ya.err then pcall(ya.err, "ahrymx-groups: " .. tostring(err)) end
            notify(tostring(err), "error")
        end
    end,
}
