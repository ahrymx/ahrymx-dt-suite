"""flatpak, asked questions and told to update. The one subprocess door.

Written in devpods' engine style (`home/ahrymx.devpods/devpods/services/engine.py`):
`shutil.which` first, so a missing flatpak is a *named reason* on the page and
not an exception; one timeout per command shape; every call
`subprocess.run(capture_output=True, text=True, timeout=..., check=False)`;
stderr kept verbatim; reads return `(value, reason)`.

The column lists are flatpak's own (`app/flatpak-builtins-list.c` and
`-remote-ls.c`). Not `--json`: it is newer than the flatpak some distributions
still ship, and the tab-separated table that `--columns` prints when stdout is
not a terminal has been stable since 1.2.

**What is cached, and for how long.** Everything a page reads goes through
`_state`, a `LazyState`, and the base view forgets it before each rebuild. So a
page reads `flatpak list` once per rebuild however many times it asks, and the
metadata of an app it has already asked about is not read twice in one draw --
which matters on the Overview, which asks about every app.
"""

from __future__ import annotations

import shutil
import subprocess
from collections.abc import Iterator

from pydantic import BaseModel

from flatpaks.core.models import (
    SYSTEM,
    USER,
    FlatpakState,
    InstalledApp,
    RemoteInfo,
    Update,
)
from flatpaks.core.portals import NOT_SET, PORTAL_MAP, Portal, PortalState, parse_permissions
from flatpaks.services.lazy import LazyState

FLATPAK = "flatpak"

_VERSION_TIMEOUT = 10.0
_LIST_TIMEOUT = 30.0
_INFO_TIMEOUT = 15.0
#: Both of these cross the network to the remote's summary.
_REMOTE_TIMEOUT = 60.0

_MISSING = f"{FLATPAK} is not installed (apt install flatpak)"

_LIST_COLUMNS = ("application", "name", "version", "branch", "arch", "origin", "installation", "ref")
_UPDATE_COLUMNS = ("application", "name", "version", "branch", "arch", "origin", "ref", "download-size")


def installation_flag(installation: str) -> str:
    """The option that names one installation to flatpak."""
    if installation == USER:
        return "--user"
    if installation == SYSTEM:
        return "--system"
    return f"--installation={installation}"


def _rows(stdout: str, columns: tuple[str, ...]) -> list[dict[str, str]]:
    rows = []
    for line in stdout.splitlines():
        if not line.strip():
            continue
        cells = line.split("\t")
        cells += [""] * (len(columns) - len(cells))
        rows.append({name: cells[i].strip() for i, name in enumerate(columns)})
    return rows


def parse_apps(stdout: str) -> list[InstalledApp]:
    apps = []
    for row in _rows(stdout, _LIST_COLUMNS):
        if not row["application"]:
            continue
        apps.append(
            InstalledApp(
                app_id=row["application"],
                name=row["name"],
                version=row["version"],
                branch=row["branch"],
                arch=row["arch"],
                origin=row["origin"],
                installation=row["installation"] or USER,
                ref=row["ref"],
            )
        )
    return sorted(apps, key=lambda a: (a.installation != USER, a.label.lower()))


def parse_updates(stdout: str, installation: str) -> list[Update]:
    updates = []
    for row in _rows(stdout, _UPDATE_COLUMNS):
        if not row["application"]:
            continue
        updates.append(
            Update(
                app_id=row["application"],
                name=row["name"],
                version=row["version"],
                branch=row["branch"],
                arch=row["arch"],
                origin=row["origin"],
                installation=installation,
                ref=row["ref"],
                download_size=row["download-size"],
            )
        )
    return updates


def parse_remote_info(stdout: str) -> RemoteInfo:
    """The `Key: value` lines. The title line above them has no colon-key."""
    fields: dict[str, str] = {}
    for line in stdout.splitlines():
        key, sep, value = line.strip().partition(": ")
        if sep and key and " " not in key:
            fields[key] = value.strip()
    return RemoteInfo(fields=fields)


class Stream:
    """A running flatpak command, read a line at a time.

    Copied from devpods' `Stream`. Owns the process so that cancelling means
    terminating it: a worker that just stopped reading would leave the update
    running with nowhere to print.
    """

    def __init__(self, process: subprocess.Popen[str]) -> None:
        self._process = process
        self._cancelled = False

    def lines(self) -> Iterator[str]:
        stdout = self._process.stdout
        if stdout is not None:
            for line in stdout:
                yield line.rstrip("\n")
        self._process.wait()

    def cancel(self) -> None:
        self._cancelled = True
        if self._process.poll() is None:
            self._process.terminate()
            try:
                self._process.wait(timeout=10)
            except subprocess.TimeoutExpired:
                self._process.kill()

    @property
    def cancelled(self) -> bool:
        return self._cancelled

    @property
    def returncode(self) -> int | None:
        return self._process.returncode


class _Ran(BaseModel):
    ok: bool
    stdout: str = ""
    stderr: str = ""


class _Reading(BaseModel):
    """What one rebuild has asked so far."""

    state: FlatpakState = FlatpakState()
    apps: list[InstalledApp] | None = None
    apps_reason: str | None = None
    metadata: dict[str, tuple[str | None, str | None]] = {}


class FlatpakService:
    """Every question this package asks flatpak."""

    _state = LazyState()

    def __init__(self) -> None:
        self._state = _Reading()

    def _load_state(self) -> None:
        self._state = _Reading(state=self._probe())

    # -- plumbing ------------------------------------------------------------

    def _run(self, argv: list[str], timeout: float) -> _Ran:
        try:
            done = subprocess.run(
                argv, capture_output=True, text=True, timeout=timeout, check=False
            )
        except FileNotFoundError:
            return _Ran(ok=False, stderr=_MISSING)
        except subprocess.TimeoutExpired:
            return _Ran(ok=False, stderr=f"{' '.join(argv[:3])} took longer than {timeout:.0f}s")
        except OSError as error:
            return _Ran(ok=False, stderr=str(error))
        return _Ran(ok=done.returncode == 0, stdout=done.stdout, stderr=done.stderr.strip())

    def _probe(self) -> FlatpakState:
        if shutil.which(FLATPAK) is None:
            return FlatpakState(available=False, reason=_MISSING)
        ran = self._run([FLATPAK, "--version"], _VERSION_TIMEOUT)
        if not ran.ok:
            return FlatpakState(available=False, reason=ran.stderr or "flatpak --version failed")
        # "Flatpak 1.16.0"
        version = ran.stdout.strip().split()[-1] if ran.stdout.strip() else ""
        return FlatpakState(available=True, version=version)

    # -- reads ---------------------------------------------------------------

    def get_state(self) -> FlatpakState:
        return self._state.state

    def apps(self) -> tuple[list[InstalledApp], str | None]:
        """Installed applications, user ones first. Runtimes are not apps."""
        reading = self._state
        if not reading.state.available:
            return [], reading.state.reason
        if reading.apps is None:
            ran = self._run(
                [FLATPAK, "list", "--app", f"--columns={','.join(_LIST_COLUMNS)}"],
                _LIST_TIMEOUT,
            )
            if ran.ok:
                reading.apps, reading.apps_reason = parse_apps(ran.stdout), None
            else:
                reading.apps, reading.apps_reason = [], ran.stderr or "flatpak list failed"
        return list(reading.apps), reading.apps_reason

    def find(self, key: str | None) -> InstalledApp | None:
        if not key:
            return None
        apps, _ = self.apps()
        return next((a for a in apps if a.key == key), None)

    def metadata(self, app: InstalledApp) -> tuple[str | None, str | None]:
        """The installed `metadata` key file of `app`, as text."""
        reading = self._state
        if not reading.state.available:
            return None, reading.state.reason
        if app.key not in reading.metadata:
            ran = self._run(
                [FLATPAK, "info", installation_flag(app.installation), "--show-metadata", app.app_id],
                _INFO_TIMEOUT,
            )
            reading.metadata[app.key] = (
                (ran.stdout, None) if ran.ok else (None, ran.stderr or "flatpak info failed")
            )
        return reading.metadata[app.key]

    def updates(self) -> tuple[list[Update], str | None]:
        """Pending updates in the user and system installations.

        Asked per installation because `remote-ls` has no installation column.
        One that fails does not hide the other: the reasons are joined.
        """
        reading = self._state
        if not reading.state.available:
            return [], reading.state.reason
        found: list[Update] = []
        reasons: list[str] = []
        for installation in (USER, SYSTEM):
            ran = self._run(
                [
                    FLATPAK, "remote-ls", installation_flag(installation), "--updates",
                    f"--columns={','.join(_UPDATE_COLUMNS)}",
                ],
                _REMOTE_TIMEOUT,
            )
            if ran.ok:
                found += parse_updates(ran.stdout, installation)
            else:
                reasons.append(f"{installation}: {ran.stderr or 'remote-ls failed'}")
        return found, "; ".join(reasons) or None

    def remote_info(self, update: Update) -> tuple[RemoteInfo | None, str | None]:
        ran = self._run(
            [FLATPAK, "remote-info", installation_flag(update.installation), update.origin, update.ref],
            _REMOTE_TIMEOUT,
        )
        if not ran.ok:
            return None, ran.stderr or "flatpak remote-info failed"
        return parse_remote_info(ran.stdout), None

    def remote_metadata(self, update: Update) -> tuple[str | None, str | None]:
        """The metadata the update would install, for the permission diff."""
        ran = self._run(
            [
                FLATPAK, "remote-info", installation_flag(update.installation),
                "--show-metadata", update.origin, update.ref,
            ],
            _REMOTE_TIMEOUT,
        )
        if not ran.ok:
            return None, ran.stderr or "flatpak remote-info failed"
        return ran.stdout, None

    def installed_metadata(self, update: Update) -> tuple[str | None, str | None]:
        """The metadata of what `update` replaces, by ref, runtimes included."""
        ran = self._run(
            [FLATPAK, "info", installation_flag(update.installation), "--show-metadata", update.ref],
            _INFO_TIMEOUT,
        )
        if not ran.ok:
            return None, ran.stderr or "flatpak info failed"
        return ran.stdout, None

    def portals(self, app: InstalledApp) -> tuple[PortalState, str | None]:
        """`app`'s answers in the permission store, read on the session bus."""
        empty = parse_permissions("", app.app_id)
        if not self._state.state.available:
            return empty, self._state.state.reason
        ran = self._run([FLATPAK, "permission-show", app.app_id], _INFO_TIMEOUT)
        if not ran.ok:
            return empty, ran.stderr or "flatpak permission-show failed"
        return parse_permissions(ran.stdout, app.app_id), None

    # -- acts ----------------------------------------------------------------

    @staticmethod
    def portal_argv(app_id: str, portal: Portal, word: str) -> list[str]:
        """Set a portal's answer, or remove it when `word` is `NOT_SET`."""
        if word == NOT_SET:
            return [FLATPAK, "permission-remove", portal.table, portal.id, app_id]
        return [FLATPAK, "permission-set", portal.table, portal.id, app_id, *portal.perms_of(word)]

    def set_portals(self, app_id: str, words: dict[str, str]) -> list[str]:
        """Write each portal answer in `words`. Returns the failures, one line each."""
        failures = []
        for key, word in words.items():
            portal = PORTAL_MAP[key]
            ran = self._run(self.portal_argv(app_id, portal, word), _INFO_TIMEOUT)
            if not ran.ok:
                failures.append(f"{portal.label}: {ran.stderr or 'failed'}")
        return failures


    @staticmethod
    def update_argv(installation: str, refs: list[str]) -> list[str]:
        """`flatpak update` for some refs, or all of one installation's if none.

        `--noninteractive` because the log card cannot answer a prompt. A
        system update may still ask polkit for a password; that is flatpak's
        own dialog, outside the terminal.
        """
        return [FLATPAK, "update", installation_flag(installation), "-y", "--noninteractive", *refs]

    def stream(self, argv: list[str]) -> tuple[Stream | None, str | None]:
        if shutil.which(argv[0]) is None:
            return None, _MISSING
        try:
            process = subprocess.Popen(
                argv,
                stdout=subprocess.PIPE,
                stderr=subprocess.STDOUT,
                stdin=subprocess.DEVNULL,
                text=True,
                bufsize=1,
            )
        except OSError as error:
            return None, str(error)
        return Stream(process), None
