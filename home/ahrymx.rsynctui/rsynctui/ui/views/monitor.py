"""Tab 3: Monitor (The Live Dashboard) — real-time stats, progress bar, log & abort."""

from __future__ import annotations

from rich.text import Text
from textual.app import ComposeResult
from textual.containers import Horizontal, Vertical
from textual.message import Message
from textual.widget import Widget
from textual.widgets import Button, Label, ProgressBar, RichLog

from rsynctui.core.models import HistoryRecord, ProgressUpdate
from rsynctui.ui.widgets.stats_banner import MonitorStatsBanner


class MonitorView(Widget):
    """Execution screen watched while files are moving."""

    class AbortRequested(Message):
        """User clicked 'Abort' to halt the running rsync process cleanly."""

    def compose(self) -> ComposeResult:
        with Vertical(id="monitor-root"):
            yield MonitorStatsBanner(id="monitor-stats-banner")

            with Horizontal(id="monitor-progress-row"):
                yield Label("Overall Progress:", classes="progress-label")
                yield ProgressBar(total=100, show_eta=False, id="monitor-progress-bar")

            yield RichLog(
                id="monitor-log",
                highlight=True,
                markup=False,
                wrap=True,
                auto_scroll=True,
            )

            with Horizontal(id="monitor-action-bar"):
                yield Button(
                    "Abort Transfer",
                    id="btn-abort-sync",
                    variant="error",
                    disabled=True,
                )
                yield Button("Clear Log", id="btn-clear-log")

    def on_mount(self) -> None:
        log = self.query_one("#monitor-log", RichLog)
        log.write(Text("Ready. Start a transfer from Profiles or Plan & Diff.", style="dim"))

    def start_transfer(self, profile_name: str) -> None:
        """Reset dashboard for a new live transfer."""
        banner = self.query_one("#monitor-stats-banner", MonitorStatsBanner)
        banner.set_running(profile_name)

        pbar = self.query_one("#monitor-progress-bar", ProgressBar)
        pbar.update(total=100, progress=0)

        self.query_one("#btn-abort-sync", Button).disabled = False

        log = self.query_one("#monitor-log", RichLog)
        log.clear()
        log.write(Text(f"▶ Starting rsync transfer for profile: {profile_name}", style="bold cyan"))

    def update_progress(self, progress: ProgressUpdate) -> None:
        """Update top KPI stats and overall progress bar."""
        banner = self.query_one("#monitor-stats-banner", MonitorStatsBanner)
        banner.update_progress(progress)

        pbar = self.query_one("#monitor-progress-bar", ProgressBar)
        pbar.update(total=100, progress=progress.percentage)

    def append_log(self, line: str) -> None:
        """Append a styled line to the live scrollable log."""
        log = self.query_one("#monitor-log", RichLog)
        if line.startswith("[+ ADD]"):
            log.write(Text(line, style="green"))
        elif line.startswith("[~ MOD]"):
            log.write(Text(line, style="yellow"))
        elif line.startswith("[- DEL]"):
            log.write(Text(line, style="red"))
        elif "warning" in line.lower():
            log.write(Text(line, style="bold yellow"))
        elif "error" in line.lower() or "failed" in line.lower():
            log.write(Text(line, style="bold red"))
        elif line.startswith("$ "):
            log.write(Text(line, style="cyan dim"))
        else:
            log.write(Text(line))

    def finish_transfer(self, record: HistoryRecord) -> None:
        """Transition dashboard to finished state (completed, failed, or aborted)."""
        banner = self.query_one("#monitor-stats-banner", MonitorStatsBanner)
        banner.set_finished(record.status, record.summary)

        pbar = self.query_one("#monitor-progress-bar", ProgressBar)
        if record.status == "success":
            pbar.update(total=100, progress=100)

        self.query_one("#btn-abort-sync", Button).disabled = True

        log = self.query_one("#monitor-log", RichLog)
        if record.status == "success":
            log.write(Text(f"✓ Transfer completed: {record.summary}", style="bold green"))
        elif record.status == "aborted":
            log.write(Text(f"⚠ {record.summary}", style="bold yellow"))
        else:
            log.write(Text(f"✗ {record.summary}", style="bold red"))

    def on_button_pressed(self, event: Button.Pressed) -> None:
        btn_id = event.button.id or ""
        if btn_id == "btn-abort-sync":
            event.stop()
            self.post_message(self.AbortRequested())
        elif btn_id == "btn-clear-log":
            event.stop()
            self.query_one("#monitor-log", RichLog).clear()
