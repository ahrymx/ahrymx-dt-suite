"""Helpers for driving the TUI in tests.

A view is two moments, not one: it paints its header and a placeholder
immediately, and reads the machine on a later turn of the event loop (see
`flatpaks.ui.views.base`). A test that queries a widget straight after
navigating is asking about the first moment and expecting the second.

These wait on the view itself rather than on a fixed number of `pilot.pause()`
calls. `pause()` returns when the process looks idle, which is a guess, and a
chain of mount-then-read turns comes out differently run to run.

Copied from `home/ahrymx.devpods/tests/ui_helpers.py` (itself a copy of
settuings'), trimmed to the helpers this suite uses.
"""

from __future__ import annotations

from typing import Any

from textual.widgets import ContentSwitcher

from flatpaks.ui.views.base import FlatpaksView

_MAX_TURNS = 25


def _current_view(app: Any, view_id: str | None) -> FlatpaksView | None:
    if view_id is None:
        try:
            view_id = app.query_one("#main-content", ContentSwitcher).current
        except Exception:
            views = list(app.query(FlatpaksView))
            return views[0] if views else None
    try:
        view = app.query_one(f"#{view_id}")
    except Exception:
        return None
    return view if isinstance(view, FlatpaksView) else None


async def wait_built(app: Any, pilot: Any, view_id: str | None = None) -> FlatpaksView | None:
    """Wait until the showing view (or `view_id`) has built its body."""
    for _ in range(_MAX_TURNS):
        await pilot.pause()
        view = _current_view(app, view_id)
        if view is not None and view.is_built:
            return view
        if view_id is None and not app.query(FlatpaksView):
            return None
    raise AssertionError(f"view {view_id or '(current)'} never built its body")


async def enter_view(app: Any, pilot: Any, category_id: str) -> FlatpaksView | None:
    """Navigate to a category or domain, and wait for the view it lands on."""
    app.action_nav(category_id)
    return await wait_built(app, pilot)


async def press_button(app: Any, pilot: Any, selector: str) -> None:
    """Press a button by id, without clicking at a coordinate.

    `pilot.click` clicks where the widget *is*, and these pages scroll, so the
    click can land on whatever is at that position instead. Pressing the
    widget is what the test means.
    """
    from textual.widgets import Button

    app.query_one(selector, Button).press()
    await pilot.pause()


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


def dialog_text(screen: Any) -> str:
    """Every line of text on a dialog, joined. What the person is reading.

    `Static` rather than `Label`, which is a subclass of it, so one query
    covers both.
    """
    from textual.widgets import Static

    return "\n".join(str(widget.render()) for widget in screen.query(Static))


def card_titles(view: Any) -> list[str]:
    """The title of every card on a page, in order."""
    from flatpaks.ui.widgets.status_card import StatusCard

    return [card.title_text for card in view.query(StatusCard)]


def page_text(view: Any) -> str:
    """Every line of text on a page, joined."""
    from textual.widgets import Static

    return "\n".join(str(widget.render()) for widget in view.query(Static))
