"""Navigation sidebar widget for settuings."""

from __future__ import annotations

from textual.app import ComposeResult
from textual.containers import Horizontal, Vertical
from textual.message import Message
from textual.widget import Widget
from textual.widgets import Label, OptionList
from textual.widgets.option_list import Option

from settuings import __version__
from settuings.ui.navigation import (
    DOMAINS,
    resolve_domain_and_subcat,
)

CATEGORIES = [
    ("hardware", "🖥   Displays & Hardware"),
    ("desktop", "🎨  Desktop & Styling"),
    ("power_net", "⚡  Network & Power"),
    ("workflows", "🚀  Workflows & Binds"),
    ("system_ops", "⚙   System & Services"),
]


class Sidebar(Widget):
    """Sidebar category list with modern branding header and status footer."""

    DEFAULT_CSS = """
    Sidebar {
        width: 32;
        dock: left;
        background: $surface-darken-1;
        border-right: solid $primary 30%;
        padding: 0;
    }
    Sidebar #sidebar-brand-box {
        height: auto;
        padding: 1 2;
        border-bottom: solid $primary 30%;
        margin-bottom: 1;
        background: $surface-darken-2;
    }
    Sidebar #brand-title-row {
        height: 1;
        align: left middle;
    }
    Sidebar #sidebar-app-title {
        text-style: bold;
        color: $primary-lighten-1;
        margin-right: 1;
    }
    Sidebar #sidebar-app-badge {
        background: $primary 30%;
        color: $primary-lighten-2;
        text-style: bold;
        padding: 0 1;
    }
    Sidebar #sidebar-app-subtitle {
        color: $text-muted;
        text-style: italic;
        margin-top: 0;
    }
    Sidebar #sidebar-list {
        background: transparent;
        border: none;
        height: 1fr;
        padding: 0;
    }
    Sidebar #sidebar-list:focus {
        border: none;
    }
    Sidebar OptionList > .option-list--option {
        padding: 0 1 0 2;
        color: $text-muted;
        height: 2;
        content-align: left middle;
    }
    Sidebar OptionList > .option-list--option-hover {
        background: $surface-lighten-1 15%;
        color: $text;
    }
    Sidebar OptionList > .option-list--option-highlighted {
        background: $primary 20%;
        color: $primary-lighten-2;
        text-style: bold;
        border-left: thick $primary;
        padding-left: 1;
    }
    Sidebar:focus-within OptionList > .option-list--option-highlighted {
        background: $primary 25%;
        color: $text;
        text-style: bold;
        border-left: thick $primary;
        padding-left: 1;
    }
    Sidebar #sidebar-footer-box {
        dock: bottom;
        height: auto;
        padding: 1 2;
        border-top: solid $primary 30%;
        background: $surface-darken-2;
    }
    Sidebar #sidebar-wm-status {
        color: $success;
        text-style: bold;
    }
    Sidebar #sidebar-wm-desc {
        color: $text-muted;
        text-style: italic;
    }
    Sidebar #sidebar-version-label {
        color: $surface-lighten-2;
    }
    """

    class CategorySelected(Message):
        """Emitted when a sidebar category is picked."""

        def __init__(self, category_id: str) -> None:
            super().__init__()
            self.category_id = category_id

    def __init__(
        self,
        current_category: str = "displays",
        has_battery: bool = True,
        wm_name: str = "Sway",
        id: str | None = None,
    ) -> None:
        super().__init__(id=id)
        self._current_category = current_category
        self._has_battery = has_battery
        self._wm_name = wm_name

    @staticmethod
    def _parse_wm_name(wm_name: str) -> tuple[str, str]:
        if "(" in wm_name:
            main_wm, extra = wm_name.split("(", 1)
            return main_wm.strip(), extra.rstrip(")").strip()
        return wm_name.strip(), ""

    def compose(self) -> ComposeResult:
        with Vertical(id="sidebar-brand-box"):
            with Horizontal(id="brand-title-row"):
                yield Label("⚡ SETTUINGS", id="sidebar-app-title")
                yield Label(f"v{__version__}", id="sidebar-app-badge")
            yield Label("System Control Center", id="sidebar-app-subtitle")

        options: list[Option] = []
        for domain in DOMAINS:
            subcat_count = len(domain.subcategories)
            label = f"{domain.label}  ({subcat_count})"
            options.append(Option(label, id=domain.id))

        yield OptionList(*options, id="sidebar-list")

        main_wm, extra = self._parse_wm_name(self._wm_name)
        with Vertical(id="sidebar-footer-box"):
            yield Label(f"● {main_wm}", id="sidebar-wm-status")
            yield Label(extra or "Wayland Compositor", id="sidebar-wm-desc")
            yield Label(f"settuings v{__version__}", id="sidebar-version-label")

    def update_wm_name(self, wm_name: str) -> None:
        self._wm_name = wm_name
        main_wm, extra = self._parse_wm_name(wm_name)
        try:
            self.query_one("#sidebar-wm-status", Label).update(f"● {main_wm}")
            self.query_one("#sidebar-wm-desc", Label).update(extra or "Wayland Compositor")
        except Exception:
            pass

    def on_mount(self) -> None:
        self._mounted_ready = False
        try:
            ol = self.query_one("#sidebar-list", OptionList)
            domain_id, _ = resolve_domain_and_subcat(self._current_category)
            self._active_domain = domain_id
            for idx, domain in enumerate(DOMAINS):
                if domain.id == domain_id:
                    ol.highlighted = idx
                    break
        except Exception:
            pass
        self._mounted_ready = True

    def select_category(self, cat_id: str) -> None:
        """Update highlighted option when category changes externally."""
        self._current_category = cat_id
        try:
            ol = self.query_one("#sidebar-list", OptionList)
            domain_id, _ = resolve_domain_and_subcat(cat_id)
            self._active_domain = domain_id
            for idx, domain in enumerate(DOMAINS):
                if domain.id == domain_id:
                    if ol.highlighted != idx:
                        ol.highlighted = idx
                    break
        except Exception:
            pass

    def on_option_list_option_selected(self, event: OptionList.OptionSelected) -> None:
        cat_id = str(event.option.id)
        self._active_domain = cat_id
        self._current_category = cat_id
        self.post_message(self.CategorySelected(cat_id))

    def on_option_list_option_highlighted(self, event: OptionList.OptionHighlighted) -> None:
        if not getattr(self, "_mounted_ready", False):
            return
        cat_id = str(event.option.id)
        if cat_id == getattr(self, "_active_domain", None):
            return
        self._active_domain = cat_id
        self._current_category = cat_id
        self.post_message(self.CategorySelected(cat_id))
