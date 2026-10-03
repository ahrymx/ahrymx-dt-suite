"""Automated test suite for Waybar configuration and scripts."""

import json
import os
import re
import subprocess
from pathlib import Path

PACKAGE_DIR = Path(__file__).resolve().parent.parent


def _parse_jsonc(content: str) -> dict:
    cleaned = re.sub(r"//.*$", "", content, flags=re.MULTILINE)
    cleaned = re.sub(r"/\*.*?\*/", "", cleaned, flags=re.DOTALL)
    return json.loads(cleaned)


def test_config_jsonc_valid():
    config_path = PACKAGE_DIR / "config.jsonc"
    assert config_path.is_file(), "config.jsonc must exist"

    raw = config_path.read_text(encoding="utf-8")
    data = _parse_jsonc(raw)
    assert isinstance(data, dict)

    assert "modules-left" in data
    assert "modules-center" in data
    assert "modules-right" in data

    # The settuings cog is reached through the apps drawer now, not off the
    # top level -- it is a launcher like any other.
    assert "custom/settuings" in data
    settuings_mod = data["custom/settuings"]
    assert "settuings-launch" in settuings_mod.get("on-click", "")
    assert "custom/settuings" not in data["modules-left"]
    assert "custom/settuings" in data["group/apps"]["modules"]

    # The apps drawer: a handle with nothing to misclick, and launchers inside.
    assert "group/apps" in data["modules-left"]
    group_apps = data["group/apps"]
    assert group_apps["drawer"].get("transition-left-to-right") is True
    assert group_apps["modules"][0] == "custom/apps", "the handle comes first"
    assert "on-click" not in data["custom/apps"], \
        "custom/apps must be non-interactable to prevent misclicks"

    # The recorder is two modules on purpose. The launcher is always visible,
    # because `wf-record-yad --waybar` prints empty text while idle and waybar
    # hides a custom module that prints nothing -- a drawer entry you can only
    # see once you are already recording would be useless.
    assert "custom/wf-record-launch" in group_apps["modules"]
    launcher = data["custom/wf-record-launch"]
    assert "wf-record-yad" in launcher.get("on-click", "")
    assert "exec" not in launcher, "the launcher must not depend on a status probe"

    # And the status module takes the centre, ahead of the clock: the
    # stylesheet collapses the clock with a `~` rule, which only reaches
    # forward, so this order is load-bearing.
    assert data["modules-center"] == ["custom/wf-record", "clock"]
    wf_mod = data["custom/wf-record"]
    assert wf_mod.get("exec") == "wf-record-yad --waybar"
    assert "wf-record-yad" in wf_mod.get("on-click", "")

    # Check key indicators
    assert "group/hardware" in data["modules-right"]
    assert "network" in data["modules-right"]
    assert "pulseaudio" in data["modules-right"]
    assert "battery" in data["modules-right"]
    assert "group/power" in data["modules-right"]

    # Check group/hardware drawer definition and submodules
    assert "group/hardware" in data
    group_hw = data["group/hardware"]
    assert "drawer" in group_hw
    assert group_hw["drawer"].get("transition-duration") == 500
    assert group_hw["drawer"].get("transition-left-to-right") is True
    assert "modules" in group_hw
    assert group_hw["modules"] == ["custom/cpu", "memory", "disk", "network#io"]
    assert "custom/cpu" in data
    assert "memory" in data
    assert "disk" in data
    assert "network#io" in data

    # Check group/power drawer definition and submodules
    assert "group/power" in data
    group_power = data["group/power"]
    assert "drawer" in group_power
    assert group_power["drawer"].get("transition-duration") == 500
    assert "modules" in group_power
    assert "custom/power" in group_power["modules"]
    assert "custom/quit" in group_power["modules"]
    assert "custom/lock" in group_power["modules"]
    assert "custom/suspend" in group_power["modules"]
    assert "custom/reboot" in group_power["modules"]

    # Shutdown lives inside the drawer, and last: the group opens leftward, so
    # the last entry ends up furthest from the handle. The handle itself must
    # not wear the shutdown glyph -- that is what made it read like a button.
    assert group_power["modules"][-1] == "custom/shutdown"
    assert data["custom/shutdown"]["on-click"] == "systemctl poweroff"
    assert data["custom/power"]["format"] != data["custom/shutdown"]["format"], \
        "the drawer handle must not look like the shutdown action"

    # Check drawer handle is non-interactable to prevent misclicks
    assert "custom/power" in data
    assert "on-click" not in data["custom/power"], "custom/power must be non-interactable to prevent misclicks"

    # Check action submodules define on-click commands
    for submod in ("custom/quit", "custom/lock", "custom/suspend", "custom/reboot", "custom/shutdown"):
        assert submod in data, f"{submod} must be defined in config"
        assert "on-click" in data[submod], f"{submod} must define an on-click action"

    # Every name any list mentions must be defined somewhere. Nothing used to
    # check this outside group/hardware, and a drawer that names a module it
    # never defines simply renders as a gap.
    named = []
    for key in ("modules-left", "modules-center", "modules-right"):
        named.extend(data[key])
    for key, value in data.items():
        if key.startswith("group/"):
            named.extend(value["modules"])
    for name in named:
        assert name in data or name.startswith("sway/"), f"{name} is used but never defined"

    # Spacing: room above and below so windows do not butt against the bar,
    # and a thin side inset so the end pills sit out at the screen edges.
    assert data["margin-top"] == 6
    assert data["margin-bottom"] == 6
    assert data["margin-left"] == 4
    assert data["margin-right"] == 4

    # Check clock formatting syntax
    assert "clock" in data
    clock_cfg = data["clock"]
    assert "format" in clock_cfg
    assert "{:" in clock_cfg["format"], "clock format must use '{:' specifier for strftime compatibility"
    assert "{%" not in clock_cfg["format"], "clock format must not have '{%' syntax error"
    if "format-alt" in clock_cfg:
        assert "{:" in clock_cfg["format-alt"], "format-alt must use '{:' specifier"
        assert "{%" not in clock_cfg["format-alt"], "format-alt must not have '{%' syntax error"


def test_style_css_valid():
    css_path = PACKAGE_DIR / "style.css"
    assert css_path.is_file(), "style.css must exist"

    css = css_path.read_text(encoding="utf-8")
    assert len(css) > 100

    open_braces = css.count("{")
    close_braces = css.count("}")
    assert open_braces == close_braces
    assert "#custom-settuings" in css
    assert "#custom-wf-record" in css
    assert "#workspaces" in css
    assert "#custom-apps" in css
    assert ".apps-submodule" in css
    assert "#custom-wf-record-launch" in css
    assert "#custom-shutdown" in css
    # The centre swap. Written out in full because the order of the two
    # selectors is the part that matters.
    assert "#custom-wf-record.recording ~ #clock" in css


def test_scripts_executable():
    launcher = PACKAGE_DIR / "scripts" / "settuings-launch.sh"
    installer = PACKAGE_DIR / "install.sh"
    checker = PACKAGE_DIR / "check.sh"
    cpu_sensors = PACKAGE_DIR / "scripts" / "cpu-sensors.py"

    assert launcher.is_file() and os.access(launcher, os.X_OK)
    assert installer.is_file() and os.access(installer, os.X_OK)
    assert checker.is_file() and os.access(checker, os.X_OK)
    assert cpu_sensors.is_file() and os.access(cpu_sensors, os.X_OK)


def test_cpu_sensors_script_output():
    cpu_sensors = PACKAGE_DIR / "scripts" / "cpu-sensors.py"
    res = subprocess.run([str(cpu_sensors)], capture_output=True, text=True, timeout=5)
    assert res.returncode == 0, f"cpu-sensors.py failed:\n{res.stderr}"
    data = json.loads(res.stdout)
    assert "text" in data
    assert "tooltip" in data
    assert "percentage" in data
    assert "" in data["text"]


def test_check_sh_passes():
    res = subprocess.run(
        [str(PACKAGE_DIR / "check.sh")],
        cwd=PACKAGE_DIR,
        capture_output=True,
        text=True,
    )
    assert res.returncode == 0, f"check.sh failed:\n{res.stdout}\n{res.stderr}"


def test_installer_dry_run():
    res = subprocess.run(
        [str(PACKAGE_DIR / "install.sh"), "--dry-run"],
        cwd=PACKAGE_DIR,
        capture_output=True,
        text=True,
    )
    assert res.returncode == 0
    assert "would:" in res.stdout
