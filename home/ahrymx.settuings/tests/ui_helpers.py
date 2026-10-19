"""Helpers for driving the TUI in tests.

A view is two moments now, not one: it paints its header and a placeholder
immediately, and reads the system on a later turn of the event loop (see
`settuings.ui.views.base`). A test that queries a widget straight after
navigating is asking about the first moment and expecting the second.

These wait on the view itself rather than on a fixed number of
`pilot.pause()` calls. `pause()` returns when the process looks idle, which
is a guess, and a chain of mount-then-read turns comes out differently run to
run: two pauses were enough about half the time.
"""

from __future__ import annotations

from typing import Any

from textual.widgets import ContentSwitcher

from settuings.ui.views.base import SettuingsView

_MAX_TURNS = 25


def _current_view(app: Any, view_id: str | None) -> SettuingsView | None:
    if view_id is None:
        try:
            view_id = app.query_one("#main-content", ContentSwitcher).current
        except Exception:
            # A test harness app that mounts one view and no navigation.
            views = list(app.query(SettuingsView))
            return views[0] if views else None
    try:
        view = app.query_one(f"#{view_id}")
    except Exception:
        return None
    return view if isinstance(view, SettuingsView) else None


async def wait_built(
    app: Any, pilot: Any, view_id: str | None = None
) -> SettuingsView | None:
    """Wait until the showing view (or `view_id`) has built its body.

    Returns None, without waiting, for an app that has no view of ours at all
    -- a harness that mounts one widget to look at it. Asked for a view by id,
    it insists: not finding it is the test's point.
    """
    for _ in range(_MAX_TURNS):
        await pilot.pause()
        view = _current_view(app, view_id)
        if view is not None and view.is_built:
            return view
        if view_id is None and not app.query(SettuingsView):
            return None
    raise AssertionError(f"view {view_id or '(current)'} never built its body")


async def enter_view(app: Any, pilot: Any, category_id: str) -> SettuingsView | None:
    """Navigate to a category or domain, and wait for the view it lands on."""
    app.action_nav(category_id)
    return await wait_built(app, pilot)
