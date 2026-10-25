"""A podman that answers from a table, so the suite does not need one.

Neither this machine nor CI's `debian:trixie-slim` has podman, which makes a
fake mandatory rather than convenient: a test that read the real engine would
pass with every parser broken, because every parser would be handed nothing.

`CannedPodman` substitutes the ONE method every read goes through -- `_run`,
which is the only place a subprocess is started. Everything above it is the
real code: `_read_images`, `_read_disk_usage`, `_read_search`, the `_bytes_from`
size reader, the `(value, reason)` pairs. That is the point of overriding there
and not higher up; a fake `images()` would test the fake.

`StubStream` stands in for a `podman build`: a fixed list of lines and a
returncode, iterated the way `Stream.lines` is.

There is deliberately no fake for the statistics page. Everything it reads --
`podman images`, `podman ps -a`, `podman stats` -- goes through `_run`, so
`CannedPodman` answers all three from the table and the real parsers do the
work. `stop` goes through `_run` too, which is why a test asserts on `calls`
rather than on a recorder: the argv podman would have been given is the thing
worth pinning.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Iterator

from devpods.core.models import EngineState, Outcome
from devpods.services.engine import PodmanService, _Ran

FIXTURES = Path(__file__).parent / "fixtures"


def fixture(name: str) -> str:
    """One hand-written podman document, as text. See fixtures/README.md."""
    return (FIXTURES / name).read_text(encoding="utf-8")


def fixture_json(name: str) -> object:
    return json.loads(fixture(name))


#: The one key a test must spell in full to replace. Keys are matched as the
#: LONGEST prefix, so a response filed under `"stats"` loses to the default
#: below and the fixture answers instead -- a test that looked like it was
#: pinning a refusal while reading the happy path. Four of them did, once.
STATS_KEY = "stats --no-stream --format json"

#: What a `CannedPodman` answers unless told otherwise. Keys are matched as a
#: prefix of the joined argument list, so `image exists` covers any reference.
DEFAULT_RESPONSES: dict[str, str] = {
    "images --format json": fixture("images.json"),
    "ps -a --format json": fixture("containers.json"),
    "system df --format json": fixture("system-df.json"),
    "search --format json": fixture("search.json"),
    "image inspect": fixture("image-inspect.json"),
    # One row, because `podman stats` reports running containers only and the
    # second container in `containers.json` has exited.
    STATS_KEY: fixture("stats.json"),
    "image exists": "",
}


class CannedPodman(PodmanService):
    """A PodmanService whose commands are answered from a table."""

    def __init__(
        self,
        responses: dict[str, str | _Ran] | None = None,
        *,
        available: bool = True,
        version: str = "5.4.1",
        rootless: bool = True,
        unavailable_reason: str | None = None,
        images_built: tuple[str, ...] | None = None,
    ) -> None:
        super().__init__()
        self.responses: dict[str, str | _Ran] = {**DEFAULT_RESPONSES, **(responses or {})}
        self.calls: list[list[str]] = []
        self._available = available
        self._version = version
        self._rootless = rootless
        self._reason = unavailable_reason or (
            None if available else "podman is not installed (apt install podman)"
        )
        # None means "every image exists", which is what a page that is not
        # about building wants. A tuple means exactly those.
        self._images_built = images_built
        # `seed_home` is the second method that cannot be faked at `_run`: it
        # starts a container with `subprocess.run` directly, the way `stream`
        # starts one with `Popen`, so overriding `_run` would not catch it and
        # a test that pressed Seed would copy a real image's home onto this
        # machine. Recorded here and answered ok; a test that wants the failure
        # path assigns `seed_result`.
        self.seeds: list[list[str]] = []
        self.seed_result: Outcome | None = None

    # The probe is replaced rather than answered, because `_load_state` reads
    # `shutil.which` before it runs any command and there is no podman to find.
    def _load_state(self) -> None:
        self._state = EngineState(
            available=self._available,
            version=self._version if self._available else "",
            rootless=self._rootless and self._available,
            unavailable_reason=self._reason,
        )

    def _run(self, args: list[str], timeout: float) -> _Ran:
        self.calls.append(list(args))
        joined = " ".join(args)

        if args[:2] == ["image", "exists"] and self._images_built is not None:
            reference = args[2] if len(args) > 2 else ""
            if reference in self._images_built:
                return _Ran(ok=True)
            return _Ran(ok=False, reason=f"{reference}: image not known")

        # Longest prefix wins, not the first one declared: `image inspect` and
        # `image inspect --format {{.Id}}` are both prefixes of the same call,
        # and insertion order would answer the inspect fixture to a format query.
        for prefix in sorted(self.responses, key=len, reverse=True):
            if joined.startswith(prefix):
                answer = self.responses[prefix]
                if isinstance(answer, _Ran):
                    return answer
                return _Ran(ok=True, stdout=answer)
        return _Ran(ok=False, reason=f"no canned answer for `podman {joined}`")


    def seed_home(self, argv: list[str]) -> Outcome:
        self.seeds.append(list(argv))
        if self.seed_result is not None:
            return self.seed_result
        return Outcome(ok=True, message="copied the image's home")


class StubStream:
    """A finished `podman build`, read the way a real one is."""

    def __init__(self, lines: list[str], returncode: int = 0) -> None:
        self._lines = list(lines)
        self.returncode = returncode
        self.cancelled = False
        self.cancel_calls = 0

    def lines(self) -> Iterator[str]:
        yield from self._lines

    def cancel(self) -> None:
        self.cancel_calls += 1
        self.cancelled = True


class StreamingPodman(CannedPodman):
    """A CannedPodman whose builds succeed without a process.

    `stream()` is the one method that cannot be faked at `_run`: it starts a
    `Popen` and hands back a live handle. `shutil.which` would refuse here long
    before the fixture mattered.
    """

    def __init__(self, *args: object, build_lines: list[str] | None = None,
                 build_returncode: int = 0, **kwargs: object) -> None:
        super().__init__(*args, **kwargs)  # type: ignore[arg-type]
        self._build_lines = build_lines or ["STEP 1/2: FROM debian:trixie-slim", "COMMIT"]
        self._build_returncode = build_returncode
        self.streamed: list[list[str]] = []
        self.last_stream: StubStream | None = None

    def stream(self, argv: list[str]) -> tuple[StubStream | None, str | None]:
        self.streamed.append(list(argv))
        self.last_stream = StubStream(self._build_lines, self._build_returncode)
        return self.last_stream, None


class RefusingPodman(CannedPodman):
    """A podman that will not start a build, the way a missing binary does not."""

    def stream(self, argv: list[str]) -> tuple[None, str]:
        return None, f"{argv[0]} is not installed"
