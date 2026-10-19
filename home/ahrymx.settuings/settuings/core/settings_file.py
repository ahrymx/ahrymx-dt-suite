"""The one file settuings keeps its *own* preferences in.

Almost everything this app shows belongs to the system: a theme lives in
`gtk-3.0/settings.ini`, an idle timeout ends up in a Sway fragment, a volume
belongs to the sound server. A few choices belong to nobody but settuings --
which TUI theme you picked, which timeouts you typed -- and those go in
`~/.config/settuings/settings.json`.

Three places need that file: the appearance service, the power service, and the
app itself, which wants the saved theme *before* it builds any service at all.
Each used to carry its own copy of the path and its own read-modify-write
block, so a third reader meant a third copy. This module is that one copy.

Two rules hold here and nowhere else in the package:

* **Reading never creates anything.** `read_settings()` on a machine with no
  settings file returns `{}` and leaves the disk alone, which is what lets
  `app.py` ask for the theme on a cold start without making a directory.
* **Writing merges.** `update_settings()` re-reads the file first, so the power
  service saving a timeout cannot drop the theme the appearance service saved a
  moment earlier. Unparsable JSON is treated as absent rather than fatal: a
  corrupt file costs you the old values, not the new ones.

Nothing here imports pydantic, a service, or subprocess. It is cheap enough to
call on the way to the first frame.
"""

from __future__ import annotations

import json
import logging
from pathlib import Path
from typing import Any

logger = logging.getLogger(__name__)

SETTINGS_PATH = Path("~/.config/settuings/settings.json").expanduser()
"""Where the preferences live. Tests point this at a tmp_path."""


def read_settings() -> dict[str, Any]:
    """Every saved preference, or `{}` if the file is missing or unreadable."""
    path = SETTINGS_PATH
    if not path.exists():
        return {}
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except Exception as e:
        logger.debug("Failed reading %s: %s", path, e)
        return {}
    return data if isinstance(data, dict) else {}


def read_setting(key: str, default: Any = None, expect: type | None = None) -> Any:
    """One saved preference.

    `expect` is a type the stored value must already be: a `tui_theme` that
    somehow got written as a number is not a theme name, and a caller that asks
    for a `str` would rather have its default than a surprise. Pass nothing to
    take the value as it lies.
    """
    data = read_settings()
    if key not in data:
        return default
    value = data[key]
    if expect is not None and not isinstance(value, expect):
        logger.debug("%s in %s is %s, not %s", key, SETTINGS_PATH, type(value).__name__, expect.__name__)
        return default
    return value


def update_settings(values: dict[str, Any]) -> bool:
    """Merge `values` into the file, creating it (and its directory) if needed.

    Returns whether it was written. The caller is usually a setter that has
    already changed its in-memory state, so a failure here is logged and
    reported rather than raised -- a read-only `$HOME` should not take the
    screen down.
    """
    path = SETTINGS_PATH
    try:
        merged = read_settings()
        merged.update(values)
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(merged, indent=2), encoding="utf-8")
        return True
    except Exception as e:
        logger.debug("Failed saving %s to %s: %s", ", ".join(sorted(values)), path, e)
        return False
