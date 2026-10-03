#!/usr/bin/env bash
# =============================================================================
# Test Suite for devpods CLI
# =============================================================================
# shellcheck disable=SC2317
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
DEVPODS_BIN="$(cd "$SCRIPT_DIR/.." && pwd)/devpods"
TEST_TEMP_DIR="$(mktemp -d /tmp/devpods-test-XXXXXX)"

trap 'rm -rf "$TEST_TEMP_DIR"' EXIT

TESTS_RUN=0
TESTS_PASSED=0
TESTS_FAILED=0

# Formatting
CLR_RESET="\033[0m"
CLR_GREEN="\033[1;32m"
CLR_RED="\033[1;31m"
CLR_YELLOW="\033[1;33m"
CLR_CYAN="\033[1;36m"

assert_equal() {
    local expected="$1"
    local actual="$2"
    local message="${3:-assertion failed}"

    if [ "$expected" = "$actual" ]; then
        return 0
    else
        echo -e "${CLR_RED}FAIL:${CLR_RESET} $message" >&2
        echo "  Expected: '$expected'" >&2
        echo "  Actual:   '$actual'" >&2
        return 1
    fi
}

assert_contains() {
    local haystack="$1"
    local needle="$2"
    local message="${3:-assertion failed}"

    local clean_haystack
    clean_haystack="$(echo "$haystack" | sed -r 's/\x1B\[[0-9;]*[mK]//g')"

    if [[ "$clean_haystack" == *"$needle"* ]]; then
        return 0
    else
        echo -e "${CLR_RED}FAIL:${CLR_RESET} $message" >&2
        echo "  Expected to contain: '$needle'" >&2
        echo "  Actual content:      '$clean_haystack'" >&2
        return 1
    fi
}

run_test() {
    local test_name="$1"
    shift
    TESTS_RUN=$((TESTS_RUN + 1))
    echo -ne "Running ${CLR_CYAN}${test_name}${CLR_RESET}... "
    if "$@"; then
        echo -e "${CLR_GREEN}PASS${CLR_RESET}"
        TESTS_PASSED=$((TESTS_PASSED + 1))
    else
        echo -e "${CLR_RED}FAIL${CLR_RESET}"
        TESTS_FAILED=$((TESTS_FAILED + 1))
    fi
}

# -----------------------------------------------------------------------------
# Setup Mock Test Environment
# -----------------------------------------------------------------------------
MOCK_ROOT="$TEST_TEMP_DIR/containers"
mkdir -p "$MOCK_ROOT/env-a/workspaces/project-1"
mkdir -p "$MOCK_ROOT/env-a/workspaces/project-2"
touch "$MOCK_ROOT/env-a/Containerfile"

mkdir -p "$MOCK_ROOT/env-b/workspaces"
touch "$MOCK_ROOT/env-b/Dockerfile"

# -----------------------------------------------------------------------------
# Tests
# -----------------------------------------------------------------------------
test_help_flag() {
    local out
    out="$("$DEVPODS_BIN" --help)"
    assert_contains "$out" "USAGE:" "Help output missing USAGE header"
    assert_contains "$out" "--dry-run" "Help output missing --dry-run option"
}

test_version_flag() {
    local out
    out="$("$DEVPODS_BIN" -v)"
    assert_contains "$out" "devpods version" "Version flag output incorrect"
}

test_missing_podman_dependency() {
    local out code=0 stub_bin="$TEST_TEMP_DIR/stub-bin"

    # podman has to be genuinely absent, so this builds a PATH that contains
    # nothing but bash rather than trimming PATH down to /bin:/usr/bin as it
    # used to. A stub on PATH can make a command appear, never disappear, so
    # restricting PATH is the only way to take one away -- and /usr/bin/podman
    # exists on plenty of hosts (every ubuntu-latest GitHub runner, for one),
    # where the old form found podman and the assertion below failed.
    #
    # bash is in there because devpods' shebang is `#!/usr/bin/env bash`: with
    # an empty PATH, env cannot resolve the interpreter and exits 127 having
    # printed nothing. 127 is also what the dependency check exits with, so
    # that failure would satisfy the exit-code assertion while never running
    # a line of devpods. Hence the precondition assertions, and hence the
    # message assertion carrying the real weight here.
    mkdir -p "$stub_bin"
    ln -sf "$(command -v bash)" "$stub_bin/bash"

    assert_equal "" "$(PATH="$stub_bin" command -v podman || true)" \
        "stub PATH must not contain podman"
    assert_equal "ok" "$(PATH="$stub_bin" bash -c 'echo ok')" \
        "stub PATH must be able to run bash"

    out="$(PATH="$stub_bin" DEVPODS_SKIP_DEP_CHECK=0 "$DEVPODS_BIN" env-a project-1 2>&1)" || code=$?
    assert_equal 127 "$code" "Expected exit code 127 for missing dependency"
    assert_contains "$out" "Missing required dependencies: podman" "Expected missing podman warning"
}

test_list_environments() {
    local out
    out="$(DEVPODS_ROOT="$MOCK_ROOT" "$DEVPODS_BIN" --list)"
    assert_contains "$out" "env-a" "List should contain env-a"
    assert_contains "$out" "project-1" "List should contain project-1"
    assert_contains "$out" "env-b" "List should contain env-b"
    assert_contains "$out" "(no workspaces yet)" "List should show no workspaces for env-b"
}

test_dry_run_execution() {
    local out
    out="$(DEVPODS_ROOT="$MOCK_ROOT" "$DEVPODS_BIN" env-a project-1 --dry-run)"
    assert_contains "$out" "devpod-env-a:latest" "Image name incorrect in dry-run"
    assert_contains "$out" "devpod-env-a-project-1" "Container name incorrect in dry-run"
    assert_contains "$out" "--userns=keep-id" "Missing rootless userns argument"
    assert_contains "$out" "/workspace:Z" "Missing SELinux mount label"
    assert_contains "$out" "-w /workspace" "Missing working directory setting"
}

test_case_normalization_and_sanitization() {
    local out
    out="$(DEVPODS_ROOT="$MOCK_ROOT" "$DEVPODS_BIN" ENV-A "my project" --dry-run)"
    # Image name must be lowercase
    assert_contains "$out" "devpod-env-a:latest" "Image name not lowercased"
    # Workspace sanitized to underscore
    assert_contains "$out" "my_project" "Workspace name not sanitized"
    # Container name sanitized
    assert_contains "$out" "devpod-env-a-my_project" "Container name not normalized"
}

test_rebuild_flag() {
    local out
    # Image exists, but --rebuild should force podman build
    out="$(DEVPODS_ROOT="$MOCK_ROOT" DEVPODS_MOCK_IMAGE_EXISTS=1 "$DEVPODS_BIN" env-a project-1 --rebuild --dry-run)"
    assert_contains "$out" "podman build -t devpod-env-a:latest" "Rebuild flag should trigger podman build"
}

test_skip_build_when_image_exists() {
    local out
    # Image exists, no --rebuild, so build should not appear in dry-run
    out="$(DEVPODS_ROOT="$MOCK_ROOT" DEVPODS_MOCK_IMAGE_EXISTS=1 "$DEVPODS_BIN" env-a project-1 --dry-run)"
    if [[ "$out" == *"podman build"* ]]; then
        echo "Build was triggered despite image existing" >&2
        return 1
    fi
    assert_contains "$out" "podman run" "Should launch container without building"
}

test_reattach_running_container() {
    local out
    # Mock container running
    out="$(DEVPODS_ROOT="$MOCK_ROOT" DEVPODS_MOCK_IMAGE_EXISTS=1 DEVPODS_MOCK_RUNNING=1 "$DEVPODS_BIN" env-a project-1 --dry-run)"
    assert_contains "$out" "already running. Re-attaching..." "Should detect running container"
    assert_contains "$out" "podman exec -it devpod-env-a-project-1" "Should issue podman exec"
}

test_reattach_with_passthrough_command() {
    local out
    out="$(DEVPODS_ROOT="$MOCK_ROOT" DEVPODS_MOCK_IMAGE_EXISTS=1 DEVPODS_MOCK_RUNNING=1 "$DEVPODS_BIN" env-a project-1 --dry-run -- htop)"
    assert_contains "$out" "podman exec -it devpod-env-a-project-1 htop" "Passthrough args should be forwarded to exec"
}

test_workspace_directory_auto_creation() {
    local new_ws_dir="$MOCK_ROOT/env-a/workspaces/brand-new-project"
    rm -rf "$new_ws_dir"

    # Run in mock mode (without dry-run to test actual filesystem directory creation)
    DEVPODS_ROOT="$MOCK_ROOT" DEVPODS_SKIP_DEP_CHECK=1 "$DEVPODS_BIN" env-a brand-new-project --dry-run >/dev/null

    # Target directory should be created
    if [ -d "$new_ws_dir" ]; then
        echo "Target workspace directory was created during dry-run when it shouldn't" >&2
        return 1
    fi

    # Now verify non-dry-run creation logic
    # Mock podman in PATH
    local mock_bin_dir="$TEST_TEMP_DIR/bin"
    mkdir -p "$mock_bin_dir"
    cat << 'EOF' > "$mock_bin_dir/podman"
#!/bin/sh
exit 0
EOF
    chmod +x "$mock_bin_dir/podman"

    PATH="$mock_bin_dir:$PATH" DEVPODS_ROOT="$MOCK_ROOT" "$DEVPODS_BIN" env-a brand-new-project >/dev/null 2>&1 || true

    if [ ! -d "$new_ws_dir" ]; then
        echo "Failed to create target workspace directory" >&2
        return 1
    fi
}

test_installer_copy_and_path() {
    local install_script="$SCRIPT_DIR/../install.sh"
    local mock_home="$TEST_TEMP_DIR/mock_home"
    local mock_bin="$mock_home/custom_bin"
    mkdir -p "$mock_home"
    touch "$mock_home/.bashrc"

    # Run installer with custom home and bin dir
    HOME="$mock_home" SHELL="/bin/bash" "$install_script" -b "$mock_bin" >/dev/null

    # 1. Binary exists and executable
    [ -x "$mock_bin/devpods" ] || { echo "devpods not installed or not executable" >&2; return 1; }

    # 2. PATH export appended to mock .bashrc
    assert_contains "$(cat "$mock_home/.bashrc")" "export PATH=\"$mock_bin:\$PATH\"" "PATH export missing in .bashrc"
}

# Upgrading a machine the old installer touched.
#
# Versions before the managed block appended two bare lines with no name on
# them. Those lines are what put the bin directory on $PATH, so an installer
# that checks "is it already on $PATH" before taking them out answers yes,
# writes no block, and leaves the install in the shape --status calls partial
# -- on exactly the machines that have been running this the longest.
test_installer_migrates_legacy_path_lines() {
    local install_script="$SCRIPT_DIR/../install.sh"
    local mock_home="$TEST_TEMP_DIR/mock_home_legacy"
    local mock_bin="$mock_home/bin"
    mkdir -p "$mock_home"
    {
        printf '# my bashrc\n'
        printf '\n# Added by devpods installer\n'
        # Literal on purpose: $PATH is what the line in .bashrc says, not
        # something for this shell to expand.
        # shellcheck disable=SC2016
        printf 'export PATH="%s:$PATH"\n' "$mock_bin"
    } > "$mock_home/.bashrc"

    # The directory on $PATH is the whole point: it is the state a login shell
    # that sourced those lines is in.
    PATH="$mock_bin:$PATH" HOME="$mock_home" SHELL="/bin/bash" \
        "$install_script" -b "$mock_bin" >/dev/null

    local rc
    rc="$(cat "$mock_home/.bashrc")"

    case "$rc" in
        *"# Added by devpods installer"*)
            echo "the unnamed legacy PATH lines survived the upgrade" >&2; return 1 ;;
    esac
    assert_contains "$rc" "devpods" "no managed block after migrating the legacy lines"
    assert_contains "$rc" "export PATH=\"$mock_bin:\$PATH\"" "PATH export lost in the migration"

    # And the migration is not a licence to write it twice.
    local exports
    exports="$(grep -c "^export PATH=\"$mock_bin:" "$mock_home/.bashrc")"
    assert_equal "1" "$exports" "the PATH export ended up in .bashrc more than once"

    # Nothing of the user's own went with it.
    assert_contains "$rc" "# my bashrc" "the user's own line was removed"
}

# The other half of the condition above: a directory already on $PATH for
# somebody else's reason -- Debian's own .profile adds ~/.local/bin -- is not a
# reason to add a block saying so again.
test_installer_leaves_an_existing_path_alone() {
    local install_script="$SCRIPT_DIR/../install.sh"
    local mock_home="$TEST_TEMP_DIR/mock_home_onpath"
    local mock_bin="$mock_home/bin"
    mkdir -p "$mock_home"
    printf '# my bashrc\n' > "$mock_home/.bashrc"

    PATH="$mock_bin:$PATH" HOME="$mock_home" SHELL="/bin/bash" \
        "$install_script" -b "$mock_bin" >/dev/null

    assert_equal "# my bashrc" "$(cat "$mock_home/.bashrc")" \
        ".bashrc was edited although the directory was already on \$PATH"
}

test_installer_symlink() {
    local install_script="$SCRIPT_DIR/../install.sh"
    local mock_home="$TEST_TEMP_DIR/mock_home_symlink"
    local mock_bin="$mock_home/bin"
    mkdir -p "$mock_home"
    touch "$mock_home/.bashrc"

    HOME="$mock_home" SHELL="/bin/bash" "$install_script" -s -b "$mock_bin" >/dev/null
    [ -L "$mock_bin/devpods" ] || { echo "devpods is not a symlink" >&2; return 1; }
}

test_installer_uninstall() {
    local install_script="$SCRIPT_DIR/../install.sh"
    local mock_home="$TEST_TEMP_DIR/mock_home_uninst"
    local mock_bin="$mock_home/bin"
    mkdir -p "$mock_home"
    touch "$mock_home/.bashrc"

    HOME="$mock_home" SHELL="/bin/bash" "$install_script" -b "$mock_bin" >/dev/null
    [ -f "$mock_bin/devpods" ] || { echo "Failed to install before uninstall" >&2; return 1; }

    HOME="$mock_home" "$install_script" -b "$mock_bin" -u >/dev/null
    [ ! -e "$mock_bin/devpods" ] || { echo "devpods still exists after uninstall" >&2; return 1; }
}

# -----------------------------------------------------------------------------
# Execute Test Suite
# -----------------------------------------------------------------------------
echo -e "\n${CLR_YELLOW}=== Running devpods Test Suite ===${CLR_RESET}\n"

run_test "Help Flag" test_help_flag
run_test "Version Flag" test_version_flag
run_test "Missing Podman Dependency Detection" test_missing_podman_dependency
run_test "Environment and Workspace Listing" test_list_environments
run_test "Dry-run Argument Generation" test_dry_run_execution
run_test "Case Normalization and Sanitization" test_case_normalization_and_sanitization
run_test "Force Rebuild Flag" test_rebuild_flag
run_test "Skip Build When Image Exists" test_skip_build_when_image_exists
run_test "Re-attach to Running Container" test_reattach_running_container
run_test "Re-attach with Passthrough Command" test_reattach_with_passthrough_command
run_test "Workspace Directory Auto-creation" test_workspace_directory_auto_creation
run_test "Installer Copy & PATH Configuration" test_installer_copy_and_path
run_test "Installer Migrates Legacy PATH Lines" test_installer_migrates_legacy_path_lines
run_test "Installer Leaves An Existing PATH Alone" test_installer_leaves_an_existing_path_alone
run_test "Installer Symlink Mode" test_installer_symlink
run_test "Installer Uninstall Mode" test_installer_uninstall

echo -e "\n${CLR_YELLOW}===================================${CLR_RESET}"
echo -e "Total:  $TESTS_RUN"
echo -e "Passed: ${CLR_GREEN}$TESTS_PASSED${CLR_RESET}"
echo -e "Failed: ${CLR_RED}$TESTS_FAILED${CLR_RESET}"

if [ "$TESTS_FAILED" -eq 0 ]; then
    echo -e "\n${CLR_GREEN}All tests passed successfully!${CLR_RESET}\n"
    exit 0
else
    echo -e "\n${CLR_RED}Some tests failed.${CLR_RESET}\n"
    exit 1
fi
