"""Unit tests for rsynctui data models and formatting helpers."""

from __future__ import annotations

from rsynctui.core.models import (
    ConnectionTarget,
    HistoryRecord,
    SyncProfile,
    format_bytes,
    format_duration,
)


def test_format_bytes() -> None:
    assert format_bytes(None) == "—"
    assert format_bytes(-5) == "—"
    assert format_bytes(0) == "0 B"
    assert format_bytes(512) == "512 B"
    assert format_bytes(2048) == "2.0 KB"
    assert format_bytes(1024 * 1024 * 5) == "5.0 MB"


def test_format_duration() -> None:
    assert format_duration(None) == "—"
    assert format_duration(-1) == "—"
    assert format_duration(4.25) == "4.2s"
    assert format_duration(125.0) == "2m 05s"
    assert format_duration(3665.0) == "1h 01m 05s"


def test_connection_target_serialization_and_display() -> None:
    ssh_conn = ConnectionTarget(
        id="vps",
        name="Remote VPS",
        conn_type="ssh",
        host="backup.example.com",
        port=2222,
        user="admin",
        status="online",
    )
    assert ssh_conn.target_display == "ssh://admin@backup.example.com:2222"
    assert ssh_conn.type_badge == "SSH"
    assert ssh_conn.is_healthy is True

    round_trip = ConnectionTarget.from_dict(ssh_conn.to_dict())
    assert round_trip.id == "vps"
    assert round_trip.port == 2222
    assert round_trip.user == "admin"

    nas_conn = ConnectionTarget(
        id="nas",
        name="Home NAS",
        conn_type="nas",
        mount_path="/mnt/nas",
        status="unmounted",
    )
    assert nas_conn.target_display == "/mnt/nas"
    assert nas_conn.type_badge == "NAS"
    assert nas_conn.is_healthy is False


def test_sync_profile_flags_and_serialization() -> None:
    prof = SyncProfile(
        id="notes",
        name="Notes Backup",
        source="~/Notes/",
        destination="/mnt/backup/notes/",
        archive=True,
        compress=True,
        delete_extraneous=True,
        checksum=True,
        update_only=True,
        bandwidth_limit_kbps=1000,
        exclusions=[".git/", "*.tmp"],
    )
    flags = prof.effective_flags()
    assert "-a" in flags
    assert "-z" in flags
    assert "--delete" in flags
    assert "-c" in flags
    assert "-u" in flags
    assert "--bwlimit=1000" in flags
    assert prof.format_exclusions() == ".git/, *.tmp"

    restored = SyncProfile.from_dict(prof.to_dict())
    assert restored.id == "notes"
    assert restored.folder == "General"
    assert restored.delete_extraneous is True
    assert restored.exclusions == [".git/", "*.tmp"]

    custom_folder_prof = SyncProfile(
        id="photos",
        name="Photos",
        source="~/Pictures/",
        destination="/mnt/nas/photos/",
        folder="Media",
    )
    assert custom_folder_prof.folder == "Media"
    restored_custom = SyncProfile.from_dict(custom_folder_prof.to_dict())
    assert restored_custom.folder == "Media"


def test_history_record_round_trip() -> None:
    rec = HistoryRecord(
        id="run-1",
        timestamp="2026-10-27 12:00:00",
        profile_id="notes",
        profile_name="Notes Backup",
        mode="sync",
        status="success",
        duration_seconds=3.456,
        bytes_transferred=1048576,
        files_transferred=12,
        exit_code=0,
        summary="12 files (1.0 MB) in 3.5s",
        command="rsync -av ~/Notes/ /mnt/backup/notes/",
    )
    restored = HistoryRecord.from_dict(rec.to_dict())
    assert restored.id == "run-1"
    assert restored.duration_seconds == 3.46
    assert restored.files_transferred == 12
