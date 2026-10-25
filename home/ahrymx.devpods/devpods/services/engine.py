"""Rootless podman, asked questions and told to do things.

Written in this repo's service style: `shutil.which` first, so a missing podman
becomes a *named reason* on the page rather than an exception; one module-level
timeout per command shape; every call
`subprocess.run(capture_output=True, text=True, timeout=…, check=False)`; stderr
kept verbatim, because a podman refusal names what it refused and editing that
helps nobody; reads returning `(value, reason)` and acts returning `Outcome`.

Podman only, on purpose. There is no docker code path, and no engine registry:
the environment devpods manages is rootless podman with `--userns=keep-id` and
SELinux labels, and an abstraction over two engines would have to be tested
against one of them.

ONE DEPARTURE FROM THE HOUSE PATTERN, and it is deliberate. settuings has no
workers, no timers and no reactives anywhere, because every read it makes costs
milliseconds and a deferred read on open is enough. A `podman build` costs
minutes. Blocking the event loop for that long does not just freeze the
interface, it makes the log you are streaming unreadable -- which is the whole
reason to stream it. So `stream()` hands back a live process and `Stream.lines`
is iterated from a thread worker (see `devpods/ui/widgets/build_log.py`), with
`App.call_from_thread` putting each line on the screen. Build and pull are the
only two commands that go through it; everything else here is synchronous.
"""

from __future__ import annotations

import json
import re
import shutil
import subprocess
from collections.abc import Iterator
from datetime import datetime, timezone

from pydantic import BaseModel

from devpods.core.models import (
    ContainerInfo,
    ContainerStats,
    DiskUsage,
    EngineState,
    LocalImage,
    Outcome,
    RegistryHit,
)
from devpods.services.lazy import LazyState

ENGINE = "podman"

#: One per command shape, because they are not alike: `info` is local and
#: instant, a registry search crosses the network, and a prune can walk a lot of
#: layers before it answers.
_INFO_TIMEOUT = 10.0
_LIST_TIMEOUT = 15.0
_INSPECT_TIMEOUT = 15.0
_DF_TIMEOUT = 30.0
_SEARCH_TIMEOUT = 30.0
#: `podman stats --no-stream` still takes a cgroup sample before it answers, so
#: it is slower than any other local read here and gets its own figure rather
#: than borrowing the list timeout.
_STATS_TIMEOUT = 20.0
_PRUNE_TIMEOUT = 300.0
#: Seeding a home is a container start plus a copy of a few small files, so
#: the figure is for the start: pulling is not possible here (the image is
#: checked for first) but a cold overlay mount is not instant.
_SEED_TIMEOUT = 120.0

_MISSING = (
    f"{ENGINE} is not installed (apt install podman)"
)

#: `podman system df` reports sizes as ints in recent versions and as humanised
#: strings in older ones ("1.7GB", "340MB (20%)"). Both are read.
_SIZE = re.compile(r"^\s*([0-9]*\.?[0-9]+)\s*([kKmMgGtT]?)i?[bB]?")
_UNITS = {"": 1, "k": 1000, "m": 1000**2, "g": 1000**3, "t": 1000**4}


def _bytes_from(value: object) -> int:
    """A size that may arrive as an int or as `"1.7GB (20%)"`."""
    if isinstance(value, bool):
        return 0
    if isinstance(value, (int, float)):
        return int(value)
    if not isinstance(value, str):
        return 0
    match = _SIZE.match(value)
    if not match:
        return 0
    return int(float(match.group(1)) * _UNITS.get(match.group(2).lower(), 1))


def _count(value: object) -> int:
    """A count, which podman gives as an int and nothing else."""
    if isinstance(value, bool) or not isinstance(value, int):
        return 0
    return value


def _when(value: object) -> datetime | None:
    """A creation time, as unix seconds or as an RFC 3339 string."""
    if isinstance(value, bool) or value in (None, ""):
        return None
    if isinstance(value, (int, float)):
        return datetime.fromtimestamp(float(value), tz=timezone.utc)
    if isinstance(value, str):
        try:
            return datetime.fromisoformat(value.replace("Z", "+00:00"))
        except ValueError:
            return None
    return None


def _first(entry: dict, *keys: str) -> object:
    """The first of `keys` the document carries a value under.

    `podman stats` has two documented shapes and they do not share a key:
    the CLI writes `{"cpu_percent": "0.23%"}` and the API struct behind it
    gives `{"CPU": 0.23}`. Asking for one and defaulting to the other with
    `entry.get(a, entry.get(b))` answers `None` for a document that holds the
    first key empty, which is the shape a container with no cgroup produces.
    """
    for key in keys:
        value = entry.get(key)
        if value not in (None, ""):
            return value
    return None


def _opt_bytes(value: object) -> int | None:
    """A size, or None when there is no figure in it at all.

    The optional sibling of `_bytes_from`, and the distinction is the point:
    that one answers 0 for anything it cannot read, which is right for a disk
    usage row that must total, and wrong for a container statistic where 0 B of
    network traffic is a true reading and `--` is not.
    """
    if value is None or isinstance(value, bool):
        return None
    if isinstance(value, (int, float)):
        return int(value)
    if not isinstance(value, str) or not _SIZE.match(value.strip()):
        return None
    return _bytes_from(value.strip())


def _opt_percent(value: object) -> float | None:
    """A percentage, written `"0.23%"` by the CLI and given as 0.23 by the API."""
    if value is None or isinstance(value, bool):
        return None
    if isinstance(value, (int, float)):
        return float(value)
    if not isinstance(value, str):
        return None
    try:
        return float(value.strip().rstrip("%").strip())
    except ValueError:
        return None


def _opt_count(value: object) -> int | None:
    """A count, which the CLI writes as a string and the API as an int."""
    if value is None or isinstance(value, bool):
        return None
    if isinstance(value, (int, float)):
        return int(value)
    if not isinstance(value, str):
        return None
    try:
        return int(value.strip())
    except ValueError:
        return None


def _split_pair(value: object) -> tuple[int | None, int | None]:
    """`"310MB / 31.2GB"` as two sizes: podman pairs every figure this way.

    Memory used and its limit, bytes in and bytes out, blocks read and written
    are all one string with a slash in it. A document that gives them as
    separate numeric fields has no string to split, so this answers
    `(None, None)` and the caller asks for those fields instead.
    """
    if not isinstance(value, str) or "/" not in value:
        return None, None
    left, _, right = value.partition("/")
    return _opt_bytes(left), _opt_bytes(right)


def _stats_row(entry: dict) -> ContainerStats:
    """One `podman stats` row, from whichever of the two shapes it arrived in."""
    mem_used, mem_limit = _split_pair(_first(entry, "mem_usage", "MemUsage"))
    net_in, net_out = _split_pair(_first(entry, "net_io", "NetIO"))
    block_in, block_out = _split_pair(_first(entry, "block_io", "BlockIO"))
    return ContainerStats(
        id=str(_first(entry, "id", "ID", "ContainerID") or ""),
        name=str(_first(entry, "name", "Name") or ""),
        cpu_percent=_opt_percent(_first(entry, "cpu_percent", "CPU", "CPUPerc")),
        mem_bytes=mem_used if mem_used is not None else _opt_bytes(entry.get("MemUsage")),
        mem_limit=mem_limit if mem_limit is not None else _opt_bytes(entry.get("MemLimit")),
        mem_percent=_opt_percent(_first(entry, "mem_percent", "MemPerc")),
        net_in=net_in if net_in is not None else _opt_bytes(entry.get("NetInput")),
        net_out=net_out if net_out is not None else _opt_bytes(entry.get("NetOutput")),
        block_in=block_in if block_in is not None else _opt_bytes(entry.get("BlockInput")),
        block_out=block_out if block_out is not None else _opt_bytes(entry.get("BlockOutput")),
        pids=_opt_count(_first(entry, "pids", "PIDs", "PIDS")),
    )


class Stream:
    """A running podman command, read a line at a time.

    Owns the process so that cancelling means terminating it: a worker that just
    stopped reading would leave a `podman build` running with nowhere to print.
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
    """One finished command. Internal; what every read here is built on."""

    ok: bool
    stdout: str = ""
    reason: str | None = None


class PodmanService:
    """Everything devpods asks of the container engine."""

    _state = LazyState()

    def __init__(self) -> None:
        self._state = EngineState()

    # -- the probe -----------------------------------------------------------

    def _load_state(self) -> None:
        if shutil.which(ENGINE) is None:
            self._state = EngineState(available=False, unavailable_reason=_MISSING)
            return
        ran = self._run(["info", "--format", "json"], _INFO_TIMEOUT)
        if not ran.ok:
            self._state = EngineState(available=False, unavailable_reason=ran.reason)
            return
        try:
            info = json.loads(ran.stdout or "{}")
        except json.JSONDecodeError as error:
            self._state = EngineState(
                available=False,
                unavailable_reason=f"{ENGINE} info could not be read: {error}",
            )
            return
        version = ((info.get("version") or {}).get("Version")) or ""
        rootless = bool(((info.get("host") or {}).get("security") or {}).get("rootless"))
        self._state = EngineState(available=True, version=str(version), rootless=rootless)

    def get_state(self) -> EngineState:
        return self._state

    @property
    def available(self) -> bool:
        return self._state.available

    @property
    def unavailable_reason(self) -> str | None:
        return self._state.unavailable_reason

    # -- the one way a command is run ----------------------------------------

    def _run(self, args: list[str], timeout: float) -> _Ran:
        """`podman <args>`, with every failure turned into a reason."""
        if shutil.which(ENGINE) is None:
            return _Ran(ok=False, reason=_MISSING)
        argv = [ENGINE, *args]
        try:
            result = subprocess.run(
                argv, capture_output=True, text=True, timeout=timeout, check=False
            )
        except subprocess.TimeoutExpired:
            return _Ran(
                ok=False,
                reason=f"`{' '.join(argv)}` did not finish within {timeout:.0f}s",
            )
        except (OSError, subprocess.SubprocessError) as error:
            return _Ran(ok=False, reason=f"`{' '.join(argv)}` could not be run: {error}")
        if result.returncode != 0:
            detail = (result.stderr or "").strip() or f"exit {result.returncode}"
            return _Ran(ok=False, reason=detail)
        return _Ran(ok=True, stdout=result.stdout)

    def _read_json(self, args: list[str], timeout: float) -> tuple[object, str | None]:
        ran = self._run(args, timeout)
        if not ran.ok:
            return None, ran.reason
        text = (ran.stdout or "").strip()
        if not text:
            return [], None
        try:
            return json.loads(text), None
        except json.JSONDecodeError as error:
            return None, f"`podman {' '.join(args)}` returned unreadable JSON: {error}"

    # -- reads ---------------------------------------------------------------

    def images(self) -> tuple[list[LocalImage], str | None]:
        """Every local image. `used_by` is filled in by the caller that knows."""
        data, reason = self._read_images()
        if reason is not None:
            return [], reason
        return data, None

    def _read_images(self) -> tuple[list[LocalImage], str | None]:
        raw, reason = self._read_json(["images", "--format", "json"], _LIST_TIMEOUT)
        if reason is not None or not isinstance(raw, list):
            return [], reason or "podman images returned something that is not a list"

        images: list[LocalImage] = []
        for entry in raw:
            if not isinstance(entry, dict):
                continue
            names = entry.get("Names") or []
            repository = str(entry.get("Repository") or "")
            tag = str(entry.get("Tag") or "")
            if not repository and isinstance(names, list) and names:
                repository, _, tag = str(names[0]).rpartition(":")
                if not repository:  # a name with no tag at all
                    repository, tag = str(names[0]), ""
            dangling = bool(entry.get("Dangling")) or not repository
            images.append(
                LocalImage(
                    id=str(entry.get("Id") or entry.get("ID") or ""),
                    repository=repository,
                    tag=tag,
                    size=_bytes_from(entry.get("Size")),
                    created=_when(entry.get("Created") or entry.get("CreatedAt")),
                    dangling=dangling,
                )
            )
        return images, None

    def containers(self) -> tuple[list[ContainerInfo], str | None]:
        return self._read_containers()

    def _read_containers(self) -> tuple[list[ContainerInfo], str | None]:
        raw, reason = self._read_json(["ps", "-a", "--format", "json"], _LIST_TIMEOUT)
        if reason is not None or not isinstance(raw, list):
            return [], reason or "podman ps returned something that is not a list"

        out: list[ContainerInfo] = []
        for entry in raw:
            if not isinstance(entry, dict):
                continue
            names = entry.get("Names") or []
            name = str(names[0]) if isinstance(names, list) and names else str(names or "")
            state = str(entry.get("State") or "")
            out.append(
                ContainerInfo(
                    id=str(entry.get("Id") or entry.get("ID") or ""),
                    name=name,
                    image=str(entry.get("Image") or ""),
                    image_id=str(entry.get("ImageID") or entry.get("ImageId") or ""),
                    running=state.lower() == "running",
                    status=str(entry.get("Status") or state),
                )
            )
        return out, None

    def image_id(self, reference: str) -> tuple[str, str | None]:
        """The id behind a reference, which is how a superseded image is spotted."""
        ran = self._run(
            ["image", "inspect", "--format", "{{.Id}}", reference], _INSPECT_TIMEOUT
        )
        if not ran.ok:
            return "", ran.reason
        return (ran.stdout or "").strip(), None

    def image_digest(self, reference: str) -> tuple[str, str | None]:
        """The local image's own digest, for comparing against a registry."""
        ran = self._run(
            ["image", "inspect", "--format", "{{.Digest}}", reference], _INSPECT_TIMEOUT
        )
        if not ran.ok:
            return "", ran.reason
        return (ran.stdout or "").strip(), None

    def image_exists(self, reference: str) -> bool:
        return self._run(["image", "exists", reference], _INSPECT_TIMEOUT).ok

    def inspect_image(self, reference: str) -> tuple[dict, str | None]:
        raw, reason = self._read_json(["image", "inspect", reference], _INSPECT_TIMEOUT)
        if reason is not None:
            return {}, reason
        if isinstance(raw, list) and raw and isinstance(raw[0], dict):
            return raw[0], None
        return {}, f"podman image inspect {reference} returned nothing readable"

    def disk_usage(self) -> tuple[list[DiskUsage], str | None]:
        return self._read_disk_usage()

    def _read_disk_usage(self) -> tuple[list[DiskUsage], str | None]:
        raw, reason = self._read_json(["system", "df", "--format", "json"], _DF_TIMEOUT)
        if reason is not None or not isinstance(raw, list):
            return [], reason or "podman system df returned something that is not a list"

        rows: list[DiskUsage] = []
        for entry in raw:
            if not isinstance(entry, dict):
                continue
            # Total and Active are counts, not sizes: four images, two of them
            # in use. Only Size and Reclaimable go through _bytes_from.
            rows.append(
                DiskUsage(
                    kind=str(entry.get("Type") or "?"),
                    total=_count(entry.get("Total")),
                    active=_count(entry.get("Active")),
                    size=_bytes_from(entry.get("RawSize", entry.get("Size"))),
                    reclaimable=_bytes_from(
                        entry.get("RawReclaimable", entry.get("Reclaimable"))
                    ),
                )
            )
        return rows, None

    def container_stats(self) -> tuple[list[ContainerStats], str | None]:
        """What each running container is costing, as one sample.

        **`--no-stream` is why this is a synchronous read like everything else
        in this file.** `podman stats` without it never exits: it repaints a
        table until you interrupt it. One sample, taken when the page was
        opened, which is what the page says it is showing.

        Running containers only, which is podman's own behaviour and not a
        filter added here. `--all` would include the stopped ones, every figure
        zero, and a table of true zeros for containers that are not using
        anything reads as a table of failed readings.

        A refusal is returned verbatim and is a thing that happens for a
        legitimate reason: `podman stats` rootless needs cgroups v2 with the
        cpu and memory controllers delegated, and on a host without them the
        containers still run and still appear in `podman ps`. So the caller is
        given a reason rather than an empty list, and the page lists the
        containers it knows about with no figures beside them.
        """
        raw, reason = self._read_json(
            ["stats", "--no-stream", "--format", "json"], _STATS_TIMEOUT
        )
        if reason is not None or not isinstance(raw, list):
            return [], reason or "podman stats returned something that is not a list"
        return [_stats_row(entry) for entry in raw if isinstance(entry, dict)], None

    def search(self, term: str, limit: int = 25) -> tuple[list[RegistryHit], str | None]:
        return self._read_search(term, limit)

    def _read_search(self, term: str, limit: int) -> tuple[list[RegistryHit], str | None]:
        if not term.strip():
            return [], None
        raw, reason = self._read_json(
            ["search", "--format", "json", "--limit", str(limit), term], _SEARCH_TIMEOUT
        )
        if reason is not None or not isinstance(raw, list):
            return [], reason or "podman search returned something that is not a list"

        hits: list[RegistryHit] = []
        for entry in raw:
            if not isinstance(entry, dict):
                continue
            official = entry.get("Official")
            hits.append(
                RegistryHit(
                    name=str(entry.get("Name") or ""),
                    description=str(entry.get("Description") or ""),
                    stars=entry.get("Stars") if isinstance(entry.get("Stars"), int) else 0,
                    official=bool(official) and str(official).strip() != "",
                )
            )
        return hits, None

    # -- acts ----------------------------------------------------------------

    def remove_image(self, reference: str, *, force: bool = False) -> Outcome:
        args = ["image", "rm"]
        if force:
            args.append("--force")
        args.append(reference)
        ran = self._run(args, _PRUNE_TIMEOUT)
        if not ran.ok:
            return Outcome(ok=False, message=f"could not remove {reference}", detail=ran.reason)
        return Outcome(ok=True, message=f"removed {reference}", detail=(ran.stdout or "").strip())

    def stop_container(self, name: str) -> Outcome:
        ran = self._run(["stop", name], _PRUNE_TIMEOUT)
        if not ran.ok:
            return Outcome(ok=False, message=f"could not stop {name}", detail=ran.reason)
        return Outcome(ok=True, message=f"stopped {name}")

    def prune(self, kind: str) -> Outcome:
        """Reclaim one category. `kind` is `images`, `containers` or `cache`."""
        args = {
            "images": ["image", "prune", "--force"],
            "containers": ["container", "prune", "--force"],
            "cache": ["builder", "prune", "--force"],
        }.get(kind)
        if args is None:
            return Outcome(ok=False, message=f"nothing called {kind} can be pruned")
        ran = self._run(args, _PRUNE_TIMEOUT)
        if not ran.ok:
            return Outcome(ok=False, message=f"could not prune {kind}", detail=ran.reason)
        return Outcome(ok=True, message=f"pruned {kind}", detail=(ran.stdout or "").strip())

    def seed_home(self, argv: list[str]) -> Outcome:
        """Run a seed command line, and report what it said.

        Takes a full argv rather than sub-arguments, for `stream`'s reason one
        line down: it comes from `core.plan.seed_home_argv`, the page shows the
        reader that exact line before running it, and building it twice in two
        places is how the two come to disagree.

        The copy's own stderr is the message when it fails, because podman is
        not the thing that failed -- `cp` is, and it names the file it could not
        read. A home holding something owned by root inside the image is the
        case that produces it, and no wording devpods invents would be better
        than the one `cp` already wrote.
        """
        if shutil.which(argv[0]) is None:
            return Outcome(ok=False, message=_MISSING)
        try:
            result = subprocess.run(
                argv, capture_output=True, text=True, timeout=_SEED_TIMEOUT, check=False
            )
        except subprocess.TimeoutExpired:
            return Outcome(
                ok=False,
                message=f"the seed did not finish within {_SEED_TIMEOUT:.0f}s",
            )
        except (OSError, subprocess.SubprocessError) as error:
            return Outcome(ok=False, message="the seed could not be run", detail=str(error))
        if result.returncode != 0:
            detail = (result.stderr or "").strip() or f"exit {result.returncode}"
            return Outcome(ok=False, message="nothing was copied", detail=detail)
        return Outcome(ok=True, message="copied the image's home")

    # -- the streaming pair --------------------------------------------------

    def stream(self, argv: list[str]) -> tuple[Stream | None, str | None]:
        """Start a long command and hand back its output, line by line.

        `argv` is a full command line (from `devpods.core.plan.build_argv`, or a
        pull), not a podman sub-argument list: the Launch page shows the user the
        exact line it is about to run, and building it twice in two places is
        how the two come to disagree.
        """
        if shutil.which(argv[0]) is None:
            return None, _MISSING if argv[0] == ENGINE else f"{argv[0]} is not installed"
        try:
            process = subprocess.Popen(
                argv,
                stdout=subprocess.PIPE,
                stderr=subprocess.STDOUT,
                text=True,
                bufsize=1,
            )
        except (OSError, subprocess.SubprocessError) as error:
            return None, f"`{' '.join(argv)}` could not be started: {error}"
        return Stream(process), None

    @staticmethod
    def pull_argv(reference: str) -> list[str]:
        return [ENGINE, "pull", reference]
