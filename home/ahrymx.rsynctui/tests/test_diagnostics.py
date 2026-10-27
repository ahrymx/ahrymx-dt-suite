"""Tests for non-intrusive 2-second connection diagnostics."""

from __future__ import annotations

from pathlib import Path
from unittest.mock import patch

import pytest
from rsynctui.core.diagnostics import (
    check_all_connections,
    check_mount_target,
    check_ssh_connection,
)
from rsynctui.core.models import ConnectionTarget


@pytest.mark.asyncio
async def test_check_local_and_nas_mounts(tmp_path: Path) -> None:
    # Existing writable local folder
    local_target = ConnectionTarget(
        id="local-ok",
        name="Local Temp",
        conn_type="local",
        mount_path=str(tmp_path),
    )
    await check_mount_target(local_target)
    assert local_target.status == "online"
    assert local_target.free_bytes is not None and local_target.free_bytes > 0

    # Non-existent folder
    missing = ConnectionTarget(
        id="missing",
        name="Missing Mount",
        conn_type="nas",
        mount_path=str(tmp_path / "does_not_exist"),
    )
    await check_mount_target(missing)
    assert missing.status == "unmounted"

    # Existing directory that is NOT an active mountpoint for NAS
    unmounted_nas = ConnectionTarget(
        id="nas-dir",
        name="Unmounted NAS",
        conn_type="nas",
        mount_path=str(tmp_path),
    )
    with patch("os.path.ismount", return_value=False):
        await check_mount_target(unmounted_nas)
    assert unmounted_nas.status == "unmounted"
    assert "not an active mountpoint" in unmounted_nas.status_detail

    # Simulated mounted NAS
    mounted_nas = ConnectionTarget(
        id="nas-mounted",
        name="Mounted NAS",
        conn_type="nas",
        mount_path=str(tmp_path),
    )
    with patch("os.path.ismount", return_value=True):
        await check_mount_target(mounted_nas)
    assert mounted_nas.status == "mounted"


@pytest.mark.asyncio
async def test_check_ssh_missing_host_and_unreachable() -> None:
    empty_ssh = ConnectionTarget(
        id="ssh-empty",
        name="Empty SSH",
        conn_type="ssh",
        host="",
    )
    await check_ssh_connection(empty_ssh, timeout=1.0)
    assert empty_ssh.status == "error"

    unreachable_ssh = ConnectionTarget(
        id="ssh-bad",
        name="Unreachable SSH",
        conn_type="ssh",
        host="127.0.0.1",
        port=1,  # Port 1 refuses connections immediately
    )
    await check_ssh_connection(unreachable_ssh, timeout=1.0)
    assert unreachable_ssh.status in ("offline", "error")


@pytest.mark.asyncio
async def test_check_all_connections_concurrent(tmp_path: Path) -> None:
    targets = [
        ConnectionTarget(id="c1", name="Local", conn_type="local", mount_path=str(tmp_path)),
        ConnectionTarget(id="c2", name="Missing", conn_type="nas", mount_path=str(tmp_path / "nope")),
    ]
    results = await check_all_connections(targets, timeout=1.0)
    assert results[0].status == "online"
    assert results[1].status == "unmounted"
