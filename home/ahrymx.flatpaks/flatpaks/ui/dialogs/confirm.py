"""Ask before doing something that cannot be undone from inside flatpaks.

Copied from `home/ahrymx.devpods/devpods/ui/dialogs/confirm.py`,
not imported: each package in this repo installs into its own virtualenv and
stands alone. Fixes belong in both copies.

Three rules this holds to, all of them learned from the repo's installers:

* **The question names the thing**, not the verb. "Remove $HOME/.ssh from
  env-a?" rather than "Are you sure?" -- a dialog that could be about anything
  is one people dismiss without reading.
* **The cost comes before the act.** Where there is a figure (bytes to be
  reclaimed, files to be removed) it is in the detail line, because that is the
  number the answer depends on.
* **Escape is "no".** The destructive answer is never the default focus and
  never what a stray keypress does.

`ModalScreen[bool]` rather than a callback: `await app.push_screen_wait(...)`
reads as the question it is, and the tests can answer it by pressing the
button the person would press.
"""

from __future__ import annotations

from typing import ClassVar

from textual.app import ComposeResult
from textual.binding import Binding
from textual.containers import Horizontal, Vertical
from textual.screen import ModalScreen
from textual.widgets import Button, Label


class ConfirmDialog(ModalScreen[bool]):
    """A yes/no question, with the thing it is about named in it."""

    BINDINGS: ClassVar[list[Binding]] = [
        Binding("escape", "dismiss_no", "Cancel", show=False),
    ]

    def __init__(
        self,
        question: str,
        detail: str = "",
        *,
        confirm_label: str = "Confirm",
        destructive: bool = False,
    ) -> None:
        super().__init__()
        self._question = question
        self._detail = detail
        self._confirm_label = confirm_label
        self._destructive = destructive

    def compose(self) -> ComposeResult:
        with Vertical(classes="dialog"):
            yield Label(self._question, classes="dialog-question")
            if self._detail:
                yield Label(self._detail, classes="field-hint")
            with Horizontal(classes="actions-row"):
                # Cancel first, and focused: the destructive answer should take
                # a deliberate movement to reach.
                yield Button("Cancel", id="btn-dialog-no")
                yield Button(
                    self._confirm_label,
                    variant="error" if self._destructive else "primary",
                    id="btn-dialog-yes",
                )

    def on_mount(self) -> None:
        self.query_one("#btn-dialog-no", Button).focus()

    def action_dismiss_no(self) -> None:
        self.dismiss(False)

    def on_button_pressed(self, event: Button.Pressed) -> None:
        event.stop()
        self.dismiss(event.button.id == "btn-dialog-yes")
