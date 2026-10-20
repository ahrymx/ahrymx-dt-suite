#!/usr/bin/env python3
"""Dynamic centre clock for waybar: time when idle, recording timer when capturing.

Waybar's built-in `clock` module is static C++ and cannot conditionally change
its text when a screen recording starts, and GTK3 CSS cannot hide `#clock`
based on a sibling `#custom-wf-record.recording` because each module's label
sits inside its own `GtkEventBox`. Making the centre a single streaming custom
module solves both:

  - When idle, it renders the clock (`  14:30`), honouring SettUings' 24-hour
    and show-date answers from `settuings.jsonc`, with a Pango-formatted
    calendar in the tooltip. Left-click toggles the full date/seconds view.
  - When `wf-record-yad` (or `wf-recorder`) is capturing, it transforms in
    place into `● REC (MM:SS)` with class `recording`, turning the pill into a
    blinking red alarm. Left-click stops the recording immediately.
"""

from __future__ import annotations

import argparse
import calendar
import datetime
import json
import os
import re
import shutil
import signal
import subprocess
import sys
import time
from pathlib import Path


def _uid() -> int:
    return os.getuid()


def _runtime_dir() -> Path:
    base = os.environ.get("XDG_RUNTIME_DIR") or "/tmp"
    return Path(base)


def pid_file_path() -> Path:
    override = os.environ.get("WAYBAR_CLOCK_PID_FILE")
    if override:
        return Path(override)
    return _runtime_dir() / f"wf-recorder-yad-{_uid()}.pid"


def info_file_path() -> Path:
    override = os.environ.get("WAYBAR_CLOCK_INFO_FILE")
    if override:
        return Path(override)
    return _runtime_dir() / f"wf-recorder-yad-{_uid()}.info"


def alt_file_path() -> Path:
    override = os.environ.get("WAYBAR_CLOCK_ALT_FILE")
    if override:
        return Path(override)
    return _runtime_dir() / f"waybar-clock-{_uid()}.alt"


def answers_file_path() -> Path:
    override = os.environ.get("WAYBAR_CLOCK_ANSWERS")
    if override:
        return Path(override)
    base = os.environ.get("XDG_CONFIG_HOME") or "~/.config"
    return Path(base).expanduser() / "waybar" / "settuings.jsonc"


def strip_jsonc(text: str) -> str:
    text = re.sub(r"//.*$", "", text, flags=re.MULTILINE)
    return re.sub(r"/\*.*?\*/", "", text, flags=re.DOTALL)


def read_clock_prefs(path: Path | None = None) -> tuple[bool, bool]:
    """Return (format_24h, show_date) from settuings.jsonc; defaults (True, False)."""
    target = path or answers_file_path()
    try:
        if not target.is_file():
            return True, False
        data = json.loads(strip_jsonc(target.read_text(encoding="utf-8")))
    except (OSError, ValueError):
        return True, False
    if not isinstance(data, dict):
        return True, False
    clock = data.get("clock")
    if not isinstance(clock, dict):
        return True, False
    fmt_24h = bool(clock.get("format_24h", True))
    show_date = bool(clock.get("show_date", False))
    return fmt_24h, show_date


def is_alt_mode(path: Path | None = None) -> bool:
    target = path or alt_file_path()
    return target.is_file()


def _pid_alive(pid: int) -> bool:
    if pid <= 0:
        return False
    try:
        os.kill(pid, 0)
        return True
    except PermissionError:
        return True
    except OSError:
        return False


def _pgrep_wf_recorder() -> int | None:
    if os.environ.get("WAYBAR_CLOCK_NO_PGREP") == "1":
        return None
    if shutil.which("pgrep") is None:
        return None
    try:
        res = subprocess.run(
            ["pgrep", "-x", "wf-recorder"],
            capture_output=True,
            text=True,
            timeout=1.0,
            check=False,
        )
    except (OSError, subprocess.SubprocessError):
        return None
    if res.returncode != 0:
        return None
    for line in res.stdout.splitlines():
        line = line.strip()
        if line.isdigit():
            return int(line)
    return None


def _start_time_for(pid: int | None, pid_path: Path) -> float | None:
    try:
        if pid_path.is_file():
            return pid_path.stat().st_mtime
    except OSError:
        pass
    if pid is not None:
        proc_dir = Path(f"/proc/{pid}")
        try:
            if proc_dir.exists():
                return proc_dir.stat().st_mtime
        except OSError:
            pass
    return None


def recording_status(
    pid_path: Path | None = None,
    info_path: Path | None = None,
    now: float | None = None,
) -> tuple[bool, int | None, int, str]:
    """Return (active, pid, elapsed_seconds, target_filename)."""
    p_path = pid_path or pid_file_path()
    i_path = info_path or info_file_path()
    current_time = time.time() if now is None else now

    pid: int | None = None
    if p_path.is_file():
        try:
            raw = p_path.read_text(encoding="utf-8").strip()
            if raw.isdigit():
                candidate = int(raw)
                if _pid_alive(candidate):
                    pid = candidate
        except OSError:
            pass

    if pid is None:
        pid = _pgrep_wf_recorder()

    if pid is None:
        return False, None, 0, ""

    start_ts = _start_time_for(pid, p_path)
    elapsed = max(0, int(current_time - start_ts)) if start_ts is not None else 0

    target_name = "recording"
    if i_path.is_file():
        try:
            content = i_path.read_text(encoding="utf-8").strip()
            if content:
                target_name = os.path.basename(content)
        except OSError:
            pass

    return True, pid, elapsed, target_name


def format_duration(seconds: int) -> str:
    seconds = max(0, int(seconds))
    minutes, secs = divmod(seconds, 60)
    hours, minutes = divmod(minutes, 60)
    if hours > 0:
        return f"{hours:02d}:{minutes:02d}:{secs:02d}"
    return f"{minutes:02d}:{secs:02d}"


def render_calendar(dt: datetime.date) -> str:
    """Render current month calendar with Tokyo Night Pango markup."""
    cal = calendar.TextCalendar(firstweekday=calendar.MONDAY)
    month_name = f"{calendar.month_name[dt.month]} {dt.year}"
    header = f"<span color='#7aa2f7'><b>{month_name:^20}</b></span>"
    weekdays = "<span color='#e0af68'><b>Mo Tu We Th Fr Sa Su</b></span>"

    lines = [header, weekdays]
    for week in cal.monthdayscalendar(dt.year, dt.month):
        cells = []
        for day in week:
            if day == 0:
                cells.append("  ")
            elif day == dt.day:
                cells.append(f"<span color='#f7768e'><b><u>{day:>2}</u></b></span>")
            else:
                cells.append(f"<span color='#c0caf5'>{day:>2}</span>")
        lines.append(" ".join(cells))

    body = "\n".join(lines)
    return (
        f"<tt><small>{body}</small></tt>\n"
        "• Left-click: Toggle Date / Time\n"
        "• Right-click: System Diagnostics"
    )


def build_payload(
    now_dt: datetime.datetime | None = None,
    now_ts: float | None = None,
    pid_path: Path | None = None,
    info_path: Path | None = None,
    answers_path: Path | None = None,
    alt_path: Path | None = None,
) -> dict[str, str]:
    """Build one Waybar custom-module JSON object."""
    ts = time.time() if now_ts is None else now_ts
    dt = datetime.datetime.fromtimestamp(ts) if now_dt is None else now_dt

    active, pid, elapsed, target_name = recording_status(
        pid_path=pid_path, info_path=info_path, now=ts
    )
    if active:
        dur = format_duration(elapsed)
        pid_str = str(pid) if pid is not None else "active"
        tooltip = (
            f"wf-record-yad: Recording Active\n"
            f"Duration: {dur}\n"
            f"File: {target_name}\n"
            f"PID: {pid_str}\n"
            "• Left-click: Stop Recording\n"
            "• Right-click: System Diagnostics"
        )
        return {
            "text": f"● REC ({dur})",
            "alt": "recording",
            "tooltip": tooltip,
            "class": "recording",
        }

    fmt_24h, show_date = read_clock_prefs(answers_path)
    alt = is_alt_mode(alt_path)

    if alt:
        time_part = "%H:%M:%S" if fmt_24h else "%I:%M:%S %p"
        text = f"󰃭  {dt.strftime(f'%A, %B %d, %Y ({time_part})')}"
    else:
        time_part = "%H:%M" if fmt_24h else "%I:%M %p"
        date_part = "  %a %b %d" if show_date else ""
        text = f"  {dt.strftime(f'{time_part}{date_part}')}"

    return {
        "text": text,
        "alt": "idle",
        "tooltip": render_calendar(dt.date()),
        "class": "idle",
    }


def handle_click(
    pid_path: Path | None = None,
    info_path: Path | None = None,
    alt_path: Path | None = None,
) -> int:
    """Handle a left-click on the module: stop recording if active, else toggle format."""
    active, pid, _, _ = recording_status(pid_path=pid_path, info_path=info_path)
    if active:
        if shutil.which("wf-record-yad"):
            subprocess.run(["wf-record-yad", "--stop"], check=False)
            return 0
        if pid is not None:
            try:
                os.kill(pid, signal.SIGINT)
            except OSError:
                pass
        return 0

    target = alt_path or alt_file_path()
    try:
        if target.is_file():
            target.unlink()
        else:
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_text("1\n", encoding="utf-8")
    except OSError:
        pass

    # Wake any streaming waybar-clock loop so the toggle renders immediately.
    if shutil.which("pkill"):
        subprocess.run(
            ["pkill", "-USR1", "-f", "waybar-clock|scripts/clock.py"],
            check=False,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        )
    return 0


def stream() -> int:
    """Continuously emit one JSON line per second (and immediately on SIGUSR1)."""
    def _on_usr1(_signum: int, _frame: object) -> None:
        pass

    signal.signal(signal.SIGUSR1, _on_usr1)

    try:
        while True:
            payload = build_payload()
            sys.stdout.write(json.dumps(payload, ensure_ascii=False) + "\n")
            sys.stdout.flush()
            delay = 1.0 - (time.time() % 1.0)
            time.sleep(max(0.05, delay))
    except (BrokenPipeError, KeyboardInterrupt):
        return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="waybar-clock",
        description="Dynamic clock and recording timer for Waybar.",
    )
    parser.add_argument(
        "--once",
        action="store_true",
        help="print one JSON line and exit",
    )
    parser.add_argument(
        "--click",
        action="store_true",
        help="stop active recording, or toggle alternate clock format when idle",
    )
    args = parser.parse_args(argv)

    if args.click:
        return handle_click()

    if args.once:
        print(json.dumps(build_payload(), ensure_ascii=False))
        return 0

    return stream()


if __name__ == "__main__":
    raise SystemExit(main())
