"""Unit tests for ShortcutManager and DesktopEntry."""

from __future__ import annotations

from pathlib import Path

from settuings.services.shortcuts import DesktopEntry, ShortcutManager, _strip_echoed_key


def test_strip_echoed_key():
    assert _strip_echoed_key("exec_cmd", "Exec=/usr/bin/firefox %u") == "/usr/bin/firefox %u"
    assert _strip_echoed_key("name", "Name=My App") == "My App"
    assert _strip_echoed_key("comment", "comment=Some description") == "Some description"
    assert _strip_echoed_key("exec_cmd", "/usr/bin/alacritty") == "/usr/bin/alacritty"


def test_shortcuts_manager(tmp_path: Path):
    user_dir = tmp_path / "user_apps"
    sys_dir = tmp_path / "sys_apps"
    user_dir.mkdir()
    sys_dir.mkdir()

    # Prepopulate a system application
    sys_app = sys_dir / "system-calc.desktop"
    sys_app.write_text(
        """[Desktop Entry]
Type=Application
Name=System Calculator
Exec=calc
Icon=calc-icon
Categories=Utility;Calculator;
Terminal=false
""",
        encoding="utf-8",
    )

    mgr = ShortcutManager(user_dir=user_dir, system_dirs=[sys_dir])

    # List system and all
    system_entries = mgr.list_system()
    assert len(system_entries) == 1
    assert system_entries[0].name == "System Calculator"
    assert system_entries[0].is_user_owned is False

    all_entries = mgr.list_all()
    assert len(all_entries) == 1

    # Create a new user application
    new_entry = DesktopEntry(
        path=Path("."),
        name="Custom Launcher",
        exec_cmd="~/scripts/run.sh",
        categories="Utility;",
        terminal=True,
    )
    dest_path = mgr.create(new_entry)
    assert dest_path.exists()
    assert dest_path.parent == user_dir

    user_entries = mgr.list_user()
    assert len(user_entries) == 1
    assert user_entries[0].name == "Custom Launcher"
    assert user_entries[0].terminal is True
    assert user_entries[0].is_user_owned is True

    # Override the system application
    sys_entry = next(e for e in mgr.list_all() if e.name == "System Calculator")
    sys_entry.name = "Customized Calculator"
    sys_entry.exec_cmd = "calc --advanced"
    override_path = mgr.write(sys_entry)

    assert override_path.exists()
    assert override_path.parent == user_dir
    assert override_path.name == "system-calc.desktop"

    # Now list_all should have 2 entries, both user-owned
    merged = mgr.list_all()
    assert len(merged) == 2
    assert all(e.is_user_owned for e in merged)

    calc = next(e for e in merged if e.path.name == "system-calc.desktop")
    assert calc.name == "Customized Calculator"
    assert calc.exec_cmd == "calc --advanced"

    # Delete the user override
    ok = mgr.delete(override_path)
    assert ok is True
    assert not override_path.exists()

    # After deleting override, the system application is visible again
    merged_after = mgr.list_all()
    assert len(merged_after) == 2
    sys_reverted = next(e for e in merged_after if e.path.name == "system-calc.desktop")
    assert sys_reverted.is_user_owned is False
    assert sys_reverted.name == "System Calculator"

    # Attempt to delete the system app must fail
    assert mgr.delete(sys_app) is False
