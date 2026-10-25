"""Host Claude Code accounts and profile directories.

Discovers existing account profiles stored under `~/.claude/` (e.g. `gm`, `ol`)
and scaffolds new account profiles with the expected directory structure
(`~/.claude/<account>/.config/claude-code/` and `.claude.json`).

Neither the Claude CLI nor agy is run on the host; this module only manages the
on-disk profile structure that devpods bind-mounts into containers.
"""

from __future__ import annotations

import re
from pathlib import Path

from devpods.core.models import Outcome

#: Subdirectories under `~/.claude` created by the Claude Code CLI itself rather
#: than being user account profiles.
CLAUDE_INTERNAL_DIRS = (
    "backups",
    "cache",
    "daemon",
    "file-history",
    "jobs",
    "memory",
    "paste-cache",
    "plans",
    "plugins",
    "projects",
    "session-env",
    "sessions",
    "shell-snapshots",
    "skills",
    "tasks",
    "telemetry",
)

_ACCOUNT_SAFE = re.compile(r"^[a-zA-Z0-9_-]+$")


def claude_dir(home: Path | None = None) -> Path:
    """The host's `~/.claude` directory."""
    return (home or Path.home()) / ".claude"


def discover_claude_accounts(home: Path | None = None) -> list[str]:
    """All account profile names found under `~/.claude/`.

    Recognises subdirectories that are not internal CLI bookkeeping directories
    and that hold account markers (`.credentials.json`, `.claude.json`, or
    `.config/claude-code`).
    """
    base = claude_dir(home)
    if not base.is_dir():
        return []

    accounts: list[str] = []
    try:
        children = sorted(base.iterdir(), key=lambda p: p.name.lower())
    except OSError:
        return []

    for child in children:
        if not child.is_dir():
            continue
        name = child.name
        if name.startswith(".") or name.lower() in CLAUDE_INTERNAL_DIRS:
            continue
        if (
            (child / ".credentials.json").is_file()
            or (child / ".claude.json").is_file()
            or (child / ".config" / "claude-code").is_dir()
        ):
            accounts.append(name)

    return sorted(accounts)


def create_claude_account(name: str, home: Path | None = None) -> Outcome:
    """Create a new account profile structure under `~/.claude/<name>`.

    Validates that the name is a safe identifier, ensures the account directory
    and its `.config/claude-code` subdirectory exist, and initializes an empty
    `.claude.json` if absent.
    """
    clean_name = name.strip()
    if not clean_name or not _ACCOUNT_SAFE.match(clean_name):
        return Outcome(
            ok=False,
            message="invalid account name",
            detail="Account name must contain only letters, numbers, hyphens, and underscores.",
        )

    if clean_name.lower() in CLAUDE_INTERNAL_DIRS:
        return Outcome(
            ok=False,
            message=f"'{clean_name}' is a reserved internal Claude directory name",
            detail="Choose a different account name.",
        )

    base = claude_dir(home)
    target = base / clean_name
    if target.exists():
        return Outcome(
            ok=False,
            message=f"account '{clean_name}' already exists",
            detail=str(target),
        )

    try:
        config_dir = target / ".config" / "claude-code"
        config_dir.mkdir(parents=True, exist_ok=True)
        claude_json = target / ".claude.json"
        if not claude_json.exists():
            claude_json.write_text("{}\n", encoding="utf-8")
    except OSError as error:
        return Outcome(
            ok=False,
            message=f"could not create account '{clean_name}'",
            detail=str(error),
        )

    return Outcome(ok=True, message=f"created Claude account '{clean_name}'")
