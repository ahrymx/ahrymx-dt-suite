-- ~/.config/yazi/plugins/ahrymx-actions.yazi/main.lua
--
-- Context-aware, user-defined shell actions for Yazi.
--
-- Entry points:
--   plugin ahrymx-actions                -> nested browser (category -> command -> verb)
--   plugin ahrymx-actions -- context     -> flat, context-filtered dialogue
--   plugin ahrymx-actions -- edit-config -> open actions.toml directly in $EDITOR
--
-- Optional setup:
--   require("ahrymx-actions"):setup { actions_path = "~/.config/yazi/actions.toml" }
--
-- Targets Yazi 25.x; falls back gracefully to older API names.

--=============================================================================
-- Constants
--=============================================================================

-- Four categories, drawn wide enough that a typical action (convert, extract,
-- lint, open) belongs to exactly one. When you need something narrower — only
-- .mp4, only .py — use the per-action `ext` list, which overrides the category.
local CATEGORIES = {
	media = {
		-- images
		"png", "jpg", "jpeg", "webp", "gif", "svg", "bmp", "ico", "tiff",
		"avif", "heic", "raw", "cr2", "nef", "dng",
		-- video
		"mp4", "mkv", "avi", "webm", "mov", "flv", "wmv", "m4v", "mpg", "mpeg",
		-- audio
		"mp3", "flac", "wav", "ogg", "opus", "m4a", "aac", "wma",
	},
	docs = {
		"txt", "md", "rst", "org", "pdf", "epub", "mobi", "djvu",
		"doc", "docx", "odt", "rtf", "xls", "xlsx", "ods", "ppt", "pptx", "odp",
		"csv", "tsv", "json", "toml", "yaml", "yml", "xml", "ini", "conf",
		"cfg", "log",
	},
	code = {
		"sh", "bash", "zsh", "fish", "nu", "py", "lua", "js", "mjs", "ts",
		"jsx", "tsx", "rb", "pl", "php", "go", "rs", "c", "h", "cpp", "hpp",
		"java", "kt", "swift", "sql", "vim", "el", "hs", "scala", "dart",
		"bin", "exe", "appimage",
	},
	archive = {
		"zip", "tar", "gz", "bz2", "xz", "zst", "7z", "rar", "tgz",
		"tar.gz", "tar.bz2", "tar.xz", "tar.zst",
		"iso", "img", "dmg", "deb", "rpm", "flatpak", "pkg", "apk", "jar",
	},
}

-- Deterministic order for auto-detection and the category picker.
local CATEGORY_ORDER = { "media", "docs", "code", "archive" }

local CATEGORY_HINTS = {
	media   = "images, video, audio",
	docs    = "text, config, PDFs, office files",
	code    = "scripts, source files, executables",
	archive = "compressed files, disk images, packages",
}

-- Category names used by earlier versions of the config file.
local CATEGORY_ALIASES = {
	image = "media", video = "media", audio = "media",
	text = "docs", script = "code", binary = "code",
}

-- Top-level browse menu. Folder actions live with archives and packages, since
-- in practice they're the same job — compress it, extract it, measure it.
-- "recent" is a view over existing actions rather than a real category — see
-- choose_command's frecency branch — so it's listed first for fast access.
local BUCKETS = {
	{ id = "recent",  on = "r", label = "Recent",                hint = "actions you've run recently" },
	{ id = "media",   on = "m", label = "Media",                hint = "images, video, audio" },
	{ id = "docs",    on = "d", label = "Documents & text",     hint = "text, config, PDFs, office files" },
	{ id = "code",    on = "c", label = "Code & executables",   hint = "scripts, source files, binaries" },
	{ id = "archive", on = "a", label = "Archives & folders",   hint = "compressed files, packages, directories" },
	{ id = "any",     on = ".", label = "Anything",             hint = "actions with no file-type filter" },
}

-- `shell --confirm` means "skip the prompt and run", which is the opposite of
-- what "confirm" sounds like, so modes are named for what they actually do.
local MODES = {
	{ id = "prompt", on = "p", desc = "prompt — open Yazi's shell prompt, pre-filled and editable" },
	{ id = "run",    on = "r", desc = "run — execute immediately in the background" },
	{ id = "block",  on = "b", desc = "block — execute immediately, hand over the terminal (TUI apps)" },
	{ id = "orphan", on = "o", desc = "orphan — detach; keeps running after Yazi exits" },
}
local MODE_ALIASES = { confirm = "run", async = "run", [""] = "prompt" }

-- Menu accelerators are assigned automatically at render time — a command is
-- identified by its name, never by a key the user has to invent or remember.
-- "n" is held back for the "new action" row; "," and "." are held back in the
-- nested command list for prev/next page once a category outgrows one page.
local KEY_POOL = "asdfghjklqwertyuiopzxcvbnm1234567890"

local FIELDS = { "desc", "cmd", "mode", "category", "ext", "dir", "is_dir", "runs", "last_run" }

--=============================================================================
-- Small helpers
--=============================================================================

local function trim(s) return (tostring(s or ""):gsub("^%s+", ""):gsub("%s+$", "")) end

local function truncate(s, n)
	s = tostring(s or "")
	return #s <= n and s or s:sub(1, n - 1) .. "…"
end

local function pad(s, n)
	s = tostring(s or "")
	return #s >= n and s or s .. string.rep(" ", n - #s)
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

-- What a command is called in menus: its name, or the command itself if unnamed.
local function label_of(act)
	return act.desc ~= "" and act.desc or act.cmd
end

local function by_label(a, b)
	local la, lb = label_of(a):lower(), label_of(b):lower()
	if la == lb then return (a.id or "") < (b.id or "") end
	return la < lb
end

-- Section names in actions.toml are slugs derived from the command's name.
-- They're internal identifiers; nothing types them.
local function make_id(act, taken)
	local base = label_of(act):lower():gsub("[^%w]+", "-")
	base = base:gsub("^%-+", ""):gsub("%-+$", ""):sub(1, 32)
	if base == "" then base = "action" end

	local id, n = base, 2
	while taken[id] do
		id = base .. "-" .. n
		n = n + 1
	end
	return id
end

--=============================================================================
-- API compatibility shims
--=============================================================================

-- ya.mgr_emit/ya.manager_emit were later renamed to ya.emit, same call shape
-- (action name, opts table) — fall back across all three spellings.
local mgr_emit = ya.mgr_emit or ya.manager_emit or ya.emit

local function notify(content, level)
	ya.notify {
		title   = "Custom Actions",
		content = content,
		level   = level or "info",
		timeout = level == "error" and 6 or 3.5,
	}
end

-- ya.input has drifted across releases in two ways: the `position` option was
-- renamed to `pos`, and the return changed from `(value, event)` to a receiver
-- you call `:recv()` on. Both shapes are probed here, and failures are reported
-- rather than swallowed — a silent nil is indistinguishable from pressing Esc,
-- which is exactly what makes this hard to diagnose.
local INPUT_POS_KEY = nil

local function call_input(opts, key)
	local o = { title = opts.title, value = opts.value }
	o[key] = opts.pos
	return ya.input(o)
end

local function ask(opts)
	local order = INPUT_POS_KEY and { INPUT_POS_KEY } or { "pos", "position" }
	local a, b, last_err

	for _, key in ipairs(order) do
		local ok, r1, r2 = pcall(call_input, opts, key)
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

	-- Old shape: (value, event), where event 1 means confirmed.
	if type(a) == "string" then
		if b ~= nil and b ~= 1 then return nil end
		return a
	end

	-- New shape: a receiver. Index and call inside pcall — on some builds
	-- `a.recv` raises on access rather than returning nil.
	local ok, value, event = pcall(function() return a:recv() end)
	if not ok then
		notify("ya.input receiver failed: " .. tostring(value), "error")
		return nil
	end
	if event ~= nil and event ~= 1 then return nil end
	return value
end

-- Menu helper. `items` is an array of { on, desc, value }; returns the chosen
-- item's `value`, or nil on Esc — which every caller treats as "go back".
-- The keybind is bracketed onto every row's description here, once, so every
-- menu in the plugin gets it for free instead of each call site repeating it.
local function pick(items)
	local cands = {}
	for i, it in ipairs(items) do
		cands[i] = { on = it.on, desc = string.format("[%s] %s", it.on, it.desc) }
	end

	local ok, idx = pcall(ya.which, { cands = cands })
	if not ok then
		notify("ya.which failed: " .. tostring(idx), "error")
		return nil
	end
	if not idx or not items[idx] then return nil end

	local chosen = items[idx]
	return chosen.value ~= nil and chosen.value or chosen
end

-- Assign one accelerator per row: the first letter of the command's name where
-- that's free, otherwise the next unused key from the pool. Deterministic for a
-- given menu, so the same command keeps the same key between openings.
local function assign_keys(rows, reserved)
	local used = {}
	for k in pairs(reserved or {}) do used[k] = true end

	for _, row in ipairs(rows) do
		local c = row.label:lower():match("%a")
		if c and not used[c] then
			used[c], row.key = true, c
		end
	end

	local i = 1
	for _, row in ipairs(rows) do
		if not row.key then
			while i <= #KEY_POOL do
				local c = KEY_POOL:sub(i, i)
				i = i + 1
				if not used[c] then
					used[c], row.key = true, c
					break
				end
			end
		end
	end

	return rows
end

-- Plugin args moved from `entry(self, args)` to `entry(self, job)` in 25.x.
local function first_arg(job)
	if type(job) ~= "table" then return nil end
	if type(job.args) == "table" then return job.args[1] end
	return job[1]
end

--=============================================================================
-- Tab context (must happen inside ya.sync — `cx` does not exist in the async
-- VM where `entry` runs). Only plain Lua values may cross the boundary, so
-- Url/Cha userdata is flattened here.
--=============================================================================

local get_context = ya.sync(function()
	local tab = cx.active
	local ctx = { cwd = tostring(tab.current.cwd), hovered = nil, selected = {} }

	local h = tab.current.hovered
	if h then
		ctx.hovered = { name = h.name, is_dir = h.cha.is_dir }
	end

	-- tab.selected holds Urls, possibly from other directories. Resolve the
	-- ones in the current directory so we can inspect their type.
	local chosen = {}
	for _, url in pairs(tab.selected) do
		chosen[tostring(url)] = true
	end
	for _, file in ipairs(tab.current.files) do
		if chosen[tostring(file.url)] then
			ctx.selected[#ctx.selected + 1] = { name = file.name, is_dir = file.cha.is_dir }
		end
	end

	return ctx
end)

local get_settings = ya.sync(function(state)
	return { actions_path = state.actions_path }
end)

--=============================================================================
-- Config file: a deliberately small TOML subset, but a correct one.
--=============================================================================

local function config_path()
	local custom = get_settings().actions_path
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
	return dir .. "/actions.toml"
end

local ESCAPES = { n = "\n", t = "\t", r = "\r", ['"'] = '"', ["\\"] = "\\" }

local function unquote(raw)
	raw = trim(raw)
	local q = raw:sub(1, 1)

	if q == '"' then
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
	elseif q == "'" then
		return raw:match("^'(.-)'") or ""
	end

	return raw:gsub("%s*#.*$", "") -- bare value; strip trailing comment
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

-- Returns an array of actions (ordered by name) and an id -> action map.
local function load_actions(path)
	local f = io.open(path, "r")
	if not f then return {}, {} end

	local by_id, order = {}, {}
	local current

	for line in f:lines() do
		if not line:match("^%s*#") and trim(line) ~= "" then
			local section = line:match("^%s*%[%s*([^%[%]]-)%s*%]%s*$")
			if section then
				section = unquote(section)
				current = by_id[section]
				if current then
					for _, k in ipairs(FIELDS) do current[k] = "" end
				else
					current = { id = section }
					for _, k in ipairs(FIELDS) do current[k] = "" end
					by_id[section] = current
					order[#order + 1] = current
				end
			elseif current then
				local k, v = line:match("^%s*([%w_%-]+)%s*=%s*(.+)$")
				if k then current[k] = unquote(v) end
			end
		end
	end

	f:close()

	-- Map any pre-consolidation category names onto the current four.
	for _, act in ipairs(order) do
		act.category = CATEGORY_ALIASES[act.category] or act.category
	end

	table.sort(order, by_label)
	return order, by_id
end

local function serialize(act)
	local out = { string.format("[%s]", act.id) }
	for _, k in ipairs(FIELDS) do
		out[#out + 1] = string.format("%s = %s", k, quote(act[k] or ""))
	end
	return table.concat(out, "\n") .. "\n"
end

-- Appending keeps any comments and hand-formatting the user has in the file.
local function append_action(path, act)
	local f, err = io.open(path, "a")
	if not f then return false, err end
	f:write("\n", serialize(act))
	f:close()
	return true
end

-- Editing and deleting need a full rewrite, which normalises formatting and
-- drops comments. That's the trade-off for being able to edit in-app.
local function rewrite_actions(path, actions)
	local f, err = io.open(path, "w")
	if not f then return false, err end
	f:write("# Managed by the ahrymx-actions plugin.\n",
	        "# Placeholders: $0 = hovered file, $@ = selected files, $n = nth selected.\n")
	for _, act in ipairs(actions) do
		f:write("\n", serialize(act))
	end
	f:close()
	return true
end

--=============================================================================
-- Context matching
--=============================================================================

-- Suffix comparison, so compound extensions like "tar.gz" work.
local function has_ext(name, ext)
	name = name:lower()
	ext = ext:lower():gsub("^%.", "")
	if ext == "" then return false end
	return name:sub(-(#ext + 1)) == "." .. ext
end

local function detect_category(name)
	for _, cat in ipairs(CATEGORY_ORDER) do
		for _, e in ipairs(CATEGORIES[cat]) do
			if has_ext(name, e) then return cat end
		end
	end
	return ""
end

-- Same idea, but for a bare extension rather than a filename.
local function category_of_ext(ext)
	ext = trim(ext):lower():gsub("^%.", "")
	if ext == "" then return "" end
	for _, cat in ipairs(CATEGORY_ORDER) do
		for _, e in ipairs(CATEGORIES[cat]) do
			if e == ext then return cat end
		end
	end
	return ""
end

local function target_matches(act, target)
	if act.is_dir == "true" and not target.is_dir then return false end
	if act.is_dir == "false" and target.is_dir then return false end

	-- An explicit ext list overrides the category rather than being ANDed with
	-- it, so "category = image, ext = raf" behaves the way the prompt implies.
	if act.ext ~= "" then
		if target.is_dir then return false end
		for e in act.ext:gmatch("[^,]+") do
			if has_ext(target.name, trim(e)) then return true end
		end
		return false
	end

	local list = CATEGORIES[act.category]
	if list then
		if target.is_dir then return false end
		for _, e in ipairs(list) do
			if has_ext(target.name, e) then return true end
		end
		return false
	end

	return true
end

local function matches_context(act, ctx)
	if act.dir ~= "" and not ctx.cwd:find(expand(act.dir), 1, true) then
		return false
	end

	local targets = ctx.selected
	if #targets == 0 then
		if not ctx.hovered then
			-- Empty directory: only unconstrained actions make sense.
			return act.is_dir == "" and act.category == "" and act.ext == ""
		end
		targets = { ctx.hovered }
	end

	-- With a multi-selection, the action has to fit every selected item.
	for _, t in ipairs(targets) do
		if not target_matches(act, t) then return false end
	end
	return true
end

-- Which browse bucket an action lives in.
local function bucket_of(act)
	if CATEGORIES[act.category] then return act.category end
	if act.is_dir == "true" then return "archive" end

	-- Custom extension lists file themselves under whichever category their
	-- extensions belong to, so ext-only actions aren't stranded in a bucket of
	-- their own. Unrecognised extensions fall through to "Anything".
	if act.ext ~= "" then
		for e in act.ext:gmatch("[^,]+") do
			local cat = category_of_ext(e)
			if cat ~= "" then return cat end
		end
	end

	return "any"
end

--=============================================================================
-- Execution
--=============================================================================

-- Opens actions.toml directly in $EDITOR (or $VISUAL, or vi), for people who'd
-- rather hand-edit the registry than walk the in-app form. Reachable both as
-- `plugin ahrymx-actions -- edit-config` and as a row in the bucket picker.
local function open_editor(path)
	local safe = path:gsub("'", "'\\''")
	local cmd = string.format("${EDITOR:-${VISUAL:-vi}} '%s'", safe)
	mgr_emit("shell", { cmd, block = true, confirm = true })
end

-- Bumps an action's usage stats and persists them, so the "recent" bucket has
-- something to sort by. `act` is the same table reference stored in `actions`
-- (menus never copy action rows), so mutating it in place is enough.
local function record_run(path, actions, act)
	act.runs = tostring((tonumber(act.runs) or 0) + 1)
	act.last_run = tostring(os.time())

	local ok, err = rewrite_actions(path, actions)
	if not ok then
		notify("Could not record run in actions.toml: " .. tostring(err), "error")
	end
end

local function run_action(path, actions, act)
	local mode = MODE_ALIASES[act.mode] or act.mode
	local opts = { act.cmd }

	if mode == "block" then
		opts.block, opts.confirm = true, true
	elseif mode == "orphan" then
		opts.orphan, opts.confirm = true, true
	elseif mode == "run" then
		opts.confirm = true
	end
	-- "prompt" passes no flags, so Yazi shows its editable shell prompt.

	mgr_emit("shell", opts)
	record_run(path, actions, act)
end

--=============================================================================
-- Labels
--=============================================================================

local function constraints_of(act)
	local bits = {}
	if act.ext ~= "" then bits[#bits + 1] = act.ext
	elseif act.category ~= "" then bits[#bits + 1] = act.category end
	if act.is_dir == "true" then bits[#bits + 1] = "dirs"
	elseif act.is_dir == "false" then bits[#bits + 1] = "files" end
	if act.dir ~= "" then bits[#bits + 1] = "in " .. act.dir end
	return bits
end

-- `scoped` drops the constraints that are implied by the surrounding menu.
local function describe(act, scoped)
	local line = pad(truncate(label_of(act), 28), 28) .. "  " .. truncate(act.cmd, 34)

	if not scoped then
		local bits = constraints_of(act)
		if #bits > 0 then
			line = line .. string.format("  [%s]", table.concat(bits, ", "))
		end
	end
	return line
end

-- What to show in the command prompt's title so $0/$@ aren't abstract: the
-- actual hovered filename, or how many items a multi-selection covers.
local function cmd_placeholder_hint(ctx)
	if #ctx.selected > 1 then
		return string.format("$@ = %d selected", #ctx.selected)
	elseif ctx.hovered then
		return string.format('$0 = "%s"', truncate(ctx.hovered.name, 28))
	end
	return nil
end

-- Turn a list of actions into pick() items with accelerators attached.
-- `extra_reserved` withholds additional keys (e.g. page-nav) from assignment.
local function command_items(list, scoped, extra_reserved)
	local rows = {}
	for _, act in ipairs(list) do
		rows[#rows + 1] = { act = act, label = label_of(act) }
	end

	local reserved = { ["n"] = true }
	for k in pairs(extra_reserved or {}) do reserved[k] = true end
	assign_keys(rows, reserved)

	local items = {}
	for _, row in ipairs(rows) do
		if row.key then
			items[#items + 1] = { on = row.key, desc = describe(row.act, scoped), value = row.act }
		end
	end
	return items
end

--=============================================================================
-- Add / edit form
--=============================================================================

local function form(existing, ctx, seed)
	local act = { desc = "", cmd = "", mode = "prompt",
	              category = "", ext = "", dir = "", is_dir = "", runs = "", last_run = "" }

	if existing then
		for k, v in pairs(existing) do act[k] = v end
	elseif seed then
		for k, v in pairs(seed) do act[k] = v end
	elseif ctx.hovered then
		-- Pre-fill from whatever is under the cursor.
		if ctx.hovered.is_dir then
			act.is_dir = "true"
		else
			act.is_dir = "false"
			act.category = detect_category(ctx.hovered.name)
			if act.category == "" then
				act.ext = ctx.hovered.name:match("%.([^%.]+)$") or ""
			end
		end
	end

	-- A brand-new action whose context (hovered file, browsed-into bucket, or
	-- a duplicated action) already implies filters gets offered a one-step
	-- confirmation later, instead of walking all four filter prompts.
	local detected = not existing and
		(act.category ~= "" or act.ext ~= "" or act.is_dir ~= "" or act.dir ~= "")

	-- Name ------------------------------------------------------------------
	local desc = ask {
		title = "Action name (shown in the menu):",
		value = act.desc,
		pos = { "center", w = 50 },
	}
	if not desc then return nil end
	act.desc = trim(desc)

	-- Command ---------------------------------------------------------------
	local hint = cmd_placeholder_hint(ctx)
	local cmd = ask {
		title = hint and ("Shell command (" .. hint .. "):")
		             or "Shell command ($0 = hovered, $@ = selected):",
		value = act.cmd,
		pos = { "center", w = 70 },
	}
	if not cmd or trim(cmd) == "" then return nil end
	act.cmd = trim(cmd)

	-- Mode ------------------------------------------------------------------
	local mode_items = {}
	for i, m in ipairs(MODES) do
		mode_items[i] = { on = m.on, desc = m.desc, value = m.id }
	end
	local mode = pick(mode_items)
	if not mode then return nil end
	act.mode = mode

	-- Category / extensions / directory / target type -----------------------
	local skip_filters = false
	if detected then
		local bits = constraints_of(act)
		local summary = #bits > 0 and table.concat(bits, ", ") or "no filters"
		local choice = pick {
			{ on = "u", desc = "Use detected: " .. summary, value = "use" },
			{ on = "c", desc = "Customize category, extensions, directory, and type", value = "customize" },
		}
		if not choice then return nil end
		skip_filters = choice == "use"
	end

	if not skip_filters then
		-- Category --------------------------------------------------------
		local cat_items = {
			{ on = ".", desc = pad("any", 9) .. "no category filter", value = "" },
		}
		for _, cat in ipairs(CATEGORY_ORDER) do
			local marker = act.category == cat and "  ← current" or ""
			cat_items[#cat_items + 1] = {
				on = cat:sub(1, 1),
				desc = pad(cat, 9) .. CATEGORY_HINTS[cat] .. marker,
				value = cat,
			}
		end
		local category = pick(cat_items)
		if not category then return nil end
		act.category = category

		-- Extensions --------------------------------------------------------
		local ext = ask {
			title = "Extensions, comma-separated (overrides category; blank = none):",
			value = act.ext,
			pos = { "center", w = 60 },
		}
		if not ext then return nil end
		act.ext = trim(ext)

		-- Directory -----------------------------------------------------------
		local dir = ask {
			title = "Only in paths containing (blank = anywhere):",
			value = act.dir,
			pos = { "center", w = 60 },
		}
		if not dir then return nil end
		act.dir = trim(dir)

		-- Target type -----------------------------------------------------------
		local type_choice = pick {
			{ on = "a", desc = "any — files and folders", value = "" },
			{ on = "f", desc = "files only", value = "false" },
			{ on = "d", desc = "folders only", value = "true" },
		}
		if not type_choice then return nil end
		act.is_dir = type_choice
	end

	-- A folders-only action can never satisfy an extension test, so a leftover
	-- category or ext would silently make it match nothing.
	if act.is_dir == "true" then
		act.category, act.ext = "", ""
	end

	return act
end

--=============================================================================
-- Persistence wrappers
--=============================================================================

local function create_action(path, ctx, by_id, seed)
	local act = form(nil, ctx, seed)
	if not act then return false end

	act.id = make_id(act, by_id)

	local ok, err = append_action(path, act)
	notify(ok and string.format("Added \"%s\"", truncate(label_of(act), 40))
	          or ("Could not write actions.toml: " .. tostring(err)),
	       ok and "info" or "error")
	return ok
end

local function update_action(path, actions, target, updated)
	updated.id = target.id -- the id is internal; renaming shouldn't move the entry

	local out = {}
	for _, act in ipairs(actions) do
		out[#out + 1] = act.id == target.id and updated or act
	end
	table.sort(out, by_label)

	local ok, err = rewrite_actions(path, out)
	notify(ok and string.format("Updated \"%s\"", truncate(label_of(updated), 40))
	          or ("Could not write actions.toml: " .. tostring(err)),
	       ok and "info" or "error")
	return ok
end

local function delete_action(path, actions, target)
	local kept = {}
	for _, act in ipairs(actions) do
		if act.id ~= target.id then kept[#kept + 1] = act end
	end

	local ok, err = rewrite_actions(path, kept)
	notify(ok and string.format("Removed \"%s\"", truncate(label_of(target), 40))
	          or ("Could not write actions.toml: " .. tostring(err)),
	       ok and "info" or "error")
	return ok
end

--=============================================================================
-- Menu level 1 — categories
--=============================================================================

local function choose_bucket()
	local items = {}
	for _, b in ipairs(BUCKETS) do
		items[#items + 1] = {
			on = b.on,
			desc = pad(b.label, 22) .. b.hint,
			value = b.id,
		}
	end

	items[#items + 1] = {
		on = "*",
		desc = pad("All actions", 22) .. "everything, ungrouped",
		value = "*",
	}

	items[#items + 1] = {
		on = "e",
		desc = pad("Edit actions.toml", 22) .. "open the registry file in $EDITOR",
		value = "edit-config",
	}

	return pick(items)
end

--=============================================================================
-- Menu level 2 — commands within a category
--=============================================================================

-- "n"/","/"." are always withheld from item accelerators, even on a single
-- page, so keys don't reshuffle if the list later grows past one page. (Not
-- "[" / "]" — bracketed onto their own row by pick(), those would render as
-- the confusing "[[]" / "[]]".)
local PAGE_RESERVED = { ["n"] = true, [","] = true, ["."] = true }
local PAGE_CAPACITY = #KEY_POOL - 3

local RECENT_LIMIT = 12

local function choose_command(bucket, actions, page)
	page = page or 1

	local list = {}
	if bucket == "recent" then
		for _, act in ipairs(actions) do
			if act.last_run ~= "" then list[#list + 1] = act end
		end
		table.sort(list, function(a, b) return tonumber(a.last_run) > tonumber(b.last_run) end)
		if #list > RECENT_LIMIT then
			local capped = {}
			for i = 1, RECENT_LIMIT do capped[i] = list[i] end
			list = capped
		end
	else
		for _, act in ipairs(actions) do
			if bucket == "*" or bucket_of(act) == bucket then
				list[#list + 1] = act
			end
		end
	end

	local total_pages = math.max(1, math.ceil(#list / PAGE_CAPACITY))
	if page < 1 then page = 1 end
	if page > total_pages then page = total_pages end

	local page_list = {}
	local first = (page - 1) * PAGE_CAPACITY + 1
	for i = first, math.min(#list, page * PAGE_CAPACITY) do
		page_list[#page_list + 1] = list[i]
	end

	local scoped = bucket ~= "*" and bucket ~= "recent"
	local items = command_items(page_list, scoped, PAGE_RESERVED)

	items[#items + 1] = {
		on = "n",
		desc = #list > 0 and "New action in this category" or "New action (this category is empty)",
		value = "new",
	}
	if page > 1 then
		items[#items + 1] = {
			on = ",",
			desc = string.format("« Previous page (%d/%d)", page - 1, total_pages),
			value = { page = page - 1 },
		}
	end
	if page < total_pages then
		items[#items + 1] = {
			on = ".",
			desc = string.format("Next page (%d/%d) »", page + 1, total_pages),
			value = { page = page + 1 },
		}
	end

	local choice = pick(items)
	if type(choice) == "table" and choice.page then
		return choose_command(bucket, actions, choice.page)
	end
	return choice
end

--=============================================================================
-- Menu level 3 — what to do with the chosen command
--=============================================================================

local function choose_verb(act)
	local bits = constraints_of(act)
	local scope = #bits > 0 and table.concat(bits, ", ") or "no filters"

	return pick {
		{ on = "x", desc = "Run        " .. truncate(act.cmd, 46), value = "run" },
		{ on = "e", desc = "Edit       " .. scope, value = "edit" },
		{ on = "y", desc = "Duplicate  start a new action from this one", value = "duplicate" },
		{ on = "r", desc = "Remove     " .. truncate(label_of(act), 40), value = "delete" },
	}
end

local function confirm_delete(act)
	return pick {
		{ on = "n", desc = "Cancel", value = false },
		{ on = "y", desc = string.format("Remove \"%s\" permanently", truncate(label_of(act), 40)), value = true },
	} == true
end

--=============================================================================
-- The nested browser
--=============================================================================

-- Seeds for "new action" so the form starts inside the category you browsed to.
-- The archive bucket holds folder actions too, so it seeds the file case and
-- lets the target-type step switch to folders.
local function seed_for(bucket)
	if bucket == "*" or bucket == "any" or bucket == "recent" then return {} end
	return { category = bucket, is_dir = "false" }
end

local function browse(path, ctx)
	local ok, actions, by_id = pcall(load_actions, path)
	if not ok then
		notify("Failed to read actions.toml: " .. tostring(actions), "error")
		return
	end

	local function reload()
		local good, a, b = pcall(load_actions, path)
		if good then actions, by_id = a, b end
	end

	while true do
		local bucket = choose_bucket()
		if not bucket then return end -- Esc at the top level closes

		if bucket == "edit-config" then
			open_editor(path)
		else
			while true do
				local choice = choose_command(bucket, actions)
				if choice == nil then break end -- Esc goes back to categories

				if choice == "new" then
					create_action(path, ctx, by_id, seed_for(bucket))
					reload()
				else
					local verb = choose_verb(choice)

					if verb == "run" then
						run_action(path, actions, choice)
						return
					elseif verb == "edit" then
						local updated = form(choice, ctx)
						if updated then
							update_action(path, actions, choice, updated)
							reload()
						end
					elseif verb == "duplicate" then
						local seed = {}
						for k, v in pairs(choice) do seed[k] = v end
						seed.id = nil
						seed.desc = choice.desc ~= "" and (choice.desc .. " (copy)") or ""
						seed.runs, seed.last_run = "", "" -- a copy starts with no history of its own

						create_action(path, ctx, by_id, seed)
						reload()
					elseif verb == "delete" then
						if confirm_delete(choice) then
							delete_action(path, actions, choice)
							reload()
						end
					end
					-- verb == nil: Esc, fall through to the command list again
				end
			end
		end
	end
end

--=============================================================================
-- The context dialogue
--=============================================================================

local function context_dialogue(path, ctx)
	local ok, actions, by_id = pcall(load_actions, path)
	if not ok then
		notify("Failed to read actions.toml: " .. tostring(actions), "error")
		return
	end

	local list = {}
	for _, act in ipairs(actions) do
		if matches_context(act, ctx) then list[#list + 1] = act end
	end

	local items = command_items(list, false)
	local shown = #items

	local here = ctx.hovered and truncate(ctx.hovered.name, 30) or "this directory"
	if #ctx.selected > 1 then
		here = string.format("%d selected items", #ctx.selected)
	end

	items[#items + 1] = {
		on = "n",
		desc = shown > 0 and ("New action for " .. here)
		                 or ("Nothing matches " .. here .. " — create an action"),
		value = "new",
	}

	local choice = pick(items)
	if choice == nil then return end

	if choice == "new" then
		create_action(path, ctx, by_id, nil)
	else
		run_action(path, actions, choice)
	end
end

--=============================================================================
-- Diagnostics — `plugin ahrymx-actions -- doctor`
--=============================================================================

local function doctor(path)
	local report = { "config: " .. path }

	local f = io.open(path, "a")
	report[#report + 1] = "writable: " .. (f and "yes" or "NO — check the directory exists")
	if f then f:close() end

	report[#report + 1] = "emit: " .. (ya.mgr_emit and "ya.mgr_emit"
	                                or ya.manager_emit and "ya.manager_emit"
	                                or ya.emit and "ya.emit" or "MISSING — running/edit-config will fail")

	-- Probe both spellings of the position option. Each successful probe opens
	-- a real prompt, so confirm or dismiss it to continue.
	for _, key in ipairs { "pos", "position" } do
		local ok, a = pcall(call_input, { title = "doctor probe: " .. key, pos = { "center", w = 40 } }, key)
		if ok then
			report[#report + 1] = string.format("ya.input(%s=): ok, returns %s", key, type(a))
			break
		end
		report[#report + 1] = string.format("ya.input(%s=): %s", key, tostring(a))
	end

	local ok, actions = pcall(load_actions, path)
	report[#report + 1] = ok and string.format("actions parsed: %d", #actions)
	                         or ("parse error: " .. tostring(actions))

	local text = table.concat(report, "\n")
	if ya.err then pcall(ya.err, "ahrymx-actions doctor\n" .. text) end
	ya.notify { title = "Custom Actions — doctor", content = text, level = "info", timeout = 20 }
end

--=============================================================================
-- Entry point
--=============================================================================

return {
	setup = function(state, opts)
		state.actions_path = opts and opts.actions_path or nil
	end,

	entry = function(_, job)
		local arg = first_arg(job)

		-- Without this boundary a Lua error inside a menu just closes it, which
		-- is impossible to tell apart from a cancelled prompt.
		local ok, err = pcall(function()
			local path = config_path()

			if arg == "doctor" then return doctor(path) end
			if arg == "edit-config" then return open_editor(path) end

			local ctx = get_context()
			if arg == "context" then
				context_dialogue(path, ctx)
			else
				browse(path, ctx)
			end
		end)

		if not ok then
			if ya.err then pcall(ya.err, "ahrymx-actions: " .. tostring(err)) end
			notify(tostring(err), "error")
		end
	end,
}
