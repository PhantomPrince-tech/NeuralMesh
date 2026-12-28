"""Comprehensive memory-safe benchmark suite for NeuralMesh.

Compares:
  1. Single worker (1 worker, round_robin baseline)
  2. Three workers with Round Robin scheduling
  3. Three workers with Resource-Aware scheduling

Across identical datasets of size: 50, 100, and 200 tasks.
Warms up the ONNX model before measuring and repeats each benchmark 3 times.
Samples real host CPU and RAM usage during each trial via psutil.
Never fabricates or alters results.
"""

from __future__ import annotations

import argparse
import csv
import json
import logging
import platform
import statistics
import subprocess
import sys
import tempfile
import threading
import time
from pathlib import Path
from typing import Any

import httpx
import psutil
import uvicorn

PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from backend.config import Settings
from backend.main import create_app
from worker.inference import DEFAULT_MODEL_NAME

# Reduce noisy HTTP request logs during benchmarking
logging.getLogger("httpx").setLevel(logging.WARNING)
logging.getLogger("httpcore").setLevel(logging.WARNING)
logging.getLogger("uvicorn.access").setLevel(logging.WARNING)

SAMPLE_CSV = PROJECT_ROOT / "sample_data" / "sentiment_samples.csv"
RESULTS_DIR = PROJECT_ROOT / "benchmarks" / "results"


def load_texts(dataset_path: Path, count: int) -> list[str]:
    base: list[str] = []
    with dataset_path.open("r", encoding="utf-8-sig") as f:
        for row in csv.DictReader(f):
            txt = (row.get("text") or "").strip()
            if txt:
                base.append(txt)
    if not base:
        raise RuntimeError(f"No texts found in {dataset_path}")
    out: list[str] = []
    while len(out) < count:
        out.extend(base)
    return out[:count]


class ResourceSampler:
    """Samples real host CPU% and RAM% in a background thread during a benchmark trial."""

    def __init__(self, interval: float = 0.1) -> None:
        self.interval = interval
        self.cpu_samples: list[float] = []
        self.ram_pct_samples: list[float] = []
        self.ram_gb_samples: list[float] = []
        self._stop = threading.Event()
        self._thread: threading.Thread | None = None

    def start(self) -> None:
        psutil.cpu_percent(interval=None)
        self.cpu_samples.clear()
        self.ram_pct_samples.clear()
        self.ram_gb_samples.clear()
        self._stop.clear()
        self._thread = threading.Thread(target=self._loop, daemon=True)
        self._thread.start()

    def _loop(self) -> None:
        while not self._stop.wait(self.interval):
            vm = psutil.virtual_memory()
            self.cpu_samples.append(float(psutil.cpu_percent(interval=None)))
            self.ram_pct_samples.append(float(vm.percent))
            self.ram_gb_samples.append((vm.total - vm.available) / (1024 ** 3))

    def stop(self) -> dict[str, float]:
        self._stop.set()
        if self._thread:
            self._thread.join(timeout=2.0)
        # Take one final sample if trial finished faster than interval
        if not self.cpu_samples:
            vm = psutil.virtual_memory()
            self.cpu_samples.append(float(psutil.cpu_percent(interval=None)))
            self.ram_pct_samples.append(float(vm.percent))
            self.ram_gb_samples.append((vm.total - vm.available) / (1024 ** 3))
        return {
            "avg_cpu_percent": round(sum(self.cpu_samples) / len(self.cpu_samples), 1),
            "peak_cpu_percent": round(max(self.cpu_samples), 1),
            "avg_ram_percent": round(sum(self.ram_pct_samples) / len(self.ram_pct_samples), 1),
            "peak_ram_percent": round(max(self.ram_pct_samples), 1),
            "peak_ram_used_gb": round(max(self.ram_gb_samples), 2),
        }


def wait_for_workers(base_url: str, expected: int, timeout: float = 60.0) -> None:
    deadline = time.time() + timeout
    with httpx.Client(base_url=base_url, timeout=5.0) as client:
        while time.time() < deadline:
            try:
                r = client.get("/api/health")
                if r.status_code == 200 and r.json().get("online_workers", 0) >= expected:
                    return
            except Exception:
                pass
            time.sleep(0.25)
    raise TimeoutError(f"Timed out waiting for {expected} worker(s).")


def wait_for_job(base_url: str, job_id: str, timeout: float = 300.0) -> dict[str, Any]:
    deadline = time.time() + timeout
    with httpx.Client(base_url=base_url, timeout=15.0) as client:
        while time.time() < deadline:
            r = client.get(f"/api/jobs/{job_id}?limit=1000")
            r.raise_for_status()
            data = r.json()
            if data["job"]["status"] in {"completed", "completed_with_errors", "failed"}:
                return data
            time.sleep(0.08)
    raise TimeoutError(f"Job {job_id} timed out after {timeout}s.")


def percentile(values: list[float], p: float) -> float:
    if not values:
        return 0.0
    s = sorted(values)
    idx = min(len(s) - 1, int(round((p / 100.0) * (len(s) - 1))))
    return s[idx]


def run_config_for_sizes(
    port: int,
    worker_count: int,
    algorithm: str,
    sizes: list[int],
    trials: int,
    ort_threads: int,
    model_dir: Path,
    dataset_path: Path,
) -> list[dict[str, Any]]:
    base_url = f"http://127.0.0.1:{port}"
    outputs: list[dict[str, Any]] = []

    with tempfile.TemporaryDirectory(prefix="nm_comp_bench_") as tmp_dir:
        db_path = Path(tmp_dir) / "bench.db"
        cfg = Settings(
            host="127.0.0.1",
            port=port,
            lan_mode=False,
            worker_token="",
            default_algorithm=algorithm,
            heartbeat_interval=2.0,
            heartbeat_timeout=15.0,
            task_lease_seconds=45.0,
            max_retries=3,
            monitor_interval=1.0,
            db_path=db_path,
            model_dir=model_dir,
        )
        app = create_app(cfg)
        uv_cfg = uvicorn.Config(app, host="127.0.0.1", port=port, log_level="error")
        server = uvicorn.Server(uv_cfg)
        st = threading.Thread(target=server.run, daemon=True)
        st.start()

        deadline = time.time() + 15.0
        with httpx.Client(base_url=base_url, timeout=2.0) as client:
            while time.time() < deadline:
                try:
                    if client.get("/api/health").status_code == 200:
                        break
                except Exception:
                    pass
                time.sleep(0.1)

        procs: list[subprocess.Popen] = []
        try:
            for i in range(1, worker_count + 1):
                wid = f"bench-w{i}"
                p = subprocess.Popen(
                    [
                        sys.executable,
                        "-m",
                        "worker.worker",
                        "--coordinator",
                        base_url,
                        "--worker-id",
                        wid,
                        "--model-dir",
                        str(model_dir),
                        "--ort-threads",
                        str(ort_threads),
                        "--mode",
                        "local-multi-process",
                    ],
                    stdin=subprocess.DEVNULL,
                    stdout=subprocess.DEVNULL,
                    stderr=subprocess.DEVNULL,
                    cwd=str(PROJECT_ROOT),
                )
                procs.append(p)

            wait_for_workers(base_url, worker_count, timeout=60.0)

            with httpx.Client(base_url=base_url, timeout=20.0) as client:
                # Warm up ONNX model on every worker once
                warmup_texts = load_texts(dataset_path, max(worker_count * 2, 6))
                w_sub = client.post(
                    "/api/jobs",
                    json={
                        "texts": warmup_texts,
                        "job_name": f"Warmup ({worker_count}w)",
                        "algorithm": "round_robin",
                        "source": "benchmark_warmup",
                    },
                )
                w_sub.raise_for_status()
                wait_for_job(base_url, w_sub.json()["job_id"], timeout=60.0)
                time.sleep(0.5)

                for size in sizes:
                    texts = load_texts(dataset_path, size)
                    trial_times: list[float] = []
                    trial_tps: list[float] = []
                    trial_cpu: list[float] = []
                    trial_ram_pct: list[float] = []
                    trial_ram_gb: list[float] = []
                    all_latencies: list[float] = []
                    failed_total = 0
                    completed_total = 0
                    agg_dist: dict[str, int] = {}

                    for t_idx in range(1, trials + 1):
                        sampler = ResourceSampler(interval=0.1)
                        sampler.start()
                        t0 = time.perf_counter()
                        resp = client.post(
                            "/api/jobs",
                            json={
                                "texts": texts,
                                "job_name": f"Bench {worker_count}w {algorithm} n={size} T{t_idx}",
                                "algorithm": algorithm,
                                "source": "benchmark",
                            },
                        )
                        resp.raise_for_status()
                        detail = wait_for_job(base_url, resp.json()["job_id"], timeout=300.0)
                        wall_s = max(0.001, time.perf_counter() - t0)
                        res_stats = sampler.stop()

                        job = detail["job"]
                        tasks = detail["tasks"]
                        comp = int(job["completed_tasks"])
                        fail = int(job["failed_tasks"])
                        trial_times.append(wall_s)
                        trial_tps.append(comp / wall_s)
                        trial_cpu.append(res_stats["avg_cpu_percent"])
                        trial_ram_pct.append(res_stats["peak_ram_percent"])
                        trial_ram_gb.append(res_stats["peak_ram_used_gb"])
                        failed_total += fail
                        completed_total += comp
                        for wid, cnt in (job.get("worker_distribution") or {}).items():
                            agg_dist[wid] = agg_dist.get(wid, 0) + int(cnt)
                        for tk in tasks:
                            if tk["state"] == "completed" and tk.get("execution_time_ms") is not None:
                                all_latencies.append(float(tk["execution_time_ms"]))
                        time.sleep(0.3)

                    mean_time = statistics.mean(trial_times)
                    std_time = statistics.stdev(trial_times) if len(trial_times) > 1 else 0.0
                    mean_tps = statistics.mean(trial_tps)
                    avg_lat = statistics.mean(all_latencies) if all_latencies else 0.0
                    p95_lat = percentile(all_latencies, 95.0)
                    label = (
                        "1 Worker (Baseline)"
                        if worker_count == 1
                        else f"{worker_count} Workers — {algorithm.replace('_', ' ').title()}"
                    )
                    entry = {
                        "label": f"{label} · n={size}",
                        "config": label,
                        "workers": worker_count,
                        "algorithm": algorithm,
                        "dataset_size": size,
                        "trials": trials,
                        "trial_times_s": [round(x, 3) for x in trial_times],
                        "total_time_s": round(mean_time, 3),
                        "total_time_std_s": round(std_time, 3),
                        "throughput_tps": round(mean_tps, 2),
                        "avg_latency_ms": round(avg_lat, 2),
                        "p95_latency_ms": round(p95_lat, 2),
                        "avg_cpu_percent": round(statistics.mean(trial_cpu), 1),
                        "peak_ram_percent": round(max(trial_ram_pct), 1),
                        "peak_ram_used_gb": round(max(trial_ram_gb), 2),
                        "failed_tasks": failed_total,
                        "completion_rate": round(100.0 * completed_total / max(1, size * trials), 1),
                        "worker_distribution": agg_dist,
                    }
                    outputs.append(entry)
                    print(
                        f"  [{label:30s} | n={size:3d}] "
                        f"time={entry['total_time_s']:.3f}s (±{entry['total_time_std_s']:.3f}s) | "
                        f"tps={entry['throughput_tps']:5.2f} | "
                        f"avg={entry['avg_latency_ms']:5.2f}ms | p95={entry['p95_latency_ms']:5.2f}ms | "
                        f"CPU={entry['avg_cpu_percent']:4.1f}% | peakRAM={entry['peak_ram_percent']:4.1f}% ({entry['peak_ram_used_gb']:.2f}GB) | "
                        f"fail={entry['failed_tasks']}"
                    )
        finally:
            for p in procs:
                if p.poll() is None:
                    p.terminate()
            for p in procs:
                try:
                    p.wait(timeout=5)
                except subprocess.TimeoutExpired:
                    p.kill()
            server.should_exit = True
            st.join(timeout=5)

    return outputs


def main() -> int:
    parser = argparse.ArgumentParser(description="NeuralMesh comprehensive benchmark suite")
    parser.add_argument("--sizes", default="50,100,200", help="Comma-separated dataset sizes")
    parser.add_argument("--trials", type=int, default=3, help="Repeated trials per config/size")
    parser.add_argument("--ort-threads", type=int, default=1, help="ONNX Runtime intra-op threads per worker")
    parser.add_argument("--base-port", type=int, default=8130, help="Starting port for isolated benchmark coordinators")
    args = parser.parse_args()

    sizes = [int(s.strip()) for s in args.sizes.split(",") if s.strip()]
    model_dir = PROJECT_ROOT / "models"
    if not (model_dir / "model_quantized.onnx").exists():
        print("[ERROR] ONNX model missing in models/.", file=sys.stderr)
        return 1

    vm = psutil.virtual_memory()
    env_info = {
        "os": f"{platform.system()} {platform.release()}",
        "machine": platform.machine(),
        "python": platform.python_version(),
        "physical_cores": psutil.cpu_count(logical=False),
        "logical_cores": psutil.cpu_count(logical=True),
        "total_ram_gb": round(vm.total / (1024 ** 3), 2),
        "pre_bench_ram_percent": round(float(vm.percent), 1),
        "pre_bench_ram_available_gb": round(vm.available / (1024 ** 3), 2),
        "ort_threads_per_worker": args.ort_threads,
        "shared_physical_cpu": True,
        "trials": args.trials,
        "sizes": sizes,
        "note": (
            f"All workers ran sequentially in isolated local-multi-process groups on the same "
            f"{psutil.cpu_count(logical=False)}P/{psutil.cpu_count(logical=True)}L core host "
            f"({vm.total / (1024 ** 3):.2f} GB RAM). Warmed up before measurement; {args.trials} trials averaged per configuration."
        ),
    }

    print(f"NeuralMesh Comprehensive Benchmark | sizes={sizes} | trials={args.trials} | ort_threads={args.ort_threads}")
    print(f"Host: {env_info['os']} | {env_info['physical_cores']}P/{env_info['logical_cores']}L cores | {env_info['total_ram_gb']} GB RAM (avail: {env_info['pre_bench_ram_available_gb']} GB)\n")

    configs = [
        (1, "round_robin"),
        (3, "round_robin"),
        (3, "resource_aware"),
    ]
    all_results: list[dict[str, Any]] = []
    for idx, (wc, algo) in enumerate(configs):
        print(f"=== Config {idx + 1}/{len(configs)}: {wc} worker(s), {algo} ===")
        rows = run_config_for_sizes(
            port=args.base_port + idx,
            worker_count=wc,
            algorithm=algo,
            sizes=sizes,
            trials=args.trials,
            ort_threads=args.ort_threads,
            model_dir=model_dir,
            dataset_path=SAMPLE_CSV,
        )
        all_results.extend(rows)

    # Compute exact speedup relative to single worker of the SAME dataset size
    baselines = {r["dataset_size"]: r["total_time_s"] for r in all_results if r["workers"] == 1}
    for r in all_results:
        base_t = baselines.get(r["dataset_size"], r["total_time_s"])
        r["speedup_ratio"] = round(base_t / r["total_time_s"], 3) if r["total_time_s"] > 0 else 0.0

    report = {
        "created_at": time.time(),
        "dataset_name": SAMPLE_CSV.name,
        "dataset_size": max(sizes),
        "model_name": DEFAULT_MODEL_NAME,
        "environment": env_info,
        "results": all_results,
    }

    RESULTS_DIR.mkdir(parents=True, exist_ok=True)
    comp_path = RESULTS_DIR / "comprehensive_benchmark.json"
    latest_path = RESULTS_DIR / "latest_benchmark.json"
    comp_path.write_text(json.dumps(report, indent=2), encoding="utf-8")
    latest_path.write_text(json.dumps(report, indent=2), encoding="utf-8")
    print(f"\n[SAVED] {comp_path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
