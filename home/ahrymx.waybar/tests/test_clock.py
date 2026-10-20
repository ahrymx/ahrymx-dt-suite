"""Tests for the dynamic centre clock and recording timer (`scripts/clock.py`)."""

from __future__ import annotations

import datetime
import json
import os
import subprocess
import sys
from pathlib import Path
from unittest.mock import patch

PACKAGE_DIR = Path(__file__).resolve().parent.parent
TOOL = PACKAGE_DIR / "scripts" / "clock.py"


def _module():
    """Import the script by path without writing bytecode into scripts/."""
    import importlib.util

    spec = importlib.util.spec_from_file_location("waybar_clock", TOOL)
    module = importlib.util.module_from_spec(spec)
    previous = sys.dont_write_bytecode
    sys.dont_write_bytecode = True
    try:
        spec.loader.exec_module(module)
    finally:
        sys.dont_write_bytecode = previous
    return module


def test_idle_clock_renders_24h_by_default(tmp_path, monkeypatch):
    monkeypatch.setenv("WAYBAR_CLOCK_NO_PGREP", "1")
    mod = _module()
    dt = datetime.datetime(2026, 10, 20, 14, 30, 5)
    payload = mod.build_payload(
        now_dt=dt,
        now_ts=1000.0,
        pid_path=tmp_path / "missing.pid",
        info_path=tmp_path / "missing.info",
        answers_path=tmp_path / "missing.jsonc",
        alt_path=tmp_path / "missing.alt",
    )
    assert payload["text"] == "  14:30"
    assert payload["class"] == "idle"
    assert payload["alt"] == "idle"
    assert "October 2026" in payload["tooltip"]
    assert "<u>20</u>" in payload["tooltip"]


def test_idle_clock_honours_12h_and_show_date_from_answers(tmp_path, monkeypatch):
    monkeypatch.setenv("WAYBAR_CLOCK_NO_PGREP", "1")
    mod = _module()
    answers = tmp_path / "settuings.jsonc"
    answers.write_text(
        json.dumps({"clock": {"format_24h": False, "show_date": True}}),
        encoding="utf-8",
    )
    dt = datetime.datetime(2026, 10, 20, 14, 5, 0)
    payload = mod.build_payload(
        now_dt=dt,
        now_ts=1000.0,
        pid_path=tmp_path / "missing.pid",
        info_path=tmp_path / "missing.info",
        answers_path=answers,
        alt_path=tmp_path / "missing.alt",
    )
    assert payload["text"] == "  02:05 PM  Tue Oct 20"
    assert payload["class"] == "idle"


def test_idle_clock_alt_mode_shows_full_date_and_seconds(tmp_path, monkeypatch):
    monkeypatch.setenv("WAYBAR_CLOCK_NO_PGREP", "1")
    mod = _module()
    alt = tmp_path / "clock.alt"
    alt.write_text("1\n", encoding="utf-8")
    dt = datetime.datetime(2026, 10, 20, 14, 30, 45)
    payload = mod.build_payload(
        now_dt=dt,
        now_ts=1000.0,
        pid_path=tmp_path / "missing.pid",
        info_path=tmp_path / "missing.info",
        answers_path=tmp_path / "missing.jsonc",
        alt_path=alt,
    )
    assert payload["text"] == "󰃭  Tuesday, October 20, 2026 (14:30:45)"
    assert payload["class"] == "idle"


def test_recording_active_replaces_time_with_rec_and_duration(tmp_path, monkeypatch):
    monkeypatch.setenv("WAYBAR_CLOCK_NO_PGREP", "1")
    mod = _module()
    pid_file = tmp_path / "rec.pid"
    info_file = tmp_path / "rec.info"
    pid_file.write_text(f"{os.getpid()}\n", encoding="utf-8")
    info_file.write_text("/home/user/Videos/capture-01.mp4\n", encoding="utf-8")
    os.utime(pid_file, (1000.0, 1000.0))

    dt = datetime.datetime(2026, 10, 20, 14, 30, 0)
    payload = mod.build_payload(
        now_dt=dt,
        now_ts=1083.0,
        pid_path=pid_file,
        info_path=info_file,
        answers_path=tmp_path / "missing.jsonc",
        alt_path=tmp_path / "missing.alt",
    )
    assert payload["text"] == "● REC (01:23)"
    assert "14:30" not in payload["text"]
    assert payload["class"] == "recording"
    assert payload["alt"] == "recording"
    assert "capture-01.mp4" in payload["tooltip"]
    assert "Duration: 01:23" in payload["tooltip"]


def test_format_duration_handles_hours():
    mod = _module()
    assert mod.format_duration(0) == "00:00"
    assert mod.format_duration(45) == "00:45"
    assert mod.format_duration(125) == "02:05"
    assert mod.format_duration(3661) == "01:01:01"


def test_click_toggles_alt_file_when_idle_and_stops_when_recording(tmp_path, monkeypatch):
    monkeypatch.setenv("WAYBAR_CLOCK_NO_PGREP", "1")
    mod = _module()
    alt = tmp_path / "clock.alt"
    pid_file = tmp_path / "rec.pid"
    info_file = tmp_path / "rec.info"

    # Idle: first click creates alt file, second click removes it.
    with patch.object(mod.shutil, "which", return_value=None):
        mod.handle_click(pid_path=pid_file, info_path=info_file, alt_path=alt)
        assert alt.is_file()
        mod.handle_click(pid_path=pid_file, info_path=info_file, alt_path=alt)
        assert not alt.is_file()

    # Recording: click invokes wf-record-yad --stop.
    pid_file.write_text(f"{os.getpid()}\n", encoding="utf-8")
    calls = []
    with (
        patch.object(mod.shutil, "which", return_value="/usr/bin/wf-record-yad"),
        patch.object(mod.subprocess, "run", side_effect=lambda cmd, **kw: calls.append(cmd)),
    ):
        mod.handle_click(pid_path=pid_file, info_path=info_file, alt_path=alt)
    assert calls == [["wf-record-yad", "--stop"]]


def test_cli_once_prints_valid_json(tmp_path):
    env = dict(os.environ)
    env["WAYBAR_CLOCK_NO_PGREP"] = "1"
    env["WAYBAR_CLOCK_PID_FILE"] = str(tmp_path / "missing.pid")
    env["WAYBAR_CLOCK_INFO_FILE"] = str(tmp_path / "missing.info")
    env["WAYBAR_CLOCK_ALT_FILE"] = str(tmp_path / "missing.alt")
    res = subprocess.run(
        [str(TOOL), "--once"],
        env=env,
        capture_output=True,
        text=True,
        timeout=5,
    )
    assert res.returncode == 0
    data = json.loads(res.stdout)
    assert data["class"] == "idle"
    assert data["text"].startswith("  ")
