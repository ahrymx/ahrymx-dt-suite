"""Unit tests for SwayStartupManager and MockStartupManager."""

from __future__ import annotations

import pytest

from settuings.wm.mock.backend import MockStartupManager
from settuings.wm.sway.managed import ManagedConf
from settuings.wm.sway.startup import StartupEntry, SwayStartupManager, _parse_exec_line


def test_startup_entry_validation():
    e1 = StartupEntry(cmd="waybar", exec_type="exec")
    assert e1.serialised == "exec waybar"

    e2 = StartupEntry(cmd="waybar", exec_type="exec_always")
    assert e2.serialised == "exec_always waybar"

    with pytest.raises(ValueError):
        StartupEntry(cmd="waybar", exec_type="invalid")


def test_parse_exec_line():
    assert _parse_exec_line("exec waybar") == StartupEntry("waybar", "exec")
    assert _parse_exec_line("exec_always mako") == StartupEntry("mako", "exec_always")
    assert _parse_exec_line("exec\t~/test.sh") == StartupEntry("~/test.sh", "exec")
    assert _parse_exec_line("something else") is None
    assert _parse_exec_line("") is None


def test_sway_startup_manager(tmp_path):
    conf_file = ManagedConf("settuings-startup.conf", tmp_path)
    recorded = []
    mgr = SwayStartupManager(conf_file, record_cmd_fn=recorded.append)

    # Initially empty
    assert mgr.read_config() == []

    # Add commands
    r1 = mgr.add(StartupEntry("waybar", "exec"))
    assert r1.success
    r2 = mgr.add(StartupEntry("mako", "exec_always"))
    assert r2.success
    r3 = mgr.add(StartupEntry("nm-applet --indicator", "exec"))
    assert r3.success

    entries = mgr.read_config()
    assert len(entries) == 3
    assert entries[0].cmd == "waybar"
    assert entries[1].cmd == "mako"
    assert entries[2].cmd == "nm-applet --indicator"

    # Reject duplicate
    r_dup = mgr.add(StartupEntry("waybar", "exec"))
    assert not r_dup.success

    # Move up
    mgr.move_up(1)
    entries = mgr.read_config()
    assert entries[0].cmd == "mako"
    assert entries[1].cmd == "waybar"

    # Move down
    mgr.move_down(0)
    entries = mgr.read_config()
    assert entries[0].cmd == "waybar"
    assert entries[1].cmd == "mako"

    # Edit
    mgr.edit(1, StartupEntry("dunst", "exec"))
    entries = mgr.read_config()
    assert entries[1].cmd == "dunst"

    # Remove
    r_del = mgr.remove("dunst")
    assert r_del.success
    entries = mgr.read_config()
    assert len(entries) == 2
    assert entries[0].cmd == "waybar"
    assert entries[1].cmd == "nm-applet --indicator"

    # Remove nonexistent
    r_del_none = mgr.remove("nonexistent")
    assert not r_del_none.success


def test_mock_startup_manager():
    recorded = []
    mgr = MockStartupManager(recorded.append)
    entries = mgr.read_config()
    assert len(entries) >= 2

    # Add
    res = mgr.add(StartupEntry("test-daemon", "exec"))
    assert res.success
    assert any(e.cmd == "test-daemon" for e in mgr.read_config())

    # Edit
    res = mgr.edit(0, StartupEntry("waybar-v2", "exec"))
    assert res.success
    assert mgr.read_config()[0].cmd == "waybar-v2"

    # Move
    res = mgr.move_down(0)
    assert res.success
    assert mgr.read_config()[1].cmd == "waybar-v2"

    # Remove
    res = mgr.remove("test-daemon")
    assert res.success
    assert not any(e.cmd == "test-daemon" for e in mgr.read_config())
