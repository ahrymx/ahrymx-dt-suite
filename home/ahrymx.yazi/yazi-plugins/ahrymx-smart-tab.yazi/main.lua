--- @sync entry

local function parse_step(job)
	if type(job) ~= "table" then
		return nil
	end
	local args = type(job.args) == "table" and job.args or job
	local first = args[1]
	if not first then
		return nil
	end

	if first == "move" or first == "swap" then
		local second = args[2]
		if second == "left" or second == "prev" or second == "<" or second == "{" then
			return -1
		elseif second == "right" or second == "next" or second == ">" or second == "}" then
			return 1
		end
		return tonumber(second) or 1
	end

	if first == "left" or first == "prev" or first == "<" or first == "{" or first == "move_left" or first == "move-left" then
		return -1
	elseif first == "right" or first == "next" or first == ">" or first == "}" or first == "move_right" or first == "move-right" then
		return 1
	end

	return tonumber(first)
end

return {
	entry = function(_, job)
		local step = parse_step(job)
		if step then
			if #cx.tabs > 1 then
				ya.emit("tab_swap", { step })
			end
		else
			if cx.tabs.idx >= #cx.tabs then
				ya.emit("tab_create", { current = true })
			else
				ya.emit("tab_switch", { 1, relative = true })
			end
		end
	end,
}
