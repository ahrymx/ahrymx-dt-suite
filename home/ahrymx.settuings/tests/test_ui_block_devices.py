"""Block Devices as two tabs: the PCI list, and the drive manager beside it.

The services are injected with fake sources so what the pages draw is
declared rather than whatever the machine running the suite reports -- the
`test_ui_diagnostics.py` pattern. For the Drives tab that matters more than
usual: the suite runs in a container with no udisks2 and no removable media, so
a page that read the real machine would be asserting against an empty table and
would pass with the removable/internal split broken.

What this file is defending, over and above "the pages build":

* **The group sits second to last, above Diagnostics.** That was the ask, and
  it is one list literal away from silently drifting.
* **`pci` and `drives` take ids that no other domain's page answers to.** Rule
  1 in `navigation.py`; `hardware` was the id this page wanted and could not
  have, because Diagnostics' CPU/memory tab already owns it.
* **A missing tool costs the actions, never the list.** With no `lspci` the
  hardware table still has every row; with no `udisksctl` the drives table
  still has every row and the buttons go disabled with a reason on screen.
* **Mount is never offered for something already mounted**, and Unmount is
  never offered for something that is not -- the two buttons are driven off
  the selected row, so a stale enablement is a call that cannot succeed.
* **Neither is offered for the system this is running from.** `/`, the paths
  it needs, and everything else on that disk: both buttons dead, and the row
  says which fact killed them. The refusal is asked of the service, so the
  grey-out and the block behind it cannot drift apart -- the mutant table in
  `test_blockdev_service.py` measures that pair together.

Mutants applied, suite run, files restored. Counts measured, not guessed,
against a baseline of 97 passing and 0 failing:

    app.py: the `drives` row dropped from _VIEW_SPECS           12 failures
    navigation.py: subcat id `pci` renamed to `hardware`         9
    app.py: the `pci` row dropped from _VIEW_SPECS               7
    views/pci.py: the table never filled                         4
    views/drives.py: the removable table filled from `fixed`     4
    views/drives.py: an unfocused table may steal the selection  4
    views/drives.py: the buttons never disabled                  3
    navigation.py: the group moved below Diagnostics             1
    views/drives.py: Mount offered for an already-mounted row     1
    views/drives.py: the action note swallowed instead of shown   1
    views/drives.py: an action does not rebuild the page          1
    views/drives.py: the note does not survive the rebuild        1
    views/pci.py: the names-unavailable reason never written      1
    views/pci.py: a vendor name used as the device name           1

Run against this file plus `test_ui_app`'s walk of every page,
`test_ui_redesign_navigation`'s tab arithmetic and `test_blockdev_service`,
which is where the double-digit counts come from -- those suites read the same
two tables.

**Three of these had to be repaired, and all three were this file's fault
rather than the mutant's** -- see the vacuous-sweep rule, which is why they
were re-measured rather than written up as equivalent:

* `the group moved below Diagnostics` measured 5 against an assertion that
  read `DOMAINS[-2:]`, and it was the **assertion** that was wrong, not the
  count: `register_domain` appends, so the tail of that list says what loaded
  last rather than what the menu looks like. The test passed alone and failed
  in the full suite, where `test_plugin_system` has registered Waybar by then
  -- the exact trap `test_ui_redesign_navigation` documents at its own mutant
  table. Asked of the SYSTEM section instead, the same mutant measures 1,
  which is the honest number: one assertion, about one thing.
* `a vendor name used as the device name` was asserted with no `lspci` at all,
  so the vendor name was None too and a dash was indistinguishable from the
  fallback. It now resolves a vendor and not a device, which is a real state:
  `pci.ids` knows a card's vendor prefix when its exact model postdates the
  database.
* `the note does not survive the rebuild` was only reachable through the
  refusal test, and a refusal deliberately does not rebuild. It took a test
  about a *successful* action, which is the case where the rebuild happens and
  the widget holding the message is thrown away.

**Two real defects were found by these tests, before any mutant ran:**

* **an unfocused table stole the selection.** A `DataTable` highlights its
  first row as rows are added, so the second table to fill moved the selection
  onto an internal drive and left Mount and Unmount aimed at it. A highlight
  is now only honoured from the table that has focus.
* **the rebuild erased the note the action had just written.** Reported on the
  page and then immediately thrown away by the rebuild that followed it.
"""

from __future__ import annotations

import pytest
from textual.widgets import Button, ContentSwitcher, DataTable, Input, Label, Static
from ui_helpers import enter_view, wait_built

from settuings.core.models import BlockDeviceState, PciState
from settuings.services import pci as pci_module
from settuings.services.blockdev import BlockDeviceService, parse_lsblk
from settuings.services.pci import PciService
from settuings.ui.app import _VIEW_SPECS, SettuiApp
from settuings.ui.navigation import (
    DOMAIN_MAP,
    SECTION_SYSTEM,
    domains_in_section,
    resolve_domain_and_subcat,
)
from settuings.wm.mock.backend import MockWMBackend
from tests.test_blockdev_service import MOUNTED_STICK, REAL_SHAPE, ROOT_INSIDE_LUKS
from tests.test_pci_service import LSPCI_MM, ONE_OF_EACH, make_bus


def _text(widget: Label | Static) -> str:
    return str(widget.render())


def _pci_service(tmp_path, named: bool = True, lspci: str | None = None) -> PciService:
    """Three declared devices, with or without lspci to name them.

    `lspci` overrides the captured output, for the cases where which names
    resolved is the point rather than whether any did.
    """
    bus = make_bus(tmp_path / "pci", ONE_OF_EACH)
    output = LSPCI_MM if lspci is None else lspci

    class Fake(PciService):
        def _read_sysfs(self):
            original = pci_module.PCI_DEVICES
            pci_module.PCI_DEVICES = bus
            try:
                return super()._read_sysfs()
            finally:
                pci_module.PCI_DEVICES = original

        def _read_names(self):
            if not named:
                return {}, None, "lspci is not installed (apt install pciutils)"
            return pci_module.parse_lspci_mm(output), "lspci", None

    return Fake()


def _blockdev_service(*, actions: bool = True, shape: str = REAL_SHAPE) -> BlockDeviceService:
    """The captured lsblk tree, with udisks2 present only if asked."""

    class Fake(BlockDeviceService):
        def _read_lsblk(self):
            return parse_lsblk(shape), None

        def _action_backend(self):
            if actions:
                return "udisks2", None
            return None, "udisksctl is not installed (apt install udisks2)"

    return Fake()


def _rows(table: DataTable) -> list[str]:
    """The first cell of every row, which is the device name in both tables."""
    return [str(table.get_row_at(index)[0]) for index in range(table.row_count)]


# -- where the group sits, and what its pages are called --------------------


def test_the_group_is_second_to_last_above_diagnostics():
    """The ask, in one assertion: 2nd to last, above System Diagnostics.

    Asked of the SYSTEM section rather than of DOMAINS, because a plugin
    registers itself by appending to DOMAINS -- so the tail of that list says
    what loaded last, not what the menu looks like. The first spelling of this
    test read `ids[-2:]` and passed alone and failed in the suite, which is
    the whole of the difference: something had registered waybar by then.
    """
    ids = [d.id for d in domains_in_section(SECTION_SYSTEM)]
    assert ids[-2:] == ["block_devices", "system"]


def test_the_group_is_two_tabs_in_this_order():
    assert DOMAIN_MAP["block_devices"].label == "💿  Devices"
    labels = [(s.id, s.label) for s in DOMAIN_MAP["block_devices"].subcategories]
    assert labels == [("pci", "PCI Devices"), ("drives", "Drives")]
    # A tab's label carries no icon: four columns each, and the pills row
    # silently drops a tab that does not fit.
    assert not any(any(ord(ch) > 0x2000 for ch in label) for _id, label in labels)


def test_neither_page_id_collides_with_another_domains_page():
    """Rule 1 in navigation.py. `hardware` is Diagnostics', so this took `pci`."""
    assert resolve_domain_and_subcat("pci") == ("block_devices", "pci")
    assert resolve_domain_and_subcat("drives") == ("block_devices", "drives")
    # Still Diagnostics', unchanged by this group existing.
    assert resolve_domain_and_subcat("hardware") == ("system", "hardware")
    assert resolve_domain_and_subcat("storage") == ("system", "storage")


def test_the_domain_id_is_not_also_a_page_id():
    """The `window_manager` shape, not the `audio` one -- rule 2's trap."""
    subcat_ids = {s.id for s in DOMAIN_MAP["block_devices"].subcategories}
    assert "block_devices" not in subcat_ids
    # It still opens the first tab, which is what a domain id is for.
    assert resolve_domain_and_subcat("block_devices") == ("block_devices", "pci")


def test_both_pages_are_registered_with_their_services():
    assert _VIEW_SPECS["pci"] == ("pci", "PciView", ("pci_service",))
    assert _VIEW_SPECS["drives"] == ("drives", "DrivesView", ("blockdev_service",))


# -- the PCI tab ------------------------------------------------------------


@pytest.mark.asyncio
async def test_both_tabs_build_and_are_reachable(tmp_path):
    app = SettuiApp(wm_backend=MockWMBackend(), initial_category="pci")
    app.pci_service = _pci_service(tmp_path)
    app.blockdev_service = _blockdev_service()
    async with app.run_test(size=(140, 45)) as pilot:
        await wait_built(app, pilot)
        switcher = app.query_one(ContentSwitcher)

        for view_id in ("pci", "drives"):
            await enter_view(app, pilot, view_id)
            await pilot.pause()
            assert switcher.current == view_id
            assert app.query_one(f"#{view_id}").is_built, f"{view_id} never built"


@pytest.mark.asyncio
async def test_pci_draws_every_device_and_its_driver(tmp_path):
    app = SettuiApp(wm_backend=MockWMBackend(), initial_category="pci")
    app.pci_service = _pci_service(tmp_path)
    async with app.run_test(size=(140, 45)) as pilot:
        await wait_built(app, pilot)
        table = app.query_one("#table-pci", DataTable)

        assert _rows(table) == ["04:00.0", "00:14.0", "00:02.0"]
        source = _text(app.query_one("#lbl-pci-source", Label))
        assert "3 devices" in source
        assert "lspci" in source
        # The whole row, to prove the names landed on the right device.
        display = table.get_row_at(2)
        assert "AlderLake-S GT1" in str(display[2])
        assert "8086:4c8a" in str(display[3])
        assert "i915" in str(display[4])


@pytest.mark.asyncio
async def test_pci_without_lspci_keeps_every_row_and_says_why(tmp_path):
    """The case that must never go blank: sysfs is the source, lspci a label."""
    app = SettuiApp(wm_backend=MockWMBackend(), initial_category="pci")
    app.pci_service = _pci_service(tmp_path, named=False)
    async with app.run_test(size=(140, 45)) as pilot:
        await wait_built(app, pilot)
        table = app.query_one("#table-pci", DataTable)

        assert _rows(table) == ["04:00.0", "00:14.0", "00:02.0"]
        assert "144d:a809" in str(table.get_row_at(0)[3])
        reason = _text(app.query_one("#lbl-pci-source", Label))
        assert "pciutils" in reason


@pytest.mark.asyncio
async def test_a_device_with_no_name_shows_a_dash_not_its_vendor(tmp_path):
    """"Intel Corporation" in a Device column reads as a resolved answer.

    The vendor is resolved here and the device is not, which is a real state:
    `pci.ids` knows the vendor prefix of a card whose exact model was added
    after the database on this machine was last updated. Asserting this with
    no lspci at all could not tell a dash from a fallback, because both names
    would be None -- measured 0 against the mutant that returns the vendor.
    """
    app = SettuiApp(wm_backend=MockWMBackend(), initial_category="pci")
    # Field 4 empty: a vendor lspci could name, a device it could not.
    app.pci_service = _pci_service(
        tmp_path, lspci='00:02.0 "VGA" "Intel Corporation" ""\n'
    )
    async with app.run_test(size=(140, 45)) as pilot:
        await wait_built(app, pilot)
        table = app.query_one("#table-pci", DataTable)
        display = next(
            index
            for index in range(table.row_count)
            if str(table.get_row_at(index)[0]) == "00:02.0"
        )
        assert str(table.get_row_at(display)[2]) == "—"


@pytest.mark.asyncio
async def test_pci_detail_follows_the_highlighted_row(tmp_path):
    app = SettuiApp(wm_backend=MockWMBackend(), initial_category="pci")
    app.pci_service = _pci_service(tmp_path)
    async with app.run_test(size=(140, 45)) as pilot:
        await wait_built(app, pilot)
        table = app.query_one("#table-pci", DataTable)
        detail = app.query_one("#lbl-pci-detail", Static)

        assert "04:00.0" in _text(detail)
        table.move_cursor(row=2)
        await pilot.pause()
        assert "00:02.0" in _text(detail)
        assert "i915" in _text(detail)


# -- the Drives tab ---------------------------------------------------------


@pytest.mark.asyncio
async def test_drives_splits_removable_from_internal():
    """The ask: categorise by whether the device is removable."""
    app = SettuiApp(wm_backend=MockWMBackend(), initial_category="drives")
    app.blockdev_service = _blockdev_service()
    async with app.run_test(size=(140, 45)) as pilot:
        await wait_built(app, pilot)

        removable = _rows(app.query_one("#table-removable", DataTable))
        fixed = _rows(app.query_one("#table-fixed", DataTable))

        # The USB stick reports rm=false, hotplug=true -- it belongs on top.
        assert removable == ["sdb1"]
        # Swap is not offered, and the whole-disk node of a partitioned drive
        # is not either.
        assert fixed == ["nvme0n1p1", "nvme0n1p3"]
        assert "nvme0n1p2" not in fixed
        assert "nvme0n1" not in fixed


@pytest.mark.asyncio
async def test_an_unmounted_removable_row_offers_mount_and_not_unmount():
    app = SettuiApp(wm_backend=MockWMBackend(), initial_category="drives")
    app.blockdev_service = _blockdev_service()
    async with app.run_test(size=(140, 45)) as pilot:
        await wait_built(app, pilot)
        # sdb1 is first and unmounted in the fixture.
        assert app.query_one("#btn-mount", Button).disabled is False
        assert app.query_one("#btn-unmount", Button).disabled is True
        # Nothing is mounted there, so there is nothing to link to yet.
        assert app.query_one("#btn-link", Button).disabled is True


@pytest.mark.asyncio
async def test_a_mounted_row_offers_unmount_and_not_mount():
    """A mounted removable drive: Unmount live, Mount dead.

    Asserted on a stick rather than on an internal drive, which is what this
    test used to use: the only mounted rows in the captured host shape are the
    system's own, and those are now refused outright. Reaching for one of them
    here would be asserting that the guard does not work.
    """
    app = SettuiApp(wm_backend=MockWMBackend(), initial_category="drives")
    app.blockdev_service = _blockdev_service(shape=MOUNTED_STICK)
    async with app.run_test(size=(140, 45)) as pilot:
        await wait_built(app, pilot)
        # The removable table, where the build already parks the cursor.
        assert _rows(app.query_one("#table-removable", DataTable)) == ["sdb1"]

        assert app.query_one("#btn-mount", Button).disabled is True
        assert app.query_one("#btn-unmount", Button).disabled is False
        assert app.query_one("#btn-link", Button).disabled is False
        detail = _text(app.query_one("#lbl-drive-detail", Static))
        assert "/dev/sdb1" in detail
        assert "removable" in detail


@pytest.mark.asyncio
async def test_a_note_about_one_drive_does_not_outlive_the_selection():
    """What the last action said is about a row, not about the page.

    The refusal reason for a protected row is shown in the same place an
    action's result goes, and an action's result is kept deliberately so the
    rebuild that follows it does not wipe the message. Both rules are right
    and together they hid the refusal: press anything, then select `/`, and
    the stale "could not be mounted" sat where "this is your system disk"
    needed to be. Moving the selection clears it.
    """
    app = SettuiApp(wm_backend=MockWMBackend(), initial_category="drives")
    app.blockdev_service = _blockdev_service()
    async with app.run_test(size=(140, 45)) as pilot:
        await wait_built(app, pilot)

        # Pressed rather than clicked: the button sits below the fold at this
        # size, and a click that lands on nothing reports no note for a reason
        # that has nothing to do with this test.
        app.query_one("#btn-mount", Button).press()
        await pilot.pause()
        assert _text(app.query_one("#lbl-action-note", Label)).strip() != ""

        table = app.query_one("#table-fixed", DataTable)
        table.focus()
        await pilot.pause()
        table.move_cursor(row=1)  # nvme0n1p3, mounted at /
        await pilot.pause()

        note = _text(app.query_one("#lbl-action-note", Label))
        assert "cannot be mounted or unmounted" in note


@pytest.mark.asyncio
async def test_the_root_filesystem_offers_neither_button():
    """The ask: `/` cannot be unmounted, and it cannot be attempted.

    Both buttons dead, and the row says why -- a disabled button with no
    explanation reads as a broken page, which is how you get somebody
    reaching for the command line to do the thing the page was protecting
    them from.
    """
    app = SettuiApp(wm_backend=MockWMBackend(), initial_category="drives")
    app.blockdev_service = _blockdev_service()
    async with app.run_test(size=(140, 45)) as pilot:
        await wait_built(app, pilot)
        table = app.query_one("#table-fixed", DataTable)
        # Focused first, then paused, then moved: an unfocused table's
        # highlight is ignored by design, and focus lands a turn later.
        table.focus()
        await pilot.pause()
        table.move_cursor(row=1)  # nvme0n1p3, mounted at /
        await pilot.pause()

        assert app.query_one("#btn-mount", Button).disabled is True
        assert app.query_one("#btn-unmount", Button).disabled is True
        note = _text(app.query_one("#lbl-action-note", Label))
        assert "cannot be mounted or unmounted" in note
        assert "mounted at /" in note


@pytest.mark.asyncio
async def test_the_efi_partition_on_the_system_disk_offers_neither_button():
    """Not only the row holding `/`: everything on the drive that holds it."""
    app = SettuiApp(wm_backend=MockWMBackend(), initial_category="drives")
    app.blockdev_service = _blockdev_service()
    async with app.run_test(size=(140, 45)) as pilot:
        await wait_built(app, pilot)
        table = app.query_one("#table-fixed", DataTable)
        table.focus()
        await pilot.pause()
        # Row 0 is nvme0n1p1 at /boot/efi. The cursor already sits there, so
        # the selection is set directly rather than by a move that emits no
        # highlight event.
        table.move_cursor(row=1)
        await pilot.pause()
        table.move_cursor(row=0)
        await pilot.pause()

        assert _rows(table)[0] == "nvme0n1p1"
        assert app.query_one("#btn-mount", Button).disabled is True
        assert app.query_one("#btn-unmount", Button).disabled is True
        note = _text(app.query_one("#lbl-action-note", Label))
        assert "/boot/efi" in note


@pytest.mark.asyncio
async def test_a_locked_luks_stick_says_it_must_be_unlocked_first():
    """It is listed, it is selectable, and Mount is dead with the reason why.

    The row is kept rather than hidden: a locked container is the thing
    somebody is looking for when they plug an encrypted stick in, and a page
    that silently omitted it would read as "the drive is not detected".
    """
    app = SettuiApp(wm_backend=MockWMBackend(), initial_category="drives")
    app.blockdev_service = _blockdev_service(shape=ROOT_INSIDE_LUKS)
    async with app.run_test(size=(140, 45)) as pilot:
        await wait_built(app, pilot)
        assert _rows(app.query_one("#table-removable", DataTable)) == ["sdb1"]

        assert app.query_one("#btn-mount", Button).disabled is True
        assert app.query_one("#btn-unmount", Button).disabled is True
        assert app.query_one("#btn-unlock", Button).disabled is False
        note = _text(app.query_one("#lbl-action-note", Label))
        assert "locked LUKS container" in note
        assert "udisksctl unlock" in note


@pytest.mark.asyncio
async def test_unlocking_a_luks_stick_opens_modal_dialog_and_rebuilds_with_inner_row():
    """Pressing Unlock opens LuksUnlockDialog, passes the passphrase to unlock(), and rebuilds."""
    from settuings.ui.dialogs.luks_dialog import LuksUnlockDialog

    service = _blockdev_service(shape=ROOT_INSIDE_LUKS)
    unlocked = {"done": False, "calls": []}

    def unlock(path: str, passphrase: str):
        from settuings.core.models import MountOutcome

        unlocked["calls"].append((path, passphrase))
        unlocked["done"] = True
        return MountOutcome(
            ok=True,
            message="Unlocked as /dev/mapper/luks-stick",
            mountpoint="/dev/mapper/luks-stick",
        )

    def read(self=service):
        shape = ROOT_INSIDE_LUKS
        if unlocked["done"]:
            shape = shape.replace(
                '''{"name":"sdb1","path":"/dev/sdb1","type":"part","size":63999000000,
           "fstype":"crypto_LUKS","label":null,"uuid":"stick-luks","mountpoints":[null],
           "rm":true,"ro":false,"hotplug":true}''',
                '''{"name":"sdb1","path":"/dev/sdb1","type":"part","size":63999000000,
           "fstype":"crypto_LUKS","label":null,"uuid":"stick-luks","mountpoints":[null],
           "rm":true,"ro":false,"hotplug":true,
           "children":[
              {"name":"luks-stick","path":"/dev/mapper/luks-stick","type":"crypt",
               "size":63900000000,"fstype":"ext4","label":"VAULT","mountpoints":[null],
               "rm":true,"ro":false,"hotplug":true}
           ]}''',
            )
        return parse_lsblk(shape), None

    def lock(path: str):
        from settuings.core.models import MountOutcome

        unlocked["calls"].append((path, None))
        unlocked["done"] = False
        return MountOutcome(ok=True, message="Locked sdb1")

    service.unlock = unlock
    service.lock = lock
    service._read_lsblk = read

    app = SettuiApp(wm_backend=MockWMBackend(), initial_category="drives")
    app.blockdev_service = service
    async with app.run_test(size=(140, 45)) as pilot:
        await wait_built(app, pilot)
        assert _rows(app.query_one("#table-removable", DataTable)) == ["sdb1"]
        btn_unlock = app.query_one("#btn-unlock", Button)
        assert str(btn_unlock.label) == "Unlock"
        assert btn_unlock.disabled is False

        btn_unlock.press()
        await pilot.pause()
        assert isinstance(app.screen, LuksUnlockDialog)

        inp = app.screen.query_one("#input-luks-passphrase", Input)
        assert inp.password is True
        inp.value = "my-secret-passphrase"
        app.screen.query_one("#btn-dialog-unlock", Button).press()
        for _ in range(8):
            await pilot.pause()

        assert unlocked["calls"] == [("/dev/sdb1", "my-secret-passphrase")]
        table = app.query_one("#table-removable", DataTable)
        assert _rows(table) == [
            "sdb1",
            "└─ luks-stick",
        ]
        btn_unlock = app.query_one("#btn-unlock", Button)
        assert str(btn_unlock.label) == "Lock"
        assert btn_unlock.disabled is False
        assert app.query_one("#btn-mount", Button).disabled is True
        note = _text(app.query_one("#lbl-action-note", Label))
        assert "Unlocked as /dev/mapper/luks-stick" in note

        # Selecting the indented child shows its parent container and keeps Lock enabled
        table.focus()
        await pilot.pause()
        table.move_cursor(row=1)
        await pilot.pause()
        detail = _text(app.query_one("#lbl-drive-detail", Static))
        assert "/dev/sdb1" in detail
        assert app.query_one("#btn-mount", Button).disabled is False
        btn_unlock = app.query_one("#btn-unlock", Button)
        assert str(btn_unlock.label) == "Lock"
        assert btn_unlock.disabled is False

        # Pressing Lock locks the container and restores the Unlock button
        btn_unlock.press()
        for _ in range(8):
            await pilot.pause()
        assert _rows(app.query_one("#table-removable", DataTable)) == ["sdb1"]
        btn_unlock = app.query_one("#btn-unlock", Button)
        assert str(btn_unlock.label) == "Unlock"
        assert btn_unlock.disabled is False


@pytest.mark.asyncio
async def test_without_udisks2_the_list_stays_and_the_buttons_do_not():
    """A missing tool costs the actions. It must never cost the list."""
    app = SettuiApp(wm_backend=MockWMBackend(), initial_category="drives")
    app.blockdev_service = _blockdev_service(actions=False)
    async with app.run_test(size=(140, 45)) as pilot:
        await wait_built(app, pilot)

        assert _rows(app.query_one("#table-removable", DataTable)) == ["sdb1"]
        assert _rows(app.query_one("#table-fixed", DataTable)) == ["nvme0n1p1", "nvme0n1p3"]
        assert app.query_one("#btn-mount", Button).disabled is True
        assert app.query_one("#btn-unmount", Button).disabled is True
        assert "udisks2" in _text(app.query_one("#lbl-removable-note", Label))


@pytest.mark.asyncio
async def test_a_refused_mount_is_reported_in_udisks2s_own_words():
    """A polkit refusal names the action it denied. That sentence is the answer."""
    refusal = (
        "GDBus.Error:org.freedesktop.UDisks2.Error.NotAuthorized: Not authorized "
        "(polkit authority: org.freedesktop.udisks2.filesystem-mount-system)"
    )
    service = _blockdev_service()

    def refuse(path):
        from settuings.core.models import MountOutcome

        return MountOutcome(ok=False, message="sdb1 could not be mounted", detail=refusal)

    service.mount = refuse

    app = SettuiApp(wm_backend=MockWMBackend(), initial_category="drives")
    app.blockdev_service = service
    async with app.run_test(size=(140, 45)) as pilot:
        await wait_built(app, pilot)
        app.query_one("#btn-mount", Button).press()
        await pilot.pause()
        await pilot.pause()

        note = _text(app.query_one("#lbl-action-note", Label))
        assert "filesystem-mount-system" in note


@pytest.mark.asyncio
async def test_a_successful_mount_rebuilds_so_the_row_changes():
    """A mount changes the row, the links list, and which button makes sense."""
    service = _blockdev_service()
    mounted = {"done": False}

    def mount(path):
        from settuings.core.models import MountOutcome

        mounted["done"] = True
        return MountOutcome(ok=True, message="Mounted at /run/media/u/BACKUP",
                            mountpoint="/run/media/u/BACKUP")

    def read(self=service):
        shape = REAL_SHAPE
        if mounted["done"]:
            shape = shape.replace('"mountpoints":[null]', '"mountpoints":["/run/media/u/BACKUP"]')
        return parse_lsblk(shape), None

    service.mount = mount
    service._read_lsblk = read

    app = SettuiApp(wm_backend=MockWMBackend(), initial_category="drives")
    app.blockdev_service = service
    async with app.run_test(size=(140, 45)) as pilot:
        await wait_built(app, pilot)
        table = app.query_one("#table-removable", DataTable)
        assert str(table.get_row_at(0)[4]) == "—"

        app.query_one("#btn-mount", Button).press()
        for _ in range(8):
            await pilot.pause()

        table = app.query_one("#table-removable", DataTable)
        assert str(table.get_row_at(0)[4]) == "/run/media/u/BACKUP"
        assert app.query_one("#btn-unmount", Button).disabled is False


@pytest.mark.asyncio
async def test_what_an_action_said_survives_the_rebuild_it_causes():
    """A success rebuilds the page, which throws the note's widget away.

    Without the note being remembered on the view, the page erased its own
    answer a few milliseconds after writing it -- and the note is the half of
    the report that is still readable once the toast has faded. The refusal
    test cannot measure this, because a refusal deliberately does not rebuild.
    """
    service = _blockdev_service()

    def mount(path):
        from settuings.core.models import MountOutcome

        return MountOutcome(
            ok=True, message="Mounted at /run/media/u/BACKUP",
            mountpoint="/run/media/u/BACKUP",
        )

    service.mount = mount

    app = SettuiApp(wm_backend=MockWMBackend(), initial_category="drives")
    app.blockdev_service = service
    async with app.run_test(size=(140, 45)) as pilot:
        await wait_built(app, pilot)
        app.query_one("#btn-mount", Button).press()
        for _ in range(8):
            await pilot.pause()

        # A fresh query: the label the message was written to no longer exists.
        note = _text(app.query_one("#lbl-action-note", Label))
        assert "/run/media/u/BACKUP" in note


@pytest.mark.asyncio
async def test_the_page_says_a_mount_point_here_is_a_symlink(tmp_path, monkeypatch):
    """Calling it "setting the mount point" would be a lie about the disk."""
    from settuings.core import settings_file

    monkeypatch.setattr(settings_file, "SETTINGS_PATH", tmp_path / "settings.json")
    app = SettuiApp(wm_backend=MockWMBackend(), initial_category="drives")
    app.blockdev_service = _blockdev_service()
    async with app.run_test(size=(140, 45)) as pilot:
        await wait_built(app, pilot)
        hints = " ".join(_text(label) for label in app.query(Label))

        assert "symlink" in hints
        assert "fstab" in hints
        # The directory is shown, and it is editable.
        base = app.query_one("#input-mount-base", Input)
        assert base.value.endswith("/mnt")


@pytest.mark.asyncio
async def test_an_empty_removable_table_says_so_rather_than_looking_broken(tmp_path, monkeypatch):
    from settuings.core import settings_file

    monkeypatch.setattr(settings_file, "SETTINGS_PATH", tmp_path / "settings.json")
    only_internal = REAL_SHAPE[: REAL_SHAPE.index('{"name":"sdb"')].rstrip().rstrip(",") + "]}"

    app = SettuiApp(wm_backend=MockWMBackend(), initial_category="drives")
    app.blockdev_service = _blockdev_service(shape=only_internal)
    async with app.run_test(size=(140, 45)) as pilot:
        await wait_built(app, pilot)

        assert _rows(app.query_one("#table-removable", DataTable)) == []
        note = _text(app.query_one("#lbl-removable-note", Label))
        assert "Nothing removable" in note


@pytest.mark.asyncio
async def test_the_pages_survive_a_service_that_reads_a_bare_machine():
    """Neither page may throw where there is nothing to show."""
    app = SettuiApp(wm_backend=MockWMBackend(), initial_category="pci")

    class EmptyPci(PciService):
        def _load_state(self) -> None:
            self._state = PciState(name_unavailable_reason="nothing here")

    class EmptyBlock(BlockDeviceService):
        def _load_state(self) -> None:
            self._state = BlockDeviceState(action_unavailable_reason="nothing here")

    app.pci_service = EmptyPci()
    app.blockdev_service = EmptyBlock()
    async with app.run_test(size=(140, 45)) as pilot:
        await wait_built(app, pilot)
        assert app.query_one("#pci").is_built
        assert _rows(app.query_one("#table-pci", DataTable)) == []
        assert "No PCI devices" in _text(app.query_one("#lbl-pci-source", Label))

        await enter_view(app, pilot, "drives")
        assert app.query_one("#drives").is_built
        assert _rows(app.query_one("#table-removable", DataTable)) == []


@pytest.mark.asyncio
async def test_mouse_down_during_drives_rebuild_does_not_crash_on_detached_widget():
    """A click arriving mid-rebuild while #lbl-drive-detail is detached must not crash."""
    import asyncio

    from textual import events

    app = SettuiApp(wm_backend=MockWMBackend(), initial_category="drives")
    app.blockdev_service = _blockdev_service()
    async with app.run_test(size=(187, 45)) as pilot:
        await wait_built(app, pilot)
        lbl = app.query_one("#lbl-drive-detail", Static)
        x = lbl.region.x + 2
        y = lbl.region.y + 1

        view = app.query_one("#drives")
        task = asyncio.create_task(view._body.rebuild())
        for _ in range(10):
            await asyncio.sleep(0)
            ev = events.MouseDown(
                None,
                x=x,
                y=y,
                delta_x=0,
                delta_y=0,
                button=1,
                shift=False,
                meta=False,
                ctrl=False,
                screen_x=x,
                screen_y=y,
            )
            await app.on_event(ev)
        await task
        await pilot.pause()
        assert view.is_built

