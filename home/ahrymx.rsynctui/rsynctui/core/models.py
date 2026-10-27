"""Data models for rsynctui profiles, diffs, progress telemetry, history, and connections."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any


def format_bytes(num_bytes: int | float | None) -> str:
    """Format a byte count into a compact human-readable string."""
    if num_bytes is None or num_bytes < 0:
        return "—"
    value = float(num_bytes)
    for unit in ("B", "KB", "MB", "GB", "TB"):
        if abs(value) < 1024.0 or unit == "TB":
            if unit == "B":
                return f"{int(value)} B"
            return f"{value:.1f} {unit}"
        value /= 1024.0
    return f"{value:.1f} PB"


def format_duration(seconds: float | None) -> str:
    """Format duration in seconds into a concise string (e.g. '1.4s', '2m 15s')."""
    if seconds is None or seconds < 0:
        return "—"
    if seconds < 60:
        return f"{seconds:.1f}s"
    minutes = int(seconds // 60)
    rem_sec = int(seconds % 60)
    if minutes < 60:
        return f"{minutes}m {rem_sec:02d}s"
    hours = minutes // 60
    rem_min = minutes % 60
    return f"{hours}h {rem_min:02d}m {rem_sec:02d}s"


@dataclass
class ConnectionTarget:
    """A configured remote SSH server or local/network NAS mount target."""

    id: str
    name: str
    conn_type: str  # "ssh" | "nas" | "local"
    host: str = ""
    port: int = 22
    user: str = ""
    ssh_key: str = ""
    mount_path: str = ""
    status: str = "unknown"  # "unknown" | "checking" | "online" | "mounted" | "offline" | "unmounted" | "error"
    status_detail: str = "Not checked yet"
    latency_ms: float | None = None
    free_bytes: int | None = None
    total_bytes: int | None = None
    last_checked: str = ""

    @property
    def target_display(self) -> str:
        """Return a concise target endpoint description."""
        if self.conn_type == "ssh":
            user_prefix = f"{self.user}@" if self.user else ""
            port_suffix = f":{self.port}" if self.port and self.port != 22 else ""
            return f"ssh://{user_prefix}{self.host}{port_suffix}"
        return self.mount_path or "/"

    @property
    def type_badge(self) -> str:
        """Return uppercase badge label for connection type."""
        if self.conn_type == "ssh":
            return "SSH"
        if self.conn_type == "nas":
            return "NAS"
        return "LOCAL"

    @property
    def is_healthy(self) -> bool:
        """Return True if the last check succeeded."""
        return self.status in ("online", "mounted")

    def to_dict(self) -> dict[str, Any]:
        """Serialize persistent configuration fields."""
        return {
            "id": self.id,
            "name": self.name,
            "conn_type": self.conn_type,
            "host": self.host,
            "port": self.port,
            "user": self.user,
            "ssh_key": self.ssh_key,
            "mount_path": self.mount_path,
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> ConnectionTarget:
        """Deserialize from dictionary."""
        return cls(
            id=str(data.get("id", "")),
            name=str(data.get("name", "Unnamed Target")),
            conn_type=str(data.get("conn_type", "local")),
            host=str(data.get("host", "")),
            port=int(data.get("port", 22) or 22),
            user=str(data.get("user", "")),
            ssh_key=str(data.get("ssh_key", "")),
            mount_path=str(data.get("mount_path", "")),
        )


@dataclass
class SyncProfile:
    """A saved rsync synchronization job profile."""

    id: str
    name: str
    source: str
    destination: str
    description: str = ""
    folder: str = "General"
    connection_id: str = "local"
    archive: bool = True
    compress: bool = True
    delete_extraneous: bool = False
    checksum: bool = False
    update_only: bool = False
    extra_flags: list[str] = field(default_factory=list)
    exclusions: list[str] = field(default_factory=list)
    bandwidth_limit_kbps: int = 0
    last_run_time: str = ""
    last_run_status: str = ""  # "success" | "failed" | "aborted" | ""
    last_run_duration: float = 0.0

    def effective_flags(self) -> list[str]:
        """Build the list of rsync flags configured on this profile."""
        flags: list[str] = []
        if self.archive:
            flags.append("-a")
        flags.append("-v")
        if self.compress:
            flags.append("-z")
        flags.append("--human-readable")
        if self.update_only:
            flags.append("-u")
        if self.checksum:
            flags.append("-c")
        if self.delete_extraneous:
            flags.append("--delete")
        if self.bandwidth_limit_kbps > 0:
            flags.append(f"--bwlimit={self.bandwidth_limit_kbps}")
        for extra in self.extra_flags:
            cleaned = extra.strip()
            if cleaned and cleaned not in flags:
                flags.append(cleaned)
        return flags

    def format_flags(self) -> str:
        """Return a readable string representation of active rsync flags."""
        return " ".join(self.effective_flags())

    def format_exclusions(self) -> str:
        """Return a comma-separated list of exclusion patterns or 'None'."""
        if not self.exclusions:
            return "None"
        return ", ".join(self.exclusions)

    def to_dict(self) -> dict[str, Any]:
        """Serialize profile to a TOML-safe dictionary."""
        return {
            "id": self.id,
            "name": self.name,
            "description": self.description,
            "folder": self.folder,
            "source": self.source,
            "destination": self.destination,
            "connection_id": self.connection_id,
            "archive": self.archive,
            "compress": self.compress,
            "delete_extraneous": self.delete_extraneous,
            "checksum": self.checksum,
            "update_only": self.update_only,
            "extra_flags": list(self.extra_flags),
            "exclusions": list(self.exclusions),
            "bandwidth_limit_kbps": self.bandwidth_limit_kbps,
            "last_run_time": self.last_run_time,
            "last_run_status": self.last_run_status,
            "last_run_duration": float(self.last_run_duration),
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> SyncProfile:
        """Deserialize profile from dictionary."""
        return cls(
            id=str(data.get("id", "")),
            name=str(data.get("name", "Unnamed Profile")),
            description=str(data.get("description", "")),
            folder=str(data.get("folder", "General") or "General"),
            source=str(data.get("source", "")),
            destination=str(data.get("destination", "")),
            connection_id=str(data.get("connection_id", "local")),
            archive=bool(data.get("archive", True)),
            compress=bool(data.get("compress", True)),
            delete_extraneous=bool(data.get("delete_extraneous", False)),
            checksum=bool(data.get("checksum", False)),
            update_only=bool(data.get("update_only", False)),
            extra_flags=[str(x) for x in data.get("extra_flags", [])],
            exclusions=[str(x) for x in data.get("exclusions", [])],
            bandwidth_limit_kbps=int(data.get("bandwidth_limit_kbps", 0) or 0),
            last_run_time=str(data.get("last_run_time", "")),
            last_run_status=str(data.get("last_run_status", "")),
            last_run_duration=float(data.get("last_run_duration", 0.0) or 0.0),
        )


@dataclass
class DiffItem:
    """A single file/directory change decoded from `rsync --itemize-changes`."""

    change_type: str  # "ADD" | "MOD" | "DEL"
    path: str
    raw_code: str
    reason: str
    item_kind: str = "file"  # "file" | "dir" | "symlink"


@dataclass
class DiffSummary:
    """Result of a dry-run simulation for a profile."""

    profile_id: str
    profile_name: str
    items: list[DiffItem] = field(default_factory=list)
    additions: int = 0
    modifications: int = 0
    deletions: int = 0
    total_transfer_bytes: int = 0
    duration_seconds: float = 0.0
    command: list[str] = field(default_factory=list)
    error: str = ""

    @property
    def total_changes(self) -> int:
        return len(self.items)


@dataclass
class ProgressUpdate:
    """Real-time progress snapshot parsed from `rsync --info=progress2`."""

    bytes_transferred: int = 0
    percentage: int = 0
    speed: str = "0 B/s"
    eta: str = "0:00:00"
    files_transferred: int = 0
    files_to_check: int = 0
    total_files: int = 0


@dataclass
class HistoryRecord:
    """Audit trail record for a completed, failed, or aborted rsync execution."""

    id: str
    timestamp: str
    profile_id: str
    profile_name: str
    mode: str  # "sync" | "dry-run"
    status: str  # "success" | "failed" | "aborted"
    duration_seconds: float
    bytes_transferred: int = 0
    files_transferred: int = 0
    exit_code: int = 0
    error_message: str = ""
    summary: str = ""
    command: str = ""

    def to_dict(self) -> dict[str, Any]:
        return {
            "id": self.id,
            "timestamp": self.timestamp,
            "profile_id": self.profile_id,
            "profile_name": self.profile_name,
            "mode": self.mode,
            "status": self.status,
            "duration_seconds": round(self.duration_seconds, 2),
            "bytes_transferred": self.bytes_transferred,
            "files_transferred": self.files_transferred,
            "exit_code": self.exit_code,
            "error_message": self.error_message,
            "summary": self.summary,
            "command": self.command,
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> HistoryRecord:
        return cls(
            id=str(data.get("id", "")),
            timestamp=str(data.get("timestamp", "")),
            profile_id=str(data.get("profile_id", "")),
            profile_name=str(data.get("profile_name", "Unknown")),
            mode=str(data.get("mode", "sync")),
            status=str(data.get("status", "failed")),
            duration_seconds=float(data.get("duration_seconds", 0.0) or 0.0),
            bytes_transferred=int(data.get("bytes_transferred", 0) or 0),
            files_transferred=int(data.get("files_transferred", 0) or 0),
            exit_code=int(data.get("exit_code", 0) or 0),
            error_message=str(data.get("error_message", "")),
            summary=str(data.get("summary", "")),
            command=str(data.get("command", "")),
        )
