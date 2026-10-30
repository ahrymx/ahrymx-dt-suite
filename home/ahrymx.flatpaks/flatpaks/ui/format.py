"""How a reading is spelled when there is one, and when there is not.

Shaped after `home/ahrymx.devpods/devpods/ui/format.py`. `UNKNOWN` is "we could
not find out", `DASH` is "there is nothing here to say". `NO_FLATPAK` is here
because every page says it, and four hand-written versions of that sentence
would be four chances to say something else.
"""

from __future__ import annotations

UNKNOWN = "unknown"
DASH = "—"

#: What every page says when flatpak is missing. `r` is the binding that asks again.
NO_FLATPAK = "flatpak is not installed (apt install flatpak). Press r to look again."


def or_unknown(value: object) -> str:
    if value in (None, ""):
        return UNKNOWN
    return str(value)


def or_dash(value: object) -> str:
    if value in (None, ""):
        return DASH
    return str(value)


def truncate(text: str, width: int) -> str:
    """Shorten to fit, with an ellipsis that is part of the width."""
    if width <= 0 or len(text) <= width:
        return text
    if width == 1:
        return "…"
    return text[: width - 1] + "…"
