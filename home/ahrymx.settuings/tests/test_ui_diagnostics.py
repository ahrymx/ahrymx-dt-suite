"""System Diagnostics as three tabs, and the Refresh button that used to lie.

Split from `test_ui_app.py`, which walks every page once to prove it builds;
these are the assertions specific to the pages this change created and to the
one defect it fixed. The services are injected with fake roots so the readings
are declared, not whatever the machine running the suite happens to report --
except on the Overview page, where the point is a *count* of reads and not
their content.

Mutants applied, suite run, files restored. Counts measured, not guessed:

    views/system.py: Refresh notifies but does not rebuild (the old code) 1 failure
    views/storage.py: the SMART reason swallowed instead of shown          1
    views/storage.py: the drives table never filled                       1
    views/storage.py: a None counter printed as 0 rather than an em dash   1
    views/storage.py: Refresh does not ask for a fresh SMART log          1
    views/hardware.py: the sensor table's failure swallowed               1
    views/hardware.py: the source line never written                      1
    navigation.py: Diagnostics back to a single tab                       6
    app.py: the storage row dropped from _VIEW_SPECS                      3
    app.py: the hardware row dropped from _VIEW_SPECS                     2

The 6 and the 3 are this file plus `test_ui_app`'s walk of every page and
`test_ui_redesign_navigation`'s tab arithmetic, which read the same tables.

**Two of these measured 0 at first, and only one was the mutant's fault.**
`Refresh does not ask for a fresh SMART log` was untested plumbing. The sensor
one was a weak test: it asserted "rows, or else a message", which passes
whichever happens -- and since this container's sensors always answer, the
exception arm was never entered at all. It is now two tests, one of which
injects a service that raises. See the vacuous-sweep rule: a test proves
nothing until a mutant has been measured against it.
"""

from __future__ import annotations

from pathlib import Path

import pytest
from textual.widgets import Button, ContentSwitcher, DataTable, Label
from ui_helpers import enter_view, wait_built

from settuings.services.sensors import SensorService
from settuings.services.storage import StorageService
from settuings.ui.app import SettuiApp
from settuings.ui.navigation import DOMAIN_MAP, resolve_domain_and_subcat
from settuings.wm.mock.backend import MockWMBackend

NVME_SECTORS = 1953525168


def _text(widget: Label) -> str:
    return str(widget.render())


def _write(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")


def _storage_service(tmp_path: Path) -> StorageService:
    """Two drives from a fake sysfs, and nothing that can read a SMART log."""
    sys_block = tmp_path / "sys" / "block"
    sys_nvme = tmp_path / "sys" / "class" / "nvme"

    _write(sys_block / "nvme0n1" / "size", f"{NVME_SECTORS}\n")
    _write(sys_block / "nvme0n1" / "queue" / "rotational", "0\n")
    (sys_block / "nvme0n1" / "nvme0n1p1").mkdir(parents=True)
    _write(sys_nvme / "nvme0" / "model", "Samsung SSD 980 1TB\n")
    _write(sys_nvme / "nvme0" / "serial", "S649NF0R954170H\n")
    _write(sys_nvme / "nvme0" / "hwmon3" / "temp1_input", "37850\n")

    _write(sys_block / "sdb" / "size", "7814037168\n")
    _write(sys_block / "sdb" / "queue" / "rotational", "1\n")
    _write(sys_block / "sdb" / "device" / "model", "WDC WD40EFRX\n")

    mounts = tmp_path / "mounts"
    _write(mounts, "/dev/nvme0n1p1 /home ext4 rw 0 0\n")

    return StorageService(
        sys_block_root=str(sys_block),
        sys_nvme_root=str(sys_nvme),
        mounts_path=str(mounts),
        allow_smartctl=False,
    )


def _sensor_service(tmp_path: Path) -> SensorService:
    """One NVMe temperature and one chassis fan, from a fake hwmon tree."""
    root = tmp_path / "hwmon"
    _write(root / "hwmon1" / "name", "nvme\n")
    _write(root / "hwmon1" / "temp1_input", "37850\n")
    _write(root / "hwmon1" / "temp1_label", "Composite\n")
    _write(root / "hwmon1" / "temp1_crit", "84000\n")
    _write(root / "hwmon2" / "name", "nct6798\n")
    _write(root / "hwmon2" / "fan1_input", "931\n")
    _write(root / "hwmon2" / "fan1_label", "Chassis\n")
    return SensorService(hwmon_root=str(root), prefer_lm_sensors=False)


def test_diagnostics_is_three_tabs_in_this_order():
    """Overview first, because `--view system` has to keep landing on it.

    waybar's clock and memory pills deep-link to `settuings --view system`, and
    a domain id resolves to its *first* subcategory.
    """
    labels = [(s.id, s.label) for s in DOMAIN_MAP["system"].subcategories]
    assert labels == [
        ("system", "Overview"),
        ("hardware", "Hardware"),
        ("storage", "Storage"),
    ]
    assert resolve_domain_and_subcat("system") == ("system", "system")
    # A tab carries no icon in its label: four columns each, and this row has
    # to hold three of them plus the Collapse All button.
    assert not any(any(ord(ch) > 0x2000 for ch in label) for _id, label in labels)


@pytest.mark.asyncio
async def test_all_three_tabs_build_and_are_reachable(tmp_path):
    app = SettuiApp(wm_backend=MockWMBackend(), initial_category="system")
    app.storage_service = _storage_service(tmp_path)
    async with app.run_test(size=(140, 45)) as pilot:
        await wait_built(app, pilot)
        switcher = app.query_one(ContentSwitcher)

        for view_id in ("system", "hardware", "storage"):
            await enter_view(app, pilot, view_id)
            await pilot.pause()
            assert switcher.current == view_id
            assert app.query_one(f"#{view_id}").is_built, f"{view_id} never finished building"


@pytest.mark.asyncio
async def test_refresh_diagnostics_actually_re_reads_the_machine(tmp_path):
    """It used to notify and read nothing at all.

    `on_button_pressed` called `self.app.notify("Refreshed system
    diagnostics")` and returned, so the numbers on screen stayed exactly as
    they were when the page was built -- including the uptime, which is the
    one field whose whole purpose is to have changed.
    """
    app = SettuiApp(wm_backend=MockWMBackend(), initial_category="system")
    async with app.run_test(size=(140, 45)) as pilot:
        await wait_built(app, pilot)
        view = app.query_one("#system")

        reads: list[int] = []
        real = view.service

        class Counting:
            def get_system_info(self, force_refresh: bool = False):
                reads.append(1)
                return real.get_system_info(force_refresh=force_refresh)

            def _load_state(self) -> None:  # so forget_probes recognises it
                pass

        view.service = Counting()
        reads.clear()

        app.query_one("#btn-refresh-diag", Button).press()
        await pilot.pause()
        await pilot.pause()

        assert reads, "Refresh must read the machine again, not just say that it did"


@pytest.mark.asyncio
async def test_storage_draws_the_drives_and_names_what_smart_needs(tmp_path):
    """The case that must never regress into a blank page.

    No udisks2, no smartmontools, not root: the table still fills from the
    kernel, the SMART columns read as an em dash rather than as zeroes, and
    the line underneath says which piece is missing and how to get it.
    """
    app = SettuiApp(wm_backend=MockWMBackend(), initial_category="system")
    app.storage_service = _storage_service(tmp_path)
    async with app.run_test(size=(150, 45)) as pilot:
        await wait_built(app, pilot)
        await enter_view(app, pilot, "storage")
        await pilot.pause()

        table = app.query_one("#table-drives", DataTable)
        assert table.row_count == 2, "both fake disks have to be listed"
        headings = [str(col.label) for col in table.columns.values()]
        assert headings[:4] == ["Device", "Type", "Model", "Size"]

        nodes = [str(table.get_cell_at((row, 0))) for row in range(table.row_count)]
        assert nodes == ["nvme0n1", "sdb"]
        row = {heading: str(table.get_cell_at((0, i))) for i, heading in enumerate(headings)}
        assert row["Model"] == "Samsung SSD 980 1TB"
        assert row["Size"] == "931.5 GB"
        assert row["Temp"] == "38°C", "sysfs temperature needs no privilege at all"
        assert row["Mounted"] == "/home"
        # The whole rule, in one assertion: unread is an em dash, not a zero.
        assert row["Wear"] == "—"
        assert row["Health"] == "—"

        reason = _text(app.query_one("#lbl-smart-source", Label))
        assert "SMART is unavailable" in reason
        assert "udisks2" in reason and "sudo settuings" in reason


@pytest.mark.asyncio
async def test_hardware_draws_its_sensor_readings(tmp_path):
    """The readings, and the line saying which source they came from."""
    app = SettuiApp(wm_backend=MockWMBackend(), initial_category="system")
    app.sensor_service = _sensor_service(tmp_path)
    async with app.run_test(size=(140, 45)) as pilot:
        await wait_built(app, pilot)
        await enter_view(app, pilot, "hardware")
        await pilot.pause()

        table = app.query_one("#table-sensors", DataTable)
        assert table.row_count == 2
        headings = [str(col.label) for col in table.columns.values()]
        assert headings == ["Chip", "Sensor", "Reading", "High", "Critical"]
        rows = [
            {h: str(table.get_cell_at((r, i))) for i, h in enumerate(headings)}
            for r in range(table.row_count)
        ]
        by_label = {row["Sensor"]: row for row in rows}
        assert by_label["Composite"]["Reading"] == "37.9°C"
        # No threshold declared on this channel, so an em dash and not a zero.
        assert by_label["Chassis"]["High"] == "—"
        assert by_label["Chassis"]["Reading"] == "931 RPM"

        assert "readings from hwmon" in _text(app.query_one("#lbl-sensor-source", Label))


@pytest.mark.asyncio
async def test_a_sensor_read_that_throws_is_reported_on_the_page():
    """Not swallowed into the log, where nobody looking at the page will see it.

    This test replaced one that asserted "rows, or else a message", which
    passed either way: a mutant deleting the `_set_source` call from the
    exception arm cost zero failures, because the container's own sensors
    always answered and the arm was never entered. The failure has to be
    *caused* for the assertion to mean anything.
    """

    class Broken:
        def get_state(self, force_refresh: bool = False):
            raise RuntimeError("hwmon went away")

        def _load_state(self) -> None:  # so forget_probes recognises it
            pass

    app = SettuiApp(wm_backend=MockWMBackend(), initial_category="system")
    app.sensor_service = Broken()
    async with app.run_test(size=(140, 45)) as pilot:
        await wait_built(app, pilot)
        await enter_view(app, pilot, "hardware")
        await pilot.pause()

        # The page is still a page: the CPU and memory cards do not depend on
        # the sensors, and must not be taken down with them.
        assert app.query_one("#hardware").is_built
        assert app.query_one("#table-sensors", DataTable).row_count == 0
        source = _text(app.query_one("#lbl-sensor-source", Label))
        assert "Could not read the sensors" in source
        assert "hwmon went away" in source


@pytest.mark.asyncio
async def test_refresh_drives_asks_for_a_fresh_smart_log(tmp_path):
    """The press has to mean more than redrawing what udisks2 already had.

    `request_refresh` is the only difference between pressing the button and
    entering the page, so a button that rebuilds without it is a button that
    does nothing a tab switch would not.
    """
    service = _storage_service(tmp_path)
    asked: list[int] = []
    original = service.request_refresh
    service.request_refresh = lambda: (asked.append(1), original())[1]  # type: ignore[method-assign]

    app = SettuiApp(wm_backend=MockWMBackend(), initial_category="storage")
    app.storage_service = service
    async with app.run_test(size=(140, 45)) as pilot:
        await wait_built(app, pilot)
        asked.clear()

        app.query_one("#btn-refresh-storage", Button).press()
        await pilot.pause()
        await pilot.pause()

        assert asked, "Refresh must ask for a fresh log, not just rebuild the page"
        assert app.query_one("#table-drives", DataTable).row_count == 2


@pytest.mark.asyncio
async def test_the_storage_tab_is_reachable_as_a_deep_link(tmp_path):
    """`settuings --view storage` is what waybar's Drives pill right-clicks to."""
    assert resolve_domain_and_subcat("storage") == ("system", "storage")

    app = SettuiApp(wm_backend=MockWMBackend(), initial_category="storage")
    app.storage_service = _storage_service(tmp_path)
    async with app.run_test(size=(140, 45)) as pilot:
        await wait_built(app, pilot)
        assert app.query_one(ContentSwitcher).current == "storage"
        assert app.query_one("#storage").is_built


@pytest.mark.asyncio
async def test_storage_partial_smart_shows_accurate_count_and_hint(tmp_path):
    """When only some drives have SMART, the count reflects reality and hints to run sudo settuings."""
    from textual.widgets import Static

    from settuings.core.models import SmartHealth, StorageDevice, StorageState

    class FakeStorageService:
        _allow_smartctl = False

        def get_state(self, force_refresh: bool = False) -> StorageState:
            return StorageState(
                devices=[
                    StorageDevice(
                        node="nvme0n1",
                        model="Samsung SSD 980 1TB",
                        smart=SmartHealth(percent_used=4, power_on_hours=1284),
                    ),
                    StorageDevice(
                        node="sda",
                        model="Lexar SSD THOR PRO 1TB",
                        smartctl_device_type="sntrealtek",
                        removable=True,
                        smart=None,
                    ),
                ],
                smart_source="udisks2",
            )

        def _load_state(self) -> None:
            pass

    app = SettuiApp(wm_backend=MockWMBackend(), initial_category="storage")
    app.storage_service = FakeStorageService()
    async with app.run_test(size=(140, 45)) as pilot:
        await wait_built(app, pilot)
        source = _text(app.query_one("#lbl-smart-source", Label))
        assert "1/2 drives" in source
        assert "sudo settuings" in source

        # Select sda to verify detail text hint
        table = app.query_one("#table-drives", DataTable)
        table.move_cursor(row=1, column=0)
        await pilot.pause()

        detail = str(app.query_one("#lbl-smart-detail", Static).render())
        assert "USB storage adapters cannot be queried" in detail
        assert "sudo settuings" in detail
