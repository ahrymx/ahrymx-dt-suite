"""How a reading is spelled when there is one, and when there is not.

One place, so "no answer" looks the same on every page. The distinction the two
blanks make: `UNKNOWN` is "we could not find out", `DASH` is "there is nothing
here to say" -- an environment with no workspaces yet is not an environment
whose workspaces could not be read.
"""

from __future__ import annotations

from datetime import datetime, timezone

UNKNOWN = "unknown"
DASH = "—"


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
