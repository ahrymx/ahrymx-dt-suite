"""The one door out of devpods, for the one file devpods does not own.

Everywhere else the program owns a region of a file and re-renders it. The
Containerfile is the exception: the page's own editor refuses any save that
touches the generated block, and a file whose markers are not a single pair has
no block devpods can safely rewrite at all. So there has to be one control that
hands the whole file to something devpods does not control.

**It is `$EDITOR` in this terminal, not `xdg-open`.** devpods is a terminal
program, the editor its reader has already chosen is almost always a terminal
editor, and a desktop handler on a box with no desktop opens nothing and says
nothing -- the failure a headless `xdg-open` gives you is silence. So the TUI is
suspended, the editor runs in the terminal devpods was started from, and the
page rebuilds when it exits, because the file may be anything by then.

The command is resolved as a **reason rather than an exception**, the way every
read in `services/engine.py` is: `editor_command()` answers `(argv, reason)`, so
a box with no editor draws a button that says what is missing instead of raising
under a button press.

`run_editor` is the only place a child process is started, and it is the seam
the suite replaces -- `tests/conftest.py` patches it autouse. It has to be
patched rather than merely avoided: suspending is not supported under the
headless driver, and a test that reached it would get `SuspendNotSupported`
rather than an editor.
"""

from __future__ import annotations

import logging
import os
import shlex
import shutil
import subprocess
from pathlib import Path
from typing import Any

from devpods.core.models import Outcome

logger = logging.getLogger(__name__)

#: `$VISUAL` before `$EDITOR` is the POSIX convention: VISUAL is the full-screen
#: editor, EDITOR the line editor, and a file is a full-screen job.
_VARIABLES = ("VISUAL", "EDITOR")

#: Tried in order when neither variable is set. `sensible-editor` and `editor`
#: are Debian's own answers to this question -- they follow the alternatives
#: system, which is what the reader configured if they configured anything --
#: and the last two are the editors a Debian box has when nothing was chosen.
_FALLBACKS = ("sensible-editor", "editor", "nano", "vi")

_NOTHING = (
    "No editor found. Set $EDITOR, or install one (apt install nano), to edit "
    "this file outside devpods."
)


def editor_command() -> tuple[list[str], str | None]:
    """The editor to run, or the reason there is none.

    A variable is honoured as written, word-splitting included, because
    `EDITOR="code -w"` is a real and common setting. Only the first word has to
    exist: anything after it is that editor's own flags.

    `shlex.split` is also the whole of "is this variable set to anything": it
    answers `[]` for unset, for empty and for whitespace alike, so a separate
    strip-and-test said the same thing twice and no input could tell the two
    spellings apart.
    """
    for variable in _VARIABLES:
        argv = shlex.split(os.environ.get(variable) or "")
        if not argv:
            continue
        if shutil.which(argv[0]):
            return argv, None
        # Named, because the alternative is falling through to `nano` and
        # leaving somebody to wonder why their editor was ignored.
        return [], (
            f"${variable} is set to {argv[0]}, which is not on PATH. "
            "Correct it, or unset it to use the system editor."
        )
    for name in _FALLBACKS:
        # The name, not the path `which` answered with: `which` is the existence
        # check here, and running the plain name keeps this branch the same shape
        # as the one above, where a variable is honoured exactly as written.
        if shutil.which(name):
            return [name], None
    return [], _NOTHING


def editor_name() -> str | None:
    """What to call the editor on a button. None when there is not one."""
    argv, _ = editor_command()
    return Path(argv[0]).name if argv else None


def run_editor(app: Any, argv: list[str], path: Path) -> Outcome:
    """Suspend the interface and run the editor on `path`, here in the terminal.

    THE SEAM. Patched autouse by the suite; see the module docstring.
    """
    try:
        with app.suspend():
            completed = subprocess.run([*argv, str(path)], check=False)
    except Exception as error:  # a driver that cannot suspend, an argv that is not runnable
        logger.exception("could not run %s", argv)
        return Outcome(ok=False, message=f"{Path(argv[0]).name} could not be run: {error}")
    if completed.returncode != 0:
        # Reported rather than swallowed, and not treated as a failed write:
        # the editor may well have saved before exiting badly.
        return Outcome(
            ok=False,
            message=f"{Path(argv[0]).name} exited {completed.returncode}; the file was re-read.",
        )
    return Outcome(ok=True, message=f"{path.name} was opened in {Path(argv[0]).name}.")


def edit_file(app: Any, path: Path) -> Outcome:
    """Resolve an editor and hand it the file. Never raises."""
    argv, reason = editor_command()
    if reason is not None:
        return Outcome(ok=False, message=reason)
    return run_editor(app, argv, path)
