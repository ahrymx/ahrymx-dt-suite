"""PciService: the device list from sysfs, and the names lspci adds to it.

The enumeration half runs against a fake `/sys/bus/pci/devices` under tmp_path
(the `test_edid.py` pattern). The naming half patches both `subprocess.run`
**and** `shutil.which`, which is the lesson `test_storage_service.py` records:
the service asks `which` first, so a run mock on its own would pass while the
code under test never reached it.

The rule this file exists to defend: **a machine with no `pciutils` still sees
every device**. sysfs is the source and lspci is a decoration, so dropping the
decoration must cost names and nothing else -- not rows, not the grouping, and
not the order of the table.

Mutants applied to settuings/services/pci.py, suite run, file restored. Counts
measured, not guessed:

    short_slot keeps the `0000:` domain                        8 failures
    parse_lspci_mm takes fields[1] (the class) as the vendor   4
    base_class masks the wrong byte (>> 8 instead of >> 16)    4
    the name lookup tries only the long sysfs slot spelling    3
    the which() guard on lspci dropped                         2
    _class_rank returns a bare code, losing the preferred order 2
    class_name falls back to "" instead of the hex code        1
    _read_sysfs keeps a device with an unreadable class        1
    _driver_of uses Path.resolve() without the is_symlink gate 1
    a non-zero lspci exit treated as success                   1
    the "not installed" reason reduced to a bare None          1

Run against this file and `test_models.py` together, since five of those live
in the model rather than in the service.

`_driver_of uses Path.resolve() without the is_symlink gate` is the one worth
naming even at 1: `resolve()` on a missing path returns the path itself rather
than raising, so a device with no driver comes back named `"driver"` -- a
plausible string in a column where None was the truth, which is exactly the
shape of error the no-invention rule exists to stop.
"""

from __future__ import annotations

import subprocess

from settuings.services import pci as pci_module
from settuings.services.pci import PciService, class_name, parse_lspci_mm

# Three real slots off the host this was written on, abbreviated.
LSPCI_MM = """\
00:02.0 "VGA compatible controller" "Intel Corporation" "AlderLake-S GT1" -ra1 "Lenovo" "Device 1234"
00:14.0 "USB controller" "Intel Corporation" "Alder Lake-S PCH USB 3.2" -r11 "Intel" "Device 7270"
04:00.0 "Non-Volatile memory controller" "Samsung Electronics" "NVMe SSD 980" -r00
"""


def make_bus(tmp_path, devices):
    """A fake /sys/bus/pci/devices. `devices` maps slot -> field dict."""
    root = tmp_path / "devices"
    root.mkdir(parents=True, exist_ok=True)
    for slot, fields in devices.items():
        entry = root / slot
        entry.mkdir()
        for name, value in fields.items():
            if name == "driver":
                target = tmp_path / "modules" / value
                target.mkdir(parents=True, exist_ok=True)
                (entry / "driver").symlink_to(target)
            else:
                (entry / name).write_text(value + "\n", encoding="utf-8")
    return root


def service_for(tmp_path, monkeypatch, devices, *, lspci=None, rc=0, stderr=""):
    """A service pointed at a fake bus, with lspci present only if asked."""
    monkeypatch.setattr(pci_module, "PCI_DEVICES", make_bus(tmp_path, devices))

    if lspci is None:
        monkeypatch.setattr(pci_module.shutil, "which", lambda tool: None)
    else:
        monkeypatch.setattr(pci_module.shutil, "which", lambda tool: f"/usr/bin/{tool}")

        # Named apart from the parameters: a class body cannot see the
        # enclosing function's local of the same name.
        result = type("Result", (), {"returncode": rc, "stdout": lspci, "stderr": stderr})
        monkeypatch.setattr(pci_module.subprocess, "run", lambda *a, **k: result())
    return PciService()


ONE_OF_EACH = {
    "0000:00:02.0": {"class": "0x030000", "vendor": "0x8086", "device": "0x4c8a", "revision": "0x01", "driver": "i915"},
    "0000:00:14.0": {"class": "0x0c0330", "vendor": "0x8086", "device": "0x43ed", "driver": "xhci_hcd"},
    "0000:04:00.0": {"class": "0x010802", "vendor": "0x144d", "device": "0xa809", "driver": "nvme"},
}


# -- sysfs alone, which is the case that must never go blank ----------------


def test_every_device_is_listed_without_lspci(tmp_path, monkeypatch):
    service = service_for(tmp_path, monkeypatch, ONE_OF_EACH)
    state = service.get_state()

    assert [d.short_slot for d in state.devices] == ["04:00.0", "00:14.0", "00:02.0"]
    assert state.name_source is None
    assert "pciutils" in state.name_unavailable_reason


def test_a_missing_lspci_costs_names_and_nothing_else(tmp_path, monkeypatch):
    """The whole point of reading sysfs first: no names, but every row."""
    named = service_for(tmp_path / "a", monkeypatch, ONE_OF_EACH, lspci=LSPCI_MM)
    with_names = named.get_state()
    bare = service_for(tmp_path / "b", monkeypatch, ONE_OF_EACH)
    without = bare.get_state()

    assert [d.slot for d in with_names.devices] == [d.slot for d in without.devices]
    assert [d.ids for d in with_names.devices] == [d.ids for d in without.devices]
    assert [g for g, _ in named.grouped()] == [g for g, _ in bare.grouped()]
    assert all(d.device_name is None for d in without.devices)
    assert any(d.device_name for d in with_names.devices)


def test_ids_and_class_come_out_of_sysfs_hex(tmp_path, monkeypatch):
    service = service_for(tmp_path, monkeypatch, ONE_OF_EACH)
    nvme = next(d for d in service.get_state().devices if d.short_slot == "04:00.0")

    assert nvme.ids == "144d:a809"
    # Bare four-digit hex, the way lspci prints a pair, not 0x-prefixed.
    assert nvme.vendor_hex == "144d"
    assert nvme.class_code == 0x010802
    assert nvme.base_class == 0x01
    assert nvme.driver == "nvme"


def test_a_device_with_no_driver_reports_none_not_a_string(tmp_path, monkeypatch):
    """`Path.resolve()` on a missing symlink would make this the word "driver"."""
    service = service_for(
        tmp_path,
        monkeypatch,
        {"0000:00:08.0": {"class": "0x088000", "vendor": "0x8086", "device": "0x4c11"}},
    )
    (device,) = service.get_state().devices
    assert device.driver is None
    assert device.revision is None


def test_a_device_missing_its_identity_is_skipped(tmp_path, monkeypatch):
    """A row of three dashes with a slot on it tells nobody anything."""
    service = service_for(
        tmp_path,
        monkeypatch,
        {
            "0000:00:02.0": {"class": "0x030000", "vendor": "0x8086", "device": "0x4c8a"},
            "0000:00:99.0": {"class": "0x030000"},  # no vendor, no device
        },
    )
    assert [d.short_slot for d in service.get_state().devices] == ["00:02.0"]


def test_an_absent_bus_is_empty_and_does_not_raise(tmp_path, monkeypatch):
    monkeypatch.setattr(pci_module, "PCI_DEVICES", tmp_path / "nothing-here")
    monkeypatch.setattr(pci_module.shutil, "which", lambda tool: None)
    assert PciService().get_state().devices == []


# -- grouping and order, which must not depend on pciutils ------------------


def test_classes_are_named_from_the_spec_not_from_a_database():
    assert class_name(0x01) == "Mass storage"
    assert class_name(0x0C) == "Serial bus"
    # An unknown code prints as hex rather than guessing or going blank.
    assert class_name(0x7F) == "Class 0x7f"


def test_storage_and_bus_sort_above_bridges(tmp_path, monkeypatch):
    service = service_for(
        tmp_path,
        monkeypatch,
        {
            "0000:00:00.0": {"class": "0x060000", "vendor": "0x8086", "device": "0x4c43"},
            "0000:00:14.0": {"class": "0x0c0330", "vendor": "0x8086", "device": "0x43ed"},
            "0000:04:00.0": {"class": "0x010802", "vendor": "0x144d", "device": "0xa809"},
            "0000:07:00.0": {"class": "0x020000", "vendor": "0x8086", "device": "0x15f3"},
        },
    )
    assert [name for name, _ in service.grouped()] == [
        "Mass storage",
        "Serial bus",
        "Network",
        "Bridge",
    ]


def test_grouped_keeps_each_class_together(tmp_path, monkeypatch):
    service = service_for(
        tmp_path,
        monkeypatch,
        {
            "0000:00:02.0": {"class": "0x030000", "vendor": "0x8086", "device": "0x4c8a"},
            "0000:03:00.0": {"class": "0x030000", "vendor": "0x1002", "device": "0x747e"},
            "0000:04:00.0": {"class": "0x010802", "vendor": "0x144d", "device": "0xa809"},
        },
    )
    groups = dict(service.grouped())
    assert [d.short_slot for d in groups["Display"]] == ["00:02.0", "03:00.0"]
    assert len(groups["Mass storage"]) == 1


# -- the lspci half ---------------------------------------------------------


def test_names_are_matched_onto_the_sysfs_rows(tmp_path, monkeypatch):
    service = service_for(tmp_path, monkeypatch, ONE_OF_EACH, lspci=LSPCI_MM)
    state = service.get_state()
    by_slot = {d.short_slot: d for d in state.devices}

    assert state.name_source == "lspci"
    assert state.name_unavailable_reason is None
    assert by_slot["00:02.0"].vendor_name == "Intel Corporation"
    assert by_slot["00:02.0"].device_name == "AlderLake-S GT1"
    assert by_slot["04:00.0"].device_name == "NVMe SSD 980"


def test_lspci_is_matched_by_the_short_slot_sysfs_uses_the_long_one(tmp_path, monkeypatch):
    """sysfs says `0000:00:02.0`; lspci says `00:02.0` unless asked with -D."""
    service = service_for(tmp_path, monkeypatch, ONE_OF_EACH, lspci=LSPCI_MM)
    display = next(d for d in service.get_state().devices if d.slot == "0000:00:02.0")
    assert display.device_name == "AlderLake-S GT1"


def test_a_long_slot_spelling_also_matches(tmp_path, monkeypatch):
    """`lspci -Dmm` prints the domain. Both spellings are tried, so both work."""
    service = service_for(
        tmp_path,
        monkeypatch,
        ONE_OF_EACH,
        lspci='0000:00:02.0 "VGA" "Intel Corporation" "AlderLake-S GT1"\n',
    )
    display = next(d for d in service.get_state().devices if d.slot == "0000:00:02.0")
    assert display.device_name == "AlderLake-S GT1"


def test_the_class_field_is_never_taken_as_the_vendor():
    """Field 1 is the class name. Taking it would caption every row twice."""
    names = parse_lspci_mm(LSPCI_MM)
    assert names["00:02.0"] == ("Intel Corporation", "AlderLake-S GT1")
    assert "VGA compatible controller" not in str(names)


def test_a_short_or_unquotable_lspci_line_costs_only_itself():
    """One odd line must not cost the other twenty-six their names."""
    names = parse_lspci_mm(
        '00:02.0 "VGA" "Intel" "GT1"\n'
        "garbage\n"
        '00:14.0 "USB"\n'
        '04:00.0 "NVMe" "Samsung" "980"\n'
        'unterminated "quote\n'
    )
    assert sorted(names) == ["00:02.0", "04:00.0"]


def test_a_failed_lspci_is_a_named_reason_not_an_empty_page(tmp_path, monkeypatch):
    service = service_for(
        tmp_path, monkeypatch, ONE_OF_EACH, lspci="", rc=1, stderr="pcilib: Cannot open /proc/bus/pci"
    )
    state = service.get_state()

    assert len(state.devices) == 3
    assert state.name_source is None
    assert "Cannot open /proc/bus/pci" in state.name_unavailable_reason


def test_lspci_blowing_up_is_a_named_reason_too(tmp_path, monkeypatch):
    monkeypatch.setattr(pci_module, "PCI_DEVICES", make_bus(tmp_path, ONE_OF_EACH))
    monkeypatch.setattr(pci_module.shutil, "which", lambda tool: "/usr/bin/lspci")

    def boom(*args, **kwargs):
        raise subprocess.TimeoutExpired(cmd="lspci", timeout=2.0)

    monkeypatch.setattr(pci_module.subprocess, "run", boom)
    state = PciService().get_state()

    assert len(state.devices) == 3
    assert state.name_unavailable_reason is not None
    assert "lspci" in state.name_unavailable_reason


def test_lspci_that_parses_to_nothing_says_so(tmp_path, monkeypatch):
    service = service_for(tmp_path, monkeypatch, ONE_OF_EACH, lspci="\n\n")
    state = service.get_state()
    assert state.name_source is None
    assert state.name_unavailable_reason is not None


# -- the probe runs once ----------------------------------------------------


def test_the_bus_is_read_once_per_service(tmp_path, monkeypatch):
    """LazyState's contract: the constructor is free, the first read pays."""
    monkeypatch.setattr(pci_module, "PCI_DEVICES", make_bus(tmp_path, ONE_OF_EACH))
    monkeypatch.setattr(pci_module.shutil, "which", lambda tool: None)

    calls = []
    service = PciService()
    real = service._read_sysfs
    monkeypatch.setattr(service, "_read_sysfs", lambda: (calls.append(1), real())[1])

    assert calls == []
    service.get_state()
    service.get_state()
    service.grouped()
    assert calls == [1]
