"""Asynchronous rsync execution engine, itemize-changes parser, and progress2 parser."""

from __future__ import annotations

import asyncio
import os
import re
import shlex
import signal
import time
from collections.abc import Callable
from datetime import datetime, timezone

from rsynctui.core.models import (
    ConnectionTarget,
    DiffItem,
    DiffSummary,
    HistoryRecord,
    ProgressUpdate,
    SyncProfile,
    format_bytes,
)

# Matches `rsync --itemize-changes` 11-character prefix: YXcstpoguax <path>
ITEMIZE_RE = re.compile(r"^([<>ch.*][fdLDS][+cstpoguax. ]{9})\s+(.+)$")
DELETING_RE = re.compile(r"^\*deleting\s+(.+)$")

# Matches `rsync --info=progress2` output lines:
# e.g. "  1,234,567  42%   12.34MB/s    0:00:05 (xfr#14, to-chk=18/100)"
PROGRESS2_RE = re.compile(
    r"^\s*([0-9,]+(?:\.[0-9]+)?[kKMGTPE]?)\s+"
    r"(\d+)%\s+"
    r"([0-9.]+[kKMGTPE]?B/s)\s+"
    r"([0-9]+:[0-9]{2}:[0-9]{2})"
    r"(?:\s+\(xfr#(\d+),\s+(?:to-chk|ir-chk)=(\d+)/(\d+)\))?"
)

STATS_TRANSFERRED_BYTES_RE = re.compile(
    r"Total transferred file size:\s*([0-9,]+(?:\.[0-9]+)?\s*[kKMGTPE]?)\s*bytes",
    re.IGNORECASE,
)
STATS_FILES_TRANSFERRED_RE = re.compile(
    r"Number of (?:regular )?files transferred:\s*([0-9,]+)",
    re.IGNORECASE,
)


def _parse_human_number(raw: str) -> int:
    """Parse an integer or unit-suffixed number from rsync stats/progress."""
    cleaned = raw.strip().replace(",", "").upper()
    if not cleaned:
        return 0
    multipliers = {
        "K": 1024,
        "M": 1024**2,
        "G": 1024**3,
        "T": 1024**4,
        "P": 1024**5,
    }
    for suffix, mult in multipliers.items():
        if cleaned.endswith(suffix):
            try:
                return int(float(cleaned[:-1].strip()) * mult)
            except ValueError:
                return 0
    try:
        return int(float(cleaned))
    except ValueError:
        return 0


def _expand_endpoint(endpoint: str) -> str:
    """Expand leading ~ on local paths while leaving remote host:path intact."""
    if ":" in endpoint and not endpoint.startswith(("/", "~", "./", "../")):
        return endpoint
    if endpoint == "~":
        return os.path.expanduser("~")
    if endpoint.startswith("~/"):
        return os.path.expanduser(endpoint)
    return endpoint


def build_rsync_command(
    profile: SyncProfile,
    *,
    dry_run: bool = False,
    connection: ConnectionTarget | None = None,
) -> list[str]:
    """Construct the command-line invocation for rsync."""
    cmd: list[str] = ["rsync"]
    for flag in profile.effective_flags():
        cmd.append(flag)

    if dry_run:
        if "--dry-run" not in cmd and "-n" not in cmd:
            cmd.append("--dry-run")
    else:
        cmd.append("--info=progress2")

    if "--itemize-changes" not in cmd and "-i" not in cmd:
        cmd.append("--itemize-changes")
    if "--stats" not in cmd:
        cmd.append("--stats")

    if connection and connection.conn_type == "ssh":
        ssh_parts = ["ssh", "-o", "BatchMode=yes"]
        if connection.port and connection.port != 22:
            ssh_parts.extend(["-p", str(connection.port)])
        if connection.ssh_key:
            ssh_parts.extend(["-i", os.path.expanduser(connection.ssh_key)])
        if len(ssh_parts) > 1:
            cmd.extend(["-e", " ".join(shlex.quote(p) for p in ssh_parts)])

    for pattern in profile.exclusions:
        cleaned = pattern.strip()
        if cleaned:
            cmd.append(f"--exclude={cleaned}")

    cmd.append(_expand_endpoint(profile.source))
    cmd.append(_expand_endpoint(profile.destination))
    return cmd


def parse_itemize_line(line: str) -> DiffItem | None:
    """Decode a single line from `rsync --itemize-changes` into a DiffItem."""
    stripped = line.strip("\r\n")
    if not stripped:
        return None

    del_match = DELETING_RE.match(stripped)
    if del_match:
        path = del_match.group(1).strip()
        kind = "dir" if path.endswith("/") else "file"
        return DiffItem(
            change_type="DEL",
            path=path,
            raw_code="*deleting",
            reason="Deleted from destination",
            item_kind=kind,
        )

    item_match = ITEMIZE_RE.match(stripped)
    if not item_match:
        return None

    code, path = item_match.group(1), item_match.group(2).strip()
    # Skip root directory timestamp noise
    if path in ("./", "."):
        return None

    file_type_char = code[1]
    kind_map = {"f": "file", "d": "dir", "L": "symlink", "D": "device", "S": "special"}
    item_kind = kind_map.get(file_type_char, "file")

    attrs = code[2:]
    if "+" in attrs:
        reason_map = {
            "dir": "New directory created",
            "symlink": "New symlink created",
            "file": "New file added",
        }
        return DiffItem(
            change_type="ADD",
            path=path,
            raw_code=code,
            reason=reason_map.get(item_kind, "New item added"),
            item_kind=item_kind,
        )

    reasons: list[str] = []
    if code[2] == "c":
        reasons.append("checksum")
    if code[3] == "s":
        reasons.append("size")
    if code[4] in ("t", "T"):
        reasons.append("timestamp")
    if code[5] == "p":
        reasons.append("permissions")
    if code[6] == "o":
        reasons.append("owner")
    if code[7] == "g":
        reasons.append("group")
    if code[9] == "a":
        reasons.append("ACL")
    if code[10] == "x":
        reasons.append("xattr")

    # If it is a directory with only timestamp touch, ignore unless transferred
    if item_kind == "dir" and reasons == ["timestamp"] and code[0] == ".":
        return None

    if not reasons and code[0] == ".":
        return None

    reason_text = (
        f"Modified ({', '.join(reasons)})" if reasons else "Transferred / updated"
    )
    return DiffItem(
        change_type="MOD",
        path=path,
        raw_code=code,
        reason=reason_text,
        item_kind=item_kind,
    )


def parse_progress2_line(line: str) -> ProgressUpdate | None:
    """Parse a real-time `rsync --info=progress2` status line."""
    match = PROGRESS2_RE.match(line.strip())
    if not match:
        return None

    bytes_raw, pct_raw, speed, eta, xfr_raw, chk_rem_raw, chk_total_raw = match.groups()
    bytes_transferred = _parse_human_number(bytes_raw)
    percentage = min(100, max(0, int(pct_raw)))
    files_xfr = int(xfr_raw) if xfr_raw else 0
    files_rem = int(chk_rem_raw) if chk_rem_raw else 0
    files_total = int(chk_total_raw) if chk_total_raw else 0

    return ProgressUpdate(
        bytes_transferred=bytes_transferred,
        percentage=percentage,
        speed=speed,
        eta=eta,
        files_transferred=files_xfr,
        files_to_check=files_rem,
        total_files=files_total,
    )


def parse_stats_output(output: str) -> tuple[int, int]:
    """Extract (total_transferred_bytes, files_transferred) from rsync --stats output."""
    total_bytes = 0
    total_files = 0

    bytes_match = STATS_TRANSFERRED_BYTES_RE.search(output)
    if bytes_match:
        total_bytes = _parse_human_number(bytes_match.group(1))

    files_match = STATS_FILES_TRANSFERRED_RE.search(output)
    if files_match:
        total_files = _parse_human_number(files_match.group(1))

    return total_bytes, total_files


class RsyncRunner:
    """Manages background rsync dry-run and live transfer processes with clean PGID abort."""

    def __init__(self) -> None:
        self._proc: asyncio.subprocess.Process | None = None
        self._aborted: bool = False
        self.running_profile: SyncProfile | None = None

    @property
    def is_running(self) -> bool:
        return self._proc is not None and self._proc.returncode is None

    async def abort(self) -> bool:
        """Cleanly terminate the active rsync process group without leaving orphans."""
        proc = self._proc
        if proc is None or proc.returncode is not None:
            return False

        self._aborted = True
        pid = proc.pid
        try:
            pgid = os.getpgid(pid)
            os.killpg(pgid, signal.SIGTERM)
        except ProcessLookupError:
            return True
        except PermissionError:
            try:
                proc.terminate()
            except ProcessLookupError:
                return True

        try:
            await asyncio.wait_for(proc.wait(), timeout=2.0)
        except TimeoutError:
            try:
                pgid = os.getpgid(pid)
                os.killpg(pgid, signal.SIGKILL)
            except (ProcessLookupError, PermissionError):
                try:
                    proc.kill()
                except ProcessLookupError:
                    pass
            try:
                await asyncio.wait_for(proc.wait(), timeout=1.0)
            except TimeoutError:
                pass
        return True

    async def run_dry_run(
        self,
        profile: SyncProfile,
        connection: ConnectionTarget | None = None,
    ) -> DiffSummary:
        """Execute a fast dry-run simulation and parse itemized changes."""
        cmd = build_rsync_command(profile, dry_run=True, connection=connection)
        start_t = time.monotonic()
        summary = DiffSummary(
            profile_id=profile.id,
            profile_name=profile.name,
            command=cmd,
        )

        try:
            proc = await asyncio.create_subprocess_exec(
                *cmd,
                stdout=asyncio.subprocess.PIPE,
                stderr=asyncio.subprocess.PIPE,
                start_new_session=True,
            )
            stdout_bytes, stderr_bytes = await proc.communicate()
        except FileNotFoundError:
            summary.error = "rsync executable not found on PATH."
            summary.duration_seconds = time.monotonic() - start_t
            return summary
        except Exception as exc:
            summary.error = f"Failed to execute dry-run: {exc}"
            summary.duration_seconds = time.monotonic() - start_t
            return summary

        summary.duration_seconds = time.monotonic() - start_t
        stdout_text = stdout_bytes.decode("utf-8", errors="replace")
        stderr_text = stderr_bytes.decode("utf-8", errors="replace").strip()

        if proc.returncode != 0 and stderr_text:
            summary.error = stderr_text

        for line in stdout_text.splitlines():
            diff_item = parse_itemize_line(line)
            if diff_item is not None:
                summary.items.append(diff_item)
                if diff_item.change_type == "ADD":
                    summary.additions += 1
                elif diff_item.change_type == "MOD":
                    summary.modifications += 1
                elif diff_item.change_type == "DEL":
                    summary.deletions += 1

        total_bytes, _ = parse_stats_output(stdout_text)
        summary.total_transfer_bytes = total_bytes
        return summary

    async def run_sync(
        self,
        profile: SyncProfile,
        connection: ConnectionTarget | None = None,
        on_progress: Callable[[ProgressUpdate], None] | None = None,
        on_log: Callable[[str], None] | None = None,
    ) -> HistoryRecord:
        """Execute a live rsync transfer, streaming progress and logs."""
        cmd = build_rsync_command(profile, dry_run=False, connection=connection)
        start_t = time.monotonic()
        now_iso = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S")
        run_id = f"run-{int(time.time() * 1000)}"

        self._aborted = False
        self.running_profile = profile

        if on_log:
            on_log(f"$ {' '.join(shlex.quote(c) for c in cmd)}")

        try:
            self._proc = await asyncio.create_subprocess_exec(
                *cmd,
                stdout=asyncio.subprocess.PIPE,
                stderr=asyncio.subprocess.STDOUT,
                start_new_session=True,
            )
        except FileNotFoundError:
            self.running_profile = None
            return HistoryRecord(
                id=run_id,
                timestamp=now_iso,
                profile_id=profile.id,
                profile_name=profile.name,
                mode="sync",
                status="failed",
                duration_seconds=time.monotonic() - start_t,
                exit_code=127,
                error_message="rsync executable not found on PATH",
                summary="Failed: rsync not found",
                command=" ".join(cmd),
            )
        except Exception as exc:
            self.running_profile = None
            return HistoryRecord(
                id=run_id,
                timestamp=now_iso,
                profile_id=profile.id,
                profile_name=profile.name,
                mode="sync",
                status="failed",
                duration_seconds=time.monotonic() - start_t,
                exit_code=1,
                error_message=str(exc),
                summary=f"Failed: {exc}",
                command=" ".join(cmd),
            )

        collected_lines: list[str] = []
        last_progress = ProgressUpdate()
        files_seen = 0
        buffer = ""

        assert self._proc.stdout is not None
        while True:
            chunk = await self._proc.stdout.read(1024)
            if not chunk:
                break
            buffer += chunk.decode("utf-8", errors="replace")
            while "\n" in buffer or "\r" in buffer:
                idx_n = buffer.find("\n")
                idx_r = buffer.find("\r")
                if idx_n == -1:
                    split_idx = idx_r
                elif idx_r == -1:
                    split_idx = idx_n
                else:
                    split_idx = min(idx_n, idx_r)

                segment = buffer[:split_idx]
                buffer = buffer[split_idx + 1 :]
                if not segment.strip():
                    continue

                prog = parse_progress2_line(segment)
                if prog is not None:
                    last_progress = prog
                    if on_progress:
                        on_progress(prog)
                    continue

                collected_lines.append(segment)
                diff_item = parse_itemize_line(segment)
                if diff_item is not None:
                    files_seen += 1
                    badge = {"ADD": "[+ ADD]", "MOD": "[~ MOD]", "DEL": "[- DEL]"}.get(
                        diff_item.change_type, "[SYNC]"
                    )
                    if on_log:
                        on_log(f"{badge} {diff_item.path} ({diff_item.reason})")
                elif on_log:
                    on_log(segment)

        if buffer.strip():
            collected_lines.append(buffer.strip())
            if on_log:
                on_log(buffer.strip())

        exit_code = await self._proc.wait()
        duration = time.monotonic() - start_t
        self._proc = None
        self.running_profile = None

        full_output = "\n".join(collected_lines)
        stats_bytes, stats_files = parse_stats_output(full_output)
        final_bytes = stats_bytes or last_progress.bytes_transferred
        final_files = stats_files or last_progress.files_transferred or files_seen

        if self._aborted or exit_code in (-signal.SIGTERM, -signal.SIGKILL, 20, 130, 143):
            status = "aborted"
            summary_str = f"Aborted by user after {duration:.1f}s"
            err_msg = "Process terminated by user"
        elif exit_code == 0:
            status = "success"
            summary_str = f"{final_files} files ({format_bytes(final_bytes)}) in {duration:.1f}s"
            err_msg = ""
        else:
            status = "failed"
            err_lines = [
                ln for ln in collected_lines if "error" in ln.lower() or "failed" in ln.lower()
            ]
            err_msg = err_lines[-1] if err_lines else f"rsync exited with code {exit_code}"
            summary_str = f"Failed (code {exit_code}): {err_msg}"

        return HistoryRecord(
            id=run_id,
            timestamp=now_iso,
            profile_id=profile.id,
            profile_name=profile.name,
            mode="sync",
            status=status,
            duration_seconds=duration,
            bytes_transferred=final_bytes,
            files_transferred=final_files,
            exit_code=exit_code,
            error_message=err_msg,
            summary=summary_str,
            command=" ".join(cmd),
        )
