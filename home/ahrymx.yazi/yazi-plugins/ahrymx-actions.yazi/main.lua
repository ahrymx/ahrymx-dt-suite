--- @since 26.5.6

-- ahrymx-actions.yazi
--
-- Simple, ordered custom shell actions for Yazi.
--
-- Actions menu:
--   1. new(name, command, type, mode)
--   2. list(shows available file types, selection to show list, then edit/delete)
--   3. edit actions.toml(uses default editor)
--
-- Entry points:
--   plugin ahrymx-actions            -> Actions main menu
--   plugin ahrymx-actions -- new     -> Create a new action
--   plugin ahrymx-actions -- list    -> List actions by file type
--   plugin ahrymx-actions -- edit    -> Open actions.toml in default editor
--   plugin ahrymx-actions -- context -> Actions matching the hovered file

local KEY_POOL = "123456789abcdefghijklmnopqrstuvwxyz"

local CATEGORIES = {
	media = {
		png = true, jpg = true, jpeg = true, webp = true, gif = true, svg = true, bmp = true,
		ico = true, tiff = true, avif = true, heic = true,
		mp4 = true, mkv = true, avi = true, webm = true, mov = true, flv = true, wmv = true,
		mp3 = true, flac = true, wav = true, ogg = true, opus = true, m4a = true, aac = true,
	},
	docs = {
		txt = true, md = true, rst = true, pdf = true, epub = true, mobi = true,
		doc = true, docx = true, odt = true, xls = true, xlsx = true, ods = true,
		csv = true, tsv = true, json = true, toml = true, yaml = true, yml = true, xml = true,
		ini = true, conf = true, cfg = true, log = true,
	},
	code = {
		sh = true, bash = true, zsh = true, fish = true, nu = true, py = true, lua = true,
		js = true, mjs = true, ts = true, jsx = true, tsx = true, rb = true, pl = true,
		php = true, go = true, rs = true, c = true, h = true, cpp = true, hpp = true,
		java = true, kt = true, swift = true, sql = true, vim = true, html = true, css = true,
	},
	archive = {
		zip = true, tar = true, gz = true, bz2 = true, xz = true, ["7z"] = true, rar = true,
		tgz = true, iso = true, img = true, deb = true, rpm = true,
	},
}

local MODES = {
	{ id = "block",  on = "b", desc = "block — terminal handover (interactive / TUI)" },
	{ id = "run",    on = "r", desc = "run — background execution" },
	{ id = "orphan", on = "o", desc = "orphan — detached process (GUI apps)" },
	{ id = "prompt", on = "p", desc = "prompt — pre-fill shell prompt" },
}

local MODE_ALIASES = {
	confirm     = "run",
	async       = "run",
	interactive = "block",
}

--=============================================================================
-- Helpers & Compatibility
--=============================================================================

local mgr_emit = ya.mgr_emit or ya.manager_emit or ya.emit

local function notify(content, level)
	ya.notify {
		title   = "Actions",
		content = content,
		level   = level or "info",
		timeout = level == "error" and 6 or 3.5,
	}
end

local function trim(s)
	return (tostring(s or ""):gsub("^%s+", ""):gsub("%s+$", ""))
end

local function getenv(name)
	local ok, v = pcall(os.getenv, name)
	return ok and v or nil
end

local function home()
	return getenv("HOME") or getenv("USERPROFILE")
end

local function expand(path)
	if not path or path:sub(1, 1) ~= "~" then return path end
	local h = home()
	return h and (path:gsub("^~", h, 1)) or path
end

local function first_arg(job)
	if type(job) == "string" then return job end
	if type(job) ~= "table" then return nil end
	if type(job.args) == "table" then return job.args[1] end
	if type(job.args) == "string" then return job.args:match("%S+") end
	return job[1]
end

local function unquote(s)
	s = trim(s)
	local q = s:sub(1, 1)
	if q == '"' then
		local inner = s:match('^"(.-)"%s*$') or s:match('^"(.*)"') or s:sub(2)
		return (inner:gsub('\\"', '"'):gsub('\\\\', '\\'):gsub('\\n', '\n'):gsub('\\t', '\t'))
	elseif q == "'" then
		return s:match("^'(.-)'") or s:sub(2)
	end
	return s:gsub("%s*#.*$", "")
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

local function make_slug(name, existing)
	local base = tostring(name or ""):lower():gsub("[^%w]+", "-"):gsub("^%-+", ""):gsub("%-+$", "")
	if base == "" then base = "action" end
	base = base:sub(1, 32)
	local id = base
	local n = 2
	if existing then
		local taken = {}
		for _, a in ipairs(existing) do taken[a.id] = true end
		while taken[id] do
			id = base .. "-" .. n
			n = n + 1
		end
	end
	return id
end

--=============================================================================
-- Prompts & UI
--=============================================================================

local INPUT_POS_KEY = nil

local function ask(title, value)
	local order = INPUT_POS_KEY and { INPUT_POS_KEY } or { "pos", "position" }
	local a, b, last_err

	for _, key in ipairs(order) do
		local ok, r1, r2 = pcall(function()
			local o = { title = title, value = value or "" }
			o[key] = { "center", w = 55 }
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
		return trim(a)
	end

	local ok, got, event = pcall(function() return a:recv() end)
	if not ok then
		notify("ya.input receiver failed: " .. tostring(got), "error")
		return nil
	end
	if event ~= nil and event ~= 1 then return nil end
	return trim(got)
end

local function confirm(title, body)
	local ok, yes = pcall(ya.confirm, {
		pos   = { "center", w = 60, h = 10 },
		title = title,
		body  = body,
	})
	return ok and yes == true
end

local function choose_mode(current)
	local cands = {}
	for _, m in ipairs(MODES) do
		local desc = m.desc
		if current and current == m.id then
			desc = desc .. " (current)"
		end
		cands[#cands + 1] = {
			on   = m.on,
			desc = desc,
			mode = m.id,
		}
	end

	local ok, idx = pcall(ya.which, { cands = cands })
	if not ok or not idx or not cands[idx] then
		return nil
	end
	return cands[idx].mode
end

--=============================================================================
-- Context & Config Paths
--=============================================================================

local get_context = ya.sync(function()
	local tab = cx.active
	local ctx = {
		cwd      = tostring(tab.current.cwd),
		hovered  = nil,
		selected = {},
	}

	local h = tab.current and tab.current.hovered
	if h then
		local url = h.url and tostring(h.url) or nil
		if not url or url == "" then
			local cwd = ctx.cwd
			if not cwd:match("/$") then cwd = cwd .. "/" end
			url = cwd .. tostring(h.name)
		end
		ctx.hovered = {
			name   = tostring(h.name),
			url    = url,
			is_dir = h.cha and h.cha.is_dir or false,
		}
	end

	if tab.selected then
		local seen = {}
		for _, u in pairs(tab.selected) do
			local s = tostring(u)
			if s and s ~= "" and not seen[s] then
				seen[s] = true
				ctx.selected[#ctx.selected + 1] = s
			end
		end
	end

	return ctx
end)

local get_settings = ya.sync(function(state)
	return { actions_path = state.actions_path }
end)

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

local function yazi_config_path()
	local dir = getenv("YAZI_CONFIG_HOME")
	if dir and #dir > 0 then return dir .. "/yazi.toml" end

	local xdg = getenv("XDG_CONFIG_HOME")
	if xdg and #xdg > 0 then return xdg .. "/yazi/yazi.toml" end

	local h = home()
	if h and #h > 0 then return h .. "/.config/yazi/yazi.toml" end

	return "yazi.toml"
end

--=============================================================================
-- Storage: actions.toml
--=============================================================================

local function load_actions(path)
	local f = io.open(path, "r")
	if not f then return {} end

	local list = {}
	local current = nil

	for line in f:lines() do
		local trimmed = trim(line)
		if trimmed ~= "" and not trimmed:match("^#") then
			local section = trimmed:match("^%[%s*([^%[%]]+)%s*%]$")
			if section then
				section = unquote(section)
				current = {
					id      = section,
					name    = section,
					command = "",
					type    = "*",
					mode    = "block",
				}
				list[#list + 1] = current
			elseif current then
				local k, v = trimmed:match("^([%w_%-]+)%s*=%s*(.+)$")
				if k and v then
					v = unquote(v)
					if k == "name" or k == "desc" then
						current.name = v
					elseif k == "command" or k == "cmd" then
						current.command = v
					elseif k == "type" or k == "category" or k == "ext" then
						current.type = v
					elseif k == "mode" then
						current.mode = trim(v):lower()
					end
				end
			end
		end
	end

	f:close()
	return list
end

local function save_actions(path, list)
	local f, err = io.open(path, "w")
	if not f then return false, err end

	f:write("# actions.toml — Managed by ahrymx-actions\n")
	f:write("# Placeholders: $0 = hovered file, $@ = selected files\n\n")

	for _, act in ipairs(list) do
		local slug = act.id or make_slug(act.name)
		f:write(string.format("[%s]\n", slug))
		f:write(string.format("name = %s\n", quote(act.name)))
		f:write(string.format("command = %s\n", quote(act.command)))
		f:write(string.format("type = %s\n", quote(act.type or "*")))
		f:write(string.format("mode = %s\n", quote(act.mode or "block")))
		f:write("\n")
	end

	f:close()
	return true
end

--=============================================================================
-- Matching & Execution
--=============================================================================

local function matches_file(act, ext, is_dir)
	local t = tostring(act.type or ""):lower():gsub("^%s+", ""):gsub("%s+$", "")
	if t == "" or t == "*" or t == "any" or t == "all" then
		return true
	end

	if is_dir then
		return t == "dir" or t == "directory" or t == "folder" or t == "dirs" or t == "folders"
	end

	ext = ext:lower()
	if t == ext then
		return true
	end

	for part in t:gmatch("[^,%s]+") do
		local p = part:gsub("^%.", "")
		if p == ext then
			return true
		end
		if CATEGORIES[p] and CATEGORIES[p][ext] then
			return true
		end
	end

	if CATEGORIES[t] and CATEGORIES[t][ext] then
		return true
	end

	return false
end

local function quote_arg(s)
	s = tostring(s or "")
	if ya.quote then
		local ok, q = pcall(ya.quote, s)
		if ok and q then return q end
	end
	return "'" .. s:gsub("'", "'\\''") .. "'"
end

local function expand_command(cmd, ctx)
	cmd = tostring(cmd or "")
	if cmd == "" then return "" end

	local hovered_path = ctx and ctx.hovered and ctx.hovered.url or ""
	local selected = ctx and ctx.selected or {}
	local target_selected = #selected > 0 and selected or (hovered_path ~= "" and { hovered_path } or {})

	local quoted_selected = {}
	for _, p in ipairs(target_selected) do
		quoted_selected[#quoted_selected + 1] = quote_arg(p)
	end
	local selected_str = table.concat(quoted_selected, " ")
	local quoted_hovered = quote_arg(hovered_path)
	local quoted_first = #target_selected > 0 and quote_arg(target_selected[1]) or quoted_hovered

	-- Parameter expansions ${0...}
	if hovered_path ~= "" then
		local stem = hovered_path:gsub("%.[^%.]+$", "")
		cmd = cmd:gsub('"%s*%${0%%%.%*}%s*"', quote_arg(stem))
		cmd = cmd:gsub("'%s*%${0%%%.%*}%s*'", quote_arg(stem))
		cmd = cmd:gsub("%${0%%%.%*}", quote_arg(stem))

		local basename = ctx and ctx.hovered and ctx.hovered.name or hovered_path:match("([^/]+)$")
		if basename then
			cmd = cmd:gsub('"%s*%${0##%*/}%s*"', quote_arg(basename))
			cmd = cmd:gsub("'%s*%${0##%*/}%s*'", quote_arg(basename))
			cmd = cmd:gsub("%${0##%*/}", quote_arg(basename))
		end

		local dirname = hovered_path:match("(.+)/[^/]+$") or (ctx and ctx.cwd or ".")
		if dirname then
			cmd = cmd:gsub('"%s*%${0%%/%*}%s*"', quote_arg(dirname))
			cmd = cmd:gsub("'%s*%${0%%/%*}%s*'", quote_arg(dirname))
			cmd = cmd:gsub("%${0%%/%*}", quote_arg(dirname))
		end
	end

	-- $0 / "$0" (hovered file)
	cmd = cmd:gsub('"%s*%$0%s*"', quoted_hovered)
	cmd = cmd:gsub("'%s*%$0%s*'", quoted_hovered)
	cmd = cmd:gsub("%$0", quoted_hovered)

	-- $@ / "$@" (selected files, or hovered file)
	cmd = cmd:gsub('"%s*%$@%s*"', selected_str)
	cmd = cmd:gsub("'%s*%$@%s*'", selected_str)
	cmd = cmd:gsub("%$@", selected_str)

	-- $1 / "$1" (first selected or hovered file)
	cmd = cmd:gsub('"%s*%$1%s*"', quoted_first)
	cmd = cmd:gsub("'%s*%$1%s*'", quoted_first)
	cmd = cmd:gsub("%$1", quoted_first)

	-- %s / "%s" (opener compatibility)
	cmd = cmd:gsub('"%s*%%s%s*"', selected_str)
	cmd = cmd:gsub("'%s*%%s%s*'", selected_str)
	cmd = cmd:gsub("%%s", selected_str)

	-- %f / "%f" (opener compatibility)
	cmd = cmd:gsub('"%s*%%f%s*"', quoted_hovered)
	cmd = cmd:gsub("'%s*%%f%s*'", quoted_hovered)
	cmd = cmd:gsub("%%f", quoted_hovered)

	return cmd
end

local function run_action(act, ctx)
	ctx = ctx or get_context()
	local cmd = act.command or act.cmd or ""
	if cmd == "" then
		return notify("Action has no command configured", "error")
	end

	local expanded_cmd = expand_command(cmd, ctx)

	local m = act.mode or "block"
	local mode = MODE_ALIASES[m] or m:lower()
	local opts = { expanded_cmd }

	if mode == "orphan" then
		opts.orphan = true
		opts.confirm = true
	elseif mode == "run" then
		opts.confirm = true
	elseif mode == "prompt" then
		opts.confirm = false
	else -- "block"
		opts.block = true
		opts.confirm = true
	end

	mgr_emit("shell", opts)
end

--=============================================================================
-- Actions Core: new, list, edit actions.toml
--=============================================================================

-- 1. new(name, command, type, mode)
local function action_new(path, ctx)
	local default_type = "*"
	if ctx and ctx.hovered then
		if ctx.hovered.is_dir then
			default_type = "dir"
		else
			local ext = ctx.hovered.name:match("%.([^%.]+)$")
			if ext then default_type = ext:lower() end
		end
	end

	local name = ask("Action name / description:", "")
	if not name or name == "" then return end

	local cmd = ask("Shell command ($0 = hovered, $@ = selected):", "")
	if not cmd or cmd == "" then return end

	local ftype = ask("File type (e.g. py, media, png, dir, * for any):", default_type)
	if not ftype or ftype == "" then ftype = "*" end

	local mode = choose_mode("block")
	if not mode then return end

	local actions = load_actions(path)
	local act = {
		id      = make_slug(name, actions),
		name    = name,
		command = cmd,
		type    = ftype,
		mode    = mode,
	}
	actions[#actions + 1] = act

	local ok, err = save_actions(path, actions)
	if ok then
		notify(string.format("Added action: %s [%s]", name, mode))
	else
		notify("Failed to save action: " .. tostring(err), "error")
	end
end

local function action_edit(path, actions, act)
	local new_name = ask("Action name / description:", act.name)
	if not new_name or new_name == "" then return end

	local new_cmd = ask("Shell command ($0 = hovered, $@ = selected):", act.command)
	if not new_cmd or new_cmd == "" then return end

	local new_type = ask("File type (e.g. py, media, png, dir, * for any):", act.type)
	if not new_type or new_type == "" then new_type = "*" end

	local new_mode = choose_mode(act.mode or "block")
	if not new_mode then return end

	act.name    = new_name
	act.command = new_cmd
	act.type    = new_type
	act.mode    = new_mode

	local ok, err = save_actions(path, actions)
	if ok then
		notify(string.format("Updated action: %s [%s]", new_name, new_mode))
	else
		notify("Failed to save action: " .. tostring(err), "error")
	end
end

local function action_delete(path, actions, act)
	if not confirm("Delete action?", "Are you sure you want to delete '" .. act.name .. "'?") then
		return
	end

	for i, a in ipairs(actions) do
		if a == act or a.id == act.id then
			table.remove(actions, i)
			break
		end
	end

	local ok, err = save_actions(path, actions)
	if ok then
		notify("Deleted action: " .. act.name)
	else
		notify("Failed to save action: " .. tostring(err), "error")
	end
end

-- 2. list(shows available file types, selection file type to show the list, then edit/delete)
local function action_list(path, ctx)
	local actions = load_actions(path)
	if #actions == 0 then
		notify("No actions configured yet.")
		if confirm("New Action", "No actions found in actions.toml. Create one now?") then
			action_new(path, ctx)
		end
		return
	end

	-- Group actions by file type
	local types_map = {}
	local types_order = {}
	for _, act in ipairs(actions) do
		local t = (act.type and act.type ~= "") and act.type or "*"
		if not types_map[t] then
			types_map[t] = {}
			types_order[#types_order + 1] = t
		end
		table.insert(types_map[t], act)
	end

	-- Step 2a: Show available file types
	local type_cands = {}
	for i, t in ipairs(types_order) do
		local count = #types_map[t]
		local key = KEY_POOL:sub(i, i)
		if key == "" then key = tostring(i) end
		local label = t == "*" and "* (all files)" or t
		type_cands[#type_cands + 1] = {
			on        = key,
			desc      = string.format("%s (%d action%s)", label, count, count == 1 and "" or "s"),
			file_type = t,
		}
	end

	local ok, type_idx = pcall(ya.which, { cands = type_cands })
	if not ok or not type_idx then return end

	local sel_type = type_cands[type_idx].file_type
	local type_actions = types_map[sel_type] or {}

	-- Step 2b: Show the list of actions for selected file type
	local act_cands = {}
	for i, act in ipairs(type_actions) do
		local key = KEY_POOL:sub(i, i)
		if key == "" then key = tostring(i) end
		local m = act.mode or "block"
		act_cands[#act_cands + 1] = {
			on     = key,
			desc   = string.format("%s [%s]", act.name, m),
			action = act,
		}
	end

	local ok_act, act_idx = pcall(ya.which, { cands = act_cands })
	if not ok_act or not act_idx then return end

	local sel_act = act_cands[act_idx].action

	-- Step 2c: Then edit/delete (or run)
	local m = sel_act.mode or "block"
	local menu_cands = {
		{ on = "r", desc = string.format("Run [%s]: %s", m, sel_act.name), opt = "run" },
		{ on = "e", desc = "Edit action",                                  opt = "edit" },
		{ on = "d", desc = "Delete action",                                opt = "delete" },
	}

	local ok_menu, menu_idx = pcall(ya.which, { cands = menu_cands })
	if not ok_menu or not menu_idx then return end

	local choice = menu_cands[menu_idx].opt
	if choice == "run" then
		run_action(sel_act, ctx)
	elseif choice == "edit" then
		action_edit(path, actions, sel_act)
	elseif choice == "delete" then
		action_delete(path, actions, sel_act)
	end
end

-- 3. edit actions.toml(uses default editor)
local function open_editor(path)
	-- Ensure actions.toml exists
	local f = io.open(path, "r")
	if not f then
		local wf = io.open(path, "w")
		if wf then
			wf:write("# actions.toml — Managed by ahrymx-actions\n")
			wf:write("# Placeholders: $0 = hovered file, $@ = selected files\n\n")
			wf:close()
		end
	else
		f:close()
	end

	-- Find default editor from yazi.toml [opener] edit
	local editor_run = nil
	local is_orphan = false
	local conf_path = yazi_config_path()
	local cf = io.open(conf_path, "r")
	if cf then
		local text = cf:read("*a")
		cf:close()
		local block = text:match("edit%s*=%s*%[(.-)%]")
		if block then
			editor_run = block:match('run%s*=%s*["\'](.-)["\']')
			is_orphan = block:match("orphan%s*=%s*true") ~= nil
		end
	end

	if not editor_run or editor_run == "" then
		local env_ed = getenv("EDITOR") or getenv("VISUAL")
		if env_ed and env_ed ~= "" then
			editor_run = env_ed .. ' "%s"'
		else
			editor_run = 'micro "%s"'
		end
	end

	local safe_path = path:gsub("'", "'\\''")
	local cmd
	if editor_run:find("%%s") then
		cmd = editor_run:gsub("%%s", safe_path)
	else
		cmd = editor_run .. " '" .. safe_path .. "'"
	end

	mgr_emit("shell", {
		cmd,
		block   = not is_orphan,
		orphan  = is_orphan,
		confirm = true,
	})
end

local main_menu

-- Context menu for hovered file (<C-Enter>)
local function context_menu(path, ctx)
	local hovered = ctx and ctx.hovered
	if not hovered then
		return main_menu(path, ctx)
	end

	local actions = load_actions(path)
	local ext = ""
	if not hovered.is_dir then
		ext = hovered.name:match("%.([^%.]+)$") or ""
	end

	local matches = {}
	for _, act in ipairs(actions) do
		if matches_file(act, ext, hovered.is_dir) then
			matches[#matches + 1] = act
		end
	end

	local cands = {}
	for i, act in ipairs(matches) do
		local key = KEY_POOL:sub(i, i)
		if key == "" then key = tostring(i) end
		local m = act.mode or "block"
		cands[#cands + 1] = {
			on     = key,
			desc   = string.format("%s [%s]", act.name, m),
			action = act,
		}
	end

	cands[#cands + 1] = {
		on     = "n",
		desc   = "New action for " .. (hovered.is_dir and "folders" or (ext ~= "" and ("." .. ext) or "files")),
		action = "new",
	}

	local ok, idx = pcall(ya.which, { cands = cands })
	if not ok or not idx then return end

	local sel = cands[idx].action
	if sel == "new" then
		action_new(path, ctx)
	else
		run_action(sel, ctx)
	end
end

-- Main menu: actions = {new, list, edit actions.toml}
main_menu = function(path, ctx)
	local cands = {
		{ on = "n", desc = "New action (name, command, type, mode)",     action = "new" },
		{ on = "l", desc = "List actions (by file type -> edit/delete)", action = "list" },
		{ on = "e", desc = "Edit actions.toml (in default editor)",      action = "edit" },
	}

	local ok, idx = pcall(ya.which, { cands = cands })
	if not ok or not idx then return end

	local sel = cands[idx].action
	if sel == "new" then
		action_new(path, ctx)
	elseif sel == "list" then
		action_list(path, ctx)
	elseif sel == "edit" then
		open_editor(path)
	end
end

--=============================================================================
-- Plugin Entry Point
--=============================================================================

return {
	setup = function(state, opts)
		state.actions_path = opts and opts.actions_path or nil
	end,

	entry = function(_, job)
		local arg = first_arg(job)
		local ok, err = pcall(function()
			local path = config_path()
			local ctx = get_context()

			if arg == "new" then
				action_new(path, ctx)
			elseif arg == "list" then
				action_list(path, ctx)
			elseif arg == "edit" or arg == "edit-config" then
				open_editor(path)
			elseif arg == "context" then
				context_menu(path, ctx)
			else
				main_menu(path, ctx)
			end
		end)

		if not ok then
			if ya.err then pcall(ya.err, "ahrymx-actions: " .. tostring(err)) end
			notify(tostring(err), "error")
		end
	end,
}
