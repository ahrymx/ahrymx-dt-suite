"""A titled, collapsible card. The unit every page is built out of.

Copied from `home/ahrymx.devpods/devpods/ui/widgets/status_card.py`,
not imported: each package in this repo installs into its own virtualenv and
stands alone. Fixes belong in both copies.
"""

from __future__ import annotations

from textual import events
from textual.widget import Widget
from textual.widgets import Button, Collapsible, Input


class StatusCard(Collapsible):
    """One bordered card with its title on the fold control."""

    can_focus = True

    DEFAULT_CSS = """
    StatusCard {
        background: $surface;
        border: none;
        border-left: thick $primary 40%;
        padding: 0;
        margin-bottom: 1;
        height: auto;
    }
    StatusCard:focus,
    StatusCard:focus-within,
    StatusCard.-selected {
        border-left: thick $primary-lighten-2;
        background: $surface-lighten-1 6%;
    }
    StatusCard > CollapsibleTitle {
        width: 100%;
        background: $surface-darken-1;
        color: $primary-lighten-2;
        text-style: bold;
        padding: 0 1;
        height: auto;
        border-bottom: solid $primary 35%;
    }
    StatusCard > CollapsibleTitle:hover {
        color: $text;
        background: $surface-lighten-1 15%;
        border-bottom: solid $primary 60%;
    }
    StatusCard:focus > CollapsibleTitle,
    StatusCard:focus-within > CollapsibleTitle,
    StatusCard.-selected > CollapsibleTitle {
        background: $surface-lighten-1 10%;
        border-bottom: solid $primary-lighten-2 50%;
    }
    StatusCard > Contents {
        padding: 1 1 0 1;
    }
    """

    def __init__(
        self,
        title: str,
        *children: Widget,
        collapsed: bool = False,
        id: str | None = None,
        classes: str | None = None,
    ) -> None:
        self.title_text = title
        super().__init__(*children, title=title, collapsed=collapsed, id=id, classes=classes)

    def on_click(self, event: events.Click) -> None:
        if not event.widget or not event.widget.can_focus or event.widget is self:
            self.focus()

    def on_key(self, event: events.Key) -> None:
        if isinstance(self.screen.focused, Input):
            return
        if event.character and event.character in "0123456789":
            for btn in self.query(Button):
                if str(getattr(btn, "key", "")) == event.character and not btn.disabled:
                    event.stop()
                    event.prevent_default()
                    self.post_message(Button.Pressed(btn))
                    return

    def toggle_collapsed(self) -> None:
        self.collapsed = not self.collapsed
