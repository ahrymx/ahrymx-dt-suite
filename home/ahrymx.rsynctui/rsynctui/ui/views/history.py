"""Tab 4: History (The Audit Trail) — instant table of past runs from text file."""

from __future__ import annotations

from rich.text import Text
from textual.app import ComposeResult
from textual.containers import Horizontal, Vertical
from textual.message import Message
from textual.widget import Widget
from textual.widgets import Button, DataTable, Label

from rsynctui.core.models import HistoryRecord, format_bytes, format_duration


class HistoryView(Widget):
    """Displays past sync runs read directly from `~/.config/ahrymx.rsynctui/history.jsonl`."""

    class RerunProfileRequested(Message):
        """User requested to re-run the profile from a history entry."""

        def __init__(self, profile_id: str) -> None:
            super().__init__()
            self.profile_id = profile_id

    class ClearHistoryRequested(Message):
        """User requested to clear the history file."""

    def __init__(
        self,
        records: list[HistoryRecord],
        *,
        id: str | None = None,
    ) -> None:
        super().__init__(id=id)
        self.records: list[HistoryRecord] = records
        self.selected_record: HistoryRecord | None = records[0] if records else None

    def compose(self) -> ComposeResult:
        with Vertical(id="history-root"):
            with Horizontal(id="history-header-row"):
                yield Label("Audit Trail (Past Sync Runs)", classes="pane-heading")
                yield Label("", id="history-count-label", classes="muted-label")

            yield DataTable(id="history-table", cursor_type="row", zebra_stripes=True)

            with Vertical(id="history-detail-box"):
                yield Label("Select a run to inspect command and summary.", id="history-detail-summary")
                yield Label("", id="history-detail-cmd", classes="sum-code")

            with Horizontal(id="history-action-bar"):
                yield Button("Re-run Profile", id="btn-history-rerun", variant="primary")
                yield Button("Clear History", id="btn-history-clear")

    def on_mount(self) -> None:
        table = self.query_one("#history-table", DataTable)
        table.add_columns("Timestamp", "Profile", "Status", "Duration", "Transferred", "Summary")
        self.refresh_records(self.records)

    def refresh_records(self, records: list[HistoryRecord]) -> None:
        """Reload rows into the history table."""
        self.records = records
        self.selected_record = records[0] if records else None

        count_lbl = self.query_one("#history-count-label", Label)
        count_lbl.update(f"{len(records)} record(s)")

        table = self.query_one("#history-table", DataTable)
        table.clear()

        if not records:
            self.query_one("#history-detail-summary", Label).update(
                "No past runs recorded yet. Completed and aborted transfers are logged here automatically."
            )
            self.query_one("#history-detail-cmd", Label).update("")
            return

        for rec in records:
            if rec.status == "success":
                status_cell = Text("✓ SUCCESS", style="bold green")
            elif rec.status == "aborted":
                status_cell = Text("⚠ ABORTED", style="bold yellow")
            else:
                status_cell = Text("✗ FAILED", style="bold red")

            dur_str = format_duration(rec.duration_seconds)
            vol_str = f"{format_bytes(rec.bytes_transferred)} ({rec.files_transferred} files)"
            table.add_row(
                rec.timestamp,
                Text(rec.profile_name, style="bold"),
                status_cell,
                dur_str,
                vol_str,
                rec.summary,
                key=rec.id,
            )

        self._update_detail(self.selected_record)

    def _update_detail(self, rec: HistoryRecord | None) -> None:
        if rec is None:
            self.query_one("#history-detail-summary", Label).update("No record selected.")
            self.query_one("#history-detail-cmd", Label).update("")
            return
        self.query_one("#history-detail-summary", Label).update(
            f"[{rec.timestamp}] {rec.profile_name} • Exit code: {rec.exit_code} • {rec.summary}"
        )
        self.query_one("#history-detail-cmd", Label).update(
            f"$ {rec.command}" if rec.command else ""
        )

    def on_data_table_row_highlighted(self, event: DataTable.RowHighlighted) -> None:
        if event.row_key and event.row_key.value:
            key = str(event.row_key.value)
            for r in self.records:
                if r.id == key:
                    self.selected_record = r
                    self._update_detail(r)
                    break

    def on_button_pressed(self, event: Button.Pressed) -> None:
        btn_id = event.button.id or ""
        if btn_id == "btn-history-rerun" and self.selected_record is not None:
            event.stop()
            self.post_message(self.RerunProfileRequested(self.selected_record.profile_id))
        elif btn_id == "btn-history-clear":
            event.stop()
            self.post_message(self.ClearHistoryRequested())
