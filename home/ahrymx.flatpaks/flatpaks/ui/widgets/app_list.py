"""The Apps page's left column: installations, and the apps in each.

A grouped list rather than a `Tree`, because a `Tree` draws every node on one
row and cannot wrap: a long name ("GNU Image Manipulation Program ✎") would
set the column's width, and the form beside it would pay for it.

**Names are wrapped here, not by the `OptionList`.** Its own wrap starts the
second line flush left, so "GNU Image Manipulation / Program" read as two apps,
the second called "Program". `textwrap` with a hanging indent makes the
continuation visibly belong to the line above. That needs the text width, so
the column's width is set from `LIST_WIDTH` in code rather than in the
stylesheet: two numbers in two files would drift apart.

Two headings, User and System, as disabled options the cursor steps over, each
drawn only when it has a member: an empty "User (0)" is a heading over
nothing. A custom installation is listed under System, the way `InstalledApp`
treats it -- it is not this user's to write either.

**The filter** narrows by label or app id. It replaces the options in place
(`clear_options` / `add_options`) and mounts nothing.

An option's id is the app's `key`, never the record (see core/models.py). An
app with a user override is marked `✎`, so you can find the ones you changed.
"""

from __future__ import annotations

import textwrap

from rich.text import Text
from textual.widgets import OptionList
from textual.widgets.option_list import Option

from flatpaks.core.models import USER, InstalledApp

EDITED = "✎"

#: The column's width in cells.
LIST_WIDTH = 27
#: What is left for a name: the left border, the right padding, the option's
#: own padding either side, and the one-cell scrollbar (set below). Measured,
#: not guessed: 27 leaves 22, which is "GNU Image Manipulation" exactly.
TEXT_WIDTH = LIST_WIDTH - 5
INDENT = "  "


def wrap_name(name: str) -> str:
    """`name` on as many lines as it needs, continuation lines indented."""
    return "\n".join(textwrap.wrap(name, TEXT_WIDTH, subsequent_indent=INDENT)) or name


class AppList(OptionList):
    """User / System → apps, each name wrapped to the column's width."""

    def __init__(
        self,
        apps: list[InstalledApp],
        edited: set[str],
        *,
        id: str | None = None,
    ) -> None:
        self._apps = apps
        self._edited = edited
        self.text = ""
        super().__init__(*self._grouped(""), id=id)
        self.styles.width = LIST_WIDTH
        self.styles.scrollbar_size_vertical = 1

    def _grouped(self, text: str) -> list[Option | None]:
        needle = text.strip().lower()
        options: list[Option | None] = []
        for label, user in (("User", True), ("System", False)):
            members = [
                a for a in self._apps
                if (a.installation == USER) == user
                and (not needle or needle in a.label.lower() or needle in a.app_id.lower())
            ]
            if not members:
                continue
            if options:
                options.append(None)
            options.append(Option(Text(f"{label} ({len(members)})", style="bold"), disabled=True))
            for app in members:
                mark = f" {EDITED}" if app.app_id in self._edited else ""
                options.append(Option(wrap_name(f"{app.label}{mark}"), id=app.key))
        return options

    def filter(self, text: str) -> None:
        """Show only the apps matching `text`; the cursor stays on its app if it still matches."""
        if text == self.text:
            return
        self.text = text
        current = self.highlighted_key()
        self.clear_options()
        self.add_options(self._grouped(text))
        if not self.move_to(current):
            first = next((i for i, o in enumerate(self.options) if not o.disabled), None)
            self.highlighted = first

    def highlighted_key(self) -> str | None:
        option = self.highlighted_option
        return option.id if option is not None else None

    def keys(self) -> list[str]:
        """The apps' keys, top to bottom."""
        return [o.id for o in self.options if o.id is not None]

    def move_to(self, key: str | None) -> bool:
        """Put the cursor on `key`'s option. Returns whether it was found."""
        if not key or key not in self.keys():
            return False
        self.highlighted = self.get_option_index(key)
        return True
