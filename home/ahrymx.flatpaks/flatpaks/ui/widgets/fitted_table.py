"""A `DataTable` that asks its page to refit its columns whenever it is resized.

A table's width is known only after layout, and changes with the terminal, the
sidebar and the page's own stacking. A page that sizes its columns from the
width has to hear about each of those, and the table's own `Resize` is the one
event they all produce. The page still fills the table once at build time, so a
reading is never shown empty while it waits for layout.
"""

from __future__ import annotations

from collections.abc import Callable

from textual.widgets import DataTable


class FittedTable(DataTable):
    def __init__(self, refit: Callable[[], None], **kwargs) -> None:
        super().__init__(**kwargs)
        self._refit = refit

    def on_resize(self) -> None:
        self.call_after_refresh(self._refit)
