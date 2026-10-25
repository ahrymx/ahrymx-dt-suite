"""One long-running podman command, streamed into a page's log card.

Three pages run a command that takes minutes and has to be readable while it
runs: the Launch page's `podman build` -- plain, and again with `--pull=newer`
into the same card -- the Registry page's `podman pull` and the Agent page's
build of the agent image. The first two were the same twenty lines twice over,
the third would have been a third copy, and the `registry.py` docstring said at
the time that the third call site was where this would be extracted. This is
that.

What it owns is the awkward part, which is not the reading but the fact that the
log widget **outlives nothing**. A rebuild throws the `RichLog` away with the
rest of the body, so the lines have to live somewhere else and be replayed into
the new one; a line can arrive from the worker thread between the old widget
going and the new one arriving, so writing to it has to tolerate not finding it.
`lines` is that somewhere, and it is why `_append` swallows a lookup failure
instead of reporting one.

The thread is deliberate and is the only one in the package. Every other read
here costs milliseconds; a build costs minutes, and doing it on the event loop
means the log you are trying to read does not paint. See the docstring in
`services/engine.py`.

Nothing in here draws anything. The card, the `RichLog` and the Cancel button
belong to the page's `build()`, because where they sit among the page's other
cards is the page's business -- this only needs to be told the id to write into.
"""

from __future__ import annotations

import logging
from typing import TYPE_CHECKING

from textual.widgets import RichLog

from devpods.services.engine import PodmanService, Stream

if TYPE_CHECKING:  # pragma: no cover - import for types only
    from devpods.ui.views.base import DevpodsView

logger = logging.getLogger(__name__)


class StreamLog:
    """A streamed command's lines, and the worker that fills them.

    `noun` is the word the page uses for what is running -- "Build", "Pull",
    "Rebuild" -- and every message is built from it, so a page cannot end up
    saying "Build cancelled" on the Registry page. `success` overrides the
    finished message for a page that has somewhere to send the reader next.
    """

    def __init__(
        self,
        view: DevpodsView,
        *,
        engine: PodmanService,
        log_id: str,
        noun: str,
        group: str,
        success: str | None = None,
    ) -> None:
        self._view = view
        self._engine = engine
        self._log_id = log_id
        self._noun = noun
        self._group = group
        self._success = success
        self._stream: Stream | None = None
        # Outlives the `RichLog`: see the module docstring.
        self.lines: list[str] = []

    # -- what the page asks --------------------------------------------------

    @property
    def running(self) -> bool:
        """Whether a command is in flight.

        Let go of in `_finished`, not kept as "the last stream": a page that
        held on to a finished one would refuse the next command forever.
        """
        return self._stream is not None

    @property
    def has_output(self) -> bool:
        """Whether the page should draw its log card at all."""
        return bool(self.lines) or self.running

    def start(self, argv: list[str]) -> bool:
        """Run `argv`, streaming it. Returns whether it started.

        The echoed command line goes in first, because a build that fails on
        its arguments is unreadable without them.
        """
        if self._stream is not None:
            self._view.notify(
                f"A {self._noun.lower()} is already running", severity="warning"
            )
            return False

        stream, reason = self._engine.stream(argv)
        if stream is None:
            self._view.notify(
                reason or f"Could not start the {self._noun.lower()}", severity="error"
            )
            return False

        self._stream = stream
        self.lines = [f"$ {' '.join(argv)}"]
        self._view.rebuild()
        self._view.run_worker(
            lambda: self._pump(stream),
            thread=True,
            group=self._group,
            exclusive=True,
        )
        return True

    def cancel(self) -> None:
        """Ask the process to stop. `_finished` still runs, and says cancelled."""
        if self._stream is None:
            return
        self._stream.cancel()

    def copy(self) -> None:
        """Put the whole log on the clipboard, including what has not painted.

        From `lines` rather than from the `RichLog`, because the widget holds
        what fits: it is `wrap=False`, so a long `podman build` line is cut at
        the card's edge, and reading the rendering back would copy the part of
        the failure that happened to be visible.

        `App.copy_to_clipboard` writes OSC 52, which the terminal may refuse --
        kitty allows clipboard writes by default, and a terminal that does not
        says nothing back. So the notification says what was sent rather than
        what was received, and the line count is there to be checked against
        what lands.
        """
        if not self.lines:
            # Unreachable through the pages, which draw no card without output;
            # guarded because this is a public method on a shared widget.
            self._view.notify(f"The {self._noun.lower()} log is empty", severity="warning")
            return
        text = "\n".join(self.lines)
        self._view.app.copy_to_clipboard(text)
        count = len(self.lines)
        self._view.notify(
            f"{self._noun} log copied ({count} line{'' if count == 1 else 's'})",
            severity="information",
        )

    def replay(self) -> None:
        """Write the remembered lines into the log widget the page just built."""
        if not self.lines:
            return
        try:
            log = self._view.query_one(f"#{self._log_id}", RichLog)
        except Exception:
            # The page drew no log card this time, which is its right.
            return
        for line in self.lines:
            log.write(line)

    # -- the worker ----------------------------------------------------------

    def _pump(self, stream: Stream) -> None:
        """Read the output on a worker thread. Not the event loop."""
        app = self._view.app
        for line in stream.lines():
            app.call_from_thread(self._append, line)
        app.call_from_thread(self._finished, stream)

    def _append(self, line: str) -> None:
        self.lines.append(line)
        try:
            self._view.query_one(f"#{self._log_id}", RichLog).write(line)
        except Exception:
            # Rebuilt or left between the line arriving and this running. The
            # line is in `lines` and `replay` puts it back.
            pass

    def _finished(self, stream: Stream) -> None:
        self._stream = None
        code = stream.returncode
        if stream.cancelled:
            # A cancelled process exits non-zero, so the return code alone
            # would report every cancellation as a failure.
            self._view.notify(f"{self._noun} cancelled", severity="warning")
        elif code == 0:
            self._view.notify(
                self._success or f"{self._noun} finished", severity="information"
            )
        else:
            self._view.notify(f"{self._noun} failed (exit {code})", severity="error")
        self._view.rebuild()
