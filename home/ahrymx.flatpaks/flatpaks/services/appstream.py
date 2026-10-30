"""Release notes, from the AppStream data a remote publishes. When it does.

flatpak keeps each remote's catalogue under the installation's base directory:
`appstream/<remote>/<arch>/active/appstream.xml.gz` (or the uncompressed
`appstream.xml`). It is refreshed by `flatpak update`, so it can lag the
remote. Notes are a courtesy: a remote without AppStream, a component without
`<releases>`, or a release without a `<description>` is simply no notes, never
an error on the page.

A component's id is the app id, or -- in older catalogues -- the app id with
`.desktop` after it. Both are matched.
"""

from __future__ import annotations

import gzip
import xml.etree.ElementTree as ET
from datetime import datetime, timezone
from pathlib import Path

from flatpaks.core.models import USER, Release, Update
from flatpaks.services.overrides import system_base as default_system_base
from flatpaks.services.overrides import user_base as default_user_base

#: How many releases the card shows. The newest first; older ones are a
#: changelog, not "what this update brings".
MAX_RELEASES = 3


def _catalogue(base: Path, remote: str, arch: str) -> Path | None:
    active = base / "appstream" / remote / arch / "active"
    for name in ("appstream.xml.gz", "appstream.xml"):
        if (active / name).is_file():
            return active / name
    return None


def _text(element: ET.Element | None) -> str:
    """A `<description>` as plain lines: paragraphs, and list items with a dash."""
    if element is None:
        return ""
    lines: list[str] = []
    for child in element:
        if child.tag == "p":
            lines.append(" ".join("".join(child.itertext()).split()))
        elif child.tag in ("ul", "ol"):
            for item in child:
                lines.append("- " + " ".join("".join(item.itertext()).split()))
    return "\n".join(line for line in lines if line.strip())


def _date(release: ET.Element) -> str:
    if release.get("date"):
        return release.get("date", "")[:10]
    stamp = release.get("timestamp")
    if stamp and stamp.isdigit():
        return datetime.fromtimestamp(int(stamp), tz=timezone.utc).strftime("%Y-%m-%d")
    return ""


def read_releases(path: Path, app_id: str) -> list[Release]:
    """The releases of `app_id` in one catalogue file, newest first."""
    try:
        raw = path.read_bytes()
        if path.suffix == ".gz":
            raw = gzip.decompress(raw)
        root = ET.fromstring(raw)
    except (OSError, EOFError, ET.ParseError, gzip.BadGzipFile):
        return []
    wanted = {app_id, f"{app_id}.desktop"}
    for component in root.iter("component"):
        if (component.findtext("id") or "").strip() not in wanted:
            continue
        releases = [
            Release(
                version=release.get("version", ""),
                date=_date(release),
                notes=_text(release.find("description")),
            )
            for release in component.iter("release")
        ]
        return releases
    return []


class AppStreamReader:
    """Notes for an update, read from disk. No subprocess, no network."""

    def __init__(self, user_base: Path | None = None, system_base: Path | None = None) -> None:
        self.user_base = user_base or default_user_base()
        self.system_base = system_base or default_system_base()

    def releases(self, update: Update, installed_version: str = "") -> list[Release]:
        """Releases newer than `installed_version`, at most `MAX_RELEASES`."""
        base = self.user_base if update.installation == USER else self.system_base
        path = _catalogue(base, update.origin, update.arch)
        if path is None:
            return []
        found: list[Release] = []
        for release in read_releases(path, update.app_id):
            if installed_version and release.version == installed_version:
                break
            found.append(release)
            if len(found) == MAX_RELEASES:
                break
        return found
