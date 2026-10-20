#!/usr/bin/env python3
"""Monitor and manage removable USB drives for Waybar.

Automatically hides when no removable drives are attached, and appears when
removable media (USB sticks, external SSDs/HDDs, optical drives) are plugged in.
Supports unlocking LUKS encrypted containers, mounting, unmounting, and locking
drives unprivileged via udisksctl.
"""

from __future__ import annotations

import argparse
import html
import json
import re
import shutil
import subprocess
import sys
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

LSBLK_COLUMNS = (
    "NAME,PATH,TYPE,SIZE,FSTYPE,LABEL,UUID,MOUNTPOINTS,RM,RO,HOTPLUG,TRAN,MODEL,VENDOR"
)

DISK_TYPES = frozenset({"disk", "rom"})
PROTECTED_MOUNTPOINTS = frozenset({"/", "/boot", "/boot/efi", "/usr", "/var", "/etc"})
LUKS_FSTYPE = "crypto_LUKS"

LSBLK_TIMEOUT = 5.0
UDISKS_TIMEOUT = 25.0

# Built-in parameters to guarantee floating in tiling window managers (Sway, i3, Hyprland):
# 1. --window-type=dialog (sets _NET_WM_WINDOW_TYPE_DIALOG)
# 2. --fixed (disables tiling resizing hints; sets min_size == max_size on xdg_toplevel)
# 3. --center (places window squarely in center of screen)
YAD_FLOAT_FLAGS = ("--window-type=dialog", "--fixed", "--center")

MOUNTED_AT_RE = re.compile(r"\bat\s+(?P<path>/\S+?)\.?\s*$")
UNLOCKED_AS_RE = re.compile(r"\bas\s+(?P<path>/\S+?)\.?\s*$")


@dataclass
class RemovablePartition:
    """A partition or cleartext volume on a removable disk."""

    node: str
    path: str
    size_bytes: int | None = None
    fstype: str | None = None
    label: str | None = None
    uuid: str | None = None
    read_only: bool = False
    mountpoints: list[str] = field(default_factory=list)
    has_children: bool = False
    parent_node: str | None = None
    parent_path: str | None = None
    depth: int = 0

    @property
    def is_luks(self) -> bool:
        return self.fstype == LUKS_FSTYPE

    @property
    def is_locked_luks(self) -> bool:
        return self.is_luks and not self.has_children

    @property
    def is_unlocked_luks(self) -> bool:
        return self.is_luks and self.has_children

    @property
    def is_swap(self) -> bool:
        return self.fstype == "swap" or "[SWAP]" in self.mountpoints

    @property
    def real_mountpoints(self) -> list[str]:
        return [m for m in self.mountpoints if m.startswith("/")]

    @property
    def is_mounted(self) -> bool:
        return bool(self.real_mountpoints)

    @property
    def mountpoint(self) -> str | None:
        pts = self.real_mountpoints
        return pts[0] if pts else None

    @property
    def is_mountable_fs(self) -> bool:
        return bool(self.fstype) and not self.is_luks and not self.is_swap

    @property
    def display_name(self) -> str:
        return self.label or self.node


@dataclass
class RemovableDisk:
    """A physical removable drive and its partitions."""

    node: str
    path: str
    size_bytes: int | None = None
    model: str | None = None
    vendor: str | None = None
    fstype: str | None = None
    label: str | None = None
    rm: bool = False
    hotplug: bool = False
    transport: str | None = None
    read_only: bool = False
    mountpoints: list[str] = field(default_factory=list)
    partitions: list[RemovablePartition] = field(default_factory=list)

    @property
    def is_removable(self) -> bool:
        return self.rm or self.hotplug or (self.transport or "").lower() == "usb"

    @property
    def carries_system(self) -> bool:
        if any(m in PROTECTED_MOUNTPOINTS for m in self.mountpoints):
            return True
        return any(
            any(m in PROTECTED_MOUNTPOINTS for m in part.mountpoints)
            for part in self.partitions
        )

    @property
    def display_name(self) -> str:
        if self.label:
            return self.label
        parts = [p for p in (self.vendor, self.model) if p]
        if parts:
            return " ".join(parts)
        for part in self.partitions:
            if part.label:
                return part.label
        return self.node

    @property
    def effective_partitions(self) -> list[RemovablePartition]:
        """Partitions on the disk, or the whole disk if formatted directly."""
        if self.partitions:
            return self.partitions
        if self.fstype or self.mountpoints:
            return [
                RemovablePartition(
                    node=self.node,
                    path=self.path,
                    size_bytes=self.size_bytes,
                    fstype=self.fstype,
                    label=self.label,
                    read_only=self.read_only,
                    mountpoints=list(self.mountpoints),
                    has_children=False,
                )
            ]
        return []


def _clean(value: Any) -> str | None:
    if value is None:
        return None
    text = str(value).strip()
    return text or None


def _int_or_none(value: Any) -> int | None:
    if isinstance(value, bool) or value is None:
        return None
    try:
        return int(value)
    except (TypeError, ValueError):
        return None


def _mountpoints_of(node: dict[str, Any]) -> list[str]:
    raw = node.get("mountpoints")
    if isinstance(raw, list):
        return [str(p) for p in raw if p]
    single = node.get("mountpoint")
    return [str(single)] if single else []


def human_size(size_bytes: int | None) -> str:
    if size_bytes is None or size_bytes < 0:
        return "—"
    val = float(size_bytes)
    for unit in ("B", "K", "M", "G", "T"):
        if val < 1024 or unit == "T":
            return f"{val:.0f}{unit}" if unit in ("B", "K") else f"{val:.1f}{unit}"
        val /= 1024
    return f"{val:.1f}T"


def truncate_str(text: str | None, max_len: int, ellipsis: str = "…") -> str:
    """Truncate text to max_len characters with an ellipsis if it exceeds the limit."""
    if not text:
        return "—"
    clean = text.strip()
    if len(clean) <= max_len:
        return clean
    cut = max(1, max_len - len(ellipsis))
    return clean[:cut] + ellipsis


def _extract_partitions(node: dict[str, Any]) -> list[RemovablePartition]:
    found: list[RemovablePartition] = []

    def _walk(
        children: list[Any],
        parent_node: str | None = None,
        parent_path: str | None = None,
        depth: int = 0,
    ) -> None:
        for child in children:
            if not isinstance(child, dict):
                continue
            c_node = str(child.get("name") or "")
            c_path = str(child.get("path") or "")
            grand = child.get("children") or []
            found.append(
                RemovablePartition(
                    node=c_node,
                    path=c_path,
                    size_bytes=_int_or_none(child.get("size")),
                    fstype=_clean(child.get("fstype")),
                    label=_clean(child.get("label")),
                    uuid=_clean(child.get("uuid")),
                    read_only=bool(child.get("ro")),
                    mountpoints=_mountpoints_of(child),
                    has_children=bool(grand),
                    parent_node=parent_node,
                    parent_path=parent_path,
                    depth=depth,
                )
            )
            if grand:
                _walk(
                    list(grand),
                    parent_node=c_node,
                    parent_path=c_path,
                    depth=depth + 1,
                )

    _walk(list(node.get("children") or []))
    return found


def parse_lsblk_removable(payload: str) -> list[RemovableDisk]:
    """Parse lsblk JSON output and return only non-system removable disks."""
    try:
        data = json.loads(payload)
    except (TypeError, ValueError):
        return []
    if not isinstance(data, dict):
        return []

    removable_disks: list[RemovableDisk] = []
    for node in data.get("blockdevices") or []:
        if not isinstance(node, dict):
            continue
        if str(node.get("type") or "") not in DISK_TYPES:
            continue
        disk = RemovableDisk(
            node=str(node.get("name") or ""),
            path=str(node.get("path") or ""),
            size_bytes=_int_or_none(node.get("size")),
            model=_clean(node.get("model")),
            vendor=_clean(node.get("vendor")),
            fstype=_clean(node.get("fstype")),
            label=_clean(node.get("label")),
            rm=bool(node.get("rm")),
            hotplug=bool(node.get("hotplug")),
            transport=_clean(node.get("tran")),
            read_only=bool(node.get("ro")),
            mountpoints=_mountpoints_of(node),
            partitions=_extract_partitions(node),
        )
        if disk.is_removable and not disk.carries_system:
            removable_disks.append(disk)

    return removable_disks


def get_removable_disks() -> list[RemovableDisk]:
    """Query lsblk and return attached removable drives."""
    if not shutil.which("lsblk"):
        return []
    try:
        res = subprocess.run(
            ["lsblk", "--json", "--bytes", "-o", LSBLK_COLUMNS],
            capture_output=True,
            text=True,
            timeout=LSBLK_TIMEOUT,
            check=False,
        )
    except (OSError, subprocess.SubprocessError):
        return []
    if res.returncode != 0:
        return []
    return parse_lsblk_removable(res.stdout)


def notify(summary: str, body: str = "", urgency: str = "normal") -> None:
    if not shutil.which("notify-send"):
        return
    cmd = ["notify-send", "-u", urgency, "-a", "Waybar Removable Drives", "-i", "drive-removable-media", summary]
    if body:
        cmd.append(body)
    try:
        subprocess.run(cmd, capture_output=True, timeout=3.0, check=False)
    except (OSError, subprocess.SubprocessError):
        pass


def build_tooltip(disks: list[RemovableDisk]) -> str:
    lines = ["<b>Removable Drives</b>"]
    for disk in disks:
        d_name = html.escape(disk.display_name)
        d_path = html.escape(disk.path)
        d_size = html.escape(human_size(disk.size_bytes))
        lines.append(f"• <b>{d_name}</b> ({d_path}, {d_size})")

        parts = disk.effective_partitions
        if not parts:
            lines.append("    <i>No partitions</i>")
            continue

        for part in parts:
            p_node = html.escape(part.node)
            p_label = f" \"{html.escape(part.label)}\"" if part.label else ""
            p_fs = html.escape(part.fstype or "raw")
            p_size = html.escape(human_size(part.size_bytes))
            indent = "    " + ("  " * part.depth)
            if part.is_locked_luks:
                lines.append(f"{indent}󰌾 <b>{p_node}</b>{p_label} ({p_fs}, {p_size}) — <b>Locked</b>")
            elif part.is_unlocked_luks:
                lines.append(f"{indent}󰌿 <b>{p_node}</b>{p_label} (LUKS, {p_size}) — Unlocked")
            elif part.is_mounted:
                mp = html.escape(part.mountpoint or "")
                lines.append(f"{indent}󰋊 <b>{p_node}</b>{p_label} ({p_fs}, {p_size}) — Mounted at {mp}")
            else:
                lines.append(f"{indent}󱊞 <b>{p_node}</b>{p_label} ({p_fs}, {p_size}) — Unmounted")

    lines.append("\n<i>• Click: open the drawer</i>")
    return "\n".join(lines)


def _drive_css_class(disks: list[RemovableDisk]) -> str:
    all_parts = [p for d in disks for p in d.effective_partitions]
    has_locked = any(p.is_locked_luks for p in all_parts)
    mounted_parts = [p for p in all_parts if p.is_mounted]
    if has_locked:
        return "locked"
    if mounted_parts:
        return "mounted"
    return "unmounted"


def render_status(disks: list[RemovableDisk]) -> dict[str, str]:
    """Return Waybar JSON payload for the compact drawer handle. Empty dict hides the module when no drives exist."""
    if not disks:
        return {}

    return {
        "text": f"󱊞  USB ({len(disks)})",
        "tooltip": build_tooltip(disks),
        "class": _drive_css_class(disks),
    }


def render_child(disks: list[RemovableDisk]) -> dict[str, str]:
    """Return Waybar JSON payload for the revealed drive management submodule."""
    if not disks:
        return {}

    all_parts = [p for d in disks for p in d.effective_partitions]
    has_locked = any(p.is_locked_luks for p in all_parts)
    mounted_parts = [p for p in all_parts if p.is_mounted]
    css = _drive_css_class(disks)

    if len(disks) == 1:
        disk = disks[0]
        label = disk.node
        if mounted_parts and mounted_parts[0].label:
            label = mounted_parts[0].label
        elif all_parts and all_parts[0].label:
            label = all_parts[0].label
        elif disk.label:
            label = disk.label

        icon = "󰌾" if has_locked else "󰋊"
        text = f"{icon}  {truncate_str(label, 16)}"
    else:
        icon = "󰌾" if has_locked else "󰋊"
        text = f"{icon}  Manage"

    return {
        "text": text,
        "tooltip": (
            "<b>Removable Drive Manager</b>\n"
            "• Left-click: Open Mount &amp; LUKS Manager (YAD)"
        ),
        "class": css,
    }


def render_storage_button(disks: list[RemovableDisk]) -> dict[str, str]:
    """Return Waybar JSON payload for the revealed SettUings Storage submodule."""
    if not disks:
        return {}

    return {
        "text": "⚙  Storage",
        "tooltip": (
            "<b>SettUings Storage</b>\n"
            "• Left-click: Open Storage Diagnostics &amp; Settings"
        ),
        "class": "storage",
    }


def _run_udisks(
    verb: str,
    device: str,
    passphrase: str | None = None,
) -> tuple[bool, str]:
    if not shutil.which("udisksctl"):
        return False, "udisksctl is not installed (apt install udisks2)"

    cmd = ["udisksctl", verb, "-b", device, "--no-user-interaction"]
    if passphrase is not None:
        cmd.extend(["--key-file", "/dev/stdin"])

    try:
        res = subprocess.run(
            cmd,
            input=passphrase,
            capture_output=True,
            text=True,
            timeout=UDISKS_TIMEOUT,
            check=False,
        )
    except (OSError, subprocess.SubprocessError) as exc:
        return False, f"udisksctl {verb} failed: {exc}"

    out = (res.stdout or "").strip()
    err = (res.stderr or "").strip()
    detail = out or err or f"exit {res.returncode}"
    return res.returncode == 0, detail


def mount_device(device: str) -> tuple[bool, str, str | None]:
    """Mount a partition via udisksctl."""
    ok, detail = _run_udisks("mount", device)
    if ok:
        m = MOUNTED_AT_RE.search(detail)
        mp = m.group("path") if m else None
        msg = f"Mounted {Path(device).name} at {mp}" if mp else f"Mounted {Path(device).name}"
        notify("Drive Mounted", msg)
        return True, msg, mp
    notify("Mount Failed", detail, urgency="critical")
    return False, detail, None


def unmount_device(device: str) -> tuple[bool, str]:
    """Unmount a partition via udisksctl."""
    ok, detail = _run_udisks("unmount", device)
    if ok:
        msg = f"Safely unmounted {Path(device).name}"
        notify("Drive Unmounted", msg)
        return True, msg
    notify("Unmount Failed", detail, urgency="critical")
    return False, detail


def unlock_device(
    device: str,
    passphrase: str,
    auto_mount: bool = True,
) -> tuple[bool, str, str | None]:
    """Unlock a LUKS container via udisksctl over stdin and optionally mount the cleartext volume."""
    if not passphrase:
        return False, "A passphrase is required to unlock LUKS container", None

    ok, detail = _run_udisks("unlock", device, passphrase=passphrase)
    if not ok:
        notify("LUKS Unlock Failed", detail, urgency="critical")
        return False, detail, None

    m = UNLOCKED_AS_RE.search(detail)
    cleartext = m.group("path") if m else None
    msg = f"Unlocked {Path(device).name}" + (f" as {cleartext}" if cleartext else "")

    if auto_mount and cleartext:
        m_ok, m_msg, _ = mount_device(cleartext)
        if m_ok:
            return True, f"{msg}; {m_msg}", cleartext

    notify("LUKS Unlocked", msg)
    return True, msg, cleartext


def lock_device(device: str) -> tuple[bool, str]:
    """Lock an unlocked LUKS container via udisksctl."""
    ok, detail = _run_udisks("lock", device)
    if ok:
        msg = f"Locked {Path(device).name}"
        notify("LUKS Locked", msg)
        return True, msg
    notify("LUKS Lock Failed", detail, urgency="critical")
    return False, detail


def prompt_passphrase_gui(device: str, label: str | None = None) -> str | None:
    """Prompt the user for a LUKS passphrase via yad or zenity."""
    disp = f"{device} ({label})" if label else device
    if shutil.which("yad"):
        try:
            res = subprocess.run(
                [
                    "yad",
                    "--entry",
                    "--hide-text",
                    "--title=Unlock LUKS Container",
                    "--window-icon=dialog-password",
                    *YAD_FLOAT_FLAGS,
                    "--width=380",
                    "--borders=12",
                    f"--text=Enter LUKS passphrase for <b>{html.escape(disp)}</b>:",
                    "--button=Cancel:1",
                    "--button=Unlock:0",
                ],
                capture_output=True,
                text=True,
                check=False,
            )
            if res.returncode == 0:
                return res.stdout.rstrip("\r\n")
            return None
        except (OSError, subprocess.SubprocessError):
            return None

    if shutil.which("zenity"):
        try:
            res = subprocess.run(
                [
                    "zenity",
                    "--password",
                    f"--title=Unlock {disp}",
                ],
                capture_output=True,
                text=True,
                check=False,
            )
            if res.returncode == 0:
                return res.stdout.rstrip("\r\n")
            return None
        except (OSError, subprocess.SubprocessError):
            return None

    return None


@dataclass
class ActionItem:
    action: str
    display_dev: str
    display_label: str
    display_fstype: str
    display_size: str
    display_status: str
    raw_path: str
    raw_label: str

    def __getitem__(self, index: int) -> str:
        return (
            self.action,
            self.display_dev,
            self.display_label,
            self.display_fstype,
            self.display_size,
            self.display_status,
            self.raw_path,
            self.raw_label,
        )[index]

    def to_yad_row(self) -> list[str]:
        return [
            self.action,
            self.display_dev,
            self.display_label,
            self.display_fstype,
            self.display_size,
            self.display_status,
            self.raw_path,
            self.raw_label,
        ]


def actionable_items(disks: list[RemovableDisk]) -> list[ActionItem]:
    """Build ActionItem rows with truncated display columns and raw target paths."""
    items: list[ActionItem] = []
    for disk in disks:
        parts = disk.effective_partitions
        for part in parts:
            node_name = Path(part.path).name or part.node
            display_dev = truncate_str(node_name, 16)
            raw_label = part.label or disk.display_name or ""
            display_label = truncate_str(raw_label, 16)
            display_fstype = "LUKS" if part.is_luks else truncate_str(part.fstype or "unknown", 10)
            display_size = human_size(part.size_bytes)

            if part.is_locked_luks:
                items.append(
                    ActionItem(
                        action="Unlock",
                        display_dev=display_dev,
                        display_label=display_label,
                        display_fstype=display_fstype,
                        display_size=display_size,
                        display_status="Locked LUKS",
                        raw_path=part.path,
                        raw_label=raw_label,
                    )
                )
            elif part.is_mounted:
                if part.mountpoint:
                    mp_name = Path(part.mountpoint).name or part.mountpoint
                    display_status = truncate_str(f"Mounted ({mp_name})", 18)
                else:
                    display_status = "Mounted"
                items.append(
                    ActionItem(
                        action="Unmount",
                        display_dev=display_dev,
                        display_label=display_label,
                        display_fstype=display_fstype,
                        display_size=display_size,
                        display_status=display_status,
                        raw_path=part.path,
                        raw_label=raw_label,
                    )
                )
            elif part.is_mountable_fs:
                items.append(
                    ActionItem(
                        action="Mount",
                        display_dev=display_dev,
                        display_label=display_label,
                        display_fstype=display_fstype,
                        display_size=display_size,
                        display_status="Unmounted",
                        raw_path=part.path,
                        raw_label=raw_label,
                    )
                )
            elif part.is_unlocked_luks:
                children_mounted = any(
                    c.parent_path == part.path and c.is_mounted for c in parts
                )
                if not children_mounted:
                    items.append(
                        ActionItem(
                            action="Lock",
                            display_dev=display_dev,
                            display_label=display_label,
                            display_fstype=display_fstype,
                            display_size=display_size,
                            display_status="Unlocked LUKS",
                            raw_path=part.path,
                            raw_label=raw_label,
                        )
                    )
    return items


def launch_settuings_storage() -> int:
    if shutil.which("settuings-launch"):
        subprocess.Popen(
            ["settuings-launch", "--view", "storage"],
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            start_new_session=True,
        )
        return 0
    return 1


def execute_action(action: str, device: str, label: str = "") -> int:
    if action == "Unlock":
        pw = prompt_passphrase_gui(device, label)
        if not pw:
            return 1
        ok, _, _ = unlock_device(device, pw, auto_mount=True)
        return 0 if ok else 1
    if action == "Mount":
        ok, _, _ = mount_device(device)
        return 0 if ok else 1
    if action == "Unmount":
        ok, _ = unmount_device(device)
        return 0 if ok else 1
    if action == "Lock":
        ok, _ = lock_device(device)
        return 0 if ok else 1
    return 1


def run_menu(disks: list[RemovableDisk]) -> int:
    """Display interactive drive menu via yad, or fallback to SettUings storage view."""
    if not disks:
        notify("Removable Drives", "No removable drives attached.")
        return 0

    if not shutil.which("yad"):
        return launch_settuings_storage()

    items = actionable_items(disks)
    if not items:
        return launch_settuings_storage()

    lookup_map: dict[str, tuple[str, str]] = {}
    for item in items:
        lookup_map[item.display_dev] = (item.raw_path, item.raw_label)

    cmd = [
        "yad",
        "--list",
        "--title=Removable Drives",
        "--window-icon=drive-removable-media",
        *YAD_FLOAT_FLAGS,
        "--width=780",
        "--height=280",
        "--borders=10",
        "--text=<b>Connected Removable Drives</b>\nSelect a partition to Unlock, Mount, Unmount, or Lock:",
        "--column=Action",
        "--column=Device",
        "--column=Label",
        "--column=Filesystem",
        "--column=Size",
        "--column=Status",
        "--column=DevPath:HD",
        "--column=RawLabel:HD",
        "--print-column=0",
        "--separator=|",
        "--button=SettUings Storage:2",
        "--button=Close:1",
        "--button=Run Action:0",
    ]

    for item in items:
        cmd.extend(item.to_yad_row())

    try:
        res = subprocess.run(cmd, capture_output=True, text=True, check=False)
    except (OSError, subprocess.SubprocessError):
        return launch_settuings_storage()

    if res.returncode == 2:
        return launch_settuings_storage()

    if res.returncode == 0 and res.stdout.strip():
        line = res.stdout.strip().splitlines()[0]
        fields = [f.strip() for f in line.split("|")]
        if len(fields) >= 2:
            act = fields[0]
            display_dev = fields[1]
            raw_dev = fields[6] if len(fields) >= 7 and fields[6] else None
            raw_lbl = fields[7] if len(fields) >= 8 else ""
            if not raw_dev:
                raw_dev, raw_lbl = lookup_map.get(display_dev, (display_dev, raw_lbl))
            return execute_action(act, raw_dev, raw_lbl)
        if len(items) == 1:
            return execute_action(items[0].action, items[0].raw_path, items[0].raw_label)

    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--handle", action="store_true", help="Render compact drawer handle status JSON (default)")
    parser.add_argument("--child", action="store_true", help="Render revealed drive manager submodule JSON")
    parser.add_argument("--storage-btn", action="store_true", help="Render revealed SettUings Storage submodule JSON")
    parser.add_argument("--menu", action="store_true", help="Open interactive GUI action menu")
    parser.add_argument("--mount", metavar="DEV", help="Mount the specified block device")
    parser.add_argument("--unmount", metavar="DEV", help="Unmount the specified block device")
    parser.add_argument("--unlock", metavar="DEV", help="Unlock the specified LUKS block device")
    parser.add_argument("--passphrase", help="Passphrase for --unlock (if omitted, prompts via GUI or stdin)")
    parser.add_argument("--no-auto-mount", action="store_true", help="Do not auto-mount after --unlock")
    parser.add_argument("--lock", metavar="DEV", help="Lock the specified LUKS container")
    args = parser.parse_args(argv)

    if args.mount:
        ok, msg, _ = mount_device(args.mount)
        print(msg, file=sys.stdout if ok else sys.stderr)
        return 0 if ok else 1

    if args.unmount:
        ok, msg = unmount_device(args.unmount)
        print(msg, file=sys.stdout if ok else sys.stderr)
        return 0 if ok else 1

    if args.unlock:
        pw = args.passphrase
        if pw is None:
            if not sys.stdin.isatty():
                pw = sys.stdin.read().rstrip("\r\n")
            else:
                pw = prompt_passphrase_gui(args.unlock)
        if not pw:
            print("No passphrase provided.", file=sys.stderr)
            return 1
        ok, msg, _ = unlock_device(args.unlock, pw, auto_mount=not args.no_auto_mount)
        print(msg, file=sys.stdout if ok else sys.stderr)
        return 0 if ok else 1

    if args.lock:
        ok, msg = lock_device(args.lock)
        print(msg, file=sys.stdout if ok else sys.stderr)
        return 0 if ok else 1

    disks = get_removable_disks()

    if args.menu:
        return run_menu(disks)

    if args.child:
        payload = render_child(disks)
    elif args.storage_btn:
        payload = render_storage_button(disks)
    else:
        payload = render_status(disks)

    print(json.dumps(payload, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    sys.exit(main())
