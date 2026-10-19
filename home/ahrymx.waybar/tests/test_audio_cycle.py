"""Cycling the default audio output from the bar.

Waybar has no modifier-aware click binding -- `on-click` dispatches on the
button number and nothing else -- so the gesture asked for (Shift+click) does
not exist to bind. The module spends its free buttons instead: middle steps
forward, the side buttons step back and forward.

The device switch is the easy half. The half that is invisible until you use
it is `test_every_playing_stream_follows`: setting the default sink leaves
every stream that is already playing where it was, so the bar would say
"Headphones" while the sound kept coming out of the speakers.

Mutants applied to scripts/audio-cycle.py, suite run, file restored. Counts are
measured, not guessed:

    direction ignored, always steps forward             1 failure
    wrap clamped to the ends instead of modulo          2
    playing streams are not moved                       1
    a single device is switched anyway                  1
    wpctl's `*` default marker is not read              1
    descriptions not read; the raw sink id is shown     1
    `pactl info` fallback dropped                       1

The first version of test_a_single_device_is_left_alone asserted only the exit
code, which a mutant that switches anyway passes without noticing -- one sink
cycles to itself. It asserts the absent set-default-sink call now.
"""

from __future__ import annotations

import os
import subprocess
import sys
from pathlib import Path

import pytest

PACKAGE_DIR = Path(__file__).resolve().parent.parent
TOOL = PACKAGE_DIR / "scripts" / "audio-cycle.py"

TWO_SINKS = [
    ("alsa_output.pci-0000_00_1f.3.analog-stereo", "Built-in Audio Analog Stereo"),
    ("alsa_output.usb-Generic_USB_Audio-00.analog-stereo", "USB Audio"),
]
THREE_SINKS = TWO_SINKS + [
    ("bluez_output.AC_12_2F_00_11_22.1", "WH-1000XM4"),
]

FAKE_PACTL = r'''#!PYTHON
import os, sys
state = os.environ["FAKE_AUDIO_STATE"]
sinks = [l.split("|") for l in open(state + "/sinks").read().splitlines() if l]
default_file = state + "/default"
log = open(state + "/calls", "a")
argv = sys.argv[1:]
log.write(" ".join(["pactl"] + argv) + "\n")
log.close()

if argv[:1] == ["get-default-sink"]:
    print(open(default_file).read().strip())
elif argv[:1] == ["info"]:
    print("Server Name: PulseAudio (on PipeWire)")
    print("Default Sink: " + open(default_file).read().strip())
elif argv[:3] == ["list", "short", "sinks"]:
    for i, (name, _desc) in enumerate(sinks):
        print("%d\t%s\tmodule-alsa-card.c\ts16le 2ch 48000Hz\tRUNNING" % (i, name))
elif argv[:2] == ["list", "sinks"]:
    for i, (name, desc) in enumerate(sinks):
        print("Sink #%d" % i)
        print("\tState: RUNNING")
        print("\tName: %s" % name)
        print("\tDescription: %s" % desc)
        print("")
elif argv[:3] == ["list", "short", "sink-inputs"]:
    print(open(state + "/streams").read().strip())
elif argv[:1] == ["set-default-sink"]:
    open(default_file, "w").write(argv[1])
elif argv[:1] == ["move-sink-input"]:
    pass
else:
    sys.exit(1)
'''

FAKE_WPCTL = r'''#!PYTHON
import os, sys
state = os.environ["FAKE_AUDIO_STATE"]
sinks = [l.split("|") for l in open(state + "/sinks").read().splitlines() if l]
default_file = state + "/default"
log = open(state + "/calls", "a")
argv = sys.argv[1:]
log.write(" ".join(["wpctl"] + argv) + "\n")
log.close()

if argv[:1] == ["status"]:
    current = open(default_file).read().strip()
    print("PipeWire 'pipewire-0' [1.2.7]")
    print("Audio")
    print(" ├─ Devices:")
    print(" │      46. Built-in Audio [alsa]")
    print(" │")
    print(" ├─ Sinks:")
    for i, (name, desc) in enumerate(sinks):
        ident = str(50 + i)
        star = "*" if ident == current else " "
        print(" │  %s   %s. %s [vol: 0.65]" % (star, ident, desc))
    print(" │")
    print(" ├─ Sources:")
    print(" │      61. Built-in Audio Analog Stereo [vol: 1.00]")
elif argv[:1] == ["set-default"]:
    open(default_file, "w").write(argv[1])
else:
    sys.exit(1)
'''


def _state(tmp_path, sinks, default_index=0, streams="0\t12\t4\n1\t12\t4", wpctl=False):
    """Lay out a fake sound server and the PATH that reaches it."""
    state = tmp_path / "state"
    state.mkdir()
    (state / "sinks").write_text("".join(f"{n}|{d}\n" for n, d in sinks))
    (state / "streams").write_text(streams + "\n")
    (state / "calls").write_text("")
    (state / "default").write_text(
        str(50 + default_index) if wpctl else sinks[default_index][0]
    )

    binaries = tmp_path / "bin"
    binaries.mkdir()
    name = "wpctl" if wpctl else "pactl"
    fake = binaries / name
    fake.write_text(_fake_source(FAKE_WPCTL if wpctl else FAKE_PACTL))
    fake.chmod(0o755)
    return state, binaries


def _fake_source(text: str) -> str:
    """Nail the shebang to this interpreter.

    PATH holds nothing but the fake directory while the script runs, so
    `/usr/bin/env python3` has nowhere to look -- and a PATH wide enough to
    find env is wide enough to find the real pactl.
    """
    return text.replace("#!PYTHON", "#!" + sys.executable, 1)


def _cycle(binaries, state, *args):
    env = dict(os.environ)
    # Only the fake is reachable: a real pactl on the test machine would make
    # these pass or fail for reasons that have nothing to do with the script,
    # and notify-send must not fire at a human running the suite.
    env["PATH"] = str(binaries)
    env["FAKE_AUDIO_STATE"] = str(state)
    return subprocess.run(
        [sys.executable, str(TOOL), *args], capture_output=True, text=True, env=env
    )


def test_next_steps_to_the_following_device(tmp_path):
    state, binaries = _state(tmp_path, THREE_SINKS, default_index=0)
    res = _cycle(binaries, state, "next")
    assert res.returncode == 0, res.stderr
    assert (state / "default").read_text() == THREE_SINKS[1][0]


def test_prev_wraps_round_to_the_last_device(tmp_path):
    """From the first device, back is the last one -- it is a ring, not a row."""
    state, binaries = _state(tmp_path, THREE_SINKS, default_index=0)
    res = _cycle(binaries, state, "prev")
    assert res.returncode == 0, res.stderr
    assert (state / "default").read_text() == THREE_SINKS[-1][0]


def test_next_wraps_round_from_the_last_device(tmp_path):
    state, binaries = _state(tmp_path, THREE_SINKS, default_index=2)
    res = _cycle(binaries, state, "next")
    assert res.returncode == 0, res.stderr
    assert (state / "default").read_text() == THREE_SINKS[0][0]


def test_every_playing_stream_follows(tmp_path):
    """The defect this script exists for.

    Changing the default sink does nothing to streams that are already
    playing, so without the move the bar reports the new device while the
    sound carries on out of the old one.
    """
    state, binaries = _state(tmp_path, TWO_SINKS, streams="7\t12\t4\n9\t12\t4")
    res = _cycle(binaries, state, "next")
    assert res.returncode == 0, res.stderr

    calls = (state / "calls").read_text().splitlines()
    target = TWO_SINKS[1][0]
    assert f"pactl move-sink-input 7 {target}" in calls
    assert f"pactl move-sink-input 9 {target}" in calls


def test_a_single_device_is_left_alone(tmp_path):
    """One sink is a laptop with nothing plugged in, and this is bound to a
    click somebody may make by accident: do nothing, say nothing, succeed."""
    state, binaries = _state(tmp_path, TWO_SINKS[:1])
    res = _cycle(binaries, state, "next")
    assert res.returncode == 0, res.stderr
    assert (state / "default").read_text() == TWO_SINKS[0][0]
    calls = (state / "calls").read_text()
    assert "set-default-sink" not in calls
    assert "move-sink-input" not in calls


def test_the_device_is_named_the_way_a_human_would(tmp_path):
    """A dry run prints the description, not alsa_output.pci-0000_00_1f.3..."""
    state, binaries = _state(tmp_path, TWO_SINKS)
    res = _cycle(binaries, state, "next", "--dry-run")
    assert res.returncode == 0, res.stderr
    assert res.stdout.strip() == "USB Audio"
    assert (state / "default").read_text() == TWO_SINKS[0][0], "a dry run changed the default"


def test_wpctl_is_used_when_pactl_is_absent(tmp_path):
    """The fallback half of settuings' own pactl-then-wpctl order."""
    state, binaries = _state(tmp_path, THREE_SINKS, default_index=1, wpctl=True)
    res = _cycle(binaries, state, "next")
    assert res.returncode == 0, res.stderr
    assert (state / "default").read_text() == "52", (
        "wpctl's starred line is the current device; stepping from id 51 must land on 52"
    )


def test_a_machine_with_no_sound_server_says_so(tmp_path):
    binaries = tmp_path / "bin"
    binaries.mkdir()
    env = dict(os.environ)
    env["PATH"] = str(binaries)
    res = subprocess.run(
        [sys.executable, str(TOOL), "next"], capture_output=True, text=True, env=env
    )
    assert res.returncode == 1
    assert "pactl" in res.stderr and "wpctl" in res.stderr


def test_an_older_pactl_without_get_default_sink_still_works(tmp_path):
    """`pactl get-default-sink` is not in every version; `pactl info` is."""
    state, binaries = _state(tmp_path, THREE_SINKS, default_index=1)
    fake = binaries / "pactl"
    fake.write_text(
        _fake_source(FAKE_PACTL).replace(
            'if argv[:1] == ["get-default-sink"]:\n    print(open(default_file).read().strip())',
            'if argv[:1] == ["get-default-sink"]:\n    sys.exit(1)',
        )
    )
    fake.chmod(0o755)
    res = _cycle(binaries, state, "next")
    assert res.returncode == 0, res.stderr
    assert (state / "default").read_text() == THREE_SINKS[2][0]


@pytest.mark.parametrize("direction", ["next", "prev"])
def test_the_bar_binds_both_directions(direction):
    """A script nothing calls is not a feature."""
    config = (PACKAGE_DIR / "config.jsonc").read_text()
    assert f"waybar-audio-cycle {direction}" in config
