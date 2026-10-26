"""Sub-category navigation ribbon for the right-hand settings window.

Two rows, and the top one only exists for some menus:

    Backend  [ Sway ] [ mock ]          <- only when the domain declares one
    [Displays] [Inputs] [Layout] [Keybindings] [Startup]       [↕ Collapse All]

A domain under PLUGINS & BACKENDS is served by a swappable implementation, so
"which one am I configuring" is part of the context for every page under it and
belongs here rather than buried in Diagnostics, where switching backends used to
live. A domain under SYSTEM has nothing to choose, and gets no row.

A single-page domain draws no pills at all, and gets its name in their place:
one tab that is always the active one is chrome. A domain with tabs gets no
name here -- see `_breadcrumb_for`, and `SubCategory.label` for why the tabs
themselves carry no icons. Both are the same scarcity: at 140 columns the five
Window Manager tabs need every one of the 85 this row can spare.
"""

from __future__ import annotations

from textual import events
from textual.app import ComposeResult
from textual.containers import Horizontal, Vertical
from textual.message import Message
from textual.widget import Widget
from textual.widgets import Button, Label

from settuings.ui.navigation import (
    DOMAIN_MAP,
    DOMAINS,
    resolve_domain_and_subcat,
)


class SubCategoryRibbon(Widget):
    """Horizontal navigation bar for sub-categories within the active domain."""

    DEFAULT_CSS = """
    SubCategoryRibbon {
        height: auto;
        dock: top;
        background: $surface-darken-2;
        border-bottom: solid $primary 35%;
        padding: 0 1;
    }
    SubCategoryRibbon #ribbon-stack {
        height: auto;
    }
    SubCategoryRibbon #ribbon-backend-row {
        display: none;
        height: 1;
        align: left middle;
    }
    SubCategoryRibbon #ribbon-backend-row.has-backends {
        display: block;
    }
    SubCategoryRibbon #ribbon-backend-label {
        width: auto;
        height: 1;
        color: $text-muted;
        text-style: italic;
        margin-right: 1;
        padding-left: 1;
    }
    /* Labels, not Buttons. A Button carries its own `height: auto` and a
       two-line border in its DEFAULT_CSS, and those beat an ancestor widget's
       DEFAULT_CSS: asking for `height: 1; border: none` here was honoured for
       neither, and the chip rendered as the middle slice of a 3-row button
       clipped into a 1-row box. The tab pills get away with Buttons because
       they ask for the height a Button already is. */
    SubCategoryRibbon Label.backend-chip {
        width: auto;
        height: 1;
        padding: 0 1;
        margin-right: 1;
        background: $surface;
        color: $text-muted;
    }
    SubCategoryRibbon Label.backend-chip:hover {
        background: $surface-lighten-1;
        color: $text;
    }
    SubCategoryRibbon Label.backend-chip.active-chip {
        background: $success 25%;
        color: $success;
        text-style: bold;
    }
    SubCategoryRibbon #ribbon-layout {
        height: 3;
        align: left middle;
    }
    SubCategoryRibbon #ribbon-breadcrumb {
        width: auto;
        height: 3;
        content-align: left middle;
        color: $primary-lighten-1;
        text-style: bold;
        margin-right: 2;
        padding-left: 1;
    }
    SubCategoryRibbon #ribbon-breadcrumb.no-crumb {
        display: none;
    }
    SubCategoryRibbon #ribbon-pills-box {
        width: 1fr;
        height: 3;
        align: left middle;
        overflow-x: auto;
        scrollbar-size: 0 0;
    }
    /* The group is what overflows, not the box around it: the box takes the
       width it is given, and the group's pills add up to more. So the scroll
       has to live here -- measured at 104 columns, max_scroll_x is 0 on the
       box and 24 on the group, and with this rule gone `scroll_visible` on an
       off-screen tab leaves scroll_x at 0 and the tab off-screen. */
    SubCategoryRibbon .subcat-domain-group {
        display: none;
        height: 3;
        align: left middle;
        overflow-x: auto;
        scrollbar-size: 0 0;
    }
    SubCategoryRibbon .subcat-domain-group.active {
        display: block;
    }
    SubCategoryRibbon Button.subcat-pill {
        min-width: 0;
        height: 3;
        padding: 0;
        margin-right: 1;
        background: $surface;
        border: solid $surface-lighten-2 30%;
        color: $text-muted;
        text-style: bold;
    }
    SubCategoryRibbon Button.subcat-pill:hover {
        background: $surface-lighten-1;
        color: $text;
        border: solid $primary 50%;
    }
    SubCategoryRibbon Button.subcat-pill.active-pill {
        background: $primary 25%;
        color: $primary-lighten-2;
        border: solid $primary;
        text-style: bold;
    }
    SubCategoryRibbon Button#btn-toggle-collapse {
        min-width: 0;
        height: 3;
        padding: 0;
        background: $surface;
        border: solid $surface-lighten-2 30%;
        color: $text-muted;
        margin-left: 1;
    }
    SubCategoryRibbon Button#btn-toggle-collapse:hover {
        background: $surface-lighten-1;
        color: $primary-lighten-1;
        border: solid $primary;
    }
    """

    class SubCategorySelected(Message):
        """Emitted when a subcategory pill is clicked."""

        def __init__(self, subcategory_id: str) -> None:
            super().__init__()
            self.subcategory_id = subcategory_id

    class BackendSelected(Message):
        """Emitted when a backend chip is clicked."""

        def __init__(self, backend_name: str) -> None:
            super().__init__()
            self.backend_name = backend_name

    class ToggleCollapseRequested(Message):
        """Emitted when Expand/Collapse all sections is requested."""

    def __init__(
        self,
        initial_category: str = "displays",
        backends: list[str] | None = None,
        active_backend: str = "",
        id: str | None = None,
    ) -> None:
        super().__init__(id=id)
        domain_id, subcat_id = resolve_domain_and_subcat(initial_category)
        self._current_domain = domain_id
        self._current_subcat = subcat_id
        self._backends = list(backends or [])
        self._active_backend = active_backend
        self._all_collapsed = False

    @staticmethod
    def _breadcrumb_for(domain_id: str) -> str:
        """The domain's name, but only when nothing better is using the room.

        A menu with tabs gets **nothing**: the tabs name the pages, the sidebar
        row for the domain is the highlighted one, and the breadcrumb's nine
        columns are the difference between five tabs fitting at 140 columns and
        the last one falling off the right-hand edge -- where, because the pills
        box scrolls with its scrollbar hidden, it is not clipped or marked but
        simply absent. First the label was cut to the icon; five tabs took the
        rest.

        A menu with a single page has nothing competing for the room, and no
        tabs to name it either, so it gets the full label.
        """
        domain = DOMAIN_MAP.get(domain_id)
        if domain is None:
            return ""
        return "" if len(domain.subcategories) > 1 else domain.label

    def _backend_row_classes(self) -> str:
        domain = DOMAIN_MAP.get(self._current_domain)
        shows = bool(self._backends) and bool(domain and domain.backend_kind)
        return "has-backends" if shows else ""

    def compose(self) -> ComposeResult:
        with Vertical(id="ribbon-stack"):
            with Horizontal(id="ribbon-backend-row", classes=self._backend_row_classes()):
                yield Label("Backend", id="ribbon-backend-label")
                for name in self._backends:
                    yield BackendChip(name, active=name == self._active_backend)

            with Horizontal(id="ribbon-layout"):
                crumb = self._breadcrumb_for(self._current_domain)
                yield Label(
                    crumb,
                    id="ribbon-breadcrumb",
                    classes="" if crumb else "no-crumb",
                )

                with Horizontal(id="ribbon-pills-box"):
                    for domain in DOMAINS:
                        is_active_domain = domain.id == self._current_domain
                        classes = f"subcat-domain-group{' active' if is_active_domain else ''}"
                        with Horizontal(id=f"pills-{domain.id}", classes=classes):
                            if len(domain.subcategories) < 2:
                                continue
                            for subcat in domain.subcategories:
                                is_active_subcat = subcat.id == self._current_subcat
                                pill_classes = (
                                    f"subcat-pill{' active-pill' if is_active_subcat else ''}"
                                )
                                yield Button(
                                    subcat.label,
                                    id=f"btn-subcat-{subcat.id}",
                                    classes=pill_classes,
                                )

                yield Button("↕ Collapse All", id="btn-toggle-collapse")

    def on_mount(self) -> None:
        self.update_collapse_button()
        self.call_after_refresh(self._scroll_active_into_view)

    def on_resize(self, _event: events.Resize) -> None:
        self.call_after_refresh(self._scroll_active_into_view)

    def _scroll_active_into_view(self) -> None:
        """Scroll the active subcategory pill into view if the pill strip overflows."""
        try:
            btn = self.query_one(f"#btn-subcat-{self._current_subcat}", Button)
            btn.scroll_visible(animate=False)
        except Exception:
            pass

    def on_button_pressed(self, event: Button.Pressed) -> None:
        btn_id = event.button.id
        if not btn_id:
            return
        if btn_id == "btn-toggle-collapse":
            self.post_message(self.ToggleCollapseRequested())
        elif btn_id.startswith("btn-subcat-"):
            subcat_id = btn_id[len("btn-subcat-"):]
            self.post_message(self.SubCategorySelected(subcat_id))

    def update_active(self, domain_id: str, subcat_id: str) -> None:
        """Update active domain and sub-category visuals."""
        self._current_domain = domain_id
        self._current_subcat = subcat_id

        # Update breadcrumb. An empty one is removed rather than left blank:
        # its padding and margin are three columns the pills want.
        if domain_id in DOMAIN_MAP:
            try:
                crumb = self._breadcrumb_for(domain_id)
                label = self.query_one("#ribbon-breadcrumb", Label)
                label.update(crumb)
                label.set_class(not crumb, "no-crumb")
            except Exception:
                pass

        # The backend row belongs to the domain, not to the page.
        try:
            row = self.query_one("#ribbon-backend-row", Horizontal)
            row.set_class(bool(self._backend_row_classes()), "has-backends")
        except Exception:
            pass

        # Switch active domain group
        for domain in DOMAINS:
            try:
                group = self.query_one(f"#pills-{domain.id}", Horizontal)
                group.set_class(domain.id == domain_id, "active")
            except Exception:
                pass

        # Update active pill highlight, and drag the active tab into view.
        # Narrow enough and the tabs do not all fit; the box scrolls, but with
        # its scrollbar hidden, so nothing says which way. Keeping the active
        # one on screen means `[`/`]` and the sidebar can always reach a tab
        # the eye cannot find.
        for btn in self.query(Button):
            if btn.id and btn.id.startswith("btn-subcat-"):
                s_id = btn.id[len("btn-subcat-"):]
                is_active = s_id == subcat_id
                btn.set_class(is_active, "active-pill")
                if is_active:
                    try:
                        btn.scroll_visible(animate=False)
                    except Exception:
                        pass
        self.call_after_refresh(self._scroll_active_into_view)

    def update_backend(self, active_backend: str) -> None:
        """Move the highlight to whichever backend is now in use."""
        self._active_backend = active_backend
        for chip in self.query(BackendChip):
            chip.set_class(chip.backend_name == active_backend, "active-chip")

    def update_collapse_button(self, all_collapsed: bool | None = None) -> None:
        """Update the collapse/expand toggle button label."""
        if all_collapsed is not None:
            self._all_collapsed = all_collapsed
        try:
            is_drawer = False
            try:
                is_drawer = self.screen.has_class("-drawer")
            except Exception:
                pass
            if is_drawer:
                lbl = "↕ Expand" if self._all_collapsed else "↕ All"
            else:
                lbl = "↕ Expand All" if self._all_collapsed else "↕ Collapse All"
            self.query_one("#btn-toggle-collapse", Button).label = lbl
        except Exception:
            pass


class BackendChip(Label):
    """One selectable backend in the ribbon's Backend row.

    It decides for itself whether a click is worth reporting: `active-chip` is
    maintained by `SubCategoryRibbon.update_backend` and so is the honest answer
    to "which backend is in use", and re-selecting the one already in use would
    otherwise tear down every mounted view to arrive back where it started.
    """

    def __init__(self, backend_name: str, *, active: bool = False) -> None:
        super().__init__(
            backend_name.capitalize(),
            id=f"chip-backend-{backend_name}",
            classes="backend-chip" + (" active-chip" if active else ""),
        )
        self.backend_name = backend_name

    def on_click(self, event: events.Click) -> None:
        event.stop()
        if self.has_class("active-chip"):
            return
        self.post_message(SubCategoryRibbon.BackendSelected(self.backend_name))
