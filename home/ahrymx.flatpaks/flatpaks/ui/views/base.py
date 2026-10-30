"""The shape every flatpaks view has, and the moment it reads the machine.

Copied from `home/ahrymx.devpods/devpods/ui/views/base.py`,
not imported: each package in this repo installs into its own virtualenv and
stands alone. Fixes belong in both copies.

Ported from `home/ahrymx.settuings/settuings/ui/views/base.py`, which arrived at
this split for the same reason flatpaks needs it: reading costs something. Here
it is a `flatpak list`, a `flatpak info --show-metadata` for every app the
Overview counts, a `flatpak remote-ls --updates` that crosses the network --
and doing that inside
`compose()` means the frame does not go out until it finishes.

* `compose()` yields one empty `ViewBody`. It touches no service.
* `build()` -- the subclass's generator -- runs on the next refresh, and its
  widgets are mounted into the body.

Entering a view runs `build()` again, deliberately: a page showing you the
updates from the last time you looked is worse than one that takes a frame to
tell you the truth, and the page you have not opened since you rebuilt
something is exactly the page most likely to be wrong.

Two consequences for a subclass:

* Anything the *user* chose -- the selected app, a filter, a
  highlighted row -- lives on the view as a plain attribute, and `build()` draws
  its control from that attribute. A rebuild then redraws flatpak's answers and
  leaves the person's answers alone, with no list of exceptions to keep.
* Work that fills a widget `build()` already yielded -- adding columns to a
  `DataTable`, selecting a row -- goes in `after_build()`. It cannot go in
  `on_mount()`: that fires once, when the page is mounted and the body still
  holds its placeholder.
"""

from __future__ import annotations

import logging
from typing import Any, ClassVar

from textual.app import ComposeResult
from textual.compose import compose
from textual.containers import Vertical, VerticalScroll
from textual.widgets import Button, Label, Static

import flatpaks.ui.layouts as _layouts  # noqa: F401  (registers `layout: wrap`)
from flatpaks.services.lazy import forget_state

logger = logging.getLogger(__name__)


class ViewBody(Vertical):
    """The part of a view that is thrown away and built again."""

    # No DEFAULT_CSS: `.view-body`, `.view-placeholder` and `.view-error` are
    # declared in the app stylesheet, which outranks a widget's DEFAULT_CSS
    # whatever the selectors say. A copy here would not be a fallback, it would
    # be a rule that never applies.

    def __init__(self, view: FlatpaksView, **kwargs: Any) -> None:
        super().__init__(**kwargs)
        self._view = view
        self._error: BaseException | None = None
        self._rebuilding = False
        self._rebuild_again = False
        self._queued = False
        self._built = False
        # Bumped by every rebuild, so a deferred `_finish_build` can tell
        # whether the tree it was scheduled for is still the tree on screen.
        # See the note above `call_after_refresh` below.
        self._generation = 0

    def compose(self) -> ComposeResult:
        yield Static(
            f"Reading {self._view.view_title.lower()}…", classes="view-placeholder"
        )

    def request_rebuild(self) -> None:
        """Rebuild after the screen's next refresh, at most once.

        The refresh is what makes this worth doing: the frame goes out first and
        flatpak is asked afterwards. Several asks arriving before that refresh are
        one rebuild, since they would all read the same machine at the same
        moment.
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

        One at a time: two rebuilds in flight would each compose a full set of
        widgets and each mount it, and the second set would collide with the
        first over its widget ids. A rebuild asked for while one is running is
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

        self._generation += 1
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

        if self._error is not None:
            self._built = False
            return

        # `after_build` is deferred by one refresh, and that is load-bearing.
        #
        # It is NOT deferred because the subtree might be unmounted. That was
        # the old reason given here and it was wrong: awaiting `mount_all`
        # waits on each widget's `_mounted_event`, and
        # `MessagePump._process_messages` sets that event only after
        # dispatching the widget's Compose, while `Widget._on_compose` awaits
        # `mount_all` for that widget's own children, recursively. So a
        # `DataTable` inside a `StatusCard` is already findable here.
        #
        # The real reason is what a view does with the frame AFTER this one.
        # (The reasoning below is devpods', where it was measured; the page
        # names are devpods' pages.) `LaunchView.after_build` fills a `DataTable`, which makes the table
        # announce a highlight, which is also how the page learns the user
        # moved -- so the fill is gated by `_filling`, and the gate is reopened
        # with `call_after_refresh`. Scheduled from inside a refresh callback,
        # that reopening lands strictly after the announcements the fill
        # caused. Scheduled from inside the mount chain, it can land BEFORE
        # them: the gate is open when the echo arrives, the handler rebuilds,
        # and the rebuild fills the table again. Measured: calling after_build
        # directly here ran 95 rebuilds in one test and hung
        # `test_being_told_the_environment_changed_redraws_the_page`, but only
        # under CPU contention -- six uncontended suites in a row were green,
        # which is why this nearly shipped.
        #
        # So the deferral stays, and the generation counter stays with it: a
        # callback can outlive the rebuild that scheduled it, and running
        # `after_build` twice against one tree draws every `DataTable` column
        # twice.
        #
        # `home/ahrymx.settuings/settuings/ui/views/base.py` has the same
        # deferral, and keeps it for the same reason. A dozen of its views do
        # fill a `DataTable` from `after_build`, but none of its four
        # `on_data_table_row_highlighted` handlers rebuilds the page -- they
        # repaint a detail panel in place -- so the echo has nothing to loop
        # through. `drives.py` goes further and gates on `has_focus`, which is
        # a state gate rather than a frame gate and is the shape to copy if
        # this deferral ever has to go. The two files are meant to stay
        # diffable either way.
        self.call_after_refresh(self._finish_build, self._generation)

    def _finish_build(self, generation: int) -> None:
        if generation != self._generation or not self.is_attached:
            return
        try:
            self._view.after_build()
        except Exception:
            logger.exception("%s.after_build failed", type(self._view).__name__)
        finally:
            # True either way: the body holds this page's content, and
            # after_build is the decoration of it. The exception is logged
            # rather than left to make the page look like it never arrived.
            # `is_built` turning true only here is what lets `wait_built` in
            # the tests mean "filled in" rather than "mounted".
            self._built = True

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


class FlatpaksView(VerticalScroll):
    """Base class for every flatpaks page."""

    #: Named in the placeholder and in the error card, not drawn as a heading:
    #: the tab strip above the page already says which page this is, and
    #: `ui/widgets/subcat_ribbon.py` draws its one-line description under the
    #: tabs. A heading here repeated both, four rows above the first thing the
    #: page is actually for.
    view_title: ClassVar[str] = ""

    def __init__(self, id: str | None = None) -> None:
        super().__init__(id=id)
        self._body = ViewBody(self, classes="view-body")

    # -- what a subclass provides --------------------------------------------

    def build(self) -> ComposeResult:
        """Yield this page's content. Runs after the first paint, and on entry."""
        raise NotImplementedError(f"{type(self).__name__} must implement build()")

    def after_build(self) -> None:
        """Called after each rebuild has mounted. Fill in what `build()` yielded.

        Deliberately not named `on_*`: Textual dispatches message handlers by
        that prefix, and this is ours to call, not a message.
        """

    def after_enter(self) -> None:
        """Called when the user arrives at this page, once the rebuild is queued."""

    def forget_probes(self) -> None:
        """Drop what this page's services remember, before reading them again.

        Which services a view holds is not declared anywhere: it is whatever it
        was handed, under whatever name, so they are found by asking each
        attribute whether it is the kind of thing that reads the machine. A view
        that grows a second service is covered by having been given it.
        """
        for value in list(vars(self).values()):
            if callable(getattr(value, "_load_state", None)):
                forget_state(value)

    # -- the frame -----------------------------------------------------------

    def compose(self) -> ComposeResult:
        # The body and nothing else. Every page used to open with a heading and
        # a subtitle, and both were already on screen: the ribbon's active tab
        # is the title, and its description line is the subtitle -- six of the
        # seven subtitles were character-for-character the description
        # navigation.py already had. What they cost was four rows at the top of
        # every page, which is the space the first card wants.
        yield self._body

    def on_mount(self) -> None:
        self.rebuild()

    @property
    def is_built(self) -> bool:
        """Whether the body holds content rather than its placeholder.

        False between the first paint and the first read, and again while a
        rebuild is in flight. Tests wait on it, because "the page is on screen"
        and "the page has read the machine" are two moments.
        """
        return self._body._built

    def rebuild(self) -> None:
        """Read again and redraw the body, after the next refresh."""
        self._body._built = False
        self._body.request_rebuild()

    def unsaved(self) -> int:
        """How many edits this page holds that are not written. A page with a form says."""
        return 0

    def entered(self) -> None:
        """Called by the app when this page becomes the visible one.

        A fresh reading, unless the page holds unsaved edits: a rebuild would
        throw the draft away, and leaving a page to look something up and
        coming back is not asking to lose it.
        """
        if not self.unsaved():
            self.rebuild()
        self.after_enter()
