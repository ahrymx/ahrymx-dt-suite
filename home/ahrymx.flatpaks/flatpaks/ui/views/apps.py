"""Apps: pick an installed app, then grant or revoke what it asks for.

The list of apps is on the left, and the form for the chosen app is on the right. The
form edits the **user override**, which applies to a system-installed app too
(flatpak loads user overrides for every deploy), so every app is editable here
without root. A system app's system overrides are layers beneath the form,
shown in each row's hint but never written.

Choosing an app is Enter or a click on its name, not a cursor move: drawing
the form reads the app's metadata, and arrowing down the list should not do
that once per row. The choice is the app's `selected_app`, so the Overview's
jump lands here. The form's open tab is the page's, not the app's: moving to
the next app keeps you on the tab you were reading.

Save writes the override file, then the portal answers that changed, each its
own `flatpak permission-set`; the two stores are separate, and a failure in
one does not undo the other, so the notice names each.
"""

from __future__ import annotations

from textual.app import ComposeResult
from textual.binding import Binding
from textual.containers import Horizontal, Vertical, VerticalScroll
from textual.widgets import Button, Input, Label, OptionList, Static

from flatpaks.core.context import parse_context
from flatpaks.core.models import USER, InstalledApp
from flatpaks.services.flatpak import FlatpakService
from flatpaks.services.overrides import OverrideStore
from flatpaks.ui.dialogs.confirm import ConfirmDialog
from flatpaks.ui.format import NO_FLATPAK, or_dash
from flatpaks.ui.views.base import FlatpaksView
from flatpaks.ui.widgets.app_list import LIST_WIDTH, AppList
from flatpaks.ui.widgets.keybind_button import KeybindButton
from flatpaks.ui.widgets.permission_form import PermissionForm
from flatpaks.ui.widgets.status_card import StatusCard


def save_label(changes: int) -> str:
    if changes == 0:
        return "Save"
    return f"Save ({changes} change{'' if changes == 1 else 's'})"


class AppsView(FlatpaksView):
    view_title = "Apps"

    BINDINGS = [
        Binding("escape", "clear_filter", "Clear filter", show=False),
    ]

    def __init__(self, flatpak: FlatpakService, overrides: OverrideStore, id: str | None = None) -> None:
        super().__init__(id=id)
        self.flatpak = flatpak
        self.overrides = overrides
        self._chosen: InstalledApp | None = None
        self._tab = ""
        #: The list's filter, kept across a rebuild (choosing an app is one).
        self._filter = ""

    # -- drawing -------------------------------------------------------------

    def build(self) -> ComposeResult:
        state = self.flatpak.get_state()
        if not state.available:
            with StatusCard("Flatpak", id="card-no-flatpak"):
                yield Label(NO_FLATPAK, classes="field-warning")
            return
        apps, reason = self.flatpak.apps()
        if reason:
            with StatusCard("Flatpak", id="card-apps-error"):
                yield Label(f"flatpak list failed: {reason}", classes="field-error")
        chosen = self.flatpak.find(self.app.selected_app) or (apps[0] if apps else None)
        self._chosen = chosen
        edited = {a.app_id for a in apps if self.overrides.path(a.app_id).exists()}
        with Horizontal(id="apps-columns"):
            with Vertical(id="apps-list-column"):
                box = Input(value=self._filter, placeholder="filter apps (/)", id="input-app-filter")
                box.styles.width = LIST_WIDTH
                yield box
                yield AppList(apps, edited, id="list-apps")
            with VerticalScroll(id="apps-form-column"):
                if chosen is None:
                    with StatusCard("No apps", id="card-no-apps"):
                        yield Label(
                            "No applications are installed. Runtimes are not listed: "
                            "they have no permissions of their own.",
                            classes="field-hint",
                        )
                else:
                    yield from self._detail(chosen)

    def _detail(self, app: InstalledApp) -> ComposeResult:
        text, reason = self.flatpak.metadata(app)
        layers = self.overrides.layers(app, parse_context(text or ""))
        override_path = self.overrides.path(app.app_id)
        override_text, read_reason = self.overrides.text(app.app_id)
        with StatusCard(app.label, id="card-app"):
            yield Label(
                f"{app.app_id} · {or_dash(app.version)} · {app.branch} · "
                f"{app.installation} installation · from {or_dash(app.origin)}",
                id="app-summary",
                classes="field-hint",
            )
            if reason:
                yield Label(
                    f"Its metadata could not be read ({reason}), so the defaults below "
                    "show only the overrides.",
                    classes="field-warning",
                )
            if app.installation != USER:
                yield Label(
                    "A system app: its system overrides show in each row's hint and are not "
                    "written here. Your user override applies on top of them.",
                    classes="field-hint",
                )
            if read_reason:
                yield Label(f"The override could not be read: {read_reason}", classes="field-error")
            with Horizontal(classes="actions-row"):
                yield KeybindButton(save_label(0), key="1", variant="primary", id="btn-app-save", disabled=True)
                yield KeybindButton("Discard changes", key="2", id="btn-app-discard", disabled=True)
                yield KeybindButton(
                    "Reset app", key="3", variant="error", id="btn-app-reset",
                    disabled=not override_path.exists(),
                )
        with StatusCard("Override file", collapsed=True, id="card-app-file"):
            yield Label(str(override_path), classes="field-hint")
            yield Static(override_text or "No override file: the app runs with its defaults.", classes="code-block", id="app-override-text")
        portals, portal_reason = self.flatpak.portals(app)
        yield PermissionForm(
            layers[:-1],
            layers[-1].context,
            portals=None if portal_reason else portals,
            portal_reason=portal_reason,
            tab=self._tab,
            id="permission-form",
        )

    def after_build(self) -> None:
        try:
            apps_list = self.query_one("#list-apps", AppList)
        except Exception:
            return
        apps_list.filter(self._filter)
        if self._chosen is not None:
            apps_list.move_to(self._chosen.key)

    # -- the list ------------------------------------------------------------

    def on_option_list_option_selected(self, event: OptionList.OptionSelected) -> None:
        if event.option_list.id != "list-apps":
            return
        key = event.option_id
        event.stop()
        if not key or (self._chosen is not None and key == self._chosen.key):
            return
        changes = self._form_changes()
        if changes:
            self.app.push_screen(
                ConfirmDialog(
                    f"Discard {changes} unsaved change{'' if changes == 1 else 's'} to "
                    f"{self._chosen.label if self._chosen else 'this app'}?",
                    "They have not been written to the override file.",
                    confirm_label="Discard",
                    destructive=True,
                ),
                lambda yes: self._choose(key) if yes else self._restore_cursor(),
            )
            return
        self._choose(key)

    # -- the filter ----------------------------------------------------------

    def on_input_changed(self, event: Input.Changed) -> None:
        if event.input.id != "input-app-filter":
            return
        event.stop()
        self._filter = event.value
        self.query_one("#list-apps", AppList).filter(event.value)

    def on_input_submitted(self, event: Input.Submitted) -> None:
        if event.input.id == "input-app-filter":
            event.stop()
            self.query_one("#list-apps", AppList).focus()

    def action_focus_filter(self) -> None:
        try:
            self.query_one("#input-app-filter", Input).focus()
        except Exception:
            pass

    def action_clear_filter(self) -> None:
        try:
            box = self.query_one("#input-app-filter", Input)
        except Exception:
            return
        box.value = ""
        self.query_one("#list-apps", AppList).focus()

    def _choose(self, key: str) -> None:
        self.app.select_app(key)
        self.rebuild()

    def _restore_cursor(self) -> None:
        if self._chosen is not None:
            self.query_one("#list-apps", AppList).move_to(self._chosen.key)

    def app_changed(self, key: str | None) -> None:
        """The app's `selected_app` moved -- from the Overview, usually.

        With unsaved edits, ask first; keeping them puts `selected_app` back,
        so the page and the setting agree on which app is open.
        """
        if self._chosen is None or self._chosen.key == key:
            return
        changes = self.unsaved()
        if not changes:
            self.rebuild()
            return
        chosen = self._chosen
        self.app.push_screen(
            ConfirmDialog(
                f"Discard {changes} unsaved change{'' if changes == 1 else 's'} to {chosen.label}?",
                "They have not been written to the override file.",
                confirm_label="Discard",
                destructive=True,
            ),
            lambda yes: self._discard_and_rebuild() if yes else self.app.select_app(chosen.key),
        )

    def _discard_and_rebuild(self) -> None:
        form = self._form()
        if form is not None:
            form.draft = form.saved.copy()
            if form.saved_portals is not None:
                form.draft_portals = form.saved_portals.copy()
        self.rebuild()

    def unsaved(self) -> int:
        return self._form_changes()

    # -- the form ------------------------------------------------------------

    def _form(self) -> PermissionForm | None:
        try:
            return self.query_one("#permission-form", PermissionForm)
        except Exception:
            return None

    def on_permission_form_tab_changed(self, event: PermissionForm.TabChanged) -> None:
        self._tab = event.tab

    def _form_changes(self) -> int:
        form = self._form()
        return form.changes if form is not None else 0

    def on_permission_form_changed(self, event: PermissionForm.Changed) -> None:
        save = self.query_one("#btn-app-save", Button)
        save.label = save_label(event.changes)
        save.disabled = event.changes == 0
        self.query_one("#btn-app-discard", Button).disabled = event.changes == 0

    async def on_button_pressed(self, event: Button.Pressed) -> None:
        button_id = event.button.id
        if button_id == "btn-app-save":
            event.stop()
            self._save()
        elif button_id == "btn-app-discard":
            event.stop()
            form = self._form()
            if form is not None:
                await form.discard()
        elif button_id == "btn-app-reset":
            event.stop()
            self._confirm_reset()

    def _save(self) -> None:
        form = self._form()
        if form is None or self._chosen is None:
            return
        outcome = self.overrides.save(self._chosen.app_id, form.draft)
        portals = form.portal_changes
        failures = self.flatpak.set_portals(self._chosen.app_id, portals) if portals else []
        if not outcome.ok:
            self.notify(f"{outcome.message}: {outcome.detail}", severity="error")
        elif not portals or outcome.message != "nothing to save":
            self.notify(outcome.message)
        if portals and not failures:
            self.notify(f"{len(portals)} portal answer{'' if len(portals) == 1 else 's'} saved")
        for failure in failures:
            self.notify(f"Portal not saved: {failure}", severity="error")
        if outcome.ok:
            # Re-read both stores, so a portal that failed shows what is really stored.
            self.rebuild()

    def _confirm_reset(self) -> None:
        if self._chosen is None:
            return
        app = self._chosen
        self.app.push_screen(
            ConfirmDialog(
                f"Remove your override for {app.label}?",
                f"{self.overrides.path(app.app_id)} is copied to {self.overrides.backup_dir} "
                "first. The app goes back to its defaults and the global overrides.",
                confirm_label="Remove override",
                destructive=True,
            ),
            lambda yes: self._reset(app) if yes else None,
        )

    def _reset(self, app: InstalledApp) -> None:
        outcome = self.overrides.reset(app.app_id)
        self.notify(
            outcome.message if outcome.ok else f"{outcome.message}: {outcome.detail}",
            severity="information" if outcome.ok else "error",
        )
        self.rebuild()
