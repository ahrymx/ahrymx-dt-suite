"""A flatpak that answers from a table, so the suite does not need one.

This machine has no flatpak and neither does CI's container, so a fake is
mandatory rather than convenient: a test that read the real tool would pass
with every parser broken, because every parser would be handed nothing.

`CannedFlatpak` substitutes the ONE method every read goes through -- `_run`,
the only place a subprocess is started -- plus the version probe. Everything
above it is the real code: the column parsers, the per-installation loop, the
metadata cache. Shaped after devpods' `tests/fake_podman.py`.

Keys are matched as the LONGEST prefix of the joined argument list (without
the leading `flatpak`), so a test replaces one answer by spelling its key in
full and inherits the rest.
"""

from __future__ import annotations

from collections.abc import Iterator
from pathlib import Path

from flatpaks.core.models import FlatpakState
from flatpaks.services.flatpak import FlatpakService, _Ran

FIXTURES = Path(__file__).parent / "fixtures"


def fixture(name: str) -> str:
    """One hand-written flatpak answer, as text. See fixtures/README.md."""
    return (FIXTURES / name).read_text(encoding="utf-8")


LIST_KEY = "list --app"
UPDATES_USER = "remote-ls --user --updates"
UPDATES_SYSTEM = "remote-ls --system --updates"

DEFAULT_RESPONSES: dict[str, str | _Ran] = {
    LIST_KEY: fixture("list.tsv"),
    "info --user --show-metadata org.mozilla.firefox": fixture("metadata-firefox"),
    "info --user --show-metadata com.example.Notes": fixture("metadata-notes"),
    "info --system --show-metadata org.gimp.GIMP": fixture("metadata-gimp"),
    "info --user --show-metadata app/org.mozilla.firefox": fixture("metadata-firefox"),
    "info --system --show-metadata runtime/org.freedesktop.Platform": fixture("metadata-platform"),
    UPDATES_USER: fixture("updates-user.tsv"),
    UPDATES_SYSTEM: fixture("updates-system.tsv"),
    "remote-info --user flathub app/org.mozilla.firefox": fixture("remote-info-firefox.txt"),
    "remote-info --user --show-metadata flathub app/org.mozilla.firefox": fixture(
        "remote-metadata-firefox"
    ),
    "remote-info --system flathub runtime/org.freedesktop.Platform": fixture(
        "remote-info-platform.txt"
    ),
    "remote-info --system --show-metadata flathub runtime/org.freedesktop.Platform": fixture(
        "remote-metadata-platform"
    ),
    "permission-show": "",
    "permission-show org.mozilla.firefox": fixture("permission-show-firefox.tsv"),
    "permission-set": "",
    "permission-remove": "",
}


def refused(stderr: str) -> _Ran:
    """An answer that is a failure, for a test to file under a key."""
    return _Ran(ok=False, stderr=stderr)


class CannedFlatpak(FlatpakService):
    """A FlatpakService whose commands are answered from a table."""

    def __init__(
        self,
        responses: dict[str, str | _Ran] | None = None,
        *,
        available: bool = True,
        version: str = "1.16.0",
    ) -> None:
        super().__init__()
        self.responses: dict[str, str | _Ran] = {**DEFAULT_RESPONSES, **(responses or {})}
        self.available = available
        self.version = version
        self.calls: list[list[str]] = []
        self.streamed: list[list[str]] = []

    def _probe(self) -> FlatpakState:
        if not self.available:
            return FlatpakState(available=False, reason="flatpak is not installed (apt install flatpak)")
        return FlatpakState(available=True, version=self.version)

    def _run(self, argv: list[str], timeout: float) -> _Ran:
        self.calls.append(list(argv))
        joined = " ".join(argv[1:])
        best = None
        for key in self.responses:
            if joined.startswith(key) and (best is None or len(key) > len(best)):
                best = key
        if best is None:
            return _Ran(ok=False, stderr=f"no canned answer for: {joined}")
        answer = self.responses[best]
        if isinstance(answer, _Ran):
            return answer
        return _Ran(ok=True, stdout=answer)

    def stream(self, argv: list[str]):
        self.streamed.append(list(argv))
        return StubStream(["Looking for updates…", "Updating 1/1…", "Changes complete."]), None


class StubStream:
    """A `Stream` stand-in: fixed lines and a return code."""

    def __init__(self, lines: list[str], returncode: int = 0) -> None:
        self._lines = lines
        self.returncode = returncode
        self.cancelled = False

    def lines(self) -> Iterator[str]:
        yield from self._lines

    def cancel(self) -> None:
        self.cancelled = True
