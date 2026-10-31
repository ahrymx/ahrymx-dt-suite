"""Global Settings: flatpak's own global override, for every app at once.

This is `~/.local/share/flatpak/overrides/global`, the file `flatpak override
--user` writes when no app is named. Nothing is copied into each app's file:
flatpak reads this one for every app, apps installed tomorrow included, and an
app's own override is the layer above it, so a per-app choice still wins.

The form is the Apps page's, handed different layers: beneath it is only the
system global override (which applies to system apps), and an untouched row
is "not set" rather than "default", because there is no one app whose default
it would be. The line at the top says how many apps the file changes right
now -- the question a blanket setting raises before anything else -- and a
folded card under it names them, each a chip that opens the app on Apps.
"""

from __future__ import annotations

from textual.app import ComposeResult
from textual.containers import Horizontal
from textual.widgets import Button, Label

from flatpaks.core.context import parse_context
from flatpaks.core.effective import SYSTEM_GLOBAL, USER_GLOBAL, Layer, effective, grants
from flatpaks.core.models import InstalledApp
from flatpaks.services.flatpak import FlatpakService
from flatpaks.services.overrides import GLOBAL, OverrideStore
from flatpaks.ui.dialogs.confirm import ConfirmDialog
from flatpaks.ui.format import NO_FLATPAK
from flatpaks.ui.views.apps import save_label
from flatpaks.ui.views.base import FlatpaksView
from flatpaks.ui.widgets.keybind_button import KeybindButton
from flatpaks.ui.widgets.permission_form import PermissionForm
from flatpaks.ui.widgets.status_card import StatusCard


def affected_apps(flatpak: FlatpakService, overrides: OverrideStore) -> list[InstalledApp]:
    """The apps whose permissions in effect differ with the user global override."""
    apps, _ = flatpak.apps()
    names: list[InstalledApp] = []
    for app in apps:
        text, _ = flatpak.metadata(app)
        layers = overrides.layers(app, parse_context(text or ""))
        without = [layer for layer in layers if layer.name != USER_GLOBAL]
        if {g.id for g in grants(effective(layers))} != {g.id for g in grants(effective(without))}:
            names.append(app)
    return names


class GlobalSettingsView(FlatpaksView):
    view_title = "Global Settings"

    def __init__(self, flatpak: FlatpakService, overrides: OverrideStore, id: str | None = None) -> None:
        super().__init__(id=id)
        self.flatpak = flatpak
        self.overrides = overrides
        #: The form's open tab, kept across a rebuild.
        self._tab = ""
        #: Chip id -> the app it opens.
        self._open: dict[str, str] = {}

    def build(self) -> ComposeResult:
        path = self.overrides.path(GLOBAL)
        affected: list[InstalledApp] = []
        _, read_reason = self.overrides.text(GLOBAL)
        with StatusCard("Global override", id="card-global"):
            yield Label(
                "Applies to every app, including ones installed later. An app's own override "
                "still wins over it.",
                classes="field-hint",
            )
            yield Label(str(path), classes="field-hint", id="global-path")
            if read_reason:
                yield Label(f"The file could not be read: {read_reason}", classes="field-error")
            if self.flatpak.get_state().available:
                affected = affected_apps(self.flatpak, self.overrides)
                yield Label(
                    f"Changes {len(affected)} app{'' if len(affected) == 1 else 's'} right now."
                    if affected
                    else "Changes no app's permissions right now.",
                    id="global-affects",
                    classes="field-hint",
                )
            else:
                yield Label(NO_FLATPAK, classes="field-warning")
            with Horizontal(classes="actions-row"):
                yield KeybindButton(save_label(0), key="1", variant="primary", id="btn-global-save", disabled=True)
                yield KeybindButton("Discard changes", key="2", id="btn-global-discard", disabled=True)
                yield KeybindButton(
                    "Remove global override", key="3", variant="error", id="btn-global-reset",
                    disabled=not path.exists(),
                )
        self._open = {}
        if affected:
            with StatusCard("Apps it changes", collapsed=True, id="card-global-apps"):
                with Horizontal(classes="chip-row"):
                    for index, app in enumerate(affected):
                        self._open[f"btn-open-app-{index}"] = app.key
                        chip = Button(app.label, id=f"btn-open-app-{index}", classes="chip")
                        chip.tooltip = f"{app.app_id} -- open it on Apps"
                        yield chip
        below = [Layer(SYSTEM_GLOBAL, self.overrides.context(GLOBAL, system=True))]
        yield PermissionForm(below, self.overrides.context(GLOBAL), global_layer=True, tab=self._tab, id="permission-form")

    def on_permission_form_tab_changed(self, event: PermissionForm.TabChanged) -> None:
        self._tab = event.tab

    def unsaved(self) -> int:
        try:
            return self._form().changes
        except Exception:
            return 0

    def _form(self) -> PermissionForm:
        return self.query_one("#permission-form", PermissionForm)

    def on_permission_form_changed(self, event: PermissionForm.Changed) -> None:
        save = self.query_one("#btn-global-save", Button)
        save.label = save_label(event.changes)
        save.disabled = event.changes == 0
        self.query_one("#btn-global-discard", Button).disabled = event.changes == 0

    async def on_button_pressed(self, event: Button.Pressed) -> None:
        if (key := self._open.get(event.button.id or "")) is not None:
            event.stop()
            self.app.select_app(key)
            self.app.action_nav("apps")
        elif event.button.id == "btn-global-save":
            event.stop()
            outcome = self.overrides.save(GLOBAL, self._form().draft)
            self.notify(
                outcome.message if outcome.ok else f"{outcome.message}: {outcome.detail}",
                severity="information" if outcome.ok else "error",
            )
            if outcome.ok:
                self.rebuild()
        elif event.button.id == "btn-global-discard":
            event.stop()
            await self._form().discard()
        elif event.button.id == "btn-global-reset":
            event.stop()
            self.app.push_screen(
                ConfirmDialog(
                    "Remove the global override?",
                    f"{self.overrides.path(GLOBAL)} is copied to {self.overrides.backup_dir} first. "
                    "Every app goes back to its own settings.",
                    confirm_label="Remove override",
                    destructive=True,
                ),
                self._reset,
            )

    def _reset(self, yes: bool | None) -> None:
        if not yes:
            return
        outcome = self.overrides.reset(GLOBAL)
        self.notify(
            outcome.message if outcome.ok else f"{outcome.message}: {outcome.detail}",
            severity="information" if outcome.ok else "error",
        )
        self.rebuild()
