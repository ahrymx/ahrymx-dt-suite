#!/usr/bin/env bash
#
# Shared helpers for the conformance tests in this directory.
#
# Sourced, never run. The tests that use it ask the same two questions -- run
# this installer with these flags, and tell me what it says it places -- and a
# second copy of either answer is a second thing to keep right.
#
# The caller sets CONF_SCRATCH (a mktemp -d it owns) before sourcing, and must
# have sourced lib/meta.sh with META_REPO pointing at the checkout. There used
# to be a CONF_REPO as well, holding the same path a second time, and it went
# when conf_run started asking meta_dir where a package is instead of joining
# the repo root to a name itself.

# shellcheck shell=bash

# One scratch HOME, shared by every probe. Not one per package: two packages
# claiming the same destination is only visible if they are asked about the
# same HOME, and that comparison is the whole point of
# test_payload_conflicts.sh. Nothing here writes -- every probe is --payload,
# --status, --help or --dry-run -- so there is nothing to isolate.
conf_home() { printf '%s/home' "$CONF_SCRATCH"; }

# conf_run PKG ARGS... -- run that package's installer against the scratch
# HOME, so no probe can read or write the real one. Sets OUT, ERR and RC.
conf_run() {
    local pkg="$1" home dir
    shift

    # Loudly, because the alternative is a `cd` into an empty string, an
    # installer that is never run, and an RC of 127 attributed to whatever the
    # caller happened to be asserting. A name that does not resolve is a
    # mistake in the test, not a state of the repo. This is the shape that hid
    # test_waybar_asset_paths.sh skipping itself for a whole restructure.
    if ! dir="$(meta_dir "$pkg")"; then
        printf 'conf_run: no such package: %s\n' "$pkg" >&2
        RC=127
        return 1
    fi

    home="$(conf_home)"
    mkdir -p "$home"

    ( cd "$dir" \
      && HOME="$home" \
         XDG_CONFIG_HOME="$home/.config" \
         XDG_DATA_HOME="$home/.local/share" \
         XDG_STATE_HOME="$home/.local/state" \
         bash install.sh "$@" ) > "$CONF_SCRATCH/.out" 2> "$CONF_SCRATCH/.err"
    RC=$?
    # The three outputs of this function; which one a given test reads is its
    # business, so each looks unused from here.
    # shellcheck disable=SC2034
    OUT="$(cat "$CONF_SCRATCH/.out")"
    # shellcheck disable=SC2034
    ERR="$(cat "$CONF_SCRATCH/.err")"
}

# conf_payload_rows PKG [EXTRA ARGS...] -- the rows of --payload, verbatim.
conf_payload_rows() {
    local pkg="$1"
    shift
    conf_run "$pkg" "$@" --payload || return 1
    [ "$RC" -eq 0 ] || return 1
    # lib_payload_print writes "  KIND   DEST ...", two leading spaces. The
    # heading line has none, which is what separates them.
    printf '%s\n' "$OUT" | grep -E '^  [a-z]+ +[^ ]'
}

# conf_payload_dests PKG [EXTRA ARGS...] -- just the destination of each row.
conf_payload_dests() {
    conf_payload_rows "$@" | awk '{ print $2 }'
}

# conf_payload_kind_dests PKG KIND -- destinations of one kind only.
conf_payload_kind_dests() {
    local pkg="$1" kind="$2"
    shift 2
    conf_payload_rows "$pkg" "$@" | awk -v k="$kind" '$1 == k { print $2 }'
}
