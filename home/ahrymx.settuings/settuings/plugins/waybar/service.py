"""Reading and writing the answers waybar's config is generated from.

This used to write waybar's config itself, and that was the whole problem. It
rebuilt `modules-left/-center/-right` from a hardcoded list of the module names
it happened to know, so every module it had never been told about -- anything
added to the bar after this file was last edited -- was dropped from the bar the
first time anyone pressed Save. It also carried a full second copy of the config
to fall back on, which drifted from the real one. And the installer, for its
part, overwrote whatever this wrote on the next update.

So neither side writes that file any more. waybar ships `config.base.jsonc` and
a generator; this writes only the answers:

    ~/.config/waybar/settuings.jsonc    position, height, floating, clock,
                                        and the names to leave out

and then asks `waybar-config` to merge the two. An answer can only subtract a
module, never add one, so a module nobody here has heard of survives a Save --
which is the defect above, closed at the root rather than by widening a list.
"""

from __future__ import annotations

import json
import logging
import os
import re
import shutil
import subprocess
import time
from dataclasses import dataclass
from pathlib import Path

logger = logging.getLogger(__name__)

# How long a dying waybar is given before the restart escalates, and how often
# it is asked. A bar that has not gone after this has not been slow, it has
# refused -- and the restart must report that rather than start a second one.
_KILL_GRACE_S = 2.0
_KILL_POLL_S = 0.05


def _waybar_dir() -> Path:
    base = os.environ.get("XDG_CONFIG_HOME") or "~/.config"
    return Path(base).expanduser() / "waybar"


@dataclass
class WaybarState:
    """Current configuration state of Waybar."""

    position: str = "top"  # "top" | "bottom"
    height: int = 38
    floating: bool = True  # Has margins / island styling
    clock_format_24h: bool = True
    clock_show_date: bool = False
    show_settuings_launcher: bool = True
    show_workspaces: bool = True
    show_window_title: bool = True
    show_clock: bool = True
    show_hardware: bool = True
    show_network: bool = True
    show_pulseaudio: bool = True
    show_bluetooth: bool = True
    show_battery: bool = True
    show_tray: bool = True
    show_power: bool = True
    show_wf_record: bool = True
    is_running: bool = False
    # How many waybar processes are up, which is not always 0 or 1: every one
    # of them owns a layer-shell surface with its own exclusive zone, so two
    # bars are two stripes stacked down the screen rather than one bar drawn
    # twice. 0 when nothing could be asked.
    instance_count: int = 0


# Which module names each switch answers for. A switch may own more than one:
# the recorder is a launcher in the apps drawer and a status pill in the centre,
# and someone turning "Screen Recorder" off means both.
_MODULES: dict[str, tuple[str, ...]] = {
    "show_settuings_launcher": ("custom/settuings",),
    "show_workspaces": ("sway/workspaces",),
    "show_window_title": ("sway/window",),
    "show_clock": ("clock", "custom/clock"),
    "show_hardware": ("group/hardware",),
    "show_network": ("network",),
    "show_pulseaudio": ("pulseaudio",),
    "show_bluetooth": ("group/bluetooth", "bluetooth"),
    "show_battery": ("battery",),
    "show_tray": ("tray",),
    "show_power": ("group/power",),
    "show_wf_record": ("custom/wf-record", "custom/wf-record-launch"),
}


class WaybarConfigService:
    """Reads and writes the answers; waybar's own generator does the rest."""

    def __init__(self, target_config_path: Path | None = None) -> None:
        # Still named for the config it used to write, because the view and the
        # tests address it that way; what it anchors now is the directory.
        self.target_path = target_config_path or _waybar_dir() / "config.jsonc"

    @property
    def answers_path(self) -> Path:
        return self.target_path.parent / "settuings.jsonc"

    @property
    def base_path(self) -> Path:
        return self.target_path.parent / "config.base.jsonc"

    def _strip_comments(self, content: str) -> str:
        """Remove JSONC comments (// and /* */)."""
        single_stripped = re.sub(r"//.*$", "", content, flags=re.MULTILINE)
        multi_stripped = re.sub(r"/\*.*?\*/", "", single_stripped, flags=re.DOTALL)
        return multi_stripped

    def _read_json(self, path: Path) -> dict:
        try:
            data = json.loads(self._strip_comments(path.read_text(encoding="utf-8")))
        except Exception as exc:
            if path.exists():
                logger.warning("Failed parsing %s: %s", path, exc)
            return {}
        return data if isinstance(data, dict) else {}

    def read_answers(self) -> dict:
        """What has been answered so far. Absent or unreadable means nothing."""
        return self._read_json(self.answers_path)

    def generator(self) -> list[str] | None:
        """How to run waybar's config generator, or None when it is not here.

        On $PATH first, because that is what the installer puts there; the copy
        beside the config is the fallback for a bin directory that is not on it.
        """
        found = shutil.which("waybar-config")
        if found:
            return [found]
        local = self.target_path.parent / "scripts" / "waybar-config.py"
        if local.is_file():
            return ["python3", str(local)]
        return None

    def waybar_pids(self) -> list[int] | None:
        """Every running waybar pid, or None when pgrep could not be asked.

        `None` and `[]` are different answers and the caller must not conflate
        them: `[]` means nothing is running, `None` means nobody looked. The
        restart path turns on that distinction -- "I could not tell" is not
        permission to start a second bar.
        """
        if not shutil.which("pgrep"):
            return None
        try:
            res = subprocess.run(
                ["pgrep", "-x", "waybar"],
                capture_output=True,
                text=True,
                timeout=1.0,
            )
        except Exception as exc:
            logger.debug("pgrep -x waybar failed: %s", exc)
            return None
        if res.returncode != 0:
            return []
        return [int(tok) for tok in res.stdout.split() if tok.isdigit()]

    def _await_exit(self, grace: float = _KILL_GRACE_S) -> list[int] | None:
        """Poll until no waybar is left or `grace` runs out; return survivors."""
        deadline = time.monotonic() + grace
        pids = self.waybar_pids()
        while pids and time.monotonic() < deadline:
            time.sleep(_KILL_POLL_S)
            pids = self.waybar_pids()
        return pids

    def is_running(self) -> bool:
        """Check if waybar process or user systemd service is active."""
        # Check systemctl --user
        if shutil.which("systemctl"):
            try:
                res = subprocess.run(
                    ["systemctl", "--user", "is-active", "waybar.service"],
                    capture_output=True,
                    text=True,
                    timeout=1.0,
                )
                if res.stdout.strip() == "active":
                    return True
            except Exception:
                pass

        return bool(self.waybar_pids())

    def get_state(self) -> WaybarState:
        """Read the answers, with the shipped base supplying anything unanswered."""
        answers = self.read_answers()
        base = self._read_json(self.base_path)
        state = WaybarState()
        state.is_running = self.is_running()
        pids = self.waybar_pids()
        state.instance_count = 0 if pids is None else len(pids)

        position = str(answers.get("position", base.get("position", "top"))).lower()
        state.position = position if position in ("top", "bottom") else "top"

        try:
            state.height = int(answers.get("height", base.get("height", state.height)))
        except (ValueError, TypeError):
            pass

        # Absent means floating: the base ships with margins, and only an
        # explicit false flattens them.
        state.floating = answers.get("floating", True) is not False

        clock = answers.get("clock")
        if isinstance(clock, dict):
            state.clock_format_24h = bool(clock.get("format_24h", True))
            state.clock_show_date = bool(clock.get("show_date", False))

        hidden = answers.get("hidden")
        hidden_set = set(hidden) if isinstance(hidden, list) else set()
        for field, names in _MODULES.items():
            setattr(state, field, not any(name in hidden_set for name in names))

        return state

    def save_state(self, state: WaybarState) -> tuple[bool, str]:
        """Write the answers, then have waybar's generator rebuild the config."""
        hidden: list[str] = []
        for field, names in _MODULES.items():
            if not getattr(state, field):
                hidden.extend(names)

        answers = {
            "position": state.position,
            "height": max(20, min(60, state.height)),
            "floating": state.floating,
            "clock": {
                "format_24h": state.clock_format_24h,
                "show_date": state.clock_show_date,
            },
            "hidden": hidden,
        }

        target = self.answers_path
        try:
            target.parent.mkdir(parents=True, exist_ok=True)
            tmp_path = target.with_name(target.name + ".tmp")
            tmp_path.write_text(
                json.dumps(answers, indent=4, ensure_ascii=False) + "\n",
                encoding="utf-8",
            )
            tmp_path.replace(target)
        except Exception as exc:
            logger.error("Failed saving Waybar answers: %s", exc)
            return False, f"Save failed: {exc}"

        command = self.generator()
        if command is None:
            # The answers are on disk and the next install will apply them, so
            # this is not a failed save -- but nothing on screen will change
            # until waybar's own package is installed, and saying so beats
            # reporting success at a bar that did not move.
            return (
                False,
                f"Saved {target}, but waybar-config was not found -- "
                "install the waybar package to apply it",
            )

        try:
            result = subprocess.run(
                [
                    *command, "generate",
                    # Explicit, not the generator's own defaults: a test (and a
                    # --target install) points this service somewhere else, and
                    # the two must not disagree about which config they mean.
                    "--base", str(self.base_path),
                    "--answers", str(self.answers_path),
                    "--out", str(self.target_path),
                ],
                capture_output=True,
                text=True,
                timeout=10.0,
            )
        except Exception as exc:
            logger.error("Failed running waybar-config: %s", exc)
            return False, f"Saved {target}, but generating the config failed: {exc}"

        if result.returncode != 0:
            detail = (result.stderr or "").strip().splitlines()
            return False, f"Saved {target}, but generating the config failed: " + (
                detail[-1] if detail else "unknown error"
            )

        logger.info("Saved Waybar answers to %s", target)
        return True, f"Saved configuration to {target}"

    def reload_waybar(self) -> tuple[bool, str]:
        """Dispatch live reload signal (SIGUSR2) to running Waybar."""
        # 1. Try pkill -SIGUSR2 waybar
        if shutil.which("pkill"):
            try:
                res = subprocess.run(
                    ["pkill", "-SIGUSR2", "waybar"],
                    capture_output=True,
                    text=True,
                    timeout=2.0,
                )
                if res.returncode == 0:
                    return True, "Waybar reloaded successfully (SIGUSR2)."
            except Exception as e:
                logger.debug("pkill -SIGUSR2 failed: %s", e)

        # 2. Try systemctl --user restart/reload
        if shutil.which("systemctl"):
            try:
                res = subprocess.run(
                    ["systemctl", "--user", "reload-or-restart", "waybar.service"],
                    capture_output=True,
                    text=True,
                    timeout=3.0,
                )
                if res.returncode == 0:
                    return True, "Waybar systemd service reloaded successfully."
            except Exception:
                pass

        return False, "Waybar process not found or signal failed (is Waybar running?)."

    def restart_service(self) -> tuple[bool, str]:
        """Restart Waybar user service via systemd or restart standalone process."""
        # 1. Try systemctl --user restart waybar.service
        if shutil.which("systemctl"):
            try:
                res = subprocess.run(
                    ["systemctl", "--user", "restart", "waybar.service"],
                    capture_output=True,
                    text=True,
                    timeout=3.0,
                )
                if res.returncode == 0:
                    return True, "Waybar service restarted via systemctl."
            except Exception as exc:
                logger.debug("Failed systemctl restart: %s", exc)

        # 2. Try standalone process restart.
        #
        # The order here is the whole point. This used to send SIGTERM, poll
        # for up to 0.6s, *throw the poll result away* and start a new waybar
        # unconditionally -- so every press that failed to kill the old bar
        # left one more running. They do not overdraw: each instance owns a
        # layer-shell surface with its own exclusive zone, so N of them are N
        # stripes marching down the screen, and the only clue is that the
        # desktop keeps shrinking. Starting a second bar is worse than not
        # restarting at all, because the user cannot see which one to kill.
        if shutil.which("pkill"):
            try:
                subprocess.run(["pkill", "-x", "waybar"], capture_output=True, timeout=2.0)
                survivors = self._await_exit()
                if survivors:
                    # SIGTERM was declined or is still being handled. Escalate
                    # rather than give up: a wedged bar is what got us here.
                    subprocess.run(
                        ["pkill", "-KILL", "-x", "waybar"],
                        capture_output=True,
                        timeout=2.0,
                    )
                    survivors = self._await_exit()
                if survivors:
                    return False, (
                        f"{len(survivors)} Waybar process(es) ignored both SIGTERM and "
                        f"SIGKILL (pid {', '.join(str(p) for p in survivors)}); did not "
                        "start another, because that would stack a second bar on screen."
                    )
                if shutil.which("waybar"):
                    subprocess.Popen(
                        ["waybar"],
                        stdout=subprocess.DEVNULL,
                        stderr=subprocess.DEVNULL,
                        start_new_session=True,
                    )
                    return True, "Waybar process restarted."
            except Exception as exc:
                logger.debug("Failed process restart: %s", exc)

        # Fallback to reload signal
        return self.reload_waybar()
