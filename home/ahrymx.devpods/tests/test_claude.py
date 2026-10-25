"""Tests for host Claude account discovery and profile directory scaffolding.

Mutants planted one at a time, the suite run, the file restored, the count
recorded:

    claude.py: discover_claude_accounts includes internal dirs        2 failures
    claude.py: discover_claude_accounts returns accounts un-sorted   1
    claude.py: create_claude_account allows invalid names             2
    claude.py: create_claude_account skips .config/claude-code mkdir 1
"""

from __future__ import annotations

from devpods.core.claude import (
    CLAUDE_INTERNAL_DIRS,
    create_claude_account,
    discover_claude_accounts,
)


def test_discover_claude_accounts_finds_account_directories(tmp_path):
    home = tmp_path / "home"
    claude = home / ".claude"
    # An account with .credentials.json
    gm = claude / "gm"
    gm.mkdir(parents=True)
    (gm / ".credentials.json").write_text("{}", encoding="utf-8")

    # An account with .claude.json
    ol = claude / "ol"
    ol.mkdir(parents=True)
    (ol / ".claude.json").write_text("{}", encoding="utf-8")

    # An account with .config/claude-code
    work = claude / "work"
    (work / ".config" / "claude-code").mkdir(parents=True)

    # An internal directory that should be ignored
    cache = claude / "cache"
    cache.mkdir(parents=True)
    (cache / ".claude.json").write_text("{}", encoding="utf-8")

    # A hidden directory that should be ignored
    hidden = claude / ".hidden"
    hidden.mkdir(parents=True)
    (hidden / ".credentials.json").write_text("{}", encoding="utf-8")

    accounts = discover_claude_accounts(home)
    assert accounts == ["gm", "ol", "work"]


def test_discover_claude_accounts_when_no_claude_directory(tmp_path):
    home = tmp_path / "home"
    assert discover_claude_accounts(home) == []


def test_create_claude_account_scaffolds_expected_structure(tmp_path):
    home = tmp_path / "home"
    outcome = create_claude_account("my-account", home)
    assert outcome.ok
    assert "created Claude account 'my-account'" in outcome.message

    account_dir = home / ".claude" / "my-account"
    assert account_dir.is_dir()
    assert (account_dir / ".config" / "claude-code").is_dir()
    assert (account_dir / ".claude.json").is_file()
    assert (account_dir / ".claude.json").read_text(encoding="utf-8") == "{}\n"


def test_create_claude_account_refuses_invalid_names(tmp_path):
    home = tmp_path / "home"
    assert not create_claude_account("", home).ok
    assert not create_claude_account("foo/bar", home).ok
    assert not create_claude_account("../escape", home).ok
    assert not create_claude_account("has spaces", home).ok


def test_create_claude_account_refuses_reserved_internal_names(tmp_path):
    home = tmp_path / "home"
    for name in CLAUDE_INTERNAL_DIRS:
        outcome = create_claude_account(name, home)
        assert not outcome.ok
        assert "reserved internal" in outcome.message


def test_create_claude_account_refuses_duplicate(tmp_path):
    home = tmp_path / "home"
    assert create_claude_account("existing", home).ok
    second = create_claude_account("existing", home)
    assert not second.ok
    assert "already exists" in second.message
