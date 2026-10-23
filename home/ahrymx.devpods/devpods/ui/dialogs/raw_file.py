"""The whole Containerfile, in an editor, as the one escape from every refusal.

Everywhere else devpods owns a region and re-renders it. This is the exception
and it is deliberately the only one: when the markers are not a single pair
there is nothing devpods can safely rewrite, and the answer has to be a text
editor rather than a repair. It is also where a `FROM` of somebody's own below
the block gets moved, and where a hand-edited block gets put back.

It is a modal for the reason the page it came from could not stay a page: the
editor is 20 rows of a file, and a card that tall under three other cards meant
the reader scrolled past the thing they came to read to reach the thing they
came to edit. A modal is also the honest shape for it -- while you are editing
the file by hand, nothing else on the page is true.

The dialog does not check the text. It returns what you leave; the caller
writes it and reads the markers again, which is the same check the file gets
when devpods writes its own block. A dialog that refused to close on a file it
disliked would be a trap in the one control that exists to get out of traps.
"""

from __future__ import annotations

from typing import ClassVar

from textual.app import ComposeResult
from textual.binding import Binding
from textual.containers import Horizontal, Vertical
from textual.screen import ModalScreen
from textual.widgets import Button, Label, TextArea


class RawFileDialog(ModalScreen[str | None]):
    """A file in a `TextArea`. Dismisses with the text, or None if cancelled."""

    BINDINGS: ClassVar[list[Binding]] = [
        Binding("escape", "cancel", "Cancel", show=False),
    ]

    def __init__(self, title: str, text: str) -> None:
        super().__init__()
        self._title = title
        self._text = text

    def compose(self) -> ComposeResult:
        with Vertical(classes="dialog dialog-wide"):
            yield Label(self._title, classes="dialog-question")
            yield Label(
                "Written back exactly as you leave it. devpods checks the "
                "markers again when you save, and says so if it still cannot "
                "find its block.",
                classes="field-hint",
            )
            yield TextArea(self._text, id="editor-raw", show_line_numbers=True)
            with Horizontal(classes="actions-row"):
                yield Button("Cancel", id="btn-raw-cancel")
                yield Button("Save file", variant="primary", id="btn-raw-save")

    def on_mount(self) -> None:
        self.query_one("#editor-raw", TextArea).focus()

    def action_cancel(self) -> None:
        # Escape is the only binding, and `TextArea` does not consume it -- the
        # keys it does consume are the printable ones, which is why the dialog
        # has no letter shortcuts. See `ui/app.py` on the binding chain.
        self.dismiss(None)

    def on_button_pressed(self, event: Button.Pressed) -> None:
        event.stop()
        if event.button.id == "btn-raw-save":
            self.dismiss(self.query_one("#editor-raw", TextArea).text)
        else:
            self.dismiss(None)
