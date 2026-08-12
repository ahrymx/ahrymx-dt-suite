-- ahrymx.yazi — Yazi setup
--
-- Keys live in keymap.toml; this file is only plugin configuration. The two
-- that need no setup call (ahrymx-smart-tab, ahrymx-wl-clipboard) are bound
-- straight from keymap.toml and don't appear here.

--=============================================================================
-- Layout
--=============================================================================

-- Frame around the panes, joined to whatever the layout underneath is doing.
require("ahrymx-bordered"):setup {
    -- Available values: ui.Border.PLAIN, ui.Border.ROUNDED
    type = ui.Border.ROUNDED,
}

-- `\` moves the preview under the file list. { list, preview } height split.
require("ahrymx-preview"):setup {
    ratio = { 1, 1 },
}

--=============================================================================
-- Prompts
--=============================================================================

require("ahrymx-confirm-open"):setup {
    threshold = 10, -- ask before opening this many files at once
}

require("ahrymx-confirm-quit"):setup()

--=============================================================================
-- Custom actions
--
-- Shell commands you author at runtime, filtered by the hovered file's type.
-- The action list itself lives in actions.toml next to this file — set
-- `actions_path` to keep it somewhere else.
--=============================================================================

require("ahrymx-actions"):setup {
    -- actions_path = "~/.config/yazi/actions.toml",
}

--=============================================================================
-- Bookmarks
--
-- `b` opens the menu: [b] bookmark this directory, [u] unbookmark, [g] go.
-- The list lives in bookmarks.toml next to this file.
--=============================================================================

require("ahrymx-bookmarks"):setup {
    -- bookmarks_path = "~/.config/yazi/bookmarks.toml",
}

--=============================================================================
-- Projects
--
-- A project is every open tab and its state. Saved ones live in
-- ~/.local/state/yazi/projects.json.
--
-- The braces are not optional: setup() indexes its argument without checking,
-- so `:setup()` with nothing at all errors on load.
--=============================================================================

require("ahrymx-projects"):setup {}

--=============================================================================
-- Defaults
--
-- It needs no configuration — setup() is a no-op — and is required here purely
-- so that it loads at startup along with everything else.
--
-- This plugin had a syntax error for its entire life and nothing said so. A
-- plugin loaded on demand is compiled when it is first invoked, and a module
-- that fails to compile leaves Yazi holding a task that can never finish: the
-- only symptom is "unfinished tasks, quit anyway?" naming a plugin, with no
-- line and no error. Required here, the same fault is an error dialog at
-- startup that names the file and the line.
--=============================================================================

require("ahrymx-defaults"):setup()

--=============================================================================
-- Groups
--
-- `,` opens the group list; each group opens its actions. Sticky groups stay
-- up so several actions can be fired in a row — <Esc> steps back out.
--
-- `run` takes keymap.toml syntax. Accelerators are assigned from each label
-- unless pinned with `on`.
--=============================================================================

require("ahrymx-groups"):setup {
    groups = {
        {
            on = "v",
            label = "View",
            hint = "how the list is drawn",
            items = {
                { on = ".", run = "hidden toggle", desc = "Hidden files" },
                { run = "linemode size",                    desc = "Linemode: size" },
                { run = "linemode mtime",                   desc = "Linemode: modified" },
                { run = "linemode none",                    desc = "Linemode: none" },
                { run = "sort natural --dir-first",         desc = "Sort: natural" },
                { run = "sort mtime --reverse --dir-first", desc = "Sort: modified" },
                { run = "sort size --reverse --dir-first",  desc = "Sort: size" },
            },
        },
        {
            on = "f",
            label = "Files",
            hint = "the hovered or selected files",
            sticky = false,
            items = {
                -- Yazi's own create: a trailing "/" makes it a directory, and
                -- a path with slashes in it creates the parents on the way.
                { on = "n", run = "create",           desc = "New file, or folder with a trailing /" },
                { run = "rename --cursor=before_ext", desc = "Rename" },
                { run = "open --interactive",         desc = "Open with…" },
                { run = "remove",                     desc = "Trash" },
                { run = "remove --permanently",       desc = "Delete permanently" },
                { run = "copy path",                  desc = "Copy full path" },
                { run = "copy filename",              desc = "Copy filename" },
                { run = "copy dirname",               desc = "Copy parent path" },
            },
        },
        {
            on = "g",
            label = "Go",
            hint = "jump somewhere",
            sticky = false,
            items = {
                { on = "j", run = "cd --interactive",                 desc = "Jump to a path…" },
                { run = "cd ~",                                       desc = "Home" },
                { run = { "cd ~/Downloads", "sort mtime --reverse" }, desc = "Downloads, newest first" },
                { run = "cd ~/Projects",                              desc = "Projects" },
                { run = "cd /",                                       desc = "Root" },
                -- Both ship with Yazi but want their binaries installed:
                -- { run = "plugin zoxide", desc = "Jump by frecency (zoxide)" },
                -- { run = "plugin fzf",    desc = "Search for a directory (fzf)" },
            },
        },
        {
            on = "b",
            label = "Bookmarks",
            hint = "directories, by category",
            sticky = false,
            items = {
                { run = "plugin ahrymx-bookmarks -- go",     desc = "Go to a bookmark" },
                { run = "plugin ahrymx-bookmarks -- add",    desc = "Bookmark this directory" },
                { run = "plugin ahrymx-bookmarks -- rename", desc = "Rename a bookmark" },
                { run = "plugin ahrymx-bookmarks -- remove", desc = "Unbookmark" },
            },
        },
        {
            on = "d",
            label = "Defaults",
            hint = "which app opens what",
            sticky = false,
            items = {
                { run = "plugin ahrymx-defaults -- set",    desc = "Default app for this file's type" },
                { run = "plugin ahrymx-defaults -- all",    desc = "…choose from every installed app" },
                { run = "plugin ahrymx-defaults -- export", desc = "Export a Yazi opener block" },
            },
        },
        {
            on = "t",
            label = "Tabs",
            sticky = false,
            items = {
                { run = "plugin ahrymx-smart-tab", desc = "Next tab, or create one" },
                { run = "tab_create --current",    desc = "New tab here" },
                { run = "close",                   desc = "Close tab" },
                { run = "tab_swap -1",             desc = "Move tab left" },
                { run = "tab_swap 1",              desc = "Move tab right" },
            },
        },
        {
            on = "p",
            label = "Projects",
            hint = "saved tab layouts",
            sticky = false,
            items = {
                { run = "plugin ahrymx-projects -- load",           desc = "Load a project" },
                { run = "plugin ahrymx-projects -- load_last",      desc = "Load the last project" },
                { run = "plugin ahrymx-projects -- save",           desc = "Save this project" },
                { run = "plugin ahrymx-projects -- delete",         desc = "Delete a project" },
                { run = "plugin ahrymx-projects -- merge current",  desc = "Merge this tab into another" },
                { run = "plugin ahrymx-projects -- merge all",      desc = "Merge this project into another" },
            },
        },
        {
            on = "a",
            label = "Actions",
            hint = "custom shell actions",
            sticky = false,
            items = {
                { run = "plugin ahrymx-actions",                 desc = "Browse by category" },
                { run = "plugin ahrymx-actions -- context",      desc = "What fits this file" },
                { run = "plugin ahrymx-actions -- edit-config",  desc = "Edit actions.toml" },
                { run = "plugin ahrymx-actions -- doctor",       desc = "Doctor" },
            },
        },
    },
}
