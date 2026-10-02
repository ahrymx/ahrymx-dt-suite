"""Unit tests for CLI parsing and main execution."""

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


