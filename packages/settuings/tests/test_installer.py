"""Tests for the install.sh script."""

import os
import subprocess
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


