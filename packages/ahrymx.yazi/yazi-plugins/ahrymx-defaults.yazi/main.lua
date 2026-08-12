--- @since 26.5.6

-- ahrymx-defaults.yazi
--
-- Pick which installed application opens a file type, through the same XDG
-- database Yazi already goes through: `xdg-mime default` writes the choice into
-- mimeapps.list, xdg-open honours it, and xdg-open is what Yazi's default
-- opener runs. So the change lands without editing yazi.toml at all.
--
--   [s] set the default for the hovered file's type, from the apps registered
--       for it
--   [a] ... from every installed application instead
--   [y] export a Yazi opener block covering every default you've set, for the
--       cases xdg-open can't express — a TUI editor needing `block = true`
--
-- Linux/XDG only. xdg-mime can query and set but cannot enumerate, so the app
-- list is read from the freedesktop mimeinfo.cache and .desktop files.

local KEY_POOL = "asdfghjklqwertyuiopzxcvbnm1234567890"

--=============================================================================
-- Small helpers
--=============================================================================

local function notify(content, level)
    ya.notify {
        title   = "Defaults",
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
    return #s <= n and s or s:sub(1, n - 1) .. "…"
end

local function getenv(name)
    local ok, v = pcall(os.getenv, name)
    return ok and v or nil
end

local function home() return getenv("HOME") or getenv("USERPROFILE") end

-- Breadcrumbs.
--
-- A task that never returns prints nothing, holds no process and shows only as
-- a line in the quit dialog, so the only way to see where it stopped is for it
-- to say so on the way past. The last line is the call that didn't come back.
--
-- Off unless asked for: AHRYMX_TRACE=1 yazi.
local TRACE = getenv("AHRYMX_TRACE") == "1"

-- Deliberately a constant, not built from XDG_RUNTIME_DIR. A diagnostic whose
-- location depends on the environment resolving the same way for the plugin
-- and for whoever reads it tells you nothing when the file turns out to be
-- missing — which is the case you write it for.
local trace_to = "/tmp/ahrymx-defaults.trace"

-- Kept whole in memory as well as on disk, so the fallback below can rewrite
-- the file from the beginning rather than lose everything before it.
local trace_lines = {}

-- Two ways out, because the first one is on trial here: this plugin reads
-- .desktop files through io, and if io isn't what I assume in Yazi's Lua then
-- an io-based trace would be silent for exactly the reason the plugin is
-- broken. fs.write is Yazi's own, and shares nothing with it.
local function trace(msg)
    if not TRACE then return end

    local ok, now = pcall(os.time)
    trace_lines[#trace_lines + 1] = string.format("%s  %s", ok and tostring(now) or "?", msg)

    -- Both returns matter: pcall says the call didn't throw, the inner value
    -- says it actually wrote something.
    local ran, wrote = pcall(function()
        local f = io.open(trace_to, "a")
        if not f then return false end
        f:write(trace_lines[#trace_lines] .. "\n")
        f:close()
        return true
    end)
    if ran and wrote then return end

    pcall(function()
        fs.write(Url(trace_to), table.concat(trace_lines, "\n") .. "\n")
    end)
end

-- Written when the module is first required, which for this plugin is the first
-- time it's invoked — no file at all means the invocation never reached Lua.
--
-- The census is the point: if io or os is nil here, that alone explains a menu
-- that never opens and a task that never ends, and it's a rewrite onto Yazi's
-- fs API rather than a bug to find.
trace(string.format("== load  io=%s os=%s fs=%s Command=%s ya=%s",
    type(io), type(os), type(fs), type(Command), type(ya)))
trace(string.format("== load  HOME=%s XDG_RUNTIME_DIR=%s",
    tostring(getenv("HOME")), tostring(getenv("XDG_RUNTIME_DIR"))))

-- Plugin args moved from `entry(self, args)` to `entry(self, job)` in 25.x.
local function first_arg(job)
    if type(job) ~= "table" then return nil end
    if type(job.args) == "table" then return job.args[1] end
    return job[1]
end

local get_hovered_sync = ya.sync(function()
    local h = cx.active.current.hovered
    return h and tostring(h.url) or nil
end)

-- Wrapped rather than traced inside: a ya.sync body runs in the other VM, and
-- the question is whether the round trip comes back at all.
local function get_hovered()
    trace("sync hovered ->")
    local path = get_hovered_sync()
    trace("sync hovered <- " .. tostring(path))
    return path
end

--=============================================================================
-- Shelling out
--
-- Yazi runs a plugin as a task, and that task lives until its entry returns —
-- so a child process that never exits is a menu that never closes and a "quit
-- anyway?" prompt on the way out. Four ways that happens, all closed off here:
--
--   stdin   Yazi holds the terminal in raw mode. A child that reads from it
--           blocks forever and swallows the keystrokes meant for the menu.
--   stderr  Inherited, it scribbles over the TUI.
--   time    Anything can wedge. `timeout` means it wedges for five seconds
--           rather than until you quit.
--   pipes   Reading one waits for end-of-file, not for the command — so a
--           helper left running behind xdg-mime holds it open past the
--           timeout. Output goes to a file instead; see sh() below.
--=============================================================================

local TIMEOUT = 5

local function shquote(s)
    return "'" .. tostring(s):gsub("'", "'\\''") .. "'"
end

local function tmp_path()
    local base = getenv("XDG_RUNTIME_DIR") or getenv("TMPDIR") or "/tmp"
    return string.format("%s/ahrymx-defaults.%d.%d", base, os.time(), math.random(0, 999999))
end

-- `timeout` is coreutils and effectively always present, but a system without
-- it should still work rather than silently return nothing from every call.
local function guarded(cmd, out)
    return string.format(
        "if command -v timeout >/dev/null 2>&1; then timeout %d %s; else %s; fi >%s 2>/dev/null </dev/null",
        TIMEOUT, cmd, cmd, shquote(out))
end

-- Output goes to a file, not through a pipe. Reading a pipe waits for
-- end-of-file, which is not the same thing as waiting for the command: any
-- helper xdg-mime leaves running behind it — a dbus launcher, a portal —
-- inherits the write end and holds it open long after `timeout` has killed
-- everything `timeout` can see, and the read never returns. That is the shape
-- of a task that outlives its menu. A file has no writer to wait on, and
-- `wait` only ever waits on the `sh` we started ourselves.
local function sh(cmd)
    local out = tmp_path()

    trace("spawn -> " .. cmd)
    local ok, child = pcall(function()
        return Command("sh"):arg("-c"):arg(guarded(cmd, out)):spawn()
    end)
    if not ok or not child then
        trace("spawn !! " .. tostring(child))
        notify("Command failed: " .. tostring(child), "error")
        return nil
    end

    trace("wait  -> " .. cmd)
    pcall(function() return child:wait() end)
    trace("wait  <- " .. cmd)

    local f = io.open(out, "r")
    if not f then return nil end
    local text = f:read("*a")
    f:close()
    pcall(os.remove, out)
    return text
end

local function sh_line(script)
    return trim((sh(script) or ""):match("^[^\n]*") or "")
end

--=============================================================================
-- The freedesktop side
--=============================================================================

-- Every applications/ directory, most specific first.
local function app_dirs()
    local seen, dirs = {}, {}
    local function add(dir)
        if dir and #dir > 0 and not seen[dir] then
            seen[dir] = true
            dirs[#dirs + 1] = dir .. "/applications"
        end
    end

    local h = home()
    add(getenv("XDG_DATA_HOME") or (h and h .. "/.local/share"))
    for d in (getenv("XDG_DATA_DIRS") or "/usr/local/share:/usr/share"):gmatch("[^:]+") do
        add(d)
    end
    -- Flatpak exports aren't reliably on XDG_DATA_DIRS.
    add("/var/lib/flatpak/exports/share")
    if h then add(h .. "/.local/share/flatpak/exports/share") end

    return dirs
end

-- Yazi's own directory read, so listing costs no process at all. `ls` is only
-- the fallback for a build without fs.read_dir.
local function read_dir(dir)
    local names = {}

    local ok, files = pcall(function() return fs.read_dir(Url(dir), {}) end)
    if ok and files then
        for _, f in ipairs(files) do
            local name = f.name or (f.url and f.url.name)
            if name then names[#names + 1] = tostring(name) end
        end
        return names
    end

    for name in (sh("ls -1 " .. shquote(dir)) or ""):gmatch("[^\n]+") do
        names[#names + 1] = name
    end
    return names
end

-- id -> path, built once. The alternative — probing each id against every
-- applications/ directory — is a dozen io.opens per app across ~800 apps on a
-- desktop, seconds of work before the menu draws. Nothing times that out,
-- because none of it is a process; it just looks like a hang.
local index

local function desktop_index()
    if index then return index end

    index = {}
    for _, dir in ipairs(app_dirs()) do
        for _, name in ipairs(read_dir(dir)) do
            -- First directory wins: app_dirs() is most-specific first.
            if name:match("%.desktop$") and not index[name] then
                index[name] = dir .. "/" .. name
            end
        end
    end
    return index
end

local function desktop_path(id)
    local hit = desktop_index()[id]
    if hit then return hit end

    -- Only an id a cache named but no listing contained gets this far:
    -- "kde4-okular.desktop" is stored as "kde4/okular.desktop", a level down.
    if not id:find("%-") then return nil end

    local nested = (id:gsub("%-", "/", 1))
    for _, dir in ipairs(app_dirs()) do
        local f = io.open(dir .. "/" .. nested, "r")
        if f then
            f:close()
            return dir .. "/" .. nested
        end
    end
end

local entries = {}

local function read_entry(id)
    local path = desktop_path(id)
    if not path then return nil end

    local f = io.open(path, "r")
    if not f then return nil end

    local entry = { id = id, name = (id:gsub("%.desktop$", "")), exec = "", terminal = false }
    local inside = false

    for line in f:lines() do
        local section = line:match("^%s*%[(.-)%]%s*$")
        if section then
            inside = section == "Desktop Entry"
        elseif inside then
            -- Localised keys look like Name[de]=, and are not the key we want.
            local k, v = line:match("^([%w%-%[%]_]+)%s*=%s*(.*)$")
            if k == "Name" then
                entry.name = trim(v)
            elseif k == "Exec" then
                entry.exec = trim(v)
            elseif k == "Terminal" then
                entry.terminal = trim(v) == "true"
            elseif k == "MimeType" then
                entry.mimes = trim(v)
            elseif (k == "NoDisplay" or k == "Hidden") and trim(v) == "true" then
                entry.hidden = true
            end
        end
    end

    f:close()
    return entry
end

-- Every menu reads the same entries two or three times over: once to list, once
-- to name the current default, once to export. Reading each file once per
-- invocation is the difference between a menu that appears and one you wait for.
local function desktop_entry(id)
    local hit = entries[id]
    if hit ~= nil then return hit or nil end

    local entry = read_entry(id)
    entries[id] = entry or false
    return entry
end

local function all_apps()
    local ids = {}
    for id in pairs(desktop_index()) do
        ids[#ids + 1] = id
    end
    table.sort(ids)
    return ids
end

-- Applications registered for a type, in the order the caches list them.
local function handlers_for(mime)
    local seen, ids = {}, {}
    for _, dir in ipairs(app_dirs()) do
        local f = io.open(dir .. "/mimeinfo.cache", "r")
        if f then
            for line in f:lines() do
                local key, list = line:match("^([^=]+)=(.*)$")
                if key == mime then
                    -- A separate local, not `id = trim(id)`: in Lua 5.4 the
                    -- control variable of a generic for is const, and assigning
                    -- to it is a compile error that takes the whole module with
                    -- it — not a runtime error in this function.
                    for raw in list:gmatch("[^;]+") do
                        local id = trim(raw)
                        if #id > 0 and not seen[id] then
                            seen[id] = true
                            ids[#ids + 1] = id
                        end
                    end
                end
            end
            f:close()
        end
    end

    if #ids > 0 then return ids end

    -- mimeinfo.cache is written by update-desktop-database and isn't always
    -- there — a container, a fresh install, a directory nobody has indexed.
    -- The same information is in each .desktop, just slower to reach.
    for _, id in ipairs(all_apps()) do
        local entry = desktop_entry(id)
        if entry and not entry.hidden and entry.mimes then
            for m in entry.mimes:gmatch("[^;]+") do
                if trim(m) == mime and not seen[id] then
                    seen[id] = true
                    ids[#ids + 1] = id
                    break
                end
            end
        end
    end
    return ids
end

local function mime_of(path)
    -- Comes back as "text/plain" or occasionally "text/plain; charset=utf-8".
    local out = sh_line("xdg-mime query filetype " .. shquote(path))
    return trim((out:gsub(";.*$", "")))
end

local function default_for(mime)
    local id = sh_line("xdg-mime query default " .. shquote(mime))
    return #id > 0 and id or nil
end

local function set_default(mime, id)
    -- Nothing wanted from its stdout, and discarding it means a helper that
    -- daemonises behind xdg-mime can't hold the pipe open after it exits.
    sh(string.format("xdg-mime default %s %s >/dev/null", shquote(id), shquote(mime)))
    -- Trust the database, not the exit status: re-read what it now says.
    return default_for(mime) == id
end

--=============================================================================
-- Menus
--=============================================================================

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
    if #out < #rows then
        notify(string.format("%d app(s) past the end of the key pool — narrow the list", #rows - #out), "warn")
    end
    return out
end

local function pick(rows)
    local cands = {}
    for i, row in ipairs(rows) do
        cands[i] = { on = row.key, desc = string.format("[%s] %s", row.key, row.desc) }
    end

    trace(string.format("which -> %d cand(s)", #cands))
    local ok, idx = pcall(ya.which, { cands = cands })
    trace(string.format("which <- ok=%s idx=%s", tostring(ok), tostring(idx)))

    if not ok then
        notify("ya.which failed: " .. tostring(idx), "error")
        return nil
    end
    return idx and rows[idx] or nil
end

-- Build the app menu out of desktop ids, current default marked and first.
local function pick_app(ids, current)
    local rows, seen = {}, {}
    for _, id in ipairs(ids) do
        local entry = desktop_entry(id)
        if entry and not entry.hidden and not seen[id] then
            seen[id] = true
            rows[#rows + 1] = {
                sort = (id == current and 0 or 1),
                name = entry.name,
                desc = string.format("%s%s%s",
                    pad(truncate(entry.name, 28), 30),
                    pad(id == current and "current" or "", 9),
                    truncate(entry.exec, 34)),
                entry = entry,
            }
        end
    end

    if #rows == 0 then
        notify("No applications found for that type — try [a] for every installed app", "warn")
        return nil
    end

    table.sort(rows, function(a, b)
        if a.sort ~= b.sort then return a.sort < b.sort end
        return a.name:lower() < b.name:lower()
    end)

    local row = pick(assign_keys(rows))
    return row and row.entry or nil
end

--=============================================================================
-- Actions
--=============================================================================

local function choose(mime, ids)
    local current = default_for(mime)
    local entry = pick_app(ids, current)
    if not entry then return end

    if set_default(mime, entry.id) then
        notify(string.format("%s now opens with %s", mime, entry.name))
    else
        notify(string.format("xdg-mime did not take %s for %s", entry.id, mime), "error")
    end
end

-- The menu has already asked xdg-mime what this file is; passing that answer
-- back in saves asking twice, and every spawn is a chance to hang.
local function set_for_hovered(all, known)
    local mime = known
    if not mime or mime == "" then
        local path = get_hovered()
        if not path then
            return notify("Nothing hovered", "warn")
        end
        mime = mime_of(path)
    end

    if mime == "" then
        return notify("xdg-mime could not identify that file — is xdg-utils installed?", "error")
    end

    choose(mime, all and all_apps() or handlers_for(mime))
end

--=============================================================================
-- Export
--
-- Reads back the defaults you've set — mimeapps.list is the record of exactly
-- those — and writes them as a Yazi opener block. Regenerated whole every time,
-- so the file is always a single valid document.
--=============================================================================

local function yazi_config_dir()
    local dir = getenv("YAZI_CONFIG_HOME")
    if dir and #dir > 0 then return dir end

    local xdg = getenv("XDG_CONFIG_HOME")
    if xdg and #xdg > 0 then return xdg .. "/yazi" end

    local h = home()
    return h and (h .. "/.config/yazi") or "."
end

local function chosen_defaults()
    local out, seen = {}, {}
    local h = home()
    local files = {
        (getenv("XDG_CONFIG_HOME") or (h and h .. "/.config")) .. "/mimeapps.list",
        (getenv("XDG_DATA_HOME") or (h and h .. "/.local/share")) .. "/applications/mimeapps.list",
    }

    for _, file in ipairs(files) do
        local f = io.open(file, "r")
        if f then
            local inside = false
            for line in f:lines() do
                local section = line:match("^%s*%[(.-)%]%s*$")
                if section then
                    inside = section == "Default Applications"
                elseif inside then
                    local mime, ids = line:match("^%s*([^=%s]+)%s*=%s*(.+)$")
                    if mime and not seen[mime] then
                        local id = trim((ids:gsub(";.*$", "")))
                        if #id > 0 then
                            seen[mime] = true
                            out[#out + 1] = { mime = mime, id = id }
                        end
                    end
                end
            end
            f:close()
        end
    end

    table.sort(out, function(a, b) return a.mime < b.mime end)
    return out
end

-- .desktop field codes become Yazi's placeholders; the rest are dropped.
local function to_run(exec)
    local run = trim(exec
        :gsub("%%[fu]", '"$0"')
        :gsub("%%[FU]", '"$@"')
        :gsub("%%[cikdDnNvm]", ""))
    -- Plain search, so the needle is a literal: "%$0" here would look for a
    -- percent sign, never match, and append a second "$@" to every line.
    if not run:find("$0", 1, true) and not run:find("$@", 1, true) then
        run = run .. ' "$@"'
    end
    return run
end

local function opener_name(mime)
    return (mime:gsub("[^%w]", "_"))
end

local function export()
    local defaults = chosen_defaults()
    if #defaults == 0 then
        return notify("No defaults set yet — [s] one first", "warn")
    end

    local openers, rules, count = {}, {}, 0
    for _, d in ipairs(defaults) do
        local entry = desktop_entry(d.id)
        if entry and entry.exec ~= "" then
            local name = opener_name(d.mime)
            count = count + 1
            openers[#openers + 1] = string.format(
                "%s = [\n  { run = '%s', desc = %q, %s = true },\n]",
                name, to_run(entry.exec), entry.name,
                entry.terminal and "block" or "orphan")
            rules[#rules + 1] = string.format("  { mime = %q, use = [ %q ] },", d.mime, name)
        end
    end

    if count == 0 then
        return notify("None of your defaults resolved to a .desktop file", "warn")
    end

    local file = yazi_config_dir() .. "/openers.generated.toml"
    local f, err = io.open(file, "w")
    if not f then
        return notify(string.format("Could not write %s: %s", file, tostring(err)), "error")
    end

    f:write("# Generated by ahrymx-defaults from your XDG defaults.\n",
            "# Paste into yazi.toml. Regenerated whole each time — don't edit here.\n\n",
            "[opener]\n", table.concat(openers, "\n"), "\n\n",
            "[open]\nprepend_rules = [\n", table.concat(rules, "\n"), "\n]\n")
    f:close()

    notify(string.format("Wrote %d opener(s) to %s", count, file))
end

--=============================================================================
-- Entry point
--=============================================================================

return {
    setup = function() end,

    -- `plugin ahrymx-defaults` opens the menu; `-- set`, `-- all` and
    -- `-- export` skip straight to one.
    entry = function(_, job)
        -- Without this boundary a Lua error inside a menu just closes it, which
        -- is impossible to tell apart from a cancelled prompt.
        local ok, err = pcall(function()
            -- The Lua VM outlives a single invocation, so caches that make one
            -- menu fast would make the next one wrong: an app installed since
            -- would be missing from it. They live exactly one invocation.
            index, entries = nil, {}

            local arg = first_arg(job)
            trace("== entry -> " .. tostring(arg))
            if arg == "set" then return set_for_hovered(false) end
            if arg == "all" then return set_for_hovered(true) end
            if arg == "export" then return export() end
            if arg then
                return notify(string.format("No such action: %s", tostring(arg)), "warn")
            end

            -- The menu names the type it is about to change, and what opens it
            -- now: getting that wrong is the whole failure mode here.
            local path = get_hovered()
            local mime = path and mime_of(path) or ""
            local current = mime ~= "" and default_for(mime) or nil
            local entry = current and desktop_entry(current)
            local now = entry and entry.name or current or "nothing"

            local row = pick(assign_keys {
                {
                    on = "s",
                    desc = mime ~= ""
                        and string.format("Set default for %s (now: %s)", mime, now)
                        or "Set default for the hovered file (nothing hovered)",
                    act = function() set_for_hovered(false, mime) end,
                },
                { on = "a", desc = "Choose from every installed app", act = function() set_for_hovered(true, mime) end },
                { on = "y", desc = "Export a Yazi opener block", act = export },
            })
            if row then row.act() end
        end)

        -- Reached whether the body returned or threw. No matching line for an
        -- "== entry ->" means the task never got here, and never ended.
        trace("== entry <- ok=" .. tostring(ok))

        if not ok then
            if ya.err then pcall(ya.err, "ahrymx-defaults: " .. tostring(err)) end
            notify(tostring(err), "error")
        end
    end,
}
