"""Reusable card container widget with border, collapsible section, and title styling."""

from __future__ import annotations

from textual.widget import Widget
from textual.widgets import Collapsible, Label


class StatusCard(Collapsible):
    """Card container with integrated border title and elevated collapsible styling."""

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
            title=f"◈ {clean_title}",
            collapsed=collapsed,
            id=id,
            classes=classes,
        )
        self.title_label = Label(clean_title, classes="card-title")

    def toggle_collapsed(self) -> None:
        """Toggle collapsed state."""
        self.collapsed = not self.collapsed
