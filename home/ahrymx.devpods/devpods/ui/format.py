"""How a reading is spelled when there is one, and when there is not.

One place, so "no answer" looks the same on every page. The distinction the two
blanks make: `UNKNOWN` is "we could not find out", `DASH` is "there is nothing
here to say" -- an environment with no workspaces yet is not an environment
whose workspaces could not be read.

`NO_PODMAN` is here for the same reason: five pages cannot answer anything
without podman, and five hand-written versions of that sentence were five
chances for one of them to say something else.

`base_options` is here rather than in either dialog for the same reason again:
the wizard and the answers window ask the same question, and a row labelled
differently in the two of them would read as two different questions.
"""

from __future__ import annotations

from datetime import datetime, timezone

from devpods.core.containerfile import SUPPORTED_BASES, is_supported_base

UNKNOWN = "unknown"
DASH = "—"

#: What every page says when podman is missing. The install command is in it
#: because a hint nobody can act on is a complaint, and `r` is the binding that
#: asks again.
NO_PODMAN = "podman is not installed (apt install podman). Press r to look again."


#: What marks the row a `devpods.toml` put there rather than devpods.
IN_THIS_FILE = "(in this file)"


def base_options(current: str) -> list[tuple[str, str]]:
    """The rows a base field offers: the supported bases, plus `current`.

    `current` is included when it is not one of them, because a file that
    already names something else is not a mistake to be corrected on open.
    Rewriting it to the default the moment somebody looks at the answers would
    change a build nobody asked to change -- the same rule the mounts page
    keeps, that what the file says is what the file keeps -- so it is offered
    as a row, marked, and the Containerfile page says what it costs.

    A `Select` refuses a value that is not among its options, so this is also
    what stops the window raising on an environment devpods did not make.
    """
    rows = [(image, image) for image in SUPPORTED_BASES]
    if current and not is_supported_base(current):
        rows.append((f"{current} {IN_THIS_FILE}", current))
    return rows


def or_unknown(value: object) -> str:
    if value in (None, ""):
        return UNKNOWN
    return str(value)


def or_dash(value: object) -> str:
    if value in (None, ""):
        return DASH
    return str(value)


def human_bytes(size: int | None) -> str:
    """A size, in the units podman itself uses (powers of 1000)."""
    if size is None:
        return UNKNOWN
    if size < 1000:
        return f"{size} B"
    value = float(size)
    for unit in ("kB", "MB", "GB", "TB"):
        value /= 1000.0
        if value < 1000 or unit == "TB":
            return f"{value:.1f} {unit}" if value < 100 else f"{value:.0f} {unit}"
    return f"{value:.0f} TB"


def human_age(when: datetime | None, *, now: datetime | None = None) -> str:
    """How long ago, roughly. Rough on purpose: a build is not an appointment."""
    if when is None:
        return UNKNOWN
    moment = now or datetime.now(tz=timezone.utc)
    if when.tzinfo is None:
        when = when.replace(tzinfo=timezone.utc)
    seconds = max(0, int((moment - when).total_seconds()))
    if seconds < 90:
        return "just now"
    minutes = seconds // 60
    if minutes < 90:
        return f"{minutes}m"
    hours = minutes // 60
    if hours < 36:
        return f"{hours}h"
    days = hours // 24
    if days < 14:
        return f"{days}d"
    if days < 70:
        return f"{days // 7}w"
    if days < 730:
        return f"{days // 30}mo"
    return f"{days // 365}y"


def truncate(text: str, width: int) -> str:
    """Shorten to fit, with an ellipsis that is part of the width."""
    if width <= 0 or len(text) <= width:
        return text
    if width == 1:
        return "…"
    return text[: width - 1] + "…"
