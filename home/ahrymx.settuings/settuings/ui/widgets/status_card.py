"""Reusable card container widget with border, collapsible section, and title styling."""

from __future__ import annotations

from textual.widget import Widget
from textual.widgets import Collapsible, Label


class StatusCard(Collapsible):
    """Card container with integrated border title and elevated collapsible styling."""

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
        padding: 0 1;
    }
    StatusCard .card-title {
        display: none;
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
        clean_title = title.lstrip("◈▪◆● ").strip()
        super().__init__(
            *children,
            title=clean_title,
            collapsed=collapsed,
            id=id,
            classes=classes,
        )
        self.title_label = Label(clean_title, classes="card-title")

    def toggle_collapsed(self) -> None:
        """Toggle collapsed state."""
        self.collapsed = not self.collapsed
