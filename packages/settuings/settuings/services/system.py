"""System diagnostic and hardware information service."""

from __future__ import annotations

import os
import platform
import socket
from typing import TYPE_CHECKING

from settuings.core.models import SystemInfo

if TYPE_CHECKING:
    from settuings.wm.base import WMBackend


class SystemService:
    """Collects hardware and OS diagnostics."""

    def __init__(self, wm_backend: WMBackend):
        self._wm_backend = wm_backend

    def get_system_info(self) -> SystemInfo:
        hostname = socket.gethostname()
        uname = platform.uname()
        kernel = uname.release
        arch = uname.machine

        # Pretty OS name
        os_name = "Linux"
        if os.path.exists("/etc/os-release"):
            try:
                with open("/etc/os-release", "r") as f:
                    for line in f:
                        if line.startswith("PRETTY_NAME="):
                            os_name = line.strip().split("=", 1)[1].strip("\"'")
                            break
            except Exception:
                pass

        # Uptime
        uptime_str = "Unknown"
        if os.path.exists("/proc/uptime"):
            try:
                with open("/proc/uptime", "r") as f:
                    seconds = float(f.readline().split()[0])
                    days = int(seconds // 86400)
                    hours = int((seconds % 86400) // 3600)
                    mins = int((seconds % 3600) // 60)
                    uptime_str = f"{days}d {hours}h {mins}m" if days > 0 else f"{hours}h {mins}m"
            except Exception:
                pass

        # CPU info
        cpu_model = "Generic CPU"
        cpu_cores = os.cpu_count() or 4
        if os.path.exists("/proc/cpuinfo"):
            try:
                with open("/proc/cpuinfo", "r") as f:
                    for line in f:
                        if "model name" in line:
                            cpu_model = line.split(":", 1)[1].strip()
                            break
            except Exception:
                pass

        # Memory info
        mem_total_mb = 16384
        mem_avail_mb = 8192
        if os.path.exists("/proc/meminfo"):
            try:
                with open("/proc/meminfo", "r") as f:
                    data = {}
                    for line in f:
                        parts = line.split(":")
                        if len(parts) == 2:
                            data[parts[0].strip()] = parts[1].strip()
                    if "MemTotal" in data:
                        mem_total_mb = int(data["MemTotal"].split()[0]) // 1024
                    if "MemAvailable" in data:
                        mem_avail_mb = int(data["MemAvailable"].split()[0]) // 1024
            except Exception:
                pass

        mem_used_mb = max(0, mem_total_mb - mem_avail_mb)

        # CPU usage estimation (rough from loadavg)
        cpu_usage_pct = 12.5
        try:
            load1, _, _ = os.getloadavg()
            cpu_usage_pct = min(100.0, round((load1 / cpu_cores) * 100, 1))
        except Exception:
            pass

        return SystemInfo(
            hostname=hostname,
            os_name=os_name,
            kernel=kernel,
            architecture=arch,
            uptime=uptime_str,
            cpu_model=cpu_model,
            cpu_cores=cpu_cores,
            cpu_usage_pct=cpu_usage_pct,
            ram_used_mb=mem_used_mb,
            ram_total_mb=mem_total_mb,
            wm_name=self._wm_backend.display_name,
            wm_version=self._wm_backend.get_version(),
            wm_backend_name=self._wm_backend.name,
            is_mock=(self._wm_backend.name == "mock"),
        )
