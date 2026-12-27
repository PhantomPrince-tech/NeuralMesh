"""Unit tests for Round-Robin and Resource-Aware scheduling."""

from __future__ import annotations

from backend.scheduler import TaskScheduler, compute_resource_score


def _make_worker(wid: str, cpu: float, ram: float, cores: int = 4, max_conc: int = 1) -> dict:
    return {
        "worker_id": wid,
        "status": "online",
        "model_ready": 1,
        "logical_cores": cores,
        "cpu_percent": cpu,
        "ram_percent": ram,
        "max_concurrency": max_conc,
        "completed_tasks": 0,
        "total_latency_ms": 0.0,
    }


def test_round_robin_distributes_evenly() -> None:
    scheduler = TaskScheduler(default_algorithm="round_robin")
    workers = [
        _make_worker("w1", cpu=20, ram=40),
        _make_worker("w2", cpu=50, ram=50),
        _make_worker("w3", cpu=80, ram=60),
    ]
    picks = []
    for _ in range(9):
        chosen = scheduler.select_worker(workers, running_counts={})
        assert chosen is not None
        picks.append(chosen["worker_id"])
    assert picks == ["w1", "w2", "w3", "w1", "w2", "w3", "w1", "w2", "w3"]


def test_resource_aware_prefers_lower_cpu_ram_and_more_cores() -> None:
    scheduler = TaskScheduler(default_algorithm="resource_aware")
    busy = _make_worker("w-busy", cpu=85, ram=80, cores=2)
    idle_small = _make_worker("w-small", cpu=15, ram=30, cores=2)
    idle_large = _make_worker("w-large", cpu=10, ram=25, cores=8)

    score_busy = compute_resource_score(busy, active_tasks=0)
    score_small = compute_resource_score(idle_small, active_tasks=0)
    score_large = compute_resource_score(idle_large, active_tasks=0)
    assert score_large > score_small > score_busy

    chosen = scheduler.select_worker([busy, idle_small, idle_large], running_counts={})
    assert chosen is not None
    assert chosen["worker_id"] == "w-large"


def test_scheduler_skips_full_and_offline_workers() -> None:
    scheduler = TaskScheduler(default_algorithm="resource_aware")
    w1 = _make_worker("w1", cpu=5, ram=20, max_conc=1)
    w2 = _make_worker("w2", cpu=40, ram=40, max_conc=1)
    w2["status"] = "offline"

    chosen = scheduler.select_worker([w1, w2], running_counts={"w1": 1})
    assert chosen is None
