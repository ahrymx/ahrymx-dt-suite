"""Unit tests for the Waybar removable drives script."""

from __future__ import annotations

import importlib.util
import json
import sys
import xml.etree.ElementTree as ET
from pathlib import Path
from unittest.mock import MagicMock, patch

PACKAGE_DIR = Path(__file__).resolve().parent.parent
SCRIPT_PATH = PACKAGE_DIR / "scripts" / "removable-drives.py"

spec = importlib.util.spec_from_file_location("removable_drives", SCRIPT_PATH)
assert spec is not None and spec.loader is not None
removable_drives = importlib.util.module_from_spec(spec)
sys.modules["removable_drives"] = removable_drives
spec.loader.exec_module(removable_drives)


SAMPLE_LSBLK_NONE = json.dumps(
    {
        "blockdevices": [
            {
                "name": "nvme0n1",
                "path": "/dev/nvme0n1",
                "type": "disk",
                "size": 1000204886016,
                "rm": False,
                "hotplug": False,
                "tran": "nvme",
                "model": "Samsung SSD 980",
                "vendor": None,
                "ro": False,
                "mountpoints": [None],
                "children": [
                    {
                        "name": "nvme0n1p1",
                        "path": "/dev/nvme0n1p1",
                        "type": "part",
                        "size": 536870912,
                        "fstype": "vfat",
                        "label": "EFI",
                        "uuid": "1234-5678",
                        "ro": False,
                        "mountpoints": ["/boot/efi"],
                    },
                    {
                        "name": "nvme0n1p2",
                        "path": "/dev/nvme0n1p2",
                        "type": "part",
                        "size": 999668015104,
                        "fstype": "ext4",
                        "label": "root",
                        "uuid": "abcd-ef01",
                        "ro": False,
                        "mountpoints": ["/"],
                    },
                ],
            }
        ]
    }
)


SAMPLE_LSBLK_USB_AND_LUKS = json.dumps(
    {
        "blockdevices": [
            {
                "name": "nvme0n1",
                "path": "/dev/nvme0n1",
                "type": "disk",
                "size": 1000204886016,
                "rm": False,
                "hotplug": False,
                "tran": "nvme",
                "mountpoints": ["/"],
            },
            {
                "name": "sdb",
                "path": "/dev/sdb",
                "type": "disk",
                "size": 32000000000,
                "rm": True,
                "hotplug": True,
                "tran": "usb",
                "vendor": "Kingston",
                "model": "DataTraveler",
                "ro": False,
                "mountpoints": [None],
                "children": [
                    {
                        "name": "sdb1",
                        "path": "/dev/sdb1",
                        "type": "part",
                        "size": 16000000000,
                        "fstype": "exfat",
                        "label": "WORK & PLAY",
                        "uuid": "1111-2222",
                        "ro": False,
                        "mountpoints": ["/run/media/him/WORK & PLAY"],
                    },
                    {
                        "name": "sdb2",
                        "path": "/dev/sdb2",
                        "type": "part",
                        "size": 16000000000,
                        "fstype": "crypto_LUKS",
                        "label": "VAULT",
                        "uuid": "3333-4444",
                        "ro": False,
                        "mountpoints": [None],
                    },
                ],
            },
        ]
    }
)


SAMPLE_LSBLK_UNLOCKED_LUKS = json.dumps(
    {
        "blockdevices": [
            {
                "name": "sdc",
                "path": "/dev/sdc",
                "type": "disk",
                "size": 64000000000,
                "rm": False,
                "hotplug": False,
                "tran": "usb",
                "vendor": "SanDisk",
                "model": "Extreme",
                "ro": False,
                "mountpoints": [None],
                "children": [
                    {
                        "name": "sdc1",
                        "path": "/dev/sdc1",
                        "type": "part",
                        "size": 64000000000,
                        "fstype": "crypto_LUKS",
                        "label": "SECRET",
                        "uuid": "9999-0000",
                        "ro": False,
                        "mountpoints": [None],
                        "children": [
                            {
                                "name": "luks-9999-0000",
                                "path": "/dev/mapper/luks-9999-0000",
                                "type": "crypt",
                                "size": 63900000000,
                                "fstype": "ext4",
                                "label": "SECRET_FS",
                                "uuid": "aaaa-bbbb",
                                "ro": False,
                                "mountpoints": [None],
                            }
                        ],
                    }
                ],
            }
        ]
    }
)


def test_hidden_when_no_removable_drives():
    disks = removable_drives.parse_lsblk_removable(SAMPLE_LSBLK_NONE)
    assert disks == []
    assert removable_drives.render_status(disks) == {}, "Handle must return empty dict when no drives are connected"
    assert removable_drives.render_child(disks) == {}, "Child module must return empty dict when no drives are connected"
    assert removable_drives.render_storage_button(disks) == {}, "Storage module must return empty dict when no drives are connected"


def test_excludes_removable_drive_carrying_system_root():
    payload = json.dumps(
        {
            "blockdevices": [
                {
                    "name": "sda",
                    "path": "/dev/sda",
                    "type": "disk",
                    "size": 64000000000,
                    "rm": True,
                    "hotplug": True,
                    "tran": "usb",
                    "children": [
                        {
                            "name": "sda1",
                            "path": "/dev/sda1",
                            "type": "part",
                            "fstype": "ext4",
                            "mountpoints": ["/"],
                        }
                    ],
                }
            ]
        }
    )
    disks = removable_drives.parse_lsblk_removable(payload)
    assert disks == []


def test_detects_usb_and_locked_luks():
    disks = removable_drives.parse_lsblk_removable(SAMPLE_LSBLK_USB_AND_LUKS)
    assert len(disks) == 1
    disk = disks[0]
    assert disk.node == "sdb"
    assert len(disk.partitions) == 2

    p1, p2 = disk.partitions
    assert p1.is_mounted is True
    assert p1.mountpoint == "/run/media/him/WORK & PLAY"
    assert p2.is_locked_luks is True

    status = removable_drives.render_status(disks)
    assert status["class"] == "locked"
    assert status["text"] == "󱊞  USB (1)"
    assert "Click: open the drawer" in status["tooltip"]

    # Tooltip must be valid Pango markup (properly escaped '&')
    ET.fromstring(f"<markup>{status['tooltip']}</markup>")

    child = removable_drives.render_child(disks)
    assert child["class"] == "locked"
    assert "󰌾" in child["text"]
    assert "WORK & PLAY" in child["text"]
    ET.fromstring(f"<markup>{child['tooltip']}</markup>")

    storage = removable_drives.render_storage_button(disks)
    assert storage["text"] == "⚙  Storage"
    ET.fromstring(f"<markup>{storage['tooltip']}</markup>")


def test_detects_unlocked_luks_and_actions():
    disks = removable_drives.parse_lsblk_removable(SAMPLE_LSBLK_UNLOCKED_LUKS)
    assert len(disks) == 1
    parts = disks[0].effective_partitions
    assert len(parts) == 2

    container, inner = parts
    assert container.is_unlocked_luks is True
    assert inner.is_mountable_fs is True
    assert inner.is_mounted is False

    items = removable_drives.actionable_items(disks)
    # Unlocked LUKS with unmounted child offers Lock on container and Mount on inner
    actions = [(item.action, item.raw_path) for item in items]
    assert ("Lock", "/dev/sdc1") in actions
    assert ("Mount", "/dev/mapper/luks-9999-0000") in actions

    # Display names are clean short nodes
    display_names = [(item.action, item.display_dev) for item in items]
    assert ("Lock", "sdc1") in display_names
    assert ("Mount", "luks-9999-0000") in display_names


def test_long_luks_mapper_and_label_truncation(monkeypatch):
    monkeypatch.setattr("shutil.which", lambda cmd: f"/usr/bin/{cmd}")
    long_payload = json.dumps(
        {
            "blockdevices": [
                {
                    "name": "sdb",
                    "path": "/dev/sdb",
                    "type": "disk",
                    "size": 64000000000,
                    "rm": True,
                    "hotplug": True,
                    "tran": "usb",
                    "children": [
                        {
                            "name": "sdb1",
                            "path": "/dev/sdb1",
                            "type": "part",
                            "size": 64000000000,
                            "fstype": "crypto_LUKS",
                            "label": "my_extremely_long_luks_vault_label",
                            "mountpoints": [None],
                            "children": [
                                {
                                    "name": "luks-17650f73-7f93-4b74-9b4c-f55042e10392",
                                    "path": "/dev/mapper/luks-17650f73-7f93-4b74-9b4c-f55042e10392",
                                    "type": "crypt",
                                    "size": 63900000000,
                                    "fstype": "ext4",
                                    "label": "moveable_data_backup_partition_extended",
                                    "mountpoints": ["/run/media/him/moveable_data_backup_partition_extended"],
                                }
                            ],
                        }
                    ],
                }
            ]
        }
    )
    disks = removable_drives.parse_lsblk_removable(long_payload)
    items = removable_drives.actionable_items(disks)
    assert len(items) == 1
    item = items[0]

    assert item.action == "Unmount"
    # Display device name must be truncated to <= 16 chars
    assert len(item.display_dev) <= 16
    assert item.display_dev.endswith("…")
    # Display label must be truncated to <= 16 chars
    assert len(item.display_label) <= 16
    assert item.display_label.endswith("…")
    # Status mountpoint must be truncated to <= 18 chars
    assert len(item.display_status) <= 18

    # Raw target path must remain un-truncated
    assert item.raw_path == "/dev/mapper/luks-17650f73-7f93-4b74-9b4c-f55042e10392"

    # Verify YAD command has --width=780 and hidden columns
    with patch("subprocess.run") as mock_run:
        # Mock user selecting the row
        mock_run.side_effect = [
            MagicMock(
                returncode=0,
                stdout=f"Unmount|{item.display_dev}|{item.display_label}|ext4|63.9G|{item.display_status}|{item.raw_path}|{item.raw_label}|\n",
                stderr="",
            ),
            MagicMock(returncode=0, stdout="Unmounted.\n", stderr=""),  # udisksctl unmount
            MagicMock(returncode=0, stdout="", stderr=""),  # notify-send
        ]
        ret = removable_drives.run_menu(disks)
        assert ret == 0

        yad_cmd = mock_run.call_args_list[0][0][0]
        assert "--width=780" in yad_cmd
        assert "--column=DevPath:HD" in yad_cmd
        assert "--column=RawLabel:HD" in yad_cmd

        # udisksctl unmount must receive the exact un-truncated path
        unmount_cmd = mock_run.call_args_list[1][0][0]
        assert unmount_cmd == [
            "udisksctl",
            "unmount",
            "-b",
            "/dev/mapper/luks-17650f73-7f93-4b74-9b4c-f55042e10392",
            "--no-user-interaction",
        ]


def test_whole_disk_filesystem_without_partitions():
    payload = json.dumps(
        {
            "blockdevices": [
                {
                    "name": "sdd",
                    "path": "/dev/sdd",
                    "type": "disk",
                    "size": 8000000000,
                    "fstype": "vfat",
                    "label": "THUMB",
                    "rm": True,
                    "hotplug": True,
                    "tran": "usb",
                    "mountpoints": [None],
                }
            ]
        }
    )
    disks = removable_drives.parse_lsblk_removable(payload)
    assert len(disks) == 1
    eff = disks[0].effective_partitions
    assert len(eff) == 1
    assert eff[0].path == "/dev/sdd"
    assert eff[0].label == "THUMB"

    status = removable_drives.render_status(disks)
    assert status["class"] == "unmounted"
    assert status["text"] == "󱊞  USB (1)"

    child = removable_drives.render_child(disks)
    assert child["class"] == "unmounted"
    assert child["text"] == "󰋊  THUMB"


def test_multiple_drives_compact_count_and_child():
    payload = json.dumps(
        {
            "blockdevices": [
                {
                    "name": "sdb",
                    "path": "/dev/sdb",
                    "type": "disk",
                    "size": 16000000000,
                    "fstype": "vfat",
                    "label": "DRIVE_A",
                    "rm": True,
                    "hotplug": True,
                    "tran": "usb",
                    "mountpoints": ["/run/media/him/DRIVE_A"],
                },
                {
                    "name": "sdc",
                    "path": "/dev/sdc",
                    "type": "disk",
                    "size": 32000000000,
                    "fstype": "exfat",
                    "label": "DRIVE_B",
                    "rm": True,
                    "hotplug": True,
                    "tran": "usb",
                    "mountpoints": [None],
                },
            ]
        }
    )
    disks = removable_drives.parse_lsblk_removable(payload)
    assert len(disks) == 2

    status = removable_drives.render_status(disks)
    assert status["class"] == "mounted"
    assert status["text"] == "󱊞  USB (2)"

    child = removable_drives.render_child(disks)
    assert child["class"] == "mounted"
    assert child["text"] == "󰋊  Manage"


def test_mount_device(monkeypatch):
    monkeypatch.setattr("shutil.which", lambda cmd: f"/usr/bin/{cmd}")
    with patch("subprocess.run") as mock_run:
        mock_run.return_value = MagicMock(
            returncode=0,
            stdout="Mounted /dev/sdb1 at /run/media/him/BACKUP.\n",
            stderr="",
        )
        ok, msg, mp = removable_drives.mount_device("/dev/sdb1")
        assert ok is True
        assert mp == "/run/media/him/BACKUP"
        assert "/run/media/him/BACKUP" in msg
        cmd_called = mock_run.call_args_list[0][0][0]
        assert cmd_called == ["udisksctl", "mount", "-b", "/dev/sdb1", "--no-user-interaction"]


def test_unmount_device(monkeypatch):
    monkeypatch.setattr("shutil.which", lambda cmd: f"/usr/bin/{cmd}")
    with patch("subprocess.run") as mock_run:
        mock_run.return_value = MagicMock(
            returncode=0,
            stdout="Unmounted /dev/sdb1.\n",
            stderr="",
        )
        ok, msg = removable_drives.unmount_device("/dev/sdb1")
        assert ok is True
        assert "sdb1" in msg
        cmd_called = mock_run.call_args_list[0][0][0]
        assert cmd_called == ["udisksctl", "unmount", "-b", "/dev/sdb1", "--no-user-interaction"]


def test_unlock_device_with_auto_mount(monkeypatch):
    monkeypatch.setattr("shutil.which", lambda cmd: f"/usr/bin/{cmd}")
    with patch("subprocess.run") as mock_run:
        mock_run.side_effect = [
            MagicMock(returncode=0, stdout="Unlocked /dev/sdb2 as /dev/dm-0.\n", stderr=""),
            MagicMock(returncode=0, stdout="Mounted /dev/dm-0 at /run/media/him/VAULT.\n", stderr=""),
            MagicMock(returncode=0, stdout="", stderr=""),  # notify-send
        ]
        ok, msg, cleartext = removable_drives.unlock_device("/dev/sdb2", "s3cret!", auto_mount=True)
        assert ok is True
        assert cleartext == "/dev/dm-0"
        assert "Mounted" in msg

        unlock_call = mock_run.call_args_list[0]
        assert unlock_call[0][0] == [
            "udisksctl",
            "unlock",
            "-b",
            "/dev/sdb2",
            "--no-user-interaction",
            "--key-file",
            "/dev/stdin",
        ]
        assert unlock_call[1]["input"] == "s3cret!"

        mount_call = mock_run.call_args_list[1]
        assert mount_call[0][0] == [
            "udisksctl",
            "mount",
            "-b",
            "/dev/dm-0",
            "--no-user-interaction",
        ]


def test_lock_device(monkeypatch):
    monkeypatch.setattr("shutil.which", lambda cmd: f"/usr/bin/{cmd}")
    with patch("subprocess.run") as mock_run:
        mock_run.return_value = MagicMock(
            returncode=0,
            stdout="Locked /dev/sdb2.\n",
            stderr="",
        )
        ok, msg = removable_drives.lock_device("/dev/sdb2")
        assert ok is True
        assert "sdb2" in msg
        cmd_called = mock_run.call_args_list[0][0][0]
        assert cmd_called == ["udisksctl", "lock", "-b", "/dev/sdb2", "--no-user-interaction"]


def test_yad_float_flags_and_click_bindings(monkeypatch):
    monkeypatch.setattr("shutil.which", lambda cmd: f"/usr/bin/{cmd}")
    disks = removable_drives.parse_lsblk_removable(SAMPLE_LSBLK_USB_AND_LUKS)

    # Verify handle tooltip instructs user to Click to open the drawer, no Middle-click or Hover
    tooltip = removable_drives.build_tooltip(disks)
    assert "Click: open the drawer" in tooltip
    assert "Middle-click" not in tooltip
    assert "hover" not in tooltip.lower()

    # Verify yad menu passes --window-type=dialog --fixed --center for floating on Sway
    with patch("subprocess.run") as mock_run:
        mock_run.return_value = MagicMock(returncode=1, stdout="", stderr="")
        removable_drives.run_menu(disks)
        yad_menu_cmd = mock_run.call_args_list[0][0][0]
        for flag in ("--window-type=dialog", "--fixed", "--center"):
            assert flag in yad_menu_cmd

    # Verify yad passphrase entry also passes floating flags
    with patch("subprocess.run") as mock_run:
        mock_run.return_value = MagicMock(returncode=0, stdout="secret\n", stderr="")
        pw = removable_drives.prompt_passphrase_gui("/dev/sdb2", "VAULT")
        assert pw == "secret"
        yad_pw_cmd = mock_run.call_args_list[0][0][0]
        for flag in ("--window-type=dialog", "--fixed", "--center"):
            assert flag in yad_pw_cmd

