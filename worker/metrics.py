"""Real hardware & per-process metrics collector using psutil."""

from __future__ import annotations

import os
import platform
import socket
from typing import Any

import psutil

_PROC = psutil.Process(os.getpid())


def detect_local_ip() -> str:
    try:
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
            s.connect(("8.8.8.8", 80))
            return s.getsockname()[0]
    except Exception:
        return "127.0.0.1"


def prime_cpu_percent() -> None:
    """Prime psutil's non-blocking host and process CPU percent measurements."""
    psutil.cpu_percent(interval=None)
    try:
        _PROC.cpu_percent(interval=None)
    except psutil.Error:
        pass


def collect_system_metrics() -> dict[str, Any]:
    """Return real host-level and worker process-level CPU, RAM, and metadata from psutil."""
    vm = psutil.virtual_memory()
    cpu_pct = float(psutil.cpu_percent(interval=None))
    logical_cores = int(psutil.cpu_count(logical=True) or 1)
    total_ram_gb = vm.total / (1024 ** 3)
    avail_ram_gb = vm.available / (1024 ** 3)

    proc_cpu_pct = 0.0
    proc_ram_mb = 0.0
    try:
        # Normalize process CPU % by logical cores to stay in 0-100% scale
        raw_proc_cpu = float(_PROC.cpu_percent(interval=None))
        proc_cpu_pct = max(0.0, min(100.0, raw_proc_cpu / max(1, logical_cores)))
        proc_ram_mb = _PROC.memory_info().rss / (1024 ** 2)
    except psutil.Error:
        pass

    return {
        "hostname": socket.gethostname(),
        "ip_address": detect_local_ip(),
        "platform": f"{platform.system()} {platform.release()}",
        "logical_cores": logical_cores,
        "total_ram_gb": round(total_ram_gb, 2),
        "ram_available_gb": round(avail_ram_gb, 2),
        "cpu_percent": round(max(0.0, min(100.0, cpu_pct)), 1),
        "ram_percent": round(max(0.0, min(100.0, float(vm.percent))), 1),
        "process_pid": os.getpid(),
        "process_cpu_percent": round(proc_cpu_pct, 1),
        "process_ram_mb": round(proc_ram_mb, 1),
    }
