"""What flatpak tells us, as plain records.

Every record here is a reading, not a handle: an `InstalledApp` is what
`flatpak list` said the last time it was asked, and a page that held one across
an uninstall would be describing an app that is gone. Pages therefore keep an
app's `key` -- installation plus id -- and look the record up again on rebuild.
"""

from __future__ import annotations

from pydantic import BaseModel

#: The two installations flatpak creates by itself. A custom installation
#: (`/etc/flatpak/installations.d`) is listed under its own name and treated as
#: a system one: it is not this user's to write.
USER = "user"
SYSTEM = "system"


class Outcome(BaseModel):
    """What an act did. `detail` is the tool's own words, kept verbatim."""

    ok: bool
    message: str
    detail: str = ""


class FlatpakState(BaseModel):
    """Whether flatpak is here, and which one."""

    available: bool = False
    version: str = ""
    reason: str = ""


class InstalledApp(BaseModel):
    """One application, as `flatpak list --app` reports it."""

    app_id: str
    name: str = ""
    version: str = ""
    branch: str = ""
    arch: str = ""
    origin: str = ""
    installation: str = USER
    ref: str = ""

    @property
    def key(self) -> str:
        """Unique across installations: the same id can be installed twice."""
        return f"{self.installation}/{self.app_id}"

    @property
    def label(self) -> str:
        return self.name or self.app_id

    @property
    def is_user(self) -> bool:
        return self.installation == USER


class Update(BaseModel):
    """One pending update, as `flatpak remote-ls --updates` reports it."""

    app_id: str
    name: str = ""
    version: str = ""
    branch: str = ""
    arch: str = ""
    origin: str = ""
    installation: str = USER
    ref: str = ""
    download_size: str = ""

    @property
    def key(self) -> str:
        return f"{self.installation}/{self.ref or self.app_id}"

    @property
    def is_runtime(self) -> bool:
        return self.ref.startswith("runtime/")

    @property
    def label(self) -> str:
        return self.name or self.app_id


class RemoteInfo(BaseModel):
    """The `Key: value` lines of `flatpak remote-info` for one ref."""

    fields: dict[str, str] = {}

    @property
    def version(self) -> str:
        return self.fields.get("Version", "")

    @property
    def download(self) -> str:
        return self.fields.get("Download", "")

    @property
    def installed_size(self) -> str:
        return self.fields.get("Installed", "")

    @property
    def date(self) -> str:
        return self.fields.get("Date", "")

    @property
    def subject(self) -> str:
        return self.fields.get("Subject", "")

    @property
    def eol(self) -> str:
        return self.fields.get("End-of-life", "")

    @property
    def eol_rebase(self) -> str:
        return self.fields.get("End-of-life-rebase", "")


class Release(BaseModel):
    """One `<release>` from a remote's AppStream data."""

    version: str
    date: str = ""
    notes: str = ""
