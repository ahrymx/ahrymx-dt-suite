"""Tests for the install.sh script."""

import os
import subprocess
import time
from pathlib import Path


def test_install_script_help():
    repo_root = Path(__file__).parent.parent
    script_path = repo_root / "install.sh"
    assert script_path.is_file()
    assert os.access(script_path, os.X_OK)

    res = subprocess.run([str(script_path), "--help"], capture_output=True, text=True)
    assert res.returncode == 0
    assert "Usage: ./install.sh" in res.stdout
    assert "--bin-dir" in res.stdout
    assert "--app-dir" in res.stdout
    assert "--desktop-dir" in res.stdout


def test_install_and_uninstall_lifecycle(tmp_path):
    repo_root = Path(__file__).parent.parent
    script_path = repo_root / "install.sh"

    bin_dir = tmp_path / "bin"
    app_dir = tmp_path / "app"
    desktop_dir = tmp_path / "desktop"

    # Run non-interactive installation
    res = subprocess.run(
        [
            str(script_path),
            "-y",
            "--bin-dir",
            str(bin_dir),
            "--app-dir",
            str(app_dir),
            "--desktop-dir",
            str(desktop_dir),
        ],
        capture_output=True,
        text=True,
    )
    assert res.returncode == 0, f"Installer failed: {res.stderr}\n{res.stdout}"
    assert (bin_dir / "settuings").is_file()
    assert (desktop_dir / "settuings.desktop").is_file()
    assert (app_dir / "uninstall.sh").is_file()

    # Verify the installed binary executes
    res_bin = subprocess.run([str(bin_dir / "settuings"), "--version"], capture_output=True, text=True)
    assert res_bin.returncode == 0
    assert "settuings" in res_bin.stdout

    # Run uninstaller script
    res_un = subprocess.run([str(app_dir / "uninstall.sh")], capture_output=True, text=True)
    assert res_un.returncode == 0
    assert not (bin_dir / "settuings").exists()
    assert not (desktop_dir / "settuings.desktop").exists()
    assert not app_dir.exists()


def test_kitty_desktop_entry_sanitization(tmp_path):
    repo_root = Path(__file__).parent.parent
    script_path = repo_root / "install.sh"

    bin_dir = tmp_path / "bin"
    app_dir = tmp_path / "app"
    desktop_dir = tmp_path / "desktop"

    # Pass kitty command with ~, -e, --app-id, and trailing binary path
    kitty_cmd = "~/.local/kitty.app/bin/kitty --app-id=settuings -T \"settuings\" -e ~/.local/bin/settuings"

    res = subprocess.run(
        [
            str(script_path),
            "-y",
            "--bin-dir",
            str(bin_dir),
            "--app-dir",
            str(app_dir),
            "--desktop-dir",
            str(desktop_dir),
            "--terminal",
            kitty_cmd,
        ],
        capture_output=True,
        text=True,
    )
    assert res.returncode == 0, f"Installer failed: {res.stderr}\n{res.stdout}"
    desktop_file = desktop_dir / "settuings.desktop"
    assert desktop_file.is_file()

    content = desktop_file.read_text()
    exec_line = [line for line in content.splitlines() if line.startswith("Exec=")][0]

    # Must expand all tildes (~ is forbidden in desktop entry Exec)
    assert "~" not in exec_line
    # Must convert --app-id to --class for kitty
    assert "--class=settuings" in exec_line
    assert "--app-id" not in exec_line
    # Must remove -e for kitty
    assert " -e " not in exec_line
    # Binary should only appear once at the end (and not duplicate ~/.local/bin/settuings)
    expected_launcher = str(bin_dir / "settuings")
    assert exec_line.endswith(expected_launcher)
    assert exec_line.count("settuings") == 3  # --class=settuings, -T "settuings", and <bin_dir>/settuings
    assert "~/.local/bin/settuings" not in exec_line


def test_default_terminal_keeps_title_argument(tmp_path):
    repo_root = Path(__file__).parent.parent
    script_path = repo_root / "install.sh"

    bin_dir = tmp_path / "bin"
    app_dir = tmp_path / "app"
    desktop_dir = tmp_path / "desktop"

    # Run non-interactive install without specifying --terminal
    res = subprocess.run(
        [
            str(script_path),
            "-y",
            "--bin-dir",
            str(bin_dir),
            "--app-dir",
            str(app_dir),
            "--desktop-dir",
            str(desktop_dir),
        ],
        capture_output=True,
        text=True,
    )
    assert res.returncode == 0, f"Installer failed: {res.stderr}\n{res.stdout}"
    desktop_file = desktop_dir / "settuings.desktop"
    content = desktop_file.read_text()
    exec_line = [line for line in content.splitlines() if line.startswith("Exec=")][0]

    # If -T is present, it must be followed by a title, never dangling right before launcher
    if " -T " in exec_line:
        assert not exec_line.endswith(f" -T {bin_dir / 'settuings'}")
        assert " -T \"settuings\"" in exec_line or " -T settuings" in exec_line
    assert exec_line.endswith(str(bin_dir / "settuings"))




# Mutants measured against `test_a_stale_build_tree_cannot_reach_the_install`,
# each applied alone to home/ahrymx.settuings/install.sh and the suite re-run:
#
#   mutant                                                          failures
#   ----------------------------------------------------------------------
#   the `rm -rf -- "${SCRIPT_DIR}/build" ...` line deleted                 1
#   it removes only *.egg-info, leaving build/                             1
#   it runs AFTER the venv install instead of before                       1
#
# The third is the one that matters: the line is not a tidy-up, it is a
# precondition, and a cleanup that runs afterwards looks identical in a diff.


def _sandbox_repo(tmp_path):
    """Copy enough of the repo to run home/ahrymx.settuings/install.sh from it.

    The installer walks up from its own location for lib/common.sh, so the
    package cannot be copied on its own. Copying rather than using the real
    tree is what lets this test plant a deliberately corrupt build/ directory
    without touching the checkout the other tests install from.
    """
    import shutil

    pkg_src = Path(__file__).parent.parent
    repo_src = pkg_src.parent.parent

    repo = tmp_path / "repo"
    (repo / "packages").mkdir(parents=True)
    shutil.copytree(repo_src / "lib", repo / "lib")
    shutil.copytree(
        pkg_src,
        repo / "packages" / "settuings",
        ignore=shutil.ignore_patterns(
            "build", "*.egg-info", "__pycache__", "*.png", ".venv", ".pytest_cache"
        ),
    )
    return repo / "packages" / "settuings"


def test_a_stale_build_tree_cannot_reach_the_install(tmp_path):
    """A leftover build/lib must not be what gets installed.

    pip builds a local directory in place, and setuptools' build_py copies a
    source file into build/lib only when the source is newer than the copy
    already sitting there. So a build/lib file with a newer timestamp than its
    source is installed in preference to the source, every time, silently --
    and a file that exists only in build/lib is installed although no such
    source file exists at all. Both shapes are planted here.

    This is not a theoretical hazard: a mutation harness that restored sources
    with shutil.copy2 (which puts the original mtime back) left six files
    older than their build/lib copies, and three reinstalls in a row shipped
    code that had been reverted hours earlier.
    """
    pkg = _sandbox_repo(tmp_path)
    build_pkg = pkg / "build" / "lib" / "settuings"

    # Shape one: a module that exists only in the stale tree.
    (build_pkg).mkdir(parents=True)
    (build_pkg / "_stale_probe.py").write_text("MARKER = 'only in build/lib'\n")

    # Shape two: a real module, overwritten and dated into the future so
    # build_py prefers it to the source.
    stale_view = build_pkg / "ui" / "views" / "wm_keys.py"
    stale_view.parent.mkdir(parents=True)
    stale_view.write_text("STALE_COPY = True\n")
    future = time.time() + 3600
    for path in (stale_view, build_pkg / "_stale_probe.py"):
        os.utime(path, (future, future))

    res = subprocess.run(
        [
            str(pkg / "install.sh"),
            "-y",
            "--bin-dir",
            str(tmp_path / "bin"),
            "--app-dir",
            str(tmp_path / "app"),
            "--desktop-dir",
            str(tmp_path / "desktop"),
        ],
        capture_output=True,
        text=True,
    )
    assert res.returncode == 0, f"Installer failed: {res.stderr}\n{res.stdout}"

    installed = list((tmp_path / "app" / "venv").glob("lib/python*/site-packages/settuings"))
    assert len(installed) == 1, f"expected one installed package, found {installed}"
    site = installed[0]

    assert not (site / "_stale_probe.py").exists(), (
        "a file that exists only in build/lib was installed: the stale tree was "
        "packaged instead of the source"
    )

    view = (site / "ui" / "views" / "wm_keys.py").read_text()
    assert "STALE_COPY" not in view, "the stale build/lib copy was installed over the source"
    assert "class WMKeysView" in view, "the installed view is not the source view"
