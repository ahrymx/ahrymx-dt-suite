"""Unit tests for UserServicesManager."""

import os
from pathlib import Path

import pytest
from ui_helpers import wait_built

from settuings.services.services import UserServicesManager


def test_user_services_manager():
    mgr = UserServicesManager()
    services = mgr.list_services()
    assert len(services) > 0

    pipewire = next(s for s in services if s.unit == "pipewire.service")
    assert pipewire.unit == "pipewire.service"

    # Start / Stop / Restart / Enable / Disable
    ok_start = mgr.start_service("pipewire.service")
    assert ok_start is True

    ok_stop = mgr.stop_service("pipewire.service")
    assert ok_stop is True

    ok_restart = mgr.restart_service("pipewire.service")
    assert ok_restart is True

    ok_en = mgr.enable_service("pipewire.service")
    assert ok_en is True

    ok_dis = mgr.disable_service("pipewire.service")
    assert ok_dis is True


def test_user_services_filtering():
    mgr = UserServicesManager()

    # Filter by type: timers
    timers = mgr.list_services(filter_type="timer")
    assert len(timers) > 0
    assert all(s.unit_type == "timer" for s in timers)
    assert any(s.unit == "backup.timer" for s in timers)

    # Filter by type: sockets
    sockets = mgr.list_services(filter_type="socket")
    assert len(sockets) > 0
    assert all(s.unit_type == "socket" for s in sockets)

    # Filter by state: failed
    failed = mgr.list_services(filter_state="failed")
    assert len(failed) == 1
    assert failed[0].unit == "broken-agent.service"
    assert failed[0].is_failed is True

    # Filter by startup: static
    static_units = mgr.list_services(filter_startup="static")
    assert len(static_units) > 0
    assert all(s.enabled == "static" for s in static_units)

    # Filter by search text in description
    wire_units = mgr.list_services(filter_text="PipeWire")
    assert len(wire_units) >= 3
    assert all("pipewire" in s.unit.lower() or "pipewire" in s.description.lower() for s in wire_units)

    # Combined filters
    filtered_combo = mgr.list_services(filter_type="service", filter_state="active", filter_startup="enabled")
    assert len(filtered_combo) > 0
    assert all(s.unit_type == "service" and s.active == "active" and s.enabled == "enabled" for s in filtered_combo)


def test_user_services_daemon_reload_and_export(tmp_path):
    mgr = UserServicesManager()
    assert mgr.daemon_reload() is True

    units = mgr.list_services(filter_type="timer")
    csv_file = tmp_path / "test_export.csv"
    path = mgr.export_csv(units, filepath=csv_file)
    assert path == str(csv_file)
    assert csv_file.exists()

    content = csv_file.read_text(encoding="utf-8")
    assert "unit,type,active,sub,enabled,description" in content
    assert "backup.timer,timer" in content


def test_services_view_ui_filters():
    import pytest
    from textual.widgets import DataTable, Input, Select

    from settuings.ui.app import SettuiApp
    from settuings.wm.mock.backend import MockWMBackend

    @pytest.mark.asyncio
    async def run():
        app = SettuiApp(wm_backend=MockWMBackend(), initial_category="services")
        async with app.run_test(size=(140, 40)) as pilot:
            await wait_built(app, pilot)

            table = app.query_one("#table-services", DataTable)
            initial_count = table.row_count
            assert initial_count > 10

            # 1. Filter by text search
            search_inp = app.query_one("#input-services-search", Input)
            search_inp.value = "pipewire"
            await pilot.pause()
            assert 0 < table.row_count < initial_count
            for row_idx in range(table.row_count):
                row = table.get_row_at(row_idx)
                assert "pipewire" in row[0].lower() or "pipewire" in row[5].lower()

            # 2. Reset filters
            app.query_one("#btn-services-reset-filters").press()
            await pilot.pause()
            assert table.row_count == initial_count
            assert search_inp.value == ""

            # 3. Filter by type: timer
            sel_type = app.query_one("#select-services-type", Select)
            sel_type.value = "timer"
            await pilot.pause()
            assert table.row_count > 0
            for row_idx in range(table.row_count):
                assert "timer" in str(table.get_row_at(row_idx)[1])

            # 4. Filter by state: failed
            sel_type.value = ""
            sel_state = app.query_one("#select-services-state", Select)
            sel_state.value = "failed"
            await pilot.pause()
            assert table.row_count == 1
            assert "broken-agent.service" in table.get_row_at(0)[0]

    import asyncio
    asyncio.run(run())



# --- where an export lands ---------------------------------------------------
#
# The CSV used to be written into ~/.config/settuings, which is a directory the
# user has to be told about to find. It goes to Downloads now, falling back to
# the config directory only when Downloads is not a writable directory.
#
# Mutants run against services.py, measured:
#
#    2  Downloads ignored, back to the config directory always
#    2  "Downloads" hardcoded instead of read from user-dirs.dirs
#    1  a missing Downloads created rather than fallen back from
#    1  an unwritable Downloads used anyway
#    2  an explicit filepath overridden by the export directory
#
# The unwritable case chmods a real directory rather than mocking os.access,
# so it is skipped for root: 0o500 is writable to root and the fallback is
# correct not to trigger. Skipping states that; asserting it anyway would fail
# the suite for anyone running it as root, over behaviour that is right.


def _dirs_file(tmp_path, download_dir) -> Path:
    path = tmp_path / "user-dirs.dirs"
    path.write_text(f'XDG_DOWNLOAD_DIR="{download_dir}"\n', encoding="utf-8")
    return path


def _manager(tmp_path, download_dir) -> UserServicesManager:
    return UserServicesManager(
        user_dirs_path=_dirs_file(tmp_path, download_dir),
        config_dir=tmp_path / "config",
    )


def test_an_export_lands_in_downloads(tmp_path):
    downloads = tmp_path / "Downloads"
    downloads.mkdir()
    mgr = _manager(tmp_path, downloads)

    path = mgr.export_csv(mgr.list_services(filter_type="timer"))

    assert Path(path).parent == downloads.resolve(), "an export the user asked for goes where downloads go"
    assert Path(path).name == "services_export.csv"
    assert "unit,type,active,sub,enabled,description" in Path(path).read_text(encoding="utf-8")


def test_downloads_is_read_from_user_dirs_rather_than_assumed(tmp_path):
    """It is localised and relocatable, so the name cannot be hardcoded."""
    moved = tmp_path / "Téléchargements"
    moved.mkdir()
    mgr = _manager(tmp_path, moved)

    assert mgr.export_dir() == moved.resolve()


def test_a_missing_downloads_falls_back_instead_of_being_created(tmp_path):
    """A machine with no Downloads does not get one made for a CSV."""
    absent = tmp_path / "no-such-downloads"
    mgr = _manager(tmp_path, absent)

    assert mgr.export_dir() == tmp_path / "config"
    assert not absent.exists(), "the fallback must not invent the directory it declined"
    assert (tmp_path / "config" / "services_export.csv").name in mgr.export_csv([])


@pytest.mark.skipif(
    os.geteuid() == 0, reason="0o500 is writable to root, so there is nothing to fall back from"
)
def test_an_unwritable_downloads_falls_back(tmp_path):
    """Being there is not enough; the export has to be able to land."""
    downloads = tmp_path / "Downloads"
    downloads.mkdir(mode=0o500)
    try:
        mgr = _manager(tmp_path, downloads)
        assert mgr.export_dir() == tmp_path / "config"
    finally:
        downloads.chmod(0o700)


def test_an_explicit_path_still_wins(tmp_path):
    """The Downloads default must not capture a caller that named a file."""
    downloads = tmp_path / "Downloads"
    downloads.mkdir()
    mgr = _manager(tmp_path, downloads)
    chosen = tmp_path / "elsewhere" / "mine.csv"

    path = mgr.export_csv(mgr.list_services(), filepath=chosen)

    assert path == str(chosen)
    assert not (downloads / "services_export.csv").exists()
