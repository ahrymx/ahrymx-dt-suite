"""Configuration and lightweight text-file history storage for rsynctui."""

from __future__ import annotations

import json
import os
from pathlib import Path
from typing import Any

import tomli_w
import tomllib

from rsynctui.core.models import ConnectionTarget, HistoryRecord, SyncProfile

MAX_HISTORY_RECORDS = 500


def resolve_config_dir(override: Path | str | None = None) -> Path:
    """Resolve the configuration directory for rsynctui."""
    if override is not None:
        return Path(override).expanduser()
    env_dir = os.environ.get("RSYNCTUI_CONFIG_DIR")
    if env_dir:
        return Path(env_dir).expanduser()
    xdg = os.environ.get("XDG_CONFIG_HOME")
    base = Path(xdg).expanduser() if xdg else Path.home() / ".config"
    return base / "ahrymx.rsynctui"


def default_connections() -> list[ConnectionTarget]:
    """Return default seed connections for a fresh installation."""
    return [
        ConnectionTarget(
            id="local",
            name="Local Filesystem",
            conn_type="local",
            mount_path=str(Path.home()),
        ),
        ConnectionTarget(
            id="nas-primary",
            name="Home NAS Share",
            conn_type="nas",
            mount_path="/mnt/nas",
        ),
        ConnectionTarget(
            id="ssh-vps",
            name="Backup SSH Server",
            conn_type="ssh",
            host="backup-vps",
            port=22,
            user="backup",
        ),
    ]


def default_profiles() -> list[SyncProfile]:
    """Return default seed sync profiles for a fresh installation."""
    return [
        SyncProfile(
            id="notes-backup",
            name="Notes Backup",
            description="Mirror personal markdown notes and knowledge base to local backup folder",
            folder="Backups",
            source="~/Notes/",
            destination="~/Backups/notes/",
            connection_id="local",
            archive=True,
            compress=False,
            delete_extraneous=True,
            exclusions=[".git/", "*.tmp", ".obsidian/workspace.json", "*.swp"],
        ),
        SyncProfile(
            id="photos-nas",
            name="Photos to NAS",
            description="Push photo library to mounted NAS share without deleting archived originals",
            folder="Media",
            source="~/Pictures/",
            destination="/mnt/nas/photos/",
            connection_id="nas-primary",
            archive=True,
            compress=False,
            delete_extraneous=False,
            update_only=True,
            exclusions=["*.part", ".thumbnails/", ".DS_Store", "Thumbs.db"],
        ),
        SyncProfile(
            id="configs-remote",
            name="Configs to Remote Server",
            description="Encrypted SSH transfer of dotfiles and user configs to remote backup host",
            folder="Servers",
            source="~/.config/",
            destination="backup@backup-vps:/var/backups/configs/",
            connection_id="ssh-vps",
            archive=True,
            compress=True,
            delete_extraneous=True,
            bandwidth_limit_kbps=5000,
            exclusions=["google-chrome/", "chromium/", "cache/", "Code/Cache/", "*.log"],
        ),
    ]


class ConfigStore:
    """Manages TOML configuration files and JSONL run history."""

    def __init__(self, config_dir: Path | str | None = None) -> None:
        self.config_dir = resolve_config_dir(config_dir)
        self.profiles_path = self.config_dir / "profiles.toml"
        self.connections_path = self.config_dir / "connections.toml"
        self.settings_path = self.config_dir / "settings.toml"
        self.history_path = self.config_dir / "history.jsonl"

    def ensure_dir(self) -> None:
        self.config_dir.mkdir(parents=True, exist_ok=True)

    # -- Profiles & Folders ---------------------------------------------------

    def load_folders(self) -> list[str]:
        """Load configured folder names from profiles.toml or derive from profiles."""
        if not self.profiles_path.exists():
            return ["Backups", "Media", "Servers"]
        try:
            with self.profiles_path.open("rb") as f:
                data = tomllib.load(f)
            raw_folders = data.get("folders", [])
            if isinstance(raw_folders, list) and raw_folders:
                return [str(x) for x in raw_folders if str(x).strip()]
        except Exception:
            pass
        profiles = self.load_profiles()
        unique = {p.folder for p in profiles if p.folder}
        if not unique:
            unique = {"General"}
        return sorted(list(unique))

    def load_profiles(self) -> list[SyncProfile]:
        """Load profiles from profiles.toml, or seed defaults if missing."""
        if not self.profiles_path.exists():
            profiles = default_profiles()
            self.save_profiles(profiles, folders=["Backups", "Media", "Servers"])
            return profiles
        try:
            with self.profiles_path.open("rb") as f:
                data = tomllib.load(f)
            raw_list = data.get("profiles", [])
            if not isinstance(raw_list, list):
                return default_profiles()
            return [SyncProfile.from_dict(item) for item in raw_list if isinstance(item, dict)]
        except Exception:
            return default_profiles()

    def save_profiles(
        self,
        profiles: list[SyncProfile],
        folders: list[str] | None = None,
    ) -> None:
        """Persist profiles and folder list to profiles.toml."""
        self.ensure_dir()
        if folders is None:
            folders = self.load_folders()
            for p in profiles:
                if p.folder and p.folder not in folders:
                    folders.append(p.folder)

        payload = {
            "folders": list(folders),
            "profiles": [p.to_dict() for p in profiles],
        }
        with self.profiles_path.open("wb") as f:
            tomli_w.dump(payload, f)

    def save_folders(self, folders: list[str]) -> None:
        """Persist the folder list while preserving existing profiles."""
        profiles = self.load_profiles()
        self.save_profiles(profiles, folders=folders)

    # -- Connections ----------------------------------------------------------

    def load_connections(self) -> list[ConnectionTarget]:
        """Load connections from connections.toml, or seed defaults if missing."""
        if not self.connections_path.exists():
            conns = default_connections()
            self.save_connections(conns)
            return conns
        try:
            with self.connections_path.open("rb") as f:
                data = tomllib.load(f)
            raw_list = data.get("connections", [])
            if not isinstance(raw_list, list):
                return default_connections()
            return [
                ConnectionTarget.from_dict(item) for item in raw_list if isinstance(item, dict)
            ]
        except Exception:
            return default_connections()

    def save_connections(self, connections: list[ConnectionTarget]) -> None:
        """Persist connections to connections.toml."""
        self.ensure_dir()
        payload = {"connections": [c.to_dict() for c in connections]}
        with self.connections_path.open("wb") as f:
            tomli_w.dump(payload, f)

    # -- History (Lightweight JSONL text file) --------------------------------

    def load_history(self) -> list[HistoryRecord]:
        """Read past runs directly from history.jsonl, newest first."""
        if not self.history_path.exists():
            return []
        records: list[HistoryRecord] = []
        try:
            for line in self.history_path.read_text(encoding="utf-8").splitlines():
                stripped = line.strip()
                if not stripped:
                    continue
                try:
                    obj = json.loads(stripped)
                    if isinstance(obj, dict):
                        records.append(HistoryRecord.from_dict(obj))
                except json.JSONDecodeError:
                    continue
        except OSError:
            return []
        records.reverse()
        return records

    def append_history(self, record: HistoryRecord) -> None:
        """Append a run record to history.jsonl and prune old entries beyond limit."""
        self.ensure_dir()
        existing = self.load_history()
        existing.insert(0, record)
        trimmed = existing[:MAX_HISTORY_RECORDS]
        # Write back oldest-first so file remains chronological on disk
        lines = [json.dumps(r.to_dict(), ensure_ascii=False) for r in reversed(trimmed)]
        self.history_path.write_text("\n".join(lines) + ("\n" if lines else ""), encoding="utf-8")

    def delete_history_entry(self, record_id: str) -> None:
        """Remove a specific history entry by ID."""
        existing = [r for r in self.load_history() if r.id != record_id]
        self.ensure_dir()
        lines = [json.dumps(r.to_dict(), ensure_ascii=False) for r in reversed(existing)]
        self.history_path.write_text("\n".join(lines) + ("\n" if lines else ""), encoding="utf-8")

    def clear_history(self) -> None:
        """Clear all run history."""
        if self.history_path.exists():
            self.history_path.write_text("", encoding="utf-8")

    # -- App Settings ---------------------------------------------------------

    def load_settings(self) -> dict[str, Any]:
        if not self.settings_path.exists():
            return {"theme": "tokyo-night"}
        try:
            with self.settings_path.open("rb") as f:
                return tomllib.load(f)
        except Exception:
            return {"theme": "tokyo-night"}
