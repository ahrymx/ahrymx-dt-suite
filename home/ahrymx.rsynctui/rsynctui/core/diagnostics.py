"""Non-intrusive 2-second diagnostic probes for SSH servers and NAS mounts."""

from __future__ import annotations

import asyncio
import os
import time
from datetime import datetime

from rsynctui.core.models import ConnectionTarget, format_bytes


def _now_time_str() -> str:
    return datetime.now().strftime("%H:%M:%S")


async def check_ssh_connection(
    target: ConnectionTarget,
    timeout: float = 2.0,
) -> ConnectionTarget:
    """Run a silent 2-second SSH handshake to verify keys and network reachability."""
    target.last_checked = _now_time_str()
    if not target.host.strip():
        target.status = "error"
        target.status_detail = "Missing SSH host"
        target.latency_ms = None
        return target

    connect_timeout = max(1, int(timeout))
    cmd = [
        "ssh",
        "-o",
        "BatchMode=yes",
        "-o",
        f"ConnectTimeout={connect_timeout}",
        "-o",
        "StrictHostKeyChecking=accept-new",
    ]
    if target.port and target.port != 22:
        cmd.extend(["-p", str(target.port)])
    if target.ssh_key.strip():
        cmd.extend(["-i", os.path.expanduser(target.ssh_key.strip())])

    destination = f"{target.user}@{target.host}" if target.user.strip() else target.host
    cmd.extend([destination, "true"])

    t0 = time.monotonic()
    try:
        proc = await asyncio.create_subprocess_exec(
            *cmd,
            stdout=asyncio.subprocess.DEVNULL,
            stderr=asyncio.subprocess.PIPE,
            start_new_session=True,
        )
        try:
            _, stderr_bytes = await asyncio.wait_for(proc.communicate(), timeout=timeout + 0.3)
        except TimeoutError:
            try:
                proc.kill()
                await proc.wait()
            except ProcessLookupError:
                pass
            target.status = "offline"
            target.status_detail = f"Handshake timed out ({timeout:.0f}s)"
            target.latency_ms = None
            return target
    except FileNotFoundError:
        target.status = "error"
        target.status_detail = "ssh client not installed"
        target.latency_ms = None
        return target
    except Exception as exc:
        target.status = "error"
        target.status_detail = f"Check error: {exc}"
        target.latency_ms = None
        return target

    elapsed_ms = (time.monotonic() - t0) * 1000.0
    if proc.returncode == 0:
        target.status = "online"
        target.latency_ms = round(elapsed_ms, 1)
        target.status_detail = f"SSH handshake OK ({target.latency_ms:.0f} ms)"
    else:
        stderr_str = stderr_bytes.decode("utf-8", errors="replace").strip()
        first_line = stderr_str.splitlines()[-1] if stderr_str else f"exit code {proc.returncode}"
        target.status = "offline"
        target.latency_ms = None
        if "permission denied" in first_line.lower():
            target.status_detail = "Auth failed (SSH key rejected)"
        elif "could not resolve" in first_line.lower():
            target.status_detail = f"Host '{target.host}' could not be resolved"
        elif "timed out" in first_line.lower() or "refused" in first_line.lower():
            target.status_detail = first_line
        else:
            target.status_detail = f"Unreachable ({first_line[:60]})"

    return target


async def check_mount_target(target: ConnectionTarget) -> ConnectionTarget:
    """Verify whether a local or NAS mount directory exists, is mounted, and is accessible."""
    target.last_checked = _now_time_str()
    raw_path = target.mount_path.strip()
    if not raw_path:
        target.status = "error"
        target.status_detail = "Mount path not configured"
        return target

    path = os.path.expanduser(raw_path)
    if not os.path.exists(path):
        target.status = "unmounted" if target.conn_type == "nas" else "offline"
        target.status_detail = f"Directory not found ({path})"
        target.free_bytes = None
        target.total_bytes = None
        return target

    if not os.path.isdir(path):
        target.status = "error"
        target.status_detail = f"Path is not a directory ({path})"
        return target

    if target.conn_type == "nas" and not os.path.ismount(path):
        target.status = "unmounted"
        target.status_detail = f"Unmounted (directory {path} is not an active mountpoint)"
        target.free_bytes = None
        target.total_bytes = None
        return target

    try:
        st = os.statvfs(path)
        free_b = st.f_bavail * st.f_frsize
        total_b = st.f_blocks * st.f_frsize
        target.free_bytes = free_b
        target.total_bytes = total_b
    except OSError:
        target.free_bytes = None
        target.total_bytes = None

    writable = os.access(path, os.R_OK | os.W_OK)
    if not writable:
        target.status = "error"
        target.status_detail = f"Read-only or permission denied ({path})"
        return target

    free_info = f" • {format_bytes(target.free_bytes)} free" if target.free_bytes is not None else ""
    if target.conn_type == "nas":
        target.status = "mounted"
        target.status_detail = f"Mounted & writable{free_info}"
    else:
        target.status = "online"
        target.status_detail = f"Directory ready & writable{free_info}"

    return target


async def check_single_connection(
    target: ConnectionTarget,
    timeout: float = 2.0,
) -> ConnectionTarget:
    """Check a single connection target based on its type."""
    if target.conn_type == "ssh":
        return await check_ssh_connection(target, timeout=timeout)
    return await check_mount_target(target)


async def check_all_connections(
    targets: list[ConnectionTarget],
    timeout: float = 2.0,
) -> list[ConnectionTarget]:
    """Run non-intrusive 2-second checks across all targets concurrently."""
    tasks = [check_single_connection(t, timeout=timeout) for t in targets]
    await asyncio.gather(*tasks)
    return targets
