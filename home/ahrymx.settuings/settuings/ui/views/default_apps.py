"""Default Applications and XDG User Directories configuration view."""

from __future__ import annotations

from textual.app import ComposeResult
from textual.containers import Horizontal
from textual.widgets import Button, Input, Label, Select, Static

from settuings.services.xdg_mime import (
    MimeManager,
    PortalManager,
    UserDirsManager,
)
from settuings.ui.views.base import SettuingsView
from settuings.ui.widgets.status_card import StatusCard


class DefaultAppsView(SettuingsView):
    """View for configuring default applications, XDG user dirs, and desktop portals."""

    view_title = "Default Applications"
    view_subtitle = "Default handlers, user directories, and Wayland desktop portals"

    def __init__(
        self,
        mime_manager: MimeManager | None = None,
        user_dirs_manager: UserDirsManager | None = None,
        portal_manager: PortalManager | None = None,
        id: str | None = None,
    ) -> None:
        super().__init__(id=id)
        self.mime_mgr = mime_manager or MimeManager()
        self.dirs_mgr = user_dirs_manager or UserDirsManager()
        self.portal_mgr = portal_manager or PortalManager()
        self._loaded_defaults: dict[str, str] = {}

    def build(self) -> ComposeResult:
        with StatusCard("Default Applications"):
            yield Label(
                "Assign standard default applications for common tasks via xdg-mime.",
                classes="field-hint",
            )
            for role in self.mime_mgr.roles():
                label_text = self.mime_mgr.role_label(role)
                with Horizontal(classes="field-row"):
                    yield Label(f"{label_text}:", classes="field-label")
                    yield Select([], id=f"sel-role-{role}", classes="field-control", allow_blank=True)

        with StatusCard("XDG User Directories"):
            yield Label(
                "Standard folder paths in ~/.config/user-dirs.dirs for user data.",
                classes="field-hint",
            )
            dir_fields = [
                ("XDG_DESKTOP_DIR", "Desktop:"),
                ("XDG_DOCUMENTS_DIR", "Documents:"),
                ("XDG_DOWNLOAD_DIR", "Downloads:"),
                ("XDG_MUSIC_DIR", "Music:"),
                ("XDG_PICTURES_DIR", "Pictures:"),
                ("XDG_VIDEOS_DIR", "Videos:"),
            ]
            for key, label_str in dir_fields:
                with Horizontal(classes="field-row"):
                    yield Label(label_str, classes="field-label")
                    yield Input(id=f"input-dir-{key}", classes="field-control")

            with Horizontal(classes="actions-row"):
                yield Button("Save Directories", variant="primary", id="btn-save-user-dirs")

        with StatusCard("Desktop Portals Integration"):
            yield Label(
                "Portals allow sandboxed Flatpaks and Wayland applications to take screenshots, "
                "share screens, and open file choosers.",
                classes="field-hint",
            )
            yield Static(id="portal-status-box", classes="info-panel")
            with Horizontal(classes="actions-row"):
                yield Button("Fix / Repair Portals", variant="warning", id="btn-fix-portals")
                yield Button("Refresh Status", id="btn-refresh-portals")

    def after_build(self) -> None:
        self._refresh_default_apps()
        self._refresh_user_dirs()
        self._refresh_portals_status()

    def _refresh_default_apps(self) -> None:
        for role in self.mime_mgr.roles():
            current_default = self.mime_mgr.get_default(role)
            candidates = self.mime_mgr.list_apps_for(role)

            options: list[tuple[str, str]] = []
            seen_desktop: set[str] = set()

            for app in candidates:
                options.append((f"{app.name} ({app.desktop_file})", app.desktop_file))
                seen_desktop.add(app.desktop_file)

            if current_default and current_default not in seen_desktop:
                options.insert(0, (f"{current_default} (current)", current_default))

            if not options:
                options.append(("(None detected)", ""))

            try:
                sel = self.query_one(f"#sel-role-{role}", Select)
                self._loaded_defaults[role] = current_default or ""
                sel.set_options(options)
                if current_default:
                    sel.value = current_default
            except Exception:
                pass

    def _refresh_user_dirs(self) -> None:
        dirs = self.dirs_mgr.read()
        for key in ["XDG_DESKTOP_DIR", "XDG_DOCUMENTS_DIR", "XDG_DOWNLOAD_DIR", "XDG_MUSIC_DIR", "XDG_PICTURES_DIR", "XDG_VIDEOS_DIR"]:
            val = dirs.get(key, "")
            try:
                self.query_one(f"#input-dir-{key}", Input).value = val
            except Exception:
                pass

    def _refresh_portals_status(self) -> None:
        status = self.portal_mgr.check_prerequisites()
        lines = [
            f"• gsettings binary: {'[bold green]Available[/bold green]' if status.get('gsettings_binary') else '[bold red]Missing[/bold red]'}",
            f"• xdg-desktop-portal-gtk: {'[bold green]Installed[/bold green]' if status.get('portal_gtk_installed') else '[bold red]Missing[/bold red]'}",
            f"• xdg-desktop-portal daemon: {'[bold green]Running[/bold green]' if status.get('portal_running') else '[bold yellow]Inactive[/bold yellow]'}",
            f"• sway-portals.conf: {'[bold green]Configured[/bold green]' if status.get('portals_conf') else '[bold yellow]Not found[/bold yellow]'}",
        ]
        try:
            self.query_one("#portal-status-box", Static).update("\n".join(lines))
        except Exception:
            pass

    def on_select_changed(self, event: Select.Changed) -> None:
        if not event.select.id or not event.select.id.startswith("sel-role-"):
            return
        role = event.select.id[len("sel-role-") :]
        desktop_file = str(event.value or "")
        if desktop_file == self._loaded_defaults.get(role):
            return
        self._loaded_defaults[role] = desktop_file
        if desktop_file:
            ok = self.mime_mgr.set_default(role, desktop_file)
            role_title = self.mime_mgr.role_label(role)
            if ok:
                self.app.notify(f"Set default {role_title}: {desktop_file}", severity="information")
            else:
                self.app.notify(f"Failed setting default for {role_title}", severity="warning")

    def on_button_pressed(self, event: Button.Pressed) -> None:
        btn_id = event.button.id
        if btn_id == "btn-save-user-dirs":
            updated_dirs: dict[str, str] = {}
            for key in ["XDG_DESKTOP_DIR", "XDG_DOCUMENTS_DIR", "XDG_DOWNLOAD_DIR", "XDG_MUSIC_DIR", "XDG_PICTURES_DIR", "XDG_VIDEOS_DIR"]:
                try:
                    updated_dirs[key] = self.query_one(f"#input-dir-{key}", Input).value.strip()
                except Exception:
                    pass
            self.dirs_mgr.write(updated_dirs)
            self.app.notify("Updated user directories in ~/.config/user-dirs.dirs", severity="information")
        elif btn_id == "btn-fix-portals":
            self.portal_mgr.fix_all()
            self._refresh_portals_status()
            self.app.notify("Applied portal configurations and restarted portal services.", severity="information")
        elif btn_id == "btn-refresh-portals":
            self._refresh_portals_status()
            self.app.notify("Refreshed desktop portals status.", severity="information")
