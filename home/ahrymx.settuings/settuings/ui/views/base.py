"""The shape every settuings view has, and the moment it reads the system.

Every one of these screens is the same three things: a heading saying where you
are, a body of cards, and a service behind it that has to be asked something
before the body can be drawn. The asking is the expensive part -- `wpctl` for
the audio devices, `nmcli` for the access points, a walk of
`/usr/share/applications` for the shortcuts -- and it used to happen inside
`compose()`, which is to say *before* the screen could show anything. Opening
Services meant a few hundred milliseconds where the terminal held still.

`SettuingsView` splits those two moments apart:

* `compose()` yields the header and an empty `ViewBody`. It touches no service,
  so it costs nothing and the frame goes out immediately.
* `build()` -- the subclass's generator, the old `compose()` body unchanged --
  runs on the next refresh, and its widgets are mounted into the body.

A subclass therefore writes `build()` instead of `compose()`, declares its
`view_title`, and is otherwise the view it already was: the `with
StatusCard(...)` style works inside `build()` exactly as it does inside
`compose()`, because the same compose machinery iterates it.

Entering a view runs `build()` again. That is deliberate: a settings screen
that shows you the volume from the last time you looked at it is worse than one
that takes a frame to tell you the truth, and a view you have not opened since
you changed something elsewhere is exactly the view most likely to be wrong.

Two consequences for a subclass:

* Anything the user chose that is *not* a fact about the system -- a search
  term, a filter, a selected row -- lives on the view, and `build()` draws its
  control from that attribute. A rebuild then redraws the machine's answers and
  leaves the person's answers alone, with no list of exceptions to maintain.
* Work that fills a widget `build()` has already yielded -- adding columns to a
  `DataTable`, setting a `ProgressBar` -- goes in `after_build()`, which runs
  after each rebuild has mounted. It cannot go in `on_mount()`: that fires once,
  when the view's header appears and the body is still empty.
"""

from __future__ import annotations

import logging
from typing import Any, ClassVar

from textual.app import ComposeResult
from textual.compose import compose
from textual.containers import Vertical, VerticalScroll
from textual.widgets import Button, Label, Static

import settuings.ui.layouts as _layouts  # noqa: F401
from settuings.services.lazy import forget_state

logger = logging.getLogger(__name__)


class ViewBody(Vertical):
    """The part of a view that is thrown away and built again.

    It holds no state of its own beyond which of three things it is showing:
    nothing yet, the view's content, or the error that stopped it.
    """

    # No DEFAULT_CSS: `.view-body`, `.view-placeholder` and `.view-error` are
    # declared in the app stylesheet, which outranks a widget's DEFAULT_CSS
    # whatever the selectors say. A copy here would not be a fallback, it would
    # be a rule that never applies.

    def __init__(self, view: SettuingsView, **kwargs: Any) -> None:
        super().__init__(**kwargs)
        self._view = view
        self._error: BaseException | None = None
        self._rebuilding = False
        self._rebuild_again = False
        self._queued = False
        self._built = False

    def compose(self) -> ComposeResult:
        # Nothing but a placeholder: the first frame must not wait for a
        # service. `rebuild` replaces this as soon as the screen has painted.
        yield Static(f"Loading {self._view.view_title.lower()}…", classes="view-placeholder")

    def request_rebuild(self) -> None:
        """Rebuild after the screen's next refresh, at most once.

        The refresh is what makes this worth doing at all: the frame goes out
        first, and the service is asked afterwards. Several asks that arrive
        before that refresh are one rebuild, since they would all read the same
        system at the same moment.
        """
        if self._queued:
            return
        self._queued = True
        self.call_after_refresh(self._rebuild_queued)

    async def _rebuild_queued(self) -> None:
        self._queued = False
        await self.rebuild()

    async def rebuild(self) -> None:
        """Ask the view to build its content again, and show it.

        One at a time. Two rebuilds in flight would each compose a full set of
        widgets and each mount it, and the second set would collide with the
        first over its widget ids -- which is reachable in ordinary use, since
        switching the WM backend rebuilds a view that navigation may be
        rebuilding already. A rebuild asked for while one is running is
        remembered and run once at the end, because the reason for asking was
        that something had changed.
        """
        if self._rebuilding:
            self._rebuild_again = True
            return
        self._rebuilding = True
        try:
            while True:
                self._rebuild_again = False
                await self._rebuild_once()
                if not self._rebuild_again:
                    break
        finally:
            self._rebuilding = False

    async def _rebuild_once(self) -> None:
        if not self.is_attached or self._pruning:
            return

        self._view.forget_probes()
        try:
            widgets = compose(self, self._view.build())
            self._error = None
        except Exception as error:  # a broken probe must not take the app down
            logger.exception("%s failed to build", type(self._view).__name__)
            self._error = error
            widgets = compose(self, self._compose_error(error))

        try:
            self.screen.clear_selection()
        except Exception:
            pass

        async with self.batch():
            await self.query_children("*").remove()
            if self.is_attached:
                await self.mount_all(widgets)

        self._built = self._error is None
        if self._error is None:
            # Awaiting mount_all waits for each widget's Compose as well as its
            # Mount, and a Compose mounts that widget's own children before it
            # returns -- so the whole subtree is queryable here, cards and the
            # tables inside them included.
            try:
                self._view.after_build()
            except Exception:
                logger.exception("%s.after_build failed", type(self._view).__name__)

    def _compose_error(self, error: BaseException) -> ComposeResult:
        with Vertical(classes="view-error"):
            yield Label(f"{self._view.view_title} could not be read")
            yield Label(f"{type(error).__name__}: {error}")
        yield Button("Try again", variant="primary", id="btn-view-retry")

    def on_button_pressed(self, event: Button.Pressed) -> None:
        if event.button.id == "btn-view-retry":
            # Stopped here so the view's own handler never sees a button that
            # belongs to this layer.
            event.stop()
            self.request_rebuild()


class SettuingsView(VerticalScroll):
    """Base class for every settings view.

    Subclasses set `view_title` (and usually `view_subtitle`) and write
    `build()`. They may also implement `after_build()` for work that fills a
    widget `build()` yielded, and `after_enter()` for work that belongs to
    arriving at the screen rather than to drawing it.
    """

    view_title: ClassVar[str] = ""
    view_subtitle: ClassVar[str] = ""

    def __init__(self, id: str | None = None) -> None:
        super().__init__(id=id)
        self._body = ViewBody(self, classes="view-body")

    # -- what a subclass provides ------------------------------------------

    def build(self) -> ComposeResult:
        """Yield this view's content. Runs after the first paint, and on entry."""
        raise NotImplementedError(f"{type(self).__name__} must implement build()")

    def after_build(self) -> None:
        """Called after each rebuild has mounted. Fill in what `build()` yielded.

        Deliberately not named `on_*`: Textual dispatches message handlers by
        that prefix, and this is ours to call, not a message.
        """

    def after_enter(self) -> None:
        """Called when the user navigates to this view, once the rebuild is queued."""

    def forget_probes(self) -> None:
        """Drop what this view's services remember, before reading them again.

        A service loads its state once and keeps it, so building a view twice
        would draw the same answer twice -- which is the stale screen the
        rebuild exists to avoid. Which services a view holds is not declared
        anywhere: it is whatever it was handed, under whatever name, so they
        are found by asking each attribute whether it is the kind of thing that
        reads the machine. A view that grows a second service is covered by
        having been given it.
        """
        for value in list(vars(self).values()):
            if callable(getattr(value, "_load_state", None)):
                forget_state(value)

    # -- the frame -----------------------------------------------------------

    def compose(self) -> ComposeResult:
        # The body and nothing else. The ribbon's active tab is the title, and its
        # description line is the subtitle. Removing the redundant page info block
        # gives back rows for content and matches devpods.
        yield self._body

    def on_mount(self) -> None:
        self.rebuild()

    @property
    def is_built(self) -> bool:
        """Whether the body holds content rather than its placeholder.

        False between the first paint and the first read of the system, and
        again while a rebuild is in flight. Tests wait on it, because "the view
        is on screen" and "the view has read the machine" are now two moments.
        """
        return self._body._built

    def rebuild(self) -> None:
        """Read the system again and redraw the body, after the next refresh."""
        self._body._built = False
        self._body.request_rebuild()

    def entered(self) -> None:
        """Called by the app when this view becomes the visible one."""
        self.rebuild()
        self.after_enter()
