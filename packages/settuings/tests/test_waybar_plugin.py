"""Unit tests for Waybar plugin backend service and view."""

import json
from pathlib import Path
from unittest.mock import MagicMock, patch

import pytest
from textual.app import App, ComposeResult
from ui_helpers import wait_built

from settuings.plugins.waybar import WaybarPlugin
from settuings.plugins.waybar.service import WaybarConfigService
from settuings.plugins.waybar.view import WaybarView


def test_waybar_service_read_defaults(tmp_path):
    nonexistent = tmp_path / "does_not_exist.jsonc"
    service = WaybarConfigService(target_config_path=nonexistent)
    state = service.get_state()

    assert state.position == "top"
    assert state.height == 38
    assert state.floating is True
    assert state.show_settuings_launcher is True
    assert state.show_workspaces is True
    assert state.show_clock is True
    assert state.show_hardware is True
    assert state.clock_format_24h is True


# A stand-in for waybar's generator. settuings' job is to write the answers and
# ask for a rebuild with the right paths; what the rebuild makes of them is
# waybar's own suite (packages/waybar/tests/test_waybar_config_tool.py), and the
# two halves meeting is lib/tests/test_waybar_asset_paths.sh. Keeping a real one
# out of here is what lets this suite run on a machine with no waybar package.
STUB_GENERATOR = """#!/usr/bin/env python3
import json, sys
json.dump(sys.argv[1:], open(sys.argv[0] + ".argv", "w"))
"""


def _stage(directory: Path, base: dict | None = None) -> Path:
    directory.mkdir(parents=True, exist_ok=True)
    if base is not None:
        (directory / "config.base.jsonc").write_text(
            json.dumps(base), encoding="utf-8")
    scripts = directory / "scripts"
    scripts.mkdir(exist_ok=True)
    tool = scripts / "waybar-config.py"
    tool.write_text(STUB_GENERATOR, encoding="utf-8")
    return directory / "config.jsonc"


def _generator_argv(target: Path) -> list[str]:
    record = target.parent / "scripts" / "waybar-config.py.argv"
    return json.loads(record.read_text(encoding="utf-8"))


def test_waybar_service_writes_answers_not_the_config(tmp_path):
    """The division of labour, which is the whole point of this design."""
    target = _stage(tmp_path / "waybar")
    service = WaybarConfigService(target_config_path=target)

    state = service.get_state()
    state.position = "bottom"
    state.height = 44
    state.show_bluetooth = False
    ok, msg = service.save_state(state)
    assert ok is True, msg

    # What settuings wrote: answers, and nothing resembling a waybar config.
    answers = json.loads(service.answers_path.read_text(encoding="utf-8"))
    assert answers["position"] == "bottom"
    assert answers["height"] == 44
    assert "bluetooth" in answers["hidden"]
    for key in ("modules-left", "modules-center", "modules-right"):
        assert key not in answers

    # It did not write the config itself.
    assert not target.exists()

    # And it asked for one, naming all three files rather than letting the
    # generator guess from the environment.
    argv = _generator_argv(target)
    assert argv[0] == "generate"
    assert str(service.base_path) in argv
    assert str(service.answers_path) in argv
    assert str(target) in argv

    reloaded = service.get_state()
    assert reloaded.position == "bottom"
    assert reloaded.height == 44
    assert reloaded.show_bluetooth is False


def test_an_answer_only_ever_subtracts(tmp_path):
    """The regression this design exists to prevent, at settuings' end of it.

    The old write rebuilt the module lists from a fixed vocabulary of names, so
    a module added to the bar later -- the apps drawer, say -- was deleted the
    first time anyone pressed Save on an unrelated switch. The answers file has
    no verb for adding anything, and this is what says so.
    """
    target = _stage(tmp_path / "waybar")
    service = WaybarConfigService(target_config_path=target)

    state = service.get_state()
    state.show_tray = False
    assert service.save_state(state)[0] is True

    answers = json.loads(service.answers_path.read_text(encoding="utf-8"))
    assert answers["hidden"] == ["tray"]
    # No key here can introduce a module, under any name.
    assert set(answers) == {"position", "height", "floating", "clock", "hidden"}


def test_the_recorder_switch_answers_for_both_of_its_modules(tmp_path):
    """It is a launcher in the apps drawer and a status pill in the centre."""
    target = _stage(tmp_path / "waybar")
    service = WaybarConfigService(target_config_path=target)

    state = service.get_state()
    assert state.show_wf_record is True
    state.show_wf_record = False
    assert service.save_state(state)[0] is True

    hidden = json.loads(service.answers_path.read_text(encoding="utf-8"))["hidden"]
    assert "custom/wf-record" in hidden
    assert "custom/wf-record-launch" in hidden
    assert service.get_state().show_wf_record is False

    state.show_wf_record = True
    assert service.save_state(state)[0] is True
    hidden = json.loads(service.answers_path.read_text(encoding="utf-8"))["hidden"]
    assert "custom/wf-record" not in hidden
    assert "custom/wf-record-launch" not in hidden


def test_defaults_come_from_the_installed_base(tmp_path):
    """Unanswered is not the same as answered with this file's own guess."""
    target = _stage(tmp_path / "waybar", base={"position": "bottom", "height": 52})
    service = WaybarConfigService(target_config_path=target)

    state = service.get_state()
    assert state.height == 52
    assert state.position == "bottom"
    assert state.floating is True


def test_save_reports_when_waybar_is_not_installed(tmp_path):
    """The answers are kept, but nothing on screen moved, and it says so."""
    target = tmp_path / "empty" / "config.jsonc"
    service = WaybarConfigService(target_config_path=target)

    with patch.object(WaybarConfigService, "generator", return_value=None):
        ok, msg = service.save_state(service.get_state())

    assert ok is False
    assert "waybar-config was not found" in msg
    assert service.answers_path.is_file(), "the answers must survive being unapplied"


# Mocking subprocess.run is not enough on its own: every call in the service is
# gated behind shutil.which, so on a machine without pkill/pgrep/systemctl the
# method returns before the mock is ever consulted. These two passed on a
# developer box and failed in CI for exactly that reason -- they took a
# `monkeypatch` fixture and never used it, which is the shape of the bug. The
# tool list is stated by the test now, per test_bluetooth.py and
# test_xdg_mime.py, so what is asserted does not depend on the host.
#
# Mutants run against service.py, measured:
#
#    1  drop the pkill guard from reload_waybar
#    1  drop the systemctl guard from is_running
#
# The second measured ZERO until the test stopped checking only the return
# value -- see its docstring. Asserting that nothing was run is what catches a
# missing guard; asserting the result cannot, because the unguarded command
# gives the right answer by accident.


def test_waybar_service_reload(monkeypatch):
    monkeypatch.setattr("shutil.which", lambda cmd: f"/usr/bin/{cmd}")
    service = WaybarConfigService()

    with patch("subprocess.run") as mock_run:
        mock_run.return_value = MagicMock(returncode=0, stdout="")
        ok, msg = service.reload_waybar()
        assert ok is True
        assert "SIGUSR2" in msg


def test_waybar_service_reload_without_the_tools(monkeypatch):
    """No pkill and no systemctl: it reports failure rather than claiming one."""
    monkeypatch.setattr("shutil.which", lambda cmd: None)
    service = WaybarConfigService()

    with patch("subprocess.run") as mock_run:
        ok, msg = service.reload_waybar()

    assert ok is False
    assert "not found" in msg
    # Nothing to run, so nothing should have been run.
    mock_run.assert_not_called()


def test_waybar_service_is_running(monkeypatch):
    monkeypatch.setattr("shutil.which", lambda cmd: f"/usr/bin/{cmd}")
    service = WaybarConfigService()

    with patch("subprocess.run") as mock_run:
        mock_run.return_value = MagicMock(returncode=0, stdout="active\n")
        assert service.is_running() is True


def test_waybar_service_is_not_running_without_the_tools(monkeypatch):
    """Nothing to ask means not running, and nothing is asked.

    The assert_not_called is the part that bites. Checking only the False
    return measured ZERO against a dropped shutil.which guard: the real
    systemctl then ran, said something other than "active" on a box with no
    user session, and the test passed for a reason it was not testing.
    """
    monkeypatch.setattr("shutil.which", lambda cmd: None)

    with patch("subprocess.run") as mock_run:
        assert WaybarConfigService().is_running() is False

    mock_run.assert_not_called()


def test_waybar_plugin_instance():
    plugin = WaybarPlugin()
    assert plugin.info.id == "waybar"
    assert plugin.info.name == "Waybar Taskbar"
    assert plugin.is_available() is True


@pytest.mark.asyncio
async def test_waybar_view_mount(tmp_path):
    cfg_file = tmp_path / "config.jsonc"
    service = WaybarConfigService(target_config_path=cfg_file)

    class TestApp(App):
        def compose(self) -> ComposeResult:
            yield WaybarView(service=service)

    app = TestApp()
    async with app.run_test() as pilot:
        await wait_built(app, pilot)
        await pilot.pause()  # the view reads its config on the refresh after mount
        view = app.query_one(WaybarView)
        assert view is not None
        assert app.query_one("#sel-position") is not None
        assert app.query_one("#sw-floating") is not None
        assert app.query_one("#stepper-height") is not None
        assert app.query_one("#sw-mod-hardware") is not None
        assert app.query_one("#sw-mod-wf-record") is not None
        assert app.query_one("#btn-save-reload") is not None
