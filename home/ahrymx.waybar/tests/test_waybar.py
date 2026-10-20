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

    # Disable SIGUSR2 reload to prevent leaking GDK monitor event handlers across reloads
    # which causes stacked duplicate bars when screens power-cycle (Waybar issue #3344)
    assert data.get("on-sigusr2") == "noop"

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

    # The recorder shortcut icon lives in the applications drawer only.
    assert "custom/wf-record-launch" in group_apps["modules"]
    launcher = data["custom/wf-record-launch"]
    assert "wf-record-yad" in launcher.get("on-click", "")
    assert "exec" not in launcher, "the launcher must not depend on a status probe"

    # And the centre is a single dynamic clock module that renders the time when
    # idle and `● REC (MM:SS)` when capturing.
    assert data["modules-center"] == ["custom/clock"]
    clock_mod = data["custom/clock"]
    assert clock_mod.get("exec") == "waybar-clock"
    assert "waybar-clock --click" in clock_mod.get("on-click", "")
    assert "settuings-launch --view system" in clock_mod.get("on-click-right", "")

    # Check key indicators
    assert "group/hardware" in data["modules-right"]
    assert "group/removable-drives" in data["modules-right"]
    assert "network" in data["modules-right"]
    assert "pulseaudio" in data["modules-right"]
    assert "group/bluetooth" in data["modules-right"]
    assert "battery" in data["modules-right"]
    assert "group/power" in data["modules-right"]

    # Check group/removable-drives drawer definition and submodules
    assert "group/removable-drives" in data
    group_rd = data["group/removable-drives"]
    assert "drawer" in group_rd
    assert group_rd["drawer"].get("transition-duration") == 500
    assert group_rd["drawer"].get("transition-left-to-right") is False
    assert group_rd["modules"] == [
        "custom/removable-drives",
        "custom/removable-drives-menu",
        "custom/removable-drives-storage",
    ]
    assert "custom/removable-drives" in data
    assert "custom/removable-drives-menu" in data
    assert "custom/removable-drives-storage" in data
    assert "on-click" not in data["custom/removable-drives"], (
        "handle must be non-interactable to allow drawer expansion"
    )
    assert "on-click" in data["custom/removable-drives-menu"]
    assert "on-click" in data["custom/removable-drives-storage"]

    # Check group/bluetooth drawer definition and submodules
    assert "group/bluetooth" in data
    group_bt = data["group/bluetooth"]
    assert "drawer" in group_bt
    assert group_bt["drawer"].get("transition-duration") == 500
    assert group_bt["drawer"].get("transition-left-to-right") is False
    assert group_bt["modules"] == ["bluetooth", "custom/bluetooth-devices"]
    assert "bluetooth" in data
    assert "custom/bluetooth-devices" in data
    assert "on-click" not in data["bluetooth"], "handle must be non-interactable to allow drawer expansion"
    assert "on-click" in data["custom/bluetooth-devices"], "device submodule must define on-click"

    # Check group/hardware drawer definition and submodules
    assert "group/hardware" in data
    group_hw = data["group/hardware"]
    assert "drawer" in group_hw
    assert group_hw["drawer"].get("transition-duration") == 500
    assert group_hw["drawer"].get("transition-left-to-right") is True
    assert "modules" in group_hw
    assert group_hw["modules"] == ["custom/cpu", "memory", "custom/disks", "network#io"]
    assert "custom/cpu" in data
    assert "memory" in data
    assert "custom/disks" in data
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


# A drawer opens on a deliberate click, not on a pointer passing over it.
#
# Written as a loop over every group rather than three named ones. check.sh
# carries a comment about exactly this: its group checks used to name
# group/hardware and its children literally, so the second drawer went
# unchecked the day it was added. Three literal asserts would have the same
# fault the moment there is a fourth drawer.
#
# Mutants run against config.jsonc, measured:
#
#    2  drop click-to-reveal from all three drawers
#    2  drop it from group/apps alone -- the case the loop exists for
#    2  set it to false rather than removing it
#    1  put "Hover: open the drawer" back in the two handle tooltips
#    1  put "Hover" back in cpu-sensors.py's runtime tooltip
#    1  remove the handle's exec, so no script tooltip is checked at all
#
# The 2s are this test plus test_check_sh_passes, because check.sh carries the
# same rule for the vault's own copy of the config. The tooltip mutant scores 1
# and leaves check.sh green on purpose: a lying tooltip is wrong, but it is not
# a structural fault, and check.sh is the structural gate.
#
# waybar 0.12.0, which is what Debian 13 ships, reads exactly four drawer
# keys: transition-duration, children-class, transition-left-to-right and
# click-to-reveal. There is no hover-delay option in any released waybar --
# `reveal-delay` was merged upstream on 2026-07-03, after 0.15.0 -- so this is
# the only way to stop an accidental expansion on the version in use.
def test_drawers_open_on_click_not_hover():
    data = _parse_jsonc((PACKAGE_DIR / "config.jsonc").read_text(encoding="utf-8"))

    groups = [k for k in data if k.startswith("group/")]
    assert groups, "config.jsonc defines no drawers"

    for group in groups:
        drawer = data[group]["drawer"]
        assert drawer.get("click-to-reveal") is True, (
            f"{group} would expand when the pointer merely crosses it"
        )
        # The handle must still declare no action of its own: click-to-reveal
        # is waybar opening the drawer, not the handle becoming a button.
        # Every press binding, not just the bare on-click -- see
        # test_a_handle_declares_no_press_binding_at_all.
        handle = data[group]["modules"][0]
        bound = sorted(_press_bindings(data[handle]))
        assert not bound, (
            f"{handle} is {group}'s handle and must not be an action; it binds {bound}"
        )


# waybar 0.12.0, src/AModule.cpp: the button-press handler is connected when
#
#     enable_click || hasUserEvents
#
# where hasUserEvents is true if ANY non-release press binding in eventMap_ is
# configured -- on-click, on-click-middle, on-click-right, on-click-backward,
# on-click-forward and their double/triple variants -- and an `actions` object
# sets enable_click outright. AModule::handleUserEvent then ends `return true`
# whether or not the pressed button matched anything, so the module swallows
# the event. Group::handleToggle lives on the group's own event box, outside
# the child's, and never sees it.
#
# Scroll bindings do not connect it (separate signal), and the `-release`
# variants connect the release handler only, which is a different signal from
# the press the group listens for.
_HANDLE_PRESS_KEYS = tuple(
    f"on-{n}click{suffix}"
    for n in ("", "double-", "triple-")
    for suffix in ("", "-middle", "-right", "-backward", "-forward")
)


def _press_bindings(module: dict) -> set[str]:
    """Which keys would make this module eat a left-click."""
    found = {
        key
        for key in module
        if key in _HANDLE_PRESS_KEYS and isinstance(module[key], str)
    }
    if isinstance(module.get("actions"), dict) and module["actions"]:
        found.add("actions")
    return found


# Mutants run against config.jsonc, measured:
#
#    2  on-click-right put back on custom/cpu (the reported defect)
#    2  on-click-middle put on custom/power
#    2  an `actions` object put on custom/apps
#    0  on-click-right-release put on custom/cpu
#
# The 2s are this test plus test_drawers_open_on_click_not_hover, which shares
# _press_bindings. The last one is 0 on purpose and is recorded so nobody
# "fixes" it: a release binding connects the button-RELEASE signal, which is
# not the press the group is waiting for, so it does not break a drawer.
def test_a_handle_declares_no_press_binding_at_all():
    """The hardware drawer stopped opening, and the test said it was fine.

    custom/cpu carried `on-click-right: settuings-launch --view system`. That
    is not an on-click, so the old assertion passed -- but it is enough for
    waybar to connect the module's own press handler, which consumes every
    button and leaves the group's click-to-reveal with nothing to toggle. The
    drawer was dead from the day hover was dropped.

    System Diagnostics did not move far: the memory and drives pills inside
    the drawer still carry it, and so does the clock. Drives points at the
    Storage tab rather than Overview, because Diagnostics grew one and a pill
    about disks should land on the page about disks.
    """
    data = _parse_jsonc((PACKAGE_DIR / "config.jsonc").read_text(encoding="utf-8"))

    handles = {data[g]["modules"][0] for g in data if g.startswith("group/")}
    assert handles, "config.jsonc defines no drawers"

    for handle in sorted(handles):
        bound = sorted(_press_bindings(data[handle]))
        assert not bound, (
            f"{handle} is a drawer handle and binds {bound}; waybar connects its "
            "own press handler for any of these and the drawer will not open"
        )

    # The counterpart: the pills that lost nothing still offer the page, each
    # the tab it is about.
    for module, view in (("memory", "system"), ("custom/disks", "storage")):
        assert f"settuings-launch --view {view}" in data[module].get("on-click-right", ""), (
            f"{module} is where System Diagnostics went when the handle gave up "
            f"its right-click; it has to actually offer --view {view}"
        )


# Mutants run against config.jsonc, measured:
#
#    1  memory's {percentage} loses its :>3
#    1  both bandwidth fields lose their := specs
#    1  only the download field keeps its spec
#
# `:=` and `:>` both give a fixed width; `:=` left-aligns the number and pads
# where the k/M prefix would go, so the unit column lines up between the two
# fields and the digits do not drift right as the rate grows. See
# include/util/format.hpp in waybar 0.12.0: the spec is parsed by pow_format's
# own fmt formatter, and a plain {bandwidthDownBytes} has no fixed width at all
# -- "8.0B/s" is six columns and "123.4kB/s" is nine.
def test_the_drawer_pills_do_not_change_width_with_their_readings():
    """A reading that grows a column shoves everything right of it sideways.

    This is a drawer, so it is only visible while it is open -- but the CPU
    handle is on the bar permanently and the same rule applies to all of them.
    The font is JetBrains Mono, so padding to the widest case is exact.
    """
    data = _parse_jsonc((PACKAGE_DIR / "config.jsonc").read_text(encoding="utf-8"))

    numeric = {
        "percentage": ">",
        "percentage_used": ">",
        "bandwidthDownBytes": "=",
        "bandwidthUpBytes": "=",
        "bandwidthDownBits": "=",
        "bandwidthUpBits": "=",
    }

    for module in data["group/hardware"]["modules"]:
        fmt = data[module].get("format", "")
        for field, _ in numeric.items():
            # A bare {field} with no colon is the unpadded form.
            assert "{" + field + "}" not in fmt, (
                f"{module}'s format uses an unpadded {{{field}}}, so the pill "
                f"changes width with the value: {fmt!r}"
            )

    # And the handle, whose text comes from a script rather than a format.
    script = PACKAGE_DIR / "scripts" / Path(data["custom/cpu"]["exec"]).name
    source = script.read_text(encoding="utf-8")
    assert "{usage:>3}" in source, "cpu-sensors.py no longer pads its percentage"


def test_no_handle_advertises_hover():
    """A tooltip saying "Hover" now names the one gesture that does nothing.

    Both sources of a tooltip are checked. The first version of this read only
    tooltip-format and passed while custom/cpu -- the hardware drawer's handle
    -- was still printing "Hover: Expand Hardware Tray" from inside
    cpu-sensors.py, because a custom module with `exec` builds its tooltip at
    runtime and the config never mentions it. A handle whose text comes from a
    script is the normal case here, not the exception.
    """
    data = _parse_jsonc((PACKAGE_DIR / "config.jsonc").read_text(encoding="utf-8"))

    checked_a_script = False
    for group in [k for k in data if k.startswith("group/")]:
        handle = data[group]["modules"][0]
        module = data[handle]

        tooltips = [module.get("tooltip-format") or ""]

        exec_cmd = module.get("exec")
        if exec_cmd:
            # The config names the installed path; the script under test is the
            # one in the checkout.
            script = PACKAGE_DIR / "scripts" / Path(exec_cmd).name
            assert script.is_file(), f"{handle} execs {exec_cmd}, missing at {script}"
            res = subprocess.run(
                [str(script)], capture_output=True, text=True, timeout=5
            )
            assert res.returncode == 0, f"{script.name} failed:\n{res.stderr}"
            tooltips.append(json.loads(res.stdout).get("tooltip") or "")
            checked_a_script = True

        for tooltip in tooltips:
            assert "hover" not in tooltip.lower(), (
                f"{handle}'s tooltip still tells the user to hover: {tooltip!r}"
            )

    assert checked_a_script, (
        "no handle built its tooltip from a script -- if that is now true, this "
        "test has stopped covering the case it was written for"
    )


# A sibling selector between two module ids can never match, so one in this
# sheet is always a bug that looks like a feature.
#
# waybar sets the css name on the label and wraps each label in its own event
# box, so two modules' ids live in different subtrees -- see the long note in
# style.css. `#custom-wf-record.recording ~ #clock` shipped here and silently
# did nothing: the clock it was meant to collapse stayed put, and nothing
# failed, because a selector that matches no node is not an error.
#
# Mutants, measured:
#
#    1  put the `#custom-wf-record.recording ~ #clock` rule back
#    1  write it with + instead of ~
#    1  write it as `#clock ~ #custom-wf-record` (the other direction)
#
# Deliberately allowed: a sibling rule where the left side is not a module id,
# such as `#tray > widget:hover`, and one joining a module id to a plain node
# inside the SAME module. Neither crosses an event box.
def test_no_sibling_rules_between_modules():
    css = (PACKAGE_DIR / "style.css").read_text(encoding="utf-8")
    css = re.sub(r"/\*.*?\*/", "", css, flags=re.DOTALL)

    # Two id selectors joined by ~ or +, with anything but a comma between them
    # (a comma would make them separate selectors in a list, not a combinator).
    pattern = re.compile(r"#([\w-]+)[^,{}]*?\s[~+]\s[^,{}]*?#([\w-]+)")
    offenders = pattern.findall(css)

    assert not offenders, (
        "sibling selector between module ids cannot match in waybar -- each "
        f"module's label sits in its own event box: {offenders}"
    )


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
    assert "#custom-clock" in css
    assert "#custom-clock.recording" in css

    # Validate CSS against GTK3's actual CSS parser so invalid pseudo-classes
    # (like browser-only :empty or :has()) are caught immediately.
    import ctypes

    try:
        gtk = ctypes.CDLL("libgtk-3.so.0")
    except OSError:
        gtk = None
    if gtk is not None:

        class _GError(ctypes.Structure):
            _fields_ = [
                ("domain", ctypes.c_uint32),
                ("code", ctypes.c_int),
                ("message", ctypes.c_char_p),
            ]

        gtk.gtk_css_provider_new.restype = ctypes.c_void_p
        gtk.gtk_css_provider_load_from_path.argtypes = [
            ctypes.c_void_p,
            ctypes.c_char_p,
            ctypes.POINTER(ctypes.POINTER(_GError)),
        ]
        gtk.gtk_css_provider_load_from_path.restype = ctypes.c_int

        provider = gtk.gtk_css_provider_new()
        err = ctypes.POINTER(_GError)()
        ok = gtk.gtk_css_provider_load_from_path(
            provider, str(css_path).encode("utf-8"), ctypes.byref(err)
        )
        msg = err.contents.message.decode("utf-8", errors="replace") if err else ""
        assert ok == 1 and not err, f"GTK3 CssProvider rejected style.css: {msg}"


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


# =============================================================================
# The look, asserted
#
# "Squared cards, mono foreground, colour only for state" is a decision someone
# has to be able to break by accident, or it is not worth writing down. These
# four tests are the places it would be broken: a radius creeping back up, a
# shadow or a glow returning, a module claiming a resting colour, or the accent
# spreading past the one thing it marks.
#
# Mutants run against style.css, with the number of tests each turns red:
#    1  give a card back its 12px radius
#    1  put the drop shadow back under every card
#    1  light a hovered card with a coloured glow
#    1  give the network module a resting colour of its own
#    1  colour all five session actions, not just shutdown
#    1  use the accent for the clock as well as the active workspace
#    1  drop the @define-color palette and inline the hexes
#
# The fourth measured ZERO on the first attempt, with the colour plainly in the
# file. The block parser did not strip comments, so the rule's selector was
# captured as "<the whole section comment> #network" and never matched the name
# it was being looked up by. See _css_blocks.
# =============================================================================

# A flat `selector { declarations }` block. The sheet has no nesting other than
# @keyframes, whose step blocks match this shape too and are skipped by name.
#
# Comments are stripped FIRST, and that is not tidiness: without it the text
# captured as a selector starts at the previous closing brace, so a rule
# written just below a section comment is never seen under its own name. The
# mutant that gives #network a colour of its own was measured biting nothing
# for exactly that reason before this line existed.
_BLOCK = re.compile(r"([^{}]+)\{([^{}]*)\}", re.DOTALL)
_KEYFRAME_STEP = re.compile(r"^(from|to|\d+%)$")


def _css_blocks(css: str):
    """Every rule as (list of selectors, declarations); @keyframes steps out."""
    css = re.sub(r"/\*.*?\*/", "", css, flags=re.DOTALL)
    blocks = []
    for selector_text, body in _BLOCK.findall(css):
        selectors = [
            " ".join(one.split())
            for one in selector_text.split(",")
            if one.strip()
        ]
        if not selectors:
            continue
        if any(s.startswith("@") or _KEYFRAME_STEP.match(s) for s in selectors):
            continue
        blocks.append((selectors, body))
    return blocks


def _declared(body: str, prop: str):
    """Every value given to one property in a declaration body."""
    found = []
    for line in body.split(";"):
        name, _, value = line.partition(":")
        if name.strip() == prop:
            found.append(value.strip())
    return found


def test_cards_are_squared():
    css = (PACKAGE_DIR / "style.css").read_text(encoding="utf-8")

    radii = set()
    for _, body in _css_blocks(css):
        radii.update(_declared(body, "border-radius"))

    assert radii, "the sheet sets border-radius somewhere"
    # 0 from the universal reset, 2px everywhere a card or a child is drawn.
    # A 12px capsule is the look this replaced; nothing in between is wanted
    # either, because one rounder corner reads as a mistake next to the rest.
    assert radii <= {"0", "2px"}, f"unexpected corner radii: {sorted(radii)}"


def test_nothing_casts_a_shadow():
    css = (PACKAGE_DIR / "style.css").read_text(encoding="utf-8")

    shadows = []
    for selectors, body in _css_blocks(css):
        for value in _declared(body, "box-shadow"):
            if value != "none":
                shadows.append((selectors[0], value))

    # `box-shadow: none` is allowed and used twice -- once to stop a drawer's
    # revealer inheriting anything, once to flatten the clock while a recording
    # displaces it. Anything else is a drop shadow or a glow.
    assert not shadows, f"shadows are back: {shadows}"


def test_modules_have_no_resting_colour():
    css = (PACKAGE_DIR / "style.css").read_text(encoding="utf-8")

    # The status modules on the right, and the session actions that are not
    # destructive. Each may be coloured for a STATE -- a selector carrying a
    # class past the id -- and must be plain otherwise.
    plain = {
        "#network", "#pulseaudio", "#bluetooth", "#battery",
        "#custom-quit", "#custom-lock", "#custom-suspend", "#custom-reboot",
    }
    offenders = []
    for selectors, body in _css_blocks(css):
        colours = _declared(body, "color")
        if not colours:
            continue
        for one in selectors:
            if one in plain and colours != ["@fg"]:
                offenders.append((one, colours))

    assert not offenders, f"modules claiming a colour at rest: {offenders}"


def test_the_accent_marks_only_what_is_active():
    css = (PACKAGE_DIR / "style.css").read_text(encoding="utf-8")

    assert "@define-color accent" in css, "the palette is declared in one place"

    users = set()
    for selectors, body in _css_blocks(css):
        values = []
        for prop in ("color", "background-color", "border-color"):
            values += _declared(body, prop)
        if any(v == "@accent" for v in values):
            users.update(selectors)

    # Active workspace, and the two states that mean "this is connected or
    # charging right now". A clock or a drawer handle wearing the accent is the
    # drift this guards: once everything is accented, nothing is marked.
    allowed = {
        "#workspaces button.focused",
        "#workspaces button.active",
        "#bluetooth.connected",
        "#battery.charging",
        "#battery.plugged",
    }
    assert users == allowed, f"the accent is on: {sorted(users)}"


def test_drawer_submodules_tooltips_and_metrics():
    """Drawer submodules must have reliable static tooltips and seamless hitboxes.

    1. Static custom action submodules (settuings launcher, wf-record-launch,
       power menu actions) must declare interval: "once" so Waybar's delayWorker
       thread safely emits dp.emit() and sets up tooltip markup on initialization.
    2. #custom-settuings must NOT be styled with the top-level card rules
       (which leak 10px padding and border inside the drawer) and must be styled
       as a flat submodule child alongside other drawer actions.
    3. Drawer submodule container classes (.apps-submodule, .power-submodule,
       .hardware-submodule) must have zero padding so child labels fill the
       entire hoverable slot without dead padding margins that retain stale tooltips.
    """
    config = _parse_jsonc((PACKAGE_DIR / "config.jsonc").read_text(encoding="utf-8"))
    css = (PACKAGE_DIR / "style.css").read_text(encoding="utf-8")

    # 1. Config checks: drawer static modules have interval: "once" and tooltip enabled
    static_drawer_modules = [
        "custom/apps",
        "custom/settuings",
        "custom/wf-record-launch",
        "custom/power",
        "custom/quit",
        "custom/lock",
        "custom/suspend",
        "custom/reboot",
        "custom/shutdown",
    ]
    for mod_name in static_drawer_modules:
        mod = config[mod_name]
        assert mod.get("interval") == "once", (
            f"{mod_name} must set interval: 'once' for reliable tooltip initialization"
        )
        assert mod.get("tooltip") is True, f"{mod_name} must enable tooltips"
        assert "tooltip-format" in mod, f"{mod_name} must declare a tooltip-format"

    # 2. CSS checks: #custom-settuings is not in the card list
    for selectors, body in _css_blocks(css):
        if "#custom-settuings" in selectors:
            padding = _declared(body, "padding")
            assert padding != ["2px 10px"], "#custom-settuings must not carry card padding"
            bg = _declared(body, "background-color")
            assert bg != ["@bg"], "#custom-settuings must not carry card resting background"

    # 3. CSS checks: drawer container classes have padding: 0
    submodule_classes = {
        ".apps-submodule",
        ".power-submodule",
        ".hardware-submodule",
        ".bluetooth-submodule",
        ".removable-drives-submodule",
    }
    found_submodules = False
    for selectors, body in _css_blocks(css):
        if any(s in submodule_classes for s in selectors):
            padding = _declared(body, "padding")
            assert padding == ["0"], f"{selectors} must declare padding: 0 to eliminate dead hitbox gaps"
            found_submodules = True
    assert found_submodules, "drawer submodule classes must be configured in style.css"


def test_tooltips_valid_pango_markup():
    """All tooltip-format strings in config.jsonc must be valid Pango markup.

    Unescaped ampersands (&) or malformed tags cause GTK's pango_parse_markup()
    to fail with a warning, leaving the widget without a valid tooltip and
    causing GTK to retain the previous module's tooltip on hover.
    """
    import xml.etree.ElementTree as ET

    config = _parse_jsonc((PACKAGE_DIR / "config.jsonc").read_text(encoding="utf-8"))
    for mod_name, mod in config.items():
        if not isinstance(mod, dict):
            continue
        for key, val in mod.items():
            if key.startswith("tooltip-format") and isinstance(val, str):
                # Replace format placeholders {name} with dummy text before XML validation
                dummy = re.sub(r"\{[^{}]*\}", "test", val)
                try:
                    ET.fromstring(f"<markup>{dummy}</markup>")
                except Exception as exc:
                    raise AssertionError(
                        f"Invalid Pango markup in {mod_name}.{key}: {val!r} ({exc})"
                    ) from exc


def test_removable_drives_drawer_styling():
    """Removable drives drawer styling:

    1. Resting group container (#group-removable-drives) has padding: 0, margin: 0,
       border: none, and transparent background so that when all submodules return {}
       (no USB drives attached), the group collapses completely to 0x0 px.
    2. Expanded group container (#group-removable-drives:hover) carries the continuous
       card background (@bg, 1px @line border, 2px radius, 2px 3px padding).
    3. Resting handle (#custom-removable-drives) carries the card styling (@bg, 1px @line border,
       2px 10px padding) so it renders as a normal card when closed.
    4. Expanded handle (#group-removable-drives:hover #custom-removable-drives) flattens
       to transparent background and border, matching child action buttons.
    """
    css = (PACKAGE_DIR / "style.css").read_text(encoding="utf-8")
    blocks = _css_blocks(css)

    # 1. Resting group container is zeroed out
    found_resting_group = False
    for selectors, body in blocks:
        if "#group-removable-drives" in selectors:
            assert _declared(body, "padding") == ["0"]
            assert _declared(body, "margin") == ["0"]
            assert _declared(body, "border") == ["none"]
            assert _declared(body, "background-color") == ["transparent"]
            found_resting_group = True
            break
    assert found_resting_group, "resting #group-removable-drives rule not found"

    # 2. Expanded group container has card styling
    found_expanded_group = False
    for selectors, body in blocks:
        if "#group-removable-drives:hover" in selectors:
            assert _declared(body, "background-color") == ["@bg"]
            assert _declared(body, "border") == ["1px solid @line"]
            assert _declared(body, "padding") == ["2px 3px"]
            assert _declared(body, "margin") == ["0 2px"]
            found_expanded_group = True
            break
    assert found_expanded_group, "#group-removable-drives:hover rule not found"

    # 3. Resting handle has card styling
    found_resting_handle = False
    for selectors, body in blocks:
        if selectors == ["#custom-removable-drives"]:
            assert _declared(body, "background-color") == ["@bg"]
            assert _declared(body, "border") == ["1px solid @line"]
            assert _declared(body, "padding") == ["2px 10px"]
            found_resting_handle = True
            break
    assert found_resting_handle, "resting #custom-removable-drives card rule not found"

    # 4. Expanded handle flattens inside open drawer
    found_flattened_handle = False
    for selectors, body in blocks:
        if "#group-removable-drives:hover #custom-removable-drives" in selectors:
            assert _declared(body, "background-color") == ["transparent"]
            assert _declared(body, "border") == ["1px solid transparent"]
            found_flattened_handle = True
            break
    assert found_flattened_handle, "flattened handle rule inside open drawer not found"



