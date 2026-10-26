"""Navigation sidebar widget for settuings."""

from __future__ import annotations

from textual.app import ComposeResult
from textual.containers import Horizontal, Vertical
from textual.message import Message
from textual.widget import Widget
from textual.widgets import Button, Label, OptionList
from textual.widgets.option_list import Option

from settuings import __version__
from settuings.ui.navigation import (
    SECTION_LABELS,
    SECTION_ORDER,
    DomainCategory,
    domains_in_section,
    resolve_domain_and_subcat,
)

CHEVRON_COLLAPSE = "«"
CHEVRON_EXPAND = "»"
COLLAPSED_CLASS = "-collapsed"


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
    Sidebar #btn-sidebar-collapse {
        min-width: 3;
        width: 3;
        height: 1;
        padding: 0;
        border: none;
        background: transparent;
        color: $primary-lighten-2;
    }
    Sidebar #btn-sidebar-collapse:hover {
        color: $text;
        background: $surface-lighten-1 20%;
    }
    Sidebar #sidebar-app-badge {
        background: $primary 30%;
        color: $primary-lighten-2;
        text-style: bold;
        padding: 0 1;
    }
    Sidebar #sidebar-app-subtitle {
        width: 1fr;
        height: auto;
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
    /* The section headings. They are disabled options, which is what makes
       them unreachable: Textual skips a disabled option both when it picks the
       first highlight and when the arrow keys move. */
    Sidebar OptionList > .option-list--option-disabled {
        color: $primary 65%;
        text-style: bold;
        background: transparent;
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
        width: 1fr;
        height: auto;
        color: $success;
        text-style: bold;
    }
    Sidebar #sidebar-wm-desc {
        width: 1fr;
        height: auto;
        color: $text-muted;
        text-style: italic;
    }
    Sidebar #sidebar-version-label {
        width: 1fr;
        height: auto;
        color: $surface-lighten-2;
    }
    """

    class CategorySelected(Message):
        """Emitted when a sidebar category is picked."""

        def __init__(self, category_id: str) -> None:
            super().__init__()
            self.category_id = category_id

    class CollapseToggled(Message):
        """The user worked the chevron. Carries the state it is now in."""

        def __init__(self, collapsed: bool) -> None:
            super().__init__()
            self.collapsed = collapsed

    def __init__(
        self,
        current_category: str = "displays",
        has_battery: bool = True,
        wm_name: str = "Sway",
        collapsed: bool = False,
        id: str | None = None,
    ) -> None:
        super().__init__(id=id)
        self._current_category = current_category
        self._has_battery = has_battery
        self._wm_name = wm_name
        self._collapsed = collapsed
        self._active_domain: str | None = None
        # Which row of the OptionList each domain sits on. Built by compose,
        # because the section headings mean a domain's row is no longer its
        # index in DOMAINS -- and because only the rows in here are real: a
        # heading is disabled, and pointing the highlight at one is accepted
        # without complaint and then highlights nothing navigable.
        self._row_of: dict[str, int] = {}
        # How many highlight changes this widget made itself and is still
        # waiting to hear about. See _move_highlight.
        self._echoes = 0

    @staticmethod
    def _parse_wm_name(wm_name: str) -> tuple[str, str]:
        if "(" in wm_name:
            main_wm, extra = wm_name.split("(", 1)
            return main_wm.strip(), extra.rstrip(")").strip()
        return wm_name.strip(), ""

    def _brand_title(self) -> str:
        return "⚡" if self._collapsed else "⚡ SETTUINGS"

    def _chevron(self) -> str:
        return CHEVRON_EXPAND if self._collapsed else CHEVRON_COLLAPSE

    def _options(self) -> list[Option]:
        options: list[Option] = []
        self._row_of = {}
        for section in SECTION_ORDER:
            domains = domains_in_section(section)
            if not domains:
                continue
            if not self._collapsed:
                options.append(Option(SECTION_LABELS[section], disabled=True))
            for domain in domains:
                self._row_of[domain.id] = len(options)
                options.append(Option(self._label_for(domain), id=domain.id))
        return options

    def _label_for(self, domain: DomainCategory) -> str:
        if self._collapsed:
            return f"\n{domain.icon}\n"
        subcat_count = len(domain.subcategories)
        return domain.label if subcat_count < 2 else f"{domain.label}  ({subcat_count})"

    def compose(self) -> ComposeResult:
        with Vertical(id="sidebar-brand-box"):
            with Horizontal(id="brand-title-row"):
                yield Label(self._brand_title(), id="sidebar-app-title")
                yield Label(f"v{__version__}", id="sidebar-app-badge")
                yield Button(self._chevron(), id="btn-sidebar-collapse")
            yield Label("System Control Center", id="sidebar-app-subtitle")

        yield OptionList(*self._options(), id="sidebar-list")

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
        self.set_class(self._collapsed, COLLAPSED_CLASS)
        self._move_highlight(self._current_category)
        self._mounted_ready = True

    @property
    def collapsed(self) -> bool:
        return self._collapsed

    def toggle_collapsed(self) -> None:
        """Toggle drawer state and post message."""
        self.set_collapsed(not self._collapsed)
        self.post_message(self.CollapseToggled(self._collapsed))

    def set_collapsed(self, collapsed: bool) -> None:
        if collapsed == self._collapsed:
            return
        self._collapsed = collapsed
        self.set_class(collapsed, COLLAPSED_CLASS)

        try:
            self.query_one("#sidebar-app-title", Label).update(self._brand_title())
            self.query_one("#btn-sidebar-collapse", Button).label = self._chevron()
            ol = self.query_one("#sidebar-list", OptionList)
        except Exception:
            return

        with self.prevent(OptionList.OptionHighlighted):
            ol.clear_options()
            ol.add_options(self._options())
            row = self._row_of.get(self._active_domain or "")
            if row is not None:
                ol.highlighted = row

    def on_button_pressed(self, event: Button.Pressed) -> None:
        if event.button.id == "btn-sidebar-collapse":
            event.stop()
            self.toggle_collapsed()

    def select_category(self, cat_id: str) -> None:
        """Update highlighted option when category changes externally."""
        self._move_highlight(cat_id)

    def _move_highlight(self, cat_id: str) -> None:
        """Point the list at `cat_id`'s domain without reporting it back.

        Moving the highlight makes the OptionList announce a highlight, and
        announcing one is how this widget asks the app to navigate. Left
        unchecked that is a loop: the app navigates, tells the sidebar where it
        went, the sidebar announces it as a fresh choice, and the app navigates
        again -- which it did, forever, between whichever two domains were in
        flight. Each move this widget makes itself is counted, and the
        announcement it causes is swallowed.
        """
        self._current_category = cat_id
        domain_id, _ = resolve_domain_and_subcat(cat_id)
        self._active_domain = domain_id
        try:
            ol = self.query_one("#sidebar-list", OptionList)
        except Exception:
            return
        idx = self._row_of.get(domain_id)
        if idx is None:
            return
        if ol.highlighted != idx:
            self._echoes += 1
            ol.highlighted = idx

    def on_option_list_option_selected(self, event: OptionList.OptionSelected) -> None:
        if event.option.id is None:
            return
        cat_id = str(event.option.id)
        self._active_domain = cat_id
        self._current_category = cat_id
        self.post_message(self.CategorySelected(cat_id))

    def on_option_list_option_highlighted(self, event: OptionList.OptionHighlighted) -> None:
        if self._echoes > 0:
            self._echoes -= 1
            return
        if not getattr(self, "_mounted_ready", False):
            return
        if event.option.id is None:
            return
        cat_id = str(event.option.id)
        if cat_id == self._active_domain:
            return
        self._active_domain = cat_id
        self._current_category = cat_id
        self.post_message(self.CategorySelected(cat_id))
