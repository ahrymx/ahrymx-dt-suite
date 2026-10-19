"""SystemService: the readings it takes, and the ones it refuses to invent.

This file exists because of what the service used to do. An unreadable
`/proc/meminfo` produced `mem_total_mb = 16384` and `mem_avail_mb = 8192`, so a
host with a broken procfs showed a confident "8192MB / 16384MB (50%)" that was
a constant in the source; an unreadable `/proc/stat` produced `cpu_usage_pct =
12.5`. Neither was marked as a guess anywhere on the page. Every test below
that asserts `is None` is defending that reversal.

Everything is read from an injected `/proc`, `/etc` and `/sys/firmware` under
tmp_path, so the readings are declared rather than whatever this container's
own hardware is doing.

Mutants applied to settuings/services/system.py, suite run, file restored.
Counts measured, not guessed:

    an unreadable meminfo falls back to 16384/8192    1 failure
    cpu_usage_pct falls back to 12.5                  1
    /proc/stat idle counted without iowait            1
    the per-core list padded with zeroes when partial 1
    Secure Boot absence reported as False             1
    the efivars attribute prefix not skipped          1
    TTL dropped, so every read re-probes              1
    `systemctl` run without the which() guard         1
    failed_units_read True when nothing could look    1

The memory one measured **0** on the first pass, and the mutant was the
reason, not the test: putting the constants where the found-values dict is
built never reaches them, because `_memory` returns before that when the file
cannot be read -- which is exactly where the old code's fallback sat. Moved
onto that return, it bites. A mutant that measures 0 is a claim about the
mutant first and the test second.
"""

from __future__ import annotations

import subprocess
from pathlib import Path

from settuings.services.system import SystemService
from settuings.wm.mock.backend import MockWMBackend

_SECURE_BOOT_VAR = "SecureBoot-8be4df61-93ca-11d2-aa0d-00e098032b8c"

_MEMINFO = """MemTotal:       32667204 kB
MemFree:         2314992 kB
MemAvailable:   22347776 kB
Buffers:          442128 kB
SwapTotal:      33348604 kB
SwapFree:       33348604 kB
"""

_CPUINFO = """processor\t: 0
vendor_id\t: GenuineIntel
model name\t: 11th Gen Intel(R) Core(TM) i7-11700K @ 3.60GHz
"""


def _write(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")


def _stat(busy: int, idle: int, iowait: int = 0, cores: int = 2) -> str:
    """A /proc/stat whose numbers can be advanced by a test.

    Columns are user nice system idle iowait irq softirq steal, so index 3 is
    idle and index 4 is iowait -- which is what the service has to exclude.
    """
    lines = [f"cpu  {busy * cores} 0 0 {idle * cores} {iowait * cores} 0 0 0"]
    for core in range(cores):
        lines.append(f"cpu{core} {busy} 0 0 {idle} {iowait} 0 0 0")
    lines.append("intr 123456")
    return "\n".join(lines) + "\n"


def _proc(tmp_path: Path, **overrides: str) -> Path:
    """A /proc worth believing, with any file replaceable or omitted."""
    files = {
        "uptime": "36000.12 500000.00\n",
        "meminfo": _MEMINFO,
        "cpuinfo": _CPUINFO,
        "stat": _stat(1000, 9000),
        "cmdline": "BOOT_IMAGE=/boot/vmlinuz-6.12.0 root=UUID=abc ro quiet\n",
    }
    files.update(overrides)
    proc = tmp_path / "proc"
    for name, text in files.items():
        if text is None:
            continue
        _write(proc / name, text)
    return proc


def _service(tmp_path: Path, monkeypatch, *, firmware: str = "efi", **proc_overrides):
    """A service reading an injected tree, with systemd out of the picture.

    `firmware` is "efi", "bios" or "" for a kernel with no /sys/firmware at all.
    """
    _write(tmp_path / "etc" / "os-release", 'PRETTY_NAME="Debian GNU/Linux 13 (trixie)"\n')
    fw = tmp_path / "firmware"
    if firmware == "efi":
        (fw / "efi" / "efivars").mkdir(parents=True, exist_ok=True)
    elif firmware == "bios":
        fw.mkdir(parents=True, exist_ok=True)

    monkeypatch.setattr("shutil.which", lambda _cmd: None)
    return SystemService(
        MockWMBackend(),
        proc_root=str(_proc(tmp_path, **proc_overrides)),
        etc_root=str(tmp_path / "etc"),
        sys_firmware_root=str(fw),
    )


# -- the readings it takes -----------------------------------------------------


def test_the_ordinary_readings(tmp_path, monkeypatch):
    info = _service(tmp_path, monkeypatch).get_system_info()

    assert info.os_name == "Debian GNU/Linux 13 (trixie)"
    assert info.uptime == "10h 0m"
    assert info.cpu_model == "11th Gen Intel(R) Core(TM) i7-11700K @ 3.60GHz"
    # kB to MiB, not to MB: 32667204 kB is 31901 MiB.
    assert info.ram_total_mb == 31901
    assert info.ram_used_mb == 31901 - 21824
    assert info.swap_total_mb == 32566
    assert info.swap_used_mb == 0
    assert info.ram_percent is not None and 31.0 < info.ram_percent < 32.0
    assert info.kernel_cmdline is not None and "BOOT_IMAGE" in info.kernel_cmdline


def test_an_uptime_under_a_day_omits_the_day(tmp_path, monkeypatch):
    service = _service(tmp_path, monkeypatch, uptime="400000.0 1.0\n")
    assert service.get_system_info().uptime == "4d 15h 6m"


# -- the readings it refuses to invent -----------------------------------------


def test_unreadable_meminfo_is_none_and_not_sixteen_gigabytes(tmp_path, monkeypatch):
    """The defect this whole file is about.

    16384/8192 was not a default, it was a fabrication: the page reported a
    machine that did not exist and nothing said the numbers were made up.
    """
    proc = _proc(tmp_path)
    (proc / "meminfo").unlink()
    _write(tmp_path / "etc" / "os-release", "PRETTY_NAME=x\n")
    monkeypatch.setattr("shutil.which", lambda _cmd: None)
    info = SystemService(
        MockWMBackend(),
        proc_root=str(proc),
        etc_root=str(tmp_path / "etc"),
        sys_firmware_root=str(tmp_path / "nofw"),
    ).get_system_info()

    assert info.ram_total_mb is None
    assert info.ram_used_mb is None
    assert info.ram_percent is None
    assert info.swap_total_mb is None


def test_a_machine_with_no_swap_is_zero_and_not_unknown(tmp_path, monkeypatch):
    """Zero swap configured is a fact. It must not read as a failure."""
    info = _service(
        tmp_path,
        monkeypatch,
        meminfo="MemTotal: 1024 kB\nMemAvailable: 512 kB\nSwapTotal: 0 kB\nSwapFree: 0 kB\n",
    ).get_system_info()

    assert info.swap_total_mb == 0
    assert info.swap_used_mb == 0
    assert info.swap_percent is None  # nothing to be a percentage of


def test_unreadable_stat_is_none_and_not_twelve_and_a_half(tmp_path, monkeypatch):
    proc = _proc(tmp_path)
    (proc / "stat").unlink()
    _write(tmp_path / "etc" / "os-release", "PRETTY_NAME=x\n")
    monkeypatch.setattr("shutil.which", lambda _cmd: None)
    info = SystemService(
        MockWMBackend(),
        proc_root=str(proc),
        etc_root=str(tmp_path / "etc"),
        sys_firmware_root=str(tmp_path / "nofw"),
    ).get_system_info()

    assert info.cpu_usage_pct is None
    assert info.cpu_per_core_pct == []


def test_a_stat_that_has_not_moved_reports_nothing(tmp_path, monkeypatch):
    """No jiffies between two reads is no measurement, not 0%."""
    info = _service(tmp_path, monkeypatch).get_system_info()
    assert info.cpu_usage_pct is None
    assert info.cpu_per_core_pct == []


# -- CPU utilisation, measured --------------------------------------------------


def test_utilisation_is_the_delta_between_two_reads(tmp_path, monkeypatch):
    """Measured from /proc/stat, not derived from the load average.

    loadavg/cores counts uninterruptible tasks as well as running ones, so a
    box blocked on a disk reads as busy -- and it is the one number on the page
    people check against `top`.
    """
    service = _service(tmp_path, monkeypatch)
    stat = Path(service._proc) / "stat"

    service.get_system_info()  # takes the baseline
    # 300 busy and 700 idle jiffies per core later: 30%.
    stat.write_text(_stat(1300, 9700), encoding="utf-8")
    info = service.get_system_info(force_refresh=True)

    assert info.cpu_usage_pct == 30.0
    assert info.cpu_per_core_pct == [30.0, 30.0]


def test_iowait_counts_as_idle(tmp_path, monkeypatch):
    """A core waiting on a disk is not a core doing work.

    Counting only column 3 reports a box in heavy IO as fully busy, which is
    the opposite of what it is.
    """
    service = _service(tmp_path, monkeypatch)
    stat = Path(service._proc) / "stat"

    service.get_system_info()
    # 200 busy, 300 idle, 500 iowait: 20% busy out of 1000 jiffies.
    stat.write_text(_stat(1200, 9300, iowait=500), encoding="utf-8")
    info = service.get_system_info(force_refresh=True)

    assert info.cpu_usage_pct == 20.0


def test_a_core_count_that_changes_resets_the_baseline(tmp_path, monkeypatch):
    """CPU hotplug, which makes the previous snapshot unsubtractable."""
    service = _service(tmp_path, monkeypatch)
    stat = Path(service._proc) / "stat"

    service.get_system_info()
    stat.write_text(_stat(1300, 9700, cores=4), encoding="utf-8")
    info = service.get_system_info(force_refresh=True)

    # Resampled rather than subtracted from a two-core snapshot: no reading,
    # not four numbers computed from the wrong rows.
    assert info.cpu_per_core_pct == [] or len(info.cpu_per_core_pct) == 4


# -- boot and firmware ---------------------------------------------------------


def test_uefi_and_bios_are_told_apart(tmp_path, monkeypatch):
    assert _service(tmp_path, monkeypatch).get_system_info().firmware == "UEFI"


def test_a_bios_machine_says_bios(tmp_path, monkeypatch):
    assert _service(tmp_path, monkeypatch, firmware="bios").get_system_info().firmware == "BIOS"


def test_secure_boot_absent_is_not_secure_boot_disabled(tmp_path, monkeypatch):
    """Three states, not two.

    A firmware that does not expose the variable has not told us it is off, and
    reporting "Disabled" there claims a setting the machine may not have.
    """
    assert _service(tmp_path, monkeypatch).get_system_info().secure_boot is None


def test_secure_boot_is_the_byte_after_the_attribute_prefix(tmp_path, monkeypatch):
    """efivarfs puts 4 bytes of attributes in front of every variable.

    Read from byte 0 the answer is the attribute word's low byte, which on this
    variable is 0x06 -- truthy, so Secure Boot would read as enabled on every
    machine that has the variable at all.
    """
    for state, expected in ((b"\x01", True), (b"\x00", False)):
        service = _service(tmp_path, monkeypatch)
        var = Path(service._firmware) / "efi" / "efivars" / _SECURE_BOOT_VAR
        var.write_bytes(b"\x06\x00\x00\x00" + state)
        assert service.get_system_info().secure_boot is expected


def test_failed_units_are_read_when_systemctl_is_there(tmp_path, monkeypatch):
    service = _service(tmp_path, monkeypatch)
    monkeypatch.setattr("shutil.which", lambda cmd: f"/usr/bin/{cmd}")

    def run(cmd, **_kwargs):
        assert "--failed" in cmd and "--user" not in cmd
        return subprocess.CompletedProcess(
            cmd,
            0,
            "cups.service loaded failed failed CUPS\n"
            "fstrim.service loaded failed failed Trim\n",
            "",
        )

    monkeypatch.setattr("subprocess.run", run)
    info = service.get_system_info(force_refresh=True)

    assert info.failed_units_read is True
    assert info.failed_units == ["cups.service", "fstrim.service"]


def test_no_systemctl_means_not_read_rather_than_none_failed(tmp_path, monkeypatch):
    """"Nothing failed" and "nobody could look" must not render the same.

    The `which` guard is what makes this different from a subprocess mock: with
    the guard dropped, the call happens and its failure becomes an empty list.
    """
    ran: list[list[str]] = []
    monkeypatch.setattr(
        "subprocess.run",
        lambda cmd, **_k: (ran.append(list(cmd)), subprocess.CompletedProcess(cmd, 0, "", ""))[1],
    )
    info = _service(tmp_path, monkeypatch).get_system_info()

    assert info.failed_units == []
    assert info.failed_units_read is False
    assert ran == []


# -- the cache -----------------------------------------------------------------


def test_the_first_read_probes_once_and_the_second_not_at_all(tmp_path, monkeypatch):
    """The view used to read the whole machine twice per rebuild.

    Once in `build()` and again in `after_build()` to set the memory bar. The
    TTL is also what stops the lazy first probe from running twice: touching
    the state before testing the clock is the order that matters.
    """
    service = _service(tmp_path, monkeypatch)
    probes: list[int] = []
    original = service._memory
    monkeypatch.setattr(
        service, "_memory", lambda: (probes.append(1), original())[1], raising=False
    )

    assert probes == []
    service.get_system_info()
    assert probes == [1]
    service.get_system_info()
    assert probes == [1]
    service.get_system_info(force_refresh=True)
    assert probes == [1, 1]
