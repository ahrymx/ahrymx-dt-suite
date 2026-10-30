"""The tab strip over the page: one pill per page of the menu you are in.

Copied from `home/ahrymx.devpods/devpods/ui/widgets/subcat_ribbon.py`,
not imported: each package in this repo installs into its own virtualenv and
stands alone. Fixes belong in both copies.

**Pills** are drawn only for a menu that holds more than one page: a single pill
is a label saying where you already are, and it costs a row of the terminal to
say it. The strip itself stays, because the line under the pills is the page's
own description and every page has one.

The strip scrolls horizontally rather than wrapping or clipping: at 80 columns
a four-tab menu does not fit, and a tab you cannot see is a page you cannot
reach. `update_active` scrolls the active pill into view for the same reason.

**A page's own tabs** (`navigation.PAGE_TABS`) are pills too, drawn in the
same place and the same style, but pressing one posts `PageTabSelected` rather
than navigating: the tab is a section of the page on screen, which the app
hands to that page's form. This is the flatpaks addition to the copy; devpods
has no page with sections of its own. A page with tabs draws no breadcrumb,
the way a menu with pages draws none.

**The lit pill is `-current`, not `-active`**, unlike devpods' copy.
`Button.press()` adds `-active` for its press flash and a timer takes it off
0.2s later, so a pill lit with that class went dark again whenever it was lit
before the timer fired -- after a click, nearly always. And `action_press`
refuses a button that has `-active`, so the lit pill could not be pressed from
the keyboard either. The devpods copy has the same defect.

**Every pill for every menu is composed once, and navigating only moves a
class.** That is settuings' shape and it is not a style preference: the first
version of this file removed the pills and mounted new ones on each
navigation, which is a widget being destroyed while the test harness is waiting
for it to drain its queue -- `Pilot._wait_for_screen` asks every widget on the
screen to run a callback and waits for all of them, and a widget removed in
between never answers. The symptom is every navigation test timing out at once,
with nothing on screen to suggest why. Nothing here mounts or removes a pill
after the first compose.
"""

from __future__ import annotations

from textual.app import ComposeResult
from textual.containers import Horizontal, HorizontalScroll
from textual.message import Message
from textual.widget import Widget
from textual.widgets import Button, Label

from flatpaks.ui.navigation import (
    DOMAIN_MAP,
    DOMAINS,
    PAGE_TABS,
    SUBCAT_MAP,
    resolve_domain_and_subcat,
)


class SubCategoryRibbon(Widget):
    """The pills, and the title of the page you are on.

    No DEFAULT_CSS: the appearance of every pill is decided in
    `ui/styles/flatpaks.tcss`, and an app stylesheet outranks a widget's
    DEFAULT_CSS whatever the selectors say, so a copy here would be a rule that
    never applies rather than a fallback.
    """

    class SubCategorySelected(Message):
        def __init__(self, subcat_id: str) -> None:
            super().__init__()
            self.subcat_id = subcat_id

    class PageTabSelected(Message):
        """A page's own tab was pressed: `tab_id` of page `page_id`."""

        def __init__(self, page_id: str, tab_id: str) -> None:
            super().__init__()
            self.page_id = page_id
            self.tab_id = tab_id

    def __init__(self, initial_category: str = "launch", id: str | None = None) -> None:
        super().__init__(id=id)
        self._domain_id, self._subcat_id = resolve_domain_and_subcat(initial_category)

    @staticmethod
    def _breadcrumb_for(domain_id: str) -> str:
        """The domain's name for single-page menus without tabs."""
        domain = DOMAIN_MAP.get(domain_id)
        if domain is None or len(domain.subcategories) > 1:
            return ""
        if any(page.id in PAGE_TABS for page in domain.subcategories):
            return ""
        return f"{domain.icon}  {domain.label}"

    def compose(self) -> ComposeResult:
        with Horizontal(id="ribbon-row"):
            with HorizontalScroll(id="ribbon-tabs"):
                crumb = self._breadcrumb_for(self._domain_id)
                yield Label(
                    crumb,
                    id="ribbon-breadcrumb",
                    classes="" if crumb else "no-crumb",
                )
                for domain in DOMAINS:
                    # A one-page menu contributes no group at all: there is
                    # nothing to choose between, and an empty group is still a
                    # widget to lay out.
                    if len(domain.subcategories) < 2:
                        continue
                    group_classes = "pill-group"
                    if domain.id == self._domain_id:
                        group_classes += " active"
                    with Horizontal(id=f"pills-{domain.id}", classes=group_classes):
                        for page in domain.subcategories:
                            pill_classes = "ribbon-pill"
                            if page.id == self._subcat_id:
                                pill_classes += " -current"
                            yield Button(
                                f"{page.icon} {page.label}",
                                id=f"pill-{page.id}",
                                classes=pill_classes,
                            )
                for page_id, tabs in PAGE_TABS.items():
                    group_classes = "pill-group page-tabs"
                    if page_id == self._subcat_id:
                        group_classes += " active"
                    with Horizontal(id=f"tabs-{page_id}", classes=group_classes):
                        for index, tab in enumerate(tabs):
                            yield Button(
                                f"{tab.icon} {tab.label}",
                                id=f"ptab-{page_id}--{tab.id}",
                                classes="ribbon-pill page-tab" + (" -current" if index == 0 else ""),
                            )
        yield Label("", id="ribbon-description")

    def on_mount(self) -> None:
        self.update_active(self._domain_id, self._subcat_id)

    def update_active(self, domain_id: str, subcat_id: str) -> None:
        """Show `domain_id`'s pills and mark `subcat_id`. Mounts nothing."""
        self._domain_id, self._subcat_id = domain_id, subcat_id
        domain = DOMAIN_MAP.get(domain_id)
        pages = domain.subcategories if domain else []
        description = self._description_for(subcat_id)
        self.display = len(pages) > 1 or bool(description) or subcat_id in PAGE_TABS
        for page_id in PAGE_TABS:
            try:
                self.query_one(f"#tabs-{page_id}", Horizontal).set_class(page_id == subcat_id, "active")
            except Exception:
                pass

        if domain_id in DOMAIN_MAP:
            try:
                crumb = self._breadcrumb_for(domain_id)
                label = self.query_one("#ribbon-breadcrumb", Label)
                label.update(crumb)
                label.set_class(not crumb, "no-crumb")
            except Exception:
                pass

        for other in DOMAINS:
            try:
                group = self.query_one(f"#pills-{other.id}", Horizontal)
            except Exception:
                # A one-page menu has no group; nothing to switch.
                continue
            group.set_class(other.id == domain_id, "active")

        for pill in self.query(".ribbon-pill").results(Button):
            if pill.has_class("page-tab"):
                continue
            page_id = (pill.id or "")[len("pill-") :]
            pill.set_class(page_id == subcat_id, "-current")
            if page_id == subcat_id:
                try:
                    # Not animated: an animated scroll keeps posting until it
                    # arrives, and the strip sliding on every page change is
                    # motion that says nothing.
                    pill.scroll_visible(animate=False)
                except Exception:
                    pass

        try:
            self.query_one("#ribbon-description", Label).update(description)
        except Exception:
            pass

    @staticmethod
    def _description_for(subcat_id: str) -> str:
        page = SUBCAT_MAP.get(subcat_id)
        return page.description if page else ""

    def mark_tab(self, page_id: str, tab_id: str) -> None:
        """Light `tab_id`'s pill among `page_id`'s tabs. Mounts nothing."""
        for pill in self.query(f"#tabs-{page_id} .page-tab").results(Button):
            active = pill.id == f"ptab-{page_id}--{tab_id}"
            pill.set_class(active, "-current")
            if active:
                try:
                    pill.scroll_visible(animate=False)
                except Exception:
                    pass

    def on_button_pressed(self, event: Button.Pressed) -> None:
        button_id = event.button.id or ""
        if button_id.startswith("ptab-"):
            event.stop()
            page_id, _, tab_id = button_id[len("ptab-") :].partition("--")
            self.post_message(self.PageTabSelected(page_id, tab_id))
            return
        if not button_id.startswith("pill-"):
            return
        event.stop()
        self.post_message(self.SubCategorySelected(button_id[len("pill-") :]))
