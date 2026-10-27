"""Add/Edit ConnectionTarget modal dialog."""

from __future__ import annotations

import re

from textual.app import ComposeResult
from textual.binding import Binding
from textual.containers import Horizontal, Vertical, VerticalScroll
from textual.screen import ModalScreen
from textual.widgets import Button, Input, Label, Select

from rsynctui.core.models import ConnectionTarget


def _slugify(name: str) -> str:
    slug = re.sub(r"[^a-z0-9]+", "-", name.lower()).strip("-")
    return slug or "target"


class ConnectionEditModal(ModalScreen[ConnectionTarget | None]):
    """Modal dialog for adding or editing an SSH server or NAS mount target."""

    BINDINGS = [
        Binding("escape", "cancel", "Cancel", show=False),
    ]

    def __init__(self, existing: ConnectionTarget | None = None) -> None:
        super().__init__()
        self._existing = existing

    def compose(self) -> ComposeResult:
        c = self._existing
        title = f"Edit Target: {c.name}" if c else "New Connection Target"
        type_options = [
            ("SSH Remote Server", "ssh"),
            ("NAS / Network Mount Folder", "nas"),
            ("Local Directory", "local"),
        ]
        default_type = c.conn_type if c else "ssh"

        with Vertical(id="conn-dialog", classes="modal-box modal-large"):
            yield Label(title, classes="modal-title")
            with VerticalScroll(classes="modal-form"):
                yield Label("Target Name:", classes="field-label")
                yield Input(value=c.name if c else "", placeholder="e.g. Home NAS or Backup VPS", id="inp-conn-name")

                yield Label("Target Type:", classes="field-label")
                yield Select(type_options, value=default_type, allow_blank=False, id="sel-conn-type")

                yield Label("SSH Host / Alias (for SSH targets):", classes="field-label")
                yield Input(value=c.host if c else "", placeholder="e.g. backup-vps or 192.168.1.50", id="inp-conn-host")

                yield Label("SSH User & Port (for SSH targets):", classes="field-label")
                with Horizontal(classes="split-inputs"):
                    yield Input(value=c.user if c else "", placeholder="User (optional)", id="inp-conn-user")
                    yield Input(value=str(c.port if c else 22), placeholder="Port (22)", id="inp-conn-port")

                yield Label("Mount / Folder Path (for NAS & Local targets):", classes="field-label")
                yield Input(value=c.mount_path if c else "", placeholder="e.g. /mnt/nas", id="inp-conn-mount")

            with Horizontal(classes="modal-actions"):
                yield Button("Save Target", id="btn-conn-save", variant="primary")
                yield Button("Cancel", id="btn-conn-cancel")

    def on_button_pressed(self, event: Button.Pressed) -> None:
        if event.button.id == "btn-conn-cancel":
            self.dismiss(None)
            return
        if event.button.id == "btn-conn-save":
            self._save()

    def _save(self) -> None:
        name = self.query_one("#inp-conn-name", Input).value.strip() or "Unnamed Target"
        t_val = self.query_one("#sel-conn-type", Select).value
        conn_type = str(t_val) if t_val is not Select.BLANK else "ssh"
        host = self.query_one("#inp-conn-host", Input).value.strip()
        user = self.query_one("#inp-conn-user", Input).value.strip()
        port_raw = self.query_one("#inp-conn-port", Input).value.strip()
        try:
            port = int(port_raw)
        except ValueError:
            port = 22
        mount_path = self.query_one("#inp-conn-mount", Input).value.strip()

        conn_id = self._existing.id if self._existing else _slugify(name)
        self.dismiss(
            ConnectionTarget(
                id=conn_id,
                name=name,
                conn_type=conn_type,
                host=host,
                port=port,
                user=user,
                mount_path=mount_path,
            )
        )

    def action_cancel(self) -> None:
        self.dismiss(None)
