--- @since 26.1.22

local THRESHOLD_DEFAULT = 10

local get_context = ya.sync(function(state)
	local hovered = cx.active.current.hovered
	local num_selected = 0
	if cx.active.selected then
		for _ in pairs(cx.active.selected) do
			num_selected = num_selected + 1
		end
	end
	return {
		threshold = state.threshold,
		-- `mode.is_visual` was deprecated in yazi#4101; visual is "not normal".
		is_visual = not cx.active.mode.is_normal,
		num_selected = num_selected,
		hovered_dir = hovered ~= nil and hovered.cha.is_dir or false,
	}
end)

-- Plugin args moved from `entry(self, args)` to `entry(self, job)` in 25.x.
local function first_arg(job)
	if type(job) ~= "table" then return nil end
	if type(job.args) == "table" then return job.args[1] end
	return job[1]
end

local function setup(state, opts)
	if opts then
		state.threshold = opts.threshold
	end
end

-- Without an argument this opens the picker; `-- direct` opens with whatever
-- the file type's first opener is. Both go through the count confirmation:
-- picking one application still opens every selected file with it.
local function entry(_, job)
	local context = get_context()
	local direct = first_arg(job) == "direct"

	if context.is_visual then
		ya.emit("escape", { visual = true })
	end

	local answer = true
	if context.num_selected >= (context.threshold or THRESHOLD_DEFAULT) then
		answer = ya.confirm({
			pos = { "center", w = 40, h = 10 },
			title = "Open?",
			body = "Open " .. context.num_selected .. " files?",
		})
	end

	if not answer then
		return
	end

	-- A directory is a place, not a file: Enter should walk into it rather than
	-- ask which application ought to open it.
	if context.hovered_dir and context.num_selected == 0 then
		return ya.emit("enter", {})
	end

	if direct then
		if context.num_selected > 0 then
			return ya.emit("open", {})
		else
			return ya.emit("open", { hovered = true })
		end
	else
		if context.num_selected > 0 then
			return ya.emit("open", { interactive = true })
		else
			return ya.emit("open", { interactive = true, hovered = true })
		end
	end
end

return { entry = entry, setup = setup }
