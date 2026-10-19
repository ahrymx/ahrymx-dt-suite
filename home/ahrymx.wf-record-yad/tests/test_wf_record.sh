#!/usr/bin/env bash
# ==============================================================================
# Comprehensive Test Suite for wf-record-yad (YAD GUI & CLI Actions)
# ==============================================================================
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
BIN="$SCRIPT_DIR/wf-record-yad"

PASSED=0
FAILED=0

assert_eq() {
    local expected="$1"
    local actual="$2"
    local msg="${3:-Assertion failed}"
    if [[ "$expected" == "$actual" ]]; then
        echo -e "  \033[0;32m✓\033[0m $msg"
        PASSED=$((PASSED + 1))
    else
        echo -e "  \033[0;31m✗\033[0m $msg (Expected '$expected', got '$actual')"
        FAILED=$((FAILED + 1))
    fi
}

assert_contains() {
    local haystack="$1"
    local needle="$2"
    local msg="${3:-Assertion failed}"
    if [[ "$haystack" == *"$needle"* ]]; then
        echo -e "  \033[0;32m✓\033[0m $msg"
        PASSED=$((PASSED + 1))
    else
        echo -e "  \033[0;31m✗\033[0m $msg (Expected to contain '$needle')"
        FAILED=$((FAILED + 1))
    fi
}

assert_not_contains() {
    local haystack="$1"
    local needle="$2"
    local msg="${3:-Assertion failed}"
    if [[ "$haystack" != *"$needle"* ]]; then
        echo -e "  \033[0;32m✓\033[0m $msg"
        PASSED=$((PASSED + 1))
    else
        echo -e "  \033[0;31m✗\033[0m $msg (Expected NOT to contain '$needle')"
        FAILED=$((FAILED + 1))
    fi
}

echo "Running tests for wf-record-yad (YAD 14.100+ & 3 Main Actions)..."

# Test 1: Help & Version
echo "Test 1: Help and Version CLI outputs"
help_out=$("$BIN" --help)
assert_contains "$help_out" "USAGE:" "Help output contains USAGE"
assert_contains "$help_out" "wf-record-yad" "Help references wf-record-yad"
assert_contains "$help_out" "--full" "Help output lists --full"
assert_contains "$help_out" "--window" "Help output lists --window"
assert_contains "$help_out" "--region" "Help output lists --region"
assert_contains "$help_out" "--gif" "Help output lists --gif action"

ver_out=$("$BIN" --version)
assert_contains "$ver_out" "wf-record-yad version" "Version string matches wf-record-yad"

# Test 2: Actions listing
echo "Test 2: Action listing generation with 4 primary actions"
TEST_TMP=$(mktemp -d)
trap 'rm -rf "$TEST_TMP"' EXIT

cp "$BIN" "$TEST_TMP/wf-record-yad"
PORTABLE_BIN="$TEST_TMP/wf-record-yad"

# Every test below drives a self-contained copy of the script and asserts that
# state and recordings sit beside it, which is portable mode. The installed
# default (state under $XDG_STATE_HOME, recordings under Videos) is covered
# separately by Test 9b.
export WF_RECORD_YAD_PORTABLE=1

actions_out=$("$PORTABLE_BIN" --list-actions)
assert_contains "$actions_out" "Record Full Screen" "Action 1: Full Screen present"
assert_contains "$actions_out" "Record Selected Window" "Action 2: Selected Window present"
assert_contains "$actions_out" "Record Selected Region" "Action 3: Selected Region present"
assert_contains "$actions_out" "Record Animated GIF" "Action 4: Animated GIF present"

# Also check --list-menu alias
menu_out=$("$PORTABLE_BIN" --list-menu)
assert_contains "$menu_out" "Record Full Screen" "Alias --list-menu works"

# Test 3: Mock environment setup
mkdir -p "$TEST_TMP/bin"

# Mock wf-recorder
cat << 'EOF' > "$TEST_TMP/bin/wf-recorder"
#!/usr/bin/env bash
echo "MOCK_ARGS: $*" > "${MOCK_LOG:-/tmp/mock_wf.log}"
if [[ -n "${SLEEP_SEC:-}" ]]; then
    sleep "$SLEEP_SEC"
fi
exit 0
EOF
chmod +x "$TEST_TMP/bin/wf-recorder"

# Mock slurp
cat << 'EOF' > "$TEST_TMP/bin/slurp"
#!/usr/bin/env bash
echo "200,200 640x480"
EOF
chmod +x "$TEST_TMP/bin/slurp"

# Mock yad (defaults to version 14.100)
cat << 'EOF' > "$TEST_TMP/bin/yad"
#!/usr/bin/env bash
if [[ "$*" == *"--version"* ]]; then
    echo "${MOCK_YAD_VER:-14.100 (GTK+ 3.24.42)}"
    exit 0
fi
# Echo any arguments if needed
echo "YAD_CALLED: $*" >> "${MOCK_YAD_LOG:-/tmp/mock_yad.log}"
exit "${MOCK_YAD_EXIT:-0}"
EOF
chmod +x "$TEST_TMP/bin/yad"

export PATH="$TEST_TMP/bin:$PATH"
export MOCK_LOG="$TEST_TMP/mock.log"
export MOCK_YAD_LOG="$TEST_TMP/mock_yad.log"
export WF_RECORDER_NOTIFY=0
export WF_RECORDER_COPY_CLIPBOARD=0

# Test 4: YAD Version Validation Check (14.1, 14.2, 14.100, 15.0 vs < 14.1)
echo "Test 4: YAD Version Validation"
export MOCK_YAD_VER="14.100 (GTK+ 3.24.42)"
"$PORTABLE_BIN" --full -o "ver_14_100_test"
assert_contains "$(cat "$MOCK_LOG")" "ver_14_100_test" "Version 14.100 accepted"

export MOCK_YAD_VER="14.1 (GTK+ 3.24.42)"
"$PORTABLE_BIN" --full -o "ver_14_1_test"
assert_contains "$(cat "$MOCK_LOG")" "ver_14_1_test" "Version 14.1 accepted"

export MOCK_YAD_VER="15.0 (GTK+ 3.24.42)"
"$PORTABLE_BIN" --full -o "ver_15_0_test"
assert_contains "$(cat "$MOCK_LOG")" "ver_15_0_test" "Version 15.0 accepted"

# Older version check rejection
export MOCK_YAD_VER="13.0 (GTK+ 3.24.30)"
set +e
ver_err=$("$PORTABLE_BIN" --full -o "ver_13_fail" 2>&1)
ver_exit=$?
set -e
assert_contains "$ver_err" "YAD version >= 14.1 is required" "Version 13.0 rejected with clear error"
assert_eq "1" "$ver_exit" "Non-zero exit when YAD version < 14.1"

# Reset mock yad to 14.100
export MOCK_YAD_VER="14.100 (GTK+ 3.24.42)"

# Test 5: Execution of Action 1: Full Screen
echo "Test 5: Action 1 - Full Screen Video Recording"
"$PORTABLE_BIN" --full -o "full_test"
mock_output=$(cat "$MOCK_LOG")
assert_contains "$mock_output" "-c libx264" "Default video codec used"
assert_contains "$mock_output" "-r 60" "Default video FPS 60 used"
assert_contains "$mock_output" "-f $TEST_TMP/recordings/full_test.mp4" "Saved with .mp4 in portable recordings"

# Test 5b: Execution of Action: Window Selection
echo "Test 5b: Action - Window Selection Video Recording"
"$PORTABLE_BIN" --window -o "window_test"
mock_output=$(cat "$MOCK_LOG")
assert_contains "$mock_output" "-g 200,200 640x480" "Slurp window geometry used"
assert_contains "$mock_output" "-f $TEST_TMP/recordings/window_test.mp4" "Saved with .mp4 in portable recordings"

# Test 6: Execution of Action 2: Region Selection
echo "Test 6: Action 2 - Region Selection Video Recording"
"$PORTABLE_BIN" --region -o "region_test"
mock_output=$(cat "$MOCK_LOG")
assert_contains "$mock_output" "-g 200,200 640x480" "Slurp geometry used"
assert_contains "$mock_output" "-f $TEST_TMP/recordings/region_test.mp4" "Saved with .mp4 in portable recordings"

# Test 7: Execution of Action 3: Animated GIF (Dedicated GIF Parameters)
echo "Test 7: Action 3 - Animated GIF Recording with dedicated parameters"
"$PORTABLE_BIN" --gif -o "animation"
mock_output=$(cat "$MOCK_LOG")
assert_contains "$mock_output" "-c gif" "GIF codec used"
assert_contains "$mock_output" "-m gif" "GIF muxer container used"
assert_contains "$mock_output" "-r 15" "Dedicated GIF 15 FPS used"
assert_contains "$mock_output" "-g 200,200 640x480" "Slurp geometry used for GIF"
assert_contains "$mock_output" "-f $TEST_TMP/recordings/animation.gif" "Automatic .gif extension applied"
assert_not_contains "$mock_output" "-a" "Audio is muted for GIF recordings"

# Test 8: Active session detection & graceful stop
echo "Test 8: Active session detection & stop"
export SLEEP_SEC=10
"$PORTABLE_BIN" --gif -o "bg_gif.gif" &
BG_PID=$!
sleep 0.5

status_running=$("$PORTABLE_BIN" --status || true)
assert_contains "$status_running" "Recording in progress" "Active status detected for GIF"

stop_running=$("$PORTABLE_BIN" --stop)
assert_contains "$stop_running" "Stopping wf-recorder" "Stop signal delivered"
unset SLEEP_SEC
wait "$BG_PID" 2>/dev/null || true

# Test 9: State Persistence, portable mode (state next to the script)
echo "Test 9: State Persistence (portable mode)"
"$PORTABLE_BIN" --cycle-res
state_content=$(cat "$TEST_TMP/.wf-record-yad.state")
assert_contains "$state_content" "STATE_RES=\"1080p FHD\"" "State file saved with updated resolution"
assert_contains "$state_content" "STATE_FLOAT=\"1\"" "Default STATE_FLOAT is preserved in state"

# Test 9b: by default state goes to $XDG_STATE_HOME, never next to the script.
# The script is normally symlinked from a git checkout, so writing beside it
# would dirty the repo.
echo "Test 9b: State Persistence (default XDG location)"
XDG_STATE_TMP="$TEST_TMP/xdg-state"
XDG_CLEAN_DIR=$(mktemp -d)
cp "$BIN" "$XDG_CLEAN_DIR/wf-record-yad"
WF_RECORD_YAD_PORTABLE=0 XDG_STATE_HOME="$XDG_STATE_TMP" "$XDG_CLEAN_DIR/wf-record-yad" --cycle-res
if [[ -f "$XDG_STATE_TMP/wf-record-yad/state" ]]; then
    assert_eq "present" "present" "State written under \$XDG_STATE_HOME"
else
    assert_eq "missing" "present" "State written under \$XDG_STATE_HOME"
fi
xdg_state_content=$(cat "$XDG_STATE_TMP/wf-record-yad/state")
assert_contains "$xdg_state_content" "STATE_RES=\"1080p FHD\"" "XDG state file records the new resolution"
if [[ -e "$XDG_CLEAN_DIR/.wf-record-yad.state" ]]; then
    assert_eq "found" "absent" "No state file written next to the script by default"
else
    assert_eq "absent" "absent" "No state file written next to the script by default"
fi
rm -rf "$XDG_CLEAN_DIR"

# Test 10: Float Mode Window Parameters for Tiling Window Managers
echo "Test 10: Float Mode parameters (default on)"
rm -f "$MOCK_YAD_LOG"
export WAYLAND_DISPLAY="wayland-1"
export MOCK_YAD_EXIT=1 # Exit dialog loop
"$PORTABLE_BIN" --float || true
yad_launch_log=$(cat "$MOCK_YAD_LOG")
assert_contains "$yad_launch_log" "--window-type=dialog" "Float mode sets --window-type=dialog"
assert_contains "$yad_launch_log" "--fixed" "Float mode sets --fixed size hint"
assert_contains "$yad_launch_log" "--center" "Float mode centers dialog"

# Test 11: No-Float Mode (Tile mode)
echo "Test 11: No-Float Mode (--no-float)"
rm -f "$MOCK_YAD_LOG"
"$PORTABLE_BIN" --no-float || true
yad_tile_log=$(cat "$MOCK_YAD_LOG")
assert_contains "$yad_tile_log" "--window-type=normal" "--no-float uses --window-type=normal"
assert_not_contains "$yad_tile_log" "--fixed" "--no-float omits --fixed"

# Test 12: Always On Top Flag
echo "Test 12: Always On Top flag (--on-top)"
rm -f "$MOCK_YAD_LOG"
"$PORTABLE_BIN" --float --on-top || true
yad_ontop_log=$(cat "$MOCK_YAD_LOG")
assert_contains "$yad_ontop_log" "--on-top" "--on-top flag passed to yad"
unset WAYLAND_DISPLAY

# Test 13: Waybar Module JSON Output (--waybar)
echo "Test 13: Waybar module output (--waybar) idle and recording"
waybar_idle=$("$PORTABLE_BIN" --waybar)
assert_contains "$waybar_idle" '"class":"idle"' "Waybar idle output has class idle"
assert_contains "$waybar_idle" '"alt":"idle"' "Waybar idle output has alt idle"
assert_contains "$waybar_idle" '"text":""' "Waybar idle output has idle icon"

if command -v jq >/dev/null 2>&1; then
    echo "$waybar_idle" | jq . >/dev/null
    assert_eq "0" "$?" "Waybar idle output is valid JSON"
fi

# Active recording state
export SLEEP_SEC=10
"$PORTABLE_BIN" --full -o "waybar_rec_test" &
BG_REC_PID=$!
sleep 0.5

waybar_rec=$("$PORTABLE_BIN" --waybar)
assert_contains "$waybar_rec" '"class":"recording"' "Waybar active output has class recording"
assert_contains "$waybar_rec" '"alt":"recording"' "Waybar active output has alt recording"
assert_contains "$waybar_rec" '"text":"● REC"' "Waybar active output has REC text"

if command -v jq >/dev/null 2>&1; then
    echo "$waybar_rec" | jq . >/dev/null
    assert_eq "0" "$?" "Waybar recording output is valid JSON"
fi

"$PORTABLE_BIN" --stop >/dev/null 2>&1 || true
unset SLEEP_SEC
wait "$BG_REC_PID" 2>/dev/null || true

echo "--------------------------------------------------------"
echo -e "Test Results: \033[0;32m$PASSED passed\033[0m, \033[0;31m$FAILED failed\033[0m"

if [[ "$FAILED" -gt 0 ]]; then
    exit 1
fi
