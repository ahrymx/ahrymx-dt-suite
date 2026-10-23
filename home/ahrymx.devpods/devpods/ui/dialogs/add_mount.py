"""Three answers and a window, in place of a card that was always open.

The Mounts page used to carry an "Add a mount" card between the list and the
credential mounts: three empty fields taking up a third of the page whether or
not anybody was adding anything, and sitting between two things that are about
what already exists. Here it is a window, so the page is the mounts an
environment has and this is the act of giving it another.

**The refusals are the dialog's, not the page's.** Both of them are reasons the
fields are wrong rather than reasons the write failed -- a mount with one end,
and a target podman would read as a named volume -- so they are answered where
the fields still exist and can be corrected. The page is handed a `Mount` or
nothing.

The mount is built **as written**: `$HOME/.ssh`, not `/home/you/.ssh`.
`read_spec` expands on the way back in, and writing the expanded form would
bake this machine's home directory into a file that may be shared -- see the
note on `Mount.resolved_source`.
"""

from __future__ import annotations

from typing import ClassVar

from textual.app import ComposeResult
from textual.binding import Binding
from textual.containers import Horizontal, Vertical
from textual.screen import ModalScreen
from textual.widgets import Button, Input, Label

from devpods.core.models import Mount


class AddMountDialog(ModalScreen[Mount | None]):
    """Source, target and options. Dismisses with the mount, or None."""

    BINDINGS: ClassVar[list[Binding]] = [
        Binding("escape", "cancel", "Cancel", show=False),
    ]

    def __init__(self, env_name: str) -> None:
        super().__init__()
        self._env_name = env_name

    def compose(self) -> ComposeResult:
        with Vertical(classes="dialog"):
            yield Label(
                f"Mount something into {self._env_name}", classes="dialog-question"
            )
            yield Label(
                "Stored as you write it. `~`, `$HOME` and `$CONTAINER_USERNAME` "
                "are expanded when the mount is read, so the file stays true on "
                "another machine.",
                classes="field-hint",
            )
            with Horizontal(classes="actions-row"):
                yield Label("On your machine", classes="field-label")
                yield Input(placeholder="$HOME/.ssh", id="input-mount-source")
            with Horizontal(classes="actions-row"):
                yield Label("In the container", classes="field-label")
                yield Input(placeholder="/home/dev/.ssh", id="input-mount-target")
            with Horizontal(classes="actions-row"):
                yield Label("Options", classes="field-label")
                yield Input(value="z", placeholder="z, ro", id="input-mount-options")
            # Always present, empty when there is nothing wrong: a line that
            # appears only on a refusal moves the buttons out from under the
            # pointer at the moment somebody is about to press one.
            yield Label("", id="mount-error", classes="field-error")
            with Horizontal(classes="actions-row"):
                yield Button("Cancel", id="btn-mount-cancel")
                yield Button("Add", variant="primary", id="btn-mount-add")

    def on_mount(self) -> None:
        self.query_one("#input-mount-source", Input).focus()

    def _field(self, widget_id: str) -> str:
        return self.query_one(f"#{widget_id}", Input).value.strip()

    def _refuse(self, reason: str) -> None:
        self.query_one("#mount-error", Label).update(reason)

    def action_cancel(self) -> None:
        self.dismiss(None)

    def on_input_submitted(self, event: Input.Submitted) -> None:
        self._add()

    def on_button_pressed(self, event: Button.Pressed) -> None:
        event.stop()
        if event.button.id == "btn-mount-add":
            self._add()
        else:
            self.dismiss(None)

    def _add(self) -> None:
        source = self._field("input-mount-source")
        target = self._field("input-mount-target")
        if not source or not target:
            self._refuse("A mount needs both ends: a source and a target.")
            return
        if not target.startswith("/"):
            # Caught here rather than by podman, which would accept it as a
            # named volume and mount something entirely different.
            self._refuse(
                "The target has to be an absolute path inside the container. "
                "podman reads a bare name as a named volume."
            )
            return
        self.dismiss(
            Mount(source=source, target=target, options=self._field("input-mount-options"))
        )
