#!/usr/bin/env bash
#
# ahrymx.yazi — verify the repo before Yazi has to.
#
# Yazi reports a broken config as a dialog at startup, or as a plugin that
# quietly does nothing. Everything here is checkable beforehand.
#
#   ./check.sh            run every check
#   ./check.sh --quiet    only report problems
#
# Exits non-zero if anything failed. Warnings don't fail the run.

# Deliberately not `set -e`: every check runs, and the exit status is the
# summary rather than whichever check tripped first. The reporting, the --quiet
# handling and the summary line come from lib/check.sh, which all six packages
# share.
#
# Proved to bite -- each of these was planted, the script went red, and the
# file was put back:
#   - a require() for a plugin that is not shipped
#   - one key bound twice in keymap.toml
#
set -uo pipefail

REPO="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)"
cd -- "$REPO" || exit 1

# Walk up for the shared library rather than assuming a depth, so this keeps
# working if the package moves. Runs standalone; ./check is not required.
REPO_ROOT="$REPO"
while [ "$REPO_ROOT" != / ] && [ ! -f "$REPO_ROOT/lib/check.sh" ]; do
    REPO_ROOT="$(dirname -- "$REPO_ROOT")"
done
if [ ! -f "$REPO_ROOT/lib/check.sh" ]; then
    printf 'error: cannot find lib/check.sh above %s\n' "$REPO" >&2
    exit 1
fi
# shellcheck source-path=SCRIPTDIR/../..
# shellcheck source=lib/check.sh
. "$REPO_ROOT/lib/check.sh"

chk_parse_args "$@"

# Plugins that ship with Yazi, so a reference to them resolves to nothing here.
BUNDLED="zoxide fzf extract mime noop session"

plugin_dirs() {
	find yazi-plugins -maxdepth 1 -mindepth 1 -type d -name '*.yazi' | sort
}

# Strip comments before looking for anything. In init.lua that also truncates a
# line at an inline `-- arg`, which is harmless: the plugin name comes first.
uncomment_lua()  { sed 's/--.*$//' "$1"; }
uncomment_toml() { sed 's/#.*$//' "$1"; }

resolves() {
	local name=$1 b
	[ -d "yazi-plugins/$name.yazi" ] && return 0
	for b in $BUNDLED; do
		[ "$name" = "$b" ] && return 0
	done
	return 1
}

#==============================================================================
head_ "Packaging"
#==============================================================================

count=0
while IFS= read -r dir; do
	count=$((count + 1))
	name=$(basename -- "$dir")

	if [ ! -f "$dir/main.lua" ]; then
		bad "$name has no main.lua"
		continue
	fi
	for f in README.md LICENSE; do
		[ -f "$dir/$f" ] || warn "$name has no $f"
	done
done < <(plugin_dirs)

if [ "$count" -eq 0 ]; then
	bad "no plugins found in yazi-plugins/"
else
	ok "$count plugin(s)"
fi

#==============================================================================
head_ "Plugin names"
#
# The check that catches a plugin renamed on disk but not in the config — the
# failure Yazi reports as a keybinding that silently does nothing.
#==============================================================================

referenced=$(
	{
		uncomment_toml keymap.toml
		uncomment_lua init.lua
	} | grep -oE 'plugin [a-zA-Z0-9_-]+' | awk '{ print $2 }' | sort -u
)

for name in $referenced; do
	if resolves "$name"; then
		ok "plugin $name"
	else
		bad "plugin $name is referenced but yazi-plugins/$name.yazi does not exist"
	fi
done

#==============================================================================
head_ "init.lua"
#==============================================================================

required=$(uncomment_lua init.lua | grep -oE 'require\("[^"]+"\)' | sed 's/require("//; s/")//' | sort -u)

for name in $required; do
	if [ ! -d "yazi-plugins/$name.yazi" ]; then
		bad "require(\"$name\") but yazi-plugins/$name.yazi does not exist"
		continue
	fi

	# `require("x"):setup{}` on a plugin that returns only `entry` is a load-time
	# error, and it's an easy mistake: two of these plugins have no setup.
	if grep -q "require(\"$name\"):setup" < <(uncomment_lua init.lua); then
		if grep -q 'setup' "yazi-plugins/$name.yazi/main.lua"; then
			ok "require(\"$name\"):setup"
		else
			bad "init.lua calls setup() on $name, which doesn't define one"
		fi
	else
		ok "require(\"$name\")"
	fi
done

# A plugin that takes options but is never set up is usually an oversight.
while IFS= read -r dir; do
	name=$(basename -- "$dir" .yazi)
	if grep -q 'setup = function(state, opts)\|function setup(state, opts)\|function setup(_, opts)' "$dir/main.lua" 2>/dev/null; then
		grep -qx "$name" <<< "$required" || warn "$name takes setup options but init.lua never requires it"
	fi
done < <(plugin_dirs)

#==============================================================================
head_ "Keybindings"
#==============================================================================

dupes=$(uncomment_toml keymap.toml | grep -oE '^on[[:space:]]*=.*' | sed 's/^on[[:space:]]*=[[:space:]]*//' | sort | uniq -d)
if [ -n "$dupes" ]; then
	while IFS= read -r d; do
		bad "$d is bound more than once"
	done <<<"$dupes"
else
	binds=$(uncomment_toml keymap.toml | grep -cE '^on[[:space:]]*=')
	ok "$binds binding(s), none duplicated"
fi

#==============================================================================
head_ "TOML"
#==============================================================================

for f in keymap.toml yazi.toml; do
	chk_toml "$f"
done

#==============================================================================
head_ "Lua"
#
# The most valuable check here, and for a long time the one that was skipped.
#
# A plugin init.lua doesn't require is compiled the first time it's invoked. A
# syntax error then doesn't announce itself: Yazi creates the task, the module
# fails to load, the task never finishes, and all you see is "unfinished tasks,
# quit anyway?" with no clue which plugin or which line. That is a whole
# afternoon if nothing compiles the file first.
#
# Yazi embeds its own Lua, so this needs a compiler from somewhere. Any of the
# three below will do; a standalone `lua` is the easiest to get.
#==============================================================================

lua_check() {
	# $1 file. Echoes the error, returns non-zero on failure.
	if [ -n "$LUAC" ]; then
		"$LUAC" -p "$1" 2>&1
	elif [ -n "$LUA" ]; then
		"$LUA" -e 'local f, e = loadfile(arg[1]); if not f then io.stderr:write(e) os.exit(1) end' "$1" 2>&1
	else
		python3 - "$1" <<-'PY' 2>&1
			import sys, lupa
			try:
			    lupa.LuaRuntime().compile(open(sys.argv[1]).read(), name=sys.argv[1].encode())
			except lupa.LuaSyntaxError as e:
			    sys.stderr.write(str(e).strip().splitlines()[-1] + "\n")
			    sys.exit(1)
		PY
	fi
}

LUAC=$(command -v luac || command -v luac5.4 || true)
LUA=$(command -v lua || command -v lua5.4 || command -v luajit || true)
LUPA=""
if [ -z "$LUAC$LUA" ] && python3 -c 'import lupa' 2>/dev/null; then
	LUPA=1
fi

if [ -n "$LUAC$LUA$LUPA" ]; then
	while IFS= read -r dir; do
		name=$(basename -- "$dir")
		for f in "$dir"/*.lua; do
			[ -f "$f" ] || continue
			if err=$(lua_check "$f"); then
				ok "$name/$(basename -- "$f")"
			else
				bad "$(printf '%s' "$err" | tail -1)"
			fi
		done
	done < <(plugin_dirs)

	if err=$(lua_check init.lua); then
		ok "init.lua"
	else
		bad "$(printf '%s' "$err" | tail -1)"
	fi
else
	warn "no Lua compiler — syntax NOT checked, the one failure Yazi reports worst"
	say "        install any of: lua, luac, or python3 -m pip install lupa"
fi

#==============================================================================

chk_summary
