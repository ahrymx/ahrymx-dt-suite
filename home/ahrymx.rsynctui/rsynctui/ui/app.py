"""Main Textual application for rsynctui."""

from __future__ import annotations

import asyncio
import os
from pathlib import Path
from typing import ClassVar

from textual.app import App, ComposeResult
from textual.binding import Binding
from textual.containers import Vertical
from textual.widgets import ContentSwitcher, Footer, Header

from rsynctui.core.config import ConfigStore
from rsynctui.core.diagnostics import check_all_connections
from rsynctui.core.engine import RsyncRunner
from rsynctui.core.models import ConnectionTarget, ProgressUpdate, SyncProfile
from rsynctui.ui.dialogs.confirm_modal import ConfirmModal
from rsynctui.ui.dialogs.connection_modal import ConnectionEditModal
from rsynctui.ui.dialogs.folder_modal import FolderModal
from rsynctui.ui.dialogs.profile_modal import ProfileEditModal
from rsynctui.ui.navigation import TAB_MAP
from rsynctui.ui.views.connections import ConnectionsView
from rsynctui.ui.views.history import HistoryView
from rsynctui.ui.views.monitor import MonitorView
from rsynctui.ui.views.plan_diff import PlanDiffView
from rsynctui.ui.views.profiles import ProfilesView
from rsynctui.ui.widgets.ribbon import TabRibbon

CSS_PATH = Path(__file__).resolve().parent / "styles" / "rsynctui.tcss"


class RsyncTuiApp(App[None]):
    """Space-conservative Textual TUI frontend for rsync (no sidebar)."""

    TITLE = "rsynctui"
    CSS_PATH = CSS_PATH

    BINDINGS: ClassVar[list[Binding]] = [
        Binding("1", "switch_tab('profiles')", "1.Profiles", show=True),
        Binding("2", "switch_tab('plan_diff')", "2.Plan&Diff", show=True),
        Binding("3", "switch_tab('monitor')", "3.Monitor", show=True),
        Binding("4", "switch_tab('history')", "4.History", show=True),
        Binding("5", "switch_tab('connections')", "5.Connections", show=True),
        Binding("p", "plan_active", "Plan", show=True),
        Binding("r", "run_or_refresh", "Run/Refresh", show=True),
        Binding("a", "abort_sync", "Abort", show=True),
        Binding("q", "quit", "Quit", show=True),
    ]

    def __init__(
        self,
        config_dir: Path | str | None = None,
        initial_tab: str = "profiles",
        theme: str | None = None,
        runner: RsyncRunner | None = None,
    ) -> None:
        super().__init__()
        self.store = ConfigStore(config_dir)
        self.runner = runner or RsyncRunner()
        self.profiles = self.store.load_profiles()
        self.folders = self.store.load_folders()
        self.connections = self.store.load_connections()
        self.history = self.store.load_history()

        settings = self.store.load_settings()
        self.theme = (
            theme
            or os.environ.get("RSYNCTUI_THEME")
            or str(settings.get("theme", "tokyo-night"))
        )
        self._initial_tab = initial_tab if initial_tab in TAB_MAP else "profiles"
        self.sub_title = "Space-Conservative Rsync Frontend"
        self._bg_tasks: set[asyncio.Task[object]] = set()

    def compose(self) -> ComposeResult:
        with Vertical(id="app-top"):
            yield Header(show_clock=False)
            yield TabRibbon(initial_tab=self._initial_tab, id="tab-ribbon")
        with ContentSwitcher(initial=self._initial_tab, id="main-content"):
            yield ProfilesView(self.profiles, self.connections, folders=self.folders, id="profiles")
            yield PlanDiffView(id="plan_diff")
            yield MonitorView(id="monitor")
            yield HistoryView(self.history, id="history")
            yield ConnectionsView(self.connections, id="connections")
        yield Footer()

    @property
    def active_tab(self) -> str:
        switcher = self.query_one("#main-content", ContentSwitcher)
        return switcher.current or "profiles"

    def _spawn(self, coro: object) -> asyncio.Task[object]:
        task = asyncio.create_task(coro)  # type: ignore[arg-type]
        self._bg_tasks.add(task)
        task.add_done_callback(self._bg_tasks.discard)
        return task

    def _connection_for(self, profile: SyncProfile) -> ConnectionTarget | None:
        for c in self.connections:
            if c.id == profile.connection_id:
                return c
        return None

    def _profile_by_id(self, profile_id: str) -> SyncProfile | None:
        for p in self.profiles:
            if p.id == profile_id:
                return p
        return None

    # -- Actions & Navigation -------------------------------------------------

    def action_switch_tab(self, tab_id: str) -> None:
        if tab_id not in TAB_MAP:
            return
        switcher = self.query_one("#main-content", ContentSwitcher)
        switcher.current = tab_id
        ribbon = self.query_one("#tab-ribbon", TabRibbon)
        ribbon.set_active_tab(tab_id)

    def action_plan_active(self) -> None:
        profiles_view = self.query_one("#profiles", ProfilesView)
        prof = profiles_view.selected_profile
        if prof is not None:
            self._spawn(self.execute_plan(prof))

    def action_run_or_refresh(self) -> None:
        tab = self.active_tab
        if tab == "connections":
            self._spawn(self.refresh_connections())
        elif tab == "plan_diff":
            plan_view = self.query_one("#plan_diff", PlanDiffView)
            if plan_view.summary:
                prof = self._profile_by_id(plan_view.summary.profile_id)
                if prof:
                    self._spawn(self.execute_plan(prof))
        elif tab == "history":
            self.history = self.store.load_history()
            self.query_one("#history", HistoryView).refresh_records(self.history)
        else:
            profiles_view = self.query_one("#profiles", ProfilesView)
            prof = profiles_view.selected_profile
            if prof is not None:
                self._spawn(self.execute_sync(prof))

    async def action_abort_sync(self) -> None:
        if self.runner.is_running:
            await self.runner.abort()

    async def action_quit(self) -> None:
        if self.runner.is_running:
            await self.runner.abort()
        self.exit()

    # -- Workflows: Plan (Tab 2), Sync (Tab 3), Diagnostics (Tab 5) -----------

    async def execute_plan(self, profile: SyncProfile) -> None:
        """Run a fast background dry-run and take the user to Tab 2 (Plan & Diff)."""
        self.action_switch_tab("plan_diff")
        plan_view = self.query_one("#plan_diff", PlanDiffView)
        plan_view.set_loading(profile.name)

        conn = self._connection_for(profile)
        summary = await self.runner.run_dry_run(profile, connection=conn)
        plan_view.display_summary(summary)

    async def execute_sync(self, profile: SyncProfile) -> None:
        """Start live rsync execution and take the user to Tab 3 (Monitor)."""
        if self.runner.is_running:
            return

        self.action_switch_tab("monitor")
        monitor_view = self.query_one("#monitor", MonitorView)
        monitor_view.start_transfer(profile.name)

        conn = self._connection_for(profile)

        def _on_progress(prog: ProgressUpdate) -> None:
            monitor_view.update_progress(prog)

        def _on_log(line: str) -> None:
            monitor_view.append_log(line)

        record = await self.runner.run_sync(
            profile,
            connection=conn,
            on_progress=_on_progress,
            on_log=_on_log,
        )
        monitor_view.finish_transfer(record)

        # Persist to audit trail and update profile metadata
        self.store.append_history(record)
        self.history = self.store.load_history()
        self.query_one("#history", HistoryView).refresh_records(self.history)

        profile.last_run_time = record.timestamp
        profile.last_run_status = record.status
        profile.last_run_duration = record.duration_seconds
        self.store.save_profiles(self.profiles)
        self.query_one("#profiles", ProfilesView).update_data(
            self.profiles, self.connections, selected_id=profile.id
        )

    async def refresh_connections(self) -> None:
        """Run 2-second non-intrusive checks on all configured targets."""
        conn_view = self.query_one("#connections", ConnectionsView)
        conn_view.set_checking()
        await check_all_connections(self.connections, timeout=2.0)
        conn_view.update_connections(self.connections)

    # -- Message Handlers -----------------------------------------------------

    def on_tab_ribbon_tab_selected(self, event: TabRibbon.TabSelected) -> None:
        self.action_switch_tab(event.tab_id)

    def on_profiles_view_plan_requested(self, event: ProfilesView.PlanRequested) -> None:
        self._spawn(self.execute_plan(event.profile))

    def on_profiles_view_run_direct_requested(
        self, event: ProfilesView.RunDirectRequested
    ) -> None:
        self._spawn(self.execute_sync(event.profile))

    def on_profiles_view_profile_create_requested(
        self, event: ProfilesView.ProfileCreateRequested
    ) -> None:
        def _after_create(new_prof: SyncProfile | None) -> None:
            if new_prof is None:
                return
            self.profiles = [p for p in self.profiles if p.id != new_prof.id]
            self.profiles.append(new_prof)
            if new_prof.folder and new_prof.folder not in self.folders:
                self.folders.append(new_prof.folder)
            self.store.save_profiles(self.profiles, folders=self.folders)
            self.query_one("#profiles", ProfilesView).update_data(
                self.profiles, self.connections, folders=self.folders, selected_id=new_prof.id
            )

        self.push_screen(
            ProfileEditModal(
                self.connections,
                existing_folders=self.folders,
                default_folder=event.default_folder,
            ),
            _after_create,
        )

    def on_profiles_view_profile_edit_requested(
        self, event: ProfilesView.ProfileEditRequested
    ) -> None:
        def _after_edit(updated: SyncProfile | None) -> None:
            if updated is None:
                return
            for idx, p in enumerate(self.profiles):
                if p.id == event.profile.id:
                    self.profiles[idx] = updated
                    break
            if updated.folder and updated.folder not in self.folders:
                self.folders.append(updated.folder)
            self.store.save_profiles(self.profiles, folders=self.folders)
            self.query_one("#profiles", ProfilesView).update_data(
                self.profiles, self.connections, folders=self.folders, selected_id=updated.id
            )

        self.push_screen(
            ProfileEditModal(
                self.connections,
                existing=event.profile,
                existing_folders=self.folders,
            ),
            _after_edit,
        )

    def on_profiles_view_profile_delete_requested(
        self, event: ProfilesView.ProfileDeleteRequested
    ) -> None:
        def _after_confirm(confirmed: bool | None) -> None:
            if not confirmed:
                return
            self.profiles = [p for p in self.profiles if p.id != event.profile.id]
            self.store.save_profiles(self.profiles, folders=self.folders)
            self.query_one("#profiles", ProfilesView).update_data(
                self.profiles, self.connections, folders=self.folders
            )

        self.push_screen(
            ConfirmModal(
                "Delete Profile",
                f"Remove sync profile '{event.profile.name}'?",
                confirm_label="Delete",
            ),
            _after_confirm,
        )

    def on_profiles_view_folder_create_requested(
        self, _: ProfilesView.FolderCreateRequested
    ) -> None:
        def _after_create(name: str | None) -> None:
            if not name:
                return
            if name not in self.folders:
                self.folders.append(name)
                self.store.save_profiles(self.profiles, folders=self.folders)
                self.query_one("#profiles", ProfilesView).update_data(
                    self.profiles, self.connections, folders=self.folders
                )

        self.push_screen(FolderModal(title="New Folder"), _after_create)

    def on_profiles_view_folder_rename_requested(
        self, event: ProfilesView.FolderRenameRequested
    ) -> None:
        def _after_rename(new_name: str | None) -> None:
            if not new_name or new_name == event.folder_name:
                return
            old_name = event.folder_name
            self.folders = [new_name if f == old_name else f for f in self.folders]
            if new_name not in self.folders:
                self.folders.append(new_name)
            for p in self.profiles:
                if (p.folder or "General") == old_name:
                    p.folder = new_name
            self.store.save_profiles(self.profiles, folders=self.folders)
            self.query_one("#profiles", ProfilesView).update_data(
                self.profiles, self.connections, folders=self.folders
            )

        self.push_screen(
            FolderModal(title=f"Rename Folder: {event.folder_name}", initial_name=event.folder_name),
            _after_rename,
        )

    def on_profiles_view_folder_delete_requested(
        self, event: ProfilesView.FolderDeleteRequested
    ) -> None:
        def _after_confirm(confirmed: bool | None) -> None:
            if not confirmed:
                return
            target_f = event.folder_name
            self.folders = [f for f in self.folders if f != target_f]
            if not self.folders:
                self.folders = ["General"]
            for p in self.profiles:
                if (p.folder or "General") == target_f:
                    p.folder = "General"
            self.store.save_profiles(self.profiles, folders=self.folders)
            self.query_one("#profiles", ProfilesView).update_data(
                self.profiles, self.connections, folders=self.folders
            )

        self.push_screen(
            ConfirmModal(
                "Delete Folder",
                f"Remove folder '{event.folder_name}'? Member profiles will be moved to 'General'.",
                confirm_label="Remove Folder",
            ),
            _after_confirm,
        )

    def on_plan_diff_view_approve_sync_requested(
        self, event: PlanDiffView.ApproveSyncRequested
    ) -> None:
        prof = self._profile_by_id(event.profile_id)
        if prof is not None:
            self._spawn(self.execute_sync(prof))

    def on_plan_diff_view_rerun_plan_requested(
        self, event: PlanDiffView.RerunPlanRequested
    ) -> None:
        prof = self._profile_by_id(event.profile_id)
        if prof is not None:
            self._spawn(self.execute_plan(prof))

    async def on_monitor_view_abort_requested(
        self, _: MonitorView.AbortRequested
    ) -> None:
        await self.runner.abort()

    def on_history_view_rerun_profile_requested(
        self, event: HistoryView.RerunProfileRequested
    ) -> None:
        prof = self._profile_by_id(event.profile_id)
        if prof is not None:
            self._spawn(self.execute_plan(prof))

    def on_history_view_clear_history_requested(
        self, _: HistoryView.ClearHistoryRequested
    ) -> None:
        def _after_clear(confirmed: bool | None) -> None:
            if not confirmed:
                return
            self.store.clear_history()
            self.history = []
            self.query_one("#history", HistoryView).refresh_records([])

        self.push_screen(
            ConfirmModal(
                "Clear Run History",
                "Clear all past execution records from history.jsonl?",
                confirm_label="Clear All",
            ),
            _after_clear,
        )

    def on_connections_view_refresh_connections_requested(
        self, _: ConnectionsView.RefreshConnectionsRequested
    ) -> None:
        self._spawn(self.refresh_connections())

    def on_connections_view_connection_create_requested(
        self, _: ConnectionsView.ConnectionCreateRequested
    ) -> None:
        def _after_create(new_conn: ConnectionTarget | None) -> None:
            if new_conn is None:
                return
            self.connections = [c for c in self.connections if c.id != new_conn.id]
            self.connections.append(new_conn)
            self.store.save_connections(self.connections)
            self.query_one("#connections", ConnectionsView).update_connections(self.connections)
            self.query_one("#profiles", ProfilesView).update_data(
                self.profiles, self.connections
            )

        self.push_screen(ConnectionEditModal(), _after_create)

    def on_connections_view_connection_edit_requested(
        self, event: ConnectionsView.ConnectionEditRequested
    ) -> None:
        def _after_edit(updated: ConnectionTarget | None) -> None:
            if updated is None:
                return
            for idx, c in enumerate(self.connections):
                if c.id == event.target.id:
                    self.connections[idx] = updated
                    break
            self.store.save_connections(self.connections)
            self.query_one("#connections", ConnectionsView).update_connections(self.connections)
            self.query_one("#profiles", ProfilesView).update_data(
                self.profiles, self.connections
            )

        self.push_screen(ConnectionEditModal(existing=event.target), _after_edit)

    def on_connections_view_connection_delete_requested(
        self, event: ConnectionsView.ConnectionDeleteRequested
    ) -> None:
        def _after_delete(confirmed: bool | None) -> None:
            if not confirmed:
                return
            self.connections = [c for c in self.connections if c.id != event.target.id]
            self.store.save_connections(self.connections)
            self.query_one("#connections", ConnectionsView).update_connections(self.connections)
            self.query_one("#profiles", ProfilesView).update_data(
                self.profiles, self.connections
            )

        self.push_screen(
            ConfirmModal(
                "Remove Connection Target",
                f"Remove target '{event.target.name}'?",
                confirm_label="Remove",
            ),
            _after_delete,
        )
