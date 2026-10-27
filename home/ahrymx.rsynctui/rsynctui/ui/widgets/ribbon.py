"""Horizontal tab ribbon docked directly below the header (no sidebar)."""

from __future__ import annotations

from textual.app import ComposeResult
from textual.containers import Horizontal, HorizontalScroll
from textual.message import Message
from textual.widget import Widget
from textual.widgets import Button, Label

from rsynctui.ui.navigation import TAB_MAP, TABS


class TabRibbon(Widget):
    """Space-conservative 1-row tab ribbon modeled after settuings/devpods ribbons."""

    class TabSelected(Message):
        """Posted when the user clicks a tab pill in the ribbon."""

        def __init__(self, tab_id: str) -> None:
            super().__init__()
            self.tab_id = tab_id

    def __init__(
        self,
        initial_tab: str = "profiles",
        *,
        id: str | None = None,
    ) -> None:
        super().__init__(id=id)
        self.active_tab = initial_tab if initial_tab in TAB_MAP else "profiles"

    def compose(self) -> ComposeResult:
        with Horizontal(id="ribbon-row"):
            with HorizontalScroll(id="ribbon-tabs"):
                for tab in TABS:
                    btn = Button(
                        tab.pill_label,
                        id=f"tab-pill-{tab.id}",
                        classes="ribbon-pill",
                    )
                    if tab.id == self.active_tab:
                        btn.add_class("-active")
                    yield btn
            spec = TAB_MAP.get(self.active_tab)
            yield Label(spec.subtitle if spec else "", id="ribbon-subtitle")

    def set_active_tab(self, tab_id: str) -> None:
        """Highlight the active tab pill and update the subtitle."""
        if tab_id not in TAB_MAP:
            return
        self.active_tab = tab_id
        for tab in TABS:
            try:
                btn = self.query_one(f"#tab-pill-{tab.id}", Button)
                btn.set_class(tab.id == tab_id, "-active")
            except Exception:
                pass
        spec = TAB_MAP.get(tab_id)
        try:
            lbl = self.query_one("#ribbon-subtitle", Label)
            lbl.update(spec.subtitle if spec else "")
        except Exception:
            pass

    def on_button_pressed(self, event: Button.Pressed) -> None:
        btn_id = event.button.id or ""
        if btn_id.startswith("tab-pill-"):
            event.stop()
            tab_id = btn_id.removeprefix("tab-pill-")
            self.set_active_tab(tab_id)
            self.post_message(self.TabSelected(tab_id))
