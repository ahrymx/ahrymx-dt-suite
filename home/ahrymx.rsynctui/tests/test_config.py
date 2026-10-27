"""Tests for TOML configuration and JSONL history persistence."""

from __future__ import annotations

from pathlib import Path

from rsynctui.core.config import ConfigStore
from rsynctui.core.models import ConnectionTarget, HistoryRecord, SyncProfile


def test_config_store_seeds_and_persists_profiles(tmp_path: Path) -> None:
    store = ConfigStore(tmp_path / "cfg")
    profiles = store.load_profiles()
    assert len(profiles) >= 3
    assert (tmp_path / "cfg" / "profiles.toml").exists()

    folders = store.load_folders()
    assert "Backups" in folders
    assert "Media" in folders
    assert "Servers" in folders

    custom = [
        SyncProfile(
            id="custom-job",
            name="Custom Job",
            folder="Work",
            source="/src/",
            destination="/dst/",
            delete_extraneous=True,
        )
    ]
    store.save_profiles(custom, folders=["Work", "Archive"])
    reloaded = store.load_profiles()
    assert len(reloaded) == 1
    assert reloaded[0].id == "custom-job"
    assert reloaded[0].folder == "Work"
    assert reloaded[0].delete_extraneous is True

    reloaded_folders = store.load_folders()
    assert "Work" in reloaded_folders
    assert "Archive" in reloaded_folders


def test_config_store_seeds_and_persists_connections(tmp_path: Path) -> None:
    store = ConfigStore(tmp_path / "cfg")
    conns = store.load_connections()
    assert len(conns) >= 3
    assert (tmp_path / "cfg" / "connections.toml").exists()

    custom_conn = [
        ConnectionTarget(
            id="my-ssh",
            name="My SSH Box",
            conn_type="ssh",
            host="10.0.0.5",
            port=2200,
        )
    ]
    store.save_connections(custom_conn)
    reloaded = store.load_connections()
    assert len(reloaded) == 1
    assert reloaded[0].host == "10.0.0.5"
    assert reloaded[0].port == 2200


def test_config_store_history_jsonl(tmp_path: Path) -> None:
    store = ConfigStore(tmp_path / "cfg")
    assert store.load_history() == []

    r1 = HistoryRecord(
        id="run-1",
        timestamp="2026-10-27 10:00:00",
        profile_id="p1",
        profile_name="Profile 1",
        mode="sync",
        status="success",
        duration_seconds=1.2,
    )
    r2 = HistoryRecord(
        id="run-2",
        timestamp="2026-10-27 11:00:00",
        profile_id="p1",
        profile_name="Profile 1",
        mode="sync",
        status="failed",
        duration_seconds=0.5,
        exit_code=23,
    )
    store.append_history(r1)
    store.append_history(r2)

    loaded = store.load_history()
    # Most recent first
    assert [r.id for r in loaded] == ["run-2", "run-1"]

    store.delete_history_entry("run-2")
    assert [r.id for r in store.load_history()] == ["run-1"]

    store.clear_history()
    assert store.load_history() == []
