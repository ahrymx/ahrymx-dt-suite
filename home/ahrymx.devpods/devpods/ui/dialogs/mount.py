"""Three answers and a window: the act of giving an environment a mount, or
of correcting one it has.

The Mounts page used to carry an "Add a mount" card between the list and the
credential mounts: three empty fields taking up a third of the page whether or
not anybody was adding anything, and sitting between two things that are about
what already exists. Here it is a window, so the page is the mounts an
environment has and this is the act of changing that list.

**One window for both acts.** Adding and editing are the same three answers,
and the only differences are the title, the label on the button and whether the
fields arrive empty. A second window would have been the same form twice, with
two chances to disagree about what a target may be.

**What it does not ask about, it does not take away.** A mount read out of
`devpods.toml` can carry a hand-written `label`, and the expansion fields
`read_spec` filled in; the dialog hands back the three answers it asked for and
the page merges them into the mount it opened, which is why editing a labelled
mount does not quietly drop its name.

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


class MountDialog(ModalScreen[Mount | None]):
    """Source, target and options. Dismisses with the mount, or None."""

    BINDINGS: ClassVar[list[Binding]] = [
        Binding("escape", "cancel", "Cancel", show=False),
    ]

    def __init__(self, env_name: str, mount: Mount | None = None) -> None:
        super().__init__()
        self._env_name = env_name
        #: The mount being corrected, or None when one is being made. Only its
        #: three written answers are read here: the page owns the rest.
        self._mount = mount

    def compose(self) -> ComposeResult:
        editing = self._mount is not None
        with Vertical(classes="dialog"):
            yield Label(
                f"Edit the mount in {self._env_name}"
                if editing
                else f"Mount something into {self._env_name}",
                classes="dialog-question",
            )
            yield Label(
                "Stored as written; ~, $HOME and $CONTAINER_USERNAME expand when it is read.",
                classes="field-hint",
            )
            with Horizontal(classes="actions-row"):
                yield Label("On your machine", classes="field-label")
                yield Input(
                    value=self._mount.source if self._mount else "",
                    placeholder="$HOME/.ssh",
                    id="input-mount-source",
                )
            with Horizontal(classes="actions-row"):
                yield Label("In the container", classes="field-label")
                yield Input(
                    value=self._mount.target if self._mount else "",
                    placeholder="/home/dev/.ssh",
                    id="input-mount-target",
                )
            with Horizontal(classes="actions-row"):
                yield Label("Options", classes="field-label")
                # `z` is the default for a new mount and the stored value for an
                # old one -- including an empty stored value, which is a mount
                # somebody deliberately gave no options.
                yield Input(
                    value=self._mount.options if self._mount else "z",
                    placeholder="z, ro",
                    id="input-mount-options",
                )
            # Always present, empty when there is nothing wrong: a line that
            # appears only on a refusal moves the buttons out from under the
            # pointer at the moment somebody is about to press one.
            yield Label("", id="mount-error", classes="field-error")
            with Horizontal(classes="actions-row"):
                yield Button("Cancel", id="btn-mount-cancel")
                yield Button(
                    "Save" if editing else "Add",
                    variant="primary",
                    id="btn-mount-save",
                )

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
        if event.button.id == "btn-mount-save":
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
