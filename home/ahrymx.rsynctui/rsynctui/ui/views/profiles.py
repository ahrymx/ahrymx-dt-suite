"""Tab 1: Profiles (The Launchpad) — hierarchical folder tree, summary & actions."""

from __future__ import annotations

from rich.text import Text
from textual.app import ComposeResult
from textual.containers import Horizontal, Vertical, VerticalScroll
from textual.message import Message
from textual.widget import Widget
from textual.widgets import Button, Label, Tree
from textual.widgets.tree import TreeNode

from rsynctui.core.models import ConnectionTarget, SyncProfile, format_duration


class ProfilesView(Widget):
    """Home screen and control center with collapsible folders and profile summaries."""

    class PlanRequested(Message):
        """User clicked 'Plan & Diff' on the selected profile."""

        def __init__(self, profile: SyncProfile) -> None:
            super().__init__()
            self.profile = profile

    class RunDirectRequested(Message):
        """User clicked 'Run Direct' on the selected profile."""

        def __init__(self, profile: SyncProfile) -> None:
            super().__init__()
            self.profile = profile

    class ProfileCreateRequested(Message):
        """User requested to add a new profile, optionally within a folder."""

        def __init__(self, default_folder: str = "General") -> None:
            super().__init__()
            self.default_folder = default_folder

    class ProfileEditRequested(Message):
        """User requested to edit the active profile."""

        def __init__(self, profile: SyncProfile) -> None:
            super().__init__()
            self.profile = profile

    class ProfileDeleteRequested(Message):
        """User requested to delete the active profile."""

        def __init__(self, profile: SyncProfile) -> None:
            super().__init__()
            self.profile = profile

    class FolderCreateRequested(Message):
        """User requested to create a new folder."""

    class FolderRenameRequested(Message):
        """User requested to rename a folder."""

        def __init__(self, folder_name: str) -> None:
            super().__init__()
            self.folder_name = folder_name

    class FolderDeleteRequested(Message):
        """User requested to delete a folder."""

        def __init__(self, folder_name: str) -> None:
            super().__init__()
            self.folder_name = folder_name

    def __init__(
        self,
        profiles: list[SyncProfile],
        connections: list[ConnectionTarget],
        folders: list[str] | None = None,
        *,
        id: str | None = None,
    ) -> None:
        super().__init__(id=id)
        self.profiles: list[SyncProfile] = profiles
        self.connections: list[ConnectionTarget] = connections
        self.folders: list[str] = folders or ["Backups", "Media", "Servers"]
        self.selected_profile_id: str | None = profiles[0].id if profiles else None
        self.selected_folder: str | None = None

    def compose(self) -> ComposeResult:
        with Horizontal(id="profiles-split"):
            with Vertical(id="profiles-left-pane"):
                yield Label("Sync Profiles & Folders", classes="pane-heading")
                tree = Tree[str | None]("Profiles", id="profiles-tree")
                tree.show_root = False
                tree.guide_depth = 2
                yield tree

                with Horizontal(id="profiles-crud-row"):
                    yield Button("+ Job", id="btn-prof-new", classes="compact-btn")
                    yield Button("+ Folder", id="btn-fldr-new", classes="compact-btn")
                    yield Button("Edit", id="btn-prof-edit", classes="compact-btn")
                    yield Button("Delete", id="btn-prof-delete", classes="compact-btn")

            with Vertical(id="profiles-right-pane"):
                yield Label("Profile Summary", classes="pane-heading")
                with VerticalScroll(id="profile-summary-scroll"):
                    yield Label("", id="sum-title", classes="sum-profile-title")
                    yield Label("", id="sum-desc", classes="sum-profile-desc")

                    with Vertical(id="sum-grid-box", classes="sum-grid"):
                        with Horizontal(classes="sum-row"):
                            yield Label("Folder / Category:", classes="sum-key")
                            yield Label("", id="sum-folder", classes="sum-val")
                        with Horizontal(classes="sum-row"):
                            yield Label("Source Folder:", classes="sum-key")
                            yield Label("", id="sum-source", classes="sum-val")
                        with Horizontal(classes="sum-row"):
                            yield Label("Destination Path:", classes="sum-key")
                            yield Label("", id="sum-dest", classes="sum-val")
                        with Horizontal(classes="sum-row"):
                            yield Label("Connection:", classes="sum-key")
                            yield Label("", id="sum-conn", classes="sum-val")
                        with Horizontal(classes="sum-row"):
                            yield Label("Rsync Flags:", classes="sum-key")
                            yield Label("", id="sum-flags", classes="sum-val sum-code")
                        with Horizontal(classes="sum-row"):
                            yield Label("Exclusions:", classes="sum-key")
                            yield Label("", id="sum-exclusions", classes="sum-val")
                        with Horizontal(classes="sum-row"):
                            yield Label("Safety / Mode:", classes="sum-key")
                            yield Label("", id="sum-safety", classes="sum-val")
                        with Horizontal(classes="sum-row"):
                            yield Label("Last Run:", classes="sum-key")
                            yield Label("", id="sum-lastrun", classes="sum-val")

                with Horizontal(id="profiles-action-bar"):
                    yield Button(
                        "Plan & Diff (Dry-Run)",
                        id="btn-plan-diff",
                        variant="primary",
                    )
                    yield Button(
                        "Run Direct",
                        id="btn-run-direct",
                        variant="success",
                    )

    def on_mount(self) -> None:
        self._populate_tree()
        self._refresh_summary()

    @property
    def selected_profile(self) -> SyncProfile | None:
        if not self.profiles:
            return None
        if self.selected_profile_id:
            for p in self.profiles:
                if p.id == self.selected_profile_id:
                    return p
        return self.profiles[0]

    def update_data(
        self,
        profiles: list[SyncProfile],
        connections: list[ConnectionTarget],
        folders: list[str] | None = None,
        selected_id: str | None = None,
    ) -> None:
        """Refresh tree structure and active summary."""
        self.profiles = profiles
        self.connections = connections
        if folders is not None:
            self.folders = folders

        if selected_id and any(p.id == selected_id for p in profiles):
            self.selected_profile_id = selected_id
            self.selected_folder = None
        elif not any(p.id == self.selected_profile_id for p in profiles):
            self.selected_profile_id = profiles[0].id if profiles else None

        self._populate_tree()
        self._refresh_summary()

    def _all_folder_names(self) -> list[str]:
        names: list[str] = list(self.folders)
        for p in self.profiles:
            fldr = p.folder or "General"
            if fldr not in names:
                names.append(fldr)
        if not names:
            names.append("General")
        return names

    def _populate_tree(self) -> None:
        tree = self.query_one("#profiles-tree", Tree)
        tree.clear()
        conn_map = {c.id: c for c in self.connections}
        all_folders = self._all_folder_names()

        target_node: TreeNode[str | None] | None = None

        for fldr in all_folders:
            in_folder = [p for p in self.profiles if (p.folder or "General") == fldr]
            branch_label = Text.assemble(
                ("📁 ", "yellow"),
                (f"{fldr} ", "bold"),
                (f"({len(in_folder)})", "dim"),
            )
            branch = tree.root.add(branch_label, data=f"folder:{fldr}", expand=True)

            if self.selected_folder == fldr and target_node is None:
                target_node = branch

            for p in in_folder:
                conn = conn_map.get(p.connection_id)
                badge = conn.type_badge if conn else "LOCAL"
                status_char = "●"
                status_style = "dim"
                if p.last_run_status == "success":
                    status_char = "✓"
                    status_style = "bold green"
                elif p.last_run_status == "failed":
                    status_char = "✗"
                    status_style = "bold red"
                elif p.last_run_status == "aborted":
                    status_char = "⚠"
                    status_style = "bold yellow"

                leaf_label = Text.assemble(
                    (f"{status_char} ", status_style),
                    (p.name, "bold"),
                    (f"  [{badge}]", "cyan dim"),
                )
                leaf = branch.add_leaf(leaf_label, data=p.id)
                if self.selected_profile_id == p.id and target_node is None:
                    target_node = leaf

        if target_node is not None:
            tree.select_node(target_node)

    def _refresh_summary(self) -> None:
        if self.selected_folder is not None:
            self._show_folder_summary(self.selected_folder)
            return
        self._show_profile_summary()

    def _show_profile_summary(self) -> None:
        prof = self.selected_profile
        plan_btn = self.query_one("#btn-plan-diff", Button)
        run_btn = self.query_one("#btn-run-direct", Button)

        if prof is None:
            self.query_one("#sum-title", Label).update("No Profile Selected")
            self.query_one("#sum-desc", Label).update("Create a new sync profile with '+ Job' to begin.")
            for cid in (
                "#sum-folder",
                "#sum-source",
                "#sum-dest",
                "#sum-conn",
                "#sum-flags",
                "#sum-exclusions",
                "#sum-safety",
                "#sum-lastrun",
            ):
                self.query_one(cid, Label).update("—")
            plan_btn.disabled = True
            run_btn.disabled = True
            return

        plan_btn.disabled = False
        run_btn.disabled = False

        conn_map = {c.id: c for c in self.connections}
        conn = conn_map.get(prof.connection_id)
        conn_desc = (
            f"{conn.name} [{conn.type_badge}] ({conn.target_display})"
            if conn
            else f"{prof.connection_id} [LOCAL]"
        )

        safety_parts: list[str] = []
        if prof.delete_extraneous:
            safety_parts.append("⚠ Deletes extraneous destination files (--delete)")
        else:
            safety_parts.append("✓ Additive / Non-destructive (no --delete)")
        if prof.bandwidth_limit_kbps > 0:
            safety_parts.append(f"Bandwidth cap: {prof.bandwidth_limit_kbps} KB/s")

        if prof.last_run_time:
            dur = format_duration(prof.last_run_duration)
            last_str = f"{prof.last_run_time} • {prof.last_run_status.upper()} ({dur})"
        else:
            last_str = "Never executed"

        self.query_one("#sum-title", Label).update(prof.name)
        self.query_one("#sum-desc", Label).update(prof.description or "Saved rsync job")
        self.query_one("#sum-folder", Label).update(f"📁 {prof.folder or 'General'}")
        self.query_one("#sum-source", Label).update(prof.source)
        self.query_one("#sum-dest", Label).update(prof.destination)
        self.query_one("#sum-conn", Label).update(conn_desc)
        self.query_one("#sum-flags", Label).update(prof.format_flags())
        self.query_one("#sum-exclusions", Label).update(prof.format_exclusions())
        self.query_one("#sum-safety", Label).update("  •  ".join(safety_parts))
        self.query_one("#sum-lastrun", Label).update(last_str)

    def _show_folder_summary(self, folder_name: str) -> None:
        in_folder = [p for p in self.profiles if (p.folder or "General") == folder_name]
        self.query_one("#sum-title", Label).update(f"📁 Folder: {folder_name}")
        self.query_one("#sum-desc", Label).update(
            f"Organization folder containing {len(in_folder)} sync profile(s)"
        )
        self.query_one("#sum-folder", Label).update(f"📁 {folder_name}")
        self.query_one("#sum-source", Label).update(f"{len(in_folder)} job(s) in this folder")

        if in_folder:
            job_names = ", ".join(p.name for p in in_folder)
            self.query_one("#sum-dest", Label).update(f"Members: {job_names}")
        else:
            self.query_one("#sum-dest", Label).update("Empty folder (no jobs assigned)")

        self.query_one("#sum-conn", Label).update("Folder View")
        self.query_one("#sum-flags", Label).update("Select a profile inside this folder to view flags")
        self.query_one("#sum-exclusions", Label).update("—")
        self.query_one("#sum-safety", Label).update("Expand folder in left tree and select a profile to Plan or Run")
        self.query_one("#sum-lastrun", Label).update("—")

        self.query_one("#btn-plan-diff", Button).disabled = True
        self.query_one("#btn-run-direct", Button).disabled = True

    def on_tree_node_highlighted(self, event: Tree.NodeHighlighted[str | None]) -> None:
        data = event.node.data
        if data is None:
            return
        if str(data).startswith("folder:"):
            self.selected_folder = str(data).removeprefix("folder:")
            self.selected_profile_id = None
        else:
            self.selected_profile_id = str(data)
            self.selected_folder = None
        self._refresh_summary()

    def on_tree_node_selected(self, event: Tree.NodeSelected[str | None]) -> None:
        data = event.node.data
        if data is not None and str(data).startswith("folder:"):
            self.selected_folder = str(data).removeprefix("folder:")
            self.selected_profile_id = None
            self._refresh_summary()
            if event.node.allow_expand:
                event.node.toggle()
        elif data and not str(data).startswith("folder:"):
            self.selected_profile_id = str(data)
            self.selected_folder = None
            self._refresh_summary()

    def on_button_pressed(self, event: Button.Pressed) -> None:
        btn_id = event.button.id or ""
        prof = self.selected_profile

        if btn_id == "btn-plan-diff" and prof is not None and self.selected_folder is None:
            event.stop()
            self.post_message(self.PlanRequested(prof))
        elif btn_id == "btn-run-direct" and prof is not None and self.selected_folder is None:
            event.stop()
            self.post_message(self.RunDirectRequested(prof))
        elif btn_id == "btn-prof-new":
            event.stop()
            default_f = self.selected_folder or (prof.folder if prof else "General")
            self.post_message(self.ProfileCreateRequested(default_folder=default_f))
        elif btn_id == "btn-fldr-new":
            event.stop()
            self.post_message(self.FolderCreateRequested())
        elif btn_id == "btn-prof-edit":
            event.stop()
            if self.selected_folder is not None:
                self.post_message(self.FolderRenameRequested(self.selected_folder))
            elif prof is not None:
                self.post_message(self.ProfileEditRequested(prof))
        elif btn_id == "btn-prof-delete":
            event.stop()
            if self.selected_folder is not None:
                self.post_message(self.FolderDeleteRequested(self.selected_folder))
            elif prof is not None:
                self.post_message(self.ProfileDeleteRequested(prof))
