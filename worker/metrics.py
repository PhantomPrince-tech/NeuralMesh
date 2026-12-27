"""Real hardware & process metrics collector using psutil."""

from __future__ import annotations

import platform
import socket
from typing import Any

import psutil


def detect_local_ip() -> str:
    try:
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
            s.connect(("8.8.8.8", 80))
            return s.getsockname()[0]
    except Exception:
        return "127.0.0.1"


def prime_cpu_percent() -> None:
    """Prime psutil's non-blocking CPU percent measurement."""
    psutil.cpu_percent(interval=None)


def collect_system_metrics() -> dict[str, Any]:
    """Return real CPU, RAM, and host metadata from psutil."""
    vm = psutil.virtual_memory()
    cpu_pct = float(psutil.cpu_percent(interval=None))
    logical_cores = int(psutil.cpu_count(logical=True) or 1)
    total_ram_gb = vm.total / (1024 ** 3)
    avail_ram_gb = vm.available / (1024 ** 3)

    return {
        "hostname": socket.gethostname(),
        "ip_address": detect_local_ip(),
        "platform": f"{platform.system()} {platform.release()}",
        "logical_cores": logical_cores,
        "total_ram_gb": round(total_ram_gb, 2),
        "ram_available_gb": round(avail_ram_gb, 2),
        "cpu_percent": round(max(0.0, min(100.0, cpu_pct)), 1),
        "ram_percent": round(max(0.0, min(100.0, float(vm.percent))), 1),
    }
