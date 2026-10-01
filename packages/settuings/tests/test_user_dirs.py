"""Unit tests for UserDirsManager."""

from __future__ import annotations

from pathlib import Path

from settuings.services.xdg_mime import UserDirsManager


def test_user_dirs_manager(tmp_path: Path):
    dirs_file = tmp_path / "user-dirs.dirs"
    mgr = UserDirsManager(user_dirs_path=dirs_file)

    # Defaults when file doesn't exist
    initial = mgr.read()
    assert "XDG_DOWNLOAD_DIR" in initial
    assert str(Path.home()) in initial["XDG_DOWNLOAD_DIR"]

    # Write customized directories
    home = str(Path.home())
    custom = dict(initial)
    custom["XDG_DOWNLOAD_DIR"] = f"{home}/MyDownloads"
    custom["XDG_PICTURES_DIR"] = f"{home}/Photos"

    mgr.write(custom)
    assert dirs_file.exists()

    content = dirs_file.read_text(encoding="utf-8")
    assert 'XDG_DOWNLOAD_DIR="$HOME/MyDownloads"' in content
    assert 'XDG_PICTURES_DIR="$HOME/Photos"' in content

    # Read back
    read_back = mgr.read()
    assert read_back["XDG_DOWNLOAD_DIR"] == f"{home}/MyDownloads"
    assert read_back["XDG_PICTURES_DIR"] == f"{home}/Photos"
