"""Tab 5: Connections (The Sanity Checker) — 2s SSH handshake & NAS mount checks."""

from __future__ import annotations

from rich.text import Text
from textual.app import ComposeResult
from textual.containers import Horizontal, Vertical
from textual.message import Message
from textual.widget import Widget
from textual.widgets import Button, DataTable, Label

from rsynctui.core.models import ConnectionTarget


class ConnectionsView(Widget):
    """Diagnostic screen for remote SSH servers and local NAS mount folders."""

    class RefreshConnectionsRequested(Message):
        """User clicked 'Refresh Status' to run 2s non-intrusive probes."""

    class ConnectionCreateRequested(Message):
        """User clicked '+ Add Target'."""

    class ConnectionEditRequested(Message):
        """User clicked 'Edit Target'."""

        def __init__(self, target: ConnectionTarget) -> None:
            super().__init__()
            self.target = target

    class ConnectionDeleteRequested(Message):
        """User clicked 'Remove Target'."""

        def __init__(self, target: ConnectionTarget) -> None:
            super().__init__()
            self.target = target

    def __init__(
        self,
        connections: list[ConnectionTarget],
        *,
        id: str | None = None,
    ) -> None:
        super().__init__(id=id)
        self.connections: list[ConnectionTarget] = connections
        self.selected_id: str | None = connections[0].id if connections else None

    def compose(self) -> ComposeResult:
        with Vertical(id="connections-root"):
            with Horizontal(id="connections-header-row"):
                yield Label(
                    "Configured Targets (SSH Handshake & NAS Mount Verification)",
                    classes="pane-heading",
                )
                yield Label(
                    "Non-intrusive 2-second probe",
                    id="conn-probe-hint",
                    classes="muted-label",
                )

            yield DataTable(id="connections-table", cursor_type="row", zebra_stripes=True)

            with Horizontal(id="connections-action-bar"):
                yield Button(
                    "Refresh Status (2s Check)",
                    id="btn-refresh-connections",
                    variant="primary",
                )
                yield Button("+ Add Target", id="btn-conn-add")
                yield Button("Edit Target", id="btn-conn-edit")
                yield Button("Remove Target", id="btn-conn-delete")

    def on_mount(self) -> None:
        table = self.query_one("#connections-table", DataTable)
        table.add_columns("Status", "Target Name", "Type", "Endpoint / Mount", "Diagnostic Result", "Checked")
        self.update_connections(self.connections)

    @property
    def selected_target(self) -> ConnectionTarget | None:
        for c in self.connections:
            if c.id == self.selected_id:
                return c
        return self.connections[0] if self.connections else None

    def set_checking(self) -> None:
        """Mark all targets as checking while the 2-second probe runs."""
        for c in self.connections:
            c.status = "checking"
            c.status_detail = "Running 2s diagnostic check..."
        self.update_connections(self.connections)

    def update_connections(self, connections: list[ConnectionTarget]) -> None:
        """Refresh the diagnostic table with updated target statuses."""
        self.connections = connections
        if not any(c.id == self.selected_id for c in connections):
            self.selected_id = connections[0].id if connections else None

        table = self.query_one("#connections-table", DataTable)
        table.clear()

        for c in connections:
            st = c.status
            if st == "online":
                badge = Text("● ONLINE", style="bold green")
            elif st == "mounted":
                badge = Text("● MOUNTED", style="bold green")
            elif st == "checking":
                badge = Text("◌ CHECKING", style="bold yellow")
            elif st == "unmounted":
                badge = Text("✗ UNMOUNTED", style="bold red")
            elif st in ("offline", "error"):
                badge = Text("✗ OFFLINE", style="bold red")
            else:
                badge = Text("? UNCHECKED", style="dim")

            type_cell = Text(f"[{c.type_badge}]", style="cyan")
            table.add_row(
                badge,
                Text(c.name, style="bold"),
                type_cell,
                c.target_display,
                c.status_detail,
                c.last_checked or "—",
                key=c.id,
            )

    def on_data_table_row_highlighted(self, event: DataTable.RowHighlighted) -> None:
        if event.row_key and event.row_key.value:
            self.selected_id = str(event.row_key.value)

    def on_button_pressed(self, event: Button.Pressed) -> None:
        btn_id = event.button.id or ""
        target = self.selected_target
        if btn_id == "btn-refresh-connections":
            event.stop()
            self.post_message(self.RefreshConnectionsRequested())
        elif btn_id == "btn-conn-add":
            event.stop()
            self.post_message(self.ConnectionCreateRequested())
        elif btn_id == "btn-conn-edit" and target is not None:
            event.stop()
            self.post_message(self.ConnectionEditRequested(target))
        elif btn_id == "btn-conn-delete" and target is not None:
            event.stop()
            self.post_message(self.ConnectionDeleteRequested(target))
