"""Application Shortcuts (.desktop launchers) management view."""

from __future__ import annotations

from textual.app import ComposeResult
from textual.containers import Horizontal, Vertical, VerticalScroll
from textual.widgets import Button, DataTable, Input, Label, Static

from settuings.services.shortcuts import DesktopEntry, ShortcutManager
from settuings.ui.dialogs.shortcut_dialog import ShortcutDialog
from settuings.ui.widgets.status_card import StatusCard


class ShortcutsView(VerticalScroll):
    """View for managing .desktop application launchers and user overrides."""

    DEFAULT_CSS = """
    ShortcutsView {
        padding: 1 2;
        height: 1fr;
    }
    ShortcutsView .field-hint {
        color: $text-muted;
        margin-bottom: 1;
    }
    ShortcutsView #search-row {
        height: 3;
        align: left middle;
        margin-bottom: 1;
    }
    ShortcutsView #input-search-shortcuts {
        width: 1fr;
        height: 3;
    }
    ShortcutsView #table-shortcuts {
        height: 12;
        min-height: 8;
        margin-bottom: 1;
    }
    ShortcutsView #actions-row-shortcuts {
        height: 3;
        margin-top: 1;
        align: left middle;
    }
    ShortcutsView #actions-row-shortcuts Button {
        margin-right: 2;
    }
    ShortcutsView #detail-box {
        padding: 1;
        background: $surface;
        border: round $surface-lighten-1;
        margin-bottom: 1;
    }
    """

    def __init__(
        self,
        shortcuts_manager: ShortcutManager | None = None,
        id: str | None = None,
    ) -> None:
        super().__init__(id=id)
        self.mgr = shortcuts_manager or ShortcutManager()
        self._entries: list[DesktopEntry] = []
        self._filtered_entries: list[DesktopEntry] = []
        self._search_term = ""

    def compose(self) -> ComposeResult:
        with Vertical(classes="view-header"):
            yield Label("📱  Application Shortcuts", classes="view-heading")
            yield Label(
                "Create, edit, and manage .desktop application launchers and user overrides",
                classes="view-subheading",
            )

        with StatusCard("Installed Application Launchers"):
            yield Label(
                "User launchers are located in ~/.local/share/applications. "
                "System launchers can be customized by saving a user-local override.",
                classes="field-hint",
            )
            with Horizontal(id="search-row"):
                yield Input(
                    placeholder="Search applications by name, executable, or category...",
                    id="input-search-shortcuts",
                )

            yield DataTable(id="table-shortcuts", cursor_type="row")

            with Horizontal(id="actions-row-shortcuts"):
                yield Button("+ New Launcher", variant="success", id="btn-sc-add")
                yield Button("Edit / Override", variant="primary", id="btn-sc-edit")
                yield Button("Delete Launcher", variant="error", id="btn-sc-delete")
                yield Button("Refresh", id="btn-sc-refresh")

        with StatusCard("Selected Launcher Details"):
            yield Static("Select an application from the table above to view details.", id="detail-box")

    def on_mount(self) -> None:
        table = self.query_one("#table-shortcuts", DataTable)
        table.add_columns("Application", "Exec Command", "Categories", "Source")
        self._refresh_list()

    def _refresh_list(self, select_filename: str | None = None) -> None:
        table = self.query_one("#table-shortcuts", DataTable)
        table.clear()
        self._entries = self.mgr.list_all()

        query = self._search_term.lower()
        if query:
            self._filtered_entries = [
                e
                for e in self._entries
                if query in e.display_name.lower()
                or query in e.exec_cmd.lower()
                or query in e.categories.lower()
            ]
        else:
            self._filtered_entries = list(self._entries)

        target_row = 0
        for idx, entry in enumerate(self._filtered_entries):
            src_tag = "[bold green]User[/bold green]" if entry.is_user_owned else "[dim]System[/dim]"
            table.add_row(entry.display_name, entry.exec_cmd, entry.categories, src_tag, key=entry.path.name)
            if select_filename and entry.path.name == select_filename:
                target_row = idx

        if self._filtered_entries:
            table.cursor_coordinate = (target_row, 0)
            self._update_details(self._filtered_entries[target_row])
        else:
            self._update_details(None)

    def _update_details(self, entry: DesktopEntry | None) -> None:
        detail_widget = self.query_one("#detail-box", Static)
        if not entry:
            detail_widget.update("No application selected.")
            return

        term_tag = "[bold green]Yes[/bold green]" if entry.terminal else "No"
        src_info = (
            "[bold green]User (~/.local/share/applications)[/bold green]"
            if entry.is_user_owned
            else "[bold cyan]System[/bold cyan]"
        )

        lines = [
            f"[bold]Name:[/bold] {entry.display_name}",
            f"[bold]Exec Command:[/bold] {entry.exec_cmd or '(none)'}",
            f"[bold]Icon:[/bold] {entry.icon or '(none)'}",
            f"[bold]Categories:[/bold] {entry.categories or '(none)'}",
            f"[bold]Run in Terminal:[/bold] {term_tag}",
            f"[bold]Comment / Hint:[/bold] {entry.comment or '(none)'}",
            f"[bold]Source:[/bold] {src_info}",
            f"[bold]File Path:[/bold] [dim]{entry.path}[/dim]",
        ]
        detail_widget.update("\n".join(lines))

    def _get_selected_entry(self) -> DesktopEntry | None:
        table = self.query_one("#table-shortcuts", DataTable)
        if not self._filtered_entries or table.row_count == 0:
            return None
        row_idx = table.cursor_coordinate.row
        if 0 <= row_idx < len(self._filtered_entries):
            return self._filtered_entries[row_idx]
        return None

    def on_input_changed(self, event: Input.Changed) -> None:
        if event.input.id == "input-search-shortcuts":
            self._search_term = event.value
            self._refresh_list()

    def on_data_table_row_selected(self, event: DataTable.RowSelected) -> None:
        if event.data_table.id == "table-shortcuts":
            self._open_edit_dialog()

    def on_data_table_row_highlighted(self, event: DataTable.RowHighlighted) -> None:
        if event.data_table.id == "table-shortcuts":
            entry = self._get_selected_entry()
            self._update_details(entry)

    def _open_edit_dialog(self) -> None:
        entry = self._get_selected_entry()
        if not entry:
            self.app.notify("Select an application from the table first.", severity="warning")
            return
        self.app.push_screen(
            ShortcutDialog(entry=entry),
            self._handle_dialog_result,
        )

    def on_button_pressed(self, event: Button.Pressed) -> None:
        btn_id = event.button.id
        if btn_id == "btn-sc-add":
            self.app.push_screen(
                ShortcutDialog(entry=None),
                self._handle_dialog_result,
            )
        elif btn_id == "btn-sc-edit":
            self._open_edit_dialog()
        elif btn_id == "btn-sc-delete":
            entry = self._get_selected_entry()
            if not entry:
                self.app.notify("Select an application to delete.", severity="warning")
                return
            if not entry.is_user_owned:
                self.app.notify(
                    "Cannot delete system-installed applications without root. You can customize it to create an override.",
                    severity="warning",
                )
                return
            if self.mgr.delete(entry.path):
                self.app.notify(f"Deleted launcher: {entry.display_name}", severity="information")
                self._refresh_list()
            else:
                self.app.notify(f"Failed to delete {entry.path.name}", severity="error")
        elif btn_id == "btn-sc-refresh":
            self._refresh_list()
            self.app.notify("Refreshed shortcuts list.", severity="information")

    def _handle_dialog_result(self, result: dict | None) -> None:
        if not result:
            return
        entry: DesktopEntry = result["entry"]
        is_edit: bool = result["is_edit"]

        if is_edit:
            written_path = self.mgr.write(entry)
            self.app.notify(f"Saved launcher: {entry.display_name}", severity="information")
        else:
            written_path = self.mgr.create(entry)
            self.app.notify(f"Created launcher: {entry.display_name}", severity="information")

        self._refresh_list(select_filename=written_path.name)
