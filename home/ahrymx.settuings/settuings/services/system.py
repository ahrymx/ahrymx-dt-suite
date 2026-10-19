"""What this machine is, and what it is doing right now.

Two things about this service changed when the diagnostics menu grew a Hardware
and a Storage page, and both are about honesty:

**It no longer invents anything.** It used to answer an unreadable
`/proc/meminfo` with `mem_total_mb = 16384` and `mem_avail_mb = 8192`, and an
unreadable `/proc/stat` with `cpu_usage_pct = 12.5`. A machine with a broken
procfs therefore showed a confident "8192MB / 16384MB (50%)" and nothing
anywhere said the numbers were made up. Every such field is now optional, an
unread one stays `None`, and the views print "unknown". A diagnostics page that
guesses is worse than one that admits a gap.

**CPU load is measured rather than inferred.** `loadavg / cores` is not CPU
utilisation -- it counts runnable *and* uninterruptible tasks, so a box blocked
on a disk reads as busy -- and it is the one number on the page people compare
against `top`. This reads `/proc/stat` and reports the delta between two reads,
per core as well as overall. The very first read has no previous snapshot to
subtract, so it takes one 100ms sample; that is a bounded, once-per-service
block, and it matters because views build on the event loop (there is no worker
thread anywhere in this app) and a blank CPU card on first paint is worse than
a tenth of a second.

The state is cached for `_TTL_SECONDS`, which also fixed a smaller thing: the
Diagnostics view read the whole machine twice per rebuild, once in `build()`
and again in `after_build()` to set the memory bar.
"""

from __future__ import annotations

import logging
import os
import platform
import shutil
import socket
import subprocess
import time
from pathlib import Path
from typing import TYPE_CHECKING

from settuings.core.models import SystemInfo
from settuings.services.lazy import LazyState

if TYPE_CHECKING:
    from settuings.wm.base import WMBackend

logger = logging.getLogger(__name__)

# Short, because this is the page where a stale reading is visibly wrong: the
# memory bar and the per-core load are what people watch move.
_TTL_SECONDS = 2.0
# How long the first read is allowed to block to get a CPU delta at all.
_FIRST_SAMPLE_S = 0.1
# The shortest interval worth dividing by, as jiffies per core. The kernel
# accounts CPU time at 100Hz, so ten jiffies is a tenth of a second and gives
# each core's percentage a resolution of 10 points. Anything shorter -- two
# reads a few milliseconds apart, which is what pressing Refresh right after
# the page built looks like -- would report every core as 0 or 100.
_MIN_JIFFIES_PER_CORE = 10
_SYSTEMCTL_TIMEOUT = 2.0

# The EFI variable carrying Secure Boot state. The GUID is the global EFI one
# and is part of the name, not a path component.
_SECURE_BOOT_VAR = "SecureBoot-8be4df61-93ca-11d2-aa0d-00e098032b8c"


def _read_text(path: Path) -> str | None:
    try:
        return path.read_text(encoding="utf-8", errors="replace").strip() or None
    except OSError:
        return None


class SystemService:
    """Collects hardware and OS diagnostics."""

    # Reads /proc/{uptime,cpuinfo,meminfo,stat,cmdline}, /etc/os-release and
    # /sys/firmware, and asks the WM backend its version; deferred to the first
    # read of the state (services/lazy.py).
    _state = LazyState()

    def __init__(
        self,
        wm_backend: WMBackend,
        proc_root: str = "/proc",
        etc_root: str = "/etc",
        sys_firmware_root: str = "/sys/firmware",
    ):
        self._wm_backend = wm_backend
        self._proc = Path(proc_root)
        self._etc = Path(etc_root)
        self._firmware = Path(sys_firmware_root)
        # (busy jiffies, total jiffies) per line of /proc/stat, index 0 being
        # the "cpu" aggregate. None until something has read it once.
        self._prev_ticks: list[tuple[int, int]] | None = None
        self._last_update = time.monotonic()
        self._state = None

    # -- the state ------------------------------------------------------------

    def _load_state(self) -> None:
        self._state = self._probe()
        self._last_update = time.monotonic()

    def get_system_info(self, force_refresh: bool = False) -> SystemInfo:
        """The machine as last read, re-reading it when that has gone stale.

        The attribute is touched before the staleness test so the deferred
        first probe runs exactly once: testing the clock first would probe,
        then read the attribute, and probe again.
        """
        info = self._state
        now = time.monotonic()
        if force_refresh or info is None or (now - self._last_update > _TTL_SECONDS):
            info = self._state = self._probe()
            self._last_update = now
        return info

    # Every other service in this layer calls its accessor `get_state`. This
    # one kept `get_system_info` because it is in the views and in the tests,
    # and the alias is what makes it answer to both.
    def get_state(self, force_refresh: bool = False) -> SystemInfo:
        return self.get_system_info(force_refresh=force_refresh)

    # -- the probe ------------------------------------------------------------

    def _probe(self) -> SystemInfo:
        uname = platform.uname()
        overall, per_core = self._cpu_usage()
        mem_total_mb, mem_avail_mb, swap_total_mb, swap_free_mb = self._memory()
        failed, failed_read = self._failed_units()

        return SystemInfo(
            hostname=socket.gethostname(),
            os_name=self._os_name(),
            kernel=uname.release,
            architecture=uname.machine,
            uptime=self._uptime(),
            cpu_model=self._cpu_model(),
            cpu_cores=os.cpu_count(),
            cpu_usage_pct=overall,
            cpu_per_core_pct=per_core,
            load_avg=self._load_avg(),
            ram_used_mb=(
                None
                if mem_total_mb is None or mem_avail_mb is None
                else max(0, mem_total_mb - mem_avail_mb)
            ),
            ram_total_mb=mem_total_mb,
            swap_used_mb=(
                None
                if swap_total_mb is None or swap_free_mb is None
                else max(0, swap_total_mb - swap_free_mb)
            ),
            swap_total_mb=swap_total_mb,
            firmware=self._firmware_kind(),
            secure_boot=self._secure_boot(),
            kernel_cmdline=_read_text(self._proc / "cmdline"),
            failed_units=failed,
            failed_units_read=failed_read,
            wm_name=self._wm_backend.display_name,
            wm_version=self._wm_backend.get_version(),
            wm_backend_name=self._wm_backend.name,
            is_mock=(self._wm_backend.name == "mock"),
        )

    def _os_name(self) -> str:
        """PRETTY_NAME from os-release, or plain "Linux" when there is none.

        This is the one fallback that stays, because it is a *label* and not a
        measurement: calling an unidentified Linux "Linux" states no fact that
        could be wrong.
        """
        raw = _read_text(self._etc / "os-release")
        if raw:
            for line in raw.splitlines():
                if line.startswith("PRETTY_NAME="):
                    return line.split("=", 1)[1].strip().strip("\"'")
        return "Linux"

    def _uptime(self) -> str:
        raw = _read_text(self._proc / "uptime")
        if not raw:
            return "Unknown"
        try:
            seconds = float(raw.split()[0])
        except (ValueError, IndexError):
            return "Unknown"
        days = int(seconds // 86400)
        hours = int((seconds % 86400) // 3600)
        mins = int((seconds % 3600) // 60)
        return f"{days}d {hours}h {mins}m" if days > 0 else f"{hours}h {mins}m"

    def _cpu_model(self) -> str | None:
        raw = _read_text(self._proc / "cpuinfo")
        if not raw:
            return None
        for line in raw.splitlines():
            # x86 says "model name"; arm64 says "Model" or nothing at all, in
            # which case this stays None rather than becoming "Generic CPU".
            if line.startswith("model name") and ":" in line:
                return line.split(":", 1)[1].strip() or None
        return None

    def _load_avg(self) -> tuple[float, float, float] | None:
        try:
            one, five, fifteen = os.getloadavg()
        except OSError:
            return None
        return (round(one, 2), round(five, 2), round(fifteen, 2))

    def _memory(self) -> tuple[int | None, int | None, int | None, int | None]:
        """MemTotal, MemAvailable, SwapTotal, SwapFree in MiB, each or None."""
        raw = _read_text(self._proc / "meminfo")
        if not raw:
            return (None, None, None, None)
        wanted = ("MemTotal", "MemAvailable", "SwapTotal", "SwapFree")
        found: dict[str, int] = {}
        for line in raw.splitlines():
            key, _, value = line.partition(":")
            if key in wanted:
                try:
                    found[key] = int(value.split()[0]) // 1024
                except (ValueError, IndexError):
                    continue
        return tuple(found.get(key) for key in wanted)  # type: ignore[return-value]

    # -- CPU utilisation ------------------------------------------------------

    def _cpu_usage(self) -> tuple[float | None, list[float]]:
        """Overall and per-core busy percentage since the previous read.

        Returns `(None, [])` when /proc/stat cannot be read -- not a plausible
        12.5%.
        """
        ticks = self._read_stat()
        if ticks is None:
            return (None, [])

        previous = self._prev_ticks
        no_baseline = (
            previous is None
            or len(previous) != len(ticks)
            # Also when too little time has passed to divide by: pressing
            # Refresh a moment after the page built would otherwise report
            # every core at 0 from an interval of two jiffies.
            or (ticks[0][1] - previous[0][1])
            < _MIN_JIFFIES_PER_CORE * max(1, len(ticks) - 1)
        )
        if no_baseline:
            # One short sample, which costs a tenth of a second and is what
            # stops the first paint of the CPU card from being blank. At the
            # kernel's 100Hz accounting that is ten jiffies per core, so a
            # sampled reading lands on a multiple of 10%; the readings after
            # it, taken a whole TTL apart, are as fine as /proc/stat gets.
            time.sleep(_FIRST_SAMPLE_S)
            later = self._read_stat()
            if later is None or len(later) != len(ticks):
                self._prev_ticks = ticks
                return (None, [])
            previous, ticks = ticks, later

        self._prev_ticks = ticks
        percentages = [_busy_percent(before, after) for before, after in zip(previous, ticks)]
        overall = percentages[0] if percentages else None
        per_core = [value for value in percentages[1:] if value is not None]
        # A core whose counters did not move is reported as 0.0, but a core
        # that could not be read at all is dropped -- so a partial list is
        # shorter rather than padded with invented zeroes.
        if len(per_core) != len(percentages) - 1:
            per_core = []
        return (overall, per_core)

    def _read_stat(self) -> list[tuple[int, int]] | None:
        """(busy, total) jiffies for the aggregate and then each core."""
        raw = _read_text(self._proc / "stat")
        if not raw:
            return None
        ticks: list[tuple[int, int]] = []
        for line in raw.splitlines():
            if not line.startswith("cpu"):
                continue
            fields = line.split()
            try:
                values = [int(field) for field in fields[1:]]
            except ValueError:
                return None
            if len(values) < 4:
                return None
            total = sum(values)
            # Columns 3 and 4 are idle and iowait. Everything else is the
            # kernel or a process having done something.
            idle = values[3] + (values[4] if len(values) > 4 else 0)
            ticks.append((total - idle, total))
        return ticks or None

    # -- boot and firmware ----------------------------------------------------

    def _firmware_kind(self) -> str | None:
        efi = self._firmware / "efi"
        try:
            if efi.exists():
                return "UEFI"
        except OSError:
            return None
        return "BIOS" if self._firmware.exists() else None

    def _secure_boot(self) -> bool | None:
        """Secure Boot state from efivars, or None when the variable is absent.

        "The firmware does not expose this variable" and "Secure Boot is off"
        are different answers, and a BIOS machine reported as "Secure Boot:
        disabled" implies a setting it does not have. efivarfs prefixes every
        variable with 4 bytes of attributes, so the state is the fifth byte.
        """
        path = self._firmware / "efi" / "efivars" / _SECURE_BOOT_VAR
        try:
            raw = path.read_bytes()
        except OSError:
            return None
        if len(raw) < 5:
            return None
        return raw[4] == 1

    def _failed_units(self) -> tuple[list[str], bool]:
        """Systemd units in a failed state, and whether anything could look.

        This is the one `systemctl` call in the package without `--user`, and
        it is safe: `list-units --failed` is a read-only query over the system
        manager's bus, which every local user may make. Nothing here starts,
        stops or enables a system unit -- those all stay in the user scope.
        """
        if shutil.which("systemctl") is None:
            return ([], False)
        try:
            result = subprocess.run(
                ["systemctl", "list-units", "--failed", "--no-legend", "--plain"],
                capture_output=True,
                text=True,
                timeout=_SYSTEMCTL_TIMEOUT,
            )
        except (OSError, subprocess.SubprocessError) as exc:
            logger.debug("Cannot list failed units: %s", exc)
            return ([], False)
        if result.returncode != 0:
            return ([], False)
        units = []
        for line in (result.stdout or "").splitlines():
            fields = line.split()
            if fields:
                units.append(fields[0])
        return (units, True)


def _busy_percent(before: tuple[int, int], after: tuple[int, int]) -> float | None:
    """Busy share of the jiffies that passed between two /proc/stat reads."""
    busy = after[0] - before[0]
    total = after[1] - before[1]
    if total <= 0:
        return None
    return round(max(0.0, min(100.0, busy * 100.0 / total)), 1)
