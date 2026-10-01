"""Sub-category navigation ribbon for the right-hand settings window."""

from __future__ import annotations

from textual.app import ComposeResult
from textual.containers import Horizontal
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
        height: 4;
        dock: top;
        background: $surface-darken-2;
        border-bottom: solid $primary 35%;
        padding: 0 1;
    }
    SubCategoryRibbon > #ribbon-layout {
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
    SubCategoryRibbon #ribbon-pills-box {
        width: 1fr;
        height: 3;
        align: left middle;
        overflow-x: auto;
        scrollbar-size: 0 0;
    }
    SubCategoryRibbon .subcat-domain-group {
        display: none;
        height: 3;
        align: left middle;
    }
    SubCategoryRibbon .subcat-domain-group.active {
        display: block;
    }
    SubCategoryRibbon Button.subcat-pill {
        min-width: 12;
        height: 3;
        padding: 0 1;
        margin-right: 1;
        background: $surface;
        border: round $surface-lighten-2 30%;
        color: $text-muted;
        text-style: bold;
    }
    SubCategoryRibbon Button.subcat-pill:hover {
        background: $surface-lighten-1;
        color: $text;
        border: round $primary 50%;
    }
    SubCategoryRibbon Button.subcat-pill.active-pill {
        background: $primary 25%;
        color: $primary-lighten-2;
        border: round $primary;
        text-style: bold;
    }
    SubCategoryRibbon Button#btn-toggle-collapse {
        min-width: 16;
        height: 3;
        padding: 0 1;
        background: $surface;
        border: round $surface-lighten-2 30%;
        color: $text-muted;
        margin-left: 1;
    }
    SubCategoryRibbon Button#btn-toggle-collapse:hover {
        background: $surface-lighten-1;
        color: $primary-lighten-1;
        border: round $primary;
    }
    """

    class SubCategorySelected(Message):
        """Emitted when a subcategory pill is clicked."""

        def __init__(self, subcategory_id: str) -> None:
            super().__init__()
            self.subcategory_id = subcategory_id

    class ToggleCollapseRequested(Message):
        """Emitted when Expand/Collapse all sections is requested."""

    def __init__(
        self,
        initial_category: str = "displays",
        id: str | None = None,
    ) -> None:
        super().__init__(id=id)
        domain_id, subcat_id = resolve_domain_and_subcat(initial_category)
        self._current_domain = domain_id
        self._current_subcat = subcat_id
        self._all_collapsed = False

    def compose(self) -> ComposeResult:
        with Horizontal(id="ribbon-layout"):
            domain_name = DOMAIN_MAP.get(self._current_domain)
            bc_text = f"{domain_name.label if domain_name else ''}  › "
            yield Label(bc_text, id="ribbon-breadcrumb")

            with Horizontal(id="ribbon-pills-box"):
                for domain in DOMAINS:
                    is_active_domain = domain.id == self._current_domain
                    classes = f"subcat-domain-group{' active' if is_active_domain else ''}"
                    with Horizontal(id=f"pills-{domain.id}", classes=classes):
                        for subcat in domain.subcategories:
                            is_active_subcat = subcat.id == self._current_subcat
                            pill_classes = f"subcat-pill{' active-pill' if is_active_subcat else ''}"
                            yield Button(
                                subcat.label,
                                id=f"btn-subcat-{subcat.id}",
                                classes=pill_classes,
                            )

            yield Button("↕ Collapse All", id="btn-toggle-collapse")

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

        # Update breadcrumb
        domain_obj = DOMAIN_MAP.get(domain_id)
        if domain_obj:
            try:
                self.query_one("#ribbon-breadcrumb", Label).update(
                    f"{domain_obj.label}  › "
                )
            except Exception:
                pass

        # Switch active domain group
        for domain in DOMAINS:
            try:
                group = self.query_one(f"#pills-{domain.id}", Horizontal)
                if domain.id == domain_id:
                    group.add_class("active")
                else:
                    group.remove_class("active")
            except Exception:
                pass

        # Update active pill highlight
        for btn in self.query(Button):
            if btn.id and btn.id.startswith("btn-subcat-"):
                s_id = btn.id[len("btn-subcat-"):]
                if s_id == subcat_id:
                    btn.add_class("active-pill")
                else:
                    btn.remove_class("active-pill")

    def update_collapse_button(self, all_collapsed: bool) -> None:
        """Update the collapse/expand toggle button label."""
        self._all_collapsed = all_collapsed
        try:
            lbl = "↕ Expand All" if all_collapsed else "↕ Collapse All"
            self.query_one("#btn-toggle-collapse", Button).label = lbl
        except Exception:
            pass
