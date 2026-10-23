"""The left column: one row per menu, and what devpods is looking at.

Modelled on settuings' sidebar, including the one trap that is not obvious.
Moving an `OptionList` highlight makes the list announce a highlight, and
announcing one is how this widget asks the app to navigate. Unchecked that is a
loop: the app navigates, tells the sidebar where it went, the sidebar announces
it as a fresh choice, and the app navigates again. Each move this widget makes
itself is counted in `_echoes`, and the announcement it causes is swallowed.
"""

from __future__ import annotations

from textual.app import ComposeResult
from textual.containers import Horizontal, Vertical
from textual.message import Message
from textual.widget import Widget
from textual.widgets import Label, OptionList
from textual.widgets.option_list import Option

from devpods import __version__
from devpods.ui.navigation import (
    DOMAINS,
    SECTION_LABELS,
    populated_sections,
    resolve_domain_and_subcat,
)


class Sidebar(Widget):
    """The menu rows, and the root being looked at."""

    DEFAULT_CSS = """
    Sidebar {
        width: 30;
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
    Sidebar #brand-title-row { height: 1; align: left middle; }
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
        width: 1fr;
        height: auto;
        color: $text-muted;
        text-style: italic;
    }
    Sidebar #sidebar-list {
        background: transparent;
        border: none;
        height: 1fr;
        padding: 0;
    }
    Sidebar #sidebar-list:focus { border: none; }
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
    Sidebar #sidebar-footer-box {
        height: auto;
        padding: 1 2;
        border-top: solid $primary 30%;
    }
    Sidebar #sidebar-root-label { color: $text-muted; height: auto; }
    Sidebar #sidebar-engine-label { color: $text-muted; }
    """

    class CategorySelected(Message):
        """The user picked a menu row."""

        def __init__(self, category_id: str) -> None:
            super().__init__()
            self.category_id = category_id

    def __init__(
        self,
        current_category: str = "launch",
        root_label: str = "",
        engine_label: str = "",
        id: str | None = None,
    ) -> None:
        super().__init__(id=id)
        self._current_category = current_category
        self._root_label = root_label
        self._engine_label = engine_label
        self._active_domain: str | None = None
        # Which row each domain sits on. Built by compose, because section
        # headings mean a domain's row is no longer its index in DOMAINS -- and
        # because only the rows in here are real: a heading is disabled, and
        # pointing the highlight at one is accepted without complaint and then
        # highlights nothing navigable.
        self._row_of: dict[str, int] = {}
        self._echoes = 0
        self._mounted_ready = False

    def compose(self) -> ComposeResult:
        with Vertical(id="sidebar-brand-box"):
            with Horizontal(id="brand-title-row"):
                yield Label("⚡ DEVPODS", id="sidebar-app-title")
                yield Label(f"v{__version__}", id="sidebar-app-badge")
            yield Label("Development containers", id="sidebar-app-subtitle")

        # Headings only when there is more than one populated section: a single
        # heading over the whole list says nothing.
        sections = populated_sections()
        show_headings = len(sections) > 1

        options: list[Option] = []
        self._row_of = {}
        for section in sections:
            domains = [d for d in DOMAINS if d.section == section]
            if show_headings and SECTION_LABELS.get(section):
                options.append(Option(SECTION_LABELS[section], disabled=True))
            for domain in domains:
                # The count is only worth the space when more than one page sits
                # behind the row; "(1)" beside every entry is noise.
                pages = len(domain.subcategories)
                label = f"{domain.icon}  {domain.label}"
                if pages > 1:
                    label = f"{label}  ({pages})"
                self._row_of[domain.id] = len(options)
                options.append(Option(label, id=domain.id))

        yield OptionList(*options, id="sidebar-list")

        with Vertical(id="sidebar-footer-box"):
            yield Label(self._root_label or "", id="sidebar-root-label")
            yield Label(self._engine_label or "", id="sidebar-engine-label")

    def on_mount(self) -> None:
        self._mounted_ready = False
        self._move_highlight(self._current_category)
        self._mounted_ready = True

    def update_footer(self, root_label: str, engine_label: str) -> None:
        self._root_label = root_label
        self._engine_label = engine_label
        try:
            self.query_one("#sidebar-root-label", Label).update(root_label)
            self.query_one("#sidebar-engine-label", Label).update(engine_label)
        except Exception:
            pass

    def select_category(self, cat_id: str) -> None:
        """Point the list at `cat_id` because the app went there."""
        self._move_highlight(cat_id)

    def _move_highlight(self, cat_id: str) -> None:
        self._current_category = cat_id
        domain_id, _ = resolve_domain_and_subcat(cat_id)
        self._active_domain = domain_id
        try:
            option_list = self.query_one("#sidebar-list", OptionList)
        except Exception:
            return
        index = self._row_of.get(domain_id)
        if index is None:
            return
        if option_list.highlighted != index:
            self._echoes += 1
            option_list.highlighted = index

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
        if not self._mounted_ready or event.option.id is None:
            return
        cat_id = str(event.option.id)
        if cat_id == self._active_domain:
            return
        self._active_domain = cat_id
        self._current_category = cat_id
        self.post_message(self.CategorySelected(cat_id))
