"""Tests for rsync command construction, itemize-changes parser, progress2 parser, and execution."""

from __future__ import annotations

import asyncio
from pathlib import Path

import pytest
from rsynctui.core.engine import (
    RsyncRunner,
    build_rsync_command,
    parse_itemize_line,
    parse_progress2_line,
    parse_stats_output,
)
from rsynctui.core.models import ConnectionTarget, SyncProfile


def test_build_rsync_command_dry_run_and_ssh() -> None:
    prof = SyncProfile(
        id="docs",
        name="Docs",
        source="~/Docs/",
        destination="user@host:/backup/docs/",
        connection_id="ssh-1",
        delete_extraneous=True,
        exclusions=["*.tmp", ".git/"],
        bandwidth_limit_kbps=500,
    )
    conn = ConnectionTarget(
        id="ssh-1",
        name="Host",
        conn_type="ssh",
        host="host",
        port=2222,
        ssh_key="~/.ssh/id_ed25519",
    )
    cmd = build_rsync_command(prof, dry_run=True, connection=conn)
    assert cmd[0] == "rsync"
    assert "--dry-run" in cmd
    assert "--itemize-changes" in cmd
    assert "--delete" in cmd
    assert "--bwlimit=500" in cmd
    assert "--exclude=*.tmp" in cmd
    assert "--exclude=.git/" in cmd
    assert "-e" in cmd


def test_parse_itemize_line_add_mod_del() -> None:
    # Addition (new file)
    add_item = parse_itemize_line(">f+++++++++ notes/todo.md")
    assert add_item is not None
    assert add_item.change_type == "ADD"
    assert add_item.path == "notes/todo.md"
    assert "New file" in add_item.reason

    # Addition (new directory)
    dir_item = parse_itemize_line("cd+++++++++ notes/archive/")
    assert dir_item is not None
    assert dir_item.change_type == "ADD"
    assert dir_item.item_kind == "dir"

    # Modification (size and timestamp changed)
    mod_item = parse_itemize_line(">f.st...... notes/existing.md")
    assert mod_item is not None
    assert mod_item.change_type == "MOD"
    assert mod_item.path == "notes/existing.md"
    assert "size" in mod_item.reason
    assert "timestamp" in mod_item.reason

    # Deletion
    del_item = parse_itemize_line("*deleting   notes/obsolete.txt")
    assert del_item is not None
    assert del_item.change_type == "DEL"
    assert del_item.path == "notes/obsolete.txt"

    # Unchanged directory timestamp noise ignored
    assert parse_itemize_line(".d..t...... ./") is None


def test_parse_progress2_line() -> None:
    line = "     24,576,000  48%   14.25MB/s    0:00:03 (xfr#18, to-chk=42/100)"
    prog = parse_progress2_line(line)
    assert prog is not None
    assert prog.bytes_transferred == 24576000
    assert prog.percentage == 48
    assert prog.speed == "14.25MB/s"
    assert prog.eta == "0:00:03"
    assert prog.files_transferred == 18
    assert prog.files_to_check == 42
    assert prog.total_files == 100


def test_parse_stats_output() -> None:
    sample = """
Number of files: 120 (reg: 100, dir: 20)
Number of created files: 5 (reg: 5)
Number of deleted files: 2 (reg: 2)
Number of regular files transferred: 14
Total file size: 50,000,000 bytes
Total transferred file size: 1,234,567 bytes
"""
    b, f = parse_stats_output(sample)
    assert b == 1234567
    assert f == 14


@pytest.mark.asyncio
async def test_real_local_dry_run_and_sync(tmp_path: Path) -> None:
    src = tmp_path / "src"
    dst = tmp_path / "dst"
    src.mkdir()
    dst.mkdir()

    (src / "added.txt").write_text("hello world\n", encoding="utf-8")
    (src / "modified.txt").write_text("new content here\n", encoding="utf-8")
    (dst / "modified.txt").write_text("old\n", encoding="utf-8")
    (dst / "extra.txt").write_text("delete me\n", encoding="utf-8")

    prof = SyncProfile(
        id="test-local",
        name="Local Sync",
        source=f"{src}/",
        destination=f"{dst}/",
        compress=False,
        delete_extraneous=True,
        checksum=True,
    )
    runner = RsyncRunner()
    summary = await runner.run_dry_run(prof)
    assert summary.error == ""
    assert summary.additions >= 1
    assert summary.modifications >= 1
    assert summary.deletions >= 1
    # Dry-run must not have modified destination
    assert (dst / "extra.txt").exists()
    assert not (dst / "added.txt").exists()

    # Now execute real sync
    logs: list[str] = []
    record = await runner.run_sync(prof, on_log=logs.append)
    assert record.status == "success"
    assert record.exit_code == 0
    assert (dst / "added.txt").read_text(encoding="utf-8") == "hello world\n"
    assert (dst / "modified.txt").read_text(encoding="utf-8") == "new content here\n"
    assert not (dst / "extra.txt").exists()


@pytest.mark.asyncio
async def test_abort_running_process() -> None:
    runner = RsyncRunner()
    proc = await asyncio.create_subprocess_exec(
        "sleep",
        "30",
        start_new_session=True,
    )
    runner._proc = proc
    assert runner.is_running is True
    aborted = await runner.abort()
    assert aborted is True
    assert runner.is_running is False
