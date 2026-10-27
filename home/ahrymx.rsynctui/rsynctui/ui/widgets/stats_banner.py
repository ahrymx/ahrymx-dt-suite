"""Compact KPI banner for the Monitor tab."""

from __future__ import annotations

from textual.app import ComposeResult
from textual.containers import Horizontal
from textual.widget import Widget
from textual.widgets import Label

from rsynctui.core.models import ProgressUpdate, format_bytes


class MonitorStatsBanner(Widget):
    """Displays active profile, state badge, current transfer speed, ETA, and volume."""

    def compose(self) -> ComposeResult:
        with Horizontal(id="monitor-kpi-row"):
            yield Label("IDLE", id="kpi-state-badge", classes="badge-idle")
            yield Label("Profile: None", id="kpi-profile")
            yield Label("Speed: —", id="kpi-speed")
            yield Label("ETA: —", id="kpi-eta")
            yield Label("Transferred: 0 B", id="kpi-transferred")

    def set_idle(self) -> None:
        self._set_badge("IDLE", "badge-idle")
        self.query_one("#kpi-profile", Label).update("Profile: None")
        self.query_one("#kpi-speed", Label).update("Speed: —")
        self.query_one("#kpi-eta", Label).update("ETA: —")
        self.query_one("#kpi-transferred", Label).update("Transferred: 0 B")

    def set_running(self, profile_name: str) -> None:
        self._set_badge("● RUNNING", "badge-running")
        self.query_one("#kpi-profile", Label).update(f"Profile: {profile_name}")
        self.query_one("#kpi-speed", Label).update("Speed: starting...")
        self.query_one("#kpi-eta", Label).update("ETA: calculating...")
        self.query_one("#kpi-transferred", Label).update("Transferred: 0 B")

    def update_progress(self, progress: ProgressUpdate) -> None:
        self.query_one("#kpi-speed", Label).update(f"Speed: {progress.speed}")
        self.query_one("#kpi-eta", Label).update(f"ETA: {progress.eta}")
        vol = format_bytes(progress.bytes_transferred)
        if progress.total_files > 0:
            checked = progress.total_files - progress.files_to_check
            self.query_one("#kpi-transferred", Label).update(
                f"Transferred: {vol} ({checked}/{progress.total_files} files)"
            )
        else:
            self.query_one("#kpi-transferred", Label).update(f"Transferred: {vol}")

    def set_finished(self, status: str, summary_text: str) -> None:
        if status == "success":
            self._set_badge("✓ COMPLETED", "badge-success")
        elif status == "aborted":
            self._set_badge("⚠ ABORTED", "badge-warning")
        else:
            self._set_badge("✗ FAILED", "badge-error")
        self.query_one("#kpi-speed", Label).update("Speed: 0 B/s")
        self.query_one("#kpi-eta", Label).update("ETA: 0:00:00")
        self.query_one("#kpi-transferred", Label).update(summary_text)

    def _set_badge(self, text: str, cls_name: str) -> None:
        badge = self.query_one("#kpi-state-badge", Label)
        badge.update(text)
        for c in ("badge-idle", "badge-running", "badge-success", "badge-warning", "badge-error"):
            badge.set_class(c == cls_name, c)
