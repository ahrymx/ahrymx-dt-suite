"""Helpers for driving the TUI in tests.

A view is two moments, not one: it paints its header and a placeholder
immediately, and reads the machine on a later turn of the event loop (see
`devpods.ui.views.base`). A test that queries a widget straight after
navigating is asking about the first moment and expecting the second.

These wait on the view itself rather than on a fixed number of `pilot.pause()`
calls. `pause()` returns when the process looks idle, which is a guess, and a
chain of mount-then-read turns comes out differently run to run.

Copied from `home/ahrymx.settuings/tests/ui_helpers.py` and kept diffable, for
the reason `devpods/services/lazy.py` records.
"""

from __future__ import annotations

from typing import Any

from textual.widgets import ContentSwitcher

from devpods.ui.views.base import DevpodsView

_MAX_TURNS = 25


def _current_view(app: Any, view_id: str | None) -> DevpodsView | None:
    if view_id is None:
        try:
            view_id = app.query_one("#main-content", ContentSwitcher).current
        except Exception:
            views = list(app.query(DevpodsView))
            return views[0] if views else None
    try:
        view = app.query_one(f"#{view_id}")
    except Exception:
        return None
    return view if isinstance(view, DevpodsView) else None


async def wait_built(app: Any, pilot: Any, view_id: str | None = None) -> DevpodsView | None:
    """Wait until the showing view (or `view_id`) has built its body."""
    for _ in range(_MAX_TURNS):
        await pilot.pause()
        view = _current_view(app, view_id)
        if view is not None and view.is_built:
            return view
        if view_id is None and not app.query(DevpodsView):
            return None
    raise AssertionError(f"view {view_id or '(current)'} never built its body")


async def enter_view(app: Any, pilot: Any, category_id: str) -> DevpodsView | None:
    """Navigate to a category or domain, and wait for the view it lands on."""
    app.action_nav(category_id)
    return await wait_built(app, pilot)


async def press_button(app: Any, pilot: Any, selector: str) -> None:
    """Press a button by id, without clicking at a coordinate.

    `pilot.click` clicks where the widget *is*, and these pages scroll: with a
    couple of environments the Launch button sits below a 45-row terminal, so
    the click lands on whatever is at that position instead. Pressing the
    widget is what the test means.
    """
    from textual.widgets import Button

    app.query_one(selector, Button).press()
    await pilot.pause()


async def choose_env(app: Any, pilot: Any, view: Any, name: str) -> DevpodsView | None:
    """Move the environment list's cursor to `name`, as a person would.

    By cursor rather than by pressing something: the list IS the control, and
    the gesture under test is the arrow key. Three suites need this, which is
    why it is here -- `devpods/ui/widgets/stream_log.py` records the repo's
    rule that shared code is extracted at the third call site.
    """
    from devpods.ui.widgets.env_list import EnvironmentList

    table = view.query_one("#table-environments", EnvironmentList)
    row = next(
        index
        for index, env in enumerate(view._environments)
        if env.name == name
    )
    table.cursor_coordinate = (row, 0)
    return await wait_built(app, pilot)


async def answer_dialog(app: Any, pilot: Any, selector: str) -> None:
    """Press a button on whatever dialog is on top.

    `app.screen` rather than `app.query_one`: a pushed `ModalScreen` is not in
    the app's default screen's DOM, so a query from the app does not reach it.
    Four suites had a copy of this before it moved here.
    """
    from textual.widgets import Button

    await pilot.pause()
    app.screen.query_one(selector, Button).press()
    await pilot.pause()


async def open_dialog(app: Any, pilot: Any, selector: str) -> Any:
    """Press a button that opens a modal, and hand back the modal."""
    await press_button(app, pilot, selector)
    await pilot.pause()
    return app.screen


def watch_highlights(monkeypatch: Any, view_class: type) -> list[str | None]:
    """Record the id of every table whose highlight reaches a page's handler.

    What `prevent(DataTable.RowHighlighted)` around a page's fill buys is not a
    different end state -- the cursor restore gets there either way -- it is
    that the handler is **never entered** for a move nobody made. Three pages
    wrap their fill in it, and the only way to tell the wrapper from its
    absence is to count arrivals, so this is the third call site and the rule in
    `devpods/ui/widgets/stream_log.py` says to extract here.

    Patched on the class rather than the instance, because the page under test
    is built by the app and there is no instance to patch until it exists.
    """
    from textual.widgets import DataTable

    heard: list[str | None] = []
    original = view_class.on_data_table_row_highlighted

    def counting(self: Any, event: DataTable.RowHighlighted) -> None:
        heard.append(event.data_table.id)
        original(self, event)

    monkeypatch.setattr(view_class, "on_data_table_row_highlighted", counting)
    return heard


def dialog_text(screen: Any) -> str:
    """Every line of text on a dialog, joined. What the person is reading.

    `Static` rather than `Label`, which is a subclass of it: a dialog's
    computed lines -- the wizard's review, the answers window's package count
    -- are plain `Static`s, and one query covers both.
    """
    from textual.widgets import Static

    return "\n".join(str(widget.render()) for widget in screen.query(Static))
