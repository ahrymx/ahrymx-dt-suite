"""Override files: read from both installations, written to the user's only.

Flatpak keeps them as one key file per app, named by the app id, plus one
called `global` that applies to every app:

* user: `$FLATPAK_USER_DIR` or `$XDG_DATA_HOME/flatpak`, then `overrides/`
* system: `$FLATPAK_SYSTEM_DIR` or `/var/lib/flatpak`, then `overrides/`

(`flatpak_get_user_base_dir_location` and `_system_default_base_dir_location`
in flatpak's `common/flatpak-dir.c`.)

**Writes go to the user directory only**, so root is never needed. A user
override applies to a system-installed app too, and it is the last layer, so
nothing a system override says is out of the user's reach.

The file is edited, not regenerated, through `core.keyfile`: `flatpak
override` cannot remove a single key (only `--reset`, which removes them all),
so the CLI cannot say "back to the app's default" for one permission. Every
write is atomic -- a temporary file beside the target, then `os.replace` -- and
the file it replaces is copied first to `$XDG_STATE_HOME/flatpaks/backups/`.
The backups are kept out of `overrides/` on purpose: that directory is
flatpak's, and a reader listing it should find only what flatpak reads.
"""

from __future__ import annotations

import os
import re
import tempfile
import time
from pathlib import Path

from flatpaks.core.context import Context, read_context, write_context
from flatpaks.core.effective import Layer, app_layers
from flatpaks.core.keyfile import KeyFile
from flatpaks.core.models import USER, InstalledApp, Outcome

GLOBAL = "global"

#: An app id is reverse-DNS: letters, digits, `_`, `-` and dots. Anything else
#: -- a slash above all -- would name a file outside `overrides/`.
_APP_ID = re.compile(r"^[A-Za-z0-9_-]+(\.[A-Za-z0-9_-]+)+$")


def user_base() -> Path:
    explicit = os.environ.get("FLATPAK_USER_DIR")
    if explicit:
        return Path(explicit)
    data = os.environ.get("XDG_DATA_HOME") or str(Path.home() / ".local" / "share")
    return Path(data) / "flatpak"


def system_base() -> Path:
    return Path(os.environ.get("FLATPAK_SYSTEM_DIR") or "/var/lib/flatpak")


def _backup_base() -> Path:
    state = os.environ.get("XDG_STATE_HOME") or str(Path.home() / ".local" / "state")
    return Path(state) / "flatpaks" / "backups"


def valid_name(name: str) -> bool:
    return name == GLOBAL or bool(_APP_ID.match(name))


class OverrideStore:
    """The override files of one machine."""

    def __init__(
        self,
        user_dir: Path | None = None,
        system_dir: Path | None = None,
        backup_dir: Path | None = None,
    ) -> None:
        self.user_dir = user_dir or user_base() / "overrides"
        self.system_dir = system_dir or system_base() / "overrides"
        self.backup_dir = backup_dir or _backup_base()

    # -- reading -------------------------------------------------------------

    def path(self, name: str, *, system: bool = False) -> Path:
        return (self.system_dir if system else self.user_dir) / name

    def text(self, name: str, *, system: bool = False) -> tuple[str, str | None]:
        """The file's text, `""` when there is none, and why it could not be read."""
        if not valid_name(name):
            return "", f"{name!r} is not an app id"
        try:
            return self.path(name, system=system).read_text(encoding="utf-8"), None
        except FileNotFoundError:
            return "", None
        except (OSError, UnicodeDecodeError) as error:
            return "", str(error)

    def context(self, name: str, *, system: bool = False) -> Context:
        text, _ = self.text(name, system=system)
        return read_context(KeyFile(text))

    def layers(self, app: InstalledApp, metadata: Context) -> list[Layer]:
        """Every layer `app` runs with, in flatpak's order."""
        return app_layers(
            metadata,
            system_install=app.installation != USER,
            system_global=self.context(GLOBAL, system=True),
            system_app=self.context(app.app_id, system=True),
            user_global=self.context(GLOBAL),
            user_app=self.context(app.app_id),
        )

    # -- writing -------------------------------------------------------------

    def _backup(self, target: Path) -> Path | None:
        if not target.exists():
            return None
        self.backup_dir.mkdir(parents=True, exist_ok=True)
        stamp = time.strftime("%Y%m%d-%H%M%S")
        backup = self.backup_dir / f"{target.name}.{stamp}"
        counter = 2
        while backup.exists():
            backup = self.backup_dir / f"{target.name}.{stamp}.{counter}"
            counter += 1
        backup.write_bytes(target.read_bytes())
        return backup

    def save(self, name: str, context: Context) -> Outcome:
        """Make the user override `name` say `context`, keeping everything else.

        A file left with no keys is removed rather than written empty: no file
        is how flatpak spells "no override", and it is what Reset leaves too.
        """
        if not valid_name(name):
            return Outcome(ok=False, message=f"{name!r} is not an app id")
        text, reason = self.text(name)
        if reason is not None:
            return Outcome(ok=False, message="could not read the override", detail=reason)
        keyfile = write_context(KeyFile(text), context)
        new_text = keyfile.dump()
        if new_text == text:
            return Outcome(ok=True, message="nothing to save")
        if keyfile.is_empty():
            return self.reset(name)
        target = self.path(name)
        try:
            target.parent.mkdir(parents=True, exist_ok=True)
            self._backup(target)
            fd, temp = tempfile.mkstemp(dir=target.parent, prefix=f".{name}.", suffix=".tmp")
            try:
                with os.fdopen(fd, "w", encoding="utf-8") as handle:
                    handle.write(new_text)
                os.replace(temp, target)
            except BaseException:
                Path(temp).unlink(missing_ok=True)
                raise
        except OSError as error:
            return Outcome(ok=False, message="could not save the override", detail=str(error))
        return Outcome(ok=True, message=f"saved {target}")

    def reset(self, name: str) -> Outcome:
        """Remove the user override `name`, after copying it to the backups."""
        if not valid_name(name):
            return Outcome(ok=False, message=f"{name!r} is not an app id")
        target = self.path(name)
        if not target.exists():
            return Outcome(ok=True, message="there is no override to remove")
        try:
            backup = self._backup(target)
            target.unlink()
        except OSError as error:
            return Outcome(ok=False, message="could not remove the override", detail=str(error))
        return Outcome(ok=True, message=f"removed {target} (copy in {backup})")
