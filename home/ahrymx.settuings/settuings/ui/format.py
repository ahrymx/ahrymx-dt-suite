"""How a reading nobody could take is written down.

Every diagnostics field is optional now, and the whole point of that change was
that a gap must look like a gap. There are two ways to show one and they are
not interchangeable:

* **"unknown"** in a labelled field -- `Processor: unknown` -- because the row
  is a sentence and an em dash in it reads as a typo.
* **"—"** in a table cell, where a word among numbers breaks the column and the
  reader is scanning down rather than across.

Both are here so that no view invents a third spelling, and so that nothing
reaches for `or 0` or `or "N/A"` and quietly turns "not read" into a number.
"""

from __future__ import annotations

from typing import Callable

UNKNOWN = "unknown"
DASH = "—"


def or_unknown(
    value: object,
    suffix: str = "",
    fmt: Callable[[object], str] | None = None,
) -> str:
    """`value` for a labelled field, or "unknown" when there is none.

    `0` and `False` are values: only `None` is a gap. That distinction is the
    reason this is a function rather than `value or "unknown"`, which would
    report a drive with zero media errors as unread.
    """
    if value is None:
        return UNKNOWN
    text = fmt(value) if fmt is not None else str(value)
    return f"{text}{suffix}"


def or_dash(
    value: object,
    suffix: str = "",
    fmt: Callable[[object], str] | None = None,
) -> str:
    """`value` for a table cell, or an em dash when there is none."""
    if value is None:
        return DASH
    text = fmt(value) if fmt is not None else str(value)
    return f"{text}{suffix}"


def human_bytes(value: int | None, *, missing: str = DASH) -> str:
    """A byte count as a person reads it: 931.5 GB, 18.4 TB, 512 B."""
    if value is None:
        return missing
    size = float(value)
    for unit in ("B", "KB", "MB", "GB", "TB"):
        if abs(size) < 1024 or unit == "TB":
            return f"{int(size)} B" if unit == "B" else f"{size:.1f} {unit}"
        size /= 1024
    return f"{size:.1f} TB"


def human_count(value: int | None, *, missing: str = DASH) -> str:
    """A plain integer with thousands separators: 1,284."""
    if value is None:
        return missing
    return f"{value:,}"


def human_hours(value: int | None, *, missing: str = DASH) -> str:
    """Power-on hours, with the years they come to once that is the real unit.

    A drive reporting 38,400 hours is four and a half years old, and the
    second number is the one anybody actually wanted.
    """
    if value is None:
        return missing
    if value < 24 * 365:
        return f"{value:,} h"
    return f"{value:,} h ({value / (24 * 365.25):.1f} y)"


def percent_bar(fraction: float | None, width: int = 10) -> str:
    """A fixed-width block meter for a table cell, or dashes when unknown.

    Table cells cannot hold a ProgressBar -- a DataTable cell is text -- and a
    per-core list of sixteen widgets is a layout, not a reading.
    """
    if fraction is None:
        return "·" * width
    filled = int(round(max(0.0, min(1.0, fraction)) * width))
    return "█" * filled + "░" * (width - filled)
