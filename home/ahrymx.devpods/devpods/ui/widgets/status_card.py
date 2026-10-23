"""A titled, collapsible card. The unit every page is built out of."""

from __future__ import annotations

from textual.widget import Widget
from textual.widgets import Collapsible


class StatusCard(Collapsible):
    """One bordered card with its title on the fold control."""

    DEFAULT_CSS = """
    StatusCard {
        background: $surface;
        border: round $primary 35%;
        padding: 0 1 1 1;
        margin-bottom: 1;
        height: auto;
    }
    StatusCard:focus-within {
        border: round $primary;
        background: $surface-lighten-1 6%;
    }
    StatusCard > CollapsibleTitle {
        background: transparent;
        color: $primary-lighten-1;
        text-style: bold;
        padding: 0 1;
        height: 1;
    }
    StatusCard > CollapsibleTitle:hover {
        color: $primary-lighten-2;
        background: $surface-lighten-1 15%;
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

    def toggle_collapsed(self) -> None:
        self.collapsed = not self.collapsed
