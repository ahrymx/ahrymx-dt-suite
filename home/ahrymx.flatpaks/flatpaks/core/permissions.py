"""Every permission the forms offer, by name, with the words they are shown in.

One source for the Apps form, the Global form, the Overview's labels and the
Upgrades diff, so a permission cannot be called one thing on one page and
another thing on the next. The value lists are flatpak's own, from
`common/flatpak-context.c` (`flatpak_context_shares`, `_sockets`, `_devices`,
`_features`, `_special_filesystems`); the labels follow Flatseal's, because that
is the vocabulary a reader coming from it already knows.

**Broad** marks a grant that gives an app most of the machine, or a way out of
its sandbox. It is a tag on the Overview and a warning on the diff, never a
refusal: plenty of apps need `home`, and this tool does not argue with that.
"""

from __future__ import annotations

from dataclasses import dataclass

SHARED = "shared"
SOCKETS = "sockets"
DEVICES = "devices"
FEATURES = "features"
FILESYSTEMS = "filesystems"
PERSISTENT = "persistent"

#: The `[Context]` keys whose items are plain names, granted or `!`-revoked.
TOGGLE_KEYS = (SHARED, SOCKETS, DEVICES, FEATURES)

#: What a bus name may be given, weakest first. `none` is a revocation.
BUS_POLICIES = ("none", "see", "talk", "own")

#: Filesystem modes, as the form spells them. `none` is `!path`.
FS_MODES = ("rw", "ro", "create", "none")
FS_MODE_LABELS = {
    "rw": "read/write",
    "ro": "read-only",
    "create": "read/write, create",
    "none": "revoked",
}


@dataclass(frozen=True)
class Toggle:
    """One name in one of the `TOGGLE_KEYS` lists."""

    key: str
    value: str
    label: str
    broad: bool = False

    @property
    def id(self) -> str:
        return f"{self.key}={self.value}"


TOGGLES: tuple[Toggle, ...] = (
    Toggle(SHARED, "network", "Network"),
    Toggle(SHARED, "ipc", "Inter-process communications"),
    Toggle(SOCKETS, "x11", "X11 windowing system"),
    Toggle(SOCKETS, "wayland", "Wayland windowing system"),
    Toggle(SOCKETS, "fallback-x11", "Fallback to X11 windowing system"),
    Toggle(SOCKETS, "pulseaudio", "PulseAudio sound server"),
    Toggle(SOCKETS, "session-bus", "D-Bus session bus", broad=True),
    Toggle(SOCKETS, "system-bus", "D-Bus system bus", broad=True),
    Toggle(SOCKETS, "ssh-auth", "Secure Shell agent"),
    Toggle(SOCKETS, "pcsc", "Smart cards"),
    Toggle(SOCKETS, "cups", "Printing system"),
    Toggle(SOCKETS, "gpg-agent", "GPG-Agent directories"),
    Toggle(SOCKETS, "inherit-wayland-socket", "Inherit the Wayland socket"),
    Toggle(DEVICES, "dri", "GPU acceleration"),
    Toggle(DEVICES, "input", "Input devices"),
    Toggle(DEVICES, "usb", "USB devices"),
    Toggle(DEVICES, "kvm", "Virtualization"),
    Toggle(DEVICES, "shm", "Shared memory"),
    Toggle(DEVICES, "all", "All devices (webcam, etc.)", broad=True),
    Toggle(FEATURES, "devel", "Development syscalls (ptrace, etc.)", broad=True),
    Toggle(FEATURES, "multiarch", "Programs from other architectures"),
    Toggle(FEATURES, "bluetooth", "Bluetooth"),
    Toggle(FEATURES, "canbus", "Controller Area Network bus"),
    Toggle(FEATURES, "per-app-dev-shm", "Application shared memory"),
)

TOGGLE_MAP: dict[str, Toggle] = {t.id: t for t in TOGGLES}

#: Form sections for the toggles, in the order they are drawn.
TOGGLE_SECTIONS: tuple[tuple[str, str], ...] = (
    ("Share", SHARED),
    ("Sockets", SOCKETS),
    ("Devices", DEVICES),
    ("Features", FEATURES),
)

#: The filesystem tokens offered as named rows; anything else is a custom path.
FILESYSTEM_TOKENS: tuple[tuple[str, str], ...] = (
    ("host", "All system files"),
    ("host-os", "System libraries, executables and static data"),
    ("host-etc", "System configuration"),
    ("home", "All user files"),
)

#: Any mode of these is broad: read-only `home` is still all of your files.
BROAD_FILESYSTEMS = frozenset({"host", "host-os", "host-etc", "host-root", "home", "~"})

#: Talking to these is a way out of the sandbox, not a feature of it.
#: `org.freedesktop.Flatpak` is the one that runs commands on the host.
BROAD_BUS_NAMES = frozenset({"org.freedesktop.Flatpak"})


def toggles_for(key: str) -> list[Toggle]:
    return [t for t in TOGGLES if t.key == key]


def toggle_label(key: str, value: str) -> str:
    known = TOGGLE_MAP.get(f"{key}={value}")
    return known.label if known else value


def filesystem_label(path: str) -> str:
    for token, label in FILESYSTEM_TOKENS:
        if token == path:
            return label
    return path
