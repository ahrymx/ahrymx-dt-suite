"""Add/Edit SyncProfile modal dialog."""

from __future__ import annotations

import re

from textual.app import ComposeResult
from textual.binding import Binding
from textual.containers import Horizontal, Vertical, VerticalScroll
from textual.screen import ModalScreen
from textual.widgets import Button, Checkbox, Input, Label, Select

from rsynctui.core.models import ConnectionTarget, SyncProfile


def _slugify(name: str) -> str:
    slug = re.sub(r"[^a-z0-9]+", "-", name.lower()).strip("-")
    return slug or "profile"


class ProfileEditModal(ModalScreen[SyncProfile | None]):
    """Modal dialog for creating or editing a saved sync profile."""

    BINDINGS = [
        Binding("escape", "cancel", "Cancel", show=False),
    ]

    def __init__(
        self,
        connections: list[ConnectionTarget],
        existing: SyncProfile | None = None,
        existing_folders: list[str] | None = None,
        default_folder: str = "General",
    ) -> None:
        super().__init__()
        self._connections = connections
        self._existing = existing
        self._existing_folders = existing_folders or []
        self._default_folder = default_folder

    def compose(self) -> ComposeResult:
        p = self._existing
        title = f"Edit Profile: {p.name}" if p else "New Sync Profile"
        conn_options = [(f"{c.name} [{c.type_badge}]", c.id) for c in self._connections]
        if not conn_options:
            conn_options = [("Local Filesystem [LOCAL]", "local")]
        default_conn = p.connection_id if p and any(c.id == p.connection_id for c in self._connections) else conn_options[0][1]
        init_folder = p.folder if p else self._default_folder

        with Vertical(id="profile-dialog", classes="modal-box modal-large"):
            yield Label(title, classes="modal-title")
            with VerticalScroll(classes="modal-form"):
                yield Label("Profile Name:", classes="field-label")
                yield Input(value=p.name if p else "", placeholder="e.g. Notes Backup", id="inp-prof-name")

                yield Label("Folder / Category:", classes="field-label")
                yield Input(value=init_folder, placeholder="e.g. Backups, Media, Servers", id="inp-prof-folder")
                if self._existing_folders:
                    with Horizontal(classes="folder-pills-row"):
                        yield Label("Quick pick:", classes="folder-quick-label")
                        for fldr in self._existing_folders:
                            yield Button(fldr, id=f"fldr-pill-{_slugify(fldr)}", classes="folder-pill-btn")

                yield Label("Description:", classes="field-label")
                yield Input(value=p.description if p else "", placeholder="Short summary of this job", id="inp-prof-desc")

                yield Label("Source Folder:", classes="field-label")
                yield Input(value=p.source if p else "", placeholder="e.g. ~/Notes/", id="inp-prof-src")

                yield Label("Destination Path:", classes="field-label")
                yield Input(value=p.destination if p else "", placeholder="e.g. /mnt/nas/notes/ or user@host:/backups/", id="inp-prof-dst")

                yield Label("Connection Target:", classes="field-label")
                yield Select(conn_options, value=default_conn, allow_blank=False, id="sel-prof-conn")

                yield Label("Exclusions (comma-separated):", classes="field-label")
                yield Input(
                    value=", ".join(p.exclusions) if p else ".git/, *.tmp, node_modules/",
                    placeholder=".git/, *.tmp, *.log",
                    id="inp-prof-excl",
                )

                yield Label("Bandwidth Limit (KB/s, 0 = unlimited):", classes="field-label")
                yield Input(
                    value=str(p.bandwidth_limit_kbps if p else 0),
                    placeholder="0",
                    id="inp-prof-bw",
                )

                with Horizontal(classes="checkbox-row"):
                    yield Checkbox("Archive (-a)", value=p.archive if p else True, id="chk-archive")
                    yield Checkbox("Compress (-z)", value=p.compress if p else True, id="chk-compress")
                    yield Checkbox("Delete extraneous (--delete)", value=p.delete_extraneous if p else False, id="chk-delete")
                with Horizontal(classes="checkbox-row"):
                    yield Checkbox("Update only (-u)", value=p.update_only if p else False, id="chk-update")
                    yield Checkbox("Checksum (-c)", value=p.checksum if p else False, id="chk-checksum")

            with Horizontal(classes="modal-actions"):
                yield Button("Save Profile", id="btn-prof-save", variant="primary")
                yield Button("Cancel", id="btn-prof-cancel")

    def on_button_pressed(self, event: Button.Pressed) -> None:
        btn_id = event.button.id or ""
        if btn_id == "btn-prof-cancel":
            self.dismiss(None)
            return
        if btn_id == "btn-prof-save":
            self._save()
            return
        if btn_id.startswith("fldr-pill-"):
            fldr_btn = event.button
            self.query_one("#inp-prof-folder", Input).value = str(fldr_btn.label)

    def _save(self) -> None:
        name = self.query_one("#inp-prof-name", Input).value.strip() or "Untitled Profile"
        folder = self.query_one("#inp-prof-folder", Input).value.strip() or "General"
        desc = self.query_one("#inp-prof-desc", Input).value.strip()
        src = self.query_one("#inp-prof-src", Input).value.strip() or "~/Source/"
        dst = self.query_one("#inp-prof-dst", Input).value.strip() or "~/Destination/"
        conn_val = self.query_one("#sel-prof-conn", Select).value
        conn_id = str(conn_val) if conn_val is not Select.BLANK else "local"

        excl_raw = self.query_one("#inp-prof-excl", Input).value
        exclusions = [x.strip() for x in excl_raw.split(",") if x.strip()]

        bw_raw = self.query_one("#inp-prof-bw", Input).value.strip()
        try:
            bw = max(0, int(bw_raw))
        except ValueError:
            bw = 0

        prof_id = self._existing.id if self._existing else _slugify(name)
        result = SyncProfile(
            id=prof_id,
            name=name,
            description=desc,
            folder=folder,
            source=src,
            destination=dst,
            connection_id=conn_id,
            archive=self.query_one("#chk-archive", Checkbox).value,
            compress=self.query_one("#chk-compress", Checkbox).value,
            delete_extraneous=self.query_one("#chk-delete", Checkbox).value,
            update_only=self.query_one("#chk-update", Checkbox).value,
            checksum=self.query_one("#chk-checksum", Checkbox).value,
            exclusions=exclusions,
            bandwidth_limit_kbps=bw,
            last_run_time=self._existing.last_run_time if self._existing else "",
            last_run_status=self._existing.last_run_status if self._existing else "",
            last_run_duration=self._existing.last_run_duration if self._existing else 0.0,
        )
        self.dismiss(result)

    def action_cancel(self) -> None:
        self.dismiss(None)
