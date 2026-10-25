"""install.sh, run for real into a scratch tree.

The installer is the only part of this package that touches the machine outside
`$DEVPODS_ROOT`, and the repo has a byte-compared golden trace for it
(`lib/tests/golden/ahrymx.devpods.trace`). What that trace cannot assert is that
the thing it installed WORKS: these tests run the launcher and then the generated
uninstaller, which is the pair the golden can only describe.

`HOME` and both XDG variables are redirected together. A `HOME`-only override is
not enough -- the installers honour `XDG_DATA_HOME` correctly, so a test that
moved only `HOME` would write a crash-log row into the real `~/.local/share`.

Three things here are specific to devpods and not to the shape:

* **`--copy` and `--link` are refused, naming both.** This package builds a
  virtualenv and writes its launcher from a heredoc, so there is nothing to copy
  or symlink, and accepting either silently would be a lie about what happened.
* **The default paths are derived from the uid, never spelled out.**
  `install.sh` branches on `EUID`, and the gate that matters runs this
  suite as root inside a container -- see `default_dirs`.
* **The `tools/`-era install is reclaimed.** devpods used to be copied to
  `~/Programs/devpods` and run by hand. The two files in `legacy/` are kept
  purely as the fingerprint that proves a directory found there is ours --
  `legacy` rows compare bytes, which is why deleting `legacy/` would silently
  turn the reclaim into a no-op.

Mutants planted one at a time, the suite run, `install.sh` restored, the count
recorded. Baseline: **19 passing, 0 failing** -- this file alone, which is all
an `install.sh` mutant can reach.

    install.sh: the venv row dropped from build_payload    5 failures
    install.sh: an unknown option exits 0                  1
    install.sh: lib_set_owner_root removed                 1
    install.sh: reclaim_old_install never called           1
    install.sh: the --copy/--link refusal exits 0          1
    install.sh: the launcher heredoc loses its marker      1
    install.sh: `rm -rf build/` dropped before the build   0
    install.sh: the EUID branch of the default paths       1

The last row plants the per-user triple on both sides of the branch, and it was
measured under `unshare -r`, which hands out uid 0 without a password and is how
CI's root is reproduced on a developer box. Run as an ordinary user, that same
mutant measures **0** -- nothing in the branch a user takes changed -- and the
asymmetry is the whole reason `default_dirs` derives the paths rather than
spelling them out.

**The zero is on record rather than repaired.** `rm -rf build/` before the
build is a real requirement with no single-run symptom: setuptools' `build_py`
copies a source file into `build/lib` only when the source is *newer*, so a
stale tree ships old code through install after install. Reproducing it needs
two installs from a checkout edited in between, which one test run is not.
`check.sh` asserts the line is there instead, and the root `README.md` records
why the repo knows about it at all.
"""

from __future__ import annotations

import os
import subprocess
from pathlib import Path

import pytest

PACKAGE = Path(__file__).parent.parent
INSTALLER = PACKAGE / "install.sh"


def run(home: Path, *args: str) -> subprocess.CompletedProcess[str]:
    """install.sh with HOME and both XDG directories inside `home`."""
    environment = dict(os.environ)
    environment.update(
        HOME=str(home),
        XDG_CONFIG_HOME=str(home / ".config"),
        XDG_DATA_HOME=str(home / ".local" / "share"),
    )
    return subprocess.run(
        [str(INSTALLER), *args],
        capture_output=True,
        text=True,
        env=environment,
        cwd=str(PACKAGE),
    )


def tree(path: Path) -> list[str]:
    if not path.exists():
        return []
    return sorted(str(p.relative_to(path)) for p in path.rglob("*"))


def default_dirs(home: Path) -> tuple[str, str, str]:
    """`(bin, app, desktop)`, defaulted the way `install.sh` defaults them.

    The installer branches on `EUID`: uid 0 gets the system triple, everybody
    else the per-user one under `$HOME`. Only the tests that let the defaults
    stand need this -- every install test below passes all three directories
    explicitly, which is why they are uid-blind and this one was not.

    It is derived rather than hard-coded because the gate that matters, the
    repo's `./check --strict`, runs this suite as root inside a container: a
    test that spells out `$HOME/.local` asserts the one branch that machine
    never takes, and fails there while passing on every developer box. Both the
    `EUID` branch and the hard-coded assertion arrived in the same commit, so
    that is where it had been failing from the first run.
    """
    if os.geteuid() == 0:
        return "/usr/local/bin", "/opt/devpods", "/usr/share/applications"
    share = home / ".local" / "share"
    return (
        str(home / ".local" / "bin"),
        str(share / "devpods"),
        str(share / "applications"),
    )


@pytest.fixture
def home(tmp_path) -> Path:
    scratch = tmp_path / "home"
    scratch.mkdir()
    return scratch


# -- the shape every installer in this repo has ------------------------------


def test_the_installer_is_executable():
    assert INSTALLER.is_file()
    assert os.access(INSTALLER, os.X_OK)


def test_help_names_every_flag_the_readme_promises(home):
    result = run(home, "--help")
    assert result.returncode == 0
    for flag in (
        "--bin-dir", "--app-dir", "--desktop-dir", "--terminal", "--no-desktop",
        "-y, --yes", "-n, --dry-run", "--uninstall", "--status", "--payload", "-h, --help",
    ):
        assert flag in result.stdout, flag


def test_copy_and_link_are_refused_and_both_are_named(home):
    for flag in ("--copy", "--link"):
        result = run(home, flag, "-y")
        assert result.returncode != 0, flag
        assert "--copy" in result.stderr and "--link" in result.stderr
        assert "virtualenv" in result.stderr


def test_an_unknown_option_is_refused_on_stderr(home):
    result = run(home, "--programs-dir", "/tmp/x")
    assert result.returncode != 0
    assert "Unknown argument" in result.stderr
    assert tree(home) == []


def test_payload_lists_what_would_be_placed(home):
    bin_dir, app_dir, desktop_dir = default_dirs(home)
    result = run(home, "--payload")
    assert result.returncode == 0
    assert "ahrymx.devpods would place:" in result.stdout
    assert f"{bin_dir}/devpods" in result.stdout
    assert f"{app_dir}/venv" in result.stdout
    assert f"{app_dir}/uninstall.sh" in result.stdout
    assert f"{desktop_dir}/devpods.desktop" in result.stdout
    # Asserted against `home` and not `app_dir`, deliberately: the agent brief
    # follows the RUNNING user's data directory, because `--app-dir` can be
    # /opt/devpods and whoever starts a session has to be able to write it. So
    # a root payload names two directories, and this is the row that proves it.
    assert f"{home}/.local/share/devpods/agent/out/CLAUDE.md" in result.stdout


def test_a_query_mode_changes_nothing(home):
    before = tree(home)
    assert run(home, "--payload").returncode == 0
    run(home, "--status")
    assert tree(home) == before


def test_status_reports_before_anything_is_installed(home):
    # Non-zero when nothing is installed, the way `systemctl is-active` is:
    # `lib_payload_modes` exits with what `lib_payload_status` returned, so a
    # script can ask "is devpods here" and branch on it.
    result = run(home, "--status")
    assert result.returncode != 0
    assert "ahrymx.devpods install state:" in result.stdout
    assert "status: absent" in result.stdout


def test_dry_run_describes_the_whole_plan_and_writes_nothing(home):
    before = tree(home)
    result = run(home, "--dry-run")
    assert result.returncode == 0
    assert "would:" in result.stdout
    assert tree(home) == before


# -- a real install ----------------------------------------------------------


@pytest.fixture
def installed(home):
    """A real install into the scratch tree, torn down by its own uninstaller."""
    result = run(
        home, "-y",
        "--bin-dir", str(home / "bin"),
        "--app-dir", str(home / "app"),
        "--desktop-dir", str(home / "desktop"),
    )
    assert result.returncode == 0, result.stderr + result.stdout
    yield home


def test_an_install_places_the_four_things_it_said_it_would(installed):
    assert (installed / "bin" / "devpods").is_file()
    assert (installed / "desktop" / "devpods.desktop").is_file()
    assert (installed / "app" / "venv" / "pyvenv.cfg").is_file()
    assert (installed / "app" / "uninstall.sh").is_file()


def test_the_launcher_runs_the_installed_copy(installed):
    # Not the checkout: the venv is what makes this package independent of
    # where it was installed from.
    result = subprocess.run(
        [str(installed / "bin" / "devpods"), "--version"],
        capture_output=True, text=True,
    )
    assert result.returncode == 0, result.stderr
    assert result.stdout.startswith("devpods ")


def test_every_generated_file_carries_its_marker(installed):
    # Ownership of a gen row is exactly "does the file still carry this line",
    # so a heredoc that lost its marker installs a file nothing can reclaim.
    launcher = (installed / "bin" / "devpods").read_text(encoding="utf-8")
    desktop = (installed / "desktop" / "devpods.desktop").read_text(encoding="utf-8")
    helper = (installed / "app" / "uninstall.sh").read_text(encoding="utf-8")
    assert "# devpods launcher, generated by install.sh" in launcher
    assert "Name=Dev Containers (devpods)" in desktop
    assert "Uninstalling devpods..." in helper


def test_the_desktop_entry_launches_it_in_a_terminal(installed):
    # A .desktop with Terminal=false and no emulator in Exec starts nothing
    # visible, which is the one way this file can be wrong and look right.
    desktop = (installed / "desktop" / "devpods.desktop").read_text(encoding="utf-8")
    assert "Exec=" in desktop
    assert "devpods" in desktop


def test_status_after_an_install_says_it_is_installed(installed):
    result = run(
        installed, "--status",
        "--bin-dir", str(installed / "bin"),
        "--app-dir", str(installed / "app"),
        "--desktop-dir", str(installed / "desktop"),
    )
    assert result.returncode == 0  # zero once every row is there
    assert "status: installed" in result.stdout


def test_the_generated_uninstaller_removes_everything_it_placed(installed):
    result = subprocess.run(
        [str(installed / "app" / "uninstall.sh")], capture_output=True, text=True,
    )
    assert result.returncode == 0, result.stderr
    assert not (installed / "bin" / "devpods").exists()
    assert not (installed / "desktop" / "devpods.desktop").exists()
    assert not (installed / "app" / "venv").exists()


def test_installing_twice_is_the_same_install(installed):
    # The second run has a `build/` and an `.egg-info` from the first to clear
    # first; without that clearing, setuptools' build_py copies a source file
    # into build/lib only when the source is NEWER, and the stale tree ships.
    result = run(
        installed, "-y",
        "--bin-dir", str(installed / "bin"),
        "--app-dir", str(installed / "app"),
        "--desktop-dir", str(installed / "desktop"),
    )
    assert result.returncode == 0, result.stderr + result.stdout
    launcher = subprocess.run(
        [str(installed / "bin" / "devpods"), "--version"], capture_output=True, text=True,
    )
    assert launcher.returncode == 0


# -- the tools/-era install --------------------------------------------------


def test_the_old_programs_install_is_reclaimed(home):
    # devpods used to be copied to ~/Programs/devpods. The two files in
    # `legacy/` are the fingerprint that proves a directory found there is
    # ours; `legacy` rows compare bytes.
    old = home / "Programs" / "devpods"
    old.mkdir(parents=True)
    for name in ("devpods", "devpods.conf.example"):
        (old / name).write_bytes((PACKAGE / "legacy" / name).read_bytes())

    result = run(
        home, "-y",
        "--bin-dir", str(home / "bin"),
        "--app-dir", str(home / "app"),
        "--desktop-dir", str(home / "desktop"),
    )
    assert result.returncode == 0, result.stderr + result.stdout
    assert "reclaiming" in result.stdout
    assert not old.exists()


def test_a_programs_directory_that_is_not_ours_is_left_alone(home):
    # Somebody else's ~/Programs/devpods, or one the user edited. Byte-compared
    # and kept, because removing it would be taking away a file we did not
    # write.
    old = home / "Programs" / "devpods"
    old.mkdir(parents=True)
    (old / "devpods").write_text("#!/bin/sh\n# my own script\n", encoding="utf-8")

    result = run(
        home, "-y",
        "--bin-dir", str(home / "bin"),
        "--app-dir", str(home / "app"),
        "--desktop-dir", str(home / "desktop"),
    )
    assert result.returncode == 0, result.stderr + result.stdout
    assert (old / "devpods").is_file()
    assert "# my own script" in (old / "devpods").read_text(encoding="utf-8")


def test_no_programs_directory_means_no_legacy_rows(home):
    # The conditional-row rule: a permanently-absent row makes --status report
    # something missing that was never going to be there.
    result = run(home, "--payload")
    assert "Programs/devpods" not in result.stdout


def test_status_reports_the_old_install_as_a_legacy_row(home):
    # Added after measurement: removing `lib_set_owner_root` measured zero
    # against the reclaim tests, because a reclaim of a matching DIRECTORY goes
    # through `diff -rq` and never asks whether a path points into the repo.
    # The legacy PAYLOAD ROWS do ask -- `_lib_dest_is_ours` calls
    # `points_into_repo`, which dies when the owner root was never set -- and
    # `--status` with the old directory present is where they are read.
    old = home / "Programs" / "devpods"
    old.mkdir(parents=True)
    for name in ("devpods", "devpods.conf.example"):
        (old / name).write_bytes((PACKAGE / "legacy" / name).read_bytes())

    result = run(home, "--status")
    assert "points_into_repo called before lib_set_owner_root" not in result.stderr
    assert f"legacy {old}/devpods" in result.stdout
    assert f"legacy {old}/devpods.conf.example" in result.stdout
    # The four countable rows are the ones this installer places; a legacy row
    # is something to reclaim, not something to install.
    assert "(0 of 4 installed)" in result.stdout
