"""Unit tests for CLI parsing and main execution.

Mutant run against cli.py, measured:
    1  accept any --view without checking it

That one is why `test_cli_rejects_an_unknown_view` mocks the app it is asserting
never gets built: unmocked, the mutant reaches `app.run()` and the suite hangs
instead of going red.
"""

from unittest.mock import MagicMock

from settuings.cli import main, parse_args


def test_cli_parse_args_defaults():
    args = parse_args([])
    assert args.wm == "auto"
    assert args.demo is False
    assert args.view == "displays"
    assert args.list_backends is False


def test_cli_parse_args_custom():
    args = parse_args(["--wm", "sway", "--view", "audio", "--demo"])
    assert args.wm == "sway"
    assert args.demo is True
    assert args.view == "audio"

    args_domain = parse_args(["--view", "system_ops"])
    assert args_domain.view == "system_ops"

    args_waybar = parse_args(["--view", "waybar"])
    assert args_waybar.view == "waybar"


def test_cli_rejects_an_unknown_view(capsys, monkeypatch):
    """--view used to be an argparse `choices` list; the check moved to main.

    It had to: a plugin registers pages, and discovery happens long after the
    arguments are parsed, so the closed list could never have named `waybar`.

    `assert_not_called` is the part that bites, and SettuiApp is mocked so that
    it can. Rejection has to happen *before* the app is built, and without the
    mock a dropped guard does not fail this test -- it reaches `app.run()`,
    which sits there waiting for a terminal that is not coming. A hanging suite
    says less than a red one.
    """
    import settuings.cli

    mock_app_cls = MagicMock()
    monkeypatch.setattr(settuings.cli, "SettuiApp", mock_app_cls)

    assert main(["--view", "definitely-not-a-view"]) == 2
    err = capsys.readouterr().err
    assert "unknown view" in err
    assert "--list-views" in err
    mock_app_cls.assert_not_called()


def test_cli_list_views_includes_plugin_pages(capsys):
    assert main(["--list-views"]) == 0
    out = capsys.readouterr().out
    assert "PLUGINS & BACKENDS" in out
    assert "SYSTEM" in out
    assert "window_manager" in out
    assert "wm_exec" in out
    # Listed only because plugin discovery runs before the listing does.
    assert "waybar" in out
    # And the five names this menu used to go by are still accepted.
    for legacy in ("hardware", "desktop", "power_net", "workflows", "system_ops"):
        assert legacy in out


def test_cli_opens_a_plugin_view(monkeypatch):
    import settuings.cli

    mock_app_cls = MagicMock()
    mock_instance = MagicMock()
    mock_instance.return_code = 0
    mock_app_cls.return_value = mock_instance
    monkeypatch.setattr(settuings.cli, "SettuiApp", mock_app_cls)

    assert main(["--view", "waybar"]) == 0
    assert mock_app_cls.call_args.kwargs["initial_category"] == "waybar"


def test_cli_list_backends(capsys):
    ret = main(["--list-backends"])
    assert ret == 0
    captured = capsys.readouterr()
    assert "Registered Window Manager Backends:" in captured.out
    assert "sway" in captured.out
    assert "mock" in captured.out


def test_cli_version(capsys):
    import pytest

    from settuings import __version__

    with pytest.raises(SystemExit) as exc_info:
        main(["--version"])
    assert exc_info.value.code == 0
    captured = capsys.readouterr()
    assert f"settuings {__version__}" in captured.out


def test_cli_crash_logging(monkeypatch, tmp_path, capsys):
    from unittest.mock import MagicMock

    import settuings.cli

    # Mock SettuiApp to raise an exception during run()
    mock_app_cls = MagicMock()
    mock_instance = MagicMock()
    mock_instance.run.side_effect = RuntimeError("Simulated crash in Textual")
    mock_app_cls.return_value = mock_instance

    monkeypatch.setattr(settuings.cli, "SettuiApp", mock_app_cls)
    monkeypatch.setattr(settuings.cli.Path, "home", lambda: tmp_path)

    ret = main([])
    assert ret == 1

    captured = capsys.readouterr()
    assert "SettUings encountered an unhandled error" in captured.err
    assert "Simulated crash in Textual" in captured.err

    crash_file = tmp_path / ".local" / "share" / "settuings" / "crash.log"
    assert crash_file.is_file()
    assert "Simulated crash in Textual" in crash_file.read_text()


def test_cli_textual_internal_crash_logging(monkeypatch, tmp_path, capsys):
    from unittest.mock import MagicMock

    import settuings.cli

    # Mock SettuiApp where run() returns None but sets return_code=1 and _exception
    mock_app_cls = MagicMock()
    mock_instance = MagicMock()
    mock_instance.run.return_value = None
    mock_instance.return_code = 1
    mock_instance._exception = ValueError("Textual internal error in compose")
    mock_app_cls.return_value = mock_instance

    monkeypatch.setattr(settuings.cli, "SettuiApp", mock_app_cls)
    monkeypatch.setattr(settuings.cli.Path, "home", lambda: tmp_path)

    ret = main([])
    assert ret == 1

    captured = capsys.readouterr()
    assert "SettUings encountered an unhandled error" in captured.err
    assert "Textual internal error in compose" in captured.err

    crash_file = tmp_path / ".local" / "share" / "settuings" / "crash.log"
    assert crash_file.is_file()
    assert "Textual internal error in compose" in crash_file.read_text()


