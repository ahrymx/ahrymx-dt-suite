"""Moving a file to the desktop trash, so taking it away can be undone.

The Agent page's Dropped files table is the one place devpods takes a file away
that it did not write -- whatever a session left in the drop is the only copy of
what it said -- so the verb is *trash*, not remove: the file goes where the
reader's file manager can put it back from.

**`gio trash` first.** It knows the per-volume `.Trash-<uid>` directories and
the desktop's own conventions, and a box with GLib has it. Without it, devpods
writes the freedesktop.org home trash itself: the file into
`$XDG_DATA_HOME/Trash/files/`, and a `.trashinfo` beside it in `info/` naming
where it came from and when, which is all a file manager needs to restore it.
The home trash is legal for a file on any volume (the spec prefers, and does not
require, the per-volume one), and `shutil.move` copies across a device boundary.

Never raises: an `Outcome` either way, as every act in `services/` answers.
"""

from __future__ import annotations

import logging
import os
import shutil
import subprocess
from datetime import datetime
from pathlib import Path
from urllib.parse import quote

from devpods.core.models import Outcome

logger = logging.getLogger(__name__)


def home_trash() -> Path:
    """`$XDG_DATA_HOME/Trash`, or `~/.local/share/Trash`."""
    base = os.environ.get("XDG_DATA_HOME") or str(Path.home() / ".local" / "share")
    return Path(base) / "Trash"


def trash(path: Path) -> Outcome:
    """Put `path` in the trash. `gio` when it is installed, the spec when not."""
    if not path.exists() and not path.is_symlink():
        return Outcome(ok=False, message=f"{path.name} is not there any more")
    gio = shutil.which("gio")
    if gio:
        try:
            completed = subprocess.run(
                [gio, "trash", str(path)], check=False, capture_output=True, text=True
            )
        except OSError as error:
            return Outcome(ok=False, message=f"gio could not be run: {error}")
        if completed.returncode != 0:
            return Outcome(
                ok=False,
                message=f"could not trash {path.name}",
                detail=(completed.stderr or "").strip(),
            )
        return Outcome(ok=True, message=f"{path.name} is in the trash")
    return _home_trash(path)


def _home_trash(path: Path) -> Outcome:
    """The freedesktop.org home trash, written by hand."""
    trash_dir = home_trash()
    files, info = trash_dir / "files", trash_dir / "info"
    try:
        files.mkdir(parents=True, exist_ok=True)
        info.mkdir(parents=True, exist_ok=True)
        name = _free_name(files, info, path.name)
        # The info file first, made exclusively: it is what reserves the name,
        # and a trashed file with no info file is one nothing can restore.
        record = info / f"{name}.trashinfo"
        with record.open("x", encoding="utf-8") as handle:
            handle.write(
                "[Trash Info]\n"
                f"Path={quote(str(path.absolute()))}\n"
                f"DeletionDate={datetime.now().strftime('%Y-%m-%dT%H:%M:%S')}\n"
            )
        try:
            shutil.move(str(path), str(files / name))
        except OSError:
            record.unlink(missing_ok=True)
            raise
    except OSError as error:
        logger.warning("could not trash %s: %s", path, error)
        return Outcome(ok=False, message=f"could not trash {path.name}", detail=str(error))
    return Outcome(ok=True, message=f"{path.name} is in the trash")


def _free_name(files: Path, info: Path, name: str) -> str:
    """`name`, or `name.2`, `name.3`... -- whichever neither directory holds."""
    candidate, number = name, 1
    while (files / candidate).exists() or (info / f"{candidate}.trashinfo").exists():
        number += 1
        candidate = f"{name}.{number}"
    return candidate
