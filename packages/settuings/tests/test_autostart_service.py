"""Unit tests for XdgAutostartManager."""

from __future__ import annotations

from pathlib import Path

from settuings.services.autostart import XdgAutostartEntry, XdgAutostartManager


def test_xdg_autostart_manager(tmp_path: Path):
    user_dir = tmp_path / "user_autostart"
    sys_dir = tmp_path / "sys_autostart"
    user_dir.mkdir()
    sys_dir.mkdir()

    # Prepopulate a system autostart file
    sys_file = sys_dir / "system-app.desktop"
    sys_file.write_text(
        """[Desktop Entry]
Type=Application
Name=System App
Exec=system-app-cmd --daemon
Comment=System service launcher
Hidden=false
""",
        encoding="utf-8",
    )

    mgr = XdgAutostartManager(user_dir=user_dir, system_dirs=[sys_dir])

    # Test read_all includes system app
    entries = mgr.read_all()
    assert len(entries) == 1
    assert entries[0].name == "System App"
    assert entries[0].enabled is True
    assert entries[0].is_user_owned is False

    # Add a user app
    user_entry = XdgAutostartEntry(
        name="My Custom App",
        exec_cmd="custom-cmd",
        comment="Testing autostart",
        enabled=True,
    )
    dest = mgr.add(user_entry)
    assert dest.exists()
    assert dest.parent == user_dir

    entries = mgr.read_all()
    assert len(entries) == 2

    # Toggle user app disabled
    added_entry = next(e for e in entries if e.name == "My Custom App")
    mgr.set_enabled(added_entry, enabled=False)

    entries = mgr.read_all()
    updated = next(e for e in entries if e.name == "My Custom App")
    assert updated.enabled is False

    # Toggle system app disabled (creates user override)
    sys_entry = next(e for e in entries if e.name == "System App")
    mgr.set_enabled(sys_entry, enabled=False)

    override_path = user_dir / "system-app.desktop"
    assert override_path.exists()
    assert "Hidden=true" in override_path.read_text()

    entries = mgr.read_all()
    overridden = next(e for e in entries if e.name == "System App")
    assert overridden.enabled is False
    assert overridden.is_user_owned is True

    # Remove user app
    mgr.remove(added_entry)
    assert not dest.exists()
    entries = mgr.read_all()
    assert len(entries) == 1
