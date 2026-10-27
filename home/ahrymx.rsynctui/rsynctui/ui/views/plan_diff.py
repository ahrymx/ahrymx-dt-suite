"""Tab 2: Plan & Diff (The Safety Net) — dry-run change breakdown & approval."""

from __future__ import annotations

from rich.text import Text
from textual.app import ComposeResult
from textual.containers import Horizontal, Vertical
from textual.message import Message
from textual.widget import Widget
from textual.widgets import Button, DataTable, Label

from rsynctui.core.models import DiffSummary, format_bytes, format_duration


class PlanDiffView(Widget):
    """Displays color-coded additions (green), modifications (yellow), and deletions (red)."""

    class ApproveSyncRequested(Message):
        """User clicked 'Approve & Sync' after reviewing the dry-run plan."""

        def __init__(self, profile_id: str) -> None:
            super().__init__()
            self.profile_id = profile_id

    class RerunPlanRequested(Message):
        """User requested to re-run the dry-run simulation."""

        def __init__(self, profile_id: str) -> None:
            super().__init__()
            self.profile_id = profile_id

    def __init__(self, *, id: str | None = None) -> None:
        super().__init__(id=id)
        self.summary: DiffSummary | None = None
        self.active_filter: str = "ALL"  # "ALL" | "ADD" | "MOD" | "DEL"

    def compose(self) -> ComposeResult:
        with Vertical(id="plan-root"):
            with Horizontal(id="plan-header-row"):
                yield Label("No dry-run executed yet. Select a profile and click 'Plan & Diff'.", id="plan-status-label")
                yield Label("+0 Additions", id="plan-pill-add", classes="diff-pill pill-add")
                yield Label("~0 Modifications", id="plan-pill-mod", classes="diff-pill pill-mod")
                yield Label("-0 Deletions", id="plan-pill-del", classes="diff-pill pill-del")
                yield Label("0 B", id="plan-pill-bytes", classes="diff-pill pill-neutral")

            yield Label("", id="plan-warning-banner", classes="hidden")

            with Horizontal(id="plan-filter-bar"):
                yield Label("Filter:", classes="filter-label")
                yield Button("All (0)", id="btn-filter-all", classes="filter-btn -active")
                yield Button("Additions (0)", id="btn-filter-add", classes="filter-btn")
                yield Button("Modifications (0)", id="btn-filter-mod", classes="filter-btn")
                yield Button("Deletions (0)", id="btn-filter-del", classes="filter-btn")

            yield DataTable(id="plan-diff-table", cursor_type="row", zebra_stripes=True)

            with Horizontal(id="plan-action-bar"):
                yield Button(
                    "Approve & Sync",
                    id="btn-approve-sync",
                    variant="success",
                    disabled=True,
                )
                yield Button("Re-run Plan", id="btn-rerun-plan", disabled=True)

    def on_mount(self) -> None:
        table = self.query_one("#plan-diff-table", DataTable)
        table.add_columns("Action", "File / Path", "Change Details")

    def set_loading(self, profile_name: str) -> None:
        """Show dry-run in progress state."""
        self.query_one("#plan-status-label", Label).update(
            f"◌ Running dry-run simulation for '{profile_name}'..."
        )
        self.query_one("#btn-approve-sync", Button).disabled = True
        self.query_one("#btn-rerun-plan", Button).disabled = True
        self.query_one("#plan-diff-table", DataTable).clear()

    def display_summary(self, summary: DiffSummary) -> None:
        """Render the parsed dry-run DiffSummary into the table and badges."""
        self.summary = summary
        self.active_filter = "ALL"

        dur = format_duration(summary.duration_seconds)
        if summary.error:
            self.query_one("#plan-status-label", Label).update(
                f"Profile: {summary.profile_name} • Dry-run warning/error: {summary.error}"
            )
        else:
            self.query_one("#plan-status-label", Label).update(
                f"Profile: {summary.profile_name} • Dry-run completed in {dur}"
            )

        self.query_one("#plan-pill-add", Label).update(f"+{summary.additions} Additions")
        self.query_one("#plan-pill-mod", Label).update(f"~{summary.modifications} Modifications")
        self.query_one("#plan-pill-del", Label).update(f"-{summary.deletions} Deletions")
        self.query_one("#plan-pill-bytes", Label).update(
            f"Est. Transfer: {format_bytes(summary.total_transfer_bytes)}"
        )

        self.query_one("#btn-filter-all", Button).label = f"All ({summary.total_changes})"
        self.query_one("#btn-filter-add", Button).label = f"Additions ({summary.additions})"
        self.query_one("#btn-filter-mod", Button).label = f"Modifications ({summary.modifications})"
        self.query_one("#btn-filter-del", Button).label = f"Deletions ({summary.deletions})"

        warn_banner = self.query_one("#plan-warning-banner", Label)
        if summary.deletions > 0:
            warn_banner.update(
                f"⚠ SAFETY ALERT: {summary.deletions} file(s) will be PERMANENTLY DELETED from the destination if you proceed."
            )
            warn_banner.remove_class("hidden")
        else:
            warn_banner.update("")
            warn_banner.add_class("hidden")

        self.query_one("#btn-approve-sync", Button).disabled = False
        self.query_one("#btn-rerun-plan", Button).disabled = False

        self._update_filter_buttons()
        self._populate_table()

    def _update_filter_buttons(self) -> None:
        mapping = {
            "ALL": "#btn-filter-all",
            "ADD": "#btn-filter-add",
            "MOD": "#btn-filter-mod",
            "DEL": "#btn-filter-del",
        }
        for key, sel in mapping.items():
            self.query_one(sel, Button).set_class(self.active_filter == key, "-active")

    def _populate_table(self) -> None:
        table = self.query_one("#plan-diff-table", DataTable)
        table.clear()
        if self.summary is None:
            return

        filtered = [
            item
            for item in self.summary.items
            if self.active_filter == "ALL" or item.change_type == self.active_filter
        ]

        if not filtered:
            table.add_row(
                Text("✓ NONE", style="bold green"),
                Text("No changes matching this filter (destination is in sync)", style="dim"),
                Text("—", style="dim"),
            )
            return

        for item in filtered:
            if item.change_type == "ADD":
                badge = Text("+ ADD", style="bold green")
                path_text = Text(item.path, style="green")
            elif item.change_type == "MOD":
                badge = Text("~ MOD", style="bold yellow")
                path_text = Text(item.path, style="yellow")
            else:
                badge = Text("- DEL", style="bold red")
                path_text = Text(item.path, style="red")

            details = Text(f"{item.reason} [{item.raw_code}]", style="dim")
            table.add_row(badge, path_text, details)

    def on_button_pressed(self, event: Button.Pressed) -> None:
        btn_id = event.button.id or ""
        if btn_id == "btn-filter-all":
            self.active_filter = "ALL"
            self._update_filter_buttons()
            self._populate_table()
        elif btn_id == "btn-filter-add":
            self.active_filter = "ADD"
            self._update_filter_buttons()
            self._populate_table()
        elif btn_id == "btn-filter-mod":
            self.active_filter = "MOD"
            self._update_filter_buttons()
            self._populate_table()
        elif btn_id == "btn-filter-del":
            self.active_filter = "DEL"
            self._update_filter_buttons()
            self._populate_table()
        elif btn_id == "btn-approve-sync" and self.summary is not None:
            event.stop()
            self.post_message(self.ApproveSyncRequested(self.summary.profile_id))
        elif btn_id == "btn-rerun-plan" and self.summary is not None:
            event.stop()
            self.post_message(self.RerunPlanRequested(self.summary.profile_id))
