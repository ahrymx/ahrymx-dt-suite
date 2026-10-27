"""Textual UI integration tests for RsyncTuiApp across all 5 tabs."""

from __future__ import annotations

from pathlib import Path

import pytest
from rsynctui.core.models import SyncProfile
from rsynctui.ui.app import RsyncTuiApp
from rsynctui.ui.widgets.ribbon import TabRibbon
from textual.widgets import Button, DataTable, Label


@pytest.mark.asyncio
async def test_app_layout_has_no_sidebar_and_renders_five_tabs(tmp_path: Path) -> None:
    app = RsyncTuiApp(config_dir=tmp_path / "cfg")
    async with app.run_test(size=(100, 30)) as pilot:
        # Must NOT have a navigation sidebar
        assert len(app.query("#app-sidebar")) == 0
        assert len(app.query("Sidebar")) == 0

        # Must have TabRibbon below Header with all 5 tab pills
        ribbon = app.query_one("#tab-ribbon", TabRibbon)
        assert ribbon.active_tab == "profiles"
        for tab_id, expected_label in (
            ("profiles", "[1. Profiles]"),
            ("plan_diff", "[2. Plan & Diff]"),
            ("monitor", "[3. Monitor]"),
            ("history", "[4. History]"),
            ("connections", "[5. Connections]"),
        ):
            btn = app.query_one(f"#tab-pill-{tab_id}", Button)
            assert str(btn.label) == expected_label

        # Switch tabs with number keys 1-5
        for key, tab_id in (
            ("2", "plan_diff"),
            ("3", "monitor"),
            ("4", "history"),
            ("5", "connections"),
            ("1", "profiles"),
        ):
            await pilot.press(key)
            await pilot.pause()
            assert app.active_tab == tab_id
            assert ribbon.active_tab == tab_id


@pytest.mark.asyncio
async def test_plan_and_diff_to_approve_and_sync_workflow(tmp_path: Path) -> None:
    src = tmp_path / "source_dir"
    dst = tmp_path / "dest_dir"
    src.mkdir()
    dst.mkdir()
    (src / "new_note.md").write_text("# Test Note\n", encoding="utf-8")
    (dst / "stale.txt").write_text("remove me\n", encoding="utf-8")

    cfg_dir = tmp_path / "cfg"
    app = RsyncTuiApp(config_dir=cfg_dir)
    test_profile = SyncProfile(
        id="live-test",
        name="Live Test Job",
        description="End-to-end test job",
        source=f"{src}/",
        destination=f"{dst}/",
        connection_id="local",
        compress=False,
        delete_extraneous=True,
    )
    app.profiles = [test_profile]
    app.store.save_profiles(app.profiles)

    async with app.run_test(size=(110, 32)) as pilot:
        # Verify Tab 1 summary shows our profile
        assert "Live Test Job" in str(app.query_one("#sum-title", Label).render())

        # Trigger Plan & Diff (key 'p') -> runs dry-run and navigates to Tab 2
        await pilot.press("p")
        await pilot.pause(0.4)
        assert app.active_tab == "plan_diff"

        add_pill = str(app.query_one("#plan-pill-add", Label).render())
        del_pill = str(app.query_one("#plan-pill-del", Label).render())
        assert "+1 Additions" in add_pill
        assert "-1 Deletions" in del_pill

        # Dry run did not touch files yet
        assert not (dst / "new_note.md").exists()
        assert (dst / "stale.txt").exists()

        # Click 'Approve & Sync' -> switches to Tab 3 (Monitor) and executes transfer
        approve_btn = app.query_one("#btn-approve-sync", Button)
        approve_btn.press()
        await pilot.pause(0.5)
        assert app.active_tab == "monitor"

        # Destination is now synchronized
        assert (dst / "new_note.md").read_text(encoding="utf-8") == "# Test Note\n"
        assert not (dst / "stale.txt").exists()

        # Switch to Tab 4 (History) -> verify audit trail recorded the run
        await pilot.press("4")
        await pilot.pause()
        hist_table = app.query_one("#history-table", DataTable)
        assert hist_table.row_count == 1

        # Switch to Tab 5 (Connections) -> trigger 2s Refresh Status
        await pilot.press("5")
        await pilot.pause()
        assert app.active_tab == "connections"
        refresh_btn = app.query_one("#btn-refresh-connections", Button)
        refresh_btn.press()
        await pilot.pause(0.3)
        conn_table = app.query_one("#connections-table", DataTable)
        assert conn_table.row_count >= 1


@pytest.mark.asyncio
async def test_profile_folder_organization_and_tree(tmp_path: Path) -> None:
    cfg_dir = tmp_path / "cfg"
    app = RsyncTuiApp(config_dir=cfg_dir)

    async with app.run_test(size=(110, 32)) as pilot:
        from rsynctui.ui.views.profiles import ProfilesView
        from textual.widgets import Tree

        profiles_view = app.query_one("#profiles", ProfilesView)
        tree = profiles_view.query_one("#profiles-tree", Tree)
        # Verify folder branches exist
        branches = list(tree.root.children)
        assert len(branches) >= 3

        # Folder labels include folder names
        branch_labels = [str(b.label) for b in branches]
        assert any("Backups" in lbl for lbl in branch_labels)
        assert any("Media" in lbl for lbl in branch_labels)
        assert any("Servers" in lbl for lbl in branch_labels)

        # Highlight a folder branch
        backups_branch = next(b for b in branches if "Backups" in str(b.label))
        tree.select_node(backups_branch)
        await pilot.pause()

        # Summary shows folder view
        title_text = str(app.query_one("#sum-title", Label).render())
        assert "Folder: Backups" in title_text

        # Highlight a leaf profile inside Backups
        leaf = backups_branch.children[0]
        tree.select_node(leaf)
        await pilot.pause()

        # Summary shows profile view with folder
        title_text = str(app.query_one("#sum-title", Label).render())
        folder_text = str(app.query_one("#sum-folder", Label).render())
        assert "Notes Backup" in title_text
        assert "Backups" in folder_text
