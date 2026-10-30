"""The left column: one row per menu, and whether flatpak answered.

Copied from `home/ahrymx.devpods/devpods/ui/widgets/sidebar.py`,
not imported: each package in this repo installs into its own virtualenv and
stands alone. Fixes belong in both copies.

Modelled on settuings' sidebar, including the one trap that is not obvious.
Moving an `OptionList` highlight makes the list announce a highlight, and
announcing one is how this widget asks the app to navigate. Unchecked that is a
loop: the app navigates, tells the sidebar where it went, the sidebar announces
it as a fresh choice, and the app navigates again. Each move this widget makes
itself is counted in `_echoes`, and the announcement it causes is swallowed.

The column collapses to a drawer of icons. Two things make that more than a
width: the rows have to be relabelled, because `📦  Apps` in
eleven columns is a clipped word rather than an icon; and the collapse is
remembered in flatpaks' settings file, so a person who works in a narrow
terminal collapses it once rather than once per run. What is never written is
the state the sidebar opened in -- see `set_collapsed`.

**A menu row is a three-line tile in both states** -- the icon with its words
under it, or the icon alone with a blank line over and under. See `_label_for`
for why that is the only way a terminal can draw a bigger icon, and why both
states are the same height.
"""

from __future__ import annotations

from textual.app import ComposeResult
from textual.containers import Horizontal, Vertical
from textual.message import Message
from textual.widget import Widget
from textual.widgets import Button, Label, OptionList
from textual.widgets.option_list import Option

from flatpaks import __version__
from flatpaks.ui.navigation import (
    DOMAINS,
    SECTION_LABELS,
    DomainCategory,
    populated_sections,
    resolve_domain_and_subcat,
)

#: What the chevron reads as, open and shut. Pointing the way it would move the
#: edge of the drawer, which is the one convention a chevron has.
CHEVRON_COLLAPSE = "«"
CHEVRON_EXPAND = "»"

#: Set on the widget while it is a drawer. The stylesheet hangs the narrow
#: width and the hidden chrome off it, so nothing here sets a style directly.
COLLAPSED_CLASS = "-collapsed"


class Sidebar(Widget):
    """The menu rows, the engine's state, and the drawer toggle."""

    # Outranked by the app stylesheet whatever the selectors say, so this is
    # what the widget looks like on its own and not what flatpaks draws. The
    # drawer's rules -- everything hanging off `.-collapsed` -- live only
    # there, because a copy here would be a rule that never applies.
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
        background: $surface-darken-1;
    }
    Sidebar #brand-title-row { height: 1; align: left middle; }
    Sidebar #sidebar-app-title {
        text-style: bold;
        color: $primary-lighten-1;
        margin-right: 1;
    }
    Sidebar #sidebar-app-badge {
        background: $surface-lighten-1 15%;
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
    Sidebar #sidebar-engine-label { color: $text-muted; }
    """

    class CategorySelected(Message):
        """The user picked a menu row."""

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
        current_category: str = "launch",
        engine_label: str = "",
        collapsed: bool = False,
        id: str | None = None,
    ) -> None:
        super().__init__(id=id)
        self._current_category = current_category
        self._engine_label = engine_label
        self._engine_ok = True
        self._collapsed = collapsed
        self._active_domain: str | None = None
        # Which row each domain sits on. Built by compose, because section
        # headings mean a domain's row is no longer its index in DOMAINS -- and
        # because only the rows in here are real: a heading is disabled, and
        # pointing the highlight at one is accepted without complaint and then
        # highlights nothing navigable.
        self._row_of: dict[str, int] = {}
        self._echoes = 0
        self._mounted_ready = False

    # -- what is drawn ---------------------------------------------------------

    def _options(self) -> list[Option]:
        """The menu rows, and `_row_of` rebuilt to match them.

        Called by `compose` and again by every collapse, because the label is
        what changes: a drawer shows the icon alone. The ids and the row numbers
        do not change with it, so a highlight survives the relabel.
        """
        # Headings only when there is more than one populated section: a single
        # heading over the whole list says nothing. A drawer has no headings at
        # all -- a word is exactly what does not fit -- and the rows shift up
        # under them, which is why `_row_of` is rebuilt here rather than once.
        sections = populated_sections()
        show_headings = len(sections) > 1 and not self._collapsed

        options: list[Option] = []
        self._row_of = {}
        for section in sections:
            domains = [d for d in DOMAINS if d.section == section]
            if show_headings and SECTION_LABELS.get(section):
                options.append(Option(SECTION_LABELS[section], disabled=True))
            for domain in domains:
                self._row_of[domain.id] = len(options)
                options.append(Option(self._label_for(domain), id=domain.id))
        return options

    def _label_for(self, domain: DomainCategory) -> str:
        """One menu row, as three lines of text.

        A terminal cannot scale a glyph, so a bigger icon is a bigger *tile*:
        what grows is the space around it and the band the highlight paints.
        Collapsed, the icon sits in the middle of three lines; expanded, the
        same three lines are the icon, its words, and a blank one that keeps
        the tiles from reading as a paragraph.

        Both states are three lines on purpose. A row that changed height when
        the chevron was worked would move every other row under the cursor, in
        the one gesture that is supposed to change nothing but the width.

        The lines are centred by `text-align` on the list, which is a property
        of the widget and not of `.option-list--option`: the component class
        ignores it, measured.

        The air is a line of text rather than vertical padding on the option,
        which IS honoured. Padding pads both edges of every option equally, and
        the expanded tile's air is under the label only -- padded, it would be
        four rows with a blank one over the icon. (Padding has a trap of its
        own, which does not bite here: an option that grows taller than a list
        sized to its own content renders BLANK, measured on an auto-height
        `OptionList`. This list is `1fr`.)
        """
        if self._collapsed:
            return f"\n{domain.icon}\n"
        # The count is only worth the space when more than one page sits behind
        # the row; "(1)" beside every entry is noise.
        pages = len(domain.subcategories)
        label = domain.label
        if pages > 1:
            label = f"{label}  ({pages})"
        return f"{domain.icon}\n{label}\n"

    def compose(self) -> ComposeResult:
        with Vertical(id="sidebar-brand-box"):
            with Horizontal(id="brand-title-row"):
                yield Label(self._brand_title(), id="sidebar-app-title")
                yield Label(f"v{__version__}", id="sidebar-app-badge")
                yield Button(self._chevron(), id="btn-sidebar-collapse")
            yield Label("Flatpak permissions", id="sidebar-app-subtitle")

        yield OptionList(*self._options(), id="sidebar-list")

        with Vertical(id="sidebar-footer-box"):
            yield Label(self._footer_text(), id="sidebar-engine-label")

    def _brand_title(self) -> str:
        return "" if self._collapsed else "FLATPAKS"

    def _chevron(self) -> str:
        return CHEVRON_EXPAND if self._collapsed else CHEVRON_COLLAPSE

    def _footer_text(self) -> str:
        """What the bottom card says about flatpak.

        A drawer has no room for `flatpak 1.16.0`, and does not need it: the
        version is a fact you go and look up. `flatpak: not found` is the
        opposite -- it is the reason nothing on any page will work -- so
        collapsed keeps a mark for it, and the card itself is hidden when there
        is nothing wrong (see the stylesheet, which gives the drawer's footer
        `display: none` and takes it back for `.-engine-bad`).
        """
        if not self._collapsed:
            return self._engine_label or ""
        return "⚠" if not self._engine_ok else ""

    # -- the app's side of it --------------------------------------------------

    def on_mount(self) -> None:
        self._mounted_ready = False
        self.set_class(self._collapsed, COLLAPSED_CLASS)
        self._move_highlight(self._current_category)
        self._mounted_ready = True

    def update_footer(self, engine_label: str, engine_ok: bool = True) -> None:
        """Say what flatpak answered. The root is not here: `app.sub_title` is it."""
        self._engine_label = engine_label
        self._engine_ok = engine_ok
        self.set_class(not engine_ok, "-engine-bad")
        try:
            self.query_one("#sidebar-engine-label", Label).update(self._footer_text())
        except Exception:
            pass

    def select_category(self, cat_id: str) -> None:
        """Point the list at `cat_id` because the app went there."""
        self._move_highlight(cat_id)

    @property
    def collapsed(self) -> bool:
        return self._collapsed

    def toggle_collapsed(self) -> None:
        """Work the chevron, and say so. The gesture, as opposed to the state."""
        self.set_collapsed(not self._collapsed)
        self.post_message(self.CollapseToggled(self._collapsed))

    def set_collapsed(self, collapsed: bool) -> None:
        """Draw as a drawer, or as the full column. Writes nothing.

        Separate from `toggle_collapsed` so that opening in the state the
        settings file remembered is not itself a change to remember. The widget
        is handed `collapsed` by the app and draws it; only the chevron and the
        key go through the toggle, and only the toggle posts. A first draw that
        announced its own state would write the default back to disk for every
        machine that has never touched the drawer.
        """
        if collapsed == self._collapsed:
            return
        self._collapsed = collapsed
        self.set_class(collapsed, COLLAPSED_CLASS)

        try:
            self.query_one("#sidebar-app-title", Label).update(self._brand_title())
            self.query_one("#btn-sidebar-collapse", Button).label = self._chevron()
            self.query_one("#sidebar-engine-label", Label).update(self._footer_text())
            option_list = self.query_one("#sidebar-list", OptionList)
        except Exception:
            return

        # Refused rather than counted. `_echoes` works for a move, where this
        # widget knows it caused exactly one announcement; a clear-then-refill
        # announces however many times `OptionList` happens to announce, and
        # guessing that number is how the loop at the top of this file comes
        # back. Nothing here is news in any case: the rows are the same rows
        # with shorter labels, and the highlight is put back on the same domain
        # inside the refusal.
        with self.prevent(OptionList.OptionHighlighted):
            option_list.clear_options()
            # `_options` rebuilds `_row_of`, and it has to: the drawer drops the
            # section headings, so every domain below one moves up a row.
            option_list.add_options(self._options())
            row = self._row_of.get(self._active_domain or "")
            if row is not None:
                option_list.highlighted = row

    def on_button_pressed(self, event: Button.Pressed) -> None:
        if event.button.id == "btn-sidebar-collapse":
            # Stopped here: the app has one `on_button_pressed` for the whole
            # screen, and this button is the sidebar's own business.
            event.stop()
            self.toggle_collapsed()

    # -- the highlight ---------------------------------------------------------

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
