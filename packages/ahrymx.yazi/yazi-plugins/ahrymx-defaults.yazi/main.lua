--- @since 26.5.6

-- ahrymx-defaults.yazi
--
-- Easily change what [opener] (open, reveal) and the [editor] (edit) use
-- in yazi.toml through an interactive menu.
--
-- Entry points:
--   plugin ahrymx-defaults            -> Main menu (choose Editor, Opener, or Reveal)
--   plugin ahrymx-defaults -- edit    -> Choose default Editor
--   plugin ahrymx-defaults -- open    -> Choose default Opener
--   plugin ahrymx-defaults -- reveal  -> Choose Reveal command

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

local function yazi_config_file()
	local dir = getenv("YAZI_CONFIG_HOME")
	if dir and #dir > 0 then
		return dir .. "/yazi.toml"
	end

	local xdg = getenv("XDG_CONFIG_HOME")
	if xdg and #xdg > 0 then
		return xdg .. "/yazi/yazi.toml"
	end

	local h = home()
	if h and #h > 0 then
		return h .. "/.config/yazi/yazi.toml"
	end

	return "yazi.toml"
end

local function first_arg(job)
	if type(job) == "string" then return job end
	if type(job) ~= "table" then return nil end
	if type(job.args) == "table" then return job.args[1] end
	if type(job.args) == "string" then return job.args:match("%S+") end
	return job[1]
end

--=============================================================================
-- Prompts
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
	if not ok then
		return false
	end
	return yes and true or false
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
	return out
end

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
-- TOML Config Management
--=============================================================================

local function read_current_opener(kind)
	local conf_path = yazi_config_file()
	local f = io.open(conf_path, "r")
	if not f then return nil end
	local content = f:read("*a")
	f:close()

	local block = content:match(kind .. "%s*=%s*%[(.-)%]")
	if not block then return nil end

	local run = block:match("run%s*=%s*['\"](.-)['\"]")
	local desc = block:match("desc%s*=%s*['\"](.-)['\"]")
	local is_block = block:match("block%s*=%s*true") ~= nil
	local is_orphan = block:match("orphan%s*=%s*true") ~= nil

	return {
		run = run,
		desc = desc,
		block = is_block,
		orphan = is_orphan,
	}
end

local function format_opener_block(kind, opt)
	local flags = {}
	if opt.desc and opt.desc ~= "" then
		flags[#flags + 1] = string.format('desc = %q', opt.desc)
	end
	if opt.block then
		flags[#flags + 1] = "block = true"
	elseif opt.orphan then
		flags[#flags + 1] = "orphan = true"
	end
	if opt.for_os and opt.for_os ~= "" then
		flags[#flags + 1] = string.format('for = %q', opt.for_os)
	end

	local flag_str = #flags > 0 and (", " .. table.concat(flags, ", ")) or ""
	return string.format("%s = [\n\t{ run = '%s'%s },\n]", kind, opt.run, flag_str)
end

local function write_opener(kind, opt)
	local conf_path = yazi_config_file()
	local f = io.open(conf_path, "r")
	local content = f and f:read("*a") or ""
	if f then f:close() end

	local new_block = format_opener_block(kind, opt)

	if content == "" then
		content = "[opener]\n" .. new_block .. "\n"
	else
		local pattern = "([ \t]*" .. kind .. "%s*=%s*%[.-%])"
		if content:find(kind .. "%s*=%s*%[") then
			content = content:gsub(pattern, function() return new_block end, 1)
		elseif content:find("%[opener%]") then
			content = content:gsub("([ \t]*%[opener%][ \t]*\n)", function(m)
				return m .. new_block .. "\n\n"
			end, 1)
		else
			content = content .. "\n\n[opener]\n" .. new_block .. "\n"
		end
	end

	local wf, err = io.open(conf_path, "w")
	if not wf then
		return false, tostring(err)
	end
	wf:write(content)
	wf:close()
	return true, conf_path
end

--=============================================================================
-- Editor Presets
--=============================================================================

local EDITORS = {
	{ on = "n", name = "Neovim",           run = 'nvim "%s"',         block = true,  desc = "Neovim (TUI)" },
	{ on = "v", name = "Vim",              run = 'vim "%s"',          block = true,  desc = "Vim (TUI)" },
	{ on = "h", name = "Helix",            run = 'hx "%s"',           block = true,  desc = "Helix (TUI)" },
	{ on = "m", name = "Micro",            run = 'micro "%s"',        block = true,  desc = "Micro (TUI)" },
	{ on = "a", name = "Nano",             run = 'nano "%s"',         block = true,  desc = "Nano (TUI)" },
	{ on = "e", name = "$EDITOR",          run = '${EDITOR:-nano} "%s"', block = true,  desc = "$EDITOR (Environment)" },
	{ on = "c", name = "VS Code",          run = 'code "%s"',         orphan = true, desc = "VS Code (GUI)" },
	{ on = "w", name = "VS Code (--wait)", run = 'code --wait "%s"',  block = true,  desc = "VS Code (Wait/Block)" },
	{ on = "z", name = "Zed",              run = 'zed "%s"',          orphan = true, desc = "Zed (GUI)" },
	{ on = "s", name = "Sublime Text",     run = 'subl "%s"',         orphan = true, desc = "Sublime Text (GUI)" },
	{ on = "x", name = "Emacs (TUI)",      run = 'emacs -nw "%s"',    block = true,  desc = "Emacs (TUI)" },
	{ on = "g", name = "Emacs (GUI)",      run = 'emacs "%s"',        orphan = true, desc = "Emacs (GUI)" },
}

--=============================================================================
-- Opener Presets
--=============================================================================

local OPENERS = {
	{ on = "x", name = "xdg-open",         run = 'xdg-open "%s"',     orphan = true, desc = "xdg-open (System default)" },
	{ on = "g", name = "gio open",         run = 'gio open "%s"',     orphan = true, desc = "gio open" },
	{ on = "m", name = "mimeopen",         run = 'mimeopen -n "%s"',  orphan = true, desc = "mimeopen" },
	{ on = "t", name = "Thunar",           run = 'thunar "%s"',       orphan = true, desc = "Thunar" },
	{ on = "n", name = "Nautilus",         run = 'nautilus "%s"',     orphan = true, desc = "Nautilus (Files)" },
	{ on = "d", name = "Dolphin",          run = 'dolphin "%s"',      orphan = true, desc = "Dolphin" },
	{ on = "p", name = "PCManFM",          run = 'pcmanfm "%s"',      orphan = true, desc = "PCManFM" },
}

--=============================================================================
-- Reveal Presets
--=============================================================================

local REVEALS = {
	{ on = "x", name = "xdg-open",         run = 'xdg-open "%d1"',    orphan = true, desc = "xdg-open (parent folder)" },
	{ on = "g", name = "gio open",         run = 'gio open "%d1"',    orphan = true, desc = "gio open (parent folder)" },
	{ on = "t", name = "Thunar",           run = 'thunar "%d1"',      orphan = true, desc = "Thunar (parent folder)" },
	{ on = "n", name = "Nautilus",         run = 'nautilus "%d1"',    orphan = true, desc = "Nautilus (parent folder)" },
	{ on = "d", name = "Dolphin",          run = 'dolphin --select "%s1"', orphan = true, desc = "Dolphin (select file)" },
}

--=============================================================================
-- Actions
--=============================================================================

local function set_editor()
	local current = read_current_opener("edit")

	local rows = {}
	for _, ed in ipairs(EDITORS) do
		local is_curr = current and (current.run == ed.run)
		rows[#rows + 1] = {
			on   = ed.on,
			desc = string.format("%s%s", ed.desc, is_curr and " [current]" or ""),
			act  = function()
				local ok, err = write_opener("edit", {
					run    = ed.run,
					desc   = ed.name,
					block  = ed.block,
					orphan = ed.orphan,
					for_os = "unix",
				})
				if ok then
					notify(string.format("Editor set to %s (in yazi.toml)", ed.name))
				else
					notify("Failed to update yazi.toml: " .. tostring(err), "error")
				end
			end,
		}
	end

	-- Custom option
	rows[#rows + 1] = {
		on   = "i",
		desc = "Custom editor command…",
		act  = function()
			local cmd = ask("Editor command (use \"%s\" for files):", current and current.run or 'nvim "%s"')
			if not cmd or cmd == "" then return end
			if not cmd:find("%%s", 1, false) and not cmd:find("$@", 1, true) and not cmd:find("$1", 1, true) then
				cmd = cmd .. ' "%s"'
			end

			local is_tui = confirm("Terminal app?", "Does this editor run in the terminal (block = true)?")
			local desc_name = ask("Short name / description:", cmd:match("^%S+") or "Edit")

			local ok, err = write_opener("edit", {
				run    = cmd,
				desc   = (desc_name and desc_name ~= "") and desc_name or "Edit",
				block  = is_tui,
				orphan = not is_tui,
				for_os = "unix",
			})
			if ok then
				notify(string.format("Editor set to %s (in yazi.toml)", cmd))
			else
				notify("Failed to update yazi.toml: " .. tostring(err), "error")
			end
		end,
	}

	local chosen = pick(assign_keys(rows))
	if chosen then chosen.act() end
end

local function set_opener()
	local current = read_current_opener("open")

	local rows = {}
	for _, op in ipairs(OPENERS) do
		local is_curr = current and (current.run == op.run)
		rows[#rows + 1] = {
			on   = op.on,
			desc = string.format("%s%s", op.desc, is_curr and " [current]" or ""),
			act  = function()
				local ok, err = write_opener("open", {
					run    = op.run,
					desc   = op.name,
					orphan = op.orphan,
					block  = op.block,
					for_os = "linux",
				})
				if ok then
					notify(string.format("Default opener set to %s (in yazi.toml)", op.name))
				else
					notify("Failed to update yazi.toml: " .. tostring(err), "error")
				end
			end,
		}
	end

	-- Custom option
	rows[#rows + 1] = {
		on   = "i",
		desc = "Custom opener command…",
		act  = function()
			local cmd = ask("Opener command (use \"%s\" for files):", current and current.run or 'xdg-open "%s"')
			if not cmd or cmd == "" then return end
			if not cmd:find("%%s", 1, false) and not cmd:find("$@", 1, true) and not cmd:find("$1", 1, true) then
				cmd = cmd .. ' "%s"'
			end

			local is_tui = confirm("Terminal app?", "Does this opener run in the terminal (block = true)?")
			local desc_name = ask("Short name / description:", cmd:match("^%S+") or "Open")

			local ok, err = write_opener("open", {
				run    = cmd,
				desc   = (desc_name and desc_name ~= "") and desc_name or "Open",
				block  = is_tui,
				orphan = not is_tui,
				for_os = "linux",
			})
			if ok then
				notify(string.format("Opener set to %s (in yazi.toml)", cmd))
			else
				notify("Failed to update yazi.toml: " .. tostring(err), "error")
			end
		end,
	}

	local chosen = pick(assign_keys(rows))
	if chosen then chosen.act() end
end

local function set_reveal()
	local current = read_current_opener("reveal")

	local rows = {}
	for _, rv in ipairs(REVEALS) do
		local is_curr = current and (current.run == rv.run)
		rows[#rows + 1] = {
			on   = rv.on,
			desc = string.format("%s%s", rv.desc, is_curr and " [current]" or ""),
			act  = function()
				local ok, err = write_opener("reveal", {
					run    = rv.run,
					desc   = rv.name,
					orphan = rv.orphan,
					block  = rv.block,
					for_os = "linux",
				})
				if ok then
					notify(string.format("Reveal command set to %s (in yazi.toml)", rv.name))
				else
					notify("Failed to update yazi.toml: " .. tostring(err), "error")
				end
			end,
		}
	end

	-- Custom option
	rows[#rows + 1] = {
		on   = "i",
		desc = "Custom reveal command…",
		act  = function()
			local cmd = ask("Reveal command:", current and current.run or 'xdg-open "%d1"')
			if not cmd or cmd == "" then return end

			local desc_name = ask("Short name / description:", cmd:match("^%S+") or "Reveal")
			local ok, err = write_opener("reveal", {
				run    = cmd,
				desc   = (desc_name and desc_name ~= "") and desc_name or "Reveal",
				orphan = true,
				for_os = "linux",
			})
			if ok then
				notify(string.format("Reveal command set to %s (in yazi.toml)", cmd))
			else
				notify("Failed to update yazi.toml: " .. tostring(err), "error")
			end
		end,
	}

	local chosen = pick(assign_keys(rows))
	if chosen then chosen.act() end
end


--=============================================================================
-- Entry point
--=============================================================================

return {
	setup = function() end,

	entry = function(_, job)
		local ok, err = pcall(function()
			local arg = first_arg(job)
			if arg == "edit" or arg == "editor" then return set_editor() end
			if arg == "open" or arg == "opener" then return set_opener() end
			if arg == "reveal" then return set_reveal() end
			if arg then
				return notify(string.format("No such action: %s", tostring(arg)), "warn")
			end

			local curr_edit = read_current_opener("edit")
			local curr_open = read_current_opener("open")
			local curr_rev  = read_current_opener("reveal")

			local edit_str = curr_edit and (curr_edit.desc or curr_edit.run) or "$EDITOR"
			local open_str = curr_open and (curr_open.desc or curr_open.run) or "xdg-open"
			local rev_str  = curr_rev  and (curr_rev.desc  or curr_rev.run)  or "xdg-open"

			local rows = assign_keys {
				{
					on   = "e",
					desc = string.format("Default Editor (edit = %s)", edit_str),
					act  = set_editor,
				},
				{
					on   = "o",
					desc = string.format("Default Opener (open = %s)", open_str),
					act  = set_opener,
				},
				{
					on   = "r",
					desc = string.format("Reveal in file manager (reveal = %s)", rev_str),
					act  = set_reveal,
				},
			}

			local chosen = pick(rows)
			if chosen then chosen.act() end
		end)

		if not ok then
			if ya.err then pcall(ya.err, "ahrymx-defaults: " .. tostring(err)) end
			notify(tostring(err), "error")
		end
	end,
}
