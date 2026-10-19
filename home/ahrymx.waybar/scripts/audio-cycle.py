#!/usr/bin/env python3
"""Cycle the default audio output, for waybar's audio module.

Waybar dispatches clicks on the button number alone -- there is no modifier
state in `on-click`, so Shift+click cannot be bound (0.12.0, what Trixie
ships). The module therefore spends the buttons it has: middle-click steps
forward, and the two side buttons step back and forward for mice that carry
them.

Changing the default sink is only half of it. An application that is already
playing keeps its stream on the old sink, so without the move below the music
carries on out of the laptop speakers while the bar says "Headphones". Every
stream is moved, which is what makes this a device switch rather than a
preference change.

pactl is tried first and wpctl second, matching settuings' audio service --
one box, one answer about which tool is authoritative.
"""

from __future__ import annotations

import argparse
import re
import shutil
import subprocess
import sys

TIMEOUT = 2.0


def run(cmd: list[str]) -> str | None:
    """Run a command and hand back its stdout, or None if it did not work."""
    try:
        res = subprocess.run(cmd, capture_output=True, text=True, timeout=TIMEOUT)
    except (OSError, subprocess.SubprocessError):
        return None
    if res.returncode != 0:
        return None
    return res.stdout


class Sink:
    """One output: the id to switch to, and the name to show a human."""

    def __init__(self, ident: str, description: str) -> None:
        self.ident = ident
        self.description = description


def pactl_sinks() -> tuple[list[Sink], str | None]:
    out = run(["pactl", "list", "short", "sinks"])
    if out is None:
        return [], None

    names: list[str] = []
    for line in out.splitlines():
        fields = line.split("\t")
        if len(fields) >= 2 and fields[1]:
            names.append(fields[1])

    # `pactl list sinks` is a second, much larger read, so it is only worth
    # making for the descriptions -- the short list has no human-readable name
    # in it at all, and "alsa_output.pci-0000_00_1f.3.analog-stereo" is not an
    # answer to "which speaker am I on now".
    described: dict[str, str] = {}
    detail = run(["pactl", "list", "sinks"])
    if detail:
        current = None
        for line in detail.splitlines():
            stripped = line.strip()
            if stripped.startswith("Name:"):
                current = stripped[len("Name:"):].strip()
            elif stripped.startswith("Description:") and current:
                described[current] = stripped[len("Description:"):].strip()
                current = None

    sinks = [Sink(name, described.get(name, name)) for name in names]

    default = run(["pactl", "get-default-sink"])
    if default is not None:
        default = default.strip() or None
    if not default:
        info = run(["pactl", "info"]) or ""
        for line in info.splitlines():
            if line.startswith("Default Sink:"):
                default = line.split(":", 1)[1].strip()
                break
    # pactl answers "@DEFAULT_SINK@" on some versions when nothing is pinned.
    if default and default.startswith("@"):
        default = None
    return sinks, default


WPCTL_ROW = re.compile(r"^\s*[│|]?\s*(?P<star>\*)?\s*(?P<id>\d+)\.\s+(?P<name>.*?)\s*$")


def wpctl_sinks() -> tuple[list[Sink], str | None]:
    out = run(["wpctl", "status"])
    if out is None:
        return [], None

    sinks: list[Sink] = []
    default: str | None = None
    in_sinks = False
    for raw in out.splitlines():
        line = raw.rstrip()
        bare = line.strip(" │├└─|")
        if bare.endswith(":"):
            in_sinks = bare == "Sinks:"
            continue
        if not in_sinks:
            continue
        match = WPCTL_ROW.match(line)
        if not match:
            continue
        name = re.sub(r"\s*\[vol:.*$", "", match.group("name")).strip()
        sinks.append(Sink(match.group("id"), name))
        if match.group("star"):
            default = match.group("id")
    return sinks, default


def move_streams(sink: Sink) -> None:
    """Drag every playing stream onto the new sink.

    wpctl has no equivalent that takes a sink by id and moves everything, and
    PipeWire follows the default for streams that have not pinned a target, so
    this is a pactl-only step and a best effort.
    """
    out = run(["pactl", "list", "short", "sink-inputs"])
    if not out:
        return
    for line in out.splitlines():
        index = line.split("\t")[0].strip()
        if index.isdigit():
            run(["pactl", "move-sink-input", index, sink.ident])


def notify(sink: Sink) -> None:
    """Say which device won, replacing the last such message rather than stacking."""
    if not shutil.which("notify-send"):
        return
    run([
        "notify-send",
        "-a", "waybar",
        "-u", "low",
        "-h", "string:x-canonical-private-synchronous:waybar-audio-cycle",
        "Audio output",
        sink.description,
    ])


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="waybar-audio-cycle",
        description="Move the default audio output to the next or previous device.",
    )
    parser.add_argument(
        "direction",
        nargs="?",
        default="next",
        choices=("next", "prev"),
        help="which way round the list to step (default: next)",
    )
    parser.add_argument(
        "--quiet", action="store_true", help="do not send a desktop notification"
    )
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="print the device that would be selected and change nothing",
    )
    args = parser.parse_args(argv)

    tool = "pactl" if shutil.which("pactl") else "wpctl" if shutil.which("wpctl") else None
    if tool is None:
        print("neither pactl nor wpctl is installed", file=sys.stderr)
        return 1

    sinks, default = pactl_sinks() if tool == "pactl" else wpctl_sinks()
    if not sinks:
        print(f"{tool} reported no audio outputs", file=sys.stderr)
        return 1
    if len(sinks) == 1:
        # Not a failure, and not worth a notification either: one device is
        # the normal state of a laptop with nothing plugged in, and this is
        # bound to a click somebody may make by accident.
        return 0

    position = next((i for i, s in enumerate(sinks) if s.ident == default), 0)
    step = 1 if args.direction == "next" else -1
    chosen = sinks[(position + step) % len(sinks)]

    if args.dry_run:
        print(chosen.description)
        return 0

    if tool == "pactl":
        if run(["pactl", "set-default-sink", chosen.ident]) is None:
            print(f"could not switch to {chosen.description}", file=sys.stderr)
            return 1
        move_streams(chosen)
    else:
        if run(["wpctl", "set-default", chosen.ident]) is None:
            print(f"could not switch to {chosen.description}", file=sys.stderr)
            return 1

    if not args.quiet:
        notify(chosen)
    return 0


if __name__ == "__main__":
    sys.exit(main())
