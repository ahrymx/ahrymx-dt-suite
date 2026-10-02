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

    # Check settuings shortcut module
    assert "custom/settuings" in data
    settuings_mod = data["custom/settuings"]
    assert "settuings-launch" in settuings_mod.get("on-click", "")

    # Check wf-record module
    assert "custom/wf-record" in data["modules-right"]
    assert "custom/wf-record" in data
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

    # Check drawer handle is non-interactable to prevent misclicks
    assert "custom/power" in data
    assert "on-click" not in data["custom/power"], "custom/power must be non-interactable to prevent misclicks"

    # Check action submodules define on-click commands
    for submod in ("custom/quit", "custom/lock", "custom/suspend", "custom/reboot"):
        assert submod in data, f"{submod} must be defined in config"
        assert "on-click" in data[submod], f"{submod} must define an on-click action"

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
