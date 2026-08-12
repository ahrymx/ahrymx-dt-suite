-- Meant to run at async context. (yazi system-clipboard)

-- A GTK file manager — Thunar, Nautilus, PCManFM — pastes files from
-- `x-special/gnome-copied-files`: an action line, then the URIs. Everything
-- else that takes files reads `text/uri-list`. wl-copy advertises one type per
-- invocation, so this is a choice rather than both at once, and the default is
-- the one that makes Paste light up in a file manager.
local FORMATS = {
	files = { mime = "x-special/gnome-copied-files", action = "copy" },
	cut   = { mime = "x-special/gnome-copied-files", action = "cut" },
	uris  = { mime = "text/uri-list" },
}
local DEFAULT_FORMAT = "files"

-- Plugin args moved from `entry(self, args)` to `entry(self, job)` in 25.x.
local function first_arg(job)
	if type(job) ~= "table" then return nil end
	if type(job.args) == "table" then return job.args[1] end
	return job[1]
end

local function notify(content, level)
	ya.notify({ title = "System Clipboard", content = content, level = level or "info", timeout = 5 })
end

local selected_or_hovered = ya.sync(function()
	local tab, paths = cx.active, {}
	for _, u in pairs(tab.selected) do
		paths[#paths + 1] = tostring(u)
	end
	if #paths == 0 and tab.current.hovered then
		paths[1] = tostring(tab.current.hovered.url)
	end
	return paths
end)

-- Each path must be URI-encoded and prefixed with "file://".
local function encode_uri(uri)
	return uri:gsub("([^%w%-%._~:/])", function(c)
		return string.format("%%%02X", string.byte(c))
	end)
end

local function payload(format, urls)
	local uris = {}
	for i, path in ipairs(urls) do
		uris[i] = "file://" .. encode_uri(path)
	end

	if format.action then
		-- "copy" or "cut", then one URI per line. No trailing newline: GTK
		-- reads it back as an empty entry.
		return format.action .. "\n" .. table.concat(uris, "\n")
	end

	-- text/uri-list is CRLF-terminated, final line included.
	return table.concat(uris, "\r\n") .. "\r\n"
end

return {
	-- `plugin ahrymx-wl-clipboard` copies for file managers; `-- uris` copies a
	-- plain text/uri-list for everything else.
	entry = function(_, job)
		ya.emit("escape", { visual = true })

		local urls = selected_or_hovered()
		if #urls == 0 then
			return notify("No file selected", "warn")
		end

		local name = first_arg(job) or DEFAULT_FORMAT
		local format = FORMATS[name]
		if not format then
			return notify(string.format("No such format: %s (files, cut, uris)", tostring(name)), "warn")
		end

		-- spawn() returns nil plus an error when wl-copy isn't installed, so it
		-- has to be checked before :wait() is called on it.
		local child, spawn_err = Command("wl-copy")
			:arg("--type")
			:arg(format.mime)
			:arg(payload(format, urls))
			:spawn()

		if not child then
			return notify(string.format("Could not run wl-copy: %s", tostring(spawn_err)), "error")
		end

		local status, wait_err = child:wait()

		-- Upstream tested `status or status.succes` — true whenever the command
		-- ran at all, misspelled, and paired with an error branch that fired as
		-- well. A failed copy reported both success and failure.
		if status and status.success then
			notify(string.format("Copied %d file(s) to the clipboard, as %s", #urls, format.mime))
		else
			notify(string.format("Could not copy the file(s): %s",
				tostring(status and status.code or wait_err)), "error")
		end
	end,
}
