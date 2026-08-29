#!/usr/bin/env bash
# ==============================================================================
# Comprehensive Test Suite for wf-record-fzf (3 Main Actions: Full/Region/GIF)
# ==============================================================================
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
BIN="$SCRIPT_DIR/wf-record-fzf"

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

echo "Running tests for wf-record-fzf (3 Main Actions)..."

# Test 1: Help & Version
echo "Test 1: Help and Version CLI outputs"
help_out=$("$BIN" --help)
assert_contains "$help_out" "USAGE:" "Help output contains USAGE"
assert_contains "$help_out" "--full" "Help output lists --full"
assert_contains "$help_out" "--region" "Help output lists --region"
assert_contains "$help_out" "--gif" "Help output lists --gif action"

# Test 2: Menu contains all 3 primary actions
echo "Test 2: List menu generation with 3 primary actions"
TEST_TMP=$(mktemp -d)
trap 'rm -rf "$TEST_TMP"' EXIT

cp "$BIN" "$TEST_TMP/wf-record-fzf"
PORTABLE_BIN="$TEST_TMP/wf-record-fzf"

menu_out=$("$PORTABLE_BIN" --list-menu)
assert_contains "$menu_out" "Record Full Screen" "Action 1: Full Screen present"
assert_contains "$menu_out" "Record Selected Region" "Action 2: Selected Region present"
assert_contains "$menu_out" "Record Animated GIF" "Action 3: Animated GIF present"

# Test 3: Mock environment setup
mkdir -p "$TEST_TMP/bin"
cat << 'EOF' > "$TEST_TMP/bin/wf-recorder"
#!/usr/bin/env bash
echo "MOCK_ARGS: $*" > "${MOCK_LOG:-/tmp/mock_wf.log}"
if [[ -n "${SLEEP_SEC:-}" ]]; then
    sleep "$SLEEP_SEC"
fi
exit 0
EOF
chmod +x "$TEST_TMP/bin/wf-recorder"

cat << 'EOF' > "$TEST_TMP/bin/slurp"
#!/usr/bin/env bash
echo "200,200 640x480"
EOF
chmod +x "$TEST_TMP/bin/slurp"

export PATH="$TEST_TMP/bin:$PATH"
export MOCK_LOG="$TEST_TMP/mock.log"
export WF_RECORDER_NOTIFY=0
export WF_RECORDER_COPY_CLIPBOARD=0

# Test 4: Execution of Action 1: Full Screen
echo "Test 4: Action 1 - Full Screen Video Recording"
"$PORTABLE_BIN" --full -o "full_test"
mock_output=$(cat "$MOCK_LOG")
assert_contains "$mock_output" "-c libx264" "Default video codec used"
assert_contains "$mock_output" "-r 60" "Default video FPS 60 used"
assert_contains "$mock_output" "-f $TEST_TMP/recordings/full_test.mp4" "Saved with .mp4 in portable recordings"

# Test 5: Execution of Action 2: Region Selection
echo "Test 5: Action 2 - Region Selection Video Recording"
"$PORTABLE_BIN" --region -o "region_test"
mock_output=$(cat "$MOCK_LOG")
assert_contains "$mock_output" "-g 200,200 640x480" "Slurp geometry used"
assert_contains "$mock_output" "-f $TEST_TMP/recordings/region_test.mp4" "Saved with .mp4 in portable recordings"

# Test 6: Execution of Action 3: Animated GIF (Dedicated GIF Parameters)
echo "Test 6: Action 3 - Animated GIF Recording with dedicated parameters"
"$PORTABLE_BIN" --gif -o "animation"
mock_output=$(cat "$MOCK_LOG")
assert_contains "$mock_output" "-c gif" "GIF codec used"
assert_contains "$mock_output" "-m gif" "GIF muxer container used"
assert_contains "$mock_output" "-r 15" "Dedicated GIF 15 FPS used"
assert_contains "$mock_output" "-g 200,200 640x480" "Slurp geometry used for GIF"
assert_contains "$mock_output" "-f $TEST_TMP/recordings/animation.gif" "Automatic .gif extension applied"
assert_not_contains "$mock_output" "-a" "Audio is muted for GIF recordings"

# Test 7: Active session detection & graceful stop
echo "Test 7: Active session detection & stop"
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

echo "--------------------------------------------------------"
echo -e "Test Results: \033[0;32m$PASSED passed\033[0m, \033[0;31m$FAILED failed\033[0m"

if [[ "$FAILED" -gt 0 ]]; then
    exit 1
fi
