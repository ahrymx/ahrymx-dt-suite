"""Unit tests for UserServicesManager."""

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

