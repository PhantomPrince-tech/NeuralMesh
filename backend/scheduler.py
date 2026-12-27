"""Task scheduling algorithms for NeuralMesh."""

from __future__ import annotations

from typing import Any

from backend.models import ScheduleAlgorithm


def compute_resource_score(worker: dict[str, Any], active_tasks: int) -> float:
    """Compute a normalized capacity score (0-100+) for resource-aware scheduling.

    Combines:
    - Free CPU capacity weighted by logical cores
    - Free RAM fraction
    - Current workload penalty (in-flight tasks vs max_concurrency)
    """
    cores = max(1, int(worker.get("logical_cores", 1)))
    cpu_percent = max(0.0, min(100.0, float(worker.get("cpu_percent", 0.0))))
    ram_percent = max(0.0, min(100.0, float(worker.get("ram_percent", 0.0))))
    max_conc = max(1, int(worker.get("max_concurrency", 1)))

    free_cpu_ratio = (100.0 - cpu_percent) / 100.0
    free_ram_ratio = (100.0 - ram_percent) / 100.0
    load_ratio = min(1.0, active_tasks / max_conc)

    # Normalize core bonus modestly (1 core -> 0.5, 4 -> 0.8, 8+ -> 1.0)
    core_factor = min(1.0, 0.4 + 0.075 * cores)

    # Base weighted capacity (0..100)
    raw_score = (
        0.55 * free_cpu_ratio * core_factor
        + 0.25 * free_ram_ratio
        + 0.20 * (1.0 - load_ratio)
    ) * 100.0

    # Extra penalty if the worker has high RAM pressure (>90%)
    if ram_percent > 90.0:
        raw_score *= 0.5

    return round(max(0.0, raw_score), 2)


class TaskScheduler:
    """Supports Round-Robin and Resource-Aware scheduling."""

    def __init__(self, default_algorithm: str = ScheduleAlgorithm.RESOURCE_AWARE.value) -> None:
        self._rr_cursor: int = 0
        self.algorithm: str = default_algorithm

    def set_algorithm(self, algorithm: str) -> None:
        if algorithm not in {ScheduleAlgorithm.ROUND_ROBIN.value, ScheduleAlgorithm.RESOURCE_AWARE.value}:
            raise ValueError(f"Unsupported scheduling algorithm: {algorithm}")
        self.algorithm = algorithm

    def select_worker(
        self,
        online_workers: list[dict[str, Any]],
        running_counts: dict[str, int],
        algorithm: str | None = None,
    ) -> dict[str, Any] | None:
        """Select the best eligible worker with available concurrency capacity."""
        algo = algorithm or self.algorithm
        eligible = [
            w for w in online_workers
            if w.get("status") == "online"
            and bool(w.get("model_ready", 1))
            and running_counts.get(w["worker_id"], 0) < max(1, int(w.get("max_concurrency", 1)))
        ]
        if not eligible:
            return None

        # Stable ordering by worker_id so round-robin is deterministic
        eligible_sorted = sorted(eligible, key=lambda w: w["worker_id"])

        if algo == ScheduleAlgorithm.ROUND_ROBIN.value:
            # Advance across ALL online ready workers in stable order so even under
            # serial completion each worker receives turns fairly.
            all_ready = sorted(
                [
                    w for w in online_workers
                    if w.get("status") == "online" and bool(w.get("model_ready", 1))
                ],
                key=lambda w: w["worker_id"],
            )
            eligible_ids = {w["worker_id"] for w in eligible_sorted}
            n = len(all_ready)
            for offset in range(n):
                idx = (self._rr_cursor + offset) % n
                candidate = all_ready[idx]
                if candidate["worker_id"] in eligible_ids:
                    self._rr_cursor = (idx + 1) % n
                    return candidate
            return eligible_sorted[0]

        # Resource-aware: pick highest capacity score; break ties by fewest active tasks,
        # then lowest avg latency, then worker_id.
        def sort_key(w: dict[str, Any]) -> tuple[float, int, float, str]:
            active = running_counts.get(w["worker_id"], 0)
            score = compute_resource_score(w, active)
            completed = int(w.get("completed_tasks", 0))
            avg_lat = float(w.get("total_latency_ms", 0.0)) / completed if completed > 0 else 0.0
            return (-score, active, avg_lat, w["worker_id"])

        eligible_sorted.sort(key=sort_key)
        return eligible_sorted[0]
