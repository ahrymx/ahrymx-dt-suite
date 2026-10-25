"""How a reading is spelled when there is one, and when there is not.

One place for it, so "no answer" looks the same on every page. The distinction
the two blanks make is the thing worth a test: `UNKNOWN` is "we could not find
out", `DASH` is "there is nothing here to say". An environment with no
workspaces yet is not an environment whose workspaces could not be read, and a
page that spelled both the same would hide a broken probe behind an empty list.

Sizes are powers of 1000, not 1024 -- because that is what podman itself prints,
and a reclaim page that disagreed with `podman system df` by 7% would send
somebody looking for the difference.

Mutants planted one at a time, the suite run, the file restored, the count
recorded. Baseline: **431 passing, 0 failing** -- the Phase-3 suite less
`test_installer.py`, which no mutant in a Python file can reach. Phase 4 took
the suite to 475 and re-measured only the rows it added, so these are the
Phase-3 numbers: a count is a fact about a suite at a moment.

    format.py: human_bytes divides by 1024                        14 failures
    format.py: human_bytes drops the sub-1000 byte case            5
    format.py: or_dash and or_unknown return the same blank        2
    format.py: human_age's `just now` boundary moved to a minute   1
    format.py: truncate's ellipsis added outside the width         1
    format.py: human_age stops clamping a future time to zero      0

**The zero is on record rather than repaired.** Dropping `max(0, ...)` from
`human_age` is an equivalent mutant: a negative second count is still `< 90`,
so a timestamp in the future comes back "just now" either way, and no input
distinguishes them. The clamp is there for the arithmetic below it, not for an
output anyone sees. What does bite is moving the boundary the clamp feeds --
`human_age's `just now` boundary moved to a minute`, measured 1.

**Round 4's three** are `base_options`, which is here for the same reason the
blanks are: the wizard and the answers window ask one question, and a row
labelled differently in the two of them would read as two questions. Measured
against **614**.

    format.py: a base the file already names is not offered   3 failures
    format.py: the off-list row is offered unmarked           1
    format.py: the off-list row is offered first              1

The three are not three spellings of one fact. Dropping the row is a crash: a
`Select` refuses a value that is not among its options, so an environment whose
`devpods.toml` names something devpods has no template for would raise on the
way to the window that exists to correct it -- which is why one of the three
failures is a test about the cursor, not about bases at all. The other two are
the label, and they are the half that cannot be measured by whether the window
opens: an unmarked `alpine:3.20` sitting among the Debians, or sitting above
them, reads as a base devpods renders a block for.
"""

from __future__ import annotations

from datetime import datetime, timedelta, timezone

import pytest

from devpods.core.containerfile import SUPPORTED_BASES
from devpods.core.models import DEFAULT_BASE_IMAGE
from devpods.ui.format import (
    DASH,
    IN_THIS_FILE,
    UNKNOWN,
    base_options,
    human_age,
    human_bytes,
    or_dash,
    or_unknown,
    truncate,
)

NOW = datetime(2026, 10, 22, 12, 0, tzinfo=timezone.utc)


@pytest.mark.parametrize("value", [None, ""])
def test_the_two_blanks_are_different_words(value):
    assert or_unknown(value) == UNKNOWN
    assert or_dash(value) == DASH
    assert UNKNOWN != DASH


def test_a_value_is_itself_as_a_string():
    assert or_unknown(0) == "0"
    assert or_dash(False) == "False"


@pytest.mark.parametrize(
    ("size", "expected"),
    [
        (0, "0 B"),
        (999, "999 B"),
        (1000, "1.0 kB"),
        (1500, "1.5 kB"),
        (999_999, "1000 kB"),
        (1_000_000, "1.0 MB"),
        (412_827_648, "413 MB"),
        (1_700_000_000, "1.7 GB"),
        (4_200_000_000_000, "4.2 TB"),
        (9_000_000_000_000_000, "9000 TB"),
    ],
)
def test_sizes_are_in_the_units_podman_prints(size, expected):
    assert human_bytes(size) == expected


def test_an_unknown_size_says_so():
    assert human_bytes(None) == UNKNOWN


@pytest.mark.parametrize(
    ("delta", "expected"),
    [
        (timedelta(seconds=0), "just now"),
        (timedelta(seconds=89), "just now"),
        (timedelta(seconds=90), "1m"),
        (timedelta(minutes=89), "89m"),
        (timedelta(minutes=90), "1h"),
        (timedelta(hours=35), "35h"),
        (timedelta(hours=36), "1d"),
        (timedelta(days=13), "13d"),
        (timedelta(days=14), "2w"),
        (timedelta(days=69), "9w"),
        (timedelta(days=70), "2mo"),
        (timedelta(days=729), "24mo"),
        (timedelta(days=730), "2y"),
    ],
)
def test_an_age_is_rough_on_purpose(delta, expected):
    # A build is not an appointment: "3h" is the answer, not "3h 14m".
    assert human_age(NOW - delta, now=NOW) == expected


def test_an_unknown_time_says_so():
    assert human_age(None) == UNKNOWN


def test_a_naive_timestamp_is_read_as_utc():
    # podman emits unix seconds, which `_when` makes tz-aware -- but a fixture
    # or a hand-written config may not be, and subtracting one from an aware
    # datetime would raise rather than print.
    assert human_age(NOW.replace(tzinfo=None) - timedelta(hours=2), now=NOW) == "2h"


def test_a_time_in_the_future_is_just_now_not_a_negative_age():
    # Clock skew between the host and an image's recorded creation time is
    # ordinary, and "-3h" is not something to put on a page.
    assert human_age(NOW + timedelta(hours=3), now=NOW) == "just now"


@pytest.mark.parametrize(
    ("text", "width", "expected"),
    [
        ("short", 10, "short"),
        ("exactly-10", 10, "exactly-10"),
        ("eleven-char", 10, "eleven-ch…"),
        ("anything", 1, "…"),
        ("anything", 0, "anything"),
        ("anything", -1, "anything"),
    ],
)
def test_truncating_counts_the_ellipsis_in_the_width(text, width, expected):
    # The ellipsis is part of the width, not added to it: a column that let it
    # overflow by one would wrap every truncated cell.
    assert truncate(text, width) == expected
    if width > 0:
        assert len(truncate(text, width)) <= max(width, len(text) if len(text) <= width else width)


# -- the rows a base field offers --------------------------------------------


def test_the_supported_bases_are_offered_as_themselves():
    # Label and value are the same string for a base devpods renders for: the
    # label carries a remark only when there is one to make.
    assert base_options(DEFAULT_BASE_IMAGE) == [(image, image) for image in SUPPORTED_BASES]


def test_a_base_devpods_does_not_render_for_is_offered_last_and_marked():
    """The row exists so a file devpods did not write can be saved unchanged.

    Last, because the list is otherwise what devpods recommends and this row is
    not a recommendation; marked, because an unmarked `alpine:3.20` sitting
    among the Debians would read as a base devpods renders a block for.
    """
    rows = base_options("alpine:3.20")
    assert rows[: len(SUPPORTED_BASES)] == [(image, image) for image in SUPPORTED_BASES]
    label, value = rows[-1]
    assert value == "alpine:3.20"
    assert label == f"alpine:3.20 {IN_THIS_FILE}"


def test_a_supported_base_is_not_offered_twice():
    for image in SUPPORTED_BASES:
        rows = base_options(image)
        assert [value for _, value in rows].count(image) == 1


def test_no_base_at_all_adds_no_row():
    # A spec always has a base -- the model defaults it -- but an empty string
    # reaching here must not become an unlabelled empty row that renders
    # `FROM ` and fails the build at step one.
    assert base_options("") == [(image, image) for image in SUPPORTED_BASES]
